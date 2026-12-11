"""Fact Sheet Builder: free, deterministic, rule-based (no AI, nothing paid). At every check it turns the market data
into ONE fact sheet per stock. Strategies (strategy/decision_weigher.py) decide from the fact sheet only.

A FactSheet is a frozen dataclass. It can also be read like the old scanner dict (sheet["bucket"], sheet.get("f")),
so every older part of Milton keeps working unchanged (the equivalence test checks that).
Sheets are saved during every live sprint (to_dict / from_dict, plain JSON) so the evening shadow replay can decide
on EXACTLY what live Milton saw.

Facts NOT available from free data, so not on the sheet: the real bid-ask spread (yfinance bars and Finnhub's free
quote have no bid/ask; costs use the fixed half_spread_pct + slippage_pct) and SEC EDGAR filings (no feed yet).
"""
from dataclasses import asdict, dataclass, field
from datetime import timedelta

import pandas as pd

from trading import scanner

ORB_MIN = 15                     # opening range = the first 15 minutes of the session
FACTS = ["price", "quote_age_s", "day_pct", "gap_pct", "rvol", "range_pos", "range_pct", "mom_30", "vwap", "above_vwap",
         "avg_dollar_volume", "minutes_open", "orb_high", "orb_low", "orb_break"]


@dataclass(frozen=True)
class FactSheet:
    symbol: str
    name: str
    sector: str
    bucket: str                  # STRONGER / WEAK / VOLATILE / AVOID (the scanner's rules)
    why: str
    blockers: list
    score: int
    flags: dict                  # the yes/no factors Milton learns from
    facts: dict                  # the numbers (see FACTS); None = not known, never guessed
    f: dict = field(default=None, repr=False)        # the scanner's raw features (None if no data today)
    spy_price: float = None

    # read like the old scanner dict, so nothing else had to change
    def __getitem__(self, key):
        return getattr(self, key)

    def get(self, key, default=None):
        return getattr(self, key, default)

    def __contains__(self, key):
        return hasattr(self, key)

    def to_dict(self):
        d = asdict(self)
        if d["f"] is not None:
            d["f"] = {k: (str(v) if isinstance(v, pd.Timestamp) else v) for k, v in d["f"].items()}
        return d

    @classmethod
    def from_dict(cls, d):
        return cls(**{k: d.get(k) for k in cls.__dataclass_fields__})


def _orb(bars, now):
    """(high, low) of the opening range, once it has finished; else (None, None)."""
    day = scanner._today(bars, now)
    if day is None:
        return None, None
    first = day[day.index < day.index[0] + timedelta(minutes=ORB_MIN)]
    if day.index[0] + timedelta(minutes=ORB_MIN) > now or not len(first):
        return None, None
    return float(first["high"].max()), float(first["low"].min())


def build(md, now, cfg, universe=None, news=None):
    """One FactSheet per stock, in the scanner's order. Uses only bars that had started before `now`."""
    out = []
    for r in scanner.scan(md, now, cfg, universe, news=news):
        f = r["f"] or {}
        hi, lo = _orb(md["bars"].get(r["symbol"]), now)
        facts = {k: f.get(k) for k in FACTS[:12]}
        facts["above_vwap"] = None if not f else bool(f.get("above_vwap"))
        facts.update(orb_high=hi, orb_low=lo, orb_break=None if hi is None or not f else f["price"] > hi)
        out.append(FactSheet(symbol=r["symbol"], name=r["name"], sector=r["sector"], bucket=r["bucket"], why=r["why"],
                             blockers=list(r["blockers"]), score=r["score"], flags=r["flags"], facts=facts, f=r["f"],
                             spy_price=r["spy_price"]))
    return out
