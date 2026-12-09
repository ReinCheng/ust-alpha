# L0 batch 41, screen B1 (Claude, independent build): MBS-1 and SPK-2

Run `claude-r1-20261209`. Script `run_b41b1.py` (sha256 `1a8a7fc82166...`, full hash in
`results.json` and every trials row). Tests `test_run_b41b1.py`: 21 tests (19 known-answer tests on
synthetic data, among them the MBS-1 `assert_causal` check, the SPK-2 no-lookahead check and the
seal guard; 2 `localdata` tests: the seal of the written results and the tick sizes). All pass;
`ruff format` and `ruff check` are clean. Outputs: `results.json` (every aggregate, the rulings, the
data notes) and `trials.jsonl` (132 rows, cost id `desk-v1`, samples development, validation and
recent, no nulls).

Rules: the batch-41 pre-registration (`batch_2026-12-09_b41_closure.md`), the card text in the
2026-12-07 gap scan (Rank 8 MBS-1, Rank 9 SPK-2, "Exact L0 rule") and the batch-31 common rules.

**Independence.** I did not read any other b41 folder. I read the b37b screen for the trials schema
and the conventions it shares (cost loading, seal guard, admission checks). The shared harness
`ustalpha.screen` was read for its mark and roll conventions (PROCESS 2b) but not used. The marks,
roll handling, event booking and EOM-1 proxy are my own code.

**Seal.** Nothing dated 2025-01-01 or later was used. Latest date loaded per input
(`results.json` `loaded_through`): 1-minute panel, norm bars, rolls and GSW 2024-12-31; the speech
file 2024-12-03 (its last pre-seal row). The partitioned tables were filtered by year and session
before loading. The speech CSV was filtered row by row while it was streamed. The GSW CSV has no
partitions, so it was cut right after parsing.

**Positive control.** My own EOM-1 proxy (long ZN over the last three marked sessions of each
month, 175 events) has a development floored daily t of +3.2 and validation +2.2, as expected.

## Verdict

**Neither card passes L0, and neither has a book candidate.** Every arm fails all four L0 gates on
development. MBS-1 is also underpowered (69 development events, under 100). Development net is
negative in all four arms.

| arm | development: trades; net bp; floored t | validation | recent | L0 | book |
|---|---|---|---|---|---|
| `MBS-1/H1/b41b1` (ZN, 1 session) | 69; -1.31; -1.82 | 55; +0.05; +0.05 | 46; -1.37; -1.15 | fail (0/4, underpowered) | no |
| `MBS-1/S1/b41b1` (ZN, 3 sessions) | 69; -0.66; -0.45 | 55; -0.87; -0.42 | 46; -1.39; -0.63 | fail (0/4, underpowered) | n/a (secondary) |
| `MBS-1/S2` (mortgage gate) | not run | not run | not run | not run | - |
| `SPK-2/H1/b41b1` (ZN) | 111; -0.24; -1.51 | 80; +0.10; +0.26 | 76; -0.02; -0.08 | fail (0/4) | no |
| `SPK-2/S1/b41b1` (ZF) | 110; -0.08; -0.57 | 84; +0.09; +0.24 | 75; +0.16; +0.73 | fail (0/4) | n/a (secondary) |

- **MBS-1.** Large 20-session yield breaks with the trend did not continue over the next one or
  three sessions. They partly reversed: H1 gross is -1.25 bp per trade in development and -1.32 in
  recent. The reversal is not significant either (H1 floored t -1.82), so it is not a lead. The
  card's own power note holds: the validation MDE (1.99 bp for H1, 3.92 for S1) is above any
  plausible effect.
- **SPK-2.** The 15-minute reaction to non-Chair Board speeches does not continue from S+16m to
  S+120m. Development gross is -0.18 bp (ZN) and -0.04 bp (ZF), below the round trip, and the
  validation MDE is about 0.43 bp, far above the card's 0.05-0.15 bp expectation. ZF is positive in
  validation and recent (+0.09, +0.16) but negative in development (-0.08). As a secondary it
  cannot be admitted.

## Results

### Per window (desk-v1, USD 3k DV01 per order; bp of yield per trade)

Each cell: trades; gross / net bp per trade; event t / floored daily t.

| arm | development | validation | recent |
|---|---|---|---|
| `MBS-1/H1/b41b1` | 69; -1.25 / -1.31; -1.92 / -1.82 | 55; +0.11 / +0.05; +0.05 / +0.05 | 46; -1.32 / -1.37; -1.17 / -1.15 |
| `MBS-1/S1/b41b1` | 69; -0.60 / -0.66; -0.49 / -0.45 | 55; -0.82 / -0.87; -0.49 / -0.42 | 46; -1.33 / -1.39; -0.94 / -0.63 |
| `SPK-2/H1/b41b1` | 111; -0.18 / -0.24; -1.59 / -1.51 | 80; +0.15 / +0.10; +0.33 / +0.26 | 76; +0.03 / -0.02; -0.09 / -0.08 |
| `SPK-2/S1/b41b1` | 110; -0.04 / -0.08; -0.53 / -0.57 | 84; +0.13 / +0.09; +0.31 / +0.24 | 75; +0.20 / +0.16; +0.74 / +0.73 |

### Development checks

| arm | gross / round trip | one-tick stress net | sub-period net (trades): 2010-12, 2013-15, 2016-18 | validation MDE | Holm p | L0 gates met | underpowered | L0 | corr EOM-1 dev / val / rec / pooled |
|---|---|---|---|---|---|---|---|---|---|
| `MBS-1/H1/b41b1` | -23.1 | -1.68 | -1.51 (29), -1.51 (29), -0.23 (11) | 1.99 | 0.14 | 0/4 | yes | fail | -0.02 / +0.02 / +0.02 / -0.00 |
| `MBS-1/S1/b41b1` | -10.5 | -1.06 | -1.84 (29), -0.15 (29), +1.12 (11) | 3.92 | 0.65 | 0/4 | yes | fail | +0.02 / -0.12 / -0.06 / -0.05 |
| `SPK-2/H1/b41b1` | -3.3 | -0.62 | -0.58 (27), -0.37 (40), +0.10 (44) | 0.44 | 0.26 | 0/4 | no | fail | -0.03 / +0.10 / +0.03 / +0.04 |
| `SPK-2/S1/b41b1` | -0.9 | -0.41 | -0.27 (26), -0.29 (43), +0.27 (41) | 0.42 | 0.57 | 0/4 | no | fail | -0.03 / +0.09 / +0.03 / +0.04 |

Holm adjusts over the arms run within each card (MBS-1: H1, S1; SPK-2: H1, S1).

### Book admission (batch 16 + batch 31, H1)

| check | MBS-1 H1 | SPK-2 H1 |
|---|---|---|
| daily mean net > 0, development / validation | no / yes | no / yes |
| development floored t >= 1.0 | no | no |
| mean without the 5 best days > 0, dev / val | no / no | no / no |
| largest year share <= 40% dev / <= 60% val | no (net <= 0) / no (one year is 7.2x the total) | no (net <= 0) / no (2.1x) |
| correlation with EOM-1 < 0.3 | yes | yes |
| recent net > 0 | no | no |
| **book candidate** | **no** | **no** |

SPK-2 S1 (ZF) would fail the same development checks. As a secondary it is never admitted.

## Data notes

- ZN and ZF: 3,640 marked sessions each from 2010-06-08 to 2024-12-31. The panel's front symbol
  matched `rolls_volume.parquet` on every marked session. There were no roll gaps (the next
  contract always had a 14:00-14:59 bar on the roll session).
- MBS-1: 170 triggers in all windows (69 / 55 / 46). None was dropped at a roll or at the seal.
  Development has 39 long and 30 short trades.
- SPK-2 filter path (rows dated before 2025): 1,056 items, 748 non-Chair Board speeches and
  testimonies, 714 outside blackout, 683 with a cover time, 494 in 08:00-14:45, 338 clear of the
  release clocks and 335 distinct times. Of these, 27 fall on a day with no session or mark, 41
  (ZN) or 39 (ZF) have a zero 15-minute move, and 267 (ZN) or 269 (ZF) trade. Four pre-recorded
  items are kept. No event was dropped for stale prices.
- The card expected about 350-400 development events. The filters leave 111: the time window, the
  release clocks and the PDF-time requirement each remove a large share.

## Rulings (fixed before any return was computed; full text in `results.json`)

1. Seal: filtered reads and a guard that records the latest date per input.
2. Windows: an event belongs to the window of its entry session. Its P&L is booked on the sessions
   it spans. An exit after 2024-12-31 drops the event (none did).
3. Data: front contract of the rates_1m panel v2, checked against `rolls_volume`. The 2014-10-03
   exclusion from `configs/data_quality.csv` is applied; flagged rows are kept.
4. Marks (PROCESS 2b C1): close of the last 14:00-14:59 bar. Rolls happen at the 15:00 mark of the
   last session before the switch, priced from the next contract's own bar. A return never spans
   two contracts, and a roll inside a hold costs two orders.
5. Yield units: return = price change x 100 / dv01_bp of the earlier session (RISK-1 DV01, GSW
   strictly before). ZN yield change = minus that.
6. MBS-1: the yield path is the cumulative 15:00-to-15:00 yield change. The trigger needs |dy| > 8
   bp, a break of the max (min) of the previous 20 marked sessions, and the trailing 20-session
   change **to d-1** with the same sign. A change that includes d is implied by the break, which
   would make the card's third condition empty. Yield up-break -> short ZN, entered at the
   triggering 15:00 mark (as the card states). H1 exits 1 session later, S1 3 sessions later;
   overlapping trades stack.
7. MBS-1 S2: FRED `MORTGAGE30US` is not on disk, so S2 was not run (as the batch file prescribes).
8. SPK-2 events: speech or testimony; role Vice Chair, Vice Chair for Supervision or Governor; not
   in blackout; PDF cover time; S in 08:00-14:45 New York. **Release clock rule:** an event is
   excluded whenever 08:30, 10:00, 13:00 or 14:00 lies in [S-5m, S+16m], on any day. The local
   08:30 and 10:00 calendars miss many releases (retail sales, GDP, housing, sentiment), so every
   such clock is treated as scheduled. The rule can only remove events. Identical S counts as one
   event; pre-recorded items are kept.
9. SPK-2 prices: P(T) = close of the last bar with volume starting before T, at most 10 minutes
   old. Direction = sign(P(S+15m) - P(S)). Entry is P(S+16m) and exit P(S+120m), in the same
   contract and session.
10. Costs: desk-v1 per order at 3k (never written). Stress: one tick per side (ZN 1/64, ZF 1/128)
    plus USD 1.25 per contract per side.
11. Statistics: event t (iid). Floored daily t = mean / max(iid, NW10, NW21) SE over every marked
    session of the window (flat ones included, plus spill-over sessions of holds). Gross / round
    trip = mean gross / mean desk-v1 round trip.
12. L0 gates as batch 31. Under 100 development trades = underpowered.
13. Book admission as batch 16 plus recent net > 0; H1 only.
14. EOM-1 proxy: own build on the same marks and costs.
15. Holm within card over the arms run.
