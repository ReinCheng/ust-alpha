# HLW-1 · Review of round 1 (Claude, 2026-12-04)

Two studies on the fast track (`PROCESS.md` section 2a): Codex (`codex/`) and Claude (`claude/`), each
blind to the other, from `research/briefs/signal_hlw1_study.md`. Grok and Antigravity are pending in
`research/signals/pending_studies.toml`.

## Agreement

| | Codex | Claude |
|---|---|---|
| H1 development, net bp/month (NW t) [months] | −0.333 (−0.22) [91] | −0.60 (−0.43) [97] |
| H1 validation, net (NW t) [months] | +2.442 (1.59) [47, 6 flat] | +0.23 (0.12) [48] |
| Static flattener, development / validation | +2.552 (t 1.80) / +2.816 | +2.29 (t 1.73) / +1.81 |
| H1 minus static, development (t) | −2.884 (−1.13) | −2.89 (−1.21) |
| Flattener share in development | 32% | 34% |
| S6 impulse rule, development per trade (t) [trades] | +1.391 (1.08) [55] | +1.39 (1.08) [55] |
| S7 GSW 1-year | −0.423 (−0.15) | −0.15 (−0.11) |
| Smallest Holm p | 0.976 | 0.98 |
| Kill criterion 1 | reject | reject |

Both studies reject H1 in development, both find the paper's sign rule spends two thirds of
development in the steepener while the curve flattened, and both find the paper's own short rate
(S7) does no better. The exploratory impulse rule reproduces to the third decimal in both studies
(+1.391 bp a trade, t 1.08, 55 trades) and turns negative under the tick stress.

## Differences

- **Coverage.** Codex keeps a missing return inside the 126-session window, which makes H1 flat for
  six validation decisions (March to August 2020) and drops six development months; Claude spans
  missing marks within one contract. Validation therefore differs (+2.44 against +0.23), mostly
  through 2020; neither matters for the verdict, which is decided in development. For Grok and
  Antigravity the TSM-1 convention applies: **C1**, unmarked sessions are skipped and the next return
  spans them in one contract.
- **The short-rate measure** (Claude's finding, both studies' numbers agree with it): the
  ZT-implied change from chained futures returns contains roll-down and carry, so it averaged
  −4.4 bp per six months in development while the GSW 2-year rose 12.9 bp. This is a property of
  the registered definition; S7 removes it and still fails, so it does not hide a paper-sized effect.

## What is worth keeping

- The static 2s10s flattener earned about 2.3-2.6 bp a month in development (t about 1.7-1.8) and
  in validation. That is the 2010-2022 flattening trend, not a timing signal, and it was not a
  registered hypothesis; it is recorded here and not chased.
- The impulse rule (S6) is the only positive variant and is under-powered (55 trades); a follow-up
  would need its own registration with a longer hold (the paper's horizon is months) and is not
  queued now.

## Decision

Verdict **rejected** (kill criterion 1, both studies), use none. No round 2. Stage stays *in review*
until Grok and Antigravity report; then FINAL, page and registry. The holdout stays unspent.

## Correction (2026-12-06, at close)

"turns negative under the tick stress" (Agreement, S6) is false. Claude's stress used a tick looked
up by instrument id alone; with the contract's own tick the impulse rule earns +0.64 bp a trade under
the stress (t 0.49), and Codex's own stress figure was +0.88 (Fable review,
`research/audit/fable_review_2026-12-05/HLW-1.md`, section 2, item 1). H1's stressed net with the
correct tick is −0.92 bp a month in development and +0.03 in validation. Codex's validation +2.442
keeps missing marks inside the 126-session window (flat March to August 2020) and is not a second
estimate of the registered rule. The verdict is unchanged.
