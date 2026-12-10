# Round 55 scout: forensic audit of CLOCKWF-1's calendars

Claude (scout), 2026-12-10. Lens: data errors that may have understated the held machine or wrongly killed a near-miss. Read-only; sessions, events and calendar rows counted; no returns or P&L. Machine: `research/signals/L0/claude/b42_recon/clockwf1_frozen.py`. The red team (`CLOCKWF-1/review_redteam/REVIEW.md`, M1/m5) already reported the 2020 holes; the rest is new. Claude re-checked D1 and D2 against the files (auction CSV lines 912-1210; `us_1000_rule_releases.csv` L397, L541) and fixed the trials.csv line-127 hygiene issue.

## 1. Master sessions vs the CME calendar (2010-06-08..2024-12-31)

Sessions = days with a ZN 15:00 mark (`clockwf1_frozen.py:1253`; mark = last front-contract bar starting 14:00-14:59 NY, `src/ustalpha/screen/marks.py`). 3,640 sessions, no duplicates, ZT/ZF/TN/ZB/UB share ZN's sessions, 3,632 marks at 14:59. Every unmarked weekday is explained by the exchange calendar except four vendor holes:

| date | missing | clocks hit |
|---|---|---|
| 2014-10-03 Fri | whole day | NFP (nfp/W2/ZF held 2014), ISM services; D+2 windows shift |
| 2020-02-27 Thu | 14:00 hour | 7-year auction dropped; month-end moves to 02-26 |
| 2020-02-28 Fri | 09:00-14:59 | February month-end |
| 2020-06-30 Tue | after 10:10 | month-end, quarter-end, Conference Board |

Design drops (early closes have no 15:00 mark; counts match `dropped_no_mark`): NFP on Good Friday (2012-04-06, 2015-04-03, 2021-04-02, 2023-04-07); Christmas Eve auctions (2014-12-24 7y, 2018-12-24 2y, 2019-12-24 5y, 2024-12-24 5y); month-end moved to the Wednesday before Thanksgiving (2013-11, 2014-11, 2019-11, 2024-11; also 2010-12-30). In 2019-24: 4 of 72 month-ends and 1 of 24 quarter-ends mis-dated.

## 2. Clock calendars: three new defects

**D1 (major): auction tenor from `original_security_term`** (`clockwf1_frozen.py:401-407`). A new 2/3/5-year issue that reopens an older 5/7/10-year note is filed under the old tenor (tell: `reopening=Yes` with a whole-year `security_term`). USD 25m operational test auctions not excluded (AUC-2 filtered < USD 1bn; the frozen machine did not). Examples: 2019-03-26 2y, 2019-03-27 5y, 2019-04-23 2y, 2019-05-28 5y, 2022-01-25 5y all filed 7-Year; 2019-11-05 3y filed 10-Year; test auctions 2019-06-21 (10y), 2021-12-02 (20y), 2020-07-10 (TIPS). 16 mislabels in 2013-18 training; 2 in 2025-26. Held cells hit: 2019 auc_7y/W4/ZF (4 of 16 events are 2/5-year), auc_10y/W3/ZT (2 of 14 fake), auc_5y/W4/ZT, auc_2y/W3/ZN, auc_3y/W2/ZT (real auctions missing); 2022 auc_7y/W4/ZF, auc_5y/W4/ZT; 2025 auc_7y/W4/UB; 2026 auc_5y/W1.

**D2 (major): Conference Board December dates.** Rule "last Tuesday" is wrong in December: 2020-12-29 vs 12-22, 2021-12-28 vs 12-22, 2022-12-27 vs 12-21, 2024-12-31 vs 12-23 (verified); 2023 probably 12-20. cb_conf/W1 is held every year 2017-2026, so its December "pre-event" window is post-release. ~5 of 72 test events in 2019-24; 2024 training t 2.504 could flip.

**D3 (moderate): ISM January dates.** `january_uncertain` flag ignored by `raw_calendars` (`:397-400`). Verified: ISM mfg Dec-2021 released 2022-01-04, file 01-03. ism_mfg/W1 held every year; up to 6 of 72 test events shifted one session.

Clean: BLS dates incl. 2013 shutdown; FOMC (119 statements, correct times, 2020-03-18 absent); refunding; roll handling (no return crosses contracts).

## 3. Near-misses vs defects

| card | near-miss | defect involved? | could a fix flip it? |
|---|---|---|---|
| OTRPRE-1 (b33c/d) | floored t 1.96 (D), 2.15 (C) | Yes: R6/R12 count only non-reopening new issues (`b33d/run_b33d.py:425`); 11 of 84 events dropped, ~8 P values wrong | Plausibly (margin 0.04, sign unknown) |
| CLOCKWF-1 cells near 2.5 | cb_conf 2024 (2.504), auc_5y 2017 (2.537), auc_10y 2021 (2.508) | D1, D2 in training | selection may flip |
| AUC-2 | dev t 2.04, val 0.006 | no | no |
| AUC-1/1b, AUC-3 | t 2.03 / wrong sign | same mapping, 2-4% of events | no |
| QTRBILL-1, EVCRV-1, EOM-1 holdout | - | minor or none | no |

## 4. Judgement

Holes: already bounded by the red team (1.04 to 0.91). D1+D2+D3 touch ~2-3% of 2019-24 test events; direct effect <= 0.05, sign unknown; selection changes > 0.05 plausible (~35%). No verdict change plausible. Most important: BOOK-3 (from 2027-01-04) would trade these wrong dates live.

## 5. Cards

**A. CLOCKWF-1R**: the frozen machine on repaired calendars (informational, no new selection): add the four hole days as `has_mark=False` sessions (events needing a missing mark are invalid, not re-dated); auction tenor = `security_term` when `reopening=Yes` and it matches `^\d+-Year$`, else `original_security_term`; drop offerings < USD 1bn; Conference Board / ISM dates from a frozen, sourced fix table; everything else unchanged; report 2013-18, 2019-24, 2025-26 beside 0.58 / 1.04 / 1.25. Prior: 2019-24 in 0.85-1.05 (70%), >= 0.7 (85%).

**B. OTRPRE-1R**: the frozen b33c/d code with the on-the-run definition fixed (new issue = non-reopening, or a reopening whose `security_term` equals the tenor); same pre-sample 2011-07..2017-12, costs, floored t. Stays closed; if both builds reach floored t >= 2.0, OTRPRE-2 may open for a forward ledger only. Prior ~30%.

Sources: Conference Board press releases Dec 2022 and Dec 2024 (conference-board.org/press/CCI-Dec-2022, CCI-Dec-2024); PR Newswire Dec 2021; CNBC 2020-12-22; Bloomberg 2022-01-04 (ISM).
