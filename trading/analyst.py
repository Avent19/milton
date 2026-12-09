"""The analyst: a free, deterministic, rule-based helper (no AI, nothing paid). At every check it gathers and checks
the information and hands over one FACT SHEET per stock; strategies (trading/rules.py) only weigh fact sheets.

A fact sheet is the scanner's row (unchanged, so Milton's decisions are identical: tests/test_equivalence.py) plus a
flat "facts" dict with every number and yes/no fact in one place:
  price, quote_age_s (how old the price is), day_pct, gap_pct, rvol (volume vs normal), range_pos (0 = day's low,
  1 = day's high), range_pct, mom_30 (% change over 30 minutes), above_vwap, avg_dollar_volume, minutes_open,
  bucket / why / blockers / score (the scanner's verdict), and factor_* (the yes/no factors, news included).
"""
from trading import scanner

FACTS = ["symbol", "sector", "bucket", "why", "blockers", "score", "price", "quote_age_s", "day_pct", "gap_pct", "rvol",
         "range_pos", "range_pct", "mom_30", "above_vwap", "avg_dollar_volume", "minutes_open"]


def facts(row):
    f = row.get("f") or {}
    out = {"symbol": row["symbol"], "sector": row["sector"], "bucket": row["bucket"], "why": row["why"],
           "blockers": list(row.get("blockers") or []), "score": row["score"]}
    for k in FACTS[6:]:
        out[k] = f.get(k)
    for k, v in (row.get("flags") or {}).items():
        out["factor_" + k] = bool(v)
    return out


def fact_sheets(md, now, cfg, universe=None, news=None):
    """One fact sheet per stock, using only the bars known at `now` (the scanner guarantees that)."""
    rows = scanner.scan(md, now, cfg, universe, news=news)
    for r in rows:
        r["facts"] = facts(r)
    return rows
