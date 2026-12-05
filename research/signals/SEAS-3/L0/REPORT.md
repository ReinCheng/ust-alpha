# SEAS-3 · L0 replication on the GSW curve, 1972-2009: report

Run by Claude on 2026-12-05 with `seas3_l0.py` (results in `results.json`) under the rule fixed in
`README.md` before the run. The script parsed 12,667 curve rows from 1961-06-14 to 2009-12-31 and
stopped at the first 2010 row; no later row was parsed. 9,563 valid days; 456 holding months
(1972-01..2009-12). The Svensson 10-year yield from the fitted parameters equals the published
SVENY10 at every month-end mark (largest difference 0.0000 percentage points).

Units: bp of price (log excess return × 10^4) of a constant-maturity 10-year zero. On a 10-year zero,
1 bp of yield is about 10 bp of price. The monthly excess-return sd over 1972-2009 is 342 bp of price.

## Verdict: L0 passes

| gate (README section 3) | value | result |
|---|---|---|
| P1: 1972-2003 mean annual contrast > 0 and t ≥ 1.5 | +313 bp a year, t 1.80 | pass |
| P2: 2004-2009 mean > 0 | +458 bp a year (t 1.59) | pass |
| P3: 2005-2009 mean > 0 | +453 bp a year (t 1.29) | pass |

So the SEAS-3 futures pre-registration may be written (card 38 start-order note).

## Primary: long Sep-Nov, short Mar-May, 10-year zero, excess of the 1-month rate

| sample | years | mean A_y (bp/yr) | t (years) | per active month | NW t (monthly) | years > 0 | Sep-Nov mean xr | Mar-May mean xr |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1972-2009 | 38 | +336 | 2.20 | +56 | 2.39 | 66% | +88 | −24 |
| 1972-2003 | 32 | +313 | 1.80 | +52 | 1.95 | 63% | +92 | −13 |
| 2004-2009 | 6 | +458 | 1.59 | +76 | 1.79 | 83% | +67 | −86 |
| 2005-2009 | 5 | +453 | 1.29 | +76 | 1.58 | 80% | +85 | −66 |

Per active month, +52 bp of price in 1972-2003 is about **5 bp of yield** a month; +76 bp in
2004-2009 is about 7.6 bp. The card's development MDE for ZN was 4.2 bp of yield per active month,
so the size seen here is at, not well above, what the futures sample can detect.

By year (bp of price), 2004-2009: 2004 +481, 2005 −934, 2006 +835, 2007 +796, 2008 +970, 2009 +597
(mean without 2008: +355).

## What the numbers say, and what they do not

- **The contrast is mainly a fall gain in the paper's period.** In 1972-2003 Sep-Nov earned +92 bp a
  month and Mar-May lost only 13. In 2004-2009 both legs helped (+67 and −86).
- **The month pattern after 2004 is not the paper's October peak.** 2004-2009 means by month
  (bp of price): April −185 and May −126 (the trough holds), but September −17 and **October −88**;
  the autumn gain came from November (+305, mostly 2008) and August (+234, outside the rule). The
  sign test passed; the shape matched the paper only in spring.
- **Fragile in-sample t.** Leaving one year out of 1972-2003 gives t from 1.46 to 2.86 (dropping 1984,
  +2,692 bp, takes it under 1.5). By decade: 1970s t 0.80, 1980s 0.96, 1990s 1.75, 2000s 1.68; all
  four positive.
- **Month-end flat is weaker in the paper's period.** With the last three valid days of every month
  flat (the futures rule's analogue): 1972-2003 +185 bp a year (t 1.19), 2004-2009 +454 (t 2.00).
  About 40% of the 1972-2003 contrast sat in month-end days, which the futures H1 excludes (EOM-1's
  window). This lowers the expected futures effect (futures README, section 4).
- **Placebo is clean.** Long Dec-Feb, short Jun-Aug: −138 bp a year (t −1.31) over 1972-2009, negative
  in every split.
- **Construction does not drive it.** Raw returns (no financing) +333 (t 2.18); 7-year zero +255
  (t 2.12); 10-year par bond +248 (t 2.26), all 1972-2009.
- **Shift one month earlier** (Aug-Oct / Feb-Apr, card secondary 2): stronger in 1972-2003 (+342,
  t 2.27) but weak after 2004 (+214, t 0.93; 2005-2009 +90, t 0.38).

Limits: the GSW 10-year zero is a fitted, off-the-run curve point, not a traded bond; the 1-month
financing rate is an extrapolation of a curve fitted without bills (the raw-return line shows it does
not matter). 1972-2003 overlaps the paper's own sample (1952-2004 for the 2007 working paper; the
published sample is unverified), so P1 is a replication, not out-of-sample evidence; 2004-2009 is
six years and P2/P3 are sign checks with little power (README section 5).
