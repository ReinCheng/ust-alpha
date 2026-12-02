# FOMC-1 · Independent Research Report (Gemini)

**Pre-holdout verdicts:**
- **H1 (3-day long ZN around scheduled FOMC meetings, decides status): `PASS_ELIGIBLE_FOR_HOLDOUT`** — kill criteria 1–4 do not fire (`+9.89 pbps`, `NW t = 1.031` in development; `+11.12 pbps`, `NW t = 1.004` in validation), **but with severe fragility caveats**: development `NW t` clears the `1.0` bar by `0.031`, drops to `0.800` without one meeting (`2011-08-09`), drops to `0.966` under 1.5-tick costs, and validation's entire net gain sits in the 12 month-end overlapping meetings (`+27.99 pbps`) while non-overlapping validation meetings are flat (`+0.47 pbps`). Zero of 39 H1 development tests survive Holm-Bonferroni (`min holm_p = 0.463`, `DSR = 0.766`).
- **H2 (press-conference follow/fade regime rule, decided separately): `REJECT`** — kill criterion 2 fires cleanly in validation (`-2.42 pbps`, `NW t = -0.744`, `n_traded = 31`). The 8-meeting backward correlation lags the 2022 regime shift and gets whipsawed on major Powell press-conference reversals. Holdout is not run.

All calculations are deterministic and reproducible from the read-only study extract via [study.py](study.py) and stored in [results.json](results.json). No holdout data (2023-01 onward, physically absent from the extract) was accessed, and no raw futures prices appear in any deliverable.

---

## (a) Implementation, Scope, and Deviations

We implemented `research/signals/FOMC-1/README.md` (including Amendments 1–4 / shared conventions C1–C6) verbatim:
- **Trading days:** Regular CME sessions (`sessions.parquet`, `regular == True`) with `last_hm_own_date >= "13:00"` (`3,165` trading days over `2010-06-08..2022-12-30`).
- **Events:** Scheduled FOMC statements from `configs/calendars/fomc_events.csv` (`69` development meetings `2010-06-23..2018-12-19`, `32` with press conferences, `26` traded after the 6-meeting warm-up; `31` validation meetings `2019-01-30..2022-12-14`, all `31` with press conferences). All `7` unscheduled actions (`2019-10-04`, `2020-03-03`, `2020-03-15`, `2020-03-19`, `2020-03-23`, `2020-03-31`, `2020-08-27`) are excluded from all trades and listed in `results.json`.
- **Contract & pricing:** Entry session's front contract from `rolls.parquet`, switching causally at entry to the entry session's second contract if the front contract's First Notice Day (last weekday of the month preceding expiry) is on or before the exit date; never spliced inside a trade. Price at any clock `HH:MM` ET is the close of the last 1-minute bar starting strictly before that clock (`ts < clock_utc`). Zero scheduled meetings had missing bars across all 6 roots, all 5 H1 windows, both clocks (`15:00`, `16:00`), and all H2 exits (`P+30`, `P+60`, `P+90`).
- **Costs:** One tick of the traded contract on the entry date (`instruments.parquet` matched on `root`, `instrument_id`, `raw_symbol`, and `first_seen <= date <= last_seen`) plus USD 2.50 round-trip fee at the entry price (`1.5`-tick stress scales the tick term only).
- **Inference:** Development and validation computed strictly separately (never pooled). Bartlett Newey-West HAC t-statistics with lag `floor(4 * (T / 100)^(2/9))`. Holm-Bonferroni applied within each pre-registered secondary family (`39` tests for H1: one-sided for 35 strategy cells, two-sided for 4 HAC conditioner contrasts; `47` tests for H2: one-sided). Bailey–López de Prado (2014) Deflated Sharpe Ratio with cross-sectional variance of the trial Sharpes.
- **Causal corruption self-checks:** Both hypotheses passed bit-exact corruption tests in `study.py`:
  - **H1:** Corrupted `114,947,309` ZN and ZT bars at or after `15:00` ET on `T-2` across all `100` scheduled meetings; entry contract, entry price, trade decision, and the `H-F3` 20-day ZT trend were bit-for-bit unchanged.
  - **H2:** Corrupted `32,713,290` ZN bars from press-conference start `P` onward across all `63` press conferences; entry contract, entry price at `P`, statement move `m_S`, trailing 8-meeting correlation, regime sign, and trade direction `pos` were bit-for-bit unchanged.

**Deviations / implementation choices documented:**
1. **H-F3 1-day ZT returns across roll dates:** For three 1-day ZT steps inside the 20-day pre-entry lookback (`2015-11-25->2015-11-27`, `2017-05-26->2017-05-30`, `2018-08-29->2018-08-30`), the `d0` front contract rolled off the extract on `d1` (1–2 days before FND). Because `d1 <= d_entry`, we price each 1-day step `(d0 -> d1)` in `d1`'s front contract when available on both days (falling back to `d0`'s front). This is strictly causal at `d_entry` (verified by the corruption check), never splices contracts, and retains all 68 post-warmup development meetings (only `2010-06-23` is excluded for having only 9 prior trading days in the extract).
2. **H2 secondary contracts (`ZT, ZF, ZB, UB`):** Each contract uses its own `(m_S, r_{P+60})` series for the trailing regime correlation (with the `P+60` return always governing the regime across `P+30`, `P+60`, and `P+90` per C3).
3. **Exploratory additions:** Four clearly labelled `EXPLORATORY` variants (2 for H1, 2 for H2) were added and counted in `n_variants_evaluated = 90` (`39 + 47 + 4`).

---

## (b) Primary Results and Kill Criteria

### H1 Primary: Long ZN, 15:00 ET on `T-2` to 15:00 ET on `T+1`

| Window | n | Gross pbps (NW t) | Cost pbps | Net pbps (NW t) | Net yield bp | Median pbps (bp) | Hit rate | Winsor 5/95 net (t) | Largest event | LOO drop largest (t) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|
| Development (`2010-06..2018-12`) | 69 | +11.33 (1.180) | 1.44 | **+9.89 (1.031)** | +1.57 | +10.18 (+1.62) | 60.9% | +10.21 (1.259) | `2011-08-09` (+237.20) | +6.55 (0.800) |
| Validation (`2019-01..2022-12`) | 31 | +12.54 (1.132) | 1.42 | **+11.12 (1.004)** | +1.77 | +16.53 (+2.62) | 51.6% | +12.64 (1.204) | `2020-06-10` (+124.99) | +7.33 (0.706) |

*Concentration (C5):* Both windows exhibit symmetric heavy tails rather than a pure one-sided lottery: development's largest loss is `2013-06-19` (`-172.98 pbps`, Taper Tantrum; LOO drop smallest = `+12.58 pbps`, `t = 1.368`) and validation's largest loss is `2022-09-21` (`-143.66 pbps`; LOO drop smallest = `+16.28 pbps`, `t = 1.419`). As a result, medians (`+10.18`, `+16.53 pbps`) and 5%/95% winsorised means (`+10.21`, `+12.64 pbps`) actually *exceed* the raw means. Nevertheless, dropping the single largest gain pushes `NW t` below `1.0` in both windows (`0.800` dev, `0.706` val), underscoring the low signal-to-noise ratio (~0.15 Sharpe per event; 95% CI `[-8.92, +28.70]` pbps in dev, `[-10.58, +32.83]` in val).

**H1 Kill Criteria Verdict:**

| Criterion | Rule | Observed | Verdict |
|---|---|---|---|
| KC1 (Development) | `mean_net <= 0` or `NW t < 1.0` -> reject | `+9.89 pbps`, `NW t = 1.031` (margin `+0.031`) | **PASS** (razor-thin) |
| KC2 (Validation) | `mean_net <= 0` -> reject | `+11.12 pbps`, `NW t = 1.004` | **PASS** |
| KC3 (Placebo) | Other-days gross `>= 0.5 *` FOMC gross with `NW t >= 2` -> reject | Dev placebo `+1.51 pbps` (`t = 0.782`), ratio `13.4%` | **PASS** |
| KC4 (Month-end) | Non-overlapping dev `mean_net <= 0` -> reject | `n = 44`, `+17.13 pbps`, `NW t = 1.205` | **PASS** |
| KC5 (Holdout) | Run once by Claude if KC1–KC4 pass | Holdout physically absent from extract | **ELIGIBLE (NOT RUN)** |

### H2 Primary: ZN Press-Conference Regime Rule (`P` to `P+60`, trailing 8 PCs, min 6)

| Window | PCs | Traded | Follow / Fade | Gross pbps (NW t) | Cost pbps | Net pbps (NW t) | Net bp | Hit rate | Always-follow net (t) | Always-fade net (t) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Development (`2011-04..2018-12`) | 32 | 26 | 22 / 4 | +5.87 (1.536) | 1.44 | **+4.43 (1.160)** | +0.70 | 61.5% | +4.09 (1.109) | -6.96 (-1.884) |
| Validation (`2019-01..2022-12`) | 31 | 31 | 23 / 8 | -1.00 (-0.310) | 1.42 | **-2.42 (-0.744)** | -0.38 | 48.4% | -7.04 (-1.328) | +4.21 (0.801) |

**H2 Kill Criteria Verdict:**

| Criterion | Rule | Observed | Verdict |
|---|---|---|---|
| KC1 (Development) | `mean_net <= 0` -> reject | `+4.43 pbps`, `NW t = 1.160` (`n_traded = 26`) | **PASS** |
| KC2 (Validation) | `mean_net <= 0` -> reject | `-2.42 pbps`, `NW t = -0.744` (`n_traded = 31`) | **FAIL -> REJECT** |
| KC3 (Holdout) | Run only if KC1–KC2 pass | Blocked by KC2 | **NOT RUN** |

---

## (c) Comparison with Published Literature

### H1 vs. Hillenbrand (RFS 2025) and BIS WP 1252 (2025/2026)
Hillenbrand (RFS 2025) and Hofmann, Li & Wu (BIS WP 1252) report an average 10-year yield decline of roughly `-1.8 bp` per 3-day FOMC window (`~ -5 percentage points` over ~280 meetings, 1989–2023), equivalent to `~ +11.3 pbps` gross on ZN (`D = 6.3`). Our ZN gross averages match this magnitude with uncanny precision in both windows: **`+11.33 pbps` (`+1.80 bp` yield)** in development (`2010–2018`) and **`+12.54 pbps` (`+1.99 bp` yield)** in validation (`2019–2022`). Even as the secular bond bull market ended in 2021–2022 (when non-FOMC 3-day holds in validation averaged `-3.47 pbps` overall and `-7.52 pbps` excluding month-ends), the 3-day FOMC window still outperformed non-FOMC days by `+16.0 pbps` gross in validation (`+12.54` vs `-3.47`). However, the time path (Figure 2, top panels) shows how episodic the drift is: development P&L peaked in early 2012 (`> +1,100 pbps` cumulative), suffered a `~700 pbps` multi-year drawdown across 2012–2015, and validation turned negative during the 2021–2022 hiking cycle (`-16.96 pbps/meeting` in 2021, `-9.70` in 2022) after strong gains in 2019 (`+42.06`) and 2020 (`+31.66`).

### H2 vs. Acosta et al. (FRBSF WP 2025-30)
FRBSF WP 2025-30 (Table 1) reports a correlation between statement and press-conference policy surprises of `+0.23` from April 2011 to January 2022 (`+0.44` in 2015–2019) and `-0.27` after the March 2022 liftoff (through 2024). On ZN price returns (`m_S` from `S-10` to `P`, `r_P` from `P` to `P+60`), we replicate the exact sign reversal with even stronger amplitudes:
- **Pre-liftoff (`2011-04..2022-01`, `n = 56`):** Pearson `r = +0.418` (`+0.486` in dev `2011–2018`, `n = 32`; `+0.269` in `2015–2019`, `n = 24`).
- **Post-liftoff (`2022-03..2022-12`, `n = 7`):** Pearson `r = -0.621` (`-0.471` across all 8 meetings of 2022; `-0.223` across validation `2019–2022`, `n = 31`).
- **By year:** `2011: +0.651 (3)`, `2012: -0.533 (5)`, `2013: +0.934 (4)`, `2014: -0.105 (4)`, `2015: +0.706 (4)`, `2016: +0.647 (4)`, `2017: +0.768 (4)`, `2018: +0.423 (4)`, `2019: +0.128 (8)`, `2020: -0.072 (7)`, `2021: +0.615 (8)`, `2022: -0.471 (8)`.

Why did the regime rule lose money in validation (`-2.42 pbps`) when the post-liftoff correlation reversal is genuinely present in the data? Because an 8-meeting backward correlation requires ~1 year of meetings to flip sign. Coming out of 2021 (`r = +0.615`), the trailing 8-meeting correlation stayed positive (`+0.651`, `+0.193`, `+0.412`, `+0.021`, `+0.071`) right through the largest 2022 press-conference reversals — forcing the rule to **follow** into `2022-03-16` (`-25.2 pbps` gross), `2022-06-15` (`-84.4 pbps` gross, `-85.97` net), and `2022-11-02` (`-68.9 pbps` gross). Even if a regime flip exists ex post, a backward-looking 8-meeting correlation cannot time it causally.

---

## (d) Placebo, Decomposition, Month-End Overlap, Robustness, Conditioners, and Multiple Testing

### 1. H1 Placebo (Gross vs. Gross)
- **Development:** All non-FOMC 3-day holds (`n = 1,672`, 0 missing) earned `+1.51 pbps` gross (`NW t = 0.782`, lag 7), only `13.4%` of the FOMC gross mean (`+11.33 pbps`). Excluding EOM-1 windows (`n = 1,300`), other days earned `-0.50 pbps` (`NW t = -0.230`). Inclusive-blackout sensitivity (`n = 1,603`): `+1.74 pbps` (`t = 0.884`).
- **Validation:** All non-FOMC 3-day holds (`n = 745`, 3 roll-related missing days listed in `results.json`) earned `-3.47 pbps` gross (`NW t = -1.107`), and `-7.52 pbps` (`NW t = -2.214`, `n = 591`) excluding month-ends. The FOMC-window premium is clearly distinct from an unconditional long-duration term premium.

### 2. H1 Daily & Statement-Day Decomposition (Figure 1)

| Segment (ZN gross pbps) | Dev mean (`n=69`) | Dev NW t | Dev hit | Val mean (`n=31`) | Val NW t | Val hit |
|---|---:|---:|---:|---:|---:|---:|
| `T-2` | -1.24 | -0.581 | 43.5% | -9.59 | -1.059 | 45.2% |
| **`T-1`** | **+6.82** | **+1.720** | 56.5% | **+3.62** | +0.749 | 48.4% |
| **`T` (total)** | **+3.58** | +0.765 | 53.6% | **+8.43** | +1.231 | 61.3% |
| — `T` pre-statement (`15:00 T-1` to `S-10`) | -1.83 | -0.662 | 49.3% | +3.89 | +1.143 | 61.3% |
| — `T` statement (`S-10` to `15:00 T`) | **+5.41** | **+1.427** | 56.5% | **+4.54** | +0.958 | 48.4% |
| `T+1` | +0.89 | +0.167 | 50.7% | +0.50 | +0.070 | 54.8% |
| `T+2` | +4.35 | +1.480 | 66.7% | +1.19 | +0.275 | 54.8% |

In **both** windows, virtually the entire 3-day drift occurs on `T-1` and `T` (especially `S-10` to `15:00`: `+5.41 pbps` dev, `+4.54 pbps` val), while `T+1` earns essentially zero (`+0.89` dev, `+0.50` val) despite contributing ~1/3 of the holding variance. In the broader `T-5..T+5` profile (Figure 1A), development peaks at `T+3` (`+18.0 pbps` cum) and partially pulls back on `T+4` (`-7.15 pbps`, `t = -1.77`); validation sells off sharply on `T-3` (`-8.08`) and `T-2` (`-9.59`) before bouncing on `T-1` and `T`.

![Event-study profile and daily decomposition](fig1_event_study_profile.png)

### 3. Month-End Overlap (EOM-1 Confound)
Earned-day overlap (`{T-1, T, T+1} ∩ {E-2, E-1, E} != ∅`) yields the exact pre-registered split (`25` overlapping, `44` non-overlapping in dev; `12` overlapping, `19` non-overlapping in val) — and reveals a striking **sign flip between windows** (Figure 2, top):
- **Development:** Non-overlapping (`n = 44`) = **`+17.13 pbps` (`+2.72 bp`, `NW t = 1.205`, hit `63.6%`)**; overlapping (`n = 25`) = `-2.84 pbps` (`NW t = -0.359`). Thus KC4 passes comfortably in development.
- **Validation:** Overlapping (`n = 12`) = **`+27.99 pbps` (`+4.44 bp`, `NW t = 1.786`, hit `58.3%`)**; non-overlapping (`n = 19`) = **`+0.47 pbps` (`+0.07 bp`, `NW t = 0.036`, median `-10.25 pbps`, hit `47.4%`)**. Virtually 100% of validation's `+345 pbps` cumulative net P&L came from the 12 month-end overlapping meetings (`+336 pbps`), leaving non-overlapping FOMC meetings flat in 2019–2022. This is the single biggest red flag for out-of-sample persistence.

![Cumulative net P&L by window for H1 and H2](fig2_cumulative_pnl.png)

### 4. H1 Robustness Checks (ZN Primary, Not in Family)
- **ZLB vs. post-liftoff inside dev:** `2010–2015` (`n = 45`): `+10.14 pbps` (`t = 0.711`, hit `55.6%`); `2016–2018` (`n = 24`): `+9.43 pbps` (`t = 1.299`, hit `70.8%`). Very stable mean across both halves of development.
- **By year (net pbps, NW t):** Dev — `2010: +55.3 (1.71, n=5)`, `2011: +91.3 (6.15, n=8, 100% hit)`, `2012: -28.7 (-1.99)`, `2013: -24.8 (-1.22)`, `2014: -20.6 (-1.57)`, `2015: +5.2 (0.34)`, `2016: +23.4 (1.48)`, `2017: +4.4 (0.44)`, `2018: +0.5 (0.07)`. Val — `2019: +42.1 (3.21)`, `2020: +31.7 (2.07, n=7)`, `2021: -17.0 (-1.45)`, `2022: -9.7 (-0.49)`.
- **1.5-tick cost stress:** Dev `+9.27 pbps` (`NW t = 0.966`, cost `2.06 pbps`); val `+10.51 pbps` (`NW t = 0.949`, cost `2.03 pbps`). Costs remain modest (~18% of gross), though `t` slips just below `1.0`.
- **Drop NFP/CPI inside `{T-1, T, T+1}`:** Dev drops `20` meetings -> kept `n = 49` improves to **`+19.82 pbps` (`NW t = 1.549`, hit `67.3%`)**. Val drops `4` meetings (`2019-12-11`, `2020-06-10`, `2020-11-05`, `2022-12-14`) -> kept `n = 27` weakens to `+5.14 pbps` (`NW t = 0.409`, median `-0.19 pbps`), because `2020-06-10` and `2022-12-14` (post-soft-CPI) were large winners.
- **16:00 ET clock:** Dev `+10.11 pbps` (`NW t = 1.027`); val `+11.83 pbps` (`NW t = 1.155`). Completely insensitive to the 15:00 vs. 16:00 settlement clock.

### 5. H1 Conditioners (`H-F1..H-F4`, Development Only, Included in 39-Test Family)
- **H-F1 (SEP):** SEP (`n=35`) `+10.77 pbps` (`t=0.87`) vs. non-SEP (`n=34`) `+8.99 pbps` (`t=0.67`); HAC diff `+1.77 pbps` (`t = 0.121`, `p = 0.904`, `holm_p = 1.0`). No effect.
- **H-F2 (Press conference, 2011–2018):** With PC (`n=32`) `+4.58 pbps` (`t=0.39`) vs. without (`n=32`) `+8.11 pbps` (`t=0.54`); HAC diff `-3.52 pbps` (`t = -0.226`, `p = 0.821`, `holm_p = 1.0`). (Restricting to `2011-04..2018-12`: `+4.58` vs `+3.23`, diff `+1.36`, `t = 0.087`.) No effect.
- **H-F3 (Rates falling: 20d ZT > 0):** Falling (`n=35`) `+24.44 pbps` (`t=1.37`) vs. rising (`n=33`) `-7.75 pbps` (`t=-0.86`); HAC diff `+32.19 pbps` (`t = 1.562`, `p = 0.118`, `holm_p = 1.0`). Largest contrast, economically plausible (dovish momentum), but not statistically significant.
- **H-F4 (Month-end overlap):** Overlapping (`n=25`) `-2.84 pbps` vs. non-overlapping (`n=44`) `+17.13 pbps`; HAC diff `-19.97 pbps` (`t = -1.336`, `p = 0.182`, `holm_p = 1.0`).

### 6. Multiple Testing: H1 (39 tests), H2 (47 tests), and Exploratory Variants (`n_variants_evaluated = 90`)
- **H1 secondary family (35 cells + 4 conditioners = 39 tests):**
  - Across the curve on `T-1..T+1`, yield-equivalent net returns are remarkably uniform from 5Y to 30Y: `ZF +1.07 bp (t=0.88)`, `ZN +1.57 bp (t=1.03)`, `TN +1.76 bp (t=1.71, n=24 from 2016)`, `ZB +1.53 bp (t=1.15)`, `UB +1.51 bp (t=1.13)`, `DV01_BASKET +1.42 bp (t=1.09)`, while front-end `ZT` (pinned at ZLB during 2010–2015) earned near zero (`+0.09 bp`, `t=0.18`).
  - **Zero of 39 tests survive Holm-Bonferroni at 5%** (or even 10%). The best cell by Sharpe is the short-sample 24-meeting `TN T..T+1` (`+16.49 pbps`, `NW t = 2.261`, one-sided `p = 0.0119`, **`holm_p = 0.463`**, **`DSR = 0.766`** with `N = 39`, `SR_event = 0.416`, `SR_0 = 0.231`). Among full-sample (`n = 69`) cells, the highest Sharpe is `ZN T-1..T` (`+8.97 pbps`, `+1.42 bp`, `NW t = 1.375`, `SR_event = 0.171`, `holm_p = 1.0`).
- **H2 secondary family (47 tests):**
  - **Zero of 47 tests survive Holm-Bonferroni (`min holm_p = 1.0`)**. The best development cell is `ZF regime P+90` (`+4.27 pbps`, `NW t = 1.370`, `SR_event = 0.228`, **`DSR = 0.088`** with `N = 47`, `SR_0 = 0.508`). In development, `always_follow` is mildly positive across contracts (`ZN P+90: +5.40 pbps`, `t = 1.43`) while `always_fade` is strongly negative (`ZT P+90: -2.77 pbps`, `t = -3.15`; `ZN P+90: -8.27 pbps`, `t = -2.19`). Lookback `4` hurts ZN dev (`-1.08 pbps`, `t = -0.33`); lookback `12` matches `8` (`+4.43 pbps`, `t = 1.16`).
- **EXPLORATORY variants (4 variants, counted in `n_variants_evaluated = 90`):**
  1. `EXPL_1` (DV01-neutral 2s30s flattener `long UB - short ZT` on `T-1..T+1`, ZN-dur-equiv): dev `+3.47 pbps` (`t = 0.453`), val `+1.11 pbps` (`t = 0.129`). Almost the entire dev mean comes from Operation Twist (`2011-09-21`, `+258.3 pbps`; LOO without it = `-0.28 pbps`). The FOMC effect is outright duration, not a reliable 2s30s flattener.
  2. `EXPL_2` (causal inverse-vol scaled ZN `T-1..T+1`, 20d ZN std): dev `+4.84 pbps` (`t = 0.476`), val `+14.15 pbps` (`t = 0.951`). Degrades dev by down-weighting the high-vol 2010–2011 rally meetings.
  3. `EXPL_3` (H2 expanding-window correlation, min 6): dev `+4.43 pbps` (`t = 1.160`), val `-7.04 pbps` (`t = -1.328`, 31 follow / 0 fade) — confirms slower correlation memory is strictly worse at regime turns.
  4. `EXPL_4` (H2 causal magnitude filter `|m_S| >= expanding median`): dev `+3.38 pbps` (`t = 0.725`, `n=17`), val `-0.72 pbps` (`t = -0.094`, `n=8`) — does not rescue validation.

---

## (e) Data Hygiene Audit and Evidence

All 6 roots had zero duplicate `(ts, instrument_id)` rows, zero non-positive/NaN closes, zero bars outside `11:00–17:00` ET, and zero `session_date != ts_ny.date` mismatches. Six data/calendar edge cases were verified directly from the extract:

1. **Memorial Day `2018-05-28` admitted by `last_hm_own_date >= "13:00"`:** `sessions.parquet` records `last_hm_own_date = "13:00"` (`n_bars = 685`) because `bars_1m("ZN")` has a single `13:00` ET bar (`ZNM8`, volume `10`), whereas all other 70 US holiday Globex half-sessions end at `12:59` (or `11:14`/`11:59`). Outside all FOMC windows (`2018-05-02` and `2018-06-13`), so zero impact on H1/H2 trades; adds one holiday day to the placebo calendar.
2. **Degraded month-end `2020-06-30` excluded by `>= "13:00"`:** Flagged `degraded` in `dataset_condition.parquet` (`22` degraded dates total in extract); `sessions.parquet` ends at `10:10` and `bars_1m("ZN")` has `0` bars in `11:00–17:00`. Outside all FOMC windows (`2020-06-10` and `2020-07-29`).
3. **ZT `min_price_increment` backfill in `instruments.parquet`:** For `27` front-contract trading days from `2018-12-03` to `2019-01-11` (`ZTH9`), `instruments.parquet` reports the post-`2019-01-14` tick size (`0.00390625`, 1/8 of 1/32), even though `0` of `8,281` front ZT bars traded on the 1/8-32nd grid prior to `2019-01-14` versus `2,115` of `4,270` bars on `2019-01-14..2019-01-31`. Affects only one ZT secondary meeting (`2018-12-19`, shifting ZT dev mean from `+0.177` to `+0.171 pbps`) and zero ZN trades.
4. **Extract roll drops on 3 validation placebo holds and 3 H-F3 ZT steps:** In `2021-05-25->2021-05-28` (`2021-05-31` was Memorial Day, so May's last trading day was May 28), `2022-08-25->2022-08-30`, and `2022-11-23->2022-11-29`, the front contract rolled 1–2 days before the weekday FND and exited the extract's front+second coverage, producing `3` missing validation placebo holds (0 missing in dev, 0 missing in FOMC trades).
5. **Known extract exclusions:** `2014-10-03` vendor gap (`quality.csv`, absent from `sessions.parquet`), `2018-08-05` phantom Sunday (`regular=False`, `n_bars=1`, `17:59`), `2012-10-29` Hurricane Sandy (`11:59`, excluded by `>= 13:00`), pre-`2016-01-12` legacy `TN` contract (`quality.csv: separate`, excluded), and `MDP 2` era (`2010-06-07..2015-11-19`, flagged).
6. **`fomc_events.csv` vs. `fomc_dates.csv`:** Scheduled meetings match `100/100` (`0` mismatches). Unscheduled actions differ in scope (`7` in USMPD `fomc_events.csv` vs. `3` in `fomc_dates.csv`, with Oct 2019 dated `2019-10-04` vs. `2019-10-11`). Following C1, Sunday `2020-03-15` is anchored to Monday `2020-03-16` for the placebo blackout.

---

## (f) What We Would Change and Why

1. **Drop `T+1` (or shorten to `T-1..T`) if redesigning H1:** Across both development and validation, `T-1` and `T` (`S-10` to `15:00`) deliver virtually all the gross return (`+10.40` of `+11.33 pbps` in dev; `+12.05` of `+12.54 pbps` in val), while `T+1` contributes `< 1 pbps` (`+0.89` dev, `+0.50` val) and adds a full third of the return variance. On `ZN`, `T-1..T` already raises development `NW t` from `1.031` to `1.375` (`SR_event` `0.145 -> 0.171`).
2. **Treat H1 as a low-power macro overlay/conditioner, not a standalone alpha:** Even if the true Hillenbrand drift (`~11 pbps` gross per meeting) persists intact, at 8 meetings per year and `~68 pbps` per-event volatility, its population annualised Sharpe is only `~0.40–0.45`, requiring >20 years to distinguish cleanly from zero at `t >= 2`. Worse, validation's non-overlapping meetings earned `+0.47 pbps` (`t = 0.04`), so if EOM-1 is already traded in the portfolio, the incremental standalone edge of H1 in recent years is highly uncertain.
3. **Do not pursue backward-correlation regime switching for H2:** With only 4–8 press conferences per year, a trailing correlation window cannot detect monetary-policy regime shifts before the largest losses occur. Any future press-conference signal would need an exogenous, contemporaneous macro/policy-cycle state variable (or text/order-flow microstructure), not an 8-observation rolling Pearson correlation.
4. **Tighten the trading-day calendar filter:** Changing `last_hm_own_date >= "13:00"` to `> "13:00"` (or `>= "13:05"`) would cleanly exclude the `2018-05-28` Memorial Day stray `13:00` bar while keeping every genuine 13:14 early close.

---

## (g) Plain-Language Summary (for the Website)

Buying 10-year Treasury futures two trading days before a scheduled Federal Reserve policy meeting and holding through the day after (`FOMC-1 H1`) reproduced the size of the published pre-FOMC bond rally in both 2010–2018 (`+9.9` price bps net per meeting, about `1.6` basis points of yield drop) and 2019–2022 (`+11.1` price bps net), while non-FOMC days earned almost nothing in 2010–2018 and lost money in 2019–2022. That clears every pre-holdout hurdle for a one-time out-of-sample test, though the signal is noisy (`t ≈ 1.0`), sensitive to single large meetings, and heavily reliant in 2019–2022 on meetings that also overlapped month-end rebalancing. By contrast, a second rule trying to follow or fade the initial statement move during the Chair's press conference based on the recent correlation of the two moves (`FOMC-1 H2`) is rejected: although the correlation truly flipped from positive before 2022 to negative during the 2022 hiking cycle, an eight-meeting trailing window reacted too slowly and lost `-2.4` price bps per press conference in 2019–2022.
