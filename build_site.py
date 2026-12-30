"""Builds the private website into site/ :  python build_site.py
Same look as the memecoin bot. The pages below read sample_data.py; swap in your real data when it exists."""
import base64
import hashlib
import shutil
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

import sample_data
import site_data
from datafeeds import market_calendar, probe, stats
from site_kit import kit
from site_kit.kit import (JS, KPI, NOW, account_card, dtable, money, pill, shell, signed, tabbed, tag_pill, vpill)
from trading import brain, clock, graduation, settings, shadow, whynot
from ui.charts import compare_lines, equity_line
from ui.fmt import CT, ago, ct, esc, logo_html
from ui import terminal as term
from ui.style import ACCENT, BAD, COLOR, GOOD, LABEL, icon, verdict_icon

OUT = Path(__file__).resolve().parent / "site"
DATA = Path(__file__).resolve().parent / "data"
ORDER = ["STRONGER", "VOLATILE", "WEAK", "AVOID"]
BOT = "Milton"
d = sample_data          # build() swaps in the real data (site_data.load) once Milton has run


TAG = {"STRONGER": "STRONG", "VOLATILE": "VOLATILE", "WEAK": "LOW", "AVOID": "AVOID"}


def tile(row, held, idx):
    """One stock as a table row. The data-* values drive the filters and sorting in kit.JS (class "tile", .rank)."""
    sym, name, sector, price, chg, rvol, score, v = row
    data = (f'data-v="{v}" data-chain="{esc(sector)}" data-score="{score}" data-att="{2 if rvol >= 2 else 1 if rvol >= 1.2 else 0}" '
            f'data-overall="{(3 - ORDER.index(v)) * 1000 + score}" data-liquidity="0" data-volume="{rvol}" data-change="{chg}" data-age="0"')
    hold = '<span class="tg2 v-hold" title="Milton is holding this stock">[HELD]</span>' if held else ""
    return (f'<tr class="tile" {data}><td class="rank"></td><td class="sym">{esc(sym)}</td><td class="nm">{esc(name)}</td>'
            f'<td class="vd"><span class="tg2 v-{v}" title="{LABEL[v]}">[{TAG[v]}]</span>{hold}</td><td class="sct">{esc(sector)}</td>'
            f'<td class="num sc">{score}</td><td class="num px">${price:,.2f}</td>'
            f'<td class="num day {"pos" if chg > 0 else "neg" if chg < 0 else ""}">{chg:+.1f}%</td>'
            f'<td class="num rv">{rvol:.1f}x</td></tr>')


def page_home():
    held = {p[0] for p in d.POSITIONS}
    rows = sorted(d.WATCHLIST, key=lambda r: ((3 - ORDER.index(r[7])) * 1000 + r[6]), reverse=True)
    stats = "".join(f'<button type="button" class="stat" data-k="{v}" aria-pressed="false">{LABEL[v].upper()} '
                    f'<b>[{sum(r[7] == v for r in rows)}]</b></button>' for v in ORDER)
    sectors = sorted({r[2] for r in rows})
    bar = ('<div class="bar"><label class="f">Sector<select id="f-c"><option value="all">All</option>'
           + "".join(f'<option value="{esc(s)}">{esc(s)}</option>' for s in sectors) + '</select></label>'
           '<label class="f">Volume<select id="f-a"><option value="0">Any</option><option value="1">Above normal</option><option value="2">Very high</option></select></label>'
           '<label class="f">Sort<select id="f-o"><option value="overall">Best to worst</option><option value="score">Score</option>'
           '<option value="volume">Relative volume</option><option value="change">Day change</option></select></label>'
           '<label class="f rng">Min score<input type="range" id="f-s" min="0" max="100" value="0"><output id="f-s-out">0</output></label>'
           f'<span class="cnt" title="Stocks rated Avoid are listed only when AVOID is selected">SHOWING <b id="count">0</b> / {len(rows)}</span></div>')
    chip = (f'<span class="chip" style="color:{GOOD};border-color:{GOOD}">Active</span>' if d.IS_TRADING
            else '<span class="chip off">Not trading yet</span>')
    a = d.ACCOUNT
    tagline = f'[PAPER_SIM // ${a["start"]:,.0f}_BASE{"" if d.IS_TRADING else " // STANDBY"}]'
    done, goal, _ = practice_progress()
    prac = (f'<a class="prac" href="/brain.html"><span>PRACTICE: <b>{done} / {goal}</b></span>'
            f'{term.block_meter(done / max(1, goal), 20, w=240, h=8, label=f"{done} of {goal} practice trades")}</a>')
    whole, cents = f"{a['equity']:,.2f}".split(".")
    side = (f'<div class="gerb"><div class="nm2">{icon("bot", ACCENT, 20, 1.5)}{esc(BOT.upper())}</div>{chip}</div>'
            f'<div class="lab">{tagline}{sample_badge()}</div>{prac}'
            f'<div class="gcard"><div class="lab">TOTAL_PORTFOLIO_VALUE</div><div class="tpv">${whole}<small>.{cents}</small></div>'
            f'<div class="today" style="color:{GOOD if a["return_pct"] >= 0 else BAD}">{a["return_pct"]:+.2f}% since start</div>'
            f'<dl class="kv"><dt>CASH</dt><dd>${a["cash"]:,.2f}</dd><dt>POSITIONS</dt><dd>${a["market_value"]:,.2f}</dd>'
            f'<dt>STARTED_WITH</dt><dd>${a["start"]:,.0f}</dd><dt>ALL_TIME</dt><dd>{signed(a["equity"] - a["start"], "{:+,.2f}")}</dd></dl>'
            f'{equity_line(d.EQUITY, a["start"], base_label=True)}'
            f'<p class="disc">Simulated fills, no real orders. Results are estimates.</p></div>')
    # (sort key, heading, extra classes): the column being sorted lights up (CSS only, from the Sort menu)
    cols = [("overall", "#", ""), ("", "TICKER", ""), ("", "NAME", ""), ("", "VERDICT", ""), ("", "SECTOR", ""),
            ("score", "SCORE", "num"), ("", "PRICE", "num"), ("change", "DAY %", "num"), ("volume", "REL VOL", "num")]
    head = "".join(f'<th scope="col" class="{c}"{f" data-s={k}" if k else ""}>{t}</th>' for k, t, c in cols)
    main = (f'<div class="stats4">{stats}</div>{bar}<div class="wlw"><table class="wl"><thead><tr>{head}</tr></thead>'
            f'<tbody id="grid">{"".join(tile(r, r[0] in held, i) for i, r in enumerate(rows))}</tbody></table></div>')
    fresh = ""
    if getattr(d, "SCANNED", ""):
        ages = getattr(d, "AGES", None)
        fresh = f"yfinance snapshot: {esc(d.SCANNED)}" + (f" · max age {ages[1]:.0f}s" if ages else "") + " · "
    body = (f'<div class="hero"><h1>[05_WATCHLIST // {len(rows)}_SYMBOLS]</h1><p>{fresh}research aid only</p></div>'
            f'<div class="layout"><div>{main}</div><aside>{side}</aside></div>')
    return shell("Watchlist", "home", f'<div class="fit fit-home">{body}</div>', legend=True)


def page_results():
    a = d.ACCOUNT
    wins = sum(c[3] > 0 for c in d.CLOSED)
    kp = lambda label, n, sub, main=False: (f'<div class="kpi{" main" if main else ""}">'
                                            f'<span class="lab">{label}</span><div class="n">{n}</div><div class="s">{sub}</div></div>')
    body = (f'<div class="hero"><h1>How is Milton doing?{sample_badge()}</h1><p>Small samples are mostly luck. Judge him over weeks, not hours.</p></div>'
            '<div class="kpis">' + kp("Account value", f"${a['equity']:,.2f}", f"{money(a['equity'] - a['start'])} since start", main=True)
            + kp("Open trades", len(d.POSITIONS), f"${a['market_value']:,.2f} market value")
            + kp("Closed trades", len(d.CLOSED), f"{wins}W / {len(d.CLOSED) - wins}L")
            + kp("Win rate", f"{wins / len(d.CLOSED) * 100:.0f}%" if d.CLOSED else "-", "Need 5+ trades" if len(d.CLOSED) < 5 else "small samples are mostly luck") + '</div>')
    body += '<div class="fgrid">' + scoreboard_card(getattr(d, "SCOREBOARD", None))
    body += (f'<div class="r2"><div class="card">{account_card(a)}</div><div class="card"><h3>Account value over time</h3>'
             f'{equity_line(d.EQUITY, a["start"], w=900, h=230)}<p class="cap">The dashed line is the starting amount.</p></div></div>')
    tid = lambda row, k: row[k] if len(row) > k else None          # real trades carry their id; sample rows do not
    pos = [trade_row([f"<b>{esc(p[0])}</b>{tag_pill(p[1])}", vpill(p[2]), f"{p[3]:.3f}", f"${p[4]:,.2f}", f"${p[5]:,.2f}",
                      signed((p[5] / p[4] - 1) * 100) if p[4] else "-", esc(p[6]), esc(p[7] if len(p) > 7 else "-")],
                     {2, 3, 4, 5, 6, 7}, tid(p, 8), p[0]) for p in d.POSITIONS]
    closed = [trade_row([f"<b>{esc(c[0])}</b>", vpill(c[1]), f"${c[2]:,.2f}", esc(c[4]), signed(c[3]), esc(c[5])],
                        {2, 4, 5}, tid(c, 6), c[0]) for c in d.CLOSED]
    hist = [trade_row([esc(h[0]), f"<b>{esc(h[1])}</b>", pill(h[2], "g" if h[2] == "buy" else "a"), f"{h[3]:+,.2f}",
                       f"{h[4]:.1f}%", f"{h[5]:,.3f}", f"{h[6]:,.2f}"], {3, 4, 5, 6}, tid(h, 7), h[1]) for h in d.HISTORY]
    tabs = [("open", "Open positions", (dtable(["Stock", "Signal", "Shares", "Entry", "Last", "Return", "Held", "Price age"], pos, num={2, 3, 4, 5, 6, 7}), len(pos))),
                    ("closed", "Closed trades", (dtable(["Stock", "Signal", "Stake", "Why it sold", "Return", "Sold"], closed, num={2, 4, 5}), len(closed))),
                    ("hist", "Trade history", (dtable(["Time", "Stock", "Type", "Cash change ($)", "Cost %", "Fee ($)", "Cash after ($)"], hist, num={3, 4, 5, 6}), len(hist)))]
    if not pos and closed:                                          # nothing open: show the closed trades first
        tabs = [tabs[1], tabs[2], tabs[0]]
    body += tabbed(tabs)
    charts_on = any(tid(r, k) is not None for rows, k in ((d.POSITIONS, 8), (d.CLOSED, 6), (d.HISTORY, 7)) for r in rows)
    if not charts_on:
        return shell("Results", "results", f'<div class="fit fit-results">{body}</div></div>')
    body += chart_panel() + '</div><p class="note">Click any trade to see its candlestick chart.</p>'
    return shell("Results", "results", f'<div class="fit fit-results">{body}</div>', scripts=CHART_SCRIPTS)


def chart_panel(autoload=None):
    """The chart panel (Results and Live Trading). It always says it can be up to 15 minutes behind."""
    auto = f' data-autoload="{int(autoload)}"' if autoload is not None else ""
    return (f'<div class="card tchart" id="tchart" hidden{auto}><div class="tc-top"><div id="tchart-head"></div>'
            '<button type="button" class="tc-x" id="tchart-close" aria-label="Close the chart">Close ✕</button></div>'
            '<div class="tchart-wrap"><div class="tchart-box" id="tchart-box"></div>'
            '<div class="tc-delay" id="tchart-delay">Delayed up to 15 min</div></div>'
            '<p class="cap" id="tchart-note"></p></div>')


def _utc(text):
    return datetime.strptime(text, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)


def live_window(now, plan):
    """(start, end) of the sprint Milton is trading in at `now`, or None."""
    if not plan or not plan.get("start") or not plan.get("end") or plan.get("date") != str(clock.market_date(now)):
        return None
    start, end = _utc(plan["start"]), _utc(plan["end"])
    return (start, end) if start <= now < end else None


def why_card():
    """'Why no trade': for each stock Milton watched in the latest sprint, what stopped him and its closest moment."""
    w = getattr(d, "WHY", None)
    if not w or not w.get("stocks"):
        return ""
    rows = []
    for sym, s in sorted(w["stocks"].items(), key=lambda kv: (kv[1]["bought"], kv[0])):
        reasons = "<br>".join(f"{esc(r)} <span class=\"c2\">{n} of {s['checks']}</span>"
                              for r, n in sorted(s["reasons"].items(), key=lambda kv: -kv[1])[:3]) or "-"
        close = s.get("closest") or {}
        closest = (f"{esc(ct(close['time'], '%H:%M'))} · {esc(whynot.missed_text(close['missed']))}"
                   if close.get("missed") else "-")
        rows.append([f"<b>{esc(sym)}</b>", pill("Bought", "g") if s["bought"] else pill("Not bought", "n"),
                     reasons, closest])
    date = datetime.strptime(w["date"], "%Y-%m-%d").strftime("%b %d")
    return (f'<div class="card below"><h3>Why no trade: {esc(date)}, {esc(w.get("label", "sprint"))}, '
            f'{int(w.get("checks", 0))} checks</h3>'
            + dtable(["Stock", "Result", "What stopped him (how many checks)", "Closest moment (CT)"], rows)
            + '<p class="cap">At every check (every 3 minutes) Milton records which buying rule each stock he was watching '
              'failed, or what stopped the buy at the last moment. "Closest moment" is the check where it missed the fewest '
              'things. This only explains his decisions; it never changes them.</p></div>')


def page_live(now):
    """Live Trading: is Milton trading right now, his sprint's trades, and the chart of the open (or latest) trade."""
    plan, trades, day = getattr(d, "PLAN", None), getattr(d, "LIVE_TRADES", []), getattr(d, "LIVE_DATE", None)
    every = int(settings.load()["live_publish_every_min"])
    nyt = lambda dt: dt.astimezone(CT).strftime("%H:%M")          # shown in Central Time
    win = live_window(now, plan)
    if win:
        status = (f'<p class="lstat on"><i class="ldot on"></i><b>LIVE</b>&nbsp;· Milton is trading in the '
                  f'{esc(plan.get("label") or plan.get("window", ""))} window ({nyt(win[0])} to {nyt(win[1])} CT). '
                  f'This page updates every {every} min, so it can be up to {every} min behind.</p>')
    else:
        upcoming = (plan and plan.get("date") == str(clock.market_date(now)) and plan.get("start")
                    and now < _utc(plan["start"]))
        nxt = (f'next sprint: today, {esc(plan.get("label") or plan["window"])} window from {nyt(_utc(plan["start"]))} CT'
               if upcoming else "the next sprint is chosen in the next market day's plan (about 6:02 a.m. CT)")
        status = f'<p class="lstat"><i class="ldot off"></i><b>Not trading right now</b>&nbsp;· {nxt}.</p>'
    body = ('<div class="hero"><div class="lab">Live Trading</div><h1>Watch Milton trade.</h1>'
            f'<p>Pretend money only. During a sprint this page is republished every {every} minutes, so everything here '
            f'is up to {every} minutes behind.</p></div>' + status)
    if not trades:
        body += ('<div class="fgrid one"><div class="card"><p class="note">No trades yet. When Milton buys during a sprint, the trade and its chart '
                 'appear here.</p></div>' + why_card() + '</div>')
        return shell("Live Trading", "live", f'<div class="fit fit-live">{body}</div>')
    label = "Today's sprint" if day == clock.market_date(now) else f"Last sprint with trades ({day:%b %d})"
    rows = [trade_row([f"<b>{esc(t['symbol'])}</b>", pill("Open", "g") if t["status"] == "open" else pill("Closed", "n"),
                       esc(t["plan"]), esc(t["opened"]), f"${t['entry']:,.2f}",
                       "open" if t["ret"] is None else signed(t["ret"], "{:+.2f}%"),
                       esc(t["closed"] + (" · " + t["reason"] if t["reason"] else ""))],
                      {4, 5}, t["id"], t["symbol"]) for t in trades]
    auto = next((t["id"] for t in trades if t["status"] == "open"), trades[0]["id"])
    body += (f'<div class="fgrid"><div class="card"><h3>{esc(label)}: {len(trades)} trade{"" if len(trades) == 1 else "s"}</h3>'
             + dtable(["Stock", "Status", "Exit plan", "Bought (CT)", "Entry", "Result", "Sold (CT) · why"], rows, num={4, 5})
             + '<p class="cap">Click a trade to see its chart. Results are after costs.</p></div>' + chart_panel(auto) + why_card() + '</div>')
    return shell("Live Trading", "live", f'<div class="fit fit-live">{body}</div>', scripts=CHART_SCRIPTS)


CHART_LIB = "lightweight-charts.standalone.production.js"
CHART_LIB_SHA256 = "e21cc5caa0226ef30bd8549c50b9ef926615f2a4ee6b4e486353477a55f598cf"   # v5.2.1, reviewed Dec 1
CHART_SCRIPTS = (f"/assets/{CHART_LIB}", "/assets/trades.js")
KIT_DIR = Path(__file__).resolve().parent / "site_kit"


def trade_row(cells, num, trade_id, symbol):
    """A table row; with a trade id it opens that trade's chart (click, Enter or Space)."""
    if trade_id is None:
        return cells
    tds = "".join(f'<td class="{"num" if i in num else ""}">{c}</td>' for i, c in enumerate(cells))
    return (f'<tr data-trade="{int(trade_id)}" tabindex="0" role="button" '
            f'aria-label="Show the chart for trade {int(trade_id)} ({esc(str(symbol))})">{tds}</tr>')


def sprint_card():
    """Today's plan: focus stocks (with reasons and headlines), when he sprints and why, and the window evidence."""
    from trading import sprint
    plan, stats = getattr(d, "PLAN", None), getattr(d, "WINDOW_STATS", None)
    if plan is None and stats is None:
        return ""
    cfg = settings.load()
    head = f'<h3>Today\'s plan{sample_badge()}</h3>'
    if plan:
        when = ""
        if plan.get("start") and plan.get("end"):
            fmt = lambda t: datetime.strptime(t, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc).astimezone(CT).strftime("%H:%M")
            when = f' ({fmt(plan["start"])} to {fmt(plan["end"])} CT)'
        rule = {"evidence": pill("From evidence", "g"), "starting rule": pill("Starting rule, not proven", "a"),
                "default": pill("Default", "n")}.get(plan.get("rule"), "")
        inp = plan.get("inputs") or {}
        top = (f'<p class="note">{esc(plan.get("date", ""))}: sprint in the <b>{esc(plan.get("label") or plan.get("window", ""))}</b>'
               f' window{esc(when)} {rule}<br>Why: {esc(plan.get("why", ""))}.'
               + (f' Based on {inp.get("headlines_considered", 0)} headlines since the last close.' if plan.get("news_ok") else "")
               + '</p>')
        focus = plan.get("focus") or []
        if focus:
            rows = [[f'<b>{esc(f["symbol"])}</b>', esc(f.get("reason", "")),
                     '<br>'.join(esc(h) for h in (f.get("headlines") or [])[:2])] for f in focus]
            top += ('<h4 class="ph">Focus stocks (he buys only these, and only if their setup appears)</h4>'
                    + dtable(["Stock", "Why", "Latest headlines"], rows))
        else:
            top += f'<p class="note">{esc(plan.get("focus_note") or "No focus stocks: the whole watchlist.")}</p>'
        avoid = plan.get("avoid") or []
        if avoid:
            top += ('<p class="note">Avoid today (news sounds negative): '
                    + ", ".join(f'<b>{esc(a["symbol"])}</b> ({a.get("tone", 0):+d})' for a in avoid) + '</p>')
    else:
        top = '<p class="note">No plan yet. Milton writes one from about 5:45 a.m. CT.</p>'
    rows = []
    for w, label in sprint.LABELS.items():
        s = (stats or {}).get(w) or {}
        fx = {"effect": s.get("mean") or 0.0, "unc": s.get("unc"), "days": s.get("days", 0)}
        text, kind = ("Not sure yet", "n") if brain.verdict(fx, cfg) == "Not sure yet" else (
            ("Helps", "g") if fx["effect"] > 0 else ("Hurts", "r"))
        rows.append([esc(label), "-" if s.get("mean") is None else signed(s["mean"], "{:+.2f}%"),
                     "-" if s.get("unc") is None else f"±{s['unc']:.2f}", str(s.get("days", 0)), str(s.get("n", 0)),
                     pill({"Helps": "Worth it", "Hurts": "Loses money"}.get(text, text), kind)])
    table = dtable(["Window", "Average Strong-setup trade (paper)", "Uncertainty", "Days", "Observations", "Verdict"],
                   rows, num={1, 2, 3, 4})
    return (f'<div class="card below">{head}{top}<h4 class="ph">When does sprinting pay? (evidence from his reviews)</h4>{table}'
            '<p class="cap">Every evening the review replays the whole day, so all three windows keep collecting evidence '
            'whichever one Milton trades. Headline tone is a simple word count, often wrong: he has to learn whether it '
            f'means anything. Nothing counts as proven before {cfg["learn_min_days"]} market days.</p></div>')


VERDICT_TONE = {"Ahead of SPY": "g", "Behind SPY": "r", "No clear difference": "a", "Too early to tell": "n"}


def scoreboard_card(sb):
    """'Milton vs. just holding SPY': the honest benchmark. Every number comes from his own files."""
    if not sb:
        return ""
    head = f'<h3>Milton vs. just holding SPY{sample_badge()}</h3>'
    kp = lambda label, n, sub: (f'<div class="kpi"><span class="lab">{label}</span><div class="n">{n}</div>'
                                f'<div class="s">{sub}</div></div>')
    if sb.get("available"):
        since = esc(ct(sb["since"]))
        cards = (kp("Milton", signed(sb["milton_pct"], "{:+.2f}%"), f"since {since}")
                 + kp("Just holding SPY", signed(sb["spy_pct"], "{:+.2f}%"), "same money, same moment, after buying costs")
                 + kp("Difference", signed(sb["diff_pts"], "{:+.2f}"), "percentage points (Milton minus SPY)"))
        chart = (compare_lines(sb["milton_line"], sb["spy_line"])
                 + '<p class="cap">Solid green: Milton\'s account. Dashed grey: the same money put into SPY and held.</p>')
    else:
        cards, chart = "", '<p class="note">No SPY prices logged yet. The comparison starts with the next run.</p>'
    edge = "-" if sb.get("edge") is None else signed(sb["edge"], "{:+.2f}")
    unc = "" if sb.get("unc") is None else f" ±{sb['unc']:.2f}"
    cards += kp("Trades that beat SPY", f'{sb["trades"] and sb["beat"]} of {sb["trades"]}',
                f'average edge {edge}{unc} points a trade')
    verdict = pill(sb["verdict"], VERDICT_TONE.get(sb["verdict"], "n"))
    return (f'<div class="card below">{head}<div class="kpis">{cards}</div>{chart}'
            f'<p class="cap">Verdict: {verdict} Per trade, Milton\'s return is compared with what SPY did over the same '
            f'minutes. Under {30} closed trades the verdict is always "too early to tell"; after that it says ahead or '
            'behind only when the average edge is bigger than its uncertainty. Most day-trading strategies end up behind.</p></div>')


SETTING_GROUPS = [
    ("Capital & Sizing", ["enabled", "start_cash", "sizing_capital", "compound_realized_pct", "max_trade_usd", "max_trade_pct"]),
    ("Exposure & Risk Limits", ["max_total_exposure_pct", "max_stock_exposure_usd", "max_group_exposure_pct",
                                "daily_loss_limit_pct", "max_drawdown_pct", "abnormal_move_pct"]),
    ("Execution & Exits", ["half_spread_pct", "slippage_pct", "commission_usd", "stop_loss_pct", "take_profit_pct", "close_by"]),
    ("Timing & Data Quality", ["flatten_lead_min", "no_new_buys_after", "max_new_buys_per_run", "min_trade_usd", "max_quote_age_s",
                               "max_price_gap_pct", "require_second_source", "min_price", "min_avg_dollar_volume"]),
    ("Learning", ["practice_goal", "learn_min_days", "proof_se", "explore_every", "max_observations_per_run",
                  "shadow_random_seeds", "graduation_min_days", "graduation_min_trades", "graduation_se"]),
    ("Sprints", ["sprint_minutes", "check_every_min", "stop_buying_before_end_min", "review_every_min", "review_top_n",
                 "plan_focus_max", "live_publish_every_min"]),
]
SETTING_TITLES = {
    "enabled": "Trading Enabled", "start_cash": "Starting Cash", "sizing_capital": "Sizing Capital",
    "compound_realized_pct": "Compound Realized Profit", "max_trade_usd": "Max Trade Size", "max_trade_pct": "Max Trade Size (% of Capital)",
    "max_total_exposure_pct": "Max Total Exposure", "max_stock_exposure_usd": "Max Per-Stock Exposure",
    "max_group_exposure_pct": "Max Sector Exposure", "daily_loss_limit_pct": "Daily Loss Limit", "max_drawdown_pct": "Max Drawdown",
    "abnormal_move_pct": "Abnormal Move Alert", "half_spread_pct": "Assumed Half-Spread", "slippage_pct": "Assumed Slippage",
    "commission_usd": "Commission Per Trade", "stop_loss_pct": "Stop Loss", "take_profit_pct": "Take Profit",
    "close_by": "Close All Positions By",
    "flatten_lead_min": "Start Closing Before Deadline", "no_new_buys_after": "No New Buys After",
    "max_new_buys_per_run": "Max New Buys Per Run", "min_trade_usd": "Smallest Trade", "max_quote_age_s": "Oldest Usable Price",
    "max_price_gap_pct": "Max Gap Between Sources", "require_second_source": "Second Source Required", "min_price": "Minimum Stock Price",
    "min_avg_dollar_volume": "Minimum Daily Dollar Volume", "practice_goal": "Practice Trades Before Learning",
    "learn_min_days": "Market Days Before a Lesson Counts", "proof_se": "Proof Needed (Standard Errors)", "explore_every": "Keep Exploring Every Nth Trade",
    "max_observations_per_run": "Stocks Watched Per Run",
    "sprint_minutes": "Sprint Length", "check_every_min": "Check Every", "stop_buying_before_end_min": "Stop Buying Before Sprint End",
    "review_every_min": "Review Replays Every", "review_top_n": "Stocks Recorded Per Replay Step",
    "live_publish_every_min": "Live Website Update Every",
    "plan_focus_max": "Most Focus Stocks In a Plan",
    "shadow_random_seeds": "Random-Entry Runs Per Day", "graduation_min_days": "Shadow Days Before Graduation",
    "graduation_min_trades": "Shadow Trades Before Graduation", "graduation_se": "Graduation Proof (Standard Errors)",
}
LOSS_LIMITS = {"stop_loss_pct", "daily_loss_limit_pct", "max_drawdown_pct"}     # shown in muted red
USD_KEYS = {"start_cash", "sizing_capital", "min_price", "min_avg_dollar_volume"}


def fmt_setting(key, value):
    """A setting as text with its unit ($500.00, 60.0%, 14:50 CT (15:50 ET)). Escaped; never raises on odd values.
    Clock settings are kept in New York time (the market's clock); they are SHOWN in CT, with the ET value you type."""
    if key in ("close_by", "no_new_buys_after"):
        try:
            h, m = (int(x) for x in str(value).split(":"))
            t = datetime(2026, 1, 5, h, m, tzinfo=clock.ET).astimezone(CT)
            return esc(f"{t:%H:%M} CT ({value} ET)")
        except (ValueError, TypeError):
            return esc(f"{value} ET")
    if key in ("flatten_lead_min", "sprint_minutes", "check_every_min", "stop_buying_before_end_min", "review_every_min",
               "live_publish_every_min"):
        return esc(f"{value} min")
    if key == "max_quote_age_s":
        return esc(f"{value} s")
    try:
        x = float(value)
    except (TypeError, ValueError):
        return esc(str(value))
    if key in USD_KEYS or key.endswith("_usd"):
        return f"${x:,.2f}"
    if key.endswith("_pct"):
        t = f"{x:.4f}".rstrip("0")
        return (t + "0" if t.endswith(".") else t) + "%"
    return esc(str(value))


def setting_tile(key, value):
    if isinstance(value, bool):
        shown, cls = pill("Enabled", "g") if value else pill("Disabled", "r"), ""
    else:
        shown = fmt_setting(key, value)
        cls = " neg" if key in LOSS_LIMITS else " pos" if key == "take_profit_pct" else ""
    title = SETTING_TITLES.get(key) or key.replace("_", " ").title()
    return (f'<div class="pt"><div><div class="ptt">{esc(title)}</div><div class="ptk">{esc(key)}</div></div>'
            f'<div class="ptv{cls}">{shown}</div></div>')


def sample_badge():
    """A small 'Sample data' tag for cards that still show made-up data."""
    return '<span class="pl n smp">Sample data</span>' if d.IS_SAMPLE else ""


def practice_progress():
    """(closed practice trades, goal, percent of the way there). Counted from the log, never typed in."""
    goal = d.PRACTICE_GOAL
    done = min(len(d.PRACTICE_LOG), goal)                    # later trades are "learning" trades, not practice
    return done, goal, (min(done / goal, 1.0) * 100.0 if goal else 0.0)


def factor_verdict(effect, unc):
    """Only call a factor helpful or harmful when its effect is bigger than its uncertainty."""
    if unc is None or abs(effect) <= unc:
        return "Not sure yet", "n"
    return ("Helps", "g") if effect > 0 else ("Hurts", "r")


def factor_scale(factors):
    """What a full-length bar stands for: the biggest effect on the page (real effects are often under 1%)."""
    return max([abs(e) for _, items in factors for _, e, _ in items] + [0.01])


def factor_bar(effect, scale=25.0):
    """A centred bar: green to the right helps, red to the left hurts. Clipped at +/- `scale` percent."""
    w = min(abs(effect) / scale, 1.0) * 50.0
    if w == 0:
        return '<span class="div"></span>'
    left, color = (50.0, "#22c55e") if effect > 0 else (50.0 - w, "#ef4444")
    return f'<span class="div"><i style="left:{left:.1f}%;width:{w:.1f}%;background:{color}"></i></span>'


def plan_stats(log, plans):
    """Per exit plan: (name, take profit, stop loss, time limit, times used, average return or None). Counted from the log."""
    out = []
    for name, tp, sl, limit in plans:
        rets = [r[5] for r in log if r[2] == name]
        out.append((name, tp, sl, limit, len(rets), sum(rets) / len(rets) if rets else None))
    return out


def effect_cell(effect, scale=25.0):
    cls = "pos-c" if effect > 0 else "neg-c" if effect < 0 else ""
    return f'<span class="ef"><b class="{cls}">{effect:+.2f}%</b>{factor_bar(effect, scale)}</span>'


def journal_item(when, kind, sym, txt, extra, sub):
    label, tone = {"buy": ("Buy", "g"), "sell": ("Sell", "a"), "alert": ("Alert", "r")}.get(kind, ("System", "n"))
    cls = {"buy": "buy", "sell": "sell", "alert": "warn"}.get(kind, "")
    if kind == "buy":
        head, right, line = f'{pill(label, tone)}<b>{esc(sym)}</b> {esc(txt)}', tag_pill(extra), sub
    elif kind == "sell":
        head, right, line = f'{pill(label, tone)}<b>{esc(sym)}</b> {esc(txt)}', signed(extra), sub
    else:
        head, right, line = pill(label, tone), "", txt
    return (f'<li class="fi {cls}"><div class="ft">{esc(when)}</div><div class="fl"><span class="m">{head}</span>{right}</div>'
            f'{f"<div class=\"fs\">{esc(line)}</div>" if line else ""}</li>')


def page_brain(cfg=None):
    """Milton's Brain: practice progress, what he has learned, his journal, exit plans, and the rules he obeys."""
    cfg = settings.load() if cfg is None else cfg
    badge = sample_badge()
    done, goal, pct = practice_progress()
    mode = "Practice mode" if done < goal else "Learning mode"
    status = '<i class="dot2"></i>Active · Small bets' if d.IS_TRADING else '<i class="dot2 off"></i>Not trading yet'
    practice = (f'<div class="card practice"><div class="pc"><h3>Practice phase{badge}</h3><span class="pl c">{mode}</span></div>'
                f'<div class="pb"><i style="width:{pct:.1f}%"></i></div>'
                f'<div class="pc"><b>{done} / {goal} trades</b><span>{status}</span></div>'
                '<p class="cap">Milton places small practice bets and writes a lesson after every closed trade. '
                'After the goal he switches to learning mode: he uses what his observations have proven.</p>'
                + (f'<p class="cap">Observations: <b>{d.OBS["watched"]}</b> stocks watched, <b>{d.OBS["resolved"]}</b> '
                   f'finished, over <b>{d.OBS["days"]}</b> market day{"" if d.OBS["days"] == 1 else "s"}.</p>' if hasattr(d, "OBS") else "")
                + '</div>')
    learned, scale = [], factor_scale(d.FACTORS)
    for group, items in d.FACTORS:
        learned.append(f'<tr class="grp"><td colspan="4">{esc(group)}</td></tr>')
        for label, effect, unc in items:
            text, kind = factor_verdict(effect, unc)
            learned.append([esc(label), effect_cell(effect, scale), "-" if unc is None else f"±{unc:.2f}", pill(text, kind)])
    learned_card = (f'<div class="card"><h3>What Milton has learned{badge}</h3>'
                    + dtable(["Factor", "Effect on a trade's return", "Uncertainty", "Verdict"], learned, num={2})
                    + '<p class="cap">Learned from his observations: stocks with each factor against stocks without it, '
                      'on the same day, using the Balanced plan\'s result after costs. Uncertainty shows "-" until he has '
                      'enough market days. This table compares with ALL watched stocks. He only buys Strong setups, so only a factor '
                      'that hurts among Strong setups can stop a buy. With little evidence, most rows say "not sure yet". That is honest, not broken. '
                      'The bar shows each factor\'s effect: green to the right helps, red to the left hurts.</p></div>')
    journal = "".join(journal_item(*j) for j in d.JOURNAL)
    journal_card = f'<div class="card"><h3>Journal{badge}</h3><ul class="feed">{journal}</ul></div>'
    if d.PRACTICE_LOG:
        rows = [[esc(when), f"<b>{esc(sym)}</b>", esc(plan), f"${entry:,.2f}", f"${exit_:,.2f}", signed(ret), esc(why),
                 f'<span class="lesson">{esc(lesson)}</span>'] for when, sym, plan, entry, exit_, ret, why, lesson in d.PRACTICE_LOG]
        log_html = dtable(["When", "Stock", "Exit plan", "Entry", "Exit", "Return", "Why it closed", "Lesson"], rows, num={3, 4, 5})
    else:
        log_html = '<p class="note">No practice trades yet. The first closed trade appears here with its lesson.</p>'
    log_card = f'<div class="card below"><h3>Practice log{badge}</h3>{log_html}</div>'
    seen = getattr(d, "PLAN_OBS", {})

    def observed(name):
        s = seen.get(name)
        if not s or s.get("mean") is None:
            return "-"
        unc = "" if s.get("unc") is None else f" ±{s['unc']:.2f}"
        return f'{signed(s["mean"], "{:+.2f}%")}{unc} <span class="c2">{s["n"]} over {s["days"]} d</span>'
    plans = [[esc(name), f'<span class="c2 g">+{tp:g}%</span><span class="c2 r">-{sl:g}%</span><span class="c2">{esc(limit)}</span>',
              str(used), signed(avg) if avg is not None else "-", observed(name)]
             for name, tp, sl, limit, used, avg in plan_stats(d.PRACTICE_LOG, d.EXIT_PLANS)]
    plans_card = (f'<div class="card below"><h3>How Milton likes to sell{badge}</h3>'
                  + dtable(["Exit plan", "Take profit · stop loss · time limit", "Times used", "Average return",
                            "Observed average (watched, not traded)"], plans, num={2, 3})
                  + '<p class="cap">"Times used" and "Average return" come from his real paper trades. The observed average comes '
                    'from stocks he watched but did not buy, replayed minute by minute after costs.</p></div>')
    groups = [(name, [k for k in keys if k in cfg]) for name, keys in SETTING_GROUPS]
    known = {k for _, keys in SETTING_GROUPS for k in keys}
    extra = [k for k in cfg if k not in known]              # a setting nobody planned for still shows up
    if extra:
        groups.append(("Other", extra))
    sections = "".join(f'<div class="gsec"><h4 class="gh">{esc(name)}</h4><div class="pgrid">'
                       + "".join(setting_tile(k, cfg[k]) for k in keys) + '</div></div>' for name, keys in groups if keys)
    guard = ('<div class="card guard below"><h3>Guardrails in force</h3>' + sections
             + '<div class="callout">To change a guardrail, edit <code class="chip">data/bot_settings.json</code> in your GitHub '
               'repository (open the file, click the pencil, change the number, click Commit). The page and Milton pick it up on the next update.</div></div>')
    intro = (("Milton decides" if d.IS_TRADING else "Once he is trading, Milton will decide")
             + " what to buy, how much, and when to sell, and learns from every finished trade. This page is read-only.")
    body = ('<div class="top2"><div class="hero"><div class="lab">Autopilot</div><h1>What Milton has learned.</h1>'
            f'<p>{intro}</p></div>'
            f'{practice}</div>{sprint_card()}<div class="bgrid">{learned_card}{journal_card}</div>{log_card}{plans_card}{guard}')
    return shell("Milton's Brain", "brain", f'<div class="fit fit-brain">{body}</div>')


SHADOW_LABEL = {"too early": "Too early to tell", "ready": "Ready: needs your approval", "not better": "Not better",
                "control": "Control", "baseline": "Baseline"}
SHADOW_TONE = {"ready": "g", "not better": "r", "too early": "a", "control": "c", "baseline": "n"}


def _shadow_files(data_dir):
    """(trades, daily, spy) of the current shadow version, read from data_dir/shadows (read only)."""
    old, shadow.DIR = shadow.DIR, Path(data_dir) / "shadows"
    try:
        return shadow.read()
    finally:
        shadow.DIR = old


def page_shadows(data_dir, cfg=None):
    """Shadow tests: seven frozen strategies replayed every evening on the same facts. Every number from data/shadows/."""
    cfg = cfg or settings.load()
    trades, daily, spy = _shadow_files(data_dir)
    g = graduation.status(daily, trades, cfg, spy)
    nd, nt, se = int(cfg["graduation_min_days"]), int(cfg["graduation_min_trades"]), float(cfg["graduation_se"])
    vs = lambda c: "-" if c["mean"] is None else signed(c["mean"], "{:+.2f}") + ("" if c["margin"] is None else f" ±{c['margin']:.2f}")
    bar = lambda n, need: (f'<span class="pb" style="display:block;margin:3px 0 6px;min-width:90px"><i style="width:{min(100, n / need * 100):.0f}%">'
                           '</i></span>')
    prog = lambda v: (f'Days {v["days"]}/{nd}{bar(v["days"], nd)}Trades {v["closed"]}/{nt}{bar(v["closed"], nt)}')
    strat = lambda name, about: (f'<div style="min-width:190px"><b>{esc(name)}</b><br><span class=cap>{esc(about)}</span></div>')
    rows = []
    for key, sh in shadow.SHADOWS.items():
        v = g.get(key) or {"days": 0, "closed": 0, "pnl": 0.0, "status": "baseline" if key in "EF" else "too early",
                           "text": "No shadow days scored yet.", "vs_a": {"mean": None}, "vs_e": {"mean": None},
                           "vs_spy": {"mean": None}}
        rows.append([f"<b>{key}</b>", strat(sh["name"], sh["about"]), "-" if key in "EF" else prog(v),
                     signed(v["pnl"], "{:+,.2f}"), "-" if key == "A" else vs(v["vs_a"]), "-" if key == "E" else vs(v["vs_e"]),
                     vs(v["vs_spy"]), pill(SHADOW_LABEL[v["status"]], SHADOW_TONE.get(v["status"], "n"))
                     + f'<br><span class=cap>{esc(v["text"])}</span>'])
    spy_total = float(pd.to_numeric(spy["pnl_usd"], errors="coerce").sum()) if len(spy) else 0.0
    rows.append(["", strat("SPY (the market)", f"One ${cfg['max_trade_usd']:g} bet in SPY, bought and sold at the same "
                           "moments as A's window, same costs. Not a strategy, a yardstick."),
                 f"Days {len(spy)}", signed(spy_total, "{:+,.2f}"), "-", "-", "-", pill("Benchmark", "n")])
    basis = (daily[daily["shadow"] == "A"].groupby("basis")["date"].nunique().to_dict()
             if len(daily) and "basis" in daily else {})
    basis_note = (f'<p class="cap">Days decided on live Milton\'s saved fact sheets: {basis.get("live record", 0)}; '
                  f'on the evening bars only (no saved sheets that day): {basis.get("evening bars", 0)}. '
                  'Only saved-sheet days copy live Milton exactly.</p>')
    e = daily[daily["shadow"] == "E"] if len(daily) else daily
    spread = ""
    if len(e):
        per_seed = e.groupby("seed")["pnl_usd"].apply(lambda x: pd.to_numeric(x).sum())
        spread = (f'<p class="cap">Random entries ran {e["seed"].nunique()} times a day. Their totals so far range from '
                  f'{signed(per_seed.min(), "{:+,.2f}")} to {signed(per_seed.max(), "{:+,.2f}")} dollars: '
                  'that spread is what luck alone can do.</p>')
    body = ('<div class="hero"><div class="lab">Shadow tests</div><h1>Would another way have done better?</h1>'
            '<p>Every evening Milton replays the day seven ways, on exactly the same facts, with pretend money. '
            'Nothing here trades or changes Milton.</p></div>'
            '<div class="fgrid"><div class="card"><h3>The seven shadows</h3>'
            + dtable(["", "Strategy", "Progress to graduation", "Total $ after costs", "vs. Milton (A), $ a day",
                      "vs. random (E), $ a day", "vs. SPY, $ a day", "Status"], rows, num={3, 4, 5, 6})
            + '<p class="cap">"vs." columns: the average daily difference in dollars after spread and slippage, ± '
              f'{se:g} standard errors. Random entries (E) are averaged over all their runs.</p>{spread}{basis_note}</div>'
            f'<div class="card below"><h3>How a shadow graduates</h3><p>All of these, at the same time:</p><ol>'
            f'<li>at least {nd} market days of results,</li><li>at least {nt} closed trades,</li>'
            f'<li>it beat Milton as he is now (A) by more than {se:g} standard errors, comparing the same days,</li>'
            f'<li>and it beat random entries (E) by more than {se:g} standard errors,</li>'
            '<li>and you approve it. "Ready" only means "ask the owner"; nothing changes on its own.</li></ol>'
            '<p class="cap">Honest warning: with four candidates (B, C, D, G) that have no real edge at all, a lucky "ready" '
            'at day 30 happens about 3-4% of the time, and about 14% if you check every day from day 30 to day 90 '
            '(simulated). '
            'That is why the last step is your approval.</p></div>'
            '<div class="card below"><h3>How the replay stays honest</h3><p class="cap">On days with saved fact sheets, '
            'every shadow decides on exactly what live Milton saw, at the same moments (late starts included), and a '
            'price check that failed live blocks that stock for every shadow. Shadow C on a non-Open day, and days '
            'without saved sheets, use the finished evening bars instead. Every shadow pays the same spread and '
            'slippage as live Milton. Not copied: the circuit breaker (bets are only $25). '
            'The replay only uses prices known at each moment. '
            f'Rules are frozen at version {shadow.VERSION}: changing one restarts the scores.</p></div></div>')
    return shell("Shadow tests", "shadows", f'<div class="fit fit-shadows">{body}</div>')


# ---- Overview: the terminal dashboard. Presentation only: it reads the shadow files and graduation.status (the same
# numbers as the Shadow tests page) and draws them. Nothing here is saved or fed back into Milton.
FREEZE = (shadow.START, date(2027, 2, 12))      # the frozen 30-market-day shadow run, restarted Dec 31 (version 4)
OUTCOME = {"take profit": ("TAKE_PROFIT", term.TAKE_PROFIT), "stop loss": ("STOP_LOSS", term.STOP_LOSS),
           "time limit": ("TIME_LIMIT", term.TIME_LIMIT)}
STATUS_TAG = {"too early": ("TOO_EARLY", ""), "ready": ("READY: ASK OWNER", "hot"), "not better": ("NOT_BETTER", "bad"),
              "control": ("CONTROL", ""), "baseline": ("BASELINE", "")}


def freeze_progress(now):
    """(market day number inside the freeze, market days in the freeze). 0 before it starts."""
    def market(d):
        try:
            return market_calendar.session(d) is not None
        except market_calendar.CalendarNotCovered:
            return False
    start, end = FREEZE
    total, done = 0, 0
    today = now.astimezone(CT).date()
    d = start
    while d <= end:
        if market(d):
            total += 1
            done += d <= today
        d += timedelta(days=1)
    return done, total


def _num(series):
    return pd.to_numeric(series, errors="coerce").fillna(0.0)


def _cum_daily(daily, key):
    """Cumulative $ by date for one shadow (E: average over its seeds), oldest first."""
    if not len(daily):
        return []
    x = daily[daily["shadow"] == key]
    if not len(x):
        return []
    per = _num(x["pnl_usd"]).groupby(x["date"].astype(str)).mean().sort_index()
    return per.cumsum().tolist()


def _px(value):
    v = pd.to_numeric(value, errors="coerce")
    return "-" if pd.isna(v) else f"${float(v):,.2f}"


def _ct_any(text):
    """A shadow log time (UTC, any pandas-readable form) as 'MM-DD HH:MM CT'; '-' if unreadable."""
    t = pd.to_datetime(str(text), errors="coerce", utc=True)
    return "-" if pd.isna(t) else ct(t.to_pydatetime(), "%m-%d %H:%M")


def _se_units(cmp, se):
    """Average daily edge divided by its standard error (graduation.status gives the margin = se x standard error)."""
    if cmp.get("mean") is None or not cmp.get("margin"):
        return None
    return cmp["mean"] / (cmp["margin"] / se)


def page_overview(data_dir, cfg=None):
    cfg = cfg or settings.load()
    trades, daily, spy = _shadow_files(data_dir)
    g = graduation.status(daily, trades, cfg, spy)
    nd, nt, se = int(cfg["graduation_min_days"]), int(cfg["graduation_min_trades"]), float(cfg["graduation_se"])
    a = g.get("A") or {"days": 0, "closed": 0, "pnl": 0.0}
    ta = trades[trades["shadow"] == "A"] if len(trades) else trades
    pnl = _num(ta["pnl_usd"]) if len(ta) else pd.Series(dtype=float)
    stake = float(_num(ta["stake"]).sum()) if len(ta) else 0.0
    fz_day, fz_total = freeze_progress(kit.NOW)

    def head(pid, title, sub=""):
        return f'<div class="ph2">[{pid}_{title}]{f"<span>{esc(sub)}</span>" if sub else ""}</div>'

    def panel(pid, title, inner, cls="", sub=""):
        return f'<section class="card {cls}" data-panel-id="{pid}">{head(pid, title, sub)}<div class="pbody">{inner}</div></section>'

    acct = d.ACCOUNT
    sample = " · SAMPLE" if d is sample_data else ""
    # ---- 03: net shadow P&L with the A vs SPY chart (like a portfolio equity curve)
    total = float(pnl.sum()) if len(pnl) else 0.0
    ret = (total / stake * 100) if stake else None
    per_a = (_num(daily[daily["shadow"] == "A"]["pnl_usd"]).groupby(daily[daily["shadow"] == "A"]["date"].astype(str)).sum()
             if len(daily) else pd.Series(dtype=float)).sort_index()
    per_s = (_num(spy["pnl_usd"]).groupby(spy["date"].astype(str)).sum() if len(spy) else pd.Series(dtype=float))
    dates = list(per_a.index)
    cum_a = per_a.cumsum().tolist()
    cum_s = per_s.reindex(dates).fillna(0.0).cumsum().tolist() if dates else []
    labels = [pd.Timestamp(x).strftime("%b %d") for x in dates]
    series = [("Shadow A", cum_a, term.GREEN if total >= 0 else term.RED, False)]
    if len(per_s):
        series.append(("SPY", cum_s, term.SLATE, True))
    p3 = panel("03", "NET_SHADOW_PNL",
               f'<div class="pnlrow"><div class="big {"pos" if total >= 0 else "neg"}">{"+" if total >= 0 else "-"}'
               f'${abs(total):,.2f}</div><span class="chip2 {"pos" if (ret or 0) >= 0 else "neg"}">'
               f'{f"{ret:+.2f}% ON $ STAKED" if ret is not None else "NO TRADES YET"}</span>'
               f'<span class="lgd"><i class="sw" style="background:{series[0][2]}"></i>SHADOW A <i class="sw s"></i>SPY, SAME WINDOW</span></div>'
               f'<div class="chartbox">{term.line_chart(labels, series)}</div>',
               "big1", sub="SHADOW A · AFTER COSTS · CUMULATIVE $")
    # ---- 01 + 02: the two gates side by side
    gate = lambda done, need, unit, gid, cap: (
        f'<div class="gwrap">{term.seg_gauge(done, need, unit, gid)}'
        f'{term.block_meter(done / max(1, need), 20, label=f"{done} of {need}")}<div class="gcap">{cap}</div></div>')
    p12 = (f'<section class="card" data-panel-id="01"><div class="gates"><div>{head("01", "FREEZE_GATE", f"DAY {fz_day}/{fz_total}")}'
           f'{gate(a["days"], nd, "DAYS", "glow1", f"SHADOW A DAYS SCORED · FREEZE UNTIL {FREEZE[1]:%b %d}".upper())}</div>'
           f'<div>{head("02", "TRADE_MINIMUM", "SHADOW A")}'
           f'{gate(a["closed"], nt, "TRADES", "glow2", f"MINIMUM GATE: {nt} CLOSED TRADES")}</div></div></section>')
    # ---- 04: account and efficiency (like bankroll & risk sizing)
    wins, losses = int((pnl > 0).sum()), int((pnl <= 0).sum())
    gross_w, gross_l = float(pnl[pnl > 0].sum()), float(-pnl[pnl < 0].sum())
    pf = "-" if not len(pnl) else ("inf" if gross_l == 0 else f"{gross_w / gross_l:.2f}")
    kv = lambda k, v: f'<div class="kv3"><span>{k}</span><b>{v}</b></div>'
    done_live, goal = practice_progress()[:2]
    p4 = panel("04", "EFFICIENCY_METRICS",
               f'<div class="boxes"><div><b>${acct["equity"]:,.2f}</b><span>LIVE ACCOUNT{sample} ({acct["return_pct"]:+.2f}%)</span></div>'
               f'<div><b>${float(cfg["max_trade_usd"]):,.2f}</b><span>STAKE PER TRADE (MAX)</span></div></div>'
               + kv("LIVE CASH", f'${acct["cash"]:,.2f}') + kv("LIVE REALIZED / UNREALIZED",
                                                               f'{signed(acct["realized"], "{:+,.2f}")} / {signed(acct["unrealized"], "{:+,.2f}")}')
               + kv("LIVE PRACTICE TRADES", f"{done_live} / {goal}")
               + kv("SHADOW A WIN_RATE", f'{f"{wins / len(pnl) * 100:.1f}%" if len(pnl) else "-"} [{wins}W/{losses}L]')
               + kv("SHADOW A PROFIT_FACTOR", pf)
               + kv("SHADOW A AVG_TRADE", signed(float(pnl.mean()), "{:+.3f}") if len(pnl) else "-")
               + kv("SPY YARDSTICK (SAME WINDOW)", signed(float(per_s.sum()), "{:+,.2f}") if len(per_s) else "-"),
               sub="LIVE + SHADOW A")
    # ---- 05: graduation matrix (scrolls inside its panel)
    rows = []
    for key, sh in shadow.SHADOWS.items():
        v = g.get(key) or {"days": 0, "closed": 0, "status": "baseline" if key in "EF" else "too early", "vs_a": {}}
        z = None if key == "A" else _se_units(v.get("vs_a") or {}, se)
        days_ = v["days"]
        hot = key in graduation.CANDIDATES and z is not None and z > se
        tag, tone = STATUS_TAG.get(v["status"], (v["status"].upper(), ""))
        spark = term.sparkline(_cum_daily(daily, key), color=term.SLATE if key in ("A", "E") else None, sid=key)
        zt = "-" if z is None else f'<span class="{"pos-c" if z >= 0 else "neg-c"}">{z:+.2f}</span>'
        rows.append(f'<tr class="{"hot" if hot else ""}"><td class="k">{key}</td><td class="nm3">{esc(sh["name"].upper())}</td>'
                    f'<td class="num">{zt}</td><td class="num">{v["closed"]}</td>'
                    f'<td class="dcol">{term.block_meter(days_ / nd, 10, w=70, h=7, label=f"{days_} of {nd} days")}</td>'
                    f'<td><span class="tag {"hot" if hot else tone}">[{tag}]</span></td><td>{spark}</td></tr>')
    p5 = panel("05", "SHADOW_GRADUATION_MATRIX",
               '<table class="mx"><thead><tr><th>ID</th><th>SHADOW</th><th class="num">SE VS A</th><th class="num">TRADES</th>'
               f'<th class="dcol">DAYS /{nd}</th><th>STATUS</th><th>TREND</th></tr></thead><tbody>{"".join(rows)}</tbody></table>'
               f'<p class="cap">SE vs A = average daily $ edge over Milton (A) ÷ its standard error. Graduation needs more '
               f'than {se:g} vs A AND vs random (E), {nd} days, {nt} trades, then your approval. Trend: cumulative $ after '
               f'costs (A and E in slate). No verdict before {nd} days.</p>', sub=f"TARGET: >{se:.2f} SE")
    # ---- 06: outcome donut + exposure mix
    counts = {}
    for r in (ta["reason"].fillna("still open").astype(str).str.lower() if len(ta) else []):
        lab, st = OUTCOME.get(r, ("END_OF_SPRINT", term.END_SPRINT) if "end of" in r else ("OPEN" if r == "still open" else "OTHER", term.OTHER))
        counts[lab] = (counts.get(lab, (0, st))[0] + 1, st)
    order = ["TAKE_PROFIT", "STOP_LOSS", "TIME_LIMIT", "END_OF_SPRINT", "OPEN", "OTHER"]
    slices = [(k, counts[k][0], counts[k][1]) for k in order if k in counts]
    by_sym = (_num(ta["stake"]).groupby(ta["symbol"]).sum().sort_values(ascending=False) if len(ta) else pd.Series(dtype=float))
    top = list(by_sym.items())[:4] + ([("OTHER", float(by_sym.iloc[4:].sum()))] if len(by_sym) > 4 else [])
    mix = "".join(f'<div><b>{esc(str(s_))}</b><span class="mv2">{v_ / stake * 100:.0f}%</span>{term.block_meter(v_ / stake, 20, w=160, h=6)}</div>'
                  for s_, v_ in top) if stake else '<div>-</div>'
    p6 = panel("06", "OUTCOME_DISTRIBUTION", f'<div class="dwrap">{term.donut(slices)}</div>'
               f'<div class="mix"><div class="mh">[PORTFOLIO_EXPOSURE_MIX] · SHARE OF $ STAKED BY STOCK</div>{mix}</div>',
               "tall", sub="SHADOW A EXITS")
    # ---- 07: shadow trade log as a compact list (scrolls inside its panel)
    ev = trades[trades["shadow"] != "E"].copy() if len(trades) else trades
    if len(ev):
        ev = ev.sort_values(["entry_time", "shadow"], ascending=False).head(30)
    items = []
    for _, r in (ev.iterrows() if len(ev) else []):
        done_ = str(r.get("exit_time", "")) not in ("", "nan", "None")
        ret_ = pd.to_numeric(r.get("return_pct"), errors="coerce")
        why = str(r.get("reason", "")) if done_ and str(r.get("reason", "")) not in ("nan", "None") else "still open"
        items.append(f'<li><div class="l1"><b>{esc(str(r["symbol"]))}</b><span class="tag">SHAD_{esc(str(r["shadow"]))}</span>'
                     f'<span class="chip2 {"pos" if pd.notna(ret_) and ret_ >= 0 else "neg"}">'
                     f'{f"{float(ret_):+.2f}%" if pd.notna(ret_) else "-"}</span></div>'
                     f'<div class="l2">{esc(_ct_any(r["entry_time"]))} · {_px(r.get("entry_fill"))} → '
                     f'{_px(r.get("exit_fill")) if done_ else "-"} · {esc(why)} · '
                     f'<span class="{"st" if done_ else "st open"}">[{"COMPLETED" if done_ else "OPEN"}]</span></div></li>')
    p7 = panel("07", "LIVE_SHADOW_EVENT_LOG",
               (f'<ul class="evl" data-log="events">{"".join(items)}</ul>' if items else '<p class="note">No shadow trades scored yet.</p>')
               + '<p class="cap">Latest shadow trades, net of spread and slippage (random entries E left out: 20 runs a day). '
                 'Shadows replay in the evening: never live orders.</p>', sub="RECENT REPLAYS")
    body = (f'<h1 class="sr">Overview: frozen shadow run (rules version {shadow.VERSION})</h1>'
            f'<div class="ov ov-fit">{p3}{p12}{p6}{p5}{p4}{p7}</div>')
    return shell("Overview", "overview", body)


def age_text(s):
    """Seconds as '4.0 s' under a minute, '3m 20s' above. None -> '-'."""
    if s is None:
        return "-"
    if s < 60:
        return f"{s:.1f} s"
    return f"{int(s // 60)}m {int(s % 60):02d}s"


STATUS = {"usable": ("Usable", "g"), "delayed": ("Delayed", "a"), "unreliable": ("Unreliable", "r"),
          "no_timestamp": ("Age unknown", "n"), "no_data": ("No data yet", "n"), "not_set_up": ("Not set up", "n")}
STATUS_COLOR = {"usable": "#22c55e", "delayed": "#f59e0b", "unreliable": "#ef4444"}     # anything else: grey #475569


def page_data(summary, over, now):
    """The 'Data sources' page: how old each price feed's quotes are and how often each one works."""
    when = lambda dt: ct(dt)
    if over["runs"]:
        intro = (f"{over['runs']} measurement run{'' if over['runs'] == 1 else 's'} between {when(over['first'])} and {when(over['last'])}, "
                 "taken from GitHub's servers while the US market was open.")
    else:
        intro = "No measurements yet. The first one is taken on the next run while the US market is open."
    kp = lambda dot, label, n, sub: (f'<div class="kpi prov"><span class="sdot" style="--d:{dot}"></span>'
                                     f'<span class="lab">{esc(label)}</span><div class="n">{n}</div><div class="s">{sub}</div></div>')
    cards, rows, todo = "", [], []
    for s in summary:
        v = stats.verdict(s)
        text, kind = STATUS[v]
        cards += kp(STATUS_COLOR.get(v, "#475569"), s["label"], age_text(s["avg_age"]),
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
            f'<div class="card note-card">{notes}</div>')
    return shell("Data sources", "data", f'<div class="fit fit-data">{body}</div>')


LATE_GRACE = timedelta(minutes=90)     # GitHub often starts jobs 45+ minutes late; a sprint or review then takes a while
PLAN_AT = (7, 2)                       # the plan run (New York time)
REVIEW_AFTER = timedelta(minutes=20)   # the review run starts ~20 minutes after the close


def _plan_time(day):
    return datetime(day.year, day.month, day.day, *PLAN_AT, tzinfo=clock.ET).astimezone(timezone.utc)


def next_update(now, plan, cfg):
    """When the website will next be republished: after the plan (end of the sprint), after the sprint (the review),
    after the review (the next market day's plan; weekends and holidays skipped)."""
    s = clock.session(now)
    today = clock.market_date(now)
    win = live_window(now, plan)
    if win:                                                      # mid-sprint: republished every 15 minutes
        return min(now + timedelta(minutes=float(cfg["live_publish_every_min"])), win[1])
    if s is not None:
        has_plan = bool(plan) and plan.get("date") == str(today)
        if has_plan and plan.get("end"):
            end = datetime.strptime(plan["end"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
            if now < end:
                return end
        if not has_plan and now < _plan_time(today):
            return _plan_time(today)
        if now < s[1] + REVIEW_AFTER:
            return s[1] + REVIEW_AFTER
    for k in range(1, 15):
        day = today + timedelta(days=k)
        if clock.session(datetime(day.year, day.month, day.day, 12, 0, tzinfo=clock.ET)):
            return _plan_time(day)
    return now + timedelta(days=1)


def build(out=OUT, data_dir=DATA, now=None):
    global d
    now = now or datetime.now(timezone.utc)
    d = site_data.load(data_dir, now) or sample_data          # real files once Milton has run, else labelled samples
    due = next_update(now, getattr(d, "PLAN", None), settings.load())
    kit.NOW, kit.NEXT_DUE, kit.LATE_AT = now, due, due + LATE_GRACE
    win = live_window(now, getattr(d, "PLAN", None))
    kit.LIVE_UNTIL = win[1] if win else None
    rows = stats.load_log(Path(data_dir) / "quote_age_log.csv")
    try:
        cfg_ = settings.load()
        g_ = graduation.status(*(lambda t: (t[1], t[0], cfg_, t[2]))(_shadow_files(data_dir)))
        gate_done = (g_.get("A") or {}).get("closed", 0)
    except Exception:
        cfg_, gate_done = settings.load(), 0
    fz = freeze_progress(now)
    kit.TELEMETRY = {"freeze_day": fz[0], "freeze_days": fz[1], "gate_done": gate_done,
                     "gate_need": int(cfg_["graduation_min_trades"]), "sample": d is sample_data, "version": shadow.VERSION,
                     "freeze_label": f"{FREEZE[0]:%b %d, %Y} - {FREEZE[1]:%b %d, %Y}".upper()}
    out = Path(out)
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    pages = {"index.html": page_home(), "live.html": page_live(now), "results.html": page_results(), "brain.html": page_brain(),
             "data.html": page_data(stats.per_source(rows), stats.overview(rows), now),
             "shadows.html": page_shadows(data_dir), "overview.html": page_overview(data_dir)}
    for name, html in pages.items():
        (out / name).write_text(html, encoding="utf-8")
    assets = out / "assets"
    assets.mkdir()
    lib = (KIT_DIR / "vendor" / CHART_LIB).read_bytes()
    if hashlib.sha256(lib).hexdigest() != CHART_LIB_SHA256:          # never publish a library nobody reviewed
        raise RuntimeError("site_kit/vendor/" + CHART_LIB + " does not match its recorded fingerprint")
    (assets / CHART_LIB).write_bytes(lib)
    shutil.copy(KIT_DIR / "vendor" / "LICENSE-lightweight-charts.txt", assets / "LICENSE-lightweight-charts.txt")
    shutil.copy(KIT_DIR / "trades.js", assets / "trades.js")
    charts_dir = Path(data_dir) / "trades"
    if charts_dir.exists():
        (out / "data" / "trades").mkdir(parents=True)
        for f in charts_dir.glob("trade_*.json"):
            shutil.copy(f, out / "data" / "trades" / f.name)
    (out / "robots.txt").write_text("User-agent: *\nDisallow: /\n", encoding="utf-8")
    digest = base64.b64encode(hashlib.sha256(JS.encode("utf-8")).digest()).decode()
    (out / "_headers").write_text(
        "/*\n  X-Robots-Tag: noindex, nofollow, noarchive, nosnippet\n  Cache-Control: no-store\n  Referrer-Policy: no-referrer\n"
        "  X-Content-Type-Options: nosniff\n  X-Frame-Options: DENY\n"
        f"  Content-Security-Policy: default-src 'none'; img-src https: data:; style-src 'unsafe-inline'; "
        f"script-src 'self' 'sha256-{digest}'; connect-src 'self'; base-uri 'none'; form-action 'none'; "
        f"frame-ancestors 'none'\n", encoding="utf-8")
    print(f"Built {len(pages)} pages in {out}")


if __name__ == "__main__":
    build()
