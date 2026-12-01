"""Plain formatting helpers shared by the static site builder (no Streamlit needed)."""
import hashlib
import html
import math
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import pandas as pd



def num(v, default=None):
    try:
        x = float(v)
        return default if x != x else x
    except (TypeError, ValueError):
        return default


def text(v, default=""):
    s = "" if v is None or (isinstance(v, float) and v != v) else str(v).strip()
    return default if s.lower() in ("", "nan", "none") else s

esc = html.escape

CT = ZoneInfo("America/Chicago")      # every time on the website is shown in Central Time (CST/CDT automatically)


def ct(value, pattern="%b %d, %H:%M"):
    """A UTC time (datetime or "YYYY-MM-DD HH:MM:SS" text) as Central Time text, e.g. "Nov 25, 09:30 CT"."""
    if value is None or (isinstance(value, float) and value != value) or str(value).strip() in ("", "nan", "None", "NaT"):
        return ""
    t = pd.Timestamp(value)
    t = t.tz_localize("UTC") if t.tzinfo is None else t
    return t.tz_convert(CT).strftime(pattern) + " CT"


def fmt_price(p):
    if not p:
        return "$0"
    return f"${p:,.2f}" if p >= 1 else f"${p:.{min(12, 3 - math.floor(math.log10(p)))}f}"


def fmt_money(x):
    return f"${x / 1e6:,.1f}M" if x >= 1e6 else f"${x / 1e3:,.1f}K" if x >= 1e3 else f"${x:,.0f}"


def money(x):
    return f"{'+' if x >= 0 else '-'}${abs(x):,.0f}"


def to_dt(ts):
    try:
        return pd.to_datetime(ts, utc=True).to_pydatetime()
    except (ValueError, TypeError):
        return None


def span(dt, now=None):
    if dt is None:
        return "unknown"
    now = now or datetime.now(timezone.utc)
    m = int((now - dt).total_seconds() // 60)
    return "just now" if m < 2 else f"{m} min" if m < 60 else f"{m // 60}h {m % 60}m" if m < 2880 else f"{m // 1440}d"


def ago(dt, now=None):
    s = span(dt, now)
    return s if s in ("just now", "unknown") else f"{s} ago"


def safe_url(url):
    return url.startswith("https://") and not any(c in url for c in "\"' <>()\\")


def logo_html(t):
    url, sym = text(t.get("image_url")), text(t.get("symbol"), "?")
    if safe_url(url):
        return f'<img class="logo" src="{esc(url)}" alt="{esc(sym[:2])}" loading="lazy" referrerpolicy="no-referrer">'
    hue = int(hashlib.md5(sym.encode()).hexdigest(), 16) % 360
    return f'<div class="logo" style="background:hsl({hue},45%,38%)">{esc(sym[:2].upper())}</div>'


def coin_key(chain, address):
    return f"{text(chain).lower()}|{text(address).lower()}"


def table(rows, headers):
    """Small HTML table. rows = list of lists (already text). Everything is escaped."""
    head = "".join(f"<th>{esc(h)}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{esc(str(c))}</td>" for c in r) + "</tr>" for r in rows)
    return f'<div class="tw"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'
