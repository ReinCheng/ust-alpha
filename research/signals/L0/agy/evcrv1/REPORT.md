# EVCRV-1 (Amendment 1) — Independent Second Screen

- **Card:** L0 batch 12, J4 `EVCRV-1` with Amendment 1 (`research/signals/L0/batch_2026-12-07_b12_clocks.md`)
- **Screener / Run ID:** Antigravity (`agy-r0-20261207`)
- **Sample:** Development only (`2010-06-07` .. `2018-12-31`, `8.5695` years; extract `data/studies/l0b11`)
- **Decision Cost:** `desk-v1` at USD 3k DV01 per leg per order (two orders per leg per round trip; parameters private and omitted)
- **Stress Cost:** 1 historical CME minimum tick per leg on the trade date (`ZT` `1/128` throughout `2010-2018`, `ZF` `1/128`, `ZN` `1/64`, `ZB` `1/32`) + USD 2.50 per contract per round trip

## 1. Verdict: FAIL — Stops at L0

Amended **H1a** (`EVCRV-1/H1a/agy2s10s`) fails every one of the four batch-12 L1 pass criteria on development:

| Pass-to-L1 Criterion (Batch 12 / PROCESS §1) | Threshold | H1a Observed | Pass? |
|---|---|---|---|
| Net NW $t$ (5 lags, one obs per trade) | $\ge 2.00$ | `+1.30` (`+0.1193` bp net, $n=172$) | **FAIL** |
| Sub-periods positive ($\ge 2$ of 3) **and** `2016-18` positive | $\ge 2/3$ and `2016-18` $> 0$ | 2 of 3 (`2010-12`, `2013-15`), `2016-18` = `-0.0832` bp | **FAIL** |
| Mean gross / desk-v1 two-leg round trip | $\ge 3.00\times$ | `2.32x` (`+0.2095` bp gross) | **FAIL** |
| 4-year validation MDE $\le$ development mean | $\text{MDE} \le \bar{r}_{\text{net}}$ | `0.3640` bp $> 0.1193$ bp net (and $> 0.2095$ bp gross) | **FAIL** |

None of the four secondaries (`Saa`, `Sba`, `Sca`, `Sda`) passes Holm-Bonferroni at 5% (smallest Holm two-sided $p = 0.3227$, one-sided $p = 0.1614$), and all five variants are negative in `2016-18` net of `desk-v1` and strongly negative under tick stress.

## 2. Specification & Implementation Checks

- **Calendar:** `calendars/us_bls_0830.csv` has 472 rows total and **445 unique release dates** in `2010-06-07..2018-12-31` (103 CPI, 103 PPI, 103 Import/Export, 102 NFP `empsit`, 34 ECI; zero multi-release dates; all stamped `08:30` ET). NFP + CPI accounts for **205** development dates.
- **Clocks (America/New_York):** Bars are stamped at UTC start (`ts`) and known at `ts + 1 min`.
  - Signal: $c_5 = \Delta y_{\text{long}}(08{:}29 \to 08{:}35) - \Delta y_{\text{short}}(08{:}29 \to 08{:}35)$, known at 08:36 NY.
  - Yield proxy: $\Delta y_R(t_1 \to t_2) = -(P_R(t_2)/P_R(t_1) - 1) \times 10^4 / D_R$, with fixed duration proxies from `src/ustalpha/ta/engine.py` plus ZT = 1.9 (`ZT: 1.9`, `ZF: 4.4`, `ZN: 6.3`, `ZB: 15.0`).
  - Trade: fade $c_5$ (`side = +1` flattener: long `long_root`, short `short_root` when $c_5 > 0$; each leg USD 3k DV01). Entry = close of `08:36` bar; exit = close of `10:00` bar (`11:30` for `Saa`).
- **Amendment 1 threshold:** On each release date $s$, compute the median of $|c_5|$ over the **40 strictly prior release dates that have a defined, non-zero $c_5$**. Missing bars and $c_5 = 0$ are skipped and excluded from the 40-event history without voiding subsequent thresholds. Trade when $|c_5| \ge \text{threshold}$.
- **Tick audit (2010–2018):** Direct inspection of minimum non-zero close-to-close increments on release dates confirms `ZT = 1/128` (`0.0078125`), `ZF = 1/128`, `ZN = 1/64`, and `ZB = 1/32` throughout development (CME halved ZT to `1/256` on 2019-01-14, after development ends). Stress costs use the historical `1/128` ZT tick (`tick-v1` on the trade date).
- **Rolls & missing bars:** Every bar is matched to `rolls.parquet` front `instrument_id`, on-day only; contract identity is verified across `08:29`, `08:35`, `08:36`, and exit bars (0 contract mismatches). Missing entry/exit/signal bars are never forward-filled for trade P&L.

## 3. Headline Results (Development, `2010-06-07`..`2018-12-31`)

All P&L figures are in yield bp per USD 3k DV01 per leg; NW $t$-stats use Bartlett weights with 5 lags (one observation per trade).

| Variant | Candidate ID | $n$ | Gross (bp) | Gross NW $t$ (OLS $t$) | Gross / RT | Net (bp) | Net NW $t$ | Stress Net (bp) | Stress NW $t$ | Hit (Net) | Proj. Val $N$ (4y) | Val MDE (bp) | Holm $p$ (2-sided) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **H1a** | `EVCRV-1/H1a/agy2s10s` | 172 | +0.2095 | +2.28 (+1.68) | 2.32x | +0.1193 | +1.30 | -0.4542 | -4.92 | 51.7% | 80.28 | 0.3640 | *(primary)* |
| **Saa** | `EVCRV-1/Saa/agyexit1130` | 163 | +0.2289 | +1.84 (+1.49) | 2.54x | +0.1387 | +1.11 | -0.4349 | -3.47 | 51.5% | 76.08 | 0.4507 | 0.5318 |
| **Sba** | `EVCRV-1/Sba/agy5s30s` | 192 | -0.0276 | -0.31 (-0.33) | -0.40x | -0.0967 | -1.07 | -0.3790 | -4.21 | 46.4% | 89.62 | 0.2444 | 0.5318 |
| **Sca** | `EVCRV-1/Sca/agynofilter` | 382 | +0.1826 | +2.74 (+2.26) | 2.02x | +0.0924 | +1.39 | -0.4823 | -7.24 | 52.9% | 178.31 | 0.2369 | 0.4972 |
| **Sda** | `EVCRV-1/Sda/agynfpcpi` | 106 | +0.3761 | +2.30 (+2.20) | 4.17x | +0.2859 | +1.75 | -0.2879 | -1.75 | 53.8% | 49.48 | 0.5015 | 0.3227 |

**Notes on validation MDE & secondary `Sda`:**
- Validation MDE follows PROCESS §1 ($\text{MDE} = 2.0 \times \text{sd}_{\text{net}} / \sqrt{N_{\text{val}}}$) over a 4-year validation window (`2019-2022`), projecting $N_{\text{val}} = 4 \times n / 8.5695$. Because validation starts with a warmed-up 40-event history, post-warmup rates yield slightly larger projected counts (e.g., H1a: $N_{\text{val,post-warmup}} = 88.27$, $\text{MDE} = 0.3471$ bp; 80%-power $2.80 \times \text{sd}/\sqrt{N}$ is `0.5099` bp), which still far exceeds H1a's net mean (`+0.1193` bp).
- For **Sda** (NFP & CPI only), the primary reading above applies the H1a all-BLS 40-event median threshold and trades only on NFP/CPI dates ($n=106$, net `+0.2859` bp, NW $t = +1.75$, Holm $p = 0.3227$). Under the stricter alternative reading where the 40-event median is computed strictly over prior NFP & CPI dates only (`Sda_own_history`), warmup consumes ~20 months and performance weakens further: $n=73$, gross `+0.2341` bp (`2.59x`, NW $t = +1.36$), net `+0.1439` bp (NW $t = +0.84$), stress `-0.4293` bp, `2016-18` net `-0.0521` bp. Neither reading survives Holm or `2016-18`.

## 4. Sub-Period and Annual Stability

### Sub-Periods (`2010-12`, `2013-15`, `2016-18`)

| Variant | 2010–12 ($n$, Gross / Net, NW $t$) | 2013–15 ($n$, Gross / Net, NW $t$) | 2016–18 ($n$, Gross / Net, NW $t$) |
|---|---:|---:|---:|
| **H1a** | 44: +0.3895 / +0.2993 (+1.51) | 64: +0.2882 / +0.1980 (+1.25) | 64: +0.0070 / **-0.0832** (-0.79) |
| **Saa** | 40: +0.4151 / +0.3249 (+1.70) | 62: +0.3408 / +0.2505 (+1.01) | 61: -0.0069 / **-0.0972** (-0.61) |
| **Sba** | 41: -0.1983 / -0.2674 (-1.10) | 84: +0.0959 / +0.0268 (+0.22) | 67: -0.0780 / **-0.1471** (-1.18) |
| **Sca** | 118: +0.2590 / +0.1688 (+1.09) | 129: +0.3073 / +0.2171 (+2.12) | 135: -0.0033 / **-0.0935** (-1.26) |
| **Sda** | 26: +0.7812 / +0.6909 (+1.93) | 39: +0.4669 / +0.3766 (+1.34) | 41: +0.0330 / **-0.0572** (-0.37) |

### Yearly Net Mean (bp) and Trade Count ($n$)

| Year | H1a Net ($n$) | Saa Net ($n$) | Sba Net ($n$) | Sca Net ($n$) | Sda Net ($n$) |
|---|---:|---:|---:|---:|---:|
| 2010 | — (0, warmup) | — (0, warmup) | — (0, warmup) | +0.6146 (26) | — (0, warmup) |
| 2011 | +0.2997 (21) | +0.1621 (19) | -0.4640 (19) | +0.0183 (47) | +1.1895 (11) |
| 2012 | +0.2988 (23) | +0.4721 (21) | -0.0976 (22) | +0.0684 (45) | +0.3253 (15) |
| 2013 | +0.3427 (23) | +0.3817 (23) | +0.1305 (26) | +0.3790 (41) | +0.6003 (14) |
| 2014 | -0.1263 (18) | +0.1599 (19) | -0.1068 (28) | +0.0156 (39) | +0.5210 (11) |
| 2015 | +0.3072 (23) | +0.1858 (20) | +0.0617 (30) | +0.2419 (49) | +0.0396 (14) |
| 2016 | -0.0013 (22) | +0.1166 (21) | -0.4651 (20) | -0.1444 (47) | +0.1468 (13) |
| 2017 | -0.0816 (22) | +0.0133 (21) | -0.0504 (24) | -0.1826 (44) | -0.0734 (16) |
| 2018 | -0.1750 (20) | -0.4555 (19) | +0.0284 (23) | +0.0499 (44) | -0.2567 (12) |

The 2s10s reversion edge decays steadily across the decade: H1a gross falls from `+0.39` bp (`2010-12`) to `+0.29` bp (`2013-15`) to `+0.01` bp (`2016-18`), with three consecutive negative net years in 2016, 2017, and 2018.

## 5. Impulse-Response Path (H1a, 15-Minute Steps from 08:36 Entry)

Mean cumulative gross P&L (bp) from the `08:36` bar close to each checkpoint (causal as-of last traded bar $\le t$ on intermediate minutes where ZT has no trade; exact bars at `08:36` and `10:00` for all $n=172$):

| Offset | NY Clock | Exact Bars | All Dev Mean (bp) | $\pm 1.96\text{ SE}$ (bp) | 2010–12 (bp) | 2013–15 (bp) | 2016–18 (bp) |
|---:|---|---:|---:|---:|---:|---:|---:|
| +0m | 08:36 | 172 / 172 | +0.0000 | [0.000, 0.000] | +0.0000 | +0.0000 | +0.0000 |
| +15m | 08:51 | 158 / 172 | +0.1232 | [-0.014, +0.260] | +0.0577 | +0.1584 | +0.1331 |
| +30m | 09:06 | 160 / 172 | +0.2380 | [+0.047, +0.429] | +0.3290 | +0.2003 | +0.2131 |
| +45m | 09:21 | 161 / 172 | +0.1828 | [-0.018, +0.384] | +0.0893 | +0.2632 | +0.1665 |
| +60m | 09:36 | 163 / 172 | +0.1791 | [-0.049, +0.407] | +0.1827 | +0.1844 | +0.1712 |
| +75m | 09:51 | 157 / 172 | +0.1729 | [-0.070, +0.416] | +0.2333 | +0.2132 | +0.0910 |
| +84m | 10:00 | 172 / 172 | +0.2095 | [-0.034, +0.453] | +0.3895 | +0.2882 | +0.0070 |

*Exploratory observation only (not a card rule):* The mean gross curve reversion occurs largely within the first 30 minutes (`+0.2380` bp at `09:06`, positive in all three sub-periods including `+0.2131` bp in `2016-18`) before drifting flat/giving back in `2016-18` into `10:00`. Even at `+30m`, however, gross is still below `3x` the two-leg desk round trip and well below historical tick stress.

## 6. Concentration, Level Exposure, and Execution Sensitivity (PROCESS §2c)

| Variant | Top-5 Share of Net | Best Trade Share | Without Best Year (Year, $n$, Net bp, NW $t$) | Without Best 1% ($n$, Net bp, NW $t$) | Level $\beta$ (to long leg $\Delta y$) | Level-Residual Net (bp, NW $t$) |
|---|---:|---:|---|---|---:|---|
| **H1a** | **117.6%** | 25.9% | drop 2013 ($n=149$): +0.0848 (+0.89) | $n=170$: +0.0595 (+0.76) | +0.045 ($R^2=0.005$) | +0.1223 (+1.33) |
| **Saa** | **126.0%** | 31.8% | drop 2012 ($n=142$): +0.0893 (+0.66) | $n=161$: +0.0560 (+0.46) | -0.029 ($R^2=0.002$) | +0.1332 (+1.07) |
| **Sba** | *(total net < 0)* | *(total net < 0)* | drop 2013 ($n=166$): -0.1323 (-1.31) | $n=190$: -0.1346 (-0.74) | +0.031 ($R^2=0.003$) | -0.0950 (-1.06) |
| **Sca** | 73.0% | 16.3% | drop 2010 ($n=356$): +0.0542 (+0.87) | $n=378$: +0.0376 (+0.72) | -0.010 ($R^2=0.000$) | +0.0896 (+1.35) |
| **Sda** | 79.6% | 17.5% | drop 2011 ($n=95$): +0.1813 (+1.23) | $n=104$: +0.1913 (+1.52) | +0.018 ($R^2=0.001$) | +0.2908 (+1.77) |

- **Level neutrality:** The 2s10s DV01-matched leg sizing is cleanly level-neutral (`beta = +0.045`, `R^2 = 0.0045`); removing ZN level exposure leaves H1a net virtually unchanged (`+0.1223` bp, NW $t = +1.33$).
- **Concentration:** H1a's positive net total (`+20.51` bp across 172 trades) is more than accounted for by its top 5 trades (`+24.12` bp, 117.6% share); dropping the top 1% (2 trades) halves the net mean to `+0.0595` bp (NW $t = +0.76$).
- **Release-type heterogeneity (H1a, descriptive):** NFP (`empsit`, $n=69$, net `+0.2900` bp, NW $t=+1.33$), CPI ($n=37$, net `+0.2782` bp, NW $t=+1.17$), and Import/Export ($n=29$, net `+0.2165` bp, NW $t=+1.06$) are positive, while PPI ($n=27$, net `-0.5528` bp, NW $t=-3.22$) and ECI ($n=10$, net `-0.1143` bp) lose.
- **Execution sensitivity (+1 minute entry delay):** Entering at the close of the `08:37` bar instead of `08:36` cuts H1a gross from `+0.2095` to `+0.1439` bp (`1.60x` RT) and net from `+0.1193` to `+0.0537` bp (NW $t = +0.62$, $n=170$). Because top-of-book depth is thinned right after 08:30 releases (PROCESS §3), `desk-v1` is a floor; the true execution cost sits between `desk-v1` and tick stress (`-0.4542` bp).

## 7. Skipped Events by Reason & Data Hygiene

Every variant accounts for 100% of its calendar events (`traded + sum(skipped) == total_calendar_events`):

| Variant | Total Dates | Traded | Missing Signal Bar | Zero `c5` | Warmup (<40) | Below Median | Missing Entry Bar | Missing Exit Bar |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **H1a** | 445 | 172 | 27 | 8 | 40 | 192 | 2 | 4 |
| **Saa** | 445 | 163 | 27 | 8 | 40 | 192 | 2 | 13 |
| **Sba** | 445 | 192 | 2 | 5 | 40 | 206 | 0 | 0 |
| **Sca** | 445 | 382 | 27 | 8 | 0 | 0 | 16 | 12 |
| **Sda** | 205 | 106 | 2 | 1 | 18 | 75 | 1 | 2 |

- **Missing-bar attribution:** Two release dates have no bars in any Treasury root: `2014-10-03` (known Databento vendor gap) and `2017-04-14` (Good Friday CPI). All other missing signal, entry, and 10:00 exit bars in 2s10s are sparse `ZT` 1-minute bars (`ZT_0835`: 26, `ZT_0829`: 3, `ZT_entry_08:36`: 2 in H1a / 16 in Sca, `ZT_exit_10:00`: 4 in H1a / 12 in Sca). For `Saa` (`11:30` exit), 13 selected dates lack a `ZT` `11:30` bar (2 of which also lack `ZN` `11:30`). Zero duplicate `(session_date, ny_tod)` bars and zero intra-session contract mismatches were found across all four roots.

## 8. Causality Verification

Corrupting every bar strictly after `08:36` NY (entry/signal untouched, all subsequent OHLCV overwritten with uniform random noise) leaves every decision (`c5`, threshold, skip reason, traded dates, and sides) **bit-for-bit identical** across all five variants (`H1a`, `Saa`, `Sba`, `Sca`, `Sda`). The stronger check corrupting every bar strictly after `08:35` NY also leaves all signal/threshold/direction decisions **bit-for-bit identical** across all five variants. Both checks are enforced in `screen.py` and `test_screen.py`.

## 9. Artifacts & Reproducibility

- Script: `research/signals/L0/agy/evcrv1/screen.py`
- Tests: `research/signals/L0/agy/evcrv1/test_screen.py`
- Aggregates: `research/signals/L0/agy/evcrv1/results.json`
- Trials log: `research/signals/L0/agy/evcrv1/trials.jsonl` (134 records across the 5 candidates; `run_id = "agy-r0-20261207"` per brief; note that `ustalpha.decisions.RUN` currently lists `gemini` rather than `agy`, while all other `validate_trial` constraints pass)
- Reproduce: `uv run --locked python research/signals/L0/agy/evcrv1/screen.py` and `uv run --locked pytest research/signals/L0/agy/evcrv1/test_screen.py`
