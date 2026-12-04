# ANN-1 round 1 · Codex

**H1 clears both registered L1 gates and qualifies for blind L2 replication.** Long ZN earned
**+0.519 bp per event** in development with Newey–West t **1.54**, and **+0.220 bp** in
validation with t **0.41**. Validation falls to **−0.116 bp** without 2023 and to **+0.044 bp**
under the tick stress. The evidence supports replicating the rule before choosing a holdout.

## Protocol

I used the frozen ATT-1 extract and assigned holds to windows by release or benchmark exit date.
The BLS 08:30 calendar defines one event per Employment Situation, CPI, or PPI date. The FOMC
blackout runs from the second eligible session before a scheduled statement through the session
after it, inclusive, and also covers every statement date in the supplied FOMC calendar. Eligible
sessions follow FOMC-1's regular-session rule, with a ZN bar starting at or after 13:00 New York
on its own date and more than 300 bars. For the month-end blackout and previous-session lookup I
used the repository's CME calendar, including shortened sessions. The calendar keeps genuine
sessions in place when the extract lacks their rows. [ANN-1 registration](../README.md),
[FOMC-1 protocol](../../FOMC-1/README.md), [BLS release archive](https://www.bls.gov/bls/news-release/empsit.htm),
[Federal Reserve statement calendar](https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm).

Both ZN marks are in the release day's front contract, keyed by instrument ID and symbol. The
15:00 mark uses the 14:59 New York bar close, with TSM-1's same-session fallback from 14:00 when
needed. S6 uses the exact 08:29 bar close, which completes at the 08:30 boundary. The return is
`10,000 × (exit / entry − 1) / D`, where `D` is 6.3 for ZN, 4.1 for ZF and 13.5 for ZB. Positive
P&L means futures prices rose. The decision view charges two `desk-v1` orders at USD 3k DV01. The
stress charges one tick plus USD 2.50 per contract per round trip, expressed in yield bp with the
entry mark and the same duration proxy. The extract's contract definitions agree with the tick
sizes used for all three roots. [TSM-1 mark convention](../../TSM-1/README.md),
[cost policy](../../PROCESS.md#3-costs-which-model-decides-and-its-version).

The registered H1, secondary family, windows and gates were used as written. The registration
leaves the USD annualization denominator implicit. I used a 252-session year and separately report
realized sums by calendar year. The daily Sharpe assigns each completed hold to its exit date
and gives sessions without a completed replay trade zero P&L. Per-event means use priceable,
non-excluded holds. All such holds are long. Newey–West uses Bartlett weights on date-ordered
events with lag `max(floor(4(T/100)^(2/9)), 2)`. The H1 lag is four in both windows.

## H1 results and decision

| Sample | Holds | Gross bp/event | Desk net bp/event | NW t | Net 95% CI, bp | Net hit rate | Daily Sharpe, annualized | Net USD/event | Net USD/year | Stress bp/event | Stress NW t |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Development | 264 | +0.573 | +0.519 | 1.54 | [−0.141, +1.178] | 52.7% | 0.53 | +1,556 | +46,783 | +0.346 | 1.03 |
| Validation | 162 | +0.274 | +0.220 | 0.41 | [−0.826, +1.266] | 54.3% | 0.16 | +660 | +20,861 | +0.044 | 0.08 |

1. **Development passes.** Net mean is positive and t = 1.541 clears the 1.50 cutoff by 0.041.
2. **Validation passes.** Net mean is positive. The 95% interval spans zero and the literature's
   approximate effect size.
3. **L1 to L2 is eligible.** Both numerical gates pass. Under the registration, Grok and
   Antigravity replicate blindly and the owner chooses a holdout before any holdout read.
   The declared 08:30 holdout remains unspent.

| Window | Best desk-net event, bp | Mean without best, bp | Worst desk-net event, bp | Mean without worst, bp | Leave-one-year-out NW t |
|---|---|---:|---|---:|---:|
| Development | 2011-07-08, +15.942 | +0.460 | 2015-02-06, −14.187 | +0.575 | [0.86, 2.23] |
| Validation | 2022-11-10, +31.417 | +0.026 | 2022-08-05, −18.129 | +0.334 | [−0.23, 1.00] |

Removing 2011 or 2014 takes development t below 1.0. The best validation event supplies 88% of
the aggregate net P&L, and validation stress averages −0.150 bp without it. Omitting 2023 takes
validation to −0.116 bp with t −0.23. The observed HAC standard errors are 0.337 and 0.534 bp, so
even a true 0.4 bp effect would have t near 1.2 and 0.75 at this precision.

## Non-release benchmark

The comparator takes the same ZN hold on every priceable, non-excluded session without any of the
five BLS series. The matching desk charge leaves the gross and net gaps equal. Welch t and its
interval describe the registered comparison and assume independence across observations. Related
calendar and market regimes can affect that approximation.

| Sample | Benchmark sessions | Gross bp/session | Net bp/session | Benchmark NW t | Release minus benchmark, bp | Welch t | Welch 95% CI, bp | Leave-one-year-out Welch t |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Development | 1,218 | −0.153 | −0.207 | −1.56 | +0.726 | 2.05 | [+0.031, +1.421] | [1.44, 2.72] |
| Validation | 709 | −0.297 | −0.352 | −1.76 | +0.572 | 0.90 | [−0.674, +1.818] | [0.30, 1.18] |

| Benchmark window | Best desk-net session, bp | Mean without best, bp | Worst desk-net session, bp | Mean without worst, bp | Leave-one-year-out NW t |
|---|---|---:|---|---:|---:|
| Development | 2016-06-24, +19.095 | −0.223 | 2010-12-07, −24.793 | −0.187 | [−1.97, −0.90] |
| Validation | 2023-03-17, +22.097 | −0.383 | 2020-03-17, −22.897 | −0.320 | [−2.09, −1.09] |

| Year | H1 holds | H1 gross bp | H1 net bp | H1 stress bp | H1 NW t, net | H1 total net USD | Benchmark net bp | H1 minus benchmark, bp |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 2010, partial | 16 | −0.351 | −0.405 | −0.583 | −0.28 | −19,455 | −1.544 | +1.139 |
| 2011 | 34 | +2.004 | +1.949 | +1.773 | 2.09 | +198,818 | −0.160 | +2.109 |
| 2012 | 31 | −1.138 | −1.193 | −1.355 | −1.06 | −110,914 | +0.405 | −1.598 |
| 2013 | 30 | +0.719 | +0.665 | +0.496 | 0.81 | +59,856 | −0.107 | +0.772 |
| 2014 | 30 | +1.934 | +1.880 | +1.705 | 2.50 | +169,191 | +0.165 | +1.715 |
| 2015 | 31 | +1.382 | +1.328 | +1.157 | 1.18 | +123,518 | −0.543 | +1.871 |
| 2016 | 30 | +0.137 | +0.083 | −0.084 | 0.09 | +7,451 | −0.372 | +0.455 |
| 2017 | 29 | +0.137 | +0.082 | −0.093 | 0.10 | +7,167 | −0.021 | +0.103 |
| 2018 | 33 | −0.196 | −0.250 | −0.436 | −0.37 | −24,791 | −0.265 | +0.015 |
| 2019 | 33 | −0.522 | −0.576 | −0.750 | −0.97 | −57,073 | +0.172 | −0.749 |
| 2020 | 32 | +0.705 | +0.650 | +0.494 | 0.81 | +62,419 | −0.058 | +0.708 |
| 2021 | 33 | +0.480 | +0.426 | +0.264 | 0.69 | +42,146 | −0.381 | +0.807 |
| 2022 | 33 | −0.887 | −0.941 | −1.129 | −0.61 | −93,201 | −0.931 | −0.011 |
| 2023 | 31 | +1.696 | +1.642 | +1.439 | 0.96 | +152,661 | −0.581 | +2.223 |

## Comparison with Savor and Wilson

The proposal records a **+3.4 price-return bp** daily excess-return gap for 10-year cash Treasuries
over 1961–2009, with t **2.23**. The registration translates that to roughly **+0.4 yield bp**
using cash-bond duration. Our ZN gross gaps of **+0.726** and **+0.572 yield bp** correspond to
**+4.57** and **+3.60 price-return bp** with ZN's 6.3 duration proxy. The estimates have the same
sign and a similar order of magnitude. The paper included FOMC days and used cash-bond excess
returns. ANN-1 tests later futures marks with FOMC and month-end blackouts. The valuation
differences and the wide validation interval limit what the numerical similarity establishes.
[Savor and Wilson, JFQA (2013)](https://ideas.repec.org/a/cup/jfinqa/v48y2013i02p343-375_00.html),
[author manuscript](https://faculty.wharton.upenn.edu/wp-content/uploads/2012/04/Draft20111128p_edited.pdf),
[repo evidence summary, section 19](../../QUEUE_proposal_2026-12-03.md#19-ann-1-the-macro-announcement-premium-on-release-days).

## Release series and registered secondary family

| Series | Development holds | Development net bp | Development NW t | Validation holds | Validation net bp | Validation NW t |
|---|---:|---:|---:|---:|---:|---:|
| NFP | 95 | +0.142 | 0.25 | 56 | −0.696 | −0.77 |
| CPI | 80 | +0.506 | 0.90 | 54 | +0.738 | 0.86 |
| PPI | 89 | +0.932 | 1.68 | 52 | +0.669 | 1.01 |

| Development variant | Holds | Gross bp | Net bp | Stress bp | NW t, net | One-sided p | Holm p | DSR |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| S1 NFP | 95 | +0.197 | +0.142 | −0.031 | 0.25 | 0.402 | 0.803 | 0.269 |
| S2 CPI | 80 | +0.561 | +0.506 | +0.333 | 0.90 | 0.184 | 0.571 | 0.564 |
| S3 ZF | 264 | +0.555 | +0.516 | +0.345 | 1.68 | 0.047 | 0.279 | 0.786 |
| S4 ZB | 264 | +0.433 | +0.403 | +0.259 | 1.20 | 0.114 | 0.571 | 0.708 |
| S5 No blackouts | 303 | +0.420 | +0.366 | +0.193 | 1.17 | 0.121 | 0.571 | 0.633 |
| S6 Pre-release | 266 | +0.086 | +0.032 | −0.141 | 0.17 | 0.433 | 0.803 | 0.263 |

| Variant | Best event, bp | Mean without best, bp | Worst event, bp | Mean without worst, bp | Leave-one-year-out NW t |
|---|---|---:|---|---:|---:|
| S1 | 2011-07-08, +15.942 | −0.026 | 2015-02-06, −14.187 | +0.295 | [−0.67, 0.68] |
| S2 | 2011-06-15, +14.926 | +0.324 | 2018-02-14, −8.868 | +0.625 | [0.08, 1.55] |
| S3 | 2011-07-08, +18.015 | +0.449 | 2015-02-06, −17.388 | +0.584 | [1.01, 2.08] |
| S4 | 2011-09-02, +15.975 | +0.344 | 2015-03-06, −15.471 | +0.464 | [0.64, 1.93] |
| S5 | 2011-07-08, +15.942 | +0.314 | 2010-12-14, −18.143 | +0.427 | [0.48, 1.88] |
| S6 | 2016-01-15, +7.706 | +0.003 | 2018-06-01, −8.702 | +0.065 | [−0.56, 1.22] |

The one-sided p-values use standard-normal tails of the NW t-statistics. The smallest Holm p is
0.279. H1's development deflated Sharpe probability is **0.775**, using the cross-candidate
dispersion of daily Sharpes across **seven** distinct signal candidates. The trials ledger has
ten candidate-window rows, including the descriptive benchmark in both windows. ZF's t is
slightly higher than H1's on development, with nearly identical mean net P&L per event. The
pre-release-only return is small and turns negative under stress. Two shortened Good Friday
sessions have the pre-release exit mark and lack the 15:00 mark, so S6 has two extra holds.
[Lucca and Moench, Journal of Finance (2015)](https://doi.org/10.1111/jofi.12196).

## Data coverage and timing audit

| Sample | Calendar release dates | Traded | Rule exclusions, union | FOMC hold | FOMC statement | Last three sessions | Listed data drops |
|---|---:|---:|---:|---:|---:|---:|---:|
| Development | 308 | 264 | 39 | 38 | 12 | 3 | 5 |
| Validation | 180 | 162 | 14 | 14 | 4 | 0 | 4 |

Reason counts overlap. Every statement-day H1 exclusion also falls in a scheduled FOMC hold.
Two development month-end exclusions overlap FOMC. The 2014-10-03 payrolls date is a known vendor
gap. CPI on 2017-04-14 and 2020-04-10 fell on full Good Friday closures. NFP on 2012-04-06,
2015-04-03, 2021-04-02 and 2023-04-07 lacks a qualifying 15:00 exit mark on shortened Good
Fridays. NFP on 2013-07-05 and 2019-07-05 lacks the previous session's 15:00 mark after the July
4 holiday. The benchmark accounts for 1,769 and 1,033 non-release candidates. Of these, 444 and
261 are rule exclusions, and 107 and 63 are pricing drops. The extract has one Sunday print
labeled 2018-08-05 outside the CME calendar. Every completed H1 hold used exact 14:59 bars on
both legs. [Repository data-quality flags](../../../../configs/data_quality.csv).

At every planned entry cutoff, I changed all four OHLC fields for every future one-minute bar
and recomputed the event lists, exclusions, and positions. They were identical for all 3,288 ZN,
307 ZF and 307 ZB cutoffs with the extract's calendar and contract labels held fixed. Synthetic
tests check the 14:00 fallback boundary, exclusion overlap, multi-release deduplication, the
08:29 and 14:59 bar boundaries, and a switch into the new contract using its previous-session
mark. A separate reconstruction from exact 14:59 bars matched every H1 return, both benchmark
means and counts, and both primary HAC t-statistics.

The extract assigns its front using the prior session's full volume, which arrives after the
entry mark. The new contract already led the outgoing front in completed-bar volume by 15:00
on both H1 switch trades, 2012-06-01 and 2018-06-01. This checks the observed pair on those dates.
An entry-time contract rule still needs its own timestamped replay. The supplied FOMC calendar
also labels historical unscheduled actions ex post. This affected two benchmark exclusions on
their own statement dates and zero H1 exclusions. Calendar vintage and roll-label availability
remain separate from the OHLC perturbation result.

## Round 2

Keep H1 fixed for blind replication. For any subsequent timed replay, freeze the contract
selection rule and release-calendar vintages known at entry. Report the two switch dates,
validation without the largest event, and the 2023 omission alongside the headline. The
registered development family gives little basis for changing contracts, narrowing to a single
release series, or moving the exit before the announcement.

## Plain language

In this replay, buying 10-year Treasury futures the afternoon before payrolls, CPI, or PPI and
selling the next afternoon earned about USD 1,556 per included release in development and USD
660 in validation at the desk's research size. Ordinary days in the comparison lost money on
average. The validation gain was small under the higher trading-cost assumption, and one large
CPI-day rally accounted for most of it. The rule cleared the agreed thresholds for another
independent study. The holdout remains available for a later confirmation.

## Reproduction

With `USTALPHA_DATA_DIR` pointing to the frozen ATT-1 extract, run
`uv run --locked python research/signals/ANN-1/codex/study.py` from the worktree root.
The run performs the timing checks and writes [results.json](results.json) and
[trials.jsonl](trials.jsonl), with the code hash in both files and the registration hash in the
results. Results include the H1 event tape, benchmark and secondary exclusions and drops,
annual and per-series statistics, and concentration under all three cost views.
