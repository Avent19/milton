"""Made-up data so the website has something to show on day one. Replace these with real data later
(your scanner writes data/watchlist.csv, your bot writes the ledger and trades; see README_START_HERE.md)."""
import math

WATCHLIST = [  # symbol, name, sector, price, day %, relative volume, score, signal bucket
    ("NVDA", "NVIDIA Corp", "Tech", 142.18, 2.4, 1.8, 86, "STRONGER"),
    ("AMD", "Advanced Micro Devices", "Tech", 168.40, 3.1, 2.2, 81, "STRONGER"),
    ("TSLA", "Tesla Inc", "Auto", 251.77, -1.9, 1.4, 64, "VOLATILE"),
    ("PLTR", "Palantir Technologies", "Tech", 71.02, 5.8, 3.0, 72, "VOLATILE"),
    ("XOM", "Exxon Mobil", "Energy", 118.64, 0.3, 0.9, 48, "WEAK"),
    ("KO", "Coca-Cola Co", "Staples", 62.15, 0.1, 0.8, 41, "WEAK"),
    ("SPCE", "Example Thin Stock", "Space", 2.31, 14.0, 6.5, 22, "AVOID"),
    ("JPM", "JPMorgan Chase", "Finance", 224.90, 0.8, 1.1, 58, "WEAK"),
]

ACCOUNT = {"start": 500.0, "cash": 441.20, "market_value": 58.90, "realized": 3.40, "unrealized": -0.52}
ACCOUNT["equity"] = ACCOUNT["cash"] + ACCOUNT["market_value"]
ACCOUNT["return_pct"] = (ACCOUNT["equity"] / ACCOUNT["start"] - 1) * 100

POSITIONS = [  # symbol, sector, signal, shares, entry, last, opened ago
    ("NVDA", "Tech", "STRONGER", 0.176, 141.50, 142.18, "42m"),
    ("AMD", "Tech", "STRONGER", 0.149, 167.10, 168.40, "1h 10m"),
    ("PLTR", "Tech", "VOLATILE", 0.141, 71.20, 70.55, "2h 05m"),
]
CLOSED = [  # symbol, signal, stake, return %, why, when
    ("TSLA", "VOLATILE", 25.0, 2.0, "take profit", "yesterday"),
    ("KO", "WEAK", 25.0, -1.0, "stop loss", "yesterday"),
    ("JPM", "WEAK", 25.0, 0.4, "closed before the bell", "2 days ago"),
]
HISTORY = [("2026-11-26 14:31", "NVDA", "buy", -25.00, 0.1, 0.0, 441.20),
           ("2026-11-26 14:05", "AMD", "buy", -25.00, 0.1, 0.0, 466.20),
           ("2026-11-26 13:40", "PLTR", "buy", -10.00, 0.1, 0.0, 491.20)]
EQUITY = [500 + 1.8 * math.sin(i / 3) + i * 0.0 - (0.0 if i < 40 else (i - 40) * 0.03) for i in range(60)]

# Made-up "Milton vs. just holding SPY" scoreboard (Results page) until real runs exist.
_SPY = [500 * (1 + 0.0004 * i) for i in range(60)]
SCOREBOARD = {"available": True, "since": "2026-11-24 14:37:00", "milton_line": EQUITY, "spy_line": _SPY,
              "milton_pct": (EQUITY[-1] / EQUITY[0] - 1) * 100, "spy_pct": (_SPY[-1] / _SPY[0] - 1) * 100,
              "trades": 3, "beat": 1, "edge": -0.3, "unc": 1.9, "verdict": "Too early to tell"}
SCOREBOARD["diff_pts"] = SCOREBOARD["milton_pct"] - SCOREBOARD["spy_pct"]

# Made-up plan and window evidence (Milton's Brain page) until real plans and reviews exist.
PLAN = {"date": "2026-11-26", "window": "midday", "label": "Midday (10:35 CT)", "start": "2026-11-26 16:35:00",
        "end": "2026-11-26 18:35:00", "rule": "starting rule",
        "why": "urgent news for NVDA: waiting for Midday so the first reaction can settle (a starting rule, not proven yet)",
        "news_ok": True, "focus_note": "",
        "focus": [{"symbol": "NVDA", "reason": "4 headlines since the last close, tone +2, 2 urgent", "count": 4, "tone": 2,
                   "urgent": 2, "fresh": 1, "headlines": ["Example: chipmaker raises outlook", "Example: analyst upgrade"]},
                  {"symbol": "AMD", "reason": "1 headline since the last close, tone +0", "count": 1, "tone": 0, "urgent": 0,
                   "fresh": 0, "headlines": ["Example: company to present at conference"]}],
        "avoid": [{"symbol": "TSLA", "count": 2, "tone": -2, "headlines": ["Example: recall announced"]}],
        "news": {"NVDA": {"count": 4, "tone": 2, "urgent": 2}, "AMD": {"count": 1, "tone": 0, "urgent": 0},
                 "TSLA": {"count": 2, "tone": -2, "urgent": 1}, "KO": {"count": 0, "tone": 0, "urgent": 0}},
        "inputs": {"headlines_considered": 7, "news_since": "2026-11-25 21:00:00", "observations": 117}}
WINDOW_STATS = {"open": {"mean": 0.12, "unc": 0.31, "days": 3, "n": 41}, "midday": {"mean": -0.05, "unc": 0.22, "days": 3, "n": 37},
                "close": {"mean": 0.02, "unc": 0.40, "days": 3, "n": 39}}

LIVE_TRADES, LIVE_DATE, WHY = [], None, None      # the Live Trading tab only shows real trades

# ---- Milton's Brain page (all made-up until the real paper trader and learner exist) ----
IS_TRADING = False      # Milton does not trade yet. Pages say "Not trading yet" until the real paper trader sets this to True.
IS_SAMPLE = True        # while True, the Brain page marks its cards "Sample data". Flip to False when the data is real.
PRACTICE_GOAL = 20      # closed practice trades before the practice phase is over

EXIT_PLANS = [  # name, take profit %, stop loss %, time limit. Milton tries several and compares them; "Balanced" = the settings defaults.
    ("Tight and fast", 1.0, 0.5, "30 min"),
    ("Quick scalp", 1.5, 0.75, "1 h"),
    ("Balanced", 2.0, 1.0, "2 h"),
    ("Patient", 3.0, 1.5, "4 h"),
    ("Wide swing", 5.0, 2.5, "Until the close"),
]

PRACTICE_LOG = [  # newest first: closed, symbol, exit plan, entry, exit, return %, why it closed, lesson
    ("Nov 25, 13:12", "KO", "Balanced", 62.77, 62.14, -1.0, "stop loss",
     "A weak signal on low volume drifted down to the stop. One loss proves little; keep watching this pattern."),
    ("Nov 25, 11:02", "TSLA", "Balanced", 248.80, 253.78, 2.0, "take profit",
     "Hit the 2% target inside two hours. One win says almost nothing, so Milton keeps all exit plans in the mix."),
    ("Nov 24, 15:50", "JPM", "Patient", 223.99, 224.89, 0.4, "closed before the bell",
     "Never reached the target or the stop, so it was closed before the market closed. Small gain."),
]

FACTORS = [  # group, [(what was true when he bought, effect on a trade's return in %, uncertainty +/- %)]
    ("Stock signals", [
        ("Rated a strong setup", 0.0, 20.4), ("Rated volatile", -10.6, 19.0), ("Unusually high volume (2x or more)", -9.4, 18.5),
        ("Higher score", -0.7, 20.2), ("Sector is rising", 4.9, 19.9)]),
    ("Momentum", [
        ("Gapped up at the open", -4.0, 19.4), ("Bought in the first hour", -6.5, 19.4), ("Near the high of the day", -0.7, 20.4),
        ("Already up 3% or more today", 0.0, 20.4), ("Rising in the last hour", -0.4, 18.8)]),
    ("Market context", [
        ("Market (SPY) is rising", -10.6, 19.0), ("Market is falling", -5.2, 19.8), ("News in the last two hours", -0.7, 20.4)]),
]

JOURNAL = [  # newest first: when, kind, symbol, text, extra (exit plan for a buy, return % for a sell), small line
    ("Nov 26, 14:31", "buy", "NVDA", "bought $25 at $141.50", "Balanced", "Practice trade, still learning"),
    ("Nov 26, 14:05", "buy", "AMD", "bought $25 at $167.10", "Quick scalp", "Practice trade, still learning"),
    ("Nov 26, 13:40", "buy", "PLTR", "bought $10 at $71.20", "Patient", "Practice trade, still learning"),
    ("Nov 25, 13:12", "sell", "KO", "stop loss", -1.0, "Lesson saved: weak signal on low volume lost."),
    ("Nov 25, 11:20", "alert", "", "Skipped TSLA: the two price sources disagreed by 0.9%, so no trade. Milton keeps managing open positions.", None, ""),
    ("Nov 25, 11:02", "sell", "TSLA", "take profit", 2.0, "Lesson saved: the 2% target was reached inside two hours."),
    ("Nov 24, 15:50", "sell", "JPM", "closed before the bell", 0.4, "Lesson saved: neither target nor stop was reached."),
    ("Nov 24, 09:30", "system", "", "Milton opened a practice account with $500 of pretend money.", None, ""),
]
