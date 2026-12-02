# ZQ-1 · The Risk Premium in Fed Funds Futures (Gemini Independent Study)

**Verdict: REJECT H1 (decides ZQ-1: `reject`, not eligible for holdout) and REJECT H2 (decided separately: `reject`, not eligible for holdout).**

Buying the six-month-ahead 30-day Fed funds future (ZQ) at each month-end and holding it to cash settlement lost **-0.50 bp/trade** net of costs across the 2010–2018 development window (NW `t = -0.25`, `n = 97`) and **-7.14 bp/trade** outside the zero lower bound in 2016–2018 (NW `t = -1.90`, `n = 36`), firing both Kill Criterion 1 and Kill Criterion 3. Validation (2019–2022, `n = 48`) averaged **+1.54 bp/trade** (NW `t = +0.09`), a near-zero net cancellation of the 2020 COVID cut windfall (`+57.09 bp/trade` in 2020, peaking at `+143.92 bp` on `2020-06`) against the 2022 hiking-cycle drawdown (`-64.73 bp/trade` in 2022, trough `-134.31 bp` on `2022-08`); dropping the single largest trade flips validation negative (`-1.49 bp`). Real-time Piazzesi–Swanson OLS conditioning (H2) earned **+1.58 bp/trade** in development (NW `t = +0.50`, `n = 56`) only because its slope on the futures rate inverted to negative (`b = -0.1329 bp/bp`) during 2017–2018, which then whipsawed it short into the 2019–2020 cuts and long into the 2022 hikes for **-9.80 bp/trade** in validation (NW `t = -0.62`, `n = 48`), firing H2 Kill Criterion 2.

All computations are reproduced deterministically by [study.py](study.py) and stored in [results.json](results.json). Every self-check passed, including a full causal corruption test perturbing **10,487,735** future ZQ settlement rows plus future payroll and EFFR observations across all 145 H1 entries and 104 H2 entries with bit-identical entry prices, ticks, H2 forecasts, and H2 positions.

---

## (a) Methodology, Implementation Choices, and Deviations

We implement the pre-registration in [README.md](../README.md) literally on the read-only study extract (`ustalpha.studies.zq1`, last trade date `2022-12-30`; holdout contract months `2023-01..2026-10` physically absent):

- **Contract identification and windows.** Outright ZQ contracts are keyed by the year-month of `expiration` (never symbol alone, because CME reuses symbols across decades). Windows are assigned by contract month (the settlement month) per `configs/holdouts.toml` `[zq1]`: development `2010-12..2018-12` (`n = 97` for `n = 6`), validation `2019-01..2022-12` (`n = 48`), evaluated strictly separately and never pooled.
- **Entry, realized rate, excess return, and costs.** Entry is the non-final settlement on the last trading day of calendar month `t` for contract month `t + n`. The realized rate of month `m` is the calendar-day average of official EFFR (`macro("effr")`), carrying the prior business day's rate over weekends and holidays (`2022-12-31` Saturday carries `2022-12-30` Friday's rate). Gross excess return is `100 * ((100 - realized_rate_pct) - P_entry)` in bp of rate. Costs are `100 * tick_on_entry + 2.50 / (5e6 * 1e-4 / 12) = 0.25 + 0.06 = 0.31 bp` once per trade (cash settled). For SR3 (`USD 25.00/bp`), fee is `2.50 / 25.00 = 0.10 bp` plus one tick (`0.25 bp` from extract `tick`, `0.35 bp` total).
- **H2 expanding OLS.** At each entry month `t`, OLS regresses past settled gross excess returns `rx^(6)` (in bp, all earlier trades with contract month `cm <= t`, requiring `>= 36` settled trades) on an intercept, entry futures rate `f^(6)` (in bp), and 12-month log growth of `payems` for reference month `t - 1` (in bp). Position is `+1` if fitted value `> 0`, `-1` if `< 0`.
- **Statistics.** Bartlett Newey–West HAC `t`-statistics with lag `max(floor(4 * (T / 100)^(2/9)), n - 1)`. Two-sided conditioner contrasts use OLS `net_bp ~ 1 + indicator` with the same Bartlett HAC lag. Holm–Bonferroni covers the 17 pre-registered development tests (12 horizon cells one-sided + 5 conditioners two-sided). Deflated Sharpe follows Bailey and Lopez de Prado (2014) using the cross-sectional variance of the 12 horizon per-trade Sharpes.

**Deviations and clarifications where the pre-registration left degrees of freedom:**
1. **No deviations from the primary H1 or H2 rules.**
2. **H-Z1 and H-Z2 expanding medians.** Started at the first study entry month (`2010-06`, matching ZQ availability) and computed causally over `s <= t` (inclusive of entry `t`, known at `t`, classifying all 97 development trades). Strictly prior (`s < t`) and full-history (`1940+`) payroll medians are reported alongside as sensitivities; none changes any conclusion.
3. **H2 settlement-date publication nuance.** Literally following `(contract month <= t)` uses month `t`'s full calendar EFFR at month-end `t` even though the NY Fed publishes day `d_t`'s EFFR on the next business morning (and `2020-06-30` is absent from ZQ, making `2020-06`'s entry date `2020-06-29`, one day before month-end). We implement `cm <= t` literally as primary and report strictly published `cm <= t - 1` in robustness (which worsens validation from `-9.80 bp` to `-15.29 bp`).
4. **15th-of-month robustness entry.** Implemented as last trading day `<= 15th` (causal) and cross-checked with first trading day `>= 15th` (near-identical: `-0.42` vs `-0.45 bp` in development).
5. **SR3 validation cadence.** Quarterly IMM contracts (`H, M, U, Z`) entered at the last trading day of Feb/May/Aug/Nov (immediately before the reference quarter starts, so zero days of SOFR have accrued) for expirations in `2019-01..2022-12`, with monthly month-end entries (`ref_ym > tm`) reported as a cross-check.
6. **Tick-size metadata audit.** Because the extract's `tick` column reports `0.0025` for all ZQ `n = 1..12` while actual settlements for `n >= 2` lie 100% on the `0.0050` grid (see Section (e)), headline results follow the extract's `tick` (`0.31 bp` cost) literally, and robustness adds the actual deferred half-tick cost (`0.56 bp` at `1.0x`, `0.81 bp` at `1.5x`).

---

## (b) Primary Results and Kill-Criteria Verdicts

### H1 Primary (`n = 6`, long 1 ZQ contract)

| Window (contract months) | `n` | Gross bp (NW `t`) | Cost bp | Net bp (NW `t`, lag) | Ann. net bp | Per-trade SR | Hit rate |
|---|---:|---:|---:|---:|---:|---:|---:|
| Development (`2010-12..2018-12`) | 97 | `-0.19 (-0.09)` | `0.31` | **`-0.50 (-0.25, L=5)`** | `-1.00` | `-0.051` | `59.8%` |
| Dev 2010–2015 (ZLB era) | 61 | `+3.73 (+3.20)` | `0.31` | `+3.42 (+2.93, L=5)` | `+6.84` | `+0.739` | `77.0%` |
| Dev 2016–2018 (outside ZLB kill) | 36 | `-6.83 (-1.82)` | `0.31` | **`-7.14 (-1.90, L=5)`** | `-14.29` | `-0.571` | `30.6%` |
| Validation (`2019-01..2022-12`) | 48 | `+1.85 (+0.10)` | `0.31` | **`+1.54 (+0.09, L=5)`** | `+3.07` | `+0.026` | `43.8%` |

- **H1 Development concentration:** median `+1.36 bp`; 5% winsorised mean `-0.51 bp` (`q05 = -20.05`, `q95 = +11.54`); largest positive trade `2016-06` (`+19.92 bp`, mean without `-0.71 bp`, `t = -0.36`); largest absolute trade `2017-04` (`-27.41 bp`, mean without `-0.22 bp`, `t = -0.11`); leave-one-out NW `t` range **`[-0.36, -0.11]`** (negative under every single deletion).
- **H1 Dev 2016–2018 concentration:** median `-7.54 bp`; 5% winsorised mean `-7.24 bp`; largest positive `2016-06` (`+19.92 bp`, mean without `-7.92 bp`, `t = -2.28`); largest absolute `2017-04` (`-27.41 bp`, mean without `-6.56 bp`, `t = -1.81`); LOO NW `t` range **`[-2.28, -1.79]`**.
- **H1 Validation concentration:** median `-0.57 bp`; 5% winsorised mean `+2.80 bp` (`q05 = -89.86`, `q95 = +130.29`); largest trade `2020-06` (`+143.92 bp`, **mean without `-1.49 bp`**, `t = -0.09`); LOO NW `t` range **`[-0.09, +0.27]`** (max when dropping `2022-08`, `-134.31 bp`).

### H2 Primary (`n = 6`, real-time expanding Piazzesi–Swanson OLS)

| Window (contract months) | `n` (L / S) | Gross bp (NW `t`) | Cost bp | Net bp (NW `t`, lag) | Ann. net bp | Per-trade SR | Hit rate |
|---|---:|---:|---:|---:|---:|---:|---:|
| Development (`2014-05..2018-12`) | 56 (35 / 21) | `+1.89 (+0.60)` | `0.31` | **`+1.58 (+0.50, L=5)`** | `+3.15` | `+0.132` | `62.5%` |
| Validation (`2019-01..2022-12`) | 48 (33 / 15) | `-9.49 (-0.60)` | `0.31` | **`-9.80 (-0.62, L=5)`** | `-19.60` | `-0.166` | `29.2%` |

- **H2 Development concentration:** median `+1.46 bp`; 5% winsorised mean `+1.70 bp`; largest positive `2016-06` (`+19.92 bp`, mean without `+1.24 bp`, `t = +0.39`); largest absolute `2017-04` (`-27.41 bp`, mean without `+2.10 bp`, `t = +0.71`); LOO NW `t` range **`[+0.39, +0.71]`**.
- **H2 Validation concentration:** median `-3.58 bp`; 5% winsorised mean `-8.53 bp`; largest trade `2020-06` (`+143.92 bp`, mean without `-13.07 bp`, `t = -0.90`); LOO NW `t` range **`[-0.90, -0.48]`** (negative under every single deletion).
- **H2 fitted OLS coefficients (`rx_bp = a + b * f6_bp + c * dNFP_bp`):**
  - End of development trade (`cm = 2018-12`, entry `2018-06`, 91 settled trades): `a = +6.59 bp`, **`b = -0.1329 bp/bp`** (`-13.29 bp/%`), `c = -0.0089 bp/bp` (`-0.89 bp/%`). (Refit using all 97 settled trades through `2018-12`: `a = +5.98`, `b = -0.0900`, `c = -0.0126`.)
  - End of validation trade (`cm = 2022-12`, entry `2022-06`, 139 settled trades): `a = -0.15 bp`, **`b = +0.0855 bp/bp`** (`+8.55 bp/%`), `c = -0.0033 bp/bp` (`-0.33 bp/%`). (Refit through `2022-12`, 145 trades: `a = +2.26`, `b = +0.0027`, `c = -0.0175`.)

### Kill-Criteria Verdicts (Section 7 of Pre-Registration)

| Hypothesis | Criterion | Observed | Fires? | Verdict |
|---|---|---|---:|---|
| **H1 (decides ZQ-1)** | 1. Dev `mean_net <= 0` or `NW t < 1.0` | `-0.50 bp`, `t = -0.25` | **YES** | **REJECT** |
| **H1** | 2. Val `mean_net <= 0` | `+1.54 bp` (`t = +0.09`) | No (noise) | — |
| **H1** | 3. Dev `2016-2018` `mean_net <= 0` | `-7.14 bp` (`t = -1.90`) | **YES** | **REJECT** |
| **H1** | 4. Holdout (`2023-01..2026-10`) | Absent from extract | Not run | **REJECT (ineligible)** |
| **H2 (separate)** | 1. Dev `mean_net <= 0` | `+1.58 bp` (`t = +0.50`) | No (weak) | — |
| **H2** | 2. Val `mean_net <= 0` | `-9.80 bp` (`t = -0.62`) | **YES** | **REJECT** |
| **H2** | 3. Holdout (`2023-01..2026-10`) | Absent from extract | Not run | **REJECT (ineligible)** |

![ZQ-1 per-trade net excess returns by contract month](fig1_trade_returns.png)

![ZQ-1 cumulative net P&L by window](fig2_cumulative_pnl.png)

---

## (c) Comparison with Piazzesi and Swanson (2008), Cieslak (2018), and Diercks and Carl (2019)

- **Magnitude collapse.** Piazzesi and Swanson (2008) reported `+30.7 bp/trade` (`61 bp/yr`, HAC `t = 2.7`) at `n = 6` over 1988–2005 (and ~`+21 bp/trade` post-1994). Over 2010–2018 we observe **`-0.50 bp/trade`** (`-1.00 bp/yr`, `t = -0.25`), and across horizons `n = 1..9` every single development net mean is negative (`-0.55` to `-0.14 bp`). Validation (`+1.54 bp/trade`, `t = +0.09`) is an order of magnitude smaller than Piazzesi–Swanson and sits inside +/-144 bp macro policy-surprise swings.
- **Why the 1988–2005 result did not survive.** Our results align directly with **Diercks and Carl (2019)** and **Cieslak (2018)**: realized futures-minus-EFFR excess returns are dominated by ex-post monetary policy surprises, not a steady risk premium. Piazzesi and Swanson's 1988–2005 sample spanned a secular disinflation from ~9% to ~1% with three easing cycles (1990–1992, 1998, 2001–2003) that repeatedly surprised futures downward. By contrast, our 2010–2022 sample contains: (i) a ZLB floor (2010–2015) where futures repeatedly priced small liftoffs that were delayed (`+3.42 bp/trade`, `t = +2.93`, bounded by the ZLB asymmetry), followed by (ii) two hiking cycles (2016–2018 at `-7.14 bp/trade`, and 2022 at `-64.73 bp/trade`) that futures systematically underpriced, and (iii) one sudden pandemic easing shock (2020 at `+57.09 bp/trade`).
- **Why H2 failed.** In Piazzesi–Swanson, higher `f^(6)` and weaker payrolls predicted larger positive excess returns (`b > 0`, `c < 0`). In 2010–2018, low `f^(6)` coincided with ZLB liftoff-delay gains while rising `f^(6)` coincided with 2016–2018 hiking losses, driving the real-time OLS slope on `f^(6)` to **`b = -0.1329 bp/bp`**. That sign inversion rescued H2 in 2018 (`+11.73 bp/trade`, 12/12 short wins) but kept H2 **100% short through all of 2019 (`-15.33 bp/trade`) and into March 2020 (`-83.58 bp` on `2020-03`)**. The subsequent COVID shock flipped `b` back to positive (`+0.072` to `+0.085`), locking H2 **100% long through all of 2021 and 2022 (`-64.73 bp/trade` in 2022)**. An expanding two-variable OLS is structurally one policy cycle behind every regime turn.

---

## (d) Year-by-Year Breakdown, ZLB, Conditioners, Multiple Testing, SR3, Robustness, and Exploratory Variants

### By Year of Contract Month (`n = 6`)

| Year | Window | `n` | H1 Mean Net bp | H1 Median bp | H1 Hit | H1 Min / Max bp | H2 Mean Net bp (`n`, L/S) |
|---|---|---:|---:|---:|---:|---:|---:|
| 2010 | dev | 1 | `+5.37` | `+5.37` | `100%` | `+5.37 / +5.37` | — |
| 2011 | dev | 12 | `+7.34` | `+7.60` | `100%` | `+2.51 / +10.79` | — |
| 2012 | dev | 12 | `-0.98` | `-1.32` | `33%` | `-5.96 / +7.50` | — |
| 2013 | dev | 12 | `+2.43` | `+3.65` | `67%` | `-2.66 / +6.17` | — |
| 2014 | dev | 12 | `+2.15` | `+1.56` | `92%` | `-0.12 / +6.55` | `-0.75` (`8`, 2/6) |
| 2015 | dev | 12 | `+6.01` | `+5.89` | `92%` | `-1.28 / +15.42` | `+6.01` (`12`, 12/0) |
| 2016 | dev | 12 | `+4.72` | `+7.02` | `75%` | `-17.81 / +19.92` | `+4.72` (`12`, 12/0) |
| 2017 | dev | 12 | `-13.81` | `-18.65` | `17%` | `-27.41 / +4.30` | `-14.60` (`12`, 9/3) |
| 2018 | dev | 12 | `-12.35` | `-13.19` | `0%` | `-20.04 / -1.79` | `+11.73` (`12`, 0/12) |
| 2019 | val | 12 | `+14.71` | `+14.46` | `75%` | `-6.81 / +45.86` | `-15.33` (`12`, 0/12) |
| 2020 | val | 12 | `+57.09` | `+46.90` | `58%` | `-17.12 / +143.92` | `+41.78` (`12`, 9/3) |
| 2021 | val | 12 | `-0.92` | `-0.57` | `33%` | `-5.33 / +1.38` | `-0.92` (`12`, 12/0) |
| 2022 | val | 12 | `-64.73` | `-78.81` | `8%` | `-134.31 / +0.25` | `-64.73` (`12`, 12/0) |

### Zero Lower Bound (`f(1) < 0.25%` at Entry) vs Non-ZLB

| Window | Regime | `n` | Mean Net bp (NW `t`) | Median bp | 5% Winsor bp | Hit | LOO `t` range |
|---|---|---:|---:|---:|---:|---:|---:|
| Development | ZLB (`f(1) < 0.25%`) | 66 | `+3.25 (+3.06)` | `+2.08` | `+3.28` | `75.8%` | `[+2.85, +3.29]` |
| Development | Non-ZLB (`f(1) >= 0.25%`) | 31 | `-8.49 (-2.23)` | `-11.23` | `-8.66` | `25.8%` | `[-2.77, -2.10]` |
| Validation | ZLB (`f(1) < 0.25%`) | 24 | `-17.75 (-1.41)` | `-2.85` | `-15.81` | `20.8%` | `[-1.43, -1.36]` |
| Validation | Non-ZLB (`f(1) >= 0.25%`) | 24 | `+20.82 (+0.93)` | `+15.09` | `+22.41` | `66.7%` | `[+0.76, +1.41]` |

Even the ZLB regime effect inverted out of sample: in 2010–2015 the ZLB paid (`+3.25 bp`) because liftoff kept slipping, whereas in 2020–2022 entries at the ZLB lost (`-17.75 bp`) because the 2022 liftoff came faster and steeper than futures priced.

### Secondary Family: 12 Horizons + 5 Conditioners (17-Test Holm & Deflated Sharpe)

| Horizon | Dev `n` | Dev Net bp (NW `t`, L) | Dev Ann. bp | One-sided `p` | Holm `p` (17) | Val `n` | Val Net bp (NW `t`) |
|---|---:|---:|---:|---:|---:|---:|---:|
| `n = 1` | 102 | `-0.15 (-0.90, L=4)` | `-1.79` | `0.8167` | `1.000` | 48 | `+0.96 (+0.64)` |
| `n = 2` | 101 | `-0.14 (-0.32, L=4)` | `-0.81` | `0.6243` | `1.000` | 48 | `+2.91 (+0.72)` |
| `n = 3` | 100 | `-0.14 (-0.19, L=4)` | `-0.56` | `0.5768` | `1.000` | 48 | `+3.35 (+0.51)` |
| `n = 4` | 99 | `-0.33 (-0.33, L=3)` | `-0.99` | `0.6310` | `1.000` | 48 | `+2.61 (+0.28)` |
| `n = 5` | 98 | `-0.46 (-0.32, L=4)` | `-1.11` | `0.6247` | `1.000` | 48 | `+2.01 (+0.15)` |
| **`n = 6`** | **97** | **`-0.50 (-0.25, L=5)`** | **`-1.00`** | **`0.5985`** | **`1.000`** | **48** | **`+1.54 (+0.09)`** |
| `n = 7` | 96 | `-0.55 (-0.21, L=6)` | `-0.94` | `0.5823` | `1.000` | 48 | `+0.72 (+0.03)` |
| `n = 8` | 95 | `-0.40 (-0.12, L=7)` | `-0.60` | `0.5465` | `1.000` | 48 | `+0.75 (+0.03)` |
| `n = 9` | 94 | `-0.29 (-0.07, L=8)` | `-0.39` | `0.5270` | `1.000` | 48 | `+0.58 (+0.02)` |
| `n = 10` | 93 | `+0.12 (+0.02, L=9)` | `+0.14` | `0.4912` | `1.000` | 48 | `+0.90 (+0.02)` |
| `n = 11` | 92 | `+0.53 (+0.08, L=10)` | `+0.58` | `0.4670` | `1.000` | 48 | `+2.94 (+0.07)` |
| `n = 12` | 91 | `+1.13 (+0.15, L=11)` | `+1.13` | `0.4410` | `1.000` | 48 | `+5.16 (+0.11)` |

- **Deflated Sharpe Ratio (best development cell = `n = 12`, per-trade SR `+0.044`):** across the 12 horizon Sharpes (`cross_sectional_sr_std = 0.0411`), at `N = 17` (`SR_0 = 0.0752`) **`DSR = 0.385`** (at `N = 12`, `DSR = 0.409`). Because overlapping 12-month returns are strongly autocorrelated, even this low i.i.d. DSR is an upper bound. Zero strategy cells pass multiple testing.

| Conditioner (on H1 `n = 6`) | Dev True (`n`) | Dev False (`n`) | Dev Diff bp (NW `t`) | Two-sided `p` | Holm `p` (17) | Val Diff bp (NW `t`, descriptive) |
|---|---:|---:|---:|---:|---:|---:|
| **H-Z1** `dNFP < exp. median` | `-11.78` (19) | `+2.25` (78) | **`-14.03 (-6.53)`** | `<1e-9` | `<1e-9` | **`+80.46 (+2.84)`** (sign flips!) |
| **H-Z2** `f(6) > exp. median` | `-3.30` (49) | `+2.36` (48) | `-5.66 (-1.59)` | `0.1120` | `1.000` | `+8.05 (+0.27)` |
| **H-Z3** `f(6) - f(1) > 0` | `-0.76` (82) | `+0.94` (15) | `-1.71 (-0.63)` | `0.5264` | `1.000` | `-28.20 (-0.98)` |
| **H-Z4** `f(1) < f(1)_{t-6}` | `+3.35` (28) | `-2.74` (63) | `+6.09 (+1.91)` | `0.0565` | `0.848` | `+55.14 (+1.92)` |
| **H-Z5** `f(1) < 0.25%` (ZLB) | `+3.25` (66) | `-8.49` (31) | **`+11.74 (+2.98)`** | `0.0029` | `0.0465` | `-38.58 (-1.52)` (sign flips!) |

- **Why H-Z1 showed `t = -6.53` in development and flipped sign in validation:** This is a textbook macro-regime confound, not a bug. Because payroll growth rebounded steadily from the 2009 recession across 2010–2015, it sat above its post-2010 expanding median for almost the entire ZLB era (`n_false = 78`, mean `+2.25 bp`). Eighteen of the 19 `H-Z1 = True` observations occurred between `2016-12` and `2018-12`, when full-employment payroll growth slowed modestly from ~1.7% to ~1.5% right during the Fed's hiking cycle (`-11.78 bp`). In validation, when a real recession (COVID-19) arrived, `H-Z1` flipped completely to `+80.46 bp` (`+25.00` vs `-55.45 bp`, `t = +2.84`). Strictly prior (`s < t`, diff `-13.99`, `t = -6.49`) and 1940+ full-history medians (diff `-10.46`, `t = -4.88`) behave identically in development.

### SR3 Validation Only (`2019-01..2022-12`, Compounded SOFR)

Quarterly IMM contracts (`H, M, U, Z`), entered at the last trading day of Feb/May/Aug/Nov (`0.35 bp` cost using extract tick; `q = 4` excludes `2019-03` because entry `2018-02` precedes SR3 launch `2018-04-27`):

| Horizon | `n` | Mean Net bp (NW `t`, L) | Median bp | 5% Winsor bp | Hit | Largest Trade (mean without) | LOO `t` range | Monthly Cross-Check Net (`n`, `t`) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `q = 1` | 16 | `+3.73 (+0.46, L=2)` | `-0.03` | `-0.14` | `50.0%` | `2020-06 +107.2` (`-3.17`) | `[-0.74, +0.87]` | `+3.63` (`48`, `+0.42`) |
| `q = 2` | 16 | `+1.48 (+0.07, L=2)` | `+0.24` | `-1.64` | `56.2%` | `2020-06 +148.7` (`-8.34`) | `[-0.50, +0.55]` | `+3.16` (`48`, `+0.16`) |
| `q = 3` | 16 | `+0.85 (+0.03, L=2)` | `+1.69` | `+3.54` | `62.5%` | `2020-09 +135.3` (`-8.11`) | `[-0.26, +0.66]` | `+3.38` (`47`, `+0.10`) |
| `q = 4` | 15 | `+8.96 (+0.19, L=3)` | `+1.73` | `+12.50` | `66.7%` | `2020-06 +167.7` (`-2.38`) | `[-0.05, +0.92]` | `+13.59` (`44`, `+0.28`) |

SR3 confirms ZQ completely: at `q = 2` (closest maturity to ZQ `n = 6`), net mean is `+1.48 bp` (`t = +0.07`), flipping to `-8.34 bp` without `2020-06`. Using actual deferred half-tick cost (`0.60 bp`) lowers `q = 1..4` by `0.25 bp` each (`+3.48`, `+1.23`, `+0.60`, `+8.71 bp`).

### Robustness Summary (`n = 6`)

- **Cost stress (H1):** `1.5x` extract tick (`0.435 bp`) gives dev `-0.62 bp` (`t = -0.31`), val `+1.41 bp` (`t = +0.08`). Actual deferred half-tick (`0.56 bp`) gives dev `-0.75 bp` (`t = -0.37`), val `+1.29 bp` (`t = +0.07`); `1.5x` actual (`0.81 bp`) gives dev `-1.00 bp` (`t = -0.50`), val `+1.04 bp` (`t = +0.06`).
- **Entry on the 15th (H1):** last trading day `<= 15th` gives dev `-0.42 bp` (`t = -0.19`), val `+2.91 bp` (`t = +0.15`); first trading day `>= 15th` gives dev `-0.45 bp` (`t = -0.21`), val `+2.95 bp` (`t = +0.16`).
- **Exchange `is_final` where available (68 contracts):** dev `-0.50 bp` (`t = -0.25`), val `+1.54 bp` (`t = +0.09`) — identical to 2 decimal places.
- **Payrolls lagged 2 months:** H2 produces identical positions on all 104 trades (`+1.58 bp` dev, `-9.80 bp` val); H-Z1 development diff is `-12.85 bp` (`t = -6.45`).
- **H2 strict published-EFFR lag (`cm <= t - 1`):** dev (`n = 55`) `+1.79 bp` (`t = +0.57`), val (`n = 48`) **`-15.29 bp`** (`t = -1.11`) — two borderline trades flip sign (`2017-10` and `2020-04`, the latter turning a `+131.3 bp` COVID win into a `-131.9 bp` loss).

### EXPLORATORY Variants (Labelled Exploratory; Never Used to Rescue ZQ-1)

We evaluated **3** causal exploratory variants (all counted in `n_variants_evaluated = 40`):

| Exploratory Variant | Rule | Dev Net bp (`n`, NW `t`) | Dev 2016–2018 (`n`, `t`) | Val Net bp (`n`, NW `t`) |
|---|---|---:|---:|---:|
| **`E1` (EXPLORATORY)** | Policy-trend signed ZQ(6): long if `f(1)_t <= f(1)_{t-6}`, short if `>` (0 fitted params) | `+2.67` (`91`, `+1.36`) | `+6.52` (`36`, `+1.74`) | `+19.71` (`48`, `+1.49`) |
| **`E2` (EXPLORATORY)** | H2 OLS on trailing 36 settled trades (rolling instead of expanding) | `+1.62` (`56`, `+0.52`) | — | `-17.24` (`48`, `-1.38`) |
| **`E3` (EXPLORATORY)** | H2 expanding OLS with P&S sign constraints (`b >= 0`, `c <= 0`) | `-3.34` (`56`, `-1.10`) | — | `-0.94` (`48`, `-0.05`) |

`E2` and `E3` confirm that H2's failure is not merely an estimation-window or sign-flip artifact: rolling OLS whipsaws harder (`-17.24 bp` in validation) and sign-constrained OLS loses in both windows (`-3.34 bp` dev, `-0.94 bp` val). `E1` reflects **monetary-policy inertia / STIR trend-following** (not risk-premium harvesting) and carries obvious turning-point whipsaw risk (hit rate `47.9%` in validation, median `-0.14 bp`); any serious test of `E1` requires its own separate pre-registration and holdout, never a post-hoc rescue of ZQ-1.

---

## (e) Data Audit Findings (Evidence-Backed)

1. **Missing regular ZQ trading days (`2020-02-27` and `2020-06-30`).** Comparing non-final ZQ `trade_date`s against NY Fed EFFR business days (2010–2022) identifies 10 EFFR days absent from ZQ: 6 Good Fridays (`2016-03-25`, `2017-04-14`, `2018-03-30`, `2019-04-19`, `2020-04-10`, `2022-04-15`), 2 holiday-observed Fridays (`2020-07-03`, `2021-12-24`), and **2 regular CME trading days** (`2020-02-27` Thursday and **`2020-06-30` Tuesday month-end**). On both `2020-02-27` and `2020-06-30`, `settle("SR3")` contains all 39 non-final contracts while `settle("ZQ")` contains 0 rows. Consequently, the literal last-ZQ-date rule selects `2020-06-29` for entry month `2020-06` (`cm = 2020-12` at `n = 6`). Conversely, ZQ has 25 regular settlements on Columbus Day and Veterans Day when Federal Reserve banks are closed (no EFFR publication).
2. **`tick` metadata (`min_price_increment`) vs actual CME deferred price grid.** In `settle("ZQ")`, `tick == 0.0025` for all 151 month-ends across `n = 1..12` (`tick == 0.0050` appears only on 1,445 far-deferred rows at `n = 24` in 2011 and `n = 49..60` in 2022). However, auditing actual non-final `settle_px` values shows `0 / 3,175` (0.0%) settlements off the `0.0050` grid for every horizon `n = 2..12`, `46 / 3,175` (1.4%, all days 25–31 of the month from `2016-06-30` onward) for `n = 1`, and `1,589 / 3,174` (50.1%) for spot month `n = 0`. Similarly in `settle("SR3")`, `tick == 0.0025` extends out to 90 months to expiration, yet `0.0%` of settlements with `>= 5` months to expiration lie off `0.0050`. Databento's `min_price_increment` records the contract's minimum *lifetime* tick (spot-month quarter-tick) rather than the deferred half-tick active at entry (`n = 6`), understating 1-tick cost by `0.25 bp`. Both cost assumptions are reported; neither affects the verdict.
3. **Zero settlement prices and duplicate `instrument_id`.** `settle("ZQ")` contains **776** rows with `settle_px == 0.0` (all at `n` in `{24, 36, 60}`, zero rows at `n <= 12`). Contract month `2013-02` (`ZQG3`) has two `instrument_id`s: `140479` (10 days in Feb 2011 at `n = 24`, 9 zero-price rows, `tick = 0.005`) before switching to `82072` on `2011-02-28`. `settle("SR3")` contains **55** zero-price rows (13 on pre-launch `2018-04-27` and 42 on newly listed deferred contracts). Filtering `settle_px > 0` excludes all placeholder rows cleanly.
4. **Negative implied rates in 2020 (valid market prices).** `settle_px > 100.0` occurs on **902** ZQ rows (`2020-05-07..2020-09-22`, including 3 month-end rows at `n = 11, 12`) and **264** SR3 rows; these reflect genuine 2020 negative-rate pricing and are retained.
5. **Final-settlement reconciliation.** Computed EFFR calendar-day averages match all **68** ZQ exchange `is_final` rows within **`0.0484 bp`** (within CME's 0.1 bp / 3-decimal rounding half-width of `0.05 bp`). Compounded ACT/360 SOFR over IMM reference quarters matches all **16** SR3 exchange `is_final` rows within **`0.0049 bp`** (within CME's 0.01 bp / 4-decimal rounding half-width of `0.005 bp`).
6. **Excluded trades.** Zero ZQ month-end entries are missing for `n = 1..12`. All 48 excluded records in `results.json` are structural warm-ups: 41 early months for H2 (`< 36` settled trades), 6 early months for `H-Z4` / `E1` (no `f(1)_{t-6}` before `2010-06`), and 1 SR3 `q = 4` contract (`2019-03`, entry `2018-02` precedes SR3 launch).

---

## (f) What We Would Change Next

1. **Do not trade unconditional long STIR carry/risk premium.** In post-2008 policy regimes, unconditional long ZQ(6) is dominated by macro policy-cycle surprises rather than a stable risk premium, and its sign reverses across hiking vs easing cycles.
2. **Separate risk-premium measurement from policy-trend bets.** If a desk wants to study STIR risk premia properly, decompose futures rates using real-time survey expectations (Blue Chip / Primary Dealer Survey) as in Diercks and Carl (2019) to separate expected excess returns from ex-post rate shocks. Conversely, if a desk wants to study policy-cycle inertia (`E1`, where front-end trend forecasts deferred underreaction), file it as a separate pre-registered STIR trend-following study with explicit turning-point risk controls and real-time ALFRED macro vintages rather than latest-vintage `payems`.
3. **Fix execution-cost and settlement-lag mechanics.** Map tick sizes from CME's contract-maturity schedule (`0.0050` for deferred ZQ/SR3) rather than static `min_price_increment`, and enforce strict publication-date causality (`cm <= t - 1`) for any model that conditions on realized EFFR settlements.

---

## (g) Plain-Language Summary (for the Desk Website)

Buying six-month-ahead Fed funds futures at each month-end and holding them to expiration—the classic Piazzesi and Swanson (2008) "risk premium" trade—did not make money after costs in modern markets. From 2010 through 2018 it lost half a basis point per trade on average, earning small gains only while interest rates were pinned near zero (2010–2015) and losing more than 7 basis points per trade once the Federal Reserve began raising rates in 2016–2018. In 2019–2022 the strategy finished essentially flat (+1.5 basis points per trade), as huge windfalls during the 2020 pandemic rate cuts were almost entirely wiped out by equally huge losses during the 2022 inflation hikes, with the exact same pattern appearing in SOFR futures. Adding the published regression predictor based on futures rates and payroll growth made performance worse (-9.8 basis points per trade in 2019–2022) because the model learned the wrong relationship during the 2010–2018 zero-rate era and stayed positioned on the wrong side of every major Fed turning point. Both versions of ZQ-1 are rejected and will not be taken to the holdout or production.
