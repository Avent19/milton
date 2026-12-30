"""The look and feel of the website: CSS, small script, page shell, header, pills and tables.
Copied from the meme-coin project so the new site feels the same. Nothing in here is specific to memecoins.
Change BRAND below to rename the site."""
import re
from datetime import datetime, timezone

from ui.fmt import ct, esc
from ui.style import ACCENT, BAD, COLOR, GOOD, LABEL, PATHS, css, icon, verdict_icon

# Milton logo (the owner's design, Dec 26): a steel-gray M whose right half is an amber upward slash, like a rising
# trendline cutting through the letter. Drawn as inline SVG so it is sharp at any size and needs no image file.
LOGO_SHAPES = ('<defs><linearGradient id="mlg" x1="0" y1="0" x2="1" y2="0" gradientUnits="objectBoundingBox">'
               '<stop offset="0" stop-color="#9ca3af"/><stop offset=".52" stop-color="#9ca3af"/>'
               '<stop offset=".68" stop-color="#c8a25a"/><stop offset="1" stop-color="#f59e0b"/></linearGradient></defs>'
               '<polygon fill="url(#mlg)" points="581,321 683,321 840,470 1095,262 800,530 785,545 683,450 683,615 581,615"/>'
               '<polygon fill="#f59e0b" points="720,652 1095,321 1095,615 990,615 990,457"/>')
LOGO = ('<svg class="brand-mark" xmlns="http://www.w3.org/2000/svg" viewBox="570 250 535 415" width="22" height="22" '
        f'role="img" aria-label="Milton logo">{LOGO_SHAPES}</svg>')
FAVICON = "data:image/svg+xml," + __import__("urllib.parse").parse.quote(
    f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="570 250 535 415">{LOGO_SHAPES}</svg>')
BRAND = (f'{LOGO}<span class="br">[</span><span class="wm">MILTON</span><span class="dv">//</span>'
         '<span class="sub">QUANTITATIVE ENGINE</span><span class="br">]</span>')
NOW = datetime.now(timezone.utc)
NEXT_DUE = None       # when the next update is expected (set by build_site.build)
LIVE_UNTIL = None     # end of the sprint Milton is trading in right now (None = not trading)
LATE_AT = None        # when the page should start saying the update is late (NEXT_DUE + a grace period)
TELEMETRY = {}        # top-bar tags set by build_site.build: freeze_day, freeze_days, gate_done, gate_need, sample, build
NAV = (("overview", "/overview.html", "OVERVIEW", "Overview"), ("shadows", "/shadows.html", "SHADOWS", "Shadow tests"),
       ("live", "/live.html", "LIVE", "Live Trading"), ("results", "/results.html", "RESULTS", "Results"),
       ("home", "/", "WATCHLIST", "Watchlist"), ("brain", "/brain.html", "BRAIN", "Milton's Brain"),
       ("data", "/data.html", "DATA", "Data sources"))
NAV_ICON = {   # small line icons for the rail (24x24, drawn with the text color)
    "overview": '<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/>',
    "shadows": '<path d="M12 3 2 8l10 5 10-5z"/><path d="m2 13 10 5 10-5"/>',
    "live": '<circle cx="12" cy="12" r="3"/><path d="M5.6 5.6a9 9 0 0 0 0 12.8M18.4 5.6a9 9 0 0 1 0 12.8"/>',
    "results": '<path d="M3 17 9 11l4 4 8-8"/><path d="M15 7h6v6"/>',
    "home": '<path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/>',
    "brain": '<circle cx="12" cy="12" r="3"/><path d="M12 2v4M12 18v4M2 12h4M18 12h4M5 5l3 3M16 16l3 3M19 5l-3 3M8 16l-3 3"/>',
    "data": '<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/>',
}

MONO = '"JetBrains Mono","Fira Code",ui-monospace,"SF Mono","Cascadia Mono",Menlo,Consolas,"Liberation Mono",monospace'
SANS = MONO           # terminal theme: one monospace face everywhere (system fonts only: no font downloads)

PAGE_CSS = """
html{background:#090b0f}body{margin:0;background:#090b0f;color:#e5e7eb;font-family:__FONT__;font-size:16px;line-height:1.45}
a{color:#f59e0b}b,strong,h1,h2,h3{color:#fff}
.wrap{max-width:1560px;margin:0 auto;padding:22px 24px 150px}
.nav{display:flex;gap:6px;margin:0 0 18px;flex-wrap:wrap}
.nav a{padding:7px 14px;border:1px solid var(--l,rgba(255,255,255,.08));color:#94a3b8;text-decoration:none;font-size:.78rem;letter-spacing:.14em;text-transform:uppercase}
.nav a.on{color:#fff;border-color:#f59e0b}
.layout{display:grid;grid-template-columns:minmax(0,5fr) minmax(300px,2fr);gap:32px;align-items:start}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:16px}
.tile{display:block}.tile.hide{display:none}
.tile details{border-top:1px solid rgba(255,255,255,.08);padding:0 16px}
.tile summary{cursor:pointer;padding:12px 0;font-size:.78rem;letter-spacing:.16em;text-transform:uppercase;color:#94a3b8}
.tile details>div{padding-bottom:14px;font-size:.88rem}.tile details p{margin:.3rem 0}.tile ul{margin:.2rem 0 .6rem;padding-left:1.1rem}
.tip{background:rgba(245,158,11,.09);border-left:2px solid #f59e0b;padding:8px 10px;margin:.6rem 0}
.btn{display:inline-block;background:#f59e0b;color:#0b0c0e;text-decoration:none;padding:7px 14px;font-weight:700;font-size:.82rem;border-radius:3px}
.controls{display:flex;flex-wrap:wrap;gap:12px 18px;align-items:end;margin:0 0 16px;padding:12px 14px;border:1px solid rgba(255,255,255,.08);background:linear-gradient(150deg,#11151d,#0d1016)}
.controls label{display:flex;flex-direction:column;gap:4px;font-size:.62rem;letter-spacing:.18em;text-transform:uppercase;color:#94a3b8}
.controls select,.controls input[type=range]{background:#0d1016;color:#e5e7eb;border:1px solid rgba(255,255,255,.12);padding:6px 8px;font:inherit;font-size:.85rem;letter-spacing:0;text-transform:none}
.controls .ck{flex-direction:row;align-items:center;gap:8px;letter-spacing:.08em}
.holds{max-height:420px;overflow:auto;border:1px solid rgba(255,255,255,.08);padding:0 12px 8px}
.tw{overflow:auto;margin:6px 0 18px}table{border-collapse:collapse;width:100%;font-size:.84rem}
th{text-align:left;color:#94a3b8;font-size:.62rem;letter-spacing:.16em;text-transform:uppercase;padding:8px 10px;border-bottom:1px solid rgba(255,255,255,.14)}
td{padding:8px 10px;border-bottom:1px solid rgba(255,255,255,.06)}
.metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:14px;margin:0 0 18px}
.note{color:#94a3b8;font-size:.84rem;margin:6px 0 14px}
.warnbox{background:rgba(245,158,11,.12);border:1px solid #f59e0b;color:#f59e0b;border-radius:10px;padding:10px 12px;margin:10px 0;font-size:.86rem}
.stale{display:none;color:#f59e0b}
@media(max-width:900px){.layout{grid-template-columns:1fr}.stats4{grid-template-columns:repeat(2,1fr)}.wrap{padding:16px 14px 40px}}
"""

UI_CSS = r"""
:root{--bg:#090b0f;--card:#11151d;--inner:#0d1016;--line:#1f2633;--mut:#94a3b8;--ac:#f59e0b;--sans:__SANS__;--mono:__MONO__}
html,body{background:var(--bg)}
body{font-family:var(--sans);font-size:15px;font-variant-numeric:tabular-nums}
.wrap{padding:18px 24px 48px}
.nav a{border-radius:8px;letter-spacing:.01em;text-transform:none;font-size:.84rem;font-weight:500;border-color:var(--line)}
.nav a.on{border-color:var(--ac)}
.topbar{border-bottom-color:var(--line);margin-bottom:14px;padding-bottom:12px}
.brand{letter-spacing:.16em}
.lab{letter-spacing:0;text-transform:none;font-size:.78rem;color:var(--mut)}
.hero h1{font-size:1.55rem;margin:2px 0 2px;letter-spacing:-.01em}
.hero p{font-size:.84rem;margin:0 0 14px}
time{font-family:var(--mono);font-size:.74rem}
/* legend: a quiet ? icon with a tooltip */
.lg{position:relative;display:inline-block;margin-left:10px;vertical-align:middle;outline:none}
.lg .q{width:20px;height:20px;border-radius:50%;border:1px solid var(--line);color:var(--mut);display:inline-flex;align-items:center;justify-content:center;font-size:.72rem;font-weight:600;cursor:help;background:var(--card)}
.lg:hover .q,.lg:focus .q,.lg:focus-within .q{color:#fff;border-color:var(--ac)}
.lgbox{display:none;position:absolute;right:0;top:28px;z-index:50;background:#11151d;border:1px solid var(--line);border-radius:10px;padding:8px 14px;min-width:190px;box-shadow:0 12px 32px rgba(0,0,0,.5);font-size:.8rem;color:#e5e7eb;white-space:nowrap;text-align:left}
.lg:hover .lgbox,.lg:focus .lgbox,.lg:focus-within .lgbox{display:block}
.lgbox .r{display:flex;align-items:center;gap:10px;line-height:2}
/* KPI cards double as filters */
.stats4{gap:10px;margin-bottom:12px}
button.stat{font:inherit;color:inherit;text-align:left;cursor:pointer;border:1px solid var(--line);border-radius:10px;padding:10px 14px;display:flex;align-items:center;justify-content:space-between;gap:8px}
button.stat:hover{filter:brightness(1.25)}
button.stat.on{box-shadow:0 0 0 1px var(--c) inset,0 0 18px -6px var(--c)}
button.stat:focus-visible{outline:2px solid var(--ac);outline-offset:2px}
.stat .n{font-family:var(--mono);font-size:1.5rem;font-weight:700;margin:0;line-height:1}
.stat .l{gap:8px}.stat .lab{color:#cbd5e1;font-size:.8rem}
/* one-row toolbar */
.bar{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:0 0 8px}
.f{box-sizing:border-box;display:flex;align-items:center;gap:8px;background:var(--card);border:1px solid var(--line);border-radius:8px;padding:0 4px 0 12px;height:36px;font-size:.8rem;color:var(--mut)}
.f:focus-within{border-color:var(--ac)}
.f select{-webkit-appearance:none;appearance:none;background:transparent url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='12' viewBox='0 0 12 12'%3E%3Cpath d='M3 4.5l3 3 3-3' fill='none' stroke='%2394a3b8' stroke-width='1.5' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E") no-repeat right 8px center/12px;border:0;outline:none;color:#e5e7eb;font:inherit;font-size:.86rem;height:34px;padding:0 28px 0 2px;cursor:pointer;border-radius:6px}
.f select option{background:#0d1016;color:#e5e7eb}
.f.rng{padding-right:14px}
.f input[type=range]{-webkit-appearance:none;appearance:none;width:120px;height:4px;border-radius:4px;border:0;margin:0;padding:0;outline:none;cursor:pointer;background:linear-gradient(to right,var(--ac) var(--p,0%),rgba(255,255,255,.14) var(--p,0%))}
.f input[type=range]::-webkit-slider-thumb{-webkit-appearance:none;appearance:none;width:14px;height:14px;border-radius:50%;background:var(--ac);border:2px solid var(--bg);box-shadow:0 0 0 1px var(--ac)}
.f input[type=range]::-moz-range-thumb{width:10px;height:10px;border-radius:50%;background:var(--ac);border:2px solid var(--bg);box-shadow:0 0 0 1px var(--ac)}
.f input[type=range]::-moz-range-track{background:transparent}
.f input[type=range]:focus-visible{box-shadow:0 0 0 3px rgba(45,212,191,.3)}
.f output{font-family:var(--mono);color:#fff;min-width:2ch;text-align:right}
.note{font-size:.8rem;margin:4px 0 12px}
/* compact coin cards */
.grid{grid-template-columns:repeat(auto-fill,minmax(270px,1fr));gap:12px}
article.tile{background:var(--card);border:1px solid var(--line);border-radius:12px;overflow:hidden}
.ch{display:flex;align-items:center;gap:10px;padding:12px 14px 8px}
.tile .logo{width:38px;height:38px;flex:none;border-radius:50%;object-fit:cover;border:1px solid var(--line);font-size:.8rem}
.id{min-width:0;flex:1}
.tile .sym{font-size:1rem;font-weight:650;margin:0;line-height:1.2}
.tile .nm{font-size:.76rem;color:var(--mut)}
.tile .rank{position:static;margin-left:auto;font-family:var(--mono);font-size:.82rem;font-weight:600;letter-spacing:0;color:var(--mut)}
.pills{display:flex;flex-wrap:wrap;align-items:center;gap:6px;padding:0 14px 10px}
.pill{display:inline-flex;align-items:center;gap:5px;font-size:.66rem;font-weight:650;letter-spacing:.04em;text-transform:uppercase;color:var(--c);border-radius:999px;padding:3px 9px 3px 7px}
.pill img{width:12px;height:12px}
.tile .meta{margin:0 0 0 auto;font-size:.72rem;color:var(--mut);letter-spacing:0;text-transform:none}
.tile .foot{display:grid;grid-template-columns:repeat(4,1fr);gap:6px;margin:0;padding:0 14px 12px;border:0}
.tile .foot div{background:var(--inner);border:0;border-radius:8px;padding:6px 8px}
.tile .foot span{font-size:.64rem;letter-spacing:0;text-transform:none;color:var(--mut);margin:0}
.tile .foot b{font-family:var(--mono);font-size:.82rem;font-weight:600}
.tile details{border-top:1px solid var(--line)}
.tile summary{font-size:.76rem;letter-spacing:0;text-transform:none;padding:8px 0}
.tip{border-radius:6px}
/* bot panel */
.gerb .nm2{letter-spacing:.14em;font-size:.9rem}
.chip{border-radius:999px;letter-spacing:.06em;padding:2px 10px}
.gcard{background:var(--card);border:1px solid var(--line);border-radius:12px;box-shadow:none;padding:16px;margin:10px 0 12px}
.tpv{font-family:var(--mono);font-size:2.3rem;font-weight:700;letter-spacing:-.02em;margin-top:2px}
.tpv small{font-size:1.1rem;opacity:.6}
.today{font-family:var(--mono);font-size:.82rem;margin-top:4px}
.kv{display:grid;grid-template-columns:auto 1fr;gap:7px 16px;margin:14px 0 4px;padding:12px 0 0;border-top:1px solid var(--line);font-size:.84rem}
.kv dt{color:var(--mut)}.kv dd{margin:0;text-align:right;font-family:var(--mono)}
.disc{font-size:11.5px;line-height:1.45;color:rgba(238,241,244,.5);margin:14px 0 0;padding-top:10px;border-top:1px solid var(--line)}
.donutwrap{margin-top:10px}.donutwrap text{font-family:var(--sans)}
.mv{border-bottom-color:var(--line)}.mv b,.mv i{font-family:var(--mono);font-size:.74rem}
.gstats{background:var(--card);border:1px solid var(--line);border-radius:12px}
.gstats div{border-right-color:var(--line)}
.gstats span{letter-spacing:0;text-transform:none;font-size:.74rem}
.gstats b{font-family:var(--mono);font-size:1.1rem}
.holds{background:var(--card);border-color:var(--line);border-radius:12px}
.sec{letter-spacing:.01em;text-transform:none;font-size:.82rem;color:#cbd5e1}
.trow{border-bottom-color:var(--line)}.tr{font-family:var(--mono);font-size:.86rem}
.brainline{font-size:.8rem}
th{letter-spacing:.01em;text-transform:none;font-size:.74rem;border-bottom-color:var(--line)}
td{border-bottom-color:var(--line)}
/* unified header */
.hdr{display:grid;grid-template-columns:1fr auto 1fr;align-items:center;gap:12px;padding-bottom:12px;margin-bottom:16px;border-bottom:1px solid var(--line)}
.hdr .nav{margin:0;justify-content:center;flex-wrap:nowrap}
.hdr .nav a{padding:6px 14px;font-size:.8rem}
.hdr .lab{justify-self:end;text-align:right}
[hidden]{display:none!important}
/* pills & chips */
.pl{display:inline-block;font-size:.64rem;font-weight:650;letter-spacing:.05em;text-transform:uppercase;border-radius:999px;padding:2px 9px;white-space:nowrap;background:rgba(143,151,166,.16);color:#94a3b8}
.pl.g{background:rgba(245,158,11,.14);color:#22c55e}.pl.a{background:rgba(245,158,11,.14);color:#f59e0b}
.pl.r{background:rgba(239,68,68,.14);color:#ef4444}.pl.c{background:transparent;border:1px solid var(--ac);color:var(--ac)}
.pl.ch{text-transform:none;letter-spacing:0;font-weight:500;font-size:.7rem;background:rgba(255,255,255,.06);color:#94a3b8;margin-left:6px}
.c2{display:inline-block;font-family:var(--mono);font-size:.72rem;border-radius:6px;padding:1px 7px;margin-right:4px;background:rgba(255,255,255,.06);color:#94a3b8}
.c2.g{background:rgba(34,197,94,.12);color:#22c55e}.c2.r{background:rgba(239,68,68,.12);color:#ef4444}
code.chip{font-family:var(--mono);font-size:.78rem;background:rgba(255,255,255,.08);border-radius:6px;padding:1px 7px;color:#e5e7eb}
.pos-c{color:#22c55e}.neg-c{color:#ef4444}
/* cards, KPI, layout */
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px}
.card h3,.cap{margin:0 0 10px;font-size:.9rem;font-weight:650;color:#e5e7eb}
.cap{font-size:.74rem;font-weight:400;color:var(--mut);margin:8px 0 0}
.kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin:0 0 14px}
.kpi{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px 14px}
.kpi.main{border-top:2px solid var(--ac)}
.kpi .n{font-family:var(--mono);font-size:1.6rem;font-weight:700;line-height:1.15;margin-top:2px}
.kpi .s{font-size:.76rem;color:var(--mut);margin-top:2px}
.r2{display:grid;grid-template-columns:2fr 3fr;gap:14px;margin:0 0 14px;align-items:stretch}
.ar{display:flex;justify-content:space-between;gap:12px;padding:7px 0;font-size:.86rem;border-bottom:1px solid var(--line)}
.ar span{color:var(--mut)}.ar b{font-family:var(--mono);font-weight:500;color:#e5e7eb}
.ar.tot{border-top:1px solid rgba(255,255,255,.22);border-bottom:0;margin-top:4px;padding-top:11px}
.ar.tot span{color:#fff;font-weight:700}.ar.tot b{font-weight:700;font-size:1rem}
/* tabs */
.tabs{display:flex;gap:4px;border-bottom:1px solid var(--line);margin:0 0 4px;flex-wrap:wrap}
.tabs button{font:inherit;font-size:.84rem;background:none;border:0;border-bottom:2px solid transparent;color:var(--mut);padding:10px 14px;cursor:pointer}
.tabs button.on{color:#fff;border-bottom-color:var(--ac)}.tabs button:hover{color:#fff}
.tabs button:focus-visible{outline:2px solid var(--ac);outline-offset:-2px}
table.dt td.num,table.dt th.num{text-align:right;font-family:var(--mono);font-variant-numeric:tabular-nums}
table.dt th.num{font-family:var(--sans)}
table.dt tr.pos{cursor:pointer}table.dt tr.pos:hover td,table.dt tr.pos.open td{background:rgba(255,255,255,.03)}
table.dt tr.pos .tw1{display:inline-block;transition:transform .15s;color:var(--mut)}table.dt tr.pos.open .tw1{transform:rotate(90deg)}
table.dt tr.dtl td{background:rgba(255,255,255,.02);padding:10px 14px}
.dg{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:8px}
.dg div{background:var(--inner);border-radius:8px;padding:7px 10px}.dg>div>span:first-child{display:block;font-size:.68rem;color:var(--mut)}.dg b{font-family:var(--mono);font-size:.84rem;font-weight:500}
.tw{margin:0}
/* brain page */
.top2{display:grid;grid-template-columns:minmax(0,1fr) minmax(280px,380px);gap:20px;align-items:start}
.bgrid{display:grid;grid-template-columns:minmax(0,3fr) minmax(0,2fr);gap:14px;margin-top:14px;align-items:start}
.pb{height:6px;border-radius:6px;background:rgba(255,255,255,.1);overflow:hidden;margin:12px 0 10px}.pb i{display:block;height:100%;background:var(--ac);border-radius:6px}
.pc{display:flex;justify-content:space-between;align-items:center;font-size:.82rem;color:var(--mut)}
.pc b{color:#fff;font-family:var(--mono);font-weight:500}.dot2{display:inline-block;width:7px;height:7px;border-radius:50%;background:#22c55e;margin-right:6px}
.div{position:relative;width:130px;height:8px;background:rgba(255,255,255,.07);border-radius:4px;display:inline-block;vertical-align:middle}
.div:before{content:"";position:absolute;left:50%;top:-3px;bottom:-3px;width:1px;background:rgba(255,255,255,.35)}
.div i{position:absolute;top:0;bottom:0;border-radius:4px}
table.dt tr.grp td{font-size:.72rem;color:var(--ac);font-weight:650;padding-top:14px;border-bottom:1px solid var(--line)}
.bento{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}
.bento h4{margin:0 0 8px;font-size:.84rem;color:#e5e7eb}
.bento .kv2{display:flex;justify-content:space-between;gap:8px;align-items:center;background:var(--inner);border-radius:8px;padding:8px 10px;margin-bottom:6px;font-size:.74rem;color:var(--mut)}
.bento .kv2 b{font-family:var(--mono);font-size:.9rem;font-weight:500;color:#fff;white-space:nowrap}
.callout{margin-top:12px;font-size:.78rem;color:var(--mut);background:rgba(255,255,255,.03);border:1px solid var(--line);border-radius:8px;padding:9px 12px}
.feed{list-style:none;margin:0;padding:0}
.fi{position:relative;padding:0 0 14px 22px;border-left:1px solid var(--line);margin-left:6px}
.fi:before{content:"";position:absolute;left:-4px;top:4px;width:7px;height:7px;border-radius:50%;background:#334155}
.fi.buy:before{background:#22c55e}.fi.sell:before{background:#f59e0b}.fi.warn:before{background:#ef4444}
.ft{font-family:var(--mono);font-size:.7rem;color:var(--mut);margin-bottom:3px}
.fl{display:flex;justify-content:space-between;gap:8px;align-items:center;font-size:.86rem}
.fl .m{display:flex;align-items:center;gap:7px;flex-wrap:wrap;min-width:0}
.fl .p{font-family:var(--mono);color:var(--mut);font-size:.8rem}
.fs{font-size:.76rem;color:var(--mut);margin-top:2px}
@media(max-width:900px){
.hdr{grid-template-columns:1fr auto}.hdr .nav{grid-column:1/-1;order:3;justify-content:flex-start}
.kpis{grid-template-columns:repeat(2,1fr)}.r2,.top2,.bgrid{grid-template-columns:1fr}.bento{grid-template-columns:1fr}
.div{width:90px}}
@media(max-width:900px){.wrap{padding:14px 12px 40px}.stats4{grid-template-columns:repeat(2,1fr)}.f{flex:1 1 calc(50% - 8px);min-width:0}.f select{flex:1;min-width:0;width:100%}.f.rng{flex-basis:100%}.f input[type=range]{flex:1;width:auto}.lgbox{right:auto;left:-120px}}
"""

THEME_CSS = r"""
/* ---- Milton: matte black + institutional green. Loaded last, so it wins. ---- */
html,body{background:#090b0f;color:#fff}
a{color:#22c55e}
.wrap{padding:26px 24px 56px}
/* top telemetry bar */
.hdr{display:block;background:#0d1016;border-bottom:1px solid #1f2633;padding:0;margin:0;position:sticky;top:0;z-index:40}
.hdr-in{display:flex;align-items:center;justify-content:space-between;gap:10px 18px;flex-wrap:wrap;padding:8px 18px;min-height:40px}
.brand{display:flex;align-items:center;gap:6px;color:#e5e7eb;font-size:.78rem;letter-spacing:.04em;font-weight:600;white-space:nowrap}
.brand-mark{display:block;flex:none;width:26px;height:22px;margin-right:6px}
.brand .wm{font-weight:700;color:#e5e7eb}.brand .br{color:#64748b}
.brand .dv{color:#64748b;padding:0 2px}
.brand .sub{color:#e5e7eb;font-weight:600}
.tele{display:flex;flex-wrap:wrap;gap:6px 14px;align-items:center;font-size:.72rem;color:#94a3b8;letter-spacing:.03em}
.tele .tg{white-space:nowrap}.tele .tg b{color:#e5e7eb;font-weight:500}
.tele .tg.mode{color:#f59e0b;background:rgba(245,158,11,.1);border:1px solid rgba(245,158,11,.45);padding:2px 8px;border-radius:2px}
.tele .tg.mode b{color:#f59e0b}
.tele .tg.feed-live b{color:#ef4444}
.hdr .lab{color:#94a3b8;font-size:.72rem;letter-spacing:.03em;text-transform:none;max-width:none;line-height:1.5}
.hdr .stale{color:#f59e0b}
.hdr .lg .q{background:transparent;border-color:#334155;color:#94a3b8;border-radius:2px}
.hdr .lg:hover .q,.hdr .lg:focus .q,.hdr .lg:focus-within .q{border-color:#f59e0b;color:#f59e0b}
.lgbox{background:#11151d;border-color:#1f2633;color:#e5e7eb;border-radius:3px}
/* left rail */
.frame{display:grid;grid-template-columns:212px minmax(0,1fr);min-height:calc(100vh - 41px)}
.rail{border-right:1px solid #1f2633;background:#0b0e13;display:flex;flex-direction:column;justify-content:space-between;position:sticky;top:41px;height:calc(100vh - 41px);overflow:auto}
.rail .rt{padding:16px 18px 8px;font-size:.68rem;color:#64748b;letter-spacing:.12em}
.rail .nav{display:flex;flex-direction:column;gap:0;margin:0;flex-wrap:nowrap}
.rail .nav a{display:flex;align-items:center;gap:8px;padding:9px 18px;border:0;border-left:2px solid transparent;border-radius:0;color:#94a3b8;font-size:.76rem;letter-spacing:.05em;text-transform:uppercase;text-decoration:none;white-space:nowrap}
.rail .nav a .nk{color:#64748b}
.rail .nav a:hover{color:#e5e7eb;background:#11151d}
.rail .nav a.on{color:#f59e0b;background:#151b25;border-left-color:#f59e0b}.rail .nav a.on .nk{color:#f59e0b}
.rail .rf{padding:12px 18px 16px;border-top:1px solid #1f2633;font-size:.64rem;color:#64748b;line-height:1.7;letter-spacing:.04em}
.rail .rf b{color:#94a3b8;font-weight:500}
/* page headings */
.hero .lab{color:#f59e0b;text-transform:uppercase;letter-spacing:.14em;font-weight:600;font-size:.72rem}
.hero h1{color:#fff;font-size:1.7rem;font-weight:700}
.hero p{color:#94a3b8}
.note{color:#94a3b8}
/* watchlist: filter cards, controls, stock cards */
button.stat{position:relative;overflow:hidden;background:#11151d;border:1px solid #1f2633;border-radius:8px;padding:12px 14px 12px 18px;color:#fff;box-shadow:none}
button.stat::before{content:"";position:absolute;left:0;top:0;bottom:0;width:3px;background:var(--c)}
button.stat:hover{filter:none;background:#151b25;border-color:#334155}
button.stat.on{background:#11151d;border-color:#f59e0b;box-shadow:none}
.stat .n{color:#fff}.stat .lab{color:#94a3b8}
.f{background:#0d1016;border:1px solid #2a3342;color:#94a3b8}
.f:focus-within{border-color:#f59e0b;box-shadow:0 0 0 3px rgba(245,158,11,.25)}
.f select{color:#fff}.f select option{background:#0d1016;color:#fff}
.f input[type=range]{background:linear-gradient(to right,#f59e0b var(--p,0%),#2a3342 var(--p,0%))}
.f input[type=range]::-webkit-slider-thumb{background:#f59e0b;border:2px solid #0d1016;box-shadow:0 0 0 1px #f59e0b}
.f input[type=range]::-moz-range-thumb{background:#f59e0b;border:2px solid #0d1016;box-shadow:0 0 0 1px #f59e0b}
.f input[type=range]:focus-visible{box-shadow:0 0 0 3px rgba(245,158,11,.3)}
article.tile{background:#11151d;border:1px solid #1f2633;border-radius:10px}
.tile .logo{width:38px;height:38px;flex:none;border-radius:8px;display:flex;align-items:center;justify-content:center;background:#1a202b;border:1px solid #2a3342;color:#fff;font-weight:700;font-size:.78rem;letter-spacing:.02em}
.tile .sym{color:#fff}.tile .nm{color:#94a3b8}.tile .meta{color:#94a3b8}.tile .rank{color:#64748b}
.tile .foot div{background:#0d1016;border:1px solid #1a202b}
.tile .foot span{color:#94a3b8}.tile .foot b{color:#fff}
.pill{border:1px solid #334155}
.pill.v-STRONGER,.pill.v-hold{background:#0f2a1a;color:#22c55e;border-color:#22c55e}
.pill.v-VOLATILE{background:#2a1d08;color:#f59e0b;border-color:#f59e0b}
.pill.v-AVOID{background:#2a1215;color:#ef4444;border-color:#ef4444}
.pill.v-WEAK{background:#1a202b;color:#64748b;border-color:#334155}
/* Milton panel */
.gerb .nm2{color:#fff}
.gerb .chip{text-transform:uppercase;white-space:nowrap}
.chip.off{color:#94a3b8;border-color:#334155}
.dot2.off{background:#475569}
.chip{background:transparent}
.gcard{background:#11151d;border:1px solid #1f2633;border-radius:10px}
.tpv{color:#fff}.tpv small{color:#94a3b8;opacity:1}
.kv{border-top-color:#1a202b}.kv dt{color:#94a3b8}.kv dd{color:#fff}
.disc{color:#64748b;border-top-color:#1a202b}
/* cards and KPIs */
.card{background:#11151d;border:1px solid #1f2633;border-radius:10px}
.card h3{color:#fff}.cap{color:#94a3b8}
.kpi{background:#11151d;border:1px solid #1f2633;border-radius:8px;color:#fff}
.kpi.main{border-top:2px solid #f59e0b}
.kpi .n{color:#fff}.kpi .s,.kpi .lab{color:#94a3b8}
.kpi.prov{position:relative}
.sdot{position:absolute;top:14px;right:14px;width:8px;height:8px;border-radius:50%;background:var(--d)}
.ar{border-bottom:1px solid #1a202b}.ar span{color:#94a3b8}.ar b{color:#fff}
.ar.tot{border-top:1px solid #334155}
.pos-c{color:#22c55e}.neg-c{color:#ef4444}
/* tabs and tables */
.tabs{border-bottom:1px solid #1f2633}
.tabs button{color:#64748b}.tabs button:hover{color:#fff}
.tabs button.on{color:#fff;border-bottom-color:#f59e0b}
th{color:#94a3b8}
table.dt thead th{background:#0d1016;border-bottom:1px solid #1f2633}
table.dt td{border-bottom:1px solid #1a202b}
table.dt tbody tr:hover td,table.dt tr.pos:hover td,table.dt tr.pos.open td{background:#151b25}
table.dt tr.dtl td{background:#0d1016}
.pl{background:#1a202b;color:#64748b}
.pl.g{background:#0f2a1a;color:#22c55e}.pl.a{background:#2a1d08;color:#f59e0b}
.pl.r{background:#2a1215;color:#ef4444}.pl.n{background:#1a202b;color:#64748b}
.pl.ch{background:#1a202b;color:#94a3b8}
code.chip{font-family:var(--mono);font-size:.78rem;background:#0d1016;border:1px solid #2a3342;border-radius:6px;padding:1px 7px;color:#cbd5e1}
/* Milton's Brain */
.below{margin-top:14px}
.smp{margin-left:8px;vertical-align:middle}
.practice h3{margin:0}
.practice .pb{background:#1a202b;margin:14px 0 12px}
.practice .cap{margin-top:12px}
.prac{display:block;margin:10px 0 0;color:#94a3b8;text-decoration:none;font-size:.78rem}
.prac:hover{color:#fff}.prac b{color:#fff;font-family:var(--mono);font-weight:600}
.prac .pb{display:block;height:4px;margin:6px 0 0;background:#1a202b}
.ef{display:flex;align-items:center;gap:12px}
.ef b{display:inline-block;min-width:58px;font-family:var(--mono);font-weight:500;color:#fff}
.ef b.pos-c{color:#22c55e}.ef b.neg-c{color:#ef4444}
.div{background:#1a202b}.div:before{background:#64748b}
.lesson{display:block;min-width:260px;color:#94a3b8;font-size:.8rem;line-height:1.45}
.callout{color:#94a3b8;background:#0d1016;border:1px solid #1a202b}
/* strategy guardrails */
.guard{border-top:2px solid #f59e0b}
.gsec+.gsec{border-top:1px solid #1a202b;margin-top:18px;padding-top:16px}
.gh{margin:0 0 10px;font-size:.72rem;letter-spacing:.12em;text-transform:uppercase;color:#94a3b8;font-weight:600}
/* live status: red dot while Milton trades, gray otherwise */
.ldot{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:7px;vertical-align:middle;background:#64748b;flex:none}
.ldot.on{background:#ef4444;animation:lpulse 1.6s infinite}
@keyframes lpulse{0%{box-shadow:0 0 0 0 rgba(239,68,68,.6)}70%{box-shadow:0 0 0 7px rgba(239,68,68,0)}100%{box-shadow:0 0 0 0 rgba(239,68,68,0)}}
@media (prefers-reduced-motion:reduce){.ldot.on{animation:none}}
.livebadge{color:#fff;background:#ef4444;border-radius:999px;padding:1px 9px;font-size:.7rem;font-weight:700;letter-spacing:.03em;display:inline-block;margin-bottom:3px}
.hdr-in{height:auto;min-height:56px;padding-top:6px;padding-bottom:6px}.hdr .lab{line-height:1.45;max-width:360px}
.hdr .nav a{white-space:nowrap}
@media(max-width:640px){.livebadge .lb-long{display:none}.hdr .lab{max-width:190px;font-size:.68rem}}
.lstat{display:flex;align-items:center;gap:4px;flex-wrap:wrap;font-size:.92rem;color:#94a3b8;margin:4px 0 14px}.lstat b{color:#fff}
.lstat.on b{color:#ef4444}
/* trade charts (Results and Live Trading pages) */
.tchart-wrap{position:relative}
.tc-delay{position:absolute;top:8px;left:8px;z-index:3;background:rgba(13,14,14,.88);border:1px solid #f59e0b;color:#f59e0b;
font-family:var(--mono);font-size:.7rem;border-radius:6px;padding:2px 8px;pointer-events:none}
tr[data-trade]{cursor:pointer}tr[data-trade]:hover td{background:#151b25}tr[data-trade].sel td{background:rgba(255,171,26,.10);box-shadow:inset 0 1px 0 rgba(255,171,26,.25)}
tr[data-trade]:focus-visible{outline:2px solid #f59e0b;outline-offset:-2px}
.tchart{margin-top:14px}.tchart .tc-top{display:flex;justify-content:space-between;align-items:flex-start;gap:12px}
#tchart-head{flex:1;min-width:0}
.tc-title{font-size:.95rem;color:#94a3b8;margin-bottom:10px}.tc-title b{color:#fff;font-size:1.1rem;margin-right:4px}
.tc-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:8px;margin-bottom:12px}
.tc-grid div{background:#0d1016;border:1px solid #1a202b;border-radius:8px;padding:7px 10px}
.tc-grid span{display:block;font-size:.68rem;color:#94a3b8}.tc-grid b{font-family:var(--mono);font-size:.84rem;font-weight:500;color:#fff}
.tc-grid b.pos-c{color:#22c55e}.tc-grid b.neg-c{color:#ef4444}
.tchart-box{height:380px;width:100%;border:1px solid #1a202b;border-radius:8px;overflow:hidden}
.tc-x{font:inherit;font-size:.8rem;background:#0d1016;color:#94a3b8;border:1px solid #2a3342;border-radius:6px;padding:4px 10px;cursor:pointer}
.tc-x:hover{color:#fff;border-color:#f59e0b}
@media(max-width:640px){.tchart-box{height:300px}}
.ph{margin:16px 0 8px;font-size:.72rem;letter-spacing:.12em;text-transform:uppercase;color:#94a3b8;font-weight:600}
.pgrid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px}
.pt{display:flex;justify-content:space-between;align-items:center;gap:12px;background:#0d1016;border:1px solid #1a202b;border-radius:8px;padding:10px 12px}
.pt:hover{background:#151b25}
.ptt{color:#fff;font-size:.86rem;font-weight:500}
.ptk{margin-top:2px;font-family:var(--mono);font-size:.66rem;color:#64748b}
.ptv{font-family:var(--mono);font-size:.98rem;font-weight:600;color:#fff;white-space:nowrap}
.ptv.neg{color:#ef4444}.ptv.pos{color:#22c55e}
/* data sources: quiet reference panel */
.note-card{margin-top:14px;background:#0d1016;border:1px solid #1f2633;color:#94a3b8;line-height:1.6}
.note-card h3{color:#fff}.note-card b{color:#fff}
.note-card li{margin:.35rem 0}.note-card li::marker{color:#f59e0b}
@media(max-width:1100px){.pgrid{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(max-width:640px){.pgrid{grid-template-columns:1fr}}
@media(max-width:900px){
.frame{grid-template-columns:minmax(0,1fr)}
.rail{position:static;height:auto;border-right:0;border-bottom:1px solid #1f2633}
.rail .rt,.rail .rf{display:none}
.rail .nav{flex-direction:row;overflow-x:auto}
.rail .nav a{border-left:0;border-bottom:2px solid transparent;padding:10px 12px}
.rail .nav a.on{border-bottom-color:#f59e0b}
.hdr{position:static}
.card{min-width:0}
.top2,.bgrid,.r2{grid-template-columns:minmax(0,1fr)}
.hdr-in{grid-template-columns:1fr auto;height:auto;padding:10px 14px}
.hdr .nav{grid-column:1/-1;order:3;justify-content:flex-start;height:44px;overflow-x:auto}
.hdr .nav a{padding:0 12px}}
/* ---- terminal panels: square-ish, 1px slate borders, bracketed headers, tabular numbers ---- */
body{font-size:14px}
.wrap{max-width:none;margin:0;padding:18px 20px 56px}
.card,.kpi,.gcard,article.tile,.holds,.gstats,button.stat,.tc-grid div,.pt,.dg div,.bento .kv2,.tile .foot div,.callout,.f,.tchart-box{border-radius:3px}
.card,.kpi,.gcard,article.tile{background:#11151d;border:1px solid #1f2633}
.card h3{font-size:.76rem;font-weight:600;letter-spacing:.06em;text-transform:uppercase;color:#e5e7eb}
.card h3::before{content:"[";color:#64748b;margin-right:2px}.card h3::after{content:"]";color:#64748b;margin-left:2px}
.hero .lab::before{content:"// "}
.hero h1{font-size:1.25rem;letter-spacing:0;font-weight:600}
.pl,.pill,.chip,.livebadge,code.chip,.c2{border-radius:2px}
.lg .q{border-radius:2px}
.kpi .n,.tpv,.stat .n{font-weight:600}
td,th,time,.num,.n,b,.ptv,.tr,.tpv,.kv dd,.tsvg text{font-variant-numeric:tabular-nums}
th{text-transform:uppercase;letter-spacing:.06em;font-size:.66rem}
.pb{border-radius:0;background:#1a202b}.pb i{border-radius:0;background:#f59e0b}
a{color:#f59e0b}
/* overview dashboard */
.ov{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:14px}
.ov .card{margin:0;display:flex;flex-direction:column;min-width:0}
.ov .w2{grid-column:span 2}.ov .w3{grid-column:span 3}.ov .w4{grid-column:1/-1}
.ph2{display:flex;justify-content:space-between;align-items:baseline;gap:8px;margin:0 0 12px;font-size:.76rem;letter-spacing:.06em;color:#e5e7eb;font-weight:600}
.ph2{flex-wrap:wrap}.ph2 span{color:#64748b;font-weight:400;font-size:.66rem;white-space:nowrap}
.gwrap{display:flex;flex-direction:column;align-items:center;gap:8px;flex:1;justify-content:center}
.gwrap .gauge{width:min(190px,100%);height:auto}
.gwrap .meter{width:min(200px,100%);height:8px}
.gcap{font-size:.66rem;color:#64748b;letter-spacing:.06em;text-align:center}
.tsvg text{font-family:var(--mono)}
.g-pct{font-size:22px;font-weight:700}.g-sub{font-size:8.5px;letter-spacing:.06em}
.d-lab{font-size:12.5px;letter-spacing:.02em}.d-pct{font-size:20px;font-weight:700}.d-sub{font-size:8px;letter-spacing:.1em}
.big{font-family:var(--mono);font-size:2.1rem;font-weight:700;line-height:1.1;text-align:center;margin-top:6px}
.big.pos{color:#f59e0b}.big.neg{color:#ef4444}
.bsub{text-align:center;font-size:.8rem;margin:2px 0 10px}
.ov .spark.lg2{width:100%;height:70px}
.foot2{margin-top:auto;padding-top:10px;text-align:center;font-size:.68rem;color:#64748b;letter-spacing:.05em}
.foot2 b{color:#94a3b8;font-weight:500}
.eff{display:flex;flex-direction:column;gap:0}
.eff div{padding:10px 0;border-bottom:1px solid #1a202b}.eff div:last-child{border-bottom:0}
.eff span{display:block;font-size:.66rem;color:#64748b;letter-spacing:.06em}
.eff b{font-family:var(--mono);font-size:1.15rem;color:#e5e7eb;font-weight:600}
.mx{width:100%;border-collapse:collapse;font-size:.76rem}
.mx td{padding:8px 8px;border-bottom:1px solid #1a202b;white-space:nowrap;vertical-align:middle}
.mx td.k{color:#f59e0b}.mx .nm3{color:#e5e7eb}.mx .lbl{color:#64748b;margin-right:4px}
.mx .spark{width:120px;height:26px;display:block}.mx .meter{width:90px;height:7px;display:block}
.mx tr.hot td{background:rgba(245,158,11,.06)}
.tag{color:#94a3b8}.tag.hot{color:#f59e0b}.tag.ok{color:#22c55e}.tag.bad{color:#ef4444}
.mxw{overflow-x:auto}
.dwrap .donut{width:100%;max-width:420px;height:auto;display:block;margin:0 auto}
.mix{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:6px;margin-top:12px;padding-top:10px;border-top:1px solid #1a202b}
.mix .mh{grid-column:1/-1;font-size:.64rem;color:#64748b;letter-spacing:.06em}
.mix div{text-align:center;font-size:.7rem;color:#94a3b8}.mix b{display:block;color:#e5e7eb;font-family:var(--mono);font-size:.86rem;font-weight:500}
.mix .meter{width:100%;height:5px;margin-top:4px}
.evt td.st{color:#22c55e}.evt td.st.open{color:#f59e0b}
table[data-log] td{white-space:nowrap}
.hdr .lab{text-align:left}
@media(max-width:1500px){.hdr .lab{flex-basis:100%}}
@media(max-width:1200px){.ov{grid-template-columns:repeat(2,minmax(0,1fr))}.ov .w3{grid-column:1/-1}}
@media(max-width:640px){.mx tr{display:flex;flex-wrap:wrap;align-items:center;gap:6px 14px;padding:10px 0;border-bottom:1px solid #1a202b}
.mx td{border:0;padding:0}.mx td.nm3{flex-basis:100%;white-space:normal}.mx .spark{width:100px}
.ov{grid-template-columns:minmax(0,1fr)}.ov .w2,.ov .w3{grid-column:auto}.big{font-size:1.7rem}
.mix{grid-template-columns:repeat(3,minmax(0,1fr))}.tele .tg.opt{display:none}}
/* ---- slim icon rail (like Gerbert) ---- */
.frame{grid-template-columns:96px minmax(0,1fr)}
.rail .rt{display:none}
.rail .nav a{flex-direction:column;gap:5px;padding:12px 4px;text-align:center;border-left-width:2px;font-size:.6rem;letter-spacing:.04em}
.rail .nav a .nl{display:flex;flex-direction:column;align-items:center;gap:1px;line-height:1.25}
.rail .nav a .nk{font-size:.56rem}
.rail .nav a .ldot{margin:0 0 2px}
.rail .nav a .ni{color:inherit}
.rail .rf{padding:10px 8px 14px;font-size:.56rem;text-align:center}
.hdr-in{flex-wrap:nowrap;min-height:44px;padding:6px 16px}
@media(min-width:901px){.hdr{height:45px;box-sizing:border-box;overflow:hidden}.hdr-in{height:44px;box-sizing:border-box;padding-top:0;padding-bottom:0}}
.tele{flex-wrap:nowrap;overflow:hidden;min-width:0}
.hdr .lab{flex:0 1 auto;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;flex-basis:auto!important;text-align:right}
.hdr .nx{display:none}
@media(min-width:2200px){.hdr .nx{display:inline}}
.rail{top:45px;height:calc(100vh - 45px)}.frame{min-height:calc(100vh - 45px)}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
/* ---- one-screen overview grid ---- */
.ov-fit{grid-template-columns:minmax(0,5fr) minmax(0,2.45fr) minmax(0,2.45fr) minmax(0,3.9fr);grid-auto-rows:auto;gap:12px}
.ov-fit>[data-panel-id="01"]{grid-column:span 2}.ov-fit .tall{grid-row:1/3;grid-column:4}
.ov-fit .card{padding:12px 14px;overflow:hidden}
.ov-fit .pbody{flex:1;min-height:0;overflow:auto;display:flex;flex-direction:column;scrollbar-width:thin;scrollbar-color:#334155 transparent}
.ov-fit .ph2{margin-bottom:8px;flex:none}
.pnlrow{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:6px}
.pnlrow .big{margin:0;text-align:left;font-size:1.9rem}
.chip2{font-family:var(--mono);font-size:.68rem;padding:2px 7px;border-radius:2px;border:1px solid #334155;color:#94a3b8;white-space:nowrap}
.chip2.pos{color:#22c55e;border-color:rgba(34,197,94,.45);background:rgba(34,197,94,.08)}
.chip2.neg{color:#ef4444;border-color:rgba(239,68,68,.45);background:rgba(239,68,68,.08)}
.lgd{margin-left:auto;font-size:.62rem;color:#64748b;letter-spacing:.04em;display:flex;align-items:center;gap:6px}
.lgd .sw{display:inline-block;width:14px;height:2px;background:#22c55e}.lgd .sw.s{background:repeating-linear-gradient(90deg,#64748b 0 4px,transparent 4px 7px)}
.chartbox{flex:1;min-height:150px;position:relative}
.chartbox .lchart{position:absolute;inset:0;width:100%;height:100%}
.ax{font-size:12px}
.gates{display:grid;grid-template-columns:1fr 1fr;gap:12px;height:100%}
.gates>div{display:flex;flex-direction:column;min-width:0}
.gates .gwrap{gap:6px}.gates .gwrap .gauge{width:min(200px,100%);max-height:calc(100% - 60px)}.gates .gwrap .meter{width:min(170px,100%)}
.boxes{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:6px}
.boxes div{background:#0d1016;border:1px solid #1f2633;border-radius:3px;padding:8px 10px}
.boxes b{display:block;font-family:var(--mono);font-size:1.05rem;color:#e5e7eb;font-weight:600}
.boxes span{font-size:.58rem;color:#64748b;letter-spacing:.04em}
.kv3{display:flex;justify-content:space-between;gap:10px;padding:6px 0;border-bottom:1px solid #1a202b;font-size:.72rem}
.kv3:last-child{border-bottom:0}.kv3 span{color:#94a3b8}.kv3 b{font-family:var(--mono);color:#e5e7eb;font-weight:500;white-space:nowrap}
.ov-fit .mx th{position:sticky;top:0;background:#11151d;font-size:.6rem;color:#64748b;padding:6px 8px;border-bottom:1px solid #1f2633;text-align:left;font-weight:500}
.ov-fit .mx th.num,.ov-fit .mx td.num{text-align:right}
.ov-fit .mx td{padding:6px 8px}.ov-fit .mx td.k{font-weight:700}.ov-fit .mx .nm3{white-space:normal;min-width:150px;font-size:.7rem}
.ov-fit .mx .spark{width:84px;height:22px}.ov-fit .mx td:last-child{padding-right:2px}
.gates .gcap{min-height:2.6em}.gates .ph2{flex-wrap:wrap}.gates .gwrap{min-height:0}.gates .gwrap .gauge{flex:0 1 auto;min-height:0}
@media(max-width:1700px){.ov-fit .mx .dcol{display:none}.ov-fit .mx .nm3{min-width:96px}.ov-fit .mx td,.ov-fit .mx th{padding-left:5px;padding-right:5px}}
.evl{list-style:none;margin:0;padding:0}
.evl li{padding:8px 0;border-bottom:1px solid #1a202b}
.evl .l1{display:flex;align-items:center;gap:8px}.evl .l1 b{color:#e5e7eb;font-size:.8rem}.evl .l1 .chip2{margin-left:auto}
.evl .l2{font-size:.64rem;color:#64748b;margin-top:3px}
.evl .st{color:#22c55e}.evl .st.open{color:#f59e0b}
.ov-fit .dwrap .donut{max-width:440px}
.tall .pbody{justify-content:space-evenly;gap:14px}.tall .mix{grid-template-columns:minmax(0,1fr);gap:9px;margin:0}
.tall .mix div:not(.mh){display:grid;grid-template-columns:64px minmax(0,1fr) 40px;align-items:center;gap:8px;text-align:left}
.tall .mix b{order:0}.tall .mix .meter{order:1;height:8px;margin:0}.tall .mix .mv2{order:2;text-align:right}.tall .mix .mh{margin-bottom:2px}
.ov-fit .cap{font-size:.62rem;margin-top:8px}
@media(min-width:1100px) and (min-height:540px){
.wrap:has(.ov-fit){padding:12px 14px;height:calc(100vh - 45px);box-sizing:border-box;overflow:hidden}
.ov-fit{height:100%;grid-template-rows:minmax(0,1fr) minmax(0,1fr)}
.ov-fit .card{min-height:0}}
@media(max-width:1099px){.ov-fit{grid-template-columns:repeat(2,minmax(0,1fr))}.ov-fit .big1{grid-column:1/-1}.ov-fit>[data-panel-id="01"]{grid-column:1/-1}.ov-fit .tall{grid-row:auto;grid-column:1/-1}.chartbox{min-height:220px}}
/* ---- dashboard lamps: lit things glow in their own color on near-black glass ---- */
.card,.kpi,.gcard,article.tile{background:#0b0e14;box-shadow:inset 0 1px 0 rgba(148,163,184,.07)}
.ov-fit .mx th{background:#0b0e14}
.tsvg .lit{filter:drop-shadow(0 0 2px currentColor) drop-shadow(0 0 6px currentColor)}
.tsvg .lampt{paint-order:stroke;filter:drop-shadow(0 0 5px rgba(255,171,26,.55))}
.donut .lampt{filter:none}
.d-call{font-size:12px;font-weight:600}.d-big{font-size:30px;font-weight:700;filter:drop-shadow(0 0 5px rgba(255,171,26,.55))}.d-sub{letter-spacing:.06em}
.pos-c,.big.pos,.chip2.pos,.pl.g{color:#3df07f;text-shadow:0 0 8px rgba(34,224,107,.55)}
.neg-c,.big.neg,.chip2.neg,.pl.r{color:#ff5a52;text-shadow:0 0 8px rgba(255,59,59,.6)}
.pl.a,.pl.c,.tag.hot,.mx td.k,.hero .lab{text-shadow:0 0 8px rgba(255,171,26,.5)}
.chip2.pos{box-shadow:0 0 10px rgba(34,224,107,.18)}.chip2.neg{box-shadow:0 0 10px rgba(255,59,59,.2)}
.pb{background:#2a1d0c}.pb i{background:linear-gradient(180deg,#ffab1a,#fff0c9 50%,#ffab1a);box-shadow:0 0 8px rgba(255,171,26,.7)}
.ldot.on,.livebadge{box-shadow:0 0 10px 1px rgba(255,59,59,.8)}.sdot{box-shadow:0 0 8px 1px var(--d)}
.nav a.on .ni{filter:drop-shadow(0 0 5px rgba(255,171,26,.9))}.nav a.on .nl{text-shadow:0 0 8px rgba(255,171,26,.6)}
.dot2:not(.off){box-shadow:0 0 8px currentColor}
/* ---- every tab fits one screen; long panels scroll inside, their titles stay put ---- */
.fit .fgrid>.card,.fit .r2>.card{margin:0}.fit .fgrid{display:grid;gap:12px;grid-template-columns:minmax(0,1fr)}
.fit .r2{margin:0}
@media(min-width:1100px) and (min-height:540px){
.wrap:has(.fit){padding:12px 14px;height:calc(100vh - 45px);box-sizing:border-box;overflow:hidden}
.fit{height:100%;display:flex;flex-direction:column;gap:10px;min-height:0}
.fit>*{flex:none;margin:0}
.fit .hero h1{margin:0;font-size:1.1rem}.fit .hero p{margin:0;font-size:.76rem}.fit .hero .lab{display:none}
.fit .kpis{margin:0}.fit .kpi{padding:8px 12px}.fit .kpi .n{font-size:1.25rem}
.fit>.fgrid,.fit>.layout{flex:1;min-height:0;align-items:stretch;gap:12px}
.fit .card,.fit .layout>div,.fit .layout>aside{min-height:0;overflow:auto;margin:0;scrollbar-width:thin;scrollbar-color:#6b4a12 transparent}
.fit .card{padding:0 14px 12px}
.fit .card>h3,.fit .card>.tabs{position:sticky;top:0;left:0;z-index:5;background:#0b0e14;margin:0;padding:11px 0 8px}
.fit .card>.tabs{padding:4px 0 0}
.fit .card>p.note:first-child,.fit .card>.pc:first-child{padding-top:12px}
.fit .tw{overflow:visible;margin:0}
.fit .card .kpis{grid-template-columns:repeat(2,minmax(0,1fr))}
.fit-shadows .fgrid{grid-template-columns:minmax(0,2.7fr) minmax(0,1fr);grid-template-rows:minmax(0,1.25fr) minmax(0,1fr)}
.fit-shadows .fgrid>.card:first-child{grid-row:1/3}
.fit-shadows table.dt td{padding-top:6px;padding-bottom:6px}
.fit-live .fgrid{grid-template-columns:minmax(0,1fr) minmax(0,1.15fr);grid-template-rows:minmax(0,1fr) minmax(0,1fr)}
.fit-live .fgrid>.tchart{grid-column:2;grid-row:1/3}
.fit-live .fgrid>.card:first-child:nth-last-child(2){grid-row:1/3}
.fit-live .fgrid.one,.fit-live .fgrid:has(.tchart[hidden]){grid-template-columns:minmax(0,1fr)}
.fit-live .fgrid.one{grid-template-rows:auto minmax(0,1fr)}
.fit .tchart:not([hidden]){display:flex;flex-direction:column;padding-top:12px}
.fit .tchart .tchart-wrap{flex:1 1 0;min-height:200px}.fit .tchart .tchart-box{height:100%}
.fit .tchart .tc-top,.fit .tchart .cap{flex:none}
.fit .tc-grid{grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:6px;margin-bottom:8px}.fit .tc-grid div{padding:4px 8px}
.fit-results .fgrid{position:relative;grid-template-columns:repeat(2,minmax(0,1fr));grid-template-rows:minmax(0,1.15fr) minmax(0,1fr)}
.fit-results .fgrid>.r2{min-height:0;grid-template-columns:minmax(0,2fr) minmax(0,3fr);gap:12px}
.fit-results .fgrid>.card:nth-child(n+3){grid-column:1/-1}
.fit-results .fgrid>.r2:first-child{grid-column:1/-1}.fit-results .fgrid>.r2:first-child+.card{grid-column:1/-1}
.fit-results .fgrid>.tchart{position:absolute;inset:0;z-index:20;border-color:#f59e0b}
.fit-results .fgrid svg{max-height:180px}.fit-results .fgrid .kpi{padding:5px 10px}.fit-results .fgrid .kpi .n{font-size:1rem;margin:0}
.fit-results .fgrid .kpi .s{font-size:.66rem;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;margin:0}
.fit-results .fgrid .kpis{gap:6px;margin-bottom:6px}.fit-results .ar{padding-top:4px;padding-bottom:4px;font-size:.76rem}
.fit table.dt{font-size:.76rem}.fit table.dt td{padding:6px 8px;vertical-align:top}.fit table.dt th{padding:6px 8px}
.fit .card>h3{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;height:18px;line-height:18px;box-sizing:content-box}
.fit .card>h3~.tw thead th{position:sticky;top:37px;z-index:4}
.fit .lesson{min-width:640px;font-size:.74rem}.fit-brain .ef>*:last-child{width:70px!important;min-width:0}.fit-brain .ef{gap:6px}.fit-brain .ef b{min-width:46px}
.fit-brain>.bgrid+.card td{white-space:nowrap}.fit-brain>.bgrid+.card td:last-child{white-space:normal}
.fit .cap,.fit .note{font-size:.72rem}.fit .card>p,.fit .card ol,.fit .card ul{font-size:.76rem}
.fit-home .layout{grid-template-columns:minmax(0,1fr) minmax(300px,360px)}
.fit-home .stats4,.fit-home .bar{margin-bottom:8px}
.fit-brain{display:grid;gap:12px;grid-template-columns:minmax(0,1fr) minmax(0,1.25fr) minmax(0,1.25fr);
grid-template-rows:auto repeat(6,minmax(0,1fr))}
.fit-brain>.top2,.fit-brain>.bgrid{display:contents}
.fit-brain .hero{grid-column:1/-1;grid-row:1}
.fit-brain .practice{grid-column:1;grid-row:2/4}
.fit-brain .bgrid>.card:last-child{grid-column:1;grid-row:4/8}
.fit-brain>.card{grid-column:3}
.fit-brain>.top2+.card{grid-column:2;grid-row:2/5}
.fit-brain .bgrid>.card:first-child{grid-column:2;grid-row:5/8}
.fit-brain>.top2+.bgrid>.card:first-child{grid-row:2/8}
.fit-brain>.bgrid+.card{grid-row:2/4}.fit-brain>.bgrid+.card+.card{grid-row:4/6}.fit-brain>.guard{grid-row:6/8}
.fit-brain .practice .pb{margin:8px 0}
.fit-brain .pgrid{grid-template-columns:repeat(2,minmax(0,1fr))}
@media(max-height:700px){.gates .gcap{display:none}}
@media(max-width:1400px){.tele .tg{font-size:.64rem}}
.fit-data>.card{flex:0 1 auto;min-height:0}.fit-data>.note-card{flex:1 1 0;min-height:120px}
}
@media(max-width:900px){.frame{grid-template-columns:minmax(0,1fr)}
.rail{position:static;height:auto}.frame{min-height:0}
.rail .nav a{flex-direction:row;padding:10px 12px;border-left:0}.rail .nav a .nl{flex-direction:row;gap:4px}.rail .nav a .ni{display:none}
.hdr-in{flex-wrap:wrap}.tele{flex-wrap:wrap}.hdr .lab{white-space:normal;text-align:left}}
@media(max-width:640px){.ov-fit .mx thead{display:none}.ov-fit .evl{max-height:420px;overflow:auto}
.ov-fit{grid-template-columns:minmax(0,1fr)}.gates{grid-template-columns:1fr 1fr}.lgd{margin-left:0}}
/* ---- [05] watchlist: one-line pills, one toolbar, dense table ---- */
.tg2{font-size:.72rem;letter-spacing:.04em;white-space:nowrap;color:#94a3b8}
.tg2.v-STRONGER{color:#f59e0b;font-weight:600}.tg2.v-VOLATILE{color:#e5e7eb}.tg2.v-AVOID{color:#64748b}.tg2.v-hold{color:#f59e0b;margin-left:6px}
.fit-home .hero h1{font-size:.95rem;letter-spacing:.05em}.fit-home .hero p{font-size:.74rem}
.fit-home .stats4{display:flex;flex-wrap:wrap;gap:8px}
.fit-home button.stat{display:inline-block;width:auto;flex:none;padding:5px 12px;border:1px solid #1f2633;border-radius:2px;background:#0b0e14;color:#94a3b8;font-size:.72rem;letter-spacing:.05em;line-height:1.5;white-space:nowrap}
.fit-home button.stat::before{content:none}
.fit-home button.stat b{color:#e5e7eb;font-weight:600}
.fit-home button.stat:hover{border-color:#334155;color:#e5e7eb}
.fit-home button.stat.on{border-color:#f59e0b;color:#f59e0b;background:rgba(245,158,11,.07)}.fit-home button.stat.on b{color:#f59e0b}
.fit-home .bar{gap:0;border:1px solid #1f2633;border-radius:2px;background:#0b0e14}
.fit-home .bar .f{height:30px;border:0;border-right:1px solid #1f2633;border-radius:0;background:none;font-size:.72rem}
.fit-home .bar .f select{font-size:.72rem}.fit-home .bar .f:focus-within{box-shadow:inset 0 0 0 1px #f59e0b}
.fit-home .bar .cnt{margin-left:auto;padding:0 12px;font-size:.7rem;color:#64748b;letter-spacing:.05em;white-space:nowrap}.fit-home .cnt b{color:#e5e7eb}
.wlw{border:1px solid #1f2633;border-radius:2px;background:#0b0e14}
.wl{width:100%;border-collapse:collapse;font-size:.76rem;font-variant-numeric:tabular-nums}
.wl th{position:sticky;top:0;z-index:2;background:#0d1016;color:#64748b;font-size:.66rem;font-weight:500;letter-spacing:.06em;text-align:left;padding:7px 10px;white-space:nowrap;box-shadow:inset 0 -1px 0 #1f2633}
.wl th.num,.wl td.num{text-align:right}
.wl th[data-s]::after{content:" \2195";color:#334155}
.fit-home:has(#f-o option[value=overall]:checked) th[data-s=overall],.fit-home:has(#f-o option[value=score]:checked) th[data-s=score],
.fit-home:has(#f-o option[value=change]:checked) th[data-s=change],.fit-home:has(#f-o option[value=volume]:checked) th[data-s=volume]{color:#f59e0b}
.fit-home:has(#f-o option[value=overall]:checked) th[data-s=overall]::after,.fit-home:has(#f-o option[value=score]:checked) th[data-s=score]::after,
.fit-home:has(#f-o option[value=change]:checked) th[data-s=change]::after,.fit-home:has(#f-o option[value=volume]:checked) th[data-s=volume]::after{content:" \2193";color:#f59e0b}
tr.tile{display:table-row}tr.tile.hide{display:none}
.wl td{padding:5px 10px;border-bottom:1px solid #1f2633;color:#cbd5e1;white-space:nowrap}
.wl tbody tr:hover td{background:#11161f}
.wl td.rank{position:static;color:#64748b;font-size:inherit;font-weight:400;letter-spacing:0;width:44px}
.wl td.sym{color:#fff;font-weight:600;font-size:inherit}.wl td.nm,.wl td.sct{color:#94a3b8;font-size:inherit}
.wl td.day.pos{color:#22c55e}.wl td.day.neg{color:#ef4444}
.fit-home aside .lab{font-size:.7rem;letter-spacing:.05em;color:#94a3b8}
.fit-home .prac{display:block;margin:8px 0 10px;font-size:.72rem;letter-spacing:.05em}.fit-home .prac .meter{display:block;width:100%;height:8px;margin-top:6px}
.fit-home .kv{font-size:.76rem}.fit-home .tpv{font-size:1.8rem}
.eqb{position:relative}.eqb svg{display:block}
.eqb span{position:absolute;right:0;transform:translateY(2px);font-size:.6rem;color:#94a3b8;background:rgba(11,14,20,.8);padding:0 3px}
@media(min-width:1100px) and (min-height:540px){.fit-home .layout>div{display:flex;flex-direction:column;overflow:hidden}
.fit-home .stats4,.fit-home .bar{flex:none;flex-wrap:nowrap}.fit-home .wlw{flex:0 1 auto;min-height:0;overflow:auto;scrollbar-width:thin;scrollbar-color:#6b4a12 transparent}
.fit-home .hero p{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}
@media(min-width:1100px) and (max-width:1400px){.fit-home .layout{grid-template-columns:minmax(0,1fr) 280px}.fit-home .bar .f{padding-left:8px;gap:5px;white-space:nowrap}
.fit-home .bar .f select{padding-right:22px}.fit-home .bar .f input[type=range]{width:70px}.fit-home .bar .cnt{padding:0 8px}.wl th,.wl td{padding-left:7px;padding-right:7px}}
@media(max-width:700px){.fit-home .bar .f{flex:1 1 45%;border-bottom:1px solid #1f2633}.fit-home .bar .f.rng{flex-basis:100%}.fit-home .bar .f select{flex:1;min-width:0}
.fit-home .bar .f.rng input{flex:1}.fit-home .bar .cnt{margin:0;padding:7px 12px}
.wl,.wl tbody{display:block}.wl thead{display:none}
tr.tile{display:grid;grid-template-columns:34px 56px minmax(0,1fr) auto 62px;gap:2px 8px;align-items:baseline;padding:8px 10px;border-bottom:1px solid #1f2633}
.wl td{padding:0;border:0}.wl td.rank{width:auto;grid-area:1/1}.wl td.sym{grid-area:1/2}.wl td.nm{grid-area:1/3;overflow:hidden;text-overflow:ellipsis}
.wl td.px{grid-area:1/4}.wl td.day{grid-area:1/5}.wl td.vd{grid-area:2/2/3/4}.wl td.sct{grid-area:3/2/4/4}
.wl td.sc{grid-area:2/4/3/6}.wl td.rv{grid-area:3/4/4/6;color:#94a3b8}
.wl td.sc::before{content:"SCORE ";color:#64748b;font-size:.64rem}.wl td.rv::before{content:"REL VOL ";color:#64748b;font-size:.64rem}}
"""

JS = r"""
(function(){
var $=function(s){return document.querySelector(s)},tiles=[].slice.call(document.querySelectorAll('.tile')),sel='all';
function fmt(){document.querySelectorAll('time[data-t]').forEach(function(e){var d=new Date(e.getAttribute('data-t'));if(!isNaN(d))e.textContent=d.toLocaleString('en-US', {dateStyle:'medium',timeStyle:'short',timeZone:'America/Chicago'})+' CT'})}
function stale(){var s=$('#stale');if(!s||!s.getAttribute('data-next'))return;var n=new Date(s.getAttribute('data-next'));if(!isNaN(n)&&Date.now()>n){s.style.display='inline'}}
function apply(){
 var c=$('#f-c').value,ms=+$('#f-s').value,ma=+$('#f-a').value,so=$('#f-o').value;
 $('#f-s-out').textContent=ms;$('#f-s').style.setProperty('--p',ms+'%');
 var vis=tiles.filter(function(t){var d=t.dataset;
  var ok=(sel==='all'?d.v!=='AVOID':d.v===sel)&&(c==='all'||d.chain===c)&&(+d.score>=ms)&&(+d.att>=ma);
  t.classList.toggle('hide',!ok);return ok});
 vis.sort(function(a,b){var k=so==='age'?'age':so;var x=+a.dataset[k],y=+b.dataset[k];return so==='age'?x-y:y-x});
 var g=$('#grid');vis.forEach(function(t,i){g.appendChild(t);var r=t.querySelector('.rank');if(r)r.textContent=so==='overall'?'#'+(i+1):''});
 var n=$('#count');if(n)n.textContent=vis.length;
 [].slice.call(document.querySelectorAll('button.stat')).forEach(function(b){var on=b.dataset.k===sel;b.classList.toggle('on',on);b.setAttribute('aria-pressed',on?'true':'false')});
}
if($('#grid')){
 ['f-c','f-s','f-a','f-o'].forEach(function(id){var e=$('#'+id);e.addEventListener('input',apply);e.addEventListener('change',apply)});
 [].slice.call(document.querySelectorAll('button.stat')).forEach(function(b){b.addEventListener('click',function(){sel=(sel===b.dataset.k)?'all':b.dataset.k;apply()})});
 apply();
}
[].slice.call(document.querySelectorAll('[data-tabs]')).forEach(function(box){
 var btns=[].slice.call(box.querySelectorAll('[data-tab]')),panels=[].slice.call(box.querySelectorAll('[data-panel]'));
 btns.forEach(function(b){b.addEventListener('click',function(){btns.forEach(function(x){var on=x===b;x.classList.toggle('on',on);x.setAttribute('aria-selected',on?'true':'false')});panels.forEach(function(p){p.hidden=p.getAttribute('data-panel')!==b.getAttribute('data-tab')})})})});
[].slice.call(document.querySelectorAll('tr.pos')).forEach(function(r){
 function t(){var d=r.nextElementSibling;if(d){d.hidden=!d.hidden;r.classList.toggle('open',!d.hidden)}}
 r.addEventListener('click',t);r.addEventListener('keydown',function(e){if(e.key==='Enter'||e.key===' '){e.preventDefault();t()}})});
function live(){[].slice.call(document.querySelectorAll('[data-live-until]')).forEach(function(x){var u=new Date(x.getAttribute('data-live-until'));if(!isNaN(u)&&Date.now()>u){if(x.id==='livebadge'){x.style.display='none'}else if(x.className.indexOf('feed-live')>=0){x.className='tg';x.innerHTML='[FEED: <b>IDLE</b>]'}else{x.className='ldot off'}}})}
fmt();stale();live();
})();
"""


def shell(title, active, body, with_js=True, legend=False, scripts=()):
    dot = (f'<i class="ldot on" data-live-until="{_iso(LIVE_UNTIL)}" aria-label="live"></i>' if LIVE_UNTIL
           else '<i class="ldot off" aria-label="not trading"></i>')
    nav = "".join(f'<a href="{href}" aria-label="{esc(name)}"{" class=on" if key == active else ""}>'
                  f'<svg class="ni" viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" '
                  f'stroke-width="1.6" aria-hidden="true">{NAV_ICON[key]}</svg>'
                  f'<span class="nl"><span class="nk">[{i:02d}]</span>{dot if key == "live" else ""}{code}</span></a>'
                  for i, (key, href, code, name) in enumerate(NAV, 1))
    page_css = css() .replace("@import url('https://fonts.googleapis.com/css2?family=Questrial&display=swap');", "")
    page_css = re.sub(r"([^{}<>]+)\{([^{}]*)\}",
                      lambda m: "" if re.search(r"stApp|data-testid|block-container", m.group(1)) else m.group(0), page_css)
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<meta name="robots" content="noindex, nofollow">'
            f'<meta name="referrer" content="no-referrer"><title>{esc(title)} · Milton</title>'
            f'<link rel="icon" type="image/svg+xml" href="{FAVICON}">'
            f'{page_css}<style>{PAGE_CSS.replace("__FONT__", SANS)}{UI_CSS.replace("__SANS__", SANS).replace("__MONO__", MONO)}{THEME_CSS}</style></head>'
            f'<body>{header(legend)}<div class="frame">{rail(nav)}<div class="wrap">{body}</div></div>'
            f'{"<script>" + JS + "</script>" if with_js else ""}'
            + "".join(f'<script src="{esc(s)}"></script>' for s in scripts) + '</body></html>')


def _iso(dt):
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def header(legend=False):
    """Top telemetry bar: bracketed tags. Every value comes from build_site.build (TELEMETRY) or the clock."""
    t = TELEMETRY
    stamp = f'<time id="updated" data-t="{_iso(NOW)}">{ct(NOW)}</time>'
    nxt = (f' <span class="nx">· next update expected by <time data-t="{_iso(NEXT_DUE)}">{ct(NEXT_DUE)}'
           f'</time></span>' if NEXT_DUE else "")
    late = f' data-next="{_iso(LATE_AT)}"' if LATE_AT else ""
    tags = ['<span class="tg mode">[SYSTEM_MODE: <b>FROZEN_SHADOW_REPLAY</b>]</span>']
    if t.get("freeze_days"):
        tags.append(f'<span class="tg opt" title="Freeze {esc(t.get("freeze_label", ""))}">[FREEZE // '
                    f'<b>DAY {t["freeze_day"]} OF {t["freeze_days"]}</b>]</span>')
    tags.append(f'<span class="tg feed-live" data-live-until="{_iso(LIVE_UNTIL)}">[FEED: <b>LIVE</b>]</span>' if LIVE_UNTIL
                else '<span class="tg">[FEED: <b>IDLE</b>]</span>')
    if t.get("gate_need"):
        tags.append(f'<span class="tg opt">[SHADOW_GATE: <b>{t["gate_done"]}/{t["gate_need"]}</b> TRADES]</span>')
    return (f'<header class="hdr"><div class="hdr-in"><div class="brand">{BRAND}</div><div class="tele">{"".join(tags)}</div>'
            + (f'<div class="lab"><span class="livebadge" id="livebadge" data-live-until="{_iso(LIVE_UNTIL)}">● LIVE<span class="lb-long"> · '
               f'Milton is trading · updates every 15 min</span></span> ' if LIVE_UNTIL else '<div class="lab">')
            + f'[UPDATED: {stamp}]{nxt} <span class="stale" id="stale"{late}>· update is late, check the runner</span>'
            f'{legend_tip() if legend else ""}</div></div></header>')


def rail(nav):
    """Left navigation rail with a status block at the bottom (build time, frozen rules, data source)."""
    t = TELEMETRY
    data = "SAMPLE" if t.get("sample") else "LIVE FILES"
    return (f'<aside class="rail"><div><div class="rt">// MENU</div><nav class="nav" aria-label="Pages">{nav}</nav></div>'
            f'<div class="rf" title="Built {esc(ct(NOW))}">[RULES<br><b>V{esc(str(t.get("version", "?")))} FROZEN</b>]<br>'
            f'[DATA<br><b>{data}</b>]</div></aside>')


def legend_tip():
    rows = [("STRONGER", "STRONG", "Strong setup"), ("VOLATILE", "VOLATILE", "Volatile, watch"),
            ("WEAK", "LOW", "Low priority"), ("AVOID", "AVOID", "Avoid"), ("hold", "HELD", "Milton is holding it")]
    items = "".join(f'<span class="r"><span class="tg2 v-{v}">[{t}]</span><span>{text}</span></span>' for v, t, text in rows)
    return f'<span class="lg" tabindex="0" role="button" aria-label="Legend"><span class="q">?</span><span class="lgbox">{items}</span></span>'


def topbar(note="", with_legend=False):
    return ""      # the header (logo, tabs, updated time) is built once, in shell()




# ---- small building blocks used by the pages ----
KPI = dict(COLOR)
SHORT = {"STRONGER": "Strong", "VOLATILE": "Volatile", "WEAK": "Weak", "AVOID": "Avoid"}
VKIND = {"STRONGER": "g", "VOLATILE": "a", "WEAK": "n", "AVOID": "r"}


def pill(txt, kind="n"):
    """Small tinted badge. kind: g green, a amber, r red, n grey, c outlined accent."""
    return f'<span class="pl {kind}">{esc(str(txt))}</span>'


def vpill(v):
    return pill(SHORT[v], VKIND[v]) if v in SHORT else pill(str(v) or "-")


def tag_pill(c):
    return f'<span class="pl ch">{esc(str(c))}</span>'


def money(x):
    """With cents: Milton's bets are $25, so whole dollars would hide almost everything."""
    x = round(x, 2)
    return f"{'+' if x >= 0 else '-'}${abs(x):,.2f}"


def signed(x, fmt="{:+.1f}%"):
    return f'<span class="{"pos-c" if x >= 0 else "neg-c"}">{fmt.format(x)}</span>'


def dtable(headers, rows, num=(), attrs=""):
    """Table whose cells are already-escaped HTML. `num` = column indexes that are right-aligned numbers."""
    head = "".join(f'<th class="{"num" if i in num else ""}">{h}</th>' for i, h in enumerate(headers))
    body = "".join(r if isinstance(r, str) else "<tr>" + "".join(
        f'<td class="{"num" if i in num else ""}">{c}</td>' for i, c in enumerate(r)) + "</tr>" for r in rows)
    return f'<div class="tw"><table class="dt" {attrs}><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def tabbed(panels):
    """panels: list of (key, label, (html, count))."""
    tabs = "".join(f'<button type="button" role="tab" data-tab="{k}" aria-selected="{"true" if i == 0 else "false"}"'
                   f'{" class=on" if i == 0 else ""}>{label} ({res[1]})</button>' for i, (k, label, res) in enumerate(panels))
    body = "".join(f'<div data-panel="{k}"{"" if i == 0 else " hidden"}>{res[0]}</div>' for i, (k, label, res) in enumerate(panels))
    return f'<div class="card" data-tabs><div class="tabs" role="tablist">{tabs}</div>{body}</div>'


def account_card(p):
    def row(label, value, cls=""):
        return f'<div class="ar {cls}"><span>{label}</span><b>{value}</b></div>'
    pnl = lambda x: f'<span class="{"pos-c" if x >= 0 else "neg-c"}">{money(x)}</span>'
    return ("<h3>Account, in plain numbers</h3>" + row("Starting capital", f"${p['start']:,.2f}") + row("Available cash", f"${p['cash']:,.2f}")
            + row("Open positions (market value)", f"${p['market_value']:,.2f}")
            + row("Realized profit / loss", pnl(p["realized"])) + row("Unrealized profit / loss", pnl(p["unrealized"]))
            + row("Total equity", f"${p['equity']:,.2f}", "tot") + row("Net return since start", signed(p["return_pct"], "{:+.2f}%")))
