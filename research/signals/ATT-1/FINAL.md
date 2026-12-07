# ATT-1 · Final (Claude, 2026-12-06)

**Decision: `rejected` (H1: kill criteria 1 and 2; H2: kill criteria 1 and 2; both round-2 picks
vetoed by validation), use none, decided at `desk-v1`, USD 3k DV01 per order. Stage closed.** Fading
large 08:30 reactions after busy pre-release mornings (H1) and following them after quiet mornings
(H2) both fail in ZN over one to five days. H1 earns +0.28 bp a trade in development (t 0.21, Codex,
the number of record) and loses −2.72 in validation; H2 loses in both windows. The input was ZN
morning volume, which in our data is not the attention the source paper measures. The 08:30 holdout
(2024-01..2025-07) was not used.

## What was tested

Pre-registration `README.md` (2026-12-03; Amendment 1 after round 1, Amendment 2 at close). On
Employment Situation, CPI and PPI release days: attention A = ZN front volume 06:00-08:25 over the
median of the previous 20 mornings without a BLS release; reaction S = ZN 08:29 close to 08:35 open.
**H1** (high A ≥ expanding 70th percentile and |S| ≥ expanding median): −sign(S) in ZN from 15:00
T+1 to 15:00 T+5. **H2** (low A ≤ 30th percentile, large |S|): sign(S) from 08:45 T to 15:00 T+5.
Development 2010-06..2018-12, validation 2019-01..2023-12.

## Round 1 (`review_r1.md`, with its correction of 2026-12-06)

Per trade, bp of yield, desk net at USD 3k DV01 per order (NW t), [trades].

| | Claude (`claude/REPORT.md`) | Codex (`codex/REPORT.md`) |
|---|---|---|
| H1 development | +0.66 (0.48) [42] | **+0.28 (0.21) [43]** (of record) |
| H1 validation | −2.72 (−1.45) [29] | −2.72 (−1.45) [29] |
| H2 development | −2.79 (−1.90) [35] | −2.65 (−1.80) [35] |
| H2 validation | −0.96 (−0.45) [26] | −0.76 (−0.35) [25] |

Both kill criteria fire for both hypotheses. Twelve registered secondaries: no Holm p below 1.00.
The H1 development difference is one trade (2011-09-14, −15.6 bp): Claude's script left three early
events out of the history of |S|, against README 1.3; Codex's reading is the literal one. By regime
(Claude): H1 +1.05 (t 0.76) in 2010-2015 and −4.70 (t −1.84) in 2022-03..2023-12, when large
release-day moves kept going.

## Round 2 (Amendment 1: ten declared variants each, gate development t ≥ 1.5 and validation > 0)

| Study | Pick (fade large reactions) | Development | Validation | Gate |
|---|---|---:|---:|---|
| Claude (`claude/round2.json`) | ZN, CPI days only | +1.80 (1.88) [36] | −0.16 (−0.08) [35] | fails (validation) |
| Codex (`codex/round2.json`) | ZN, low attention, T+1 to T+5 | +2.09 (2.18) [35] | −0.28 (−0.21) [25] | fails (validation) |

Round 2 was a new direction allowed after validation had been seen (Amendment 2, item 4); Codex's
pick is H2 with the sign turned and a later entry, so its development t was implied by H2's.

## Robustness

- **Stress (one tick plus USD 2.50).** Claude's stress column (H1 +0.59 and −2.80; H2 −2.87 and
  −1.05 in `claude/REPORT.md`) is wrong: `claude/study.py:140-141` and `claude/round2.py:60-62` take
  the tick as the median `min_price_increment` over every instrument of the root, calendar spreads
  included, which gives ZN half its tick (0.13 bp a round trip against the correct 0.23; Fable review,
  `research/audit/fable_review_2026-12-05/ATT-1.md`, section 2, item 1). The numbers of record are
  Codex's: H1 +0.11 in development and −2.90 in validation; H2 −2.82 and −0.95; the round-2 pick
  +1.92 (t 2.00) and −0.46 (t −0.34). No gate uses the stress.
- **Instruments.** ZF and ZB give the same signs (secondaries, round-2 V09 and V10).
- **Horizon of the source paper** (exit at T+8 instead of T+5; Fable diagnostic): the H1 group earns
  −0.77 (t −0.44) in development and −1.04 (t −0.38) in validation.

## What the Fable review added (`research/audit/fable_review_2026-12-05/ATT-1.md`: PASS)

1. Exact re-runs of all four scripts; 71 of 72 H1 trades and 60 of 61 H2 trades common to both
   studies, reactions equal to 0.00005 bp; code causal; costs as registered (about 0.05 bp a round
   trip).
2. **The proxy is not attention.** Kroner's attention is the five-day share of Bloomberg news on the
   topic; morning ZN volume barely predicts the reaction size (rank correlation +0.12 in development,
   −0.05 in validation) and did not rise on 2022 CPI mornings, when reactions were five times their
   usual size. ATT-1 answered "do busy and quiet pre-release mornings separate reversal from
   continuation?" (no), which says little about Kroner.
3. **Even a perfect measure would be too weak.** The paper's estimates leave at most about 1.5 bp of
   10-year reversal at two standard deviations of attention, against 8 to 14 bp of noise in a
   multi-day hold and about five trades a year; expected development t below 1.
4. **A post hoc lead, not a result.** Large CPI-day reactions faded from T+2 to T+8 earned +2.34
   (t 3.07) in development and +4.41 (t 1.95) in validation, but the search over about 130 cells
   gives a selection-adjusted p of 0.052, it has no mechanism, and the clean window holds eight or
   nine such trades. Recorded as a possible forward paper log (no holdout spent), about one chance
   in five of being real.
5. Corrections at close: `review_r1.md` misattributed the H1 difference (corrected there); "2022-2024"
   means 2022-03..2023-12; the Zhou citation is unverified (README Amendment 2); no `decision.json`
   existed (written now); one `research/trials.csv` row stands for 48 scored cells.

## What stays unspent

The 08:30 holdout 2024-01..2025-07 (declared for GK-112, never run) stays unread for any multi-day
post-release statistic. Windows read by this family: development 2010-06..2018-12 and validation
2019-01..2023-12, by both studies in both rounds and by the review's diagnostics.

## Lessons for the textbook

1. Check that the proxy behaves like the quantity it stands for before testing what it predicts:
   here "attention" should at least enlarge the reaction, and it did not.
2. Match the hold to the source: the lineage said reversal on days 2-8 and the rule exited at T+5.
3. A new direction chosen after validation is a follow-up with its own registration, even inside a
   round 2.

## Reproduce

```bash
uv run --locked python scripts/study_extract_att1.py
uv run --locked python research/signals/ATT-1/claude/study.py
uv run --locked python research/signals/ATT-1/claude/round2.py
uv run --locked python research/signals/ATT-1/codex/study.py
uv run --locked python research/signals/ATT-1/codex/round2.py
```
