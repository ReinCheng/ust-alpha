# ANN-1 round 1 (Grok)

Run `grok-r1-20261206`. Code SHA-256 `b36fe54212e4b65ca9854c64c02273791af4735a23f45f5b47515614e7ab6087`.
Decision cost `desk-v1` at USD 3,000 DV01 per order, two orders an event. Stress `tick-v1`.
Holdout 2024-01-01 through 2025-07-31 was not priced. Verdict: **rejected** on kill criterion 1.

## (a) What was done

H1 is long the release day's front ZN from the previous CME session's 15:00 mark to the release day's 15:00 mark. The mark is the close of the 14:59 New York bar. If that bar is missing, the mark is the last bar from 14:00 to 14:59 in the same session and contract (TSM-1 section 1). H1 never needed that fallback.

The return is \((P_{exit}/P_{entry}-1)\times 10^4/D\) yield bp, with \(D=6.3\) (ZN), \(4.1\) (ZF), \(13.5\) (ZB). A positive number is a futures rally. USD P&L is that yield bp times 3,000. Each hold uses one contract, the release day's front, including on the two days the front changed (`2012-06-01`, `2018-06-01`).

Events are Employment Situation (`empsit`), CPI (`cpi`) and PPI (`ppi`) days in the BLS 08:30 calendar. A day with two releases would be one event. This extract has no such day. Windows are by release date: development 2010-06-07 through 2018-12-31, validation 2019-01-01 through 2023-12-31.

Exclusions, applied to the release day: the FOMC-1 H1 hold (the second eligible session before a scheduled statement through the session after it, T−2 through T+1), any FOMC statement day in `configs/calendars/fomc_dates.csv`, and the last three eligible sessions of the month. An eligible session is one whose last bar on the session's own New York date starts at or after 13:00. The entry session is the previous CME session, a holiday half-session included. A missing 15:00 mark in the held contract is listed and dropped.

The non-release benchmark is the same ZN hold on every other CME session that is not an `empsit`, `cpi`, `ppi`, `eci` or `ximpim` day and is not excluded by that rule. The six secondaries are NFP only, CPI only, ZF, ZB, no exclusions, and the pre-release hold from 15:00 to the 08:29 bar close. They were scored on validation as frozen rules. Holm and the deflated Sharpe use development only.

Newey-West lag is \(\max(\lfloor 4(T/100)^{2/9}\rfloor, 2)\), Bartlett weights, variance normalised by \(T\), matched to a fixed sample and to statsmodels HAC with `use_correction=False`. The daily Sharpe puts the desk-net yield bp on the event's CME session and zero on every other CME session in the window, then multiplies by \(\sqrt{252}\).

The calendar of release days equals traded plus excluded plus listed drops: 488 = 427 + 53 + 8. Nineteen earlier H1 releases sit before 2010-06-07 and are outside the sample. Replacing every mark price, and separately replacing every price after each entry, leaves the event list, the exclusions and the positions unchanged. A finished hold's return is unchanged when only later prices are corrupted. Ticks were looked up by instrument id, symbol and date; all 427 H1 holds, and the ZF and ZB holds, matched the definition window. Front ticks are the CME outrights (ZN 1/64, ZF 1/128, ZB 1/32). One point is USD 1,000. The extract's `contract_multiplier` column is not used.

### Readings a second implementation might not share

- Amendment 1 names 2013-07-05 as a drop after a July 4 half-session. In this extract 2013-07-04 is not a CME session. The previous session is 2013-07-03, which has a 15:00 mark in the held contract, so the event is priced. 2019-07-05 is listed and dropped: 2019-07-04 is a half-session with no 15:00 mark. The registered rule decides both dates. The amendment's example does not match 2013.
- FOMC exclusions use the file's `date` column when the meeting label names another day.
- `first_seen` and `last_seen` are stored without a timezone. They are treated as UTC.
- Ninety H1 pairs exit and re-enter on the same mark (a PPI day and a CPI day on adjacent sessions). Each pair pays two round trips.
- The deflated Sharpe counts H1 and the six secondaries (7 trials). The benchmark is reported and is not a trial. Eight variants were evaluated.
- S6 pays the same desk round trip as H1. No threshold was estimated.

## (b) Results and kill criteria

| | development | validation |
|---|---:|---:|
| Events | 265 | 162 |
| Excluded / dropped | 39 / 4 | 14 / 4 |
| Mean gross (yield bp) | 0.496 | 0.274 |
| Mean desk net (yield bp) | 0.442 | 0.220 |
| Standard deviation (yield bp) | 5.47 | 7.56 |
| Newey-West t, net (lag 4) | 1.30 | 0.41 |
| Hit rate, net | 0.525 | 0.543 |
| Annualised daily Sharpe | 0.44 | 0.16 |
| USD per event at 3k DV01 | 1,325 | 660 |
| USD per year at 3k DV01 | 40,150 | 20,860 |
| Stress net (yield bp) | 0.269 | 0.044 |
| Stress Newey-West t | 0.79 | 0.08 |

The desk round trip is a few hundredths of a yield bp. The stress, one tick plus USD 2.50 per contract at the entry price, takes more of the mean and leaves both windows near zero on a t-statistic.

**Kill criterion 1 (development: mean net ≤ 0 or NW t < 1.5): reject.** The mean is positive. The t-statistic is 1.30.

**Kill criterion 2 (validation: mean net ≤ 0): does not fire.** The mean is +0.220 yield bp. Removing the best validation event, CPI on 2022-11-10 (+31.42 net), leaves +0.026. The leave-one-year-out t ranges from −0.23 (omit 2023) to 1.00 (omit 2022). The mechanical gate passes. The mean is one print wide.

**Kill criterion 3:** the holdout is not run. The verdict is rejected because criterion 1 fires.

Concentration, development: best 2011-07-08 NFP, +15.94 net; worst 2013-07-05 NFP, −19.90 net (the Wednesday-to-Friday hold across the missing July 4 session). Mean without the best is 0.383; without the worst, 0.519. Leave-one-year-out t runs from 0.61 (omit 2011) to 1.94 (omit 2012). The sign of the development mean survives every omitted year. The t-statistic clears 1.5 in only one of those nine omissions.

| year | n | net bp | NW t | year | n | net bp | NW t |
|---|---:|---:|---:|---|---:|---:|---:|
| 2010 | 16 | −0.41 | −0.28 | 2017 | 29 | 0.08 | 0.10 |
| 2011 | 34 | 1.95 | 2.08 | 2018 | 33 | −0.25 | −0.37 |
| 2012 | 31 | −1.19 | −1.05 | 2019 | 33 | −0.58 | −0.97 |
| 2013 | 31 | 0.00 | 0.00 | 2020 | 32 | 0.65 | 0.82 |
| 2014 | 30 | 1.88 | 2.50 | 2021 | 33 | 0.43 | 0.69 |
| 2015 | 31 | 1.33 | 1.18 | 2022 | 33 | −0.94 | −0.61 |
| 2016 | 30 | 0.08 | 0.09 | 2023 | 31 | 1.64 | 0.96 |

By series, desk net. Development: NFP 96 events, −0.066 (t −0.11); CPI 80, +0.506 (t 0.90); PPI 89, +0.932 (t 1.68). Validation: NFP 56, −0.696 (t −0.78); CPI 54, +0.738 (t 0.86); PPI 52, +0.669 (t 1.02). PPI is the strongest slice and was not its own secondary test.

Non-release benchmark, same cost. Development: 1,217 sessions, mean net −0.249 (t −1.88). Validation: 703 sessions, mean net −0.354 (t −1.77). Release minus non-release, Welch t, treating sessions as independent: development +0.691 yield bp (t 1.92, two-sided p 0.056); validation +0.575 (t 0.91, p 0.36). The desk cost is the same constant on both sides, so the difference equals the gross difference. Adjacent release days make the independence assumption slightly generous. This comparison is not a kill test.

The chart `h1_net.png` shows the same split. Release-day year means are large and positive in 2011, 2014, 2015 and 2023, and negative in 2012, 2019 and 2022. Non-release year means are mostly negative. The cumulative H1 path rises into 2016, goes flat through 2021, draws down in 2022 and recovers in 2023.

### Secondary family, development, Holm on one-sided normal p-values

| id | rule | n | net bp | NW t | p | Holm p | validation net | validation t |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| S1 | NFP only | 96 | −0.066 | −0.11 | 0.544 | 0.937 | −0.696 | −0.78 |
| S2 | CPI only | 80 | 0.506 | 0.90 | 0.184 | 0.768 | 0.738 | 0.86 |
| S3 | ZF | 265 | 0.455 | 1.48 | 0.070 | 0.417 | 0.198 | 0.33 |
| S4 | ZB | 265 | 0.344 | 1.02 | 0.154 | 0.768 | 0.306 | 0.68 |
| S5 | no exclusions | 304 | 0.299 | 0.95 | 0.171 | 0.768 | 0.304 | 0.56 |
| S6 | pre-release to 08:29 | 267 | 0.015 | 0.08 | 0.469 | 0.937 | 0.554 | 1.63 |

No secondary survives Holm. ZF is the closest development t-statistic, 1.48, and its validation t is 0.33. S6 is flat in development. Its validation t of 1.63 falls to 0.86 when 2020 is omitted, and the best S6 validation event is PPI on 2020-03-12. Validation did not choose a rule.

Deflated Sharpe of the H1 development daily series, across these 7 trials: daily Sharpe 0.028 (annualised 0.44), benchmark Sharpe after selection 0.017, DSR 0.69. The daily series is mostly zeros, so a per-event t of 1.3 is a small Sharpe.

Eight variants were evaluated. `trials.jsonl` has 32 rows (each variant, each window, net mean and Newey-West t), all `status=ok`.

## (c) Comparison with Savor and Wilson

Savor and Wilson, "How Much Do Investors Care About Macroeconomic Risk? Evidence from Scheduled Economic Announcements", *Journal of Financial and Quantitative Analysis* 48(2), 343–375, 2013. https://ideas.repec.org/a/cup/jfinqa/v48y2013i02p343-375_00.html

The figures below are the ones recorded in `research/signals/QUEUE_proposal_2026-12-03.md` section 19 from that paper: announcement minus non-announcement daily excess returns, 1961–2009, CPI, PPI, employment and FOMC days. Five-year +2.6 return bp (t 2.57), ten-year +3.4 (t 2.23), thirty-year +4.5 (t 2.02). Non-announcement days earn about zero. The proposal translates 3.4 return bp on a ten-year bond into about 0.4 yield bp.

This study's object is narrower. FOMC days are removed, the sample starts in 2010, and the decision unit is yield bp on the futures duration proxy. Translating the ZN gross with \(D=6.3\) puts the development release-day level at about 3.1 price bp and the release-minus-other difference at about 4.4 price bp. Validation's difference is about 3.6 price bp. The point estimate sits next to the paper's ten-year 3.4. The t-statistics do not: 1.30 on the level and 1.92 on the Welch difference in development, against their 2.23 on a sample that includes the pre-2000 years and FOMC days. Section 4 of the pre-registration said a t of 1.5 would need a premium about twice the published one, and that a failure would mean "not much larger than the literature". That is the result. Realised development volatility was 5.5 yield bp, a bit tighter than the 6–7 bp used in the power note, and the mean still landed on the published 0.4 yield bp.

In price bp the development gross lines up with maturity the way the paper's differences do: ZF about 2.0, ZN about 3.1, ZB about 5.0. In the decision unit, yield bp, ZF (0.46 net) is close to ZN (0.44) and ZB is smaller (0.34), because the duration scaling is larger at the long end. The secondary tests were pre-registered in yield bp. They do not establish a maturity gradient.

The paper's non-announcement days earn about zero. Here the non-release hold, after removing FOMC-window and month-end sessions, is negative in both windows (development t −1.88, validation t −1.77). The release-day long is the better of the two, and in development it is distinguishable from the non-release hold only at a Welch p of 0.056. That is the sense in which a premium is visible, and it is not the gate the desk set.

## (d) Data problems

Eight H1 days are listed and unpriced.

| release | entry session | reason |
|---|---|---|
| 2012-04-06 | 2012-04-05 | no 15:00 exit mark (Good Friday) |
| 2014-10-03 | — | no CME session in the extract |
| 2015-04-03 | 2015-04-02 | no 15:00 exit mark (Good Friday) |
| 2017-04-14 | — | no CME session (Good Friday) |
| 2019-07-05 | 2019-07-04 | no 15:00 entry mark |
| 2020-04-10 | — | no CME session (Good Friday) |
| 2021-04-02 | 2021-04-01 | no 15:00 exit mark (Good Friday) |
| 2023-04-07 | 2023-04-06 | no 15:00 exit mark (Good Friday) |

`2014-10-03` is an Employment Situation Friday with no session row. I do not have an explanation in the extract. It is counted as a drop, not omitted.

The benchmark has 100 development and 69 validation sessions without a 15:00 mark. They pair up: a half-session has no exit mark, and the next session has no entry mark. That is the registered drop rule applied to ordinary days. One development benchmark session has no front contract.

`fomc_dates.csv` dates an unscheduled row `2019-10-11` and labels the meeting October 4. The Employment Situation day `2019-10-04` is traded (+2.02 net). `2019-10-11` is an import-price release, outside H1. The file dates the March 15, 2020 unscheduled statement on `2020-03-23`, and the March 3, 2020 statement on `2020-03-03` with the label March 2. Neither `2020-03-03` nor `2020-03-23` is an H1 release day, so the label mismatch does not move the H1 set. `2020-03-06` (NFP, +16.66 net), `2020-03-11` (CPI) and `2020-03-12` (PPI) are traded.

Databento marks three H1 release dates as not `available` in `dataset_condition.parquet`: `2014-06-13`, `2019-01-15`, `2019-03-13`. They have marks and stay in the sample. The front contract on a roll day is the previous session's volume leader, and that volume is final at 17:00 New York, two hours after the 15:00 entry. Two of 427 holds are roll days. The pre-registration names the release day's front anyway.

Durations are the project's fixed proxies, not the cheapest-to-deliver duration that day.

## (e) What I would change in round 2

I would not add a variant. PPI's development t of 1.68 and S6's validation t of 1.63 were visible only after the family was scored. Promoting either one would be a new registration. The primary failed the gate the power note said it would fail if the premium was the published size.

If the same rule were rebuilt, I would keep the date column of the FOMC file, keep 2013-07-05 in the sample, and keep half-sessions as listed drops. I would add a Newey-West t on the release-minus-other difference as a reported diagnostic beside the Welch t. It would not become a kill criterion.

## (f) Plain language

Buying the ten-year Treasury future on the afternoon before a jobs, inflation or producer-price release, and selling it the next afternoon, made a small gain after costs from 2010 through 2018: about 0.44 yield bp a trade, roughly USD 1,300 at the desk's USD 3,000 of risk, and about USD 40,000 a year. That is the size of the premium in the 2013 paper, and the statistical evidence is weaker than the bar set before the test (t of 1.30 against a required 1.5). From 2019 through 2023 the average was still positive and much less reliable, and most of it is the inflation report of 10 November 2022. Days without these releases, once FOMC and month-end days are removed, lost money over the same years. The gap is suggestive and does not clear the test. The strategy is rejected. The 2024–2025 holdout was not looked at.
