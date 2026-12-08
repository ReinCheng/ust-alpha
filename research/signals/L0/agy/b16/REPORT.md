# L0 Batch 16 Sleeve Screen: M15-M18 (Antigravity)

Screen of cards M15 (`SLOPEMOM-1`), M16 (`CONVX-1`), M17 (`VRPZN-1`), and M18 (`PCR-1`) from
`research/signals/L0/batch_2026-12-07_b16_sleeves.md`. All runs use the shared harness
`src/ustalpha/screen/` at USD 3k DV01 per leg (`desk-v1`), on development (`2010-06-07..2018-12-31`)
and validation (`2019-01-01..2022-12-31`). Nothing dated `2023-01-01` or later was read.

## Summary Verdict

**Zero of four cards pass L0 (0/4). Zero of four cards pass book admission (0/4).**

- **M15 `SLOPEMOM-1`**: closest miss. Positive in every development year (2010-2018; NW t `+2.37`,
  Sharpe `0.73`), and positive in validation (`+0.0528 bp/day`, Sharpe `0.26`). Fails L0 only on
  the per-trade validation MDE power gate (`18.94 > 13.67 bp/trade`, 23 runs in 8.5 years). Fails
  book admission on three concentration checks: development single-year share `41.9% > 40%`,
  validation ex-best-5 mean `-0.0197 <= 0 bp/day`, and validation single-year share `101.5% > 60%`.
- **M16 `CONVX-1`**: negative in both development (`-0.0223 bp/day`, NW t `-0.75`) and validation
  (`-0.0052 bp/day`, NW t `-0.12`). Buying 10 weekdays after a GSW 10y yield low catches pullbacks,
  not the live convexity squeeze.
- **M17 `VRPZN-1`**: wrong sign in development (`-0.0730 bp/day`, NW t `-1.66`, Sharpe `-0.55`).
  Modestly positive in validation (`+0.0560 bp/day`, NW t `+0.62`), but ex-best-5 is negative
  (`-0.0668`) and 2022 accounts for `85.6%` of validation net. The term-structure secondary is
  negative in both windows.
- **M18 `PCR-1`**: negative in both development (`-0.0156 bp/day`, NW t `-0.71`) and validation
  (`-0.0261 bp/day`, NW t `-0.35`). The looser `+-1.0` secondary is worse in development (NW t
  `-1.87`) and still negative in validation (`-0.08`).

| Card | Variant | L0 | Book Cand. | Dev Net (bp/d) | Dev NW t | Dev Sharpe | Dev Trades | Val Net (bp/d) | Val NW t | Val Sharpe | Val Trades | Corr EOM-1 | Holm p (2s, Dev / Val) |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| M15 SLOPEMOM-1 | `SLOPEMOM-1/H1/lb63` | FAIL | NO | +0.1468 | +2.37 | +0.73 | 23 | +0.0528 | +0.57 | +0.26 | 11 | +0.1086 | — |
| M15 SLOPEMOM-1 | `SLOPEMOM-1/S1/lb126` | FAIL | NO | +0.0108 | +0.17 | +0.05 | 15 | +0.1170 | +1.24 | +0.57 | 7 | +0.0961 | 0.8622 / 0.2145 |
| M16 CONVX-1 | `CONVX-1/H1/chg15bp` | FAIL | NO | -0.0223 | -0.75 | -0.23 | 17 | -0.0052 | -0.12 | -0.04 | 6 | +0.1127 | — |
| M16 CONVX-1 | `CONVX-1/S1/chg10bp` | FAIL | NO | -0.0032 | -0.10 | -0.03 | 18 | -0.0017 | -0.04 | -0.01 | 8 | +0.1180 | 0.9219 / 0.9704 |
| M17 VRPZN-1 | `VRPZN-1/H1/vrp30` | FAIL | NO | -0.0730 | -1.66 | -0.55 | 37 | +0.0560 | +0.62 | +0.25 | 25 | +0.0430 | — |
| M17 VRPZN-1 | `VRPZN-1/S1/term_nf` | FAIL | NO | -0.0387 | -0.89 | -0.29 | 55 | -0.1320 | -1.23 | -0.61 | 33 | +0.0337 | 0.3760 / 0.2168 |
| M18 PCR-1 | `PCR-1/H1/z15` | FAIL | NO | -0.0156 | -0.71 | -0.21 | 14 | -0.0261 | -0.35 | -0.15 | 17 | +0.0256 | — |
| M18 PCR-1 | `PCR-1/S1/z10` | FAIL | NO | -0.0756 | -1.87 | -0.54 | 30 | -0.0092 | -0.08 | -0.04 | 20 | -0.0356 | 0.0612 / 0.9356 |

![Cumulative net P&L for H1 of M15-M18](fig1_cumulative_net_bp.png)

![Annualized net Sharpe for H1 of M15-M18](fig2_dev_vs_val_sharpe.png)

---

## Card-by-Card Results

### M15: SLOPEMOM-1 (2s10s time-series momentum)

- **Verdict:** L0 **FAIL** (power gate only); Book admission **FAIL** (3 of 8 checks failed).
- **H1 (`SLOPEMOM-1/H1/lb63`, legs ZT / ZN, DV01-neutral):**
  - **Development (2,142 sessions, 2,141 active, 23 trades):** Gross `+0.1492 bp/day` (`+13.89 bp/trade`,
    `154.0x` round trip), Net `+0.1468 bp/day` (`+13.67 bp/trade`, USD `440/day`), NW t `+2.37`
    (gross `+2.41`), Sharpe `0.73` (gross `0.74`). Turnover `10.74 units/yr`, rolls `15.87 units/yr`
    (68 roll orders, 0 roll gaps). Top-5 trade share `92.1%`, best-day share `6.0%`.
  - **L0 gates:** `net_t_ge_2` PASS (`+2.37`), `sign_right_2_of_3` PASS (`3/3`), `positive_2016_18`
    PASS (`+123.14 bp`), `gross_ge_3x_round_trip` PASS (`154.0x`), `mde_per_trade_le_dev_mean` FAIL
    (validation MDE `18.94 bp/trade` vs dev mean `13.67 bp/trade` at expected `10.74` val trades).
  - **Sub-periods (dev):** `2010-12: +144.44 bp` (9 trades, t `+1.61`), `2013-15: +46.86 bp` (8
    trades, t `+0.58`), `2016-18: +123.14 bp` (6 trades, t `+2.25`).
  - **Validation (999 sessions, 998 active, 11 trades):** Gross `+0.0553 bp/day` (`+5.02 bp/trade`,
    `55.6x` RT), Net `+0.0528 bp/day` (`+4.80 bp/trade`, USD `158/day`), NW t `+0.57`, Sharpe `0.26`.
    Turnover `11.00 units/yr`, rolls `16.00 units/yr` (32 roll orders, 0 roll gaps). Top-5 trade
    share `225.6%`, best-day share `37.3%`.
  - **Long vs Short (`+1` = steepener long ZT/short ZN; `-1` = flattener short ZT/long ZN):**
    - Dev: steepeners 11 trades (`+4.84 bp/trade`, sum `+53.23 bp`), flatteners 12 trades
      (`+21.77 bp/trade`, sum `+261.21 bp`).
    - Val: steepeners 5 trades (`-5.31 bp/trade`, sum `-26.56 bp`), flatteners 6 trades
      (`+13.22 bp/trade`, sum `+79.34 bp`).
  - **By year (net bp):** 2010 `+10.17`, 2011 `+131.68`, 2012 `+2.59`, 2013 `+21.15`, 2014
    `+12.69`, 2015 `+13.02`, 2016 `+74.32`, 2017 `+41.11`, 2018 `+7.72` | 2019 `-16.44`, 2020
    `-16.19`, 2021 `+31.85`, 2022 `+53.56`.
  - **Admission checks:**
    - PASS: `dev_mean_net > 0` (`+0.1468`), `val_mean_net > 0` (`+0.0528`), `dev_nw_t >= 1`
      (ledger t `+2.29`), `dev_mean_ex_best5 > 0` (`+0.1102`), `corr_eom1 < 0.3` (`+0.1086`;
      booked `-0.0041`, MTM `+0.1086`).
    - FAIL: `dev_year_share <= 40%` (`41.88%`, 2011), `val_mean_ex_best5 > 0` (`-0.0197`),
      `val_year_share <= 60%` (`101.48%`, 2022).
- **Secondary (`SLOPEMOM-1/S1/lb126`):** Dev net `+0.0108 bp/day` (15 trades, NW t `+0.17`, Sharpe
  `0.05`, Holm two-sided `p = 0.8622`, one-sided `p = 0.4311`); Val net `+0.1170 bp/day` (7 trades,
  NW t `+1.24`, Sharpe `0.57`, Holm two-sided `p = 0.2145`, one-sided `p = 0.1073`). Fails L0 and
  book admission.

### M16: CONVX-1 (convexity hedging at multi-year lows)

- **Verdict:** L0 **FAIL**; Book admission **FAIL**.
- **H1 (`CONVX-1/H1/chg15bp`, leg ZN, long-only):**
  - **Development (2,142 sessions, 148 active, 17 trades):** Gross `-0.0218 bp/day` (`-2.75 bp/trade`,
    `-50.5x` RT), Net `-0.0223 bp/day` (`-2.81 bp/trade`, sum `-47.81 bp`), NW t `-0.75`, Sharpe
    `-0.23`. Turnover `4.00 units/yr`, 1 roll order, 0 roll gaps.
  - **L0 gates:** Fails `net_t_ge_2` (`-0.75`), `sign_right_2_of_3` (`1/3`), `gross_ge_3x_round_trip`
    (`-50.5x`), `mde_per_trade_le_dev_mean` (`9.47 > -2.81`). Passes only `positive_2016_18` (`+4.96 bp`).
  - **Sub-periods (dev):** `2010-12: -46.37 bp` (9 trades), `2013-15: -6.40 bp` (5 trades),
    `2016-18: +4.96 bp` (3 trades, all in 2016; 0 in 2017-2018).
  - **Validation (999 sessions, 56 active, 6 trades):** Gross `-0.0049 bp/day` (`-0.82 bp/trade`),
    Net `-0.0052 bp/day` (`-0.87 bp/trade`, sum `-5.23 bp`), NW t `-0.12`, Sharpe `-0.04`. Turnover
    `3.00 units/yr`, 0 roll orders.
  - **Long vs Short:** Long-only by rule (17 dev trades, 6 val trades; 0 shorts).
  - **By year (net bp):** 2010 `-25.78`, 2011 `-18.77`, 2012 `-1.82`, 2013 `0.00`, 2014 `-20.34`,
    2015 `+13.94`, 2016 `+4.96`, 2017 `0.00`, 2018 `0.00` | 2019 `-16.21`, 2020 `+10.98`, 2021
    `0.00`, 2022 `0.00`.
  - **Admission checks:** Fails every return, t-stat, ex-best-5, and year-share check. Passes only
    `corr_eom1 < 0.3` (`+0.1127`; booked `-0.0118`, MTM `+0.1127`).
  - **Mechanism note:** The 10-weekday GSW publication lag delays entry by two calendar weeks after
    the multi-year yield low, missing any immediate convexity-hedging impulse.
- **Secondary (`CONVX-1/S1/chg10bp`):** Dev net `-0.0032 bp/day` (18 trades, NW t `-0.10`, Sharpe
  `-0.03`, Holm two-sided `p = 0.9219`, one-sided `p = 0.5390`); Val net `-0.0017 bp/day` (8 trades,
  NW t `-0.04`, Sharpe `-0.01`, Holm two-sided `p = 0.9704`, one-sided `p = 0.5148`). Fails L0 and
  book admission.

### M17: VRPZN-1 (the ZN volatility risk premium)

- **Verdict:** L0 **FAIL**; Book admission **FAIL**.
- **H1 (`VRPZN-1/H1/vrp30`, leg ZN):**
  - **Development (2,142 sessions, 390 active, 37 trades):** Gross `-0.0720 bp/day` (`-4.17 bp/trade`,
    `-76.7x` RT), Net `-0.0730 bp/day` (`-4.23 bp/trade`, sum `-156.36 bp`), NW t `-1.66`, Sharpe
    `-0.55`. Turnover `8.40 units/yr`, 6 roll orders, 0 roll gaps. The 156-week z-score warmup
    leaves `2010-12` flat.
  - **L0 gates:** Fails all 5 gates.
  - **Sub-periods (dev):** `2010-12: 0.00 bp` (0 trades, warmup), `2013-15: -134.37 bp` (20 trades),
    `2016-18: -21.99 bp` (17 trades).
  - **Validation (999 sessions, 275 active, 25 trades):** Gross `+0.0576 bp/day` (`+2.30 bp/trade`,
    `42.4x` RT), Net `+0.0560 bp/day` (`+2.24 bp/trade`, sum `+55.98 bp`), NW t `+0.62`, Sharpe
    `+0.25`. Turnover `12.50 units/yr`, 3 roll orders. Top-5 trade share `259.2%`.
  - **Long vs Short:**
    - Dev: long 21 trades (`-1.55 bp/trade`, sum `-32.49 bp`), short 16 trades (`-7.74 bp/trade`,
      sum `-123.86 bp`).
    - Val: long 10 trades (`-0.99 bp/trade`, sum `-9.90 bp`), short 15 trades (`+4.39 bp/trade`,
      sum `+65.88 bp`).
  - **By year (net bp):** 2010-2012 `0.00` (warmup), 2013 `+16.01`, 2014 `-61.28`, 2015 `-89.11`,
    2016 `-10.40`, 2017 `-7.37`, 2018 `-4.22` | 2019 `+37.44`, 2020 `-7.81`, 2021 `-21.58`, 2022
    `+47.93`.
  - **Admission checks:** Passes only `val_mean_net > 0` (`+0.0560`) and `corr_eom1 < 0.3`
    (`+0.0430`; booked `+0.0283`, MTM `+0.0430`). Fails dev mean (`-0.0730`), dev NW t (`-1.64`),
    dev ex-best-5 (`-0.1058`), val ex-best-5 (`-0.0668`), dev year share (`None`), and val year
    share (`85.62%`, 2022).
- **Secondary (`VRPZN-1/S1/term_nf`, near minus far CM30 ATM IV):** Dev net `-0.0387 bp/day` (55
  trades, NW t `-0.89`, Sharpe `-0.29`, Holm two-sided `p = 0.3760`, one-sided `p = 0.8120`); Val
  net `-0.1320 bp/day` (33 trades, NW t `-1.23`, Sharpe `-0.61`, Holm two-sided `p = 0.2168`,
  one-sided `p = 0.8916`). Negative on both long and short sides in both windows. Fails L0 and
  book admission.

### M18: PCR-1 (option positioning extremes)

- **Verdict:** L0 **FAIL**; Book admission **FAIL**.
- **H1 (`PCR-1/H1/z15`, leg ZN):**
  - **Development (2,142 sessions, 150 active, 14 trades):** Gross `-0.0151 bp/day` (`-2.32 bp/trade`,
    `-42.7x` RT), Net `-0.0156 bp/day` (`-2.39 bp/trade`, sum `-33.43 bp`), NW t `-0.71`, Sharpe
    `-0.21`. Turnover `3.27 units/yr`, 3 roll orders, 0 roll gaps. `2010-12` is flat during the
    156-week warmup.
  - **L0 gates:** Fails all 5 gates.
  - **Sub-periods (dev):** `2010-12: 0.00 bp` (0 trades, warmup), `2013-15: -3.64 bp` (5 trades),
    `2016-18: -29.78 bp` (9 trades).
  - **Validation (999 sessions, 267 active, 17 trades):** Gross `-0.0251 bp/day` (`-1.48 bp/trade`,
    `-27.1x` RT), Net `-0.0261 bp/day` (`-1.54 bp/trade`, sum `-26.10 bp`), NW t `-0.35`, Sharpe
    `-0.15`. Turnover `8.25 units/yr`, 4 roll orders.
  - **Long vs Short:**
    - Dev: long 5 trades (`-2.61 bp/trade`, sum `-13.07 bp`), short 9 trades (`-2.26 bp/trade`,
      sum `-20.36 bp`).
    - Val: long 12 trades (`-1.20 bp/trade`, sum `-14.38 bp`), short 5 trades (`-2.34 bp/trade`,
      sum `-11.72 bp`).
  - **By year (net bp):** 2010-2012 `0.00` (warmup), 2013 `-13.58`, 2014 `+11.40` (0 new entries;
    carry from late-2013 trade), 2015 `-1.46`, 2016 `-18.33`, 2017 `+13.52`, 2018 `-24.98` | 2019
    `+38.12`, 2020 `-20.66`, 2021 `-31.05`, 2022 `-12.51`.
  - **Admission checks:** Fails every return, t-stat, ex-best-5, and year-share check. Passes only
    `corr_eom1 < 0.3` (`+0.0256`; booked `+0.0004`, MTM `+0.0256`).
- **Secondary (`PCR-1/S1/z10`, threshold `+-1.0`):** Dev net `-0.0756 bp/day` (30 trades, NW t
  `-1.87`, Sharpe `-0.54`, Holm two-sided `p = 0.0612`, one-sided `p = 0.9694`); Val net
  `-0.0092 bp/day` (20 trades, NW t `-0.08`, Sharpe `-0.04`, Holm two-sided `p = 0.9356`, one-sided
  `p = 0.5322`). Fails L0 and book admission.

---

## Literal Rulings Frozen Before Computing Returns

Every ruling below was written in `screen_b16_agy.py`'s docstring before running any card:

1. **Holdout sealing and cross-window continuity:** Every non-price loader filters `date <= w.end`
   and opens only `year <= w.end.year` Parquet partitions, raising `HoldoutSealedError` on any
   request dated `>= 2023-01-01`. Validation builds rolling windows and schedules causally from
   `2010-06-07` through `2022-12-31` so 156-week z-scores and the 21-session rebalance grid do not
   artificially reset on `2019-01-01`.
2. **Hold-5-sessions overlap rule (M16, M17, M18):** Each trigger sets `+-1` unit for 5 marked
   sessions (marks `k..k+4`, closing at mark `k+5`). Positions do not stack above `+-1` unit: a
   same-sign trigger refreshes the 5-session countdown; an opposite-sign trigger flips immediately
   with a fresh 5-session countdown; non-trigger readings do not cut short an active hold.
3. **Weekly clock and 156-week z-score (M17, M18):** One observation per ISO calendar week, taken
   as the last valid session of that week (Friday, or Thursday on Friday holidays). Trailing
   156-week z-score `(x_t - mean(x[t-155..t])) / sd(x[t-155..t])` (`ddof=1`, `min_periods=156`,
   strictly causal). This full 3-year warmup leaves `2010-12` flat.
4. **M15 GSW zero yields and rebalance cadence:** Uses `SVENY02` and `SVENY10` from
   `ustalpha.data.gsw.load_gsw_curve()`, dropping blank holiday rows, with the documented 10-weekday
   `available_at` lag. Rebalances every 21 marked ZT/ZN sessions from index 0 (`2010-06-08`).
   Positive slope change -> steepener `(ZT +1, ZN -1)`; negative -> flattener `(ZT -1, ZN +1)`.
5. **M16 GSW 10y series:** Uses `SVENY10` (zero yield, matching M15) with the same 10-weekday lag,
   requiring `y10_t <= min(y10[t-251..t])` and `(y10_t - y10_{t-10}) * 100 < threshold_bp`. Stale
   triggers prior to the archive start (`2010-06-08`) are excluded so they cannot pile onto the
   first mark.
6. **M17 IV and RV units:** H1 compares 30-day constant-maturity `atm_iv_ann` (decimal annual
   Black-76 lognormal price vol, `target_days == 30`) minus 21-session realised annualized lognormal
   price volatility of same-contract ZN 15:00 marks `std(log(mark_px / prev_px), 21, ddof=1) * sqrt(252)`
   (apples-to-apples units, never crossing rolls). Decision timestamp is
   `max(iv_available_at, zn_mark_available_at)`. S1 uses `near_atm_iv_ann - far_atm_iv_ann` from
   the same `target_days == 30` constant-maturity table (~23d minus ~44d brackets; 100% coverage
   when 30d IV exists, avoiding the ~40% missingness of 7d constant maturity in 2010-2016).
7. **M18 front two expiries and OI provenance:** Restricts `zn_option_oi` to `family == 'ZN'`,
   `futures_session == True`, `option_root == 'OZN'` (standard monthly/quarterly options), and
   `expiry_date > trade_date`, selecting the two earliest distinct future expiries. Restricting to
   `OZN` preserves a stable 2010-2022 definition without structural breaks when Friday weeklies
   launched (2011) or Wednesday weeklies launched (2017). Uses first-received `open_interest` (never
   later revised `open_interest_last`) with `decision_at = max(available_at)` across included strikes.

---

## Data Problems and Diagnostics (2010-06-07..2022-12-31)

- **GSW curve (`feds200628.csv`):** 3,145 valid non-NaN rows in `2010-06-07..2022-12-30`; holiday
  weekdays carry NaN and are dropped before computing 10-, 63-, 126-, and 252-session changes.
  The 10-weekday publication lag is conservative and approximates the Fed's weekly Tuesday release
  schedule; vintage revisions in the latest CSV remain an inherent limitation (documented in
  `research/data_reports/gsw_curve.md`).
- **Treasury 15:00 marks (`rates_1m`):** 2,142 development sessions and 999 validation sessions for
  both ZT and ZN (`3,141` common sessions; zero session mismatches, zero roll gaps in either window).
- **`zn_option_iv` (`constant_maturity`, `target_days == 30`):** 3,137 valid days and 101 missing
  rows (holidays and vendor gaps) across 2010-2022, yielding 656 consecutive ISO weeks with zero
  gaps above 10 calendar days. As noted in `research/data_reports/zn_option_iv.md`, the local
  panel pre-dates the F1 theoretical-mark fix (which affects newly listed options rather than
  established ATM options).
- **`zn_option_oi` (`family == 'ZN'`, `OZN`, `futures_session`):** 3,159 valid days with both
  front-two future expiries and positive call/put OI, yielding 656 consecutive ISO weeks with zero
  missing weeks. Exchange holiday repeat rows (`futures_session == False`) are excluded. On two
  Fridays (`2017-04-21` and `2020-09-18`), at least one OZN strike's `available_at` arrived after
  Monday 15:00 NY (`19:08 UTC` and `20:37 UTC`); indexing by `max(available_at)` automatically
  deferred those two decisions to Tuesday 15:00 NY.
- **156-week warmup:** Because the option panels begin on `2010-06-07`, M17 and M18 have zero
  active sessions in `2010-12` (first z-scores appear in June 2013), reducing development sample
  length to 5.5 years.

---

## Reproducibility

- Script: `research/signals/L0/agy/b16/screen_b16_agy.py`
- Tests: `research/signals/L0/agy/b16/test_screen_b16_agy.py`
- Outputs: `results.json`, `trials.jsonl` (`712` rows, `run_id = gemini-r0-20261207`),
  `fig1_cumulative_net_bp.png`, `fig2_dev_vs_val_sharpe.png`.
