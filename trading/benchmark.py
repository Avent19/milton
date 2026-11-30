"""The scoreboard: Milton vs. just holding SPY (the S&P 500 fund), counted from his own files.

Two comparisons:
 1. Account: Milton's account value vs. putting the same money into SPY at the same moment and holding it.
    SPY pays the same buying cost Milton pays (half-spread + slippage), so neither side gets a free ride.
 2. Per trade (the real test of skill): each closed trade's return minus what SPY did over the same minutes.
    The verdict follows the brain's honesty rule: under 30 trades "Too early to tell"; after that "Ahead" or
    "Behind" only when the average edge is bigger than its uncertainty (`proof_se` = 3.5 standard errors).
"""
import statistics

import pandas as pd

from trading.brain import uncertainty

MIN_TRADES = 30


def scoreboard(equity, trades, cfg):
    out = {"available": False, "trades": 0, "beat": 0, "edge": None, "unc": None, "verdict": "Too early to tell"}
    if equity is not None and len(equity) and "spy" in equity:
        e = equity.copy()
        e["spy"] = pd.to_numeric(e["spy"], errors="coerce")
        e["equity"] = pd.to_numeric(e["equity"], errors="coerce")
        e = e[e["spy"].notna() & (e["spy"] > 0)].reset_index(drop=True)
        if len(e):
            cost = 1 + (cfg["half_spread_pct"] + cfg["slippage_pct"]) / 100
            base, spy0 = float(e["equity"].iloc[0]), float(e["spy"].iloc[0]) * cost
            spy_line = [base * float(s) / spy0 for s in e["spy"]]
            out.update(available=True, since=str(e["ts"].iloc[0]), milton_line=[float(x) for x in e["equity"]],
                       spy_line=spy_line, milton_pct=(float(e["equity"].iloc[-1]) / base - 1) * 100,
                       spy_pct=(spy_line[-1] / base - 1) * 100)
            out["diff_pts"] = out["milton_pct"] - out["spy_pct"]
    if trades is not None and len(trades) and {"status", "return_pct", "spy_return_pct"} <= set(trades.columns):
        t = trades[trades["status"] == "closed"]
        r = pd.to_numeric(t["return_pct"], errors="coerce")
        s = pd.to_numeric(t["spy_return_pct"], errors="coerce")
        ex = (r - s)[r.notna() & s.notna()].tolist()
        if ex:
            out.update(trades=len(ex), beat=sum(x > 0 for x in ex), edge=statistics.mean(ex),
                       unc=uncertainty(ex, cfg))
            if len(ex) >= MIN_TRADES and out["unc"] is not None:
                if out["edge"] - out["unc"] > 0:
                    out["verdict"] = "Ahead of SPY"
                elif out["edge"] + out["unc"] < 0:
                    out["verdict"] = "Behind SPY"
                else:
                    out["verdict"] = "No clear difference"
    return out
