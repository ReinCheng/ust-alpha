# COMBO-1 trade-level replay

This is a **historical combination baseline** at USD 3,000 gross DV01. On validation, the
15:00 marked book earned **USD 447 per session** at **1.06 annualized Sharpe** with sleeve-order
costs. Delaying OFI-1b by one minute reduced validation P&L by **USD 24 per session**. The
historical cap book estimated an increase of USD 19 using its average delay shift. Every
replay stayed at or below the cap. The reused holdout is shared with the sleeve studies and
was part of the basis for choosing the sleeves. [Historical cap book](../claude/book.json) ·
[Publication and combination rules](../../PROCESS.md#8-publication)

## Standalone fill check

Each row below reproduces the published primary rule at USD 3,000 DV01 per order and `desk-v1`.
FOMC-1 H1 and EOM-1 use their original bar-close windows and dated ZN contract choices, including
the first-notice switch into the second contract when the study calls for it. OFI-1b uses the
published ZF variant `v01` in the tick-rule extract. Validation inherits the trailing development
history, and the published OFI holdout restarts its same-clock RMS warm-up. The calendar checks
cover gross and net means, Newey–West t, hit rates and Sharpe. The OFI check also reconstructs
the covered flats, gross per trade, trade counts and daily net. [FOMC desk receipt](../../FOMC-1/desk_cost_decision.json) ·
[EOM desk receipt](../../EOM-1/desk_cost_decision.json) · [OFI development and validation](../../OFI-1/claude/round2.json) ·
[OFI holdout receipt](../../OFI-1/holdout_ofi1.json)

| Sleeve and unit | Development | Validation | Reused holdout |
|---|---:|---:|---:|
| FOMC-1 H1, trades / net USD per trade | 69 / 5,231 | 31 / 5,808 | 31 / 10,709 |
| EOM-1, trades / net USD per trade | 103 / 8,784 | 41 / 8,048 | 52 / 3,442 |
| OFI-1b, trades / net USD per covered session | 1,438 / 167 | 588 / 38 | 349 / 93 |

The calendar sleeve checks also match every published dated contract and gross return. The
FOMC desk source rounds each event to four decimal places in price bp before aggregating. The
check reproduces that serialization from the fill prices. The largest full-precision difference
from a FOMC receipt is 0.00000793 yield bp per trade. The book uses full price precision and the
sleeves' fixed 6.3-year ZN and 4.1-year ZF duration proxies. Its calendar holdout prices and
sessions come from the read-only `seas1_full` extract and match the frozen calendar receipts.
[FOMC historical export](../../FOMC-1/claude/study.py) · [FOMC holdout export](../../FOMC-1/holdout_fomc1.py) ·
[Calendar input layout](../../../../docs/DATA_LAYOUT.md)

OFI's completed inputs for minute `k` are available at its opening boundary. The frozen fill
proxy uses that boundary, and the exit uses the opening price ten minutes later, with the prior
completed close as fallback. The UTC fill records give the decision clock, proxy clock and price
availability. Calendar orders target 15:00, with nine EOM fills timed at the end of the earlier
bar supplying the frozen price on shortened sessions. These are bar-based execution proxies.
[Calendar price convention](../../FOMC-1/README.md#1-definitions) · [OFI timing code](../../OFI-1/claude/round2.py)

## Schedule and exposure

Calendar sizing uses inclusive session intervals built from the scheduled FOMC statement dates,
month ends and public holiday hours. It reserves USD 3,000 DV01 for a calendar trade alone or
USD 1,500 for each of two scheduled overlaps. A scheduled hold remains in the size calculation
when its recorded historical price is missing. There were 327 filled calendar trades, 110 at
half size. The historical `active` flags serve as a comparison check for the trade ledger.
The reconstruction uses recurring CME holiday rules and the documented FOMC revisions below.
Its historical inputs give a partial record of which exchange and meeting changes were published
on which dates. [Project session calendar](../panel_report.md#coverage-and-accounting) ·
[CME Globex trading hours](https://www.cmegroup.com/trading-hours) · [Federal Reserve meeting calendar](https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm)

| Case | Public plan | Frozen fill record | Size effect |
|---|---|---|---|
| October 2012 and Hurricane Sandy | FOMC Oct 22–25 and EOM Oct 26–31 | EOM moved back to Oct 25 when the Oct 29 early halt was dropped from the study calendar. FOMC closed at the same clock that EOM entered | Both USD 3,000 planned vs USD 1,500 ex post. The replay closes FOMC first |
| May 2018 Memorial Day | EOM May 25–31 | EOM May 28–31. The study admitted Memorial Day on a recorded 13:00 bar | Zero |
| June 2020 truncated session | EOM Jun 25–30 | EOM Jun 24–29. The Jun 30 data stopped before the afternoon | Zero |
| November 2025 CME outage | EOM Nov 24–28 | EOM Nov 21–26. The study's eligible session filter dropped Nov 28 | Zero. The trade falls after the common reused holdout |

Note (Claude, 2026-12-05, results audit m10): the EOM-1 and FOMC-1 trading days in this schedule come
from the realized bars of the frozen studies, not from an exchange calendar published in advance; the
table above lists the cases found, and a forward run must take its days from the published calendar.

Those are four holding-date differences and two sizing differences, both in development. The
frozen retrospective date shifts survive in the historical fill receipts. A point-in-time run
would need to record the corresponding order cancellation or missed exit when it happened.
[October 2012 CME notice](https://www.cmegroup.com/tools-information/lookups/advisories/clearing/Chadv12-464.html) ·
[May 2018 study audit](../../FOMC-1/gemini/REPORT.md) · [June 2020 study audit](../../EOM-1/grok/REPORT.md) ·
[November 2025 exchange incident](https://investor.cmegroup.com/static-files/31e8a1ba-74bc-4a82-8e0d-16f15506da9c#page=23)

One scheduled EOM hold, February 2020, lacks a frozen exit price. Its planned reservation causes
zero changes to other filled sizes. Two FOMC schedule revisions cause zero sizing changes. The
September 20, 2011 statement moved to September 21, and the scheduled March 18, 2020 statement
was superseded before its entry. The schedule applies each revision as of its announcement.
[EOM missing-price receipt](../../EOM-1/claude/REPORT.md) · [2011 original schedule](https://www.federalreserve.gov/newsevents/pressreleases/monetary20100528b.htm) ·
[2011 revised date](https://www.federalreserve.gov/monetarypolicy/fomcminutes20110809.htm) ·
[2020 original schedule](https://www.federalreserve.gov/newsevents/pressreleases/monetary20190517a.htm) ·
[March 15, 2020 policy announcement](https://www.federalreserve.gov/monetarypolicy/fomcpresconf20200315.htm)

Both risk checks peaked at USD 3,000 after individual changes. One checks the sum of absolute
sleeve exposure, and the other checks the sum of absolute positions by dated contract. Same-clock
closes precede opens. The frozen rules kept their entry contract in 34 holds through a change in
the reference front, so the replay carries the dated position through those changes. The synthetic
roll test exercises a real close and reopen in different contracts. The sleeve-order convention
charges each fill. The netted convention charges the residual order for simultaneous changes in
the same dated ZN contract and allocates its cost to fills in the residual direction by size. It
reduced physical orders from 3,950 to 3,920 in the on-time replay. It saved USD 394 in development
and added USD 48 in validation and USD 16 in the reused holdout, where aggregation at the larger
order size cost more than the offsets saved.

## OFI delay

The replay independently recovers the historical kept OFI-1b trades from the priced calendar
holding intervals and shared coverage. Each retained signal keeps its original information and
direction, arrives one minute later, enters at the shifted opening boundary and holds ten
minutes. The replay checks the shifted prices and conflicts and charges the actual orders.

| Sample | Original kept | Repriced fills | Unpriced | Calendar conflicts after shift | Change in book USD per session |
|---|---:|---:|---:|---:|---:|
| Development | 997 | 992 | 5 | 0 | −48.13 |
| Validation | 385 | 384 | 1 | 0 | −24.35 |
| Reused holdout | 266 | 265 | 1 | 0 | −85.70 |

## Marked risk and historical comparison

The mark is **15:00 New York, using the close of the 14:59 one-minute bar** in the held contract.
If that bar is missing, the ledger carries the last price already observed for the position and
flags it. Each of the four replays carried 24 sleeve marks across the full calendar, with 23 in
the comparison windows. Fill cost enters on the first cutoff at or after execution. Any price
change after the 15:00 mark, including a remaining OFI exit leg, goes to the next session cutoff.

The displayed statistics use 2,142 development sessions, 871 validation sessions and 643 reused
holdout sessions, matching the original common grids. Between two shared cutoffs the next shared
observation picks up the intervening P&L. The replay includes five EOM exits on shortened days
that the historical overlap grid omitted from its statistics. These are December 2010 and
November 2013, 2014, 2019 and 2024. That coverage difference, the October 2012 sizes and the
FOMC receipt precision explain why the revised exit-booked means also change. The validation
overlap ends June 30, 2022. The reused overlap runs from January 2023 through July 2025.
[Historical panel coverage](../panel_report.md#coverage-and-accounting) · [Declared sleeve windows](../../../../configs/holdouts.toml)

| Sample | Book and timing | Net USD/session | Daily SD USD | Annual Sharpe | Max drawdown USD |
|---|---|---:|---:|---:|---:|
| Development | Historical exit, on time | 597 | 7,238 | 1.31 | 106,188 |
| | Revised exit, on time | 645 | 7,410 | 1.38 | 106,188 |
| | 15:00 marks, on time | 645 | 7,087 | 1.44 | 104,868 |
| | Historical exit, average delay shift | 543 | 7,241 | 1.19 | 130,917 |
| | Revised exit, trade-level delay | 597 | 7,394 | 1.28 | 108,729 |
| | 15:00 marks, trade-level delay | 597 | 7,070 | 1.34 | 108,729 |
| Validation | Historical exit, on time | 455 | 6,891 | 1.05 | 192,279 |
| | Revised exit, on time | 447 | 6,896 | 1.03 | 192,279 |
| | 15:00 marks, on time | 447 | 6,707 | 1.06 | 202,067 |
| | Historical exit, average delay shift | 473 | 6,890 | 1.09 | 188,510 |
| | Revised exit, trade-level delay | 423 | 6,891 | 0.97 | 191,476 |
| | 15:00 marks, trade-level delay | 423 | 6,702 | 1.00 | 199,200 |
| Reused holdout | Historical exit, on time | 778 | 8,781 | 1.41 | 122,303 |
| | Revised exit, on time | 806 | 8,805 | 1.45 | 104,326 |
| | 15:00 marks, on time | 806 | 8,970 | 1.43 | 112,712 |
| | Historical exit, average delay shift | 700 | 8,791 | 1.26 | 132,039 |
| | Revised exit, trade-level delay | 720 | 8,729 | 1.31 | 118,254 |
| | 15:00 marks, trade-level delay | 720 | 8,896 | 1.28 | 126,113 |

All rows above use sleeve orders. Volatility is the sample standard deviation. Annualized Sharpe
uses √252 and drawdown is the largest peak-to-trough decline in cumulative net USD, starting
at zero. The historical means and Sharpes are from `book.json`. The extra historical statistics
come from reconstructing the same sleeve series with `book.py`. [Historical calculation](../claude/book.py)

| Sample | Netted 15:00 book | Net USD/session | Daily SD USD | Annual Sharpe | Max drawdown USD |
|---|---|---:|---:|---:|---:|
| Development | On time | 644.88 | 7,087 | 1.44 | 104,868 |
| | Delayed | 596.75 | 7,070 | 1.34 | 108,729 |
| Validation | On time | 447.39 | 6,707 | 1.06 | 202,067 |
| | Delayed | 423.04 | 6,702 | 1.00 | 199,200 |
| Reused holdout | On time | 805.75 | 8,970 | 1.43 | 112,712 |
| | Delayed | 720.05 | 8,896 | 1.28 | 126,113 |

The daily sleeve correlations below are desk-net and on time. The aggregate JSON gives both
timings and cost conventions, including the per-sleeve risk statistics. [Replay aggregates](replay.json)

| Sample | Accounting | FOMC / EOM | FOMC / OFI | EOM / OFI |
|---|---|---:|---:|---:|
| Development | Historical exit | 0.006 | −0.002 | −0.005 |
| | Revised exit | 0.005 | −0.002 | −0.006 |
| | 15:00 marks | 0.032 | −0.002 | −0.006 |
| Validation | Historical exit | 0.048 | −0.001 | −0.001 |
| | Revised exit | 0.048 | −0.001 | 0.000 |
| | 15:00 marks | 0.032 | −0.001 | −0.001 |
| Reused holdout | Historical exit | −0.002 | −0.002 | −0.001 |
| | Revised exit | −0.002 | −0.002 | −0.003 |
| | 15:00 marks | 0.052 | −0.002 | −0.002 |

## Reconciliation

For every trade, the mark increments and the entry and exit legs sum to the independently
calculated exit-booked gross within 1e−9 yield bp. The largest error observed was 2.43e−15 bp.
Netted fill allocations also sum to the actual order charges. For the on-time sleeve-order book,
the following are both the marked and the exit-booked cumulative totals.

| Entry window | Gross USD | Cost USD | Net USD |
|---|---:|---:|---:|
| Development | 1,522,416.84 | 141,475.56 | 1,380,941.28 |
| Validation | 444,651.29 | 54,925.20 | 389,726.09 |
| Reused holdout | 556,805.81 | 38,694.84 | 518,110.97 |

Cumulative gross, cost and net also reconcile for the other three variants. A completed trade is
attributed to its entry window. Daily marks and cash flows keep the windows of their own cutoff
dates. The date and cohort totals agree here, and the synthetic boundary test verifies the split
when a trade crosses windows. [Reconciliation aggregates](replay.json)

In plain language, a three-day Treasury trade can gain on Monday and lose some of it on Tuesday,
even if it closes on Wednesday. Booking everything on Wednesday hides that path. The marked
validation book fluctuated a little less day to day, and its worst peak-to-trough decline was
about USD 10,000 larger. Waiting an extra minute for OFI cost money in all three windows. The
result supports measuring COMBO-1 under a frozen forward protocol. [Forward draft](FORWARD_draft.md)

## Reproduction

With `USTALPHA_DATA_DIR` pointing to the read-only study bundle, run
`uv run --locked python scripts/build_combo1_replay.py`. Add `--verify-only` to stop at the
standalone checks. The full run writes the standalone fills, cap fills, physical orders, mark
legs and daily series under the worktree's ignored `data/combo1/` directory. The trial ledger
records the native standalone checks, historical reference reconstructions and four cap replay
variants under `codex-r1-20261204`. [Builder](../../../../scripts/build_combo1_replay.py) ·
[Synthetic tests](../../../../tests/combo/test_replay.py) · [Trial ledger](../trials.jsonl)
