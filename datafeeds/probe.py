"""Measures how old each free price source's quotes really are, and how often it works.

Each source is a small function  symbol -> (price, quote_time_as_epoch_seconds)  so tests can swap in fake ones.
Every request is made exactly ONCE (no hidden retries), so failures and rate limits are counted honestly.
Results are appended to data/quote_age_log.csv.  API keys are only read from environment variables and are
scrubbed from anything written to the log.
"""
import csv
import json
import os
import time
import urllib.error
import urllib.request
from collections import namedtuple
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from datafeeds import market_calendar

SYMBOLS = ["AAPL", "SPY", "MSFT", "NVDA"]    # big, busy stocks: they trade many times a second
ROUNDS, EVERY_S, PAUSE_S = 3, 45, 0.5        # 3 rounds, 45 s apart: ~4 requests/min per source, under every free limit
# ASSUMPTION to verify with real data: Stooq's time stamps are in Warsaw time.
STOOQ_TZ = "Europe/Warsaw"
FIELDS = ["run_at", "round", "symbol", "source", "fetched_at_utc", "kind", "price",
          "quote_time_utc", "age_seconds", "latency_ms", "error"]
# kind: ok | rate_limited | failed | not_configured

Source = namedtuple("Source", "fn env")      # env = name of the environment variable holding the API key, or None


class RateLimited(Exception):
    pass


def http_get(url, timeout=10, headers=None):
    req = urllib.request.Request(url, headers={"User-Agent": "milton-data-probe/1.0", **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


# ---- the sources ----
def src_yfinance(symbol):
    import yfinance as yf
    t = yf.Ticker(symbol)
    t.history(period="1d", interval="1m")         # fills in t.history_metadata
    meta = t.history_metadata
    qt = meta["regularMarketTime"]
    if hasattr(qt, "timestamp"):
        qt = qt.timestamp()
    return float(meta["regularMarketPrice"]), float(qt)


def src_finnhub(symbol):
    key = os.environ["FINNHUB_KEY"]
    # The key goes in a header, never in the address, so it cannot show up in an error message about the URL.
    d = json.loads(http_get(f"https://finnhub.io/api/v1/quote?symbol={symbol}", headers={"X-Finnhub-Token": key}))
    if not d.get("c"):
        raise ValueError(f"empty quote: {str(d)[:80]}")
    return float(d["c"]), (float(d["t"]) if d.get("t") else None)


def src_twelvedata(symbol):
    key = os.environ["TWELVEDATA_KEY"]
    d = json.loads(http_get(f"https://api.twelvedata.com/quote?symbol={symbol}&apikey={key}"))
    if d.get("code") == 429:
        raise RateLimited(str(d.get("message", "credit limit"))[:100])
    if d.get("status") == "error" or "close" not in d:
        raise ValueError(str(d.get("message", "bad response"))[:100])
    return float(d["close"]), (float(d["timestamp"]) if d.get("timestamp") else None)


def src_stooq(symbol):
    text = http_get(f"https://stooq.com/q/l/?s={symbol.lower()}.us&f=sd2t2c&h&e=csv")
    lines = [ln for ln in text.strip().splitlines() if ln]
    if len(lines) < 2 or not lines[0].lower().startswith("symbol"):
        raise ValueError("not a CSV: " + text[:80].replace("\n", " "))
    _sym, d, t, c = lines[1].split(",")[:4]
    if "N/D" in (d, t, c):
        raise ValueError("Stooq has no data (N/D)")
    dt = datetime.strptime(f"{d} {t}", "%Y-%m-%d %H:%M:%S").replace(tzinfo=ZoneInfo(STOOQ_TZ))
    return float(c), dt.timestamp()


def default_sources():
    return {"yfinance": Source(src_yfinance, None),
            "finnhub": Source(src_finnhub, "FINNHUB_KEY"),
            "twelvedata": Source(src_twelvedata, "TWELVEDATA_KEY"),
            "stooq": Source(src_stooq, None)}


# ---- measuring ----
def iso(epoch):
    return datetime.fromtimestamp(epoch, timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def scrub(text, secrets):
    for s in secrets:
        if s:
            text = text.replace(s, "***")
    return text


def classify(e):
    if isinstance(e, RateLimited):
        return "rate_limited"
    if isinstance(e, urllib.error.HTTPError) and e.code == 429:
        return "rate_limited"
    name, msg = type(e).__name__.lower(), str(e).lower()
    if "ratelimit" in name or "toomanyrequests" in name or "too many requests" in msg or "rate limit" in msg:
        return "rate_limited"
    return "failed"


def error_text(e, secrets):
    if isinstance(e, urllib.error.HTTPError):
        return f"HTTP {e.code}"
    return f"{type(e).__name__}: {scrub(str(e), secrets)[:100]}"


def _row(**kw):
    row = dict.fromkeys(FIELDS, "")
    row.update(kw)
    return row


def take_sample(run_at, rnd, symbol, name, fn, clock, secrets):
    t0 = clock()
    row = _row(run_at=run_at, round=rnd, symbol=symbol, source=name, fetched_at_utc=iso(t0))
    try:
        price, qt = fn(symbol)
        if price is None:
            raise ValueError("source returned no price")
        t1 = clock()
        row.update(kind="ok", price=price, latency_ms=round((t1 - t0) * 1000))
        if qt:
            row.update(quote_time_utc=iso(qt), age_seconds=round(t1 - qt, 1))
    except Exception as e:                         # a failed request is DATA, not a crash
        row.update(kind=classify(e), error=error_text(e, secrets))
    return row


def _append(log_path, rows):
    log_path = Path(log_path)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    fresh = not log_path.exists() or log_path.stat().st_size == 0
    with open(log_path, "ab+") as raw:
        if not fresh:
            raw.seek(-1, 2)
            if raw.read(1) != b"\n":               # a previous run was cut off mid-line: start a clean line
                raw.write(b"\n")
    with open(log_path, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
        if fresh:
            w.writeheader()
        w.writerows(rows)


def run_probe(sources, symbols, rounds, every_s, log_path, *, clock=time.time, sleep=time.sleep,
              pause_s=PAUSE_S, environ=None):
    environ = os.environ if environ is None else environ
    secrets = [environ.get(s.env) for s in sources.values() if s.env]
    run_at = iso(clock())
    active, rows = {}, []
    for name, s in sources.items():
        if s.env and not environ.get(s.env):
            row = _row(run_at=run_at, source=name, fetched_at_utc=iso(clock()), kind="not_configured",
                       error=f"{s.env} not set")
            rows.append(row)
            _append(log_path, [row])
        else:
            active[name] = s
    for rnd in range(1, rounds + 1):
        for sym in symbols:
            for name, s in active.items():
                row = take_sample(run_at, rnd, sym, name, s.fn, clock, secrets)
                rows.append(row)
                _append(log_path, [row])           # written one by one, so a cancelled run keeps what it measured
                sleep(pause_s)
        if rnd < rounds:
            sleep(every_s)
    return rows


def run_if_open(now_utc, sources, symbols, rounds, every_s, log_path, **kw):
    ok, why = market_calendar.probe_window(now_utc)
    if not ok:
        return False, why
    rows = run_probe(sources, symbols, rounds, every_s, log_path, **kw)
    return True, f"Measured {len(rows)} request(s)."
