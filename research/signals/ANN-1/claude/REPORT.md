# ANN-1 · Claude round 1: the announcement-day premium in ZN

Run `claude-r1-20261204`, code `study.py` (sha256 in `trials.jsonl` and `results.json`), data: the
ATT-1 extract (`ustalpha.studies.ann1`; nothing from 2024-01-01 on). Decision cost `desk-v1` at
USD 3k DV01 per order, two orders per event; stress `tick-v1`. Every number below is per event in
yield bp per unit DV01 (× 3,000 = USD at USD 3k DV01) unless stated. Outputs: `results.json`
(everything), `events.csv` (one row per release day: dates, flags, status, position, derived
returns; no prices), `trials.jsonl` (20 records).

**Verdict: reject (kill criterion 1).** Development mean net +0.44 bp per event with NW t 1.30
(< 1.5) on 265 events. Validation is +0.16 bp (t 0.30) on 163 events.

## (a) What I did, and every deviation

Implemented the pre-registration as written:

- **Marks** (TSM-1 §1.1): close of the last bar starting 14:00-14:59 New York on the session's own
  date in the session's front contract (`is_front`). Every exit mark used is the 14:59 bar.
- **Holds** (TSM-1 §1.2): the 15:00-to-15:00 return of release day d is measured in d's front
  contract, from that contract's mark on the previous marked session to its mark on d,
  `1e4 (P_d/P_prev − 1)/D`, D = 6.3 (ZN), 4.1 (ZF), 13.5 (ZB). When the front switches on d the hold
  is in the new front, which traded (as the second contract) the day before; the entry and exit
  marks are asserted to be the same symbol and instrument id. No return spans two contracts.
- **Events**: every `empsit`, `cpi` or `ppi` release day in the windows (no day carries two of
  them in this calendar). **Exclusions (rule 3)**: (a) release days from trading day T−2 through
  T+1 around every scheduled FOMC statement, and every FOMC statement day of any kind
  (`statement`, `unscheduled_statement` in `configs/calendars/fomc_dates.csv`); (b) the last three
  trading days of each month. Trading days follow EOM-1 amendment 1 (more than 300 ZN bars, last
  own-date bar at or after 13:00).
- **H1**: long ZN at USD 3k DV01, two orders at the desk's cost; stress = one tick (of that
  contract on that date, looked up by instrument id + symbol + date) + USD 2.50 per contract, one
  round trip at the entry price.
- **Benchmark**: the same hold on every marked session in the windows that is no release day of
  any of `empsit`, `cpi`, `ppi`, `eci`, `ximpim` and not excluded by rule 3.
- **Secondary family** (development only, one-sided p from the NW t, Holm over 6): S1 NFP days,
  S2 CPI days, S3 ZF, S4 ZB, S5 no exclusions, S6 15:00 before to the 08:29 bar close.
- **Statistics**: NW t across events in date order, lag max(floor(4(T/100)^(2/9)), 2) (= 4 here);
  windows never pooled; deflated Sharpe across the 7 candidates (H1 + S1-S6; the benchmark is not a
  candidate).
- **Causality self-check** (passed): for each of the 481 entry sessions of a traded event of H1 or
  S1-S6, the close of every ZN, ZF and ZB bar starting at or after 15:00 on that session was
  replaced by random numbers and the event lists, rule-3 flags, statuses, entry sessions,
  contracts and positions of all 7 variants and the benchmark were rebuilt from the bars: all
  identical. Positive control: corrupting from the 14:59 entry bar changes the entry price (18
  events checked), so the check can fail.
- **Accounting** (asserted in code): development 308 release days = 265 traded + 39 excluded by
  rule + 4 data drops; validation 180 = 163 + 14 + 3.
- Two event returns (2010-06-17, 2022-11-10) were recomputed from raw bars by a separate snippet
  and match to 3 decimals.

Interpretations and deviations (none chosen after seeing results):

1. **"The session before"** = the previous *marked* session (TSM-1's grid convention; a Globex
   holiday half session is not a bond-market day). This changes one H1 event: 2019-07-05 (NFP),
   entered 2019-07-03 across the July 4 half session.
2. **Rule 3(a) includes T−2 as written** ("from the second eligible session before"), although
   FOMC-1's hold starts at T−2's 15:00 mark, so a T−2 release day's own hold does not overlap it.
   Four development release days are excluded only for this reason (2010-08-06, 2010-09-17,
   2011-08-05, 2012-03-09); none in validation. I kept the text.
3. Annualised Sharpe: daily series over the window's trading days, zero on non-event days, √252.
   USD per year = mean net × events per calendar year of the window.
4. The S6 pre-release mark falls back to the last bar 08:00-08:29 if the 08:29 bar is missing;
   the fallback was never needed.
5. Welch t of the benchmark difference treats events and sessions as independent (as
   pre-registered; it is reported, not a test).

## (b) Results and verdict on each kill criterion

**H1** (desk net at USD 3k DV01 per order)

| | development | validation |
|---|---|---|
| events (traded / excluded / dropped) | 265 / 39 / 4 | 163 / 14 / 3 |
| exclusions: FOMC 3(a) / month-end 3(b) / both | 38 / 3 / 2 | 14 / 0 / 0 |
| mean gross (NW t) | +0.496 (1.46) | +0.215 (0.40) |
| **mean net (NW t)** | **+0.442 (1.30)** | **+0.160 (0.30)** |
| median net | +0.34 | +0.70 |
| sd per event | 5.47 | 7.57 |
| hit rate | 52.5% | 54.0% |
| annualised Sharpe (daily, √252) | 0.45 | 0.12 |
| stress net (NW t) | +0.27 (0.79) | −0.02 (−0.03) |
| USD per event / per year at 3k | 1,325 / 40,977 | 481 / 15,692 |
| best event (date), mean without | +15.9 (2011-07-08), +0.38 | +31.4 (2022-11-10), −0.03 |
| worst event (date), mean without | −19.9 (2013-07-05), +0.52 | −18.1 (2022-08-05), +0.27 |
| leave-one-year-out NW t range | 0.61 to 1.94 | −0.36 to 0.84 |

By year (events, mean net): 2010 16, −0.41; 2011 34, +1.95; 2012 31, −1.19; 2013 31, 0.00;
2014 30, +1.88; 2015 31, +1.33; 2016 30, +0.08; 2017 29, +0.08; 2018 33, −0.25 · 2019 34, −0.84;
2020 32, +0.65; 2021 33, +0.43; 2022 33, −0.94; 2023 31, +1.64.

By series (events, mean net, NW t): development NFP 96, −0.07, −0.11; CPI 80, +0.51, 0.90;
PPI 89, +0.93, 1.68 · validation NFP 57, −0.85, −0.98; CPI 54, +0.74, 0.86; PPI 52, +0.67, 1.02.

**Non-release benchmark** (reported, not a test)

| | development | validation |
|---|---|---|
| sessions | 1,261 | 735 |
| mean net per session (NW t) | −0.19 (−1.47) | −0.39 (−1.86) |
| release minus non-release | **+0.63 bp, Welch t 1.76 (p 0.08)** | **+0.55 bp, Welch t 0.87 (p 0.39)** |

**Secondary family** (development, desk net, one-sided p, Holm over 6)

| test | events | mean net | NW t | p | Holm p |
|---|---|---|---|---|---|
| S1 NFP days | 96 | −0.066 | −0.11 | 0.544 | 0.919 |
| S2 CPI days | 80 | +0.506 | 0.90 | 0.184 | 0.768 |
| S3 ZF | 265 | +0.455 | 1.48 | 0.070 | 0.417 |
| S4 ZB | 265 | +0.344 | 1.02 | 0.154 | 0.768 |
| S5 no exclusions | 304 | +0.299 | 0.95 | 0.171 | 0.768 |
| S6 pre-release (to 08:29) | 265 | +0.019 | 0.10 | 0.460 | 0.919 |

None passes at 5% after Holm. Deflated Sharpe of H1 (development, 7 trials): per-event SR 0.081
against an expected maximum of 0.060, DSR 0.63.

**Kill criteria**

1. Development: mean net ≤ 0 or NW t < 1.5 → reject. Mean +0.44 > 0 but **t 1.30 < 1.5: reject.**
2. Validation: mean net ≤ 0 → reject. +0.16 > 0: would pass, but moot after 1 (and it rests on
   one event: without 2022-11-10 it is −0.03).
3. L1 → L2: not triggered.

**Overall: reject.**

## (c) Comparison with Savor and Wilson (JFQA 2013)

Savor and Wilson's claim is the *difference*: bond (and stock) excess returns are higher on CPI,
PPI, employment and FOMC announcement days than on other days. With FOMC days removed by design,
the difference here has the same sign in both windows, +0.63 bp (development) and +0.55 bp
(validation) per day, about 4 price bps on ZN, of the order of the pre-registration's
literature-implied 0.4 bp, but neither is significant (Welch t 1.76 and 0.87). The desk's question
is the absolute long hold, and there the premium is mostly offset by the negative drift of the
other days (−0.19 and −0.39 bp per session): once FOMC windows and month-ends are removed, the
remaining days of 2010-2023 lost money for a long ZN position, consistent with FOMC-1's finding
that the secular rally was concentrated around FOMC meetings. Two further points: S6 shows that
none of the release-day gain is earned before 08:30 (+0.02 of +0.50 gross), so this is a
resolution-day effect, not a Lucca-Moench-style pre-announcement drift; and NFP days, the largest
macro release, contribute nothing in either window (−0.07, −0.85), while CPI and PPI carry the
positive mean. That split is post hoc and the series tests are not significant.

The power note in the pre-registration holds: development has 265 events (more than the ~200
assumed) and an sd of 5.5 bp, so t ≥ 1.5 needs about 0.5 bp net. The measured +0.44 is close to the
literature size and just short of that bar: the result is "not distinguishable from a
literature-sized premium, not tradable at the gate", not evidence against the premium.

## (d) Data problems

- **2014-10-03 (NFP) is missing from the extract** (no session row, no bars) although it was a
  regular trading day: a data gap, listed as a drop.
- Good Friday: CPI on 2017-04-14 and 2020-04-10 (CME closed, no session) and NFP on 2012-04-06,
  2015-04-03, 2021-04-02, 2023-04-07 (abbreviated sessions ending about 11:15, no 15:00 mark):
  listed drops, as the pre-registration requires.
- 2018-08-05 is a one-bar Sunday session (artefact); 2020-06-30's data end at 10:10, so it is not a
  trading day under the 13:00 rule and June 2020's "last three trading days" become 25, 26 and 29
  June (no release day affected; the benchmark loses 2020-06-26). 2018-05-28 (Memorial Day) has a
  last bar at 13:00 and counts as a trading day (no effect on any rule here).
- 76 benchmark sessions (post-holiday days) and one H1 event span an unmarked session.
- Two H1 events sit on a front-switch day and are held in the new front. The median absolute ZN
  return on switch sessions is 4.6 bp against 3.1 bp otherwise; the entry mark of the new front is
  the second contract's last 14:xx trade on the day before, which may be stale. Two events cannot
  move the result.
- Largest absolute H1 gross: 31.5 bp (2022-11-10, the soft October 2022 CPI); verified from bars.

## (e) What I would change in round 2

- Nothing that rescues H1: the gate is missed on the pre-registered rule, and every variant that
  looks better (PPI only, CPI+PPI, post-08:30 only, ZF) was chosen by looking, so any of them is a
  new registration with a forward window, not a round-2 variant.
- If the question stays open, test Savor and Wilson's actual claim with more power: a pooled,
  DV01-weighted ZF/ZN/ZB release-day position against a matched benchmark (same weekday and
  week-of-month, ex FOMC and month-end), or a release-minus-adjacent-days spread that removes the
  sample's trend; and pre-register the series split (CPI/PPI versus NFP) before looking further.
- Repair the 2014-10-03 gap in the extract; mark switch-day entries at the second contract's
  settlement-window VWAP rather than its last trade, and report how many entry marks are not the
  14:59 bar.
- Decide explicitly whether rule 3(a) should start at T−1 (the first day FOMC-1 actually earns);
  four development events depend on it.

## (f) Plain-language summary

We asked whether buying 10-year Treasury futures at 3 p.m. the day before a jobs, CPI or PPI
report and selling at 3 p.m. on the report day makes money, as academic work on "announcement
premiums" suggests. Over 2010-2018 it made about USD 1,300 per trade at the desk's normal size,
but with so much day-to-day noise that the result could easily be luck (t 1.3 against a required
1.5), and in 2019-2023 it made almost nothing once a single huge rally day (November 2022 CPI) is
removed. Report days did beat ordinary days by about half a basis point, the size the literature
would predict, but ordinary days lost money for a long position, so the trade itself is not worth
running. The idea is rejected at this stage.
