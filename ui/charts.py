"""Small SVG charts: portfolio donut and account-value line."""
import math

from ui.style import ACCENT, BAD, COLOR, GOOD, MUTED

SEGMENTS = [("Cash", ACCENT), ("STRONGER", COLOR["STRONGER"]), ("VOLATILE", COLOR["VOLATILE"]), ("WEAK", COLOR["WEAK"])]
NAMES = {"Cash": "Cash", "STRONGER": "Strong setups", "VOLATILE": "Volatile", "WEAK": "Low priority"}


def donut(p, size=150):
    """Ring showing how Milton's account is split between cash and stocks."""
    values = {"Cash": max(p["cash"], 0.0), **{k: float(p["by_group"].get(k, 0.0)) for k in ("STRONGER", "VOLATILE", "WEAK")}}
    total = sum(values.values()) or 1.0
    r, c = 52, 2 * math.pi * 52
    arcs, offset = "", 0.0
    for key, color in SEGMENTS:
        share = values[key] / total
        if share <= 0:
            continue
        arcs += (f'<circle cx="70" cy="70" r="{r}" fill="none" stroke="{color}" stroke-width="13" '
                 f'stroke-dasharray="{share * c:.2f} {c:.2f}" stroke-dashoffset="{-offset * c:.2f}" '
                 f'transform="rotate(-90 70 70)"/>')
        offset += share
    cash_pct = values["Cash"] / total * 100
    svg = (f'<svg viewBox="0 0 140 140" width="{size}" height="{size}">'
           f'<circle cx="70" cy="70" r="{r}" fill="none" stroke="rgba(255,255,255,.07)" stroke-width="13"/>{arcs}'
           f'<text x="70" y="68" text-anchor="middle" fill="#fff" font-size="21" font-weight="700">{cash_pct:.1f}%</text>'
           f'<text x="70" y="86" text-anchor="middle" fill="{MUTED}" font-size="10" letter-spacing="1.5">CASH</text></svg>')
    rows = "".join(
        f'<div class="mv"><span class="dot" style="background:{col}"></span><span>{NAMES[k]}</span>'
        f'<b>${values[k]:,.2f}</b><i>{values[k] / total * 100:.1f}%</i></div>' for k, col in SEGMENTS)
    return f'<div class="donutwrap"><div class="mvlist">{rows}</div><div>{svg}</div></div>'


def compare_lines(milton, spy, w=900, h=230):
    """Milton's account value (solid green) and the same money held in SPY (dashed grey), on one scale."""
    if len(milton) < 2 or len(spy) != len(milton):
        return '<div class="sub" style="padding:10px 0">The comparison chart appears after a few runs.</div>'
    lo, hi = min(min(milton), min(spy)), max(max(milton), max(spy))
    pad = (hi - lo) * 0.12 or 1.0
    lo, hi = lo - pad, hi + pad
    xs = [i / (len(milton) - 1) * (w - 8) + 4 for i in range(len(milton))]
    pts = lambda vals: " ".join(f"{x:.1f},{h - 6 - (v - lo) / (hi - lo) * (h - 12):.1f}" for x, v in zip(xs, vals))
    return (f'<svg viewBox="0 0 {w} {h}" width="100%" height="{h}" preserveAspectRatio="none" role="img" '
            f'aria-label="Milton compared with holding SPY">'
            f'<polyline points="{pts(spy)}" fill="none" stroke="#64748b" stroke-width="2" stroke-dasharray="5 5" '
            f'vector-effect="non-scaling-stroke"/>'
            f'<polyline points="{pts(milton)}" fill="none" stroke="{GOOD}" stroke-width="2" stroke-linejoin="round" '
            f'vector-effect="non-scaling-stroke"/></svg>')


def equity_line(points, start, w=320, h=86, base_label=False):
    """Account value over time, with the starting amount as a dashed reference (base_label writes the amount on it)."""
    if len(points) < 2:
        return f'<div class="sub" style="padding:10px 0">The account chart appears after Milton has been running a little while.</div>'
    lo, hi = min(min(points), start), max(max(points), start)
    pad = (hi - lo) * 0.12 or 1.0
    lo, hi = lo - pad, hi + pad
    xs = [i / (len(points) - 1) * (w - 8) + 4 for i in range(len(points))]
    ys = [h - 6 - (v - lo) / (hi - lo) * (h - 12) for v in points]
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in zip(xs, ys))
    base = h - 6 - (start - lo) / (hi - lo) * (h - 12)
    color = GOOD if points[-1] >= start else BAD
    area = f"{xs[0]:.1f},{h} {line} {xs[-1]:.1f},{h}"
    svg = (f'<svg viewBox="0 0 {w} {h}" width="100%" height="{h}" preserveAspectRatio="none">'
            f'<defs><linearGradient id="eqg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{color}" stop-opacity=".18"/>'
            f'<stop offset="1" stop-color="{color}" stop-opacity="0"/></linearGradient></defs>'
            f'<line x1="0" x2="{w}" y1="{base:.1f}" y2="{base:.1f}" stroke="#334155" stroke-width="1" stroke-dasharray="3 4" vector-effect="non-scaling-stroke"/>'
            f'<polygon points="{area}" fill="url(#eqg)"/>'
            f'<polyline points="{line}" fill="none" stroke="{color}" stroke-width="2" stroke-linejoin="round" vector-effect="non-scaling-stroke"/>'
            f'<circle cx="{xs[-1]:.1f}" cy="{ys[-1]:.1f}" r="3.2" fill="{color}"/></svg>')
    if not base_label:
        return svg
    return (f'<div class="eqb">{svg}<span style="top:{base / h * 100:.1f}%">${start:,.2f}</span></div>')     # HTML text: the svg stretches
