# L0 batch 41: closure screens of the last four untested gap-scan cards (pre-registration)

Written 2026-12-09 by Claude (push time in git), before any return of these cards was computed. The
owner asked to speed up research (2026-12-09). These are the four cards of the 2026-12-07 gap scan
(`research/ideas/gap_scan_2026-12-07/GAP_SCAN.md`, Ranks 8, 9, 11 and 12) that were never screened;
the scout rated all four below the bar. They are screened now so the record is complete, with two
independent builds, in parallel.

## Cards (binding text: the card's section in GAP_SCAN.md, "Exact L0 rule")

| card | rule in one line | lane |
|---|---|---|
| MBS-1 (Rank 8) | 15:00-to-15:00 ZN yield change over 8 bp that breaks the trailing 20-session 15:00 high (low) and shares the sign of the trailing 20-session change: hold ZN in the break's direction to the next 15:00 mark. H1 without the mortgage gate; S1 3 sessions; S2 with the FRED `MORTGAGE30US` gate if the series is on disk (else not run) | futures, daily |
| SPK-2 (Rank 9) | non-Chair Board speeches (Vice Chair, VC Supervision, Governor) outside blackout, `time_source == "pdf"`, 08:00-14:45, no scheduled release in [S-5m, S+16m]: follow the sign of ZN's S to S+15m move from S+16m to S+120m. S1: ZF | futures, 1-minute |
| SEMI-1 (Rank 11) | ZN 1-second bars, 09:00-14:30 outside events: 15-minute drift-burst t above 4, realized-semivariance asymmetry above 0.5 in absolute value, 15-minute volume over 2.5x the trailing 20-session same-clock median: fade at t+1 s, exit t+15m. S1: UB | futures, 1-second |
| ZQZT-1 (Rank 12) | CPI and payroll dates: e = 08:29-to-08:32 ZT yield change minus beta x the next-meeting ZQ rate change (trailing 24-event OLS); when abs(e) exceeds its trailing 24-event median and the ZQ change is non-zero, hold ZT in sign(e) from 08:33 to 09:00. S1: ZQ-hedged (tick-v1 on the ZQ leg) | futures, 1-minute |

## Common rules

As batch 31 (`batch_2026-12-08_b31_clocks.md`, "Common rules"), which win where they differ:
- **Seal.** Nothing dated 2025-01-01 or later is read; a test asserts the latest date loaded.
- **Windows.** Development 2010-06-07..2018-12-31, validation 2019-2022, recent 2023-2024, one run,
  reported apart. The 08:30 release mornings of 2024 are open: the 08:30 holdouts that covered them
  belong to rejected or closed studies (`configs/holdouts.toml [shared_seal]`).
- **Costs.** desk-v1 at USD 3k DV01 per order via `ustalpha.eval.desk_cost` (never printed);
  one-tick stress; ZQ at tick-v1.
- **Gates.** L0 on development (floored daily t >= 2, gross >= 3x round trip, power note under 100
  trades); book admission (batch 16) on development and validation; recent net > 0 (batch 31).
  Secondaries are Holm within each card.
- **Front contract** by `data/ref/v1/rolls_volume.parquet`, never across a roll; exclusions per
  `configs/data_quality.csv`.

## Who screens what

Four Claude agents in parallel, two independent builds per card:
- MBS-1 and SPK-2: agent A1 (`claude/b41a1/`, `claude-r0-20261209`) and agent B1 (`claude/b41b1/`, `claude-r1-20261209`).
- SEMI-1 and ZQZT-1: agent A2 (`claude/b41a2/`, `claude-r0-20261209`) and agent B2 (`claude/b41b2/`, `claude-r1-20261209`).

## Results

Four independent Claude screens (A1, B1 for MBS-1 and SPK-2; A2, B2 for SEMI-1 and ZQZT-1). Each
cell: trades, net bp per trade (desk-v1, USD 3k DV01), floored daily t.

| arm | screen | development | validation | recent |
|---|---|---|---|---|
| MBS-1 H1 (ZN, 1 session) | A1 | 65, -1.23, -1.61 | 50, +0.27, +0.23 | 42, -1.34, -1.01 |
| MBS-1 H1 | B1 | 69, -1.31, -1.82 | 55, +0.05, +0.05 | 46, -1.37, -1.15 |
| MBS-1 S1 (3 sessions) | A1 | 57, -1.19, -0.73 | 42, -0.26, -0.12 | 32, -0.36, -0.12 |
| MBS-1 S1 | B1 | 69, -0.66, -0.45 | 55, -0.87, -0.42 | 46, -1.39, -0.63 |
| SPK-2 H1 (ZN) | A1 | 163, -0.25, -2.06 | 106, -0.18, -0.80 | 89, +0.06, +0.28 |
| SPK-2 H1 | B1 | 111, -0.24, -1.51 | 80, +0.10, +0.26 | 76, -0.02, -0.08 |
| SPK-2 S1 (ZF) | A1 | 163, -0.16, -1.43 | 110, -0.10, -0.44 | 88, +0.19, +0.94 |
| SPK-2 S1 | B1 | 110, -0.08, -0.57 | 84, +0.09, +0.24 | 75, +0.16, +0.73 |
| SEMI-1 H1 (ZN) | A2 / B2 | 0 / 0 | 0 / 0 | 0 / 0 |
| SEMI-1 S1 (UB) | A2 / B2 | 0 / 8, +1.24, 1.72 | 0 / 2 | 0 / 0 |
| ZQZT-1 H1 (ZT) | A2 | 22, +0.03, 0.15 | 29, +1.26, 2.34 | 16, +0.30, 0.37 |
| ZQZT-1 H1 | B2 | 21, +0.09, 0.41 | 29, +1.26, 2.34 | 16, +0.30, 0.37 |
| ZQZT-1 S1 (ZQ-hedged) | A2 | 22, -1.38, -2.96 | 29, -0.25, -0.64 | 16, -3.03, -1.89 |
| ZQZT-1 S1 | B2 | 21, -1.90, -2.99 | 29, -0.73, -1.70 | 16, -3.81, -2.14 |

S2 of MBS-1 was not run (no FRED `MORTGAGE30US` series on disk), as pre-registered.

**Decision (Claude, 2026-12-09): all four cards rejected; batch 41 ends with no pass and no book
candidate. The 2026-12-07 gap scan is now fully screened.**
- MBS-1: large trend breaks partly reverse the next day rather than continue (development gross
  about -1.2 bp a trade in both builds, not significant); no convexity-hedging continuation in
  futures closes.
- SPK-2: following the first 15 minutes after a governor's speech loses (development t -2.1 and
  -1.5); the speech's effect is priced at once, as SPK-1 found for the Chair. Event counts differ
  (163 vs 111) because B1 blocked every release clock on every day; the sign agrees.
- SEMI-1: the trigger almost never fires on 1-second futures prices (bid-ask bounce inflates the
  variance, so a 15-minute drift-burst t above 4 together with a one-sided semivariance does not
  occur; 0 to 8 trades in 15 years). Closed as untestable as written, not as disproved.
- ZQZT-1: no development edge (+0.03/+0.09 bp, t under 0.5; the zero-rate years leave the
  next-meeting ZQ unchanged on 74% of development events); the validation gain is 2022 alone; the
  ZQ hedge costs more than any gross.
- Positive control (B1's own EOM-1 proxy): development floored t +3.2, validation +2.2.
