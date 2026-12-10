# Data inventory and gaps (audited 2026-11-27)

This audit covers the legacy Databento archive used in notebook 00. The newer builders and
research readers use the repository's local data tree. [Local data layout](DATA_LAYOUT.md)

## 1. What we already have — `~/Desktop/Signal_research/data/` (read-only for this project)

Pulled by the earlier Gemini project from Databento `GLBX.MDP3` ($119.81 of the $125 starter credit). Independently re-checked by Claude with DuckDB.

| Item | Detail |
|---|---|
| Instruments | ZT, ZF, ZN, TN, ZB, UB front contract (`ROOT.v.0`, T-1 volume roll; dated `contract` kept on every row) |
| Window | 2025-08-01 → 2026-11-20, **339 trading days (~16 months)**, 6/6 symbols complete |
| Session | 07:00–16:59 ET only (no Asia/London) |
| Schemas | `ohlcv-1s`, `bbo-1s` (top of book sampled each second + last trade px/size/**aggressor side**), `statistics` (OI, settlement) |
| Raw | 1,017 `.dbn.zst` files (1.24 GiB) + SHA-256 manifests |
| Clean | Hive-partitioned Parquet `data/futures/market/{bars,bbo,statistics}/source=databento/symbol=*/session_date=*` |
| Derived | `data/futures/derived/panel_1m.parquet` (1.20M rows; mid, spread, exec quotes at +1/2/5/10s, fwd 5/10/15/30m returns), `panel_1m_micro.parquet` (OFI, TFI, OBI, queue imbalance, microprice, RV/jumps), passive-fill proxy panels |
| Quality | 0 duplicate keys, 100% two-sided quotes; one exchange incident 2025-11-28 (bad-book flags, exclude), 32 rows of clock skew 2025-09-24 (immaterial) |

### Limits that matter for 5–30m research (found in this audit)
1. **Signed flow is a weak proxy**: per-second last-trade size covers only **9.6–15.6% of volume** (Sep 2026: ZN 9.6%, ZF 11.2%, ZT 11.7%, ZB 12.9%, UB 15.5%, TN 15.6%). Recomputed 2026-11-29 with every traded second in the denominator (`audit.signed_flow_coverage`, the earlier figure dropped seconds without a quote): 2026-10-01..03 ZN 8.6%, ZF 11.1%, ZT 11.2%, ZB 12.2%, TN 15.6%, UB 16.3%, and about 99% of that has a known side. True aggressor flow (our #2 literature signal) needs the `trades` or `tbbo` schema.
2. **No depth beyond L1** → depth-conditioned OFI and "flow × thin book" signals need `mbp-10` (or `mbo`).
3. **Returns are in bps of price**, not bp of yield. Converting to DV01-normalized yield bp needs CTD / conversion factor / futures DV01 per dated contract (not in this data).
4. **Only 16 months, and the historical holdout (2026-10-01 → 11-20) is already consumed** by the earlier pod. Genuinely untouched data = anything after 2026-11-20, or older history we buy.
5. Missing instruments: 3Y (Z3N), 20Y (TWE), SOFR futures (SR3), ES/NQ, Bund, CME ICS spreads (TUT/FYT/NOB/BOB…), any cash OTR.

### What the earlier research already learned (don't redo; build on it)
- 101 Kakushadze alphas on OHLCV → 4 ACCEPT / 5 WATCH, mostly **60–180m holding + overnight carry**; the combined pod **failed** its one-shot holdout (net SR −0.62; Nov 2026 vol shock).
- Treasury-native microstructure signals (OFI divergence, queue-size imbalance, TFI, settlement anchor, curve/fly RV) show strong **gross** Sharpe but most die at the **~0.57 bps-of-price aggressive crossing cost**; 60m queue/TFI signals earn only ~0.15–0.21 bps per turnover.
- Implication for our 5–30m goal: edge per trade must clear ~0.5–0.6 bps of price. That favors (a) event-concentrated signals with large moves (pre-release drift, auctions, month-end strike, post-news flow), (b) passive/maker execution, (c) RV via native CME ICS spreads instead of legging 3-6 outrights.

## 2. Gaps to fill — prioritized

| # | Need | Why | Source |
|---|---|---|---|
| 1 | `trades` (or `tbbo`) for the 6 contracts, same window | real signed aggressor flow (fixes the ~9–16% coverage) | Databento GLBX.MDP3 |
| 2 | `mbp-10` for ZT/ZF/ZN/TN/ZB/UB (start with 3-6 months) | depth, depth-conditioned OFI, realistic impact | Databento |
| 3 | History back to ≥2019 (`ohlcv-1s`, `bbo-1s`, `trades`) | 16 months is too short for event signals (≈16 auctions per tenor, ≈16 CPIs) and regime coverage | Databento |
| 4 | Z3N, TWE, SR3, ES, CME ICS spreads | curve points, policy-path lead, cross-asset, single-ticket curve trades | Databento |
| 5 | Extended session 18:00–07:00 ET | London/Asia moves, overnight drift | Databento |
| 6 | CTD, conversion factor, futures DV01 per contract per day | bp-of-yield targets, DV01-neutral curves/flies | Bloomberg (or computed from CME deliverable lists + cash prices) |
| 7 | Economic calendar with timestamp, actual, consensus | surprise and event-window signals | Bloomberg ECO (or a calendar vendor) |
| 8 | Auction results (size, high yield, WI, tail, takedowns) | auction inverted-V signal | Treasury Fiscal Data API (free): `ustalpha.data.fiscal_auctions`, 2018→ ≈ 930 coupon auctions; lags ~4 weeks, history only |
| 9 | Cash OTR intraday yields | cash legs, 7y/20y points, basis | Bloomberg (limited history) / BrokerTec via CME DataMine (licensed) |
| 10 | New data after 2026-11-20 | the only clean out-of-sample | Databento, ongoing |

Cost: Databento prices per schema/size; get an exact quote with the Databento cost endpoint before any purchase (user approves spend).

## 3. Bloomberg

- This Mac has no Bloomberg Terminal, no `blpapi`, and nothing listening on the Desktop API port (8194). The Desktop API needs a running Terminal on the same (Windows) machine; Bloomberg Anywhere in a browser has no API.
- Intraday history through the Terminal API is short (community reports: ~140 business days for ticks/bars), so Bloomberg can't replace Databento for intraday history. Its value here is **reference and event data**: CTD/conversion factors/futures DV01, ECO calendar with consensus, cash OTR daily/limited intraday yields.
- Terminal data is licensed for the subscriber's own use; storing it in a shared repo or giving it to third parties may breach the license. Confirm what you may export and keep (and the daily limits) with Bloomberg Help (`HELP HELP` on the Terminal). Never commit Bloomberg data to Git.

## 4. Free public additions (owner approved 2026-12-10)

- **Treasury ETF shares outstanding** (local only, `data/raw/etf_shares/2026-12-10/` with manifest;
  clean table `data/derived/etf_shares/v1/etf_shares.parquet`): daily shares outstanding and NAV from the
  issuers' public files for iShares TLT, IEF, SHY, IEI, TLH, GOVT, SHV, SGOV, TIP (2002-2026), SPDR SPTL,
  SPTI, SPTS (2007/2011-2026; splits adjusted in `shares_out_split_adj`) and ProShares TBT (2008-2026).
  Vanguard, Schwab, PIMCO and Direxion have no free daily history or block automated access. Timing: a value
  dated T is public on the morning of T+1 at the earliest, and may reflect orders of T-1 or T; use it from the
  15:00 mark of T+1.
- **ECB decisions** (`configs/calendars/ecb_decisions.csv`, raw pages in `data/raw/ecb/2026-12-10/`): every
  monetary-policy decision 2010-2026 with standing release time (13:45 CET to 2022-06-09, 14:15 from
  2022-07-21), press-conference time, deposit rate before and after, and 4 unscheduled actions.
- **Bond index rules** (`data/raw/index_rebal/2026-12-10/`, PDFs only): Bloomberg, ICE and FTSE methodology
  documents. No free history of projected or realised month-end duration extension exists (Bloomberg Terminal
  only); the repo's own proxy (IDXDUR-1) remains the only extension series.
