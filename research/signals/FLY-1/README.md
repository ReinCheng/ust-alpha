# FLY-1 · A level- and slope-neutral futures butterfly on value and carry (ZT-ZF-ZN): pre-registration

Written by Claude on 2026-12-04, before this project computed any weekly curvature statistic. Changes
after this point go under "Amendments" with a date and a reason; the original text stays.

Category: Curve and relative value › Curvature (book D/E: weeks). Study level **L2** (`PROCESS.md`
section 1; candidate card 20 in `QUEUE_proposal_2026-12-04.md`), on the fast track (section 2a):
Claude and Codex first, Grok and Antigravity from `research/signals/pending_studies.toml`.

```
name / family / version: FLY-1 / curve.curvature_value_carry / v1
lineage:        Brooks and Moskowitz, "Yield Curve Premia" (working paper, 2017; real-time
                butterfly strategies across countries: value Sharpe 0.77, carry 1.15, value+carry
                1.16, momentum 0.04; https://conference.nber.org/conf_papers/f96333/f96333.pdf);
                Duarte, Longstaff and Yu, RFS 20(3), 2007 (swap-curve butterflies against a
                two-factor fit, Sharpe 0.52-0.76 after costs, 1988-2004).
mechanism:      Curvature mispricing is corrected by slow arbitrage capital over weeks to months;
                a cheap belly also carries more. Neither depends on the direction of rates.
question:       Does a DV01-neutral 2s5s10s futures butterfly, long the belly when the fly is cheap
                and carries, earn money after the desk's cost on all legs, out of sample?
target:         H1 (decides). Weekly P&L in yield bp per unit, and USD.
inputs+latency: ZT, ZF, ZN 1-minute bars (15:00 New York marks); the Fed GSW curve (a row is usable
                from its available_at); EFFR (usable from the next New York business day).
universe/time:  weeks 2010-06 .. 2026-11.
landing shape:  book D/E, one decision a week.
kill criteria:  section 7, fixed now.
```

## 1. Definitions

1. **Marks and returns** as in TSM-1 section 1 and `PROCESS.md` section 2b (convention C1): the
   14:59 bar close of the front contract, single-contract 15:00-to-15:00 returns in yield bp,
   r = (P_d / P_{d−1} − 1) × 10⁴ / D with D = 1.9 (ZT), 4.1 (ZF), 6.3 (ZN), 13.5 (ZB); positions
   roll at 15:00 on the session before the extract's front switches.
2. **Maturity proxies** (fixed; no CTD data): ZT 1.9 years, ZF 4.2, ZN 7.0, ZB 17 (as in CARRY-1).
3. **Fly yield.** F_t = 2·y(4.2) − y(1.9) − y(7.0), GSW zero yields (bp) from the latest row usable
   at the decision. A high F means the belly is cheap.
4. **Value.** V_t = F_t − mean of F over the trailing 260 weekly decisions (at least 104; fewer →
   no signal).
5. **Carry.** C_t = 2·c(4.2) − c(1.9) − c(7.0), with c(T) the one-month carry and roll-down per unit
   DV01 of CARRY-1 section 1 item 1 (EFFR as funding, the latest usable value).
6. **Signal.** z_V and z_C are V and C divided by their expanding standard deviations over earlier
   decisions (at least 104); S_t = (z_V + z_C) / 2.
7. **H1.** At 15:00 New York on the last trading session of each week, target w_t = clip(S_t, −1, 1)
   units; trade to the target only when |w_t − w_held| ≥ 0.25, else keep the held weight. One unit
   is long ZF at USD 6k DV01 (two orders of USD 3k) and short ZT and ZN at USD 3k DV01 each.
8. **Weekly P&L** per unit = Σ over the week's sessions of (2·r_ZF − r_ZT − r_ZN), times the held
   weight (yield bp; × 3,000 = USD).
9. **Costs (decision, `desk-v1`).** The desk's all-in cost per order at USD 3k DV01; a change of
   |Δw| units pays |Δw| × 4 orders (two ZF, one ZT, one ZN); a roll of a leg pays 2 × |w| orders of
   that leg's size. **Stress (`tick-v1`):** one tick + USD 2.50 per contract per round trip, per leg.

## 2. Windows (`configs/holdouts.toml`, `[fly1]`; by decision date)

| window | dates | use |
|---|---|---|
| development | 2010-06-07 .. 2018-12-31 | design (the first signal needs 104 weekly decisions, about mid-2012) |
| validation | 2019-01-01 .. 2022-12-31 | confirm |
| holdout | 2023-01-01 .. 2026-11-20 | run once by Claude after four studies |

Data: the CARRY-1 extract (`data/studies/carry1`, reader `ustalpha.studies.fly1`); every futures bar
after 2022-12-31, every GSW row available after it and every EFFR value after it are physically absent.

**Prior exposure, stated now.** CRV-1 traded 60-minute fades of a ZT-ZF-ZN fly intraday in 2010-2022
(rejected); it declared the 2023-2026 window and never ran it. CARRY-1, HLW-1 and TSM-1 computed
slope and level statistics on ZT/ZF/ZN 15:00 marks before 2023. No weekly curvature, value or carry
statistic of the fly was computed in any year, and no statistic of 2023-2026.

**Note on the development sample.** Because the signal needs 104 weekly decisions, development P&L
starts about mid-2012: about 335 scored weeks.

## 3. Statistics

Per window: weeks, mean |w|, turnover (Σ|Δw| per year), mean weekly gross and net (bp per unit), NW t
(lag max(floor(4(T/100)^(2/9)), 2)), annualised Sharpe, hit rate, best and worst week and the mean
without each, leave-one-year-out t range, the stress, USD per week at one unit; by year.

**Benchmark (reported, not a test).** The static long-belly fly at one unit (rolls only); H1 minus it
with its NW t. **Diagnostics (reported, not tests):** correlation of H1's weekly net with the weekly
change of the 2-year yield proxy (−r_ZT), of the 2s10s (r_ZT − r_ZN) and with FOMC weeks and
5-year auction weeks (`configs/calendars/`), and 12-week momentum of F (Brooks and Moskowitz find
none).

## 4. Power, written down now

About 335 development weeks (6.5 years). Annual Sharpe s gives t ≈ s × √6.5: t ≥ 1.5 needs s ≈ 0.59.
The cross-country value+carry Sharpe is 1.16 and the swap-fly result 0.52-0.76: the test can find the
published effect if it has not decayed by more than about half in US futures after 2012.

## 5. Secondary family (development only; every variant counted; Holm)

1. Value only (S = z_V).
2. Carry only (S = z_C).
3. ZF-ZN-ZB fly, belly ZN (maturities 4.2, 7.0, 17; durations as above).
4. PCA weights: legs weighted to be neutral to the first two principal components of the trailing
   52 weeks' weekly ZT, ZF, ZN return changes (estimated on earlier weeks only), scaled so the belly
   leg is USD 6k.
5. Monthly decisions (last trading session of the month), same signal.
6. Value from the futures fly itself: V from the cumulative weekly fly return index (2·r_ZF − r_ZT −
   r_ZN, summed) against its trailing 260-week mean, instead of GSW (avoids Svensson smoothing; sign:
   a fly that has fallen far below its mean is cheap → long the belly).

6 tests. Reported, not counted: the stress, by year, the benchmark, the diagnostics.

## 6. Expectations written down now

2012-2015 sat near the zero bound with a pinned front end, so curvature mostly moved through the
5-year; the 2016-2018 hikes moved the belly with the policy path. Validation includes March 2020,
when the belly dislocated, and 2022. Three legs at the desk cost make turnover expensive; the 0.25
band is there for that. The cross-country evidence is stronger than any US-only result we know of, so
a development t near 1 is a likely outcome; a pass would give the first sleeve with no level or
slope exposure.

## 7. Kill criteria (fixed now)

1. **Development:** mean weekly net ≤ 0 or NW t < 1.5 → reject.
2. **Validation:** mean weekly net ≤ 0 → reject.
3. **Holdout** (run once by Claude after four studies, only if 1-2 pass): mean weekly net ≤ 0 →
   reject; `validated` if NW t ≥ 1.0, else `watch`.

## 8. Process

`research/signals/PROCESS.md` (fast track, section 2a; conventions, section 2b): this file and
`[fly1]` before any study; Claude and Codex study it alone from `research/briefs/signal_fly1_study.md`,
then Grok and Antigravity; review; one improvement round (at most ten variants declared before
scoring); one holdout run by Claude; FINAL, `decision.json`, trials, registry, page.

## Amendments

### Note (2026-12-05, results audit m14; no rule change): power with the scored sample

Section 2's note and section 4 expected about 335 development weeks. Both round-1 studies scored 240
(Claude) and 239 (Codex) development weeks (review_r1.md): the signal's 104-week warm-up and the
data start leave about 4.6 years, not 6.5. With t ≈ s × √4.6, t ≥ 1.5 needs an annual Sharpe of
about 0.70, not 0.59, so the test can find the published effect only if it has decayed by less than
about 40% (against the 0.52-0.76 swap-fly range, only at its top). The original text stays above.
