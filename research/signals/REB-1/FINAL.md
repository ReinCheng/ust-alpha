# REB-1 · Final (Claude, 2026-12-06)

**Decision: `rejected` (kill criterion 1: development NW t < 2.0 in both studies, rounds 1 and 2),
use none, decided at `desk-v1`, USD 3k DV01 per order. Stage closed.** The 60/40 rebalancing signal
of Harvey, Mazzoleni and Melone, built from ES and ZN futures prices, was traded on the bond side
alone: ZN −sign(w) from 15:00 to the next session's 15:00. It earned +0.067 and +0.071 bp of yield a
day in 2010-2018 (t 0.63 and 0.70) against a gate of 2.0, and both round-2 picks miss the gate. The
Fable review shows that even this small mean is the rule's average long position in a rising bond
market: the timing part, the only part that is the signal, is −0.000 bp a day in development. The
rebalancing effect that exists in our data is in equities, outside the desk's instruments. The
holdout (2023-03-20..2026-11-20) was not used.

## What was tested

Pre-registration `README.md` (2026-12-03; Amendment 1 before the extract, Amendment 2 after round 1
with convention C1 and the round-2 rules, Amendment 3 at close). Simulated 60/40 books in ES and ZN
futures give a Threshold signal (average equity overweight over 26 rebalancing bands, 0 to 2.5%) and
a Calendar signal (month-end book, used in the last five business days); w = ½(−Threshold/1.5% + m).
H1: ZN position −sign(w), 15:00 to 15:00, signal from prices through the 14:58 bar. Kill 1:
development mean net ≤ 0 or NW t < 2.0; kill 2: validation mean net ≤ 0. Development
2010-06-07..2018-12-31, validation 2019-01-01..2023-03-17 (both inside the paper's sample).

## Round 1 (`review_r1.md`)

Daily desk net at USD 3k DV01 per order, bp of yield (NW t).

| | Claude (`claude/REPORT.md`) | Codex (`codex/REPORT.md`) |
|---|---:|---:|
| H1 development | +0.067 (0.63) | +0.071 (0.70) |
| H1 validation | −0.055 (−0.32) | +0.028 (0.17); +0.005 (0.03) under C1 |
| Kill 1 | fires | fires |

Claude: 2,128 development days, gross +0.078 (t 0.73), Sharpe 0.22, about USD +201 a day; validation
USD −165 a day. Without EOM-1's days (last three of each month) H1 is −0.026 in development: the
small gain sits on month-end days that EOM-1 already trades. The paper's own ES-minus-ZN book
replicates gross at +0.85 price bp a day (t 1.12) in development and +0.98 (t 0.74) in validation
(Claude), about a third of the published size over 2010-2023.

## Round 2 (Amendment 2: at most ten declared variants each; gate development t ≥ 2.0 and validation > 0)

| Study | Pick | Development | Validation | Gate |
|---|---|---:|---:|---|
| Claude (`claude/round2.json`) | ZB, Threshold only | +0.126 (1.29) | +0.085 (0.56) | fails |
| Codex (`codex/round2.json`) | UB, blended weight above its frozen median | +0.071 (1.17) | −0.033 (−0.28) | fails |

Forty-one cells were scored across both studies and rounds; the best development t is 1.33 (Codex,
08:20 entry, a round-1 secondary), Holm p 0.92 (Fable review, section 1).

## Robustness

- **Stress (one tick plus USD 2.50).** Claude's stress line (+0.052 development, −0.071 validation,
  `claude/REPORT.md`) is wrong: `claude/study.py:280` and `claude/round2.py:47` take the tick as
  the median `min_price_increment` over every instrument of the root, calendar spreads included
  (Fable review of ATT-1, `research/audit/fable_review_2026-12-05/ATT-1.md`, section 2, item 1,
  which names these lines). The numbers of record are Codex's: H1 +0.036 (t 0.35) in development and
  −0.009 (t −0.06) in validation; the round-2 pick +0.060 (t 0.99) and −0.043 (t −0.37). The stress
  is reported, not a kill (README section 7, item 3), and the verdict does not depend on it.
- **Validation sign** differs between studies mostly because of one day (2022-11-09, opposite sides
  before a 31 bp CPI move), not roll handling; across conventions the validation mean is −0.055 to
  +0.043, noise around zero (Fable review, section 2, row 3).

## What the Fable review added (`research/audit/fable_review_2026-12-05/REB-1.md`: PASS)

1. Byte-identical re-runs of both studies, rounds 1 and 2; no look-ahead; costs as registered.
2. **The development mean is a long position, not timing.** H1 is long ZN on 75% of days; its gross
   +0.078 equals the constant part (mean position +0.49 × mean return +0.158); timing −0.000 (t
   −0.00) in development and −0.021 (t −0.11) in validation. Always-long ZN earned twice as much.
   Corrects `claude/REPORT.md` and `review_r1.md` ("the bond leg is real in sign and about a tenth of
   a basis point a day"): the bond leg is not supported.
3. **The paper's own regression on development** (with the momentum control the studies left out):
   ZN coefficient on Threshold +0.012 (t 0.29) against the paper's +0.084 (t 3.1); the month-end
   interaction has the wrong sign; a forecast built from the paper's coefficients has slope 0.33
   (t against 1: −2.8).
4. **Equity leg by window**: the pooled ES figure in the review (−6.6 price bp per s.d., t −2.2) comes
   from 2019-2023; in development ES is −2.4 (t −0.90).
5. **Code errors, none changing the verdict:** Claude's TN secondary cell (−0.349, t −1.84) reads an
   older product listed under the TN root in 2010-2012 and is invalid (Codex's −0.130, t −0.91,
   stands); ES returns cannot be computed on 52 contract-switch days (Claude books zero, Codex goes
   flat; bridged, H1 development is +0.068, t 0.63); about 30 development sessions in Claude's study
   are priced at or past first notice; the README's section numbers follow the March 2025 version of
   the paper.
6. **Power.** A daily ZN rule needs +0.21 bp a day net (annual Sharpe 0.69) to reach t 2.0 in
   development; the timing measured is 0.00 to 0.06.

## What stays unspent

The REB-1 holdout 2023-03-20..2026-11-20 was never run, and ES bars after 2023-03-17 were never read
for this family. The same dates are the declared holdout of XMOM-1 (never run) and of EMR-1. Per
`configs/holdouts.toml` (`[xmom1]`), a later REB-1 follow-up that passes development needs a forward
window. Footnote 32 of the paper (results stronger through 2025) is public information about these
years and counts as prior exposure.

**Successor: EMR-1** (pre-registered 2026-12-06, `research/signals/EMR-1/README.md`), born from the
Fable review of XMOM-1: the same rebalancing mechanism, but the session *after* the month-end
rebalance (ZF against the sign of the ES month), decided on one holdout run on 44 month ends of
2023-03..2026-10 and a forward window from December 2026.

## Lessons for the textbook

1. For a daily sign rule with a non-zero average position, the benchmark is the constant position
   of the same average size: report the timing part beside the mean.
2. Replicate the paper's specification (here, with its momentum control) before comparing sizes.
3. An effect documented in a two-asset spread may live in one leg only; here the equity leg.

## Reproduce

```bash
uv run --locked python scripts/study_extract_reb1.py
uv run --locked python research/signals/REB-1/claude/study.py
uv run --locked python research/signals/REB-1/claude/round2.py
uv run --locked python research/signals/REB-1/codex/study.py
uv run --locked python research/signals/REB-1/codex/round2.py
```
