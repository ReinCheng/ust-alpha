# L0 batch 28 W1 NOISE-1: how much of the cash residual is survey noise

Claude ran this on 2026-12-08, run id `claude-r0-20261208`, cost model `desk-v1`. It uses development data only (2018-01-02 to 2020-12-31) and reads nothing from 2021 on. This is a diagnostic, so it gives no L0 verdict. Code: `run_b28w1.py`. Outputs: `results.json`, `trials.jsonl` (853 rows, candidate ids `NOISE-1/W1/<group>`), `fig1_noise_by_sector_year.png` and `fig2_cres1_split.png`.

## Short answer

- **Survey prices:** the noise in one FedInvest survey price is small. It is about 0.07 bp a price for long bonds and about 0.25 bp for 5y to 10y notes, using the robust measure. It is about 0.5 bp in the 2y sector, and larger in stress.
- **Where the residual noise comes from:** most of the noise in the fitted-curve residual comes from the curve fit, not from the prices. On the 17% of sessions where the NSS tau pair changes, the residual jumps and then bounces back.
- **The CRES-1 decay:** the 10-session decay of 0.70 bp splits into:
  - about 0.25 bp of curve-fit noise;
  - 0.02 to 0.15 bp of survey price noise;
  - 0.30 to 0.43 bp of real mispricing.
- **What a 15:30 entry earns:** about 0.28 bp a trade. This matches batch 18c's realised 0.29 bp gross.
- **The four-hour delay costs nothing.** On the selection day, the selected bonds did not richen between 11:30 and 15:30.
- **The binding limits are the hedge and breadth, not data noise.** With a futures hedge, positions share the cash-futures basis (average pair correlation 0.42). That caps the book Sharpe near 0.5 to 1.2 at any N.

## Rulings

These were frozen in the script docstring at 12:20 New York, before any number was computed. In short:

1. **Window and readers.** Development only, read through the `ustalpha.cashrv` readers. Nothing is written outside this folder.
2. **Universe.** The 18b survey universe: off-the-run nominal notes and bonds of 1.5 to 30 years, in six hedge sectors (ZT, ZF, ZN, TN, ZB, UB). Every item is reported with and without the 18b stale filter. Items 3 and 4 use the filtered universe.
3. **Item 1.**
   - Disagreement = (EOD yield minus BUY yield, same CUSIP, day and settlement) minus the same-contract futures move from 11:30 to 15:30.
   - The futures move is converted to yield bp with the basis table's front-contract CTD DV01. It is interpolated by CTD maturity.
   - Three measures:
     - **A (as the card says):** ZT, ZF, ZN and UB;
     - **B:** all six roots;
     - **C:** A minus the same-day sector mean, scaled by sqrt(n/(n-1)).
   - Early-close days are dropped.
   - If the errors at the two clocks are independent with equal variance, noise per price ≤ sd/√2.
4. **Item 2.**
   - Pooled first-order autocorrelation (rho1) of daily changes in the 18b NSS residual.
   - Noise share = −2·rho1, and noise variance = −Cov1. This is an upper bound if the mispricing itself mean-reverts.
   - Two variants: without tau-pair changes, and with |change| ≤ 10 bp.
   - Cross-check: an AR(1)-plus-noise model fitted to residual levels.
5. **Item 3.**
   - Selection S = the CRES-1 signal without the holding rule: in each sector each day, the eligible bond with the largest s ≥ 2.0, early closes skipped.
   - Noise part, two estimates:
     - model: λ·d0, where λ = noise variance / variance of the 60-session deviation;
     - direct: the selected bond's intraday move against its sector.
   - EOD-entry capture AE(H) = r_e(0) − r_e(H), with r_e = r_b + C.
6. **Item 4.**
   - Desk-v1 round trip through `pnl.OrderCosts`. Two hedges:
     - futures hedge: cash plus the bucket future;
     - cash-pair hedge: cash plus two half-size cash legs.
   - Daily risk per position with noise removed.
   - Book: N new trades a day, held 10 sessions, positions independent, 3k DV01 per bond.
   - Three edges: the EOD-entry capture, the mispricing at signal time, and the mispricing a noise-free signal would select.
7. **Disclosure.** Aggregates only. No cost parameters are shown.

**Changes after seeing data (marked post-hoc in the code and in `trials.jsonl`):**

- **(a) The registered EOD edge counts curve-fit noise as profit.** AE(10) = 0.53 bp includes fit noise, because r_e uses the same day's fitted curve. I report AE(10) minus the fit-noise part, 0.28 bp, beside it.
- **(b) The futures-hedge risk subtracted the wrong noise.** Ruling 6 removed the bounce noise from the futures-hedged daily risk. But the bounce noise is mostly fit noise, and fit noise is not in EOD cash yield changes. I removed the item-1 price noise instead.
- **(c) Added an average pair correlation.** The book is also shown with correlated positions, because positions are not independent.
- **(d) Added breadth counts and a direct price-noise estimate.**

## Data checks

- 750 sessions and 164,868 eligible bond-days. The stale filter removes only 184 of them, so every number with and without it agrees to two decimals.
- **Futures marks.** The 11:30 and 15:30 marks were the same contract on every day both marks existed. The basis-table DV01 was missing on 4 to 6 days per root.
- **DV01 check.** The basis CTD DV01 differs from the harness synthetic DV01 by a median ratio of 0.94 (UB) to 1.10 (ZT).

## Item 1: noise in one survey price, by sector and year (bp)

Each cell is the bound per price: robust bound / sd bound, for C (sector-demeaned). The last column is the sd bound for A, the card's measure.

| sector | 2018 C | 2019 C | 2020 C | A sd bound, 2018 / 2019 / 2020 |
|---|---|---|---|---|
| ZT | 0.49 / 0.60 | 0.49 / 0.80 | 0.47 / 0.98 | 0.65 / 0.83 / 1.36 |
| ZF | 0.25 / 0.30 | 0.24 / 0.32 | 0.25 / 0.71 | 0.32 / 0.35 / 0.91 |
| ZN | 0.25 / 0.28 | 0.29 / 0.32 | 0.44 / 1.14 | 0.31 / 0.34 / 1.46 |
| TN | 0.19 / 0.20 | 0.26 / 0.24 | 0.69 / 0.96 | 0.26 / 0.31 / 1.40 |
| ZB | 0.08 / 0.09 | 0.07 / 0.08 | 0.11 / 0.25 | 0.17 / 0.19 / 0.96 |
| UB | 0.07 / 0.08 | 0.07 / 0.08 | 0.08 / 0.26 | 0.10 / 0.10 / 0.72 |

- **All sectors (C):** robust 0.27, sd 0.61. In March-April 2020: robust 0.64, sd 1.36. In 2020 without those two months: robust 0.26.
- **Noise scales with price precision, not with sector size.** In yield terms it is largest in the 2y sector and smallest in long bonds.
- **The two prices are not quoted the same way.** After removing the futures move, EOD yields sit on average 0.68 bp above BUY yields. The gap is 2.9 bp in March-April 2020. This looks like a quote-side difference: BUY near the offer, EOD nearer the bid. It is a level offset, not noise, and C removes most of it.

## Item 2: bounce-back and noise share

All sectors, filtered universe:

- **All pairs:** rho1 = −0.36, so the noise share is 0.72. Residual-change sd is 1.75 bp and implied noise sd is 1.05 bp.
- **Without tau-pair changes:** rho1 = −0.28, so the noise share is 0.56. But the residual-change sd falls to 0.48 bp and the noise sd to 0.25 bp. This 0.25 bp matches the item 1 price bound of 0.27.
- **Pairs with |change| ≤ 10 bp:** rho1 = −0.28.
- **Conclusion:** most residual noise is the fit switching tau pairs.

| sector | rho1, all pairs (2018 / 2019 / 2020) | noise sd, all pairs | noise sd, no tau change | change sd, all / no tau change |
|---|---|---|---|---|
| ZT | −0.43 / −0.20 / −0.39 | 1.60 | 0.38 | 2.67 / 0.70 |
| ZF | −0.34 / −0.15 / −0.39 | 0.73 | 0.18 | 1.21 / 0.38 |
| ZN | −0.29 / −0.18 / −0.27 | 0.22 | 0.12 | 0.44 / 0.24 |
| TN | −0.26 / −0.14 / −0.41 | 0.32 | 0.09 | 0.53 / 0.22 |
| ZB | −0.21 / −0.14 / −0.28 | 0.20 | 0.04 | 0.39 / 0.16 |
| UB | −0.21 / −0.13 / −0.20 | 0.19 | 0.04 | 0.44 / 0.14 |

- By year (all pairs): rho1 = −0.41 in 2018, −0.19 in 2019 and −0.39 in 2020.
- **Level cross-check.** Mispricing has persistence phi = 0.95, a half-life of about 14 sessions. Noise sd is 1.08 bp, about 10% of the level variance.

## Item 3: the CRES-1 decay split into noise and mispricing (bp)

- **Selection:** 1,452 selections; mean s = 2.89; mean excess over the bond's own 60-session mean d0 = 1.91 bp.
- **Path:** the residual r_b(h) goes 1.64 → 1.21 → 1.06 → 1.01 (h = 5) → 0.87 (h = 10) → 0.85 (h = 20). The paired 10-session decay is D10 = 0.70 bp (SE 0.05); D1 = 0.42 bp.
  - 18b's path went 1.98 → 1.16, with the holding rule and fewer trades. The decay has the same size.
- **Noise part, model:** λ·d0 = 0.27 bp (λ_S = 0.14).
  - Without tau-pair changes the same model gives only 0.02 bp. So about **0.25 bp is curve-fit noise**.
- **Noise part, direct:**
  - On selection day, C was +0.08 bp: the bond cheapened further by 15:30, so there was no intraday bounce.
  - On later days the same bonds show C of about +0.23 bp, which looks like their usual BUY/EOD offset. Against that baseline, the selection-day BUY price was about **0.15 bp too cheap**: this is the survey price noise.
  - The item-1 price bound alone gives 0.07 bp.
- **Mispricing part of D10:**
  - model: 0.70 − 0.27 = **0.43 bp**;
  - model plus direct: 0.70 − 0.25 − 0.15 = **0.30 bp**.
- **What a 15:30 EOD entry captures:**
  - AE(10) = 0.53 bp (SE 0.05), but this includes the fit noise. Without it, **0.28 bp**.
  - Batch 18c's realised gross was 0.29 bp.
  - AE at other holds is post-hoc: 0.25 bp at 1 session, 0.39 at 2, 0.44 at 5, 0.57 at 20.

## Item 4: what would be needed

- **Round trip per trade at 3k DV01 (desk-v1, S mix):** 0.075 bp with the futures hedge; 0.063 bp with the cash-pair hedge (no single-leg fallbacks).
- **True daily risk per position:**
  - futures hedge: 0.89 bp (observed 0.99);
  - curve hedge, using the fitted curve as the hedge: 0.77 bp (observed 1.44).
- **Average pair correlation (post-hoc):** 0.42 with the futures hedge (the common basis factor); 0.02 with the curve hedge.

Each cell below is annual Sharpe / mean USD per day (hold 10 sessions).

**Card: independent positions**

| edge (bp/trade) | hedge | N = 5 | N = 20 | N = 50 |
|---|---|---|---|---|
| 0.28: 15:30 entry, today's data | futures | 2.5 / 3.0k | 5.1 / 12.1k | 8.0 / 30.1k |
| 0.28 | curve | 3.1 / 3.2k | 6.2 / 12.8k | 9.8 / 32.0k |
| 0.43: clean price at the 11:30 signal | futures | 4.5 / 5.3k | 9.0 / 21.4k | 14.2 / 53.5k |
| 0.43 | curve | 5.4 / 5.5k | 10.7 / 22.1k | 16.9 / 55.3k |
| 0.47: noise-free selection | futures | 4.9 / 5.9k | 9.8 / 23.4k | 15.6 / 58.6k |
| 0.47 | curve | 5.9 / 6.0k | 11.7 / 24.2k | 18.5 / 60.4k |
| 0.53: registered AE(10), includes fit noise | futures | 5.7 / 6.8k | 11.4 / 27.1k | 18.0 / 67.6k |

The edge needed for a Sharpe of 2 under independence:

- futures hedge: 0.23 bp (N = 5), 0.15 (N = 20), 0.13 (N = 50);
- curve hedge: 0.20, 0.13, 0.11.

**Post-hoc: correlated positions**

| edge | hedge | N = 5 | N = 20 | N = 50 |
|---|---|---|---|---|
| 0.28 | futures | 0.5 | 0.5 | 0.5 |
| 0.28 | curve | 2.1 | 2.6 | 2.8 |
| 0.43 | futures | 1.0 | 1.0 | 1.0 |
| 0.43 | curve | 3.7 | 4.5 | 4.8 |
| 0.47 | curve | 4.0 | 4.9 | 5.2 |

With correlated positions, the edge needed for a Sharpe of 2 is about 0.81 bp (futures) and 0.22 to 0.26 bp (curve).

**Check against the realised result.** The correlated curve-hedge formula at batch 18c's real rate (about 1.3 trades a day, edge 0.28 bp) gives:

| | formula | realised 18c |
|---|---|---|
| daily sd | 3.1 bp | 3.72 bp |
| mean net | 0.28 bp/day | 0.29 bp/day |
| annual Sharpe | about 1.4 | 1.23 |

So the arithmetic is roughly calibrated at today's N.

**Breadth is the problem:**

- Only 13 bonds a day have s ≥ 2, and 27 have s ≥ 1.5. Most are the same bonds on consecutive days.
- N = 5 new trades a day is plausible.
- N = 20 needs a lower threshold and a smaller edge.
- N = 50 is not reachable in a universe of about 220 off-the-run bonds.

## Doubts

1. **The item 1 bound assumes the 11:30 and 15:30 errors are independent.** If the EOD price is built from the morning survey, the true noise is larger than the bound. Against this: EOD tracks 15:30 futures best, and C widens in 2020.
2. **The noise-share models assume white noise plus a random-walk or AR(1) mispricing.** Any genuine one-day reversal of mispricing is counted as noise. The noise parts are upper bounds.
3. **The price-noise part ranges from 0.02 to 0.15 bp.** The direct estimate uses the later-day offset as the bond's baseline, which is an assumption.
4. **Item 4 is arithmetic, not a backtest.**
   - Independence is false for the futures hedge.
   - The curve hedge treats the fitted curve as a traded instrument, which it is not.
   - March 2020 fat tails are not modelled.
   - The independent-case Sharpes are not credible.
5. **The selection drops the holding rule.** It has 1,452 selections against 977 trades in 18b, and its residual level is lower. The decay is similar.
6. **Three rulings changed after seeing data** (see (a) to (c) above). Each change lowers the reported edge or adds a caveat.
7. **Costs are desk-v1 only.** The 18b cost-stress gate, using the survey half-spread, failed by a wide margin. Seasoned off-the-run costs are the largest open question.

## Is better cash data worth buying?

Not for the noise problem. The FedInvest survey prices are already precise: about 0.07 to 0.5 bp per price, robust. Removing that noise would add at most about 0.15 bp per trade (the 0.47 bp noise-free row). The four-hour delay from the 11:30 survey to the 15:30 entry costs almost nothing, so intraday data adds little to a daily signal like this one.

The larger, free gain is to stabilise the curve fit, for example with fixed or smoothed tau pairs. About 0.25 bp of the apparent reversion is fit-switch noise. That noise inflates the signal and the daily risk.

The things that decide whether this sleeve can exist are:

- **the hedge:** with futures, a shared basis factor caps the Sharpe near 1;
- **breadth:** about 13 bonds a day qualify at s ≥ 2;
- **cost:** whether desk-v1 holds for seasoned off-the-runs, where the survey half-spread suggests 0.75 to 1.5 bp per order.

If any data is bought, it should be executable end-of-day bid/offer marks for off-the-run CUSIPs, to settle the cost question and the BUY/EOD quote-side offset. It should not be intraday prices.
