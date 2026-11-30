"""Run the swing-strategy backtest:   python -m research.backtest   (optional: --years 10)

Separate from live Milton: the live bot never imports this. Downloads ~10 years of daily prices for Milton's 33 stocks
and SPY (free, yfinance), runs Strategy A (buying the dip) and Strategy B (riding the winners), and compares both with
just holding SPY and with holding all 33 stocks equally. Prints the report and saves it (plus every trade) next to the
price cache in data/backtest_cache/ (never committed).
"""
import argparse
import sys
from pathlib import Path

from datafeeds.market_data import UNIVERSE
from research import data, engine, report, strategies

WARMUP = 200          # days of history needed before the 200-day average exists
SPLIT = "2022-01-01"  # the report also shows results before and after this date


def main(argv=None, load=None, out_dir=data.CACHE):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--years", type=int, default=10)
    args = ap.parse_args(argv)
    symbols = list(UNIVERSE) + ["SPY"]
    p = (load or data.load)(symbols, years=args.years)
    start = WARMUP
    results = {}
    for strat in (strategies.DipBuyer(), strategies.Momentum()):
        results[strat.name] = engine.run(p, strat, start=start, cash=10000.0)
    benchmarks = {"Buy & hold SPY": engine.buy_and_hold(p, ["SPY"], start=start),
                  "Equal-weight 33": engine.buy_and_hold(p, list(UNIVERSE), start=start)}
    text = report.render(results, benchmarks, split=SPLIT)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "report.md").write_text(text, encoding="utf-8")
    for name, r in results.items():
        r["trades"].to_csv(out_dir / f"trades_{name.split(':')[0].strip()}.csv", index=False)
    print(text)
    return text


if __name__ == "__main__":
    main()
    sys.exit(0)
