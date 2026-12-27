"""Terminal-style inline SVG charts for the website (presentation only: they draw numbers, they never compute trading).

Everything is plain SVG text built here, so the site needs no chart library, no network and no script for these.
seg_gauge  : a ring of separate tick marks; the done share lights up amber.
block_meter: a row of small blocks, the same idea in a line.
donut      : the gauge's ring of tick marks, shared out between the outcomes; percentages on leader lines, legend below.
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

# lamps: (unlit tint, lit color, hot core). Calm on purpose, like an instrument cluster: amber is the main light, soft
# white the second, red only for stop losses and green only for targets.
TAKE_PROFIT = ("#0c2216", "#22c55e", "#d6ffe4")       # green
STOP_LOSS = ("#2a0f10", "#ef4444", "#ffd9d2")         # red
TIME_LIMIT = ("#1a202b", "#b8c4d6", "#ffffff")        # soft white
END_SPRINT = (AMBER_DIM, AMBER, "#fff0c9")            # the gauges' amber
OTHER = ("#1a202b", "#64748b", "#cbd5e1")             # slate
HOT = {AMBER: "#fff0c9", GREEN: "#d6ffe4", RED: "#ffd9d2", SLATE: "#cbd5e1"}
DIM = {st[1]: st[0] for st in (TAKE_PROFIT, STOP_LOSS, TIME_LIMIT, END_SPRINT, OTHER)}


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


def _share_ticks(counts, ticks):
    """Split `ticks` marks between the counts in proportion (largest remainder); every count > 0 gets at least one."""
    total = sum(counts)
    raw = [c / total * ticks for c in counts]
    out = [max(1, int(r)) for r in raw]
    while sum(out) < ticks:
        out[max(range(len(out)), key=lambda i: raw[i] - out[i])] += 1
    while sum(out) > ticks:
        out[max(range(len(out)), key=lambda i: out[i] - raw[i] if out[i] > 1 else -ticks)] -= 1
    return out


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


def donut(slices, center_label="TRADES", empty_text="NO TRADES YET", ticks=60):
    """slices: [(label, count, (unlit, lit, hot))]. The same ring of separate tick marks as seg_gauge, shared out between
    the outcomes; a thin line and a percentage per outcome, and a legend with a block bar per label below."""
    total = sum(max(0, v) for _, v, _ in slices)
    cx, cy, r1, r2 = 160, 104, 70.4, 88
    rows = [(lab, v, st) for lab, v, st in slices if v > 0] if total else []

    def tick(i, a=0.0, b=0.0):
        t = -math.pi / 2 + 2 * math.pi * (i + 0.5) / ticks
        return (f'<line x1="{_f(cx + (r1 + a) * math.cos(t))}" y1="{_f(cy + (r1 + a) * math.sin(t))}" '
                f'x2="{_f(cx + (r2 - b) * math.cos(t))}" y2="{_f(cy + (r2 - b) * math.sin(t))}"/>')

    if not rows:
        h = 236
        inner = (f'<g stroke="{AMBER_DIM}" stroke-width="4">{"".join(tick(i) for i in range(ticks))}</g>'
                 f'<text x="{cx}" y="{cy + 8}" text-anchor="middle" class="d-pct" fill="{MUTED}">0%</text>'
                 f'<text x="{cx}" y="222" text-anchor="middle" class="d-lab" fill="{MUTED}">{esc(empty_text)}</text>')
    else:
        h = 214 + 32 * len(rows)
        lit, hot_, legend, tips = [], [], [], []
        first = 0
        for k, ((lab, v, (_, color, hot)), n) in enumerate(zip(rows, _share_ticks([v for _, v, _ in rows], ticks))):
            share = v / total
            marks = range(first, first + n)
            lit.append(f'<g data-slice="{esc(lab)}" stroke="{color}">{"".join(tick(i) for i in marks)}</g>')
            hot_.append(f'<g stroke="{hot}">{"".join(tick(i, 1.5, 1.5) for i in marks)}</g>')
            tips.append((2 * math.pi * (first + n / 2) / ticks, share, color))
            first += n
            y = 226 + 32 * k
            legend.append(f'<rect x="12" y="{y - 9}" width="3" height="10" fill="{color}" class="lit" style="color:{color}"/>'
                          f'<text x="22" y="{y}" class="d-lab" fill="{TEXT}">{esc(lab)}: '
                          f'<tspan fill="{color}">{share * 100:.1f}%</tspan></text>'
                          f'<text x="308" y="{y}" text-anchor="end" class="d-sub" fill="{MUTED}">{v} OF {total}</text>'
                          f'<g transform="translate(12 {y + 7})">'
                          f'{_blocks(24, max(1, round(share * 24)), 10.4, 2, 5, color)}</g>')
        lead = []
        for right in (True, False):        # percentages beside the ring, joined to their part by a thin line
            side = [t for t in tips if (math.sin(t[0]) >= 0) == right]
            ys = _spread([cy - (r2 + 8) * math.cos(m) for m, _, _ in side], 12, 200, 15)
            for (m, share, color), y in zip(side, ys):
                sx, sy = cx + (r2 + 5) * math.sin(m), cy - (r2 + 5) * math.cos(m)
                ex = 272 if right else 48
                lead.append(f'<polyline points="{_f(sx)},{_f(sy)} {ex - 8 if right else ex + 8},{_f(y)} {ex},{_f(y)}" fill="none" '
                            f'stroke="#475569" stroke-width="0.8"/>'
                            f'<text x="{ex + 4 if right else ex - 4}" y="{_f(y + 4)}" text-anchor="{"start" if right else "end"}" '
                            f'class="d-call" fill="{color}">{share * 100:.0f}%</text>')
        inner = (f'<defs>{_bloom("dbloom")}</defs>'
                 f'<g stroke-width="4" filter="url(#dbloom)">{"".join(lit)}</g>'
                 f'<g stroke-width="1.3" stroke-linecap="round" opacity=".9">{"".join(hot_)}</g>'
                 f'<text x="{cx}" y="{cy + 6}" text-anchor="middle" class="d-big" fill="#ffbe4d">{total}</text>'
                 f'<text x="{cx}" y="{cy + 25}" text-anchor="middle" class="d-sub" fill="{MUTED}">{esc(center_label)}</text>'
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
