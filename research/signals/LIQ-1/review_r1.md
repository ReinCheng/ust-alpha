# LIQ-1 · Review of round 1 (Claude, 2026-12-06)

Two studies on the fast track (`PROCESS.md` section 2a): Claude (`claude/`, run `claude-r1-20261205`)
and Codex (`codex/`, run `codex-r1-20261205`), each blind to the other, from
`research/briefs/signal_liq1_study.md`. Study level **L1**. H1 (ONI-1 trades sized by
w = clip(VIX / its trailing 252-close median, 0.5, 2), the VIX dated strictly before the signal date)
decides; H2 (OFI-1b) is exposed and only reported (pre-registration sections 2 and 7). All figures
are `desk-v1` at USD 3k DV01 per order (a trade of w units pays w orders at that cost), yield bp.

## Reproduction gate (before any VIX was joined): both exact

| rule, window | registered | Claude | Codex |
|---|---|---|---|
| ONI-1 H1 development | 387 trades, +0.164 bp, t 2.18 | 387, +0.164211, 2.1795 | 387, +0.164211, 2.1795 |
| ONI-1 H1 validation | 173, +0.209, t 1.78 | 173, +0.209257, 1.7763 | 173, +0.209257, 1.7763 |
| OFI-1b development | 1,438, +0.0556 bp a day, t 4.01 | 1,438, +0.055552, 4.0141 | 1,438, +0.055552, 4.0141 |
| OFI-1b validation | 588, +0.0128, t 0.54 | 588, +0.012774, 0.5438 | 588, +0.012774, 0.5438 |

Both studies imported the published ONI-1 (`ONI-1/claude/study.py`) and OFI-1 (`round2.py` v01) code
unchanged; OFI-1b ran in a child process on the `ofi1/` sub-extract. The VIX state counts equal the
pre-registration's section 2 table in development (650 / 703 / 591, mean w 1.075, sd 0.306, 86
sessions with V ≥ 30). Validation has 1,033 scored sessions, not 1,034: the registration's table
counted 2022-12-30, whose next session lies in the holdout (one low-state session, no trade).

**Cross-check at intake.** Claude's per-trade table and Codex's per-session arrays hold the same 387 +
173 trades: the same dates, sides and weights, and unit net equal to within 5×10⁻⁷ bp (Claude rounds
to six digits). Recomputing Delta from Claude's trades gives Codex's daily mean exactly (+0.008045,
−0.004514), and the NW t recomputed from Codex's daily Delta (Bartlett, lag 7 and 6) is 1.41 and
−0.71. The two scripts share only the published base-rule code.

## H1: the two studies side by side

| | Codex | Claude |
|---|---|---|
| trades; w̄ (sd w), development / validation | 387; 1.0515 / 173; 1.0460 | 387; 1.051 (0.288) / 173; 1.046 (0.345) |
| U (equal size) net per trade, dev / val | +0.1642 / +0.2093 | +0.164 / +0.209 |
| S (scaled) net per trade, dev / val | +0.2152 / +0.1907 | +0.215 / +0.191 |
| S / w̄ net per trade (= net per unit traded), dev / val | +0.2046 / +0.1823 | +0.205 / +0.182 |
| **Delta, development: bp per session (NW t); per trade** | **+0.00805 (1.41); +0.0404** | **+0.0080 (1.41); +0.040** |
| **Delta, validation** | **−0.00451 (−0.71); −0.0270** | **−0.0045 (−0.71); −0.027** |
| Delta in USD per session at 3k, dev / val | +24.14 / −13.54 | +24 / not reported |
| Annual Sharpe U → S, development | 0.783 → 0.855 | 0.78 → 0.86 |
| ΔSR development [90% joint block bootstrap] | +0.072 [−0.104, +0.247] | +0.072 [−0.108, +0.244] |
| Annual Sharpe U → S, validation | 0.839 → 0.646 | 0.84 → 0.65 |
| ΔSR validation [90%] | −0.193 [−0.405, +0.072] | −0.193 [−0.415, +0.072] |
| `tick-v1` net per unit traded, scaled vs unit, dev | +0.031 vs −0.009 | +0.031 vs −0.009 |
| `tick-v1` per unit traded, val | +0.017 vs +0.043 | +0.017 vs +0.043 |
| 2018 share of development Delta | 84.8% | 85% |
| development without 2018 | +0.00141 (t 0.25) | +0.0014 (t 0.25) |
| leave-one-year-out range, dev: mean; t | [+0.00141, +0.01019]; [0.25, 1.83] | same |
| largest \|Delta\| session, dev; mean without it | 2011-10-10 (−3.77 bp); +0.00999 (t 1.86, Claude) | same |
| largest \|Delta\| session, val; mean without it | 2020-04-06 (−5.12 bp); +0.00044 | same (110% of the total) |
| OLS slope of unit net on k, dev (NW t) / val | +0.528 (2.07) / −0.102 (−0.58) | +0.53 (2.07) / −0.10 (−0.58) |
| slope with k_RV, dev: k; k_RV | +0.612 (2.34); −0.461 (−1.13) | +0.61 (2.34); −0.46 (−1.13) |

The bootstrap intervals differ in the third decimal (each study's own resampler on the same seed);
nothing else differs beyond rounding.

**Benchmarks (identical in both studies).**

| benchmark | Delta dev (t), SR | Delta val (t), SR |
|---|---|---|
| (a) equal size U | 0, 0.783 | 0, 0.839 |
| (b) own ZN volatility (C1 marks, 20-session RMS over its 252-session median) | −0.00413 (−0.97), 0.622 | −0.00194 (−0.26), 0.676 |
| (c) inverse VIX | −0.00593 (−1.48), 0.660 | +0.00328 (+0.70), 0.922 |

**State table (unit net per trade, identical).** Development low / mid / high: 135 / 143 / 109
trades, +0.037 / +0.216 / +0.254 bp, sd 1.39 / 1.28 / 1.80; high − low +0.218 (Welch t 1.04).
Validation: 72 / 55 / 46 trades, +0.242 / +0.357 / −0.018, high − low −0.259 (t −0.81).

## Kill criteria (H1, `desk-v1`, USD 3k DV01 per unit; both studies)

| # | rule | value | outcome |
|---|---|---|---|
| 1 | development mean Delta ≤ 0 or NW t < 1.5 → reject | +0.00805 bp a session, t 1.41 | **fails → reject** |
| 2 | development SR(S) ≤ SR(U) → reject | 0.855 vs 0.783 | passes |
| 3 | validation mean Delta ≤ 0 → reject | −0.00451 | **fails → reject** |
| 4 | development SR(S) ≤ SR of (b) → at most watch | 0.855 vs 0.622 | would not bind |
| 5 | any development leave-one-year-out mean Delta ≤ 0 → at most watch | minimum +0.00141 (without 2018) | would not bind |
| 6 | development `tick-v1` net per unit traded of S ≤ 0 → at most watch | +0.031 | would not bind |
| 7 | use never above ONI-1's | — | moot (rejected) |
| 8-10 | holdout, forward, H2 forward | — | not reached; see "Holdout" below |

## Critique

Both studies implement definitions 1-7 as written: V and the 252-close median dated strictly before
d, w clipped to [0.5, 2], cost and stress scaled by w, Delta = S / w̄ − U on the daily series with
w̄ fixed per window, NW lag max(floor(4(T/100)^(2/9)), 2), a joint stationary block bootstrap. Both
corrupt every VIX close on or after d (Codex at all 3,228 scored dates of both rules, Claude at 608
dates) and see no weight change; both rerun ONI-1's own flow-and-price corruption check. Claude
verified that the development Delta per trade equals Cov(w, n) / w̄ (0.040413 both ways). No
look-ahead.

1. **The development effect sits at the registered detection limit and is mostly 2018.** The
   pre-registration (section 4) said t ≥ 1.5 needs a Delta of about +0.046 bp a trade (β ≥ about
   0.53 bp per unit of w). The estimate is +0.040 bp a trade and the slope +0.53: an edge rising about
   2.6 times as fast as the weight, at the edge of what 387 trades can see. 85% of it comes from
   2018 (175 high-state sessions, ONI-1's best year at +0.40 bp a trade); without 2018 it is +0.0014
   (t 0.25). The registration foresaw that 2011 and 2018 would dominate development.
2. **Single sessions move both windows.** Development's largest |Delta| session (2011-10-10, −3.77
   bp) is adverse: without it t is 1.86. Validation's sign rests on 2020-04-06 (the −5.61 bp ONI-1
   trade at high w, 110% of the validation total; without it +0.0004). Neither exclusion was
   registered and the full window decides; read together they say the data cannot separate a small
   positive timing value from zero. Claude's proposed round-2 winsorised line would not change that.
3. **Grossman-Miller, not Nagel, in development.** The mean rises across states (+0.04, +0.22, +0.25)
   but so does the risk (sd 1.28 to 1.80 from mid to high); the per-trade Sharpe stops rising after
   mid. The Sharpe gain (+0.07) has a 90% interval of [−0.10, +0.25] and turns into −0.19 in
   validation, where the high state is the worst (−0.02 bp a trade). The equity result (conditional
   Sharpe doubling as the VIX rises) does not transfer here.
4. **The VIX is not the traded contract's volatility, but this does not help.** The pre-registration
   expected benchmark (b) to do as well as H1; it does worse in both windows (Delta t −0.97, −0.26),
   and in development the VIX slope survives the k_RV control (t 2.34). In validation both slopes are
   negative and small. Inverse VIX (c), the volatility-targeting direction, is negative in
   development and positive in validation. No sizing direction is stable across the two windows.
5. **Secondary family: all six development Deltas positive, none survives Holm.** S1 same-day close
   +0.0076 (t 1.33, Holm 0.37); S2 gate +0.0186 (0.99; 0.49); S3 VIX level +0.0064 (0.82; 0.49); S4
   long only +0.0056 (1.76; 0.24); S5 price fade +0.0035 (0.88; 0.49); S6 continuous +0.0103 (1.61;
   0.27). They share the weight and largely the trades, so six positive signs are one piece of
   evidence. S4 (BLW's sell-off asymmetry) is the strongest; high-state longs beat high-state shorts
   in both windows (development +0.41 vs +0.14, validation +0.20 vs −0.27). **Not a lead to chase
   here:** S4 was not the decision rule, its validation was not registered, and it is **not blind**
   any more (Claude's trade table publishes side, w and unit net for every validation trade). A
   long-only VIX conditioner would need its own registration judged on the forward window.
6. **Same-day close (BLW's timing) does no better** than the strict previous close (S1 t 1.33 vs
   1.41; the two k series correlate 0.94 in development).
7. **H2 (OFI-1b), exposed, reported, decides nothing.** Identical in both studies: Delta +0.0052 a
   day (t 1.08) in development and +0.0070 (t 1.10) in validation; Sharpe 1.404 → 1.381 in
   development (ΔSR −0.023 [−0.16, +0.11]) and 0.280 → 0.408 in validation. Driven by the stress
   episodes the registration named (2011 74% of development, 2015-08-24 36%; 2020-03-03 35% of
   validation). Its high-state conditional Sharpe is below the low state's in both windows. Under
   the registration it can only be judged forward (kill 10).
8. **Conventions where the studies differ (no number changes).** Conditional Sharpe by state: Codex
   on the daily series with flats, Claude per trade. Codex also reconciles every session to the ONI-1
   calendar (52 and 33 early closes kept as flats; 120 and 27 entry fallbacks, 15 and 4 exit
   fallbacks), so part of the result rests on the base study's minute-bar fill assumptions. Claude did not compute the desk view at actual order sizes (w × 3k): it is the
   orchestrator's (`PROCESS.md` section 3), and after rejection it answers no use question, so it
   is not computed.
9. **Code.** Both `study.py` files reproduce in under a minute, write byte-identical outputs on a
   rerun (Codex checked; Claude records the code hash in every trial), and keep the per-order desk
   cost out of every file except as the 3k aggregate (gross minus net). Codex's file is larger
   because it stores the four daily series per window and rule.

## Privacy at intake

Nothing removed (both `intake_<agent>.json` record `"redactions": []` and a privacy-review note; the
SHA-256 values are of the files as received). Checked field by field:

- no per-row `tick-v1` stress column or array in either file: stress appears only as window
  aggregates (per trade, per session, per unit traded);
- no price, mark or VIX level in any row: Claude's `trade_table_H1` (560 rows) carries session,
  window, side, k, w, w_rv, w_inv, state and unit desk net at 3k; Codex's per-session arrays carry
  session date, k, w, state, signed units and the desk-net series U, S, S / w̄ and Delta at 3k;
- no desk-cost table parameter: cost appears only as the fixed USD 3k round-trip aggregate, which is
  public by the owner's rule of 2026-12-03 and already equal to gross minus net in ONI-1's published
  results.

Per-row desk net at 3k is public under `PROCESS.md` section 8 (as SPK-1 kept per-event net). No tool
caches were in either agent folder. The trials (74 Claude, 16 Codex records; the same 11 candidate
IDs) are concatenated in `trials.jsonl`.

## Decision

H1 **rejected** in round 1 by both studies (kill 1: development Delta +0.00805 bp a session, NW t
1.41 < 1.5, 85% from 2018; kill 3: validation Delta −0.00451, t −0.71). Use none. No round 2
(fast track: both reject in development). Stage stays *in review* until Grok and Antigravity
report; a pass in either reopens it (but see the holdout note below). H2 decides nothing. ONI-1 is
unaffected: LIQ-1 conditions ONI-1's sizing, and ONI-1's own verdict is decided by its own rules
(ONI-1 Amendment 1). FINAL, registry and page follow after the Grok and Antigravity studies.

## Holdout: ONI-1's run no longer computes LIQ-1 as a decision

LIQ-1's pre-registration (section 2) put its only holdout reading inside ONI-1's single holdout run
and said that, if LIQ-1 were rejected first, the lines would be "reported as post-rejection and
change nothing". With the rejection now recorded, the cleaner course is to **drop the LIQ-1 rows
from ONI-1's holdout run altogether** (H1 on the 2023-2026 ONI-1 trades and the OFI-1b reused-holdout
rows from `data/studies/ofi1_full`): a rejected rule has no decision for a holdout to inform, and
dropping them keeps ONI-1's `HOLDOUT.md` and script about ONI-1 only.

Consequence to record: once ONI-1's holdout trades are published with their dates and unit net, the
LIQ-1 2023-2026 reading can be computed by anyone from the public VIX. The window is then **spent
for LIQ-1** (family `order_flow.liquidity_provision_state`, same footprint) even though no LIQ-1
row was computed. If Grok or Antigravity later pass LIQ-1 in development and validation, its only
clean confirmation is the registered forward window 2026-12-01 .. 2027-11-30 (kill 9).

**Proposed wording for ONI-1 Amendment 2** (to append under "Amendments" in
`research/signals/ONI-1/README.md`; the orchestrator applies it, before `ONI-1/HOLDOUT.md` is
written):

> ### Amendment 2 (2026-12-06, after LIQ-1's round 1, before Grok's and Antigravity's LIQ-1 studies and before the holdout; no rule change)
>
> LIQ-1 was rejected in round 1 by Claude and Codex (`research/signals/LIQ-1/review_r1.md`: kill 1,
> development Delta +0.0080 bp a session, NW t 1.41; kill 3, validation Delta −0.0045). Amendment 1
> is withdrawn: ONI-1's single holdout run does not compute the LIQ-1 rows (H1 on the holdout trades,
> or the OFI-1b reused-holdout rows), and its plan and script list ONI-1's own statistics only.
> Publishing ONI-1's holdout trades makes the 2023-2026 window spent for LIQ-1's family; any later
> LIQ-1 confirmation uses its forward window (2026-12-01 .. 2027-11-30). ONI-1's own rules,
> windows and verdict are unchanged.

LIQ-1's README would carry a matching note under its own "Amendments" (its section 2 holdout claim
and kill 8 lapse; the forward window, kill 9, is the only confirmation left), also for the
orchestrator to apply.

## What it teaches

- ONI-1's overnight fade in ZN earns a little more per trade when equity volatility is high relative
  to its last year, but only in proportion to its larger risk, and only in 2011-2018 (mostly 2018).
  In 2019-2022 the high-VIX trades were the worst.
- Scaling by the VIX, by the inverse VIX or by ZN's own volatility: none beats equal size in both
  windows. Equal size stays ONI-1's rule.
- The equity evidence (Nagel; Boyarchenko, Larsen and Whelan) does not transfer at a detectable size
  to Treasury overnight flow. The power section was right: a detectable effect needed an edge rising
  about 2.6 times as fast as the weight, and the development estimate landed just at that line
  before validation reversed it.
