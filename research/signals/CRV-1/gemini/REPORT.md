# CRV-1 study: Gemini

Script [`study.py`](study.py) (recomputes every pre-registered and exploratory number deterministically from `ustalpha.studies.crv1` and `configs/`), structured output [`results.json`](results.json), and summary figure [`crv1_summary.png`](crv1_summary.png).

![CRV-1 summary: H1 cost wall, 252-cell family gross vs net t, and exploratory regime shift](crv1_summary.png)

## (a) What I did and deviations

Implemented the pre-registration ([`research/signals/CRV-1/README.md`](../README.md)) and conventions C1–C4 (`SEAS-1/review_r1.md`) exactly:

- **Trading days and contracts**: 3,143 regular CME sessions (`2010-06-08`..`2022-12-30`; 2,142 development, 1,001 validation) with `regular == True` and `last_hm_own_date >= "14:59"`. Per root per session, traded the `rolls.parquet` front contract, switching to `second_id` on or after the front contract's first notice day (last business day of the month preceding delivery). Contracts are never spliced within a day or trade; `TN` enters exploratory work only from `2016-01-12` (1,745 sessions).
- **Dense grids, clocks, and prices**: 07:00–15:59 New York 1-minute grids (`540` minutes/day) on each session's own New York date. A decision at clock `k` (minute end `t`) uses only bars strictly before `k` (`ffclose[:, k-1] / ffclose[:, k-L-1] - 1`, scaled by fixed duration in yield bp). Entry is `open[:, k]`; exit is `open[:, k_ex]` if traded, else `ffclose[:, k_ex - 1]`. For `h = to_1500`, `k_ex = 15:00` (`k = 480`).
- **Decision clocks and FOMC exclusion**: every minute end from `08:35` to `14:55` (`k = 95..475`, matching `OFI-1` and the brief; a sensitivity starting at `08:36` changes H1 dev daily net by `0.0001` bp). On **scheduled** FOMC statement days (`scheduled == 1` in `configs/calendars/fomc_events.csv`, 69 dev / 31 val, per convention C2), clocks `13:59`–`14:30` inclusive (`k = 419..450`) are excluded from both signal firing and the trailing 20-day volatility denominator.
- **Signal and overlap**: `m_L(t)` is the DV01-weighted leg return sum (positive = curve flattened / belly outperformed); `z_L(t) = m_L(t) / sd_20(t)` where `sd_20` is the causal sample standard deviation (`ddof = 1`) of `m_L` across all finite decision clocks of the previous 20 trading days (minimum 10 prior days). One position per structure at a time (`simulate_positions` locks `k+1..k+h-1`, or `k+1..14:55` for `to_1500`, following `OFI-1`; trades whose entry minute lacks a print on any leg are dropped). A causal non-blocking sensitivity (only locking `h` minutes if all legs trade in minute `k`) is also reported.
- **Costs and statistics**: every leg pays the desk's all-in round-trip cost for two orders of its DV01 (`USD 3k` per curve leg and fly wing; `USD 6k` on a fly belly) via `ustalpha.eval.desk_cost`; stress is one contract tick (`instruments.parquet`, matched by instrument and date) plus `USD 2.50` per contract round trip on every leg. Daily P&L sums a day's net trades (`0.0` on flat days); Newey–West `t` uses Bartlett lag `floor(4 * (T/100)^(2/9))`; Holm adjusts all 257 pre-registered tests jointly (one-sided normal `p` for 252 strategy cells, two-sided Welch `p` for 5 conditioners); deflated Sharpe follows Bailey & López de Prado (2014) with cross-sectional trial-Sharpe variance (convention C4).
- **Causal self-check**: **passes** (`h1_decision_and_position_unchanged: true`, `exploratory_mday_ztod_unchanged: true`, `vectorized_sd_matches_exact_loop: true`). Corrupting all bars from clock `k` onward on day `d` and all subsequent days `> d` across all legs leaves `sd_20`, `z_60(d, k)`, `pos(d, k)`, `taken(d, k)`, and the exploratory `mday`/`z_tod` signal bit-for-bit unchanged.
- **Deviations**: none from the pre-registration. One data-boundary consequence: because the extract begins at `07:00` New York, `L = 180` lookbacks are undefined before `10:01` (`k = 181`).

## (b) H1 results and kill verdicts

**H1** (`2s10s = ZN - ZT`, `L = 60`, `h = 60`, `|z_60| >= 2.0`, fade, `USD 3k` DV01 per leg):

| Window | Days | Trades (per day) | Gross/day bp (t; SR) | Net/trade bp (hit) | Net/day bp (t; SR) | USD/day (3k/leg) | 1-tick stress/day bp (t) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Development (`2010-06`..`2018-12`) | 2,142 | 3,177 (1.48) | +0.0663 (+2.43; +0.83) | -0.0455 (48.9%) | **-0.0675 (-2.46; -0.84)** | **-203** | -0.9183 (-24.68) |
| Validation (`2019-01`..`2022-12`) | 1,001 | 1,393 (1.39) | +0.0710 (+1.47; +0.76) | -0.0392 (46.3%) | **-0.0546 (-1.11; -0.58)** | **-164** | -0.5896 (-9.94) |

- **Kill criterion 1 (development)**: **fires (`reject`)** — daily net `-0.0675` bp `<= 0` and NW `t = -2.46 < 2.0`.
- **Kill criterion 2 (validation)**: **fires (`reject`)** — daily net `-0.0546` bp `<= 0` (NW `t = -1.11`).
- **Overall verdict**: **`reject`** (do not run holdout).

**Concentration (daily net bp at desk cost)**:
- Development: median `0.000`, 5% winsorised mean `-0.0631` (`t = -3.31`), largest `|day|` `-12.268` bp (`2014-10-15`, the Treasury flash rally), mean without it `-0.0618` (`t = -2.34`), leave-one-out `t` range across top-20 `|days|` `[-2.62, -2.34]`.
- Validation: median `0.000`, 5% winsorised mean `-0.0687` (`t = -2.42`), largest `|day|` `-10.015` bp (`2020-03-11`, COVID dash-for-cash), mean without it `-0.0446` (`t = -0.97`), leave-one-out `t` range `[-1.32, -0.97]`.

**By year (H1 daily net bp / USD at 3k/leg; gross bp)**:
- Positive net in only 3 of 13 years: `2011` (`+0.054` bp, `+$163/d`, `t = +0.50`), `2012` (`+0.029` bp, `+$87/d`, `t = +0.37`), and `2022` (`+0.207` bp, `+$621/d`, `t = +1.90`, `SR = +1.84`, driven by violent intraday curve whipsaws on high vol). Every year from `2013` to `2021` lost net (`2018`: `-0.186` bp, `t = -3.06`; `2019`: `-0.104` bp, `t = -2.14`; `2020`: `-0.166` bp, `t = -1.37`; `2021`: `-0.155` bp, `t = -1.69`). Gross was positive in 9 of 13 years (`2011`–`2012`, `2014`–`2019`, `2022`), showing the loss is structural cost drag, not random noise.

**Sensitivities (H1)**:
- Non-blocking missing entry (`3,403` dev / `1,403` val trades): dev `-0.0722` bp (`t = -2.57`, `SR = -0.88`), val `-0.0558` bp (`t = -1.13`).
- Excluding Databento `degraded` days (`2,134` dev / `993` val days): dev `-0.0671` bp (`t = -2.44`), val `-0.0538` bp (`t = -1.08`).
- Starting clocks at `08:36`: dev `-0.0676` bp (`t = -2.47`), val `-0.0574` bp (`t = -1.15`).
- MDP 2 split (`<= 2015-11-19` vs `> 2015-11-19`, dev): `-0.0557` bp (`t = -1.44`, 1.27 trades/d) pre-MDP3 vs `-0.0883` bp (`t = -2.70`, 1.85 trades/d) post-MDP3.
- Entry delay decay (dev gross): `0m` `+0.0663` bp (`t = +2.43`) -> `+1m` `+0.0538` bp (`t = +2.07`) -> `+2m` `+0.0238` bp (`t = +0.88`) -> `+5m` `+0.0266` bp (`t = +1.02`): roughly two-thirds of H1's gross edge decays within two minutes.

## (c) Comparison with the evidence

The pre-registration noted weak prior evidence and flagged naive intraday curve/butterfly reversion as a suspected post-2010 dead end once execution costs on two or three legs are paid. The data confirm both halves of the desk intuition with surprising precision:

1. **Intraday curve and butterfly mean reversion genuinely exists before costs.** H1 earns `+0.0447` bp/trade gross in development (`t = +2.43`, `SR = +0.83`) and `+0.0510` bp/trade gross in validation (`t = +1.47`, `SR = +0.76`), while the random-earlier-day placebo earns zero gross. Across the 252-cell family, short-horizon butterfly reversion is massive before costs (`5s10s30s`, `L = 15`, `h = 15`, `|z| >= 1.5`: gross `NW t = +20.33` in development; `2s5s10s`: `+14.83`).
2. **Execution cost on two or three legs creates an insurmountable wall for naive aggressive rules.** On H1, positive gross returns (`+0.0447` bp/trade dev, `+0.0510` bp/trade val; gross Sharpe `+0.83` / `+0.76`) turn negative after desk costs (`-0.0455` / `-0.0392` bp/trade; net Sharpe `-0.84` / `-0.58`). On 3-leg butterflies (`1 + 2 + 1` DV01 units), even `+20.3` gross `t` becomes `-42.7` net `t` at `h = 15`.
3. **Mechanism distinction (policy news vs flow dislocations).** Consistent with the pre-registration mechanism ("unless the move is driven by news about the path of policy"), H1 loses most on FOMC days (`-0.351` bp/day) and 08:30 release days (`-0.140` bp/day), and exploratory curvature portfolios earned strong returns during ZIRP/QE (`2010`–`2015`) and the `2020` liquidity shock before breaking down during the `2021`–`2022` Fed hiking cycle.

## (d) Secondary family, conditioners, placebo, and desk view

- **Placebo** (H1 signal drawn from a random trading day 1–20 days earlier at the same clock):
  - Seed 7: gross `-0.0180` bp/day (`t = -0.77`) dev, `-0.0383` (`t = -0.79`) val; net at desk cost `-0.1441` bp/day (`t = -6.13`, `SR = -1.98`) dev, `-0.1620` (`t = -3.25`, `SR = -1.87`) val; 1-tick stress `-0.9463` (`t = -28.37`) dev, `-0.6881` (`t = -11.57`) val.
  - 50-seed Monte Carlo average: gross `+0.0087` bp/day dev and `+0.0041` bp/day val; net `-0.1200` bp/day dev and `-0.1221` bp/day val. This confirms H1's gross `+0.066`/`+0.071` bp/day is genuine signal, not clock drift, while net returns fail strictly because gross falls short of two-leg cost.

- **252-cell secondary family (development, desk cost at 3k/leg; 257-test joint Holm)**:
  - **126 of 252 cells** have positive gross mean in development (essentially every `fade` cell), with extreme gross significance on 15-minute flies (`5s10s30s L=15 h=15 z>=1.5 fade`: gross `+0.763` bp/d, `t = +20.33`, net `-2.041` bp/d, `t = -42.71`). Entry-delay checks show ~40% of this 15-minute fly gross edge disappears in the first minute (`+1m` delay drops `5s10s30s L=15 h=15 z>=2.5` gross from `+0.252` bp/d `t = +13.29` to `+0.165` bp/d `t = +8.58`, and `+5m` to `+0.076` bp/d `t = +4.23`), meaning ~40% is fast microstructure/asynchronous-print bounce and ~60% is real multi-minute reversion still far smaller than 3-leg aggressive cost.
  - **Only 8 of 252 cells** are positive net in development; **none** reaches `NW t >= 2.0`, and **all 252 have `holm_p = 1.000`**.
  - **Best development cell**: `2s10s | L=15 | h=to_1500 | |z|>=2.5 | fade` — dev `+0.0718` bp/d (`+$215/d`, `NW t = +1.77`, `SR = +0.59`, gross `+0.1388` `t = +3.43`, 1-tick stress `-0.354` `t = -8.52`, `holm_p = 1.000`, `DSR_252 = 0.000`, `DSR_257 = 0.000`). It **reversed in validation** to `-0.1009` bp/d (`-$303/d`, `t = -1.86`, `SR = -0.84`, gross `-0.0344`).
  - **Second-best development cell**: `5s30s | L=60 | h=to_1500 | |z|>=2.5 | follow` — dev `+0.0317` bp/d (`t = +1.24`, `SR = +0.40`, zero delay decay at `+5m`), validation `-0.0097` bp/d (`t = -0.16`, `SR = -0.08`).
  - *(Note on DSR: `var_daily_sharpe_dev = 0.0566` across the 252 cells is inflated by high-turnover `h = 15` cells that bleed down to annual Sharpe `-18.6`, making the C4 Bailey–López de Prado threshold very steep; however, even without that inflation, `NW t = 1.77` across 252 trials cannot survive multiple testing, and validation is negative.)*

- **Desk view (cells positive in BOTH development and validation)**:
  - Exactly **1 of 252 cells** is positive in both windows: `5s30s | L=180 | h=to_1500 | |z|>=2.5 | fade` — dev `+0.0018` bp/d (`NW t = +0.10`, `SR = +0.03`), val `+0.0034` bp/d (`NW t = +0.08`, `SR = +0.04`), `holm_p = 1.000`.
  - Annualized Sharpe by leg size (`1k`–`10k` DV01/leg within fitted range; `10k` outside fitted range on `UB` and omitted):
  - Economically negligible noise.

- **Conditioners on H1 (development, daily net bp, two-sided Welch `t`, joint 257-test Holm)**:

| Conditioner | True days (mean bp) | False days (mean bp) | Diff bp | Welch `t` | Two-sided `p` | Holm `p` |
|---|---:|---:|---:|---:|---:|---:|
| `auction_2y_10y` (nominal, original term) | 198 (+0.0018) | 1,944 (-0.0746) | +0.0764 | +0.89 | 0.373 | 1.000 |
| `release_0830` (BLS 08:30 calendar) | 441 (-0.1395) | 1,701 (-0.0488) | -0.0907 | -1.12 | 0.261 | 1.000 |
| `fomc_day` (realized statements) | 69 (-0.3507) | 2,073 (-0.0581) | -0.2926 | -1.02 | 0.312 | 1.000 |
| `month_end_3` (last 3 trading days) | 309 (-0.0291) | 1,833 (-0.0740) | +0.0449 | +0.61 | 0.542 | 1.000 |
| `high_vol_20d` (causal 20d vol > 252d med) | 798 (-0.0745) | 1,274 (-0.0705) | -0.0041 | -0.07 | 0.945 | 1.000 |

None approaches significance even before Holm adjustment.

## (e) Data problems

Audit checks on the extract (`2010-06-08`..`2022-12-30`) found zero duplicate `(ts, instrument_id)` rows, zero unsorted timestamps, and zero non-positive/inverted OHLC bars, and documented the following concrete issues:

1. **Vendor gap (`2014-10-03`) and phantom Sunday session (`2018-08-05`)**: `2014-10-03` (payrolls day, flagged in `quality.csv`) has zero bars and is absent from `sessions.parquet`; `2018-08-05` (`regular == False`, 1 bar at `17:59`) is excluded by the regular-session filter.
2. **Databento `degraded` intraday outages (16 trading days: 8 dev, 8 val)**: two severe validation-window outages sit inside `trading_days()` because bars resumed after `15:00`/`16:00` (`last_hm_own_date == "16:59"`):
   - `2020-02-27` (`degraded`): `ZN` stops at `13:19` NY (`365` bars in `07:00`–`15:59`, missing the entire `13:20`–`15:59` afternoon);
   - `2020-02-28` (`degraded`): `ZN` has only `180` bars in `07:00`–`15:59`, with a **360-minute gap from `09:00` to `14:59`** across all six roots.
   - Excluding all 16 degraded days barely moves H1 (dev `-0.0671` vs `-0.0675`, val `-0.0538` vs `-0.0546`).
3. **Sparse minute coverage in `ZT` (`90.49%` of decision clocks)**: because `ZT` prints less frequently than `ZN` (`99.73%`), `318` H1 signals across `2010`–`2022` (~`6.5%` of entries) lacked an entry print on at least one leg and were dropped. In the non-blocking sensitivity, daily net is nearly unchanged (`-0.0722` vs `-0.0675` bp dev; `-0.0558` vs `-0.0546` val).
4. **`ZT` tick-size halving (Jan 2019)**: `instruments.parquet` correctly records `ZT` changing from `1/128` (`2,123` days) to `1/256` (`1,020` days), which explains why H1's 1-tick stress improves from `-0.918` bp/day in dev to `-0.590` bp/day in val.
5. **`TN` contract break (`< 2016-01-12`)**: properly separated per `quality.csv`; `TN` enters exploratory work only from `2016-01-12` (`1,745` sessions, `94.74%` decision-clock coverage).
6. **`07:00` extract start truncates `L = 180`**: `m_180` starts at `10:01` NY (`k = 181`), dropping the `08:35`–`10:00` window for `L = 180` cells.
7. **MDP 2 era (`<= 2015-11-19`)**: spread-leg prints can enter OHLCV bars before MDP 3; H1 loses in both eras (`-0.0557` pre vs `-0.0883` post).

## (f) Exploratory search: how far can CRV-1 be pushed?

Clearly labelled **EXPLORATORY**, selected strictly on development (`2010-06-08`..`2018-12-31`), and counted in full (**3,106 exploratory variants** across three blocks; **3,365 total variants evaluated** including H1, placebo, 252 family cells, and 5 conditioners):

- **Block E1 (2,040 variants)** — 17 curves/flies (adding `UB` legs `10s30s_UB`, `2s30s_UB`, `ZB_UB`, `5s10s30s_UB`, `ZN_ZB_UB`, and five `TN` structures from `2016-01-12`) × 5 signals (`m15`, `m60`, cumulative day move `mday` from previous 15:00, 5-day cumulative level `lvl5`, and last-hour-vs-day `m60 - 0.5*mday`) × 2 horizons (`to_1500`, `to_next15` same-contract settlement) × 3 thresholds (`2.0, 2.5, 3.0`) × 2 directions × 2 leg sizes (`1k`, `3k`).
  - *What moved the needle on development*: fading the **cumulative day dislocation (`mday`)** into `15:00` on **butterflies and the long-end segment** (`2s5s10s`, `5s10s30s_UB`, `ZB_UB`) at higher thresholds (`2.5`–`3.0`) and smaller per-leg size (`1k`), reaching dev Sharpe `0.8`–`1.0` (`+1m` delay retained `78%`–`99%` of gross edge). Last-hour-vs-day only reverted when `m60` agreed with `mday` (exhaustion), never on pullbacks. `TN` structures (`2016`–`2018` dev) were weak on fade; the best `TN` cell was `5s10s_TN | m60 | to_next15 | follow | 1k` (`dev SR = 1.43`, short 3-year sample).
- **Block E2 (106 variants)** — causal 60-day rolling beta-hedged curves, 3-leg OLS-hedged flies, and 5-leg rolling PCA (`PC2` slope, `PC3` curvature, `PC4` double-fly).
- **Block E3 (960 variants)** — time-of-day normalized `z_tod`, clock cutoffs (`08:35`–`10:30`, `08:35`–`13:00`, `08:35`–`14:55`), scheduled event filters (`all`, `ex_fomc`, `bls_only`), signal-strength sizing (`min(|z|/thr, 2.0)` capped inside fitted DV01 bounds with exact order-size cost), and two low-correlation curvature portfolios (`Port3_CurvRV = {2s5s10s, 5s10s30s_UB, ZB_UB}`, mean member correlation `0.123`; `Port4_CurvSlope = Port3 + 10s30s_UB`).

**Validation of the development-selected exploratory winners** (desk cost, `USD` P&L, honest DSR across all 3,358 strategy trials):

| Exploratory Winner (selected on dev only) | Dev trades (per d) | Dev net USD/d (t; SR) | Val trades (per d) | Val net USD/d (t; SR) | Val gross SR | Val 1-tick SR | +1m delay Val SR | DSR (all / exp var) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **Best single (`1k`)**: `ZB_UB \| mday \| z_tod \| 08:35-13:00 \| bls_only \| to_1500 \| thr=2.0 \| fade \| unit` | 157 (0.07) | +18 (+4.26; +1.54) | 64 (0.06) | **-1 (-0.04; -0.02)** | +0.10 | -0.54 | -0.04 | 0.00 / 0.00 |
| **Best single (`3k`)**: same rule at `3k`/leg | 157 (0.07) | +49 (+3.85; +1.39) | 64 (0.06) | **-7 (-0.17; -0.09)** | +0.10 | -0.54 | -0.09 | 0.00 / 0.00 |
| **Best portfolio (`1k`)**: `Port3_CurvRV \| mday \| z_pool \| 08:35-14:55 \| ex_fomc \| to_1500 \| thr=2.5 \| scaled` | 781 (0.36) | +93 (+4.24; +1.55) | 363 (0.36) | **+28 (+0.42; +0.27)** | +0.72 | -1.52 | +0.29 | 0.00 / 0.00 |
| **Best portfolio (`3k`)**: `Port4_CurvSlope \| mday \| z_tod \| 08:35-10:30 \| ex_fomc \| to_1500 \| thr=2.5 \| scaled` | 872 (0.41) | +383 (+3.68; +1.28) | 397 (0.40) | **-128 (-0.63; -0.27)** | +0.20 | -1.47 | -0.23 | 0.00 / 0.00 |

**Honest assessment against the desk goal (Sharpe 2–3, ~USD 3k/day on USD 3k DV01)**:
- **Why validation collapsed (regime shift)**: `Port3_CurvRV`'s calendar years tell the whole story — strong in ZIRP/QE (`2010`–`2015`: `+$8` to `+$228/d`, 6/6 positive), flat in `2016`–`2019` (`-$35` to `+$39/d`), booming in the `2020` COVID liquidity dislocation (`+$301/d`, `SR = +1.75` despite a `-$23,130` worst day on `2020-03-06`; validation 5% winsorised `t = +2.56`), and losing in the `2021`–`2022` Fed hiking cycle (`-$50/d` and `-$142/d`; `Port4` lost `-$846/d` in `2022`). When policy rates are moving rapidly, intraday curve moves are fundamental repricing, not temporary flow.
- **What I would change next (outside CRV-1's aggressive 1-minute futures frame)**:
  1. **Passive/midpoint leg execution (or exchange-traded spreads/flies via CME ICS)**: the massive gross reversion on 15-minute butterflies (`t = +13` to `+20`, ~60% surviving +1m delay) is real; it fails only because aggressive execution pays 3–4 DV01 units of spread. Quoting passively on the stretched leg or trading CME inter-commodity spreads (`ICS`) directly changes the cost equation.
  2. **Move to slower cash RV / invoice-spread / spline books (Book C, days to weeks)**: intraday futures flies have tiny amplitude (`0.05`–`0.25` bp) relative to two-to-three-leg execution cost; cash on-the-run vs off-the-run spline residuals and swap/invoice spreads carry multi-basis-point dislocations over multi-day horizons.
  3. **Condition on policy-rate uncertainty (MOVE / front-end implied vol)**: fading curvature dislocations works when the front end is anchored (ZIRP/QE or liquidity-driven stress) and fails during active central-bank hiking cycles.

## (g) Plain-language explanation

When large bond trades push one part of the US Treasury yield curve out of line with another during the trading day, prices really do tend to snap back afterward—especially in three-leg "butterfly" spreads comparing middle maturities against short and long bonds. The problem is math, not market behavior: because a curve or butterfly trade requires buying and selling two or three futures contracts at once, you pay execution costs on every leg, while the snap-back is small. On the headline 2-year versus 10-year curve rule, the snap-back earns about 0.05 basis points per trade before costs, but turns negative after desk execution costs, losing roughly $200 a day in 2010–2018 and $164 a day in 2019–2022. Even after testing more than 3,100 variations—focusing on purer curvature trades, holding to the 3 p.m. settlement, skipping Fed meeting days, and trading smaller sizes—the best portfolio only earned about $93 a day in 2010–2018 and shrank to $28 a day (statistically indistinguishable from zero) in 2019–2022, losing money once the Fed began hiking rates aggressively in 2021–2022. Intraday curve reversion in Treasury futures is not a viable standalone strategy when crossing the spread; harvesting the real underlying snap-back would require passive spread execution or slower multi-day cash relative-value trades.
