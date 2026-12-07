# Hostile Point-in-Time Review: Treasury Option Settlement Chain

**Reviewer:** Antigravity (2026-12-07)
**Target:** `scripts/build_option_chain.py`, `src/ustalpha/data/option_chain.py`, `src/ustalpha/data/option_chain_coverage.py`, `tests/data/test_option_chain.py`, plus imported modules (`scripts/build_option_iv.py`, `src/ustalpha/factors/option_iv.py`, `src/ustalpha/data/reference.py`, `src/ustalpha/data/frames.py`) and reports (`research/data_reports/option_chain.md`, `research/data_reports/zn_option_iv.md`).
**Built snapshot audited:** `data/features/v1/option_chain/root={ZN,ZF,ZB}/year=*/part.parquet` (`20,535,781` rows; `2010-06-07` through `2026-11-30`).
**Baseline tests:** `uv run --locked python -m pytest -q tests/data/test_option_chain.py` passed (`7 passed`). AST scan via `.agents/skills/quant-code-review/scripts/qcr.py` parsed 6 files with 0 scan errors.

---

## Executive Summary

The built chain satisfies strict `available_at` causality on every row (`0` of `20,535,781` rows have `settle_at`, `future_settle_at`, `open_interest_at`, or `cleared_volume_at` at or after `available_at`; `0` rows have `definition_at > valuation_at` or `listed_from > valuation_at`; `0` partial-day futures-join failures; `0` call/put delta sign inversions; `0` instances where both legs of an ATM straddle repeated unchanged across a futures move `>= 2/32`).

However, the chain has **three blockers** and **six material issues** that directly bias or break a daily delta-hedged short-straddle study (`VRP-1`) if used as built:

1. **Blocker 1:** Final-first ordering in `MARKS_SQL` lets overnight/morning `FINAL | THEORETICAL` (`stat_flags = 1`) messages overwrite real afternoon `PRELIM | ACTUAL` (`stat_flags = 2`) settlements (`4,285` rows, including `136 / 140` expiry-day intrinsic discrepancies up to `1.86` points).
2. **Blocker 2:** Partitioning definition lifetimes by `(option_root, instrument_id, raw_symbol)` fails to close old rows across the **2016-03-06 ZB strike-symbol rename** (`46,548` duplicate strike-days) and the **2017-06/08 Wednesday weekly re-listings** (`5,164` duplicate strike-days), leaving `51,712` ghost duplicate option-days (`103,424` rows) and severing position continuity for anyone keying by `(instrument_id, raw_symbol)`.
3. **Blocker 3:** Expiry-day OTM exchange settlements undergo a regime break from **100% cabinet (`1/64` point) in 2010–2015** (and mostly cabinet in 2017–2020) to **99.995% zero (`0.0`) in 2021–2026**, while `99.9%+` of expiry-day marks are preliminary and `3,982` are missing—making expiry-day `settle_px` unsuitable as a terminal short-straddle exit mark.

---

## Numbered Findings

### Finding 1 — [BLOCKER] Overnight/morning `FINAL | THEORETICAL` (`stat_flags = 1`) overwrites afternoon `PRELIM | ACTUAL` (`stat_flags = 2`) settlements

**Evidence**
- `scripts/build_option_iv.py:113-115, 123-126` (`MARKS_SQL`, imported by `scripts/build_option_chain.py:153`):
  - Lower timestamp bound is `ts_recv >= ref_date::TIMESTAMPTZ_NS` (`00:00 UTC` = 18:00 CST / 19:00 CDT the **evening before** settlement).
  - Deduplication ranks `(stat_flags & FINAL) DESC, ts_recv DESC, sequence DESC, stat_flags DESC, price DESC`, without checking `ACTUAL` (`bit 1`) or whether `ts_recv` occurred after the session's settlement window.
- **Empirical impact in `data/features/v1/option_chain/`:**
  - `3,595` rows have `settle_flags = 1` (`FINAL=1, ACTUAL=0`) received **12–20 hours before `valuation_at`** (between `00:00 UTC` and `08:00 UTC`, all with `has_prev = 0`—newly listed overnight/opening theoretical reference marks), plus `~424` rows `3–12h` before `valuation_at` and `266` rows `0–3h` before `valuation_at`.
  - Because Fridays and expiry days only receive `PRELIM | ACTUAL` (`stat_flags = 2`) before the 41-hour cutoff, the stale `00:00 UTC` theoretical mark beats the real 14:00 CT afternoon settlement.
  - This causes **136 of the 140** expiry-day rows whose `settle_px` deviates from intrinsic value by `> 1/64` point (`131` from 12–20h before valuation + `5` from 3–12h before valuation, with discrepancies up to `1.86` points on volatile sessions such as `2011-08-05`, `2016-12-02`, `2018-02-02`, `2020-02-26`). It also corrupts `88` near-ATM (`<= 2` pts) non-expiry rows and blanks their `iv_ann` / `futures_delta` (`iv_status = "theoretical"`).
  - Reproduced synthetically via `year_chain()` on a Friday expiry with a `00:15Z` `flags=FINAL` mark (`1.25`) and a `20:00Z` `flags=ACTUAL` mark (`0.0`): `year_chain()` selected `1.25` (`00:15Z`, `settle_theoretical = True`).
- Note: `DAILY_STATS_SQL` (`src/ustalpha/data/reference.py:106-113`) and `FUTURES_SQL` (`scripts/build_option_iv.py:85`) share the same `FINAL`-over-`ACTUAL` priority, though `0` futures rows in the built chain had `future_settle_at` 12–20h before `valuation_at` (`future_settle_at < valuation_at` occurred only on the two Good Friday NFP 10:15 CT early closes, `2021-04-02` and `2026-04-03`).

**Fix & Test**
- In `MARKS_SQL`, for `ref_date >= DATE '2015-11-20'`, rank actual marks ahead of theoretical marks (or require `ts_recv >= ref_date::TIMESTAMPTZ_NS + INTERVAL 14 HOUR` for `FINAL | THEORETICAL` unless no post-close `ACTUAL` mark exists): e.g., `ORDER BY CASE WHEN ref_date >= DATE '2015-11-20' THEN (stat_flags & ACTUAL) <> 0 ELSE true END DESC, (stat_flags & FINAL) DESC, ts_recv DESC, sequence DESC, stat_flags DESC, price DESC`.
- Add a regression test in `tests/data/test_option_chain.py` posting a `00:15Z` `flags=FINAL` theoretical mark and a `20:00Z` `flags=ACTUAL` mark on the same Friday/expiry day and asserting the `20:00Z` actual mark wins.

---

### Finding 2 — [BLOCKER] Mid-life `raw_symbol` rename (2016-03-06) and duplicate-symbol re-listing (2017-06/08) create 51,712 ghost duplicate option-days and sever position tracking

**Evidence**
- `src/ustalpha/factors/option_iv.py:33, 88-90` (`map_option_definitions`):
  - `INSTRUMENT_KEY = ["option_root", "instrument_id", "raw_symbol"]`
  - `out["definition_until"] = out.groupby(INSTRUMENT_KEY, sort=False)["definition_at"].shift(-1)`
- `scripts/build_option_chain.py:77-80` (`CHAIN_SQL`): deduplicates only per `(trade_date, option_root, instrument_id, raw_symbol)` rather than per contract terms.
- **Empirical impact in `data/features/v1/option_chain/`:**
  1. **2016-03-06 ZB strike-formatting rename (`46,548` duplicate strike-days = `93,096` rows, `2016-03-07` through `2016-08-26`):** CME renamed live ZB options from 3-digit to 4-digit strike suffixes (e.g., `OZBJ6 C0121` -> `OZBJ6 C1210`) while keeping the **identical `instrument_id`** (`133616`). Because `raw_symbol` is in `INSTRUMENT_KEY` and no `D` record closed the old symbol, both symbols coexist on every day across 6 series (`ZB2H6`, `OZBJ6`, `OZBK6`, `OZBM6`, `OZBN6`, `OZBU6`), with the old symbol emitting ghost rows (`settle_px = NULL`) until expiry.
     - Reproduced synthetically in `year_chain()` (`OZBJ6 C0121` -> `OZBJ6 C1210`, `instrument_id = 133616`): `2016-03-07` emitted two rows for `instrument_id = 133616`, one with `settle_px = NaN` and one with `2.5`.
     - Directly breaks `option_chain_coverage.py:100-101` (which locks `(instrument_id, raw_symbol)` at entry): `ZB2H6` (`2016 friday 5-45`: `25/26`) and `OZBJ6` (`2016 serial_monthly 5-45`: `7/8`) are reported incomplete solely because their symbols changed on `2016-03-07`.
  2. **2017-06/08 Wednesday weekly re-listings (`5,164` duplicate strike-days = `10,328` rows):**
     - On `2017-05-21`, CME published draft definitions for the inaugural Wednesday weeklies (`WB2M7`, `WF2M7`, `WY2M7`, exp `2017-06-14`) mapped to the **June futures** (`ZBM7`, `ZFM7`, `ZNM7`), then on `2017-06-04` issued new `instrument_id`s with the **exact same `raw_symbol`** mapped to the **September futures** (`ZBU7`, `ZFU7`, `ZNU7`) without deleting the May 21 IDs (`48` duplicate strike-days on `2017-06-05..06-14`, plus unpriced ghost rows from `2017-05-22..06-02`).
     - The same duplicate-ID pattern recurred for `WB3Q7` (`1,916` strike-days) and `WY3Q7` (`3,200` strike-days) on `2017-08-07..08-16`.
  - Any study joining daily marks by `(option_root, series, strike_px, side)` hits a 2-to-1 fan-out on `51,712` strike-days; any study locking `(instrument_id, raw_symbol)` at entry drops all marks after `2016-03-06` on open ZB positions.

**Fix & Test**
- Close prior versions when either `(option_root, instrument_id)` changes `raw_symbol` OR when a new `instrument_id` supersedes the same `(option_root, series, expiry_date, strike_px, side)` (matching `CHAINS_SQL` in `scripts/build_option_iv.py:162-166`, or emitting an explicit `is_active_contract` flag after deduplicating by `(trade_date, option_root, series, expiry_date, strike_px, side)` preferring latest `listed_from`, `definition_at`, `instrument_id`).
- Add a synthetic test for both a mid-life `raw_symbol` rename (same `instrument_id`) and a same-`raw_symbol` `instrument_id` replacement, verifying a single active row per `(trade_date, option_root, series, strike_px, side)` and continuous mark tracking across the rename.

---

### Finding 3 — [BLOCKER] Expiry-day OTM cabinet settlement regime change (`1/64` vs `0.0`), universal preliminary flags, and missing terminal marks bias short-straddle exit P&L

**Evidence**
- `scripts/build_option_chain.py:72` retains expiry-day rows (`c.trade_date <= d.expiry_date`) and `src/ustalpha/data/option_chain.py:27-28, 36` preserves raw `settle_px` with `iv_status = "outside_iv_window"` and `futures_delta = NaN`.
- **Empirical audit of `calendar_dte = 0` (`634,992` rows) in `data/features/v1/option_chain/`:**
  1. **Regime break in OTM expiry settlements:**
     - **2010–2015:** `46,897` of `46,897` (**100.00%**) OTM expiring options settle at the `1/64` cabinet price (`0.015625` pts = `$15.625`/contract); **`0`** settle at `0.0`.
     - **2016–2020:** regime fluctuates sharply (`2016`: `13,230` zero vs `1,503` cab; `2017`: `6,253` vs `20,051`; `2018`: `15` vs `34,804`; `2019`: `10` vs `24,949`; `2020`: `17,291` vs `7,692`).
     - **2021–2026:** `142,958` of `142,965` (**99.995%**) OTM expiring options settle at **`0.0`**; only `7` settle at `1/64`.
     - Marking a held-to-expiry short straddle at expiry-day `settle_px` artificially charges **`$15.625` per OTM leg** (`$31.25` when `F = K`) in 2010–2015 and 2017–2020 (development), disappearing in 2021–2026 (validation/holdout). An expired OTM option settles at zero economic liability.
  2. **Expiry-day marks are 99.9%+ preliminary even on non-Fridays:** Post-2015-11-20, `99.93%` (`244,186 / 244,352`) of Wednesday weekly expiry marks, `99.75%` (`4,000 / 4,010`) of Tuesday-shifted Wednesday expiries, `100%` (`6,914 / 6,914`) of Thursday-shifted expiries, and `99.98%` (`284,843 / 284,906`) of Friday expiries are `settle_final = False` (CME does not publish overnight final settlements for already-expired contracts).
  3. **Missing and off-intrinsic terminal marks:** `3,982` expiry-day rows have `NULL settle_px` (`2,562` Friday, `320` quarterly, `450` serial, `650` Wednesday), and `140` deviate from intrinsic by `> 1/64` (`136` from Finding 1; `2` ITM quarterly options settle at `0`). Meanwhile `0` expiry-day rows in `calendar_dte = 0` have `NULL future_settle_px`.

**Fix & Test**
- Do **not** mark held-to-expiry options at expiry-day `settle_px`. Compute terminal expiry payoff from the underlying's expiry-day futures settlement: `max(future_settle_px - strike_px, 0)` (call) and `max(strike_px - future_settle_px, 0)` (put), or exit one session before expiry (`calendar_dte = 1`).
- Document this explicitly in `src/ustalpha/data/option_chain.py` and `research/data_reports/option_chain.md`, and add a synthetic test verifying terminal intrinsic payoff matches `max(±(F - K), 0)` independent of cabinet `1/64` settlements.

---

### Finding 4 — [MATERIAL] `PUBLICATION_HOURS = 41` (Saturday 17:00 UTC) systematically strips Friday final settlements, Friday open interest, Friday volume, and pre-2015 Friday ZF/weekly marks

**Evidence**
- `scripts/build_option_iv.py:29, 60, 115, 145, 217` hardcodes `available_at = trade_date + 41 hours` (`17:00 UTC` next calendar day).
- **Empirical impact in `data/features/v1/option_chain/`:**
  - **Post-2015-11-20 Fridays (`dow = 5`, `2,988,732` rows):**
    - `99.95%` of option settlements and `99.79%` of futures settlements are **preliminary** (vs `0.37%–0.60%` on Mon/Tue/Thu), because CME publishes Friday official finals on Sunday evening (`> Saturday 17:00 UTC`).
    - **`99.94%` of Friday rows have `NULL open_interest` and `NULL cleared_volume`** (vs `23.9%–26.8%` present on Mon–Thu). Across 11 years post-2015-11-20, **only one single Friday** (`2018-11-23`, day after Thanksgiving, `1,686` rows at `14:18 UTC`) has non-null OI/volume; pre-2015-11-20, **0.00%** (`0 / 1,102,272`) of Friday rows have OI/volume.
  - **Pre-2015-11-20 Fridays (`dow = 5`):** `24.53%` of all Friday rows have `NULL settle_px` (vs `0.78%–1.38%` on Mon–Thu). For `calendar_dte` 1–45 ATM strikes (`<= 1 pt`), `24.7%` of 2012 Friday weekly marks (`564 / 2,288`), `8.0%` in 2011, and `7.8%` in 2013 are missing—producing the 2012 `ZF friday` `29.6%` completeness in `option_chain.md:467`—because pre-MDP3 Friday settlements often arrived on Sunday.
- This is a causal design trade-off, not a look-ahead leak, but Saturday 17:00 UTC is a non-trading day when no Treasury market is open; cutting off before Sunday evening's Globex open throws away final Friday settlements and Friday OI/volume that **are** causally available before Monday's 14:00 CT valuation.

**Fix & Test**
- Either (a) set `available_at` to `next_business_day 17:00 UTC` (Monday `17:00 UTC` for Friday `trade_date`, or `Sunday 23:00 UTC` / `Monday 13:00 UTC` before Monday's US session) so Friday rows receive official Sunday finals and Monday-morning OI/volume while remaining strictly prior to Monday's 14:00 CT valuation, OR (b) keep `+41h` and explicitly document in VRP-1 that Friday OI/volume cannot be used as entry liquidity filters and Friday marks are preliminary (with sensitivity on Monday final reconciliation).
- Add a test covering a Friday trade date whose final settlement arrives Sunday `22:00Z` and OI arrives Monday `11:00Z`, asserting causal availability before Monday `19:00Z` (`14:00 CT`).

---

### Finding 5 — [MATERIAL] Conflation of `stat_flags = 4` (Rounded/Preliminary) with `stat_flags = 1` (Theoretical) in 2015-11..2017-05 blanks IV/delta on Fridays and distorts `option_chain.md`

**Evidence**
- `src/ustalpha/data/option_chain.py:32-35, 49` sets `settle_theoretical = (~actual).where(flag_known & ~legacy)` for `trade_date >= 2015-11-20`, where `ACTUAL = 2` (`src/ustalpha/data/reference.py:41`).
- `src/ustalpha/factors/option_iv.py:247, 254, 281` excludes every post-2015-11-20 row with `(settle_flags & 2) == 0` as `mark_status = "theoretical"`, producing `iv_ann = NaN` and `futures_delta = NaN`.
- **Empirical audit of `settle_flags` post-2015-11-20:**
  - `settle_flags = 1` (`0b001`, Final without Actual, `135,013` rows): Mon–Thu theoretical marks concentrated in `2015-11-23` through `2016-12` (`~26k` in late 2015, `~105k` in 2016, dropping to `672` in 2017) plus the overnight opening marks in Finding 1.
  - `settle_flags = 4` (`0b100`, CME `Rounded` bit, `FINAL = 0, ACTUAL = 0`, **`98,056` rows** from `2015-11-20` through `2017-05-19`): occurs **exclusively on Fridays (`95,414` rows) and pre-holiday Thursdays (`2,642` rows)**—including **100%** of Friday marks in `2015-11..2016-01`, **36 expiry days (`28,472` rows) + 15 non-expiry Fridays (`22,690` rows) in `2016-02..2016-12`**, and **15 expiry days (`12,498` rows) + 6 non-expiry Fridays (`5,750` rows) in `2017-01..2017-05-19`** (zero occurrences after `2017-05-19`).
- **Consequences:**
  1. On `21` non-expiry Fridays in `2016-02..2017-05` and every Friday in `2015-11-20..2016-01-31`, `iv_ann` and `futures_delta` are set to `NaN` on usable exchange settlements.
  2. `research/data_reports/option_chain.md:24-25` inaccurately states *"in 2016 about a quarter of at-the-money settlements carry the theoretical flag every month, then almost none from 2017."* In fact, `settle_flags = 4` persists through **`2017-05-19`** (`18,248` rows in Jan–May 2017, driving the 2017 `No flagged theory` drops in `option_chain.md` itself!).

**Fix & Test**
- Separate bit 2 (`ROUNDED = 4`) from `settle_theoretical` (or store explicit `settle_rounded = (bits & 4) != 0` and treat `settle_flags = 4` as a legacy preliminary/rounded settlement through `2017-05-19` rather than dropping its IV/delta).
- Add a unit test in `tests/data/test_option_chain.py` distinguishing `settle_flags = 1` (`FINAL` theoretical) from `settle_flags = 4` (rounded preliminary) and verifying that IV/delta handling matches the documented contract.

---

### Finding 6 — [MATERIAL] Fixed 14:00 CT `valuation_at` + heterogeneous vendor `expiry_at` drops IV and delta on `calendar_dte = 1` before early-close expiries (`5,524` rows)

**Evidence**
- `scripts/build_option_iv.py:30, 214` sets `valuation_at` to `14:00 America/Chicago` on every session.
- `scripts/build_option_chain.py:70` defines `time_to_expiry_days = epoch(d.expiry_at - c.valuation_at) / 86400.0`.
- `src/ustalpha/data/option_chain.py:36` restricts Black-76 IV and delta to `time_to_expiry_days.between(1, 120)`.
- **Empirical audit of `expiry_at` (Chicago local time) in `data/features/v1/option_chain/`:**
  - `quarterly`, `friday`, and regular `serial_monthly` options carry `expiry_at = 16:00 CT` (`2` hours *after* the 14:00 CT settlement clock), giving `time_to_expiry_days = 1.0833` on `calendar_dte = 1` and `+0.0833` on expiry day.
  - Regular `wednesday` weeklies carry `expiry_at = 14:00 CT` (`1.0000` on `dte = 1`, `0.0` on `dte = 0`).
  - **30 early-close expiries** (`6` serial monthly on `2015-12-24` and `2016-03-24` at `12:00/12:15 CT`, plus `24` Wednesday weeklies from `2018-07-03` to `2025-12-24` at `12:00 CT`) have `time_to_expiry_days = 0.9167 < 1.0` on `calendar_dte = 1`.
  - Consequently, **`5,524` rows on `calendar_dte = 1`** (`1,368` serial monthly + `4,156` Wednesday weekly, including **`392` ATM rows within 1 pt**) fail `between(1, 120)` and receive `iv_status = "outside_iv_window"`, `iv_ann = NaN`, and `futures_delta = NaN` on the final pre-expiry re-hedge day. Reproduced synthetically in `year_chain()` (`2024-07-02` ahead of `2024-07-03 12:00 CDT` expiry: `calendar_dte = 1`, `tte = 0.9167`, `iv_ann = nan`, `futures_delta = nan`).
  - In addition, `26,004` expiry-day rows on early closes (`12:00–12:49 CT`) and `10,618` rows on Good Friday NFP shortened sessions (`2021-04-02`, `2026-04-03`, settling ~`10:15–10:45 CT`) settle 2–4 hours *before* the fixed `14:00 CT` `valuation_at`.

**Fix & Test**
- Lower the IV/delta minimum bound from `time_to_expiry_days >= 1.0` to `calendar_dte >= 1` (with `time_to_expiry_days > 0`, e.g., `>= 0.5` days) so `calendar_dte = 1` ahead of a 12:00 CT early-close expiry always computes IV and delta.
- Add a test in `tests/data/test_option_chain.py` for `calendar_dte = 1` with a `12:00 CT` `expiry_at` asserting finite `iv_ann` and `futures_delta`.

---

### Finding 7 — [MATERIAL] `futures_delta` becomes `NaN` on `"boundary"` (`iv_ann = 0`) and `"out_of_bounds"` marks, creating delta-hedge holes on large moves

**Evidence**
- `src/ustalpha/data/option_chain.py:41` computes `futures_delta` only on `fitted["iv_ann"].gt(0)`.
- `src/ustalpha/factors/option_iv.py:215, 281-283` assigns `iv_ann = 0.0` (`mark_status = "boundary"`) when `settle_px` equals the discounted lower bound (including `0.0` for OTM options), and `iv_ann = NaN` (`mark_status = "out_of_bounds"`) when `settle_px` falls below the European lower bound (which can happen for ITM options due to tick rounding or when actual interest rates exceed `FLAT_DISCOUNT_RATE = 0.03`).
- **Empirical counts in `data/features/v1/option_chain/`:**
  - `boundary`: `367,410` rows total (`308,143` in `calendar_dte` 1–45; **`268` ATM rows within 1 pt**, all `settle_px = 0` OTM options in `2016-03..2017-05`).
  - `out_of_bounds`: `2,311` rows total (`1,879` in `calendar_dte` 1–45; **`6` ITM ATM-band rows** on `2012-10-04` and `2020-06-25`).
- During a large market move in a short-straddle hold, the far-OTM leg settling at `0.0` has true delta `≈ 0` and the deep-ITM leg settling at intrinsic has true delta `≈ ±1`, yet the chain outputs `futures_delta = NaN` for both. A backtest that drops or skips re-hedging on `NaN` delta breaks its hedge precisely during tail moves.

**Fix & Test**
- Keep `iv_ann` as `0.0`/`NaN` for transparency, and either (a) populate intrinsic limit delta (`0.0` for OTM, `+1.0` / `-1.0` for ITM) when `iv_status == "boundary"` (or document a mandatory VRP-1 fallback: compute delta from the paired same-strike leg's IV or intrinsic limit `0`/`±1` when `iv_status in ("boundary", "out_of_bounds", "theoretical")`).
- Add a unit test checking `futures_delta` fallback behavior for a zero-settled OTM option and an intrinsic-settled deep-ITM option.

---

### Finding 8 — [MATERIAL] Coverage report (`option_chain_coverage.py` and `option_chain.md`) contains seven structural distortions that make its tables unsafe to read literally for study design

**Evidence**
1. **Zeroed-out 2016 (and halved 2017) `No flagged theory` and `With daily delta` counts** (`src/ustalpha/data/option_chain_coverage.py:93-95, 108, 154`): `non_theoretical` evaluates `settle_theoretical` on `expiry_date` too (where `settle_flags = 4` occurred on 100% of 2016 expiries and 15/16 of Jan–May 2017 expiries), and `with_delta` requires `p.non_theoretical AND p.pre_expiry_delta`. Thus `option_chain.md` reports `With daily delta = 0` across all 2016 series even when pre-expiry daily deltas were present.
2. **Friday 41h cutoff makes `5-14` DTE and weekly OI look unreported** (`src/ustalpha/data/option_chain_coverage.py:51, 142-146`): for Friday-expiring standard monthlies and weeklies, `min(trade_date)` in `calendar_dte BETWEEN 5 AND 14` lands on **Friday (`dte = 14`)**, where Finding 4 strips `99.94%` of OI and volume. Consequently `option_chain.md` reports `OI n = 0` for almost every year of `5-14` standard monthlies, and `option_chain.md:31` misattributes missing weekly OI to being *"often not reported"* rather than the Friday cutoff.
3. **`complete` ignores post-entry missing futures, preliminary flags, and expiry-day anomalies** (`src/ustalpha/data/option_chain_coverage.py:92, 107`): `marked_legs` checks only `HAS_MARK` (`settle_px`), never verifying `future_settle_px IS NOT NULL` after entry (e.g., `2020-02-27` had `712` option marks and `0` futures marks) or `settle_final`.
4. **Cross-root calendar and missing-future entry leak** (`src/ustalpha/data/option_chain_coverage.py:12-21, 46, 72`): `coverage_sessions` pools `future_marks` and `last_bars` across ZN/ZF/ZB instead of per root, and `ENTRIES_SQL` does not require `q.future_settle_px IS NOT NULL` on `entry_date`, so an expiry whose `entry_date` falls on a futures-missing day (`2020-02-27`) is counted in `Eligible` yet dropped from `ATM_LEGS_SQL` (automatically failing `Complete`).
5. **Mid-life `expiry_date` shifts (`1,236` instruments) and 2016-03-06 renames split real expiries** (`src/ustalpha/data/option_chain_coverage.py:9, 100-101`): including `expiry_date` in `EXPIRY_KEY` and joining `PATHS_SQL` on `(expiry_date, underlying, underlying_id, instrument_id, raw_symbol)` splits:
   - `OZNU1` (`2011-09-21` -> `2011-08-26`), creating a **phantom 5th 2011 ZN quarterly expiry** (`option_chain.md:200, 981`);
   - `WY1Z8`/`WF1Z8`/`WB1Z8` (`2018-12-05` -> `2018-12-04`, Bush National Day of Mourning, `772` instruments);
   - `ZN1J6`/`ZF1J6`/`ZB1J6` (`2026-04-02` -> `2026-04-03`, Good Friday NFP, `462` instruments);
   - `ZB2H6` and `OZBJ6` across the `2016-03-06` symbol rename (Finding 2).
6. **`ANNUAL_SQL` buckets by `year(expiry_date)` instead of `year(trade_date)`** (`src/ustalpha/data/option_chain_coverage.py:115`), leaking pre-2015-11-20 `Unknown publication` rows into `2016` (`33,388` ZN quarterly rows) and `2016` theoretical marks into `2017` (`16,439` ZN quarterly rows).
7. **Factual inaccuracies / omissions in `research/data_reports/option_chain.md`:**
   - **Line 22:** claims `2014-05-26, 07-04, 09-01, 11-27` were *"Holidays with a futures mark but no option settlement"* that counted as gaps. In the built chain, all four dates have **`0` futures marks** (`future_settle_px IS NULL` for 100% of rows) and are already counted as the `4` `Shortened without settlements` dates in `option_chain.md:889` (`expects_settlement = False`).
   - **Lines 18–19:** the 7 2014 blackout sessions are root-asymmetric (`03-11`: ZB 0, ZF/ZN 2 each; `03-12`: ZB 2, ZF/ZN 0; `06-12`: all 0; `06-13`: ZB 2, ZF/ZN 0; `09-23..25`: ZF 0, ZB 2, ZN 4—effectively archive-wide blackouts with 0–4 stray marks, not strictly zero everywhere).
   - **Line 41:** states the window ends `2026-11-27`, but the Parquet files also contain **`2026-11-30`** (`4,794` rows, `2,812` partial option marks, **`0` futures marks**).
   - **Executive summary (lines 29–32):** omits that `ZN3`/`ZN5`, `ZF3`/`ZF5`, `ZB3`/`ZB5` have **zero** definitions in the archive, leaving `11–15` Fridays per year with neither weekly nor standard expiry (`option_chain.md:905-954`).

**Fix & Test**
- In `option_chain_coverage.py`: key expiries by `(root, family, option_root, series)` (not `expiry_date`); compute `coverage_sessions` per `root`; require `future_settle_px IS NOT NULL` in `PATHS_SQL` (`complete`); restrict `non_theoretical` in `with_delta` to pre-expiry days; group `ANNUAL_SQL` by `year(trade_date)`; and report Friday-entry OI separately from Tue–Thu entries. Exclude trailing archive-cutoff partial sessions (`2026-11-30`) or flag them explicitly.

---

### Finding 9 — [MATERIAL] Schema dtype traps: `expiry_date` written as `TIMESTAMPTZ` (breaks `trade_date == expiry_date`), mixed timestamp resolutions (`us` vs `ns`), and no `stale` / `unchanged_from_prev` column

**Evidence**
- `src/ustalpha/data/frames.py:11, 19-22`: `DATE_COLUMNS = ("session_date", "trade_date", "settle_date", "open_interest_date")` omits `"expiry_date"`. When `scripts/build_option_chain.py:162` calls `utc_frame(con.execute(CHAIN_SQL).df())`, `trade_date` becomes `datetime.date` (`DATE` in Parquet) while `expiry_date` is localized to `datetime64[us, UTC]` (`TIMESTAMP WITH TIME ZONE` in Parquet).
  - Verified on built Parquet (`DESCRIBE`) and synthetically on `year_chain()`: `(chain["trade_date"] == chain["expiry_date"])` silently evaluates to **`False` on every row**, including `calendar_dte == 0`! (`option_chain_coverage.py:252` had to add a manual `CAST(expiry_date AS DATE)` workaround.)
- Built Parquet mixes microsecond `TIMESTAMP WITH TIME ZONE` (`valuation_at`, `available_at`, `future_settle_at`, `expiry_date`) with nanosecond `TIMESTAMPTZ_NS` (`expiry_at`, `definition_at`, `listed_from`, `settle_at`, `open_interest_at`, `cleared_volume_at`). Subtracting across these two types in DuckDB raises `BinderException` without explicit casts.
- `src/ustalpha/data/option_chain.py:38` passes `.assign(unchanged_from_prev=False)` into `_fit_settlements`, omitting the `unchanged_from_prev` / `stale` diagnostic that `scripts/build_option_iv.py:171-173` computes. (Empirical check confirmed `0 / 295,206` ATM straddle-days had *both* legs unchanged when the future moved `>= 2/32`, and single-leg unchanged rates were `~0.2–0.6%`/yr, consistent with vol moves offsetting delta+theta, not wholesale carried-forward days; however, retaining `unchanged_from_prev` is still valuable for auditing thin weeklies.)

**Fix & Test**
- Add `"expiry_date"` to `DATE_COLUMNS` in `src/ustalpha/data/frames.py:11` and normalize all UTC timestamp columns in `CHAIN_SQL` to one precision (`TIMESTAMPTZ_NS` or `TIMESTAMPTZ`).
- Add a test asserting `chain["trade_date"].dtype == chain["expiry_date"].dtype` and `(chain.loc[chain["calendar_dte"] == 0, "trade_date"] == chain.loc[chain["calendar_dte"] == 0, "expiry_date"]).all()`.

---

### Finding 10 — [MINOR] Undiscounted `futures_delta` with constant 3% discount rate and European Black-76 approximation for American equity-style options

**Evidence**
- `src/ustalpha/factors/option_iv.py:17` fixes `FLAT_DISCOUNT_RATE = 0.03` across 0%-rate (2010–15, 2020–21) and 5%-rate (2023–24) regimes and uses European Black-76 (`black76_implied_volatility`) for American-style, upfront-premium (equity-style) CME Treasury futures options.
- `src/ustalpha/data/option_chain.py:42-45` computes **undiscounted** futures delta (`sign * ndtr(sign * d1)`), dropping the `exp(-rT)` factor from $\partial V_{\text{Black-76}} / \partial F = \pm e^{-rT} N(\pm d_1)$ (documented in docstring line 25).
- Impact: at 30 DTE, `1 - exp(-rT)` is `0.25%` (at 3%) to `0.41%` (at 5%); at 120 DTE it is `1.0%–1.6%`. For a near-ATM straddle, call and put deltas largely offset (`2N(d1) - 1 ≈ 0`), so hedge-ratio bias is small near entry and grows slightly as the straddle drifts ITM/OTM or as American early-exercise premium widens for deep-ITM legs.

**Fix & Test**
- Acceptable as a research convention if declared in the VRP-1 pre-registration; if `futures_delta` is intended to be the exact Black-76 price sensitivity $\partial V / \partial F$ for upfront-premium options, multiply by `exp(-rT)` (or use a causal Treasury bill / SOFR curve rate in VRP-1's hedge calculator).

---

### Finding 11 — [MINOR] Defensive SQL and API gaps (`MARKS_SQL`/`FUTURES_SQL` non-positive prices, `update_action = 2`, `DAILY_STATS_SQL` tie-breaking, direct `model_marks()` cutoff masking)

**Evidence**
- `scripts/build_option_iv.py:113` (`MARKS_SQL`) checks `price IS NOT NULL` without `isfinite(price) AND price >= 0`. Synthetic check confirmed a later `-1.0` settlement overwrites a valid `0.5` mark (`0` occurrences in current data: `nonfinite_settle = 0`, `neg_settle = 0`).
- `scripts/build_option_iv.py:82, 91` (`FUTURES_SQL` `recovery`) filters `isfinite(future_settle_px) AND future_settle_px > 0` *after* `QUALIFY row_number() = 1` instead of before, so a later non-positive/non-finite message would displace a valid earlier settlement and then be dropped.
- `scripts/build_option_iv.py:108` and `src/ustalpha/data/reference.py:93` filter `update_action = 1`, ignoring `update_action = 2` (`DELETE`) cancellations; `src/ustalpha/data/reference.py:107-112` uses `arg_max(price, ts_recv)` without a `sequence` tie-breaker.
- `src/ustalpha/data/option_chain.py:31, 47-53`: when `model_marks()` is called directly with post-cutoff timestamps (`settle_at >= available_at`), it masks `settle_final`, `settle_theoretical`, and `iv_ann`, but returns `settle_px`, `future_settle_px`, `open_interest`, and `cleared_volume` unmasked (verified synthetically).

**Fix & Test**
- Move `isfinite(price) AND price >= 0` (or `> 0` for futures) into the `WHERE` clauses prior to `QUALIFY` in `MARKS_SQL` and `FUTURES_SQL`; mask raw `settle_px` / `future_settle_px` / `open_interest` / `cleared_volume` in `model_marks()` when their timestamps are `>= available_at` (or raise `ValueError` on contract violation).

---

## Verdict: Fitness for a Settlement-Marked Short-Straddle Study (`VRP-1`)

**Verdict: NOT FIT AS-IS; FIT AFTER FIXING BLOCKERS 1–2 AND ENFORCING TERMINAL PAYOFF / GAP RULES IN PRE-REGISTRATION.**

The underlying data hygiene is fundamentally sound—strict `available_at` causality holds across all `20.5M` rows, underlying-to-futures mapping is 100% consistent on active series, and there are zero whole-straddle stale-carry days—so the chain does **not** need a redesign from scratch. However, running `VRP-1` directly on the current build would expose the study to:
- **Corrupted marks** where overnight `00:00 UTC` `FINAL | THEORETICAL` messages overrode real afternoon `ACTUAL` settlements (Finding 1);
- **Broken ZB 2016 positions and 51,712 duplicate ghost rows** across the 2016-03-06 symbol rename and 2017 Wednesday launch (Finding 2);
- **A systematic `$15.625`–`$31.25`/straddle development-vs-holdout P&L bias** if expiry-day `settle_px` (`1/64` cabinet in 2010–2020 vs `0.0` in 2021–2026) is used as the terminal exit price (Finding 3).

### What the `VRP-1` Pre-Registration Must Guard Against

1. **Rebuild after fixing Blockers 1 & 2 (plus Findings 5, 6, 9):**
   - Fix `MARKS_SQL` so overnight/morning `FINAL | THEORETICAL` (`stat_flags = 1`) never beats afternoon `PRELIM | ACTUAL` (`stat_flags = 2`).
   - Deduplicate/close renamed and superseded definitions (`2016-03-06` ZB rename, `2017-06/08` Wednesday launch), and track open positions by `(root, option_root, series, strike_px, side)` (or canonical `instrument_id` across renames), **never** assuming `raw_symbol` or `expiry_date` is immutable mid-trade (`WY1Z8` 2018-12-04, `ZN1J6` 2026-04-03).
   - Separate `stat_flags = 4` (2015-11..2017-05 Friday/holiday rounded preliminaries) from `stat_flags = 1` theoretical marks, extend the IV/delta window to cover `calendar_dte = 1` on 12:00 CT early-close expiries, and fix `expiry_date` to `DATE`.
2. **Terminal expiry accounting (mandatory):**
   - Never mark held-to-expiry exits at expiry-day `settle_px`. Compute terminal payoff from the underlying's expiry-day `future_settle_px` (`max(F - K, 0)` / `max(K - F, 0)`), **or** exit cleanly on `calendar_dte = 1` (which also avoids expiry-day pin/exercise risk and `1/64` cabinet artifacts).
3. **Decision & delta-hedging clock (causality):**
   - Day `t`'s `settle_px`, `future_settle_px`, and `futures_delta` are published *after* the 14:00 CT settlement (`available_at = t + 41h`). A live trader hedging at day `t`'s 14:00 CT close cannot observe day `t`'s settlement-implied delta before the close. Pre-registration must either compute the hedge ratio causally using day `t-1`'s IV with day `t`'s pre-close futures price (or lagged delta `delta_{t-1}`), or declare same-day settlement delta as an idealized close-to-close benchmark and include a mandatory **lagged-delta sensitivity**.
4. **Missing-mark and missing-delta carry rules (`PROCESS.md` section 2b):**
   - On sessions missing option or futures marks (the 7 2014 blackouts, `2020-02-27`, pre-2015 Fridays, and the partial `2026-11-30` tail—exclude `2026-11-30`), carry the option and futures hedge unchanged across the gap with no re-hedge and mark across the gap at the next valid joint settlement; never drop the expiry and never forward-fill zero-return days.
   - Define an explicit fallback when `futures_delta` is `NaN` on a live pre-expiry day (`boundary` -> `0.0` OTM / `±1.0` ITM; `theoretical` / `out_of_bounds` -> paired-strike IV or prior-day IV at current `future_settle_px`).
5. **Friday cutoff & universe scope:**
   - Do **not** use `open_interest` or `cleared_volume` on Friday entry dates (e.g. `5-14` DTE Friday-expiring contracts) unless `available_at` is moved past weekend clearing; if using `+41h`, measure liquidity from the prior Thursday's OI or restrict primary universe to **standard monthly options (`OZN`, `OZF`, `OZB`)** where liquidity is deep and `ZN3`/`ZN5` archive gaps do not apply.
   - Report sensitivity excluding `stat_flags = 1` theoretical-marked days (especially 2015-11..2016-12) and pre-2015-11-20 legacy-flag years.
