# L0 batch screen 9 (Claude): AUC-3 and REL-1

Cards and rules: `research/signals/L0/batch_2026-12-07_evt.md` (binding). Extract `l0b9`, development
sessions 2010-06-07..2018-12-31 only. Run `claude-r0-20261207`, cost `desk-v1` at USD 3k DV01 per
order (two orders a trade). Code `screen_evt.py` (tests `test_screen_evt.py`, 17 synthetic tests);
numbers `results_evt.json`; trials `trials_evt.jsonl`. Screened independently of Codex.

**Verdict: both cards stop at L0.** No arm passes any L1 rule except REL-1 S1's sub-period sign
(2 of 3). AUC-3 H1 and S2 are significantly negative (net t -2.36, -2.50).

## Results (yield bp per trade)

| Arm | Events | /yr | Gross | Net | Hit (net) | NW t gross | NW t net |
|---|---:|---:|---:|---:|---:|---:|---:|
| AUC-3 H1 | 575 | 67.1 | -0.112 | -0.157 | 0.444 | -1.68 | -2.36 |
| AUC-3 S1 | 494 | 57.6 | 0.000 | -0.046 | 0.478 | 0.00 | -0.58 |
| AUC-3 S2 | 271 | 33.0 | -0.173 | -0.218 | 0.421 | -1.98 | -2.50 |
| REL-1 H1 | 286 | 33.4 | -0.114 | -0.168 | 0.441 | -0.84 | -1.24 |
| REL-1 S1 | 36 | 4.2 | 0.023 | -0.032 | 0.472 | 0.05 | -0.07 |
| REL-1 S2 | 286 | 33.4 | -0.120 | -0.159 | 0.448 | -1.02 | -1.36 |

| Arm | 2010-12 n: net (t) | 2013-15 | 2016-18 | Largest event share | Ex-best-5 net (t) | MDE dev | 4y n | MDE 4y |
|---|---|---|---|---|---|---:|---:|---:|
| AUC-3 H1 | 174: -0.287 (-1.93) | 200: -0.127 (-1.16) | 201: -0.074 (-0.87) | n/a (1.2%) | -0.205 (-3.25) | 0.181 | 268 | 0.265 |
| AUC-3 S1 | 147: +0.158 (0.77) | 171: -0.245 (-2.39) | 176: -0.023 (-0.24) | n/a (1.4%) | -0.102 (-1.43) | 0.202 | 231 | 0.296 |
| AUC-3 S2 | 75: -0.242 (-1.23) | 96: -0.241 (-1.49) | 100: -0.179 (-1.70) | n/a (2.5%) | -0.299 (-3.29) | 0.272 | 132 | 0.390 |
| REL-1 H1 | 81: -0.009 (-0.04) | 108: -0.139 (-0.70) | 97: -0.332 (-1.37) | n/a (1.6%) | -0.279 (-2.20) | 0.380 | 133 | 0.557 |
| REL-1 S1 | 12: +0.486 (0.81) | 10: -1.165 (-2.67) | 14: +0.335 (0.42) | n/a (9.4%) | -0.742 (-2.51) | 1.131 | 17 | 1.655 |
| REL-1 S2 | 81: -0.051 (-0.27) | 108: -0.100 (-0.54) | 97: -0.316 (-1.47) | n/a (2.2%) | -0.251 (-2.26) | 0.326 | 133 | 0.477 |

Largest-event share of total net is undefined because every total is negative; the bracket is the
largest |net| share of the sum of |net|. MDE = 2.80 x sd / sqrt(n).

## L1 rules

Every arm fails net t >= 2, gross >= 3x round trip, and four-year MDE <= mean net. Same sign in 2
of 3 sub-periods holds only for REL-1 S1; AUC-3 S1 has 1 of 3, the others 0 of 3.

## Counts

AUC-3: 592 auctions in development; 17 FOMC, 0 early close, 0 roll day excluded; 575 eligible (ZT
92, ZF 184, ZN 197, UB 102). S1 drops 81 zero reactions. S2: 24 lack history, 280 not above the
median. REL-1: 445 dates; 2 early close, 17 FOMC, 3 roll days excluded; 423 eligible: 286 agree,
36 disagree, 99 neither, 2 missing. No fill close missing anywhere.

## Judgment calls

1. Dealer-share history: 1 PM nominal rows from 2009, including FOMC-day auctions; same-day
   11:30 AM rows excluded.
2. D = dealer / (total - SOMA).
3. S2: the previous 24 are strictly earlier-dated eligible auctions; "above" is strict.
4. Fill fallback never reaches before the signal (08:35 exact bar only).
5. Roll days excluded for every root an event reads.
6. Early close = last bar before 15:00 New York, from `sessions.parquet`.
7. FOMC = statement and unscheduled-statement rows.
8. REL-1 needs all four reactions.
9. MDE factor 2.80, as the card says.
10. Sub-period sign read as mean net > 0.
11. Events a year over 8.57 years (S2: 8.22).

None can change a verdict: every mean net is negative.

## Note on AUC-3's sign

After a high dealer share the sector rallied from 13:05 to 14:55, the opposite of the card's
mechanism. This is descriptive only; the reversed rule is not an arm, and its gross (+0.112 bp for
H1) is below 3x the round trip.
