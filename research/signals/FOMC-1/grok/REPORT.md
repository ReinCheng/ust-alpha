# FOMC-1 · Grok

Researcher: Grok. Pre-registration: `research/signals/FOMC-1/README.md` (Claude, 2026-11-30).
Calendar: San Francisco Fed USMPD,
<https://www.frbsf.org/research-and-insights/data-and-indicators/us-monetary-policy-event-study-database/>.
Recompute with `python research/signals/FOMC-1/grok/study.py`. Development and validation are never pooled. The holdout (2023-01 onward) has no prices in this extract and was not run.

H1 status under the pre-registered gates: **pending_holdout**. H2 status: **reject**.
Neither result is a discovery under Holm or the deflated Sharpe. The development H1 t-statistic is 1.03 and falls under 1.0 when the tick cost is scaled to 1.5.

## (a) What was done

Both hypotheses were marked from the study extract (`ustalpha.studies.fomc1`) and `configs/calendars/fomc_events.csv`.

Trading days are regular CME sessions whose last bar on the session's own New York date starts at or after 13:00. That leaves 3,165 trading days from 2010-06-08 through 2022-12-30. A price at a clock is the close of the last 1-minute bar that starts strictly before the clock. On an early close the day's last trade is used. No primary H1 entry or exit fell on an early close.

The contract is the entry session's front, unless its first notice day (last business day of the month before the expiry month) is on or before the exit day, in which case the entry session's second contract is used for the whole trade. The tick is the single `instruments` row matching `instrument_id`, `raw_symbol` and the entry date. Cost is that tick plus USD 2.50, converted at the entry price. The 1.5-tick stress scales the tick only. Yield bp is price bps divided by the fixed duration (ZN 6.3).

H1 is long ZN from 15:00 New York on T−2 to 15:00 on T+1, T the statement day of a scheduled meeting. H2, at a scheduled press conference, takes the sign of the ZN statement move (S−10 minutes to the press-conference start) if the Pearson correlation of statement moves and P+60 moves over the previous 8 press conferences is positive, and the opposite sign if that correlation is negative. At least 6 finite pairs are required. Exit is 60 minutes after the start. A zero statement move or a non-finite correlation is flat.

Each hypothesis has a causality check. Every bar from the entry minute onward is zeroed, including later sessions. The entry price is unchanged and the exit price changes. For H2 the statement move and the follow-or-fade decision are unchanged. The published check is booleans only.

94 variants were evaluated and named in `results.json`. The count is 35 H1 grid cells, 4 conditioners, 47 H2 cells, 6 H1 robustness blocks and 2 exploratory H2 diagnostics. The primary H1 trade is the ZN T−1..T+1 cell and is not counted twice. Placebo, decomposition, the path and the correlation tables are diagnostics. Validation of the two primary rules is the confirmation window. This worker did not append `research/trials.csv`: the brief allows files only under `research/signals/FOMC-1/grok/`.

### Deviations, and why

1. Secondary windows are close-to-close spans at 15:00. "T only" is 15:00 on T−1 to 15:00 on T. "T−1..T+1" is the primary. The pre-registration names the windows and fixes the clock; it does not spell the entry offset. This reading makes every window a settlement-to-settlement hold, which is the primary's construction.
2. Month-end overlap is the half-open interval from 15:00 on T−2 to 15:00 on T+1 against 15:00 on E−3 to 15:00 on E. Touching at 15:00 does not count. A four-calendar-date intersection would flag 30 development meetings. The half-open clock matches the pre-registered 25 of 69.
3. H-F3 is the sum of 20 one-day ZT price-bps returns, each in that day's own contract, ending at the 15:00 entry clock. The sign is known at entry. Five development meetings have no full trail (`rates_known` false), so the test uses 64 meetings.
4. The H2 regime for every exit (P+30, P+60, P+90) is the correlation against the P+60 return. The pre-registration defines the regime on the USMPD window, which ends at P+60.
5. Lookbacks of 4 and 12 require that many finite pairs inside the previous 4 or 12 meetings. The primary lookback of 8 requires at least 6 finite pairs inside the previous 8 meetings, which is the written rule.
6. A placebo whose exit would leave its window is dropped, so a development mean does not use a validation price.
7. TN cells start when the entry date is on or after 2016-01-12. Earlier TN history in the extract is a different contract (`quality.csv`).
8. The DV01 basket is equal DV01 in ZF, ZN, ZB and UB. Its price bps equal the mean yield bp times the harmonic mean of those four durations (about 7.54). A missing leg drops the meeting.
9. Self-check output is booleans. No raw price is written to a delivered file.
10. Holdout meetings are listed under `excluded`. No holdout return was computed.
11. Two exploratory cells repeat always-follow and always-fade on the dates the regime rule traded. They sit outside the Holm family of 47.

## (b) Primary results and kill criteria

### H1 · long ZN, 15:00 T−2 to 15:00 T+1

All 69 development meetings and all 31 validation meetings were filled. Mean cost is 1.44 and 1.42 price bps.

| window | n | mean net pbps | mean net yield bp | median net yield bp | NW t | hit | mean gross pbps | gross NW t |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| development | 69 | 9.892 | 1.570 | 1.615 | 1.031 | 0.609 | 11.328 | 1.180 |
| validation | 31 | 11.123 | 1.765 | 2.623 | 1.004 | 0.516 | 12.540 | 1.132 |

NW lag is 3 in both windows. Newey-West uses the Bartlett kernel, divisor T, and lag `floor(4*(T/100)^(2/9))`.

| H1 gate | rule | evidence | verdict |
|---|---|---|---|
| 1. Development | mean net > 0 and NW t ≥ 1 | +9.892 pbps, t = 1.031 | pass |
| 2. Validation | mean net > 0 | +11.123 pbps | pass |
| 3. Placebo | reject if other-days gross ≥ half the FOMC gross and t ≥ 2 | other days +1.679 pbps, t = 0.854; half of FOMC gross is 5.664 | pass |
| 4. Month-end | non-overlapping development mean net > 0 | 44 meetings, +17.126 pbps, t = 1.205 | pass |
| 5. Holdout | run once by Claude | no prices from 2023-01-01 | not run |

Overall: **pending_holdout**. Gate 1 clears 1.0 by 0.03. Section (d) shows that the 1.5-tick stress has development t = 0.966, and that the validation mean is not in the non-overlapping meetings.

### H2 · regime on the statement move, exit P+60

Development has 32 press conferences and 26 trades (the pre-registered count after the warm-up). Validation trades all 31.

| window | events | traded | follow | fade | mean net pbps | NW t | hit | mean gross pbps | mean cost pbps |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| development | 32 | 26 | 22 | 4 | +4.430 | 1.160 | 0.615 | +5.870 | 1.440 |
| validation | 31 | 31 | 23 | 8 | −2.421 | −0.744 | 0.484 | −1.004 | 1.416 |

The six untaken development press conferences are the warm-up, not missing prices: 2011-04-27, 2011-06-22, 2011-11-02, 2012-01-25, 2012-04-25, 2012-06-20. The first trade is 2012-09-13.

| H2 gate | rule | evidence | verdict |
|---|---|---|---|
| 1. Development | mean net > 0 | +4.430 pbps on 26 trades | pass |
| 2. Validation | mean net > 0 | −2.421 pbps on 31 trades | reject |
| 3. Holdout | only if 1 and 2 pass | not run | not run |

Overall: **reject**. The rule stayed mostly in follow through validation (23 follow, 8 fade). It did not flip to fade in time for the 2022 hiking cycle.

## (c) Comparison with the papers

Hillenbrand (Review of Financial Studies 38(4), 2025, 981–1013; SSRN 3550593) finds that almost all of the decline in long Treasury yields since 1989 sat in the three days around FOMC announcements, about −1.8 bp of 10-year yield per window, which the pre-registration translates to about +11 price bps on ZN before costs. BIS Working Paper 1252 (Hofmann, Li and Wu) puts about 97% of the US 10-year decline over June 1989–August 2023 in those windows.

This sample is 2010–2022 futures, not 1989–2023 cash yields. Development gross is +11.33 price bps and net yield is +1.57 bp, close to the published +11 price bps and −1.8 yield bp on a shorter and later sample. The drift is not spread evenly. In development the one-day gross means are T−2 −1.24, T−1 +6.82, T +3.58, T+1 +0.89. On statement day the piece before S−10 is −1.83 and the piece from S−10 to 15:00 is +5.41. The positive development drift sits on T−1 and in the hours after the statement.

Validation gross is +12.54 price bps, but the path from 15:00 on T−5 is already −20 price bps by T−2. The trade is a recovery inside a window that opened after a selloff. T−2 itself is −9.59 price bps. Statement day is positive both before the release (+3.89) and from S−10 to 15:00 (+4.54).

FRBSF Working Paper 2025-30 (Acosta, Ajello, Bauer, Loria and Miranda-Agrippino), Table 1, reports a statement/press-conference surprise correlation of +0.23 from April 2011 to January 2022 (+0.44 in 2015–2019) and −0.27 after the March 2022 liftoff. The object here is the ZN futures return, not their policy surprise. The sign pattern agrees and the magnitude does not transfer. Development correlation is +0.49 (n = 32). Validation is −0.22 (n = 31). Validation before March 2022 is +0.21 (n = 24) and from March 2022 is −0.62 (n = 7). Yearly correlations use 3 to 8 meetings. The pre-registration already said that a holdout pass for H2 would count less, because the rule can learn the post-liftoff sign from 2022. In this validation sample it mostly did not: 23 of 31 validation trades still followed.

## (d) Placebo, decomposition, month-end, robustness, conditioners, multiple testing

### Placebo

The same 3-day ZN long, gross against gross, on trading days whose window is at least two trading days from every statement, scheduled or unscheduled. A statement that is not a trading day contaminates the previous and the next trading day.

| sample | n | mean gross pbps | gross NW t |
|---|---:|---:|---:|
| development, all clean days | 1,597 | +1.679 | 0.854 |
| validation, all clean days | 707 | −3.131 | −0.992 |
| development, also excluding month-end windows | 1,241 | −0.397 | −0.180 |
| validation, also excluding month-end windows | 560 | −7.520 | −2.205 |

The FOMC-window gross mean in development is +11.33. Other days earn +1.68 with t = 0.85. The drift is not a generic 3-day long. Once month-end windows are removed from the placebo, the other-day mean is about zero in development and negative in validation.

### Decomposition

One-day gross ZN price bps. Each day uses its own contract. The two statement-day pieces share the contract of the T close-to-close leg, so they are marks in one instrument. They are not additive with the other days, because the denominators differ.

| leg | dev n | dev mean | dev t | val n | val mean | val t |
|---|---:|---:|---:|---:|---:|---:|
| T−2 | 69 | −1.24 | −0.58 | 31 | −9.59 | −1.06 |
| T−1 | 69 | +6.82 | 1.72 | 31 | +3.62 | 0.75 |
| T | 69 | +3.58 | 0.77 | 31 | +8.43 | 1.23 |
| T+1 | 69 | +0.89 | 0.17 | 31 | +0.50 | 0.07 |
| T+2 | 69 | +4.35 | 1.48 | 31 | +1.19 | 0.27 |
| T, 15:00 T−1 to S−10 | 69 | −1.83 | −0.66 | 31 | +3.89 | 1.14 |
| T, S−10 to 15:00 | 69 | +5.41 | 1.43 | 31 | +4.54 | 0.96 |

`zn_path_t5.png` is the average cumulative ZN return from 15:00 on T−5 to 15:00 on T+5, one contract for the whole path, n = 69 and n = 31, none skipped. Development ends the path near +14 price bps. Validation is still about −8 at T+5, after having been −20 at T−2. The change in that path from T−2 to T+1 is +11.4 price bps in development and +12.5 in validation, against trade gross means of +11.33 and +12.54. The small gap is the path's single contract versus the trade's own contract. `h1_cumulative_net.png` is cumulative net P&L in event order, each window starting at zero.

### Month-end overlap

Calendar counts match the pre-registration: 25 overlapping and 44 non-overlapping in development, 12 and 19 in validation. Traded counts match.

| slice | n | mean net pbps | NW t |
|---|---:|---:|---:|
| development, overlapping | 25 | −2.84 | −0.36 |
| development, non-overlapping | 44 | +17.13 | 1.20 |
| validation, overlapping | 12 | +27.99 | 1.79 |
| validation, non-overlapping | 19 | +0.47 | 0.04 |

In development the FOMC window is not the EOM-1 bid: the overlapping meetings lost money and the non-overlapping meetings earned the drift. Gate 4 passes on that development fact. Validation flips. The validation mean of +11.1 price bps sits in the 12 overlapping meetings. The 19 non-overlapping meetings are +0.47 price bps. The pre-registered validation gate is the overall mean, so it still passes. It does not confirm that the drift survives month-end outside the development sample. A holdout should report the non-overlapping slice on its own.

### Robustness (reported, not in the Holm family)

By year, mean net price bps (n): development 2010 +55.3 (5), 2011 +91.3 (8, hit rate 1.0, t = 6.15), 2012 −28.7 (8), 2013 −24.8 (8), 2014 −20.6 (8), 2015 +5.2 (8), 2016 +23.4 (8), 2017 +4.4 (8), 2018 +0.5 (8). Validation 2019 +42.1 (8, t = 3.21), 2020 +31.7 (7, t = 2.07), 2021 −17.0 (8), 2022 −9.7 (8).

The development sum is about +683 price bps. 2010 and 2011 alone are about +1,007, so 2012–2018 net to about −324. The 2011-08-09 meeting, front ZNU1, entry 2011-08-05, exit 2011-08-10, no month-end overlap and no payroll or CPI inside the window, is +237.2 net price bps. The entry is 15:00 on Friday 5 August 2011. That evening S&P downgraded the United States. The mark is one contract and the cost is 1.43 price bps, so it is not a splice or a unit error. It was not dropped: the pre-registration does not exclude it. The development average is an easing-year average with one downgrade window inside it.

Zero lower bound versus later development: 2010–2015 n = 45, mean net +10.14, t = 0.71; 2016–2018 n = 24, mean net +9.43, t = 1.30. The sign is the same on both sides of liftoff from the ZLB.

1.5-tick costs: development mean net +9.27, t = 0.966; validation +10.51, t = 0.949. The pre-registered pass uses one tick. The stress does not clear the development t ≥ 1 bar.

Drop meetings with an 08:30 payroll (`empsit`) or CPI release inside the window: development drops 20 and the remaining 49 average +19.82 (t = 1.55). Validation drops 4 and the remaining 27 average +5.14 (t = 0.41). Macro releases were a drag in development. The validation mean depends on those four meetings.

16:00 clock: development +10.11 (t = 1.027, n = 69), validation +11.83 (t = 1.155, n = 31), none excluded.

MDP2 split at the entry date 2015-11-19, when OHLCV can include spread-leg prints: on or before, n = 44, +10.96 (t = 0.76); after, n = 25, +8.01 (t = 1.18). Same sign.

### Conditioners (development, Holm with the 35 cells)

| id | contrast | n | means (high / low) | difference | HAC t | Holm p |
|---|---|---:|---|---:|---:|---:|
| H-F1 | SEP vs not | 35 / 34 | +10.77 / +8.99 | +1.77 | 0.12 | 1 |
| H-F2 | 2011–2018 press conference vs not | 32 / 32 | +4.58 / +8.11 | −3.52 | −0.23 | 1 |
| H-F3 | ZT 20-day trail > 0 vs ≤ 0 | 34 / 30 | +26.43 / −8.73 | +35.16 | 1.60 | 1 |
| H-F4 | month-end overlap vs not | 25 / 44 | −2.84 / +17.13 | −19.97 | −1.34 | 1 |

H-F2 drops 2010, so n = 64. H-F3 drops the five meetings without a 20-day trail, so n = 64. The largest contrast is H-F3: the drift is stronger when 2-year futures had already rallied into the meeting. Raw p = 0.109. Nothing in the conditioner set survives Holm.

### Multiple testing

39 H1 tests and 47 H2 tests, Holm within each family. No cell has Holm p below 0.05.

The best H1 development Sharpe is TN, window T..T+1, 15:00 clock: n = 24 (45 earlier meetings excluded because TN starts in 2016), mean net +16.49 price bps, NW t = 2.26, raw p = 0.024, Holm p = 0.93, per-event Sharpe 0.416. Deflated Sharpe (Bailey and López de Prado 2014) uses the cross-sectional variance of the 35 grid-cell Sharpes (0.0113) and n_trials = 35. DSR = 0.77, z = 0.74. That is not a 0.95 discovery, and the cell is a 24-meeting sample. The primary ZN cell has Sharpe 0.145, raw p = 0.303, Holm p = 1. ZN T−2..T+2 is mean net +13.00, t = 1.28, Holm p = 1.

The strongest H2 raw results are always-fade on ZT, which lost money in development: P+60 t = −3.01, raw p = 0.0026, Holm p = 0.119, hit rate 0.13; P+90 t = −3.15, raw p = 0.0016, Holm p = 0.077, hit rate 0.19. Fading a positive-correlation regime lost. That is not a fade to promote. Lookback 4 on ZN P+60 traded 28 meetings for −1.08 (t = −0.33). Lookback 12 traded 20 meetings for +5.93 (t = 1.43) and faded zero of them.

Exploratory, outside Holm. Always follow on all 32 development press conferences: +4.09 (t = 1.11). On the 26 dates the regime traded: +6.54 (t = 1.52), against the regime's +4.43 on those same dates. Always fade on all 32: −6.96 (t = −1.88). On the matched dates: −9.42 (t = −2.19). In validation, always follow is −7.04 (t = −1.33) and always fade is +4.21 (t = 0.80). The fade that would have made money in validation was not the causal rule, and its t-statistic is 0.80.

## (e) Data problems

- ZT has two ticks, 0.00390625 and 0.0078125. ZF is 0.0078125, ZN and TN are 0.015625, ZB and UB are 0.03125. Costs use the tick of the contract on the entry date. Within these six roots, `instrument_id` is not reused across symbols (count 0). Matching still required id, symbol and date. No expiry conflicts.
- The vendor gap on 2014-10-03 drops any hold that contains it. No primary H1 trade was dropped for it: all 69 and 31 filled. No primary trade crosses a long gap. No primary entry or exit sits on a degraded `dataset_condition` date.
- 71 regular sessions end before 13:00 and are not trading days. 22 trading days end before 15:00. One session is not regular (2018-08-05).
- `fomc_events.csv` against `fomc_dates.csv`. In the USMPD file and not in the Board file: 2019-10-04, 2020-03-15, 2020-03-19, 2020-03-31, 2020-08-27. In the Board file and not in the USMPD file: 2019-10-11, 2025-08-22. This study uses the USMPD file, as the pre-registration says. Scheduled statement times are only 12:30, 14:00 and 14:15. Scheduled press-conference times are only 14:15 and 14:30.
- Eight unscheduled actions are excluded because they cannot be known in advance: 2010-05-09, 2019-10-04, 2020-03-03, 2020-03-15, 2020-03-19, 2020-03-23, 2020-03-31, 2020-08-27.
- `configs/holdouts.toml` comments 32 validation meetings and 33 press conferences. The file `[fomc1]` and `fomc_events.csv` have 31 and 31. The study uses the file. Counts: 3 scheduled meetings before the development window, 69 development meetings of which 32 have a press conference, 31 validation meetings of which 31 have a press conference, 31 holdout meetings of which 31 have a press conference.
- 79 excluded rows: 3 H1 meetings before development, 8 unscheduled H1 rows, 6 H2 warm-up rows, 31 holdout H1 rows and 31 holdout H2 rows. No in-sample scheduled H1 meeting failed for price, tick or contract.

Median prices by root sat in (40, 250), and the development ZN cost sat in (0.4, 4) price bps. Both guards passed.

## (f) What I would change, and why

I would not trade H1 on this evidence, and I would not call `pending_holdout` a confirmation. The development t-statistic is 1.03 on the one-tick cost and 0.97 on the 1.5-tick cost. The pre-registration set the bar at 1.0 because a real effect of this size has low power (section 4 of the README: even the published average is only about t = 1.3 on 69 meetings). Clearing that bar by three hundredths, on a mean carried by 2010–2011, is the result the power calculation said a real effect might produce. It is also the result a few large windows can produce. The holdout is the test that distinguishes them.

I would keep August 2011 in the sample. Removing it after seeing +237 price bps would be a post-hoc cut. I would print it, and the year table, next to the mean.

I would ask the holdout to publish the non-overlapping slice beside the overall mean. Gate 4 passed in development (+17 price bps, t = 1.20 on 44 meetings). Validation's non-overlapping slice is +0.47 (t = 0.04 on 19). The overall validation pass is the 12 overlapping meetings at +28. If the holdout mean is positive only in the month-end overlap, the mechanism is the EOM-1 bid in that sample.

I would not retune H2. The lookback of 8 was too slow to fade the 2022 press conferences, and the lookback of 4 was worse in development (−1.08, t = −0.33). Always-fade in validation is +4.2 with t = 0.80, on a rule that uses the validation signs. The causal rule is rejected. A faster rule fit after seeing 2022 is a new pre-registration.

I would leave the secondary grid alone. The best cell is 24 TN meetings and a deflated Sharpe of 0.77. Holm does not pass any cell.

## (g) For the website

Since 2010, a long position in 10-year Treasury futures held from the afternoon two trading days before a scheduled FOMC statement until the afternoon after it made about 10 price bps per meeting in 2010–2018 and about 11 in 2019–2022, after a one-tick cost of about 1.4. That is roughly 1.6 bp of yield, close to the drift Sebastian Hillenbrand documented around FOMC days. Ordinary three-day holds away from FOMC meetings did not earn it, and in the first sample the profit was larger at meetings that did not overlap month-end. The statistical evidence is thin: the t-statistic is about 1.0, it slips under 1 if costs are a little higher, the early years and one August 2011 window dominate the average, and in 2019–2022 the profit sat in the meetings that overlapped month-end. A separate rule that tries to follow or fade the statement during the Chair's press conference made a small gain before 2019 and lost money after, because it kept following after the statement and the press conference started moving in opposite directions. Nothing here is cleared for trading until the 2023–2026 meetings, which this study could not see, are scored once.
