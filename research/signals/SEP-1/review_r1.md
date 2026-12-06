# SEP-1 (H1) and DOT-1 (H2) · Review of round 1 (Claude, 2026-12-06)

Two studies on the fast track (`PROCESS.md` section 2a): Claude (`claude/`) and Codex (`codex/`), each
blind to the other, from `research/briefs/signal_sep1_study.md` and the frozen extract
`data/studies/sep1` (development and validation only). Study level **L1**; Grok and Antigravity are
listed in `research/signals/pending_studies.toml`. H1 (SEP-1, convergence toward the fresh next-year
dot) and H2 (DOT-1, drift away from the stale dot from T+30) are judged separately (pre-registration
section 7). Units: bp of rate × units per event; one unit = USD 3k DV01; decision cost `tick-v1`,
stress `tick-1.5`; **w > 0 = short futures**.

## The two studies agree event by event

| | Codex | Claude |
|---|---|---|
| Releases scored, development / validation (2022-12-14 buffer not scored) | 29 / 14 | 29 / 14 |
| H1 events / H2 events, development | 29 / 28 (2012-04-25 skipped: 38-session hold) | 29 / 28 |
| H1 events / H2 events, validation | 14 / 14 | 14 / 14 |
| Zero-weight events; moved exits; settlement-fallback marks | 0; 0; 0 | 0; 0; 0 |
| Entry marks on the 14:00-14:58 fallback | 2017-06-15, 2019-03-21 | the same two |
| **H1 development**: gross / **net** per event (NW t; plain t) | +0.59 / **+0.30 (0.08; 0.08)** | +0.59 / **+0.31 (0.08; 0.08)** |
| H1 development: hit rate, mean \|w\|, net per unit, `tick-1.5` | 59%, 0.82, +0.37, +0.20 | 59%, 0.82, +0.37, +0.20 |
| H1 development without the best (2017-12-13, +45.5) / worst (2018-09-26, −37.4) | −1.31 / +1.65 | −1.31 / +1.65 |
| **H1 validation**: net (NW t) | **−9.09 (−0.78)** | **−9.09 (−0.78)** |
| H1 validation without the 2019-12-11 hold (n 13) | +0.08 | +0.08 (t 0.01) |
| **H2 development**: gross / **net** (NW t; plain t) | −2.72 / **−2.99 (−1.49; −1.21)** | −2.72 / **−2.99 (−1.49; −1.21)** |
| H2 development without the best event (2018-09-26, +37.4) | −4.48 | −4.48 (t −3.24) |
| **H2 validation**: net (NW t) | **+12.48 (1.00)** | **+12.48 (1.00)** |
| H2 validation without the 2019-12-11 hold (n 13) | +4.66 | +4.66 (t 0.40) |
| Benchmark (b), H1: reaction momentum, dev / val net | −2.03 / −4.96 | −2.03 / −4.96 |
| H1 − (b), dev / val (NW t) | **+2.33 (0.51)** / −4.14 (−0.36) | **+2.33 (0.51)** / −4.14 (−0.36) |
| Benchmark (b), H2: six-week trend, dev / val net | −1.21 / +6.78 | −1.21 / +6.78 |
| H2 − (b), dev / val (NW t) | **−1.78 (−0.46)** / +5.70 (1.99) | **−1.78 (−0.46)** / +5.70 (1.99) |
| Benchmark (c), stale dots, dev net (28 common events) | +0.81 | +0.81 |
| H1 − (c), dev (NW t; correlation) / val | **−0.45 (−0.69)** / +28.65 (1.40) | **−0.45 (−0.69; 0.99)** / +28.65 (1.40) |
| (d) standing short, w = +1, dev / val | −3.51 / +11.20 | −3.51 / +11.20 |
| H1 by regime: 2012-01..2015-06 (n 15) / 2015-09..2018-12 (n 14) | −1.29 / +2.01 | −1.29 / +2.02 |
| H1 leave-one-year-out NW t, development | −0.37 to +0.46 | −0.37 to +0.46 |
| H2 leave-one-year-out NW t, development | −2.89 to −0.98 | −2.89 to −0.98 |
| Hold split (D3), dev: H1 entry→D / D→exit; corr(second half, H2) | −1.99 / +2.43; −0.95 | −1.99 (t −0.59) / +2.43 (t 1.01); −0.95 |
| Dots-cycle book (D4), dev / val | −2.34 / +3.61 | −2.34 (t −0.65) / +3.61 |
| Settlement-only marks (D7), H1 / H2 dev | +0.41 / −3.02 | +0.41 / −3.02 |
| Deflated Sharpe, H1 / H2 dev | 0.082 / 0.008 (19 IDs) | 0.07 / 0.006 (26 candidates) |
| Kill criteria, H1 / H2 | reject / reject | reject / reject |

Matching the two event tables on the release date: the same 43 releases, the same contract at every
event, the same reaction Δ and revision R exactly, w within 0.0007, G within 0.07 bp and net per event
within 0.015 bp. The residual differences come from the EFFR alignment (Codex dates EFFR to its 09:00
publication on the next business day; Claude carries the last observation over CME-open bank
holidays). The scripts share no code.

Where they differ (none touches a gate):

- **Rounding.** H1 development net is +0.3048 (Codex) and +0.3051 (Claude): +0.30 and +0.31 in the
  reports.
- **Benchmark (d) matching.** Claude reports H1 − (d) with (d) scaled to H1's mean \|w\| (+3.18, t
  1.47); Codex at one unit (+3.81, t 1.65). Both are reported benchmarks, not tests.
- **Caps.** Claude evaluates every cap; Codex marks the caps "gate unreached" once kill 1 fails. The
  values are the same.
- **Diagnostic 8 (40-session exit).** Claude caps the exit at H1's exit (only 2012-04-25, 38
  sessions, is affected): −1.74 vs −1.82.
- **Diagnostic 9 (portfolio fit).** Different peer logs and matching (Claude: whole-hold overlap with
  FOMC-1 and EQS-1; Codex: P&L prorated by calendar overlap, PFD-1 included): H1 against FOMC-1 −0.28
  vs −0.13 in development. Sparse samples; descriptive only.
- **Error-correction slope s.e.** The point estimate is +0.081 in both. Claude reports the OLS s.e.
  0.112 (HC1 0.079); Codex the NW s.e. 0.054, whose 95% interval [−0.029, +0.190] excludes SR 1204's
  0.27. With 29 events and lag 3 the NW s.e. is probably too small; the OLS interval does not exclude
  0.27 (1.7 s.e. below). Either way 0.13 is inside.

## Critique

Both studies implement definitions 1-8 as written: the ZT session grid, C1 marks with the fallback
order of definition 1, contracts resolved by root, named month, expiry month and life, the
futures-implied root basis b and the EFFR offset e over the 60 dates before the mark (57-60 complete
basis dates; none below 40), G at T, S at T−1 with b and e to T−2, g at D with b and e to D−1, the
clip at 25 bp, and `tick-v1` per unit. Both corrupt every bar, settlement and EFFR value after each
entry, decision and exit (Claude: a random factor in [0.95, 1.05]; Codex: 715 million price fields
across replays) and see no change in any signal, weight or completed P&L. No look-ahead.

1. **Tick: 0.0025 in the extract, 0.005 in the pre-registration.** Definition 7 says "the tick of the
   entry definition", and the extract's GE and SR3 definitions carry 0.0025 for every contract except
   GEZ3 (Dec 2023), which carries 0.005. The pre-registration's own arithmetic used the deferred tick
   0.005 (0.6 bp × \|w\|). Both studies applied the literal field (cost about 0.35 bp × \|w\|) and
   reported 0.005 beside. The extract holds one tick per symbol definition, so the date-correct
   deferred tick cannot be recovered from it: the same reference-data gap as EQS-1 (Amendment 1 item 5,
   Amendment 2 item 2, where the 0.005 figures became the figures of record). At 0.005: H1 development
   **+0.10 (t 0.03)**, its `tick-1.5` stress −0.10 (the stress cap would then trigger); H2 development
   −3.18; validation H1 −9.28, H2 +12.30. **No verdict depends on the tick**: costs are 0.3-0.6 bp
   against an event sd of 19 bp. The 0.005 figures are the conservative reading and are recorded in
   `decision.json` beside the literal ones.
2. **GEZ3 matching.** Two things share the symbol. (i) The 2012 events trade GEZ3 = December 2013;
   both studies resolve it by date (Claude labels contracts with the expiry month, e.g.
   `GEZ3 (2013-12)`). (ii) The 2022-03-16 event trades GEZ3 = December 2023, whose definition the
   vendor rewrote at the April 2023 SOFR conversion (expiry 2023-04-14), so the literal
   "expiry month" match fails. Claude resolves it by symbol with the life condition (flagged
   `resolved_by=symbol`); Codex through the earlier listing with the same id and activation date. Same
   contract, same marks, the same net (+54.5 H1, +57.4 H2). This is EQS-1 Amendment 1 item 1, but here
   the contract enters H1 itself (one validation event), not only diagnostics. It is also the only
   event at a 0.005 tick, which shows the tick field follows the definition version, not the date.
3. **The 2019-12-11 hold spans March 2020.** With no March 2020 SEP the hold runs 2019-12-12 to
   2020-06-09 (125 sessions, twice the median 62). H1 was short GEZ0 at w = +1 (G +33 bp: the dot
   above the market) through the emergency cuts: **−128.35**, which alone moves the validation mean by
   −9.17. Without it H1 validation is +0.08 (n 13). H2 (long from 2020-01-24, w2 = −1) earned
   +114.15; without it H2 validation is +4.66 (t 0.40), and the two SR3 events (2022-06, 2022-09) are
   −72.91 on average for H2. Both studies report validation with and without the hold, as registered.
   Validation vetoes only, so the hold changes no verdict, but H2's kill 3 "pass" rests on it.
4. **Sub-period counts.** The registered date boundaries give **15** development events in
   2012-01..2015-06 and **14** in 2015-09..2018-12; the pre-registration's section 2 table says 14 and
   15. Both studies used the dates (the binding definition) and say so. The table is a typo, to be
   corrected under "Amendments" before the L2 studies, together with points 1 and 2 (as in EQS-1
   Amendment 1).
5. **Power.** The realised sd of the hold rate change was 19.9 bp in development (prior 15) and 64 bp
   in validation (prior 25), so the development MDE at t 1.5 was 5.5-5.7 bp, not 4.2 (H2: 4.3 vs 3.0).
   H1's 90% interval [−5.8, +6.4] still contains the lower half of the 3-8 bp the literature implied.
   H1 is not shown absent; it is not detectable at this sample size. H2 is negative in 6 of 7
   development years and loses −4.48 (t −3.24) without its best event: that is evidence against
   DOT-1's sign on this clock, not just an absence of power.
6. **Minor.** Claude's headline table labels the NW lag "2"; the computed lag is 3 for n 29 and 2 for
   n 14 (`results.json` `nw_lag`), as registered; the t values are right. The basis b moves w's sign
   in only 1-5 events per window, and no basis variant (D6) changes either conclusion. In the MDP 2
   era (to 2015-11) about half of the event bar marks differ from settlement by more than one tick, yet
   settlement-only results agree within 0.1 bp.

## What the study learned (findings, not passes)

- **Day-0 pass-through of the dot revision.** The market's move from T−1 to T+1 loads on the dot
  revision R = dot − stale dot with slope **0.20 (t 3.2 OLS; 3.5 HC1; Codex NW s.e. 0.045)**,
  R² 0.29, in development 2012-2018: inside SR 1204's next-year range (0.34 daily, 0.26 intraday,
  against a survey surprise). The survey-free surprise S passes through nothing (−0.03): it is mostly
  the standing dots-minus-market gap, which the market already knew. In validation the R slope is
  0.04. So the dots move the market, but **the move is absorbed before T+1 15:00**, where H1 enters.
- **Holding-period convergence.** The slope of the next-year contract's rate change over the hold on
  G is **+0.08 ± 0.11** (OLS s.e.) in development, consistent with zero and with SR 1204's 0.13 at
  eight quarters, 1.7 s.e. below its 0.27 at four quarters; −0.54 in validation. At 0.27 H1 would have
  earned about 0.27 × 34 bp (mean \|G\|) ≈ 9 bp an event; it earned 0.6 gross.
- **What little convergence there is comes late in the quarter** (D3: −1.99 before D, +2.43 after,
  neither significant), which is exactly why H2 loses: from T+30 the market drifts, if anything, back
  toward the stale dot. Engstrom's weak hold-to-maturity anchoring is not monetisable mark to market
  on this clock.
- **H1 is the stale-dot gap.** H1 and benchmark (c) correlate 0.99 in development; the new release
  adds −0.45 bp over the stale dots. The tradable content of a fresh dot is its revision, and that is
  priced on the day.

## Secondary family (development only; Holm one-sided over six; none passes)

| test | Codex net (NW t; Holm p) | Claude net (NW t; Holm p) |
|---|---|---|
| S1 current-year dot in ZQ (n 22) | +0.27 (0.46; 1.00) | +0.27 (0.46; 1.00) |
| S2 20-session hold | −4.43 (−1.32; 1.00) | −4.43 (−1.32; 1.00) |
| S3 S as the signal | −0.30 (−0.08; 1.00) | −0.30 (−0.08; 1.00) |
| S4 ZT at `desk-v1`, USD 3k per order | +1.11 (0.37; 1.00) | +1.10 (0.37; 1.00) |
| S5 H2 decided at T+20 | −5.01 (−1.98; 1.00) | −5.01 (−1.98; 1.00) |
| S6 H2 only if \|g\| > 15 bp (n 28, 20 traded) | −3.11 (−1.56; 1.00) | −3.11 (−1.56; 1.00) |

S5 and S6 confirm H2's negative sign. A reversed DOT-1 ("late-quarter drift back toward the stale
dot") was found after looking, has the opposite sign in validation, and would need its own
registration and the unread forward window.

## Kill criteria (both studies, `tick-v1`, USD 3k DV01 per unit)

**H1 (SEP-1)**

| criterion | value | outcome |
|---|---|---|
| 1. development mean net > 0 and NW t ≥ 1.5 | +0.30 / +0.31, t 0.08 (at 0.005: +0.10, t 0.03) | **fails** |
| 2. development H1 > benchmark (b) reaction momentum | +0.31 vs −2.03 (diff +2.33, t 0.51) | passes |
| 3. validation mean net > 0 | −9.09 (+0.08 without 2019-12-11) | **fails** |
| 4. cap: H1 > (c) stale dots, 28 common dev events | −0.45 (t −0.69) | would cap |
| 4. cap: each development regime > 0 | 2012-01..2015-06 −1.29 (n 15); 2015-09..2018-12 +2.02 (n 14) | would cap |
| 4. cap: development without the best event > 0 | −1.31 | would cap |
| 4. cap: development under `tick-1.5` > 0 | +0.20 (−0.10 at the 0.005 tick) | ok (fragile) |
| 5. L1 → L2 | | not reached |
| **verdict** | | **reject** |

**H2 (DOT-1)**

| criterion | value | outcome |
|---|---|---|
| 1. development mean net > 0 and NW t ≥ 1.5 | −2.99, t −1.49 | **fails** |
| 2. development H2 > benchmark (b) six-week trend | −2.99 vs −1.21 (diff −1.78, t −0.46) | **fails** |
| 3. validation mean net > 0 | +12.48 (+4.66 without 2019-12-11) | passes |
| 4. cap: development without the best event > 0 | −4.48 | would cap |
| 4. cap: development under `tick-1.5` > 0 | −3.08 | would cap |
| 5. L1 → L2 | | not reached |
| **verdict** | | **reject** |

## Privacy at intake

Removed after `intake_worker.py` (recorded in `intake_<agent>.json` under `redactions`, with the
SHA-256 of the cleaned files; every other cell byte-identical to the worker's file):

- `claude/events.csv` and `codex/events.csv`: the per-row root basis columns `b_pre_bp`,
  `b_entry_bp`, `b_D_bp` (44 and 43 rows). With the public dot and the kept G (or S, g2) and e, b gives
  the 15:00 contract rate exactly (r_c = dot − G/100 + (b + e)/100; first row: 0.610%), i.e. a per-row
  vendor price. G, S, R, Δ, g2, e, rate changes, gross, cost and net stay; G alone gives only the
  derived m = r_c − b − e, not the contract rate.
- `codex/events.csv`: `H1_stress_net_bp`, `H2_stress_net_bp` (per-row `tick-1.5` net; project rule).
  Aggregate stress statistics stay in both `results.json`.

Checked absent: no per-row price, settlement or rate level in any other column, no per-event arrays
in either `results.json` (aggregates only), no desk-cost table parameter (S4 uses the desk cost per
order at USD 3k internally and writes only per-event aggregates). Both `study.py` files still write
the removed columns when re-run. No tool caches were in either agent folder.

## Decision

H1 (SEP-1) and H2 (DOT-1) **rejected** (H1: kill criteria 1 and 3; H2: kill criteria 1 and 2; both
studies, both ticks), use none. No round 2 (fast track: both reject in development). Stage stays
*in review* until Grok and Antigravity report; a pass in either reopens it. The holdout (2023-2026,
neighbour-exposed) and the forward window stay unspent. Before the L2 studies, an amendment should
fix the readings of points 1, 2 and 4 (0.005 tick figures of record, GEZ3 by symbol, regime counts
15/14). A survey-based surprise (NY Fed SME/SPD/SMP vintages) entered at T would be a new
registration. FINAL, registry and page follow after the Grok and Antigravity studies.
