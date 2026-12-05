# ONI-1 · Review of round 1 (Claude, 2026-12-05)

Two studies on the fast track (`PROCESS.md` section 2a): Codex (`codex/`) and Claude (`claude/`), each
blind to the other. Grok and Antigravity are pending in `research/signals/pending_studies.toml`.

## Agreement

| | Codex | Claude |
|---|---|---|
| H1 development, net bp/trade (daily NW t) [trades] | +0.164 (2.17) [387] | +0.164 (2.18) [387] |
| H1 validation, net bp/trade (NW t) [trades] | +0.209 (1.78) [173] | +0.209 (1.78) [173] |
| Stress `tick-v1`, development bp/trade | −0.009 | −0.009 |
| Kill criteria 1, 2, 3 | pass, pass, cap at watch | pass, pass, cap at watch |

The studies agree to the third decimal on every headline, including the 387 and 173 trades.

## What it teaches

- **The first round-1 pass of the fast track.** After an extreme one-sided afternoon in the Treasury futures strip, fading it in ZN from 18:30 to 03:00 earns +0.16 bp a trade in development and +0.21 in validation at the desk cost (about USD 100 a session at USD 3k DV01). Caveat (results audit m8, 2026-12-05): `desk-v1` is fitted mostly on US-hours fills, and the 18:30 and 03:00 orders are overnight; at `tick-v1` the development edge is −0.009 bp, so the USD figure is an upper bound.
- **It is thin.** At one tick per round trip the development edge is gone (−0.009 bp), so kill criterion 3 caps the verdict at `watch`; leaving 2018 out drops the development t to 1.33; overnight costs are not in the desk model.
- **The long side carries it** (after selling: +0.28 bp a trade, t 2.87 in development), as Boyarchenko, Larsen and Whelan find in equities; part of the long/short gap is the unconditional overnight drift.
- **Flow is not clearly better than price.** In validation the same rule on the afternoon price move earned more (+0.77 bp a trade, t 2.43; H1 minus it t −1.33). The price version is a benchmark, not a test; it is noted for round 2 and COMBO-1.
- Data: about 30% of entries use the 15-minute fallback because the 18:30 bar is often empty; `unsigned_volume` is zero in the flow table (not used).

## Decision

Round 1 passes kill criteria 1 and 2 in both studies; the stress caps the verdict at **watch**. Per `PROCESS.md` (L1 → L2), Grok and Antigravity study it blind next (first in the backlog), then Claude runs the holdout once. Stage *in study*; use none until the holdout.
