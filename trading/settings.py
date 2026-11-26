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
    "max_token_exposure_usd": 40.0,  # (name kept from the memecoin bot) = biggest amount in one stock
    "max_group_exposure_pct": 40.0,  # biggest share in one sector
    "daily_loss_limit_pct": 3.0,    # day trading: stop for the day after a small loss
    "max_drawdown_pct": 15.0,
    "abnormal_move_pct": 10.0,      # equity jumping this much between two checks = suspect data
    "half_spread_pct": 0.05, "slippage_pct": 0.05, "commission_usd": 0.0,
    "stop_loss_pct": 1.0, "take_profit_pct": 2.0, "close_by": "15:50",   # flat before the close (US Eastern time)
}


def load():
    cfg = dict(DEFAULTS)
    try:
        cfg.update(json.loads(Path("data/bot_settings.json").read_text(encoding="utf-8")))
    except (OSError, ValueError):
        pass
    return cfg
