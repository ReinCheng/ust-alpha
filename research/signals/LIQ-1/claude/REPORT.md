# LIQ-1 · Round 1 study (Claude, run `claude-r1-20261205`)

**Result.** H1 is **rejected**. Kill criterion 1 fails: development mean Delta is +0.0080 bp a
session (USD 24 a session at USD 3k DV01 a unit), but its NW t is only 1.41, below 1.5. Kill
criterion 3 also fails: validation mean Delta is −0.0045 bp a session (t −0.71). Kill criterion 2
passes, since the development Sharpe rises from 0.78 to 0.86. But the 90% bootstrap interval for
the Sharpe gain is [−0.11, +0.24], and validation goes the other way (0.84 to 0.65). Caps 4-6
would not have bound, but they do not matter once the rule is rejected. The development effect is
mostly one year: 2018 gives 85% of development Delta. Without 2018 the mean is +0.0014 (t 0.25).
H2 (OFI-1b) is exposed and only reported. There, Delta is small and positive in both windows
(t 1.08 and 1.10), and the Sharpe does not rise in development.

Files: `study.py` (reproduces everything; about 40 s), `results.json`, `trials.jsonl` (74 records,
11 candidates). Every desk-cost figure is `desk-v1` at USD 3k DV01 per order. A trade of w units
pays w orders at that cost.

## (a) What I did, and every deviation

**Reproduction gate (first, before any VIX value was joined).** I imported the published ONI-1
study code (`research/signals/ONI-1/claude/study.py`) and OFI-1 round-2 code
(`research/signals/OFI-1/claude/round2.py`, variant `v01`) and did not modify either. OFI-1b runs
in a child process whose `USTALPHA_DATA_DIR` points at the `ofi1/` sub-extract. Every number
matches the pre-registration exactly:

| rule, window | trades (expected) | mean (expected) | NW t (expected) |
|---|---|---|---|
| ONI-1 H1 development | 387 (387) | +0.164211 bp a trade (+0.164) | 2.1795 (2.18) |
| ONI-1 H1 validation | 173 (173) | +0.209257 (+0.209) | 1.7763 (1.78) |
| OFI-1b development | 1,438 (1,438) | +0.055552 bp a day (+0.0556) | 4.0141 (4.01) |
| OFI-1b validation | 588 (588) | +0.012774 (+0.0128) | 0.5438 (0.54) |

ONI-1 accounting is asserted by ONI-1's own `scored_index`. Development: 2,204 sessions = 1,944
scored + 259 burn-in + 1 weekend artefact. Validation: 1,034 = 1,033 scored + 1 whose next session
is in the holdout (2022-12-30). OFI-1b has 2,142 and 1,001 trading days.

**VIX state (definitions 3-4).** V(d) is the last `vix()` close dated strictly before the decision
date d. A holiday falls back to the previous close; the oldest close used is 5 calendar days
before d. M(d) is the median of the 252 last such closes, with V(d) the newest of them. k = V / M
and w = clip(k, 0.5, 2). For ONI-1, d is the signal session's date; for OFI-1b it is the trading
day. My state counts match the README's section 2 table exactly in development: 650 / 703 / 591,
k > 1 on 875 sessions, k > 2 on 41, mean w 1.075, sd 0.306, V ≥ 30 on 86 sessions. Validation
matches too (357 / 277 / 399, 62 clipped, 136 with V ≥ 30, mean w 1.112), except that it has one
fewer low session. ONI-1 scores 1,033 sessions where the README counts 1,034; the missing one is
2022-12-30.

**Statistics.** U, S and S / w̄ come from the trades (definition 6): cost and `tick-v1` stress
times w, and a daily series by signal session that is zero on days without a trade. Delta uses w̄
per window and per rule, with NW lag max(floor(4(T/100)^(2/9)), 2): 7 in development, 6 in
validation. ΔSR has a joint stationary block bootstrap (mean block 20, 2,000 draws, seed
20261205; 90% percentile interval). Also computed: net per unit traded, the state table with
high − low (Welch), the slopes (OLS of unit net on k, then on k and k_RV, NW t on trades in date
order), benchmarks (b) and (c), the diagnostics, S1-S6 on development with Holm one-sided p from
the NW t of Delta, and the deflated Sharpe over H1 + S1-S6. I checked independently that
development Delta per trade equals Cov(w, n) / w̄ (0.040413 both ways).

**Causality.**
- I corrupted every VIX close dated on or after d (for S1, after d): each value times U(0.3, 3),
  plus 50. I did this for each of 608 decision dates: all 560 H1 trade dates and 60 random scored
  sessions. Every k, w, S3 and (c) weight for dates ≤ d was unchanged, and so was every S1 weight.
- ONI-1's own check (12 seeded decisions) passes. It shuffles flow after 16:00 and scales prices
  after 15:00 of t, and every z and H1/secondary position up to t stays unchanged.
- For w_RV, I scaled ZN prices from 15:00 of t at 12 seeded H1 decisions. w_RV for dates ≤ t did
  not change.
- The H1, S1-S3 and (c) weights read only VIX closes and dates.

**Deviations and choices beyond the text.**
1. **Benchmark (b) RV.**
   - The C1 mark is the close of the last front ZN bar starting 14:00-14:59 on the session's own
     date. A change between consecutive marked sessions counts only within one contract. Front
     switches are skipped, and a session without a mark is spanned.
   - RVc(s) is the RMS of the changes over the 20 marked sessions ending at s, with at least 10
     finite changes. RV(d) = RVc(the last marked session before d).
   - The median is taken over RVc for the 252 marked sessions ending at that session, with at
     least 60 values and expanding before 252. Like M for the VIX, it includes RV(d) itself.
   - k_RV = RV / median, and the slopes use the unclipped k and k_RV.
2. **State table g / RV.** The README asks for g / (trailing 20-session ZN realised *overnight*
   vol, *definition of benchmark b*). Benchmark (b) defines RV from daily C1-mark changes, so I
   used that RV and not an overnight one. For H2 the same ZN RV divides ZF gross; this is labelled.
3. **S2 (gate).** w ∈ {0, 1} and w̄ is the share of trades kept (0.424). S's per-trade statistics
   count only kept trades.
4. **S6 (continuous).** w̄ is the plain mean of w over the sessions with w0 ≠ 0 (1,885), following
   definition 6 literally. It is not weighted by |w0|.
5. **H2 FOMC block.** It uses the extract's `fomc_events()` with scheduled = 1 (100 blocked days),
   not `configs/calendars/` (I was told not to read holdout rows there). The exact reproduction
   shows the two calendars agree before 2023. OFI-1b per-trade P&L passes from the child process
   through stdout and is never stored.
6. **No desk view at actual order sizes.** The README gives this to Claude as orchestrator, but the
   brief forbids results at any size other than 3k, and the extract only holds the 3k cost. A
   per-trade cost column is not written: it equals gross minus net, and the per-order value is
   private.
7. **Not computed here.** The H1 holdout (inside ONI-1's single run) and the H2 reused holdout.
   Neither is in this extract.

## (b) Results and verdict on each kill criterion

**H1 (ONI-1 trades, desk-v1, USD 3k DV01 a unit; bp of yield):**

| | development | validation |
|---|---|---|
| trades; w̄ (sd w) | 387; 1.051 (0.288) | 173; 1.046 (0.345) |
| U: net/trade, net/session, NW t, SR | +0.164, +0.0327, 2.18, 0.78 | +0.209, +0.0350, 1.78, 0.84 |
| S: net/trade, net/session, NW t, SR | +0.215, +0.0428, 2.32, 0.86 | +0.191, +0.0319, 1.43, 0.65 |
| S / w̄: net/trade, net/session | +0.205, +0.0407 | +0.182, +0.0305 |
| **Delta: per session (t), per trade** | **+0.0080 (1.41), +0.040** | **−0.0045 (−0.71), −0.027** |
| ΔSR [90% CI]; share of draws ≤ 0 | +0.072 [−0.108, +0.244]; 25% | −0.193 [−0.415, +0.072]; 87% |
| net per unit traded: scaled vs unit | 0.205 vs 0.164 | 0.182 vs 0.209 |
| `tick-v1` per unit traded: scaled vs unit | **+0.031** vs −0.009 | +0.017 vs +0.043 |

**Concentration.**
- Development Delta by year (share of the total): 2011 7%, 2012 6%, 2013 10%, 2014 10%, 2015 −7%,
  2016 0%, 2017 −10%, **2018 85%**.
- Development leave-one-year-out: mean +0.0014 to +0.0102 (minimum when 2018 is left out), t 0.25
  to 1.83.
- The largest |Delta| development session is 2011-10-10, a loss of −24% of the total. Without it
  the mean is +0.0100 (t 1.86). One adverse session separates the development t from the 1.5 bar.
  This was not chosen; it is reported as uncertainty.
- Validation by year: 2019, 2020 and 2021 are negative, 2022 positive.
- The validation sign rests on one session: 2020-04-06 (the −5.61 bp ONI-1 trade at high w) is 110%
  of the validation total. Without it, the validation mean is +0.0004 (t 0.08).

**State table** (unit net per trade; sd; per-trade Sharpe; mean g / RV):

| state | development | validation |
|---|---|---|
| low (k ≤ 0.9) | 135 trades, +0.037, 1.39, 0.03, 0.024 | 72, +0.242, 1.51, 0.16, 0.058 |
| mid | 143, +0.216, 1.28, 0.17, 0.071 | 55, +0.357, 1.59, 0.22, 0.141 |
| high (k > 1.1) | 109, +0.254, 1.80, 0.14, 0.094 | 46, −0.018, 1.79, −0.01, 0.011 |
| high − low (Welch t) | +0.218 (1.04) | −0.259 (−0.81) |

**Slopes.**
- Development, unit net on k: +0.53 bp per unit of k (NW t 2.07). With k_RV added: k +0.61
  (t 2.34) and k_RV −0.46 (t −1.13).
- Validation: k −0.10 (t −0.58); with k_RV, k −0.07 (t −0.31) and k_RV −0.10 (t −0.34).
- The slope t exceeds the Delta t in development because the slope uses unclipped k and OLS
  weights; it was not registered as the decision statistic.

**Benchmarks.**

| benchmark | development | validation |
|---|---|---|
| (b) own ZN volatility: Delta (t), SR | −0.0041 (−0.97), 0.62 | −0.0019 (−0.26), 0.68 |
| (c) inverse VIX: Delta (t), SR | −0.0059 (−1.48), 0.66 | +0.0033 (+0.70), 0.92 |

**Diagnostics.**
- corr(k, w_RV) over sessions: 0.21 in development, 0.25 in validation.
- corr(k, |z|) over trades: −0.07 and −0.08. The VIX state is nearly independent of the signal's
  own size.
- Sessions with V ≥ 30: 86 in development with 12 trades (mean net +0.18, mean w 1.82), and 136 in
  validation with 15 trades (+0.16).
- Delta of the gross equals Delta of the net by construction: the unit cost is constant, and
  Σ(w / w̄ − 1) = 0 within a window.

**Secondary family** (development; Delta per session, NW t, one-sided p, Holm p):

| test | Delta | t | p | Holm | SR(S) vs SR(U) |
|---|---|---|---|---|---|
| S1 same-day close | +0.0076 | 1.33 | 0.092 | 0.37 | 0.84 vs 0.78 |
| S2 gate k > 1 | +0.0186 | 0.99 | 0.162 | 0.49 | 0.72 vs 0.78 |
| S3 VIX level / 20 | +0.0064 | 0.82 | 0.205 | 0.49 | 0.76 vs 0.78 |
| S4 long only | +0.0056 | 1.76 | 0.040 | 0.24 | 1.12 vs 1.02 |
| S5 price fade | +0.0035 | 0.88 | 0.189 | 0.49 | 0.27 vs 0.22 |
| S6 continuous | +0.0103 | 1.61 | 0.054 | 0.27 | 0.88 vs 0.76 |

No test survives Holm. All six development Deltas are positive, but they share the same weights
and largely the same trades, so they are not independent evidence.

**Deflated Sharpe** (development, over H1 + S1-S6):
- Scaled series: DSR 0.91, against a PSR of 0.99 versus zero. This mostly reflects ONI-1's own
  edge, not the scaling.
- Delta series: DSR 0.83.

**H2 (OFI-1b, exposed, reported; decides nothing):**

| | development | validation |
|---|---|---|
| U: net/day, NW t, SR | +0.0556, 4.01, 1.40 | +0.0128, 0.54, 0.28 |
| S: net/day, NW t, SR | +0.0627, 4.03, 1.38 | +0.0216, 0.77, 0.41 |
| Delta per day (t) | +0.0052 (1.08) | +0.0070 (1.10) |
| ΔSR [90% CI] | −0.023 [−0.157, +0.115] | +0.128 [−0.085, +0.329] |
| high − low per trade (Welch t) | +0.012 (0.21) | +0.031 (0.33) |
| largest year share of Delta | 2011 74% (2010 −28%) | 2020 80% |
| `tick-v1` per unit traded: scaled vs unit | −0.080 vs −0.087 | −0.137 vs −0.149 |

As the pre-registration expected, H2 is driven by the known stress episodes (2011; 2015-08-24 is
36% of the development total; 2020-03-03 is 35% of validation's). Its development Sharpe does not
rise, which matches Grossman and Miller.

**Kill criteria (H1, desk-v1, USD 3k DV01 per unit):**

| # | rule | value | outcome |
|---|---|---|---|
| 1 | development mean Delta ≤ 0 or NW t < 1.5 → reject | +0.0080, t 1.41 | **fail → reject** |
| 2 | development SR(S) ≤ SR(U) → reject | 0.855 vs 0.783 | pass |
| 3 | validation mean Delta ≤ 0 → reject | −0.0045 | **fail → reject** |
| 4 | SR(S) ≤ SR(b) → at most watch | 0.855 vs 0.622 | pass (not binding) |
| 5 | any LOYO mean Delta ≤ 0 → at most watch | minimum +0.0014 (without 2018) | pass (not binding) |
| 6 | Σ w s / Σ w ≤ 0 under `tick-v1` → at most watch | +0.031 | pass (not binding) |
| 7-10 | base-rule dependency, holdout, forward, H2 forward | — | not reached in this study |

**Round-1 verdict: rejected** (kills 1 and 3). Use: none. Under the fast track, the decision waits
for Codex's study. The LIQ-1 holdout lines still run once inside ONI-1's holdout run, as the
pre-registration fixed; after this verdict they are reported as post-rejection.

**Uncertainty.** The development t of 1.41 lies near the 1.5 bar. One adverse session (2011-10-10)
moves it to 1.86, and one year (2018) carries most of the mean. The validation veto rests on one
session (2020-04-06). Read honestly, the data cannot tell a modest positive timing value from zero.
The pre-registered power (section 4) said the test detects only an edge that rises about 2.6 times
as fast as the weight. The development point estimate, β ≈ 0.53 bp per unit of k, is close to that
minimum, and validation does not repeat it.

## (c) Comparison with Nagel (2012) and Boyarchenko, Larsen and Whelan (2023)

- **Nagel** finds that equity reversal returns rise with the lagged VIX, and so does their
  conditional Sharpe (it doubles while the mean rises about tenfold). In ONI-1 development, the
  mean rises with the state: +0.04, +0.22, +0.25 bp a trade for low, mid, high. So does gross per
  unit of ZN risk: 0.024, 0.071, 0.094. The per-trade Sharpe rises from low to mid (0.03 to 0.17)
  and then stops (0.14 in high), because the sd rises from 1.28 to 1.80. That is "the mean rises,
  the Sharpe only partly". Validation reverses: the high state is the worst (−0.02 bp, Sharpe
  −0.01). Over both windows the transfer to Treasury overnight flow is not established.
- **BLW** report an overnight response to a one-sd sell imbalance that rises steeply with the
  closing VIX: about 0 at VIX 12, 2.6 bp at 20, 6.1 bp at 30. Two parts of that do appear here:
  - The long-only test (S4, fades of sell imbalances) has the highest development t (1.76) and the
    best Sharpe gain (1.02 to 1.12). It is still not significant after Holm.
  - In high states, long trades earn more than shorts in both windows: +0.41 vs +0.14 in
    development, +0.20 vs −0.27 in validation.

  But the elasticity is far below BLW's: proportional scaling (elasticity 1) would already give a
  t of about 0.6. BLW's timing, the same-day 16:15 close (S1), does no better than the strict
  previous close (t 1.33 vs 1.41).
- **Own volatility (SR 1070).** Scaling by ZN's own trailing volatility (b) hurts in both windows
  (Delta t −0.97 and −0.26). In development the VIX slope survives controlling for k_RV (t 2.34),
  so whatever VIX timing exists is not Treasury volatility. That is the opposite of the README's
  prior. Inverse-VIX (c), the volatility-targeting direction, is negative in development and
  positive in validation. Neither direction is stable.

## (d) Data problems

- None new. Every reproduction number matches exactly. No session has k < 0.5. The VIX file has no
  gaps beyond weekends and holidays (5 days at most).
- Validation has 1,033 scored sessions here and 1,034 in the README's table (2022-12-30, whose
  next session is in the holdout). This is one low-state session; no trade changes.
- ONI-1's `tick-v1` stress uses the entry price per trade. Per-row stress is not written because it
  would reveal entry prices.
- Aggregate mean gross and mean net per trade are written, as in ONI-1's published results; their
  difference is the unit round-trip desk cost at 3k.

## (e) What I would change in round 2

Under PROCESS 2a there is no round 2 if Codex also rejects. If one happens:
- Keep the rule. Declare, before scoring, a robustness line that leaves out single sessions: Delta
  with the unit net winsorised at 1% and 99% within each window. Both windows' signs hang on one
  session.
- Report the Delta of a k-tercile split, and split long and short (BLW's asymmetry).
- No new weights: S1-S6 already used the family's degrees of freedom.

A genuinely new question belongs in its own registration: a Treasury-implied-volatility state
(MOVE / TYVIX, not held), or dealer utilisation. It is worth asking only because the VIX slope
survived the ZN-volatility control in development.

## (f) Plain language

ONI-1 makes a small overnight profit by taking the other side of one-sided afternoon order flow in
Treasury futures. The idea tested here: when the stock market is nervous (the VIX is high relative
to its last year), whoever supplies that liquidity should be paid more, so trades should be larger
then and smaller in calm times. In 2011-2018 the bigger trades did earn a bit more per unit. Most
of that came from one year, 2018, and the gain was too small to be sure of. In 2019-2022 the
sizing lost money compared with equal sizes, mostly because of one bad trade in April 2020. So we
keep ONI-1 at equal size. VIX-based sizing does not reliably help this trade on the data we have.
