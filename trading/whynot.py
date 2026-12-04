"""'Why no trade': a tally, per sprint, of what stopped Milton from buying each stock he was watching.

For every check of a sprint and every tracked stock (the plan's focus stocks, or every stock when there is no focus
list) it records the reasons: the buying rules the stock failed (from scanner.blockers) or what stopped the buy at
buying time (second price not confirmed, the two prices disagree, a risk limit, a proven-harmful factor...).
It also keeps each stock's CLOSEST moment: the check where it missed the fewest things.

Saved in data/sprints/YYYY-MM-DD.json; summarised in the journal at the end of the sprint and shown on the Live
Trading tab. It only explains Milton's decisions; it never changes them.
"""
import json
from pathlib import Path

import pandas as pd

from core.io import write_text
from ui.fmt import ct

DATA = Path("data")


def path_for(day):
    return DATA / "sprints" / f"{day}.json"


def load(day):
    try:
        return json.loads(path_for(day).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def record(day, now, label, rows, tracked, bought, blocks):
    """Add one check. rows: the scanner's rows; tracked: symbols to follow (empty = all);
    bought: symbols bought or held this sprint; blocks: {symbol: [reasons at buying time]}. Returns the state."""
    state = load(day) or {"date": str(day), "label": label, "checks": 0, "stocks": {}}
    state["checks"] += 1
    state["label"] = label
    when = pd.Timestamp(now).tz_convert("UTC").strftime("%Y-%m-%d %H:%M:%S")
    for r in rows:
        sym = r["symbol"]
        if tracked and sym not in tracked:
            continue
        s = state["stocks"].setdefault(sym, {"checks": 0, "bought": False, "reasons": {}, "closest": None})
        s["checks"] += 1
        s["bought"] = s["bought"] or sym in bought
        if sym in bought:
            continue
        missed = list(r.get("blockers") or []) + list(blocks.get(sym, []))
        for reason in missed:
            s["reasons"][reason] = s["reasons"].get(reason, 0) + 1
        if s["closest"] is None or len(missed) < len(s["closest"]["missed"]):
            s["closest"] = {"time": when, "missed": missed}
    DATA.joinpath("sprints").mkdir(parents=True, exist_ok=True)
    write_text(path_for(day), json.dumps(state, indent=1))
    return state


def top_reasons(s, n=2):
    ranked = sorted(s["reasons"].items(), key=lambda kv: -kv[1])            # ties keep the scanner's rule order
    return [(reason, count) for reason, count in ranked[:n]]


def missed_text(missed):
    """'missed only: X' when it was close (1-2 things), 'missed: X, Y, Z' otherwise."""
    return ("missed only: " if len(missed) <= 2 else "missed: ") + ", ".join(missed)


def summary(state):
    """One journal line: what was bought, and for every other tracked stock the top reasons and its closest moment."""
    stocks = state.get("stocks", {})
    bought = sorted(s for s, v in stocks.items() if v["bought"])
    text = (f"Sprint summary, {state.get('label', 'sprint')}, {state.get('checks', 0)} checks. "
            f"Bought: {', '.join(bought) if bought else 'none'}.")
    parts = []
    for sym, s in sorted(stocks.items()):
        if s["bought"]:
            continue
        reasons = ", ".join(f"{r} ({n} of {s['checks']} checks)" for r, n in top_reasons(s)) or "no reason recorded"
        close = s.get("closest")
        if close and close.get("missed"):
            reasons += f"; closest at {ct(close['time'], '%H:%M')} ({missed_text(close['missed'])})"
        parts.append(f"{sym}: {reasons}")
    if parts:
        text += " Why no trade: " + "; ".join(parts) + "."
    if not bought:
        text += " Not buying is allowed: the moment never came."
    return text
