# L0 batch 12 screen (Claude): J1 GAP-1 and J2 HOL-1

Cards J1, J2 of `research/signals/L0/batch_2026-12-07_b12_clocks.md`. Code `screen_b12.py` (10 tests in
`test_screen_b12.py`), numbers `results.json`, records `trials.jsonl` (246 rows, 14 candidate ids, all
valid under `ustalpha.decisions.validate_trial`), figures `fig1_impulse_paths.png`, `fig2_by_year.png`.
Written by a Claude agent; saved by Claude (the agent's harness could not write report files).

**Verdict: both cards fail the pass rule and stop at L0.** GAP-1 H1: +0.065 bp gross (1.2x round trip),
net t +0.07. HOL-1 H1: +0.101 bp gross (1.9x), net t +0.13. No secondary survives Holm. The only large
gross number (HOL-1 early closes, +0.62 bp, net t 1.64, Holm p 0.31) comes from four sessions: two Good
Friday payroll mornings, the Sandy close and Memorial Day 2018.

Units: yield bp per trade per USD 3k DV01 (`ta/engine.py` duration proxies), desk-v1 at USD 3k DV01 per
order, one order in and one out; NW t lag 5 on the trade series in time order; development
2010-06-07..2018-12-31 only.

## (a) What I did; readings and deviations

- Bars named by New York start minute ("the 08:20 bar" = 08:20-08:21, known at 08:21). Entry = close of
  the 08:21 bar; H1 exit = close of the 11:00 bar. A missing named bar skips the trade (counted); the
  forward fill is used only for impulse-path clocks. Front contract from `rolls.parquet`; only bars on the
  session's own New York date from 08:00 on (none earlier are needed).
- J1 closure session: the calendar day before s had no ZN bar starting 08:20-15:00. Reading: literally,
  "previous weekday" would drop every Monday; the card's parenthesis and its count of ~470 need the
  calendar-day reading. 460 closure sessions (441 Mondays, 19 after a weekday closure).
- J1 gap: reference = close of the last bar starting <= 15:00 of the previous session with New York bars
  (always the 15:00 bar except after early closes). Skipped and counted: roll inside the gap (13), a
  vendor-gap day inside (1), no 08:20 bar (2).
- J1 threshold: median |g| of the previous 250 sessions with a defined gap (every kind, strictly
  before). First signal mid-2011, hence 204 H1 trades against the card's ~235. Side: futures sign(g)
  (yields rose -> buy).
- J1 secondaries: (a) every non-closure session; (b) ZF and (c) ZB use ZN's closure set but their own
  gap, threshold and trade; (d) 15:00 bar exit (11 13:00-close holidays skipped); (e) all closure
  sessions from the extract start (its rate and MDE use that span).
- J2 events: next Mon-Fri day has no ZN bar 08:20-15:00 (32 full-closure eves) or the last ZN bar starts
  before 15:00 (60 early closes); 5 are both, so 87 events and 86 trades. (a) and (b) are the two
  conditions as written and overlap; the exclusive split is in the diagnostics.
- Stress: one tick (ZF 1/128, ZN 1/64, ZB 1/32, checked against the data) + USD 2.50 per contract per
  round trip, contracts = 3000 / contract DV01 at entry.
- Validation MDE: 2.0 x sd(net per trade) / sqrt(development trades per year x 4), the rate taken over
  the span in which the variant could trade (PROCESS section 1). The 2.8x (80% power) version is in
  results.json; the verdict is the same.
- Holm: two-sided normal p of net NW t, within each card.
- Causality self-check: every J1 decision rebuilt from raw bars with every bar closing after 08:21
  replaced by noise (ZN 2,165, ZF 2,165, ZB 2,164) and, for every 4th ZN decision, with those bars
  dropped (542): closure flag, g, threshold and side bit-identical. J2: the 87 event sets re-derived from
  corrupted bars, unchanged. J2 uses bar existence (the exchange calendar), known in advance except the
  2012-10-29 Sandy close (sensitivity below).
- Records: this folder's trials.jsonl only (brief restricts writes). Diagnostics are logged as
  Dlate/Dopen/Dnosandy. top5_share_of_net is logged as status failed where total net <= 0 (undefined).

## (b) Results

### J1 GAP-1: fade the reopening gap after a closure, ZN 08:22-11:01

| variant | n | gross | gross t | net | net t | gross/RT | stress net | sub net 10-12/13-15/16-18 | Holm p |
|---|---|---|---|---|---|---|---|---|---|
| **H1 ZN** | 204 | +0.065 | +0.42 | +0.010 | **+0.07** | 1.19 | -0.163 | -0.558/+0.244/+0.072 | - |
| (a) control | 727 | -0.018 | -0.20 | -0.072 | -0.80 | -0.33 | -0.245 | +0.015/-0.007/-0.183 | 1.00 |
| (b) ZF | 198 | -0.036 | -0.29 | -0.076 | -0.62 | -0.91 | -0.233 | -0.502/+0.015/+0.034 | 1.00 |
| (c) ZB | 185 | +0.074 | +0.45 | +0.045 | +0.27 | 2.52 | -0.079 | -0.365/-0.147/+0.500 | 1.00 |
| (d) exit 15:00 | 193 | +0.136 | +0.57 | +0.082 | +0.34 | 2.51 | -0.091 | -0.410/+0.278/+0.134 | 1.00 |
| (e) no filter | 433 | +0.053 | +0.46 | -0.002 | -0.02 | 0.97 | -0.175 | -0.056/-0.098/+0.140 | 1.00 |

H1 pass rule: net t >= 2 fail; sign 2 of 3 pass; 2016-18 positive pass; gross >= 3x RT fail; MDE 0.48
(about 108 expected validation trades) <= mean +0.010 fail. **FAIL.**

- Gross by sub-period: -0.503 / +0.298 / +0.127 (n 41/77/86). Gross by year: 2011 -1.10, 2012 -0.04,
  2013 +0.38, 2014 +0.28, 2015 +0.23, 2016 -0.28, 2017 +0.28, 2018 +0.36. Regimes: 2010-15 net -0.035
  (t -0.15), 2016-18 +0.072 (t +0.37).
- Concentration: top 5 = 15.4x net, 2.5x gross; without 2018 (best year) net -0.046 (t -0.28); LOYO
  -0.046..+0.123; without the best 1% -0.076.
- Impulse path (gross from fill, 15..150 min): +0.03 +0.09 +0.06 -0.00 -0.02 -0.01 +0.03 -0.02 +0.06
  +0.11; exit +0.065; band about +-0.3. Before entry the fade side has lost the gap by construction
  (mean |g| 3.3 bp); the delay minute adds +0.019 (t 1.33). Held to 15:00 it drifts to +0.2-0.3 inside
  its band.
- Closure minus control gross +0.083 (Welch t 0.41). Entry one bar later: net +0.011, t +0.07. Absent
  2013-14 holidays treated open: 199 trades, gross +0.152, net t +0.56.
- EXPLORATORY (asked for; not a test): the regression of the 08:21-11:00 yield change on g gives slope
  -0.006, HAC t -0.16 on closure sessions (n 442) and -0.031, t -1.32 on ordinary sessions. Found by
  looking: on closure sessions yields fall whatever the gap's sign (g>0 -0.51, t -3.16; g<0 -0.38,
  t -2.11; all -0.44, t -3.65), decaying -0.87 / -0.37 / -0.13 (t -0.8) by sub-period; ordinary
  sessions -0.06 (t -0.95).

### J2 HOL-1: long ZN 08:22 to the last bar <= 15:00

| variant | events | n | gross | gross t | net | net t | gross/RT | stress net | sub net | Holm p |
|---|---|---|---|---|---|---|---|---|---|---|
| **H1 ZN** | 87 | 86 | +0.101 | +0.27 | +0.047 | **+0.13** | 1.86 | -0.127 | +0.030/-0.204/+0.304 | - |
| (a) early close | 60 | 59 | +0.621 | +1.79 | +0.566 | +1.64 | 11.4 | +0.393 | +0.690/+0.932/+0.182 | 0.31 |
| (b) closure eve | 32 | 32 | -0.728 | -1.17 | -0.783 | -1.25 | -13.4 | -0.956 | -1.986/-1.268/+1.017 | 0.42 |
| (c) ZB | 87 | 82 | +0.163 | +0.59 | +0.133 | +0.49 | 5.52 | +0.005 | +0.138/-0.005/+0.262 | 0.63 |

H1 pass rule: t fail; sign 2 of 3 pass; 2016-18 positive pass; gross fail; MDE 0.91 (about 40 expected
trades) vs +0.047 fail. **FAIL.**

- Events per year (early / eve / both / total): 2010 5/1/0/6, 2011 7/3/0/10, 2012 9/3/1/11,
  2013 2/9/1/10, 2014 6/5/1/10, 2015 9/2/1/10, 2016 7/3/0/10, 2017 7/3/0/10, 2018 8/3/1/10. Dates in
  results.json.
- Early closes are mostly US holidays themselves: 41 end at 13:00 (MLK, Presidents, Memorial, July 4,
  Labor Day, Thanksgiving: Globex open, cash closed), 14 are 13:15 half days, 4 others (2012-04-06,
  2015-04-03 Good Friday payrolls, 2012-10-29 Sandy, 2018-05-28). Eves: Dec 23/24/30/31, Thursday before
  Good Friday, 2012-11-21, 2018-12-04, and in 2013-14 the Fridays before the absent holidays.
- Gross by year: 2010 -0.85, 2011 +0.29, 2012 +0.41, 2013 -1.62, 2014 -0.43, 2015 +1.45, 2016 -0.17,
  2017 +0.32, 2018 +0.93. Regimes: 2010-15 net -0.091 (t -0.17), 2016-18 +0.304 (t +1.07).
- Concentration: top 5 = 9.1x net, 4.3x gross; without 2015 (best year) net -0.131 (t -0.34).
- Impulse path: about +0.27 by 15 minutes, flat to about 10:30, then down to +0.10 at exits; band about
  +-0.6.
- Exclusive split: early only n 54 gross +0.59 (net t 1.57); eve only n 27 -1.03 (t -1.77); both n 5
  +0.92. Exploratory, post-hoc split of the early closes: holidays n 41 +0.33 (t 1.67); half days n 14
  -0.10; 4 others +6.15 (t 4.0); the remaining 55 average about +0.22. Absent holidays treated open:
  78 trades, net t +0.43. Without Sandy: 85 trades, net t +0.13.

## (c) Data problems

1. 2014-10-03 (payroll Friday) is missing for ZT ZF ZN ZB while ES, CL, 6E and GE trade: a vendor gap,
   skipped (1 J1 gap, 1 J2 eve).
2. Eight 2013-14 holiday sessions (2013-01-21, 02-18, 05-27, 07-04, 09-02, 11-28, 2014-01-20, 02-17) are
   absent from every GLBX root; other years trade them until 13:00. Closure or vendor gap is not
   decidable. Applied literally, with a sensitivity treating them as trading; verdicts unchanged.
3. 2018-12-31: next weekday outside the extract; excluded.
4. Stray single bar stamped session 2018-08-05 (Sunday): no effect.
5. Missing named bars: 2 closure sessions without 08:20; 11 without 15:00 (13:00 holidays, variant d);
   1 ZN and 5 ZB J2 events without the entry or exit bar.
6. Some Friday sessions before 2015 end at 16:14: irrelevant (both cards stop by 15:00).
7. Ticks match the CME specification (checked in code).

## (d) Round 2

None earned. GAP-1: no gap-size or gap-sign relation on any root or exit (slope t -0.16); retuning
would be search. The Monday-morning rally (-0.44 bp, t -3.65) is exploratory, decays to -0.13 (t -0.8)
in 2016-18 and would need its own card with a weak prior. HOL-1 mixes three clocks: US-holiday sessions
with cash closed (+0.33, t 1.67, about 5 a year), half days, and full-closure eves (negative, -1.03).
A round 2 would separate them, but at about 5 events a year the MDE stays near 1 bp; payroll Good
Fridays (2012, 2015, 2021) are calendar accidents and must be excluded explicitly.

## (e) Plain language

**GAP-1.** After a weekend or a holiday ZN often opens New York trading away from Friday's 3 pm price.
The idea was that this move, made while US traders were away, is partly undone by late morning. It is
not: fading big gaps made about 0.07 bp per trade before costs and nothing after, the gap's size and
direction predict nothing, and the same rule on ordinary days does no worse. Bonds did tend to rise on
Monday mornings whatever the weekend did, mostly in 2010-12, but that was found by looking and has
faded.

**HOL-1.** The idea was that bonds rise before a market holiday or on a short trading day. Over 86 such
days, buying in the morning and selling at the close made about 0.1 bp before costs and almost nothing
after. The positive part comes from US holidays when futures trade with the cash market shut, and above
all from two payroll Good Fridays and the Sandy close; the ordinary day before a full closure lost
money. Too few events and too much luck: closed at L0.
