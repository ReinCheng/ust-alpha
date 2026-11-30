# EOM-1 month-end duration bid

## Round 2

### Changes

- The trading calendar now requires more than 300 ZN bars and a last own-date bar at or after
  13:00 New York. It keeps early closes whose last bars start at 13:14 and moves two
  validation month-ends. The data audit lists all 68 dates removed by the new cutoff.
- Every trade selects its contract from the entry session's roll row. It uses the second
  contract if the front reaches first notice on or before the scheduled exit. First notice is
  calculated from the dated expiry and scheduled business days. Entry and exit use the same
  ID and raw symbol. The monthly receipts record first notice, the selected contract, and
  any exclusion.
- The placebo kill uses gross means and a gross Newey–West t in development. Validation's
  placebo is reported for context. The daily profile and next-month placebo enforce both
  bounds of each sample. The cost stress charges 1.5 ticks plus the fixed USD 2.50 fee.
- The 74-test Holm family includes the 70 grid cells and four conditioners. Deflated Sharpe
  uses the best of the 70 grid cells and their Sharpe variance, with 74 as the trial count.
- H-E1 now counts eligible nominal fixed-coupon offerings of at least USD 1 billion auctioned
  through E+1, under the amended announcement convention. January 2009 through May 2010
  supplies the warm-up for the trailing 12-month median.
- Part B compares two outright substitutes with the primary on common development months,
  then evaluates the selected substitute in validation. The trial ledger tags all three
  comparisons and records the selected validation result. The figures and causality checks
  have been updated for the amended rules.

### Amended primary and kill verdicts

**The amended ZN trade passes gates 1–3 and is eligible for the owner's holdout.** The extract
prices 103 of 103 development months and 41 of 42 validation months. The validation interval
includes zero.

| Monthly ZN statistic | Development, Jun 2010–Dec 2018 | Validation, Jan 2019–Jun 2022 |
|---|---:|---:|
| Calendar months with a long entry decision | 103 | 42 |
| Months with a same-contract exit | 103 | 41 |
| Mean gross, price bps | +18.79 | +17.24 |
| Gross Newey–West t | 4.52 | 2.06 |
| Mean round-trip cost, price bps | 1.44 | 1.39 |
| Mean net, price bps | **+17.35** | **+15.85** |
| Mean net, yield-equivalent bp | +2.75 | +2.52 |
| Median net, yield-equivalent bp | +3.70 | +1.11 |
| Nominal 95% HAC interval for mean net, yield-equivalent bp | [1.45, 4.06] | [−0.16, 5.19] |
| Net Newey–West t | **4.17** | **1.90** |
| Positive net months | 66.0% | 56.1% |
| Annualized net Sharpe | 1.27 | 0.98 |
| Mean net per contract, USD | +217.77 | +200.63 |

| Registered kill criterion | Verdict | Evidence |
|---|---|---|
| 1. Development mean net ≤ 0 or t < 2 | Pass | +17.35 net price bps, t = 4.17. |
| 2. Validation mean net ≤ 0 | Pass | +15.85 net price bps across 41 months. |
| 3. Development other-days gross ≥ half the month-end gross and t ≥ 2 | Pass | +1.01 gross price bps versus a +9.39 hurdle, t = 0.34. Validation's descriptive comparison is −6.31 versus +8.62, t = −1.45. |
| 4. Holdout | Pending | The owner runs the July 2022–October 2026 holdout once. Its prices are absent from this extract. |

The round-1 literal results were +16.01 net price bps in development (99 months, t = 3.70) and
+17.14 in validation (27 months, t = 1.88). The amendment restores four development and 14
validation observations and preserves the gate verdict. The cumulative series resets at each
window and marks the unpriced February 2020 trade below the curve. [Cumulative net P&L](cumulative_net_pnl.png)

### Part B refinement

**The exploratory proposal is to buy one ZB contract for the last three trading sessions.** Enter at
15:00 New York on E−3 and exit at 15:00 on E, with the amended ZN calendar defining both
dates. Use ZB's entry-session front unless its first notice is on or before E, in which case
use that session's second contract. Hold the selected ID and symbol through exit. Each mark
is the close of the last minute starting strictly before the clock, or the last trade on an
early close. Exclude an unavailable mark. Charge one dated tick plus USD 2.50 per round
trip, expressed in price bps at entry. Divide by the fixed ZB duration of 13.5 for
yield-equivalent bp.

I compared **three configurations** in development, comprising ZF and ZB as outright
substitutes and ZN as the benchmark. All use the same dates and clocks, and all 103
development months are common. An alternative had to have positive mean net and NW t ≥ 2 on
its full development sample and the common sample, plus lower mean cost per unit of
approximate DV01 than ZN on the common sample. The lowest cost wins, with higher common
net Sharpe as the tie-break. Every configuration appears in the registered 70-cell grid.
[Selection record and all candidates](results.json)

| Development comparison | Months | Mean net, price bps | Mean net, yield-equivalent bp | NW t | Net Sharpe, ann. | Mean cost, price bps | Mean cost, yield-equivalent bp |
|---|---:|---:|---:|---:|---:|---:|---:|
| ZN benchmark | 103 | +17.35 | +2.75 | 4.17 | 1.27 | 1.436 | 0.2280 |
| ZF | 103 | +12.42 | +3.03 | 4.28 | 1.43 | 0.863 | 0.2106 |
| ZB, selected | 103 | +30.23 | +2.24 | 3.99 | 1.18 | 2.352 | 0.1743 |

| Selected ZB result | Months | Mean net, price bps | Mean net, yield-equivalent bp | NW t | Net Sharpe, ann. | Mean cost, price bps |
|---|---:|---:|---:|---:|---:|---:|
| Development | 103 | +30.23 | +2.24 | 3.99 | 1.18 | 2.35 |
| Validation | 41 | +29.00 | +2.15 | 2.18 | 1.04 | 2.11 |

At equal approximate DV01 the modeled cost is 24% lower than ZN in development, using a
single futures order per side. A desk with an existing long-end risk allocation could use
ZB to express the same calendar trade and size it by entry DV01, approximated as duration
times entry price in points times face value, divided by one million. It would take different
yield-curve exposure. The development mean per unit of DV01 and Sharpe were both higher in
ZF and ZN. The choice prioritizes cost, and the study's trade bars leave market impact and
executable size unmeasured. ZB's February 2020 exit was also unpriced.

Validation was seen in round 1. The new comparison used only development, and the
selected ZB validation numbers are descriptive. The pre-registered ZN primary determines
the holdout verdict. The owner's merged refinement is a secondary holdout result.

## Comparison with Hartley and Schwarz

Hartley and Schwarz report about +17 price bps gross over the last three trading days for
10-year Treasury futures in 1990–2018, with a t around 8. The overlapping development
period earns +18.79 gross price bps with a t of 4.52 on 103 months. The same amended trade
earns +17.24 gross after the paper's sample. Validation starts in January 2019 and includes
months before the November working-paper version. The broader paper sample, trade marks and
inference differ from this study. [Hartley and Schwarz, *Predictable End-of-Month Treasury Returns*](https://rodneywhitecenter.wharton.upenn.edu/wp-content/uploads/2019/12/17-19.Schwarz.pdf)

## Placebos and daily timing

| Three-session ZN hold | Development n / gross / net / gross t | Validation n / gross / net / gross t |
|---|---:|---:|
| Other days of the same month | 103 / +1.01 / −0.42 / 0.34 | 42 / −6.31 / −7.70 / −1.45 |
| First three days of the next month | 102 / −9.06 / −10.49 / −1.48 | 40 / −5.71 / −7.09 / −0.58 |

Gross and net means are price bps. The other-days control averages three-session holds
ending from the sixth trading session through E−6, inclusive, first averaging within each
month. It uses 1,025 underlying holds in development and 418 in validation. On matched
months the primary exceeds this control by +2.82 net yield-equivalent bp in development
(95% HAC interval [1.11, 4.54], n = 103) and +3.82 in validation ([0.62, 7.02], n = 41).
The next-month means suggest some giveback, with wide intervals. The last month in each
window loses its reversal observation at the window boundary. The February 2020 reversal
has no pre-clock entry.

The last three daily means in development are +9.18, +4.88 and +4.76 gross price bps.
Validation's corresponding means are +9.82, −1.61 and +9.09. Its E−6 mean of +10.23 shows
how noisy the individual days can be. The figures' intervals are pointwise. Each profile
point selects its own dated contract and uses its own priced months. [Daily return profile](daily_profile.png)

## Robustness

Means below are net price bps. The registered calendar split groups March, June, September
and December. Actual front transitions can occur in the preceding months. The entry rule
selected the second contract in 34 development and 14 validation months. Thirty development
trades exited in a priced contract other than that day's front.

| View | Development n / mean / t | Validation n / mean / t |
|---|---:|---:|
| March, June, September, December | 35 / +17.35 / 2.39 | 14 / +19.30 / 1.30 |
| Other calendar months | 68 / +17.36 / 3.20 | 27 / +14.07 / 1.22 |
| 1.5 ticks plus the fixed fee | 103 / +16.73 / 4.03 | 41 / +15.25 / 1.83 |
| Drop overlapping FOMC or payroll dates | 83 / +18.99 / 4.28 | 31 / +10.76 / 1.10 |
| 2010–2014 | 55 / +21.72 / 3.73 | |
| 2015–2018 | 48 / +12.35 / 2.29 | |

| Year | Priced months | Mean net price bps | NW t |
|---|---:|---:|---:|
| 2010, from June | 7 | +62.55 | 4.06 |
| 2011 | 12 | +16.22 | 1.41 |
| 2012 | 12 | +27.20 | 3.55 |
| 2013 | 12 | +3.53 | 0.51 |
| 2014 | 12 | +16.12 | 1.90 |
| 2015 | 12 | +5.98 | 0.47 |
| 2016 | 12 | +25.35 | 2.39 |
| 2017 | 12 | +0.76 | 0.09 |
| 2018 | 12 | +17.29 | 1.77 |
| 2019 | 12 | +18.54 | 2.37 |
| 2020 | 11 | +21.90 | 1.68 |
| 2021 | 12 | −4.03 | −0.21 |
| 2022, through June | 6 | +39.17 | 1.59 |

The event filter dropped 20 development and 10 validation trades, all on FOMC statement
dates. The FOMC calendar supplies dates, so the filter also drops a holding period whose
entry date has a statement. The payroll filter compares the release timestamp with the
observed holding interval. [FOMC calendars](https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm) · [BLS Employment Situation archive](https://www.bls.gov/bls/news-release/empsit.htm)

## Conditioners and multiple testing

| Development contrast | Priced group sizes | Effect | NW t | Holm p |
|---|---:|---:|---:|---:|
| H-E1, higher versus other issuance DV01 | 21 / 82 | −0.37 net yield-equivalent bp | −0.31 | 1.00 |
| H-E2, quarter-end versus other months | 35 / 68 | −0.001 net yield-equivalent bp | −0.001 | 1.00 |
| H-E3, higher versus other trailing volatility | 31 / 68 | +USD 55.50 net per contract | 0.47 | 1.00 |
| H-E4, month-end versus other days, 15:00–16:00 | 100 paired | −0.56 gross price bps | −0.89 | 1.00 |

H-E1 classifies all 103 development months. It takes the original nominal coupon term and
a fixed semiannual 4% par yield as a duration proxy, then multiplies by offered par and
divides by 10,000 to obtain dollar DV01. Under amendment 5 the offerings settling from
E−5 to E+1 and auctioned by E+1 are treated as already announced on E−3. The calendar
contains final offering amounts and lacks announcement timestamps and vintages. The
pre-extract feature history uses weekdays minus US federal holidays and Good Friday.
H-E3 uses the standard deviation of 20 daily returns on the entry-selected dated contract
as of the previous trading day. It compares with the median of available earlier months.
Four development months lack either that history or its cut point. Higher-volatility
months earn +0.80 net yield-equivalent bp more on average. The dollar contrast's 95% HAC
interval is [−179, +290] USD per contract. [Treasury FiscalData auction records](https://fiscaldata.treasury.gov/datasets/treasury-securities-auctions-data/)

H-E4's later hour earns −0.70 gross price bps at month-end and −0.13 on the same months'
other dates. The paired difference has a nominal 95% interval of [−1.82, +0.69]. Three
early closes have only one distinct clock mark. The futures estimate gives little
evidence of an incremental 15:00–16:00 month-end bid in development. The NY Fed sources
study Treasury cash trading activity around month-end and the close. [End-of-Month Activity Across the Treasury Market](https://libertystreeteconomics.newyorkfed.org/2025/10/end-of-month-activity-across-the-treasury-market) · [Treasury Trading at the Close](https://libertystreeteconomics.newyorkfed.org/2026/09/treasury-trading-at-the-close/)

Of 70 registered development grid cells, 35 survive Holm at 5% across the 74 tests. The
ZN primary appears once with adjusted p = 0.0019. Shifting both ZN clocks to 16:00 gives
+17.03 net price bps (n = 103, t = 4.06, Holm p = 0.0026). ZN's three-day 15:00
counterparts in ZF, ZB, UB and the basket also survive. The grid and H-E1 and H-E3 tests
are one-sided in their stated positive direction. H-E2 and H-E4 are two-sided.

The five-session ZF trade at 15:00 leads both net Sharpe (1.50 annualized) and adjusted
p (0.000082) on 103 development months. Its deflated Sharpe probability is **0.965**,
using 74 trials, the sample variance of 0.00878 across the 70 monthly grid Sharpes and
an expected maximum null monthly Sharpe of 0.2270. The calculation uses the best cell's
finite-sample skew and Pearson kurtosis. The cells share trading days and price moves,
and N = 74 is the registered nominal count. [Bailey and López de Prado, *The Deflated Sharpe Ratio*](https://doi.org/10.3905/jpm.2014.40.5.094)

## Data coverage and timing

The extract has 3,106 regular sessions before the 13:00 filter and 3,038 afterward. One
further row is a nonregular Sunday with a single 17:59 bar. Twenty-one of the retained
sessions end before 15:00. The Good Fridays of March 29, 2013 and March 30, 2018 have no
row in the supplied session file. The 2021 Memorial Day session ends at 12:59, placing
May 2021's E on May 28. On June 30, 2020, the degraded ZN session has 604 bars but its
last bar is 10:10 New York and the worker's 11:00–17:00 extract contains no ZN bar on
that date. The cutoff moves that month's E to June 29. This is a data-driven calendar
shift. The historical session file is a fixed study input, and a live implementation
needs a calendar known at order time. [Session and month-end audit](results.json)

There are no missing primary months in development. February 2020 is the sole unpriced
validation outcome. February 28 satisfies the calendar rule, but the degraded day's
first available ZNM0 minute starts at 15:00. The exact-clock bar is
excluded by the marking rule. The planned long entry remains in the ledger. The
October 3, 2014 vendor gap falls outside the amended calendar, and the quality file
flags potential system-priced spread-leg prints in OHLCV through November 19, 2015.
Across all six panels the audit found zero duplicate timestamp/ID/symbol keys, zero
local-date mismatches and zero invalid close prices. [Repository data notes](../../../../docs/DATA.md) · [Trade receipts](results.json)

## Implementation and checks

- First notice uses the last scheduled weekday before the expiry month, omitting US
  federal holidays and Good Friday. Dated terms are keyed by vendor ID and raw symbol
  and checked against the entry date. The roll file assigns the front and second using
  the previous session's volume. The same entry rule applies across the grid and
  diagnostics. The basket allocates equal dollar DV01 to ZF, ZN, ZB and UB, with price
  bps measured against total entry notional and dollar P&L scaled to USD 100 of DV01.
  [Roll builder](../../../../src/ustalpha/data/reference.py)
- Each priced month receives equal weight. Positive yield-equivalent bp is a gain on a
  long position. Missing trades are omitted and recorded by date and reason. NW uses
  Bartlett weights on the chronological priced-month series and the registered lag
  rule. Intervals and p-values use a t reference with T−1 degrees of freedom.
- Synthetic checks include the 13:00 boundary, strict pre-clock bars, DST, a genuine
  early close, ID reuse, a missing exit, the Memorial Day first-notice rule and the
  development-only gross placebo gate. Five real ZN, ZF and ZB probes retain their
  entry contract, price, long decision and lagged volatility after corruption and
  truncation. The probes make 5,154,262 later-bar mutations in total and also remove
  later roll rows. H-E1 and H-E3 thresholds pass the earlier-only feature check.
  [Causality receipts](results.json) · [Trial ledger](trials.csv)
- A separate reconstruction matched 288 priced ZN and ZB holds, their HAC summaries,
  both other-days placebos, the tick-only stress, all 74 Holm adjustments, deflated
  Sharpe and the issuance warm-up.

## What I would change

Use an independently dated exchange calendar for live scheduling so a feed outage can
be recorded as an unpriced trade on its scheduled date. Recover the missing February
and June 2020 observations from a timestamped vendor source for a data audit. Treasury
announcement timestamps and vintages would verify the H-E1 known-at convention.
Timestamped quotes and depth would allow a cost and execution check for the ZN and ZB
trades around roll and early-close sessions.

## Website summary

Buying 10-year Treasury futures for the last three trading days of each month earned
about 17 price basis points after modeled costs in 2010–2018 and about 16 in
2019–June 2022. The same trade on other days earned little in the earlier period and
lost money in the later one. The 2019–2022 month-end estimate is uncertain and one
trade lacked an exit price. The amended rule passes its first three tests and is
eligible for the later holdout.

## Reproduction

From the repository root with the study's `USTALPHA_DATA_DIR` set, run
`.venv/bin/python -B research/signals/EOM-1/codex/study.py`. It writes the results,
trial ledger and two figures in this directory. All four outputs were byte-identical
on a fresh run. [Pre-registration](../README.md) · [Round 1 review](../review_r1.md)
