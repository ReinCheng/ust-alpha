# INTL-1 study, Claude, round 1 (`claude-r1-20261204`)

Verdict: **reject** at kill criterion 1. H1 loses a little in development: −0.085 bp a week
per unit, NW t −0.27. Validation is positive (+0.69 bp, NW t 1.43) but cannot rescue it. None of the
five secondary tests survives Holm.

Units: weekly P&L in yield bp per unit. One unit is USD 3k DV01 (per leg for S5); multiply by 3,000
for USD. Net is gross minus `desk-v1` at USD 3k DV01 per order. The stress is `tick-v1`.
Files: `study.py` (run: `USTALPHA_DATA_DIR=<extract> .venv/bin/python research/signals/INTL-1/claude/study.py`,
about 20 s), `results.json`, `trials.jsonl`, `weeks.csv` (dates, positions, signal sign and z,
derived returns only).

## (a) What I did, and every deviation

The pre-registration was implemented as written:

- **Marks.** The close of the 14:59 New York bar of the front contract. The fallback is the last
  14:00-14:59 bar of the same session and contract, but it was never needed at a decision.
- **Grid.** Sessions where the front contract has a mark. 97 of 3,238 sessions have no mark; their
  returns span the gap inside one contract (84 returns per root).
- **Returns and rolls.** Returns are single-contract: `1e4 (P1/P0 − 1) / D` with D = 1.9 / 4.1 / 6.3.
  Rolls happen at 15:00 on the session before the extract's front switches (50 per root), so no
  return crosses a roll. Ticks are looked up by instrument id, symbol and date.
- **Decisions.** 15:00 New York on the last ZN-marked session of each ISO week: 656 decisions from
  2010-06-11 to 2022-12-30.
- **Burn-in.** 544 weekly decisions from 2000-01-07, each on the last Federal Reserve business day
  of its ISO week.
- **Inputs at t.**
  - The GSW row with the latest `available_at` ≤ t, read through `zero_yield(·, 10)`. Rows are
    14 days old at a decision (median 14, max 15).
  - Bund, Gilt and JGB values dated d, usable from 15:00 New York on the next business day. Ages at
    a decision run from 1 to 7 days.
  - GDP weights of year Y − 2.
- **Spread.** S_t = y_US − Σ w_c y_c, in bp.
- **Regression.** Expanding OLS of Δy_k (the change between the GSW rows used at k − 1 and k) on
  S_(k−1), over every pair with k ≤ t. There are 544 pairs at the first study decision.
- **Rule.** Forecast f_t = α̂ + β̂ S_t. Target w = clip(−f / sd(fitted), −1, 1). The position trades
  to the target only when |target − held| ≥ 0.25.
- **Orders.** A trade costs |Δw| orders. A roll costs |w_old| + |w_new| orders, which is 2|w| when
  the weight is unchanged.
- **Benchmark.** Always long ZN at the development mean |w| of H1 (0.585 units), paying rolls only.
- **Secondary family (development only).** S1 to S5 exactly as listed in the pre-registration, with
  Holm one-sided on the NW t. The deflated Sharpe covers the 6 candidates (H1 + S1 to S5).
- **Causality self-check (passed).**
  - At all 656 study decisions, every GSW row with `available_at` after the cut, every foreign value
    usable after it and every GDP year after Y − 2 was set to random values. Every variant's target
    and held weight up to the cut stayed identical (1.29 million comparisons).
  - At every 26th decision, every ZT/ZF/ZN bar starting at or after 15:00 was also corrupted and the
    whole pipeline was rerun (marks, grid, schedule, signals). Nothing changed.
  - Positive control: perturbing the GSW row and the foreign values that are in use at a cut changes
    S there, so the check is able to fail.
- **Week identity.** 656 calendar weeks = 655 scored + 1 last decision with no next mark in the
  extract. Every calendar week has a ZN mark.

Deviations and choices the pre-registration leaves open:

1. **10:00 event hour.** `configs/` holds no 10:00 release calendar for 2010-2022, so the 10:00-11:00
   hour is counted on every session. 08:30-09:30 counts only on BLS release days
   (`us_bls_0830_2009_2026.csv`). The FOMC window runs from the statement time (14:00-14:30) for
   60 minutes, ending at 15:00 at the latest (`fomc_events.csv`). The diagnostic only.
2. **Business-day calendar.** "Next business day" for the foreign yields uses the US Federal Reserve
   holiday calendar. This is conservative: a Veterans Day Friday decision uses Wednesday's value.
3. **Missing GSW parameters.** GSW rows with missing Svensson parameters (holiday rows) are skipped
   in the as-of lookup.
4. **Fitted-value sd.** The sd of fitted values uses ddof = 1.
5. **First regression pair.** The first pair uses S at the first 2000 decision, so Δy starts at the
   second decision.
6. **Threshold scope.** The 0.25 trade threshold is applied to every secondary variant as well. It is
   not applied to the benchmark.
7. **First week.** The first H1 target (−0.235) is below the threshold, so H1 starts flat. That week
   is scored as flat (share flat 0.2%).
8. **Closing orders.** The orders that close the position at the last decision are charged to the
   week before it.
9. **Added diagnostics.** Two diagnostics were added; neither is a trial nor a trading variant:
   - the correlation of the target with the next week's ZN yield-change proxy;
   - an ex-post, date-synchronised regression for the literature comparison (section c).

## (b) Results and verdict on each kill criterion

**H1** (one unit = USD 3k DV01, so ×3,000 gives USD):

| | development (447 wk) | validation (208 wk) |
|---|---|---|
| mean net, bp/week (NW t) | **−0.085 (−0.27)** | **+0.693 (1.43)** |
| mean gross | −0.081 | +0.698 |
| stress (`tick-v1`) net | −0.099 (−0.31) | +0.677 (1.40) |
| USD per week at one unit | −255 | +2,079 |
| annual Sharpe, hit rate | −0.09, 49.9% | 0.61, 51.9% |
| mean \|w\|; mean w | 0.585; +0.078 | 0.628; +0.094 |
| share long / short / flat | 61.1% / 38.7% / 0.2% | 60.1% / 39.9% / 0% |
| trades (reversals); trade turnover per year | 84 (13); 3.5 units | 44 (12); 4.3 units |
| roll turnover, units per week | 0.091 | 0.097 |
| best / worst week | +31.0 / −22.2 | +30.0 / −25.6 |
| mean without best / worst | −0.155 / −0.035 | +0.552 / +0.820 |
| leave-one-year-out NW t range | −0.56 .. 0.50 | 0.64 .. 1.81 |

**By year**, mean net in bp (with the mean weight in brackets):

- 2010: +0.31 (−0.72)
- 2011: −1.98 (−0.59)
- 2012: −0.64 (−0.76)
- 2013: +0.67 (−0.27)
- 2014: +0.77 (+0.27)
- 2015: +0.40 (+0.18)
- 2016: −0.33 (+0.34)
- 2017: +0.19 (+0.92)
- 2018: +0.00 (+0.99)
- 2019: +1.75 (+0.81)
- 2020: −0.06 (−0.73)
- 2021: +0.87 (−0.17)
- 2022: +0.22 (+0.49)

H1 was short through the 2011-2012 rally and long from 2017. That is the opposite of the
pre-registration's expectation of "long for years from 2010".

**Beta path** (β̂ in bp per 100 bp of spread, NW t at the pre-registered lag):

| year end | β̂ | NW t |
|---|---|---|
| 2000 | −8.6 | −1.6 |
| 2005 | −7.0 | −4.3 |
| 2010 | −5.5 | −5.0 |
| 2014 | −4.4 | −5.3 |
| 2018 | −3.9 | −5.4 |
| 2022 | −4.1 | −6.2 |

The estimate is always negative and shrinks as the sample grows. R² falls from 4-9% in 2000-2002 to
about 3% by 2018. Section (c) shows that this estimated relation is inflated by input timing and is
not the one H1 can trade.

**Benchmark** (always long 0.585 units):

| | development | validation |
|---|---|---|
| benchmark net, bp/week (NW t) | +0.443 (1.54) | −0.272 (−0.51) |
| H1 minus benchmark, bp/week (NW t) | −0.528 (−1.12) | +0.965 (1.70) |
| correlation of H1 and benchmark | −0.18 | 0.42 |

**Diagnostics:**

- **Yield level.** The correlation of the held w with the yield-level gap (y_US minus its expanding
  mean) is 0.65 in development and 0.78 in validation. H1 is mostly a "long when US yields are high
  versus their history" rule, close to a CYCLE-1-style level bet.
- **Forecast skill.** The correlation of the target with the next week's ZN yield-change proxy is
  +0.016 in development (wrong sign, about zero) and −0.089 in validation (right sign).
- **Event hours.** In development, event-hour gross is −0.031 bp/week (t −0.22) and the rest is
  −0.050 (t −0.19): nothing anywhere. In validation, event hours earn −0.007 (t −0.02) and the rest
  +0.705 (t 1.54): all of the validation gain comes outside 08:30, 10:00 and 14:00 event hours, which
  matches the paper's finding. By kind in validation: 08:30 −0.14, 10:00 +0.01, FOMC +0.12. All 3,879
  event windows were priced.

**Secondary family** (development, desk net, one-sided p, Holm across the five):

| test | mean net bp | NW t | p | Holm p | note |
|---|---|---|---|---|---|
| S1 z-score (156 wk) | +0.386 | 1.09 | 0.138 | 0.55 | 71% long |
| S2 ZF | −0.148 | −0.50 | 0.69 | 0.69 | |
| S3 equal weights | +0.307 | 0.81 | 0.21 | 0.63 | 71% long |
| S4 Germany + UK | +0.683 | 1.63 | 0.052 | 0.26 | 98.7% long, mean w 0.83: a duration bet |
| S5 ZN-ZT flattener | +0.099 | 0.48 | 0.32 | 0.63 | |

None passes. S4's number comes from being almost always long: the benchmark makes +0.44 at weight
0.585. The deflated Sharpe of H1 in development is 0.10 (6 trials).

**Kill criteria:**

1. **Development** (net ≤ 0 or NW t < 1.5 → reject): **reject** (−0.085, t −0.27).
2. **Validation** (net ≤ 0 → reject): passes in isolation (+0.693). That is moot because 1 rejects.
3. **L1 → L2:** not triggered. Overall: **reject**. The 2023-2026 holdout stays unspent.

## (c) Comparison with Kim and Ochoa (FEDS 2021-001, JFQA 2023)

I read the paper (https://www.federalreserve.gov/econres/feds/files/2021001pap.pdf), mainly
section 3.1, Table 4 and Appendices A and C. Their setup:

- **Data.** Weekly 2000-2019 (T = 1043). The dependent variable is the weekly change in the
  on-the-run 10-year yield. The spread is the GSW 10-year zero minus the GDP-weighted German,
  Japanese and UK 10-year zeros.
- **Weights.** GDP is quarterly at PPP (OECD), lagged two quarters. Average weights are DE 0.32,
  JP 0.45, UK 0.23.
- **Regression.** Univariate β is −1.67, NW(52) t −2.54, R² 0.55%. The regression includes an
  auction dummy.
- **Spread.** Mean about 1.5 pp, sd about 0.5 pp, AR(1) 0.989. The correlation of weekly US and
  foreign changes is 0.8.
- **Announcements.** The effect lies outside 30-minute announcement windows.
- **Time variation.** The effect is stronger when overnight variance is high.
- **Forwards.** Stronger for distant forwards (about −5 bp per 100 bp).

**Replication on this extract.** An ex-post diagnostic, using each GSW row and foreign value on its
own date, weekly on Fridays:

| sample | β̂ (GDP weights) | NW(52) t | R² | spread AR(1) |
|---|---|---|---|---|
| 2000-2019 | −2.05 | −3.01 | 0.73% | 0.984 |
| 2010-06 .. 2018 (development) | −0.72 | −0.90 | 0.12% | |
| 2019-2022 (validation) | −2.51 | −1.90 | 1.0% | |

- With equal weights over 2000-2019: −1.94 (t −2.32).
- The correlation of weekly US and foreign changes is 0.69.

So the paper's sign and size replicate closely over its own sample. The fit stays close even with a
zero rather than the on-the-run yield, current-USD GDP weights and no auction dummy. But **the
relation was weak inside our development window even ex post**: β is a third of the full-sample
value and t is −0.9. The 2000-2009 years carry the paper's result. The futures result agrees with
that: no edge in 2010-2018, some in 2019-2022, where the synchronised β is again about −2.5.

**The pre-registered tradable construction differs from the paper in timing.** The GSW row usable at
t is about 14 days old, while the foreign yields are 1 day old.

- The regression pairs a US change from about two to three weeks earlier with a foreign yield measured
  after it. Weekly US and foreign changes are strongly correlated, so part of the co-movement enters
  as "prediction".
- On 2000-2019 the tradable construction gives β̂ −4.03, NW(52) t −4.17 and R² 2.9%. That is
  4 times the synchronised R².
- This is not a look-ahead in the trading rule: every input is usable at t, and the causality check
  confirms it. But the regression predicts a stale GSW change, while the position earns next week's
  futures return.
- The inflated β̂ mainly shrinks the weight of the intercept term in w, so H1's weights are close to
  −sign(β̂) × the expanding z of S plus a drift bias.

## (d) Data problems

1. **GSW timing.** `available_at` is the observation date + 10 weekdays (14 calendar days) for every
   row. That is conservative relative to the Fed's weekly posting, but it makes the US leg of the
   spread two weeks staler than the foreign leg (section c). Rows with missing parameters appear on
   US holidays and are skipped.
2. **Yield conventions.** GSW and the Bundesbank and BoE series are zero-coupon yields, with
   compounding conventions that may differ by a few bp. The JGB series is a MOF par yield, which the
   pre-registration acknowledges; the paper says it used zeros. Both are close to level shifts and
   matter little for a regression on S's variation.
3. **GDP.** Annual current-USD GDP lagged two years differs from the paper's quarterly PPP lagged two
   quarters. Our average weights over 2000-2019 are about DE 0.29, UK 0.23, JP 0.48, so the JPN weight
   is higher. Exchange-rate swings move the weights; for example, JPN falls from 0.58 (2002) to
   0.41 (2016).
4. **JGB gaps.** The longest JGB gap is 11 days (2019 Golden Week). The largest foreign age at a
   decision is 7 days.
5. **First session.** 2010-06-07, the extract's first session, has no ZN mark, so the grid starts on
   2010-06-08.
6. **Holiday sessions.** 97 sessions have no mark on any root (holidays and early closes). Returns
   skip them inside one contract.
7. **Non-Friday decisions.** 37 decisions are not Fridays (holiday weeks); all are listed in
   `results.json`.
8. **ZN proxy check.** The weekly ZN yield-change proxy correlates 0.99 with the weekly change of
   the GSW 7-year zero (slope 0.99) over the scored weeks. Yearly sums differ by futures carry and
   roll, as expected.
9. **No 10:00 calendar.** There is no 10:00 release calendar before 2025 in `configs/` (see the
   deviation in section a).

## (e) What I would change in round 2

Round 2 does not apply while both studies reject; these are for a follow-up registration.

1. **Synchronise the US leg.** Use a US 10-year known at t with the same 1-day lag as the foreign
   yields, for example the ZN 15:00 mark converted to yield, or H.15 / Treasury par yields usable the
   next day. Regress the next week's ZN futures return itself, so the forecast targets the traded
   horizon.
2. **Drop the intercept from the weight.** Use α̂ = 0 or demean Δy. In H1 the intercept is a hidden
   drift bet, and its yield-level correlation of 0.65-0.78 overlaps with CYCLE-1.
3. **Use the persistence.** The spread is very persistent (AR(1) about 0.98), and the paper's R²
   rises with horizon (1, 4 and 12 weeks in Table 7). A 4- to 12-week hold would cut costs and
   better match the slow mechanism.
4. **Condition on overnight variance.** Try the paper's interaction with overnight variance (their
   Table 6) as a conditioner, declared before scoring.
5. **Expect low power.** Development holds about one spread cycle, and the synchronised β̂ there is
   −0.7 (t −0.9). Even a correct design would likely fail a t ≥ 1.5 gate on 2010-2018. The question
   is better asked as an L0 note, or with the 2000-2009 cash history as development.

## (f) In plain language

The idea is that when US 10-year yields are much higher than German, British and Japanese ones,
foreign money flows into Treasuries and pushes US yields down the following week. The paper's
statistical result shows up in our data over 2000-2019, but it is weak in 2010-2018, the years we use
to judge the rule. Trading 10-year futures on this forecast each Friday made essentially nothing in
2010-2018 after costs: about −USD 255 a week at USD 3k DV01. It made money in 2019-2022, about
+USD 2,100 a week, but the rule needed to pass the first period. The signal behaves mostly like
"buy bonds when US yields are high against their own history". It also mixes a two-week-old US yield
with one-day-old foreign yields, which makes its forecasting model look stronger than it can trade.
Verdict: rejected.
