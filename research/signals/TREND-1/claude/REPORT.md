# TREND-1 round 1: Claude's independent study

Run `claude-r1-20261207`, code `study.py` (sha256 in `results.json`). Data: the TREND-1 extract
(sessions 2010-06-07..2022-12-30). Every number is per unit of USD 3k DV01, in yield bp a session
(USD = bp x 3,000), at the decision cost `desk-v1` with USD 3k DV01 per order, unless it says
otherwise. NW t uses lag 10 (lag 20 is in `results.json`).

**Verdict: reject.** Kill criteria 1 (development) and 2 (alpha against always-long) fail. In
development (mid-2011..2018) the rule earned nothing: net +0.005 bp a day, t 0.04, Sharpe 0.01.
Validation (2019-2022) is positive: +0.35 bp a day, t 1.73, Sharpe 0.86, and +0.29 bp a day
without 2022. But the pre-registration makes development the gate, and the trend edge never showed
up there.

## (a) What I did, and every deviation

Pipeline, as pre-registered:

- **Marks and fills.** Mark = close of the 14:59 New York bar. Fallback: the last 14:00-14:59 bar
  of the same session and contract, used 0 times for ZN and 6 for TN. Fill = close of the 15:00
  bar.
- **Held contract and rolls.** The held contract is `rolls()` `front_id` of the next session, so
  the position rolls at the 15:00 fill of the session before the front changes. Every return uses
  one contract at both ends: `r = (P_t / P_t' - 1) x 1e4 / D`, with ZN D = 6.3 and TN D = 8.0.
  t' is the previous valid session.
- **Missing marks.** A session without a mark is skipped and the next return spans it. ZN has 96
  such sessions in 3,238 (holidays, early closes and three vendor gaps, see (d)). The counts by
  year are in `results.json` `data`.
- **Volatility.** EWMA sd of r with span 36 (returns <= t), floored at 0.5 x its trailing
  252-session median.
- **Forecast.** Four EWMACs on `X = cumsum r` (span convention, `adjust=False`), each divided by
  sigma, scaled by a development k, capped at +-2. `F = 1.2 x mean`, capped at +-2.
- **Position.** `F x sigma_ref / sigma`, capped at +-3 units, with a 0.5-unit buffer. The first 256
  sessions are flat.
- **Execution and cost.** Fill at 15:00 on the decision session. Desk cost is |Delta w| x the 3k
  order cost. Stress: one tick + USD 2.50 per contract per round trip.
- **Frozen scalars (ZN development).** k = 0.690, 0.487, 0.323, 0.198 for 8/32, 16/64, 32/128 and
  64/256. sigma_ref = 4.39 bp. TN sigma_ref = 4.63 bp: ZN's value times the ratio of median sigma
  over 2016-01-11..2018-12-31, so TN fits nothing of its own.
- **Causality self-check.** I multiplied every price after the 15:00 fill of a cut session by
  random factors and re-ran the pipeline. Cuts: six for ZN (2012-03-14 .. 2022-06-14) and three
  for TN. Forecasts and positions up to each cut were identical (max abs difference 0). Positions
  after the cut changed, so the corruption reached the pipeline. The check is in `results.json`
  `causality_self_check`.

Deviations and choices the pre-registration left open:

1. **Scalar fit sessions.** k_fs and sigma_ref are fitted on development sessions after the
   256-session warm-up (2011-06-15..2018-12-31). This keeps out the EMA start-up, when the 256-span
   EMA is not yet formed.
2. **Statistics window.** Statistics start after the warm-up. ZN P&L counts from 2011-06-15 (1,886
   development and 999 validation sessions). TN counts from 2017-01-19 (487 development and 997
   validation sessions). The 2010-15 regime row therefore starts mid-2011.
3. **EWMA sd.** I used pandas `ewm(span=36, adjust=False).std()`: demeaned by the EW mean and
   bias-corrected. The pre-registration does not say whether to demean.
4. **Roll cost.** A roll is costed as |w_prev| in the old contract plus |w_new| in the new one.
   That is the actual orders, and equals 2|w| when the position does not change. The literal
   "2|w| + |Delta w|" is reported as `net_literal_roll_cost` and agrees to four decimals.
5. **Sessions without a fill.** A session with a mark but no 15:00 bar computes the forecast and
   does not trade (ZN 0, TN 7, ZT 6, UB 5, ZF 2). A planned roll whose session lacks a mark or fill
   for either contract moves to the latest earlier session that has both (ZN 6 of 50, TN 3 of 28).
6. **Breadth scaling (S5).** ZT, ZF, ZB and UB use ZN's k and ZN's sigma_ref times the
   development median-sigma ratio, the same rule as TN. The equal-risk average scales each root's
   P&L by sigma_ref(ZN) / sigma_ref(root), then averages the roots that are live that session.
7. **Donchian (S3).** The rule reads the daily marks of X (no intraday highs or lows): long above
   the prior 20 (55) marks' max, short below their min. Exit at the prior 10 (20) marks' opposite
   extreme. One unit, same clock, warm-up and cost.
8. **Confirmation (S6).** The target is used only when sign(F) is the same and nonzero on t-4..t.
   Otherwise there is no trade and the position is held.
9. **Long-only (S4).** max(F, 0) goes through the same sizing and buffer.
10. **Secondary p-values.** One-sided normal p from the development net NW t. S2 (four speeds) and
    S3 (two Donchians) take the Bonferroni-adjusted minimum p of their variants. S5 is tested on
    the equal-risk average (the roots are reported). Holm runs across the six. A Holm over all 14
    variants is a sensitivity.
11. **Alpha.** H1 daily net is regressed on always-long daily gross (the same fill-to-fill,
    within-contract ZN return), with NW (Bartlett) standard errors.
12. **Small definitions.** "Hit rate of 20-session holds" = the share of non-overlapping 20-session
    blocks with positive net. Sharpe = mean / sd x sqrt(252). "Flat" counts exact zeros: the buffer
    often leaves a tiny position, such as -0.005 units in late 2015.

## (b) Results and verdict on each kill criterion

**H1, ZN** (`results.json` `H1_zn`)

| | development | validation | validation without 2022 |
|---|---|---|---|
| sessions | 1,886 | 999 | 749 |
| net bp/day (USD/day) | +0.0052 (15) | +0.347 (1,042) | +0.286 (858) |
| gross bp/day | +0.0072 | +0.349 | +0.288 |
| NW t net (lag 10 / 20) | 0.04 / 0.04 | 1.73 / 1.73 | 1.30 / 1.28 |
| Sharpe (annual, net) | 0.01 | 0.86 | 0.77 |
| stress net bp/day (t) | -0.0014 (-0.01) | +0.342 (1.70) | +0.280 (1.28) |
| share long / short | 67% / 33% | 56% / 44% | 75% / 25% |
| mean abs position (units) | 1.00 | 1.11 | 1.20 |
| turnover, units/yr (+ roll units/yr) | 11.5 (+7.6) | 7.4 (+8.9) | 8.2 (+9.6) |
| cost share of gross | 0.29 | 0.005 | 0.007 |
| hit rate, 20-session holds | 0.41 | 0.49 | 0.43 |
| max drawdown, bp | 252 | 91 | 80 |
| worst 20 sessions, bp | -73 | -68 | -50 |
| alpha vs always-long bp/day (NW t) | -0.051 (-0.46) | +0.339 (1.66) | n/a |
| beta to always-long (t) | +0.43 (4.4) | -0.09 (-0.5) | n/a |

The benchmark, always-long ZN (rolls only), made +0.132 bp a day in development (t 1.29, Sharpe
0.45) and -0.094 in validation (t -0.53, Sharpe -0.26).

By year, net bp a day (development): 2011H2 +0.92, 2012 -0.17, 2013 -0.04, 2014 -0.18,
2015 -0.18, 2016 +0.12, 2017 -0.28, 2018 +0.26. Validation: 2019 +0.43, 2020 +0.44, 2021 -0.01,
2022 +0.53.

Regimes (net bp a day, t): 2010-15 -0.015 (-0.10); 2016-18 +0.035 (0.19); 2019-21 +0.286 (1.30);
2022 +0.531 (1.16).

Long and short sessions apart, development: long +0.001 (t 0.01), short +0.013 (t 0.06).
Validation: long +0.354 (t 1.29), short +0.339 (t 1.15).

**Kill criteria**

| # | criterion | value | verdict |
|---|---|---|---|
| 1 | development net > 0 and NW t >= 1.0 | +0.0052 bp/day, t 0.04 | **reject** |
| 2 | development alpha vs always-long > 0 | -0.051 bp/day (t -0.46) | **reject** |
| 3 | validation net > 0, and > 0 without 2022 | +0.347; +0.286 | pass |
| 4 | no calendar year > half of dev+val net | largest share 0.37 (2022) | pass |

Verdict: **reject** (criteria 1 and 2).

The book's sleeve bar, a pooled dev+val NW t >= 1.0, would read 1.18 (mean +0.124 bp a day,
Sharpe 0.34). The pre-registration gates on development first, though. The pooled figure comes
entirely from validation: development alone is zero, and its gross loads on the long-bond premium
(beta 0.43, negative alpha).

**Concentration** (2c). The dev+val total is 357 bp: 9.7 bp from development and 347 bp from
validation.

- Best day: 9.5% of the total. Best month: 2020-03, 24%. Largest year: 2022, 37%.
- Without the best 1% of days (29), the dev+val mean is -0.105 bp a day (t -0.32).
- Validation alone without its best 10 days: +0.098 bp a day (t 0.16).
- Leave-one-year-out, development: dropping 2011 turns the mean to -0.067 bp a day. Every other
  single year leaves it between -0.034 and +0.048.

**Execution one session later** (2c). ZN: development +0.007 (t 0.06), validation +0.355
(t 1.78). TN: development -0.141 (t -0.65), validation +0.334 (t 1.49). Timing does not matter at
this speed.

**Impulse path** (2c, `fig_impulse.png`). Events are H1 forecast sign changes: 38 in development
and 7 in validation.

- Before the flip, price moved against the new sign (about -11 bp at -20 sessions), then reversed
  into the flip (that reversal is what flips the slow blend).
- After the flip, development shows +2.4 bp at +20 sessions (band -5.4..+10.3) and fades to -1.5
  bp at +60. That is no continuation.
- Validation reaches +8 bp at +60, but the band is wide (-38..+55) with only seven events.
- Events overlap, so the bands are too narrow.

**TN (UXY), S1.** TN is live from 2017-01-19, so its development is only 2017-2018.

- Development: net -0.054 bp a day (t -0.25, Sharpe -0.18), alpha vs always-long TN -0.047
  (t -0.24).
- Validation: +0.361 (t 1.61, Sharpe 0.85; USD 1,083 a day); +0.362 without 2022 (t 1.35).
- Stress net: development -0.059, validation +0.357.
- By year: 2017 -0.30, 2018 +0.18; 2019 +0.63, 2020 +0.39, 2021 +0.07, 2022 +0.36.

**Secondary family** (development, Holm across six; `results.json` `secondary_family`)

| test | dev net bp/day (t) | raw p | Holm p | val net (t) |
|---|---|---|---|---|
| S1 TN | -0.054 (-0.25) | 0.60 | 1.00 | +0.361 (1.61) |
| S2 speeds (min of 4, Bonferroni) | 8/32 -0.011 (-0.09); 16/64 +0.010 (0.08); 32/128 +0.048 (0.42); 64/256 +0.021 (0.19) | 1.00 | 1.00 | +0.27 / +0.34 / +0.33 / +0.12 |
| S3 Donchian (min of 2) | 20/10 -0.048 (-0.53); 55/20 -0.031 (-0.37) | 1.00 | 1.00 | +0.08 / +0.15 |
| S4 long-only | +0.002 (0.02) | 0.49 | 1.00 | +0.192 (1.24) |
| S5 equal-risk breadth | +0.006 (0.06); ZT -0.028, ZF -0.013, ZB +0.066, UB +0.022 | 0.48 | 1.00 | +0.344 (1.81) |
| S6 confirm 5 | +0.008 (0.07) | 0.47 | 1.00 | +0.349 (1.73) |

No secondary is close in development: every Holm p is 1.00, and so is every p in the 14-variant
sensitivity. The pattern is the same everywhere: zero in 2011-2018 and positive in 2019-2022, on
every root and every speed. That is one regime fact, not 14 confirmations.

**Gross register** (2c; also `trials.jsonl` `gross_bp_per_day`). H1 development gross is +0.0072
bp a day (t 0.06), 3.5 times the cost. Validation gross is +0.349 (t 1.74), about 200 times the
cost. Cost is not what kills this rule: the gross is zero in development.

**Exposure** (2c). The positions are outright ZN and TN, so the P&L is the level. There is no pair
to strip.

## (c) Comparison with Moskowitz-Ooi-Pedersen and Hurst-Ooi-Pedersen

**Moskowitz, Ooi and Pedersen (2012).** "Time series momentum", JFE 104(2), 228-250
(doi:10.1016/j.jfineco.2011.11.003). The paper finds a 12-month own-return sign that predicts the
next month in every asset class over 1985-2009, with bond futures among the clearest.

**Hurst, Ooi and Pedersen (2017).** "A Century of Evidence on Trend-Following Investing", Journal
of Portfolio Management 44(1) (doi:10.3905/jpm.2017.44.1.015). The paper extends trend's success
back to 1880 for a diversified multi-speed (1, 3, 12-month) portfolio, and notes weaker results
after the global financial crisis.

The DOIs are as I recall them; I did not re-verify them in this offline run.

Our development window, mid-2011..2018, falls after both papers' main samples:

- The per-asset bond-trend edge they report, a Sharpe of about 0.3-0.7 gross by the
  pre-registration's reading, is absent here: ZN Sharpe 0.01 gross, ZB 0.24, UB 0.09, ZF -0.05,
  ZT -0.17.
- What remains in 2011-2018 is the long-bond premium. The H1 beta to always-long is 0.43 and the
  alpha is negative.
- This agrees with the counter-evidence named in the pre-registration: Huang, Li, Wang and Zhou
  (JFE 2020, "Time series momentum: Is it there?"), our TSM-1 rejection, and Gemini DR#29.
- 2019-2022 behaves like the papers' trend periods. Validation Sharpe is about 0.85 on ZN and TN,
  and about 1.0 on the equal-risk six-root average. Both large trends (the 2019-20 rally and the
  2022 sell-off) were captured.

The literature's diversified-portfolio Sharpe comes from about 60 markets across asset classes.
One bond future, or six highly correlated ones, cannot reproduce that breadth.

## (d) Data problems

1. **Vendor gaps.** No 14:00-15:00 bars on 2020-02-27 and 2020-02-28: ZN has bars only before
   17:00 of the prior evening for 02-28, in the middle of the COVID sell-off. Also 2020-06-30 and
   a one-bar Sunday session (2018-08-05). All are skipped as no-mark sessions, and the next return
   spans them. Other skips are US holidays and early closes, 7-11 a year.
2. **2010-06-07** is in the bars but not in `rolls()`. It takes the first row's front (ZNU0). It
   falls in the warm-up, so nothing depends on it.
3. **Old TN.** `rolls()` carries TN from 2010-10-26, the older contract. The 256 roll rows and all
   bars before 2016-01-11 are dropped, as the brief says.
4. **Roll timing.** `rolls()` ranks contracts by session volume. Its front matches the top-volume
   contract of the same session 96% of the time and of the previous session 97%. On 44 of 50 ZN
   roll sessions (25 of 28 TN) the new contract had already out-traded the old by 15:00. On the
   rest, the roll date uses volume from later in the session. That is a small look-ahead in which
   contract carries the return, not in its sign or size. It is reported in `roll_timing_check` and
   left as the brief prescribes.
5. **Ticks, measured from the data.** The test was the coarsest grid holding at least 99% of the
   front-session closes. Deferred months print spread-implied prices on finer grids, so only front
   sessions are read.
   - ZN and TN 1/64, ZF 1/128, ZB and UB 1/32.
   - ZT 1/128 through 2018-11-28 and 1/256 from the contract that became front on 2018-11-29.
   - `ustalpha.units` lists ZT at 1/256 for all dates, so a ZT stress cost before 2019 that uses
     the library value is half a tick too low.
   - This only affects the S5 ZT stress number.
6. **Mark fallback and missing fills.** The mark fallback was used 6 times on TN and once on UB.
   A few valid sessions have no 15:00 bar for the held contract: TN 7, ZT 6, UB 5, ZF 2. Those
   sessions do not trade.

## (e) What I would change in round 2

- **No rescue round on the same question.** Every speed, breakout and root is zero in development
  and positive in validation. Choosing among them on validation would be fitting the 2019-22
  regime. Round 2 would only confirm the implementation: Codex comparison, and Grok and
  Antigravity red team.
- **If trend is wanted as a crisis diversifier,** that is a different question with a different
  test. Payoff in sell-offs, correlation with EOM-1 and the other sleeves, and drawdown cost would
  be judged in the book, not by stand-alone net t. It needs its own pre-registration. Development
  says it costs nothing on average (gross about 0) but carries a 252 bp drawdown per unit.
- **Library fixes.** Make the ZT tick date-dependent in `ustalpha.units`. Make the extract's roll
  table use volume up to 15:00 of the decision session.
- **Possible new signals, each needing its own pre-registration:**
  - trend in the expected policy path (SR3 or ZQ implied rates) as the input for ZN;
  - trend blended with carry (Carver), where the carry leg would supply the premium that trend
    alone lacks in 2011-2018.

## (f) In plain words

We tested a standard trend-following rule on 10-year Treasury futures: buy when prices have been
rising, sell when they have been falling, sized so the risk stays steady.

- From mid-2011 to 2018, the period we use to judge it, the rule made almost exactly nothing: about
  USD 15 a day on USD 3k of risk per basis point. Simply holding the bond made more.
- From 2019 to 2022 it did well, about USD 1,000 a day. It caught the 2019-20 rally and the 2022
  crash.
- One good stretch after a flat one is what a lucky regime looks like, and our rules fixed in
  advance say a signal must earn in the first period. So TREND-1 is rejected.
- The Ultra 10-year (UXY) version behaves the same way: slightly negative in 2017-18 and good
  in 2019-22.
