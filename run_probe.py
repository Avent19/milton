"""Called by the GitHub workflow.

    python run_probe.py --check    answers "is the US stock market open right now?" (open=...) and "may the paper trader
                                   run?" (trade=..., which lasts until 45 minutes after the close). Cheap, no packages.
    python run_probe.py            takes one measurement run IF the market is open, and does nothing otherwise

Results are appended to data/quote_age_log.csv. API keys come from environment variables (GitHub secrets).
"""
import sys
from datetime import datetime, timezone
from pathlib import Path

from datafeeds import probe

LOG = Path("data/quote_age_log.csv")


def _write_output(path, key, value):
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write(f"{key}={value}\n")


def check(now, output_path):
    from datafeeds import market_calendar
    ok, why = market_calendar.probe_window(now)
    print(("OPEN: " if ok else "CLOSED: ") + why)
    _write_output(output_path, "open", "true" if ok else "false")
    trade, why2 = market_calendar.trade_window(now)
    print(("TRADE: " if trade else "NO TRADE: ") + why2)
    _write_output(output_path, "trade", "true" if trade else "false")
    # Measuring the data sources takes ~2 minutes, so it runs only on the :07 run each hour (free minutes are shared
    # with other private repositories). Milton does not need the probe to trade.
    _write_output(output_path, "probe", "true" if ok and now.minute < 30 else "false")
    return ok


def measure(now, log_path, sources=None, symbols=None, rounds=None, **kw):
    ran, why = probe.run_if_open(now, sources if sources is not None else probe.default_sources(),
                                 symbols or probe.SYMBOLS, rounds or probe.ROUNDS, probe.EVERY_S, log_path, **kw)
    print(("RAN: " if ran else "SKIPPED: ") + why)
    return ran


def main(argv):
    import os
    now = datetime.now(timezone.utc)
    if "--check" in argv:
        check(now, os.environ.get("GITHUB_OUTPUT"))
    else:
        measure(now, LOG)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
