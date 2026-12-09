# L0 batch 36, screen B (Claude, run `claude-r1-20261208`): TAILREV-1, SMT-1, ONINV-1, SETLVL-1, OPENVOL-1, FVG-1, RELBRK-1

Second independent implementation, written from `batch_2026-12-08_b36_unconv_intraday.md`, the
source sections it names, PAT-2 screen E's report, catalogue G1 and the batch-31 common rules
(screen A's folder was not read). Script `run_b36b.py`, tests `test_run_b36b.py`, aggregates in
`results.json`, trial rows in `trials.jsonl`. Aggregates only: no price level, no trade ledger, no
cost parameter.

## Rulings (written 2026-12-08 before any return was computed)

### Data, clock, units

1. **Seal.** Only partitions `year <= 2024` of `ohlcv-1m` and `ohlcv-1s` are opened, rows are
   filtered to `session_date <= 2024-12-31` before conversion, `daily_stats` to trade dates before
   2025-01-01, every calendar is cut at 2024-12-31, and the run asserts that the latest session and
   settlement loaded are before 2025-01-01.
2. **Contract.** The front contract of each session is `front_id` of `rolls_volume.parquet`; only
   its bars are used. Every price of a trade comes from one session and one contract. TAILREV-1 S1
   (held overnight) is skipped when the front changes between d and d+1. Levels taken from the
   previous session (FVG-1 targets, RELBRK-1 levels) require the same front in both sessions, so
   roll sessions are skipped for those cards. The zigzag and ATR series restart at a contract change.
3. **Session grid.** A session runs from 18:00 New York on the previous calendar day to 17:00 on
   the session date (1,380 one-minute slots). 1-minute bars are labelled by their start; a slot with
   no bar has no trade. Rows of all roots are aligned on the ZN session calendar (sessions with ZN
   front bars, 2010-06-07..2024-12-31). Bars outside the 18:00-17:00 frame are dropped and counted.
4. **Price at T.** P(T) is the close of the last bar of the session's front contract starting
   strictly before T (the batch-31 rule); for minute-aligned T this equals the last 1-second trade
   before T. "The open of the bar at T" is the open of the first bar starting at or after T within
   the stated window. 5-minute and 3-minute bars are built from 1-minute bars on clock-aligned
   groups (open = first open, high = max, low = min, close = last close, volume = sum); a group
   without a trade has no bar.
5. **Units.** P&L in bp of yield per USD 3k DV01 = position x (P_exit / P_entry - 1) x 1e4 / D, with
   D = ZN 6.3, ZF 4.5, ZB 15, UB 22 (REL-1 proxies). Curve trades (SMT-1 S2) are one USD 3k DV01
   leg per contract, P&L the sum of the legs.
6. **Ticks.** ZN 1/64, ZF 1/128, ZB 1/32, UB 1/32 (outright minimum ticks over 2010-2024; ZN's
   half-32nd is used throughout although it became the minimum later, so 2010-2012 levels are on a
   finer grid than traded; ruling).
7. **Fills (batch common rule).** Stops and targets are checked on the 1-second bars of the front
   contract from the entry time. A stop is elected by the first 1-second bar that trades at or
   beyond it (high >= stop for a buy stop, low <= stop for a sell stop) and fills at the stop plus
   one tick against the position. A target (and any limit) fills at its level only when a 1-second
   bar trades through it by one tick (low <= level - tick for a buy, high >= level + tick for a
   sell). Stop and target in the same second: the stop. No hit: the timed exit at P(T). A
   sensitivity (report only) fills stops at the worse of that price and the open of the electing
   1-second bar (gap risk).
8. **Release calendars.** "08:30 release day" = a date of `configs/events/us_bls_0830_2009_2026.csv`
   (CPI, employment, PPI, import prices, ECI), the repo's only 08:30 calendar (weekly claims, Census
   and BEA 08:30 releases are not held and are not added). "10:00 release day" = a date of
   `us_1000_rule_releases.csv` (ISM manufacturing, ISM services, Conference Board). FOMC = rows of
   `fomc_events.csv` (scheduled and unscheduled, at their statement time). Auction result = the
   comp closing time of each row of `treasury_auctions_notes_bonds.csv`.
9. **Common session exclusions** (every card): early closes (SIFMA rule list, as batch 31 B,
   united with sessions whose last ZN front bar starts before 16:30); sessions on US federal
   holidays or Good Friday while CME traded (bond market closed); the data-quality days 2014-10-03,
   2020-02-27, 2020-02-28, 2020-06-30 (`configs/data_quality.csv`); sessions without a ZN front bar
   08:20-15:00. FOMC days are excluded only where a card says so.
10. **Settlement.** The prior settlement S of session d = `settle_px` in `ref/v1/daily_stats` of the
    session's front instrument on its latest trade date before d (same instrument, so no roll
    issue), at most 5 calendar days earlier; otherwise the session is skipped. It is published at
    about 15:00 on that date, before the 18:00 reopen.

### Cards

11. **TAILREV-1 H1.** Window means of 1-minute closes over bars starting in A [08:20, 13:45), B
    [13:45, 14:10), C [14:10, 14:35), D [14:35, 15:00); each window needs at least one bar, else the
    day's state is undefined. Bullish: B < A and D > C; bearish: B > A and D < C. d-1, d-2, d-3 are
    the three previous sessions of the ZN calendar with RTH bars; their states count whatever their
    exclusions (an undefined state counts as neither). Day d must not be an FOMC statement day
    (scheduled, or unscheduled with the statement 08:20-15:00) nor a common-excluded session; d+1 is
    the next calendar session and must not be common-excluded (so no early close either side).
    Entry P(08:25) of d+1, exit P(15:00) of d+1, same contract. **S1**: entry P(15:00) of d, exit
    P(15:00) of d+1, skipped across a roll. **S2**: H1 on each of ZN, ZF, ZB, UB from its own bars;
    each trade USD 3k DV01; the daily P&L is the sum over roots; events are root-trades.
12. **SMT-1 swings.** ATR = Wilder ATR(14) on the contract's continuous 5-minute bars (all hours;
    first value the mean of the first 14 true ranges); a decision at bar t uses the ATR of the
    previous bar. Zigzag (G1, k = 2.0): a running extreme; a swing high is confirmed at the first
    later bar whose low is at least 2 x ATR below it (the confirming bar must come after the extreme
    bar); a higher high in an unconfirmed leg replaces the extreme; pivots alternate; before the
    first pivot both extremes are tracked and the first confirmation decides. Each pivot has its
    extreme bar and its confirmation bar and is usable only from the confirmation bar.
13. **SMT-1 H1 trigger.** At the close of ZN 5-minute bar t: H = ZN's last confirmed swing high
    (confirmed at or before t, same contract) and t is the first ZN 5-minute close above H after
    its confirmation (one break per pivot, any hour; if that first break is not an eligible trigger
    bar, the pivot gives no trade). ZB's highest high over 5-minute bars from H's extreme bar through
    t must be strictly below ZB's last confirmed swing high as of t (same ZB contract over the span;
    no ZB swing high: no trigger). Eligible trigger bars start 08:20-14:45 on non-excluded sessions,
    excluding the bars that contain 08:30 or 10:00 (every session, since the held calendars miss
    many 08:30 and 10:00 releases), an FOMC statement time, or an auction comp closing time.
    Entry: short ZN at the open of the next 5-minute bar with a trade in the same session, starting
    before 14:55. Stop: one tick above ZN's highest high from H's extreme bar through t, fixed.
    Target ("the opposite confirmed ZN swing"): ZN's last confirmed swing low as of t, if below the
    entry. Time exit: P(min(entry + 60 minutes, 14:55)). Lows mirror (long ZN). One position at a
    time per arm: a trigger while the arm holds a trade is dropped. **S1**: ZF as correlate.
    **S2**: same triggers as H1 (its own one-position rule); short ZN and long ZB on a bearish
    trigger (mirror on bullish), each at the next 5-minute bar open of its contract, exit both at
    P(min(entry + 60 minutes, 14:55)); no stop or target; four orders.
14. **ONINV-1 H1.** Over the session's 1-minute front bars starting 18:00-08:19 (at least 30
    bars), (a) = share of closes strictly above S and (b) = volume-weighted share strictly above S;
    the mirror shares count closes strictly below S. Short if (a) = 1 or (b) >= 0.9; long if the
    below-share is 1 or its volume-weighted share >= 0.9. Entry at the open of the first bar
    starting 08:20-08:24; skipped if that price is already at or beyond S. Exit: a target at S
    (fills per ruling 7, from 08:20) or P(11:00). 08:30 release days are included and also reported
    apart. **S1**: entry P(08:35) (skipped if at or beyond S), same exit. **S2**: H1 on ZF and ZB
    pooled (daily sum); each root also reported.
15. **SETLVL-1 H1 (ZB fade).** In the session's 1-minute bars starting 18:00-08:19: a bar is near S
    if low <= S + tick and high >= S - tick; the trigger is the first near bar; the approach side is
    that of the previous bar (wholly more than a tick below or above S). If the window's first bar
    is already near S the session has no trade in either arm. Fade at the trigger bar's close
    (short when approaching from below), stop S + 3 ticks (mirror S - 3), target 6 ticks from the
    entry, time exit P(entry + 60 minutes); skipped if the close is already at or beyond the stop.
    **S1 (break)**: from the trigger bar on (inclusive), the first bar starting before 08:20 whose
    close is 3 ticks or more through S on the far side; follow at that close; stop at S, target 6
    ticks from the entry, time exit P(entry + 60 minutes). **S2**: H1 and S1 on ZN (two arms,
    S2-fade and S2-break; both carry the batch id `SETLVL-1/S2/zn` with a metric prefix).
    Diagnostic (report only, PAT-2 L1 style): for S and 20 random levels a session drawn uniformly
    on the tick grid between the 18:00-08:19 low and high (fixed seed; this range uses the whole
    window and is not causal, as in Osler), the same first-touch rule; bounce = P(touch bar end + 15
    minutes) not beyond the level; excess = S's bounce minus the mean bounce of the touched random
    levels, per session; floored t over sessions.
16. **OPENVOL-1 H1.** Windows of 15 minutes: 18:00, "Tokyo" at 19:00 when New York is on daylight
    time and 20:00 on standard time (the batch text, applied literally; ruling 22), 03:00 and 08:20.
    Volume = sum of the 15 one-minute volumes; change = P(start + 15) minus the open of the window's
    first bar; at least one bar needed. Signal: volume >= the 90th percentile (numpy linear) of the
    same window's volume over the previous 60 eligible sessions (exactly 60 needed), change != 0.
    Entry P(start + 15) in the direction of the change, exit P(start + 75). Eligible: not
    common-excluded; the 08:20 window also not on an 08:30 release day (its history uses eligible
    sessions only). Windows are independent trades and may overlap. **S1**: 18:00, Tokyo, London
    only. **S2**: H1 on ZF and ZB pooled.
17. **FVG-1 H1.** 3-minute bars; FVG at bar t: bullish if low(t) > high(t-2), bearish if high(t) <
    low(t-2); size (gap) >= 0.15 x ATR(14) of bar t-1 (Wilder, continuous 3-minute bars of the
    contract). Bars t-2..t all start in [10:00, 11:00) on a non-excluded session that is not a
    10:00 release day. Super-strict at 11:00: no 3-minute close beyond the far edge (below the
    bottom of a bullish box, above the top of a bearish one) from bar t+1 to the last bar before
    11:00, and P(11:00) beyond the whole box in the trade direction (above the top of a bullish
    box): the batch's "beyond the box's far edge" read as LuxAlgo's super-strict rule and the
    source's "11:00 close above the box top", since the near-edge limit must sit below the market.
    The last such FVG (latest t) is taken. A limit at the near edge (bullish: buy at the box top =
    low(t); bearish: sell at the bottom = high(t)) rests 11:00-12:00 and fills per ruling 7. Stop one
    tick beyond the far edge (elected in the fill second too, conservatively); target the previous
    session's 08:20-15:00 high (long) or low (short), same contract; exit P(14:55) otherwise. No
    setup when the target is not at least one tick beyond the limit. **S1**: FVGs in [03:00, 04:00),
    limit 04:00-05:00, no release filter, same target and 14:55 exit. **S2**: H1 on 5-minute bars
    (ATR on 5-minute bars).
18. **RELBRK-1 H1.** On 08:30 release days (ruling 8) that are not common-excluded and not roll
    sessions: levels L1 = previous session's 08:20-15:00 low and L2 = previous session's full
    18:00-17:00 low (same contract). A level is freshly broken if no trade of the session before
    08:30 (1-minute lows) is below it and a 1-second bar starting in [08:30:00, 08:45:00) has low
    below it; the trigger second s is the earliest such bar over both levels. Short at P(s + 60 s)
    (the last trade of the 1-second bar ending one minute after the start of the trigger second),
    exit P(s + 60 s + 60 minutes). **S1**: exit after 15 minutes. **S2**: previous-session highs,
    high above the level, long. **S3**: H1 on ZB. Pass rule (batch): validation net > 0 with floored
    daily t >= 2.0 and recent net > 0 at desk-v1.

### Costs, statistics, gates

19. **Costs.** desk-v1 order cost at USD 3k DV01 through `ustalpha.eval.desk_cost` (the l0b30
    extract for ZN, ZF, ZB; the private desk-v1 table for UB, checked equal on shared roots); two
    orders per outright trade, four per curve trade. One-tick stress replaces desk-v1: per order one
    tick in yield bp at the entry price plus USD 1.25 per contract. desk-v2 is reported only if
    `UST_DESK_V2_BP` is set (its value never written).
20. **Statistics.** Per arm and window: events, gross and net bp per event, per-event iid t,
    floored daily t (daily net summed per ZN calendar session of the window, zero when flat; SE =
    max(iid, NW Bartlett 10, NW 21)), by calendar year, top-5 share (five best event nets / window
    net), gross / mean round trip, one-tick stress net, sub-periods 2010-12, 2013-15, 2016-18, net
    without the five best sessions, daily correlation with an EOM-1 proxy (long ZN from the
    settlement of E-3 to that of E, booked as the front contract's settlement returns on E-2, E-1, E;
    gross). Holm over all registered arms of a card on one-sided development p (from the floored
    daily t, alternative net > 0).
21. **Gates.** L0 (development): at least 100 events, floored t >= 2.0, net > 0 in 2 of 3
    sub-periods, gross >= 3x round trip, validation MDE (2 x development event sd / sqrt(development
    events x 4 / 8.57)) <= development net. Book admission (batch 16 plus batch 31): net > 0 in
    development and validation, development t >= 1.0, net without the five best sessions > 0 in both,
    no year above 40% (development) / 60% (validation) of net, |EOM-1 proxy correlation| < 0.3 on
    development plus validation, recent net > 0. H1 decides; secondaries carry the same checks for
    information. RELBRK-1 passes only under ruling 18's rule.
22. **Report-only additions** (not in Holm, never decide): OPENVOL-1 with the true Tokyo open
    (09:00 Tokyo = 19:00 New York on standard time, 20:00 on daylight time), because the batch's
    clock is the reverse; OPENVOL-1 by window; ONINV-1 by release day; the gap-stop sensitivity of
    ruling 7; exit reasons.

## Run

`USTALPHA_DATA_DIR=<ust-alpha>/data uv run --locked python research/signals/L0/claude/b36b/run_b36b.py`
(run id `claude-r1-20261208`, cost `desk-v1`, code sha256 `fae4f9a7...2ea2`, the same hash as in
`trials.jsonl`). One run read all three windows; no ruling or parameter was changed after it.
Before the run, 18 known-answer tests passed and two data probes were made without any return: wick
outliers on 1-minute bars in the MDP 2 era (a handful a year, the same rate as later years, so bars
are used as they are), and after the run, how often a 1-second bar opens more than a tick away from
the previous close (0.01-0.3% of bars; that is why the gap-stop sensitivity equals the rule fill).

Seal: latest session and settlement loaded 2024-12-31. 3,754 ZN sessions (2010-06-08..2024-12-31);
common exclusions remove 228 (195 early closes, 118 bond-market closures, 3 data-quality, 1 without
RTH; overlapping). A prior settlement was found for every remaining session of every root. 754
sessions are 08:30 (BLS) release days, 519 are 10:00 release days. desk-v2: the variable was not
set, so no desk-v2 figure is reported.

## Results

Net is desk-v1 at USD 3k DV01 per order; "t" is the floored daily t; "stress" is the net under one
tick per side plus fees. Each cell: events, gross / net bp per event, t.

| card / arm | development | validation | recent | dev stress net |
|---|---|---|---|---|
| TAILREV-1 H1 (ZN, 08:25 entry) | 127, -0.32 / -0.38, -1.22 | 81, -0.04 / -0.09, -0.18 | 25, -1.93 / -1.98, -1.61 | -0.75 |
| TAILREV-1 S1 (15:00 entry) | 126, -0.09 / -0.14, -0.35 | 80, -0.26 / -0.31, -0.47 | 25, -3.31 / -3.36, -1.87 | -0.51 |
| TAILREV-1 S2 (4-root strip) | 513, -0.18 / -0.23, -1.11 | 293, +0.33 / +0.28, +0.73 | 123, -0.81 / -0.85, -1.37 | -0.50 |
| SMT-1 H1 (ZN vs ZB) | 338, -0.29 / -0.34, -7.84 | 139, -0.26 / -0.32, -4.74 | 77, -0.27 / -0.33, -3.45 | -0.71 |
| SMT-1 S1 (ZN vs ZF) | 289, -0.25 / -0.31, -6.94 | 134, -0.16 / -0.21, -2.76 | 64, -0.07 / -0.12, -0.76 | -0.67 |
| SMT-1 S2 (ZN-ZB curve) | 328, +0.02 / -0.07, -1.71 | 134, -0.01 / -0.10, -1.46 | 75, +0.12 / +0.04, +0.28 | -0.71 |
| ONINV-1 H1 (ZN 08:20) | 1,046, -0.14 / -0.19, -2.71 | 491, -0.29 / -0.35, -2.36 | 267, -0.30 / -0.35, -1.53 | -0.56 |
| ONINV-1 S1 (08:35 entry) | 978, -0.03 / -0.08, -1.24 | 467, -0.28 / -0.33, -2.63 | 248, +0.01 / -0.04, -0.22 | -0.45 |
| ONINV-1 S2 (ZF + ZB) | 2,122, -0.09 / -0.13, -2.47 | 1,004, -0.23 / -0.27, -2.28 | 541, -0.27 / -0.30, -1.54 | -0.41 |
| SETLVL-1 H1 (ZB fade) | 1,015, -0.02 / -0.05, -3.07 | 475, -0.05 / -0.08, -3.03 | 200, -0.06 / -0.09, -1.76 | -0.32 |
| SETLVL-1 S1 (ZB break) | 724, -0.12 / -0.15, -7.20 | 368, -0.14 / -0.17, -5.57 | 131, -0.22 / -0.25, -3.96 | -0.42 |
| SETLVL-1 S2 fade (ZN) | 967, -0.06 / -0.11, -4.71 | 412, +0.03 / -0.02, -0.62 | 225, +0.08 / +0.03, +0.54 | -0.48 |
| SETLVL-1 S2 break (ZN) | 707, -0.23 / -0.28, -9.49 | 287, -0.21 / -0.26, -5.30 | 152, -0.33 / -0.38, -4.85 | -0.65 |
| OPENVOL-1 H1 (ZN, 4 windows) | 814, -0.04 / -0.09, -2.02 | 430, -0.09 / -0.14, -2.15 | 213, -0.01 / -0.07, -0.57 | -0.46 |
| OPENVOL-1 S1 (overnight windows) | 648, -0.03 / -0.08, -1.67 | 340, -0.10 / -0.15, -2.42 | 165, -0.04 / -0.10, -0.83 | -0.45 |
| OPENVOL-1 S2 (ZF + ZB) | 1,607, -0.01 / -0.04, -1.33 | 841, -0.05 / -0.08, -1.65 | 444, -0.08 / -0.11, -1.07 | -0.33 |
| FVG-1 H1 (ZN 10-11, 3 min) | 430, -0.35 / -0.40, -8.34 | 205, -0.26 / -0.32, -3.54 | 108, -0.59 / -0.65, -7.95 | -0.77 |
| FVG-1 S1 (London 03-04) | 590, -0.43 / -0.49, -11.04 | 284, -0.33 / -0.39, -5.04 | 137, -0.57 / -0.63, -5.82 | -0.86 |
| FVG-1 S2 (5 min) | 312, -0.22 / -0.27, -3.33 | 136, -0.33 / -0.39, -3.94 | 78, -0.45 / -0.51, -2.97 | -0.64 |
| RELBRK-1 H1 (ZN low, 60 min) | 42, -0.41 / -0.47, -1.29 | 28, +0.44 / +0.38, +0.65 | 19, +0.92 / +0.86, +0.97 | -0.84 |
| RELBRK-1 S1 (15 min) | 42, -0.27 / -0.32, -1.32 | 28, +0.29 / +0.24, +0.62 | 19, -0.10 / -0.16, -0.21 | -0.70 |
| RELBRK-1 S2 (ZN high, long) | 43, -0.14 / -0.19, -0.53 | 18, -1.42 / -1.47, -1.62 | 13, +0.93 / +0.87, +1.06 | -0.56 |
| RELBRK-1 S3 (ZB low) | 45, +0.00 / -0.03, -0.11 | 27, +0.58 / +0.55, +1.42 | 19, +0.88 / +0.85, +1.27 | -0.30 |

Per-event iid t on development (H1): TAILREV-1 -1.22, SMT-1 -8.99, ONINV-1 -2.72, SETLVL-1 -3.21,
OPENVOL-1 -1.96, FVG-1 -8.97, RELBRK-1 -1.30. Gross over the desk round trip (development, H1):
-5.9, -5.3, -2.5, -0.7, -0.7, -6.4, -7.6; the only arms with positive development gross are SMT-1
S2 (+0.2x) and RELBRK-1 S3 (+0.07x). Top-5 shares are not meaningful when net is negative (all H1
development nets are negative; values in `results.json`). By calendar year (all windows), H1 net is
positive in 4 of 15 years (TAILREV-1), 0 (SMT-1), 0 (ONINV-1), 3 (SETLVL-1), 2 (OPENVOL-1), 0 (FVG-1)
and 7 (RELBRK-1). Every H1 is negative in all three development sub-periods.

### Gates

- **L0 (development, H1): no card passes.** Every H1 fails the t, sub-period, 3x-gross and MDE
  rules; RELBRK-1 also has only 42 development events (underpowered).
- **Holm over each card's arms (development, one-sided): every adjusted p = 1.00.**
- **Book admission: no arm of any card is a candidate.** Every H1 fails development net > 0 and
  development t >= 1.0. Daily correlations with the EOM-1 proxy are small (|r| <= 0.06 for H1 on
  development and validation together; the largest of any registered arm is SMT-1 S1 at 0.09).
  H1 daily nets are uncorrelated with each other on development (|r| <= 0.06).
- **Recent net > 0:** only RELBRK-1 H1, S2, S3 and SETLVL-1 S2-fade and SMT-1 S2 are positive in
  2023-2024; none passes the earlier gates.
- **RELBRK-1's own rule (validation net > 0 with t >= 2.0 and recent net > 0): fails.** H1
  validation net +0.38 bp on 28 events with t 0.65; recent +0.86 bp on 19 events, t 0.97. S3 (ZB)
  is the strongest arm in 2019-2024 (validation +0.55 bp, t 1.42; recent +0.85 bp, t 1.27) but is
  zero in development and also fails t >= 2.0. On 08:30 BLS days only 89 of 508 candidate sessions
  break a fresh prior-session low in the first 15 minutes, which is too few to judge a 0.5-bp edge.
- **One-tick stress:** every arm is negative in development; at or above zero only in
  validation for RELBRK-1 H1 and S3 and TAILREV-1 S2, and in recent for RELBRK-1 H1, S2 and S3
  (13-19 events).

### Report-only items

- **SETLVL-1 bounce diagnostic: the settlement is a real overnight level.** First touches of the
  prior settlement hold (the close 15 minutes later is not beyond it) more often than touches of 20
  random levels from the same overnight range: ZB +5.6 pp (88.4% vs 82.8%, t 5.1) in development,
  +5.3 pp (t 3.3) in validation, +2.9 pp (t 1.1) in recent; ZN +4.7 pp (t 5.0), +5.0 pp (t 2.8),
  +3.6 pp (t 1.7). Yet the fade at the touch (H1) earns -0.02 bp gross a trade and the break
  (S1) loses: the hold is too small next to a 3-tick stop and a 6-tick target to pay the spread.
  The random-level range uses the whole overnight window (not causal), as in Osler.
- **OPENVOL-1 by window (development net bp, t):** 18:00 -0.12 (-1.99), Tokyo (batch clock) -0.04
  (-0.43), London 03:00 -0.09 (-1.08), US 08:20 -0.11 (-0.90). With the true Tokyo open (ruling 22)
  H1 is -0.12 (-2.94) in development and -0.10 (-1.34) in validation: no better.
- **ONINV-1 by release day (development net bp, t):** 08:30 release days -0.36 (-1.91, 205
  events), other days -0.15 (-2.01, 841). The settlement target is reached in 30% of H1 trades;
  the rest exit at 11:00 with a loss on average.
- **Exit mix (development):** SMT-1 H1 stops 283 of 338 (the stop one tick above the breakout
  extreme is tight); FVG-1 H1 stops 371 of 430 (743 of 1,242 setups fill 2010-2024); SETLVL-1 H1
  stops 236, targets 93, time 686.
- **Gap-stop sensitivity:** identical to the rule fill to six decimals in every arm (1-second
  bars rarely open more than a tick away).
- **TAILREV-1 per root (development net bp, t):** ZF -0.24 (-1.04), ZB -0.17 (-0.59), UB -0.11
  (-0.42); all positive in validation (+0.26 to +0.59) and negative in recent.

## Verdict (screen B)

All seven cards fail L0 on development and none is a book candidate; RELBRK-1 fails its own
validation-plus-recent rule. The practitioner rules lose before costs in most arms (SMT-1, FVG-1 and
SETLVL-1's break arm lose 0.1-0.4 bp a trade gross, with daily t between -3 and -11), and no
secondary rescues a card. The one positive finding is descriptive: the prior settlement does act as
an overnight level (about +5 pp more holds than random levels, in development and validation), but
the edge is far too small to trade at desk-v1.

## Limits

- 1-minute bars set the triggers (intra-minute order unknown); 1-second bars set every stop,
  target and limit fill. Stop and target in the same second count as the stop.
- The 08:30 calendar holds only BLS releases; weekly claims, Census and BEA days are not release
  days here (ruling 8), so RELBRK-1 and the OPENVOL-1 08:20 window miss part of the release sample.
- OPENVOL-1's Tokyo clock follows the batch text, which is the reverse of the Tokyo open; the true
  clock is reported and is no better.
- Durations are fixed proxies (ZN 6.3, ZF 4.5, ZB 15, UB 22).
