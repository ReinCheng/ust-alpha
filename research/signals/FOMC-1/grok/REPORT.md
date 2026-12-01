# FOMC-1 · Grok

Researcher: Grok. Pre-registration: `research/signals/FOMC-1/README.md` (Claude, 2026-11-30), including Amendments 1–4.
Calendar: San Francisco Fed USMPD,
<https://www.frbsf.org/research-and-insights/data-and-indicators/us-monetary-policy-event-study-database/>.
Recompute with `.venv/bin/python research/signals/FOMC-1/grok/study.py`.
Development and validation are never pooled. The holdout (2023-01 onward) has no prices in this extract and was not run.

H1 status under the pre-registered gates: **pending_holdout**. H2 status: **reject**.
The holdout decides on the pre-registered H1 primary. The round-2 refinement is reported beside it and does not decide the status.

## Round 2

### Changes

- **C1.** A statement on a non-trading day is anchored to the next trading day. The only such statement inside the priced calendar is Sunday 2020-03-15, anchored to Monday 2020-03-16. Dates before 2010-06-08 and after 2022-12-30 are outside the priced calendar and are not pulled onto the first or last session. The blackout is every 3-day window whose entry-through-exit dates include a day within two trading days of an anchor. Scheduled and unscheduled statements both count.
- **C2.** H-F3 is unchanged in construction: the sum of 20 one-day ZT returns, 15:00 to 15:00, each link in that link's own contract, ending at the 15:00 entry on T−2. A meeting that lacks any link is left out and listed. Five development meetings and three validation meetings are listed under the H-F3 conditioner.
- **C3.** The H2 headline stays the mean per traded press conference. The mean per eligible meeting, with the six development warm-up meetings at zero, is reported beside it. P+30 and P+90 keep the P+60 regime. H2 was not retuned.
- **C4.** Strategy cells use a one-sided p-value for a positive mean. The four conditioners stay two-sided contrasts. The deflated Sharpe uses 39 trials. The Sharpe variance is still the 35 grid cells, because the conditioners are contrasts and have no Sharpe of their own.
- **C5.** Beside each H1 headline: median, 5% winsorised mean (NumPy linear 5th and 95th percentiles of that window), the largest event and the mean without it, and the leave-one-out range of the Newey-West t.
- **C6.** Month-end overlap is the intersection of earned days: H1 holds T−1, T and T+1; EOM-1 holds E−2, E−1 and E. The development count stays 25 overlapping and 44 non-overlapping, and the non-overlapping mean stays +17.13 price bps.

The pre-registered H1 primary means are unchanged. The script raises if they move.

### H1 primary, kill verdicts, concentration

| window | n | mean net pbps | mean net yield bp | NW t | hit | mean cost pbps |
|---|---:|---:|---:|---:|---:|---:|
| development | 69 | +9.892 | +1.570 | 1.031 | 0.609 | 1.436 |
| validation | 31 | +11.123 | +1.765 | 1.004 | 0.516 | 1.417 |

| window | median pbps | 5% winsor mean (t) | largest event | mean without it (t) | leave-one-out t |
|---|---:|---:|---|---:|---|
| development | +10.18 | +10.21 (1.26) | 2011-08-09, ZNU1, +237.2 | +6.55 (0.80) | 0.80 to 1.37 |
| validation | +16.53 | +12.64 (1.20) | 2020-06-10, ZNU0, +125.0 | +7.33 (0.71) | 0.64 to 1.42 |

The development leave-one-out minimum is the drop of 2011-08-09. The maximum is the drop of 2013-06-19. The validation minimum is the drop of 2022-07-27. The maximum is the drop of 2022-09-21. The winsor cuts are computed inside the window.

| H1 gate | evidence | verdict |
|---|---|---|
| 1. Development mean net > 0 and NW t ≥ 1 | +9.892 pbps, t = 1.031 | pass |
| 2. Validation mean net > 0 | +11.123 pbps | pass |
| 3. Placebo | other days gross +1.629 pbps, t = 0.830, n = 1,600; half of the FOMC gross is 5.664 | pass |
| 4. Month-end | 44 non-overlapping development meetings, +17.126 pbps, t = 1.205 | pass |
| 5. Holdout | no prices from 2023-01-01 | not run |

Overall: **pending_holdout**. Gate 1 still clears 1.0 by about 0.03. The 1.5-tick stress still has development t = 0.966. Dropping 2011-08-09 puts the development t at 0.80, so one window decides whether the mean's t is above or below 1. The median and the winsorised mean, about +10 price bps, say the typical meeting is close to the published drift.

### Part B · the refinement

**Spec.** The primary ZN trade: long the contract chosen at 15:00 New York on T−2, exit at 15:00 on T+1. The contract is the entry session's front unless its first notice day is on or before the exit day, in which case the entry session's second contract is held for the whole trade. Cost is one tick of that contract on the entry date plus USD 2.50, at the entry price. Skip the meeting when a payroll (`empsit`) or CPI release in `configs/events/us_bls_0830_2009_2026.csv` falls after the entry date and on or before the exit date. Both print at 08:30 New York. The dates are public before entry.

**Selection.** Twenty variants were written down before the run. Five are desk-eligible: the primary, the positive 20-day ZT trail (C2), the non-overlapping month-end slice (C6), both of those filters together, and the payroll/CPI skip. The other fifteen are the neighbourhood (the complements, SEP, press conference, four other windows, ZF, ZB, the DV01 basket, and the 16:00 clock). The rule, fixed before the run, takes the eligible variant with at least 30 development meetings and a positive mean that has the highest development Newey-West t. Validation is stored for every variant and was not an input. Validation of the primary, the month-end split, the macro drop and the 16:00 clock had already been seen in round 1.

The payroll/CPI skip wins that screen.

| | n | mean net pbps | mean net yield bp | NW t | hit | mean cost pbps |
|---|---:|---:|---:|---:|---:|---:|
| development | 49 | +19.822 | +3.146 | 1.549 | 0.673 | 1.434 |
| validation (seen) | 27 | +5.136 | +0.815 | 0.409 | 0.481 | 1.419 |

Development drops 20 meetings. Validation drops 4.

Concentration, same definition as C5:

| window | median pbps | 5% winsor mean (t) | largest | mean without it (t) | leave-one-out t |
|---|---:|---:|---|---:|---|
| development | +12.69 | +18.91 (1.71) | 2011-08-09, +237.2 | +15.29 (1.38) | 1.38 to 1.83 |
| validation | −0.19 | +7.27 (0.61) | 2022-07-27, +109.5 | +1.12 (0.08) | 0.08 to 0.90 |

On development the t stays above 1 after 2011-08-09 is removed. On validation the median is about zero and one meeting, 2022-07-27, carries the t.

`hf3_and_non_overlap` had a higher development t, 1.84, on 18 meetings. It failed the pre-declared minimum of 30 and was not selected. The positive ZT-trail gate alone is 34 meetings, development t 1.44, and was eligible; it lost to the payroll/CPI skip on the development t.

**Why a desk would trade it.** A desk that wants the three-day FOMC drift, and does not want a known 08:30 payroll or CPI print inside the same hold, can see the skip on the calendar before the entry. On the development sample that is the eligible rule with the highest t, and the t does not depend on a single meeting the way the primary's t does. Validation was already seen: the mean stays positive and the t is 0.41, with a median near zero. That is a reason to research the filter beside the primary, and a reason not to size it. It does not decide the holdout. The cumulative path of the trades is `h1_refinement_cumulative_net.png`.

Every searched variant, in development-t order. Validation is shown because it was computed; it was not used to rank them.

| rank | variant | eligible | dev n | dev mean pbps | dev t | val n | val mean pbps | val t |
|---:|---|---|---:|---:|---:|---:|---:|---:|
| 1 | hf3 and non-overlap | yes | 18 | +47.59 | 1.84 | 5 | −0.23 | −0.01 |
| 2 | skip payroll/CPI | yes | 49 | +19.82 | 1.55 | 27 | +5.14 | 0.41 |
| 3 | ZT trail positive | yes | 34 | +26.43 | 1.44 | 10 | +16.90 | 1.20 |
| 4 | window T−1..T | no | 69 | +8.97 | 1.38 | 31 | +10.62 | 1.37 |
| 5 | window T−2..T+2 | no | 69 | +13.00 | 1.28 | 31 | +2.69 | 0.18 |
| 6 | non-overlap | yes | 44 | +17.13 | 1.20 | 19 | +0.47 | 0.04 |
| 7 | ZB primary window | no | 69 | +20.61 | 1.15 | 31 | +24.67 | 1.14 |
| 8 | DV01 basket | no | 69 | +10.71 | 1.09 | 31 | +13.23 | 1.06 |
| 9 | primary ZN | yes | 69 | +9.89 | 1.03 | 31 | +11.12 | 1.00 |
| 10 | 16:00 clock | no | 69 | +10.11 | 1.03 | 31 | +11.83 | 1.16 |
| 11 | no press conference | no | 37 | +14.48 | 1.03 | 0 |  |  |
| 12 | ZF primary window | no | 69 | +4.40 | 0.88 | 31 | +7.49 | 1.06 |
| 13 | SEP only | no | 35 | +10.77 | 0.87 | 15 | +0.63 | 0.04 |
| 14 | no SEP | no | 34 | +8.99 | 0.67 | 16 | +20.96 | 1.81 |
| 15 | window T only | no | 69 | +2.15 | 0.46 | 31 | +7.01 | 1.03 |
| 16 | window T..T+1 | no | 69 | +3.07 | 0.42 | 31 | +7.50 | 0.79 |
| 17 | press conference only | no | 32 | +4.58 | 0.39 | 31 | +11.12 | 1.00 |
| 18 | ZT trail and overlap | no | 16 | +2.62 | 0.22 | 5 | +34.03 | 2.40 |
| 19 | overlap only | no | 25 | −2.84 | −0.36 | 12 | +27.99 | 1.79 |
| 20 | ZT trail not positive | no | 30 | −8.73 | −0.82 | 18 | +11.50 | 0.82 |

The neighbourhood contains higher validation t-statistics, including ZB and the no-SEP slice. Those were ineligible because the hypothesis is the ZN window, and because validation was not a selection input. ZB's development t is 1.15 and its Holm p in the pre-registered family does not survive.

## (a) What was done

Both hypotheses were marked from the study extract (`ustalpha.studies.fomc1`) and `configs/calendars/fomc_events.csv`.

Trading days are regular CME sessions whose last bar on the session's own New York date starts at or after 13:00. That leaves 3,165 trading days from 2010-06-08 through 2022-12-30. A price at a clock is the close of the last 1-minute bar that starts strictly before the clock. On an early close the day's last trade is used. No primary H1 entry or exit fell on an early close.

The contract is the entry session's front, unless its first notice day is on or before the exit day, in which case the entry session's second contract is used for the whole trade. The tick is the single `instruments` row matching `instrument_id`, `raw_symbol` and the entry date. Cost is that tick plus USD 2.50, converted at the entry price. The 1.5-tick stress scales the tick only. Yield bp is price bps divided by the fixed duration (ZN 6.3).

H1 is long ZN from 15:00 New York on T−2 to 15:00 on T+1. H2, at a scheduled press conference, takes the sign of the ZN statement move (S−10 minutes to the press-conference start) if the Pearson correlation of statement moves and P+60 moves over the previous 8 press conferences is positive, and the opposite sign if that correlation is negative. At least 6 finite pairs are required. Exit is 60 minutes after the start. A zero statement move or a non-finite correlation is flat.

Each hypothesis has a causality check. Every bar from the entry minute onward is zeroed, including later sessions. The entry price is unchanged and the exit price changes. For H2 the statement move and the follow-or-fade decision are unchanged. The published check is booleans only.

114 variants were evaluated: the round-1 count of 94, plus the 20 round-2 refinements. The 20 sit outside the Holm families and outside the deflated Sharpe. The primary H1 trade is the ZN T−1..T+1 cell and is not counted twice inside the 35-cell grid. This worker did not append `research/trials.csv`: the brief allows files only under `research/signals/FOMC-1/grok/`.

### Deviations, and why

1. Secondary windows are close-to-close spans at 15:00. "T only" is 15:00 on T−1 to 15:00 on T. "T−1..T+1" is the primary.
2. Month-end overlap is C6, the earned-day intersection. It reproduces the pre-registered 25 of 69.
3. H-F3 is C2. Meetings with a broken link are listed with the failing date and the reason.
4. The H2 regime for every exit is the correlation against the P+60 return. The headline is per trade. The per-eligible mean sits beside it.
5. Lookbacks of 4 and 12 require that many finite pairs. The primary lookback of 8 requires at least 6.
6. A development placebo whose exit would fall in validation is dropped, and the same at the other boundary, so a development mean does not use a validation price. After C1 the development placebo has 1,600 days. A count of 1,603 would be three more. Those three are the starts whose exit leaves development. They stay out.
7. TN cells start when the entry date is on or after 2016-01-12.
8. The DV01 basket is equal DV01 in ZF, ZN, ZB and UB. A missing leg drops the meeting.
9. Self-check output is booleans. No raw price is written to a delivered file.
10. Holdout meetings are listed under `excluded`. No holdout return was computed.
11. Holm uses one-sided p-values on strategy cells and two-sided p-values on contrasts. The deflated Sharpe uses 39 trials.
12. The round-2 menu was declared in `REFINEMENT_SPECS` before the search function reads a return.

## (b) Primary results and kill criteria

The Round 2 tables are the record. H1 is **pending_holdout**. H2 is **reject**.

H2 per eligible meeting, warm-up counted as zero: development n = 32, mean net +3.599 price bps, t = 1.513, six meetings at zero. Validation trades every press conference, so the per-eligible mean equals the per-trade mean, −2.421. Kill criterion 2 fires on the per-trade mean. The same sign fires on the per-eligible mean.

The six untaken development press conferences are the warm-up: 2011-04-27, 2011-06-22, 2011-11-02, 2012-01-25, 2012-04-25, 2012-06-20. The first trade is 2012-09-13. The rule stayed mostly in follow through validation (23 follow, 8 fade).

## (c) Comparison with the papers

Hillenbrand (Review of Financial Studies 38(4), 2025, 981–1013; SSRN 3550593) finds that almost all of the decline in long Treasury yields since 1989 sat in the three days around FOMC announcements, about −1.8 bp of 10-year yield per window, which the pre-registration translates to about +11 price bps on ZN before costs. BIS Working Paper 1252 (Hofmann, Li and Wu) puts about 97% of the US 10-year decline over June 1989–August 2023 in those windows.

This sample is 2010–2022 futures. Development gross is +11.33 price bps and net yield is +1.57 bp. The drift is not spread evenly. In development the one-day gross means are T−2 −1.24, T−1 +6.82, T +3.58, T+1 +0.89. On statement day the piece before S−10 is −1.83 and the piece from S−10 to 15:00 is +5.41.

Validation gross is +12.54 price bps. The path from 15:00 on T−5 is already about −20 price bps by T−2. T−2 itself is −9.59. Statement day is positive both before the release (+3.89) and from S−10 to 15:00 (+4.54).

FRBSF Working Paper 2025-30, Table 1, reports a statement/press-conference surprise correlation of +0.23 from April 2011 to January 2022 and −0.27 after the March 2022 liftoff. The object here is the ZN futures return. Development correlation is +0.49 (n = 32). Validation is −0.22 (n = 31). Validation before March 2022 is +0.21 (n = 24) and from March 2022 is −0.62 (n = 7). In this sample the rule mostly did not switch: 23 of 31 validation trades still followed.

## (d) Placebo, decomposition, month-end, robustness, conditioners, multiple testing

### Placebo

Gross against gross. C1 blackout. A start whose exit leaves its sample is dropped.

| sample | n | mean gross pbps | gross NW t |
|---|---:|---:|---:|
| development, all clean days | 1,600 | +1.629 | 0.830 |
| validation, all clean days | 711 | −3.457 | −1.095 |
| development, also excluding month-end earned days | 1,244 | −0.456 | −0.207 |
| validation, also excluding month-end earned days | 561 | −7.583 | −2.230 |

The FOMC-window gross mean in development is +11.33. Other days earn +1.63 with t = 0.83. Gate 3 passes. Once month-end earned days are removed, the other-day mean is about zero in development and negative in validation.

Round 1 had 1,597 development days because statements before the extract were anchored to 2010-06-08, and because a non-trading-day statement blocked both neighbours. C1 adds the three early-sample days and, in validation, the windows that the Sunday 2020-03-15 rule had blocked through the previous session. The validation count moves from 707 to 711.

### Decomposition

Unchanged. One-day gross ZN price bps. Each day uses its own contract.

| leg | dev n | dev mean | dev t | val n | val mean | val t |
|---|---:|---:|---:|---:|---:|---:|
| T−2 | 69 | −1.24 | −0.58 | 31 | −9.59 | −1.06 |
| T−1 | 69 | +6.82 | 1.72 | 31 | +3.62 | 0.75 |
| T | 69 | +3.58 | 0.77 | 31 | +8.43 | 1.23 |
| T+1 | 69 | +0.89 | 0.17 | 31 | +0.50 | 0.07 |
| T+2 | 69 | +4.35 | 1.48 | 31 | +1.19 | 0.27 |
| T, 15:00 T−1 to S−10 | 69 | −1.83 | −0.66 | 31 | +3.89 | 1.14 |
| T, S−10 to 15:00 | 69 | +5.41 | 1.43 | 31 | +4.54 | 0.96 |

`zn_path_t5.png` is the average cumulative ZN return from 15:00 on T−5 to 15:00 on T+5. `h1_cumulative_net.png` is cumulative net P&L of the primary, each window starting at zero.

### Month-end overlap

C6. Counts and means are the round-1 figures: development 25 overlapping at −2.84 (t = −0.36) and 44 non-overlapping at +17.13 (t = 1.20); validation 12 overlapping at +27.99 (t = 1.79) and 19 non-overlapping at +0.47 (t = 0.04). Gate 4 passes on the development non-overlap. The validation mean of +11.1 sits in the 12 overlapping meetings.

### Robustness

By year, mean net price bps (n): development 2010 +55.3 (5), 2011 +91.3 (8), 2012 −28.7 (8), 2013 −24.8 (8), 2014 −20.6 (8), 2015 +5.2 (8), 2016 +23.4 (8), 2017 +4.4 (8), 2018 +0.5 (8). Validation 2019 +42.1 (8), 2020 +31.7 (7), 2021 −17.0 (8), 2022 −9.7 (8).

2010 and 2011 carry the development sum. The 2011-08-09 meeting, front ZNU1, entry 2011-08-05, exit 2011-08-10, no month-end overlap and no payroll or CPI inside the window, is +237.2 net price bps. The entry is 15:00 on Friday 5 August 2011, hours before the S&P downgrade of the United States. It stays in the sample. C5 puts it next to the mean.

Zero lower bound versus later development: 2010–2015 n = 45, mean net +10.14, t = 0.71; 2016–2018 n = 24, mean net +9.43, t = 1.30.

1.5-tick costs: development mean net +9.27, t = 0.966; validation +10.51, t = 0.949.

Drop payroll or CPI: this is the round-2 refinement. Development 49 meetings, +19.82, t = 1.55. Validation 27 meetings, +5.14, t = 0.41.

16:00 clock: development +10.11 (t = 1.027), validation +11.83 (t = 1.155).

MDP2 split at the entry date 2015-11-19: on or before, n = 44, +10.96 (t = 0.76); after, n = 25, +8.01 (t = 1.18).

### Conditioners

Development, two-sided HAC contrasts, Holm with the 35 one-sided strategy cells. Family size 39.

| id | contrast | n | means (high / low) | difference | HAC t | Holm p |
|---|---|---:|---|---:|---:|---:|
| H-F1 | SEP vs not | 35 / 34 | +10.77 / +8.99 | +1.77 | 0.12 | 1 |
| H-F2 | 2011–2018 press conference vs not | 32 / 32 | +4.58 / +8.11 | −3.52 | −0.23 | 1 |
| H-F3 | ZT 20-day trail > 0 vs ≤ 0 | 34 / 30 | +26.43 / −8.73 | +35.16 | 1.60 | 1 |
| H-F4 | month-end overlap vs not | 25 / 44 | −2.84 / +17.13 | −19.97 | −1.34 | 1 |

H-F3 exclusions, all links required:

| date | window | entry | reason |
|---|---|---|---|
| 2010-06-23 | development | 2010-06-21 | fewer than 20 links |
| 2014-10-29 | development | 2014-10-27 | link 2014-10-06 crosses the 2014-10-03 vendor gap |
| 2015-12-16 | development | 2015-12-14 | link ending 2015-11-27 has no exit price |
| 2017-06-14 | development | 2017-06-12 | link ending 2017-05-30 has no exit price |
| 2018-09-26 | development | 2018-09-24 | link ending 2018-08-30 has no exit price |
| 2021-12-15 | validation | 2021-12-13 | link ending 2021-11-26 has no exit price |
| 2022-09-21 | validation | 2022-09-19 | link ending 2022-08-30 has no exit price |
| 2022-12-14 | validation | 2022-12-12 | link ending 2022-11-29 has no exit price |

The three "no exit price" links are one-day ZT holds whose chosen contract has no bar at the exit clock. They are left out, as C2 requires. The contrast is the same as round 1.

### Multiple testing

No cell has Holm p below 0.05.

The best H1 development Sharpe is still TN, window T..T+1: n = 24, mean net +16.49 price bps, NW t = 2.26, one-sided p = 0.012, Holm p = 0.46, per-event Sharpe 0.416. Deflated Sharpe with n_trials = 39 and the cross-sectional variance of the 35 grid Sharpes (0.0113) is 0.77 (z = 0.73). That is not a 0.95 discovery. Round 1 used 35 trials and a two-sided p, which put the same cell's Holm p at 0.93.

Under one-sided p-values every H2 cell has Holm p = 1. The round-1 two-sided result that always-fade on ZT lost money (t about −3) is a loss in the direction the family tests, so it no longer takes a Holm slot. It is still a loss. Lookback 4 on ZN P+60 traded 28 meetings for −1.08 (t = −0.33). Lookback 12 traded 20 meetings for +5.93 (t = 1.43) and faded none of them.

Exploratory, outside Holm, unchanged. Always follow on the 26 dates the regime traded: +6.54 (t = 1.52), against the regime's +4.43. Always fade on those dates: −9.42 (t = −2.19). In validation, always follow is −7.04 (t = −1.33) and always fade is +4.21 (t = 0.80).

## (e) Data problems

- ZT has two ticks, 0.00390625 and 0.0078125. ZF is 0.0078125, ZN and TN are 0.015625, ZB and UB are 0.03125. Costs use the tick of the contract on the entry date. Within these six roots, `instrument_id` is not reused across symbols. No expiry conflicts.
- The vendor gap on 2014-10-03 drops any hold that contains it. No primary H1 trade was dropped for it. The H-F3 link that ends on 2014-10-06 does contain it, and the meetings whose 20-day trail needs that link are listed above.
- 71 regular sessions end before 13:00 and are not trading days. 22 trading days end before 15:00. One session is not regular (2018-08-05).
- This study uses `fomc_events.csv`, as the pre-registration says. Eight unscheduled actions are excluded from the trades and included in the placebo anchors when they fall on a trading day: 2010-05-09 is before the extract, so it has no in-sample anchor; 2020-03-15 is the Sunday anchor.
- `configs/holdouts.toml` comments 32 validation meetings and 33 press conferences. The file and the calendar have 31 and 31. Counts: 69 development meetings of which 32 have a press conference, 31 validation meetings of which 31 have a press conference, 31 holdout meetings of which 31 have a press conference.
- 79 excluded rows: 3 H1 meetings before development, 8 unscheduled H1 rows, 6 H2 warm-up rows, 31 holdout H1 rows and 31 holdout H2 rows. No in-sample scheduled H1 meeting failed for price, tick or contract.

## (f) What I would change, and why

I would not size the primary on a t of 1.03 that falls to 0.80 without 2011-08-09 and to 0.97 at 1.5 ticks. The median near +10 price bps is the more stable description of a typical meeting, and it is what C5 is for. The holdout is still the test that decides the status.

I would publish the non-overlapping slice beside the holdout mean. Validation's non-overlapping slice is +0.47.

I would not retune H2. The per-eligible development mean is +3.60 because the warm-up is six zeros, and validation is −2.42 either way.

The payroll/CPI skip is the round-2 proposal. I would paper it next to the primary and I would not let it decide `validated`. Its validation t is 0.41 and its validation median is about zero. The ZT-trail gate is the more interesting mechanism, and it lost the pre-declared screen on development t once the sample had to have 30 meetings. A trail rule with a minimum sample written down before the next study is a new pre-registration, not a repair of this one.

## (g) For the website

Since 2010, a long position in 10-year Treasury futures held from the afternoon two trading days before a scheduled FOMC statement until the afternoon after it made about 10 price bps per meeting in 2010–2018 and about 11 in 2019–2022, after a one-tick cost of about 1.4. That is roughly 1.6 bp of yield, close to the drift Sebastian Hillenbrand documented around FOMC days. Ordinary three-day holds away from FOMC meetings earned about 1.6 price bps in the first sample, with a t-statistic of 0.8, so the drift is not a generic long. The average is thin: the t-statistic is about 1.0, it slips under 1 if the largest window (the August 2011 US downgrade) is set aside or if the tick cost is a little higher, and in 2019–2022 the profit sat in the meetings that overlapped month-end. The typical meeting, measured by the median, still made about 10 price bps in the first sample and about 17 in the second. A separate rule that tries to follow or fade the statement during the Chair's press conference made a small gain before 2019 and lost money after. A filter that skips meetings containing a payroll or CPI release looked stronger in the first sample and weak in the second; it is a research note, not the test that decides the signal. Nothing here is cleared for trading until the 2023–2026 meetings, which this study could not see, are scored once.
