# HLW-1 · Fading the long end's excess sensitivity to short-rate moves (ZT-ZN curve): pre-registration

Written by Claude on 2026-12-04, before this project computed any curve statistic conditioned on past
short-rate changes. Changes after this point go under "Amendments" with a date and a reason; the
original text stays.

Category: Curve and relative value › Short-rate pass-through (book D: weeks to months). Study level
**L2** (`PROCESS.md` section 1; candidate card 17 in `QUEUE.md`, idea GK-401), run on the fast track
(section 2a): Claude and Codex first, Grok and Antigravity from `research/signals/pending_studies.toml`.

```
name / family / version: HLW-1 / curve.short_rate_passthrough_reversal / v1
lineage:        Hanson, Lucca and Wright, "Rate-Amplifying Demand and the Excess Sensitivity of
                Long-Term Rates", QJE 136(3), 2021 (post-2000: a short-rate rise lifts the 10-year
                strongly at once, and more than half reverses within about 6 months; the slope
                flattens predictably; the authors' monthly sign rule on the slope has post-2000 gross
                Sharpe 0.43 / 0.53 / 0.63 / 0.58 for 1 / 3 / 6 / 12-month lookbacks). Notes:
                research/lit/hlw1_hanson_lucca_wright_2021.md. Proposal:
                research/signals/QUEUE_proposal_2026-12-03.md section 17.
mechanism:      Mortgage refinancing and extrapolating investors amplify the long end's response to
                short-rate news; slow arbitrage capital then pushes it back over months.
question:       After the 2-year yield has risen (fallen) over the last 6 months, does a DV01-neutral
                ZT-ZN flattener (steepener) held for a month earn money after the desk's cost, out of
                sample, beyond a static curve position?
target:         H1 (decides). Monthly P&L in yield bp per USD 3k DV01 per leg, and USD.
inputs+latency: ZT, ZF and ZN 1-minute bars (15:00 New York marks); the Fed GSW curve (a row is
                usable from its available_at) for secondary 7 only; configs/calendars/fomc_dates.csv
                for a diagnostic only.
universe/time:  months 2010-12 .. 2026-11.
landing shape:  book D, one decision a month, always in the market.
kill criteria:  section 7, fixed now.
```

## 1. Definitions

1. **Daily mark and return** as in TSM-1 (`research/signals/TSM-1/README.md` section 1, items 1-2):
   the 14:59 bar close of the front contract, single-contract 15:00-to-15:00 returns in yield bp,
   r = (P_d / P_{d−1} − 1) × 10⁴ / D, D = 1.9 (ZT), 4.1 (ZF), 6.3 (ZN); positions roll at 15:00 on the
   session before the extract's front switches.
2. **Short-rate change.** ΔL_t = −Σ r_ZT,d over the 126 sessions ending at decision session t
   (the ZT-implied change in the 2-year yield over about six months, bp; positive = the 2-year rose).
   Fewer than 126 valid returns → flat.
3. **Decision day.** The 10th trading session of each calendar month (away from month-end, which is
   EOM-1's), at 15:00 New York.
4. **H1.** If ΔL_t > 0 hold the **flattener** (long ZN DV01, short ZT DV01, USD 3k DV01 per leg);
   if ΔL_t < 0 the **steepener** (the reverse); flat if ΔL_t = 0. Hold to the next decision; trade
   only when the target changes.
5. **Monthly P&L.** Flattener = Σ (r_ZN − r_ZT) over the sessions from the decision to the next one;
   steepener = its negative (yield bp per USD 3k DV01 per leg; × 3,000 for USD).
6. **Costs (decision, `desk-v1`).** The desk's all-in cost per order at USD 3k DV01, per leg: a
   reversal is two orders per leg, entry or exit one, a roll two per leg. **Stress (`tick-v1`):** one
   tick + USD 2.50 per contract per round trip per leg.

## 2. Windows (`configs/holdouts.toml`, `[hlw1]`; by decision date)

| window | dates | use |
|---|---|---|
| development | 2010-06-07 .. 2018-12-31 | design (the first decision needs 126 returns, about 2010-12) |
| validation | 2019-01-01 .. 2022-12-31 | confirm |
| holdout | 2023-01-01 .. 2026-11-20 | run once by Claude, after all four studies (L2) |

Data: the CARRY-1 extract (`data/studies/carry1`, reader `ustalpha.studies.hlw1`); every futures
bar after 2022-12-31 and every GSW row available after 2022-12-31 are physically absent. A position
open at the last validation decision closes at its next 15:00 mark inside the extract (or is dropped
and listed).

**Prior exposure, stated now.** (a) The CARRY-1 studies computed weekly DV01-neutral 2s10s returns
(ZT-ZN) in development and validation under a carry signal, and Claude has seen that the carry rule
was mostly a steepener and lost in validation (2022 flattening); the static curve position's sign in
2022 is therefore known. No 2s10s statistic conditioned on past 2-year changes was computed.
(b) TSM-1 (running) computes ZT's 21- and 63-session returns as a level signal; its results are not
seen at registration. (c) No curve statistic of 2023-2026 was ever computed; the CARRY-1 holdout on
the same dates was never run.

## 3. Statistics

Per window: months, reversals, share of months in the flattener, mean monthly gross and net (bp),
NW t (lag max(floor(4(T/100)^(2/9)), 2)), annualised Sharpe, hit rate, worst and best month and the
mean without each, the stress, USD per month and per day at USD 3k DV01 per leg; by year.

**Benchmark (reported, not a test).** The static flattener over the same months (H1 must beat it, not
only zero), and H1 minus the benchmark with its NW t.

**Diagnostics (reported, not tests).** (i) H1 with ΔL computed excluding the returns of FOMC
statement sessions (`configs/calendars/fomc_dates.csv`); the paper finds FOMC-day moves reverse at
least as much. (ii) The correlation of H1's monthly net with the monthly change in the 10-year yield
proxy (−Σ r_ZN) and with the static flattener. (iii) The slope of the next month's curve return on
ΔL (the paper's local projection, here per month, NW t).

## 4. Power, written down now

About 97 development months. A DV01-neutral 2s10s moves about 8 bp a month (standard deviation);
annual Sharpe s gives t ≈ s × √8.1, so t ≥ 1.5 needs s ≈ 0.53, a mean of about 1.2 bp a month. The
paper's gross post-2000 sign-rule Sharpe at a 6-month lookback is 0.63 (t ≈ 1.8 here) before the
2-year-leg dilution and any decay after 2019: the test can find the paper's effect at full size and
will likely miss it at half size.

## 5. Secondary family (development only; every variant counted; Holm)

1. Lookback 21 sessions (the paper's 1 month).
2. Lookback 63 sessions (3 months).
3. Lookback 252 sessions (12 months).
4. Long leg ZF instead of ZN (the paper's forward effect peaks near the 4-year).
5. Scaled: weight = ΔL_t / (expanding standard deviation of ΔL over earlier decisions), clipped at
   ±1, positive weight = flattener; cost |Δweight| × the 3k order cost per leg.
6. Impulse rule (the proposal's, exploratory; the paper tests no daily-impulse forecast): when the
   2-session ZT-implied 2-year change exceeds, in absolute value, the 90th percentile of the
   previous 252 sessions' 2-session changes, enter at the next session's 15:00 mark the flattener
   (after a rise) or steepener (after a fall), hold 20 sessions; impulses while a position is open
   are skipped. Statistics per trade, NW across trades.
7. The paper's short rate: ΔL from the GSW 1-year zero yield (latest row usable at the decision,
   `available_at`; 6-month change between the rows usable at t and at t − 126 sessions).

7 tests. Reported, not counted: the stress, by year, the benchmark, the diagnostics.

## 6. Expectations written down now

Development: 2010-2015 the 2-year sat near zero, so ΔL is small and its sign noisy; 2016-2018 hikes
put H1 in the flattener while the curve flattened, which should help. Validation: 2019-2020 cuts put
H1 in the steepener while the curve steepened, and the 2022 hikes put it in the flattener during a
large flattening, so validation is likely to look good partly for reasons that are also level
momentum (the 2-year keeps rising during hikes). The paper's mechanism (refinancing) was strong in
2010-2021 and weak in 2023-2026, the holdout. A development t near 1 is the most likely outcome.

## 7. Kill criteria (fixed now)

1. **Development:** mean monthly net ≤ 0 or NW t < 1.5 → reject.
2. **Validation:** mean monthly net ≤ 0 → reject.
3. **Holdout** (run once by Claude after all four studies, only if 1-2 pass): mean monthly net ≤ 0 →
   reject; `validated` if NW t ≥ 1.0, else `watch`.

## 8. Process

`research/signals/PROCESS.md` (fast track, section 2a): this file and `[hlw1]` before any study;
Claude and Codex study it alone from `research/briefs/signal_hlw1_study.md`, then Grok and
Antigravity; review; one improvement round (at most ten variants declared before scoring); one
holdout run by Claude; FINAL, `decision.json`, trials, registry, page.

## Amendments

### Amendment 1 (2026-12-06, at close; corrections and roster, no rule change)
From the Fable review (`research/audit/fable_review_2026-12-05/HLW-1.md`, PASS):
1. **The paper's Table A.9 has its two rows swapped (error 3).** On the Fed's GSW curve the review
   reproduces seven of the paper's coefficients to two decimals; on the same data the *sign* rule's
   gross Sharpe is 0.36 / 0.56 / 0.43 / 0.42 for look-backs of 1 / 3 / 6 / 12 months and the *linear*
   rule's 0.43 / 0.53 / 0.63 / 0.58, each matching the row the paper prints under the other label.
   The lineage and section 4 above quote the linear rule's figures for the sign rule: H1 is the
   paper's weaker rule, and at the paper's full size the expected development t was about 1.2
   (0.43 × √8.1), not 1.8. To be checked against the published QJE appendix when it can be read.
2. **The registered signal is not the 2-year yield change (error 4).** Chained ZT returns include
   carry and roll-down; the sign agrees with the GSW 2-year change in 56 of 97 development months.
   Faithful forms (the GSW 2-year sign, the paper's linear rule with the 1-year) were scored by the
   review on the seen windows: best development t 1.27, no timing value over the static flattener.
3. **Stress erratum (error 1).** Claude's study looks up the tick by instrument id alone; with the
   contract's own tick the stressed net is −0.92 bp a month in development and +0.03 in validation
   (not −2.52 and −2.80), and the impulse rule (S6) is +0.64 bp a trade (t 0.49), not −4.58.
4. **Roster.** The Grok and Antigravity studies owed under the fast track were cancelled; HLW-1
   closes on the Claude and Codex studies and the review's independent recomputation.
