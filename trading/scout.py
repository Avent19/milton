"""The morning scout: before the open, Milton counts each stock's news headlines and chooses today's sprint window.

News: Finnhub's free "company news" (needs the FINNHUB_KEY secret; up to 60 requests a minute, he makes ~33).
Only a COUNT of headlines from the last 24 hours is used ("is this stock in the news?"). Understanding whether news is
good or bad would need a paid AI service, which breaks the free-only rule. A failed lookup is "unknown", never zero.
The API key is never written to any file.

Plan: data/day_plan.json (today's, read by the sprint and shown on Milton's Brain page). Every report is ALSO kept in
data/scout/YYYY-MM-DD.json, so the history is never lost and a caught-up review uses that day's own news.
"""
import json
import os
import time
from datetime import timedelta
from pathlib import Path

import pandas as pd

from core.io import write_text
from datafeeds import market_data, probe
from trading import clock, settings, sprint

DATA = Path("data")
PLAN = DATA / "day_plan.json"


def finnhub_news(key):
    def get(symbol, start, end):
        url = f"https://finnhub.io/api/v1/company-news?symbol={symbol}&from={start}&to={end}&token={key}"
        return json.loads(probe.http_get(url, timeout=15))
    return get


def count_news(symbols, now, getter, pause=1.1):
    """{symbol: headlines published in the 24 hours before `now`}. Failed lookups are left out (unknown)."""
    lo, hi = (now - timedelta(hours=24)).timestamp(), now.timestamp()
    start, end = str((now - timedelta(days=2)).date()), str(now.date())
    out = {}
    for i, sym in enumerate(symbols):
        if i and pause:
            time.sleep(pause)                           # stay well under Finnhub's free limit
        try:
            items = getter(sym, start, end) or []
        except Exception:                               # the error text is NOT kept: it could contain the key
            continue
        out[sym] = sum(1 for it in items if isinstance(it, dict) and lo <= float(it.get("datetime") or 0) <= hi)
    return out


def load_plan():
    try:
        return json.loads(PLAN.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _obs():
    files = sorted((DATA / "observations").glob("*.csv")) if (DATA / "observations").exists() else []
    return pd.concat([pd.read_csv(p) for p in files], ignore_index=True) if files else pd.DataFrame()


def run(now, news_getter=None, universe=None, cfg=None, environ=None):
    cfg, universe = cfg or settings.load(), universe or market_data.UNIVERSE
    environ = os.environ if environ is None else environ
    if news_getter is None and environ.get("FINNHUB_KEY"):
        news_getter = finnhub_news(environ["FINNHUB_KEY"])
    news = count_news(list(universe), now, news_getter) if news_getter else {}
    news_ok = bool(news)
    day = clock.market_date(now)
    stats = sprint.window_stats(_obs())
    window, why = sprint.choose_window(stats, cfg, day)
    b = sprint.bounds(window, day, cfg)
    plan = {"date": str(day), "window": window, "label": sprint.LABELS[window],
            "start": clock.utc_text(b[0]) if b else "", "end": clock.utc_text(b[1]) if b else "", "why": why,
            "news_ok": news_ok, "news": news, "made_at": clock.utc_text(now),
            "windows": {w: {k: (None if v is None else round(float(v), 4)) for k, v in s.items()} for w, s in stats.items()}}
    DATA.mkdir(exist_ok=True)
    write_text(PLAN, json.dumps(plan, indent=1))
    (DATA / "scout").mkdir(exist_ok=True)
    write_text(DATA / "scout" / f"{day}.json", json.dumps(plan, indent=1))
    in_news = sorted((s for s, n in news.items() if n), key=lambda s: -news[s])
    from trading.review import _journal
    _journal(f"Scout: today's sprint window is {sprint.LABELS[window]}, {why}. "
             + (f"{len(in_news)} of {len(universe)} stocks are in the news"
                + (f" (most: {', '.join(in_news[:3])})." if in_news else ".")
                if news_ok else "News unknown today (no Finnhub key, or the lookups failed)."), now)
    return plan
