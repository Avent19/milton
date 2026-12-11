"""Decision Weigher: decides ENTER / PASS from fact sheets ONLY (analyst/fact_sheet.py) and sets the exit rules
(stop loss, take profit, time limit). It never downloads anything.

Each strategy is a Rule:  wants(sheet) -> would it buy now?   rank(sheet, stats, cfg) -> higher first.
Live Milton uses MILTON; the shadow tests use the same rules, so every comparison is fair.
"""
from dataclasses import dataclass

from trading import brain


class Rule:
    key, name = "rule", "Rule"

    def wants(self, sheet):
        raise NotImplementedError

    def rank(self, sheet, stats, cfg):
        return 0.0


class Milton(Rule):
    """Milton's live rule, unchanged: Strong setups only, ranked by score plus proven-helpful factors."""
    key, name = "milton", "Strong setups (momentum)"

    def wants(self, sheet):
        return sheet.bucket == "STRONGER"

    def rank(self, sheet, stats, cfg):
        return sheet.score + brain.bonus(sheet.flags, stats, cfg)


class DipBuyer(Rule):
    """A stock UP on the day that pulled back (lower 40% of today's range, falling over the last 30 minutes), busy
    enough, not Volatile, not Avoid. Deepest pullback first."""
    key, name = "dip", "Intraday dip-buyer"

    def wants(self, sheet):
        f = sheet.facts
        return (sheet.bucket in ("WEAK", "STRONGER") and (f["day_pct"] or 0) >= 0.5 and (f["range_pos"] or 1) <= 0.4
                and (f["mom_30"] or 0) < 0 and (f["rvol"] or 0) >= 1.0)

    def rank(self, sheet, stats, cfg):
        return -(sheet.facts["range_pos"] or 0)


MILTON, DIP = Milton(), DipBuyer()


@dataclass(frozen=True)
class Decision:
    symbol: str
    action: str          # "ENTER" or "PASS"
    reason: str


def decide(sheet, rule, held, focus):
    """ENTER or PASS for one stock, with the reason in plain words."""
    if sheet.symbol in held:
        return Decision(sheet.symbol, "PASS", "already held")
    if focus and sheet.symbol not in focus:
        return Decision(sheet.symbol, "PASS", "not a focus stock today")
    if not rule.wants(sheet):
        return Decision(sheet.symbol, "PASS", "; ".join(sheet.blockers) or f"not what {rule.name} buys")
    return Decision(sheet.symbol, "ENTER", rule.name)


def candidates(sheets, rule, held, focus, stats, cfg):
    """The sheets `rule` says ENTER to, best first. The sort is stable: ties keep the scanner's order."""
    c = [s for s in sheets if decide(s, rule, held, focus).action == "ENTER"]
    c.sort(key=lambda s: rule.rank(s, stats, cfg), reverse=True)
    return c


def exit_rules(trades_opened, closed, plan_summary, cfg):
    """(plan, why): the exit plan for the next buy (take profit %, stop loss %, time limit), chosen by Milton's brain."""
    return brain.choose_plan(trades_opened, closed, plan_summary, cfg)


def stop_and_target(entry_fill, plan):
    """The stop and target PRICES for a fill, exactly as brain.simulate_exit uses them."""
    return entry_fill * (1 - plan["sl"] / 100), entry_fill * (1 + plan["tp"] / 100)
