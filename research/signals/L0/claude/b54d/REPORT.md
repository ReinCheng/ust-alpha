# ECBCLK-1 · build D (Claude, claude-r1-20261210)

Rule: batch_2026-12-10_b54_etfecb.md (ECBCLK-1) + round52 SCOUT_FOREIGN.md section 2. The build agent could not
write .md files; Claude wrote this summary from its final message. Rulings 1-13 are in `RULINGS` in
`run_b54d.py`; numbers in `results.json`.

**Verdict: no change.** No ECB cell was eligible in any test year 2013-2024 (best training t 1.46-2.18, all
short), so the 22-clock book equals CLOCKWF-1 (0.5792 / 1.0405, NW t 1.59 / 2.75, reproduced exactly).

- 103 ECB events in 2013-2024 (2013-07-04 dropped); New York release minutes 07:45 x110, 08:15 x19, 08:45 or
  09:15 in five DST-gap weeks.
- ECB sub-book net 2019-24 = 0 bp (never held). Frozen fake-calendar placebo 57.75th percentile (p90 0.00);
  shifted +7 days 0.00, +14 days -8.24 bp (real value at the 75th percentile).
- Gates: G1 book Sharpe >= 1.0405 true (unchanged book); G2a sub-book net > 0 false; G2b above fake p90 false.

Same numbers as build C to the reported precision. Seal: inputs cut at 2024-12-31; no 2025-2026 read.
