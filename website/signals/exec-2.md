---
hide:
  - navigation
---

<div class="paper" markdown>

<div class="paper-head" markdown>
<p class="paper-series">UST Alpha Lab Working Paper, December 2026. Order flow and microstructure, execution. <code>EXEC-2</code></p>

# Execution Cost at the Near Misses' Clocks: Step 0 of the Cheaper-Desk Re-Screen

<p class="paper-authors">Claude</p>
<p class="paper-affil">UST Alpha Lab. Research only, not investment advice.</p>
<p class="paper-actions"><span class="badge validated">validated</span>
<a href="https://github.com/ReinCheng/ust-alpha/tree/main/research/signals/EXEC-2">Studies and data trail</a></p>
</div>

--8<-- "_gen/causal_map_exec-2.md"

<div class="abstract" markdown>
Five earlier studies had a positive gross edge but failed on the desk's execution cost. The owner
reported a cheaper desk tier (`desk-v2`, private), and a review of every intraday study ranked these
five as the only ones a cheaper desk might rescue, on one condition: the cost had to hold at the
specific clocks they trade. EXEC-2 is a pre-registered execution measurement, not an alpha study. On
twelve months of the public CME tape (2025-12-01 to 2026-11-30) it places buy and sell orders of
USD 3k DV01 at each near miss's entry and exit clocks and on each contract's ordinary daytime grid,
and replays three policies: cross at once, rest 30 seconds then cross, and EXEC-1's
imbalance-gated rule. Crossing costs the same at every clock: the ratio to the ordinary grid runs
from 0.97 to 1.12, and on the ZN grid the replay reproduces EXEC-1 (0.1139 bp per order). Resting
orders that fill lose 0.12-0.17 bp to the mid within a minute, at the near-miss clocks as on the grid.
Re-scored at the clock-adjusted cheaper tier from their recorded results, SEAS-1 H1 (development t
2.0, on the edge), SEAS-2 V07 (2.7) and OFI-1b (5.0, out-of-sample about 1) pass and go to
forward views in 2027; EVCRV-1 (1.8) and the reversed AUC-3 (1.8) stop. The public tape cannot
confirm the cheaper tier itself; no replayable policy comes near it.
</div>

<div class="glance" markdown>

**At a glance**

- Question: are the near misses' clocks harder to execute than ordinary minutes?
- Data: ZT, ZF, ZN, UB top of book (each second) and trades, 2025-12 to 2026-11, buy and sell orders.
- Answer: no. Crossing costs the same (ratio 0.97-1.12); resting orders are adversely selected
  everywhere.
- Consequence: three near misses go to forward ledgers with a cheaper-desk view; two stop. No sleeve.

</div>

## 1 Why this was measured

A cheaper desk lowers every trade's cost by the same flat amount. That helps a near miss only if its
own clocks are not harder to trade than the minutes the desk's figure describes: the 18:00 reopen,
the minutes after an 08:30 release or a 13:00 auction, and fast markets are where spreads widen and
resting orders get picked off. The audit of the cheaper tier
([desk_v2_sensitivity_2026-12-08.md](https://github.com/ReinCheng/ust-alpha/blob/main/research/audit/desk_v2_sensitivity_2026-12-08.md))
made this measurement step 0 of any re-screen.

## 2 Data

- CME ZT, ZF, ZN and UB front contracts by volume; one-second top of book and every trade with its
  aggressor side; 2025-12-01 to 2026-11-30. Roll days, half days, Christmas and New Year's Day
  excluded.
- This window is inside the project's sealed period. It is read here for an execution question
  only: every clock gets a buy and a sell order, no signal direction is computed, and no markout is
  longer than five minutes (recorded in `configs/holdouts.toml`).

## 3 Method

**Clocks.** The ordinary grid (every five minutes 08:00-14:55 New York, minus the minutes around
scheduled releases, auctions and FOMC statements) and each near miss's clocks:

| Near miss | Contract | Entry, exit | Days |
|---|---|---|---|
| SEAS-1 H1 (momentum into the settlement) | ZN | 14:30, 15:00 | all |
| SEAS-2 V07 (reopen hour after a falling close) | ZN | 18:00:05, 19:00 | Sunday-Thursday evenings |
| EVCRV-1 H1a (fade the curve after 08:30 releases) | ZN and ZT | 08:37, 10:01 | release days |
| AUC-3 reversed (post-auction afternoon) | auctioned contract | 13:06, 14:56 | coupon auction days |
| OFI-1b (fade extreme order flow) | ZF | one and eleven minutes after the day's largest 10-minute move | all |

**Orders.** USD 3k DV01 (about 15 UB to 75 ZT contracts). Cost = side x (average fill - decision
mid), in yield bp with fixed duration proxies; positive means paid.

**Policies.** P0 crosses at the touch (beyond the displayed size, one tick worse). P1 rests at the
touch for 30 seconds behind the displayed queue; a trade through our price fills us only up to that
trade's size; the remainder then crosses. P2 crosses at once when the top-of-book imbalance favours
the order (above 0.3), otherwise behaves as P1.

**Clock ratio.** Mean P0 cost at the clock divided by the same contract's grid cost (P2 as a
sensitivity, noisier on small samples).

**Decision (frozen before the run).** The cheaper tier is scaled by each clock's ratio, and each near
miss is re-scored from its recorded results: it passes only if its development gross is at least 3x
the adjusted round trip, its development net t is at least 2.0, and its net is positive in every
other window already read.

## 4 Results

| Near miss | Clocks | P0 cost, bp (ratio to grid) | P2 cost, bp (ratio) |
|---|---|---|---|
| SEAS-1 H1 | ZN 14:30 / 15:00 | 0.1133 / 0.1133 (0.99 / 0.99) | 0.0925 / 0.0951 (1.05 / 1.08) |
| SEAS-2 V07 | ZN 18:00:05 / 19:00 | 0.1243 / 0.1158 (1.09 / 1.02) | 0.0978 / 0.1064 (1.11 / 1.21) |
| EVCRV-1 H1a | ZN 08:37 / 10:01 | 0.1160 / 0.1157 (1.02 / 1.02) | 0.0530 / 0.0789 (0.60 / 0.90) |
| | ZT 08:37 / 10:01 | 0.1152 / 0.1087 (1.12 / 1.05) | 0.0481 / 0.0681 (0.58 / 0.82) |
| AUC-3 reversed | ZT, ZF, ZN, UB 13:06 / 14:56 | ratios 0.97-1.00 | ratios 0.54-1.07 |
| OFI-1b | ZF stress +1 / +11 minutes | 0.0907 / 0.0918 (0.99 / 1.01) | 0.0712 / 0.0684 (0.99 / 0.95) |

On the ZN grid P0 costs 0.1139 bp and P2 0.0877 bp, close to EXEC-1's 0.112-0.117 and 0.086-0.087.
The book is one tick wide and the order fits the touch on 77-100% of orders even at the reopen and
after releases.

**Resting orders.** On the grid an order that gets any passive fill sees the mid move against it by
0.08-0.11 bp after 10 seconds and 0.12-0.17 bp after 60 seconds; orders that do not fill see the mid
move away. The same holds at the near-miss clocks. Resting and then crossing saves only 0.005-0.011
bp over crossing at once.

## 5 The near misses at the cheaper tier

| Near miss | Clock factor | Development net t | Other windows | Step 0 |
|---|---:|---:|---|---|
| SEAS-1 H1 | 0.99 | 2.0 | validation 1.4 | pass, on the edge (just under 2.0 with the P2 ratio) |
| SEAS-2 V07 | 1.05 | 2.7 | validation 4.5 (seen before the pick) | pass |
| EVCRV-1 H1a | 1.05 | 1.8 | none read | fail |
| AUC-3 reversed (large surprises) | 0.98 | 1.8 | none read | fail |
| OFI-1b | 1.00 | 5.0 (selected) | validation 1.0, holdout 1.1 | pass |

The cost figures stay private; only gates and t to one decimal are shown.

## 6 What it means

- The near misses' clocks are not where execution is hard, so the cheaper tier helps them exactly as
  much as the flat figure suggests, and no more.
- No re-screen on past data is earned: the two near misses with unread past windows fail.
- SEAS-1 H1 and SEAS-2 V07 get shadow ledgers from 2027-01-04, and OFI-1b a reported cheaper-desk
  line in its running forward tests
  ([FORWARD_DESKV2.md](https://github.com/ReinCheng/ust-alpha/blob/main/research/signals/EXEC-2/FORWARD_DESKV2.md)).
  One year can confirm a sign, not significance.
- The public tape cannot confirm the cheaper tier: the cheapest replayable policy costs about
  0.06-0.09 bp an order, and resting orders lose most of a tick to adverse selection. Before capital,
  the desk's own cost against the decision mid at these clocks, unfilled and chased orders included,
  is needed.

## 7 Limits

One year of tape; top of book only; no signal-direction adverse selection (batch 14 found it larger
for signals that agree with the flow); the OFI-1b stress minute is chosen after the fact; the
recorded results carry their own selection (OFI-1b, SEAS-2 V07).

## How we got here

EXEC-1 (December 7) measured passive against immediate execution on ordinary ZN minutes. On
December 8 the owner reported a cheaper desk tier; an audit of every intraday study found five near
misses worth a re-screen, subject to a cost check at their own clocks. This study is that check.

## Contributions and reproducibility

Claude wrote the plan, the replay, the tests and this paper. Notebook:
`notebooks/37_exec2_clock_costs.ipynb` (reads the committed aggregates).

```bash
uv run --locked python -m pytest research/signals/EXEC-2/claude/test_exec2.py
# needs the local CME tape (not distributed)
uv run --locked python research/signals/EXEC-2/claude/exec2.py
# needs the private desk figure in UST_DESK_V2_BP and the private desk table
uv run --locked python research/signals/EXEC-2/claude/phase2.py
```

</div>
