# L0 batch 24: frozen basis and bill rules on the newly opened 2023-2024 window (pre-registration)

Written 2026-12-08 10:01 New York by Claude, right after the owner opened 2023-01-01..2024-12-31
for research (`recent` sample; PROCESS section 4). No return of any rule in this file has been computed
on 2023-2024 (Claude saw one aggregate data statistic there: the ZT 2023 median implied repo minus SOFR
in the basis data report, logged in `configs/holdouts.toml [cashlane]`). The rules are frozen copies of
earlier cards; nothing is tuned. Why these three: the literature reports a strongly positive net basis
from late 2022 (the basis-trade boom) and a bill-supply surge after the June 2023 debt-limit
resolution; if the long-basis carry or the bill-supply reversion exists, 2023-2024 is where it shows.

## Rules (unchanged copies)

- **R1 `LBASIS-2/H1/irr20`:** exactly batch 19c (long front CTD, CF futures hedge, only when implied repo
  minus the latest SOFR at 13:00 is >= +20 bp, 10 sessions, FND-2 rule, SOFR financing, desk-v1, the
  early-close marking fix).
- **R2 `LBASIS-1/H1/uncond10`:** exactly batch 19 B1 H1 (every session, CF hedge).
- **R3 `BILLSR3-1/H1/z175`:** exactly batch 20 E5 (agent P's rulings R1-R11 and amendment R3a: end-of-day
  bill prices are T+1).

## Test (the recent window, read once per rule)

For each rule: net mean > 0 with floored daily t >= 1.0; net positive in 2023 and in 2024; net
without the five best days > 0; gross >= 3x the round trip; cost stress net > 0. These are the
results-informed bar of batch 18c/19c, used here because every rule was chosen after seeing 2018-2022.
A pass makes the rule a book candidate for Claude's review (with the caveat that its only clean
evidence is this one window); a fail is recorded and closes the rule until the sealed 2025+ years.
OPS-1's buyback days (from 2024-05-01) are not touched: none of these rules computes a statistic by
buyback day.

## Who screens

R1, R2: Claude agent M (batch 19-19c code). R3: Claude agent P (batch 20 E5 code). Run ids
`claude-r3-20261208` (R1, R2) and `claude-r1-20261208` (R3).

## Results

(filled when the screens come in)
