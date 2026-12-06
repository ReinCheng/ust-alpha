# EQS-1 · Round 1 independent replication

**H1 passes L1 and is eligible for blind L2 replication.** It earned **+0.521 bp per calendar
book month** in development (Newey–West t **2.43**) and **+0.645 bp** in validation (t **1.42**).
Per unit-month of live exposure, H1 earned 5.965 bp in development against 2.424 bp for the
unconditional long. Every H1 trade was in Eurodollars. The result leaves open whether the
effect transfers to SOFR futures in the intended policy regime. The holdout and forward
windows remain unspent. [Pre-registration](../README.md) · [Research process](../../PROCESS.md)

## H1 book and concentration

Book P&L is in rate bp × DV01 units. Each unit is USD 3,000 DV01. Each row includes the full
book calendar and scores idle months at zero.

| Decision window | Book months, active | Tranches | Gross / cost per month | Net per month | USD per month | NW / plain t | Stress net per month | Net per unit-month |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Development | 104, 73 | 32 | +0.531 / 0.010 | +0.521 | +1,562 | 2.43 / 2.31 | +0.517 | +5.965 |
| Validation | 47, 17 | 8 | +0.653 / 0.007 | +0.645 | +1,936 | 1.42 / 1.38 | +0.643 | +10.160 |

Development had monthly SD 2.295 bp, annualized Sharpe 0.79, 56% positive nonzero months, and
9.17 bp peak-to-trough drawdown. Validation had SD 3.215 bp, Sharpe 0.70, 65% positive nonzero
months, and 4.11 bp drawdown.

| Window | Best tranche, net bp | Worst tranche, net bp | Mean per book month without best / worst | Top three share of net | NW t range leaving out one book year |
|---|---|---|---:|---:|---:|
| Development | 2018-10-31 GEU9, +11.01 | 2015-09-30 GEM7, −4.94 | +0.415 / +0.568 | 49.8% | 2.11 to 2.40 |
| Validation | 2020-02-28 GEZ0, +19.73 | 2019-08-30 GEM0, −1.74 | +0.225 / +0.682 | 97.3% | 0.90 to 1.47 |

Removing every tranche entered in one year, with the original calendar held fixed, gives
t ranges of 2.00 to 2.69 in development and 0.93 to 1.42 in validation. The February 2020
tranche contributed 65% of validation net, and its holding period included the two March
emergency cuts. Its full-unit GE gain was 61 bp versus 59.5 bp on the matched SR3 settlement
shadow. March 2020 alone earned 19.93 bp, or 66% of validation book net. October 2018
contributed 20% of development net. Its holding period included the
December rate increase and the January 2019 decision. The five largest net contributors and
the five largest weights in each window have dated statement and policy-action logs in
[results.json](results.json).

| Tranche route | Development count, mean net per tranche, net per unit-month | Validation count, mean net per tranche, net per unit-month |
|---|---:|---:|
| Four quarters, EFFR ≥ 1% | 5, +3.068, +6.818 | 5, +5.561, +14.511 |
| Eight quarters, EFFR < 1% | 27, +1.438, +5.684 | 3, +0.842, +2.362 |

Development net by decision year in bp was +1.64 (2010), +10.54 (2011), +6.97 (2012),
+7.83 (2013), +2.12 (2014), +12.09 (2015), −2.67 (2016), +0.30 (2017), and +15.34 (2018).
Validation was +5.40 (2019), +24.93 (2020), and zero for the 2021 and 2022 decision cohorts.
Calendar-year book attribution and the tranche means without the best and worst episodes are
in [results.json](results.json).

## Benchmarks and kill criteria

| Rule | Development net per book month / unit-month | Validation net per book month / unit-month |
|---|---:|---:|
| (a) Zero | 0 / — | 0 / — |
| (b) Unconditional long | +2.378 / +2.424 | +3.759 / +5.889 |
| (c) Rally long | +0.359 / +2.046 | +0.735 / +4.073 |
| (c′) Long falls, short rallies | +0.121 / +0.461 | −0.132 / −0.540 |
| H1 minus (c), monthly mean / NW t | +0.162 / 0.53 | −0.090 / −0.22 |
| H1 minus (c′), monthly mean / NW t | +0.400 / 1.28 | +0.777 / 1.60 |

The unconditional rule held 102 unit-months in development against H1's 9.08. It earned more
per calendar month at that larger exposure. Kill 2 compares the strategies per unit-month.
The rally contrast is weak, which limits the evidence that the book earns specifically after
sell-offs. Benchmark (b) updates the unconditional question examined at a different tenor and
exit in [ZQ-1](../../ZQ-1/FINAL.md).

| Kill criterion | Verdict | Evidence |
|---|---|---|
| 1. Positive development net and NW t ≥ 1.5 | Pass | Development clears both thresholds |
| 2. Exceed the unconditional long per unit-month | Pass | Development advantage of 3.540 bp per unit-month |
| 3. Positive validation net | Pass | Positive across the full 47-month book |
| 4. Four-quarter mean net positive in each window | Pass | Five tranches per window, with a positive mean and large sampling uncertainty in each |
| 5. Development remains positive without its best tranche | Pass | +0.415 bp per book month |
| 6. Development remains positive under tick stress | Pass | +0.517 bp per book month |
| 7. L1 to L2 | Eligible | Independent replication and review precede any one-time holdout |

## Method, coverage and causality

- I compounded same-contract ES returns between consecutive C1 sessions, selecting the
  incoming contract's prior-day mark at each roll. The 2014-10-03 vendor gap and sessions with
  no eligible afternoon bar are spanned by the next marked return. ES had 3,132 marked
  sessions and 51 roll links across the extract. The earlier-than-prior-grid fallback was
  unused for both ES and ZT. I excluded the first marked session on or after each statement
  date and its preceding marked session. The registered event file carries 103 scheduled
  and eight unscheduled statements, and the alternate dates file disagrees on six dates.
  The event file governs the study.
- I truncated macro inputs independently at each decision. EFFR uses observations strictly
  before the session, CPI uses the latest available reference month through m−2, and the
  183-day lookback includes effective hikes from d−183 through d. CPI is below the G2 threshold
  on the lone decision exactly 183 days after a hike. CPI uses the extract's revised vintage.
  Six scheduled statements known by the month-end date excluded the preceding return. No
  future unscheduled statement changes a decision. [FRED EFFR](https://fred.stlouisfed.org/series/EFFR)
  · [FRED core CPI](https://fred.stlouisfed.org/series/CPILFESL)
  · [Federal Reserve target changes](https://www.federalreserve.gov/monetarypolicy/openmarket.htm)
- I routed the reference quarter with the registered IMM helpers and matched each outright by
  root, expiry, listing life, ID and symbol. Each tranche keeps its original contract. I used
  the 14:59 bar close, then the last available 14:00–14:58 close, then the same-session settlement.
  The loader rejected 274 GE, 81 SR3, and 861 ZQ rows with zero settlements as missing prices.
  The full book uses each contract's month-end marks, includes flat months, and charges
  all round-trip costs in the first book month. Weighted gross, net, stress and exposure
  reconcile exactly before export through integer quote increments and rational arithmetic.
- I corrupted every post-cutoff ES close for each of 147 decisions and recovered the same
  signal, gate inputs, routed contract and weight. I corrupted all STIR close and settlement
  inputs after each of the 40 exits under both the trade-session clock and the vendor
  publication clock. P&L and all monthly changes were identical on both replays. The
  registration gives the signal and entry the same 15:00 valuation. This is a mark-based
  return assumption. The 14:30 signal diagnostic supplies a 30-minute decision buffer.

| Decision outcome, in order | Development | Validation |
|---|---:|---:|
| G2 off | 0 | 15 |
| ES nonnegative after G2 | 70 | 22 |
| Missing entry outright or mark | 0 | 0 |
| Outside extract or other mark exclusion | 0 | 0 |
| Tranche | 32 | 8 |
| **Total** | **102** | **45** |

## Comparison with Schmeling, Schrimpf and Steffensen

The BIS working paper's Table 4 uses a pooled slope. Table 5 allows a different slope and
intercept on either side of zero. The numbers below are bp of excess return per +1 percentage
point in equities, so a negative down-month coefficient implies an expected gain after a fall.
Across the six paper horizons, the Table 5 rally coefficients range from −0.35 to +0.38,
with every absolute t below 0.4. The comparison uses the literature values supplied in the
registration. [BIS Working Paper 996](https://www.bis.org/publ/work996.htm)

| Paper horizon | Table 4 pooled slope | Table 5 down-month slope |
|---|---:|---:|
| Fed funds futures, 3m | −0.89 | −1.77 |
| Fed funds futures, 6m | −1.44 | −2.57 |
| OIS, 3m | −0.91 | −1.52 |
| OIS, 6m | −1.21 | −2.08 |
| OIS, 9m | −1.49 | −2.60 |
| OIS, 12m | −1.92 | −3.45 |

EQS-1 uses FOMC-adjusted ES and a three-month mark-to-market change in a deferred GE rate.
The paper uses full-month S&P 500 excess returns and errors measured at maturity. The
development down-month estimate implies a gain of 2.59 bp per 1% fall, inside the registration's
1.2–3.3 bp bridge and above its development minimum detectable k of 1.15. Validation's 2.28 bp
falls below its ex ante detectable k of 3.9. Both slope intervals include zero. The development
non-overlapping subsamples give opposite signs, and the positive book test alone leaves
the proposed asymmetry uncertain.

| Window | NW lag 2 down / up, slope (t) | OLS down / up for m mod 3 = 0, 1, 2, slope (t) | Three-month circular-block 95% intervals, down / up |
|---|---|---|---|
| Development, 102 | −2.59 (−1.15) / +1.06 (+0.85) | +1.78 (+0.39) / +0.58 (+0.18); −4.10 (−0.78) / +0.51 (+0.21); −5.47 (−1.14) / +2.57 (+0.61) | [−7.62, +2.22] / [−1.68, +3.75] |
| Validation, 30 | −2.28 (−0.75) / −2.65 (−0.82) | +3.93 (+0.13) / −14.42 (−0.89); +9.97 (+0.72) / +1.29 (+0.20); −11.28 (−2.04) / −2.68 (−0.46) | [−12.17, +14.19] / [−11.44, +2.64] |

The bootstrap sampled consecutive calendar blocks from the decision grid and fitted only eligible
observations. All 10,000 development draws and 9,907 validation draws identified both slopes.
Book t statistics use the registered lag rule, which gives 4 months in development and 3 in
validation. The monthly book annualizes by √12.

## Marks, the splice and portfolio fit

- **GE marks.** Development used the 14:59 close 124 times across entry, interior and exit
  marks, the earlier bar three times, and settlement once. Validation used 31 closes and one
  earlier bar. The GEU2 settlement dated 2010-12-31 was an interior mark for the November
  entry, received on 2011-01-02 at 17:03 UTC. The MDP 2 comparison found 34 of 64 distinct
  comparable C1 marks more than one supplied tick from settlement. Settlement-only net was
  +0.522 and +0.641 bp per month across the two windows, close to H1.
- **Ticks.** All 40 GE entry definitions in the extract carry a 0.0025-point increment. The
  registration's power discussion expected 0.005 points on deferred contracts. The
  definition builder stores the latest tick for the dated ID/symbol pair, so the time-stamped
  entry-time tick history remains an open data question. The reported costs use the prescribed
  extract field. [Reference-table builder](../../../../src/ustalpha/data/reference.py)
- **LIBOR basis.** Before the April 2022 root splice, the paired settlement shadow covers
  three development tranches and eight validation tranches on the same named IMM reference
  quarters. GE gained 10.17 and 2.63 bp more than SR3 per full-unit tranche on average.
  The October, November and December 2018 entries had GE minus SR3 gains of +12.5, +13.0
  and +5.0 bp, respectively, for the September 2019 reference quarter. Differences can
  reflect LIBOR credit/liquidity basis, settlement methodology, and early SOFR liquidity.
  The paired sample is small and the actual post-splice H1 sample begins in the holdout.
- **Portfolio fit.** On shared development months, EQS-1 had correlations of +0.24 with FOMC-1
  and +0.14 with EOM-1. On down full-month ES returns those were +0.37 and +0.33. The
  corresponding validation correlations were −0.04 and +0.13 overall, and +0.06 and +0.14
  in down months. The alignments use the peer logs' meeting or month-end month, and count a
  peer flat as zero inside its published coverage. The positive development down-month
  correlations suggest limited crisis diversification in this sample.
  [FOMC-1 H1 log](../../FOMC-1/claude/events_h1.csv) · [EOM-1 ZN log](../../EOM-1/claude/events_zn.csv)

## Diagnostics and secondary family

| Diagnostic | Development net per book month | Validation net per book month |
|---|---:|---:|
| Settlement marks | +0.522 | +0.641 |
| Matched SR3 settlement shadow | +0.129 | +0.581 |
| G2 bypassed | — | −0.832 |
| G2 rising-inflation clause | +0.521 | +0.252 |
| G2 hiking clause | +0.521 | +0.392 |
| G1 EFFR floor 0.25% | +0.467 | +0.645 |
| G1 EFFR floor 2.00% | +0.519 | +0.622 |
| ES signal endpoint at 14:30 | +0.511 | +0.663 |
| Two quarters above the EFFR floor | +0.430 | +0.696 |
| Six quarters above the EFFR floor | +0.566 | +0.656 |
| Six-month hold | +0.940 | +0.617 |

**Diagnostic implementation choices.** The 14:30 variant changes the final ES endpoint only.
The two- and six-quarter variants use those tenors above the floor and eight quarters below it.
The two-quarter test excludes March and December 2018 because GE expires before the scheduled
exit. The six-month test uses the original tranche weight and ends the book calendar at the
last observed month if the nominal tail exceeds the extract. The affected late validation
decisions are flat under G2. The no-G2 and hiking-only tests each encounter three missing
live GE definitions in late 2021 or early 2022. Their results cover the executable subset.
The sign of the no-G2 result is consistent with the gate's premise and the regime that
motivated its registration. The validation gate audit supplies descriptive evidence.

| Development secondary | Tranches | Net per book month | NW t | Holm one-sided p |
|---|---:|---:|---:|---:|
| S1 ZQ, five months out | 32 | +0.064 | 1.69 | 0.166 |
| S2 Strict EFFR floor | 5 | +0.148 | 1.04 | 0.166 |
| S3 One-month hold, full tranche size | 32 | +1.035 | 2.35 | 0.056 |
| S4 Expanding bottom quintile | 16 | +0.607 | 1.42 | 0.166 |
| S5 ZT at the USD 3k DV01 unit, desk-v1 | 32 | +0.222 | 1.73 | 0.166 |
| S6 Full calendar-month ES return | 29 | +0.396 | 2.14 | 0.080 |

Holm uses one-sided HAC normal p-values. The one-month hold also improves net per unit-month,
from 5.96 to 11.63 bp, although its adjusted p is above 0.05. The ZQ comparison used 18
settlement marks, including six entries. S5 fixes ZT contract count within each leg from
entry DV01 using duration 1.9 and sizes each incoming leg at the pre-switch mark. Entry, exit
and both sides of each roll contribute to aggregate desk costs. There were 21 distinct
candidates across 35 candidate-window records. With all 21 candidates in the Sharpe penalty
and within-window monthly Sharpe dispersion, H1's deflated Sharpe probability is 0.912 in
development and 0.508 in validation. The DSR is descriptive because it treats correlated rule
variants as separate draws.

## Round 2

Keep H1 frozen for the blind replication. Prioritize a matched GE/SR3 comparison at common
timestamps, a verification of historical deferred ticks and CPI vintages, and an executable
post-signal quote check. The approved next round could pre-specify the one-month hold as a
secondary and compare it at equal unit-month exposure on the same matched cohort. I would
retain the four-quarter cap and report the rally contrast on every replication. The eight
validation trades and the lack of primary SOFR trades make a forward SR3 sample particularly
important for the intended use regime.

**In plain language.** After a bad month for stocks, the market sometimes priced in more
Fed easing over the following three months. Trading that move earned more per unit of risk
than holding the same rate contracts every month. A few episodes supplied much of the
profit, especially the pandemic cuts, and the main test used Eurodollars. The next
test is whether the pattern carries over to SOFR futures.

Reproduce with the frozen extract selected through `USTALPHA_DATA_DIR`. A separate
vectorized replay matched every primary decision, tranche and book month. An intercept-only
statsmodels HAC fit independently matched both reported Newey–West t statistics.

```sh
uv run --locked python research/signals/EQS-1/codex/study.py
```
