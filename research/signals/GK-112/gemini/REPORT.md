# GK-112 Independent Study Report (Gemini — Round 2 Revision)

**Signal:** `GK-112 / event_macro.release_reversal / v1` (Part A) & Continuation Proposal `GK-112C-Gemini` (Part B)
**Part A Verdict:** **`reject` (confirmed under Round 2 conventions)** — triggers Kill Criteria 1 and 2 (Kill Criterion 4 is **not applicable** because baseline $\delta = 1\text{ s}$ net mean is negative); fails Gates G1–G5; 0 of 216 pre-registered variants survive positive Holm-Bonferroni; $\text{DSR}(N=216) = 0.0045$.
**Part B Proposal:** `GK-112C-Gemini` (`basket_dv01_h30_thr2` — equal-DV01 liquid-curve basket `ZF/ZN/ZB/UB`, cross-curve standardized shock $|\bar z| \ge 2.0$, $h = 30\text{ min}$, $\delta = 1\text{ s}$; 48 continuation variants searched strictly on development).
**Code & Artifacts:** [`study.py`](study.py) · [`results.json`](results.json) · [`fig1_cumulative_net_pnl.png`](fig1_cumulative_net_pnl.png) · [`fig2_event_price_path.png`](fig2_event_price_path.png) · [`fig3_cross_root_and_placebos.png`](fig3_cross_root_and_placebos.png) · [`fig4_continuation_proposal.png`](fig4_continuation_proposal.png)

---

## Round 2

### 1. Summary of Every Change Made in Round 2 (Conventions & Section 2 Review Fixes)

Every item from Claude's Round 1 review (`review_r1.md`, Sections 2 and 3) was implemented in [`study.py`](study.py) and regenerated into [`results.json`](results.json) and all PNG figures:

1. **Rebuilt extract & `quality.csv` directly enforced (Convention 1):** `filter_candidate_events()` now reads both `action == "exclude"` (catching the `2014-10-03` vendor gap and `2025-11-28` Globex incident explicitly) and `action == "separate"` (excluding pre-Ultra-10Y `TN` through `2016-01-11`, 290 event days) directly from the extract's `quality.csv` (using a defensive `csv.reader` parser). `no_bars` drops now consist solely of the two Good Friday market closures (`2017-04-14`, `2020-04-10`).
2. **Strict exit `< deadline` & per-horizon entry strictly before exit (Convention 2):** Verified unchanged in `_extract_trade_pair()`: `p_out` is the `close` of the last 1-second bar with `rel_s < 60 + delta + 60*h`, and `p_in` is extracted per `(h, delta)` strictly inside `[60 + delta, exit_s)` so no late fill can leak into a shorter hold (confirmed 0 empty/same-bar cases on `ZF/ZN/TN/ZB/UB`, and 1 empty / 4 single-bar 5m cases handled cleanly on `ZT`).
3. **Rolling 24-event scale restarted after the holdout gap + date-specific half-tick zero-scale floor (Convention 3 & Gemini Fix #3):** `compute_causal_signal()` now partitions the event series into disjoint segments before and after `2024-01-01..2025-07-31` so zero 2023 moves enter 2025–2026 scales. The first 24 `seen` events (`2025-08-01..2026-02-27`) are dropped as burn-in, bringing active `seen` to **`n = 39`** (`2026-03-05..2026-11-17`, matching the restarted convention across studies) and moving `ZN` `seen` net from `+1.80` ($n=63$) to **`+6.95 pbps`** ($t = +0.75$, per-trade `+7.53 pbps`). `compute_trailing_20d_rv()` also restarts across the holdout gap. A new fail-closed assertion (`_assert_holdout_restart_isolated`) proves corrupting all pre-holdout bars leaves every `seen` signal bit-identical. When trailing median $\tilde\sigma_e = 0$ (24 `ZT` ZIRP events), the causal floor now uses `0.5 * tick_pts` for that contract date (`1/128` during 2011–2012).
4. **Date-specific contract tick size from `instruments.parquet` in costs (Convention 4):** `build_tick_size_lookup()` joins `rolls.parquet` to outright futures rows (`instrument_class == 'F'`) in `instruments.parquet` by `(root, front_symbol, front_id)` with 100% session coverage (`0` missing days). `ZT` now uses `1/128` (`0.0078125`) through `2018-11-30` and `1/256` (`0.00390625`) from `2018-12-03` onward (`ZTH9`; see Section (d) note on CME's `2019-01-14` live cut date). As a result, `ZT` development net drops from `-1.44` ($t = -4.62$) to **`-1.85 pbps`** ($t = -5.84$, round-trip cost `0.790` vs `0.483 pbps` in validation), widening cross-sectional SR dispersion across the 216-variant grid and reducing the best secondary DSR from `0.0525` to **`0.0045`**. The former Round-1 exploratory variant E12 (`zt_historical_tick_cost_rev`) is now baked into the baseline and retired from the exploratory list (leaving 11 Part-A exploratory diagnostics).
5. **Per-eligible-event AND per-trade means reported alongside (Convention 5):** All 11 required headline keys on `development`, `validation`, `seen`, and every item in `secondary` remain per eligible event (flats included), while `summarize_per_trade()` attaches `n_traded`, `trade_rate`, `mean_gross_pbps_per_trade`, `mean_net_pbps_per_trade`, `median_net_pbps_per_trade`, `nw_t_per_trade`, and `hit_rate_per_trade` alongside in `primary_diagnostics`, `secondary[i].per_trade`, `by_root_per_trade`, `round2_continuation`, and every headline table below. On `ZN`: development is **`-5.43 pbps`** per eligible event ($n=465$) vs **`-6.02 pbps`** per trade ($n_{\text{tr}}=420$); validation is **`-3.09 pbps`** per event ($n=207$) vs **`-3.37 pbps`** per trade ($n_{\text{tr}}=190$).
6. **Volatility terciles fixed on development (Convention 6):** Retained (`35.62` and `40.53 pbps/day` on `ZN`), with `0` missing `rv20` events across all windows.
7. **Kill criterion 4 corrected to `Not applicable` (Convention 7 & Gemini Fix #2):** Because the baseline $\delta = 1\text{ s}$ net mean is negative (`-5.434 pbps`), KC4 (`delta = 60 s` keeps `< 50%` of `1 s` net mean) is now reported as **`not_applicable`** (`triggered_reject: null`) rather than triggered.
8. **Retraction of `2015-03-06` "printed 1 minute late" and MDP 2 clock-offset claims (Gemini Fix #1):** We audited raw 1-second bars across all `empsit` and `cpi` mornings (`2010–2023`, `metadata.clock_alignment_audit` in [`results.json`](results.json)). On `2015-03-06`, `ZN` posted a +13-tick (`4,168`-contract) move at `-2 s` (`13:29:58 UTC`) and the main sell-off began at `+62 s` (`3,155` contracts); claiming BLS "printed 1 minute late" is not established. Across all `empsit`/`cpi` mornings, the median first $\ge 3$-tick move occurs at **`+1.0 s`** in both `MDP 2` ($n=129$, IQR `[0.0, 1.0] s`, median peak-volume second `+2.0 s`) and `MDP 3` ($n=191$, IQR `[1.0, 2.0] s`, median peak-volume second `+4.0 s`), confirming **no systematic clock offset in either era**. All Round-1 text has been corrected accordingly.
9. **Post-hoc "UB continuation merits study" remark removed (Gemini Fix #4):** Removed from the reversal discussion and replaced by the structured, development-only Round 2 Part B continuation design below.

**Part A Verdict Under Round 2 Conventions:** **Rejection unambiguously confirmed.** Primary `ZN` reversal loses `-5.43 pbps` net ($t = -3.86$, per-trade `-6.02`) on development and `-3.09 pbps` net ($t = -1.03$, per-trade `-3.37`) on validation; all 6 roots remain negative gross and net on both development and validation; 0 of 216 pre-registered variants survive positive Holm-Bonferroni (`66` survive two-sided Holm with *negative* sign); best secondary $\text{DSR}(N=216) = 0.0045$.

---

### 2. Part B — Continuation Proposal (`GK-112C-Gemini`)

#### Development-Only Search Summary (48 Variants Searched $\le 50$ Cap)

All continuation exploration and variant selection were conducted **strictly on the development window (`2010-06-07..2019-12-31`) only** before touching `validation` or `seen`. Exactly **48 continuation variants** (hard-checked `<= 50` in `run_dev_continuation_search()`, logged completely in `results.json["round2_continuation"]["search_variants"]`) were evaluated across four pre-planned blocks:
- **Block 1 (15 variants):** `ZN` $\times$ $h \in \{2, 3, 5, 15, 30\}\text{ min}$ $\times$ `{continuous (+z1), threshold |z1|>=1, threshold |z1|>=2}`.
- **Block 2 (12 variants):** `{ZF, ZB, UB}` $\times$ $h \in \{3, 30\}\text{ min}$ $\times$ `{continuous, |z1|>=2}`.
- **Block 3 (13 variants):** 4-root liquid curve baskets (`ZF, ZN, ZB, UB`, equal-notional and equal-DV01, $h \in \{3, 30\}\text{ m}$, $k \in \{1.0, 2.0\}$), intermediate threshold $k=1.5$ (`ZN`/`ZF`), minute-1 directional efficiency filter (`|P_1-P_-|/(H_1-L_1) >= 0.5`), Tier-1 release filter (`empsit/cpi/ppi`), formation windows `30 s` and `120 s`, and `-10 s` pre-release anchor.
- **Block 4 (8 variants):** `ZN` $h=1\text{ m}$ burst (`|z1|>=1`), `h=60m` hold (`ZN/ZF/UB` and 4-root baskets), and basket threshold/continuous neighbors (`k=1.5`, continuous).

**Key empirical findings from the 48-variant development search:**
1. **Short-hold continuation ($h = 1\text{–}5\text{ min}$) fails to clear crossing-the-spread costs on development.** Although gross drift is positive in minutes 1–3 (`ZN` continuous $h=3\text{ m}$ gross `+1.711 pbps`; `UB` `+3.017 pbps`), crossing 1 full quoted spread + `$2.50` fee makes virtually every short-hold variant net negative (`ZN_h1_thr1`: `-0.312` [$t=-1.43$]; `ZN_h2_cont`: `-1.479` [$t=-1.79$]; `ZN_h3_cont`: `-0.502` [$t=-0.55$]; `ZN_h3_thr1`: `-0.100` [$t=-0.37$]; `ZN_h3_thr2`: `-0.013` [$t=-0.07$]; `ZN_h5_thr2`: `-0.022`; `ZF_h3_thr2`: `-0.112`; `ZB_h3_thr2`: `-0.149`; `UB_h3_thr2`: `+0.152` [$t=+0.35$], stressed `-0.123`). Shorter (`30 s`) and longer (`120 s`) formation clocks at $h=3\text{ m}$ also lose net (`-0.241` and `-0.387 pbps`).
2. **Large-shock ($|z| \ge 2.0$) medium-horizon continuation is the only cluster that clears costs (including 1.5x G4 spread stress) on development:**

| Rank (Dev $t$) | Variant (Development Only, 2010–2019) | $n$ ($n_{\text{tr}}$) | Gross | Net / Ev | NW $t$ | Net / Trade | G4 Stress Net | Sharpe | IC |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | `basket_eq_h60_thr2` | 461 (128) | $+1.422$ | $+0.954$ | $+1.67$ | $+3.436$ | $+0.746$ | $+0.54$ | $+0.149$ |
| 2 | `basket_dv01_h60_thr2` | 461 (128) | $+1.004$ | $+0.625$ | $+1.55$ | $+2.252$ | $+0.463$ | $+0.50$ | $+0.148$ |
| 3 | `ZF_h30_thr2` | 466 (140) | $+0.567$ | $+0.307$ | $+1.51$ | $+1.023$ | $+0.209$ | $+0.49$ | $+0.120$ |
| **4 (Proposed)** | **`basket_dv01_h30_thr2`** | **461 (128)** | **$+0.852$** | **$+0.473$** | **$+1.43$** | **$+1.704$** | **$+0.311$** | **$+0.47$** | **$+0.157$** |
| 5 | `basket_eq_h30_thr2` | 461 (128) | $+1.104$ | $+0.637$ | $+1.38$ | $+2.293$ | $+0.428$ | $+0.45$ | $+0.162$ |
| 6 | `ZN_h30_thr2` | 465 (119) | $+0.746$ | $+0.380$ | $+1.30$ | $+1.486$ | $+0.223$ | $+0.42$ | $+0.129$ |

3. **Why we selected `basket_dv01_h30_thr2` over the top $h=60\text{ m}$ or single-root cells (purely on development & hygiene):**
   - **$h = 30\text{ m}$ (`08:31:01 -> 09:01:01`) vs $h = 60\text{ m}$ (`09:31`):** `h = 60 m` crosses both `09:15 ET` Industrial Production releases and the `09:30 ET` NYSE cash equity open, and lies outside our `08:25–09:05` BBO-1S spread verification window; `h = 30 m` remains cleanly inside the 08:30 BLS event window.
   - **4-root equal-DV01 basket (`ZF, ZN, ZB, UB`) vs single root:** Avoids cherry-picking whichever single tenor led in 2010–2019 (`ZF` vs `ZN` vs `UB`), excludes `ZT` (punitive pre-2019 `1/128` tick and ZIRP dead-zone) and `TN` (absent before 2016), aligns notional allocation with CME Globex depth (`75.9%` notional in `ZF+ZN`, only `10.2%` in `UB`), and **cross-curve averaging ($\bar z$) lifts development Spearman IC to $+0.157$ (IC NW $t = +3.09$)**—higher than every individual root (`ZF +0.120`, `ZN +0.129`, `ZB +0.110`, `UB +0.099`).
   - **Binary threshold $|\bar z| \ge 2.0$:** Eliminates trading tiny `ximpim`/quiet prints whose gross drift cannot pay a 1-tick spread, avoids continuous $5\times$ NFP tail-leverage blow-up, and requires zero calendar cherry-picking or path filters.
4. **Multiple-testing transparency (48 continuation variants on dev):** **0 of 48** variants survive one-sided Holm-Bonferroni at $\alpha = 0.05$ (`proposed Holm p = 1.000`). **$\text{DSR}(N=48) = 0.214$** for `basket_dv01_h30_thr2` (and `0.281` for best-in-search `basket_eq_h60_thr2`). Even before inspecting validation, development evidence (`t = +1.43`, Sharpe `+0.47`) is modest and below standalone Book A thresholds.

#### Full Specification of Proposed Continuation Strategy (`GK-112C-Gemini`)

```
name / variant_id: GK-112C-Gemini / basket_dv01_h30_thr2
mechanism:         Slow institutional absorption & duration hedging following large parallel macro
                   surprises at 08:30 ET BLS releases; small moves cannot clear a 1-tick spread.
universe:          Four liquid CME Treasury futures: ZF, ZN, ZB, UB (front contracts per rolls.parquet).
event set:         All 08:30 ET BLS release mornings (empsit, cpi, ppi, eci, ximpim) valid across all
                   four roots (non-degraded, non-excluded in quality.csv, non-roll, >=1 trade in
                   [-60s, 0s) and [0s, 60s) on every leg).
formation window:  r_{1,r} = 1e4 * (P_{1,r} - P_{-,r}) / P_{-,r}, where P_{-,r} = last bar close in
                   [08:25:00, 08:30:00) NY and P_{1,r} = last bar close in [08:30:00, 08:31:00) NY.
causal scale:      Per-root trailing 24-event median of |r_{1,r}| strictly over prior dates, restarted
                   after the holdout gap, with causal floor 0.5 * min_price_increment / P_{-,r} * 1e4;
                   z_r = clip(r_{1,r} / sigma_r, -5, 5).
signal:            z_bar = (z_ZF + z_ZN + z_ZB + z_UB) / 4;
                   s = +sign(z_bar) * 1[|z_bar| >= 2.0]   (binary {-1, 0, +1}).
entry & exit:      Per leg, entry = open of first 1s bar with rel_s >= 60 + delta (delta = 1 s primary;
                   5 s and 60 s robustness) strictly before exit; exit = close of last 1s bar with
                   rel_s < 60 + delta + 1800 (h = 30 min, 09:01:01 NY).
sizing:            Equal-DV01 unit risk (25% DV01 per leg when |z_bar| >= 2.0, else 0). Using the
                   fixed CTD durations (ZF 4.1, ZN 6.3, ZB 13.5, UB 18.5), price-notional weights are
                   ZF 45.95%, ZN 29.91%, ZB 13.96%, UB 10.18% (effective portfolio duration 7.536 yr).
                   At 100 ZN contracts (~$63k DV01/leg), leg sizes are ~154 ZF, 100 ZN, ~47 ZB, ~34 UB
                   vs median 08:31:00-08:31:15 shock-day TOB depth of 223 ZF, 643 ZN, 157 ZB, 76 UB.
cost model:        Per leg: 1 full quoted spread in ticks (1.0 tick from spreads.parquet) * contract
                   date min_price_increment (instruments.parquet) + USD 2.50 round-trip fee, converted
                   at each event's own entry price; G4 stress = 1.5x spread.
filters:           None beyond |z_bar| >= 2.0 (no release-kind exclusions, no intraday path filters).
causality proof:   assert_continuation_causal() verified invariance under future r1 corruption across
                   3 cut dates (2013-06-07, 2016-11-04, 2022-06-10) and pre-holdout corruption isolation.
```

#### Development, Validation, and Seen Performance (`GK-112C-Gemini`)

> **Important caveat on validation:** All four researchers already observed `validation` (`2020-01-01..2023-12-31`) in Round 1 (and `seen` `2025-08-01..2026-11-20` is consumed). Validation numbers below are **not clean out-of-sample evidence**. Confirmation relies exclusively on Claude's single future run of the untouched holdout (`2024-01-01..2025-07-31`) plus fresh releases after `2026-11-20`.

| Metric (`GK-112C-Gemini`, $\delta = 1\text{ s}$, $h = 30\text{ m}$) | Development (2010–2019, design) | Validation (2020–2023, *seen in R1*) | Seen (2026 restarted, *consumed*) |
|---|---:|---:|---:|
| Eligible events $n$ (`n_traded` / trade rate) | 461 (`128` / 27.8%) | 207 (`63` / 30.4%) | 39 (`13` / 33.3%) |
| Mean gross P&L / eligible event (`pbps`) | $+0.852$ | $+0.532$ | $-2.069$ |
| Round-trip cost per unit $|s|$ (`pbps`) | $1.368$ | $1.369$ | $1.678$ |
| **Mean net P&L / eligible event (`pbps`)** | **$+0.473$** | **$+0.111$** | $-2.632$ |
| **NW $t$ (lag 1, per eligible event)** | **$+1.43$** | **$+0.13$** | $-1.29$ |
| **Mean net P&L / trade (`pbps`)** (median / trade) | **$+1.704$** ($+3.448$) | **$+0.366$** ($+2.071$) | $-7.896$ ($-10.043$) |
| Per-trade NW $t$ / Per-trade hit rate | $+1.48$ / $57.0\%$ | $+0.12$ / $52.4\%$ | $-1.42$ / $38.5\%$ |
| Annualised Sharpe (per eligible event) | $+0.467$ | $+0.062$ | $-1.487$ |
| Spearman IC (IC NW $t$) | $+0.157$ ($+3.09$) | $+0.054$ ($+0.70$) | $-0.180$ ($-1.01$) |
| Mean net yield bp / event (per trade) | $+0.063$ ($+0.226$) | $+0.015$ ($+0.049$) | $-0.349$ ($-1.048$) |
| Mean net USD / `$100k` notional (per trade) | $+\$4.73$ ($+\$17.04$) | $+\$1.11$ ($+\$3.66$) | $-\$26.32$ ($-\$78.96$) |
| **G4 stress (1.5x spread) net / ev (`pbps`, $t$)** | **$+0.311$** ($+0.94$) | **$-0.069$** ($-0.08$) | $-2.875$ ($-1.40$) |
| Delay decay net / ev: $\delta = 1\text{ s} \to 5\text{ s} \to 60\text{ s}$ | $+0.473 \to +0.462$ (98%) $\to +0.345$ (73%) | $+0.111 \to +0.059$ (53%) $\to -0.052$ | $-2.632 \to -2.667 \to -2.106$ |
| Non-release weekday placebo gross ($t$) / net ($t$) | $+0.020$ ($+0.18$) / $-0.322$ ($-2.91$) | $+0.073$ ($+0.35$) / $-0.227$ ($-1.08$) | $+0.016$ ($+0.07$) / $-0.262$ ($-1.16$) |

![GK-112C-Gemini cumulative P&L and constituent leg breakdown](fig4_continuation_proposal.png)

**Diagnostic breakdown & honest caveats before holdout:**
- **Constituent legs (`by_leg`, shared $\bar z$):** On development, **4 of 4 legs** are positive net with uniform yield continuation (`ZF +0.291 pbps` [`+0.071 bp`], `ZN +0.429` [`+0.068 bp`], `ZB +0.665` [`+0.049 bp`], `UB +1.161` [`+0.063 bp`]). On validation (*already seen in R1*), only the **2 long-end legs** remain positive net (`ZB +0.759` [`+2.495/trade`], `UB +2.061` [`+6.771/trade`]) while belly legs slip negative after costs (`ZF -0.275`, `ZN -0.261`).
- **Sharp post-2015 era attenuation (`by_era`):** `MDP 2` ($n=254$, pre-Nov 2015) accounts for most of the edge (`gross +1.196`, `net +0.805 pbps`, $t = +1.77$, IC $+0.189$), whereas `MDP 3 dev` ($n=207$, `net +0.066`, $t = +0.14$) and `MDP 3 val` ($n=207$, `net +0.111`, $t = +0.13$) are near breakeven after costs, and `seen` ($n=39$, 13 trades) is negative (`-2.632 pbps`, $t = -1.29$).
- **Release kinds & vol terciles:** On dev, **5 of 5** release kinds and **3 of 3** vol terciles (`low +0.347`, `mid +0.267`, `high +0.804`) are positive net. On validation, continuation is concentrated in `cpi` (`+1.912 pbps`, 25 trades) and the `high`-vol tercile (`+1.057 pbps`, $n=115$), while `low` (`-1.050`) and `mid` (`-1.111`) vol terciles lose money.
- **BBO shock-day spread audit (`spreads.parquet`, 13 traded vs 26 flat `seen` days, `08:31:00–08:31:15`):** Even on $|\bar z| \ge 2.0$ shock days, median spread stays **1.0 tick** on all four roots with mean spread widening only `0.005–0.041` ticks (`ZN 1.005`, `ZB 1.026`, `ZF 1.041`, `UB 1.041`), validating the 1-tick cost assumption.
- **Honest prior:** Because post-2015 net drift is thin (`+0.09 pbps` across 414 MDP 3 dev+val events), `DSR(N=48) = 0.214`, and validation fails 1.5x G4 stress (`-0.069 pbps`), our prior is skeptical that `GK-112C-Gemini` clears standalone Book A gates on the untouched holdout; its more durable desk value may be as an **execution conditioner** (avoid fading or stepping in front of $|\bar z| \ge 2.0$ BLS shocks for 30 minutes).

#### Falsifiable Kill List for `GK-112C-Gemini` (Run Once by Claude on Untouched Holdout + Fresh Releases)

| ID | Pre-Registered Kill Criterion |
|---|---|
| **KC1** | **Holdout Sign & Net Economics:** Reject if untouched holdout (`2024-01-01..2025-07-31` + fresh post-`2026-11-20` releases) mean net P&L per eligible event $\le 0$ OR per-trade mean net P&L $\le 0$. |
| **KC2** | **Cost Stress & Statistical Materiality:** Reject if untouched holdout G4 stressed net P&L (`1.5x` spread + `$2.50` fee per leg) $\le 0$, OR if pooled untouched OOS NW $t < 1.5$ once $n_{\text{traded}} \ge 40$. (If holdout alone yields $n_{\text{traded}} < 15$, hold in `watch` until fresh releases reach $n_{\text{traded}} \ge 40$; never promote on small $n$.) |
| **KC3** | **Cross-Tenor Breadth:** Reject if fewer than **3 of 4** constituent legs (`ZF, ZN, ZB, UB`) have positive net P&L on the untouched holdout. |
| **KC4** | **Delay Decay (Non-Latency):** When $\delta = 1\text{ s}$ net mean $> 0$, reject if $\delta = 5\text{ s}$ retains $< 70\%$ of $\delta = 1\text{ s}$ net mean OR $\delta = 60\text{ s}$ retains $< 50\%$. (Not applicable if $\delta = 1\text{ s}$ net mean $\le 0$, which already triggers KC1.) |
| **KC5** | **Placebo Specificity:** Reject if the identical `08:30 / 08:31` equal-DV01 basket rule on non-release weekdays produces positive net P&L with NW $t \ge 2.0$ (or positive gross $> 50\%$ of release-day gross with $t \ge 2.0$). |
| **KC6** | **BBO Execution Realism:** On any BBO-1S covered OOS sample, reject if executable bid/ask net P&L on $|\bar z| \ge 2.0$ days trails the trade-price + 1-tick cost model by $> 0.5\text{ pbps}$ per trade. |
| **KC7** | **Standalone Promotion Cap:** Even if KC1–KC6 pass, do **not** promote to standalone Book A (`research-pass`) unless pooled development + untouched holdout achieves G1 Spearman IC NW $t \ge 3.0$ and G4 stressed net NW $t \ge 2.0$; otherwise restrict landing shape to an adverse-selection / execution conditioner. |

---

## Executive Summary (Part A — Pre-Registered Reversal Study)

Across **13.5 years of unseen historical data** (`development` 2010-06-07..2019-12-31, $n = 465$; `validation` 2020-01-01..2023-12-31, $n = 207$), the pre-registered primary specification (`ZN`, continuous reversal $s = -z_1$, $h = 30\text{ min}$, $\delta = 1\text{ s}$) **fails decisively and exhibits the opposite sign** under the unified Round 2 conventions:

- **Development (2010–2019, $n=465$, $n_{\text{tr}}=420$):** mean gross P&L **$-3.22\text{ pbps}$** (NW $t = -2.32$, per-trade $-3.57$), mean net P&L **$-5.43\text{ pbps}$** (NW $t = -3.86$, per-trade **$-6.02\text{ pbps}$**, annualised Sharpe **$-1.26$**, Spearman IC **$-0.098$**, OLS slope of 30m forward return on $r_1 = +0.072$). All **10 of 10 years** (2010–2019), all **5 release kinds**, all **3 volatility terciles**, both **MDP 2 and MDP 3 eras**, and all **6 Treasury futures roots (`ZT`–`UB`)** had negative gross and negative net P&L for reversal.
- **Validation (2020–2023, $n=207$, $n_{\text{tr}}=190$):** mean gross P&L **$-0.68\text{ pbps}$** (NW $t = -0.23$, per-trade $-0.74$), mean net P&L **$-3.09\text{ pbps}$** (NW $t = -1.03$, per-trade **$-3.37\text{ pbps}$**, Sharpe **$-0.50$**, IC **$-0.034$**, slope $+0.011$). Again, **all 6 roots** had negative gross and negative net P&L.
- **Seen (2025-08..2026-11, restarted after holdout gap: active `2026-03-05..2026-11-17`, $n=39$, $n_{\text{tr}}=36$, consumed non-evidence):** mean gross P&L $+10.18\text{ pbps}$ (NW $t = +1.10$, per-trade $+11.02$), mean net P&L $+6.95\text{ pbps}$ (NW $t = +0.75$, per-trade $+7.53$, median $0.00\text{ pbps}$, Sharpe $+0.81$). Driven by a handful of large CPI/NFP prints in a 39-event sample (median net $0.00$, per-trade median $-0.31\text{ pbps}$, high-vol tercile $-6.00\text{ pbps}$).

The empirical microstructure on 08:30 ET BLS releases in electronic CME Globex (2010–2023) is **post-release continuation (slow absorption)** rather than first-minute overshoot and reversal—even on a 5-second sub-minute clock (`08:30:06` to `08:31:00`). Whether continuation itself is economically tradable after costs is evaluated strictly under the Round 2 Part B protocol above.

---

## (a) Step-by-Step Procedure and Deviations from Pre-Registration

### Step-by-Step Implementation ([`study.py`](study.py))

1. **Data ingestion (read-only rebuilt extract, holdout physically absent):** Loaded `events.parquet` (769 08:30 ET BLS release mornings across `empsit`, `cpi`, `ppi`, `eci`, `ximpim`), `dataset_condition.parquet`, `rolls.parquet`, `instruments.parquet`, `quality.csv`, `spreads.parquet`, front-contract 1-second OHLCV via `ustalpha.studies.gk112.bars_1s_windows`, and front-contract 1-minute bars via `bars_1m("ZN")`. All timestamps remain tz-aware UTC; session-clock boundaries (`08:25`, `08:29`, `08:30`, `08:31`, `09:01`) are aligned via `America/New_York`.
2. **Event set $E_r$ filtering (per root):** Starting from 769 release mornings, excluded: (i) `quality.csv` `separate` dates (`TN` before `2016-01-12`, 290 event days), (ii) Databento UTC `degraded` days (5 event days on `ZT`/`ZF`/`ZN`/`ZB`/`UB`; 3 post-2016 on `TN`), (iii) `quality.csv` `exclude` dates (`2014-10-03` vendor gap — 1 event day on `ZT`/`ZF`/`ZN`/`ZB`/`UB`; `2025-11-28` — 0 event days, applied to placebos and `rv20`), (iv) root-specific `roll_session` dates (`ZT`/`ZF`/`TN` 1, `ZN` 2, `ZB`/`UB` 3), (v) days with no 1-second bars (2 Good Friday market closures: `2017-04-14`, `2020-04-10`), and (vi) days lacking a trade in `[08:29:00, 08:30:00)` (`ZT` 1, `TN` 2, `UB` 3) or `[08:30:00, 08:31:00)` (`ZT` 7). On `ZN`, this leaves 759 valid events before burn-in and **711 active post-burn-in events** (465 development, 207 validation, 39 restarted seen). Confirmed zero second scheduled releases fall in `(08:30, 09:05]` on any event morning.
3. **Price extraction & causality:** Since 1-second bar `ts` is bar start (UTC), bar `ts` covers `[ts, ts + 1s)`:
   - $P_-$: `close` of the last bar with $t_{\text{rel}} - 300\text{ s} \le \text{ts} < t_{\text{rel}}$ (requiring $\ge 1$ bar in $[-60\text{ s}, 0\text{ s})$).
   - $P_1$: `close` of the last bar with $t_{\text{rel}} \le \text{ts} < t_{\text{rel}} + 60\text{ s}$ (complete at `08:31:00.000`).
   - $P_{\text{in}}$: `open` (first trade) of the first bar with $\text{ts} \ge t_{\text{rel}} + 60\text{ s} + \delta$ and $\text{ts} < t_{\text{exit}}$ (extracted separately per horizon).
   - $P_{\text{out}}$: `close` (last trade) of the last bar with $\text{ts} < t_{\text{rel}} + 60\text{ s} + \delta + h$.
4. **Causal scaling and signal (restarted across holdout):** Computed $r_1 = 10^4 (P_1 - P_-)/P_-$ (`_pbps`), trailing 24-event median $\tilde\sigma_e = \operatorname{median}(|r_{1,e-24}|, \dots, |r_{1,e-1}|)$ strictly over prior valid events in the same contiguous segment (restarted after `2025-07-31`), dropped the first 24 burn-in events per segment (`ZN` active sample begins `2010-11-17` in dev and `2026-03-05` in seen; `TN` begins `2016-06-16`), applied the causal half-tick floor when $\tilde\sigma_e = 0$, clipped $z_1 = \operatorname{clip}(r_1 / \tilde\sigma_e, -5, 5)$, and formed primary $s = -z_1$ and thresholded secondary signals $s = -\operatorname{sign}(z_1)\mathbf{1}[|z_1| \ge k]$, $k \in \{0.5, 1, 2\}$.
5. **Cost model (Convention 4):** From `spreads.parquet` (`08:31:00`–`09:01:00` NY on the 52 non-degraded release days from `2025-12-03` to `2026-11-17`), the median quoted spread is exactly **1.0 tick** for every one of the six roots. Round-trip cost per event uses the contract's date-specific `min_price_increment` (`tick_pts`) from `instruments.parquet`: $c_e = \left((1 + \lambda)\cdot 1.0 \cdot \text{tick\_pts}_e + 2.50 / \text{point\_usd}\right) / P_{\text{in},e} \cdot 10^4\text{ pbps}$ with $\lambda = 0$ base and $\lambda = 0.5$ under G4 stress. Net P&L is $n_e = g_e - |s_e| c_e$.
6. **Fail-closed causality self-checks (`assert_signal_causal` & `assert_continuation_causal`):** Verified input purity, 8 interior cut events (`2011-06-15`..`2012-09-07`) under future bar corruption and truncation, **holdout-gap restart isolation** (corrupting all pre-holdout bars leaves every `seen` signal identical to `1e-12`), `rv20` causality across 3 cut dates, and multi-root continuation basket causality across 3 cut dates + holdout isolation. **Result: ALL PASSED.**

### Explicit Deviations from Pre-Registration (and Reasons)

1. **Causal zero-scale guard ($\tilde\sigma_e = 0$, Convention 3):** On **24 `ZT` events** in Dec 2011–Jun 2012 (ZIRP peak) and **8 `ZN` non-release placebo days**, at least 13 of the prior 24 events had $r_1 = 0$, yielding $\tilde\sigma_e = 0$. Strictly when $\tilde\sigma_e = 0$, we substitute a causal floor of $0.5 \times \text{tick\_pts}_e / P_- \times 10^4\text{ pbps}$ (leaves 100% of `ZN`, `ZF`, `TN`, `ZB`, `UB` release events untouched).
2. **Literal trade-bar interpretation for $P_{\text{in}}$ / $P_{\text{out}}$ (Convention 2):** Used `open` of the first bar $\ge t_{\text{entry}}$ (strictly $< t_{\text{exit}}$) and `close` of the last bar $< t_{\text{exit}}$. Sensitivity using `close` of the entry bar is virtually identical: `ZN` dev net $-5.56\text{ pbps}$ ($t=-3.94$) vs $-5.43\text{ pbps}$ ($t=-3.86$).
3. **Date-specific `instruments.parquet` tick size & holdout-gap restart (Conventions 3 & 4):** Both fixed for Round 2 across all four studies to correct `ZT`'s historical `1/128` tick size and eliminate 2023 $\to$ 2025 scale leakage across the absent holdout.
4. **Phantom 1-bar Sunday session dropped from `rv20` & dev-fixed terciles (Convention 6):** Dropping the 1-bar Sunday session `2018-08-05` (`21:59 UTC`) prevents `NaN` propagation across 20 sessions, and fixing volatility tercile thresholds on development (`35.62`, `40.53 pbps/day`) avoids future distribution leakage.
5. **Trials log path:** Because our workspace write contract strictly limits modifications to `research/signals/GK-112/gemini/**`, we did not edit repo-root `research/trials.csv`; every one of the **281 evaluated variants** (`216` Part-A secondary + `6` extra delay-decay + `11` Part-A exploratory = `233` Part A, plus `48` Part-B continuation search variants) is logged completely in [`results.json`](results.json).

---

## (b) Primary Results and Verdict Against Kill Criteria & Gates

### Headline Primary Results (`ZN`, $s = -z_1$, $h = 30\text{ min}$, $\delta = 1\text{ s}$)

| Metric | Development (2010–2019) | Validation (2020–2023) | Dev + Val Pooled | Seen (restarted 2026, non-evidence) |
|---|---:|---:|---:|---:|
| `n_events` (`n_traded` / trade rate) | 465 (`420` / 90.3%) | 207 (`190` / 91.8%) | 672 (`610` / 90.8%) | 39 (`36` / 92.3%) |
| `mean_gross_pbps` (per trade) | $-3.221$ ($-3.567$) | $-0.678$ ($-0.738$) | $-2.438$ ($-2.686$) | $+10.176$ ($+11.024$) |
| `cost_pbps_roundtrip` (per unit $|s|$) | $1.433$ | $1.458$ | $1.440$ | $1.668$ |
| **`mean_net_pbps` (per eligible event)** | **$-5.434$** | **$-3.094$** | **$-4.713$** | $+6.952$ |
| **`mean_net_pbps_per_trade` (non-zero $s$)** | **$-6.016$** | **$-3.371$** | **$-5.192$** | $+7.531$ |
| `median_net_pbps` (per trade) | $-0.363$ ($-0.992$) | $-0.672$ ($-1.412$) | $-0.387$ ($-1.143$) | $0.000$ ($-0.305$) |
| `nw_t` lag 1 (per-trade NW $t$) | **$-3.859$** ($-3.848$) | **$-1.025$** ($-1.027$) | **$-3.496$** ($-3.493$) | $+0.754$ ($+0.755$) |
| `hit_rate` ($n_e > 0$ / per-trade) | $0.348$ ($0.386$) | $0.372$ ($0.405$) | $0.356$ ($0.392$) | $0.436$ ($0.472$) |
| `sharpe_ann` | $-1.257$ | $-0.497$ | $-0.944$ | $+0.809$ |
| `ic_spearman` | $-0.0975$ | $-0.0336$ | $-0.0737$ | $+0.2112$ |
| `ic_nw_t` | $-1.936$ | $-0.462$ | $-1.774$ | $+1.434$ |
| `slope_fwd_on_r1` | $+0.0720$ | $+0.0109$ | $+0.0479$ | $-0.1635$ |
| Worst decile net (`pbps`) | $-32.07$ | $-29.07$ | — | $-23.90$ |
| Mean net USD / unit signal (per trade) | $-\$69.24$ ($-\$76.66$) | $-\$35.81$ ($-\$39.01$) | — ($-\$64.94$) | $+\$77.43$ ($+\$83.89$) |
| Mean net yield bp, dur 6.3 (per trade) | $-0.863$ ($-0.955$) | $-0.491$ ($-0.535$) | — ($-0.824$) | $+1.103$ ($+1.195$) |
| G4 stress (1.5x spread) net (`pbps`, $t$) | $-6.388$ ($-4.50$) | $-4.136$ ($-1.36$) | — | $+5.562$ ($+0.60$) |

*Note on cost scaling:* Because `mean(|s|)` is $1.55$ (dev), $1.66$ (val), and $1.92$ (seen), average cost paid per eligible event is $2.21$, $2.42$, and $3.22\text{ pbps}$ respectively (`mean_gross_pbps - mean_net_pbps`).

![Cumulative gross and net P&L by window](fig1_cumulative_net_pnl.png)

![Average ZN price path around 08:30 ET release](fig2_event_price_path.png)

### Verdict Against Each Kill Criterion (Section 6)

| # | Pre-Registered Kill Criterion | Observed Result | Verdict |
|---|---|---|---|
| **KC1** | Reject if `development` mean net P&L $\le 0$ or NW $t < 2.5$ | Mean net $= -5.434\text{ pbps}$, NW $t = -3.859$ | **TRIGGERED (REJECT)** |
| **KC2** | Reject if `validation` mean net P&L $\le 0$ or $< \frac{1}{3}$ of dev mean | Mean net $= -3.094\text{ pbps} \le 0$ (NW $t = -1.025$) | **TRIGGERED (REJECT)** |
| **KC3** | Reject if non-release placebo shows same-sign effect with $t \ge 2$ | Non-release dev gross $= +0.162\text{ pbps}$ ($t = +0.40$); net $= -1.877\text{ pbps}$ ($t = -4.63$) | **Not triggered** *(gross is zero; negative net is cost drag on noise)* |
| **KC4** | Reject if $\delta = 60\text{ s}$ keeps $< 50\%$ of $\delta = 1\text{ s}$ net mean | Baseline $\delta = 1\text{ s}$ net $= -5.434 \le 0$ ($\delta = 60\text{ s}$ net $= -4.345$) | **Not applicable** *(Convention 7: no positive reversal to decay)* |
| **KC5** | Reject if `holdout` mean net P&L $\le 0$ | Holdout physically absent (not run; signal already killed) | **Not evaluated** |

### Verdict Against `ust-alpha-research` Gates (G0–G5)

- **G0 (Data trust):** **Pass with documented caveats** (100% coverage on 766 non-closed `ZN` event days, 0 duplicate or backward 1s timestamps; extract hygiene notes documented in Section (d)).
- **G1 (Predictive, pooled Dev+Val IC NW $t \ge 3$):** **FAIL** — pooled Spearman IC $= -0.0737$, NW $t = -1.774$ (wrong sign).
- **G2 (Delay decay $\ge 70\%$ at $+5\text{ s}$ / $+60\text{ s}$):** **FAIL / Not applicable** — no positive reversal exists at $+1\text{ s}$ to retain (gross continuation decays smoothly from $-3.22$ at $1\text{ s}$ to $-2.13$ at $60\text{ s}$ and $-1.00$ at $300\text{ s}$).
- **G3 (Robustness: same positive sign in $\ge 4/6$ roots and both MDP eras):** **FAIL** — **0 of 6 roots** positive on development, **0 of 6 roots** positive on validation, negative in both MDP 2 ($-6.81\text{ pbps}$) and MDP 3 ($-3.74$ dev / $-3.09$ val).
- **G4 (Economics under 1.5x spread stress, net $> 0$, $t \ge 2$):** **FAIL** — stressed net $-6.39\text{ pbps}$ ($t = -4.50$) on dev, $-4.14\text{ pbps}$ ($t = -1.36$) on val. Top-of-book depth at `08:31:00–08:31:10` on `ZN` (2025–2026) is ample (`1,131` bid / `888` ask contracts median; full 30-min median `2,243 / 2,302` contracts), so capacity is not the bottleneck—the alpha is negative.
- **G5 (Multiple testing):** **FAIL** — 0 of 216 pre-registered variants survive positive Holm-Bonferroni; best secondary $\text{DSR}(N=216) = 0.0045 < 0.95$.

**Final Part A Decision Label:** **`reject`**.

---

## (c) Robustness, Placebos, Delay Decay, and Multiple Testing

### Cross-Tenor Robustness (`by_root`, continuous $s = -z_1$, $h = 30\text{ m}$, $\delta = 1\text{ s}$)

| Root | Dev $n$ ($n_{\text{tr}}$) | Dev Gross | Dev Net / Ev ($t$) | Dev Net / Tr | Dev IC | Val $n$ | Val Gross | Val Net / Ev ($t$) | Val Net / Tr | Seen ($n=39$) Net ($t$) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `ZT` | 458 (353) | $-0.71$ | $-1.85$ ($-5.84$) | $-2.40$ | $-0.131$ | 207 | $-0.56$ | $-1.31$ ($-1.34$) | $-1.52$ | $+2.41$ ($+0.74$) |
| `ZF` | 466 (424) | $-2.33$ | $-3.73$ ($-3.97$) | $-4.10$ | $-0.098$ | 207 | $-0.35$ | $-1.79$ ($-0.84$) | $-1.96$ | $+5.56$ ($+0.80$) |
| `ZN` | 465 (420) | $-3.22$ | $-5.43$ ($-3.86$) | $-6.02$ | $-0.098$ | 207 | $-0.68$ | $-3.09$ ($-1.03$) | $-3.37$ | $+6.95$ ($+0.75$) |
| `TN` | 177 (160) | $-2.79$ | $-4.87$ ($-1.98$) | $-5.39$ | $-0.086$ | 207 | $-1.89$ | $-4.06$ ($-0.99$) | $-4.33$ | $+7.96$ ($+0.73$) |
| `ZB` | 464 (419) | $-5.15$ | $-8.81$ ($-3.49$) | $-9.76$ | $-0.093$ | 207 | $-5.14$ | $-8.82$ ($-1.44$) | $-9.71$ | $+3.23$ ($+0.24$) |
| `UB` | 461 (424) | $-6.44$ | $-9.77$ ($-2.94$) | $-10.62$ | $-0.080$ | 207 | $-14.43$ | $-17.85$ ($-1.94$) | $-18.76$ | $-0.17$ ($-0.01$) |

Gross continuation scales monotonically with contract duration in development (`ZT` $-0.71$ to `UB` $-6.44\text{ pbps}$, roughly $0.35\text{–}0.55\text{ bp}$ of yield across the curve) and concentrates at the long end in validation (`ZB` $-5.14$, `UB` $-14.43\text{ pbps}$). In restarted `seen` ($n=39$), `ZT`–`ZB` are noisily positive ($t \in [+0.24, +0.80]$) and `UB` is flat (`-0.17 pbps`).

### Breakdown by Release Kind, Era, Volatility Tercile, and Year (`ZN`)

- **By release kind (`by_kind`):** On `development`, **all 5 release types** lost money both gross and net: `empsit` ($n=106$, gross $-5.96$, net $-10.64$, $t=-2.10$), `ppi` ($n=106$, gross $-5.42$, net $-6.80$, $t=-2.53$), `eci` ($n=36$, gross $-2.13$, net $-3.64$), `cpi` ($n=109$, gross $-1.26$, net $-3.27$), `ximpim` ($n=108$, gross $-0.72$, net $-1.77$). On `validation`, `cpi` drove large continuation losses ($n=47$, gross $-13.56$, net $-17.24$), while `empsit` flipped noisily positive ($+2.07\text{ pbps}$ net, $t=+0.28$). On restarted `seen` ($n=39$), `cpi` ($n=8$, net $+19.16$, $t=+0.54$) and `empsit` ($n=9$, net $+13.85$, $t=+0.83$) account for the positive mean while `ppi` ($+0.05$) is flat and `ximpim` ($-0.77$) is negative.
- **By MDP era (`by_era`):** `MDP 2` ($< \text{2015-11-20}$, $n=257$): gross $-4.46$, net $-6.81\text{ pbps}$ ($t=-3.12$). `MDP 3 dev` ($n=208$): gross $-1.69$, net $-3.74\text{ pbps}$ ($t=-2.31$). `MDP 3 dev+val` ($n=415$): gross $-1.19$, net $-3.42\text{ pbps}$ ($t=-2.00$).
- **By trailing 20-day realized vol tercile (`by_vol_tercile`, dev cutpoints `35.62` and `40.53 pbps/day`):**
  - `development`: Low ($n=155$) net $-5.13$ ($t=-2.27$), Mid ($n=155$) net $-4.94$ ($t=-1.94$), High ($n=155$) net $-6.23$ ($t=-2.56$).
  - `validation`: Low ($n=61$) net $-0.45$ ($t=-0.17$), Mid ($n=32$) net $+0.08$ ($t=+0.02$), High ($n=114$) net $-5.40$ ($t=-1.05$).
  - `seen` (restarted, $n=39$): Low ($n=0$), Mid ($n=11$) net $+39.92$ ($t=+2.11$), High ($n=28$) net $-6.00$ ($t=-0.68$). Even inside `seen`, the 28 high-vol events continued!
- **By year (`by_year`):** Every single year from `2010` through `2020` was negative gross and negative net (`2010`: $-13.31$, `2011`: $-5.61$, `2012`: $-5.05$, `2013`: $-5.95$, `2014`: $-5.90$, `2015`: $-9.03$, `2016`: $-3.21$, `2017`: $-4.53$, `2018`: $-2.40$, `2019`: $-6.46$, `2020`: $-3.02$). Only `2021` ($+3.36$) and restarted `2026` ($n=39$, $+6.95$) were positive net; `2022` ($-11.47$) and `2023` ($-1.24$) were negative.

### Placebos and Delay Decay

![Cross-tenor P&L and ZN delay decay vs placebos](fig3_cross_root_and_placebos.png)

1. **Placebo 1 — Non-release weekdays at 08:30/08:31 (`ZN`):**
   - `development` ($n=1,891$): gross $+0.162\text{ pbps}$ (NW $t = +0.40$), IC $+0.012$, net $-1.877\text{ pbps}$ ($t = -4.63$).
   - `validation` ($n=806$): gross $-0.123\text{ pbps}$ ($t = -0.15$), IC $+0.032$, net $-2.157\text{ pbps}$.
   - `seen` (restarted, $n=241$): gross $-0.946\text{ pbps}$ ($t = -0.96$), IC $-0.027$, net $-3.097\text{ pbps}$.
   - **Weekday decomposition on `development`:** Quiet Monday mornings (`mean |r1| = 1.42 pbps`) show mild noise mean-reversion (gross $+0.57\text{ pbps}$, IC $+0.113$), whereas **Thursday**—when weekly Initial Jobless Claims (and frequent GDP prints) release at 08:30 ET—has `mean |r1| = 3.46 pbps` and flips to continuation (gross $-0.77\text{ pbps}$, IC $-0.081$).
2. **Placebo 2 — Release days at a random minute in `[09:30, 11:30)` (`ZN`):**
   - Across 50 deterministic Monte Carlo draws on `development`, average gross P&L is **$-0.001\text{ pbps}$** (average net $-1.38\text{ pbps}$, average IC $-0.002$, 5th–95th percentile $[-0.080, +0.072]$). Single seed-42 draw: dev gross $+0.39$, net $-1.02$ ($t=-2.17$); val gross $+0.32$, net $-1.21$; seen ($n=39$) gross $+2.07$, net $+0.37$.
3. **Placebo 3 — Sign flip and event shuffle (`ZN`, 1,000 permutations):**
   - Sign flip confirms exact mathematical symmetry: dev gross flips from $-3.221$ to $+3.221\text{ pbps}$ and IC from $-0.0975$ to $+0.0975$; net becomes $+1.008\text{ pbps}$ ($t = +0.74$) on dev, $-1.739\text{ pbps}$ ($t = -0.59$) on val, and $-13.400\text{ pbps}$ ($t = -1.44$) on restarted seen.
   - 1,000 event permutations confirm zero-centering: dev mean shuffled gross $-0.006 \pm 1.123\text{ pbps}$ (two-sided $p = 0.002$ for observed $-3.221$), shuffled IC $+0.001 \pm 0.046$ ($p = 0.034$). On validation ($p = 0.813$) and restarted seen ($p = 0.142$), observed gross is indistinguishable from noise.
4. **Delay decay (`ZN`, $\delta \in \{1, 2, 5, 10, 15, 30, 60, 120, 300\}\text{ s}$):**
   - On `development`, gross P&L rises smoothly toward zero from $-3.22\text{ pbps}$ ($1\text{ s}$) $\to -3.09$ ($5\text{ s}$) $\to -2.24$ ($15\text{ s}$) $\to -2.13$ ($60\text{ s}$) $\to -1.00$ ($300\text{ s}$), while net improves from $-5.43$ to $-3.21\text{ pbps}$.

### Multiple Testing (216 Pre-Registered + 17 Part-A Extra/Exploratory + 48 Part-B Continuation = 281 Total)

- **Pre-registered secondary family ($N = 216$: 6 roots $\times$ 3 horizons $\times$ 4 signal forms $\times$ 3 deltas):**
  - On `development`, **215 of 216 variants** had negative mean net P&L. Only **1 variant** was marginally positive: `TN, h = 5 m, delta = 60 s, threshold k = 1.0` ($n=177$, $n_{\text{tr}}=90$, net $+0.077\text{ pbps}$, per-trade $+0.152$, NW $t = +0.20$, Sharpe $+0.101$, IC $+0.148$). On `validation`, it fell to $-0.715\text{ pbps}$ net (per-trade $-1.321$, $t = -0.99$) and on restarted `seen` to $-0.289\text{ pbps}$ (per-trade $-0.704$, $t = -0.32$).
  - **Holm-Bonferroni (dev):** **0 of 216** variants survive at $\alpha = 0.05$ in the positive direction (`best Holm p = 1.000`). Conversely, **66 of 216** survive two-sided Holm at $\alpha = 0.05$ with *negative* sign.
  - **Deflated Sharpe Ratio (Bailey & López de Prado 2014, Pearson kurtosis):** For the best secondary variant (`TN, h=5m, d=60s, k=1.0`, per-event $\widehat{\text{SR}} = 0.0142$, skewness $+0.18$, raw kurtosis $8.11$, $T = 177$), cross-sectional SR std across the 216 trials is $0.0756$, giving $\widehat{\text{SR}}_0 = 0.2110$ and **$\text{DSR}(N=216) = 0.0045$** (and **$\text{DSR}(N=233) = 0.0033$** across all 233 Part-A variants).
- **Part-A exploratory diagnostics (11 variants, clearly labelled `EXPLORATORY`):**
  1. **Opposite-sign continuous continuation (`+z1`, $h=30\text{ m}$, $\delta=1\text{ s}$) across all 6 roots:** Under Round 2 costs, `ZT` is negative on all three windows ($-0.43$ dev / $-0.19$ val / $-4.42$ seen); `ZF` ($+0.92$ / $-1.08$), `ZN` ($+1.01$ / $-1.74$), and `TN` ($+0.71$ / $-0.28$) fail to hold net positive in validation; `ZB` ($+1.48$ / $+1.46$ / $-13.53$) and `UB` ($+3.11$ / $+11.00$ / $-9.78$) are noisy ($t \le 1.22$). Systematic continuation design is evaluated exclusively in Part B above.
  2. **Sub-minute 5-second reversal (`ZN`, `[08:30:00, 08:30:05)` $\to$ entry `08:30:06`):** Fading the first 5 seconds loses across **all three windows and all three horizons** (`to60s`: dev $-3.13$ [$t=-2.66$], val $-9.82$ [$t=-3.87$], seen $-13.10$ [$t=-2.36$]; `to5m`: dev $-3.90$, val $-10.89$, seen $-11.30$).
  3. **Pre-10s anchor (`ZN`, $P_-$ strictly before `08:29:50`):** Dev net $-4.81\text{ pbps}$ ($t = -3.41$), val $-3.02$ ($t = -0.99$), seen $+6.94$ — confirms pre-release price jitter does not alter rejection.
  4. **Within-kind trailing 12-event scaling (`ZN`):** Dev net $-4.41\text{ pbps}$ ($t = -4.17$), val $-0.54$ ($t = -0.21$), restarted seen ($n=34$) $+0.31\text{ pbps}$ ($t = +0.06$).

---

## (d) Data Problems Found (with Evidence)

1. **`TN` pre-Ultra-10Y contamination and `2014-10-03` vendor gap (now resolved via `quality.csv`):** The rebuilt extract's `quality.csv` now marks `2010-06-07..2016-01-11` on `TN` as `separate` (covering the 257 pre-Ultra sessions `TNG2`/`TNK2` through `2012-04-25`) and `2014-10-03` (payrolls Friday, marked `available` in `dataset_condition.parquet` yet 0 Databento records) as `exclude`. The remaining 2 `no_bars` event days are Good Friday CME closures (`2017-04-14`, `2020-04-10`). Note: the workspace `configs/data_quality.csv` line 3 still has unquoted commas inside its trailing `source` column (`(Codex, Gemini, Grok)`), whereas the rebuilt extract's `quality.csv` quotes that field; `load_quality_csv()` handles both defensively.
2. **`ZT` tick-size change metadata subtlety (`instruments.parquet`):** CME halved `ZT`'s outright tick from `1/128` to `1/256` on `2019-01-14` (first observed in 1s trade diffs on `2019-01-15`). Because `instruments.parquet` stores one row per contract carrying the contract's updated `min_price_increment`, `ZTH9` (which became front on `2018-12-03`) carries `0.00390625` from `2018-12-03` onward (5 release mornings between `2018-12-03` and `2019-01-11` are priced at `1/256` under Convention 4 rather than `1/128`). Impact on `ZT` development net is $< 0.02\text{ pbps}$.
3. **Zero trailing median scale ($\tilde\sigma_e = 0$) in `ZT` ZIRP regime:** On **24 `ZT` events** (`2011-12-15`..`2012-06-01`) and **8 `ZN` non-release weekdays**, more than half of the previous 24 moves were `0`, requiring the Convention 3 half-tick causal floor.
4. **Release-timestamp audit & correction of Round 1 `2015-03-06` note:** Direct audit of `empsit` and `cpi` mornings (`2010–2023`, `metadata.clock_alignment_audit`) finds **no systematic clock offset in either MDP 2 or MDP 3**: median first $\ge 3$-tick move is `+1.0 s` in both eras (`MDP 2` $n=129$, IQR `[0.0, 1.0] s`; `MDP 3` $n=191$, IQR `[1.0, 2.0] s`). On `2015-03-06`, `ZN` jumped `+13` ticks (`4,168` contracts) at `-2 s` (`13:29:58 UTC`) and the main sell-off began at `+62 s` (`3,155` contracts); our Round 1 phrasing that BLS "printed 1 minute late" was not established and is retracted.
5. **`bars_1m(root)` unsorted rows & phantom Sunday session:** `bars_1m("ZN")` is stored unsorted by timestamp and contains a 1-bar phantom session on Sunday `2018-08-05` (`21:59 UTC`) whose `NaN` variance must be dropped before rolling `rv20`.
6. **UTC-day `degraded` flag vs CME `session_date` boundary:** Four `ZN` event sessions (`2017-11-14`, `2019-01-16`, `2019-03-14`, `2020-07-02`) carry `degraded=True` on their overnight open while 08:30 ET itself is `available`; sensitivity exclusion changes dev net by $< 0.03\text{ pbps}$.
7. **Sparse `ZT` 1-second trades & BBO mid-vs-trade audit:** `ZT` had 7 event days with zero trades in `[08:30, 08:31)`, 1 with zero trades in `[08:29, 08:30)`, and 1 empty 5m trade window (`2013-01-31`, $\delta = 5\text{ s}$). On the 52 non-degraded `seen` release days with BBO-1S quotes on `ZN`, signed entry-price bias at `08:31:01` is negligible (`+0.019` ticks), trade-open vs BBO-mid difference is `-0.19 pbps`, and executable bid/ask return (`+1.05 pbps`) matches BBO mid minus 1 tick (`+2.37 - 1.32`).
8. **Dual-release day & `instrument_id` reuse:** `2026-02-10` (`eci+ximpim`) is the only multi-release morning among all 769 events; `instruments.parquet` reuses `instrument_id` across years/products, so tick joins must match on `(root, raw_symbol, instrument_id)` with `instrument_class == 'F'`.

---

## (e) What I Would Change in the Design and Why

1. **Retire post-release 1-minute reversal on 08:30 BLS events (`GK-112`):** The voice-era Fleming & Remolona (1999) overshoot does not appear in electronic CME Globex over 2010–2023—even on a 5-second clock.
2. **Test the clean continuation hypothesis (`GK-112C-Gemini`) once on the untouched holdout—and respect its kill list:** As specified in Round 2 Part B, shifting from reversal to continuation requires (i) filtering out small moves (`|\bar z| < 2.0`) whose drift cannot pay a 1-tick spread, (ii) holding for `30 min` rather than `1–5 min` when crossing the spread, (iii) averaging standardized shocks across the liquid curve (`ZF, ZN, ZB, UB`) to raise signal-to-noise ratio, and (iv) weighting by equal DV01 rather than arbitrary single-tenor bets.
3. **Prepare for an execution-conditioner landing shape if standalone continuation fails holdout:** Given the sharp post-2015 attenuation (`MDP 2` vs `MDP 3`), passive execution timing—avoiding crossing the spread against a $|\bar z| \ge 2.0$ BLS shock for 30 minutes, or skewing passive quotes in the shock direction during minutes 1–3 where gross drift is positive but smaller than 1 tick—is economically cleaner than paying 1 full tick aggressively.
4. **Upgrade future macro-event features beyond raw price jumps:** True Bloomberg/consensus survey surprises (and sub-component surprises such as core CPI shelter or payroll revisions) paired with pre-event options-implied move would cleanly separate genuine information shocks from mechanical repositioning.

---

## (f) Plain-Language Explanation (For the Website)

Every month, major US economic reports such as Employment (nonfarm payrolls) and Consumer Price Inflation (CPI) are released at exactly 8:30 a.m. Eastern Time, causing US Treasury futures prices to jump within seconds. The GK-112 study tested a classic market-microstructure idea: if market makers pull their quotes right at 8:30 a.m. and the first minute of trading pushes prices too far, betting on a bounce-back over the next 30 minutes should earn money as liquidity returns. To test this cleanly without peeking into the future, we measure the 10-year Treasury futures price just before 8:30 a.m. and again at 8:31 a.m., divide that first-minute move by the typical size of the previous 24 releases to keep risk consistent, wait one second for realistic execution latency, and take a trade in the opposite direction—selling after an initial rally or buying after an initial drop—holding for 30 minutes while deducting realistic bid-ask spread and exchange fees. Tested across 672 historical release mornings from 2010 through 2023, the bounce-back failed completely: prices tended to keep moving in the *same* direction as the first minute rather than reversing, losing money in every single year from 2010 to 2020 and across every Treasury maturity from 2-year to 30-year futures, so the reversal signal is rejected. In Round 2, we evaluated whether trading *with* that post-release drift works instead: short 1–5 minute trades are too small to beat the bid-ask spread, while a selective 30-minute continuation basket across 5-year through ultra-long Treasury futures on only the largest curve-wide shocks (`>= 2x` typical size) cleared costs modestly in 2010–2019 (`+0.47` price bps per release, `+1.70` bps per trade) and awaits a single clean out-of-sample test on untouched 2024–2025 data.
