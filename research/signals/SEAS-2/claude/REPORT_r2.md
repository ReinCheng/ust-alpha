# SEAS-2 round 2 (Claude, 2026-12-02)

Declared 10 reopen-hour variants in `round2.py` (commit cb9ad0f) before scoring: ZN, ZF or UB;
entry 18:00 or 18:05; hold 30, 45 or 60 minutes; optional conditions on the previous session's
15:00-17:00 move. Desk cost at USD 3k DV01 per order. Results: `round2.json`. (A first launch of
the script started about a minute before the declaration commit because the commit hook rejected a
long line; it was stopped while still loading data, before any variant was scored or printed.)

| | Development daily net bp (t) | Validation daily net bp (t) |
|---|---:|---:|
| Pick V07: long ZN 18:00-19:00 only after a falling 15:00-17:00 close (desk) | +0.016 (1.41) | +0.078 (3.82) |
| same, gross | +0.038 (3.42) | +0.104 (5.03) |
| same, one tick + USD 2.50 | −0.056 (−5.01) | −0.003 (−0.15) |
| same, entry one minute later | +0.021 (2.07) | +0.031 (1.46) |
| V01 (round-1 hour, always long) | −0.009 (−0.48) | +0.039 (1.36) |

- Gate (development t ≥ 2.5 and validation > 0): **fails** (development t 1.41). The unconditional
  reopen hour loses at the desk cost in development; after a rising close it loses in both windows
  (V08: t −2.36 and −2.02).
- The pick is a reversal of late-session selling at the Globex reopen. It is stronger in 2019-2022
  than in 2010-2018, but the condition was chosen with validation in view, so the validation t is
  not evidence. Recorded as a lead for a fresh pre-registration tested only on data nobody has
  seen (forward from December 2026), not as a result.
- Verdict: **rejected**; SEAS-2 closes when the other three round-2 studies are in.
