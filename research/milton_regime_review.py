"""Offline review of Milton's saved fact sheets and shadow logs (RESEARCH ONLY: the live bot never imports this).

Read-only: it reads data/ and writes only the report files (default research/milton_regime_report.md / .json).
It changes no shadow, no rule, no setting, and nothing about the 30-day freeze (Dec 14, 2026 - Jan 26, 2027).
Nothing here is a verdict: with a few weeks of data every interval is wide. Graduation stays in trading/graduation.py.

1. Regime tags for every saved check, using ONLY what was known at that moment (tested by scrambling the future):
   - spy_day     : SPY up/down on the day (the scanner's own spy_up flag at that check)
   - spy_vwap    : SPY above/below the running average of the SPY prices seen at this day's checks so far
                   (a time-weighted stand-in for VWAP: SPY's volume is not in the saved sheets)
   - spy_sma     : SPY above/below the average of the last SMA_DAYS earlier saved closes ("unknown" until there are)
                   (a "close" here = SPY at the last saved check of that day, i.e. the sprint's end, not 4 p.m.)
   - vol         : median intraday range (high-low, % of price) of the stocks at that check, FIXED cut-offs
                   (fixed, so the bucket never depends on later data)
   - weekday, tod: weekday and New York time-of-day bucket
2. Ruler: every shadow (version 3) vs a deterministic multi-seed matched random baseline R (same moments, same
   holding time, a random stock from the same eligible pool STRONGER/WEAK, Milton's costs). Because R exits on a
   timer, each shadow is ALSO repriced with that same timer exit ("time-matched") so the pair is apples to apples.
   Day-clustered bootstrap 95% intervals (2,000 resamples, fixed seed).
3. Reject audit: stocks Milton looked at but did not buy, with forward 1- and 5-market-day returns from saved prices.

Run:  python -m research.milton_regime_review            (or --data DIR --out DIR)
"""
import argparse
import gzip
import json
import math
import random
import statistics
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
NY = ZoneInfo("America/New_York")
SHADOW_VERSION = 3          # the frozen shadow version being reviewed (read only)
SMA_DAYS = 5
VOL_CUTS = (0.75, 1.5)      # median stock range % at the check: < 0.75 low, < 1.5 normal, else high
TOD = [((9, 30), "open 9:30-10:30"), ((10, 30), "late morning 10:30-12:00"),
       ((12, 0), "midday 12:00-14:00"), ((14, 0), "afternoon 14:00-16:00")]
N_BOOT = 2000
N_SEEDS = 20
BOOT_SEED = 20261214
ELIGIBLE = ("STRONGER", "WEAK")


def _costs(cfg=None):
    """Per-side cost fraction and commission, from Milton's own settings (same costs as every shadow)."""
    if cfg is None:
        from trading import settings
        cfg = settings.load() if hasattr(settings, "load") else settings.DEFAULTS
    return (float(cfg["half_spread_pct"]) + float(cfg["slippage_pct"])) / 100.0, float(cfg.get("commission_usd", 0.0))


# ---------------------------------------------------------------- loading (read only)
def load_sheets(data_dir):
    """{day: [(t_utc, {symbol: sheet_dict})]} from data/sprints/sheets/*.jsonl.gz, sorted by time."""
    out = {}
    for path in sorted((Path(data_dir) / "sprints" / "sheets").glob("*.jsonl.gz")):
        day = path.name[:10]
        checks = []
        try:
            with gzip.open(path, "rt", encoding="utf-8") as fh:
                for line in fh:
                    if line.strip():
                        r = json.loads(line)
                        t = datetime.fromisoformat(r["t"])
                        t = t if t.tzinfo else t.replace(tzinfo=timezone.utc)
                        checks.append((t.astimezone(timezone.utc), {s["symbol"]: s for s in r.get("sheets", [])}))
        except (OSError, ValueError, KeyError, EOFError):
            pass                                             # a cut-off line: keep the good checks before it
        if checks:
            out[day] = sorted(checks, key=lambda c: c[0])
    return out


def _price(sheet):
    p = (sheet.get("facts") or {}).get("price")
    return float(p) if p is not None and not (isinstance(p, float) and math.isnan(p)) else None


def _spy(sheets):
    for s in sheets.values():
        if s.get("spy_price") is not None:
            return float(s["spy_price"])
    return None


def load_shadow_trades(data_dir):
    path = Path(data_dir) / "shadows" / "trades.csv"
    if not path.exists():
        return pd.DataFrame()
    t = pd.read_csv(path)
    return t[t["version"] == SHADOW_VERSION].copy()


def _utc(text):
    t = pd.Timestamp(text)
    return (t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")).to_pydatetime()


# ---------------------------------------------------------------- 1. regime tags (no look-ahead)
def tod_bucket(t_utc):
    ny = t_utc.astimezone(NY)
    hm = (ny.hour, ny.minute)
    label = "pre-open"
    for start, name in TOD:
        if hm >= start:
            label = name
    return "after close" if hm >= (16, 0) else label


def vol_bucket(median_range):
    if median_range is None:
        return "unknown"
    return "low" if median_range < VOL_CUTS[0] else "normal" if median_range < VOL_CUTS[1] else "high"


SAME_CHECK = timedelta(seconds=1)      # saved checks carry fractions of a second, trades store whole seconds


def regime_at(sheets_by_day, day, t_utc):
    """Tags for the moment t_utc on `day`, using only checks at or before t_utc and earlier days."""
    weekday = date.fromisoformat(day).strftime("%a")
    tags = {"weekday": weekday, "tod": tod_bucket(t_utc), "spy_day": "no record", "spy_vwap": "no record",
            "spy_sma": "no record", "vol": "no record"}
    today = [c for c in sheets_by_day.get(day, []) if c[0] <= t_utc + SAME_CHECK]
    if not today:
        return tags
    now_sheets = today[-1][1]
    ups = [bool((s.get("flags") or {}).get("spy_up")) for s in now_sheets.values() if "spy_up" in (s.get("flags") or {})]
    tags["spy_day"] = ("up" if sum(ups) * 2 >= len(ups) else "down") if ups else "unknown"
    seen = [p for p in (_spy(c[1]) for c in today) if p is not None]
    spy_now = _spy(now_sheets)
    if spy_now is None:
        tags["spy_day"] = "unknown"             # no SPY price: the saved "spy_up" is False only by default
    if spy_now is None or len(seen) < 2:
        tags["spy_vwap"] = "unknown"            # one price is not an average
    else:
        tags["spy_vwap"] = "above" if spy_now >= statistics.fmean(seen) else "below"
    closes = [_spy(sheets_by_day[d][-1][1]) for d in sorted(sheets_by_day) if d < day]
    closes = [c for c in closes if c is not None][-SMA_DAYS:]
    tags["spy_sma"] = ("above" if spy_now >= statistics.fmean(closes) else "below") \
        if (spy_now is not None and len(closes) == SMA_DAYS) else "unknown"
    ranges = [float(s["facts"]["range_pct"]) for s in now_sheets.values()
              if (s.get("facts") or {}).get("range_pct") is not None]
    tags["vol"] = vol_bucket(statistics.median(ranges) if ranges else None)
    return tags


def tag_checks(sheets_by_day):
    rows = []
    for day, checks in sorted(sheets_by_day.items()):
        for t, _ in checks:
            rows.append({"date": day, "t": t.isoformat(), **regime_at(sheets_by_day, day, t)})
    return rows


# ---------------------------------------------------------------- 2. ruler
def trade_stats(pnls, stakes):
    """Count, win rate, profit factor and net return after costs (sum P&L / sum stake)."""
    n = len(pnls)
    if n == 0:
        return {"trades": 0, "win_rate": None, "profit_factor": None, "net_return_pct": None, "pnl_usd": 0.0}
    wins = sum(p for p in pnls if p > 0)
    losses = -sum(p for p in pnls if p < 0)
    return {"trades": n, "win_rate": sum(p > 0 for p in pnls) / n,
            "profit_factor": (wins / losses) if losses > 0 else (math.inf if wins > 0 else None),
            "net_return_pct": 100.0 * sum(pnls) / sum(stakes) if sum(stakes) else None, "pnl_usd": float(sum(pnls))}


def bootstrap_ci(days, stat, n=N_BOOT, seed=BOOT_SEED):
    """95% percentile interval of stat(list_of_day_items) resampling whole DAYS with replacement (trades on one
    day are not independent). Deterministic for a given seed. None with fewer than 2 days."""
    if len(days) < 2:
        return None
    rng = random.Random(seed)
    vals = []
    for _ in range(n):
        v = stat([days[rng.randrange(len(days))] for _ in days])
        if v is not None and not math.isnan(v):
            vals.append(v)
    if not vals:
        return None
    vals.sort()
    return [vals[int(0.025 * (len(vals) - 1))], vals[int(0.975 * (len(vals) - 1))]]


def _net_return(day_items):
    pnl = sum(p for d in day_items for p in d[0])
    stake = sum(s for d in day_items for s in d[1])
    return 100.0 * pnl / stake if stake else None


def _check_index(checks, t_utc):
    """Index of the latest check at or before t_utc (None if t_utc is before the first check)."""
    idx = None
    for i, (t, _) in enumerate(checks):
        if t <= t_utc + SAME_CHECK:
            idx = i
        else:
            break
    return idx


def _timed_trade(checks, i_in, i_out, symbol, stake, cost, commission):
    p_in, p_out = _price(checks[i_in][1].get(symbol, {})), _price(checks[i_out][1].get(symbol, {}))
    if not p_in or not p_out:
        return None
    qty = stake / (p_in * (1 + cost))
    return qty * p_out * (1 - cost) - stake - 2 * commission


def focus_by_day(data_dir):
    """{day: set of the plan's focus stocks} (empty set = no focus that day: the whole watchlist, like live)."""
    out = {}
    for pp in sorted((Path(data_dir) / "plans").glob("*.json")):
        try:
            out[pp.stem] = {f["symbol"] for f in json.loads(pp.read_text()).get("focus", [])}
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return out


def focus_shadows():
    """Which shadows trade only the plan's focus stocks (read from the frozen definitions, never changed)."""
    try:
        from trading import shadow
        return {k for k, v in shadow.SHADOWS.items() if v.get("focus")}
    except Exception:
        return {"A", "C", "E", "G"}


def matched(trades, sheets_by_day, cost, commission, seeds=N_SEEDS, focus=None, focus_only=None):
    """For each shadow trade on a live-record day: the shadow's own stock and `seeds` random stocks from THAT
    shadow's eligible pool at the entry check (STRONGER/WEAK; only the plan's focus stocks for focus shadows),
    all bought at the entry check and sold at the check of the trade's exit time (timer exit, same costs).
    Returns {(shadow, seed): [(day, own_pnl, [random pnls], stake)]}."""
    focus, focus_only = focus or {}, focus_shadows() if focus_only is None else focus_only
    out = {}
    for _, r in trades.iterrows():
        day = str(r["date"])
        checks = sheets_by_day.get(day)
        if not checks:
            continue
        i_in = _check_index(checks, _utc(r["entry_time"]))
        i_out = _check_index(checks, _utc(r["exit_time"])) if pd.notna(r["exit_time"]) else len(checks) - 1
        if i_in is None or i_out is None:
            continue
        i_out = max(i_out, min(i_in + 1, len(checks) - 1))
        if i_out == i_in:
            continue
        stake = float(r["stake"])
        own = _timed_trade(checks, i_in, i_out, r["symbol"], stake, cost, commission)
        pool = sorted(s for s, sh in checks[i_in][1].items() if sh.get("bucket") in ELIGIBLE and _price(sh))
        if r["shadow"] in focus_only and focus.get(day):
            pool = [s for s in pool if s in focus[day]]
        if own is None or not pool:
            continue
        rand = []
        for k in range(seeds):
            rng = random.Random(f"R|{r['shadow']}|{int(r['seed'])}|{day}|{r['entry_time']}|{r['symbol']}|{k}")
            pick = pool[rng.randrange(len(pool))]
            rand.append(_timed_trade(checks, i_in, i_out, pick, stake, cost, commission))
        out.setdefault((r["shadow"], int(r["seed"])), []).append((day, own, rand, stake))
    return out


def ruler(trades, sheets_by_day, cost, commission, seeds=N_SEEDS, focus=None, focus_only=None):
    rows = []
    m = matched(trades, sheets_by_day, cost, commission, seeds, focus, focus_only)
    for shadow in sorted(trades["shadow"].unique()) if len(trades) else []:
        t = trades[trades["shadow"] == shadow]
        nseed = max(1, t["seed"].nunique())
        by_day = {}
        for _, r in t.iterrows():
            d = by_day.setdefault(str(r["date"]), ([], []))
            d[0].append(float(r["pnl_usd"]) / nseed)
            d[1].append(float(r["stake"]) / nseed)
        days = list(by_day.values())
        st = trade_stats(t["pnl_usd"].astype(float).tolist(), t["stake"].astype(float).tolist())
        st.update({"shadow": shadow, "seeds": int(nseed), "unique_days": int(t["date"].nunique()),
                   "net_return_ci95": bootstrap_ci(days, _net_return)})
        # matched comparison on live-record days (pooled over the shadow's seeds)
        items = [x for (s, _), v in m.items() if s == shadow for x in v]
        if items:
            own_d, diff_d = {}, {}
            for day, own, rand, stake in items:
                good = [x for x in rand if x is not None]
                if not good:
                    continue
                own_d.setdefault(day, ([], []))
                own_d[day][0].append(own)
                own_d[day][1].append(stake)
                diff_d.setdefault(day, ([], []))
                diff_d[day][0].append(own - statistics.fmean(good))
                diff_d[day][1].append(stake)
            rand_all = [(x, stake) for _, _, rand, stake in items for x in rand if x is not None]
            st["time_matched"] = trade_stats([o for d in own_d.values() for o in d[0]],
                                             [s for d in own_d.values() for s in d[1]])
            st["random_R"] = trade_stats([x for x, _ in rand_all], [s for _, s in rand_all])
            st["random_R"]["seeds"] = seeds
            st["edge_vs_R_pct"] = _net_return(list(diff_d.values()))
            st["edge_vs_R_ci95"] = bootstrap_ci(list(diff_d.values()), _net_return)
            st["matched_days"] = len(diff_d)
        rows.append(st)
    return rows


def regime_breakdown(trades, sheets_by_day):
    """Net return after costs by regime tag at entry, per shadow (E pooled over seeds)."""
    out = {}
    for _, r in trades.iterrows():
        tags = regime_at(sheets_by_day, str(r["date"]), _utc(r["entry_time"]))
        for key, val in tags.items():
            cell = out.setdefault(r["shadow"], {}).setdefault(key, {}).setdefault(val, [[], []])
            cell[0].append(float(r["pnl_usd"]))
            cell[1].append(float(r["stake"]))
    return {sh: {k: {v: trade_stats(*c) for v, c in vals.items()} for k, vals in keys.items()}
            for sh, keys in out.items()}


# ---------------------------------------------------------------- 3. reject audit
def _next_market_day(d, k):
    from datafeeds import market_calendar as mc
    while k > 0:
        d += timedelta(days=1)
        try:
            if mc.session(d):
                k -= 1
        except mc.CalendarNotCovered:
            return None
    return d


def _forward(sheets_by_day, day, symbol, p0, k):
    """Return % from p0 to the stock's last saved price k market days later; None when that day is missing."""
    target = _next_market_day(date.fromisoformat(day), k)
    checks = sheets_by_day.get(target.isoformat()) if target else None
    if not checks or not p0:
        return None
    for _, sheets in reversed(checks):
        p = _spy(sheets) if symbol == "SPY" else _price(sheets.get(symbol, {}))
        if p:
            return 100.0 * (p / p0 - 1)
    return None


def rejects(data_dir, sheets_by_day):
    """One row per (day, stock) Milton looked at but did not buy, at a fixed reference moment."""
    data_dir = Path(data_dir)
    bought = set()
    tp = data_dir / "milton_trades.csv"
    if tp.exists():
        mt = pd.read_csv(tp)
        for _, r in mt.iterrows():
            bought.add((str(r["opened_at"])[:10], r["symbol"]))
    rows = []
    for day, checks in sorted(sheets_by_day.items()):
        focus = set()
        pp = data_dir / "plans" / f"{day}.json"
        if pp.exists():
            focus = {f["symbol"] for f in json.loads(pp.read_text()).get("focus", [])}
        summ = {}
        sp = data_dir / "sprints" / f"{day}.json"
        if sp.exists():
            summ = json.loads(sp.read_text()).get("stocks", {})
        for sym in sorted(checks[-1][1]):
            if (day, sym) in bought:
                continue
            strong = [i for i, (_, sh) in enumerate(checks) if sh.get(sym, {}).get("bucket") == "STRONGER"]
            if strong:
                i = strong[0]
                kind = "strong, focus, blocked at buy" if (sym in focus or not focus) else "strong, not a focus stock"
                why = "price check / risk / buy-time rule" if kind.startswith("strong, focus") else "not a focus stock today"
            elif sym in focus:
                closest = (summ.get(sym) or {}).get("closest") or {}
                i = _check_index(checks, _utc(closest["time"])) if closest.get("time") else len(checks) - 1
                i = len(checks) - 1 if i is None else i
                kind = "focus, setup never appeared"
                missed = closest.get("missed") or checks[i][1].get(sym, {}).get("blockers") or []
                why = missed[0] if missed else "unknown"
            else:
                continue
            p0 = _price(checks[i][1].get(sym, {}))
            if not p0:
                continue
            row = {"date": day, "symbol": sym, "kind": kind, "why": why, "t": checks[i][0].isoformat(), "price": p0}
            spy0 = _spy(checks[i][1])
            for k in (1, 5):
                f, m = _forward(sheets_by_day, day, sym, p0, k), _forward(sheets_by_day, day, "SPY", spy0, k)
                row[f"fwd_{k}d_pct"], row[f"spy_{k}d_pct"] = f, m
                row[f"excess_{k}d_pct"] = f - m if (f is not None and m is not None) else None
            rows.append(row)
    return rows


def _summ(vals):
    v = [x for x in vals if x is not None]
    return {"n": len(v), "pending": len(vals) - len(v), "mean_pct": statistics.fmean(v) if v else None,
            "share_up": sum(x > 0 for x in v) / len(v) if v else None}


def reject_summary(rows, cost):
    out = {}
    for key in sorted({r["kind"] for r in rows}):
        g = [r for r in rows if r["kind"] == key]
        out[key] = {"count": len(g), "fwd_1d": _summ([r["fwd_1d_pct"] for r in g]),
                    "fwd_5d": _summ([r["fwd_5d_pct"] for r in g]),
                    "excess_1d": _summ([r["excess_1d_pct"] for r in g]),
                    "excess_5d": _summ([r["excess_5d_pct"] for r in g]),
                    "top_reasons": pd.Series([r["why"] for r in g]).value_counts().head(5).to_dict()}
    out["round_trip_cost_pct"] = 200.0 * cost
    return out


# ---------------------------------------------------------------- report
def _f(x, nd=2, pct=False):
    if x is None:
        return "n/a"
    if isinstance(x, float) and math.isinf(x):
        return "inf"
    return f"{x * 100:.0f}%" if pct else f"{x:+.{nd}f}" if nd else f"{x}"


def _ci(ci):
    return "n/a" if not ci else f"[{ci[0]:+.2f}, {ci[1]:+.2f}]"


def build(data_dir=ROOT / "data", cfg=None, seeds=N_SEEDS):
    cost, commission = _costs(cfg)
    sheets = load_sheets(data_dir)
    trades = load_shadow_trades(data_dir)
    rj = rejects(data_dir, sheets)
    return {"generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "shadow_version": SHADOW_VERSION, "live_record_days": sorted(sheets),
            "cost_per_side_pct": 100 * cost, "commission_usd": commission,
            "regimes": tag_checks(sheets),
            "ruler": ruler(trades, sheets, cost, commission, seeds, focus_by_day(data_dir)),
            "by_regime": regime_breakdown(trades, sheets) if len(trades) else {},
            "rejects": rj, "reject_summary": reject_summary(rj, cost)}


def markdown(rep):
    L = ["# Milton regime review (research only, read-only)", "",
         f"Generated {rep['generated_utc']} UTC. Shadow version {rep['shadow_version']}. "
         f"Live-record days: {len(rep['live_record_days'])} "
         f"({', '.join(rep['live_record_days']) or 'none'}). Costs {rep['cost_per_side_pct']:.2f}% per side.",
         "", "**Not a verdict.** The 30-day freeze (Dec 14, 2026 - Jan 26, 2027) and graduation rules are unchanged. "
         "With this few days every interval below is wide; an interval that includes 0 means \"can't tell\".", "",
         "## 1. Regimes seen (checks per tag)", ""]
    reg = pd.DataFrame(rep["regimes"])
    for col in ["spy_day", "spy_vwap", "spy_sma", "vol", "weekday", "tod"]:
        if len(reg):
            L.append(f"- {col}: " + ", ".join(f"{k} {v}" for k, v in reg[col].value_counts().items()))
    L += ["", "## 2. Ruler: shadows vs matched random baseline R", "",
          "All shadow trades (as logged, net of costs) with a day-clustered 95% bootstrap interval of net return. "
          "Then, on live-record days only, the same moments repriced with a timer exit: the shadow's stock vs "
          f"{N_SEEDS} random eligible stocks (R). Edge = shadow minus R (percent of money staked).", "",
          "| Shadow | Trades | Days traded | Win | PF | Net % | 95% CI | Timed net % | R net % | Edge vs R % | 95% CI |",
          "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rep["ruler"]:
        tm, rr = r.get("time_matched") or {}, r.get("random_R") or {}
        trades = f"{r['trades']}" + (f" ({r['trades'] / r['seeds']:.1f}/seed)" if r["seeds"] > 1 else "")
        L.append(f"| {r['shadow']} | {trades} | {r['unique_days']} | {_f(r['win_rate'], pct=True)} | "
                 f"{_f(r['profit_factor'])} | {_f(r['net_return_pct'])} | {_ci(r['net_return_ci95'])} | "
                 f"{_f(tm.get('net_return_pct'))} | {_f(rr.get('net_return_pct'))} | "
                 f"{_f(r.get('edge_vs_R_pct'))} | {_ci(r.get('edge_vs_R_ci95'))} |")
    g = next((r for r in rep["ruler"] if r["shadow"] == "G"), None)
    if g:
        L += ["", f"Shadow G (Z-score): {g['trades']} trades on {g['unique_days']} days, net {_f(g['net_return_pct'])}% "
                  f"{_ci(g['net_return_ci95'])}; edge vs R {_f(g.get('edge_vs_R_pct'))}% {_ci(g.get('edge_vs_R_ci95'))}."]
    L += ["", "### Net return % by regime at entry (trades)", ""]
    for sh, keys in sorted(rep["by_regime"].items()):
        parts = []
        for key in ["spy_day", "spy_vwap", "vol", "tod"]:
            vals = keys.get(key, {})
            parts.append(f"{key}: " + "; ".join(f"{v} {_f(s['net_return_pct'])} (n={s['trades']})"
                                                for v, s in sorted(vals.items())))
        L.append(f"- **{sh}** " + " | ".join(parts))
    L += ["", "## 3. Counterfactual reject audit", "",
          "Stocks Milton saw but did not buy, priced from saved sheets; forward = last saved price 1 / 5 market days "
          f"later (gross; subtract ~{rep['reject_summary']['round_trip_cost_pct']:.2f}% round-trip costs). "
          "\"pending\" = that day is not saved yet.", "",
          "| Kind | Count | 1d mean % | 1d vs SPY | 1d up | 1d n (pending) | 5d mean % | 5d vs SPY | 5d up | "
          "5d n (pending) | Top reasons |",
          "|---|---|---|---|---|---|---|---|---|---|---|"]
    for kind, s in rep["reject_summary"].items():
        if kind == "round_trip_cost_pct":
            continue
        a, b = s["fwd_1d"], s["fwd_5d"]
        reasons = "; ".join(f"{k} ({v})" for k, v in s["top_reasons"].items())
        L.append(f"| {kind} | {s['count']} | {_f(a['mean_pct'])} | {_f(s['excess_1d']['mean_pct'])} | "
                 f"{_f(a['share_up'], pct=True)} | {a['n']} ({a['pending']}) | {_f(b['mean_pct'])} | "
                 f"{_f(s['excess_5d']['mean_pct'])} | {_f(b['share_up'], pct=True)} | {b['n']} ({b['pending']}) | {reasons} |")
    L += ["", "## Limits", "",
          "- SPY volume is not saved, so `spy_vwap` is a running average of SPY prices at the checks (a proxy).",
          "- A saved \"close\" is the last check of the sprint, not the 4 p.m. close.",
          "- Days before Dec 14 have no saved sheets: their trades are in the totals but get \"no record\" regime tags "
          "and are not in the matched comparison.",
          "- R draws from the same pool the shadow could buy from (focus shadows: the plan's focus stocks only).",
          "- Reject rows of the same stock on nearby days overlap (not independent); 'vs SPY' = stock minus SPY "
          "over the same span. A big average here can be one sector rally, not a filter mistake.",
          "- R and \"timed\" use a timer exit at the saved check (no stops/targets), so compare them to each other, "
          "not to the logged totals.", ""]
    return "\n".join(L)


def _clean(x):
    """JSON-safe copy: infinity (profit factor with no losses) -> "inf", NaN -> None."""
    if isinstance(x, dict):
        return {str(k): _clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_clean(v) for v in x]
    if isinstance(x, float):
        return "inf" if math.isinf(x) else None if math.isnan(x) else x
    return x


def write_report(rep, out_dir=ROOT / "research"):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    md, js = out_dir / "milton_regime_report.md", out_dir / "milton_regime_report.json"
    md.write_text(markdown(rep), encoding="utf-8")
    slim = {k: v for k, v in rep.items() if k != "regimes"}
    slim["regime_counts"] = {c: pd.DataFrame(rep["regimes"])[c].value_counts().to_dict()
                             for c in ["spy_day", "spy_vwap", "spy_sma", "vol", "weekday", "tod"]} if rep["regimes"] else {}
    js.write_text(json.dumps(_clean(slim), indent=1, allow_nan=False), encoding="utf-8")
    return md, js


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data", default=str(ROOT / "data"))
    ap.add_argument("--out", default=str(ROOT / "research"))
    a = ap.parse_args(argv)
    md, js = write_report(build(a.data), a.out)
    print(f"wrote {md} and {js}")


if __name__ == "__main__":
    main()
