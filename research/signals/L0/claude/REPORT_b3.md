# L0 batch screen 3: THR-2 (Claude)

Run `claude-r0-20261206`, 2026-12-06. Card: `research/signals/L0/batch_2026-12-06c.md` (rules from `batch_2026-12-06.md`). Extract `l0b1`, development sessions 2010-06-08..2018-12-31, ES and ZN only. Code `screen_b3.py` (sha256 9461432a42e2…; marks, returns, statistics, rules and impulse path imported from `screen.py`, whose hash is also in `results_b3.json`), tests `test_screen_b3.py`, numbers `results_b3.json`, every number in `trials_b3.jsonl` (174 rows; candidates `THR-2/H1/l0b3`, `THR-2/S1/l0b3`, `THR-2/S2/l0b3`). ZN yield bp per trade at USD 3k DV01 per order; net = gross minus two desk-v1 orders; Newey-West lag = hold (1 for H1 and S1, 3 for S2).

**Verdict: THR-2 stops at L0.** H1 net +0.64 bp, t 0.37 (N 19); validation MDE 4.58 bp.

## Method (as the card; readings stated, not tuned)

- 15:00 mark = close of the 14:59 New York bar, else the last bar of 14:00..14:59 (batch-1 rule).
- Portfolio: on sessions with both ES and ZN marks, w' = w(1+r_ES) / (w(1+r_ES) + (1−w)(1+r_ZN)), from w = 0.6 at the first such session. A contract change in a leg is a zero step. A session without both marks is off the calendar, so the weight carries over it. Crossing: |w' − 0.6| > 2 pp (strict); the weight then resets to 0.6. No calendar reset.
- Month-end exclusion: the last three sessions of each calendar month on the exchange calendar (every session with any ES or ZN bar). Excluded crossings still reset.
- H1: long ZN when w' is above the band, short below; 15:00 to the next ZN 15:00 mark, one contract only. S1: 1 pp band (its own simulation). S2: H1 held for three ZN-marked sessions.

## Event count

| band | card pre-count | crossings before exclusion | month-end excluded | after |
|---|---|---|---|---|
| 2 pp (H1) | 25 | 21 | 2 | **19** (13 stock above, 6 below) |
| 1 pp (S1) | 96 | 100 | 12 | 88 (52 above, 36 below) |

The screen's counts do not reproduce the card's (21 vs 25; 49 vs 45 at 1.5 pp; 100 vs 96). Chaining the raw price change across contract changes (forbidden by the card; counted only to reconcile) gives 30, 57 and 107, so that is not the card's method either. The difference is in the pre-count, not in the rule as written. No H1 entry or exit was lost to a roll. 17 of 19 H1 crossings had a zero roll step somewhere in their drift chain (quarterly rolls; crossings come about every 4.5 months).

## H1 (2 pp band, one session, ZN)

| | N (N_eff) | gross | net | NW t net | hit | 2010-12 / 2013-15 / 2016-18 net (N) |
|---|---|---|---|---|---|---|
| H1 | 19 (19) | +0.69 | +0.64 | 0.37 | 0.68 | −3.35 (6) / +4.68 (5) / +1.09 (8) |

- sd net is 6.83 bp; gross is 12.7x the desk round trip; USD +1,906 per trade net.
- Largest single day = 124% of the net total (the net total is about 12 bp, and one day carries more than all of it).

**Validation MDE** (t 2.0) = 2 × 6.83 / sqrt(expected N), using the development event rate after the exclusion: 19 / 8.57 years = 2.22 a year.
- Expected N 8.9 in 2019-2022 (decides, as in batch 1) gives **4.58 bp**.
- Expected N 11.1 in the card's five years 2019-2023 gives 4.10 bp.
- Both are far above the +0.64 mean. The card forecast 2.8 bp at about 15 events.

Impulse path (mean cumulative ZN yield bp in the trade direction, 95% band; N 19, 18 from +8):

| session | +1 | +2 | +3 | +4 | +5 | +6 | +7 | +8 | +9 | +10 |
|---|---|---|---|---|---|---|---|---|---|---|
| mean | +0.69 | +1.22 | −0.75 | −1.98 | −2.77 | −3.07 | −4.38 | −5.07 | −6.29 | −6.49 |
| band | −2.4..+3.8 | −2.3..+4.7 | −5.4..+3.9 | −8.2..+4.2 | −9.6..+4.1 | −9.9..+3.8 | −11.7..+2.9 | −12.8..+2.7 | −14.8..+2.2 | −15.0..+2.0 |

No session's band excludes zero. After +2 the path drifts against the trade, not toward the bond rise the paper reports.

Rules:
- net t >= 2.0: **fail** (0.37)
- same sign in 2 of 3 sub-periods: pass (2 of 3 positive)
- gross >= 3x round trip: pass (12.7x)
- validation MDE <= development mean: **fail** (4.58 vs 0.64)

## Secondaries (declared; not a pass route)

| | N | gross | net | NW t net | 2010-12 / 2013-15 / 2016-18 net | val. MDE (4 y) | rules failing |
|---|---|---|---|---|---|---|---|
| S1 1 pp band | 88 | +0.54 | +0.48 | 0.75 | +0.65 / +0.55 / +0.21 | 1.76 | t, MDE |
| S2 H1 held 3 sessions | 19 | −0.75 | −0.80 | −0.26 | −9.40 / +5.38 / +1.78 | 6.94 | t, gross, MDE |

S1 is positive in all three sub-periods but its mean is about a quarter of its own MDE. S2's largest-day share cannot be computed because its net total is negative; it is logged as failed with a note.

## Doubts

- The card's pre-counts were not reproduced (see the event count). The verdict does not depend on it: at 25 events the MDE would still be about 4 bp, against a mean under 1 bp.
- 2013-15 alone is strong (+4.68, t 2.96 on 5 trades). With 2010-12 negative and one day larger than the whole net total, this is noise-sized at N 19.
- The ZN leg is price return only (no carry), and the duration proxy 6.3 is fixed.
