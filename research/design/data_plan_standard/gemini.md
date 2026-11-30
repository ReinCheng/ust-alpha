### 1. The Free Download Set (`GLBX.MDP3`, $0 under Standard)

All pulls target **`GLBX.MDP3`** only ([GLBX.MDP3 docs](https://databento.com/docs/venues-and-datasets/glbx-mdp3); [Databento pricing](https://databento.com/pricing)) and must pass a fail-closed `metadata.get_cost(...) == 0.0` guard before downloading. Sizes below are **uncompressed billable GB** from [STANDARD_FREE.md](file:///Users/renjuncheng/Desktop/ust-alpha/research/data_quotes/STANDARD_FREE.md); delivered `.dbn.zst` files are typically 3–5× smaller on disk (715 GB free).

Use **`stype_in="parent"`** for L0 and compact L1 schemas so we capture all outright expiries (rolls, carry, STIR strips) plus native spreads/packs/TAS. Never archive continuous (`ROOT.v.0`) as canonical data; use continuous/front-contract targeting **only** where `parent` blows up on spreads/options.

#### Priority Order (Rolling-Window Expiry First)

| Batch | Dataset / Symbols (`GLBX.MDP3`) | Symbology | Schemas | Window | Uncomp. GB | Action |
|---|---|---|---|---|---:|---|
| **0a (Urgent: 1m cliff)** | UST 8 front (`ZT, Z3N, ZF, ZN, TN, TWE, ZB, UB`) | `ROOT.v.0` (+ `.v.1` roll wk) | `mbo` | 2026-10-28→now | **37.0** | Pull Day 1; build 1s/1m depth+queue features, keep event windows, discard bulk raw |
| **0b (Urgent: 12m cliff)** | UST 8 (`ZT..UB`) | `parent` | `tbbo`, `bbo-1s` | 2025-11-28→now | **7.29 + 9.27** | Pull Day 1; `tbbo` supersedes `trades`, fixes 8.6–16.3% flow gap; `bbo-1s` adds 24h Globex + `Z3N`/spreads |
| **0c (Urgent: 12m cliff)** | STIR (`SR3, SR1, ZQ`); UST & SOFR opts | `parent` | `trades` | 2025-11-28→now | **2.13 + 0.09** | Pull Day 1; captures outright + native spread/pack prints |
| **0d (Urgent: 12m cliff)** | Cross-asset core (`ES, NQ, CL, GC, 6E, 6J`; opt. full 15) | `ROOT.v.0` (or `parent`) | `trades` | 2025-11-28→now | **~10–12** (24.5 all 15) | Aggregate to 1m signed vol/VWAP, then discard raw tape |
| **1a (L0 Core)** | UST 8 (`ZT..UB`) | `parent` | `ohlcv-1m`, `ohlcv-1s`, `statistics`, `definition`, `status` | 2010-06-07→now | **15.26** | Permanent Silver backbone (16y 1s event windows + 1m panel) |
| **1b (L0 STIR)** | `SR3, SR1, ZQ` | `parent` | `ohlcv-1m`, `statistics`, `definition`, `status` | 2010-06-07→now | **~9.0** (`2.75+4.33+def`) | Quote `definition`/`status` first; permanent Silver |
| **1c (L0 Swaps/ICS)** | Eris SOFR (`YIT, YIC, YIW, YIB, YIY, YIE`, ETSS `ETU, EWV, EBN, EYT`) + UST ICS (`TUT, FYT, NOB, BOB`) | `parent` / raw | `ohlcv-1m`, `statistics`, `definition` | Launch→now | **<1.0** *(est., quote first)* | Verify availability & $0 quote first; CME swap/invoice-spread proxy |
| **1d (L0 Cross-Asset)** | 15 CME roots (`ES..BTC`) + All CME daily | `parent` / all | `ohlcv-1m` (15), `ohlcv-1d` (all) | 2010-06-07→now | **14.4 + 4.0** | Plus `statistics`/`definition` on the 15 roots (~<2 GB) |
| **2 (L0 Options, staged)** | `OZN..OTN` + `SR3/S0/S2/S3/OZQ` | `parent` | `ohlcv-1m`, `ohlcv-1d`, `statistics`, `definition` | 2018→now, then 2010–17 | **126.7** raw → **<5 GB** Parquet | Stream by year; filter `definition` to outright `'C'/'P'` & `statistics` to final settle/OI; drop raw |

*(Uncertainty: confirm live `TWE` and Eris/ETSS symbol coverage via `metadata.get_dataset_range` and `get_billable_size` before pulling; [data_design_grok.md](file:///Users/renjuncheng/Desktop/ust-alpha/research/design/data_design_grok.md#L37) flags `TWE` may be inactive.)*

#### What to Skip (and Why)
- **STIR `mbp-1` (1,710 GB; SR3 first-12 alone is 789 GB) and `mbp-10` (660 GB/mo):** Exceeds free disk (715 GB) and is dominated by implied-engine quote chatter across packs/bundles. Use STIR `trades` (2.13 GB) + `bbo-1m` restricted to front 12 `SR3`/`SR1`/`ZQ` outrights (quote first).
- **UST `mbp-1` 12m (263 GB / 236 GB front):** Redundant with `tbbo` (7.29 GB) + `bbo-1s` (9.27 GB) for 5–60m research; sub-second quote-flicker signals already died at ~0.57 bps crossing cost ([DATA.md](file:///Users/renjuncheng/Desktop/ust-alpha/docs/DATA.md#L27)).
- **UST `mbp-10` 1m (253 GB / 196 GB front):** Strictly dominated by front `mbo` (37 GB, 5.3× smaller), from which exact L2 depth plus queue-position features can be rebuilt locally (caveat: `mbo` omits implied-in/out levels; pull tiny `cmbp-1` windows only if testing implied spread liquidity like CX-307).
- **Options `bbo-1m` 12m (167 GB UST + 113 GB SOFR = 280 GB):** Bloated by thousands of dead strikes/spreads emitting every minute. Skip parent; if needed for FOMC/weekly wing studies (CX-220/222), pull only ATM±10 strikes on event dates after quoting.
- **Standalone UST `trades` (4.38 GB):** Strict subset of `tbbo` (7.29 GB).

---

### 2. Rolling Windows & Monthly Accumulation Job

Because Standard provides rolling 12m L1 and rolling 1m L2/L3, local accumulation turns a $199/mo subscription into a growing archive. **Legal/licence gate:** confirm in writing with Databento support whether downloaded/derived data may be retained after cancelling Standard Personal.

#### Monthly Pipeline Architecture
Run on the **2nd business day of each month** for `[M-1_start, M_start)` (plus a **weekly cron for `mbo`** so a failed job has 3 weeks of recovery margin before the 30-day cliff). Every step asserts `get_cost() == 0.0` and writes SHA-256 manifests.

1. **Pull & Keep Compact (Bronze `.dbn.zst` + Silver Parquet, ~1.5–2.5 GB/mo compressed):**
   - L0 incremental (`ohlcv-1m`, UST `ohlcv-1s`, `statistics`, `definition`, `status`) across UST, STIR, cross-asset, Eris/ICS, and filtered options.
   - L1: UST parent `tbbo` (~0.61 GB/mo uncomp.), UST parent `bbo-1s` (~0.77 GB/mo), STIR parent `trades` (~0.18 GB/mo), options `trades` (~0.01 GB/mo). Materialize 1m signed-flow Silver tables (buy/sell/unknown vol, VWAP, trade count, effective half-spread).
2. **Pull, Aggregate, Then Discard Raw:**
   - **Cross-asset core `trades`** (~1–2 GB/mo uncomp.) → aggregate to 1m signed vol/VWAP/trade count → **discard raw tape**.
   - **UST front `mbo`** (~37 GB/mo uncomp., ~9 GB `.dbn.zst`) → replay LOB locally (snapshotting only on `F_LAST`) into:
     - **1-second depth/queue Parquet** (07:00–17:00 ET) & **1-minute depth/queue Parquet** (24h): L1/L3/L5/L10 sizes & order counts, multi-level OBI/OFI, depth-weighted microprice, add/cancel/modify/sweep intensity, depleted-side seconds (CX-074), and queue-recovery half-life (CX-005) (~0.5–1.0 GB/mo).
     - **Raw event-window MBO extracts** (±15m around CPI, NFP, FOMC, 13:00 auctions, month-end 15:00/16:00; ~1–2 GB/mo compressed).
     - After checksum + volume reconciliation against `tbbo`/`ohlcv-1s`, **discard bulk full-month raw `mbo`** (saves ~70–90 GB/yr).

#### Accumulated History by Mid-2027 (2027-06-30, +7 Months from 2026-11-29)
- **L0 (`ohlcv-1s/1m`, `statistics`, `definition`):** **~205 months (~17.1 years)** for UST/legacy CME (2010-06 → 2027-06); **~9 years** for `SR3`/`SR1` (2018+).
- **UST `bbo-1s`:** **23 months** US-hours on core 6 (combining existing `Signal_research` 2025-08→2026-11-20 + 7-day bridge + Standard) and **19 months** full-24h Globex on all 8 roots + spreads (2025-11-28→2027-06-30).
- **L1 `tbbo` / `trades` (signed flow):** **19 months** (2025-11-28→2027-06-30; **7+ months genuinely untouched OOS** after 2026-11-20).
- **L3 `mbo`-derived 1s/1m depth & queue:** **8 months** (2026-10-28→2027-06-30).

---

### 3. What This Unlocks (Books A–F), Blocked Ideas, and $0 Proxies

Combining CME Standard with $0 public data ([Treasury Fiscal Data](https://fiscaldata.treasury.gov/datasets/treasury-securities-auctions-data/), [FRED/ALFRED](https://fred.stlouisfed.org/docs/api/fred/alfred.html), NY Fed Markets API for SOFR/TGCR/EFFR/SRF/ON RRP/SOMA/dealers, OFR funding monitors, CFTC TFF):

- **Book A (Intraday 5–60m):**
  - *Unlocked:* 16y L0 tests of auction inverted-V & reopening residuals (`CX-300`, `CX-111`, `CX-440`, `CX-238`, `GK-025`), month-end 15:00 vs 16:00 strike (`CL-003`, `GK-134`), FOMC statement/presser & target-vs-path shocks (`CX-030`, `CX-200`, `CX-202`, `CX-231`, `GK-308`, `GK-309`, `GM-259`), post-print vol/volume & calendar momentum (`GK-114`, `GK-291`, `GM-017`, `GM-118`, `CL-020`, `GK-281`), serial option strike-OI attraction (`CX-028`). 12–19m L1 + 1–8m MBO unlock post-news quote migration, OFI/herding/thin-book flow, and SR3 synthetic-leg filtering (`CX-006` futures-only, `CX-067`, `CX-103`, `CX-243`, `CX-304`, `CX-314`, `GK-112`, `GK-113`, `GK-115`, `GM-084`, `GM-114`, `GM-120`, `GM-311`).
  - *Blocked:* BrokerTec workup/iceberg/cash-futures basis (`CX-001`, `CX-002`, `CX-004`, `CX-008`, `GM-064`), CUSIP cash/repo/buyback/OTR-OFR (`CX-015`, `CX-016`, `CX-021`, `CX-059`, `CX-094`, `CX-106`, `CX-131`, `CX-146`), intraday OTC SOFR OIS/SDR/TIPS/TBA/Kalshi (`CX-009`, `CX-026`, `CX-031`, `CX-040`, `CX-226`, `CX-310`, `GM-240`), pre-2025-11 intraday option BBOs (`CX-220`, `CX-222`), and paid macro survey dispersion (`CX-037`, `CX-038`).
- **Book B (Intraday hours):**
  - *Unlocked:* Auction dealer-share pressure (`CL-022`), TGCR coupon-issuance beta (`GK-263`), FOMC multi-factor STIR/UST decomposition (`GM-254`), Eris vs UST invoice spreads (`GM-250`), weekly-option event volume (`GK-567`), CTA/ES squeeze (`GM-440`).
  - *Blocked:* Cash+OIS 2×2 unwind classifier (`GM-307`), intraday MBS TBA/credit swap-spread flow (`GM-305`, `GM-416`, `GM-461`), intraday Gilt (`GK-573`).
- **Book C (Overnight 1–2d):**
  - *Unlocked:* Full STIR/repo turn/quarter-end/FHLB/SRF/TGA suite (`CX-212`, `GK-009`, `GK-012`, `GK-272`, `GK-273`, `GK-404`, `GK-405`, `GK-408`, `GK-551`, `GK-552`, `GK-558`, `GM-235`, `GM-238`, `GM-242`, `GM-249`), overnight imbalance×variance (`CL-025`), buyback-adjusted net issuance (`GM-241`), curve RV (`GM-426`), Monday/top-left EOD vol (`GK-564`, `GK-568`), equity-tail spillover (`GM-261`).
  - *Blocked:* Cash CUSIP spline/STRIPS/TRACE/SOMA specialness/bill flies/swaptions/Gilts/JGBs (`CL-014`, `CX-110`, `CX-113`, `CX-117`, `CX-122`, `CX-221`, `GK-160`, `GK-164`, `GM-136`, `GM-164`).
- **Book D (Multi-day 3–10d):**
  - *Unlocked:* STIR/funding/unsecured-tail/TGA trades (`CL-018`, `CL-033`, `CX-301`, `CX-306`, `GK-278`, `GK-315`, `GM-246`, `GM-248`, `GM-315`, `GM-405`, `GM-417`, `GM-457`), auction investor-class & curve reversal (`CL-112`, `GK-027`, `GK-401`), roll/margin fragility (`CL-017`, `GK-509`, `GK-566`, `GK-572`, `GK-576`), breakeven/MBS-proxy regimes (`GM-284`, `GK-400`).
  - *Blocked:* CTD net basis & delivery option (`CL-101`, `CX-123`, `GK-293`, `GK-513`), cash OTR/OFR/STRIPS/TIPS/bills (`CX-109`, `CX-112`, `CX-114`, `GK-159`, `GM-131`, `GM-133`, `GM-138`), OTC OIS swap spreads (`CL-124`, `GM-155`, `GM-302`), Bund/Gilt/CGB/JGB (`GK-124`, `GM-179`, `GM-183`, `GM-314`).
- **Book E (Weeks+):**
  - *Unlocked:* CFTC TFF positioning (`GK-171`), deferred `ZQ` risk premium (`GM-237`, `CX-207`), `SR3` option skew/risk reversal (`CX-436`, `GM-265`), ACM term premia/r*/QT net duration supply (`GM-160`, `GM-272`, `GM-285`, `GM-316`), EFFR-IORB/FBO regimes (`GK-554`, `GK-557`), steepener+vol (`GM-444`).
  - *Blocked:* Funded basis carry/haircuts (`CL-114`, `CX-425`, `GK-501`, `GK-502`), OTC swap spreads (`CL-027`, `CL-103`, `GK-418`, `GM-456`), cash OTR/OFR & TIPS inflation basis (`CL-106`, `GM-134`, `GM-163`), swaptions (`GK-268`).
- **Book F (Conditioners):**
  - *Unlocked:* High unlock rate—microstructure/liquidity/tail/calendar/positioning/funding gates (`CL-004`, `CL-008`, `CL-024`, `CL-032`, `CL-034`, `CL-102`, `CX-005`, `CX-010`, `CX-011`, `CX-074`, `CX-076`, `CX-133`, `CX-460`, `GK-031`, `GK-095`, `GK-122`, `GK-262`, `GK-409`, `GM-027`, `GM-028`, `GM-030`, `GM-079`, `GM-115`, `GM-125`, `GM-239`, `GM-410`, `GM-414`).
  - *Blocked:* Cash CUSIP noise/TRACE/OTC swap-spread/Gilt/Bund gates (`CL-104`, `CL-125`, `CX-432`, `GK-178`, `GM-162`, `GM-194`, `GM-419`).

#### Best $0 Proxies for Blocked Ideas (and Limits)
1. **Invoice / SOFR swap spreads (`GM-250`, `CL-124`, `CL-104`):** **CME Eris SOFR Swap Futures** (`YIT` 2Y, `YIW` 5Y, `YIB` 7Y, `YIY` 10Y, `YIE` 30Y) and native **ETSS spreads** (`ETU`, `EWV`, `EBN`, `EYT`) inside `GLBX.MDP3` (search-verified product codes; confirm history/liquidity in `definition`). *Limit:* thinner intraday tape and shorter history than OTC swaps.
2. **Implied-vol / skew / swaption proxy (`CX-029`, `CX-206`, `CX-436`, `GM-239`, `GM-265`, `GK-564`):** Build a **daily EOD Black-76/American IV, 25Δ skew, and model-free variance history (2010+)** from `OZN/OZF/OZB/OZT` + `SR3/S0/S2/S3/OZQ` `statistics` (final settlement per strike) + `definition`. *Limit:* EOD only (post-settlement), American early-exercise approximation, sparse deep-OTM strikes where CME omits zero-OI/zero-vol settlements.
3. **Policy path / OIS curve (`CX-030`, `CX-200`, `CX-209`, `GM-254`):** 1m + daily strip from `ZQ` (1–13m), `SR1` (1–12m), `SR3` (1–12Q) + NY Fed fixings ([CME SOFR overview](https://www.cmegroup.com/education/articles-and-reports/understanding-sofr-futures)). *Limit:* `SR3` begins May 2018; convexity bias on deferred `SR3` requires adjustment from `SR3` option IV.
4. **CTD / Futures DV01 (for bp-of-yield targets across Books A–E):** Approximate daily CTD, conversion factor, and DV01 from CME deliverable rules ([CME UST basics](https://www.cmegroup.com/trading/interest-rates/basics-of-us-treasury-futures.html)) + Treasury Fiscal Data CUSIPs + FRED daily par curve + futures settles. *Limit:* accurate within ~1–2% for DV01 scaling, but cannot resolve 1–2 bp net-basis arbitrage.

---

### 4. Schema-Specific Pitfalls

1. **`ohlcv-*` trade-only bars & timestamps ([Databento OHLCV](https://databento.com/docs/schemas/ohlcv)):** Bars build strictly from trades and **omit empty intervals**—reindex onto a venue session grid and track staleness rather than treating missing rows as zero return. `ts_event` is the **inclusive interval start** (`08:30:00` bar closes at `08:31:00`); using it at `08:30` is lookahead. **`ohlcv-1d` slices at UTC midnight**, splitting CME Globex sessions across two days—always build session-aligned daily bars from `ohlcv-1m` + `status`.
2. **Interval `bbo-*` vs `tbbo`/`trades` ([Databento BBO](https://databento.com/docs/schemas/bbo); [Databento trades](https://databento.com/docs/schemas/trades); [BBO blog](https://databento.com/blog/bbo-schemas)):** `bbo-1s`/`bbo-1m` stamp interval **end** in `ts_recv` (opposite of `ohlcv`) and only carry last sale (which can forward-fill and covered just 8.6–16.3% of volume in [DATA.md](file:///Users/renjuncheng/Desktop/ust-alpha/docs/DATA.md#L21)). Use `tbbo`/`trades` for signed flow and track unknown-side (`side='N'`) share.
3. **`statistics` publication-time lookahead (search-verified Databento docs):** Each row holds one `stat_type` (`SETTLEMENT_PRICE`, `OPEN_INTEREST`, `CLEARED_VOLUME`; prices scaled `1e-9`; missing quantities = `INT64_MAX`). **`ts_ref` is the trade session date, NOT availability time.** CME UST settlement is struck 13:59:30–14:00:00 CT (15:00 ET; [CME settlements](https://www.cmegroup.com/market-data/settlements/settlements-details.html)), publishing preliminary then final updates (`stat_flags` bit 0 = final, bit 1 = actual, bit 2 = tick-rounded, bit 3 = intraday). **Open Interest** publishes after clearing (overnight/next morning). Never join intraday features on `ts_ref == date`; enforce `ts_recv <= decision_ts`. CME also omits settlement/OI for zero-volume/zero-OI instruments.
4. **`definition` scope & options bloat:** Provides specs (`raw_symbol`, `underlying`, `instrument_class`, `strike_price`, `expiration`, tick size), **not** cash deliverable baskets, CTDs, or conversion factors. Parent pulls include calendar spreads, TAS, and—for options (**67 GB** combined)—millions of daily-repeated User-Defined Instruments (UDIs/spreads). Filter futures to `instrument_class=='F'` before roll logic and options to `'C'/'P'` during ingestion.
5. **Continuous symbology (`ROOT.v.0`, `.c.0`, `.n.0`):** Prices are **unadjusted** (roll gaps corrupt naive returns), mappings switch at **UTC midnight** (mid-Globex evening session!), and `.v.0` can flip-flop around rolls/holidays. Store raw dated contracts and build a monotonic, session-aligned T-1 roll table; mask targets crossing any roll.
6. **Session boundaries & clock shifts ([CME trading hours](https://www.cmegroup.com/trading-hours.html)):** Globex maintenance is **17:00–18:00 ET** daily (never cross). Separate **15:00 ET** CME futures settlement from **16:00 ET** Bloomberg index strike (moved from 15:00 ET on **2021-01-14**; 2-day lockout from **Aug 2025**; [data_design_codex.md](file:///Users/renjuncheng/Desktop/ust-alpha/research/design/data_design_codex.md#L94)). Account for US/EU DST mismatch weeks.
7. **L2/L3 flags & implied liquidity:** Only snapshot `mbo`/`mbp-10` on **`F_LAST`** (end-of-event); filter bad-book flags (e.g., 2025-11-28 incident in [DATA.md](file:///Users/renjuncheng/Desktop/ust-alpha/docs/DATA.md#L18)). Remember `mbo` excludes CME implied-in/out depth, while outright `trades` include synthetic leg fills from spread matches.

---

### 5. Top 10 Downloads (Value / GB) & Top 5 Free Derived Datasets

#### Top 10 Downloads by Research Value per GB
1. **UST 8 `statistics` + `definition` + `status` (parent, 2010+) — 1.04 GB:** Rolls, daily OI/settles, specs, halts for 16y.
2. **UST 8 `ohlcv-1m` (parent, 2010+) — 1.87 GB:** Full-session 16y core bars + calendar spreads for all Books A–F.
3. **Eris SOFR (`YIT..YIE`, ETSS) + UST ICS (`TUT/FYT/NOB/BOB`) `ohlcv-1m`/`statistics`/`definition` — ~<1 GB:** Only $0 swap/invoice-spread and single-ticket curve proxy.
4. **UST & SOFR options `trades` (12m) + `ohlcv-1m` (2010+) — 0.89 GB:** 16y intraday option activity + 12m exact prints.
5. **STIR (`SR3, SR1, ZQ`) `ohlcv-1m` + `statistics` (parent, 2010+) — 7.08 GB:** Entire policy-path and funding-stress suite.
6. **STIR (`SR3, SR1, ZQ`) `trades` (parent, 12m) — 2.13 GB:** Signed STIR outright & native calendar/pack flow.
7. **UST 8 `tbbo` (parent, 12m) — 7.29 GB:** 100% aggressor flow + pre-trade BBO; fixes the 9–16% flow blind spot.
8. **UST 8 `bbo-1s` (parent, 12m) — 9.27 GB:** 24h 1s quotes across all 8 roots/spreads for latency & cost calibration.
9. **UST 8 `ohlcv-1s` (parent, 2010+) — 12.35 GB:** 16y of 1s event dynamics (~190 CPIs/NFPs, ~130 FOMCs, ~930+ auctions).
10. **Cross-asset 15 roots `ohlcv-1m` (14.4 GB) + All-CME `ohlcv-1d` (4.0 GB) — 18.4 GB:** Broad regime/beta conditioners and daily universe. *(Next in queue: UST front `mbo` 1m at **37 GB** to start L3 accumulation, and streamed options `statistics`+`definition` at **125.7 GB raw → <5 GB Parquet**.)*

#### Top 5 Free Derived Datasets to Build
1. **Canonical 1m Multi-Asset & Signed-Flow Panel (`panel_1m_v2`):** 16y `ohlcv-1m` + monotonic T-1 rolls + 12m→19m `tbbo` 1m buy/sell/unknown flow & VWAP + contract × minute-of-day × event-regime execution-cost table from `bbo-1s`.
2. **Approximate Point-in-Time CTD / CF / Futures DV01 Table (2010+):** CME rules + Treasury Fiscal Data CUSIPs + FRED par curve + CME settles → enables `_bp` yield targets and DV01-neutral curves/flies across all books.
3. **Daily EOD Treasury & SOFR Option IV, Skew & CVOL Surface (2010+):** Filtered options `statistics` + `definition` → ATM vol, 25Δ risk reversal, butterfly, model-free variance, and strike-OI pin maps.
4. **Implied Policy-Path & Funding-Stress Panel (2018+):** `ZQ`/`SR1`/`SR3` forward curve + meeting-jump probabilities + NY Fed SOFR/TGCR/EFFR/IORB/SRF/TGA + OFR repo + CFTC TFF.
5. **1s Microstructure Depth, Queue & Event-Window Store:** Monthly front-UST `mbo` reduced to 1s/1m L1–L10 depth/OFI/sweep/queue-recovery features, joined to 16y ±30m 1s OHLCV event slices.
