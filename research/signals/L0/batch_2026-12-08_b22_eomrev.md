# L0 batch 22: after the month-end rebalance (pre-registration)

Written 2026-12-08 08:36 New York by Claude, before any return of this card was computed. EOM-1
(long the 5-year sector into the month-end index rebalance) is the book's one admitted sleeve. If its
profit is temporary price pressure from index buying, part of it should come back once the buying is
done: the classic signature of a non-information flow. This card tests that reversal, a different
clock from EOM-1 (it never holds a position on EOM-1's days).

Harness `ustalpha.screen`, futures lane: development 2010-06-07..2018-12-31, validation 2019-2022 for
book admission, 2023+ sealed; desk-v1 at USD 3k DV01; L0 gates and book admission as batch 16.

- **H1 (`EOMREV-1/H1/zf2`):** short ZF from the 15:00 mark of the last business day of each month (ME)
  to the 15:00 mark two sessions later (ME+2).
- **S1 (`EOMREV-1/S1/zf1`):** one session (ME to ME+1).
- **S2 (`EOMREV-1/S2/zn2`):** ZN instead of ZF.
- Diagnostics: quarter-end and year-end months apart; the size of EOM-1's own move that month
  (ME-3 to ME) against the reversal (is the reversal proportional?); correlation with EOM-1 daily
  (expected near zero by construction) and with a combined EOM-1 + EOMREV-1 book.

Screener: a Claude background agent (`research/signals/L0/claude/b22/`), run id `claude-r0-20261208`.

## Results

| variant | dev net bp/trade (t) | val net bp/trade (t) | verdict |
|---|---|---|---|
| H1 -ZF ME to ME+2 | +0.72 (1.16) | -1.23 (-0.83) | rejected at L0 and book |
| S1 -ZF ME to ME+1 | +0.85 (1.70) | -1.00 (-0.79) | rejected |
| S2 -ZN ME to ME+2 | +0.70 (0.96) | -1.45 (-1.06) | rejected |

No month-end payback: the development gain comes from ordinary months (quarter-ends, where index
buying is largest, lose in both windows) and is not proportional to EOM-1's own move. EOM-1's gain is
kept after month-end, which is evidence the month-end bid is not reversed within two sessions.
Adding H1 to the EOM-1 proxy lowers the pooled Sharpe from 1.11 to 0.85.
