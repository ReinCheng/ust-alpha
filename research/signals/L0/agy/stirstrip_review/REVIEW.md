# STIR Futures Strip Data-Quality Review

- **Target reviewed:** `data/features/v1/stir_strip` (49 `root=<GE|SR1|SR3|ZQ>/year=<YYYY>` partitions, 453,750 rows, built by commit `f027546`), `scripts/build_stir_strip.py`, `src/ustalpha/data/stir_strip.py`, `scripts/build_option_iv.py` (`MARKS_SQL`), and `research/data_reports/stir_strip.md`.
- **Reviewer:** Independent data-quality reviewer (Antigravity). Read-only inspection; no strategy returns computed; nothing under `research/signals/L0/codex/b13/` read; zero price levels or vendor rows reproduced.
- **Reproducibility:** `uv run --locked python research/signals/L0/agy/stirstrip_review/review.py` produces `results.json`; `uv run --locked pytest research/signals/L0/agy/stirstrip_review/test_review.py` runs synthetic known-answer tests plus read-only checks on the stored strip.

## Final Verdict

**Verdict: `must be rebuilt`** (before any `SR3`, stitched `GE -> SR3`, or post-2018 study relies on the strip or `ustalpha.data.stir_strip`).

**Scope note for Batch 13 (`2010-06-07..2018-12-31`, `GE` quarterly and `ZQ` position 4):** The stored settlement prices themselves have **zero** point-in-time leaks, **zero** duplicate keys, and **zero** bad price ticks on `GE` quarterly or `ZQ` positions 1–8 in 2010–2018. However, even inside the Batch 13 development window, the strip is **only usable with named guards**: (1) drop all-unmarked US holiday sessions (42 days in `GE` 2010–2018) before computing daily changes and do **not** call `three_month_stir_changes`, (2) handle the 5 premature 2017–2018 quarterly expiry shifts (`position != live_position`), (3) fix pack legs as of `t` rather than calling `daily_structure_changes` (which weights by `t+1`), (4) negate `rate_pct` changes to get long-futures IMM price P&L, and (5) do **not** filter on `settle_final` or `open_interest`/`cleared_volume` (which silently drops ~99.7% of Fridays).

---

## Check-by-Check Verdict Summary

| # | Check | Verdict | Headline Evidence |
|---|---|---|---|
| 1 | Positions (`position`, `live_position`, expiry bounds, duplicates, serials) | **FAIL** | 0 expired/duplicate rows; **but** `GE` `2023-04-14` conversion seam sorts `GE|2023-06` to `position=39`, 280 rows across 16 days have `position != live_position` (6 `GE` quarterly expiries, 10 `GE` serial expiries), and `SR1` `2019-09-27` has a month gap at `position=8`. |
| 2 | Expiry & re-formation (`+1` shift, no cross-contract return) | **FAIL** | Same-contract differencing by `contract_key` holds (0 post-expiry settles); **but** 2 irregular top-16 shifts (`GE` `2023-04-17` `+38`, `SR1` `2019-09-30` `-1`) and 6 premature `GE` quarterly front rolls on/before `prev_ltd`. `daily_structure_changes` diverges from Batch 13's `t`-fixed red pack on 46/54 `GE` and 31/33 `SR3` roll days (up to 3.50 bp). |
| 3 | Point-in-time (`settle_at`, `available_at`, 41-hour cutoff) | **PASS** *(with caveats)* | 0 receipts `>= available_at`, 0 `definition_at >= 17:00 CT`, 0 `settle_at < trade_date 00:00 UTC`, 0 flag bitmask errors, 0 consecutive `prev_max_settle_at >= cur_min_settle_at`. **Caveats:** 41h cutoff drops Friday `settle_final` (80/67,165 final) and Friday OI/volume (90/67,165) from 2016+; `prev_available_at` overlaps `cur_min_settle_at` on 2 Good Friday NFP half-days (`2021-04-02`, `2026-04-03`). |
| 4 | Prices, units, ticks, DV01, large moves, stale runs, calendar | **FAIL** | 0 out-of-range prices `(80, 101)`, 0 `rate_pct` mismatches, DV01 constants match CME nominal specs; **but** 17 non-SVB `>50 bp` moves (incl. a `306.0 bp` 1-day bad print & reversal on `GE` serial `2010-11-05`), 94 MDP-2 `ZQ` front-month tick lags, 20 off-tick non-LTD marks, 11 missing regular CME sessions, 17 unmarked non-holiday sessions (incl. `ZQ` month-end `2020-06-30` and 5 trailing 2026 days), and 51–95 unmarked US holidays per root. |
| 5 | `GE -> SR3` switch on `2022-08-01` | **FAIL** | Zero cross-root mixing inside any pack or daily change (`2022-08-02` blanked); 16/16 observable non-Friday sessions in `2022-07-05..2022-08-01` confirm `SR3 > GE` volume (4 Fridays unobservable in strip). **But** unmarked US holidays (`2022-06-20`, `2022-07-04`) broke the pre-existing volume run starting `2022-06-13`, delaying the switch by ~14 trading days; and `SR3` `position=1` is an accruing stub on 2,126/2,156 days (98.6%), shifting every stitched pack 1 quarter shorter than `GE` and CME listed `SR3` packs. |
| 6 | Packs, bundles, spreads, flies recomputation | **PASS** | Independent recomputation of `pack_whites`, `pack_reds`, `fly_1_2_3`, and `pack_fly_whites_reds_greens` from raw `settle_px` on 20 random marked dates per root (`default_rng(42)`) matches `strip_structures` and `daily_structure_changes` to `<= 1.42e-13 bp` (`GE`, `SR3`) and returns all-`NaN` as documented for monthly roots (`SR1`, `ZQ`). |
| 7 | Backtest biases (holidays, rolls, survivorship, calendar) | **FAIL** | `three_month_stir_changes` drops **95 marked post-holiday returns** (`65 GE`, `30 SR3`; **42** inside Batch 13 dev) to `NaN` because unmarked US holiday sessions overwrite `previous`. Trailing unmarked 2026 days (`2026-11-30..2026-12-04`) appear in `SR3`, `SR1`, `ZQ`. |

---

## Findings Ranked by Backtest Impact

### 1. [CRITICAL] `SR3` Pack Definitions Are Offset by One Quarter vs `GE` and CME Listed `SR3` Packs, Including a Decaying-DV01 Accruing Stub in `SR3` Whites
- **Code lines:** `src/ustalpha/data/stir_strip.py:78` (`packs = {"whites": 1, "reds": 5, "greens": 9, "blues": 13}` applied uniformly to `GE` and `SR3`), `scripts/build_stir_strip.py:145, 258` (`GE` pos 1–8 compared directly to `SR3` pos 1–8).
- **Evidence:**
  - `GE` is forward-looking (settles at start of 3M LIBOR period): `GE` quarterly `position = 1` has `reference_start > trade_date` on **3,282 / 3,282** marked sessions (`0` accruing days).
  - `SR3` is backward-looking compounded in arrears (settles at end of 3M SOFR period): `SR3` quarterly `position = 1` has `reference_start <= trade_date` on **2,126 / 2,156** marked sessions (**98.6%**; the only 30 forward days are the launch month `2018-05-07..2018-06-19` before the first contract entered accrual). Its effective mark-to-market DV01 decays linearly from USD 25/bp to USD 0/bp over the quarter.
  - On `2022-08-01`, **8 / 8** positions 1–8 mismatch in `reference_start` between `GE` and `SR3`: `GE` pos `k` covers the exact same reference quarter as `SR3` pos `k + 1` (e.g., `GE|2022-09` pos 1 and `SR3|2022-12` pos 2 both cover `2022-09-21..2022-12-21`).
  - Confirmed directly by CME's own Globex tape in `research/data_reports/stir_futures_spreads.md:934-951`: listed 4-leg `SR3` packs trade almost exclusively at **positions 2–5** (1,128,698 settlement-ranked prints vs 6,474 at pos 1), **6–9** (922,739 vs 11,168 at pos 5), **10–13** (637,470 vs 3,423 at pos 9), and **14–17** (499,357 vs 1,155 at pos 13).
- **Backtest impact:** Any `SR3` or stitched `GE -> SR3` pack/bundle/fly backtest using `strip_structures` or `three_month_stir_changes`: (a) jumps 1 quarter shorter on `2022-08-02`, (b) places an accruing stub with decaying DV01 inside `SR3` whites while sizing it at constant USD 25/bp, and (c) tests un-listed offset packs instead of CME's liquid listed packs.

### 2. [CRITICAL] Unmarked Holiday Sessions Cause `three_month_stir_changes` to Wipe Out 95 Post-Holiday Trading-Day Returns (~2.3% of All Returns)
- **Code lines:** `scripts/build_stir_strip.py:62-80` (`SESSIONS_SQL` admits any weekday with `volume > 0`, including US federal holidays with Globex overnight prints and zero CME settlements) and `src/ustalpha/data/stir_strip.py:201-212` (`previous, prev_source = current, source` unconditionally overwrites `previous` with the all-unmarked holiday frame).
- **Evidence:**
  - All-unmarked US holiday sessions present in the strip: **64** in `GE`, **51** in `SR3`, **55** in `SR1`, **95** in `ZQ`.
  - In `three_month_stir_changes(..., switch_date=date(2022, 8, 1))`, out of **4,148** marked stitched sessions, **97** return `NaN`: 1 first session (`2010-06-07`), 1 switch boundary (`2022-08-02`), and **95 post-holiday marked sessions** (`65 GE`, `30 SR3`; **42** inside Batch 13's `2010-06-07..2018-12-31` development window).
- **Backtest impact:** Violates `PROCESS.md` section 2b ("A session with no mark is skipped: the next return spans it within one contract"). Drops ~6–7 multi-day returns per year (every Tuesday after MLK, Presidents, Memorial, July 4, Labor, Juneteenth, and Friday after Thanksgiving), distorting trend EWMA signals, monthly momentum chaining, volatility scaling, and P&L.

### 3. [HIGH] `GE` Conversion-Seam Ordering Bug Demotes Front `GE|2023-06` to `position = 39` on `2023-04-14`
- **Code lines:** `scripts/build_stir_strip.py:95-98` (caps `last_trade_date` to `2023-04-14` for `contract_month >= 2023-09-01` inside `snapshots`) followed by `scripts/build_stir_strip.py:118-119` (`ORDER BY last_trade_date, contract_month, contract_key`).
- **Evidence:**
  - On `2023-04-13`, `GE|2023-06` (`last_trade_date = 2023-06-19`) is `position = 1` and `GE|2023-09..2032-12` are positions `2..39`.
  - On `2023-04-14`, capping the 38 converted contracts to `last_trade_date = 2023-04-14` causes them to sort **ahead** of `GE|2023-06` (`2023-06-19`). `GE|2023-06` plunges to `position = 39` (1 contract-month inversion, 1 primary month-gap row), then jumps `+38` back to `position = 1` on `2023-04-17`.
- **Backtest impact:** Produces a spurious premature roll on `2023-04-14` and a `+38` shift on `2023-04-17` for any `GE` strip study covering 2023 (unaffected in Batch 13's 2010–2018 window or post-`2022-08-01` stitched series). Fix: sort `live_order` by `contract_month` / original `expiry_month` rather than the capped `last_trade_date`.

### 4. [HIGH] Unmarked Expiring Front Contract Re-Ranks `position != live_position` One Day Early on 16 `GE` Expiry Days (5 Inside Batch 13 Dev)
- **Code lines:** `scripts/build_stir_strip.py:115-119` (`position = CASE WHEN settle_px IS NOT NULL THEN count(settle_px) OVER live_order END`).
- **Evidence:**
  - Across all 453,750 rows, **280 rows across 16 root-family-days** have `position != live_position`:
    - **6 `GE` quarterly expiry days** (240 rows): `2017-09-18`, `2017-12-18`, `2018-03-19`, `2018-06-18`, `2018-09-17` (5 consecutive quarterly expiries inside Batch 13's 2010–2018 dev window) plus `2022-09-19` (UK Queen's Funeral holiday; LIBOR fixed `2022-09-16`, stale alias kept `2022-09-19`).
    - **10 `GE` serial expiry days** (40 rows in 2017–2018).
  - On those 5 quarterly expiry days in 2017–2018, `live_position = 1` lacks a settlement on its `last_trade_date`, so `live_position = 2` takes `position = 1` **on** `prev_ltd` instead of the day **after** `prev_ltd` (unlike the other 48 `GE` quarterly rolls).
- **Backtest impact:** In Batch 13, red-pack (5–8) and green-pack (9–12) re-formation happens 1 session early on 5 quarters in 2017–2018 relative to the rest of 2010–2018.

### 5. [HIGH] Unmarked July 4th Holiday Broke the `GE -> SR3` Cleared-Volume Run, Delaying the `2022-08-01` Switch Date
- **Code lines:** `scripts/build_stir_strip.py:249-255` (`calendar` built from all strip `trade_date` values including unmarked holidays) and `scripts/build_stir_strip.py:211-216` (`wide.reindex(index=days)` + `ahead.rolling(20).sum().eq(20)`).
- **Evidence:**
  - Both `2022-06-20` (Juneteenth) and `2022-07-04` (Independence Day) exist in `stir_strip` with `0` marked settlements and `0` cleared-volume observations, breaking the consecutive-session counter in `find_crossover`.
  - In the preceding window `2022-06-13..2022-07-01`, `SR3` sum(1–8) exceeded `GE` sum(1–8) on **11 / 11** observable non-Friday sessions in the stored strip (the 3 Fridays `06-17`, `06-24`, `07-01` have null `cleared_volume` due to the 41h cutoff and cannot be verified without `norm_statistics`). If `SR3` also led on those 3 Fridays, the true 20-trading-day crossover completed on **`2022-07-12`** (14 trading days earlier than `2022-08-01`).
  - Also note `VOLUME_SQL` (`scripts/build_stir_strip.py:138`) takes `arg_min` (earliest volume message) rather than `arg_max` (latest revision, used in `MARKS_SQL`), and compares `GE` 1–8 against `SR3` 1–8 rather than matched reference quarters (`SR3` 2–9).
  - Inside `2022-07-05..2022-08-01`, all **16 / 16** observable non-Friday sessions confirm `SR3 > GE` volume (4 Fridays unobservable in the 41h snapshot).

### 6. [MEDIUM] `daily_structure_changes` Uses `t` (Current) Leg Weights, Diverging from Batch 13's `t-1`-Fixed Pack Rule on Roll Days
- **Code lines:** `src/ustalpha/data/stir_strip.py:141-164` (`_position_changes` indexes `today` by `position`, then looks up `today["contract_key"]` in `previous`).
- **Evidence:**
  - On quarterly roll days, `daily_structure_changes` computes the return of the **new** pack (`t`'s legs) from `t-1` to `t`, whereas `batch_2026-12-07_b13_stir.md:21-23` specifies "the four contracts fixed as of `t`" (held from `t` to `t+1`).
  - For red packs (positions 5–8), current-day vs prior-day weighting differs on **46 / 54** `GE` quarterly roll days (max difference **3.00 bp**) and **31 / 33** `SR3` roll days (max difference **3.50 bp**). (For whites, prior `position = 1` is absent on `53/54 GE` and `33/33 SR3` roll days, so whites must roll at `t-1` settlement.)
  - **Sign convention:** `strip_structures` and `daily_structure_changes` return **rate bp** (`100 - settle_px`, rising yield = positive), opposite in sign to Batch 13's IMM price changes (`+Δsettle_px = -Δrate_bp`).

### 7. [MEDIUM] 41-Hour Cutoff Drops ~99.7% of Friday `settle_final`, `open_interest`, and `cleared_volume` (Plus Good Friday Half-Day `available_at` Overlap)
- **Code lines:** `scripts/build_option_iv.py:29, 110, 152` (`PUBLICATION_HOURS = 41`) imported by `scripts/build_stir_strip.py:25, 76`.
- **Evidence:**
  - `Friday 00:00 UTC + 41h = Saturday 17:00 UTC`. Because CME publishes Friday final settlements and Friday cleared quantities on Sunday/Monday, from 2016 onward only **80 / 67,165** Friday marked rows (0.12%) have `settle_final = True` (0 in `SR1` and `SR3`), and only **90 / 67,165** (0.13%) have non-null `open_interest` and `cleared_volume`. Fridays keep preliminary `ACTUAL` marks (flag 2, ~21:30 UTC Friday). Because raw `norm_statistics` is outside this review workspace, preliminary-vs-final price drift on Fridays cannot be measured here.
  - On the two Good Friday NFP early-close sessions (`2021-04-02`, `2026-04-03`, settling ~15:00–15:10 UTC), Thursday's `available_at` (`17:00 UTC` Friday) is ~2 hours **after** Friday's settlement (**7** root-dates affected), even though Thursday's actual `settle_at` was ~16 hours earlier (`prev_max_settle_at >= cur_min_settle_at` is **0** across the entire archive).

### 8. [MEDIUM] Calendar Gaps, Unmarked Regular Days (`ZQ` Month-End `2020-06-30`), and 5 Trailing Unmarked 2026 Sessions
- **Code lines:** `scripts/build_stir_strip.py:62-75` (`SESSIONS_SQL` unions `norm_ohlcv_1m` with `norm_trades` through `2026-12-04`, past `norm_statistics` end `2026-11-27`).
- **Evidence:**
  - **Missing regular CME trading days (11 total across roots):**
    - `GE`: **6** days in 2014 (`2014-06-12`, `2014-06-13`, `2014-09-23`, `2014-09-24`, `2014-09-25`, `2014-12-31`).
    - `ZQ`: **1** day (`2014-10-03` vendor gap).
    - `SR3`: **1** day (`2018-05-21`, launch month zero 1m volume).
    - `SR1`: **3** days (`2018-06-06`, `2018-06-18`, `2018-10-08`, launch year).
  - **Regular trading days present but completely unmarked (`settle_px = NULL` for all contracts):**
    - `ZQ`: **`2020-02-27`** and **`2020-06-30`** (month-end and front expiry day — directly affects monthly `ZQ` rules like Batch 13 K2(d) in validation).
    - `SR3`, `SR1`, `ZQ`: **5** trailing sessions each (`2026-11-30..2026-12-04`) where tape exists but statistics were not normalized.

### 9. [LOW–MEDIUM] Bad Settlement Spike on `GE` Serial (`306 bp`), Back-Month Listing Jumps on `SR1`/`ZQ`, and MDP-2 `ZQ` Front Tick Lag
- **Code lines:** `scripts/build_option_iv.py:120-133` (`MARKS_SQL` retains rounded flag-4 and Day-1 listing marks), `scripts/build_stir_strip.py:99-103` (ASOF join of `min_price_increment`).
- **Evidence:**
  - **Day-over-day `> 50 bp` moves (105 rows total):**
    - **88 rows** are genuine SVB crisis moves on `2023-03-10` and `2023-03-13` (up to `105 bp`), including **100%** of `GE` quarterly (7 rows) and `SR3` quarterly (7 rows) `> 50 bp` moves.
    - **2 rows** on `GE` serial (`GE|2011-04`, pos 4): a **`-306.0 bp` bad print on `2010-11-05`** (flag 4 = rounded) immediately reversing **`+296.5 bp` on `2010-11-08`** (flag 0).
    - **9 rows** on back-month `SR1` (pos 13 on `2022-11-01`, `2022-12-01`, `2023-02-01`; pos 20–25 on `2025-05-05`, 55–97 bp): all occur on `obs_num = 2` (Day 2 after listing, snapping from off-curve Day-1 listing marks).
    - **6 rows** on back-month `ZQ` (pos 25–30 on `2022-06-22`, 65.5–86.5 bp, zero OI/vol).
  - **Tick sizes:** `GE`, `SR3`, `SR1` match CME specs (`0.0025` spot month / `SR3` front + entering-quarter, `0.0050` others; no 2023 outright tick-size change in `SR3`). **94** MDP-2 `ZQ` front-month rows (2010–2015, days 1–4 of month) lag at `0.0050` instead of `0.0025`, and **5** launch-week `SR3` pos-1 rows (`2018-05-07..11`) are `0.0050`. **20** non-LTD settlements sit 0.5 tick off `tick_px` (mostly month-end `pos = 2` transitioning to `0.0025`).
  - **Stale runs (`> 5` identical consecutive settlements on pos 1–8):** `GE` 40 runs (max 20 days, 1 in pos 5–8), `SR3` 45 runs (max 14 days, 9 in pos 5–8), `SR1` 137 runs (max 39 days, 42 in pos 5–8), `ZQ` 763 runs (max 54 days in 2017 pos 1–4, 223 in pos 5–8). Concentrated in ZLB eras (`2010–2015`, `2020–2021`) and pinned inter-FOMC front `ZQ` (economic, not vendor freezes).
  - **`SR1` `2019-09-27` listing gap:** `SR1|2020-04` is absent on `2019-09-27` while `SR1|2020-05..2020-09` occupy positions `8..12`, causing a `-1` backward shift on `2019-09-30` when `SR1|2020-04` enters.

---

## Required Fixes for Rebuild

1. **Drop or separate all-unmarked holiday and trailing sessions** before computing returns and volume crossovers: fix `three_month_stir_changes` (`src/ustalpha/data/stir_strip.py:212`) to carry `previous` forward across all-unmarked sessions (matching `PROCESS.md` 2b), and restrict `_crossovers` (`scripts/build_stir_strip.py:249-255`) to marked CME settlement dates (re-checking `2022-06-13..2022-07-12` on `norm_statistics`).
2. **Align `SR3` packs and `GE -> SR3` stitching by forward reference quarter** (not raw `position = 1` including the accruing `SR3` stub): expose CME-aligned `SR3` packs (`positions 2–5, 6–9, 10–13, 14–17`) or a `forward_position` column excluding `reference_start <= trade_date`, and document decaying DV01 for accruing `SR3`/`SR1`/`ZQ` front contracts.
3. **Fix `live_order` on `2023-04-14`** (`scripts/build_stir_strip.py:118-119`): order by original `expiry_month` / `contract_month` (not capped `last_trade_date`) so `GE|2023-06` remains `position = 1`.
4. **Decide policy on unmarked expiring front contracts** (`2017-09-18..2018-09-17`, `2022-09-19`): either preserve `live_position` without shifting `position` down, or document explicit expiry-day exclusion so rolls are uniform across all quarters.
5. **Add `prior_weights` option (or explicit convention doc)** to `daily_structure_changes` so strategies holding packs fixed as of `t` (like Batch 13) match their pre-registration on roll days, and cap `stir_sessions` at the last date covered by `norm_statistics` (`2026-11-27`) to eliminate the 5 trailing unmarked 2026 days.
