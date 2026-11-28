> ARCHIVED: produced on Gemini 4 Hydrogen, below the model-floor policy (v1). Superseded by the v2 file in research/lit/.

> Source: Antigravity worker run runs/20261127-211730_lit-practitioner. Status: worker output, spot-checked by Claude on 2026-11-27 (arXiv 2601.23172, BIS r_qt2512y, NY Fed SR1188, Liberty Street 2024-09 verified to exist; SSRN 7601879 not verifiable by automated fetch). Treat effect sizes as claims until read in full.

# US Treasury Intraday (5–30 min) Relative Value & Rates Alpha Research Brief

> **Evidence Note:** All external web sources below were inspected via search summaries and grounding snippets (`[Snippet-only / Search-summary]`) rather than full-text PDF downloads. Local desk protocol files ([ust-alpha-research](file:///Users/renjuncheng/Desktop/ust-alpha/.agents/skills/ust-alpha-research/SKILL.md), [ust-factor-library](file:///Users/renjuncheng/Desktop/ust-alpha/.agents/skills/ust-factor-library/SKILL.md), [ust-portfolio-optimizer](file:///Users/renjuncheng/Desktop/ust-alpha/.agents/skills/ust-portfolio-optimizer/SKILL.md)) were `[Read in full]`. Any extrapolated mechanics or design choices are explicitly framed as testable hypotheses rather than observed empirical results.

---

## GOAL A — Intraday (5–30 min) Relative Value & Practical Execution Mechanics

### A1. Curve Trades (`2s5s`, `2s10s`, `5s10s`, `5s30s`, `10s30s`): DV01 Weighting & Futures vs. Cash

* **CME Treasury Inter-Commodity Spreads (ICS) Mechanics** `[Snippet-only / Search-summary]`
  * **Citation / Source:** CME Group — *U.S. Treasury Futures Inter-Commodity Spreads Analytics*
  * **URL:** https://www.cmegroup.com/trading/interest-rates/us-treasury-futures-intercommodity-spreads.html
  * **Date:** Accessed Nov 2026 (live product documentation)
  * **Key Takeaway:** CME lists single-ticket, DV01-weighted ICS books on Globex—including `TUF` (`ZT:ZF`), `TUT` (`ZT:ZN`, typically `2:1`), `FYT` (`ZF:ZN`, e.g. `3:2`), `FOB` (`ZF:ZB`), `FOL` (`ZF:UB`), `NOB` (`ZN:ZB`, typically `2:1`), `NOL` (`ZN:UB`), and `BOB` (`ZB:UB`, `2:1`). Ratios are refreshed around quarterly rolls using CTD DV01s. ICS books quote in *"net change on day"* (`ΔP_front - ΔP_back / price_ratio`), offer automatic margin offsets, eliminate leg execution risk, and connect to outright books via Globex implied matching.
  * **Testable Signal / Design Idea:** **Curve-Beta Shock Catch-Up (`2s10s` / `5s30s`).** Compute the causal rolling beta of slope (`y_back - y_front`) to level (`0.5*(y_front + y_back)`) over a trailing 5-day window (excluding `[-5m, +30m]` Tier-1 event bars). When a rapid 5m level shock causes the slope to deviate `|z| > 2.0` from its beta-predicted move, fade the over/under-reaction via the corresponding ICS (`TUT`, `FYT`, `NOB`, `FOL`) over 10–30m—checking whether ICS top-of-book spread is narrower than legging two outrights.

* **Cash OTR vs. Futures ICS Implementation** `[Snippet-only / Search-summary]`
  * **Citation / Source:** CME Group / BrokerTec Market Structure Notes (via search summaries on CME Globex vs. BrokerTec Actives)
  * **URL:** https://www.cmegroup.com/trading/interest-rates/us-treasury-futures-intercommodity-spreads.html
  * **Date:** Accessed Nov 2026
  * **Key Takeaway:** Cash OTR curve trades on BrokerTec give exact maturity exposure (crucial for 7y/20y/30y points and avoiding conversion-factor / CTD-basket drift) and avoid futures delivery optionality, whereas CME futures ICS avoid cash repo/clearing friction, eliminate 2-leg execution slippage, and capture faster macro price discovery. Notice that CME ICS ratios are integer approximations (`2:1`, `3:2`), leaving small residual DV01/PC1 drift intraday that must be hedged or constrained in the optimizer (`|1'x| <= L_dv01`).
  * **Testable Signal / Design Idea:** **Venue-Spread / Implied-Book Arb Filter.** In backtests, convert futures curve signals to yield space (`Δy ≈ -ΔP / (CTD_DV01 / CF)`) and compare net Sharpe executing via ICS mid-plus-half-spread vs. cash OTR two-leg execution to quantify whether leg-risk reduction on `TUT`/`NOB` beats cash maturity purity at 5–30m.

---

### A2. Butterflies (`2s5s10s`, `5s10s30s`), PCA-Hedged Flies & Half-Lives

* **PCA-Hedged Butterflies & Intraday vs. Daily Mean-Reversion Half-Lives** `[Snippet-only / Search-summary]`
  * **Citation / Source:** ASM Quant Macro / BSIC Fixed Income PCA & OU Butterfly Literature (aggregated search summaries)
  * **URL:** Search summaries from `asmquantmacro.com` and `bsic.it` (canonical direct paths not printed in snippet)
  * **Date:** Accessed Nov 2026
  * **Key Takeaway:** Naive DV01-weighted flies (`2*y5 - y2 - y10`) retain significant PC1 (level) and PC2 (slope) correlation. Solving for wing/body weights orthogonal to trailing PC1 and PC2 (`w' B_{1:2} = 0`) isolates PC3 curvature residuals, which behave approximately as an Ornstein-Uhlenbeck (OU) process `dX_t = θ(μ - X_t)dt + σ dW_t`. On daily rolling data (60–252d), half-lives (`ln(2)/θ`) typically span **~1–3 weeks (5–15 trading days)** for `2s5s10s` and longer for `5s10s30s`. Intraday (minute-level), true curvature half-lives shrink toward **a few hours to ~1 trading day**, but 5–30m horizons suffer heavily from bid-ask bounce, 3-leg crossing costs (CME does not list a single 3-leg fly mnemonic; traders combine two ICS like `TUF` vs. `FYT` or leg outrights), non-integer PCA weights, and macro-release regime breaks that shift PC1/PC2 mid-day.
  * **Testable Signal / Design Idea:** **Causal Rolling PCA Curvature Reversion (`2s5s10s` / `5s10s30s`).** Estimate PC1/PC2/PC3 on a trailing 20-day causal window of 15m yield changes (`closed='left'`), form exact PC1+PC2-neutral fly weights, and estimate rolling OU `z`-score and `θ`. Only trigger entry when `|z| > 2.0`, expected reversion over `h = 30m` exceeds `1.5x` 3-leg half-spread cost, and `[-5m, +30m]` macro/auction windows are masked.

* **Auction-Cycle Curvature / Belly Dislocation** `[Snippet-only / Search-summary]`
  * **Citation / Source:** Fleming, Liu, & Nguyen — *Intraday Price Pressure and Order Flow Around U.S. Treasury Auctions*, NY Fed Staff Report No. 1188
  * **URL:** https://www.newyorkfed.org/research/staff_reports/sr1188.html
  * **Date:** March 2026 (Revised October 2026)
  * **Key Takeaway:** Using 33 years of intraday Treasury data, yields rise into the 13:00 ET auction (concession) and reverse afterward, driven predominantly by net order flow transmitting dealer risk-bearing constraints (and modulated by non-dealer/direct-bidder demand elasticity).
  * **Testable Signal / Design Idea:** **Auction-Tenor Fly Concession & Tail Reversal.** On 2y/5y/7y/10y/20y/30y auction days, trade the PCA-hedged fly centered on the auctioned tenor (e.g., `2s5s10s` for 5y auction; `5s7s10s` in cash for 7y auction): short the auctioned belly during morning concession build (`09:00–12:45 ET`) conditioned on positive net sell order flow, then flip/mean-revert at `13:02–13:30 ET` scaled by auction tail/stop-through vs. 13:00 WI yield.

---

### A3. Futures Basis: Gross/Net Basis, CTD Switches, Implied Repo vs. SOFR, Calendar Rolls & the Basis Trade

* **Basis Mechanics, IRR, and Calendar Rolls** `[Snippet-only / Search-summary]`
  * **Citation / Source:** CME Group — Treasury Futures Basis & Calendar Roll Educational Primers
  * **URL:** Search summaries on `cmegroup.com` (direct deep links in grounding redirects)
  * **Date:** Accessed Nov 2026
  * **Key Takeaway:** `Gross Basis = Cash Price - (Futures Price * CF)`. `Net Basis = Gross Basis - Carry` (coupon income minus repo financing to delivery), isolating delivery optionality. The **Implied Repo Rate (IRR)** is the annualized return of buying cash, shorting futures, and delivering; the CTD is the eligible issue with the highest IRR (lowest net basis). Because conversion factors assume a 6% notional coupon, CTD switches occur when yields cross ~6% or when new auctions enter the basket. Desks hedge floating overnight repo risk using **CME 1-Month SOFR futures (`SR1`)**. In calendar rolls (front vs. back IMM month before First Notice Day), basis traders price the roll spread against net carry + delivery option differential.
  * **Testable Signal / Design Idea:** **Roll-Window Carry-Adjusted Spread & CTD-Switch Hedge Drift.** (1) During the quarterly roll window, model fair-value front-back calendar spread from trailing repo/SOFR carry; fade deviations `|z| > 2` over 15–30m when roll volume peaks. (2) Track distance-to-CTD-switch (`IRR_CTD - IRR_2nd`) daily; when narrow (`< 10 bps`), dynamically blend CTD DV01/CF across top-2 bonds so `TUT`/`NOB`/basis hedge ratios don't lag intraday yield moves.

* **2024–2026 Structural Basis Trade Surveillance & Clearing Regime** `[Snippet-only / Search-summary]`
  * **Citation / Source:**
    1. Phillip J. Monin — *Decomposing Hedge Funds' U.S. Treasury Exposures*, Federal Reserve FEDS Notes (https://www.federalreserve.gov/econres/notes/feds-notes/decomposing-hedge-funds-u-s-treasury-exposures-20260622.html, June 22, 2026)
    2. Glicoes, Iorio, Monin, & Petrasek — *Quantifying Treasury Cash-Futures Basis Trades*, Federal Reserve FEDS Notes (https://www.federalreserve.gov/econres/notes/feds-notes/quantifying-treasury-cash-futures-basis-trades-20240308.html, March 8, 2024)
    3. Barth, Beltran, Hoops, Kahn, Liu, & Perozek — *The Cross-Border Trail of the Treasury Basis Trade*, Federal Reserve FEDS Notes (https://www.federalreserve.gov/econres/notes/feds-notes/the-cross-border-trail-of-the-treasury-basis-trade-20251015.html, October 15, 2025)
    4. Ted Berg & Daniel Stemp — *Hedge Funds' Cash Treasury Holdings Reach $2 Trillion*, OFR Blog (https://www.financialresearch.gov/the-ofr-blog/2026/08/19/hedge-funds-cash-treasury-holdings/, August 19, 2026)
    5. Ketan B. Patel — *How the U.S. Treasury Futures Market and the Basis Trade Could Be Affected by the Treasury Clearing Mandate* (Parts 1 & 2), Chicago Fed Letters Nos. 516 & 517 (https://www.chicagofed.org/publications/chicago-fed-letter/2026/cfl516 and https://www.chicagofed.org/publications/chicago-fed-letter/2026/517, January 2026)
  * **Key Takeaway:** By September 2025, gross hedge fund Treasury exposures doubled to $4.0T with the cash-futures basis trade reaching ~$830B (~35% of HF long UST exposure), while long cash holdings reached $2T (~7% of marketable debt) and leveraged-fund futures notionals exceeded $1T. Because the trade is repo-financed and constrained by dealer balance sheets and upcoming SEC central clearing / FICC-CME cross-margining rules, outright basis moves slowly and experiences sharp deleveraging/haircut/repo-spike regimes.
  * **Testable Signal / Design Idea:** **IRR–SOFR Squeeze Regime Conditioner.** Rather than trading outright cash-futures basis purely for 5–30m alpha (where execution/repo frictions dominate), compute `IRR_front - SOFR_1M` and quarter-end repo spreads as a **gating conditioner**: when financing tightens sharply, down-weight mean-reversion flies/basis fades and up-weight directional/order-flow continuation signals (anticipating forced basis unwinds).

---

### A4. Futures-vs-Cash Micro Dislocations & Ultra vs. Classic (`TN` vs. `TY`, `UB` vs. `US`)

* **Ultra vs. Classic Contract Specs & Basket Isolation** `[Snippet-only / Search-summary]`
  * **Citation / Source:** CME Group — Treasury Futures Contract Specifications (`ZT`, `ZF`, `ZN`, `TN`, `ZB`, `TWE`, `UB`)
  * **URL:** Search summaries from `cmegroup.com` (contract specs pages)
  * **Date:** Accessed Nov 2026
  * **Key Takeaway:** Deliverable maturity windows define natural RV spreads:
    * `ZN` (Classic 10Y): `6.5y–10y`, tick `1/2 of 1/32` (`$15.625`) vs. **`TN` (Ultra 10Y)**: `9y5m–10y`, tick `$15.625`. Spreading `TN` vs. `TY`/`ZN` isolates the `6.5y–9.5y` belly/roll-down without macro duration.
    * `ZB` (Classic Bond): `15y–25y`, tick `1/32` (`$31.25`) vs. **`UB` (Ultra Bond)**: `>=25y`, tick `1/32` (`$31.25`), plus **`TWE` (20Y)**: `19y2m–19y11m`, tick `$31.25`. Spreading `UB` vs. `ZB`/`US` (`BOB`) isolates the `25y+` vs. `15–25y` curve and strips out older off-the-run bond basket noise.
  * **Testable Signal / Design Idea:** **Ultra-vs-Classic Cointegration Residual (`TN` vs. `ZN`, `UB` vs. `ZB`).** Estimate rolling DV01-weighted spread residuals (plus trailing 10-day hedge-ratio regression in yield space) between `TN` and `ZN` (and `UB` vs. `ZB`/`TWE`). When intraday flow pushes one contract away from its basket-implied curve link (`|z| > 1.8`) without a CTD-switch event, trade the mean reversion over 10–30m.

* **Cash–Futures Lead-Lag & Structural Convergence (`BrokerTec Chicago` & `CME Treasury Link`)** `[Snippet-only / Search-summary]`
  * **Citation / Source:** CME Group / Securities Finance Times — *BrokerTec Chicago* & *CME Treasury Link* announcements
  * **URL:** Search summaries on `cmegroup.com` and `securitiesfinancetimes.com`
  * **Date:** *BrokerTec Chicago* launched **October 6, 2025**; *CME Treasury Link* announced **July 2026** with production slated for **Q1 2027**
  * **Key Takeaway:** Empirical microstructure studies confirm CME Treasury futures predominantly lead BrokerTec NY cash Treasuries in price discovery (milliseconds to seconds) due to lower transaction costs, margin efficiency, and centralized CLOB liquidity, while BrokerTec anchors physical yields. Historically, cross-data-center latency (Secaucus NJ vs. Aurora IL) created fleeting micro-dislocations and legging risk. CME co-located *BrokerTec Chicago* inside Aurora (Oct 2025) and is rolling out *Treasury Link* (Q1 2027) for atomic single-ticket cash-futures spread execution.
  * **Testable Signal / Design Idea:** **CME-Led Cash Yield Catch-Up (Latency-Gated).** Map front `ZN`/`TN`/`ZF` price changes via CTD yield conversion (`Δy_implied`) and compare against BrokerTec OTR cash mid (`Δy_cash`). Test whether residual `y_cash - y_implied` reverts over 5–15m—strictly enforcing the **G2 +5s delay gate** (if IC decays >30% at +5s delay, classify as pure HFT latency arb and `reject` for a 5–30m desk).

---

### A5. Swap Spreads & SOFR Futures as Signals for Treasuries

* **Eris/Treasury Swap Spreads (`ETSS`), Spreadovers & Invoice Spreads** `[Snippet-only / Search-summary]`
  * **Citation / Source:**
    1. Clarus Financial Technology — *Swapalypse Now* (`clarusft.com`, April 14, 2025) & SDRView/SEFView SOFR Spreadover analytics (`USSFCT5/10/30`)
    2. Eris Innovations / CME Group — *Eris/Treasury Swap Spreads (ETSS)* specifications (`ETU`, `EWV`, `EBN`, `EYT`)
    3. Vladyslav Sushko & Karamfil Todorov — *Sizing up hedge funds' relative value trades in US Treasuries and interest rate swaps*, *BIS Quarterly Review* (https://www.bis.org/publ/qtrpdf/r_qt2512y.htm, December 2025)
  * **Key Takeaway:** Post-LIBOR, SOFR Spreadovers (spot SOFR swap vs. cash OTR Treasury) exceed 70% of interdealer SOFR swap package volume (ClarusFT), while **Invoice Spreads** match forward swaps to futures CTDs. CME lists **ETSS** CLOB spreads (`ETU` 2y `YIT/ZT`, `EWV` 5y `YIW/ZF`, `EBN` 7y `YIB/ZN`, `EYT` 10y `YIY/TN`) with Globex implied pricing and CME cross-margining. Sushko & Todorov (BIS, Dec 2025) document rapid hedge fund expansion in swap-spread RV trades tied to Treasury supply cheapness and bank leverage/SLR expectations.
  * **Testable Signal / Design Idea:** **SOFR Futures (`SR3`) Strip Lead-Lag & `ETSS` Supply-Imbalance Signal.** (1) Compute DV01-weighted `SR3` strip (white/red packs) yield change minus `ZT`/`ZF` yield change over trailing 1–5m; during Fed-policy repricing windows, test whether `SR3` leads `ZT`/`ZF` over 5–15m. (2) Track `ETSS` (`EYT` 10y / `EWV` 5y) intraday widening/tightening (`ΔSwapSpread`) as a flow-separation signal: when Treasury yields sell off *and* swap spreads narrow (cash/futures cheapening vs. SOFR swaps due to Treasury supply/basis selling), favor long-Treasury RV vs. swap/belly.

---

## GOAL B — Recent Literature (2023–2026): Papers, Blogs, Talks & Books

### B1. Intraday Rates Alpha, Order Flow & Treasury Market Structure

| Item & Citation | URL | Date | Evidence | Key Takeaway | Concrete Testable Signal / Design Idea |
|---|---|---|---|---|---|
| **Fleming, Liu, & Nguyen** — *Intraday Price Pressure and Order Flow Around U.S. Treasury Auctions*, NY Fed Staff Report No. 1188 | https://www.newyorkfed.org/research/staff_reports/sr1188.html | Mar 2026 (Rev. Oct 2026) | `[Snippet-only / Search-summary]` | 33 years of intraday data show yields rise pre-auction and reverse post-auction; net order flow dominates the explanation, transmitting dealer balance-sheet constraints (buffered recently by non-dealers). | Build an auction-day schedule feature (`time_to_13:00` × auction size / dealer inventory proxy × morning cumulative signed OFI) predicting `13:05–15:00` yield reversal. |
| **Dobrev, Liu, Kim, & Rodriguez** — *Order Flow Imbalances and Amplification of Price Movements: Evidence from U.S. Treasury Markets*, Fed FEDS Notes | https://www.federalreserve.gov/econres/notes/feds-notes/order-flow-imbalances-and-amplification-of-price-movements-evidence-from-u-s-treasury-markets-20251103.htm | Nov 3, 2025 | `[Snippet-only / Search-summary]` | High-frequency electronic cash/futures data (including 2025 stress episodes) show large directional OFI amplifies yield moves when liquidity demand outstrips passive depth. | Construct a non-linear **OFI × Illiquidity** interaction (`OFI_5m / top3_depth_t`): predicts continuation over 5–15m when depth is depleted (`depth < p20`), vs. reversal when depth is resilient. |
| **Pennanen & Taoum** — *Statistical modeling of SOFR term structure*, arXiv:2508.02691 | https://arxiv.org/abs/2508.02691 | Aug 2025 (upd. Feb 2026) | `[Snippet-only / Search-summary]` | SOFR futures/options exhibit non-trivial bid-ask spreads and incomplete-market frictions; statistical term-structure models must explicitly incorporate macro drivers and FOMC meeting-date jumps. | Replace smooth spline front-end curves with an FOMC-meeting-date step/jump parameterization for `SR3` vs. `ZT` relative-value residuals. |
| **Enhancing Regime Shift Detection Using Unstructured Data: A Study on the Treasury Market**, arXiv:2605.30363 | https://arxiv.org/abs/2605.30363 | May / Aug 2026 | `[Snippet-only / Search-summary]` | Combines LLM-processed text (e.g., FOMC minutes) with VAR likelihood-ratio tests to detect monetary-policy and liquidity regime shifts in Treasuries. | Use causal macro-text regime probability as a slow daily/event conditioner scaling curve vs. outright signal weights. |
| **Sushko & Todorov** — *Sizing up hedge funds' relative value trades in US Treasuries and interest rate swaps*, BIS Quarterly Review (pp. 57–59) | https://www.bis.org/publ/qtrpdf/r_qt2512y.htm | Dec 2025 | `[Snippet-only / Search-summary]` | Documents leveraged funds rotating heavily between cash-futures basis trades and Treasury-IRS swap spread trades around Treasury issuance and bank-leverage rule expectations. | Monitor weekly CFTC TFF leveraged-fund short futures + swap-spread level as a regime gate for `NOB`/`BOB`/invoice-spread mean reversion. |
| **Monin** (Jun 2026); **Glicoes et al.** (Mar 2024); **Barth et al.** (Oct 2025) — Fed FEDS Notes on Basis Trade & Exposures; **Berg & Stemp** (Aug 2026, OFR); **Patel** (Jan 2026, Chicago Fed Letters 516–517) | https://www.federalreserve.gov/econres/notes/feds-notes/decomposing-hedge-funds-u-s-treasury-exposures-20260622.html | 2024–2026 | `[Snippet-only / Search-summary]` | Quantifies ~$830B basis trade, $2T HF cash UST holdings, cross-border Cayman repo trails, and SEC clearing / cross-margining impacts. | Use repo-spread stress and clearing/margin calendar dates as volatility/deleverage tail-risk scalers in the portfolio optimizer. |
| **Baltussen, Da, Lammers, & Martens** — *Hedging Demand and Market Intraday Momentum*, JFE 142(1) *(foundational baseline)* | https://doi.org/10.1016/j.jfineco.2021.04.029 | Oct 2021 | `[Snippet-only / Search-summary]` | Across 60+ futures including bond futures, rest-of-day returns positively predict final-30m returns, linked to options/structured-product gamma hedging demand. | Test `r(18:00/08:20 -> 14:30)` predicting `r(14:30 -> 15:00)` CME settlement window in `ZN`/`ZB`, conditioned on realized vol tercile & options OI/gamma proxies. |

---

### B2. Machine Learning on Limit Order Books (LOB) for Rates Futures (2023–2026)

| Item & Citation | URL | Date | Evidence | Key Takeaway | Concrete Testable Signal / Design Idea |
|---|---|---|---|---|---|
| **Timothy DeLise** — *The Negative Drift of a Limit Order Fill*, arXiv:2407.16527 | https://arxiv.org/abs/2407.16527 | Jul 2024 | `[Snippet-only / Search-summary]` | Proves theoretically and empirically on **10-Year US Treasury Bond futures (`ZN`)** that passive limit fills coincide with adverse price selection ("negative drift"), creating systematic P&L drag relative to naive mid-fill assumptions. | **Backtester & Signal Gate:** Never assume passive fill at mid without adverse-selection haircut; convert passive-fill imbalance (`filled_bid_vol - filled_ask_vol` at static touch) into a short-horizon toxic-flow continuation feature. |
| **Giegrich, Oomen, & Reisinger** — *Limit Order Book Simulation and Trade Evaluation with K-Nearest-Neighbor Resampling*, arXiv:2409.06514 | https://arxiv.org/abs/2409.06514 | Sep 2024 | `[Snippet-only / Search-summary]` | Uses **CME 3-month SOFR futures (`SR3`)** (Jan 2022–Jan 2024) to build a non-parametric KNN-resampling LOB simulator for realistic execution and trade evaluation in wider-tick/high-queue STIR books. | Apply KNN state-conditioned LOB resampling (`spread`, `depth_imbalance`, `vol`) to stress-test 5–15m slippage and queue priority on `ZT`/`SR3` before live paper trading. |
| **Calibration of Passive Market Impact with a Queue-Sensitive Propagator Model**, arXiv:2610.38442 | https://arxiv.org/abs/2610.38442 | Oct 2026 | `[Snippet-only / Search-summary]` | Calibrates queue-sensitive propagator impact models directly on **Treasury futures** alongside equity index futures, capturing how resting-queue depletion governs passive price impact. | Replace linear `κ_i (Δx)^2` impact in the optimizer with queue-depth-scaled impact `κ_i(t) = c_0 / (top_k_depth_t)^α`, and extract queue-depletion asymmetry as a 5m feature. |
| **Berti & Kasneci** — *TLOB: A Novel Transformer Model with Dual Attention for Price Trend Prediction*, arXiv:2502.15757 | https://arxiv.org/abs/2502.15757 | Feb 2025 | `[Snippet-only / Search-summary]` | Dual spatial-temporal attention transformer over LOB snapshots with a horizon-bias-free labeling scheme, outperforming DeepLOB/CNN baselines. | Train a compact dual-attention model on `GLBX.MDP3` `MBP-10` snapshots across the curve (`ZT/ZF/ZN/ZB` stacked tensor) predicting 5m/15m **yield residuals** (DV01-normalized), enforcing strict embargoed walk-forward CV. |
| **LOBERT** (*arXiv:2511.12563*, Nov 2025) & **Event History Over Scale: MBOFormer/MBOFusion** (*arXiv:2610.02917*, Oct 2026) | https://arxiv.org/abs/2511.12563 / https://arxiv.org/abs/2610.02917 | Nov 2025 / Oct 2026 | `[Snippet-only / Search-summary]` | `LOBERT` tokenizes multi-dimensional MBO messages (price, volume, dt); `MBOFormer` achieves sub-ms (<70 kB) causal inference on L3 event histories. | Rather than raw price prediction, extract 5m pooled **MBO message embeddings / cancellation-to-add ratios** from `GLBX.MDP3` `MBO` as features fed into a regularized linear/ridge combinator. |
| **Nagy, Frey, Li, et al.** — *LOB-Bench: Benchmarking Generative AI for Finance*, arXiv:2502.09172 (ICML) | https://arxiv.org/abs/2502.09172 | Feb 2025 | `[Snippet-only / Search-summary]` | Standardized benchmark for MBO simulators checking spread, order imbalance, inter-arrival times, and market impact response functions. | Adopt `LOB-Bench` stylized-fact diagnostics (OFI autocorrelation, response function) as G0/G4 sanity checks on any simulated Treasury futures execution environment. |
| **Muhle-Karbe et al.** — *A unified theory of order flow, market impact, and volatility*, arXiv:2601.23172 | https://arxiv.org/abs/2601.23172 | Jan 2026 | `[Snippet-only / Search-summary]` | Hawkes-process separation of persistent "core" metaorder flow vs. "reaction" flow, unifying power-law impact and rough volatility. | Decompose `ZN`/`ZF` signed trade flow into persistent trend (`EMA_fast - EMA_slow` of OFI) vs. high-frequency reaction spikes; trade continuation on persistent core flow and fade isolated reaction spikes. |
| **Databento Blog** — *7 ways to use order book data (MBO) outside HFT* | https://databento.com/blog/non-hft-applications-of-mbo | Oct 27, 2023 | `[Snippet-only / Search-summary]` | Practical guide on extracting sweep cost, queue-depth depletion, iceberg detection, and passive fill dynamics from MBO for 5–60m systematic strategies. | Implement MBO-derived **large-print / iceberg replenishment ("absorption")** at key `ZN`/`ZB` price levels to gate reversal entries. |

---

### B3. Signal Combination, Portfolio Construction, Books & Conference Talks (2023–2026)

| Item & Citation | URL | Date | Evidence | Key Takeaway | Concrete Testable Signal / Design Idea |
|---|---|---|---|---|---|
| **Chan, Sircar, & Zimbidis** — *Optimal Trading under Instantaneous and Persistent Price Impact, Predictable Returns and Multiscale Stochastic Volatility*, arXiv:2507.17162 | https://arxiv.org/abs/2507.17162 | Jul 23, 2025 | `[Snippet-only / Search-summary]` | Extends Gârleanu–Pedersen (2013) from constant vol to multiscale stochastic vol + persistent price impact using HJB asymptotics. | Make the optimizer's aim-portfolio trading speed `a_t = f(γ, κ_t, τ, σ_fast,t)` **time-varying** in intraday realized volatility rather than a static scalar `a`. |
| **Firoozye, Tan, & Zohren** — *Canonical Portfolios: Optimal Asset and Signal Combination*, arXiv:2202.10817 (v4; *J. Banking & Finance*) | https://arxiv.org/abs/2202.10817 | Jul 2023 | `[Snippet-only / Search-summary]` | Solves joint multi-asset and multi-signal combination in closed form via Canonical Correlation Analysis (CCA) under dynamic multi-period predictability. | Benchmark CCA-derived joint asset-signal weights on `{ZT, ZF, ZN, TN, ZB, UB}` against standard per-point Ridge + Markowitz/QP to test whether cross-tenor signal sharing improves OOS net Sharpe. |
| **Ramachandran et al.** — *Multiperiod bond portfolio optimization with transaction costs using a Markov Decision process*, arXiv:2609.38765 | https://arxiv.org/abs/2609.38765 | Sep 2026 | `[Snippet-only / Search-summary]` | Formulates multi-period bond allocation under proportional costs using Dynamic Nelson-Siegel + VAR yield dynamics solved via MDP. | Parameterize intraday curve state via 3-factor DNS/PCA `(L, S, C)` forecasts inside a multi-period lookahead cost optimizer rather than independent single-tenor predictions. |
| **FactorBench** — *A Portfolio-Aware Benchmark for Automated Factor Mining*, arXiv:2610.03876 | https://arxiv.org/abs/2610.03876 | Oct 2026 | `[Snippet-only / Search-summary]` | Evaluates factors downstream on risk/style-neutralized, after-cost portfolio construction rather than raw IC alone. | Enforce **G6 incremental portfolio test**: evaluate every new RV signal after orthogonalizing against PC1–PC3 and passing through the full `cvxpy` transaction-cost QP. |
| **Book:** **Giuseppe A. Paleologo** — *The Elements of Quantitative Investing* (Wiley) | Search summary (`wiley.com`, ISBN/catalog entry) | Apr 2025 | `[Snippet-only / Search-summary]` | Practitioner bible on factor models, PCA risk neutralization, signal combination, portfolio construction under turnover/costs, and post-trade attribution. | Adopt Paleologo's factor-neutralization and alpha-calibration discipline (regressing realized returns on OOS forecast, shrinking slope toward 1) in `src/` forecast calibration. |
| **Book:** **Bruce Tuckman & Angel Serrat** — *Fixed Income Securities: Tools for Today's Markets* (4th ed., Wiley) | Search summary (`wiley.com`, ISBN 978-1119835554) | Jun 2022 *(baseline)* | `[Snippet-only / Search-summary]` | Updated for SOFR transition, abundant-reserves repo mechanics, electronification, curve/fly DV01 & convexity hedging, and futures basis. | Reference standard for exact day-count, accrued interest, conversion factor, and DV01/convexity formulas in the basis and cash-futures layers. |
| **Conferences:** **NY Fed / Joint Agencies U.S. Treasury Market Conference** (2023–2026); **QuantMinds International** (2024–2026); **SIAM FM25**; **Fixed Income Leaders Summit** (2024–2026) | https://informaconnect.com/quantminds-international/ · https://www.siam.org/conferences/cm/conference/fm25 | 2023–2026 | `[Snippet-only / Search-summary]` | Recurring 2024–2026 themes: SEC mandatory Treasury clearing & FICC/CME cross-margining, BrokerTec Chicago / cash-futures convergence, Treasury buybacks, and electronic/AI order-book execution. | Incorporate Treasury buyback schedules and FICC/CME clearing milestone dates as structural break markers in multi-year walk-forward backtests. |

---

## GOAL C — Concrete Data Vendors & Datasets

| Vendor / Dataset | URL | Approx. Access & Pricing | What It Enables (5–30m RV & Alpha) | Concrete Design Idea |
|---|---|---|---|---|
| **CME DataMine (`MDP 3.0 MBO` & FIX)** | https://www.cmegroup.com (DataMine portal; observed in search summary) | Custom quote via DataMine self-service catalog; priced per product × date range × schema. Multi-year MBO across all UST futures scales into thousands+ USD depending on commercial/academic tier. | Official CBOT/CME archive: full L3 MBO FIX messages for `ZT`, `Z3N`, `ZF`, `ZN`, `TN`, `TWE`, `ZB`, `UB`, `SR3`, `SR1`, `ETSS`, and ICS books (`TUT`, `NOB`, `BOB`, etc.). | Essential for verifying `GLBX.MDP3` roll timestamps, implied vs. outright spread prints, and CME settlement (`15:00 ET`) flags. |
| **Databento (`GLBX.MDP3`)** | https://databento.com (dataset `GLBX.MDP3` observed) | **Historical:** metered pay-as-you-go `$/GB` (uncompressed DBN binary size; $125 free starter credit). **Live:** Standard **$199/mo** ($179/mo early grandfathered), Plus **$1,750/mo**, Unlimited **$4,500/mo**. *(Note: Covers CME/CBOT futures/options back to June 2010 — MBO from 2017, MBP-10 for 2010–2017; does **not** include BrokerTec cash Treasuries.)* | Fast Python/DBN access to tick-by-tick `mbo`, `mbp-10`, `mbp-1`, `trades`, `ohlcv`, `statistics` for all Treasury futures, ICS, `SR3`/`SR1`, `ES`/`NQ`. Live 1-min MBO snapshots (`snapshot=True`). | Primary engine for building and backtesting futures OFI, Cont–Kukanov–Stoikov book OFI, queue depletion, ICS curve spreads, `TN-TY`/`UB-US`, and `SR3`-lead signals. |
| **BrokerTec US Treasuries (via CME DataMine / Direct)** | CME DataMine NY & Chicago catalogs (grounding links observed in search) | Institutional quote only (**requires validated corporate email**; personal emails rejected). Available in NY (Secaucus) and Chicago (Aurora, launched Oct 2025) catalogs across Top-of-Book, Top-5 Depth, and Full Order Book. | True D2D cash CLOB ticks for OTR 2y, 3y, 5y, 7y, 10y, 20y, 30y Treasuries (`Actives`). Necessary for genuine 7y/20y cash flies, cash–futures micro dislocations, and spreadovers. | Pair timestamp-synced BrokerTec NY/Chicago L2 with Databento `GLBX.MDP3` to compute true cash-futures basis dislocations and test +5s delay survival. |
| **Bloomberg Intraday (`BPIPE`, `IBVAL Front Office`, `Data License / DL+`)** | Observed via `bloomberg.com` search summaries | Enterprise quote: `BPIPE` typically starts ~**$20k–$50k+/yr** base + per-instrument/contributor fees; `Data License` per-security/month (often **$30+/instrument/mo** for complex curves/fields + delivery fees). | Streaming real-time (`BPIPE`), 1-second ML evaluated cash/sovereign bond pricing (`IBVAL Front Office`), historical intraday OHLC bars (`DL+`), plus exact CTD/CF/IRR/repo/swap analytics (`USSW`/`USSFCT`). | Source daily exact CTD identity, conversion factors, accrued interest, and SOFR OIS / swap spread curves alongside off-the-run evaluated yields. |
| **LSEG Tick History (TRTH)** | Observed via `lseg.com` search summaries | Enterprise annual subscription, typically **tens of thousands USD/yr** (higher with cloud co-lo AWS/GCP BigQuery sharing or PCAP). | Multi-decade (since 1996) normalized tick-by-tick OTC fixed income contributor quotes/trades (Tradeweb, MarketAxess, IDBs) + futures + FX (`USDJPY`) + global rates (`Bund`/`Gilt`) via RICs. | Enables cross-asset London/NY lead-lag (`Bund`/`Gilt`/`USDJPY` → `TY`/`FV`) and multi-year OTC swap-spread / cash OTR backtests without building custom parsers. |
| **FRED API (St. Louis Fed)** | Observed via `stlouisfed.org` search summaries | **100% Free** (requires free API key; standard rate limit ~120 req/min). | Daily `SOFR`, `EFFR`, `OBFR`, `IORB`, CMT par yields (`DGS2`–`DGS30`), `MOVE`/`VIX`, macro series, dealer/H.15 balances. | Daily funding benchmarks (`SOFR` vs. implied repo), slow macro/vol regime conditioners, and sanity cross-checks for yield levels (`G0`). |
| **Treasury Auction Results API (Fiscal Data `auctions_query`)** | https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/accounting/od/auctions_query | **100% Free**, no API key or registration required. | Programmatic JSON history of all bills/notes/bonds/TIPS auctions: issue/dated/maturity dates, coupon, offering/accepted amounts, bid-to-cover, high yield, indirect/direct/dealer takedowns. | Feeds the auction-cycle calendar, auction-size shock normalization, and dealer-vs-end-investor takedown ratio conditioning post-13:00 ET trading. |
| **Economic Calendars (`Trading Economics`, `Econoday`, `Finance Calendar API`)** | Observed via `tradingeconomics.com`, `econoday.com`, `financecalendar.com` search summaries | **Finance Calendar / Starter APIs:** ~**$5–$50/mo** (1–10y history). **Trading Economics:** ~**$199/mo** Standard, **$399/mo** Pro (trial ~$49–$99). **Econoday:** Enterprise quote. | Exact release timestamps, consensus estimates, prior, and actual values for CPI, NFP, PCE, FOMC, Retail Sales, ISM, GDP. | Required to (a) mask `[-5m, +30m]` Tier-1 event windows cleanly in RV backtests (`G3`) and (b) compute standardized surprise `(actual - consensus)/std` for event-conditioned signals. |

---

## Final Synthesis

### 1. Top-10 RV Signals Ranked by Expected Robustness Net of Costs (5–30 min Horizon)

1. **Cross-Contract / Curve-Weighted Flow Imbalance (`OFI_curve`)**
   * *Mechanism:* DV01-weighted trade + Cont–Kukanov–Stoikov L1–L5 book OFI across `{ZT, ZF, ZN, TN, ZB, UB}` predicts persistent 5–15m yield moves (Dobrev et al. 2025; Muhle-Karbe et al. 2026) and relative curve steepening/flattening when flow concentrates in one segment.
   * *Cost / Robustness:* Executed via single futures or CME ICS (`TUT`, `FYT`, `NOB`, `BOB`), surviving 1-tick half-spread when gated by `expected_alpha > 1.5 * cost` and `+5s` delay check.
2. **CME ICS Curve-Beta Shock Catch-Up (`2s10s` `TUT`, `5s10s` `FYT`, `10s30s` `NOB`)**
   * *Mechanism:* During non-event hours, rapid level shocks cause temporary curve over/under-shooting vs. causal 5-day rolling slope-to-level beta; mean-reverts over 10–30m via single-ticket ICS (zero leg risk).
3. **Ultra vs. Classic Basket Dislocation (`TN` vs. `ZN`, `UB` vs. `ZB`)**
   * *Mechanism:* Tighter maturity/CTD exposure of `TN`/`UB` vs. `ZN`/`ZB` creates clean 2-leg RV spreads with identical tick conventions (`$15.625` or `$31.25`); flow imbalances in the classic contract revert against the ultra contract over 10–30m (provided CTD-switch distance is safe).
4. **Auction-Day Concession Build & Post-13:00 ET Reversal (Fleming, Liu, & Nguyen 2026)**
   * *Mechanism:* Dealer risk-bearing constraints push yields up into 13:00 ET auctions via net sell order flow and mean-revert over `13:05–14:00 ET`, scaled by Fiscal Data auction size, bid-to-cover/tail, and direct/indirect takedown. Low turnover (event-specific) yields very high net bp/trade.
5. **SOFR Futures (`SR3`) Policy-Strip Lead-Lag into `ZT`/`ZF`**
   * *Mechanism:* Front-end monetary-policy repricing often clears in `SR3` packs first or diverges temporarily from `ZT`/`ZF` due to collateral/supply; residual `Δy_ZT - β * Δy_SR3` reverts/catches up over 5–15m (check +5s decay carefully).
6. **CME ICS Implied-Spread vs. Outright Leg Dislocation**
   * *Mechanism:* Temporary divergence between the `TUT`/`FYT`/`NOB` ICS book and synthetic outright legs reflects transient queue/implied-engine friction; trade the cheaper venue or capture reversion over 5–15m when depth supports execution.
7. **Calendar Roll-Window Carry Deviation (Front–Back Futures Spread)**
   * *Mechanism:* During quarterly roll weeks, institutional roll flow pushes front-back spreads away from SOFR/repo-implied carry + delivery option value; mean-reverts over 15–30m with ultra-tight roll-book spreads (`1/4` to `1/2` tick).
8. **Causal Rolling PCA-Hedged Butterfly (`2s5s10s` via `TUF`/`FYT`, `5s10s30s`)**
   * *Mechanism:* Pure PC3 curvature residual (`w' B_{1:2} = 0`) mean-reverts via OU dynamics. *Ranked #8 rather than #1* because crossing 3 legs (or 2 ICS spreads) intraday eats tight 5–30m edge unless restricted to high `|z| > 2.2`, wide-threshold bands, and non-event low-vol windows (`h = 30–60m`).
9. **Eris/Treasury Swap Spread (`ETSS`: `EWV`, `EYT`) Supply-Flow Conditioner / RV**
   * *Mechanism:* Sharp intraday narrowing of `ETSS` during yield selloffs flags Treasury supply/basis pressure vs. SOFR swaps (Sushko & Todorov 2025), separating collateral-driven cheapening from macro duration. Ranked #9 due to thinner intraday `ETSS` depth relative to `ZN`/`ZF`.
10. **BrokerTec Cash OTR vs. CME Futures Implied-CTD Dislocation**
    * *Mechanism:* Micro dislocations between BrokerTec OTR cash and CTD-implied futures yield revert rapidly. *Ranked #10 for a 5–30m book* because fast arbitrageurs at Aurora/Secaucus capture most sub-second dislocations; viable at 5–30m only during sustained dealer/repo balance-sheet bottlenecks and must pass the `+5s` delay gate (`G2`).

---

### 2. Recommended Minimal Data Stack to Start

To launch fail-closed `G0–G6` research on **futures curves, `TN/TY` & `UB/US` spreads, PCA flies, `SR3` lead-lag, and auction/event conditioning** without six-figure enterprise overhead:

1. **Core Market & LOB Data:** **Databento (`GLBX.MDP3`)** — Pull historical `ohlcv-1m`, `mbp-10`, and `trades` (plus `mbo` selectively on front `ZN`/`ZF`/`ZT`/`TN`/`ZB`/`UB`/`SR3`/`SR1`/`ES` and ICS `TUT`/`FYT`/`NOB`/`BOB`) via pay-as-you-go DBN using the $125 starter credit; add the **$199/mo Standard** plan only when ready for live paper trading.
2. **Treasury Auctions & Supply Schedule:** **U.S. Treasury Fiscal Data API (`auctions_query`)** — **$0** (no key needed) for exact historical & ongoing auction dates, sizes, coupons, high yields, and bidder takedowns.
3. **Daily Rates, SOFR & Vol Benchmarks:** **FRED API** — **$0** (free key) for daily `SOFR`, `EFFR`, `DGS2`–`DGS30` CMT yields, and `VIX` cross-checks.
4. **Macro Event Calendar:** **Finance Calendar API / Trading Economics Starter** — **~$15–$199/mo** (for exact timestamps, consensus, and actuals of CPI/NFP/PCE/FOMC/ISM/Retail Sales to enforce event masking and surprise conditioning).
5. **Phase-2 Upgrades (Only After Futures Signals Pass `G0–G6`):**
   * Add **CME DataMine (`BrokerTec US Treasuries` Chicago/NY)** once corporate licensing is justified for cash 7y/20y flies and cash-futures basis validation.
   * Add **Bloomberg Data License / BPIPE** or **LSEG Tick History** only when scaling into multi-asset cash OTR/OTC swap spreadover (`USSFCT`) and exact daily CTD/repo analytics.
