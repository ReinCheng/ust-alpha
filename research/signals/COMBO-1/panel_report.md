# COMBO-1 daily P&L panel

The panel contains 30,737 rule-session rows on 4,391 Treasury Globex session dates from 2010
through 2026. It records gross and desk-net P&L on 27,327 rows. The five-survivor equal-risk mix
earned **+0.0210 yield bp per session, or +USD 63 per USD 3k DV01 unit, at annualized desk-net Sharpe
0.58** on shared validation dates. FOMC-1 H1, EOM-1 and OFI-1b earned **+0.0785 bp, or +USD 235,
at Sharpe 1.52** on their shared 2023–2025 holdout using the published component rules. AUC-1's
holdout is unavailable for the original rule, and GK-112C's holdout remains unopened.

## Decision rules and sources

Window dates are inclusive. The June 2010 development windows start on June 7 by declaration.
Validation starts on January 1, 2019 except for GK-112C, which starts on January 1, 2020. The
Parquet carries the native window for each rule and date. [Registry](../registry.toml) ·
[Window declarations](../../../configs/holdouts.toml)

| Rule and status | Frozen construction | Development / validation end | Holdout window | Sources and daily coverage |
|---|---|---|---|---|
| FOMC-1 H1 · validated | Long ZN, 15:00 ET two trading days before a scheduled FOMC statement to 15:00 the day after | 2018-12-31 / 2022-12-31 | 2023-01-01 to 2026-10-31 | All three windows. [FINAL](../FOMC-1/FINAL.md), [development and validation events](../FOMC-1/claude/events_h1.csv), [holdout events](../FOMC-1/holdout_fomc1_events.csv) |
| EOM-1 · watch | Long ZN, 15:00 ET three trading days before month-end to 15:00 on the last trading day | 2018-12-31 / 2022-06-30 | 2022-07-01 to 2026-10-31 | All three windows with one missing month. [FINAL](../EOM-1/FINAL.md), [development and validation events](../EOM-1/claude/events_zn.csv), [ZN holdout events](../EOM-1/holdout_eom1_months_ZN.csv) |
| OFI-1b · watch | Merged v01. Fade the 10-minute tick-rule signed-volume score in ZF for 10 minutes at the next minute's open when the 20-day same-clock RMS-normalized strip score has magnitude at least 3. Use at least four of ZT, ZF, ZN, ZB and UB. Decisions run 08:35–14:55 ET, with a 13:59–14:55 block on scheduled FOMC days and one position at a time | 2018-12-31 / 2022-12-31 | 2023-01-01 to 2025-07-31 | All three windows from `studies/ofi1_full`. [FINAL](../OFI-1/FINAL.md), [holdout plan](../OFI-1/HOLDOUT.md), [replay](../OFI-1/holdout_ofi1.py), [round-2 JSON](../OFI-1/claude/round2.json), [holdout JSON](../OFI-1/holdout_ofi1.json) |
| AUC-1 · watch | Short 10:00–12:59 and long 13:05–16:05 ET on qualifying 13:00 auctions, mapped 5y to ZF, 7y and 10y to ZN, 20y to ZB, and 30y to UB | 2018-12-31 / 2024-07-31 | 2024-08-01 to 2026-11-20 | Development and validation with seven degraded sessions missing. AUC-1b owns the released holdout. [FINAL](../AUC-1/FINAL.md), [AUC-1 events](../AUC-1/claude/events_p.csv), [exclusions](../AUC-1/codex/results.json), [AUC-1b holdout events](../AUC-1/holdout_auc1b_events.csv) |
| GK-112C · watch | Gemini's continuation basket in ZF, ZN, ZB and UB. Normalize first-minute moves by the trailing median absolute move over 24 prior releases per root and clip scores at ±5. Follow the sign of the mean score at magnitude at least 2. Enter at the first eligible open from 08:31:01 ET and exit with the last one-second bar that starts before 09:01:01 ET | 2019-12-31 / 2023-12-31 | 2024-01-01 to 2025-07-31 | Development and validation replay of the strongest design named in FINAL. [FINAL](../GK-112/FINAL.md), [study functions](../GK-112/gemini/study.py), [published basket counts](../GK-112/gemini/results.json) |
| SEAS-1b · rejected, reference only | UB 14:30–15:00 ET, sized by `sign(r) × min(\|z\|, 2)` from the previous 15:00 to the 14:30 move in today's contract. Use the prior 60-session standard deviation with at least 40 observations | 2018-12-31 / 2022-12-31 | 2023-01-01 to 2026-11-20 | All three windows from `studies/seas1_full`. [FINAL](../SEAS-1/FINAL.md), [restatement](../SEAS-1/HOLDOUT.md#amendment-2026-12-03-after-the-run-verdict-unchanged), [replay](../SEAS-1/holdout_seas1.py), [restated JSON](../SEAS-1/holdout_seas1.json) |
| SEAS-2c · rejected, reference only | Long UB from the 18:00 ET open to the 00:00 open or last close before it. Use the second contract from the front's first notice day | 2018-12-31 / 2022-12-31 | 2023-01-01 to 2026-11-20 | All three windows from `studies/seas2_full`. [FINAL](../SEAS-2/FINAL.md), [development and validation table](../SEAS-2/README.md#amendment-2-2026-12-03-seas-2c-the-evening-long-in-the-ultra-bond-one-holdout-run), [replay](../SEAS-2/holdout_seas2c.py), [holdout JSON](../SEAS-2/holdout_seas2c.json) |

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
- OFI-1b uses the study's regular-session grid. Validation inherits the trailing development history, and the published holdout starts a new same-clock RMS warm-up. SEAS-1b uses sessions with both a valid position and a priced return. SEAS-2c keeps every date in its qualifying full-session grid and books a flat when the published replay has no priced fill. The replay requires the exact 18:00 open and falls back to an earlier close for the midnight exit. The historical SEAS-2c table labels 1,237 and 981 as days. Those counts match priced trades, and the means and t-statistics reproduce with the full denominators of 1,926 and 991 sessions. [OFI-1b replay](../OFI-1/holdout_ofi1.py) · [SEAS-1b replay](../SEAS-1/holdout_seas1.py) · [SEAS-2c replay](../SEAS-2/holdout_seas2c.py) · [SEAS-2c historical table](../SEAS-2/README.md#amendment-2-2026-12-03-seas-2c-the-evening-long-in-the-ultra-bond-one-holdout-run)
- The builder verifies OFI-1b against the round-2 development and validation results and the published OFI-1L holdout. It checks SEAS-1b against the December 3 fixed-unit restatement and SEAS-2c against the published holdout and the rounded historical means and t-statistics. The five-survivor set uses the rules above with validated or watch status. [OFI-1b round-2 JSON](../OFI-1/claude/round2.json) · [OFI-1b holdout JSON](../OFI-1/holdout_ofi1.json) · [SEAS-1b restated JSON](../SEAS-1/holdout_seas1.json) · [SEAS-2c holdout JSON](../SEAS-2/holdout_seas2c.json)

## P&L inventory at USD 3k DV01

A trade is one completed decision. One AUC-1 auction has two round trips, and one GK-112C basket
has four. Active sessions include any exposure, including on entry days that carry risk without
booking P&L. Per-session means include covered flats. The daily Bartlett Newey–West t-statistic
uses lag `floor(4 × (n / 100)^(2/9))` on the ordered covered-session returns. A dash denotes an
unavailable metric.

| Rule | Window | Covered sessions | Active sessions | Trades | Gross / net bp per trade | Gross / net bp per session | Gross / net NW t |
|---|---|---:|---:|---:|---:|---:|---:|
| FOMC-1 H1 | Development | 2,212 | 276 | 69 | +1.7981 / +1.7438 | +0.0561 / +0.0544 | +1.37 / +1.33 |
| FOMC-1 H1 | Validation | 1,034 | 124 | 31 | +1.9905 / +1.9361 | +0.0597 / +0.0580 | +1.12 / +1.09 |
| FOMC-1 H1 | Holdout | 991 | 125 | 31 | +3.6240 / +3.5696 | +0.1134 / +0.1117 | +1.53 / +1.51 |
| EOM-1 | Development | 2,212 | 421 | 103 | +2.9823 / +2.9280 | +0.1389 / +0.1363 | +3.86 / +3.79 |
| EOM-1 | Validation | 900 | 168 | 41 | +2.7370 / +2.6826 | +0.1247 / +0.1222 | +1.94 / +1.90 |
| EOM-1 | Holdout | 1,121 | 210 | 52 | +1.2017 / +1.1474 | +0.0557 / +0.0532 | +1.08 / +1.03 |
| OFI-1b | Development | 2,142 | 841 | 1,438 | +0.1224 / +0.0827 | +0.0822 / +0.0556 | +5.87 / +4.01 |
| OFI-1b | Validation | 1,001 | 353 | 588 | +0.0614 / +0.0217 | +0.0361 / +0.0128 | +1.52 / +0.54 |
| OFI-1b | Holdout | 643 | 224 | 349 | +0.0966 / +0.0570 | +0.0524 / +0.0309 | +1.44 / +0.84 |
| AUC-1 | Development | 2,208 | 386 | 386 | +0.4411 / +0.3428 | +0.0771 / +0.0599 | +3.08 / +2.40 |
| AUC-1 | Validation | 1,440 | 317 | 317 | +0.2990 / +0.2070 | +0.0658 / +0.0456 | +1.86 / +1.29 |
| AUC-1 | Holdout | — | — | — | — | — | — |
| GK-112C | Development | 2,435 | 128 | 128 | +1.6281 / +1.4571 | +0.0856 / +0.0766 | +2.48 / +2.23 |
| GK-112C | Validation | 1,034 | 63 | 63 | +0.9278 / +0.7568 | +0.0565 / +0.0461 | +0.59 / +0.48 |
| GK-112C | Holdout | — | — | — | — | — | — |
| SEAS-1b | Development | 2,101 | 2,082 | 2,082 | +0.1061 / +0.0694 | +0.1051 / +0.0687 | +5.13 / +3.37 |
| SEAS-1b | Validation | 1,001 | 994 | 994 | +0.0867 / +0.0488 | +0.0861 / +0.0484 | +2.04 / +1.15 |
| SEAS-1b | Holdout | 971 | 958 | 958 | +0.0026 / −0.0344 | +0.0026 / −0.0339 | +0.13 / −1.62 |
| SEAS-2c | Development | 1,926 | 1,237 | 1,237 | +0.1842 / +0.1366 | +0.1183 / +0.0878 | +4.68 / +3.50 |
| SEAS-2c | Validation | 991 | 981 | 981 | +0.1672 / +0.1197 | +0.1656 / +0.1185 | +2.38 / +1.70 |
| SEAS-2c | Holdout | 964 | 957 | 957 | −0.0031 / −0.0506 | −0.0031 / −0.0503 | −0.07 / −1.08 |

## Daily desk-net correlations and activity overlap

Pearson correlations pool the native windows and use dates with P&L for both members of each
pair. All-session survivor correlations range from −0.0141 to +0.0401. On jointly active dates,
FOMC-1 H1 and EOM-1 rise to +0.3397 on 151 sessions. OFI-1b ranges from −0.0657 to −0.0173 against
the other survivors when both are active. The activity counts matter for interpretation.
EOM-1 and GK-112C share six active dates, and EOM-1 books zero P&L on all 232 jointly active
dates with AUC-1, so that correlation is undefined.

### All shared sessions

| Rule | FOMC-1 H1 | EOM-1 | OFI-1b | AUC-1 | GK-112C | SEAS-1b | SEAS-2c |
|---|---:|---:|---:|---:|---:|---:|---:|
| FOMC-1 H1 | 1.0000 | 0.0401 | −0.0063 | 0.0227 | −0.0013 | 0.0030 | 0.0153 |
| EOM-1 | 0.0401 | 1.0000 | −0.0120 | −0.0029 | 0.0020 | 0.0213 | 0.0361 |
| OFI-1b | −0.0063 | −0.0120 | 1.0000 | −0.0122 | −0.0141 | 0.0113 | −0.0225 |
| AUC-1 | 0.0227 | −0.0029 | −0.0122 | 1.0000 | −0.0005 | −0.0325 | −0.0099 |
| GK-112C | −0.0013 | 0.0020 | −0.0141 | −0.0005 | 1.0000 | −0.0005 | −0.0215 |
| SEAS-1b | 0.0030 | 0.0213 | 0.0113 | −0.0325 | −0.0005 | 1.0000 | −0.0490 |
| SEAS-2c | 0.0153 | 0.0361 | −0.0225 | −0.0099 | −0.0215 | −0.0490 | 1.0000 |

### Both rules active

| Rule | FOMC-1 H1 | EOM-1 | OFI-1b | AUC-1 | GK-112C | SEAS-1b | SEAS-2c |
|---|---:|---:|---:|---:|---:|---:|---:|
| FOMC-1 H1 | 1.0000 | 0.3397 | −0.0173 | 0.1395 | −0.0024 | 0.0031 | 0.0507 |
| EOM-1 | 0.3397 | 1.0000 | −0.0459 | — | 0.1575 | 0.0655 | 0.1232 |
| OFI-1b | −0.0173 | −0.0459 | 1.0000 | −0.0434 | −0.0657 | 0.0201 | −0.0412 |
| AUC-1 | 0.1395 | — | −0.0434 | 1.0000 | 0.0091 | −0.0985 | −0.0304 |
| GK-112C | −0.0024 | 0.1575 | −0.0657 | 0.0091 | 1.0000 | −0.0118 | −0.1090 |
| SEAS-1b | 0.0031 | 0.0655 | 0.0201 | −0.0985 | −0.0118 | 1.0000 | −0.0571 |
| SEAS-2c | 0.0507 | 0.1232 | −0.0412 | −0.0304 | −0.1090 | −0.0571 | 1.0000 |

### Same-session activity

Cells give jointly active sessions divided by sessions with known activity for both rules. The
diagonal gives each rule's own activity rate. Activity can occur at different clock times
within the same session.

| Rule | FOMC-1 H1 | EOM-1 | OFI-1b | AUC-1 | GK-112C | SEAS-1b | SEAS-2c |
|---|---:|---:|---:|---:|---:|---:|---:|
| FOMC-1 H1 | 525/4,237 (12.39%) | 151/4,233 (3.57%) | 158/3,786 (4.17%) | 80/3,648 (2.19%) | 11/3,469 (0.32%) | 518/4,058 (12.76%) | 409/3,866 (10.58%) |
| EOM-1 | 151/4,233 (3.57%) | 799/4,233 (18.88%) | 287/3,782 (7.59%) | 232/3,645 (6.36%) | 6/3,465 (0.17%) | 757/4,054 (18.67%) | 563/3,863 (14.57%) |
| OFI-1b | 158/3,786 (4.17%) | 287/3,782 (7.59%) | 1,418/3,786 (37.45%) | 331/3,531 (9.37%) | 121/3,358 (3.60%) | 1,387/3,745 (37.04%) | 1,073/3,559 (30.15%) |
| AUC-1 | 80/3,648 (2.19%) | 232/3,645 (6.36%) | 331/3,531 (9.37%) | 703/3,648 (19.27%) | 35/3,464 (1.01%) | 689/3,490 (19.74%) | 532/3,304 (16.10%) |
| GK-112C | 11/3,469 (0.32%) | 6/3,465 (0.17%) | 121/3,358 (3.60%) | 35/3,464 (1.01%) | 191/3,469 (5.51%) | 187/3,325 (5.62%) | 148/3,132 (4.73%) |
| SEAS-1b | 518/4,058 (12.76%) | 757/4,054 (18.67%) | 1,387/3,745 (37.04%) | 689/3,490 (19.74%) | 187/3,325 (5.62%) | 4,034/4,073 (99.04%) | 3,146/3,846 (81.80%) |
| SEAS-2c | 409/3,866 (10.58%) | 563/3,863 (14.57%) | 1,073/3,559 (30.15%) | 532/3,304 (16.10%) | 148/3,132 (4.73%) | 3,146/3,846 (81.80%) | 3,175/3,881 (81.81%) |

## Equal-risk combinations

The five-survivor set contains FOMC-1 H1, EOM-1, OFI-1b, AUC-1 and GK-112C. The three-survivor set
contains FOMC-1 H1, EOM-1 and OFI-1b. For each set, compute the sample standard deviation of daily
desk-net P&L on the intersection of native development windows, including flats. Normalize the
inverse volatilities to sum to one. This equalizes individual development volatilities after
weighting. It uses the volatility of realized P&L booked on exit, which can differ from the
volatility of the open positions.

| Rule | Five-survivor development vol (bp/day) | Frozen weight | Three-survivor development vol (bp/day) | Frozen weight |
|---|---:|---:|---:|---:|
| FOMC-1 H1 | 1.9755 | 12.22% | 1.9593 | 18.95% |
| EOM-1 | 1.6467 | 14.66% | 1.6919 | 21.94% |
| OFI-1b | 0.6166 | 39.14% | 0.6281 | 59.11% |
| AUC-1 | 1.2128 | 19.90% | — | — |
| GK-112C | 1.7131 | 14.09% | — | — |

Every date in the comparison has coverage for all sleeves in the named window. Both development
samples span 2010-06-08 to 2018-12-31. The five-survivor validation starts on 2020-01-02, and the
three-survivor validation starts on 2019-01-02. Both end on 2022-06-30. The three-survivor
holdout spans 2023-01-03 to 2025-07-31. It reuses three previously published component holdouts.
GK-112C's validation results were already available when that rule was chosen.
[OFI-1L holdout](../OFI-1/holdout_ofi1.json) · [GK-112C selection](../GK-112/FINAL.md)

The all-session view includes days when all sleeves are flat. The active-only view keeps a day
when any sleeve has exposure, retains zero P&L for each flat sleeve and applies the same frozen
weights. Gross and desk-net Sharpe use mean divided by sample standard deviation, scaled by
`sqrt(252)`. On active-only rows this is a 252-active-session scale. The all-session view gives
the calendar-session comparison to the owner's target. USD per session multiplies the weighted
yield bp by USD 3,000 per bp, using the already costed sleeve returns.

| Survivors | Window | Session view | Sessions | Gross / net bp per session | Gross / net Sharpe | Gross / net USD per session |
|---:|---|---|---:|---:|---:|---:|
| 5 | Development | All | 2,107 | +0.0804 / +0.0646 | +2.34 / +1.89 | +241 / +194 |
| 5 | Development | Any active | 1,312 | +0.1292 / +0.1038 | +2.99 / +2.41 | +388 / +311 |
| 5 | Validation | All | 621 | +0.0361 / +0.0210 | +0.99 / +0.58 | +108 / +63 |
| 5 | Validation | Any active | 385 | +0.0582 / +0.0338 | +1.26 / +0.73 | +175 / +102 |
| 5 | Holdout | Unavailable | — | — | — | — |
| 3 | Development | All | 2,142 | +0.0881 / +0.0715 | +2.14 / +1.74 | +264 / +214 |
| 3 | Development | Any active | 1,199 | +0.1574 / +0.1276 | +2.88 / +2.33 | +472 / +383 |
| 3 | Validation | All | 871 | +0.0603 / +0.0454 | +1.57 / +1.19 | +181 / +136 |
| 3 | Validation | Any active | 465 | +0.1129 / +0.0851 | +2.16 / +1.64 | +339 / +255 |
| 3 | Holdout | All | 643 | +0.0921 / +0.0785 | +1.78 / +1.52 | +276 / +235 |
| 3 | Holdout | Any active | 355 | +0.1668 / +0.1421 | +2.41 / +2.05 | +500 / +426 |

## Distance from the desk target

The owner's target is about 1 yield bp per session, equivalent to USD 3,000 per USD 3k DV01 unit,
at annualized Sharpe 2–3. The five-survivor mix reaches 2.1% of the net P&L target on validation
and is 1.42 Sharpe points below 2. The three-survivor mix reaches 4.5% on validation and 7.8%
on holdout, with Sharpe shortfalls of 0.81 and 0.48. Its holdout active-only result is +0.1421 bp
per active session across 355 of 643 shared sessions.

| Set and window | Net shortfall (bp / USD per session) | Average sleeve net bp/day / Sharpe | Sleeve contributions to reach 1 bp/day | Independent equal-risk sleeves for Sharpe 2 / 3 |
|---|---:|---:|---:|---:|
| Five, validation | 0.9790 / 2,937 | +0.0317 / 0.200 | 32 | 101 / 226 |
| Three, validation | 0.9546 / 2,864 | +0.0679 / 0.654 | 15 | 10 / 22 |
| Three, holdout | 0.9215 / 2,765 | +0.1117 / 0.877 | 9 | 6 / 12 |

The breadth calculation uses the average standalone sleeve mean `m` and average standalone
Sharpe `s` on the same shared dates as each row. Summing sleeves at the stated USD 3k order and
leg conventions would take `ceil(1 / m)` contributions at that observed quality. With a unit-sum
allocation the mean remains a weighted average. Under independence and equal realized volatility,
the Sharpe of `N` sleeves is `s × sqrt(N)`, giving `ceil((target / s)^2)` sleeves for each Sharpe target.
Reaching both targets in this illustration requires the larger count. The variation between
windows and the FOMC-1 H1–EOM-1 co-activity correlation limit the independence assumption.

## Reproduction

With `USTALPHA_DATA_DIR` set to the read-only bundle, run
`uv run --locked python scripts/build_combo1_panel.py`. The builder reconciles the published
aggregates before atomically writing the private worktree file `data/combo1/daily_pnl.parquet`.
The panel reader, shared-session filter and frozen-weight functions are in the library.
[Builder](../../../scripts/build_combo1_panel.py) · [Panel library](../../../src/ustalpha/combo/panel.py)
