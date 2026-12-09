# L0 batch 36 screen A (Claude): TAILREV-1, SMT-1, ONINV-1, SETLVL-1, OPENVOL-1, FVG-1, RELBRK-1

Binding: `research/signals/L0/batch_2026-12-08_b36_unconv_intraday.md` (its frozen specifics win), the
source sections it names, the PAT-2 screen E report (RELBRK-1), the pattern catalogue's G1 zigzag
and the common rules of batch 31. Run id `claude-r0-20261208`, cost `desk-v1` at USD 3k DV01 per
order, stress one tick per side plus the tick-v1 fee. Code `run_b36a.py`, tests `test_run_b36a.py`.
Windows: development 2010-06-07..2018-12-31, validation 2019-2022, recent 2023-2024, all read in one
run and reported apart. Nothing dated 2025-01-01 or later is read.

## Rulings (written before any return was computed)

Where the batch and its sources are silent, these rulings fix the rule. They were written before the
first run; only file layouts, column names and settlement publication times were inspected.

### Common

1. **Seal.** Only partitions for years up to 2024 are opened (1-minute, 1-second, statistics-derived
   settlements); rows are filtered on `session_date < 2025-01-01` before use. A test asserts that the
   latest session loaded is before 2025-01-01.
2. **Clock.** `ts_event` is the bar start in UTC, converted to New York time with `zoneinfo`.
   px(T) ("the last trade at or before T", "the T close") is the close of the last front-contract bar
   that starts before T in the same session; it is valid only if that bar starts within 300 s before
   T (batch 31). "The open at T" is the open of the first bar that starts at or after T, within 60 s.
   A session's bars run from 18:00 New York on the previous calendar day to 17:00 on the session date
   (`session_date` of the vendor). Overnight clocks (18:00-08:19) of session d therefore start on
   calendar day d-1.
3. **Front contract.** `front_id` of `rolls_volume.parquet` for the session. Every price of a trade
   comes from one contract. Levels from a prior session (settlement, prior RTH and Globex highs and
   lows) are those of the same instrument in that prior session, so no level crosses a roll.
4. **Session list.** Regular ZN sessions: a front 1-minute bar starting in 08:20-15:00 on the session
   date and one starting in 15:00-17:00 (so CME holiday and early-close sessions are not sessions).
   The previous session of d is the previous entry of this list. `configs/data_quality.csv` days
   (2014-10-03 exclude; 2020-02-27, 2020-02-28, 2020-06-30 vendor gaps) are never trade days. Other
   exclusions are card-specific, as the batch states them.
5. **Calendars.** 08:30 release day: a date in `configs/events/us_bls_0830_2009_2026.csv` (CPI, PPI,
   employment, import prices, ECI) or any Thursday (weekly jobless claims, which the BLS file lacks).
   Census and BEA 08:30 releases are not in any local calendar, so other weekdays count as quiet; this
   is a known gap. 10:00 release day: a date in `us_1000_rule_releases.csv` (ISM manufacturing, ISM
   services, Conference Board), with the same gap for other 10:00 releases. FOMC: every date in
   `configs/calendars/fomc_events.csv` with its statement and press-conference times. Auctions:
   `treasury_auctions_notes_bonds.csv` closing times. Early closes (TAILREV-1): SIFMA early closes
   (repository list 2018-2024, SIFMA rule 2010-2017, plus Hurricane Sandy and 2018-12-05, as batch 31
   screen A) and CME early closes (not in the session list).
6. **Settlement.** S for session d is the CME settlement of the same instrument on the latest trade
   date before d (reference table `daily_stats`, built from the vendor statistics). The preliminary
   settlement is used when it was published before the decision clock (18:00 of calendar day d-1 for
   SETLVL-1, 08:19 of d for ONINV-1); otherwise the final value if published before that clock;
   otherwise the session has no level.
7. **Fills.** Market orders fill at the clock price of ruling 2. Stops: elected by the first
   1-second bar that trades at the stop level (high >= level for a buy stop, low <= level for a sell
   stop) and filled one tick worse than the level. Targets and resting limits: filled at the level
   only when a 1-second bar trades one tick through it. A stop is checked from the entry second on
   (including it); a target from the next second. If a stop and a target are both reached in one
   second, the stop wins. A time exit fills at px(T) on 1-second bars; if no trade follows the entry,
   gross is zero.
8. **Units.** Gross bp = side x 10^4 x (exit / entry - 1) / D, D = ZF 4.5, ZN 6.3, ZB 15, UB 22,
   i.e. bp of yield per USD 3k DV01 (REL-1 convention). Two-leg trades: each leg at 3k DV01, P&L is
   the sum of the legs. Pooled arms (TAILREV-1 S2, ONINV-1 S2, OPENVOL-1 S2): each root trades its
   own 3k DV01; the daily P&L is the sum; events are root-trades.
9. **Costs.** Net = gross minus two desk-v1 orders per leg at USD 3k DV01 through
   `ustalpha.eval.desk_cost` (ZN, ZF, ZB from `data/studies/l0b30/desk_cost.toml`; UB from the
   `l0b11` table of the same desk-v1, checked equal on shared roots). No parameter is written out.
   Stress: one tick per side plus USD 1.25 per contract per side, as batch 31 screen A. desk-v2 is
   computed only if `UST_DESK_V2_BP` is set and its value is never written.
10. **Statistics.** Per event: gross, net, iid t of net (event t). Daily series: net summed per
    session of the window (the session in which the trade exits), zero on other sessions; floored
    daily t = mean / max(iid, NW 10, NW 21 standard error). By year, top-5 share (five best days as a
    share of the window's total net), gross over the desk round trip, long and short apart.
11. **Gates.** L0 on development (PROCESS section 1, batch 31 ruling 21): floored t >= 2.0, net > 0
    in 2 of 3 sub-periods (2010-06-07..2012, 2013-15, 2016-18), gross >= 3x round trip, validation MDE
    <= development net; under 100 development trades is underpowered. Book admission (batch 16 plus
    batch 31): net > 0 in development and validation, development floored t >= 1.0, mean daily net
    without the five best days > 0 in both windows, largest year <= 40% of development and <= 60% of
    validation net, daily correlation with the EOM-1 proxy < 0.3 on pooled development and validation
    sessions, recent net > 0. Only H1 can be a book candidate. Holm over each card's arms (H1, S1, S2,
    S3) on development, two-sided normal p of the floored t.
12. **EOM-1 proxy.** `ustalpha.screen.reference.eom1_mtm` (long ZN over the last three sessions of
    each month, this engine's mark-to-market), development and validation, correlated with the arm's
    daily net on the common sessions.
13. **Overlap.** Events of one arm may overlap in time (the batch states no one-position rule); each
    is booked on its own.

### TAILREV-1

14. Windows of session d: bars starting in A [08:20, 13:45), B [13:45, 14:10), C [14:10, 14:35),
    D [14:35, 15:00) on the session date, front contract; each window value is the mean of 1-minute
    closes. A window without a bar leaves the day without a pattern. Equal means are neither bullish
    nor bearish.
15. d-1, d-2, d-3 are the three previous sessions of the list; they count whatever their own
    exclusions (FOMC is excluded only as day d). Day d is not an FOMC date, not an early close, not a
    data-quality day; d+1 (the next session of the list) is not an early close or data-quality day.
16. H1 enters at px(08:25) of d+1 (bars starting before 08:25) and exits at px(15:00) of d+1, both
    on d+1's front. S1 enters at px(15:00) of d on d's front and exits at px(15:00) of d+1 on the same
    instrument; if d's front changes at d+1, the trade is skipped (no roll crossing). S2 runs H1 on
    ZF, ZB and UB with their own patterns and pools them with ZN.

### SMT-1

17. 5-minute bars from front 1-minute bars, RTH only (08:20-15:00, anchored at 08:20), running
    across sessions of one contract; ATR(14) is Wilder's on these bars, read at t-1. Zigzag G1 with
    k = 2.0 (the PAT-2 screen A implementation); a pivot is usable from its confirmation bar; ATR and
    pivots restart when the front contract changes.
18. Trigger (bearish) at the close of ZN bar t: close(t) > H, H = ZN's last confirmed swing high as
    of t, and no earlier bar since H's confirmation closed above H (each swing high triggers at most
    once). Correlate condition: the highest high of the correlate's bars that start at or after the
    start of ZN's swing-high bar and close by t's close is below the correlate's last confirmed swing
    high as of t's close (same contract segment; at least one correlate bar). Bullish is the mirror.
19. Trigger bars start 08:20-14:45 (entry by 14:50). Excluded as triggers: on 08:30 release days the
    08:30 bar; on 10:00 release days the 10:00 bar; on FOMC days the bars containing the statement
    and press-conference times; on auction days the bar containing each closing time. An excluded
    first close above H consumes that swing high.
20. Entry: the open of the first 1-second trade at or after t's close, within 300 s. Stop: one tick
    beyond ZN's extreme from H's bar through t (the new high), filled by ruling 7. Target: the
    opposite pivot, ZN's last confirmed swing low as of t (skipped if it is not beyond the entry).
    Time exit 60 minutes after the entry second, or 14:55, whichever first.
21. S2: same triggers as H1; sell ZN and buy ZB (each 3k DV01) on a bearish trigger, mirror on a
    bullish one; both legs enter at the first trade at or after t's close; exit at the ZN target
    (filled by ruling 7; ZB at its last trade at or before that second), 60 minutes or 14:55; no stop.

### ONINV-1

22. Shares over front 1-minute bars starting 18:00 (d-1) to 08:19 (d): (a) closes strictly above S
    over all bars; (b) volume of those bars over total volume; mirror shares count closes strictly
    below S. At least 60 bars are required. Short if above-share (a) = 1 or (b) >= 0.9; long if the
    below-share (a) = 1 or (b) >= 0.9.
23. H1 enters at the 08:20 open (1-second, within 60 s); S1 at px(08:35). The trade is skipped if the
    entry price is not strictly on the original side of S. Exit: a target at S filled by ruling 7
    (one tick through), else px(11:00). 08:30 release days are kept; they are reported apart. S2 pools
    ZF and ZB.

### SETLVL-1

24. Window: front 1-minute bars starting 18:00 (d-1) to 08:19 (d). The first bar whose range comes
    within one tick of S (low <= S + tick and high >= S - tick) is the touch. Its side is from the
    previous close in the window (below S - tick: from below; above S + tick: from above), or from the
    bar's own open if it is the window's first bar; otherwise the night has no trade.
25. H1 fade: enter at the touch bar's close against the approach (sell from below). Stop S + 3 ticks
    (from below) or S - 3 ticks, target 6 ticks from the entry price, time exit 60 minutes after the
    bar's close. Skipped if the entry close is at or beyond the stop level. S1 break: from the touch
    bar onward (inside the window), the first close at least 3 ticks through S; follow it at that
    close; stop at S; target 6 ticks from entry; 60-minute time exit. Trades may run past 08:19.
26. S2 runs both rules on ZN and pools them as one arm (fade first touch, follow a break); the fade
    and break parts are also reported apart.
27. Bounce diagnostic (PAT-2 E's L1): for S and for 20 random levels per night drawn uniformly
    (fixed seed) from the tick grid between the window's low and high, more than one tick from S:
    the first touch with a side as in ruling 24; bounce at h = 15, 30 minutes if the last close at
    the end of minute t + h is not beyond the level. Excess = real rate minus the control rate;
    floored t of the nightly difference; random-set p = share of the 20 sets with a rate at or above
    the real one.

### OPENVOL-1

28. Windows of 15 minutes: 18:00 (d-1), Tokyo, 03:00 (d), 08:20 (d). The batch's Tokyo clock is
    taken literally (19:00 New York when New York is on daylight time, 20:00 on standard time). That
    clock is not 09:00 Tokyo (09:00 Tokyo is 20:00 New York in daylight time and 19:00 in standard
    time); the correct clock is reported as a diagnostic only.
29. Volume: sum of front 1-minute volumes of bars starting in the window. Price change: close of the
    last bar in the window minus open of the first; zero never trades. Signal: volume at or above the
    90th percentile (numpy linear) of the same window's volume over the previous 60 eligible sessions.
    Eligible sessions for the 08:20 window exclude 08:30 release days, in the history as well, so
    like is compared with like.
30. Entry: px(window end) in the direction of the change; exit px(entry + 60 minutes). S1 uses the
    18:00, Tokyo and London windows; S2 pools ZF and ZB.

### FVG-1

31. 3-minute (S2: 5-minute) bars from front 1-minute bars over all hours, anchored at 18:00 (10:00,
    11:00, 03:00 fall on bar edges), one contract; ATR(14) Wilder on these bars, read at t-1.
    Bullish FVG at bar t: low(t) > high(t-2), box bottom = high(t-2), top = low(t); bearish mirror.
    Size >= 0.15 x ATR. It "forms" in the window if bar t starts inside it (H1 10:00-11:00, S1
    03:00-04:00); t-2 may start earlier but in the same session.
32. Super-strict, at the window end: no later bar inside the window closes beyond the box's stop side
    (below the bottom for a bullish box); the window-end close is beyond the box's entry side (above
    the top for a bullish box). The batch's "near" and "far" wording is ambiguous for the close; the
    source rule (close above the box top, limit at the top, stop below the bottom) decides.
33. The last qualifying FVG of the window is taken. H1 only on days without a 10:00 release.
    Limit at the box top (bullish) resting for one hour after the window end, filled by ruling 7.
    Stop one tick beyond the far edge (by ruling 7). Target: the prior session's RTH (08:20-15:00)
    high for a long, low for a short, same instrument; no order if the target is not at least one tick
    beyond the limit. Flat by 14:55 (S1 is held from London through 08:30 to the same exits).

### RELBRK-1

34. Levels of session d: the previous session's RTH (08:20-15:00) low and its whole-session low,
    same instrument. A level is fresh if no front bar of d traded below it before 08:30:00. Trigger:
    on an 08:30 release day, the first 1-second bar starting 08:30:00-08:44:59 whose low is below a
    fresh level (one trade a day). Entry: px(s + 61 s) on 1-second bars, s = that bar's start (the bar
    ending one minute after the first trade through). Exit px(entry + 60 minutes) (S1: 15 minutes).
    S2 mirrors with highs (long). S3 runs H1 on ZB.
35. Its pass rule is the batch's: validation net > 0 with floored daily t >= 2.0, and recent net > 0,
    at desk-v1 with the one-minute latency. The development window is contaminated and only reported.

## Process notes

1. The rulings above were written before the first run. One run computed every arm and window
   together; a second run, identical except that it no longer writes the mean cost per window to
   `results.json` (a cost figure), reproduced every number. The code hash in `results.json` and in
   every `trials.jsonl` row is that of the final file.
2. Clarifying ruling 2 as coded: the 300-second staleness check applies to entry and signal clocks;
   time exits take the last trade after the entry (as batch 31 screen A did).
3. desk-v2 was not computed: `UST_DESK_V2_BP` was not set in this run.
4. One unit test was corrected before the run (a wrong expected confirmation bar in a synthetic
   zigzag case); the zigzag code itself was not changed.

## Data checks

- Seal: the latest session loaded is 2024-12-31; no partition after 2024 was opened; settlement rows
  are filtered to trade dates before 2025-01-01 at read time.
- Sessions (ruling 4): development 2,142, validation 1,001, recent 499.
- Settlements: in every year the preliminary settlement was published before 18:00 New York on more
  than 99% of front-contract days, and it differed from the final value on fewer than 0.5% of days.
- Counts before any return: SMT-1 triggers 696 (ZB correlate) and 535 (ZF); FVG-1 orders 1,307
  (H1), 1,867 (S1), 1,078 (S2); RELBRK-1 release days with a fresh level 925 (H1), 904 (S2), 961
  (S3). Limit orders that never fill, and orders whose stop or target is already passed at entry, are
  not trades (ruling 7, 20, 25).

## Results

Each cell: events, gross bp per event, net bp per event at desk-v1, floored daily t. Desk-v1 at
USD 3k DV01 per order; P&L in bp of yield per 3k DV01.

| arm | development | validation | recent | L0 (dev) |
|---|---|---|---|---|
| TAILREV-1/H1/zn-open | 135, -0.25, -0.31 (-0.99) | 87, -0.15, -0.21 (-0.41) | 27, -1.94, -1.99 (-1.74) | fail |
| TAILREV-1/S1/zn-close | 134, -0.06, -0.12 (-0.29) | 86, -0.36, -0.41 (-0.65) | 27, -3.39, -3.45 (-2.00) | fail |
| TAILREV-1/S2/strip | 565, -0.18, -0.22 (-1.14) | 326, +0.18, +0.14 (0.37) | 132, -0.75, -0.79 (-1.36) | fail |
| SMT-1/H1/zn-vs-zb | 438, -0.24, -0.30 (-7.37) | 171, -0.11, -0.16 (-1.89) | 78, -0.28, -0.33 (-3.19) | fail |
| SMT-1/S1/zn-vs-zf | 326, -0.26, -0.31 (-7.96) | 147, -0.19, -0.24 (-3.40) | 59, -0.11, -0.16 (-1.27) | fail |
| SMT-1/S2/curve | 443, +0.01, -0.08 (-2.53) | 174, +0.03, -0.05 (-0.90) | 79, +0.22, +0.13 (1.31) | fail |
| ONINV-1/H1/zn-0820 | 1,069, -0.14, -0.19 (-2.71) | 500, -0.29, -0.35 (-2.41) | 273, -0.27, -0.32 (-1.45) | fail |
| ONINV-1/S1/zn-0835 | 997, -0.04, -0.09 (-1.46) | 476, -0.27, -0.32 (-2.59) | 254, +0.04, -0.01 (-0.06) | fail |
| ONINV-1/S2/zf-zb | 2,176, -0.09, -0.12 (-2.37) | 1,025, -0.24, -0.27 (-2.40) | 553, -0.25, -0.29 (-1.48) | fail |
| SETLVL-1/H1/zb-fade | 1,333, -0.02, -0.05 (-3.81) | 631, -0.06, -0.09 (-3.83) | 274, -0.06, -0.09 (-2.42) | fail |
| SETLVL-1/S1/zb-break | 952, -0.12, -0.15 (-8.33) | 497, -0.15, -0.18 (-7.46) | 191, -0.22, -0.25 (-4.91) | fail |
| SETLVL-1/S2/zn | 2,206, -0.13, -0.19 (-11.55) | 1,021, -0.10, -0.16 (-6.22) | 489, -0.07, -0.13 (-3.42) | fail |
| OPENVOL-1/H1/zn-all | 829, -0.05, -0.10 (-2.44) | 421, -0.11, -0.17 (-2.82) | 204, -0.11, -0.16 (-1.53) | fail |
| OPENVOL-1/S1/zn-overnight | 677, -0.05, -0.10 (-2.15) | 349, -0.07, -0.13 (-2.00) | 169, -0.08, -0.13 (-1.15) | fail |
| OPENVOL-1/S2/zf-zb | 1,592, -0.01, -0.04 (-1.28) | 822, -0.08, -0.11 (-2.53) | 430, -0.13, -0.17 (-1.54) | fail |
| FVG-1/H1/zn-1011 | 460, -0.33, -0.38 (-7.56) | 217, -0.33, -0.38 (-4.66) | 113, -0.51, -0.57 (-6.25) | fail |
| FVG-1/S1/zn-0304 | 649, -0.44, -0.49 (-11.36) | 309, -0.33, -0.38 (-4.92) | 148, -0.60, -0.65 (-6.05) | fail |
| FVG-1/S2/zn-5m | 357, -0.18, -0.23 (-2.89) | 158, -0.37, -0.42 (-4.27) | 91, -0.39, -0.45 (-2.53) | fail |
| RELBRK-1/H1/zn-low | 53, -0.50, -0.55 (-1.68) | 31, +0.45, +0.39 (0.74) | 28, +0.72, +0.66 (1.02) | fail (underpowered) |
| RELBRK-1/S1/zn-low-15 | 53, -0.30, -0.35 (-1.61) | 31, +0.30, +0.24 (0.71) | 28, -0.01, -0.07 (-0.13) | fail (underpowered) |
| RELBRK-1/S2/zn-high | 54, -0.04, -0.09 (-0.31) | 26, -0.58, -0.63 (-0.86) | 20, +0.46, +0.40 (0.53) | fail (underpowered) |
| RELBRK-1/S3/zb-low | 57, -0.06, -0.09 (-0.39) | 34, +0.61, +0.59 (1.56) | 28, +0.55, +0.52 (1.03) | fail (underpowered) |

Event t (per-event iid t) is within a few tenths of the floored daily t in every cell (in
`results.json`). Gross over the desk round trip in development is negative for every arm except
SMT-1 S2 (+0.08x); no arm comes near the 3x gate. The one-tick-per-side stress makes every arm
negative in development (stress net from -0.32 to -0.92 bp per event); only RELBRK-1 H1 and S3 stay
above zero under stress, in validation and recent. By year, no development arm is positive in more
than five of nine years (RELBRK-1 S3; most are positive in three or fewer), and the losing arms lose in almost
every year (SMT-1, SETLVL-1 S1 and S2, FVG-1 H1 and S1 lose in all nine). The top-5 share is
undefined wherever the window's total net is not positive (every development cell); where it is
positive it exceeds 0.9 (for example RELBRK-1 H1 validation 1.88: the five best days carry more
than the whole window).

Holm over each card's arms on development (two-sided): the small adjusted p-values (SMT-1, SETLVL-1,
FVG-1, ONINV-1 H1 and S2, OPENVOL-1 H1) are all for negative t: those rules lose money reliably.
No arm has a positive development t. Correlation of daily net with the EOM-1 proxy is between -0.05
and +0.08 for every arm.

## Verdicts

- **L0: no arm passes** on any card. Every H1 has negative development net, a negative floored t,
  gross below one round trip, and fewer than 2 of 3 positive sub-periods.
- **Book admission: no candidate.** Every H1 fails development net > 0.
- **RELBRK-1 (its own rule): fails.** Validation net is positive (+0.39 bp, 31 events) and recent net
  is positive (+0.66 bp, 28 events), but the validation floored t is 0.74, far below 2.0. With about
  eight trades a year and five best days carrying more than the whole window's net, the lead from
  PAT-2 screen E does not survive the one-minute latency and desk-v1 at the stated power. Development
  (contaminated, reported only) is -0.55 bp.
- **TAILREV-1:** the CICC tail-reversal persistence does not carry over to ZN, ZF, ZB or UB; about
  16 signals a year per root (fewer than the source's 30-50), net negative in development and recent.
- **SMT-1:** shorting a ZN break of its swing high that ZB (or ZF) does not confirm loses about
  0.25 bp gross; most trades stop out (81% of H1 development exits), so the break continues more often
  than the divergence predicts. The curve version (S2) is gross flat.
- **ONINV-1:** fading a one-sided overnight back to the settlement loses, and loses most on 08:30
  release days (H1 validation -0.72 bp on release days, -0.15 bp on quiet days).
- **SETLVL-1:** both the fade and the break lose in every window. See the diagnostic below.
- **OPENVOL-1:** volume shocks at regional opens do not continue over the next hour; gross is
  negative in every window (both the batch's literal Tokyo clock and the 09:00 Tokyo clock).
- **FVG-1:** the silver-bullet limit entries are adversely selected: 86% of H1 development fills stop
  out one tick beyond the box, and the prior-session target is rarely reached.

## Diagnostics (reported only)

- **SETLVL-1 bounce (ruling 27).** The prior settlement does act as a level overnight: on ZB the
  bounce rate at 15 minutes exceeds random levels in the same overnight range by +4.7 percentage
  points in development (floored t 4.7, random-set p 0.00) and +5.4 pp in validation (t 3.4), but
  +0.3 pp in recent (t 0.1, p 0.70). ZN: +3.7 pp (t 4.0), +2.6 pp (t 1.5), +3.3 pp (t 1.6). The
  extra bounces are too small to pay the fade: the H1 fade is gross -0.02 bp in development and 70% of
  its trades end on the 60-minute clock. A results-informed lead at most, not a rule.
- **ONINV-1 by release day.** Development quiet days -0.22 bp (t -2.5), release days -0.14 bp
  (t -1.1); validation release days -0.72 bp (t -2.4). ZF and ZB behave the same way.
- **OPENVOL-1 by window (H1, development).** 18:00 -0.10 bp, Tokyo (literal clock) -0.08, London
  -0.13, US 08:20 -0.11; none positive in development. The 09:00 Tokyo clock (ruling 28) gives
  -0.16 bp development (t -2.3), +0.00 validation, +0.17 recent (t 1.0).
- **TAILREV-1 S2 by root (development).** ZN -0.31, ZF -0.20, ZB -0.26, UB -0.12 bp; all positive in
  validation except ZN, all negative in recent.
- **RELBRK-1 by release type (H1).** BLS release days 42 / 29 / 19 events with net -0.45 / +0.35 /
  +0.85 bp; Thursday-only days 11 / 2 / 9 events.
- **SETLVL-1 S2 parts (ZN).** Fade -0.12 bp development (t -5.9), break -0.27 bp (t -11.2).

## Limits

- The 08:30 calendar holds BLS releases and Thursdays only; Census and BEA 08:30 releases count as
  quiet days, and only ISM and Conference Board count as 10:00 releases.
- 1-minute bars before 2015-11-20 may contain system-priced spread-leg prints in highs and lows (data
  quality flag); levels, swing points and gaps from those years can be off by such prints.
- Intra-second order is unknown: a stop and a target in one second count as the stop.
- desk-v2 not computed in this run.

## Reproduce

    uv run --locked python research/signals/L0/claude/b36a/run_b36a.py
    uv run --locked pytest -q research/signals/L0/claude/b36a
