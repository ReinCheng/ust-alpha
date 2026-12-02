# XA-1 · Cross-Asset Moves Leading Treasury Futures: Study Report (Gemini)

Script: [study.py](study.py) · Results: [results.json](results.json) · Diagnostics: [xa1_diagnostics.png](xa1_diagnostics.png) · Pre-registration: [README.md](../README.md)

## Round 2

**Verdict: `reject` (`passes_gate: false`).** Across 20 pre-declared Amendment-1 variants evaluated strictly at the decision size of **USD 3k DV01 per order** (written to `results.json` via `--declare-round2` before any scoring), **zero variants reach the Round 2 development holdout gate (`NW t >= 2.5`)**. The highest development desk-net NW t pick is **`R2-03` (`6J -> ZF`, `L = 15`, `h = 15`, `|z| >= 4.0`, 20-day OLS beta, unfiltered)**, which earns **+0.0367 bp/day (+USD 110/day, NW t = +2.15, annual Sharpe +0.68, 0.61 trades/day)** in development and flips negative to **−0.0271 bp/day (−USD 81/day, NW t = −0.72, annual Sharpe −0.37, 0.43 trades/day)** in validation — failing **both** legs of the holdout gate and falling far below the desk's Sharpe 2–3 bar. Worse, the `beta = 0` contrast proves **99% of `R2-03`'s development net P&L (+0.0363 of +0.0367 bp/day) comes from `ZF`'s own extreme 15-minute reversal**, not from `6J` leading `ZF`; the leader-only signal (`beta * r_6J`) loses money even *before* costs in both windows. Do not run the holdout; retire XA-1.

### Pre-Declared Scope, Expected Outcome, and Causality

- **Expected outcome stated in advance (before scoring)**: **rejected**. Even with larger gaps (`|z| 3.0–4.0`), 15–30 minute holds, non-equity or multi-leader OLS signals, and the lowest-cost-per-bp targets (`ZF`, `UB`), minute-bar cross-asset catch-up was expected to fall short of `NW t >= 2.5` in development and fail to stay positive in 2019–2022 validation, because sub-minute arbitrage absorbs true cross-asset news before the next minute open, higher `|z|` compresses trade count, and the remaining gross edge is mostly own-return mean reversion that weakened post-2018.
- **Pre-declared 20-variant grid** (`study.py::ROUND2_VARIANTS`, all strictly at **USD 3k DV01 per order**, selected strictly on development 2010–2018 desk-net daily NW t):
  - **Block A (`R2-01..R2-12`)**: Single non-equity leaders that cleared zero in Round 1 (`6J`, `GC`, `6E`) on lowest-cost targets (`ZF`, `UB`, plus `GC -> ZN`), `L in {15, 30}`, `h in {15, 30}`, `|z| in {3.0, 3.5, 4.0}`, 20-day rolling OLS beta.
  - **Block B (`R2-13..R2-16`)**: Causal 20-day Ridge-OLS multi-leader implied moves — `FX_GC_OLS3` (`6J, GC, 6E`) and `ALL6_OLS6` (all 6 leaders) — on `ZF` and `UB`, `L in {15, 30}`, `h = 30`, `|z| in {3.0, 3.5}`.
  - **Block C (`R2-17..R2-20`)**: Causal 60-day beta smoothing (`R2-17`, `R2-18`), causal `high_corr` regime (`|corr|` above trailing 60-day median, `R2-19`), and causal `leader_confirmed` filter (`sign(beta * r_X) == sign(g)`, `R2-20`).
- **Causal self-check on the pick (`R2-03`)**: Both future-corruption (`9e7` from `(d, k)` onward) and panel-truncation checks at three interior cut points pass (`corruption_passed: true`, `truncation_passed: true`, `all_passed: true`, tolerance `1e-12`).
- **Multiple testing across the 20 declared variants**: `R2-03` has one-sided development `p = 0.0159`, Holm-adjusted `p = 0.318`, and Bailey–Lopez de Prado Deflated Sharpe `0.763` (cross-sectional daily SR variance `2.03e-4`).

### Round 2 Pick (`R2-03`: `6J -> ZF`, `L = 15`, `h = 15`, `|z| >= 4.0`, 20d Beta, USD 3k DV01)

| Series / Cost Basis | Window | Days | Trades | Trades/Day | Mean/Tr (bp) | Hit Rate | Daily Net (bp) | USD/Day (3k) | NW t | Annual Sharpe |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Desk Cost (Decision)** | Dev (2010–18) | 2,142 | 1,304 | 0.61 | +0.0603 | 47.9% | **+0.0367** | **+110** | **+2.15** | **+0.68** |
| **Desk Cost (Decision)** | Val (2019–22) | 1,001 | 431 | 0.43 | −0.0630 | 46.6% | **−0.0271** | **−81** | **−0.72** | **−0.37** |
| One-Tick Stress (1 tick + $2.50) | Dev (2010–18) | 2,142 | 1,304 | 0.61 | — | — | **−0.0668** | **−200** | −3.34 | — |
| One-Tick Stress (1 tick + $2.50) | Val (2019–22) | 1,001 | 431 | 0.43 | — | — | **−0.1014** | **−304** | −2.52 | — |
| Gross (zero cost) | Dev (2010–18) | 2,142 | 1,304 | 0.61 | +0.0999 | 47.9% | +0.0608 | +182 | +3.56 | — |
| Gross (zero cost) | Val (2019–22) | 1,001 | 431 | 0.43 | −0.0234 | 46.6% | −0.0101 | −30 | −0.27 | — |
| 1-Min-Later Entry (shifted 15m hold) | Dev (2010–18) | 2,142 | 1,154 | 0.54 | +0.0572 | 50.2% | +0.0308 | +92 | +2.01 | +0.66 |
| 1-Min-Later Entry (shifted 15m hold) | Val (2019–22) | 1,001 | 425 | 0.42 | −0.0818 | 47.3% | −0.0347 | −104 | −1.13 | −0.57 |
| 1-Min-Later Entry (same exit clock) | Dev (2010–18) | 2,142 | 1,301 | 0.61 | +0.0342 | 49.1% | +0.0208 | +62 | +1.25 | +0.41 |
| 1-Min-Later Entry (same exit clock) | Val (2019–22) | 1,001 | 431 | 0.43 | −0.0795 | 47.6% | −0.0342 | −103 | −0.99 | −0.51 |
| Exact-Minute Marks (Desk, C3) | Dev (2010–18) | 2,142 | 1,304 | 0.61 | +0.0698 | 48.8% | +0.0425 | +128 | +2.47 | +0.79 |
| Exact-Minute Marks (Desk, C3) | Val (2019–22) | 1,001 | 431 | 0.43 | −0.0486 | 48.5% | −0.0209 | −63 | −0.56 | −0.28 |
| `beta = 0` Twin (`-r_ZF`, Desk) | Dev (2010–18) | 2,142 | 847 | 0.40 | +0.0917 | 53.1% | +0.0363 | +109 | +1.97 | +0.65 |
| `beta = 0` Twin (`-r_ZF`, Desk) | Val (2019–22) | 1,001 | 464 | 0.46 | +0.0126 | 47.6% | +0.0059 | +18 | +0.14 | +0.08 |
| Leader-Only (`beta * r_6J`, Desk) | Dev (2010–18) | 2,142 | 2,516 | 1.17 | −0.0486 | 43.0% | −0.0570 | −171 | −3.07 | −1.01 |
| Leader-Only (`beta * r_6J`, Desk) | Val (2019–22) | 1,001 | 656 | 0.66 | −0.1134 | 41.2% | −0.0743 | −223 | −2.03 | −1.09 |

- **Holdout gate**: **FAILS** (`passes_gate: false`). Development desk-net NW t is `+2.15` (required `>= 2.5`) and validation desk-net daily P&L is `−0.0271 bp/day` (required `> 0`).
- **Concentration lines (`R2-03` Desk Cost)**:
  - *Development*: median day `0.0000 bp`, 5% winsorised mean `+0.0395 bp/day`, largest `|day|` `2011-08-09` (`−8.594 bp`, mean without it `+0.0407 bp/day`), top-20 leave-one-out NW t range **`[+1.97, +2.38]`** (never reaches 2.5 even after dropping the worst day).
  - *Validation*: median day `0.0000 bp`, 5% winsorised mean `−0.0024 bp/day`, largest `|day|` `2021-02-25` (`−14.368 bp`, mean without it `−0.0128 bp/day`), top-20 LOO NW t range **`[−0.93, −0.35]`**.
- **Mechanism check (`beta = 0` contrast & latency)**: Paired daily net difference `R2-03 − beta0` is **+0.0004 bp/day (NW t = +0.03, p = 0.98)** in development and **−0.0330 bp/day (NW t = −0.97, p = 0.33)** in validation; the leader-only signal (`beta * r_6J`) earns **−0.0105 bp/day gross (t = −0.57)** in dev and **−0.0483 bp/day gross (t = −1.34)** in val. Delaying entry by 1 minute with the same exit clock drops development daily net by 43% (from `+0.0367` to `+0.0208 bp/day`, t = `+1.25`), and shifting the 15-minute hold by 1 minute cuts dev to `+0.0308 bp/day` (t = `+2.01`) and worsens val to `−0.0347 bp/day` (t = `−1.13`). Multi-size desk views are stored privately in `desk_view_private.json`.

### Round 2 Pick (`R2-03`) by Calendar Year

| Year | Days | Trades/Day | Daily Gross (bp) | Daily Net (bp) | NW t (Net) | Annual Sharpe | Mean `beta` (bp/pbps) | `% beta > 0` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 2010 | 143 | 0.79 | +0.0945 | +0.0631 | +0.73 | +0.91 | +0.0493 | 100.0% |
| 2011 | 251 | 0.57 | +0.1252 | +0.1027 | +1.56 | +1.49 | +0.0422 | 89.6% |
| 2012 | 249 | 0.74 | +0.0025 | −0.0268 | −0.61 | −0.56 | +0.0233 | 94.4% |
| 2013 | 250 | 0.92 | +0.0240 | −0.0125 | −0.21 | −0.20 | +0.0276 | 100.0% |
| 2014 | 249 | 0.94 | +0.0248 | −0.0126 | −0.24 | −0.23 | +0.0650 | 100.0% |
| 2015 | 250 | 0.67 | +0.1040 | +0.0775 | +1.70 | +1.60 | +0.0602 | 100.0% |
| 2016 | 251 | 0.32 | +0.1040 | +0.0912 | +2.15 | +1.96 | +0.0516 | 100.0% |
| 2017 | 250 | 0.27 | +0.0380 | +0.0274 | +0.77 | +0.73 | +0.0579 | 100.0% |
| 2018 | 249 | 0.34 | +0.0440 | +0.0305 | +0.69 | +0.62 | +0.0565 | 100.0% |
| 2019 | 250 | 0.33 | −0.0652 | −0.0784 | −1.40 | −1.56 | +0.1001 | 100.0% |
| 2020 | 250 | 0.41 | −0.0817 | −0.0979 | −1.41 | −1.48 | +0.0364 | 99.2% |
| 2021 | 251 | 0.43 | −0.0518 | −0.0690 | −1.11 | −0.99 | +0.0716 | 100.0% |
| 2022 | 250 | 0.55 | +0.1587 | +0.1370 | +1.35 | +1.37 | +0.1074 | 100.0% |

Even though `6J–ZF` 15-minute `beta` remained stably positive (99–100% of days throughout 2019–2022), `R2-03` lost money both gross and net across three consecutive validation years (2019–2021), with only high-volatility 2022 positive.

### All 20 Pre-Declared Round 2 Variants (Development Only, USD 3k DV01 per Order)

| ID | Leader -> Target | L, h, `|z|` | Beta / Filter | Dev Tr/d | Dev Gross/Tr (bp) | Dev Net/Tr (bp) | Dev Daily Net (bp) | USD/Day (3k) | Dev NW t | Dev Sharpe | Stress Daily (bp) | Holm p |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **R2-03 (Pick)** | `6J -> ZF` | 15, 15, 4.0 | 20d / all | 0.61 | +0.0999 | +0.0603 | **+0.0367** | **+110** | **+2.15** | +0.68 | −0.0668 | 0.32 |
| R2-10 | `GC -> ZN` | 15, 30, 3.5 | 20d / all | 0.48 | +0.1635 | +0.1092 | +0.0527 | +158 | +2.07 | +0.67 | −0.0308 | 0.36 |
| R2-16 | `ALL6_OLS6 -> UB` | 30, 30, 3.5 | 20d / all | 0.42 | +0.1464 | +0.0989 | +0.0413 | +124 | +1.95 | +0.68 | +0.0111 | 0.47 |
| R2-07 | `6J -> UB` | 30, 30, 3.5 | 20d / all | 0.45 | +0.1216 | +0.0741 | +0.0337 | +101 | +1.68 | +0.60 | +0.0009 | 0.79 |
| R2-17 | `6J -> ZF` | 15, 30, 3.0 | 60d / all | 0.98 | +0.0854 | +0.0457 | +0.0447 | +134 | +1.57 | +0.54 | −0.1219 | 0.94 |
| R2-01 | `6J -> ZF` | 15, 15, 3.0 | 20d / all | 1.28 | +0.0647 | +0.0250 | +0.0320 | +96 | +1.29 | +0.46 | −0.1858 | 1.00 |
| R2-02 | `6J -> ZF` | 15, 15, 3.5 | 20d / all | 0.86 | +0.0675 | +0.0279 | +0.0239 | +72 | +1.27 | +0.41 | −0.1217 | 1.00 |
| R2-08 | `GC -> ZF` | 15, 30, 3.0 | 20d / all | 0.82 | +0.0811 | +0.0415 | +0.0341 | +102 | +1.25 | +0.42 | −0.1063 | 1.00 |
| R2-09 | `GC -> UB` | 15, 30, 3.0 | 20d / all | 0.81 | +0.0889 | +0.0414 | +0.0335 | +100 | +1.19 | +0.43 | −0.0235 | 1.00 |
| R2-15 | `ALL6_OLS6 -> ZF` | 15, 30, 3.5 | 20d / all | 0.61 | +0.0757 | +0.0360 | +0.0220 | +66 | +0.89 | +0.30 | −0.0819 | 1.00 |
| R2-12 | `6E -> UB` | 30, 30, 3.0 | 20d / all | 0.58 | +0.0793 | +0.0317 | +0.0186 | +56 | +0.88 | +0.29 | −0.0227 | 1.00 |
| R2-13 | `FX_GC_OLS3 -> ZF` | 15, 30, 3.0 | 20d / all | 0.99 | +0.0632 | +0.0235 | +0.0234 | +70 | +0.81 | +0.29 | −0.1459 | 1.00 |
| R2-11 | `6E -> ZF` | 15, 30, 3.0 | 20d / all | 0.88 | +0.0627 | +0.0230 | +0.0203 | +61 | +0.76 | +0.26 | −0.1300 | 1.00 |
| R2-04 | `6J -> ZF` | 15, 30, 3.0 | 20d / all | 0.98 | +0.0619 | +0.0223 | +0.0218 | +66 | +0.74 | +0.26 | −0.1451 | 1.00 |
| R2-06 | `6J -> UB` | 15, 30, 3.0 | 20d / all | 0.94 | +0.0637 | +0.0161 | +0.0152 | +45 | +0.56 | +0.19 | −0.0518 | 1.00 |
| R2-05 | `6J -> ZF` | 30, 30, 3.0 | 20d / all | 0.80 | +0.0548 | +0.0151 | +0.0121 | +36 | +0.47 | +0.16 | −0.1238 | 1.00 |
| R2-20 | `FX_GC_OLS3 -> ZF` | 15, 30, 3.0 | 20d / leader_conf | 0.67 | +0.0516 | +0.0119 | +0.0080 | +24 | +0.34 | +0.12 | −0.1062 | 1.00 |
| R2-14 | `FX_GC_OLS3 -> UB` | 15, 30, 3.0 | 20d / all | 0.96 | +0.0557 | +0.0082 | +0.0078 | +24 | +0.30 | +0.10 | −0.0606 | 1.00 |
| R2-18 | `6J -> UB` | 15, 30, 3.5 | 60d / all | 0.57 | +0.0528 | +0.0053 | +0.0030 | +9 | +0.15 | +0.05 | −0.0377 | 1.00 |
| R2-19 | `6J -> ZF` | 15, 30, 3.0 | 20d / high_corr | 0.51 | +0.0254 | −0.0143 | −0.0073 | −22 | −0.39 | −0.14 | −0.0939 | 1.00 |

Notice the structural confirmation inside Block C: isolating genuine cross-asset linkage (`R2-19`, `high_corr`) flips development P&L negative (`−0.0073 bp/day`, `t = −0.39`), and requiring the cross-asset leaders to actually move in the trade direction (`R2-20`, `leader_confirmed`) cuts `R2-13`'s development t more than in half (`+0.81` to `+0.34`). Multi-leader OLS composites (`FX_GC_OLS3`, `ALL6_OLS6`) and 60-day beta smoothing likewise cap below `NW t = 1.95` and Sharpe `0.68`. **Conclusion**: XA-1 cannot reach the holdout gate, let alone the desk's Sharpe 2–3 bar, after realistic execution costs on 1-minute bars. **Final recommendation: reject XA-1 and do not spend the holdout.**

---

## Round 1 Summary

**Verdict: `reject`.** Both kill criteria fire decisively on H1 (`ES -> ZN`, L = 5, h = 5, `|z| >= 2.0`): net daily P&L at the desk cost (USD 3k DV01 per order) is **−0.239 bp/day (−USD 717/day, NW t = −6.43, Sharpe −2.28)** in development and **−0.380 bp/day (−USD 1,140/day, NW t = −5.75, Sharpe −2.93)** in validation. Gross per-trade returns are positive in development (+0.025 bp, t = +5.51), but the `beta = 0` contrast proves **over 90% of that gross edge is ZN's own 5-minute mean reversion**, not ES leading ZN; the leader-only signal (`beta * r_ES`) earns −0.001 bp/trade gross in development and −0.013 bp/trade in validation. Across the 324-cell pre-registered family, **0 cells are positive in both development and validation** at the desk cost. An extensive development-only exploratory search (1,584 variants in `study.py`; 10,865 cumulative variants including preliminary development probes) fails to reach the desk's Sharpe 2–3 / USD 3k/day bar and decays sharply on validation.

---

## (a) What Was Done and Every Deviation

We implemented [README.md](../README.md) directly from the XA-1 study extract (`ustalpha.studies.xa1`) and public calendars (`configs/calendars/`, `configs/events/`), with holdout sessions (`>= 2023-01-01`) physically absent:

- **Sample & contract selection**: 3,143 regular sessions trading to at least `14:59` New York on their own date — **2,142 development days** (`2010-06-08..2018-12-31`) and **1,001 validation days** (`2019-01-02..2022-12-30`). On the rates side (`ZT, ZF, ZN, TN, ZB, UB`), each day uses the front contract from `rolls.parquet` or switches causally to the second contract on and after the front's first notice day (`TN` restricted to `>= 2016-01-12` in exploratory work). Cross-asset leaders (`ES, NQ, CL, GC, 6E, 6J`) come from `xbars_1m` (previous day's most traded outright). Fixed durations: ZT 1.9, ZF 4.1, ZN 6.3, TN 8.4, ZB 13.5, UB 18.5.
- **Signals & execution**: Dense `07:00–15:59` New York 1-minute grids (`ts` converted explicitly from UTC). At decision clock `k` (`08:35..14:55`, skipping `13:59–14:30` on scheduled FOMC statement days per convention C2), returns use only bars ending by minute `k - 1` (`r_X,L` in price bps `_pbps`, `r_target,L` in yield bp `_bp` per unit long). Rolling `beta` is OLS with intercept on non-overlapping `L`-minute decision clocks over the previous 20 trading days (minimum 10 active days); `g = beta * r_X,L - r_target,L`; `z = g / sd(g)` over decision clocks of the previous 20 trading days (minimum 10 active days). Entry is at the open of minute `k`, exit at the open of minute `k + h` (else last close before `k + h`), one position at a time, never splicing contracts inside a trade.
- **Costs & conventions**: Decision statistics use the desk all-in cost at USD 3k DV01 per order (`ustalpha.eval.desk_cost.load`); stress adds one dynamic contract tick (from `instruments.parquet`, handling ZT's 2019 tick change) plus USD 2.50 per contract round trip. Exact-minute marks (`close[k-1]` to `close[k+h-1]`) are reported as a sensitivity (C3). Holm step-down uses one-sided p-values for strategy cells and two-sided p-values for contrasts; deflated Sharpe follows Bailey and Lopez de Prado (2014) with the cross-sectional variance of trial daily Sharpes and the full variant count (C4).
- **Causal self-check**: `causal_selfcheck()` in `study.py` corrupts every rates and leader bar from `(d, k)` onward (remaining bars on day `d` and all subsequent days) and also truncates the panel at `(d, k)` across three interior cut points for both H1 and the exploratory best. All four checks pass (`all_passed: true`, tolerance `1e-12`).
- **Micro-specification choices / deviations from literal phrasing**: None substantive. Three boundary details were pinned down and tested in `h1.sensitivities`:
  1. FOMC exclusion skips `13:59–14:30` inclusive (`k = 419..450`) on **scheduled** FOMC dates (C2), and those skipped clocks are also excluded from the trailing 20-day `beta` and `sd(g)` decision-clock pools so 14:00 FOMC jumps do not distort subsequent 20-day scaling. Leaving `14:30` open and keeping FOMC jumps inside the trailing pools (`fomc_450_unmasked_trailing`) shifts H1 dev daily net from −0.239 to −0.218 bp/day (t = −5.90) and val from −0.380 to −0.373 bp/day (t = −5.63).
  2. Trades with a missing entry open bar (`open[d, k]` NaN) are masked before `simulate_one_at_a_time` so a non-executed bar cannot block clocks `k+1..k+h-1`.
  3. Trailing 20-day windows roll continuously across the contiguous `2018-12-31 -> 2019-01-02` boundary (no holdout gap sits between development and validation); restarting the 20-day window on `2019-01-02` (`restart_validation_window`) changes validation daily net from −0.380 to −0.385 bp/day (t = −5.85). Using current-day `beta[i]` residuals for `sd(g)` (`current_beta_residual_sd`) gives −0.242 bp/day dev (t = −6.50) and −0.399 bp/day val (t = −6.13).

---

## (b) Primary Results (H1) and Kill Verdicts

### H1 (`ES -> ZN`, L = 5, h = 5, `|z| >= 2.0`, position `sign(g)`, USD 3k DV01 per order)

| Series / Cost Basis | Window | Days | Trades | Trades/Day | Mean/Trade (bp) | Hit Rate | Daily Net (bp) | USD/Day (3k) | NW t | Annual Sharpe |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **H1 Desk Cost (Decision)** | Dev (2010–18) | 2,142 | 17,176 | 8.02 | −0.0298 | 43.5% | **−0.2390** | **−717** | **−6.43** | **−2.28** |
| **H1 Desk Cost (Decision)** | Val (2019–22) | 1,001 | 8,759 | 8.75 | −0.0434 | 43.1% | **−0.3801** | **−1,140** | **−5.75** | **−2.93** |
| H1 Stress (1 tick + $2.50) | Dev (2010–18) | 2,142 | 17,176 | 8.02 | −0.2030 | 27.1% | −1.6278 | −4,883 | −27.97 | −12.09 |
| H1 Stress (1 tick + $2.50) | Val (2019–22) | 1,001 | 8,759 | 8.75 | −0.2128 | 26.9% | −1.8618 | −5,586 | −17.86 | −11.42 |
| H1 Gross (zero cost) | Dev (2010–18) | 2,142 | 17,176 | 8.02 | +0.0245 | 43.5% | +0.1967 | +590 | +5.51 | +1.91 |
| H1 Gross (zero cost) | Val (2019–22) | 1,001 | 8,759 | 8.75 | +0.0109 | 43.1% | +0.0954 | +286 | +1.50 | +0.75 |
| H1 Exact-Minute Marks (Desk, C3) | Dev (2010–18) | 2,142 | 17,176 | 8.02 | +0.0080 | 47.7% | +0.0642 | +193 | +1.82 | +0.62 |
| H1 Exact-Minute Marks (Desk, C3) | Val (2019–22) | 1,001 | 8,759 | 8.75 | −0.0066 | 47.1% | −0.0580 | −174 | −0.89 | −0.44 |
| H1 Exact-Minute Marks (Gross) | Dev (2010–18) | 2,142 | 17,176 | 8.02 | +0.0623 | 47.7% | +0.4999 | +1,500 | +13.97 | +4.85 |
| H1 Exact-Minute Marks (Gross) | Val (2019–22) | 1,001 | 8,759 | 8.75 | +0.0477 | 47.1% | +0.4175 | +1,253 | +6.32 | +3.18 |

- **Concentration (H1 Desk Cost)**:
  - *Development*: median day −0.074 bp, 5% winsorised mean −0.231 bp, largest `|day|` `2014-10-15` (−11.594 bp, mean without it −0.234 bp), top-20 leave-one-out NW t range **[−6.68, −6.19]**. (Gross dev: median +0.186 bp, winsorised mean +0.191 bp, largest `|day|` `2011-08-11` +12.654 bp, LOO t [+5.41, +5.66].)
  - *Validation*: median day −0.141 bp, 5% winsorised mean −0.360 bp, largest `|day|` `2022-06-24` (+17.484 bp, mean without it −0.398 bp), top-20 LOO NW t range **[−6.14, −5.47]**.
- **Microstructure latency decay (C3)**: Exact-minute marks (`close[k-1]` to `close[k+4]`) inflate gross and net returns by **+0.038 bp/trade in development** and **+0.037 bp/trade in validation** (turning dev net from −0.030 bp to +0.008 bp). That phantom edge is the untradable bid-ask bounce and sub-second catch-up between the closing print of minute `k - 1` (which forms `r_ZN,5`) and the opening print of minute `k`. Enforcing causal entry at `open[k]` eliminates it immediately.

### Decomposition: `beta = 0` Contrast and Leader-Only Diagnostic

| Rule (ZN, L=5, h=5, `|z|>=2`) | Window | Trades | Gross/Tr (bp) | Net/Tr (bp) | Daily Gross (bp, NW t) | Daily Net (bp, NW t) |
|---|---|---:|---:|---:|---:|---:|
| H1 Gap (`beta * r_ES - r_ZN`) | Dev | 17,176 | +0.0245 | −0.0298 | +0.1967 (+5.51) | −0.2390 (−6.43) |
| `beta = 0` Contrast (`-r_ZN`) | Dev | 17,142 | +0.0227 | −0.0316 | +0.1816 (+5.10) | −0.2532 (−6.89) |
| Leader-Only (`beta * r_ES`) | Dev | 21,296 | **−0.0011** | −0.0555 | **−0.0110 (−0.35)** | −0.5513 (−13.82) |
| H1 Gap (`beta * r_ES - r_ZN`) | Val | 8,759 | +0.0109 | −0.0434 | +0.0954 (+1.50) | −0.3801 (−5.75) |
| `beta = 0` Contrast (`-r_ZN`) | Val | 8,953 | +0.0112 | −0.0431 | +0.1006 (+1.57) | −0.3855 (−5.94) |
| Leader-Only (`beta * r_ES`) | Val | 9,991 | **−0.0130** | −0.0674 | **−0.1300 (−2.22)** | −0.6724 (−9.12) |

- **Paired daily contrast (`H1 - beta0`)**: in development, daily net difference is **+0.0142 bp/day (NW t = +0.57, two-sided p = 0.57)** and gross difference is +0.0151 bp/day (t = +0.60, p = 0.55). In validation, net difference is **+0.0054 bp/day (t = +0.13, p = 0.89)** and gross difference is **−0.0051 bp/day (t = −0.13, p = 0.90)**.
- **Conclusion from the contrast**: ES adds **zero statistically distinguishable edge** beyond ZN's own 5-minute reversal. In fact, trading ES's implied move alone (`beta * r_ES`) has negative gross return in both windows (significantly negative in validation, t = −2.22).

### H1 by Calendar Year and Rolling Stock-Bond Beta

| Year | Days | Trades/Day | Daily Gross (bp) | Daily Net (bp) | NW t (Net) | Annual Sharpe | Mean `beta` (bp/pbps) | `% beta > 0` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 2010 | 143 | 7.83 | +0.452 | +0.027 | +0.20 | +0.24 | −0.0249 | 0.0% |
| 2011 | 251 | 7.66 | +0.318 | −0.099 | −0.72 | −0.69 | −0.0294 | 0.4% |
| 2012 | 249 | 8.02 | +0.199 | −0.237 | −2.44 | −2.49 | −0.0277 | 0.0% |
| 2013 | 250 | 8.01 | +0.237 | −0.198 | −1.81 | −1.88 | −0.0127 | 32.8% |
| 2014 | 249 | 7.21 | +0.212 | −0.180 | −1.76 | −1.77 | −0.0238 | 0.0% |
| 2015 | 250 | 7.62 | +0.069 | −0.345 | −3.05 | −3.04 | −0.0157 | 12.0% |
| 2016 | 251 | 8.20 | −0.133 | −0.579 | −5.11 | −5.67 | −0.0186 | 9.2% |
| 2017 | 250 | 8.26 | +0.358 | −0.091 | −1.29 | −1.15 | −0.0266 | 0.0% |
| 2018 | 249 | 9.29 | +0.169 | −0.335 | −4.08 | −4.30 | −0.0155 | 0.0% |
| 2019 | 250 | 8.00 | +0.147 | −0.288 | −2.70 | −2.90 | −0.0244 | 4.4% |
| 2020 | 250 | 9.02 | +0.175 | −0.316 | −3.21 | −2.70 | −0.0124 | 0.0% |
| 2021 | 251 | 9.00 | +0.229 | −0.260 | −2.66 | −2.67 | −0.0021 | 35.9% |
| 2022 | 250 | 8.98 | −0.170 | −0.658 | −3.35 | −3.55 | **+0.0112** | **66.4%** |

H1 net is negative in **12 of 13 calendar years** (flat +0.027 bp/day only in partial year 2010), and even gross turns negative in 2022 (−0.170 bp/day) when the stock-bond correlation flips strongly positive.

### Kill Criteria Verdicts (Desk Cost, USD 3k DV01 per Order)

1. **Kill criterion 1 (Development: daily net ≤ 0 or NW t < 2.0)**: **FIRES** (−0.239 bp/day, NW t = −6.43).
2. **Kill criterion 2 (Validation: daily net ≤ 0)**: **FIRES** (−0.380 bp/day, NW t = −5.75).
3. **Kill criterion 3 (Holdout)**: **Not run** (holdout absent; criteria 1–2 failed). **Final decision: `reject`.**

![XA-1 diagnostics: rolling stock-bond beta, H1 decomposition, and exploratory out-of-sample decay](xa1_diagnostics.png)

---

## (c) Comparison with the Evidence

- **Dobrev and Schaumburg (Fed IFDP, 2015 and later, cited in pre-registration)**: found that S&P 500 E-mini futures lead cash Treasuries on millisecond timescales across Chicago–New Jersey with little lag beyond. Our results match that directly at 1-minute to 15-minute resolution: in a bias-free development regression (`L = 1, h = 1`), ES catch-up into ZN and ZT is statistically detectable (+0.0013 bp/trade, t = +3.7 on ZN; +0.0019 bp/trade, t = +5.8 on ZT) but orders of magnitude below execution cost, and by `L = 5, h = 5` the ES leader-only catch-up is −0.001 bp/trade (zero). Furthermore, the +0.038 bp/trade gap between exact-minute marks and next-minute-open fills confirms that whatever immediate adjustment occurs happens inside the first trade after the bar closes.
- **Post-2021 stock-bond correlation sign flip** (noted in pre-registration, citing an unverified Hu, Jin and Pan 2025 reference): strongly confirmed in our 5-minute rolling `beta` series (Panel A). Mean `beta` stayed negative every year from 2010 to 2020 (only 6.3% positive days across development, peaking briefly during the 2013 taper tantrum at 32.8%), moved to −0.0021 in 2021 (35.9% positive days), and flipped to **+0.0112 in 2022 (66.4% positive days)**. Crucially, adapting `beta` causally did **not** save H1 in 2022: H1 posted its worst year in 2022 (−0.658 bp/day net, −0.170 bp/day gross).
- **Pre-registration expectations & earlier repo studies (`OFI-1`, `CRV-1`)**: The pre-registration anticipated that minute-level lead-lag would be largely gone and that `g` would partly measure own-return overshoot. Both predictions were exact. Just as in `OFI-1` and `CRV-1`, short-horizon Treasury futures own-return mean reversion is statistically real before costs (`beta = 0` gross t = +5.10 in development) but decays in 2019–2022 (gross t = +1.57) and is far too small to pay aggressive execution costs at 5-minute frequency.
- **Kurov, Sancetta, Strasser and Wolfe (2019, cited in pre-registration)**: our 08:30 BLS release-day conditioner tests whether H1 differs on macro release days; H1 trades on release days are indistinguishable from non-release days (t = +0.53, p = 0.60).

---

## (d) Secondary Family, Conditioners, Placebo, and Desk View

### Pre-Registered 324-Cell Family (`6 leaders × 3 targets × 3 L × 3 h × 2 |z|`)

- **Overall survival**: At the desk cost, **6 / 324** cells have positive daily net in development, **1 / 324** in validation (`6E -> ZF, L=5, h=15, |z|=2.5`: dev −0.0339 bp/day, t = −1.02; val +0.0381 bp/day, t = +0.51), and **0 / 324 cells are positive in BOTH development and validation**. Before costs, 319 / 324 cells are positive gross in development and 249 / 324 in both windows, reflecting universal short-horizon own-return mean reversion embedded in `-r_target`.
- **Top 5 development cells (all `L = 15, h = 15, |z| = 2.5`)**:

| Leader -> Target | L, h, `|z|` | Dev Tr/d | Dev Gross/Tr (bp) | Dev Net/Tr (bp) | Dev Daily Net (bp) | Dev NW t (SR) | Holm p (324 / 330) | Val Daily Net (bp) | Val NW t |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `6J -> ZF` (best) | 15, 15, 2.5 | 2.12 | +0.0559 | +0.0163 | +0.0345 | +1.13 (+0.41) | 1.00 / 1.00 | −0.0777 | −1.39 |
| `GC -> ZN` | 15, 15, 2.5 | 1.82 | +0.0636 | +0.0093 | +0.0169 | +0.57 (+0.20) | 1.00 / 1.00 | −0.0522 | −1.03 |
| `6E -> ZF` | 15, 15, 2.5 | 1.87 | +0.0435 | +0.0038 | +0.0071 | +0.26 (+0.08) | 1.00 / 1.00 | −0.1149 | −1.98 |
| `6E -> ZN` | 15, 15, 2.5 | 1.94 | +0.0577 | +0.0033 | +0.0065 | +0.22 (+0.07) | 1.00 / 1.00 | −0.1243 | −2.55 |
| `GC -> ZF` | 15, 15, 2.5 | 1.74 | +0.0428 | +0.0031 | +0.0054 | +0.19 (+0.07) | 1.00 / 1.00 | −0.0120 | −0.22 |

- **Multiple testing on the 324-cell family**: Every cell has Holm-adjusted one-sided `p = 1.00` (both within the 324 strategy cells and across the 330/331 combined family with conditioners). Cross-sectional variance of the 324 development daily Sharpes is `0.0610` (`sd = 0.247` daily, reflecting high-frequency cells losing multiple Sharpes to costs), giving a Bailey–Lopez de Prado Deflated Sharpe of **0.00** (`1.8e-229`) for the best cell (`6J -> ZF`). Even on `6J -> ZF`, one-tick stress loses −0.327 bp/day (t = −9.38) in dev and −0.440 bp/day (t = −7.06) in val; concentration in dev is median 0.000 bp, winsorised mean +0.027 bp, largest `|day|` `2011-08-05` (+9.652 bp), LOO t [+1.00, +1.29]; its `beta = 0` twin earns −0.003 bp/day (t = −0.11) in dev and −0.097 bp/day (t = −1.68) in val.
- **Desk view**: Because **0 cells** are positive in both development and validation, the pre-registered positive-in-both desk view is **empty**. All multi-size desk views (for sizes other than the USD 3k DV01 decision size) are stored exclusively in `desk_view_private.json`.

### Conditioners on H1 (Development Trades, Two-Sided Welch Contrasts)

| Conditioner | Trades In | Mean In (bp) | Mean Out (bp) | Welch t | Two-Sided p | Holm p (7 / 331) |
|---|---:|---:|---:|---:|---:|---:|
| `beta_positive` (`beta > 0`) | 899 | −0.0067 | −0.0311 | +1.07 | 0.283 | 1.00 / 1.00 |
| `release_day` (08:30 BLS) | 4,805 | −0.0257 | −0.0314 | +0.53 | 0.599 | 1.00 / 1.00 |
| `fomc_day` (realized, C2) | 658 | −0.0566 | −0.0287 | −0.80 | 0.425 | 1.00 / 1.00 |
| `tod_0835_1030` | 8,525 | −0.0346 | −0.0251 | −1.04 | 0.301 | 1.00 / 1.00 |
| `tod_1030_1330` | 6,265 | −0.0263 | −0.0318 | +0.60 | 0.549 | 1.00 / 1.00 |
| `tod_1330_1455` | 2,386 | −0.0219 | −0.0311 | +0.66 | 0.512 | 1.00 / 1.00 |
| `high_leader_vol` (ES 20d > causal median) | 4,349 | −0.0334 | −0.0286 | −0.42 | 0.672 | 1.00 / 1.00 |

- Omnibus ANOVA across the three time-of-day buckets: `F = 0.58`, `p = 0.558`. Using the development-sample median for `high_leader_vol` gives `t = +1.07, p = 0.284`. In validation (where `beta > 0` rises to 2,170 trades), `beta > 0` trades are actually worse (−0.0619 vs −0.0374 bp/trade, `t = −1.16, p = 0.246`). **No conditioner identifies a profitable regime for H1.**

### Placebo Tests

- **Literal leader-shifted placebo** (`g_plc = beta * r_ES(random 1–20 days back) - r_ZN`, seed 7):
  - Development: net −0.0346 bp/trade, daily net **−0.2885 bp/day (t = −7.89)**, gross **+0.0198 bp/trade (+0.1651 bp/day, t = +4.69)**.
  - Validation: net −0.0448 bp/trade, daily net **−0.3989 bp/day (t = −6.22)**, gross +0.0096 bp/trade (+0.0853 bp/day, t = +1.34).
  - Why does the leader-shifted placebo still earn +0.0198 bp/trade gross? Because `-r_ZN` remains inside `g_plc`! Adding an unrelated random day's `beta * r_ES` merely injects noise into the `-r_ZN` reversal signal (explaining why `H1 - placebo` is slightly positive in dev: +0.0495 bp/day, t = +1.66, p = 0.097; 20-seed mean diff t = +1.69, range [0.80, 2.53]; validation +0.0188 bp/day, t = +0.37, p = 0.71).
- **Full-gap shifted placebo** (`g` of random 1–20 days back): gross +0.0015 bp/trade (t = +0.45) in dev and −0.0003 bp/trade (t = −0.06) in val; net −0.4258 bp/day (t = −14.88) in dev and −0.4535 bp/day (t = −10.48) in val — pure cost burn with zero gross edge, confirming the backtest engine has no directional bias.

---

## (e) Data Problems and Hygiene Audit

All anomalies below were verified directly from the extract (`results.json["data_audit"]`):

1. **Session exclusions & vendor gaps**: Of 3,237 sessions in `sessions.parquet`, 94 are non-regular or end before `14:59` (holiday early closes), leaving 3,143 trading days. `2014-10-03` (known Databento vendor gap) and `2010-06-07` are absent from `sessions.parquet`. Sixteen trading days in the sample are marked `degraded` in `dataset_condition.parquet` (`2014-06-11..13`, `2014-09-22..25`, `2017-11-13`, `2019-01-15`, `2019-02-22`, `2019-03-13`, `2019-03-26`, `2020-02-27..28`, `2020-05-05`, `2020-07-01`).
2. **Missing cross-asset days**: `ES, NQ, 6E, 6J` are completely absent on 6 trading days: five `degraded` days (`2014-06-12..13`, `2014-09-23..25`) plus `2014-12-31`. `CL` is missing on 4 degraded days (`2014-06-13`, `2014-09-23..25`). `GC` is missing on 6 days (`2012-09-12`, the 4 degraded days, and `2014-12-31`).
3. **Expired IMM contract carry-forward on `2014-06-16` (`6E`, `6J`)**: Because `2014-06-12` and `2014-06-13` are missing in `xbars_1m`, the extract's `lag(top_symbol)` carried the June contracts (`6EM4`, `6JM4`) from `2014-06-11` onto Monday `2014-06-16` (their IMM expiry day), where trading ends at `10:15` (`6E`, 70 core bars) and `09:57` (`6J`, 26 core bars).
4. **Equity early closes / halts & degraded low-coverage days**: `ES` and `NQ` stopped at `09:14` on `2012-10-30` (Hurricane Sandy equity closure; 45 core bars) and at `13:14` on six July 3rd sessions (`2012..2014, 2017..2019`; 285–286 core bars) while Treasury futures traded past `14:59`. Forward-filling `ffclose` sets `r_ES = 0` after the halt/close. Similarly, `CL` and `GC` have only 30 core bars on `2020-02-28` and ~271–276 on `2020-02-27` (both `degraded`), and `6J` has 9 IMM roll-week sessions with 200–294 core bars.
5. **CL April 2020 negative-price check**: `CL` has **zero** non-positive bars in `xbars_1m`: on `2020-04-20` and `2020-04-21`, the extract's previous-day top-volume selector had already rolled into `CLM0` (positive prices throughout), avoiding `CLK0`'s negative print.
6. **Rates contract hygiene**: `bars_1m` has zero duplicate `(ts, instrument_id)` rows, zero non-positive prices, and zero missing trading days for `ZT, ZF, ZN, ZB, UB` (and zero post-`2016-01-12` missing days for `TN`, after excluding 11,333 pre-launch rows). First-notice switches to the second contract occur on 21–29 days per full-sample root (`9` for `TN`). `ZT` has 2 outright tick sizes (the January 2019 halving), handled dynamically from `instruments.parquet` for stress costs. `fomc_events.csv` has 100 scheduled and 6 unscheduled FOMC days in sample (all 6 unscheduled dates occur in 2019–2020 validation).
7. **Impact on H1**: None of these defects moves H1 materially. Excluding all 16 degraded days changes H1 daily net by +0.0002 bp/day in dev (−0.2388, t = −6.43) and +0.0019 bp/day in val (−0.3782, t = −5.70). Requiring a fresh non-stale ES bar in minute `k - 1` drops 8 dev trades and 11 val trades, moving daily net by +0.0014 bp/day in dev (−0.2376, t = −6.40) and +0.0027 bp/day in val (−0.3773, t = −5.74).

---

## (f) EXPLORATORY: How Far Can XA-1 Be Pushed?

> **EXPLORATORY DISCLOSURE**: Everything in this section is strictly exploratory. Every design choice and candidate selection used **development (2010–2018) only**; validation (2019–2022) was held untouched until final evaluation and never used to re-select.

### Variants Searched and Full Trial Count

Inside [study.py](study.py), we evaluated **1,584 exploratory variants** spanning every axis requested in the brief:
- **E1 (504 variants)**: Longer continuous horizons `(L, h) in {(15,15), (30,30), (30,60), (60,30)}` at `|z| >= 3.0`, all 6 single leaders plus a causal 20-day Ridge-OLS 6-leader composite (`MULTI_OLS6`, which explains **42.4% / 45.9% / 48.4%** of contemporaneous `ZN` 15m / 30m / 60m return variance on dev), across `ZT, ZF, ZN, ZB, UB` and equal-DV01 `BASKET4`, for `gap_catch`, `lead_follow`, and `lead_fade`.
- **E1b (48) & E1c (24)**: DV01-neutral curve targets (`2s10s`, `5s30s`) and post-2016 `TN`.
- **E2 (252 variants)**: Six causal regime/event/time-of-day filters (`beta_normal_sign`, `high_corr` above trailing 60-day median `|corr|`, `noFOMC`, `noBLS`, `tod_am`, `tod_mid`) plus linear signal-strength DV01 sizing (`1.5k..3.0k` scaling within fitted bounds) on `ZT, ZN, ZB`.
- **E3 (672) & E3b (84)**: Session-to-close horizons (`07:00 -> entry -> 15:00` at `08:35, 09:30, 11:00, 14:30`) across all 6 leaders plus standardized multi-leader composites (`RISKOFF`, `EQ_AVG`), targets `ZT, ZF, ZN, ZB, UB, ZF_ZN, BASKET4`, modes `lead_fade`, `lead_follow`, `gap_catch` (deliberately excluding `gap_fade` at `14:30` which merely rediscovers own-return `SEAS-1`), plus event/regime filters and linear sizing at `08:35`.
- **Full trial accounting**: `10` (H1 block) + `331` (pre-registered family + conditioners) + `1,584` (exploratory in `study.py`) = **1,925 variants in `study.py`**, plus **8,940** preliminary development-only screening variants run prior to fixing the final script grid = **10,865 cumulative variants evaluated**.

### Development-Selected Exploratory Bests and Honest Validation Confirmation

| Exploratory Best (Selected on Dev NW t) | Window | Trades (Tr/d) | Net/Tr (bp) | Daily Net (bp) | USD/Day (3k) | NW t | Annual SR | Stress Daily (NW t) | Own-Return Twin Daily (NW t) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **Best Overall (Leader-Only Session)**: `6J -> ZF`, `07:00–08:35 -> 15:00`, `lead_fade`, 60d beta | Dev | 2,033 (0.95) | +0.2426 | **+0.2302** | **+691** | **+3.28** | **+1.12** | +0.0683 (+0.97) | +0.1174 (+1.78) |
| **Best Overall (Leader-Only Session)** | **Val** | 978 (0.98) | **−0.1852** | **−0.1810** | **−543** | **−1.51** | **−0.72** | −0.3485 (−2.90) | +0.1653 (+1.23) |
| **Best Continuous Intraday**: `ES -> ZB`, L=30, h=60, `|z|>=2.5`, `gap_catch`, `high_corr` | Dev | 939 (0.44) | +0.1428 | **+0.0626** | **+188** | **+2.97** | **+0.98** | −0.0003 (−0.02) | +0.0519 (+2.45) |
| **Best Continuous Intraday** | **Val** | 504 (0.50) | +0.0749 | **+0.0377** | **+113** | **+0.76** | **+0.40** | −0.0285 (−0.56) | +0.0195 (+0.48) |
| **Best Continuous Leader-Only**: `ES -> ZB`, L=30, h=60, `|z|>=2.5`, `lead_fade`, `high_corr` | Dev | 1,482 (0.69) | +0.0504 | +0.0349 | +105 | +1.49 | +0.50 | −0.0658 (−2.58) | +0.0519 (+2.45) |
| **Best Continuous Leader-Only** | **Val** | 774 (0.77) | −0.0028 | −0.0022 | −7 | −0.05 | −0.02 | −0.1044 (−2.10) | +0.0195 (+0.48) |

Key diagnostics on the exploratory winners:

1. **Best overall (`6J -> ZF`, `08:35 -> 15:00`, `lead_fade`) completely fails validation**: In development it looked unusually clean — balanced long/short (1,043 long +0.362 bp t = +3.11; 990 short +0.117 bp t = +1.23), strong concentration (winsorised mean +0.197 bp, mean without `2011-08-09` +0.220 bp, LOO t [+3.14, +3.42]), and double its own-return twin (multi-size desk view in `desk_view_private.json`). Yet its Bailey–Lopez de Prado Deflated Sharpe was already **0.00002** over the 1,584-variant script grid (`~0.0` over all 10,865 variants) — and in validation it lost money in **every single year** (`2019: −0.244`, `2020: −0.130`, `2021: −0.188`, `2022: −0.162 bp/day`; winsorised mean −0.262 bp, LOO t [−1.79, −1.36]), even though the `6J–ZF` morning `beta` stayed positive 99.6–100% of days. Notably, fading `ZF`'s *own* morning move stayed positive in validation (+0.165 bp/day), showing that it was specifically the `6J` cross-asset rule that broke down post-2018.
2. **Best continuous intraday (`ES -> ZB`, L=30, h=60, `high_corr`, `gap_catch`) is mostly own-return reversal and fragile out of sample**: In development, **83%** of its daily net (+0.0519 of +0.0626 bp/day) is reproduced by the `beta = 0` twin (`-r_ZB` on the same `high_corr` days), DSR is **0.000001** (script grid), and it breaks even at 1-tick stress (−0.0003 bp/day). In validation, although headline daily net is positive (+0.0377 bp/day, t = +0.76, +USD 113/day at USD 3k DV01; multi-size desk view in `desk_view_private.json`), its **5% winsorised mean is negative (−0.0217 bp/day)** and removing a single COVID day (`2020-03-06`, +27.24 bp) collapses validation daily net to **+0.0105 bp/day (t = +0.26)**; two of four validation years are negative (`2020: −0.010`, `2021: −0.007`).
3. **Pure continuous leader-only signals (`lead_follow` / `lead_fade`) have zero edge**: Even the best continuous leader-only variant across the entire search reaches only dev t = +1.49 (SR 0.50) and falls to −0.002 bp/day (t = −0.05) in validation. Combining all 6 leaders via causal Ridge-OLS (`MULTI_OLS6`) raises contemporaneous 60-minute `R^2` to 0.484 on ZN, yet still yields no durable predictive alpha after costs. Neither signal-strength sizing, baskets, curves, nor regime/event filters lift any cross-asset rule remotely close to the desk's Sharpe 2–3 / USD 3k/day target.

### What Would Have to Change

As a standalone aggressive-execution strategy on 1-minute bars, **cross-asset lead-lag into Treasury futures is exhausted**:
1. **Latency & execution**: True ES/FX -> UST lead-lag lives on sub-second to millisecond timescales (and is visible here only as the untradable +0.038 bp/trade close-to-open bounce and the tiny +0.001–0.002 bp/trade `L = 1` residual on ZT/ZN). Monetizing it requires tick-level feeds (L2/L3 quotes), millisecond co-located execution, and passive/queue-aware order placement — not minute-bar aggressive entries.
2. **Role in the desk library**: Do not promote XA-1 to Book A or spend the holdout. If cross-asset features return later, test them strictly as **regime conditioners or risk-model inputs** (for example, tracking the sign and magnitude of the stock-bond beta or multi-asset risk-off vol) or on **slower multi-day macro/carry horizons**, rather than as standalone intraday lead-lag catch-up triggers.

---

## (g) Plain-Language Summary

We tested whether sharp 5-minute moves in S&P 500 futures (and five other major equity, oil, gold, and currency futures) leave US Treasury futures behind so that we can profitably buy or sell Treasuries as they catch up over the next several minutes. They do not. At the 1-minute bar level, Treasury prices have already absorbed cross-asset news by the time we can trade at the next minute's open; the small pre-cost profit on the main rule comes almost entirely from Treasury futures slightly bouncing back from their own moves, and paying execution costs 8 times a day turns that small bounce into a steady loss of about USD 717/day in 2010–2018 and USD 1,140/day in 2019–2022 at USD 3k DV01. None of the 324 pre-registered variations makes money in both periods after desk costs, and after an exhaustive search across alternative leaders, multi-asset combinations, longer horizons, baskets, curves, event filters, and sizing rules, the strongest in-sample candidate (fading morning Japanese yen moves in 5-year Treasury futures) reversed into a steady loss across every year of 2019–2022. This signal should be rejected and retired.
