# L0 batch screen 4: MOM-1 and MOM-2, quiet-market intraday momentum (Claude)

Run `claude-r0-20261206`, 2026-12-06. Cards: `research/signals/L0/batch_2026-12-06d.md`. Extract
`l0b4`, development sessions only (ZN 2010-06-08..2018-12-31; TN 2016-01-01..2018-12-31). Code
`screen_b4.py` (sha256 852437f9...; `nw_t` and `yield_bp` from `screen.py`), tests
`test_screen_b4.py` (21 known-answer and causality tests), numbers `results_b4.json`, every number
in `trials_b4.jsonl` (442 rows; 18 `failed` are undefined values, explained below). Yield bp at
USD 3k DV01 a trade (ZN 6.3, TN 8.0); net = gross minus two desk-v1 orders. Daily net = the sum of
a session's trades, 0 on a session with no trade. Newey-West lag 5. (Report text written by the
screening agent; filed by Claude at intake because the agent's tool refused the write.)

**Verdict: MOM-1 and MOM-2 both stop at L0.** Every leg has a negative gross edge, so it loses
before costs. All four pass rules fail on every leg.

## Method (the card's rules; readings fixed before results, not tuned)

- **Grid.** Each session uses only its own front contract (`rolls.parquet`), on a one-minute grid;
  a minute with no bar repeats the last close. EMAs, returns and windows never leave the session.
- **Fill timing.** A trigger at minute t fills at the close of t+1. Scheduled exits (60 minutes,
  14:55, window start) fill at their own minute.
- **Windows** (bar starts from the first minute up to, not including, the last): releases
  08:00-09:00 and 09:30-10:30; coupon auction days (every date in the extract calendar, TIPS and
  FRNs included) 12:30-13:30; FOMC statement days 13:30 onwards. Trigger minutes 08:20-14:30.
- **Forced flat** at the close of the minute before any window (09:29; 12:29 on auction days; 13:29
  on FOMC days) and at the 14:55 close. Reading: auction and FOMC windows count as release windows
  for this exit. An entry whose fill would land on or after the forced-flat minute is skipped.
- **News shock**: the largest one-minute |return| over t-29..t exceeds 4x the median.
- **Normalisers** (that median and the sd of 20-minute changes) come from the previous 20
  sessions' minutes in 08:20-14:30 outside every calendar window; the shock rule is not applied to
  this sample (circular). A session with fewer than 20 previous sessions is not eligible.
- **MOM-1 exits as states**: (a) not in profit and the close on the wrong side of EMA10; (b) in
  profit and EMA10 on the wrong side of EMA30.
- **MOM-2 exits**: (a) not in profit and the close at or past the range midpoint; (b) trailing stop
  live once the best excursion is above 0, firing when the current excursion is at most half the
  best (a gap from profit straight to loss included).
- **Controls**: MOM-1 S2 = the same transition triggered only at non-quiet in-hours minutes, all
  H1 exits; MOM-2 S2 = H1 entries, fixed 30-minute hold (forced flat still applies).
- **Validation MDE** = 2 x sd(daily net) / sqrt(4 years x eligible sessions a year), against the
  daily net mean.

## Results (yield bp; daily = per eligible session)

| leg | trades (per day) | gross / net per trade | hit | mean win / loss (net) | hold median / p90 (min) | daily net mean, NW t | 2010-12 / 2013-15 / 2016-18 daily net (t) | MDE daily |
|---|---|---|---|---|---|---|---|---|
| MOM-1 H1 ZN | 12,958 (5.94) | -0.014 / -0.068 | 0.26 | +0.48 / -0.26 | 5 / 21 | -0.407, **t -13.1** | -0.46 (-7.7) / -0.48 (-9.1) / -0.29 (-6.0) | 0.087 |
| MOM-1 S1 TN | 1,136 (1.52) | +0.014 / -0.027 | 0.25 | +0.61 / -0.24 | 6 / 39 | -0.041, t -1.7 | n/a / n/a / -0.04 (-1.7) | 0.046 |
| MOM-1 S2 ZN | 23,338 (10.70) | -0.010 / -0.064 | 0.27 | +0.58 / -0.30 | 5 / 27 | -0.685, t -13.6 | -0.51 (-5.3) / -0.60 (-6.8) / -0.91 (-12.5) | 0.143 |
| MOM-2 H1 ZN | 5,631 (2.58) | -0.030 / -0.084 | 0.41 | +0.33 / -0.37 | 8 / 27 | -0.217, **t -11.4** | -0.24 (-6.1) / -0.25 (-7.8) / -0.17 (-5.9) | 0.054 |
| MOM-2 S1 TN | 842 (1.13) | -0.026 / -0.067 | 0.39 | +0.32 / -0.32 | 10 / 30 | -0.076, t -3.2 | n/a / n/a / -0.08 (-3.2) | 0.034 |
| MOM-2 S2 ZN | 4,312 (1.98) | -0.032 / -0.086 | 0.41 | +0.61 / -0.58 | 30 / 30 | -0.170, t -7.0 | -0.25 (-4.4) / -0.21 (-5.8) / -0.06 (-2.0) | 0.069 |

- Eligible sessions: ZN 2,182; TN 746. Daily gross t: MOM-1 H1 -3.1, MOM-2 H1 -4.3, MOM-1 S1 +0.9,
  MOM-2 S1 -1.4. USD a day at 3k DV01: MOM-1 H1 -1,219; MOM-2 H1 -651.
- Largest single-day share is undefined on every leg (net total negative; logged `failed`).
- P&L by entry hour is negative in every hour (MOM-1 H1 -0.056 to -0.073 net per trade; MOM-2 H1,
  which can only enter 11h-14h, -0.079 to -0.090).
- Exit reasons: MOM-1 H1 trend gone 89%, window 4%, reversal 3%, 60 minutes 2%, 14:55 1%. MOM-2 H1
  trailing stop 74%, range back 21%, other 5%.

## Pass rules (H1 decides; all four fail on every leg)

| | net t >= 2 | same sign 2 of 3 sub-periods | gross >= 3x round trip | validation MDE <= dev mean |
|---|---|---|---|---|
| MOM-1 H1 | fail (-13.1) | fail (0 of 3 positive) | fail (-0.26x) | fail (0.087 vs -0.407) |
| MOM-2 H1 | fail (-11.4) | fail (0 of 3) | fail (-0.55x) | fail (0.054 vs -0.217) |

Controls: MOM-1 S2 loses about as much per trade as H1 (-0.064 vs -0.068), so the quiet filter adds
no edge; MOM-2 S2 (fixed 30 minutes, no stops) loses about as much as H1 (-0.086 vs -0.084), so the
exits add no edge.

## Doubts and data notes

1. **The news-shock filter breaks when the median is zero.** More than half of quiet one-minute ZN
   closes are unchanged in 2017-18 (and parts of 2012-14), so the 20-session median |1-minute
   return| is 0 and any one-tick move is a "shock". ZN: 624 of 2,182 eligible sessions have a zero
   median (168 in 2017, 171 in 2018); TN 530 of 746. A card flaw, not a choice; it does not drive
   the verdict (2010-11 has no zero-median session and H1 loses there, 2010-12 t -7.7).
2. **FOMC calendar.** `configs/events/` has no FOMC rows before 2025; the screen used
   `configs/calendars/fomc_dates.csv` (69 statement days). Eight 2011-12 statements came at 12:30;
   the card's fixed "after 13:30" rule treats them as quiet.
3. **Readings another implementation may differ on**: auction and FOMC windows force an exit;
   exits read as states; MOM-2's trailing stop fires on a gap; the shock window includes the
   trigger minute; the normaliser sample excludes the shock rule. None can turn a negative gross
   edge into 3x the round trip.
4. **Price data.** Fills are at trade closes, which include bid-ask bounce (a buy after an up-tick
   tends to print at the offer); no queue or partial fills; desk-v1 is the only friction.
