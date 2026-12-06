# ROLL-2 and RREV-1 · Codex round 1

**L1 verdicts. ROLL-2 (H1) rejected at development gate 1. RREV-1 (H2) rejected at development gate 1.** H1 earned +0.099 bp per eligible contract-roll in development and +0.074 bp in validation at `spread-v1`. Its development roll-date Newey–West t was 1.39 against the required 1.50. H2 earned −0.065 bp in development and −0.187 bp in validation. The realized development roll-date SDs were 0.447 bp for H1 and 0.455 bp for H2 against the 0.29 bp prior. Using those SDs, the independent-roll net effect needed to reach t = 1.5 was about 0.115 bp for H1 and 0.117 bp for H2, up from the registered 0.075 bp. The holdout is sealed.

## Primary results

All results are per eligible contract-roll in bp of front-leg yield at USD 3,000 DV01 per unit. A zero H2 signal contributes zero P&L and cost. The t, SD and annualized Sharpe use the equal-weighted ZN, ZB and UB FND series at four observations per year. The Newey–West lags are three in development and two in validation.

| Hypothesis | Window | FNDs | Trades / eligible | Gross bp | Cost bp | Net bp | Net USD | Net bp per trade | Gross spread ticks | NW t | Roll-date SD | Ann. Sharpe |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| H1 | Development | 34 | 102 / 102 | +0.189 | 0.090 | +0.099 | +296 | +0.099 | +2.71 | +1.39 | 0.447 | +0.44 |
| H1 | Validation | 16 | 48 / 48 | +0.159 | 0.086 | +0.074 | +221 | +0.074 | +3.52 | +0.84 | 0.290 | +0.51 |
| H2 | Development | 34 | 69 / 102 | +0.007 | 0.073 | −0.065 | −196 | −0.097 | −0.65 | −0.75 | 0.455 | −0.29 |
| H2 | Validation | 16 | 35 / 48 | −0.119 | 0.068 | −0.187 | −561 | −0.257 | −4.17 | −4.13 | 0.229 | −1.63 |

| Hypothesis | Window | Best FND / net bp | Mean without best | Worst FND / net bp | Mean without worst | Leave-one-year-out t range |
|---|---|---|---:|---|---:|---|
| H1 | Development | 2011-02-28 / +1.648 | +0.052 | 2015-02-27 / −1.452 | +0.146 | +0.85 to +1.99 |
| H1 | Validation | 2022-11-30 / +0.581 | +0.040 | 2020-08-31 / −0.440 | +0.108 | +0.11 to +2.72 |
| H2 | Development | 2011-02-28 / +1.598 | −0.116 | 2015-02-27 / −1.239 | −0.030 | −2.52 to −0.39 |
| H2 | Validation | 2019-11-29 / +0.200 | −0.213 | 2022-05-31 / −0.449 | −0.170 | −3.88 to −2.88 |

| Hypothesis | Window | ZN net | ZB net | UB net | Legged `tick-v1` net | `desk-v1` net at decision size |
|---|---|---:|---:|---:|---:|---:|
| H1 | Development | +0.318 | −0.089 | +0.067 | −0.157 | +0.102 |
| H1 | Validation | +0.085 | −0.023 | +0.159 | −0.164 | +0.072 |
| H2 | Development | −0.029 | −0.124 | −0.043 | −0.245 | −0.055 |
| H2 | Validation | −0.222 | −0.097 | −0.242 | −0.366 | −0.184 |

The front-minus-next spread fell by a mean of 2.71 spread ticks in development and 3.52 in validation. H1 depended heavily on ZN in development. Its pooled net fell from +0.176 bp in 2010–2014 to +0.012 bp in 2015–2018. H2 fell from −0.028 to −0.108 bp across the same halves. H1 earned +0.106 bp around the February 2020 roll and lost −0.309 bp around the May roll. H2 earned −0.440 and +0.069 bp in those two windows, respectively. February preceded the March basis-trade unwind and May followed it. The year and root breakdowns and both February and May FND cross-sections are in [results.json](results.json).

## Registered kill criteria

| Item | H1 evidence and verdict | H2 evidence and verdict |
|---|---|---|
| 1. Development | **Triggered.** Net +0.099 bp and NW t 1.39. | **Triggered.** Net −0.065 bp and NW t −0.75. |
| 2. 2015–2018 | **Pass.** Net +0.012 bp. | **Triggered.** Net −0.108 bp. |
| 3. Gross benchmark | **Pass.** Settlement-marked H1 beat the mean of two paired controls by +0.510 bp, t 2.24. | **Triggered.** Causal drift-neutral gross −0.065 bp, t −0.90. |
| 4. Sign or non-roll benchmark | **Pass.** Gross +0.478 bp for ZN and +0.045 bp for pooled ZB/UB. ZB alone was −0.023 bp. | **Pass.** Settlement-marked H2 beat the mean of two paired controls by +0.271 bp, t 2.26. |
| 5. Validation | **Pass.** Net +0.074 bp. | **Triggered.** Net −0.187 bp. |
| 6. Conditional legging stress | **Not applicable.** Items 1–5 must pass. Development stress net was −0.157 bp. | **Not applicable.** Items 1–5 must pass. Development stress net was −0.245 bp. |

Benchmark (a) is zero. The entries below give mean gross contrasts in bp and FND-series Newey–West t. The matched controls use the two earlier non-roll months of the same pair. Both months and the roll are present for all primary contract-rolls. Drift-neutral H2 starts after the eight-roll warmup and carries forward the earlier same-root history into validation.

| Benchmark | Development bp / t | Validation bp / t |
|---|---:|---:|
| (b) H1-settle minus controls | +0.510 / +2.24 | +0.211 / +1.53 |
| (d) H2-settle minus controls | +0.271 / +2.26 | −0.057 / −1.30 |
| (e) H2 drift-neutral gross | −0.065 / −0.90 | −0.088 / −1.78 |

Development H1-settle earned +0.188 bp gross. The first and second controls earned −0.684 and +0.038 bp, respectively. Their divergence matters because the front contract is farther from delivery in the first control. Development H2-settle earned +0.006 bp gross, with the two controls at −0.449 and −0.080 bp. The positive H2 contrast measures a relative improvement over losing controls. Validation H2-settle and its controls averaged −0.100 and −0.044 bp, respectively. Benchmark (c) gave H1 net in ZT and ZF of −0.072 and +0.199 bp in development, then +0.289 and +0.035 bp in validation. H2 lost in both controls and both windows. The four root-control t-statistics per hypothesis are recorded in the results.

## Methods and checks

The dated contracts, listed spreads and FNDs were reconciled to `roll_schedule` and `add_business_days`. Each valuation used its own dated pair, with entry at the 15:00 mark of FND−10 and exit at FND−2. The primary rules follow the registered C1-plus-settlement hierarchy. Definition 5's settlement fallback is the departure from shared C1. The front reference used the 14:59 bar for all 150 primary entries. All six Thanksgiving exits, on 2010-11-26 and 2021-11-26, used that session's settlement spread. Every primary session stayed at its scheduled offset. Each root had 34 development and 16 validation rows. H1 traded all 150 and H2 traded 104, with 46 zero-signal rolls explicitly listed.

Gross is the signed points move converted with the registered fixed duration and the entry front reference. The roll-side settlement benchmarks retain that reference for comparability. The control months use the front settlement at their exact L−10 entry and the two-leg settlement spread at both endpoints. These paired benchmarks and the expanding drift adjustment use gross bp as registered. `spread-v1` used the instrument ID, symbol and date to resolve the listed tick. Legged `tick-v1` used both dated outright ticks. The pooled desk view uses four orders at USD 3,000 DV01 each.

H2 uses the latest settlement of both legs by each signal endpoint, subject to both publication timestamps preceding the actual entry. All 150 primary signals used their scheduled dates, with a minimum publication lead of 1,039.7 minutes. One non-roll control needed the signal fallback. For UB's March 2020 control, the L−11 settlement on March 16 arrived after the control entry, so the signal used March 13. S2 chooses the latest published observation on each leg strictly before entry, then compares the resulting share with the same root's earlier shares. Both legs' qualifying dates agreed on all 150 rolls and the smallest publication lead was 274.2 minutes. The aggregate open-interest path uses published values assigned to each trade date, while S2 uses its point-in-time cutoff. The reference builder infers some earlier open-interest trade dates from the most recent settlement publication, which limits interpretation of the exact migration day.

Synthetic fixtures covered DST, the 14:59/15:00 boundary, a missing exit with and without a settlement, position and cost arithmetic, and `assert_causal` for signal, open interest and their trailing rules. On 150 real pairs, the replay corrupted 94,361 bar rows starting at or after the exit clock and 1,788 settlement values dated after exit, then separately truncated those rows. The positions, marks, signals and roll set agreed in both checks. Corruption of 2,244 settlement values dated or published after exit preserved entries, signals, positions and roll membership. Corrupting 5,835 settlement values dated FND−10 or later preserved H2's signals. Perturbing 3,912 open-interest values published at or after entry preserved the entry shares. A separate calculation reconciled the primary roll ledger, then reproduced the primary and benchmark (b), (d) and (e) means, SDs and t-statistics with statsmodels HAC.

## Spread quotes, liquidity and timing

The development 14:59 listed-minus-settlement median was zero in all six roots, within the one-outright-tick tolerance. ZN, ZB and UB had 491, 413 and 229 paired sessions, respectively. Their median absolute differences were 0.50, 0.25 and 0.25 outright ticks. Negating the listed prices would put the signed median differences at −87.50, −84.75 and −61.75 outright ticks. Native front-minus-next marks passed the check in every root.

| Window | Endpoint | Listed 14:59 | Earlier listed C1 | Settlement spread |
|---|---|---:|---:|---:|
| Development | Entry | 30 / 102 | 60 / 102 | 12 / 102 |
| Development | Exit | 96 / 102 | 3 / 102 | 3 / 102 |
| Validation | Entry | 18 / 48 | 24 / 48 | 6 / 48 |
| Validation | Exit | 45 / 48 | 0 / 48 | 3 / 48 |

On FND−10 through FND−2, the development median number of listed-spread bars between 14:00 and 14:59 was 20 in ZN, 13 in ZB and eight in UB. Validation medians were 49, 25 and 49.5. Exact 14:59 listed bars covered 68%, 56% and 47% of those development sessions. The one-tick cost is a registered assumption. The extract measures the presence of trades, with executable depth, bid–ask spreads and fills at the designated marks unobserved.

Both endpoints were listed C1 marks on 87 development and 40 validation contract-rolls. Their H1 net was +0.098 and +0.056 bp. The complete three-root development subset had 21 dates and t 1.68. On the same 87 contract-rolls H1 gross was +0.192 bp with C1 and +0.188 bp with settlement marks. Validation's 40 matched rows gave +0.144 and +0.131 bp, respectively. H2 net on the listed-only subset was −0.079 and −0.223 bp. This coverage diagnostic uses a subset of the registered sample.

| Step starting at FND offset | Development long-spread change, bp | Validation long-spread change, bp |
|---:|---:|---:|
| −10 | −0.008 | −0.008 |
| −9 | +0.070 | +0.014 |
| −8 | −0.042 | +0.020 |
| −7 | +0.020 | −0.087 |
| −6 | −0.080 | −0.042 |
| −5 | −0.102 | −0.020 |
| −4 | −0.059 | +0.055 |
| −3 | +0.011 | −0.092 |

The front's mean published open-interest share fell from 97.5% at FND−10 to 49.8% at FND−3 and 26.4% at FND−2 in development. Validation shares were 96.9%, 26.9% and 10.6%. Migration arrived earlier in validation, with a more uneven price path. The final step, which coincides with the registered EOM-1 session, accounted for +0.011 bp of the long move in development and −0.092 bp in validation. H1 gross regressed on the ZN front's same-window yield change gave slopes of −0.016 and −0.011 bp per bp, with NW t of −2.32 and −3.81 and R² of 0.14 and 0.24. A 10 bp outright yield move corresponds to fitted spread P&L of similar order to the mean net edge. The equal-contract sizing leaves this exposure to investigate.

## Secondary family

Each test uses its development roll-date net series. S2 and R1 begin scoring after eight prior rolls. In the scored window, a rule that elects to stay flat has zero net. S4 also assigns zero on scheduled rolls with missing exact spread bars. Its completed entry and exit bars end at 14:55 and 15:05 New York. The front reference uses its last completed 14:00–14:54 bar so the unit is known by the entry. R1 uses the sample SD of the preceding eight point-valued signals. One-sided p-values use Student t with FND count minus one degrees of freedom and are Holm-adjusted within H1 or H2.

| Rule | FNDs | Trades | Net bp | NW t | One-sided p | Holm p |
|---|---:|---:|---:|---:|---:|---:|
| S1 peak days | 34 | 102 | +0.060 | +1.06 | 0.148 | 0.591 |
| S2 open-interest dose | 26 | 34 | −0.020 | −0.47 | 0.679 | 1.000 |
| S3 TN | 12 | 12 | −0.070 | −0.34 | 0.630 | 1.000 |
| S4 index-roll minute | 34 | 63 | −0.065 | −7.17 | 1.000 | 1.000 |
| R1 sized | 26 | 52 | −0.159 | −1.47 | 0.923 | 1.000 |
| R2 ten-session signal | 34 | 80 | −0.091 | −1.08 | 0.855 | 1.000 |

S4 had both exact spread bars on 63 of 102 rolls and lost −0.105 bp per trade. The deflated Sharpe probabilities for the base rules were 0.00014 for H1 and 0.148 for H2, using five and three rules and the observed dispersion of their per-FND Sharpes. These are descriptive given the differing rule histories and the small number of quarterly observations. The ledger contains 24 candidate-window records for 15 IDs, of which six IDs are development-only secondary tests.

## Literature and follow-up

Berg and Stemp describe asset managers rolling longs within ten trading days of FND and the next contract typically becoming richer on an option-adjusted basis net of carry. The decline in the spread and migration in open interest are consistent with that timing. The study measures an unadjusted calendar spread, so carry, CTD optionality and residual duration can contribute to the price change. [OFR blog, Berg and Stemp (2026)](https://www.financialresearch.gov/the-ofr-blog/2026/08/19/hedge-funds-cash-treasury-holdings/)

Barth and Kahn give the 2.6% delivery share and report that most rolls occur before first position day. Their cash-futures richness evidence is stronger in the 2- and 5-year contracts than in bond futures. The development H1 result similarly has more support in ZN than in ZB, but the maturity ranking changes across windows and their cash-futures estimand differs from ours. [OFR Working Paper 21-01, pp. 10–11 and 19–20](https://www.financialresearch.gov/working-papers/files/OFRwp-21-01-hedge-funds-and-the-treasury-cash-futures-disconnect.pdf)

Bessembinder et al. document tighter spreads, greater depth and faster resilience around a large ETF's predictable rolls. A shallow post-cost H1 result is compatible with liquidity providers absorbing anticipated orders. Their resilience result motivates H2, while our five-session reversal has near-zero development gross and negative validation gross. The comparisons use the literature excerpts checked in the registration. [Bessembinder et al., *Journal of Financial Economics* (2016)](https://econpapers.repec.org/RePEc:eee:jfinec:v:121:y:2016:i:1:p:142-166)

For a second-round review I would first reconcile both non-roll control months, the listed-only date composition and the ZN yield loading across independent implementations. A new H1 study could pre-register one residual-DV01-controlled rule with synchronized listed bid and ask and explicitly match controls on time to delivery and carry. H2's repeated negative net, including after causal drift removal, gives little reason to refine its lookback on these dates.

**In plain language.** Treasury futures positions move from the old contract to the new one before delivery. The price gap moved in the direction H1 expected often enough to leave a small profit after the listed-spread cost, but the result varied across years and contracts and fell short of the registered statistical hurdle. Trading the two legs separately would have lost money under the cost stress. Betting against the spread's move before the roll also lost money after costs in both windows.

Reproduce with the frozen study extract set in `USTALPHA_DATA_DIR` and Python bytecode writes disabled.

```sh
PYTHONDONTWRITEBYTECODE=1 UV_OFFLINE=1 UV_NO_SYNC=1 UV_NO_ENV_FILE=1 uv run --locked python research/signals/ROLL-2/codex/study.py
```
