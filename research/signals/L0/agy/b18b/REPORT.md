# L0 Batch 18b & 18c Independent Second Screen (`CRES-1/H1b/long10` & `CRES-1/H1c/cashhedge10`)

- **Role:** Independent second screen (Antigravity, `gemini-r1-20261208`), written from scratch and blind to any other screener (`src/ustalpha/cashrv/` and `research/signals/L0/codex/` untouched and unread).
- **Binding pre-registrations:** `research/signals/L0/batch_2026-12-08_b18b_cash.md` and `research/signals/L0/batch_2026-12-08_b18c_cash.md` (unchanged items inherited from `batch_2026-12-08_b18_cash.md`).
- **Scope:** D0 items 1–2 (plus item 3 spike diagnostics), C0 items 1 and 4 (with C0 items 2–3 verified by unit tests in `test_screen_b18b_agy.py`), 18b H1 (`CRES-1/H1b/long10`), and 18c H1 (`CRES-1/H1c/cashhedge10`) on development `2018-01-02 .. 2020-12-31` only.
- **Cost model:** `desk-v1` at USD 3k DV01 per trade via `ustalpha.eval.desk_cost` (parameters never printed or written).
- **Verdict (Development):**
  - **D0 & C0:** **PASS** (D0.1 all 2018 OTR & 18 off-the-run bucket-years peak in `15:00–16:00` ET; C0.1 all 6 buckets `corr >= 0.927`, `slope in 0.890..1.103`; C0.4 placebo daily gross floored `t = +1.255`, exact cost error `1.4e-17 bp`).
  - **18b H1 (`CRES-1/H1b/long10`):** **FAIL (3 / 5 gates)** — passes Regime (`+163.2 / +189.6 / +215.9 bp`), Gross/RT (`6.05x`), and Delay/Day-1 (`+0.320 bp/trade`, day-1 share `25.3%`), but fails Gate 1 daily net floored $t = 1.062 < 2.0$ (capped book $t = 1.102$) and Gate 5 cost stress (`-1.125 bp/trade`).
  - **18c H1 (`CRES-1/H1c/cashhedge10`):** **FAIL (3 / 5 gates)** — cash-vs-cash hedging slashes daily SD by 3.3x (`12.19 -> 3.72 bp`), doubles annualised Sharpe (`0.619 -> 1.227`), cuts basis correlation (`0.862 -> 0.283`), and lifts daily gross floored $t$ to `2.095`; passes Regime, Gross/RT (`4.31x`), and Delay/Day-1 (`+0.141 bp/trade`, day-1 share `27.0%`), but fails Gate 1 daily net floored $t = 1.618 < 2.0$ (`t_nw10 = 1.880`, binding `SE_NW21`; capped book $t = 1.420$) and Gate 5 cost stress (`-2.789 bp/trade`).

---

## 1. Pre-Return Rulings (Frozen Before Computing Returns)

Where `batch_2026-12-08_b18b_cash.md` and `batch_2026-12-08_b18c_cash.md` are silent, the following conservative rulings were frozen before computing returns:

1. **Hard Data Seal (`<= 2020-12-31`, Zero 2021+ Reads):** Every dataset is partitioned or predicate-filtered at read time so no row dated `>= 2021-01-01` is ever loaded into memory:
   - FedInvest cash prices (`ustalpha.data.cash.prices`): partitions `year=2018..2020` only.
   - Treasury auctions (`data/cash/securities/auctions.parquet`): PyArrow predicate filter `auction_date <= 2020-12-31`.
   - NY Fed reference rates (`data/funding/nyfed_rates/`): Hive partitions `year=2017..2020` only (carrying forward `2020-12-31` SOFR over New Year's weekend if needed for calendar settlement without reading 2021 rates).
   - NY Fed SOMA securities lending (`data/funding/nyfed_seclending/details/`): Hive partitions `year=2018..2020` only.
   - CME futures 1-minute bars (`data/panels/rates_1m/v2` and `data/norm/v1/ohlcv-1m`): DuckDB query restricted to `year BETWEEN 2018 AND 2020` and `session_date BETWEEN DATE '2018-01-02' AND DATE '2020-12-31'`.
   - Federal Reserve GSW par curve (`data/curves/feds200628.csv`, used solely for synthetic futures CTD DV01/duration): streamed line-by-line stopping at `DATE <= '2020-12-31'`.
2. **Bond-Market Business-Day Calendar, Settlement & Early-Close Days:**
   - Holiday calendar: `ustalpha.data.funding.FEDERAL_BUSINESS_DAY` minus `GoodFriday` (the exact FedInvest audit calendar from `scripts/ingest_fedinvest_inbox.py`; 0 missing and 0 extra days across all 750 FedInvest dates in 2018–2020). Settlement `settle(d)` is strictly the next business day after `d` in this calendar (never `BDay(1)`).
   - Futures 15:30 ET marks: last 1-minute bar with New York bar start in `[15:00, 15:29]` (bar end `15:01..15:30`) on the same `session_date`. Across all six roots (`ZT, ZF, ZN, TN, ZB, UB`), the exact same 8 of 750 FedInvest dates lack a 15:00–15:29 bar (6 CME/SIFMA 13:15 early closes: `2018-11-23, 2018-12-24, 2019-11-29, 2019-12-24, 2020-11-27, 2020-12-24`; plus 2 Databento degraded days: `2020-02-27, 2020-06-30`). Following `PROCESS.md` 2b, those 8 unmarked sessions are skipped in the 742-session joint marked calendar; open trades span them in a single MTM return (accruing all intervening calendar nights of coupons and financing).
   - SIFMA cash early-close days (cash closes at 14:00 ET, before 15:30): the 12 remaining SIFMA early closes in 2018–2020 (`2018-03-29, 2018-05-25, 2018-07-03, 2018-12-31, 2019-04-18, 2019-05-24, 2019-07-03, 2019-12-31, 2020-04-09, 2020-05-22, 2020-07-02, 2020-12-31`). No entries on early-close days; a scheduled exit landing on an early-close day moves to the next full marked session. Any trade whose scheduled exit (after early-close shifting) would fall after `2020-12-31` is not entered. Both 18b H1 and 18c H1 run on the exact same 742-session daily grid so their daily P&L series align 1-to-1.
3. **Causal Eligibility, OTR + 1st OFR Exclusion & Stale-Quote Filter:**
   - Day `t` eligibility uses strictly data available by 13:00 ET on day `t` (never `eod_px(t)` or any future date): `security_type` in `{"note", "bond"}`, `coupon_pct > 0`, `call_date` empty, remaining maturity `(maturity - date).days / 365.25` in `[1.5, 30.0]`, finite positive `buy_px`.
   - Excluded issues (GSW rule + when-issued window): for each nominal tenor `{2, 3, 5, 7, 10, 20 (from 2020-05), 30}`, exclude the union of (a) the two most recently auctioned new (non-reopening) issues with `auction_date <= t` and (b) the two most recently issued new issues with `issue_date <= t`. Outside when-issued windows this excludes the live OTR and 1st OFR; during a 2–8 day when-issued window this excludes the WI issue, live OTR, and live 1st OFR simultaneously.
   - Stale-quote filter: futures 11:30 ET marks use the last 1-minute bar with New York bar start in `[11:00, 11:29]` on the same contract between consecutive survey days (same-contract lookup from `norm/v1/ohlcv-1m` on roll sessions; on the 2 Databento degraded days `2020-02-28` and `2020-06-30` lacking 11:00–11:29 bars, the stale flag is not triggered). A bond is excluded on day `t` if `buy_px(t) == buy_px(t-1)` (exact equality with its immediately preceding FedInvest survey day) while its bucket future moved `>= 2.0 bp` between the two 11:30 marks.
4. **GSW-Style NSS Discount Function Fit & Causal Surprise `s`:**
   - On each of the 750 survey days, fit the continuous-compounding zero-coupon NSS discount function $d(t_k) = \exp(-t_k z(t_k))$ directly to observed `buy_px` dirty prices $P_i^{\text{dirty}} = \text{buy\_px}_i + \text{accrued}_i(S_t)$, with semiannual cash-flow times $t_k = (\text{cf\_date}_k - S_t) / 365.25$ generated backward from maturity via `cash.coupon_period`.
   - Objective weights: $w_i^{\text{raw}} = 1 / D_{i,\text{buy}}^2$ where $D_{i,\text{buy}} = 10{,}000 \cdot \text{DV01}_{100,i}^{\text{buy}} / P_i^{\text{dirty,buy}}$ (strictly from `buy_px`, never `eod_px`), renormalized within each active hedge bucket so each bucket carries equal total weight ($1/6$, $\sum_i w_i = 1$).
   - Tau grid: `tau1 in {0.5, 1, 2, 3, 5}`, `tau2 in {5, 8, 12, 20}` with `tau2 >= 2 * tau1` (17 pairs). For each pair, exact nonlinear least squares via damped Gauss-Newton with exact analytical Jacobian, warm-started solely from that day's weighted OLS on continuous `buy_yield` (no cross-day state; bit-for-bit causal).
   - Residual: $r_{i,t} = (\hat{P}_i^{\text{dirty}} - P_i^{\text{dirty}}) / \text{DV01}_{100,i}^{\text{buy}}$ (yield bp; positive = cheap).
   - Surprise `s`: per CUSIP from its strictly prior **eligible** residuals within the previous 60 survey days (`date < t`), requiring at least 40 finite eligible observations and `sd(ddof=1) > 1e-12`.
5. **Execution, Spike Rule, DV01, Coupons, Financing & Specials:**
   - Entry DV01 per 100: central 1-bp numerical bump on street-convention dirty price at entry `eod_px` yield (`dirty_px * mod_dur / 10_000`).
   - Spike rule (`100 * |eod_yield_pct - buy_yield_pct| > 10.0 bp` at bond-business-day settlement):
     - Entry day `t`: evaluated at 15:30 execution AFTER 13:00 selection (never enters 13:00 ranking, preserving C0.3 causality). If B (or either cash hedge leg L/H in 18c) fails the 10 bp check or lacks `eod_px`, no trade is executed.
     - Intermediate MTM days (`e0 < d < e1`): if any cash leg of an open trade fails the 10 bp check on day `d`, both cash and hedge MTM for that trade are spanned jointly to the next clean session (following `PROCESS.md` 2b's missing-mark rule; roll costs still book on actual roll dates). *Implementation note:* an initial run froze only the cash leg while marking the short hedge leg on market-wide >10 bp afternoon move days (such as 2018-05-29, 2019-06-19, and March 2020), which injected artificial ±1,000 bp unhedged 1-day V-spikes into daily MTM without altering any trade P&L; joint-trade spanning fixed this completely while keeping daily-to-trade conservation `< 1e-12 bp`.
     - Scheduled exit day (after early-close shift): if any leg fails the 10 bp check, check the next 3 full marked sessions (bounded by `DEV_END`) and exit on the first passing session; failing all 3, force-exit on the 3rd (or the last full session `<= DEV_END`).
   - Coupons earned: strictly `entry_settle < coupon_date <= exit_settle` via `n_rem(S_prev) - n_rem(S_curr)`.
   - Financing: actual/360 over calendar nights `[entry_settle, exit_settle)` on `entry_dirty_px`, each night at `SOFR` (`k >= 2018-04-02`) or `EFFR` (`k < 2018-04-02`), carrying forward the prior published rate over weekends and holidays.
   - Short cash specials (18c): regular SOMA lending operations (`operation_type == "Securities Lending"`, excluding `" 99"` small supplemental operations; `par_accepted_usd > 0`), joined on `operation_date` (all published by 13:51 ET on `operation_date`, strictly before the financed night starts) and carried across weekends/holidays to the next business day. Short cash legs earn `GC(k) - max(0, wavg_fee_bp - 5.0) / 100` (not floored at 0).
6. **Bracketing Hedges (18b Futures & 18c Cash) & `desk-v1` Fitted Size Range:**
   - **18b Futures Bracket Hedge:** Causal synthetic CTD modified duration $D_f(t)$ of each future (`ZT, ZF, ZN, TN, ZB, UB`) is computed from the exact `ustalpha.risk.dv01` synthetic CTD using the prior GSW curve. Using B's causal `buy_px` modified duration $D_{B,\text{buy}}$ (so trade specification is invariant to `eod_px(t)`), pair B's bucket future with its adjacent neighbor on the side of $D_{B,\text{buy}}$ (`w_1 + w_2 = 1`, `w_1 D_1 + w_2 D_2 = D_{B,\text{buy}}`). If B is outside the outer CTDs (`D_B <= D_ZT` or `D_B >= D_UB`), not strictly bracketed by `(D_1, D_2)`, or either leg's DV01 size `3.0 * w_j` falls outside `desk-v1`'s `[dv01_min_k, dv01_max_k]` range (checked in memory without printing parameters), fall back to the single bucket future at 3k DV01 (logged). Futures roll on intermediate `roll_out` sessions incurs 2 orders at that leg's DV01 size `k_j`.
   - **18c Cash Bracket Hedge:** Among day `t`'s eligible bonds that are fair (`|s| < 1.0`), not B, and not held long by any open or same-day-selected trade, pick the nearest strictly shorter bond `L` (`0 < rem_y(B) - rem_y(L) <= 3.0`) and nearest strictly longer bond `H` (`0 < rem_y(H) - rem_y(B) <= 3.0`), ties by ascending CUSIP. Weights `w_L + w_H = 1`, `w_L D_{L,\text{buy}} + w_H D_{H,\text{buy}} = D_{B,\text{buy}}`. If either side lacks a fair bond within 3 years, durations do not strictly bracket $D_{B,\text{buy}}$, or either leg's DV01 size `3.0 * w` falls outside `desk-v1`'s fitted range for its cash cost bucket, fall back to the single nearest fair eligible bond (by `|rem_y - rem_y(B)|`) at B's full 3k DV01 (logged).
   - **Per-order cost aggregation:** Every order of size $k_j = 3.0 w_j$ is costed at `desk_cost[inst].order_cost_bp(k_j)` and contributes $w_j \cdot \text{order\_cost\_bp}(k_j)$ in yield bp per unit of B's 3k DV01 (`net_usd = 3000 * net_bp`).
7. **Selection, Gross-DV01 Cap, Delay Check, Cost Stress & Five Gates:**
   - Selection: per full marked day and hedge bucket, sort eligible bonds with `s >= 2.0` descending by `s` (ties ascending CUSIP) and take the first not currently held long (held from entry through actual exit inclusive; spike-delayed exits keep the bond held causally on subsequent days). Max 1 new trade/bucket/day.
   - Gross-DV01-capped book (Gate 1 companion): same selection, skipping a bucket whenever it already holds 6 open trades (oldest kept).
   - Gate 1: `mean(daily_net) > 0` and `t_floored >= 2.0`, where `SE = max(SE_iid, SE_NW_lag10, SE_NW_lag21)` over all 742 marked sessions (flat sessions = `0.0`).
   - Gate 2 (Regime): daily net sum `> 0` in 2018–2019 combined, `> 0` in 2020, and `> 0` with March–April 2020 (`2020-03-01..2020-04-30`) removed.
   - Gate 3 (Gross / RT): mean gross per trade `>= 3 * mean(rt_bp per trade)`.
   - Gate 4 (Delay & Day-1 Guard): shifting the executed trade list +1 full marked session keeps positive gross mean (per-trade and daily), AND session-1 gross share (`mean(day1_gross_bp) / mean(total_gross_bp)`) `<= 0.50`.
   - Gate 5 (Cost Stress): net mean stays `> 0` when every cash order pays `max(m * desk_v1_cash(bucket, k), survey_half_spread_bp)` (`survey_half_spread_bp = max(0, 100 * (sell_yield_pct - buy_yield_pct))` on order date; `m = 2.0` in March–April 2020, `1.0` otherwise) and every futures order pays `m * desk_v1_fut(root, k)`.
   - 4-year holdout MDE (pre-return information): `2.0 * sd(placebo_daily) / sqrt(4 * 252)` from C0 item 4.

---

## 2. Data Read Audit, Pre-Return Round-Trip Costs & GSW Curve Fit

### Data Read Audit (Zero 2021+ Reads)

| Dataset | Last Date Read | Coverage Notes |
|---|---|---|
| FedInvest cash prices (`ustalpha.data.cash.prices`) | `2020-12-31` | 750 survey dates (`2018-01-02..2020-12-31`); 0 missing `buy_px`/`sell_px`/`eod_px` in 1.5–30y notes/bonds |
| Treasury auctions (`auctions.parquet`) | `2020-12-31` | PyArrow filtered `auction_date <= 2020-12-31` (8,667 rows) |
| NY Fed reference rates (`SOFR`, `EFFR`) | `2020-12-31` | Partitions `year=2017..2020` only |
| NY Fed SOMA securities lending (`details`) | `2020-12-31` | Partitions `year=2018..2020` only; 90,979 regular lending rows (excl. `" 99"` test ops), 0 duplicate `(op_date, cusip)`, all `available_at` on `operation_date` (`<= 13:51` ET) |
| CME futures 1m (`rates_1m/v2` & `norm/v1/ohlcv-1m`) | `2020-12-31` | 742 joint `15:00–15:29` ET marked sessions (8 skipped: 6 CME/SIFMA 13:15 early closes, 2 Databento degraded days `2020-02-27` & `2020-06-30`); 12 SIFMA-only early closes inside marked sessions |
| Federal Reserve GSW par curve (`feds200628.csv`) | `2020-12-31` | Streamed line-by-line stopping at `DATE <= '2020-12-31'` |

### Pre-Return Round-Trip Cost Schedule (`desk-v1` at USD 3k DV01)

Public 4-order round trips at USD 3k DV01 per order via `ustalpha.eval.desk_cost` (single-hedge baseline; bracketed legs are costed at their own split sizes `3k * w_j` inside the fitted range, excluding rolls):

| Hedge Bucket | Cash Cost Bucket | Maturity Range (Years) | Futures 4-Order RT (bp) | Same-Bucket Cash 4-Order RT (bp) |
|---|---|---|---:|---:|
| `ZT` | `UST2YR` | `[1.5, 2.5)` | 0.0698 | 0.0679 |
| `ZT` | `UST3YR` | `[2.5, 3.5)` | 0.0647 | 0.0576 |
| `ZF` | `UST3YR` | `[3.5, 4.0)` | 0.0685 | 0.0576 |
| `ZF` | `UST5YR` | `[4.0, 6.0)` | 0.0677 | 0.0562 |
| `ZF` | `UST7YR` | `[6.0, 6.5)` | 0.0696 | 0.0599 |
| `ZN` | `UST7YR` | `[6.5, 8.5)` | 0.0843 | 0.0599 |
| `TN` | `UST10YR` | `[8.5, 12.0)` | 0.0676 | 0.0540 |
| `ZB` | `UST10YR` | `[12.0, 15.0)` | 0.0565 | 0.0540 |
| `ZB` | `UST20YR` | `[15.0, 22.0)` | 0.0762 | 0.0934 |
| `UB` | `UST20YR` | `[22.0, 25.0)` | 0.0943 | 0.0934 |
| `UB` | `UST30YR` | `[25.0, 30.0]` | 0.0839 | 0.0727 |

### GSW Dirty-Price NSS Curve Fit Summary

- **750 survey days fitted** across `164,639` eligible non-OTR/non-1st-OFR non-stale bond-days (mean `219.5` bonds/day; `229` stale bond-days excluded).
- Equal-bucket `1/mod_dur^2` weighted dirty-price fit over 17 tau pairs (`tau2 >= 2 * tau1`): **mean RMSE `3.27 bp`**, median `2.37 bp`, max `13.93 bp` (higher than batch 18's unweighted YTM RMSE of `1.78 bp` because equal-bucket weighting shifts weight from the crowded 2–5y sector onto the sparser 12–30y long end and 2020's cheap 20y sector).
- **Tau-pair switching:** the chosen `(tau1, tau2)` pair changed on **`17.1%`** of survey days, coinciding with **`22.5%`** of 18b H1 entries and **`22.2%`** of 18c H1 entries.

---

## 3. D0 Data Hygiene Checks (Development 2018–2020)

### D0 Item 1: `snapshot_time_profile` — **PASS**

Every 2018 OTR pair and every off-the-run eligible bucket-year in 2018–2020 peaks cleanly inside `15:00–16:00` ET (both pooled bucket average and single nearest-CTD bond series):

#### 2018 On-the-Run (extending `fedinvest.md`'s 2019–2026 table)

| Year | Tenor / Root | BUY Peak ET ($R^2$) | EOD Peak ET ($R^2$, $n$) | In `15:00–16:00` ET |
|---:|---|---:|---:|---|
| 2018 | 2y / `ZT` | `11:39` (0.903) | `15:34` (0.887, 101) | PASS |
| 2018 | 5y / `ZF` | `11:30` (0.987) | `15:30` (0.982, 173) | PASS |
| 2018 | 10y / `ZN` | `11:30` (0.972) | `15:30` (0.974, 208) | PASS |
| 2018 | 30y / `ZB` | `11:29` (0.970) | `15:30` (0.968, 195) | PASS |

#### 2018–2020 Off-the-Run Eligible Bonds by Bucket and Year

| Year | Bucket | Pooled BUY Peak ($R^2$) | Pooled EOD Peak ($R^2$, $n$) | Nearest-CTD EOD Peak ($R^2$, $n$) | In `15:00–16:00` |
|---:|---|---:|---:|---:|---|
| 2018 | `ZT` | `11:29` (0.944) | `15:28` (0.966, 161) | `15:28` (0.860, 144) | PASS |
| 2018 | `ZF` | `11:30` (0.991) | `15:30` (0.990, 224) | `15:29` (0.977, 208) | PASS |
| 2018 | `ZN` | `11:30` (0.995) | `15:30` (0.992, 232) | `15:30` (0.986, 218) | PASS |
| 2018 | `TN` | `11:30` (0.997) | `15:29` (0.995, 162) | `15:30` (0.992, 162) | PASS |
| 2018 | `ZB` | `11:30` (0.995) | `15:30` (0.994, 212) | `15:30` (0.981, 212) | PASS |
| 2018 | `UB` | `11:30` (0.998) | `15:30` (0.997, 200) | `15:30` (0.997, 196) | PASS |
| 2019 | `ZT` | `11:30` (0.984) | `15:30` (0.987, 201) | `15:30` (0.953, 179) | PASS |
| 2019 | `ZF` | `11:30` (0.995) | `15:30` (0.995, 236) | `15:30` (0.990, 221) | PASS |
| 2019 | `ZN` | `11:30` (0.996) | `15:30` (0.996, 238) | `15:30` (0.993, 224) | PASS |
| 2019 | `TN` | `11:30` (0.995) | `15:30` (0.995, 196) | `15:30` (0.993, 194) | PASS |
| 2019 | `ZB` | `11:30` (0.995) | `15:30` (0.995, 225) | `15:30` (0.997, 225) | PASS |
| 2019 | `UB` | `11:30` (0.993) | `15:30` (0.992, 224) | `15:30` (0.992, 221) | PASS |
| 2020 | `ZT` | `11:27` (0.678) | `15:03` (0.704, 232) | `15:29` (0.657, 191) | PASS |
| 2020 | `ZF` | `11:30` (0.950) | `15:28` (0.943, 229) | `15:31` (0.931, 214) | PASS |
| 2020 | `ZN` | `11:33` (0.982) | `15:30` (0.982, 236) | `15:31` (0.970, 225) | PASS |
| 2020 | `TN` | `11:30` (0.986) | `15:29` (0.984, 205) | `15:29` (0.984, 201) | PASS |
| 2020 | `ZB` | `11:30` (0.979) | `15:30` (0.984, 226) | `15:30` (0.995, 226) | PASS |
| 2020 | `UB` | `11:30` (0.995) | `15:30` (0.995, 236) | `15:30` (0.993, 233) | PASS |

### D0 Item 2: Off-the-Run `buy_px` Staleness (Unchanged `buy_px` while Bucket Future Moved $\ge 2$ bp at 11:30)

Overall staleness is very low: **229 of 164,868 eligible bond-days (`0.139%`)**, almost entirely in `ZT` (where a 2 bp yield move is ~1 tick of clean price):

| Year | `ZT` (all / cond $\ge 2$bp) | `ZF` | `ZN` | `TN` | `ZB` | `UB` |
|---:|---:|---:|---:|---:|---:|---:|
| 2018 | 122 (`0.60%` / `1.49%`) | 6 (`0.04%` / `0.07%`) | 0 (`0.00%`) | 0 (`0.00%`) | 0 (`0.00%`) | 0 (`0.00%`) |
| 2019 | 71 (`0.36%` / `0.64%`) | 5 (`0.03%` / `0.05%`) | 0 (`0.00%`) | 0 (`0.00%`) | 0 (`0.00%`) | 0 (`0.00%`) |
| 2020 | 20 (`0.10%` / `0.40%`) | 4 (`0.02%` / `0.06%`) | 0 (`0.00%`) | 1 (`0.05%` / `0.08%`) | 0 (`0.00%`) | 0 (`0.00%`) |

### D0 Item 3: Cross-Source Spikes (Diagnostic)

- `yield_outliers` (25 bp threshold against both neighbors on eligible 1.5–30y non-OTR/non-1st-OFR bonds): **`0`** in `buy_yield_pct`, **`4`** in `eod_yield_pct`.
- Same-day `|eod_yield - buy_yield|` distribution across `164,868` bond-days: median `1.01 bp`, p90 `3.33 bp`, p95 `4.67 bp`, p99 `9.26 bp`, p99.9 `20.90 bp`, max `62.33 bp`; **`1,381` bond-days (`0.84%`) exceed 10 bp**, heavily concentrated on market-wide afternoon rate moves (`2020-03-10`: 229 bonds, `2020-03-18`: 229, `2020-03-17`: 220, `2020-03-12`: 176, `2019-06-19` FOMC: 97, `2018-05-29` Italy selloff: 46).

---

## 4. C0 Engine Checks (`ENG-1`) — **PASS**

### C0 Item 1: Per-Bucket CTD-Nearest Cash vs. Bucket Future Scale Check

All six buckets pass `corr >= 0.90` AND `0.85 <= slope <= 1.15`:

| Bucket | Target CTD (y) | Full-Session Pairs | Daily Corr | Slope (Cash on Fut) | Verdict |
|---|---:|---:|---:|---:|---|
| `ZT` | 1.75 | 705 | 0.927 | 0.890 | **PASS** |
| `ZF` | 4.17 | 710 | 0.987 | 0.957 | **PASS** |
| `ZN` | 6.50 | 711 | 0.993 | 0.975 | **PASS** |
| `TN` | 9.42 | 704 | 0.996 | 0.979 | **PASS** |
| `ZB` | 15.00 | 706 | 0.991 | 1.061 | **PASS** |
| `UB` | 25.00 | 706 | 0.997 | 1.103 | **PASS** |

### C0 Items 2 & 3: Known-Answer Accounting & Strict Causality (`test_screen_b18b_agy.py`)

- **C0.2 (PASS):** Constant-yield 5% bond across coupon date (`2020-05-15`) and Memorial Day 4-night holiday weekend (`2020-05-22 -> 2020-05-26`) exhibits zero P&L jump on coupon date, exact 4x holiday carry ratio vs. adjacent post-coupon 1-night step, exact actual/360 financing, and daily-to-trade conservation `< 1e-12 bp`.
- **C0.3 (PASS):** Perturbing day `t`'s `eod_px` AND every input dated `> t` leaves day `t`'s eligible universe, GSW NSS fit, residuals `r`, surprises `s`, and selected 18b & 18c `TradeIntent`s bit-for-bit identical.

### C0 Item 4: Random-Bond Placebo (`seed = 20261208`, 18b Bracket Hedge) & Pre-Return 4-Year Holdout MDE

| Metric | Value | Gate / Notes |
|---|---:|---|
| Executed trades (skipped entry spikes) | 4,281 (39) | 1 random eligible bond/bucket/full day |
| Mean gross / net per trade (bp) | `+0.211` / `+0.132` | Cash `+2.523 bp`, bracket hedge `-2.312 bp` |
| Mean 4-order RT / total cost incl. rolls (bp) | `0.0727` / `0.0784` | `mean(gross - net) - mean(cost) = 1.4e-17 bp` (**PASS**) |
| Daily gross mean / SD (bp) | `+1.216` / `26.39` | `SE_iid = 0.969`, `SE_NW10 = 0.910`, `SE_NW21 = 0.806` |
| Daily gross floored $t$ (`NW10` / `NW21`) | **`+1.255`** (`+1.336` / `+1.509`) | **`|t| < 2.0` PASS** |
| **Pre-return 4-year holdout MDE** (`2 * sd / sqrt(4*252)`) | **`1.663 bp/day`** | For placebo book (~60 open trades/day; ~`0.28 bp/trade`) |

Bracketing reduced ZT's placebo drift from `+0.895 bp` (batch 18 single-future) to `+0.551 bp`, and overall placebo gross from `+0.301` to `+0.211 bp/trade`.

---

## 5. Five-Gate Evaluation: 18b H1 (`CRES-1/H1b/long10`) vs. 18c H1 (`CRES-1/H1c/cashhedge10`)

Both cards run on the exact same 742 marked sessions (`2018-01-02 .. 2020-12-31`, 12 SIFMA early closes skipped for entry). Daily-to-trade conservation error is `< 1e-12 bp` on gross, cost, net, and stressed net for both cards.

| Gate / Metric | Requirement | 18b H1 (`H1b/long10`, Futures Bracket) | 18c H1 (`H1c/cashhedge10`, Cash Bracket) |
|---|---|---:|---:|
| **Gate 1: Daily Net Floored $t$** | mean $> 0$ & $t_{\text{floor}} \ge 2.0$ | **FAIL** (`+0.475 bp/d`, **`t = 1.062`**) | **FAIL** (`+0.288 bp/d`, **`t = 1.618`**) |
| — Daily SD / `SE_iid` / `SE_NW10` / `SE_NW21` | `SE = max(iid, NW10, NW21)` | `12.19` / **`0.448`** / `0.372` / `0.312` | `3.72` / `0.137` / `0.153` / **`0.178`** |
| — Unfloored `t_NW10` / `t_NW21` / Ann. Sharpe | diagnostic | `1.278` / `1.523` / `0.619` | `1.880` / `1.618` / **`1.227`** |
| — Gross Floored $t$ / Gross Ann. Sharpe | PROCESS 2c gross register | `1.292` / `0.753` | **`2.095`** / **`1.595`** |
| — Gross-DV01-Capped Book (max 6/bucket) | Gate 1 companion | `821` tr, max `28` open, **`t = 1.102`** (`SR 0.642`) | `816` tr, max `28` open, **`t = 1.420`** (`SR 1.121`) |
| **Gate 2: Regime Splits** | `18-19 > 0`, `2020 > 0`, `ex Mar-Apr20 > 0` | **PASS** (`+163.2` / `+189.6` / `+215.9 bp`) | **PASS** (`+31.0` / `+182.4` / `+49.1 bp`) |
| **Gate 3: Gross / Round Trip** | gross/trade $\ge 3 \times$ mean RT | **PASS** (**`6.05x`**; `5.64x` incl. rolls) | **PASS** (**`4.31x`**; 0 rolls) |
| **Gate 4: Delay +1d & Day-1 Guard** | delay gross $> 0$ & day-1 share $\le 50\%$ | **PASS** (`+0.320 bp/tr`, day-1 **`25.3%`**) | **PASS** (`+0.141 bp/tr`, day-1 **`27.0%`**) |
| **Gate 5: Off-the-Run Cost Stress** | stressed net mean $> 0$ | **FAIL** (`-1.125 bp/tr`, `-1,100.5 bp`) | **FAIL** (`-2.789 bp/tr`, `-2,713.6 bp`) |
| **Overall Development Verdict** | All 5 gates pass | **FAIL (3 / 5)** | **FAIL (3 / 5)** |
| Executed trades (skipped entry / delayed exit) | | `978` (`25` / `20`) | `973` (`30` / `25`) |
| Mean gross / cost / net per trade (bp) | `desk-v1` at 3k DV01 | `+0.438` / `0.0777` / `+0.361` | `+0.286` / `0.0663` / `+0.219` |
| Stressed cost per trade (bp) | `max(m*desk-v1, survey HS)` | `1.564` (20x `desk-v1`) | `3.075` (46x `desk-v1`) |
| Cumulative Net (bp / USD at 3k DV01) | | `+352.8 bp` / `$1,058,447` (`$1,426/d`) | `+213.3 bp` / `$640,040` (`$863/d`) |
| Single-leg hedge fallbacks | | `174 / 978` (`17.8%`: 75 long edge, 48 short edge, 51 size range) | `647 / 973` (`66.5%`: 316 missing side $\le 3$y, 210 coupon dur mismatch, 121 size range) |
| SOMA specials (>5 bp) on shorts | | n/a (futures hedge) | `1.64%` (`16/973` trades), mean `-0.00001 bp/tr` |
| Concentration: best day / worst day (bp) | | `+127.7` / `-180.5` | `+32.1` / `-13.2` |
| Concentration: top-5-day / Mar-Apr 2020 share | | `105.9%` / `38.8%` (`ex-top5 = -0.028 bp/d`) | `56.7%` / **`77.0%`** (`ex-top5 = +0.125 bp/d`) |
| Exposure: `corr(PCA1)` / `corr(PCA2)` / `corr(basis)` | dev futures PCA | `+0.012` / `-0.352` / **`+0.862`** | `-0.056` / `-0.193` / **`+0.283`** |
| PCA1+PCA2 residual net floored $t$ | | `1.135` | `1.585` |

- **18b single-future diagnostic:** Using a single bucket future instead of the two-future bracket yields `978` trades, net `+0.457 bp/trade`, daily SD `13.32 bp`, floored `t = 1.232`, `beta_pca2_slope = -1.851` (vs `-1.506` bracketed), and `corr(basis) = 0.876`. The two-future bracket reduces daily volatility (`13.32 -> 12.19 bp`) and slope beta, but removes neither the basis factor (`r = 0.862`) nor the March 2020 basis drawdown (`-180.5 bp`).

![Cumulative Net P&L and Rolling Volatility](fig1_h1b_vs_h1c_cum_net.png)

---

## 6. By-Year Breakdown

### 18b H1 (`CRES-1/H1b/long10`)

| Year | Sessions (Active) | Trades | Gross Sum (bp) | Cost Sum (bp) | Net Sum (bp) | Stress Net (bp) | Mean Daily Net (bp) | Net / Trade (bp) | Floored $t$ | Ann. Sharpe | Share of Net |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2018 | 247 (206) | 358 | +6.7 | 27.0 | -20.3 | -323.1 | -0.082 | -0.040 | -0.243 | -0.245 | -5.8% |
| 2019 | 248 (248) | 402 | +215.9 | 32.4 | +183.5 | -223.8 | +0.740 | +0.442 | **2.174** | 2.192 | 52.0% |
| 2020 | 247 (208) | 218 | +206.3 | 16.6 | +189.6 | -553.6 | +0.768 | +0.870 | 0.611 | 0.617 | 53.7% |
| **Total** | **742 (662)** | **978** | **+428.8** | **76.0** | **+352.8** | **-1,100.5** | **+0.475** | **+0.361** | **1.062** | **0.619** | **100.0%** |

### 18c H1 (`CRES-1/H1c/cashhedge10`)

| Year | Sessions (Active) | Trades | Gross Sum (bp) | Cost Sum (bp) | Net Sum (bp) | Stress Net (bp) | Mean Daily Net (bp) | Net / Trade (bp) | Floored $t$ | Ann. Sharpe | Share of Net |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2018 | 247 (206) | 358 | +30.4 | 22.5 | +8.0 | -604.3 | +0.032 | +0.046 | 0.163 | 0.165 | 3.7% |
| 2019 | 248 (248) | 402 | +50.2 | 27.2 | +23.0 | -884.2 | +0.093 | +0.036 | 0.501 | 0.505 | 10.8% |
| 2020 | 247 (208) | 213 | +197.2 | 14.8 | +182.4 | -1,225.1 | +0.738 | +0.856 | 1.552 | **2.430** | **85.5%** |
| **Total** | **742 (662)** | **973** | **+277.9** | **64.5** | **+213.3** | **-2,713.6** | **+0.288** | **+0.219** | **1.618** | **1.227** | **100.0%** |

Notice the striking contrast in 2019: 18b H1 earned `+183.5 bp` (`t = 2.17`) in 2019 while 18c H1 earned only `+23.0 bp` (`+0.036 bp/trade`, `t = 0.50`), confirming that most of 18b's calm-regime 2019 P&L came from long cash-futures basis drift (especially in `ZT` and `ZF`) rather than pure cross-sectional bond reversion. Conversely, in 2020, 18c H1 captured virtually identical total net P&L (`+182.4 bp` vs `+189.6 bp`) at **4x higher Sharpe (`2.43` vs `0.62`)** without the March basis crash.

---

## 7. By-Bucket Breakdown & GSW Residual Decay Path

### 18b H1 (`CRES-1/H1b/long10`) by Bucket

| Bucket | Trades (FB) | Rolls | Cash Gross (bp) | Hedge Gross (bp) | Gross / Tr (bp) | Day-1 (bp) | RT (bp) | Net / Tr (bp) | Stress Net (bp) | Net Sum (bp) | Hit Rate | Gross / RT |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `ZT` | 287 (48) | 59 | +3.427 | -2.571 | +0.856 | +0.116 | 0.0679 | +0.784 | -1.454 | +225.1 | 64.8% | 12.61x |
| `ZF` | 194 (9) | 65 | +2.695 | -1.967 | +0.728 | +0.111 | 0.0686 | +0.653 | -0.641 | +126.6 | 61.9% | 10.62x |
| `ZN` | 102 (9) | 8 | +3.286 | -3.061 | +0.225 | +0.197 | 0.0776 | +0.146 | -1.637 | +14.9 | 65.7% | 2.90x |
| `TN` | 82 (9) | 6 | +0.840 | -1.375 | -0.535 | -0.007 | 0.0667 | -0.603 | -2.164 | -49.5 | 53.7% | -8.03x |
| `ZB` | 119 (8) | 31 | +1.420 | -1.064 | +0.356 | +0.148 | 0.0732 | +0.279 | -0.779 | +33.2 | 44.5% | 4.86x |
| `UB` | 194 (91) | 66 | +3.693 | -3.588 | +0.105 | +0.085 | 0.0825 | +0.013 | -0.627 | +2.5 | 54.6% | 1.27x |
| **All** | **978 (174)** | **235** | **+2.852** | **-2.413** | **+0.438** | **+0.111** | **0.0725** | **+0.361** | **-1.125** | **+352.8** | **58.9%** | **6.05x** |

### 18c H1 (`CRES-1/H1c/cashhedge10`) by Bucket

| Bucket | Trades (FB) | Special Share | Cash Gross (bp) | Hedge Gross (bp) | Gross / Tr (bp) | Day-1 (bp) | RT (bp) | Net / Tr (bp) | Stress Net (bp) | Net Sum (bp) | Hit Rate | Gross / RT |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `ZT` | 286 (136) | 2.1% | +3.343 | -2.885 | +0.459 | +0.087 | 0.0609 | +0.398 | -4.203 | +113.7 | 60.1% | 7.53x |
| `ZF` | 192 (77) | 1.6% | +2.413 | -2.234 | +0.179 | +0.120 | 0.0544 | +0.124 | -2.508 | +23.9 | 51.0% | 3.29x |
| `ZN` | 101 (76) | 1.0% | +3.264 | -2.974 | +0.291 | +0.151 | 0.0582 | +0.232 | -3.162 | +23.5 | 47.5% | 4.99x |
| `TN` | 82 (76) | 2.4% | +1.569 | -1.326 | +0.243 | +0.031 | 0.0544 | +0.188 | -3.194 | +15.4 | 53.7% | 4.46x |
| `ZB` | 118 (105) | 3.4% | +1.243 | -0.978 | +0.265 | +0.066 | 0.0897 | +0.175 | -1.809 | +20.6 | 46.6% | 2.95x |
| `UB` | 194 (177) | 0.0% | +3.693 | -3.528 | +0.164 | +0.008 | 0.0810 | +0.083 | -1.213 | +16.2 | 45.9% | 2.03x |
| **All** | **973 (647)** | **1.6%** | **+2.816** | **-2.530** | **+0.286** | **+0.077** | **0.0663** | **+0.219** | **-2.789** | **+213.3** | **52.0%** | **4.31x** |

Every single bucket is net positive under 18c H1 (whereas `TN` loses `-0.603 bp/trade` under 18b H1), with `ZT` contributing `53.3%` (`+113.7 / +213.3 bp`) of 18c's total net P&L and `63.8%` (`+225.1 / +352.8 bp`) of 18b's net P&L.

### Post-Entry GSW Residual Decay Path (Bought Bond `r`, 11:30 `buy_px`)

| Horizon $h$ | 18b Mean $r$ (bp) | 18b Change vs $h=0$ | 18c Mean $r$ (bp) | 18c Change vs $h=0$ |
|---:|---:|---:|---:|---:|
| 0 | +1.982 (SE 0.117) | 0.000 | +1.979 (SE 0.118) | 0.000 |
| 1 | +1.443 (SE 0.115) | -0.505 | +1.451 (SE 0.116) | -0.494 |
| 2 | +1.272 (SE 0.113) | -0.677 | +1.269 (SE 0.114) | -0.678 |
| 5 | +1.248 (SE 0.111) | -0.704 | +1.257 (SE 0.111) | -0.692 |
| 10 (Exit) | +1.136 (SE 0.113) | -0.789 | +1.139 (SE 0.114) | -0.782 |
| 20 | +1.062 (SE 0.124) | -0.778 | +1.075 (SE 0.125) | -0.762 |

![By-Bucket Net P&L and Residual Decay Path](fig2_buckets_and_decay.png)

---

## 8. Correlation of the Two H1 Daily Series (`18b H1` vs. `18c H1`)

| Slice | Sessions ($n$) | Daily Correlation |
|---|---:|---:|
| Full development sample (daily net P&L) | 742 | **`+0.378`** |
| Full development sample (daily gross P&L) | 742 | **`+0.378`** |
| Joint active days (both books have $\ge 1$ open trade) | 662 | **`+0.378`** |
| Top 5% ZN absolute yield-move volatility days | 38 | **`+0.792`** |
| 18b bracket vs. 18b single-future diagnostic (daily net) | 742 | `+0.980` |

In normal sessions the two H1 series are only moderately correlated (`+0.378`), confirming that 18c strips out most of the cash-futures basis noise. On top-5% volatility days, however, correlation jumps to **`+0.792`**: during March 2020's Fed-QE liquidity snapback, cheap off-the-run bonds outperformed both futures AND fairer off-the-run cash neighbors simultaneously.

---

## 9. Open Doubts & Red-Team Risks

1. **Off-the-Run Execution Costs (`Gate 5` Failure):** Both 18b H1 (`-1.125 bp/trade`) and 18c H1 (`-2.789 bp/trade`) fail Gate 5 decisively because the FedInvest survey half-spread (`sell_yield - buy_yield`) averages `~0.75–1.5 bp` per cash order (up to `2.3 bp` round trip on `ZT`, and `3.07 bp` across 18c's 6 cash orders), compared to `desk-v1`'s `0.066–0.072 bp` round trip. Whether FedInvest's `buy_px - sell_px` overstates institutional interdealer off-the-run execution spreads or accurately reflects the illiquidity of seasoned off-the-run CUSIPs (for which `desk-v1` bucket averages are too optimistic) is the single biggest economic question: `+0.29 bp` gross per trade cannot survive even a `0.15 bp` per-order half-spread on 18c's cash legs.
2. **Severe 2020 Stress Dependence in 18c H1:** While 18c passes Gate 2 (`+31.0 bp` in 2018–2019, `+49.1 bp` ex-March–April 2020), **`85.5%`** of 18c's cumulative net P&L comes from 2020 and **`77.0%`** comes from March–April 2020 alone. Across the 760 trades of 2018–2019, 18c averaged only **`+0.041 bp/trade`** net (`t = 0.16` in 2018, `0.50` in 2019), well below the 2020 crisis return (`+0.856 bp/trade`, `Sharpe 2.43`). In calm markets, pure cash-vs-cash reversion at `15:30 eod_px` is barely positive after `desk-v1`.
3. **High Cash-Bracket Fallback Rate in 18c (`66.5%`):** Exactly `647` of `973` 18c trades fell back to a single nearest fair bond (`316` missing a fair bond on one side within 3 years—driven by outer edges and the pre-May-2020 12–18y maturity gap; `210` where the nearest shorter/longer fair bonds failed to bracket B's modified duration due to coupon dispersion between seasoned high-coupon bonds and newer low-coupon notes; `121` where a split leg fell outside `desk-v1`'s fitted size range). That leaves 18c mostly single-bond hedged rather than strictly slope-neutral (`corr_pca2 = -0.193`).
4. **Market-Wide `|eod - buy| > 10 bp` Filter Conflates Macro Moves with Vendor Spikes:** As shown in D0.3, `1,381` eligible bond-days (`0.84%`) fail `|eod_yield - buy_yield| > 10 bp`—almost all on genuine 11:30–15:30 macro rallies/selloffs (`2020-03-10/12/17/18`, `2019-06-19` FOMC, `2018-05-29` Italy) rather than single-CUSIP data errors (only `4` `eod_yield` outliers >25 bp exist in 2018–2020). This blocks 25–30 valid entries and forces joint-trade MTM spanning on volatile afternoons; a future iteration should compare `|(eod_y - buy_y) - bucket_median(eod_y - buy_y)| > 10 bp` to isolate true single-CUSIP vendor spikes.
5. **11:30 Survey vs. 15:30 Execution Lag & Tau Switching:** Bought bonds show `-0.78 bp` of 10-session GSW residual reversion on 11:30 `buy_px` (`-0.50 bp` by session 1), yet 18c captures only `+0.286 bp` gross at 15:30 `eod_px`—suggesting substantial intraday decay between 11:30 and 15:30 ET (or 11:30 survey noise). Additionally, `22.2–22.5%` of entries occur on days when the GSW `(tau1, tau2)` grid optimum switches, which can trigger mechanical residual shifts at bucket edges.
6. **Partial Specials Coverage:** SOMA securities lending flags only `1.64%` of 18c trades (`-0.00001 bp/trade`), which is consistent with hedging via fair (`|s| < 1.0`) non-OTR/non-1st-OFR bonds, but remains a lower bound on true bilateral DVP repo specialness.
