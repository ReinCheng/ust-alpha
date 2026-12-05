# COI-1 · Codex round 1

**Reject H1 at L1.** The ZN rule earned **+2.665 bp per month** after desk costs in development
((t_{mathrm{NW}}=2.28), 103 months) and lost **6.324 bp per month** in validation
((t_{mathrm{NW}}=-2.06), 47 months). It was long in all 11 scored 2022 decision months, with
mean weight +0.920. The commodity-price benchmark was profitable in validation, and H1 lagged
it by 12.391 bp per month on the same dates.

## Registered gates

| Criterion | Verdict | Evidence |
|---|---|---|
| 1. Development mean net > 0 and NW t ≥ 1.5 | Pass | +2.665 bp, t = 2.28. Excluding 2011 brings t to 1.38. |
| 2. Validation mean net > 0 | Fail | −6.324 bp, 95% NW interval [−12.349, −0.298] bp. Removing the worst month leaves −5.027 bp. |
| 3. L1 to L2 and holdout | Ineligible | Criterion 2 failed. The declared holdout remains unspent. |

The gate is for H1. The paired benchmark and sensitivity results inform the interpretation.
The 12-month predictor leaves few largely independent spells. The development pass and its
2011 sensitivity should be read in light of the power calculation in the
[pre-registration](../README.md).

## Primary result

One weight unit represents USD 3k DV01. P&L is in yield bp earned by that base unit, with positive
P&L for a long when futures prices rise. USD values multiply the monthly yield-bp P&L by 3,000.
Sharpe uses the sample standard deviation and (sqrt{12}). Hit rates count strictly positive
desk-net months over all scored months.

| Window by decision date | Scored / scheduled | Gross bp/mo | Desk net bp/mo | Tick stress bp/mo | Desk net USD/mo | NW t (lag) | Annual Sharpe | Hit rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Development, Jun 2010–Dec 2018 | 103 / 103 | +2.680 | +2.665 | +2.619 | +7,996 | +2.281 (4) | +0.708 | 51.5% |
| Validation, Jan 2019–Dec 2022 | 47 / 48 | −6.304 | −6.324 | −6.384 | −18,971 | −2.057 (3) | −1.039 | 34.0% |

| Window | Mean abs. weight | Long / short / flat | Rebalance months | Rolls while invested | Mean rebalance units/mo | Mean total order units/mo |
|---|---:|---:|---:|---:|---:|---:|
| Development | 0.559 | 58.3% / 41.7% / 0.0% | 37 | 34 | 0.149 | 0.531 |
| Validation | 0.797 | 85.1% / 14.9% / 0.0% | 14 | 16 | 0.169 | 0.721 |

| Desk-net concentration | Best decision month, bp | Mean without best, bp/mo | Worst decision month, bp | Mean without worst, bp/mo | Leave-one-year-out NW t range |
|---|---|---:|---|---:|---:|
| Development | Nov 2010, +50.066 | +2.201 | Jul 2010, −34.631 | +3.031 | [1.376, 2.792] |
| Validation | Oct 2022, +36.754 | −7.260 | Aug 2022, −65.971 | −5.027 | [−3.148, −1.173] |

| Decision year | Scored months | Mean signed weight | Gross bp/mo | Desk net bp/mo | Tick stress bp/mo |
|---|---:|---:|---:|---:|---:|
| 2010 | 7 | −1.000 | −0.364 | −0.384 | −0.447 |
| 2011 | 12 | +0.421 | +9.395 | +9.377 | +9.319 |
| 2012 | 12 | +0.317 | +0.128 | +0.114 | +0.073 |
| 2013 | 12 | +0.188 | −1.021 | −1.029 | −1.054 |
| 2014 | 12 | +0.341 | +4.774 | +4.764 | +4.734 |
| 2015 | 12 | +0.885 | −0.520 | −0.540 | −0.603 |
| 2016 | 12 | −0.232 | +4.194 | +4.181 | +4.139 |
| 2017 | 12 | −0.809 | +1.942 | +1.925 | +1.868 |
| 2018 | 12 | +0.009 | +4.322 | +4.309 | +4.265 |
| 2019 | 12 | +0.675 | +3.699 | +3.683 | +3.631 |
| 2020 | 12 | +0.790 | −2.619 | −2.640 | −2.699 |
| 2021 | 12 | +0.213 | −10.918 | −10.940 | −11.004 |
| 2022 | 11 | +0.920 | −16.202 | −16.222 | −16.290 |

## Benchmarks and diagnostics

The always-long benchmark holds the development H1 mean absolute weight (0.559), also
in validation. It starts from flat and pays rolls after the initial entry. The commodity-price
rule uses the 12-month log change of each commodity's observed front-price series, then
sector medians and their equal-weighted mean. The z-score needs 12 earlier valid observations.
Its first scored month is June 2012. A missing signal after launch carries the prior position.

| Benchmark or paired spread | Window | Months | Desk net bp/mo | NW t | Annual Sharpe | Leave-one-year-out NW t range |
|---|---|---:|---:|---:|---:|---:|
| Always long | Development | 103 | +1.718 | +1.487 | +0.523 | [0.643, 1.847] |
| Always long | Validation | 47 | −1.176 | −0.471 | −0.275 | [−1.149, 0.741] |
| Commodity price | Development | 79 | +1.799 | +1.600 | +0.494 | [0.983, 1.752] |
| Commodity price | Validation | 47 | +6.068 | +2.209 | +1.137 | [1.434, 2.508] |
| H1 minus commodity price | Development | 79 | +0.344 | +0.293 | +0.111 | [−0.179, 0.510] |
| H1 minus commodity price | Validation | 47 | −12.391 | −2.422 | −1.209 | [−3.064, −1.736] |

The paired development advantage turns negative when its best month, October 2016, is
removed (−0.330 bp per month). Removing the worst paired validation month, August 2022,
leaves −10.372 bp per month. [Full benchmark extremes and annual results](results.json).

| Diagnostic, Pearson correlation on common dates | Development | Validation |
|---|---:|---:|
| H1 weight vs. GSW 10-year zero yield minus its earlier monthly mean | −0.235 (103) | +0.080 (47) |
| CFTC vs. CME aggregate 12-month OI growth | +0.848 (91) | +0.971 (48) |

The level proxy uses the latest available GSW row and earlier monthly observations back
to January 1990. It is a common direction check for INTL-1 and CYCLE-1. The vendor diagnostic
includes December 2022 because both OI readings were available by then. Individual root
agreement varies considerably. For example, development correlations are +0.881 for NG
and +0.224 for GC. In validation, soybeans fall to +0.112 and heating oil reaches +0.928.
KE has 60 paired development growth observations, and ZO has 36 in validation.
[All root correlations and pair counts](results.json).

## Registered secondary family

Development only. One-sided p-values use the asymptotic normal reference for the NW
t-statistic. Holm covers all six secondaries. The deflated Sharpe calculation counts seven
distinct signal trials including H1, uses their development monthly Sharpe dispersion and
excludes the two descriptive benchmarks. Its probability estimate assumes independent
monthly returns and is descriptive given the smoothed signal.

| Rule | Months | Desk net bp/mo | NW t | One-sided p | Holm p | Deflated Sharpe | Leave-one-year-out NW t range |
|---|---:|---:|---:|---:|---:|---:|---:|
| S1 Treasury futures OI | 103 | −0.545 | −0.588 | 0.722 | 0.722 | 0.013 | [−1.284, 0.159] |
| S2 ZT | 103 | +1.584 | +2.192 | 0.014 | 0.071 | 0.824 | [1.660, 2.738] |
| S3 CME OI | 91 | +1.671 | +1.957 | 0.025 | 0.071 | 0.686 | [1.324, 2.374] |
| S4 OI plus commodity price | 79 | +2.481 | +2.163 | 0.015 | 0.071 | 0.680 | [1.483, 2.514] |
| S5 ZF | 103 | +2.500 | +2.094 | 0.018 | 0.071 | 0.718 | [1.220, 3.018] |
| S6 Energy and metals OI | 103 | +2.925 | +2.413 | 0.008 | 0.0475 | 0.862 | [1.517, 2.579] |

The development deflated Sharpe probability for H1 is 0.737. S6 has the smallest Holm
p-value, just below 0.05. Its largest month is October 2016, worth +54.825 bp, and the
mean remains +2.417 bp after that month is removed. S6 has development evidence only.
[All secondary extremes, annual results and exclusions](results.json).

## Replay and underspecified cases

- The CFTC observation for a decision is usable only when its stored release time is
  strictly earlier than 15:00 New York. A root enters on its 13th populated decision. Growth
  uses the two adjacent monthly decisions, followed by the available-root sector median,
  equal sector weighting and a full trailing 12-month average. The sample standard
  deviation and mean use at least 60 earlier valid decisions from 1991. I clipped the
  negative z-score to the registered band and traded and charged the full absolute
  weight change when it reached or exceeded 0.25. [Pre-registration](../README.md).
- Treasury prices use the 14:59 close or the latest completed same-session bar in the
  preceding hour. Missing month-end marks defer the rebalance and the preceding month's
  endpoint to the first eligible mark. The decision and signal remain timestamped at
  the scheduled 15:00. The seven deferred decisions were Dec 2010, Nov 2013, Nov 2014,
  Nov 2019, Feb 2020, Jun 2020 and May 2021. Each is included, with both dates in the
  derived monthly rows. [C1 conventions](../../PROCESS.md#2b-shared-conventions-for-daily-mark-studies-from-the-tsm-1-hlw-1-and-ann-1-reviews).
- The rolled position enters the new dated contract on the last marked session before
  the extract's front changes. Daily returns compare the same dated contract with
  (10^4(P_t/P_{t-1}-1)/D) and sum over the hold. A roll at a decision mark belongs
  to the expiring hold and pays both legs on the incumbent weight. The new hold pays
  its rebalance on the incoming contract. The development December 2018 decision's
  P&L ends in January 2019 under the decision-date split, and inventory carries
  across the split. The last scored hold marks the carried position at the
  December 30, 2022 archive boundary. The
  December 2022 decision has no next month-end mark and is the sole H1 exclusion.
- The stress charges half a historical outright tick plus half the USD 2.50
  round-trip fee per order, at that leg's mark and approximate contract DV01.
  Tick identification checks instrument ID, symbol and session date. The ZT stress
  uses the coarser grid before January 14, 2019, since the compact definition can
  carry the updated increment into earlier sessions of the same contract. The
  raw bars confirm that boundary. [CME Treasury futures conventions](https://www.cmegroup.com/trading/interest-rates/basics-of-us-treasury-futures.html).
- S3 joins the latest trade date whose outright CME total was published strictly
  before the decision. June 2010 supplies the first CME level. The first full year
  of CME changes ends in June 2011, so the 12 earlier S3 months are listed as
  warmup. Earlier CFTC aggregates through May 2010 seed its expanding normalizer.
  I applied the same CFTC root-seasoning mask to the CME comparison and required
  both adjacent positive CME totals. This avoids a growth observation formed with
  a CFTC level in the denominator and a CME level in the numerator.
- The benchmark measures changes in quoted front levels. The commodity extract
  has only the monthly front quote, so the resulting predictor can include changes
  in the quoted expiry and its basis. Its ZN trade returns use the same one-contract
  accounting as H1. The price rule and S4 both exclude their first 24 months for
  warmup. After warmup they hold through missing price signals, including the months
  in which all commodity marks or their year-earlier endpoints are absent.
- Newey–West uses the registered lag rule and Bartlett weights on monthly scores.
  Leave-one-year-out statistics preserve actual month lags across the omitted year.
  The always-long benchmark's calibration is in-sample for development and frozen
  for validation.

## Data and verification

The CFTC extract joins five legacy grain codes to their successors and harmonizes the old
grain lot units. The remaining gaps include pre-listing RB, HE and UB and intermittent
PA and ZO reports. The old release calendar is a reconstruction, with estimated
historical schedules and explicit exceptions for documented delays. The archive can
incorporate later revisions. CME totals can arrive out of trade-date order, making the
availability and trade-date checks distinct. The GSW release clock is also estimated.
[Extract methods and coverage](../../../data_reports/coi1_vvr1_extracts.md).

The 96 weekday sessions without an eligible Treasury mark are retained via same-contract
mark spans, and the extract has one Sunday-labelled bar session. Across 50 mapped ZN
rolls, six use an earlier marked day because the immediately preceding session lacks a
mark. The frozen schedule is based on previous-session volume, which can still be
accumulating at the 15:00 roll mark. The incoming expiry trails the outgoing one at
seven of the mapped ZN roll marks, so exact live roll timing remains uncertain.
[Extract construction](../../../../scripts/study_extract_carry1.py).

For all 151 trading decisions, I corrupted every later OHLC value on ZN, ZT and ZF
and compared the available Treasury marks and gains. The check covered 3.620 billion
OHLC value-cutoff pairs. Separately I corrupted subsequent CFTC and CME publications,
commodity marks and GSW yields, then removed future inputs in a separate replay. The
past signals and held-weight decisions matched exactly. Synthetic checks cover a 15:00
bar that must be excluded, a missing mark, a symbol change with a reused ID, both legs
of a roll, and the strict publication boundary. A separate scalar calculation
reconciled all 150 H1 months and both paired benchmark statistics from the extract.

## Comparison with Hong and Yogo (2012)

The registration cites Table 7's standardized coefficient of −0.32 and
heteroskedasticity-consistent t of −3.11 on monthly 10-year Treasury excess returns in
1966–2008. Their specification controls for the short rate and term spread, and their
open-interest measure subsumes the commodity-return predictor. COI-1 tests a causal,
clipped trading rule in ZN using sector medians of contract-count growth, with execution
costs and HAC inference, in a later sample. The development sign is consistent with their
result, but the paired gain over the price rule is small and imprecise. In validation,
the negative H1 return and the large gap versus the price rule reverse that ordering.
This limits the tradable replication, particularly when the commodity quantity signal
and commodity prices diverge.
[Hong and Yogo, What Does Futures Market Interest Tell Us about the Macroeconomy and Asset Prices?](https://www.nber.org/papers/w16712).

## Round 2, if reopened

I would first reconcile the vintage CFTC release clocks and build a roll tape with both
dated contracts retained around switches and a roll decision observable by 15:00.
I would keep the H1 thresholds fixed during that reconciliation. Energy and metals would
merit a separately registered confirmation after the development result, with an
independent sample and the commodity-price benchmark specified in advance.

## In plain language

The rule sells Treasury futures when the number of outstanding commodity futures contracts
grows unusually fast. It made money in the earlier sample. In the later sample the same
calculation left it buying Treasury futures through the 2022 selloff. A simpler rule based
on commodity prices handled that period better. Trading costs were small relative to the
loss, and the study's validation rule therefore rejects COI-1.

## Reproduction

With `USTALPHA_DATA_DIR` set to the frozen COI-1 extract, run from the worktree root.

```sh
UV_OFFLINE=1 uv run --locked python research/signals/COI-1/codex/study.py
```

The script writes the [results](results.json) and [24 trial metric records](trials.jsonl)
with the SHA-256 of the code. The results also include the extract manifest hash and every
candidate's month totals and exclusions.
