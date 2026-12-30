"""US stock market regular-session calendar (NYSE and Nasdaq follow the same days).

Source: NYSE Group's announcement of the 2026-2028 holiday and early-closing calendar (Dec 23, 2025).
Only 2026 and 2027 are filled in. For any other year the code REFUSES to guess: it says "closed",
so nothing runs until someone adds that year's dates below.
"""
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")
OPEN, CLOSE, EARLY_CLOSE = time(9, 30), time(16, 0), time(13, 0)
COVERED_YEARS = (2026, 2027)

HOLIDAYS = {
    # 2026
    date(2026, 1, 1), date(2026, 1, 19), date(2026, 2, 16), date(2026, 4, 3), date(2026, 5, 25),
    date(2026, 6, 19), date(2026, 7, 3), date(2026, 9, 7), date(2026, 11, 26), date(2026, 12, 25),
    # 2027
    date(2027, 1, 1), date(2027, 1, 18), date(2027, 2, 15), date(2027, 3, 26), date(2027, 5, 31),
    date(2027, 6, 18), date(2027, 7, 5), date(2027, 9, 6), date(2027, 11, 25), date(2027, 12, 24),
}
EARLY_CLOSES = {date(2026, 11, 27), date(2026, 12, 24), date(2027, 11, 26)}   # market closes at 1:00 p.m. ET

# The probe skips the noisy first minutes after the open and stops before the close, so a run
# (which takes a few minutes) never straddles the bell.
SKIP_AFTER_OPEN = timedelta(minutes=2)
STOP_BEFORE_CLOSE = timedelta(minutes=4)
# The trader's window is wider at the end: a GitHub run that starts late (after the close) must still be able to
# close open positions instead of holding them overnight.
TRADE_AFTER_CLOSE = timedelta(minutes=45)


class CalendarNotCovered(Exception):
    pass


def session(d):
    """(open, close) as timezone-aware Eastern datetimes, or None if the market is closed all day."""
    if d.year not in COVERED_YEARS:
        raise CalendarNotCovered(f"calendar has no data for {d.year}")
    if d.weekday() >= 5 or d in HOLIDAYS:
        return None
    close = EARLY_CLOSE if d in EARLY_CLOSES else CLOSE
    return datetime.combine(d, OPEN, ET), datetime.combine(d, close, ET)


def previous_session(d):
    """The last market day before `d`, or None if the calendar does not cover it."""
    try:
        for back in range(1, 11):
            if session(d - timedelta(days=back)):
                return d - timedelta(days=back)
    except CalendarNotCovered:
        pass
    return None


def probe_window(now_utc):
    """(allowed, reason). `now_utc` must be timezone-aware."""
    if now_utc.tzinfo is None:
        raise ValueError("probe_window needs a timezone-aware time")
    et = now_utc.astimezone(ET)
    try:
        s = session(et.date())
    except CalendarNotCovered:
        return False, (f"Calendar does not cover {et.year}. Add that year's holidays to "
                       "datafeeds/market_calendar.py. Nothing was measured.")
    if s is None:
        return False, f"The US stock market is closed on {et.date()} (weekend or holiday)."
    opens, closes = s
    if et < opens + SKIP_AFTER_OPEN:
        return False, f"Too early: waiting until {(opens + SKIP_AFTER_OPEN).strftime('%H:%M')} ET."
    if et > closes - STOP_BEFORE_CLOSE:
        return False, f"Too late: stopped {int(STOP_BEFORE_CLOSE.total_seconds() // 60)} minutes before the {closes.strftime('%H:%M')} ET close."
    return True, "Market is open."


def trade_window(now_utc):
    """(allowed, reason) for running the paper trader: from 2 minutes after the open until 45 minutes after the close."""
    if now_utc.tzinfo is None:
        raise ValueError("trade_window needs a timezone-aware time")
    et = now_utc.astimezone(ET)
    try:
        s = session(et.date())
    except CalendarNotCovered:
        return False, f"Calendar does not cover {et.year}."
    if s is None:
        return False, f"The US stock market is closed on {et.date()} (weekend or holiday)."
    opens, closes = s
    if et < opens + SKIP_AFTER_OPEN or et > closes + TRADE_AFTER_CLOSE:
        return False, "Outside the trading window."
    return True, "Inside the trading window."
