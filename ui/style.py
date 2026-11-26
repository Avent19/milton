"""Look and feel: colors, sharp line icons, and the page styling."""
import base64

ACCENT = "#4DC8F4"          # cyan from the reference design
BG, PANEL, PANEL_HI = "#161619", "#222328", "#34353B"
GRAD = "linear-gradient(150deg,#34353d 0%,#25262c 45%,#1a1b1f 100%)"
LINE = "rgba(255,255,255,.08)"
MUTED = "#9AA1AE"
GOOD, BAD = "#3DDC97", "#FF5C6C"
COLOR = {"STRONGER": "#3DDC97", "VOLATILE": "#F2B84B", "WEAK": "#8A93A3", "AVOID": "#FF5C6C"}
LABEL = {"STRONGER": "Strong setup", "VOLATILE": "Volatile, watch",
         "WEAK": "Low priority", "AVOID": "Avoid"}
ICON_OF = {"STRONGER": "flame", "VOLATILE": "question", "WEAK": "dash", "AVOID": "stop"}

PATHS = {
    "flame": '<path d="M12 2.5C12 2.5 17.5 7 17.5 13a5.5 5.5 0 0 1-11 0c0-2.5 1.5-4 2.5-5.5.5 1.5 1.2 2.3 2 2.5C10.600 7 11.200 4.500 12 2.500z"/>'
             '<path d="M12 19a2.600 2.600 0 0 1-2.600-2.600c0-1.400 1-2.200 2.600-3.600 1.600 1.400 2.600 2.200 2.600 3.600A2.600 2.600 0 0 1 12 19z"/>',
    "question": '<circle cx="12" cy="12" r="9"/><path d="M9.300 9.400a2.700 2.700 0 1 1 4.200 2.200c-.9.600-1.500 1.100-1.500 2.300"/><path d="M12 16.900v.2"/>',
    "stop": '<path d="M8.600 3h6.800L21 8.600v6.800L15.400 21H8.600L3 15.400V8.600z"/><path d="M12 7.500v6.200"/><path d="M12 16.600v.2"/>',
    "dash": '<circle cx="12" cy="12" r="9"/><path d="M7.500 12h9"/>',
    "bot": '<rect x="5" y="8" width="14" height="11"/><path d="M12 8V4.500"/><path d="M12 3v.2"/><path d="M9 13v2M15 13v2"/>'
           '<path d="M2.800 12.500V16M21.200 12.500V16"/><path d="M9 19v2M15 19v2"/>',
    "warn": '<path d="M12 3.800 21.200 20H2.800z"/><path d="M12 10v4.600"/><path d="M12 17.300v.2"/>',
    "drop": '<path d="M12 3c3.200 4.200 6 7 6 10.200A6 6 0 0 1 6 13.200C6 10 8.800 7.200 12 3z"/>',
    "mark": '<path d="M3 4.500 21 12 3 19.500l4.500-7.500z"/>',
}


def icon(name, color="#fff", size=18, stroke=1.6):
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="{size}" height="{size}" '
           f'fill="none" stroke="{color}" stroke-width="{stroke}" stroke-linecap="square" '
           f'stroke-linejoin="miter">{PATHS[name]}</svg>')
    data = base64.b64encode(svg.encode()).decode()
    return f'<img class="ic" src="data:image/svg+xml;base64,{data}" width="{size}" height="{size}" alt="">'


def verdict_icon(v, size=20):
    return icon(ICON_OF[v], COLOR[v], size)


FONT = '"Century Gothic","Questrial","Avenir Next","Segoe UI",sans-serif'

CSS = """<style>
@import url('https://fonts.googleapis.com/css2?family=Questrial&display=swap');
.stApp,.stApp p,.stApp label,.stApp h1,.stApp h2,.stApp h3,.stApp h4,.stApp li,.stApp button,.stApp input,
.stApp textarea,.stApp [data-baseweb]{font-family:__FONT__}
.stApp{color:#fff}
.stApp h1,.stApp h2,.stApp h3,.stApp h4,.stApp h5,.stApp h6,.stApp strong,.stApp b,
.stApp [data-testid="stMetricValue"],.stApp [data-testid="stMetricLabel"]{color:#fff}
:where(.stApp) :where(p,span,div,li,label,td,th){color:inherit}
.block-container{padding-top:1.4rem;padding-bottom:150px;max-width:1560px}
[data-testid="stToolbar"],[data-testid="stDecoration"]{display:none}
header[data-testid="stHeader"]{background:transparent}
img.ic{display:inline-block;vertical-align:middle}
.lab{letter-spacing:.24em;text-transform:uppercase;font-size:.66rem;color:__MUTED__}
.topbar{display:flex;align-items:center;justify-content:space-between;padding-bottom:14px;margin-bottom:18px;
border-bottom:1px solid __LINE__}
.brand{display:flex;align-items:center;gap:12px;letter-spacing:.3em;font-size:.78rem;font-weight:700}
.hero h1{font-size:2.3rem;line-height:1.1;margin:6px 0 4px;font-weight:700;letter-spacing:-.01em;padding:0}
.hero p{color:__MUTED__;margin:0 0 20px;font-size:.92rem}
.stat{border:1px solid __LINE__;background:__GRAD__;border-top:2px solid var(--c);padding:12px 14px;border-radius:2px}
.stat .n{font-size:1.9rem;font-weight:700;line-height:1.1;margin-top:6px}
.stat .l{display:flex;align-items:center;gap:8px}
.stats4{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin-bottom:18px}
[class*="st-key-tile_"]{background:__GRAD__;border:1px solid __LINE__;border-radius:2px;
overflow:hidden;box-shadow:0 10px 28px rgba(0,0,0,.35);gap:0 !important;padding:0 !important}
[class*="st-key-tile_"] [data-testid="stExpander"]{border:none;border-top:1px solid __LINE__;border-radius:0}
[class*="st-key-tile_"] [data-testid="stExpander"] summary{font-size:.78rem;letter-spacing:.16em;text-transform:uppercase}
.banner{border-top:3px solid var(--c,#4DC8F4);position:relative;height:108px;display:flex;align-items:center;justify-content:center;overflow:hidden;
background:linear-gradient(135deg,rgba(77,200,244,.14),rgba(255,255,255,.02) 55%,rgba(0,0,0,.18))}
.banner:before{content:"";position:absolute;width:170px;height:170px;border:1px solid rgba(77,200,244,.16);
border-radius:50%;right:-40px;top:-30px}
.b-left,.b-right{position:absolute;top:10px;line-height:0;z-index:2}.b-left{left:12px}.b-right{right:12px}
.logo{width:62px;height:62px;border-radius:50%;object-fit:cover;border:1.5px solid __ACCENT__;display:flex;
align-items:center;justify-content:center;color:#fff;font-weight:700;font-size:1.2rem;background:#3a3b42;z-index:1}
.body{padding:14px 16px 4px}
.state{letter-spacing:.22em;text-transform:uppercase;font-size:.64rem;font-weight:700}
.sym{font-size:1.5rem;font-weight:700;line-height:1.15;margin-top:4px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.nm{color:__MUTED__;font-size:.82rem;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.meta{color:__MUTED__;font-size:.66rem;letter-spacing:.14em;text-transform:uppercase;margin-top:8px}
.foot{display:grid;grid-template-columns:1.3fr 1fr .7fr;margin:12px -16px 0;border-top:1px solid __LINE__}
.foot div{padding:9px 16px;border-right:1px solid __LINE__}.foot div:last-child{border-right:none}
.foot span{display:block;color:__MUTED__;font-size:.58rem;letter-spacing:.18em;text-transform:uppercase;margin-bottom:2px}
.foot b{font-size:.95rem}
.gerb{display:flex;align-items:center;justify-content:space-between;margin-bottom:6px}
.gerb .nm2{display:flex;align-items:center;gap:10px;letter-spacing:.3em;font-weight:700;font-size:.95rem}
.chip{font-size:.6rem;letter-spacing:.2em;font-weight:700;padding:3px 9px;border:1px solid;border-radius:2px}
.gstats{display:grid;grid-template-columns:repeat(3,1fr);border:1px solid __LINE__;background:__GRAD__;margin:10px 0 12px}
.gstats div{padding:10px 12px;border-right:1px solid __LINE__}.gstats div:last-child{border-right:none}
.gstats span{display:block;color:__MUTED__;font-size:.58rem;letter-spacing:.18em;text-transform:uppercase}
.gstats b{font-size:1.25rem}
.sec{letter-spacing:.22em;text-transform:uppercase;font-size:.66rem;color:__ACCENT__;margin:14px 0 4px;font-weight:700}
.trow{display:flex;justify-content:space-between;gap:8px;padding:9px 0;border-bottom:1px solid __LINE__}
.trow .t{display:flex;gap:9px;align-items:flex-start}.sub{color:__MUTED__;font-size:.74rem;margin-top:1px}
.tr{font-weight:700;white-space:nowrap}
.legend{position:fixed;right:16px;bottom:16px;z-index:9999;background:rgba(20,20,24,.96);border:1px solid __LINE__;
border-left:2px solid __ACCENT__;color:#fff;padding:12px 16px;font-size:.78rem;box-shadow:0 8px 24px rgba(0,0,0,.45)}
.legend .lab{margin-bottom:6px}.legend div.r{display:flex;align-items:center;gap:10px;line-height:2}
.rank{position:absolute;left:12px;bottom:8px;z-index:2;font-size:.68rem;letter-spacing:.18em;color:__MUTED__;font-weight:700}
.gcard{border:1px solid __LINE__;background:__GRAD__;border-radius:4px;padding:14px 16px;margin:10px 0 12px;
box-shadow:0 10px 28px rgba(0,0,0,.35)}
.tpv{font-size:1.9rem;font-weight:700;line-height:1.1}.tpv small{font-size:1.05rem;opacity:.7}
.today{font-size:.78rem;margin-top:2px}
.donutwrap{display:flex;flex-direction:column-reverse;align-items:center;gap:12px;margin-top:12px}
.donutwrap>div{width:100%}.donutwrap>div:last-child{display:flex;justify-content:center}
.mvlist{flex:1;min-width:0}.mv{display:grid;grid-template-columns:10px 1fr auto 48px;gap:8px;align-items:center;
padding:5px 0;border-bottom:1px solid __LINE__;font-size:.76rem}
.mv span:nth-child(2){white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.mv .dot{width:8px;height:8px;border-radius:50%}.mv i{color:__MUTED__;font-style:normal;text-align:right}
.brainline{font-size:.78rem;color:__MUTED__;margin-top:8px}
</style>"""


def css():
    out = CSS
    for k, v in {"__FONT__": FONT, "__MUTED__": MUTED, "__LINE__": LINE, "__PANEL__": PANEL,
                 "__PANEL_HI__": PANEL_HI, "__ACCENT__": ACCENT, "__GRAD__": GRAD}.items():
        out = out.replace(k, v)
    return out


def legend():
    rows = [("STRONGER", "Strong setup"), ("VOLATILE", "Volatile, watch"),
            ("AVOID", "Avoid"), ("WEAK", "Low priority")]
    items = "".join(f'<div class="r">{verdict_icon(v, 18)}<span>{t}</span></div>' for v, t in rows)
    items += f'<div class="r">{icon("bot", ACCENT, 18)}<span>Bot is holding it</span></div>'
    return f'<div class="legend"><div class="lab">Legend</div>{items}</div>'
