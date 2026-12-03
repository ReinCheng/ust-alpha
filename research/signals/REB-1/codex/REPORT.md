# REB-1 · Front-running 60/40 rebalancing in Treasury futures

## Round 2

**Verdict `reject`.** The development pick was **UB, one session, blended weight above its
frozen median in absolute value**. It earned **+0.071 bp/day (USD +214/day)** at the desk cost,
with a Newey–West t of **1.17** against the 2.0 gate. Validation earned **−0.033 bp/day
(USD −99/day)**, so it also failed the positive-mean gate. The holdout was left untouched.
All results below use USD 3k DV01 per order. [Round-two rules](../review_r1.md) ·
[Declaration](round2_declared.json) · [Full trial results](round2.json)

| Pick window | Priced days | Trades | Rolled days | Desk-net bp/day (NW t) | Stress net bp/day (NW t) |
|---|---:|---:|---:|---:|---:|
| Development | 2,201 | 590 | 31 | +0.071 (1.17) | +0.060 (0.99) |
| Validation | 1,087 | 355 | 17 | −0.033 (−0.28) | −0.043 (−0.37) |

All ten cells qualified for development ranking. The pick's one-sided p was 0.120 and its
Holm-adjusted p was 1.000. The deflated Sharpe probability was 0.780 across the ten and 0.498
across both rounds. The latter uses the archived H1 and all ten original secondary desk-net
trials, for 21 trials altogether. The probabilities use daily Sharpe dispersion and the
return distribution's skew and kurtosis. They use nominal trial counts for rules with shared
signals and market exposures. [Deflated Sharpe method](https://doi.org/10.3905/jpm.2014.40.5.094)

### Round-one H1 under convention C1

| Window | Priced days, original / C1 | Original desk-net bp/day (NW t) | C1 desk-net bp/day (NW t) | Original stress bp/day (NW t) | C1 stress bp/day (NW t) | C1 rolled days |
|---|---:|---:|---:|---:|---:|---:|
| Development | 2,194 / 2,200 | +0.071 (0.70) | +0.069 (0.67) | +0.036 (0.35) | +0.034 (0.33) | 34 |
| Validation | 1,067 / 1,087 | +0.028 (0.17) | +0.005 (0.03) | −0.009 (−0.06) | −0.033 (−0.20) | 17 |

The original H1 reproduced in both windows. For C1 I used the contract active on the exit
session at both 15:00 endpoints, applied the side held from the preceding decision, and
booked both roll orders at the switch. The extract lacked an old-contract closing mark for
5 development exits and 17 validation exits. Those exits were modeled using the new
contract's mark as a price proxy for stress. C1 P&L on a switch is a marking convention,
and those modeled exits leave executable roll P&L uncertain. Three development intervals
and zero validation intervals remained unpriced. C1 leaves the validation estimate near zero.
The review's −0.055 bp/day validation estimate remains unreconciled. [Archived results](results.json) ·
[C1 review](../review_r1.md)

### Declared cells

Each root used the same five rules. The table reports daily desk net in bp with Newey–West t
in parentheses. The validation results for all cells were computed after fixing the development
pick. The UB Threshold-only rule had the highest validation mean, +0.172 bp/day, with a
development t of 0.87.

| Rule | ZB development | ZB validation | UB development | UB validation |
|---|---:|---:|---:|---:|
| Threshold, one session | +0.086 (0.92) | +0.074 (0.50) | +0.077 (0.87) | +0.172 (1.10) |
| Blend above median, one session | +0.055 (0.89) | −0.061 (−0.58) | **+0.071 (1.17)** | **−0.033 (−0.28)** |
| Threshold above median, one session | +0.038 (0.69) | −0.015 (−0.14) | +0.052 (0.96) | +0.030 (0.26) |
| Threshold, two sessions | +0.042 (0.48) | +0.024 (0.16) | +0.048 (0.56) | +0.092 (0.55) |
| Threshold, one session, skip scheduled releases | +0.044 (0.56) | +0.036 (0.27) | +0.034 (0.45) | +0.105 (0.76) |

The median rules stayed flat through the first 252 scheduled development decisions, through
May 26, 2011. Each cutoff used 246 finite weights and was frozen for all later decisions.
Daily returns include priced flat days. A trade is a filled inventory change. Flips and rolls
each count as one change and two orders. Two-session holds use consecutive nonoverlapping
blocks and carry the actual side through the midpoint. The event filter screened scheduled
FOMC statements and the local 08:30 BLS releases during each holding interval. I treated the
archived schedules as known at the preceding decision. Each event-filtered rule carried
exposure through one blocked validation interval when a close could not fill.
[FOMC calendar source](https://www.frbsf.org/research-and-insights/data-and-indicators/us-monetary-policy-event-study-database/) ·
[Local BLS calendar](../../../../configs/events/us_bls_0830_2009_2026.csv)

The run checks the 14:58 snapshot boundary, same-contract switch marks, order counts, missing
bridge prices, event endpoints and two-session scheduling. It also tests both the original
weight construction and the frozen magnitude filter by perturbing and truncating future
inputs at 12 cutoffs each. Reproduce from the repository root with
`UV_OFFLINE=1 uv run --locked --no-sync .venv/bin/python research/signals/REB-1/codex/round2.py`
and the restricted REB-1 extract selected through `USTALPHA_DATA_DIR`. [Runner](round2.py)

## Round 1

**Verdict `reject`.** H1 earned **+0.071 bp per day after desk costs** in development ($214 per
day at USD 3k DV01 per order), with a Newey–West t of **0.70** against the registered minimum of
2.0. Validation earned +0.028 bp per day ($84), with t = 0.17. Its mean falls to −0.001 bp without
the best day. Both windows fall inside the source paper’s sample. Gate 1 failed and the holdout
remained closed. [REB-1 registration and Amendment 1](../README.md)

## H1 · ZN from 15:00 to the next session’s 15:00

| Window | Priced days | Gross bp/day (t) | Desk-net bp/day (t) | Desk-net USD/day | Stress bp/day (t) | Desk-net annual Sharpe | Desk-net hit rate | Changes/year |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Development, 2010-06-07–2018-12-31 | 2,194 | +0.082 (0.80) | **+0.071 (0.70)** | +214 | +0.036 (0.35) | +0.239 | 49.5% | 55.9 |
| Validation, 2019-01-01–2023-03-17 | 1,067 | +0.040 (0.24) | **+0.028 (0.17)** | +84 | −0.009 (−0.06) | +0.077 | 49.3% | 59.8 |

There were 2,203 and 1,087 scheduled intervals, including 47 and 17 priced flat days. Development
had 489 position changes and 898 orders. Validation had 258 changes and 480 orders. A flip or
roll is one position change and two orders. The hit rate is the share of priced days with strictly
positive net P&L. Activity and Sharpe use 252 sessions per year. Inference uses the registered
Bartlett Newey–West lag rule on the available chronological daily series (lags 7 and 6).

### Concentration

Dates identify interval starts. Each mean excludes the day immediately to its left. The final
column gives the t range across all single-day deletions, with the lag rule reapplied.

| Window and P&L | Best day, bp | Mean without best | Worst day, bp | Mean without worst | Leave-one-out t |
|---|---|---:|---|---:|---:|
| Development gross | 2016-06-23, +19.152 | +0.074 | 2010-12-06, −24.739 | +0.094 | 0.72 to 0.92 |
| Development desk net | 2016-06-23, +19.124 | +0.063 | 2010-12-06, −24.739 | +0.083 | 0.61 to 0.81 |
| Development stress | 2016-06-23, +19.043 | +0.027 | 2010-12-06, −24.739 | +0.047 | 0.27 to 0.47 |
| Validation gross | 2022-11-09, +31.018 | +0.011 | 2023-03-09, −23.359 | +0.062 | 0.07 to 0.37 |
| Validation desk net | 2022-11-09, +31.018 | −0.001 | 2023-03-09, −23.386 | +0.050 | −0.01 to 0.30 |
| Validation stress | 2022-11-09, +31.018 | −0.038 | 2023-03-09, −23.488 | +0.013 | −0.24 to 0.08 |

### By year

| Window | Year | Priced days | Gross bp/day | Desk-net bp/day | Stress bp/day | Desk-net t |
|---|---:|---:|---:|---:|---:|---:|
| Development | 2010 | 148 | +0.118 | +0.109 | +0.080 | +0.25 |
| Development | 2011 | 258 | +0.476 | +0.462 | +0.415 | +1.19 |
| Development | 2012 | 258 | +0.164 | +0.154 | +0.124 | +0.51 |
| Development | 2013 | 251 | −0.129 | −0.139 | −0.173 | −0.47 |
| Development | 2014 | 252 | +0.295 | +0.286 | +0.257 | +1.12 |
| Development | 2015 | 258 | +0.342 | +0.329 | +0.288 | +1.05 |
| Development | 2016 | 257 | −0.264 | −0.276 | −0.312 | −0.99 |
| Development | 2017 | 256 | +0.089 | +0.079 | +0.048 | +0.37 |
| Development | 2018 | 256 | −0.340 | −0.351 | −0.388 | −1.54 |
| Validation | 2019 | 252 | +0.214 | +0.204 | +0.173 | +0.73 |
| Validation | 2020 | 255 | +0.250 | +0.236 | +0.197 | +0.89 |
| Validation | 2021 | 255 | −0.300 | −0.309 | −0.335 | −1.30 |
| Validation | 2022 | 253 | +0.042 | +0.027 | −0.022 | +0.05 |
| Validation | 2023 | 52 | −0.177 | −0.190 | −0.237 | −0.15 |

### Registered kill criteria

| Criterion | Verdict | Observation |
|---|---|---|
| 1. Development mean positive and t ≥ 2.0 | **Triggered** | Mean +0.071 bp and t = 0.70. Dropping the worst day only raises t to 0.81. |
| 2. Validation mean positive | Passed | Mean +0.028 bp. Dropping the best day makes it slightly negative. |
| 3. Report development stress | Positive | +0.036 bp per day. The stress row is informational. |
| 4. One-time holdout after gates 1 and 2 | Ineligible | Gate 1 failed. |

## Method and implementation choices

- I started the 26 Threshold books and the Calendar book at 60/40. The books use futures price
  returns without a cash leg. Each threshold book resets after its equity weight moves strictly
  beyond its own band. The Calendar book resets at month-end. In both cases the signal measures
  drift before the reset. At 14:59 New York, I previewed the drift with the 14:58 bar close (or the
  latest earlier close) against yesterday’s 15:00 mark, both in today’s selected contract. After
  the decision, the finalized 15:00 return updates the simulated books for the next session. The
  first-session reversal uses the decision-time Calendar gap from four sessions back. H1 uses
  the brief and §1.5’s `−sign(w)`. When equities are overweight, the anticipated rebalancing flow
  buys Treasuries and H1 goes long.
- I used the CME dates in the session inventory as the scheduled business-day proxy, including
  abbreviated sessions. I included the registered start and the known 2014-10-03 outage as scheduled
  dates and completed March 2023’s calendar with scheduled weekdays. The clipped extract therefore
  never promotes March 17 to month-end. The Calendar state continues through 2018-12-31, while each
  evaluated portfolio starts flat and liquidates at its window’s final mark. The final mark is an
  exit only. By-year lines use the year of the interval start.
- ES uses Amendment 1’s previous-day volume leader. Rates use the extract’s prior-volume front
  and switch to its second from the front’s first notice day, using dated definitions and the
  business day before the delivery month. A new contract must have its own prior-session mark to
  contribute a return. If either leg lacks a matched return, the books carry their weights for
  that increment, with the scheduled calendar reset still applied. An unavailable combined weight
  requests a flat H1 position. All P&L uses one dated contract per interval. [Extract builder](../../../../scripts/study_extract_reb1.py)
- The 15:00 open is the valuation mark, with the last earlier close as fallback. A fallback from a
  bar earlier than 14:59 can value inventory and cannot price an order released after the decision.
  On those sessions I carried outstanding positions until an executable mark. When the extract
  stopped carrying the old contract on a roll, I modeled a closing order where the new contract
  had an executable mark and flagged the old exit as unobserved. I excluded unpriced intervals from
  return statistics and retained separately the count of orders assigned to them. This lets the
  replay resume after the roll and makes reported P&L conditional on observed marks.
- I divided price bp by the project’s fixed durations (ZN 6.3, ZF 4.1, TN 8.4, ZB 13.5, UB 18.5)
  to approximate yield-equivalent P&L bp, with gains positive. USD is the resulting bp times the
  fixed USD 3k DV01. Each open or close pays its own desk order. The close is charged to the interval
  just held. The independent stress charges half of one dated tick plus half of USD 2.50 per contract
  on each side, scaled to bp at that side’s mark. [Project duration convention](../../EOM-1/README.md)
- Three hand fixtures check decision and fill clocks, book resets and reversal direction, and the
  order ledger through a flip and same-sign roll. The daily feature check corrupts and truncates
  inputs after 12 decision cutoffs. Five separate raw-minute replays changed every later ES and ZN
  OHLC field, 33,863,452 field changes across the five cuts. All earlier signal values, registered
  targets, and H1 filled directions through the cutoff were identical.

## Development-only secondary family

The 08:20 test retains the originating 14:58 signal and enters at 08:20 on the following session,
then exits at the registered 15:00 mark of that session. It pays both sides of the intraday trade.
The four tenor tests change the traded root and keep the ES–ZN inputs fixed. TN starts at its
2016-01-12 launch. The expanding-median condition uses only preceding weights and requires strict
exceedance. The outside-last-five condition retains the first-session Calendar reversal.

| Cell | Priced days | Gross bp/day | Desk-net bp/day | NW t | One-sided p | Holm p | Leave-one-out net t |
|---|---:|---:|---:|---:|---:|---:|---:|
| Threshold only | 2,194 | +0.106 | +0.098 | +0.96 | 0.168 | 1.000 | 0.88 to 1.09 |
| Calendar only | 2,195 | +0.018 | +0.012 | +0.21 | 0.418 | 1.000 | 0.08 to 0.34 |
| Next session 08:20 entry | 2,202 | +0.161 | +0.107 | +1.33 | 0.091 | 0.915 | 1.23 to 1.49 |
| ZF | 2,188 | +0.032 | +0.024 | +0.26 | 0.397 | 1.000 | 0.17 to 0.37 |
| TN | 761 | −0.122 | −0.130 | −0.91 | 0.818 | 1.000 | −1.06 to −0.74 |
| ZB | 2,194 | +0.102 | +0.096 | +1.02 | 0.154 | 1.000 | 0.93 to 1.14 |
| UB | 2,194 | +0.106 | +0.096 | +1.05 | 0.147 | 1.000 | 0.95 to 1.18 |
| Absolute weight above its prior expanding median | 2,195 | +0.092 | +0.082 | +1.15 | 0.125 | 1.000 | 1.05 to 1.27 |
| Last five signal dates only | 2,195 | +0.010 | +0.006 | +0.13 | 0.449 | 1.000 | −0.02 to 0.28 |
| Outside last five signal dates | 2,200 | +0.072 | +0.062 | +0.73 | 0.233 | 1.000 | 0.63 to 0.87 |

No secondary survives Holm using the one-sided normal tail of the Newey–West t. The development
deflated Sharpe probability is 0.272 for H1 and 0.500 for the 08:20 cell, which had the highest
nominal desk-net Sharpe (0.445 annualized). I used the cross-trial standard deviation of daily
Sharpes across H1 and all ten secondary cells. TN contributes its shorter available sample. The
trials share signals and market exposures, so the nominal trial count is an approximation for the
deflation. The full trial ledger is in `results.json`. It contains eleven decision-family trials,
zero exploratory variants, and the separate preregistered H2 gross replication. The stress and
EOM-1 diagnostics are outside the trial count. [Bailey and López de Prado, *The Deflated Sharpe Ratio*](https://doi.org/10.3905/jpm.2014.40.5.094)

## H2 and the paper

H2 marks the signed ES-minus-ZN position implied by the full continuous `w` from t to t+1, with
both legs checked for same-contract prices. It is a gross return replication. On shortened days
it uses the registered valuation fallback. Unavailable active spread pairs account for 42 and 34
unpriced intervals. A flat forecast contributes zero.

| Window | Days | Gross price bp/day (t) | ES contribution | ZN contribution | Annual mean | Annual vol | Annual Sharpe |
|---|---:|---:|---:|---:|---:|---:|---:|
| Development | 2,161 | +1.025 (1.41) | +0.728 | +0.297 | +2.58% | 5.64% | 0.46 |
| Validation | 1,053 | +0.531 (0.43) | +0.400 | +0.131 | +1.34% | 7.39% | 0.18 |

| Window | Best day, price bp | Mean without best | Worst day, price bp | Mean without worst | Leave-one-out t |
|---|---|---:|---|---:|---:|
| Development | 2018-12-24, +381.4 | +0.849 | 2011-10-26, −259.7 | +1.146 | 1.19 to 1.58 |
| Validation | 2020-03-23, +495.6 | +0.060 | 2020-03-24, −330.2 | +0.845 | 0.05 to 0.67 |

Table 7 of the March 2025 NBER paper reports a 9.92% annual excess return, 9.20% volatility and
1.08 gross Sharpe for the weighted two-leg book in 1997–2023. The REB-1 pre-registration fixes
the rule here. Our shorter windows, 2010 book initialization, intraday decision clock, roll
conventions and unavailable spread pairs can all change the result. H2’s average P&L is positive
in both windows and about 71% and 75% comes from ES. The paper’s roughly four price bp Treasury
response is a predictive regression effect per one standard deviation of the Threshold signal.
H1’s mean measures simulated P&L for a signed ZN position. [Harvey, Mazzoleni and Melone, NBER WP 33554](https://doi.org/10.3386/w33554) · [March 2025 version, Table 7](https://www.nber.org/system/files/working_papers/w33554/revisions/w33554.rev0.pdf)

## Month-end overlap with EOM-1

I rebuilt EOM-1’s amended ZN rule from the REB-1 extract. The trade buys at E−3 and exits at E,
using the last close strictly before 15:00 and a single contract selected at entry. The daily
series marks through extra abbreviated CME sessions within that span against the original entry
denominator, so the daily gross changes add up to the monthly trade return. The round-trip cost
uses EOM-1’s registered convention. The reconstructed development mean was +17.352 price bp
net per month over 103 months, matching the published development result. The REB-1 validation
span has 50 complete EOM months. [EOM-1 registration and amendments](../../EOM-1/README.md) · [EOM-1 final results](../../EOM-1/FINAL.md)

| Window | EOM exposure intervals | H1 long / short / flat | H1 desk net on EOM intervals, bp/day | Gross P&L correlation | Net P&L correlation | H1 net excluding EOM intervals (t) |
|---|---:|---:|---:|---:|---:|---:|
| Development | 317 | 204 / 111 / 2 | +0.613 | +0.069 | +0.068 | −0.019 (−0.17) |
| Validation | 154 | 101 / 53 / 0 | +0.359 | +0.167 | +0.166 | −0.020 (−0.11) |

The exposure counts use scheduled intervals. The overlap means use the 313 and 135 priced
intervals. The correlations use 2,194 and 1,067 paired days, with EOM-1 zero while flat. The net
comparison uses H1’s desk net and EOM-1’s registered net. For the removal diagnostic I dropped the
intervals held by EOM-1 from the existing H1 ledger. The excluded periods earn the last three EOM
trading days’ returns. They start at E−3, and the period that starts at E would earn the next
month’s first return. Outside those intervals, the retained gross means are −0.007 bp/day in each
window and the net leave-one-out t ranges are −0.27 to −0.05 and −0.30 to +0.03. The full-series
correlations include the many days when EOM-1 is flat and the overlapping days when H1 is short.

## Data limits and what I would change

- The rates extract starts on June 8 despite the June 7 registration. October 3, 2014 has no rates
  bars. The session list has one Sunday record (2018-08-05) outside the weekday bar panel. ES exists
  on 2018-12-05, which is outside the rates session list. ES marks are missing on six other scheduled
  dates. The ES panel omits the bridge price at all 52 adjacent contract switches. The 66 unavailable H1
  weights include these switch dates, start-up, and other mark or lag gaps. On 96 ZN sessions the last
  usable valuation mark was earlier than 14:59. [Extract source and session rules](../../../../scripts/study_extract_seas1.py) · [Data-quality register](../../../../configs/data_quality.csv)
- The old ZN contract lacks a same-contract exit mark at 21 of the 51 adjacent contract switches.
  Including other gaps, H1 has 9 unpriced development intervals and 20 in validation, with 7 and
  19 orders attributed to those intervals. The literal daily contract rule also leaves some
  old-contract exposure through first notice or later (35 development intervals, 17 validation).
  An extract-based mark or modeled roll exit cannot establish an executable, delivery-safe trade.
  For example, June 2022 ZN’s first intention was May 27 and its first notice was May 31. A
  delivery-safe entry rule needs the intention date as well as notice.
  Before any new test I would obtain overlapping old/new outright marks and quotes on both legs,
  reconcile the published session and notice schedules, and predeclare an entry contract that
  remains safe through its scheduled exit. Early-era MDP 2 bars also admit spread-leg prints, and
  sparse or shortened sessions make last trade an imperfect execution proxy. [Roll construction](../../../../src/ustalpha/data/reference.py) · [Delivery calendar conventions](../../../../.claude/skills/ust-market-microstructure/references/futures.md) · [Data-quality register](../../../../configs/data_quality.csv)

The idea is to buy Treasury futures ahead of funds that need to add bonds after stocks outperform,
and to sell when those funds are likely to do the reverse. The rule made a little money on average
in the historical sample. Daily gains and losses were much larger than the average edge, and the
average turned negative in both windows once we removed the intervals shared with the existing
month-end trade. The evidence fell short of the desk’s prespecified test.

Reproduce with `uv run --locked python research/signals/REB-1/codex/study.py` from the repo root
with `USTALPHA_DATA_DIR` pointing at the restricted REB-1 extract. [Runner](study.py) · [Results and audit details](results.json)
