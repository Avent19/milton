# Milton regime review (research only, read-only)

Generated 2026-12-30T22:16:33+00:00 UTC. Shadow version 3. Live-record days: 11 (2026-12-14, 2026-12-15, 2026-12-16, 2026-12-17, 2026-12-18, 2026-12-21, 2026-12-22, 2026-12-23, 2026-12-24, 2026-12-29, 2026-12-30). Costs 0.10% per side.

**Not a verdict.** The 30-day freeze (Dec 14, 2026 - Jan 26, 2027) and graduation rules are unchanged. With this few days every interval below is wide; an interval that includes 0 means "can't tell".

## 1. Regimes seen (checks per tag)

- spy_day: up 161, down 159
- spy_vwap: below 169, above 140, unknown 11
- spy_sma: unknown 205, above 74, below 41
- vol: high 254, normal 66
- weekday: Wed 101, Tue 62, Thu 61, Mon 55, Fri 41
- tod: midday 12:00-14:00 179, late morning 10:30-12:00 105, afternoon 14:00-16:00 36

## 2. Ruler: shadows vs matched random baseline R

All shadow trades (as logged, net of costs) with a day-clustered 95% bootstrap interval of net return. Then, on live-record days only, the same moments repriced with a timer exit: the shadow's stock vs 20 random eligible stocks (R). Edge = shadow minus R (percent of money staked).

| Shadow | Trades | Days traded | Win | PF | Net % | 95% CI | Timed net % | R net % | Edge vs R % | 95% CI |
|---|---|---|---|---|---|---|---|---|---|---|
| A | 11 | 5 | 9% | +0.22 | -0.21 | [-0.62, -0.09] | -0.09 | -0.06 | -0.04 | [-0.26, +0.00] |
| B | 38 | 6 | 32% | +0.55 | -0.14 | [-0.40, +0.02] | -0.17 | -0.19 | +0.02 | [-0.27, +0.11] |
| C | 26 | 7 | 42% | +1.12 | +0.06 | [-0.34, +0.65] | n/a | n/a | n/a | n/a |
| D | 31 | 7 | 35% | +0.31 | -0.24 | [-0.47, -0.03] | -0.22 | -0.21 | -0.01 | [-0.14, +0.09] |
| E | 220 (11.0/seed) | 5 | 36% | +0.63 | -0.07 | [-0.21, +0.02] | -0.03 | -0.04 | +0.01 | [-0.04, +0.02] |
| G | 12 | 5 | 17% | +0.20 | -0.18 | [-0.62, -0.06] | -0.07 | -0.04 | -0.03 | [-0.28, +0.01] |

Shadow G (Z-score): 12 trades on 5 days, net -0.18% [-0.62, -0.06]; edge vs R -0.03% [-0.28, +0.01].

### Net return % by regime at entry (trades)

- **A** spy_day: no record -0.50 (n=3); up -0.10 (n=8) | spy_vwap: above +0.02 (n=4); below -0.12 (n=1); no record -0.50 (n=3); unknown -0.25 (n=3) | vol: high -0.10 (n=8); no record -0.50 (n=3) | tod: late morning 10:30-12:00 -0.23 (n=8); midday 12:00-14:00 -0.15 (n=3)
- **B** spy_day: down -0.40 (n=2); no record -0.10 (n=16); up -0.15 (n=20) | spy_vwap: above -0.08 (n=13); below -0.22 (n=6); no record -0.10 (n=16); unknown -0.45 (n=3) | vol: high -0.17 (n=22); no record -0.10 (n=16) | tod: late morning 10:30-12:00 -0.19 (n=22); midday 12:00-14:00 -0.08 (n=16)
- **C** spy_day: no record +0.06 (n=26) | spy_vwap: no record +0.06 (n=26) | vol: no record +0.06 (n=26) | tod: late morning 10:30-12:00 +0.31 (n=2); open 9:30-10:30 +0.04 (n=24)
- **D** spy_day: down -0.35 (n=13); no record -0.30 (n=3); up -0.14 (n=15) | spy_vwap: above -0.22 (n=11); below -0.33 (n=13); no record -0.30 (n=3); unknown +0.04 (n=4) | vol: high -0.23 (n=27); no record -0.30 (n=3); normal -0.47 (n=1) | tod: late morning 10:30-12:00 -0.27 (n=13); midday 12:00-14:00 -0.23 (n=18)
- **E** spy_day: no record -0.17 (n=60); up -0.03 (n=160) | spy_vwap: above -0.04 (n=80); below -0.19 (n=20); no record -0.17 (n=60); unknown +0.03 (n=60) | vol: high -0.03 (n=160); no record -0.17 (n=60) | tod: late morning 10:30-12:00 -0.05 (n=160); midday 12:00-14:00 -0.11 (n=60)
- **G** spy_day: no record -0.50 (n=3); up -0.07 (n=9) | spy_vwap: above -0.03 (n=4); below -0.20 (n=2); no record -0.50 (n=3); unknown -0.04 (n=3) | vol: high -0.07 (n=9); no record -0.50 (n=3) | tod: late morning 10:30-12:00 -0.25 (n=8); midday 12:00-14:00 -0.03 (n=4)

## 3. Counterfactual reject audit

Stocks Milton saw but did not buy, priced from saved sheets; forward = last saved price 1 / 5 market days later (gross; subtract ~0.20% round-trip costs). "pending" = that day is not saved yet.

| Kind | Count | 1d mean % | 1d vs SPY | 1d up | 1d n (pending) | 5d mean % | 5d vs SPY | 5d up | 5d n (pending) | Top reasons |
|---|---|---|---|---|---|---|---|---|---|---|
| focus, setup never appeared | 48 | +0.23 | -0.12 | 42% | 38 (10) | +3.83 | +0.81 | 70% | 27 (21) | not up on the day (18); moving too much today (Volatile) (9); below today's average price (VWAP) (8); trading less than usual (5); Avoid: price is 120 s old (4) |
| strong, focus, blocked at buy | 1 | +0.88 | +1.50 | 100% | 1 (0) | +1.66 | +0.92 | 100% | 1 (0) | price check / risk / buy-time rule (1) |
| strong, not a focus stock | 32 | +0.19 | -0.59 | 61% | 31 (1) | +1.25 | -2.11 | 68% | 19 (13) | not a focus stock today (32) |

## Limits

- SPY volume is not saved, so `spy_vwap` is a running average of SPY prices at the checks (a proxy).
- A saved "close" is the last check of the sprint, not the 4 p.m. close.
- Days before Dec 14 have no saved sheets: their trades are in the totals but get "no record" regime tags and are not in the matched comparison.
- R draws from the same pool the shadow could buy from (focus shadows: the plan's focus stocks only).
- Reject rows of the same stock on nearby days overlap (not independent); 'vs SPY' = stock minus SPY over the same span. A big average here can be one sector rally, not a filter mistake.
- R and "timed" use a timer exit at the saved check (no stops/targets), so compare them to each other, not to the logged totals.
