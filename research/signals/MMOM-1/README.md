# MMOM-1 · Cross-tenor (maturity) momentum on a DV01-neutral basket of ZT, ZF, ZN, ZB and UB: pre-registration

Written by Claude on 2026-12-05, before any price, yield or return was read for this study. What was
looked at: the session dates and front-contract ids of ZT, ZF, ZN, ZB and UB in
`data/ref/v1/rolls_volume.parquet` (a volume-based reference table, no price; first session
2010-06-08 for all five, 66 front switches each to 2026-11-30), the ZN session table of the CARRY-1
extract (first and last bar times only, to count sessions without a bar from 14:00), the CARRY-1 and
AUC-2 extract manifests (row counts), `configs/calendars/fomc_dates.csv` and `configs/holdouts.toml`.
Changes after this point go under "Amendments" with a date and a reason; the original text stays.
H1 was changed on 2026-12-05 by the orchestrator, before any data were read, from a duration-adjusted
(yield-equivalent) ranking to Durham's raw (price) excess-return ranking: Durham's construction is
the one the cited evidence supports, and Martellini et al. find reversal in the duration-adjusted
ranking, which is now secondary 4.

Category: Momentum › Cross-tenor (maturity) momentum (book E: months). Study level **L1**
(`PROCESS.md` section 1; candidate card 36 in `QUEUE_proposal_2026-12-05b.md`), on the fast track
(section 2a): Claude and Codex study development and validation; the holdout is declared and removed
from the extract but not run. If H1 passes kill criteria 1-4 it may be raised to L2 (Grok and
Antigravity from `research/signals/pending_studies.toml`, review, round 2, one holdout run).

```
name / family / version: MMOM-1 / curve.maturity_momentum / v1
lineage:        Durham, "Momentum and the Term Structure of Interest Rates", NY Fed Staff Report 657,
                December 2013 (read): six Barclays US Treasury maturity sub-indexes (1-3, 3-5, 5-7,
                7-10, 10-20, 20-30 years), monthly total returns 1996-12..2013-07; signal = average
                monthly total return over months t-2 through t-n (n = 5..13; the latest month skipped);
                weights from a linear programme on the RAW returns. Duration-neutral long-only (weights
                0..1, index duration): 96 bp a year over the index, tracking error 150 bp, IR 0.64 at
                n = 12 (Exhibit 3); best 120 bp, IR 0.79 at n = 9; mean turnover 0.14-0.34 a month.
                Long-short with zero duration (weights -1..1): 91-207 bp a year, IR 0.42-1.01, best at
                n = 12 (207 bp, IR 1.01, turnover 0.35 a month; Exhibit 7); n = 5 "by far the least
                promising"; positive skew throughout. Peer-reviewed version: Durham, "Can Long-Only
                Investors Use Momentum to Beat the US Treasury Market?", Financial Analysts Journal
                71(5), 2015, 57-74 (abstract only: 1985-03..2013-12, IR 0.46 for an equal-weighted
                average across 20 look-back windows, long-only, index-duration-neutral).
                Counter-evidence: Martellini, Rebonato and Maeso, "Cross-Sectional and Time-Series
                Momentum in the US Sovereign Bond Market", Journal of Fixed Income 31(3), 2022
                (EDHEC-Risk working version of May 2019 read): security-level Treasuries 2-15 years,
                1973-12..2018-06; cross-sectional momentum not significant at any length without a
                duration adjustment; WITH a duration adjustment the cross-sectional REVERSAL earns
                Sharpe 0.23 / 0.29 / 0.34 (NW t 2.21 / 3.13 / 4.11) at 6 / 9 / 12-month look-back and
                holding periods (Table 8), attributed to slope mean reversion. Sihvonen, "Yield Curve
                Momentum", Review of Finance 28(3), 2024, 805-830 (December 2021 draft read, section
                8.6): Lewellen-weighted 1-month cross-sectional momentum over 1-10-year bonds,
                1971-08..2019-12, mean 0.0003% a month, annual Sharpe 0.087.
mechanism:      Durham's reading: slow-moving investors and term-premium dynamics make relative
                performance along the curve persist for months. Sihvonen's reading: momentum in
                Treasuries is mostly one level factor, which a DV01-neutral cross-section removes.
                Martellini et al.'s reading: duration-adjusted relative performance is a slope
                position, and the slope mean-reverts (secondary 4). The study decides which sign, if
                any, the futures curve shows after 2010.
question:       Does a monthly DV01-neutral basket of ZT, ZF, ZN, ZB and UB that is long the tenors whose
                raw (price) excess returns over months t-12..t-2 beat the cross-section (Durham's
                ranking), and short those that lagged, earn money after the desk's cost, beyond a
                static curve tilt and not as a level bet in disguise?
target:         H1 (decides). Monthly P&L in yield bp per unit (weights times USD 3k DV01; gross weight
                2), and USD.
inputs+latency: ZT, ZF, ZN, ZB, UB 1-minute bars (15:00 New York C1 marks); positions set at the C1
                mark of the decision session from marks up to that session. Benchmarks also use the
                Fed GSW curve (a row is usable from its available_at) and EFFR (usable from the next
                New York business day); secondary 5 uses configs/calendars/fomc_dates.csv.
universe/time:  monthly decisions 2011-06 .. 2026-10 (the first needs 252 sessions of history).
landing shape:  book E, one decision a month, always in the market, five legs.
kill criteria:  section 7, fixed now.
```

## 1. Definitions

All times America/New_York. Data from the study extract (`ustalpha.studies.mmom1`).

1. **Session grid G.** The CME sessions (`session_date`) on which the ZN contract that is front on
   that session (`is_front`) has a C1 mark. **C1 mark** of contract c on session s (`PROCESS.md`
   section 2b): the close of c's 1-minute bar starting 14:59 New York on s; fallback, the close of
   c's last bar starting 14:00-14:58 on s; otherwise no mark. G[i−k] is the k-th grid session before
   G[i]. Sessions without a ZN mark (holiday half-days, early closes, vendor gaps) are not in G.
2. **Fixed durations** (CRV-1, AUC-1, AUC-2): D = ZT 1.9, ZF 4.1, ZN 6.3, ZB 13.5, UB 18.5. TN is
   excluded (listed 2016-01, too late for development).
3. **Contract per window and rolls.** Each root's position is in its front contract. Root k rolls
   at its **roll mark** R: the C1 mark of the last grid session before the session on which k's
   front switches at which both the old and the new contract have a C1 mark (normally the session
   before the switch: the old contract has no bars on the switch day, `PROCESS.md` section 2b).
   Every return window is one step between two marks of one contract: steps ending at or before R
   use the old contract, later steps the new one. This is AUC-2's definition 6 applied to each
   one-step window (the step into the switch session is measured in the contract that is front at its
   exit); a return never spans two contracts. Holds are monthly and therefore contain rolls; the
   contract that is front at the monthly exit is NOT held from the monthly entry (a deferred contract
   in mid-month is thin).
4. **Chained yield-equivalent index.** For root k, X_k = 0 at k's first C1 mark in the extract; at
   each later grid session G[j] where k has a C1 mark in contract c,
   X_k(G[j]) = X_k(G[j′]) + 10⁴ × (P_c(G[j]) − P_c(G[j′])) / P_c(G[j′]) / D_k, where G[j′] is k's
   previous marked grid session in the same contract c (for the first step after a roll, the roll
   session R in the new contract). If k has no C1 mark at G[j], X_k(G[j]) = X_k at its last marked
   grid session (carried; the next marked step spans the gap inside one contract; convention C1:
   a missing mark never drops a month or makes a signal undefined). X is in yield bp and rises when
   the price rises (yield falls). It is a yield-equivalent **return**, not a yield change: it
   includes each contract's carry and roll-down per unit DV01 (HLW-1 found the ZT-implied chained
   change drifts about −4.4 bp per six months against the GSW 2-year). D_k × an increment of X_k is
   the step's price return in price bps; X is the P&L unit and, scaled by D_k, the H1 signal.
5. **Decision sessions.** The 10th grid session of each calendar month (away from month-end, which is
   EOM-1's; the clock of HLW-1), provided its grid index i ≥ 252. Root k is in the decision's
   cross-section if its first C1 mark is at or before G[i−252]; all five roots, UB included (listed
   2010-01, rows from the extract's first session), qualify from the first decision. With fewer than
   three eligible roots the decision is flat (not expected).
6. **H1 signal (Durham's raw-return ranking).** R_k = D_k × (X_k(G[i−21]) − X_k(G[i−252])): the
   sum of root k's one-step price returns, in price bps (not compounded), over about months
   t−12..t−2, skipping the latest month (Durham's 2-12 window, n = 12). A futures return needs no
   cash, so R_k is an excess return, as Durham's ranking uses (his are index total returns, which
   include carry; so do these). Relative score s_k = R_k − mean_j R_j over the eligible roots.
   Because a parallel move gives the longest contract the largest price return, H1 tends to be long
   the long end (in DV01) after rallies and short it after sell-offs: a level-conditioned slope
   position, as Durham's duration-constrained linear programme is. Durham's weights are the
   programme's corner solutions; H1's are linear in s (definition 7).
7. **H1 weights.** w_k = 2 × s_k / Σ_j |s_j| (flat if Σ_j |s_j| = 0). Then Σ_k w_k = 0 (DV01-neutral
   under the fixed durations), Σ_k |w_k| = 2 and |w_k| ≤ 1. Position in root k = w_k × USD 3k DV01,
   long when w_k > 0 (long the tenors that outperformed). Number of contracts is not modelled.
8. **Hold and P&L.** From the C1 mark of decision session G[i] to that of the next decision G[i′]:
   gross g = Σ_k w_k × (X_k(G[i′]) − X_k(G[i])) in yield bp per unit; USD per month = 3,000 × g.
9. **Costs (decision, `desk-v1`).** c_k = the desk's cost per order of root k at USD 3k DV01 (bp of
   yield). Orders are counted from turnover, each at most USD 3k DV01:
   - at a decision, per root: |w_new − w_old| if the sign is unchanged, |w_old| + |w_new| if it
     flips (close and open); w_old = 0 at the first decision;
   - at a roll mark R inside a hold: 2 |w_k| (close the old contract, open the new); if R falls on a
     decision session: |w_old| + |w_new| in place of the decision's count;
   - cost of a hold = Σ orders_k × c_k over the decision that starts it and the rolls inside it;
     net n = g − cost. The book runs continuously across the development/validation boundary.
   **Stress (`tick-v1`):** each order of u units in root k costs
   u × ½ × (10⁴ × tick / P + 10⁴ × 2.50 / (M_k × P)) / D_k bp, with P the contract's mark at the
   order, tick looked up by instrument id, symbol and date (`instruments`), and M_k the USD value of
   one point (ZT 2,000; ZF, ZN, ZB, UB 1,000): one tick plus USD 2.50 per contract per round trip.
10. **Windows** are assigned by the hold's **exit** session (section 2).

## 2. Windows (`configs/holdouts.toml`, `[mmom1]`; holds by exit session)

| window | exit sessions | holds | use |
|---|---|---|---|
| development | 2010-06-07 .. 2018-12-31 | **90** (decisions 2011-06-14 .. 2018-11; 42 exit in 2011-2014, 48 in 2015-2018) | design and the decision |
| validation | 2019-01-01 .. 2022-12-31 | **48** (decisions 2018-12 .. 2022-11) | veto only |
| holdout | 2023-01-01 .. 2026-11-20 | **47** (decisions 2022-12-14 .. 2026-10) | L1: declared, not run |

Counts are from the ZN session dates of the roll table (with or without the 93 pre-2023 sessions that
have no ZN bar from 14:00 the counts are the same); the studies' grid may move a first or last
decision by a session. The hold decided on 2022-12-14 uses only pre-2023 marks for its signal but
exits in January 2023, so it is the holdout's first hold and is not computed by the studies.

Data: `data/studies/mmom1` (reader `ustalpha.studies.mmom1`, built by
`scripts/study_extract_mmom1.py`): the CARRY-1 extract (ZT, ZF, ZN, ZB 1-minute bars, all hours,
sessions before 2023; GSW rows available before 2023-01-01 00:00 UTC; EFFR before 2023) plus UB bars
on the same construction, rolls for the five roots, the FOMC calendar rows dated before 2023-01-01,
and the desk's cost per order at USD 3k DV01 for each root (not the table).

**Why these dates.** The extract must cut at 2023-01-01 (it copies the frozen CARRY-1 extract), and
no curve-study holdout has ever been run: CRV-1, CARRY-1, HLW-1, FLY-1, TSM-1, SUP-1, POL-1, CYCLE-1
and INV-1 all declared 2023-01-01..2026-11-20 (or a sub-window) and were rejected in development or
are L1. So no curve, slope, fly or cross-tenor statistic of 2023-2026 exists in this project, and the
holdout is clean for the family `curve.maturity_momentum`.

**Prior exposure, stated in full.**

- **Holdout window (2023-01..2026-11), raw prices read for other questions:**
  - SEAS-1's holdout run (2026-12-01): ZN, UB and TN daily 15:00 marks and intraday prices
    (08:50, 11:00-11:30, 14:30-15:00) on every session 2023-01-01..2026-11-20;
  - EOM-1's holdout: ZN and ZF 15:00 marks on the last three sessions of each month 2022-07..2026-10;
  - FOMC-1's holdout: ZN 15:00 marks from T−2 to T+1 for 31 meetings 2023-02..2026-10, and the
    20 one-day ZT returns before each entry (its reported refinement);
  - OFI-1's holdout: tick-rule flow of all five roots and ZF 10-minute returns, US hours
    2023-01..2025-07;
  - SEAS-2c's holdout: UB and ZB 18:00-00:00 every session 2023-01..2026-11-20;
  - AUC-1b's holdout: UB 10:00-13:55 on every 5- to 30-year auction day 2024-08..2026-11;
  - COMBO-1 replayed those components' holdout trades.
  None of them computed a relative-tenor, curve or slope statistic. No holdout run read a ZB 15:00
  mark of 2023-2026. The 2022-2023 inversion and the 2024 re-steepening are public knowledge.
- **Development and validation (2010-2022), results Claude has seen that bear on this question:**
  - HLW-1 (same 10th-session clock, ZT-ZN): the static 2s10s flattener earned about +2.3 to +2.6 bp a
    month in development (t about 1.7-1.8) and +1.8 to +2.8 in validation; a past-2-year-change sign
    rule lost (development t −0.43 / −0.22). So the long end outperformed the front end per unit DV01
    over 2010-2022 on average, and a static long-end tilt is known to have paid.
  - CARRY-1 (weekly ZT-ZN carry sign): mostly a steepener; lost in the 2022 flattening.
  - FLY-1 (weekly 2-5-10 fly): its 12-week fly-momentum diagnostic was flat (correlation −0.03
    development, +0.04 validation; gross rule t 0.28 / −0.69).
  - TSM-1 (ZT and ZF 21-session time-series momentum): lost before cost in development (t −1.60 /
    −1.32), which bears on secondary 1.
  - XMOM-1 (equity-conditioned ZF): the 12-month ZF trend beat the paper's rule.
  - SUP-1, POL-1 (ZT-ZN month-end signs): no edge over the static curve position.
  - FOMC-1 round 2: Claude's equal-DV01 ZF/ZN/ZB/UB basket around meetings (outright, not relative).
  - Many other studies (EOM-1, AUC-1, AUC-2 running, OPS-1, SEAS-1, SEAS-2, OFI-1, ONI-1, CRV-1's
    intraday 2s10s and fly reversion) read single-contract or spread prices of these roots.
  No study computed the relative past performance of three or more tenors, or any cross-sectional
  curve-momentum statistic, in any window.
- **Consequence.** The known positive static flattener in development is exactly what benchmark (b)
  and kill criterion 2 guard against: a rule that is mostly long the long end would look good for
  that reason alone.

## 3. Statistics

Per window (development and validation separately, never pooled): holds, mean gross, mean cost and
mean net per month (bp and USD at the unit), median, standard deviation, hit rate, skewness (Durham
reports positive skew), NW t of the monthly series (lag max(floor(4(T/100)^(2/9)), 2)), annualised
Sharpe (× √12), best and worst month and the mean without each, leave-one-year-out t range, by year,
the `tick-v1` stress, mean turnover Σ_k |Δw_k| and orders per month; development also split into
holds exiting 2011-2014 and 2015-2018 (reported, not a gate). USD per day = USD per month / 21.

**Benchmarks (b) and (c) enter the kill criteria; (a), (d) and (e) are reported.**

- (a) **Zero.**
- (b) **Static basket.** w̄ = the mean of H1's weight vectors over the development decisions, held
  constant from the first development decision through validation (rolls as in definition 9, opening
  orders once). This separates timing from a fixed curve tilt. It is **in-sample**: w̄ uses the
  development decisions it is compared with (a benchmark, not a rule). Report its net and **H1 − (b)** per month with NW t.
- (c) **Equal-weight level control.** L = the equal-weight long basket, 2/N units long in each
  eligible root (gross 2, the level factor). Regress H1's monthly net on L's monthly gross return:
  report the intercept (alpha) and its NW t, the beta and R². Also the same regression on the ZN
  return alone (the card's control). H1 must not be a level bet in disguise; fixed durations make
  a DV01-neutral basket carry some level beta when real durations drift.
- (d) **Carry basket.** The H1 construction with s_k = carry_k − mean_j carry_j, carry_k from
  CARRY-1 definition 1 (GSW zero yields of the latest row usable at the decision, latest usable EFFR
  as funding, one-month horizon) at maturity proxies ZT 1.9, ZF 4.2, ZN 7.0, ZB 17.0, UB 25.0 years.
  Report its net, its correlation with H1, and H1's alpha in a regression on it (H1's signal is a
  return including carry, so part of it may be carry).
- (e) **Prior rejected curve rules on the same months.** Monthly net of: HLW-1 H1 (ZT-ZN flattener
  if the 126-session ZT-implied 2-year change ending at the decision is positive, else steepener);
  CARRY-1's carry sign (definition 3 of CARRY-1) sampled at MMOM-1's decision sessions; TSM-1's ZT
  sign (21-session sum) held a month; the static ZT-ZN flattener; the static 2-5-10 belly fly (long
  ZF, short ZT and ZN half a unit each; FLY-1's benchmark; FLY-1's own value z-score needs 104 weekly
  decisions and is not rebuilt). Report the correlation matrix with H1 and H1's alpha against the
  static flattener.

**Diagnostics (reported, not tests):**

1. Weights: mean w_k by root, share of months each root is long, months with UB as the largest
   |w|, turnover and roll orders per month.
2. Curve decomposition: H1's monthly gross regressed on the 2s10s return (X_ZN − X_ZT increments)
   and the 10s30s return (X_UB − X_ZN) over the hold: betas, R² (is H1 a slope position?); and
   the correlation of the weight on UB and ZB with the lookback's ZN return (how much of H1 is a
   level-conditioned slope bet).
3. The reversal reading (Martellini et al.), for H1 and for secondary 4: the signs are fixed; the
   one-sided p-value in the reversal direction is reported beside the momentum one. A significant
   negative result is evidence for reversal, not a rule (section 7).
4. Concentration: the five worst and best months with dates; by policy phase through the by-year
   table (zero lower bound 2011-2015, hikes 2016-2018, cuts 2019-2020, zero lower bound 2020-2021,
   hikes 2022).
5. Signal persistence: Spearman correlation of s across consecutive decisions.
6. Mark quality per root: share of C1 marks from the fallback, grid sessions without a mark, roll
   marks not on the session before the switch (UB marks in 2010-2011 come from a young contract).

## 4. Power, written down now

A DV01-neutral basket of gross weight 2 moves about 8 bp a month (standard deviation; own estimate,
like a 2s10s spread, not measured). With 90 development months the standard error is about 0.84 bp,
so NW t ≥ 1.5 needs a mean of about **1.27 bp a month** (1.5 × 8 / √90), an annual Sharpe of about
**0.55**. Validation (48 months) has a standard error near 1.15 bp; the holdout (47) near 1.17 bp.

The literature at this noise (own arithmetic; Sharpe s gives an expected development t ≈ s × √7.5):

| source | annual IR or Sharpe | implied mean, bp a month | expected development t |
|---|---|---|---|
| Durham SR 657, long-short, n = 5..13 | 0.42 .. 1.01 | +0.97 .. +2.33 | 1.15 .. 2.77 |
| Durham FAJ 2015, long-only, average of 20 windows | 0.46 | +1.06 | 1.26 |
| Sihvonen, 1-month cross-section | 0.087 | +0.20 | 0.24 |
| Martellini et al., duration-adjusted, 12 months (secondary 4) | −0.34 (reversal) | −0.79 | −0.93 |

Durham's reported "IR t-statistics" equal the annual IR times the square root of the number of
MONTHS (0.64 × √187 = 8.75 against 8.77 printed), which overstates them by √12; on annual units the
2-12 long-only IR of 0.64 is t ≈ 2.5 and the 12-month long-short IR of 1.01 is t ≈ 4.0 (own
arithmetic). H1 ranks raw returns as Durham does (with linear DV01-neutral weights in place of his
linear programme). Martellini et al. find raw-return cross-sectional momentum insignificant at every
length and reversal once returns are duration-adjusted, the construction of secondary 4. The test
detects Durham's effect only in the upper half of his range and cannot detect Sihvonen's; hence
**L1**.

Cost: about 0.05 bp per USD 3k order (the rounded public figure). Own guess Σ|Δw| of 0.5-1 a month
(Durham's long-short turnover is 0.35 a month at n = 12) plus quarterly rolls of 2 × Σ|w| = 4 order
units: about 0.1 bp a month in all, under a tenth of the minimum detectable mean.

## 5. Secondary family (judged in development; validation reported; every variant counted; Holm, one-sided)

Every variant keeps H1's construction except the one thing named.

1. **1-month lookback** (Gemini's R6, Sihvonen's horizon): R_k = D_k × (X_k(G[i]) − X_k(G[i−21])).
2. **6-1 lookback**: R_k = D_k × (X_k(G[i−21]) − X_k(G[i−126])).
3. **Without UB**: H1 on ZT, ZF, ZN, ZB only (removes the young UB contract of 2010-2012 and the
   longest leg).
4. **Duration-adjusted ranking** (H1 as first drafted): s from the yield-equivalent return
   m_k = X_k(G[i−21]) − X_k(G[i−252]) (R_k / D_k), weights as definition 7. This is Martellini,
   Rebonato and Maeso's duration adjustment (JFI 2022), under which they find cross-sectional
   REVERSAL (Sharpe 0.34 at 12 months), so a negative result is expected here; the test is still
   one-sided for momentum and kill criterion 7's reading applies.
5. **FOMC sessions removed from the signal**: steps ending on a session dated with a row of
   `fomc_dates()` with `kind` "statement" or "unscheduled_statement" contribute zero to R (P&L
   unchanged). Tests whether the effect is post-FOMC drift (Sihvonen's reading; PFD-1).
6. **Top minus bottom**: long 1 unit of the root with the highest s, short 1 unit of the root with
   the lowest (ordinal construction, as in most momentum studies).

6 tests. Reported, not counted: the stress, by year, the benchmarks, the diagnostics.

## 6. Expectations written down now

Since 2010 the curve's moves have been dominated by policy: the front end pinned at the zero lower
bound (2011-2015 and 2020-2021), when ZT's yield-equivalent return is nearly all carry and the
cross-section is decided by the long end; flattening hikes in 2016-2018 and 2022; steepening cuts in
2019-2020. A 12-1 momentum rule follows those trends and loses at the turns (2019, the 2020 spike,
2022). H1 ranks raw returns, as Durham does, so after the long rallies of 2010-2012, 2014-2016 and
2019-2020 it is long the long end in DV01 (a flattener), and after the 2013, 2018 and 2022 sell-offs
short it: in 2022 that steepener lost while the curve flattened and inverted, unless the 12-1 window
had already turned. Martellini et al.'s raw-return finding (no momentum at any length) and their
duration-adjusted reversal (secondary 4) point against a positive result. The static long-end tilt
that paid in 2010-2022 will flatter any rule that is mostly long ZB and UB. My prior: development net near zero, positive in 2016-2018, with t well below 1.5,
and no gain over the static basket; the most likely outcome is reject at kill criterion 1 or 2. A
pass would be the first calendar-free curve sleeve in the library; a fail closes curve momentum
(after TSM-1's time-series and FLY-1's fly momentum) at the monthly horizon.

## 7. Kill criteria (fixed now)

1. **Development:** mean net per month ≤ 0, or NW t of the monthly series < 1.5 → reject.
2. **Development benchmark:** H1 − (b) mean ≤ 0 → reject (a fixed curve tilt, not momentum).
3. **Development level control:** the intercept of H1's net on (c) ≤ 0 → reject (a level bet).
4. **Validation:** mean net per month ≤ 0 → reject.
5. **Stress:** if 1-4 pass but the development mean net under `tick-v1` ≤ 0, the verdict is at most
   `watch`.
6. **Level.** This is an L1 study: after 1-5 the verdict line states the power; the holdout is not
   run. If 1-4 pass, Claude may raise it to L2; then, after four studies and round 2, the holdout runs
   once: H1 mean net ≤ 0 → reject; otherwise `validated` if NW t ≥ 1.0, else `watch` (H1 − (b)
   reported beside it).
7. **Reversal.** If the development NW t ≤ −1.5, H1 is rejected and the result is recorded as
   support for the reversal reading; the same reading applies to secondary 4 (Martellini et al.'s
   duration-adjusted construction). A reversal rule is a new registration; its only unseen data
   would be this holdout (2023-2026) and later forward months.

## 8. Process

`research/signals/PROCESS.md` (fast track, section 2a; conventions, section 2b): this file, `[mmom1]`
and a `pending_studies.toml` entry before any study; the extract built once by
`scripts/study_extract_mmom1.py`; Claude and Codex study it alone from
`research/briefs/signal_mmom1_study.md`; review; at L1 no holdout; if raised to L2, Grok and
Antigravity from the same brief, round 2 (at most ten variants each, chosen on development only),
holdout plan and script committed before the one run; FINAL, `decision.json`, trials, registry, page.

## 9. Sources checked (2026-12-05)

- Durham, NY Fed Staff Report 657 (December 2013), full text read (Exhibits 3 and 7, sections 3-5):
  https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr657.pdf . RePEc lists no
  journal version of the staff report itself: https://ideas.repec.org/p/fip/fednsr/657.html .
  Liberty Street Economics summary (2014-05), read:
  https://libertystreeteconomics.newyorkfed.org/2014/05/can-investors-use-momentum-to-beat-the-us-treasury-market .
- Durham, Financial Analysts Journal 71(5), 2015, 57-74, record and abstract read:
  https://ideas.repec.org/a/taf/ufajxx/v71y2015i5p57-74.html and
  https://rpc.cfainstitute.org/research/financial-analysts-journal/2015/can-long-only-investors-use-momentum-to-beat-the-us-treasury-market .
  **Not read:** the full text (members only; https://www.tandfonline.com/doi/abs/10.2469/faj.v71.n5.3
  and https://papers.ssrn.com/abstract=3402633 returned HTTP 403). A search summary's "up to 57 bp,
  IR 0.66" for this version is **unverified** and not used.
- Martellini, Rebonato and Maeso, Journal of Fixed Income 31(3), 2022, record:
  https://climateinstitute.edhec.edu/publications/cross-sectional-and-time-series-momentum-us-sovereign-bond-market
  (DOI https://doi.org/10.3905/jfi.2021.1.127, not opened). Numbers from the EDHEC-Risk working
  version (May 2019), read:
  https://www.edhec.edu/sites/default/files/ckeditor-inlines/Factor-Investing-in-Fixed-Income-Cross-Sectional-and-Times-Series-Momentum-in-Sovereign-Bond-Markets.pdf .
  The journal version may differ.
- Sihvonen, Review of Finance 28(3), 2024, 805-830, record verified:
  https://econpapers.repec.org/RePEc:oup:revfin:v:28:y:2024:i:3:p:805-830 . Section 8.6 read in the
  2021-12-22 draft: https://www.aeaweb.org/conference/2022/preliminary/paper/zGaBAAG8 . The
  published section was not read (paywalled). Sihvonen's footnote 2 describes Durham (2013) as the
  duration-neutral cross-sectional study, and Asness, Moskowitz and Pedersen (2013) as cross-country
  bond momentum with "positive yet fairly small returns" (cross-country, not this question).
- Brooks and Moskowitz, "Yield Curve Premia", working paper, July 2017 (not peer-reviewed), read:
  https://conference.nber.org/conf_papers/f96333/f96333.pdf . Their slope momentum is duration-
  adjusted 12-1 momentum ACROSS countries (Table IX Panel B, Sharpe 0.26), not across tenors of one
  curve; context only.
- No other peer-reviewed study of cross-tenor momentum within one Treasury curve was found (web
  searches 2026-12-05 for cross-sectional maturity momentum in government bonds).

## Amendments
