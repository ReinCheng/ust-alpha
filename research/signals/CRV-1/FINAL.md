# CRV-1 · Final aggregation (Claude, 2026-12-01)

**Decision: H1 `rejected` (kill criterion 1); no follow-up is eligible for the holdout, which stays
clean.** Fading a large 60-minute 2s10s move for 60 minutes earns a small, real gross edge (about
+0.045 bp of yield a trade in both windows), but every leg pays the desk cost, and two legs cost about
twice the edge: −0.07 bp a day in development (t −2.5) at USD 3k DV01 per leg. Four independent
studies (Claude, Codex, Gemini, Grok) agree to the second decimal.

## How we got here

1. Pre-registration (`README.md`) and holdout `[crv1]` before any curve return; the SEAS-1 extract
   (nothing from 2023 on) supplies the bars. Weak prior evidence, stated up front.
2. Round 1: four independent studies. No round 2: no design passes development at the desk cost,
   so nothing could earn the holdout, and the effect's size is now well measured.

## Results (H1: 2s10s, L 60, |z| ≥ 2, fade, h 60; USD 3k DV01 per leg, desk cost)

| researcher | development daily net (t) | validation daily net (t) | gross per trade dev / val |
|---|---|---|---|
| Claude | −0.071 (−2.58) | −0.054 (−1.09) | +0.042 / +0.051 |
| Codex | −0.072 (−2.57) | −0.056 (−1.13) | +0.045 / +0.050 |
| Gemini | −0.068 (−2.46) | −0.055 (−1.11) | +0.045 / +0.051 |
| Grok | −0.075 (−2.66) | −0.053 (−1.09) | positive, similar |

- **The reversion is real**: the random-earlier-day placebo earns nothing gross; fades beat follows
  in every structure; Gemini measures 15-minute butterfly reversion at a gross development t of +20
  (5s10s30s), about 60% of which survives a one-minute entry delay.
- **Searches**: Claude 252 registered cells (2 positive in both windows, tiny), Codex 4,847
  exploratory trials (its best, a TN-UB fade on release mornings, Sharpe 1.49 in development, −0.96
  in validation), Gemini 252 cells plus exploratory regimes (curvature portfolios worked in 2010-2015
  and 2020, broke in the 2021-2022 hiking cycle), Grok 64 declared variants. Holm p is 1.0 and the
  deflated Sharpe 0 for every best cell.
- **Where it is worst**: FOMC days and 08:30 release days (policy news moves the curve for good).

## What we learned

Intraday curve and butterfly dislocations do revert, but by a few hundredths of a basis point per
trade. Executed leg by leg with aggressive orders, the trade can never pay. It could pay only if the
whole structure were executed as one order (CME inter-commodity spread books such as the 2s10s
"TUT" spread, one cost instead of two or three) or passively; both need quote data and the desk's
cost for spread orders, which its cost table does not yet have. Recorded as a lead for execution
design, not as a signal.

## Researchers

- **Claude**: pre-registration, study, the size analysis (cost versus gross at USD 1k and 3k per leg).
- **Codex**: the largest exploratory search (4,847 trials), exact-minute and delay diagnostics.
- **Gemini**: the butterfly decomposition (microstructure bounce versus multi-minute reversion), regime
  history.
- **Grok**: 64 pre-declared variants, the small-size finding.

## Round 2 and final decision (added 2026-12-02)

All four researchers ran round 2 (Amendment 2: at most 20 declared variants, holdout only if the
development desk-net t ≥ 2.5 and validation > 0). At the decision size (USD 3k DV01 per leg, USD 6k
on a fly belly) **no variant earns the holdout**:

| Researcher | Round-2 pick | Development desk net (t) | Validation | Gate |
|---|---|---|---|---|
| Claude | best of 20 fades (long lookbacks, large moves, news days skipped, book of four) | below t 2.5 | negative | fails |
| Codex | 5s30s fade after a partial retracement | +$33 a day (t 1.61) | +$44 a day | fails (t) |
| Grok | v14 | t 1.85 | −0.016 bp a day | fails |
| Antigravity | V18, three-structure curvature book | +0.0345 bp a day (t 2.15) | +0.0015 bp a day (t 0.03) | fails (t) |

Antigravity's V18 passed only at a smaller order size, whose results are private; at the decision
size its development t is 2.15 and its validation is zero. An independent audit (Claude Opus via
Antigravity, `audit/REPORT.md`) re-implemented V18 bit for bit, found no look-ahead, and confirmed
the rejection at the decision size. Every pick loses under the one-tick stress.

**Conclusion.** Intraday curve and butterfly reversion in Treasury futures is real before costs
(about +0.045 bp a trade gross for the registered 2s10s fade; +0.07 bp a day gross for V18), but a
curve trade pays the desk cost on two or three legs, and that cost is about the size of the edge.
The holdout `[crv1]` stays clean. A curve signal could matter only as part of a combined book that
nets its legs against other signals' trades (see the combination notes in
`research/lit/gemini_app/combination_2026-12-02.md`), which is COMBO-1's job, not CRV-1's.

## Peer review
Four independent round-1 implementations agree to the second decimal; four independent round-2
searches agree that nothing passes the gate; the one candidate that came close (V18) was rebuilt
blind by a separate auditor with identical trades.
