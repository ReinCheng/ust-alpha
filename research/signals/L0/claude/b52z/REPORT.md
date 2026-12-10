# CLOCKEXEC-1 · build Z (Claude, claude-r1-20261210): release legs filled at a quiet minute

Rule: batch_2026-12-10_b52_reaction.md (CLOCKEXEC-1) + SCOUT_EXECUTION.md §2. Code `run_b52z.py` imports
`b42_recon/clockwf1_frozen.py` unchanged (sha256 checked). Outputs `results.json`, `trials.jsonl` (201 rows,
valid). Tests `test_run_b52z.py` (14 pass). Built independently. (The build agent could not write .md files;
Claude saved this text from its final message.)

**Verdict (this build): FAIL** — gates 1 and 3 pass; gate 2 fails in both periods (measured and fixed
stress); gate 4 at intake.

## Rulings

1. Selection, signs, weights and traded events from the frozen machine on its own k=1 fills; k fills enter
   only the ledger. Held lists 2013-2024 asserted equal to `clockwf1_frozen_results.json` (192 cell-years);
   the k=1 ledger is bit-identical (0.5792 / 1.0405).
2. W2 timed exit = last close of bars starting T-60..T-(k+1) (price known at T-k); W3 entry = close of first
   bar starting T+(k-1)..T+29 (price at T+k). Frozen SQL with only these bounds changed (k=1 is the frozen
   text); same for the red-pack legs. Untimed W2, W1, W4 and the 15:00 marks are unchanged.
3. A missing k price falls back to the k=1 price: 0 cases (423 W2 legs, 283 W3 legs).
4. Netting as frozen, with release orders stamped at T±k; no netted order mixes mark and release legs
   (asserted).
5. Step 0 uses bbo-1s (EXEC-2 method; last valid quote at or before the instant, at most 30 s old), with the
   tbbo pre-trade BBO as a cross-check. The raw mbo files are not used.
6. Window 2025-12-01..2026-11-30 (EXEC-2's): weekdays, volume front, roll and early-close days dropped.
   Instants T±1, ±2, ±5, ±10 (second 0) around all 18 timed clocks, one per (session, minute). Ordinary
   minutes = 08:00-14:55 every 5 minutes, at least 15 minutes from any book release, 08:30 BLS or 10:00
   release. 246 sessions, 198 instants per root.
7. Measures: spread and half-spread in ticks; touch depth; the cross-now cost in ticks of a USD 3k DV01
   order (touch, then one tick worse; EXEC-2 sizing), buy and sell averaged. Ratios = clock mean /
   ordinary mean (depth: medians).
8. Measured stress per root and side = max(0, cross cost at the offset - ordinary), pooled; applied to every
   2013-24 release order (ticks to bp with GSW DV01, as M4). Too thin if any root has fewer than 30 instants
   at T±1 or T±5, or fewer than 500 ordinary minutes; then the fixed half / quarter tick decides. Not thin, so
   measured decides; fixed reported.
9. The pack is not stressed (M4); its legs still move to T±k. Each book is stressed at its own offset.
10. Statistics as frozen (Sharpe x sqrt(252), NW t lag 10). Trials: development 2013-18, validation 2019-22,
    recent 2023-24; decision periods as metrics suffixed `_2013_2018` and `_2019_2024`. Arms K1, K2, K5, K10
    (desk-v1), S = measured stress, SF = fixed stress.
11. Gates: (1) k5 >= frozen - 0.05 at desk-v1 in each period; (2) stressed k5 >= stressed frozen + 0.10 in
    each period; (3) selection identical; (4) builds agree to 0.01 (intake).

## Step 0 (tape 2025-12..2026-11; market quotes in ticks, not desk cost)

Each cell: half-spread ratio / median depth ratio / extra cross cost in ticks.

| root | T-1 | T+1 | T-5 | T+5 |
|---|---|---|---|---|
| ZT | 1.03/0.66/+0.022 | 1.04/0.22/+0.054 | 0.99/1.07/0 | 1.01/0.47/+0.012 |
| ZF | 1.01/0.57/+0.019 | 1.01/0.22/+0.041 | 1.00/1.03/+0.001 | 1.00/0.61/+0.011 |
| ZN | 1.00/0.61/+0.006 | 1.01/0.27/+0.014 | 1.00/0.88/+0.005 | 1.00/0.73/0 |
| TN | 1.04/0.61/+0.039 | 1.04/0.23/+0.047 | 0.99/0.93/0 | 1.00/0.56/+0.006 |
| ZB | 1.00/0.65/+0.012 | 1.04/0.27/+0.035 | 1.00/1.01/0 | 1.00/0.67/0 |
| UB | 1.04/0.72/+0.027 | 1.02/0.30/+0.025 | 1.00/0.96/0 | 1.01/0.70/+0.007 |

- At T±1 the spread stays one tick (tbbo agrees); only depth thins.
- Hardest clocks (cost ratio T-1 / T+1): FOMC statement 1.14 / 1.24, CPI 1.16 / 1.13, NFP 1.11 / 1.12. All
  clocks are at or below 1.06 at T±5.
- Caveat: snapshots are at second 0 of each minute (the bar close, where the fills happen).

## Headline net Sharpe (frozen k=1 to k=5)

| view | 2013-18 | change | 2019-24 | change |
|---|---|---|---|---|
| desk-v1 | 0.579 to 0.543 | -0.036 | 1.041 to 1.048 | +0.007 |
| measured stress (decides) | 0.570 to 0.541 | -0.028 | 1.035 to 1.047 | +0.012 |
| fixed stress | 0.376 to 0.440 | +0.065 | 0.917 to 0.986 | +0.069 |

- NW t (desk-v1): 1.59 / 2.75 to 1.50 / 2.81. Gross Sharpe 0.79 / 1.15 to 0.76 / 1.15. Daily correlation
  0.993 / 0.996.
- k=2 at desk-v1 0.569 / 1.065; k=10 0.482 / 1.006.

## Gates

1. desk-v1: -0.036 / +0.007, **PASS**
2. Measured stress: -0.028 / +0.012, **FAIL** (fixed stress +0.065 / +0.069, also below +0.10)
3. Selection identical, **PASS**
4. Builds agree: intake

## Verdict

**FAIL.** The tape shows T±1 fills are not expensive (spread one tick; only depth thins; extra cost
0.01-0.05 ticks, not half a tick), so there is little for a quiet-minute variant to protect. BOOK-3 should
still log T±1 fills separately.

Seal: the backtest read nothing after 2024-12-31; step 0 read only quotes on 2025-12..2026-11.
