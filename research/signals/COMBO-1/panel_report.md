# COMBO-1 daily P&L panel

The panel contains 4,391 Treasury Globex session dates from 2010 through 2026 and 30,737
session-rule rows. FOMC-1 H1, EOM-1, AUC-1 and GK-112C have complete gross and desk-net fields on
15,587 rows across their available windows. FOMC-1 H1 and EOM-1 have daily holdout P&L. The
two-rule equal-risk comparison earned **+0.0762 yield bp per session, about +USD 228 per session
per USD 3k DV01 unit, with annualized Sharpe 0.86** on their shared holdout. OFI-1b daily P&L is
unavailable, so the five-survivor combination remains unmeasured.

## Decision rules and sources

Window dates are inclusive. The June 2010 development windows start on June 7 by declaration.
Validation starts on January 1, 2019 except for GK-112C, which starts on January 1, 2020. The
Parquet carries the native window for each rule and date. [Registry](../registry.toml) ·
[Window declarations](../../../configs/holdouts.toml)

| Rule and status | Frozen construction | Development / validation end | Holdout window | Sources and daily coverage |
|---|---|---|---|---|
| FOMC-1 H1 · validated | Long ZN, 15:00 ET two trading days before a scheduled FOMC statement to 15:00 the day after | 2018-12-31 / 2022-12-31 | 2023-01-01 to 2026-10-31 | All three windows. [FINAL](../FOMC-1/FINAL.md), [development and validation events](../FOMC-1/claude/events_h1.csv), [holdout events](../FOMC-1/holdout_fomc1_events.csv) |
| EOM-1 · watch | Long ZN, 15:00 ET three trading days before month-end to 15:00 on the last trading day | 2018-12-31 / 2022-06-30 | 2022-07-01 to 2026-10-31 | All three windows with one missing month. [FINAL](../EOM-1/FINAL.md), [development and validation events](../EOM-1/claude/events_zn.csv), [ZN holdout events](../EOM-1/holdout_eom1_months_ZN.csv) |
| OFI-1b · watch | Merged v01. Fade the 10-minute tick-rule signed-volume score in ZF for 10 minutes at the next minute's open when the 20-day same-clock RMS-normalized strip score has magnitude at least 3. Use at least four of ZT, ZF, ZN, ZB and UB. Decisions run 08:35–14:55 ET, with a 13:59–14:55 block on scheduled FOMC days and one position at a time | 2018-12-31 / 2022-12-31 | 2023-01-01 to 2025-07-31 | Aggregates in all three windows. [FINAL](../OFI-1/FINAL.md), [development and validation JSON](../OFI-1/claude/round2.json), [holdout JSON](../OFI-1/holdout_ofi1.json) |
| AUC-1 · watch | Short 10:00–12:59 and long 13:05–16:05 ET on qualifying 13:00 auctions, mapped 5y to ZF, 7y and 10y to ZN, 20y to ZB, and 30y to UB | 2018-12-31 / 2024-07-31 | 2024-08-01 to 2026-11-20 | Development and validation with seven degraded sessions missing. AUC-1b owns the released holdout. [FINAL](../AUC-1/FINAL.md), [AUC-1 events](../AUC-1/claude/events_p.csv), [exclusions](../AUC-1/codex/results.json), [AUC-1b holdout events](../AUC-1/holdout_auc1b_events.csv) |
| GK-112C · watch | Gemini's continuation basket in ZF, ZN, ZB and UB. Normalize first-minute moves by the trailing median absolute move over 24 prior releases per root and clip scores at ±5. Follow the sign of the mean score at magnitude at least 2. Enter at the first eligible open from 08:31:01 ET and exit with the last one-second bar that starts before 09:01:01 ET | 2019-12-31 / 2023-12-31 | 2024-01-01 to 2025-07-31 | Development and validation replay of the strongest design named in FINAL. [FINAL](../GK-112/FINAL.md), [study functions](../GK-112/gemini/study.py), [published basket counts](../GK-112/gemini/results.json) |
| SEAS-1b · rejected, reference only | UB 14:30–15:00 ET, sized by `sign(r) × min(\|z\|, 2)` from the previous 15:00 to the 14:30 move using the prior 60-observation standard deviation with at least 40 observations | 2018-12-31 / 2022-12-31 | 2023-01-01 to 2026-11-20 | Restated aggregates in all windows and holdout activity flags. [FINAL](../SEAS-1/FINAL.md), [original daily file](../SEAS-1/seas1_days.csv), [restatement](../SEAS-1/HOLDOUT.md#amendment-2026-12-03-after-the-run-verdict-unchanged), [restated JSON](../SEAS-1/holdout_seas1.json) |
| SEAS-2c · rejected, reference only | Long UB from the 18:00 ET reopen to 00:00 on qualifying sessions. Use the second contract from the front's first notice day | 2018-12-31 / 2022-12-31 | 2023-01-01 to 2026-11-20 | Aggregates in all three windows. [FINAL](../SEAS-2/FINAL.md), [development and validation table](../SEAS-2/README.md#amendment-2-2026-12-03-seas-2c-the-evening-long-in-the-ultra-bond-one-holdout-run), [holdout JSON](../SEAS-2/holdout_seas2c.json) |

The final studies also report these alternatives.

- FOMC-1 reports H2, the statement versus press-conference regime, and the H1 refinement gated by the trailing ZT trend. [FINAL](../FOMC-1/FINAL.md)
- EOM-1 reports the merged ZF three-day refinement and the ZF five-day and ZB three-day proposals. [FINAL](../EOM-1/FINAL.md)
- OFI-1 reports H1 continuation, OFI-1F using aggressor flow, the B13 settlement-window exclusion and the one-minute delay. [FINAL](../OFI-1/FINAL.md) · [Holdout plan](../OFI-1/HOLDOUT.md)
- AUC-1 reports AUC-1b on UB with its shorter post-auction hold and the other UB proposals for 10y reopenings, 10y/20y/30y auctions and 10y/30y auctions. [FINAL](../AUC-1/FINAL.md)
- GK-112 reports its original ZN reversal and the three-minute continuation proposals in ZN at thresholds 1 and 2 and in UB at threshold 2. [FINAL](../GK-112/FINAL.md)
- SEAS-1 reports H1 in ZN, the unsized UB pick that skips FOMC, a one-minute-later signal, two sub-window variants, SEAS-1c in TN and the UB midday placebo. [FINAL](../SEAS-1/FINAL.md)
- SEAS-2 reports H1's hour book, H2's overnight reversal, the conditional ZN reopen-hour rule, ZB 18:00–00:00 and UB 18:30–00:30. [FINAL](../SEAS-2/FINAL.md)

## Coverage and accounting

- The common calendar uses weekdays with a Treasury Globex session, omitting full closures and keeping shortened sessions. The label follows the project's CME session-date convention, including the Sunday-evening open on Monday's session and the local date for shortened holiday sessions. It covers January 4, 2010 to December 31, 2026. June 8, 2010 is the first extract session. [CME trading hours](https://www.cmegroup.com/trading-hours) · [Historical CME bond calendar](https://github.com/rsheftel/pandas_market_calendars/blob/master/pandas_market_calendars/calendars/cme.py#L1905-L2066) · [2018 rates closure](https://www.cmegroup.com/notices/ser/2018/12/SER-8289.pdf) · [2025 shortened rates session](https://investor.cmegroup.com/news-releases/news-release-details/cme-group-announces-trading-hours-us-national-day-mourning-honor)
- The panel books realized P&L on the exit date and records activity on every session from entry through exit, inclusive. For FOMC-1 H1 and EOM-1, the pre-holdout endpoints follow each study's regular-session filter and the holdout endpoints come from the committed CSVs. The two multi-day series therefore have zero realized P&L on dates when risk is open and no trade closes. Their daily volatility and correlations reflect that booking convention. [FOMC-1 study calendar](../FOMC-1/claude/study.py) · [EOM-1 study calendar](../EOM-1/claude/study.py)
- Gross and desk net are signed strategy P&L in yield bp per USD 3k DV01 unit. Positive denotes a gain. FOMC-1 H1 and EOM-1 use the studies' fixed 6.3-year ZN duration proxy to convert price bps. The cost for each order comes from `order_cost_bp(3.0)`, including one entry and one exit per round trip. AUC-1 pays for both round trips. GK-112C trades and pays for all four legs at one unit each, so its gross and net sum across legs. A sized order's cost scales with its absolute weight. [FOMC-1 desk aggregates](../FOMC-1/desk_cost_decision.json) · [EOM-1 desk aggregates](../EOM-1/desk_cost_decision.json) · [AUC-1 desk aggregates](../AUC-1/desk_cost_decision.json)
- A covered session with no completed trade gets zero realized P&L. A session outside its rule's window or without source coverage gets a missing value. This preserves the June 7, 2010 opening gap. EOM-1's unpriced February 2020 hold removes four sessions from its validation denominator. AUC-1 loses four development and three validation sessions to degraded data on primary auction days. The GK-112C replay leaves 35 development release sessions unavailable after its original eligibility and warm-up checks, in addition to the June 7 opening gap. Its 461 development and 207 validation eligible events reproduce the published 128 and 63 basket trades. The GK-112C holdout is untouched. Its later `seen` period falls outside the three panel windows. [EOM-1 event file](../EOM-1/claude/events_zn.csv) · [AUC-1 exclusions](../AUC-1/codex/results.json) · [GK-112 study results](../GK-112/gemini/results.json)
- The supplied study bundle has no OFI tick-flow, SEAS-1 afternoon or SEAS-2 overnight extract. OFI-1b and SEAS-2c holdout JSONs carry aggregate statistics. The SEAS-1b daily file predates the fixed-unit cost restatement, and the restatement released aggregates. For SEAS-1b holdout activity, the restatement kept the positions, and the 958 nonzero records in the daily file account for all 958 published trades. This identifies activity on 971 sessions while leaving gross and desk-net P&L missing. The two reference rules are excluded from the combinations. [OFI-1b holdout](../OFI-1/holdout_ofi1.json) · [SEAS-1b restatement](../SEAS-1/HOLDOUT.md#amendment-2026-12-03-after-the-run-verdict-unchanged) · [SEAS-2c holdout](../SEAS-2/holdout_seas2c.json)

## P&L inventory at USD 3k DV01

Each trade count is one completed decision. One AUC-1 auction has two round trips, and one
GK-112C basket has four. P&L per day includes flats on covered sessions. `G / N` denotes gross
and desk net in that order. The panel rows use the repository's Bartlett Newey–West t-statistic
on ordered trades and ordered covered-session returns, respectively, with lag
`floor(4 × (n / 100)^(2/9))`. The published rows use the source study's sample and reported
statistics. A dash denotes an unavailable metric.

| Rule | Window | Input | Sessions | Trades | Mean bp/trade G / N | Mean bp/day G / N | NW t trade G / N | NW t day G / N |
|---|---|---|---:|---:|---:|---:|---:|---:|
| FOMC-1 H1 | Development | Event CSV | 2,212 | 69 | 1.7981 / 1.7438 | 0.0561 / 0.0544 | 1.18 / 1.14 | 1.37 / 1.33 |
| FOMC-1 H1 | Validation | Event CSV | 1,034 | 31 | 1.9905 / 1.9361 | 0.0597 / 0.0580 | 1.13 / 1.10 | 1.12 / 1.09 |
| FOMC-1 H1 | Holdout | Event CSV | 991 | 31 | 3.6240 / 3.5696 | 0.1134 / 0.1117 | 1.31 / 1.29 | 1.53 / 1.51 |
| EOM-1 | Development | Event CSV | 2,212 | 103 | 2.9823 / 2.9280 | 0.1389 / 0.1363 | 4.52 / 4.44 | 3.86 / 3.79 |
| EOM-1 | Validation | Event CSV | 900 | 41 | 2.7370 / 2.6826 | 0.1247 / 0.1222 | 2.06 / 2.02 | 1.94 / 1.90 |
| EOM-1 | Holdout | Event CSV | 1,121 | 52 | 1.2017 / 1.1474 | 0.0557 / 0.0532 | 1.12 / 1.07 | 1.08 / 1.03 |
| OFI-1b | Development | Published aggregate | 2,142 | 1,438 | 0.1224 / 0.0827 | 0.0822 / 0.0556 | — / — | — / 4.01 |
| OFI-1b | Validation | Published aggregate | 1,001 | 588 | 0.0614 / 0.0217 | 0.0361 / 0.0128 | — / — | — / 0.54 |
| OFI-1b | Holdout | Published aggregate | 643 | 349 | 0.0966 / 0.0570 | 0.0524 / 0.0309 | — / — | — / 0.84 |
| AUC-1 | Development | Event CSV | 2,208 | 386 | 0.4411 / 0.3428 | 0.0771 / 0.0599 | 3.02 / 2.34 | 3.08 / 2.40 |
| AUC-1 | Validation | Event CSV | 1,440 | 317 | 0.2990 / 0.2070 | 0.0658 / 0.0456 | 1.62 / 1.12 | 1.86 / 1.29 |
| AUC-1 | Holdout | AUC-1b only | — | — | — / — | — / — | — / — | — / — |
| GK-112C | Development | Study replay | 2,435 | 128 | 1.6281 / 1.4571 | 0.0856 / 0.0766 | 2.85 / 2.55 | 2.48 / 2.23 |
| GK-112C | Validation | Study replay | 1,034 | 63 | 0.9278 / 0.7568 | 0.0565 / 0.0461 | 0.59 / 0.48 | 0.59 / 0.48 |
| GK-112C | Holdout | Unopened | — | — | — / — | — / — | — / — | — / — |
| SEAS-1b | Development | Restated aggregate | 2,101 | — | — / — | — / 0.0687 | — / — | — / 3.37 |
| SEAS-1b | Validation | Restated aggregate | 1,001 | — | — / — | — / 0.0484 | — / — | — / 1.15 |
| SEAS-1b | Holdout | Restated aggregate | 971 | 958 | — / −0.0344 | — / −0.0339 | — / — | — / −1.62 |
| SEAS-2c | Development | Published aggregate | 1,237 | — | — / — | 0.1180 / 0.0880 | — / — | — / 3.50 |
| SEAS-2c | Validation | Published aggregate | 981 | — | — / — | 0.1660 / 0.1190 | — / — | — / 1.70 |
| SEAS-2c | Holdout | Published aggregate | 964 | 957 | −0.0031 / −0.0506 | −0.0031 / −0.0503 | — / — | −0.07 / −1.08 |

OFI-1b gross per day comes from gross per trade times trades divided by study sessions.
SEAS-1b and SEAS-2c holdout per-trade figures use published daily means times sessions divided
by trades. The FOMC-1 H1, EOM-1 and AUC-1 trade means reconcile to their committed decision-size
summaries in every available window. Only GK-112C development and validation required a replay.
Its validation had already been seen at rule selection. [GK-112 final decision](../GK-112/FINAL.md)

## Daily desk-net correlations and activity overlap

Pearson correlations pool the native windows and use dates with P&L recorded for both rules in
each pair. The all-session matrix includes covered flats. The active-session matrix requires
both exposures to be active for some part of the session, at any clock time. A dash marks
unavailable pairs or constant P&L. For example, EOM-1 has zero realized P&L on its 232 jointly
active sessions with AUC-1. The largest measured off-diagonal all-session correlation is 0.0401
for FOMC-1 H1 and EOM-1, which is 0.3397 on their 151 jointly active sessions.

### All shared sessions

| Rule | FOMC-1 H1 | EOM-1 | OFI-1b | AUC-1 | GK-112C | SEAS-1b | SEAS-2c |
|---|---:|---:|---:|---:|---:|---:|---:|
| FOMC-1 H1 | 1.0000 | 0.0401 | — | 0.0227 | −0.0013 | — | — |
| EOM-1 | 0.0401 | 1.0000 | — | −0.0029 | 0.0020 | — | — |
| OFI-1b | — | — | — | — | — | — | — |
| AUC-1 | 0.0227 | −0.0029 | — | 1.0000 | −0.0005 | — | — |
| GK-112C | −0.0013 | 0.0020 | — | −0.0005 | 1.0000 | — | — |
| SEAS-1b | — | — | — | — | — | — | — |
| SEAS-2c | — | — | — | — | — | — | — |

### Both rules active

| Rule | FOMC-1 H1 | EOM-1 | OFI-1b | AUC-1 | GK-112C | SEAS-1b | SEAS-2c |
|---|---:|---:|---:|---:|---:|---:|---:|
| FOMC-1 H1 | 1.0000 | 0.3397 | — | 0.1395 | −0.0024 | — | — |
| EOM-1 | 0.3397 | 1.0000 | — | — | 0.1575 | — | — |
| OFI-1b | — | — | — | — | — | — | — |
| AUC-1 | 0.1395 | — | — | 1.0000 | 0.0091 | — | — |
| GK-112C | −0.0024 | 0.1575 | — | 0.0091 | 1.0000 | — | — |
| SEAS-1b | — | — | — | — | — | — | — |
| SEAS-2c | — | — | — | — | — | — | — |

### Same-session activity

Cells give sessions active in both rules divided by sessions with known activity in both rules.
The diagonal gives each rule's own activity rate. SEAS-1b contributes its holdout flags.

| Rule | FOMC-1 H1 | EOM-1 | OFI-1b | AUC-1 | GK-112C | SEAS-1b | SEAS-2c |
|---|---:|---:|---:|---:|---:|---:|---:|
| FOMC-1 H1 | 525/4,237 (12.39%) | 151/4,233 (3.57%) | — | 80/3,648 (2.19%) | 11/3,469 (0.32%) | 124/956 (12.97%) | — |
| EOM-1 | 151/4,233 (3.57%) | 799/4,233 (18.88%) | — | 232/3,645 (6.36%) | 6/3,465 (0.17%) | 179/956 (18.72%) | — |
| OFI-1b | — | — | — | — | — | — | — |
| AUC-1 | 80/3,648 (2.19%) | 232/3,645 (6.36%) | — | 703/3,648 (19.27%) | 35/3,464 (1.01%) | 94/395 (23.80%) | — |
| GK-112C | 11/3,469 (0.32%) | 6/3,465 (0.17%) | — | 35/3,464 (1.01%) | 191/3,469 (5.51%) | 12/249 (4.82%) | — |
| SEAS-1b | 124/956 (12.97%) | 179/956 (18.72%) | — | 94/395 (23.80%) | 12/249 (4.82%) | 958/971 (98.66%) | — |
| SEAS-2c | — | — | — | — | — | — | — |

## Naive equal-risk combinations

For each fixed set of rules, estimate each sleeve's sample standard deviation of daily desk-net
yield bp on dates observed in every constituent's development window. Flats enter the estimate.
Use the inverse of that volatility and normalize the weights to sum to one, so each sleeve has
the same volatility after scaling in development. Freeze the weights before the first validation
date. Each reported date has observations for every constituent in the named window. The
common development sample for both sets ends in 2018, before GK-112C's native development ends.

| Rule | Four-rule development daily vol (bp) | Four-rule weight | Two-rule development daily vol (bp) | Two-rule weight |
|---|---:|---:|---:|---:|
| FOMC-1 H1 | 1.9439 | 20.33% | 1.9280 | 47.25% |
| EOM-1 | 1.6853 | 23.45% | 1.7271 | 52.75% |
| AUC-1 | 1.1934 | 33.12% | — | — |
| GK-112C | 1.7110 | 23.10% | — | — |

Annualized desk-net Sharpe multiplies mean divided by sample volatility by `sqrt(252)`.
USD/day multiplies the weighted desk-net yield bp/day by USD 3,000 per bp. Weighting scales
the already costed unit series linearly.

| Fixed set | Window | Shared dates | Sessions | Gross bp/day | Desk-net bp/day | Desk-net Sharpe | Desk-net USD/day |
|---|---|---|---:|---:|---:|---:|---:|
| Four rules with development and validation P&L | Development | 2010-06-08 to 2018-12-31 | 2,176 | +0.0827 | +0.0741 | 1.48 | +222 |
| Four rules with development and validation P&L | Validation | 2020-01-02 to 2022-06-30 | 642 | +0.0511 | +0.0410 | 0.73 | +123 |
| Four rules with development and validation P&L | Holdout | Unavailable | 0 | — | — | — | — |
| FOMC-1 H1 and EOM-1 | Development | 2010-06-08 to 2018-12-31 | 2,212 | +0.0998 | +0.0976 | 1.19 | +293 |
| FOMC-1 H1 and EOM-1 | Validation | 2019-01-02 to 2022-06-30 | 900 | +0.0973 | +0.0953 | 1.14 | +286 |
| FOMC-1 H1 and EOM-1 | Holdout | 2023-01-03 to 2026-10-30 | 991 | +0.0783 | +0.0762 | 0.86 | +228 |

The two-rule comparison uses the set with published holdout ledgers. Its measured risk is the
volatility of the exit-booked series, and the component holdouts had already been published.
