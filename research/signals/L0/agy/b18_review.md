# Red-team design review: L0 batch 18 (cash Treasury RV)

Reviewed `research/signals/L0/batch_2026-12-08_b18_cash.md`, `research/data_reports/fedinvest.md`, `research/signals/PROCESS.md`, and the underlying readers (`cash.py`, `funding.py`, `dv01.py`, `desk_cost.py`, `screen/marks.py`, `screen/windows.py`, `screen/verdict.py`).

Overall verdict: **Do not run C1 or C2 until the fatal items below are fixed.** Four design bugs can manufacture fake alpha or silently break replication between Codex and Antigravity. Several gate rules will also falsely kill real cash RV signals.

---

## Summary of findings

| # | Area | Severity | Core risk (fake alpha / missed alpha) |
|---|---|---|---|
| 1 | Look-ahead: exit-day `eod_px`, SOFR in C2, early closes, 2018 clock | **Fatal** | Future `eod_px` leaks into day-t universe & curve; C2 SOFR can leak t+1; unverified 2018 & early-close clocks |
| 2 | On-the-run & reopening leak (`cash.on_the_run` auction vs issue date) | **Fatal** | Current OTR enters the eligible universe during every 2–8 day when-issued window |
| 3 | Financing & specials (S1 shorts at GC; unused SOMA seclending data) | **Fatal** (S1) / **Minor** (H1) | Shorting rich bonds at GC turns repo specialness into pure fake alpha |
| 4 | Stale or matrix-priced off-the-run quotes | **Fatal** | `argmax s >= 2.0` selects stale quotes on big rate moves; delayed catch-up creates fake reversion |
| 5 | Price-source mismatch (`buy_px` vs `eod_px` & EOD outlier spikes) | **Material** | EOD has 321 >25 bp spikes in 2018–2022 (vs 7 in BUY); 4-hour 11:30–15:30 gap loses fast reversion |
| 6 | Accrued, settlement & coupon boundary errors (`cash.settlement_date`) | **Material** | `cash.settlement_date` ignores market holidays; ambiguous coupon boundary & weekend repo nights |
| 7 | Hedge mismatch & futures rolls | **Material** | Wide buckets turn C2 into a mechanical curve flattener; synthetic CTD DV01 errors; 15:30 roll gaps |
| 8 | Cost understatement | **Material** | `desk-v1` bucket averages understate illiquid off-the-run and March 2020 spreads |
| 9 | Universe selection & unweighted YTM curve fit | **Material** | YTM fit across coupons creates slope-driven fake signals; 2–7y CUSIP density dominates 10–30y fit |
| 10 | Overlapping trades & Newey-West t-statistic | **Material** | Negative lag-1 noise shrinks NW SE (inflates t); March 2020 pile-up (up to 60 trades) dominates variance |
| 11 | Window choice (2020 in dev; 60% year-share cap in 2-year val) | **Material** | 60% cap will falsely reject real high-vol-regime signals in both 2018–2020 and 2021–2022 |
| 12 | Power gate (`t >= 2.45`) | **Material** | Demands Sharpe >= 1.46 in 2.8 dev years; only gives 50% power for `t_val >= 2` while BOOK val only needs `mean > 0` |
| 13 | Delay check (Gate 5) | **Material** | Misses multi-day stale/slope/specials fake alpha (9/10 days overlap); can kill real fast reversion |
| 14 | Replication ambiguities (Codex vs Antigravity) | **Material** | Six unspecified edge cases that will make two independent implementations disagree |

---

## Detailed findings

### 1. Look-ahead (clocks of `buy_px`, `eod_px`, SOFR, futures marks)
- **Severity:** **Fatal**
- **Why:**
  1. **Exit-day `eod_px` in eligibility:** Section 3 defines eligible bonds as having "an `eod_px` on the entry and exit days." That same eligible set is used to fit day `t`'s NSS curve and pick day `t`'s trades. Knowing at 13:00 on day `t` whether `eod_px` exists at 15:30 on day `t` and day `t+10`/`t+21` is direct look-ahead and fails `assert_causal`. It also leaks validation prices for late-December 2020 entries.
  2. **SOFR clock in C2 (`CCARRY-1`):** `funding.py` (`rates_available_at`) confirms SOFR for business day `t` is published at 08:00 New York on day `t+1`. At 13:00 on day `t`, only day `t-1`'s SOFR is known. Using day `t`'s SOFR in C2's carry rank is 1-day look-ahead. Worse, C2 trades on the **first survey day of each month**, when the latest published SOFR (`t-1`) is the **month-end/quarter-end turn rate** (which spiked heavily in Dec 2018 and Sept 2019), distorting the 21-day expected carry rank across coupons/durations.
  3. **Unverified 2018 clock & 2020 2y anomaly:** `fedinvest.md` ran `snapshot_time_profile` only on **2019–2026**, never on **2018** (one-third of development). It also checked only on-the-run bonds, never the off-the-run bonds batch 18 trades. In 2020, 2y EOD peaked at 15:03 (`R² = 0.702`, vs 0.672 at 15:30).
  4. **SIFMA early-close days (~5–6/year):** Cash Treasuries close at 14:00 ET, and CME futures often lack a 15:30 bar or close early. Entry on a 14:00 close after a "post-13:00" `buy_px` release leaves almost no execution window and breaks the 15:30 futures match.
  5. **Entry DV01 timing:** Sizing from `eod_px` entry yield uses the 15:30 price rather than the 13:00 decision price; if `eod_px` has a spike, sizing scales wrongly.
- **Smallest fix:**
  - Define day `t` eligibility strictly from data with `available_at <= 13:00 ET` on day `t` (finite `buy_px`, maturity 1.5–30y, not OTR). Never condition on entry or exit `eod_px`.
  - In C2's signal, require `available_at <= decision_ts` for SOFR (and use the trailing 5-day median of published SOFR so month-end spikes do not corrupt 21-day carry). Note SOFR's first effective date is `2018-04-02` (published `2018-04-03` 08:00 ET): use EFFR for signals before `2018-04-03`, and SOFR for realized financing from night `2018-04-02` on.
  - Run `snapshot_time_profile` on 2018 and on off-the-run bonds across all 6 hedge buckets before running C1/C2. Skip new entries on SIFMA early-close days, and add a last-bar fallback in 15:00–15:30 for futures marks.

### 2. On-the-run and reopening effects
- **Severity:** **Fatal**
- **Why:**
  1. **When-issued gap leaks the live OTR into the universe:** `cash.on_the_run(date, term)` switches to the new issue on its **auction date** (`cash.py` lines 1099–1120). Yet `fedinvest.md` proves a new issue first appears in FedInvest on its **issue date** (2–8 business days later). Excluding `cash.on_the_run` therefore excludes a CUSIP not yet in FedInvest and **lets the current live OTR enter the eligible universe** for 2–8 days every month (2y/3y/5y/7y) and every quarter (10y/20y/30y). Right then, the old OTR is still special in repo and about to roll off specialness—creating sudden residual jumps.
  2. **First off-the-run (1st OFR) still trades special:** GSW itself excludes both OTR and 1st OFR (`fedinvest.md` line 211). Keeping 1st OFR leaves strong repo specialness and roll-off dynamics in the sample.
  3. **History contamination across the OTR roll:** 10y, 20y, and 30y OTRs stay OTR for ~63 trading days (across two reopenings). If residuals `r` are tracked while a bond is OTR, its 60-day baseline reflects its rich OTR level (-5 bp); the day it rolls off OTR, its cheapening mechanically triggers `s >= 2.0`.
  4. **Unspecified OTR tenor list:** Batch 18 does not list which tenors to pass to `cash.on_the_run` (e.g., 20y did not exist before May 2020).
- **Smallest fix:**
  - Exclude OTRs using **both** `auction_date <= date` and `issue_date <= date` (or switch on `issue_date` AND exclude 1st OFR, matching GSW).
  - Explicitly list nominal tenors `{2, 3, 5, 7, 10, 20, 30}` (ignoring 20y before May 2020).
  - Rule that a bond's 60-day residual lookback counts **only days the bond was eligible** (never OTR days).

### 3. Financing and specials (shorts at general collateral)
- **Severity:** **Fatal** for S1 (`CRES-1/S1/ls10`); **Minor** for H1/C2
- **Why:**
  1. **Shorting rich bonds at GC creates pure fake alpha:** An off-the-run CUSIP usually prints `s <= -2.0` (sharply rich) because it is **special in repo** (short squeeze, CTD demand, SOMA scarcity). Its price rationally embeds the PV of specialness. Crediting a short with GC (SOFR) ignores 50–300+ bp/yr of borrow cost, then books the post-squeeze price drop as fake profit.
  2. **We already have CUSIP-level specialness data on disk:** `research/data_reports/nyfed_seclending.md` documents `ustalpha.data.funding.seclending_details()` (1999–2026, median 96 CUSIPs/day, fee above the 5 bp floor, **public at ~12:20 ET — 40 minutes before the 13:00 decision**). Claiming "we have no CUSIP specials data" ignores an existing local table.
  3. **SOFR understates dealer long funding slightly:** `repo_rates.md` shows OFR GCF Treasury repo averages **+6.2 bp above BGCR** (roughly +4–5 bp above SOFR), widening in funding stress. Over a 21-session C2 hold in the 2y bucket (`mod_dur ~ 1.9`), a 6 bp annual funding gap is ~0.26 bp of yield.
- **Smallest fix:**
  - For S1, join `seclending_details()` causally (`available_at <= 13:00 ET`), deduct at least `max(0, wavg_fee_bp - 5)` from short financing on every night the CUSIP appears in SOMA lending, and report the share of S1 shorts that are SOMA-special. Treat S1 as diagnostic only until true DVP specials data exist.
  - For H1 and C2, run a funding stress at OFR GCF Treasury repo (or SOFR + 10 bp).

### 4. Stale or matrix-priced off-the-run quotes
- **Severity:** **Fatal**
- **Why:**
  1. **`argmax s >= 2.0` is a magnet for stale quotes:** If a seasoned off-the-run CUSIP's `buy_px` and `eod_px` fail to update on a big rally day, its yield looks artificially high (`r_t` spikes -> `s >= 2.0` -> bought!). Entering at that same stale `eod_px` and exiting 10 days later after the quote catches up books **100% fake alpha** that no live desk could execute.
  2. **Matrix-priced `eod_px` fakes smoothness:** `fedinvest.md` notes the `END OF DAY` valuation methodology is undocumented, and `BUY - SELL` is zero in 7.1% of rows. If illiquid off-the-run EOD marks are matrix-interpolated off a smooth curve, they will either erase real dislocations or show artificial mean-reversion and understated volatility.
- **Smallest fix:**
  - Before running C1/C2, audit off-the-run staleness by bucket: share of `dpx == 0` when futures move > 5 bp, daily beta of individual off-the-run `dy_eod` to futures `dy`, and whether `s >= 2.0` entries cluster on large rate-move days or zero-change quotes.
  - Add a causal filter excluding CUSIPs whose `buy_px` did not move (`|buy_px(t) - buy_px(t-1)| == 0`) on days when the bucket future moved > 2 bp, and test sensitivity to buying the #2-ranked bond vs #1.

### 5. Price-source mismatch (`buy_px` vs `eod_px` and EOD outlier spikes)
- **Severity:** **Material**
- **Why:**
  1. **No-shared-error claim is unproven:** Batch 18 claims "no bid-ask bounce or stale-quote reversion by construction" because `buy_px` and `eod_px` differ. That fails if both draw from the same dealer quote feed or if an off-the-run mark stays stale from 11:30 through 15:30.
  2. **EOD has 45x more outlier spikes than BUY:** `fedinvest.md` (lines 398–409) flags **321 single-day >25 bp yield spikes in EOD** across 2018–2022 (147 in dev, 174 in val), compared to only **7 in BUY**. Even though many are bills or short maturities, notes and bonds >1.5y are affected (16 bonds and 12 notes flagged in 2026 alone). A single bad `eod_px` on entry or exit injects ±25 bp of fake P&L.
  3. **4-hour staleness can miss real alpha:** `buy_px` is an 11:30 snapshot executed at 15:30 `eod_px`. Coupon auctions (13:00) and FOMC (14:00) occur in between. Fast dislocations can revert before 15:30, causing C1 to miss real edge.
- **Smallest fix:**
  - Audit `yield_outliers` restricted to eligible `1.5–30y` notes/bonds in 2018–2022 before running C1/C2, and check whether `eod_px` sits at mid (`buy_px`) or bid (`sell_px`) on flat afternoons.
  - Report the intraday residual decay `r_eod(t) - r_buy(t)` on traded bonds to distinguish same-day noise from persistent dislocations.

### 6. Accrued interest, settlement, and coupon errors
- **Severity:** **Material**
- **Why:**
  1. **`cash.settlement_date` ignores market holidays:** Confirmed in `cash.py` lines 754–764 (`trade_date + BDay(1)`). Before every federal/bond holiday (about 10 times/year), `settlement_date` lands on the holiday itself instead of the next business day. That corrupts accrued interest (~1 bp of price on a 4% coupon), cuts financing nights by 1 day, and breaks SOFR joins (no SOFR on holidays).
  2. **Coupon boundary unspecified:** Batch 18 says "coupons paid in between" without stating the exact rule. In US Treasuries, a trade settling on a coupon date is ex-coupon, so a holder earns coupons strictly satisfying `entry_settle < coupon_date <= exit_settle`. An off-by-one boundary error creates ±200 bp price spikes on coupon dates.
  3. **Weekend/holiday repo day-count:** Overnight repo finances actual calendar nights `(next_settle - settle) / 360` using the prior business day's rate (3 nights over weekends, 4 over holiday weekends). Counting only business days (`1/360`) understates financing by ~30%.
  4. **Odd first coupons:** `cash.py` ignores odd first coupons (`fedinvest.md` line 121), which can introduce small yield/accrued errors on young notes.
- **Smallest fix:**
  - Compute settlement as the **next FedInvest/bond-market business day** strictly after `trade_date` (never `BDay(1)`).
  - Pin down exact `actual/360` calendar-night financing summing to `(exit_settle - entry_settle).days`, and mandate `entry_settle < coupon_date <= exit_settle` for coupons.

### 7. Hedge mismatch and futures rolls
- **Severity:** **Material**
- **Why:**
  1. **Wide buckets leave large slope exposure (and turn C2 into a curve bet):** Hedging `[1.5, 3.5)` with `ZT` (1.75y CTD), `[3.5, 6.5)` with `ZF` (4.17y CTD), or `[12, 22)` with `ZB` (15y CTD) leaves 2–7 years of maturity gap. In **C2 (`CCARRY-1`)**, on an upward-sloping curve, the highest carry+roll-down bond in each bucket is almost always at the **longest maturity edge** (3.4y, 6.4y, 11.9y, 21.9y, 29.9y). C2 becomes a mechanical curve flattener rather than a bond-picking rule. In **C1**, unhedged slope and convexity mismatch adds noise that lowers t-stats (missed alpha) or adds directional curve luck (fake alpha).
  2. **Synthetic CTD DV01 proxy error (`ustalpha.risk.dv01`):** `dv01.py` assumes a synthetic par bond at the exact short maturity bound (`21, 50, 78, 113, 180, 300` months) whenever yields <= 6% (100% of 2018–2022). In low-rate years (2020–2021), actual CTDs often had much higher coupons and different modified durations, causing 5–15% DV01 hedge errors and large directional leakage during 100 bp moves.
  3. **Futures implicit carry:** "Futures carry nothing" is true for cash flows, not economics. Shorting a future loses the CTD's implied net carry. C2 ranks bonds on raw carry+roll-down without accounting for the bucket CTD's carry.
  4. **15:30 roll mechanics & roll gaps:** The existing `screen/marks.py` only builds 15:00 marks, not 15:30 marks, and converts a missing `next_px` on a roll session into a 0-return "roll gap." In a hedged cash-futures trade, a roll gap leaves the cash bond **100% unhedged for a full session**. Also, roll DV01 handling across a contract switch is unspecified.
- **Smallest fix:**
  - Add a **two-future bracketing hedge** (duration-matched across adjacent futures to neutralize local slope) as the primary hedge or mandatory diagnostic, and report level (PCA1) and slope (PCA2) betas plus level/slope-residual P&L per `PROCESS.md` 2c.
  - On futures roll days, require a 15:00–15:30 last-bar fallback for both front and next contracts so roll gaps never occur; never difference two contract symbols.

### 8. Cost understatement
- **Severity:** **Material**
- **Why:**
  1. **Off-the-run tail vs `desk-v1` bucket averages:** `desk-v1` reflects average desk cash execution in 7 tenor buckets, dominated by liquid OTRs and near-OTRs. Batch 18 excludes OTRs and picks extreme `argmax s >= 2.0` dislocations—typically the **least liquid, seasoned off-the-run bonds** with much wider spreads.
  2. **Static costs in March 2020:** Applying normal-regime `desk-v1` costs during March–April 2020 (when off-the-run bid-ask spreads widened 5x–10x) while harvesting March 2020's huge dislocations severely overstates net returns.
  3. **Unused CUSIP-level spread data:** FedInvest itself gives `buy_px` (mid) and `sell_px` (bid) for every CUSIP every day, so `buy_px - sell_px` directly measures each picked bond's survey half-spread on the trade date.
- **Smallest fix:**
  - Keep `desk-v1` as the decision cost (per `PROCESS.md`), and add a mandatory **off-the-run cost stress** charging `max(desk_v1_cash, survey half-spread in yield bp from buy_px - sell_px)` per cash order (plus 2x `desk-v1` in March–April 2020). Report both.

### 9. Survivorship, universe selection, and the NSS curve fit
- **Severity:** **Material**
- **Why:**
  1. **Unweighted YTM fit across coupons:** Fitting NSS by OLS in **yield** treats a seasoned 7.5% coupon bond and a new 0.5% coupon note of the same maturity as having the same duration. When the yield curve steepens (2020, 2022), the YTM gap between high- and low-coupon bonds shifts mechanically with curve slope—creating fake `s >= 2.0` signals that do not mean-revert unless the slope reverses.
  2. **Maturity density skew:** Unweighted OLS puts ~65% of the weight on the crowded 1.5–7y sector (monthly issuance) and very little weight on 10–30y (quarterly issuance), plus the new 20-year cheapness hump that appears mid-development in May 2020. The NSS curve will leave structural bends in the long end.
  3. **NSS grid jumps:** Allowing `(tau1, tau2)` to jump across discrete grid pairs each day (including near-collinear pairs like `(5, 8)` or `(3, 5)`) can cause boundary wiggles and spurious residual jumps at 1.5y and 30y.
  4. **Missing `buy_px` (10.5% of notes):** Rolling 60-day windows behave differently depending on whether missing days are skipped or counted in calendar survey days.
- **Smallest fix:**
  - Weight the NSS fit inversely by local maturity density (equal weight per hedge bucket) and either fit to **zero/discount prices** or include a coupon/duration check on picked bonds. Log how often `(tau1, tau2)` jumps coincide with `s >= 2.0` entries.
  - Explicitly exclude callable bonds (`call_date.notna()`), define the 60-day window as the **previous 60 market survey days** (requiring >= 40 valid observations of that CUSIP), and confirm open trades always exit on schedule even if remaining maturity drops below 1.5y mid-hold.

### 10. Overlapping trades and the t-statistic
- **Severity:** **Material**
- **Why:**
  1. **Negative autocorrelation inflates Newey-West t:** If `eod_px` has single-day quote noise, daily mark-to-market returns show negative lag-1 autocorrelation. Bartlett Newey-West then produces a **smaller** long-run SE than the ordinary i.i.d. SE, artificially pushing noisy rules over the t-gate.
  2. **Time-varying trade count (up to 60 simultaneous trades):** In quiet months, C1 holds a few trades; in March 2020, `s >= 2.0` fires across all buckets every day, stacking up to 60 trades at 5x normal volatility. Daily P&L variance explodes by >100x in one month, breaking finite-sample NW asymptotics.
  3. **Lag 10 vs C2's 21-session hold:** Lag 10 is shorter than C2's 21-session monthly carry cycle.
  4. **Daily MTM vs exit-booked ambiguity:** If anyone books trade P&L on exit day instead of true daily MTM, lag-10 NW is invalid.
- **Smallest fix:**
  - Mandate **true daily mark-to-market P&L** (reconciled to trade P&L) and floor the standard error at the i.i.d. SE: `SE = max(SE_iid, SE_NW_lag10, SE_NW_lag21)`.
  - Report NW t both on raw summed daily P&L and on **volatility-targeted / gross-DV01-capped** daily P&L so a March 2020 position pile-up cannot hijack the test.

### 11. Window choice (2020 in development; 60% year-share cap)
- **Severity:** **Material**
- **Why:**
  1. **March 2020 dominates a 3-year dev window and triggers a false kill under Gate 3:** 2018 loses ~2 months to the 40-day lookback (~2.8 effective years). March 2020 had 4–5x normal cash RV dislocations. A genuine signal earning +20 bp in 2018, +20 bp in 2019, and +80 bp in 2020 has a **67% year share in 2020** and **fails Gate 3 (>60%)** precisely because it worked best when dealer balance sheets were most constrained.
  2. **60% year-share cap on a 2-year validation window (2021–2022) is nearly impossible to pass:** 2021 was ZLB low-vol; 2022 was a historic 425 bp rate shock with ~3x higher curve noise. Requiring neither year to exceed 60% forces `2022 / 2021 <= 1.5`, which will reject almost any real volatility-sensitive cash RV strategy.
  3. **Holdout registration & reader guard:** `ustalpha.screen.windows` hardcodes `2010–2018` dev / `2019–2022` val, so `cashrv` cannot call it directly. Also add a `[b18]` entry to `configs/holdouts.toml` documenting prior read exposure (`fedinvest.md` OTR checks).
- **Smallest fix:**
  - Replace the raw 60% year-share cap with a **regime-split check**: in development, require positive net in **2018–2019 combined (ex-2020)** AND positive net in **2020**, plus positive net **ex-March–April 2020**. In the 2-year validation window (`2021–2022`), drop the 60% single-year cap (or apply it only to volatility-scaled daily P&L) and require positive net in both years or positive overall with `ex-best-5-days > 0`.

### 12. The power gate (`t >= 2.45`)
- **Severity:** **Material**
- **Why:**
  1. **It is a harsh t-gate, not a power gate:** Requiring `t_dev * sqrt(2/3) >= 2.0` (`t_dev >= 2.45`) makes Gate 1 (`t >= 2.0`) dead code and demands an annualized net Sharpe of **`2.45 / sqrt(2.8) = 1.46`** on a single raw sleeve in development. That contradicts `BOOK_2026-12-07.md` section 2, which noted that `t >= 2` already kills the Sharpe 0.5–1.0 sleeves the book needs.
  2. **Math mismatch with both power and validation:** `t_dev * sqrt(2/3) = 2.0` only gives **50% power** (not 80%) for `t_val >= 2.0`, AND validation for book admission only requires `mean > 0` (`BOOK` section 2), while the actual sealed holdout is **4 years** (`2023–2026`), not 2 years!
- **Smallest fix:**
  - Replace Gate 2 with a genuine **pre-data power check** (per `PROCESS.md` section 1): using the daily volatility of C0's placebo hedged book, compute the 4-year holdout MDE (`2.0 * sd / sqrt(4 * 252)`) and verify it is below the economically plausible cash-RV return. Keep Gate 1 at `t >= 2.0` for standalone L0 promotion (and `BOOK`'s `t >= 1.0` for book-candidate tracking).

### 13. The delay check (Gate 5)
- **Severity:** **Material**
- **Why:**
  1. **Too weak against persistent fake alpha:** Shifting a 10-day hold from `t..t+10` to `t+1..t+11` keeps **9 of 10 holding days identical**. Fake alpha from multi-day stale pricing, unhedged slope exposure (C2), missing repo specials (S1), or cost understatement passes Gate 5 effortlessly.
  2. **Too harsh on fast real alpha:** Because `buy_px` is already 4 hours old at day `t`'s `eod_px`, entering at `t+1` EOD means trading **28 hours after the signal**. For fast 5- to 10-day inventory reversion, missing day 1 (`eod(t) -> eod(t+1)`) can erase net profit after 4 orders of cost and falsely kill a real edge.
- **Smallest fix:**
  - Keep the exact same trade list and shift entry/exit by +1 session. Require delayed **gross** mean > 0 (not net > 0), AND add a **day-1 concentration guard**: flag any signal where >50% of total 10-day gross arrives on session 1 alone (which diagnoses same-day `eod_px` staleness/noise), cross-checked against the day 0–20 residual decay path.

### 14. Specification ambiguities (will break Codex vs Antigravity blind replication)
- **Severity:** **Material**
- **Why:** Six small gaps will cause Codex and Antigravity to get different trade counts and P&L:
  1. **6 vs 7 buckets:** Line 18 says "up to seven buckets"; lines 60–62 list 7 cash cost buckets (`2,3,5,7,10,20,30`) but only **6 hedge buckets** (`ZT, ZF, ZN, TN, ZB, UB`). Clarify that C1 and C2 pick at most **1 bond per hedge bucket (6/day)** and map each bond to the nearest of the 7 cash cost buckets.
  2. **Already-held tie-break:** In C1, if the `argmax` bond is already held, do you skip the bucket today or buy the #2 eligible bond (if `s >= 2.0`)?
  3. **Window-end open trades:** Are entries in the last 9 (C1) or 20 (C2) sessions of `2020-12-31` and `2022-12-31` dropped, or force-closed at the window's last session?
  4. **Cash DV01 formula:** Explicitly specify `DV01_per_100 = dirty_px * mod_dur / 10_000` (using dirty price, not clean price; numerical bump or exact analytic derivative of street-convention dirty price).
  5. **C2 roll-down horizon & sign:** Specify exact roll-down formula `+(y_fit(T) - y_fit(T - dt))` with `dt = (exit_settle - entry_settle).days / 365.25` (or `21/252`), and confirm whether C2 holds 21 sessions (independent of next month's start) or month-start to month-start.
  6. **Holm family rule:** Clarify whether Holm adjusts only reported secondary p-values (since "H1 alone decides") or tightens H1's gate.

---

## Is C0 (`ENG-1`) a sufficient engine check?

**No.** C0 is a decent smoke test for date alignment, but it misses the most dangerous engine bugs.

- **Correlation is blind to scale, carry, and coupons:** Both C0.1 (`corr >= 0.9` between 1st OFR 10y and ZN) and C0.3 (`corr >= 0.8` between 5y cash and ZF) use Pearson correlation. Correlation is unchanged if DV01 is off by 2x, if financing has the wrong sign, if accrued interest is wrong by a day on holidays, or if a semi-annual coupon is dropped.
- **Wrong benchmark & narrow coverage in C0.1:** 1st OFR 10y (~9.75y) hedged with ZN (~6.5y CTD) tests a mismatched tenor in a single liquid near-OTR bond. It never tests `ZT, ZF, TN, ZB, UB`, deeply off-the-run bonds, short cash legs, or futures roll boundaries.
- **Placebo SE is undefined (C0.2):** "Within two standard errors of zero" is ambiguous for overlapping cross-sectional trades (naive per-trade SE will falsely fail a clean engine), and "net is about minus the round trip" ignores roll costs inside the 10-day hold.
- **C0 never tests the signal pipeline:** Choosing random bonds never checks the NSS curve fitter, the `s` z-score, OTR exclusion, or causality.

**Minimum additions to make C0 sufficient:**
1. **Hedge beta & residual check (C0.1):** Test every hedge bucket (`ZT, ZF, ZN, TN, ZB, UB`) using the eligible bond closest to the CTD maturity (e.g., TN for 10y, ZN for 7y). Require both `corr >= 0.90` AND regression slope `0.85 <= beta <= 1.15` (checks DV01 scale!).
2. **Known-answer carry & coupon unit test:** Simulate a synthetic bond at constant yield across a coupon date and a 3-day holiday weekend. Assert zero P&L jump on the coupon date and exact daily carry = `coupon_accrual - actual/360 financing`.
3. **Daily-to-trade P&L conservation:** Assert `sum(daily MTM net_bp) == sum(trade net_bp)` to `1e-9` across rolls and window boundaries.
4. **Strict `assert_causal` test (`AGENTS.md` Rule 1):** Perturb all `buy_px`, `eod_px`, SOFR, and futures prices strictly after day `t`—and perturb `eod_px(t)` itself—and assert day `t`'s eligible universe, NSS fit, `r_t`, `s_t`, and trade entries are bit-for-bit identical.
5. **Placebo SE rule (C0.2):** Check placebo gross mean using the **daily MTM NW t-stat** (`|t| < 2.0`), not naive per-trade SE, and verify `mean(gross - net) == mean(order_costs + roll_costs)` exactly.
