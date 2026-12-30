"""A fixed, repeatable scenario for the equivalence test (tests/test_equivalence.py).

Six market days of synthetic prices for 8 stocks + SPY, with synthetic headlines, run through Milton's real daily
routine: plan (with news, focus stocks and avoid lists) -> 2-hour sprint (a check every 3 minutes) -> evening review.
Settings are loosened (short practice phase, quick lessons) so that learning mode, vetoes and bonuses are exercised.

run(out_dir) runs it in an empty folder and returns everything Milton decided. The golden copy in tests/golden/ was
recorded from the code BEFORE the analyst refactor; the test requires the refactored code to reproduce it exactly.
"""
import json
import os
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from datafeeds import market_calendar as cal
from tests.fakes import FakeConfirm, FakeMarket, minute_bars

ET = ZoneInfo("America/New_York")
UNI = {f"S{i}": (f"Stock {i}", ["Tech", "Health", "Energy", "Finance"][i % 4]) for i in range(8)}
DAYS = 8


def _days(start, n):
    out, d = [], start
    while len(out) < n:
        if cal.session(d):
            out.append(d)
        d += timedelta(days=1)
    return out


def _write_news(day, rng):
    """A few synthetic headlines per day, published overnight (before the 7 a.m. plan)."""
    words = ["beats estimates", "raises guidance", "FDA approval", "misses estimates", "lawsuit filed", "new partnership",
             "analyst upgrade", "downgrade", "conference talk", "record sales"]
    from trading import news
    rows = []
    for i, sym in enumerate(UNI):
        for k in range(int(rng.integers(0, 4))):
            h = f"{sym} {words[int(rng.integers(0, len(words)))]}"
            t = datetime(day.year, day.month, day.day, 5, 10 * k + i, tzinfo=ET).astimezone(timezone.utc)
            rows.append({"id": f"{day}-{sym}-{k}", "symbol": sym, "published_utc": t.strftime("%Y-%m-%d %H:%M:%S"),
                         "headline": h, "source": "fake", "url": "", "tone": news.tone(h), "urgent": news.urgent(h),
                         "collected_utc": ""})
    path = Path("data/news") / f"{day:%Y-%m}.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    old = pd.read_csv(path) if path.exists() else pd.DataFrame()
    pd.concat([old, pd.DataFrame(rows)], ignore_index=True).to_csv(path, index=False)


def run(out_dir):
    from trading import paper_trader, planner, review, settings, shadow, sprint
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    old, old_start = os.getcwd(), shadow.START
    shadow.START = date.min                     # these days lie before the current shadow version began
    os.chdir(out_dir)
    try:
        Path("data").mkdir(exist_ok=True)
        rng = np.random.default_rng(2026)
        cfg = dict(settings.DEFAULTS, practice_goal=3, learn_min_days=2, proof_se=0.02, review_top_n=4, explore_every=3)
        price = {s: 40.0 + 9 * i for i, s in enumerate(list(UNI) + ["SPY"])}
        hist = {s: [] for s in price}
        intr = {s: [] for s in price}
        for day in _days(date(2026, 11, 30), DAYS):
            for s in price:
                drift = float(rng.choice([0.0009, 0.0005, -0.0004]))           # trending days make Strong setups
                closes = list(price[s] * np.cumprod(1 + rng.normal(drift, 0.0014, 390)))
                if rng.random() < 0.3:              # rise all morning (Milton buys), then a sharp 3% drop: stop losses
                    up = [closes[0] * (1 + 0.0009 * k) for k in range(100)]
                    drop = [up[-1] * (1 - 0.003 * k) for k in range(1, 11)]
                    closes = up + drop + [drop[-1]] * (390 - 110)
                vols = list(rng.uniform(1500, 6000, 390) * rng.uniform(0.5, 2.6))
                intr[s] = (intr[s] + [minute_bars(day, [round(c, 4) for c in closes], volume=vols)])[-5:]
                hist[s].append((day, closes[-1], sum(vols)))
                price[s] = closes[-1]
            daily = {s: pd.DataFrame({k: [c for _, c, _ in hist[s]] for k in ("open", "high", "low", "close")}
                                     | {"volume": [v for _, _, v in hist[s]]},
                                     index=pd.DatetimeIndex([pd.Timestamp(d) for d, _, _ in hist[s]])) for s in price}
            mk = FakeMarket({s: pd.concat(intr[s]) for s in price}, daily)
            _write_news(day, rng)
            at = lambda hh, mm: datetime(day.year, day.month, day.day, hh, mm, tzinfo=ET).astimezone(timezone.utc)
            plan = planner.run(at(7, 2), cfg=cfg, universe=UNI, news_ok=True)
            start, end = sprint.bounds(plan["window"], day, cfg)
            focus = [f["symbol"] for f in plan["focus"]]
            news_in = plan["news"] if plan["news_ok"] else None
            t = start
            while t <= end:
                paper_trader.run(t, fetch=mk, confirm=FakeConfirm(), universe=UNI, cfg=cfg, window=(start, end),
                                 flatten=t >= end, observe=False, news=news_in, focus=focus)
                t += timedelta(minutes=3)
            review.run(at(16, 30), fetch=mk, universe=UNI, cfg=cfg)
        return snapshot(Path("data"))
    finally:
        shadow.START = old_start
        os.chdir(old)


def snapshot(data):
    """Everything Milton decided, in a form that can be compared exactly (numbers rounded to 9 decimals)."""
    rnd = lambda df: df.round(9) if len(df) else df
    trades = rnd(pd.read_csv(data / "milton_trades.csv"))
    ledger = rnd(pd.read_csv(data / "milton_ledger.csv"))
    journal = pd.read_csv(data / "journal.csv")
    obs = pd.concat([pd.read_csv(p) for p in sorted((data / "observations").glob("*.csv"))], ignore_index=True)
    plans = {p.name: json.loads(p.read_text()) for p in sorted((data / "plans").glob("*.json"))}
    return {
        "trades": trades.to_dict("records"),
        "ledger": ledger.to_dict("records"),
        "journal": journal[["ts", "kind", "symbol", "text"]].fillna("").astype(str).to_dict("records"),
        "plans": {k: {f: v[f] for f in ("window", "rule", "focus", "avoid", "why")} for k, v in plans.items()},
        "observations": {"rows": int(len(obs)),
                         "sums": {c: round(float(pd.to_numeric(obs[c], errors="coerce").sum()), 6)
                                  for c in sorted(obs.columns) if c.startswith(("r_", "f_"))},
                         "symbols": obs["symbol"].value_counts().sort_index().to_dict()},
    }
