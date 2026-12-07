# Quantitative Code Review · INTRA-1 (Codex Build)

**Review status:** Complete (no look-ahead in features, Block F options, annual fits, normalizers,
thresholds, or fills; two medium issues affect Holdout B month-end handling and historical event
clock fidelity).

**Scope:**
- Audited files: [intra1.py](../codex/intra1.py) (2,072 lines) and
  [test_intra1.py](../codex/test_intra1.py) (379 lines).
- Governing pre-registration: [README.md](../README.md).
- Data audited: development extract (`USTALPHA_DATA_DIR`, `2010-06-07` through `2018-12-31`,
  2,203 extract sessions, 2,101 kept ZN sessions, 72 decisions/session; no data after `2018-12-31`
  read).
- Existing Codex unit suite: `test_intra1.py` — 11/11 passed.
- Claude build was checked only to compare specific specification readings (`sum_ret5_session`,
  `days_to_me`, `fomc`/`auction` clocks, durations).

**Decision contract:**
- **Bar convention:** Parquet `ts` is the UTC bar **start**; `ta_bars.minute_bars` indexes finished
  one-minute bars by UTC **close** (`ts + 1 min`). `pack_tape` scatters bar closes into columns
  indexed by NY close minute (`07:30..16:00`).
- **Decision, fill, and exit clocks:** Decisions fall every 5 minutes on `08:30..14:25` NY bar
  closes (72 slots). A decision at bar close `t` fills at `t + 1` (close of bar `[t, t+1)`,
  one-minute delay) and exits at `t + 1 + h` for `h in {15, 30}`. Primary trading enforces
  `exit <= 14:55` NY (`FLAT`), making `14:20` the last tradable decision at `h = 30`.
- **Universe:** ZN front contract by prior-session volume (`rolls.parquet`), with frozen ZF and ZB
  replications; 10 roots total for features (`ZN, ZT, ZF, ZB, ES, NQ, CL, GC, 6E, 6J`), plus
  secondary Block F ZN options (`oi` and `iv_expiries`) gated at `08:20` NY.
- **Units & signs:** Treasury returns and targets use `price_up_bp(exit, entry, root) =
  (exit / entry - 1.0) * 1e4 / DURATIONS[root]` with `DURATIONS = {"ZT": 1.9, "ZF": 4.4,
  "ZN": 6.3, "ZB": 15.0, "TN": 8.0, "UB": 22.0}` (TA-SCAN convention): **positive = price UP
  (yield DOWN)**. Cross-asset returns use `np.log(current / baseline) * 1e4`: **positive = price
  UP**. `side = sign(forecast_bp)` (`+1` = long futures, `-1` = short futures), so a long position
  earns `+price_up_bp = -Δy`.
- **Costs:** `desk-v1` at USD 3k DV01 per order (2 orders = 1 round trip deducted per priced
  trade); `tick-v1` stress charges `spec.tick + $2.50 / point_usd` per contract converted via entry
  price and `DURATIONS[root]`. Private cost parameters are never printed or exposed.

---

## Verified findings

### 1. [Medium] `days_to_me` derives month-end from `grid.all_dates`, which will corrupt November 2026 on Holdout B

- **Location:** [intra1.py:477-478](../codex/intra1.py#L477-L478)
- **Reachable path:** `build_panels()` -> `_clock_features()`.
- **Observed vs. expected:**
  ```python
  month_last = {(day.year, day.month): i for i, day in enumerate(grid.all_dates)}
  by_day = {day: month_last[day.year, day.month] - i for i, day in enumerate(grid.all_dates)}
  ```
  `month_last` takes the last observed `rolls.parquet` session in each `(year, month)` inside the
  loaded dataset. On development (`2010-06-07`..`2018-12-31`), December 2018 ends on `2018-12-31`
  and every month is complete (Hurricane Sandy `2012-10-29/30` stayed in `rolls.parquet`, and the
  `2018-12-05` Bush National Day of Mourning was announced `2018-12-01` before trading `2018-12-03`),
  so development values are unaffected. However, **Holdout B is pre-registered as
  `2023-01-01..2026-11-20` (a mid-month cutoff)**. Running this code on Holdout B will treat
  `2026-11-20` as the final session of November 2026, shifting `days_to_me` down by ~6 sessions on
  every November 2026 decision. More broadly, deriving month-end from realized `rolls.parquet` rows
  couples a calendar feature to whether any unplanned closure occurs later in the month.
- **Does it change a number?** **No on 2010-2018 development; Yes on Holdout B (all of November
  2026).**
- **Fix & regression test:** Compute `days_to_me` from an explicit CME/SIFMA business-day holiday
  calendar independent of the sample end date, and add a unit test truncating the extract at a
  mid-month date (`2026-11-20`) verifying `days_to_me` stays invariant.

### 2. [Medium] Hardcoded `13:00` auction and `14:00` FOMC clocks misplace 25 auction days and 22 FOMC days

- **Location:** [intra1.py:323-325](../codex/intra1.py#L323-L325)
- **Reachable path:** `run()` -> `load_calendar()` -> `build_panels()` -> `_clock_features()`.
- **Observed vs. expected:**
  - Line 324 sets `"auction": dict.fromkeys(auctions["day"], (13 * 60,))` for all 711 unique dates
    in `coupon_auctions_to_2018.csv`, including 58 FRN and 33 Note/Bond/TIPS rows with
    `closing_time_comp == "11:30 AM"`. On **25 days in 2010-2018 (8 days in 2016-2018 tuning)**,
    the only auction(s) closed at `11:30 AM` with zero `13:00` auctions, yet `to_auction`,
    `since_auction`, and `evt_in_h` place an event at `13:00`.
  - Line 325 sets `"fomc": dict.fromkeys(fomc.loc[fomc["scheduled"] == "1", "day"], (14 * 60,))`,
    ignoring `statement_et` in `fomc_events.csv`, which has **22 off-clock scheduled statements in
    2010-2013** (8 at `12:30` and 14 at `14:15`).
  - Codex explicitly documented this literal reading of README's "13:00 coupon auction result,
    14:00 FOMC statement" in `READINGS`.
- **Does it change a number?** **Yes (not look-ahead, but alters top-ranked features and hashes).**
  `to_auction` and `since_auction` rank #1 and #6/#8 in permutation importance (`REPORT.md`), so
  using hardcoded clocks instead of `closing_time_comp` (excluding FRNs) and `statement_et` changes
  the feature matrix on 25 auction days (8 tuning) and 22 FOMC training days, and will diverge from
  the Claude build's matrix hashes.
- **Fix:** Reconcile with the Claude build and `HOLDOUT.md` before Holdout A (prefer actual
  `closing_time_comp` excluding FRNs and `statement_et` from the calendar CSVs).

### 3. [Low] `sum_ret5_session` sums raw returns (`r = 0.9996` with `ret_ZN_s0820`) rather than return signs

- **Location:** [intra1.py:501-506](../codex/intra1.py#L501-L506)
- **Reachable path:** `build_panels()` -> `_history()`.
- **Observed vs. expected:** `README.md` specifies "the session's sum of past signed 5-minute
  returns." Codex computes `np.nancumsum(returns)` over raw 5-minute yield-bp returns from `08:20`,
  producing a feature with `corr(sum_ret5_session, ret_ZN_s0820) = 0.999632` (`max |diff| =
  1.79 bp`), whereas the Claude build reads "signed" as the running sum of `sign(ret_5m)`
  (`+1/-1/0`).
- **Does it change a number?** **Yes for hash reconciliation** (not look-ahead; redundant with
  `ret_ZN_s0820` under Codex's reading). Must be harmonized in `HOLDOUT.md`.

### 4. [Low] Ex-post full-day eligibility screen drops unplanned early close and FND low-coverage days

- **Location:** [intra1.py:262-287](../codex/intra1.py#L262-L287)
- **Reachable path:** `run()` -> `make_grid()`.
- **Observed vs. expected:** `make_grid` screens sessions using full-day `last_close < 15:00`
  (56 `half_day` sessions) and `coverage_count < 360` (11 `low_coverage` sessions), matching the
  pre-registration ("half days and sessions with fewer than 90% of the 08:20-15:00 minutes are
  dropped before anything is computed") and explicitly acknowledged in `READINGS`. Inspection of
  the dropped ZN dates confirms 53 of 56 `half_day` dates are regular ~13:00 SIFMA early closes, 2
  are Good Fridays (`2012-04-06`, `2015-04-03`, `11:15` close), 1 is **Hurricane Sandy
  (`2012-10-29`, `12:00` close)**, and 10 of 11 `low_coverage` dates are first-notice-day
  month-end roll boundaries (`2012-11-30`, `2013-02-28`, `2014-02-28`, `2014-05-30`, `2014-08-29`,
  `2016-02-29`, `2016-08-31`, `2017-05-31`, `2018-02-28`, `2018-08-31`, plus `2010-08-06`). In
  live trading, an unplanned outage or low-coverage day is unknown at `08:30`.
- **Does it change a number?** **Matches pre-registration**, so no change to development metrics;
  requires an ex-ante eligibility rule (e.g., SIFMA calendar + ex-ante FND rule) for live deployment.

### 5. [Low] Accounting, grid boundary, imputation, and maintainability notes (no look-ahead)

- **Unpriced-exit day drop vs. per-trade metrics** ([intra1.py:1138-1178](../codex/intra1.py#L1138-L1178)):
  When any trade on a day lacks an exact exit bar (`unpriced_exits`: 1 on ZN 15m, 4 on ZN 30m, 10
  on ZF 30m, 9 on ZB 30m), `_daily` sets the entire day to `NaN`, dropping other *priced* trades on
  those days from `daily_net_mean_rt` and `daily_net_nw_t` while retaining them in
  `net_per_trade_rt` and `hours` (e.g., ZN 30m: `1431 * 0.1369 / 734 = 0.2669 RT/day` vs. reported
  `0.2352 RT/day` over `730/734` days). Also `nw_t` strips `NaN` days before lag-1..5
  autocovariances, slightly shifting lags across dropped days.
- **`14:25` decision scored in 30m IC but excluded from trading**
  ([intra1.py:489-494](../codex/intra1.py#L489-L494),
  [intra1.py:997-999](../codex/intra1.py#L997-L999)): At `h = 30`, `14:25` fills at `14:26` and
  exits at `14:56 > FLAT (14:55)`. It stays in training, tuning IC, and deciles (72 slots/day)
  while `trade_ledger` drops it (`exits <= FLAT`, 71 tradable slots/day). Documented in `READINGS`.
- **Exact-close return endpoints + grid forward-fill**
  ([intra1.py:347-365](../codex/intra1.py#L347-L365),
  [intra1.py:515-517](../codex/intra1.py#L515-L517)): Missing 1-minute prints (notably ZT,
  17%-33% raw missingness) yield `NaN` returns that `_fill_sessions` forward-fills as stale returns
  rather than carrying forward the last print price before computing returns. Strictly causal, but
  a key reconciliation point against the independent build.
- **Private `sklearn` attributes in `_boost_permutation_predictor`**
  ([intra1.py:1395-1413](../codex/intra1.py#L1395-L1413)): Uses `_predictors`,
  `_baseline_prediction`, and `_bin_mapper`. Guarded fail-closed by `np.testing.assert_array_equal`
  against `model.predict` on line 1412, but brittle across future `scikit-learn` versions.
- **Report table header sign clarity** ([intra1.py:1698](../codex/intra1.py#L1698)): Deciles table
  header says `Realized mean (yield bp)` without noting `price-up` (unlike `INTRA-2`, where
  positive = yield up). Internal math is 100% consistent.
- **Defensive division when `tuning.sum() == 0`**
  ([intra1.py:1169-1170](../codex/intra1.py#L1169-L1170)): `trades / n` would divide by zero if
  `money_statistics` were called on non-`YEARS` dates (unreachable in `run()`).
- **Verified non-issue (`float32` Ridge):** Fitting `Ridge` on `float32` `train_x` vs. `float64`
  produces `max |p32 - p64| = 1.1e-5 bp` (15m) and `2.0e-5 bp` (30m) at `alpha = 1*n`, changing
  2016 IC by `1e-6`. Cleared.

---

## Manual timing, walk-forward, trade-rule, bootstrap, and sign audit

1. **Bar timestamp convention, decision, fill, and target window:** Verified line-by-line.
   - `ta_bars.minute_bars` shifts raw bar start `ts` to bar close `ts + 1 min`.
   - At decision `t` (column `SLOT_COLS`), `prices[:, SLOT_COLS]` is the bar `[t-1, t)` close.
   - Target fills at `SLOT_COLS + 1` (close of `[t, t+1)`) and exits at `SLOT_COLS + 1 + h`.
   - `_state_features`: `rv` uses 30 1-minute returns ending at `SLOT_COLS` (`one_min_bp[:, SLOT_COLS-30 : SLOT_COLS]`); `vol` sums 30 bars closing `t-29..t` (`SLOT_COLS-29 : SLOT_COLS+1`); intraday `cum_high/low` starts at `08:21` close (`[08:20, 08:21)`) through `t`; overnight extrema cover `~on_day & (tod > 18:00)` (verified 100% prior calendar day `18:01..23:59`, zero `<= 18:00` bars) plus `on_day & (tod <= 08:20)`.
   - `_history`: `prev_target_h` uses `lag = (h + 1) // 5 + 1` = `4` (15m: decision `t-20`, exit `t-4 < t`) and `7` (30m: decision `t-35`, exit `t-4 < t`); `sum_ret5_session` accumulates 5-minute returns from `08:20` through `t`.
   - `trailing_curve_betas` uses strictly the 60 prior eligible sessions `(day-60)..(day-1)`; `_relative_to_20` uses `.shift(1).rolling(20)` at the exact same slot with `lagged[:20] = NaN`.
   - `option_snapshots` + `with_options` (Block F): filters `available_at`, `definition_at`, `future_settle_at`, and `iv_available_at` all `<= 08:20 NY` of the next weekday session on the prior weekday's ZN front contract (`available_at` in `iv_expiries` is `17:00 UTC` = `12:00 NY` next day, so only Fridays/pre-holidays pass — strict point-in-time enforcement, leaving `zn_oi_gamma_near` populated on 121/734 tuning sessions).
2. **Roll and session handling:**
   - `pack_tape` drops weekend rows (`_weekday_mask`, catching Sunday `2018-08-05` in `rolls.parquet`), sets `rolled[1:] |= ids[1:] != ids[:-1]`, and masks `prior_mark[1:]` to `NaN` on any roll day.
   - `_fill_sessions` forward-fills strictly within each session, never across session boundaries.
3. **Walk-forward (`annual_fold`, lines 743-784; `chosen_forecast`, lines 840-853):**
   - Training mask `before = (dates < date(Y, 1, 1)) & (exits < cutoff_utc) & has_label`.
   - `_normalize` computes 1%/99% winsorization bounds, clipped mean, and `ddof=0` sd on `x[before]` only; constant columns get `sd = 1.0`, NaN/inf map to `0.0`.
   - Models match pre-registration: `Ridge(alpha=value * n_train)` for `value in {1, 10, 100, 1000, 10000}`; `HistGradientBoostingRegressor(max_depth=3, learning_rate=0.05, l2_regularization=1.0, early_stopping=False, min_samples_leaf=2000, random_state=20261207)` for `max_iter in {100, 300, 1000}`. `staged_predict` matches fresh fits within `1e-12` (asserted at line 1510).
   - Primary threshold = 90th percentile of `|model.predict(fold.train_x)|` (strictly in-sample fitted forecasts of the prior-years model).
4. **Trade rule and costs (`trade_ledger`, lines 985-1023; `money_statistics`, lines 1150-1178):**
   - One open position per horizon: once entered at `t`, skips subsequent qualifying decisions while `DECISIONS[slot] < busy_until` (`exits[slot] = t + 1 + h`).
   - Flat by `14:55` NY (`exits <= FLAT`). Missing entry increments `missed_entries` without blocking later slots; missing exit leaves trade unpriced and disables new entries for the rest of that session (known at `exits[slot]`, before the next grid slot).
   - Deducts 1 round trip (`desk-v1` at USD 3k DV01) per priced trade; `tick_v1_stress` deducts `(spec.tick + 2.50 / spec.point_usd) / entry_price * 1e4 / DURATIONS[root]`.
5. **Bootstrap blocks (`session_block_counts`, `bootstrap_rank_correlations`, lines 890-935):**
   - Non-circular moving blocks of `BLOCK_SESSIONS = 5` sessions, truncated to `n_days`, `BOOT_DRAWS = 2000` with `SEED = 20261207`.
   - Weighted midrank formula `prefix[:, stop] + prefix[:, start] - prefix[:, -1]` equals `2 * (midrank - mean_rank)` of physically duplicated rows, verified to `1e-14` against `scipy.stats.spearmanr` in `test_intra1.py`.
6. **Sign verification (hand ledger):**
   - Suppose `P_entry = 100.0`, `P_exit = 101.0` (price **up** 1%, yield **down** `-100 / 6.3 = -15.873 bp`).
   - `price_up_bp(101, 100, "ZN") = (101/100 - 1) * 1e4 / 6.3 = +15.873 bp > 0`.
   - If `forecast_bp > 0` (predicts price up / yield down), `side = +1` (long futures), `gross_bp = (+1) * (+15.873) = +15.873 bp = -Δy > 0`.
   - If `forecast_bp < 0` (predicts price down / yield up), `side = -1` (short futures), `gross_bp = (-1) * (+15.873) = -15.873 bp = +Δy < 0`.
   - Confirmed consistent across all Block A/B/C/E inputs, targets, forecasts, `own` daily return, and `trade_ledger`.

---

## Future-bar corruption test

Script: [corruption_test.py](corruption_test.py) · Output:
[corruption_summary.json](corruption_summary.json)

Reproduce:
```sh
USTALPHA_DATA_DIR=data/studies/intra1 uv run --locked python \
  research/signals/INTRA-1/review_agy/corruption_test.py
```

On the real development extract (`2010-06-07`..`2018-12-31`), we ran four complementary corruption
checks:
1. **200 stratified decisions** across `2010..2018` (including `08:30` opening and `14:25` closing
   slots every year): overwrote every bar strictly after `(decision_day, decision_col)` across all
   **10 roots** (`prices`, `highs`, `lows`, `volume`, `overnight_high/low`, `prior_mark`) with
   random positive noise and re-ran `build_panels` for both `h = 15` and `h = 30` (70 features,
   raw and session-ffilled, checking the entire prefix `<= decision`).
2. **12 deep raw-parquet decisions**: overwrote raw `bars_1m` OHLCV rows with `ts >= cutoff_utc`
   (bar close `ts + 1 min > cutoff_utc`) across all 10 roots *before* `ta_bars.minute_bars` and
   `pack_tape`, then re-ran `make_grid` and `build_panels`.
3. **20 tuning-window Block F decisions**: overwrote every option OI and IV row with
   `available_at > cutoff_utc` with random noise and re-ran `option_snapshots` + `with_options`
   (73 features).
4. **Annual walk-forward corruption (`2016, 2017, 2018`, `15m` and `30m`)**: overwrote all features
   and targets in `year >= Y` with `N(1e4, 1e3)` noise and verified `fold.train_x` and
   `threshold_bp` invariance.

| Check | Result |
| --- | --- |
| Sampled decisions tested (Blocks A-E) | 200 / 200 |
| Roots corrupted per decision | 10 (`ZN, ZT, ZF, ZB, ES, NQ, CL, GC, 6E, 6J`) |
| Features verified (`A-E` / `A-F`) | 70 / 73 (both `15m` and `30m`) |
| Max abs diff (`raw` / `filled`, prefix `<= t`) | `0.0` / `0.0` |
| NaN-mask mismatches (Blocks A-E) | `0` |
| Bitwise identical decisions | `200 / 200` |
| Deep raw-parquet corruption (`12` decisions) max diff / NaN err | `0.0` / `0` |
| Block F options corruption (`20` decisions) max diff / NaN err | `0.0` / `0` |
| Walk-forward `train_x` / `threshold_bp` max diff (`2016..2018`) | `0.0` / `0.0` |
| Overall status | **PASS** (157.58s) |

---

## Checklist

| Check | Status | Evidence or test |
| --- | --- | --- |
| Feature, fit, join and bar timing respect availability, latency and boundaries | PASS | Manual trace + 200-decision tape corruption, 12-decision raw-parquet corruption, 20-decision Block F corruption, and 3-year walk-forward corruption (all `0.0` max diff); see Medium #1 (`days_to_me` on mid-month Holdout B) and Low #4 (pre-registered full-day screen) |
| Universe uses historical membership and retains terminal outcomes | PASS | Prior-session volume front (`rolls.parquet`), weekend Sunday `2018-08-05` dropped, no cross-roll returns; see Low #5 for unpriced-exit day drop inconsistency |
| Numeric policies cover missingness, zero denominators, precision, dtypes and time zones | PASS | All 45 QCR leads traced; zero-denominator guards verified; UTC tz-aware timestamps throughout; `float32` vs `float64` Ridge diff `<= 2e-5 bp` |
| Position signs, units, tick values, multipliers, fees and rolls reconcile in a hand ledger | PASS | Independent hand ledger confirms price-up convention (`+1` long earns `-Δy`), `desk-v1` 1 RT per trade, `tick-v1` stress formula matches `PROCESS.md` |
| Run reproduces from pinned inputs, code, configuration, environment and seeds | PASS | Deterministic `SEED = 20261207`, `np.random.default_rng`, `staged_predict` assertion within `1e-12`; `test_intra1.py` 11/11 pass |
| Representative inputs meet runtime and memory targets with equivalent outputs | PASS | Full development extract loads in ~5.2s, full `build_panels` (10 roots, 2,101 sessions, both horizons) in ~0.35s |

---

## Scanner evidence (`quant-code-review`)

Command:
`uv run --locked python .claude/skills/quant-code-review/scripts/qcr.py scan research/signals/INTRA-1/codex/intra1.py research/signals/INTRA-1/codex/test_intra1.py --format text`

Parsed 2 files, **45 review leads** (41 in `intra1.py`, 4 in `test_intra1.py`), **0 scan errors**.

| File:Line | Rule | Disposition | Reason |
| --- | --- | --- | --- |
| `intra1.py:124` | QCR307 | Cleared | Date-only `pd.to_datetime(values).dt.date` on calendar/session date columns |
| `intra1.py:166` | QCR303 | Cleared | `pathlib.Path` `/` path-join operator |
| `intra1.py:173` | QCR305 | Cleared | `front_id.astype("int64")`: NaNs rejected at line 157; verified 0 fractional values in `rolls.parquet` |
| `intra1.py:337, 371` | QCR303 | Cleared | Positive finite prices validated at line 205; `DURATIONS[root] > 0` |
| `intra1.py:410` | QCR303 | Cleared | Line 409 masks `lagged[lagged <= 0] = np.nan` before `values / lagged` |
| `intra1.py:416` | QCR303 | Cleared | Guarded `np.divide(..., out=position, where=span > 0)` |
| `intra1.py:555` | QCR303 | Cleared | `pathlib.Path` `/` path-join operator |
| `intra1.py:632` | QCR303 | Cleared | Lines 625-628 enforce `atm_iv_ann > 0`, `time_to_expiry_days > 0`, `future_settle_px > 0`, `strike_px > 0` |
| `intra1.py:682` | QCR303 | Cleared | Line 749 guards `sd = np.where(sd > 0, sd, 1.0)` |
| `intra1.py:684` | QCR304 | Cleared | Missing standardized z-scores imputed to `0.0` (training mean); documented in `READINGS` |
| `intra1.py:745, 747, 748` | QCR104 | Cleared | `_normalize` called exclusively on prior-years `x[before]` inside `annual_fold` (line 766) |
| `intra1.py:810, 812` | QCR301 | Cleared | Canonicalizing `-0.0` to `+0.0` before SHA-256 hashing |
| `intra1.py:850` | QCR104 | Cleared | 90th percentile of `|model.predict(fold.train_x)|` on in-sample training rows only |
| `intra1.py:896` | QCR303 | Cleared | `width = min(n_days, 5) >= 1` (line 892 raises if `n_days < 1`) |
| `intra1.py:934` | QCR303 | Cleared | Guarded `np.divide(..., where=denominator > 0.0)` |
| `intra1.py:940, 946` | QCR104, QCR303 | Cleared | Bootstrap SE (`ddof=1`) and guarded `ic / se if se > 1e-15` |
| `intra1.py:998` | QCR301 | Cleared | `forecast_bp != 0.0` prevents zero-sign entry when `threshold_bp == 0.0` |
| `intra1.py:1135` | QCR104 | Cleared | Finite-only summary mean helper `_mean` |
| `intra1.py:1154-1155` | QCR303 | Cleared | Line 1993 validates `rt_bp > 0` and finite |
| `intra1.py:1169-1170` | QCR303 | Cleared (Low note #5) | `trades / n` with `n = int(tuning.sum()) > 0` in all study runs |
| `intra1.py:1192, 1209` | QCR303 | Cleared | Division by positive `rt_bp` |
| `intra1.py:1220, 1224` | QCR303, QCR104 | Cleared | Guarded `where=boot_n > 0` and 95% descriptive impulse-response quantiles |
| `intra1.py:1240, 1251` | QCR104, QCR303 | Cleared | Correlation guard (`std() <= 0.0`) and positive-denominator share guard |
| `intra1.py:1277, 1285` | QCR303, QCR104 | Cleared | Diagnostic net RT and max event-overlap trade on held-out ledger |
| `intra1.py:1317-1318` | QCR303 | Cleared | `point_usd = 1000`, positive `entry_price`, positive `DURATIONS[root]`; matches `tick-v1` in `PROCESS.md` |
| `intra1.py:1365` | QCR104 | Cleared | SD across 3 seeded permutation shuffles |
| `intra1.py:1424, 1434-1435` | QCR303, QCR104 | Cleared | Guarded missing-share calculation and reporting-only `matrix_summary.csv` moments |
| `test_intra1.py:178, 355-356, 367` | QCR303, QCR305 | Cleared | Synthetic unit-test fixtures and known-answer assertions |
