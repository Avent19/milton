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
