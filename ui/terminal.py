"""Terminal-style inline SVG charts for the website (presentation only: they draw numbers, they never compute trading).

Everything is plain SVG text built here, so the site needs no chart library, no network and no script for these.
seg_gauge  : a ring of separate tick marks; the done share lights up amber.
block_meter: a row of small blocks, the same idea in a line.
donut      : a thick hollow ring with cut slices, percentages on leader lines, and a legend with a block bar per label below.
sparkline  : a small line (with a soft fill) for a run of values.

Colors are LAMPS, like the warning lights on a car's dashboard: a near-white hot core, the saturated color around it and
a halo (bloom) on dark glass. Unlit parts keep a faint tint of the same color, as an unlit lamp does.
"""
import math

from ui.fmt import esc

AMBER, AMBER_DIM = "#f59e0b", "#2a1d0c"      # AMBER_DIM: an amber lamp that is off
GREEN, RED, SLATE = "#22c55e", "#ef4444", "#64748b"
CANVAS, INSET = "#090b0f", "#0d1016"
TEXT, MUTED = "#e5e7eb", "#94a3b8"

# lamps: (off / deep color, lit color, hot core)
TAKE_PROFIT = ("#0b3d20", "#22e06b", "#d6ffe4")       # green
STOP_LOSS = ("#5a0f12", "#ff3b3b", "#ffd9d2")         # red
TIME_LIMIT = ("#5c3703", "#ffab1a", "#fff0c9")        # amber
END_SPRINT = ("#0a3560", "#2f9bff", "#d8eeff")        # high-beam blue
OTHER = ("#2b3442", "#9fb4d0", "#f1f6ff")             # cool white
HOT = {AMBER: "#fff0c9", GREEN: "#d6ffe4", RED: "#ffd9d2", SLATE: "#cbd5e1"}
DIM = {AMBER: AMBER_DIM, TAKE_PROFIT[1]: "#0c2216", STOP_LOSS[1]: "#2a0f10", TIME_LIMIT[1]: AMBER_DIM,
       END_SPRINT[1]: "#0c1c2e", OTHER[1]: "#1a202b"}


def _f(x):
    return f"{x:.2f}".rstrip("0").rstrip(".")


def _bloom(fid, tight=1.4, wide=5):
    """Halo around a lit lamp: a wide soft blur, a tight bright blur, then the lamp itself."""
    return (f'<filter id="{fid}" x="-40%" y="-40%" width="180%" height="180%" color-interpolation-filters="sRGB">'
            f'<feGaussianBlur in="SourceGraphic" stdDeviation="{wide}" result="w"/>'
            f'<feGaussianBlur in="SourceGraphic" stdDeviation="{tight}" result="t"/>'
            f'<feMerge><feMergeNode in="w"/><feMergeNode in="w"/><feMergeNode in="t"/>'
            f'<feMergeNode in="SourceGraphic"/></feMerge></filter>')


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
            f'aria-label="{esc(pct)}: {int(done)} of {need} {esc(unit.lower())}"><defs>{_bloom(gid)}</defs>'
            f'<g stroke="{AMBER_DIM}" stroke-width="3.2" stroke-linecap="butt">{"".join(marks_off)}</g>'
            f'<g stroke="{AMBER}" stroke-width="3.2" stroke-linecap="butt" filter="url(#{gid})">{"".join(marks_on)}</g>'
            f'<g stroke="{HOT[AMBER]}" stroke-width="1.1" stroke-linecap="round" opacity=".9">{"".join(marks_on)}</g>'
            f'<text x="80" y="82" text-anchor="middle" class="g-pct lampt" fill="#ffbe4d">{pct}</text>'
            f'<text x="80" y="102" text-anchor="middle" class="g-sub" fill="{MUTED}">{int(done)} / {need} {esc(unit)}</text>'
            '</svg>')


def _blocks(n, lit, bw, gap, h, color):
    """n small lamps in a row, the first `lit` of them on (hot stripe through the middle, halo via the .lit class)."""
    x = lambda i: _f(i * (bw + gap))
    off = "".join(f'<rect x="{x(i)}" y="0" width="{_f(bw)}" height="{h}" fill="{DIM.get(color, AMBER_DIM)}"/>' for i in range(lit, n))
    on = "".join(f'<rect x="{x(i)}" y="0" width="{_f(bw)}" height="{h}" fill="{color}"/>' for i in range(lit))
    core = "".join(f'<rect x="{x(i)}" y="{_f(h * .36)}" width="{_f(bw)}" height="{_f(h * .28)}" fill="#fff" fill-opacity=".6"/>'
                   for i in range(lit))
    return f'{off}<g class="lit" style="color:{color}">{on}{core}</g>'


def block_meter(share, blocks=20, color=AMBER, w=200, h=8, label=""):
    """A row of `blocks` small blocks; the first share of them lit."""
    share = max(0.0, min(1.0, share))
    lit = int(round(share * blocks))
    gap = 2
    bw = (w - gap * (blocks - 1)) / blocks
    return (f'<svg class="tsvg meter" data-chart="meter" viewBox="0 0 {w} {h}" preserveAspectRatio="none" '
            f'role="img" aria-label="{esc(label or f"{share * 100:.0f}%")}">{_blocks(blocks, lit, bw, gap, h, color)}</svg>')


def _arc(cx, cy, r_out, r_in, a0, a1):
    """Closed ring slice from angle a0 to a1 (radians, clockwise from 12 o'clock)."""
    large = 1 if a1 - a0 > math.pi else 0
    p = lambda r, a: (cx + r * math.sin(a), cy - r * math.cos(a))
    (x0, y0), (x1, y1) = p(r_out, a0), p(r_out, a1)
    (x2, y2), (x3, y3) = p(r_in, a1), p(r_in, a0)
    return (f"M{_f(x0)} {_f(y0)}A{r_out} {r_out} 0 {large} 1 {_f(x1)} {_f(y1)}"
            f"L{_f(x2)} {_f(y2)}A{r_in} {r_in} 0 {large} 0 {_f(x3)} {_f(y3)}Z")


def _spread(ys, lo, hi, gap):
    """Move label heights apart so neighbours are at least `gap` from each other, inside lo..hi (order kept)."""
    order = sorted(range(len(ys)), key=lambda i: ys[i])
    out, last = list(ys), lo - gap
    for i in order:
        out[i] = last = max(out[i], last + gap, lo)
    limit = hi + gap
    for i in reversed(order):
        out[i] = limit = min(out[i], limit - gap)
    return out


def donut(slices, center_label="TRADES", empty_text="NO TRADES YET"):
    """slices: [(label, count, (deep, lit, hot))]. A big hollow ring (inner radius 55% of outer), slices cut by 2 px
    canvas-colored strokes and lit like lamps, each percentage on a leader line; the legend with a block bar per label
    sits below, so the panel can be tall. No data: a muted hollow ring that says 0%."""
    total = sum(max(0, v) for _, v, _ in slices)
    cx, cy, ro = 160, 104, 88
    ri = round(ro * 0.55, 1)
    rows = [(lab, v, st) for lab, v, st in slices if v > 0] if total else []
    glass = f'<circle cx="{cx}" cy="{cy}" r="{_f(ri - 3)}" fill="{INSET}"/>'
    if not rows:
        h = 236
        inner = (f'<circle cx="{cx}" cy="{cy}" r="{(ro + ri) / 2}" fill="none" stroke="#1a202b" stroke-width="{ro - ri}"/>'
                 f'<circle cx="{cx}" cy="{cy}" r="{ro}" fill="none" stroke="#334155" stroke-width="1"/>{glass}'
                 f'<text x="{cx}" y="{cy + 8}" text-anchor="middle" class="d-pct" fill="{MUTED}">0%</text>'
                 f'<text x="{cx}" y="222" text-anchor="middle" class="d-lab" fill="{MUTED}">{esc(empty_text)}</text>')
    else:
        h = 214 + 32 * len(rows)
        grads, off, lit, legend, tips = [], [], [], [], []
        a = 0.0
        for k, (lab, v, (deep, color, hot)) in enumerate(rows):
            share = v / total
            a1 = a + share * 2 * math.pi
            r = lambda x: _f(x / ro)
            grads.append(f'<radialGradient id="dl{k}" gradientUnits="userSpaceOnUse" cx="{cx}" cy="{cy}" r="{ro}">'
                         f'<stop offset="{r(ri)}" stop-color="{deep}"/><stop offset="{r(ri + 9)}" stop-color="{color}"/>'
                         f'<stop offset="{r((ri + ro) / 2)}" stop-color="{hot}"/><stop offset="{r(ro - 9)}" stop-color="{color}"/>'
                         f'<stop offset="1" stop-color="{deep}"/></radialGradient>')
            if share >= 0.9999:            # one slice: draw two halves (an arc cannot close on itself)
                shape = _arc(cx, cy, ro, ri, 0, math.pi) + _arc(cx, cy, ro, ri, math.pi, 2 * math.pi - 1e-6)
            else:
                shape = _arc(cx, cy, ro, ri, a, a1)
            lit.append(f'<path d="{shape}" fill="url(#dl{k})" stroke="{CANVAS}" stroke-width="2"/>')
            tips.append(((a + a1) / 2, share, color))
            y = 226 + 32 * k
            legend.append(f'<circle cx="18" cy="{y - 4}" r="4" fill="{color}" class="lit" style="color:{color}"/>'
                          f'<circle cx="18" cy="{y - 4}" r="1.7" fill="{hot}"/>'
                          f'<text x="32" y="{y}" class="d-lab" fill="{TEXT}">{esc(lab)}: '
                          f'<tspan class="lampt" fill="{color}">{share * 100:.1f}%</tspan></text>'
                          f'<text x="308" y="{y}" text-anchor="end" class="d-sub" fill="{MUTED}">{v} OF {total}</text>'
                          f'<g transform="translate(12 {y + 6})">'
                          f'{_blocks(24, max(1, round(share * 24)), 10.4, 2, 6, color)}</g>')
            a = a1
        lead = []
        for right in (True, False):        # percentages beside the ring, joined to their slice by a thin line
            side = [t for t in tips if (math.sin(t[0]) >= 0) == right]
            ys = _spread([cy - (ro + 8) * math.cos(m) for m, _, _ in side], 12, 200, 15)
            for (m, share, color), y in zip(side, ys):
                sx, sy = cx + (ro + 2) * math.sin(m), cy - (ro + 2) * math.cos(m)
                ex = 268 if right else 52
                lead.append(f'<polyline points="{_f(sx)},{_f(sy)} {ex - 8 if right else ex + 8},{_f(y)} {ex},{_f(y)}" fill="none" '
                            f'stroke="{color}" stroke-opacity=".55" stroke-width="0.8"/>'
                            f'<text x="{ex + 4 if right else ex - 4}" y="{_f(y + 4)}" text-anchor="{"start" if right else "end"}" '
                            f'class="d-call lampt" fill="{color}">{share * 100:.0f}%</text>')
        inner = (f'<defs>{"".join(grads)}{_bloom("dbloom", 2, 9)}</defs>'
                 f'<circle cx="{cx}" cy="{cy}" r="{ro + 3}" fill="{CANVAS}"/>'
                 f'<g filter="url(#dbloom)">{"".join(lit)}</g>{glass}'
                 f'<text x="{cx}" y="{cy + 6}" text-anchor="middle" class="d-pct" fill="#fff">{total}</text>'
                 f'<text x="{cx}" y="{cy + 23}" text-anchor="middle" class="d-sub" fill="{MUTED}">{esc(center_label)}</text>'
                 f'{"".join(lead)}{"".join(legend)}')
    return (f'<svg class="tsvg donut" data-chart="donut" viewBox="0 0 320 {h}" role="img" '
            f'aria-label="{esc(center_label.lower())} breakdown">{inner}</svg>')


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
            f'<g class="lit" style="color:{color}"><polyline points="{pts}" fill="none" stroke="{color}" stroke-width="1.8" '
            f'stroke-linejoin="round" vector-effect="non-scaling-stroke"/>'
            f'<circle cx="{_f(xs[-1])}" cy="{_f(ys[-1])}" r="2" fill="{HOT.get(color, "#fff")}"/></g></svg>')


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
        out.append(f'<g class="{"" if dashed else "lit"}" style="color:{color}">'
                   f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="{1.4 if dashed else 2.6}" '
                   f'{dash}stroke-linejoin="round"/>'
                   f'<circle cx="{_f(X(n - 1))}" cy="{_f(Y(float(vals[-1])))}" r="3" fill="{color}"/>'
                   + ("" if dashed else f'<polyline points="{pts}" fill="none" stroke="{HOT.get(color, "#fff")}" '
                                        f'stroke-width="0.9" stroke-linejoin="round"/>') + '</g>')
    return (f'<svg class="tsvg lchart" data-chart="line" viewBox="0 0 {w} {h}" preserveAspectRatio="xMidYMid meet" role="img" '
            f'aria-label="{esc(", ".join(s[0] for s in series))} over time">{"".join(out)}</svg>')
