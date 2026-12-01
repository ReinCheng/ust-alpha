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
