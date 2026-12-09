"""Strategy rules: they only WEIGH the analyst's fact sheets. Each rule answers two questions about a stock:
  wants(sheet)             would this strategy buy it right now?
  rank(sheet, stats, cfg)  if several qualify, which first? (higher first)
Live Milton uses MILTON; the shadow tests (trading/shadow.py) use these rules too, so they are compared fairly.
"""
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
        return sheet["bucket"] == "STRONGER"

    def rank(self, sheet, stats, cfg):
        return sheet["score"] + brain.bonus(sheet["flags"], stats, cfg)


class DipBuyer(Rule):
    """The opposite style: a stock that is UP on the day but has pulled back (lower part of today's range, falling over
    the last 30 minutes), busy enough, not Volatile and not Avoid. Deepest pullback first."""
    key, name = "dip", "Intraday dip-buyer"

    def wants(self, sheet):
        f = sheet["facts"]
        return (sheet["bucket"] in ("WEAK", "STRONGER") and (f["day_pct"] or 0) >= 0.5 and (f["range_pos"] or 1) <= 0.4
                and (f["mom_30"] or 0) < 0 and (f["rvol"] or 0) >= 1.0)

    def rank(self, sheet, stats, cfg):
        return -(sheet["facts"]["range_pos"] or 0)


MILTON, DIP = Milton(), DipBuyer()


def candidates(sheets, rule, held, focus, stats, cfg):
    """The stocks `rule` would buy now, best first. Held stocks are skipped; with a focus list, only focus stocks.
    The sort is stable, so ties keep the scanner's order (exactly as Milton has always done it)."""
    c = [s for s in sheets if rule.wants(s) and s["symbol"] not in held and (not focus or s["symbol"] in focus)]
    c.sort(key=lambda s: rule.rank(s, stats, cfg), reverse=True)
    return c
