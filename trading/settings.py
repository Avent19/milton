"""Settings for the stock bot. Same idea as the memecoin bot: every limit lives in one place and can be
overridden by data/bot_settings.json (edit it on GitHub). Numbers here are STARTING POINTS, not advice."""
import json
from pathlib import Path

DEFAULTS = {
    "enabled": True,
    "start_cash": 500.0,            # pretend money
    "sizing_capital": 500.0,        # bets are sized from this FIXED number, never from reported equity
    "compound_realized_pct": 0.0,
    "max_trade_usd": 25.0,          # biggest single bet
    "max_trade_pct": 8.0,
    "max_total_exposure_pct": 60.0,
    "max_stock_exposure_usd": 40.0,  # biggest amount in one stock
    "max_group_exposure_pct": 40.0,  # biggest share in one sector
    "daily_loss_limit_pct": 3.0,    # day trading: stop for the day after a small loss
    "max_drawdown_pct": 15.0,
    "abnormal_move_pct": 10.0,      # equity jumping this much between two checks = suspect data
    "half_spread_pct": 0.05, "slippage_pct": 0.05, "commission_usd": 0.0,
    "stop_loss_pct": 1.0, "take_profit_pct": 2.0, "close_by": "15:50",   # flat before the close (US Eastern time)
    # ---- added for the real paper trader. Starting points chosen when the trader was built; change them freely. ----
    "flatten_lead_min": 60,          # start closing everything this many minutes before the deadline (runs are 1 hour apart)
    "no_new_buys_after": "15:00",    # no new buys after this time (US Eastern)
    "max_new_buys_per_run": 2,
    "min_trade_usd": 5.0,            # a bet smaller than this is skipped
    "max_quote_age_s": 120,          # never buy on a price older than this
    "max_price_gap_pct": 0.5,        # a second source must agree within this much, or no buy
    "require_second_source": True,   # no buy unless a second, independent source confirms the price
    "min_price": 5.0,                # cheaper stocks are marked Avoid
    "min_avg_dollar_volume": 20000000.0,   # stocks that trade less than this per day (on average) are marked Avoid
    "practice_goal": 20,             # closed trades in practice mode before Milton starts using what he learned
    "learn_min_days": 15,            # a lesson needs evidence from at least this many different market days
    "proof_se": 3.5,                 # ...and an effect bigger than this many standard errors (16 factors are tested at
                                     # once and checked every day: 2 SE / 5 days gave an 86% chance of a false lesson)
    "explore_every": 5,              # in learning mode, every 5th trade still tries a different exit plan
    "max_observations_per_run": 10,  # stocks Milton watches "on paper" each run, to learn without trading
    # ---- sprints: one 2-hour trading window a day, chosen by Milton; learning the rest of the time ----
    "sprint_minutes": 120,           # how long a sprint lasts
    "check_every_min": 3,            # a check every 3 minutes during a sprint
    "stop_buying_before_end_min": 15,  # no new buys in the last 15 minutes of a sprint
    "review_every_min": 3,           # the after-close review replays the day at this step
    "review_top_n": 5,               # stocks recorded per replay step (best scores, never Avoid)
    "plan_focus_max": 5,             # at most this many focus stocks in the morning plan
    "live_publish_every_min": 15,    # during a sprint the website is republished this often (so it is up to 15 min behind)
    # ---- shadow tests (trading/shadow.py, trading/graduation.py): approved by the owner Dec 9 ----
    "shadow_random_seeds": 20,       # random-entry shadow E is run this many times a day; its average is the luck baseline
    "graduation_min_days": 30,       # a shadow needs this many market days before it can graduate
    "graduation_min_trades": 25,     # ...and this many closed trades
    "graduation_se": 2.0,            # ...and must beat Milton AND random entries by this many standard errors (then: owner approves)
}
RENAMED = {"max_token_exposure_usd": "max_stock_exposure_usd"}   # old names from the memecoin bot still work


def load():
    cfg = dict(DEFAULTS)
    try:
        over = json.loads(Path("data/bot_settings.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        over = {}
    if isinstance(over, dict):
        cfg.update({RENAMED.get(k, k): v for k, v in over.items()})
    return cfg
