# CLOCKEXEC-1 · build Y (Claude, claude-r0-20261210)

Rule: batch_2026-12-10_b52_reaction.md (CLOCKEXEC-1) + round52 SCOUT_EXECUTION.md section 2. The build agent
could not write .md files; Claude wrote this summary from its final message. All 12 rulings, step-0 tables,
variants and gates are in `results.json`.

## Step 0 (bbo-1s, 2025-12-01..2026-11-30; quotes only, no returns)

One minute either side of a release the spread is still one tick (half-spread ratio 1.00-1.04 to ordinary
minutes); only top-of-book depth falls (about 0.7 at T-1, 0.23-0.36 at T+1, 0.5-0.7 at T+5, about 1.0 at T-5).
Measured extra cross cost of a USD 3k DV01 order: 0.005-0.038 tick at T-1, 0.014-0.054 at T+1, 0-0.011 at
T±5, about ten times below the card's fixed half tick. No cell was too thin, so the measured stress decides.

## Net Sharpe (2013-18 / 2019-24)

| book | desk-v1 | measured stress | fixed stress | gross |
|---|---|---|---|---|
| frozen (k=1) | 0.579 / 1.041 | 0.571 / 1.034 | 0.376 / 0.917 | 0.791 / 1.148 |
| k=2 (report) | 0.569 / 1.065 | 0.549 / 1.053 | 0.467 / 1.003 | 0.782 / 1.172 |
| **k=5 (decides)** | 0.543 / 1.048 | 0.541 / 1.047 | 0.440 / 0.986 | 0.757 / 1.154 |
| k=10 (report) | 0.482 / 1.006 | 0.480 / 1.005 | 0.379 / 0.944 | 0.696 / 1.114 |

## Gates

1. k=5 drop at most 0.05: PASS (-0.036, +0.007).
2. Stressed gain at least +0.10: FAIL (-0.030, +0.013 measured; +0.065, +0.069 fixed).
3. Held list identical to the frozen results: PASS.
4. Builds agree: intake.

**Verdict: FAIL.** k=1 reproduces the frozen book exactly; the fixed-stress frozen book reproduces the red
team's M4 (0.376 / 0.917). No return dated 2025 or later was read.
