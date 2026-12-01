# SEAS-2 study: Claude

## Round 1

Script `study.py` (reads only the all-hours extract and the public calendars), results
`results.json`.

## (a) What I did

The pre-registration as written: full CME sessions (at least 1,200 ZN bars, bars in the 18:00 and
16:00 hours; 1,926 development and 991 validation sessions), the traded contract (front, or second
from its first notice day), bucket returns from the open of each bucket's first minute to the next
bucket's, hours chosen on development only and held in the development sign, the desk cost per
bucket traded and the one-tick stress. H2: −sign(previous 15:00 → 08:19) held 08:20 → 15:00.

## (b) Results (desk cost, USD 3k DV01 per order; yield bp per session)

**H1, ZN hour book**: development selects 18:00, 21:00, 22:00, 02:00 (short) and 11:00 (|t| 2.1-3.4;
five trades a session).

| | sessions | gross a day (t) | desk net a day (t) | stress a day |
|---|---|---|---|---|
| development (in sample) | 1,606 | +0.260 (5.0) | −0.012 (−0.23) | −0.873 |
| validation | 991 | +0.045 (0.65) | −0.227 (−3.30) | −1.076 |

Kill criterion 1 fires (the selected book's development net ≤ 0) and criterion 2 fires
(validation net and stress ≤ 0): **H1 is rejected.** Even the hours chosen in sample earn about
0.05 bp a trade, the desk's round trip; out of sample the selection keeps one hour of five.

**H2, overnight reversal** (ZN, 08:20 → 15:00): development +0.020 bp a day (t 0.22), validation
−0.178 (t −1.33): **rejected.**

## (c) Evidence

The overnight drift of equity index futures (Boyarchenko, Larsen and Whelan 2023) has no stable
counterpart in Treasury futures here: hour-of-day means chosen on 2010-2018 mostly vanish in
2019-2022.

## (d) Family and conditioners

- **42 books** (6 contracts × 60 or 30-minute buckets × |t| ≥ 2 or 3, and 18 overnight-reversal
  variants): **none is positive in validation at both the desk cost and the stress**; the best
  validation desk net is +0.017 bp a day (ZF, 30-minute buckets, |t| ≥ 3: the 12:30 bucket alone,
  t 0.68), and the one-tick stress is negative for every book.
- **One hour persists**: ZN 18:00-19:00 (the Globex reopen), long: development +0.045 bp (t 2.4),
  validation +0.094 bp (t 3.2), gross. It is one of 23 hours, it pays the desk cost by about
  0.04 bp, and it loses at one tick (overnight fills at the reopen are the least certain). An
  exploratory lead only.
- **21:00-22:00 New York** (Tokyo late morning) is selected in development for ZN, ZF, TN, ZB and
  UB; in validation it is small and positive gross, negative net.
- **Conditioners** (two-sided, H1 book's development days): 08:30 release days +0.166 vs −0.061
  (t 2.1, one of five tests), FOMC days, month ends, Mondays and volatility no different.

## (e) Data problems

None that change a number. Sessions with missing first or last hours (holidays, early closes) are
excluded by the pre-registered rule.

## (f) How far it can be pushed

Hour-of-day drift in Treasury futures is a few hundredths of a bp per hour at most, and most of what
looks significant in one period does not survive the next. The 18:00 reopen hour is the only
candidate; it would need executable overnight quotes and a forward test before anyone trades it.

## (g) Plain-language explanation

We looked at every hour of the Treasury futures day and night, picked the hours that rose or fell
most reliably in 2010-2018, and checked them on 2019-2022. Only one held up, the first hour after
the evening reopen, and it earns less than one tick. Overnight moves do not reverse during the US
session either.
