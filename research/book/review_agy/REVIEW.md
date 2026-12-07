# Adversarial Audit of the BOOK v1 Sleeve Ledger

**Reviewer:** Antigravity (Gemini)
**Date:** 2026-12-07
**Target:** `research/BOOK_2026-12-07.md`, `research/book/ledger.md`, `research/book/ledger.json`, `src/ustalpha/book/{ledger,build}.py`, `scripts/build_book_ledger.py`, `tests/book/test_book_{ledger,build}.py`, `configs/holdouts.toml`, `research/signals/{PROCESS,HOLDOUTS}.md`, `research/signals/{EOM-1,OPS-1}/`
**Local data audited:** `$USTALPHA_DATA_DIR/book/v1/{daily_streams,correlation,book_daily}.parquet`, `$USTALPHA_DATA_DIR/combo1/daily_pnl.parquet`
**Privacy compliance:** No desk cost parameters, per-order cost values, raw prices, or daily P&L series are printed or written anywhere in this review or its scripts (aggregates only).

---

## Executive Summary

**The arithmetic of the committed ledger reproduces to machine precision, but the headline Book v1 Sharpe (`+1.77` development, `+1.30` validation) does not survive adversarial scrutiny.**

1. **Exact mechanical reproduction:** Recomputing all 51 sleeves, the 51×51 correlation matrix, admission order/outcomes, Ledoit-Wolf shrinkage (`1.000`), equal-risk weights (`0.300 / 0.700`), daily book P&L (`3,233` sessions), leave-one-out tables, and the USD 5k/day table directly from `daily_streams.parquet` yields **zero discrepancies** against `ledger.json` and `book_daily.parquet` (max float diff `≤ 5e-7` from JSON rounding; `0.00e+00` on `correlation.parquet`, `book_daily.parquet`, and all 7 `combo1` panel sleeves; `0` forbidden-window leaks).
2. **Why the `+1.77 / +1.30` Sharpe is fragile beyond the stated selection caveat:**
   - **Failed-holdout trade smuggling (F1):** Excluding `OPS-1 R1` (UB pairs, holdout `-0.058 bp`, `t -0.48`) and admitting its superset `OPS-1 H1` brings **100% of R1's rejected UB trades back into Book v1**. Those UB pairs supplied **71.9% of OPS-1 H1's development net and 67.1% of its validation net**. Without them, `OPS-1 H1 ex-R1` fails admission (`val ex-best-5 = -0.0135 bp`, `pooled year share = 66.0%`) and Book v1 Sharpe drops to **`+1.28` dev / `+0.92` val** (worse than `EOM-1 ZF` alone).
   - **March-April 2020 schedule look-ahead in OPS-1 H1 (F2):** 55 validation pairs during `2020-03-12..2020-04-30` — when the NY Fed announced schedules day-by-day so prior-session 15:00 entry could precede the schedule (`OPS-1/README.md:129-132`) — contribute **39.0% (`+20.35 bp`) of OPS-1 H1's validation net**. Removing them cuts Book v1 validation Sharpe from **`+1.30` to `+1.17`**.
   - **Post-search refinement treated as pre-registered (F3):** `EOM-1 ZF` is marked `preregistered=True` even though it is a merged round-2 refinement ("reported, never deciding") merged with validation numbers visible (`EOM-1/HOLDOUT.md:25-36`). Enforcing strict pre-registration admits `EOM-1` (ZN) instead and trims Book v1 Sharpe from **`+1.77 / +1.30` to `+1.68 / +1.21`**.
   - **No clean historical holdout remains (F6):** Both `EOM-1 ZF` (`2022-07..2026-10`) and `OPS-1 H1` (`2024-05..2026-11`) have already spent their holdouts. On their spent-holdout public aggregates, implied Book v1 mean decays by **~43%** during buybacks (`~+0.041 bp/day`, `~$124/unit`) and by **~69%** during the `2023-01..2024-04` QT gap (`~$67/unit`, OPS-1 flat).
   - **Three structural code/math defects for future books:** (i) `shrunk_correlation` feeds standardized sparse series to generic `ledoit_wolf`, letting diagonal kurtosis (`E[z^4] = 82.5, 39.9`) generate **97.9% of `beta_bar`** and wipe out correlations up to `|r| ≈ 0.14` in future `N ≥ 3` books (**F4**); (ii) `sleeve_daily` assigns windows by `exit_day` rather than `study_window`, silently migrating final development trades into validation for **19 of 51 sleeves** (**F7**); (iii) calling `units × $3k` (`$69.0k`) `"DV01 (USD)"` conceals **`$48.3k` per-order DV01** (far above the `desk-v1` fitted ceiling) and **`$482.9k` peak gross DV01** on 5-pair QE days (**F5**).

### Summary of Impact on Book v1 Sharpe

| Scenario | Admitted Sleeves | Dev Sharpe | Dev NW t | Val Sharpe | Val NW t |
|---|---|---:|---:|---:|---:|
| **Committed Book v1 (`ledger.md`)** | EOM-1 ZF, OPS-1 H1 | **+1.77** | +5.40 | **+1.30** | +2.61 |
| Causal dev-only SD weights (`0.269 / 0.731`) (F8) | EOM-1 ZF, OPS-1 H1 | +1.77 | +5.33 | +1.28 | +2.55 |
| Both-covered dates only (`2010-08-16..2022-06-30`) (F10) | EOM-1 ZF, OPS-1 H1 | +1.73 | +5.21 | +1.40 | +2.61 |
| Strict pre-registration (`EOM-1 ZF` -> `EOM-1` ZN) (F3) | EOM-1, OPS-1 H1 | +1.68 | +5.13 | +1.21 | +2.41 |
| Exclude March-April 2020 OPS-1 pairs (F2) | EOM-1 ZF, OPS-1 H1 | +1.77 | +5.40 | +1.17 | +2.33 |
| Exclude rejected `OPS-1 R1` (UB) pairs from H1 (F1) | EOM-1 ZF, OPS-1 H1 ex-R1 | +1.28 | +3.82 | +0.92 | +1.84 |

---

## Scope, Contracts & Verification Method

- **Clocks & units:** Daily net P&L in yield bp per USD 3k DV01 unit (pair/basket legs each at USD 3k DV01), booked on the trade's `exit_day` on the CME session calendar (`ustalpha.combo.panel.cme_sessions()`, ~258.2 sessions/year including Globex holiday half-sessions), flat sessions padded with `0.0`. Annualized Sharpe uses `sqrt(252)`; Newey-West uses Bartlett lag `max(2, floor(4 * (T/100)^(2/9)))`.
- **What could not be re-run end-to-end:** Because the study extracts and private `desk-v1` table are excluded from this review workspace, `scripts/build_book_ledger.py` was audited by line-by-line code review, static AST scan (`quant-code-review/scripts/qcr.py`, 61 leads traced across 4 files, 0 scan errors), reconciliation against committed `results.json`/`book.csv`/`desk_cost_decision.json`, and 11 synthetic known-answer tests (`research/book/review_agy/test_book_audit.py`, using a made-up `0.01 bp` order cost).
- **Reproducibility scripts:** All numbers in this report are reproduced by `verify_ledger.py`, `audit_deep.py`, `audit_part2.py`, `audit_boundary.py`, `audit_ops_and_lw.py`, and `pytest research/book/review_agy/test_book_audit.py`.

---

## Ranked Findings

### F1 [HIGH] — `OPS-1 H1` smuggles 100% of the failed-holdout `OPS-1 R1` (UB) trades back into Book v1

- **Location:** `scripts/build_book_ledger.py:604-620`, `852-859`; `research/BOOK_2026-12-07.md:126-128`, `138-145`; `research/signals/OPS-1/FINAL.md:44-49`.
- **Observed vs expected:** `BOOK_2026-12-07.md:126-128` excludes any sleeve whose decision holdout failed or that trades the same events as one that did (and uses this family rule to exclude `AUC-1` and `LIQ-1 H1`). After `OPS-1 R1` (UB pairs only) failed its buyback holdout (`-0.058 bp/pair`, `t -0.48`), the ledger excluded `OPS-1 R1` and admitted its superset `OPS-1 H1` (all six roots, which contains every single `OPS-1 R1` trade).
  - In development, `OPS-1 R1` supplied **70.70 of 98.32 bp (71.9%)** of `OPS-1 H1`'s net P&L (278 of 532 pairs).
  - In validation, `OPS-1 R1` supplied **35.02 of 52.18 bp (67.1%)** of `OPS-1 H1`'s net P&L (129 of 452 pairs).
  - Removing R1's rejected UB trades leaves `OPS-1 H1 ex-R1` (`254` dev / `323` val pairs) with:
    - Dev: mean `+0.0128 bp`, SR `+0.35`, NW t `+1.08`, ex-best-5 `+0.0006 bp`, top year 2010 = **94.0%**.
    - Val: mean `+0.0166 bp`, SR `+0.30`, NW t `+0.60`, **ex-best-5 = `-0.0135 bp` (FAILS)**, **pooled year share = `66.0%` from 2021 (FAILS)**.
  - Meanwhile, on the buyback holdout (`OPS-1/FINAL.md:44-49`), UB lost `-0.058 bp`, ZF/ZN/TN all lost (`-0.012` to `-0.159 bp`), and H1's thin pass (`+0.139 bp`, `t +1.23`, ex-best-5 `-0.003 bp`) came from **ZT (`+0.361 bp`, which lost `-0.056 bp` in dev)** and **ZB (`+0.286 bp`, which lost `-0.290 bp` in val)**. Thus the development/validation Sharpe of Book v1 (`+1.77 / +1.30`) is earned almost entirely by a sub-sleeve (`UB`) whose holdout failed, while the holdout pass came from different contracts that did not work in dev/val.
- **Changes a number?** **Yes — major.** Book v1 with `OPS-1 H1 ex-R1` drops from dev SR **`+1.77` → `+1.28`** (`t +5.40 → +3.82`) and val SR **`+1.30` → `+0.92`** (`t +2.61 → +1.84`), worse than `EOM-1 ZF` alone (`+1.39 / +1.15`). If `OPS-1 H1` is also excluded on the failed-subset criterion, only `EOM-1 ZF` remains.
- **Known-answer test:** `test_book_audit.py::test_superset_sleeve_smuggles_failed_holdout_subset_into_book`.
- **Fix:** Document the 70% R1 attribution prominently in `BOOK_2026-12-07.md` section 7a and `ledger.md`, and add an admission rule check: if a sub-sleeve failed its holdout, a superset sleeve may be admitted only if its non-failed complement passes standalone checks (or if the superset's own holdout passes ex-best-5 > 0 and year cap).

---

### F2 [HIGH] — `OPS-1 H1` validation includes 55 March-April 2020 pairs where entry can precede the published schedule

- **Location:** `scripts/build_book_ledger.py:597-620`; `research/signals/OPS-1/README.md:100-101`, `129-132`, `182-183`; `research/signals/OPS-1/claude/study.py:85`.
- **Observed vs expected:** `OPS-1/README.md` section 6 explicitly states: *"In March 2020 the Desk announced schedules day by day, so the entry may precede the schedule."* `OPS-1 H1` enters at 15:00 ET on the session **before** the operation date. Yet `scripts/build_book_ledger.py` ingests all 452 validation pairs from `OPS-1/claude/results.json["pairs_table"]` verbatim, including all 55 pairs in `2020-03-12..2020-04-30`.
  - Those 55 pairs contribute **`+20.3503 bp` = 39.0% of OPS-1 H1's entire validation net (`+52.1848 bp`)**.
  - Excluding `2020-03-12..2020-04-30` drops `OPS-1 H1` validation from mean `+0.0505 bp`, SR `+0.81`, NW t `+1.60`, ex-best-5 `+0.0150 bp` to mean **`+0.0308 bp`**, SR **`+0.59`**, NW t **`+1.16`**, ex-best-5 `+0.0107 bp` (still passes admission, narrowly).
- **Changes a number?** **Yes.** At fixed Book v1 weights, Book v1 validation drops from mean `+0.0725 bp`, SR **`+1.30`**, NW t `+2.61` to mean **`+0.0587 bp`**, SR **`+1.17`**, NW t **`+2.33`**.
- **Fix:** Either exclude `2020-03-12..2020-04-30` from `OPS-1 H1`'s tradable book stream (or restrict those days to the intraday `08:45` entry of Secondary 2 once the daily schedule is public), or report the ex-March-April-2020 book validation Sharpe (`+1.17`) alongside `+1.30`.

---

### F3 [HIGH] — `EOM-1 ZF` is marked `preregistered=True` despite being a round-2 refinement merged with validation visible

- **Location:** `scripts/build_book_ledger.py:709`; `research/BOOK_2026-12-07.md:56`; `research/signals/EOM-1/README.md:23`, `135-136`; `research/signals/EOM-1/HOLDOUT.md:25-36`.
- **Observed vs expected:** `BOOK_2026-12-07.md` section 2 requires a *"pre-registered rule"*. In `EOM-1`, the pre-registered primary rule is **ZN** (`EOM-1`, ledger #4, dev NW t `+3.79`). `EOM-1 ZF` was the **merged round-2 refinement** (explicitly labelled *"reported, never deciding"* in `EOM-1/README.md:135-136` and `EOM-1/HOLDOUT.md:25`), constructed after:
  1. 70 development secondary cells were evaluated in round 1 (`EOM-1/claude/study.py:386-406`),
  2. round-1 validation of the literal rule had already been seen (`EOM-1/grok/results.json`: `"validation_of_the_literal_rule_was_seen_in_round_1": true`), and
  3. the three round-2 proposals (Claude ZF 5d, Grok ZF 3d, Codex ZB 3d) were merged in `EOM-1/HOLDOUT.md:27-36` with **validation numbers for all three printed in the selection table**, where Grok's ZF 3d had the highest validation t (`2.39` vs `2.29` and `2.18`).
  - Because `build_book_ledger.py:709` sets `preregistered=True` on `EOM-1 ZF` and evaluates candidates by dev NW t (`4.20 > 3.79`), `EOM-1 ZF` is admitted ahead of `EOM-1` (ZN) and then blocks `EOM-1` (ZN) via their `+0.971` correlation.
- **Changes a number?** **Yes.** Setting `preregistered=False` on `EOM-1 ZF` admits the genuinely pre-registered **`EOM-1` (ZN)** with `OPS-1 H1` (`weights 0.300 / 0.700`), reducing Book v1 from dev SR **`+1.77` → `+1.68`** (`t +5.40 → +5.13`, mean `+0.0762 → +0.0720 bp`) and val SR **`+1.30` → `+1.21`** (`t +2.61 → +2.41`, mean `+0.0725 → +0.0672 bp`).
- **Fix:** Either enforce `preregistered=True` strictly for pre-registered primary/H1/H2 rules (moving `EOM-1 ZF`, `OPS-1 R1`, `FOMC-1 H1-ZT`, `OFI-1b`, `AUC-1b`, `SEAS-1b` to `preregistered=False`, which switches Book v1 to `EOM-1` ZN + `OPS-1 H1`), or amend `BOOK_2026-12-07.md` section 2 explicitly to say *"pre-registered or frozen round-2 pick (development-chosen, validation veto)"* and disclose the `+0.09` Sharpe selection lift of `EOM-1 ZF` over `EOM-1` (ZN).

---

### F4 [HIGH — Future Books] — `shrunk_correlation` suffers a 20×–47× diagonal-kurtosis inflation bug on sparse event sleeves

- **Location:** `src/ustalpha/book/build.py:26-67`.
- **Observed vs expected:** `ledger.md:27` reports `Ledoit-Wolf shrinkage 1.000 on 3067 sessions`.
  - **Is `1.000` mathematically exact for the code as written?** **Yes.** `ledoit_wolf(z)` in `build.py:26-47` matches `sklearn.covariance.ledoit_wolf(z)` to machine precision (`1.000000` vs `1.000000`). On the `T = 3,067` standardized shared sessions of `(EOM-1 ZF, OPS-1 H1)`, raw sample correlation is `r = +0.006289`, so `delta = r^2 = 3.955e-5`, while `beta_bar = 2.005e-2` (`beta_bar / delta = 506.8`), clipping shrinkage to `1.000`.
  - **Is `shrunk_correlation` buggy?** **Yes — for future `N ≥ 3` books or moderately correlated sparse sleeves.** Because `shrunk_correlation` (`build.py:64`) passes standardized data `rows / sd` to generic `ledoit_wolf`, the sample matrix has `S_ii = 1.0 = target_ii` identically. Hence `delta = ||S - I||_F^2 / N` has **zero diagonal error** (depends only on off-diagonal `r_ij^2`), whereas `ledoit_wolf`'s `beta_bar` still sums **diagonal fourth-moment variance noise** `(E[z_i^4] - 1) / (N * T)`.
  - Sparse event sleeves have enormous kurtosis (`E[z^4] = 82.45` for `EOM-1 ZF`, `39.89` for `OPS-1 H1`, vs `3.0` for Gaussian). Decomposing `beta_bar = 2.0046e-2`:
    - **Diagonal kurtosis noise (spurious):** `1.9618e-2` (**97.9% of `beta_bar`**).
    - **True off-diagonal correlation estimation variance:** `2 * (E[z_1^2 z_2^2] - r^2) / (N * T) = 4.2709e-4` (**2.1% of `beta_bar`**).
  - As a result, `shrunk_correlation` forces `shrinkage = 1.000` (setting `corr = 0`) for any pair with `|r| ≤ sqrt(2.005e-2) = 0.1416`, even though the true off-diagonal threshold is `sqrt(4.27e-4) = 0.0207`!
- **Changes a number?** **Not in Book v1** (`r = +0.0063 < 0.0207`, so even off-diagonal shrinkage gives `1.000`; furthermore, for `N = 2` with `w_i ∝ 1/sd_i`, Euler risk shares are identically `50/50` for *any* correlation `r > -1`). **Yes in future `N ≥ 3` books**: real correlations of `0.05–0.14` across sparse sleeves will be erroneously annihilated to `0.000`, understating portfolio risk and preventing the 20% risk cap from binding on correlated clusters.
- **Known-answer tests:** `test_book_audit.py::test_shrunk_correlation_diagonal_kurtosis_over_shrinks_sparse_sleeves` and `test_two_sleeve_inverse_vol_always_has_equal_risk_shares_for_any_corr`.
- **Fix:** Replace `ledoit_wolf(rows / sd)` in `shrunk_correlation` with a correlation-matrix shrinkage estimator (e.g., Schäfer & Strimmer 2005 / off-diagonal Ledoit-Wolf that excludes diagonal `i == j` terms from `beta_bar` since `S_ii ≡ 1`), or apply Ledoit-Wolf to unstandardized covariance (`shrinkage = 0.0856` on Book v1 raw P&L) and convert to correlation.

---

### F5 [HIGH — Sizing & Risk] — The USD 5k/day `"DV01 (USD)"` column understates per-order and peak multi-pair gross DV01, and exceeds `desk-v1` fitted sizes

- **Location:** `scripts/build_book_ledger.py:1046-1065`; `research/book/ledger.md:49-56`; `research/BOOK_2026-12-07.md:142-144`; `research/signals/EOM-1/FINAL.md:85`.
- **Observed vs expected:** The arithmetic in `usd_target()` is exact:
  - Dev: `mean = +0.076247 bp`, `$228.74/unit`, `21.8589 units`, `units × $3k = $65,577`, daily sd `$44,751`.
  - Val: `mean = +0.072486 bp`, `$217.46/unit`, `22.9931 units`, `units × $3k = $68,979`, daily sd `$60,856`.
  - However, labelling `units × $3,000` simply **`DV01 (USD)`** is operationally misleading because `OPS-1 H1` carries **2 legs per pair** and trades **up to 5 simultaneous pairs on one day** (validation distribution: 1 pair on 308 days, 2 on 47, 3 on 6, 4 on 3, 5 on 4; **zero same-day root netting**, `max_single_root = 5` concurrent hedge legs on the same contract):
    - **`EOM-1 ZF` per-order DV01** (weight `0.300`): `$19,668` (dev) / **`$20,689`** (val) — **nearly 2× the `desk-v1` fitted ceiling for ZF (`$11k`, `EOM-1/FINAL.md:85`)**.
    - **`OPS-1 H1` per-order DV01** (weight `0.700`): `$45,908` (dev) / **`$48,290`** (val) — **16× the `$3k` decision size** and well above the `desk-v1` fitted ceiling (`$11k–$20.5k`).
    - **`OPS-1 H1` single-pair gross DV01** (2 legs): `$91,817` (dev) / **`$96,580`** (val).
    - **`OPS-1 H1` peak 5-pair day gross DV01** (10 legs, 0 netting): **`$482,902`** (val), with **`$241,451` DV01 on a single hedge root** (plus `$20,689` on ZF when overlapping EOM-1 = **`$503.6k` peak gross book DV01**).
  - Note also that `PROCESS.md` section 3 requires any sized result to state per-order size, gross DV01 limit, and whether size lies inside the fitted cost table.
- **Changes a number?** **No** to `units` or `daily_sd_usd` (arithmetic is exact), **Yes** to the stated DV01 risk exposure (`$69k` allocation DV01 vs `$97k–$504k` gross DV01 and `$21k–$48k` per-order DV01 outside the fitted cost range).
- **Known-answer test:** `test_book_audit.py::test_usd_5k_arithmetic_vs_multi_leg_gross_dv01`.
- **Fix:** Rename `"DV01 (USD)"` to `"Allocation unit DV01 (USD)"` and add columns for max per-order DV01 per sleeve, peak daily gross DV01 (accounting for multi-leg/multi-pair days), and an explicit `"outside desk-v1 fitted range"` flag.

---

### F6 [HIGH — Evaluation Integrity] — Book v1 has no unrun historical holdout window left; `RUN_HOLDOUTS` is stale; spent-holdout aggregates show ~43%–69% decay

- **Location:** `src/ustalpha/book/ledger.py:31`; `research/BOOK_2026-12-07.md:60-63`, `136-145`; `research/signals/HOLDOUTS.md:19-22`.
- **Observed vs expected:**
  1. **No clean historical holdout exists for Book v1:** `BOOK_2026-12-07.md:60-62` states *"the combined book is then run once on windows that no admitted sleeve used for selection"*. However, `EOM-1 ZF`'s holdout (`2022-07-01..2026-10-31`) was already read in `EOM-1/FINAL.md`, and `OPS-1 H1`'s holdout (`2024-05-01..2026-11-20`) was already run in `OPS-1/FINAL.md`, while `2023-01..2024-04` is a QT gap with zero OPS-1 trades and spent EOM-1 ZF. Thus **zero clean historical sessions exist after 2022-06** for Book v1; only a forward paper ledger from `2026-12-08` onward is independent evidence.
  2. **Stale `RUN_HOLDOUTS`:** `src/ustalpha/book/ledger.py:31` still lists only the 7 pre-Dec-7 holdouts (`auc1, eom1, fomc1, seas1, ofi1, seas2, oni1`), omitting `ops1`, `emr1`, and `intra2` (all run 2026-12-07 per `HOLDOUTS.md #8-#10`). Consequently, `OPS-1 H1`, `OPS-1 R1`, and `EMR-1 H1` are missing from the `Spent holdouts` section of `ledger.md`.
  3. **Reused-holdout aggregate reality check (public aggregates only):**
     - `EOM-1 ZF` (`holdout_spent`, `2022-07..2026-10`, `1,121` sessions): mean `+0.07450 bp/day`, SR **`+0.64`**, NW t `+1.35` (down from `+0.1417 bp/day`, SR `+1.15` in val).
     - `OPS-1 H1` (`OPS-1/holdout/results.json`, `2024-05..2026-11`, `127` pairs × `+0.1393 bp` = `+17.69 bp` over ~650 CME sessions): **`~+0.0272 bp/day`** (down from `+0.0505 bp/day` in val), and **`0.000 bp/day`** during the 16-month `2023-01..2024-04` QT gap.
     - Combined at `0.300 / 0.700`: implied mean is **`~+0.041 bp/day` (`~$124/day/unit`)** during buybacks (**-43%** vs val `+0.0725 bp/day`, requiring ~40 units for USD 5k/day) and **`~+0.022 bp/day` (`~$67/day/unit`)** during QT gaps (**-69%** vs val).
- **Changes a number?** **Yes** to out-of-sample expectation and `Spent holdouts` coverage.
- **Fix:** Update `RUN_HOLDOUTS` in `src/ustalpha/book/ledger.py:31` to include `"ops1"`, `"emr1"`, `"intra2"`, and state explicitly in `BOOK_2026-12-07.md` section 7a that Book v1 has no unspent historical holdout and must be judged strictly on its forward ledger.

---

### F7 [MEDIUM-HIGH — Code Bug] — `sleeve_daily` reclassifies development trades exiting in 2019 as validation P&L (19 sleeves affected)

- **Location:** `src/ustalpha/book/ledger.py:198-220`; `scripts/build_book_ledger.py:986-988`.
- **Observed vs expected:** Many multi-day, weekly, and monthly studies define development/validation by **decision/entry date** (`configs/holdouts.toml`), so a trade decided in late December 2018 exits in January–March 2019 with `study_window == "development"`. `build_daily` drops `study_window` after filtering and `sleeve_daily` buckets every trade by the calendar window of its `exit_day`.
  - Auditing all 51 sleeves (`audit_boundary.py`) finds **19 sleeves** where daily-stream dev/val trade counts or P&L sums diverge from the study's own `study_window`:
    - **`EQS-1 H1`:** `book.csv` contains 3 `development` rows exiting in `2019-01..2019-03` (`+5.897 bp`) and **duplicate rows for `2019-02` and `2019-03`** (one `development` tranche, one `validation` tranche). `sleeve_daily` sums them together into `validation`, inflating `EQS-1 H1`'s validation mean from `+0.0313` to `+0.0373 bp` and lifting `val mean ex best 5` from `-0.00367` to `-0.00084 bp` (still negative, so it stays excluded, barely).
    - **`SEP-1 H1`:** moves `-23.85 bp` from dev into val (`29/14` → `28/15` trades).
    - **`TAIL-1 H1`:** moves `-14.78 bp` from dev into val.
    - **`INTL-1 H1`:** moves `+8.91 bp` from dev into val.
    - **`CARRY-1 H1`:** moves `-5.52 bp` from dev into val.
    - **`VOL-1 H1`:** moves `+5.02 bp` from dev into val.
    - **`SUP-1 H1`:** moves `+4.61 bp` from dev into val.
    - Also affected: `TSM-1 H1`, `FLY-1 H1`, `HLW-1 H1`, `EMR-1 H1`, `INV-1 H1`, `PFD-1 H1`, `COI-1 H1`, `CYCLE-1 H1`, `POL-1 H1`, `XMOM-1 H1`, `VVR-1 H1`, `SEAS-1 H1` (last three also affected by flat-row removal / rounding).
- **Changes a number?** **Yes** for 19 sleeves' dev/val means and ex-best-5; **does not change** the 2 admitted sleeves (`EOM-1 ZF` and `OPS-1 H1` have no boundary-straddling trades, and `EQS-1 H1` fails `val ex-best-5 > 0` under both). **Could wrongly admit or reject a borderline future sleeve.**
- **Known-answer test:** `test_book_audit.py::test_dev_to_val_boundary_straddle_reclassifies_dev_pnl_as_validation`.
- **Fix:** For admission stats (`sleeve_stats`), honor `study_window` (or exclude/flag boundary-straddling trades from validation) instead of silently re-attributing development-decided trades to validation.

---

### F8 [MEDIUM-HIGH — Risk Model & Look-Ahead] — Multi-year QE drought dilutes `OPS-1 H1`'s SD (overweighting it to 70%), and pooled dev+val SD leaks validation vol into validation weights

- **Location:** `scripts/build_book_ledger.py:1175`; `src/ustalpha/book/build.py:91-131`; `research/BOOK_2026-12-07.md:79-80`.
- **Observed vs expected:**
  1. **Drought-diluted inverse-vol weighting:** `OPS-1 H1` had **zero trades in 2015 and 2018** and only 6 tiny trades total across 2015–2018 (4+ years of QE drought = ~1,073 flat sessions), plus 130 flat sessions in H2 2022. Padding four empty years with zeros cuts its unconditional daily SD to `0.633 bp` (dev) and `0.767 bp` (pooled), compared to `0.889 bp` during active 2010–2014 QE, `0.991 bp` in val, and `1.516 bp` in 2020. As a result, `1/sd` allocates **70.0% weight to `OPS-1 H1`** and only **30.0% to `EOM-1 ZF`**, so realized risk shares are **never 50/50 in any live regime**:
     - Active QE dev (`2010-08..2014-10`, `n=1,090`): **38.8% EOM-1 ZF / 61.2% OPS-1 H1**.
     - QE drought dev (`2014-11..2018-12`, `n=1,073`): **99.9% EOM-1 ZF / 0.1% OPS-1 H1**.
     - Shared validation (`2019-01..2022-06`, `n=904`): **38.5% EOM-1 ZF / 61.5% OPS-1 H1** (and **~90% OPS-1 H1** during 2020!).
  2. **Look-ahead in validation weights:** `scripts/build_book_ledger.py:1175` computes `sd` over pooled `development + validation` and uses those weights to score `validation`. Recomputing with causal **development-only SD** shifts weights to **`0.2694 / 0.7306`** (even more weight on `OPS-1 H1` due to its 2015–2018 drought) and lowers validation Sharpe from **`+1.304` to `+1.276`** (`NW t +2.61 → +2.55`).
  3. **Full-coverage SD vs shared-session SD mismatch:** `build_book_ledger.py:1175` uses full-coverage SD (`3,103 / 3,197` sessions, including OPS-1 H1's 130 dead H2-2022 zeros), while `shrunk_correlation` uses the `3,067` shared sessions (`sd_shared = 1.742 / 0.783`, giving weights `0.310 / 0.690`, dev SR `+1.774`, val SR `+1.312`). On the `3,067` shared sessions, ledger weights yield realized risk shares of `47.6% / 52.4%` rather than `50.0% / 50.0%`.
- **Changes a number?** **Yes** (`-0.028` val SR for causal dev-only weights; severe regime risk imbalance `61%–90%` vs stated `50%`).
- **Known-answer test:** `test_book_audit.py::test_drought_dilutes_unconditional_sd_and_skews_active_regime_risk_share`.
- **Fix:** For historical validation backtests of the book, estimate weights strictly on development (or causal trailing vol per `PROCESS.md` section 9); for intermittent regime-dependent sleeves like `OPS-1 H1`, size by active-regime or trailing active volatility rather than multi-year drought-diluted unconditional SD.

---

### F9 [MEDIUM — Admission Loophole] — Pooled `year_share ≤ 40%` masks 85.8% single-year validation dominance in `OPS-1 H1` (and 43.1% in Book v1)

- **Location:** `scripts/build_book_ledger.py:1138`, `1145`; `src/ustalpha/book/ledger.py:244-259`, `400-402`.
- **Observed vs expected:** `BOOK_2026-12-07.md:57-58` requires *"not more than 40% of the net from one year."* The implementation checks this only on **pooled dev+val** (`13` years), allowing a sleeve to earn almost all of its validation net in a single year while losing in the others:
  - **`OPS-1 H1`:** 2019 `-8.55 bp`, 2020 `+16.09 bp`, **2021 `+44.75 bp` (`85.8%` of validation net)**, 2022 `-0.12 bp`. Pooled share is `44.75 / 150.51 = 29.7% ≤ 40%`, so it passes!
  - Same pooling masks `OFI-1b` (`106.8%` val in 2019 vs `31.0%` pooled), `EQS-1 H1` (`69.6%` val in 2020 vs `29.8%` pooled), `AUC-1` (`59.5%` val in 2019 vs `19.7%` pooled), and `SUP-1 H1` (`69.9%` dev in 2011 and `48.7%` val in 2022 vs `31.6%` pooled).
  - **Book v1 itself** gets **43.1%** of its validation net from 2021 (`+32.31 / +74.95 bp`; `2019: +6.40`, `2020: +24.54`, `2021: +32.31`, `2022: +11.70`).
- **Changes a number?** **Yes** if enforced per window (or capped at e.g. `≤ 60%` in validation): `OPS-1 H1` would fail admission.
- **Known-answer test:** `test_book_audit.py::test_pooled_year_share_masks_single_year_validation_dominance`.
- **Fix:** Add a separate per-window year-share check (e.g., `dev_year_share <= 0.40` and `val_year_share <= 0.50` or `0.60`, since validation is 4 years where a uniform year is 25%).

---

### F10 [MEDIUM — Coverage Artifact] — Asymmetric single-sleeve coverage in `book_pnl` and `start = min(entry_day)` truncation shift Book v1 dev SR `+0.04` and val SR `-0.09`

- **Location:** `scripts/build_book_ledger.py:984-985`; `src/ustalpha/book/build.py:134-145`.
- **Observed vs expected:**
  1. `build_daily` (`build_book_ledger.py:984`) starts every non-panel sleeve on `trades["entry_day"].min()` rather than `ws.development[0]`. This truncates `13` early June 2010 sessions from `EOM-1 ZF` (`2,199` dev sessions vs `EOM-1` ZN's `2,212` from `combo1`), `10` early August 2010 sessions from `OPS-1 H1`, and up to `1,029` sessions from `FLY-1 H1`. (Also `EOM-1` ZN in `combo1` is missing 4 Feb 2020 sessions `2020-02-25..28` present in `EOM-1 ZF`: `900` vs `904` val sessions.)
  2. `book_pnl` (`build.py:134-145`) keeps every session where *at least one* sleeve is covered, filling uncovered sleeves with `0.0`:
     - **Development (`2010-06-25..2010-08-13`, 36 sessions):** Only `EOM-1 ZF` is covered (`OPS-1 H1` starts `2010-08-16`). Those two strong June/July 2010 month-ends earn **`+10.06 bp` = 6.0% of the entire 8.5-year development book net**, inflating dev SR from **`+1.730` (`2,163` both-covered sessions)** to **`+1.774` (`2,199` sessions)**!
     - **Validation (`2022-07-01..2022-12-30`, 130 sessions):** `EOM-1 ZF` is already in its holdout (`NaN → 0.0`), while `OPS-1 H1` has **zero trades and zero P&L** (QE ended `2022-03-09`). Appending 130 pure-zero sessions **lowers** book validation mean by 12.6% (`+0.0829 → +0.0725 bp`), lowers validation SR from **`+1.396` (`904` both-covered sessions)** to **`+1.304` (`1,034` sessions)**, and inflates validation USD 5k units from `20.1` to `23.0` (while NW t is unchanged: `2.6125` vs `2.6099`).
- **Changes a number?** **Yes:** both-covered book is dev SR `+1.73` / val SR `+1.40` (vs committed `+1.77 / +1.30`).
- **Known-answer test:** `test_book_audit.py::test_single_sleeve_tail_zeros_distort_book_sharpe_and_units`.
- **Fix:** Align sleeve coverage to the full declared `[window]` span (unless burn-in is required, which should be explicit), and report both-covered book stats beside union-covered stats whenever sleeves have mismatched validation end dates (`2022-06-30` vs `2022-12-31`).

---

### F11 [LOW-MEDIUM — Reporting & Hygiene Bugs]

1. **Wrong reconciliation target for `EOM-1 ZF` (`scripts/build_book_ledger.py:698-701`; `ledger.md:258`):**
   - `eom1_zf_sleeve` compares its tick-v1 replay (`dev +3.0283`, `val +2.9552`, `n = 103 / 41`) against `EOM-1/codex/results.json["round2_refinement"]` (`+2.2395 / +2.1482`), which is **Codex's ZB 3-day** proposal — NOT ZF 3-day! The actual ZF 3-day proposal is in `EOM-1/grok/results.json["round2_refinement"]`, whose published numbers (`+3.028327 / +2.955187`) match the replay to **0.0000 bp**. Fix: read `EOM-1/grok/results.json`.
2. **Omitted `PROCESS.md` section 9 correlations in `ledger.md` (`scripts/build_book_ledger.py:1192-1194` vs `1428-1437`):**
   - `PROCESS.md` section 9 requires every combination report to show correlation on **both-active days** and on the **top 5% of volatility days** beside the full-sample number.
   - `build_book_ledger.py:1192` computes `admitted_correlation_both_active` (`+0.0497` on 253 joint-active sessions; `+0.1054` in dev, `-0.0227` in val) and writes it to `ledger.json`, but `render_markdown()` never renders it in `ledger.md`. Top-5% volatility-day correlation (`-0.0535` on 154 top cross-sleeve intraday-move days) is neither computed nor rendered. Fix: render both in `ledger.md`.
3. **Suppressed correlation failure in `admit()` (`src/ustalpha/book/ledger.py:445`):**
   - `if not failed and worst is not None and worst >= limits.max_corr:` skips appending the correlation failure whenever any standalone check failed. None of the 49 rejected sleeves had a suppressed `corr >= 0.30` in v1, so no ledger row changed, but the diagnostic table becomes incomplete if a future rejected sleeve also duplicates an admitted one. Known-answer test: `test_book_audit.py::test_admit_suppresses_corr_failure_when_standalone_check_fails`. Fix: remove `not failed and`.
4. **Incomplete signal inventory in `SKIPPED` (`scripts/build_book_ledger.py:871-915`):**
   - The script docstring promises coverage of every signal in `registry.toml` and `in_study.toml`, yet `FPUT-1` and `INTRA-2` (both in `in_study.toml`; `INTRA-2` already ran and failed Holdout A per `HOLDOUTS.md #10`) are neither built nor listed in `SKIPPED`. Fix: add `FPUT-1` and `INTRA-2` to `SKIPPED`.
5. **Minor calendar & display notes (no bug, conservative):**
   - `cme_sessions()` averages ~258.2 sessions/year (including ~6 Globex holiday half-sessions/year). This explains why `EOM-1 ZF` has `421` active sessions for 103 3-day trades (rather than `412 = 4 × 103`: 9 holiday half-sessions fall inside `E-3..E`) and why `sqrt(252)` daily Sharpe is ~1.2% more conservative than a 252-day calendar.
   - Zero-padding monthly/event P&L into daily sessions adds `(1 - p) * m^2` to daily variance and increases NW lag (`7` vs `4`), which explains why `EOM-1 ZF`'s daily Sharpe/NW t (`1.39 / 4.20` dev, `1.15 / 2.20` val) are ~8% below its monthly `desk_cost_decision.json` Sharpe/NW t (`1.51 / 4.53` dev, `1.23 / 2.53` val) — conservative, verified by `test_nw_t_zero_padding_deflates_sparse_monthly_t_and_sharpe`.
   - `VVR-1 H1` prints `dev t = +1.00` in `ledger.md:94` while failing `dev NW t >= 1`; exact value is `0.996208 < 1.0` (correct check, rounding display quirk).

---

## Direct Point-by-Point Reconciliation Against the 6 Brief Questions

### 1. Stream Fidelity & Reconciliation (`EOM-1 ZF` and `OPS-1 H1`)

| Sleeve & Window | Source Study (`FINAL.md` / `desk_cost_decision.json` / `claude_r2`) | Ledger Daily Stream (`daily_streams.parquet`, recomputed) | Exact Match? |
|---|---|---|---|
| **EOM-1 ZF** dev | `103` mo, `+3.1993 bp/mo` (desk-v1), mo NW t `+4.53`, mo SR `+1.51` | `2,199` sess (`421` act, `103` tr), `+0.14985 bp/day` (`sum/103 = +3.199274`, diff `0.00e+00`), dy NW t `+4.20` (lag 7), dy SR `+1.39` | **Yes** (per-trade exact `0.00e+00`; daily NW t/SR lower by ~8% due to zero-padding & 258-day calendar; Codex ZB reconciliation bug in F11.1) |
| **EOM-1 ZF** val | `41` mo, `+3.1241 bp/mo` (desk-v1), mo NW t `+2.53`, mo SR `+1.23` | `904` sess (`168` act, `41` tr), `+0.14169 bp/day` (`sum/41 = +3.124070`, diff `0.00e+00`), dy NW t `+2.20` (lag 6), dy SR `+1.15` | **Yes** |
| **EOM-1 ZF** holdout | `52` mo, `+1.6061 bp/mo` (desk-v1; `+1.41` tick-v1 in FINAL), mo NW t `+1.38` | `1,121` sess (`210` act, `52` tr), `+0.07450 bp/day` (`sum/52 = +1.606126`, diff `0.00e+00`), dy NW t `+1.35`, dy SR `+0.64` | **Yes** |
| **OPS-1 H1** dev | `532` pairs (`764` op days), `+0.184815 bp/pair`, op-day NW t `+3.65` (lag 6), SR `+1.16` | `2,163` sess (`846` act, `532` tr), `+0.04546 bp/day` (`sum/532 = +0.184814`, diff `1e-6`), dy NW t `+3.52` (lag 7), dy SR `+1.14` | **Yes** (4 orders/pair at USD 3k DV01/leg verified in `build_book_ledger.py:601` & synthetic test; dev/val NW t slightly lower on all CME sessions vs op days) |
| **OPS-1 H1** val | `452` pairs (`405` op days), `+0.115453 bp/pair`, op-day NW t `+1.67` (lag 5), SR `+0.82` | `1,034` sess (`525` act, `452` tr), `+0.05047 bp/day` (`sum/452 = +0.115453`, diff `0.00e+00`), dy NW t `+1.60` (lag 6), dy SR `+0.81` | **Yes** (subject to F2 March-April 2020 schedule caveat) |

- **Other 49 sleeves:** All 51 sleeves reproduce `ledger.json` with 0 mismatches; all 7 `combo1` sleeves match `combo1/daily_pnl.parquet` to `0.00e+00`. However, **19 multi-day/monthly sleeves** have dev→val boundary straddling (F7).

### 2. Admission Rule Audit (All 51 Sleeves)

- Mechanical execution of `admit()` matches `ledger.json` with **0 mismatches**; all pairs have `≥ 500` shared sessions (above the `250` minimum).
- **Sleeves arguably wrongly admitted:**
  - **`OPS-1 H1` (#6):** Smuggles 70% of its dev+val net from rejected `OPS-1 R1` (F1), relies on `85.8%` of validation net from 2021 masked by pooled year-share (F9), and gets `39.0%` of validation net from daily-announced March-April 2020 schedules (F2).
  - **`EOM-1 ZF` (#2):** Round-2 refinement marked `preregistered=True` despite being chosen after round-1 validation and merged with validation numbers visible (F3).
- **Sleeves among the 49 not admitted that warrant review:**
  - **`EOM-1` (ZN, #4):** Blocked *only* by `+0.97` correlation with `EOM-1 ZF`; would be admitted if `EOM-1 ZF` is marked `preregistered=False` (F3).
  - **`AUC-1` (#12):** Excluded *only* by family holdout via `AUC-1b` (judgement call already disclosed with sensitivity in `ledger.md:61-62`: `+AUC-1` gives dev SR `+1.90`, val SR `+1.43`; note `AUC-1` also has `59.5%` validation year share in 2019).
  - **`EQS-1 H1` (#16):** Failed *only* `val mean ex best 5 > 0` (`-0.00084 bp`); fixing the F7 dev→val bleed makes it *worse* (`-0.00367 bp`), so it was **correctly excluded**.
  - **`SUP-1 H1` (#23):** Failed *only* `corr < 0.30` (`+0.317` with `EOM-1 ZF`, `+0.349` with `EOM-1`, both booked on month-end `E`, `+0.306` on 139 joint-exit days); also has `69.9%` dev and `48.7%` val year shares (masked by `31.6%` pooled), so it was **correctly excluded**.
  - **`OFI-1b` (#3):** Failed `val mean ex best 5 > 0` (`-0.0119 bp`, and `106.8%` val year share in 2019) — **correctly excluded**.
  - **`OPS-1 R1` (#1), `AUC-1b` (#8), `LIQ-1 H1` (#13), `ONI-1 H1` (#15):** Failed holdout — **correctly excluded**.
  - **`SEAS-1c` (#10):** Mined from 8,598 rules after holdout — **correctly excluded**.
  - Remaining 39 sleeves all fail ≥ 2 standalone checks — **correctly excluded**.

### 3. Look-Ahead, Selection Leaks & Double Use of Trades

- **Zero forbidden-window leaks** in `daily_streams.parquet` (0 rows overlapping any unrun holdout/forward/seen window across all 51 sleeves).
- **Identified leaks / double-use issues:**
  1. `OPS-1 H1` double-uses 100% of rejected `OPS-1 R1`'s dev+val UB trades (F1).
  2. `OPS-1 H1` March-April 2020 entry before daily-announced schedule (F2).
  3. `EOM-1 ZF` round-2 merge performed with validation numbers on the table (F3).
  4. Book validation evaluated using pooled dev+val SD weights (F8: `-0.028` val SR when fixed to dev-only SD).
  5. Dev→val boundary trade reclassification in 19 sleeves (F7).

### 4. Optimizer, Ledoit-Wolf, Weights, Correlation & Leave-One-Out

- **Ledoit-Wolf `1.000`:** Exact match to `sklearn` on standardized `T = 3,067` shared sessions (`r = +0.006289`, `delta = 3.955e-5`, `beta_bar = 2.005e-2`), harmless for Book v1 (`N=2`), but exposes a severe diagonal-kurtosis over-shrinkage bug (`97.9%` of `beta_bar` from `E[z^4]`) that will break future `N ≥ 3` books (F4).
- **Equal-risk weights `0.300 / 0.700`:** Recomputed exactly from full-coverage pooled SDs (`1.790607` vs `0.767149` → `0.29993 / 0.70007`, risk share `0.500 / 0.500`); 20% cap correctly marked infeasible for `N = 2`. Realized regime risk shares are severely imbalanced (`61%–90%` OPS-1 H1 during QE, `99.9%` EOM-1 ZF during QT) due to drought-diluted SD (F8).
- **Correlation & Leave-One-Out tables:** All values match `ledger.json` and `ledger.md` to 4 decimals (`corr = +0.006` all-shared; `+0.050` both-active on 253 sessions, omitted from `ledger.md`, F11.2; `-0.054` top-5% vol days).

### 5. "What It Takes to Reach USD 5k a Day" Arithmetic

- `ledger.md:53-56` arithmetic (`21.9` / `23.0` units; `$65,577` / `$68,979` allocation DV01; `$44,751` / `$60,856` daily sd) and `BOOK_2026-12-07.md` section 1 tables (`SR 2.0/2.5/3.0` sd & worst day; breadth `N = 25/13/7/34/9/15` and `s/sqrt(r)` caps) are **arithmetically exact**.
- Operationally, `"DV01 (USD)"` understates actual exposure: `EOM-1 ZF` needs `$20.7k`/order (vs `$11k` fitted ceiling) and `OPS-1 H1` needs `$48.3k`/order, `$96.6k`/pair gross, and **`$482.9k` peak gross DV01** on 5-pair QE days (F5). At spent-holdout realized means, USD 5k/day would require **~40+ units** (`~$840k+` peak gross DV01).

### 6. Optimism Beyond the Stated Selection Caveat

Beyond the acknowledged selection optimism on dev+val, six additional upward biases/fragilities affect the `+1.77 / +1.30` headline:
1. **Rejected-subset reliance (F1):** `70%` of OPS-1 H1's dev+val net comes from UB pairs that lost money in the holdout (`-0.49` dev SR, `-0.39` val SR if stripped).
2. **Schedule look-ahead in March-April 2020 (F2):** `-0.13` val SR if removed.
3. **Round-2 refinement selection over pre-registered ZN (F3):** `-0.09` dev SR, `-0.09` val SR.
4. **Pooled dev+val weight look-ahead (F8):** `-0.03` val SR.
5. **Early-2010 single-sleeve development tail (F10):** `+0.04` dev SR (`6.0%` of dev net earned in 36 sessions before OPS-1 H1 starts), partially offset by the conservative `-0.09` val SR from 130 dead zero sessions in H2 2022.
6. **Regime fragility & spent holdout (F6, F9):** `43.1%` of Book v1 validation net sits in one year (2021), OPS-1 H1 goes completely dormant during QT (`2015–2018`, `2023–2024`), and spent-holdout public aggregates imply ~43%–69% lower daily dollar mean.

---

## Quant Code Review Checklist

| Area | Status | Evidence |
|---|---|---|
| Scope, clocks, units & sign conventions | **Pass with caveats** | UTC/NY clocks audited in `study.py` files; yield bp / USD 3k DV01 verified; multi-pair gross DV01 mislabelled as allocation DV01 (F5). |
| AST scan & call-path trace | **Pass** | `qcr.py scan` on `src/ustalpha/book` and `scripts/build_book_ledger.py`: 61 leads inspected, 0 scan errors; `QCR104` flagged unwindowed `sd`/`corr` (F8) and `QCR304` flagged `fillna(0.0)` (F10). |
| Forbidden-window / holdout isolation | **Pass (with stale list)** | 0 admission rows touch any unrun holdout/forward window across 51 sleeves; `RUN_HOLDOUTS` stale for `ops1`/`emr1`/`intra2` (F6). |
| Window boundary & causality | **Fail (F2, F7, F8)** | 19 sleeves leak final dev trade into val via `exit_day` bucketing (F7); OPS-1 H1 March-April 2020 schedule caveat (F2); dev+val pooled SD in val weights (F8). |
| Numerics, costing & optimizer math | **Fail for N ≥ 3 (F4)** | Exact reproduction on Book v1 (`0.00e+00` diff), 11 synthetic known-answer tests pass; `shrunk_correlation` diagonal kurtosis bug affects future `N ≥ 3` books (F4). |
| Reporting & governance completeness | **Fail (F1, F3, F11)** | `EOM-1 ZF` Codex ZB reconciliation bug (F11.1); both-active & top-5% vol correlations omitted from `ledger.md` (F11.2); `FPUT-1`/`INTRA-2` missing from `SKIPPED` (F11.4). |

## Unresolved Assumptions & Gaps

1. **Private `desk-v1` cost function and raw study extracts were not available in this workspace.** Stream-level costing (`gross_bp - 2*c` for EOM-1 ZF, `gross_bp - 4*c` for OPS-1 H1) was verified by code inspection, exact reconciliation of `daily_streams.parquet` against `EOM-1/desk_cost_decision.json` and `OPS-1/claude_r2/results.json`, and synthetic known-answer tests with a `0.01 bp` order cost, but `scripts/build_book_ledger.py` was not re-executed end-to-end.
2. **Minute-level netting was not audited** (no minute-level positions exist in the review data); `ledger.md:29` conservatively charges full cost on all 253 jointly-active sessions.
3. **Combined spent-holdout Sharpe of `{EOM-1 ZF, OPS-1 H1}` in `2024-05..2026-10` could not be computed directly** because `OPS-1/holdout/results.json` omits per-pair `net_desk_bp` (for cost privacy), so Section F6 reports the exact aggregate implied mean rather than a daily realized holdout SD/Sharpe.
