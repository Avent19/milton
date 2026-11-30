# Milton: notes for Claude (read first every session)

## Who and how
- Owner is a first-time coder. Go one small step at a time; define technical terms in plain English; say what and why
  before changing code, and how to check it after; exact click-by-click steps for GitHub / Cloudflare / terminal.
- Rules: paper trading only (no real money, no broker connections). Free tools and data only. NO Alpaca.
  Never put secrets in code. Tests first for trading/money math; run `python -m unittest discover tests` after every change.
  Don't invent numbers. Warn before anything uses a free allowance (GitHub Actions minutes, API limits).
- Website is PRIVATE (owner + a few trusted evaluators): keep noindex, no analytics, no external fonts/scripts, strict CSP.

## What exists (Nov 27, 2026)
- `main.py` -> `trading/paper_trader.py`: one run = download bars (yfinance, 1 request each for 1-min and daily bars),
  scan 33 stocks (`trading/scanner.py`), manage exits, value the account, circuit breaker, maybe buy, observe, learn.
- Buys only "Strong setup" stocks, price <= 120 s old, confirmed within 0.5% by a second source (`trading/quotes.py`:
  Finnhub / Twelve Data if keys are set, else Stooq). Sizes from `trading/risk.py`. Fills from `trading/execution.py`.
- Exits: stops/targets checked minute by minute between runs (cautious: stop wins a tie, gaps fill worse);
  time limits and "close before the bell" happen at a run (so with hourly runs a 30-min time limit acts like ~1 h).
  `trading/clock.py` starts flattening 60 min before 15:50 ET (12:50 on early-close days), so the 15:37 run
  (12:37 on early-close days) closes everything. Last buying run is 14:37.
- Brain (`trading/brain.py`): 5 exit plans; observations of the top 10 stocks each run, replayed with real bars;
  factor effects compared within the same day, uncertainty across days, verdict only after 5 market days.
  Practice mode for the first 20 closed trades (rotate plans), then learning mode (best cautious plan, explore every
  5th trade, skip proven-harmful factors).
- Data files in `data/`: milton_ledger.csv, milton_trades.csv, equity_log.csv, journal.csv, watchlist.csv,
  observations/YYYY-MM.csv, quote_age_log.csv. Site (`build_site.py` + `site_data.py`) uses real files once the ledger exists.
- Workflow `.github/workflows/bot.yml`: ONCE AN HOUR at :37, 13-20 UTC on weekdays (= 9:37-15:37 New York time all
  year). The trader runs inside the "trade" window (open+2 min until close+45 min); the probe runs every open run.
  `.github/workflows/tests.yml` runs the full test suite on every code push.
- Results page: "Milton vs. just holding SPY" scoreboard (`trading/benchmark.py`): account vs. SPY bought at the same
  moment (with buying costs), and per-trade edge vs. SPY. "Too early to tell" under 30 trades.

## First real day (Fri Nov 27, early close) and the honesty audit (Nov 30)
- 4 runs, 6 practice trades, books balanced (+$0.55). Milton +0.11% vs. SPY +0.40% (behind; too early to tell).
- The 12:37 closing run started 43 min LATE (13:20 ET, after the 1 p.m. close). Found and fixed:
  sales after the close at stale prices (now: hold, sell at the next open); "0 s old" prices from a still-forming
  bar (now: age from the bar's start, trades stamped at the run time); SPY compared to the run time instead of the
  exit time; first equity-log line taken before the buys; a stale second source could "confirm" a price (now must
  be <= max_quote_age_s; Stooq dropped: HTTP 404 every request; Twelve Data's prices were ~68 min old).
- INTC's +2.90% win happened at 12:59, after Milton's own 12:50 deadline, only because the run was late (his rules
  give ~-0.7%). Recorded trades were NOT rewritten (append-only ledger).
- Price confirmation now depends on Finnhub alone (FINNHUB_KEY secret is set: it answered every request, ~20 s old).
- pandas 3 is installed: `astype(str)` keeps blanks as blanks; use `.fillna("")` first when joining text.

## Known limits / open questions
- The live yfinance/Stooq download could NOT be tested from the build computer (network blocked). First real test is on GitHub.
- Stooq's time zone is an unverified assumption (only its price is used for confirming).
- The repo is PRIVATE and shares the free 2,000 Actions minutes/month with Gerbert (also private, also on Actions).
  Gerbert also runs hourly. Milton: hourly runs, 12-day simulation only on code pushes (scheduled runs use
  MILTON_QUICK_TESTS=1). Estimate ~650-800 min/month for Milton: NOT yet measured. Biggest remaining cost is the
  data probe (~2 min a run); next cut if needed: 1 probe round instead of 3, or probe every other run.
- Honest outlook told to the owner: Milton is very unlikely to beat just holding SPY after costs, and $25 bets mean
  tiny dollars either way. Treat him as a paper experiment and learning project, not a money maker.
- Calendar covers 2026-2027 only; add 2028 from NYSE's official list before the end of 2027.

## Next step
Watch this week's runs, especially whether the 15:37 closing run starts late; if late starts are common, consider
flatten_lead_min = 120 (the 14:37 run closes everything, 15:37 is the backup). Check minute usage in Billing.
