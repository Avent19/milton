"""Builds the private website into site/ :  python build_site.py
Same look as the memecoin bot. The pages below read sample_data.py; swap in your real data when it exists."""
import base64
import hashlib
import shutil
from datetime import datetime, timezone
from pathlib import Path

import sample_data as d
from datafeeds import probe, stats
from site_kit import kit
from site_kit.kit import (JS, KPI, NOW, account_card, dtable, money, pill, shell, signed, tabbed, tag_pill, vpill)
from trading import settings
from ui.charts import equity_line
from ui.fmt import ago, esc, logo_html
from ui.style import ACCENT, BAD, COLOR, GOOD, LABEL, icon, verdict_icon

OUT = Path(__file__).resolve().parent / "site"
DATA = Path(__file__).resolve().parent / "data"
ORDER = ["STRONGER", "VOLATILE", "WEAK", "AVOID"]
BOT = "Your bot"          # rename


def tile(row, held, idx):
    sym, name, sector, price, chg, rvol, score, v = row
    col = COLOR[v]
    data = (f'data-v="{v}" data-chain="{esc(sector)}" data-score="{score}" data-att="{2 if rvol >= 2 else 1 if rvol >= 1.2 else 0}" '
            f'data-overall="{(3 - ORDER.index(v)) * 1000 + score}" data-liquidity="0" data-volume="{rvol}" data-change="{chg}" data-age="0"')
    pill_ = f'<span class="pill" style="--c:{col};background:{col}24">{verdict_icon(v, 12)}{LABEL[v]}</span>'
    hold = (f'<span class="pill" style="--c:{ACCENT};background:{ACCENT}24">{icon("bot", ACCENT, 12)}Bot holds</span>' if held else "")
    return (f'<article class="tile" {data}><div class="ch">{logo_html({"symbol": sym})}<div class="id"><div class="sym">{esc(sym)}</div>'
            f'<div class="nm">{esc(name)}</div></div><span class="rank"></span></div>'
            f'<div class="pills">{pill_}{hold}<span class="meta">{esc(sector)}</span></div>'
            f'<div class="foot"><div><span>Score</span><b>{score}</b></div><div><span>Price</span><b>${price:,.2f}</b></div>'
            f'<div><span>Day</span><b style="color:{GOOD if chg >= 0 else BAD}">{chg:+.1f}%</b></div><div><span>Rel. vol</span><b>{rvol:.1f}x</b></div></div></article>')


def page_home():
    held = {p[0] for p in d.POSITIONS}
    rows = sorted(d.WATCHLIST, key=lambda r: ((3 - ORDER.index(r[7])) * 1000 + r[6]), reverse=True)
    stats = "".join(f'<button type="button" class="stat" data-k="{v}" aria-pressed="false" style="--c:{KPI[v]};background:linear-gradient(135deg,{KPI[v]}2e,{KPI[v]}0d 70%);border-color:{KPI[v]}4d">'
                    f'<span class="l">{verdict_icon(v, 18)}<span class="lab">{LABEL[v]}</span></span>'
                    f'<span class="n" style="color:{KPI[v]}">{sum(r[7] == v for r in rows)}</span></button>' for v in ORDER)
    sectors = sorted({r[2] for r in rows})
    bar = ('<div class="bar"><label class="f">Sector<select id="f-c"><option value="all">All</option>'
           + "".join(f'<option value="{esc(s)}">{esc(s)}</option>' for s in sectors) + '</select></label>'
           '<label class="f">Volume<select id="f-a"><option value="0">Any</option><option value="1">Above normal</option><option value="2">Very high</option></select></label>'
           '<label class="f">Sort<select id="f-o"><option value="overall">Best to worst</option><option value="score">Score</option>'
           '<option value="volume">Relative volume</option><option value="change">Day change</option></select></label>'
           '<label class="f rng">Min score<input type="range" id="f-s" min="0" max="100" value="0"><output id="f-s-out">0</output></label></div>')
    a = d.ACCOUNT
    whole, cents = f"{a['equity']:,.2f}".split(".")
    side = (f'<div class="gerb"><div class="nm2">{icon("bot", ACCENT, 26, 1.5)}{esc(BOT.upper())}</div><span class="chip" style="color:{GOOD};border-color:{GOOD}">ACTIVE</span></div>'
            f'<div class="lab">Trades on its own · pretend money</div>'
            f'<div class="gcard"><div class="lab">Total portfolio value</div><div class="tpv">${whole}<small>.{cents}</small></div>'
            f'<div class="today" style="color:{GOOD}">{a["return_pct"]:+.2f}% since start</div>'
            f'<dl class="kv"><dt>Cash</dt><dd>${a["cash"]:,.2f}</dd><dt>Positions</dt><dd>${a["market_value"]:,.2f}</dd>'
            f'<dt>Started with</dt><dd>${a["start"]:,.0f}</dd><dt>All time</dt><dd>{signed(a["equity"] - a["start"], "{:+,.2f}")}</dd></dl>'
            f'{equity_line(d.EQUITY, a["start"])}'
            f'<p class="disc">Simulated paper trading with pretend money. Results are estimates.</p></div>')
    main = (f'<div class="stats4">{stats}</div>{bar}<p class="note">Click a card above to filter by it. Showing <b id="count">0</b> stocks.</p>'
            f'<div class="grid" id="grid">{"".join(tile(r, r[0] in held, i) for i, r in enumerate(rows))}</div>')
    body = ('<div class="hero"><div class="lab">Watchlist</div><h1>Here is what is moving.</h1>'
            '<p>Research aid only, not financial advice.</p></div>'
            f'<div class="layout"><div>{main}</div><aside>{side}</aside></div>')
    return shell("Trade Intelligence", "home", body, legend=True)


def page_results():
    a = d.ACCOUNT
    wins = sum(c[3] > 0 for c in d.CLOSED)
    kp = lambda c, label, n, sub: (f'<div class="kpi" style="background:linear-gradient(135deg,{c}2e,{c}0d 70%);border-color:{c}4d">'
                                   f'<span class="lab">{label}</span><div class="n">{n}</div><div class="s">{sub}</div></div>')
    body = ('<div class="hero"><h1>How is the bot doing?</h1><p>Small samples are mostly luck. Judge it over weeks, not hours.</p></div>'
            '<div class="kpis">' + kp("#2DD4BF", "Account value", f"${a['equity']:,.2f}", f"{money(a['equity'] - a['start'])} since start")
            + kp("#5AA9FF", "Open trades", len(d.POSITIONS), f"${a['market_value']:,.2f} market value")
            + kp("#F2B84B", "Closed trades", len(d.CLOSED), f"{wins}W / {len(d.CLOSED) - wins}L")
            + kp("#3DDC97", "Win rate", f"{wins / len(d.CLOSED) * 100:.0f}%", "Need 5+ trades") + '</div>')
    body += (f'<div class="r2"><div class="card">{account_card(a)}</div><div class="card"><h3>Account value over time</h3>'
             f'{equity_line(d.EQUITY, a["start"], w=900, h=230)}<p class="cap">The dashed line is the starting amount.</p></div></div>')
    pos = [[f"<b>{s}</b>{tag_pill(sec)}", vpill(v), f"{sh:.3f}", f"${e:,.2f}", f"${l:,.2f}", signed((l / e - 1) * 100), t]
           for s, sec, v, sh, e, l, t in d.POSITIONS]
    closed = [[f"<b>{s}</b>", vpill(v), f"${st:,.2f}", why, signed(r), w] for s, v, st, r, why, w in d.CLOSED]
    hist = [[t, f"<b>{s}</b>", pill(k, "g" if k == "buy" else "a"), f"{c:+,.2f}", f"{i:.1f}%", f"{f:,.3f}", f"{ca:,.2f}"] for t, s, k, c, i, f, ca in d.HISTORY]
    body += tabbed([("open", "Open positions", (dtable(["Stock", "Signal", "Shares", "Entry", "Last", "Return", "Held"], pos, num={2, 3, 4, 5, 6}), len(pos))),
                    ("closed", "Closed trades", (dtable(["Stock", "Signal", "Stake", "Why it sold", "Return", "Sold"], closed, num={2, 4, 5}), len(closed))),
                    ("hist", "Trade history", (dtable(["Time", "Stock", "Type", "Cash change ($)", "Cost %", "Fee ($)", "Cash after ($)"], hist, num={3, 4, 5, 6}), len(hist)))])
    return shell("Results", "results", body)


def page_strategy():
    cfg = settings.load()
    items = "".join(f'<div class="kv2"><span>{esc(k)}</span><b>{esc(str(v))}</b></div>' for k, v in cfg.items())
    body = ('<div class="hero"><div class="lab">Autopilot</div><h1>Rules in force.</h1><p>Every limit the bot obeys. '
            'Edit <code class="chip">data/bot_settings.json</code> on GitHub to change one.</p></div>'
            f'<div class="card"><h3>Guardrails</h3><div class="bento" style="grid-template-columns:repeat(auto-fit,minmax(260px,1fr))">{items}</div></div>')
    return shell("Strategy", "brain", body)


def age_text(s):
    """Seconds as '4.0 s' under a minute, '3m 20s' above. None -> '-'."""
    if s is None:
        return "-"
    if s < 60:
        return f"{s:.1f} s"
    return f"{int(s // 60)}m {int(s % 60):02d}s"


STATUS = {"usable": ("Usable", "g"), "delayed": ("Delayed", "a"), "unreliable": ("Unreliable", "r"),
          "no_timestamp": ("Age unknown", "n"), "no_data": ("No data yet", "n"), "not_set_up": ("Not set up", "n")}
STATUS_COLOR = {"usable": "#3DDC97", "delayed": "#F2B84B", "unreliable": "#FF5C6C"}


def page_data(summary, over, now):
    """The 'Data sources' page: how old each price feed's quotes are and how often each one works."""
    when = lambda dt: f"{dt.strftime('%b %d, %H:%M')} UTC"
    if over["runs"]:
        intro = (f"{over['runs']} measurement run{'' if over['runs'] == 1 else 's'} between {when(over['first'])} and {when(over['last'])}, "
                 "taken from GitHub's servers while the US market was open.")
    else:
        intro = "No measurements yet. The first one is taken on the next run while the US market is open."
    kp = lambda c, label, n, sub: (f'<div class="kpi" style="background:linear-gradient(135deg,{c}2e,{c}0d 70%);border-color:{c}4d">'
                                   f'<span class="lab">{esc(label)}</span><div class="n">{n}</div><div class="s">{sub}</div></div>')
    cards, rows, todo = "", [], []
    for s in summary:
        v = stats.verdict(s)
        text, kind = STATUS[v]
        cards += kp(STATUS_COLOR.get(v, "#8A93A3"), s["label"], age_text(s["avg_age"]),
                    f"{s['ok']} of {s['requests']} succeeded" if s["requests"] else text)
        gap = "-" if s["gap_median_pct"] is None else f"{s['gap_median_pct']:.2f}%"
        last = "never" if s["last_run"] is None else f"{when(s['last_run'])} · {ago(s['last_run'], now)}"
        rows.append([f"<b>{esc(s['label'])}</b>", pill(text, kind), str(s["requests"]), str(s["ok"]), str(s["rate_limited"]),
                     str(s["failed"]), age_text(s["avg_age"]), age_text(s["worst_age"]), gap, last])
        if v == "not_set_up":
            key = probe.default_sources()[s["name"]].env
            todo.append(f"<li><b>{esc(s['label'])}</b> is not set up. In GitHub add a repository secret named "
                        f"<code class=\"chip\">{esc(key)}</code> (Settings, Secrets and variables, Actions).</li>")
    table = dtable(["Source", "Status", "Requests", "Succeeded", "Rate-limited", "Failed", "Avg age", "Worst age",
                    "Gap vs yfinance", "Last ran"], rows, num={2, 3, 4, 5, 6, 7, 8})
    notes = ("<h3>How to read this</h3><ul>"
             "<li><b>Age</b> is how long before our request the stock's last trade happened, measured with GitHub's clock. "
             "It is measured on busy stocks (AAPL, SPY, MSFT, NVDA) so it mostly shows the feed's delay.</li>"
             "<li><b>Measured from GitHub's servers</b>, not from a home network. A site may treat cloud computers "
             "differently, so Yahoo in particular can look worse here than on a laptop.</li>"
             "<li><b>Rate-limited</b> means the site answered \"too many requests\". Each request is tried once, with no retries.</li>"
             "<li><b>Gap vs yfinance</b> is the typical price difference against yfinance for the same stock at the same moment.</li>"
             "<li><b>Status</b> is a label for this page only: Usable means at least 80% of requests worked and the average age "
             "was 60 seconds or less. It does not change any trading limit.</li>"
             "<li>Early numbers come from few measurements. Judge a source over days, not one run.</li></ul>")
    if todo:
        notes += "<h3>Still to set up</h3><ul>" + "".join(todo) + "</ul>"
    body = (f'<div class="hero"><div class="lab">Data sources</div><h1>How fresh and reliable are the price feeds?</h1>'
            f'<p>{esc(intro)}</p></div><div class="kpis">{cards}</div>'
            f'<div class="card"><h3>Per source, all measurements so far</h3>{table}</div>'
            f'<div class="card" style="margin-top:14px">{notes}</div>')
    return shell("Data sources", "data", body)


def build(out=OUT, data_dir=DATA, now=None):
    now = now or datetime.now(timezone.utc)
    rows = stats.load_log(Path(data_dir) / "quote_age_log.csv")
    out = Path(out)
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    pages = {"index.html": page_home(), "results.html": page_results(), "strategy.html": page_strategy(),
             "data.html": page_data(stats.per_source(rows), stats.overview(rows), now)}
    for name, html in pages.items():
        (out / name).write_text(html, encoding="utf-8")
    (out / "robots.txt").write_text("User-agent: *\nDisallow: /\n", encoding="utf-8")
    digest = base64.b64encode(hashlib.sha256(JS.encode("utf-8")).digest()).decode()
    (out / "_headers").write_text(
        "/*\n  X-Robots-Tag: noindex, nofollow, noarchive, nosnippet\n  Cache-Control: no-store\n  Referrer-Policy: no-referrer\n"
        "  X-Content-Type-Options: nosniff\n  X-Frame-Options: DENY\n"
        f"  Content-Security-Policy: default-src 'none'; img-src https: data:; style-src 'unsafe-inline'; "
        f"script-src 'sha256-{digest}'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'\n", encoding="utf-8")
    print(f"Built {len(pages)} pages in {out}")


if __name__ == "__main__":
    build()
