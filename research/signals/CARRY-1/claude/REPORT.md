# CARRY-1 round 1: Claude's study

Run by a Claude agent with fresh context (independent of the other CARRY-1 studies); text saved verbatim by the orchestrator.

All P&L figures are weekly, in yield bp per USD 3k DV01 per leg, summed over the two legs. Desk-cost results are at USD 3k DV01 per order only.

## (a) What I did, and every deviation

**Data.** I read data only through `ustalpha.studies.carry1`: the ZT, ZF, ZN and ZB 1-minute bars, `gsw()`, `effr()`, `rolls.parquet`, the instrument definitions (for tick sizes) and `desk_cost.toml`.

**Marks.** A contract's 15:00 mark is the close of the last 1-minute bar that starts at or before 14:59 New York on the session's own calendar day.

**Grid and rolls.**
- The grid is every session where all four roots have a mark for the extract's front contract: 3,236 sessions.
- The contract held from one grid session to the next is the front at the next session. When the front changes, the earlier session is the roll session (the session before the switch).
- Each interval uses one contract, so no return crosses a roll. Each root rolls 50 times.
- Leg returns are price return × 10⁴ / duration, with durations ZT 1.9, ZF 4.1, ZN 6.3 and ZB 13.5.

**Signal.**
- I use the pre-registered formula `carry(T) = 100·[h(y(T) − r) + (T − h)(y(T) − y(T − h))]/T`, with h = 1/12.
- y comes from `zero_yield` on the latest GSW row that has complete parameters and `available_at` at or before 15:00 New York on the decision day.
- r is the latest EFFR whose next Federal Reserve business day is on or before the decision date (pandas' US federal holiday calendar).
- C = carry(7.0) − carry(1.9). Hold the flattener when C > 0, otherwise the steepener.
- The oldest GSW row used at any decision was 15 days old; the oldest EFFR was 2 days old.

**Costs.**
- Desk cost per order at USD 3k DV01. A sign change is 2 orders per leg, and so is a roll.
- The stress charges each order half of (one tick + USD 2.50 per contract), at the held contract's mark price. Ticks come from the contract definitions; the ZT tick halves in 2019.

**Statistics.** Every statistic in section 3 is computed for development and validation separately. The Newey-West lag is 5 in development and 4 in validation. Other parts:
- the static steepener benchmark;
- the six secondary tests (development only, one-sided p, Holm);
- the deflated Sharpe over my 7 trials.

**Checks.**
- *Causality:* at each of 742 cutoffs (every weekly and month-end decision), I replaced every unusable GSW row, every unusable EFFR value and every later futures mark with random values. All 7 variants' weights up to the cutoff were unchanged (1,517,749 comparisons).
- *Week accounting:* 656 decision weeks = 655 scored + 1 listed. The listed week is 2022-12-30, which has no later mark in the extract. For H1: 1 entry + 31 sign changes + 624 holds = 656. The script asserts that every ISO week has a decision.

**Deviations and choices the pre-registration leaves open:**
1. **Decision day:** the last grid session of each ISO week. The 2018-08-05 phantom session (one bar, at 17:59) has no mark, so it is not in the grid. 16 decision days are not Fridays because of holidays, plus 2014-10-02 (the vendor gap on 2014-10-03).
2. **Early-close days:** the "15:00 mark" is the session's last bar. 23 decision days are marked before 14:00 New York; they are listed in `results.json`.
3. **Sign change on a roll session:** I charge |w_old| + |w_new| orders, which is 2 per leg rather than 4. This happened once, on one leg.
4. **Opening and closing the book:** the opening order per leg is charged at 2010-06-11. The final close at the 2022-12-30 mark is charged to the last scored week. The book runs continuously across the development/validation boundary, and each week belongs to the window of its decision date.
5. **Expanding statistics** (S2 mean, S6 standard deviation, the z column in `weeks.csv`) use strictly earlier weekly C values. They include a 519-week warm-up from 2000-07, where the extract's EFFR starts, using the last Fed business day of each week. S3 (carry1-12) averages the 12 latest month-end C values dated on or before the decision, also using the warm-up. The pre-registration does not say where the expanding history starts.
6. **S1 (monthly):** it opens at the first weekly decision, then rebalances at each month's last grid session. It is scored on the H1 weekly grid.
7. **S6 cost:** a rebalance trades |Δw| units per leg and a roll trades |w_old| + |w_new|. Each unit costs one USD 3k order, so opening and closing a weight w costs |w| round trips.
8. **The Δ10y correlation** uses the change in the GSW 10-year zero by observation date. It is descriptive and ex post. The extract's rows stop at 2022-12-16, so it covers 439 of 447 development weeks and 202 of 208 validation weeks.
9. **USD per day** is USD per week divided by mean sessions per week (4.92 in development, 4.96 in validation).

## (b) Results and kill verdicts

**H1 (2s10s, weekly sign of C):**

| | development | validation |
|---|---|---|
| weeks / sign changes / share in flattener | 447 / 18 / 44.3% | 208 / 13 / 63.6% |
| gross, bp/week (t) | −0.022 (−0.07) | −0.688 (−1.51) |
| **desk net, bp/week (t)** | **−0.033 (−0.10)** | **−0.701 (−1.53)** |
| Sharpe / hit rate | −0.03 / 48.1% | −0.73 / 51.0% |
| stress net, bp/week (t) | −0.41 (−1.12) | −1.40 (−2.35) |
| best / worst week, bp | +25.6 / −30.3 | +20.5 / −32.9 |
| mean without best / without worst | −0.09 / +0.04 | −0.80 / −0.55 |
| leave-one-out t range | −0.29 .. 0.11 | −1.82 .. −1.27 |
| USD per week / per day | −98 / −20 | −2,103 / −424 |
| correlation with static steepener / with Δ10y | −0.37 / −0.33 | 0.18 / −0.04 |

**By year** (net bp per week, t, share in flattener):

| year | net bp/week | t | flattener |
|---|---|---|---|
| 2010 | +0.24 | 0.14 | 97% |
| 2011 | +1.16 | 0.88 | 85% |
| 2012 | +0.78 | 0.87 | 100% |
| 2013 | −1.02 | −0.91 | 100% |
| 2014 | −0.47 | −0.69 | 33% |
| 2015 | +0.01 | 0.02 | 0% |
| 2016 | +0.26 | 0.31 | 2% |
| 2017 | −0.87 | −1.76 | 6% |
| 2018 | −0.28 | −0.52 | 0% |
| 2019 | +0.46 | 1.05 | 92% |
| 2020 | −1.14 | −1.33 | 85% |
| 2021 | −0.39 | −0.39 | 71% |
| 2022 | −1.75 | −1.59 | 4% |

**Static steepener and H1 minus static:**

| | development | validation |
|---|---|---|
| static steepener net, bp/week (t) | −0.48 (−1.51) | −0.43 (−0.98) |
| static steepener Sharpe | −0.50 | −0.45 |
| H1 minus static, bp/week (t) | +0.45 (0.84) | −0.27 (−0.43) |
| H1 minus static, USD per week | +1,339 | −804 |

H1 beat the static steepener in development only because 2s10s flattened from 2010 to 2018. The deflated Sharpe of H1 in development is 0.29.

**Kill criteria:**
1. Development: mean net ≤ 0 and t < 1.5 → **reject**.
2. Validation: mean net ≤ 0 → **reject**.
3. Holdout: not run.

**Secondary tests** (development, desk net, one-sided Holm over 6):

| test | net bp/week | t | Holm p | note |
|---|---|---|---|---|
| S1 monthly | −0.133 | −0.42 | 1.00 | |
| S2 sign vs expanding mean | −0.064 | −0.20 | 1.00 | |
| S3 carry1-12 | +0.020 | 0.06 | 1.00 | |
| S4 5s30s | +0.054 | 0.21 | 1.00 | always a steepener, so identical to the static 5s30s |
| S5 funding = GSW 1-month yield | +0.200 | 0.63 | 1.00 | minus static: +0.68, t 1.26 |
| S6 scaled | −0.040 | −0.19 | 1.00 | mean \|w\| 0.57 |

## (c) Comparison with Koijen et al.

- **Timing edge:** the paper's US timing Sharpe against the expanding mean is 0.31. Ours is −0.03 for H1 and −0.07 for S2 in development, and −0.73 for H1 in validation. That is consistent with no timing edge; the test was underpowered even at the paper's Sharpe.
- **Carry1-12** helped in the paper's US cross-section (Sharpe 0.78 against 0.68). Here S3 is flat.
- **Expectation 6 was wrong.** H1 was not mostly a steepener: it held the flattener in 44% of development weeks and 64% of validation weeks.
  - When the policy rate is near zero (2010–13 and 2019–21), the 7-year carries more per DV01, so C > 0.
  - Once hikes are priced into the 2-year (2014–18 and 2022), C < 0.
  - So the sign of C mostly tells us whether the Fed is at zero. It is not the paper's static tilt.
  - Our long leg is a 7-year (the ZN cheapest-to-deliver proxy), not the paper's 10-year.
- **Funding choice matters**, as Beekhuizen et al. found. Using the curve's own 1-month yield (S5) flips the sign in 37 of 447 development weeks and lifts development net to +0.20 bp a week, still insignificant.
- **What we trade:** our returns are from real futures, with fixed cheapest-to-deliver maturities and durations, not the paper's synthetic bonds.

## (d) Data problems

- **Vendor gap on 2020-02-27/28.** It is not in `quality.csv` and affects all four roots. The ZN front has no bars 13:20–16:30 New York on 02-27 or 09:00–15:00 on 02-28. The 2020-02-28 decision is therefore marked at 08:59. This moves P&L between two weeks but not the total. It should be added to `quality.csv`.
- **2014-10-03** has no records, so that week's decision is on 2014-10-02. The **2018-08-05** phantom one-bar session was dropped from the grid.
- **Bars before 2015-11** (exchange data format MDP 2) can contain spread-leg prints; I did not filter for them.
- **GSW:** the 10-weekday availability lag is an estimate, and the file is the current vintage, so later revisions are a residual look-ahead risk.
- **EFFR:** the 2016 methodology change is not adjusted for.
- **No CTD, repo or delivery-option data:** cheapest-to-deliver maturities and durations are fixed proxies.

## (e) Round-2 changes

These would be declared before scoring, with at most ten variants.
1. **Futures-implied carry** for each leg, from the front-versus-second calendar spread (both contracts are in the extract). It is closest to the paper's definition and needs no maturity proxy or funding choice.
2. **Regime split:** report H1 conditioned on whether the policy rate is at zero, to see whether C adds anything beyond that.
3. **No-trade band:** keep the current position while |C| is below one expanding standard deviation; also try it combined with monthly decisions.
4. **Maturity-proxy robustness:** ZN at 6.5 and 7.5 years, ZT at 1.75 and 2.0 years, reported as robustness rather than new trials.
5. **Fix the 2020-02-28 mark** and log the gap in `quality.csv`.

## (f) Plain language

The idea was to tilt a 2-year against 10-year Treasury futures trade toward whichever side pays more for waiting. After the desk's costs it made about nothing from 2010 to 2018 and lost money from 2019 to 2022. The rule turned out to be mostly a bet on whether the Fed was at zero rates, not a steady tilt. None of the six alternative versions worked either, so the signal is rejected.
