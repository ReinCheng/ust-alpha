# LIQ-1 · Liquidity-provision state: sizing the ONI-1 and OFI-1b fades by the lagged VIX: pre-registration

Written by Claude on 2026-12-05, before any return, price or trade P&L was read for this study. What
was looked at:

- the pre-registrations, reviews, decisions and holdout records of ONI-1 and OFI-1 (`README.md`,
  `review_r1.md`, `decision.json`, OFI-1 `FINAL.md`, `HOLDOUT.md`, `holdout_ofi1.json`), Claude's
  ONI-1 round-1 `REPORT.md` (aggregate tables, by year), the COMBO-1 panel report lines on OFI-1b, and
  the Fable review of OFI-1 (`research/audit/fable_review_2026-12-05/OFI-1.md`, in the `fable-review`
  worktree, not yet in main). Every number they publish is listed under "Prior exposure" (section 2);
- `configs/holdouts.toml` and the manifests (row counts) of the `oni1` and `ofi1` extracts;
- the VIX file (`data/macro/vix.csv`, FRED `VIXCLS`) and the ZN session dates of
  `data/ref/v1/rolls_volume.parquet` (a volume-based reference table, no price), read **after**
  definitions 2-4 below and the state cut-offs were written, only to count sessions by state and the
  spread of the weight per window (section 2). No futures price, flow or trade P&L was read.

Changes after this point go under "Amendments" with a date and a reason; the original text stays.

Category: Order flow and microstructure › Liquidity-provision state (a sizing conditioner; book B
overnight and book A minutes). Study level **L1** (`PROCESS.md` section 1; candidate card 43 in
`QUEUE_proposal_2026-12-05c.md`), on the fast track (section 2a): Claude and Codex first. **It is
registered before ONI-1's holdout is run, and its H1 holdout reading happens only inside that one
ONI-1 run** (section 2).

```
name / family / version: LIQ-1 / order_flow.liquidity_provision_state / v1
                (a conditioner on order_flow.overnight_inventory_reversal (ONI-1) and
                microstructure.trade_flow_imbalance (OFI-1b); the base rules are theirs, unchanged)
lineage:        Nagel, "Evaporating Liquidity", RFS 25(7), 2012: short-term reversal returns proxy the
                return to liquidity provision; they are highly predictable with the lagged VIX, and so
                are conditional Sharpe ratios. Boyarchenko, Larsen and Whelan, "The Overnight Drift",
                RFS 36(9), 2023 (ONI-1's source): the overnight reversal after end-of-day order
                imbalance in equity index futures is amplified by the 16:15 VIX close. Duffie et al.,
                NY Fed SR 1070 (2023): Treasury illiquidity tracks yield volatility, and dealer
                balance-sheet utilization adds only at extremes. Section "Literature" gives numbers.
mechanism:      ONI-1 and OFI-1b fade one-sided flow: they are paid for supplying immediacy. When
                intermediaries' risk-bearing capacity falls (high VIX relative to its recent level),
                the price concession per unit of absorbed flow should rise, and by more than the
                risk, so trading larger then should raise risk-adjusted P&L.
question:       Does scaling each ONI-1 trade by w = clip(VIX / its trailing 252-day median, 0.5, 2),
                with the VIX dated before the signal day, earn more per unit of DV01 traded than the
                equal-size rule, and a higher Sharpe, after the desk's cost, out of the sample in
                which the base rule was chosen?
target:         H1 (decides). The timing value Delta: the scaled rule (rescaled to the equal-size
                rule's average size) minus the equal-size rule, net bp per session, and the Sharpe of
                the scaled rule against the equal-size rule's.
inputs+latency: the FRED VIXCLS close dated strictly before the decision's New York date (known at
                least 26 hours before an ONI-1 entry and before every OFI-1b decision); ONI-1's
                inputs, entry and exit unchanged; OFI-1b's unchanged.
universe/time:  ONI-1 signal sessions 2010-06-07 .. 2026-11-20 (trades from 2011-06); forward from
                2026-12-01. OFI-1b (H2) 2010-06-07 .. 2025-07-31 (reported), forward from 2027-01.
landing shape:  a sizing rule for two existing sleeves, not a new sleeve: average size unchanged in
                expectation, orders from USD 1.5k to 6k DV01 per order (w in [0.5, 2] x 3k).
kill criteria:  section 7, fixed now.
```

## 1. Definitions

All times America/New_York. Data from the study extract (`ustalpha.studies.liq1`; its top level is
the ONI-1 extract unchanged, `ofi1/` is OFI-1's extract cut to sessions before 2023).

1. **Base rules, unchanged.**
   - **ONI-1 H1** exactly as `research/signals/ONI-1/README.md` sections 1-2 define it: the strip's
     DV01-weighted tick-rule imbalance over 13:00-15:59 of session t, z against its expanding sd (at
     least 250 sessions), and if |z| ≥ 1.28 a position of −sign(z) units of ZN from the first bar at
     or after 18:30 of the evening that begins session t+1 to the 02:59 bar close, with its
     fallbacks, durations and calendar. One unit = USD 3k DV01. n_i is trade i's unit net P&L
     (`desk-v1`, two orders at 3k) in yield bp; g_i its gross; s_i its `tick-v1` stress net.
   - **OFI-1b** exactly as `research/signals/OFI-1/HOLDOUT.md` and `claude/round2.py` variant `v01`
     define it (ZF 10-minute fade of the five-root normalized tick-rule score at |score| ≥ 3,
     08:35-14:55, FOMC block, one position at a time; one unit = USD 3k DV01, two orders).
   - **Reproduction gate (before any VIX is joined).** A study first reproduces the unscaled
     numbers on the LIQ-1 extract: ONI-1 H1 development 387 trades, +0.164 bp net per trade, daily
     NW t 2.18; validation 173 trades, +0.209 bp, t 1.78; OFI-1b development 1,438 trades, daily
     net +0.0556 bp, t 4.01; validation 588 trades, +0.0128 bp, t 0.54. A study that misses by more
     than one trade or 0.002 bp stops and reports the difference.
2. **Decision date d.** ONI-1: the date of signal session t (the signal completes at 16:00 on d;
   the trade starts at 18:30 on d). OFI-1b: the trading day of the decision.
3. **VIX state.** V(d) = the last `vix()` close dated strictly before d (rows exist only for days with a
   value; a holiday uses the previous close). M(d) = the median of the 252 last closes dated strictly
   before d (V(d) is the most recent of them). k(d) = V(d) / M(d). All dates are New York calendar
   dates; FRED's VIXCLS value dated d is the CBOE close of d, published after 16:00.
4. **Weight.** **w(d) = clip(k(d), 0.5, 2.0).** No fitted parameter, no normalisation inside the rule
   (the average is handled in the statistic, definition 6). States for tables: **low** k ≤ 0.90,
   **mid** 0.90 < k ≤ 1.10, **high** k > 1.10.
5. **Scaled trade.** Trade i on decision date d_i takes w_i = w(d_i) units: gross w_i g_i, cost w_i
   times the unit cost (a position of w units pays w orders at the 3k per-order cost: the ONI-1 S6
   convention, `PROCESS.md` section 3 keeps verdicts at the 3k per-order cost; the cost at the actual
   order size is a use question, reported in the desk view, never a gate), so net w_i n_i and stress
   w_i s_i.
6. **Daily series** (per window, indexed as ONI-1 indexes them: by signal session, zero on sessions
   without a trade; OFI-1b by trading day, the sum of the day's trades):
   - U_s = Σ n_i (equal size), S_s = Σ w_i n_i (scaled);
   - w̄ = the mean of w_i over the window's trades (a constant of the window: a scale for the test,
     not part of the rule);
   - **Delta_s = S_s / w̄ − U_s = Σ (w_i / w̄ − 1) n_i**: the scaled rule at the equal-size rule's
     average size, minus the equal-size rule. Its mean equals Cov(w, n) / w̄ per trade: it is positive
     exactly when trades taken at higher w earn more per unit.
7. **Sharpe.** Annualised (√252) mean / sd of S and of U on the daily series; ΔSR = SR(S) − SR(U),
   with a stationary block bootstrap 90% interval (mean block 20 sessions, 2,000 draws, seed 20261205;
   resample sessions jointly for S and U).

## 2. Windows (`configs/holdouts.toml`, `[liq1]`; by decision date d)

| window | dates | use |
|---|---|---|
| development | 2010-06-07 .. 2018-12-31 (ONI-1 trades from 2011-06) | decides H1; the base rule was chosen here |
| validation | 2019-01-01 .. 2022-12-31 | veto only |
| holdout (H1) | 2023-01-01 .. 2026-11-20 = ONI-1's holdout | read once, **inside ONI-1's single holdout run** |
| reused holdout (H2) | 2023-01-01 .. 2025-07-31 = OFI-1b's spent holdout | reported once, never decides |
| forward | 2026-12-01 .. 2027-11-30 | new data only; the one fully clean confirmation |

**What the VIX file gives** (counted after definitions 3-4 and the cut-offs were fixed; sessions =
ZN session dates of the roll table, weekdays; the development and validation counts equal ONI-1's
1,944 scored and 1,033 + 1 sessions):

| window | sessions | low / mid / high | k > 1 | k > 2 (clipped) | mean w | sd w | sessions with V ≥ 30 | high-state sessions by year |
|---|---|---|---|---|---|---|---|---|
| development 2011-06-07 .. 2018 | 1,944 | 650 / 703 / 591 | 875 | 41 | 1.075 | 0.306 | 86 | 2011 112, 2012 13, 2013 33, 2014 65, 2015 111, 2016 67, 2017 15, 2018 175 |
| development from 2010-06-07 (H2) | 2,202 | 776 / 803 / 623 | 946 | 41 | 1.058 | 0.296 | 95 | 2010 28, then as above |
| validation 2019-2022 | 1,034 | 358 / 277 / 399 | 533 | 62 | 1.112 | 0.350 | 136 | 2019 59, 2020 157, 2021 23, 2022 160 |
| holdout 2023 .. 2026-11-20 | 1,006 | 352 / 392 / 262 | 413 | 11 | 1.015 | 0.251 | 15 | 2023 7, 2024 93, 2025 95, 2026 67 |

No session has k < 0.5. The same-day close (secondary 1) correlates 0.94 (development), 0.97
(validation) and 0.92 (holdout) with H1's k. ONI-1 trades on about 20% of sessions, so development
has about 130 / 140 / 120 trades by state (estimate; the studies count them).

**Data.** `data/studies/liq1` (reader `ustalpha.studies.liq1`, built once by
`scripts/study_extract_liq1.py`; nothing dated 2023 or later): the ONI-1 extract unchanged (ZT, ZF,
ZN, ZB 1-minute bars all hours; tick-rule flow ZT-UB 07:00-16:00; sessions, rolls, instruments,
quality), VIX closes 1990-2022, the FOMC calendars before 2023, `ofi1/` (OFI-1's bars and tick-rule
flow for ZT-UB, 07:00-16:00, sessions before 2023; its true-flow table and 2025-12..2026-11
calibration rows dropped), and the desk's cost per order at USD 3k DV01 for each root (not the table).

**Prior exposure, stated in full.** Family `order_flow.liquidity_provision_state`; footprint: the
trades of ONI-1 and OFI-1b, sized by a lagged equity-volatility state.

- **ONI-1, what has been read.** Development and validation were read by Claude
  (`claude-r1-20261204`) and Codex in round 1 (`research/signals/ONI-1/{claude,codex}/`): H1 per
  window, by year, long and short, best and worst trades with dates (development +4.13 on
  2018-11-01, −6.95 on 2014-08-07; validation +6.24 on 2021-01-05, −5.61 on 2020-04-06), the stress,
  S1-S6, the benchmarks and diagnostics; daily tables with dates sit in their `results.json` (I did
  not open them). The **holdout 2023-01-01 .. 2026-11-20 has not been run** and no 2023-2026 ONI-1
  trade or flow statistic was computed by anyone. Grok and Antigravity owe blind ONI-1 studies of the
  same development and validation windows (`pending_studies.toml`); I have read none of their output.
- **ONI-1 by year, which I know.** Net per trade 2011 −0.24, 2012 +0.18, 2013 −0.09, 2014 +0.03,
  2015 +0.25, 2016 +0.37, 2017 +0.14, 2018 +0.40; 2019 +0.16, 2020 −0.13, 2021 +0.32, 2022 +0.98.
  The public VIX history is also known to me, so a year-level map is partly foreseeable: of the
  stressed years, 2011 and 2020 were ONI-1's negative years, 2015, 2018 and 2022 positive ones.
  Weight k is relative to the trailing year, which weakens a year-level map, and **no ONI-1 trade
  was ever split by VIX or any volatility state.** The exposure is real but limited: it could not
  have selected the rule, which is fixed from the literature, and its sign is mixed.
- **OFI-1b, what has been read.** Development and validation by four round-1 studies, round 2
  (about 80 declared variants; v01 picked on development) and a blind replication; the OFI-1L
  holdout 2023-01-01 .. 2025-07-31 was **spent** on 2026-12-02 (`holdout_ofi1.json`: +0.031 bp a day,
  t 0.84; 2023 +0.001, 2024 +0.076, 2025 +0.006; largest day 2024-08-02, 42% of the total); the
  2025-08 .. 2025-11 buffer and the 2025-12 .. 2026-11-27 calibration year were read by quick tests
  and OFI-1F. The Fable review found that **2010-2011 carries about half of development net**
  (+0.159 bp a day against +0.032 in 2012-2018), and it named "fade only in stress (Nagel)" as a
  version that "cannot be registered without peeking". Given the VIX history (2010-2011 and August
  2024 were stress episodes), **H2 is exposed in its own direction in every window before the
  forward window**: it is reported, never decides (section 7).
- **Volatility conditioners read before.** OFI-1's pre-registered family conditioned H1
  (continuation) on trailing 20-day realised ZN volatility; Codex's round-1 exploratory grid read
  "high_vol" cells of 5-minute continuation and large-move reversal (development only; not OFI-1b
  and not ONI-1). POL-1 read monthly VIX levels before 2023 for a curve rule. None sized a fade.
- **Consequence.** Development and validation are read for the base rules but not for the
  conditioning: the new test is whether the scaling adds value in them (Delta and ΔSR). The ONI-1
  holdout is unspent and becomes LIQ-1's holdout too, read once in the same run. OFI-1b's
  confirmation can only be forward.

**Holdout claim, fixed now.** ONI-1's one holdout run (Claude, after Grok and Antigravity have
reported ONI-1) also computes LIQ-1 H1 on the same holdout trades, with VIX closes from
`data/macro/vix.csv` (2022 onward for the trailing median). Its plan (`ONI-1/HOLDOUT.md`, not yet
written) must list these lines before the run. That run is LIQ-1's only holdout reading; it is not
repeated, whatever LIQ-1's development verdict. If LIQ-1 was rejected before it, the lines are
reported as post-rejection and change nothing. The OFI-1b reused holdout (H2) is computed once, from
`data/studies/ofi1_full`, in the same session.

## 3. Statistics

Per window (development and validation separately, never pooled; holdout once):

- for U (equal size), S (scaled) and S / w̄: trades, mean gross, cost and net per trade and per
  session (bp; USD at USD 3k DV01 per unit), NW t on the daily series (lag
  max(floor(4(T/100)^(2/9)), 2)), annualised Sharpe, hit rate, the `tick-v1` stress;
- **Delta**: mean per session and per trade, NW t on the daily series, its share from each year,
  leave-one-year-out mean and t range, the mean without the session of largest |Delta|;
- **ΔSR** with its bootstrap interval (definition 7); net per unit traded Σ w n / Σ w against mean n;
- **state table**: trades, mean net, sd, hit rate and the mean of g / (trailing 20-session ZN
  realised overnight vol, definition of benchmark b) by low / mid / high state; **high − low**
  difference with a Welch t;
- **slope**: trade net n_i on k_i (OLS, NW t on trades ordered by date), and n_i on k_i and k_RV,i
  together (benchmark b), reported.

**Benchmarks** ((b) is a cap, kill 4; the others are reported).

- (a) **Equal size** U: the base rule (ONI-1 H1 as registered).
- (b) **Own-volatility scaling.** w_RV = clip(RV(d) / median of RV over the 252 sessions ending the
  session before d, 0.5, 2) (at least 60 values; expanding before 252), RV(d) = the root mean square
  of the ZN front's C1-mark (`PROCESS.md` 2b) yield changes over the 20 sessions ending the session
  before d, each change within one contract (a change across a front switch is skipped). Durations
  as ONI-1. Shows whether the VIX adds anything beyond the traded contract's own volatility (SR 1070:
  Treasury illiquidity is mostly yield volatility). Report its Delta and SR.
- (c) **Inverse VIX** w_inv = clip(M / V, 0.5, 2): the volatility-targeting direction. Under
  Grossman and Miller a higher expected return in high volatility comes with no higher Sharpe; (c)
  then matches or beats H1. Report its Delta and SR.

**Diagnostics (reported, not tests):** the correlation of k with w_RV and with |z| (the signal's own
size); H1 with V(d) ≥ 30 sessions alone (counts, mean); trades by state and side (long after a sell
imbalance, short after a buy); the Delta of the gross (before cost); the desk view of S at its
actual order sizes (w × 3k per order, inside the fitted range of the private table; Claude only,
per `PROCESS.md` section 3; workers report 3k only).

## 4. Power, written down now

Own estimates from ONI-1's published figures (per-trade net sd about 1.5-2.2 bp; Codex measured the
unconditional overnight ZN sd at 1.81 bp in development) and the weight's spread from section 2.

- **Delta in development.** With n = α + β (w − w̄) + e, mean Delta per trade = β Var(w) / w̄ =
  0.087 β. The sd of a trade's Delta is about cv(w) × sd(n) × 1.2 (larger n in high states) ≈ 0.285 ×
  1.8 × 1.2 ≈ 0.6 bp; with 387 trades the standard error is about 0.031 bp, so NW t ≥ 1.5 needs a
  mean Delta of about **0.046 bp per trade (0.009 bp per session, USD 28)**, i.e. **β ≥ about 0.53 bp
  per unit of w**.
- **What that means.** If ONI-1's gross (0.22 bp at w̄ = 1.075) were proportional to w (elasticity
  1, β ≈ 0.20), the expected t is about 0.6: **not detectable**. The test detects an edge that rises
  about 2.6 times as fast as the weight. BLW's equity estimate (response about zero at VIX 12, 2.6 bp
  at 20, 6.1 bp at 30) implies an elasticity near 5 at development VIX levels; if it transferred in
  full, the expected t would be about 3. Nagel's equity numbers (expected return up about tenfold
  from before the crisis to late 2008, conditional Sharpe only doubled) lie between.
- **State difference.** High − low with about 120 and 130 trades: MDE about 1.5 × 1.8 × √(1/120 +
  1/130) ≈ **0.34 bp** per trade, against a base gross of 0.22 bp: reported, not a gate.
- **Validation** (173 trades, cv 0.315): standard error of Delta about 0.058 bp per trade; it vetoes
  only. **Holdout** (about 200 trades, cv 0.25, only 15 sessions with V ≥ 30): standard error about
  0.037 bp; t ≥ 1.0 needs β ≥ about 0.6. **Forward** (about 250 sessions, 50 trades): sign only.
- **H2 (OFI-1b).** 2,142 development days, daily net sd about 0.65 bp (from t 4.01): MDE about
  0.007 bp a day; proportional scaling of its 0.082 bp daily gross gives t near 1.4. More power than
  H1, but exposed (section 2), so it cannot decide.
- **Under no effect**, the chance of passing kills 1-3 is about 0.067 × 0.7 × 0.5 ≈ 2% (kills 1 and 2
  are correlated). Hence **L1**: a pass needs an effect much steeper than proportional.

## 5. Secondary family (H1 base trades; development only; every variant counted; Holm one-sided on Delta)

1. **Same-day close.** V and M dated on or before d (the close of d, about 16:15, 2h15m before the
   18:30 entry; BLW's timing). ONI-1 only.
2. **Gate.** w = 1 if k > 1, else 0 (no trade). Delta as definition 6 (w̄ = the share of trades kept).
3. **VIX level.** w = clip(V / 20, 0.5, 2) (BLW and Nagel use the level; 20 is about its long-run mean,
   BLW's sample mean 19.8).
4. **Long only.** ONI-1 secondary 1's trades (after a sell imbalance, z ≤ −1.28) with H1's w, against
   the same trades at unit size (BLW: the amplification is in sell-offs).
5. **Price fade.** ONI-1 benchmark (b) (fade the ZN 13:00-16:00 move, same threshold and sign
   convention) with H1's w, against itself at unit size (Nagel's reversal is a price rule; it earned
   more than H1 in validation).
6. **Continuous.** ONI-1 secondary 6 (w0 = clip(−z/2, −1, 1) units on every session) times H1's w,
   against w0 alone. Most sessions, most power.

6 tests. Reported, not counted: the benchmarks, the diagnostics, the stress, by year, H2. Dealer
balance-sheet use (card 43's secondary 1, CX-012) is **not registered**: SR 1070's utilization uses
dealer-level FR 2004 and TRACE data that are not public, the public primary-dealer aggregates are not
held, and building them is a separate data task; it becomes a follow-up only if H1 passes. Card 43's
UK-holiday and five-day-change variants are dropped to keep six tests.

**H2 (OFI-1b, reported, judged only forward).** OFI-1b v01 trades with w(d), d the trading day;
Delta, ΔSR, state table, by year, and the same statistics in its reused holdout (2023-01 .. 2025-07),
each labelled with its exposure.

## 6. Expectations written down now

- The equity evidence is strong (Nagel; BLW for the same overnight mechanism), but it is equity
  evidence. In Treasuries, SR 1070 finds illiquidity mostly explained by yield volatility, and VIX
  is an equity-volatility gauge that tracks rate volatility only partly (2013 taper: rates volatile,
  VIX calm). So the most likely outcome is that **benchmark (b) does as well as H1** (kill 4 caps it).
- Grossman-Miller: if the edge rises only with risk, Delta is positive but ΔSR is about zero; kill 2
  separates that from a true rise in compensation per unit of risk.
- ONI-1 already fails its own stress (`tick-v1` development −0.009 bp), so kill 6 is likely binding
  and **the realistic best outcome is `watch`**. 2011 (112 high-state sessions, ONI-1's worst year)
  and 2018 (175, a good year) will dominate development; 2020 and 2022 dominate validation.
- My prior: development Delta slightly positive, t below 1.5. A pass would make ONI-1 a
  state-scaled sleeve; a fail says the overnight fade is not paid more when equity stress is high,
  and closes the VIX-sizing question for this family on this data.

## 7. Kill criteria (fixed now)

Judged at `desk-v1`, USD 3k DV01 per unit, on H1.

1. **Development:** mean Delta ≤ 0, or NW t of Delta < 1.5 → reject.
2. **Development, risk:** SR(S) ≤ SR(U) → reject (more P&L only with more risk is not a better rule).
3. **Validation:** mean Delta ≤ 0 → reject.
4. **Own-volatility cap:** if 1-3 pass but development SR(S) ≤ SR of benchmark (b) → at most `watch`,
   labelled "the traded contract's own volatility does as well".
5. **Concentration cap:** if 1-3 pass but the development leave-one-year-out mean Delta is ≤ 0 for any
   year left out → at most `watch`.
6. **Stress cap:** if 1-3 pass but the development net per unit traded of S under `tick-v1`
   (Σ w s / Σ w) ≤ 0 → at most `watch`.
7. **Base-rule dependency:** LIQ-1's use can never exceed ONI-1's. If ONI-1 is rejected (by its L2
   studies or its holdout), LIQ-1's use is `none` whatever its own result.
8. **Holdout** (inside ONI-1's single run): mean Delta ≤ 0 → reject; otherwise `watch` (NW t ≥ 1.0
   and SR(S) > SR(U) reported). `validated` is not available before the forward window, because only
   two studies (Claude, Codex) precede the holdout.
9. **Forward** (read once after 2027-11-30): mean Delta > 0 is required before any use beyond
   `forward watch`; `validated` if, in addition, the holdout passed 8 with NW t ≥ 1.0.
10. **H2 (OFI-1b)** decides nothing before the forward window. Forward (COMBO-1's OFI-1b shadow trades
    from 2027-01-04, or OFI-1b replayed on the forward tick-rule flow): mean Delta > 0 and SR(S) >
    SR(U) → `forward watch` for the scaled OFI-1b; else `none`.

## 8. Process

`research/signals/PROCESS.md` (fast track, section 2a; conventions, section 2b):
- this file and `[liq1]` come before any study, and the pre-registration commit is pushed before
  dispatch and before ONI-1's holdout run;
- the extract is built once by `scripts/study_extract_liq1.py` (refuses to overwrite);
- Claude and Codex study it alone from `research/briefs/signal_liq1_study.md`; Grok and Antigravity
  only if the orchestrator adds LIQ-1 to `pending_studies.toml`;
- ONI-1's `HOLDOUT.md` lists the LIQ-1 lines before its run (section 2);
- then review, FINAL, `decision.json`, trials, registry, page.

## Literature checked (2026-12-05)

- **Nagel**, "Evaporating Liquidity", *RFS* 25(7), 2012, 2005-2039 (record:
  https://econpapers.repec.org/RePEc:oup:rfinst:v:25:y:2012:i:7:p:2005-2039). **Text read** as NBER
  WP 17653 (https://www.nber.org/papers/w17653), US equities, January 1998 to December 2010:
  - Table 2: daily reversal-strategy returns regressed on the VIX at the end of day t−5 (VIX divided
    by √250): slope 0.22 (s.e. 0.02), adjusted R² 0.07 daily, 0.56 monthly (transaction prices); 0.16
    on quote midpoints; 0.07 for industry portfolios. An out-of-sample fit from pre-June-2007
    coefficients tracks the 2007-09 rise.
  - Table 3: returns scaled by conditional volatility still load on the VIX: a one-point VIX rise
    adds about 0.13 to the annualised conditional Sharpe ratio. Section 3.2: the expected return rose
    almost tenfold from before the crisis to late 2008, the conditional Sharpe ratio only doubled.
  - Grossman and Miller (1988), as Nagel states it: higher volatility raises the expected return to
    liquidity provision but not its Sharpe ratio unless participation costs or risk aversion rise.
  - The VIX is a proxy for the state; TED spread and primary-dealer repo growth also predict, without
    subsuming it.
- **Boyarchenko, Larsen and Whelan**, "The Overnight Drift", *RFS* 36(9), 2023 (NY Fed Staff Report
  917, **text read**: https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr917.pdf).
  Section on demand asymmetry and volatility risk, equation (8), Table VII panel (b): the overnight
  02:00-03:00 response to a one-sd sell imbalance (RSV at the close, interacted with the 16:15 VIX)
  is 2.6 bp at VIX 20, 6.1 bp at VIX 30 (90th percentile) and close to zero at VIX 12 (10th
  percentile). Table IV double sorts: for the same imbalance, overnight returns are higher after
  higher closing VIX. Equity index futures only.
- **Duffie, Fleming, Keane, Nelson, Shachar and Van Tassel**, "Dealer Capacity and U.S. Treasury
  Market Functionality", NY Fed Staff Report 1070 (August 2023, revised October 2023; **text read**:
  https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr1070.pdf; record
  https://www.newyorkfed.org/research/staff_reports/sr1070). Main sample July 2017 - December 2022;
  utilization from dealer-level FR 2004 positions and TRACE flows; yield volatility explains most of
  the variation in Treasury illiquidity; at about 60% utilization illiquidity is about two standard
  deviations above what volatility predicts, near zero effect below about 30%; the 2005-2022 extension
  finds the effect in late 2008 and March 2020. The VIX is not its predictor.
- **Goldberg and Nozawa**, "Liquidity Supply in the Corporate Bond Market", *JF* 76(2), 2021, 755-796,
  doi 10.1111/jofi.12991 (**record and abstract read**:
  https://ideas.repec.org/a/bla/jfinan/v76y2021i2p755-796.html): liquidity-supply shocks identified
  from yields and dealer positions persist, correlate with dealer financial constraints and explain
  expected returns. Corporate bonds, not Treasuries.
- Searched and **not found**: a study of Treasury futures (or cash Treasury) reversal or
  liquidity-provision returns conditioned on the VIX or on dealer constraints. The Treasury evidence
  above is about liquidity measures (spreads, depth, price impact, curve noise), not about the return
  to supplying liquidity, so H1 is a transfer.

## Amendments
