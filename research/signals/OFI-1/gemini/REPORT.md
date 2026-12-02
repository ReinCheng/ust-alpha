# OFI-1 · Trade-flow imbalance in Treasury futures (Gemini, Round 2)

**Bottom line: H1 is rejected under C1–C5 (Kill 1 and Kill 2 both fire).** Applying C1 (blocking `13:59–14:55` on scheduled FOMC statement days) barely moves H1: ZN 5-minute continuation loses **−1.8937 bp/day (−USD 5,681/day, NW t −41.20, Sharpe −15.41)** in development and **−1.8041 bp/day (−USD 5,412/day, t −25.78, Sharpe −14.33)** in validation at the binding decision size (USD 3k DV01 per order), with **0 of 336** pre-registered family cells positive in development. For **OFI-1b** (tick-rule flow, 20 variants pre-declared in `results.json` before running, chosen strictly on development), the winner **`B13`** (`ZF` fade of `csvz5_broad` — 5-root 10-minute TOD-RMS-normalized signed volume clipped at ±6 with ≥4/5 sign agreement, `|z| ≥ 3.0`, `h = 10`, skipping scheduled FOMC `13:59–14:55` and daily `14:31–14:55`) earns **+0.0590 bp/day (+USD 177/day, NW t +4.83, Sharpe +1.66, 0.46 trades/day)** in development and **+0.0198 bp/day (+USD 59/day, NW t +0.92, Sharpe +0.46, 0.51 trades/day)** in validation — **passing the Amendment-1 gate** (`dev NW t ≥ 2.5` and `val daily net > 0`) with 75% (dev) and 108% (val) of gross edge in `1→10m`, yet failing 1-tick stress and losing on tick-rule flow in `2025–2026`. For **OFI-1F** (true aggressor flow, `2025-12..2026-11`, 20 pre-declared variants, every leg priced strictly at USD 3k DV01 per order), the fixed forward-holdout rule **`F14`** (`basket_ZF_ZB_UB` equal-DV01 fade of 5-root 5-minute true imbalance z-score `|cimb5_z| ≥ 2.5`, `h = 15`, same clock filter) earns **+0.0374 bp/day (+USD 112/day per 3k DV01, NW t +0.83, Sharpe +0.91, 2.43 trades/day)** in calibration (vs −0.0287 bp/day on same-day tick-rule flow), with 77% of gross edge in `1→15m` but negative 1-tick stress and `Holm p = 1.0`. **Plain statement on the desk's Sharpe 2–3 target:** neither OFI-1b nor OFI-1F can reach Sharpe 2–3 after aggressive desk crossing costs; aggressive-entry order-flow reversion on 1-minute bars is at best a small combinable sleeve or a passive-quoting/execution timing input.

Deliverables in `research/signals/OFI-1/gemini/`: [study.py](study.py) (recomputes every number and figure from the extract in ~44s; causal self-check passed across all 9 signals), [results.json](results.json) (public machine-readable ledger at USD 3k DV01 per order only), `desk_view_private.json` (private multi-size desk view per C5, kept out of the public repo), [fig1_microstructure_and_decay.png](fig1_microstructure_and_decay.png), [fig2_cumulative_pnl.png](fig2_cumulative_pnl.png).

---

## Round 2

### 1. Summary of changes from Round 1

1. **Conventions C1–C5 applied throughout (`study.py`, `results.json`, `REPORT.md`, figures)**:
   - **C1 (clocks)**: blocked new entries `13:59–14:55` NY on all scheduled FOMC statement days (`scheduled == 1` in `configs/calendars/fomc_events.csv`) across H1, H2, placebo, flow-beyond-price rules, the 336-cell pre-registered family, OFI-1b, and OFI-1F. Pre-settlement clocks `14:31–14:55` are retained on non-FOMC days for pre-registered H1/H2/family and explicitly skipped (`c1_nosettle`, vs `c1_only` control in `B02`) on OFI-1b and OFI-1F variants (stated per rule).
   - **C2 (bounce & delay)**: added one-minute-later entry (`delay_1m_hold_h`: enter `open[t+1]`, exit `open[t+1+h]`; plus `delay_1m_same_exit`: enter `open[t+1]`, exit `open[t+h]`) and the exact `0→1m` versus `1→h` gross per-trade split beside every H1, H2, OFI-1b, and OFI-1F headline.
   - **C3 (costs)**: every headline reports desk net at the binding decision size (**USD 3k DV01 per order on every leg**) alongside gross and the one-tick + USD 2.50/contract stress.
   - **C4 (multiple testing)**: Holm step-down (one-sided for strategy cells, two-sided for contrasts) and Bailey–López de Prado deflated Sharpe using the cross-sectional variance of daily trial Sharpes across both each 20-variant Round-2 family and the full cumulative trial count including Round 1 (`3,134`/`35,079` for OFI-1b; `3,154`/`35,099` for OFI-1F).
   - **C5 & binding DECISION SIZE**: stripped all multi-size desk views and fitted size-range references from `results.json`, `REPORT.md`, and Figure 2 (replaced Figure 2's right panel with the C2 `0→1m` vs `1→h` gross split). Multi-size P&L, Sharpe, and `max_pnl_size` are written exclusively to `desk_view_private.json`. Every public variant (including multi-leg baskets and Round-1 curve diagnostics) prices every leg order strictly at USD 3k DV01 (`round_trip_bp(3.0)`), so no other order size is evaluated, chosen, or leaked in public outputs; equal-DV01 basket bp and USD/day are reported per USD 3k DV01 of portfolio risk (matching Round 1's `basket4` convention).
2. **Pre-declaration discipline**: `study.py --declare-only` wrote the 20 OFI-1b and 20 OFI-1F variant specifications into `results.json` prior to evaluating them; OFI-1b selection used development (`2010–2018`) only (`highest dev desk-net daily NW t` with `≥ 200` trades).
3. **Expanded causal self-check**: verified zero lookahead (`atol=1e-12`) across 5 cut points spanning dev/val/calib for all 9 signals (`I_5`, `ret_5`, `csvz5`, `csvz5_broad`, `csv_vol5`, `csv_vol6`, `cimb5_z`, `cimb6_z`, `imb_z_ZB`), plus negative controls confirming corrupting bar `t − 1` changes `I_5(t)`.

---

### 2. Part A · H1 updated under C1–C5 (with kill verdicts)

Blocking `13:59–14:55` on scheduled FOMC days removes 75 trades in development (`60,954 → 60,879`), 24 in validation (`28,446 → 28,422`), and 8 in calibration (`6,545 → 6,537`), moving daily desk net by `< 0.006 bp/day`. Every kill verdict is unchanged.

| H1 (`ZN`, `L=5`, `h=5`, `\|I_5\|≥q80`, cont., C1, 3k DV01) | Active days | Trades (/day) | Gross bp/tr (daily; NW t) | Desk net bp/tr (daily; NW t; SR) | USD/day | 1-tick stress bp/day (NW t) | +1m entry (`1→6m`) desk bp/d (NW t) | Gross split `0→1m` / `1→5m` bp/tr (`%` in `1→5m`) | Kill verdict |
|---|---:|---:|---|---|---:|---|---|---|---|
| **Development** (2010–18, tick) | 2,132 | 60,879 (28.55) | −0.0120 (−0.342; −7.96) | **−0.0663 (−1.894; −41.20; −15.41)** | **−5,681** | −6.840 (−82.19) | −1.764 (−40.42) | −0.0058 / −0.0062 (51.6%) | **Kill 1 FIRES → reject** |
| **Validation** (2019–22, tick) | 1,001 | 28,422 (28.39) | −0.0092 (−0.261; −4.09) | **−0.0635 (−1.804; −25.78; −14.33)** | **−5,412** | −6.628 (−46.55) | −1.649 (−21.41) | −0.0060 / −0.0032 (34.3%) | **Kill 2 FIRES → reject** |
| **Calibration** (2025–26, **true**) | 238 | 6,537 (27.47) | −0.0126 (−0.345; −3.03) | **−0.0669 (−1.837; −14.35; −15.09)** | **−5,512** | −7.565 (−29.26) | −1.614 (−13.10) | −0.0083 / −0.0043 (34.1%) | Design window (rejects cont.) |
| Calibration (same days, tick) | 238 | 6,685 (28.09) | −0.0055 (−0.154; −1.42) | −0.0598 (−1.680; −13.57; −13.77) | −5,041 | −7.537 (−29.79) | — | — | True flow reverts 2.3× more |

- **Kill verdicts**: **Kill 1 fires** (dev daily net `−1.8937 bp ≤ 0`, NW t `−41.20 < 2.0`) and **Kill 2 fires** (val daily net `−1.8041 bp ≤ 0`) → **H1 is rejected** and **not eligible for Kill 3 (OFI-1L holdout)**. **Kill 4 (OFI-1F forward holdout `2026-12-01..2027-02-26`)** is reserved for the single fixed OFI-1F rule (`F14`, Part C below).
- **H1 concentration (C1, desk net)**: Development median `−1.804 bp`, 5% winsorised mean `−1.885 bp` (`t −47.60`), largest abs day `−10.083 bp` (`2011-01-25`, mean without it `−1.890 bp`, `t −41.02`), LOO t range `[−41.73, −40.90]`. Validation median `−1.793 bp`, winsorised `−1.815 bp` (`t −30.52`), largest abs day `−10.557 bp` (`2022-05-26`, mean without it `−1.795 bp`), LOO t range `[−26.68, −25.40]`. Calibration median `−1.683 bp`, winsorised `−1.826 bp` (`t −15.92`), largest abs day `−7.739 bp` (`2026-05-01`), LOO t range `[−14.78, −13.95]`.
- **H1 `+1m` same-exit (`1→5m`) check**: gross remains negative in every window — dev `−0.0061 bp/tr` (`−0.173 bp/d`, `t −4.81`), val `−0.0033 bp/tr` (`−0.092 bp/d`, `t −1.54`), calib `−0.0043 bp/tr` (`−0.117 bp/d`, `t −1.06`) — confirming that roughly 34%–52% of H1's gross reversal occurs after minute 1.
- **H2 (C1, `\|I_5\|≥q80 & \|r_5\|≥q90`, reversal)**: dev gross `+0.0297 bp/tr` (`+0.151 bp/d, t +7.15`; split `0→1m +0.0194` vs `1→5m +0.0103`, only 34.7% post-1m), desk net `−0.1252 bp/d` (`−$375/d, t −5.87, SR −2.05`, 2-test & 341-test Holm `p = 1.00`, 1-tick stress `−1.009 bp/d`); val desk net `−0.1739 bp/d` (`t −5.03`; `1→5m` gross `−0.0007 bp/tr`); calib true-flow desk net `−0.1534 bp/d` (`t −2.47`; `1→5m` gross `+0.0249 bp/tr`, 97.8% post-1m). **336-cell C1 family**: `0` positive in dev (`best_cell` `ZF|L15|h30|q95|reversal` dev `−0.0044 bp/d, t −0.29`, `Holm p = 1.0`, `DSR = 0.000`), `9` weakly positive in val, `0` positive in both, `0/341` survive Holm at 5%.

---

### 3. Part B · OFI-1b follow-up design (tick-rule flow, historical windows)

#### Full specification of the chosen OFI-1b rule (`B13`)

- **Rule ID**: `B13:ZF|csvz5_broad|L10|h10|z3.0|c1_nosettle|d0|fade`.
- **Signal (`csvz5_broad`, causal)**: at each decision minute end `t ∈ [08:35, 14:55]` NY, for each of the five strip roots `r ∈ {ZT, ZF, ZN, ZB, UB}` compute 10-minute signed tick-rule volume `SV_r(t) = Σ_{m=t-10}^{t-1} (B_{r,m} − S_{r,m})`. Normalize each root by its causal trailing 20-trading-day (min 10) same-minute-of-day RMS `σ_r(t)` (restarting cleanly after the absent holdout), clip each `z_r(t) = SV_r(t) / σ_r(t)` to `[−6, +6]`, and take the equal-weighted strip mean `csvz5_broad(t) = mean_r clip(z_r(t), −6, 6)`. Require **broad breadth**: at least 4 of the 5 roots have `sign(SV_r(t)) == sign(csvz5_broad(t))`.
- **Trigger & clock filter (`c1_nosettle`)**: enter when `|csvz5_broad(t)| ≥ 3.0` and breadth `≥ 4/5`, blocking `13:59–14:55` on scheduled FOMC statement days (C1) and skipping `14:31–14:55` pre-settlement decisions on every day (where closing flows trend into 15:00).
- **Instrument, direction, sizing & execution**: fade (`−sign(csvz5_broad(t))`) in **`ZF`** (cheapest 5y duration-adjusted desk crossing cost) at the binding decision size **USD 3k DV01 per order**, entering at `open[t]` and exiting at `open[t + 10]` (`h = 10` min, within-day fallback last `close` strictly before `t + 10`; one position at a time).
- **Selection rule (development-only, pre-committed)**: highest development (`2010–2018`) desk-net daily NW t at USD 3k DV01 among the 20 pre-declared variants with `≥ 200` development trades. Validation (`2019–2022`) was never used to choose.

#### All 20 pre-declared OFI-1b variants (strict USD 3k DV01 per order on every leg)

Signal definitions across the 20 variants: `csvz5` = unclipped 5-root TOD-RMS mean; `csvz5_broad` = clipped `[−6, 6]` + `≥4/5` sign agreement; `csv_vol5` = `SV_r / (mean_20d_TOD(TV_r) * rms_20d(I_r))` (low-variance volume denominator); `csv_vol5_broad` = clipped `[−6, 6]` + `≥4/5` agreement; `d0`/`d1` = entry delay `0`/`1` min.

| ID | Book | Signal | L / h | \|z\| | Clocks / d | Dev tr (/d) | Dev net bp/d ($/d) | Dev NW t (SR) | Dev `1→h` bp/tr | Dev stress bp/d | Dev Holm p (20) | Val tr | Val net bp/d ($/d) | Val NW t (SR) |
|---|---|---|---:|---:|---|---:|---|---:|---:|---:|---:|---:|---|---:|
| B01 | ZF | csvz5 | 10/10 | 3.0 | nosettle/d0 | 1,349 (0.63) | +0.0592 (+178) | +4.38 (+1.53) | +0.0996 | −0.048 | 0.0001 | 558 | +0.0104 (+31) | +0.45 (+0.23) |
| B02 | ZF | csvz5 | 10/10 | 3.0 | c1_only/d0 | 1,440 (0.68) | +0.0556 (+167) | +4.00 (+1.40) | +0.0896 | −0.059 | 0.0005 | 588 | +0.0128 (+38) | +0.54 (+0.28) |
| B03 | ZT | csvz5 | 10/10 | 3.0 | nosettle/d0 | 1,311 (0.61) | +0.0197 (+59) | +2.38 (+0.79) | +0.0479 | −0.226 | 0.0778 | 557 | +0.0198 (+59) | +1.04 (+0.51) |
| B04 | ZB | csvz5 | 10/10 | 3.0 | nosettle/d0 | 1,351 (0.63) | +0.0402 (+120) | +3.33 (+1.13) | +0.0594 | −0.051 | 0.0065 | 559 | −0.0118 (−35) | −0.58 (−0.32) |
| B05 | ZT+ZF | csvz5 | 10/10 | 3.0 | nosettle/d0 | 1,308 (0.61) | +0.0402 (+121) | +3.92 (+1.35) | +0.0765 | −0.134 | 0.0007 | 556 | +0.0151 (+45) | +0.75 (+0.37) |
| B06 | ZT+ZF+ZB | csvz5 | 10/10 | 3.0 | nosettle/d0 | 1,305 (0.61) | +0.0408 (+122) | +4.10 (+1.39) | +0.0729 | −0.105 | 0.0004 | 556 | +0.0061 (+18) | +0.33 (+0.17) |
| B07 | ZF | csvz5 | 10/15 | 3.0 | nosettle/d0 | 1,286 (0.60) | +0.0451 (+135) | +2.90 (+1.03) | +0.0768 | −0.057 | 0.0222 | 531 | +0.0086 (+26) | +0.37 (+0.18) |
| B08 | ZF | csvz5 | 10/20 | 3.0 | nosettle/d0 | 1,248 (0.59) | +0.0384 (+115) | +2.29 (+0.83) | +0.0742 | −0.061 | 0.0878 | 520 | −0.0023 (−7) | −0.09 (−0.04) |
| B09 | ZF | csvz5 | 15/30 | 3.0 | nosettle/d0 | 824 (0.39) | +0.0360 (+108) | +2.15 (+0.76) | +0.0673 | −0.030 | 0.0942 | 338 | −0.0055 (−16) | −0.22 (−0.10) |
| B10 | ZF | csvz5 | 10/15 | 2.5 | nosettle/d0 | 2,378 (1.12) | +0.0441 (+132) | +2.01 (+0.75) | +0.0606 | −0.146 | 0.1107 | 1,021 | +0.0040 (+12) | +0.12 (+0.06) |
| B11 | ZF | csvz5 | 10/15 | 3.5 | nosettle/d0 | 737 (0.35) | +0.0330 (+99) | +2.68 (+0.91) | +0.0624 | −0.026 | 0.0399 | 301 | +0.0219 (+66) | +1.10 (+0.51) |
| B12 | ZT+ZF+ZB | csvz5 | 10/20 | 3.0 | nosettle/d0 | 1,209 (0.57) | +0.0285 (+85) | +2.29 (+0.83) | +0.0577 | −0.106 | 0.0878 | 519 | −0.0071 (−21) | −0.33 (−0.15) |
| **B13*** | **ZF** | **csvz5_broad** | **10/10** | **3.0** | **nosettle/d0** | **983 (0.46)** | **+0.0590 (+177)** | **+4.83 (+1.66)** | **+0.1256** | **−0.020** | **0.00001** | **511** | **+0.0198 (+59)** | **+0.92 (+0.46)** |
| B14 | ZT+ZF+ZB | csvz5_broad | 10/15 | 3.0 | nosettle/d0 | 922 (0.43) | +0.0349 (+105) | +3.20 (+1.17) | +0.0758 | −0.068 | 0.0095 | 486 | +0.0173 (+52) | +0.87 (+0.42) |
| B15 | ZF+ZB | csvz5_broad | 10/15 | 2.75 | nosettle/d0 | 1,340 (0.63) | +0.0230 (+69) | +1.47 (+0.53) | +0.0442 | −0.076 | 0.2120 | 686 | −0.0050 (−15) | −0.23 (−0.11) |
| B16 | ZF | csv_vol5 | 10/15 | 3.0 | nosettle/d0 | 1,341 (0.63) | +0.0362 (+109) | +2.48 (+0.89) | +0.0546 | −0.070 | 0.0652 | 461 | −0.0015 (−5) | −0.06 (−0.03) |
| B17 | ZT+ZF+ZB | csv_vol5 | 10/15 | 3.0 | nosettle/d0 | 1,310 (0.61) | +0.0223 (+67) | +1.98 (+0.71) | +0.0361 | −0.124 | 0.1107 | 456 | −0.0058 (−18) | −0.28 (−0.14) |
| B18 | ZT+ZF+ZB | csv_vol5_broad | 15/20 | 3.0 | nosettle/d0 | 537 (0.25) | +0.0294 (+88) | +2.98 (+1.04) | +0.1107 | −0.031 | 0.0190 | 254 | +0.0024 (+7) | +0.16 (+0.08) |
| B19 | ZF | csvz5 | 10/15 | 3.0 | nosettle/d1 | 1,288 (0.60) | +0.0194 (+58) | +1.27 (+0.44) | +0.0718 | −0.083 | 0.2120 | 531 | +0.0091 (+27) | +0.39 (+0.18) |
| B20 | ZT+ZF+ZB | csv_vol5_broad | 10/15 | 3.0 | nosettle/d1 | 808 (0.38) | +0.0067 (+20) | +0.73 (+0.27) | +0.0527 | −0.084 | 0.2315 | 411 | −0.0059 (−18) | −0.29 (−0.14) |

\*Selected strictly on development (`highest dev NW t` among `n_trades ≥ 200`). Multi-leg baskets price every leg at USD 3k DV01 per order and report equal-DV01 portfolio bp and USD/day per 3k DV01.

#### OFI-1b winner (`B13`) full results, bounce check, concentration & Amendment-1 gate

| `B13` (`ZF`, `csvz5_broad`, 3k DV01) | Active days | Trades (/day) | Gross bp/tr (daily; NW t) | Desk net bp/tr (daily; NW t; SR) | USD/day | 1-tick stress bp/d (NW t) | +1m entry (`1→11m`) bp/d ($/d; NW t; SR) | +1m same-exit (`1→10m`) bp/d (NW t; SR) | Gross split `0→1m` / `1→10m` bp/tr (`%` in `1→10m`) |
|---|---:|---:|---|---|---:|---|---|---|---|
| **Development** (2010–18, tick) | 2,132 | 983 (0.46) | +0.1676 (+0.0773; +6.28) | **+0.1280 (+0.0590; +4.83; +1.66)** | **+177** | −0.0197 (−1.58) | +0.0323 (+97; +2.61; +0.89) | +0.0398 (+3.22; +1.09) | +0.0420 / +0.1256 (74.9%) |
| **Validation** (2019–22, tick) | 1,001 | 511 (0.51) | +0.0785 (+0.0401; +1.83) | **+0.0388 (+0.0198; +0.92; +0.46)** | **+59** | −0.0677 (−3.11) | +0.0198 (+59; +0.99; +0.46) | +0.0233 (+1.14; +0.55) | −0.0061 / +0.0846 (107.8%) |
| Calibration ref (2025–26, true) | 238 | 101 (0.42) | +0.0258 (+0.0109; +0.24) | −0.0139 (−0.0059; −0.13; −0.15) | −18 | −0.0892 (−1.99) | −0.0032 (−10; −0.08; −0.09) | +0.0021 (+0.05; +0.06) | −0.0188 / +0.0446 (173.2%) |
| Calibration ref (2025–26, tick) | 238 | 151 (0.63) | −0.1121 (−0.0711; −1.52) | −0.1518 (−0.0963; −2.04; −1.87) | −289 | −0.2208 (−4.32) | −0.0322 (−97; −0.70; −0.66) | −0.0411 (−0.91; −0.85) | −0.0871 / −0.0251 (22.4%) |

- **Amendment-1 gate**: **PASSES** — development desk-net daily NW t **`+4.83 ≥ 2.5`** and validation daily net **`+0.0198 bp/day > 0`**. Eligible for Claude's merge and one-time OFI-1L holdout (`2023-01..2025-07`) test.
- **Concentration & calendar stability (`B13`, desk net)**:
  - *Development*: positive in **9 of 9** calendar years (`2010–2018`, annual Sharpes `+0.23` to `+2.92`), day hit rate `58.5%`, trade hit rate `54.9%`, median day `0.000 bp`, 5% winsorised mean `+0.0508 bp` (`t +8.50`), largest abs day `+5.486 bp` (`2015-01-09`), mean without it `+0.0565 bp` (`t +4.57`), exact LOO t range `[+4.57, +5.02]`.
  - *Validation*: positive in **3 of 4** calendar years (`2019 +0.026`, `2020 −0.009`, `2021 +0.021`, `2022 +0.042 bp/d`), day hit rate `48.3%`, trade hit rate `47.9%`, median `0.000 bp`, 5% winsorised mean `+0.0151 bp` (`t +1.68`), largest abs day `+9.578 bp` (`2022-07-13`), mean without it **`+0.0103 bp` (`t +0.55`)**, exact LOO t range `[+0.55, +1.22]`. Unlike Round 1's unclipped `csvz5`, `B13` remains positive even after removing `2022-07-13`, and its `+1m` delayed entry matches or improves on immediate entry in validation (`+0.0198 bp/d, t +0.99` hold 10m; `+0.0233 bp/d, t +1.14` same exit).
- **Flow beyond price (`ZF fwd10 ~ csvz5_broad + common_retz5`)**: in development `b_flow = −0.0154 (t = −4.21)` vs `b_ret = +0.0005 (t = +0.14)` — flow carries 100% of the linear effect; in validation both linear slopes attenuate (`b_flow = −0.0016, t = −0.25`; `b_ret = −0.0063, t = −1.05`), indicating the validation edge resides only in extreme tails (`|z| ≥ 3`).
- **Multiple testing (C4)**: within the 20 pre-declared OFI-1b variants, `dev Holm p = 1.37e-5` and `DSR = 0.998` (`var = 0.000539`); cumulatively including Round 1 (`3,134` script trials or `35,079` incl. Round-1 dev pilots, `var = 0.0771`), `DSR = 0.000`.
- **Private desk view (C5)**: multi-size USD/day, Sharpe, and `max_pnl_size` are written exclusively to `desk_view_private.json`.
- **Why a desk would (or would not) trade it**: despite clearing the Amendment-1 gate cleanly, `B13` is **not** a Sharpe 2–3 standalone strategy: validation delivers only `+$59/day` (`Sharpe +0.46`) on `0.51` trades/day, 1-tick stress is negative (`−0.068 bp/d`), and on `2025–2026` tick-rule flow degrades severely (`−$289/d, t −2.04`). Its realistic use is as a low-turnover liquidity-provision sleeve or passive-execution signal (leaning against broad 3-sigma sweeps rather than crossing the spread).

---

### 4. Part C · OFI-1F rule (true aggressor flow, calibration `2025-12..2026-11`)

#### Full specification of the fixed OFI-1F rule (`F14`) for Kill 4 (`2026-12-01..2027-02-26`)

- **Rule ID**: `F14:basket_ZF_ZB_UB|cimb5_z|L5|h15|z2.5|c1_nosettle|d0|fade`.
- **Signal (`cimb5_z`, causal)**: at each decision minute end `t ∈ [08:35, 14:55]` NY, for each of the five strip roots `r ∈ {ZT, ZF, ZN, ZB, UB}`, compute 5-minute true aggressor imbalance `I_{r,5}(t) = Σ(B − S) / Σ(B + S)` from `flow_1m` (filling NULL one-sided minutes with `0.0`). Average across the 5 roots `raw(t) = mean_r I_{r,5}(t)` and normalize by `raw`'s causal trailing 20-trading-day (min 10) pooled RMS `σ(t)` over decision clocks (`cimb5_z(t) = raw(t) / σ(t)`).
- **Trigger & clock filter (`c1_nosettle`)**: enter when `|cimb5_z(t)| ≥ 2.5`, blocking `13:59–14:55` on scheduled FOMC statement days (C1) and skipping `14:31–14:55` pre-settlement decisions on every day.
- **Instrument, direction, sizing & execution**: fade (`−sign(cimb5_z(t))`) an equal-DV01 3-leg basket of **`(ZF, ZB, UB)`** (the three roots showing the steepest true-flow negative slopes in Round 1 and low desk crossing cost), entering at `open[t]` and exiting at `open[t + 15]` (`h = 15` min, one position at a time; trade dropped if any leg lacks `open[t]`). Every leg order is priced strictly at the binding decision size (**USD 3k DV01 per order**); yield bp and USD/day are reported per USD 3k DV01 of equal-weighted portfolio risk (consistent with Round 1 `basket4`).
- **Selection rule (pre-committed on calibration)**: highest calibration (`2025-12..2026-11`) desk-net daily NW t at USD 3k DV01 per order among the 20 pre-declared variants with `≥ 70` trades, positive desk net, and positive `1→h` gross per trade (fallback: OFI-1b rule unchanged).

#### All 20 pre-declared OFI-1F variants (calibration true flow, strict USD 3k DV01 per order)

| ID | Book | Signal | L / h | \|z\| | d | Cal tr (/d) | Gross bp/tr | `0→1m` / `1→h` bp/tr | Net bp/d ($/d) | NW t (SR) | +1m d1 NW t | Stress bp/d | Holm p (20) |
|---|---|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|
| F01 | ZF | csvz5 | 10/10 | 3.0 | 0 | 132 (0.55) | +0.0680 | +0.0125 / +0.0555 | +0.0157 (+47) | +0.32 (+0.34) | +0.27 | −0.093 | 1.00 |
| F02 | ZT | csvz5 | 10/10 | 3.0 | 0 | 132 (0.55) | +0.0857 | +0.0298 / +0.0559 | +0.0277 (+83) | +0.61 (+0.66) | +0.38 | −0.099 | 1.00 |
| F03 | ZB | csvz5 | 10/10 | 3.0 | 0 | 132 (0.55) | +0.0439 | +0.0073 / +0.0366 | +0.0080 (+24) | +0.19 (+0.21) | −0.01 | −0.101 | 1.00 |
| F04 | ZT+ZF+ZB | csvz5 | 10/15 | 3.0 | 0 | 129 (0.54) | +0.0449 | +0.0244 / +0.0205 | +0.0054 (+16) | +0.11 (+0.12) | −0.10 | −0.107 | 1.00 |
| F05 | ZT+ZF+ZB | csvz5_broad | 10/15 | 3.0 | 0 | 99 (0.42) | −0.0200 | −0.0016 / −0.0185 | −0.0229 (−69) | −0.65 (−0.65) | −0.52 | −0.109 | 1.00 |
| F06 | ZF | csv_vol5 | 10/15 | 2.75 | 0 | 102 (0.43) | +0.0196 | −0.0567 / +0.0762 | −0.0086 (−26) | −0.23 (−0.21) | +0.58 | −0.093 | 1.00 |
| F07 | ZB | csv_vol5 | 10/15 | 2.75 | 0 | 102 (0.43) | −0.0091 | −0.0067 / −0.0023 | −0.0165 (−50) | −0.54 (−0.54) | −0.06 | −0.101 | 1.00 |
| F08 | ZT+ZF+ZB | csv_vol5 | 10/15 | 2.75 | 0 | 102 (0.43) | +0.0163 | −0.0285 / +0.0448 | −0.0080 (−24) | −0.25 (−0.23) | +0.40 | −0.097 | 1.00 |
| F09 | ZT+ZF+ZB | csv_vol5 | 5/10 | 2.75 | 0 | 174 (0.73) | +0.0403 | −0.0002 / +0.0406 | +0.0039 (+12) | +0.07 (+0.08) | +0.29 | −0.147 | 1.00 |
| F10 | ZF+ZB+UB | csv_vol6 | 10/15 | 2.75 | 0 | 102 (0.43) | +0.0602 | −0.0147 / +0.0749 | +0.0091 (+27) | +0.28 (+0.30) | +0.47 | −0.063 | 1.00 |
| F11 | ZF | cimb5_z | 5/10 | 2.5 | 0 | 660 (2.77) | +0.0509 | +0.0136 / +0.0373 | +0.0311 (+93) | +0.56 (+0.61) | −0.46 | −0.511 | 1.00 |
| F12 | ZB | cimb5_z | 5/10 | 2.5 | 0 | 656 (2.76) | +0.0398 | +0.0105 / +0.0292 | +0.0284 (+85) | +0.77 (+0.76) | −0.27 | −0.508 | 1.00 |
| F13 | ZT+ZF+ZB | cimb5_z | 5/10 | 2.5 | 0 | 645 (2.71) | +0.0498 | +0.0112 / +0.0386 | +0.0401 (+120) | +0.81 (+0.92) | −0.24 | −0.517 | 1.00 |
| **F14*** | **ZF+ZB+UB** | **cimb5_z** | **5/15** | **2.5** | **0** | **578 (2.43)** | **+0.0543** | **+0.0124 / +0.0418** | **+0.0374 (+112)** | **+0.83 (+0.91)** | **−0.08** | **−0.369** | **1.00** |
| F15 | ZT+ZF+ZB | cimb5_z | 10/15 | 2.5 | 0 | 443 (1.86) | +0.0330 | +0.0237 / +0.0093 | −0.0038 (−11) | −0.09 (−0.10) | −1.12 | −0.386 | 1.00 |
| F16 | ZF+ZB+UB | cimb6_z | 5/10 | 2.75 | 0 | 375 (1.58) | +0.0498 | +0.0086 / +0.0412 | +0.0172 (+52) | +0.62 (+0.66) | +0.38 | −0.246 | 1.00 |
| F17 | ZB | imb_z | 5/10 | 3.0 | 0 | 440 (1.85) | +0.0354 | +0.0137 / +0.0217 | +0.0110 (+33) | +0.34 (+0.35) | −0.71 | −0.348 | 1.00 |
| F18 | UB | imb_z | 5/15 | 3.0 | 0 | 416 (1.75) | +0.0054 | +0.0115 / −0.0061 | −0.0737 (−221) | −2.73 (−2.79) | −4.05 | −0.270 | 1.00 |
| F19 | ZF+ZB | csv_vol5_broad | 10/20 | 2.5 | 0 | 132 (0.55) | +0.0326 | −0.0042 / +0.0369 | −0.0011 (−3) | −0.02 (−0.02) | +0.11 | −0.110 | 1.00 |
| F20 | ZT+ZF+ZB | cimb5_z | 5/10 | 2.5 | 1 | 632 (2.66) | +0.0310 | +0.0120 / +0.0310 | −0.0107 (−32) | −0.24 (−0.27) | −0.01 | −0.557 | 1.00 |

\*Fixed for the single forward holdout (`2026-12-01..2027-02-26`); all 20 variants use `c1_nosettle` and strict USD 3k DV01 per order on every leg.

#### OFI-1F winner (`F14`) calibration results, controls & honest assessment

| `F14` (`ZF+ZB+UB`, `cimb5_z`, 3k DV01/order) | Active days | Trades (/day) | Gross bp/tr (daily; NW t) | Desk net bp/tr (daily; NW t; SR) | USD/day | 1-tick stress bp/d (NW t) | +1m entry (`1→16m`) bp/d (NW t; SR) | +1m same-exit (`1→15m`) bp/d (NW t; SR) | Gross split `0→1m` / `1→15m` bp/tr (`%` in `1→15m`) |
|---|---:|---:|---|---|---:|---|---|---|---|
| **Calibration (2025–26, TRUE flow)** | 238 | 578 (2.43) | +0.0543 (+0.1318; +2.78) | **+0.0154 (+0.0374; +0.83; +0.91)** | **+112** | −0.3693 (−6.73) | −0.0033 (−0.08; −0.08) | +0.0161 (+0.40; +0.42) | +0.0124 / +0.0418 (77.1%) |
| Calibration (same days, tickflow) | 238 | 178 (0.75) | +0.0005 (+0.0004; +0.01) | −0.0384 (−0.0287; −1.09; −1.28) | −86 | −0.1555 (−4.16) | −0.0273 (−1.08; −1.31) | −0.0321 (−1.21; −1.48) | +0.0124 / −0.0120 (neg.) |
| Historical dev check (2010–18, tick) | 2,132 | 1,558 (0.73) | +0.0150 (+0.0109; +1.14) | −0.0239 (−0.0175; −1.85; −0.60) | −52 | −0.1123 (−10.29) | −0.0194 (−2.20; −0.70) | −0.0195 (−2.20; −0.72) | +0.0089 / +0.0061 (40.8%) |
| Historical val check (2019–22, tick) | 1,001 | 1,057 (1.06) | +0.0302 (+0.0318; +1.92) | −0.0087 (−0.0092; −0.57; −0.26) | −28 | −0.1390 (−6.39) | −0.0068 (−0.42; −0.19) | −0.0076 (−0.46; −0.21) | −0.0051 / +0.0352 (116.8%) |

- **Concentration (`F14`, calibration desk net)**: day hit rate `51.9%`, trade hit rate `52.9%`, median day `0.000 bp`, 5% winsorised mean `+0.0231 bp` (`t +0.77`), largest abs day `+4.061 bp` (`2026-06-17`), mean without it `+0.0204 bp` (`t +0.52`), exact LOO t range `[+0.52, +1.16]`.
- **Multiple testing (C4)**: within the 20 OFI-1F variants `cal Holm p = 1.00`, `DSR = 0.264` (`var = 0.00262`); cumulatively across all Round-1 + Round-2 trials (`3,154` script / `35,099` total, `var = 0.0767`), `DSR = 0.000`.
- **Honest risk & Kill 4 expectation**: while `F14` illustrates clearly how true aggressor flow unlocks strip-wide imbalance reversion (gross `+0.1318 bp/d, t +2.78` with 77% in `1→15m`, versus `0.0004 bp/d` on tick-rule flow the same days) and its sibling neighborhood (`F11`–`F16`) is consistently positive on true flow, calibration is only 238 previously seen days, net NW t is `+0.83` (`+1m` hold-15m entry slips to `−0.0033 bp/d` while `1→15m` same-exit stays `+0.0161 bp/d`), and 1-tick stress is `−0.369 bp/d`. Under Kill 4 (`2026-12-01..2027-02-26`, ~60 trading days), statistical power is low and the realistic expectation is a noisy small sleeve or rejection — not a standalone Sharpe 2–3 book.

![Round 2 OFI-1b cumulative P&L and C2 0->1m vs 1->h gross split](fig2_cumulative_pnl.png)

---

## Round 1 background (updated to C1–C5)

### (a) Data, methodology, and deviations

Implemented directly from `ustalpha.studies.ofi1` and `configs/` (`fomc_events.csv`, `us_bls_0830_2009_2026.csv`), with zero peeking at the physically absent `2023-01-01..2025-11-30` holdout/buffer:

- **Calendar & contracts**: 3,391 regular trading days (`n_bars > 300` and `last_hm_own_date >= 14:59`: 2,142 development `2010-06-08..2018-12-31`, 1,001 validation `2019-01-02..2022-12-30`, 248 calibration `2025-12-01..2026-11-25`; 104 early-close/short sessions excluded). One dated contract per session (`rolls_volume` front, switching to `second_id` on or after the causal first-notice date: 21–29 switches/root; `TN` from `2016-01-12` only).
- **Clocks, causality & execution**: 381 decision clocks per day (`08:35..14:55` NY inclusive), filtered by C1 (`13:59–14:55` blocked on scheduled FOMC days). At minute end `t`, `I_L(t) = Σ(B − S) / Σ(B + S)` sums strictly bars `[t − L, t)`. Entry at `open[t]` (dropped if absent); exit at `open[t + h]` (within-day fallback last `close` strictly before `t + h`); one position at a time. Yield bp = `1e4 * (exit / entry − 1) / duration` (`ZT 1.9, ZF 4.1, ZN 6.3, TN 8.4, ZB 13.5, UB 18.5`). Costs evaluated strictly at USD 3k DV01 per order (`desk_cost.toml`, parameters withheld) and at one tick + USD 2.50/contract stress.
- **Explicit clarifications**: (1) First 10 warmup days of development (`2010-06-08..2010-06-21`) and calibration (`2025-12-01..2025-12-12`) have undefined 20-day thresholds and are excluded from active `n_days` (`2,132` dev, `1,001` val, `238` cal); active zero-trade days enter as `0.0`. (2) Trailing 20-day windows roll continuously across contiguous `2018-12-31 → 2019-01-02` and strictly restart at `2025-12-01` across the holdout gap. (3) `flow_1m` NULL aggressor sides are filled with `0.0` before summing to preserve pure one-sided minutes (`|I_1| = 1.0`). (4) H2 primary requires both `|I_5| ≥ q_80` and `|r_5| ≥ q_90`; the `|r_5| ≥ q_90`-only sensitivity yields the same negative net verdict (`dev −0.560 bp/d, t −11.56`; `val −0.742 bp/d, t −8.46`; `cal −0.790 bp/d, t −4.98`). (5) Past return `r_L(t)` uses `close_ffill[t − 1] / close_ffill[t − L − 1] − 1`.

---

### (b) H1 stability, calendar years, and decay profile

- **By year (H1 ZN, C1)**: **gross P&L is negative in all 15 calendar years** (`2010–2022`, `2025–2026`), from `−0.571 bp/d` (`2011`) to `−0.109 bp/d` (`2020`), and desk net sits between `−1.657` and `−2.179 bp/d` in every year (`t` from `−6.04` to `−19.83`). Pre-MDP3 (`≤2015-11-19`, `−1.935 bp/d, t −30.39`), post-MDP3 dev (`−1.822 bp/d, t −30.79`), and excluding 18 degraded days (`−1.895` dev, `−1.806` val) are unchanged.
- **Horizon & `+1m` delay profile (Figure 1, left)**: on ZN development (C1), continuation gross is negative at every horizon `1m` to `60m` (`0→1m −0.0058`, `0→5m −0.0120`, `1→5m −0.0061`, `0→15m −0.0152`, `1→15m −0.0071`, `0→30m −0.0216`, `1→30m −0.0143`, `0→60m −0.0249 bp/tr`). Half of H1's 5m gross reversal occurs in minute 1 (`0→1m`) and half persists after a 1-minute delay (`1→5m`). On H2, two-thirds of the `+0.0297 bp/tr` gross edge sits in `0→1m` (`+0.0194`) vs `+0.0103` in `1→5m`, which cannot pay crossing costs.

![ZN horizon/delay decomposition and calibration true-vs-tick flow slopes](fig1_microstructure_and_decay.png)

---

### (c) Comparison with the literature

The literature cited in the pre-registration documents **contemporaneous price impact**, not lagged 5-minute continuation:

- **Daily contemporaneous discovery**: Brandt and Kavajecz (2004, *JF* 59(6), `https://doi.org/10.1111/j.1540-6261.2004.00711.x`) show interdealer order flow explains up to 26% of daily yield changes on non-announcement days; Pasquariello and Vega (2007, *RFS* 20(6), `https://doi.org/10.1093/rfs/hhm034`) show unanticipated daily flow impact rises with belief dispersion. Neither tests a lagged 5-minute strategy.
- **Intraday impact vs lagged prediction**: Cont, Kukanov, and Stoikov (2014, *J. Financial Econometrics*) model instantaneous linear OFI impact, and Fleming, Mizrach, and Nguyen (2018, *J. Financial Markets* 40, `https://doi.org/10.1016/j.finmar.2017.05.004`) document contemporaneous BrokerTec tick-level trade and limit-order impacts. On modern CME futures, once an aggressive 5–10 minute sweep ends at `t`, the subsequent 5–30 minute return mean-reverts (dealer inventory compensation) rather than continuing.
- **Post-announcement flow**: Green (2004, *JF* 59(3), `https://doi.org/10.1111/j.1540-6261.2004.00660.x`) and Menkveld, Sarkar, and van der Wel (2012, *JFQA* 47(4), `https://doi.org/10.1017/S0022109012000245`) study older GovPX / pit-era samples; in 2010–2022 electronic futures, 08:30 release days show no ZN continuation, consistent with fast repricing in Ederington and Lee (1993, *JF* 48(4), `https://doi.org/10.1111/j.1540-6261.1993.tb04750.x`) and Andersen, Bollerslev, Diebold, and Vega (2007, IFDP 871).
- **Cross-contract aggregation & extreme-imbalance reversion**: Brandt, Kavajecz, and Underwood (2007, *J. Futures Markets* 27(11), `https://doi.org/10.1002/fut.20275`) and Cont, Cucuringu, and Zhang (2023, *Quantitative Finance* 23(10)) emphasize cross-tenor flow aggregation, while Dobrev, Liu, Kim, and Rodriguez (2025, FEDS Notes, `https://doi.org/10.17016/2380-7172.3954`) document a large 10y futures imbalance reversing over ~10 minutes — the exact mechanism behind our Round-2 `B13` and `F14` rules.

---

### (d) Pre-registered family (341 tests), conditioners, placebo, and flow beyond price

- **336-cell secondary family (C1 applied, C4 Holm across 341 tests)**: `0/336` positive desk net in dev (`152` positive gross), `9/336` weakly positive in val (max val NW t `+0.88` on `ZN|L1|h30|q80|reversal`, which lost `−0.100 bp/d` in dev), `0/336` positive in both, `0/341` survive Holm at 5%. Best dev cell: `ZF|L15|h30|q95|reversal` (dev `−0.0044 bp/d, t −0.29`, gross `+0.0210 bp/d`, `Holm p = 1.0`, `DSR = 0.000`; val `+0.0174 bp/d, t +0.81`). At `L = 1`, tick-rule saturation (`|I_1| = 1.0` on `15.1%` ZN to `61.5%` ZT of minutes) collapses `q80` and `q95` to `1.000` on five roots.
- **5 H1 conditioners (development, two-sided on pre-C1 H1 so FOMC `14:00–14:55` is non-empty; all Holm `p = 1.0`)**: time-of-day flat (`Wald χ²(2) = 0.46, p = 0.794`); 08:30 BLS release days (`n = 438`, `Welch t = +1.07, p = 0.287`); FOMC `14:00–14:55` (`n = 69`, `−0.091` vs `−0.355 bp/d`, `Welch t = +2.32, raw p = 0.021`); high 20-day realized vol (`−2.047` vs `−1.778 bp/d`, `Welch t = −2.91, raw p = 0.0036`); pre-settlement `14:50–14:55` (`clustered t = +1.32, p = 0.187`, the only clock window where gross continuation is near zero rather than negative).
- **Placebo (C1 applied, random donor day from prior 20, same clock)**: 20 Monte Carlo draws earn zero gross in every window (dev `+0.019 ± 0.049`, val `+0.005 ± 0.073`, calib `−0.012 ± 0.135 bp/d`) and `−1.518 bp/d` (`t −32.81`) desk net in dev, cleanly decomposing H1's `−1.894 bp/d` into turnover cost plus `−0.342 bp/d` of wrong-sign gross alpha.
- **Flow beyond price (C1 applied)**: price-momentum counterpart (`sign(r_5)` at `|r_5| ≥ q_80`) loses even more gross than H1 (dev `−0.429 bp/d, t −7.67`, desk `−2.043 bp/d`; val `−0.514 bp/d, t −5.27`; calib `−0.626 bp/d, t −4.04`). Joint predictive regressions (`fwd_5_bp ~ const + I_5 + ret_5_bp`, day-clustered SEs) confirm flow adds negative predictability beyond past returns: dev `b_I = −0.00671 (t = −3.76)` alongside `b_r = −0.02186 (t = −5.56)` (non-overlapping 5m `t_I = −2.50`); val `b_I = −0.00587 (t = −2.44)`. In calibration, true aggressor `I_5` shows 2×–9× steeper negative flow-beyond-price slopes than tick-rule `I_5`, strongest on **UB (`t = −3.57`), ZB (`t = −3.28`), ZF (`t = −2.81`), and TN (`t = −2.10`)** (Figure 1, right).

---

### (e) Data problems

Audit of 11.2M `bars_1m`/`tickflow_1m` rows and 0.94M `flow_1m` rows found 0 duplicate keys, 0 unsorted timestamps, 0 OHLC violations, and 100.00% volume reconciliation (`buy + sell + unsigned == bars.volume`), alongside six concrete hygiene items:

1. **`flow_1m` NULLs on one-sided minutes**: DuckDB emits `NULL` when an aggressor side has zero trades in a minute (2,465–8,517 rows/root per side; 3–46 rows/root pure `side='N'`; unsigned share `0.55%` UB to `1.84%` ZF). Filling `NaN → 0.0` before summing recovers pure one-sided minutes.
2. **Back-filled `ZTH9` tick in `instruments.parquet`**: `ZTH9` (`instrument_id 75896`) lists `min_price_increment = 1/256` across `2018-06-17..2019-03-29`, whereas actual `ZTH9` trades show 0 odd `1/256` closes before Monday `2019-01-14` (CME's tick-cut date), halving ZT's literal 1-tick stress on 29 days (`2018-11-30..2019-01-11`).
3. **Degraded outage days (`2020-02-27`, `2020-02-28`)**: 18 regular days are flagged `degraded` in `dataset_condition.parquet`; `2020-02-27` (ZN stops `13:19`) and `2020-02-28` (`08:59→15:00` 6-hour outage) have severe NY gaps. Excluding all 18 degraded days leaves H1 unchanged (`−1.895` dev, `−1.806` val).
4. **Tick-rule `|I_1| = 1` saturation**: zero-tick carry-forward makes `15.1%` (ZN) to `61.5%` (ZT) of dev minutes 100% one-sided vs `2.8%–11.2%` under true aggressor flow.
5. **Boundaries & dtypes**: `2010-06-07` is absent (first day `2010-06-08`); `2014-10-03` and `2025-11-28` are already absent; `bars_1m.ts` is `ns` UTC while flow tables are `us` UTC.
6. **Trade-bar fill proxy**: `open[t]` is a first trade price, not a mid-quote, making C2's `+1m` delayed entry and `0→1m` vs `1→h` split essential to separate bounce from multi-minute reversion.

---

### (f) Round-1 exploratory ledger & structural gap to Sharpe 2–3

For C4 accounting, Round 1 scanned **34,714** development-only exploratory variants across two pilot scans (**2,772** reproduced deterministically in `study.py`; cumulative study total `35,099` including Round 2's 40 variants). At strict USD 3k DV01 per order, DV01-neutral curves earned `0` positive net cells (best dev `2s10s_ZN-ZT|L30|h30|z3.0|fade`: `−0.0161 bp/d, t −1.68`), while strip-wide signed volume (`ZF|csvz5|L10|h10|z3.0|no_fomc_settle`) reached dev `+0.0612 bp/d (+$184/d, t +4.62, SR +1.59)` and motivated Round 2's pre-declared OFI-1b and OFI-1F families.

**Why aggressive 1-minute order-flow trading cannot reach Sharpe 2–3**: gross multi-minute reversion after extreme broad sweeps is only `+0.05` to `+0.17 bp/trade` on `0.5–2.4` trades/day. Paying aggressive desk crossing costs consumes half to nearly all of the post-1m gross edge out of sample, capping realistic OOS Sharpe around `0.3–0.6` (tens of USD/day at USD 3k DV01). Reaching higher Sharpe with order flow requires **(i) passive limit-order liquidity provision** (earning rather than paying the spread during extreme true-aggressor sweeps, simulated on `tbbo`/`mbp-10` with queue priority) and **(ii) conditioning true aggressor flow on order-book depth (`mbp-10`)** rather than trading 1-minute trade bars aggressively.

---

### (g) Plain-language summary

Five-minute trade-flow imbalance in US Treasury futures does not continue — it reverses slightly as market makers absorb aggressive sweeps — so the pre-registered continuation strategy loses roughly $5,400–$5,700 a day across 2010–2026 even after removing FOMC statement windows, and is rejected. In Round 2, testing 20 pre-declared rules built to fade rare, broad 10-minute sweeps across all five Treasury futures produced one tick-rule design (`B13`, fading broad 3-sigma sweeps in 5-year notes) that clears the Amendment-1 gate (+$177/day, Sharpe 1.66 in 2010–2018; +$59/day, Sharpe 0.46 in 2019–2022, surviving a one-minute entry delay), though it fails one-tick stress and breaks down on 2025–2026 tick-rule data. Using true trade-aggressor flow in 2025–2026 fixes the signal's direction — the pre-declared rule `F14` (fading extreme 5-minute strip-wide true imbalance in a ZF/ZB/UB basket) earns +$112/day (Sharpe 0.91, t 0.83) and is locked for the single forward holdout in late 2026 — yet neither rule can come close to a Sharpe 2–3 standalone desk target under aggressive execution costs.
