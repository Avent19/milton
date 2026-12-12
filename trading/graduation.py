"""Graduation: when may a shadow strategy replace part of Milton? Only when ALL of these hold:
  1. at least `graduation_min_days` (30) market days of shadow results,
  2. at least `graduation_min_trades` (25) closed trades (a shadow that rarely trades cannot graduate on a few lucky ones),
  3. it beat Milton as he is now (A) by more than `graduation_se` (2.0) standard errors, comparing the SAME days
     (daily dollars after spread and slippage: shadow minus A),
  4. AND it beat random entries (E, averaged over every seed) by more than 2.0 standard errors the same way,
  5. AND the owner approves it by hand. Nothing here changes Milton: "ready" only means "ask the owner".

Honest warning (simulated Dec 12 with 4 candidates B, C, D, G that have NO real edge): a lucky "ready" at day 30
happens about 3-4% of the time; checking every day from day 30 to day 90 raises that to about 14%. (3 candidates:
about 3% / 12% in the same simulation.) That is why approval stays manual.
"""
import statistics

import pandas as pd

CANDIDATES = ["B", "C", "D", "G"]


def _edge(diffs, cfg):
    """(mean, margin): margin = graduation_se standard errors of the mean of the daily differences."""
    if len(diffs) < 2:
        return (statistics.mean(diffs) if diffs else None), None
    return statistics.mean(diffs), float(cfg["graduation_se"]) * statistics.stdev(diffs) / len(diffs) ** 0.5


def _daily(daily):
    """{shadow: Series of $ per date}; E is the average over its seeds."""
    d = daily.copy()
    d["pnl_usd"] = pd.to_numeric(d["pnl_usd"], errors="coerce").fillna(0.0)
    return {k: g.groupby(g["date"].astype(str))["pnl_usd"].mean() for k, g in d.groupby("shadow")}


def _closed(trades, key):
    if trades is None or not len(trades):
        return 0
    return int((trades["shadow"] == key).sum())


def compare(x, base, cfg):
    """Paired daily differences x - base over the days both have: {"days", "mean", "margin", "better"}."""
    if x is None or base is None:
        return {"days": 0, "mean": None, "margin": None, "better": False}
    both = pd.concat([x, base], axis=1, join="inner").dropna()
    diffs = [float(v) for v in (both.iloc[:, 0] - both.iloc[:, 1])]
    mean, margin = _edge(diffs, cfg)
    return {"days": len(diffs), "mean": mean, "margin": margin,
            "better": mean is not None and margin is not None and mean - margin > 0}


def status(daily, trades, cfg, spy=None):
    """{shadow: {"status", "text", "days", "closed", "vs_a", "vs_e", "vs_spy", "pnl"}} for every shadow on file.
    Status: "too early" (shown as "Too early to tell") until 30 days AND 25 closed trades, for A too."""
    per = _daily(daily) if daily is not None and len(daily) else {}
    spy_s = (pd.to_numeric(spy["pnl_usd"], errors="coerce").groupby(spy["date"].astype(str)).sum()
             if spy is not None and len(spy) else None)
    a, e = per.get("A"), per.get("E")
    need_d, need_t = int(cfg["graduation_min_days"]), int(cfg["graduation_min_trades"])
    out = {}
    for key, series in per.items():
        days = len(series)
        closed = _closed(trades, key)
        if key == "E":
            closed = round(closed / max(1, daily[daily["shadow"] == "E"]["seed"].nunique()))
        vs_a, vs_e = compare(series, a, cfg), compare(series, e, cfg)
        row = {"days": days, "closed": closed, "vs_a": vs_a, "vs_e": vs_e, "vs_spy": compare(series, spy_s, cfg),
               "pnl": float(series.sum()), "need_days": need_d, "need_trades": need_t}
        early = days < need_d or closed < need_t
        miss = ([f"day {days} of {need_d}"] if days < need_d else []) + \
               ([f"{closed} of {need_t} closed trades"] if closed < need_t else [])
        if key in ("E", "F"):
            row.update(status="baseline", text="A baseline to beat, never a candidate.")
        elif early:
            row.update(status="too early", text="Too early to tell: " + "; ".join(miss) + ".")
        elif key == "A":
            row.update(status="control", text="The control. " + (
                "Better than random entries (more than 2 standard errors)." if vs_e["better"] else
                "Not shown to be better than random entries."))
        elif vs_a["better"] and vs_e["better"]:
            row.update(status="ready", text="Beat Milton and random entries by more than 2 standard errors. "
                                            "Ready to graduate: needs your approval.")
        else:
            miss = [n for n, ok in (("Milton (A)", vs_a["better"]), ("random entries (E)", vs_e["better"])) if not ok]
            row.update(status="not better", text="Not clearly better than " + " or ".join(miss) + " yet.")
        out[key] = row
    return out
