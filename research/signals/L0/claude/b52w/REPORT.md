# SLOTWF-1 · build W (Claude, claude-r0-20261210)

Rule: batch_2026-12-10_b52_reaction.md (SLOTWF-1) + round52 SCOUT_INTRADAY.md card A. The build agent could
not write .md files; Claude wrote this summary from its final message. All 16 rulings are in `RULINGS` in
`run_b52w.py` and in `results.json`.

## Verdict: FAIL (the book equals CLOCKWF-1; no slot cell held)

Slot cells were eligible in every test year, but none ever had the highest training t for its clock: the
daily cells always won (month-end W1/W2 t 3.45-4.74, quarter-end W1 t 3.25-4.43). The book is bit-identical
to the frozen one and the slot-held sub-book is empty.

| years | Sharpe | NW t | years > 0 | slot sub-book net | fake-calendar pct |
|---|---|---|---|---|---|
| 2013-2018 | 0.5792 | 1.59 | 5/6 | 0 | 57.8 |
| 2019-2024 | 1.0405 | 2.75 | 6/6 | 0 | 52.3 |

Closest calls: 2024 month_end/S3/ZT t 3.78 vs W2/ZT 4.06; 2014 S4/ZT 3.09 vs W1/ZF 3.61.

## Gates

1a 2019-24 Sharpe >= 1.14 FAIL; 1b 2013-18 not below frozen PASS; 2 NW t >= 2.5 PASS (2.75); 3 held in >= 4
years FAIL (0); 4 sub-book net > 0 and above both placebos FAIL; 5 builds agree: intake.

## Report items

- Share of the held month-end W1+W2 gross by slot: 2013-18 W1 0.72, S1 0.00, S2 0.05, S3 0.12, S4 0.10;
  2019-24 W1 0.53, S1 0.06, S2 0.13, S3 0.28, S4 -0.03. Most of the month-end gross sits in W1 (D-3 to D-1).
- Training t paths: S4 (14:30-15:00) fades after 2021; S3 (London fix to 14:29) rises to 3.78 in 2024.
- London 12:00-fix month-ends: 16 days, too few to conclude.

Seal: latest input read 2024-12-31. With the slots removed the frozen 0.5792 / 1.0405 is reproduced exactly.
