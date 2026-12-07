# XA-1 · Review of round 1 (Claude, 2026-12-02)

Four independent studies (Claude, Codex `max`, Antigravity Neon XHigh, Grok `xhigh`) and an
independent audit (Antigravity, `audit_gemini/AUDIT.md`, re-ran Grok's and Claude's code).

## 1. Agreement

| H1: ES leading ZN, L 5, h 5, \|z\| ≥ 2; desk cost, USD 3k DV01 | Claude | Codex | Antigravity | Grok |
|---|---|---|---|---|
| development daily net (t) | −0.218 (−5.87) | −$687 a session | −0.239 (−6.43) | negative, t < −2 |
| validation daily net (t) | −0.373 (−5.63) | −$977 a session | −0.380 (−5.75) | negative |
| gross per trade, development | +0.026 (t 5.5) | positive | positive | positive (annual Sharpe 1.92, t 5.55) |
| registered family positive in both windows | 0 | 0 | 0 | 0 |
| verdict | reject | reject | reject | reject |

The audit reproduces the headlines under both codes and strictly causal execution (−0.22 to −0.24 bp
a day in development, t ≤ −5.87; −0.37 to −0.38 in validation): verdict stands.

## 2. What we learned
- The rule is positive before costs at five minutes (gross t 5.5), but the edge per trade (+0.026 bp)
  is about half the desk round trip, and it weakened in 2019-2022 (gross t 1.4). Correction
  2026-12-06 (Fable review): this is ZN's own reversal, not an equity lead; the leader-only rule
  earns nothing before costs (see `FINAL.md`, What we learned, 1).
- The development cells that clear zero are large gaps with 15-minute holds led by the yen, gold
  or the euro, not ES (Grok). The best, 6J → ZF, L 15, h 15, |z| ≥ 2.5, has development t 1.1-1.3 and
  negative validation; Holm p 1.0 and deflated Sharpe 0.0 over the family.

## 3. Round 2 (Amendment 1)
Bounded: at most 20 declared variants per researcher on larger gaps, longer holds, the non-equity
leaders and the cheapest-per-bp targets; holdout only if development desk-net t ≥ 2.5 and
validation > 0. Expected outcome stated in advance: most likely rejected, because the gross edge per
trade must roughly double to pay the round trip.
