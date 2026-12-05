# SEAS-2 · Final (Claude, 2026-12-02)

**Decision: `rejected` (H1 and H2 fail their kill criteria; the round-2 reopen-hour follow-up fails
Amendment 1).** Fixed time-of-day positions in Treasury futures across the 23-hour session do not
survive costs: the ZN hour book chosen on development earns about zero net in development and loses
in validation, and the overnight-reversal rule loses in validation. The one hour that persists
before costs, the 18:00 Globex reopen (long ZN), is negative at the desk cost in development. In a
narrow second round, three independent researchers chose the same variant, long ZN 18:00-19:00 only
after a falling 15:00-17:00 close in the previous session, and all three find development t of
1.41-1.50, below the 2.5 gate. The holdout (2023-2026) was not used.

## Round 1

| | Claude | Codex | Antigravity | Grok |
|---|---|---|---|---|
| H1 (ZN hour book chosen on development) | dev −0.012 bp a day (t −0.23), val −0.227 (t −3.30) | val −USD 681 a session | reject | reject |
| H2 (overnight reversal, ZN 08:20 → 15:00) | dev +0.020 (t 0.22), val −0.178 (t −1.33) | val −USD 506 a session | reject | reject |

An independent audit (Antigravity) reproduced every pre-registered headline and found no look-ahead
in the primary code. The 18:00-19:00 ZN hour: development gross +0.045 bp (t 2.4), desk net −0.009
(t −0.48).

## Round 2 (Amendment 1: at most 10 declared reopen-hour variants each; gate: development t ≥ 2.5 and validation > 0)

| Study (declared) | Pick | Development daily net bp (t) | Validation daily net bp (t) | Gate |
|---|---|---:|---:|---|
| Claude (10, commit cb9ad0f) | ZN 18:00-19:00 long after a falling 15:00-17:00 close | +0.016 (1.41) | +0.078 (3.82) | fails |
| Antigravity (10) | same | +0.015 (1.41) | +0.077 (3.76) | fails |
| Codex (10) | same | +0.016 (1.50) | +0.078 (3.80) | fails |
| Grok | round 2 not completed (headless runs stopped before scoring; then its usage balance ran out) | | | pending |

All at the desk cost, USD 3k DV01 per order. One tick plus USD 2.50 turns the pick negative in
development (−0.056 bp a day, t −5.0) and to zero in validation; entering one minute later cuts the
validation gain by more than half. The always-long reopen hour loses in development (−0.009) and the long after a
rising close loses in both windows (t −2.4 and −2.0). Before October 2011 the Globex session opened
at 18:30, so the 18:00 rule has no trades before October 2011.

## What we learned
1. Clock-hour seasonality in Treasury futures is real before costs only at the reopen, and too small
   to pay a round trip.
2. A reversal of late-session selling at the reopen is the most robust pattern found here (three
   researchers chose it independently), but it was chosen with validation already seen in round 1,
   and its development evidence is weak (t 1.4-1.5). It is recorded as a lead for a new
   pre-registration tested forward on data from December 2026, not as a result.
3. Grok's round 2 is outstanding. ~~If its declared pick passes the gate, SEAS-2 reopens for its
   holdout; otherwise this decision stands.~~ Corrected 2026-12-05 (results audit, finding M2): the
   SEAS-2 family holdout (2023-01-01..2026-11-20) is spent (see SEAS-2c below), so a Grok round 2
   cannot reopen it; a Grok pick that passes the Amendment-1 gate can only be judged on a forward
   window from 2027.

## Peer review
Four independent round-1 studies and an audit; three independent round-2 studies that agree to
about the third decimal. Holdout untouched. Paper: Working Paper 11 (`website/signals/seas-2.md`).

## SEAS-2c: the evening long in the Ultra bond, one holdout run (2026-12-03)

Correction 2026-12-05 (results audit, finding M2): SEAS-2c is a **separate exploratory follow-up**,
not a SEAS-2 result. Its contract (UB), window (18:00-00:00) and sign were mined from the trial
ledger after validation had been seen, which Amendment 1 and `PROCESS.md` section 2 step 6 treat as
a follow-up with its own registration. Its run spent the SEAS-2 family holdout: the same 2023-2026
overnight footprint cannot be read again for any SEAS-2 or SEAS-2c rule, and later evidence for
either can only come from a forward window from 2027. The run below is reported as it was produced.

Found by the reconciled trial ledger of the peer review, fixed in README Amendment 2 before the run:
long UB from the 18:00 reopen to 00:00 every session (development +0.088 bp a day, t 3.50;
validation +0.119, t 1.70; both chosen after validation was seen). Holdout 2023-01-01..2026-11-20
(`holdout_seas2c.py`, `holdout_seas2c.json`), run once:

| | holdout |
|---|---:|
| sessions | 964 |
| desk net, bp a day | **−0.050 (t −1.08)** |
| gross | −0.003 (t −0.07) |
| stress | −0.151 (t −3.23) |
| USD a day at USD 3k DV01 | −151 |
| by year | 2023 +0.015, 2024 −0.025, 2025 −0.098, 2026 −0.100 |

Reported beside it: ZB 18:00-00:00 −0.033 (t −0.67); UB 18:30-00:30 +0.006 (t 0.13), stress
−0.096. **Verdict: SEAS-2c rejected.** The evening drift in the long end that ran through 2010-2022
is gone before costs in 2023-2026. The SEAS-2 family holdout is now spent.
