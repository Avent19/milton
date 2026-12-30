# Milton: notes for Claude (read first every session)

## Who and how
- Owner is a first-time coder. Go one small step at a time; define technical terms in plain English; say what and why
  before changing code, and how to check it after; exact click-by-click steps for GitHub / Cloudflare / terminal.
- Rules: paper trading only (no real money, no broker connections). Free tools and data only. NO Alpaca.
  Never put secrets in code. Tests first for trading/money math; run `python -m unittest discover tests` after every change.
  Don't invent numbers. Warn before anything uses a free allowance (GitHub Actions minutes, API limits).
- Website is PRIVATE (owner + a few trusted evaluators): keep noindex, no analytics, no external fonts/scripts, strict CSP.

## What exists (Dec 1, 2026): Collect -> Plan -> Sprint -> Review   (repo is PUBLIC since Dec 1)
- `main.py` works out the phase each GitHub run (`trading/sprint.py: phase`):
  - collect (evenings, overnight, weekends; `trading/news.py`): every Finnhub headline for the 33 stocks stored once in
    data/news/YYYY-MM.csv with simple labels: tone (word count, whole words) and urgent (FDA/earnings/merger/halt...).
    Error texts are never stored (could contain the key).
  - plan (from 6:45 a.m.; a missed plan is written by the next run and goes straight into the sprint;
    `trading/planner.py`): news since the last close -> focus stocks (news, tone >= 0, ranked urgent > count > tone,
    max plan_focus_max = 5), "avoid today" (negative tone), window: evidence for news stocks > STARTING RULE (urgent
    news -> wait for Midday; labelled "not proven") > normal window evidence > default Open. Every input recorded.
    Saved to data/plans/YYYY-MM-DD.json (kept) and data/day_plan.json (today).
  - sprint (`sprint.run_sprint`): one long job, a check every 3 min in the planned 2-hour window (open 9:35,
    midday 11:35, close 13:45; cut before 12:50 on early-close days), focus stocks only (whole watchlist if none),
    no new buys in the last 15 min, everything closed at the end on the job's own clock. No trade on a focus day ->
    journal "Waited for X; their setups never appeared" (allowed).
  - review (after close+10 min; `trading/review.py`): replays each unreviewed day every 3 min using ONLY bars known
    at that moment (tested), top 5 per step, no repeat within 15 min, with that day's plan news; then evening collect.
- Factors now include in_news, news_positive, news_negative, news_urgent (Milton must learn if they mean anything).
- Window choice evidence: Strong-setup observations (Balanced plan, after costs), daily averages, after learn_min_days.
- Trader: Strong setups only, fresh price confirmed by Finnhub (<= 120 s, within 0.5%); stops/targets minute by minute;
  no sales after the close (sell at next open). Practice mode (20 closed trades) -> learning mode.
- Workflow `.github/workflows/bot.yml`: 8 cron lines (collect x4, plan, sprint launches, review), each a winter/summer
  pair; site rebuilt+published only after plan/sprint/review/crash/manual; data saved after every non-idle run.
  timeout 210 min. MUST STAY PUBLIC (private: ~2,600+ min/month). `tests.yml`: full suite on every push.
- Website: Brain page "Today's plan" card (focus stocks, headlines, avoid list, rule tag, window evidence);
  Results page "Milton vs. just holding SPY".
- Data files: milton_ledger.csv, milton_trades.csv, equity_log.csv, journal.csv, watchlist.csv, day_plan.json,
  plans/YYYY-MM-DD.json, news/YYYY-MM.csv, reviews.csv, observations/YYYY-MM.csv, quote_age_log.csv.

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

## Mon Nov 30: no trades - the plan crashed (fixed)
- Every plan run (6:51 a.m. to 1:18 p.m. NY, 6 times) crashed: IndexingError in planner.py. The only observations on
  file were Friday's old hourly-Milton rows WITHOUT an f_in_news column; the fallback empty Series did not match the
  index. No plan -> no sprint -> no trades. The evening review worked (replayed Nov 23-30).
- Fixed (tests first, reproduced with the real 11:52 UTC data): missing f_in_news column handled; and a SAFETY NET in
  main.run_day: if planning crashes, planner.backup() writes a "backup plan" (default window, whole watchlist), the
  journal says so, and the sprint still runs. On the real Nov 30 data the fixed planner gives: Midday (starting rule),
  focus NVDA AMZN GOOGL TSLA MSFT, avoid UNH CVX, 956 headlines.
- Lesson: test with OLD data shapes too (files written by earlier versions of Milton).

## Tue Dec 1: first real sprint day + website alarm fix
- Plan at 7:51 a.m. NY: Midday window (starting rule, urgent news), focus NVDA GOOGL TSLA MU AAPL, avoid 7, 329 headlines.
  GitHub started the sprint job 46 min late (11:51); it traded anyway (TSLA, GOOGL; TSLA time limit -0.49%).
- The site said "data is old" during the sprint: the old fixed 4-hour alarm did not fit the plan/sprint/review schedule
  (the site is only republished after those). Fixed: build_site.next_update() gives the expected next republish
  (sprint end -> review at close+20 min -> next market day's 7:02 plan; weekends/holidays skipped); the header shows
  "next update expected by ..." and "update is late" only after that time + 90 minutes (LATE_GRACE).

## Trade charts on the Results page (Dec 1)
- Runner: trading/charts.py writes data/trades/trade_<id>.json per trade (schema 1): 1-minute candles (BAR_INTERVAL in
  datafeeds/market_data.py, the same bars all of Milton's logic uses) from 30 min before entry to 5 min after exit
  (or the latest bar), entry/exit (time, price, reason), stop and target (entry_fill x (1 -/+ sl/tp %), exactly as
  simulate_exit), no trailing stops, signal (plan, mode, why, flags), size, P&L (realized/unrealized), "complete".
  Open trades refreshed every check; closed trades final once complete (5 min after exit had passed); the paper
  trader writes after every run, the review fills in missing/incomplete files (5 days of bars). Errors never stop trading.
- Website: build_site copies data/trades/*.json to site/data/trades/; rows in Open positions, Closed trades and Trade
  history carry data-trade=<id> (click/Enter opens the chart); site_kit/trades.js fetches only that file and draws it with
  TradingView Lightweight Charts v5.2.1 BUNDLED in site_kit/vendor/ (Apache-2.0, license copied, attribution logo kept),
  SHA-256 pinned in build_site.CHART_LIB_SHA256 (build refuses a changed file; test checks it). CSP now:
  script-src 'self' + inline hash, connect-src 'self'. Times shown in New York time. Sample data: no chart links.

## Live Trading tab + 15-minute live updates (Dec 1)
- During a sprint, sprint.run_sprint(publish=...) republishes the website after the first check and then every
  live_publish_every_min (15) minutes: main.publish_live() runs build_site then `npx --yes wrangler@4.163.0 pages deploy
  site` (keys only in the tool's environment, never on its command line). Failure: journal note once per sprint,
  trading continues; the workflow still publishes at the end. ~8 extra deploys per sprint day. Cloudflare limit CHECKED Dec 12 (owner's
  screenshot of developers.cloudflare.com/pages/platform/limits): the free plan's 500/month counts BUILDS ("each time
  you push new code to your Git repository"); Milton, Felix and Gerbert all use Direct Upload (wrangler), so they do not
  count. No deployment-count cap (only 30-day retention, 100 most recent kept); never a charge on the free plan.
  All 94 Milton deployments Dec 1-11 succeeded.
- New page live.html ("Live Trading" in the nav, between Watchlist and Results): red pulsing dot while a sprint is on
  (build_site.live_window(now, plan)), gray otherwise; the dot and the header "LIVE" badge turn gray/hidden by
  themselves after the sprint's planned end (data-live-until). Shows the status, the last sprint's trades (open first)
  and auto-opens the open (or latest) trade's chart. Every chart says "Delayed up to 15 min · Data as of HH:MM NY".
- next_update() during a sprint = now + 15 min (never after the sprint's end).

## Website times in Central Time (Dec 1)
- Owner asked for CT everywhere on the site. Everything SHOWN is CT (America/Chicago, CST/CDT automatic):
  ui.fmt.ct() for server-built text, timeZone 'America/Chicago' + ' CT' in kit.JS and site_kit/trades.js.
- Milton's own schedule stays on the market's clock (New York): sprint windows, plan time, close_by etc. are unchanged.
  Window names are CT: "Open (8:35 CT)", "Midday (10:35 CT)", "Close (12:45 CT)". Clock settings display as
  "14:50 CT (15:50 ET)" (the ET value is what you type in bot_settings.json).
- Older journal entries/plans say "Open (9:35)" etc. (NY time); files are NOT edited, site_data.ct_labels() shows them in CT.
- Test: tests/test_central_time.py checks no page shows " UTC", "New York" or "(NY)".

## Fri Dec 4: no trade, and the "why no trade" summary (built)
- Plan: Midday (starting rule, urgent news), focus GOOGL AMZN AAPL META CRM, 284 headlines. The sprint ran the whole
  window; all five drifted DOWN (GOOGL/AMZN down on the day, AAPL/CRM/META sliding, META volume below normal), so none
  was ever a Strong setup; across all 33 stocks only PFE (not focus) qualified once (11:05 CT). Correct "no trade".
  A "cancelled" run that day was a queued spare launch replaced by a newer one (concurrency group): harmless.
- Built: scanner.blockers() names each failed buying rule (not up on the day / below VWAP / not near the top of the
  range / not rising in the last 30 min / trading less than usual; Volatile; Avoid: why). paper_trader records buy-time
  reasons (second price not confirmed/too old, prices disagree, risk limit, learned factor hurts, no new buys right
  now, circuit breaker). trading/whynot.py tallies per sprint in data/sprints/YYYY-MM-DD.json (checks, reasons, closest
  moment, bought) for the focus stocks (all stocks if no focus); the final check journals the "Sprint summary ... Why
  no trade: ..." line (replaces the old "Waited for ..." note); Live Trading tab shows a "Why no trade" card;
  watchlist.csv has a "blockers" column. Explains only; never changes trading.

## Analyst + shadow tests (Dec 9, owner-approved)
- Analyst (`trading/analyst.py`): free, deterministic, rule-based (NO paid LLM). fact_sheets() = the scanner rows + a
  "facts" dict per stock. Rules (`trading/rules.py`) only WEIGH sheets: MILTON (live rule, unchanged) and DIP.
  EQUIVALENCE TEST (`tests/test_equivalence.py`, full mode only): 8-day synthetic scenario; trades, ledger, journal,
  plans and observations must equal tests/golden/milton_before_analyst.json (recorded BEFORE the refactor). Proven to
  have teeth (flipping the sort fails it). Also checks shadow A opens the same stocks at the same minutes with the same
  exit plans as the real sprints (13/13).
- Shadows (`trading/shadow.py`, A-G since Dec 12, run inside review.run for each finished day WITH a plan, once, in date order; never
  writes journal/observations; errors only printed): A Milton now, B no news focus, C always Open window, D dip-buyer,
  E random entries (shadow_random_seeds = 20 coin-flippers buy k random stocks from A's pool when A buys k, with A's
  exit plans; seeded by version/day/seed so repeatable), F cash. Same costs, risk caps, exits; one fact sheet per check
  shared by all. Stats/plans use observations from EARLIER days only. VERSION = 1 frozen: changing a rule -> raise it.
  Files: data/shadows/trades.csv, daily.csv. ~15 s per day for 33 stocks. Limits: no Finnhub check, no late starts,
  no circuit breaker ("Milton on a perfect day", same for every shadow).
- Graduation (`trading/graduation.py`): >= 30 market days AND >= 25 closed trades AND beats A AND beats E (E averaged
  over seeds) by > 2.0 SE of paired daily $ differences, THEN the owner approves by hand ("ready" changes nothing).
  Lessons/windows still use proof_se 3.5; only graduation uses 2.0. Simulated false "ready" (3 no-edge candidates):
  ~2% at day 30, ~8-9% with daily checks to day 90 (told to the owner, shown on the page).
- Website: "Shadow tests" page (shadows.html, in the nav after Milton's Brain). Settings in the Learning group.
- Dec 11 REAL-DATA FINDING + FIX: on real days shadow A (v1, evening bars on an exact 3-min grid) did NOT match live
  Milton (live AMZN x2 Dec 8; A GOOGL Dec 3, NVDA Dec 9): live decides on still-forming bars, at irregular seconds,
  after Finnhub. Fix: the analyst moved to `analyst/fact_sheet.py` (frozen FactSheet dataclass, readable like the old
  dict; ORB 15-min high/low facts) and the rules to `strategy/decision_weigher.py` (decide() ENTER/PASS, exit_rules,
  stop_and_target); trading/analyst.py and rules.py removed. Every sprint check saves its sheets + second-price results
  to data/sprints/sheets/YYYY-MM-DD.jsonl.gz (paper_trader.record_sheets; ~100 KB/day). shadow VERSION 2 decides from
  those saved sheets at the same moments (basis "live record"); a failed live price check blocks the stock for every
  shadow; buys pay max(sheet, Finnhub) like live; shadows start at live Milton's trade count (live_offset). C on a
  non-Open day and days without sheets use evening bars (basis "evening bars", shown on the page). Test: a live sprint
  on still-forming bars, 39 s late -> A identical (symbol, minute, plan, fill, exit). v1 rows (Dec 3-11) kept, hidden.
  Also: SPY benchmark (data/shadows/spy.csv: one $25 bet over A's window), "Too early to tell" badge (A-D) until 30
  days AND 25 trades, progress bars, cost-parity and cash tests, `shadow_dryrun.py` + workflow "Shadow dry run"
  (read-only, click to run, replays Yahoo's last ~5 days in a copy of data/). Tests also run under pytest.
- Outside review fixes (Dec 11, before any v2 day was scored, so VERSION stays 2): shadow E draws only from Strong/Weak
  stocks (never Volatile/Avoid, which Milton may not buy); paper_trader.last_price() uses bars started BEFORE the check
  (idx < at, like the scanner). Golden record re-recorded once on purpose (only one sale price, SPY comparison values,
  lessons and cash balances changed; no decision) - the reason is written in tests/test_equivalence.py.
- Dec 12: GitHub "Tests" had failed on every push since Dec 9 (bot unaffected: it runs quick tests, which skip the
  equivalence test). Cause: one lesson text printed a halfway return (4.895%) as "+4.90%" on GitHub (Python 3.12) and
  "+4.89%" here (3.13). Reproduced with a local Python 3.12. Fix: the equivalence test compares strictly but allows
  numbers INSIDE text to differ by <= 0.01 and stored numbers to 9 significant digits (still fails on a flipped
  ranking). Lesson: verify on Python 3.12 too (GitHub's version).
- Dec 12 (owner request, lifts the 6-shadow cap): shadow G "Milton with Z-score ranking" = rules.ZSCORE
  (strategy/decision_weigher.py: same eligibility as MILTON, candidates ranked by composite_z = mean of cross-sectional
  z-scores of day_pct, rvol, range_pos, mom_30 over all non-Avoid sheets of that check; missing value or no spread ->
  0; ties keep scanner order). Veto applies to G like A. graduation.CANDIDATES = B, C, D, G. shadow VERSION = 3 (no v2
  day had been scored). Re-simulated false "ready" with 4 no-edge candidates: ~3-4% at day 30, ~14% with daily checks
  to day 90 (page updated; the earlier 2% / 8-9% came from a slightly different model). Expect G to equal A on most
  days: ranking only matters when 3+ Strong focus stocks appear at one check (max 2 buys per check).
- NOT available free: real bid-ask spread (modelled 0.05% + 0.05% slippage for everyone); SEC EDGAR (would need a
  contact email in the User-Agent: ask the owner first).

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

- Web security check (Nov 30, 20 common attacks: Next.js header, .git, Supabase, browser prices, credential stuffing,
  open DB, Polyfill.io, SMS pumping, prompt injection, JWT, race conditions, pre-hijacking, subdomain takeover, SSRF,
  path traversal, reset poisoning, source maps, clickjacking, open redirect, user enumeration): none apply. The site
  is 6 static files, no external scripts, strict CSP + X-Frame-Options DENY; Milton contacts only 4 fixed hosts;
  no AI, no accounts, no database. Owner CONFIRMED the website is behind a Cloudflare login. Owner declined (for now)
  pinning Python package versions and GitHub actions to commit hashes (supply-chain hardening): offer again later.

## Outside review by Gemini (Dec 1) - checked against the code
- Fixed (tests first): a full sector/stock no longer stops buying in other sectors (continue vs break); the trader
  loads ALL months of observations like the planner and site; main re-reads the clock after planning before
  deciding to sprint; a failed mid-sprint save is written to the journal; Finnhub key sent in the X-Finnhub-Token
  header (never in URLs); .env in .gitignore; buys pay the WORSE (higher) of the yfinance and Finnhub prices.
- Not a bug: headline-id 12345 vs 12345.0 (pandas unifies the column type before the text keys; a test guards it).
- STATISTICS PROBLEM CONFIRMED BY SIMULATION (16 factors, pure noise): with the current 2 x SE and 5 days, 86% chance
  of at least one false "Helps/Hurts" on day 5 and ~100% within 60 days of daily looks. 3.0 x SE / 15 days: 14% / 45%.
  3.5 x SE / 15 days: 5% / 18%. APPROVED and done (Dec 1): settings proof_se = 3.5, learn_min_days = 15, used by
  brain.uncertainty() for factors, exit plans, sprint windows AND the SPY scoreboard (one shared function).
- Ideas for after 2-3 weeks of live data: (1) DONE Dec 4: the "why no trade" summary (see above); (2) a focus-stock baseline (buy the plan's focus stocks at 9:35, sell at 15:50) to separate
  news selection from 3-minute timing, computed in the review from bars; (3) headline ATTENTION (count vs. the stock's
  normal count) instead of word-count tone, once a few weeks of data/news exist to know what "normal" is.

## Research: swing-strategy backtester (Dec 1) - separate from live Milton
- `research/` (never imported by the live bot): `data.py` (10 y of adjusted daily bars via yfinance, cached in
  data/backtest_cache/, gitignored, reused the same day), `engine.py` (decide at close T, fill at open T+1, stops fill
  at the stop or a worse opening gap, Milton's costs both ways, every fill and every DECISION logged),
  `strategies.py` (A: dip buyer = above 200-day avg + RSI(2) < 15, exit close > 5-day avg / 10 days / 8% stop,
  10 x 10%; B: momentum = monthly top 5 by 6-month return, 20% each, cash when SPY < 200-day avg),
  `report.py` (total, CAGR, worst drop, trades, win rate, avg trade, time invested, year by year, two halves split at
  2022, verdict vs SPY AND vs equal-weight 33, survivorship + overfitting warnings), `backtest.py` (the command).
- No-look-ahead test scrambles all prices after many cut-off days (incl. every month-end) and requires identical
  decisions, fills and equity before each cut; two deliberate "cheater" strategies (1-day peek) must be caught.
- Run it: GitHub Actions tab -> "Run backtest" -> Run workflow (`.github/workflows/backtest.yml`, read-only, no secrets).
  Report on the run page + artifact "backtest-report". Not yet run on real data (this computer cannot reach Yahoo).
- Rule agreed with the owner: fixed rules, tested once; do not tune and re-run until something looks good.
- Gemini review 2 (Dec 1): fixed days_held off-by-one (now i - entry_i at the sell); buy orders are good for ONE
  morning (no open price -> logged in res["expired"], the strategy re-decides; sells still wait). Owner chose option B
  "same stocks for everyone": research/backtest.common_universe() keeps only stocks with a price on day one (close of
  `start`, open of start+1); everything else (PLTR in a 10-year test) is left out of BOTH strategies and the basket,
  and the report lists it. The basket is now called "Equal-weight basket" (it may hold fewer than 33).

## Regime review (Dec 26, research only, read-only)
- `research/milton_regime_review.py` (+ tests/test_research.py, 13 tests): reads saved sheets + shadow v3 logs, writes
  ONLY research/milton_regime_report.md/.json. Regime tags per check (SPY up/down, SPY vs running avg of checks = VWAP
  proxy, SPY vs 5 earlier saved closes, median range vol buckets with FIXED cuts, weekday, NY time of day) use only
  data known at that moment (scramble-the-future test, proven to catch 2 planted peeks). Ruler: each shadow vs matched
  random R (20 seeds, same pool as that shadow: focus stocks for A/C/E/G, same moments, timer exit, same costs),
  day-clustered bootstrap 95% CIs (2,000). Reject audit: forward 1d/5d from saved prices, also vs SPY.
  Changes nothing live; freeze Dec 14 - Jan 26 untouched. Run: python -m research.milton_regime_review

## Terminal restyle (Dec 26, presentation only)
- Site theme is now a dark terminal: near-black #090b0f, panels #11151d, 1px #1f2633 borders, 2-4px corners, ONE
  monospace stack (system fonts only, no downloads), tabular numbers; amber #f59e0b = accent, emerald #22c55e = gains,
  crimson #ef4444 = losses, slate = neutral. Old green palette removed (test_theme checks it is gone).
- kit.shell: top telemetry bar ([MILTON // QUANTITATIVE ENGINE], SYSTEM_MODE, freeze day, feed, shadow gate, updated)
  + left rail ([01] OVERVIEW ... [07] DATA_SOURCES, aria-labels keep the old page names) + build/rules/data block.
- New overview.html (build_site.page_overview): panels 01-07 with inline SVG charts from ui/terminal.py (segmented
  gauges, donut, sparklines, block meters). Shows SHADOW A numbers + graduation.status (read only; no new stats saved).
- Freeze Dec 14, 2026 - Jan 26, 2027 is 29 NYSE market days (Jan 1 and MLK Day closed), shown as "DAY n OF 29".
- Dec 26 (owner request, like Gerbert's page): overview.html fits ONE screen on desktop (>=1100x640): slim icon rail,
  one-line top bar, 2x3 grid (03 P&L + A vs SPY chart | 01+02 gates | 04 account+efficiency / 05 matrix | 07 trade log |
  06 donut+mix); long panels scroll inside. Smaller screens scroll normally.
- Dec 26 (owner request): EVERY tab fits one screen (>=1100x540; `.fit` / `.fgrid` rules in kit.py): titles and table
  headers stay pinned, panels scroll inside; smaller screens/phones stack and scroll. Overview's donut panel is
  full-height on the right (percentages on leader lines, legend + exposure bars below). Colors are "dash lamps":
  ui/terminal.py draws lit parts with a near-white core + halo (_bloom, .lit), unlit parts keep a faint tint; panels
  are #0b0e14 so the glow shows. The outcome ring is the gauges' tick ring shared out between outcomes, in calm colors
  (owner disliked fat bright slices): END_OF_SPRINT amber, TIME_LIMIT soft white, STOP_LOSS red, TAKE_PROFIT green. Results opens on Closed trades when nothing is open.
  Check by eye with Playwright at 1920x1080, 1440x900, 1366x625, 1280x720 (page height must equal the screen).
- Dec 27 (owner request): [05] WATCHLIST is a dense table (build_site.tile = one <tr class="tile">, same data-* values, so
  the filter/sort code in kit.JS is untouched); one-line pills with [counts], one toolbar row, [STRONG]/[LOW]/[VOLATILE]/
  [AVOID]/[HELD] tags; green/red only for DAY % in the table; side panel [PAPER_SIM // $500_BASE], block meter, $500.00
  label on the dashed line. Checked: 1,620 filter/sort combinations give the same stocks in the same order as before.
- Logo (owner design): steel-gray M + amber upward slash, inline SVG in kit.LOGO_SHAPES; also the tab icon (data: SVG).
- Tests: tests/test_terminal_ui.py (10). Logic, shadows, data and workflows untouched.

## Bug review + safe fixes (Dec 30)
- Five-part review of all code. Books correct. FIXED (tests first; equivalence test proves decisions unchanged; shadow.py,
  brain, scanner, planner, weigher, settings untouched):
  - Crash safety: trades + journal are saved right after every buy/sale; Run.repair() restores the trade list from the
    ledger if a run died between the two files (before: sold twice, or a lost position).
  - Overnight: the sprint's final check is retried (sprint.FINAL_RETRIES = 3, 1 min apart) if it crashed or left something
    unsold; any later run that day with an open position is phase "cleanup" (exits_only=True: no buys, no sprint record;
    manual clicks use it too, so they no longer add records the shadows replay).
  - Saving: bot.yml checks out ref: main; cloud_save.sh aborts a conflicting rebase (no conflict marks) and pushes that
    run's data to branch rescue/bot-<run id> (merge by hand); an unsent save is no longer called "nothing new".
  - Journal: "Missed sprint on ..." / "Short sprint on ..." (< half the checks), written by the review.
  - Website: header times converted to UTC (false "update is late" after sprints), rating at purchase, "Last sprint with
    trades", cents, factor bars scaled to the biggest effect, practice counter capped, small label fixes, late chart answers.
  - research/milton_regime_review.py: 1-second tolerance (78 of 237 trades had wrong tags), 1 price = "unknown" VWAP,
    missing SPY = "unknown", cut-off sheet files keep their good checks. Report regenerated.
  - tests/test_guard_rails.py: catches all 22 replanted mistakes in graduation, ledger, breaker, sizing, exits, scanner.
- Were ON HOLD, all FIXED in the restart below (Dec 30):
  1. LOCK-OUT: learning mode vetoes "strong"/"above_vwap" (rated Hurts, about -0.16% a trade), which every Strong stock
     has, so live + A, B, C, G cannot buy. 2. Shadow A's exit-plan count is off live by one since Dec 9, and microseconds
     delay its time limits by one check. 3. Shadows leave practice mode on different days. 4. A missing daily bar makes
     "yesterday's close" two days old (Dec 23, all 33 stocks). 5. A late plan can pick a window that is already over.
     6. A total news outage is recorded as "no news".
- Smaller, not fixed yet: a typo in bot_settings.json silently restores all defaults; the daily loss limit can lift again
  the same day; prices exactly 120 s old are rejected; a failed shadow day
  is never retried; a key with a trailing line break could reach quote_age_log.csv; backtester: one missing price
  switches a 200-day average off, and its cache can mix days.

## Restart: shadow VERSION 4, scores from Dec 31 (Dec 30, owner: "Fix and restart count")
- Freeze is now Dec 31, 2026 - Feb 12, 2027 = 30 market days (shadow.START, build_site.FREEZE). Version 3 rows (15 days)
  are kept in data/shadows, hidden. Days before START are never scored. Do not change rules until the count ends.
- LOCK-OUT: vetoes and ranking use brain.buying_stats() = factor_stats among STRONG setups only, live and in the shadows.
  Factors every Strong setup has can never veto. Real data: 483 of 483 saved Strong sheets were blocked, now 0. The Brain
  page table still compares with ALL watched stocks (it says so).
- Shadow A begins each day with live Milton's own trade counts (live_counts), the others leave practice mode with him;
  entries are stored in whole seconds like live. Replays of Dec 16-18: A's stocks, minutes and exit plans = live.
- Missing daily bar: market_data.fill_missing_days() rebuilds it from complete 1-minute bars; if it cannot, the stock is
  Avoid ("missing daily history"), never an older close.
- Late plan / backup plan: only windows with 30+ minutes left (sprint.time_left). News: more than half the requests failed,
  or a crash while collecting -> plan says "News unknown today". Dip rule: range position 0.0 counts (deepest dip).
- Equivalence golden re-recorded once on purpose (reason in tests/test_equivalence.py). Tests: tests/test_restart_v4.py.

## Next step
Let version 4 run. From Feb 12: read the Shadow tests page together. Smaller unfixed list above: offer later.
