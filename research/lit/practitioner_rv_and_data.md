> Source: Antigravity gemini-4-neon-high, run runs/20261127-212916_lit-practitioner-v2. Verified by Claude 2026-11-27: 56 URLs checked; all 8 arXiv IDs match cited titles; 11 links are opaque Google grounding redirects (not resolvable); key FEDS/NY Fed/BIS items independently confirmed. See research/lit/VERIFICATION.md.

# US Treasury Intraday Relative-Value (5–30 min), Recent Literature (2023–2026), and Market Data Stack

> **Verification & Source Note:** Every external item below was retrieved via web search summaries and is explicitly marked **`snippet-only`** (full PDFs/paywalled pages were not downloaded). Where direct canonical URLs (such as `arxiv.org` IDs, `newyorkfed.org` index pages, or official API base endpoints) appeared verbatim in search outputs, they are cited directly; otherwise, the exact search-grounding redirect URL returned by the search tool is preserved to avoid inventing unverified URL slugs. No citations have been fabricated.

---

## GOAL A — Intraday Relative Value (5–30 min) in Practice

### A1. Curve Trades (`2s10s`, `5s30s`, `2s5s`, `10s30s`): DV01 Weighting & Futures vs. Cash Implementation

- **Source / Citation:** CME Group — *Treasury Inter-Commodity Spreads (ICS)* & *Treasury Analytics ICS Tool*; BrokerTec / CME Group — *BrokerTec RV Curve* documentation.
- **URL:**
  - CME Treasury ICS overview: [cmegroup.com (grounding link)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEae9qQFqV5Xja-KzodquMu4UyNT_sZJM_fd6vi5wwoMjxFEplo1apBFWYQz1oxrHUphId5d6n9mFgw0Jr_84Yi7fL6Kt9eZ2bRCRCd2svtQepWexUiC01lqBi-nDoPnX2EUM6U21AHQV_8Z9RN3FZIrZuOiOJ3-xBS6RtL2P0yK1mGV60=)
  - CME ICS ratios (`TUT`, `FYT`, `NOB`, `FOB`, `BOB`, `NCB`, `NUB`): [cmegroup.com (grounding link)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHIGtUAaN2_fhhOj2VI-ILYCXpzdTTxLAmNhJMO1JsUIanJz2zRe0OH8FhppschaIGBAWeqnEWQspS_K_fgZM8qE6wBnELihvteMuRr7o25q2f3gHDy5KWcHOfeCSiNZ6h3tHQITNcZS4tQxsKadpzi1-pibekIk9a1Eiv7lMZf)
  - BrokerTec RV Curve: [cmegroup.com (grounding link)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEVgtacr0-bmsBCcWvlIGljk3zeDDtu3LaKF64sH8ZS9mpVq6sI1cdJtER4dV2EL3_44Wb2Bj29DAJdRgx4ansRiODicQJE9621GmV0CtX55MrT28tPfn6i35imNr3VEosP71yOLSmrP9oqOzZIzWMNldEQkw2fphineMoQ590Mx_Ci)
- **Date:** Ongoing exchange specifications (retrieved Nov 2026).
- **Status:** `snippet-only`
- **Key Takeaway:**
  - **DV01 weighting:** Curve steepeners/flatteners must neutralize parallel shift exposure ($w_1 \cdot \text{DV01}_1 + w_2 \cdot \text{DV01}_2 = 0$), not trade 1:1 contracts.
  - **Futures implementation (CME Globex ICS):** Exchange-listed ratio spreads—`TUT` (2Y `TU`/`ZT` vs. 10Y `TY`/`ZN`), `FYT` (5Y `FV`/`ZF` vs. 10Y `TY`), `NOB` (10Y `TY` vs. 30Y `US`/`ZB`), `FOB` (5Y `FV` vs. 30Y `US`), `NCB` (Ultra 10Y `TN` vs. `US`), `NUB` (`TN` vs. Ultra Bond `UB`/`WN`)—execute simultaneously with Globex implied-order matching and margin offsets, eliminating leg risk. Caveat: exchange ICS integer ratios (e.g., 2:1, 3:1, 3:2) only approximate exact CTD DV01 neutrality, leaving residual directional drift that must be hedged or tracked.
  - **Cash implementation (BrokerTec RV Curve):** Quotes OTR cash curve spreads (and flies) directly in **yield-differential terms at 0.1 bp granularity** as a single atomic order on Globex, removing legging risk and avoiding futures CTD-maturity mismatch (notably `TY` tracks a ~6.5–7.5Y CTD rather than OTR 10Y, whereas `TN` tracks ~9.5–10Y).
- **Concrete Testable Signal / Design Idea:**
  - **Curve-Beta Shock Catch-Up (5–30m):** Compute rolling causal OLS slope $\hat{\beta}_{\text{slope,level}}(t)$ of 5m curve yield changes ($\Delta s_t = \Delta y_{\text{long}} - \Delta y_{\text{short}}$) on level changes ($\Delta L_t = \Delta y_{\text{TY}}$) over trailing 5 trading days (excluding Tier-1 event bars). When an intraday level shock occurs without Tier-1 macro news and the curve residual $e_t = \Delta s_{t-15m:t} - \hat{\beta}\Delta L_{t-15m:t}$ exceeds $|z| > 2.0$, trade the DV01-weighted reversion via CME ICS (`TUT`, `FYT`, `NOB`, `FOB`) over $h \in \{10, 15, 30\}\text{m}$.

---

### A2. Butterflies (`2s5s10s`, `5s10s30s`), PCA-Hedged Flies & Residual Mean-Reversion Half-Lives

- **Source / Citation:** BSIC (Bocconi Students Investment Club) — *PCA Yield Curve & Butterfly Construction*; CME Group — *Treasury RV / Multi-Leg Execution*; Risk.net & Treasury Borrowing Advisory Committee (TBAC) notes on curve dislocations (e.g., 7Y / 20Y sector anomalies).
- **URL:**
  - PCA butterfly methodology: [bsic.it (grounding link)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFnADd7ByfOj3vT39UfDOk4EIybvz2ITFl7Ow9jK7zg9wQAfGppUvz68p7SmF-1I0a0uMD0Jk4pdDadYOLQRgKGL6LacsyVB3XrznqezZhw5n6MTdDY5IulPtV8EmmrHCtchKGowDeAY46E9dsCfrkuizdTxtrBL1OgN-aRwrW74CTEVPSz)
  - Risk.net PCA vs. DV01 hedging: [risk.net (grounding link)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEpdFPQOkQKKfa8is4L_0ptcPxS9aHNoG1JDcs0MYgbO-rJjCEWquFXZpo_XRibgYeo1viY7h0fxjhfnZ3u77VbldrYpC2JQMJYV06c1d1RC-8s-076-Tx7BAMZyoG-iinjXH-YY0uEXUzLci7-K6Swnre5LO3Mtj1RI8l5x5ToG_gfa4HuOLlz-UoOFrSvYHtzVjm0oRCsgdEHjlBQ3ROP1VDEu5Y=)
  - TBAC / Treasury sector dislocations: [treasury.gov (grounding link)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEY-AOowmWIysHNHe82vdhaO0sRj66xSQnDdDfN_ooICuotR8ac4qHUO1u8sigp8kJKB2S_Q3PaANGdLTC_X1IFyTAQRM1oP-8g1Fs8Fcm_WjmycBFcFY72mkcXpVF-7DTjnu90XgWx2XzjML7yKerye-cT2p5a)
- **Date:** 2023–2026 practitioner literature & TBAC reports.
- **Status:** `snippet-only`
- **Key Takeaway:**
  - **PCA-hedged vs. 50/50 DV01-weighted flies:** Equal-DV01 wings (`2*y5 - y2 - y10`) retain large empirical correlation with PC1 (level) and PC2 (slope) because 2Y, 5Y, and 10Y yields have unequal betas to parallel and slope moves. Solving $\sum w_i V_{1,i} = 0$ and $\sum w_i V_{2,i} = 0$ on a causal trailing covariance matrix of 1m–5m yield changes isolates PC3 (curvature).
  - **Half-life & signal-to-noise reality:** PC3 explains only ~1–3% of total yield variance. Estimated via AR(1)/OU ($\tau = -\ln(2)/\ln(\phi)$), intraday fly residuals exhibit half-lives spanning **minutes to a few hours**—meaning sub-minute reversion is killed by 3-leg crossing costs, while multi-day half-lives carry overnight gap risk.
  - **Macro breakdown risk:** During Tier-1 macro releases (CPI, NFP, FOMC), empirical factor loadings shift instantaneously, turning a "PCA-neutral" fly into an unhedged directional bet. Flat-book or widening-gate circuit breakers around events are mandatory.
- **Concrete Testable Signal / Design Idea:**
  - **Causal PCA-Orthogonal Fly Reversion (`TU-FV-TY` and `FV-TY-US`):** Estimate trailing 10-day causal PCA eigenvectors on 5m yield changes (excluding `[-5m, +30m]` around Tier-1 releases). Compute the PC1/PC2-neutralized fly residual $X_t$ and rolling robust z-score (median/MAD). Enter only when $|z_t| > 2.2$, rolling OU half-life $\hat{\tau} \in [15\text{m}, 180\text{m}]$, and expected reversion over $h = 30\text{m}$ exceeds $1.5\times$ three-leg execution cost (prefer BrokerTec RV Curve for cash flies or paired CME ICS legs `TUF` + `FYT` to cut leg count).

---

### A3. Futures Basis: Gross/Net Basis, CTD Switches, Implied Repo vs. SOFR, Calendar Rolls & the Basis Trade

- **Source / Citation:**
  - CME Group — *Treasury Futures Basis, Conversion Factors, Delivery Specs & Calendar Spreads with Tails*.
  - Barth & Kahn (updated through mid-2025), *Hedge Funds and the Treasury Cash-Futures Basis Trade* (Fed Board).
  - De Vere, McCormick, Ramaswamy, & Searls (July 2025), *How sensitive is the Treasury cash-futures basis trade to funding condition shifts?*, Federal Reserve Bank of Dallas (*Dallas Fed Economics*).
  - Monin (June 2026), *Decomposing Hedge Funds' U.S. Treasury Exposures*, Board of Governors *FEDS Notes*.
- **URL:**
  - CME Basis & Delivery: [cmegroup.com (grounding link)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQF2UiCc-LPmv9wmpkXfe9P5MLIihjTNeHqbKlTdHb2n3T6ndZ9mkVOnu50dAryH1Y1_c3T9ocnRhMERXl1sei6_DxOFhmG45-QiLJR7OH8Xm2P3NF33MNAumIiaf48QVdd0Gx4_gAZkU3drFdGefNlV8gArGmxuKd2bIeL0-J1RtWwiloYot1e62iMhhPchJ7xWbaFPx50=)
  - CME Calendar Spreads with Tails: [cmegroup.com (grounding link)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHzyPXmRh_FHa_Wb1cKe1wpEpm1qKjqJs12GwCtbPXJF_-ebNxe7YvcJ_cO_We0A4bTR4aVqTVbWMB5amjhD9TW7sRFg-YWmBU1rtyFYoJAh_3k7GbFRsEHPr0E0wCzrtYBDASD3EVg-Ru_jqS0YJ9lS0DZUOqFZxu7ZE5QYnQz2BYcXJv4AaCtnfCTMlTto9EkrOcYIW73M-c=)
  - Dallas Fed (Jul 2025): [stlouisfed.org (grounding link)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEh-CvoMPU60xuoD9SoqE8ECvl4Fp2Gc13B5KFQPG5EHhkdqYWnWU1Z23S_DROg_tVNjPcPDxtwjRlnaIIn6aiHtWfkVk9M0_g14bzmOv5z7ZjMP5rEF_yeLTU2Pe4zNa_KWDHaYqCNWVi1QnYXaf1zZPxKJPn25BLJLVmkuqkUkaXCyr1bZPptKuEZBZgG)
  - Monin FEDS Notes (Jun 2026): [federalreserve.gov (grounding link)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGLFDzkV4nDFj8TgsPNO_eWPy1NJiiZBTTlIOc7CNqWDUQumSgn6Gt3FIzGVg72JEPn-24q8DzpjnGhMnKUmgGPx7iFTDe2Xj_BYyaWx3MgPUKuSSyM32xGt_OENheymvS2seergtcASIBNM1QOfAo_x6jZFtQpmigeTgdCJhFCq5RQkULkrMby5saTnjO4G0eE08h4E0DhCy61beVZcCqLqmW4WmFRxS9y3g==)
- **Date:** 2024–2026.
- **Status:** `snippet-only`
- **Key Takeaway:**
  - **Gross/Net Basis & IRR vs. SOFR:** $\text{Gross Basis} = P_{\text{cash}} - F \cdot \text{CF}$; $\text{Net Basis} = \text{Gross Basis} - \text{Carry}$ (representing the embedded delivery option value). Expressing basis as annualized **Implied Repo Rate (IRR)** vs. term SOFR / GC repo drives leveraged basis-trade inflows (~$830B by Sep 2025 per Monin 2026). De Vere et al. (2025) find basis-trade stability is more sensitive to intermediary balance-sheet/repo-capacity contractions than moderate policy-rate hikes.
  - **CTD Switches:** When rate moves bring a second deliverable bond near parity with the incumbent CTD, basis desks simultaneously sell old CTD and buy new CTD, creating localized cash pressure, sharp pre-switch IRR spikes, and nonlinear futures DV01/convexity jumps as delivery optionality goes "at-the-money."
  - **Calendar Rolls:** During the 1–2 weeks before First Notice Day (last business day before delivery month), standard CME calendar spreads trade at tight $\frac{1}{4}$ of $\frac{1}{32}$ tick increments, while **Calendar Spreads with Tails** preserve DV01 neutrality across differing front/back CTDs. Structural roll flows (long-only asset managers rolling long vs. basis funds unwinding/rolling short) create transient intraday mispricings relative to forward-forward SOFR carry.
- **Concrete Testable Signal / Design Idea:**
  - **Roll-Window Calendar Spread Dislocation (`H/M/U/Z` Front–Back, 15–30m):** During `[FND - 10bd, FND - 1bd]`, compute fair-value roll spread from front/back CTD carry and forward SOFR curve. Trade intraday z-score deviations ($|z| > 2.0$) of the Globex calendar spread (with DV01 tail hedge) back toward fair value, conditioned on roll-book order flow imbalance (OFI) exhaustion. Separately, use **CTD-switch proximity** ($\text{IRR}_{\text{CTD1}} - \text{IRR}_{\text{CTD2}} < 5\text{ bp}$) as a **regime conditioner/gate** to down-weight linear futures-curve signals and trigger dynamic DV01 re-estimation.

---

### A4. Futures-vs.-Cash Micro Dislocations & Ultra vs. Classic (`TN` vs. `TY`, `UB` vs. `US`) Spreads

- **Source / Citation:** CME Group — *Treasury Link (BrokerTec OTR Cash vs. CBOT Futures)*, *Ultra 10-Year (`TN`) & Ultra Bond (`UB`) ICS Specs (`TEX`, `BOB`)*, and *Micro Treasury Futures (`MTN`)*.
- **URL:**
  - CME Treasury Link & Micro Dislocations: [cmegroup.com (grounding link)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFk5kzJ1GLgqAKnp0_r9rrR2fpRQjR1xve5STGzyuwH6Srcyo5c28IacYX9pZIHm_5eF-zwO0IF-MwusVyo5uoPcRrKCht0lMga8-XEOjL2mYl1MLQLbMoxyPOvzsr-ag7EJNSNj_y1XgBFfuoSzgSPW-H1QDOKdXZLjPZy-m6Ezaa615jUbnIxWyFvhqNEcTqHNMv35gVYMYDXUxM4uYjSgMO6wvJ-AA==)
  - CME `TEX` / `NCB` / `NUB` / `BOB` spreads: [cmegroup.com (grounding link)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFLtSEpD5fD8SMWKEHWPJdT7G035XeBJg7e85KZuLELjMq1NRBwC6PMkX530sxpcP0_hSYPqXDxWTSdUUmgBH3hdjjvjzJFIlhFmpXUZh3kZ6crXu6G6ySTjiO_N-7AdWdYtriJK9uJhHhRB3z97ksH5E5xzldlCenAqad3dqEE1VrsTkE=)
  - CME Micro Treasury contracts: [cmegroup.com (grounding link)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHMIgwKM2zm6HUuD5RUuCpMnlWb-HLvg4473j5rExXgQYURF3TulfF4DWaqdAV4fBXOtbN-5BqU3UroCe9K656pw23imQodMIJoVY0JMXMIA60lxxOLUG1UW3z6JI8QcTHt7HrtkF0DRfXc2j3upZhgXBjDAtYC6ravWKUD)
- **Date:** Ongoing CME specifications (retrieved Nov 2026).
- **Status:** `snippet-only`
- **Key Takeaway:**
  - **Futures-vs.-cash micro dislocations:** Direct BrokerTec-to-Globex arbitrage (including via CME *Treasury Link*, which trades OTR cash vs. futures atomically) closes pure quote lags within **milliseconds to seconds**—firmly HFT/PTF territory, not 5–30 min alpha. However, **auction-cycle & dealer-inventory dislocations** between OTR cash and off-the-run CTD futures persist over 15–60 min windows (especially around 13:00 ET auctions and 15:00/16:00 ET closes).
  - **Ultra vs. Classic (`TN` vs. `TY` via `TEX`; `UB`/`WN` vs. `US`/`ZB` via `BOB`):** `TY` delivers ~6.5–7.75Y notes while `TN` delivers ~9.5–10Y notes; `US` delivers 15–25Y bonds while `UB` delivers 25Y+. Because `TY` and `US` absorb disproportionate directional/macro CTA and dealer-hedging flow while `TN` and `UB` anchor specific 10Y/30Y OTR duration buckets, localized flow imbalances create temporary micro-slope dislocations (`7s10s` proxy in `TEX`, `20s30s` proxy in `BOB`) that revert on a 5–30 min horizon without touching cash markets.
- **Concrete Testable Signal / Design Idea:**
  - **Ultra-vs.-Classic Flow-Conditioned Reversion (`TEX` = `TY` vs. `TN`, `BOB` = `US` vs. `UB`, 5–30m):** Track DV01-matched yield spread $s_t = y_{\text{TN}} - y_{\text{TY}}$ (and $y_{\text{UB}} - y_{\text{US}}$) minus its trailing intraday fair level implied by adjacent tenors (`FV`, `US`). When a one-sided block/aggressor imbalance in `TY` (or `US`) pushes $|z(s_t)| > 1.8$ without matching flow in `TN` (or `UB`) or macro news, fade the dislocation via CME ICS `TEX` or `BOB` over 10–30m.

---

### A5. Swap Spreads & SOFR Futures (`SR3`) as Signals for Treasuries

- **Source / Citation:**
  - CME Group & Eris Innovations — *Eris/Treasury Swap Spreads ICS (2Y, 5Y, 7Y, 10Y)* and *CME Portfolio Margining*.
  - BIS Quarterly Review / *Risk.net* (2023–2026) — Negative swap spreads, hedge fund swap-spread arbitrage rotation, SLR/balance-sheet constraints, and corporate issuance hedging.
- **URL:**
  - CME Eris/Treasury Swap Spreads: [cmegroup.com (grounding link)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHl_ZjCLIUB1NOnLKm-9azpwCIctBRwqVL1-xd_zP-glcsV5Gm6dxA6MFv1j7vJddMxzK-qUgWf_qJ2l8MMs7Turm8qH2aunGywAcMw6RnLq17dz_mFGaO1xOJnyFxrPf4HKJ6z_5jwYvVbpossh3VkVQ==)
  - Eris Swap Spreads Implied Liquidity & Portfolio Margining: [erisfutures.com (grounding link)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQE0HoQ6dC0YYc_znzbaK2TbX0eks4plFLt3UfFA3q1S3ZJZdbsY5huF6LHwr7W89tYgCf6TZidtuTkNuq2K0MDNJmA0olCmPs2t46DVgLWnYnOL057m)
  - Risk.net corporate issuance & swap spread volatility: [risk.net (grounding link)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGh0oIZiiq7T_oLMRg9LAOcD_aDQu_JGlQPTHviwLTAB3Ub4lL3jDAIhHDv7S5MGhsdo7x6E-805HBBvDZ3zJ5S16OPFTctE9I0gH2G9aQ2Ya6Rm9sqqDDwVGk-vOOes71xs-3AfWUyltaaHJ8-19HLoJjzF-IubQ1yjk1Lvg_rf-7TVfp7NRqgbqogn9iXLkD8)
- **Date:** 2023–2026.
- **Status:** `snippet-only`
- **Key Takeaway:**
  - **Asymmetric Lead-Lag Across the Curve:**
    - **Front-end (0–3Y):** 3-Month SOFR futures (`SR3` whites/reds) lead `TU` (2Y) and short-end `FV` on Fed policy-path repricing and repo/funding stress.
    - **Belly & Long-end (5Y–30Y):** Treasury futures (`FV`, `TY`, `US`, `WN`) lead long-dated `SR3` packs and OTC swaps on duration, fiscal supply, MBS convexity hedging, and corporate debt rate-locking.
  - **Futurized Swap Spreads:** CME's **Eris/Treasury Swap Spread ICS** (2Y, 5Y, 7Y, 10Y) links Eris SOFR Swap futures and CBOT Treasury futures in one CLOB with implied liquidity and portfolio margining—making swap-spread signals directly observable and tradable via `GLBX.MDP3` without OTC ISDA/swap-clearing infrastructure.
  - **Issuance/Supply Signal:** Heavy intraday corporate issuance hedging depresses Treasury futures faster than SOFR swaps, temporarily widening/tightening swap spreads intraday before dealer absorption reverts the technical concession.
- **Concrete Testable Signal / Design Idea:**
  - **Front-End `SR3` Strip $\rightarrow$ `TU`/`FV` Residual Lead-Lag (5–15m):** Construct the synthetic 2Y (and 5Y) SOFR par rate from the `SR3` futures strip (whites + reds). Regress $\Delta y_{\text{TU}}$ on $\Delta r_{\text{SR3,2Y}}$ causally over trailing 5 days; when `SR3` reprices sharply over 1–5m and `TU` lags (positive residual $e_t = \hat{\beta}\Delta r_{\text{SR3}} - \Delta y_{\text{TU}}$, $|z| > 1.8$), trade `TU` outright or `TUT` (`2s10s`) catch-up over $h \in \{5, 10, 15\}\text{m}$.
  - **Eris/Treasury Swap-Spread Dislocation Conditioner:** Track intraday changes in CME Eris/Treasury 10Y swap spread during corporate-issuance windows (09:00–14:00 ET); sharp Treasury cheapening vs. Eris SOFR swap without macro news flags technical supply hedging $\rightarrow$ mean-reversion long `TY`/`TN` vs. `FV`/`US` (fly) or vs. Eris swap future.

---

## GOAL B — Recent Literature, Blogs, Talks & Books (2023–2026)

### B1. Intraday US Treasury Microstructure, Order Flow & Relative Value (2023–2026)

1. **Fleming, M. J., Liu, W., & Nguyen, G. (March 2026; rev. Oct 2026)** — *Intraday Price Pressure and Order Flow Around U.S. Treasury Auctions*, Federal Reserve Bank of New York Staff Reports, No. 1188.
   - **URL:** [newyorkfed.org Staff Reports (grounding link)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEio1Htaw9DP72m3i3MyRcdryIPg92iAfdNTdnIgaPP-O5jw-GJDS-J3PHjW379UNFjBPUWn-9AdKtx81CJYxpDDZ7L_E8vwwKHiLs7YihfFbRayZTGVlhQn2sYtdj7gCgc26n_I7X2oVsLErp-zi--d1D_) | Archive: https://www.newyorkfed.org/research/staff_reports/index.html
   - **Status:** `snippet-only`
   - **Key Takeaway:** Using 33 years of intraday Treasury data, yields rise into the 13:00 ET auction and reverse afterward; **net order flow** accounts for the dominant share of this intraday price pressure, transmitting primary-dealer risk-bearing constraints into prices.
   - **Testable Signal:** **Auction-Tenor Fly Inverted-V (RV):** On 2Y/3Y/5Y/7Y/10Y/20Y/30Y auction days, trade the auctioned tenor cheapening inside its PCA-neutral butterfly (e.g., short belly into 13:00 ET when pre-auction OFI is negative, then flip long belly post-13:00 ET over 15–60m, conditioning size on auction tail/stop-through and post-auction OFI turn).

2. **Dobrev, D., Kim, J., Liu, E. X., & del Giudice Rodriguez, M. (Nov 3, 2025)** — *Order Flow Imbalances and Amplification of Price Movements: Evidence from U.S. Treasury Markets*, Board of Governors *FEDS Notes*.
   - **URL:** [federalreserve.gov FEDS Notes (grounding link)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEdAuvMFfNpFMKvtOJ57xrM5ofPU-t3HdxPFUzPqZ_nASNl0gSKz3k6T4kd4P9QRjNavPrr77L2dxL6EtF437ccJ3PWhbnCRmqefYH6VzvK5Zu_U4Gs5K0J_CF-VUZWHlm2Vo6F97CJ5zWC44MpablpXbX9vQgTGT-rFFLH4WmYPNC30OuGwGVou64RXYLfTk3dRn3M8Ma4hWz_b8g5xDmdVb6bihGDJs4Qr1rU74-ny2R9u0iq2OshTgcoBFIEwiifukkyT7meNT6c6ZjiEcascFPZNBjpGMlksg==)
   - **Status:** `snippet-only`
   - **Key Takeaway:** Analyzes intraday electronic OTR cash and Treasury futures data (including April 2025 tariff turbulence) and documents "liquidity mismatch": volatility shocks simultaneously spike liquidity demand and evaporate LOB depth. Price amplification depends critically on **directional OFI interacting with depleted depth**, not depth contraction alone.
   - **Testable Signal:** **Depth-Conditioned Cross-Strip OFI Interaction:** Replace raw OFI with $\text{OFI}_{\text{scaled},i}(t) = \text{OFI}_i(t) / \text{Depth}_{1..5,i}(t)^\alpha$ ($\alpha \in [0.5, 1]$). For RV curves (`TUT`, `NOB`), take $\text{OFI}_{\text{scaled,long}} - \text{OFI}_{\text{scaled,short}}$ to predict 5–30m curve continuation when depth is thin (bottom tercile) and fade when depth is thick and replenishment absorbs flow.

3. **Dyer, H., Fleming, M. J., Shachar, O., & Palash-Mizner, J. (2024–2026 series)** — *Month-End Trading Concentration & Index Strike-Time Dynamics in U.S. Treasuries*, NY Fed *Liberty Street Economics*.
   - **URL:** [newyorkfed.org LSE (grounding link)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQE7YHPfg7Ym9mJBwu4603YaY6xFXsJaB52DKyFHu3spzKG_xRAqy3PDev58ja3kpls6whxMWvwUCmSP5Dx-Rkyl6YZNoUiSxgs4wTnbINUi1zG3klryiGpR7kJtsm7dn8V9lqQUix6Rk_k2M31dyorxDXE79XwSia09AdTq91i9kXbvPYmljefRPYw=) | Category: https://libertystreeteconomics.newyorkfed.org/category/treasury/
   - **Status:** `snippet-only`
   - **Key Takeaway:** Month-end Treasury volume jumps 46–58% (and doubles in off-the-runs), paradoxically **improving** liquidity/lower price impact, and clusters sharply at the fixed-income index strike time (shifting in lockstep when Bloomberg moved its index strike from 15:00 ET to 16:00 ET).
   - **Testable Signal:** **Month-End Index-Extension Curve Flattener (`5s30s` / `2s10s`) into Strike Window:** On month-end days with positive index duration extension (especially quarterly refunding months), enter DV01-weighted flattener (long `UB`/`US`/`TN` vs. short `TU`/`FV`) 60–90m before the active index strike time (15:00 or 16:00 ET depending on sample date—must align to regime!), taking profit at the strike and testing post-strike give-back over 15–30m.

4. **Duffie, D., Fleming, M. J., Keane, F. M., Nelson, C., Shachar, O., & Van Tassel, P. (2023)** — *Dealer Capacity and U.S. Treasury Market Functionality*, NY Fed Staff Reports / BIS Working Paper.
   - **URL:** [newyorkfed.org (grounding link)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHF-tna9huUk8e4F3RP8b4G_nkFX7Q8bhxh9GYgIbbjvCIkcDFlOrTfxqEQHchSc8bOkIoz0D9HYhbx2oZq22ARp6wXbCGXMGqIWRVkf-mxrvtUKVZpGFa_PYs_5dQdwwnBoWT9tOHwK_GnTAWMIw==) | [bis.org (grounding link)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGOSsN9xt4PRtJfRcjgctGUFKZpUfAIJrEUPnIQ7my0B4S_JyEsuF_676_MM90Z7t4VzpvVvVrCEIFkzKNKXAz3cZ-OpOvvNGe7IR9ZOM7Hp4CgjpOE3hN6-kSgVZWRcwORWuheIy5brbDd4NIa_VigAwU85A16TIZDSW4yhcjzm8KCvadThgeOwp1yFCgGLOvbfAnXKz8lZe9mi7FnvA==)
   - **Status:** `snippet-only`
   - **Key Takeaway:** When primary-dealer balance-sheet utilization approaches capacity, Treasury liquidity nonlinearity accelerates—bid-ask spreads widen and off-the-run/CTD dislocations persist longer.
   - **Testable Signal:** **Dealer-Capacity Regime Conditioner:** Track weekly NY Fed primary-dealer Treasury inventory + SOFR–IORB / GC–SOFR spread as a slow state variable; in high-utilization regimes, widen RV entry thresholds ($|z| \uparrow$), extend target holding horizon ($15\text{m} \rightarrow 30\text{–}60\text{m}$), and apply higher impact penalty $\kappa_i$ in the optimizer.

5. **Barth, D., Beltran, D., Hoops, M., Kahn, R. J., Liu, E., & Perozek, M. (Oct 2025)** — *The Cross-Border Trail of the Treasury Basis Trade* (*FEDS Notes*), alongside **Glicoes, Iorio, Monin, & Petrasek (Mar 2024)** — *Quantifying Treasury Cash-Futures Basis Trades* (*FEDS Notes*) and **Monin (Jun 2026)** — *Decomposing Hedge Funds' U.S. Treasury Exposures* (*FEDS Notes*).
   - **URL:**
     - Glicoes et al. (Mar 2024): [federalreserve.gov (grounding link)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGUxcT0BP2_i7Vkc2ZJoGypYPG5U_jgcnPyuH3jc40Dk4FLNGLYdYeL8hHTPHi1UZ9gjwI_0wtKg4XxOHYHtoAgRF1MJMmpQ7zPpPS38wLlfQuLm9sEVqkKYVVk-wI-RoS91uVt-k6eTc-kdPxeTvEMKZ8F7E4Rv3bJVWo0DmBFfRWQ0DzTOVHDcuchh-W8GLhr005Zu9IWpWmdaIx5zB9JTZyLIBX2N1nXWA==)
     - Barth et al. (Oct 2025): [federalreserve.gov (grounding link)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFDooMuxzAMwD4SnphSwQ9B4D8uF9qC05VclCyc0_aSL2jxYDBgy8dI8NamBKHafXIh8NuAeVOaf5x-SoVuG4vOorbltUPCumK-fm1iSjvVTo0AQ2inWDu2vXNQkN8fen5NeYrqQF7rQpEHxgHIePZVTvEoDzmHCe1GxLTIZySrlJ-bcO3q1GXX-cG-V79SeNBZJ2YoDIExBqNO4bNu4xRVm-I6G1vtaEKqhVEaz5s=)
   - **Status:** `snippet-only`
   - **Key Takeaway:** Leveraged basis positions (~$830B by Sep 2025) and swap-spread books rely heavily on overnight/bilateral repo; CFTC leveraged-fund net short futures positioning tracks basis crowding with a lag and predicts fragility during funding or vol spikes.
   - **Testable Signal:** **Basis-Crowding Asymmetric Risk Gate:** Combine weekly CFTC Leveraged Fund net shorts per tenor (`TU`/`FV`/`TY`/`TN`/`US`/`UB`) with intraday realized vol and SOFR–GC repo spreads; when crowding is top-decile and vol jumps, flip from mean-reverting basis/calendar spreads to momentum/tail-protection (unwind cascades push futures rich vs. cash intraday).

---

### B2. Machine Learning on Limit Order Books (LOB) for Rates & Futures (2023–2026)

6. **Bodor, H. (Jan 2024)** — *Stylized Facts and Market Microstructure: An In-Depth Exploration of German Bond Futures Market* (`arXiv:2401.10722`); **Bodor, H. & Carlier, L. (May 2024)** — *A Novel Approach to Queue-Reactive Models: The Importance of Order Sizes* (`arXiv:2405.18594`); and **Bodor, H. & Carlier, L. (Jan 2025)** — *Deep Learning Meets Queue-Reactive: A Framework for Realistic Limit Order Book Simulation* (`arXiv:2501.08822`).
   - **URL:**
     - https://arxiv.org/abs/2401.10722
     - https://arxiv.org/abs/2405.18594
     - https://arxiv.org/abs/2501.08822
   - **Status:** `snippet-only`
   - **Key Takeaway:** Directly calibrated on tick-by-tick **sovereign bond futures LOBs** (Schatz, Bobl, Bund, Buxl—structurally analogous to `TU`, `FV`, `TY`, `US`/`UB`). Demonstrates that **order-size distributions and cross-queue dependencies** (modeled via Multidimensional Deep Queue-Reactive / MDQR neural point processes) govern impact and queue depletion in large-tick bond futures far better than queue-independent models.
   - **Testable Signal / Design Idea:** (a) **Size-Stratified MBO Queue-Depletion Feature:** Split CME `GLBX.MDP3` MBO order arrivals/cancellations into small vs. large (>p90) order-size buckets at levels 1–3; large passive replenishment with high aggressor prints signals absorption/reversal at 5–15m. (b) Use an MDQR-style queue simulator for realistic passive-fill backtesting on large-tick `TU`/`FV`/`TY` books.

7. **Cont, R., Cucuringu, M., & Zhang, C. (2023)** — *Cross-impact of order flow imbalance in equity markets*, *Quantitative Finance*, 23(10), 1373–1393.
   - **URL:** [arxiv.org (grounding link)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFMeb8aYLzTRX3pq-VRsZ9nJyV1Mt0I6kX-N_J7jVi5KU-84WIq2ASNcCeZdclZJq9mBrGmwzF2-a5DksCtsEA0QocXaHdAPqFZkQUerErmsm17Xx6uRw==) | [tandfonline.com (grounding link)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQE4lpfV2iUWwCdwRPRUMpD_pyeAsGQgiQp3CguYaZrZGWOw-ZzB0k1-xOIrH8gF4S7foo6gAerm9LEO6AmwqFOENdc5hrZCYIB3tGQRbP-u-fKA4GtqwVPtEPxh0wQK-orL5KdiI9DLqAjRK2yfxfQkm-mtkUif4w==)
   - **Status:** `snippet-only`
   - **Key Takeaway:** Integrating multi-level OFI (levels 1–5/10 via PCA or linear weights) strictly dominates top-of-book OFI. Crucially, while contemporaneous cross-asset OFI adds little once multi-level own-OFI is included, **lagged cross-asset OFI significantly forecasts short-horizon future returns**.
   - **Testable Signal:** **Multi-Level Cross-Tenor Lagged OFI (`ML-OFI_curve`):** Compute PCA-integrated 5-level OFI on `TU`, `FV`, `TY`, `TN`, `US`, `UB` (and `SR3`) over 1m/5m bars from `GLBX.MDP3` `MBP-10`. Predict 5–15m yield changes of each tenor—and curve differentials `2s10s`, `5s30s`—using regularized (Ridge/LASSO) lagged cross-tenor ML-OFI vectors.

8. **Kolm, P. N., Turiel, J., & Westray, N. (2023)** — *Deep order flow imbalance: Extracting alpha at multiple horizons from the limit order book*, *Mathematical Finance*, 33(4), 1044–1081.
   - **URL:** [repec.org (grounding link)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGorFSRXQO8k0XuRLYXwZ6w7j16ZVgr8h3ZNDb_rx5FBP1eAb7tEfUxnc92p9zy2iQrUq-vj0uuJm74Dir3tYZHcQ4wxq2eDOErxaFCEb93B7NW26rgsQjjbL43I0lEUgTKU3yXT48vnUZSovHYthW9YnmJBw==)
   - **Status:** `snippet-only`
   - **Key Takeaway:** Training neural networks on **stationary order-flow transformations** (multi-level OFI) rather than raw LOB price/size states achieves superior multi-horizon forecasting; predictability peaks around ~2 average price changes.
   - **Testable Signal / Design Idea:** **Stationary Multi-Horizon OFI Term-Structure Model:** Feed causal, volume-normalized 5-level OFI trajectories (in **volume/event-clock bars**, not raw LOB states) across the CME Treasury strip into a lightweight Ridge / temporal-CNN predicting a joint vector of forward yield moves at $h \in \{1, 5, 15, 30\}\text{m}$—giving the multi-period optimizer explicit alpha-decay rates $\tau_k$.

9. **Berti, L., & Kasneci, G. (Feb 2025)** — *TLOB: A Novel Transformer Model with Dual Attention for Price Trend Prediction with Limit Order Book Data*, `arXiv:2502.15757`.
   - **URL:** https://arxiv.org/abs/2502.15757
   - **Status:** `snippet-only`
   - **Key Takeaway:** Dual-attention Transformer separately attends across spatial (LOB depth levels) and temporal dimensions, outperforming CNN/DeepLOB baselines on longer-range LOB dependencies.
   - **Testable Signal / Design Idea:** Adapt dual-attention across **(tenor $\times$ LOB level)** spatially and 1m–5m bars temporally for the 8 CME Treasury futures contracts (`TU`..`WN`), strictly evaluated against linear Ridge/LightGBM baselines on stationary OFI features (and remembering recent LOB-ML critiques that denoising/feature hygiene often outweighs model depth).

10. **Nagy, P. et al. (Sep 2023 & Feb 2025)** — *Generative AI for End-to-End Limit Order Book Modelling (LOBS5)* (`arXiv:2309.00638`) & *LOB-Bench: Benchmarking Generative AI for Finance* (`arXiv:2502.09172`).
    - **URL:** https://arxiv.org/abs/2309.00638 | https://arxiv.org/abs/2502.09172
    - **Status:** `snippet-only`
    - **Key Takeaway:** Deep state-space models (S5) generate token-level MBO message streams preserving stylized impact and spread facts; `LOB-Bench` standardizes evaluation of counterfactual market-impact simulators.
    - **Testable Design Idea:** Rather than using heavy generative models for 5–30m alpha, use them (or lighter queue-reactive surrogates) to stress-test **market impact and adverse selection** of passive limit orders vs. crossing the spread in `TU`/`FV`/`TY`/`TN` during backtests.

---

### B3. Signal Combination, Multi-Period Portfolio Construction, Books & Practitioner Talks (2023–2026)

11. **Ramachandran, B., Iyer, S., & Jain, S. (Sep 2026)** — *Multiperiod bond portfolio optimization with transaction costs using a Markov Decision process*, `arXiv:2609.38765`.
    - **URL:** https://arxiv.org/abs/2609.38765
    - **Status:** `snippet-only`
    - **Key Takeaway:** Couples Dynamic Nelson-Siegel (DNS) yield-curve factors with VAR dynamics inside a finite-horizon MDP under proportional transaction costs, curbing mark-to-market drawdowns far better than static single-period mean-variance optimization.
    - **Testable Design Idea:** Parameterize intraday covariance and curve-factor alpha forecasts in a low-dimensional **DNS/PCA state space** (Level, Slope, Curvature + idiosyncratic residuals) inside a cost-aware multi-period optimizer so turnover penalties naturally exploit cross-tenor substitution (`TY` vs. `TN`, `FV` vs. `2s10s`).

12. ***Integrated Prediction and Multi-period Portfolio Optimization (IPMO)* (Dec 2025)** — `arXiv:2512.11273` *(authors not shown in search snippet)*.
    - **URL:** https://arxiv.org/abs/2512.11273
    - **Status:** `snippet-only`
    - **Key Takeaway:** Critiques two-stage "predict-then-optimize" pipelines where high-IC but fast-decaying signals generate excessive turnover; introduces a differentiable convex optimization layer (via mirror-descent fixed-point differentiation) to train return predictors end-to-end against multi-period net-of-cost utility.
    - **Testable Design Idea:** In the signal-combination layer (`alpha_i = sum b_ik z_k`), test adding a **turnover-aware loss penalty** (or end-to-end net-Sharpe differentiation across a CVXPY/Clarabel QP layer) so fast 5m LOB features are automatically down-weighted relative to slower 30m RV/auction signals when crossing costs rise.

13. **Roncalli, T. et al. (Amundi Investment Institute, updated 2025/2026)** — *Multi-Period Portfolio Optimization* & **Goldman Sachs Asset Management** — *How to Combine Investment Signals in Long/Short Strategies*.
    - **URL:**
      - Roncalli / Amundi: [thierry-roncalli.com (grounding link)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHVQyqckdLGZxaSEKhlZQGwUNA2pxnswRu9mBtbwk44fbmpVNJ5oZvWa22P_MTuE2smODFGA4e75_Pwo1IDl9j5OL-zygEmnbMCX5Dl0ltptsDQIso5P6do-Ss38xyNykGi7cUivsMykd4bZ-_JVfM-QgVRqrkGg6Qh6_BLGyaCEVEn3je9cg==)
      - GSAM Signal Combination: [gsam.com (grounding link)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQG00j3MGygpE0dAV_lYzpUSvEQSe2tTcx_XhzGJUVPI4bAjrVe7cd05FDdtK0MVU2Z4ypNfzkC1IOgsw6xZ7sMOWy5zVsvikHNDw1x3m4inQX5JKaJR94lbaxFVgRTuS0yUSn8fx5RdBfgmlomHasIA0GZDFxJ0BhCPtuWKgvFsBMPvftubH51RFicGMSyrCSsvN596T374i8KqM3_3W4rGHRT_hmtMpFwAxISZ2zExZkPtJnCTPOchAA8kNYXPHWFv5g==)
    - **Status:** `snippet-only`
    - **Key Takeaway:** Roncalli formalizes scalable ADMM / block-coordinate-descent solvers for Gârleanu-Pedersen trading trajectories under path-dependent constraints; GSAM contrasts **Mixed** (combining separate signal portfolios) vs. **Integrated** (combining alpha forecasts into a single optimizer), highlighting that Integrated wins heavily when signals have overlapping turnover and differing transaction-cost hurdles across fixed-income factors.
    - **Testable Design Idea:** Run a clean A/B backtest comparing (a) **Mixed** (separate outright, curve/fly, and basis sub-books blended by volatility budget) vs. (b) **Integrated** (single DV01-space multi-period QP netting opposing trades across books before paying spread). Track net Sharpe and cost-savings from internal crossing.

14. **Key 2025–2026 Books:**
    - **Paleologo, G. A. (April 2025)** — *The Elements of Quantitative Investing*, Wiley. [wiley.com (grounding link)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQENlku1sdliHps2lq8614NVSQ5XHGHZ85GkmEU44BWodJ4A0lrQO9uN0tgq9IMRkzQiRX4zjnbmj9d2FtvLtrGsvrsAMe2OI91vV3dUJ6tCRU8dquPizxWJFvCnGUU6mHYM5QjFJL_FM65r9o1QBprfDscddTtoSfUHHUIjPDCi9-8vCkzZ9c56PveXpmSElglMLNZ3DFtWrMgMeR0BHsgP0OkRgY0Fe_xB) (`snippet-only`). *Takeaway:* Modern pod-shop blueprint for factor neutralization, PCA risk modeling, alpha decay, and transaction-cost-aware sizing. *Design idea:* Enforce explicit factor-neutralization (PC1/PC2 hard bounds) and separate alpha attribution by signal family + residual risk budget.
    - **Palomar, D. P. (2025)** — *Portfolio Optimization: Theory and Application*, Cambridge University Press. [portfoliooptimizationbook.com (grounding link)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGErHd303LG-FXimUiTYndLKvJXzuKg9Qhxi9myF86W9rz01c01gCiLGePF1-Dngc76iFUvRKDnhYUp654n9plokhFV9CAxolg-26204mBEx-5z89M3OONfLFRAQA==) (`snippet-only`). *Takeaway:* Heavy-tailed covariance estimators, robust convex optimization, and statistical-arbitrage/pairs-trading formulations with Python code. *Design idea:* Replace sample covariance with Student-$t$ / heavy-tailed shrinkage EWMA for intraday Treasury yields (which exhibit extreme kurtosis around news/auctions).
    - **Huggins, D., & Schaller, C. (2025/2026, 2nd Ed.)** — *Fixed Income Relative Value Analysis: A Practitioner's Guide to the Theory, Tools, and Trades*, Wiley. [wiley.com (grounding link)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEAwj0Z8iXQtpypLmnpHZ6i8b6ejQR8K0PWOer29K0IILPeVT18NEd8V_aThkYUHtvRyjSp_7guLjZj8Og-lijtbZSV3zIudt7ZpkSnR47ZWd9IWdfoF1dSgl0A2oxptiglozp-c_QXJrozu7_zS-GddCJDhih23cL8v8jQ5qWI9eaLmocyheZTiwAdw1sI0Vu8QM5Jb9V-Ff_s8mt_lRymQaFNE5T1VHDUdJINaxn0slkfTQjrWXx83y9Gl8B9CDLcjmmmOeUPKDM1x5tq9i0NXgrwUUfjNPF_bKyaXREITUr_ccHdWwupJ2NG92mcJdWsxw==) (`snippet-only`). *Takeaway:* Updated practitioner bible for the post-LIBOR SOFR era covering curve spline fitting, PCA butterflies, futures delivery optionality, and SOFR swap spreads. *Design idea:* Adopt its SOFR-era invoice-spread and spline-residual methodology as the reference baseline for cash/futures RV pricing.

15. **Practitioner Blogs, Podcasts & Industry Notes (2023–2026):**
    - **Man Institute** (2023–2026 commentary on Treasury basis leverage & macro RV): [man.com (grounding link)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHgZ7INp8Coe6H8uZMiQWhwvqZGa5i3pbEp6vTldUAaDd6rpbCwsR-cTNjjDNCxum9LzIgXPBocRtzs6SbBrtrzeM-oilpFXl7e66s_AAMkgT_22ZiJY0JYpaGddR8BNqlVq4kpKhWERVbp2CQNnrso-qhIo0hAsX3o) (`snippet-only`).
    - **JPMorgan *Back to Basis* Podcast & *Risk.net* Rates Coverage (2024–2026):** [youtube.com (grounding link)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGnaV-szx0ZvPC5A0bE3vKuBeEPTEoFAMhXlGoRUIdD-HsmnDt4mEaMPJs-Svo6t5Vpa1_gcl_g6y4vw3HNIPQbyHR8mYMirnjoj8C4sJ2sD0P5F3XGOXRmzOYiNMSgv_HI) | [risk.net (grounding link)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQF3cFsOW6Rdkr_k9B7TMREoSHd4gEGG6DDAIpHLmVyCt6kIcvY__hu9nbL-H-KJjE-CboFMAvgNcLVtiySYzKLyW8TSAYk2ObjdR4ENDSgSLAp7vxr93x7V1RsoGVmVj8ezEzNBc4yCegTx5qUH6ZI0ze7HgeIZacmckVRFeNeY75agHbpCyCSkCHQ8FOWEnkZRhg==) (`snippet-only`).
    - **Takeaway & Design Idea:** Track the rotation of RV capital between cash-futures basis and SOFR swap spreads as repo rates and SLR rules shift; use quarterly dealer-balance-sheet / turn-of-quarter dates as explicit calendar flags in the basis and swap-spread books.

---

## GOAL C — Concrete Data Vendors & Datasets

All pricing/access items below are **`snippet-only`** and reflect approximate 2025–2026 published or market-standard tiers; institutional exchange fees vary by entity/redistribution status.

| Vendor / Dataset | URL | Date / Coverage | Approx. Cost & Access | What It Enables | Concrete Research / Signal Design Use |
|---|---|---|---|---|---|
| **Databento (`GLBX.MDP3`)** — CME Globex MDP 3.0 (MBO, MBP-10, TBBO, Trades, OHLCV) | https://databento.com/pricing ([grounding link](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHVG3o7gcu-eKhDS-Hd-6Iszl2acl_7O2OnlJ0oxOQjgBrRGCqpYPbpIhqxKMVbxjz1dLdJrANtPlNneUVx5WELKalR6Z0RZyQGIPQ2VstyL1cR)) | May 2017–present (MBO) | **Historical:** Pay-as-you-go per uncompressed DBN GB ($125 free credit; programmatic `metadata.get_cost()`). **Live:** Standard **$199/mo** (Plus ~$1,750+/mo, Unlimited ~$4,500+/mo) + pass-through CME exchange fees (~$36.50/mo non-pro; higher for pro non-display). Self-serve API. | Nanosecond-timestamped full-depth futures LOB for `TU`, `3Y`, `FV`, `TY`, `TN`, `TWE`, `US`, `UB`, `SR3`, **CME ICS spreads (`TUT`/`NOB`/`FYT`/`TEX`/`BOB`)**, calendar rolls, and **Eris SOFR Swap futures**. | Primary backbone for **multi-level OFI**, **depth-conditioned flow**, **size-stratified MBO queue depletion**, **SR3 $\rightarrow$ TU lead-lag**, **Ultra vs. Classic**, and **roll-window spread** signals—plus exact top-of-book depth & spread for G4 cost stress-testing. |
| **CME DataMine — Futures MDP 3.0 MBO / BBO** | [cmegroup.com / atlassian.net (grounding link)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHj5lumQRcjURevxUIhoMBzUaEDMxGnk54Vfs08RJNa8HLQnrM0gF2lW3OE1clr-eDrvvLyDpiRpfxZr_oyJJGdgHqi63uoSlW4A_OZxrnWFqwJgYE6eDo-_hiiC_yOcLTgR_GJw0lNd2Zaz2LY83n9FE8NjLDXF8eklbmKKNxBEmfk8aI=) | Multi-decade BBO; 2017+ MBO | Enterprise / bulk historical purchase (typically **$thousands to $tens of thousands/year** depending on product slice and depth; direct exchange licensing). | Official exchange-certified PCAP/SBE historical archives, deep pre-2017 history, and audit-grade compliance. | Spot-check validation (G0 second source) against Databento; pre-2017 regime stress-testing (e.g., 2013 taper tantrum) if budget permits. |
| **BrokerTec via CME DataMine** — *BrokerTec U.S. Treasuries* (TOB, DoB-5, MBO, Repo, *Chicago Data Offering*) | [cmegroup.com (grounding link)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEGKW7MgRdN8IK91yMCbx3YemwzTvm_p8ne8LWa9kLnk8hlSSL8XnYa-A4THXcob6U8zJfILOpDpNrRZ3Jla_qTVJ-UgUJTJk-JdV8jgFnwWPVk2xWK8B7CYJUpT3rf1xZLDyd0v-_sHD1xZoVM) | Multi-year OTR cash (2Y–30Y) + Repo | Institutional only (corporate email + CME/BrokerTec market data agreement; high fixed-income venue fees, typically **$tens of thousands/year**). | Microsecond OTR cash Treasury CLOB at 1/16th of 1/32nd tick precision, Top-of-Book / 5-level Depth / MBO, plus Repo & BrokerTec RV Curve prints. | Required for **true cash OTR flies (`2s5s10s`, `5s7s10s`, `5s10s30s`)**, **cash-vs.-futures basis** & **OTR-vs.-CTD auction dislocations**, and verifying cash-market half-spreads/depth. |
| **Bloomberg Intraday (`BLPAPI` / `B-PIPE` vs. Bloomberg Tick History)** | [bloomberglp.com (grounding link)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQH_DuffpYAPdhNrqfLOG8-y87YoOz95Ivg3VwGjffVLLG4ZsTR1_Eq7GAZhuBixr6YZckd0cUMTdQwMVTHzu7lTEuRm5PHhCm-MV_Kn4x5L58J8ZiOTSjkZt_225dnS9KpnkytycXwaXkCmiNomxfMl0O5ZV18qvUJbPPZdTVC0sZWv8arrOZwj) | Terminal/B-PIPE: **rolling 140 business days (~6 mo)**; BTH: multi-year | Terminal ~$25k–$30k+/yr/seat (desktop BLPAPI); B-PIPE & BTH are enterprise add-ons ($tens–hundreds of thousands/yr). | Composite cash UST pricing (BGN/CBBT), **CTD baskets, conversion factors, daily DV01, gross/net basis, IRR, WI yields**, OTC SOFR swap curves, and economic surprise consensus (`ECO`). | **Not** viable as a multi-year tick backtest store via standard BLPAPI due to the strict **140-business-day cap**; instead, use Bloomberg for daily **CTD/CF/DV01 reference tables**, WI auction yields, and live capture into local ClickHouse/kdb+ if already licensed. |
| **LSEG Tick History** (formerly Refinitiv / TRTH) | [lseg.com (grounding link)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQG1LFMvC_WG-_f8eZCECLY7f8LH-TMwofHBNqQYiNejC_p4J8DI2rM1C95VQ_L4A17jGUPRLtHb98fJHyDP9V7p6kTu1Tz9yDLlkBpBIBrn3I5U9-8hVZT_J4d8y3l-8T6JDyGhrHLAZixl6Co0KbiM7QK1-CJRNgVN0MWx3Sm4d1Gv7X-N5TeA4A5QRL_zq371O96C9iJYozK8dITjXKIOT73osU05QhiB1kdFEZSebeILSptunpzTdApa4t9oSIRzlfaJM9mGp_pNVW2C7A==) | Back to **1996** (multi-asset) | Custom enterprise annual contract (typically **$tens of thousands+/year**; delivered via AWS/GCP cloud, DataScope Select, or API). | Deep multi-decade cross-asset tick archive: CBOT futures, BrokerTec/Tradeweb cash composites, OTC SOFR swaps, FX (`USDJPY`), Bund (`FGBL`), and equity futures (`ES`) on synchronized timestamps. | Unlocks long-sample regime robustness testing (G3 across full rate cycles) and cross-asset/swap-spread research under one unified schema. |
| **U.S. Treasury Fiscal Data API** (`auctions_query`) | https://api.fiscaldata.treasury.gov (`/v1/accounting/od/auctions_query`, `/v2/accounting/od/record_setting_auction`) ([grounding link](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEstcjfIgcQeZKIV0m-YQ0b5Xk-AxFT95U2pFVpujB3cPSBdSXO11bEPwLROeho_Lt6GSRb0kSm4HredcxhK-Zx84XYXVaARZm9DYJckIB0Ef1N0FrfMf7R1Bw0B7zyulGMmt-2x-aGNVsr-UHMvAbp4LCr7Q==)) | Historical & ongoing official auctions | **Free**, public domain, no API key required (throttle batch calls to avoid 500s). | Official auction dates, issue CUSIPs, high yield, bid-to-cover, primary dealer / direct / indirect allotments, offering sizes, reopening flags. | Essential for **auction-day inverted-V RV flies** (Fleming-Liu-Nguyen 2026), exact CUSIP/maturity tracking for **CTD basket construction**, and event-window masking at 13:00 ET. |
| **FRED API** (Federal Reserve Bank of St. Louis) | https://api.stlouisfed.org/fred ([grounding link](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHbvtnEka7X2XIXDK2AgOlwXGPJNJZ4WvCt9VYVdfy8oorQL0Hbb1quQcJU6cb1oRgoAECOXIQ0zroEso9OJ-0eATYcxKHIwQuZAnO3aKsn7_Gr-ALRKrogVQNalSWy63R6oiumu2T0d3PPPpbD3Mvfy0kk5_fMJbx1vf9GVZVc0cj_1uaMIBb-xgNAYA==)) | Multi-decade daily/weekly macro & rates | **Free** (free API key; strict **120 requests/min** limit). | Daily SOFR, TGCR, BGCR, EFFR, IORB, H.15 CMT yields, breakevens, VIX, and macro release series. | Free backbone for **SOFR funding benchmarks**, **repo-spread regime conditioners** (`SOFR - IORB`), and daily curve/vol context. *(Pair with free NY Fed Markets Data API for primary-dealer stats and daily SOFR/repo percentiles.)* |
| **Economic Calendar APIs: Trading Economics & Econoday** | [tradingeconomics.com (grounding link)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHpaDrgc6vrhBHuz3rQSpfp7mH2Vhs_3xsXA4yMEDvlZ_30wftSaEgQLnwIyomAhKXDVh5hMytIPoUo3nHGb73CUX69pb7f95jhIkK-VxoY9mqoXDWfziDc9UqQg9pnsyUkMA==) \| [econoday.com (grounding link)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQE4TQDUxz5oDTbvWnkMkMldPBoxA4jrUPihQzMlNZft5Ipm3c9oPS_p78LXDPJw7bD4zbu5OPNcSjX46evKLFXzQDSjAYoBGo3sKMlZ1_gRtLsHv6XkioIwzgbHoAZQt1ZG3-6EoRB_6MrgJQ==) | Historical + real-time macro releases | **Trading Economics:** ~$199/mo+ tiered API plans. **Econoday:** Custom institutional quote (no public self-serve pricing). | Exact timestamps, consensus forecasts, actuals, and revisions for Tier-1 releases (CPI, NFP, FOMC, PCE, Retail Sales, ISM). | Mandatory for (a) **event-bar tagging/masking (`[-5m, +30m]`)** to protect PCA flies from covariance breaks, and (b) **standardized macro-surprise** conditioning for post-release curve continuation (`2s10s`) signals. |

---

## (1) Top-10 Intraday RV Signals Ranked by Expected Robustness Net of Costs (5–30 min)

Ranked strictly for a **5–30 minute** desk (excluding sub-second HFT cash-futures quote latency arb) by: *(empirical/structural mechanism strength) $\times$ (survival after spread, fees & 1.5$\times$ slippage) $\times$ (execution practicality without leg risk)*.

| Rank | Signal Name | Target Structure & Horizon | Economic / Microstructure Mechanism | Preferred Execution Venue | Main Cost / Falsification Check |
|---|---|---|---|---|---|
| **1** | **Depth-Conditioned Cross-Tenor Multi-Level OFI (`ML-OFI_curve`)** | DV01-weighted `2s10s` (`TUT`), `5s10s` (`FYT`), `10s30s` (`NOB`); **5–15m** | Cont-Cucuringu-Zhang (2023) lagged cross-asset ML-OFI + Dobrev et al. (2025) liquidity mismatch: order flow scaled by thin top-5 depth propagates unevenly across tenors. | CME Globex ICS (`TUT`, `FYT`, `NOB`) | Must retain $\ge 70\%$ IC at +5s delay (G2) to prove it is not latency alpha. |
| **2** | **Auction-Day Inverted-V Curve / Fly Concession & Reversal** | Auction tenor inside PCA/DV01 fly (e.g. `5s7s10s` on 7Y day, `2s5s10s` on 5Y day, `5s10s30s` on 10Y/30Y day); **15–30m** (pre- & post-13:00 ET) | Fleming-Liu-Nguyen (2026, NY Fed SR1188): primary-dealer balance-sheet underwriting pressure drives concession into 13:00 ET and mean reversion post-auction; neutralized in a fly to strip macro direction. | CME ICS pairs or BrokerTec RV Curve | Separate pre-auction concession from post-auction tail surprise; check non-refunding vs. refunding months. |
| **3** | **Front-End `SR3` Strip $\rightarrow$ `TU`/`FV` Residual Lead-Lag (`2s5s` / `2s10s`)** | `TU` vs. `FV` / `TY` (`TUT`); **5–15m** | Policy-path repricing and repo/funding expectations hit STIR (`SR3` whites/reds) first; `TU` and short-end curve catch up over minutes. | CME `TU` outright or `TUT` ICS | Verify stability outside 08:30 ET macro prints and across both hiking/cutting and on-hold Fed regimes. |
| **4** | **Month-End Index-Extension Curve Flattener into Strike Time** | DV01-weighted `5s30s` (`FOB`) / `10s30s` (`NOB`) / `2s10s` (`TUT`); **30m** into strike + **15–30m** post-strike | Dyer-Fleming-Shachar (2024–2026): passive index trackers buy long duration into the month-end strike (15:00 $\rightarrow$ 16:00 ET regime shift), with improved liquidity lowering execution cost. | CME ICS (`FOB`, `NOB`, `TUT`) | Explicitly test pre- vs. post-Bloomberg strike-time change; verify statistical power given ~12 obs/year (treat as calendar overlay). |
| **5** | **Ultra-vs.-Classic Dislocation (`TEX` = `TY`–`TN`, `BOB` = `US`–`UB`)** | `TY` vs. `TN` (`TEX`), `US` vs. `UB` (`BOB`); **10–30m** | CTA/macro hedging flow concentrates in classic `TY`/`US`, temporarily pushing the micro-slope (`7s10s` / `20s30s`) away from fair value relative to adjacent tenors. | CME ICS `TEX`, `BOB` | Control for CTD switch proximity and calendar-roll weeks when classic vs. ultra baskets diverge structurally. |
| **6** | **Roll-Window Calendar-Spread Deviation vs. Fair Carry** | Front–back quarterly calendar spreads (`TY`, `FV`, `US`, `UB`, `TN`) during `[FND-10bd, FND-1bd]`; **15–30m** | Asymmetric institutional roll flows (long asset managers vs. short basis funds) temporarily distort calendar spreads from forward-SOFR carry; ultra-tight $\frac{1}{4}$ of $\frac{1}{32}$ tick keeps costs minimal. | CME Calendar Spreads (with DV01 tail) | Strict roll-window gating; verify no P&L leakage from contract-switch splicing (G0). |
| **7** | **Curve-Beta Shock Catch-Up (Level-Conditioned Slope Reversion)** | DV01-weighted `2s10s` (`TUT`), `5s30s` (`FOB`), `10s30s` (`NOB`); **15–30m** | Fast non-event level moves cause temporary over/under-reaction in curve slope relative to its causal rolling beta to `TY`; reverts as cross-tenor arbs rebalance. | CME ICS (`TUT`, `FOB`, `NOB`) | Must **exclude** Tier-1 macro event windows where slope-beta genuinely breaks/trends. |
| **8** | **Post-Macro Policy Surprise Curve Continuation (`2s10s` / `2s5s`)** | `TUT` (`2s10s`) & `TU–FV`; **10–30m** starting +2–5m post-release | Standardized CPI/NFP/FOMC surprises trigger multi-minute institutional repricing of policy path vs. term premium; entering *after* initial 1–3m spread blow-out captures cleaner drift. | CME ICS (`TUT`) | Report event vs. non-event separately; stress-test 2$\times$ wider post-release spreads and partial fills. |
| **9** | **Swap-Spread Technical Supply Fade (Eris SOFR Swap vs. Treasury)** | 5Y/10Y Eris/Treasury Swap Spread ICS (or `FV`/`TY` vs. `SR3` strip); **15–30m** | Corporate issuance rate-locks and MBS convexity hedging hit Treasury futures harder than SOFR swaps intraday, creating transient swap-spread cheapening that reverts post-pricing. | CME Eris/Treasury Swap Spread ICS | Liquidity in Eris swap futures is thinner than CBOT Treasury futures—strictly cap size vs. top-of-book depth (G4). |
| **10** | **Causal PCA-Hedged Butterfly Reversion (`2s5s10s`, `5s10s30s`)** | PC1/PC2-neutralized `TU–FV–TY` & `FV–TY–US`; **30m** (stretching to 60m) | Mean reversion of idiosyncratic PC3 curvature dislocations when $|z| > 2.2$ and OU half-life $\in [15\text{m}, 180\text{m}]$. Ranked #10 because PC3 is only ~1–3% of variance while paying **3-leg costs**. | BrokerTec RV Curve (cash) or paired CME ICS | High risk of dying at G4 (economics); enforce strict no-trade band ($\mathbb{E}[\alpha] > 1.5\times\text{cost}$) and flat-book macro circuit breakers. |

---

## (2) Recommended Minimal Data Stack to Start

Start with a **futures-first, cash-metadata-assisted stack** so you can build, validate, and pass G0–G6 on **8 of the Top-10 RV signals** within weeks for under ~$500–$1,500 initial spend, before committing to $tens of thousands/year for BrokerTec/LSEG cash tick feeds.

### Phase 1: Minimal Viable Research Stack (Day 1 — Futures RV + Macro/Auctions)
1. **Databento (`GLBX.MDP3` Historical — Pay-As-You-Go):**
   - **Schemas to pull first:** `MBP-10` (10-level order book) + `Trades` (or `TBBO`) + `Definitions` for `TU` (`ZT`), `FV` (`ZF`), `TY` (`ZN`), `TN`, `TWE`, `US` (`ZB`), `UB`, `SR3`, plus **CME ICS spreads (`TUT`, `FYT`, `NOB`, `FOB`, `TEX`, `BOB`)**, front/back calendar spreads, and **Eris SOFR Swap futures**. Pull `MBO` initially only on a 3–6 month pilot slice (e.g., `TY` + `FV`) to test whether size-stratified MBO beats `MBP-10` before paying for multi-year MBO GBs.
   - **Cost:** $125 free credit to prototype; roughly **$300–$1,500 one-time** for 2–5 years of `MBP-10`/`TBBO`/1m-bar derivatives depending on depth/symbol scope (verify exact quote via `metadata.get_cost()` before downloading). Add **$199/mo Standard + ~$36.50/mo non-pro CME fee** (or applicable pro fee) only when moving to live paper trading.
2. **U.S. Treasury Fiscal Data API (`api.fiscaldata.treasury.gov` — Free):**
   - Pull full historical & upcoming auction schedule, CUSIPs, maturities, sizes, and results (`/v1/accounting/od/auctions_query`). Enables auction-day RV flies, 13:00 ET event flags, and building your own eligible-deliverable basket + conversion-factor calculator in Python (QuantLib).
3. **FRED API (`api.stlouisfed.org/fred` — Free) + NY Fed Public Market Data / CFTC TFF (Free):**
   - Daily SOFR, TGCR/BGCR, IORB, H.15 yields, VIX, and weekly CFTC Leveraged Fund positioning for funding/regime conditioners and roll fair-value carry.
4. **Trading Economics API (Starter tier, ~$199/mo — or pull 1-month historical snapshot for backtest):**
   - Exact timestamps + consensus/actuals for Tier-1 US macro releases (`CPI`, `NFP`, `FOMC`, `PCE`, `ISM`, `Retail Sales`) to enforce strict `[-5m, +30m]` event masking and build standardized surprise signals.

- **Phase 1 Unlocks:** Signals **#1, #2 (futures fly proxy), #3, #4, #5, #6, #7, #8, #9, #10 (futures fly)** — all on a unified, nanosecond-aligned, low-cost infrastructure.

### Phase 2: Institutional Upgrade (Once Phase 1 Signals Reach `combinable`)
Add **only** when expanding into **cash OTR flies (7Y/20Y points)** and the **true cash-futures basis book**:
1. **BrokerTec U.S. Treasuries via CME DataMine** (`DoB-5` or `TOB` + `Repo` / *Chicago Data Offering*) for exact cash OTR mid-prices, spreads, and depth (replaces futures-proxy cash yields).
2. **Bloomberg Terminal (`BLPAPI` daily reference + live capture into local DB) or QuantLib + Treasury CUSIP master** for authoritative daily CTD baskets, conversion factors, WI auction yields, and OTC SOFR swap curves (never rely on BLPAPI's 140-business-day tick cap for multi-year backtesting).
3. **LSEG Tick History** (optional enterprise expansion) if you later add multi-decade cross-asset tick validation (`FGBL`, `USDJPY`, `ES`, OTC swaps) back to pre-2017 rate cycles.
