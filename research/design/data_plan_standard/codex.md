## 1. Free download set

Use **`GLBX.MDP3` only**. Pull the oldest eligible depth first, then L1, then L0. The November 29 probe gives these initial UTC windows, with exclusive ends at `2026-11-29`: **L0 from `2010-06-07`, L1 from `2025-11-28`, depth from `2026-10-28`**. Use the ranked manifest in §5. For every exact symbol/schema/date batch, check coverage, size and `get_cost == $0` immediately before submission. Use daily DBN/Zstandard shards. The supplied sizes are uncompressed billable GB. Product launches and thin trading shorten usable history. [Databento pricing](https://databento.com/pricing-preview), [metadata API](https://databento.com/docs/api-historical/metadata?lang=python), [batch API](https://databento.com/docs/api-historical/batch/batch-submit-job)

After the core pull, add UST `ohlcv-1s` for event studies (**12.35 GB**, L0). Pilot OZN and SR3 option `statistics` and `definition` from 2018 onward, subject to listings. Expand after checking strike coverage. Full quoted option statistics plus definitions total **125.7 GB** before weeklies. Skip blanket STIR `mbp-1` (**1,710 GB**, or **789 GB** for SR3’s first 12 alone), STIR `mbp-10` (**660 GB/month**), UST `mbp-1` (**263 GB**), and full option `bbo-1m` (**280 GB** combined). Use dated ATM/wing quotes for specific hypotheses and targeted `mbp-1` for event-level OFI.

## 2. Rolling accumulation

**Run depth weekly and reconcile monthly.** Run L1 monthly. Append completed UTC partitions, retry missing days oldest first, and check overlap, schema coverage, checksums and output row counts before marking a partition complete. Refresh L0 statistics with overlap for late publications. Keep the archive private under the personal-use licence and confirm post-cancellation retention with Databento.

- **L1:** Keep UST one-second quotes for latency and cost, STIR/native spread minute quotes, and minute buy/sell/unknown volume, VWAP and counts. Preserve volume-clock buckets for VPIN and event TBBO slices for price impact. Discard bulk tape after reconciliation.
- **Depth:** Replay MBO from snapshots, respecting event order and resets. Keep one-second top-10 sizes and imbalance, plus minute depth percentiles, sweep/replenishment and depletion measures. Keep event and roll replay shards. Discard bulk depth after verification. Add targeted MBP-10 where it helps validate the reconstruction.
- **By June 30, 2027:** About **19 months L1**, **8 months depth** and **17 years L0** for continuously covered selections, assuming uninterrupted capture. The six already-held fronts extend daytime sampled quotes back to August 2025. Exclude the flagged November 28 incident and reserve an untouched post-November 20 block.

## 3. What becomes testable

These are representative tier-1/2 IDs across A–F. Tests needing official calendars, releases or fixings have that additional public-data dependency.

| Book | Testable with the free build | Remaining gap and proxy |
|---|---|---|
| **A · 5–60m** | CL-003 month-end flow using a historical same-clock denominator, GK-112/113/114 announcement dynamics, CX-067 curve confirmation, CX-030/200/202/231 STIR repricing and CX-300 auction rebound. | CX-001/002/008 require cash BBO/workups. Probe `2YY/5YY/10Y/30Y` for OTR-linked futures yields. CX-006 gets a CME-only thin-book test. CX-220/222 require matched option BBO and have a short sample. |
| **B · hours** | CL-022 auction pressure, GM-254 statement/presser decomposition in futures, GK-567 weekly-option flow, GM-440 equity/rates squeeze proxy. GM-250 is conditional on Eris quote and hedge coverage. | GM-307 still needs cash/repo. For GM-305/416, probe UMBS `45U/50U/55U/60U` for mortgage-price conditioning. Historical current-coupon duration and actual hedging flows remain gaps. |
| **C · 1–2d** | CL-025 closing imbalance, GM-426 CME curve RV, GK-568 weekly straddle marks, GK-272/273 and GM-235 with published fixings. | Cash RV, STRIPS, special repo and swaption gaps remain. Use futures calendars for roll pressure, option IV for rates volatility and SR1–ZQ for funding expectations. |
| **D · 3–10d** | GK-401 short-rate impulse, GM-457 meeting residual, CL-112/GK-027 with auction releases, CL-017/GK-509 with margin and funding releases. | CX-123/134 and GK-293 still lack cash carry and CTD economics. Native rolls and OI measure roll pressure. Probe `TBF3` for 13-week bill exposure, subject to liquidity. |
| **E · weeks+** | GM-237 deferred ZQ risk premium with ALFRED/EFFR, GK-171 with release-dated CFTC positioning, GM-265 with SOFR settlement IV and SEP vintages. | Long cash basis, on/off-run, inflation basis and OTC swap spreads remain blocked. Eris/Treasury gives a listed swap-spread proxy. |
| **F · conditioners** | CL-004/032, CX-074/076/460, GM-028/027/125 and GK-095 cover calendar, depth, impact, flow and equity/rates regimes. | CX-005 and CX-307 get short CME replay pilots. Cash-curve noise, true repo haircuts, foreign venues and older quote-era stress tests stay blocked. Use futures liquidity and published funding aggregates for regime proxies. |

[Yield futures](https://www.cmegroup.com/articles/2024/understanding-yield-futures.html), [UMBS futures](https://www.cmegroup.com/markets/interest-rates/mortgage/tba), [bill futures](https://www.cmegroup.com/articles/2023/understanding-13-week-treasury-bill-futures.html), [Treasury auctions](https://fiscaldata.treasury.gov/datasets/treasury-securities-auctions-data/), [NY Fed fixings](https://www.newyorkfed.org/markets/reference-rates/additional-information-about-reference-rates), [CFTC release schedule](https://www.cftc.gov/MarketReports/CommitmentsofTraders/ReleaseSchedule/index.htm)

## 4. Schema pitfalls

- **Clocks:** OHLCV is trade-only, omits empty intervals and stamps the start. Expose the bar at interval end. BBO uses interval-end `ts_recv`; `ts_event` refers to the last trade. Sampled last-sale data can repeat. TBBO gives the pre-trade BBO; retain unknown aggressors, including implied trades. Use real and merged BBO deliberately for spreads. [OHLCV](https://databento.com/docs/schemas/ohlcv), [BBO](https://databento.com/docs/schemas/bbo), [TBBO](https://databento.com/docs/schemas/tbbo), [Globex feed](https://databento.com/docs/datasets/glbx-mdp3)
- **Statistics and IV:** `stat_type` 3/6/9 identifies settle/cleared volume/OI. `ts_ref` is the reference date. Join as of publication via `ts_recv`, retaining preliminary/final and actual/theoretical flags. First settlements follow the settlement window; OI and cleared volume usually follow later. Build **settlement-mark IV** from the matched dated futures settle, strike, exact expiry, discounting and exercise convention. Flag theoretical and low-vega wings. Coverage starts at listing and depends on exchange publication. SR3 options began in 2020. [Statistics](https://databento.com/docs/schemas/statistics), [Globex publication rules](https://databento.com/docs/datasets/glbx-mdp3), [SOFR option launch](https://www.cmegroup.com/education/articles-and-reports/faq-options-3-month-sofr-futures)
- **Contracts and sessions:** Keep point-in-time definition changes, underlying IDs and strategy legs. CME delivery calendars and conversion factors are separate inputs; CTD selection still needs cash and financing. Continuous `c/n/v` means nearest expiry/prior-day OI/prior-day volume. Prices are unadjusted. Compute returns within dated contracts. Use UTC storage and product-specific CME session calendars, including holidays and the usual 17:00–18:00 ET break. Give overnight trades explicit entry and exit sessions. [Definitions](https://databento.com/docs/schemas/instrument-definitions), [symbology](https://databento.com/docs/conventions/symbology), [conversion factors](https://www.cmegroup.com/trading/interest-rates/us-treasury-futures-conversion-factor-lookup-tables.html), [trading hours](https://www.cmegroup.com/trading-hours.html)

## 5. Top downloads by research value per GB

UST = `ZT Z3N ZF ZN TN TWE ZB UB`. Use `.FUT` parents where listed, `.OPT` for option roots, and resolve native spreads and selected expiries to dated raw symbols.

| Rank | Download | Initial window / GB |
|---|---|---|
| 1 | UST parents, `statistics` / `definition` / `status` | L0 / **1.04** |
| 2 | UST parents, `ohlcv-1m` | L0 / **1.87** |
| 3 | UST parents, `trades`; use TBBO where pre-trade quotes matter | L1 / **4.38**, or **7.29** full TBBO |
| 4 | `SR1 SR3 ZQ` parents, `ohlcv-1m` / `statistics`; quote definitions separately | L0 / **7.08** |
| 5 | UST parents, `bbo-1s` | L1 / **9.27** |
| 6 | STIR parent `trades`; dated `bbo-1m` for nearest 13 SR1/ZQ months and 12 SR3 quarters | L1 / **2.13** tape; quote BBO |
| 7 | `TUT FYT NON NOB BOB`; `YIT YIW YIB YIY`, `ETU EWV EBN EYT`; bars/definitions/stats and dated `cbbo-1m` | L0/L1 / unquoted; **2 GB pilot cap** |
| 8 | `OZN OZB OZF OZT OUB OTN` and `SR3 S0 S2 S3 OZQ` option parents, `ohlcv-1m` and `trades`; quote ZN/ZF weekly roots separately | L0/L1 / **0.80 + 0.09** |
| 9 | `ES NQ RTY YM CL NG GC SI HG 6E 6J 6B 6A 6C BTC` parents, `ohlcv-1m` | L0 / **14.4** |
| 10 | UST `.v.0` fronts, `mbo`; retain resolved contract IDs | Depth / **~37** |

Eris packages pair YIT/ZT, YIW/ZF, YIB/ZN and YIY/TN. Use actual leg ratios and dated DV01; their IMM-start exposure differs from matched-maturity OTC invoices. Weekly options have separate roots. [CME Eris spreads](https://www.cmegroup.com/articles/2024/trading-swap-spreads-with-futures-a-primer-for-eristreasury-swap-spreads.html), [CME weekly codes](https://www.cmegroup.com/markets/interest-rates/weekly-treasury-options.html)

**Build first:** (1) dated minute panel with roll-safe labels and execution costs, (2) signed flow and volume-clock panel, (3) depth and queue-recovery panel, (4) dated STIR policy path from 2018 with known fixings stripped from ZQ/SR1 monthly averages and SR3 IMM compounding, and (5) settlement IV/skew/OI surfaces. [CME STIR conventions](https://www.cmegroup.com/education/articles-and-reports/trading-us-money-market-spreads-with-sofr)
