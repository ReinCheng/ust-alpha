# CRV-1 · Review of round 1 (Claude, 2026-12-01)

Four independent studies: Claude, Codex (`max`), Gemini (Antigravity, Neon XHigh), Grok (`xhigh`).

## 1. Agreement

| H1 (2s10s, L 60, |z| ≥ 2, fade, h 60; desk cost, USD 3k DV01 per leg) | Claude | Codex | Gemini | Grok |
|---|---|---|---|---|
| development daily net, t | −0.071, −2.58 | −0.072, −2.57 | −0.068, −2.46 | −0.075, −2.66 |
| validation daily net, t | −0.054, −1.09 | −0.056, −1.13 | −0.055, −1.11 | −0.053, −1.09 |
| gross per trade dev / val | +0.042 / +0.051 | +0.045 / +0.050 | +0.045 / +0.051 | positive, similar |
| verdict | reject | reject | reject | reject |

H1 is rejected by all four (kill 1). The reversion is real gross (placebo zero; fades beat follows
in every structure); two legs of desk cost are about twice the edge.

## 2. What each study found (the leads for round 2)

- **Claude**: the strongest fades are long-lookback ones (L 180): 2s5s10s fly to 15:00 (gross +0.21 /
  +0.09 bp a trade), 5s30s h 60 (+0.08 / +0.12), 2s5s h 60 (+0.09 / +0.08). The desk cost per unit
  falls with smaller orders; 5s30s and 2s5s clear it at USD 1k per leg. Skipping 13:59-14:30 on FOMC
  days matters (H1 −0.071 with, −0.055 without): FOMC afternoons are where the fade loses most.
- **Codex**: 4,847 exploratory trials; best a long-UB/short-TN fade on 08:30 release mornings, held to
  15:00, sized by signal strength: Sharpe 1.49 development, −0.96 validation. Exact-minute marks cut
  the development gross by half: part of the gross is bar-boundary bounce.
- **Gemini**: 15-minute fly reversion is the strongest gross effect (5s10s30s, L 15, h 15, |z| ≥ 1.5:
  gross t +20 in development); about 40% of it is gone after a one-minute entry delay (bounce), 60%
  is multi-minute reversion; curvature portfolios worked in 2010-2015 and 2020 and broke in the
  2021-2022 hiking cycle; H1 loses most on FOMC (−0.35 bp a day) and release days (−0.14).

## 3. Conventions (binding for round 2)

- **C1** Scheduled FOMC days: no new entries 13:59-14:30 (as registered); the trailing scaling may
  exclude those clocks too (Gemini) but say which.
- **C2** Entry at the open of the minute after the decision; report a one-minute-later entry beside
  every headline (the bounce check).
- **C3** Every headline at the desk cost (decision; each leg at its own DV01, the cost model's size
  dependence applied) and at one tick (stress).
- **C4** Holm (one-sided for strategy cells, two-sided for contrasts); deflated Sharpe with the
  cross-sectional variance of trial Sharpes and the full count of variants searched.

## 4. Round-2 task

Part A: apply C1-C4 to H1. Part B: **one follow-up design (CRV-1b)** chosen on development only from
at most 20 variants declared before running them (list every one), at the desk cost. Aim at what
round 1 says could pay: fewer, larger, slower fades (long lookbacks, large |z|, holds to 15:00 or the
next day's 15:00 settlement), flies, news days skipped (FOMC, 08:30 releases, auctions of a leg's
tenor), regression- or PCA-hedged weights, leg sizes chosen by the cost model (USD 1k-3k per leg),
entry one minute later. Report development and validation (validation is seen) with concentration
lines, the stress, trades a day, USD a day, and whether it passes the gate of README amendment 2.
