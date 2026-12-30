"""Free market data for the trader: 1-minute bars (today) and daily bars (for normal volume and yesterday's close).

Source: yfinance (free, no key; unofficial, so it can fail or lag; the Data sources page measures how often).
All symbols are fetched in ONE request per kind, so a run makes 2 requests to Yahoo, not 70.
NOT Alpaca, and nothing that costs money.
"""
from datetime import timedelta

import pandas as pd

from datafeeds import market_calendar as cal

# A fixed list of big, busy US stocks (they trade many times a second, so prices are fresh and spreads small).
# symbol: (name, sector). SPY is fetched too, but only as "the market" for context; Milton does not trade it.
UNIVERSE = {
    "AAPL": ("Apple", "Tech"), "MSFT": ("Microsoft", "Tech"), "NVDA": ("NVIDIA", "Tech"), "AMD": ("Advanced Micro Devices", "Tech"),
    "AVGO": ("Broadcom", "Tech"), "ORCL": ("Oracle", "Tech"), "CRM": ("Salesforce", "Tech"), "INTC": ("Intel", "Tech"),
    "MU": ("Micron Technology", "Tech"), "PLTR": ("Palantir Technologies", "Tech"),
    "META": ("Meta Platforms", "Communication"), "GOOGL": ("Alphabet", "Communication"), "NFLX": ("Netflix", "Communication"),
    "AMZN": ("Amazon", "Consumer"), "TSLA": ("Tesla", "Consumer"), "HD": ("Home Depot", "Consumer"), "NKE": ("Nike", "Consumer"),
    "MCD": ("McDonald's", "Consumer"), "WMT": ("Walmart", "Staples"), "COST": ("Costco", "Staples"), "KO": ("Coca-Cola", "Staples"),
    "JPM": ("JPMorgan Chase", "Finance"), "BAC": ("Bank of America", "Finance"), "GS": ("Goldman Sachs", "Finance"), "V": ("Visa", "Finance"),
    "UNH": ("UnitedHealth", "Health"), "LLY": ("Eli Lilly", "Health"), "PFE": ("Pfizer", "Health"), "JNJ": ("Johnson & Johnson", "Health"),
    "XOM": ("Exxon Mobil", "Energy"), "CVX": ("Chevron", "Energy"), "CAT": ("Caterpillar", "Industrial"), "BA": ("Boeing", "Industrial"),
}
MARKET = "SPY"
BAR_INTERVAL = "1m"     # the bars ALL of Milton's logic uses (scanner, stops, targets, review) and the trade charts show
FIELDS = {"Open": "open", "High": "high", "Low": "low", "Close": "close", "Volume": "volume"}


def split_download(df, symbols, intraday=True):
    """yfinance's multi-ticker frame -> {symbol: DataFrame[open, high, low, close, volume]}.
    Intraday indexes become UTC; daily indexes become plain dates. Symbols with no prices are left out."""
    out = {}
    if df is None or df.empty:
        return out
    for sym in symbols:
        try:
            sub = df[sym] if isinstance(df.columns, pd.MultiIndex) else df
        except KeyError:
            continue
        sub = sub[[c for c in FIELDS if c in sub.columns]].rename(columns=FIELDS)
        if "close" not in sub:
            continue
        sub = sub.dropna(subset=["close"])
        if sub.empty:
            continue
        idx = pd.DatetimeIndex(sub.index)
        if intraday:
            idx = idx.tz_localize("UTC") if idx.tz is None else idx.tz_convert("UTC")
        elif idx.tz is not None:
            idx = idx.tz_convert("America/New_York").tz_localize(None)
        sub = sub.copy()
        sub.index = idx.rename("ts")
        out[sym] = sub.astype(float)
    return out


def fill_missing_days(md, now):
    """Yahoo's daily history sometimes lacks the latest day (Dec 23: all 33 stocks), which turned a two-day-old close into
    "yesterday's". A finished market day that is missing is rebuilt from its 1-minute bars, if they are nearly complete
    (at least 90% of the minutes, the last one within 5 minutes of the close). Never adds today."""
    today = now.astimezone(cal.ET).date()
    daily = dict(md["daily"])
    for sym, d in daily.items():
        b = md["bars"].get(sym)
        if b is None or not len(b) or not len(d):
            continue
        have, new = {x.date() for x in d.index}, {}
        for day, g in b.groupby(b.index.tz_convert(cal.ET).date):
            try:
                s = cal.session(day)
            except cal.CalendarNotCovered:
                s = None
            if s is None or day >= today or day in have:
                continue
            g = g[(g.index >= s[0]) & (g.index < s[1])]
            if len(g) >= 0.9 * (s[1] - s[0]).total_seconds() / 60 and g.index[-1] >= s[1] - timedelta(minutes=5):
                new[pd.Timestamp(day)] = {"open": g["open"].iloc[0], "high": g["high"].max(), "low": g["low"].min(),
                                          "close": g["close"].iloc[-1], "volume": g["volume"].sum()}
        if new:
            daily[sym] = pd.concat([d, pd.DataFrame.from_dict(new, orient="index")]).sort_index()
    return {"bars": md["bars"], "daily": daily}


def fetch(symbols, now):
    """The real download (needs internet). Tests replace this with tests/fakes.FakeMarket."""
    import yfinance as yf
    symbols = list(symbols)
    common = dict(group_by="ticker", auto_adjust=False, progress=False, threads=False, prepost=False)
    bars = split_download(yf.download(symbols, period="5d", interval=BAR_INTERVAL, **common), symbols)
    daily = split_download(yf.download(symbols, period="3mo", interval="1d", **common), symbols, intraday=False)
    return fill_missing_days({"bars": bars, "daily": daily}, now)


def fetch_intraday(symbols):
    """Just today's 1-minute bars (one request): used for every sprint check after the first."""
    import yfinance as yf
    symbols = list(symbols)
    return split_download(yf.download(symbols, period="1d", interval=BAR_INTERVAL, group_by="ticker", auto_adjust=False,
                                      progress=False, threads=False, prepost=False), symbols)
