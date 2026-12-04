# DESK-1 Independent Review (Gemini): Can Any Studied Signal Make Money at the Desk's Real Execution Cost?

**Artifacts:** [`review.py`](review.py) · [`results.json`](results.json) (deterministic, causal, holdout-free, zero cost parameters written)

---

## Plain-Language Bottom Line (For the Desk Owner)

**Short answer: Yes for one signal (`EOM-1`), a cautious low-weight maybe for one (`FOMC-1 H1`), a skeptical front-end-only maybe for one (`AUC-1`), and no for the rest (`GK-112` fade, `GK-112C` standalone ride, `AUC-1` long-end `UB`, and `FOMC-1 H2`).**

Lower execution costs change the answer unevenly across the four studies because **transaction costs were never the only reason signals failed**:

1. **`EOM-1` (month-end duration bid) — YES.** Even under conservative research costs, month-end buying survived development, validation, and the 2022–2026 holdout (`FINAL.md`). At the desk's cost—which is genuinely achievable on calm afternoon 14:00–15:00 fills—it becomes materially cleaner and **unlocks two new sleeves that were previously uneconomic**: (a) front-end `ZT` (`ZT 3d 15:00` inverse-vol scaled hits annualised Sharpe `+1.77` dev / `+1.61` val and is the **only** design across all 724 tested variants to clear a `0.95` Deflated Sharpe Ratio), and (b) a **duration-neutral `2s5s10s` belly fly** (long `ZF` vs `0.5 ZT + 0.5 ZN`, Holm `p = 0.010`, dev `t = +3.58`, val `t = +1.23`) that captures the 5-year hump in month-end demand without carrying the bond bear-market exposure that hurt outright `ZN` in 2022–2026. At 25% of calm top-of-book depth, an equal-DV01 4-contract 5-day month-end basket (`31.2k` DV01) projects `+$1.22M/yr` (dev) / `+$862k/yr` (val) with `~$711k–$889k` annual SD (roughly `$350k–$500k/yr` if post-2022 attenuation persists).
2. **`FOMC-1 H1` (FOMC-window drift) — MAYBE (small sleeve only); `FOMC-1 H2` (press conference) — NO.** `H1` already passed its untouched 2023–2026 holdout (`+22.53 pbps` at desk `1k`, `t = +1.29`), and calm `15:00` fills two days before and one day after the meeting easily achieve the desk's passive-first cost. **However**, `0/116` FOMC-1 variants pass Holm, power is structurally thin at 8 meetings a year (annual USD standard deviation is `1.1x–3.8x` expected annual P&L), and profits concentrate in Fed easing turns (`2011-08`, `2023-12`, `2024`; `2025` flat, `2026` negative). `H2` is completely dead even at desk cost (primary validation `-1.30 pbps`, `t = -0.40`; best dev H2 loses `-0.83 bp` on validation after the 2022 correlation sign flip).
3. **`AUC-1` (Treasury auction price pressure) — MAYBE (skeptical, front-end `2y/3y/5y` only); long-end `UB` — NO.** On pre-July-2024 data, desk cost rescues primary `AUC-1` from flat/negative to positive (`+0.364 bp`, `t = +2.49` dev; `+0.227 bp`, `t = +1.23` val), and `3/258` variants pass Holm—led by front-end `2y/3y/5y` (`ZT/ZF`, `12:00–12:59` and `13:05–14:05`, dev `t = +4.65`, Holm `p = 0.0004`; val `t = +1.19`). **Two severe caveats prevent a "yes":** first, `AUC-1b` (`5/10/20/30y -> UB`) already **failed its untouched post-July-2024 holdout on gross returns (`+0.028 bp`, `t = +0.12`, `FINAL.md`)**, and even front-end `2y/3y/5y` already faded in `2022–2024-07` (`+0.091 bp`, `t = +0.26`, hit `45.7%`); second, front-end `ZT/ZF` turns sharply negative (`-0.38 bp`, `t = -6.30`) if forced to cross 1 tick, and 1-second passive limit backtests show post-auction `13:05` fills suffer adverse selection. Paper-log fresh `2y/3y/5y` auctions before risking capital; retire long-end `UB`.
4. **`GK-112` (08:30 ET BLS releases) — NO for Fade; NO for standalone Ride (`GK-112C`).** Fade has the wrong sign in every contract, era, and regime even at desk cost (`ZN` dev `-3.68 pbps`, `t = -2.65`), and passive overshoot fade still loses money (`-0.10 bp` dev / `-0.15 bp` val). Desk cost does lift 30-minute large-shock continuation (`ride_basket4_h30_k2`) to dev `+0.104 bp/ev` (`t = +2.33`), **but** `0/246` variants pass Holm (`DSR = 0.122`), validation is weak (`+0.062 bp`, `t = +0.53`, negative in `2020–2021`), and our 1-second passive-entry simulations **prove empirically that resting passively at `08:31:01` suffers brutal adverse selection** (short-hold `ZN` drops from `+0.075` to `+0.016 bp` dev and `-0.137 bp`, `t = -1.71` val under 15s passive-then-chase). Under realistic aggressive-entry cost and Tier-1 post-release top-of-book depth (`20–25%` of normal), capacity caps at `6.1k` DV01 (`$19k–$32k/yr`, SD `$43k–$77k`). Do **not** burn the clean `2024-01..2025-07` holdout on standalone `GK-112C`; use `|z_bar| >= 2` only as a 30-minute adverse-selection avoidance gate.

*(Note: `ZQ-1` is STIR / Fed Funds futures with no desk cost table and is out of scope here.)*

### Summary Comparison Across All Four Signals

| Signal | Pre-Reg Primary Desk `1k` (Dev / Val) | Best Dev-Selected Design (`n_searched`) | Best Design Dev / Val at Desk `1k` (`mean_net_bp`, `nw_t`, `SR_ann`) | Multiple Testing (`Holm 1s` / `DSR`) | Realistic Depth-Capped Size & Expected Annual P&L (`dev` / `val` ± SD) | Execution Realism at Desk Algo | Verdict |
|---|---|---|---|---|---|---|---|
| **EOM-1** | `ZN` 3d 15:00: `+18.49 pbps` (`t=4.45`) / `+16.94` (`t=2.03`); *HO `+7.27` (`t=1.08`)* | **`prereg_ZF_5d_1500`** (by `t`, `N=104`) · **`prereg_basket4_5d_1500`** (by USD) · **`ZT_3d_15_vol_scaled`** (by SR/DSR) | `ZF 5d`: `+3.95` (`+5.26`, `1.57`) / `+3.02` (`+2.43`, `1.41`)<br>`basket4 5d`: `+3.31` (`+4.89`, `1.39`) / `+2.34` (`+2.21`, `1.23`)<br>`ZT vol`: `+2.06` (`+4.63`, `1.77`) / `+2.04` (`+3.86`, `1.61`) | `55/104` Holm<br>`ZF 5d`: `7.6e-6` / `0.815`<br>`ZT vol`: `1.6e-4` / **`0.950`** | `ZF 5d` (`7.8k`): `$367k` / `$280k` (`±$200k–$236k`)<br>`basket4 5d` (`31.2k`): `$1.22M` / `$862k` (`±$711k–$889k`)<br>`ZT vol` (`3.1k` base): `$76k` / `$74k` (`±$43k–$46k`) | **Achievable** (calm 14:00–15:00 TWAP/passive; survives `1.5x` crossing) | **`yes`** |
| **FOMC-1 H1** | `ZN` `T-1..T+1`: `+11.03 pbps` (`t=1.15`) / `+12.24` (`t=1.11`); *HO `+22.53` (`t=1.29`)* | **`h1_ZN_T1_T1_no_bls_collision`** (by `t`, `N=116`) · **`prereg_H1_basket4_T-2..T+2`** (by USD) · **`h1_basket_all5_T1_T`** (all-meeting) | `ZN no-BLS`: `+3.33` (`+1.64`, `0.76`) / `+0.99` (`+0.50`, `0.28`)<br>`all5 T-1..T`: `+1.17` (`+1.51`, `0.53`) / `+1.66` (`+1.57`, `0.93`) | `0/116` Holm<br>`DSR=0.161` (`0.652` H1-only) | `ZN no-BLS` (`fitted max`): `$379k` / `$132k` (`±$511k`)<br>`all5 T-1..T` (`31.1k`): `$286k` / `$407k` (`±$446k–$550k`) | **Achievable** (calm 15:00 fills; survives `1.5x` crossing) | **`maybe`** *(small sleeve)* |
| **AUC-1** | Set P 180m/180m: `+0.364 bp` (`t=2.49`) / `+0.227` (`t=1.23`); *HO AUC-1b UB gross `+0.028`* | **`pool_front_2_3_5_both_60_5_60`** (by `t`, `N=258`) · **`pool_basket4_5_10_20_30_fast`** (by USD) | `front 2/3/5y`: `+0.274` (`+4.65`, `1.40`) / `+0.227` (`+1.19`, `0.65`)<br>`basket4`: `+0.423` (`+2.98`, `1.02`) / `+0.517` (`+3.16`, `1.44`) | `3/258` Holm<br>`front`: `0.0004` / `0.084` | `front 2/3/5y` (`2.6k` ev / `7.8k` calm): `$19k–$56k` / `$15k–$43k`<br>`basket4` (`10.5k` ev): `$142k` / `$231k` (`±$147k–$170k`) | **Fragile** (`13:05` adverse selection; `front` loses `-0.38 bp` at 1-tick crossing) | **`maybe`** *(front-end only; long-end **`no`**)* |
| **GK-112 Ride (`GK-112C`)** | `ZN +z1 30m`: `+2.76 pbps` (`t=2.00`) / `+0.18` (`t=0.06`)<br>`ZN +z1 3m`: `+1.25 pbps` (`t=1.35`) / `+0.27` (`t=0.17`) | **`ride_basket4_h30_k2`** (by `t`, `N=246`) · **`ride_ZN_h30_k2`** (by USD) | `basket4 h30`: `+0.104/ev` (`+2.33`, `0.76`) / `+0.062` (`+0.53`, `0.26`)<br>`ZN h30`: `+0.106/ev` (`+2.27`, `0.73`) / `+0.041` (`+0.33`, `0.17`) | `0/246` Holm<br>`DSR=0.122` | `basket4 h30` (`6.1k` T1 cap): `$32k` / `$19k` (`±$43k–$77k`)<br>`ZN h30` (`7.1k` T1 cap): `$37k` / `$13k` (`±$52k–$91k`) | **Not achievable at `08:31:01`** (1s passive entry suffers severe adverse selection; mixed cost `t=1.84` dev / `0.32` val) | **`no`** *(standalone)* |
| **GK-112 Fade** | `ZN -z1 30m`: `-3.68 pbps` (`t=-2.65`) / `-1.17` (`t=-0.39`) | None positive | All 216 pre-reg cells fail Holm; passive overshoot fade `-0.10` / `-0.15 bp` | `0/216` Holm | `$0` (negative gross) | N/A (gross negative) | **`no`** |
| **FOMC-1 H2** | `ZN` regime `P+60`: `+5.57 pbps` (`t=1.46`) / `-1.30` (`t=-0.40`) | `prereg_H2_ZT_follow_P90` (dev `t=2.14`) | `+0.985` (`+2.14`, `0.69`) / **`-0.827` (`-1.04`, `-0.39`)** | `0/47` Holm<br>`DSR=0.348` | `-$12k` to `-$64k/yr` on val at dev size | **Not achievable at `P`** (live Chair Q&A jump risk) | **`no`** |

---

## Methodology, Confidentiality & Empirical Liquidity Caps

- **Data & holdout discipline:** [`review.py`](review.py) reads exclusively from `USTALPHA_DATA_DIR` (`data/review/desk1`), which contains only the holdout-removed extracts (`gk112`, `auc1`, `eom1`, `fomc1`) and `desk_cost.toml`. Holdout results quoted above come solely from the published `FINAL.md` files and are explicitly flagged. All 120 new variants (30 per signal) were **declared in this file prior to executing `review.py`**, evaluated strictly on each study's pre-registered `development` window for selection, and reported alongside `validation` (*already seen in prior rounds—never clean out-of-sample evidence*).
- **Confidentiality:** No parameter of `desk_cost.toml` (`c1`, `c2`, `dv01_min_k`, or per-size instrument cost) is written to `review.py`, `results.json`, or `REPORT.md`. An automated fail-closed guard (`assert_no_cost_leak`) verifies `results.json` on every run.
- **Units & statistics:** Yield-equivalent bp (`_bp` = `_pbps / D` with fixed CTD durations `ZT 1.9, ZF 4.1, ZN 6.3, TN 8.4, ZB 13.5, UB 18.5`), price bps (`_pbps`), USD (`_usd`), and order DV01 in USD thousands (`_dv01_k`). Newey-West `t` follows each study's pre-registered lag (`lag = 1` for `GK-112`; Bartlett automatic lag `floor(4*(n/100)^(2/9))` for `AUC-1`, `EOM-1`, `FOMC-1`). Primary selection rule: highest development net NW `t` at `1k` DV01 among variants with `n_trades_dev >= 25`; highest development expected annual USD P&L at depth-capped optimal size is reported alongside. Holm-Bonferroni (`one-sided` for directional rules, `two-sided` also logged) and Bailey & López de Prado (2014) Deflated Sharpe Ratio (`DSR`, cross-sectional variance of trial per-event Sharpes) cover every signal's full family (`pre-registered + 30 new`).
- **Empirical top-of-book depth caps (`gk112/spreads.parquet`, 735,271 1-second BBO rows, `2025-12-03..2026-11-17`):** We cap realistic single-clip order size at **25% of median min-side displayed top-of-book DV01** (`min(bid_sz_00, ask_sz_00) * dv01_per_contract`), intersected with each instrument's fitted cost-curve range:

| Root | Calm Morning `08:50–09:05` Median Min-TOB (`_dv01_k`) | 25% Calm Cap (`_dv01_k`) | All-Release `08:31–08:32` Median Min-TOB (`_dv01_k`) | 25% Event Cap (`_dv01_k`) | Tier-1 (`empsit/cpi`) `08:31–08:32` Median Min-TOB (`_dv01_k`) | 25% Tier-1 Cap (`_dv01_k`) | Tier-1 `08:31–08:32` Mean Spread (`ticks`) / `>1t` |
|---|---:|---:|---:|---:|---:|---:|---:|
| `ZT` | `24.84` | `6.21` | `7.76` | `1.94` | `4.48` | `1.12` | `1.053` (`5.3%`) |
| `ZF` | `31.22` | `7.81` | `10.51` | `2.63` | `6.11` | `1.53` | `1.017` (`1.7%`) |
| `ZN` | `113.78` | `28.44` | `45.46` | `11.36` | `28.30` | `7.08` | `1.001` (`0.1%`) |
| `TN` | `37.65` | `9.41` | `11.98` | `2.99` | `7.17` | `1.79` | `1.037` (`3.7%`) |
| `ZB` | `69.85` | `17.46` | `29.48` | `7.37` | `18.11` | `4.53` | `1.010` (`1.0%`) |
| `UB` | `48.08` | `12.02` | `16.48` | `4.12` | `9.83` | `2.46` | `1.026` (`2.6%`) |

*Takeaway:* Within one minute after a payroll or CPI release, displayed TOB depth falls to **18–26% of calm depth** across all six contracts (`ZT` drops to `4.5k` DV01, `ZF` `6.1k`, `UB` `9.8k`), confirming why urgent event trades face tight single-clip liquidity caps while patient 3–5 day holds (`EOM-1`, `FOMC-1 H1`) can slice passively into calm depth up to the cost curve's fitted ceiling.

- **Programmatic causality self-checks (all passed in `review.py`):** Future bar corruption leaves `GK-112` signals and passive fills bit-identical (`True`, `True`), `AUC-1` base causality passes (`True`), `EOM-1` trailing 20d trend/vol is invariant to bars `>= 15:00` on entry day (`True`), and `FOMC-1` H1/H2 self-checks pass (`True`, `True`).

---

## 1. GK-112 — 08:30 ET BLS Releases (Fade and Ride)

### 1.1 Pre-Registered Primary & Ride Mirror at Desk Cost (`ZN`, continuous `|s| = |z_1|`, `d = 1s`)

| Specification (`ZN`, per eligible event) | Cost Tier | Dev `n` (`n_tr`) | Dev `mean_net_pbps` (`_bp`) | Dev `nw_t` | Dev `SR_ann` | Val `n` (`n_tr`) | Val `mean_net_pbps` (`_bp`) | Val `nw_t` | Val `SR_ann` |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **Primary Fade** (`s = -z1`, `h = 30m`) | Desk `1k` | 465 (420) | `-3.682` (`-0.584`) | `-2.65` | `-0.87` | 207 (190) | `-1.172` (`-0.186`) | `-0.39` | `-0.19` |
| Primary Fade (`s = -z1`, `h = 30m`) | Desk `10k` | 465 (420) | `-3.991` (`-0.633`) | `-2.86` | `-0.94` | 207 (190) | `-1.503` (`-0.239`) | `-0.50` | `-0.25` |
| Primary Fade (`s = -z1`, `h = 30m`) | Research | 465 (420) | `-5.434` (`-0.863`) | `-3.86` | `-1.26` | 207 (190) | `-3.093` (`-0.491`) | `-1.03` | `-0.50` |
| **Ride Mirror** (`s = +z1`, `h = 30m`) | Desk `1k` | 465 (420) | `+2.761` (`+0.438`) | `+2.00` | `+0.65` | 207 (190) | `+0.183` (`+0.029`) | `+0.06` | `+0.03` |
| Ride Mirror (`s = +z1`, `h = 30m`) | Desk `10k` | 465 (420) | `+2.452` (`+0.389`) | `+1.78` | `+0.58` | 207 (190) | `-0.148` (`-0.023`) | `-0.05` | `-0.02` |
| Ride Mirror (`s = +z1`, `h = 30m`) | Research | 465 (420) | `+1.008` (`+0.160`) | `+0.74` | `+0.24` | 207 (190) | `-1.737` (`-0.276`) | `-0.58` | `-0.29` |
| **GK-112C 3m Ride** (`s = +z1`, `h = 3m`) | Desk `1k` | 465 (420) | `+1.250` (`+0.198`) | `+1.35` | `+0.46` | 207 (190) | `+0.270` (`+0.043`) | `+0.17` | `+0.09` |
| GK-112C 3m Ride (`s = +z1`, `h = 3m`) | Desk `10k` | 465 (420) | `+0.942` (`+0.150`) | `+1.02` | `+0.34` | 207 (190) | `-0.061` (`-0.010`) | `-0.04` | `-0.02` |
| GK-112C 3m Ride (`s = +z1`, `h = 3m`) | Research | 465 (420) | `-0.502` (`-0.080`) | `-0.55` | `-0.18` | 207 (190) | `-1.651` (`-0.262`) | `-1.09` | `-0.57` |

**Finding:** Lowering cost cannot fix the wrong sign on Fade (`-3.68 pbps` dev / `-1.17 pbps` val at desk `1k`). On Ride, desk `1k` turns development positive (`+2.76 pbps`, `t = +2.00` at 30m; `+1.25 pbps`, `t = +1.35` at 3m), **but validation is dead flat at `1k` (`+0.03`–`+0.04 bp`, `t <= +0.17`) and negative at `10k`**.

### 1.2 Search Over 246 Variants (`216` Pre-Registered Fade + `30` Pre-Declared New)

All 30 new variants (Blocks A–E, declared prior to execution):
- **Block A (12, core continuation):** `ride_ZN_h3_cont`, `ride_ZN_h3_k1`, `ride_ZN_h3_k2`, `ride_ZN_h1_k1`, `ride_ZN_h5_k1`, `ride_ZN_h15_k1`, `ride_ZN_h30_k2`, `ride_ZT_h3_k1`, `ride_ZF_h3_k1`, `ride_ZB_h3_k1`, `ride_UB_h3_k1`, `ride_UB_h3_k2`.
- **Block B (4, cross-curve equal-DV01 baskets):** `ride_basket4_h3_k1`, `ride_basket4_h3_k2`, `ride_basket4_h30_k2`, `ride_basket5_all_h3_k1`.
- **Block C (4, DV01-neutral curve spreads):** `curve_ride_2s10s_h3_k1`, `curve_ride_2s10s_h30_k1`, `curve_ride_5s30s_h3_k1`, `curve_fade_2s10s_h30_k1`.
- **Block D (5, known-at-entry filters & formation):** `ride_ZN_h3_k1_tier1`, `ride_basket4_h3_k1_tier1`, `ride_ZN_h3_k1_eff06`, `ride_ZN_h3_k1_unanimous`, `ride_ZN_form30s_h3_k1`.
- **Block E (5, causal 1s-bar passive limit-order entry):** `passive_ride_ZN_h3_k1_W30`, `passive_ride_ZN_h30_k2_W60`, `passive_chase_ride_ZN_h3_k1_W15`, `passive_fade_ZN_h30_k2_W60`, `passive_ride_basket4_h30_k2_W60`.

**Multiple-testing result (`N = 246`, `var_trial_sharpes = 0.00312`):** **`0 / 246` variants survive Holm-Bonferroni at `alpha = 0.05` (minimum Holm `p = 1.000`).**

| Rank / Role | Variant ID | Dev `n_tr` | Dev `mean_net_bp` (per ev) | Dev `nw_t` | Dev `SR_ann` | Val `n_tr` | Val `mean_net_bp` (per ev) | Val `nw_t` | Val `SR_ann` | `Holm 1s` | `DSR(246)` |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Best by `t`** | **`ride_basket4_h30_k2`** | 131 | `+0.104` (`+0.370/tr`) | **`+2.33`** | `+0.76` | 63 | `+0.062` (`+0.204/tr`) | `+0.53` | `+0.26` | `1.000` | `0.122` |
| **Best by USD** | **`ride_ZN_h30_k2`** | 119 | `+0.106` (`+0.416/tr`) | `+2.27` | `+0.73` | 62 | `+0.041` (`+0.136/tr`) | `+0.33` | `+0.17` | `1.000` | `0.096` |
| #3 (passive 30m) | `passive_ride_ZN_h30_k2_W60` (`fr=72%`) | 86 | `+0.085` | `+2.08` | `+0.67` | 36 | `-0.064` | `-0.66` | `-0.32` | `1.000` | `0.062` |
| #4 (short hold) | `ride_ZN_h3_k1` | 234 | `+0.075` | `+1.74` | `+0.58` | 109 | `-0.060` | `-0.75` | `-0.38` | `1.000` | `0.036` |
| #11 (long-end 3m) | `ride_UB_h3_k2` | 131 | `+0.036` | `+1.51` | `+0.50` | 64 | `+0.057` | `+1.06` | `+0.54` | `1.000` | `0.031` |
| Curve spread | `curve_ride_2s10s_h3_k1` | 205 | `-0.024` | `-0.96` | `-0.32` | 102 | `-0.065` | `-1.19` | `-0.61` | `1.000` | `0.000` |
| Curve fade | `curve_fade_2s10s_h30_k1` | 205 | `-0.024` | `-0.57` | `-0.19` | 102 | `-0.104` | `-1.53` | `-0.77` | `1.000` | `0.000` |
| Passive 3m cancel | `passive_ride_ZN_h3_k1_W30` (`fr=79%`) | 184 | `+0.028` | `+0.70` | `+0.23` | 81 | **`-0.164`** | **`-2.16`** | `-1.11` | `1.000` | `0.002` |
| Passive 3m chase | `passive_chase_ride_ZN_h3_k1_W15` (`fr=100%`) | 234 | `+0.016` | `+0.36` | `+0.12` | 109 | **`-0.137`** | **`-1.71`** | `-0.88` | `1.000` | `0.001` |
| Passive basket | `passive_ride_basket4_h30_k2_W60` (`fr=82%`) | 125 | `+0.044` | `+1.11` | `+0.36` | 58 | **`-0.105`** | `-1.10` | `-0.56` | `1.000` | `0.009` |
| Passive fade | `passive_fade_ZN_h30_k2_W60` (`fr=66%`) | 79 | `-0.097` | `-2.40` | `-0.76` | 39 | `-0.148` | `-1.49` | `-0.77` | `1.000` | `0.000` |

*Subperiod stability of `ride_basket4_h30_k2` at desk `1k`:* `2010–2014` `+0.128 bp/ev` (`t = +1.83`), `2015–2019` `+0.085` (`t = +1.47`), `2020–2021` **`-0.095` (`t = -1.10`)**, `2022–2023` `+0.218` (`t = +1.02`). Curve spreads (`2s10s`, `5s30s`), `ZT`/`ZF` short holds, Tier-1 filters, efficiency filters, and 30s formation all fail to hold on validation.

### 1.3 Sizing (`ride_basket4_h30_k2` & `ride_ZN_h30_k2`)

| Design | Cap Regime | Optimal `order_dv01_k` | Dev Expected P&L / Trade (`_usd`) ± SD | Dev Expected P&L / Year (`_usd`) ± SD | Val Expected P&L / Year at Dev Size (`_usd`) ± SD |
|---|---|---:|---:|---:|---:|
| `ride_basket4_h30_k2` | Fitted range cap | `36.40` *(binds)* | `+$11,720 ± $66,671` | `+$169,260 ± $253,369` | `+$91,274 ± $457,939` |
| `ride_basket4_h30_k2` | 25% All-release TOB cap | `10.51` *(binds)* | `+$3,753 ± $19,258` | `+$54,197 ± $73,186` | `+$32,260 ± $132,276` |
| **`ride_basket4_h30_k2`** | **25% Tier-1 TOB cap** | **`6.11`** *(binds)* | **`+$2,216 ± $11,184`** | **`+$31,999 ± $42,502`** | **`+$19,318 ± $76,818`** |
| **`ride_ZN_h30_k2`** | **25% Tier-1 TOB cap** | **`7.08`** *(binds)* | **`+$2,789 ± $14,389`** | **`+$36,587 ± $52,118`** | **`+$12,861 ± $90,945`** |

### 1.4 Execution Realism (Can the Passive-First Algo Get Desk Cost at `08:31:01`?)

**No—and Block E proves why empirically on 1-second bars.** Immediately after a `|z| >= 2` macro surprise, order flow is heavily one-sided in the exact direction continuation wants to trade, while top-of-book depth is one-quarter of normal. Resting passively at `P_1` gets filled disproportionately on *failed breakouts* while missing or chasing runaway continuations:
- On `ZN` 3m (`k=1`), resting passively for `15s` and then chasing (`passive_chase_ride_ZN_h3_k1_W15`) cuts development net by **79%** (`+0.075 -> +0.016 bp`) and flips validation to **`-0.137 bp` (`t = -1.71`)**.
- On `basket4` 30m (`k=2`), resting passively at `P_1` for `60s` cuts development from `+0.104` to `+0.044 bp` (`t = +1.11`) and flips validation from `+0.062` to **`-0.105 bp` (`t = -1.10`)**.

Realistic cost assumption for `ride_basket4_h30_k2`: **aggressive entry crossing at least half a spread at `08:31:01` + calm passive desk exit at `09:01:01` (`mixed_aggr_entry_desk_exit`)**, with 1-tick crossing as stressed floor:

| Execution Regime (`ride_basket4_h30_k2`) | Dev `mean_net_bp` (per ev / per tr) | Dev `nw_t` | Dev `SR_ann` | Val `mean_net_bp` (per ev / per tr) | Val `nw_t` | Val `SR_ann` |
|---|---:|---:|---:|---:|---:|---:|
| Desk `1k` (optimistic floor) | `+0.104` / `+0.370` | `+2.33` | `+0.76` | `+0.062` / `+0.204` | `+0.53` | `+0.26` |
| Desk at Tier-1 depth size (`6.1k`) | `+0.102` / `+0.363` | `+2.29` | `+0.74` | `+0.060` / `+0.197` | `+0.51` | `+0.25` |
| **Mixed (aggr. entry + desk exit — realistic)** | **`+0.082` / `+0.290`** | **`+1.84`** | **`+0.60`** | **`+0.037` / `+0.123`** | **`+0.32`** | **`+0.16`** |
| Crossing 1 full tick RT | `+0.061` / `+0.217` | `+1.38` | `+0.45` | `+0.015` / `+0.049` | `+0.13` | `+0.06` |
| Crossing `1.5x` spread RT | `+0.039` / `+0.139` | `+0.89` | `+0.29` | `-0.009` / `-0.030` | `-0.08` | `-0.04` |

### 1.5 Verdict — GK-112
- **Fade:** **`no`**. Wrong sign across the entire curve even at desk cost and with passive overshoot entry.
- **Ride (`GK-112C`):** **`no`** as a standalone desk trade. Even the development winner (`ride_basket4_h30_k2`) fails multiple testing (`DSR = 0.122`, Holm `1.00`), drops to `t = +1.84` dev / `t = +0.32` val under realistic aggressive-entry cost, and yields only `~$19k–$32k/yr` at Tier-1 depth caps. **Confirmation:** Do **not** spend the clean `2024-01..2025-07` holdout (Claude only) on current specifications; revisit only if consensus-surprise data or MBO queue models lift development `t >= 2.5` under realistic entry crossing. Keep `|z_bar| >= 2` solely as an execution/market-making conditioner (do not provide passive liquidity against large 08:30 shocks for 30 minutes).

---

## 2. AUC-1 — Treasury Auction Price Pressure

### 2.1 Pre-Registered Primary at Desk Cost (Set P: `{5:ZF, 7:ZN, 10:ZN, 20:ZB, 30:UB}`, 4 orders/auction, literal original tenor)

*(At `10k`, `UB` is capped at its fitted maximum; zero parameters disclosed.)*

| Cost Tier | Dev `n` | Dev `mean_net_bp` | Dev `nw_t` | Dev `SR_ann` | Val `n` | Val `mean_net_bp` | Val `nw_t` | Val `SR_ann` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **Desk `1k`** | 386 | **`+0.364`** | **`+2.49`** | **`+0.85`** | 317 | **`+0.227`** | **`+1.23`** | **`+0.56`** |
| **Desk `10k`** *(UB capped)* | 386 | `+0.274` | `+1.87` | `+0.64` | 317 | `+0.140` | `+0.76` | `+0.35` |
| Research cost (1 tick + `$2.50`/leg) | 386 | `+0.051` | `+0.35` | `+0.12` | 317 | `-0.094` | `-0.51` | `-0.23` |

**Finding:** Desk cost transforms historical (2010–2024) primary `AUC-1` from dead (`+0.05` / `-0.09 bp`) to positive across both windows (`+0.364 bp` dev, `+0.227 bp` val at `1k`), matching `desk_view_auc1.json` identically.

### 2.2 Search Over 258 Variants (`224` Grid + `4` Conditioners + `30` Pre-Declared New)

All 30 new variants (Blocks A–E, declared prior to execution, literal original tenor):
- **Block A (10, pooled multi-tenor & closest-contract):** `pool_P_ex7y_both_180_5_180`, `pool_P_ex7y_exmin_both_180_5_180`, `pool_all_incl_2y3y_both_180_5_180`, `pool_all_ex7y_both_180_5_180`, `pool_all_ex7y_fast_180_5_50`, `pool_all_ex7y_fast_60_5_50`, `pool_front_2_3_5_both_60_5_60`, `pool_front_2_3_5_both_180_5_50`, `pool_closest_5_10_20_30_fast`, `pool_ub_5_10_20_30_fast`.
- **Block B (6, single-leg pooled):** `pool_all_ex7y_pre180`, `pool_all_ex7y_pre120`, `pool_all_ex7y_pre60`, `pool_front_2_3_5_pre180`, `pool_all_ex7y_post2_30`, `pool_all_ex7y_post5_50`.
- **Block C (6, DV01-neutral auction-tenor vs wing RV spreads):** `rv_2y3y_vs_ub_both_180_5_50`, `rv_5y_vs_ub_both_180_5_50`, `rv_10y_vs_zt_both_180_5_50`, `rv_30y_vs_zt_both_180_5_50`, `rv_pool_wing_hedge_both_180_5_50`, `rv_pool_wing_hedge_pre180`.
- **Block D (4, basket, new-issue/reopening, ex-EOM):** `pool_basket4_5_10_20_30_fast`, `pool_P_ex7y_new_issue_only`, `pool_P_ex7y_reopen_only`, `pool_all_ex7y_ex_eom_fast`.
- **Block E (4, causal 1s-bar passive entry):** `passive_pool_P_pre180_W300`, `passive_pool_all_ex7y_fast_W300`, `passive_chase_pool_all_ex7y_fast_W180`, `passive_post_pool_all_ex7y_5_50_W120`.

**Multiple-testing result (`N = 258`, `var_trial_sharpes = 0.01359`):** **`3 / 258` variants survive Holm-Bonferroni at `alpha = 0.05`.**

| Rank / Role | Variant ID | Dev `n` | Dev `mean_net_bp` | Dev `nw_t` | Dev `SR_ann` | Val `n` | Val `mean_net_bp` | Val `nw_t` | Val `SR_ann` | `Holm 1s` | `DSR(258)` |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **#1 Best by `t`** | **`pool_front_2_3_5_both_60_5_60`** | 274 | `+0.274` | **`+4.65`** | **`+1.40`** | 169 | `+0.227` | `+1.19` | `+0.65` | **`0.0004`** | `0.084` |
| #2 *(HO failed!)* | `pool_ub_5_10_20_30_fast` | 290 | `+0.525` | `+3.82` | `+1.30` | 248 | `+0.538` | `+3.34` | `+1.36` | `0.017` | `0.030` |
| #3 (pre-reg #1) | `prereg_3y_ZT_both_L60_S5` | 93 | `+0.334` | `+3.82` | `+1.29` | 59 | `+0.244` | `+0.84` | `+0.34` | `0.017` | `0.702` |
| #7 (all ex-7y) | `pool_all_ex7y_fast_180_5_50` | 474 | `+0.337` | `+3.16` | `+1.20` | 354 | `+0.440` | `+2.62` | `+1.34` | `0.201` | `0.000` |
| #13 (best RV) | `rv_30y_vs_zt_both_180_5_50` | 101 | `+0.468` | `+3.04` | `+0.83` | 66 | `+0.049` | `+0.20` | `+0.08` | `0.292` | `0.171` |
| **#15 Best by USD** | **`pool_basket4_5_10_20_30_fast`** | 290 | `+0.423` | `+2.98` | `+1.02` | 248 | **`+0.517`** | **`+3.16`** | **`+1.44`** | `0.348` | `0.004` |
| Front pre-only | `pool_front_2_3_5_pre180` | 274 | `+0.134` | `+1.52` | `+0.52` | 169 | `+0.668` | `+3.38` | `+1.64` | `1.000` | `0.000` |
| RV 5y vs UB | `rv_5y_vs_ub_both_180_5_50` | 90 | `-0.078` | `-0.64` | `-0.19` | 63 | `+0.022` | `+0.08` | `+0.04` | `1.000` | `0.000` |
| Passive post 2m | `passive_post_pool_all_ex7y_5_50_W120` (`fr=57%`) | 474 | `+0.040` | `+0.86` | `+0.29` | 354 | **`-0.019`** | `-0.24` | `-0.13` | `1.000` | `0.000` |
| Passive chase | `passive_chase_pool_all_ex7y_fast_W180` (`fr=100%`) | 474 | `+0.178` | `+1.69` | `+0.65` | 354 | `+0.262` | `+1.60` | `+0.81` | `1.000` | `0.000` |

**Key structural discoveries & red flags:**
1. **Why curve RV spreads (`Block C`) fail:** Auction supply pressure transmits broadly along parallel duration (PC1) rather than staying isolated in the auctioned sector; hedging `5y` vs `UB` (`-0.078 bp`) or `10y` vs `ZT` (`-0.071 bp`) cancels out the concession.
2. **Subperiod decay on `pool_front_2_3_5_both_60_5_60`:** Steady through `2021` (`2010–2014`: `+0.284 bp`, `t = +3.08`; `2015–2018`: `+0.262 bp`, `t = +3.73`; `2019–2021`: `+0.352 bp`, `t = +2.22`), **then faded sharply in `2022–2024-07` (`+0.091 bp`, median `-0.230 bp`, `t = +0.26`, hit `45.7%`, SR `+0.22`)**—even before the post-July-2024 holdout!
3. **The post-July-2024 holdout warning (`AUC-1/FINAL.md`):** `pool_ub_5_10_20_30_fast` (ranked #2 above, dev `t = +3.82`, val `t = +3.34`) is the literal-tenor version of `AUC-1b`, which **collapsed to `+0.028 bp` gross (`t = +0.12`, `n = 109`) on the untouched `2024-08..2026-11` holdout**. While `2y/3y/5y` (`ZT/ZF`) was never tested on that holdout, the combination of `2022–2024` front-end softening and `2024–2026` long-end gross disappearance is a major structural warning.

### 2.3 Sizing (`pool_front_2_3_5_both_60_5_60` & `pool_basket4_5_10_20_30_fast`)

| Design | Cap Regime | Target / Eff. `order_dv01_k` | Dev Expected P&L / Auction (`_usd`) ± SD | Dev Expected P&L / Year (`_usd`) ± SD | Val Expected P&L / Year at Dev Size (`_usd`) ± SD |
|---|---|---:|---:|---:|---:|
| `pool_front_2_3_5_both_60_5_60` | Fitted range cap | `11.00` (`10.46` eff) | `+$2,770 ± $11,900` | `+$88,782 ± $67,366` | `+$67,667 ± $109,959` |
| `pool_front_2_3_5_both_60_5_60` | 25% Calm TOB cap | `7.81` (`6.73` eff) | `+$1,755 ± $8,054` | `+$56,238 ± $45,594` | `+$43,131 ± $69,516` |
| **`pool_front_2_3_5_both_60_5_60`** | **25% Event TOB cap** | **`2.63`** (`2.17` eff) | **`+$579 ± $2,661`** | **`+$18,566 ± $15,061`** | **`+$14,538 ± $22,201`** |
| `pool_basket4_5_10_20_30_fast` | 25% Calm TOB cap | `31.22` | `+$10,657 ± $75,069` | `+$361,554 ± $437,260` | `+$609,006 ± $503,602` |
| **`pool_basket4_5_10_20_30_fast`** | **25% Event TOB cap** | **`10.51`** | **`+$4,177 ± $25,281`** | **`+$141,702 ± $147,253`** | **`+$231,411 ± $169,594`** |

### 2.4 Execution Realism (Auction Close `12:59` & Results `13:05`)

Entries at `10:00`/`12:00` and exits at `13:55`/`14:05` occur in calm markets where desk passive-first cost is realistic. **By contrast, `12:59` (pre-close) and `13:05` (minutes after auction results) are high-imbalance event windows.** Block E confirms this directly: resting passively at `13:05` (`passive_post_pool_all_ex7y_5_50_W120`, `fr = 57%`) wipes out 75% of development post-leg edge (`+0.163 -> +0.040 bp`) and flips validation negative (`-0.019 bp`).

| Execution Regime | `pool_front_2_3_5_both_60_5_60` Dev (`_bp`, `t`, `SR`) | `pool_front_2_3_5_both_60_5_60` Val (`_bp`, `t`, `SR`) | `pool_basket4_5_10_20_30_fast` Dev (`_bp`, `t`, `SR`) | `pool_basket4_5_10_20_30_fast` Val (`_bp`, `t`, `SR`) |
|---|---:|---:|---:|---:|
| Desk `1k` | `+0.274` (`+4.65`, `1.40`) | `+0.227` (`+1.19`, `0.65`) | `+0.423` (`+2.98`, `1.02`) | `+0.517` (`+3.16`, `1.44`) |
| Desk at event depth cap | `+0.274` (`+4.64`, `1.40`) | `+0.225` (`+1.18`, `0.65`) | `+0.397` (`+2.80`, `0.96`) | `+0.492` (`+3.00`, `1.36`) |
| **Mixed (1 urgent side crosses half-spread)** | **`+0.111` (`+1.88`, `0.57`)** | **`+0.123` (`+0.65`, `0.35`)** | **`+0.326` (`+2.30`, `0.79`)** | **`+0.419` (`+2.56`, `1.16`)** |
| Crossing 1 full tick RT per leg | **`-0.376` (`-6.30`, `-1.89`)** | **`-0.184` (`-0.96`, `-0.53`)** | `+0.114` (`+0.80`, `0.28`) | `+0.203` (`+1.24`, `0.56`) |
| Crossing `1.5x` spread RT per leg | `-0.738` (`-12.23`, `-3.64`) | `-0.425` (`-2.22`, `-1.22`) | `-0.069` (`-0.49`, `-0.17`) | `+0.018` (`+0.11`, `0.05`) |

*Critical sensitivity:* Because `ZT` has tiny duration (`1.9`), **even one urgent aggressive side cuts `pool_front_2_3_5` net edge in half** (`+0.274 -> +0.111 bp`, `t = +1.88`), and crossing 1 tick kills it (`-0.376 bp`). It pays *only* if passive-first execution holds near the desk floor.

### 2.5 Verdict — AUC-1
- **Long-end `UB` / `AUC-1b`:** **`no`** (gross vanished on the post-July-2024 holdout).
- **Front-end `2y/3y/5y` (`ZT/ZF`) / broad `basket4`:** **`maybe` (skeptical)**. Pre-2024 evidence at desk cost is strong (`Holm p = 0.0004` on `front 2/3/5y`), and `2y/3y/5y` was never tested on the holdout—but post-2021 softening, the `AUC-1b` holdout failure, and extreme sensitivity to crossing costs forbid live capital. **Confirmation:** Live paper trading only over `>= 60–90` fresh `2y/3y/5y` auctions (2–3 years) measuring *both* whether gross pressure still exists post-2024 and actual OBI fills at `12:59`/`13:05`.

---

## 3. EOM-1 — Month-End Duration Bid

### 3.1 Pre-Registered Primary at Desk Cost (`ZN`, last 3 trading days, `15:00`, Round 2 amendments)

*(Published holdout `2022-07..2026-10` from `EOM-1/FINAL.md` shown for context: desk `1k` `+7.27 pbps`, `t = +1.08`, SR `+0.50`; research cost `+5.94 pbps`, `t = +0.88`.)*

| Cost Tier | Dev `n` | Dev `mean_net_pbps` (`_bp`) | Dev `nw_t` | Dev `SR_ann` | Val `n` | Val `mean_net_pbps` (`_bp`) | Val `nw_t` | Val `SR_ann` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **Desk `1k`** | 103 | **`+18.491`** (`+2.935`) | **`+4.45`** | **`+1.35`** | 41 | **`+16.945`** (`+2.690`) | **`+2.03`** | **`+1.05`** |
| **Desk `10k`** | 103 | **`+18.291`** (`+2.903`) | **`+4.40`** | **`+1.34`** | 41 | **`+16.745`** (`+2.658`) | **`+2.00`** | **`+1.04`** |
| Research cost | 103 | `+17.352` (`+2.754`) | `+4.17` | `+1.27` | 41 | `+15.853` (`+2.516`) | `+1.90` | `+0.98` |

Matches `desk_view_eom1.json` to the last printed digit.

### 3.2 Search Over 104 Variants (`70` Grid + `4` Conditioners + `30` Pre-Declared New)

All 30 new variants (Blocks A–E, declared prior to execution):
- **Block A (10, DV01-neutral curve & butterfly spreads):** `curve_flat_2s10s_3d_15`, `curve_flat_2s10s_5d_15`, `curve_flat_2s5s_3d_15`, `curve_flat_5s30s_3d_15`, `curve_flat_2s30s_3d_15`, `curve_steep_2s10s_3d_15`, `curve_steep_2s30s_3d_15`, `fly_2s5s10s_belly_long_3d_15`, `fly_2s5s30s_belly_long_3d_15`, `curve_flat_2s10s_1d_16`.
- **Block B (6, front-belly & all-curve baskets + causal inverse-vol):** `basket_front_ZT_ZF_3d_15`, `basket_front_ZT_ZF_5d_15`, `basket_belly_ZT_ZF_ZN_3d_15`, `basket_all5_3d_15`, `basket_all5_invvol_3d_15`, `basket_front_ZT_ZF_ZN_invvol_3d_15`.
- **Block C (6, sub-windows & intraday timing):** `ZT_E3_15_to_E_16`, `ZF_E3_15_to_E_16`, `ZN_E3_15_to_E_16`, `ZT_E2_only_15`, `ZF_E_11_to_16`, `ZN_E_11_to_16`.
- **Block D (5, causal trend, vol-scaling & ex-roll):** `ZN_3d_15_zt_trend_up`, `ZF_3d_15_zt_trend_up`, `ZT_3d_15_vol_scaled`, `ZF_3d_15_vol_scaled`, `ZF_3d_15_ex_roll_months`.
- **Block E (3, causal 60m TWAP & passive-chase on 1m bars):** `twap_ZF_3d_14_15`, `twap_ZT_3d_14_15`, `passive_chase_ZF_3d_14_15`.

**Multiple-testing result (`N = 104`, `var_trial_sharpes = 0.01907`):** **`55 / 104` variants survive one-sided Holm-Bonferroni at `alpha = 0.05` (`54` two-sided positive)!**

| Role / Design | Variant ID | Dev `n` | Dev `mean_net_bp` | Dev `nw_t` | Dev `SR_ann` | Val `n` | Val `mean_net_bp` | Val `nw_t` | Val `SR_ann` | `Holm 1s` | `DSR(104)` |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Best by `t`** | **`prereg_ZF_5d_1500`** | 103 | `+3.954` | **`+5.26`** | `+1.57` | 41 | `+3.019` | `+2.43` | `+1.41` | **`7.6e-6`** | `0.815` |
| **Best by USD** | **`prereg_basket4_5d_1500`** | 103 | `+3.307` | `+4.89` | `+1.39` | 41 | `+2.342` | `+2.21` | `+1.23` | **`4.8e-5`** | `0.645` |
| **Best by SR & DSR** | **`ZT_3d_15_vol_scaled`** | 102 | `+2.063` | `+4.63` | **`+1.77`** | 41 | `+2.039` | **`+3.86`** | **`+1.61`** | **`1.6e-4`** | **`0.950`** |
| Front basket 3d | `basket_front_ZT_ZF_3d_15` | 103 | `+2.624` | `+4.41` | `+1.59` | 41 | `+2.840` | `+3.15` | `+1.30` | `4.0e-4` | `0.828` |
| Front basket 5d | `basket_front_ZT_ZF_5d_15` | 103 | `+3.029` | `+4.92` | `+1.55` | 41 | `+2.721` | `+2.63` | `+1.41` | `4.5e-5` | `0.805` |
| Inv-vol all-5 3d | `basket_all5_invvol_3d_15` | 102 | `+2.434` | `+4.72` | `+1.52` | 41 | `+2.770` | `+3.19` | `+1.38` | `1.1e-4` | `0.791` |
| **Best RV (0 dur.)** | **`fly_2s5s10s_belly_long_3d_15`** | 103 | **`+0.635`** | **`+3.58`** | **`+1.08`** | 41 | **`+0.429`** | `+1.23` | `+0.73` | **`0.010`** | `0.374` |
| Curve 2s5s flat | `curve_flat_2s5s_3d_15` | 103 | `+1.091` | `+3.50` | `+0.96` | 41 | `+0.508` | `+0.66` | `+0.41` | `0.012` | `0.274` |
| Curve 5s30s flat | `curve_flat_5s30s_3d_15` | 103 | `-0.796` | `-1.59` | `-0.53` | 41 | `-0.940` | `-1.18` | `-0.56` | `1.000` | `0.000` |
| Intraday `E` only | `ZF_E_11_to_16` | 103 | `+0.501` | `+2.01` | `+0.77` | 42 | `+0.732` | `+2.42` | `+1.06` | `0.352` | `0.100` |
| 60m TWAP `ZF` | `twap_ZF_3d_14_15` | 103 | `+2.930` | `+4.41` | `+1.43` | 41 | `+3.006` | `+2.64` | `+1.22` | `4.0e-4` | `0.696` |
| 60m TWAP `ZT` | `twap_ZT_3d_14_15` | 103 | `+1.892` | `+4.04` | `+1.54` | 41 | `+2.329` | `+3.92` | `+1.24` | `0.002` | `0.804` |
| Passive-chase `ZF` | `passive_chase_ZF_3d_14_15` | 103 | `+2.902` | `+4.51` | `+1.42` | 41 | `+2.912` | `+2.59` | `+1.17` | `2.6e-4` | `0.686` |

**Three major economic discoveries unlocked by desk cost:**
1. **`ZT_3d_15_vol_scaled` clears Gate G5 (`DSR = 0.950`) and survives the 2021–2022 hiking onset.** Subperiods at desk `1k`: `2010–2014` `+2.86 bp` (`t = +4.83`, SR `2.37`), `2015–2018` `+1.17 bp` (`t = +2.26`, SR `1.10`), `2019–2020` `+2.54 bp` (`t = +4.27`, SR `2.35`), **`2021–2022-06` `+1.39 bp` (`t = +1.53`, SR `+0.96`, hit `61.1%`)**—whereas unscaled `ZF 5d` and `basket4 5d` dropped to `SR 0.38–0.41` during `2021–2022-06`. Causal inverse-volatility scaling automatically cuts DV01 during rate-hike turbulence.
2. **The month-end bid is hump-shaped, peaking in the 5-year belly (`ZF`), unlocking a duration-neutral butterfly.** `curve_flat_2s5s` is strongly positive (`+1.09 bp`, `t = +3.50`) while `curve_flat_5s30s` is negative (`-0.80 bp` dev / `-0.94 bp` val). Going **long `ZF` vs `0.5 ZT + 0.5 ZN`** (`fly_2s5s10s_belly_long_3d_15`) eliminates outright duration risk and is positive in **all four subperiods** (`2010–2014` `+0.92 bp` `t = +3.70`; `2015–2018` `+0.31 bp` `t = +1.51`; `2019–2020` `+0.54 bp` `t = +2.18`; `2021–2022-06` `+0.29 bp` `t = +0.42`; Holm `p = 0.010`). It was dead under 1-tick research cost (`+0.17 bp` dev, `+0.06 bp` val) and is viable *strictly* because of the desk's execution cost.
3. **Trend-filtering (`zt_trend_up`) fails on validation** (`ZN` `-0.42 bp`, `ZF` `-0.30 bp`) because month-end index buying happens regardless of whether rates rallied or sold off earlier in the month.

### 3.3 Sizing (EOM-1 Core & Satellite Designs)

*(Because `EOM-1` holds for 3–5 days, patient multi-clip execution over 15–60 minutes can reach the fitted-range ceiling; we show both the fitted cap and the conservative single-clip 25% calm TOB cap. For `ZT_3d_15_vol_scaled`, base DV01 is capped at `cap / 2.0` so even `2x` low-vol months stay strictly inside bounds.)*

| Design | Cap Regime | Optimal `order_dv01_k` | Dev Expected P&L / Month (`_usd`) ± SD | Dev Expected P&L / Year (`_usd`) ± SD | Val Expected P&L / Year at Dev Size (`_usd`) ± SD |
|---|---|---:|---:|---:|---:|
| **`prereg_ZF_5d_1500`** | Fitted cap | `11.00` *(binds)* | `+$42,998 ± $95,813` | `+$515,970 ± $331,905` | `+$392,543 ± $282,334` |
| **`prereg_ZF_5d_1500`** | **25% Calm TOB cap** | **`7.81`** *(binds)* | **`+$30,622 ± $67,986`** | **`+$367,459 ± $235,511`** | **`+$279,878 ± $200,337`** |
| **`prereg_basket4_5d_1500`** | Fitted cap | `36.40` *(binds)* | `+$118,641 ± $299,156` | `+$1,423,690 ± $1,036,305` | `+$1,002,217 ± $829,002` |
| **`prereg_basket4_5d_1500`** | **25% Calm TOB cap** | **`31.22`** *(binds)* | **`+$101,980 ± $256,594`** | **`+$1,223,756 ± $888,866`** | **`+$862,247 ± $711,057`** |
| `basket_front_ZT_ZF_3d_15` | 25% Calm TOB cap | `12.42` *(binds)* | `+$32,500 ± $70,906` | `+$389,995 ± $245,625` | `+$412,180 ± $318,519` |
| **`ZT_3d_15_vol_scaled`** | **25% Calm TOB / 2 (`2x`-safe)** | **`3.11`** *(base)* | **`+$6,425 ± $12,471`** | **`+$76,353 ± $42,990`** | **`+$74,492 ± $46,058`** |
| `ZT_3d_15_vol_scaled` | Fitted cap / 2 (`2x`-safe) | `5.10` *(base)* | `+$10,571 ± $20,482` | `+$125,624 ± $70,607` | `+$122,565 ± $75,646` |
| **`fly_2s5s10s_belly_long_3d_15`** | **25% Calm TOB cap** | **`7.81`** *(belly)* | **`+$4,696 ± $15,884`** | **`+$56,351 ± $55,023`** | **`+$36,138 ± $53,632`** |

### 3.4 Execution Realism (Can the Passive-First Algo Achieve Desk Cost at `15:00`?)

**Yes.** Entering on `E-3`/`E-5` at `14:00–15:00` and exiting on `E` at `14:00–15:00` (a full hour *before* the crowded `15:55–16:00` index-rebalance close) takes place in deep, two-sided afternoon liquidity with zero sub-second urgency. Block E (`twap_ZF_3d_14_15`, `twap_ZT_3d_14_15`, `passive_chase_ZF_3d_14_15`) confirms that slicing passively over 60 minutes retains virtually 100% of the edge (`dev t = +4.04` to `+4.51`, `val t = +2.59` to `+3.92`). Moreover, all outright EOM-1 designs are virtually insensitive to crossing stress:

| Execution Regime | `prereg_ZF_5d_1500` Dev / Val (`_bp`, `t`, `SR`) | `prereg_basket4_5d_1500` Dev / Val (`_bp`, `t`, `SR`) | `ZT_3d_15_vol_scaled` Dev / Val (`_bp`, `t`, `SR`) | `fly_2s5s10s` Dev / Val (`_bp`, `t`, `SR`) |
|---|---|---|---|---|
| Desk `1k` | `+3.95` (`5.26`, `1.57`) / `+3.02` (`2.43`, `1.41`) | `+3.31` (`4.89`, `1.39`) / `+2.34` (`2.21`, `1.23`) | `+2.07` (`4.63`, `1.77`) / `+2.04` (`3.88`, `1.61`) | `+0.64` (`3.58`, `1.08`) / `+0.43` (`1.23`, `0.73`) |
| Desk at 25% TOB cap | `+3.92` (`5.22`, `1.56`) / `+2.99` (`2.40`, `1.40`) | `+3.27` (`4.83`, `1.38`) / `+2.30` (`2.17`, `1.21`) | `+2.08` (`4.65`, `1.78`) / `+2.05` (`3.90`, `1.62`) | `+0.60` (`3.39`, `1.02`) / `+0.40` (`1.14`, `0.67`) |
| Mixed (passive in + aggr. close) | `+3.85` (`5.12`, `1.53`) / `+2.91` (`2.35`, `1.36`) | `+3.21` (`4.75`, `1.35`) / `+2.25` (`2.12`, `1.19`) | `+1.86` (`4.20`, `1.60`) / `+1.93` (`3.63`, `1.52`) | `+0.38` (`2.16`, `0.65`) / `+0.23` (`0.65`, `0.39`) |
| Crossing 1 full tick RT | `+3.77` (`5.02`, `1.50`) / `+2.84` (`2.29`, `1.33`) | `+3.15` (`4.67`, `1.33`) / `+2.20` (`2.08`, `1.16`) | `+1.64` (`3.73`, `1.42`) / `+1.80` (`3.36`, `1.42`) | `+0.17` (`0.94`, `0.28`) / `+0.06` (`0.17`, `0.10`) |
| Crossing `1.5x` spread RT | `+3.67` (`4.88`, `1.46`) / `+2.74` (`2.20`, `1.28`) | `+3.06` (`4.53`, `1.29`) / `+2.11` (`2.00`, `1.11`) | `+1.41` (`3.22`, `1.22`) / `+1.66` (`3.07`, `1.31`) | **`-0.10` (`-0.58`) / `-0.16` (`-0.47`)** |

*Note:* Only the `2s5s10s` fly requires passive-first execution (it dies at 1-tick crossing); because it executes at calm `14:00–15:00` clocks over 3 days, passive-first execution is realistic.

### 3.5 Verdict — EOM-1
**`yes`** — the single clear money-maker in the studied library at the desk cost. **Evidence vs. search:** Primary `ZN 3d` and `ZF 3d` already have positive untouched 2022–2026 holdouts (`+7.27 pbps`, `t = +1.08` and `+6.62 pbps`, `t = +1.39` at desk `1k`, `EOM-1/FINAL.md`) despite a severe bond bear market; `ZF 5d`, `basket4 5d`, `ZT 3d vol-scaled`, and `fly_2s5s10s` are search refinements (never run on the consumed holdout) backed by strong Holm/DSR and clean mechanics. **Confirmation:** Live paper trading over `>= 12` fresh month-ends logging realized `14:00–15:00` OBI fills on `basket4`/`ZF` (core), `ZT 3d vol-scaled`, and `2s5s10s` belly fly, monitoring post-2022 edge size.

---

## 4. FOMC-1 — FOMC-Window Drift (H1) and Press Conference (H2)

### 4.1 Pre-Registered Primaries at Desk Cost (`ZN`)

*(Published H1 holdout `2023-01..2026-10` from `FOMC-1/FINAL.md`: desk `1k` `+22.53 pbps`, `t = +1.29`, SR `+0.78`; research cost `+21.20 pbps`, `t = +1.22`. H2 was rejected in Round 1 and had no holdout.)*

| Primary (`ZN`) | Cost Tier | Dev `n` | Dev `mean_net_pbps` (`_bp`) | Dev `nw_t` | Dev `SR_ann` | Val `n` | Val `mean_net_pbps` (`_bp`) | Val `nw_t` | Val `SR_ann` |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **H1 Primary** (`T-1..T+1`, 15:00) | **Desk `1k`** | 69 | **`+11.030`** (`+1.751`) | `+1.15` | `+0.46` | 31 | **`+12.242`** (`+1.943`) | `+1.11` | `+0.55` |
| H1 Primary (`T-1..T+1`, 15:00) | **Desk `10k`** | 69 | `+10.830` (`+1.719`) | `+1.13` | `+0.45` | 31 | `+12.042` (`+1.911`) | `+1.09` | `+0.55` |
| H1 Primary (`T-1..T+1`, 15:00) | Research | 69 | `+9.892` (`+1.570`) | `+1.03` | `+0.41` | 31 | `+11.123` (`+1.765`) | `+1.00` | `+0.50` |
| **H2 Primary** (regime `P->P+60`) | **Desk `1k`** | 26 | `+5.572` (`+0.884`) | `+1.46` | `+0.45` | 31 | **`-1.302`** (`-0.207`) | **`-0.40`** | `-0.13` |
| H2 Primary (regime `P->P+60`) | **Desk `10k`** | 26 | `+5.372` (`+0.853`) | `+1.41` | `+0.43` | 31 | **`-1.502`** (`-0.238`) | `-0.46` | `-0.15` |
| H2 Primary (regime `P->P+60`) | Research | 26 | `+4.430` (`+0.703`) | `+1.16` | `+0.36` | 31 | `-2.421` (`-0.384`) | `-0.74` | `-0.25` |

Matches `desk_view_fomc1.json` identically. Lowering cost barely moves H1 (costs are tiny relative to `10–11 bp` 3-day volatility) and fails to save H2 (validation remains negative).

### 4.2 Search Over 116 Variants (`39` H1 Pre-Reg + `47` H2 Pre-Reg + `30` Pre-Declared New)

All 30 new variants (Blocks A–E, declared prior to execution):
- **Block A (6, H1 multi-contract baskets & inv-vol):** `h1_basket_front_ZT_ZF_T1_T1`, `h1_basket_belly_ZT_ZF_ZN_T1_T1`, `h1_basket_all5_T1_T1`, `h1_basket_all5_invvol_T1_T1`, `h1_basket_all5_T1_T`, `h1_basket_all5_T_T1`.
- **Block B (6, H1 DV01-neutral curve & fly spreads):** `h1_curve_flat_2s10s_T1_T1`, `h1_curve_flat_2s30s_T1_T1`, `h1_curve_flat_5s30s_T1_T1`, `h1_curve_flat_2s10s_T_T1`, `h1_curve_flat_2s30s_T_T1`, `h1_fly_2s10s30s_belly_T1_T1`.
- **Block C (6, H1 pre-statement, post-statement & 16:00 clocks):** `h1_ZN_pre_stmt_T1_to_Sm10`, `h1_ZF_pre_stmt_T1_to_Sm10`, `h1_basket4_pre_stmt_T1_to_Sm10`, `h1_ZN_pre_2d_T2_to_Sm10`, `h1_ZN_post_stmt_T15_to_Tp1_15`, `h1_ZN_T1_T1_1600`.
- **Block D (6, H1 causal filters, vol-scaling & no-BLS-collision):** `h1_ZN_T1_T1_zt_trend_up`, `h1_basket4_T1_T1_zt_trend_up`, `h1_ZF_T1_T1_zt_trend_up`, `h1_ZN_T1_T1_vol_scaled`, `h1_basket4_T1_T1_vol_scaled`, `h1_ZN_T1_T1_no_bls_collision`.
- **Block E (6, H1 TWAP/passive & H2 threshold/curve/passive):** `h1_twap_ZN_T1_T1_14_15`, `h1_passive_chase_ZN_T1_T1_14_15`, `h2_ZN_follow_P60_big_stmt`, `h2_ZN_fade_P60_big_stmt`, `h2_curve_2s10s_regime_P60`, `h2_passive_chase_ZN_regime_P60_W5`.

**Multiple-testing result (`N = 116` pooled, `var_trial_sharpes = 0.03160`; `N = 65` H1-only, `var = 0.01222`, `best_h1_dsr = 0.652`):** **`0 / 116` variants survive Holm-Bonferroni (`p = 1.000` for every cell, both pooled and H1-only).** *(Note: `prereg_H1_TN_T..T+1` has `n_dev = 24 < 25` because `TN` launched in 2016 and is excluded by our `n_dev >= 25` guard.)*

| Role / Hypothesis | Variant ID | Dev `n` | Dev `mean_net_bp` | Dev `nw_t` | Dev `SR_ann` | Val `n` | Val `mean_net_bp` | Val `nw_t` | Val `SR_ann` | `Holm 1s` | `DSR(116)` |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Best H1 by `t`** | **`h1_ZN_T1_T1_no_bls_collision`** | 49 | `+3.327` | **`+1.64`** | `+0.76` | 27 | `+0.993` | `+0.50` | `+0.28` | `1.000` | `0.161` |
| H1 all-meeting #1 | `prereg_H1_ZF_T-1..T` | 69 | `+1.381` | `+1.62` | `+0.50` | 31 | `+1.850` | `+1.40` | `+0.78` | `1.000` | `0.008` |
| **H1 all-meeting `ZN`** | **`prereg_H1_ZN_T-1..T`** | 69 | `+1.605` | `+1.55` | `+0.54` | 31 | **`+1.863`** | **`+1.51`** | **`+0.87`** | `1.000` | `0.009` |
| **H1 all-meeting basket** | **`h1_basket_all5_T1_T`** | 69 | `+1.174` | `+1.51` | `+0.53` | 31 | **`+1.664`** | **`+1.57`** | **`+0.93`** | `1.000` | `0.008` |
| H1 R2 trend (`ZN`) | `h1_ZN_T1_T1_zt_trend_up` | 35 | `+4.058` | `+1.43` | `+0.68` | 10 | `+2.854` | `+1.27` | `+0.59` | `1.000` | `0.251` |
| **Best H1 by USD** | **`prereg_H1_basket4_T-2..T+2`** | 69 | `+1.848` | `+1.36` | `+0.50` | 31 | `+0.636` | `+0.28` | `+0.17` | `1.000` | `0.014` |
| H1 curve 2s10s flat | `h1_curve_flat_2s10s_T1_T1` | 69 | `+1.184` | `+0.95` | `+0.42` | 31 | `+0.730` | `+0.79` | `+0.41` | `1.000` | `0.004` |
| H1 pre-stmt only | `h1_ZN_pre_stmt_T1_to_Sm10` | 69 | `-0.337` | `-0.77` | `-0.23` | 31 | `+0.570` | `+1.06` | `+0.57` | `1.000` | `0.000` |
| H1 post-stmt only | `h1_ZN_post_stmt_T15_to_Tp1_15` | 69 | `+0.094` | `+0.11` | `+0.05` | 31 | `+0.031` | `+0.03` | `+0.01` | `1.000` | `0.000` |
| **Best H2 by `t` (FAIL)** | **`prereg_H2_ZT_follow_P90`** | 31 | `+0.985` | `+2.14` | `+0.69` | 30 | **`-0.827`** | **`-1.04`** | **`-0.39`** | `1.000` | `0.348` |
| H2 curve regime | `h2_curve_2s10s_regime_P60` | 26 | `+0.089` | `+0.33` | `+0.07` | 31 | **`-0.979`** | `-1.58` | `-1.14` | `1.000` | `0.017` |

**Key structural takeaways:**
- **H1 concentration & timing:** Dropping `2011-08-09` (`+37.8 bp`) reduces `h1_ZN_T1_T1_no_bls_collision` dev mean from `+3.33` to `+2.61 bp` (`t = +1.49`, LOO `t` `[1.48, 1.92]`); on validation, dropping `2022-07-27` cuts it from `+0.99` to `+0.36 bp` (`t = +0.17`). Pure pre-statement (`T-1 15:00 -> S-10m`) is negative on development (`-0.24` to `-0.43 bp`), and pure post-statement (`T 15:00 -> T+1 15:00`) is flat (`+0.09 bp`), which explains why **`T-1..T` (`15:00 T-2 -> 15:00 T`)** outperforms across every contract in both dev (`t = 1.51–1.62`) and val (`t = 1.32–1.57`, `SR = 0.78–0.93`).
- **H2 is structurally broken:** Every top H2 variant on development (`ZT`/`ZF`/`ZN` always-follow) flips sharply negative on validation (`-0.83` to `-1.01 bp`) once post-2022 press conferences began reversing statement moves. Passive-chase entry (`h2_passive_chase_ZN_regime_P60_W5`) still loses `-0.375 bp` on validation.

### 4.3 Sizing (FOMC-1 H1 Designs & Failed H2)

| Design | Cap Regime | Optimal `order_dv01_k` | Dev Expected P&L / Meeting (`_usd`) ± SD | Dev Expected P&L / Year (`_usd`) ± SD | Val Expected P&L / Year at Dev Size (`_usd`) ± SD |
|---|---|---:|---:|---:|---:|
| **`h1_ZN_T1_T1_no_bls_collision`** | Fitted & 25% TOB cap | `20.50` *(binds)* | `+$66,787 ± $214,329` | `+$379,428 ± $510,858` | `+$132,048 ± $511,683` |
| **`prereg_H1_ZN_T-1..T`** | Fitted & 25% TOB cap | `20.50` *(binds)* | `+$31,493 ± $171,236` | `+$251,946 ± $484,327` | `+$294,324 ± $350,046` |
| **`h1_basket_all5_T1_T`** | **25% Calm TOB cap** | **`31.05`** *(binds)* | **`+$35,727 ± $194,619`** | **`+$285,819 ± $550,466`** | **`+$407,446 ± $446,267`** |
| `h1_ZN_T1_T1_zt_trend_up` | Fitted & 25% TOB cap | `20.50` *(binds)* | `+$81,786 ± $244,835` | `+$331,887 ± $493,206` | `+$147,331 ± $257,275` |
| `prereg_H1_basket4_T-2..T+2` | 25% Calm TOB cap | `31.22` *(binds)* | `+$56,410 ± $329,082` | `+$451,278 ± $930,785` | `+$148,678 ± $950,456` |
| `prereg_H2_ZT_follow_P90` *(FAIL)* | 25% Event TOB cap | `1.94` *(binds)* | `+$1,916 ± $5,246` | `+$6,885 ± $9,945` | **`-$12,400 ± $32,179`** |

### 4.4 Execution Realism (Calm `15:00` H1 vs. Live Press-Conference `P` H2)

- **H1:** **Desk cost is fully realistic.** Entering at `15:00` on `T-2` and exiting at `15:00` on `T` (or `T+1`) occurs in calm, liquid afternoon sessions. On `T` at `15:00` (right as the press conference begins at `14:30`), exiting at `15:00` or `16:00` (`h1_ZN_T1_T1_1600`: `+1.79 bp` dev / `+2.06 bp` val) shows negligible cost impact; even `1.5x` crossing barely alters Sharpe (`h1_basket_all5_T1_T`: desk `1k` dev `+1.17 bp` `t = +1.51` / val `+1.66 bp` `t = +1.57` vs `1.5x` crossing dev `+0.86 bp` `t = +1.10` / val `+1.41 bp` `t = +1.33`; 60m TWAP `h1_twap_ZN_T1_T1_14_15` retains `92%` of primary `ZN` dev edge).
- **H2:** **Desk cost is NOT realistic** during live Chair Q&A (`14:30`–`15:30`), and H2 loses money on validation at *every* cost tier (`-0.83 bp` desk `1k` down to `-1.16 bp` at `1.5x` crossing).

### 4.5 Verdict — FOMC-1
- **H1:** **`maybe`** (low-weight sleeve or conditioner). **Evidence vs. search:** Primary `ZN T-1..T+1` is backed by a positive untouched 2023–2026 holdout (`+22.53 pbps`, `t = +1.29` at desk `1k`) and realistic calm execution, while `T-1..T` and `no_bls_collision` are search refinements that did not pass Holm (`0/116`). The huge annual variance (`±$350k–$950k/yr`) and easing-cycle concentration mean it cannot anchor a standalone book. **Confirmation:** Small-risk paper trading over `>= 16–24` fresh scheduled meetings (2–3 years) on `ZN`/`all5` `T-1..T` (or `T-1..T+1` conditioned on `zt_trend_up`).
- **H2:** **`no`**. Dead even at desk cost.

---

## 5. Final Ranked List: What to Paper Trade vs. What Is Dead

### Worth Paper Trading (Ranked)

1. **`EOM-1` Core Outright — `prereg_ZF_5d_1500` (single-contract) & `prereg_basket4_5d_1500` (multi-contract scale)** · *Verdict: `yes`*
   - **Why #1:** Broadest statistical evidence (`55/104` Holm), positive untouched 2022–2026 holdouts on `ZN 3d` (`t = +1.08`) and `ZF 3d` (`t = +1.39`), completely realistic calm `14:00–15:00` TWAP/passive execution, and meaningful dollar capacity (`$280k–$367k/yr` on `ZF 5d` at `7.8k` DV01; `$862k–$1.22M/yr` on `basket4 5d` at `31.2k` DV01—scaling to `~$350k–$500k/yr` if post-2022 attenuation persists).
   - **Paper-trade protocol:** 12+ fresh month-ends, passive-first OBI algo slicing `14:00–15:00`, benchmarking realized fill vs `14:00` arrival mid and `15:00` mid.
2. **`EOM-1` Desk-Cost-Unlocked Satellites — `ZT_3d_15_vol_scaled` & `fly_2s5s10s_belly_long_3d_15`** · *Verdict: `yes` (search refinements — verify in paper trading)*
   - **Why #2:** Both are unlocked specifically by the desk's execution cost. `ZT_3d_15_vol_scaled` is the **only** strategy in all four studies to clear `DSR >= 0.95` (`0.950`, dev SR `+1.77`, val `t = +3.86`, SR `+1.61`, positive in `2021–2022-06`; `$74k–$76k/yr` at `3.1k` `2x`-safe base DV01). `fly_2s5s10s_belly_long_3d_15` (`Holm p = 0.010`, dev `t = +3.58`, val `t = +1.23`, `$36k–$56k/yr` at `7.8k` belly DV01) strips out outright duration risk—directly hedging the bond bear-market drag seen in the EOM-1 holdout.
   - **Paper-trade protocol:** Run beside #1 for 12+ month-ends; confirm `fly_2s5s10s` achieves passive-first fills (since crossing 1 tick erodes its edge).
3. **`FOMC-1 H1` — `prereg_H1_ZN_T-1..T` / `h1_basket_all5_T1_T` (or primary `ZN T-1..T+1` + `zt_trend_up`)** · *Verdict: `maybe` (small risk budget)*
   - **Why #3:** Passed its untouched 2023–2026 holdout (`+22.53 pbps` desk `1k`, `t = +1.29`), calm `15:00` execution is realistic, and `T-1..T` trims noisy post-meeting `T+1` variance (`all5 T-1..T`: dev `t = +1.51`, val `t = +1.57`, SR `+0.93`). Ranked well below `EOM-1` because `0/116` pass Holm, power is thin (8 meetings/yr), and drawdowns in hiking cycles are large (`±$446k–$550k/yr` at `31k` DV01).
   - **Paper-trade protocol:** Small notional (`<= 5k–10k` DV01) over `>= 16–24` meetings (2–3 years) or use as a dovish-trend duration conditioner.
4. **`AUC-1` Front-End Only — `pool_front_2_3_5_both_60_5_60` (`2y/3y->ZT`, `5y->ZF`)** · *Verdict: `maybe` (skeptical — paper-log only, zero capital)*
   - **Why #4:** Passes Holm on development (`p = 0.0004`, `t = +4.65`, SR `+1.40`), positive on validation (`+0.227 bp`, `t = +1.19`), and was never tested on the failed `UB` holdout. **Ranked last among paper candidates** because `2022–2024` already weakened (`+0.091 bp`, `t = +0.26`), the post-July-2024 long-end `UB` holdout lost its gross edge completely, and crossing 1 tick destroys front-end P&L (`-0.38 bp`).
   - **Paper-trade protocol:** Log `>= 60–90` fresh `2y/3y/5y` auctions with shadow passive-first OBI execution at `12:59` and `13:05` to verify both gross existence and realized fill cost before risking any capital.

### Dead Even at the Desk Cost (Do Not Trade)

- **`GK-112` Fade (all 216 pre-registered variants + passive overshoot fade):** Negative gross in every root, release type, era, and volatility regime (`ZN` desk `1k` dev `-3.68 pbps`, `t = -2.65`; passive fade `-0.10 bp` dev / `-0.15 bp` val). Permanently dead.
- **`FOMC-1 H2` (statement vs. press conference — all 47 pre-registered + 4 new variants):** Desk cost leaves primary validation negative (`-1.30 pbps`, `t = -0.40`), and the best development variant (`ZT follow P90`) loses `-0.83 bp` (`t = -1.04`) on validation after the 2022 regime flip. Permanently dead.
- **`AUC-1` Long-End `UB` (`AUC-1b` and `10/20/30y -> UB`):** Untouched post-July-2024 holdout gross collapsed to `+0.028 bp` (`t = +0.12`, `FINAL.md`). No execution model can turn zero gross return into positive net P&L. Permanently dead.
- **`GK-112C` Standalone Ride (08:30 continuation):** Fails multiple testing (`0/246` Holm, `DSR = 0.122`), suffers severe empirically measured passive-entry adverse selection at `08:31:01` on 1-second bars (flipping validation to `-0.105` to `-0.164 bp`), weakens to `t = +1.84` dev / `+0.32` val under realistic aggressive-entry cost, and is depth-capped at `6.1k` DV01 (`$19k–$32k/yr`) in Tier-1 post-release liquidity. Do not deploy standalone or burn the clean `2024-01..2025-07` holdout; retain only as a passive-liquidity avoidance gate for 30 minutes after `|z_bar| >= 2` shocks.
