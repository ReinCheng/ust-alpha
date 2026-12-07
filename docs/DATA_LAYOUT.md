# Local data layout (owner: Claude)

`data/` is local and ignored by Git. The tree below follows the downloader, builders and readers
in the current repository. [Original design proposals](../research/design/data_universe/)

## Principles
1. **Raw is immutable.** Vendor bytes are stored exactly as delivered and never edited. Anything
   derived can be rebuilt from raw plus committed code.
2. **Rolling-window raw is irreplaceable.** L1 (12-month window) and depth (1-month window) cannot be
   downloaded again once they leave the window, so their raw files are kept and backed up. L0 raw can
   be re-downloaded at $0 while the subscription lasts, so very large L0 sets (option statistics) may
   be reduced and the raw deleted once the reduction is verified.
3. **Every table states when each row was knowable.** Normalised tables keep the vendor's `ts_event`
   and `ts_recv` when present. The research panel adds `available_at` at minute end. Reference
   statistics have individual publication timestamps. Point-in-time joins require publication or
   availability by the decision time.
4. **Versions, not overwrites.** A change in normalisation or a vendor regeneration writes `v2` beside
   `v1`; a panel that a logged trial used is never overwritten.
5. **Use the library readers.** General research uses `ustalpha.data.store`. Published studies have
   readers in `ustalpha.studies`, and the legacy audit uses `ustalpha.data.databento_local`.

## Tree
```
data/
├── databento/
│   ├── <wave>/<group>/<schema>/<start>.dbn.zst  immutable vendor files, one per request window
│   ├── manifest.jsonl                         request, quote, byte count, SHA-256 and download time
│   └── failures.jsonl                         refused or failed requests
├── meta/
│   ├── dataset_condition.parquet              Databento conditions by UTC day
│   └── builds/norm_v1.jsonl                   inputs, hashes, output parts, build times and counts
├── norm/v1/
│   ├── <schema>/root=<ROOT>/year=<Y>/*.parquet  L0 and sparse schemas
│   └── <schema>/root=<ROOT>/date=<D>/*.parquet  dense schemas such as tbbo and bbo-1s
├── ref/v1/
│   ├── instruments.parquet                    definitions, expiries and first/last seen timestamps
│   ├── rolls_volume.parquet                   front and second contract using prior session volume
│   ├── session_volume/root=<ROOT>/*.parquet    electronic contract volume by CME session
│   └── daily_stats/root=<ROOT>/*.parquet       settlement, open interest, volume and publication times
├── features/v1/
│   ├── flow_1m/root=<ROOT>/date=<D>/*.parquet  aggressor volume and VWAP from tbbo
│   └── tickflow_1m/root=<ROOT>/year=<Y>/part.parquet
│                                              tick-rule volume from 1-second OHLCV
├── panels/rates_1m/v<N>/root=<ROOT>/year=<Y>/   front-contract bars and features, with roll flags
├── studies/<name>/                            study-specific Parquet tables and MANIFEST.json
├── macro/                                     public FRED series used in study extracts
└── cache/                                     disposable data such as the citation page cache
```

Parquet tables use Hive partition keys `root=`, `year=` and `date=`. Builds use zstd compression.
Timestamps are UTC. Native futures prices are in contract points, volume is in contracts, and
derived units appear in column names such as `_bp`, `_ticks` and `_usd`.

The `rates_1m` panel includes `degraded` and `mdp2_era` flags. `store.connect()` exposes the vendor's
day-level conditions and the committed quality exclusions as separate views when their files exist.
Apply the study's pre-registered exclusions when reading the data. [Quality exclusions](../configs/data_quality.csv)

## Build and read

| module | role |
|---|---|
| `ustalpha.data.databento_ingest` | $0-guarded download, manifest and resume |
| `ustalpha.data.normalize` | raw DBN → `norm/v1` Parquet, idempotent per raw file |
| `ustalpha.data.reference` | instruments, daily statistics, electronic session volume and volume rolls |
| `ustalpha.data.features`, `ustalpha.data.panels` | TBBO flow and the versioned 1-minute panel |
| `ustalpha.data.store` | in-memory DuckDB views over Parquet, with `bars()` and `stats_asof()` |
| `ustalpha.studies` | readers for per-study extracts with the declared holdout removed from worker inputs |
| `ustalpha.data.cash` | FedInvest cash prices per CUSIP (`data/cash/fedinvest/`, partial history: fetch paused, see `research/data_reports/fedinvest.md`) and the Treasury security master (`data/cash/securities/`) |
| `ustalpha.data.funding` | NY Fed securities lending, reference rates and primary dealer statistics; OFR repo rates (`data/funding/`) |
| `ustalpha.data.positioning` | CFTC Traders in Financial Futures (`data/positioning/cftc_tff/`); FRED TIPS yields and breakevens are in `data/macro/tips_fred/` |

Use `scripts/data_build.py` for normalization, reference tables, TBBO flow and panels.
`store.connect()` selects the latest `rates_1m` version by default. Use `panel_version=` to pin it
and query the `rolls` view for front and second contracts. `store.bars()` selects UTC minute starts
in `[start, end)` from timezone-aware bounds. A complete minute bar becomes available at
`available_at`, one minute after `ts`. `store.stats_asof()` exposes only values published strictly
before the requested time. See the [command-line script index](SCRIPTS.md).

## Decisions where the proposals differed
| question | proposals | decision |
|---|---|---|
| raw file unit | per day (Grok), per request hash (Codex), per parent/year (Gemini) | per request window, as downloaded: day for L1/depth, year or month for L0 |
| layer names | raw/norm/panel (Grok), parquet/reference/panels (Codex), bronze/silver/gold (Gemini) | the raw Databento tree feeds `norm/`, then `ref/`, `features/` and `panels/` |
| keep raw mbo | 90 days then features only (Grok, Gemini) | keep all raw mbo (it cannot be re-downloaded; ~16 GB per month compressed); revisit when disk passes 70% |
| option statistics | stream and reduce (all) | keep raw while disk allows, with settlement reduction planned |
| catalog | DuckDB views (all) | in-memory views over the files present in the tree |
