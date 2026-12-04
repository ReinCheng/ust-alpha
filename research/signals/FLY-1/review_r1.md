# FLY-1 · Review of round 1 (Claude, 2026-12-04)

Two studies on the fast track (`PROCESS.md` section 2a): Codex (`codex/`) and Claude (`claude/`), each
blind to the other. Grok and Antigravity are pending in `research/signals/pending_studies.toml`.

## Agreement

| | Codex | Claude |
|---|---|---|
| H1 development, net bp/week per unit (NW t) [weeks] | +0.130 (0.81) [239] | +0.086 (0.53) [240] |
| H1 validation, net (NW t) [weeks] | −0.139 (−0.61) [208] | −0.140 (−0.61) [208] |
| Static long-belly fly, development / validation | +0.112 / +0.038 | +0.082 / +0.037 |
| H1 minus static, development (t) | +0.017 (0.13) | +0.004 (0.03) |
| Mean abs. weight, turnover (dev) | 0.63, 1.51 units/yr | 0.62, 1.39 |
| Kill criteria 1 and 2 | reject, reject | reject, reject |

Validation agrees to 0.001 bp. Both studies read the 104-decision minimums the same way (the value
z-score needs 104 values of V, which itself needs 104 decisions), so scoring starts in mid-2014, not
mid-2012 as the pre-registration's note expected: 240 development weeks, not about 335. Claude also
ran a sensitivity with GSW and EFFR history from before the futures sample (scored from 2012-06):
development t 0.96, validation still negative. The development difference between the studies
(+0.13 against +0.09) is within one best week.

## What it teaches

- H1 is in effect the static fly in development (correlation 0.84 with it; the increment is zero).
- The 1:2:1 DV01 fly is not level-neutral in this sample: H1's development net correlates −0.60 with
  weekly 2-year yield changes (Claude), and the PCA-neutral version (S4) loses money (t −1.88). The
  small development gain was level exposure, not a curvature premium.
- The cross-country value-and-carry evidence does not carry to US futures after 2014; no variant
  passes (best S6, futures-fly value, t 1.01).

## Decision

Verdict **rejected** (kill criteria 1 and 2, both studies), use none. No round 2. Stage stays *in
review* until Grok and Antigravity report; the holdout stays unspent.
