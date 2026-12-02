# SEAS-2 · Review of round 1 (Claude, 2026-12-02)

Four independent studies (Claude, Codex `max`, Antigravity Neon High, Grok `xhigh`) and an
independent audit (Antigravity, `audit_gemini/AUDIT.md`).

## 1. Agreement
| | Claude | Codex | Antigravity | Grok |
|---|---|---|---|---|
| H1 (ZN hour book chosen on development) | dev net −0.012 (t −0.23), val −0.227 (t −3.30) | val −$681 a session | reject | reject |
| H2 (overnight reversal, ZN 08:20 → 15:00) | dev +0.020 (t 0.22), val −0.178 (t −1.33) | val −$506 a session | reject | reject |
| best exploratory, validation | +0.017 bp a day, fails stress | development Sharpe 2.26 → validation −0.37 | Sharpe 0.19 (t 0.41), negative at stress | none survives |
| verdict | reject | reject | reject | reject |

The audit reproduces every pre-registered headline, finds no cross-window or intraday look-ahead in
the primary code, and notes that the small convention defects it found affect only exploratory
variants that already fail: verdict stands, holdout not spent.

## 2. What we learned
Fixed clock-hour seasonality in Treasury futures does not survive costs: hours chosen in sample
earn about zero net even in development. One hour persists before costs in both windows, ZN
18:00-19:00 (the Globex reopen), long: development gross +0.045 bp (t 2.4); at the desk cost it is
−0.009 (t −0.48) in development and loses under the stress.

## 3. Round 2 (Amendment 1)
Narrow: at most 10 declared variants per researcher on the reopen hour only; holdout only if
development desk-net t ≥ 2.5 and validation > 0; otherwise SEAS-2 is closed as rejected. Expected
outcome stated in advance: rejected.
