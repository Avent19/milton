"""Terminal-style inline SVG charts for the website (presentation only: they draw numbers, they never compute trading).

Everything is plain SVG text built here, so the site needs no chart library, no network and no script for these.
seg_gauge  : a ring of separate tick marks; the done share lights up amber.
block_meter: a row of small blocks, the same idea in a line.
donut      : a thick hollow ring with cut slices, a legend on the right with leader lines and a block bar per label.
sparkline  : a small line (with a soft fill) for a run of values.
"""
import math

from ui.fmt import esc

AMBER, AMBER_DIM = "#f59e0b", "#1f2633"
GREEN, RED, SLATE = "#22c55e", "#ef4444", "#64748b"
CANVAS, INSET = "#090b0f", "#0d1016"
TEXT, MUTED = "#e5e7eb", "#94a3b8"

# slice styles: (fill, luminous edge)
TAKE_PROFIT = ("#b45309", "#f59e0b")
STOP_LOSS = ("#7f1d1d", "#ef4444")
TIME_LIMIT = ("#334155", "#64748b")
OTHER = ("#1e293b", "#475569")
WIN = ("#14532d", "#22c55e")


def _f(x):
    return f"{x:.2f}".rstrip("0").rstrip(".")


def _glow(fid, color):
    return (f'<defs><filter id="{fid}" x="-50%" y="-50%" width="200%" height="200%">'
            f'<feGaussianBlur stdDeviation="1.6" result="b"/><feMerge><feMergeNode in="b"/>'
            f'<feMergeNode in="SourceGraphic"/></feMerge></filter></defs>')


def seg_gauge(done, need, unit, gid, ticks=56):
    """Segmented radial gauge: `ticks` marks around a ring; done/need of them amber, the rest dark slate.
    Center: the percentage (amber) and 'done / need UNIT' underneath."""
    need = max(1, int(need))
    share = max(0.0, min(1.0, float(done) / need))
    lit = int(round(share * ticks))
    c, r1, r2 = 80, 56, 70
    marks_on, marks_off = [], []
    for i in range(ticks):
        a = -math.pi / 2 + 2 * math.pi * i / ticks
        x1, y1 = c + r1 * math.cos(a), c + r1 * math.sin(a)
        x2, y2 = c + r2 * math.cos(a), c + r2 * math.sin(a)
        line = f'<line x1="{_f(x1)}" y1="{_f(y1)}" x2="{_f(x2)}" y2="{_f(y2)}"/>'
        (marks_on if i < lit else marks_off).append(line)
    pct = f"{share * 100:.1f}%"
    return (f'<svg class="tsvg gauge" data-chart="gauge" viewBox="0 0 160 160" role="img" '
            f'aria-label="{esc(pct)}: {int(done)} of {need} {esc(unit.lower())}">{_glow(gid, AMBER)}'
            f'<g stroke="{AMBER_DIM}" stroke-width="3.2" stroke-linecap="butt">{"".join(marks_off)}</g>'
            f'<g stroke="{AMBER}" stroke-width="3.2" stroke-linecap="butt" filter="url(#{gid})">{"".join(marks_on)}</g>'
            f'<text x="80" y="82" text-anchor="middle" class="g-pct" fill="{AMBER}">{pct}</text>'
            f'<text x="80" y="102" text-anchor="middle" class="g-sub" fill="{MUTED}">{int(done)} / {need} {esc(unit)}</text>'
            '</svg>')


def block_meter(share, blocks=20, color=AMBER, w=200, h=8, label=""):
    """A row of `blocks` small blocks; the first share of them filled."""
    share = max(0.0, min(1.0, share))
    lit = int(round(share * blocks))
    gap = 2
    bw = (w - gap * (blocks - 1)) / blocks
    rects = "".join(f'<rect x="{_f(i * (bw + gap))}" y="0" width="{_f(bw)}" height="{h}" '
                    f'fill="{color if i < lit else AMBER_DIM}"/>' for i in range(blocks))
    return (f'<svg class="tsvg meter" data-chart="meter" viewBox="0 0 {w} {h}" preserveAspectRatio="none" '
            f'role="img" aria-label="{esc(label or f"{share * 100:.0f}%")}">{rects}</svg>')


def _arc(cx, cy, r_out, r_in, a0, a1):
    """Closed ring slice from angle a0 to a1 (radians, clockwise from 12 o'clock)."""
    large = 1 if a1 - a0 > math.pi else 0
    p = lambda r, a: (cx + r * math.sin(a), cy - r * math.cos(a))
    (x0, y0), (x1, y1) = p(r_out, a0), p(r_out, a1)
    (x2, y2), (x3, y3) = p(r_in, a1), p(r_in, a0)
    return (f"M{_f(x0)} {_f(y0)}A{r_out} {r_out} 0 {large} 1 {_f(x1)} {_f(y1)}"
            f"L{_f(x2)} {_f(y2)}A{r_in} {r_in} 0 {large} 0 {_f(x3)} {_f(y3)}Z")


def _edge(cx, cy, r, a0, a1):
    large = 1 if a1 - a0 > math.pi else 0
    p = lambda a: (cx + r * math.sin(a), cy - r * math.cos(a))
    (x0, y0), (x1, y1) = p(a0), p(a1)
    return f"M{_f(x0)} {_f(y0)}A{r} {r} 0 {large} 1 {_f(x1)} {_f(y1)}"


def donut(slices, center_label="TRADES", empty_text="NO TRADES YET"):
    """slices: [(label, count, (fill, edge))]. Thick hollow ring (inner radius 55% of outer), slices cut by 2 px
    canvas-colored strokes, a thin luminous outer edge per slice, legend on the right with leader lines and a block
    bar under each label. No data: a muted hollow ring that says 0%."""
    total = sum(max(0, v) for _, v, _ in slices)
    cx, cy, ro = 80, 80, 66
    ri = round(ro * 0.55, 1)
    parts, legend = [], []
    rows = [(lab, v, st) for lab, v, st in slices if v > 0] if total else []
    if not rows:
        parts.append(f'<circle cx="{cx}" cy="{cy}" r="{(ro + ri) / 2}" fill="none" stroke="#1a202b" '
                     f'stroke-width="{ro - ri}"/><circle cx="{cx}" cy="{cy}" r="{ri}" fill="{INSET}"/>'
                     f'<circle cx="{cx}" cy="{cy}" r="{ro}" fill="none" stroke="#334155" stroke-width="1"/>')
        legend.append(f'<text x="174" y="76" class="d-lab" fill="{MUTED}">{esc(empty_text)}</text>')
        mid = f'<text x="{cx}" y="{cy + 5}" text-anchor="middle" class="d-pct" fill="{MUTED}">0%</text>'
    else:
        a = 0.0
        n = len(rows)
        top, step = (80 - (n - 1) * 19), 38
        for k, (lab, v, (fill, edge)) in enumerate(rows):
            share = v / total
            a1 = a + share * 2 * math.pi
            if share >= 0.9999:            # one slice: draw two halves (an arc cannot close on itself)
                parts.append(f'<path d="{_arc(cx, cy, ro, ri, 0, math.pi)}" fill="{fill}" stroke="{CANVAS}" stroke-width="2"/>'
                             f'<path d="{_arc(cx, cy, ro, ri, math.pi, 2 * math.pi - 1e-6)}" fill="{fill}" '
                             f'stroke="{CANVAS}" stroke-width="2"/>'
                             f'<circle cx="{cx}" cy="{cy}" r="{ro}" fill="none" stroke="{edge}" stroke-width="1.4"/>')
            else:
                parts.append(f'<path d="{_arc(cx, cy, ro, ri, a, a1)}" fill="{fill}" stroke="{CANVAS}" stroke-width="2"/>'
                             f'<path d="{_edge(cx, cy, ro - 1, a + 0.02, a1 - 0.02)}" fill="none" stroke="{edge}" '
                             f'stroke-width="1.4"/>')
            m = (a + a1) / 2
            sx, sy = cx + (ro + 3) * math.sin(m), cy - (ro + 3) * math.cos(m)
            ly = max(14, min(146, top + k * step))
            parts.append(f'<polyline points="{_f(sx)},{_f(sy)} {_f(160)},{_f(ly - 4)} 170,{_f(ly - 4)}" fill="none" '
                         f'stroke="#475569" stroke-width="0.8"/>')
            legend.append(f'<text x="174" y="{_f(ly)}" class="d-lab" fill="{TEXT}">{esc(lab)}: '
                          f'<tspan fill="{edge}">{share * 100:.1f}%</tspan></text>'
                          f'<g transform="translate(174 {_f(ly + 6)})">'
                          + "".join(f'<rect x="{i * 10}" y="0" width="8" height="6" fill="{edge if i < round(share * 12) else AMBER_DIM}"/>'
                                    for i in range(12)) + '</g>')
            a = a1
        parts.append(f'<circle cx="{cx}" cy="{cy}" r="{ri - 1}" fill="{INSET}"/>')
        mid = (f'<text x="{cx}" y="{cy + 2}" text-anchor="middle" class="d-pct" fill="{TEXT}">{total}</text>'
               f'<text x="{cx}" y="{cy + 18}" text-anchor="middle" class="d-sub" fill="{MUTED}">{esc(center_label)}</text>')
    return (f'<svg class="tsvg donut" data-chart="donut" viewBox="0 0 350 160" role="img" '
            f'aria-label="{esc(center_label.lower())} breakdown">{"".join(parts)}{mid}{"".join(legend)}</svg>')


def sparkline(values, w=120, h=28, color=None, fill=True, sid="s"):
    """Small line of the values (e.g. cumulative dollars). Fewer than 2 values: a flat dashed baseline."""
    vals = [float(v) for v in values]
    if len(vals) < 2:
        return (f'<svg class="tsvg spark" data-chart="spark" viewBox="0 0 {w} {h}" preserveAspectRatio="none" '
                f'role="img" aria-label="not enough days yet"><line x1="0" x2="{w}" y1="{h / 2}" y2="{h / 2}" '
                f'stroke="#334155" stroke-width="1" stroke-dasharray="3 3" vector-effect="non-scaling-stroke"/></svg>')
    color = color or (GREEN if vals[-1] >= 0 else RED)
    lo, hi = min(vals + [0.0]), max(vals + [0.0])
    span = (hi - lo) or 1.0
    xs = [i / (len(vals) - 1) * (w - 4) + 2 for i in range(len(vals))]
    ys = [h - 3 - (v - lo) / span * (h - 6) for v in vals]
    zero = h - 3 - (0 - lo) / span * (h - 6)
    pts = " ".join(f"{_f(x)},{_f(y)}" for x, y in zip(xs, ys))
    area = (f'<polygon points="{_f(xs[0])},{_f(zero)} {pts} {_f(xs[-1])},{_f(zero)}" fill="{color}" fill-opacity=".14"/>'
            if fill else "")
    return (f'<svg class="tsvg spark" data-chart="spark" viewBox="0 0 {w} {h}" preserveAspectRatio="none" role="img" '
            f'aria-label="trend, latest {vals[-1]:+.2f}">'
            f'<line x1="0" x2="{w}" y1="{_f(zero)}" y2="{_f(zero)}" stroke="#1f2633" stroke-width="1" '
            f'vector-effect="non-scaling-stroke"/>{area}'
            f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="1.6" stroke-linejoin="round" '
            f'vector-effect="non-scaling-stroke"/><circle cx="{_f(xs[-1])}" cy="{_f(ys[-1])}" r="2" fill="{color}"/></svg>')


def line_chart(labels, series, w=620, h=330, money=True):
    """Bigger line chart with a y axis (3 ticks), a zero line and up to 5 date labels.
    series: [(name, values, color, dashed)], all the same length as labels. Fewer than 2 points: a placeholder."""
    if len(labels) < 2 or not series:
        return (f'<svg class="tsvg lchart" data-chart="line" viewBox="0 0 {w} {h}" preserveAspectRatio="xMidYMid meet" role="img" '
                f'aria-label="not enough days yet"><line x1="48" x2="{w - 8}" y1="{h / 2}" y2="{h / 2}" stroke="#334155" '
                f'stroke-dasharray="4 4"/><text x="{w / 2}" y="{h / 2 - 10}" text-anchor="middle" class="ax" '
                f'fill="{MUTED}">CHART STARTS AFTER 2 SCORED DAYS</text></svg>')
    allv = [float(v) for _, vals, _, _ in series for v in vals] + [0.0]
    lo, hi = min(allv), max(allv)
    pad = (hi - lo) * 0.12 or 0.5
    lo, hi = lo - pad, hi + pad
    x0, x1, y0, y1 = 52, w - 10, 10, h - 26
    X = lambda i: x0 + i / (len(labels) - 1) * (x1 - x0)
    Y = lambda v: y1 - (v - lo) / (hi - lo) * (y1 - y0)
    fmt = (lambda v: f"{'+' if v > 0 else '-' if v < 0 else ''}${abs(v):.2f}") if money else (lambda v: f"{v:+.2f}")
    out = []
    for v in (lo + pad, (lo + hi) / 2, hi - pad):
        out.append(f'<line x1="{x0}" x2="{x1}" y1="{_f(Y(v))}" y2="{_f(Y(v))}" stroke="#1a202b" stroke-width="1"/>'
                   f'<text x="{x0 - 6}" y="{_f(Y(v) + 3)}" text-anchor="end" class="ax" fill="{SLATE}">{fmt(v)}</text>')
    out.append(f'<line x1="{x0}" x2="{x1}" y1="{_f(Y(0))}" y2="{_f(Y(0))}" stroke="#334155" stroke-width="1" '
               f'stroke-dasharray="3 4"/>')
    n = len(labels)
    for k in sorted({round(i * (n - 1) / 4) for i in range(5)} if n > 5 else range(n)):
        anchor = "start" if k == 0 else "end" if k == n - 1 else "middle"
        out.append(f'<text x="{_f(X(k))}" y="{h - 8}" text-anchor="{anchor}" class="ax" fill="{SLATE}">{esc(labels[k])}</text>')
    for name, vals, color, dashed in series:
        pts = " ".join(f"{_f(X(i))},{_f(Y(float(v)))}" for i, v in enumerate(vals))
        dash = 'stroke-dasharray="5 4" ' if dashed else ""
        if not dashed:
            out.append(f'<polygon points="{_f(X(0))},{_f(Y(0))} {pts} {_f(X(n - 1))},{_f(Y(0))}" fill="{color}" fill-opacity=".10"/>')
        out.append(f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="{1.4 if dashed else 2}" '
                   f'{dash}stroke-linejoin="round"/>'
                   f'<circle cx="{_f(X(n - 1))}" cy="{_f(Y(float(vals[-1])))}" r="2.6" fill="{color}"/>')
    return (f'<svg class="tsvg lchart" data-chart="line" viewBox="0 0 {w} {h}" preserveAspectRatio="xMidYMid meet" role="img" '
            f'aria-label="{esc(", ".join(s[0] for s in series))} over time">{"".join(out)}</svg>')
