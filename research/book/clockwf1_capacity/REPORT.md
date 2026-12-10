# CLOCKWF-1 capacity: USD per day as the order size grows (desk-v1)

Date: 2026-12-10. Script: `research/book/clockwf1_capacity/capacity.py`; aggregates:
`clockwf1_capacity_results.json` (same folder). Run from the repo root with
`uv run --locked python research/book/clockwf1_capacity/capacity.py` (about 10 seconds).

## Question

How many USD per day can the CLOCKWF-1 clock book earn as its unit grows from USD 3k to 20k DV01,
given that the desk-v1 cost per order rises with order size?

## Method

- Machine: the frozen `research/signals/L0/claude/b42_recon/clockwf1_frozen.py` (sha256
  `8a0b623d...`, checked at import, not modified). Its functions are imported; only `ledger` is
  copied so that the netted orders can be re-priced. Same clocks, walk-forward selection, held cells,
  directions and equal-risk weights (chosen at USD 3k, as frozen). Only the unit size K changes: one
  unit = K thousand USD DV01, so 1 bp of book P&L = USD 1000 K.
- Reproduction (exact): at K = 3 the copied ledger and the desk-v1 curve give the frozen daily net
  with a max abs difference of 0: Sharpe 1.0405 for 2019-2024 (default run, test years 2013-2024,
  data sealed at 2024-12-31) and 1.2527 for 2025-2026 (post-pass run).
- Post-pass data: 2025-2026 loads data through 2026-11-30 through the frozen machine's
  `--post-pass-read` path. That window was already read once by the frozen post-pass run on
  2026-12-09; this analysis re-reads it under the same rules, selects nothing on it and fits nothing
  to it.
- Cost, headline ("nominal", the frozen machine's rule): each netted order (same contract, same
  minute) pays the desk-v1 cost per order at size K, times its quantity in units. Desk-v1 is linear
  in size (`ustalpha.eval.desk_cost`); above an instrument's fitted size range the line is
  extrapolated and the root is flagged. The red pack keeps tick-v1 (no size effect); no pack cell
  is held in either period.
- Sensitivities: (a) "actual order size": each netted order pays the cost at its own size |q| K
  (weights are below one unit, so orders are smaller than K); (b) "held at range edge": above the
  fitted range the cost never falls below its value at the top of the range (ZT's fitted cost falls
  with size, so plain extrapolation flatters it).
- Statistics on every session of the period (flat days = 0): mean daily gross and net USD, daily sd,
  annualised Sharpe (sqrt 252), worst day. Grid search K = 0.5 to 100 by 0.1 for the size with the
  highest mean net USD per day and the first size where the net Sharpe falls below 0.7.

## Results: desk-v1, nominal cost (the frozen convention)

2019-2024 (1,498 sessions; 6 of 6 years positive at every size)

| Unit (k DV01) | Gross USD/day | Net USD/day | Daily sd USD | Net Sharpe | NW t (lag 10) | Worst day USD | Extrapolated roots |
|---|---|---|---|---|---|---|---|
| 3 | 307 | 278 | 4,242 | 1.04 | 2.75 | -32,535 | none |
| 5 | 511 | 457 | 7,069 | 1.03 | 2.71 | -54,225 | none |
| 10 | 1,022 | 881 | 14,137 | 0.99 | 2.61 | -108,448 | UB |
| 15 | 1,534 | 1,272 | 21,203 | 0.95 | 2.52 | -162,670 | ZT ZF ZB UB |
| 20 | 2,045 | 1,630 | 28,269 | 0.92 | 2.42 | -216,890 | ZT ZF TN ZB UB |

2025-2026 (475 sessions, through 2026-11-30; both years positive at every size)

| Unit (k DV01) | Gross USD/day | Net USD/day | Daily sd USD | Net Sharpe | NW t (lag 10) | Worst day USD | Extrapolated roots |
|---|---|---|---|---|---|---|---|
| 3 | 118 | 108 | 1,362 | 1.25 | 1.79 | -7,624 | none |
| 5 | 196 | 177 | 2,271 | 1.23 | 1.76 | -12,716 | none |
| 10 | 392 | 339 | 4,544 | 1.19 | 1.69 | -25,477 | UB |
| 15 | 587 | 489 | 6,819 | 1.14 | 1.62 | -38,285 | ZT ZF ZB UB |
| 20 | 783 | 625 | 9,097 | 1.09 | 1.55 | -51,139 | ZT ZF TN ZB UB |

Size grid (every grid optimum lies far outside every fitted desk-v1 range: pure linear
extrapolation)

| Period | Cost view | Max net USD/day (unit, Sharpe) | Sharpe falls below 0.7 at | Net USD/day at the last unit with Sharpe >= 0.7 |
|---|---|---|---|---|
| 2019-2024 | nominal | 3,024 (62k, 0.55) | 44.8k | 2,788 (44.7k) |
| 2019-2024 | held at range edge | 2,928 (61k, 0.54) | 42.8k | 2,664 (42.7k) |
| 2019-2024 | actual order size | above 100k (grid edge) | not below 0.7 up to 100k | - |
| 2025-2026 | nominal | 1,150 (61.5k, 0.65) | 56.7k | 1,142 (56.6k) |
| 2025-2026 | held at range edge | 1,124 (60.8k, 0.64) | 55.4k | 1,115 (55.3k) |
| 2025-2026 | actual order size | above 100k (grid edge) | not below 0.7 up to 100k | - |

Actual-order-size view at the five reported units (net USD/day, Sharpe): 2019-2024: 282 (1.05),
467 (1.05), 921 (1.03), 1,363 (1.02), 1,792 (1.01); 2025-2026: 109 (1.27), 181 (1.27), 358 (1.25),
531 (1.24), 699 (1.22). Held-at-edge view at the 15k and 20k units: 2019-2024 1,262 (0.95) and
1,605 (0.90); 2025-2026 486 (1.13) and 618 (1.08).

## Edge per trade

Turnover is small: 0.46 netted order units per session in 2019-2024 (ZT 0.14, ZN 0.12, ZF 0.07,
ZB 0.07, UB 0.05, TN 0.01) and 0.16 in 2025-2026. Gross P&L per unit of netted order DV01 (the
per-order cost at which the book breaks even) is 0.22 bp (2019-2024) and 0.25 bp (2025-2026).

Gross bp per event of the held cells (one unit, direction applied, test events only):

| Period | Events | Mean | Weighted mean | Sd | Mean abs | Hit rate | p5 | p10 | p25 | p50 | p75 | p90 | p95 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2019-2024 | 839 | 0.73 | 0.45 | 6.18 | 4.02 | 55.8% | -9.59 | -5.73 | -1.36 | 0.40 | 3.04 | 7.29 | 11.36 |
| 2025-2026 | 167 | 0.79 | 0.50 | 4.85 | 3.39 | 61.1% | -7.94 | -4.18 | -1.26 | 0.81 | 2.86 | 5.44 | 10.37 |

(Weighted mean: weighted by the cell's equal-risk weight.) Standalone (unnetted, entry + exit +
rolls) desk-v1 net bp per event at units 3 / 5 / 10 / 15 / 20k: 2019-2024 0.69 / 0.68 / 0.66 /
0.64 / 0.62; 2025-2026 0.75 / 0.74 / 0.72 / 0.70 / 0.68. The mean edge is under 1 bp per event
against a per-event sd of 5-6 bp: cost takes a small share of the edge, so the book is
noise-limited, not cost-limited.

## Reading

1. Cost does not limit this book inside the fitted range. From 3k to 20k the net Sharpe falls only
   from 1.04 to 0.92 (2019-2024) and from 1.25 to 1.09 (2025-2026); net USD per day scales almost
   linearly: about USD 280 a day at 3k to USD 1,630 at 20k (2019-2024), USD 110 to 625 (2025-2026).
2. The USD is small because the book uses little risk: the equal-risk scale caps each clock at one
   unit and most weights are 0.1-0.8 of a unit (in 2026 most are 0.04-0.2, because one low-sd cell,
   auction 20y W3 ZB/UB, sets the common scale). At 20k the 2019-2024 daily sd is about USD 28k
   with a worst day of about USD -217k: tail risk, not cost, is the binding size constraint.
3. The unit that maximises expected net USD per day (about 61-62k) and the unit where the Sharpe
   falls below 0.7 (about 43-45k in 2019-2024, 55-57k in 2025-2026; about USD 2.7-2.8k a day in
   2019-2024 and USD 1.1k in 2025-2026) are both 2-6 times beyond the largest fitted desk-v1 sizes;
   they rest entirely on a straight-line extrapolation of the cost curve and ignore market impact
   beyond it. Read them as "cost alone does not bind below about 40k", not as tradable sizes.
4. Under the actual-order-size view (fractional orders pay the cost of their own, smaller size) the
   Sharpe stays above 1.0 up to 20k in both periods and above 0.7 up to 100k.

## Caveats

- Selection, directions and weights are the frozen 3k choices; a book re-optimised at a larger size
  could pick different cells because training uses the 3k cost.
- 2025-2026 has 475 sessions and an NW t of 1.55-1.79: not significant on its own.
- The 2019-2024 worst day is the same session (2023-06-29) at every size; the daily gross P&L has
  an excess kurtosis of about 37, so the daily sd understates tail risk.
- No market-impact model beyond the desk-v1 linear curve; sizes above the fitted range are flagged.
