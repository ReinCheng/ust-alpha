# Quantitative Code Review · INTRA-2 (Codex Build)

**Review status:** Complete (no look-ahead in features, fits, scales, thresholds, or fills; one
medium data-hygiene bug changes 9 tuning rows and the 2018 matrix hash).

**Scope:**
- Audited files: [intra2.py](../codex/intra2.py) (1,416 lines) and
  [test_intra2.py](../codex/test_intra2.py) (253 lines).
- Governing pre-registration: [README.md](../README.md).
- Data audited: development extract (`USTALPHA_DATA_DIR`, `2010-06-07` through `2018-12-31`,
  1,106 candidate calendar events, 1,095 kept ZN events; no data after `2018-12-31` read).
- Existing Codex unit suite: `test_intra2.py` — 8/8 passed.
- Claude build was checked only to confirm the 32-feature canonical column set (`is_bls_other`
  omission).

**Decision contract:**
- **Bar convention:** Parquet `ts` is the UTC bar **start**; `ta_bars.minute_bars` indexes bars by
  UTC **close** (`ts + 1 min`). Helper `_closes(calendar, k)` returns `e + (k + 1) min` (the UTC
  close of the bar starting at `e + k`).
- **Event clocks:** `e` is the New York event minute (`08:30` BLS, `13:00` nominal coupon auction,
  `statement_et` for scheduled FOMC) converted to UTC.
  - Reaction window: close of bar starting at `e-1` (`e`) to close of bar starting at `e+1` (`e+2`).
  - Decision time: close of bar starting at `e+1` (`e+2`).
  - Fill time: close of bar starting at `e+2` (`e+3`, one-minute fill delay).
  - Exit time: close of bar starting at `e+2+h` (`e+3+h`) for `h in {15, 30}`; events whose
    30-minute exit bar starts after `14:59` NY are dropped (`LAST_EXIT = time(14, 59)`).
- **Universe:** ZN front contract by prior-session volume (`rolls.parquet`), with frozen ZF and ZB
  replications using the ZN feature panel and root-specific labels/costs; 10 roots total for
  features (`ZN, ZT, ZF, ZB, ES, NQ, CL, GC, 6E, 6J`).
- **Units & signs:** Rates moves use `_returns(root, start, end) = (1.0 - end / start) * 1e4 / dur`
  with `DURATION = {"ZT": 1.9, "ZF": 4.1, "ZN": 6.3, "ZB": 13.5}`: **positive = yield UP (price
  DOWN)**. Cross-asset moves use `np.log(end / start) * 1e4`: **positive = price UP**. A positive
  yield forecast sets `side_yield = +1` (short futures, long yield); a negative yield forecast sets
  `side_yield = -1` (long futures, short yield), earning `(-1) * Δy = -Δy`.
- **Costs:** `desk-v1` at USD 3k DV01 per order (2 orders = 1 round trip, deducted per traded event;
  stress deducts 2 round trips). Private cost parameters are never printed or exposed.

---

## Verified findings

### 1. [Medium] Phantom Sunday `2018-08-05` retained in `market.front`, corrupting `rv60_rel` for 9 tuning events and the 2018 matrix hash

- **Location:** [intra2.py:198-217](../codex/intra2.py#L198-L217),
  [intra2.py:244-259](../codex/intra2.py#L244-L259),
  [intra2.py:275-290](../codex/intra2.py#L275-L290)
- **Reachable path:** `run()` -> `load_market()` -> `feature_block()` -> `_relative_volatility()`
  and `_settlement_return()`.
- **Observed vs. expected:** `rolls.parquet` contains a spurious Sunday row `2018-08-05`
  (`front_id = 799743`, `rolled = False`, no daytime session). Unlike `INTRA-1`, `load_market` does
  not drop weekend dates from `market.front`, so `sessions = sorted(market.front)` includes
  `2018-08-05`. In `_relative_volatility`, `rv` on `2018-08-05` is `NaN`, which occupies one slot of
  the 20-row `rv.shift(1).rolling(20, min_periods=1).median()` window for the next 20 sessions,
  displacing the 20th prior real session. In `_settlement_return`, `previous[2018-08-06]` also
  points to Sunday `2018-08-05` (no 15:00 bar -> `NaN`), though no registered event occurred on
  `2018-08-06`.
- **Does it change a number?** **Yes (not look-ahead, but changes features, forecasts, and the
  reconciliation hash):**
  - Alters `rv60_rel` on **9 kept 2018 tuning events** (`20180807-1300-auction` through
    `20180829-1300-auction`), by up to `0.0141` (`20180810-0830-bls`: `1.220572` with Sunday vs.
    `1.206483` without Sunday).
  - Changes the **2018 standardized test matrix SHA-256** from `b6625506ad8d8da8...` to
    `683fa256fbcc302a...`, which will break hash reconciliation against any build that filters
    weekends.
  - Shifts 2018 forecasts by up to `2.12e-3 bp` (15m) and `1.78e-3 bp` (30m); shifts pooled tuning
    IC (`c = 0.001`) from `0.119579` to `0.119507` (15m, 2018 IC `-0.037492` -> `-0.037187`) and
    from `0.071871` to `0.071828` (30m).
- **Fix & regression test:** Filter `rows = rows.loc[rows["session_date"].dt.day_of_week < 5]` in
  `load_market()` (matching `INTRA-1`), and add a unit test inserting a Sunday row in `rolls` before
  a Monday event verifying both `presett_ZN` and `rv60_rel` are unaffected.

### 2. [Low] Common-sample `missing_exit` filter couples h=15 and h=30 outcomes ex-post

- **Location:** [intra2.py:371-411](../codex/intra2.py#L371-L411) (specifically
  [line 401](../codex/intra2.py#L401))
- **Reachable path:** `run()` -> `select_events()` -> `eligible = calendar.loc[audit["kept"]]`.
- **Observed vs. expected:** `select_events` requires `math.isfinite(exit15) and math.isfinite(exit30)`
  simultaneously for every event. On the development extract, 4 auction events are dropped as
  `missing_exit`:
  - `20130410-1300-auction` (`y_15 = NaN`, `y_30 = -1.3104 bp`)
  - `20140225-1300-auction` (`y_15 = NaN`, `y_30 = +0.1971 bp`)
  - `20141113-1300-auction` (`y_15 = NaN`, `y_30 = -0.9814 bp`)
  - `20160824-1300-auction` (`y_15 = +0.5623 bp`, `y_30 = NaN`)
  Thus, for the 15-minute model, `20160824-1300-auction` is excluded from tuning because of a
  missing print at `e+32` (15 minutes *after* the 15-minute trade already closed), and the 30-minute
  model loses 3 valid training events because their `e+17` print was absent.
- **Does it change a number?** **Yes, marginally** (changes sample count by 3 training events for
  30m and 1 tuning event for 15m; documented as an intentional common-sample choice in `_readings()`).
- **Fix:** Either screen each horizon on its own exit bar, or document this coupling explicitly in
  `HOLDOUT.md` before Holdout A so both builds use the same event list.

### 3. [Low] Ex-post full-day bar-count proxy for `half_day` screening

- **Location:** [intra2.py:373](../codex/intra2.py#L373),
  [intra2.py:393-394](../codex/intra2.py#L393-L394)
- **Reachable path:** `run()` -> `select_events()`.
- **Observed vs. expected:** Half days are detected from observed bars via
  `max(tod_ny) < 15 * 60`. On 2010-2018 development data this drops only 2 known SIFMA Good Friday
  half days (`2012-04-06` and `2015-04-03`), so there is zero leakage in development. However, on
  Holdout A/B or live execution, an unexpected afternoon exchange outage after a `08:30` BLS release
  would retroactively drop the morning event.
- **Does it change a number?** **No on development** (both dropped days are scheduled Good Fridays).
- **Fix:** Replace or cross-check with a static SIFMA early-close calendar before Holdout A.

### 4. [Low] Pre-registration & edge-case notes (no look-ahead)

- **Omitted `is_bls_other` dummy** ([intra2.py:69-74](../codex/intra2.py#L69-L74),
  [intra2.py:340-341](../codex/intra2.py#L340-L341)): `README.md` lists "BLS kind dummies (NFP, CPI,
  other)", whereas `FEATURES` contains 32 columns omitting `is_bls_other` (matching the worker
  brief and Claude's build). Note that under L2 Ridge regularization, omitting a collinear dummy is
  not strictly penalty-invariant (while `is_bls + is_auction + is_fomc = 1` keeps all three type
  dummies). Does not break reconciliation with Claude since both use the same 32 columns.
- **Simultaneous auction tie-breaking** ([intra2.py:134](../codex/intra2.py#L134),
  [intra2.py:158](../codex/intra2.py#L158), [intra2.py:403](../codex/intra2.py#L403)): On
  `20160912-1300-auction` (both `9-Year 11-Month` reopening and `3-Year` note at `13:00`), keeping
  the first row in CSV order makes `auc_tenor_y = 9.9167, auc_reopen = 1.0` depend on file ordering.
  Explicitly documented in `REPORT.md`.
- **Warm-up `min_periods=1` on rolling 20 medians** ([intra2.py:269](../codex/intra2.py#L269),
  [intra2.py:288](../codex/intra2.py#L288)): Uses available history during June 2010 warm-up rather
  than requiring 20 prior observations; causal and documented.
- **Internal-NaN precondition in `_rank_correlations`** ([intra2.py:545-552](../codex/intra2.py#L545-L552)):
  Assumes `x` and `y` share identical NaN positions (the bootstrap padding mask). Holds on all kept
  events because `select_events` requires finite `y_15`/`y_30` and `Standardizer.transform` fills
  missing z-scores with `0.0`, but would silently mis-rank if called on partially missing vectors.

---

## Manual timing, walk-forward, trade-rule, bootstrap, and sign audit

1. **Decision, fill, and target clock:** Verified end-to-end.
   - `ta_bars.minute_bars` converts bar-start `ts` to bar-close `ts + 1 min`.
   - `_closes(calendar, k)` returns `e + (k + 1) min`.
   - Reaction window: `_closes(-1) = e` (bar `[e-1, e)`) to `_closes(1) = e+2` (bar `[e+1, e+2)`).
   - Reaction volume: bars closing at `e+1` (`[e, e+1)`) and `e+2` (`[e+1, e+2)`).
   - Pre-event returns: `pre30` from `_closes(-30) = e-29` to `_closes(-1) = e`; `presett_ZN` from
     prior session `15:00` close to `e` (same `front_id` required).
   - State: `rv60_rel` uses 61 closes `[e-60, ..., e]` (ending at `e`, two minutes before decision);
     `on_range_bp` uses `(18:00 prior day, 08:20 current day]`, verified on Mondays
     (`Sunday + 1 day == Monday`).
   - Fill at `_closes(2) = e+3` (one-minute delay after decision `e+2`); exit at
     `_closes(2+h) = e+3+h` (`h in {15, 30}`); delayed sensitivity shifts both fill and exit by +1m.
   - Other-root carry (`carry=True` in `Market.at`) uses `searchsorted(..., side="right") - 1`
     constrained to the same `session_date` and `available <= query`: strictly causal.
2. **Walk-forward & standardization (`walk_forward`, lines 469-529):**
   - Annual expanding fit for year `Y` restricts `train` to
     `frame["year"].lt(Y) & (_closes(frame, 2 + h) < _at_ny(date(Y, 1, 1), time(0, 0)))`.
   - `Standardizer.fit` (1%/99% winsorization, clipped mean, `ddof=0` sd) fits on `train` only.
   - `type_sd = train.groupby("type")[y_col].std(ddof=1)` fits on `train` only and scales both
     in-sample fitted forecasts and OOS forecasts back to yield bp.
   - `primary_threshold = np.median(np.abs(fitted_bp))` uses only in-sample fitted forecasts of the
     same model (both full and M0 compute their own thresholds).
3. **Trade rule, overlap, and costs (`select_events`, `pnl`, `_money`):**
   - Overlap filter skips any later event whose fill `< end_of_hold` of a prior kept event; minimum
     gap between distinct kept events on the same day is 60 minutes (13:00 auction -> 14:00 FOMC),
     so no live holding windows ever overlap.
   - Primary rule trades when `|forecast| >= primary_threshold` (with `forecast == 0` -> flat);
     secondary uses `3 * round_trip_bp`.
   - Costs deduct `1.0` RT per traded event (2 orders at USD 3k DV01) and `2.0` RT for stress.
   - `_daily(ledger)` retains all eligible event-days (including flat days as `0.0`), and `nw_t`
     computes 5-lag Bartlett Newey-West t-statistics.
4. **Calendar-week bootstrap (`week_resamples`, lines 532-542):**
   - `(day.toordinal() - 1) // 7` groups exact ISO Monday-to-Sunday weeks (`date(1, 1, 1)` is a
     Monday with ordinal `1`). Draws 2,000 resamples of nonempty weeks with replacement (`SEED =
     20261207`) and recomputes average-rank Spearman correlation per draw.
5. **Sign verification (hand ledger):**
   - Suppose `P_entry = 100.0`, `P_exit = 99.0` (price down 1%, yield **up** `100 / 6.3 = +15.873 bp`).
   - `_returns("ZN", 100, 99) = (1 - 99/100) * 1e4 / 6.3 = +15.873 bp > 0`.
   - If `forecast = +1.0 bp` (predicts yield up -> short futures), `side_yield = +1`, `gross =
     (+1) * (+15.873) / RT > 0` (short profits on yield rise).
   - If `forecast = -1.0 bp` (predicts yield down -> long futures), `side_yield = -1`, `gross =
     (-1) * (+15.873) / RT < 0` (long loses on yield rise, i.e., long P&L = `-Δy`).
   - Confirmed consistent across `rx_*`, `pre30_ZN`, `presett_ZN`, `twist_TB`, `y_15`, `y_30`,
     `_impulse`, and `pnl`.

---

## Future-bar corruption test

Script: [corruption_test.py](corruption_test.py) · Output:
[corruption_summary.json](corruption_summary.json)

Reproduce:
```sh
USTALPHA_DATA_DIR=data/studies/intra1 uv run --locked python \
  research/signals/INTRA-2/review_agy/corruption_test.py
```

On the real development extract (`2010-06-07`..`2018-12-31`), for **200 stratified kept events**
covering every year (`2010..2018`) and all three event types (`bls`, `auction`, `fomc`), every
minute bar closing strictly after the event's decision close (`bars.index > e + 2 min`) across all
**10 roots** (`ZN, ZT, ZF, ZB, ES, NQ, CL, GC, 6E, 6J`) had its OHLCV overwritten with positive
random noise, and `feature_block` + `assemble_features` were re-executed end-to-end. In addition,
all features and targets in `year >= Y` were overwritten with noise (`N(1e4, 1e3)`) for each tuning
year `Y in {2016, 2017, 2018}` and both horizons (`15, 30`) to test `walk_forward`.

| Check | Result |
| --- | --- |
| Sampled decisions tested | 200 / 200 |
| Roots corrupted per decision | 10 (`ZN, ZT, ZF, ZB, ES, NQ, CL, GC, 6E, 6J`) |
| Features verified per decision | 32 (raw and carried) |
| Max abs diff (raw inputs, prefix `<= t`) | `0.0` |
| Max abs diff (carried inputs, prefix `<= t`) | `0.0` |
| NaN-mask mismatches | `0` |
| Bitwise identical decisions | `200 / 200` |
| Walk-forward `coefficients_scaled` max diff (`2016..2018`, `15m/30m`) | `0.0` |
| Walk-forward `type_target_sd_bp` max diff (`2016..2018`, `15m/30m`) | `0.0` |
| Walk-forward `primary_threshold_bp` max diff (`2016..2018`, `15m/30m`) | `0.0` |
| Overall status | **PASS** (215.39s) |

---

## Checklist

| Check | Status | Evidence or test |
| --- | --- | --- |
| Feature, fit, join and bar timing respect availability, latency and boundaries | PASS | Manual clock trace + 200-decision corruption test (`0.0` max diff across all 32 raw/carried inputs and all walk-forward fits); see Low findings #2 and #3 for ex-post eligibility screens |
| Universe uses historical membership and retains terminal outcomes | FAIL | Finding #1: `load_market` retains phantom Sunday `2018-08-05` from `rolls.parquet`, altering `rv60_rel` on 9 tuning events and the 2018 matrix hash |
| Numeric policies cover missingness, zero denominators, precision, dtypes and time zones | PASS | All 51 QCR leads traced; zero-denominator guards verified; UTC tz-aware timestamps throughout; minor `min_periods=1` warm-up and `_rank_correlations` NaN precondition noted in Finding #4 |
| Position signs, units, tick values, multipliers, fees and rolls reconcile in a hand ledger | PASS | Independent hand ledger confirms yield-up inputs/targets, `side_yield = +1` short futures, long earns `-Δy`, same-contract check in `_settlement_return`, 1 RT primary / 2 RT stress |
| Run reproduces from pinned inputs, code, configuration, environment and seeds | PASS | Deterministic `SEED = 20261207`, `np.random.default_rng`, pinned `uv` lockfile; `test_intra2.py` 8/8 pass |
| Representative inputs meet runtime and memory targets with equivalent outputs | PASS | Full development extract loads in ~4.6s, full feature assembly in ~0.48s |

---

## Scanner evidence (`quant-code-review`)

Command:
`uv run --locked python .claude/skills/quant-code-review/scripts/qcr.py scan research/signals/INTRA-2/codex/intra2.py research/signals/INTRA-2/codex/test_intra2.py --format text`

Parsed 2 files, **54 review leads** (51 in `intra2.py`, 3 in `test_intra2.py`), **0 scan errors**.

| File:Line | Rule | Disposition | Reason |
| --- | --- | --- | --- |
| `intra2.py:200` | QCR305 | Cleared | `front_id.astype(int)`: verified 0 non-integer or NaN values in `rolls.parquet` |
| `intra2.py:205` | QCR303 | Cleared | `pathlib.Path` `/` path-join operator |
| `intra2.py:209` | QCR307 | Cleared | Date-only `session_date` conversion (no intraday tz) |
| `intra2.py:227-228` | QCR303 | Cleared | Positive finite OHLC enforced at line 212; `DURATION[root] > 0` |
| `intra2.py:271` | QCR303 | Cleared | Denominator guarded by `med.where(med.gt(0))` |
| `intra2.py:289` | QCR303 | **Confirmed bug (#1)** | Division itself guarded by `med.where(med.gt(0))`, but `med` includes phantom Sunday `2018-08-05` |
| `intra2.py:303` | QCR303 | Cleared | Positive OHLC validated at line 212; `DURATION["ZN"] > 0` |
| `intra2.py:331` | QCR104 | Cleared | Same-day scheduled event rank (`method="min" - 1`); calendar timestamps known at start of day |
| `intra2.py:373` | QCR104 | **Low finding (#3)** | Full-day `max(tod_ny)` used for `half_day` eligibility screen (flags only 2 Good Fridays in dev) |
| `intra2.py:426, 427, 429` | QCR104 | Cleared | `Standardizer.fit` called exclusively on prior-years `train` slice inside `walk_forward` (line 489) |
| `intra2.py:434` | QCR303, QCR304 | Cleared | Zero sd guarded via `.where(sd.gt(0), 1.0)`; missing standardized values imputed to `0.0` (training mean) |
| `intra2.py:492` | QCR104 | Cleared | `type_sd` fitted strictly on prior-years `train` slice (`year < Y & label_close < cutoff`) |
| `intra2.py:501` | QCR303 | Cleared | `train_scale` validated finite and `> 0` at line 496 |
| `intra2.py:505` | QCR104 | Cleared | Primary threshold = median `|fitted_bp|` on in-sample `train` rows only |
| `intra2.py:518-520` | QCR104 | Cleared | Audit timestamp min/max over `train` rows only |
| `intra2.py:548-549` | QCR104, QCR304 | Cleared | Bootstrap rank centering over valid draw positions; NaN padding becomes `0.0` after centering (see #4 precondition) |
| `intra2.py:551` | QCR303 | Cleared | Guarded `np.divide(..., where=scale > 0)` |
| `intra2.py:578, 580` | QCR104, QCR303 | Cleared | Bootstrap SE (`ddof=1`) and guarded `ic / se if se > 0` |
| `intra2.py:616` | QCR303 | Cleared | Division by positive `round_trip_bp` |
| `intra2.py:653-661` | QCR303, QCR104 | Cleared | Held-out summary means and `trades / years` (guarded `if years`) |
| `intra2.py:682-683` | QCR104 | Cleared | Held-out quintile diagnostic means |
| `intra2.py:722, 724, 727-728, 731` | QCR104, QCR303 | Cleared | Held-out concentration diagnostics; share divisions guarded by `if total > 0` |
| `intra2.py:882, 885, 890` | QCR303, QCR104 | Cleared | Descriptive impulse-response means and 95% bootstrap quantiles; guarded `where=counts > 0` |
| `intra2.py:911-914` | QCR104 | Cleared | Reporting-only `matrix_summary.csv` moments |
| `test_intra2.py:47, 209, 242` | QCR303, QCR104 | Cleared | Synthetic test fixtures and assertions |
