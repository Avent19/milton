"""Milton's brain: how he exits trades, what he watches, and what he learns.

HOW HE LEARNS (all from his own observations, nothing typed in by hand):
 1. Observations. Every run he writes down the best-scoring stocks on the watchlist (never "Avoid"), with the yes/no
    factors that were true at that moment. Later runs replay the real 1-minute bars to find out what each of the
    5 exit plans would have returned, after spread and slippage. This costs nothing and gives him many examples a day.
 2. Factors. For each factor he compares stocks WITH it against stocks WITHOUT it on the SAME day (so a good market
    day cannot fool him), then averages those daily differences. The uncertainty is `proof_se` (3.5) standard errors
    across days: strict on purpose, because 16 factors are tested at once and re-checked every day. He only calls a
    factor "Helps" or "Hurts" when the effect is bigger than its uncertainty AND he has seen at least `learn_min_days`
    (15) market days.
 3. Practice -> learning switch (counted from his closed trades, never typed in):
    - practice mode (fewer than `practice_goal` closed trades): rotate through every exit plan, ignore lessons.
    - learning mode: use the exit plan with the best cautious estimate (average minus uncertainty), still try a
      different plan every `explore_every`-th trade, and skip stocks with a factor that is proven to hurt AMONG Strong
      setups (buying_stats). He only ever buys Strong setups, so "Strong stocks did worse than the others" cannot help
      him choose between them; before Dec 31 it blocked every possible buy.
"""
import statistics
from datetime import timedelta

import pandas as pd

from trading import clock, settings
from trading.scanner import FACTORS

FACTOR_KEYS = list(FACTORS)


def _plans(cfg):
    return [
        {"key": "tight_fast", "name": "Tight and fast", "tp": 1.0, "sl": 0.5, "limit_min": 30},
        {"key": "quick_scalp", "name": "Quick scalp", "tp": 1.5, "sl": 0.75, "limit_min": 60},
        {"key": "balanced", "name": "Balanced", "tp": float(cfg["take_profit_pct"]), "sl": float(cfg["stop_loss_pct"]), "limit_min": 120},
        {"key": "patient", "name": "Patient", "tp": 3.0, "sl": 1.5, "limit_min": 240},
        {"key": "wide_swing", "name": "Wide swing", "tp": 5.0, "sl": 2.5, "limit_min": None},
    ]


EXIT_PLANS = _plans(settings.DEFAULTS)
OUTCOME = "r_balanced"       # factors are judged on the Balanced plan's result, so every observation is comparable


def plan(name_or_key, cfg=None):
    for p in _plans(cfg or settings.DEFAULTS):
        if name_or_key in (p["key"], p["name"]):
            return p
    return _plans(cfg or settings.DEFAULTS)[2]


def limit_text(p):
    m = p["limit_min"]
    return "Until the close" if m is None else f"{m} min" if m < 60 else f"{m // 60} h"


# ---------------- exits ----------------
def simulate_exit(bars, entry_time, entry_fill, p, deadline, now, resting_only=False):
    """Replay 1-minute bars after the buy. Returns {"time", "price", "reason"} (price before selling costs) or None
    if the position is still open. Cautious on purpose: a stop and a target in the same minute counts as the stop;
    a gap below the stop fills at the worse price; a target never fills better than the target.
    resting_only=True checks only the stop and target (orders a broker would hold between runs). Real trades use
    that: time limits and the close before the bell need Milton to be running, so the trader does those at a run."""
    stop, target = entry_fill * (1 - p["sl"] / 100), entry_fill * (1 + p["tp"] / 100)
    cutoff, reason_cut = deadline, "closed before the bell"
    if p["limit_min"] is not None and entry_time + timedelta(minutes=p["limit_min"]) < deadline:
        cutoff, reason_cut = entry_time + timedelta(minutes=p["limit_min"]), "time limit"
    last = None
    if bars is not None and len(bars):
        b = bars[(bars.index >= entry_time) & (bars.index + timedelta(minutes=1) <= now)]
        for ts, row in b.iterrows():
            if ts >= cutoff and not resting_only:
                return {"time": cutoff, "price": float(row["open"]), "reason": reason_cut}
            if row["low"] <= stop:
                return {"time": ts, "price": min(stop, float(row["open"])), "reason": "stop loss"}
            if row["high"] >= target:
                return {"time": ts, "price": target, "reason": "take profit"}
            last = float(row["close"])
    if now >= cutoff and last is not None and not resting_only:
        return {"time": cutoff, "price": last, "reason": reason_cut}
    return None


def trade_return(entry_quote, exit_level, cfg):
    """% return on a `max_trade_usd` bet bought at entry_quote and sold at exit_level, after all costs."""
    cost = (cfg["half_spread_pct"] + cfg["slippage_pct"]) / 100
    stake, fee = float(cfg["max_trade_usd"]), float(cfg["commission_usd"])
    shares = max(0.0, stake - fee) / (entry_quote * (1 + cost))
    proceeds = max(0.0, shares * exit_level * (1 - cost) - fee)
    return (proceeds / stake - 1) * 100


# ---------------- observations ----------------
def observe(scan_rows, now, cfg):
    """New observation rows for the best-scoring stocks (never Avoid, never stale)."""
    ok = [r for r in scan_rows if r["bucket"] != "AVOID" and r.get("f")
          and r["f"].get("quote_age_s", 1e9) <= cfg["max_quote_age_s"]]
    ok.sort(key=lambda r: r["score"], reverse=True)
    out = []
    for r in ok[: int(cfg["max_observations_per_run"])]:
        row = {"id": f"{clock.utc_text(now)}|{r['symbol']}", "ts": clock.utc_text(now), "date": str(clock.market_date(now)),
               "symbol": r["symbol"], "sector": r["sector"], "bucket": r["bucket"], "score": r["score"],
               "price": r["f"]["price"], "spy_price": r.get("spy_price"), "status": "open"}
        row.update({f"f_{k}": int(bool(r["flags"].get(k))) for k in FACTOR_KEYS})
        row.update({f"r_{p['key']}": None for p in EXIT_PLANS})
        out.append(row)
    return out


def resolve(obs, bars_by_symbol, now, cfg):
    """Fill in each plan's result where the bars now allow it. Observations nobody can resolve within 6 days expire."""
    if obs is None or obs.empty:
        return obs
    obs = obs.copy()
    plans = _plans(cfg)
    cost = (cfg["half_spread_pct"] + cfg["slippage_pct"]) / 100
    for i, r in obs.iterrows():
        if r.get("status") in ("done", "expired"):
            continue
        ts = pd.Timestamp(r["ts"], tz="UTC").to_pydatetime()
        dl = clock.deadline(ts, cfg)
        if dl is None:
            obs.at[i, "status"] = "expired"
            continue
        bars, done = bars_by_symbol.get(r["symbol"]), True
        for p in plans:
            col = f"r_{p['key']}"
            if pd.notna(r.get(col)):
                continue
            ex = simulate_exit(bars, ts, float(r["price"]) * (1 + cost), p, dl, now)
            if ex is None:
                done = False
            else:
                obs.at[i, col] = round(trade_return(float(r["price"]), ex["price"], cfg), 4)
        if done:
            obs.at[i, "status"] = "done"
        elif now - ts > timedelta(days=6):
            obs.at[i, "status"] = "expired"
    return obs


# ---------------- what he learns ----------------
def uncertainty(values, cfg=None):
    """`proof_se` standard errors of the mean (None with fewer than 2 values). Used for every verdict Milton makes."""
    cfg = cfg or settings.load()
    if len(values) < 2:
        return None
    return float(cfg["proof_se"]) * statistics.stdev(values) / len(values) ** 0.5


def _mean_unc(values, cfg=None):
    if not values:
        return None, None
    return statistics.mean(values), uncertainty(values, cfg)


def factor_stats(obs, cfg=None):
    """{factor: {"effect", "unc", "days", "n", "n_with"}}: effect in % return (with minus without, same day)."""
    out = {}
    have = obs is not None and not obs.empty and OUTCOME in obs
    res = obs[pd.to_numeric(obs[OUTCOME], errors="coerce").notna()] if have else pd.DataFrame()
    for k in FACTOR_KEYS:
        col, diffs = f"f_{k}", []
        n = n_with = 0
        if len(res) and col in res:
            sub = res[[col, OUTCOME, "date"]].copy()
            sub[OUTCOME] = pd.to_numeric(sub[OUTCOME])
            sub[col] = pd.to_numeric(sub[col], errors="coerce").fillna(0).astype(int)
            n, n_with = len(sub), int(sub[col].sum())
            for _, g in sub.groupby("date"):
                yes, no = g[g[col] == 1][OUTCOME], g[g[col] == 0][OUTCOME]
                if len(yes) and len(no):
                    diffs.append(float(yes.mean() - no.mean()))
        effect, unc = _mean_unc(diffs, cfg)
        out[k] = {"effect": effect if effect is not None else 0.0, "unc": unc, "days": len(diffs), "n": n, "n_with": n_with}
    return out


def buying_stats(obs, cfg=None):
    """factor_stats among Strong setups only: the choice he really has when he buys. Used for vetoes and ranking, live and
    in the shadows. What every Strong setup has (strong, above VWAP, rising) has nothing to compare with: no verdict."""
    if obs is None or obs.empty or "bucket" not in obs:
        return factor_stats(None, cfg)
    return factor_stats(obs[obs["bucket"] == "STRONGER"], cfg)


def verdict(fx, cfg):
    if not fx or fx.get("unc") is None or fx.get("days", 0) < cfg["learn_min_days"] or abs(fx["effect"]) <= fx["unc"]:
        return "Not sure yet"
    return "Helps" if fx["effect"] > 0 else "Hurts"


def plan_stats(obs, cfg=None):
    """{plan_key: {"mean", "unc", "days", "n"}} from resolved observations (average of daily averages)."""
    out = {}
    for p in EXIT_PLANS:
        col, daily = f"r_{p['key']}", []
        n = 0
        if obs is not None and not obs.empty and col in obs:
            vals = obs[["date", col]].copy()
            vals[col] = pd.to_numeric(vals[col], errors="coerce")
            vals = vals.dropna()
            n = len(vals)
            daily = [float(g[col].mean()) for _, g in vals.groupby("date")]
        m, u = _mean_unc(daily, cfg)
        out[p["key"]] = {"mean": m, "unc": u, "days": len(daily), "n": n}
    return out


def mode(closed_trades, cfg):
    return "practice" if closed_trades < int(cfg["practice_goal"]) else "learning"


def choose_plan(trades_opened, closed, plan_summary, cfg):
    """(plan, why) for the next buy."""
    plans = _plans(cfg)
    if mode(closed, cfg) == "practice":
        p = plans[trades_opened % len(plans)]
        return p, f"practice: trying every exit plan in turn ({p['name']})"
    every = max(2, int(cfg["explore_every"]))
    if trades_opened % every == every - 1:
        p = plans[(trades_opened // every) % len(plans)]
        return p, f"trying {p['name']} again to keep learning"
    ok = [(s["mean"] - s["unc"], p) for p in plans for s in [plan_summary.get(p["key"]) or {}]
          if s.get("unc") is not None and s.get("days", 0) >= cfg["learn_min_days"]]
    if not ok:
        return plans[2], "not enough evidence yet, so the default (Balanced)"
    low, p = max(ok, key=lambda x: x[0])
    return p, f"best so far: {p['name']} (cautious estimate {low:+.2f}% a trade)"


def veto(flags, stats, current_mode, cfg):
    """Factors that are true for this stock AND proven to hurt. Only used in learning mode."""
    if current_mode != "learning":
        return []
    return [k for k in FACTOR_KEYS if flags.get(k) and verdict(stats.get(k), cfg) == "Hurts"]


def bonus(flags, stats, cfg):
    """Extra ranking points: the sum of proven-helpful effects that are true for this stock."""
    return sum(stats[k]["effect"] for k in FACTOR_KEYS if flags.get(k) and verdict(stats.get(k), cfg) == "Helps")


def lesson(t, stats, closed_so_far, cfg=None):
    """A short, factual lesson after a closed trade. No made-up insight: only what happened and what is proven."""
    cfg = cfg or settings.DEFAULTS
    on = [FACTORS[k].lower() for k in FACTOR_KEYS if t.get("flags", {}).get(k)]
    text = f"{t['reason'].capitalize()} after {t['held_min']} min with the {t['plan']} plan ({t['return_pct']:+.2f}% after costs)."
    if on:
        text += " True when bought: " + "; ".join(on[:4]) + ("." if len(on) <= 4 else ", and more.")
    spy = t.get("spy_return_pct")
    if spy is not None:
        diff = t["return_pct"] - spy
        text += f" The market (SPY) moved {spy:+.2f}% meanwhile, so this trade {'beat' if diff >= 0 else 'trailed'} it by {abs(diff):.2f} points."
    proven = [f"{FACTORS[k].lower()} tends to {'help' if verdict(stats.get(k), cfg) == 'Helps' else 'hurt'}"
              for k in FACTOR_KEYS if t.get("flags", {}).get(k) and verdict(stats.get(k), cfg) != "Not sure yet"]
    if proven:
        text += " Fits what he has learned so far: " + "; ".join(proven) + "."
    text += " One trade proves little" + ("; he is still in practice mode." if mode(closed_so_far, cfg) == "practice" else ".")
    return text
