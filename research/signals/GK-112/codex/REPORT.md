# GK-112 · Post-release first-minute reversal

## Round 2

**Part A · Reject the registered reversal.** The corrected ZN net means are −5.43 price bps per eligible event in development and −3.09 in validation. The round-1 estimates were −5.39 and −3.22. Event counts stay at 465 and 207. Both registered loss criteria trigger. [Pre-registration](../README.md) · [Round 1 review](../review_r1.md) · [Machine-readable results](results.json)

1. Apply the updated quality rules. The October 3, 2014 vendor gap is an explicit exclusion. The TN history before January 12, 2016 is a different contract and is excluded. The August 5, 2018 Sunday session label is excluded from the volatility history.
2. Use an exit bar that starts strictly before the deadline and follows the entry bar. Re-evaluate the entry for each horizon. Exit staleness now counts whole seconds between the end of the selected bar and the effective deadline.
3. Restart the 24-event scale after the missing holdout and apply a half-tick floor when the trailing median is zero. The floor uses the current event's dated tick and pre-release price. The synthetic checks cover zero scales, the restart, timing boundaries and canceled or unpriced continuation fills. The real-tape causality check also covers the first scored seen event after the restart.
4. Join each dated front to its instrument definition and use that tick size for both the quoted spread calibration and historical cost translation. Convert one full spread plus $2.50 at each event's entry price.
5. Include flat positions in headline means and report gross and net means over nonzero fills alongside them. The local ledger's net column now uses price bps per executed trade.
6. Fix the volatility terciles using development cutoffs. Classify the 60-second kill test as **not applicable** because the one-second baseline has a nonpositive mean.
7. Recompute the 216 reversal cells, the placebos, delay decay and robustness results. The revised price-path figure shows both the full release window and follow-through from minute one. Add the 36 development continuation evaluations to the local trial ledger, with separate multiple-testing families. [Study code](study.py) · [Trial ledger](trials.csv)

### Part B · Exploratory ZN continuation proposal

**Follow first-minute moves of at least two trailing median moves, using one ZN contract and a three-minute deadline.** A large release repricing can continue as orders arrive after the first minute. In these data, the selected rule's gross gain is smaller than its modeled cost in both windows. It is a candidate for comparison in GK-112C and fails the economics test as a standalone rule on the studied sample.

- **Universe and filters.** Use the front ZN contract on all registered 08:30 ET Employment Situation, CPI, PPI, ECI and import/export price mornings, one observation per date. Use the prior-session-volume front mapping. The reference calendar excludes roll sessions, vendor-degraded UTC dates, blacklist dates, dates without a front mapping and dates without a trade in `[08:29, 08:30)`. Verify that traded bars match the dated front ID. Skip trading if a second scheduled release falls after 08:30 and through the exit deadline.
- **Signal and size.** Take the last close in `[08:25, 08:30)` as `P₋` and the last close in `[08:30, 08:31)` as `P₁`. Compute `r₁ = 10,000 × (P₁ − P₋) / P₋`. Divide by the median absolute `r₁` of the previous 24 reference mornings across the five series, using a half tick at `P₋` only if the median is zero. Leave a morning's move undefined if its first minute has no trade. Leave the score undefined during burn-in or if the current move or any of the preceding 24 moves is missing. Clip the score to ±5. At 08:31:01 ET, go long one contract if the score is at least +2, short one if it is at most −2, and flat otherwise.
- **Entry and exit.** Model entry at the open of the first traded second in `[08:31:01, 08:31:06)` ET. Cancel the entry if the window elapses without a print and record zero P&L for that eligible morning. Exit at the fixed 08:34:01 ET deadline, independent of the fill time. Mark the exit to the last 1-second close strictly before the deadline and in a later bar than entry. Count any entered position without such a close as unpriced. It invalidates net inference for that window. Both fills must be for the same front contract and session.
- **Cost.** Fix the base round trip at one ZN quoted tick plus $2.50 per filled contract, or $18.125. Convert it to price bps at each fill's entry price. The stress uses 1.5 ticks plus $2.50, or $25.9375. These fixed amounts keep the selection independent of the later quote sample. The last-trade proxy leaves actual executable prices uncertain.

The development search evaluated **36** cells, using one root (ZN), horizons of 1, 2 or 3 minutes, delays of 1 or 5 seconds, thresholds of 0.5, 1 or 2, and either all five release series or the union of CPI and Employment Situation. Every candidate used one contract, a five-second entry window and the same cost model. The selector maximized the stressed per-event NW(1) t among candidates with at least 50 fills, finite t and zero unpriced fills. Ties follow the listed order of release set, horizon, delay, then threshold. All 36 qualified for ranking. Zero had positive mean net P&L at base cost or under stress. The smallest one-sided Holm-adjusted p was 1.000 in each cost case. Validation was already seen by all four researchers in Round 1 and is descriptive. Only the frozen rule was scored there. [Continuation grid and chosen parameters](results.json)

| Window | Events / fills | Gross / event | Net / event | Net NW t | 95% net / event interval | Gross / trade | Net / trade | Net / trade, USD | Stressed net / trade | Stressed NW t |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Development | 465 / 119 | +0.353 | −0.013 | −0.06 | [−0.402, +0.376] | +1.379 | −0.050 | −$0.27 | −0.666 | −0.86 |
| Validation | 207 / 61 | +0.413 | −0.016 | −0.05 | [−0.710, +0.678] | +1.401 | −0.054 | −$1.22 | −0.681 | −0.57 |

P&L in the table is in price bps except the USD column. The average base cost per fill was 1.430 in development and 1.455 in validation. The Spearman ICs were +0.076 and +0.084, with NW t of +1.37 and +1.07. The 119 development entry signals all filled within five seconds. One of 62 validation signals timed out. There were zero unpriced fills or conflicts with a second scheduled release. Among fills, the largest entry wait was three seconds in development and one second in validation. The largest exit gap after the final trade bar completed was eight seconds in development and one second in validation. Under stress, net per eligible event was −0.171 and −0.201 price bps. The five-second-delay cell for this same specification earned −0.053 per event at base cost in development.

**Proposed kill list for a single blind run.** Use the entire January 1, 2024 to July 31, 2025 holdout and the first 100 scheduled release mornings after November 20, 2026. Fix the accrual rule before the run. Seed each cohort's scale with the prior 24 eligible mornings observable at that point, or restart after a data gap. Pool chronologically with NW(1) lag pairs within each cohort. Report the cohorts separately. Claude owns the confirmation run.

1. Fail data and sample adequacy if an entered trade is unpriced, there are fewer than 40 filled trades pooled or fewer than 12 in either cohort, or executable quotes are missing at either leg of more than 2% of modeled fills. At the start of the modeled fill second and at the exit deadline, take the last available noncrossed bid and ask, at most one second old, with at least one contract shown on the required side.
2. Kill if the pooled base net mean per eligible event is ≤ 0, its NW t is < 2.5, or either cohort's base net mean is ≤ 0. Also kill if mean net over trades with executable quotes is ≤ 0. In that check cross the actual bid or ask at each leg and charge the $2.50 fee.
3. Kill if the pooled net mean with 1.5 ticks plus fees is ≤ 0 or its NW t is < 2.
4. Kill if switching from a one- to a five-second delay, with the same three-minute horizon and five-second entry window, retains less than 70% of a positive pooled base mean. Also kill if the identical rule on eligible non-release weekdays at 08:30 gives positive net with NW t ≥ 2. Use its own prior 24 pseudo-events for scale and exclude all mornings with a catalogued 08:30 release.

## Primary result

Gross and net price bps are size-adjusted and use all eligible events, including flats. Hit rate uses that same denominator. Round-trip cost is the average cost for one contract before applying absolute position size.

| Window | Events | Gross / event | Net / event | Net median | Round-trip cost | Net NW t | Hit rate | Annual Sharpe | Spearman IC | IC NW t | Forward slope on r₁ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Development, 2010-06-07 to 2019-12-31 | 465 | −3.22 | −5.43 | −0.36 | 1.43 | −3.86 | 34.8% | −1.23 | −0.098 | −1.94 | +0.072 |
| Validation, 2020-01-01 to 2023-12-31 | 207 | −0.68 | −3.09 | −0.67 | 1.46 | −1.03 | 37.2% | −0.50 | −0.034 | −0.46 | +0.011 |
| Seen, 2025-08-01 to 2026-11-20 | 39 | +10.18 | +6.95 | 0.00 | 1.67 | +0.75 | 43.6% | +0.60 | +0.211 | +1.43 | −0.164 |

| Window | Trades | Gross / trade (price bps) | Net / trade (price bps) | 95% net / event interval (price bps) | Worst decile (price bps) | Net USD / event | Net yield-equivalent bp / event |
|---|---:|---:|---:|---:|---:|---:|---:|
| Development | 420 | −3.57 | −6.02 | [−8.19, −2.67] | −70.94 | −$69.24 | −0.86 |
| Validation | 190 | −0.74 | −3.37 | [−9.01, +2.82] | −90.31 | −$35.81 | −0.49 |
| Seen | 36 | +11.02 | +7.53 | [−11.12, +25.03] | −97.59 | +$77.43 | +1.10 |

One unit of signal represents one contract. Continuous positions can be fractional. Signed yield-equivalent P&L divides price bps by the fixed ZN duration of 6.3 years. Raw yield changes have the opposite sign of raw price changes.

### Registered kill criteria

| Criterion | Verdict | Evidence |
|---|---|---|
| 1. Development net mean ≤ 0 or NW t < 2.5 | Triggered | Mean −5.434 price bps and NW t −3.859. |
| 2. Validation net mean ≤ 0 or < one-third of development | Triggered | Mean −3.094 price bps. |
| 3. Same-clock non-release placebo shows a positive effect with t ≥ 2 | Clear | Development net mean −1.782 price bps, t −4.339. Gross mean +0.256 price bps, t +0.627. |
| 4. A 60-second delay keeps less than 50% of the one-second net mean | Not applicable | The one-second baseline was −5.434 price bps. The 60-second delay reduced the loss to −4.345. |
| 5. Holdout net mean ≤ 0 | Pending | The holdout is absent from the extract and reserved for the owner. |

![ZN cumulative gross and net event P&L in each study window](cumulative_pnl.png)

Cumulative net P&L finished at −2,527 price bps in development and −640 in validation. The panels have different vertical scales. The seen estimate comes from 39 events and has a wide confidence interval. Seen CPI contributed the largest gain on September 11, 2026 (+220 price bps after sizing) and the largest loss on October 14 (−211).

## Implementation and conventions

1. **Calendar and panels.** Match the extract's 769 timestamps and release labels to the bundled calendar, and verify windows against `configs/holdouts.toml`. Anchor at 08:30 New York time and process timestamps in UTC. Exclude degraded UTC dates, quality-rule exclusions, missing front references and roll sessions. Match instrument IDs to `rolls.parquet`. The available calendar records zero later releases inside the registered windows. Coverage of historical announcements outside these series is incomplete. [Employment Situation](https://www.bls.gov/bls/news-release/empsit.htm) · [CPI](https://www.bls.gov/bls/news-release/cpi.htm) · [PPI](https://www.bls.gov/bls/news-release/ppi.htm) · [ECI](https://www.bls.gov/bls/news-release/eci.htm) · [Import/export prices](https://www.bls.gov/bls/news-release/ximpim.htm)
2. **Signal.** Construct the pre-release price and first-minute move as described above. Take the negative of the clipped score for the continuous reversal. The threshold variants use unit-sized trades in the opposite direction from moves at or above their absolute score threshold. Validation inherits the prior contiguous events. The seen scale restarts after the missing holdout and first becomes usable on March 5, 2026. A missing first-minute trade leaves the move undefined and carries that missing observation through the 24-event history.
3. **Timing.** Enter at the first observed bar's open at or after `08:31:00 + delay`. Exit at the latest bar close with start strictly before `08:31:00 + delay + horizon`. Require a later bar than entry. A scheduled release inside the holding window moves the deadline to one second before that release. The reversal uses observed trade bars without an imposed entry timeout or a stale-exit cutoff.
4. **Costs.** Estimate one full quoted width per round trip from the median spread in ticks over eligible release mornings in `[08:31, 09:01)` ET from November 28, 2025. The later quote sample calibrates the registered historical P&L model. The feature and rules use earlier information. For the reversal, apply the calibrated tick count to each morning's tick from `instruments.parquet` and convert the spread plus $2.50 to price bps at entry. Charge by absolute position size. Stress adds half a spread per round trip.
5. **Inference.** Use a lag-one Bartlett Newey–West estimator without a degrees-of-freedom correction for the net mean and the rank-regression slope. The Spearman IC uses average-tie ranks of the position and raw forward return, including threshold flats when the forward return is observed. The unranked OLS slope regresses forward price bps on raw first-minute price bps. Annualize the sample Sharpe using scored events per declared calendar year. The worst decile averages the lowest `ceil(n/10)` net returns.
6. **Volatility and eras.** Take the square root of mean daily realized variance across the prior 20 completed, eligible CME sessions. Each daily variance sums squared consecutive 1-minute log returns within one session and instrument. Exclude the Sunday session label and, as with returns, degraded, blacklisted and roll sessions. Restart after the missing interval. Fit tercile cutoffs of 34.769 and 39.633 price bps on the 465 development events with a usable score and vol. Apply the same boundaries to every window. The MDP 2 split is before November 20, 2015. These classifications are descriptive.
7. **Causality.** Corrupt every OHLCV bar at or after the 08:31:01 decision, then separately truncate the tape there. The moves, scale and scores through the cut agree exactly on November 17, 2010, June 14, 2017, December 14, 2023 and March 5, 2026. The registered grid is scored on development. All 252 strategy evaluations are in the local merge-ready ledger. [Study code](study.py) · [Trial ledger](trials.csv)

## Robustness and research gates

| Development root | Events | Net / event (price bps) | Net / trade (price bps) | NW t | IC |
|---|---:|---:|---:|---:|---:|
| ZT | 330 | −1.94 | −2.57 | −5.57 | −0.137 |
| ZF | 466 | −3.73 | −4.10 | −3.97 | −0.098 |
| ZN | 465 | −5.43 | −6.02 | −3.86 | −0.098 |
| TN | 177 | −4.87 | −5.39 | −1.98 | −0.086 |
| ZB | 464 | −8.81 | −9.76 | −3.49 | −0.093 |
| UB | 461 | −9.77 | −10.62 | −2.94 | −0.080 |

Every development calendar year and individual release type had negative mean net P&L. Employment Situation was weakest in development at −10.64 price bps per event across 106 events. CPI was weakest in validation at −17.24 across 47. The low, middle and high volatility groups averaged −5.25, −4.79 and −6.27 in development and −0.14, +3.64 and −6.98 in validation. The lone joint ECI and import/export price morning was February 10, 2026, during seen burn-in.

| Gate | Outcome | Evidence |
|---|---|---|
| G0 · Data trust | Open | ZN recorded trades in 27,322 of 27,324 eligible release-window minutes. The native 1m and 1s-derived closes and volumes match on overlapping minutes. Independent spot checks and full-session feed completeness remain unverified. |
| G1 · Predictive | Fail | Pooled development and validation IC −0.074, NW t −1.77. IC was positive in 69 of 156 estimable months (44.2%, minimum three events) against the 70% requirement. |
| G2 · Decay and delay | Fail | Baseline net and IC were negative. The one-second ICs at 5, 15 and 30 minutes were −0.104, −0.104 and −0.098. |
| G3 · Robustness | Fail | Zero of six roots had positive development net P&L or IC at the primary settings. ZN development net was −6.81 price bps in MDP 2 (257 events) and −3.74 in MDP 3 (208). |
| G4 · Economics | Fail | With 1.5 times the spread plus fees, net mean was −6.39 price bps in development, −4.14 in validation and −5.69 pooled (NW t −4.20). |

![Mean ZN price path from five minutes before through forty minutes after release, with early follow-through](release_price_path.png)

The top panels average the last trade of each minute relative to the pre-release close by the sign of the first-minute move. The shading marks the nominal reversal holding interval. The bottom panels measure change after minute one in the direction of that move. At minute two, the two development groups continued by +0.58 and +0.54 price bps on average. The two validation groups moved −0.05 and −0.06 in the original direction. These paths equal-weight nonzero first-minute moves and include prices before the simulated entry.

## Placebos and delay

The same-clock placebo uses weekdays outside the five-series 08:30 calendar. The random-minute placebo assigns one uniform anchor from 09:30 through 11:30 ET inclusive per eligible release morning, using seed 112. Each uses its own prior pseudo-events for scale. Zero assigned minutes coincided with a scheduled release in the available calendar. The scale floor admitted 53 additional development random-minute cases and one additional development same-clock case.

| Placebo | Window | Events | Gross / event | Gross NW t | Net / event | Net / trade | Net NW t | IC |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Same clock, non-release | Development | 1,843 | +0.26 | +0.63 | −1.78 | −2.46 | −4.34 | +0.018 |
| Same clock, non-release | Validation | 806 | −0.12 | −0.15 | −2.16 | −2.87 | −2.67 | +0.032 |
| Same clock, non-release | Seen | 241 | −0.95 | −0.96 | −3.10 | −4.15 | −3.10 | −0.027 |
| Random minute, release day | Development | 464 | +0.12 | +0.26 | −1.27 | −2.14 | −2.78 | +0.016 |
| Random minute, release day | Validation | 207 | +1.07 | +0.76 | −0.55 | −0.91 | −0.39 | +0.106 |
| Random minute, release day | Seen | 39 | +2.49 | +1.22 | +0.72 | +1.27 | +0.37 | +0.118 |

The sign flip negates gross P&L and IC and pays the same costs. The paired gross and summed IC are exactly zero. Flipped net averaged +1.01 price bps per event in development (NW t +0.74) and −1.74 in validation (NW t −0.59). It is the registered arithmetic control. Within-window signal shuffles use 4,096 draws. Expected IC and expected excess gross over random pairing are zero. Mean shuffled ICs were +0.0010, +0.0004 and +0.0038 across the three windows. The development upper-tail permutation p for the reversal IC was 0.984.

| Development delay | Events | Gross / event (price bps) | Net / event (price bps) | Net / trade (price bps) | Net NW t | IC |
|---|---:|---:|---:|---:|---:|---:|
| 1 second | 465 | −3.22 | −5.43 | −6.02 | −3.86 | −0.098 |
| 5 seconds | 465 | −3.09 | −5.30 | −5.87 | −3.81 | −0.099 |
| 60 seconds | 465 | −2.13 | −4.34 | −4.81 | −3.18 | −0.053 |

## Multiple testing

The development reversal family contains 216 cells and includes the primary cell once. Holm adjusts the two-sided rank-IC NW p-values and, separately, the one-sided net NW p-values. The smallest raw p-value for IC was 0.0103, in the continuation direction, and the smallest raw p-value for positive net was 0.4225. Both minimum adjusted p-values were 1.000. One cell had positive mean net P&L.

That cell had the highest reversal Sharpe, +0.061 annualized, on TN with a five-minute horizon, 60-second delay and `|z₁| ≥ 1`. It earned +0.077 price bps per event across 177 events and +0.152 over 90 trades, with NW t +0.20. Its per-event Sharpe was 0.01424. The cross-cell per-event Sharpe standard deviation of 0.08026 and nominal 216-cell count imply a null maximum of 0.22397. With sample skew 0.178 and Pearson kurtosis 8.11, the deflated Sharpe probability was **0.0027**. This uses the single-event sampling approximation and a nominal count of correlated specifications. [Bailey and López de Prado, *The Deflated Sharpe Ratio*](https://doi.org/10.3905/jpm.2014.40.5.094)

## Data findings

- **ZN attrition.** The calendar contributes 497 development, 208 validation and 64 seen mornings. The degraded flags removed June 12 and 13, 2014, January 15 and March 13, 2019, and April 10, 2026. The roll mask removed June 1, 2012 and June 1, 2018. The updated blacklist removed October 3, 2014. April 14, 2017 and April 10, 2020 lacked a front reference. The November 28, 2025 incident was blacklisted and absent from the scheduled study events. The eligible counts before burn-in were 489, 207 and 63. The two 24-event burn-ins account for all further ZN losses.
- **Trade gaps.** Both ZN resolutions lack a traded minute at 12:34 UTC on April 30, 2019 and at 12:59 UTC on August 13, 2020. All 27,322 common minutes had identical closes and volumes. The validation entry waited up to 27 seconds after 08:31:01. Development had 264/465 exits with at least one whole second between the selected bar's end and the deadline, and a maximum gap of 54 seconds. A stale print can misstate the executable price. ZT had seven development mornings without a first-minute trade and 130 observations with incomplete history after burn-in. Of 17 zero-median cases, the half-tick floor supplied 16 scored events.
- **Rolls, ticks and time.** The 1s bars match the dated front ID. Instrument IDs and roll flags in the 1m panel agree with the roll reference. The native partitions required chronological sorting and contain a Sunday-labelled August 5, 2018 session. The TN contract-identity rule accounts for 287 development exclusions. ZT's dated definitions use 1/128 of a point through the November 30, 2018 front session and 1/256 beginning December 3, 2018 when the March 2019 contract became front.
- **Large events.** The November 8, 2013 Employment Situation move in `ZNZ3` was −101.72 price bps, from 127.500000 to 126.203125. The 08:30:59 ET bar traded 131 contracts and the 08:31:01 bar opened at the same price. The October 15, 2014 PPI date produced the largest development loss (−262.39 price bps after sizing). The `ZNZ4` entry and exit were 128.156250 and 128.828125 with trade-bar volumes of 1,819 and 100 respectively. MDP 2 may include system-priced spread-leg prints. The negative average on MDP 3 limits how much that can explain. [Panel documentation](../../../../src/ustalpha/data/panels.py)
- **Spread and capacity.** All six roots had a one-tick median width. ZN had 91,465 valid quote seconds across 52 eligible dates from December 3, 2025 to November 17, 2026. The width reached two ticks at some seconds. ZN cost $18.125 base and $25.9375 under stress. At 08:31:01, the median smaller of displayed bid and ask sizes was 491.5 contracts and the 10th percentile was 57.3. Historical spreads, market impact and the displayed depth at actual fills remain uncertain.

## What I would change

Use synchronized quotes and actual release times from a broader official calendar. Measure decay on quote midpoints and price the entry and exit at the executable sides of the book. Freeze the entry timeout and quote-age rule with the holding horizon, and track how frequently a timed exit has a current quote. The distinct continuation mechanism gets its own rule and blind sample as specified above. [Fleming and Remolona, *Price Formation and Liquidity in the U.S. Treasury Market*](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=152709)

## Website copy

On each scheduled 8:30 a.m. Eastern release morning from the U.S. Bureau of Labor Statistics, the test measures the front 10-year Treasury note futures price change from the last trade before the announcement to the last trade of the first minute after it. A larger move relative to the median absolute move over the previous 24 eligible releases produces a larger position, up to a cap. The reversal trade sells after an increase or buys after a decline. It enters at the first print from 8:31:01 a.m. and exits at the last print in a completed bar before 9:01:01 a.m. Spread and fees are deducted. The reversal lost money in development and validation, and the proposed short continuation rule also lost money after costs.

## Reproduction

With `USTALPHA_DATA_DIR` pointing to the supplied extract, run from the worktree root.

```sh
study_dir=research/signals/GK-112/codex
PYTHONDONTWRITEBYTECODE=1 MPLBACKEND=Agg MPLCONFIGDIR="$study_dir/.mpl" \
  .venv/bin/python "$study_dir/study.py"
```

The script regenerates `results.json`, `trials.csv` and both PNGs. Repeated runs produced byte-identical files. Undefined statistics use JSON `null`. A separate UTC timestamp calculation and statsmodels reproduced the primary and selected continuation sample sizes, gross and net means, ICs and HAC t statistics, and verified the Holm adjustments.
