# L0 batch 33, futures lane, screen B (Claude, second implementation): SQZ-1 and FOMCSTIR-1

Run id `claude-r1-20261208`; code `run_b33b.py` (sha256 d8ce21f7...cfe8809), tests `test_run_b33b.py`,
outputs `results.json`, `trials.jsonl`. Written from the card text alone (screen A's folder never
opened). Aggregates only. (Report text returned by the screener, whose tool could not write `.md`
files; saved verbatim by Claude, the orchestrator.)

## Rulings (fixed before any return; full text in `run_b33b.py` RULINGS and `results.json`)
1. Seal: SQZ-1 reads spreads, settlements and OI only from the ROLL-2 extract (FND < 2023); security
   master, auctions, SOMA lending and basis/v1 filtered < 2023-01-01; guard raises. FOMCSTIR-1 reads
   nothing >= 2025-01-01. Tests assert both.
2. Windows: SQZ-1 by FND (dev 2010-06-07..2018-12-31, val 2019-2022, recent unread); FOMCSTIR-1 by T
   (dev, val, recent 2023-2024).
3. Units: bp of yield (STIR rate bp) per USD 3k DV01.
4. Costs: SQZ-1 spread-v1; stresses legged tick-v1, one spread tick per side; desk view desk-v1 4
   orders. FOMCSTIR-1 tick-v1 per leg; stresses tick-1.5, one tick per side. FOMC-1 proxy desk-v1.
5. Daily ledger: MTM from the same marks; half the cost on entry and exit sessions; CBOT business
   days, flat days included.
6. Statistics: event t (iid), floored daily t (max of iid, NW10, NW21), daily NW t; SQZ-1 also the
   FND-series NW t.
7. L0: floored t >= 2; 2 of 3 sub-periods > 0; gross >= 3x RT; validation MDE <= dev mean. Under 100
   dev trades: underpowered, both results reported.
8. Admission (batch 16 + recent > 0). SQZ-1 cannot be a candidate (ROLL-2 holdout protected).
   FOMCSTIR-1 enters only in FOMC-1's place.
9. Secondaries: Holm on dev floored-t p.
10. SQZ-1 marks and P&L: ROLL-2 definitions 1-8 (listed spread C1 mark, else settlement spread;
    FND-10 to FND-2 moved earlier when unmarked); convention check passed (median 0 ticks).
11. Signal at 15:00 FND-11; front OI with the latest publication before it.
12. CTD: card basket proxy (shortest eligible maturity) until 2017; basis/v1 survey CTD from 2018.
13. Par = summed accepted amounts to the signal day.
14. z vs the previous 12 rolls (>= 6); +-0.5 thresholds.
15. No roll dropped for FOMC (none overlaps).
16-17. S1 float (SOMA holdings within 14 days; missing -> not traded); S2 mean SOMA fee FND-16..FND-12.
18-21. FOMCSTIR-1: scheduled meetings; red pack forward positions 5-8 on T-2, fixed; GE dev, SR3
    val/recent; marks = last 14:00-14:59 bar else settlement; cost tick plus USD 2.50.
22. S1: ZQ of the month after T. 23. S2: 20-day ZT trend > 0 (results-informed).
24. Month-end overlap: T-1, T or T+1 in E-2..E. 25. FOMC-1 H1 and H1-ZT proxies (ZN 15:00 T-2 to
    T+1). 26. EOM-1 proxy correlations.

## Results
(cells: events, gross / net bp per event, event t / floored daily t)

| arm | development | validation | recent |
|---|---|---|---|
| SQZ-1 H1 | 115, -0.31/-0.53, -5.29/-3.47 | 84, -0.21/-0.37, -3.93/-2.91 | not read |
| SQZ-1 S1 | 57, -0.23/-0.35, -3.78/-2.55 | 61, -0.11/-0.25, -2.53/-2.16 | not read |
| SQZ-1 S2 | 2, -0.14/-0.20 | 4, +0.29/+0.15, 0.86/0.20 | not read |
| FOMCSTIR-1 H1 | 69, +0.88/+0.28, 0.30/0.30 | 31, +1.11/+0.51, 0.23/0.23 | 16, +10.67/+10.07, 1.94/1.88 |
| FOMCSTIR-1 S1 (ZQ) | 69, -0.04/-0.59, -4.33/-3.91 | 31, -0.38/-0.91, -1.23/-1.24 | 16, +1.25/+0.72, 0.82/0.77 |
| FOMCSTIR-1 S2 (ZT trend) | 36, +1.70/+1.10, 0.82/0.83 | 11, +2.39/+1.79, 0.82/0.83 | 6, +19.19/+18.59, 2.61/1.92 |

SQZ-1: FND-series t -3.91 (28 dates) dev, -3.16 (16) val. Long dev 96 (net -0.59), short 19 (-0.22);
long val 52 (-0.52), short 32 (gross +0.10, net -0.14). Unconditional long-spread gross is -0.27
(dev) and -0.24 (val) over all roots; ROLL-2's short ZN/ZB/UB reproduces at +0.099/+0.074 net.
Stresses dev H1: legged tick-v1 -0.79, one tick per side -0.68, desk view -0.39. Every root is
negative in both windows. Survey vs proxy CTD agree 74/120. Holm (dev): S1 0.02, S2 0.14 (both
negative). EOM-1 correlation -0.10 (MTM), 0.01 (booked).

FOMCSTIR-1 H1: long only. By year dev: 2010 +2.8, 2011 +6.0, 2012 -1.5, 2013 -1.3, 2014 -2.7, 2015
0.0, 2016 +1.6, 2017 0.0, 2018 -1.3; val 2019 +5.6, 2020 +1.8, 2021 -0.5, 2022 -4.7; recent 2023
+12.6, 2024 +7.5. Top-5 share: dev 3.97, val 5.25, recent 1.03. Stresses: tick-1.5 dev +0.03, one
tick per side -0.22. Month-end: dev non-overlap 44 +0.62 vs overlap 25 -0.31; val 19 -0.33 vs
12 +1.84. L0: floored t fails, sub-periods 2 of 3 pass, gross/RT 1.47 fails, MDE 2.75 > 0.28 fails,
69 < 100. Admission: dev and val mean > 0, but dev NW t 0.30 < 1, ex-best-5 < 0 in both windows and
year shares above the caps; EOM-1 daily correlation 0.09 (joint-active 0.63); recent net > 0;
book_candidate false. FOMC-1 H1 proxy per-meeting correlation: dev 0.83, val 0.86, recent 0.93;
pooled dev+val slope 0.71, intercept -0.97 bp (t -1.73), daily correlation 0.79. H1-ZT proxy:
pooled 0.48, intercept t -0.66. FOMC-1 proxy itself: dev +1.79 bp (t 1.35), val +1.98 (1.06),
recent +8.64 (1.89). Marks: 93% from bars (ZQ 87%), SQZ-1 92% listed C1.

## Decision
SQZ-1: rejected at L0 in development and validation (all arms negative; the scarcity signal goes
long the spread into the roll drift); not a book candidate (ROLL-2 holdout also protected).
FOMCSTIR-1: rejected at L0 and not admitted; it is FOMC-1's window on the red pack (per-meeting
correlation 0.81, no residual), with a strong 2023-2024 recent that FOMC-1 shares. S2 is
results-informed and not admissible on its own.
