"""When Milton may buy, and when he must close everything.

GitHub runs Milton about every 30 minutes (and sometimes late), so "close by 15:50" cannot wait for a run at 15:50:
there usually isn't one. Instead he starts closing `flatten_lead_min` minutes before the deadline, so the last run of
the day always closes everything. On early-close days (1:00 p.m.) the deadline moves to 10 minutes before the close.
"""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from datafeeds import market_calendar as cal

ET = ZoneInfo("America/New_York")
BEFORE_CLOSE = timedelta(minutes=10)      # never later than 10 minutes before the bell
AFTER_OPEN = timedelta(minutes=2)         # the first minutes after the open are noisy


def _hhmm(text, day):
    h, m = (int(x) for x in str(text).split(":"))
    return datetime(day.year, day.month, day.day, h, m, tzinfo=ET)


def session(now):
    """(open, close) in ET for `now`'s market date, or None when closed all day / calendar not covered."""
    try:
        return cal.session(now.astimezone(ET).date())
    except cal.CalendarNotCovered:
        return None


def deadline(now, cfg):
    """The time everything must be closed by today (ET), or None if the market is closed today."""
    s = session(now)
    if s is None:
        return None
    return min(_hhmm(cfg["close_by"], s[0]), s[1] - BEFORE_CLOSE)


def flatten_time(now, cfg):
    d = deadline(now, cfg)
    return None if d is None else d - timedelta(minutes=float(cfg["flatten_lead_min"]))


def must_flatten(now, cfg):
    """True when any open position must be closed now (late in the day, after the close, or on a closed day)."""
    f = flatten_time(now, cfg)
    return f is None or now >= f


def can_buy(now, cfg):
    """(allowed, reason)."""
    s = session(now)
    if s is None:
        return False, "the market is closed today (or the calendar does not cover this year)"
    opens, closes = s
    if now < opens + AFTER_OPEN:
        return False, "too soon after the open"
    if now >= closes:
        return False, "the market has closed"
    cutoff = min(_hhmm(cfg["no_new_buys_after"], opens), flatten_time(now, cfg))
    if now >= cutoff:
        return False, f"no new buys after {cutoff.strftime('%H:%M')} ET"
    return True, ""


def market_date(now):
    return now.astimezone(ET).date()


def utc_text(dt):
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
