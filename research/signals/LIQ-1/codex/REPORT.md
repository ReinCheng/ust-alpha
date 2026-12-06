# LIQ-1 · Lagged VIX sizing of Treasury futures fades

**Round 1 verdict — rejected, use none.** At the same average DV01 as the equal-size ZN fade,
VIX sizing added **+0.00805 bp per development session** (NW t **1.41**) and lost **0.00451 bp per
validation session** (NW t **−0.71**). It missed the development t hurdle of 1.50 and failed the
positive validation uplift requirement. Development Sharpe rose from 0.783 to 0.855. Validation
Sharpe fell from 0.839 to 0.646. Both paired 90% intervals for the Sharpe difference include zero.

## Reproduction and conventions

Both base replays passed before the script loaded VIX. All trade counts matched exactly and all
daily NW t statistics rounded to the registered values.

| Rule | Window | Scored sessions | Trades | Net yield bp, replay / reference | Daily NW t, replay / reference |
|---|---|---:|---:|---:|---:|
| ONI-1 H1 | Development | 1,944 | 387 | +0.164211 / +0.1640 per trade | 2.1795 / 2.18 |
| ONI-1 H1 | Validation | 1,033 | 173 | +0.209257 / +0.2090 per trade | 1.7763 / 1.78 |
| OFI-1b v01 | Development | 2,142 | 1,438 | +0.055552 / +0.0556 per session | 4.0141 / 4.01 |
| OFI-1b v01 | Validation | 1,001 | 588 | +0.012774 / +0.0128 per session | 0.5438 / 0.54 |

The ONI-1 replay uses the calendar underlying the registered reproduction statistics. It retains
post-burn-in half days as flats and uses the front of the next session for both overnight legs.
For Friday signals the position opens at the next session's evening reopen, while `d` remains the
Friday signal date. S4, S5 and S6 reuse the published long-only, afternoon price-fade and
continuous positions. The price fade uses the published afternoon endpoint fallbacks. The OFI-1b
replay calls `v01` in a separate process with the extract's scheduled FOMC dates and applies tick
stress using the traded ZF contract's ID, symbol and date. [ONI-1 registration](../../ONI-1/README.md),
[ONI-1 published replay](../../ONI-1/claude/REPORT.md), [OFI-1b v01](../../OFI-1/HOLDOUT.md),
[OFI-1 final report](../../OFI-1/FINAL.md).

The VIX observation and its 252-close median both end strictly before `d` for H1 and H2. Their
ratio is `k` and the size multiplier is `clip(k, 0.5, 2)`. Low state is `k ≤ 0.90` and high state
is `k > 1.10`. S1 includes the close dated `d` when available. Holidays use the last eligible close.
S2 normalises over all base trade opportunities, including the trades it gates to zero. S6 takes
the arithmetic mean of
the VIX multiplier across its continuous base trades. Its net per unit traded uses the absolute
signed position sizes. The own-volatility benchmark uses C1 close-to-close changes in yield bp
with the ONI duration. It computes RMS over the last 20 marked sessions, skipping the cross-contract
change within that window. The reference median ends at the same prior mark as the numerator and
uses up to 252 marked sessions with at least 60 RV values. Missing marks can leave longer intervals
between changes within the same contract. [LIQ-1 registration](../README.md),
[C1 conventions](../../PROCESS.md#2b-shared-conventions-for-daily-mark-studies-from-the-tsm-1-hlw-1-and-ann-1-reviews).

Costs use `desk-v1` at USD 3,000 DV01 per order. Gross, cost and stress scale linearly with the
absolute number of units. Stress uses one tick plus USD 2.50 per contract per round trip.
Daily inferences use the registered Bartlett NW lags, seven in development and six in validation.
The Sharpe intervals resample the two daily series jointly using 2,000 stationary bootstrap draws
with mean block length 20 sessions and seed 20261205. Every leave-year-out and leave-session-out
calculation keeps the full window's trade-weight mean fixed. These conventions apply separately
within each window and rule.

The study covers the two windows available in the frozen extract. H1's holdout is reserved for
ONI-1's single run. The H2 reused holdout and forward statistics belong to the registered later
runs. The worker results use the fixed per-unit cost throughout. [LIQ-1 registration](../README.md).

## H1 performance and decision

Trade-average weights were 1.0515 in development and 1.0460 in validation. `U` is equal size,
`S` is the actual weighted series and `S / w̄` matches the average DV01 of `U`. Positive P&L
indicates a gain. A yield-bp unit converts to USD 3,000.

| Window | Series | Gross bp/trade | Net bp/trade | Net bp/session | NW t | Annual Sharpe | Hit rate | Stress bp/unit traded |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Development | U | +0.21855 | +0.16421 | +0.03269 | 2.18 | 0.783 | 56.6% | −0.00870 |
| Development | S | +0.27230 | +0.21516 | +0.04283 | 2.32 | 0.855 | 56.6% | +0.03098 |
| Development | S / w̄ | +0.25896 | +0.20462 | +0.04074 | 2.32 | 0.855 | 56.6% | +0.03098 |
| Validation | U | +0.26360 | +0.20926 | +0.03504 | 1.78 | 0.839 | 52.6% | +0.04322 |
| Validation | S | +0.24754 | +0.19070 | +0.03194 | 1.43 | 0.646 | 52.6% | +0.01731 |
| Validation | S / w̄ | +0.23664 | +0.18230 | +0.03053 | 1.43 | 0.646 | 52.6% | +0.01731 |

| Window | Δ bp/session (USD) | Δ bp/base trade | Δ NW t | Δ annual Sharpe (paired 90% interval) |
|---|---:|---:|---:|---:|
| Development | +0.00805 (+24.14) | +0.04041 | 1.41 | +0.072 [−0.104, +0.247] |
| Validation | −0.00451 (−13.54) | −0.02695 | −0.71 | −0.193 [−0.405, +0.072] |

For H1, `S / w̄` net per trade equals `S` net per unit traded. Gross timing uplift equals net
timing uplift to rounding because the constant per-unit desk charge cancels at equal average size.
The registered power calculation puts the minimum detectable development uplift near +0.046 bp per
trade. The observed estimate of +0.040 bp falls just below it and the validation point estimate
has the opposite sign. The sample leaves room for a smaller effect. [LIQ-1 power calculation](../README.md#4-power-written-down-now).

| Kill | Verdict | Observed result |
|---|---|---|
| 1. Positive development Δ and NW t ≥ 1.50 | **Reject** | Δ +0.00805 bp/session, t 1.41 |
| 2. Higher development Sharpe | Pass | 0.855 versus 0.783, Δ +0.072 |
| 3. Positive validation Δ | **Reject** | Δ −0.00451 bp/session |
| 4. Own-volatility cap | Inactive after rejection | Development Sharpe 0.855 versus own-volatility 0.622 |
| 5. Concentration cap | Inactive after rejection | Smallest development leave-one-year-out Δ was +0.00141 bp/session |
| 6. Stress cap | Inactive after rejection | Development `tick-v1` net was +0.03098 bp per unit traded |

### Benchmarks

| Window | Rule | Δ bp/session | NW t of Δ | Annual Sharpe | Leave-year-out Δ range | Δ without largest absolute day |
|---|---|---:|---:|---:|---:|---:|
| Development | Equal size | 0 | — | 0.783 | 0 | 0 |
| Development | Own volatility | −0.00413 | −0.97 | 0.622 | [−0.00666, −0.00199] | −0.00515 |
| Development | Inverse VIX | −0.00593 | −1.48 | 0.660 | [−0.00773, −0.00173] | −0.00706 |
| Validation | Equal size | 0 | — | 0.839 | 0 | 0 |
| Validation | Own volatility | −0.00194 | −0.26 | 0.676 | [−0.00878, +0.00272] | +0.00252 |
| Validation | Inverse VIX | +0.00328 | +0.70 | 0.922 | [+0.00189, +0.00616] | +0.00048 |

### Concentration in H1 and H2

Each share is the year's summed Δ divided by the corresponding window's signed total. Negative
shares mark offsets to the window result. H1's 2011 starts on June 7 after burn-in.

| Year | H1 Δ bp/session | H1 share | H2 Δ bp/session | H2 share |
|---|---:|---:|---:|---:|
| 2010 | — | — | −0.02162 | −27.8% |
| 2011 | +0.00752 | +7.1% | +0.03295 | +74.3% |
| 2012 | +0.00344 | +5.7% | +0.00122 | +2.7% |
| 2013 | +0.00599 | +9.7% | +0.00265 | +5.9% |
| 2014 | +0.00588 | +9.6% | +0.00761 | +17.0% |
| 2015 | −0.00404 | −6.7% | +0.02062 | +46.3% |
| 2016 | −0.00016 | −0.3% | +0.00542 | +12.2% |
| 2017 | −0.00600 | −9.9% | −0.01010 | −22.7% |
| 2018 | +0.05160 | +84.8% | −0.00363 | −8.1% |
| 2019 | −0.00852 | +47.2% | +0.00182 | +6.5% |
| 2020 | −0.00638 | +35.4% | +0.02243 | +79.6% |
| 2021 | −0.00906 | +50.3% | −0.01033 | −36.8% |
| 2022 | +0.00597 | −32.9% | +0.01429 | +50.7% |

| Rule and window | Leave-year-out mean range, bp/session | Leave-year-out NW t range | Largest absolute Δ, date and bp | Mean without that date, bp/session |
|---|---:|---:|---|---:|
| H1 development | [+0.00141, +0.01019] | [+0.25, +1.83] | 2011-10-10 (−3.768) | +0.00999 |
| H1 validation | [−0.00799, −0.00299] | [−1.04, −0.38] | 2020-04-06 (−5.115) | +0.00044 |
| H2 development | [+0.00151, +0.00721] | [+0.34, +1.42] | 2015-08-24 (+4.055) | +0.00330 |
| H2 validation | [+0.00191, +0.01285] | [+0.36, +1.59] | 2020-03-03 (+2.475) | +0.00457 |

Without 2018, the development H1 estimate is +0.00141 bp per session, t 0.25. Every single-year
omission in validation leaves a negative mean. A single day, 2020-04-06, flips the validation sign
when omitted because other days in 2020 offset much of its loss. The full window decides the gate.

## State, slopes and the equity evidence

Conditional Sharpe below uses `U` on the scored sessions in each state, including flats, and
annualises by √252 for comparison. It is a descriptive risk-adjusted measure for that state.

| Window | State | Sessions / trades | Net bp/trade | Trade SD, bp | Hit rate | Mean gross / RV | Conditional daily Sharpe, annualised |
|---|---|---:|---:|---:|---:|---:|---:|
| Development | Low | 650 / 135 | +0.037 | 1.386 | 56.3% | +0.024 | 0.19 |
| Development | Mid | 703 / 143 | +0.216 | 1.279 | 55.9% | +0.071 | 1.20 |
| Development | High | 591 / 109 | +0.254 | 1.804 | 57.8% | +0.094 | 0.96 |
| Validation | Low | 357 / 72 | +0.242 | 1.515 | 45.8% | +0.058 | 1.13 |
| Validation | Mid | 277 / 55 | +0.357 | 1.586 | 60.0% | +0.141 | 1.57 |
| Validation | High | 399 / 46 | −0.018 | 1.793 | 54.3% | +0.011 | −0.05 |

High minus low was +0.218 bp per trade in development (Welch t 1.04) and −0.259 bp in validation
(t −0.81). The OLS slope of unit net on k was +0.528 bp per unit of k (trade-order NW t 2.07) in
development and −0.102 (t −0.58) in validation. With the unclipped own-volatility ratio included,
the VIX slopes were +0.612 (2.34) and −0.065 (−0.31), and the own-volatility slopes were −0.461
(−1.13) and −0.103 (−0.34). An OLS slope on unclipped k and the clipped sizing rule's Δ use
different weightings and inference clocks. The positive development slope is diagnostic evidence.

Nagel finds that lagged VIX predicts equity reversal returns and conditional Sharpe. The expected
return rose nearly tenfold from before the financial crisis to late 2008, while conditional Sharpe
roughly doubled. Here the development mean rises across the three states. Sharpe peaks in the
middle state and the overall Sharpe gain from sizing is +0.072. In validation, both the high
state's mean and its Sharpe are below the low state's, and sizing lowers overall Sharpe by 0.193.
The results give weak evidence of a similar relationship in development and an adverse result in
validation. [Nagel, *Evaporating Liquidity*](https://www.nber.org/papers/w17653).

Boyarchenko, Larsen and Whelan report that the 02:00–03:00 equity-index-futures response to a
one-standard-deviation sell imbalance rises from near zero at VIX 12 to 2.6 bp at 20 and 6.1 bp
at 30. Their outcome is a conditional mean and their interaction uses the same day's close. In our
development ZN longs, the high- and low-state means were +0.409 and +0.019 bp per trade. In
validation they were +0.198 and +0.326 bp. S1's same-day timing and S4's long-only sizing yielded
Holm p-values of 0.368 and 0.237. Duffie et al. explain Treasury illiquidity largely with yield
volatility and find an additional role for dealer utilisation at extremes. The present test
measures net fade returns, and neither lagged VIX nor own-volatility sizing beat equal-size
validation Sharpe. [Boyarchenko, Larsen and Whelan, *The Overnight Drift*](https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr917.pdf),
[Duffie et al., *Dealer Capacity and U.S. Treasury Market Functionality*](https://www.newyorkfed.org/research/staff_reports/sr1070).

| Additional diagnostic | Development | Validation |
|---|---:|---:|
| Correlation k and own-volatility weight, sessions / trades | +0.212 / +0.214 | +0.253 / +0.270 |
| Correlation k and absolute imbalance z, available sessions / trades | −0.058 / −0.065 | −0.056 / −0.080 |
| VIX ≥ 30, sessions / trades | 86 / 12 | 136 / 15 |
| VIX ≥ 30, U net bp/trade | +0.180 | +0.157 |
| VIX ≥ 30, Δ bp/session at subgroup mean weight | +0.00919 | −0.00055 |
| Before-cost Δ bp/session (NW t) | +0.00805 (1.39) | −0.00451 (−0.71) |

Long/short trade counts by low, mid and high state were 59/76, 75/68 and 47/62 in development,
and 23/49, 28/27 and 25/21 in validation. High-state validation shorts averaged −0.274 bp per
trade. The per-state side means and full diagnostic concentration are in [results.json](results.json).

## Secondary family and exposed H2

All six secondary tests use development. The one-sided Holm adjustment covers the six Δ tests.
The seven-trial deflated Sharpe uses daily scaled net returns for H1 and S1–S6. The H1 value was
0.914 and the highest value was S4 at 0.993. This statistic concerns positive total scaled-book
Sharpe and inherits the base rule's edge. S4's Holm p of 0.237 is the smallest for incremental Δ.

| Rule | Base / sized trades | Δ bp/session | Δ NW t | Raw p | Holm p | Annual Sharpe, U → S | Leave-year-out Δ range | Δ without largest absolute day |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| S1 Same-day close | 387 / 387 | +0.00762 | 1.33 | 0.092 | 0.368 | 0.783 → 0.842 | [+0.00104, +0.00954] | +0.00573 |
| S2 Gate | 387 / 164 | +0.01862 | 0.99 | 0.162 | 0.486 | 0.783 → 0.718 | [+0.00293, +0.03217] | +0.02349 |
| S3 VIX level | 387 / 387 | +0.00639 | 0.82 | 0.205 | 0.486 | 0.783 → 0.756 | [+0.00306, +0.00871] | +0.00305 |
| S4 Long only | 181 / 181 | +0.00564 | 1.76 | 0.040 | 0.237 | 1.020 → 1.119 | [+0.00303, +0.00735] | +0.00366 |
| S5 Price fade | 145 / 145 | +0.00353 | 0.88 | 0.189 | 0.486 | 0.218 → 0.274 | [+0.00071, +0.00591] | +0.00141 |
| S6 Continuous | 1,885 / 1,885 | +0.01029 | 1.61 | 0.054 | 0.268 | 0.765 → 0.884 | [+0.00355, +0.01347] | +0.01215 |

| H2 window | Exposure | Δ bp/session | Δ NW t | Annual Sharpe, U → S | Δ Sharpe (paired 90% interval) | S stress bp/unit |
|---|---|---:|---:|---:|---:|---:|
| Development | Exposed, reported | +0.00519 | 1.08 | 1.404 → 1.381 | −0.023 [−0.156, +0.110] | −0.07980 |
| Validation | Exposed, reported | +0.00704 | 1.10 | 0.280 → 0.408 | +0.128 [−0.069, +0.327] | −0.13709 |

H2's high-minus-low net difference is +0.012 bp per trade (Welch t 0.21) in development and
+0.031 bp (t 0.33) in validation. Its high-state conditional annualised Sharpe is below the
low-state Sharpe in both windows (1.41 versus 1.88 and 0.92 versus 1.04). Its positive timing
means in both windows are exposed and the rule's full-book Sharpe gain appears only in validation.
The published base rule was chosen on development and had previously reported stress episodes.
H2 enters no LIQ-1 verdict or multiple-testing family. [LIQ-1 exposure record](../README.md#2-windows-configsholdoutstoml-liq1-by-decision-date-d),
[OFI-1 final report](../../OFI-1/FINAL.md).

## Data and verification

| Rule | Development session reconciliation | Validation session reconciliation |
|---|---|---|
| ONI-1 | 2,204 = 1,944 scored + 259 burn-in + 1 weekend artifact | 1,034 = 1,033 scored + 1 final session without a next session |
| OFI-1b | 2,203 = 2,142 scored + 61 irregular or missing 14:59 coverage | 1,034 = 1,001 scored + 33 irregular or missing 14:59 coverage |

- ONI-1 retained 52 and 33 early closes as flat sessions. It excluded the 2018-08-05 weekend
  artifact and the final 2022-12-30 signal date. The eligible 2012-12-31 and 2020-02-27 signals had
  missing overnight endpoints and scored zero. H1 used 120 and 27 entry fallbacks and 15 and 4 exit
  fallbacks. Results therefore rely in part on the base study's minute-bar fill assumptions.
- C1 had 3,141 exact 14:59 marks and no substituted marks. The 87 scored ONI dates missing a
  mark stayed in the study, and the benchmark skipped 50 front-switch changes. OFI-1b's published
  replay skipped six candidate fills in development and one in validation. It applied the FOMC
  afternoon entry block on 69 and 31 scored dates. Twelve development H2 trades lacked a prior RV
  observation and were omitted only from the gross/RV diagnostic.
- The previous-close feature passed a separate corruption replay at every distinct scored date
  across both rules (3,228). S1 passed at all 1,944 development dates. Those checks changed
  5,107,446 and 3,818,211 disallowed VIX observations across the respective counterfactuals.
  H1 stayed fixed when every loaded ZN price row was perturbed. For the ONI decision-by-decision
  flow check and the price-fade check, the replay first recomputed within-session features from
  corrupted raw rows, then rebuilt each expanding z from its original prefix and corrupt suffix.
  Flow contributions were checked against their New York date and 16:00 cutoff. The 2,977 scored
  ONI decisions retained their z values, signs and weighted positions. The repository's truncation,
  corruption and purity test passed for the VIX and C1 RV factors.
- There are 11 evaluated candidates across 16 candidate-window pairs. `trials.jsonl` records one
  primary metric per pair and hashes the study script. `results.json` carries the remaining metrics,
  signed year shares, exclusion dates and derived daily series. The scored candidates and windows
  follow the registration. A second replay produced byte-identical JSON and trial outputs. An
  independent HAC regression of each headline daily Δ on an intercept reproduced its NW t.
- The scoped `make format` and `make check` passed with 664 tests passing and 17 deselected. The
  deselections cover network and local-data tests, config readers, the repository-wide secret
  scan and a synthetic `.env` fixture. The study also passed strict mypy and the delivered files
  passed the secret and desk-cost privacy scans.

## Round 2 judgment

I would keep the VIX rule rejected and use review time to replicate the 2018 contribution, the
2020-04-06 loss and the C1 reference clock. The overnight openings that used fallback bars are an
execution sensitivity worth reviewing against the published replay. S4 and S6's Holm p-values
leave the evidence for a replacement weak. A separate, adequately powered study could preregister
a Treasury liquidity or dealer-capacity measure and test its sizing
effect against volatility on future data. The registered estimate suggests planning for an uplift
smaller than +0.046 bp per trade.

**Plain language.** Bigger trades when stock-market volatility was elevated helped a little in the
older sample, largely because of 2018. They lowered both the return per unit of DV01 and the
risk-adjusted return in the later sample. One overnight loss matters to the result, and the data
leave room for a small benefit. The evidence still falls short of the bar for sizing the Treasury
fade this way.

Run the replay with `USTALPHA_DATA_DIR` set to the frozen extract and
`uv run --locked python research/signals/LIQ-1/codex/study.py`. Use `--gate-only` to print the base
reproduction without loading VIX.
