## 1. Additional Free `GLBX.MDP3` Products Worth Pulling ($0 under Standard)

All parent symbols use `stype_in="parent"` (`<ASSET>.FUT` or `<ASSET>.OPT`, where `<ASSET>` is the `asset` column in `definition`). Because CME option roots vary across weekly and serial series, run one free `$0` `definition` query (`ALL_SYMBOLS`, `security_type == "OOF"`) per year to verify exact `asset` strings before batching. Sizes below are rough uncompressed billable estimates (zstd on disk is ~3–5× smaller); option L0 should be streamed and reduced to outright calls/puts, final settlements, and OI.

* **Weekly & Short-Dated Treasury Options**: CME lists Mon–Fri weeklies (weeks `1–5`) across tenors:
  * **10Y (`ZN`)**: Mon `VY1–VY5`, Tue `GY1–GY5`, Wed `WY1–WY5`, Thu `HY1–HY5`, Fri `ZN1–ZN5`.
  * **30Y (`ZB`)**: Mon `VB1–VB5`, Tue `GB1–GB5`, Wed `WB1–WB5`, Thu `HB1–HB5`, Fri `ZB1–ZB5`.
  * **5Y (`ZF`)**: Mon `VF1–VF5`, Tue `GF1–GF5`, Wed `WF1–WF5`, Thu `HF1–HF5`, Fri `ZF1–ZF5`.
  * **2Y (`ZT`)**: Mon `VT1–VT5`, Tue `GT1–GT5`, Wed `WT1–WT5`, Thu `HT1–HT5`, Fri `ZT1–ZT5`.
  * **Ultra 10Y (`TN`)**: standard `OTN.OPT` is already planned; weeklies are Mon `VX1–VX5`, Tue `GX1–GX5`, Wed `WX1–WX5`, Thu `HX1–HX5` (verify Fri and Ultra Bond weeklies in `definition`).
  * *Research / Pull*: Isolates exact 0–5 DTE implied moves around FOMC, CPI, NFP, and 13:00 ET auctions, plus gamma-pinning/dealer-hedging flows. Pull L0 (`statistics`, `definition`, `ohlcv-1m`) + 12m L1 `trades` (~4–9 GB reduced).
* **Eurodollar & Fed Funds Options**: Legacy Eurodollar options (`GE.OPT`, plus mid-curves `E0`, `E2–E5`; verify `GE.OPT` vs `ED.OPT` in `definition`) supply 2010–2022 STIR vol/skew history before SOFR options gained liquidity. Fed Funds (`OZQ.OPT`) is planned; verify whether `ZQ.OPT` adds contracts. Pull L0 (`statistics`, `definition`, `ohlcv-1d`) (~2–5 GB reduced).
* **SOFR Mid-Curve & Weekly Options**: `SR3`, `S0`, `S2`, `S3` are planned; add 4Y/5Y mid-curves (`S4`, `S5`) and weekly mid-curves (`S01–S05`, `S21–S25`, `S31–S35`). Enables full forward rate-vol term structure and FOMC-week STIR event vol. Pull L0 + 12m L1 `trades` (~1–3 GB reduced).
* **Cross-Asset Options (IV & Skew Conditioners)**: E-mini S&P (`ES.OPT` + weeklies e.g. `E1A–E5A`), Nasdaq (`NQ.OPT` + `Q1A`), WTI Crude (`LO.OPT`), Gold (`OG.OPT`), Euro FX (`EUU.OPT`; verify `6E.OPT` vs `EUU.OPT`). Computes daily ATM IV, 25d skew, and CVOL-style simple variance as Book F regime/correlation-flip gates. Pull L0 `statistics` + `definition` + `ohlcv-1d` (~5–12 GB reduced); skip option BBO.
* **Micro Futures**: `MES`, `MNQ`, `M2K`, `MYM`, `MCL`, `MGC`, `M6E` (Micro Yield futures `2YY/5YY/10Y/30Y` are already in Wave A). Enables retail-vs-institutional volume/flow ratio (`MES/ES`) as a crowdedness conditioner. Pull L0 `ohlcv-1m` + `statistics` (~1.5–3 GB); defer L1 `trades` unless tested.
* **Crypto Futures & Options**: `BTC` 1m is planned; add `ETH`, `MBT`, `MET`, and options (`BTC`/`BTO`, `ETH`/`ETO` — verify roots). Captures weekend/24-7 risk sentiment leading into the Sunday 18:00 ET Globex open. Pull L0 `ohlcv-1m` + `statistics` + `definition` (~0.5–1.5 GB).
* **VIX-Like CME Products**: Cboe `VX` is on CFE (not free on `GLBX.MDP3`). CME **CVOL** (`TVL`, `TYVL`, `FXVL`, `CLVL`, `GCVL`) is a benchmark/index feed, not listed vanilla futures on Globex (confirm absence via `definition`). The only CME equity-vol future is **`VOLQ`** (Nasdaq-100 Vol futures; verify liquidity/cost). Best free substitute for MOVE/VIX/CVOL is computing simple variance directly from `OZN`/`ES`/`LO`/`OG`/`EUU` settlement marks.
* **Other Rates & BrokerTec**: **Confirmed: BrokerTec US Treasury cash is NOT on Databento** (requires CME DataMine / direct licensing). Eris SOFR swaps (`YIT/YIW/YIB/YIY`) and ETSS are already planned; check **MAC SOFR Swap futures** in `definition` (thin, L0 only if active).
* **Ags, Livestock, Softs & Remaining Energy/Metals**: CBOT grains/oilseeds (`ZC`, `ZS`, `ZW`, `ZM`, `ZL`, `KE`), CME livestock (`LE`, `GF`, `HE`), and NYMEX/COMEX (`RB`, `HO`, `PL`, `PA`) are free on `GLBX.MDP3`. **Softs (sugar, coffee, cocoa, cotton, OJ) are on ICE US, not CME.** Pull L0 `ohlcv-1m` + `statistics` (~3–5 GB) for food/energy inflation shocks and a multi-asset trend/carry book.
* **Additional G10 & EM FX Futures**: Add `6S` (CHF), `6N` (NZD), and EM FX `6M` (MXN), `6L` (BRL), `6Z` (ZAR), `6H`/CNH (offshore RMB — verify code). Useful for carry-unwind/risk-off lead-lag (`6J`/`6M`/`6S` vs `ZN`) and FX carry. Pull L0 `ohlcv-1m` + `statistics` (~1.5–3 GB).
* **Equity Sector Futures**: E-mini S&P Select Sectors: `XAF` (Financials), `XAE` (Energy), `XAK` (Tech), `XAV` (Health Care), `XAU` (Utilities), `XAI` (Industrials), `XAP` (Staples), `XAY` (Discretionary), `XAB` (Materials), `XAR` (Real Estate), `XAZ` (Comm Services; verify `XAC`). Intraday duration-proxy spread (`XAU`+`XAR`+`XAF` vs `XAK`) for rates conditioning. Pull L0 `ohlcv-1m` + `statistics` (<0.6 GB).
* **TAS / BTIC / TACO**: Treasury TAS (`ZTT`, `ZFT`, `ZNT`, `TNT`, `ZBT`, `UBT`), Energy/Metals TAS (`CLT`, `NGT`, `GCT`, `SIT`), Equity BTIC (`EST`, `NQT`, `YMT`, `RTYT` — verify), and Equity TACO (`ESQ`, `NQQ`, `RTQ`, Trade at Cash Open). High-signal rates features: Treasury TAS ticks directly measure 15:00 ET settlement-fixing demand (month-end index rebalancing); BTIC/TACO measure equity MOC/MOO imbalances spilling into UST. Pull L0 + 12m L1 `trades` (<0.8 GB total).
* **Blocks, EFPs, `statistics` & `status`**:
  * Off-book **Blocks, EFPs, and EFRPs** are **excluded** from `trades`/`tbbo`/`mbo`/`ohlcv`, but **included** in `statistics` `CLEARED_VOLUME` (`stat_type=6`). Thus `CLEARED_VOLUME - sum(electronic_volume)` yields a daily **off-book (Block + EFP) volume proxy** (also verify whether `stat_type=19` `BLOCK_VOLUME` populates on `GLBX.MDP3`; `definition` carries EFP/block eligibility flags).
  * Other key `statistics` types: `INDICATIVE_OPENING_PRICE` (`2`), `SETTLEMENT_PRICE` (`3`, filter `stat_flags` for final vs prelim and drop theoreticals), `OPEN_INTEREST` (`9`), `UPPER/LOWER_PRICE_LIMIT` (`17/18`). (`VOLATILITY` `14` / `DELTA` `15` are blank on GLBX.)
  * **`status` schema**: `action` (`StatusAction`: Pre-open, Trading, Paused, Halted, Cross), `reason` (`StatusReason`: Velocity Logic, LULD/price bands, MWCB L1–L3), `is_trading`/`is_quoting`. Essential for Book F gating and detecting Velocity Logic volatility shocks on `ZN`/`ES`/`NQ`. Also pull `statistics` + `status` for the 15 Wave-A cross-asset roots (~1–2 GB).

---

## 2. Data Quality & Known `GLBX.MDP3` Gaps

* **`metadata.get_dataset_condition`**: Query daily for `GLBX.MDP3` (and persist batch `condition.json`). Values: `available`, `degraded` (gaps or correctness issues), `pending`, `missing`.
* **Pre-2015-11-20 MDP 2 Legacy Era**: Before 2015-11-20, CME published system-priced implied/leg trades as standard Trade messages with prices far outside BBO (switched to volume-only post-2015-11-20). Because the legacy `TradeCondition` flag is not fully stripped, pre-2015-11-20 `ohlcv` bars can contain price spikes. Flag `is_mdp2_era`, run MAD/range outlier filters on pre-2015-11-20 bars, and report 2015-11-20+ vs 2010+ separately in validation.
* **Settlements & Next-Day Arrival**: Multiple prelim/final `stat_type=3` messages arrive per session; `OPEN_INTEREST` and `CLEARED_VOLUME` publish the **next UTC day**. Join accounting fields by `ts_ref` (CME session date), but enforce `ts_recv` as the causal availability timestamp in intraday backtests to prevent lookahead.
* **Implieds, Book Flags & Outages**: Separate outrights from calendar/butterfly spreads via `definition.instrument_class`; filter `F_BAD_BOOK` and verify Sunday GTC restatements (known edge case: missing `F_SNAPSHOT` flags on select dates). Explicitly blacklist exchange-outage dates (e.g., `2025-11-28` already flagged in [DATA.md](file:///Users/renjuncheng/Desktop/ust-alpha/docs/DATA.md#L16)).
* **Recording**: Maintain two small, versioned tables in `data/meta/`:
  1. `dataset_conditions.parquet` (`dataset`, `date`, `condition`, `checked_at_utc`).
  2. `quality_flags.parquet` (`root`, `session_date`, `condition`, `is_mdp2_era`, `bad_book_pct`, `missing_final_settle`, `velocity_logic_count`, `exclude_flag`, `reason`).

---

## 3. Local `data/` Architecture & `src/ustalpha/data/` Interface

Never commit `data/`; keep raw immutable, transforms deterministic, and queries DuckDB-native (already in [pyproject.toml](file:///Users/renjuncheng/Desktop/ust-alpha/pyproject.toml#L11)).

```text
data/
├── raw/glbx_mdp3/<schema>/<parent>/<YYYY>/          # immutable .dbn.zst + .manifest.json (sha256, cost==0, condition.json)
├── bronze/glbx_mdp3/<schema>/root=<R>/              # normalized Parquet (UTC ts_event/ts_recv, decoded prices, raw_symbol)
│   ├── year=<YYYY>/                                 # L0 schemas (ohlcv-1m, statistics, status): ~10–100 MB/file
│   └── session_date=<YYYY-MM-DD>/                   # L1/L3 schemas (trades, tbbo, mbo): ~50–250 MB/file (ZSTD-3, 128k row groups)
├── silver/                                          # canonical reference & roll tables
│   ├── definitions/year=<YYYY>/                     # instrument_id -> raw_symbol, asset, expiry, strike, underlying
│   ├── roll_schedule.parquet                        # deterministic T-1 volume/OI roll dates per root (dated contract kept)
│   ├── daily_stats.parquet                          # final settle, OI, cleared vol, off-book vol proxy, ts_available_utc
│   └── status_events.parquet                        # halts, Velocity Logic, session bounds
├── gold/                                            # derived research panels, explicitly versioned
│   ├── panel_rates_1m_v1/year=<YYYY>/               # dated contract, is_roll_day, session_date, _build_version
│   ├── panel_cross_1m_v1/year=<YYYY>/
│   ├── panel_micro_1m_v1/year=<YYYY>/               # reduced from mbo/tbbo; raw mbo pruned after 90d except event windows
│   └── panel_opt_iv_daily_v1/year=<YYYY>/           # computed ATM IV, 25d skew, simple variance
└── meta/
    ├── ingest_manifest.parquet                      # job_id, schema, parent, date_range, sha256, billable_gb, cost_usd
    ├── dataset_conditions.parquet
    ├── quality_flags.parquet
    └── catalog.duckdb                               # thin DB of VIEWS over Parquet globs (rebuilt idempotently; no copied data)
```

**`src/ustalpha/data/` API** (strict mypy, UTC tz-aware, no silent fallbacks per [CONTRIBUTING.md](file:///Users/renjuncheng/Desktop/ust-alpha/CONTRIBUTING.md#L18-L35)):
* `ingest.py`: enforces `get_cost == 0.0` pre-flight check, atomic download, SHA-256 verification, and idempotent resume from `ingest_manifest.parquet`.
* `catalog.py`: `DataCatalog(root)` opening `catalog.duckdb` read-only with typed accessors (`load_bars`, `load_trades`, `load_daily_stats`, `load_panel`) that require explicit `start_utc`, `end_utc`, and `asof_utc` (enforcing `ts_available_utc <= asof_utc` for statistics/definitions).
* `symbology.py`: `attach_active_contract(df, roll_rule="volume_t1")` keeping dated `contract` and `is_roll_day` so returns/rolling windows never cross rolls or session breaks.
* `quality.py`: auto-joins `quality_flags.parquet`; drops or raises on `exclude_flag` unless `allow_degraded=True` is explicitly passed.

---

## 4. Top 15 Additional Free Downloads (Ranked by Research Value / GB)

*(All strictly additive to Waves A–D in `docs/DATA_PLAN_STANDARD.md`; verify exact roots and `$0` quotes via `definition` + `get_cost`.)*

| Rank | Product / Parent Roots | Schemas & Window | Est. Size | Primary Research Value |
|---:|---|---|---|---|
| 1 | **Treasury TAS** (`ZTT`, `ZFT`, `ZNT`, `TNT`, `ZBT`, `UBT`) | L0 + 12m L1 `trades` | ~0.1–0.3 GB | Direct 15:00 ET settlement-fixing & month-end demand signal |
| 2 | **Equity BTIC & TACO** (`EST`, `NQT`, `RTYT`, `ESQ`, `NQQ`, `RTQ`) | L0 + 12m L1 `trades` | ~0.2–0.5 GB | Equity MOC/MOO index-basis flow spilling into UST |
| 3 | **10Y & 30Y Weekly UST Options** (`VY/GY/WY/HY/ZN1–5`, `VB/GB/WB/HB/ZB1–5`) | L0 reduced + 12m `trades` | ~2–5 GB | FOMC/CPI/NFP/auction event-day implied moves & gamma pinning |
| 4 | **2Y, 5Y & Ultra-10Y Weekly UST Options** (`VT/GT/WT/HT/ZT1–5`, `VF/GF/WF/HF/ZF1–5`, `VX/GX/WX/HX1–5`) | L0 reduced + 12m `trades` | ~2–4 GB | Front-end policy event vol vs belly/10Y vol slope |
| 5 | **Wave-A Cross-Asset `statistics` + `status`** (15 existing roots) | L0 (2010+) | ~1–2 GB | Velocity Logic halts, OI, off-book (block/EFP) volume proxy, clean rolls |
| 6 | **E-mini S&P & Nasdaq Options** (`ES.OPT`, `NQ.OPT` + weeklies) | L0 `statistics`/`definition`/`ohlcv-1d` | ~3–8 GB red. | Free daily equity IV/skew/CVOL proxy for Book F regime gates |
| 7 | **Legacy Eurodollar Options & Mid-Curves** (`GE.OPT`, `E0/E2/E3`) | L0 `statistics`/`definition`/`ohlcv-1d` | ~2–5 GB red. | Fills 2010–2022 STIR vol/skew history pre-SOFR |
| 8 | **SOFR 4Y/5Y & Weekly Mid-Curve Options** (`S4`, `S5`, `S01–05`, `S21–25`, `S31–35`) | L0 reduced + 12m `trades` | ~1–3 GB red. | Completes forward rate-vol curve & FOMC-week STIR variance |
| 9 | **S&P Select Sector Futures** (`XAF`, `XAE`, `XAK`, `XAV`, `XAU`, `XAI`, `XAP`, `XAY`, `XAB`, `XAR`, `XAZ`) | L0 `ohlcv-1m` + `statistics` | ~0.3–0.6 GB | Intraday rate-sensitive equity spread (`XAU+XAR+XAF` vs `XAK`) |
| 10 | **WTI, Gold & Euro FX Options** (`LO.OPT`, `OG.OPT`, `EUU.OPT`) | L0 `statistics`/`definition`/`ohlcv-1d` | ~2–4 GB red. | Commodity/inflation & FX vol/skew conditioners |
| 11 | **Additional G10 & EM FX** (`6S`, `6N`, `6M`, `6L`, `6Z`, `6H`/CNH) | L0 `ohlcv-1m` + `statistics` | ~1.5–3 GB | Carry-unwind (`6J`/`6M`/`6S`) lead-lag into UST + FX carry book |
| 12 | **CBOT Ags, Livestock & Refined Energy/Metals** (`ZC`, `ZS`, `ZW`, `ZM`, `ZL`, `KE`, `LE`, `GF`, `HE`, `RB`, `HO`, `PL`, `PA`) | L0 `ohlcv-1m` + `statistics` | ~3–5 GB | Inflation-shock features (crack/crush spreads) + multi-asset CTA/carry |
| 13 | **Micro Futures** (`MES`, `MNQ`, `M2K`, `MYM`, `MCL`, `MGC`, `M6E`) | L0 `ohlcv-1m` + `statistics` | ~1.5–3 GB | Retail-vs-institutional volume share sentiment feature |
| 14 | **Ether & Crypto Micros/Options** (`ETH`, `MBT`, `MET`, `BTC`/`ETH` opt) | L0 `ohlcv-1m` + `statistics` | ~0.5–1.5 GB | Weekend risk-sentiment lead into Sunday 18:00 ET UST open |
| 15 | **L1 `trades` for `ES`, `CL`, `6J`, `6E` (+ `VOLQ`/MAC L0 if active)** | 12m L1 `trades` / L0 | ~10–15 GB | Cross-asset signed order-flow lead-lag around 08:30 & FOMC |

---

### Citation & Verification Note
In this headless run, `search_web` only returned `vertexaisearch` grounding redirects (with no URL-fetch or shell tool permitted to resolve canonical links). Per standing rule 1, canonical `cmegroup.com` and `databento.com` URLs are omitted rather than guessed; every product root, `stat_type`, and `GLBX.MDP3` behavior above was checked against CME/Databento search summaries and marked where Claude should confirm via a `$0` `definition` / `get_cost` probe. Local repo facts cite [DATA.md](file:///Users/renjuncheng/Desktop/ust-alpha/docs/DATA.md), [CONTRIBUTING.md](file:///Users/renjuncheng/Desktop/ust-alpha/CONTRIBUTING.md), and [pyproject.toml](file:///Users/renjuncheng/Desktop/ust-alpha/pyproject.toml).
