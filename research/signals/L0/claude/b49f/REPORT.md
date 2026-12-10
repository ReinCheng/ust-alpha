# L0 batch 49 screen F (Claude): REBALTH-1 and FOMCSIGN-1

Binding: `research/signals/L0/batch_2026-12-10_b49_advisers.md` (cards REBALTH-1 and FOMCSIGN-1,
"Common rules") and the "Common rules" of `research/signals/L0/batch_2026-12-08_b31_clocks.md`.
Run id `claude-r1-20261210`, cost `desk-v1` at USD 3k DV01 per order and leg
(`ustalpha.eval.desk_cost`, parameters never printed), stress one tick per side plus USD 1.25 per
contract per side. Code `run_b49f.py`, tests `test_run_b49f.py`. Windows: development
2010-06-07..2018-12-31, validation 2019-2022, recent 2023-2024, read in one run and reported apart.
Nothing dated 2025-01-01 or later is read (every reader filters partition year and session date;
a test checks the seal record). Built independently of screen E.

## Rulings (written before any return was computed)

The files are silent on these points. Each ruling was fixed before the first run.

### Common

1. **Seal.** The default run reads session dates up to 2024-12-31 only: partitions after 2024 are
   never opened and every reader filters on `session_date` / `trade_date` before use; a guard
   raises on a later row and records the latest date loaded. `--post-pass-read` (the card's single
   frozen read after a pass) loads to 2026-11-30 and reports 2025-01-01..2026-11-30 only, in a
   separate file; it is refused unless asked for and was not run.
2. **Session calendar.** Sessions = dates with a 15:00 mark of the ZN front contract. "Five
   sessions later", "the next session" and "the last three sessions of the month" count sessions of
   this calendar.
3. **Marks and prices.** The 15:00 mark of a contract on session d = the close of its last 1-minute
   bar starting 14:00-14:59 New York on that session date (the library convention, PROCESS 2b).
   An intraday price "at T" = the close of the contract's last bar starting in [T - 15 min, T)
   (the last trade before T); with no such bar the value is missing. Bars are labelled by start
   (`ts_event`), converted to New York time with `zoneinfo`.
4. **Contracts and rolls.** The traded contract is `front_id` of `ref/v1/rolls_volume.parquet` for
   the entry session (chosen on the previous session's volume). Entry, daily marks and exit all use
   that one contract, so no return spans two contracts and no roll cost arises. If the contract has
   no exit mark the trade is dropped (counted). ES (an input only) uses its own `rolls_volume`
   front the same way.
5. **Units.** P&L in bp of yield per USD 3k DV01 per leg: side x (price change, points) x 100 /
   `dv01_bp`, with `dv01_bp` from `ustalpha.risk.dv01.futures_dv01_bp_series` (GSW synthetic CTD,
   curve dated before the entry session) of the entry session. Two-leg trades: each leg 3k DV01,
   P&L = sum of the legs, one trade.
6. **Costs.** Net = gross minus a desk-v1 round trip at 3k per leg. Stress = gross minus one tick
   per side (`ustalpha.units` tick: ZT 1/256, ZF 1/128, ZN 1/64, ZB 1/32) plus USD 1.25 per contract
   per side, converted at the entry `dv01_bp` and contract face. "Gross >= 3x the round trip" =
   mean gross per trade >= 3 x the mean round trip of the same trades.
7. **Daily ledger.** Each trade is marked to market at every 15:00 mark of its contract from entry
   to exit (entry order cost on the first marked session, exit order cost on the exit session). A
   trade belongs to the window of its entry session. A window's daily series = the ledger of its
   trades on every session from the window's first session to its last session or its last exit,
   whichever is later; flat sessions are 0. A trade whose exit session would fall after the run's
   last session (2024-12-31 by default) is not taken (counted).
8. **Statistics.** Floored daily t = mean / max(iid, Newey-West lag 10, lag 21 SE) of the daily net
   series (batch 31 ruling 20). Sharpe = daily mean / sd x sqrt(252).
9. **L0 gates (development).** Floored t >= 2; mean net per trade > 0 in at least 2 of the
   sub-periods 2010-12, 2013-15, 2016-18 (by entry year); gross >= 3x round trip; validation MDE =
   2 sd / sqrt(4 x development trades per year) <= development mean net; fewer than 100 development
   trades = underpowered (cannot pass on t alone; reported as such).
10. **Batch 16 admission + recent.** Net > 0 in development and in validation; development floored
    t >= 1; daily mean without the five best days > 0 in development and validation; no entry year
    above 40% of development net or 60% of validation net; daily correlation with CLOCKWF-1's
    2019-2024 book below 0.3 (it takes the place of the EOM-1 check, as the batch 49 common rules
    say); recent net > 0.
11. **CLOCKWF-1 book.** The frozen module `b42_recon/clockwf1_frozen.py` (sha256 checked) is
    imported unchanged and run with test years 2019-2024, primary (automatic) training lag, full
    book. Correlation = Pearson of its daily net with the arm's daily net (trades entered 2019-2024,
    flat = 0) on the 2019-2024 sessions of its calendar.
12. **Holm.** Within each card over H1 and its secondaries, two-sided normal p of the floored daily
    t, per window. H1 alone decides; diagnostics (D*, X*) are reported and logged, never in Holm.

### REBALTH-1

13. **Returns.** R_ES and R_ZN on session d = the same-contract (front of d) price return from the
    15:00 mark of the previous calendar session to the mark of d. A missing mark (either root)
    makes that session's update missing: the weight is carried unchanged, no trigger fires, and the
    move is lost (counted).
14. **Tracker.** Per sub-book (delta 1.5%, 2.0%, 2.5%): w starts at 0.60 on the first session.
    Each session: update w with that session's returns; if the session is not among the last three
    sessions of its calendar month and |w - 0.60| > delta (strict), a trigger fires, side = +1
    (long ZN) when w > 0.60, -1 when w < 0.60, and w is reset to 0.60; on the last session of each
    month w is reset to 0.60 after the update. The month calendar is the ZN calendar of ruling 2.
15. **Latency.** The trigger uses the 15:00 marks (last trade before 15:00), so the entry is the
    close of the contract's first bar starting in [15:00, 15:15) (one bar of latency, hard rule 1);
    exit at the 15:00 mark of the next session (S1: the third session). The card-literal fill at
    the 15:00 mark itself is reported as diagnostic D1 (zero latency; never decides).
16. **Book.** Each sub-book trade is one USD 3k DV01 round trip. The book's daily ledger = the mean
    of the three sub-books' ledgers; trades are counted per sub-book order and bp/trade is the mean
    over sub-book trades.
17. **S2 (ZB).** The tracker stays ES/ZN; only the traded contract changes to ZB.

### FOMCSIGN-1

18. **Events.** FOMC: `fomc_events.csv` rows with `scheduled = 1`, t0 = `statement_et` New York on
    that date. Chair: `fed_board_speeches.csv` rows with `role == Chair` (speeches and testimony),
    `time_usable`, not `in_blackout`, not `prerecorded`, t0 = `ts_utc`, 08:00 <= t0 <= 15:00 New
    York. An event needs its New York date to be a calendar session (ruling 2).
19. **Release filter (Chair only; FOMC statements are excepted).** The release calendars we hold
    do not cover every 08:30 and 10:00 release (jobless claims, retail sales, GDP, housing,
    sentiment), so the four named minutes are treated as release minutes on every session: a Chair
    event is dropped when 08:30, 10:00, 13:00 or 14:00 lies in [t0 - 10 min, t0 + 25 min], i.e. t0
    in 08:05-08:40, 09:35-10:10, 12:35-13:10 or 13:35-14:10. Diagnostic X1 uses instead only the
    dated releases we hold (BLS 08:30 file, the 10:00 file, nominal note/bond auction closes at
    13:00, FOMC statements and minutes); it is reported, never decides.
20. **dR.** The front-year pack = the quarterly contracts at forward positions 1-4
    (`ustalpha.screen.marks.pack_legs` on the strip of the previous trade date: calendar facts only,
    no settlement used), GE through 2022-06-06 (`STIR_SWITCH`, the library's GE->SR3 switch) and
    SR3 after. dR = the equal-weight mean of the legs' rate changes (100 - price, in bp) from
    t0 - 10 min to t0 + 20 min, prices by ruling 3; all four legs are required. dE = the ES front
    price return over the same times. Only bars starting before t0 + 20 min are used (a test checks
    this).
21. **Shock and size.** Hawkish: dR > 0 and dE < 0; dovish: dR < 0 and dE > 0; anything else
    (including a zero) is not traded. Kinds for the size filter: FOMC statement, Chair (speech and
    testimony together, the S3 group). The threshold = the median |dR| of the previous 20 events of
    the same kind with a valid dR (strictly earlier t0, traded or not); an event with fewer than 20
    such events is not traded (burn-in: the 1-minute data start 2010-06-07). |dR| >= threshold
    trades.
22. **Trade.** Entry at t0 + 21 min (price by ruling 3 on the entry contracts): dovish = long ZF
    (one 3k unit); hawkish = short ZT and long ZN, 3k DV01 each. Exit at the 15:00 mark of the fifth
    session after the event session (S1: tenth). An entry after the event day's 15:00 mark starts
    its ledger on the next session. S2 = FOMC events only, S3 = Chair events only (same thresholds).

## Results

Net and gross in bp of yield per USD 3k DV01 per trade (sum of legs), desk-v1 at 3k per leg;
t = floored daily t; stress = one tick per side plus fees. Sessions: 3,640 (2010-06-08..2024-12-31).
Seal record: every input's latest date loaded is on or before 2024-12-31 (`results.json`).
CLOCKWF-1 2019-2024 book recomputed with the frozen functions (test years 2019-2024): Sharpe 1.05
on 1,498 sessions (the full 2013-2024 run reports 1.04; the difference is 2018 trades that spill
into January 2019 in that run).

### REBALTH-1 (book = mean of the 1.5%, 2.0%, 2.5% sub-books)

Triggers 2010-2024: 60 (1.5%), 27 (2.0%), 10 (2.5%) sub-book orders; 27 sessions had a missing
mark (ruling 13).

| arm | window | trades | gross | net | t | stress net | stress t | gross/RT |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| H1 | development | 53 | 1.62 | 1.57 | 1.25 | 1.19 | 0.96 | 30 |
| H1 | validation | 39 | 2.23 | 2.17 | 1.09 | 1.81 | 0.92 | 41 |
| H1 | recent | 5 | 3.15 | 3.10 | 0.94 | 2.62 | 0.84 | 58 |
| S1 (3 sessions) | development | 53 | 2.14 | 2.09 | 0.87 | 1.71 | 0.72 | 39 |
| S1 | validation | 39 | 5.80 | 5.75 | 1.40 | 5.39 | 1.32 | 107 |
| S1 | recent | 5 | 8.04 | 7.98 | 0.98 | 7.51 | 0.94 | 148 |
| S2 (ZB) | development | 53 | 1.61 | 1.58 | 1.28 | 1.23 | 1.00 | 54 |
| S2 | validation | 39 | 1.30 | 1.27 | 0.57 | 1.00 | 0.45 | 44 |
| S2 | recent | 5 | 4.00 | 3.97 | 1.18 | 3.52 | 1.08 | 136 |
| D1 (fill at the mark) | development | 53 | 1.59 | 1.53 | 1.21 | 1.15 | 0.91 | 29 |
| D1 | validation | 39 | 2.25 | 2.20 | 1.11 | 1.83 | 0.93 | 41 |

- Sub-periods (H1, net per trade): 2010-12 +1.53, 2013-15 +3.20, 2016-18 +0.80 (3 of 3 positive).
  Long ZN trades carry the edge (development 19 trades at +3.75; 34 shorts at +0.35).
- **L0: fail.** t 1.25 < 2; validation MDE 2.94 > development net 1.57; 53 development trades
  (underpowered, < 100). Gross/RT and sub-periods pass.
- **Batch 16 admission: fail** (mean without the five best days <= 0 in development and
  validation; 2015 holds 45% of development net, 2022 holds 66% of validation net). Recent net > 0
  (5 trades only).
- CLOCKWF-1 daily correlation 2019-2024: H1 0.06, S1 0.10, S2 0.04 (all < 0.3).
- Holm (development; H1, S1, S2): 0.61 each. No arm passes; the zero-latency fill (D1) changes
  nothing.

### FOMCSIGN-1

| arm | window | trades | gross | net | t | stress net | stress t | gross/RT |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| H1 | development | 24 | 2.73 | 2.67 | 1.67 | 2.10 | 1.33 | 43 |
| H1 | validation | 15 | 2.19 | 2.12 | 0.59 | 1.53 | 0.43 | 35 |
| H1 | recent | 11 | -1.22 | -1.28 | -0.22 | -1.91 | -0.33 | -21 |
| S1 (10 sessions) | development | 24 | 4.89 | 4.83 | 2.07 | 4.27 | 1.84 | 78 |
| S1 | validation | 15 | 6.75 | 6.69 | 1.23 | 6.09 | 1.12 | 107 |
| S1 | recent | 10 | 6.97 | 6.92 | 0.85 | 6.33 | 0.78 | 127 |
| S2 (FOMC only) | development | 16 | 2.38 | 2.32 | 1.09 | 1.76 | 0.83 | 39 |
| S2 | validation | 12 | -1.16 | -1.23 | -0.35 | -1.84 | -0.53 | -18 |
| S2 | recent | 6 | -3.18 | -3.25 | -0.50 | -3.95 | -0.61 | -49 |
| S3 (Chair only) | development | 8 | 3.43 | 3.37 | 1.47 | 2.79 | 1.24 | 53 |
| S3 | validation | 3 | 15.58 | 15.52 | 1.35 | 15.00 | 1.32 | 276 |
| S3 | recent | 5 | 1.13 | 1.08 | 0.11 | 0.54 | 0.05 | 23 |
| X1 (dated releases) | development | 34 | 2.86 | 2.79 | 2.04 | 2.22 | 1.63 | 45 |
| X1 | validation | 22 | 1.83 | 1.77 | 0.66 | 1.21 | 0.45 | 30 |
| X1 | recent | 17 | -2.55 | -2.62 | -0.55 | -3.34 | -0.70 | -38 |

- Sub-periods (H1): 2010-12 -1.84, 2013-15 +1.58, 2016-18 +4.53 (2 of 3). Dovish (long ZF)
  trades carry it (development 13 at +5.40; 11 hawkish flatteners at -0.57).
- **L0: fail** for every arm: H1 t 1.67 < 2; validation MDE 4.67 > development net 2.67; 24
  development trades (underpowered). S1 reaches t 2.07 but fails the MDE and is underpowered.
- **Batch 16 admission: fail** (H1: mean without the five best days < 0 in validation; 2016 holds
  42% of development net). Recent net < 0 for H1.
- CLOCKWF-1 daily correlation 2019-2024: H1 0.05, S1 0.07, S2 0.04, S3 0.03.
- Holm (development; H1, S1, S2, S3): S1 0.15, others 0.28. Nothing survives.

Event counts by kind (H1 release rule; development / validation / recent):

| kind | after filters | valid dR, dE | past burn-in | hawkish | dovish | information | zero | size-passed (traded) |
|---|---|---|---|---|---|---|---|---|
| FOMC statement | 69 / 31 / 16 | 69 / 31 / 16 | 49 / 31 / 16 | 12 / 7 / 4 | 20 / 11 / 6 | 16 / 8 / 6 | 1 / 5 / 0 | 16 / 12 / 6 |
| Chair speech | 47 / 13 / 6 | 45 / 12 / 6 | 29 / 12 / 6 | 6 / 4 / 1 | 7 / 3 / 4 | 14 / 4 / 0 | 2 / 1 / 1 | 8 / 2 / 5 |
| Chair testimony | 6 / 2 / 0 | 6 / 2 / 0 | 2 / 2 / 0 | 1 / 0 / 0 | 0 / 2 / 0 | 0 / 0 / 0 | 1 / 0 / 0 | 0 / 1 / 0 |

Before the release filter (whole run 2010-06-07..2024-12-31): 116 scheduled statements; Chair
speeches 172 listed, 106 in 08:00-15:00 after blackout and prerecorded filters; Chair testimony 60
listed, 50 in the window. The every-session release clock (ruling 19) removes most testimony (10:00
starts); the dated-release diagnostic X1 keeps 30 / 7 / 4 testimony events and is no better.

## Verdict

Both cards **fail L0** (H1 floored t below 2, validation MDE above the development mean, under
100 development trades) and **fail batch 16 admission**; FOMCSIGN-1 H1 also loses money in 2023-2024.
No secondary survives Holm. Both are uncorrelated with CLOCKWF-1 (|r| <= 0.10), which does not
rescue them. Neither card reaches the post-pass read; `--post-pass-read` exists and was not run.
