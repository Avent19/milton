"""Second-opinion prices. Milton never buys on one unconfirmed number: before every buy, an independent free source
must agree with the yfinance price within `max_price_gap_pct`.

Sources tried, in order: Finnhub and Twelve Data (only if their free API keys are set as GitHub secrets), then Stooq
(no key). The first one that answers is used. Only the PRICE is compared: Stooq's time zone is still an unverified
assumption (see datafeeds/probe.py), so its timestamps are not trusted for age.
"""
import os

from datafeeds import probe


def _sources():
    out = []
    for name in ("finnhub", "twelvedata", "stooq"):
        s = probe.default_sources()[name]
        if s.env is None or os.environ.get(s.env):
            out.append((name, s.fn))
    return out


def confirm(symbol, price):
    """(source_name, other_price). Raises if no second source answered."""
    errors = []
    for name, fn in _sources():
        try:
            other, _qt = fn(symbol)
            if other:
                return name, float(other)
        except Exception as e:                       # one failed source is fine; try the next
            errors.append(f"{name}: {type(e).__name__}")
    raise ConnectionError("no second source answered (" + ", ".join(errors) + ")")


def gap_pct(a, b):
    return abs(a - b) / b * 100 if b else float("inf")
