# L0 Batch 15 Screen Report (Antigravity): L2 SOMA-1 and L5 OSKEW-1

- **Pre-registration:** `research/signals/L0/batch_2026-12-07_b15_slow.md` (binding; no rules changed).
- **Run ID:** `gemini-r0-20261207` · **Sample:** `development` (`2010-06-07..2018-12-31`) · **Cost ID:** `desk-v1` at USD 3k DV01 per leg (4 orders per 2-leg round trip).
- **Script:** `screen_b15_agy.py` (SHA-256: `2c633f6336584fd79b413d95f63cf7a6c335a501e820e31f6117a01ae3860dfb`).
- **Last date read across every dataset:** **`2018-12-31`** (nothing dated 2019 or later was read; validation and holdout remain closed).

---

## 1. Executive Summary & L0 Gate Verdicts

**Neither card passes L0.** Both cards stop here; neither advances to an independent second screen or L1 pre-registration.

| Card | H1 Candidate | Trades | Round Trip (bp) | Gross / Trade (bp) | Net / Trade (bp) | Daily Net NW t (lag 10) | Sub-periods Pos. (2016–18) | Gross / RT | Val MDE vs Net (bp) | EOM-1 Corr (MTM) | Verdict |
|---|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---|
| **L2 SOMA-1** | `SOMA-1/H1/znzf` | 88 | 0.0940 | −0.266 | −0.360 | −1.25 (fail) | 1/3 (−0.210, fail) | −2.83× (fail) | 0.891 vs −0.360 (fail) | −0.005 | **FAIL at L0 (0/4 gates)** |
| **L5 OSKEW-1** | `OSKEW-1/H1/zfzb` | 115 | 0.0691 | +0.811 | +0.742 | +1.37 (fail) | 2/3 (+0.929, pass) | +11.74× (pass) | 1.588 vs +0.742 (fail) | +0.006 | **FAIL at L0 (2/4 gates)** |

- **SOMA-1 (L2):** Loses money before costs (`−0.266 bp/trade`, daily gross NW $t = -0.92$, net NW $t = -1.25$). All three registered secondaries fail with Holm $p = 1.00$. A diagnostic sensitivity using the literal `6.5–8.0y` ZN bucket (`SOMA-1/D1/zn65to80`) is even worse (`−0.443 bp` gross, `−0.537 bp` net, $t = -1.50$).
- **OSKEW-1 (L5):** The option chain has ample 25-delta coverage (`97.7%` of daily marks; `417/423` Fridays). H1 earns positive gross (`+0.811 bp`, `11.7×` round trip) and is positive in `2013–15` and `2016–18` with essentially zero correlation to `EOM-1` (`+0.006`), but fails the daily net NW $t \ge 2.0$ gate (`t = +1.37`, one-sided $p = 0.085$) and fails the validation power gate by more than 2× (`MDE = 1.588 bp` vs `+0.742 bp` net mean). Nearly all profit comes from the flattener side (`z <= -1.0`: `+1.869 bp`, $t = 2.22$, 43 trades vs steepener `+0.069 bp`, $t = 0.12$, 72 trades) and `79.8%` of total net P&L sits in the best 5 trades. None of the three registered secondaries clears Holm (`min Holm p = 0.241`).

---

## 2. Card Round-Trip Costs & Data Read Audit

### Card round trips at `desk-v1` (USD 3k DV01 per leg, 4 orders total)

Reported before reading any return mean (per batch 15 rules; no private cost-curve parameters are printed or written):

| Pair | Card / Variant | Two-leg `desk-v1` round trip (yield bp) |
|---|---|---:|
| `ZN / ZF` | SOMA-1 H1, Sb, Sc, D1 | **0.0940 bp** |
| `ZN / ZB` | SOMA-1 Sa, OSKEW-1 Sb | **0.0838 bp** |
| `ZF / ZB` | OSKEW-1 H1, Sa, Sc | **0.0691 bp** |

### Strict development-only read audit

Every parquet table was read strictly from `year <= 2018` partition files with SQL filters `<= 2018-12-31`; the GSW CSV was filtered line-by-line to `DATE <= 2018-12-31` before parsing.

| Dataset | Rows read | First date | Last date read |
|---|---:|---|---|
| `curves/feds200628.csv (<=2018)` | 15,014 | `1961-06-14` | **`2018-12-31`** |
| `panels/rates_1m/v2/root=ZF` | 2,422,419 | `2010-06-08` | **`2018-12-31`** |
| `panels/rates_1m/v2/root=ZN` | 2,674,092 | `2010-06-08` | **`2018-12-31`** |
| `panels/rates_1m/v2/root=ZB` | 2,464,149 | `2010-06-08` | **`2018-12-31`** |
| `funding/nyfed_seclending/details (2010-2018)` | 239,220 | `2010-01-04` | **`2018-12-31`** |
| `features/v1/option_chain/root=ZF` | 2,452,100 | `2010-06-07` | **`2018-12-31`** |
| `features/v1/option_chain/root=ZN` | 4,787,248 | `2010-06-07` | **`2018-12-31`** |
| `features/v1/option_chain/root=ZB` | 2,622,126 | `2010-06-07` | **`2018-12-31`** |
| `book/v1/daily_streams.parquet (EOM-1 dev)` | 2,212 | `2010-06-08` | **`2018-12-31`** |

---

## 3. Literal Pre-Computation Rulings

Every potentially ambiguous detail in `batch_2026-12-07_b15_slow.md` was fixed before computing any return:

### Shared rulings
1. **15:00 New York mark (`rates_1m` panel v2):** Per PROCESS 2b C1, a session's 15:00 NY mark is the close of the last 1-minute bar closing in `14:01..15:00` New York on `session_date` (all `2,142` valid sessions in `2010-06-08..2018-12-31` have the exact `14:59` bar closing at `15:00:00` NY). The `60` early-close holiday half-sessions (closing `11:15..13:15` NY) and `1` phantom Sunday session (`2018-08-05` with a single `17:59` NY bar) are skipped. `ZF`, `ZN`, and `ZB` share the exact same `2,142` valid 15:00 sessions.
2. **DV01 & P&L convention:** Causal dynamic futures DV01 from `ustalpha.risk.dv01.futures_dv01_bp_series` (using GSW par curves strictly before each session date, filtered `<= 2018-12-31`), fixed at trade entry. Each leg carries USD 3k DV01 at entry. Long leg gross yield-bp P&L from `t-1` to `t` is `+100 * (P_t - P_{t-1}) / dv01_bp_entry`; spread gross P&L is the signed sum of both legs. Daily MTM gross and net sums reconcile to trade sums to `< 1e-9` bp.
3. **Roll & end-of-window handling:** Both legs' `instrument_id` are fixed at entry. If either leg rolls before `entry_idx + hold_sessions` (note `ZF`, `ZN`, and `ZB` roll 1 session apart on several roll dates), the trade exits at the last 15:00 mark before the earlier roll. If the very next session is a roll (`exit_idx == entry_idx`), the trade is skipped and counted. A trade whose scheduled exit would fall after `2018-12-31` is truncated to `2018-12-31` (never reads 2019 data).
4. **One position at a time:** To respect the USD 3k DV01/leg size cap and avoid stacking overlapping tranches, a new signal enters only if `entry_idx >= prev_exit_idx`. Overlapping triggers are skipped and counted.
5. **Daily P&L series & EOM-1 correlation:** Daily MTM net P&L (entry half-cost on entry session, exit half-cost on exit session; flat days = `0.0`) over eligible post-warmup sessions is used for NW $t$ (lag 10, Bartlett weights via `ustalpha.ta.stats.nw_t`). Both full-2,142-session NW $t$ and exit-date-booked (`ustalpha.book.ledger` style) EOM-1 correlations are reported alongside MTM correlations.
6. **Validation MDE:** `2.0 * sd(trade_net_bp, ddof=1) / sqrt(expected_val_trades)`, where `expected_val_trades = n_trades * (4.0 / dev_eligible_years)` for the 4-year validation window (`2019–2022`).

### Card L2 (SOMA-1) rulings
7. **Operations & test-op exclusion:** Filter to `operation_type == "Securities Lending"` (drops overnight extensions, which carry no fee). Exclude the two small-value ` 99` test operations (`SL 021418 99` on `2018-02-14` and `SL 102418 99` on `2018-10-24`, documented in `research/data_reports/nyfed_seclending.md`), leaving strictly one operation per day (`2,251` operations in `2010–2018`; `2,144` in `2010-06-07..2018-12-31`). Using `2010-01-04..2010-06-06` populates the 60-operation trailing window before development starts.
8. **CUSIP filtering & CME delivery buckets (handling the "TY 2018 rule change"):**
   - All `791` lent US Treasury (`912*`) CUSIPs match `cash/securities/securities.parquet`; the `152` unmatched CUSIPs are Agency issues (`FHLB`/`FHLMC`/`FNMA`, `313*`) and are excluded. `bill`, `tips`, and `frn` rows are excluded because they are non-deliverable.
   - **CME TY (`ZN`) rule-change verification:** Per `research/data_reports/gsw_curve.md` (citing CME SER-9102, December 2022), the CME 10-Year T-Note (`TY`/`ZN`) upper maturity limit narrowed from **10 years to 7 years 9 months** starting with the **September 2023** delivery contract — **not in 2018**. Throughout `2010–2018`, CME rules in force allowed nominal Treasury **notes** (`security_type == "note"`, original maturity $\le 10$ years; explicitly excluding aged 30-year bonds, which accounted for 12,868 lent rows in `6.5–10y`) with **6.5 to 10.0 years remaining**.
   - **H1 bucket mapping (CME rules in force on each date):**
     - `ZF`: `security_type == "note"`, `original_security_term == "5-Year"`, remaining maturity `4y2m..5y3m` (`50/12..63/12` years).
     - `ZN`: `security_type == "note"`, remaining maturity `6.5..10.0` years (no 2018 break).
     - `ZB` (Sa): `security_type == "bond"`, remaining maturity `>= 15.0` years before `2010-12-01` (front contract pre-March 2011) and `15.0 <= rem < 25.0` years from `2010-12-01` onward (March 2011 roll introducing CME's 25-year Classic Bond cap).
   - A separate **diagnostic sensitivity** (`SOMA-1/D1/zn65to80`, kept outside H1 and outside the 3-secondary Holm family) tests the literal `6.5–8.0y` ZN range printed in the card.
9. **Empty buckets & causal thresholds:** When an operation has zero accepted par in a sector's bucket (e.g., 2015 days when no dealer borrowed a 4y2m–5y3m 5-year note from SOMA despite SOMA holding 55 distinct 5-year notes), that bucket's specialness is `0.0 bp`. Trailing 60-operation 90th (or 95th) percentiles use strictly prior operations `[i-60 : i]` with linear interpolation (`np.quantile(..., method="linear")`).
10. **Execution clock:** Entry is the first valid 15:00 NY mark strictly after `available_at`. Normal operations (`12:20` NY) enter at same-day 15:00 NY; the `2` late-posted operations (`SL 012916 1` at `19:52` NY and `SL 081216 1` at `20:55` NY) enter on the next 15:00 NY session.

### Card L5 (OSKEW-1) rulings
11. **Monthly expiry & 25-delta IV interpolation:** Use standard monthly options (`family IN ("quarterly", "serial_monthly")`) with `15 <= calendar_dte <= 45`, `delta_source == "model"`, `iv_ann > 0`, and `settle_theoretical` not `True`. When two monthly expiries lie in `15..45` DTE (`199` of `2,134` days), choose the **nearest** monthly expiry (smallest `calendar_dte`, highest liquidity). Compute `IV_25C` (at `futures_delta = +0.25`) and `IV_25P` (at `futures_delta = -0.25`) by **linear interpolation in `futures_delta`** between the tightest strictly bracketing pair (exact duplicate deltas averaged; **no extrapolation**; unbracketed days = `NaN`). `RR25 = IV_25C - IV_25P`.
12. **Friday clock, smoothing & 52-week z-score:** On each Friday with a valid 15:00 NY futures mark (`423` Fridays), filter daily RR25 rows to `available_at < Friday 15:00 NY` (Thursday marks carry `available_at = Thursday + 41h = Friday 12:00 EST / 13:00 EDT`). Require Thursday (`Friday - 1 day`) to carry valid RR25 on both roots; otherwise skip that Friday (`5` Fridays skipped: `2013-07-05`, `2014-06-13`, `2014-09-26`, `2014-12-26`, `2015-01-02`). Smooth over the last `5` available joint settlement days ending on Thursday (`1` day for Secondary `Sc`). Standardize each valid Friday's differential against the **strictly prior 52 valid Fridays** (`ddof=1`; first tradeable Friday is `2011-07-15`).

---

## 4. Card L2: SOMA-1 (SOMA Specialness, ZN against ZF)

### Variant comparison (development `2010-06-07..2018-12-31`, `2,142` eligible sessions)

| Variant | Candidate ID | Trades (Skip Ovlp / Roll) | Gross / Tr (bp) | Net / Tr (bp) | Stress Net (bp) | Daily Net NW t | One-sided p | Holm p (3 sec.) | Gross / RT | Val MDE (bp) | EOM-1 Corr (MTM / Booked) | Pass L0? |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| **H1 (decides)** | `SOMA-1/H1/znzf` | 88 (142 / 3) | −0.266 | −0.360 | −0.712 | **−1.25** | 0.893 | — | −2.83× | 0.891 | −0.005 / +0.011 | **FAIL** |
| Sa (ZN vs ZB) | `SOMA-1/Sa/znzb` | 53 (93 / 3) | +0.141 | +0.057 | −0.279 | +0.08 | 0.467 | 1.000 | +1.69× | 2.013 | −0.006 / −0.004 | FAIL |
| Sb (10d hold) | `SOMA-1/Sb/hold10` | 59 (171 / 3) | −0.143 | −0.237 | −0.589 | −0.55 | 0.707 | 1.000 | −1.52× | 1.257 | +0.002 / −0.005 | FAIL |
| Sc (p95) | `SOMA-1/Sc/p95` | 73 (104 / 3) | −0.547 | −0.641 | −0.991 | −1.78 | 0.962 | 1.000 | −5.82× | 1.058 | +0.007 / +0.011 | FAIL |
| *D1 (6.5–8y sens.)* | `SOMA-1/D1/zn65to80` | 51 (66 / 2) | −0.443 | −0.537 | −0.888 | −1.50 | 0.933 | *diag.* | −4.72× | 1.065 | −0.020 / +0.011 | *FAIL* |

### SOMA-1 H1 gate-by-gate checklist

| Gate | Threshold | Measured | Result |
|---|---|---|---|
| Net NW $t$ (daily MTM, lag 10) | $\ge 2.0$ | `−1.25` (gross `−0.92`) | **FAIL** |
| Sub-period sign | $\ge 2/3$ positive & `2016–18 > 0` | `1/3` positive; `2016–18` = `−0.210 bp/tr` | **FAIL** |
| Gross vs round trip | $\ge 3\times$ (`0.282 bp`) | `−0.266 bp` (`−2.83×`) | **FAIL** |
| Validation MDE vs dev mean | $\text{MDE}_{\text{val}} \le \text{net mean}$ | `0.891 bp` vs `−0.360 bp` (`41.1` exp. val trades) | **FAIL** |

### SOMA-1 H1 breakdown: direction, sub-periods, years, concentration, turnover & exposure

- **Direction (long ZN / short ZF vs short ZN / long ZF):**
  - Long ZN / short ZF (`D > p90 & > 10 bp`): `51` trades, gross `+0.015 bp`, net `−0.079 bp`, hit rate `45.1%`, trade NW $t = -0.21$.
  - Short ZN / long ZF (`−D > p90 & > 10 bp`): `37` trades, gross `−0.654 bp`, net `−0.748 bp`, hit rate `45.9%`, trade NW $t = -2.14$.
  - Note: in Secondary `Sa` (ZN vs ZB), all `53` trades are long ZN / short ZB (`0` short trades) because ZB bond-bucket specialness never exceeded ZN specialness by `> 10 bp`.
- **Sub-periods & regimes (H1):**
  - `2010–12`: 30 trades, gross `−0.651 bp/tr`, net `−0.745 bp/tr`, daily total net `−17.69 bp` ($t = -0.87$).
  - `2013–15`: 11 trades, gross `+0.138 bp/tr`, net `+0.044 bp/tr`, daily total net `−4.16 bp` ($t = -0.52$; trade mean is slightly positive while daily MTM sum is negative because a late-December 2012 entry booked negative MTM days in January 2013).
  - `2016–18`: 47 trades, gross `−0.116 bp/tr`, net `−0.210 bp/tr`, daily total net `−9.85 bp` ($t = -0.80$).
  - Regimes: `2010–15` net `−0.533 bp/tr` ($t = -0.98$); `2016–18` net `−0.210 bp/tr` ($t = -0.80$).
- **By calendar year (H1, total net bp / trades):**
  `2010`: `−10.44` (9) · `2011`: `+6.44` (10) · `2012`: `−13.69` (11) · `2013`: `−4.94` (4) · `2014`: `+0.44` (1) · `2015`: `+0.34` (6) · `2016`: `−2.89` (21) · `2017`: `−3.45` (16) · `2018`: `−3.52` (10).
- **Concentration (PROCESS 2c):** Total net is negative (`−31.70 bp`), so positive-net shares are undefined (`null` in `results.json`). Best 5 trades summed `+29.77 bp` (best single trade `+9.21 bp`, best day `+6.39 bp`). Removing the best 1% (`1` trade) leaves mean net `−0.470 bp/tr`. Removing the best year (`2011`, `+6.44 bp`) leaves `−38.14 bp` (daily NW $t = -1.74$, min LOYO $t = -1.74$).
- **Turnover & exposure:** `10.27` trades/yr (`41.1` one-way leg orders/yr), active on `19.3%` of development sessions, `10` roll-truncated trades. Level exposure to ZN yield change is negligible (`beta = −0.026`; residual net `−0.364 bp/tr`, $t = -1.64$). Joint active correlation with EOM-1 (`70` days): `−0.036` MTM (`+0.086` booked).
- **Data notes & mechanism reading:** SOMA specialness peaks when cash collateral is already scarce; the impulse path drifts negative through `s+5` (`−0.27 bp`), indicating that by the time dealers pay >15 bp at the 12:15 NY SOMA lending auction, any futures-curve riching has already occurred or mean-reverts rather than continuing. Note also that in `2015`, dealers borrowed a 4y2m–5y3m 5-year note on only `77` of `250` days (leaving `S_ZF = 0`), producing just `6` trades in 2015 (`1` in 2014).

---

## 5. Card L5: OSKEW-1 (Cross-Tenor Option Skew into 5s30s)

### 25-delta chain coverage audit (`2010-06-07..2018-12-31`)

The rebuilt `option_chain` easily meets data sufficiency (no abort needed):

| Root | Settlement days with 15–45 DTE monthly | Multi-expiry days (nearest chosen) | Valid non-theoretical 25-delta bracket days | Unbracketed days |
|---|---:|---:|---:|---:|
| `ZF` | 2,134 | 199 | **2,084 (97.7%)** | 50 |
| `ZN` | 2,134 | 199 | **2,085 (97.7%)** | 49 |
| `ZB` | 2,134 | 199 | **2,085 (97.7%)** | 49 |

Out of `423` Fridays with a valid 15:00 NY futures mark, `417` (`98.6%`) have valid Thursday 25-delta RR25 marks on both `ZF` and `ZB` (`5` Fridays skipped for missing Thursday option marks: `2013-07-05`, `2014-12-26`, `2015-01-02` following Thursday US holidays, plus `2014-06-13` and `2014-09-26` following the documented 2014 archive gaps on `2014-06-12` and `2014-09-25`; `1` initial Friday skipped for `< 5` smoothing days). After the 52-week causal z-score warmup, eligible development spans `2011-07-15..2018-12-31` (`1,865` sessions, `7.47` years).

### Variant comparison (development eligible window `2011-07-15..2018-12-31`)

| Variant | Candidate ID | Trades (Skip Ovlp / Roll) | Gross / Tr (bp) | Net / Tr (bp) | Stress Net (bp) | Daily Net NW t | One-sided p | Holm p (3 sec.) | Gross / RT | Val MDE (bp) | EOM-1 Corr (MTM / Booked) | Pass L0? |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| **H1 (decides)** | `OSKEW-1/H1/zfzb` | 115 (11 / 3) | +0.811 | +0.742 | +0.412 | **+1.37** | 0.085 | — | +11.74× | 1.588 | +0.006 / −0.051 | **FAIL** |
| Sa ($\|z\|\ge 1.5$) | `OSKEW-1/Sa/z1p5` | 63 (4 / 1) | +1.151 | +1.082 | +0.752 | +1.39 | 0.082 | 0.241 | +16.66× | 2.377 | +0.006 / −0.060 | FAIL |
| Sb (ZN vs ZB) | `OSKEW-1/Sb/znzb` | 119 (9 / 1) | +0.227 | +0.143 | −0.188 | +0.39 | 0.347 | 0.347 | +2.71× | 1.079 | −0.003 / −0.067 | FAIL |
| Sc (no smooth) | `OSKEW-1/Sc/nosmooth` | 110 (6 / 3) | +0.900 | +0.831 | +0.501 | +1.40 | 0.080 | 0.241 | +13.02× | 1.744 | −0.002 / −0.025 | FAIL |

### OSKEW-1 H1 gate-by-gate checklist

| Gate | Threshold | Measured | Result |
|---|---|---|---|
| Net NW $t$ (daily MTM, lag 10) | $\ge 2.0$ | `+1.37` (gross `+1.50`; all-2,142 days `+1.37`) | **FAIL** |
| Sub-period sign | $\ge 2/3$ positive & `2016–18 > 0` | `2/3` positive; `2016–18` = `+0.929 bp/tr` | **PASS** |
| Gross vs round trip | $\ge 3\times$ (`0.207 bp`) | `+0.811 bp` (`+11.74×`) | **PASS** |
| Validation MDE vs dev mean | $\text{MDE}_{\text{val}} \le \text{net mean}$ | `1.588 bp` vs `+0.742 bp` (`61.6` exp. val trades) | **FAIL** |

### OSKEW-1 H1 breakdown: steepener vs flattener, sub-periods, years, concentration, turnover & exposure

- **Steepener vs flattener (asymmetry):**
  - Steepener (`z >= +1.0`, long ZF / short ZB): `72` trades, gross `+0.139 bp`, net `+0.069 bp`, hit rate `48.6%`, trade NW $t = +0.12$ (`+5.00 bp` total net).
  - Flattener (`z <= -1.0`, short ZF / long ZB): `43` trades, gross `+1.938 bp`, net `+1.869 bp`, hit rate `55.8%`, trade NW $t = +2.22$ (`+80.38 bp` total net, **94.1%** of H1 net P&L). This directional split is an exploratory observation and does not alter the L0 verdict.
- **Sub-periods & regimes (H1):**
  - `2010–12` (from `2011-07-15`): 24 trades, gross `−0.768 bp/tr`, net `−0.837 bp/tr`, daily total net `−20.09 bp` ($t = -0.72$).
  - `2013–15`: 38 trades, gross `+1.548 bp/tr`, net `+1.479 bp/tr`, daily total net `+56.21 bp` ($t = +1.36$).
  - `2016–18`: 53 trades, gross `+0.998 bp/tr`, net `+0.929 bp/tr`, daily total net `+49.24 bp` ($t = +1.35$).
  - Regimes: `2010–15` net `+0.583 bp/tr` ($t = +0.72$); `2016–18` net `+0.929 bp/tr` ($t = +1.35$).
- **By calendar year (H1, total net bp / trades):**
  `2010`: warmup (0) · `2011`: `−11.71` (9) · `2012`: `−8.37` (15) · `2013`: `−19.37` (16) · `2014`: `+34.27` (9) · `2015`: `+41.31` (13) · `2016`: `+36.57` (28) · `2017`: `+2.51` (4) · `2018`: `+10.16` (21).
- **Concentration (PROCESS 2c):**
  - Best 5 trades: `+68.11 bp` = **`79.8%`** of total net P&L (`+85.37 bp`).
  - Best single trade: `+16.49 bp` (`19.3%`); best single day: `+11.48 bp` (`13.4%`).
  - Removing best 1% (`2` trades) cuts mean net from `+0.742` to `+0.470 bp/tr`.
  - Removing best year (`2015`, `+41.31 bp`) cuts total net to `+44.07 bp` and daily NW $t$ from `+1.37` to `+0.81` (min LOYO $t = +0.81$).
- **Turnover & exposure:** `15.40` trades/yr (`61.6` one-way leg orders/yr), active on `30.0%` of eligible sessions, `6` roll-truncated trades, `1` trade truncated at `2018-12-31`, `11` Friday signals skipped due to holiday-week 4-session overlap. Level exposure to ZN yield change is modest (`beta = +0.084`; level-residual net `+0.692 bp/tr`, $t = +1.35$). Joint active correlation with EOM-1 (`108` days): `+0.046` MTM (`−0.214` booked).
- **Economic reading:** Unlike SOMA-1, OSKEW-1 has the right sign, healthy cost headroom (`11.7×` round trip; positive even under `tick-v1` stress at `+0.412 bp/tr`), near-zero correlation with EOM-1, and a clean upward impulse path (`+0.96 bp` at `s+5`, `+1.43 bp` at `s+8`). However, the weekly 5s30s spread carries `6.23 bp` per-trade standard deviation, so `~15` trades per year yields a development daily Sharpe of only `0.46` ($t = 1.37$) and a 4-year validation MDE of `1.59 bp/trade` — far too under-powered and too concentrated (`79.8%` in 5 trades, `94%` in flatteners) to pass L0.

---

## 6. Aggregate Figures

![Batch 15 L0 Development Impulse Paths](fig1_impulse_paths.png)

![Batch 15 L0 Annual Net P&L](fig2_yearly_net.png)
