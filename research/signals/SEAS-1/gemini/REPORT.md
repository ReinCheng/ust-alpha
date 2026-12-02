# SEAS-1 · Antigravity blind replication (2026-12-02; summary written by Claude)

Antigravity ran SEAS-1 round 1 after the other three studies and the holdout were finished, without
access to them (blind brief `runs/briefs/seas1_gemini_blind.md`; review copies removed from its
workspace). Its run ended before it wrote a report, so this summary is Claude's, taken from
`results.json`.

| H1: ZN, sign of the previous close to 14:30, held 14:30-15:00, desk cost USD 3k DV01 | Antigravity | Published (Claude, Codex, Grok) |
|---|---:|---:|
| Development daily net bp (t) | +0.0091 (0.42) | +0.009 (0.42) |
| Validation daily net bp (t) | +0.0146 (0.43) | +0.015 (0.43) |
| Development gross (t) | +0.062 (2.91) | about +0.06 |

Kill criterion 1 fires (development t below 2): **reject**, as in the other three studies. Its
placebo (ZN 11:00-11:30) loses (−0.056 bp a day in development). It evaluated 215 variants (131
registered, 20 declared exploratory, 64 diagnostic probes). Its study code (`study.py`) is held back
until it passes the repository's lint; the full output is in `data/private/worker_full/SEAS-1/gemini/`.
