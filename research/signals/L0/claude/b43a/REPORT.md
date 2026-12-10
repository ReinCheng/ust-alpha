# L0 batch 43 screen A (Claude): XFLOW-1 and EVBETA-1

Binding: `research/signals/L0/batch_2026-12-09_b43_breadth2.md` (pass rules and common rules), the
batch 31 "Common rules" it points to, and the "Exact rule" sections of cards 2 (XFLOW-1) and 5
(EVBETA-1) in `research/ideas/round42_2026-12-09/SCOUT_BREADTH.md`. Run id `claude-r0-20261209`,
cost `desk-v1` at USD 3k DV01 per order, stress one tick per side. Code `run_b43a.py`, tests
`test_run_b43a.py`. Windows: development 2010-06-07..2018-12-31, validation 2019-2022, recent
2023-2024, all computed in one run and reported apart. Nothing dated 2025-01-01 or later is read.
This build was written without reading any other batch 43 build.

## Rulings (written before any return was computed)

The files are silent on these points; each ruling was fixed before the first run.

### Common

1. **Tape and clock.** One tape for both cards: the 1-second OHLCV bars of `data/norm/v1/ohlcv-1s`
   (the normalised copy of the Databento `A/ust/ohlcv-1s` files the XFLOW card names), front
   contract only. `ts_event` is the bar start (UTC), converted to New York with `zoneinfo`. Only
   bars on the New York calendar day equal to the CME `session_date`, 07:00-16:00 New York, are
   used. px(T) = close of the last front bar that starts before T (a bar exists only if it traded).
   EVBETA-1 names the 1-minute panel `rates_1m/v2` for minute closes; px(T) from 1-second bars is
   the same last-trade price at the same clock, so one tape serves both cards.
2. **Seal.** Partitions after 2024 are never opened; rows are filtered on `session_date` in the
   partition year and before 2025-01-01 at read time; a test asserts the latest session loaded is
   before 2025-01-01. The rolls file and every calendar are cut at 2024-12-31 before use.
3. **Front contract.** `front_id` of `data/ref/v1/rolls_volume.parquet` for the session. Every price
   of a trade comes from that contract in that session, so no trade crosses a roll.
4. **Session list.** Sessions = ZN sessions with a front bar starting between 08:20 and 15:00 New
   York and a front bar starting in [15:00, 16:00). CME early-close and holiday sessions are thereby
   not sessions. Whole-session exclusions (both cards): `configs/data_quality.csv` rows with action
   `exclude` and the vendor-gap `flag` rows (2014-10-03, 2020-02-27, 2020-02-28, 2020-06-30);
   Treasury buyback days (`data/ops/tsy_buybacks.csv`) from 2024-05-01 (common rule).
5. **Stale prices.** A clock price is valid only if its bar starts within 600 s before the clock;
   otherwise it is missing and anything that needs it is dropped.
6. **Units.** Yield change of a root over [a, b] = -10^4 x (px(b)/px(a) - 1) / D (positive = yield
   up), with the library's fixed durations `ustalpha.book.mtm_sources.DURATION` (ZT 1.9, ZF 4.1, ZN
   6.3, TN 8.4, ZB 13.5, UB 18.5; the OFI-1 values). P&L in bp of yield per USD 3k DV01 of the main
   leg (a DV01-neutral spread: P&L = main-leg yield change minus hedge yield change, signed).
7. **Entry and exit fills.** Entry at the named entry clock E with decision clock t: px(E) if its bar
   starts at or after t; otherwise the first trade at or after E within 60 s; otherwise the leg has
   no fill and the trade is skipped (every leg must fill). Exit = px(X), with no staleness limit;
   if the exit bar is not later than the entry bar, that leg's change is zero.
8. **Costs.** desk-v1 through `ustalpha.eval.desk_cost.load()` (the private table), one order cost
   at USD 3k DV01 per root, two orders per leg per round trip, never printed or written. A leg
   holding a share w of the 3k DV01 unit is charged w times its 3k round trip (the 3k bp rate:
   batch rule "every leg at 3k"). Stress: one tick per side plus USD 1.25 per contract per side, in
   bp at the leg's entry price (tick / px x 10^4 / D per side; fee / contract DV01), weighted like
   the cost. Ticks are read from the tape: the smallest positive change of front closes per root and
   year, snapped to the CME grid {1/256, 1/128, 1/64, 1/32}.
9. **Statistics.** Per-trade gross, cost, net. Daily series = net summed per session, zero on the
   other sessions of the window (ruling 4 list). Decision t ("floored t") = mean / max(iid SE, NW lag
   10 SE, NW lag 21 SE) of the daily series. Per-trade iid t reported beside.
10. **L0 gates (development, PROCESS section 1 / batch 31).** Floored t >= 2.0; net > 0 in 2 of 3
    sub-periods (2010-06-07..2012, 2013-15, 2016-18); gross >= 3x round trip, read as mean gross /
    mean cost per trade (sized trades: both scale with size); validation MDE = 2.0 x sd(net per
    trade) / sqrt(4 x development trades a year) <= development mean net. Under 100 development
    trades: underpowered, cannot pass on t alone.
11. **Book admission (batch 16 + batch 31).** Net > 0 in development and validation; development
    floored t >= 1.0; mean daily net without the five best days > 0 in each window; largest calendar
    year <= 40% of development net and <= 60% of validation net; daily correlation with the EOM-1
    proxy < 0.3 on pooled development and validation sessions; recent net > 0. Only H1 can be
    admitted; secondaries are reported.
12. **EOM-1 proxy** (as batch 31 screen A). Long ZN from px(15:00) of E-3 to px(15:00) of E (E = last
    session of the month in the ruling 4 list), booked as daily 15:00-to-15:00 yield-bp returns on
    E-2, E-1 and E, zero when the front changed between the two sessions, zero elsewhere. No cost.
13. **Holm.** Within each card, over H1 and its secondaries (XFLOW-1: H1, S1, S2; EVBETA-1: H1, S1),
    per window, two-sided normal p of the floored t. Information only.
14. **Batch pass rule.** A card passes only if this build and build B agree; this report gives build
    A's side only.

### XFLOW-1

15. **Roots and roll sessions.** ZT, ZF, ZN, TN, ZB, UB front. TN only from 2016-01-12
    (`data_quality.csv`: earlier TN is another contract). A roll session = a session flagged `rolled`
    for any of the six roots, plus the session before it (the old front's last session; on the bars
    the volume has usually already moved to the new contract that day). Roll sessions are removed
    from trading and from every 20-session history.
16. **Grid and windows.** Grid T = 08:40, 08:50, ..., 14:40 New York (37 points). The flow and price
    window of T is [T - 10 min, T). Exclusion windows (closed intervals, New York): [release - 5 min,
    release + 20 min] for every 08:30 date in `us_bls_0830_2009_2026.csv` and every 10:00 date in
    `us_1000_rule_releases.csv`; on coupon-auction days (`treasury_auctions_notes_bonds.csv`, all
    rows) 12:55-13:20, and [close - 5 min, close + 20 min] if the closing time differs from 13:00;
    on FOMC days (every date in `fomc_events.csv`) [13:55, 17:00]; every day [14:45, 15:05]; on the
    last session of the calendar month (ruling 4 list) [14:30, 17:00]. A grid point is
    history-eligible if T is in no window. A trigger is trade-eligible if no window meets [T, exit]
    (so no position is held into a release, auction, FOMC, settlement or month-end window).
17. **Flow.** Tick rule on the front's 1-second bars of the session (07:00-16:00): sign of each bar's
    close minus the previous bar's close; a zero change keeps the last sign; the first bar of the
    session has sign 0 until a change. Signed DV01 flow of a bar = sign x volume x contract DV01 at
    the bar's close (px x face/100 x D x 10^-4 USD per bp; face ZT 200k, others 100k). F_r(T) = sum
    over the bars starting in [T - 10 min, T). S = sum of F_r over the session's roots.
18. **Root set of a session.** The roots with front bars on that session and on each of the previous
    20 clean sessions (TN therefore joins 20 clean sessions after its start). S, the regressions and
    the neighbours use that set; a grid point enters a fit or triggers only if every root of the set
    has a valid px(T) and px(T - 10 min).
19. **Fits (once per session, strictly earlier data).** History = the history-eligible grid points
    of the previous 20 clean sessions. beta_r: OLS of F_r on S through the origin (I_r = F_r - beta_r
    S has no intercept in the card). sd of I_r: sample sd of the fitted I_r over the history points
    in the same time block. Time blocks: 08:40-09:30, 09:40-10:30, 10:40-11:30, 11:40-12:30,
    12:40-13:30, 13:40-14:40 (hour blocks; one 10-minute slot over 20 sessions has only 20 points).
    e_r: OLS through the origin of r's 10-minute yield change on the other roots' changes; e_r =
    actual minus fitted; its sd = sample sd of the history residuals (all blocks). At least 10
    points per block and 100 points per fit, else no value.
20. **Trigger.** |z_r| >= 3, sign(e_r) = -sign(z_r) (buy flow pushes yield down), |e_r| >= sd(e_r).
21. **Trade.** Decision at T, entry px(T + 1 min) by ruling 7, main root r against the equal-DV01
    average of its neighbours in the root set's maturity order (ZT: ZF; ZF: ZT, ZN; ZN: ZF and TN,
    or ZB before TN joins; TN: ZN, ZB; ZB: TN or ZN, UB; UB: ZB). Main leg 3k DV01; the hedge side 3k
    DV01 split equally. Direction closes e_r: P&L = -sign(e_r) x (dy_r - mean of neighbours' dy).
    H1 exit T + 11 min (10-minute hold); S1 exit T + 31 min; S2 = H1 trades whose main root is ZN.
    No new trade with main root r while a trade with main root r is open (its exit after the new
    entry), per arm, in grid order; several roots may trigger at the same T. Cost = main round trip
    + mean of the neighbours' round trips (ruling 8).

### EVBETA-1

22. **Events.** Group 08:30: every date in `us_bls_0830_2009_2026.csv` (one event per date). Group
    10:00: every date in `us_1000_rule_releases.csv` (ISM manufacturing, ISM services, Conference
    Board; one event per date), all rows including `january_uncertain` (the card names the file).
    A date with both groups gives two events. Events must be on the ruling 4 session list.
23. **Moves.** R = release time. m = ZF yield change from px(R) (the last trade before R) to
    px(R + 5 min). For k in ZT, ZN, ZB, UB: dy5_k over the same clocks; D_k = k's yield change
    from px(R) to px(15:00). An event enters k's history if m, dy5_k and D_k are valid.
24. **Beta and gap.** b_k = OLS slope (with intercept) of D_k on m over the previous 40 valid
    events of the same group, strictly earlier dates. u_k = dy5_k - b_k m. sd(u_k) = sample sd of
    dy5_k - b_k m over those same 40 events. No trade before 40 history events exist (history may
    start in 2010-06; it may cross window edges).
25. **Trade.** Decision at R + 5 min, entry px(R + 6 min) by ruling 7, k against ZF DV01-neutral,
    size w = clip(|u_k| / sd(u_k), 0, 2) units of 3k DV01, P&L = w x (-sign(u_k)) x (dy_k - dy_ZF)
    from entry to exit. H1 exit px(15:00); S1 exit px(R + 90 min). Cost and stress = w x (k's + ZF's
    3k round trip) (ruling 8). u_k = 0 is no trade. Four pairs per event; per-trade figures are per
    pair trade (bp per 3k DV01 unit, size included).
26. **No other exclusions.** The card excludes nothing else (FOMC, auction and roll sessions are
    kept); a missing 15:00 mark or entry fill drops that pair.

## Data checks (counts only)

- Seal: the latest session loaded is 2024-12-31; no partition after 2024 was opened.
- Sessions (ruling 4): 3,641 in 2010-06-07..2024-12-31; excluded whole: 1 data-quality day (the
  other vendor-gap days are not in the list: no 15:00 bar) and 37 buyback days from 2024-05-01;
  3,603 sessions used.
- Ticks read from the tape: ZF 1/128, ZN and TN 1/64, ZB and UB 1/32 in every year; ZT 1/128 in
  2010-2018 and 1/256 from 2019.
- XFLOW-1: 141 roll sessions removed (ruling 15), 3,462 clean sessions; 94% of grid points are
  history-eligible. Triggers (all grid points): 4,576 (ZT 1,207, ZF 798, ZN 524, TN 380, ZB 605,
  UB 1,062), 183-421 a year; 3,436 trade-eligible for H1 and 3,138 for S1 before the one-position
  rule and fills.
- EVBETA-1: 744 08:30 event sessions and 513 10:00 event sessions; every event has valid m, dy5 and
  D for all four pairs. 30 of the 10:00 dates are `january_uncertain` in the file (kept, ruling 22).

## Results

Net = desk-v1 at USD 3k DV01 per order; bp of yield per trade (per 3k DV01 unit, EVBETA size
included); t = floored daily t (ruling 9); G/RT = mean gross / mean round trip; stress = net with one
tick + fees per side instead of desk-v1.

| arm | window | trades | gross bp | net bp | t | G/RT | stress net bp | stress t |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| XFLOW-1 H1 (10 min) | development | 2,186 | +0.022 | -0.058 | -7.82 | 0.28 | -0.83 | -22.2 |
| | validation | 887 | +0.008 | -0.071 | -7.79 | 0.10 | -0.67 | -19.2 |
| | recent | 336 | +0.000 | -0.079 | -4.27 | 0.00 | -0.80 | -12.1 |
| XFLOW-1 S1 (30 min) | development | 1,925 | +0.043 | -0.037 | -3.99 | 0.54 | -0.80 | -22.5 |
| | validation | 782 | +0.015 | -0.065 | -4.17 | 0.18 | -0.66 | -17.9 |
| | recent | 299 | +0.006 | -0.073 | -2.70 | 0.08 | -0.79 | -12.1 |
| XFLOW-1 S2 (ZN only) | development | 273 | +0.019 | -0.071 | -6.23 | 0.21 | -0.75 | -13.9 |
| | validation | 69 | +0.005 | -0.089 | -3.88 | 0.05 | -0.74 | -8.1 |
| | recent | 27 | +0.017 | -0.077 | -2.34 | 0.18 | -0.84 | -5.0 |
| EVBETA-1 H1 (to 15:00) | development | 2,592 | +0.002 | -0.054 | -1.08 | 0.04 | -0.57 | -10.3 |
| | validation | 1,362 | +0.036 | -0.026 | -0.31 | 0.58 | -0.51 | -5.5 |
| | recent | 660 | +0.133 | +0.079 | +0.54 | 2.44 | -0.41 | -2.8 |
| EVBETA-1 S1 (R + 90 min) | development | 2,592 | -0.000 | -0.056 | -1.90 | -0.00 | -0.57 | -14.8 |
| | validation | 1,362 | +0.032 | -0.030 | -0.61 | 0.52 | -0.51 | -9.0 |
| | recent | 660 | +0.056 | +0.002 | +0.02 | 1.03 | -0.49 | -4.3 |

Development sub-period net (2010-12 / 2013-15 / 2016-18), L0, book admission, Holm (development):

| arm | sub-periods | L0 | book (failed checks) | EOM corr (dev+val) | Holm p dev |
|---|---|---|---|---:|---:|
| XFLOW-1 H1 | - / - / - | fail (all four gates) | no (all but EOM corr) | 0.03 | < 0.0001 (negative) |
| XFLOW-1 S1 | - / - / - | fail (all four gates) | no (all but EOM corr) | 0.02 | 0.0001 (negative) |
| XFLOW-1 S2 | - / - / - | fail (all four gates) | no (all but EOM corr) | 0.02 | < 0.0001 (negative) |
| EVBETA-1 H1 | - / + / - | fail (all four gates) | no (all but EOM corr and recent net) | -0.03 | 0.28 |
| EVBETA-1 S1 | - / - / - | fail (all four gates) | no (all but EOM corr and recent net) | -0.00 | 0.12 |

Reading:

- **XFLOW-1 fails.** The fade has the predicted sign gross in development (H1 gross daily t 3.3, S1
  4.7) but the per-bet gross is 0.02-0.04 bp, 0.3-0.5x the three-leg round trip, against the 3x the
  rule needs; it decays to about zero in validation and recent. Net is negative in every year of
  every window and in every root. The card's own stop rule ("stopped early on gross") applies.
- **EVBETA-1 fails.** Development gross is zero (H1 +0.002 bp per trade at mean size 0.69, gross t
  0.05), net t -1.1; validation and recent gross improve (recent H1 2.4x the round trip, net +0.08 bp,
  t 0.54) but development decides the L0 gate and the admission checks fail on development and
  validation. Only one of three development sub-periods (2013-15) is positive.
- Neither card passes L0 or book admission in this build. Both are cards with fixed rules, so build
  B's verdict is needed only to confirm the fail (batch rule: two builds must agree to pass).

Files: `results.json` (every statistic by window, year, root and side; data counts), `trials.jsonl`
(330 rows, candidate ids `XFLOW-1/{H1,S1,S2}/b43a` and `EVBETA-1/{H1,S1}/b43a`).
