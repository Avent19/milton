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
  time limits and "close before the bell" happen at a run. `trading/clock.py` starts flattening 30 min before 15:50 ET
  (or 12:50 on early-close days) so the last run (~15:37 ET) closes everything.
- Brain (`trading/brain.py`): 5 exit plans; observations of the top 10 stocks each run, replayed with real bars;
  factor effects compared within the same day, uncertainty across days, verdict only after 5 market days.
  Practice mode for the first 20 closed trades (rotate plans), then learning mode (best cautious plan, explore every
  5th trade, skip proven-harmful factors).
- Data files in `data/`: milton_ledger.csv, milton_trades.csv, equity_log.csv, journal.csv, watchlist.csv,
  observations/YYYY-MM.csv, quote_age_log.csv. Site (`build_site.py` + `site_data.py`) uses real files once the ledger exists.
- Workflow `.github/workflows/bot.yml`: :07 and :37 past each hour 13-20 UTC on weekdays; the trader runs inside the
  "trade" window (open+2 min until close+45 min).

## Known limits / open questions
- The live yfinance/Stooq download could NOT be tested from the build computer (network blocked). First real test is on GitHub.
- Stooq's time zone is an unverified assumption (only its price is used for confirming).
- The repo is PRIVATE and shares the free 2,000 Actions minutes/month with Gerbert (also private, also on Actions).
  Savings in place: the probe runs only on the :07 run (hourly); the 12-day simulation runs only on code pushes
  (`tests.yml`), scheduled runs use MILTON_QUICK_TESTS=1. Estimate ~600-800 min/month for Milton: NOT yet measured.
- Honest outlook told to the owner: Milton is very unlikely to beat just holding SPY after costs, and $25 bets mean
  tiny dollars either way. Treat him as a paper experiment and learning project, not a money maker.
- Calendar covers 2026-2027 only; add 2028 from NYSE's official list before the end of 2027.

## Next step
Watch the first market-day runs on GitHub (Actions tab -> "Bot update"): check the "Run Milton" step log and the
journal on the Brain page, and check real minute usage in GitHub Settings -> Billing after a few days.
Idea offered, not built: a "Milton vs. just holding SPY" scoreboard on the Results page.
