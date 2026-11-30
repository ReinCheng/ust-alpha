# AUC-1 · Treasury Auction Price Pressure in CME Futures (Gemini Independent Study — Round 2)

**Part A (Pre-registered AUC-1 v1) Decision: `watch` (rejected as a stand-alone trade; retained as a supply-timing conditioner).**
- Stand-alone v1 trade fails **KC1** (development net `+0.051 bp`, NW `t = +0.35 < 2.0`; ex-FOMC-minutes `-0.060 bp`, `t = -0.40`) and **KC2** (validation net `-0.094 bp <= 0`, NW `t = -0.51`; ex-FOMC-minutes `-0.121 bp`, `t = -0.65`).
- Existence test **passes**: development gross is **`+0.441 bp` (NW `t = +3.02`; ex-minutes `+0.329 bp`, `t = +2.18`)**, placebo **KC3 passes** (development matched control days are `-0.338 bp`, NW `t = -3.49`, giving an auction-minus-control difference of **`+0.780 bp`, NW `t = +4.83`**; ex-minutes `+0.681 bp`, `t = +3.96`), and validation confirms positive gross (`+0.299 bp`, NW `t = +1.62`; ex-minutes `+0.271 bp`, `t = +1.46`).
- Holdout (`2024-08-01..2026-11-20`) is physically absent from the extract and **not run** (**KC5**).

**Part B (Proposed AUC-1b: `{5, 10, 20, 30}y -> UB`, short `10:00–12:59`, long `13:05–13:55` ET):**
- Selected strictly on the development window from **49 pre-planned variants** (all counted and stored in `results.json["round2_proposal"]["variants_searched"]`):
  - **Development (`n = 288`):** gross **`+0.618 bp` (NW `t = +4.51`)**, cost `0.237 bp`, **net `+0.382 bp` (NW `t = +2.79`, ann. Sharpe `+0.96`)**; ex-FOMC-minutes (`n = 266`): net **`+0.354 bp` (NW `t = +2.42`, Sharpe `+0.85`)**.
  - **Validation (`n = 250`, already seen in Round 1 — NOT clean out-of-sample evidence):** gross **`+0.573 bp` (NW `t = +3.59`)**, cost `0.226 bp`, **net `+0.347 bp` (NW `t = +2.17`, ann. Sharpe `+0.88`)**; ex-FOMC-minutes (`n = 227`): net **`+0.353 bp` (NW `t = +2.07`, Sharpe `+0.84`)**.
- **Holdout gate (`dev net NW t >= 2.5` and `val net > 0`):** **CLEARED** (`+2.79 >= 2.50`, `+0.347 > 0`), subject to Claude's multi-researcher merge and the falsifiable kill list (`H-K1..H-K7`) below.

---

## Round 2

### 1. Summary of Round 2 Changes (Part A Conventions & Review Fixes)

Every item in `research/signals/AUC-1/review_r1.md` (Sections 2 and 3) and `README.md` (2026-11-30 Amendments 1–5) has been implemented and re-verified in `study.py`:

1. **Rebuilt extract with FRN auctions (Convention 1, Amendment 2):** `auctions()` now contains `1,482` rows (`1,172` nominal, `181` TIPS, `129` FRN, `2014-01-29..2024-07-24`). All `129` FRN auction dates (108 of which fall on Wednesdays, overlapping 5y/10y auction weekdays) are now excluded from matched control days.
2. **Excluded `2021-12-02` small-value contingency test auction (Convention 1, Amendment 1):** Nominal auctions with `offering_amt < $1B` (`2021-12-02` 20y `$25M` at 13:00 and `2019-06-21` 10y `$25M` at 11:00) are now excluded from eligible auctions and masked out of trailing dealer-share/offering histories. Validation primary set P moves from `n = 318` (`+0.308 / -0.085 bp`) to **`n = 317` (`+0.299 / -0.094 bp`)**, and `20y_ZB` moves from `n = 52` (`+0.259 / -0.096 bp`) to **`n = 51` (`+0.205 / -0.151 bp`)**. Masking the two 100%-dealer-share `$25M` tests also removes 10 false validation triggers in `H-C1` (`18/311 -> 8/310`). Development (`n = 386`) is unchanged.
3. **Control-day placebo convention (Convention 2):** Matched control days stay strictly inside each window, exclude all note/bond auctions (nominal, TIPS, FRN), FOMC statements, early closes, degraded and quality-excluded sessions, and compute per-auction means of available controls sorted by `(close_utc, tenor_years)` before the Newey-West HAC step. With FRN days screened out, development matched control shifts slightly from `-0.331` (`t = -3.41`) to **`-0.338 bp` (`t = -3.49`)** (auction-minus-control **`+0.780 bp`, `t = +4.83`**); validation matched control moves from `-0.011` to **`-0.014 bp` (`t = -0.08`)** (diff `+0.313 bp`, `t = +1.33`).
4. **Standardized 228-test multiple-testing family and DSR (Conventions 3 & 4, Amendment 3):** Reduced conditioner family entries from `6` to **`4`** (one test each for `H-C1`, `H-C2`, `H-C3`, `H-C4`; `H-C2` new-issue vs reopening sub-splits remain reported in `conditioners["H-C2"]`). Family size is now **`224` distinct secondary grid cells + `4` conditioners = `228` tests**, with Holm-Bonferroni on `228` and Bailey & López de Prado (2014) DSR using `N = 228`, the cross-sectional variance of the `228` per-event Sharpes (`sd(SR) = 0.264`), skewness, and Pearson kurtosis (`DSR = 1.23e-8` for best secondary cell; `8.80e-7` overall).
5. **Kill criterion 4 fixed exit (Convention 5, Amendment 4):** `evaluate_kill_criteria` now evaluates KC4 strictly by moving post-leg entry to `T_c + 15m` while keeping exit unchanged at `T_c + 185m` (`16:05 ET`): `52.6%` removed in dev -> **PASS** (fixed-180m-hold removed from the decision logic and retained only as informational metadata).
6. **Trailing windows explicitly skip missing values (Convention 6):** Added pure helpers `trailing_nonnull_stat` and `expanding_nonnull_median` (unit-tested inside `run_causality_self_checks`) using 2009 warm-up and within-tenor `H-C1` expanding medians.
7. **FOMC minutes days reported in every headline table (Convention 7):** Added `ex_fomc_minutes` columns/rows to every headline table (Primary P, By Tenor, Placebo, and AUC-1b) and to `results.json`.
8. **Gemini Section 2 review fixes:**
   - Replaced the unverified claim `"directly in line with SR 1188 once CTD attenuation is accounted for"` with **`"smaller than cash, consistent with attenuation"`** (no CTD durations were computed).
   - Removed the post-hoc ex-March-2020 trim from the executive summary, existence-test rationale, and plain-language summary; it is now reported strictly as a labelled post-hoc sensitivity diagnostic, never as evidence.
9. **Part A verdict:** **Confirmed unchanged (`watch`).**

---

### 2. AUC-1b Proposal (`core_duration_ub_fast_rebound`)

#### Full Specification (Zero Estimated Parameters)
- **Events:** Nominal fixed-coupon U.S. Treasury note and bond auctions (`kind == "nominal"`) with `close_et == "13:00"` and **parsed actual auctioned maturity** (`parse_auctioned_tenor_years(security_term)`) in **`{5, 10, 20, 30}` years**.
  - Drops `2y` and `3y` (low duration, prohibitive tick cost per yield bp).
  - Drops `7y` (sits at the end of the monthly 2y/5y/7y month-end supply cycle near index-extension buying; zero gross effect in v1).
  - `20y` enters automatically upon Treasury's May 2020 reintroduction under the `{5, 10, 20, 30}` rule (never trimmed post-hoc).
  - Parsing `security_term` removes the 17 cross-tenor reopenings misclassified by `original_security_term`.
- **Execution contract:** Single front-contract **CME Ultra U.S. Treasury Bond (`UB`)** across all included tenors, one contract per session (rolls never crossed).
- **Legs and clocks (America/New_York, 1-second trade bars, strict `open` at `>= t`, `close` at `< t`):**
  - **Pre-leg (short 1 DV01):** entry `A` = first trade `>= 10:00:00` (`T_c - 180m`); exit `B` = last trade `< 12:59:00` (`T_c - 1m`).
  - **Post-leg (long 1 DV01):** entry `C` = first trade `>= 13:05:00` (`T_c + 5m`, conservative 5-minute buffer after close); exit `D` = last trade `< 13:55:00` (`T_c + 55m`, capturing the 50-minute post-auction short-covering window while flattening **5 minutes before** the `14:00:00` ET FOMC minutes release).
- **Sizing:** Fixed equal DV01 (`1.0` unit per eligible auction; face `$100,000`; fixed `D_UB = 18.5`; zero estimated parameters or lookback thresholds). Because AUC-1b executes a single contract (`UB`), its NW t-statistics, annualized Sharpe ratios, and gross-to-cost ratios are mathematically invariant to the duration constant `D_UB`.
- **Costs:** `1.0` date-specific contract tick (`instruments.min_price_increment` = `1/32` pt = `$31.25` for `UB`) plus `$2.50` fee per contract per leg (`$33.75`/leg, `$67.50` round-trip), converted at each leg's entry price (`A`, `C`) and divided by `D_UB = 18.5`. Cost stress: `1.5` ticks + `$2.50`/leg (`$49.38`/leg).
- **Exclusions (strictly causal, known prior to 10:00 ET):** `close_et != "13:00"`, small-value contingency test auctions (`offering_amt < $1B`), FOMC statement days (scheduled and unscheduled), early-close/truncated sessions (no front-contract `ZN` trade after `14:00 ET`), Databento `degraded` days, `quality.csv` `exclude`/`separate` dates for `UB`, and missing-trade windows. FOMC minutes days are retained in baseline because exit (`13:55:00` ET) strictly precedes the `14:00:00` ET release; ex-FOMC-minutes results are reported alongside every headline number.
- **Causality verification:** Verified programmatically in `study.py` — corrupting entry-bar closes and all subsequent 1-second bars after `10:00:00` and `13:05:00` across 40 AUC-1b auctions leaves entry prices unchanged, and corrupting all 11 auction result fields leaves all 538 (`288` dev + `250` val) AUC-1b trades bit-for-bit unchanged.

#### Development-Only Search Accounting (`49` Variants Searched, `<= 50` Cap)
All design selection was performed **strictly on the development window (`2010-06-07..2018-12-31`)** across **49 pre-planned variants** (every single one stored in `results.json["round2_proposal"]["variants_searched"]`):
- **Block 1 (`18` variants, ex-FOMC-minutes):** 6 auction-set / contract mappings (`{10,20,30}` and `{5,10,20,30}` mapped to `UB`, `closest CTD`, `ZB/UB`, and `5y->ZF / long->UB`) x 3 post-leg exits (`16:05`, `15:00`, `13:55`).
- **Block 2 (`12` variants, ex-FOMC-minutes):** Faster post-leg starts (`+2m` vs `+5m`), shorter post exits (`+32m`, `+35m`, `+55m`, `+120m`), and shorter pre-window (`-120m`) on `UB` and `hybrid`.
- **Block 3 (`10` variants, ex-FOMC-minutes):** Single-leg pre-only and post-only variants (halving round-trip cost to `0.119 bp`).
- **Block 4 (`8` variants, ex-FOMC-minutes):** Reopenings-only (`3`), causal trailing-20-session inverse-volatility sizing (`3`), and `50% ZB + 50% UB` equal-DV01 basket (`2`).
- **Block 5 (`1` variant):** Retaining FOMC minutes days on the pre-14:00-exit winner (`core3_ub_b180_5_55_incl_min`), justified structurally because `13:55 ET` exits before `14:00 ET`.

Top 10 of 49 variants on development (`2010-06-07..2018-12-31`) show broad stability across the `core3_ub` neighborhood (not a knife-edge):

| Rank | Variant ID | Block | `n` | Gross (bp, t) | Cost (bp) | Net (bp, t) | Ann. SR | Hit | `holm_p_49` |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|
| **1** | **`core3_ub_b180_5_55_incl_min`** *(AUC-1b)* | Pre-14:00 cal. | 288 | **+0.618 (+4.51)** | 0.237 | **+0.382 (+2.79)** | **+0.96** | **59.7%** | 0.137 |
| 2 | `core3_ub_b180_5_120` *(ex-min)* | Contract/exit | 266 | +0.621 (+4.06) | 0.237 | +0.384 (+2.52) | +0.80 | 56.0% | 0.294 |
| 3 | `core3_ub_b180_5_55` *(ex-min)* | Contract/exit | 266 | +0.591 (+4.03) | 0.237 | +0.354 (+2.42) | +0.85 | 58.3% | 0.377 |
| 4 | `long_ub_post_5_55` *(ex-min)* | Single-leg | 184 | +0.337 (+3.56) | 0.119 | +0.218 (+2.31) | +0.72 | 54.9% | 0.503 |
| 5 | `core3_ub_b180_2_120` *(ex-min)* | Fast clocks | 266 | +0.593 (+3.64) | 0.237 | +0.356 (+2.20) | +0.72 | 55.3% | 0.651 |
| 6 | `long_ub_b120_5_55` *(ex-min)* | Fast clocks | 184 | +0.596 (+3.62) | 0.238 | +0.358 (+2.18) | +0.78 | 60.3% | 0.670 |
| 7 | `core3_hybrid_b180_5_120` *(ex-min)* | Contract/exit | 266 | +0.657 (+3.92) | 0.294 | +0.363 (+2.17) | +0.76 | 55.3% | 0.670 |
| 8 | `core3_ub_b120_2_55` *(ex-min)* | Fast clocks | 266 | +0.525 (+3.84) | 0.237 | +0.288 (+2.11) | +0.77 | 54.9% | 0.744 |
| 9 | `core3_ub_b180_2_55` *(ex-min)* | Fast clocks | 266 | +0.563 (+3.61) | 0.237 | +0.326 (+2.10) | +0.75 | 55.6% | 0.758 |
| 10 | `long_ub_b180_5_55` *(ex-min)* | Contract/exit | 184 | +0.645 (+3.28) | 0.238 | +0.407 (+2.08) | +0.77 | 58.7% | 0.782 |

*Selection rationale on development:* Among the `core3_ub` plateau, exiting at `13:55 ET` (`+55m`) dominated `15:00 ET` (`+120m`) on risk-adjusted and stability metrics strictly within development: higher ex-minutes Sharpe (`+0.85` vs `+0.80`), higher post-leg NW t (`+2.80` vs `+2.33`), `9/9` positive post-leg years vs `6/9`, smaller max drawdown (`-16.6` vs `-21.5 bp`), stronger late-development (`2015–2018`) net (`+0.095` vs `+0.069 bp` ex-min), and clean separation from the `14:00 ET` FOMC minutes release (allowing retention of all `288` sessions with zero post-leg release inflation: post-leg is `+0.193 bp` with minutes days vs `+0.209 bp` without).
*Multiple-testing disclosure:* Across the `49` Round 2 variants, AUC-1b achieves `DSR_49 = 0.936` (`sr_per_auction = 0.166`, `SR_0 = 0.078`, `sd(SR) = 0.035`, `skew = +0.46`, Pearson `kurt = 5.14`, `n = 288`) and `holm_p_49 = 0.137`. When pooled with all `228` Round 1 trials (`N = 277`, where high-cost `ZT` cells inflate `sd(SR)` to `0.263`), `DSR_277 = 8.8e-25`. Because the 49-variant search still incurs selection bias and validation was already seen in Round 1, **only the untouched holdout can validate AUC-1b**.

#### AUC-1b Performance: Development vs. Validation *(Validation Was Already Seen in Round 1 — Not Clean Out-of-Sample Evidence)*

| Metric | Development (`2010-06..2018-12`) | Validation (`2019-01..2024-07`, *seen in R1*) |
|---|---:|---:|
| Eligible auctions (`n_auctions`, NW lag) | **288** (lag 5) | **250** (lag 5) |
| **Mean gross P&L (`mean_gross_bp`, `gross_nw_t`)** | **+0.618 bp (+4.51)** | **+0.573 bp (+3.59)** |
| Pre-leg gross (`10:00–12:59`, bp / NW t) | +0.425 bp (+3.41) | +0.408 bp (+2.66) |
| Post-leg gross (`13:05–13:55`, bp / NW t) | +0.193 bp (+2.80) | +0.166 bp (+1.96) |
| Mean round-trip cost (`mean_cost_bp`, 1 tick + $2.50/leg) | 0.237 bp | 0.226 bp |
| **Mean net P&L (`mean_net_bp`, `nw_t`)** | **+0.382 bp (+2.79)** | **+0.347 bp (+2.17)** |
| **Ex-FOMC-minutes net (bp, NW t, `n`)** | **+0.354 bp (+2.42, `n=266`)** | **+0.353 bp (+2.07, `n=227`)** |
| Ex-FOMC-minutes gross (bp, NW t) | +0.591 bp (+4.03) | +0.578 bp (+3.42) |
| Annualized net Sharpe (`sharpe_ann` / ex-min) | **+0.96** / +0.85 | **+0.88** / +0.84 |
| Net hit rate / max net drawdown | 59.7% / -16.6 bp | 54.0% / -18.3 bp |
| Gross / Net in price bps (`UB`) | +11.44 / +7.06 pbps | +10.61 / +6.43 pbps |
| Net USD per `UB` contract (after `$67.50` RT cost) | **+$107.0 / contract** | **+$119.9 / contract** |
| **1.5-tick cost stress net (bp, NW t, SR)** | **+0.272 bp (+1.99, SR +0.69)** | **+0.243 bp (+1.51, SR +0.62)** |
| Matched control gross (bp, NW t) | -0.229 bp (-2.37) | -0.251 bp (-2.06) |
| **Auction minus control gross (bp, NW t)** | **+0.848 bp (+5.20)** | **+0.824 bp (+4.08)** |
| Ex-minutes auction minus control gross (bp, NW t) | +0.836 bp (+4.68) | +0.785 bp (+3.80) |
| Early / late subperiod net (bp) | `2010–14`: +0.595 · `2015–18`: +0.153 | `2019–21`: +0.545 · `2022–24`: +0.147 |
| New issue / reopening net (bp) | +0.440 (`t=+2.60`) / +0.316 (`t=+1.52`) | +0.461 (`t=+2.34`) / +0.236 (`t=+0.84`) |
| Positive net calendar years | **7 / 9** *(9/9 positive gross)* | **5 / 6** *(2019–2023 positive; 2024 YTD -0.368)* |

#### AUC-1b Per-Tenor Breakdown (All Executed on `UB`)

| Tenor -> `UB` | Win | `n` | Pre (bp, t) | Post (bp, t) | Gross (bp, t) | Net (bp, t) | Ex-Min `n` / Net (bp, t) |
|---|---|---:|---:|---:|---:|---:|---:|
| `5y -> UB` | Dev | 88 | +0.573 (+2.84) | -0.080 (-0.73) | +0.493 (+2.50) | +0.258 (+1.31) | 82 / +0.234 (+1.15) |
| `10y -> UB` | Dev | 99 | +0.247 (+1.10) | +0.369 (+2.90) | +0.615 (+2.38) | +0.378 (+1.47) | 85 / +0.335 (+1.18) |
| `30y -> UB` | Dev | 101 | +0.470 (+2.08) | +0.260 (+1.94) | +0.730 (+3.22) | +0.493 (+2.17) | 99 / +0.470 (+2.01) |
| `5y -> UB` | Val | 66 | +0.822 (+2.61) | +0.070 (+0.52) | +0.892 (+2.69) | +0.667 (+2.04) | 63 / +0.643 (+1.84) |
| `10y -> UB` | Val | 67 | +0.326 (+1.05) | +0.288 (+1.90) | +0.614 (+1.62) | +0.390 (+1.03) | 58 / +0.357 (+0.85) |
| `20y -> UB` | Val | 51 | +0.002 (+0.01) | +0.095 (+0.63) | +0.097 (+0.31) | **-0.135 (-0.43)** | 42 / -0.093 (-0.24) |
| `30y -> UB` | Val | 66 | +0.389 (+1.23) | +0.192 (+0.93) | +0.581 (+1.30) | +0.358 (+0.80) | 64 / +0.356 (+0.80) |

![AUC-1b cumulative net P&L vs AUC-1 v1 and intraday UB yield-equivalent path](fig4_auc1b_proposal.png)

#### Why AUC-1b Should Survive Costs After 2024 — And Honest Post-2024 Risks
Why this design is structurally positioned to survive post-2024 (not merely fit 2010–2018):
1. **Larger structural duration supply against constrained dealer balance sheets:** Post-2024 federal deficits keep nominal coupon auction sizes near record levels (`$70B` 5y, `$42B` 10y, `$16B` 20y, `$25B` 30y), while primary dealers remain balance-sheet constrained under post-GFC SLR/capital rules. Shedding duration into `13:00 ET` and covering excess hedges after `13:01 ET` is an operational necessity, not a transient anomaly.
2. **Permanent CME tick-geometry advantage (`UB`):** Cutting round-trip cost from `0.391 bp` (v1) to `0.237 / 0.226 bp` (AUC-1b) comes from fixed exchange specifications (`1/32` tick on ~18.5 duration in `UB` vs `1/64` on 6.3 in `ZN` and `1/128` on 4.1 in `ZF`), not from statistical tuning. Because `5y`, `10y`, and `30y` supply pressure transmits strongly along the parallel level factor (PC1), expressing the trade in `UB` captures the duration cycle at ~40% lower transaction cost.
3. **Post-leg exit (`13:55 ET`) matches permanent electronic market structure:** Automated dealer hedging compressed post-auction inventory clearing from hours to under an hour. Exiting 50 minutes after `13:05` harvests the immediate short-covering burst (`+0.193` dev / `+0.166` val), avoids late-afternoon rate drift and dislocations (AUC-1b completely avoided the `2020-03-12` afternoon crash), and closes prior to `14:00 ET` FOMC minutes.
4. **Zero estimated parameters:** No rolling thresholds, no regressions, and no secular-drift conditioners (`H-C1`).

**Honest post-2024 risks that could still falsify AUC-1b on the holdout:**
- **High-yield price-level cost inflation:** When 30-year yields sit at `4.5%–5.0%` (`UB` price `~115–125` vs `~180–200` in 2019–2021), the fixed `1/32` tick rises as a share of price, pushing round-trip cost from `0.187 bp` (`2019–2021`) to `0.265 bp` (`2022–2024`) — and `~0.29–0.31 bp` at `UB = 120` — squeezing the net buffer.
- **Crowding and publication decay:** FRBNY SR 1188 (2026) and desk awareness may further compress gross pressure. Late subperiods already thinned (`2015–2018` `+0.153 bp`, `2022–2024` `+0.147 bp`), and `2024 Jan–Jul` YTD (`n = 28`) was `-0.368 bp` net (`-0.078` gross).
- **Realized `UB` spread at `13:05 ET`:** Pre-holdout BBO quotes do not exist (`mean_spread_px` is 100% null). `UB` top-of-book depth is thinner than `ZN`/`ZB`; if realized crossing spreads after volatile auctions exceed `1.5` ticks, standalone profitability disappears even if gross pressure holds.
- **20-year auction drag:** `20y -> UB` returned `-0.135 bp` net (`n = 51`) in validation. It stays in AUC-1b by our locked rule rather than being dropped post-hoc, and could drag holdout net if 20y illiquidity dynamics persist.

#### Falsifiable Kill List for AUC-1b (One-Shot Holdout `2024-08-01..2026-11-20`)

| ID | Metric / Test | Pre-Specified Falsification Rule |
|---|---|---|
| **H-K1** | Holdout `mean_net_bp` | `<= 0` -> **REJECT** immediately as a standalone trade |
| **H-K2** | Holdout net economic hurdle | `mean_net_bp < +0.15 bp` OR `nw_t < 1.0` -> **DOWNGRADE to `watch`** (conditioner only) |
| **H-K3** | Holdout ex-FOMC-minutes net | `ex_fomc_minutes mean_net_bp <= 0` -> **REJECT** |
| **H-K4** | Holdout matched control placebo | Control `mean_gross_bp >= 50%` of auction `mean_gross_bp` with control `t >= 2.0`, OR paired auction-minus-control gross diff `<= 0` -> **REJECT** |
| **H-K5** | Holdout pre-leg core mechanism | `mean_pre_leg_bp <= 0` -> **REJECT** (pre-auction concession thesis broken) |
| **H-K6** | 1.5-tick stress & post-`2025-11-28` real BBO | `1.5-tick` stress `mean_net_bp <= 0` OR realized BBO `mean_net_bp <= 0` -> **REJECT** as crossing-the-spread trade (retain only passive/conditioner) |
| **H-K7** | `20y -> UB` monitoring flag *(diagnostic)* | If `20y -> UB` holdout gross `<= 0` while `{5, 10, 30}` stay positive, flag `20y` for exclusion in any future v3 spec (never edit holdout retroactively) |

---

## Part A: Pre-Registered AUC-1 v1 Study (Re-Run Under Round 2 Conventions)

### (a) Methodology, Implementation, and Deviations

All numbers, figures, and self-checks are deterministically reproduced from the rebuilt read-only study extract (`ustalpha.studies.auc1`) by `study.py`, producing `results.json` and four figures (`fig1_intraday_yield_path.png`, `fig2_cumulative_pnl.png`, `fig3_tenor_and_decay.png`, `fig4_auc1b_proposal.png`).

1. **Universe & exclusions:** Nominal fixed-coupon auctions (`kind == "nominal"`) in `2010-06-07..2024-07-31` (`1,073` auctions; `743` in primary set P = original tenors `5, 7, 10, 20, 30`; `330` in secondary `2y/3y`). Earlier `2009-01..2010-06` nominal auctions serve as causal warm-up for `H-C1`, `H-C3`, `H-C4`. Exclude: `close_et != "13:00"`, small-value test auctions (`offering_amt < $1B`, Amendment 1), FOMC statement days (`statement`, `unscheduled_statement`), early-close sessions (no front-contract `ZN` trade after `14:00 ET`), Databento `degraded` days, `quality.csv` `exclude` dates, and missing-trade windows. This leaves **`386` eligible primary auctions in development** (`33` excluded) and **`317` in validation** (`7` excluded, including `2021-12-02`), plus `184` dev / `106` val `2y/3y` secondary auctions (`80` total exclusions in `results.json["excluded_auctions"]`). Zero eligible auctions fall on contract roll days.
2. **Tenor map, prices, P&L, costs, statistics:** Exact pre-registration (`5y->ZF`, `7y->ZN`, `10y->ZN`, `20y->ZB`, `30y->UB`; secondary `2y/3y->ZT`, `10y->TN` from `2016-01-12`, `30y->ZB`; durations `1.9, 4.1, 6.3, 8.4, 13.5, 18.5`; face `$200k` for `ZT`, `$100k` otherwise; `A >= T_c - 180m` open, `B < T_c - 1m` close, `C >= T_c + 5m` open, `D < T_c + 185m` close; cost = 1 date-specific tick + `$2.50`/leg at each leg's entry price; Newey-West HAC lag `floor(4*(T/100)^(2/9))`).
3. **Causality self-checks (all passed in `study.py`):** Bar corruption after pre/post entry (40 v1 + 40 AUC-1b auctions), full corruption of all 11 auction result fields (all 703 v1 + 538 AUC-1b trades + `H-C4`), own-result corruption (`H-C1`), 4-cut truncation causality (`H-C1..H-C4`), and synthetic NaN-skipping trailing-window verification all pass bit-for-bit.

---

### (b) Primary Results (Part A) and Kill-Criteria Verdict

#### Primary Set P Headline Metrics (Yield-Equivalent bp per Eligible Auction, Including Ex-FOMC-Minutes)

| Metric | Dev All (`2010–18`) | Dev Ex-Minutes | Val All (`2019–24`) | Val Ex-Minutes |
|---|---:|---:|---:|---:|
| Eligible auctions (`n_auctions`, NW lag) | 386 (lag 5) | 364 (lag 5) | **317** (lag 5) | 294 (lag 5) |
| **Mean net P&L (`mean_net_bp`)** | **+0.051 bp** | **-0.060 bp** | **-0.094 bp** | **-0.121 bp** |
| Median net P&L (`median_net_bp`) | -0.060 bp | -0.106 bp | -0.251 bp | -0.264 bp |
| **Net NW t-stat (`nw_t`)** | **+0.35** | **-0.40** | **-0.51** | **-0.65** |
| Net hit rate (`hit_rate`) | 48.7% | 47.8% | 46.1% | 45.6% |
| Annualized net Sharpe (`sharpe_ann`) | +0.12 | -0.14 | -0.23 | -0.29 |
| **Mean gross P&L (`mean_gross_bp`)** | **+0.441 bp** | **+0.329 bp** | **+0.299 bp** | **+0.271 bp** |
| **Gross NW t-stat (`gross_nw_t`)** | **+3.02** | **+2.18** | **+1.62** | **+1.46** |
| Pre-leg gross (`mean_pre_leg_bp`, `pre_leg_nw_t`) | +0.170 (+1.56) | +0.125 (+1.09) | +0.276 (+1.81) | +0.266 (+1.71) |
| Post-leg gross (`mean_post_leg_bp`, `post_leg_nw_t`) | +0.272 (+2.71) | +0.204 (+2.01) | +0.023 (+0.17) | +0.006 (+0.04) |
| Mean round-trip cost, both legs (`mean_cost_bp`) | 0.391 bp | 0.390 bp | 0.393 bp | 0.392 bp |
| Max drawdown, net (`max_drawdown_net_bp`) | -49.6 bp | -55.0 bp | -59.9 bp | -58.9 bp |

![Cumulative gross and net P&L by window](fig2_cumulative_pnl.png)

#### Kill Criteria Verdict (Part A)

| Kill Criterion | Rule | Verdict | Evidence |
|---|---|---|---|
| **KC1 (Development net)** | Dev `mean_net_bp <= 0` or `nw_t < 2.0` -> reject trade | **FAIL** | `+0.051 bp`, NW `t = +0.35` (`n = 386`); ex-min `-0.060 bp` (`t = -0.40`) |
| **KC2 (Validation net)** | Val `mean_net_bp <= 0` -> reject trade | **FAIL** | `-0.094 bp`, NW `t = -0.51` (`n = 317`); ex-min `-0.121 bp` (`t = -0.65`) |
| **KC3 (Placebo)** | Control `mean_gross_bp >= 50%` of auction `mean_gross_bp` with control `t >= 2` -> reject | **PASS** | Dev matched control `-0.338 bp` (`t = -3.49`, ratio `-76.7%`); ex-min `-0.352 bp` (`t = -3.46`); val matched control `-0.014 bp` (`t = -0.08`) |
| **KC4 (Execution decay)** | Starting post-leg at `T_c + 15m` (exit unchanged `T_c + 185m` / `16:05 ET`) removes `> 75%` of post-leg gross -> flag (not kill) | **PASS** *(caveat in val)* | Dev `T_c + 5m` `+0.272 bp` -> `T_c + 15m` `+0.129 bp` (**52.6% removed**). *Val caveat*: val `+5m` is `+0.023 bp` and `+15m` turns `-0.068 bp` (`>100%` removed). |
| **KC5 (Holdout)** | Holdout `mean_net_bp <= 0` -> reject (run once by Claude if KC1–KC3 pass) | **NOT RUN** | KC1 & KC2 failed; holdout `2024-08-01..2026-11-20` absent from extract. |
| **Existence test** | Dev `mean_gross_bp > 0` with `t >= 2` and KC3 not triggered -> `watch` | **PASS** | Dev gross `+0.441 bp` (`t = +3.02`; ex-min `+0.329 bp`, `t = +2.18`), KC3 passed; val gross confirms positive sign (`+0.299 bp`, `t = +1.62`). |

**Part A Status: `watch`** as a supply-timing conditioner (stand-alone v1 trade rejected).

---

### (c) Existence of the Effect vs. FRBNY Staff Report 1188

Fleming, Liu, and Nguyen (FRBNY SR 1188, `doi:10.59576/sr.1188`, as cited in `README.md`) document `0.68–1.19 bp` of inverted-V yield pressure on cash on-the-run (OTR) Treasuries over the 6-hour auction window (1991–2024), and `0.33–0.91 bp` in 2015–2024. Our CME futures results show:

1. **The inverted-V exists in futures, smaller than cash, consistent with attenuation.** Raw pooled futures gross pressure is **`+0.441 bp` (`t = +3.02`)** in development (`+0.329 bp`, `t = +2.18` ex-minutes) and **`+0.299 bp` (`t = +1.62`)** in validation (`+0.271 bp`, `t = +1.46` ex-minutes). Relative to FRN-screened matched control days, the auction-specific futures yield cycle is **`+0.780 bp` (`t = +4.83`)** in development and **`+0.313 bp` (`t = +1.33`)** in validation — smaller than SR 1188's cash OTR estimates, consistent with cheapest-to-deliver (CTD) basis attenuation (note: exact CTD durations were not computed in this study).
2. **Intraday path (`fig1_intraday_yield_path.png`):**
   - In **development (2010–2018)**, yields climb from `0.00 bp` at `T_c - 180m` to `+0.170 bp` at `T_c - 1m`, peak at `+0.213 bp` at `T_c + 2m`, and fall to `-0.154 bp` at `T_c + 120m` before drifting back to `-0.087 bp` at `T_c + 185m`.
   - In **validation (2019–2024)**, pre-auction concession is larger (`+0.276 bp` at `T_c - 1m`, peak `+0.292 bp` at `T_c + 2m`), and yields fall sharply by `0.23 bp` between `+2m` and `+15m` (`+0.062 bp` at `+15m`, `+0.054 bp` at `+55m`), before drifting back up to `+0.148 bp` by `16:05 ET`.

![Intraday yield-equivalent path on auction vs control days](fig1_intraday_yield_path.png)

3. **By Tenor and Futures Contract (Development vs. Validation, With and Without FOMC Minutes):**

| Tenor -> Root | Win | `n` | Pre (bp, t) | Post (bp, t) | Gross (bp, t) | Cost (bp) | Net (bp, t) | Gross (pbps) | Net ($/ct) | Ex-Min `n` / Gross / Net (t) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `2y -> ZT` *(sec)* | Dev | 91 | -0.100 (-0.80) | +0.375 (+2.63) | +0.275 (+1.96) | 0.874 | -0.600 (-4.25) | +0.52 | -$24.7 | 91 / +0.275 / -0.600 (-4.25) |
| `3y -> ZT` *(sec)* | Dev | 93 | +0.323 (+2.22) | -0.001 (-0.01) | +0.322 (+1.88) | 0.869 | -0.547 (-3.20) | +0.61 | -$22.6 | 91 / +0.276 / -0.594 (-3.45) |
| **`5y -> ZF`** *(P)* | Dev | 90 | +0.286 (+1.45) | +0.299 (+1.44) | +0.585 (+1.85) | 0.421 | +0.165 (+0.52) | +2.40 | +$8.2 | 84 / +0.438 / +0.017 (+0.06) |
| **`7y -> ZN`** *(P)* | Dev | 96 | -0.143 (-0.86) | +0.163 (+1.22) | +0.020 (+0.12) | 0.456 | -0.436 (-2.68) | +0.13 | -$34.6 | 96 / +0.020 / -0.436 (-2.68) |
| **`10y -> ZN`** *(P)* | Dev | 99 | +0.060 (+0.26) | +0.513 (+2.23) | +0.573 (+1.67) | 0.456 | +0.117 (+0.34) | +3.61 | +$7.8 | 85 / +0.303 / -0.153 (-0.47) |
| `10y -> TN` *(sec)* | Dev | 36 | +0.127 (+0.54) | +0.438 (+1.78) | +0.565 (+1.73) | 0.322 | +0.244 (+0.75) | +4.75 | +$26.2 | 33 / +0.458 / +0.136 (+0.40) |
| **`30y -> UB`** *(P)* | Dev | 101 | +0.470 (+2.08) | +0.113 (+0.52) | **+0.584 (+2.30)** | 0.237 | +0.346 (+1.36) | +10.80 | +$104.2 | 99 / +0.558 / +0.320 (+1.18) |
| `30y -> ZB` *(sec)* | Dev | 101 | +0.428 (+1.79) | -0.022 (-0.10) | +0.406 (+1.60) | 0.349 | +0.058 (+0.23) | +5.49 | +$17.6 | 99 / +0.379 / +0.031 (+0.11) |
| `2y -> ZT` *(sec)* | Val | 47 | +0.252 (+0.91) | +0.265 (+1.35) | +0.516 (+1.73) | 0.511 | +0.005 (+0.02) | +0.98 | -$0.2 | 47 / +0.516 / +0.005 (+0.02) |
| `3y -> ZT` *(sec)* | Val | 59 | +0.602 (+2.11) | -0.146 (-1.06) | +0.456 (+1.64) | 0.511 | -0.055 (-0.20) | +0.87 | -$1.8 | 59 / +0.456 / -0.055 (-0.20) |
| **`5y -> ZF`** *(P)* | Val | 63 | +1.138 (+3.20) | -0.297 (-1.79) | **+0.840 (+2.10)** | 0.436 | +0.404 (+1.02) | +3.45 | +$17.4 | 60 / +0.841 / +0.406 (+0.97) |
| **`7y -> ZN`** *(P)* | Val | 69 | -0.136 (-0.39) | -0.021 (-0.09) | -0.157 (-0.49) | 0.469 | -0.626 (-1.92) | -0.99 | -$45.1 | 69 / -0.157 / -0.626 (-1.92) |
| **`10y -> ZN`** *(P)* | Val | 68 | +0.149 (+0.44) | +0.147 (+0.56) | +0.295 (+0.68) | 0.467 | -0.172 (-0.40) | +1.86 | -$14.9 | 59 / +0.109 / -0.357 (-0.81) |
| `10y -> TN` *(sec)* | Val | 68 | +0.279 (+0.76) | +0.339 (+1.16) | +0.618 (+1.32) | 0.325 | +0.293 (+0.63) | +5.19 | +$28.8 | 59 / +0.412 / +0.089 (+0.18) |
| **`20y -> ZB`** *(P)* | Val | 51 | -0.211 (-0.76) | +0.416 (+2.33) | +0.205 (+0.77) | 0.356 | -0.151 (-0.55) | +2.77 | -$16.6 | 42 / +0.209 / -0.152 (-0.43) |
| **`30y -> UB`** *(P)* | Val | 66 | +0.389 (+1.23) | -0.054 (-0.11) | +0.335 (+0.51) | 0.224 | +0.111 (+0.17) | +6.20 | +$52.8 | 64 / +0.390 / +0.164 (+0.26) |
| `30y -> ZB` *(sec)* | Val | 66 | +0.274 (+0.90) | -0.170 (-0.47) | +0.104 (+0.20) | 0.346 | -0.242 (-0.47) | +1.41 | -$32.5 | 64 / +0.119 / -0.229 (-0.45) |

![Cross-tenor gross vs net P&L and post-leg execution decay](fig3_tenor_and_decay.png)

---

### (d) Placebo, Robustness, Conditioners, and Multiple Testing (Part A)

#### 1. Matched Control-Day Placebo (FRN-Screened, SR 1188 Section 3.1)

| Window / Slice | `n` | Auction Gross (t) | Control Gross (t) | Auction - Control Gross (t) | Control / Auction Ratio |
|---|---:|---:|---:|---:|---:|
| **Development (all P)** | 386 | +0.441 (+3.02) | **-0.338 (-3.49)** | **+0.780 (+4.83)** | -76.7% |
| **Development (ex-minutes)** | 364 | +0.329 (+2.18) | **-0.352 (-3.46)** | **+0.681 (+3.96)** | -107.0% |
| **Validation (all P)** | 317 | +0.299 (+1.62) | -0.014 (-0.08) | +0.313 (+1.33) | -4.7% |
| **Validation (ex-minutes)** | 294 | +0.271 (+1.46) | -0.020 (-0.12) | +0.291 (+1.27) | -7.4% |

In development, the auction-minus-control gross difference is positive with `t >= 1.96` on all four primary tenors: `5y_ZF` `+0.702` (`t = +1.96`), `7y_ZN` `+0.583` (`t = +2.13`), `10y_ZN` `+0.885` (`t = +2.20`), `30y_UB` `+0.932` (`t = +3.07`).

#### 2. Robustness Battery

| Slice / Stress | Dev `n` | Dev Gross (bp, t) | Dev Net (bp, t) | Val `n` | Val Gross (bp, t) | Val Net (bp, t) |
|---|---:|---:|---:|---:|---:|---:|
| Baseline Primary P | 386 | +0.441 (+3.02) | +0.051 (+0.35) | 317 | +0.299 (+1.62) | -0.094 (-0.51) |
| FOMC minutes days dropped (`-22` / `-23`) | 364 | +0.329 (+2.18) | -0.060 (-0.40) | 294 | +0.271 (+1.46) | -0.121 (-0.65) |
| Subperiod early (`2010–14` / `2019–21`) | 196 | +0.660 (+2.78) | +0.270 (+1.14) | 162 | +0.479 (+2.05) | +0.118 (+0.51) |
| Subperiod late (`2015–18` / `2022–24`) | 190 | +0.215 (+1.29) | -0.176 (-1.05) | 155 | +0.110 (+0.41) | -0.316 (-1.18) |
| New issue (all P) | 243 | +0.303 (+1.68) | -0.110 (-0.61) | 189 | +0.351 (+1.73) | -0.069 (-0.34) |
| Reopening (all P) | 143 | +0.676 (+2.97) | +0.323 (+1.42) | 128 | +0.223 (+0.81) | -0.131 (-0.48) |
| Last business day of month dropped (`-0` / `-0`) | 386 | +0.441 (+3.02) | +0.051 (+0.35) | 317 | +0.299 (+1.62) | -0.094 (-0.51) |
| Cost stress `1.5 ticks + $2.50`/leg | 386 | +0.441 (+3.02) | -0.115 (-0.78) | 317 | +0.299 (+1.62) | -0.262 (-1.42) |
| `10y` spillover -> `ZF` | 99 | +0.843 (+2.54) | +0.421 (+1.27) | 68 | +0.357 (+0.84) | -0.078 (-0.18) |
| `10y` spillover -> `ZB` | 99 | +0.628 (+2.10) | +0.280 (+0.94) | 68 | +0.609 (+1.51) | +0.263 (+0.66) |
| `10y` spillover -> `UB` | 99 | +0.885 (+2.86) | +0.648 (+2.11) | 68 | +0.605 (+1.57) | +0.382 (+1.00) |
| *Post-hoc trim (not evidence):* ex-March 2020 (`-4`) | — | — | — | 313 | +0.371 (+2.18) | -0.023 (-0.13) |

*Post-hoc diagnostic note:* The single worst auction in the 14-year panel is `2020-03-12` (`30y -> UB`, `UBM0` `221.875 -> 212.9375`, `-21.77 bp` post-leg). Dropping March 2020 is reported strictly as a post-hoc sensitivity diagnostic and never used as evidence; validation net remains negative (`-0.023 bp`) regardless.

#### 3. Pre-Registered Conditioners (`H-C1..H-C4`, 2009 Warm-Up, Trailing Windows Skip Missing Values)

| Conditioner | Dev `n_hi/n` | Dev High Gross (t) | Dev High-Low Gross (t) | Dev High Net (t) | Val OOS `n_hi/n` | Val High Gross (t) | Val High-Low Gross (t) |
|---|---:|---:|---:|---:|---:|---:|---:|
| **H-C1** (trail-6 dealer share > exp med, both legs) | 69/386 | +0.916 (+2.79) | +0.579 (+1.67) | +0.534 (+1.62) | 8/310 | +0.185 (+0.28) | -0.121 (-0.19) |
| **H-C2** (pre concession > trail-12 med, post-leg, all P) | 174/338 | +0.248 (+1.80) | -0.039 (-0.19) | +0.053 (+0.38) | 155/305 | -0.068 (-0.44) | -0.177 (-0.66) |
| — H-C2 *new issue* (sub-split) | 110/211 | +0.111 (+0.58) | -0.098 (-0.41) | -0.096 (-0.50) | 95/185 | -0.329 (-1.63) | -0.561 (-1.85) |
| — H-C2 *reopening* (sub-split) | 64/127 | +0.482 (+2.34) | +0.070 (+0.21) | +0.309 (+1.50) | 60/120 | +0.345 (+1.58) | +0.421 (+0.87) |
| **H-C3** (result dealer share > trail-6 med, post-leg) | 176/386 | +0.495 (+3.06) | +0.410 (+1.93) | +0.303 (+1.88) | 131/311 | -0.028 (-0.10) | -0.098 (-0.30) |
| **H-C4** (offering > trail-6 mean, both legs) | 117/386 | +0.228 (+0.93) | -0.306 (-1.10) | -0.155 (-0.63) | 138/311 | +0.427 (+2.13) | +0.213 (+0.67) |

None of the four conditioners survives Holm-Bonferroni (`holm_p = 1.000` for all 4).

#### 4. Secondary Family and Multiple Testing (`N = 228`, Development Only)
- **Family size:** `224` distinct secondary grid cells (`32` `pre_only` + `96` `post_only` + `96` `both`) + `4` conditioners (`H-C1..H-C4`) = **`228` tests**.
- **Holm-Bonferroni on Net P&L (`N = 228`):** **`0 of 228`** survive one-sided Holm at `p < 0.05` (`min holm_p = 1.0000`). Under two-sided testing, `43` cells have `holm_p_two_sided < 0.05` and **all 43 are significantly negative** (`ZT` and `7y ZN` losses; `0` positive).
- **Best secondary grid cell (net):** `pre_only_30y_UB_w180` (`n = 101`, gross `+0.470 bp`, `t = +2.08`; net `+0.352 bp`, `NW t = +1.55`, per-auction SR `+0.170`, `holm_p = 1.000`).
- **Deflated Sharpe Ratio (`N = 228`, cross-sectional `sd(SR) = 0.264`, `SR_0 = 0.741`):**
  - Best secondary cell (`pre_only_30y_UB_w180`, `skew = -0.16`, Pearson `kurt = 4.32`, `n = 101`): **`DSR = 1.23e-8`**.
  - Best overall across all 228 trials (`H-C1`, `SR = +0.172`, `skew = +0.30`, Pearson `kurt = 3.17`, `n = 69`): **`DSR = 8.80e-7`**.
  - Excluding `ZT` (`168` cells, `sd(SR) = 0.139`, `SR_0 = 0.377`): **`DSR = 0.0216` (2.2%)**.
- **Existence cross-check (Gross Holm on 224 cells):** `7 of 224` cells survive one-sided Holm on gross P&L at `p < 0.05`, led by `both_3y_ZT_w60_ps5` (`gross = +0.413 bp`, `NW t = +4.72`, `gross_holm_p = 0.0009`).

---

### (e) Data Problems Found (With Direct Evidence)

All items are recorded programmatically in `results.json["data_audit"]`:
1. **Rebuilt extract now includes `129` FRN auctions** (`2014-01-29..2024-07-24`; `108` on Wednesdays), fixing the Round 1 omission where FRN days lacked `high_yield` and slipped into control days.
2. **Two `$25M` Treasury small-value contingency test auctions** (`2019-06-21` 10y at `11:00`, `2021-12-02` 20y at `13:00`, both 100% primary dealer): now excluded per Amendment 1 and masked out of trailing dealer-share/offering averages.
3. **17 cross-tenor reopenings misclassified by `original_security_term` (`tenor_years != auctioned_tenor_years`):** 6 2y auctions tagged 5y, 3 2y tagged 7y, 7 5y tagged 7y, 1 3y tagged 10y (`2019-11-05`). Fixed in AUC-1b by parsing `security_term`; on v1, remapping shifts dev `+0.441/+0.051 -> +0.466/+0.077 bp` and val `+0.299/-0.094 -> +0.289/-0.103 bp`.
4. **Mid-contract `ZTH9` tick collapse in `instruments.parquet`:** `ZT` switched from `1/128` to `1/256` on `2019-01-14`, so `2018-12-11` and `2019-01-08` secondary `3y -> ZT` auctions are under-costed by half a tick (`0.002–0.004 bp` average impact on `ZT`; zero impact on set P or AUC-1b).
5. **Dual `13:00` nominal auctions on `2016-09-12`** (`3y` `$24B` and `10y` `$20B`); dropping shifts dev v1 `+0.441/+0.051 -> +0.434/+0.043 bp`.
6. **Verified clean/harmless:** `rolls.parquet` contains phantom Sunday `2018-08-05` (absent from `bars_1m`/`bars_1s`), `2020-02-27` truncated session (`13:19` last bar) is doubly caught by `early_close` and `databento_degraded`, and `bars_1m["mean_spread_px"]` is 100% null across all 6 roots.

---

### (f) What We Changed in Round 2 (Summary of Part A -> Part B Evolution)

Round 1 showed that v1's stand-alone failure came from paying `0.39 bp` in two-leg crossing costs across high-tick belly contracts (`ZN`, `ZF`), including zero-effect `7y` auctions, and holding the post-leg for three hours through late-afternoon noise and `14:00 ET` FOMC minutes. Our Round 2 **AUC-1b** proposal fixes all four defects cleanly with zero estimated parameters: parse actual remaining maturity (`security_term`), drop `7y` and `2y/3y`, execute the parallel duration pressure in the lowest-cost-per-DV01 CME contract (`UB`, cutting round-trip cost ~40% to `0.23 bp`), and exit the post-leg at `13:55 ET` (50 minutes after `13:05`, 5 minutes before `14:00 ET` FOMC minutes). If AUC-1b fails its holdout kill list (`H-K1..H-K6`), AUC-1 remains cleanly on `watch` as a zero-cost supply-timing conditioner.

---

### (g) Plain-Language Summary (For the Desk Website)

Every month the U.S. Treasury auctions tens of billions of dollars of 5-, 7-, 10-, 20-, and 30-year notes and bonds at 1:00 p.m. New York time, forcing primary dealers to absorb a large, scheduled burst of interest-rate risk. Academic work on cash Treasury bonds (Fleming, Liu, and Nguyen, FRBNY Staff Report 1188) finds that yields rise in the three hours before an auction as dealers hedge and fall afterward as inventory clears. Testing the pre-registered calendar trade on 1-second CME Treasury futures from June 2010 through July 2024 — strictly excluding FOMC statement days, early closes, non-1:00 p.m. closes, small-value test auctions, and degraded vendor days, while reserving August 2024 onward as an untouched holdout — confirms that the pre- and post-auction cycle carries over into futures: before costs, the baseline trade earned `+0.44 bp` of yield per auction in 2010–2018 (`t = 3.02`, and `+0.78 bp`, `t = 4.83` above FRN-screened matched non-auction control days) and `+0.30 bp` in 2019–2024 (`t = 1.62`). However, crossing the bid-ask spread twice across matched contracts costs `0.39 bp`, leaving the baseline v1 trade unprofitable (`+0.05 bp` net in 2010–2018 and `-0.09 bp` in 2019–2024), so v1 is rejected as a standalone trade and placed on `watch`. Focusing exclusively on the 2010–2018 development sample across 49 pre-planned variants, our revised **AUC-1b** proposal drops the dead 7-year tenor, trades 5-, 10-, 20-, and 30-year auctions in the lowest-cost long-duration contract (`UB`, cutting round-trip cost to `0.23 bp`), and closes the post-auction leg at 1:55 p.m. before 2:00 p.m. FOMC minutes and afternoon drift. This achieves `+0.38 bp` net (`t = 2.79`, Sharpe `0.96`; ex-minutes `+0.35 bp`, `t = 2.42`) in 2010–2018 and `+0.35 bp` net (`t = 2.17`, Sharpe `0.88`; ex-minutes `+0.35 bp`, `t = 2.07`) in 2019–2024 — though 2019–2024 was already seen in Round 1, so only a one-shot test on the untouched post-August-2024 holdout (under strict kill criteria and real post-November-2025 bid-ask spreads) can establish whether the edge survives today.
