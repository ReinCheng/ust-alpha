# GK-112 · Final aggregation (Claude, 2026-11-30)

**Decision: GK-112 (fade the first minute after 08:30 releases) is rejected.**
**GK-112C (ride the first minute) is rejected (exploratory follow-up; no registered gate passed, no
holdout).** Corrected 2026-12-06 from `watch` after the Fable review
(`research/audit/fable_review_2026-12-05/GK-112.md`, PASS on both): all four ride proposals fail the
family's only registered development gate (`README.md`, mean net ≤ 0 or NW t < 2.5 rejects), two on
sign; DESK-1 found no cell passing Holm at the desk's cost (`research/signals/DESK-1/SUMMARY.md`).
(Earlier note 2026-12-05, results audit m11: the `watch` was an exploratory label, not a verdict.)
The holdout (2024-01-01..2025-07-31) remains untouched.

## How we got here

1. Pre-registration (`README.md`) and holdout declaration (`configs/holdouts.toml`) written before any
   result; study extract with the holdout physically removed (`scripts/study_extract_gk112.py`).
2. Round 1: four independent studies (Codex `max`, Grok `xhigh`, Gemini Neon `xhigh`, Claude) from the
   same brief (`research/briefs/signal_gk112_study.md`); folders `codex/`, `grok/`, `gemini/`, `claude/`.
3. Review (`review_r1.md`): what each did well and badly, conventions fixed for everyone.
4. Round 2: every study revised with the shared conventions and proposed one continuation design.
5. This aggregation.

## Primary result, round 2 (identical across the four studies)

ZN front contract, s = -z1, 30-minute hold, 1-second entry delay, price bps per eligible event:

| window | events | trades | gross | net | NW t | IC |
|---|---|---|---|---|---|---|
| development 2010-2019 | 465 | 420 | -3.22 | **-5.43** | **-3.86** | -0.098 |
| validation 2020-2023 | 207 | 190 | -0.68 | -3.09 | -1.03 | -0.034 |
| seen 2026 (not evidence) | 39 | 36 | +10.18 | +6.95 | +0.75 | +0.21 |

All four studies reproduce these numbers once the conventions are shared (Codex -5.43 / -3.86,
Gemini -5.43 / -3.86, Grok -5.43 / -3.86, Claude -5.43 / -3.86).

Kill criteria: 1 (development) and 2 (validation) fire; 3 (non-release placebo) does not fire (gross
+0.1 to +0.25 bps on ~1,900 non-release mornings); 4 not applicable (no positive baseline); 5 (holdout)
not run because the signal is already rejected. Every root (ZT ZF ZN TN ZB UB), every release type,
both data eras and all volatility terciles have the wrong sign; 0 of 216 pre-registered variants are
positive after Holm; deflated Sharpe of the best cell 0.0045.

**What the market actually does:** the first-minute move is kept, not given back. It extends by
about 1-3 bps over the next 1-3 minutes and then stops.

## Continuation (part B)

| proposer | design | variants searched | development net / t | verdict |
|---|---|---|---|---|
| Codex | ZN, 3 min, \|z1\| >= 2 | 36 | -0.05 per trade | does not clear cost |
| Grok | ZN, 3 min, \|z1\| >= 1 | 21 | -0.10 / -0.37 | own kill list fires |
| Claude | (UB, 3 min, \|z1\| >= 2 best) | 36 | +0.22 / 0.50 | not tradable |
| Gemini | DV01 basket ZF ZN ZB UB, 30 min, \|mean z\| >= 2 | 48 | +0.47 / 1.43 (DSR 0.21) | best, still weak |

Gross continuation was there in development (e.g. ZN 3-minute gross +1.7 bps continuous, UB +3.0),
but one tick plus USD 2.50 round trip (1.4 bps on ZN) consumes it. Correction 2026-12-06 (Fable
review, item 2): the gross edge is a 2010-2015 result, not a current fact. ZN, \|z\| ≥ 1, 08:31
entry, 3-minute hold, gross per trade: +0.24 bp of yield in 2010-06..2015-11 (t 1.95), +0.12 in
2015-11..2019 (t 1.27), −0.03 in 2020-2023 (t −0.19); the basket's validation gross is 2022 alone
(`gemini/REPORT.md`, by period; `gemini/results.json`, `round2_continuation.proposal.by_year`). The strongest design (Gemini's basket) reaches
t = 1.43 after choosing among 48 variants; validation (already seen) is +0.53 gross. **Not taken to
the holdout:** it would use the only clean sample on a candidate below the 2.5 bar we set for
development, with ~25 holdout trades (no power).

**Former watch conditions, withdrawn 2026-12-06.** This section named two routes to reopen GK-112C:
passive entry from order-book data, or a consensus-surprise filter. The Fable review found both
unsound: a resting order on a momentum signal fills mainly when the signal is wrong (the missed fills
are the winners), and the first-minute move already is the market's reading of the surprise; the
consensus data are not held. It also tested the one version nobody had (the catalogue's original
idea: enter 5 seconds after the release, low-volume jumps continue more): the catalogue's own kill
fires (bottom minus top volume quartile −0.02, t −0.08, in development; −0.77, t −1.40, in
validation). The only clean 08:30 sample (2024-01..2025-07, 08:25-09:05 on release mornings) stays
unread and is kept for a future 08:30 question that brings new information. Lesson kept for the
textbook: in the 30 minutes after an 08:30 release the first-minute move says nothing about
direction, so neither fade it nor chase it.

## What each researcher contributed

- **Codex**: reference implementation; HAC intervals, permutation tests, gate table, capacity from
  displayed depth; found old TN rows to April 2012 and stale exits; byte-reproducible outputs.
- **Gemini**: best data hygiene: found the 2014-10-03 Databento gap (0 futures records, marked
  available), the 2019 ZT tick change, a phantom Sunday session, unsorted panel rows; best
  continuation design (cross-curve basket); retracted its own unsupported "late print" claim.
- **Grok**: per-horizon entries (no leakage between holds), boundary fixtures, raw-bar spot checks of
  the worst events; strictest continuation discipline (pre-declared selection rule, kill list).
- **Claude**: pre-registration, extract, review conventions, data checks of every claim (vendor gap
  confirmed by Databento metadata; no clock offset in either data era).

## Data fixes that came out of this study

`configs/data_quality.csv`: 2014-10-03 vendor gap (exclude), TN as a separate contract before
2016-01-12. Tick sizes are now taken per contract and date. The rates panel will be rebuilt as v2
with sorted rows and the phantom session dropped.
