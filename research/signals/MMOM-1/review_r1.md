# MMOM-1 · Review of round 1 (Claude, 2026-12-05)

Two studies on the fast track (`PROCESS.md` section 2a): Claude (`claude/`) and Codex (`codex/`), each
blind to the other, from `research/briefs/signal_mmom1_study.md`. Study level **L1**; Grok and
Antigravity are listed in `research/signals/pending_studies.toml`.

## The two studies agree month by month

| | Codex | Claude |
|---|---|---|
| Grid G / decisions / scored holds (development, validation) / listed | 3,141 / 139 / 90, 48 / 1 | 3,141 / 139 / 90, 48 / 1 |
| H1 development: gross / cost / **net** bp a month (NW t) | +0.098 / 0.042 / **+0.055 (0.05)** | +0.098 / 0.042 / **+0.055 (0.05)** |
| H1 development halves, 2011-2014 / 2015-2018 net | +1.280 / −1.016 | +1.28 / −1.02 |
| H1 validation: gross / cost / **net** (NW t) | −3.379 / 0.039 / **−3.418 (−1.89)** | −3.379 / 0.039 / **−3.418 (−1.89)** |
| Stress `tick-v1`, development / validation | −0.143 / −3.555 | −0.143 / −3.555 |
| Turnover Σ\|Δw\|, order units a month, development | 0.741, 2.074 | 0.74, 2.07 |
| Static basket w̄ (ZT, ZF, ZN, ZB, UB) | −0.163, −0.090, −0.023, +0.098, +0.178 | −0.16, −0.09, −0.02, +0.10, +0.18 |
| (b) static basket net, development / validation | +0.391 / +0.570 | +0.39 / +0.57 |
| **H1 − (b)**, development (t) | **−0.336 (−0.38)** | **−0.34 (−0.38)** |
| **Alpha on (c)** level basket, development (t); beta | **−0.441 (−0.47)**; +0.128 | **−0.44 (−0.47)**; +0.128 |
| Static ZT-ZN flattener, development / validation | +2.196 / +2.088 | +2.20 / +2.09 |
| S2 (6-1), development net (t; Holm p) | +1.388 (1.20; 0.705) | +1.39 (1.20; 0.70) |
| S4 (duration-adjusted), development / validation | −1.038 (−0.92) / +1.409 (0.88) | −1.04 (−0.92) / +1.41 (0.88) |
| Deflated Sharpe, H1 development | 0.197 (7 rules), 0.090 (15) | 0.20 (7), 0.09 (15) |
| Kill criteria 1, 2, 3, 4 | reject × 4 | reject × 4 |

Matching the two `months.csv`: the same 139 decisions, the same five weights at every decision (to
5×10⁻⁶) and net per month to 5×10⁻⁶ bp. Both find every root marked on every grid session (fallback:
two ZT marks and one UB mark), and every roll on the last joint grid session before the switch.
Claude also reproduced H1's gross with a separate vectorised calculation; Codex with a daily replay
of all 138 holds. The scripts share no code.

Where they differ (none touches a gate):

- **Inference details.** Claude's mean tests use the normal approximation, Codex's Student t (95%
  interval of the development net [−1.94, +2.05] against [−1.97, +2.08]).
- **Control regressions.** Claude regresses H1 net on the static flattener's gross (alpha −0.95, t
  −0.98), Codex on its net (−0.936, −0.97); for (c) both use the basket's gross, as registered.
- **Level-conditioning diagnostic.** Claude correlates the ZB+UB weight with the look-back ZN return
  (+0.72 / +0.81), Codex the UB weight (+0.63 / +0.84). Same reading.
- **EFFR availability.** Both use the next New York business day; Codex sets it at 09:00. The carry
  basket is the same (−0.70 / −2.40).

## Critique

Both studies follow definitions 1-10: the chained yield-equivalent index (no step spans two
contracts; the code raises if one would), the 10th-grid-session clock, the 2-12 raw price-return
ranking, linear weights with gross 2, orders from turnover and rolls, the book running across the
window boundary. Both perturb every price after each decision mark and every price in the 21 skipped
sessions with weights unchanged at all 139 decisions; GSW and EFFR rows not yet available are
scrambled or delayed with unchanged (or correctly changed) carries. No look-ahead.

1. **H1 is a level-conditioned slope bet, as the registration expected.** UB has the largest |w| in
   69 of 90 development months; H1 gross loads +0.51 on the 2s10s return (t 5.0) and +0.42 on 10s30s
   (R² 0.39); its level beta is +0.128 (t 3.74) although it is DV01-neutral under fixed durations.
   Once the static tilt (kill 2) or the level (kill 3) is removed, nothing remains.
2. **Validation loss is 2021.** After the 2020 rally H1 was long the long end and the long end sold
   off (2021: −12.0 bp a month; zero-lower-bound phase 2020-Q2..2021 −7.29, t −2.93). Codex notes the
   loss survives dropping any single year (leave-one-year-out t −2.93..−0.35).
3. **Power was overstated.** The development sd is 11.3 bp a month, not the 8 bp assumed, so t 1.5
   needed +1.53 bp, not +1.27. The one-sided upper bound (+1.73 bp, annual Sharpe about 0.53) rules
   out the upper half of Durham's range, not its lower end.
4. **Reversal (kill 7) not triggered.** H1 t +0.05; S4 (Martellini et al.'s construction) −0.92 in
   development and +0.88 in validation: no stable reversal either.
5. **Data notes (Claude).** Three degraded vendor dates serve as signal end-points (not decisions or
   rolls); isolated 14:59 prints at least three ticks away from both neighbours (UB 192 marks) move a
   ranking by about 1%; Databento reuses symbols a decade apart (ZTH1), handled by id, symbol and
   date. **`configs/calendars/fomc_dates.csv` dates the March 15, 2020 (Sunday) unscheduled statement
   2020-03-23** (the meeting label says March 15), so S5 kept the 2020-03-16 step; it affects S5's
   look-back at 12 decisions and no conclusion. The calendar row is left for the orchestrator to
   check (`fomc_events.csv` has both 2020-03-15 and 2020-03-23).
6. Roll timing uses the volume-based switch table (`PROCESS.md` 2b); no decision falls between a roll
   mark and its switch with the contracts unmarked in between, so it cannot move a weight here.

## Kill criteria (both studies, `desk-v1`, USD 3k DV01 per order)

1. **Development** (mean net ≤ 0 or NW t < 1.5 → reject): +0.055 bp, t 0.05. **Reject** in both.
2. **Static basket** (H1 − (b) ≤ 0 → reject): −0.336 bp (t −0.38). **Reject** in both.
3. **Level control** (alpha on (c) ≤ 0 → reject): −0.441 bp (t −0.47). **Reject** in both.
4. **Validation** (mean net ≤ 0 → reject): −3.418 bp (t −1.89). **Reject** in both.
5. **Stress**: moot (development −0.143).
6. **Level**: L1, not raised; the holdout (2023-2026) stays unspent.
7. **Reversal** (development t ≤ −1.5): not triggered (H1 +0.05, S4 −0.92).

## What it teaches

- Durham's raw-return maturity momentum does not carry to Treasury futures after 2011: development
  Sharpe 0.02, validation −0.87. In 2011-2022 "long the tenor that rallied most" is mostly the static
  long-end tilt (the flattener HLW-1 also found), which a fixed basket earns without timing.
- Ranking by yield-equivalent return (S4) flips sign between windows; neither momentum nor the
  Martellini reversal is stable at the one-month hold.
- No secondary survives Holm (best S2, 6-1 look-back, +1.39 bp, Holm p 0.70).

## Privacy at intake

Nothing removed. No desk-cost parameter appears: both studies write per-month cost at USD 3k only
(Codex also in USD, about USD 117-136 a month), allowed by the owner's rule of 2026-12-03. No price
is in any file; the monthly scores are trailing returns in price bps. Both `months.csv` files carry a
per-month `tick-v1` stress cost over five legs and several orders, from which single entry marks
cannot be read off directly (unlike one-leg holds); listed with the same note as SEAS-3 for the
orchestrator. No tool caches were in either folder.

## Decision

Verdict **rejected** (kill criteria 1-4, both studies), use none. No round 2 (fast track: both reject
in development). Stage stays *in review* until Grok and Antigravity report; a pass in either reopens
it. The holdout stays unspent. FINAL, registry and page follow after the Grok and Antigravity
studies.
