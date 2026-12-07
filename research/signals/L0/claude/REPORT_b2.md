# L0 batch screen 2: PEX-1 (Claude)

Card and rules: `research/signals/L0/batch_2026-12-06b.md` (rules from `batch_2026-12-06.md`).
Extract `l0b2`, development sessions 2010-06-07..2018-12-31 only. Code `screen_b2.py` (tests
`test_screen_b2.py`), numbers `results_b2.json`, every number in `trials_b2.jsonl` (run
`claude-r0-20261206`, candidates `PEX-1/H1/l0b2`, `PEX-1/S1/l0b2`).

## PEX-1 stress-conditioned policy-expectation errors (ZQ)

**Verdict: stops at L0.** H1 fails all four rules: net t -0.48 (< 2.0), positive in 1 of 3
sub-periods, gross -0.04 bp (< 3 x 0.5 bp), validation MDE 2.82 bp above the development mean
(-0.54 bp).

Method as fixed by the card. Signal: ES month-end to month-end return (15:00 marks, chained within
one contract; a quarterly contract change is a zero step), in the bottom quintile of the prior
month-end returns (expanding from the first return, July 2010; at least 24 prior returns, so the
first eligible month is July 2012). Trade: long the ZQ outright for calendar month m + 4, chosen by
symbol, from the month's last-session 15:00 mark to the next month's, one instrument throughout.
Bp of rate = 100 x price change. **Cost: the extract's `desk_cost.toml` has no ZQ entry; one tick
of 0.25 bp of rate per order is used (0.5 bp a round trip).** Newey-West lag 1 (one-month holds,
no overlap). 77 eligible months, July 2012 to November 2018.

| | H1 (bottom quintile, long) | S1 (top quintile, short) |
|---|---|---|
| N (N_eff) | 13 (13) | 7 (7) |
| mean gross / net, bp | -0.04 / -0.54 | +1.57 / +1.07 |
| sd net, bp | 4.01 | 4.34 |
| NW t net (gross) | -0.48 (-0.03) | 0.94 (1.38) |
| hit rate net | 0.31 | 0.57 |
| gross / round trip | -0.08 | 3.14 |
| 2010-12 / 2013-15 / 2016-18 net bp (n) | -0.50 (1) / +1.50 (7) / -3.40 (5) | none (0) / +0.13 (4) / +2.33 (3) |
| largest single-month share of net total | undefined (total < 0) | 1.20 |
| validation expected N, 2019-22 (2019-23) | 8.1 (10.1) | 4.4 (5.5) |
| validation MDE at t 2.0, bp, 2019-22 (2019-23) | 2.82 (2.52) | 4.16 (3.72) |
| rules failed | all four | net t; MDE |

Impulse path (H1, mean cumulative bp in the trade direction, 95% band): +0.32 [-0.31, 0.94] at
session 1, +0.29 [-0.25, 0.84] at 5, +0.79 [-0.64, 2.23] at 10 (n 11-13); the whole month gives
it back. S1: +1.0 at 1, +2.2 [-1.4, 5.8] at 10 (n 5-7).

Benchmark (not a rule input): long ZQ m+4 in every eligible month with marks, N 69, gross -0.49 bp,
t -1.13; 2016-18 -1.35 bp (the hikes came faster than this contract priced).

Reading. The sign flips with the regime: after equity losses the m+4 contract gained in 2013-15
(+2.0 bp gross, rates pinned at zero and hikes pushed out) and lost in 2016-18 (-2.9 bp gross: the
market priced out hikes that the Fed then delivered). That is the opposite of the paper's mechanism
holding unconditionally; the development sample, mostly at the zero bound, has no easing cycle in
which the insurance premium could pay. The secondary's +1.07 bp net rests on 7 trades and one month
(share 1.2).

Counts: 8 of 77 eligible months had no 14:00-14:59 bar for the m+4 contract at entry and were
skipped (0 H1 signals, 1 S1 signal); 12 exits used the contract's last earlier 15:00 mark (C1;
1 in H1, 1 in S1); 4 of 13 H1 signal months include an ES zero step at a contract change.

Idea for a future card (not tested): the card is only informative with an easing cycle in the
sample; a rebuilt card would need 2019-2020 or 2024-25, which belong to later windows.

## Doubts

- Cost: one tick of 0.25 bp a side as instructed. If CME's tick for deferred ZQ months is 0.005
  (0.5 bp; the ZQ-1 review used a half-tick of 0.005), the round trip is 1.0 bp and H1 net is
  -1.04 bp; the verdict does not change.
- Event count: 13 bottom-quintile months, not about 20; the card's count assumed 20% of about
  100 months, but the 24-month warm-up leaves 77 months and a prior-only quintile in a rising market
  flags 17%. The 2010-12 sub-period holds one trade (no 24-month history before July 2012).
- The quintile is read from prior months only (the current month is not in its own window); the
  card does not say which.
- The validation MDE uses the development sd (4.0 bp, damped at the zero bound); 2019-22 rate
  volatility was larger, so the true MDE is larger still.
- Deferred ZQ is thin at the zero bound (8 skipped entries, 12 fallback exits); the marks are last
  trades in the 14:00 hour, not a 15:00 settlement.
