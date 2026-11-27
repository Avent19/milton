# Stock day-trading bot: starter kit (paper money only)

This is the memecoin project's reusable parts, with everything memecoin-specific removed. Run `python build_site.py`
and open `site/index.html` to see the same look with made-up stocks.

## What is in the box
| Folder / file | What it is | Changed from the memecoin bot? |
|---|---|---|
| `site_kit/kit.py` | The website's look: CSS, header, tabs, pills, tables, filter script | Only the name (`BRAND`) |
| `ui/style.py`, `ui/fmt.py`, `ui/charts.py` | Colors, icons, number formatting, donut and equity charts | Wording ("Strong setup", "Avoid") |
| `build_site.py` | Builds 4 pages: Watchlist, Results, Milton's Brain, Data sources | New; the first three read `sample_data.py` for now, **Data sources shows real measurements** |
| `sample_data.py` | Made-up stocks, positions and trades | Replace with real data later |
| `trading/ledger.py` | Append-only record of every pretend dollar and share, plus a "do the books balance?" check | Unchanged |
| `trading/risk.py` | Fixed bet sizing, exposure caps, circuit breaker (stops buying after a loss or odd data) | Unchanged |
| `trading/execution.py` | Pretend fills with spread, slippage, commission | New (stocks, not liquidity pools) |
| `trading/settings.py` | Every limit in one place, overridable from `data/bot_settings.json` | New defaults for day trading |
| `datafeeds/`, `run_probe.py` | Step 1: measures how old each free price source's quotes are, how often it works, and when it is rate-limited. Includes a market calendar (holidays, early closes) so it only runs when the market is open | New |
| `tests/` | Tests that run in an empty temp folder with fake feeds. Run them with `python -m unittest discover tests` | New |
| `core/io.py`, `core/http.py` | Safe file saving, web requests that retry | Unchanged |
| `.github/workflows/bot.yml`, `cloud_save.sh`, `main.py` | Runs on GitHub, saves progress, publishes the site. `main.py` runs Milton | New schedule (market hours) |

## Deliberately NOT copied
The memecoin scanner, scam/security checks, DEX price verification (`pricing.py`), the pool-based `execution.py`, the
learning brain (`brain.py`) and `paper_trader.py`. They are built around liquidity pools and rug pulls. Copying them would
just add confusion. Their *ideas* carry over, see below.

## Start a separate project, do not reuse the old one
1. New GitHub repo (private), upload this folder.
2. New Cloudflare Pages project with its own Access login, and its own three secrets
   (`CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_PAGES_PROJECT`). Never share the memecoin repo's data.

## Build status
1. DONE: **Data**: `datafeeds/market_data.py` (yfinance, free, no key) + `trading/scanner.py` save `data/watchlist.csv`.
   Free sources only. **Never Alpaca** (project rule), nothing that costs money.
2. DONE: **Tests first**: every test runs in an empty temp folder with FAKE price feeds and checks cash is never negative,
   ledger == trade list, and equity - start == realized + unrealized (`tests/test_paper_trader.py`, `tests/test_simulation.py`).
3. DONE: **Paper trader** (`trading/paper_trader.py`), run by `main.py` about every 30 minutes on market days.
4. DONE: **Risk**: `risk.allowed_size` on every buy, `risk.check_breaker` every run.
5. DONE: **Strategy + learning** (`trading/brain.py`): buys only "Strong setup" stocks with a fresh price confirmed by a
   second source; 5 exit plans; learns from observations (practice mode for the first 20 closed trades, then learning mode).
6. DONE: the site reads the real files once Milton has run (`site_data.py`); until then it shows labelled sample data.
7. NEXT: watch the first real runs on GitHub (the live price download could not be tested from the build computer).

## Lessons from the memecoin bot that matter even more for stocks
- **Verify the price**: never trade on one unconfirmed number; reject stale quotes (check the timestamp, and that the market is open).
- **Count the costs**: spread, slippage, commission. A strategy that wins 0.2% a trade can lose after costs.
- **Fixed bet size**: size from the starting capital, never from reported equity. One lucky trade must not enlarge the next bet.
- **Circuit breaker**: stop buying after a daily loss limit (default 3%), max drawdown, or equity jumping abnormally.
- **Flat before the close**: day trading means no position held overnight (`close_by` in settings).
- **Paper only**: a good paper result does not prove a real result. If you ever go live, learn the rules first
  (for example the US pattern day trader rule for margin accounts under $25,000), and this is not financial advice.
- **Scheduler timing**: GitHub Actions can run late. If you need minute-level timing, run the bot on your own computer
  or a small always-on machine and let GitHub only build the site.
