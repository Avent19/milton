"""Numbers and the plain-English report for the backtest."""
import pandas as pd

WARNINGS = """## Read this before trusting any number above
- **Survivorship bias (big here):** the 33 stocks were chosen in 2026, partly because they did well (NVIDIA, AMD,
  Palantir, Eli Lilly...). Any strategy that picks from this list looks better than it would have in real time.
  That is why "Equal-weight basket" is shown: a strategy that does not beat simply holding the same stocks has no
  edge; the list did the work. Stocks that were not trading on the first day are left out for everyone.
- **One fixed set of rules, tested once.** Tweaking the rules after seeing these results and re-running until something
  looks good finds luck, not skill. A real edge should show up in BOTH halves of the period.
- **Costs:** 0.05% half-spread + 0.05% slippage on every buy and every sell (0.20% a round trip), no commission.
  No taxes. Prices are adjusted for dividends and splits, for SPY too.
- **Daily data:** stops assume a fill exactly at the stop (or the open, if the stock opened below it). In a fast crash
  real fills can be worse.
- **Paper results are not real results.** This is research, not financial advice.
"""


def metrics(eq):
    eq = eq.dropna()
    total = eq.iloc[-1] / eq.iloc[0] - 1
    years = (eq.index[-1] - eq.index[0]).days / 365.25
    dd = (eq / eq.cummax() - 1).min()
    by_year, prev = {}, eq.iloc[0]
    for y, g in eq.groupby(eq.index.year):
        by_year[int(y)] = (g.iloc[-1] / prev - 1) * 100
        prev = g.iloc[-1]
    return {"total_pct": total * 100, "cagr_pct": ((1 + total) ** (1 / years) - 1) * 100 if years > 0 else 0.0,
            "max_drawdown_pct": dd * 100, "years": by_year}


def trade_stats(trades):
    if trades is None or not len(trades):
        return {"trades": 0, "win_rate_pct": None, "avg_trade_pct": None}
    r = trades["return_pct"]
    return {"trades": int(len(r)), "win_rate_pct": float((r > 0).mean() * 100), "avg_trade_pct": float(r.mean())}


def _pct(x, d=1):
    return "-" if x is None else f"{x:+.{d}f}%"


def render(results, benchmarks, split="2022-01-01", kept=None, left_out=None):
    """results: {name: {"equity", "trades", "invested"}}; benchmarks: {name: equity}. Returns Markdown text.
    `kept` / `left_out`: the stocks every contender could use, and the ones left out (not trading on day one)."""
    rows = {**{n: (r["equity"], r["trades"], r["invested"]) for n, r in results.items()},
            **{n: (e, None, None) for n, e in benchmarks.items()}}
    any_eq = next(iter(rows.values()))[0]
    lines = [f"# Swing-strategy backtest: {any_eq.index[0]:%Y-%m-%d} to {any_eq.index[-1]:%Y-%m-%d}", "",
             "Daily bars, decisions at the close, trades at the NEXT day's open. Start: $10,000 each.", "",
             (f"**Same stocks for everyone:** {len(kept)} stocks, used by both strategies and the equal-weight basket. "
              if kept is not None else "")
             + (f"**Left out** (not trading on the first day of the test, so no contender may use them): "
                f"{', '.join(left_out)}." if left_out else
                "Nothing left out: every stock had a price on the first day of the test." if kept is not None else ""),
             "",
             "| | Total | Per year (CAGR) | Worst drop | Trades | Win rate | Avg trade (after costs) | Time invested |",
             "|---|---|---|---|---|---|---|---|"]
    mets = {}
    for name, (eq, tr, inv) in rows.items():
        m, t = metrics(eq), trade_stats(tr)
        mets[name] = m
        n_trades = str(t["trades"]) if tr is not None else "-"
        win = "-" if t["win_rate_pct"] is None else f"{t['win_rate_pct']:.0f}%"
        invested = "100%" if inv is None else f"{inv.mean() * 100:.0f}%"
        lines.append(f"| {name} | {_pct(m['total_pct'], 0)} | {_pct(m['cagr_pct'])} | {m['max_drawdown_pct']:.1f}% | "
                     f"{n_trades} | {win} | {_pct(t['avg_trade_pct'], 2)} | {invested} |")
    years = sorted({y for m in mets.values() for y in m["years"]})
    lines += ["", "## Year by year", "", "| | " + " | ".join(str(y) for y in years) + " |",
              "|---|" + "---|" * len(years)]
    for name, m in mets.items():
        lines.append(f"| {name} | " + " | ".join(_pct(m["years"].get(y), 0) for y in years) + " |")
    cut = pd.Timestamp(split)
    lines += ["", "## The two halves (a real edge should show up in both)", "",
              f"| | Before {cut:%Y} (per year) | {cut:%Y} onward (per year) |", "|---|---|---|"]
    halves = {}
    for name, (eq, _, _) in rows.items():
        a, b = eq[eq.index < cut], eq[eq.index >= cut]
        ha = metrics(a)["cagr_pct"] if len(a) > 20 else None
        hb = metrics(pd.concat([a.iloc[-1:], b]) if len(a) else b)["cagr_pct"] if len(b) > 20 else None
        halves[name] = (ha, hb)
        lines.append(f"| {name} | {_pct(ha)} | {_pct(hb)} |")
    lines += ["", "## Plain-English verdict", ""]
    spy, basket = mets.get("Buy & hold SPY"), mets.get("Equal-weight basket")
    for name in results:
        m = mets[name]
        bits = []
        if spy:
            bits.append(f"{'beat' if m['cagr_pct'] > spy['cagr_pct'] else 'did NOT beat'} just holding SPY "
                        f"({_pct(m['cagr_pct'])} vs {_pct(spy['cagr_pct'])} a year)")
            bits.append(f"its worst drop was {m['max_drawdown_pct']:.0f}% vs SPY's {spy['max_drawdown_pct']:.0f}%")
        if basket:
            bits.append(f"{'beat' if m['cagr_pct'] > basket['cagr_pct'] else 'did NOT beat'} simply holding the same "
                        f"stocks ({_pct(basket['cagr_pct'])} a year)")
        if spy and name in halves and None not in halves[name] and None not in halves["Buy & hold SPY"]:
            both = all(halves[name][k] > halves["Buy & hold SPY"][k] for k in (0, 1))
            bits.append("ahead of SPY in BOTH halves" if both else "NOT ahead of SPY in both halves")
        lines.append(f"- **{name}** " + "; ".join(bits) + ".")
    lines += ["", WARNINGS]
    return "\n".join(lines)
