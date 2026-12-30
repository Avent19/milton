"""Shadow tests: seven frozen strategies replayed every market day on exactly the same fact sheets, each with its own
pretend account. Nothing here trades, writes to the journal or changes Milton's observations: it only keeps score.

  A  Milton as he is now (the control): his rule, his planned window, his news focus.
  B  Milton without the news focus: same rule and window, the whole watchlist.
  C  Milton always at the Open: same rule and focus, but always the Open window (8:35 CT).
  D  Intraday dip-buyer: a different rule (rules.DIP), planned window, whole watchlist.
  E  Random entries: at every check where A buys k stocks, each of `shadow_random_seeds` coin-flippers buys k RANDOM
     stocks from the same pool A chose from (Strong or Weak only: never Volatile or Avoid, which Milton may not buy), with the same exit plan, size limits and costs. Many seeds, so one lucky
     coin flip cannot set the bar. Their average is the "luck" baseline.
  G  Milton with Z-score ranking: A's filter, focus, exits and sizes, but candidates ranked by an equal-weight
     composite of cross-sectional z-scores (day %, relative volume, range position, 30-min momentum).
  F  Cash: does nothing, earns nothing. A strategy that cannot beat F after costs is worse than doing nothing.

HONEST REPLAY. The replay runs in the after-close review. At each check (every `check_every_min` minutes) it only uses
bars that had started before that moment, exactly like the review; stops and targets use the later bars (that is the
outcome). Costs: the same spread + slippage both ways as every real trade. What it CANNOT copy from real trading:
no second-source (Finnhub) price check, no late GitHub starts, and no circuit breaker (bets are only $25 a day).
So A is "Milton on a perfect day"; every shadow gets the same perfect day, which keeps the comparison fair.

Each day A begins with live Milton's own trade counts, so it uses the same exit plans as he did.

Each strategy is FROZEN at `VERSION`: change a rule and you must raise VERSION, and the scores start again.
Files: data/shadows/trades.csv (every pretend trade), data/shadows/daily.csv (one row per day, shadow and seed).
"""
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from core.io import write_csv
from analyst import fact_sheet
from strategy import decision_weigher as rules
from trading import brain, clock, execution, risk, sprint

VERSION = 4            # 4 (Dec 31): lock-out and clock fixes, all start fresh. 3 (Dec 12): shadow G (Z-score ranking) added, all start fresh. 2 (Dec 11): decisions from live Milton's saved fact sheets when they exist
START = date(2026, 12, 31)       # version 4 scores no day before this one (older days were traded by older rules)
DATA = Path("data")
DIR = DATA / "shadows"
SHADOWS = {
    "A": {"name": "Milton as he is now", "rule": rules.MILTON, "window": None, "focus": True,
          "about": "The control: Milton's Strong-setup rule, the planned window and the plan's news focus."},
    "B": {"name": "Milton without the news focus", "rule": rules.MILTON, "window": None, "focus": False,
          "about": "Same rule and window, but the whole watchlist: does the news focus help?"},
    "C": {"name": "Milton always at the Open", "rule": rules.MILTON, "window": "open", "focus": True,
          "about": "Same rule and focus, always the Open window: does choosing the window help?"},
    "D": {"name": "Intraday dip-buyer", "rule": rules.DIP, "window": None, "focus": False,
          "about": "The opposite style: buys stocks that are up on the day but pulled back in the last 30 minutes."},
    "E": {"name": "Random entries", "rule": None, "window": None, "focus": True,
          "about": "Buys random stocks at the same moments as A, with A's exit plans and costs. The luck baseline."},
    "G": {"name": "Milton with Z-score ranking", "rule": rules.ZSCORE, "window": None, "focus": True,
          "about": "Same Strong-setup filter, news focus, and risk limits as A, but ranks stocks using cross-sectional "
                   "Z-scores across the watchlist."},
    "F": {"name": "Cash", "rule": None, "window": None, "focus": False,
          "about": "Does nothing. Anything that cannot beat cash after costs is worse than not trading."},
}
TRADE_COLS = ["version", "date", "shadow", "seed", "symbol", "sector", "plan_key", "entry_time", "entry_quote",
              "entry_fill", "qty", "stake", "exit_time", "exit_level", "exit_fill", "proceeds", "pnl_usd", "return_pct", "reason", "window"]
SPY_COLS = ["version", "date", "window", "basis", "entry_time", "exit_time", "pnl_usd"]
DAILY_COLS = ["version", "date", "shadow", "seed", "window", "basis", "trades_opened", "trades_closed", "pnl_usd"]


def _read(path, cols):
    try:
        df = pd.read_csv(path)
    except (OSError, ValueError, pd.errors.EmptyDataError):
        return pd.DataFrame(columns=cols)
    for c in cols:
        if c not in df:
            df[c] = None
    return df[cols]


def read():
    """(trades, daily, spy) of the current VERSION only."""
    t, d, s = _read(DIR / "trades.csv", TRADE_COLS), _read(DIR / "daily.csv", DAILY_COLS), _read(DIR / "spy.csv", SPY_COLS)
    v = lambda df: df[pd.to_numeric(df["version"]) == VERSION]
    return v(t), v(d), v(s)


class Account:
    """One shadow's pretend account for one day (day trading: it starts with `start_cash` and ends flat)."""
    def __init__(self, key, seed, cfg, window, opened_before, closed_before):
        self.key, self.seed, self.cfg, self.window = key, seed, cfg, window
        self.cash = float(cfg["start_cash"])
        self.open, self.done = [], []
        self.opened, self.closed = opened_before, closed_before          # counts over earlier days (practice/learning)

    def held(self):
        return {p["symbol"] for p in self.open}

    def size(self, sym, sector):
        df = pd.DataFrame([{k: p[k] for k in ("symbol", "sector", "stake", "qty")} | {"qty_open": p["qty"]}
                           for p in self.open], columns=["symbol", "sector", "stake", "qty", "qty_open"])
        size, _ = risk.allowed_size(float(self.cfg["max_trade_usd"]), sym, sector, df, self.cash, 0.0,
                                    float(self.cfg["sizing_capital"]), self.cfg)
        return size if size >= float(self.cfg["min_trade_usd"]) else 0.0

    def buy(self, sheet, plan, t, size, quote):
        b = execution.sim_buy(size, quote, self.cfg)
        self.cash -= size
        self.opened += 1
        t = t.replace(microsecond=0)                 # live Milton stores whole seconds: same time limit, same first bar
        self.open.append({"symbol": sheet["symbol"], "sector": sheet["sector"], "plan": plan, "entry_time": t,
                          "entry_quote": quote, "entry_fill": b["fill_price"], "qty": b["shares"], "stake": size})

    def sell(self, p, level, when, reason):
        s = execution.sim_sell(p["qty"], level, self.cfg)
        self.cash += s["proceeds"]
        self.closed += 1
        self.open.remove(p)
        self.done.append({"version": VERSION, "shadow": self.key, "seed": self.seed, "symbol": p["symbol"],
                          "sector": p["sector"], "plan_key": p["plan"]["key"], "entry_time": clock.utc_text(p["entry_time"]),
                          "entry_quote": p["entry_quote"], "entry_fill": p["entry_fill"], "qty": round(p["qty"], 8), "stake": p["stake"],
                          "exit_time": clock.utc_text(pd.Timestamp(when).to_pydatetime()),
                          "exit_level": level, "exit_fill": s["fill_price"], "proceeds": round(s["proceeds"], 6),
                          "pnl_usd": round(s["proceeds"] - p["stake"], 6),
                          "return_pct": round((s["proceeds"] / p["stake"] - 1) * 100, 4), "reason": reason})


def _last(bars, t):
    """Close of the newest bar that had started before t (the scanner's view), or None."""
    if bars is None or not len(bars):
        return None
    b = bars[bars.index < t]
    return float(b["close"].iloc[-1]) if len(b) else None


def _exits(acc, md, t, deadline, flatten, prices=None):
    """Stops and targets from the finished 1-minute bars; time limits and the end of the sprint sell at the price on
    this check's fact sheet (what live Milton would have used), or the newest bar if there is no sheet price."""
    for p in list(acc.open):
        bars = md["bars"].get(p["symbol"])
        ex = brain.simulate_exit(bars, p["entry_time"], p["entry_fill"], p["plan"], deadline, t, resting_only=True)
        if ex:
            acc.sell(p, ex["price"], ex["time"], ex["reason"])
            continue
        lim = p["plan"]["limit_min"]
        reason = ("time limit" if lim is not None and t >= p["entry_time"] + timedelta(minutes=lim)
                  else "end of the sprint" if flatten else None)
        if reason:
            price = (prices or {}).get(p["symbol"])
            price = price if price is not None else _last(bars, t)
            acc.sell(p, price if price is not None else p["entry_fill"], t, reason)


def _can_buy(t, start, end, deadline, opens, cfg, flatten):
    stop = timedelta(minutes=float(cfg["stop_buying_before_end_min"]))
    return not flatten and t >= max(start, opens + clock.AFTER_OPEN) and t < min(end, deadline) - stop


def _obs_before(day):
    files = sorted((DATA / "observations").glob("*.csv")) if (DATA / "observations").exists() else []
    obs = pd.concat([pd.read_csv(p) for p in files], ignore_index=True) if files else pd.DataFrame()
    return obs[obs["date"].astype(str) < str(day)] if len(obs) and "date" in obs else obs   # no peeking at later days


def _counts(trades, key, seed, start, live=None):
    """(opened, closed) a shadow begins the day with. A copies live Milton's own counts, so it picks the same exit plans.
    The others rotate on their own trades since `start`, but leave practice mode on the same day as live Milton."""
    if live and key == "A":
        return live
    n = start + (int(((trades["shadow"] == key) & (pd.to_numeric(trades["seed"]) == seed)).sum()) if len(trades) else 0)
    return n, live[1] if live else n           # every shadow trade is closed the same day


def live_counts(day):
    """Live Milton's (opened, closed) trade counts before `day` began, or None if there is no trade list."""
    try:
        t = pd.read_csv(DATA / "milton_trades.csv")
        before = lambda col: int((pd.to_datetime(t[col], utc=True, errors="coerce").dt.tz_convert(clock.ET).dt.date
                                  .astype(str).pipe(lambda x: (x < str(day)) & t[col].notna())).sum())
        return before("opened_at"), before("closed_at")
    except (OSError, ValueError, KeyError, pd.errors.EmptyDataError):
        return None


def load_record(day):
    """The fact sheets live Milton saved during that day's sprint: [(time, flatten, sheets, confirms)], or []."""
    import gzip
    path = DATA / "sprints" / "sheets" / f"{day}.jsonl.gz"
    out = []
    try:
        with gzip.open(path, "rt", encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    r = json.loads(line)
                    out.append((datetime.fromisoformat(r["t"]), bool(r["flatten"]),
                                [fact_sheet.FactSheet.from_dict(x) for x in r["sheets"]], r.get("confirms") or {}))
    except (OSError, ValueError, EOFError):
        return []
    return sorted(out, key=lambda x: x[0])


def _buy_price(sheet, confirms):
    """(price, ok). Live Milton pays the WORSE of the two prices; a failed live price check blocks every shadow
    (it is a data problem at that moment, not a strategy choice). Stocks live Milton did not check: the sheet price."""
    c = confirms.get(sheet.symbol)
    if c is None:
        return sheet.facts["price"], True
    if not c.get("ok"):
        return None, False
    return max(sheet.facts["price"], c["p2"]), True


def replay(day, md, cfg, plan, universe=None, obs=None, history=None, record=None, start=0, live_now=None):
    """All shadows for one market day. Returns (trade rows, daily rows, spy row). Pure: reads and writes no files.
    `record` = live Milton's saved fact sheets (load_record). Shadows trading the PLANNED window decide on those, at
    the same moments as live Milton; a shadow in another window (C on a non-Open day) uses the evening bars."""
    s = clock.session(datetime(day.year, day.month, day.day, 12, 0, tzinfo=clock.ET))
    if s is None:
        return [], [], None
    deadline = clock.deadline(s[0], cfg)
    news = plan.get("news") if plan.get("news_ok") else None
    focus = [f["symbol"] if isinstance(f, dict) else f for f in plan.get("focus") or []] or None
    stats, plans = brain.buying_stats(obs, cfg), brain.plan_stats(obs, cfg)
    history = history if history is not None else pd.DataFrame(columns=TRADE_COLS)
    seeds = int(cfg["shadow_random_seeds"])
    planned = plan.get("window") or sprint.DEFAULT

    accounts, windows = {}, {}
    for key, sh in SHADOWS.items():
        w = sh["window"] or planned
        windows[key] = w
        for seed in (range(seeds) if key == "E" else [-1]):
            accounts[(key, seed)] = Account(key, seed, cfg, w, *_counts(history, key, seed, start, live_now))
    bounds = {k: sprint.bounds(w, day, cfg) for k, w in windows.items()}
    live = {t: (fl, sh, cf) for t, fl, sh, cf in (record or [])}
    basis = {k: "live record" if live and windows[k] == planned else "evening bars" for k in SHADOWS}

    step = timedelta(minutes=float(cfg["check_every_min"]))
    checks = {}                                                 # time -> {shadow: flatten}
    for k, b in bounds.items():
        if not b:
            continue
        if basis[k] == "live record":
            for t, (fl, _, _) in live.items():
                checks.setdefault(t, {})[k] = fl
        else:
            t = b[0]
            while t < b[1]:
                checks.setdefault(t, {})[k] = False
                t += step
            checks.setdefault(b[1], {})[k] = True
    rngs = {seed: np.random.default_rng([VERSION, day.toordinal(), seed]) for seed in range(seeds)}
    spy_in = spy_out = None

    for t in sorted(checks):
        built = None
        a_buys = []
        for key in SHADOWS:
            if key not in checks[t] or key in ("E", "F"):
                continue
            acc, b, flatten = accounts[(key, -1)], bounds[key], checks[t][key]
            if basis[key] == "live record":
                sheets, confirms = live[t][1], live[t][2]
            else:
                built = built or fact_sheet.build(md, t, cfg, universe, news=news)
                sheets, confirms = built, {}
            prices = {x.symbol: x.facts["price"] for x in sheets}
            _exits(acc, md, t, deadline, flatten, prices)
            if key == "A":
                spy = next((x.spy_price for x in sheets if x.spy_price), None)
                if spy and spy_in is None and _can_buy(t, b[0], b[1], deadline, s[0], cfg, flatten):
                    spy_in = (t, spy)
                if spy and flatten:
                    spy_out = (t, spy)
            if not _can_buy(t, b[0], b[1], deadline, s[0], cfg, flatten):
                continue
            mode = brain.mode(acc.closed, cfg)
            got = 0
            for r in rules.candidates(sheets, SHADOWS[key]["rule"], acc.held(), focus if SHADOWS[key]["focus"] else None,
                                      stats, cfg):
                if got >= int(cfg["max_new_buys_per_run"]):
                    break
                if SHADOWS[key]["rule"] in (rules.MILTON, rules.ZSCORE) and brain.veto(r.flags, stats, mode, cfg):
                    continue                                   # Milton skips what he has learned hurts
                if r.facts["quote_age_s"] > cfg["max_quote_age_s"]:
                    continue
                size = acc.size(r.symbol, r.sector)
                if not size:
                    continue
                price, ok = _buy_price(r, confirms)
                if not ok:
                    continue
                p, _ = rules.exit_rules(acc.opened, acc.closed, plans, cfg)
                acc.buy(r, p, t, size, price)
                got += 1
                if key == "A":
                    a_buys.append(p)
        if "E" in checks[t]:
            flatten = checks[t]["E"]
            if basis["E"] == "live record":
                sheets, confirms = live[t][1], live[t][2]
            else:
                built = built or fact_sheet.build(md, t, cfg, universe, news=news)
                sheets, confirms = built, {}
            prices = {x.symbol: x.facts["price"] for x in sheets}
            pool = [r for r in sheets if r.bucket in ("STRONGER", "WEAK") and r.facts["quote_age_s"] <= cfg["max_quote_age_s"]
                    and (not focus or r.symbol in focus)]
            for seed in range(seeds):
                acc = accounts[("E", seed)]
                _exits(acc, md, t, deadline, flatten, prices)
                for p in a_buys:                               # same moment, same exit plan, random stock
                    free = [r for r in pool if r.symbol not in acc.held()]
                    if not free:
                        break
                    r = free[int(rngs[seed].integers(len(free)))]
                    size = acc.size(r.symbol, r.sector)
                    price, ok = _buy_price(r, confirms)
                    if size and ok:
                        acc.buy(r, p, t, size, price)

    trades, daily = [], []
    for (key, seed), acc in accounts.items():
        for p in list(acc.open):                               # safety: nothing is ever carried overnight
            acc.sell(p, _last(md["bars"].get(p["symbol"]), deadline) or p["entry_fill"], deadline, "end of the day")
        for row in acc.done:
            trades.append(dict(row, date=str(day), window=windows[key]))
        daily.append({"version": VERSION, "date": str(day), "shadow": key, "seed": seed, "window": windows[key],
                      "basis": basis[key], "trades_opened": len(acc.done), "trades_closed": len(acc.done),
                      "pnl_usd": round(sum(r["pnl_usd"] for r in acc.done), 6)})
    spy_row = None
    if spy_in and spy_out:                                     # benchmark: one bet in SPY held through A's window
        stake = float(cfg["max_trade_usd"])
        b = execution.sim_buy(stake, spy_in[1], cfg)
        out = execution.sim_sell(b["shares"], spy_out[1], cfg)
        spy_row = {"version": VERSION, "date": str(day), "window": planned, "basis": basis["A"],
                   "entry_time": clock.utc_text(spy_in[0]), "exit_time": clock.utc_text(spy_out[0]),
                   "pnl_usd": round(out["proceeds"] - stake, 6)}
    return trades, daily, spy_row


def run_day(day, md, cfg, plan, universe=None):
    """Replay `day` once (skipped if already scored, or if a LATER day already is: days are scored in order).
    Returns True if it was scored now."""
    if day < START:
        return False
    trades, daily = _read(DIR / "trades.csv", TRADE_COLS), _read(DIR / "daily.csv", DAILY_COLS)
    mine = daily[pd.to_numeric(daily["version"]) == VERSION]
    if len(mine) and str(day) <= str(mine["date"].astype(str).max()):
        return False
    hist = trades[pd.to_numeric(trades["version"]) == VERSION]
    first = str(mine["date"].astype(str).min()) if len(mine) else str(day)
    new_t, new_d, spy = replay(day, md, cfg, plan, universe, obs=_obs_before(day), history=hist,
                               record=load_record(day), start=(live_counts(first) or (0, 0))[0], live_now=live_counts(day))
    DIR.mkdir(parents=True, exist_ok=True)
    if new_t or not (DIR / "trades.csv").exists():
        write_csv(pd.concat([trades, pd.DataFrame(new_t, columns=TRADE_COLS)], ignore_index=True)[TRADE_COLS],
                  DIR / "trades.csv")
    write_csv(pd.concat([daily, pd.DataFrame(new_d, columns=DAILY_COLS)], ignore_index=True)[DAILY_COLS], DIR / "daily.csv")
    if spy:
        write_csv(pd.concat([_read(DIR / "spy.csv", SPY_COLS), pd.DataFrame([spy])], ignore_index=True)[SPY_COLS],
                  DIR / "spy.csv")
    return True


def plan_for(day):
    """That day's own plan file, or None (no plan: the day cannot be shadow-tested, A has nothing to copy)."""
    for path in (DATA / "plans" / f"{day}.json", DATA / "day_plan.json"):
        try:
            p = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if p.get("date") == str(day):
            return p
    return None
