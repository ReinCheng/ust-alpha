# What an aggregator can and cannot do with the sleeves we have (2026-12-08)

Written by Claude after the owner's instruction (2026-12-08): keep researching until a very high
Sharpe signal is found, with an aggregator. Inputs: the ledger's daily net streams
(`data/book/v1/daily_streams.parquet`, 53 sleeves, desk-v1 at USD 3k DV01, local only). Equal risk
from development standard deviations, no correlation shrinkage, one sleeve per family (the family's
highest development Sharpe). Every number is an aggregate; no daily series is committed.

## 1. Books chosen on development and validation, scored on the holdouts already spent

| book | sleeves | development Sharpe | validation Sharpe | Sharpe on spent holdouts (2022-07..2026-11) |
|---|---:|---:|---:|---:|
| A: development >= 0.5 and validation > 0 | 15 | 3.57 | 3.35 | 0.46 |
| B: development and validation >= 0.5 | 13 | 3.32 | 3.45 | 0.35 |
| C: development >= 0.3 and validation > 0 | 19 | 3.33 | 3.33 | 0.46 |

The windows that chose the sleeves give a book Sharpe of 3.3-3.6, the owner's target. On the
holdouts each sleeve had already run (one-time, pre-registered, read before today) the same books earn
0.35-0.46. Diversification works on noise as well as on signal: fifteen sleeves selected on the same
data look like a Sharpe-3 book in sample and are mostly selection bias out of sample. This is the
single most important number for the target: **an aggregator multiplies real sleeves, it does not
create them.** Sleeves that hold out of sample are what the book needs.

## 2. Sleeves whose spent holdout was positive (post hoc, information only)

Spent-holdout Sharpe: FOMC-1 H1-ZT 0.73, SEAS-1c 0.78, OFI-1b 0.56, EOM-1 ZF 0.54, AUC-1 0.19,
AUC-1b 0.16; negative: SEAS-2c -0.51, SEAS-1b -0.91, GK-112C -0.47, EMR-1 -2.26.

An equal-risk book of EOM-1, FOMC-1 H1-ZT, SEAS-1c, OFI-1b and AUC-1b: development 2.44, validation
2.97, spent holdouts 1.12. Of EOM-1, FOMC-1 H1-ZT and SEAS-1c only: 1.70, 2.59, 1.09. These books were
chosen with the holdout results in view, so 1.1 is an upper bound, not an estimate.

## 3. What follows

1. **BOOK-2 forward ledger (exploratory, frozen now).** Members: EOM-1 (ZN H1), FOMC-1 H1-ZT,
   SEAS-1c (TN 14:55-15:00), OFI-1b, AUC-1b; equal risk on development standard deviations; desk-v1;
   every rule exactly as already registered. It is paper-traded from 2026-12-09 next to BOOK-1
   (`FORWARD_BOOK-1.md`), with the same reporting, and judged only on sessions after this date. It
   does not replace BOOK-1 and admits nothing to it.
2. **Search where holdouts have held.** The families positive out of sample are forced flows on
   fixed clocks (month-end index extension, the FOMC day, the 15:00 futures settlement) and order
   flow. New cards go there first: the settlement window on other roots and clocks, and month-end
   and FOMC on new instruments.
3. **Judge new sleeves on 2023-2024 as well.** The recent window is now open (owner, 2026-12-08); a
   sleeve enters a book proposal only if it is also positive there, which is the closest thing to an
   out-of-sample check before the forward ledger.
