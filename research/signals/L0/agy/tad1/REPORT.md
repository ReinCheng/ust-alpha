# TAD-1 Phase 2 Report: Technical-Analysis Catalogue on Daily and Weekly Bars

- **Study:** Card C (`TAD-1`), `research/signals/L0/batch_2026-12-07_ta3.md`
- **Run ID:** `agy-r0-20261207` · **Sample:** `development` (`2010-06-07..2018-12-31`; `TN` from `2016-01-11`)
- **Extract:** `data/studies/l0b10` (development sessions only; validation and holdout unread)
- **Decision contract:** `ZN` · **Replication:** `ZF`, `TN`, `ZB`, `UB`
- **Costs:** `desk-v1` at USD 3k DV01 per order (`ustalpha.eval.desk_cost`, parameters omitted); stress `tick-v1` (one tick + USD 2.50 per contract per round trip)
- **Code SHA-256 (`screen.py`):** `0d78cd2f77e07e1bb997ba125b7ad9a53f633622d4706f5fcb3fa137860814c0`

**Verdict: No `ZN` setting passes to L1; `TAD-1` stops at L0.** Joint Romano-Wolf stepdown rejects **0 / 148** settings on `ZN` at 5% (`Hansen SPA p = 0.3600`, `BH q <= 0.10`: `0 / 148`) and **0 / 148** on every replication contract (`ZF`, `TN`, `ZB`, `UB`), yielding zero cross-contract leads.

---

## (a) What We Did and Every Deviation

### Method Executed

1. **Frozen settings (`settings.csv`, commit `1d47077`):** All 148 pre-registered settings (78 daily, 70 weekly across catalogue families 1-4 and 6-9) were executed unchanged without tuning, dropping, or adding any setting.
2. **Engine and bar construction:** `screen.py` reuses `daily_adapter.py` and `src/ustalpha/ta/` unchanged. Daily OHLCV aggregates only one-minute bars closing at or before 15:00:00 New York (PROCESS 2b C1 14:59 NY mark with 14:00-14:58 fallback; sessions without a 14:00-14:59 mark are skipped). Continuous bars chain forward causally by exact same-contract mark ratios across volume-based rolls (`rolls.parquet`). Weekly and monthly bars aggregate continuous daily bars by ISO week (ending on the week's last marked 15:00 session) and calendar month.
3. **Execution, holding caps, and costs:** Decisions at session `t`'s 15:00 NY mark fill one minute later at the 15:00 bar close (15:01 NY, causally forward-filled from the 15:00 mark within the same contract/session if absent). Every uninterrupted non-zero target run is capped at 20 sessions (daily) or 12 weeks (weekly) without re-entry until the raw signal changes. Positions open into a front switch roll at 15:00 on the session before the switch (paying 2 orders) so no return crosses two contracts. P&L is in yield bp per USD 3k DV01 (`ustalpha.ta.engine.DURATION`, USD/day = `3,000 x daily_net_bp`), net of `desk-v1` at USD 3k DV01 per order and stress-tested under `tick-v1`.
4. **Multiple testing and gates:** Per contract, `ustalpha.ta.stats.family_test` runs one joint Romano-Wolf stepdown and consistent Hansen SPA over all 148 settings on the aligned `(sessions, 148)` daily net P&L matrix (stationary bootstrap, mean block 10 sessions, 2,000 draws, fixed seed `20261207`, Newey-West lag 10), plus Benjamini-Hochberg `q`-values. Daily-only (78) and weekly-only (70) family tests are reported alongside as diagnostics. A `ZN` setting passes to L1 only if it satisfies all four Card C gates: `rw_p <= 0.05`, daily net NW `t >= 2.0` (lag 10), positive daily net mean in at least 2 of 3 sub-periods (`2010-12`, `2013-15`, `2016-18`), and mean gross per trade `>= 3x` the desk round trip.

### Binding Conventions and Deviations

- **Phase-1 open questions (resolved as instructed, zero deviation):**
  1. `S11` (`S11_daily`, `S11_weekly`) kept the literal 8-tick exit with no tuning. As anticipated before scoring, daily range exceeds 8 ticks (`0.125` pt in `ZN`), so `S11_daily` averaged `1.75` sessions per trade (`669` trades, `-0.245` bp gross/trade, `t = -1.13`).
  2. `T03_daily`, `T07_daily`, and `T08_daily` stayed in the joint 148-setting matrix flagged `duplicates_trend1=true`. None came close to rejection on `ZN` (`t = +0.30, -0.11, -0.19`; all `rw_p = 1.000`) or on any replication contract; `TREND-1` decides on daily EWMA/Donchian trend following.
  3. One joint 148-setting Romano-Wolf/SPA/BH test per contract is the decision test, with daily-only and weekly-only diagnostics tabulated beside it.
  4. Short-history `TN` weekly settings (`V01_weekly`, `X01_weekly`, `X02_weekly`, etc.) were kept in `TN` replication with `n_trades` reported and `NaN` `t` where `trades == 0`.
  5. `uv run --locked pytest research/signals/L0/agy/tad1/` was run explicitly alongside `make check` because `pyproject.toml` limits default pytest discovery to `tests/` and `.claude/skills/`.
- **Minor implementation deviations / clarifications:**
  1. **`trials.jsonl` `candidate_id` cleaning:** `settings.csv` uses underscores (`T01_daily`, `S04w_daily`) rather than dashes. Because the required regex `^[A-Z0-9]+-[0-9A-Za-z]+/[A-Za-z0-9]+/[A-Za-z0-9_.-]+$` allows only alphanumerics in the middle segment, `screen.py` strips all non-alphanumeric characters (`_` and `-`) from `setting_id` (`TAD-1/T01daily/ZN`, `TAD-1/S04wdaily/ZN`), preserving 148 unique IDs per root. Note also that `run_id` is set to `agy-r0-20261207` exactly as instructed; `src/ustalpha/decisions.py`'s `RUN` regex currently lists `claude|codex|grok|gemini` rather than `agy`, which Claude should note before merging into `research/signals/L0/trials.jsonl`.
  2. **Causal calendar week-end / month-end exits:** `S01_daily` exits at Friday (`weekday == 4`) and `S03_daily` exits on the last calendar weekday of the month rather than peeking at `session_date[t + 1]` for holiday Fridays/month-ends; on holiday-shortened weeks/months, any remaining position flattens on the first bar of the next week/month. All custom Family 4 (`S*`) and Family 9 (`X*`) rules pass strict causality checks (`assert_causal` and raw-data truncation in `test_screen.py`).
  3. **Sub-period NW lag:** `ustalpha.ta.stats.subperiods` defaults to lag 5, so `screen.py` computes sub-period NW `t` using `ustalpha.ta.stats.nw_t(..., lag=10)` so every NW `t` in `TAD-1` uses lag 10 consistently.

---

## (b) Results

### 1. Family Tests by Contract (Joint 148-Setting Decision Test + Horizon Diagnostics)

| Contract | Scope | Settings | Tested | RW rej (5%) | BH q <= 0.10 | Hansen SPA p | Best setting | Best daily net NW t | Passes L1 |
|---|---|---:|---:|---:|---:|---:|---|---:|---:|
| **`ZN` (decision)** | **Joint (all)** | **148** | **145** | **0** | **0** | **0.3600** | **`T13_weekly`** | **+2.61** | **0** |
| `ZN` | Daily only (diag) | 78 | 78 | 0 | 0 | 0.9370 | `K06_daily` | +1.59 | — |
| `ZN` | Weekly only (diag) | 70 | 67 | 0 | 0 | 0.2020 | `T13_weekly` | +2.61 | — |
| `ZF` | Joint (all) | 148 | 145 | 0 | 0 | 0.5835 | `T13_weekly` | +2.31 | 0 |
| `ZF` | Daily only (diag) | 78 | 78 | 0 | 0 | 0.8720 | `R08_daily` | +1.69 | — |
| `ZF` | Weekly only (diag) | 70 | 67 | 0 | 0 | 0.3655 | `T13_weekly` | +2.31 | — |
| `TN` | Joint (all) | 148 | 141 | 0 | 0 | 0.3435 | `S16_daily` | +2.58 | 0 |
| `TN` | Daily only (diag) | 78 | 78 | 0 | 0 | 0.2470 | `S16_daily` | +2.58 | — |
| `TN` | Weekly only (diag) | 70 | 63 | 0 | 0 | 0.5040 | `T01_weekly` | +2.01 | — |
| `ZB` | Joint (all) | 148 | 146 | 0 | 0 | 0.1950 | `R08_weekly` | +2.86 | 0 |
| `ZB` | Daily only (diag) | 78 | 78 | 0 | 0 | 0.5700 | `S13_daily` | +2.11 | — |
| `ZB` | Weekly only (diag) | 70 | 68 | 0 | 0 | 0.1085 | `R08_weekly` | +2.86 | — |
| `UB` | Joint (all) | 148 | 145 | 0 | 0 | 0.5040 | `R08_weekly` | +2.42 | 0 |
| `UB` | Daily only (diag) | 78 | 78 | 0 | 0 | 0.8645 | `T08_daily` | +1.71 | — |
| `UB` | Weekly only (diag) | 70 | 67 | 0 | 0 | 0.3290 | `R08_weekly` | +2.42 | — |

Key takeaways from the family test:
- **Zero rejections everywhere:** Not a single setting passes Romano-Wolf at 5% or BH FDR at 10% on any of the five contracts, either jointly or inside daily-only / weekly-only splits.
- **No daily edge at all on `ZN`:** Across all 78 daily `ZN` settings, the highest daily net NW `t` is only `+1.59` (`K06_daily`, 7 trades; daily-only SPA `p = 0.9370`).
- **Two-sided null check:** Across 145 tested `ZN` settings, 74 have positive gross mean and 71 negative; only 2 reach daily net NW `t >= 2.0` (`T13_weekly`, `R08_weekly`) and 0 fall below `-2.0` (consistent with random variation among correlated rules).
- **`TREND-1` duplicates:** `T03_daily` (`ZN t = +0.30`), `T07_daily` (`ZN t = -0.11`), and `T08_daily` (`ZN t = -0.19`) all have joint `rw_p = 1.000` on `ZN` and fail across all five contracts (`UB T08_daily` reaches `+1.71`, `rw_p = 0.977`). `TREND-1` decides on daily trend following.
- **Cross-contract leads:** Zero (`0` settings pass RW on two non-`ZN` contracts).

### 2. Gross Edge Map by Family and Horizon

Trade-weighted mean gross per trade (yield bp) across all settings in each `(family, horizon)` cell, with pooled trade counts in parentheses. Moving from intraday to daily/weekly horizons removes the intraday "tick wall" (`68/145` tested `ZN` settings exceed `3x` the desk round trip), making this a pure predictability test:

| Family | Horizon | `ZF` (bp / trades) | **`ZN` (bp / trades)** | `TN` (bp / trades) | `ZB` (bp / trades) | `UB` (bp / trades) |
|---|---|---:|---:|---:|---:|---:|
| `trend` | daily | +0.150 (2,744) | **+0.090 (2,669)** | -0.306 (937) | +0.093 (2,664) | -0.210 (2,693) |
| `trend` | weekly | +0.238 (586) | **+1.815 (555)** | +5.458 (189) | +2.080 (554) | +2.590 (535) |
| `oscillators` | daily | -0.013 (1,828) | **+0.305 (1,848)** | +0.684 (627) | +0.083 (1,813) | +0.150 (1,815) |
| `oscillators` | weekly | -0.203 (380) | **-0.178 (385)** | -0.901 (134) | -0.989 (383) | -0.962 (368) |
| `volatility` | daily | -0.347 (496) | **-0.010 (481)** | +0.127 (155) | -0.279 (439) | -0.144 (451) |
| `volatility` | weekly | -1.061 (94) | **+0.487 (100)** | +3.320 (36) | +0.626 (101) | -0.706 (106) |
| `levels` | daily | -0.061 (3,035) | **-0.115 (3,248)** | +0.202 (1,146) | -0.093 (3,444) | -0.182 (3,613) |
| `levels` | weekly | -1.277 (539) | **-0.641 (555)** | -0.945 (196) | -0.462 (525) | -0.377 (525) |
| `volume` | daily | -0.675 (922) | **-0.040 (903)** | -0.508 (336) | +0.141 (860) | +0.147 (876) |
| `volume` | weekly | -1.229 (163) | **-0.264 (186)** | +3.821 (54) | +2.807 (153) | +2.154 (168) |
| `candlesticks` | daily | +0.052 (165) | **+0.119 (162)** | -0.981 (52) | -0.398 (152) | -0.368 (167) |
| `candlesticks` | weekly | -1.670 (29) | **-0.405 (31)** | -2.470 (5) | -4.791 (32) | -3.954 (22) |
| `patterns` | daily | +0.306 (605) | **+0.042 (597)** | +0.578 (183) | -0.150 (506) | -0.342 (455) |
| `patterns` | weekly | -3.954 (132) | **-0.066 (100)** | +3.581 (24) | -1.477 (58) | -3.267 (49) |
| `multi_timeframe` | daily | -0.438 (250) | **+0.146 (225)** | +0.413 (61) | +0.685 (216) | +0.028 (219) |
| `multi_timeframe` | weekly | +1.642 (25) | **-1.723 (24)** | -7.559 (5) | +2.093 (26) | +0.646 (25) |

![TAD-1 Gross Edge Map](fig1_gross_map.png)

Descriptive pattern (exploratory only — not a family-test finding): across all five curves, weekly `trend` is the only cell consistently positive on every contract (`+0.24` to `+5.46` bp/trade, mostly driven by slow multi-week trend indicators such as Supertrend and TRIX catching a handful of large macro yield trends), whereas weekly `levels`, weekly `oscillators` (in aggregate), and weekly `candlesticks` are negative across all five contracts. At the daily horizon, every family clusters tightly around zero (`-0.12` to `+0.31` bp/trade on `ZN`).

### 3. Best Five `ZN` Settings (Ranked by Daily Net NW `t`, Lag 10)

| Rank | Setting | Family | Trades | Mean hold (sess.) | Gross / tr (bp) | Net / tr (bp) | Stress net / tr (bp) | Gross / RT | Daily net NW t | Stress NW t | USD / day (3k) | Sub-periods + | RW p (joint) | BH q | Val MDE (bp/d) | Passes L1 |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 1 | `T13_weekly` | `trend` | 9 | 52.67 | +28.729 | +28.638 | +28.342 | 528.7x | +2.61 | +2.59 | +361.0 | 3/3 | 0.360 | 0.649 | 0.157 | **No** (RW) |
| 2 | `R08_weekly` | `oscillators` | 172 | 5.85 | +1.838 | +1.779 | +1.591 | 33.8x | +2.04 | +1.83 | +428.6 | 2/3 | 0.822 | 0.872 | 0.205 | **No** (RW) |
| 3 | `U04_weekly` | `volume` | 22 | 36.45 | +9.301 | +9.209 | +8.918 | 171.2x | +1.64 | +1.59 | +283.8 | 3/3 | 0.981 | 0.872 | 0.178 | **No** (RW, t) |
| 4 | `K06_daily` | `candlesticks` | 7 | 3.00 | +4.486 | +4.431 | +4.257 | 82.5x | +1.59 | +1.54 | +43.4 | 3/3 | 0.989 | 0.872 | 0.028 | **No** (RW, t) |
| 5 | `R04_daily` | `oscillators` | 160 | 6.84 | +1.670 | +1.612 | +1.426 | 30.7x | +1.57 | +1.39 | +361.2 | 2/3 | 0.989 | 0.872 | 0.215 | **No** (RW, t) |

#### Sub-periods, Long/Short Breakdown, Concentration, and Replication for Top 5 `ZN`

| Setting | 2010-12 (bp/d, t) | 2013-15 (bp/d, t) | 2016-18 (bp/d, t) | Long (tr, net/tr, d-t) | Short (tr, net/tr, d-t) | Best-day share | LOYO NW t range | Ex-top-1% net/tr | Replication NW t (`ZF / TN / ZB / UB`) |
|---|---|---|---|---|---|---:|---|---:|---|
| `T13_weekly` | +0.179 (+1.63) | +0.081 (+1.27) | +0.110 (+1.66) | 5, +29.51, +2.09 | 4, +27.55, +1.58 | 7.6% | +2.12 to +2.81 | +22.54 bp | +2.31 / +1.63 / +1.17 / +1.09 |
| `R08_weekly` | +0.128 (+0.87) | +0.343 (+2.79) | -0.044 (-0.50) | 75, +1.38, +1.18 | 97, +2.09, +1.72 | 5.7% | +1.44 to +2.32 | +1.34 bp | +1.94 / +0.69 / +2.86 / +2.42 |
| `U04_weekly` | +0.135 (+1.17) | +0.026 (+0.37) | +0.129 (+1.17) | 16, +5.54, +0.89 | 6, +19.00, +1.55 | 12.0% | +1.03 to +1.92 | +5.48 bp | -0.10 / +1.15 / +0.83 / +1.53 |
| `K06_daily` | +0.007 (+0.92) | +0.013 (+1.03) | +0.022 (+1.01) | 4, +4.60, +1.11 | 3, +4.21, +1.19 | 43.6% | +1.15 to +1.69 | +2.50 bp | -0.12 / +1.58 / -0.55 / -0.56 |
| `R04_daily` | -0.086 (-0.49) | +0.304 (+3.03) | +0.114 (+0.95) | 76, +2.35, +1.75 | 84, +0.94, +0.62 | 6.8% | +0.93 to +2.10 | +1.14 bp | +0.06 / +1.36 / -0.50 / +0.40 |

![ZN Screen Distribution and Top 5 Replication](fig2_zn_screen.png)

Why even the top two `ZN` settings do not survive scrutiny:
- **`T13_weekly` (Supertrend 10, 3 on weekly bars):** only **9 trades** in 8.5 years (about one trade a year, each held ~10.5 weeks up to the 12-week cap; 9/9 wins). Even with a 100% hit rate on 9 trades, daily net mean (`+0.120` bp/day) sits below the 4-year validation MDE (`0.157` bp/day), and after adjusting for 148 settings `rw_p = 0.360` (`rw_p = 0.202` inside weekly-only).
- **`R08_weekly` (weekly Internal Bar Strength fade):** `172` trades, positive across the curve (`ZB t = +2.86`, `UB t = +2.42`, `ZN t = +2.04`, `ZF t = +1.94`, `TN t = +0.69` — exploratory cross-curve note only), but loses money in `2016-18` on `ZN` (`-0.044` bp/day, `t = -0.50`), falls below `t = 2.0` under `tick-v1` stress (`t = +1.83`), has validation MDE `0.205 > 0.143` bp/day, and fails Romano-Wolf on every contract (`ZN rw_p = 0.822`, `ZB rw_p = 0.195`).
- **`U04_weekly`, `K06_daily`, `R04_daily`:** all below `t = 2.0` (`+1.64`, `+1.59`, `+1.57`), with `rw_p >= 0.98`. `K06_daily` has only 7 trades (`43.6%` of total net P&L from one day) and is negative on `ZF`, `ZB`, and `UB`.

---

## (c) Data Problems and Hygiene Audit

| Root | Raw 1m rows | Dropped (`TN` pre-launch) | Marked sessions | Unmarked skipped | Span | Weekly / monthly bars | Rolls | C1 mark fallbacks | 15:00 fill fallbacks | Zero-trade settings |
|---|---:|---:|---:|---:|---|---:|---:|---:|---:|---|
| `ZF` | 2,971,142 | 0 | 2,142 | 61 | `2010-06-08..2018-12-31` | 448 / 103 | 34 | 0 | 1 | `K05_weekly`, `U02_weekly`, `U03_weekly` (3) |
| `ZN` | 3,383,363 | 0 | 2,142 | 61 | `2010-06-08..2018-12-31` | 448 / 103 | 34 | 0 | 0 | `K05_weekly`, `U02_weekly`, `U03_weekly` (3) |
| `TN` | 804,636 | 12,207 | 744 | 23 | `2016-01-12..2018-12-31` | 156 / 36 | 12 | 4 | 5 | `K02_w`, `K04_w`, `K05_w`, `K06_w`, `P03_w`, `U02_w`, `U03_w` (7) |
| `ZB` | 3,012,374 | 0 | 2,142 | 61 | `2010-06-08..2018-12-31` | 448 / 103 | 34 | 0 | 0 | `U02_weekly`, `U03_weekly` (2) |
| `UB` | 2,172,568 | 0 | 2,142 | 61 | `2010-06-08..2018-12-31` | 448 / 103 | 34 | 1 | 4 | `K06_weekly`, `U02_weekly`, `U03_weekly` (3) |

Specific data issues observed in `data/studies/l0b10` (all handled causally):
1. **`TN` older-contract rows and short history:** `12,207` rows before `2016-01-11` belong to an older contract and were dropped. The remaining Ultra 10-Year history starts `2016-01-12` (`744` sessions, `156` weeks, `36` months), covering only the `2016-18` sub-period. Long-warmup weekly rules therefore have tiny trade counts on `TN` (`V01_weekly`: 1 trade, `X02_weekly`: 2, `X01_weekly`: 3) and 7 weekly settings have 0 trades (`NaN` `t`).
2. **Unmarked sessions (`61` on `ZF`/`ZN`/`ZB`/`UB`, `23` on `TN`):** Scheduled CME early closes (Good Friday, Thanksgiving/Black Friday, Christmas Eve, July 4, Hurricane Sandy `2012-10-29`) plus a single phantom Sunday bar (`2018-08-05` 17:59 NY). PROCESS 2b C1 skips all of them cleanly and spans each holiday with one same-contract return.
3. **Sparse 14:59 / 15:00 bars on `TN`, `UB`, `ZF`:** Zero missing marks or fills on `ZN` and `ZB`; `TN` had 4 C1 mark fallbacks and 5 missing 15:00 fill bars (forward-filled causally from the 15:00 mark), `UB` had 1 mark fallback and 4 fill fallbacks, and `ZF` had 1 fill fallback.
4. **Structural zero-trade rules:** `U02_weekly` and `U03_weekly` (weekly volume `> 3x` trailing 20-week median) never fire on any contract because weekly Treasury futures volume never spikes `3x` above its 20-week median. Strict Nison gap candlesticks (`K05_weekly`, `K06_weekly`) also rarely or never fire on near-24-hour Globex futures.
5. **Roll integrity and duration proxy:** 100% of roll sessions (`34/34` on full-span roots, `12/12` on `TN`) had valid 15:00 marks and 15:00 fills on both contracts; `19-22` weeks (`10` on `TN`) had a mid-week roll. Constant duration proxies (`ustalpha.ta.engine.DURATION`) were used as specified in Card C; dynamic CTD duration drift across 2010-2018 is minor relative to the null statistical result.

---

## (d) Plain-Language Summary

We tested all 148 textbook daily and weekly technical-analysis rules—moving averages, channels, oscillators, volatility breakouts, pivot and round-number levels, weekly Market Profile value areas, volume indicators, candlestick patterns, Lo-Mamaysky-Wang chart shapes, and multi-timeframe filters—on nearly nine years of 10-year Treasury futures (`ZN`, 2010-2018) and four sister contracts (`ZF`, `TN`, `ZB`, `UB`), after moving to daily and weekly holding periods where trading costs are tiny compared with price moves. Removing the intraday transaction-cost barrier revealed that the underlying problem is not costs but predictability: roughly half the rules made money gross and half lost money, none of the 78 daily rules on `ZN` even reached a `t`-statistic of `2.0`, and the best two weekly rules (`T13_weekly` on just 9 trades and `R08_weekly` fading extreme weekly closes) look completely indistinguishable from chance once we account for testing 148 rules at once (Romano-Wolf `p = 0.36` and `0.82`, Hansen SPA `p = 0.36`, zero rejections on any of the five Treasury contracts). On this evidence, the standard technical-analysis catalogue has no reliable standalone edge in Treasury futures at daily or weekly horizons, so `TAD-1` stops here at L0 and any focused test of systematic daily trend following is left to `TREND-1`.
