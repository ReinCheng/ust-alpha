# Local data layout (owner: Claude)

`data/` is local and never committed (`.gitignore`). This file is the contract for what lives there,
how it is named and versioned, and how code reads it. Proposals from Codex, Grok and Gemini:
`research/design/data_universe/`. Claude decided where they differed (table at the end).

## Principles
1. **Raw is immutable.** Vendor bytes are stored exactly as delivered and never edited. Anything
   derived can be rebuilt from raw plus committed code.
2. **Rolling-window raw is irreplaceable.** L1 (12-month window) and depth (1-month window) cannot be
   downloaded again once they leave the window, so their raw files are kept and backed up. L0 raw can
   be re-downloaded at $0 while the subscription lasts, so very large L0 sets (option statistics) may
   be reduced and the raw deleted once the reduction is verified.
3. **Every table states when each row was knowable.** Normalised tables keep `ts_event` and
   `ts_recv`; research tables add `available_at` (bar end, statistic publication time, definition
   time). Joins use `available_at <= decision time`, never the trade date alone.
4. **Versions, not overwrites.** A change in normalisation or a vendor regeneration writes `v2` beside
   `v1`; a panel that a logged trial used is never overwritten.
5. **One way in.** Notebooks and AI workers read through `ustalpha.data.store` (DuckDB views,
   read-only), not by globbing files.

## Tree
```
data/
├── raw/                                         immutable vendor files
│   ├── databento/glbx-mdp3/<schema>/<group>/<start>.dbn.zst
│   │                                            one file per request window: a UTC day for L1 and
│   │                                            depth, a year (L0 futures) or a month (L0 options)
│   └── public/<source>/<dataset>/<asof>.<ext>   Treasury Fiscal Data, NY Fed, FRED/ALFRED, CFTC,
│                                                CME bulletins (free public sources)
├── meta/
│   ├── databento_manifest.jsonl                 one line per raw file: request, $ quote (must be 0),
│   │                                            bytes, sha256, downloaded_at, vendor note
│   ├── databento_failures.jsonl                 refused or failed requests (retried next run)
│   ├── dataset_condition.parquet                Databento get_dataset_condition per UTC day, polled weekly
│   └── builds/<table>/<version>.json            how each derived table was built: code commit, inputs
│                                                and their sha256, row counts, time
├── norm/v1/                                     decoded vendor records, one table per schema
│   ├── <schema>/root=<ROOT>/year=<YYYY>/part-*.parquet        L0 and sparse L1
│   └── <schema>/root=<ROOT>/date=<YYYY-MM-DD>/part-*.parquet  dense L1 (tbbo, bbo-1s)
├── ref/v1/                                      reference tables, point in time
│   ├── instruments.parquet                      instrument_id → raw_symbol, root, class (F/C/P/spread),
│   │                                            expiry, strike, underlying, legs, valid_from/valid_to
│   ├── rolls_<rule>.parquet                     dated front contract per root and session (rule = volume
│   │                                            or open interest of the previous session)
│   ├── sessions.parquet                         CME session id, open/close, halts, holidays per root
│   └── daily_stats.parquet                      final settlement, OI, cleared volume, limits, with flags
│                                                and available_at
├── features/v1/                                 reductions of raw that replace it for research
│   ├── depth_1s/root=<ROOT>/date=<D>/           from mbo: L1-L10 size, imbalance, OFI, sweeps, queue
│   ├── flow_1m/root=<ROOT>/date=<D>/            from trades/tbbo: aggressor buy/sell/unknown volume, VWAP
│   └── opt_settle/root=<ROOT>/year=<Y>/         outright options: final settlement, OI, volume, strike
├── panels/<name>/v<N>/                          research tables (e.g. rates_1m, stir_daily, iv_daily),
│                                                outrights only, sessions cut, rolls applied, labels absent
├── catalog.duckdb                               views over norm/, ref/, features/, panels/ (rebuilt)
└── cache/                                       disposable (web pages, temporary downloads)
```

Naming: lower-case, `snake_case` tables; partition keys `root=`, `year=`, `date=` (Hive style, so
DuckDB and pandas read them directly); Parquet with zstd, target 64-512 MB files, sorted by
`(instrument_id, ts_recv)`. Units in column names (`_px`, `_bp`, `_ticks`, `_usd`); timestamps UTC.

Quality: days marked `degraded` or `missing` by Databento, the MDP 2 era before 2015-11-20 (spread-leg
prints in bars, different settlement flags), and the local blacklist `configs/data_quality.csv`
(committed: date, root, schema, reason, source) are flagged in every table; research reads exclude
them unless `allow_degraded=True`.

## Code
| module | role |
|---|---|
| `ustalpha.data.databento_ingest` | $0-guarded download, manifest, resume (done) |
| `ustalpha.data.normalize` | raw DBN → `norm/v1` Parquet, idempotent per raw file |
| `ustalpha.data.reference` | instruments, rolls, sessions, daily_stats |
| `ustalpha.data.features` | depth_1s, flow_1m, opt_settle |
| `ustalpha.data.store` | `connect()` (read-only DuckDB), `bars()`, `stats_asof()`, `front()`, `panel()`; every reader takes explicit UTC `start`/`end` and an `asof` where publication matters |

## Decisions where the proposals differed
| question | proposals | decision |
|---|---|---|
| raw file unit | per day (Grok), per request hash (Codex), per parent/year (Gemini) | per request window, as downloaded: day for L1/depth, year or month for L0 |
| layer names | raw/norm/panel (Grok), parquet/reference/panels (Codex), bronze/silver/gold (Gemini) | raw / norm / ref / features / panels: names say what is inside |
| keep raw mbo | 90 days then features only (Grok, Gemini) | keep all raw mbo (it cannot be re-downloaded; ~16 GB per month compressed); revisit when disk passes 70% |
| option statistics | stream and reduce (all) | keep raw while disk allows; `features/opt_settle` is what research reads |
| catalog | DuckDB views (all) | DuckDB, read-only, rebuilt from the tree |

## Migration
Files downloaded before this layout sit in `data/databento/<wave>/<group>/<schema>/`. After the
running downloads finish, `scripts/data_migrate_layout.py` moves them to
`data/raw/databento/glbx-mdp3/<schema>/<group>/` and rewrites the manifest paths (sha256 unchanged).
