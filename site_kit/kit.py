"""The look and feel of the website: CSS, small script, page shell, header, pills and tables.
Copied from the meme-coin project so the new site feels the same. Nothing in here is specific to memecoins.
Change BRAND below to rename the site."""
import re
from datetime import datetime, timezone

from ui.fmt import ct, esc
from ui.style import ACCENT, BAD, COLOR, GOOD, LABEL, PATHS, css, icon, verdict_icon

# Milton mark: a geometric M whose right peak rises higher, like an upward trendline (white on the green bar)
LOGO = ('<svg class="brand-mark" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="22" height="22" fill="none" '
        f'stroke="#FFFFFF" stroke-width="2.4" stroke-linecap="square" stroke-linejoin="miter" aria-hidden="true">{PATHS["mark"]}</svg>')
BRAND = f'{LOGO}<span class="wm">MILTON</span><span class="dv"></span><span class="sub">TRADING</span>'
NOW = datetime.now(timezone.utc)
NEXT_DUE = None       # when the next update is expected (set by build_site.build)
LIVE_UNTIL = None     # end of the sprint Milton is trading in right now (None = not trading)
LATE_AT = None        # when the page should start saying the update is late (NEXT_DUE + a grace period)

SANS = '-apple-system,BlinkMacSystemFont,"Inter","Geist","Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif'
MONO = 'ui-monospace,"SF Mono","JetBrains Mono","Cascadia Mono",Menlo,Consolas,monospace'

PAGE_CSS = """
html{background:#0D0E0E}body{margin:0;background:#0D0E0E;color:#EEF1F4;font-family:__FONT__;font-size:16px;line-height:1.45}
a{color:#4FA83B}b,strong,h1,h2,h3{color:#fff}
.wrap{max-width:1560px;margin:0 auto;padding:22px 24px 150px}
.nav{display:flex;gap:6px;margin:0 0 18px;flex-wrap:wrap}
.nav a{padding:7px 14px;border:1px solid var(--l,rgba(255,255,255,.08));color:#9AA1AE;text-decoration:none;font-size:.78rem;letter-spacing:.14em;text-transform:uppercase}
.nav a.on{color:#fff;border-color:#4FA83B}
.layout{display:grid;grid-template-columns:minmax(0,5fr) minmax(300px,2fr);gap:32px;align-items:start}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:16px}
.tile{display:block}.tile.hide{display:none}
.tile details{border-top:1px solid rgba(255,255,255,.08);padding:0 16px}
.tile summary{cursor:pointer;padding:12px 0;font-size:.78rem;letter-spacing:.16em;text-transform:uppercase;color:#9AA1AE}
.tile details>div{padding-bottom:14px;font-size:.88rem}.tile details p{margin:.3rem 0}.tile ul{margin:.2rem 0 .6rem;padding-left:1.1rem}
.tip{background:rgba(79,168,59,.09);border-left:2px solid #4FA83B;padding:8px 10px;margin:.6rem 0}
.btn{display:inline-block;background:#4FA83B;color:#0b0c0e;text-decoration:none;padding:7px 14px;font-weight:700;font-size:.82rem;border-radius:3px}
.controls{display:flex;flex-wrap:wrap;gap:12px 18px;align-items:end;margin:0 0 16px;padding:12px 14px;border:1px solid rgba(255,255,255,.08);background:linear-gradient(150deg,#2a2b32,#1d1e22)}
.controls label{display:flex;flex-direction:column;gap:4px;font-size:.62rem;letter-spacing:.18em;text-transform:uppercase;color:#9AA1AE}
.controls select,.controls input[type=range]{background:#222328;color:#EEF1F4;border:1px solid rgba(255,255,255,.12);padding:6px 8px;font:inherit;font-size:.85rem;letter-spacing:0;text-transform:none}
.controls .ck{flex-direction:row;align-items:center;gap:8px;letter-spacing:.08em}
.holds{max-height:420px;overflow:auto;border:1px solid rgba(255,255,255,.08);padding:0 12px 8px}
.tw{overflow:auto;margin:6px 0 18px}table{border-collapse:collapse;width:100%;font-size:.84rem}
th{text-align:left;color:#9AA1AE;font-size:.62rem;letter-spacing:.16em;text-transform:uppercase;padding:8px 10px;border-bottom:1px solid rgba(255,255,255,.14)}
td{padding:8px 10px;border-bottom:1px solid rgba(255,255,255,.06)}
.metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:14px;margin:0 0 18px}
.note{color:#9AA1AE;font-size:.84rem;margin:6px 0 14px}
.warnbox{background:rgba(217,155,38,.12);border:1px solid #D99B26;color:#D99B26;border-radius:10px;padding:10px 12px;margin:10px 0;font-size:.86rem}
.stale{display:none;color:#D99B26}
@media(max-width:900px){.layout{grid-template-columns:1fr}.stats4{grid-template-columns:repeat(2,1fr)}.wrap{padding:16px 14px 40px}}
"""

UI_CSS = r"""
:root{--bg:#0D0E0E;--card:#161717;--inner:#111212;--line:#2A2C2C;--mut:#A0A5A5;--ac:#4FA83B;--sans:__SANS__;--mono:__MONO__}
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
.lgbox{display:none;position:absolute;right:0;top:28px;z-index:50;background:#1f2026;border:1px solid var(--line);border-radius:10px;padding:8px 14px;min-width:190px;box-shadow:0 12px 32px rgba(0,0,0,.5);font-size:.8rem;color:#EEF1F4;white-space:nowrap;text-align:left}
.lg:hover .lgbox,.lg:focus .lgbox,.lg:focus-within .lgbox{display:block}
.lgbox .r{display:flex;align-items:center;gap:10px;line-height:2}
/* KPI cards double as filters */
.stats4{gap:10px;margin-bottom:12px}
button.stat{font:inherit;color:inherit;text-align:left;cursor:pointer;border:1px solid var(--line);border-radius:10px;padding:10px 14px;display:flex;align-items:center;justify-content:space-between;gap:8px}
button.stat:hover{filter:brightness(1.25)}
button.stat.on{box-shadow:0 0 0 1px var(--c) inset,0 0 18px -6px var(--c)}
button.stat:focus-visible{outline:2px solid var(--ac);outline-offset:2px}
.stat .n{font-family:var(--mono);font-size:1.5rem;font-weight:700;margin:0;line-height:1}
.stat .l{gap:8px}.stat .lab{color:#C9CED8;font-size:.8rem}
/* one-row toolbar */
.bar{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:0 0 8px}
.f{box-sizing:border-box;display:flex;align-items:center;gap:8px;background:var(--card);border:1px solid var(--line);border-radius:8px;padding:0 4px 0 12px;height:36px;font-size:.8rem;color:var(--mut)}
.f:focus-within{border-color:var(--ac)}
.f select{-webkit-appearance:none;appearance:none;background:transparent url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='12' viewBox='0 0 12 12'%3E%3Cpath d='M3 4.5l3 3 3-3' fill='none' stroke='%238F97A6' stroke-width='1.5' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E") no-repeat right 8px center/12px;border:0;outline:none;color:#EEF1F4;font:inherit;font-size:.86rem;height:34px;padding:0 28px 0 2px;cursor:pointer;border-radius:6px}
.f select option{background:#1a1b20;color:#EEF1F4}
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
.sec{letter-spacing:.01em;text-transform:none;font-size:.82rem;color:#C9CED8}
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
.pl{display:inline-block;font-size:.64rem;font-weight:650;letter-spacing:.05em;text-transform:uppercase;border-radius:999px;padding:2px 9px;white-space:nowrap;background:rgba(143,151,166,.16);color:#B4BBC8}
.pl.g{background:rgba(79,168,59,.14);color:#5CC447}.pl.a{background:rgba(217,155,38,.14);color:#D99B26}
.pl.r{background:rgba(224,82,82,.14);color:#E05252}.pl.c{background:transparent;border:1px solid var(--ac);color:var(--ac)}
.pl.ch{text-transform:none;letter-spacing:0;font-weight:500;font-size:.7rem;background:rgba(255,255,255,.06);color:#B4BBC8;margin-left:6px}
.c2{display:inline-block;font-family:var(--mono);font-size:.72rem;border-radius:6px;padding:1px 7px;margin-right:4px;background:rgba(255,255,255,.06);color:#9AA1AE}
.c2.g{background:rgba(79,168,59,.12);color:#5CC447}.c2.r{background:rgba(224,82,82,.12);color:#E05252}
code.chip{font-family:var(--mono);font-size:.78rem;background:rgba(255,255,255,.08);border-radius:6px;padding:1px 7px;color:#DDE1E8}
.pos-c{color:#4FA83B}.neg-c{color:#E05252}
/* cards, KPI, layout */
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px}
.card h3,.cap{margin:0 0 10px;font-size:.9rem;font-weight:650;color:#E3E6EC}
.cap{font-size:.74rem;font-weight:400;color:var(--mut);margin:8px 0 0}
.kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin:0 0 14px}
.kpi{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px 14px}
.kpi.main{border-top:2px solid var(--ac)}
.kpi .n{font-family:var(--mono);font-size:1.6rem;font-weight:700;line-height:1.15;margin-top:2px}
.kpi .s{font-size:.76rem;color:var(--mut);margin-top:2px}
.r2{display:grid;grid-template-columns:2fr 3fr;gap:14px;margin:0 0 14px;align-items:stretch}
.ar{display:flex;justify-content:space-between;gap:12px;padding:7px 0;font-size:.86rem;border-bottom:1px solid var(--line)}
.ar span{color:var(--mut)}.ar b{font-family:var(--mono);font-weight:500;color:#EEF1F4}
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
.pc b{color:#fff;font-family:var(--mono);font-weight:500}.dot2{display:inline-block;width:7px;height:7px;border-radius:50%;background:#4FA83B;margin-right:6px}
.div{position:relative;width:130px;height:8px;background:rgba(255,255,255,.07);border-radius:4px;display:inline-block;vertical-align:middle}
.div:before{content:"";position:absolute;left:50%;top:-3px;bottom:-3px;width:1px;background:rgba(255,255,255,.35)}
.div i{position:absolute;top:0;bottom:0;border-radius:4px}
table.dt tr.grp td{font-size:.72rem;color:var(--ac);font-weight:650;padding-top:14px;border-bottom:1px solid var(--line)}
.bento{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}
.bento h4{margin:0 0 8px;font-size:.84rem;color:#E3E6EC}
.bento .kv2{display:flex;justify-content:space-between;gap:8px;align-items:center;background:var(--inner);border-radius:8px;padding:8px 10px;margin-bottom:6px;font-size:.74rem;color:var(--mut)}
.bento .kv2 b{font-family:var(--mono);font-size:.9rem;font-weight:500;color:#fff;white-space:nowrap}
.callout{margin-top:12px;font-size:.78rem;color:var(--mut);background:rgba(255,255,255,.03);border:1px solid var(--line);border-radius:8px;padding:9px 12px}
.feed{list-style:none;margin:0;padding:0}
.fi{position:relative;padding:0 0 14px 22px;border-left:1px solid var(--line);margin-left:6px}
.fi:before{content:"";position:absolute;left:-4px;top:4px;width:7px;height:7px;border-radius:50%;background:#4a4d57}
.fi.buy:before{background:#4FA83B}.fi.sell:before{background:#D99B26}.fi.warn:before{background:#E05252}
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
html,body{background:#0D0E0E;color:#fff}
a{color:#5CC447}
.wrap{padding:26px 24px 56px}
/* top bar and brand */
.hdr{display:block;background:#2E6F20;border-bottom:1px solid #235718;padding:0;margin:0}
.hdr-in{max-width:1560px;margin:0 auto;padding:0 24px;height:56px;display:grid;grid-template-columns:1fr auto 1fr;align-items:center;gap:12px}
.brand{display:flex;align-items:center;gap:10px;color:#fff;font-size:1rem;letter-spacing:.08em;font-weight:700}
.brand-mark{display:block;flex:none}
.brand .wm{font-weight:700;letter-spacing:.08em;color:#fff}
.brand .dv{width:1px;height:16px;background:rgba(255,255,255,.35)}
.brand .sub{font-weight:400;opacity:.75;color:#fff;letter-spacing:.08em;font-size:.86rem}
.hdr .nav{margin:0;gap:2px;justify-content:center;flex-wrap:nowrap;align-self:stretch}
.hdr .nav a{display:flex;align-items:center;box-sizing:border-box;padding:0 16px;border:0;border-bottom:2px solid transparent;border-radius:0;color:rgba(255,255,255,.82);font-size:.86rem;font-weight:500;letter-spacing:.01em;text-decoration:none}
.hdr .nav a:hover{color:#fff;background:rgba(0,0,0,.14)}
.hdr .nav a.on{color:#fff;font-weight:600;border-bottom-color:#fff}
.hdr .lab{color:rgba(255,255,255,.82);font-size:.76rem}
.hdr .stale{color:#FFE2A0}
.hdr .lg .q{background:transparent;border-color:rgba(255,255,255,.5);color:#fff}
.hdr .lg:hover .q,.hdr .lg:focus .q,.hdr .lg:focus-within .q{border-color:#fff;background:rgba(0,0,0,.18)}
.lgbox{background:#161717;border-color:#2A2C2C;color:#fff}
/* page headings */
.hero .lab{color:#4FA83B;text-transform:uppercase;letter-spacing:.14em;font-weight:600;font-size:.72rem}
.hero h1{color:#fff;font-size:1.7rem;font-weight:700}
.hero p{color:#A0A5A5}
.note{color:#A0A5A5}
/* watchlist: filter cards, controls, stock cards */
button.stat{position:relative;overflow:hidden;background:#161717;border:1px solid #2A2C2C;border-radius:8px;padding:12px 14px 12px 18px;color:#fff;box-shadow:none}
button.stat::before{content:"";position:absolute;left:0;top:0;bottom:0;width:3px;background:var(--c)}
button.stat:hover{filter:none;background:#1A1C1C;border-color:#3A3D3D}
button.stat.on{background:#161717;border-color:#4FA83B;box-shadow:none}
.stat .n{color:#fff}.stat .lab{color:#A0A5A5}
.f{background:#121313;border:1px solid #333636;color:#A0A5A5}
.f:focus-within{border-color:#4FA83B;box-shadow:0 0 0 3px rgba(79,168,59,.25)}
.f select{color:#fff}.f select option{background:#121313;color:#fff}
.f input[type=range]{background:linear-gradient(to right,#4FA83B var(--p,0%),#333636 var(--p,0%))}
.f input[type=range]::-webkit-slider-thumb{background:#4FA83B;border:2px solid #121313;box-shadow:0 0 0 1px #4FA83B}
.f input[type=range]::-moz-range-thumb{background:#4FA83B;border:2px solid #121313;box-shadow:0 0 0 1px #4FA83B}
.f input[type=range]:focus-visible{box-shadow:0 0 0 3px rgba(79,168,59,.3)}
article.tile{background:#161717;border:1px solid #2A2C2C;border-radius:10px}
.tile .logo{width:38px;height:38px;flex:none;border-radius:8px;display:flex;align-items:center;justify-content:center;background:#222424;border:1px solid #333636;color:#fff;font-weight:700;font-size:.78rem;letter-spacing:.02em}
.tile .sym{color:#fff}.tile .nm{color:#A0A5A5}.tile .meta{color:#A0A5A5}.tile .rank{color:#6E7373}
.tile .foot div{background:#111212;border:1px solid #242626}
.tile .foot span{color:#A0A5A5}.tile .foot b{color:#fff}
.pill{border:1px solid #3A3D3D}
.pill.v-STRONGER,.pill.v-hold{background:#162914;color:#5CC447;border-color:#5CC447}
.pill.v-VOLATILE{background:#2B2212;color:#D99B26;border-color:#D99B26}
.pill.v-AVOID{background:#2B1414;color:#E05252;border-color:#E05252}
.pill.v-WEAK{background:#222424;color:#8A8F8F;border-color:#3A3D3D}
/* Milton panel */
.gerb .nm2{color:#fff}
.gerb .chip{text-transform:uppercase;white-space:nowrap}
.chip.off{color:#A0A5A5;border-color:#3A3D3D}
.dot2.off{background:#555959}
.chip{background:transparent}
.gcard{background:#161717;border:1px solid #2A2C2C;border-radius:10px}
.tpv{color:#fff}.tpv small{color:#A0A5A5;opacity:1}
.kv{border-top-color:#242626}.kv dt{color:#A0A5A5}.kv dd{color:#fff}
.disc{color:#6E7373;border-top-color:#242626}
/* cards and KPIs */
.card{background:#161717;border:1px solid #2A2C2C;border-radius:10px}
.card h3{color:#fff}.cap{color:#A0A5A5}
.kpi{background:#161717;border:1px solid #2A2C2C;border-radius:8px;color:#fff}
.kpi.main{border-top:2px solid #4FA83B}
.kpi .n{color:#fff}.kpi .s,.kpi .lab{color:#A0A5A5}
.kpi.prov{position:relative}
.sdot{position:absolute;top:14px;right:14px;width:8px;height:8px;border-radius:50%;background:var(--d)}
.ar{border-bottom:1px solid #242626}.ar span{color:#A0A5A5}.ar b{color:#fff}
.ar.tot{border-top:1px solid #4A4D4D}
.pos-c{color:#4FA83B}.neg-c{color:#E05252}
/* tabs and tables */
.tabs{border-bottom:1px solid #2A2C2C}
.tabs button{color:#8A8F8F}.tabs button:hover{color:#fff}
.tabs button.on{color:#fff;border-bottom-color:#4FA83B}
th{color:#A0A5A5}
table.dt thead th{background:#111212;border-bottom:1px solid #2A2C2C}
table.dt td{border-bottom:1px solid #242626}
table.dt tbody tr:hover td,table.dt tr.pos:hover td,table.dt tr.pos.open td{background:#1D1F1F}
table.dt tr.dtl td{background:#111212}
.pl{background:#222424;color:#8A8F8F}
.pl.g{background:#162914;color:#5CC447}.pl.a{background:#2B2212;color:#D99B26}
.pl.r{background:#2B1414;color:#E05252}.pl.n{background:#222424;color:#8A8F8F}
.pl.ch{background:#222424;color:#A0A5A5}
code.chip{font-family:var(--mono);font-size:.78rem;background:#121313;border:1px solid #2E3030;border-radius:6px;padding:1px 7px;color:#D4D8D8}
/* Milton's Brain */
.below{margin-top:14px}
.smp{margin-left:8px;vertical-align:middle}
.practice h3{margin:0}
.practice .pb{background:#242626;margin:14px 0 12px}
.practice .cap{margin-top:12px}
.prac{display:block;margin:10px 0 0;color:#A0A5A5;text-decoration:none;font-size:.78rem}
.prac:hover{color:#fff}.prac b{color:#fff;font-family:var(--mono);font-weight:600}
.prac .pb{display:block;height:4px;margin:6px 0 0;background:#242626}
.ef{display:flex;align-items:center;gap:12px}
.ef b{display:inline-block;min-width:58px;font-family:var(--mono);font-weight:500;color:#fff}
.ef b.pos-c{color:#4FA83B}.ef b.neg-c{color:#E05252}
.div{background:#242626}.div:before{background:#6E7373}
.lesson{display:block;min-width:260px;color:#A0A5A5;font-size:.8rem;line-height:1.45}
.callout{color:#A0A5A5;background:#111212;border:1px solid #242626}
/* strategy guardrails */
.guard{border-top:2px solid #4FA83B}
.gsec+.gsec{border-top:1px solid #242626;margin-top:18px;padding-top:16px}
.gh{margin:0 0 10px;font-size:.72rem;letter-spacing:.12em;text-transform:uppercase;color:#A0A5A5;font-weight:600}
/* live status: red dot while Milton trades, gray otherwise */
.ldot{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:7px;vertical-align:middle;background:#6E7373;flex:none}
.ldot.on{background:#E05252;animation:lpulse 1.6s infinite}
@keyframes lpulse{0%{box-shadow:0 0 0 0 rgba(224,82,82,.6)}70%{box-shadow:0 0 0 7px rgba(224,82,82,0)}100%{box-shadow:0 0 0 0 rgba(224,82,82,0)}}
@media (prefers-reduced-motion:reduce){.ldot.on{animation:none}}
.livebadge{color:#fff;background:#E05252;border-radius:999px;padding:1px 9px;font-size:.7rem;font-weight:700;letter-spacing:.03em;display:inline-block;margin-bottom:3px}
.hdr-in{height:auto;min-height:56px;padding-top:6px;padding-bottom:6px}.hdr .lab{line-height:1.45;max-width:360px}
.hdr .nav a{white-space:nowrap}
@media(max-width:640px){.livebadge .lb-long{display:none}.hdr .lab{max-width:190px;font-size:.68rem}}
.lstat{display:flex;align-items:center;gap:4px;flex-wrap:wrap;font-size:.92rem;color:#A0A5A5;margin:4px 0 14px}.lstat b{color:#fff}
.lstat.on b{color:#E05252}
/* trade charts (Results and Live Trading pages) */
.tchart-wrap{position:relative}
.tc-delay{position:absolute;top:8px;left:8px;z-index:3;background:rgba(13,14,14,.88);border:1px solid #D99B26;color:#D99B26;
font-family:var(--mono);font-size:.7rem;border-radius:6px;padding:2px 8px;pointer-events:none}
tr[data-trade]{cursor:pointer}tr[data-trade]:hover td{background:#1D1F1F}tr[data-trade].sel td{background:#162914}
tr[data-trade]:focus-visible{outline:2px solid #4FA83B;outline-offset:-2px}
.tchart{margin-top:14px}.tchart .tc-top{display:flex;justify-content:space-between;align-items:flex-start;gap:12px}
#tchart-head{flex:1;min-width:0}
.tc-title{font-size:.95rem;color:#A0A5A5;margin-bottom:10px}.tc-title b{color:#fff;font-size:1.1rem;margin-right:4px}
.tc-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:8px;margin-bottom:12px}
.tc-grid div{background:#111212;border:1px solid #242626;border-radius:8px;padding:7px 10px}
.tc-grid span{display:block;font-size:.68rem;color:#A0A5A5}.tc-grid b{font-family:var(--mono);font-size:.84rem;font-weight:500;color:#fff}
.tc-grid b.pos-c{color:#4FA83B}.tc-grid b.neg-c{color:#E05252}
.tchart-box{height:380px;width:100%;border:1px solid #242626;border-radius:8px;overflow:hidden}
.tc-x{font:inherit;font-size:.8rem;background:#111212;color:#A0A5A5;border:1px solid #333636;border-radius:6px;padding:4px 10px;cursor:pointer}
.tc-x:hover{color:#fff;border-color:#4FA83B}
@media(max-width:640px){.tchart-box{height:300px}}
.ph{margin:16px 0 8px;font-size:.72rem;letter-spacing:.12em;text-transform:uppercase;color:#A0A5A5;font-weight:600}
.pgrid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px}
.pt{display:flex;justify-content:space-between;align-items:center;gap:12px;background:#111212;border:1px solid #242626;border-radius:8px;padding:10px 12px}
.pt:hover{background:#1A1C1C}
.ptt{color:#fff;font-size:.86rem;font-weight:500}
.ptk{margin-top:2px;font-family:var(--mono);font-size:.66rem;color:#6E7373}
.ptv{font-family:var(--mono);font-size:.98rem;font-weight:600;color:#fff;white-space:nowrap}
.ptv.neg{color:#E05252}.ptv.pos{color:#4FA83B}
/* data sources: quiet reference panel */
.note-card{margin-top:14px;background:#141515;border:1px solid #262828;color:#A0A5A5;line-height:1.6}
.note-card h3{color:#fff}.note-card b{color:#fff}
.note-card li{margin:.35rem 0}.note-card li::marker{color:#4FA83B}
@media(max-width:1100px){.pgrid{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(max-width:640px){.pgrid{grid-template-columns:1fr}}
@media(max-width:900px){
.card{min-width:0}
.top2,.bgrid,.r2{grid-template-columns:minmax(0,1fr)}
.hdr-in{grid-template-columns:1fr auto;height:auto;padding:10px 14px}
.hdr .nav{grid-column:1/-1;order:3;justify-content:flex-start;height:44px;overflow-x:auto}
.hdr .nav a{padding:0 12px}}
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
function live(){[].slice.call(document.querySelectorAll('[data-live-until]')).forEach(function(x){var u=new Date(x.getAttribute('data-live-until'));if(!isNaN(u)&&Date.now()>u){if(x.id==='livebadge'){x.style.display='none'}else{x.className='ldot off'}}})}
fmt();stale();live();
})();
"""


def shell(title, active, body, with_js=True, legend=False, scripts=()):
    dot = (f'<i class="ldot on" data-live-until="{_iso(LIVE_UNTIL)}" aria-label="live"></i>' if LIVE_UNTIL
           else '<i class="ldot off" aria-label="not trading"></i>')
    nav = "".join(f'<a href="{href}"{" class=on" if key == active else ""}>{label}</a>'
                  for key, href, label in (("home", "/", "Watchlist"), ("live", "/live.html", dot + "Live Trading"),
                                           ("results", "/results.html", "Results"),
                                           ("brain", "/brain.html", "Milton's Brain"),
                                           ("shadows", "/shadows.html", "Shadow tests"), ("data", "/data.html", "Data sources")))
    page_css = css() .replace("@import url('https://fonts.googleapis.com/css2?family=Questrial&display=swap');", "")
    page_css = re.sub(r"([^{}<>]+)\{([^{}]*)\}",
                      lambda m: "" if re.search(r"stApp|data-testid|block-container", m.group(1)) else m.group(0), page_css)
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<meta name="robots" content="noindex, nofollow">'
            f'<meta name="referrer" content="no-referrer"><title>{esc(title)} · Milton</title>'
            f'<link rel="icon" href="data:,">'
            f'{page_css}<style>{PAGE_CSS.replace("__FONT__", SANS)}{UI_CSS.replace("__SANS__", SANS).replace("__MONO__", MONO)}{THEME_CSS}</style></head>'
            f'<body>{header(nav, legend)}<div class="wrap">{body}</div>'
            f'{"<script>" + JS + "</script>" if with_js else ""}'
            + "".join(f'<script src="{esc(s)}"></script>' for s in scripts) + '</body></html>')


def _iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def header(nav, legend=False):
    stamp = f'<time id="updated" data-t="{_iso(NOW)}">{ct(NOW)}</time>'
    nxt = (f' <span class="nx">· next update expected by <time data-t="{_iso(NEXT_DUE)}">{ct(NEXT_DUE)}'
           f'</time></span>' if NEXT_DUE else "")
    late = f' data-next="{_iso(LATE_AT)}"' if LATE_AT else ""
    return (f'<header class="hdr"><div class="hdr-in"><div class="brand">{BRAND}</div><nav class="nav">{nav}</nav>'
            + (f'<div class="lab"><span class="livebadge" id="livebadge" data-live-until="{_iso(LIVE_UNTIL)}">● LIVE<span class="lb-long"> · '
               f'Milton is trading · updates every 15 min</span></span> ' if LIVE_UNTIL else '<div class="lab">')
            + f'Updated {stamp}{nxt} <span class="stale" id="stale"{late}>· update is late, check the runner</span>'
            f'{legend_tip() if legend else ""}</div></div></header>')


def legend_tip():
    rows = [("STRONGER", "Strong setup"), ("VOLATILE", "Volatile, watch"),
            ("AVOID", "Avoid"), ("WEAK", "Low priority")]
    items = "".join(f'<span class="r">{verdict_icon(v, 16)}<span>{t}</span></span>' for v, t in rows)
    items += f'<span class="r">{icon("bot", ACCENT, 16)}<span>Bot is holding it</span></span>'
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
    return f"{'+' if x >= 0 else '-'}${abs(x):,.0f}"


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
