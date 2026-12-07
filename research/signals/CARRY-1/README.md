# CARRY-1 · Treasury curve carry in futures (DV01-neutral 2s10s): pre-registration

Written by Claude on 2026-12-03, before any futures return or carry value was computed by this
project for this purpose (only the GSW file's coverage and formula checks in
`research/data_reports/gsw_curve.md` were looked at). Changes after this point go under
"Amendments" with a date and a reason; the original text stays.

Category: Curve and relative value › Carry (book D/E: weeks).

```
name / family / version: CARRY-1 / curve.carry_rolldown / v1
lineage:        Koijen, Moskowitz, Pedersen and Vrugt, "Carry", JFE 127(2), 2018 (US Treasury
                maturity carry Sharpe 0.68 1971-2012, mostly a static tilt; timing vs the running
                mean 0.31; global 10y-2y slope 1.03); Brooks and Moskowitz, "Yield Curve Premia"
                (2017 working paper). Notes: research/lit/carry1_koijen_et_al_2018.md. Proposal:
                research/signals/QUEUE_proposal_2026-12-03.md section 15.
mechanism:      Carry is the return if the curve does not move: yield over funding plus roll-down.
                Term premia and slow capital leave part of it unarbitraged; a DV01-neutral slope
                position earns the difference in carry between its legs.
question:       Does holding the 2s10s futures slope in the direction of its one-month carry earn
                money after the desk's cost, out of sample, beyond a static steepener?
target:         H1 (decides). Weekly P&L in yield bp per USD 3k DV01 per leg, and USD.
inputs+latency: Fed GSW curve (`ustalpha.data.gsw`; a row is usable from its `available_at`, 10
                weekdays after its date, conservative); EFFR (FRED; a value is usable from the next
                New York business day); ZT and ZN 1-minute bars (15:00 New York marks).
universe/time:  weeks 2010-06 .. 2026-11.
landing shape:  book D/E, one decision a week, always in the market.
kill criteria:  section 7, fixed now.
```

## 1. Definitions

1. **Leg carry** (per unit DV01, yield bp over one month, h = 1/12): for maturity T,
   `carry(T) = 100·[h·(y(T) − r) + (T − h)·(y(T) − y(T − h))]/T`, with y the GSW zero yield (percent,
   continuously compounded, from the Svensson parameters of the latest usable row) and r the latest
   usable EFFR (percent). This is `carry_rolldown_bp` with EFFR in place of y(h) as the funding rate.
2. **Contract maturities** (fixed proxies for the cheapest-to-deliver; no CTD data): ZT 1.9 years,
   ZN 7.0 years. DV01 conversion of futures returns uses the project's fixed durations (ZT 1.9, ZN
   6.3), as in CRV-1.
3. **Slope carry** `C = carry(7.0) − carry(1.9)`: positive means the 10-year leg carries more per
   DV01, i.e. the **flattener** (long ZN DV01, short ZT DV01) has positive carry.
4. **H1.** At 15:00 New York on the last trading day of each week: hold the flattener when C > 0 and
   the steepener when C ≤ 0, USD 3k DV01 per leg, until the next decision. Trade only when the sign
   changes. Positions are in each root's front contract (the extract's volume front) and roll at
   15:00 on the last session before the extract's front switches (VOL-1 lesson: the old contract has
   no bars on the switch day).
5. **P&L.** Weekly, 15:00 to 15:00: flattener = r_ZN − r_ZT, steepener = r_ZT − r_ZN, where r is the
   leg's price return in yield bp (price return × 10⁴ / duration).
6. **Costs (decision).** The desk's all-in cost per order at USD 3k DV01, per leg: a sign change is
   two orders per leg (close and open), a roll is two orders per leg. **Stress:** one tick + USD 2.50
   per contract per round trip per leg.

## 2. Windows (`configs/holdouts.toml`, `[carry1]`; by decision date)

| window | dates | use |
|---|---|---|
| development | 2010-06-07 .. 2018-12-31 | design |
| validation | 2019-01-01 .. 2022-12-31 | confirm |
| holdout | 2023-01-01 .. 2026-11-20 | run once, by Claude |

The study extract removes every futures bar after 2022-12-31, every GSW row with `available_at` after
2022-12-31 23:59 UTC and every EFFR value after 2022-12-31. A position open at the last validation
decision is closed at its next 15:00 mark inside the extract (or dropped and listed if none).
**What the holdout is not blind to:** CRV-1 declared the same window but never ran it; the SEAS-1,
EOM-1, FOMC-1 and VOL-1-adjacent holdout runs read some 2023-2026 single-contract ZN prices; no
curve-carry or 2s10s statistic of 2023-2026 was ever computed by this project.

## 3. Statistics

Per window: weeks, sign changes, share of weeks in the flattener, mean weekly gross and net (bp),
NW t (lag max(floor(4(T/100)^(2/9)), 2)), annualised Sharpe, hit rate, worst and best week and the
mean without each, stress, USD per week and per day at USD 3k DV01 per leg; by year; the correlation
of H1's weekly net with (a) the static steepener and (b) the weekly change in the 10-year yield.

**Benchmark (reported, not a test).** The static steepener (always long ZT DV01, short ZN DV01, rolls
only) over the same weeks. The question is whether H1 beats it, not only zero.

## 4. Power, written down now

About 440 development weeks. A DV01-neutral 2s10s moves about 4-5 bp a week (standard deviation).
t ≥ 1.5 in development needs a mean of about 0.3 bp a week (Sharpe about 0.5 a year). The paper's US
timing evidence (Sharpe 0.31) implies t ≈ 0.9 over 8.5 years: the test is underpowered, and a pass
would need the effect to be stronger than the paper's US timing result.

## 5. Secondary family (development only; every variant counted; Holm)

1. Monthly decisions (last trading day of the month) instead of weekly.
2. Sign relative to the expanding mean of C (timing, Koijen et al. Table 6) instead of zero.
3. C averaged over the last 12 monthly values (carry1-12).
4. 5s30s: ZF (maturity proxy 4.2 years) against ZB (17 years), durations 4.1 and 13.5.
5. Funding r = GSW y(1/12) (the curve's own one-month yield) instead of EFFR.
6. Position scaled by C over its expanding standard deviation, clipped at ±1 (cost: |weight| × the
   3k round trip per leg, per the project convention).
6 tests. Reported, not counted: the stress, by year, the static benchmark, the time-in-steepener
share.

## 6. Expectations written down now

Most of Koijen et al.'s US edge is a static tilt; with EFFR funding the 2-year usually carries more
per DV01 than the 10-year, so H1 will be a steepener most of the time and its P&L will load on 2s10s
steepening (Fed easing). The 2022-2023 inversion flips carry. A flat or negative development result
against the static benchmark is the likely outcome. A pass would be the first weekly, always-in,
calendar-free sleeve in the library.

## 7. Kill criteria (fixed now)

1. **Development:** mean weekly net ≤ 0 or NW t < 1.5 → reject.
2. **Validation:** mean weekly net ≤ 0 → reject.
3. **Holdout** (run once, only if 1-2 pass): mean weekly net ≤ 0 → reject; `validated` if NW t ≥
   1.0, else `watch`.

## 8. Process

`research/signals/PROCESS.md`: this file and `[carry1]` before the extract; independent studies from
one brief; review; one improvement round (at most ten variants declared before scoring); one holdout
run by Claude; FINAL, trials, registry, paper and page.

## Amendments

### Amendment 1 (2026-12-06, at close; roster and two corrections, no rule change)
1. **Roster.** The Grok and Antigravity studies owed under the fast track were cancelled after the
   Fable review (`research/audit/fable_review_2026-12-05/CARRY-1.md`, PASS): the rule is
   deterministic, Claude and Codex agree on every position, and a third or fourth study could only
   reproduce it. CARRY-1 closes on two studies.
2. **Power benchmark (Fable review E3).** The "US timing Sharpe 0.31" in the lineage and section 4 is
   Koijen et al. Table 6 for US Treasuries by maturity against the expanding mean of carry, a
   duration-timing number, not a DV01-neutral slope number; the paper gives no single-US-slope
   result. The weekly standard deviation of the DV01-neutral 2s10s in the sample is about 7 bp, not
   4-5, so t ≥ 1.5 in development needed about 0.49 bp a week, not 0.3. The test was weaker than
   section 4 says.
3. **Stress erratum (Fable review E1).** Claude's study looks up the tick by instrument id alone; the
   vendor reuses ids, so its stress line (−0.41 bp a week, t −1.12, in development; −1.40, t −2.35,
   in validation) is wrong. With the outright ticks it is −0.100 (t −0.31) and −0.756 (t −1.65),
   matching Codex (−0.102 and −0.755). The decision cost is `desk-v1`; the verdict does not change.
