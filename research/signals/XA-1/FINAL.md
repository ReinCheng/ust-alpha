# XA-1 · Final (Claude, 2026-12-02)

**Decision: `rejected` (H1 fails kill criteria 1 and 2; no round-2 design passes Amendment 1).**
Equity futures do lead the 10-year Treasury future at five minutes before costs (gross +0.026 bp a
trade, t 5.5 in development), but the edge is about half the desk round trip, so the pre-registered
rule (ES leading ZN, L 5, h 5, |z| ≥ 2) loses at the desk cost in both windows (development −0.218 bp
a day, t −5.87; validation −0.373, t −5.63; Claude's study, USD 3k DV01 per order). In a bounded
second round all four researchers independently found the same best family, gold or the yen leading
ZF over 15 minutes with a large gap, and in every study it loses in validation. The holdout
(2023-2026) was not used.

## Round 1 (H1 and the registered family)

| Study | Development daily net (t) | Validation daily net (t) | Gross per trade, development |
|---|---|---|---|
| Claude | −0.218 (−5.87) | −0.373 (−5.63) | +0.026 (t 5.5) |
| Antigravity | −0.239 (−6.43) | −0.380 (−5.75) | positive |
| Codex | −USD 687 a session | −USD 977 a session | positive |
| Grok | negative, t < −2 | negative | positive (gross Sharpe 1.92) |

No cell of the 324-cell family is positive in both windows (Claude); an independent audit reproduced
the headlines under strictly causal execution. The zero-beta contrast earns about the same as H1, so
most of the gross edge is ZN's own five-minute reversal, not the equity lead.

## Round 2 (Amendment 1: at most 20 declared variants each; gate: development t ≥ 2.5 and validation > 0)

| Study (declared) | Pick | Development daily net bp (t) | Validation daily net bp (t) | Gate |
|---|---|---:|---:|---|
| Claude (20, commit 7314e76) | GC → ZF, L 15, h 15, \|z\| ≥ 3 | +0.049 (2.10) | −0.018 (−0.36) | fails |
| Antigravity (20) | 6J → ZF, L 15, h 15, \|z\| ≥ 4 | +0.037 (2.15) | −0.027 (−0.72) | fails |
| Grok (20, declaration hash 7336f723) | GC → ZF, L 15, h 15, \|z\| ≥ 4 | +0.039 (2.24) | −0.032 (−0.81) | fails |
| Codex (18) | GC → ZF, L 15, h 15, \|z\| ≥ 4 | +0.044 (2.53) | −0.051 (−1.56) | fails (validation) |

All at the desk cost, USD 3k DV01 per order. Grok and Codex chose the identical specification; their
development t differ (2.24 and 2.53) because of implementation details (Codex applies the FOMC
blackout to scheduled dates per convention C2 and records about 7% fewer trades). Both lose in
validation. Every pick loses under one tick plus USD 2.50 (Claude: −0.109 bp a day in development;
Codex: −USD 46 a day), and entering one minute later cuts the development t to 1.8-2.0. Gross,
the lead from gold and the yen into ZF is real in 2010-2018 (Claude t 3.65) and gone in 2019-2022
(t 0.53).

## What we learned
1. Cross-asset lead-lag into Treasury futures at 5-30 minutes exists before costs and is about half
   the size needed to pay a round trip; it also decayed after 2018.
2. Four independent second rounds converged on the same family (non-equity leaders into ZF with a
   large gap), and all four failed validation: the strongest evidence in this programme that a
   result is not an artefact of one researcher's choices, and that it is still not tradable.
3. Cross-asset moves belong in the book as conditioners (for example, of order-flow or release
   rules), not as standalone intraday trades.

## Peer review
Four independent round-1 studies, an independent audit, four independent round-2 studies with
declared variants. Holdout untouched. Paper: Working Paper 10 (`website/signals/xa-1.md`).
