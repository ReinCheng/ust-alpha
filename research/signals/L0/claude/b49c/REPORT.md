# L0 batch 49 screen C (Claude): CASHPANEL-GP

Pre-registration: `research/signals/L0/batch_2026-12-10_b49_advisers.md`, card CASHPANEL-GP
(binding). Candidate `CASHPANELGP-1/H1/b49c`, run `claude-r0-20261210`, cost `desk-v1`. Code:
`run_b49c.py`, a copy of the batch 43 screen E build (`../b43e/run_b43e.py`) in which only the
trading rule changes; tests `test_run_b49c.py`. No other b49 or b43f folder was read.

## Rulings (written 2026-12-10 before any GP return was computed)

The batch 43 screen E rulings R1-R12 (`../b43e/REPORT.md`) apply unchanged to the signal: data
and seal (nothing dated 2025-01-01 or later is read), universe, 15:30 clock and end-of-day marks,
curve, the 15 features, target, ridge + tree walk-forward with test years 2014-2024, the R9
selection (long 3 / short 3 per bucket, USD 3k DV01 per leg), GC financing, SOMA fee on shorts,
OPS-1 footprint, statistics and placebo. The rulings below cover the new trading rule. Both lists
are stored verbatim in `results.json` (`rulings`, `gp_rulings`).

G0 **Scope.** Only the trading rule changes. The old rule is re-run first and must reproduce
b43e's published net Sharpe (2014-2018 0.179, 2019-2024 0.369) to 1e-4 before any GP number is
computed (the run stops otherwise).

G1 **Target.** w*_t = the R9 selection (+1 / -1 unit, one unit = USD 3k DV01 per CUSIP leg) of
the latest decision session <= t whose year is in the period; zero before the period's first
decision; a decision with no tradable bucket sets w* = 0.

G2 **Rule (constants fixed by the card).** aim_t = d aim_(t-1) + (1 - d) w*_t with d = 0.5^(1/10)
(10-session half-life), x_t = x_(t-1) + 0.10 (aim_t - x_(t-1)); both start at 0 at the period's
first decision; the trade x_t - x_(t-1) is done at session t's end-of-day mark (the b43e entry
clock), so the aim and the held book at t use w* only up to t.

G3 **P&L.** x_t (DV01 units) held from t to t+1 earns x_t r_(t+1), r = (change in clean price +
accrued - coupons received - GC on the dirty price) / DV01 in yield bp, from the last checked
end-of-day mark carried forward (R3), with dirty price and DV01 from that mark. Positions are kept
in DV01 (re-sizing for DV01 drift is not charged). Shorts pay the SOMA lending fee (R9).

G4 **Costs.** Each session each CUSIP's net trade |x_t - x_(t-1)| pays the desk-v1 per-order cost
of its cash bucket at that size (USD k = 3 |dx|). Below the fitted size range the bp cost is never
below the cost at the range's lower edge (conservative); a trade above the range is cut into equal
orders inside it. Sensitivities: the linear model at the traded size, and b43e's flat 3k cost. The
2x stress doubles every order cost. Cost parameters are never printed.

G5 **Periods.** Development book = decisions of 2014-2018 (information), decision book =
2019-2024. Each starts flat at its first decision and is liquidated (x = 0, cost paid) at the last
session of its last year; daily P&L from the first decision to that session (zero days included).
A year is positive when the net P&L of its sessions is > 0.

G6 **Forced close.** A held CUSIP whose next-session return cannot be computed (matured) is
closed at session t at cost; the count is reported.

G7 **Decision (card CASHPANEL-GP, 2019-2024, net desk-v1).** Sharpe >= 0.7, NW t (Bartlett lag
10, as b43e) >= 2, at least 4 of 6 years positive, above the 95th percentile of the 100 b43e
placebo runs re-traded with the GP rule (same permutations, seed 20261209), net P&L at 2x cost
> 0; the batch rule also needs screen D to agree. A pass allows one read of 2025-01-01..2026-11-30
by Claude (`run --post-pass-read`, refused unless this screen passed; not run here).

G8 **Turnover.** Traded DV01 per year = sum of |dx| x USD 3k over the period's sessions / years.
The old rule is shown both as b43e's orders (two 3k orders per selected leg) and as netted
positions run through the same position engine as GP (a cross-check of the engine).

## Results

Frozen taus [3.0, 8.0]; ridge penalty 10000.0 (as b43e). Old rule re-run: net Sharpe 2014-2018 0.179, 2019-2024 0.369; b43e published 0.179 and 0.369 (reproduced to 1e-4; the run stops otherwise).

| period | rule | Sharpe gross | Sharpe net | NW t (10) | NW t (auto) | Sharpe net 2x | net USD | turnover USD DV01 / year | mean gross held USD DV01 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 2014-2018 (info) | old (b43e accounting) | 0.62 | 0.18 | 0.54 | 0.52 | -0.18 | 443882 | 11188800 | 217893 |
| 2014-2018 (info) | old (position engine, netted) | 0.62 | 0.25 | 0.76 | 0.74 | -0.03 | 628627 | 8838000 | 217893 |
| 2014-2018 (info) | **GP** | 0.23 | **0.09** | 0.28 | 0.28 | 0.04 | 90406 | 1023175 | 90488 |
| 2019-2024 (decides) | old (b43e accounting) | 0.58 | 0.37 | 1.57 | 1.53 | 0.20 | 2377639 | 10926000 | 215300 |
| 2019-2024 (decides) | old (position engine, netted) | 0.54 | 0.36 | 1.53 | 1.48 | 0.23 | 2341468 | 8771000 | 215300 |
| 2019-2024 (decides) | **GP** | 0.40 | **0.33** | 1.21 | 1.20 | 0.30 | 824837 | 1094156 | 90140 |

GP cost sensitivities (net Sharpe): 2014-2018 linear at size 0.10, flat 3k 0.06; 2019-2024 linear at size 0.33, flat 3k 0.31. Turnover over mean gross held: 2014-2018 11.3, 2019-2024 12.1 a year.

| year | GP net Sharpe | GP net USD | old net USD (tranches entered) | mean IC |
|---|---:|---:|---:|---:|
| 2014 | -1.32 | -305181 | -538277 | -0.0400 |
| 2015 | 0.44 | 87562 | 495945 | 0.0754 |
| 2016 | 0.61 | 108751 | 212304 | 0.0812 |
| 2017 | 0.23 | 36412 | 6973 | 0.0418 |
| 2018 | 0.72 | 162862 | 266937 | 0.0759 |
| 2019 | 0.12 | 11218 | 417241 | 0.0723 |
| 2020 | 0.59 | 361652 | 1063360 | 0.0755 |
| 2021 | 1.35 | 260207 | -65088 | 0.0383 |
| 2022 | 0.04 | 23459 | 239961 | 0.0033 |
| 2023 | 0.46 | 248854 | 405753 | 0.0652 |
| 2024 | -0.39 | -80553 | 316412 | 0.0674 |

Placebo (100 runs, b43e permutations, each re-traded): GP mean net Sharpe -0.20, SD 0.16, 95th percentile 0.06; the actual 0.33 sits at the 100th percentile (old rule: p95 -0.27, actual at the 100th).

Forced closes (G6): {'development': 0, 'validation': 0}. Years positive 2019-2024: GP 5 of 6, old 5 of 6.

Gates (CASHPANEL-GP, 2019-2024, net desk-v1): gate_sharpe_at_least_0p7 = fail; gate_nw_t_at_least_2 = fail; gate_4_of_6_years_positive = pass; gate_above_placebo_p95 = pass; gate_positive_at_2x_cost = pass.

**Verdict: FAIL** (screen C alone; the batch rule needs screen D to agree).

Counts: decision_rows_test_years 132428, valid_leg_rows_test_years 130552, ops1_removed_candidate_legs 1779, training_rows_with_target 156119; latest date read 2024-12-31.
