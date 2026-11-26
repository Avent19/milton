"""Pretend fills for STOCKS. (The memecoin version modelled a liquidity pool; stocks need a different model.)

A real market order does not fill at the last price. It pays the spread, slips a little, and may pay a commission.
Keep these costs honest or the paper results will look far better than real trading would.
"""


def sim_buy(dollars, quote, cfg):
    """Spend `dollars` at the quoted price. Returns shares bought and the price actually paid."""
    cost_pct = cfg["half_spread_pct"] + cfg["slippage_pct"]
    fill = quote * (1 + cost_pct / 100)
    fee = cfg["commission_usd"]
    shares = max(0.0, (dollars - fee) / fill)
    return {"shares": shares, "fill_price": fill, "fee_usd": fee, "cost_pct": cost_pct}


def sim_sell(shares, quote, cfg):
    """Sell `shares` at the quoted price. Returns the cash received after spread, slippage and commission."""
    cost_pct = cfg["half_spread_pct"] + cfg["slippage_pct"]
    fill = quote * (1 - cost_pct / 100)
    fee = cfg["commission_usd"]
    return {"proceeds": max(0.0, shares * fill - fee), "fill_price": fill, "fee_usd": fee, "cost_pct": cost_pct}
