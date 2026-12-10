# STATEWF-1 screen T (Claude, `claude-r0-20261210`)

Card: STATEWF-1, `research/signals/L0/batch_2026-12-10_b48_statewf.md`. Build T of two independent
builds (U is `claude/b48u/`, not read). Script `run_b48t.py`, tests `test_run_b48t.py`, numbers
`results.json`, trial rows `trials.jsonl` (candidate `STATEWF-1/H1/b48t`). Aggregates only: no
price level, no trade ledger, no cost parameter.

Reuse: the frozen CLOCKWF-1 machine (`b42_recon/clockwf1_frozen.py`, sha256 `8a0b623d...`, checked
at run time) is imported unchanged for the master calendar (sessions with a ZN 15:00 mark), the six
Treasury roots and the red pack (marks, DV01 units, rolls), desk-v1 at USD 3k DV01 and tick-v1, the
OPS-1 footprint, equal-risk sizing (`size_year`), the netted book ledger (`book_legs`, `ledger`),
the statistics (`period_stats`, `sharpe`) and the seal guard.

## States: source, publication lag, drops (written before any result was computed)

Every state is the value known at the 15:00 New York mark of session D. Point-in-time rule: each
observation gets a "known from" time (its file's `available_at` stamp, or the mark of the k-th
session after its date for files without one); the state at D is the latest-dated observation whose
known time is at or before the D mark. Changes and means are then taken on that known-at-D series,
so a 20-session change is known(D) - known(D-20).

| # | state | source (data on disk) | transform | known at D |
|---|---|---|---|---|
| 1 | `zn_ret20` | ZN 15:00 marks (harness `treasury_marks`, rates_1m panel) | sum of the 20 daily mark-to-mark long returns (bp per DV01 unit) to mark D | lag 0: the mark is the close of the bar ending 15:00 |
| 2 | `zn_rv20` | ZN 15:00 marks | sd of those 20 returns | lag 0 |
| 3 | `slope_2s10s_chg20` | ZT and ZN 15:00 marks | sum20(ZT) - sum20(ZN): 20-session change of the futures-implied 10y minus 2y yield, bp | lag 0 |
| 4 | `zn_ret5` | ZN 15:00 marks | sum of 5 daily returns | lag 0 |
| 5 | `es_ret5` | ES front (`ref/v1/rolls_volume`, the previous session's volume leader), close of the last 1-minute bar starting 14:00-14:59 New York (`norm/v1/ohlcv-1m`) | sum of 5 same-contract daily log returns | lag 0 (bar closes 15:00) |
| 6 | `vix_level` | FRED VIXCLS (`data/macro/vix.csv`) | level | lag 1 session (the close prints 16:15 New York, after the mark) |
| 7 | `vix_chg5` | FRED VIXCLS | known(D) - known(D-5) | lag 1 session |
| 8 | `cl_ret5` | CL front, 15:00 price as ES | sum of 5 same-contract log returns | lag 0 |
| 9 | `6e_ret5` | 6E front, 15:00 price as ES | sum of 5 same-contract log returns | lag 0 |
| 10 | `be10_chg20` | FRED T10YIE (`data/macro/tips_fred`, `t10yie_pct`) | 20-session change, bp | file's `available_at` (median about 1.8 days after the date; never less than the card's one day) |
| 11 | `swap_spread_chg20` | `data/swaps/v1/swap_spread`: 15:00 mark, primary benchmark (LIBOR to 2023-04-14, SOFR after), Treasury leg GSW; mean of the 2y, 3y, 5y spreads (no 4y on disk) | 20-session change; undefined when the two ends use different benchmarks | file's `available_at` (GSW leg: 14 days before 2021, about 1 day after) |
| 12 | `sofr_minus_iorb` | **dropped** | - | - |
| 13 | `rrp_chg20` | FRED RRPONTSYD (`data/macro/rrp.csv`), USD bn | 20-session change | lag 1 session (conservative: the NY Fed posts results 13:15 New York the same day; this file is FRED's copy) |
| 14 | `tga_chg20` | Daily Treasury Statement operating cash (`data/macro/dts_operating_cash.csv`): TGA closing balance; "Federal Reserve Account" closing balance before 2021-10-01 | 20-session change | lag 2 sessions (the statement for D is posted about 16:00 New York the next business day) |
| 15 | `tff_lev_z` | CFTC TFF futures-only, ZN (code 043602), leveraged funds long - short | z-score over the trailing 52 weekly reports | from the 15:00 mark of the Monday after the release date (`available_at`; shutdown delays included) |
| 16 | `tff_am_z` | same, asset managers long - short | z over trailing 52 reports | as 15 |
| 17 | `epu_mean20` | daily news EPU (`data/epu/daily_news.csv`) | mean of the known value over the last 20 sessions | lag 1 session |
| 18 | `zn_iv` | `data/features/v1/zn_option_iv/constant_maturity`, 30-day ATM implied vol in yield bp per day | level | file's `available_at` (13:00 New York the next day, so D-1's value at mark D). Held, so not dropped |
| 19 | `zn_zf_rel5` | ZN and ZF 15:00 marks | sum5(ZN) - sum5(ZF), bp per DV01 unit | lag 0 |
| 20 | `pd_coupon_z` | NY Fed primary dealer statistics (`data/funding/nyfed_primary_dealer.parquet`): net positions in Treasury coupons ex TIPS, sum of maturity buckets (`PDPUSGCS*NOP` 2001-07..2013-03, `PDPOSGSC-*` from 2013-04, spliced; 4 / 6 / 7 buckets in the three eras, all present every week) | z over trailing 52 weekly reports | file's `available_at` (Thursday 16:15 New York after the Wednesday as-of date: known from the next session's mark) |

**Dropped: state 12, SOFR (EFFR before 2018-04) minus IORB/IOER.** No IORB or IOER series is on
disk: `data/raw/fred` holds only TIPS and breakeven series, and `data/funding/nyfed_rates` holds
EFFR, SOFR and the target range, not the reserve rate. The card's 20 states become 19, and the
menu has 19 x 2 terciles x 2 horizons x 12 instruments = **912 cells** (not 960). SOFR and EFFR
files were therefore not loaded.

Pre-futures sessions: the futures data start 2010-06-08, so the market states (1-5, 8, 9, 11, 18,
19) have their first tercile in 2013-03..2013-05. Macro states with older files (6, 7, 10, 13-17,
20) are built on VIX trading days from 2006-01-01 before the futures calendar, so their trailing
750-session terciles exist from 2010-06-08. Training still starts at each state's first tercile
session (the card's "or each state's first available date").

Seal: nothing dated 2025-01-01 or later is used. Parquet inputs are cut inside the query. The four
CSV files (VIX, RRP, DTS, EPU) are parsed whole and cut on load, before any use (the frozen machine
does the same with its calendar files). The guard raises on any later row; the latest date loaded
per input is recorded in `results.json` (`seal`).

## Rulings (where the card is silent)

1. **Terciles:** mid-rank percentile of x(D) among the trailing 750 sessions D-749..D, D included;
   defined when x(D) is known and at least 700 of the 750 are known. Top = rank > 2/3, bottom =
   rank < 1/3 (ties share the mid rank, so a flat state, e.g. RRP before 2013-09, is in neither).
2. **Positions:** a cell opens one unit at the mark of every session in its tercile (all legs
   marked) and closes it H marks later; H5 positions overlap and are netted. Instruments, DV01 units
   and pair legs (0.5 / 0.5) are the frozen machine's.
3. **Training statistic (the card's "daily P&L of the cell"):** the cell's own daily mark-to-market
   P&L, one unit per position, on every session from the state's first tercile session to the last
   session before 1 January Y (flat sessions count as 0; positions still open at year end are marked
   to that session). Cost = the cell's own netted orders (desk-v1 / tick-v1; a roll trades both
   contracts). Direction = sign of the training gross; net = direction x gross - cost. Eligible
   when NW t of the net (automatic lag floor(4 (n/100)^(2/9)), as the frozen ruling 5) >= 2.5, net
   mean > 0 in both halves (by session count) and >= 250 sessions holding a position.
4. **One cell per state:** the eligible cell with the highest training t.
5. **Size:** the frozen `size_year`: weight = r_Y / sd, sd = sd of the directional daily net on the
   holding sessions of training, r_Y = min over held cells of sd / c, c = most positions of the cell
   open at once in the test year (1 for H1, up to 5 for H5). Every held cell has equal risk and no
   state ever holds more than one USD 3k DV01 unit.
6. **Book:** the frozen ledger: positions entered in test year Y (by entry session), orders of the
   same contract at the same minute netted before cost, rolls charged; daily net on every session
   (flat = 0); Sharpe x sqrt(252); NW t at lag 10; a year is positive when its summed net > 0. The
   OPS-1 buyback footprint from 2024-05-01 is excluded as in the frozen ruling 9.
7. **Placebo:** 200 runs (seed 20261210 + k); in each, every state's known span is circularly
   shifted by an independent offset drawn uniformly from [250, span - 250] sessions; terciles are
   recomputed on the shifted series and the same machine runs. Percentile = share of placebo
   Sharpes below the real one.
8. **CLOCKWF-1 comparison:** the frozen script's own `run_machine` (primary automatic lag, full
   book, its OPS-1 footprint), test years 2019-2024 (and 2013-2018 for information), recomputed in
   the same process. Equal-risk sum = each daily book divided by its own sd over the same period.
9. **Post-pass read:** `--post-pass-read` (off by default and refused otherwise) loads data to
   2026-11-30 and tests 2025-2026 into `results_postpass.json`. Not run.

## Results (default run, 200 placebos, test years 2013-2024)

| period | Sharpe | NW t (lag 10) | years > 0 | placebo percentile (p95) |
|---|---:|---:|---:|---:|
| 2013-2018 (development, information) | 0.25 | 0.79 | 3/6 | 76.5 (0.51) |
| **2019-2024 (validation, decision)** | **1.06** | **2.89** | **5/6** | **100 (0.58)** |

By year (Sharpe; cells held): 2013 0.00 (0), 2014 0.00 (0), 2015 0.23 (3), 2016 2.48 (3), 2017 0.50
(5), 2018 -0.56 (5), 2019 -0.08 (3), 2020 1.30 (4), 2021 0.30 (5), 2022 1.23 (5), 2023 1.18 (4),
2024 1.62 (7). No cell is eligible in 2013-2014: the market states have no tercile before 2013-03 and
no cell reaches 250 holding sessions with t >= 2.5 on the short macro-state training. Costs take
about 8% of gross in 2019-2024 (12% in 2013-2018).

CLOCKWF-1 (frozen script, recomputed here, primary lag): 2019-2024 Sharpe 1.05 (t 2.78), 2013-2018
0.58.

| | 2019-2024 | 2013-2018 |
|---|---:|---:|
| daily correlation with CLOCKWF-1 | **0.07** | 0.29 |
| equal-risk sum Sharpe (NW t) | **1.44 (3.71)** | 0.52 (1.52) |
| CLOCKWF-1 alone | 1.05 | 0.58 |

Cells held most often (state-years; 44 over 2013-2024, 28 over 2019-2024; sign + long, - short):

| cell | 2013-2024 | 2019-2024 |
|---|---:|---:|
| `vix_chg5/bottom/H1/ZF/ZN` (-) | 6 | 3 |
| `es_ret5/top/H1/ZF/ZN` (-) | 5 | 5 |
| `6e_ret5/bottom/H1/ZB` (+) | 4 | 4 |
| `tga_chg20/top/H5/ZT/ZF` (-) | 4 | 4 |
| `vix_chg5/bottom/H5/ZT/ZN` (-) | 3 | 3 |
| `tga_chg20/top/H5/ZF` (+) | 3 | 0 |
| `tff_lev_z/bottom/H1/PACK` (+) | 3 | 0 |
| `cl_ret5/bottom/H1/UB` (+) | 2 | 2 |
| `zn_zf_rel5/top/H1/TN` (-) | 2 | 2 |

States held (2019-2024): ES 6, VIX change 6, 6E 4, TGA 4, CL 3, ZN-ZF 2, breakeven, TFF leveraged,
primary dealer 1 each. Mostly H1 and curve pairs (ZF/ZN, ZT/ZF, ZT/ZN): after equity rallies or VIX
falls the book is short the pair (long the longer leg per DV01, a flattener).

Information only (not deciding, not pre-registered; real run without placebo), 2019-2024 Sharpe /
t / years > 0: ES, CL, 6E states lagged one more session 1.18 / 3.09 / 5; without `es_ret5` 0.86 /
2.40 / 6; without `vix_chg5` 0.85 / 2.35 / 6; without `tga_chg20` 1.08 / 2.84 / 5; without
`6e_ret5` 1.14 / 2.99 / 5. The result does not rest on the same-minute 15:00 timing of the
cross-asset states, nor on any one state.

## Verdict (build T)

| gate (card pass rule) | value | pass |
|---|---|---|
| 2019-2024 Sharpe >= 0.7 | 1.06 | yes |
| NW t >= 2.0 | 2.89 | yes |
| >= 4 of 6 years positive | 5/6 (2019 negative) | yes |
| above the placebo's 95th percentile | 100th (p95 0.58) | yes |
| daily correlation with CLOCKWF-1 < 0.3 | 0.07 | yes |
| equal-risk sum above CLOCKWF-1 alone | 1.44 > 1.05 | yes |
| both builds agree | pending reconciliation with build U | - |

**Build T passes rules 1 and 2.** Rule 3 needs build U. Caveats: 2013-2018 is weak (0.25, 76th
placebo percentile, two empty years); the menu has 912 cells, not 960 (state 12 dropped); the
training statistic, tercile ties and the pre-futures calendar for macro states are this build's
rulings (above). The post-pass read (2025-01-01..2026-11-30) is Claude's; it was not run.

Seal: latest date loaded over every input is 2024-12-31 (`results.json`, `seal`). Checks:
`ruff format`, `ruff check` and `pytest research/signals/L0/claude/b48t` (11 tests) pass.
