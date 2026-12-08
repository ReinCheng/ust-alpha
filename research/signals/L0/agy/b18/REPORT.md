# L0 Batch 18 Independent Screen (`CRES-1/H1/long10` & `C0` Placebo)

- **Role:** Independent second screen (Antigravity, `gemini-r0-20261208`), written from scratch and blind to any other screener (`src/ustalpha/cashrv/` and `research/signals/L0/codex/b18/` untouched and unread).
- **Binding pre-registration:** `research/signals/L0/batch_2026-12-08_b18_cash.md`.
- **Scope:** Card C0 check 2 (Placebo) and Card C1 H1 (`CRES-1/H1/long10`) on the development window `2018-01-02 .. 2020-12-31` only.
- **Cost model:** `desk-v1` at USD 3k DV01 per order via `ustalpha.eval.desk_cost` (parameters never printed or written).
- **Verdict (Development):** **FAIL** (passes 3 of 5 gates; fails Gate 1 daily net NW $t = 1.452 < 2.0$ and Gate 2 projected validation power $t = 1.185 < 2.0$).

## 1. Pre-Return Rulings (Written Before Computing Any Returns)

Where `batch_2026-12-08_b18_cash.md` is silent, the following conservative rulings were frozen before any return or P&L was computed:

1. **Hard 2020-12-31 Data Seal (Zero 2021+ Reads):** Every dataset loader enforces `<= 2020-12-31` at read time and asserts that no observation dated `>= 2021-01-01` is ever parsed or loaded:
   - FedInvest cash prices (`ustalpha.data.cash.prices`): `2018-01-02 .. 2020-12-31` (partitions `year=2018..2020` only).
   - Treasury auctions (`ustalpha.data.cash.auctions`): filtered to `auction_date <= 2020-12-31` before building on-the-run panels.
   - NY Fed reference rates (`ustalpha.data.funding.reference_rates`): `SOFR` and `EFFR` for `2017-12-20 .. 2020-12-31`.
   - CME futures 1-minute bars (`data/panels/rates_1m/v2` and `data/norm/v1/ohlcv-1m`): DuckDB queries restricted to `year BETWEEN 2018 AND 2020` and `session_date BETWEEN 2018-01-02 AND 2020-12-31`.
   - Federal Reserve GSW par curve (`data/curves/feds200628.csv`, used solely by `ustalpha.risk.dv01`): streamed line-by-line stopping at `DATE <= 2020-12-31` so no 2021+ line is ever parsed.
   - Trades whose scheduled 10-session exit (`i + 10`, or `i + 11` for the delay check) would fall after `2020-12-31` are not entered, keeping every trade complete within development without truncation or 2021 reads.
2. **Marked Session Calendar & Missing 15:30 Futures Marks (PROCESS 2b C1 Coverage):**
   - FedInvest publishes 750 survey dates in `2018-01-02 .. 2020-12-31`. All 750 survey dates are used to fit the daily NSS curve on `buy_px` (11:30 ET survey) and to maintain each CUSIP's causal 60-survey-day rolling residual window for `s`.
   - Futures 15:30 ET marks use the close of the last 1-minute bar in `[14:30, 15:29]` New York time (bar ends `14:31 .. 15:30:00` ET) on the same `session_date`, matching `PROCESS.md` 2b's 1-hour fallback rule (necessary because `ZT` and `TN` occasionally have no print in the exact `15:29` minute, printing at `15:27` or `15:28`).
   - Across all six roots (`ZT, ZF, ZN, TN, ZB, UB`), exactly 8 of the 750 FedInvest dates lack any `14:30-15:29` ET futures bar: 6 SIFMA/CME early closes (`2018-11-23`, `2018-12-24`, `2019-11-29`, `2019-12-24`, `2020-11-27`, `2020-12-24`, closing at 13:15 ET) and 2 Databento `degraded` days (`2020-02-27` stopping at 13:19 ET and `2020-06-30` stopping at 10:10 ET). Following `PROCESS.md` 2b, those 8 unmarked sessions are skipped for trading, holding-period counting, and daily mark-to-market: entries and exits occur only on the 742 fully marked joint sessions, and open positions span an unmarked session inside one return (including all intervening calendar nights of coupon accrual and financing).
3. **Universe & On-the-Run Exclusion:**
   - Eligible bonds on survey day `t`: `security_type` in `{"note", "bond"}`, fixed coupon (`coupon_pct > 0`), remaining maturity `(maturity - date).days / 365.25` in `[1.5, 30.0]` inclusive, finite positive `buy_px` on day `t`, and not the current on-the-run issue of any active nominal coupon tenor `{2, 3, 5, 7, 10, 20, 30}` years from `cash.on_the_run_panel(..., kind="note", auction_table=auctions_dev)` (switches on `auction_date`, literal per pre-registration). Note: 20y resumes in May 2020; zero callable notes/bonds exist in 2018-2020.
   - Mark-to-market and exit valuation (`build_bond_eod_lookup`) retains all fixed-coupon notes/bonds with remaining maturity $\ge 1.0$ year so a bond entered just above 1.5 years (e.g., `9128282K5` on `2018-01-29` at 1.5003y) remains markable and exitable cleanly after rolling below 1.5 years during the 10-session hold.
   - Causality of `eod_px`: eligibility at decision time `t` (13:00 ET) never inspects future `eod_px` availability (0 eligible note/bond rows have missing `eod_px` in 2018-2020).
4. **Daily NSS Curve Fit & Causal Surprise `s`:**
   - On each survey day `t`, compute `buy_yield_pct` via `cash.yield_from_price` at T+1 settlement (`cash.settlement_date`, next weekday). Maturity `m` in the NSS basis is `(maturity - settle).days / 365.25` (years).
   - Fit $y(m) = \beta_0 + \beta_1 L_1(m;\tau_1) + \beta_2 L_2(m;\tau_1) + \beta_3 L_2(m;\tau_2)$ with $L_1(x) = (1 - e^{-x})/x$, $L_2(x) = L_1(x) - e^{-x}$ by ordinary least squares (`np.linalg.lstsq`) over all 19 grid pairs `tau1 in {0.5, 1, 2, 3, 5}`, `tau2 in {5, 8, 12, 20}`, `tau2 > tau1`, choosing the pair with smallest sum of squared yield errors.
   - Residual $r_{i,t} = 100 \cdot (y^{\text{buy}}_{i,t} - \hat{y}_{i,t})$ in bp (positive = cheap).
   - Surprise $s_{i,t} = (r_{i,t} - \mu_{i,<t}) / \sigma_{i,<t}$, where $\mu_{i,<t}$ and $\sigma_{i,<t}$ (`ddof=1`) are computed strictly over CUSIP $i$'s last up to 60 available prior survey-day residuals with date $< t$, requiring at least 40 prior finite residuals (`NaN` if fewer than 40 or $\sigma \le 10^{-12}$).
5. **Bucket Mapping & Cash/Futures Entry DV01:**
   - Hedge bucket at entry from `(maturity - entry_date).days / 365.25`: `[1.5, 3.5) ZT`, `[3.5, 6.5) ZF`, `[6.5, 8.5) ZN`, `[8.5, 12.0) TN`, `[12.0, 22.0) ZB`, `[22.0, 30.0] UB`.
   - Cash cost bucket at entry: nearest of `{2, 3, 5, 7, 10, 20, 30}` years (`UST2YR..UST30YR`), exact ties broken conservatively to the longer bucket. Both buckets and DV01s are fixed at entry for the life of the trade.
   - Cash entry DV01 per 100 par ($\text{DV01}_{100}$, price points per 100 par per 1 bp yield): central finite difference `[price_from_yield(y0 - 0.01) - price_from_yield(y0 + 0.01)] / 2` at entry `eod_px` yield $y_0$ and entry settlement $S_0$. Cash leg P&L in yield bp per unit DV01 is $\Delta V_{100} / \text{DV01}_{100}$.
   - Futures entry DV01 (`dv01_bp`, price bp of par per yield bp): `ustalpha.risk.dv01.futures_dv01_bp_series(root, marked_dates, curve=gsw_dev)` at entry date, fixed for the trade. Short futures P&L on step $d-1 \to d$ is $-100 \cdot (P_d - P^{\text{same contract}}_{d-1}) / \text{dv01\_bp}_{\text{entry}}$.
6. **Cash Carry, Coupons, Financing & Daily MTM Reconciliation:**
   - Accrued interest at settlement $S$: $(c/2) \cdot (S - \text{prev}) / (\text{next} - \text{prev})$ via `cash.coupon_period(S, maturity)`.
   - Coupons paid on step $S_{d-1} \to S_d$: $(c/2) \cdot [n_{\text{rem}}(S_{d-1}) - n_{\text{rem}}(S_d)]$ (exact count of semiannual coupon dates in $(S_{d-1}, S_d]$).
   - Financing on step $S_{d-1} \to S_d$: $P_{\text{dirty},0} \cdot \sum_{k \in [S_{d-1}, S_d)} (r_{\text{fund}}(k) / 100) / 360$, where for each calendar night $k$, $r_{\text{fund}}(k)$ is the latest available overnight rate on or before $k$: `SOFR` for $k \ge 2018\text{-}04\text{-}02$ (first SOFR effective date, published 2018-04-03 08:00 ET) and `EFFR` for $k < 2018\text{-}04\text{-}02$. Using `entry dirty price` $P_{\text{dirty},0}$ matches the pre-registration verbatim and guarantees exact additivity between daily MTM and trade-level P&L.
7. **Futures Roll Mechanics & Cost Booking:**
   - Consistent with `ustalpha.screen.engine`, if a trade enters on a `roll_out` session $t$, the short hedge opens directly in the incoming front contract at `next_px[t]` (1 futures order, no redundant roll). If a `roll_out` session $d$ falls strictly inside the hold ($t < d < t_{\text{exit}}$), the hedge exits the old front at `mark_px[d]` and enters the new front at `next_px[d]`, incurring 2 futures roll orders on session $d$. On exit session $t_{\text{exit}}$, the hedge exits the held contract at `mark_px[t_exit]` (1 futures order).
   - Costs are booked on the session each order executes: entry cash + entry futures on $t$; 2 roll futures orders on intermediate roll session $d$; exit cash + exit futures on $t_{\text{exit}}$.
8. **Signal Selection, Already-Held Rule & Delay Check:**
   - **C1 H1 (`CRES-1/H1/long10`):** On each marked survey day $i$ (with $i + 10 < N_{\text{marked}}$), in each hedge bucket, pick the single eligible bond with the maximum finite $s_{i,t}$ (ties broken by ascending CUSIP). If $s_{i,t} \ge 2.0$ and that CUSIP is not currently held (a trade entered at $i_0$ with exit at $i_0 + 10$ is considered held for decision indices $i_0 \le i \le i_0 + 10$, conservatively preventing duplicate holdings or same-EOD churn and NOT cascading to the second-ranked bond), enter at $i$ and exit at $i + 10$.
   - **Delay check (Gate 5):** Take the exact H1 entry signals `(decision_idx, cusip)`, execute each one session later at `decision_idx + 1` (keeping decision-day buckets while recomputing entry prices, entry DV01s, and financing from `decision_idx + 1`) and exit at `decision_idx + 11` (dropping any whose `decision_idx + 11 >= N_marked`).
   - **C0 Placebo (Check 2):** Using `np.random.default_rng(20261208)`, on each marked survey day $i$ (with $i + 10 < N_{\text{marked}}$) and each hedge bucket (in fixed order `ZT, ZF, ZN, TN, ZB, UB`), sort eligible CUSIPs ascending and draw 1 bond uniformly at random; apply the identical 10-session hedged accounting and `desk-v1` costs.
9. **Daily Series & Gate Arithmetic:**
   - Daily P&L runs over all 742 marked sessions in `2018-01-02 .. 2020-12-31` (flat sessions, including the initial 40-survey-day warmup in early 2018, count as `0.0`, conservative per `ustalpha.screen.verdict`).
   - Gate 1: daily net NW $t$ (Bartlett lag 10) $\ge 2.0$.
   - Gate 2: $t \cdot \sqrt{2/3} \ge 2.0$ ($t \ge 2.4495$).
   - Gate 3: calendar-year net $> 0$ in $\ge 2$ of `{2018, 2019, 2020}` and $\max_y (\text{net}_y / \text{net}_{\text{total}}) \le 0.60$ (requires $\text{net}_{\text{total}} > 0$).
   - Gate 4: mean gross per trade $\ge 3 \times$ mean 4-order entry round-trip cost (`rt_bp`; also checked against mean realized cost including rolls).
   - Gate 5: delayed strategy keeps positive net mean.

## 2. Pre-Return Round-Trip Cost Schedule (`desk-v1` at USD 3k DV01)

Combined 4-order hedged round trip (2 cash orders + 2 futures orders, excluding any intra-hold hedge roll) at the decision size of USD 3k DV01 per order, computed via `ustalpha.eval.desk_cost` before reading any returns:

| Hedge Bucket | Cash Cost Bucket | Maturity Range (Years) | 4-Order Hedged RT at 3k DV01 (bp) |
|---|---|---|---:|
| `ZT` | `UST2YR` | `[1.5, 2.5)` | 0.0698 |
| `ZT` | `UST3YR` | `[2.5, 3.5)` | 0.0647 |
| `ZF` | `UST3YR` | `[3.5, 4.0)` | 0.0685 |
| `ZF` | `UST5YR` | `[4.0, 6.0)` | 0.0677 |
| `ZF` | `UST7YR` | `[6.0, 6.5)` | 0.0696 |
| `ZN` | `UST7YR` | `[6.5, 8.5)` | 0.0843 |
| `TN` | `UST10YR` | `[8.5, 12.0)` | 0.0676 |
| `ZB` | `UST10YR` | `[12.0, 15.0)` | 0.0565 |
| `ZB` | `UST20YR` | `[15.0, 22.0)` | 0.0762 |
| `UB` | `UST20YR` | `[22.0, 25.0)` | 0.0943 |
| `UB` | `UST30YR` | `[25.0, 30.0]` | 0.0839 |

## 3. Data Read Audit & Curve Fit Summary

No dataset dated `2021-01-01` or later was read:

| Dataset | Last Date Read | Coverage Notes |
|---|---|---|
| FedInvest cash prices (`ustalpha.data.cash.prices`) | `2020-12-31` | 750 survey dates (`2018-01-02..2020-12-31`), 0 missing `buy_px`/`eod_px` in 1.5–30y notes/bonds |
| Treasury auctions (`ustalpha.data.cash.auctions`) | `2020-12-31` | Filtered `<= 2020-12-31` prior to OTR construction |
| NY Fed reference rates (`SOFR`, `EFFR`) | `2020-12-31` | `EFFR` through `2018-04-01`, `SOFR` from `2018-04-02` (published `2018-04-03 08:00 ET`), 0 missing FedInvest dates |
| CME futures 1m (`rates_1m/v2` & `norm/v1/ohlcv-1m`) | `2020-12-31` | 742 joint 14:30–15:29 ET marked sessions (8 skipped: 6 early closes, 2 `degraded` days `2020-02-27` & `2020-06-30`); 12 quarterly rolls/root, 0 missing roll prices |
| Federal Reserve GSW par curve (`feds200628.csv`) | `2020-12-31` | Streamed line-by-line stopping at `DATE <= 2020-12-31` |

- **Daily NSS curve fit:** 750 survey days fitted, averaging `226.8` eligible non-OTR bonds/day; mean RMSE `1.78 bp` (median `1.67 bp`, max `5.10 bp`).
- **Reconciliation:** Daily-to-trade sum discrepancy is `< 1e-11 bp` for both C0 placebo (`4.7e-12 bp`) and C1 H1 (`8.0e-13 bp`).

## 4. Card C0 Check 2: Random-Bond Placebo (`seed = 20261208`)

4,392 random hedged trades (1 bond/bucket/marked day, 10-session hold, identical hedge and `desk-v1` costs):

| Metric | Value | Notes |
|---|---:|---|
| Trades | 4,392 | 732 marked entry days $\times$ 6 buckets |
| Mean gross per trade (bp) | `+0.301` | Cash leg `+2.647 bp`, short futures `-2.345 bp` |
| Daily gross mean / NW $t$ (lag 10) | `+1.784 bp/day` / `+1.438` | **Within 2 NW SEs of zero** (`|t| <= 2.0`) |
| Naive i.i.d. per-trade SE / $t$ | `0.037 bp` / `+8.064` | **Fails naive i.i.d. 2-SE check** (60 overlapping trades/day inflate i.i.d. $t$ by 5.6x) |
| Mean 4-order RT / total cost (bp) | `0.075` / `0.081` | Includes intra-hold futures rolls |
| Mean net per trade (bp) | `+0.220` | Positive rather than `-0.075 bp` due to 2019–2020 long-basis/ZT drift |

**Diagnosis of the `+0.301 bp/trade` placebo drift (not an accounting bug):**
- Across `ZF, ZN, TN, ZB, UB`, the 10-day correlation between cash P&L and `-fut` P&L is **`0.986 .. 0.996`** (`ZT`: `0.952`). Coupon-crossing vs non-coupon trades produce virtually identical placebo gross (`ZT`: `+0.934` vs `+0.890 bp`), confirming exact coupon/accrued accounting.
- By year, placebo gross was near zero in 2018 (`+0.078 bp`, net `-0.003 bp`), then turned positive during the 2019–2020 ~200 bp rate rally (`2019: +0.496 bp`, `2020: +0.330 bp`).
- By bucket, **`ZT` alone accounts for `+0.895 bp/trade`** (`ZF +0.363`, `ZN +0.119`, `TN +0.124`, `ZB +0.110`, `UB +0.197`). Two structural factors drive `ZT`: (1) `ustalpha.risk.dv01` uses a 21-month synthetic CTD (`dv01_bp ≈ 1.845`), which runs ~10% below ZT's realized beta to 2y GSW yield changes (`beta = 1.105` in 2018, `1.131` in 2019); (2) the `[1.5, 3.5)` cash bucket averages 2.36y maturity (longer than ZT's 1.75–2.0y delivery basket), earning positive curve roll-down and basis outperformance against ZT during the 2019–2020 easing cycle.

## 5. Card C1 H1 (`CRES-1/H1/long10`) — Five-Gate Verdict

First H1 entry: `2018-03-01` (after 40-survey-day warmup); last entry: `2020-12-15`; last exit: `2020-12-31`. Total: **960 trades** (`134` intra-hold hedge rolls, mean `12.9` open trades/day, max `32`).

| Gate | Requirement | Observed Value | Verdict |
|---|---|---:|---|
| **Gate 1 (Daily Net NW $t$)** | Bartlett lag-10 NW $t \ge 2.0$ | **1.452** (`+0.966 bp/day`, SD `17.61 bp`, SR `0.871`) | **FAIL** |
| **Gate 2 (Power)** | $t \cdot \sqrt{2/3} \ge 2.0$ ($t \ge 2.45$) | **1.185** | **FAIL** |
| **Gate 3 (Sign & Year Share)** | Positive in $\ge 2/3$ years; max year share $\le 60\%$ | **3/3 positive**; max share **53.2%** (`2020`) | **PASS** |
| **Gate 4 (Gross / Round Trip)** | Gross/trade $\ge 3 \times$ mean RT | **11.41x** (`+0.824 bp` / `0.0723 bp`; `10.59x` incl. rolls) | **PASS** |
| **Gate 5 (Delay +1 Session)** | Delayed +1d net mean $> 0$ | **`+0.954 bp/day`**, **`+0.739 bp/trade`** (`NW t = 1.539`, 959 trades) | **PASS** |
| **Overall L0 Screen** | All 5 gates pass | **3 / 5 passed** | **FAIL** |

- **Aggregate P&L (3k DV01/trade):** Gross sum `+791.2 bp`, total `desk-v1` costs `-74.7 bp`, net sum **`+716.5 bp`** (`$2,149,615` cumulative / `$2,897/day` across 742 marked sessions; trade net `+0.746 bp/trade`, hit rate `61.0%`, gross NW $t = 1.601$).
- **Excess over C0 Placebo:** `+0.824 - 0.301 = +0.523 bp/trade` gross selection edge over random hedged bonds.
- **Exposure (PROCESS 2c):** Daily net loads negatively on ZN yield changes (`beta_zn_level = -0.770`, `corr = -0.195`) and curve steepening (`beta_zb_minus_zt_slope = -2.137`). Level-residual NW $t$ falls to **`1.133`** (level + slope residual NW $t = 1.343$).
- **Concentration (PROCESS 2c):** Extreme tail concentration in March 2020: best single day (`2020-03-16`: `+270.2 bp`) = **37.7%** of 3-year net; top 5 days (all in `2020-03-16..2020-03-27`) = **101.6%** of total net (`mean daily net ex top 5 days = -0.016 bp`). Worst days were also March 2020 (`2020-03-18: -174.3 bp`, `2020-03-11: -173.8 bp`). Excluding the top 1% of trades (10 trades), mean trade net stays positive at `+0.496 bp/trade`.

![Cumulative P&L and Cash vs Futures Legs](fig1_cumulative_net_bp.png)

## 6. By-Year Breakdown

| Year | Sessions (Active) | Trades | Gross Sum (bp) | Cost Sum (bp) | Net Sum (bp) | Mean Daily Net (bp) | Net / Trade (bp) | Daily NW $t$ | Ann. Sharpe | Share of Net |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2018 | 247 (206) | 294 | +73.2 | 21.9 | +51.3 | +0.208 | +0.261 | 0.703 | 0.590 | 7.2% |
| 2019 | 248 (248) | 383 | +314.3 | 30.5 | +283.8 | +1.144 | +0.658 | 3.324 | 2.924 | 39.6% |
| 2020 | 247 (246) | 283 | +403.8 | 22.3 | +381.5 | +1.544 | +1.369 | 0.796 | 0.835 | 53.2% |
| **Total** | **742 (700)** | **960** | **+791.2** | **74.7** | **+716.5** | **+0.966** | **+0.746** | **1.452** | **0.871** | **100.0%** |

Notice the regime dichotomy: in calm 2019, H1 achieves `NW t = 3.32` (`Sharpe = 2.92`), whereas in 2020 the March basis crash (`-360 bp` drawdown in 7 sessions) and Fed-QE rebound (`+660 bp`) dominate daily variance, collapsing 2020's NW $t$ to `0.80` despite generating 53.2% of total net P&L.

## 7. By-Bucket Breakdown & Cash vs. Futures Decomposition

| Bucket | Trades | Rolls | Cash Gross (bp) | Futures Hedge (bp) | Gross / Trade (bp) | Mean RT (bp) | Net / Trade (bp) | Net Sum (bp) | Hit Rate | Gross / RT | Placebo Gross (bp) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `ZT` | 378 | 58 | +4.132 | -2.879 | +1.253 | 0.0678 | +1.180 | +446.0 | 65.9% | 18.49x | +0.895 |
| `ZF` | 249 | 34 | +4.258 | -3.787 | +0.470 | 0.0682 | +0.397 | +98.8 | 58.6% | 6.90x | +0.363 |
| `ZN` | 95 | 14 | +3.647 | -2.697 | +0.950 | 0.0843 | +0.857 | +81.5 | 61.1% | 11.27x | +0.119 |
| `TN` | 64 | 7 | +4.837 | -4.303 | +0.534 | 0.0676 | +0.462 | +29.6 | 62.5% | 7.90x | +0.124 |
| `ZB` | 57 | 8 | +1.788 | -1.709 | +0.079 | 0.0738 | +0.001 | +0.1 | 45.6% | 1.07x | +0.110 |
| `UB` | 117 | 13 | +6.561 | -5.950 | +0.611 | 0.0874 | +0.518 | +60.7 | 57.3% | 6.99x | +0.197 |
| **All** | **960** | **134** | **+4.321** | **-3.496** | **+0.824** | **0.0723** | **+0.746** | **+716.5** | **61.0%** | **11.41x** | **+0.301** |

- `ZT` contributes **62.2%** (`+446.0 / +716.5 bp`) of total H1 net P&L, but `+0.895 bp` of its `+1.253 bp` gross is shared with the random-bond placebo (`+0.358 bp` excess).
- The cleanest excess over placebo appears in **`ZN`** (`+0.950` vs `+0.119 bp` = `+0.831 bp`), **`UB`** (`+0.611` vs `+0.197 bp` = `+0.414 bp`), and **`TN`** (`+0.534` vs `+0.124 bp` = `+0.410 bp`). `ZB` has essentially zero edge (`+0.001 bp/trade` net, below placebo).

## 8. Residual Decay Path & Threshold Diagnostics

Mean NSS curve residual $r$ (bp, measured on 11:30 ET `buy_px`, positive = cheap) after H1 entry across sessions $h = 0 .. 20$:

| Horizon $h$ | $n$ | Mean $r$ (bp) | SE (bp) | Median $r$ (bp) | Mean Change vs $h=0$ (bp) |
|---:|---:|---:|---:|---:|---:|
| 0 | 960 | +0.926 | 0.060 | +1.089 | 0.000 |
| 1 | 958 | +0.478 | 0.059 | +0.557 | -0.454 |
| 2 | 957 | +0.413 | 0.058 | +0.502 | -0.519 |
| 3 | 956 | +0.363 | 0.058 | +0.443 | -0.568 |
| 5 | 956 | +0.319 | 0.058 | +0.412 | -0.612 |
| 7 | 955 | +0.273 | 0.058 | +0.348 | -0.658 |
| 10 (Exit) | 953 | +0.241 | 0.057 | +0.336 | -0.687 |
| 15 | 941 | +0.226 | 0.058 | +0.327 | -0.717 |
| 20 | 931 | +0.194 | 0.057 | +0.318 | -0.749 |

- **Threshold sensitivity (diagnostic only, no gate):** Per-trade gross rises monotonically with $s$: `s >= 1.5` (`1,263` trades, `+0.663` gross, `+0.584` net, `NW t = 1.433`); `s >= 2.0` (`960` trades, `+0.824` gross, `+0.746` net, `NW t = 1.452`); `s >= 2.5` (`593` trades, `+1.179` gross, `+1.102` net, `NW t = 1.395`).

![Residual Decay Path and By-Bucket P&L](fig2_residual_decay_and_buckets.png)

## 9. Open Doubts & Red-Team Risks

1. **Unhedged Common Basis Factor (Primary Failure Mode):** Because H1 is **long-only cash vs. short futures**, all simultaneous positions (up to 32 open trades at once) load on the exact same **long cash-futures basis** factor. During the March 2020 dash-for-cash, that common basis factor caused a `-360 bp` (`-$1.08M` at 3k DV01/trade) drawdown in 7 sessions and inflated 3-year daily volatility to `17.6 bp/day`, causing Gates 1 and 2 to fail and making `top5_day_share = 101.6%`. A cash-vs-cash cross-sectional expression (long cheap off-the-run vs. short rich off-the-run in the same bucket, subject to specials/repo availability) or volatility-scaled book sizing would isolate the real `-0.69 bp` curve reversion (`fig2`) without taking massive unhedged futures basis exposure.
2. **ZT Placebo Drift & DV01 Proxy Mismatch:** `ZT` contributes 62% of total H1 net P&L, yet random `ZT`-bucket bonds earn `+0.895 bp/trade` gross in 2018–2020 because `ustalpha.risk.dv01` uses a 21-month CTD (`dv01_bp ≈ 1.845`, ~10% below ZT's realized 2y beta) and `[1.5, 3.5)` bonds average 2.36y maturity. Using exact CTD DV01 or hedging with maturity-matched cash neighbors would sharpen neutrality.
3. **11:30 Survey vs. 15:30 Execution Lag:** Nearly half (`-0.454` of `-0.687 bp`) of the 10-day `buy_px` residual drop occurs between day 0 and day 1 (`h = 0 -> 1`), yet delaying entry by 1 full session (`Gate 5`) preserves `+0.739 bp/trade` net (`NW t = 1.539`). This suggests part of the `h = 0 -> 1` `buy_px` drop already occurs before 15:30 ET on day 0 (or reflects 11:30 survey noise that is absent from `eod_px`), while the captured trade P&L is slower-moving reversion plus basis/carry.
4. **OTR Exclusion Timing (Auction Date vs. Issue Date):** Following `cash.on_the_run` literally switches OTR on `auction_date`, leaving the outgoing OTR eligible during the 2–8 business days before the new issue settles and enters FedInvest. If the outgoing OTR still trades special during those days, its residual could be distorted (though it would typically be rich, $r < 0$, rather than cheap, $s \ge 2$).
5. **Repo Financing & Market-Holiday Settlement:** Financing uses general collateral (`SOFR`/`EFFR`), which is conservative for long cash (specialness would only *lower* financing cost for a long holder, i.e., raise returns). However, `cash.settlement_date` uses weekdays (`BDay(1)`) ignoring federal holidays, and `desk-v1` costs during March 2020 stress (when off-the-run cash bid-ask widened dramatically) are a lower bound on realized transaction costs.
6. **Already-Held Non-Cascading Rule:** Under Ruling 8, if the #1-ranked bond in a bucket is already held, the bucket skips rather than cascading to the #2-ranked bond; and re-entry is blocked through the exit session inclusive. Alternative interpretations (cascading to runner-up or allowing same-EOD roll-over on exit day) would change trade counts and turnover modestly but would not eliminate the March 2020 basis drawdown driving the Gate 1–2 failure.
