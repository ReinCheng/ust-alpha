I'll verify Databento schema rules against the docs, then answer the five questions from the free-window sizes you already measured.

The free set that is worth keeping is about **191 GB billable** on `GLBX.MDP3` (delivered zstd is several times smaller). That fits in the 715 GB free. Parent symbols, `stype_out=instrument_id`, full Globex. Sizes are Claude's 2026-11-29 probe.

## 1. First download

**Wave A, L0, 2010-06-07 through 2026-11-29 (40.7 GB quoted).**

| Set | Symbols | Schemas | GB |
|---|---|---|---|
| 8 Treasury futures, every expiry and calendar | `ZT.FUT` `Z3N.FUT` `ZF.FUT` `ZN.FUT` `TN.FUT` `TWE.FUT` `ZB.FUT` `UB.FUT` | `ohlcv-1m`, `ohlcv-1s`, `statistics`, `definition`, `status` | 1.87 + 12.35 + 0.57 + 0.40 + 0.07 |
| STIR, including packs and flies | `SR3.FUT` `SR1.FUT` `ZQ.FUT` | `ohlcv-1m`, `statistics` | 2.75 + 4.33 |
| Cross-asset | `ES` `NQ` `RTY` `YM` `CL` `NG` `GC` `SI` `HG` `6E` `6J` `6B` `6A` `6C` `BTC` as `.FUT` | `ohlcv-1m` | 14.4 |
| Whole CME | `ALL_SYMBOLS` | `ohlcv-1d` | 4.0 |

Also pull STIR `definition` and `status`. Those sizes were not probed; they are L0 and small next to the 4.33 GB of STIR statistics. Store parent data, not Databento continuous symbols. Continuous prices are the raw outright with no back-adjustment ([symbology](https://databento.com/docs/conventions/symbology)). Build `v.0` / `v.1` locally from the previous day's volume.

**Wave B, L1, 2025-11-28 through 2026-11-29 (23.1 GB).** Same eight Treasury parents: `trades` 4.38, `tbbo` 7.29, `bbo-1s` 9.27. STIR parents: `trades` 2.13. This single pull is the whole free L1 window. The existing 07:00–16:59 ET archive does not replace it.

**Wave C, options L0 (126.8 GB).** `OZN.OPT` `OZB.OPT` `OZF.OPT` `OZT.OPT` `OUB.OPT` `OTN.OPT`: `ohlcv-1m` 0.78, `ohlcv-1d` 0.21, `statistics` 37.7, `definition` 42.9, `trades` 0.08. SOFR and Fed Funds options (`SR3`, `S0`, `S2`, `S3`, `OZQ`): `ohlcv-1m` 0.02, `statistics` 21.0, `definition` 24.1, `trades` 0.01. Confirm with `symbology.resolve` whether Friday weeklies sit under these assets or under other roots. The probe only covered these parents.

**Wave D, depth, about 37 GB.** `mbo` for the volume-front of the eight Treasury roots, 2026-10-28 through 2026-11-29 (probe: all expiries 47 GB, front 37). Resolve `.v.0` and `.v.1` to raw symbols for each day. Pull this week. The window moves daily.

**Skip**

- STIR `mbp-1` 1,710 GB (SR3 first 12 contracts alone 789) and STIR `mbp-10` 660 GB. Packs and implied markets dominate the book.
- Treasury `mbp-1` 263 GB and `mbp-10` 253 GB (front 196). Front `mbo` is the smaller depth source in this probe.
- Option `bbo-1m`, 167 + 113 GB. Daily settlements cover the vol history; these quotes do not fit a value-per-GB test.
- Cross-asset `trades`, 24.5 GB, until a per-root quote. Minute bars are enough for return conditioners.
- `cmbp-1` / `cbbo` until sized. The merged book is the executable one, because CME MBP carries implied depth and Databento publishes the merge on `CMBP-1` and `CBBO` ([GLBX.MDP3](https://databento.com/docs/datasets/glbx-mdp3)). `bbo-1s` is the direct book.

Unquoted add after a `$0` check: `GE.FUT` statistics and `ohlcv-1m` for the pre-SR3 path, and ICS roots `TUF` `TUT` `FYT` `NOB` `BOB`. ICS are their own assets; they are not inside `ZN.FUT`.

## 2. Monthly job

Download the full L1 window once. After that, append only new CME trade dates. Re-pulling twelve months every month wastes nothing but time; the data about to age out is already on disk if wave B finished.

Each trade date, after the 17:00 ET halt: append `ohlcv-1m`, `ohlcv-1s`, `trades`, `tbbo`, `bbo-1s`, `status`, `definition`. Daily, after 12:00 UTC: upsert `statistics`. Open interest and cleared volume normally print the next UTC date, and Friday's print on Sunday ([GLBX statistics](https://databento.com/docs/datasets/glbx-mdp3)). Keep the row with the final settlement flag.

Every Monday, pull Treasury front and second-month `mbo` for days still inside the one-month window and not already stored. A five-week miss deletes that month under the $0 rule.

**Keep raw:** Treasury and STIR `trades`, `tbbo`, `bbo-1s`. About 21 GB per year, roughly 33 GB billable by mid-2027. Aggregate `trades` to 1-minute aggressor buy volume, sell volume, VWAP, and trade count. **Discard** raw option `definition` DBN after an instrument-master parquet matches every `instrument_id` in statistics. **Discard** raw `mbo` older than 90 days after the 1-second feature file passes a row check. Keep the features.

By 2027-06-30, if the archive starts now: L0 from 2010-06-07; L1 from 2025-11-28 (about 19 months); depth features from 2026-10-28 (about 8 months); raw `mbo` for the latest 3 months. Nothing before 2025-11-28 of L1, and nothing before 2026-10-28 of depth, at $0. Whether the files survive cancelling the subscription is still an open question for Databento.

## 3. What becomes testable

**Book A (5–60 minutes).** Minute-bar event and curve work from 2010: month-end volume (`CL-003`), coarse post-release volume versus realized vol (`GK-114`), curve confirmation (`CX-067`), and the futures leg of auctions (`CL-022`, `CX-300`, `CX-440`) joined to the free Fiscal Data auction file. Signed flow, spread costs, and one-second reaction only from 2025-11-28 (`GK-112`, `GK-113`, `GM-311`, `CX-314`, `GM-084`). FOMC path versus the strip on 1-minute bars from each product's listing (`CX-030`, `CX-200`, `CX-210`, `CX-231`, `GM-254`, `GK-308`). Depth-conditioned flow (`GK-115`, `CX-006`) only on the accumulating `mbo` sample.

**Book B.** The same futures panels, plus ES as the risk conditioner (`GM-440`). Weekly option activity from option `ohlcv` where a trade existed (`GK-567`). Quote-level wing trades (`CX-220`, `CX-222`) stay out.

**Books C–E.** Daily settlement, open interest, and the SR3/ZQ path. Quarter-end and EFFR–IORB studies that use NY Fed fixings plus SR1/ZQ (`GK-009`, `GK-012`, `GK-272`, `CL-018`, `GM-235`, `GM-405`). Meeting-date jumps off the dated strip (`GM-457`, `CX-208`). Curve carry off futures calendars (`CX-134`) with a tenor DV01, not a CTD DV01. CFTC TFF positioning (`GK-171`). NY Fed ACM plus futures returns (`GM-160`).

**Book F.** Month-end volume (`CL-004`), Roll's spread from 1-minute closes (`GM-030`), Kyle lambda and VPIN from the 12-month tape (`GM-028`, `GM-027`), time at a depleted touch from `bbo-1s` size (`CX-074`, `CL-032`). Queue recovery (`CX-005`) waits on `mbo`.

**Stays blocked.** Cash OTR, off-the-run, TIPS, STRIPS, WI, and bills; BrokerTec workups and icebergs; CUSIP repo; intraday OIS, swaptions, SDR, and Eris; Bund, gilt, JGB, CGB; OPRA and CFE VIX; Kalshi. L1 before 2025-11-28. True net basis and true invoice spread.

**Proxies.** There is no CME-listed invoice spread in this feed. Two daily research series are buildable. Futures calendar implied repo versus the SR3 forward is a carry wedge and needs no cash price. A level proxy is futures settlement plus the CME public conversion factor and deliverable list, minus a Treasury par yield (Treasury.gov or FRED), minus a fixed rate read off SR3. That level is not a dealer invoice spread; the change is the usable part. `GK-293` and `CL-124` are not identified.

Implied vol is buildable as a daily surface. `GLBX.MDP3` statistics include settlement, open interest, and cleared volume, and do not include stat types 14 (volatility) or 15 (delta); those columns are blank for this dataset ([statistics](https://databento.com/docs/schemas/statistics)). Price each strike with the same-session futures settlement from `ts_ref`, Black-76 or an American approximation, SOFR discount from SR3. CME Treasury options are American. Keep OTM and ATM. Drop theoretical settlements. CME publishes no settlement for contracts with neither open interest nor volume, so the surface has holes. Intraday IV is blocked.

The policy path is ZQ from 2010-06-07, SR3 from its 2018 listing, SR1 from its own listing in `definition`. `GE.FUT` extends the path through Eurodollar cessation. Use dated contracts. A continuous front month hides the meeting jump.

`Z3N` and `TWE` do not span 2010. First dates come from `definition`.

## 4. Schema pitfalls

- `ohlcv` aggregates trades only. No trade means no bar. `ts_event` is the interval start, taken from the trade's `ts_recv` ([OHLCV](https://databento.com/docs/schemas/ohlcv)). A feature at time t may use a bar only after that bar's interval has ended. `ohlcv-1d` is the electronic session on a UTC midnight cut, so it disagrees with CME settlement and with cleared volume, which can include blocks.
- Index `bbo-1s` on `ts_recv`, which is the interval end. `ts_event` is the previous trade's matching time and will mis-time the quote ([BBO](https://databento.com/docs/schemas/bbo)). `size` and `side` are that one last trade, forward-filled. That is why the current archive sees 9–16% of volume. No update and no trade means no row.
- Settlement `stat_flags`: bit 0 final, bit 1 actual rather than theoretical, bit 3 an intraday settle printed before the official calculation ([GLBX.MDP3](https://databento.com/docs/datasets/glbx-mdp3)). Use the final row once `ts_event` has passed. Cleared volume is the previous trade date. `ts_ref` is a date; do not convert it to a local timezone. Flags before 2015-11-20 follow MDP 2 rules. Session highs and lows update during the session; settlement does not.
- Parent `.FUT` includes spreads; `.OPT` includes calls, puts, and option spreads ([symbology](https://databento.com/docs/conventions/symbology)). Filter `instrument_class` and read `leg_instrument_id`. Volume and open-interest rolls use the previous day and are causal; calendar roll does not. Prices are unadjusted. `raw_symbol` is 1-digit year in older contracts and 2-digit in newer ones. `instrument_id` is not a stable key across the whole history without `definition`.
- Globex Treasuries: Sunday–Friday 17:00–16:00 CT, halt 16:00–17:00 CT ([CME bond specs](https://www.cmegroup.com/markets/interest-rates/us-treasury/30-year-us-treasury-bond.contractSpecs.html)). Cut sessions in `America/New_York`. Never cross the halt or the weekend. Books can be locked during the halt. Weekly MBO snapshots carry `F_SNAPSHOT` and `F_BAD_TS_RECV`, and the book is not valid until `F_LAST` ([GLBX.MDP3](https://databento.com/docs/datasets/glbx-mdp3)). Status messages are sparse before November 2015.
- Option definitions update intraday as strikes list. A chain built from the end of the day is lookahead for the morning ([options definitions](https://databento.com/docs/examples/options/equity-options-introduction)).
- Ticks: ZT and Z3N are 1/8 of 1/32, ZF 1/4, ZN and TN 1/2, ZB, TWE, and UB 1/32, face $200,000 on the two- and three-year and $100,000 elsewhere ([CME Treasury basics](https://www.cmegroup.com/trading/interest-rates/basics-of-us-treasury-futures.html)). Spreads tick finer. Prices in the feed are 1e-9.
- Implied trades can have side `N`. The 2025-11-28 bad-book day and the consumed 2026-10-01–11-20 holdout stay excluded. Clean out-of-sample starts after 2026-11-20.

## 5. Rankings

**Value per GB:** (1) Treasury `status` 0.07, (2) Treasury `definition` 0.40, (3) Treasury `statistics` 0.57, (4) Treasury `ohlcv-1m` 1.87, (5) Treasury option `ohlcv-1d` 0.21 and `ohlcv-1m` 0.78, (6) STIR `trades` 2.13, (7) STIR `ohlcv-1m` 2.75, (8) Treasury `trades` 4.38, (9) all-CME `ohlcv-1d` 4.0, (10) STIR `statistics` 4.33. Option statistics and definitions are mandatory and worse per GB. `bbo-1s` at 9.27 and `tbbo` at 7.29 are the cost layer.

**Five derived sets:** (1) a full-Globex 1-minute panel of dated Treasury contracts, 2010 onward, with an audited volume-roll calendar and session date in New York; (2) 1-minute signed flow from `trades`, twelve months growing to about nineteen; (3) a daily official panel of final settlement, open interest, and cleared volume on `ts_ref`; (4) a daily OTM/ATM implied-vol surface for Treasury and SOFR options from settlements and definitions; (5) 1-second depth features from front-month `mbo`, kept after the raw file is deleted, about eight months by mid-2027.

Uncertainty: STIR definition size, ICS size, `GE.FUT` size, `cbbo-1s` size, weekly-option roots, and post-cancel retention were not measured. Quote each with `get_cost` before adding it.
