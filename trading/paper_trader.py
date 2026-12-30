"""Milton's paper trader: one run = scan, manage open positions, maybe buy, observe, learn. Pretend money only.

Files it writes (all under data/, saved to GitHub by cloud_save.sh):
  milton_ledger.csv   every pretend dollar and share (append-only)     milton_trades.csv  one row per trade
  equity_log.csv      account value after every run                    journal.csv        what he did and why
  watchlist.csv       the latest scan                                  observations/YYYY-MM.csv  what he watched
"""
import json
from datetime import timedelta
from pathlib import Path

import pandas as pd

from core.io import write_csv
from datafeeds import market_data
from analyst import fact_sheet
from strategy import decision_weigher as weigher
from trading import brain, charts, clock, execution, ledger, quotes, risk, scanner, settings, sprint, whynot

DATA = Path("data")
TRADE_COLS = ["id", "symbol", "sector", "status", "mode", "plan_key", "plan", "tp", "sl", "limit_min", "why_plan",
              "opened_at", "quote", "quote_source2", "quote2", "entry_fill", "qty", "qty_open", "stake", "spy_entry",
              "flags", "closed_at", "exit_level", "exit_fill", "proceeds", "reason", "return_pct", "spy_exit",
              "spy_return_pct", "held_min", "lesson"]
JOURNAL_COLS = ["ts", "kind", "symbol", "text", "extra", "sub"]
EQUITY_COLS = ["ts", "cash", "market_value", "equity", "realized", "unrealized", "open_positions", "mode", "halted", "spy"]


def _read(path, cols):
    try:
        df = pd.read_csv(path)
    except (OSError, ValueError, pd.errors.EmptyDataError):
        return pd.DataFrame(columns=cols)
    for c in cols:
        if c not in df:
            df[c] = None
    return df[cols]


def _obs_path(day):
    return DATA / "observations" / f"{day:%Y-%m}.csv"


class Run:
    def __init__(self, now, cfg, fetch, confirm, universe, window=None, flatten=False, observe=True, news=None, focus=None,
                 exits_only=False):
        self.now, self.cfg, self.fetch, self.confirm, self.universe = now, cfg, fetch, confirm, universe
        self.window, self.flatten, self.observe, self.news, self.focus = window, flatten, observe, news, focus
        self.exits_only = exits_only     # True: only close what must be closed (no buys, no sprint record)
        self.trades = _read(DATA / "milton_trades.csv", TRADE_COLS).astype(object)   # mixed text and numbers
        self.journal_rows = []
        old = _read(DATA / "journal.csv", JOURNAL_COLS)
        self.last_text = str(old["text"].iloc[-1]) if len(old) else None      # the journal's last line before this run
        self.bought = []
        self.blocks = {}                 # symbol -> what stopped the buy at buying time (for "why no trade")
        self.confirms = {}               # symbol -> second-price check result this run (saved for the shadow replay)

    # ---------- small helpers ----------
    def say(self, kind, text, symbol="", extra="", sub=""):
        self.journal_rows.append({"ts": clock.utc_text(self.now), "kind": kind, "symbol": symbol, "text": text,
                                  "extra": extra, "sub": sub})

    def open_trades(self):
        return self.trades[self.trades["status"] == "open"]

    def closed_count(self):
        return int((self.trades["status"] == "closed").sum())

    def last_price(self, sym, at=None):
        """(price, age in seconds) of the newest bar that had started BEFORE `at` (default: now), the same rule as the
        scanner: a bar opening exactly at `at` is not used. The age is measured from the bar's START (cautious)."""
        at = at or self.now
        b = self.md["bars"].get(sym)
        b = b[b.index < at] if b is not None else None
        if b is None or not len(b):
            return None, None
        return float(b["close"].iloc[-1]), (self.now - b.index[-1]).total_seconds()

    def can_buy(self):
        """(allowed, reason). In a sprint: only inside the window and not in its last minutes."""
        if self.window is None:
            return clock.can_buy(self.now, self.cfg)
        if self.flatten:
            return False, "the sprint is ending"
        s = clock.session(self.now)
        if s is None:
            return False, "the market is closed today"
        start, end = self.window
        stop = timedelta(minutes=float(self.cfg["stop_buying_before_end_min"]))
        dl = clock.deadline(self.now, self.cfg)
        if self.now < max(start, s[0] + clock.AFTER_OPEN):
            return False, "the sprint has not started"
        if self.now >= min(end, dl) - stop:
            return False, "no new buys in the last minutes of the sprint"
        return True, ""

    def block(self, sym, reason):
        self.blocks.setdefault(sym, []).append(reason)

    def explain(self, rows, halted, why, buy_ok, buy_why):
        """Sprint only: tally what stopped each tracked stock this check; at the final check, journal the summary."""
        held = set(self.open_trades()["symbol"])
        for r in rows:
            if r["bucket"] == "STRONGER" and r["symbol"] not in held and r["symbol"] not in self.bought \
                    and not self.blocks.get(r["symbol"]):
                if halted:
                    self.block(r["symbol"], f"circuit breaker: {why}")
                elif not buy_ok:
                    self.block(r["symbol"], f"no new buys right now ({buy_why})")
                else:
                    self.block(r["symbol"], "Strong setup, but not bought this check (others ranked higher)")
        bought_today = held | set(self.bought) | set(
            self.trades[self.trades["opened_at"].astype(str) >= clock.utc_text(self.window[0])]["symbol"])
        key = sprint.window_of(self.window[0], self.cfg)
        label = sprint.LABELS.get(key, "sprint")
        state = whynot.record(clock.market_date(self.now), self.now, label, rows, set(self.focus or []), bought_today,
                              self.blocks)
        if self.flatten:
            self.say("system", whynot.summary(state))

    def market_open_now(self):
        s = clock.session(self.now)
        return s is not None and s[0] <= self.now < s[1]

    def unsold(self):
        """Positions still open that COULD be sold right now (after the bell they wait for the next open)."""
        return len(self.open_trades()) if self.market_open_now() else 0

    # ---------- the run ----------
    def go(self):
        cfg, now = self.cfg, self.now
        if not cfg.get("enabled", True):
            return {"status": "disabled"}
        if clock.session(now) is None and self.open_trades().empty:
            return {"status": "closed"}
        if ledger.read().empty:
            ledger.add("deposit", float(cfg["start_cash"]), note="practice account opened", ts=clock.utc_text(now))
            self.say("system", f"Milton opened a practice account with ${cfg['start_cash']:,.0f} of pretend money.")
        self.repair()
        symbols = sorted(set(self.universe) | {market_data.MARKET} | set(self.open_trades()["symbol"]))
        try:
            self.md = self.fetch(symbols, now)
        except Exception as e:
            self.say("alert", f"Milton could not download prices ({type(e).__name__}: {str(e)[:120]}). No trades this run; "
                              "open positions are kept and checked next run.")
            self.save()
            return {"status": "no_data", "mode": brain.mode(self.closed_count(), cfg), "bought": [], "unsold": self.unsold()}

        rows = fact_sheet.build(self.md, now, cfg, self.universe, news=self.news)   # the analyst's fact sheets
        write_csv(scanner.watchlist_frame(rows, now), DATA / "watchlist.csv")
        obs = self.load_obs()
        stats = brain.factor_stats(obs, cfg)
        self.manage_exits(stats)
        equity = self.value()
        halted, why = self.check_breaker(equity)
        mode = brain.mode(self.closed_count(), cfg)
        buy_ok, buy_why = self.can_buy()
        if halted:
            self.say_once("alert", f"No new buys: {why}.")
        elif buy_ok and not self.exits_only:
            self.buy(rows, brain.buying_stats(obs, cfg), brain.plan_stats(obs, cfg), mode)
        if self.window is not None and not self.exits_only:
            self.explain(rows, halted, why, buy_ok, buy_why)
            record_sheets(now, rows, self.confirms, self.flatten)
        if self.observe:                                     # sprints skip this: the after-close review observes
            if buy_ok:
                obs = pd.concat([obs, pd.DataFrame(brain.observe(rows, now, cfg))], ignore_index=True)
            obs = brain.resolve(obs, self.md["bars"], now, cfg)
            self.save_obs(obs)
        self.log_equity(self.value(), mode, halted)          # after the buys, so the log matches what is really held
        self.save()
        try:                                                 # candlestick chart files for the Results page
            charts.write_all(self.trades, self.md["bars"], now)
        except Exception as e:                               # a chart problem must never stop trading
            print(f"chart files not written: {type(e).__name__}: {e}")
        return {"status": "ran", "mode": mode, "bought": self.bought, "halted": halted, "buy_window": buy_why or "open",
                "unsold": self.unsold()}

    # ---------- crash repair ----------
    def repair(self):
        """The ledger is written first, the trade list right after it. If a run dies between the two, the ledger knows
        about a buy or a sale that the trade list does not. The ledger is the truth: put the trade back, or mark it
        sold. Without this the next check would sell the same shares twice, or never manage the position."""
        led = ledger.read()
        led = led[led["trade_id"] != ""]
        known, fixed = {ledger.tid(x) for x in self.trades["id"]}, []
        for _, b in led[(led["kind"] == "buy") & ~led["trade_id"].isin(known)].iterrows():
            p = next((x for x in brain._plans(self.cfg) if x["name"] == b["note"]), brain._plans(self.cfg)[2])
            row = {c: None for c in TRADE_COLS}
            row.update({"id": int(b["trade_id"]), "symbol": b["symbol"], "status": "open", "flags": "{}", "proceeds": 0.0,
                        "sector": (self.universe.get(b["symbol"]) or ("", "Other"))[1],
                        "mode": brain.mode(self.closed_count(), self.cfg), "plan_key": p["key"], "plan": p["name"],
                        "tp": p["tp"], "sl": p["sl"], "limit_min": p["limit_min"], "opened_at": b["ts"],
                        "why_plan": "restored from the ledger after an interrupted run", "quote": b["price"],
                        "entry_fill": b["price"], "qty": b["share_delta"], "qty_open": b["share_delta"],
                        "stake": -float(b["cash_delta"])})
            self.trades = pd.concat([self.trades, pd.DataFrame([row]).astype(object)], ignore_index=True)
            fixed.append(f"the purchase of {b['symbol']} (trade {b['trade_id']})")
        for i, t in self.open_trades().iterrows():
            sub = led[led["trade_id"] == ledger.tid(t["id"])]
            sells = sub[sub["kind"] == "sell"]
            if sells.empty or abs(float(sub["share_delta"].sum())) > 1e-6 * float(t["qty"]):
                continue
            s, got = sells.iloc[-1], float(sells["cash_delta"].sum())
            held = max(0, int((pd.Timestamp(s["ts"]) - pd.Timestamp(t["opened_at"])).total_seconds() // 60))
            self.trades.loc[i, ["status", "closed_at", "exit_level", "exit_fill", "proceeds", "reason", "return_pct",
                                "held_min", "lesson", "qty_open"]] = [
                "closed", s["ts"], s["price"], s["price"], got, s["note"], round((got / float(t["stake"]) - 1) * 100, 4),
                held, "Restored from the ledger after an interrupted run.", 0.0]
            fixed.append(f"the sale of {t['symbol']} (trade {ledger.tid(t['id'])})")
        if fixed:
            self.say("alert", "An earlier run was interrupted while saving. Milton repaired his trade list from the ledger: "
                              + "; ".join(fixed) + ".")
            self.save()

    # ---------- exits ----------
    def manage_exits(self, stats):
        cfg, now = self.cfg, self.now
        today = clock.market_date(now)
        for i, t in self.open_trades().iterrows():
            opened = pd.Timestamp(t["opened_at"], tz="UTC").to_pydatetime()
            p = {"key": t["plan_key"], "name": t["plan"], "tp": float(t["tp"]), "sl": float(t["sl"]),
                 "limit_min": None if pd.isna(t["limit_min"]) else float(t["limit_min"])}
            dl = clock.deadline(opened, cfg) or opened
            ex = brain.simulate_exit(self.md["bars"].get(t["symbol"]), opened, float(t["entry_fill"]), p, dl, now, resting_only=True)
            if ex:
                self.close(i, ex["price"], ex["time"], ex["reason"], stats)
                continue
            price, age = self.last_price(t["symbol"])
            reason = None
            if clock.market_date(opened) < today:
                reason = "held overnight (a run was missed), closed at the first chance"
            elif p["limit_min"] is not None and now >= opened + timedelta(minutes=p["limit_min"]):
                reason = "time limit"
            elif self.window is not None and (self.flatten or now >= self.window[1]):
                reason = "end of the sprint"
            elif clock.must_flatten(now, cfg) and (self.window is None or now >= clock.deadline(now, cfg)):
                reason = "closed before the bell"
            if reason is None:
                continue
            if not self.market_open_now():
                # A sale after the bell at the last trading price could not really happen. Keep the position and sell
                # it at the next open (stops and targets stay active, and a gap is filled at the worse price).
                self.say("alert", f"Could not sell {t['symbol']} ({reason}): the market had already closed when this run "
                                  "started (GitHub started it late). It will be sold at the next open.", t["symbol"])
                continue
            if price is None:
                self.say("alert", f"Wanted to sell {t['symbol']} ({reason}) but there is no price. Will try again next run.",
                         t["symbol"])
                continue
            note = "" if age <= cfg["max_quote_age_s"] else f" (price was {age:.0f} s old)"
            self.close(i, price, now, reason + note, stats)

    def close(self, i, level, when, reason, stats):
        t = self.trades.loc[i]
        sell = execution.sim_sell(float(t["qty_open"]), level, self.cfg)
        ledger.add("sell", sell["proceeds"], -float(t["qty_open"]), trade_id=t["id"], symbol=t["symbol"], price=sell["fill_price"],
                   fee_usd=sell["fee_usd"], impact_pct=sell["cost_pct"], note=reason, ts=clock.utc_text(self.now))
        ret = (sell["proceeds"] / float(t["stake"]) - 1) * 100
        spy_now, _ = self.last_price(market_data.MARKET, at=pd.Timestamp(when).to_pydatetime())   # same minutes as the trade
        spy_ret = (spy_now / float(t["spy_entry"]) - 1) * 100 if spy_now and pd.notna(t["spy_entry"]) and t["spy_entry"] else None
        opened = pd.Timestamp(t["opened_at"], tz="UTC")
        held = max(0, int((pd.Timestamp(when) - opened).total_seconds() // 60))
        info = {"symbol": t["symbol"], "plan": t["plan"], "reason": reason, "return_pct": ret, "held_min": held,
                "flags": json.loads(t["flags"]) if isinstance(t["flags"], str) else {}, "spy_return_pct": spy_ret}
        text = brain.lesson(info, stats, self.closed_count() + 1, self.cfg)
        self.trades.loc[i, ["status", "closed_at", "exit_level", "exit_fill", "proceeds", "reason", "return_pct", "spy_exit",
                            "spy_return_pct", "held_min", "lesson", "qty_open"]] = [
            "closed", clock.utc_text(pd.Timestamp(when).to_pydatetime()), level, sell["fill_price"], sell["proceeds"], reason,
            round(ret, 4), spy_now, None if spy_ret is None else round(spy_ret, 4), held, text, 0.0]
        self.say("sell", reason, t["symbol"], round(ret, 2), "Lesson saved: " + text)
        self.save()                       # at once, so a crash later in this run cannot make him sell it again

    # ---------- money ----------
    def value(self):
        cash = float(ledger.read()["cash_after"].iloc[-1])
        mv = unreal = 0.0
        for _, t in self.open_trades().iterrows():
            price, _ = self.last_price(t["symbol"])
            price = price if price is not None else float(t["entry_fill"])      # no price: value at cost, never guess up
            v = float(t["qty_open"]) * price
            mv += v
            unreal += v - float(t["stake"])
        closed = self.trades[self.trades["status"] == "closed"]
        realized = float((pd.to_numeric(closed["proceeds"]) - pd.to_numeric(closed["stake"])).sum()) if len(closed) else 0.0
        return {"cash": cash, "market_value": mv, "equity": cash + mv, "realized": realized, "unrealized": unreal}

    def check_breaker(self, equity):
        rec = ledger.reconcile(self.trades.rename(columns={}).fillna({"proceeds": 0.0}))
        self.reconcile_ok = rec["ok"]
        if not rec["ok"]:
            self.say("alert", "The books do not balance: " + "; ".join(rec["problems"][:3]))
        log = _read(DATA / "equity_log.csv", EQUITY_COLS)
        self.base = risk.sizing_base(self.cfg, equity["equity"], equity["realized"], rec["ok"])
        return risk.check_breaker(self.cfg, equity["equity"], log if len(log) else None, rec["ok"], self.base, now=self.now)

    def say_once(self, kind, text):
        if self.last_text != text:
            self.say(kind, text)

    # ---------- buys ----------
    def buy(self, rows, stats, plan_summary, mode):
        cfg = self.cfg
        held = set(self.open_trades()["symbol"])
        cands = weigher.candidates(rows, weigher.MILTON, held, self.focus, stats, cfg)   # the weigher decides from the sheets
        for r in cands:
            if len(self.bought) >= int(cfg["max_new_buys_per_run"]):
                break
            sym, f = r["symbol"], r["f"]
            bad = brain.veto(r["flags"], stats, mode, cfg)
            if bad:
                self.block(sym, "learned: " + ", ".join(scanner.FACTORS[k].lower() for k in bad) + " hurts")
                self.say("alert", f"Skipped {sym}: what Milton has learned says {', '.join(scanner.FACTORS[k].lower() for k in bad)} hurts.", sym)
                continue
            if f["quote_age_s"] > cfg["max_quote_age_s"]:
                self.block(sym, "price too old")
                continue
            open_df = self.open_trades()[["symbol", "sector", "stake", "qty", "qty_open"]]
            cash = float(ledger.read()["cash_after"].iloc[-1])
            size, cut = risk.allowed_size(float(cfg["max_trade_usd"]), sym, r["sector"], open_df, cash, 0.0, self.base, cfg)
            if size < float(cfg["min_trade_usd"]):
                self.block(sym, f"risk limit: {cut or 'size too small'}")
                if cut in ("single stock limit", "same-sector limit"):
                    continue                                 # only THIS stock or sector is full: try the next one
                self.say_once("alert", f"No room for new trades ({cut or 'size too small'}).")
                break
            src2, p2, age2 = None, None, None
            if cfg.get("require_second_source", True):
                try:
                    src2, p2, age2 = self.confirm(sym, f["price"])
                except Exception as e:
                    self.confirms[sym] = {"ok": False, "why": "second price not confirmed"}
                    self.say("alert", f"Skipped {sym}: could not confirm the price with a second source ({str(e)[:100]}).", sym)
                    self.block(sym, "second price not confirmed")
                    continue
                if age2 is None or age2 > cfg["max_quote_age_s"]:
                    self.confirms[sym] = {"ok": False, "why": "second price too old"}
                    old = "has no timestamp" if age2 is None else f"was {age2:.0f} s old"
                    self.say("alert", f"Skipped {sym}: the second price ({src2}) {old}, too old to confirm. "
                                      "No trade on an unconfirmed price.", sym)
                    self.block(sym, "second price too old")
                    continue
                gap = quotes.gap_pct(f["price"], p2)
                self.confirms[sym] = {"ok": gap <= cfg["max_price_gap_pct"], "p2": p2, "why": "the two prices disagree"}
                if gap > cfg["max_price_gap_pct"]:
                    self.say("alert", f"Skipped {sym}: the price sources disagree by {gap:.2f}% "
                                      f"(yfinance ${f['price']:,.2f}, {src2} ${p2:,.2f}). No trade on conflicting data.", sym)
                    self.block(sym, "the two prices disagree")
                    continue
            p, why = weigher.exit_rules(len(self.trades), self.closed_count(), plan_summary, cfg)
            # Cautious: pay the WORSE (higher) of the two confirmed prices, never the friendlier one.
            b = execution.sim_buy(size, max(f["price"], p2) if p2 else f["price"], cfg)
            tid = int(pd.to_numeric(self.trades["id"]).max()) + 1 if len(self.trades) else 1
            ledger.add("buy", -size, b["shares"], trade_id=tid, symbol=sym, price=b["fill_price"], fee_usd=b["fee_usd"],
                       impact_pct=b["cost_pct"], note=p["name"], ts=clock.utc_text(self.now))
            row = {c: None for c in TRADE_COLS}
            row.update({"id": tid, "symbol": sym, "sector": r["sector"], "status": "open", "mode": mode, "plan_key": p["key"],
                        "plan": p["name"], "tp": p["tp"], "sl": p["sl"], "limit_min": p["limit_min"], "why_plan": why,
                        "opened_at": clock.utc_text(self.now), "quote": f["price"], "quote_source2": src2, "quote2": p2,
                        "entry_fill": b["fill_price"], "qty": b["shares"], "qty_open": b["shares"], "stake": size,
                        "spy_entry": r.get("spy_price"), "flags": json.dumps(r["flags"]), "proceeds": 0.0})
            self.trades = pd.concat([self.trades, pd.DataFrame([row]).astype(object)], ignore_index=True)
            self.bought.append(sym)
            self.say("buy", f"bought ${size:,.2f} at ${b['fill_price']:,.2f}", sym, p["name"],
                     f"{'Practice' if mode == 'practice' else 'Learning'} trade; exit plan: {why}. "
                     f"yfinance price at most {f['quote_age_s']:.0f} s old"
                     + (f", confirmed by {src2} ({age2:.0f} s old) within {quotes.gap_pct(f['price'], p2):.2f}%." if src2 else "."))
            self.save()                   # at once, so a crash later in this run cannot lose the position

    # ---------- files ----------
    def load_obs(self):
        """Every month of observations, exactly like the planner and the website use (they must never disagree)."""
        files = sorted((DATA / "observations").glob("*.csv")) if (DATA / "observations").exists() else []
        return pd.concat([pd.read_csv(p) for p in files], ignore_index=True) if files else pd.DataFrame()

    def save_obs(self, obs):
        if obs is None or obs.empty:
            return
        months = pd.to_datetime(obs["date"]).dt.strftime("%Y-%m")
        for m, part in obs.groupby(months):
            path = DATA / "observations" / f"{m}.csv"
            path.parent.mkdir(parents=True, exist_ok=True)
            write_csv(part, path)

    def log_equity(self, e, mode, halted):
        log = _read(DATA / "equity_log.csv", EQUITY_COLS)
        row = {"ts": clock.utc_text(self.now), **{k: round(v, 6) for k, v in e.items()},
               "open_positions": len(self.open_trades()), "mode": mode, "halted": bool(halted),
               "spy": self.last_price(market_data.MARKET)[0]}          # for the "Milton vs. just holding SPY" scoreboard
        write_csv(pd.concat([log, pd.DataFrame([row])], ignore_index=True)[EQUITY_COLS], DATA / "equity_log.csv")

    def save(self):
        DATA.mkdir(exist_ok=True)
        write_csv(self.trades[TRADE_COLS], DATA / "milton_trades.csv")
        if self.journal_rows:
            old = _read(DATA / "journal.csv", JOURNAL_COLS)
            write_csv(pd.concat([old, pd.DataFrame(self.journal_rows)], ignore_index=True)[JOURNAL_COLS], DATA / "journal.csv")
            self.journal_rows = []        # written: saving again in the same run must not repeat them


def record_sheets(now, sheets, confirms, flatten):
    """Sprint only: save the fact sheets this check used (and the second-price results), so the evening shadow replay
    decides on EXACTLY what live Milton saw. One gzip line per check: data/sprints/sheets/YYYY-MM-DD.jsonl.gz.
    A problem here is printed and never stops trading."""
    import gzip
    try:
        path = DATA / "sprints" / "sheets" / f"{clock.market_date(now)}.jsonl.gz"
        path.parent.mkdir(parents=True, exist_ok=True)
        line = {"t": now.isoformat(), "flatten": bool(flatten), "confirms": confirms,
                "sheets": [s.to_dict() for s in sheets]}
        with gzip.open(path, "at", encoding="utf-8") as fh:
            fh.write(json.dumps(line, default=str) + "\n")
    except Exception as e:
        print(f"fact sheets not saved: {type(e).__name__}: {e}")


def run(now, fetch=None, confirm=None, universe=None, cfg=None, window=None, flatten=False, observe=True, news=None,
        focus=None, exits_only=False):
    """One run. `fetch` and `confirm` are swapped for fakes in tests. In a sprint, `window` = (start, end),
    `flatten=True` on the final check, `observe=False`, and `news` = the plan's news labels, and `focus` = the plan's focus stocks.
    `exits_only=True` closes what must be closed and nothing else: no buys, and no sprint record (the shadow tests
    replay those records, so a clean-up run must not add to them)."""
    r = Run(now, cfg or settings.load(), fetch or market_data.fetch, confirm or quotes.confirm,
            universe or market_data.UNIVERSE, window, flatten, observe, news, focus, exits_only)
    return r.go()
