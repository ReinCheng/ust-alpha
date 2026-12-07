> **Claude intake (2026-12-07).** Antigravity (agy, Gemini 4 Neon High) reviewed fix commit `2ee15a5`.
> F1-F3 are resolved on the built chain. N4, N6 and N7 concern the VRP-1 draft, which was closed the same
> day because the desk cannot trade options on futures; they are moot. Still open for any user of the
> chain as a futures-signal input (`[vol1]`, `[opx1]`, option-implied features): N5 (`contract_key`
> repeats every ten years, so key joins must include the expiry year), and the coverage cleanup N1-N3.
> N8-N10 are minor. These go to the backlog as one chain-maintenance task.

# Review of Fixes to the Treasury Option Settlement Chain (Commit `2ee15a5`)

**Reviewer:** Antigravity (2026-12-07)
**Commit reviewed:** `2ee15a5` (`scripts/build_option_iv.py`, `scripts/build_option_chain.py`, `src/ustalpha/data/option_chain.py`, `src/ustalpha/data/option_chain_coverage.py`, `tests/data/test_option_chain.py`, plus `research/data_reports/review_agy/OPTION_CHAIN_FIXES.md`, `research/data_reports/option_chain.md`, `research/data_reports/zn_option_iv.md`, and draft `research/signals/VRP-1/README.md`).
**Built snapshot audited:** `data/features/v1/option_chain/root={ZN,ZF,ZB}/year=*/part.parquet` (`20,484,069` rows; `2010-06-07` through `2026-11-30`; counts and structural consistency checks only — no option P&L, returns, IV-vs-RV comparisons, or raw prices/settlement values).
**Checks run:** `uv run --locked pytest -q tests/data/test_option_chain.py` (`12 passed`), AST scan via `.agents/skills/quant-code-review/scripts/qcr.py` (`4` files, `0` scan errors), synthetic reproducers against `year_chain()`, `model_marks()`, `prepare_coverage()`, and `utc_frame()`, and DuckDB structural audits on the rebuilt Parquet files.

---

## Executive Verdict

- **Built chain (`data/features/v1/option_chain/`): FIT FOR `VRP-1` (no rebuild required to run the study).** All three original blockers (F1–F3) are resolved on the built `OZN` and `OZF` monthly data: `0` causality violations across `20,484,069` rows, `0` duplicate `(trade_date, contract_key)` pairs, expiry-day off-intrinsic marks reduced from `140` to `5` (and expiry exits move to `intrinsic_px`, which is `100%` non-null across all `197` `OZN` and `197` `OZF` monthly expiries), `100%` of early-close-eve `calendar_dte = 1` rows (`5,524 / 5,524`) now have deltas, and `0` `OZN`/`OZF` monthly H1/S1/S2/S3 legs hit `theoretical` or `out_of_bounds` pre-expiry.
- **Draft `VRP-1` (`research/signals/VRP-1/README.md`): NOT READY TO FREEZE AS WRITTEN — needs four small pre-freeze clarifications** (see New Findings N4, N5, N6, N7: excluding the `98` all-null holiday dates from the `s - 1` / `E - 1` session clock; scoping `contract_key` by expiry/cycle because `5,952` `OZN` monthly keys collide across 2010–2012 vs 2020–2022 inside the dev+val extract alone; removing the stale `(strike chosen on F_E)` contradiction in Def 5 and restricting Def 3 strike selection to `delta_source == "model"`; and clarifying `iv_ann > 0` + causal `s - 1` `delta_source` for the `15` OZN / `14` OZF trades that hit `boundary` marks in `2016-03..2017-05`).
- **Code & report cleanup (no blockers for VRP-1, two material defects in coverage tooling):** `prepare_coverage(..., has_volume=False)` crashes with a DuckDB `BinderException` (N1), `PATHS_SQL` still requires unused expiry-day option `settle_px` for `complete` while `non_theoretical` / `pre_expiry_delta` skip expiry day — producing `24` rows in `option_chain.md` where `With daily delta > Complete` (N2) — and `option_chain.md` contains three factual inaccuracies (N3).

---

## Per-Finding Audit (F1–F11)

| ID | Status | Code / File:Line | Check Run & Test Assessment |
| --- | --- | --- | --- |
| **F1** | **Partly** (fixed on built data; two synthetic SQL edge cases remain) | `scripts/build_option_iv.py:129-132` (`MARKS_SQL`); `scripts/build_option_iv.py:85` (`FUTURES_SQL`, unchanged); `src/ustalpha/data/reference.py:107-113` (`DAILY_STATS_SQL`, unchanged); `tests/data/test_option_chain.py:298-308` | **Data check:** Expiry-day (`dte = 0`) off-intrinsic (`> 1/64`) rows dropped from `140` to `5` (`2` pre-2015 `2013-02-01` `flags=4`; `2` `2017-07-21` `flags=2`; `1` `2023-04-21` `flags=1` overnight-only with no afternoon mark). Post-`2015-11-20`, `0` `actual` or `rounded` rows have `settle_at < 15:00 UTC`; `0` futures rows have `future_settle_at < 15:00 UTC`. **Gaps (see N8):** (1) `MARKS_SQL` ranks `(stat_flags & ACTUAL) <> 0`, excluding `ROUNDED` (`4`), so synthetically a next-morning `FINAL` theoretical mark (`flags=1`, `04:00Z+1d`) beats an afternoon `ROUNDED` settlement (`flags=4`, `21:00Z`); (2) Good Friday NFP `10:00 CDT` settlements arrived at `15:00:18Z` (`2023-04-07`) and `15:00:21Z` (`2026-04-03`), only `18–22s` past the `15:00Z` cutoff (synthetically a `14:59:55Z` `FINAL\|ACTUAL` loses to a `15:05Z` `ACTUAL`); (3) **Test does not decouple both branches:** `test_afternoon_actual_settlement_beats_overnight_theoretical_mark` (`test_option_chain.py:298-308`) changes *both* `ACTUAL` and `>= 15:00Z` on the same row, so neither the pre-`2015-11-20` `15:00Z` branch nor the post-`15:00Z` `ACTUAL`-beats-`FINAL` branch is pinned independently. |
| **F2** | **Fixed** (with decade-collision & `unchanged_from_prev` caveats; see N5, N9) | `scripts/build_option_chain.py:77-96` (`CHAIN_SQL`); `tests/data/test_option_chain.py:311-345` | **Data check:** Total rows dropped by exactly `51,712` (`20,535,781 -> 20,484,069`), matching all `51,712` ghost duplicate strike-days. Zero duplicate `(trade_date, contract_key)` rows across the entire chain. All `6` renamed ZB series (`ZB2H6`, `OZBJ6`, `OZBK6`, `OZBM6`, `OZBN6`, `OZBU6`) have `100%` 5-char renamed symbols and `100%` non-null `settle_px` on `2016-03-07`. `WB2M7`/`WF2M7`/`WY2M7` (`2017-06-05..14`) have `100%` `ZBU7`/`ZFU7`/`ZNU7` marks (`0` duplicates). Note `WB3Q7`/`WY3Q7` (`2017-08-03..16`) still retain `262`/`418` outer-strike rows on `ZBZ7`/`ZNZ7` (`242`/`402` theoretical marks) where no `ZBU7`/`ZNU7` strike superseded them. **Test assessment:** Both regression tests (`test_renamed_symbol_keeps_one_row_per_contract_and_key`, `test_relisted_instrument_id_keeps_the_latest_listing`) pin same-day deduplication and `contract_key` continuity across a rename/re-listing, though neither exercises decade collision (`contract_key` repeats after 10 years; N5) or `unchanged_from_prev` across a rename (N9). |
| **F3** | **Fixed** (except coverage `PATHS_SQL` inconsistency; see N2) | `src/ustalpha/data/option_chain.py:3-6, 90-92, 102`; `research/data_reports/option_chain.md:43-45`; `tests/data/test_option_chain.py:375-401` | **Data check:** `intrinsic_px` is populated on all `633,454` `calendar_dte = 0` rows (`0` nulls on all `197` `OZN` and `197` `OZF` monthly expiries). Module docstring and `VRP-1` Def 7 explicitly forbid using expiry-day `settle_px`. **Test gap:** `test_iv_on_last_day_before_early_close_and_intrinsic_and_boundary_delta` (`test_option_chain.py:382-401`) asserts `intrinsic_px` for calls only (`side=["C", "C", "C"]`), never for puts (`max(K - F, 0)`), and never checks `calendar_dte = 0`. Coverage `PATHS_SQL` still contradicts F3 by requiring expiry-day `settle_px` for `complete` (N2). |
| **F4** | **Fixed** (by documented design decision) | `scripts/build_option_iv.py:29` (`PUBLICATION_HOURS = 41`); `src/ustalpha/data/option_chain_coverage.py:173-181`; `research/data_reports/option_chain.md:46-48` | Keeping `+41h` is a valid causal clock choice. `TENOR_SQL` separates Mon–Thu entry OI/volume medians from `Friday-entry legs`, and `VRP-1` Def 10 declares Friday marks preliminary and excludes OI/volume as inputs. No new test was added for Friday-entry splitting in `TENOR_SQL` (`test_fixed_entry_coverage_uses_both_legs_and_expected_settlement_days` enters on a Monday, `2024-06-10`). |
| **F5** | **Fixed** (with `MARKS_SQL` caveat in N8 and report caveat in N3) | `src/ustalpha/data/option_chain.py:21, 52-54, 95-96`; `tests/data/test_option_chain.py:348-372` | **Data check:** Post-`2015-11-20`, only `settle_flags` `{1, 2, 3, 4}` occur; `83,931` rows (`2015-11-20 .. 2017-05-12`) have `settle_flags = 4` with `settle_rounded = True`, `settle_theoretical = False`, and are fitted as actual marks. (`14,125` rows that previously had `flags = 4`, including all of `2017-05-19`, switched to `flags = 2` `ACTUAL` under the new `MARKS_SQL` priority.) **Test assessment:** `test_rounded_preliminary_is_fitted_and_not_theoretical` cleanly pins `model_marks()` for `flags = 4`, though it calls `model_marks()` directly rather than `year_chain()` (missing the `MARKS_SQL` `flags=4` vs `flags=1` interaction in N8). |
| **F6** | **Fixed** | `src/ustalpha/data/option_chain.py:22, 60-64`; `tests/data/test_option_chain.py:375-401` | **Data check:** `0` rows have `calendar_dte >= 1` and `time_to_expiry_days <= 0`. All `5,524 / 5,524` `calendar_dte = 1` early-close-eve rows (`time_to_expiry_days < 1.0`) now have non-null `futures_delta`. **Test assessment:** `test_iv_on_last_day_before_early_close_and_intrinsic_and_boundary_delta` uses `calendar_dte=1, time_to_expiry_days=0.9167` and verifies exact Black-76 IV recovery (`0.1`) and `delta_source == "model"`. |
| **F7** | **Partly** (fixed on built data; two `model_marks` boundary edge cases + put coverage gap) | `src/ustalpha/data/option_chain.py:77-88`; `tests/data/test_option_chain.py:375-401` | **Data check:** All `376,683` `iv_status == "boundary"` rows (`316,261` in `1–45` DTE) have `iv_ann == 0.0`, `0` exact-ATM (`F == K`), `0` ITM, `100%` OTM (`futures_delta = 0.0`, `delta_source = "boundary_intrinsic"`). **Gaps (see N10):** (1) `_fit_settlements` (`src/ustalpha/factors/option_iv.py:215, 261-263, 281`) also labels European *upper-bound* marks (`iv_ann = NaN`) as `mark_status = "boundary"`, causing `model_marks` to assign `0.0`/`±1.0` `boundary_intrinsic` delta (reproduced synthetically; `0` rows in current data); (2) exact-ATM `F == K` zero-settled marks receive `0.0` instead of `NaN` or `±0.5` (reproduced synthetically; `0` rows in current data); (3) `out_of_bounds` (`1,746` rows in `1–45` DTE, `1,745` ITM below European lower bound) remain `delta = NaN`, `delta_source = "none"` (`0` hits on VRP-1's `197` OZN/OZF trades); (4) **Test gap:** only calls (`0.0`, `+1.0`) are tested, never puts (`0.0`, `-1.0`). |
| **F8** | **Partly** (`6` of `7` distortions fixed, but `2` new coverage bugs and `3` report inaccuracies remain) | `src/ustalpha/data/option_chain_coverage.py:12-27, 30-44, 53-61, 63-170, 260-298`; `research/data_reports/option_chain.md` | **Verified fixed:** `SERIES_CYCLES_SQL` separates 10-year series repeats (`0` year-boundary crossings across all cycles; `0` last-day expiry ties); `EXPIRIES_SQL` merges shifted expiry dates (`OZNU1`, `2018-12-04`, `2026-04-03`); `SESSION_COVERAGE_SQL` runs per root and excludes `2026-11-30` from `expects_settlement`; `ENTRIES_SQL` requires `future_settle_px IS NOT NULL`; `PATHS_SQL` follows legs by `contract_key` and requires `future_settle_px IS NOT NULL`; `ANNUAL_SQL` groups marks by `year(trade_date)`; `TENOR_SQL` isolates Friday-entry quantities; old report errors (2014 holidays, `2026-11-30` tail, `ZN3`/`ZN5` omission) corrected. **Remaining defects:** `prepare_coverage(has_volume=False)` crashes (N1); `PATHS_SQL` produces `24` rows with `With daily delta > Complete` (N2); `option_chain.md` still has `3` factual inaccuracies (N3). |
| **F9** | **Partly** (Parquet schema fixed; `frames.py` untouched; `unchanged_from_prev` broken after holidays/renames and untested) | `scripts/build_option_chain.py:91, 95-96, 173-181`; `src/ustalpha/data/frames.py:11` (unchanged); `tests/data/test_option_chain.py:329` | **Data check:** Built Parquet has `expiry_date: DATE`, `trade_date: DATE`, and every timestamp column normalized to `TIMESTAMPTZ_NS` (`633,454 / 633,454` `calendar_dte = 0` rows satisfy `trade_date = expiry_date`). **Gaps:** (1) `src/ustalpha/data/frames.py:11` still omits `"expiry_date"` from `DATE_COLUMNS`, so `utc_frame()` still converts `expiry_date` to `datetime64[us, UTC]` for other callers (verified synthetically: `trade_date == expiry_date` returns `[False]`); (2) `unchanged_from_prev` is `False` on `100%` of post-holiday sessions (`0 / 441,325` vs `31.29%` on regular days) and `100%` of rename-day rows (`0 / 1,136` on `2016-03-07`), diverges from `scripts/build_option_iv.py:178-180`, and has **zero tests** (N9); (3) **Test gap:** timestamp `ns` normalization is not asserted in `tests/data/test_option_chain.py`. |
| **F10** | **Fixed** (by documented convention) | `src/ustalpha/data/option_chain.py:36-39`; `research/signals/VRP-1/README.md:104, 144-145` | Declared explicitly in both the chain docstring and VRP-1 Defs 5 and 10. Acceptable as a research convention. |
| **F11** | **Partly** (SQL finite/sign filters fixed; `model_marks()` masking, `update_action = 2`, and `DAILY_STATS_SQL` tie-breaking unchanged) | `scripts/build_option_iv.py:70, 82, 114`; `src/ustalpha/data/option_chain.py:47, 90-103` (unchanged); `src/ustalpha/data/reference.py:93, 107-112` (unchanged) | **Data check:** `0` non-finite or negative `settle_px` and `0` non-finite or non-positive `future_settle_px` across `20,484,069` rows; `0` post-cutoff timestamps in built Parquet. **Gaps:** (1) `MARKS_SQL`/`FUTURES_SQL` finite/non-negative guards have **no regression test** in `test_option_chain.py`; (2) calling `model_marks()` directly with `settle_at >= available_at` and `future_settle_at >= available_at` still returns `settle_px`, `future_settle_px`, `intrinsic_px`, `open_interest`, and `cleared_volume` unmasked (verified synthetically); (3) `DAILY_STATS_SQL` still omits `sequence` tie-breaking and `update_action = 2` deletions are still ignored. |

---

## New Findings

### N1 — [MATERIAL] `prepare_coverage(..., has_volume=False)` crashes with DuckDB `BinderException`

**Location:** `src/ustalpha/data/option_chain_coverage.py:43, 279-283`

**Evidence**
- `SESSION_COVERAGE_SQL` (`option_chain_coverage.py:43`) was updated to join `last_bars` per root:
  `LEFT JOIN last_bars b ON b.root = r.root AND b.trade_date = v.trade_date`.
- However, the `has_volume=False` fallback in `prepare_coverage` (`option_chain_coverage.py:282`) was not updated and still emits only two columns:
  `"SELECT NULL::DATE AS trade_date, NULL::TIMESTAMPTZ_NS AS last_bar_at WHERE false"`.
- **Reproduced synthetically:** Calling `prepare_coverage(con, tmp_dir, has_volume=False)` raises:
  `BinderException: Binder Error: Values list "b" does not have a column named "root"`.
- `tests/data/test_option_chain.py:285` only calls `write_coverage(..., has_volume=True)`, so the fallback path is untested.

**Fix:** Add `NULL::VARCHAR AS root` to the fallback `SELECT` at `option_chain_coverage.py:282`, and add a unit test exercising `write_coverage(..., has_volume=False)`.

---

### N2 — [MATERIAL] `PATHS_SQL` requires unused expiry-day `settle_px` for `complete`, causing `24` report rows where `With daily delta > Complete`

**Location:** `src/ustalpha/data/option_chain_coverage.py:120-141, 187-189`; `research/data_reports/option_chain.md:272-281, 483-489` (and `12` additional rows)

**Evidence**
- `option_chain.py:3-6` and `OPTION_CHAIN_FIXES.md` (F3) establish that expiry-day option settlements are never used as exit prices (expiry exits use `intrinsic_px`, derived from `future_settle_px`).
- Yet `PATHS_SQL` (`option_chain_coverage.py:121-123, 138`) still computes `marked_legs` with `WHERE {Q_HAS_MARK} AND q.future_settle_px IS NOT NULL` over `q.trade_date BETWEEN l.trade_date AND l.final_expiry_date` — requiring a non-null option `settle_px` on `expiry_date`.
- Meanwhile `non_theoretical` (`lines 124-128, 139`) and `pre_expiry_delta` (`lines 129-131, 140`) filter `q.trade_date < l.final_expiry_date` and do **not** require `complete` (nor `expiry_in_calendar` / expiry-day `future_settle_px`).
- **Empirical impact in `research/data_reports/option_chain.md`:** **`24` rows** in the fixed-entry ATM path tables display `No flagged theory > Complete` and `With daily delta > Complete` (for example: `ZB 2011 friday 5-45` has `Complete = 22`, `No flagged theory = 23`, `With daily delta = 23`; `ZB 2012 friday 5-14` has `Complete = 26`, `With daily delta = 27`; `ZF 2012 friday 5-45` has `Complete = 8`, `With daily delta = 9`).

**Fix:** Either (a) align `complete` with F3 by requiring option `settle_px` only on `q.trade_date < l.final_expiry_date` and `q.future_settle_px IS NOT NULL` on all expected dates including `l.final_expiry_date`, and require `p.complete` inside `clean` and `with_delta` in `TENOR_SQL` (`lines 188-189`), OR (b) if `complete` is intentionally defined to include expiry-day option marks, intersect `non_theoretical` and `with_delta` with `p.complete` so downstream columns cannot exceed `Complete`.

---

### N3 — [MATERIAL] Three factual inaccuracies in regenerated `research/data_reports/option_chain.md`

**Location:** `research/data_reports/option_chain.md:39-41, 921, 938, 955`; `src/ustalpha/data/option_chain_coverage.py:145-169, 264`

**Evidence (audited directly against `data/features/v1/option_chain/`)**
1. **Line 39:** *"about 0.1% in 2017 and none after."*
   - **Built data & report's own Annual tables:** `2017` has `662 / 1,229,818` (`0.054%`) theoretical marks, and **`2018–2026` still have `2,043` theoretical marks**: `2018: 462 (0.034%)`, `2019: 544 (0.050%)`, `2020: 680 (0.057% — higher than 2017)`, `2021: 154 (0.014%)`, `2022: 76`, `2023: 80`, `2024: 24`, `2025: 9`, `2026: 14`. (Most are overnight-only `flags=1` marks on newly listed strikes or `2017–2020` Wednesday weeklies.) The late-2015 (`24.95%`), 2016 (`9.13%`), and `0` ZN monthly ATM theoretical-leg statements are **verified true**.
2. **Lines 40–41:** *"the rounded-preliminary bit (Friday and pre-holiday preliminaries, 2015-11 to 2017-05) is reported apart and is not theoretical."*
   - **Built data & `ANNUAL_SQL`:** `settle_rounded` (`83,931` rows, `2015-11-20` through `2017-05-12`) exists in the Parquet files, but **`ANNUAL_SQL` (`option_chain_coverage.py:145-169`) has no `Rounded` column** — those `83,931` rows are silently combined into `Prelim.` and are never reported apart anywhere in `option_chain.md`.
3. **Lines 921, 938, 955 (`SESSION_ANOMALIES_SQL:264`):** `count(*) FILTER (WHERE NOT expects_settlement) AS "Shortened without settlements"` silently counts **`2026-11-30`** (the trailing archive-cutoff session excluded by `v.trade_date <= l.last_mark_date`, with `2,812` option marks and `0` futures marks) as a shortened holiday without settlements, reporting `8` for 2026 (`7` US holidays: `01-19, 02-16, 05-25, 06-19, 07-03, 09-07, 11-26` + `2026-11-30`).

*(All other headline numbers in `option_chain.md:21-24` — `0` duplicate `(trade_date, contract_key)`, `633,454` `calendar_dte = 0` rows with `trade_date = expiry_date`, and `3,104` settled `1–45` DTE rows with futures and no delta (`1,358` theoretical + `1,746` out-of-bounds) — were verified exact.)*

---

### N4 — [MATERIAL for VRP-1 draft] `98` all-null holiday sessions in `option_chain` break a literal `s - 1` / `E - 1` session clock (VRP-1 Defs 1, 2, 3, 5, 6)

**Location:** `research/signals/VRP-1/README.md:81, 86-95, 100-120`

**Evidence (audited on `data/features/v1/option_chain/`)**
- `option_chain` includes `4,250` `trade_date`s per root, of which **`98` are US holidays** (shortened electronic sessions from `session_volume`) where **100% of rows have `settle_px IS NULL` and `future_settle_px IS NULL`** (`4,152` dates have futures marks). In addition, `2017-05-29` (Memorial Day) has `1` stray ZN option mark and `0` futures marks.
- Across the `197` `OZN` (`2010-07..2026-11-20`) 20-delta strangle holds, **`194` leg-days (`97` holiday sessions)** fall inside `[E, L]` (`196` leg-days / `98` sessions for `OZF`).
- VRP-1 Def 1 defines a session as *"a valuation date of the chain"*. If an implementer takes `s - 1` as the preceding `trade_date` in `option_chain`, then on the **session after every US holiday (~97 times)**, `s - 1` has `iv_ann = NULL`, so Def 5 (`otherwise h_s = h_{s-1}`) freezes the hedge for an extra day after every holiday!
- Furthermore, for `OZNX4` / `OZFX4` (`2014-10-24` expiry — inside the October 2014 stress window), `L - 30 = 2014-09-24` lands in the middle of the `2014-09-23..25` blackout (`0` `OZNX4`/`OZFX4` marks on `09-23..25`). On `2014-09-26` (`28 DTE`), `E - 1` is `2014-09-25` (no deltas -> entry slips to `2014-09-29`, `25 DTE`) unless `E - 1` skips missing-settlement sessions back to `2014-09-22` (`E = 2014-09-26`, `28 DTE`). (On all other `196` `OZN`/`OZF` expiries, `first_dte<=30` and its prior date are non-holiday settlement dates: `0` holiday collisions at entry.)
- Also note an undocumented `OZF` (S2) missing-mark session: on **`2013-12-31`**, `OZFG4` (`24 DTE`) has `0 / 136` option marks (`136` futures marks). Def 6's carry rule handles it cleanly if stated generally for any missing option or futures mark.

**Fix (before freezing VRP-1):** Define a VRP-1 "settlement session" as a `trade_date` with `future_settle_px IS NOT NULL` (excluding the `98` holiday dates and `2026-11-30`), and define `E - 1` / `s - 1` unambiguously (either "the most recent prior session with valid settlements/IV" or "the immediately preceding settlement session, slipping `E` / holding `h_s = h_{s-1}` across multi-day archive blackouts").

---

### N5 — [MATERIAL for VRP-1 draft] `contract_key` collides every 10 years (`5,952` colliding `OZN` keys inside VRP-1's 2010–2022 extract alone)

**Location:** `scripts/build_option_chain.py:84-88`; `research/signals/VRP-1/README.md:118-120, 255-259`

**Evidence (audited on `data/features/v1/option_chain/`)**
- `contract_key` is `option_root || '|' || series || '|' || side || '|' || CAST(strike_px AS VARCHAR)` (`scripts/build_option_chain.py:87-88`), omitting the decade / 4-digit expiry year.
- Across `2010–2026`, **`56,760` `contract_key`s appear in two different decades** (`exp_span_days > 180`), including **`15,688` `OZN` monthly keys** (`5,596` quarterly + `10,092` serial_monthly) and **`5,428` `OZF` monthly keys**.
- Even restricted strictly to VRP-1's development + validation extract (`<= 2022-12-31`, `VRP-1/README.md:255-259`), **`5,952` `OZN` monthly keys** (`2,118` quarterly + `3,834` serial_monthly) and **`2,536` `OZF` monthly keys** collide between `2010–2012` and `2020–2022`.
- Yet `VRP-1` Def 6 (`README.md:118-120`) states: *"Contracts are tracked by the chain's `contract_key` (option root, series, strike, side), never by symbol or instrument id"* without scoping by expiry or `series_cycle`. Grouping or shifting by `contract_key` across the extract table will join `2010–2012` contracts directly into `2020–2022` contracts.
- **Empirical check on a clean permanent fix:** Across all `20,484,069` rows, **`0` series cycles ever cross a calendar-year boundary in `expiry_date`** (`min(year(expiry_date)) == max(year(expiry_date))` on `100%` of shifted expiries, including `OZNU1`, `2018-12-04`, `2026-04-03`). Including the 4-digit `year(expiry_date)` in `contract_key` would make `contract_key` globally unique without splitting any mid-life expiry move.

**Fix:** In `VRP-1` Def 6 (before freezing), require tracking positions by `(expiry_year, contract_key)` (or scoping rows to the trade's `[E - 1, L]` window). On the next chain rebuild, embed `year(expiry_date)` in `contract_key`.

---

### N6 — [MATERIAL for VRP-1 draft] Internal contradictions and omissions in VRP-1 Defs 2, 3, and 5

**Location:** `research/signals/VRP-1/README.md:86-95, 108-112`

**Evidence**
1. **Def 3 vs Def 5 strike-clock contradiction:** Def 3 (`lines 89-91`) chooses H1/S2/S3 strikes from `E - 1` `futures_delta`, whereas Def 5 (`lines 108-109`) says *"The sale on E is at E's option settlements **(strike chosen on F_E, a trade-at-settlement assumption covered by the crossing cost)**"* — a leftover from the earlier ATM-straddle draft (now S1).
2. **Def 2 omits `F_E` availability:** Def 2 (`lines 86-88`) checks that strikes can be chosen and *"every leg has a settlement"* on `E`, without explicitly requiring `future_settle_px IS NOT NULL` on `E` (needed for Def 4 sizing `N` and Def 5's initial hedge fill at `F_E`, e.g. on `2020-02-27` when options settled but futures did not).
3. **Def 3 permits `delta_source == "boundary_intrinsic"` (`0.0`) strikes:** Def 3 selects nearest `±0.20` (H1/S2) and `±0.05` (S3) from `futures_delta` with *"ties to the strike further from the money"*. Because `boundary` OTM options now carry `futures_delta = 0.0` (`delta_source = "boundary_intrinsic"`), any day where the lowest model delta exceeds `0.10` (for S3) or model deltas are absent would select `0.0` — and the tie-breaker would pick the **farthest-OTM listed strike on the entire board**. On the current `197` `OZN`/`OZF` entries (`2010-07..2026-11-20`), `0` H1/S2/S3 entries actually hit this (`wing_all_picked_boundary = 0`, `pick_20d_boundary = 0`), but restricting Def 3 to `delta_source == "model"` eliminates the hazard for forward trades and any future sensitivity.

**Fix:** Clean up those three clauses in `research/signals/VRP-1/README.md` before freezing.

---

### N7 — [MATERIAL for VRP-1 draft] `boundary` (`iv_ann = 0.0`) marks hit `15` OZN 20-delta trades (`121` leg-days), `15` OZN 5-delta trades (`300` leg-days), `6` OZN ATM straddles (`25` leg-days), and `14` OZF 20-delta trades (`103` leg-days) in `2016-03..2017-05`

**Location:** `research/signals/VRP-1/README.md:104-112`

**Evidence (audited on `data/features/v1/option_chain/`)**
- Exclusively during **`2016-02-29 .. 2017-05-19`** (when CME published `0.0` instead of `1/64` cabinet for low-value live OTM options; `0` occurrences in `2017-05-20 .. 2026-11-30`), live pre-expiry legs of `VRP-1` hit `iv_status == "boundary"`:
  - `OZN` 20-delta (H1): **`121` leg-days across `15` trades** (`85` in `2016-03-11..12-22`, `36` in `2017-01-13..05-19`);
  - `OZN` 5-delta (S3): **`300` leg-days across `15` trades**;
  - `OZN` ATM straddle (S1): **`25` leg-days across `6` trades**;
  - `OZF` 20-delta (S2): **`103` leg-days across `14` trades** (`72` in 2016, `31` in 2017).
- On these rows, `iv_ann` is **`0.0` (finite, not `NaN`)** and `delta_source == "boundary_intrinsic"`.
- Two implementation pitfalls under VRP-1 Def 5 (`lines 104-112`):
  1. Checking `notna(iv_ann)` instead of `iv_ann > 0` plugs `0.0` into Black-76 `d1`, dividing by zero.
  2. Def 5's wording *"its delta is the intrinsic limit for a boundary mark (0 out of the money, ±1 in the money; chain column `delta_source`)"* does not explicitly say **`delta_source` at `s - 1`**. Reading `delta_source` (or `futures_delta`) at `s` would peek at day `s`'s option settlement (look-ahead!).

**Fix (before freezing VRP-1):** State explicitly in Def 5 that "valid previous IV" means `iv_ann > 0` at `s - 1`, and that when `delta_source == "boundary_intrinsic"` at **`s - 1`**, day `s`'s hedge uses the causal intrinsic limit evaluated on `F_s` vs `K` (`0` OTM, `±1` ITM).

---

### N8 — [MINOR] `MARKS_SQL` ordering edge cases (`ROUNDED = 4` vs post-15:00Z `FINAL = 1`; Good Friday `15:00 UTC` 18-second margin)

**Location:** `scripts/build_option_iv.py:85, 129-132`; `src/ustalpha/data/reference.py:107-113`

**Evidence**
1. **`ROUNDED` (`4`) loses to post-15:00Z `FINAL | THEORETICAL` (`1`):** `MARKS_SQL` (`line 130`) prioritizes `(stat_flags & ACTUAL) <> 0`, without treating `ROUNDED` (`4`, used on Fridays/pre-holidays `2015-11..2017-05`) as non-theoretical. **Reproduced synthetically:** on `2016-06-03`, a `21:00Z` `flags=4` settlement is overwritten by a next-day `04:00Z` `flags=1` (`FINAL` theoretical) mark because both fail `ACTUAL` and pass `>= 15:00Z`, so `(stat_flags & FINAL)` picks `flags=1` (`settle_theoretical = True`). On the current built data, `0` post-`15:00Z` `flags=1` rows appeared on `2015-11..2017-05` Fridays (`23` Friday `flags=1` rows in 2016 were all `00:03–01:00Z` overnight-only marks), so `0` built rows were corrupted.
2. **`15:00 UTC` cutoff sits 18–22 seconds from Good Friday NFP `10:00 CDT` settlements:** On Good Fridays `2023-04-07` and `2026-04-03`, CME's `10:00 CDT` settlements arrived at `15:00:18Z` (`ZN`) and `15:00:21Z` (`ZN`). **Reproduced synthetically:** a `14:59:55Z` `FINAL | ACTUAL` mark loses to a `15:05:00Z` `PRELIM | ACTUAL` mark. (In the current archive, `0` `ACTUAL` or `ROUNDED` rows arrived before `15:00Z`, while `28` morning theoretical `flags=1` rows arrived in hour `14`, explaining why `15:00Z` was chosen.)
3. **`FUTURES_SQL` (`line 85`) and `DAILY_STATS_SQL` (`reference.py:107-113`)** were not given the same `ACTUAL` / `15:00 UTC` ordering (`0` futures rows affected in current archive).

---

### N9 — [MINOR] `unchanged_from_prev` is silently `False` after every holiday and across symbol renames, diverges from `build_option_iv.py`, and is untested

**Location:** `scripts/build_option_chain.py:91, 95-96` (vs `scripts/build_option_iv.py:178-180`)

**Evidence**
- `CHAIN_SQL` joins `option_marks p` on `p.trade_date = l.previous_date AND p.option_root = l.option_root AND p.instrument_id = l.instrument_id AND p.raw_symbol = l.raw_symbol`.
- Because `valuation_dates` includes `98` all-null holiday dates, `l.previous_date` on the day after any holiday points to an all-null date: **`0 / 441,325` (`0.000%`)** settled post-holiday rows have `unchanged_from_prev = True`, versus **`5,704,822 / 18,234,023` (`31.287%`)** on regular sessions.
- Because the join uses `raw_symbol` instead of `contract_key`, **`0 / 1,136`** renamed ZB rows on `2016-03-07` can be flagged `unchanged_from_prev` (also reproduced synthetically on identical consecutive prices across a rename: `[False, False]`).
- Unlike `CHAINS_SQL` (`build_option_iv.py:178-180`), `CHAIN_SQL` does not check `l.definition_at <= l.previous_valuation_at` or that `p` was non-theoretical. There is no unit test for `unchanged_from_prev` in `tests/data/test_option_chain.py`. (Not used by VRP-1.)

---

### N10 — [MINOR] `model_marks()` upper-bound `"boundary"` misclassification, exact-ATM zero delta, and unmasked direct-call columns

**Location:** `src/ustalpha/data/option_chain.py:47, 77-88, 90-103`; `src/ustalpha/factors/option_iv.py:215, 261-263, 281`

**Evidence (all three reproduced synthetically; `0` rows affected in current built chain)**
1. **Upper-bound marks labeled `"boundary_intrinsic"`:** In `_fit_settlements` (`option_iv.py:215, 261-263, 281`), a price at the European *upper* bound (`iv_ann = NaN`, i.e., infinite vol, not zero vol) passes `in_bounds` and triggers `~(iv > 0)` -> `mark_status = "boundary"`. `model_marks` (`option_chain.py:77-88`) filters only `mark_status == "boundary"` (without checking `iv_ann == 0.0`) and assigns `futures_delta = 0.0` (OTM call) / `±1.0` (ITM) with `delta_source = "boundary_intrinsic"`. (`0` of `376,683` built `boundary` rows have `iv_ann IS NULL`.)
2. **Exact-ATM (`F == K`) zero-settled mark:** Assigned `futures_delta = 0.0`, `delta_source = "boundary_intrinsic"` (`0` of `376,683` built `boundary` rows have `F == K`).
3. **Direct `model_marks()` cutoff masking (F11 carryover):** Calling `model_marks()` directly with `settle_at >= available_at` and `future_settle_at >= available_at` leaves `settle_px`, `future_settle_px`, `intrinsic_px`, `open_interest`, and `cleared_volume` unmasked (`0` post-cutoff rows exist in the built Parquet).

*(Also noted as a minor DuckDB ergonomics detail: normalizing timestamps to `TIMESTAMPTZ_NS` fixed F9's mixed-precision bug, though DuckDB requires `epoch(a) - epoch(b)` rather than `a - b` on `TIMESTAMPTZ_NS`.)*

---

## Summary of VRP-1 Readiness (`research/signals/VRP-1/README.md` Defs 2–8)

| VRP-1 Definition | Supported by Built Chain? | Required Action Before Freezing VRP-1 |
| --- | --- | --- |
| **Def 1 (Expiries)** | Yes (`102` dev, `48` val, `47` holdout = `197` monthly expiries for both `OZN` and `OZF`; `6` Good Friday weeks expire on Maundy Thursday; `OZNU1`'s 2010 expiry shift occurred at `> 350 DTE`). | Clarify "session" = settlement session (exclude `98` all-null holiday dates and `2026-11-30`; N4). |
| **Def 2 (Entry `E`)** | Yes (`197 / 197` `OZN` and `OZF` expiries find a valid entry in `15–30` DTE; `0` holiday collisions at `L - 30`; `OZNX4`/`OZFX4` hit the `2014-09-23..25` blackout). | Require `future_settle_px IS NOT NULL` on `E` explicitly (N6) and pin `E - 1` across `2014-09-23..25` (N4). |
| **Def 3 (Strikes from `E - 1` deltas)** | Yes (`0` H1/S2/S3 entries pick a boundary strike or lack marks on `E`). | Restrict strike selection to `delta_source == "model"` (N6). |
| **Def 4 (Sizing `N`)** | Yes (once Def 2 requires `F_E` present). | None beyond Def 2. |
| **Def 5 (Causal hedge clock)** | Yes, with explicit handling of `2016-03..2017-05` `boundary` marks (`15` OZN 20d, `15` OZN 5d, `6` OZN ATM, `14` OZF 20d trades) and `0` `theoretical`/`out_of_bounds` hits across all `197` trades. | Remove stale `(strike chosen on F_E)` text (N6); define valid previous IV as `iv_ann > 0` at `s - 1` and read `delta_source == "boundary_intrinsic"` at **`s - 1`** (N7); exclude holiday rows from `s - 1` (N4). |
| **Def 6 (Missing-day carry & key tracking)** | Yes for carry (`2014` 7 blackouts, `2020-02-27`, plus `OZF` `2013-12-31`); **NO** for bare `contract_key` across `2010–2022` (`5,952` colliding `OZN` keys). | Track by `(expiry_year, contract_key)` or scope each trade to `[E - 1, L]` (N5); apply carry to any missing option/futures mark, not only the listed dates (N4). |
| **Def 7 & 8 (Expiry `intrinsic_px` & P&L)** | **Yes — 100% supported.** All `197` `OZN` and `197` `OZF` monthly expiries have expiry-day rows with `0` null `intrinsic_px`. | None. |
