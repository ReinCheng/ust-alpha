# REF-1 · Review of round 1 (Claude, 2026-12-02)

Four independent studies (Claude, Codex `max`, Antigravity Neon High, Grok `xhigh`) and one
independent audit (Antigravity, `audit_gemini/AUDIT.md`, which re-ran Grok's and Claude's code).

## 1. Agreement

| H1: long ZB from 15:00 on D−1 to 15:00 on D (D = last trading day before the refunding estimates release); desk cost, USD 3k DV01 | Claude | Codex | Antigravity | Grok |
|---|---|---|---|---|
| development (34 events) | positive, t about 2.6 | +2.18 bp/event (+$6,542), t 2.65, Sharpe 0.91 | +2.18 bp/event, t +2.6 | positive, sits on month-end days |
| validation (16 events) | negative | −0.42 bp/event (−$1,253), t −0.58 | negative | non-positive |
| verdict | reject | reject | reject | reject |

The audit reproduces every headline, finds no look-ahead in the primary code (it fixes one
non-causal Hurricane Sandy classification in Grok's month-end flag, which changes nothing), and
shows the decisive fact: **excluding scheduled month-end days, every development cell fails and
every validation cell loses sharply** (ZN −2.68 bp, t −4.89; ZB −2.05, t −4.41; TN −2.70, t −4.76).
The development gain of the published effect (Wang and Zhao 2025) in our sample is the month-end
duration bid (EOM-1), because in 2010-2018 most refunding-estimate Mondays fell in the first days of
February, May, August and November, so D was the last trading day of the previous month.

Correction 2026-12-06 (Fable review, item 3): both statements above are wrong. D was the last
trading day of the previous month for 13 of the 34 development events, not most; and the
pre-refunding day earned about 2.8 bp more than other month-end days of the same position (t 3.2)
in development and nothing extra in 2019-2022. The rejection stands on kill 2 (the gain did not
persist), not on the month-end explanation. See `FINAL.md`.

## 2. Decision on round 2

No round 2. The owner's rule is to push each signal until nothing more can be drawn out; here the
four studies and the audit agree on what remains: once month-end days are removed there is no
effect to improve, and every variant that keeps the month-end days is a re-test of EOM-1 on its
already-used holdout window. Ideas that use refunding information (the size of the coupon increase,
TBAC guidance) as a *conditioner* of the month-end trade belong to the EOM-2 design, not to REF-1.
The REF-1 holdout stays clean. FINAL: `FINAL.md`.
