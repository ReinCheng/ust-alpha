# Slow-Sleeve Idea Scout 3 (Antigravity / Gemini, 2026-12-07)

Scope: 15 **new** slow sleeves (holding period 1–20 trading days) in US Treasury futures (`ZT`, `Z3N`, `ZF`, `ZN`, `TN`, `ZB`, `UB`), SOFR/Eurodollar futures (`SR3`/`GE`), Fed funds futures (`ZQ`), and cash Treasuries (for the soon-arriving daily CUSIP closes). Options are inputs only; no G10 bonds, no OTC swaps traded, no client flow. Every entry/exit is anchored to the **15:00 New York close** using only strictly causal inputs (`available_at <= decision_time`).

Deduplication check: none of the 15 rules repeat `research/signals/registry.toml`, `batch_2026-12-07_b15_slow.md` (`SWSP-1`, `SOMA-1`, `ECON-1`, `TFF-1`, `OSKEW-1`), `batch_2026-12-07_b16_sleeves.md` (`M1`–`M18` plus appendix), `research/ideas/scout_grok_2026-12-07/SCOUT.md`, or `research/ideas/gap_scan_2026-12-07/GAP_SCAN.md`.

**Data readiness split:** 11 sleeves are testable immediately on the 2010–2022 local dataset; 4 sleeves (`#1 BASIS-1`, `#4 NOTEBND-1`, `#6 NOISE-1`, `#14 OTRCYC-1`) unlock as soon as the daily cash Treasury CUSIP closes arrive.

**Evidence caveat (`read_level: "snippet"`):** In this headless run only `search_web` was available (no full-page URL/PDF fetcher). All reported numbers, samples, and quotes come strictly from search-tool summaries/snippets returned in this run; full journal tables and costed futures backtests were not opened and are flagged as unverified where missing.

---

## Ranked Summary

| Rank | ID | Family | Instrument(s) | Hold | Data status | Prior / Post-2018 evidence | Est. corr vs EOM / FOMC / NFP-CPI |
|---:|---|---|---|---|---|---|---|
| 1 | `BASIS-1` | Cash-futures basis | Cash CTD vs `ZF`/`ZN` | 15d | Cash CUSIPs soon | High (RFS 2020, JME 2025, FEDS 2024/2026) | ~0.00 / ~0.00 / ~0.00 |
| 2 | `QETURN-1` | G-SIB turn in STIR | `SR3`/`GE` calendar spread | 10d | Ready now | High (FEDS 2025, JPEM 2025, BCBS 2024, JFE 2021) | ~0.08 / ~0.00 / ~0.00 |
| 3 | `REPOSUP-1` | Net supply & dealer repo | `SR3`/`GE` whites or `ZQ` | 10d | Ready now | High (FEDS 2025/2026, JF 2024, Sintra 2023) | ~0.05 / ~0.05 / ~0.05 |
| 4 | `NOTEBND-1` | Seasoned bond vs note RV | Cash bond vs cash note | 20d | Cash CUSIPs soon | Med-High (RFS 2018, NY Fed SR 1070 2023) | ~0.00 / ~0.00 / ~0.00 |
| 5 | `BSWSP-1` | 30y swap spread & pensions | `UB` vs `ZN` (10s30s) | 10–15d | Ready now | Med-High (JF 2019, JFE 2023, JFE 2024) | ~0.05 / ~0.05 / ~0.05 |
| 6 | `NOISE-1` | Cash spline RMSE / rich-cheap | Cash CUSIPs (or `ZB`/`ZT`) | 10d | Cash CUSIPs soon | Med-High (JF 2013, NY Fed SR 1070 2023) | ~0.00 / ~0.00 / ~0.00 |
| 7 | `BSNEWS-1` | Pre-FOMC Fed-response STIR | `SR3`/`GE` whites or `ZQ` | 3d | Ready now | Medium (AER 2023, NBER Macro 2023, JFE 2022) | ~0.05 / ~0.20 / ~0.05 |
| 8 | `PENLIQ-1` | Pension margin-call selloff | `UB` (or `UB`/`ZF` steepener) | 5d | Ready now | Medium (RFS 2025/2026) | ~0.05 / ~0.05 / ~0.05 |
| 9 | `YIVMAC-1` | Treasury option YIV surge | `ZT`/`ZN` (2s10s) or `ZF` | 15d | Ready now | Medium (JFE 2021) | ~0.05 / ~0.05 / ~0.05 |
| 10 | `EVRP-1` | Equity VRP -> long bonds | `ZB` (or `ZB`/`ZT`) | 20d | Ready now | Low-Med (SSRN/SED 2017; pre-2018 sample) | ~0.08 / ~0.05 / ~0.05 |
| 11 | `SBREG-1` | Correlation-switched ES->ZN | `ZN` | 10d | Ready now | Low-Med (JPM 2023, JFE 2021, JPE 2020) | ~0.08 / ~0.08 / ~0.08 |
| 12 | `CTACRD-1` | CTA trend-crowding fade | `ZN` | 10d | Ready now | Low-Med (FAJ 2019) | ~0.05 / ~0.05 / ~0.05 |
| 13 | `FXHEDG-1` | USD/FX-hedge cost squeeze | `ZN` (or `ZT`/`ZN`) | 15d | Ready now | Low-Med (RFS 2025, JF 2021; JIE 2026 caveat) | ~0.05 / ~0.05 / ~0.05 |
| 14 | `OTRCYC-1` | OTR vs 1st-OFR auction cycle | Cash OTR vs 1st-OFR | 5–10d | Cash CUSIPs soon | Low-Med (JFE 2009, JFE 2023) | ~0.00 / ~0.00 / ~0.00 |
| 15 | `TIPSBE-1` | TIPS liquidity dislocation | `ZF` (or `ZF`/`ZN`) | 10d | Ready now | Low-Med (RF 2021, SSRN 2017) | ~0.05 / ~0.05 / ~0.05 |

---

## Detailed Sleeve Specifications

### 1. `BASIS-1` — Cash-Futures Net-Basis & Implied-Repo Convergence *(unlocks with cash CUSIP closes)*

- **One-line rule:** Every Friday at 15:00 NY (excluding the last 10 sessions before first notice), if the 5y (`ZF`) or 10y (`ZN`) CTD implied-repo-minus-GC-repo spread is in its trailing 252-session top decile and CFTC TFF leveraged-fund short share of OI is below its trailing 52-week 90th percentile, enter DV01-neutral long cash CTD / short conversion-factor-matched `ZF` or `ZN` at the 15:00 NY close, hold 15 sessions, and exit at 15:00 NY (or early if the spread falls below its 252-session median).
- **Mechanism:** Real-money asset managers prefer levered duration in futures, bidding futures rich to cash CTDs; dealers and relative-value funds earn a "balance-sheet rental" fee for warehousing cash Treasuries via repo, which widens when balance sheets tighten and compresses as funding normalizes. Gating out extreme leveraged-fund crowding reduces March-2020-style margin-spiral unwinds.
- **Data columns needed:** Daily cash Treasury CUSIP closes (arriving soon: price, coupon, maturity, CTD identification), `ZF`/`ZN` 15:00 marks, NY Fed / OFR repo rates, `CFTC TFF` leveraged-fund positions, `MSPD` / auction security descriptors.
- **Sources (`read_level: "snippet"`):**
  - Fleckenstein & Longstaff (2020, *Review of Financial Studies*), `https://doi.org/10.1093/rfs/hhaa033` — measures 5y cash-futures implied funding vs repo; quote: `"The average funding basis is 58.70 basis points"` (spiking above 200 bp in stress; exact sample dates and t-stat table not opened).
  - Barth & Kahn (2025, *Journal of Monetary Economics* / OFR WP 21-01), `https://doi.org/10.1016/j.jmoneco.2025.103823` and `https://www.financialresearch.gov/working-papers/files/OFRwp-21-01-hedge-funds-and-the-treasury-cash-futures-disconnect.pdf` — documents ~10 bp cash-futures pricing disconnect in pre-2020 sample; full Sharpe/t-stat table not opened.
  - Glicoes, Iorio, Monin & Petrasek (2024, FEDS Note), `https://www.federalreserve.gov/econres/notes/feds-notes/quantifying-treasury-cash-futures-basis-trades-20240308.html` — Form PF + TRACE basis-trade quantification.
  - Monin (2026, FEDS Note), `https://www.federalreserve.gov/econres/notes/feds-notes/decomposing-hedge-funds-u-s-treasury-exposures-20260622.html` (`https://doi.org/10.17016/2380-7172.4082`) — 2023–Sep 2025 sample; quote: `"grown to approximately $830 billion as of September 2025"` (35% of hedge-fund long Treasury exposure; no trading-rule Sharpe).
- **Difference from tested signals:** `ROLL-2` tested futures-vs-futures calendar rolls; `GAP_SCAN` and `b16` appendix left cash-futures CTD basis for batch 17.
- **Honest correlation guess:** `|r| < 0.05` with `EOM-1`, `FOMC-1`, and payroll/CPI sleeves (strictly duration-neutral cash-vs-futures spread).

---

### 2. `QETURN-1` — G-SIB Quarter-End & Year-End Funding-Turn Reversal in SOFR/Eurodollar Calendar Spreads

- **One-line rule:** At 15:00 NY ten sessions before each quarter-end (strongest in Q4), if the prior quarter-end `SOFR - RRP` (or `OFR_GC - EFFR` pre-2018) exceeded +5 bp or primary-dealer net Treasury inventory exceeds its 52-week median, short the front quarterly `SR3`/`GE` contract spanning the turn vs long the next quarterly contract (DV01-neutral) for 10 sessions to the 15:00 NY close on Q-end+1; then reverse (long front / short next) for 10 sessions to Q-end+11 if the front contract cheapened by >= 5 bp over the pre-turn leg.
- **Mechanism:** Basel III G-SIB scoring (heaviest at year-end) and leverage ratios force global banks to shrink repo intermediation on quarter-end snapshots, causing predictable spikes in overnight secured funding (`SOFR` over `RRP`/IORB) that cheapen the STIR contract spanning the turn and snap back once the reporting date passes.
- **Data columns needed:** `SR3`/`GE` strip 15:00 marks, `SOFR`, `EFFR`, `RRP`, NY Fed / OFR repo rates, `NY Fed primary dealer positions`.
- **Sources (`read_level: "snippet"`):**
  - Bostrom, Bowman, Rose & Xia (2025, FEDS Note), `https://www.federalreserve.gov/econres/notes/feds-notes/what-happens-on-quarter-ends-in-the-repo-market-20250606.html` — post-Mar 2023 sample; quote: `"SOFR rose 7 basis points above the ON RRP rate"` in Mar 2023 and up to 25 bp in Sep/Dec 2024 (spot-rate evidence, no futures Sharpe).
  - Correa, Du & Liao (2025, *JPE Macroeconomics*), `https://doi.org/10.1086/738383` — supervisory daily sample Dec 2015–Aug 2019 (extended mid-2020); documents 10–25 bp intermediation spreads outside quarter-ends and sharp quarter-end/year-end spikes.
  - BCBS Working Paper No. 42 (March 2024), `https://www.bis.org/publ/bcbswp42.htm` — causal QIS evidence of G-SIB window-dressing around year-end.
  - Klingler & Syrstad (2021, *JFE*), `https://doi.org/10.1016/j.jfineco.2021.04.017` — documents multi-bp quarter-end secured-rate swings during the LIBOR-to-SOFR shift.
- **Difference from tested signals:** `STIR-1` tested `SR1 - ZQ` outright funding insurance into month-end/tax dates (killed by 0.83–1.12 bp two-leg cost); `M13`/`M14` tested weekly pack carry and red-green slope MR. Here the signal targets the quarterly `SR3`/`GE` calendar spread across G-SIB reporting dates gated by funding tightness.
- **Honest correlation guess:** `r ~ 0.05–0.10` with `EOM-1` (shares 4 quarter-end weeks per year, though front-end STIR spread has minimal duration beta), `|r| < 0.05` with `FOMC-1` and payroll/CPI.

---

### 3. `REPOSUP-1` — Net Treasury Issuance & Dealer-Absorption Funding Pressure in Front-End STIR (`SR3`/`ZQ`)

- **One-line rule:** Every Monday at 15:00 NY, when scheduled 10-session net marketable Treasury issuance (bills + coupons settling minus maturing) plus the 4-week change in primary-dealer net Treasury holdings sits in its trailing 104-week top quintile AND `ON RRP` is below its trailing 104-week median (or `SOFR - EFFR > 0`), short the `SR3`/`GE` white pack (or 2nd+3rd `ZQ` strip) at 15:00 NY for 10 sessions; mirror (long) in the bottom quintile (net paydowns).
- **Mechanism:** Under QT and thinner reserve/RRP cushions, primary dealers must finance net Treasury issuance in repo; heavier bill/coupon supply and dealer inventory absorption lift repo and short-term funding rates relative to administered policy rates.
- **Data columns needed:** `auction results` (bill & coupon settlement schedules and sizes), `MSPD`, `SOMA`, `NY Fed primary dealer positions`, `EFFR`, `SOFR`, `RRP`, `SR3`/`GE` strip and `ZQ` strip 15:00 marks.
- **Sources (`read_level: "snippet"`):**
  - Anbil, Anderson, Cordes & Ruprecht (2026, FEDS Note), `https://www.federalreserve.gov/econres/notes/feds-notes/repo-markets-and-the-feds-balance-sheet-implications-for-monetary-policy-implementation-20260826.html` — reports $100bn net coupon/bill issuance lifts repo by 3.9 / 1.3 bp and $100bn dealer holdings by ~6 bp; quote: `"increases in repo rates of 3.9 and 1.3 basis points, respectively"` (t-stats/Sharpe not in snippet).
  - Cordes & Infante (2025, FEDS Note), `https://www.federalreserve.gov/econres/notes/feds-notes/repo-rate-sensitivity-to-treasury-issuance-and-quantitative-tightening-20250212.htm` — daily sample spanning 2017–2019 QT through current QT; quote: `"making rates more sensitive to changes in Treasury supply"`.
  - Lopez-Salido & Vissing-Jorgensen (2023, ECB Sintra), `https://www.ecb.europa.eu/pub/conferences/shared/pdf/sintra/2023/Papers/Lopez-Salido_Vissing-Jorgensen.pdf` — `R^2 ≈ 0.97` reserve-demand fit; quote: `"a 10% reduction in reserve supply increases the EFFR-IOR spread"` (~0.8 bp).
  - d'Avernas & Vandeweyer (2024, *Journal of Finance*), `https://doi.org/10.1111/jofi.13376` — post-GFC segmented money-market model of T-bill supply shortages and short-term spreads.
- **Difference from tested signals:** `M4 TAXDAY-1` used only 4 fixed corporate tax dates on `ZT`; `SUP-1` used monthly ex-SOMA duration/GDP; `INV-1` used post-settlement coupon allotments on `ZN`. This sleeve uses actual net bill+coupon settlement cash drains and dealer holdings gated by RRP/funding tightness on STIR.
- **Honest correlation guess:** `|r| < 0.08` with `EOM-1`, `FOMC-1`, and payroll/CPI (driven by weekly Treasury settlement schedules and reserve regimes).

---

### 4. `NOTEBND-1` — Matched-Maturity Seasoned Bond vs Younger Note Liquidity Convergence *(unlocks with cash CUSIP closes)*

- **One-line rule:** Daily at 15:00 NY, pair seasoned cash Treasury bonds (original 30y, remaining maturity 5–10y) with maturity-matched younger Treasury notes (original 10y, maturity gap <= 90 days); when the cross-sectional mean yield spread `y_bond - y_note` exceeds its trailing 252-session 85th percentile AND the 5-session `VIX` change turns negative, go DV01-neutral long the cheapest quintile of seasoned bonds / short their matched notes at 15:00 NY and hold 20 sessions (or exit early if the mean spread falls below its 252-session median).
- **Mechanism:** In liquidity crunches, buy-and-hold and dealer demand concentrates in younger notes while funding/repo frictions prevent arbitrageurs from closing the discount on older seasoned bonds with nearly identical cash flows; once volatility peaks, the liquidity wedge mean-reverts.
- **Data columns needed:** Daily cash Treasury CUSIP closes (arriving soon: price, yield, coupon, original term, maturity), `MSPD`, `VIX`, `NY Fed primary dealer positions`.
- **Sources (`read_level: "snippet"`):**
  - Musto, Nini & Schwarz (2018, *Review of Financial Studies*), `https://doi.org/10.1093/rfs/hhy022` — documents matched off-the-run 30y-origin bonds vs 10y-origin notes reaching an 80 bp yield gap (>5% price difference) in 2008 against typical 2–3 bp off-the-run bid-ask spreads (post-2018 spread level and trading-rule Sharpe not opened).
  - Duffie, Fleming, Keane, Nelson, Shachar & Van Tassel (2023, NY Fed Staff Report 1070), `https://www.newyorkfed.org/research/staff_reports/sr1070.html` — shows post-2018 dealer capacity utilization drives non-linear off-the-run pricing dispersion in stress (e.g., March 2020).
- **Difference from tested signals:** Cash CUSIP RV was explicitly blocked in `GAP_SCAN` and `b16` until daily cash closes arrive.
- **Honest correlation guess:** `|r| < 0.05` with `EOM-1`, `FOMC-1`, and payroll/CPI (maturity- and duration-matched cash pair).

---

### 5. `BSWSP-1` — Long-End (30y) Swap-Spread & Pension-Underfunding Pressure into 10s30s (`UB` vs `ZN`)

- **One-line rule:** Every Friday at 15:00 NY, if the 30y swap spread sits in its trailing 252-session bottom 15% AND `ES` fell > 3% over the prior 20 sessions (widening pension duration deficits that push dealers long 30y cash via receive-fixed swaps), enter a DV01-neutral 10s30s steepener (short `UB`, long `ZN`) at 15:00 NY for 10 sessions; if the 30y swap spread is in its bottom decile and rebounds by > +2 bp over 5 sessions (dealer inventory clearing), enter a 10s30s flattener (long `UB`, short `ZN`) for 15 sessions.
- **Mechanism:** Underfunded defined-benefit pension plans hedge long-duration liabilities by receiving fixed on 30y swaps (`Klingler & Sundaresan 2019 JF`), forcing balance-sheet-constrained dealers to buy cash 30y Treasuries (`Hanson, Malkhozov & Venter 2024 JFE`; `Du, Hébert & Li 2023 JFE`), temporarily cheapening the 30y sector relative to 10y until dealer balance sheets clear.
- **Data columns needed:** `swap spreads (2y-30y, 15:00 mark)` (30y and 10y), `ES` daily closes, `Fed GSW zero curve`, `NY Fed primary dealer positions`, `ZN` and `UB` 15:00 marks.
- **Sources (`read_level: "snippet"`):**
  - Klingler & Sundaresan (2019, *Journal of Finance*), `https://doi.org/10.1111/jofi.12750` — 30y swap spreads near −40 bp; underfunded pension ratio regression coeff 1.32, `t = 3.46` when underfunded vs coeff 0.55, `t = 0.78` when funded (exact sample years not in snippet).
  - Hanson, Malkhozov & Venter (2024, *JFE*), `https://doi.org/10.1016/j.jfineco.2024.103814` (`https://dash.harvard.edu/handle/1/42718589`) — monthly sample 2009m1–2020m6; links dealer inventory and demand-supply imbalance risk to negative 30y swap spreads (−25 bp avg vs +45 bp in 2001–2008).
  - Du, Hébert & Li (2023, *JFE*), `https://doi.org/10.1016/j.jfineco.2023.103722` (`https://doi.org/10.3386/w30222`) — links intermediary balance-sheet regimes to negative long-end swap spreads and Treasury convenience yields.
- **Difference from tested signals:** `SWSP-1` (b15 L1) tested only the **5-year** swap spread (`ZF` vs GE/SR3 strip); `FRINV-1` (b16 M8) used weekly FR 2004 bucket positions without swap spreads or equity-driven pension funding stress.
- **Honest correlation guess:** `|r| < 0.08` with `EOM-1`, `FOMC-1`, and payroll/CPI (DV01-neutral 10s30s curve trade).

---

### 6. `NOISE-1` — Cash Yield-Curve Fitting-Error ("Noise") Cross-Sectional RV *(unlocks with cash CUSIP closes)*

- **One-line rule:** Every 5th trading day at 15:00 NY, fit a smooth Svensson zero curve to off-the-run cash notes/bonds (1–10y remaining maturity, excluding issues within 10 sessions of auction/reopening), compute each CUSIP's yield residual `e_i = y_i - y_hat_i` and cross-sectional RMSE (`Noise_t`), and when `Noise_t` exceeds its trailing 252-session median, go DV01-neutral long the cheapest decile (`e_i > +1.5 sd`) and short the richest decile (`e_i < -1.5 sd`) at 15:00 NY for 10 sessions (futures fallback if cash shorting is costly: when `Noise_t` spikes > +2 sd and then falls for 2 straight sessions, long `ZB` / short `ZT` for 10 sessions).
- **Mechanism:** Scarcity of intermediary arbitrage capital allows individual cash Treasuries to drift away from the smooth discount curve (`Hu, Pan & Wang 2013 JF`; `Duffie et al. 2023 NY Fed SR 1070`); as dealer capacity normalizes, idiosyncratic bond-level spline residuals converge back toward zero.
- **Data columns needed:** Daily cash Treasury CUSIP closes (arriving soon), `Fed GSW zero curve`, `auction results`, `NY Fed primary dealer positions`, `ZT`/`ZB` 15:00 marks.
- **Sources (`read_level: "snippet"`):**
  - Hu, Pan & Wang (2013, *Journal of Finance*), `https://doi.org/10.1111/jofi.12083` (`https://www.nber.org/papers/w16468.pdf`) — introduces daily Treasury yield-curve RMSE ("noise") as a market-wide arbitrage-capital illiquidity measure (exact Treasury trading-rule Sharpe not reported in snippet).
  - Duffie, Fleming, Keane, Nelson, Shachar & Van Tassel (2023, NY Fed Staff Report 1070), `https://www.newyorkfed.org/research/staff_reports/sr1070.html` — uses Hu-Pan-Wang yield-curve noise in post-2018 dealer-capacity stress analysis.
- **Difference from tested signals:** Untested cash-CUSIP spline RV (blocked prior to daily CUSIP closes).
- **Honest correlation guess:** `|r| < 0.05` with `EOM-1`, `FOMC-1`, and payroll/CPI for the duration-neutral cash-spline leg (`~0.05–0.12` for the `ZB`/`ZT` futures fallback).

---

### 7. `BSNEWS-1` — Pre-FOMC "Fed Response to News" Directional Timing in Front-End STIR (`SR3`/`ZQ`)

- **One-line rule:** At 15:00 NY two sessions before each scheduled FOMC statement (`T-2`), compute an equal-weighted trailing z-score `N_t` of public inter-meeting macro/financial news strictly available by `T-2` (63-session `ES` log return, 63-session `CL`+`HG` return, 63-session change in 10y–3m GSW slope, and latest released 3-month `payrolls` change vs 12-month norm); if `N_t >= +0.75`, short the `SR3`/`GE` white pack (or front-plus-next `ZQ`) at 15:00 NY on `T-2` and exit at 15:00 NY on `T` (3 sessions); mirror (long) if `N_t <= -0.75`.
- **Mechanism:** Private-sector traders systematically underestimate the strength of the FOMC's reaction function to public economic news arriving between meetings ("Fed response to news", `Bauer & Swanson 2023 AER`), creating predictable hawkish/dovish surprises in front-end rate futures (`Schmeling, Schrimpf & Steffensen 2022 JFE`; `Cieslak 2018 RFS`).
- **Data columns needed:** `ES`, `CL`, `HG`, `Fed GSW zero curve`, `payrolls` (with release timestamps), `SR3`/`GE` strip and `ZQ` strip 15:00 marks, FOMC calendar.
- **Sources (`read_level: "snippet"`):**
  - Bauer & Swanson (2023, *AER*), `https://doi.org/10.1257/aer.20201220` (`https://www.aeaweb.org/articles?id=10.1257/aer.20201220`) and Bauer & Swanson (2023, *NBER Macroeconomics Annual*), `https://doi.org/10.1086/723574` — full sample Jan 1990–Jun 2019 (`N = 217`), pre-meeting public news predicts Fed funds / Eurodollar surprises; quotes: `"with Bauer and Swanson (2021) reporting R^2 of 10–40 percent"` and `"All of the Treasury yields and stock prices respond very strongly"` (`t >= 6`; no post-2019 costed trading Sharpe in snippet).
  - Schmeling, Schrimpf & Steffensen (2022, *JFE*), `https://doi.org/10.1016/j.jfineco.2022.09.005` — multi-decade US Fed funds/OIS sample through ~2020/2021; `R^2 = 0.19` at 12m; quote: `"Excess returns are primarily driven by expectation errors, whereas term premia are negligible."`
  - Cieslak (2018, *RFS*), `https://doi.org/10.1093/rfs/hhy051` — 80% of 1y short-rate forecast-error variance from real-rate path errors; quote: `"errors about the path of the real rate"`.
- **Difference from tested signals:** `FOMC-1` is unconditionally long 10y `ZN`; `PFD-1` is post-FOMC; `ZQ-1` is 6m buy-and-hold; `INTRA-2` is post-release 15–30m `ZN`. This sleeve is two-sided directional on front-end STIR into the statement. *(Holdout note: because `FOMC-1` already spent 2023–2026 FOMC dates, treat 2023–2026 cautiously or reserve a forward window.)*
- **Honest correlation guess:** `|r| < 0.05` vs `EOM-1` and payroll/CPI; `|r| ~ 0.15–0.25` vs `FOMC-1` (shared FOMC dates, but two-sided long/short on front-end STIR vs always-long 10y `ZN`).

---

### 8. `PENLIQ-1` — Asymmetric Rate-Surge Pension Margin-Call Continuation in Long Bonds (`UB`)

- **One-line rule:** Daily at 15:00 NY, when the 10-session rise in the 30-year GSW zero yield (`dy30_10d`) exceeds both +25 bp and its trailing 252-session 95th percentile AND `ZN option IV` (or `VIX`) is above its 63-session median, short `UB` (or DV01-neutral 5s30s steepener: short `UB`, long `ZF`) at the 15:00 NY close and hold 5 sessions (exiting early if 5-session `dy30` drops below −15 bp); never take the long mirror.
- **Mechanism:** Defined-benefit pension funds and LDI hedgers receive fixed on long-dated swaps; sudden rate spikes trigger large variation-margin calls (averaging ~3% and up to 15% of assets) that force procyclical sales of liquid long-end government bonds over subsequent days (`Jansen, Klingler, Ranaldo & Duijm 2025/2026 RFS`).
- **Data columns needed:** `Fed GSW zero curve` (30y yield), `UB` and `ZF` 15:00 marks, `ZN option implied vol`, `VIX`.
- **Sources (`read_level: "snippet"`):**
  - Jansen, Klingler, Ranaldo & Duijm (2025/2026, *Review of Financial Studies*), `https://doi.org/10.1093/rfs/hhag068` — Dutch pension regulatory sample 2012–2022; margin calls reach up to 15% of assets, and procyclical bond sales contributed 10.4 bp (~12%) of the Aug 2022 87 bp yield surge and 4.5 bp (10%) during COVID stress (no US futures backtest/Sharpe in paper; mechanism transfers to US long-end LDI/global spillover).
- **Difference from tested signals:** `M16 CONVX-1` only tested **falling-yield lows** (mortgage refinancing buying `ZN`); `TREND-1` tested continuous symmetric EWMA on `ZN`. This sleeve is an asymmetric short-only long-end liquidation sleeve.
- **Honest correlation guess:** `|r| < 0.08` with `EOM-1`, `FOMC-1`, and payroll/CPI (rare stress-triggered short-only long-end rule).

---

### 9. `YIVMAC-1` — Treasury Yield Implied Volatility (`OZN`/`OZF` YIV) Shock into 2s10s Steepener

- **One-line rule:** Every Friday at 15:00 NY (using Thursday settled option marks), compute the 20-session change in 1-month ATM yield-implied volatility of `ZN` (or `ZF`) options, z-scored over the trailing 52 weeks (`z_dYIV`); when `z_dYIV >= +1.5`, enter a DV01-neutral 2s10s steepener (long `ZT`, short `ZN`) at 15:00 NY for 15 sessions; mirror (flattener) when `z_dYIV <= -1.5`.
- **Mechanism:** Rising Treasury yield implied volatility predicts lower future real GDP, consumption, and employment growth via a bank-credit contraction channel (`Cremers, Fleckenstein & Gandhi 2021 JFE`), pricing in slower growth and subsequent front-end policy easing that steepens 2s10s.
- **Data columns needed:** `ZN option implied vol` / `option chain` (ATM 1m IV converted to yield vol), `ZT` and `ZN` 15:00 marks.
- **Sources (`read_level: "snippet"`):**
  - Cremers, Fleckenstein & Gandhi (2021, *JFE*), `https://ssrn.com/abstract=3006473` (DOI `10.1016/j.jfineco.2020.12.009`) — 1988–2016 sample of 5y Treasury option ATM IV; explains 15% of GDP growth, 32% of IP, 34% of consumption, and ~45% of employment growth over 1 year (`|t|` from 2.95 to 6.8 across specifications); quote: `"predicts both the growth rate and volatility of gross domestic product"` (no short-horizon futures curve Sharpe in snippet).
- **Difference from tested signals:** `VOL-1` and `OSKEW-1` used *25-delta skew*; `M17 VRPZN-1` used *IV minus RV* outright on `ZN`; `M18 PCR-1` used put/call OI. None tested *changes in ATM yield IV* into the 2s10s curve.
- **Honest correlation guess:** `|r| < 0.08` with `EOM-1`, `FOMC-1`, and payroll/CPI (weekly DV01-neutral curve signal).

---

### 10. `EVRP-1` — Equity Variance Risk Premium (`VIX^2 - RV_ES^2`) Predicting Long-End Treasury Returns

- **One-line rule:** Every Friday at 15:00 NY (using Thursday close `VIX` and `ES`), compute `EVRP = (VIX/100)^2 - RV21_ES^2` (annualized 21-session realized variance of `ES` daily log returns), z-scored over the trailing 156 weeks (`z_EVRP`); when `z_EVRP >= +1.0`, go long `ZB` (secondary: DV01-neutral `ZB`/`ZT` flattener) at 15:00 NY for 20 sessions; mirror (short `ZB`) when `z_EVRP <= -1.0`.
- **Mechanism:** The equity variance risk premium measures aggregate macro-uncertainty risk aversion priced across both stocks and long-duration Treasuries; when insurance against equity variance is rich relative to realized variance, subsequent long-bond excess returns rise as risk premia normalize (`Mueller, Sabtchevsky, Vedolin & Whelan`).
- **Data columns needed:** `VIX` daily closes, `ES` daily closes, `ZB` and `ZT` 15:00 marks.
- **Sources (`read_level: "snippet"`):**
  - Mueller, Sabtchevsky, Vedolin & Whelan (SSRN / SED 2017), `https://dx.doi.org/10.2139/ssrn.2373423` and `https://economicdynamics.org/meetpapers/2017/paper_1161.pdf` — Jul 1990–Dec 2014 monthly sample; long-maturity bond excess returns predicted by EVRP and TVRP with `|t|` up to 4.11–4.36 across specifications (`t = -2.19` for 30y TVRP on annual returns). *(Honest caveat: primary sample ends 2014, so 2015–2022 is an out-of-sample test; no costed futures Sharpe in snippet.)*
- **Difference from tested signals:** `M12 VIXREV-1` tested raw 5d VIX jumps (>40% and >20 -> short ZN); `M17 VRPZN-1` tested ZN's own IV minus RV. This tests *equity* VRP predicting *30y* `ZB`.
- **Honest correlation guess:** `|r| < 0.10` with `EOM-1`, `FOMC-1`, and payroll/CPI (20-day weekly cross-asset risk-premium signal).

---

### 11. `SBREG-1` — Stock-Bond Correlation Regime-Switched Equity-to-Bond Lead (`ES` -> `ZN`)

- **One-line rule:** Every Friday at 15:00 NY, compute trailing 63-session daily correlation `rho_SB = corr(r_ES, r_ZN)` and 10-session `ES` return z-score `z_ES10` (vs 252-session sd); when `|z_ES10| >= 1.0` and `rho_SB > +0.20` (inflation-shock regime), hold `ZN` in `sign(z_ES10)` at 15:00 NY for 10 sessions; when `|z_ES10| >= 1.0` and `rho_SB < -0.20` (growth-shock regime), hold `ZN` in `-sign(z_ES10)` for 10 sessions; stay flat when `|rho_SB| <= 0.20`.
- **Mechanism:** Macro regimes flip the stock-bond beta between negative (growth/demand shocks) and positive (inflation/policy shocks) (`Campbell, Pflueger & Viceira 2020 JPE`; `Cieslak & Pang 2021 JFE`; `Brixton et al. 2023 JPM`). Fixed-sign equity-to-bond rules cancel out across regime shifts; switching the sign using realized stock-bond correlation aligns slow cross-asset transmission with the dominant macro shock.
- **Data columns needed:** `ES` daily closes, `ZN` 15:00 marks (optional regime confirmation: `TIPS breakevens` volatility).
- **Sources (`read_level: "snippet"`):**
  - Brixton, Brooks, Hecht, Ilmanen, Maloney & McQuinn (2023, *Journal of Portfolio Management*), `https://doi.org/10.3905/jpm.2023.1.459` — analyzes macroeconomic drivers and portfolio implications of stock-bond correlation sign flips (exact trading-rule Sharpe not opened).
  - Cieslak & Pang (2021, *JFE*), `https://doi.org/10.1016/j.jfineco.2021.06.008` — identifies growth, monetary, and risk-premium common shocks driving stock-bond comovement (exact subsample t-stats in Internet Appendix not opened).
  - Campbell, Pflueger & Viceira (2020, *Journal of Political Economy*), `https://doi.org/10.1086/709768` — models inflation-cyclicality shifts flipping Treasury betas.
- **Difference from tested signals:** `XMOM-1` assumed a fixed negative equity-bond sign at 12m on `ZF`; `REB-1` tested 1-day fixed-sign 60/40 rebalancing; `XA-1` was 5–30m intraday. None switched the cross-asset lead sign by realized stock-bond correlation regime.
- **Honest correlation guess:** `|r| < 0.10` with `EOM-1`, `FOMC-1`, and payroll/CPI (weekly two-sided regime-switched signal).

---

### 12. `CTACRD-1` — CTA Trend-Crowding Exhaustion Reversal in `ZN`

- **One-line rule:** At 15:00 NY on Mondays (using Friday 15:30 NY CFTC `legacy COT` plus Friday 15:00 NY `ZN` marks), compute synthetic CTA agreement `S_CTA = sign(r_21d) + sign(r_63d) + sign(r_126d)` in `ZN` and the 156-week z-score of `legacy COT` non-commercial net position as % of OI (`z_COT`); when `S_CTA = +3`, `z_COT >= +1.5`, and 10-session `ZN` realized vol exceeds its 63-session median, short `ZN` at Monday 15:00 NY for 10 sessions; mirror (long `ZN`) when `S_CTA = -3`, `z_COT <= -1.5`, and vol exceeds median.
- **Mechanism:** Divergent strategies like CTA trend-following lack a fundamental anchor (`Baltas 2019 FAJ`); when multi-horizon trend models and speculative futures positioning are simultaneously maxed out and volatility expands, vol-targeted trend funds mechanically cut risk together, producing sharp multi-day mean-reversion.
- **Data columns needed:** `ZN` 15:00 marks, `CFTC legacy COT` (and `CFTC TFF` for robustness check against basis-trade shorts).
- **Sources (`read_level: "snippet"`):**
  - Baltas (2019, *Financial Analysts Journal*), `https://doi.org/10.1080/0015198X.2019.1600955` and `https://papers.ssrn.com/sol3/papers.cfm?abstract_id=3360350` — shows divergent trend/momentum strategies suffer adverse post-crowding corrections using Lou-Polk co-movement metrics (exact bond-only t-stat/Sharpe not opened in snippet).
- **Difference from tested signals:** `TREND-1`, `TSM-1`, `CTA-1` *followed* trend; `TFF-1` faded *curve* steepener crowding; `M6 TFFAM-1` followed 4w asset-manager momentum. This fades *outright trend-plus-positioning exhaustion* gated by vol expansion.
- **Honest correlation guess:** `|r| < 0.08` with `EOM-1`, `FOMC-1`, and payroll/CPI (rare contrarian exhaustion sleeve).

---

### 13. `FXHEDG-1` — Broad-USD Surge & FX-Hedging-Cost Squeeze Spillover (`6E`+`6J` -> `ZN`)

- **One-line rule:** Every Friday at 15:00 NY, compute the 20-session equal-weighted log return of `6E` and `6J` (`dFX20`, negative = broad USD rally) and 20-session change in the 2s10s GSW slope (`dSlope20 = d(y10 - y2)`); when `dFX20 <= -2.5%` AND `dSlope20 <= -10 bp` (broad USD surge plus front-end inversion raising FX-hedging costs for Japanese/European lifers), short `ZN` (secondary: 2s10s steepener, long `ZT` / short `ZN`) at 15:00 NY for 15 sessions; mirror (long `ZN`) when `dFX20 >= +2.5%` and `dSlope20 >= +10 bp`.
- **Mechanism:** Foreign institutions (notably Japanese life insurers and European funds) hedge USD Treasury holdings via short-term FX forwards; when the dollar surges and the US curve flattens, hedging costs erase foreign yield pickup and constrained intermediaries widen CIP bases (`Liao & Zhang 2025 RFS`; `Jiang, Krishnamurthy & Lustig 2021 JF`), reducing foreign demand for US duration.
- **Data columns needed:** `6E` and `6J` daily closes, `Fed GSW zero curve` (2y, 10y), `ZT` and `ZN` 15:00 marks (optional filter: weekly `foreign official custody`).
- **Sources (`read_level: "snippet"`):**
  - Liao & Zhang (2025, *Review of Financial Studies*), `https://doi.org/10.1093/rfs/hhae072` (`https://www.federalreserve.gov/econres/ifdp/files/ifdp1283.pdf`) — G10/Japan institutional hedging channel transmitting into FX and basis spreads, including March 2020 stress (exact UST futures Sharpe not in snippet).
  - Jiang, Krishnamurthy & Lustig (2021, *Journal of Finance*), `https://doi.org/10.1111/jofi.13003` — 1988–2017Q2 sample; ~22 bp baseline Treasury convenience yield; quarterly FX-vs-basis regression `t ≈ 5.8`, explaining 25–54.2% of USD variance.
  - Caveat / null check: Tabova & Warnock (2026, *Journal of International Economics*), `https://doi.org/10.1016/j.jinteco.2026.104233` — Jun 2003–Jun 2019 sample; foreign vs market annual return gap (−38 bp) is insignificant; quote: `"None is statistically different from any other."` (warns against naive foreign-flow timing without a hedging-squeeze condition).
- **Difference from tested signals:** `M10 JPY-1` tested a 5d +2.5% *yen strength* risk-off long-ZN rule (failed in dev/val); `M9 CUST-1` tested weekly H.4.1 custody level changes. This tests a 20-day broad-USD + curve-inversion FX-hedging-cost squeeze.
- **Honest correlation guess:** `|r| < 0.08` with `EOM-1`, `FOMC-1`, and payroll/CPI (multi-week FX/curve-inversion condition).

---

### 14. `OTRCYC-1` — On-the-Run vs First-Off-the-Run Auction-Roll & Reopening Liquidity Cycle *(unlocks with cash CUSIP closes)*

- **One-line rule:** At 15:00 NY five sessions before each **new-issue** 2y, 5y, or 10y auction, go DV01-neutral long the 1st-off-the-run (or outgoing OTR) / short the current OTR cash CUSIP for 5 sessions to the auction-day 15:00 NY close (capturing OTR liquidity-premium decay into the roll); after **reopening** auctions where the OTR–1st-OFR yield spread sits > +1.5 sd above its trailing 252-session mean AND SOMA securities-lending fee on the OTR is < 25 bp (avoiding repo squeezes), enter long 1st-OFR / short OTR at T+1 15:00 NY for 10 sessions.
- **Mechanism:** Newly issued OTR Treasuries command a liquidity premium that decays as the next benchmark approaches and compresses sharply right after auctions (`Pasquariello & Vega 2009 JFE`), while dealer balance-sheet constraints amplify temporary OTR/OFR dislocations around reopenings (`Du, Hébert & Li 2023 JFE`). Filtering out high SOMA sec-lending specialness avoids negative repo carry on the short OTR leg.
- **Data columns needed:** Daily cash Treasury CUSIP closes (arriving soon), `auction results` (new-issue vs reopening indicator), `NY Fed securities lending` (CUSIP specialness filter), `NY Fed primary dealer positions`.
- **Sources (`read_level: "snippet"`):**
  - Pasquariello & Vega (2009, *JFE*), `https://doi.org/10.1016/j.jfineco.2008.04.005` — documents economically and statistically significant OTR-vs-OFR liquidity differentials that narrow immediately after auctions (e.g., 2y residual bid-ask differential shrinking from 0.0064% to 0.0024% one day post-auction; post-2018 sample and net return Sharpe not in snippet).
  - Du, Hébert & Li (2023, *JFE*), `https://doi.org/10.1016/j.jfineco.2023.103722` — links dealer balance-sheet constraints to Treasury convenience/liquidity spreads.
- **Difference from tested signals:** `AUC-1`/`AUC-2`/`M3` traded outright or curve *futures*; cash OTR-vs-OFR spreads were blocked until daily CUSIP closes arrive.
- **Honest correlation guess:** `|r| < 0.05` with `EOM-1`, `FOMC-1`, and payroll/CPI (duration-neutral cash spread).

---

### 15. `TIPSBE-1` — TIPS Breakeven Liquidity-Dislocation & Real-Yield Value Signal into Nominal Futures (`ZF`/`ZN`)

- **One-line rule:** Every Friday at 15:00 NY (using FRED TIPS breakevens strictly lagged by T+1 H.15 availability), compute the 10-session liquidity residual `u_BE = d(5y_BE) - beta * d(log CL) - d(5y5y_BE)` (rolling 252-session OLS `beta`); when `u_BE <= -1.5 sd` (acute 5y TIPS illiquidity drop relative to oil and 5y5y forward inflation, signaling temporary flight-to-liquidity into nominal notes), short `ZF` (or enter DV01-neutral 5s10s steepener: short `ZF`, long `ZN`) at 15:00 NY for 10 sessions; mirror (long `ZF`) when `u_BE >= +1.5 sd` (once cash TIPS CUSIP closes arrive, replace outright `ZF` with direct long cash 5y TIPS / short 5y nominal).
- **Mechanism:** Observed TIPS breakevens mix inflation expectations with a large, countercyclical TIPS liquidity premium (`Andreasen, Christensen & Riddell 2021 RF`); sharp dips in 5y breakeven unconfirmed by crude oil or 5y5y forward breakevens reflect temporary liquidity hoarding in nominal Treasuries that mean-reverts over 1–2 weeks, complemented by real-yield value premia (`Brooks & Moskowitz 2017`).
- **Data columns needed:** `TIPS breakevens (FRED)` (5y, 10y, 5y5y forward), `CL` daily closes, `Fed GSW zero curve`, `ZF` and `ZN` 15:00 marks (plus cash TIPS CUSIPs once available).
- **Sources (`read_level: "snippet"`):**
  - Andreasen, Christensen & Riddell (2021, *Review of Finance*), `https://doi.org/10.1093/rof/rfab018` (`https://www.frbsf.org/economic-research/publications/working-papers/2017/11/`) — modeling the countercyclical TIPS liquidity premium reduces duration-scaled TIPS price RMSE from 14.6 bp to 4.9 bp (no short-horizon nominal futures Sharpe in snippet).
  - Brooks & Moskowitz (2017, SSRN 2956411), `https://ssrn.com/abstract=2956411` — global sovereign sample Dec 1971–Mar 2016; real-yield value delivers ~3.8% p.a. / Sharpe ~0.65; quote: `"value a 0.53 coefficient (t-stat = 3.56)"`.
- **Difference from tested signals:** `ECON-1` used 63-session `t5yifr` as a trend pillar; `CYCLE-1` tested yields vs CPI; `TIPSAUC-1` (GAP_SCAN #10) tested intraday TIPS auctions. This isolates high-frequency 5y breakeven illiquidity dislocations against oil and 5y5y forward breakevens.
- **Honest correlation guess:** `|r| < 0.08` with `EOM-1`, `FOMC-1`, and payroll/CPI (weekly breakeven-residual signal).

---

## Considered and Set Aside

- **Volatility-managed Treasury duration:** Harvey, Hoyle, Korgaonkar, Rattray, Sargaison & Van Hemert (2018, *JPM*, `https://doi.org/10.3905/jpm.2018.45.1.014`) explicitly report on bonds: `"volatility scaling has a negligible effect on realized Sharpe ratios."` Cederburg, O'Doherty, Wang & Yan (2020, *JFE*, `https://doi.org/10.1016/j.jfineco.2020.04.015`) also find real-time out-of-sample volatility management fails to beat unmanaged portfolios. Useful for risk control, not a standalone sleeve.
- **Copper/gold ratio leading 10y yields:** A November 2026 quantitative note by Gaurav Gupta (2007–2026 sample; URL returned only as a search redirect so omitted from source links) reported that the copper/gold correlation with 10y yields flipped from +0.84 (2011–2013) to −0.59 (2022–2026), with 4-week OOS `R^2 = -1.6%` and 2020–2026 strategy Sharpe `−0.05`. Dropped.
- **Target-Date Fund (TDF) multi-month rebalancing:** Parker, Schoar & Sun (2023, *JF*, `https://doi.org/10.1111/jofi.13258`, 2008Q3–2018Q4) show contrarian TDF flows, but their snippet notes trading against TDF pressure (20–40 bp/month) was not economically lucrative on a risk-adjusted basis, and `REB-1`/`EMR-1` already failed on the bond leg.
- **1-year maturity-cutoff index exclusion in Treasuries:** Bretscher, Schmid & Ye (SFI RP 23-42, `https://ideas.repec.org/p/chf/rpseri/rp2342.html`) document 1.2–1.9 bp price pressure at 10/5/3y maturity cutoffs in *corporate* bond funds; no peer-reviewed Treasury-only 1-year exclusion return paper with verified post-2018 bp numbers surfaced in search (and deep short-Treasury liquidity likely compresses any effect). Worth a cheap check once cash CUSIPs arrive, not ranked in the top 15.
- **Even-week FOMC cycle (`Weeks 2, 4, 6`) & Overnight Drift:** Cieslak, Morse & Vissing-Jorgensen (2019, *JF*, `https://doi.org/10.1111/jofi.12818`, 1994–2013) and Boyarchenko, Larsen & Whelan (2023, *RFS*, `https://doi.org/10.1093/rfs/hhad020`, `https://www.newyorkfed.org/research/staff_reports/sr917.html`, 1998–2019) document their headline return t-stats primarily on US *equities*; Treasury overnight drift was already rejected in `SEAS-2` and `ONI-1`.
- **Euro-repo EMIR/Basel III short-rate regulation & diminishing convenience yields:** Ranaldo, Schaffner & Vasios (2021, *JFE*, `https://doi.org/10.1016/j.jfineco.2021.04.016`) is European repo (out of scope for trading); Klingler & Sundaresan (2023, *JME*, `https://doi.org/10.1016/j.jmoneco.2023.01.002`) reinforces `BASIS-1`/`BSWSP-1` rather than forming a separate rule.

## Gaps

- **No full-page reader in this run:** Only `search_web` was available (terminal/file-write tools disabled). Consequently, every paper above was read at `read_level: "snippet"` — full PDFs, paywalled journal tables (Wiley, Elsevier, Oxford Academic, Chicago, Taylor & Francis, JPM), exact post-2018 sub-period splits, and net-of-cost futures Sharpes could not be opened.
- **Credible X threads with backtests:** None of the targeted searches surfaced a verifiable post-2018 X thread with a costed Treasury/STIR futures backtest and direct non-redirect URL.
- **Redirect-only or failed hits dropped:**
  - Gupta (2026, `guptagaurav.info`) copper/gold note returned only a `vertexaisearch` redirect link, so its URL is not cited.
  - One search for `"Parnes" "Copper-to-gold ratio..."` returned a tool error (`no summary returned from GenerateContent`).
  - Two ungrounded identifiers surfaced in raw search text were checked and discarded: `SSRN 4575823` (not an active indexed SSRN paper) and `NBER w31821` (belongs to Le Bris, Goetzmann & Pouget, not Lopez-Salido & Vissing-Jorgensen; the verified ECB Sintra PDF URL for Lopez-Salido & Vissing-Jorgensen was used instead).
- **Cash CUSIP sleeves (`#1`, `#4`, `#6`, `#14`):** Cannot be backtested over 2010–2022 until the daily cash Treasury CUSIP closes arrive; repo-rate cost and CUSIP specialness will materially govern net P&L on short cash legs.

---
