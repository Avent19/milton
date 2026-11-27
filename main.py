"""One run of Milton's paper trader (pretend money only). The GitHub workflow calls this about every 30 minutes
while the market is open. Everything it does is written to data/ and shown on the private website.

If anything crashes, the full error is printed (you can read it in the GitHub Actions log) and an alert is written to
the journal so it shows on the site. The run then ends normally, so the website still gets rebuilt."""
import sys
import traceback
from datetime import datetime, timezone


def main():
    from trading import paper_trader
    now = datetime.now(timezone.utc)
    try:
        res = paper_trader.run(now)
        print("Milton:", res)
    except Exception as e:
        traceback.print_exc()
        try:
            import pandas as pd
            from pathlib import Path
            from core.io import write_csv
            from trading.paper_trader import JOURNAL_COLS, _read
            j = _read(Path("data/journal.csv"), JOURNAL_COLS)
            row = {"ts": now.strftime("%Y-%m-%d %H:%M:%S"), "kind": "alert", "symbol": "",
                   "text": f"Milton's run crashed ({type(e).__name__}: {str(e)[:150]}). See the GitHub Actions log.",
                   "extra": "", "sub": ""}
            write_csv(pd.concat([j, pd.DataFrame([row])], ignore_index=True), Path("data/journal.csv"))
        except Exception:
            traceback.print_exc()
    return 0


if __name__ == "__main__":
    sys.exit(main())
