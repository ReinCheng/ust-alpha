# Holdout ledger

Every holdout run, in order (PROCESS.md section 4, from the 2026-12-06 research review). The ledger
exists so that one holdout t is read against how many holdouts the project has run: with k
independent pure-noise holdouts the expected largest t is about 0.0 (k = 1), 0.85 (3), 1.03 (4), 1.16 (5),
1.27 (6), 1.35 (7) and 1.42 (8). From 2026-12-07 a new registration gives `validated` only at
holdout NW t >= 2.0.

| # | date | study | rule | holdout window | NW t (net) | verdict | source |
|---|---|---|---|---|---:|---|---|
| 1 | 2026-11-30 | AUC-1b | auction pressure, UB legs, Antigravity round-2 pick | 2024-08-01..2026-11-20 | -1.25 | rejected | `research/trials.csv` (AUC-1b holdout) |
| 2 | 2026-11-30 | EOM-1 | month-end index extension, ZN | 2022-07..2026-10 | 0.88 | watch | `research/signals/EOM-1/FINAL.md` |
| 3 | 2026-11-30 | FOMC-1 H1 | FOMC-day hold, ZN | 2023-01..2026-10 | 1.22 | validated (thin; gate t >= 1.0) | `research/signals/FOMC-1/FINAL.md` |
| 4 | 2026-12-01 | SEAS-1b | UB sign x size, 14:30-15:00 | holdout of SEAS-1 | -1.76 | rejected | `research/trials.csv` (SEAS-1b) |
| 4a | 2026-12-01 | SEAS-1c | TN 14:55-15:00, chosen from 8,598 rules (exploratory) | same window as 4 | 1.38 | not a candidate | `research/trials.csv` (SEAS-1c); the same window read again, not an independent holdout |
| 5 | 2026-12-02 | OFI-1b | fade strip-wide 10-minute flow, ZF | holdout of OFI-1 | 0.84 | watch | `research/signals/OFI-1/FINAL.md` |
| 6 | 2026-12-03 | SEAS-2c | long UB 18:00-00:00 (chosen after validation) | 2023-01..2026-11-20 | -1.08 | rejected | `research/trials.csv` (SEAS-2c) |
| 7 | 2026-12-06 | ONI-1 | overnight fade of strip imbalance, ZN | holdout of ONI-1 | -0.22 | rejected | `research/signals/ONI-1/HOLDOUT.md` |
| 8 | 2026-12-07 | OPS-1 H1 | Treasury buybacks: purchased future vs nearest unpurchased neighbour | 2024-05-01..2026-11-20 | 1.23 | validated (thin; gate t >= 1.0) | `research/signals/OPS-1/FINAL.md` |
| 8a | 2026-12-07 | OPS-1 R1 | same, UB purchased only (round-2 pick), run with H1 | same window as 8 | -0.48 | rejected | `research/signals/OPS-1/FINAL.md` |
| 9 | 2026-12-07 | EMR-1 | ZF the session after month end against the S&P month sign, 16:00 | 2023-03..2026-10 | -0.69 | rejected | `research/signals/EMR-1/FINAL.md` |
| 10 | 2026-12-07 | INTRA-2 | event-local ridge forecast of ZN 30 (15) minutes after 08:30 BLS, 13:00 auctions, FOMC (IC gate) | 2019-01..2022-12 (holdout A, 536 events) | 0.55 (IC t; 15m 0.36) | rejected | `research/signals/INTRA-2/FINAL.md` |
| 11 | 2026-12-07 | INTRA-1 | walk-forward gradient-boosting forecast of ZN 30 (15) minutes on a 5-minute grid, 08:30-14:25 (IC gate; Amendment A1) | 2019-01..2022-12 (holdout A, 982 sessions) | 2.84 (IC t; 15m 4.01); money NW t -1.27 | rejected as a sleeve; forecast-layer candidate, holdout B (IC only) next | `research/signals/INTRA-1/FINAL.md` |
| 11b | 2026-12-07 | INTRA-1 | same frozen forecast, holdout B, gates 1 and 4 only (Amendment A1) | 2023-01..2026-11-20 (951 sessions) | 0.78 (IC t; 15m 1.27) | rejected; closed | `research/signals/INTRA-1/FINAL.md` |
| 12 | 2026-12-09 | CLOCKWF-1 | walk-forward clock book (21 public clocks x 4 windows x 12 futures instruments), frozen machine sha256 8a0b623d | 2025-01..2026-11 (475 sessions) | 1.76 (Sharpe 1.25; lag-10 variant t 2.09) | watch (t < 2.0); forward ledger BOOK-3 | `research/signals/CLOCKWF-1/FINAL.md` |

Reading (2026-12-10 update): CLOCKWF-1's t of 1.76 is the largest decision-holdout t on the ledger and above the about 1.49 expected from nine pure-noise holdouts, but below 2.0; it is a watch with a forward ledger. Earlier reading: seven decision holdouts (eight reads of a window counting SEAS-1c). The best t, FOMC-1's
1.22, is below the 1.35 expected from seven pure-noise draws, so no holdout so far is evidence on its
own after this count; FOMC-1 and EOM-1 rest on their mechanisms, development and validation, and a
forward record. COMBO-1 holdout numbers are *reused holdouts* and are not listed.

Update after row 11 (2026-12-07): INTRA-1's holdout IC (t 2.84 at 30 minutes, 4.01 at 15, the
15-minute horizon tested first under Holm at 2.24) is the first holdout statistic in this ledger
above what eleven noise draws would give (about 1.7-2.0 for the best of eleven). It is an IC, not
money: the same holdout loses after cost. Holdout B (row 11b, 2023-2026) did not confirm it (IC t
0.78): the IC decayed, and INTRA-1 is closed.

Next scheduled: none. Holdout B of INTRA-2 (2023-01..2026-11) stays unread. The version-1 book
(EOM-1 only, ledger v1.1) has no unspent historical holdout; its test is a forward ledger.
