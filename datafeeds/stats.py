"""Turns data/quote_age_log.csv into the per-source numbers shown on the 'Data sources' page."""
import csv
import statistics
from datetime import datetime, timezone
from pathlib import Path

SOURCE_ORDER = ["yfinance", "finnhub", "twelvedata", "stooq"]
LABELS = {"yfinance": "yfinance", "finnhub": "Finnhub", "twelvedata": "Twelve Data", "stooq": "Stooq"}
REAL_KINDS = {"ok", "rate_limited", "failed"}
KINDS = REAL_KINDS | {"not_configured"}

# Labels for the page only. They do NOT change any trading limit (Milton's stale-quote limit is a separate setting).
USABLE_AGE_S = 60.0
USABLE_SUCCESS = 0.8


def _dt(text):
    try:
        return datetime.strptime(text, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def _num(text):
    try:
        return float(text)
    except (TypeError, ValueError):
        return None


def load_log(path):
    """All good rows, in file order. A missing file gives []. Damaged or half-written lines are skipped."""
    try:
        f = open(Path(path), newline="", encoding="utf-8")
    except OSError:
        return []
    rows = []
    with f:
        try:
            for r in csv.DictReader(f):
                if r.get("source") not in LABELS or r.get("kind") not in KINDS:
                    continue
                fetched = _dt(r.get("fetched_at_utc"))
                if fetched is None:
                    continue
                rows.append({"run_at": r.get("run_at") or "", "round": r.get("round") or "",
                             "symbol": r.get("symbol") or "", "source": r["source"], "kind": r["kind"],
                             "fetched": fetched, "price": _num(r.get("price")), "age": _num(r.get("age_seconds")),
                             "error": r.get("error") or ""})
        except csv.Error:
            pass
    return rows


def per_source(rows):
    base = {(r["run_at"], r["round"], r["symbol"]): r["price"]
            for r in rows if r["source"] == "yfinance" and r["kind"] == "ok" and r["price"]}
    out = []
    for name in SOURCE_ORDER:
        mine = [r for r in rows if r["source"] == name]
        real = [r for r in mine if r["kind"] in REAL_KINDS]
        ok = [r for r in real if r["kind"] == "ok"]
        ages = [r["age"] for r in ok if r["age"] is not None]
        gaps = []
        if name != "yfinance":
            for r in ok:
                b = base.get((r["run_at"], r["round"], r["symbol"]))
                if b and r["price"] is not None:
                    gaps.append(abs(r["price"] - b) / b * 100)
        out.append({
            "name": name, "label": LABELS[name], "requests": len(real), "ok": len(ok),
            "rate_limited": sum(r["kind"] == "rate_limited" for r in real),
            "failed": sum(r["kind"] == "failed" for r in real),
            "aged": len(ages),
            "avg_age": statistics.mean(ages) if ages else None,
            "worst_age": max(ages) if ages else None,
            "gap_median_pct": statistics.median(gaps) if gaps else None,
            "last_run": max((r["fetched"] for r in real), default=None),
            "not_configured": bool(mine) and mine[-1]["kind"] == "not_configured",
        })
    return out


def overview(rows):
    real = [r for r in rows if r["kind"] in REAL_KINDS]
    if not real:
        return {"runs": 0, "first": None, "last": None}
    return {"runs": len({r["run_at"] for r in real}),
            "first": min(r["fetched"] for r in real), "last": max(r["fetched"] for r in real)}


def verdict(row):
    if row["requests"] == 0:
        return "not_set_up" if row["not_configured"] else "no_data"
    if row["ok"] / row["requests"] < USABLE_SUCCESS:
        return "unreliable"
    if row["aged"] == 0:
        return "no_timestamp"
    return "usable" if row["avg_age"] <= USABLE_AGE_S else "delayed"
