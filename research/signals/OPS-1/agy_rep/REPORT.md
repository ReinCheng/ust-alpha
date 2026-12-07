# OPS-1 Blind Replication Report (H1 and R1 Long End)

- **Role:** Independent blind replicator (`agy`)
- **Run ID:** `agy-rep-20261207`
- **Source rules read (only):** `research/signals/OPS-1/README.md` (including Amendments 1–4),
  `research/signals/PROCESS.md` (sections 2b and 3), `AGENTS.md`, `CONTRIBUTING.md`, and
  `src/ustalpha/studies/ops1.py`. No other OPS-1 review, audit, or study file was read.
- **Data:** `OPS-1` study extract (`USTALPHA_DATA_DIR`, bars after `2022-12-31` and all Treasury
  buybacks physically absent).
- **Decision sizing & costs:** USD 3,000 DV01 per leg (four orders per pair) under `desk-v1`;
  stress cost `tick-v1` (one contract tick + USD 2.50 per contract per round trip on both legs).
- **Artifacts:** `rep.py`, `test_rep.py`, `results.json`, `trials.jsonl`.

---

## 1. Headline Results (H1 and R1)

Windows are defined by `operationDate`: **development** `2010-08-01..2018-12-31` (`764` eligible
coupon operation days, NW lag `6`) and **validation** `2019-01-01..2022-12-31` (`405` eligible
coupon operation days, NW lag `5`). Daily Newey-West *t*-statistics use the Bartlett kernel with
`lag = max(floor(4 * (T / 100)^(2/9)), 2)` on the daily series of all eligible coupon operation
days in the window (flat days = `0.0`, per Amendment 2).

| Metric | H1 Dev | H1 Val | R1 Dev (`F=UB`) | R1 Val (`F=UB`) |
|---|---:|---:|---:|---:|
| Eligible operation days | 764 | 405 | 764 | 405 |
| Active days (≥ 1 pair) | 515 | 368 | 278 | 129 |
| **Number of pairs** | **532** | **452** | **278** | **129** |
| Share of sales | 2.82% | 0.00% | 0.36% | 0.00% |
| **Gross bp per pair** | **+0.2682** | **+0.1994** | **+0.3318** | **+0.3496** |
| **Desk net bp per pair (`desk-v1`, 3k)** | **+0.1848** | **+0.1155** | **+0.2543** | **+0.2715** |
| **Desk net bp per eligible op day** | **+0.1287** | **+0.1289** | **+0.0925** | **+0.0865** |
| **Desk net daily NW *t* (flat=0)** | **3.648** | **1.669** | **6.387** | **2.961** |
| Desk net USD per pair (3k DV01) | +554.45 | +346.36 | +762.93 | +814.36 |
| Desk net USD per eligible op day | +386.08 | +386.55 | +277.61 | +259.39 |
| **`tick-v1` stress net bp per pair** | **-0.1044** | **-0.1499** | **+0.0298** | **+0.1073** |
| **`tick-v1` daily NW *t* (flat=0)** | **-2.087** | **-2.327** | **+0.768** | **+1.198** |
| `tick-v1` pair-series NW *t* (alt.) | -2.089 | -2.187 | +0.785 | +1.230 |
| **Desk net / day ex best 5 days (`T-5`)** | **+0.0943** | **+0.0387** | **+0.0778** | **+0.0502** |
| Desk net / pair ex best 5 days | +0.1364 | +0.0355 | +0.2162 | +0.1620 |
| **Leave-one-year-out NW *t* range** | **3.067 .. 3.659** | **0.301 .. 1.998** | **4.883 .. 6.448** | **1.912 .. 2.932** |
| **Overnight gross share (15:00→08:20)** | **37.49%** | **56.02%** | **57.13%** | **55.32%** |
| **Intraday gross share (08:20→exit)** | **62.51%** | **43.98%** | **42.87%** | **44.68%** |
| Overnight gross share (Amend. 2, 08:59) | 52.41% | 59.36% | 68.00% | 55.63% |
| Intraday gross share (Amend. 2, 08:59→exit) | 47.59% | 40.64% | 32.00% | 44.37% |
| Pair hit rate (`desk-v1` net > 0) | 59.02% | 52.88% | 65.11% | 62.79% |

**Summary reading:** H1 passes both the development (`desk_net/pair = +0.1848 bp > 0`, daily NW
*t* = `3.648 >= 1.5`) and validation (`desk_net/pair = +0.1155 bp > 0`) gates under `desk-v1`, but
fails `tick-v1` stress in both windows (`-0.1044 bp`, `-0.1499 bp`) and loses most of its validation
signal when 2021 is dropped (LOYO min *t* = `0.301`). Restricting to R1 (`F = UB`) raises per-pair
gross and desk net (`+0.2543 bp` dev, `+0.2715 bp` val), lifts daily NW *t* to `6.387` (dev) and
`2.961` (val), keeps `tick-v1` net positive in both windows (`+0.0298 bp` dev, `+0.1073 bp` val),
and keeps LOYO *t* above `4.88` in development and above `1.91` in validation.

---

## 2. R1 Pairs by Hedge Future (and H1 by Purchased Future)

### R1 (`F = UB`) count by hedge future `G`

| Hedge future `G` | R1 Development pairs | R1 Validation pairs | Total |
|---|---:|---:|---:|
| `ZB` | 272 | 121 | 393 |
| `ZN` | 6 | 5 | 11 |
| `ZT` | 0 | 2 | 2 |
| `ZF` | 0 | 1 | 1 |
| `TN` | 0 | 0 | 0 |
| **Total** | **278** | **129** | **407** |

Nearly all R1 pairs hedge `UB` with `ZB` (`97.8%` in dev, `93.8%` in val); on days when operations
also covered `ZB` (and `TN` in validation), H1's nearest-unpurchased rule falls back to `ZN`, `ZF`,
or `ZT`.

### H1 breakdown by purchased future `F` (Amendment 3)

| Purchased `F` | Dev pairs | Dev gross (bp) | Dev desk net (bp) | Dev `tick-v1` (bp) | Val pairs | Val gross (bp) | Val desk net (bp) | Val `tick-v1` (bp) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `ZT` | 27 | +0.0191 | -0.0564 | -0.6219 | 63 | +0.2862 | +0.2104 | -0.1632 |
| `ZF` | 55 | +0.3105 | +0.2165 | -0.1309 | 60 | +0.4858 | +0.3927 | +0.0689 |
| `ZN` | 118 | +0.2200 | +0.1260 | -0.2126 | 60 | -0.0029 | -0.0968 | -0.4199 |
| `TN` | 2 | +0.4328 | +0.3379 | +0.0453 | 62 | +0.2359 | +0.1417 | -0.1215 |
| `ZB` | 52 | +0.1158 | +0.0326 | -0.2854 | 78 | -0.2129 | -0.2901 | -0.5473 |
| `UB` | 278 | +0.3318 | +0.2543 | +0.0298 | 129 | +0.3496 | +0.2715 | +0.1073 |

---

## 3. Concentration, Leave-One-Year-Out, and Regime Diagnostics

### Best 5 days removed

- **H1 Dev** best 5 dates: `2010-09-01`, `2011-09-23`, `2010-12-07`, `2011-06-14`, `2012-11-07`.
  Desk net/day drops from `+0.1287` to `+0.0943 bp` (`T-5 = 759` days; `+0.0937 bp` if zeroed on
  `T = 764`); desk net/pair drops from `+0.1848` to `+0.1364 bp` (`525` pairs).
- **H1 Val** best 5 dates: `2020-04-08`, `2020-04-16`, `2020-04-07`, `2021-03-12`, `2021-04-09`.
  Desk net/day drops from `+0.1289` to `+0.0387 bp` (`T-5 = 400`; `+0.0382 bp` zeroed); desk
  net/pair drops from `+0.1155` to `+0.0355 bp` (`436` pairs).
- **R1 Dev** best 5 dates: `2011-08-22`, `2012-05-31`, `2013-12-19`, `2010-10-26`, `2013-06-28`.
  Desk net/day drops from `+0.0925` to `+0.0778 bp` (`T-5 = 759`; `+0.0773 bp` zeroed); desk
  net/pair drops from `+0.2543` to `+0.2162 bp` (`273` pairs).
- **R1 Val** best 5 dates: `2020-04-16`, `2020-05-14`, `2021-04-15`, `2020-04-15`, `2020-09-08`.
  Desk net/day drops from `+0.0865` to `+0.0502 bp` (`T-5 = 400`; `+0.0496 bp` zeroed); desk
  net/pair drops from `+0.2715` to `+0.1620 bp` (`124` pairs).

### Leave-one-year-out daily NW *t* (desk net)

| Dropped year | H1 Dev LOYO *t* | R1 Dev LOYO *t* | Dropped year | H1 Val LOYO *t* | R1 Val LOYO *t* |
|---|---:|---:|---|---:|---:|
| 2010 | **3.067** (min) | **6.448** (max) | 2019 | **1.998** (max) | 2.787 |
| 2011 | 3.151 | 6.352 | 2020 | 1.703 | **2.932** (max) |
| 2012 | 3.522 | **4.883** (min) | 2021 | **0.301** (min) | **1.912** (min) |
| 2013 | 3.238 | 4.961 | 2022 | 1.709 | 2.804 |
| 2014 | 3.415 | 5.856 | | | |
| 2016 | **3.659** (max) | 6.393 | | | |
| 2017 | 3.631 | 6.378 | | | |

(Years 2015 and 2018 have zero eligible operations. For R1 Dev, 2016 has 0 UB pairs; restricting
LOYO to active years yields the identical `[4.883, 6.448]` range.)

### Amendment 2 diagnostics & purchases vs sales

- **Excluding the 18 front-switch pairs** (`9` dev + `9` val in H1; `3` dev + `2` val in R1):
  - H1 Dev (`523` pairs): desk net/pair `+0.1638 bp`, daily NW *t* = `3.214`
  - H1 Val (`443` pairs): desk net/pair `+0.1082 bp`, daily NW *t* = `1.559`
  - R1 Dev (`275` pairs): desk net/pair `+0.2506 bp`, daily NW *t* = `6.366`
  - R1 Val (`127` pairs): desk net/pair `+0.2547 bp`, daily NW *t* = `2.767`
- **Validation excluding `2020-03-12..2020-04-30`** (`371` eligible op days):
  - H1 Val (`397` pairs): desk net/pair `+0.0802 bp`, daily NW *t* = `1.165`
  - R1 Val (`116` pairs): desk net/pair `+0.2476 bp`, daily NW *t* = `3.008`
- **Purchases vs sales (Dev):** H1 purchases (`517` pairs) gross `+0.2835`, desk net `+0.1999 bp`;
  H1 sales (`15` pairs) gross `-0.2593`, desk net `-0.3362 bp`. R1 purchases (`277` pairs) gross
  `+0.3311`, desk net `+0.2535 bp`; R1 sales (`1` pair, `2017-12-06`) gross `+0.5466`, desk net
  `+0.4696 bp`. Validation has zero sales (`0` pairs).

---

## 4. Rule Readings, Ambiguities, and Alternatives

1. **Overnight / intraday split timestamp (`08:20` vs `08:59`):**
   - *Primary (brief):* `15:00` prior session to `08:20` NY uses the close of the 1-minute bar
     starting `08:19` NY (ending `08:20:00`, fallback `08:05..08:18` NY), consistent with the
     `14:59`-for-`15:00` and `(closeTime - 1m)`-for-exit convention. All `984` pairs have valid
     marks (`n_obs = 532 / 452` H1, `278 / 129` R1). Intraday is the additive complement
     `gross - overnight` (entry-price denominator, so shares sum to `100%`).
   - *Alternative A (`08:20` bar start, ending `08:21:00`):* Overnight gross shares are `37.16%`
     (H1 Dev), `56.62%` (H1 Val), `56.76%` (R1 Dev), `56.71%` (R1 Val) — within `1.4 pp` of primary.
   - *Alternative B (pre-registered Amendment 2, `08:59` bar close, fallback `08:45..08:58`):*
     Overnight gross shares are `52.41%` (H1 Dev), `59.36%` (H1 Val), `68.00%` (R1 Dev), `55.63%`
     (R1 Val). In development, `08:20–09:00` NY (covering `08:30` macro releases and early NY cash
     flow) accounts for `+14.9 pp` of H1 gross and `+10.9 pp` of R1 gross.
   - *Alternative C (standalone intraday return using split mark in denominator):* differs by at
     most `0.31 pp` across all four variant-window cells (`results.json`).
2. **Daily series for R1 Newey-West *t*:**
   - *Primary (Amendment 2):* All eligible coupon operation days in the window (`764` dev, `405`
     val), with non-UB operation days coded as `0.0`: R1 desk NW *t* = `6.387` (dev) and `2.961`
     (val).
   - *Alternative (active R1 days only, `278` dev / `129` val):* R1 desk net/active day = `+0.2543`
     (dev, NW *t* = `6.651`) and `+0.2715 bp` (val, NW *t* = `3.113`). For H1 active days (`515`
     dev / `368` val): desk net/active day = `+0.1909` (NW *t* = `3.610`) and `+0.1418 bp` (NW *t*
     = `1.763`).
3. **`tick-v1` stress conversion and *t*-statistic:**
   - *Primary:* Consistent with definition 7 (`r = 10_000 * ΔP / (P_entry * D)`), one contract's
     DV01 is `P_entry * (unit_of_measure_qty / 100) * D * 1e-4`, so leg round-trip cost in yield bp
     is `10_000 * (min_price_increment + 2.50 / point_value_usd) / (P_entry * D)`, using exact
     `(root, instrument_id, raw_symbol, date)` tick lookup (catching the 2019 `ZT` tick halving from
     `1/128` to `1/256`). Primary *t* uses the daily eligible-day series (`flat = 0`); pair-series
     NW *t* is reported alongside in Section 1 and differs by `< 0.15`.
4. **`TN` launch date (`2016-01-11`):**
   - `rolls.parquet` contains `257` pre-2016 rows under root `TN` (non-Treasury symbols such as
     `TNX0`). Enforcing section 1.2 (`d >= 2016-01-11`) excludes them completely from both
     purchased and hedge candidate sets.
5. **Best-5-days mean:**
   - *Primary:* Mean over the remaining `T - 5` eligible operation days (`759` dev, `400` val),
     plus the per-pair mean excluding all pairs on those 5 days. Zeroing the 5 days on all `T` days
     changes the daily mean by `<= 0.0006 bp` (`results.json`).

---

## 5. Operation Mapping & Exclusion Audit

Every single row of `fed_tsy_ops.csv` (`1,592 / 1,592`, asserted in `rep.py`) is mapped to at least
one traded pair or excluded with an explicit reason:

| Status | Reason | Operation rows |
|---|---|---:|
| `mapped` | `mapped_to_traded_pair` | 935 |
| `excluded` | `covers_no_future` (maturity range contains no front `S_F(d)`) | 288 |
| `excluded` | `no_unpurchased_hedge` (all available futures covered that day) | 92 |
| `excluded` | `missing_exit_bar` (`2020-02-28`, `ZN/ZF`, `11:00`, `OR 022820 1`) | 1 |
| `excluded` | `par_below_100m_test_op` (small-value operational exercises) | 6 |
| `excluded` | `non_coupon_type:Outright TIPS Purchase` | 186 |
| `excluded` | `non_coupon_type:Outright TIPS Sale` | 11 |
| `excluded` | `non_coupon_type:Outright Bill Purchase` | 50 |
| `excluded` | `non_coupon_type:Outright Bill Sale` | 2 |
| `excluded` | `non_coupon_type:Outright Agency Debt Purchase` | 10 |
| `excluded` | `non_coupon_type:Outright FRN Purchase` | 8 |
| `excluded` | `non_coupon_type:Outright FRN Sale` | 3 |
| **Total** | **All rows accounted for (`assert` passed)** | **1,592** |

Notes on mark hygiene:
- Zero mixed-direction skips occurred (`0` rows).
- Zero missing entry marks occurred; all `984` traded pairs used the exact `14:59` NY bar on the
  same prior session for both legs (holiday half-sessions and the `2020-02-27` afternoon outage
  skipped cleanly per `PROCESS.md` §2b C1).
- Eight H1 pairs (none in R1) used an exit fallback bar within 5 minutes before `closeTime`.
- One planned pair (`2020-02-28`, `ZN/ZF`, `11:00`) had zero bars in `10:00..12:00` NY and was
  dropped per §1.6, leaving `18` front-switch pairs (`9` dev + `9` val), matching Amendment 2.

---

## 6. Causality Self-Check

Two independent corruption tests executed inside `rep.py` both **passed**:

1. **Per-pair post-exit price corruption (all `984` traded pairs):** For every traded pair, every
   OHLC price strictly after that pair's `exit_bar_ts_utc` on its entry and operation sessions was
   overwritten with `-999,999.0`, and indexing plus pricing were re-run. All `984 / 984` positions
   and entry dates were identical, with `max_abs_diff = 0.0` across `gross_bp`, `desk_net_bp`, and
   `tick_net_bp`.
2. **Full-dataset multi-cutoff `NaN` corruption:** Across all six full `bars_1m` tables, all OHLC
   prices strictly after four cutoffs (`2011-12-31`, `2014-12-31`, `2020-06-30`, `2021-12-31` UTC)
   were set to `NaN` and the full pipeline was re-run. All `143`, `526`, `678`, and `961` pre-cutoff
   pairs matched bit-for-bit in positions and P&L.

(Caveat noted in Amendment 1: the USD 100 million filter uses `totalParAmtAccepted` as a proxy for
the Desk's pre-announced small-value test-operation label; front-switch pairs (`18 / 984`) use
session `d`'s `is_front` contract entered at `15:00` on `d-1`, and excluding them is reported in
Section 3.)
