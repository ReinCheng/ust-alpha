# STIR-1 · The SOFR–EFFR funding basis

Independent study by Codex · 3 December 2026

## Round 2

**Reject.** The selected rule buys the SR1–ZQ spread three contract months ahead and holds it to
final settlement when the preceding SOFR business day's overnight reverse repo balance is below
$100 billion. It earned +0.538 bp net per trade in development, with a Newey–West t of 0.705
against the required 1.0. The filter kept it flat on all 24 validation opportunities, leaving
the per-trade mean undefined and P&L per opportunity at zero. The holdout remains untouched.

| Selected H1 rule | Trades | Net bp per trade | NW t | Gate |
|---|---:|---:|---:|---|
| Development | 33 | +0.538 | +0.705 | Mean passed, t failed |
| Development, 1.5 ticks per leg | 33 | +0.288 | +0.378 | Passed |
| Validation | 0 | — | — | Positive mean unestablished |

The pick had the highest development t of the nine variants with at least 12 trades. Its
33 trades came from 52 evaluable development opportunities, for +0.342 bp per opportunity with
flats at zero. The neighboring two-month rule earned +0.318 bp net per trade with t = 0.566
and was also flat throughout validation. Holm p was 1.000 for all ten candidates. The pick's
deflated Sharpe probability was 0.044 across the ten Round 2 variants and 0.025 across the 28
trials from both rounds. [Frozen declaration](round2_declared.json) · [All scores](round2.json)

The extract contains 92 SR1 and 235 ZQ definitions first seen by November 29, 2024. All 327
symbols are dated outrights, and the extract builder keeps only outright symbols. The extract
has no SR1–ZQ spread instrument or historical spread tick. Every candidate paid one tick per
leg plus $2.50 per contract per leg, totaling 0.620 bp per trade, or 0.870 bp at the stress.
Settlement marks model entry and exit prices at $3,000 DV01 per leg.
[Extract builder](../../../../scripts/study_extract_stir1.py) · [Instrument audit](round2.json)

### Round 1 primaries under C1

C1 made **one substitution** across the primary rows. The July 2020 H1 trade used the June 29
common mark because ZQ's June 30 settlement was missing. A prior mark is a pricing proxy for
the scheduled entry. The same outage led to a prior-mark substitution in each of the Round 2
H1 variants, for the August and September contracts. [C1 rules](../review_r1.md) · [Replay](round2.json)

| Primary rule | Dev n | Dev gross bp | Dev net bp | Dev NW t | Dev stress bp | Val n | Val net bp | Val NW t | Val stress bp |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| H1, C1 | 54 | +0.254 | −0.366 | −1.65 | −0.616 | 24 | −0.402 | −2.00 | −0.652 |
| H1, original drop | 53 | +0.284 | −0.336 | −1.50 | −0.586 | 24 | −0.402 | −2.00 | −0.652 |
| H2, C1 | 18 | +0.319 | −0.301 | −0.93 | −0.551 | 7 | −0.941 | −7.41 | −1.191 |
| H3, C1 | 22 | +0.420 | −0.200 | −0.31 | −0.450 | 10 | −0.545 | −2.90 | −0.795 |

The H1 C1 calculation reproduces the archived Codex sensitivity. The review reports Claude's
development net as −0.365 bp and t as −1.64. The source of the 0.0014 bp difference in mean
remains unresolved. With the extract configured, reproduce the tables using
`uv run --locked .venv/bin/python research/signals/STIR-1/codex/round2.py`.
[Round 1 review](../review_r1.md) · [Round 2 script](round2.py)

## Round 1

**Reject H1, H2 and H3.** All three lost money after registered costs in both development and
validation. H1 earned +0.284 and +0.218 rate bp gross per trade in the two windows, below the
0.620 bp cost. H2 and H3 also earned less than cost in both windows. All three failed the
development, validation and stress gates. The holdout remains untouched.

## Design and timing

I joined same-month SR1 and ZQ by New York expiration month. The spread is 100 times the
SR1-minus-ZQ price difference, so the final spread is average EFFR minus average SOFR in rate bp.
I used SOFR observation dates as the business-day calendar and carried the preceding business
day's fixings across weekends and holidays, including across month boundaries. Effective-date
labels identify the days that earn each rate. The final value becomes observable on the next
SOFR business day after the last contributing fixing. The FRED rebuild supplies every H1 exit.
[Pre-registration and amendments](../README.md) · [FRED SOFR](https://fred.stlouisfed.org/series/SOFR) ·
[FRED EFFR](https://fred.stlouisfed.org/series/EFFR)

- **H1** bought the next contract-month spread on the exact last trading session of the prior
  month, using that prior month's ZQ expiration to identify the session. The two legs agree on
  the expiration date in every study month. I assigned H1 by contract month. The November 2024
  final belongs to validation and its last effective fixing was published December 2.
- **H2** sold the next spread five SOFR business days before the current month's last business
  day whenever at least one calendar day inherited that fixing. It closed at the second SOFR
  business-day settlement of the next month. The November 21, 2024 entry has a December 3 exit
  and belongs to the holdout. December 2 and 3 were used as calendar dates only.
- **H3** sold the same-month spread five business days before the adjusted 15th of March, April,
  June, September and December, and closed the next business day after the event. A weekend or
  holiday moved the anchor forward. H2 and H3 use the entry month, with window assignment
  deferred when the exit crosses a boundary.

All fills use the specified settlements. I charged one entry-date tick per leg plus 0.06 bp in
fees per leg, including for H1. Each scored entry had 0.25 bp ticks on both legs, for a 0.620 bp
base cost and 0.870 bp stress cost. USD converts each spread bp at $3,000, representing 72
contracts per leg. Executable two-leg prices, depth at settlement and the historical intercommodity
tick remain unverified in this extract. [Registered costs](../README.md#1-definitions)

The development and validation windows follow the registered split. There were 55 H1 development
months, of which 53 had eligible entries. Amendment 2 drops the May 2018 pre-launch contract.
The June 30, 2020 ZQ settlement gap costs one additional H1 entry relative to the amended count of
54. H2 and H3 matched the registered counts. The exploratory sensitivity below changes only the
affected H1 entry date. The registered schedule governs the gates. [Deviations and exclusions](results.json)

## Primary results and gates

All returns are rate bp per trade. Newey–West uses Bartlett weights on chronological trades with
the registered lag. Annualized net is observed window P&L divided by the calendar span in years.
The reported 95% intervals use normal critical values and are approximate in the smallest samples.

| Rule | Window | Trades | Gross | Cost | Net | NW t (lag) | 95% NW interval | Stress net | USD per trade |
|---|---|---:|---:|---:|---:|---:|---|---:|---:|
| H1 | Development | 53 | +0.284 | 0.620 | **−0.336** | −1.50 (3) | [−0.775, +0.103] | −0.586 | −$1,008 |
| H1 | Validation | 24 | +0.218 | 0.620 | **−0.402** | −2.00 (2) | [−0.797, −0.008] | −0.652 | −$1,207 |
| H2 | Development | 18 | +0.319 | 0.620 | **−0.301** | −0.93 (2) | [−0.932, +0.331] | −0.551 | −$902 |
| H2 | Validation | 7 | −0.321 | 0.620 | **−0.941** | −7.41 (2) | [−1.190, −0.693] | −1.191 | −$2,824 |
| H3 | Development | 22 | +0.420 | 0.620 | **−0.200** | −0.31 (2) | [−1.469, +1.070] | −0.450 | −$599 |
| H3 | Validation | 10 | +0.075 | 0.620 | **−0.545** | −2.90 (2) | [−0.914, −0.176] | −0.795 | −$1,635 |

Worst and best are identified by contract month. Each removal drops exactly one trade. The
leave-one-out range recomputes the lag and t for each shortened chronological sample.

| Rule | Window | Median | Hit rate | Skew | Worst | Mean without worst | Best | Mean without best | Leave-one-out NW t |
|---|---|---:|---:|---:|---|---:|---|---:|---|
| H1 | Development | −0.653 | 39.6% | −0.79 | 2019-09, −10.687 | −0.137 | 2019-12, +6.332 | −0.464 | [−2.37, −0.54] |
| H1 | Validation | −0.489 | 37.5% | +0.04 | 2024-07, −2.249 | −0.322 | 2024-01, +1.598 | −0.489 | [−2.57, −1.73] |
| H2 | Development | −0.370 | 33.3% | +0.24 | 2020-01, −3.370 | −0.120 | 2019-01, +3.130 | −0.502 | [−1.94, −0.53] |
| H2 | Validation | −0.620 | 0.0% | −0.45 | 2023-07, −1.620 | −0.828 | 2023-04, −0.370 | −1.037 | [−9.38, −4.86] |
| H3 | Development | −0.870 | 22.7% | +3.12 | 2022-06, −4.620 | +0.011 | 2019-09, +14.380 | −0.894 | [−2.50, +0.02] |
| H3 | Validation | −0.620 | 30.0% | +0.26 | 2023-06, −1.370 | −0.453 | 2023-03, +0.380 | −0.648 | [−4.13, −2.43] |

| Rule | Development net and t | Validation net | Development stress net | Holdout | Decision |
|---|---|---|---|---|---|
| H1 | Fail, −0.336 and −1.50 | Fail, −0.402 | Fail, −0.586 | Ineligible | Reject |
| H2 | Fail, −0.301 and −0.93 | Fail, −0.941 | Fail, −0.551 | Ineligible | Reject |
| H3 | Fail, −0.200 and −0.31 | Fail, −0.545 | Fail, −0.450 | Ineligible | Reject |

H1 clears the additional concentration restriction. Development net is negative overall, in
2020–2022 and without September 2019. H2's
validation t of −7.41 comes from seven losses and a small HAC standard error of 0.127 bp. The
seven realized losses are more informative here than the apparent precision of that t statistic.
[Full window and year breakdowns](results.json)

![H1 net returns by contract month](h1_trade_returns.png)

H1's largest loss was September 2019. The empty July 2020 slot reflects the missing entry mark.

![Cumulative P&L in separate windows](cumulative_net.png)

Each path starts at zero. The step occurs at the exit settlement or H1 final-value publication.
H3's September 2019 gain is visible as a single jump in development.

## September 2019 and the development regimes

H1 entered the September 2019 contract on August 30 at a spread of −5.000 bp. The rebuilt final
was −15.067 bp, for −10.067 gross and −10.687 net. Omitting it raises H1's mean from −0.336 to
−0.137 bp over 52 trades, with NW t −0.54, median −0.637 bp and skew +0.24. Gross rises to
+0.483 bp and remains below the 0.620 bp cost. The September H3 short entered September 9 and
earned +14.380 bp net at its September 17 exit. Removing that one gain gives H3 −0.894 bp per
trade in development. [Trade ledger](results.json)

| Rule | 2018–2019 trades | Net | NW t | 2020–2022 trades | Net | NW t |
|---|---:|---:|---:|---:|---:|---:|
| H1 | 19 | −0.294 | −0.44 | 34 | −0.360 | −2.05 |
| H2 | 8 | −0.370 | −0.52 | 10 | −0.245 | −1.86 |
| H3 | 8 | +1.411 | +1.18 | 14 | −1.120 | −5.03 |

The H1 split uses contract years, and H2 and H3 use entry years. The 2022 development portion
ends in November. H1 quarter-end contracts averaged +0.315 bp net over 18 development trades
and −0.867 over eight validation trades. Other months averaged −0.671 over 35 and −0.170 over
16, respectively. The quarter-end gain was confined to development. [Group breakdowns](results.json)

## Registered secondary family and power

The 17 registered development tests are nine H1 cells, four H2 cells and four H3 cells. Each is
a fixed-direction strategy with a one-sided positive-net p-value from the HAC t. The group means
describe the registered subsets. The RRP gate reads the exact preceding SOFR business day's
balance, strictly below $100 billion, including across weekends. The extract labels the balances
by effective date, so the study applies the lag once. [FRED RRPONTSYD](https://fred.stlouisfed.org/series/RRPONTSYD)

| Rule | Cell | Trades | Net bp | NW t | Raw p | Holm p |
|---|---|---:|---:|---:|---:|---:|
| H1 | 1 month, all | 53 | −0.336 | −1.50 | 0.933 | 1.000 |
| H1 | 1 month, quarter-end | 18 | +0.315 | +0.64 | 0.261 | 1.000 |
| H1 | 1 month, other | 35 | −0.671 | −2.20 | 0.986 | 1.000 |
| H1 | 2 months, all | 52 | −0.029 | −0.08 | 0.530 | 1.000 |
| H1 | 2 months, quarter-end | 17 | +0.093 | +0.22 | 0.415 | 1.000 |
| H1 | 2 months, other | 35 | −0.088 | −0.18 | 0.572 | 1.000 |
| H1 | 3 months, all | 51 | +0.199 | +0.38 | 0.353 | 1.000 |
| H1 | 3 months, quarter-end | 16 | −0.354 | −0.50 | 0.690 | 1.000 |
| H1 | 3 months, other | 35 | +0.452 | +0.78 | 0.219 | 1.000 |
| H2 | k ≥ 1, all | 18 | −0.301 | −0.93 | 0.825 | 1.000 |
| H2 | k ≥ 1, low RRP | 13 | −0.293 | −0.66 | 0.745 | 1.000 |
| H2 | k ≥ 2, all | 10 | −0.420 | −3.64 | 1.000 | 1.000 |
| H2 | k ≥ 2, low RRP | 7 | −0.477 | −3.19 | 0.999 | 1.000 |
| H3 | T+1, all | 22 | −0.200 | −0.31 | 0.621 | 1.000 |
| H3 | T+1, low RRP | 14 | +0.398 | +0.46 | 0.324 | 1.000 |
| H3 | T+3, all | 22 | −0.450 | −0.56 | 0.713 | 1.000 |
| H3 | T+3, low RRP | 14 | +0.148 | +0.13 | 0.448 | 1.000 |

The lowest raw p was 0.219. The three-month H1 other-month cell also had the highest per-trade
Sharpe, 0.176. Its deflated Sharpe probability was 0.065. The cross-sectional sample variance
of the 17 Sharpes was 0.05722 and the expected null maximum was 0.437. With the one exploratory
cell included, all 18 Holm p-values remain 1.000 and the best cell's deflated probability is
0.070. This calculation uses the nominal cell count, per-trade skewness and Pearson kurtosis.
Shared observations, sparse gated cells and overlapping two- and three-month holds limit the
precision of that probability. [Bailey and López de Prado, 2014](https://doi.org/10.3905/jpm.2014.40.5.094)

At the registered planning SD of 1.5 bp, H2's 18 development trades need about 0.35 bp net for
t = 1 and 0.71 bp for t = 2 under independence. H3's 22 need 0.32 and 0.64 bp, respectively.
The 0.620 bp research cost takes the gross hurdles for t = 2 to roughly 1.33 and 1.26 bp. The
observed development SDs were 1.43 bp for H2, 3.59 bp for H3 and 2.70 bp for H1. The H3 tail
made this sample less informative than its pre-registration planning assumption implied.

## Data checks and the dated entry sensitivity

- **Finals.** Rebuilt 79 contract months. There were 33 SR1 and 33 ZQ exchange finals in scope,
  paired in the same 33 months. The other 48 ZQ exchange finals precede the study's SOFR calendar.
  The largest absolute difference was 0.0484 bp on either leg and 0.0667 bp on a paired spread.
  Zero legs exceeded the registered 0.5 bp threshold. Nine EFFR effective dates fell outside the
  SOFR calendar and were handled with the registered common-calendar carry convention.
- **Pre-launch marks.** April 27 and May 4, 2018 each contain seven SR1 rows without positive
  open interest or volume. For the required Amendment 2 counterfactual, retaining the April 27
  mark for the May contract gives −40.718 bp gross and −41.338 bp net on that trade. The
  development mean with the phantom trade is −1.095 bp over 54 trades, compared with −0.336
  over 53 for the registered result. Both fail the development gate.
- **Missing ZQ sessions.** February 27 and June 30, 2020 have SOFR fixings and SR1 settlements
  but zero ZQ daily settlement rows across maturities. June 29 and July 1 each have 36 ZQ daily
  rows. June 30 is the stated expiry of the June contract in both legs and the exact H1 entry
  date for July. The two- and three-month cells also lose their August and September entries
  scheduled on June 30. February 27 is outside all scored endpoints.
- **EXPLORATORY, one cell.** Substituting the June 29 settlement for that single July 2020
  H1 entry adds a −1.975 bp trade. The 54-trade mean is −0.366 bp with NW t −1.65 and Holm
  p = 1.000 in the 18-cell family. This is a retrospective data-gap sensitivity. The exact
  June 30 result remains unknown. The 18 counted cells include this sensitivity and deduplicate
  the three primaries already in the 17. Stress, the September omission and Amendment 2's
  required placeholder counterfactual are diagnostics under the registered rules.
- **Other coverage.** The extract contains 154 nonpositive daily SR1 marks and 824 ZQ marks.
  All scored endpoints had positive marks. RRP has two missing dates on the SOFR calendar,
  December 4, 2018 and April 18, 2019. Every gated event's prior date had a recorded balance.
  The September 10, 2018 H3 entry was the only one of 134 primary SR1 entry marks with zero
  reported daily cleared volume. The other primary entry volume fields were available and
  positive in both legs.
- **Causality.** Across 139 entry dates, I changed every later settlement and tick, changed
  SOFR and EFFR from the entry effective date forward, and flipped the future RRP gate inputs.
  The replay matched 26,994 prior decision snapshots, including eligibility, spread, position
  and cost. The RRP lag passed the repository causality check. Hand-calculated fixtures check
  inherited days, holiday timing, both P&L signs, costs and the window boundary. A separate replay
  reconciled all 134 primary trades and reproduced each window's mean and HAC t with statsmodels.
  [Machine-readable audit](results.json)

## What I would change

Recover the exact June 30 ZQ settlement from an auditable source for any future rerun and keep
the last-session rule fixed. Before pursuing lower costs, verify the spread tick history and get
contemporaneous executable spread prices and depth. H1's observed gross mean supports only
0.22–0.28 bp of costs per spread. A future tax-date study could pre-register an observable
funding-stress condition and test it on new events, given that one date accounts for the strongest
in-sample gain. The registered low-RRP cells have weak adjusted evidence.

## Website explanation

One-month SOFR futures and Fed Funds futures together price the average gap between two overnight
interest rates. We tested selling insurance against a jump in that gap and buying protection
around month-end carryovers and tax dates. The insurance trade earned about a quarter of a basis
point before costs, and all three trades lost money after costs in both study periods. September
2019 produced the largest loss for the insurance seller and the largest gain for the tax-date
trade. The results leave room for a small premium before costs, with no rule strong enough to
advance to the held-out period.

## Reproduction

With `USTALPHA_DATA_DIR` set to the study extract, run
`uv run --locked python research/signals/STIR-1/codex/study.py`.
The script regenerates the audit, tables and figures from the installed extract. [Study script](study.py)
