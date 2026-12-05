# ANN-1 · The announcement-day premium in ZN: pre-registration

Written by Claude on 2026-12-04, before this project computed any unconditional close-to-close
return of release days for this purpose. Changes after this point go under "Amendments" with a date
and a reason; the original text stays.

Category: Macro events › Announcement premium (book C: one day). Study level **L1** (`PROCESS.md`
section 1; candidate card 19 in `QUEUE.md`), on the fast track (section 2a): Claude and Codex first,
Grok and Antigravity from `research/signals/pending_studies.toml`. The 08:30 holdout stays unspent.

```
name / family / version: ANN-1 / macro_event.announcement_premium / v1
lineage:        Savor and Wilson, "How Much Do Investors Care About Macroeconomic Risk? Evidence
                from Scheduled Economic Announcements", JFQA 48(2), 2013 (excess returns of bonds
                and equities concentrated on CPI, PPI, employment and FOMC days, 1958-2009);
                Lucca and Moench, JF 2015 (pre-FOMC drift, the FOMC counterpart, already FOMC-1's
                territory). Proposal: research/signals/QUEUE_proposal_2026-12-03.md section 19.
mechanism:      Investors demand a premium for bearing the risk of scheduled macro news; the
                premium is paid on the days the risk is resolved.
question:       Does holding ZN long from the 15:00 mark before an NFP, CPI or PPI release to the
                15:00 mark on the release day earn money after the desk's cost after 2010, and more
                than the same hold on other days?
target:         H1 (decides). Net P&L per event in yield bp per USD 3k DV01, and USD.
inputs+latency: ZN, ZF and ZB 1-minute bars (15:00 New York marks); the BLS 08:30 calendar
                (`ustalpha.studies.ann1.events()`, published in advance); configs/calendars/
                fomc_dates.csv (published in advance).
universe/time:  release days 2010-06 .. 2023-12.
landing shape:  book C, about 25 one-day trades a year after exclusions.
kill criteria:  section 7, fixed now.
```

## 1. Definitions

1. **Marks and returns** as in TSM-1 (`research/signals/TSM-1/README.md` section 1, items 1-2): the
   14:59 bar close of the front contract; single-contract returns in yield bp with D = 6.3 (ZN),
   4.1 (ZF), 13.5 (ZB). Each one-day hold is in one contract: the release day's front contract,
   entered at its 15:00 mark of the previous session (when the release day is the session the front
   switches, that is the new front, which trades the day before); an event without both marks in
   that contract is listed and dropped.
2. **Events.** Every release day of the Employment Situation (`empsit`), CPI (`cpi`) or PPI
   (`ppi`) in the calendar. A day with two of them is one event.
3. **Exclusions** (fixed now, so the sleeve does not double-count existing ones): an event is
   dropped if its release day is (a) inside FOMC-1 H1's hold, i.e. from the second eligible session
   before a scheduled statement through the session after it, or an FOMC statement day of any kind;
   or (b) one of the last three trading sessions of its month (EOM-1's hold ends on the last one).
4. **H1.** Long ZN at USD 3k DV01 from the 15:00 mark of the session before the release day to the
   15:00 mark of the release day. One entry and one exit order.
5. **Non-release benchmark.** The same 15:00-to-15:00 long hold on every other session that is not
   a release day of any series in the calendar (`empsit`, `cpi`, `ppi`, `eci`, `ximpim`) and is not
   excluded by rule 3.
6. **Costs (decision, `desk-v1`).** The desk's all-in cost per order at USD 3k DV01, two orders an
   event. **Stress (`tick-v1`):** one tick + USD 2.50 per contract per round trip. Event-time depth
   is thinner than normal (`PROCESS.md` section 3), but both orders are at 15:00, away from 08:30.

## 2. Windows (`configs/holdouts.toml`, `[ann1]`; by release date)

| window | dates | use |
|---|---|---|
| development | 2010-06-07 .. 2018-12-31 | design |
| validation | 2019-01-01 .. 2023-12-31 | confirm |
| holdout | 2024-01-01 .. 2025-07-31 | the 08:30 holdout of GK-112 and ATT-1: declared, not run at L1 |

Data: the ATT-1 extract (`data/studies/att1`, reader `ustalpha.studies.ann1`); every bar from
2024-01-01 on is physically absent.

**Prior exposure, stated now.** GK-112 studies measured the 08:30-09:05 reaction to these releases
(direction and size, not a long-only mean) and ATT-1 studies measured returns from the release day's
15:00 onward, both in development and validation; Claude has read that 2022-2024 release moves kept
going in their own direction. No study in this project computed the long close-to-close release-day
mean. No statistic of 2024-01..2025-07 release days was computed.

## 3. Statistics

Per window: events, mean gross and net per event (bp), NW t across events (lag
max(floor(4(T/100)^(2/9)), 2)), hit rate, annualised Sharpe of the daily series (zero on non-event
days, √252), best and worst event and the mean without each, leave-one-year-out t range, the stress,
USD per event and per year at USD 3k DV01; by year and by series (NFP, CPI, PPI).

**Benchmark (reported, not a test).** The non-release mean per session and the difference
release minus non-release (Welch t). Savor and Wilson's claim is the difference; the desk's question
is H1's net.

## 4. Power, written down now

About 200 development events after exclusions. ZN's daily yield change on release days has a
standard deviation of about 6-7 bp, so t ≥ 1.5 needs a mean of about 0.7 bp per event, against a
literature-implied 0.4 bp for a 10-year bond. Under-powered: a pass would need a premium almost
twice the published one, and a fail says little more than "not much larger than the literature".

## 5. Secondary family (development only; every variant counted; Holm)

1. NFP days only.
2. CPI days only.
3. ZF instead of ZN.
4. ZB instead of ZN.
5. No exclusions (rule 3 dropped).
6. Pre-release only: 15:00 the session before to the 08:29 bar close on the release day (one
   minute before the release; the drift-before-news form of Lucca and Moench).

6 tests. Reported, not counted: the stress, by year, by series, the benchmark.

## 6. Expectations written down now

Treasury futures rallied on average over 2010-2020 and sold off in 2022-2023, so the long hold's
mean is dominated by the trend of the sample; the non-release comparison removes most of that. The
premium in Savor and Wilson is strongest before 2000. 2022-2023 release days carried large selloffs
after hot CPI prints, so validation is likely negative. A flat development result is the most likely
outcome.

## 7. Kill criteria (fixed now)

1. **Development:** mean net per event ≤ 0 or NW t < 1.5 → reject.
2. **Validation:** mean net per event ≤ 0 → reject.
3. **L1 → L2:** if 1-2 pass, Grok and Antigravity study it blind from the same brief and a holdout
   is chosen then (the 08:30 holdout or a forward window), before any holdout data are read.

## 8. Process

`research/signals/PROCESS.md`: this file and `[ann1]` before any study; Claude and Codex study it
alone from `research/briefs/signal_ann1_study.md`; review; FINAL, `decision.json`, trials, registry,
page.

## Amendments

### Amendment 1 (2026-12-05, after round 1; results audit, finding M3): the registered drop rule binds

Section 1 item 1 says each hold is entered "at its 15:00 mark of the previous session" and that "an
event without both marks in that contract is listed and dropped". Convention C1 of `PROCESS.md`
section 2b (a session without a 15:00 mark is skipped, never a reason to drop an event) entered the
ANN-1 brief in commit bf41bbc, after both round-1 results had been seen, and the round-1 review used
it to decide between the two studies. A rule adopted after the results cannot decide this study
(`PROCESS.md`: a study keeps the rules frozen in its own pre-registration). **The pre-registered text
binds ANN-1:** the previous session of a release day is the previous CME session, a holiday
half-session included; if it has no 15:00 mark the event is listed and dropped. In round 1 this
drops two NFP events: 2013-07-05 (development) and 2019-07-05 (validation), each after the July 4
half-session. Codex's round-1 study already followed this reading; Claude's results are re-scored
under it in the review addendum (`review_r1.md`). Grok and Antigravity study it under this reading
(the brief is changed accordingly). C1 continues to apply to studies whose pre-registration adopts
it.
