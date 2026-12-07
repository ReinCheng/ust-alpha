# Hostile Review of Book Ledger Daily Mark-to-Market (`mtm`)

**Reviewer:** Antigravity (Gemini)
**Date:** 2026-12-07
**Scope:** `research/book/mtm/REPORT.md`, `src/ustalpha/book/mtm.py`, `src/ustalpha/book/mtm_replay.py`, `src/ustalpha/book/mtm_sources.py`, `scripts/build_book_ledger.py` (`--mtm-report` and integration paths), `tests/book/test_book_mtm.py`, and committed study scripts/outputs under `research/signals/`
**Verification run:** `uv run --locked python -m pytest -q tests/book/test_book_mtm.py` (6/6 passed), `qcr.py scan` on the 4 Python files (57 leads inspected, 0 scan errors), plus independent synthetic known-answer tests and committed CSV/JSON cross-checks. Local vendor extracts (`data/`) are not present in this worktree, so full `--mtm-report` re-execution against raw extracts was not run.
**Privacy compliance:** No desk cost parameters, per-order desk cost values, raw prices, or daily P&L series appear anywhere in this review.

---

## Executive Summary

The MTM implementation is clean, well-typed, and genuinely resolves the core v1.1 R1 blind spot for same-convention sleeves: 15:00 NY `14:59`-bar marks are causal across DST, signs and durations match all 34 replayed sleeves' original studies, and fail-closed sleeve fallback prevents partial corruption. **However, the MTM view cannot yet replace exit-day booking for book risk as implemented.** Three blocking issues (`M1`–`M3`) and six material/minor issues (`M4`–`M9`) distort overlap correlations, admission denominators, mixed-sleeve risk, and reconciliation rigor.

---

## Numbered Findings

### M1 [Blocker] — `both_active` correlations include non-overlapping 15:00-entry sessions (`E-3`) and flat-weight months (`VVR-1`), attenuating `EOM-1 vs AUC-1` (`-0.0893`)

- **Evidence:**
  - `src/ustalpha/book/ledger.py:216-221` (`open_trades` marks `[entry_day, exit_day]` inclusive)
  - `src/ustalpha/book/mtm_replay.py:544-547` (`book["active"]` set from `open_.gt(0)`)
  - `src/ustalpha/book/mtm_sources.py:184-185` (`if leg.entry.minute >= CLOSE_MINUTE: prices.iloc[0] = np.nan`)
  - `src/ustalpha/book/mtm.py:86-87` (`net.iloc[0] -= cost_bp / 2`)
  - `scripts/build_book_ledger.py:1382-1383, 1476-1479` (`_pair_correlations`)
  - `research/book/mtm/REPORT.md:5, 183, 190` (`EOM-1 vs AUC-1` both-active `-0.0893` on `196` sessions)
- **What goes wrong:**
  1. For any 15:00-entry sleeve (`EOM-1`, `FOMC-1 H1`, `AUC-2`, `OPS-1`, `REF-1`, `ANN-1`, `SEAS-3`, `SEP-1`, `ROLL-2`, `RREV-1`, `FPUT-1`, `VOL-1`, `PFD-1`, `MMOM-1`, and all 12 `_RELATIVE` sleeves), the MTM `gross_bp` on `entry_day` is identically `0.0` (zero pre-15:00 market exposure) and `net_bp` is a deterministic constant (`-cost_bp / 2`).
  2. Cross-checking `research/signals/EOM-1/claude/events_zn.csv` against `research/signals/AUC-1/claude/events_p.csv` on `cme_sessions()`: **61 of 188** overlapping auction sessions (**32.4%**: 37 five-year and 24 seven-year auctions; `196` total once `eom1.sessions()` early-close shifts are included) fall on `E-3`, **127** fall on `E-2`/`E-1`, and **0** fall on `E`. Because `AUC-1` trades `10:00..14:00` NY and closes **one full hour before `EOM-1` opens at `15:00` NY**, those ~61+ `E-3` sessions have **zero overlapping risk** yet make up roughly one-third of the `196` `both_active` observations.
  3. Mathematically, appending $n_0 \approx 61$ zero-variance `E-3` rows ($X \equiv -c/2$) to $n_1 \approx 127$ genuinely overlapping rows attenuates $|r|$ by $\sim \sqrt{n_1 / (n_1 + n_0)} \approx 0.82\times$ and injects a mean-shift term proportional to $-(\bar{X}_{\text{live}} + c/2)(\bar{Y}_{\text{E-3}} - \bar{Y}_{\text{live}})$ (in `AUC-1`, `events_p.csv` mean net is `-0.271 bp` on `E-3` vs `-0.174 bp` on `E-2`/`E-1`). The same bias hits every pair where Sleeve A enters at 15:00 on a day Sleeve B exits at or before 15:00 (or both enter at 15:00 with correlated negative fees `(-c_A/2, -c_B/2)`).
  4. In `VVR-1 H1`, **11 flat months** (`w == 0.0`, `gross_bp == 0.0`, `net_bp < 0` from closing cost) survive `scripts/build_book_ledger.py:1575` (`~(net_bp == 0 & gross_bp == 0)`) and remain marked `active = True` (and `open_trades = 1`) for ~230 completely flat sessions.
- **Fix & test:**
  - Separate **position-exposure activity** (sessions on which the sleeve carries pre-15:00 price exposure: `(entry_day, exit_day]` when `entry.minute >= CLOSE_MINUTE`, `[entry_day, exit_day]` when `entry.minute < CLOSE_MINUTE`, and `False` when held weight is `0`) from **fill-day activity** (`open_trades` for order/DV01 sizing), and compute `both_active` correlations on exposure-active sessions only.
  - Add a known-answer test in `tests/book/test_book_mtm.py` verifying that a 15:00-entry multi-day sleeve (`E-3..E`) and a `10:00..14:00` same-day sleeve overlapping only on `E-3` have `0` exposure-overlap sessions (and that a `w == 0` closing-fee row contributes `0` exposure-active sessions).

---

### M2 [Blocker] — Six exit-booked sleeves (two unnecessarily excluded) plus four exit-booked spent holdouts break cross-sleeve correlations and `EOM-1` holdout comparability

- **Evidence:**
  - `src/ustalpha/book/mtm_replay.py:68-77` (`_NO_REPLAY` excludes `EQS-1 H1`, `STIR-1 H1/H2/H3`, `XMOM-1 H1`, `ZQ-1 H1`)
  - `src/ustalpha/book/mtm_replay.py:499-504` (`live = trades["study_window"].isin(ADMISSION_WINDOWS)` leaves all `"holdout"` rows exit-booked)
  - `scripts/build_book_ledger.py:443-446` (`EQS-1` reads aggregate `book.csv`), `591` (`XMOM-1` passes `gcol=None`), `1688-1690` (`--mtm-report` exits without building ledger/book/sizing outputs)
  - `research/book/mtm/REPORT.md:27-29, 31-32, 50-52, 58-59, 198, 229, 237-238`
- **What goes wrong:**
  1. **Mixed-booking correlation collapse:** Pairing an MTM sleeve (`EOM-1`) with an exit-booked multi-month sleeve (`ZQ-1`, `EQS-1`, `STIR-1`, `XMOM-1`) aligns the exit-booked sleeve's entire 1–6 month P&L against only the *final day* (`E-1 → E`) of `EOM-1`'s hold, while booking `0.0` on all earlier overlapping sessions. In `REPORT.md`, `EOM-1 vs ZQ-1 H1` `both_active` collapses from `+0.0556` to **`+0.0000`** (`REPORT.md:238`), `EQS-1 H1` from `+0.2171` to `+0.0606` (`REPORT.md:198`), and `STIR-1 H1` from `-0.1198` to `-0.0561` (`REPORT.md:229`).
  2. **Two of the six exclusions are input omissions, not missing data:**
     - `XMOM-1 H1` (`mtm_replay.py:75`): `research/signals/XMOM-1/claude/results.json` already contains both `H1_w` and `zf_long_gross_bp` on every month (`55` non-zero-weight months; `7` additional rows have `H1_w == 0` with closing cost), so `H1_gross_bp = H1_w * zf_long_gross_bp` is immediately available alongside REB-1's 1-minute ZF bars; `build_book_ledger.py:591` simply passed `gcol = None`.
     - `EQS-1 H1` (`mtm_replay.py:69-70`): `research/signals/EQS-1/claude/events.csv` (committed beside `book.csv`) already stores every per-tranche `root`, `contract`, `entry_session`, `exit_session`, `entry_src`, `exit_src`, `q_units`, `gross_bp`, `cost_bp`, and `net_bp`, and `eqs1` contains 1-minute GE/SR3 bars (same class as `SEP-1`). `build_book_ledger.py:443` read the monthly aggregate `book.csv` instead.
     - `STIR-1 H1/H2/H3` and `ZQ-1 H1` genuinely lack 1-minute bars (`src/ustalpha/studies/stir1.py:4-5`, `zq1.py:4-5`), but both extracts do contain daily CME settlements (`settle.parquet`) for every contract/date. Leaving `ZQ-1` (6-month holds, Val worst day `-134.56 bp`) on exit booking severely distorts any book containing it.
  3. **Admitted-sleeve holdout mismatch:** For `EOM-1` (the sole admitted sleeve), `52` spent-holdout rows (`2022-07..2026-10`) remain exit-booked (`REPORT.md:27`) while dev/val are MTM. Replacing exit-day booking without marking `holdout_spent` would compare MTM validation (`SR +1.15`, `sd 1.69`) against exit-booked `holdout_spent` (`SR +0.49`), which is apples-to-oranges.
- **Fix & test:**
  - Populate `XMOM-1 H1` gross as `H1_w * zf_long_gross_bp` in `build_book_ledger.py:591` and replay `EQS-1 H1` from `EQS-1/claude/events.csv` (reconciling monthly sums to `book.csv`).
  - Either add an explicit settlement-marked MTM path (clearly flagged) for `STIR-1`/`ZQ-1` from `settle.parquet` or refuse to compute mixed MTM-vs-exit correlations without flagging them as convention-mismatched.
  - Extend MTM replay to the 4 spent-holdout streams (`EOM-1`, `EOM-1 ZF`, `FOMC-1 H1`, `FOMC-1 H1-ZT`) using the holdout extracts before switching the production ledger.

---

### M3 [Blocker] — `_apply()` inflates `admission` session counts on straddling trades (diluting means across 9 sleeves) and leaves `n_trades` stale on revised exit dates

- **Evidence:**
  - `src/ustalpha/book/mtm_replay.py:478-485` (`_apply` appends `extra = move.index.difference(base.index)` with zero rows into `admission`)
  - `src/ustalpha/book/mtm.py:105-111` (`apply_booking_delta` updates only `gross_bp` and `net_bp`, leaving `n_trades` unchanged)
  - `src/ustalpha/book/mtm_replay.py:540-550` (`replay_sleeve` updates `active` and `open`, never `n_trades`)
  - `research/book/mtm/REPORT.md:134-135, 146, 150, 157, 167, 173, 175-176` (9 sleeves whose `Dev mean` or `Val mean` changed)
- **What goes wrong:**
  1. Under exit booking (`study_window_daily`, `ledger.py:277`), a trade straddling `2018-12-31` added only **1** out-of-span session (`exit_day`) to its study window. Under MTM, `_apply()` (`mtm_replay.py:478-482`) appends **every intermediate holding session** of the straddling trade into that study window: **+54 extra sessions** for `SEP-1 H1` dev (`+3.0%` denominator), **+21** for `COI-1`/`CYCLE-1`/`SUP-1`/`POL-1`/`VOL-1` dev, **+15** for `PFD-1` dev, **+10** for `MMOM-1` val (row 90 enters `2018-12-17` with `window="validation"`), and **+2** for `TSM-1`/`INTL-1`/`FLY-1`/`CARRY-1` dev.
  2. Exact denominator arithmetic reproduces every changed mean in `REPORT.md` (total P&L is invariant, only `sessions` grew): e.g., `COI-1` dev `+0.1241 × 2214/2235 = +0.1229`, `CYCLE-1` dev `-0.1157 × 2214/2235 = -0.1146`, `SUP-1` dev `+0.0471 × 2214/2235 = +0.0467`, `MMOM-1` val `-0.1587 × 1034/1044 = -0.1572`, `SEP-1` dev `+0.0049 × 1810/1864 = +0.0048`. Because `REPORT.md` omits session counts in `Values used by the checks`, this denominator inflation reads as a P&L change and duplicates up to 55 calendar dates across both windows in `admission` (confirmed by synthetic test: 1 straddling trade grew dev `sessions` `9 → 20` and diluted dev mean `1.0667 → 0.4800` at identical total net `9.6000`).
  3. On the **13** rows where MTM recovers a shifted exit date (`COI-1`: 7 rows where `zn_fill != decision`, shifting 7 entries and 7 preceding exits; `VVR-1`: 6 inferred exits), `apply_booking_delta` (`mtm.py:111`) moves P&L to the recovered dates and `replay_sleeve` updates `active`, but **`n_trades` is never updated** — leaving `n_trades = 1` on flat zero-P&L old dates and `n_trades = 0` on actual exit dates (confirmed by synthetic test).
- **Fix & test:**
  - Decide explicitly how straddling MTM days are counted in `admission` (either divide by the fixed calendar session count of the window while summing study-window P&L, or book `admission` on calendar-window MTM sessions when moving to MTM — noting that `book` already books MTM by calendar session!). Report `sessions before → after` in `REPORT.md` if session counts can differ.
  - Recompute `n_trades` from `actual` (grouping by revised `exit_day`) alongside `active` in `replay_sleeve` (`mtm_replay.py:544-547`).
  - Add unit tests asserting (a) `n_trades` moves to `revised_exit_day` when dates are recovered, and (b) `admission` session count matches the declared denominator invariant on straddling trades.

---

### M4 [Material] — Reconciliation blind spots: `fixed_gross` telescoping leaves intermediate marks unverified on 21/34 sleeves, while unconditioned `weight_rounding_bp` grants up to `0.041 bp` (`76×` gross precision) even on exact integer weights

- **Evidence:**
  - `src/ustalpha/book/mtm.py:36-52` (`fixed_gross`), `77-83` (`reconcile_trade` checks only `abs(legacy.gross_bp - math.fsum(gross)) <= rounding_bp + 1e-9` and adds `residual_bp` to `booked.iloc[-1]`)
  - `src/ustalpha/book/mtm_replay.py:57-67` (`_GROSS_ROUNDING_BP`), `156-158` (`_held_returns`), `267` (`_mmom_path`)
  - `research/book/mtm/REPORT.md:15, 24-25, 35, 42, 53-54` (largest raw diffs up to `0.0243 bp` on `COI-1`, `0.0205 bp` on `CYCLE-1`, `0.0186 bp` on `TAIL-1`, `0.0176 bp` on `INTL-1`/`POL-1`, `0.0105 bp` on `SUP-1`)
- **What goes wrong:**
  1. **Telescoping blind spot:** For all **21** `fixed_gross`-based sleeves (`EOM-1`, `EOM-1 ZF`, `FOMC-1 H1`, `FOMC-1 H1-ZT`, `AUC-2`, `OPS-1`×3, `SEP-1`, `ANN-1`, `SEAS-3`, `REF-1`, `ATT-1`×2, `EMR-1`, `SPK-1`×2, `FPUT-1`, `VOL-1`, `ROLL-2`, `RREV-1`), $\sum_{t=0}^{T} (c_t - c_{t-1}) s \equiv (c_T - c_{-1}) s$. Any error in intermediate marks (wrong bar clock, look-ahead, wrong timezone, stale quote, or arbitrary corruption) cancels to `0.0` in the sum and passes `reconcile_trade` with `error_bp = 0.0` (verified synthetically: replacing interim marks `[101, 102]` with `[999, -500]` returned `error_bp = 0.0`). Thus `REPORT.md:15` ("reconciles independently in gross and net to 1e-9 bp") validates only outer fills and scaling on these 21 sleeves, not intermediate daily marks.
  2. **Over-wide rounding bound on exact weights:** `_held_returns` (`mtm_replay.py:158`) unconditionally adds `abs(math.fsum(inside)) * weight_rounding` even when the published weight is an exact clipped boundary (`w in {-1.0, +1.0}`, which has zero rounding error). Checking the committed JSONs:
     - `CYCLE-1 H1`: **90/149 rows (60%)** have `w = ±1.0`, yet receive up to **`0.0383 bp`** of free reconciliation tolerance (`76×` the `5e-4 bp` gross rounding bound).
     - `COI-1 H1`: **41/150 (27%)** exact `±1.0`, up to `0.0335 bp` allowed.
     - `SUP-1 H1`: **49/150 (33%)** exact `±1.0`, up to `0.0201 bp` allowed.
     - `TAIL-1 H1`: **20/133 (15%)** exact `±1.0`, up to `0.0412 bp` allowed.
     - `MMOM-1 H1` (`mtm_replay.py:267`): `float(returns.sum().abs().sum()) * 5e-6` sums over **all 5 roots**, including roots with exact `weight == 0.0`.
  3. Because `reconcile_trade` silently dumps `residual_bp` onto `exit_day` (`mtm.py:83`), any genuine `0.01–0.03 bp` bug on a big-move month with `w = ±1.0` (e.g., a missed mark or wrong roll day on a `pct_change` sleeve) would be absorbed without raising `MarkMismatchError`.
- **Fix & test:**
  - Set `weight_rounding_bp = 0.0` whenever `weight` is an exact clipped/discrete boundary (`abs(weight) in {0.0, 1.0}` for `[-1, 1]` clipped sleeves, and per-root `weight != 0.0` in `_mmom_path`), tightening reconciliation by up to `76×` on clipped rows.
  - Add direct intermediate-mark causal invariant tests (`assert_causal`-style corruption of bars after `15:00` NY on intermediate holding dates for every replay path: `fixed_path`, `relative_path`, `_fput_path`, `_vol_path`, `_mmom_path`, `_spread_path`) since sum-reconciliation cannot catch intermediate-mark bugs on `fixed_gross` sleeves.

---

### M5 [Material] — Desynchronized early-close / missing-mark handling (`C1` vs `SESSION_CLOSE`) creates ~105 stale-zero sessions on 12 rolling sleeves and 143 on `ROLL-2`

- **Evidence:**
  - `src/ustalpha/book/mtm_sources.py:43-44` (`C1` searches `14:00..14:59`; `SESSION_CLOSE` searches `00:00..14:59`), `176` (`fixed_path` uses `SESSION_CLOSE`), `220-232` (`marked_grid` defaults to `C1`)
  - `src/ustalpha/book/mtm_replay.py:88, 93-119` (`_RELATIVE` uses `C1` for 11 sleeves, `SESSION_CLOSE` only for `CARRY-1`), `156-157` (`_held_returns` fills absent calendar days with `0.0`), `298-315` (`_spread_path` uses `C1` only for interim marks)
  - `research/book/mtm/REPORT.md:23-28, 34-37, 41-42, 44-45, 47, 53-55, 57`
- **What goes wrong:**
  1. `C1` (`14:00..14:59 NY`) drops every **13:00 NY early-close session** (e.g., day after Thanksgiving — routinely inside `EOM-1`'s `E-3..E` window — Christmas Eve, July 3, etc.). Compare `REPORT.md`: `CARRY-1 H1` (`mark=SESSION_CLOSE`, 655 weeks) has only **10** missing interim marks and `EOM-1` (`SESSION_CLOSE` in `fixed_path`) has only **1**, whereas `COI-1`, `CYCLE-1`, `INTL-1`, `POL-1`, `SUP-1`, and `TSM-1` (`mark=C1`) each have **104–105** missing interim marks (`HLW-1` 101, `MMOM-1` 97, `VVR-1` 95, `TAIL-1` 92, `PFD-1` 79, `FLY-1` 72).
  2. On every early-close session, `EOM-1` (via `SESSION_CLOSE`) marks at `12:59` and books that day's real move, while all 11 `C1` rolling sleeves + `MMOM-1` + `PFD-1` book **`0.0 bp`** and lump the 2-day cumulative move onto the next marked session — desynchronizing cross-sleeve correlations and exaggerating post-holiday single-day variance.
  3. Similarly, `ROLL-2 H1` has **143** missing interim listed-spread marks (~13.6% of its ~1,050 interim sessions), `RREV-1 H2` has **90**, and `SEP-1 H1` has **94**, all carried forward at `0.0 bp` until the next `C1` / `SESSION_CLOSE` bar (creating stale-zero days followed by multi-day catch-up jumps).
- **Fix & test:**
  - Report missing interim marks broken down by **early-close sessions** vs **true missing bars** in `REPORT.md`. For `fixed_path` sleeves (`SESSION_CLOSE`) vs `C1` sleeves, evaluate whether interim valuation on early-close sessions should use `SESSION_CLOSE` (`12:59`) across all Treasury futures sleeves (keeping each study's `C1` fill grid strictly for entry/exit fills) so all sleeves mark synchronously on half-days.

---

### M6 [Material] — Uniform 50/50 outer-session cost split misallocates costs on `SPK-1 H2` (20/80 event exit), turnover sleeves, mid-hold rolls, and flat `VVR-1` months

- **Evidence:**
  - `src/ustalpha/book/mtm.py:85-87` (`net.iloc[0] -= cost_bp / 2; net.iloc[-1] -= cost_bp / 2`)
  - `research/signals/SPK-1/claude/study.py:15-17, 142-144` (`event_mult`: `1x` at previous-day 15:00 entry vs `4x` at `S+30m` event-window exit)
  - `research/signals/FPUT-1/claude/trades.csv` (`16/17` trades roll), `VOL-1/claude/trades.csv`, `PFD-1/claude/events.csv`, `MMOM-1/claude/months.csv`, `VVR-1/claude/results.json` (`11` flat `w == 0` closing-cost months), and `_RELATIVE` study scripts (`CARRY-1`, `TSM-1`, `FLY-1`, `INTL-1`, `HLW-1`, `COI-1`, `CYCLE-1`, `POL-1`, `SUP-1`)
- **What goes wrong:**
  - The 50/50 split is exact for symmetric 2-order holds (`EOM-1`, `EOM-1 ZF`, `FOMC-1`, `OPS-1`, `ATT-1`, `AUC-2`, `EMR-1`, `ANN-1`, `REF-1`, `SEAS-3`, `SEP-1`, `ROLL-2`, `RREV-1`, and same-day `SPK-1 H1`).
  - It is misallocated for four classes of sleeves:
    1. **`SPK-1 H2` (112 trades):** true cost split is **20% on `entry_day`** (`1x` normal liquidity) and **80% on `exit_day`** (`4x` event-window liquidity inside `(S, S+30]`), not 50%/50%.
    2. **Turnover-based rolling sleeves (11 sleeves):** studies charge `|w_t - w_{t-1}|` at `entry_day` (rebalance) plus `2|w_t|` on mid-period **roll dates**; 50/50 pushes half the rebalance cost forward by 1 week/1 month to `exit_day` and pulls roll fees off roll dates.
    3. **`VVR-1 H1` (11 flat months):** pushes half of `entry_day`'s closing cost 1 month forward onto a completely flat `exit_day` with no trade.
    4. **Multi-month event holds (`FPUT-1`, `VOL-1`, `PFD-1`):** smears mid-hold quarterly roll costs onto `entry_day` and `exit_day` instead of the roll session.
- **Fix & test:**
  - Allow `reconcile_trade` to accept an optional `cost_weights: pd.Series[float] | None` (defaulting to `[0.5, ..., 0.5]` on outer endpoints) so asymmetric event exits (`SPK-1 H2`: `0.2 / 0.8`), entry-rebalance sleeves, and detected roll dates book costs on the session the order actually executed. Add a known-answer unit test for asymmetric (`0.2 / 0.8`) and mid-hold roll cost booking.

---

### M7 [Material] — Post-15:00 valuation clocks (`FPUT-1` internal roll days at `15:01 NY`, `EMR-1` at `16:00 NY`, `ROLL-2` settlements) and latent roll double-counting in `relative_path(allow_earlier=True)`

- **Evidence:**
  - `src/ustalpha/book/mtm_replay.py:170-192` (`_fput_path` uses `Fill(minute=CLOSE_MINUTE + 1, lookback=61)` — close of the `15:00`-start bar, completing at **`15:01:00` NY** — as `entry_px` and `exit_px` of **every contract segment**, including all `16` internal quarterly roll days, and zeroes the roll-day return on `part2.index[0]`)
  - `research/book/mtm/REPORT.md:13` ("FPUT-1 uses its original close of the 15:00-start bar for its fills and the completed 14:59 bar for interim 15:00 valuations" — omits that internal roll dates also use `15:01` and drop the roll-day return)
  - `src/ustalpha/book/mtm_replay.py:361-365` (`EMR-1 H1` uses `16:00` NY open on 26 post-2020 months; `exit_day` books `15:00..16:00` past the 15:00 book clock)
  - `src/ustalpha/book/mtm_replay.py:306-307` (`ROLL-2`/`RREV-1` fall back to CME daily settlements `synth` on fill dates lacking a C1 bar, whose `settle_at` publication time is after 15:00 NY)
  - `src/ustalpha/book/mtm_sources.py:208-215` (`relative_path(..., allow_earlier=True)`)
- **What goes wrong:**
  1. **Core 15:00 mark causality verified clean:** `C1`, `SESSION_CLOSE`, and `OPEN_OR_CLOSE` (`mtm_sources.py:25-45, 72-96`) are strictly causal at `15:00:00` NY (14:59-stamped bar covers `[14:59:00, 15:00:00)` and completes at `15:00:00`; `15:00` bar `open` occurs at `15:00:00`; DST transitions and own-date filtering `CAST(local_ts AS DATE) = CAST(session_date AS DATE)` are exact). Intraday entry in `fixed_path` (`mtm_sources.py:184-185`, e.g. `ATT-1 H2` at `08:45`) is also safe because `fill_price` guarantees a bar at `<= leg.entry.minute < 900`, so `SESSION_CLOSE` always picks a bar `>=` the entry bar.
  2. **Post-15:00 exceptions:** Confirmed synthetically on `_fput_path`: on an internal roll day (`part1.index[-1]`), `_fput_path` books the `15:01` bar close (`263.16 bp` vs `52.63 bp` at `14:59`) — 1 minute past the 15:00 book cutoff — and books `0.0 bp` on `part2.index[0]` (dropping the roll-day return, inherited from the front-only `fput1` extract). Additionally, any missing session *between* `part1.index[-1]` and `part2.index[0]` is left at `0.0` without incrementing `missing_marks` (`mtm_replay.py:188`).
  3. **Latent roll double-counting in `relative_path(allow_earlier=True)`:** Confirmed synthetically: when `ZNM2` becomes front on `d[2]` but lacked a mark on `d[1]`, `relative_path(..., allow_earlier=True)` books `ZNH2` `[d[0]→d[1]]` (`+31.75 bp`) on `d[1]` **and** `ZNM2` `[d[0]→d[2]]` (`+63.49 bp`) on `d[2]`, summing to `95.24 bp` (`6%`) on a `4%` (`63.49 bp`) move! Checking `research/signals/PFD-1/claude/results.json`, `carried_back_marks` is `[]` (0 hits in `PFD-1`'s current data), so no published number is corrupted today, but this is a live accounting bug in a public library function if reused on another extract.
- **Fix & test:**
  - Document `FPUT-1` internal roll-day `15:01` fills / dropped roll returns and `EMR-1` `16:00` exits explicitly in `REPORT.md`.
  - Remove or guard `allow_earlier=True` in `relative_path` (`mtm_sources.py:208-215`) so it raises if `carried_back` would double-count an already-booked interval (or restrict it strictly to `PFD-1` with an assertion that no roll step overlaps an already-booked day).

---

### M8 [Material] — MTM exposes i.i.d. Sharpe / 1-day risk blindness (`EOM-1` val SR `+0.99 → +1.15` vs NW `t` `+1.90 → +1.95`), `--mtm-report` omits `all_covered` and ledger wiring, and legacy `build_daily` still leaks `holdout_spent` into `Streams.open`

- **Evidence:**
  - `src/ustalpha/book/build.py:130-170, 214-222` (`equal_risk_weights` uses 1-day `sd`; `book_stats` computes i.i.d. `mean / sd * sqrt(252)`)
  - `research/book/mtm/REPORT.md:246-253` (`EOM-1` val `Daily sd` drops `1.9499 → 1.6893`, boosting val Sharpe `+0.9949 → +1.1484` (+15.4%) while NW `t` moves only `+1.8991 → +1.9541` (+2.9%); dev `Worst session` shrinks `-26.5692 → -15.6242`)
  - `scripts/build_book_ledger.py:1539-1545` (`_book_changes` prints only `union` coverage, omitting `stats_all_covered` for `EOM-1 + AUC-1`)
  - `scripts/build_book_ledger.py:1091, 1124` (`keep_windows` replaces `"holdout"` with `HOLDOUT_SPENT = "holdout_spent"`, then line 1124 filters `trades["study_window"].ne("holdout")` — which is `True` for every `holdout_spent` row!)
- **What goes wrong:**
  1. **Autocorrelation-inflated Sharpe and masked multi-day drawdowns:** Splitting a 3-day hold with positive serial correlation (as in `EOM-1` validation) reduces 1-day variance (`Var(sum) > sum(Var)`), artificially lifting naive `sqrt(252)` Sharpe by `+15%` and underweighting correlated-hold sleeves' true multi-day risk in `1/sd` sizing. Meanwhile, `Worst session` drops from `-26.57` to `-15.62 bp` in dev — accurate for 1-day VaR/margin, but hiding the `-26.57 bp` 3-day hold loss unless multi-day drawdown is reported alongside it.
  2. **`--mtm-report` omits `all_covered` and does not wire into `usd_target` / `ledger.json`:** `REPORT.md:250-253` scores `EOM-1 + AUC-1` only on `union` (`1,033` val sessions including 133 H2-2022 sessions where `EOM-1` is flat), omitting `all_covered` (`898` val sessions).
  3. **Live regression of v1.1 N1 in legacy `build_daily`:** Verified directly with `keep_windows`: line 1091 renames `"holdout"` → `"holdout_spent"`, so line 1124's `trades["study_window"].ne("holdout")` fails to filter `holdout_spent` rows out of `Streams.open`! In contrast, `mtm_replay.py:499, 544` uses `trades["study_window"].isin(ADMISSION_WINDOWS)` and *does* exclude `holdout_spent`, creating a silent discrepancy between legacy `Streams.open` and MTM `Marking.open`.
- **Fix & test:**
  - Add max drawdown and worst 5-day rolling loss (plus Lo/HAC-adjusted annualized Sharpe or explicit NW `t` primacy) to `BookStats` before using MTM as the primary book risk view.
  - Report `stats_all_covered` alongside `union` in `_book_changes`.
  - Fix `scripts/build_book_ledger.py:1124` to `trades["study_window"].isin(ADMISSION_WINDOWS)` and add a regression test calling `build_daily` with a `"holdout"` trade.

---

### M9 [Minor] — Library edge cases: `SEP-1` division-by-zero on `study_w == 0`, asymmetric `entry_day < start` veto, `missing_marks` on intraday entry, and fixed CTD `DURATION` proxy

- **Evidence:**
  - `src/ustalpha/book/mtm_replay.py:442` (`unit_bp = math.fsum(path.gross) / row["study_w"]` raises `ZeroDivisionError` if `replay_sleeve` is called directly with `study_w == 0`, only avoided because `build_book_ledger.py:1575` pre-filters zero rows)
  - `src/ustalpha/book/mtm.py:107-109` vs `src/ustalpha/book/ledger.py:185` (`sleeve_daily` allows `entry_day < start <= exit_day`, whereas `apply_booking_delta` raises `MarkUnavailableError` and vetoes the entire sleeve back to exit booking if any trade opens before `start`)
  - `src/ustalpha/book/mtm_sources.py:183-188` (`missing[1:-1].sum()` does not count a missing 15:00 entry-day mark when `leg.entry.minute < CLOSE_MINUTE`, e.g., `ATT-1 H2`)
  - `src/ustalpha/book/mtm_sources.py:19, 186, 217` (fixed CTD `DURATION` proxies inherited from studies: exact match to study gross, and buy-and-hold vs daily-rebalanced vs compounded scaling each match their respective studies; minor DV01 drift over 60-day holds in high-vol regimes like 2022)
- **Fix & test:**
  - Guard `row["study_w"] == 0` in `mtm_replay.py:442`, include `missing[0]` when `leg.entry.minute < CLOSE_MINUTE` in `mtm_sources.py:188`, and document/align the `entry_day >= start` precondition between `sleeve_daily` and `apply_booking_delta`.

---

## Quant Code Review Checklist

| Area | Status | Evidence |
|---|---|---|
| 15:00 NY mark causality & DST | **Pass (with 3 disclosed/undisclosed study-clock exceptions)** | `mtm_sources.py:25-45, 72-96` (`14:59` close / `15:00` open strictly causal at `15:00:00` NY across DST; `test_book_mtm.py` 6/6 pass). Exceptions: `FPUT-1` `15:01` fills including 16 internal rolls (`M7`), `EMR-1` `16:00` exits (`M7`), `ROLL-2` settlement fill fallback (`M7`). |
| Sign, direction & DV01 scaling (all 34 marked sleeves) | **Pass** | Audited all 34 sleeves against committed study scripts (`AUC-2`, `SEP-1`, `PFD-1`, `ROLL-2`/`RREV-1`, `FLY-1`, `OPS-1`, `EMR-1`, `SPK-1`, `ATT-1`, `VOL-1`, `MMOM-1`, `FPUT-1`, `EOM-1`, `FOMC-1`, `REF-1`, `ANN-1`, `SEAS-3`, and 12 `_RELATIVE` sleeves). Fixed `DURATION` proxies match all H1 traded roots. |
| Roll handling | **Partial Fail (`M5`, `M7`)** | `relative_path`, `_vol_path`, `_mmom_returns` match their studies cleanly; `FPUT-1` drops roll-day return on 16/17 trades and marks rolls at `15:01` (`M7`); `relative_path(allow_earlier=True)` has latent roll double-counting (`M7`, 0 hits in `PFD-1` data). |
| Cost split (`entry` vs `exit`) | **Fail for asymmetric/rolling sleeves (`M6`)** | 50/50 exact for symmetric 2-order holds (`EOM-1`, `FOMC-1`, `OPS-1`, etc.); wrong for `SPK-1 H2` (20/80), 11 turnover sleeves, mid-hold rolls (`FPUT-1`, `VOL-1`, `PFD-1`), and 11 flat `VVR-1` months. |
| Reconciliation adjustment & precision bounds | **Partial Fail (`M4`)** | `fixed_gross` telescoping leaves intermediate marks unverified on 21/34 sleeves; `weight_rounding_bp` gives up to `0.041 bp` slack even on exact `w = ±1.0` rows (`CYCLE-1` 60%, `SUP-1` 33%, `COI-1` 27%) and zero-weight `MMOM-1` roots. |
| Missing interim marks / carry-forward | **Fail on early-close synchronization (`M5`)** | 12 `C1` rolling sleeves drop ~104–105 early-close sessions (booking `0.0 bp` while `EOM-1` books `12:59` moves); `ROLL-2` (143), `RREV-1` (90), `SEP-1` (94) carry forward stale quotes. |
| Six exit-booked sleeves & spent holdouts | **Fail (`M2`)** | `XMOM-1` and `EQS-1` are already replayable from committed outputs + 1m extracts; `STIR-1`/`ZQ-1` have daily settlements; mixing exit-booked sleeves collapses correlations (`EOM-1 vs ZQ-1` = `0.0000`); `EOM-1`'s 52 spent-holdout rows stay exit-booked. |
| Correlations (`both_active`, `all_shared`, `top5pct_vol`) | **Fail (`M1`, `M2`)** | `EOM-1 vs AUC-1` `both_active` (`-0.0893`, `196` sessions) includes ~61+ non-overlapping `E-3` sessions (`AUC-1` closes `14:00`, `EOM-1` opens `15:00`, `gross = 0`); `VVR-1` includes ~230 flat-month sessions. |
| Admission / Book accounting & integration | **Fail (`M3`, `M8`)** | `_apply()` inflates `admission` session counts (+10 to +54 duplicate dates) diluting 9 sleeve means; `n_trades` not moved on 13 recovered exits; `build_book_ledger.py:1124` still fails to exclude `holdout_spent` from legacy `Streams.open`; i.i.d. `sqrt(252)` Sharpe inflated by intra-hold autocorrelation. |

---

## Verdict: Can the MTM View Replace Exit-Day Booking for Book Risk?

**Not yet as implemented — DO NOT replace exit-day booking until `M1`, `M2`, and `M3` are resolved, and pair the switch with multi-day risk metrics (`M8`).**

Daily MTM is unequivocally the **right architecture** for BOOK v2 risk, correlation, and tail-exposure measurement: it removes the v1.1 R1 blind spot (`EOM-1` co-movement with overlapping sleeves is finally measurable), fixes `SPK-1 H1`'s phantom prior-day exposure, and splits year-straddling holds into the correct calendar years. However, promoting the current MTM code to replace exit-day booking today would introduce four concrete regressions:

1. **Corrupted `both_active` overlap correlations (`M1`)** from counting zero-exposure 15:00-entry sessions (`E-3`, ~1/3 of `EOM-1 vs AUC-1`) and flat closing months (`VVR-1`).
2. **Broken mixed-universe correlations and apples-to-oranges `EOM-1` holdout comparison (`M2`)** while 6 multi-day sleeves (`EQS-1` and `XMOM-1` unnecessarily) and `EOM-1`'s 52 spent-holdout months stay exit-booked.
3. **Silent `admission` denominator inflation and stale `n_trades` (`M3`)** on straddling and date-recovered sleeves.
4. **Autocorrelation-inflated daily Sharpe (`EOM-1` val `+0.99 → +1.15`) and hidden multi-day hold drawdowns (`M8`)** if daily MTM replaces exit-day booking without adding rolling multi-day drawdown / HAC-consistent risk metrics and fixing `M4`–`M7`.

Once `M1`–`M3` are fixed (and `M4`–`M8` addressed or explicitly gated), MTM should **replace** exit-day booking for book risk, weights, and correlations, while retaining multi-day drawdown / trade-level P&L diagnostics alongside daily MTM.
