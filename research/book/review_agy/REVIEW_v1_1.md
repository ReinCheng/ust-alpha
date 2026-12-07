# Re-Audit of BOOK Sleeve Ledger v1.1

**Reviewer:** Antigravity (Gemini)
**Date:** 2026-12-07
**Target:** `research/book/review_agy/RESPONSE.md`, `research/book/review_agy/v1_1.diff`, `research/BOOK_2026-12-07.md` section 7b, `research/book/ledger.md`, `research/book/ledger.json`, `src/ustalpha/book/{ledger,build}.py`, `scripts/build_book_ledger.py`, `tests/book/test_book_{ledger,build}.py`
**Local data audited:** `$USTALPHA_DATA_DIR/book/v1/{daily_streams,admission_streams,correlation,book_daily}.parquet`, `$USTALPHA_DATA_DIR/combo1/daily_pnl.parquet`
**Privacy compliance:** No desk cost parameters, per-order cost values, raw prices, or daily P&L series are printed or written anywhere in this review, its verification script (`verify_v1_1.py`), or its tests (`test_book_audit.py`).

---

## Executive Summary

**Ledger v1.1 cleanly fixes all eleven v1 findings (F1–F11) and reproduces to machine precision from the rebuilt local streams, collapsing Book v1 from two sleeves (`+1.77 / +1.30`) to one genuinely pre-registered sleeve (`EOM-1`, dev SR `+1.25` / val SR `+0.99`).** However, the v1.1 diff introduces **three real bugs that will bite future multi-sleeve books** (`N1`–`N3`) plus minor edge cases (`N4`–`N5`), and **five structural ways the ledger can still overstate a sleeve or book (`R1`–`R5`)** remain.

1. **Exact mechanical reproduction of v1.1 (`verify_v1_1.py`):**
   - **53 sleeves built, 16 skipped, 1 admitted (`EOM-1`)**: recomputing every sleeve's `development`, `validation`, and `holdout_spent` statistics plus `pooled_year_share` directly from `admission_streams.parquet` yields **0 mismatches** vs `ledger.json` (max float diff `5.00e-07`, JSON rounding only).
   - **53×53 correlation matrix & admission decisions**: recomputed from `daily_streams.parquet` with **`0.00e+00`** max diff vs `correlation.parquet` and **0 admission mismatches** across all 53 sleeves (`admitted = ["EOM-1"]`).
   - **EOM-1-only Book v1.1**: matches `book_daily.parquet` to **`0.00e+00`** (`3,112` sessions):
     - Development (`2,212` sessions): mean `+0.136340 bp`, sd `1.727101`, **Sharpe `+1.2532` (`+1.25`)**, **NW t `+3.7936` (`+3.79`)**, worst day `-26.5692 bp`.
     - Validation (`900` sessions): mean `+0.122208 bp`, sd `1.949861`, **Sharpe `+0.9949` (`+0.99`)**, **NW t `+1.8991` (`+1.90`)**, worst day `-19.0695 bp`.
     - Union = all-covered = dev-sd weights = dev+val-sd weights (1 sleeve, weight `1.000`).
     - USD 5k/day sizing: `12.2243` units (`$36,673` allocation = per-order = peak gross DV01, daily sd `$63,338`) in dev; `13.6380` units (`$40,914`, daily sd `$79,776`) in val — flagged `outside` fitted desk cost range.
   - **Zero forbidden-window leaks** across all 53 sleeves in both `daily_streams.parquet` and `admission_streams.parquet`, and **`0.00e+00`** diff against `combo1/daily_pnl.parquet` for all 7 panel sleeves.
2. **All F1–F11 fixes verified as implemented** (15/15 tests pass in updated `test_book_audit.py`), with one minor prose discrepancy in `RESPONSE.md` F8 (`0.300 / 0.700` pooled weight was v1; on v1.1 streams pooled weight is `0.282 / 0.718`).
3. **Three new v1.1 bugs for future multi-sleeve books (`N1`–`N3`):**
   - **N1 [HIGH]:** `usd_target()` reads `Streams.open`, which includes **`holdout_spent` trades** (for `EOM-1`, **24 active holdout sessions in `2022-07..2022-12`** inside `book_windows["validation"]`), and does not filter to `all_covered` sessions — leaking spent-holdout exposure into validation `peak_daily_gross_dv01_usd` on any multi-sleeve book whose sleeves have staggered validation ends (e.g., `EOM-1 + AUC-1` overlaps on **8 sessions in H2 2022**).
   - **N2 [MEDIUM-HIGH]:** `Sleeve.legs_per_trade()` defaults to `len(self.roots)`, miscounting gross DV01 on **7 multi-root sleeves** where `legs` was left `None` (`AUC-1` 4×, `ROLL-2 H1` / `RREV-1 H2` 3× on top of 3 concurrent rows = 9 legs instead of 3, `EQS-1 H1` / `SEP-1 H1` / `CYCLE-1 H1` 2×, `AUC-2 H1` 1.5×; plus `SPK-1 H2` lists `roots=("ZF",)` instead of `("ZN",)`).
   - **N3 [MEDIUM]:** `sd_dev` filters on each sleeve's own `window == DEVELOPMENT` rather than `dev_span = book_windows[DEVELOPMENT]` (`2010-06-07..2018-12-31`), which would leak book validation (`2019–2022`) volatility into dev weights if a sleeve with a later development end (like `[gk112]` `2019-12-31` or `[stir1]` `2022-11-30`) is ever admitted.

---

## 1. Verification of Fixes F1–F11

| ID | Fix summary (`RESPONSE.md`) | Code location | Verified? | Recomputed numbers & known-answer test |
|---|---|---|---|---|
| **F1** | Sub-sleeve family rule (`Candidate.contains`, `FAMILY_CHECK`); `OPS-1 H1 ex-R1` built and judged alone | `ledger.py:401, 437, 466, 502-508`; `build_book_ledger.py:631-668, 1236-1250` | **Pass** (see N4c for 2-hop edge case) | `OPS-1 H1` fails `FAMILY_CHECK` + val year share (`141%`). `OPS-1 H1 ex-R1`: dev `+0.0127` (t `+1.08`, ex5 `+0.0006`, yr `94%`), val `+0.0030` (t `+0.13`, ex5 `-0.0171`, yr `950%`) — fails 4 checks. Counterfactuals match `RESPONSE.md` & `BOOK` 7b: old pair `1.76 / 1.14`, complement pair `1.23 / 0.73`. Holdout re-read: `97` non-UB pairs on `97` distinct days (`gross +0.2800 bp`). Test: `test_f1_superset_blocked_by_failed_holdout_subset_and_transitive_edge_case`. |
| **F2** | Drop `OPS-1` pairs on operation dates `2020-03-12..2020-04-30`; keep full `replay_trades` for published reconciliation | `build_book_ledger.py:88, 628-668, 1093` | **Pass** | Verified exact counts from `OPS-1/claude/results.json`: **55** of 984 H1 pairs, **13** of R1, **42** of ex-R1 dropped (no ops exist `2020-03-04..2020-03-11`; next op is `2020-05-01`). H1 val: `+0.0308 bp`, SR `+0.59`, t `+1.16`, ex5 `+0.0107`, val yr `141%` (2021). Reconciliation still `max_abs_diff = 0.0` on full `532 / 452` pairs. |
| **F3** | `preregistered=True` restricted to pre-registered primary/H1/H2/H3 rules | `build_book_ledger.py:234-273, 631-647, 701, 768, 853` | **Pass** | All 6 round-2 picks (`EOM-1 ZF`, `OPS-1 R1`, `OFI-1b`, `AUC-1b`, `SEAS-1b`, `FOMC-1 H1-ZT`) set to `False`; 4 post-hoc variants remain `False`. Audited all 7 remaining non-H1 `preregistered=True` READMEs (`ATT-1 H2`, `SPK-1 H2`, `STIR-1 H2/H3`, `ROLL-2`/`RREV-1 H2`, `FOMC-1 H2`, `LIQ-1 H1`) — all confirmed registered in their READMEs. `EOM-1` (ZN) freed and admitted. Counterfactual `EOM-1 + OPS-1 H1` under v1.1 = `1.6740 / 1.0378` (`1.67 / 1.04`, exact match). |
| **F4** | `schafer_strimmer_correlation` (off-diagonal only, unit diagonal) replaces `ledoit_wolf(z)` inside `shrunk_correlation` | `build.py:57-106` | **Pass** (see R1 for disjoint-exit artifact) | Exact Schäfer & Strimmer (2005) Target D formula (`Var(r_ij) = T/(T-1)^3 sum (w - wbar)^2`, off-diagonal sum only; guaranteed PSD). Hand-derived tests: `[1,2,3,4]` vs `[1,3,2,4]` → `lambda = 25/48`, `r = 23/60`; `y = -x` → `16/75`, `-59/75`; Rademacher collinear → `0.0`, `-1.0`; sparse case: LW `1.000` vs S-S `0.1387`. Recomputed `RESPONSE.md` checks: old pair dev `lambda = 0.8329` (`0.833`); 4-sleeve (`EOM-1, SUP-1 H1, EOM-1 ZF, FOMC-1 H1`, `n = 3,112`) LW `0.0928` (`0.093`) vs S-S `0.0348` (`0.035`), `EOM-1 vs SUP-1 H1` raw `0.3487` (`0.349`), LW `0.3163` (`0.316`) → S-S `0.3366` (`0.337`). Test: `test_f4_schafer_strimmer_known_answer_and_sparse_preservation`. |
| **F5** | Rename `"allocation DV01 (USD)"`, report per-order DV01, `legs_per_trade`, `max_trades_open`, `peak_daily_gross_dv01_usd`, and private `fitted_cost_range` flag | `ledger.py:216-221`; `build_book_ledger.py:113-120, 1150-1216` | **Pass for EOM-1; bugs N1 & N2 for multi-sleeve/multi-root books** | Exact for `EOM-1`: allocation = per-order = peak gross = `$36,673` (dev) / `$40,914` (val), `1` leg, `1` open trade, `outside` fitted range. See **N1** (holdout_spent leak in `open_trades`) and **N2** (`legs_per_trade()` defaults to `len(roots)`). Test: `test_f5_usd_5k_arithmetic_and_open_trades_holdout_leak`. |
| **F6** | Add `ops1`, `emr1`, `intra2` to `RUN_HOLDOUTS`; state book has no unspent historical holdout (forward ledger only) | `ledger.py:38-40`; `BOOK_2026-12-07.md:63-65, 180-182`; `ledger.md:5` | **Pass** (see N5b: `HOLDOUTS.md` now has row 11 `INTRA-1`) | Rows 1–10 of `HOLDOUTS.md` are all in `RUN_HOLDOUTS`; `BOOK` 2 & 7b and `ledger.md` clearly state no unspent historical holdout exists and show `EOM-1`'s spent holdout (`+0.0532 bp`, SR `+0.49`, NW t `+1.03`). Test: `test_f6_run_holdouts_includes_ops1_emr1_intra2`. |
| **F7** | New `study_window_daily` admission view keeping straddling holds in `study_window`; book keeps exit-session `sleeve_daily` | `ledger.py:248-283`; `build_book_ledger.py:1025-1086, 1303-1344` | **Pass** (see N4a–b for edge cases) | Verified exactly **17** sleeves differ between `daily_streams` and `admission_streams` (`EQS-1 H1` has 2 non-zero dev trades exiting in `2019-01` & `2019-03` — `2019-02` dev row is flat `0.0` and dropped by line 1055; `EQS-1 H1` val mean `+0.0313`, ex5 `-0.0037`; `SEP-1` dev total `+8.85 bp`, `-23.85 bp` moved back from val). `VVR-1` and `SEAS-1 H1` indeed have zero straddling trades. Test: `test_f7_study_window_daily_keeps_straddling_dev_trade_out_of_validation`. |
| **F8** | Headline book weights fitted on development-only `sd` and `corr_span=dev_span`; forward pooled-sd book shown alongside | `build.py:251-286`; `build_book_ledger.py:1369-1388` | **Pass** (see N3 for future `sd_dev` span bug & N5a prose note) | Recomputed old pair on v1.1 streams: dev-sd weights `0.2696 / 0.7304` (`0.270 / 0.730`), val SR `1.1382` (`1.14`); pooled-sd weights `0.2818 / 0.7182` (note: `RESPONSE.md` says `0.300 / 0.700`, which was v1 before F2), val SR `1.1515` (`1.15`). For 1-sleeve `EOM-1`, both are identical (`1.000`). Test: `test_f8_dev_only_weights_and_corr_span_are_invariant_to_validation_data`. |
| **F9** | Add per-window year-share caps (`dev <= 40%`, `val <= 60%`) beside pooled `40%` | `ledger.py:392-394, 477-482` | **Pass** | Verified across all 53 sleeves: `OPS-1 H1` fails val (`141%` in 2021), `SUP-1 H1` fails dev (`67%` in 2011), `FOMC-1 H1` fails both (`98% / 91%`), `EOM-1` passes (`17% / 23% / 36%`). Negative-net windows return `NaN`, which cleanly fails `<= cap`. Test: `test_f9_per_window_year_shares_catch_single_year_validation_dominance`. |
| **F10** | Coverage starts at `ws.development[0]` (respecting explicit data starts like `SEAS-1`); book reports `union` and `all_covered` | `build.py:173-188, 225-286`; `build_book_ledger.py:1070` | **Pass for non-panel sleeves** (see R4 for 7 `combo1` panel sleeves) | All 44 non-panel sleeves (outside `SEAS-1`'s explicit `2010-06-09`) now cover 100% of declared dev sessions (`EOM-1 ZF` `2,213`, `OPS-1 H1` `2,173`, `FLY-1 H1` `2,214`, `ONI-1 H1` `2,213` mean `+0.0287`). Recomputed old pair: `1.7600 / 1.1382` (union) vs `1.7185 / 1.2176` (all covered) — exact match to `1.76 / 1.14` vs `1.72 / 1.22`. Test: `test_f10_coverage_start_and_all_covered_vs_union_book`. |
| **F11** | (1) `EOM-1 ZF` reconciled vs Grok; (2) render both-active & top-5% vol correlations; (3) record corr failure regardless of standalone failures; (4) build `FPUT-1 H1`, add `INTRA-2` to `SKIPPED` | `ledger.py:532-533`; `build_book_ledger.py:720-729, 757, 970-975, 1253-1269, 1403-1416` | **Pass** (GSW curve file absent from review data tree, so top-5% vol numbers verified by code inspection only) | (1) `EOM-1/grok/results.json` matches replay (`3.0283 / 2.9552`, `103 / 41`) to `0.0000`. (2) `both_active` reproduced (`EOM-1 vs AUC-1`: `196` sessions, `sd(EOM-1) = 0.0` → `NaN`; old pair: `+0.0529` on `250` sessions). (3) `SUP-1 H1` now shows `corr with admitted < 0.3` (`+0.35`) beside dev year-share failure. (4) `FPUT-1 H1` built (#28, dev t `+0.84`, max diff `0.004`); all 51 unique IDs across `registry.toml` (32) + `in_study.toml` (19) are now accounted for (`missing = []`). Test: `test_f11_admit_records_corr_failure_even_when_standalone_check_fails`. |

---

## 2. Independent Recomputation of Book v1.1 & Counterfactuals

All numbers recomputed directly from `$USTALPHA_DATA_DIR/book/v1/{daily_streams,admission_streams,correlation,book_daily}.parquet` (`verify_v1_1.py`):

| Book / Scenario (all rebuilt under v1.1 streams & rules) | Weights (dev sd) | Dev sess | Dev SR (NW t) | Val sess | Val SR (NW t) | Matches `ledger.md` / `RESPONSE.md`? |
|---|---|---:|---:|---:|---:|---|
| **Book v1.1 admitted (`EOM-1`, union = all covered = fwd)** | `1.000` | `2,212` | **`+1.2532` (`+3.79`)** | `900` | **`+0.9949` (`+1.90`)** | **Exact** (`+1.25 / +0.99`, `0.00e+00` vs `book_daily.parquet`) |
| `AUC-1` sensitivity (`EOM-1 + AUC-1`, union) | `0.413 / 0.587` | `2,212` | `+1.4431` (`+4.51`) | `1,033` | `+1.1149` (`+2.40`) | **Exact** (`+1.44 / +1.11` in `ledger.md:60`) |
| `AUC-1` sensitivity (`EOM-1 + AUC-1`, all covered) | `0.413 / 0.587` | `2,208` | `+1.4444` | `898` | `+1.1690` | Not reported in `ledger.md` (see N5c) |
| Old pair (`EOM-1 ZF + OPS-1 H1`, dev sd, union) | `0.270 / 0.730` | `2,213` | `+1.7600` (`+5.38`) | `1,034` | `+1.1382` (`+2.26`) | **Exact** (`1.76 / 1.14` in `RESPONSE.md`) |
| Old pair (`EOM-1 ZF + OPS-1 H1`, dev sd, all covered) | `0.270 / 0.730` | `2,173` | `+1.7185` | `904` | `+1.2176` | **Exact** (`1.72 / 1.22` in `RESPONSE.md`) |
| Old pair (`EOM-1 ZF + OPS-1 H1`, pooled sd, union) | `0.282 / 0.718` | `2,213` | `+1.7644` | `1,034` | `+1.1515` | SR exact (`1.15`); weights `0.282/0.718` vs `0.300/0.700` in `RESPONSE.md` (N5a) |
| Complement pair (`EOM-1 ZF + OPS-1 H1 ex-R1`, dev sd, union) | `0.250 / 0.750` | `2,213` | `+1.2307` (`+3.68`) | `1,034` | `+0.7314` (`+1.48`) | **Exact** (`1.23 / 0.73` in `RESPONSE.md` & `BOOK` 7b) |
| Prereg pair (`EOM-1 + OPS-1 H1`, dev sd, union) | `0.268 / 0.732` | `2,213` | `+1.6740` (`+5.14`) | `1,034` | `+1.0378` (`+2.07`) | **Exact** (`1.67 / 1.04` in `RESPONSE.md`) |

---

## 3. New Bugs & Edge Cases Introduced in v1.1

### N1 [HIGH — Future Multi-Sleeve Books] — `usd_target()` leaks `holdout_spent` open trades into validation `peak_daily_gross_dv01_usd` and ignores `all_covered`

- **Location:** `scripts/build_book_ledger.py:1045, 1085, 1185-1196, 1393`.
- **Cause:** `build_daily()` populates `Streams.open` from `d["active"]` (panel sleeves) or `open_trades(trades, SESSIONS)` (non-panel sleeves) **including `holdout_spent` rows** (when `include_spent=True`). For `EOM-1`, `streams["EOM-1"].open` has **24 active `holdout_spent` sessions in `2022-07..2022-12`**, which fall inside `book_windows["validation"] = (2019-01-01, 2022-12-31)`. In `usd_target()`, `legs_open` slices `size.open_trades` solely by `(days >= a) & (days <= b)` — never restricting to `ADMISSION_WINDOWS`, nor restricting to `all_covered` sessions when `label == "all_covered"`.
- **Impact:** Zero numerical impact on single-sleeve `EOM-1` (since `max_trades_open = 1` in both `2019-01..2022-06` and `2022-07..2022-12`). **Material bug in any multi-sleeve book with staggered validation ends**: for example, `EOM-1` (in `holdout_spent`) and `AUC-1` (in `validation`) are jointly active on **8 sessions in H2 2022** (`2022-07-26/28`, `2022-09-27/28`, `2022-10-26/27`, `2022-12-28/29`), so `usd_target()` would sum `EOM-1`'s spent-holdout trades into the validation `peak_daily_gross_dv01_usd`. Also, for panel sleeves (`build_book_ledger.py:1045`), `open = d["active"].astype(np.int64)` caps concurrent open trades at `1` instead of using `n_trades` or trade intervals.
- **Known-answer test:** `test_book_audit.py::test_f5_usd_5k_arithmetic_and_open_trades_holdout_leak`.
- **Fix:** Mask `Streams.open` to `ADMISSION_WINDOWS` dates only (zeroing or dropping `holdout_spent`), and in `usd_target()` intersect `days` with the actual covered index (`book.pnl.index` for `union`, `wide.dropna().index` for `all_covered`).

### N2 [MEDIUM-HIGH — Future Books] — `Sleeve.legs_per_trade()` defaults to `len(self.roots)`, miscounting gross DV01 for 7 multi-root sleeves

- **Location:** `scripts/build_book_ledger.py:113-120, 248, 384, 425, 468, 474, 492, 505, 564`.
- **Cause:** Only `OPS-1` sets `legs=2`. Every other multi-root sleeve inherits `legs_per_trade() == len(self.roots)`, even when a trade holds only a subset of those roots at once:
  - `AUC-1`: `len(roots) = 4` (`ZF, ZN, ZB, UB`), actual = **1 leg** per auction (**4× overcount**).
  - `ROLL-2 H1` and `RREV-1 H2`: `len(roots) = 3` (`ZN-spread, ZB-spread, UB-spread`), and `rolls.csv` stores **one row per contract-roll** (`max = 3` simultaneous open rows on 50 roll dates) → `open_trades * legs_per_trade = 3 * 3 = 9` instead of `3` spreads (**3× overcount**).
  - `EQS-1 H1` and `SEP-1 H1`: `len(roots) = 2` (`GE, SR3`), actual = **1 leg** per trade (instrument transition from GE to SR3 in 2022-04; **2× overcount**).
  - `AUC-2 H1`: `len(roots) = 3` (`UB, ZB, ZN`), actual = **2 legs** per auction (`UB-ZN` for 30y or `ZB-ZN` for 20y; **1.5× overcount**).
  - `CYCLE-1 H1`: listed with `roots=("ZF", "ZN")` (`len = 2`), whereas `CYCLE-1/README.md` trades **ZF only** (`1` leg; `ZN` is a secondary). Similarly, `SPK-1 H2` lists `roots=("ZF",)` at line 505 instead of `("ZN",)` per `SPK-1/README.md:32, 102`.
- **Impact:** Zero impact on v1.1 (`EOM-1` has 1 root `ZN`, `legs = 1`). Will misstate `peak_daily_gross_dv01_usd` (and `shared_contract_sessions` / `desk_ranges` for `CYCLE-1` and `SPK-1 H2`) whenever any of these sleeves enters a book or sensitivity table.
- **Fix:** Set explicit `legs=` on `AUC-1` (`1`), `AUC-2 H1` (`2`), `ROLL-2 H1` / `RREV-1 H2` (`1` per spread row, or `2` outright legs), `EQS-1 H1` (`1`), `SEP-1 H1` (`1`), and fix `CYCLE-1 H1` `roots=("ZF",)` and `SPK-1 H2` `roots=("ZN",)`.

### N3 [MEDIUM — Future Books] — `sd_dev` uses each sleeve's own `DEVELOPMENT` window instead of `dev_span = book_windows[DEVELOPMENT]`

- **Location:** `scripts/build_book_ledger.py:1370-1376, 1448-1453`.
- **Cause:** `build_book(..., corr_span=dev_span)` restricts correlation estimation to `book_windows[DEVELOPMENT] = (2010-06-07, 2018-12-31)`, whereas `sd_dev` filters `long["window"].eq(DEVELOPMENT)` (the sleeve's own `configs/holdouts.toml` development span).
- **Impact:** No impact on `EOM-1` or `AUC-1` (both end development on `2018-12-31`). However, `configs/holdouts.toml` already contains sleeves whose development extends past `BOOK_SPLIT = 2019-01-01` (`[gk112]` ends `2019-12-31`, `[stir1]` ends `2022-11-30`). If any future sleeve with a post-2018 development end is admitted, `sd_dev` will silently leak book validation (`2019–2022`) volatility into the scoring weights (re-introducing F8 look-ahead).
- **Fix:** Compute `sd_dev` on `net.loc[_inside(net.index, dev_span), n].dropna().std(ddof=1)` so `sd_dev` and `corr_span` share the exact same cutoff date (`BOOK_SPLIT`).

### N4 [LOW-MEDIUM — Library Edge Cases]

- **N4a (`study_window_daily` omits `exit_day.isin(labels.index)` check, `src/ustalpha/book/ledger.py:248-283`):** Unlike `sleeve_daily`, calling `study_window_daily` directly accepts a trade whose `exit_day` lies outside `labels.index` (e.g., before `start` or in an unlabelled gap outside `windows.forbidden`). Safe inside `build_book_ledger.py` only because `sleeve_daily` runs immediately before it; documented by `test_f7_study_window_daily_accepts_exit_before_start_unlike_sleeve_daily`.
- **N4b (Straddling dev exits bucketed under calendar year `2019` inside `development`):** In `study_window_daily`, a Dec-2018-decided development trade exiting in Jan 2019 keeps its `2019` session date, so `year_share(dev)` creates a 1-day `2019` year bucket inside development (instead of attributing it to `2018`). Verified on all 17 moved sleeves in v1.1: `2019` is never `dev_top_year`, so no v1.1 number changes, but a huge late-Dec trade could split `2018` across two calendar buckets.
- **N4c (1-hop `contains` only, `src/ustalpha/book/ledger.py:506-508`):** `admit()` checks `set(candidate.contains) & failed_holdouts` without transitive closure; if `A` contains `B` and `B` contains failed `C` (with `B`'s holdout unrun), `A` is not blocked unless `A` explicitly lists `C` (`test_f1_superset_blocked_by_failed_holdout_subset_and_transitive_edge_case`). Also requires every failed sub-sleeve to remain a built `Candidate` rather than moving to `SKIPPED`.
- **N4d (Admission correlation still uses pooled `dev+val`):** `admit()` reads `corr = correlations(net, min_obs=250)` across `development + validation` (`build_book_ledger.py:1313, 1350`). For `SUP-1 H1 vs EOM-1`, pooled correlation is `+0.3487` (`>= 0.30`) whereas development-only correlation is `+0.2547` (`< 0.30`). (`SUP-1 H1` fails `dev year_share = 67%` either way, so v1.1 admission is unaffected, but a future borderline sleeve could flip on validation correlation.)

### N5 [LOW — Freshness & Minor Prose Notes]

- **N5a (`RESPONSE.md` F8 pooled weight typo):** `RESPONSE.md:88` writes `Old pair under v1.1 streams: weights 0.300 / 0.700 → 0.270 / 0.730`; on v1.1 streams (after F2 drops 55 high-vol March-April 2020 OPS-1 pairs), the pooled-sd weights are **`0.282 / 0.718`** (`0.2818 / 0.7182`), while `0.300 / 0.700` was the v1 pooled weight. The reported Sharpe numbers (`1.15` vs `1.14`) are exact.
- **N5b (`HOLDOUTS.md` row 11 `INTRA-1` freshness):** `HOLDOUTS.md` now records row 11 (`INTRA-1` holdout A run 2026-12-07, rejected as sleeve, IC pass), so `RUN_HOLDOUTS` (rows 1–10) and `SKIPPED["INTRA-1"]` (`"holdout A (2019-2022) not yet run"`) are one run behind `HOLDOUTS.md`. Also `BOOK_2026-12-07.md:109` still says `"Neither enters the ledger"` for `INTRA-2` and `FPUT-1`, whereas `FPUT-1 H1` is built in v1.1 (row #28, not admitted).
- **N5c (`AUC-1` sensitivity book omits `all_covered`):** `ledger.md:60` reports `EOM-1 + AUC-1` on `union` (`1,033` val sessions, SR `+1.11`, including 133 H2-2022 sessions where `EOM-1` is flat `NaN → 0`); `all_covered` (`898` val sessions) has SR `+1.17`.

---

## 4. Remaining Ways the Ledger Can Overstate a Sleeve or Future Book

Even with F1–F11 fixed, five structural mechanisms can still overstate a sleeve's Sharpe, diversification, or live dollar expectation:

1. **R1 — Exit-day booking masks intra-hold mark-to-market correlation and tail risk (live in `ledger.md:34`):**
   - Multi-day sleeves (`EOM-1`, `FOMC-1`, `SUP-1`, `PFD-1`, `FPUT-1`, `SEP-1`) book `0.0 bp` on every intermediate session and dump 100% of multi-day P&L onto `exit_day`.
   - **Live proof in v1.1:** `EOM-1` and `AUC-1` are simultaneously open on **196 sessions** (`E-3..E-1`), yet `both_active` correlation is **`NaN` (`sd(EOM-1) == 0.000`)** because `EOM-1` never books P&L on auction days! `top5pct_vol_days` (`-0.027`) likewise misses every volatility shock that occurs on `E-3..E-1` (or mid-hold in a 60-day trade).
   - **Disjoint-exit-day negative-correlation artifact under Schäfer-Strimmer:** On `2,208` dev sessions, `EOM-1` and `AUC-1` have **0** overlapping non-zero booked sessions, creating a purely mechanical negative Pearson correlation `r = -mean_a * mean_b / (sd_a * sd_b) = -0.003905` (exact formula `-0.003903`). Because `a_k * b_k == 0` everywhere, `Var(r_ij)` is tiny relative to `r_ij^2`, so Schäfer-Strimmer yields `lambda = 0.257` instead of `1.000` and retains 74% of that mechanical negative correlation (`test_f4_disjoint_positive_sleeves_retain_spurious_negative_corr`). Harmless at `-0.0029`, but daily mark-to-market streams are needed in BOOK v2 so correlations and `worst_day_bp` reflect real overlapping exposure.
2. **R2 — `$3k` decision cost applied to `$37k–$41k` per-order sizing (`outside` fitted range):**
   - `EOM-1` at USD 5k/day requires `$36.7k` (dev) / `$40.9k` (val) per order on ZN — flagged `outside` the `desk-v1` fitted size range — while all ledger P&L, Sharpe, and unit counts assume the `$3k` decision cost. Higher slippage/impact at `12–14×` unit size will strictly reduce realized net mean and Sharpe and require more DV01 than the linear arithmetic table implies.
3. **R3 — Selection optimism across 53 sleeves and spent-holdout fragility of `EOM-1`:**
   - Although `ledger.md` discloses that `EOM-1` decayed to `+0.0532 bp` (SR `+0.49`, NW t `+1.03` daily / `+0.88` monthly `watch`) in its spent `2022-07..2026-10` holdout, `ledger.md` omits two key `ledger.json` holdout diagnostics for `EOM-1`: **`mean_ex_best5_bp = -0.0187 bp`** (negative without its 5 best months — would fail the ledger's own ex-best-5 gate) and **`year_share = 53.4%`** from 2025. At its spent-holdout mean (`$160/day/unit`), USD 5k/day would require **`31.3` units (`$93.9k` DV01/order)** — `2.3×` the validation table's `$40.9k`.
4. **R4 — `combo1` panel sleeves bypass F10 coverage padding (affecting `EOM-1` slightly):**
   - `panel_sleeves()` filters `panel["desk_net_bp"].notna()` instead of reindexing onto `covered_sessions()`, so all 7 panel sleeves drop missing sessions (`EOM-1` misses `2010-06-07` in dev and `2020-02-25..28` in val → `900` vs `904` sessions, vs `EOM-1 ZF`'s `2,213 / 904`; `SEAS-2c` misses 287 dev sessions; `SEAS-1b` misses 112; `OFI-1b` misses 71). For `EOM-1`, dropping those 4 Feb-2020 sessions nudges val mean `+0.1217 → +0.1222` and SR `+0.9927 → +0.9949` (tiny, `+0.002` SR, but inconsistent with F10).
5. **R5 — Residual admission & weighting loopholes for future sleeves:**
   - **Two-year dominance:** Per-window single-year caps (`40%` dev / `60%` val) still allow a sleeve earning 39% + 39% = 78% of dev net in two years (or 59% + 59% in two val years with losses in the other two) to pass.
   - **Drought-diluted `sd_dev`:** Deferred explicitly to the v2 optimizer (`RESPONSE.md` F8); any future intermittent regime-dependent sleeve with multi-year zero droughts will still be overweighted by unconditional `1/sd_dev` during its active regime (`test_drought_dilutes_unconditional_sd_and_skews_active_regime_risk_share`).
   - **Flat-session `ex-best-5` scaling:** Dropping 5 exit days removes 12.2% of `EOM-1`'s validation trades (41 months) or 100% of `FPUT-1`'s validation trades (5 trades), versus <1% of a daily sleeve's trades — making the filter much harsher on slow sleeves than high-frequency sleeves (conservative for slow sleeves, lenient for daily sleeves).

---

## Quant Code Review Checklist

| Area | Status | Evidence |
|---|---|---|
| F1–F11 fix completeness & arithmetic | **Pass** | 0 mismatches across 53 sleeves (`max diff 5e-7`), `0.00e+00` on `correlation.parquet`, `book_daily.parquet`, and all 7 `combo1` sleeves; all counterfactuals reproduced (`verify_v1_1.py`). |
| AST scan & call-path trace | **Pass** | `qcr.py scan src/ustalpha/book scripts/build_book_ledger.py`: 72 leads inspected, 0 scan errors; traced `QCR104` to `sd_dev` (`N3`) and `QCR304` to `usd_target` (`N1`). |
| Forbidden-window / holdout isolation | **Pass on streams; Fail in `usd_target` (`N1`)** | 0 forbidden rows in `daily_streams` & `admission_streams`; `RUN_HOLDOUTS` covers rows 1–10 (lags row 11 `INTRA-1`). `Streams.open` leaks `holdout_spent` active counts into `usd_target` validation (`N1`). |
| Numerics, correlation & sizing | **Pass for EOM-1; Fail for future multi-root/multi-sleeve books (`N2`, `N3`)** | S-S correlation exact on 3 hand-derived cases + sparse case (`test_book_audit.py`, 15/15 passing); `legs_per_trade()` overcounts 7 multi-root sleeves (`N2`); `sd_dev` ignores `BOOK_SPLIT` (`N3`). |
| Residual overstatement risks | **Disclosed with gaps (`R1`–`R5`)** | Exit-day booking blinds `both_active` corr (`EOM-1 vs AUC-1` = `NaN` on 196 days, `R1`); `$3k` cost vs `$37k–$41k` order size (`R2`); `EOM-1` holdout `ex-best-5 = -0.0187 bp` omitted from `ledger.md` (`R3`); panel sleeves skip F10 padding (`R4`). |

## Unresolved Assumptions & Gaps

1. **Private `desk-v1` cost table, raw study extracts, and GSW curve CSV (`curves/feds200628.csv`) are excluded from the review data tree.** Therefore `scripts/build_book_ledger.py` was not re-executed end-to-end and `vol_day_correlation()` (`-0.027` on `144` sessions for `EOM-1 vs AUC-1`; `-0.012` on `143` for the old pair) was verified by code inspection (`build_book_ledger.py:1253-1269`) rather than numeric recomputation.
2. **Minute-level netting remains outside the daily ledger** (conservatively unnetted, as documented in `ledger.md:28`).
