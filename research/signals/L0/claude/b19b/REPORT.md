# L0 batch 19b (Claude): B2 ROLLFV-1 as registered, and B1b LBASIS-1 with a fitted hedge

- Run id `claude-r1-20261208`.
- Window: development 2018-01-02..2020-12-31 only. Cost: `desk-v1` at USD 3k DV01 per order (parameters never printed).
- Script sha256 `49477b0e…c55`. It imports the batch 19 main screen unchanged (sha256 `29acb414…aa4`).
- H1b is results-informed (batch 19b says so); B2 is not.

## Verdict

| card | trades | gross bp/trade | net bp/trade | net bp/day | USD/day | floored t | gates passed |
|---|---|---|---|---|---|---|---|
| ROLLFV-1/H1/fnd | 63 | -0.055 | -0.138 | -0.0116 | -35 | -1.14 | 0 of 5 |
| ROLLFV-1/S1/am | 42 | -0.190 | -0.272 | -0.0152 | -46 | -1.73 | 0 of 5 |
| LBASIS-1/H1b/beta10 | 3,411 | +0.222 | +0.147 | +0.669 | +2,006 | 0.20 | 2 of 5 |

All three are rejected at L0.

## Last date read

| source | last date |
|---|---|
| Basis table | 2020-12-31 |
| FedInvest | 2020-12-31 |
| Futures marks (both readers) | 2020-12-31 |
| SOFR/EFFR | 2020-12-30 |
| BGCR | 2020-12-31 |
| CFTC TFF (by release time) | 2020-12-28 |
| EOM-1 daily | 2020-12-31 |

## Rulings

Batch 19's R1-R19 stand; for B2, R15-R17 are applied exactly. Added before any 19b return was computed:

- **R20.** The engine is the batch 19 main screen's code, unchanged. C0.3 does not apply to B2.
- **R21. Beta pairs.** For root r and session d, use the decision row of d (front CTD and contract):
  - y = CTD clean 15:30 price change from the previous session.
  - x = CF × the same dated contract's 15:30 change.
  - A pair needs both cash marks to pass the spike rule and both futures marks to exist.
  - Pairs never span two CUSIPs or two contracts.
- **R22. Beta at decision day t.**
  - OLS slope (with intercept) over the pairs of the 60 sessions before t. Day t is excluded; every pair is public by 13:00 on t.
  - Clipped to 0.8-1.25.
  - Beta = 1 if fewer than 60 earlier development sessions, or fewer than 40 valid pairs.
- **R23. H1b trade.** Batch 19 B1 H1 with futures contracts = cash face × CF × beta / contract face, beta fixed at entry.
  - The futures order is costed at beta × 3k DV01 and weighted by beta.
  - The delay check keeps the entry beta.
- **R24. Split of H1b gross.** Gross = carry + net-basis change + beta overlay.
  - Carry and net-basis change are computed as in batch 19 (R19), on the CF-hedged gross.
  - Beta overlay = −CF × (beta − 1) × dF / DV01.
- **R25. C0.3b.**
  - The batch 19 control trades are re-hedged at their entry beta.
  - Correlation of daily gross with the futures yield change, per root and year.
  - Reported, not a stop rule. Also reported on H1b trade-days.
- **R26.** ZT+ZF alone is a snooped diagnostic. Its trial rows use a `diag_ztzf_` prefix.
- **R27.** Batch 19 B1 diagnostics are run on H1b: CRES-1 is a cashrv re-run; Z3N gets its own beta.
- **R28.** No nulls: non-finite numbers are dropped from results and listed; trial rows are finite only.

## Round trips per trade, stated before returns (four desk-v1 orders)

| | ZT | ZF | ZN | TN | ZB | UB |
|---|---|---|---|---|---|---|
| B2 (four futures orders at 3k) | 0.072 | 0.079 | 0.109 | 0.081 | 0.059 | 0.095 |
| H1b (cash at its bucket + beta-sized futures) | 0.069 | 0.068 | 0.084 | 0.068 | 0.076 | 0.084 |

All values are bp per trade.

## B2 ROLLFV-1

**Slate.**
- 63 H1 trades: ZT 11, ZF 9, ZN 11, TN 11, ZB 10, UB 11.
- Skipped: 3 rolls with no signal in the window, 2 with missing entry marks.
- 40 of 63 entries use the flagged previous-eod fallback signal.
- Mean |cheapness| at entry is 3.6/32. Only 7 trades exit before FND-2. Mean hold is 6.7 sessions.
- Sides: 54 long (buy front, sell next), 9 short.

**H1 gates.**

| gate | number | pass |
|---|---|---|
| Net and t | -0.0116 bp/day, t -1.14 (SE floor = iid 0.0101) | no |
| 2 of 3 years positive | 2018 -7.17, 2019 -4.72, 2020 +3.22 bp | no |
| Gross >= 3x round trip | gross -0.055 vs round trip 0.083 per trade | no |
| Delay | -0.091 gross per trade on 62 trades | no |
| Cost stress (orders doubled) | -0.0185 bp/day | no |

**H1 by root (net bp/trade):** ZT -0.43, ZF -0.19, ZN -0.16, TN +0.05, ZB -0.02, UB -0.07.

**H1 by year (net bp/trade):** 2018 -0.40 (18 trades), 2019 -0.20 (24), 2020 +0.15 (21).

**Long vs short:**

| side | trades | gross bp/trade | net bp/trade |
|---|---|---|---|
| Long | 54 | -0.086 | -0.170 |
| Short | 9 | +0.134 | +0.056 |

The short side's result rests on one ZT trade: +1.65 bp net. ZT long alone is -0.64 bp net on 10 trades.

**By signal source (net bp/trade):** survey signal -0.13 on 23 trades; fallback signal -0.14 on 40.

**S1 (asset-manager net long above its 2-year median):**
- 42 trades. Net -0.272 bp/trade, -0.0152 bp/day (USD -46/day), t -1.73.
- Years: 2018 -6.89, 2019 -4.87, 2020 +0.33 bp.
- Gross/round trip -2.3, delay gross -0.21, stress -0.0198 bp/day.
- No gate passes. Long -0.34 bp net (36 trades), short +0.14 (6 trades).

## B1b LBASIS-1/H1b/beta10

**Slate.**
- 3,411 trades: ZT 569, ZF 577, ZN 574, TN 554, ZB 569, UB 568.
- Skipped: 832 by the FND rule, 106 early closes, 33 failed fills, 54 with no in-window exit.
- No forced exits.

**Beta at entry.**
- Mean 0.998-0.999 in every root except ZT (0.965).
- p10-p90 range is about 0.98-1.02. ZT's is 0.86-1.03.
- Beta sits at a bound only in ZT (5% of trades).
- 8-9% of trades have beta = 1 from the warm-up rule.

**Gates.**

| gate | number | pass |
|---|---|---|
| Net and t | +0.669 bp/day, t 0.20 (SE floor = iid 3.26; NW10 1.09, NW21 0.79) | no |
| Regime | 2018-19 +207.8, 2020 +293.8, ex March-April 2020 +188.1 bp | yes |
| Gross >= 3x round trip | gross 0.222 vs round trip 0.0747 (2.97x) | no |
| Delay | +0.202 gross per trade on 3,299 trades | yes |
| Cost stress (orders doubled, SOFR + 10 bp) | -0.034 bp/day | no |

Other figures:
- Gross is 1.008 bp/day (USD 3,025/day), gross t 0.31.
- Net hit rate 52%.
- Calendar years (daily net): 2018 -134.8, 2019 +342.6 bp.

**By root (gross / net bp per trade):**

| root | gross | net |
|---|---|---|
| ZT | 0.607 | +0.538 |
| ZF | 0.289 | +0.221 |
| ZN | 0.193 | +0.109 |
| TN | 0.094 | +0.026 |
| ZB | 0.047 | -0.029 |
| UB | 0.097 | +0.014 |

**By entry year (net bp/trade):** 2018 -0.078, 2019 +0.218, 2020 +0.319.

**By root and year:** every root is negative in 2018 and positive in 2020.
- ZT: 2018 -0.15, 2019 +0.76, 2020 +1.04.
- ZF: 2018 -0.02, 2019 +0.28, 2020 +0.42.
- ZB: 2018 -0.12, 2019 -0.02, 2020 +0.07.

**Split of gross (3,123 trades entered from 2018-04-02, bp/trade).**
- Carry +0.107. Net-basis change +0.153. Beta overlay -0.002.
- Carry by root: ZT 0.30, ZF 0.18, ZN 0.11, ZB 0.06, TN 0.00, UB -0.01.
- Net-basis change by root: ZT 0.40, ZF 0.17, ZN 0.11, TN 0.12, UB 0.12, ZB 0.01.

**C0.3b, control trades.** Correlation of daily P&L with the futures yield change, CF hedge → beta hedge:

| root | full window | 2020 | 2018-19 (beta hedge) |
|---|---|---|---|
| ZT | 0.222 → 0.192 | 0.453 → 0.454 | within ±0.08 |
| ZF | 0.225 → 0.229 | 0.402 → 0.407 | within ±0.08 |
| ZN | 0.216 → 0.206 | 0.331 → 0.322 | within ±0.08 |
| TN | 0.309 → 0.302 | 0.431 → 0.426 | within ±0.08 |
| ZB | 0.354 → 0.348 | 0.459 → 0.452 | within ±0.08 |
| UB | 0.314 → 0.312 | 0.394 → 0.390 | within ±0.08 |

On H1b trade-days the full-window figures are 0.19-0.32: ZB 0.316, TN 0.298, UB 0.287.

## Diagnostics (H1b)

**IRR − SOFR deciles at entry (pooled; net bp/trade):**

| decile | median spread (bp) | net bp/trade |
|---|---|---|
| d1 | -48 | -0.29 |
| d2-d5 | | about 0 |
| d6 | | 0.13 |
| d7 | | 0.24 |
| d8 | | 0.33 |
| d9 | | 0.39 |
| d10 | +35 | 1.01 |

The pattern is monotonic and fits a carry mechanism. It is pooled over the whole sample, so it is not a rule.

**March-April 2020.**
- 43 sessions. +7.29 bp/day, +313 bp in total, which is more than the whole window's +501.
- 222 trades entered in those months net +1.43 bp/trade.

**Concentration of the daily book.**
- Daily SD 89 bp.
- Best 5 days are 6.0× the total net sum: 2020-03-17 +1,153, 03-10 +764, 03-18 +513, 2018-12-24 +318, 2020-03-12 +247 bp.
- Worst 5 days: 2020-03-19 -1,548, 03-11 -876, 2018-12-26 -340, 2020-03-16 -339, 2019-06-19 -171 bp.
- Net without the best 5 days: -3.35 bp/day.
- Without March-April 2020: +0.266 bp/day, t 0.28, SD 24.8 bp.

**Other diagnostics.**
- **BGCR financing:** +0.745 bp/day, t 0.23, +0.164 bp/trade.
- **Z3N (from 2020-07-14):** 24 trades, gross 0.158, net 0.089 bp/trade, t 0.13.
- **ZT+ZF alone (snooped, decides nothing):**
  - 1,146 trades, gross 0.447, net 0.378 bp/trade.
  - +0.578 bp/day (USD 1,734/day), t 0.61.
  - Passes regime, 3x (6.5x), delay and stress; fails t.
- **Correlation of daily net with other books:**

| other book | full window | without March-April 2020 |
|---|---|---|
| CRES-1 H1b | 0.974 | 0.627 |
| EOM-1 | 0.000 | 0.001 |
| ROLLFV-1 H1 | -0.002 | -0.006 |

## Figures

1. Cumulative daily net of H1b and the two B2 rules. The B2 lines sit near zero at this scale.
2. C0.3 correlation per root, CF hedge vs beta hedge, 2018-19 vs 2020.

## Doubts

- **The beta hedge does not fix C0.3.** A trailing 60-session OLS of CTD price changes on CF × futures changes returns about 1. The CF hedge is already the right average ratio. The 2020 correlation is a regime break (the basis moving with the level in March 2020) that a trailing beta cannot see in advance.
- **Daily t is dominated by mark-timing noise.**
  - On early-close days the 15:00-15:30 window has no futures bar (confirmed for 2018-12-24), so the futures leg is stale while cash moves. The book shows +318 then -340 bp on 24 and 26 December 2018.
  - Mid-March 2020 has alternating ±250 to ±1,550 bp days. These look like cash-close vs 15:30-futures timing in extreme volatility, or real basis whipsaw. I cannot separate the two.
  - Most of this nets out inside a trade, so per-trade means are mostly unaffected. The registered daily SE floor (iid, 3.26 bp) is driven by it.
  - Even without March-April 2020, t is 0.28. A fix (marking futures at the early close) would be a rule change, not part of this screen.
- **H1b's apparent edge is in carry-rich ZT and ZF and in 2019-2020.** 2018 is negative in every root. The IRR − SOFR decile pattern is strong, but it is an in-sample pooled diagnostic and was not registered as a rule.
- **H1b and CRES-1 H1b are close to one bet.** Correlation is 0.97 (0.63 without March-April 2020). Both are long cash, short futures.
- **B2's signal is one-sided and mostly from the fallback.**
  - 54 of 63 entries buy the front, and 40 of 63 use previous-eod rows because survey marks for the next contract are thin.
  - Cheapness at entry averages 3.6/32, far above the thresholds. That points to a persistent level gap between the two contracts' net bases (the delivery option on the front), not a temporary mispricing.
  - With fewer than 63 trades its power is small anyway.
- **B2 cost stress is only doubled orders.** B2 has no financing leg, so the SOFR + 10 bp part does not apply.

Files are in <local path>
- screen_b19b.py
- test_screen_b19b.py
- results.json
- trials.jsonl
- fig1_cumulative_net.png
- fig2_c03_cf_vs_beta.png
