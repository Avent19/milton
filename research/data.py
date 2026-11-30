"""Daily price history for the backtest: free yfinance data, adjusted for dividends and splits, cached on disk.

The cache lives in data/backtest_cache/ (in .gitignore: never committed). It is reused for the rest of the day it was
downloaded, so running the backtest twice does not download everything twice.
"""
import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

CACHE = Path("data/backtest_cache")
FIELDS = ["open", "high", "low", "close", "volume"]


def yf_download(symbols, years):
    """The real download (needs internet): ONE request for all symbols."""
    import yfinance as yf

    from datafeeds.market_data import split_download
    df = yf.download(list(symbols), period=f"{years}y", interval="1d", auto_adjust=True, group_by="ticker",
                     progress=False, threads=False)
    return split_download(df, list(symbols), intraday=False)


def load(symbols, years=10, cache_dir=CACHE, download=None):
    """{"open", "high", "low", "close", "volume"}: DataFrames (dates x symbols), one column per symbol in order."""
    cache_dir = Path(cache_dir)
    meta_path = cache_dir / "meta.json"
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    try:
        meta = json.loads(meta_path.read_text())
    except (OSError, ValueError):
        meta = {}
    fresh = (meta.get("day") == today and meta.get("years", 0) >= years
             and all((cache_dir / f"{s}.csv").exists() for s in symbols))
    if fresh:
        bars = {s: pd.read_csv(cache_dir / f"{s}.csv", index_col=0, parse_dates=True) for s in symbols}
    else:
        bars = (download or yf_download)(symbols, years)
        cache_dir.mkdir(parents=True, exist_ok=True)
        for s, df in bars.items():
            df.to_csv(cache_dir / f"{s}.csv")
        meta_path.write_text(json.dumps({"day": today, "years": years, "symbols": sorted(bars)}))
    idx = pd.DatetimeIndex(sorted(set().union(*(b.index for b in bars.values()))))
    return {f: pd.DataFrame({s: bars[s][f] if s in bars else float("nan") for s in symbols}).reindex(idx)
            for f in FIELDS}
