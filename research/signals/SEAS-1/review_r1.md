# SEAS-1 · Review of round 1 (Claude, 2026-12-01)

Codex (`max`), Grok (`xhigh`) and Claude; Gemini's Antigravity quota is exhausted (catch-up later).

## 1. Agreement

| H1 (ZN, desk cost, USD 3k DV01) | Codex | Grok | Claude |
|---|---|---|---|
| development: days, net bp/day, t | 2,141, +0.0091, 0.42 | 2,130, +0.0088, 0.41 | 2,141, +0.0091, 0.42 |
| validation | 1,001, +0.0146, 0.43 | 997, +0.0167, 0.48 | 1,001, +0.0146, 0.43 |
| gross (development / validation) | +0.062 / +0.068 | +0.062 / ... | +0.062 / +0.068 |
| one-tick stress, development | −0.161 (t −7.5) | −0.161 (t −7.5) | −0.161 (t −7.5) |
| verdict | reject | reject | reject |

H1 is rejected by all three (kill 1: development t < 2). The effect exists before costs (gross
Sharpe about 1.0 in both windows; the 11:00 placebo earns nothing), and the desk cost on ZN takes
most of it. Grok drops 11 development and 4 validation days that follow a session it does not count
(convention C1).

## 2. What each study found

- **Claude**: on ZN the whole effect sits on FOMC statement days (69 days +0.88 bp, the other 2,072
  −0.02); best family cell UB, previous close → 14:30, sign × min(|z|, 2): development +0.069 bp
  (t 3.37, Sharpe 1.21, Holm p 0.05), validation +0.048 (Sharpe 0.57).
- **Codex**: the same numbers; HAC intervals, exact-minute and delayed-fill checks, a degraded-day
  audit, a paired close-minus-morning test (t 2.3 in both windows). An 8,598-variant exploratory
  search found TN at 14:55 with a large-move and agreement filter (Sharpe 1.97 / 2.51), but most of
  it is the final minute before the 15:00 settlement, it loses at one tick in development, and its
  deflated Sharpe is about zero after 8,700 trials: not evidence, a lead for the settlement window.
- **Grok**: the same numbers; a 566-variant exploratory grid whose best cell is **UB, previous
  close → 14:30, skipping scheduled FOMC days**: development +0.056 bp (t 3.05, Sharpe 1.17),
  validation +0.049 (t 1.33, Sharpe 0.80). On UB the momentum is not an FOMC artefact.

## 3. Conventions (binding for round 2)

- **C1** The previous close is the 15:00 price of the previous trading day under the 14:59 rule
  (sessions that are not trading days are skipped, not counted as gaps).
- **C2** FOMC filters use scheduled statement dates (known in advance); the conditioner labels
  realized dates.
- **C3** Report every headline at the desk cost (decision) and at one tick (stress), with
  exact-minute marks as a sensitivity.
- **C4** Holm with one-sided p for strategy cells, two-sided for contrasts; deflated Sharpe with
  the cross-sectional variance of the trial Sharpes and the full count of variants searched.

## 4. Round-2 task

Part A: apply C1-C4. Part B: **one follow-up design (SEAS-1b)** chosen on development only from at
most 20 variants declared before running them (list every one), at USD 3k DV01 per order and the
desk cost. Report development and validation (validation is seen) with the concentration lines,
the stress and the trades a day. Amendment 1 of `README.md` fixes the gate under which the merged
follow-up may use the holdout once.
