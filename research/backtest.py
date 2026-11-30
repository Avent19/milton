"""Run the swing-strategy backtest:   python -m research.backtest   (optional: --years 10)

Separate from live Milton: the live bot never imports this. Downloads ~10 years of daily prices for Milton's 33 stocks
and SPY (free, yfinance), runs Strategy A (buying the dip) and Strategy B (riding the winners), and compares both with
just holding SPY and with holding the same stocks equally. Same stocks for everyone: a stock that was not trading on
the first day of the test (e.g. Palantir, listed in 2020) is left out of the strategies AND the basket.
Prints the report and saves it (plus every trade) next to the price cache in data/backtest_cache/ (never committed).
"""
import argparse
import sys
from pathlib import Path

import pandas as pd

from datafeeds.market_data import UNIVERSE
from research import data, engine, report, strategies

WARMUP = 200          # days of history needed before the 200-day average exists
SPLIT = "2022-01-01"  # the report also shows results before and after this date


def common_universe(p, symbols, start):
    """Same stocks for everyone (chosen by the owner): a stock counts only if it had a price at the close of day
    `start` and at the open of the first trading day (start + 1). Returns (kept, left_out)."""
    kept, out = [], []
    for s in symbols:
        ok = s in p["close"] and pd.notna(p["close"][s].iloc[start]) and pd.notna(p["open"][s].iloc[start + 1])
        (kept if ok else out).append(s)
    return kept, out


def run_all(p, symbols, start, out_dir=data.CACHE):
    """Run both strategies and both benchmarks on the SAME stocks, write the report and trades, return everything."""
    kept, left_out = common_universe(p, symbols, start)
    q = {k: v[kept + ["SPY"]] for k, v in p.items()}
    results = {}
    for strat in (strategies.DipBuyer(), strategies.Momentum()):
        results[strat.name] = engine.run(q, strat, start=start, cash=10000.0)
    benchmarks = {"Buy & hold SPY": engine.buy_and_hold(q, ["SPY"], start=start),
                  "Equal-weight basket": engine.buy_and_hold(q, kept, start=start)}
    text = report.render(results, benchmarks, split=SPLIT, kept=kept, left_out=left_out)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "report.md").write_text(text, encoding="utf-8")
    for name, r in results.items():
        r["trades"].to_csv(out_dir / f"trades_{name.split(':')[0].strip()}.csv", index=False)
    return {"results": results, "benchmarks": benchmarks, "text": text, "kept": kept, "left_out": left_out}


def main(argv=None, load=None, out_dir=data.CACHE):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--years", type=int, default=10)
    args = ap.parse_args(argv)
    symbols = list(UNIVERSE) + ["SPY"]
    p = (load or data.load)(symbols, years=args.years)
    text = run_all(p, list(UNIVERSE), start=WARMUP, out_dir=out_dir)["text"]
    print(text)
    return text


if __name__ == "__main__":
    main()
    sys.exit(0)
