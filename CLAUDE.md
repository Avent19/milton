# Milton: notes for Claude (read first every session)

## Who and how
- Owner is a first-time coder. Go one small step at a time; define technical terms in plain English; say what and why
  before changing code, and how to check it after; exact click-by-click steps for GitHub / Cloudflare / terminal.
- Rules: paper trading only (no real money, no broker connections). Free tools and data only. NO Alpaca.
  Never put secrets in code. Tests first for trading/money math; run `python -m unittest discover tests` after every change.
  Don't invent numbers. Warn before anything uses a free allowance (GitHub Actions minutes, API limits).
- Website is PRIVATE (owner + a few trusted evaluators): keep noindex, no analytics, no external fonts/scripts, strict CSP.

## What exists (Dec 1, 2026): Scout -> Sprint -> Review
- `main.py` works out the phase each GitHub run (`trading/sprint.py: phase`):
  - scout (7:00 until the open; `trading/scout.py`): counts each stock's Finnhub headlines from the last 24 h
    (count only, no sentiment: that would need a paid AI), chooses today's window, writes data/day_plan.json.
  - sprint (`sprint.run_sprint`): ONE long job, a check every 3 min inside the chosen 2-hour window
    (open 9:35, midday 11:35, close 13:45; cut before 12:50 on early-close days), no new buys in the last 15 min,
    everything closed at the window end on the job's own clock. Daily bars fetched once, then today's bars only.
  - review (after close+10 min; `trading/review.py`): replays each unreviewed day every 3 min using ONLY bars
    known at that moment (tests check no look-ahead), top 5 stocks per step, same stock not again within 15 min;
    outcomes per exit plan; data/reviews.csv lists reviewed days; missed evenings are caught up (~5 days of bars).
- Window choice: Strong-setup observations (Balanced plan, after costs), daily averages, best cautious estimate
  after learn_min_days; default "open". All windows collect evidence every day via the review.
- Trader (`trading/paper_trader.py`): buys only Strong setups with a fresh price confirmed by Finnhub (<= 120 s old,
  within 0.5%). Stops/targets checked minute by minute between checks; no sales after the close (sell at next open).
  Factors now include in_news. Practice mode (20 closed trades, rotate exit plans) -> learning mode.
- Workflow `.github/workflows/bot.yml`: launches at ~7:40/8:40, ~30 min before each window, and 16:20 New York time;
  wrong-phase launches stop after a minute. timeout 210 min. The REPO MUST BE PUBLIC for this (free minutes);
  a 2-hour daily sprint on a private repo would use ~2,600 min/month. `tests.yml` runs the full suite on every push.
- Website: Brain page "Sprint plan" card (today's window, why, news count, window evidence); Results page
  "Milton vs. just holding SPY" scoreboard (`trading/benchmark.py`).
- Data files: milton_ledger.csv, milton_trades.csv, equity_log.csv, journal.csv, watchlist.csv, day_plan.json,
  scout/YYYY-MM-DD.json (every morning report, kept forever), reviews.csv, observations/YYYY-MM.csv (old live rows have no kind/window; replay rows kind=replay),
  quote_age_log.csv.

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
- Minutes: all private repos together used 254 min in Nov (billed $0). Milton goes public for the 2-hour sprint.
- Honest outlook told to the owner: Milton is very unlikely to beat just holding SPY after costs, and $25 bets mean
  tiny dollars either way. Treat him as a paper experiment and learning project, not a money maker.
- Calendar covers 2026-2027 only; add 2028 from NYSE's official list before the end of 2027.

## Security check before going public (Dec 1)
- Whole git history scanned: no keys/tokens of any kind; Milton never uses Claude/Anthropic; workflows only run on
  schedule, manual click or pushes by people with write access (no pull_request/issue triggers). The owner's Gmail
  is in 7 commit authors; owner chose to accept that (option A) and to turn on GitHub's private-email settings.

## Next step
Owner switches the repo to PUBLIC, then merge the sprint branch. Then watch the first scout/sprint/review day:
the "Milton (scout / sprint / review)" step log, the journal, and the Sprint plan card.
