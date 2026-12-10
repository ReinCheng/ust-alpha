# L0 batch 42, screen B (Claude): CLOCKWF-1 walk-forward clock book

Run `claude-r1-20261209`, code sha256 `677928d241b6`, cost `desk-v1+tick-v1` (desk-v1 at USD 3k DV01 for Treasury futures, tick-v1 for the SR3/ED red pack; parameters private, not written). Independent second build (screen A was not read). Binding text: `research/signals/L0/batch_2026-12-09_b42_breadth.md` and card 1 of `research/ideas/round42_2026-12-09/SCOUT_BREADTH.md`. Reproduce from the worktree root: `uv run --locked python research/signals/L0/claude/b42b/run_b42b.py` (about 40 s); tests: `uv run --locked pytest research/signals/L0/claude/b42b -q` (15 pass).

## Rulings (fixed before results; ruling 7 carries a disclosure)

All calendar files named in the card are on disk, so no substitute file was needed. The card lists 21 clocks while its count says 20 (ruling 2).

- 1 Seal: every input is cut to dates before 2025-01-01 at parse or in the query (year partitions and session dates); guard() raises on any later row and records the latest date kept per input (results.json 'seal'). The GSW curve is cut before futures DV01s are built. The STIR strip's snapshot time of the 2024-12-31 settlement falls on 2025-01-01; the row is a 2024 trade date and is kept (the guard is on trade and session dates).
- 2 Clock count: the card's 'Exact rule' lists 21 clocks (month-end, quarter-end, 15th, FOMC statement, FOMC minutes, NFP, CPI, PPI, ECI+import prices, ISM manufacturing, ISM services, Conference Board, seven nominal auction tenors, TIPS auctions, refunding statement) but says '20' and '960 cells'. The list is the rule and no clock may be dropped after the fact, so all 21 are kept: 21 x 4 x 12 = 1,008 nominal cells; W3 is undefined for the three untimed clocks (month-end, quarter-end, 15th), so 972 cells exist. At most one cell per clock: at most 21.
- 3 Calendars (files named in the card, all on disk): month-end = last session of each month, quarter-end = last session of March, June, September, December (also in month-end; separate clock), 15th = first session on or after the 15th; sessions = days with a ZN 15:00 mark. FOMC statement = configs/calendars/fomc_dates.csv kind 'statement' (scheduled only; the five unscheduled statements are not a clock), time from configs/calendars/fomc_events.csv (14:00, 14:15 or 12:30). FOMC minutes = fomc_dates kind 'minutes' at 14:00 New York (the Fed's release time; the file has no time). NFP, CPI, PPI, ECI and import prices from configs/events/us_bls_0830_2009_2026.csv (08:30; ECI and import prices pooled into one clock, one event per date). ISM manufacturing, ISM services, Conference Board from configs/events/us_1000_rule_releases.csv (10:00). Auctions from configs/calendars/treasury_auctions_notes_bonds.csv: nominal = not TIPS and not FRN, by original_security_term (reopenings included), time = closing_time_comp; TIPS = every TIPS auction. Refunding = statement_date and statement_time_et of configs/calendars/treasury_refunding.csv; 2013-Q1 says 'NOT STATED' and takes 09:00 (the time of the statements before and after it). An event on a date without a ZN 15:00 mark is dropped and counted.
- 4 Windows (time code = session, New York minute): W1 mark D-3 to mark D-1; W2 mark D-1 to the price one minute before the event (close of the last bar starting T-60..T-2, i.e. known by T-1); for untimed clocks W2 = mark D-1 to mark D; W3 = the price one minute after the event (close of the first bar starting T..T+29, known at T+1 at the earliest) to mark D; W4 mark D to mark D+2. Marks = 15:00 New York marks of the screen harness (ustalpha.screen.marks: Treasury = close of the last bar starting 14:00-14:59 of the front, rolls at the mark into the next contract's own bar; pack = settlements). D-k counts sessions with a ZN mark; a window is valid only if its instrument has a mark at its entry and exit sessions and every return inside it is known (no roll gap). The marks start 2010-06-08 (first session of the rates_1m panel), so training for 2013 uses events from 2010-06 on.
- 5 Instruments: ZT, ZF, ZN, TN (from 2016-01-11), ZB, UB outrights (+1 = long one USD 3k DV01 unit, P&L = price change x 100 / dv01_bp, GSW DV01 known before the session, the harness convention); pairs ZT/ZF, ZF/ZN, ZN/ZB, ZB/UB, ZT/ZN = 0.5 unit long the first leg and 0.5 unit short the second (summed absolute DV01 = one 3k unit, the card's cap); PACK = GE/SR3 forward positions 5-8, equal weight, legs fixed at entry, GE through 2022-06-06 then SR3 (marks.stir_pack_marks; no GE leg used carries ed_conversion_seam). Intraday pack prices are each leg's own 1-minute bars (norm ohlcv-1m) against its own settlements; the pack's settlement-to-settlement change is rebuilt from the legs and checked against the harness.
- 6 Costs: desk-v1 per order at USD 3k DV01 (ustalpha.eval.desk_cost, private, never written) for Treasury futures; tick-v1 for the pack (half a tick plus USD 1.25 per contract per side, marks.stir_order_cost_bp). A fractional position pays the 3k per-order bp rate times its size. Rolls: a position held across a roll mark trades out of the old and into the new contract (pack: only the replaced legs). Selection uses each cell's own per-event net (entry + exit + roll costs).
- 7 Walk-forward: an event belongs to the test year of its entry session. For test year Y (2013-2024) a cell's training events are its valid events whose exit session is before 1 January Y (so no training event ends after any test entry). Direction s = sign of the training mean gross; the cell's net per event in that direction is s x gross - cost (a short pays the same cost as a long). Eligible: at least 30 training events, NW t of that net >= 2.5 (desk_cost.nw_t, Bartlett, lag floor(4 (n/100)^(2/9))) and the mean net of the first and of the second half of the training events (by date; first half = floor(n/2)) both > 0. Per clock the eligible cell with the highest t is held, traded in direction s. Disclosure: the first run scored only the long net (gross - cost) and took its sign, which made cost-only cells (the pack: zero gross, net = -cost every event) 'significant shorts' with t up to -7; that run's held cells and book statistics were printed before the error was seen; this ruling is the correction (the card's 'net' is the net of the traded direction) and nothing else was changed after it.
- 8 Size: weight = min(1 / sd, 1 / c) units, sd = training sd of net per event (bp per unit, ddof 1), c = the most events of that cell open at one time in the test year (calendars are public in advance). Each held cell then risks about 1 bp per event and no clock ever holds more than one 3k unit of summed absolute DV01. Book P&L is in bp per USD 3k DV01 unit.
- 9 Netting: every entry, exit and roll trade of every held cell of every test year is pooled by (instrument, contract, time code); cost is paid on the absolute net quantity of each group (pack: per leg contract). Gross P&L is marked daily on the sessions each window spans (W2/W3 intraday returns on D). Statistics use the daily net ledger on every session of the period (flat sessions included): Sharpe = mean / sd x sqrt(252), NW t = desk_cost.nw_t of the daily net, a year is positive when its summed daily net is > 0.
- 10 Month-end: the ex-month-end book drops every held cell of the month-end clock (without re-selection; the other cells and weights are unchanged and netting is redone). The batch file asks for the book without 'the month-end cells' and the card for the book without the EOM-1 cell (ZN or ZF, W1/W2 of month-end); every month-end cell is dropped, the stricter reading. A book that also drops the quarter-end clock is reported for information.
- 11 Holdout footprint: OPS-1 buyback operations from 2024-05-01 (data/ops/tsy_buybacks.csv). A Treasury-futures event (outright or pair) whose holding interval overlaps the interval from the 15:00 mark of the session before an operation to the operation's close time is not traded (all roots, not only the sector-matched one: stricter). Pack events are not in the footprint. The same rule applies to placebo calendars.
- 12 Placebo: 200 fake calendars (seed 20261209 + k). For each clock and year, the fake dates keep the real number of events per weekday and are drawn without replacement from sessions that are no clock's real date (union of all 21 clocks) and lie at least 3 sessions from either end of the data; if a weekday pool is too small the rest come from the year's other free sessions (counted). Timed clocks keep the year's real release times, shuffled over the fake dates. Each fake calendar runs through the same machine (cells, walk-forward, sizes, netting, holdout footprint). Percentile = share of placebo 2019-2024 Sharpes below the real one (ties count half).
- 13 Pass (H1, decided on 2019-2024 only): Sharpe >= 0.7, NW t >= 2, at least 4 of 6 years positive and Sharpe above the placebo's 95th percentile; the ex-month-end book must be positive in 2019-2024 for the card to count as new breadth. 2013-2018 is information. A December event whose exit would fall in 2025 is not traded (sealed).

## Data and coverage

- Sessions with a ZN 15:00 mark: 3640 (2010-06-08 to 2024-12-31); rates_1m panel v2. Latest date loaded per input is in `results.json` (`seal`); every one is 2024-12-31 or earlier.
- Cells defined: 972 (21 clocks x 4 windows x 12 instruments, less W3 of the three untimed clocks).
- Pack: leg settlements rebuild the harness pack exactly (max difference 0.0 bp); no GE leg with `ed_conversion_seam`.
- OPS-1 buyback operations 2024-05-01..2024-12-31 in the footprint: 38.

| clock | events 2010-06..2024 | dropped (no ZN mark) | per year 2019-2024 |
|---|---:|---:|---:|
| month_end | 175 | 0 | 12.0 |
| quarter_end | 59 | 0 | 4.0 |
| coupon15 | 175 | 0 | 12.0 |
| fomc_statement | 116 | 0 | 7.83 |
| fomc_minutes | 116 | 0 | 8.0 |
| nfp | 169 | 5 | 11.67 |
| cpi | 173 | 2 | 11.83 |
| ppi | 175 | 0 | 12.0 |
| eci_import | 233 | 0 | 16.0 |
| ism_mfg | 174 | 0 | 12.0 |
| ism_svc | 171 | 3 | 12.0 |
| cb_conf | 172 | 3 | 11.83 |
| auc_2y | 165 | 1 | 11.67 |
| auc_3y | 174 | 0 | 11.83 |
| auc_5y | 172 | 2 | 11.17 |
| auc_7y | 183 | 2 | 12.67 |
| auc_10y | 177 | 0 | 12.33 |
| auc_20y | 57 | 0 | 9.5 |
| auc_30y | 175 | 0 | 12.0 |
| auc_tips | 174 | 0 | 12.17 |
| refunding | 58 | 0 | 4.0 |

## Results (daily net ledger, bp per USD 3k DV01 unit; each held cell risks about 1 bp per event)

| book | period | Sharpe | NW t | years > 0 | gross Sharpe | mean net bp/day | placebo pct | placebo p95 |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| full | 2013-2018 | +0.61 | +1.67 | 5/6 | +0.80 | 0.0362 | 96.5 | +0.57 |
| full | 2019-2024 | +0.87 | +2.37 | 6/6 | +0.96 | 0.0832 | 100.0 | +0.37 |
| ex_month_end | 2013-2018 | +0.46 | +1.23 | 5/6 | +0.66 | 0.0247 | 89.5 | +0.59 |
| ex_month_end | 2019-2024 | +0.93 | +2.50 | 6/6 | +1.04 | 0.0741 | 100.0 | +0.37 |
| ex_month_quarter_end | 2013-2018 | +0.43 | +1.15 | 5/6 | +0.63 | 0.0228 | 87.5 | +0.59 |
| ex_month_quarter_end | 2019-2024 | +0.93 | +2.39 | 6/6 | +1.05 | 0.0682 | 100.0 | +0.38 |

By test year (Sharpe inside the calendar year; summed net bp):

| year | cells held | full Sharpe | full net | ex-month-end Sharpe | ex-month-end net |
|---|---:|---:|---:|---:|---:|
| 2013 | 9 | -0.04 | -0.3 | -0.25 | -2.1 |
| 2014 | 6 | +1.08 | 9.6 | +0.83 | 6.2 |
| 2015 | 14 | +0.18 | 4.0 | +0.21 | 4.8 |
| 2016 | 11 | +1.36 | 24.7 | +0.85 | 12.5 |
| 2017 | 11 | +0.35 | 3.9 | +0.75 | 7.5 |
| 2018 | 13 | +0.90 | 12.3 | +0.71 | 8.0 |
| 2019 | 13 | +1.31 | 22.0 | +1.12 | 17.3 |
| 2020 | 13 | +2.62 | 44.1 | +2.22 | 35.8 |
| 2021 | 13 | +0.83 | 15.2 | +1.08 | 16.0 |
| 2022 | 11 | +0.68 | 24.7 | +0.61 | 17.6 |
| 2023 | 15 | +0.21 | 6.6 | +0.38 | 10.1 |
| 2024 | 12 | +0.79 | 12.1 | +1.17 | 14.2 |

Cells most often held (of 12 test years): `cpi/W4/ZN/ZB` 9, `ppi/W2/UB` 9, `auc_5y/W4/ZT` 8, `auc_2y/W3/ZN` 7, `month_end/W1/ZF` 6, `quarter_end/W1/ZT` 6, `auc_7y/W4/ZT` 5, `ism_mfg/W1/ZT` 5, `ism_mfg/W1/ZF` 5, `month_end/W2/ZT` 4.

Cells most often held in 2019-2024 (of 6): `ppi/W2/UB` 6, `quarter_end/W1/ZT` 5, `cpi/W4/ZN/ZB` 5, `ism_mfg/W1/ZF` 5, `auc_5y/W4/ZT` 5, `month_end/W1/ZF` 4, `auc_3y/W2/ZT` 4, `cb_conf/W1/ZB` 4, `auc_10y/W1/TN` 4, `auc_2y/W3/ZN` 3.

Largest 2019-2024 contributors (weighted net bp, before netting): `auc_3y/W2/ZT` +22.6, `auc_10y/W1/TN` +21.2, `ism_mfg/W1/ZF` +16.2, `ppi/W2/UB` +16.1, `auc_5y/W4/ZT` +13.6, `auc_20y/W1/UB` +9.0; largest detractors: `ism_svc/W1/ZT` -6.4, `auc_tips/W2/ZN/ZB` -4.7, `ism_svc/W2/UB` -4.6.

Placebo: 200 fake calendars through the same machine; they hold 3.8 cells a year on average (real: 6-15). Full-book 2019-2024 placebo Sharpe median -0.06, p95 +0.37, p99 +0.56; the real book is above all 200. Placebo NW t p95 for 2019-2024: 1.01. 29800 of 648,600 fake dates (4.6%) came from another weekday because a year's weekday pool was too small.

## Diagnostics (report only; they do not change the verdict)

- Without 2020: 2019-2024 Sharpe +0.64 full, +0.73 ex-month-end. 2020 is the best year (Sharpe +2.62).
- Month-end leaks through other clocks. 60% of the full book's 2019-2024 net, and 55% of the ex-month-end book's, is booked on the last three sessions of a month: ISM manufacturing W1 (D-3..D-1 before the first business day) is the month-end window, and the 2/5/7-year auctions sit in the last week. Zeroing those sessions leaves Sharpe +0.60 (NW t +1.58) for the ex-month-end book. Dropping the month-end clock does not remove the month-end trade.
- Costs are small against the gross (2019-2024 gross Sharpe about 1.0 against net 0.87); pack cells are rarely held after the direction correction (ruling 7), because a red-pack round trip is far larger than its per-event drift.

## Verdict

**H1 passes on the letter of the rule**: 2019-2024 Sharpe +0.87 (>= 0.7), NW t +2.37 (>= 2), 6/6 years positive (>= 4), placebo percentile 100 (> 95). The ex-month-end book is positive in 2019-2024 (Sharpe +0.93, NW t +2.50), so the card's breadth condition holds as written. 2013-2018 (information): Sharpe +0.61, t +1.67, 5/6 years positive, placebo percentile 96.5.

Cautions for the reviewer: (1) the margin is thin (t 2.37; 0.64 Sharpe without 2020); (2) more than half of the 'ex-month-end' P&L sits on month-end sessions through other clocks, so the evidence for breadth beyond EOM-1 is weaker than the headline (zeroed: t about 1.6; an upper bound on the leak, since those sessions also carry other clocks' own moves); (3) ruling 7 was corrected after a first run (disclosed there); (4) the frozen machine's one post-pass read of 2025-01..2026-11 is Claude's call under the batch file and was not run here.
