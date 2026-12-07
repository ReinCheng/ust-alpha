# TAD-1 Phase 1: Settings Freeze and Daily/Weekly Engine Adapter

Card C (`TAD-1`) of `research/signals/L0/batch_2026-12-07_ta3.md`: technical-analysis catalogue
(`research/lit/technical_analysis/catalogue.md`, families 1-4 and 6-9) re-read on daily and
weekly bars of CME Treasury futures (`ZN` decision; `ZF`, `TN`, `ZB`, `UB` replication).

**Phase-1 freeze:** zero returns, P&L, forecasts-versus-outcomes, or conditional statistics were
computed on `data/studies/l0b10`. Only structural row, session, week, month, roll, and fallback
counts were checked. All unit and causality tests run on synthetic bars.

---

## 1. Settings Count by Family and Horizon (`settings.csv`)

| Family | Catalogue IDs included | Daily | Weekly | Total | `duplicates_trend1=true` |
|---|---|---:|---:|---:|---:|
| 1. `trend` | `T01`-`T22` | 22 | 22 | 44 | 3 (`T03_daily`, `T07_daily`, `T08_daily`) |
| 2. `oscillators` | `R01`-`R13` | 13 | 13 | 26 | 0 |
| 3. `volatility` | `V01`-`V06` | 6 | 6 | 12 | 0 |
| 4. `levels` | `S01`, `S03`-`S05`, `S07`-`S17` (daily); `S04`-`S05`, `S07`-`S12`, `S16`-`S17` (weekly) | 17 | 10 | 27 | 0 |
| 6. `volume` | `U01`-`U05` | 5 | 5 | 10 | 0 |
| 7. `candlesticks` | `K01`-`K06` | 6 | 6 | 12 | 0 |
| 8. `patterns` | `P01`-`P06` | 6 | 6 | 12 | 0 |
| 9. `multi_timeframe` | `X01`-`X03` (daily); `X01`-`X02` (weekly) | 3 | 2 | 5 | 0 |
| **Total** | | **78** | **70** | **148** | **3** |

Excluded per Card C:
- **Family 5 (`M01`-`M03`, intraday momentum):** intraday 08:20/15:00-to-14:25 -> 14:55 clock rules
  outside families 1-4 and 6-9.
- **Family 10 (`I01`-`I02`, ES-ZN intermarket):** outside families 1-4 and 6-9.

---

## 2. Extract Structural Verification (`data/studies/l0b10`, Counts Only)

Verified with `daily_adapter.build_daily_market(..., strict_rolls=True)` on the development-only
extract (`2010-06-07..2018-12-31`; no returns or cost values printed):

| Root | Raw 1m rows kept | Front roll sessions | Marked daily bars | Span | Weekly bars | Monthly bars | Rolls | C1 mark fallbacks | Missing 15:00 fill fallbacks | Weeks with mid-week roll |
|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|
| `ZF` | 2,971,142 | 2,203 | 2,142 | `2010-06-08..2018-12-31` | 448 | 103 | 34 | 0 | 1 | 22 |
| `ZN` | 3,383,363 | 2,203 | 2,142 | `2010-06-08..2018-12-31` | 448 | 103 | 34 | 0 | 0 | 19 |
| `TN` | 792,429 | 767 | 744 | `2016-01-12..2018-12-31` | 156 | 36 | 12 | 4 | 5 | 10 |
| `ZB` | 3,012,374 | 2,203 | 2,142 | `2010-06-08..2018-12-31` | 448 | 103 | 34 | 0 | 0 | 19 |
| `UB` | 2,172,568 | 2,203 | 2,142 | `2010-06-08..2018-12-31` | 448 | 103 | 34 | 1 | 4 | 20 |

Data hygiene notes confirmed on `l0b10`:
- **TN pre-launch drop:** 12,207 rows before `2016-01-11` (older contract) are dropped, leaving
  792,429 rows. `TNH6` (`instrument_id=45290`) has 191 rows on launch day `2016-01-11`, and the
  volume-based `rolls.parquet` begins its TN front series on `2016-01-12` (just as `ZF`/`ZN`/`ZB`/`UB`
  bars start `2010-06-07` and `rolls.parquet` starts `2010-06-08`).
- **Unmarked sessions (61 on `ZF`/`ZN`/`ZB`/`UB`, 23 on `TN`):** scheduled CME early-close holidays
  (e.g. Good Friday, Thanksgiving / Black Friday 13:15 closes, Christmas Eve, July 4, Hurricane
  Sandy `2012-10-29`) plus a 1-bar Sunday row (`2018-08-05` at 17:59 NY). All are cleanly excluded
  by the PROCESS 2b C1 14:00-14:59 mark requirement.
- **Roll coverage:** 100% of roll sessions (`34/34` on `ZF`/`ZN`/`ZB`/`UB`, `12/12` on `TN`) have
  both a valid C1 15:00 mark and a 15:00 fill bar for the incoming front contract on the roll
  session. Zero duplicate `(instrument_id, ts)` rows exist in any root.

---

## 3. Every Reading and Convention Chosen

### 3.1 Bar construction, causality cutoff, rolls, and fills (`daily_adapter.py`)

1. **Strictly causal daily OHLCV at 15:00 New York:** a CME session runs 18:00 NY (prior evening)
   to 17:00 NY (session date). Because the decision is made at the **15:00:00 NY mark**, daily
   `open`, `high`, `low`, `close`, and `volume` aggregate **only** one-minute bars of that
   `(session_date, instrument_id)` closing at or before `15:00:00 NY` (overnight bars with
   `ny_date < session_date` plus on-day bars with start minute `<= 14:59 NY`). Post-15:00 bars
   (`15:00..16:59 NY`) are excluded from daily OHLCV so no daily bar peeks past the decision clock.
2. **PROCESS 2b C1 mark and missing 15:00 fill bar:** `close` is the 14:59 NY bar close (fallback:
   last bar in `14:00-14:59 NY` of the same contract and session; `close_time` is stamped at
   `15:00:00 NY` UTC because the trader confirms a missing 14:59 bar at 15:00:00 NY). Sessions with
   no `14:00-14:59 NY` bar are skipped; the next return spans the holiday within one contract and
   counts as one return. `fill_price` is the close of the `15:00 NY` bar (`15:01:00 NY` UTC); if
   that 1-minute bar is absent (1 session on `ZF`, 5 on `TN`, 4 on `UB`, 0 on `ZN`/`ZB`), it
   forward-fills from the last bar closing `<= 15:01 NY` in that contract and session (the 15:00
   mark itself), matching `ustalpha.ta.engine._price_at` and never peeking at `15:02+`.
3. **Causal forward ratio-chaining across rolls:** quarterly Treasury futures front segments last
   only ~63 sessions (~13 weeks), which is shorter than the warm-up of daily indicators such as
   Ichimoku (78 sessions), Bollinger Squeeze (120 sessions), 52-week high/low (252 sessions), and
   nearly all weekly indicators. Continuous daily OHLCV bars therefore chain **forward causally**
   from session 0: whenever the front switches from `c_prev` on session `d_{t-1}` to `c_curr` on
   session `d_t`, the cumulative scale factor multiplies by
   `close(d_{t-1}, c_prev) / close(d_{t-1}, c_curr)`. This preserves exact same-contract
   close-to-close returns, gaps, true ranges, candle geometry, and percentage bands while using
   strictly data timestamped `<= t` (passes `assert_causal`). Raw unadjusted front-contract OHLC
   (`raw_open`, `raw_high`, `raw_low`, `raw_close`) is retained alongside for round-number rules.
4. **Compatibility with `src/ustalpha/ta/` unchanged:** `ustalpha.ta.families_b._core.check_bars`
   asserts a constant `instrument_id` within a segment, and `families_a.u02`/`u03` group by
   `tod_ny`. The adapter passes a clean `ustalpha.ta` bar view with `instrument_id = 0`,
   `tod_ny = 900` (15:00 NY), and `on_day = True`, keeping actual dated `front_instrument_id` on
   the full continuous frame. This lets all `families_a`, `families_b.candles`, and
   `families_b.patterns` rules run unchanged.
5. **Weekly and monthly bars:** aggregated from continuous daily bars by ISO week (`(iso_year,
   iso_week)`) and calendar month (`(year, month)`). The weekly bar closes on the week's last
   marked session at 15:00 NY (Friday, or Thursday when Friday is a holiday). Weekly targets are
   capped in weeks (`max_hold = 12`) and then expanded causally onto the daily session grid
   (Monday-Thursday sessions hold the prior completed week's decision) so daily and weekly
   settings enter the same `(sessions, settings)` daily net P&L matrix for joint Romano-Wolf
   stepdown (stationary bootstrap, mean block 10 sessions, 2,000 draws, fixed seed) and Hansen SPA.
6. **Execution, rolls, `max_hold`, and costs:**
   - Holding cap (`cap_hold`): any uninterrupted non-zero target run is capped at `20` sessions
     (daily) or `12` weeks (weekly). Once capped to `0`, the position stays flat until the rule's
     raw target either flips sign or goes flat and starts a new run (preventing artificial churn
     re-entry on continuous flip rules like `T01`).
   - Roll execution: on the marked session `d_{t-1}` before a front switch, exiting contract
     `c_{t-1}` and entering `c_t` costs `|w_prev| + |w_new|` orders (continuing `+1 -> +1` pays 2
     roll orders; entering fresh `0 -> +1` opens directly in `c_t` for 1 order; closing `+1 -> 0`
     closes `c_{t-1}` only for 1 order; flipping `+1 -> -1` pays 2 orders). Every daily return is
     strictly same-contract `(fill_price[t] / prev_same_fill_price[t] - 1) * 1e4 / DURATION[root]`
     with `ustalpha.ta.engine.DURATION`.
   - End of sample: any open position on the final marked session is closed at that session's
     15:00 fill so trade-level sums reconcile identically with daily mark-to-market sums.
   - Decision cost: `desk-v1` per order at **USD 3k DV01** loaded from `desk_cost.toml` (never
     printed). Stress cost: `tick-v1` (one tick + USD 2.50 per contract per round trip, half per
     order at each leg's fill price).

### 3.2 Rule readings by family

- **Family 1 (`trend`, `T01`-`T22`):** exact `ustalpha.ta.families_a` rules on daily continuous
  bars (parameters in sessions, `max_hold=20`) and weekly continuous bars (parameters in weeks,
  `max_hold=12`).
  - `duplicates_trend1=true` on **`T03_daily`** (`EMA(12)/EMA(26)`, adjacent to TREND-1's daily
    EWMA crossovers `(8,32)`/`(16,64)`), **`T07_daily`** (`Donchian(20/10)`, exact match to
    TREND-1 Secondary #3 except TAD-1's 20-session cap), and **`T08_daily`** (`Donchian(55/20)`,
    exact match to TREND-1 Secondary #3 except TAD-1's 20-session cap). Weekly `T03`/`T07`/`T08`
    and daily SMA/MACD rules (`T01`, `T02`, `T04`) are marked `false` because TREND-1 is daily
    EWMA/Donchian only.
- **Family 2 (`oscillators`, `R01`-`R13`) & Family 3 (`volatility`, `V01`-`V06`):** exact
  `ustalpha.ta.families_a` rules on daily and weekly continuous bars. Note that `V01_weekly`
  (120-week squeeze lookback on 20-week Bollinger bandwidth = 139 weeks warm-up) leaves ~309
  active weeks on `ZF`/`ZN`/`ZB`/`UB` and only ~17 weeks on `TN` (156 total weeks).
- **Family 4 (`levels`, `S01`-`S17`):** session-clock rules re-read as daily and weekly analogues
  (using completed prior periods only, zero lookahead):
  - `S01_daily`: weekly opening-range breakout (Monday / first marked session high-low, traded
    Tue-Fri, one entry per week, exit opposite side or week end). Omitted on weekly.
  - `S02` (10:30-11:00 quiet intraday clock) and `S06` (18:00-08:19 overnight vs RTH intraday
    split): purely intraday clock constructs with no daily-close analogue; omitted on both
    horizons.
  - `S03_daily`: monthly initial balance (first 5 marked sessions of calendar month; first later
    daily close in that month beyond IB; exit back inside IB or month end). Omitted on weekly.
  - `S04w_daily`, `S04m_daily`, `S04_weekly`: prior completed week and prior completed month
    high/low breakouts on daily bars, and prior completed month high/low breakout on weekly bars
    (exit back inside by 25% of prior range).
  - `S05w_daily`, `S05m_daily`, `S05_weekly`: prior completed week and month high/low rejections
    on daily bars, and prior completed month rejection on weekly bars (print beyond level, close
    back inside -> fade to opposite level).
  - `S07_daily`/`S08_daily` and `S07_weekly`/`S08_weekly`: weekly floor pivots (`P, R1, S1` from
    prior completed week) traded on daily bars, and monthly floor pivots (from prior completed
    month) traded on weekly bars (fade and breakout).
  - `S09_daily`/`S10_daily` and `S09_weekly`/`S10_weekly`: month-to-date anchored VWAP on daily
    bars and year-to-date anchored VWAP on weekly bars (trend and `+/-2` volume-weighted sd fade).
  - `S11_daily`/`S12_daily` and `S11_weekly`/`S12_weekly`: round numbers (`0.50` pt whole and half
    points) evaluated strictly on **raw unadjusted front-contract prices** (never on ratio-chained
    prices, and never across a contract switch). `S11` resets fresh touches weekly (daily bars) or
    monthly (weekly bars); exit at 8 ticks from level or 6 bars. `S12` requires a 2-tick close
    through a whole/half point within the same contract.
  - `S13_daily`/`S14_daily`: prior completed week's 70% Market Profile Value Area (built from
    continuous-scaled 1-minute bars of the prior week via `families_b.levels.value_area`), traded
    on daily bars (80% re-entry rule and open-outside follow). Omitted on weekly (a 4-bar month
    cannot cleanly run a 2-bar re-entry rule).
  - `S15_daily`: weekend gap fade — Monday open vs prior Friday 15:00 close, entered at Monday
    15:00 only if the gap remains unfilled through Monday 15:00, exited on touch of prior Friday
    close or Friday close (4 sessions). Omitted on weekly.
  - `S16_daily`/`S16_weekly`: 60-bar Fibonacci pullback (`ATR(14)`, 38.2%-61.8% zone, 78.6%
    invalidation) directly on daily and weekly continuous bars.
  - `S17_daily`/`S17_weekly` (Card C addition): **52-week high/low breakout** — 252-session high/low
    breakout on daily bars (exit opposite 20-session extreme, `max_hold=20`) and 52-week high/low
    breakout on weekly bars (exit opposite 12-week extreme, `max_hold=12`).
- **Family 6 (`volume`, `U01`-`U05`):** exact `ustalpha.ta.families_a` rules on daily and weekly
  continuous bars. Setting `tod_ny = 900` uniformly makes `U02`/`U03` compare each bar's volume to
  its trailing 20-session (or 20-week) median volume even on C1 fallback days.
- **Family 7 (`candlesticks`, `K01`-`K06`):** exact `ustalpha.ta.families_b.candles` rules on
  daily and weekly continuous bars (strict Nison gap conditions kept unchanged; `K05`/`K06` may be
  sparse on near-24-hour Treasury futures).
- **Family 8 (`patterns`, `P01`-`P06`):** exact `ustalpha.ta.families_b.patterns` (Lo, Mamaysky,
  and Wang 2000 on 38-bar rolling closes, `l=35`, `d=3`, CV bandwidth `x 0.3`, 1.5% / 0.75%
  bands, plus `P06` flag) on daily closes (LMW's original daily-close horizon) and weekly closes.
- **Family 9 (`multi_timeframe`, `X01`-`X03`):** daily/weekly/monthly hierarchy reusing
  `ustalpha.ta.families_b.multitf` causal `align_to` semantics (only completed higher-timeframe
  bars with `close_time <= t` are visible):
  - `X01_daily`: completed weekly `SMA(20)` trend + daily `RSI(2)` 10/90 pullback -> exit daily
    `SMA(5)`.
  - `X02_daily`: completed weekly `SMA(20)` trend + daily `Donchian(20/10)` breakout.
  - `X03_daily`: `C vs SMA(20)` aligned across daily, completed weekly, and completed monthly bars.
  - `X01_weekly` / `X02_weekly`: completed monthly `SMA(20)` trend + weekly `RSI(2)` / weekly
    `Donchian(20/10)`. `X03_weekly` is omitted because a quarterly `SMA(20)` requires 5 years of
    warm-up (exceeding TN's 3-year development span and consuming >58% of ZN's).

---

## 4. Open Questions Before Phase 2

1. **`S11` round-number 8-tick exit on daily/weekly scale:** keeping the catalogue's literal 8-tick
   exit (`8/64 = 0.125` pt in ZN, ~2 bp) is parameter-faithful, though a single daily bar typically
   moves 5-6 bp so most `S11` trades will exit after 1 session rather than 6. Confirm keeping the
   literal 8-tick parameter (no tuning) vs dropping the tick target on daily/weekly.
2. **`T03_daily` (`EMA(12)/EMA(26)`) `duplicates_trend1` flag:** flagged `true` conservatively
   because Card C mentions "EWMA crossovers, Donchian 20/55 at daily scale", even though `TREND-1`
   uses volatility-scaled `(8,32)`, `(16,64)`, `(32,128)`, `(64,256)` EWMAs rather than unscaled
   `(12,26)`. Also note `T07_daily` and `T08_daily` carry TAD-1's 20-session `max_hold` cap,
   whereas `TREND-1` Secondary #3 has no 20-session cap. Confirm whether all three stay included
   in the joint 148-setting Romano-Wolf matrix (and merely deferred to `TREND-1` if rejected) or
   excluded from the family test.
3. **Romano-Wolf scope across horizons:** confirm running one joint Romano-Wolf / SPA test over
   all 148 settings (78 daily + 70 weekly) per contract using aligned daily net P&L (as Card C
   states: "Romano-Wolf stepdown on the daily net mean over all settings, stationary bootstrap,
   mean block 10 sessions, 2,000 draws, fixed seed"), plus reporting daily-only and weekly-only
   diagnostics alongside.
4. **`V01_weekly` and `X01_weekly`/`X02_weekly` warm-up on `TN` (2016-2018 = 156 weeks / 36
   months):** `V01_weekly` has only ~17 active weeks on `TN` and monthly `SMA(20)` leaves 16
   active months on `TN`. Confirm keeping them in `TN` replication with `n_trades` reported (NaN
   `t` if 0 trades, handled cleanly by `ustalpha.ta.stats.family_test`).
5. **Pytest collection of `test_daily_adapter.py`:** `pyproject.toml` sets `testpaths = ["tests",
   ".claude/skills"]`, so `make check` does not collect `research/signals/L0/agy/tad1/test_daily_adapter.py`
   automatically; it runs via `uv run --locked pytest research/signals/L0/agy/tad1/test_daily_adapter.py`.
