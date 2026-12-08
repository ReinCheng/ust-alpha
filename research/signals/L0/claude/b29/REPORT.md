# L0 batch 29 CRES-2: cash residual reversion on a stable curve (independent development screen)

Claude ran this on 2026-12-08. Run id `claude-r0-20261208`, cost `desk-v1`, candidate `CRES-2/H1/stable`. It uses development data only, 2018-01-02 to 2020-12-31. No 2021+ cash price was read. The EOM-1 reference for 2019-2020 was built from ZN marks read only to 2020-12-31.

This is an independent implementation with its own code for:
- the universe and the NSS fit;
- the tau-pair choice and the signal;
- selection, the cash-pair hedge, exits and daily P&L.

Library use is limited to the data readers, the calendar and settlement, the 11:30 futures marks for the stale filter, the GC/SOFR and SOMA accounting, and the desk-v1 cost arithmetic. No cost parameter is printed or written.

Code: `run_b29.py` (sha256 `649bf0ce…dbae3`). It passes `ruff check` and `ruff format --check`. Outputs: `results.json`, `trials.jsonl` (54 rows), `fig1_impulse_path.png`, `fig2_cumulative_pnl.png`.

## Short answer

- **All three controls pass:** conservation, causality and the random-bond placebo. So the run does not stop.
- **The stable fit works as a fit.** Daily residual noise falls by more than half.
- **The trade is weaker than CRES-1.**
  - Gross is +0.10 bp a trade. The desk-v1 round trip is 0.067 bp, so net is +0.035 bp a trade.
  - The daily net t, with the floored SE, is 0.08.
  - 2020 is negative.
- **Every test gate fails when applied to development** (information only).
- **At the survey half-spread, the book loses about 3 bp a trade.**
- **The selected bond barely reverts.** Its residual drops 0.26 bp on day 1 and then stays flat for 20 sessions.

## Rulings (frozen in the script docstring at 12:40 New York, before any number)

1. **Tau grid, stated first.**
   - The grid is tau1 in {0.5, 1, 2, 3, 5} and tau2 in {5, 8, 12, 20}, keeping only pairs with tau2 ≥ 2 × tau1. That gives 17 pairs.
   - Every pair is fitted on every development session.
   - The fixed pair is the one with the smallest summed fit loss (the weighted squared dirty-price errors) over development. It uses prices only and is chosen before any return is computed.
   - **Result: tau1 = 2, tau2 = 5**, frozen in `results.json` (`tau.fixed_pair`).
2. **Universe (own code, 18b rules).**
   - Notes and bonds, non-callable, 1.5 to 30 years, with a BUY price released by 13:00.
   - Excluded per tenor: the two most recently auctioned new issues (by auction date, with announcement on or before the day). That is the on-the-run or when-issued issue plus the first off-the-run.
   - The 18b stale filter is applied.
   - Six hedge sectors; cost bucket = nearest desk tenor.
3. **Fit.**
   - NSS on dirty prices, with weights 1/D² renormalised so each sector has equal weight.
   - Levenberg-Marquardt fit, starting from a linear yield fit.
   - Residual = (model − observed) / DV01, in bp. Positive means cheap.
4. **Signal.** s = (r − mean) / sd over the bond's previous 60 sessions, with at least 40 observations.
5. **Selection.**
   - In each sector each day, the top-s bond with s ≥ 2.0 that is not already held.
   - At most six open longs per sector.
   - No entries on early-close days.
   - If the 15:30 entry check fails, there is no trade. There is no fall-through to the next-ranked bond, because the decision is made at 13:00.
6. **Hedge (18c).**
   - Fair bonds have |s| < 1 and are not held long by an open trade.
   - The bracket is the nearest fair bond on each side, within 3 years.
   - DV01 shares match the bought bond's DV01 and duration, using the 15:30 durations.
   - Fallback (logged) is the single nearest fair bond that passes its entry check.
7. **Exits and marks.**
   - The 18b spike, exit and forced-exit rules apply to every leg.
   - Daily marks at EOD. A failed spike check carries the last accepted price forward.
   - Coupons are counted by settlement date.
   - Financing at SOFR (EFFR before 2018-04-02) on the entry dirty price. Short legs earn GC minus the SOMA fee above 5 bp.
8. **Costs.**
   - Decision cost: desk-v1 on every order, at its own size and bucket.
   - Card stress: desk-v1 doubled, plus 10 bp on every financed night of the long leg.
   - Information only: the survey half-spread on every order, and the 18b stress (the larger of desk-v1, doubled in March-April 2020, and the half-spread).
9. **Statistics.**
   - The floored SE is max(iid, NW10, NW21) on the daily book, with zero on flat days.
   - The placebo gate is a mean gross of at most 0.05 bp a trade for seed 20261208. Ten more seeds are reported as information.

**Changes after the first run (post-hoc, reporting only; no rule or trade changed):**
- **(a) Fit-error metric.** It is now an equal-sector RMS of the residual, shown beside the loss ratio and the median |r|. The first metric overweighted short bonds.
- **(b) Raw-marks variant.** In March 2020, 300 of 312 bonds failed the spike check on 2020-03-18. Carrying stale prices on some legs made the daily book swing about ±300 bp and back. Trade totals are not affected. I added, as information, the same book with intermediate days marked at any EOD price.
- **(c) Per-trade iid t.** Added as information.

## Fit: fixed pair against free fit

The free fit picks (2, 5) on only 2.1% of sessions. It changes its pair on 16.5% of sessions, which matches NOISE-1's 17%.

The choice of pair is close. Summed loss: (2, 5) = 507, (1, 5) = 512, (5, 12) = 521.

| measure | fixed (2, 5) | free (best per day) |
|---|---|---|
| summed loss, fixed / free | 1.13 | 1 |
| daily loss ratio, median / p95 | 1.12 / 1.73 | 1 |
| equal-sector RMS residual (bp), mean | 2.84 | 2.73 |
| RMS by year, 2018 / 2019 / 2020 | 2.38 / 2.96 / 3.17 | 1.57 / 2.39 / 4.22 |
| median abs residual (bp) | 2.09 | 1.65 |
| sd of daily residual change (bp) | **0.70** | **1.65** |
| lag-1 autocorrelation of daily change | −0.19 | −0.27 |

The fixed pair raises the fit error by about 12-13%. It cuts the daily residual noise by 58%.

Breadth: 17.9 bonds a session have s ≥ 2. The universe has 165,332 eligible bond-days, about 220 a day, with 186 stale rows removed.

## The rule

- **Activity:**
  - 1,042 decisions and **1,018 trades**, about 1.36 a day;
  - 23 entry spike failures, 1 unresolved exit, 3 forced exits;
  - 440 sector-days skipped because the sector already had six open longs.

**Per trade, in bp per USD 3k DV01 of the bought bond:**

| item | value |
|---|---|
| cash leg / hedge legs | +3.85 / −3.75 |
| gross | **+0.10** (iid t 2.14) |
| desk-v1 round trip | 0.067 |
| net | **+0.035** (iid t 0.73) |
| card stress net | −0.13 |
| survey half-spread round trip (info) | 3.07 |
| net at the half-spread (info) | −2.97 |
| SOMA fee | about 0 |

**Daily book:**

| item | value |
|---|---|
| net mean | +0.047 bp/day (about USD 140/day) |
| net floored t | 0.08 (NW21 t 0.27) |
| annual Sharpe | 0.05 |
| gross floored t | 0.23 |
| daily sd (registered marks) | 16.3 bp |
| raw intermediate marks (info): daily sd / net t | 8.1 bp / 0.16 |
| card stress | −0.17 bp/day (t −0.29) |
| net at the half-spread (info) | −4.03 bp/day (t −5.5) |
| 18b stress (info) | −4.04 bp/day |

## 18b gates (information only)

| gate | value | pass |
|---|---|---|
| 1. net > 0 and floored t ≥ 2 | t 0.08 | no |
| 2a. net in 2018-2019 > 0 | +65.7 bp | yes |
| 2b. net in 2020 > 0 | −30.5 bp | no |
| 2c. net without March-April 2020 > 0 | +8.4 bp (about 0) | yes |
| 3. gross ≥ 3 × round trip | 1.52 × | no |
| 4a. delayed one session, gross > 0 | +0.12 bp/trade (1,001 trades) | yes |
| 4b. session-one share ≤ 50% | 31% | yes |
| 5. 18b cost stress > 0 | −4.04 bp/day | no |

## Card test gates, applied to development (information only)

| gate | result |
|---|---|
| net > 0 and t ≥ 1 | fail (t 0.08) |
| every year positive | fail (2020 negative) |
| net without the best five days > 0 | fail (−418 bp; the March 2020 mark swings dominate) |
| gross ≥ 3 × round trip | fail |
| card stress > 0 | fail |

March-April 2020 is 76% of the total net.

## Controls (all pass)

- **Conservation:**
  - daily sums equal trade sums (gap 9e-14 bp);
  - the path equals the endpoint formula (2e-14);
  - a synthetic constant-yield bond across a coupon date and a 4-night gap varies by at most 8e-5 points a night, against a coupon of 3.94 points.
- **Causality:**
  - on three test days, every input after 13:00 was perturbed: day-t EOD, later prices and later futures marks;
  - the universe, residuals, s, held set and decisions were bit-for-bit unchanged.
- **Random-bond placebo (seed 20261208):**
  - gross **−0.008 bp a trade** (2,269 trades, SE 0.021), daily t −0.10. It passes.
  - Across 11 seeds: mean +0.020; range −0.008 to +0.051; daily t at most 0.64.
  - One information seed is at +0.051, so a placebo gross near 0.02-0.05 bp is plausible from the machinery alone. That is a third to a half of the rule's 0.10.

## By year (entry year for per-trade numbers)

| year | trades | gross bp/trade | net bp/trade | daily net t | net at half-spread bp/trade |
|---|---|---|---|---|---|
| 2018 | 319 | +0.18 | +0.11 | 0.68 | −1.67 |
| 2019 | 403 | +0.15 | +0.09 | 0.73 | −2.32 |
| 2020 | 296 | −0.05 | −0.12 | −0.07 | −5.26 |

## By hedge sector

| sector | trades | gross (SE) | net | half-spread round trip | fallback share |
|---|---|---|---|---|---|
| ZT | 332 | +0.12 (0.07) | +0.06 | 4.4 | 41% |
| ZF | 180 | +0.21 (0.10) | +0.16 | 2.8 | 46% |
| ZN | 98 | +0.24 (0.27) | +0.18 | 3.9 | 72% |
| TN | 69 | −0.19 (0.35) | −0.25 | 4.2 | 91% |
| ZB | 140 | +0.10 (0.06) | +0.01 | 1.7 | 81% |
| UB | 199 | +0.00 (0.06) | −0.08 | 1.3 | 89% |

## Residual impulse path (fig 1)

Mean residual in bp, on the fixed-pair fit:

| | h = −20 | h = 0 | h = 1 | h = 10 | h = 20 |
|---|---|---|---|---|---|
| bought bond | −0.34 | 1.05 | 0.79 | 0.76 | 0.76 |
| DV01-weighted hedge | −0.27 | −0.04 | | +0.19 | +0.30 |
| spread | | 1.09 | | 0.58 | 0.48 |

- On the stable curve, s ≥ 2 picks bonds that have **cheapened steadily for about 20 sessions**, not one-day spikes.
- After day 1 the bond's residual does not revert.
- About half of the spread's decay comes from the hedge bonds cheapening, not from the bought bond richening.
- The cumulative trade gross by holding session is noisy: −0.10 to +0.12 bp, SE about 0.07. It ends at +0.12 bp at session 10.

## Hedge, financing and overlap

- **Fallback hedge:** 63% of trades (643) used a single bond. Reasons:
  - no fair bond within 3 years on one side: 292;
  - duration not bracketed: 235;
  - hedge order below the desk-v1 fitted size: 114;
  - a bracket leg failed its entry check: 2.

  At the long end, the bracket hedge is the exception.
- **SOMA fee:** 13 of 1,393 hedge shorts (0.9%) paid a fee above 5 bp on at least one night. The cost is negligible.
- **EOM-1 correlation:** −0.01 on all 741 days, and −0.08 on the 131 days both were active.
- **Level exposure:** −0.23 bp of daily gross per bp of ZN yield change (correlation −0.06). Single-bond hedges leave a small duration mismatch.
- **Tau switches:** 18.6% of entries fall on days when the free fit changes its tau pair (16.5% of all sessions). With the fixed pair, selection no longer depends on those switches.

## Doubts

1. **The fixed pair is a full-sample choice.** It is a single hyperparameter, and it won by about 1% of loss over (1, 5). Another loss weighting could pick another pair.
2. **My universe reading differs from the library's.** I exclude the two most recently auctioned new issues. `cashrv.curve` excludes the when-issued bond plus the two latest issued bonds. My universe has 165,332 bond-days against 164,868 in NOISE-1, so trade-by-trade matching with Codex will differ near auctions.
3. **Residual decay and P&L differ.** The residual spread decays 0.51 bp over ten sessions, but the trade earns 0.10 bp. I did not split the gap into its likely parts: the 11:30 signal against the 15:30 entry, the BUY versus EOD quote side, and residual weights versus DV01 weights.
4. **The registered spike rule distorts daily risk in March 2020.** It inflates the daily SD, and so it also drives the "without the best five days" and floored-t results. Trade totals are unaffected; the raw-marks variant gives a net t of 0.16.
5. **The placebo gate is noisy.** The registered seed passes, but one of the 11 seeds lands just above 0.05 bp.
6. **Possible full-file read in the EOM-1 helper.** I bounded the EOM-1 futures marks at 2020-12-31. I did not check whether the library's GSW DV01 helper loads later rows of the published GSW file internally.

## Reading

- **Engineering:** the run is clean. All controls pass and the tau pair is frozen.
- **Fit noise:** the stable fit removes most of the fit noise, as NOISE-1 predicted.
- **But no tradable reversion is left.** Gross is about a third of CRES-1's 0.29 bp, below 3 × the desk round trip, and negative in 2020. At survey half-spreads it loses heavily.
- **Before Codex reads 2021-2024:** compare the two development runs, especially the gross per trade, the fallback share and doubt 2.
