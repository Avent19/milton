"""The scanner: turns 1-minute bars into the watchlist (one row per stock, with a signal bucket, a score and the
yes/no "factors" Milton's brain learns from).

Buckets, in plain words:
  AVOID     too cheap, too thinly traded, moving wildly (10%+), stale price, or no data. Never bought.
  VOLATILE  a big move or a big range today (4%+ / 5%+). Watched, not bought.
  STRONGER  up on the day, above today's average price (VWAP), in the top part of today's range, rising in the last
            30 minutes, and trading more than usual. The only bucket Milton buys from.
  WEAK      everything else.
"""
from datetime import timedelta

import pandas as pd

from datafeeds import market_calendar as cal, market_data
from trading import clock

SESSION_MIN = 390.0                 # 9:30 to 16:00
FACTORS = {                         # name: plain-English label shown on Milton's Brain page
    "strong": "Rated a strong setup",
    "volatile": "Rated volatile",
    "high_volume": "Unusually high volume (2x or more)",
    "high_score": "Score of 70 or more",
    "sector_up": "Its sector is up today",
    "gap_up": "Gapped up 1%+ at the open",
    "first_hour": "Bought in the first hour",
    "near_high": "Near the high of the day",
    "up_3pct": "Already up 3% or more today",
    "rising_30m": "Rising in the last 30 minutes",
    "above_vwap": "Above today's average price (VWAP)",
    "spy_up": "Market (SPY) is up today",
    "in_news": "In the news since the last close",
    "news_positive": "News sounds positive (simple word count)",
    "news_negative": "News sounds negative (simple word count)",
    "news_urgent": "Urgent news (FDA, earnings, merger, halt...)",
}
FACTOR_GROUPS = [("Stock signals", ["strong", "volatile", "high_volume", "high_score", "sector_up"]),
                 ("Momentum", ["gap_up", "first_hour", "near_high", "up_3pct", "rising_30m", "above_vwap"]),
                 ("Market context", ["spy_up"]),
                 ("News", ["in_news", "news_positive", "news_negative", "news_urgent"])]


def _today(bars, now):
    if bars is None or len(bars) == 0:
        return None
    s = clock.session(now)
    if s is None:
        return None
    opens, closes = s
    idx = bars.index
    keep = (idx >= opens) & (idx < min(closes, now))
    day = bars[keep]
    return day if len(day) else None


def _prior_days(daily, now):
    if daily is None or len(daily) == 0:
        return None
    today = pd.Timestamp(clock.market_date(now))
    prior = daily[pd.DatetimeIndex(daily.index).normalize() < today]
    return prior if len(prior) else None


def features(bars, daily, now, sector):
    """The numbers for one stock right now, or None if there are no bars from today's session."""
    day = _today(bars, now)
    if day is None:
        return None
    prior = _prior_days(daily, now)
    price = float(day["close"].iloc[-1])
    opened = float(day["open"].iloc[0])
    hi, lo = float(day["high"].max()), float(day["low"].min())
    vol = float(day["volume"].sum())
    opens_at = clock.session(now)[0]
    minutes_open = max(1.0, (now - opens_at).total_seconds() / 60)
    prev_day = cal.previous_session(clock.market_date(now))
    stale = prior is not None and prev_day is not None and prior.index[-1].date() < prev_day     # yesterday is missing
    prev_close = float(prior["close"].iloc[-1]) if prior is not None and not stale else None
    avg_vol = float(prior["volume"].tail(20).mean()) if prior is not None else None
    expected = avg_vol * min(1.0, minutes_open / SESSION_MIN) if avg_vol else None
    back = day[day.index <= now - timedelta(minutes=30)]
    ref = float(back["close"].iloc[-1]) if len(back) else opened
    typical = (day["high"] + day["low"] + day["close"]) / 3
    vwap = float((typical * day["volume"]).sum() / vol) if vol > 0 else price
    # The newest bar may still be forming: its last trade happened somewhere between the bar's start and now.
    # So the age is measured from the bar's START: cautious, and never a time in the future.
    last_start = day.index[-1]
    return {
        "sector": sector, "price": price, "open": opened, "high": hi, "low": lo, "prev_close": prev_close,
        "day_pct": (price / prev_close - 1) * 100 if prev_close else None,
        "gap_pct": (opened / prev_close - 1) * 100 if prev_close else None,
        "rvol": vol / expected if expected else None,
        "range_pos": (price - lo) / (hi - lo) if hi > lo else 0.5,
        "range_pct": (hi - lo) / opened * 100 if opened else 0.0,
        "mom_30": (price / ref - 1) * 100 if ref else 0.0,
        "vwap": vwap, "above_vwap": price > vwap,
        "avg_dollar_volume": avg_vol * prev_close if avg_vol and prev_close else None,
        "quote_time": last_start, "quote_age_s": max(0.0, (now - last_start).total_seconds()),
        "minutes_open": round(minutes_open),
    }


def bucket(f, cfg):
    """(bucket, reason)."""
    if f is None:
        return "AVOID", "no price data from today"
    if f.get("day_pct") is None or f.get("rvol") is None or f.get("avg_dollar_volume") is None:
        return "AVOID", "missing daily history"
    if f["quote_age_s"] > cfg["max_quote_age_s"]:
        return "AVOID", f"price is {f['quote_age_s']:.0f} s old"
    if f["price"] < cfg["min_price"]:
        return "AVOID", f"price under ${cfg['min_price']:g}"
    if f["avg_dollar_volume"] < cfg["min_avg_dollar_volume"]:
        return "AVOID", "too thinly traded"
    if abs(f["day_pct"]) >= 10:
        return "AVOID", "moving 10% or more today"
    if abs(f["day_pct"]) >= 4 or f["range_pct"] >= 5:
        return "VOLATILE", "big move or big range today"
    if f["day_pct"] > 0 and f["above_vwap"] and f["range_pos"] >= 0.6 and f["mom_30"] > 0 and f["rvol"] >= 1.2:
        return "STRONGER", "up, above VWAP, near the top of the range, rising, busy"
    return "WEAK", "no clear setup"


def blockers(f, bucket_, why):
    """In plain words, what keeps this stock from being a Strong setup right now ([] if it is one).
    The five rules are the same as in bucket(); each one that fails is named."""
    if bucket_ == "STRONGER":
        return []
    if bucket_ == "AVOID":
        return [f"Avoid: {why}"]
    if bucket_ == "VOLATILE":
        return ["moving too much today (Volatile)"]
    out = []
    if not (f["day_pct"] > 0):
        out.append("not up on the day")
    if not f["above_vwap"]:
        out.append("below today's average price (VWAP)")
    if not (f["range_pos"] >= 0.6):
        out.append("not near the top of today's range")
    if not (f["mom_30"] > 0):
        out.append("not rising in the last 30 minutes")
    if not (f["rvol"] >= 1.2):
        out.append("trading less than usual")
    return out


def _clip(x, lo, hi):
    return max(lo, min(hi, x))


def score(f):
    """0-100. 50 is neutral; day change, volume, range position and recent momentum push it up or down."""
    s = (50 + _clip((f.get("day_pct") or 0) * 5, -20, 20) + _clip(((f.get("rvol") or 1) - 1) * 10, -10, 15)
         + (f.get("range_pos", 0.5) - 0.5) * 20 + _clip((f.get("mom_30") or 0) * 10, -10, 10))
    return int(round(_clip(s, 0, 100)))


def scan(md, now, cfg, universe=None, news=None):
    """One dict per stock in the universe (stocks with no data are AVOID, never guessed).
    `news` = {symbol: {"count", "tone", "urgent"}} from this morning's plan (or a plain headline count).
    None = unknown, counted as not in the news."""
    news = {s: (v if isinstance(v, dict) else {"count": v}) for s, v in (news or {}).items()}
    universe = universe or market_data.UNIVERSE
    spy = features(md["bars"].get(market_data.MARKET), md["daily"].get(market_data.MARKET), now, "Market")
    spy_up = bool(spy and spy["day_pct"] is not None and spy["day_pct"] > 0)
    rows = []
    for sym, (name, sector) in universe.items():
        f = features(md["bars"].get(sym), md["daily"].get(sym), now, sector)
        b, why = bucket(f, cfg)
        rows.append({"symbol": sym, "name": name, "sector": sector, "bucket": b, "why": why, "blockers": blockers(f, b, why),
                     "score": score(f) if f else 0, "f": f, "spy_price": spy["price"] if spy else None})
    sector_moves = {}
    for r in rows:
        if r["f"] and r["f"]["day_pct"] is not None:
            sector_moves.setdefault(r["sector"], []).append(r["f"]["day_pct"])
    for r in rows:
        f, moves = r["f"] or {}, sector_moves.get(r["sector"], [])
        r["flags"] = {
            "strong": r["bucket"] == "STRONGER", "volatile": r["bucket"] == "VOLATILE",
            "high_volume": (f.get("rvol") or 0) >= 2, "high_score": r["score"] >= 70,
            "sector_up": bool(moves) and sum(moves) / len(moves) > 0,
            "gap_up": (f.get("gap_pct") or 0) >= 1, "first_hour": f.get("minutes_open", 999) < 60,
            "near_high": f.get("range_pos", 0) >= 0.9, "up_3pct": (f.get("day_pct") or 0) >= 3,
            "rising_30m": (f.get("mom_30") or 0) > 0, "above_vwap": bool(f.get("above_vwap")), "spy_up": spy_up,
            "in_news": int(news.get(r["symbol"], {}).get("count") or 0) > 0,
            "news_positive": int(news.get(r["symbol"], {}).get("tone") or 0) > 0,
            "news_negative": int(news.get(r["symbol"], {}).get("tone") or 0) < 0,
            "news_urgent": int(news.get(r["symbol"], {}).get("urgent") or 0) > 0,
        }
    return rows


def watchlist_frame(rows, now):
    """The rows as a table for data/watchlist.csv."""
    out = []
    for r in rows:
        f = r["f"] or {}
        out.append({"scanned_at": clock.utc_text(now), "symbol": r["symbol"], "name": r["name"], "sector": r["sector"],
                    "price": f.get("price"), "day_pct": f.get("day_pct"), "rvol": f.get("rvol"), "score": r["score"],
                    "bucket": r["bucket"], "why": r["why"], "quote_age_s": f.get("quote_age_s"),
                    "blockers": "; ".join(r.get("blockers") or [])})
    return pd.DataFrame(out)
