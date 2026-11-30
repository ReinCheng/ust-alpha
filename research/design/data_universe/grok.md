I'll look up CME and Databento product lists for the extra Globex roots, then answer the four tasks from those pages.

Additional free Globex data is worth pulling only where it adds a settlement, an open-interest print, or a one-minute conditioner. Wave A already includes every CME symbol as daily bars, so use that file to drop dead roots before any one-minute job. Parent symbols are `{asset}.FUT` and `{asset}.OPT`, with `asset` taken from the security definition. Quote every root below at `$0` before submitting. Sizes are scaled from your probe (15 cross-asset one-minute bars = 14.4 GB; six Treasury-option roots = 37.7 GB of statistics and 42.9 GB of definitions), not new measurements.

## 1. What else to pull

**Weekly and short-dated Treasury options.** CME lists five weeks for each weekday. Friday: `ZT1–ZT5`, `ZF1–ZF5`, `ZN1–ZN5`, `TN1–TN5`, `ZB1–ZB5`, `UB1–UB5`. Wednesday: `WT1–WT5`, `WF1–WF5`, `WY1–WY5`, `WX1–WX5`, `WB1–WB5`, `WU1–WU5`. Monday `V*`, Tuesday `G*`, Thursday `H*` follow the same week digits. A second-Monday July 2025 10-year is raw symbol `VY2N5`. Databento parents should be `ZN1.OPT`, `WY1.OPT`, and so on. Friday weeklies line up with payrolls; Wednesday weeklies with CPI and FOMC. Pull L0 `statistics`, `definition`, and `ohlcv-1d` for Friday and Wednesday 5y, 10y, Ultra 10, and bond first. Skip one-minute bars and all option BBO. Monday is the second cut (weekend gap). Tuesday and Thursday are newer and thinner. Sources: [CME weekly codes](https://www.cmegroup.com/markets/interest-rates/weekly-treasury-options.html), [naming FAQ](https://www.cmegroup.com/articles/faqs/faq-new-treasury-options-for-each-day-of-the-week.html), [parent symbology](https://databento.com/docs/conventions/symbology).

**SOFR and Fed Funds options still outside the plan.** Add `S4.OPT`, `S5.OPT`; weekly mid-curves `S01–S05`, `S21–S25`, `S31–S35`; monthly SOFR options `1YH`, `2YH`, `1YM`, `2YM`, `1YU`, `2YU`, `1YZ`, `2YZ`; one-month SOFR options, Globex `SR1` (ClearPort also shows `S10`). Thirty-day Fed Funds options are Globex `OZQ` on MarketsWiki, so quote `OZQ.OPT`. Eurodollar options mapped to this suite as `ED`, `E0`, `E2`, `E3`, `E4`, `E5` and weeklies `E01–E05`, `EE1–EE5`, `EF1–EF5`. Futures were renamed `GE`; the option asset may still be `ED`. Quote both. L0 statistics and definition only. This is the pre-SOFR and meeting-date vol surface. Sources: [SOFR options](https://www.cmegroup.com/trading/interest-rates/secured-overnight-financing-rate-options.html), [reference guide](https://www.cmegroup.com/trading/interest-rates/files/sofr-options-reference-guide.pdf), [SER-9826](https://www.cmegroup.com/content/dam/cmegroup/notices/ser/2026/09/ser-9826.pdf).

**Equity, energy, metal, and FX options for skew conditioners.** These roots are not the futures root. Confirmed Globex codes: ES quarterly options `ES`, weeklies `EW`, `EW2`, `EW3` (quote `EW1` and `EW4` too); WTI monthly `LO`, Friday weeklies `LO1–LO5`, Monday–Thursday `ML1–ML5`, `NL1–NL5`, `WL1–WL5`, `XL1–XL5`; gold monthly `OG`, Friday weeklies `OG1–OG5`; euro FX options `EUU`, not `6E`; yen `JPU`, pound `GBU`, aussie `ADU`, CAD `CAU`, franc `CHU`. Parents: `ES.OPT`, `LO.OPT`, `OG.OPT`, `EUU.OPT`. L0 statistics plus daily bars. `stat_type` 14 and 15 (volatility, delta) are not published on `GLBX.MDP3`, so IV is still computed from final actual settlements. Sources: [product slate](https://www.cmegroup.com/markets/products.html), [energy options](https://www.cmegroup.com/markets/energy/energy-options.html), [gold weeklies](https://www.cmegroup.com/markets/metals/precious/gold/specs/options), [FX guide](https://www.cmegroup.com/markets/fx/fx-product-guide.html), [statistics schema](https://databento.com/docs/schemas-and-data-formats/statistics).

**Micros.** Equity, energy, and metal micros (`MES`, `MNQ`, `MYM`, `M2K`, `MCL`, `MGC`, `M6E`) duplicate the big contracts. Skip them except a one-minute sample if a retail-flow idea appears. Micro Treasuries are different: cash-settled `MTN` (Ultra 10) and `MWN` (Ultra bond), settling to the 14:00 CT ultra future. Yield futures `10Y` and `30Y` are already planned and settle to a BrokerTec index. Pull `MTN.FUT` and `MWN.FUT` at L0; history starts around the 2024 launch. Source: [micro Treasuries](https://www.cmegroup.com/markets/interest-rates/micro-treasury-futures.html).

**Crypto.** `BTC` is already in the 15. Add `ETH.FUT`, `MBT.FUT`, `MET.FUT` at L0 one-minute plus statistics. Option assets are less certain: the slate shows an Ether option root `VM`. Quote `BTC.OPT`, `ETH.OPT`, and `VM.OPT` and keep whichever returns. L0 settlements only.

**Volatility products.** VIX futures are Cboe, dataset `XCBF.PITCH`, which is outside the $0 plan. CME CVOL is an index built from option prices, not a Globex order book. Build a rates and crude vol series from settlements instead. Source: [WTI CVOL description](https://www.cmegroup.com/markets/energy/crude-oil/light-sweet-crude.options.quotes.html).

**Other rates.** Ultra 10 monthly options `OTN` are already in wave C. Eris and Treasury-Eris spreads are already in wave A. BrokerTec cash is not in `GLBX.MDP3`. That dataset is futures and options on futures. BrokerTec is a separate cash CLOB. Yield futures only import a BrokerTec index as the settlement reference. Source: [GLBX coverage](https://databento.com/docs/datasets/glbx-mdp3), [BrokerTec](https://www.cmegroup.com/markets/brokertec/brokertec-us-treasuries.html).

**Ags.** CBOT and CME, so they are on Globex: corn `ZC`, soybeans `ZS`, wheat `ZW`, bean oil `ZL`, meal `ZM`, KC wheat `KE`, cattle `LE`, hogs `HE`. Coffee, sugar, cotton, and cocoa are ICE `IFUS.IMPACT` and cost money. L0 one-minute plus statistics for carry and cross-asset momentum. Micro ags `MZC`, `MZW`, `MZS`, `MZM`, `MZL` are optional and small.

**FX.** Add majors `6S`, `6N` and EM `6M` (peso), `6L` (real), `6Z` (rand), `CNH` (offshore yuan). L0 one-minute plus statistics. Ruble `6R` is likely dead; check the daily file first. Sources: [LATAM FAQ](https://www.cmegroup.com/articles/faqs/latam-fx-futures-frequently-asked-questions.html), product slate (`6Z`).

**Sectors.** E-mini Select Sectors: `XAZ`, `XAY`, `XAP`, `XAE`, `XAF`, `XAV`, `XAI`, `XAB`, `XAR`, `XAK`, `XAU`, each with a BTIC root (`XZT`, `XYT`, `XPT`, `XET`, `XFT`, `XVT`, `XIT`, `XBT`, `XRT`, `XKT`, `XUT`). Daily bars already come with all-CME `ohlcv-1d`. Add one-minute only for roots that show real volume, starting with `XAK`, `XAF`, `XAE`. Source: [sector codes](https://www.cmegroup.com/trading/equity-index/e-mini-s-and-p-select-sector-futures-faq.html).

**TAS, BTIC, TACO, blocks, EFP.** Confirmed special roots: S&P BTIC+ `ES1` and `ES2`, TACO+ `EQ1`, bitcoin BTIC `BTB` (London) and `BNB` (New York). Pull L0 statistics and daily bars only. On `GLBX.MDP3`, published stat types are 1–10, 17, and 18. Block volume is type 19 and is not on this dataset (it is on `XCBF`). Cleared volume (type 6) can include blocks, EFP, and open outcry, and it is not split. Definition bits mark block, EFP, EBF, and EFS eligibility. There is no separate block or EFP tape. Sources: [BTIC+ / TACO+](https://www.cmegroup.com/trading/equity-index/faq-btic-and-taco.html), [crypto BTIC](https://www.cmegroup.com/articles/faqs/btic-on-cryptocurrency-futures-faq.html), [GLBX symbology flags](https://databento.com/docs/datasets/glbx-mdp3).

**`status` and `statistics` that rates research actually uses.** `status` is cheap (0.07 GB for eight Treasury roots since 2010) and marks halts, pauses, and pre-open. Pull it for Treasury futures, `ZQ`, `SR3`, `ES`, and `CL`. From statistics, keep settlement (3, with `stat_flags` for final versus preliminary and actual versus theoretical), cleared volume (6), open interest (9), fixing price (10), and price limits (17, 18). Cleared volume and open interest for a session print the next UTC date, and Friday's print on Sunday.

## 2. Data quality

Call `metadata.get_dataset_condition` for `GLBX.MDP3` across the whole history. Each day is `available`, `degraded`, `pending`, or `missing`, plus `last_modified_date`. Store that table and refresh it weekly. Default studies drop `degraded` and `missing`. Endpoint: `GET https://hist.databento.com/v0/metadata.get_dataset_condition`.

Known GLBX issues, from [the dataset page](https://databento.com/docs/datasets/glbx-mdp3) and the [issues tracker](https://issues.databento.com/):

- Before 2015-11-20, settlement `stat_flags` follow MDP 2 rules. Friday finals came from the Sunday security-definition replay. `ts_ref` on those settlements is unreliable.
- Feed history before May 2017 is FIX/FAST, not MBOFD. The Standard plan only gives one month of `mbo` anyway.
- Implied trades have side `N`. Do not sign them. `CMBP-1` merges real and implied books. `mbo` is real orders.
- Tracker items that should sit in an override list until rechecked: missing Treasury-option data on 2014-03-11 and 2014-03-12; degraded ES days in 2014; wrong activation and expiration from 2015-11-22 to 2017-05-21; channel 348 missing from 2018-01-21 to 2020-08-01; degraded 2020-02-27, 2020-02-28, 2020-06-30, 2020-07-01; degraded 2026-07-30; gap on 2026-10-05 from 22:50Z to 00:00Z. States change. The condition endpoint wins.
- Normalization changed in production on 2026-08-08, applied retroactively ([Databento note](https://databento.com/blog/cme-normalization-changes-2026-07)). Pin `last_modified_date` on every manifest and treat a mass change as a new data version.
- Option strikes listed intraday are lookahead if joined from the end-of-day definition. Keep `ts_event` of the definition and use a strike only after it exists ([options note](https://databento.com/docs/examples/options/options-on-futures-introduction)).
- Open interest and cleared volume are known the next UTC morning. Lag them one session in every feature.

Record this as `dataset_condition` plus a small `quality_overrides.csv` with the date, schema, source URL, and whether the day is dropped by default.

## 3. Layout

Keep three layers under gitignored `data/`. Notebooks read only the last two.

```
data/raw/glbx/schema=<s>/root=<ROOT>/date=YYYY-MM-DD/<jobid>.dbn.zst
data/norm/v1/schema=<s>/root=<ROOT>/year=YYYY/*.parquet
data/panel/v1/book=<A|C>/freq=<1m|1d>/year=YYYY/*.parquet
data/catalog/instruments.parquet
data/catalog/rolls.parquet
data/catalog/dataset_condition.parquet
data/catalog/jobs.jsonl
data/catalog/quality_overrides.csv
```

Raw stays vendor DBN, one day per file, so a failed day retries alone. Norm is decoded parquet with UTC timestamps and vendor fields only, zstd, row groups about 128–512 MB. Panel is the research table: outrights only, session breaks cut, rolls applied, open interest lagged, degraded days flagged. Option panels keep one row per instrument per day: final actual settlement, open interest, strike, call/put, expiry. Drop theoretical settlements and spreads there.

`jobs.jsonl` stores dataset, schema, symbols, window, `cost_usd` (must be 0), billed size, job id, and `last_modified_date`. A normalization change writes `norm/v2` beside `v1`. Do not overwrite a panel that a trial already used.

`src/ustalpha/data/` should expose four functions and nothing smarter:

- `read_bars(root, schema, start, end)` returns a UTC frame and does not fill across a session break or a roll.
- `front_contract(root, ts)` uses `rolls.parquet`, built from the prior session's open interest only.
- `oi_asof(root, ts)` returns open interest and cleared volume published before `ts`.
- `mask_sessions(df)` drops `degraded` days unless the caller passes `allow_degraded=True`.

DuckDB is enough: `read_parquet('data/panel/v1/**/*.parquet', hive_partitioning=true)` in read-only mode. No database server. Targets start at bar end plus latency. A feature timestamp is the bar end, which is already after the interval it summarizes.

## 4. Top 15 by research value per GB

All are L0. No option BBO, no `mbp-1`.

| Rank | Pull | Why | Rough size |
|---|---|---|---|
| 1 | `statistics` + `status` for the 15 cross-asset futures and for `ES`/`CL` halts | Open interest, limits, fixing, and halt state on roots you already bar | About 1–2 GB |
| 2 | Friday and Wednesday Treasury weeklies, `statistics` + `definition` + `ohlcv-1d`, reduced to final actual settles | Payroll, CPI, and FOMC vol | Same order as the 38 GB monthly statistics job; reduce hard |
| 3 | `S4` `S5`, SOFR weekly mid-curves, monthly SOFR option roots, `SR1` options | Rest of the listed policy surface | Several GB to low tens after reduction |
| 4 | `OZQ.OPT` statistics + definition | Fed funds meeting vol | Likely a few GB |
| 5 | `ED`/`GE`/`E0`/`E2`/`E3`/`E4`/`E5` option statistics, by year | Pre-SOFR vol path | Large raw, small after a settle filter |
| 6 | `ES.OPT`, `EW`, `EW2`, `EW3` settlements | Equity skew conditioner | Large raw; keep settles only |
| 7 | `LO.OPT`, `LO1–LO5` settlements | Oil-vol regime | Large raw; slate open interest on `LO` is millions |
| 8 | `OG.OPT`, `OG1–OG5` settlements | Gold-vol regime | Smaller than LO |
| 9 | `EUU.OPT` settlements | Dollar vol versus the curve | Modest |
| 10 | `ZC ZS ZW ZL ZM KE LE HE` one-minute + statistics | Ag carry and cross-asset momentum | On the order of 5–8 GB |
| 11 | `6S 6N 6M 6L 6Z CNH` one-minute + statistics | Dollar and EM stress | About 1–3 GB |
| 12 | `ETH MBT MET` one-minute + statistics | Crypto beta next to `BTC` | About 1 GB |
| 13 | `XAK XAF XAE` one-minute, then other sectors only if daily volume is real | Sector versus curve | About 1 GB for three roots |
| 14 | `MTN` `MWN` one-minute + statistics | Cash-settled 10y and 30y, no CTD switch | Small; short history |
| 15 | `ES1 ES2 EQ1` plus sector BTIC roots, statistics and daily bars | Close and open basis | Small |

## Gaps

I could not confirm on a Databento page that weekly assets resolve exactly as `ZN1.OPT` rather than a suffixed raw symbol. CME's asset tag and Databento's parent rule say they should. Eurodollar option history may be `ED` or `GE`. Fed funds mid-curve option roots, the bitcoin option root, and Treasury TAS roots were not on the pages opened here. Claude's `$0` quote is the check.
