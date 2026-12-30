"""News: Milton collects headlines in the evening and overnight, and labels each one with two SIMPLE, transparent labels.

Source: Finnhub's free "company news" (FINNHUB_KEY secret; ~33 requests a run, well under the free 60 a minute).
Every headline is stored once in data/news/YYYY-MM.csv (time, stock, headline, source, link, labels), so nothing is lost.

Labels (deliberately simple, and often wrong; Milton must LEARN whether they mean anything):
  tone    +1 for each positive word, -1 for each negative word (whole words only). Understanding news properly would
          need a paid AI service or a large model, which this free project does not use.
  urgent  the headline mentions a big event (FDA, earnings, merger, halt, lawsuit...).
The API key is never written to any file, and error messages (which could contain it) are not kept.
"""
import json
import os
import re
import time
from datetime import timedelta, timezone
from pathlib import Path

import pandas as pd

from core.io import write_csv
from datafeeds import market_data, probe

DATA = Path("data")
POSITIVE = {"beat", "beats", "raise", "raises", "raised", "upgrade", "upgrades", "upgraded", "record", "surge", "surges",
            "soar", "soars", "jump", "jumps", "rally", "rallies", "approval", "approves", "approved", "wins", "win",
            "strong", "growth", "profit", "buyback", "outperform", "bullish", "boost", "boosts", "expands", "partnership"}
NEGATIVE = {"miss", "misses", "missed", "cut", "cuts", "downgrade", "downgrades", "downgraded", "lawsuit", "sues", "sued",
            "probe", "investigation", "recall", "recalls", "plunge", "plunges", "drop", "drops", "fall", "falls", "slump",
            "weak", "loss", "losses", "layoffs", "fraud", "bearish", "underperform", "delay", "delays", "warns", "warning",
            "halt", "halted", "bankruptcy", "fine", "fined"}
URGENT = {"fda", "earnings", "guidance", "merger", "acquisition", "acquire", "acquires", "buyout", "halt", "halted",
          "lawsuit", "sec", "probe", "investigation", "recall", "bankruptcy", "ceo", "resigns", "layoffs", "downgrade",
          "upgrade", "beats", "misses", "outlook", "split", "dividend"}
COLS = ["id", "symbol", "published_utc", "headline", "source", "url", "tone", "urgent", "collected_utc"]


def _words(text):
    return re.findall(r"[a-z]+", str(text).lower())


def tone(headline):
    w = _words(headline)
    return sum(x in POSITIVE for x in w) - sum(x in NEGATIVE for x in w)


def urgent(headline):
    return any(x in URGENT for x in _words(headline))


def finnhub(key):
    def get(symbol, start, end):
        url = f"https://finnhub.io/api/v1/company-news?symbol={symbol}&from={start}&to={end}"
        return json.loads(probe.http_get(url, timeout=15, headers={"X-Finnhub-Token": key}))   # key never in the URL
    return get


def _utc(epoch):
    return pd.Timestamp(float(epoch), unit="s", tz="UTC").strftime("%Y-%m-%d %H:%M:%S")


def load(months=2):
    files = sorted((DATA / "news").glob("*.csv"))[-months:] if (DATA / "news").exists() else []
    return pd.concat([pd.read_csv(p) for p in files], ignore_index=True) if files else pd.DataFrame(columns=COLS)


def collect(now, getter, universe=None, pause=1.1, environ=None):
    """Fetch the last 3 days of headlines for every stock and store the new ones. Returns {"status", "new", "failed"}."""
    universe = universe or market_data.UNIVERSE
    environ = os.environ if environ is None else environ
    if getter is None:
        if not environ.get("FINNHUB_KEY"):
            return {"status": "no_key", "new": 0, "failed": 0}
        getter = finnhub(environ["FINNHUB_KEY"])
    start, end = str((now - timedelta(days=3)).date()), str(now.date())
    rows, failed = [], 0
    for i, sym in enumerate(universe):
        if i and pause:
            time.sleep(pause)
        try:
            items = getter(sym, start, end) or []
        except Exception:                                   # error text is NOT kept: it could contain the key
            failed += 1
            continue
        for it in items:
            if not isinstance(it, dict) or not it.get("datetime") or not it.get("headline"):
                continue
            if float(it["datetime"]) > now.timestamp():      # never store something "from the future"
                continue
            h = str(it["headline"])[:300]
            rows.append({"id": it.get("id"), "symbol": sym, "published_utc": _utc(it["datetime"]), "headline": h,
                         "source": str(it.get("source", ""))[:60], "url": str(it.get("url", ""))[:300],
                         "tone": tone(h), "urgent": urgent(h),
                         "collected_utc": now.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")})
    new = 0
    if rows:
        df = pd.DataFrame(rows)
        for month, part in df.groupby(pd.to_datetime(df["published_utc"]).dt.strftime("%Y-%m")):
            path = DATA / "news" / f"{month}.csv"
            path.parent.mkdir(parents=True, exist_ok=True)
            try:
                old = pd.read_csv(path)
            except (OSError, ValueError, pd.errors.EmptyDataError):
                old = pd.DataFrame(columns=COLS)
            both = pd.concat([old, part], ignore_index=True)
            both["_k"] = both["id"].astype(str) + "|" + both["symbol"].astype(str) + "|" + both["headline"].astype(str)
            both = both.drop_duplicates(subset="_k", keep="first").drop(columns="_k")
            new += len(both) - len(old)
            write_csv(both[COLS], path)
    ok = failed <= len(universe) / 2                  # mostly failed: what is on file says nothing about today
    return {"status": "ok" if ok else "failed", "new": new, "failed": failed}


def summarize(df, since, until, fresh_hours=3):
    """{symbol: {"count", "tone", "urgent", "fresh", "headlines"}} for headlines published between `since` and `until`."""
    if df is None or df.empty:
        return {}
    d = df.copy()
    d["t"] = pd.to_datetime(d["published_utc"], utc=True, errors="coerce")
    d = d[(d["t"] > pd.Timestamp(since)) & (d["t"] <= pd.Timestamp(until))].sort_values("t", ascending=False)
    fresh_from = pd.Timestamp(until) - pd.Timedelta(hours=fresh_hours)
    out = {}
    for sym, g in d.groupby("symbol"):
        out[str(sym)] = {"count": int(len(g)), "tone": int(pd.to_numeric(g["tone"], errors="coerce").fillna(0).sum()),
                         "urgent": int(g["urgent"].astype(str).str.lower().isin(["true", "1"]).sum()),
                         "fresh": int((g["t"] > fresh_from).sum()), "headlines": [str(h) for h in g["headline"].head(5)]}
    return out
