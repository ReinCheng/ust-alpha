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

| rule | trades | net bp/trade | floored t | tests passed | verdict |
|---|---|---|---|---|---|
| R1 LBASIS-2 | 5 | -0.32 | -0.01 | 0 of 5 | closed: implied repo sat far below SOFR in 2023-2024; the 2018-2020 ordering by spread reversed |
| R2 LBASIS-1 | 2,281 | +0.18 | 0.19 | 3 of 5 (each year +, 3.4x RT, cost stress) | fails t and without-best-5 |

R2 is positive per trade in both years and in 11 of 12 root-years (ZT 56% of net), but its daily
series is dominated by a few +/-400-830 bp days in the March 2023 bank stress, likely the cash close
marked before the 15:30 futures mark; the registered daily statistic cannot see through that. Per
trade, the unconditional long basis was positive in 2019, 2020, 2023 and 2024 and negative in 2018;
2021-2022 was never run for this exact rule. Calendar note: Good Fridays 2021-04-02, 2023-04-07 and
2024-03-29 have FedInvest prices but no 15:30 futures mark (treated as early closes by agent M's R43).
R3 BILLSR3-1 (agent P): 16 trades, +1.90 bp net per trade, floored t 1.17, both years positive, but
fails without-best-5 (best five days 101% of net), gross 2.95x RT and the combined cost stress:
closed until 2025+. Most of its gross came from the SR3 hedge leg.
