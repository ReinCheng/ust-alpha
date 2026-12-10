# SLOTWF-1 · build X (Claude, claude-r1-20261210)

Rule: batch_2026-12-10_b52_reaction.md (SLOTWF-1) + round52 SCOUT_INTRADAY.md card A. The build agent could
not write .md files; Claude wrote this summary from its final message. Rulings R1-R12 are in `RULINGS` in
`run_b52x.py`; all numbers in `results.json`.

## Verdict: FAIL (the book equals CLOCKWF-1; no slot cell held)

Slot cells were eligible in every test year (1-4 a year), but in each year and clock a daily cell (W1 or W2,
training t 3.45-4.74) beat the best eligible slot (2.52-3.78). With the slots removed the ledger equals the
frozen daily book exactly (0.5792 / 1.0405).

| | 2013-18 | 2019-24 |
|---|---|---|
| Book Sharpe | 0.5792 | 1.0405 |
| NW t (lag 10) | 1.59 | 2.75 |
| Years positive | 5/6 | 6/6 |
| Slot-held sub-book net | 0 | 0 |

Placebos: fake-calendar percentile of the (zero) sub-book 52.25; shift placebo 0 (re-selected shift run,
report only, -3.41).

## Gates

Sharpe >= 1.14 (2019-24) FAIL; 2013-18 >= 0.58 FAIL unrounded (the frozen book itself is 0.5792); NW t >= 2.5
PASS; slot cells held in >= 4 years FAIL; sub-book net > 0 and above both placebos FAIL; builds agree: intake.

## Report items

Most held month-end gross is in W1 before day D (0.72 in 2013-18, 0.55 in 2019-24); on day D, S3 0.12 / 0.24,
S4 0.10 / -0.03, S2 0.05 / 0.12, S1 0.00 / 0.09, S5 -0.14 / -0.03. London 12:00-fix check (16 month-ends):
noise level. Caveat: a standalone slot sleeve was not tested (the card is the machine addition).

Seal: everything cut at 2024-12-31.
