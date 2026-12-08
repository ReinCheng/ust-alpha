# Gap scan of untested US Treasury and STIR signal ideas (2026-12-07)

Scope: tradable instruments are CME Treasury futures (ZT, Z3N, ZF, ZN, TN, ZB, UB), cash Treasuries, SOFR futures (SR1, SR3) and Fed funds futures (ZQ) only. Options are not tradable (option data may be an input only). Foreign bonds and desk client flow are out of scope.

Target: build a book of many uncorrelated sleeves toward annual Sharpe 2–3. Each sleeve must pass development (2010-06..2018) and validation (2019–2022) at `desk-v1` (about 0.027 bp of yield per order at USD 3k DV01; ZN round trip about 0.054 bp) or `tick-v1` for STIR. Under ledger v1.1 (`research/book/ledger.md`), only **EOM-1** (month-end long ZN) is admitted.

Inputs audited: `research/CONCLUSIONS.md`, `research/STRATEGY_2026-12-07.md`, `research/BOOK_2026-12-07.md`, `research/signals/registry.toml`, `research/signals/in_study.toml`, `research/signals/HOLDOUTS.md`, `research/trials.csv`, all 14 L0 batches (`research/signals/L0/batch_*.md`), `research/ideas/CATALOG.md`, `research/ideas/catalog.csv`, `research/ideas/screen_2026-12-05/` (`screened.csv`, `SHORTLIST.md`), `research/ideas/by_horizon/*.md`, `.claude/skills/ust-factor-library/SKILL.md`, `research/lit/gemini_app/` (DR#1–DR#43), `docs/DATA.md`, `docs/DATA_LAYOUT.md`, `docs/DATA_PLAN_STANDARD.md`, `configs/data_sources.toml`, and `research/data_reports/*.md`.

---

## Executive judgment (harsh cut)

**Fewer than 12 ideas deserve a test.** Only **5 ideas** (`SWSP-1`, `SOMA-1`, `ECON-1`, `TFF-1`, `OSKEW-1`) clearly deserve a fast L0 screen right now. Two more (`FRINV-1`, `MIDCOUP-1`) are cheap borderline checks worth running only if the first five leave room. The remaining five in the ranked 12 (`MBS-1`, `SPK-2`, `TIPSAUC-1`, `SEMI-1`, `ZQZT-1`) are **below the bar** and should be skipped unless the owner explicitly wants closure records on them.

Why the list is so short:

1. **Intraday price, bar, TA, ML, and lead-lag lanes on 1-minute futures bars are dead.** Over 2,700 tests (TA waves 1–3, `INTRA-1`, `INTRA-2`, `CHART-1/2`, `AGG-1`, `MOM-1/2`, `XA-1`, `CRV-1`, `ICS-1`, `STIRLEAD-1`, `VOLREV-1`, `GAMMA-2`, `R05PAS-1`, `REV5PAS-1`) show gross edges of 0.00–0.05 bp against a ~0.054 bp ZN round trip, with decay after 2020. Passive execution worsens reversal rules via adverse selection.
2. **True microstructure flow is blocked for 2010–2022.** `trades`, `tbbo`, and `bbo-1s` cover only 2025-11-30..2026-12-04 (holdout), and `mbo` covers one month. No development/validation test of aggressor flow, book depth, or absorption is possible on local data.
3. **Cash RV, cash-futures basis, and CTD repo are blocked.** FedInvest cash CUSIP fetching paused at 263 recent dates (2025-12..2026-12); there is no 2010–2022 cash CUSIP, CTD, or CUSIP repo history.
4. **What *did* unlock since the 2026-12-05 screen** is six newly built local non-price datasets with full 2010–2026 coverage (built 2026-12-06/07): `data/swaps/v1/` (2–5y swap curve from GE/SR3 vs GSW), `data/funding/nyfed_seclending/` (daily SOMA collateral specialness), `data/funding/nyfed_primary_dealer.parquet` (FR 2004 dealer inventory), `data/positioning/cftc_tff/` (TFF positioning), `data/macro/tips_fred/` (TIPS real yields and breakevens), and `data/features/v1/option_chain/` (rebuilt OZF/OZN/OZB chains as inputs). All five top-ranked ideas come from these untouched local datasets.
5. **Honest book math.** Even if two or three of the top five pass, they are slow (weekly to 3-week) sleeves with realistic live Sharpes of 0.3–0.6. They broaden the book away from `EOM-1`, but they will **not** get the desk to Sharpe 2–3 on their own. Without options trading, foreign bonds, desk client flow, or historical cash/order-book data, local public futures data cannot plausibly supply 15–25 independent sleeves.

---

## 1. Master table of every idea family in the catalogues

This table covers all 20 categories of `research/ideas/CATALOG.md` (931 rows), all 24 open families of `research/ideas/screen_2026-12-05/SHORTLIST.md`, sections A–I of `.claude/skills/ust-factor-library/SKILL.md`, and new leads from `research/STRATEGY_2026-12-07.md` and `research/lit/gemini_app/` (DR#1–DR#43).

### A. Macro events and central bank

| Family | Catalogue source | Status | Tested by & result / Missing variant | Local data feasibility (2010–2022) |
|---|---|---|---|---|
| 08:30 macro release fade & continuation (outright) | `event_macro`, factor E19 | **TESTED** | `GK-112` (fade, rejected: −5.43 pbps, t −3.86); `GK-112C` (ride, rejected: best t 1.43, dead post-2020); `REL-1` (L0 b9, rejected: −0.168 bp, t −1.24); `INTRA-2` (holdout A rejected: IC 0.024, t 0.55). | Held (done). |
| 08:30 surprise decomposition (next-meeting ZQ vs 2y ZT; nowcast wedges) | `event_macro` / `alternative_data` (`CX-210`, `CX-044`, `CX-051`) | **UNTESTED** | No study tested `ZQ`-vs-`ZT` 2-minute path residual (`CX-210`) or Cleveland/ADP consensus wedges (`CX-044`, `CX-051`). | `CX-210`: **Feasible** (`rates_1m` ZT + `ohlcv-1m` ZQ + `us_bls_0830_2009_2026.csv`; 08:30 holdout unspent). `CX-044`/`CX-051`: **Blocked** (no consensus survey vintages). |
| 08:30 post-release intraday curve reversion | `event_macro` / `curve_rv`, factor H33 | **TESTED** | `EVCRV-1` (L0 b12 + Amendment 1, rejected: gross +0.209 bp, net +0.119 bp, t 1.30, 2016–18 −0.083). | Held (done). |
| 08:30 pre-release attention conditioning (1–5d) | `event_macro` (`ATT-1`, DR#14) | **TESTED** | `ATT-1` (rejected R1/R2: H1 dev +0.28 / val −2.72 bp; H2 negative both). | Held (done). |
| Pre-release drift before 10:00 ISM / CB releases | `event_macro`, factor E20 | **TESTED** | `PRE-1` (rejected R1: dev +0.024 bp t 0.47, val −0.018, dead post-2014). | Held (done). |
| Macro announcement-day premium (NFP/CPI/PPI close-to-close) | `event_macro` (`ANN-1`) | **TESTED** | `ANN-1` (rejected R1/L2: dev +0.442 bp t 1.30, val +0.220 t 0.41). | Held (done). |
| FOMC multi-day window drift (T−2 to T+1) | `event_macro`, factor E20 | **TESTED** | `FOMC-1 H1` (validated thinly: holdout +21.2 pbps t 1.22, pooled NW t 1.75; excluded from ledger v1.1 on concentration/val ex-best-5; FOMC holdout spent). | Held (holdout spent). |
| FOMC intraday statement vs press conference | `event_macro`, `STRATEGY` (`FOMC-2`) | **TESTED** | `FOMC-1 H2` (rejected: dev +4.4 / val −2.4 pbps); `INTRA-2` (rejected). Post-2022 press-conference reversal (`FOMC-2`) has no pre-2022 dev window and FOMC 2023–2026 holdout is spent. | Held (holdout spent; no dev for post-2022 regime). |
| Post-FOMC multi-week policy-surprise drift | `event_macro` / `stir_policy` (`PFD-1`) | **TESTED** | `PFD-1` (rejected R1: dev −1.84 bp t −0.95, opposite sign to paper). | Held (done). |
| Fed Chair & Board speeches outside blackout | `event_macro` (`CX-053`, `GK-309`, `GM-123`) | **PARTLY TESTED** | `SPK-1` tested Chair speeches 15→120m (`H1` dev +0.143 bp t 0.83, matched non-speech days equal) and pre-speech (`H2` −0.219 bp), both rejected. **Missing**: non-Chair Board Governor/VC speeches (`GM-123`, 999 items in local archive) and policy-title subset (`SPK-1 S2`, val seen). | **Feasible** (`data/speeches/fed_board_speeches.csv` has 999 non-Chair Board items 2010–2026; regional Fed Presidents not held). |
| FOMC minutes tone & stale-minutes fade | `sentiment_text` / `event_macro` (`CX-035`, `GK-084`) | **UNTESTED** | Neither minutes-minus-statement text tone (`CX-035`) nor post-NFP stale-minutes 5m fade (`GK-084`) tested. | `GK-084`: **Feasible** (`fomc_dates.csv` + `rates_1m` ZT/ZN). `CX-035`: **Not held** (minutes text archive not downloaded; DR#21 notes edge is <90s latency race). |
| SEP dot-plot convergence & stale-dot anchoring | `stir_policy` (`CX-208`, `GM-264`) | **TESTED** | `SEP-1` (dev +0.31 bp t 0.08, val −9.09) and `DOT-1` (dev −2.99 bp t −1.49), both rejected R1. | Held (done). |
| Beige Book text tone & divergence | `sentiment_text` (`CX-045`) | **UNTESTED** | Not tested. | **Not held** (needs archived Beige Book texts 2010–2022; only 8/yr). |
| ECB information shocks & foreign CB spillovers | `event_macro` / `cross_asset` (`ECB-1`, DR#23) | **UNTESTED** | Not tested. | **Blocked** (no EA-MPD file or 2010–2022 Euro Stoxx/Bund intraday data held; DR#23 notes faded post-2021). |

### B. Auctions, Treasury supply and official operations

| Family | Catalogue source | Status | Tested by & result / Missing variant | Local data feasibility (2010–2022) |
|---|---|---|---|---|
| Nominal coupon auction intraday V-shape (outright & hedged) | `auction_supply`, factor E21/H34 | **TESTED** | `AUC-1` (rejected: dev +0.05 / val −0.09); `AUC-1b` (UB holdout rejected: −0.281 bp t −1.25, holdout spent); `AUCRV-1` (L0 b12 neighbour-hedged, rejected: −0.018 bp t −0.40); `INTRA-2` (rejected). | Held (holdout spent). |
| Post-auction dealer-takedown surprise | `auction_supply` (`AUC-3`) | **TESTED** | `AUC-3` (L0 b9, rejected: −0.157 bp t −2.36, wrong sign; post-hoc reversed gross +0.11 bp < 3x RT). | Held (done). |
| Multi-day coupon auction concession & settlement inventory | `auction_supply` (`AUC-2`, `INV-1`, DR#17/DR#29) | **PARTLY TESTED** | `AUC-2` (UB/ZB vs ZN T−5..T, watch stopped for futility: 2010–14 only, val +0.006); `INV-1` (5d post-settlement by allotment, rejected: dev +0.009 / val −0.80). **Missing**: 20y auction curve post-2020 (DR#29 #6) and **TIPS auction concession/rebound** (DR#29 #10, 207 TIPS auctions excluded from `AUC-1/2/3`). | 20y post-2020: **No dev window** (20y launched May 2020). TIPS auctions: **Feasible (futures-only spillover)** via `treasury_auctions_notes_bonds.csv` + `rates_1m`; cash TIPS leg **blocked** (no 2010–2022 cash prices). |
| Quarterly refunding announcement drift & duration surprise | `auction_supply`, factor E22 (`REF-1`, `PRE-2`) | **PARTLY TESTED** | `REF-1` (long ZB D−1 to D before estimates, rejected: dev +2.18 t 2.65, val −0.42 t −0.58; dead post-2018). **Missing**: intraday `PRE-2` (day before statement, same 4/yr low-power week) and duration surprise vs dealer survey (DR#25 #3). | `PRE-2`: **Feasible** (`treasury_refunding.csv` + `rates_1m`), but low power (4/yr) and overlaps failed `REF-1`. Duration surprise: **Blocked** (no dealer survey medians). |
| Monthly ex-SOMA duration supply / GDP | `auction_supply` (`SUP-1`) | **TESTED** | `SUP-1` (rejected R1: 89% long curve, H1 − static −0.14 bp t −0.32). | Held (done). |
| Fed QE coupon purchases & Treasury buybacks | `auction_supply` (`OPS-1`, `OPS-2`) | **PARTLY TESTED** | `OPS-1 H1` (15:00 d−1 to op close: dev +0.185 t 3.65, val +0.115 t 1.67, buyback holdout +0.139 t 1.23 thin; `R1` UB rejected on holdout −0.058; excluded from ledger v1.1). **Missing**: intraday-only `OPS-2` and post-buyback T+1..T+3 by fill ratio (DR#29). | Fed ops: **Feasible** (`data/ops/`), though `OPS-1` showed ~68% of gross is overnight. Buyback fill-ratio rule: **No dev/val window** (buybacks began May 2024). |
| JGB auction spillover (12:35 Tokyo) | `auction_supply` (`GK-286`, `GK-130`) | **UNTESTED** | Not tested. | **Not held** (needs MoF JGB auction tails/bid-to-cover 2010–2022; free to fetch; UB/ZN overnight bars held). |

### C. Calendar, seasonality and scheduled flows

| Family | Catalogue source | Status | Tested by & result / Missing variant | Local data feasibility (2010–2022) |
|---|---|---|---|---|
| Month-end index extension bid | `calendar_seasonality`, factor F24 (`EOM-1`, `QE-1`) | **TESTED** | `EOM-1` (watch, **sole admitted sleeve in ledger v1.1**: dev SR 1.25 t 3.79, val SR 0.99 t 1.90, holdout +5.9 pbps t 0.88). Post-2021 16:00 close pulse (`EOM-2`/`QE-1`) has no 2010–2018 dev window (strike moved Jan 2021); tracked as shadow line. | Held (holdout spent). |
| Pension & 60/40 rebalancing (daily, month-end, threshold) | `calendar_seasonality` / `positioning_flows` (`REB-1`, `EMR-1`, `THR-1/2`) | **TESTED** | `REB-1` (rejected: dev t 0.63, val −0.055); `EMR-1` (holdout rejected: −0.597 bp t −0.69); `THR-1` (L0 b1, 4 events, stopped); `THR-2` (L0 b3, +0.64 t 0.37, stopped). | Held (done). |
| Intraday close momentum (14:30–15:00) & 23h time-of-day drift | `calendar_seasonality`, factor B9/F23 | **TESTED** | `SEAS-1` (`H1` rejected; `SEAS-1b` UB holdout rejected −0.037 bp t −1.76, spent); `SEAS-2` (`H1/H2` rejected; `SEAS-2c` UB overnight holdout rejected −0.050 bp t −1.08, spent). | Held (holdouts spent). |
| Annual seasonality (autumn long / spring short) | `calendar_seasonality` (`SEAS-3`) | **TESTED** | `SEAS-3` (rejected R1: dev −1.83 bp t −0.78, val −7.24). | Held (done). |
| Weekends, holidays, reopening gaps & cash-closed holidays | `calendar_seasonality` (`WKD-1`, `GAP-1`, `HOL-1`, `GK-109/110`) | **PARTLY TESTED** | `WKD-1` (L0 b1: +0.537 t 2.54, stopped on MDE & 2013–18 decay to +0.1); `GAP-1` (L0 b12: +0.010 t 0.07, stopped); `HOL-1` (L0 b12: +0.047 t 0.13, stopped). **Missing**: futures-open cash-closed holidays (`GK-109/110`: Columbus/Veterans Day). | **Feasible** (`rates_1m` ZN + SIFMA holidays), but ~2 days/yr (~17 dev events): zero power. |
| Mid-month coupon & redemption reinvestment (15th) | `calendar_seasonality` (`GK-018`, DR#6 #7) | **UNTESTED** | Not tested (`INV-1` tested 5d *after* issuance settlement, not pre-15th reinvestment of coupons/redemptions). | **Feasible** (`rates_1m` ZN/ZF + `data/cash/securities/` for payment amounts). |
| Leveraged long-bond ETF close rebalancing (15:30–15:59) | `positioning_flows` (`LETF-1`, DR#26 #7) | **TESTED** | `LETF-1` (L0 b5, stopped: UB 71 shock days, net −0.007 bp t −0.07). | Held (done). |
| 15:00 settlement VWAP & TAS premium | `positioning_flows`, factor F26 (`SET-1`, `GK-121`) | **PARTLY TESTED** | 14:30–15:00 direction tested & spent by `SEAS-1`. **Missing**: 14:59–15:00 VWAP path (`SET-1`) and TAS premium (`GK-121`). | **Blocked for 2010–2022** (Treasury TAS launched Nov 2021; tick `trades` cover only 2025-11..2026-12; SEAS-1 holdout spent). |

### D. Order flow, microstructure and execution

| Family | Catalogue source | Status | Tested by & result / Missing variant | Local data feasibility (2010–2022) |
|---|---|---|---|---|
| Signed trade flow / tick-rule OFI (intraday & overnight) | `order_flow` / `microstructure`, factors A1, A4 (`OFI-1`, `ONI-1`, `LIQ-1`, `FLOW-1`, `CURVEFLOW-1`, `STIRFLOW-1`) | **PARTLY TESTED** | Tick-rule flow tested: `OFI-1 H1` (rejected t −40.8); `OFI-1b` (ZF 10m fade, holdout +0.031 t 0.84, closed use `none`); `ONI-1` (overnight fade, holdout rejected −0.033 t −0.22); `LIQ-1` (VIX-scaled ONI-1, rejected). **Missing**: true aggressor flow (`FLOW-1`, `BLOCK-1`, `CURVEFLOW-1`, `STIRFLOW-1`), multi-level book OFI & absorption (factors A2, A3, A5, A6). | **Blocked for 2010–2022** (`trades`, `tbbo`, `bbo-1s` exist only 2025-11-30..2026-12-04 in holdout; `mbo` is 1 month only). |
| Volume-conditioned reversal/continuation & drift bursts | `microstructure`, factor B7/B8 (`VOLREV-1`, DR#39 #4) | **PARTLY TESTED** | `VOLREV-1` (L0 b11 15m bar volume fade/follow, rejected: gross −0.031, net −0.085 t −4.05). **Missing**: 1-second non-news drift-burst fade (Christensen-Oomen-Renò 2022) and `CX-056` realized semivariance asymmetry on 2010–2018. | **Feasible** (`data/norm/v1/ohlcv-1s/` 2010–2026). |
| Short-horizon 5m price reversal & passive execution | `microstructure` / `risk_execution` (`EXEC-1`, `R05PAS-1`, `REV5PAS-1`) | **TESTED** | `EXEC-1` (benchmark only, P2 saves 0.030 bp vs P0, still far above `desk-v1`); `R05PAS-1` & `REV5PAS-1` (L0 b14, both failed; passive fills select losers). | Held (done). |

### E. Technical analysis, trend, momentum and machine learning

| Family | Catalogue source | Status | Tested by & result / Missing variant | Local data feasibility (2010–2022) |
|---|---|---|---|---|
| Intraday & daily/weekly technical rules, chart patterns & setups | `technical_indicator` (`TA-SCAN` w1/w2, `TAD-1`, `MOM-1/2`) | **TESTED** | Wave 1 (82 rules, 2,560 settings, 0 RW); Wave 2 (45 setups, 90 settings, 0 RW); `TAD-1` (148 daily/weekly settings, 0 RW); `MOM-1/2` (negative gross). **Lane closed.** | Held (done). |
| Daily/weekly time-series momentum & CTA trend (UST & STIR) | `positioning_flows` / `stir_policy` (`TSM-1`, `TREND-1`, `CTA-1`, `STRD-1`, `SIHV-1`) | **TESTED** | `TSM-1` (ZT, dev −0.412 t −1.60); `TREND-1` (ZN, dev +0.005 t 0.04); `CTA-1` (L0 b1, +0.36 t 0.87); `STRD-1` (L0 b13 GE reds, t 0.59); `SIHV-1` (L0 b13 GE reds 1m, t 0.55). All rejected/stopped. | Held (done). |
| Cross-tenor maturity momentum | `curve_rv` (`MMOM-1`) | **TESTED** | `MMOM-1` (rejected R1: dev +0.055 t 0.05, val −3.418). | Held (done). |
| Multi-feature ML forecasts, CNN chart images & weak-signal aggregation | `ml_method` (`INTRA-1`, `INTRA-2`, `CHART-1/2`, `AGG-1`) | **TESTED** | `INTRA-1` (holdout A money fail; holdout B IC 0.007 t 0.78 rejected); `INTRA-2` (holdout A IC 0.024 t 0.55 rejected); `CHART-1` (IC −0.028); `CHART-2` (net −0.050 t −4.58); `AGG-1` (net −0.878 t −9.72). All rejected. | Held (done). |

### F. Curve, butterfly, cash RV, basis and calendar rolls

| Family | Catalogue source | Status | Tested by & result / Missing variant | Local data feasibility (2010–2022) |
|---|---|---|---|---|
| Intraday curve & butterfly reversion (legged & CME ICS) | `curve_rv`, factor H31/H32 (`CRV-1`, `ICS-1`) | **TESTED** | `CRV-1` (legged, rejected: gross +0.045, net −0.071 t −2.58); `ICS-1` (L0 b11 FYT/NOB/BOB, rejected: gross +0.010, listed RT 0.211 > legged 0.089). | Held (done). |
| Single-leg intraday curve RV (`RV-1`) & Ultra-vs-Classic residual | `curve_rv`, factor D18 (`RV-1`, `STRATEGY` WS4) | **UNTESTED** | Trading only the rich/cheap leg (`ZN`) against causal `ZF`/`ZB`/`GE` fair value to pay one cost (`RV-1`); `TN`-`ZN` / `UB`-`ZB` residual. | **Feasible** (`rates_1m` + `ohlcv-1s` 2010–2026; `TN` starts 2016 only). |
| Multi-day curve carry, fly value+carry, inflation cycle, HLW pass-through | `curve_rv` (`CARRY-1`, `FLY-1`, `CYCLE-1`, `HLW-1`) | **TESTED** | `CARRY-1` (dev −0.033 / val −0.701); `FLY-1` (dev t 0.53, PCA-neutral −1.88); `CYCLE-1` (dev −2.49 t −1.38); `HLW-1` (dev −0.60 t −0.43). All rejected. | Held (done). |
| Cash Treasury RV (OTR/OFR, spline rich-cheap, bills, STRIPS, TIPS cash basis) | `cash_rv` (67 `not_testable` rows) | **UNTESTED** | Not tested. | **Blocked** (no 2010–2022 cash CUSIP prices, inflation swaps, or CUSIP repo; FedInvest paused at 2025-12..2026-12). |
| Cash-futures basis, CTD switch option & delivery options | `basis_repo` (126 `not_testable` rows, factor I35/I36, DR#43 #2–4) | **UNTESTED** | Not tested. | **Blocked** (no 2010–2022 cash CTD prices, conversion-factor panels, or repo rates). |
| Quarterly futures calendar spreads (roll pressure, residual, momentum) | `basis_repo` / `technical_indicator`, factor I37 (`ROLL-2`, `RREV-1`, `CSR-1`, `GK-291`, `CX-128`) | **PARTLY TESTED** | `ROLL-2` (dev +0.099 t 1.39, val +0.074, rejected); `RREV-1` (dev −0.097, val −0.257 t −3.15, rejected); `CSR-1` (L0 b6, −0.179 t −1.57, stopped); `CSX-1`/`CSM-1` (stopped at power note). **Missing**: pre-roll continuation (reverse of `RREV-1`), CFTC-conditioned roll (`GK-171`), and 30m intraday roll momentum (`GK-291`). | **Feasible** (listed calendar 1m bars + `daily_stats` OI + `cftc_tff`), but `spread-v1` cost is steep (~0.20+ bp yield eq) and rolls are only 4/yr. |

### G. Swap spreads, collateral scarcity and STIR funding

| Family | Catalogue source | Status | Tested by & result / Missing variant | Local data feasibility (2010–2022) |
|---|---|---|---|---|
| Dealer-conditioned swap spreads & invoice spreads | `swaps_spreads` (59 US rows: `CL-015`, `CL-027`, `GM-135`, DR#29 #8) | **UNTESTED** | Not tested. | **Newly feasible (2–5y synthetic invoice spreads)** via `data/swaps/v1/` (GE/SR3 par swap vs GSW, 2010–2026) + `nyfed_primary_dealer.parquet` + `ZT`/`ZF` + `GE`/`SR3`. 7–10y strip has 2017–2020 gaps; Eris starts Oct 2020 without PAI/coupon analytics. |
| SOMA securities-lending specialness & collateral scarcity | `basis_repo` (`GK-164/165`, `GM-139`, DR#6 #56) | **UNTESTED** | Not tested. | **Newly feasible (sector-level futures signal)** via `data/funding/nyfed_seclending/` (daily CUSIP lending fees 1999–2026, public 12:20 NY) + `data/cash/securities/` + `rates_1m`. Single-CUSIP cash trade blocked. |
| SR1–ZQ funding basis, quarter-end SOFR turn & tax dates | `stir_policy` / `basis_repo` (`STIR-1`, DR#13, DR#29 #4) | **PARTLY TESTED** | `STIR-1` H1/H2/H3 & R2 all rejected (gross +0.26–0.42 bp < 0.83–1.12 bp two-leg cost). **Missing**: reserves/TGA-gated quarter-end turn (DR#29 #4), SOFR 75th-pct tail warning (DR#13 #4), SR3-vs-ZQ compounding wedge (DR#13 #2). | **No 2010–2017 dev window** (`SR1`, `SR3`, `SOFR`, and `OFR DVP/GCF` all start April–May 2018; `GE` cannot proxy SOFR compounding because of LIBOR credit risk). |
| Unconditional STIR risk premium | `stir_policy` (`ZQ-1`) | **TESTED** | `ZQ-1` (rejected R1: dev −0.75 bp, val +1.29, half-tick cost 0.56 bp). | Held (done). |
| Stress-conditioned policy expectation errors ("Fed put") | `stir_policy` (`CX-207`, `EQS-1`, `FPUT-1`, `PEX-1`) | **PARTLY TESTED** | `EQS-1` (watch R1: dev +0.52 t 2.43, val +0.65 t 1.42, excluded from ledger v1.1 on val concentration/ZLB); `FPUT-1` (ZT 60d, rejected dev t 0.85); `PEX-1` (L0 b2 ZQ m+4, stopped −0.54 t −0.48). **Missing**: ungated 2–4w SR3/GE red-pack timing contrast (DR#29 #3). | Held, but heavily overlaps `EQS-1`/`FPUT-1` and 2010–2015 ZLB limits power. |
| Intraday STIR-to-Treasury lead-lag & STIR flies | `stir_policy`, factor C13 (`STIRLEAD-1`, L0 b13) | **TESTED** | `STIRLEAD-1` (L0 b11, rejected: gross +0.010, net −0.030 t −5.98, absorbed in <1 min); STIR flies failed L0 b13 cost feasibility (2-sigma 1.8–2.3 bp < 2.4 bp `tick-v1` RT). | Held (done). |

### H. Volatility and options (inputs only; options not tradable)

| Family | Catalogue source | Status | Tested by & result / Missing variant | Local data feasibility (2010–2022) |
|---|---|---|---|---|
| Treasury & STIR option VRP / event straddles (trading options) | `vol_options` (`VRP-1`, `EVP-1`, `GK-568`) | **CLOSED (NOT TRADABLE)** | Closed 2026-12-07 (owner: no options trading). | Out of scope. |
| Option-implied yield skew predicting futures | `vol_options` (`VOL-1`, DR#38 #2/#4) | **PARTLY TESTED** | `VOL-1` (monthly outright ZN on OZN skew, rejected R1: dev +3.20 t 1.23, val +2.24 t 0.47). **Missing**: **cross-tenor skew differential (`OZF` vs `OZB`) into curve spreads** (DR#38 #4). | **Newly feasible** via rebuilt `data/features/v1/option_chain/root={ZF,ZN,ZB}/` (2010–2026). |
| Option expiry pinning & dealer gamma regime | `vol_options` (`OPX-1`, `PIN-1`, `GAM-1`, `GAMMA-2`) | **TESTED** | `OPX-1` (dev −0.042 t −0.14); `PIN-1` (L0 b5, −0.098 t −0.83); `GAM-1` (L0, −0.086 t −1.51); `GAMMA-2` (L0 b11, −0.041 t −5.02, spread −0.003). **Lane closed** (unsigned OI gamma adds nothing; signed dealer gamma unavailable). | Held (done). |
| Option IV level, term structure & 3m VRP as futures predictor/conditioner | `vol_options` / `regime_filter` (DR#15 #3/#6, DR#38 #1) | **PARTLY TESTED** | `VOL-1` S5/S6 tested 1m VRP & low-IV regime (failed Holm). **Missing**: 3-month VRP predicting 3m ZN (`Mueller et al. 2016`) and 1w/1m IV contango conditioning carry. | **Feasible** (`data/features/v1/zn_option_iv/`), but 3m horizon has low power (~34 dev quarters) and DR#38 reports IV is for sizing, not direction. |

### I. Positioning, institutional flows, cross-asset and alternative data

| Family | Catalogue source | Status | Tested by & result / Missing variant | Local data feasibility (2010–2022) |
|---|---|---|---|---|
| CFTC TFF positioning & crowding (cross-tenor / concentration / roll) | `positioning_flows` (`GK-171`, `GK-071`, `CL-113`, `CL-016`, `CL-118`, `CL-119`, `GK-035`) | **UNTESTED** | Not tested (`COI-1` used commodity OI, not rates TFF). | **Newly feasible** (`data/positioning/cftc_tff/`, 2006–2026, exact Friday 15:30 NY `available_at`). |
| Primary-dealer FR 2004 inventory & balance-sheet capacity | `regime_filter` / `positioning_flows` (`CX-012`, `GK-314`, `CX-013`, DR#42) | **UNTESTED** | Not tested (`INV-1` used auction allotments, not weekly FR 2004 retained inventory). | **Newly feasible** (`data/funding/nyfed_primary_dealer.parquet`, 1998–2026, 8-day lag, series breaks noted). `CX-013` SLR headroom **not held**. |
| MBS mortgage convexity hedging (large moves near par) | `positioning_flows` / `cross_asset` (`CVX-1`, `GK-578`, `GM-416`) | **PARTLY TESTED** | `CVX-1` (L0 b1 first 252d yield record, only 25 events, stopped +0.29 t 0.17). **Missing**: 8 bp rally-day continuation (`GK-578`) and 20d high break gated by 30y mortgage rate near par (`GM-416`). | **Feasible** (`rates_1m` ZN + free FRED `MORTGAGE30US`, tiny fetch if not already in `data/macro/`). |
| Risk-parity / vol-target deleveraging | `positioning_flows` (`RPV-1`) | **TESTED** | `RPV-1` (L0 b1 20d vol > p80, 11 events, stopped +0.19 t 0.06). | Held (done). |
| Fire-sale delayed entry & CME margin spirals | `positioning_flows` / `basis_repo` (`GK-572`, `GM-408`, `CL-017`, `CL-123`) | **UNTESTED** | Not tested. | `GK-572`: **Feasible** on UB/ZB bars, but <10 dev events (no power). `GM-408`/`CL-017`/`CL-123`: **Not held** (needs CME margin-advisory archive; <5–30 rare tail events -> risk overlay only). |
| Foreign official demand & Japanese MOF flows | `positioning_flows` (`CUST-1`, `GM-316`, `CX-250`, `CX-049`) | **PARTLY TESTED** | `CUST-1` (L0 b2 H.4.1 foreign custody 4w change, stopped: +0.15 bp t 0.14). **Missing**: Japanese MOF weekly flows (`CX-250`) and CSLT monthly flows (`CX-049`). | **Not held** (free downloads from MOF / Fed CSLT; `CX-049` underpowered at ~20 dev events). |
| Corporate issuance rate-locks (`ISS-1`) & bond mutual fund outflows | `positioning_flows` (`STRATEGY` WS2, DR#29 #9) | **UNTESTED** | Not tested. | **Blocked** (no corporate issuance calendar, ICI weekly fund flows, or ETF NAV discount history). |
| Cross-asset lead-lag, equity-bond momentum, VVR, tail risk, COI, EPU, US-foreign 10y | `cross_asset` / `regime_filter` (`XA-1`, `XMOM-1`, `VVR-1`, `TAIL-1`, `COI-1`, `POL-1`, `INTL-1`, `FTQ-1`) | **TESTED** | All 8 rejected (`XA-1`, `XMOM-1`, `VVR-1`, `TAIL-1`, `COI-1`, `POL-1`, `INTL-1`, `FTQ-1`). | Held (done). |
| Market-implied economic trend composite (growth, inflation, risk, policy) | `cross_asset` / `curve_rv` (DR#29 #7) | **UNTESTED** | Not tested. | **Newly feasible (market-implied pillars)** via `data/macro/tips_fred/` + `rates_1m` (`ES`, `CL`, `HG`, `ZN`, `ZF`) + `stir_strip` (`GE`, `SR3`). |
| Stock-bond correlation regime & VIX expiry Wednesday | `cross_asset` / `regime_filter` (DR#6 #30, `GK-057`, `GK-562`, `GM-080`) | **UNTESTED** | Not tested standalone (`INTRA-1` used ES/ZN returns implicitly). | **Feasible** (`ES`+`ZN` 1m bars 2010–2026), but Hu-Jin-Pan is a conditioner needing a live base sleeve, and `GK-057` is Grade E with no reported edge. |
| Alternative data & nowcasts (GDPNow, Google Trends, Kalshi, satellite, card spend) | `alternative_data` (`CX-043`, `GM-073`, `CX-046`, 17 `not_testable`) | **UNTESTED** | Not tested. | **Blocked** for 2010–2018 (prediction markets/alt data start post-2019 or paid; Google Trends lacks frozen historical vintages; GDPNow back-filled before 2014). |

---

## 2. Ranked top 12 untested or partly tested ideas

Ranked by **(prior from mechanism and literature) × (feasibility with local 2010–2022 data) × (low correlation with EOM-1)**.

- **Ranks 1–5 (DESERVE L0 SCREEN NOW):** built on newly acquired, untouched local 2010–2026 datasets; clear counterparties; structurally uncorrelated with `EOM-1`.
- **Ranks 6–7 (BORDERLINE / CHEAP CHECKS):** locally feasible and distinct, worth a quick screen only after Ranks 1–5.
- **Ranks 8–12 (BELOW THE BAR — DO NOT RUN):** included to complete the top 12, with harsh reasons why they fail power, cost, or prior.

---

### Rank 1 — `SWSP-1`: Dealer-inventory-conditioned synthetic 2y/5y swap-spread reversion *(DESERVES L0 SCREEN)*

- **Family:** Swap spreads & dealer balance sheets (`swaps_spreads`, UNTESTED).
- **Mechanism:** Post-2008 leverage ratios (SLR) make holding cash Treasuries balance-sheet-intensive for primary dealers compared with zero-balance-sheet interest-rate swaps. When dealers accumulate heavy net long Treasury inventory and swap spreads (swap par rate minus Treasury yield) turn abnormally negative, dealers demand an "inconvenience yield" to warehouse more bonds; as inventory clears, swap spreads mean-revert toward zero. Because the desk cannot trade OTC swaps or historical cash CTDs, the clean futures expression is the synthetic invoice spread: long `ZF` (or `ZT`) against short a DV01-matched `GE`/`SR3` strip. The trade is duration-neutral, giving near-zero expected correlation with `EOM-1`.
- **Exact L0 rule:** Weekly on Fridays at 15:00 NY (using Thursday 16:15 NY FR 2004 and `swaps/v1` rows strictly with `available_at <= decision_at`). Compute the 2-year rolling z-score of the 5y `swap_spread` (`GE` par swap minus GSW 5y par yield in dev 2010–2018; `SR3` in val/holdout) and the trailing 52-week percentile of FR 2004 primary-dealer net Treasury coupon positions (`PDPOSGST-TOT`, computed within each reporting series break). Enter when spread `z <= -1.5` AND dealer net inventory > 50th percentile: long `ZF` (USD 3k DV01) vs short DV01-matched `GE` (or `SR3`) 5-year quarterly pack strip (whites + reds + greens). Hold 15 sessions (exit early if `z >= -0.25`). Secondary: 2y `ZT` vs white+red packs (fewer legs, lower cost, higher coverage).
- **Data paths:** `data/swaps/v1/swap_spread/`, `data/funding/nyfed_primary_dealer.parquet`, `data/panels/rates_1m/` (`ZT`, `ZF`), `data/features/v1/stir_strip/` (`GE`, `SR3`).
- **Expected gross vs round trip:** 2.0–5.0 bp gross per 3-week trade against ~0.55–0.65 bp combined round trip (`ZF`/`ZT` `desk-v1` ~0.04–0.06 bp + `GE`/`SR3` pack `tick-v1` ~0.50–0.60 bp) -> **3x–8x RT**.
- **Closest failed signal:** `CARRY-1` / `FLY-1` (Treasury-vs-Treasury curve/fly trades, rejected) and `INV-1` (5d post-auction dealer allotment on outright ZN, rejected). Differs because it trades the *Treasury-vs-STIR swap spread* driven by dealer balance-sheet shadow costs rather than curve slope or auction allotments.
- **Literature pointer:** Du, Hébert & Li (2023) (`CL-027`, `GM-135` in `research/ideas/catalog.csv`); Hanson, Malkhozov & Venter (2023/2024, cited in `research/lit/gemini_app/daily_weekly_2026-12-07.md` #8 and `catalogue_2026-12-01.md` #34); Boyarchenko, Gupta, Steele & Yen (2018) (`GK-167`, `research/data_reports/swap_curve.md`).
- **Prior:** Medium-High (cleanest untouched institutional balance-sheet mechanism on newly built local data; watch FR 2004 2013/2015 breaks and GSW 10-weekday availability lag).

---

### Rank 2 — `SOMA-1`: SOMA securities-lending specialness across deliverable maturity sectors *(DESERVES L0 SCREEN)*

- **Family:** Repo specialness & collateral scarcity (`basis_repo`, UNTESTED).
- **Mechanism:** Every business day at 12:15 NY (results public by 12:20 NY), the New York Fed lends SOMA Treasury CUSIPs overnight at a 5 bp minimum fee. When dealers pay well above the 5 bp floor (`wavg_fee_bp - 5`) to borrow issues in a specific maturity sector, physical collateral is genuinely scarce in the repo market (D'Amico, Fan & Kitsul 2014). Scarcity compresses yields in the constrained sector relative to unconstrained neighbours and pushes front-month deliverable-basket implied repo lower relative to deferred contracts. Aggregating CUSIP-level SOMA specialness into CME deliverable maturity buckets creates a daily, official-market physical-scarcity signal that is completely duration-neutral and uncorrelated with `EOM-1`.
- **Exact L0 rule:** Daily at 12:30 NY (strictly after `seclending` `available_at`). Join each lent CUSIP to `data/cash/securities/` to assign remaining maturity into CME deliverable buckets: `ZT` (1.75–2.0y), `ZF` (4.17–5.25y), `ZN` (6.5–8.0y), `ZB` (15–25y). Compute par-weighted excess fee `S_k = sum(par_accepted * max(wavg_fee_bp - 5, 0)) / sum(par_accepted)` per sector `k`. H1 (curve): when `S_ZN - S_ZF` exceeds its trailing 60-session 90th percentile AND exceeds 10 bp, go DV01-neutral long `ZN` / short `ZF` (USD 3k DV01/leg) at 12:35 NY for 5 sessions (mirror when `S_ZF - S_ZN` spikes). Secondary: when deliverable-basket specialness `S_ZN` spikes > 90th percentile within 30 sessions of FND, short the listed `ZN` front-minus-next calendar spread for 3 sessions.
- **Data paths:** `data/funding/nyfed_seclending/details/`, `data/funding/nyfed_seclending/operations/`, `data/cash/securities/`, `data/panels/rates_1m/` (`ZT`, `ZF`, `ZN`, `ZB`).
- **Expected gross vs round trip:** 0.4–1.5 bp gross per 5-session curve hold against two-leg `desk-v1` RT ~0.09 bp -> **4x–16x RT**.
- **Closest failed signal:** `CRV-1` (intraday price-only curve reversion, rejected) and `ROLL-2` (unconditional roll short, rejected). Differs by conditioning on real-time physical collateral scarcity from NY Fed SOMA lending auctions rather than price moves or fixed calendars.
- **Literature pointer:** D'Amico, Fan & Kitsul (2014) (`GM-139` in `research/ideas/catalog.csv`, `research/lit/gemini_app/catalogue_2026-12-01.md` #56); NY Fed Securities Lending FAQ (`GK-164`, `research/data_reports/nyfed_seclending.md`).
- **Prior:** Medium (high data quality 1999–2026; key risk is that specialness stays trapped in cash OTR/OFR spreads and transmits weakly to futures curves).

---

### Rank 3 — `ECON-1`: Market-implied economic trend composite (inflation, growth, risk, policy) *(DESERVES L0 SCREEN)*

- **Family:** Macro / economic trend (`cross_asset` / `curve_rv`, UNTESTED).
- **Mechanism:** Pure own-price trend following failed in 2010–2018 (`TSM-1`, `TREND-1`) because nominal Treasury yields oscillated noisily near the zero lower bound even when macro fundamentals drifted steadily. An AQR-style economic trend composite predicts duration from slow-moving macro fundamentals rather than own-bond prices: simultaneous rises in market-priced inflation expectations (5y5y TIPS breakeven), industrial/energy demand (copper and crude oil), equity risk appetite (`ES`), and front-end policy expectations (`GE`/`SR3` red-pack rates) slowly reprice real-money duration allocations toward higher yields. Because the signal is two-sided and trades biweekly across regimes, its correlation with `EOM-1` is near zero.
- **Exact L0 rule:** Biweekly on every second Friday at 15:00 NY (using inputs strictly with `available_at <= decision_at`; FRED TIPS lagged 2 sessions to respect T+1 16:15 NY H.15 release). Compute 63-session volatility-standardized changes of four equal-weight pillars: (1) inflation (`t5yifr_pct` change), (2) growth (mean of `HG` copper and `CL` crude 63-session return), (3) risk (`ES` 63-session return), (4) policy (`GE`/`SR3` red-pack 63-session rate change). Composite `C_t = -mean(clip(z_i, -2, 2))`. Hold `ZN` at `clip(C_t, -1, 1) * USD 3k DV01` from Friday 15:00 NY to the next biweekly Friday 15:00 NY (10 sessions). Secondary: `ZF`.
- **Data paths:** `data/macro/tips_fred/` (`t5yifr_pct`, `t10yie_pct`), `data/panels/rates_1m/` (`ZN`, `ZF`, `ES`, `CL`, `HG`), `data/features/v1/stir_strip/` (`GE`, `SR3`).
- **Expected gross vs round trip:** 1.5–4.0 bp gross per biweekly rebalance against ZN `desk-v1` RT ~0.054 bp -> **>25x RT** (costs negligible).
- **Closest failed signal:** `TREND-1` (own-price ZN EWMAC, dev t 0.04, val t 1.73), `COI-1` (commodity OI growth, dev t 2.28 / val −2.06), and `XMOM-1` (12m ES+ZF, dev t 0.68). Differs by combining four fundamental macro pillars—including TIPS breakevens and STIR policy slope—at a 3-month lookback without own-bond price trend.
- **Literature pointer:** `research/lit/gemini_app/daily_weekly_2026-12-07.md` (DR#29 #7, unverified note; no peer-reviewed source in repo for this exact composite).
- **Prior:** Medium (clean, zero-cost-drag macro sleeve; honest risk is low inflation variance in 2010–2018 limiting development power).

---

### Rank 4 — `TFF-1`: CFTC TFF leveraged-fund steepener crowding squeeze (2s10s curve) *(DESERVES L0 SCREEN)*

- **Family:** CFTC positioning (`positioning_flows`, UNTESTED).
- **Mechanism:** Simple contrarian positioning in 10-year Treasury futures fails because post-2015 leveraged-fund shorts largely offset asset-manager longs in cash-futures basis trades (R² = 0.92). Cross-tenor TFF positioning breaks that confound: Federal Reserve staff (Monin, FEDS Notes 2026) document USD 375bn of hedge-fund curve-steepener exposures, and Mixon-Orlov report front-end shorts are roughly half directional versus basis. When leveraged funds crowd heavily into a DV01-weighted steepener (net long `ZT`/`ZF` against net short `ZB`/`UB`) and rate volatility picks up, risk limits force simultaneous flattening stop-outs. The 2s10s curve expression is duration-neutral and uncorrelated with `EOM-1`.
- **Exact L0 rule:** Weekly on Fridays at 15:35 NY (strictly after the 15:30 NY CFTC TFF `available_at`, shifted on holiday weeks per `cftc_tff.md`). Compute leveraged-fund DV01-weighted slope positioning `L_t = (LF_net_ZT * DV01_ZT + LF_net_ZF * DV01_ZF) - (LF_net_ZB * DV01_ZB + LF_net_UB * DV01_UB)` divided by total open-interest DV01. When `L_t` is in its trailing 156-week top decile AND 10-day ZN realized vol > 60-day median, hold DV01-neutral 2s10s flattener (long `ZN`, short `ZT`, USD 3k DV01/leg) from Friday 15:35 NY for 5 sessions (mirror steepener in bottom decile). Secondary (`GK-071`): weekly drop in `ZT`/`ZF` LF net shorts > 1 sd without `ZN`/`ZB` drop -> long `ZT` / short `ZF` for Monday 03:00–15:00 NY.
- **Data paths:** `data/positioning/cftc_tff/` (`futures_only`), `data/panels/rates_1m/` (`ZT`, `ZF`, `ZN`, `ZB`, `UB`).
- **Expected gross vs round trip:** 0.5–1.5 bp gross per 5-session curve hold against two-leg `desk-v1` RT ~0.09 bp -> **5x–16x RT**.
- **Closest failed signal:** `HLW-1` (monthly 2s10s fade of 2y yield moves, rejected) and `COI-1` (CFTC commodity OI, rejected). Differs by using weekly *Treasury* TFF trader-category positioning across tenors—never tested in this repo.
- **Literature pointer:** Monin / Federal Reserve Board staff (FEDS Notes 2026-06-22, `CL-016` in `research/ideas/catalog.csv`); Barth, Kahn & Mann (FEDS Notes 2023-08-30, `GK-171`); Saleuddin (2026, citing Mixon & Orlov, `GK-071`).
- **Prior:** Medium-Low to Medium (data already built and verified; one fast L0 screen settles the entire TFF positioning family).

---

### Rank 5 — `OSKEW-1`: Cross-tenor Treasury option skew differential (`OZF` vs `OZB`) into 5s30s curve *(DESERVES L0 SCREEN)*

- **Family:** Option-implied signals as futures inputs (`vol_options`, PARTLY TESTED — outright `VOL-1` rejected, cross-tenor curve skew untested).
- **Mechanism:** Option-implied yield skewness captures asymmetric institutional hedging demand (Bauer & Chernov, JF 2024). `VOL-1` failed on outright `ZN` partly because directional bond returns are noisy and trend-dominated over 1-month windows. Across tenors, however, `OZF` (5y) and `OZB` (30y) serve different hedgers (policy-path/mortgage hedgers in 5y vs pension/convexity hedgers in 30y). When 5y call skew (rally/easing protection) is abnormally rich relative to 30y call skew, the options market prices asymmetric front-end rally risk (curve steepening) ahead of futures (`DR#38` construction 4). Trading a DV01-neutral 5s30s futures curve removes outright level variance, stays uncorrelated with `EOM-1`, and uses options strictly as inputs.
- **Exact L0 rule:** Weekly on Fridays at 14:30 NY using Thursday's settled option marks (`available_at <= decision_at` from rebuilt `option_chain`). For both `OZF` and `OZB`, take the nearest standard monthly expiry with 15–45 calendar DTE and compute the 5-day moving average of 25-delta risk reversal (`RR25 = call_iv_25d - put_iv_25d`). Let `D_t = RR25_OZF - RR25_OZB`, z-scored over trailing 52 weeks (`z_t`). When `z_t >= +1.0`, hold DV01-neutral 5s30s steepener (long `ZF`, short `ZB`, USD 3k DV01/leg) from Friday 14:35 NY to next Friday 14:30 NY (5 sessions); mirror flattener when `z_t <= -1.0`. Secondary: 20-session hold or `OZF` vs `OZN` (5s10s).
- **Data paths:** `data/features/v1/option_chain/root=ZF/`, `data/features/v1/option_chain/root=ZB/`, `data/panels/rates_1m/` (`ZF`, `ZB`).
- **Expected gross vs round trip:** 0.6–2.0 bp gross per week against two-leg `desk-v1` RT ~0.09 bp -> **7x–22x RT**.
- **Closest failed signal:** `VOL-1` (monthly outright ZN on OZN skew: dev +3.20 t 1.23, val +2.24 t 0.47, rejected) and `FLY-1` (weekly fly, rejected). Differs by trading the *cross-tenor skew differential* (`OZF` minus `OZB`) into a DV01-neutral curve rather than outright ZN direction.
- **Literature pointer:** `research/lit/gemini_app/option_implied_futures_2026-12-07.md` (DR#38 construction 4); Bauer & Chernov (JF 2024, cited in `research/signals/VOL-1/` and `options_2026-12-03.md` #1).
- **Prior:** Low-Medium (DR#38 notes cross-tenor skew rests on vendor/in-sample evidence, but the rebuilt 2010–2026 option chain is ready and the test is cheap).

---

### Rank 6 — `FRINV-1`: Primary-dealer FR 2004 maturity-bucket inventory skew on 5s30s curve *(BORDERLINE — CHEAP CHECK)*

- **Family:** Dealer capacity & FR 2004 inventory (`regime_filter` / `positioning_flows`, UNTESTED).
- **Mechanism:** Primary dealers face tightest balance-sheet and VaR limits on long-duration (>11y) coupon inventory (Duffie et al. SR 1070; Fleming, Nguyen & Rosenberg 2024). Whereas `INV-1` measured only primary-market auction allotments on outright `ZN` and failed after 2010, weekly FR 2004 statistics report dealers' actual retained net coupon positions by maturity bucket. When dealers are unusually heavy in long-end (>11y) coupons relative to belly (3–6y) coupons, they demand excess yield compensation at the long end, forecasting subsequent 5s30s flattening as end investors absorb the inventory. Duration-neutral curve expression is uncorrelated with `EOM-1`.
- **Exact L0 rule:** Weekly on Thursdays at 16:25 NY (strictly after the 16:15 NY FR 2004 `available_at`, 8-day lag). Compute dealer net position in >11y coupons minus 3–6y coupons (using break-consistent FR 2004 keyids inside `SBP2013`/`SBN2013`/`SBN2015`, z-scored over trailing 52 weeks within each series break). When `z >= +1.5`, hold DV01-neutral 5s30s flattener (long `ZB`, short `ZF`, USD 3k DV01/leg) for 5 sessions; mirror steepener when `z <= -1.5`.
- **Data paths:** `data/funding/nyfed_primary_dealer.parquet`, `data/panels/rates_1m/` (`ZF`, `ZB`).
- **Expected gross vs round trip:** 0.5–1.5 bp gross per 5-session hold against two-leg `desk-v1` RT ~0.09 bp -> **5x–16x RT**.
- **Closest failed signal:** `INV-1` (5d post-settlement long ZN by auction allotment: dev +0.009 t 0.02, val −0.80, rejected) and `SUP-1` (monthly ex-SOMA supply/GDP, rejected). Differs by using *actual retained net inventory by maturity bucket* in a curve trade.
- **Literature pointer:** Duffie, Fleming, Keane, Nelson, Shachar & Van Tassel (NY Fed SR 1070, 2023, `CX-012` in `catalog.csv`); Fleming, Nguyen & Rosenberg (2024, cited in `research/signals/INV-1/review_r1.md` and `DR#42`).
- **Prior:** Low-Medium (harsh caveat: the 8-day FR 2004 reporting lag is slow, and `INV-1` + `DR#6` #54 indicate post-2010 dealer-inventory compensation shrank).

---

### Rank 7 — `MIDCOUP-1`: Mid-month coupon and redemption reinvestment bid (15th of month) *(BORDERLINE — CHEAP CHECK)*

- **Family:** Calendar & scheduled flows (`calendar_seasonality`, UNTESTED).
- **Mechanism:** On the 15th of each month—especially the quarterly refunding payment dates in February, May, August, and November—the Treasury distributes large coupon and principal redemption cash flows to bondholders. Real-money funds and insurers reinvest that cash into Treasury duration into the payment date, mirroring the forced index-reinvestment demand behind `EOM-1` (the sole admitted sleeve in ledger v1.1). Because the 15th sits in the middle of the month, active sessions have zero overlap with `EOM-1`.
- **Exact L0 rule:** Monthly on the business day on or immediately after the 15th (`T`), excluding any hold overlapping a scheduled FOMC statement day (~95 dev events). Weight each event causally by scheduled nominal coupon+redemption cash settling on `T` (computed from `data/cash/securities/` outstanding issues maturing or paying coupons on `T`, normalized by trailing 12-month median, clipped to `[0.5, 1.5]`; equal-weight as secondary). H1: long `ZN` (USD 3k DV01 × weight) from 15:00 NY on `T−2` to 15:00 NY on `T`. Secondary: quarterly refunding months (Feb/May/Aug/Nov) only.
- **Data paths:** `data/panels/rates_1m/` (`ZN`, `ZF`), `data/cash/securities/`, `configs/calendars/fomc_dates.csv`.
- **Expected gross vs round trip:** 0.5–1.5 bp gross per month against ZN `desk-v1` RT ~0.054 bp -> **9x–28x RT**.
- **Closest failed signal:** `INV-1` (long ZN for 5 sessions *after* settlement, rejected: dev +0.009, val −0.80) and `REF-1` (day before refunding estimates near month-end, rejected). Differs by targeting the *pre-payment* cash-reinvestment bid into the 15th rather than post-settlement supply absorption.
- **Literature pointer:** `research/lit/gemini_app/catalogue_2026-12-01.md` #7 (citing Fleming, Nguyen & Rosenberg 2024, bp size unreported); `GK-018` in `research/ideas/catalog.csv`.
- **Prior:** Low-Medium (harsh caveat: no paper reports a positive return size in bp; quarterly refunding 15ths alone are underpowered at 34 dev events, so monthly weighting is required).

---

### Rank 8 — `MBS-1`: Convexity-hedging continuation on large yield breaks near mortgage par *(BELOW BAR — SKIP)*

- **Family:** MBS convexity hedging (`positioning_flows` / `cross_asset`, PARTLY TESTED — `CVX-1` tested only 252-day records, 25 events).
- **Mechanism:** When 10-year yields break sharply while current mortgage rates sit near the weighted-average coupon of outstanding MBS, prepayment speeds jump and MBS servicers must buy duration into rallies and sell duration into selloffs, amplifying the move over the next 1–2 sessions (Hanson 2014; Malkhozov et al. 2016; NY Fed Liberty Street 2014). `CVX-1` required a 252-session yield record and got only 25 events; a 20-day high/low break > 8 bp (`GK-578`/`GM-416`) fires ~50 times in development and stays uncorrelated with `EOM-1`.
- **Exact L0 rule:** On sessions where the 15:00-to-15:00 `ZN` yield change exceeds 8 bp in absolute value AND breaks the trailing 20-session 15:00 yield high (or low) AND shares sign with the trailing 20-session yield change (optional gate: FRED `MORTGAGE30US` within 50 bp of its trailing 3-year mean). Hold `ZN` in the direction of the break from that 15:00 NY mark to the next session's 15:00 NY mark (1 session; secondary: 3 sessions).
- **Data paths:** `data/panels/rates_1m/` (`ZN`), plus free FRED `MORTGAGE30US` (if par-coupon gate is used).
- **Expected gross vs round trip:** 0.5–1.5 bp gross against ZN `desk-v1` RT 0.054 bp -> **9x–28x RT**, but 1-session sd ~6–8 bp puts validation MDE near 2.0–2.5 bp.
- **Closest failed signal:** `CVX-1` (L0 b1, 25 events, +0.29 bp t 0.17, stopped) and `TSM-1` (weekly trend, rejected). Differs by using an 8 bp 20-day breakout with trend alignment instead of rare 252-day records.
- **Literature pointer:** Hanson (JFE 2014) and Malkhozov, Mueller, Vedolin & Venter (RFS 2016) (cited in `batch_2026-12-06.md` CVX-1 and `GM-305`); NY Fed Liberty Street (2014, `GM-416`); Reuters (2025, `GK-578`).
- **Prior:** Low (**why skip:** regime-dormant whenever mortgages are far out of the money as in 2022–2024 per DR#35, and ~40–50 dev events fail the validation MDE gate).

---

### Rank 9 — `SPK-2`: Non-Chair Federal Reserve Board Governor & Vice Chair speeches *(BELOW BAR — SKIP)*

- **Family:** Fed speeches outside meetings (`event_macro`, PARTLY TESTED — `SPK-1` tested Chair speeches only).
- **Mechanism:** Central-bank inter-meeting speeches by non-Chair committee members move long-end yields as much as policy meetings in aggregate (Istrefi, Odendahl & Sestieri 2024, ECB evidence, `GM-123`). While `SPK-1` rejected Chair speeches (82 dev events; priced within 15 minutes), non-Chair Governors and Vice Chairs draw less real-time headline coverage and provide ~350–400 timestamped events in 2010–2018 inside `data/speeches/fed_board_speeches.csv`, potentially creating slower post-speech digestion on non-EOM days.
- **Exact L0 rule:** All non-Chair Board speeches/testimonies (Vice Chair, VC Supervision, Governor) in `data/speeches/fed_board_speeches.csv` outside blackout with `time_source == "pdf"` in 08:00–14:45 NY and no 08:30/10:00/13:00/14:00 scheduled release in `[S−5m, S+16m]`. Follow the sign of `ZN` (or `ZF`) 0→15m move from `S+16m` to `S+120m` (USD 3k DV01, `desk-v1`).
- **Data paths:** `data/speeches/fed_board_speeches.csv`, `data/panels/rates_1m/` (`ZF`, `ZN`), `configs/events/`.
- **Expected gross vs round trip:** 0.05–0.15 bp gross against ZN `desk-v1` RT 0.054 bp -> **1x–3x RT**.
- **Closest failed signal:** `SPK-1` (Chair speeches: H1 dev +0.143 bp t 0.83, matched non-speech days equal; H2 −0.219 bp, rejected). Differs by testing the 4x larger non-Chair Governor set.
- **Literature pointer:** Istrefi, Odendahl & Sestieri (Banco de España WP 2431, 2024/2025, `GM-123` in `catalog.csv` and `SHORTLIST.md` #3).
- **Prior:** Low (**why skip:** `SPK-1` already showed Chair speech impact finishes inside 15 minutes; non-Chair Board speeches carry less policy surprise, so post-15m continuation is even less plausible).

---

### Rank 10 — `TIPSAUC-1`: TIPS auction concession and post-auction rebound via nominal futures *(BELOW BAR — SKIP)*

- **Family:** Treasury supply / TIPS auctions (`auction_supply` / `cash_rv`, UNTESTED — excluded from `AUC-1`, `AUC-2`, `AUC-3`, `AUCRV-1`).
- **Mechanism:** TIPS auctions (5y, 10y, 30y; ~12/year) are far less liquid than nominal coupon auctions and remain heavily dealer-intermediated. Dealers hedge TIPS underwriting risk by selling duration in nominal futures into the 13:00 NY close and covering afterward (`DR#29` #10). TIPS auctions were explicitly filtered out of every prior auction study, leaving clean event dates uncorrelated with `EOM-1`.
- **Exact L0 rule:** All TIPS auctions (`inflation_index_security == "Yes"`, `closing_time_comp == "01:00 PM"`) in `configs/calendars/treasury_auctions_notes_bonds.csv` outside EOM-1 and FOMC days (~95 dev events). Map 5y -> `ZF`, 10y -> `ZN`, 30y -> `UB`. Short the mapped future 10:00–12:59 NY, then long 13:05–15:00 NY (secondary: long 13:05 NY to T+3 hedged vs `ZT`).
- **Data paths:** `configs/calendars/treasury_auctions_notes_bonds.csv`, `data/panels/rates_1m/` (`ZT`, `ZF`, `ZN`, `UB`).
- **Expected gross vs round trip:** 0.15–0.40 bp gross vs two-leg/two-window `desk-v1` RT ~0.10 bp -> **1.5x–4x RT** (most of the real TIPS concession sits in cash TIPS real yields, not nominal futures).
- **Closest failed signal:** `AUC-1` / `AUC-1b` (nominal auctions, holdout rejected −0.281 bp) and `AUCRV-1` (nominal hedged, rejected). Differs by testing illiquid TIPS auctions never previously screened.
- **Literature pointer:** `research/lit/gemini_app/daily_weekly_2026-12-07.md` (DR#29 #10, unverified note; no peer-reviewed paper in repo for nominal-futures-only TIPS auction spillover).
- **Prior:** Low (**why skip:** without 2010–2022 cash TIPS prices we cannot trade the actual cheapened asset; nominal-futures spillover is a weak proxy in a family where every nominal test died).

---

### Rank 11 — `SEMI-1`: 1-second non-news drift-burst and realized-semivariance fade *(BELOW BAR — SKIP)*

- **Family:** Microstructure / drift bursts (`microstructure`, PARTLY TESTED — `CX-056` quick-tested 338 days; `VOLREV-1` used 15m bars).
- **Mechanism:** Liquidity-driven "drift bursts" produce extreme one-sided 1-second return streaks without macro news and partly revert once the burst exhausts (Christensen, Oomen & Renò, J. Econometrics 2022; `DR#39` #4). In the 2026-11-28 quick test (`trials.csv` row 6), `CX-056` realized semivariance asymmetry added predictive information beyond plain 30m returns, and `VOLREV-1` noted exploratory reversion of >3x-volume moves in `ZB`/`UB`. Running on 1-second bars with immediate `+1s` fills tests the exact sub-minute burst mechanism.
- **Exact L0 rule:** Every minute 09:00–14:30 NY outside event windows (08:30, 10:00, 13:00 auctions, FOMC), compute 15-minute `RS_asym = (RS+ - RS-)/(RS+ + RS-)` and drift-burst t-statistic `T_db` from `ohlcv-1s` on `ZN` (secondary: `UB`). When `|T_db| > 4.0`, `|RS_asym| > 0.5`, and 15m volume > 2.5x trailing 20-day same-clock median, fade the burst at `t+1s` (cross immediately, `desk-v1`) and exit at `t+15m`.
- **Data paths:** `data/norm/v1/ohlcv-1s/` (`ZN`, `UB`), `data/ref/v1/rolls_volume.parquet`, `configs/calendars/`.
- **Expected gross vs round trip:** 0.05–0.12 bp gross vs `desk-v1` RT 0.054 bp (ZN) / 0.045 bp (UB) -> **1.0x–2.2x RT** (below the 3x L0 pass bar).
- **Closest failed signal:** `VOLREV-1` (15m bar volume, rejected −0.085 bp), `REV5PAS-1` (5m fade at t+1s, rejected: gross +0.021 bp = 0.39x RT), `OFI-1b` (closed use `none`). Differs by using 1-second path asymmetry and immediate `+1s` fills instead of 1m/5m bars.
- **Literature pointer:** Christensen, Oomen & Renò (J. Econometrics 2022, verified in `research/lit/gemini_app/intraday_edges_2026-12-07.md` source check); `CX-056` (`research/trials.csv` row 6).
- **Prior:** Low (**why skip:** every intraday reversal on ZN/UB has hit the ~0.02–0.10 bp gross ceiling and faded after 2020; without `trades`/`mbp-10` history back to 2010, price-only burst fading will not clear 3x RT).

---

### Rank 12 — `ZQZT-1`: 08:30 release next-meeting `ZQ` vs 2-year `ZT` surprise residual (`CX-210`) *(BELOW BAR — SKIP)*

- **Family:** 08:30 surprise decomposition (`event_macro`, UNTESTED; 08:30 holdout 2024-01..2025-07 still clean).
- **Mechanism:** After CPI and payrolls, the next-meeting Fed funds future (`ZQ`) reprices the immediate policy step while `ZT` reprices the two-year path (Healy & Jia, Cleveland Fed EC 2024-03, `CX-210`). An abnormally large 2-minute `ZT` move not explained by its trailing beta to `ZQ` isolates pure path/guidance news, which slower accounts could continue pricing over the next 25 minutes.
- **Exact L0 rule:** On CPI and NFP dates in `configs/events/us_bls_0830_2009_2026.csv` (2010–2018 dev). Compute 08:29→08:32 `ZT` yield change (`dZT`) and meeting-weighted next-FOMC `ZQ` rate change (`dZQ`). Residual `e = dZT - beta * dZQ` (trailing 24-event OLS beta). When `|e|` exceeds its trailing 24-event median and `dZQ != 0`, hold `ZT` in `sign(e)` from 08:33 to 09:00 NY (secondary: `ZQ`-hedged).
- **Data paths:** `configs/events/us_bls_0830_2009_2026.csv`, `configs/calendars/fomc_dates.csv`, `data/panels/rates_1m/` (`ZT`), `data/norm/v1/ohlcv-1m/` (`ZQ`).
- **Expected gross vs round trip:** 0.05–0.20 bp gross vs `ZT` `desk-v1` RT ~0.06 bp (if `ZQ`-hedged, `ZQ` `tick-v1` adds 0.25–0.50 bp and kills the trade outright).
- **Closest failed signal:** `GK-112C` (08:30 ride, rejected), `REL-1` (08:30 curve-agree ride, rejected −0.168 bp), `EVCRV-1` (08:30 2s10s fade, rejected), `INTRA-2` (event ridge, holdout A rejected). Differs by conditioning on `ZT` minus beta × next-meeting `ZQ`.
- **Literature pointer:** Healy & Jia (Cleveland Fed Economic Commentary 2024-03, `CX-210` in `research/ideas/catalog.csv` and `SHORTLIST.md` #17).
- **Prior:** Very Low (**why skip:** 2010–2015 ZLB zeroes out `dZQ` on most dev dates; `ZQ` hedging costs crush a 27-minute trade; four prior 08:30 studies proved post-release pricing finishes within ~1–2 minutes).

---

## 3. Summary recommendation

1. **Run one L0 batch (5 cards) on the newly built non-price local datasets:** `SWSP-1`, `SOMA-1`, `ECON-1`, `TFF-1`, `OSKEW-1`. Four of the five are DV01-neutral relative-value or spread trades; all five have full 2010–2022 local data, untouched holdouts (2023–2026), and near-zero structural correlation with `EOM-1`.
2. **Keep `FRINV-1` and `MIDCOUP-1` in reserve** as a small follow-up only if the first five yield fewer than two passes.
3. **Do not screen Ranks 8–12** (`MBS-1`, `SPK-2`, `TIPSAUC-1`, `SEMI-1`, `ZQZT-1`) and **do not re-open** intraday price/bar/TA/ML/lead-lag or unsigned-gamma lanes.
4. **Be realistic about the data boundary:** if the 5-card batch above fails to yield 2–3 passing sleeves, the local public futures-only data archive is effectively exhausted for standalone alpha. Further progress toward Sharpe 2–3 requires new data (historical `trades`/`mbp-10` back to 2019, historical cash CUSIP/CTD & repo, or issuance/consensus calendars) or expanding the tradable mandate.
