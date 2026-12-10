# L0 batch 48, screen U (Claude, run `claude-r1-20261210`): STATEWF-1

Independent build U of card STATEWF-1 (`research/signals/L0/batch_2026-12-10_b48_statewf.md`). Screen
T's folder (`claude/b48t/`) was not read. Script `run_b48u.py`, tests `test_run_b48u.py`, aggregates
in `results.json`, trial rows in `trials.jsonl` (candidate `STATEWF-1/H1/b48u`). Reused from the
frozen CLOCKWF-1 machine (`../b42_recon/clockwf1_frozen.py`, sha256 `8a0b623d...`, pinned and checked
at run time): the 12 instruments' 15:00 marks and DV01 units, desk-v1 / tick-v1 costs, roll flags, the
OPS-1 buyback footprint, and its own 2019-2024 book for the comparison. The states, terciles, cells,
selection, sizing, book ledger and placebo are built here. Aggregates only: no price level, no state
level, no cost parameter.

## Part 1. States, sources, publication lags and drops (written 2026-12-10 before any return was computed)

Every state is joined as of 15:00 New York of session D: the latest observation whose usable time is
at or before that instant. "Usable" is the publication rule in the third column.

| # | state | source on disk | lag applied (known at 15:00 of D) | first tercile on the master |
|---|---|---|---|---|
| 1 | ZN 20-session return | ZN 15:00 marks (frozen machine, `rates_1m` panel); sum of the last 20 daily returns, bp per USD 3k DV01 | none: the mark of D closes at 15:00 | 2013-07 |
| 2 | ZN 20-session realized vol | same; sd (ddof 1) of the last 20 returns | none | 2013-07 |
| 3 | 2s10s futures-implied slope, 20-session change | ZT and ZN marks; sum of the last 20 (ZT return - ZN return) = ZN yield change - ZT yield change | none | 2013-07 |
| 4 | ZN 5-session return | ZN marks | none | 2013-06 |
| 5 | ES 5-session return | ES front (`ref/v1/rolls_volume`, previous-session volume) 15:00 price = close of the last 1-minute bar starting 14:00-14:59 New York (`norm/v1/ohlcv-1m`); sum of 5 same-contract log returns, bp | none: the latest ES session at or before D | 2013-06 |
| 6 | VIX level | FRED VIXCLS (`data/macro/vix.csv`), CBOE close | value dated t used from D > t (close published 16:15 on t) | 2010-06 |
| 7 | VIX 5-session change | same; change over 5 observations | as 6 | 2010-06 |
| 8 | CL 5-session return | CL front 15:00 price, as 5 | as 5 | 2013-06 |
| 9 | 6E 5-session return | 6E front 15:00 price, as 5 | as 5 | 2013-06 |
| 10 | 10-year breakeven, 20-session change | FRED T10YIE (`data/macro/tips_fred`, `t10yie_pct`), bp | the file's `available_at` = 16:15 New York the next business day, so at 15:00 of D the latest value is usually dated D-2. This is stricter than the card's "lagged one day", which would use a value before its stated publication time | 2010-06 |
| 11 | Swap spread (2-5y swaps minus GSW), 20-session change | `data/swaps/v1/swap_spread`: mark 15:00, `treasury_source` gsw, primary benchmark (LIBOR, then SOFR); mean of the 2, 3 and 5-year spreads (all three required); change over 20 observations, never across the benchmark switch | the file's `available_at` (the later of the swap mark and the GSW curve publication, about two weeks after the date) | 2013-07 |
| 12 | SOFR (EFFR before 2018-04) minus IORB/IOER | - | - | **dropped**: no IORB or IOER series on disk (`data/raw/fred` holds only TIPS real yields and breakevens; `data/macro` has SOFR and EFFR but no IORB/IOER). 19 states, 912 cells |
| 13 | ON RRP, 20-session change | FRED RRPONTSYD (`data/macro/rrp.csv`); change over 20 observations (sparse test operations before 2013-09, daily after) | value dated t used from D > t (results published about 13:15 on t) | 2011-09 |
| 14 | TGA, 20-session change | Daily Treasury Statement (`data/macro/dts_operating_cash.csv`): Federal Reserve Account close to 2021-09-30, TGA close 2021-10-01..2022-04-15, TGA Closing Balance from 2022-04-18; change over 20 record dates | record date t used from 16:00 New York of the next federal business day after t | 2010-06 |
| 15 | TFF leveraged-fund net ZN z-score | CFTC TFF futures-only (`data/positioning/cftc_tff`), ZN, leveraged money long - short; z = (net - mean of the previous 52 reports) / their sd, at least 26 | usable from the Monday after the release date (`available_at`, normally Friday 15:30) | 2010-06 |
| 16 | TFF asset-manager net ZN z-score | same, asset managers | as 15 | 2010-06 |
| 17 | Daily EPU, 20-session mean | `data/epu/daily_news.csv`; mean of the as-of value over the last 20 sessions | value dated t used from D >= t + 2 calendar days (published the next day; one day of margin) | 2010-06 |
| 18 | ZN option implied vol | `data/features/v1/zn_option_iv/constant_maturity`, 30-day ATM `atm_iv_ann`; held from 2010-06, so kept | the file's `available_at` (next day about 12:00-13:00) | 2013-06 |
| 19 | ZN-ZF 5-session relative return | ZN and ZF marks; sum of 5 (ZN return - ZF return), bp per DV01 | none | 2013-06 |
| 20 | Primary-dealer net coupon position z-score | NY Fed FR 2004 (`data/funding/nyfed_primary_dealer.parquet`): net outright nominal coupon positions = sum of the maturity buckets (to 2013-03: PDPUSGCS 3L/36/611/M11 NOP; from 2013-04-03: PDPOSGSC L2, G2L3, G3L6, G6L7, G7L11, G11, with G11 = G11L21 + G21 from 2022); z over the previous 52 weeks (at least 26), restarted at the 2013-04 definition break | the file's `available_at` (Thursday 16:15 New York, 8-9 days after the Wednesday as-of) | 2010-06 (gap 2013-04..2013-10 after the restart) |

The "first tercile" column is when 750 valid values exist. Macro states (6, 7, 10, 13-17, 20) use
their own history before 2010-06 on a federal-business-day calendar from 2005-01-03, so they have
terciles from the first master session; the futures, swap and option states start with their data in
2010-06 and get their first tercile in mid-2013.

## Rulings (where the card is silent)

1. **Terciles**: percentile rank of the state at D among its trailing 750 valid values known at D
   (D included, ties count half); top = rank > 2/3, bottom = rank < 1/3. 750 values are required (the
   card's literal window). Information only: the same machine with terciles from 250 values.
2. **Cells**: 19 states x {top, bottom} x {H1, H5} x 12 instruments = 912. An entry on D needs every
   leg's 15:00 mark on D and D+h and no unknown return in between (TN from 2016-01-11).
   Treasury-futures positions whose holding interval overlaps the OPS-1 buyback footprint
   (`configs/holdouts.toml [ops1]`, operations from 2024-05-01) are not taken, as in the frozen
   machine (ruling 9). This removes many 2024 H5 Treasury entries; the pack is outside the footprint.
3. **P&L and cost**: H1 holds one unit from the mark of D to the mark of D+1; H5 one unit per
   qualifying day from D to D+5 (overlapping units add). A cell's daily P&L is its mark-to-market gross
   minus its own netted order cost (desk-v1 at USD 3k DV01 for Treasury legs, tick-v1 for the pack;
   rolls charged as sell old + buy new).
4. **Training** for test year Y: the cell's daily net on every session from its state's first tercile
   session to 31 December Y-1 (flat = 0). Direction = sign of the training gross sum. Eligible when it
   has at least 250 qualifying entry sessions before Y, Newey-West t of the daily net >= 2.5 with the
   automatic lag floor(4 (m/100)^(2/9)) (`desk_cost.nw_t`, the frozen machine's ruling 5), and the net
   sum > 0 in both halves (split at the session of the k//2-th entry). At most one cell per state: the
   eligible cell with the highest training t.
5. **Sizing**: weight = r_Y / sd, where sd = the training sd of the cell's daily net on the sessions it
   held a position. One scale per test year: r_Y = min over held cells of sd / h (h = 1 or 5, the most
   units a cell can hold per unit of weight). So no cell ever holds more than one USD 3k DV01 unit and
   every held cell has equal risk. The frozen machine used each clock's test-year concurrency, which a
   calendar knows in advance; a state's future concurrency is unknown, so the bound h is used.
6. **Book**: year-Y cells trade entries on sessions of year Y. H5 units entered in late December run
   into January. All positions net per base instrument and contract before cost. Daily ledger on
   every master session (flat = 0); Sharpe = mean / sd x sqrt(252); NW t at lag 10 (frozen ruling 8;
   the automatic-lag t is also reported); a year is positive when its summed net > 0.
7. **Placebo**: 200 runs (seed 20261210 + k). In each, every state's series of valid values is rotated
   circularly by an independent offset drawn from [250, m - 250] (m = its number of valid values).
   Terciles are recomputed and the same machine runs.
8. **CLOCKWF-1**: the frozen machine on its own inputs, test years 2019-2024, primary lag, full book.
   The correlation is the Pearson correlation of the two daily nets on the master sessions of
   2019-2024. The equal-risk sum divides each daily net by its own 2019-2024 sd.
9. **Seal**: nothing dated 2025-01-01 or later is read by the default run.
   - CSV files are read line by line and stop at the first later row (each is checked to be in date
     order).
   - Parquet reads are filtered on the date, and on the year partition, inside the scan.
   - 1-minute queries read year partitions up to 2024 with session_date at most 2024-12-31.
   - `guard()` raises on any later row; the latest date loaded per source is in `results.json`.
   - The frozen machine's own inputs follow its documented seal: its calendar CSVs are parsed whole
     and cut on load.
10. **Post-pass read (not run)**: `--post-pass-read --confirm-builds-agree` loads through 2026-11-30
    and tests 2025 and 2026. It is refused unless the default run recorded gates 1 and 2 passed, and
    only once (`postpass.json` must not exist).

## Part 2. Results (computed after Part 1 was saved)

Run: `uv run --locked python research/signals/L0/claude/b48u/run_b48u.py` (about 75 s with 200
placebos). The master calendar has 3,640 sessions (2010-06-08..2024-12-31). There are 19 active states
and 912 cells. Every source's latest loaded date is at or before 2024-12-31 (`seal` in
`results.json`; a test asserts it).

### Book (daily net, desk-v1 / tick-v1 at USD 3k DV01, netted)

| period | Sharpe | NW t (lag 10) | NW t (auto) | years > 0 | placebo percentile (p95 of 200) |
|---|---:|---:|---:|---:|---:|
| 2013-2018 (information) | 0.17 | 0.51 | 0.50 | 3/6 | 64.0 (0.51) |
| **2019-2024 (decision)** | **0.90** | **2.44** | 2.38 | **5/6** | **99.5 (0.52)** |

Sharpe by year:
- 2013-2018: 2013 0 and 2014 0 (no cell eligible), 2015 0.18, 2016 0.90, 2017 0.31, 2018 -0.43.
- 2019-2024: 2019 -0.03, 2020 1.30, 2021 0.43, 2022 1.04, 2023 0.83, 2024 1.70.

Cells held per test year: 0, 0, 3, 4, 5, 5 (2013-2018) and 3, 4, 5, 5, 5, 6 (2019-2024). The gross
book's 2019-2024 Sharpe is 1.00; costs take about 10% of gross.

### CLOCKWF-1 comparison (2019-2024, 1,498 sessions)

- CLOCKWF-1 recomputed with the frozen script: Sharpe 1.05 (RECON.md reported 1.04 for its earlier
  hash).
- Daily correlation with STATEWF-1: **0.07**.
- Equal-risk sum: Sharpe **1.33**, above CLOCKWF-1 alone.

### Verdict (this build)

| gate | rule | result |
|---|---|---|
| 1 | Sharpe >= 0.7, NW t >= 2.0, >= 4/6 years, above placebo p95 | **pass** (0.90, 2.44, 5/6, 99.5th percentile) |
| 2 | correlation < 0.3 and equal-risk sum above CLOCKWF-1 | **pass** (0.07; 1.33 > 1.05) |
| 3 | both builds agree | for the lead, against screen T |

**Screen U: pass on gates 1 and 2.** The post-pass read was not run. It stays refused until the lead
confirms gate 3 (`--confirm-builds-agree`).

### What the machine holds

Cells held most often in 2019-2024 (count of test years; sign +1 = long the instrument as listed;
pairs are +0.5 first leg / -0.5 second):
- `es_ret5/top/H1/ZF/ZN (-1)`: 6 of 6 years, and 7 of 10 from 2015. After an ES 5-day rally in its
  top tercile, it is long ZN against ZF (DV01-neutral) for one day. It is also the cell with the
  smallest sd, so it sets each year's scale (weight 1.0).
- `fx6e_ret5/bottom/H1/ZB (+1)`: 3 years.
- `tga_chg20/top/H5/ZT/ZF (-1)`: 3 years.
- `vix_chg5/bottom/H5/ZT/ZN (-1)`: 3 years.
- `vix_chg5/bottom/H1/ZF/ZN (-1)`: 2 years.
- `cl_ret5/bottom/H1/UB (+1)`: 2 years.
- `znzf_rel5/top/H1/TN (-1)`: 2 years.

By group, 2019-2024:
- States held (cell-years): ES 6, VIX change 6, 6E 5, CL 3, TGA 3, ZN-ZF relative 2, and one each
  for breakeven, TFF leveraged funds and primary dealers.
- Never held in 2019-2024: ZN trend and volatility, 2s10s, VIX level, swap spread, RRP, asset
  managers, EPU and ZN implied vol.
- Instruments: mostly curve pairs (ZF/ZN 8, ZT/ZN 6, ZT/ZF 5), then ZB 3, UB 3, TN 2, ZN 1.
- Horizons: H1 19, H5 9.

The book is not carried by one state. Dropping any single state's cells (sizes unchanged) leaves a
2019-2024 Sharpe of 0.72 to 1.03:

| state dropped | Sharpe | NW t |
|---|---:|---:|
| es_ret5 | 0.72 | 1.94 |
| vix_chg5 | 0.74 | 2.09 |
| znzf_rel5 | 0.75 | 2.11 |
| pd_coupon_z | 0.86 | 2.35 |
| tff_levfund_z | 0.89 | 2.41 |
| be10_chg20 | 0.90 | 2.44 |
| tga_chg20 | 0.95 | 2.50 |
| cl_ret5 | 1.00 | 2.61 |
| fx6e_ret5 | 1.03 | 2.73 |

### Cautions

- **The tercile-history ruling matters.** With terciles from 250 values (expanding to 750) instead of
  the card's full 750, the same machine gives 0.34 on 2019-2024 (NW t 0.97, 4/6 years) and 0.11 on
  2013-2018. That run is information only, with no placebo. It is the first thing to compare with
  screen T. If T read the window differently, the builds may not agree on gate 3.
- **2013-2018 does not support the result.** Sharpe 0.17, at the placebo's 64th percentile. 2013 and
  2014 hold nothing, because the futures states have no tercile before mid-2013 and nothing reaches
  250 entries with t >= 2.5 in time.
- **The record is thin.** 2019 is flat, and the 2019-2024 t (2.44) is modest for a machine that
  searched 912 cells. The placebo, which reruns that search on shifted states, is the guard: real
  0.90 against p95 0.52 and p99 0.82.
- **The OPS-1 footprint removes many 2024 Treasury entries** (37 buyback days from 2024-05, all
  roots, as in the frozen machine). 2024 is still the best year (1.70).
- **The 10-year breakeven state is lagged by the file's `available_at`**, usually D-2 at 15:00 of D.
  That is stricter than the card's one-day lag; it was held only once (2024).
- **One state was dropped (SOFR minus IORB/IOER: no IORB/IOER on disk).** If the series is added,
  the card's 20th state should be screened by both builds before any post-pass read.
