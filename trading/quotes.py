"""Second-opinion prices. Milton never buys on one unconfirmed number: before every buy, an independent free source
must agree with the yfinance price within `max_price_gap_pct`.

Sources: Finnhub and Twelve Data (only if their free API keys are set as GitHub secrets). The freshest answer is used,
and the trader rejects it if it is older than `max_quote_age_s`: a stale price is not a confirmation.
Stooq is NOT used: it has no trustworthy timestamp (its time zone is an unverified assumption), and on the first real
day it answered "HTTP 404" (not found) to every request from GitHub.
"""
import time
import os

from datafeeds import probe


def _sources():
    out = []
    for name in ("finnhub", "twelvedata"):
        s = probe.default_sources()[name]
        if s.env is None or os.environ.get(s.env):
            out.append((name, s.fn))
    return out


def confirm(symbol, price):
    """(source_name, other_price, age_seconds or None) from the freshest source that answered. Raises if none did."""
    errors, answers = [], []
    for name, fn in _sources():
        try:
            other, qt = fn(symbol)
            if other:
                answers.append((name, float(other), (time.time() - float(qt)) if qt else None))
        except Exception as e:                       # one failed source is fine; try the next
            errors.append(f"{name}: {type(e).__name__}")
    if not answers:
        raise ConnectionError("no second source answered (" + (", ".join(errors) or "no API key set") + ")")
    return min(answers, key=lambda a: float("inf") if a[2] is None else a[2])


def gap_pct(a, b):
    return abs(a - b) / b * 100 if b else float("inf")
