# INTL-1 · The US-foreign 10-year spread and next-week US yields (ZN): pre-registration

Written by Claude on 2026-12-04, before this project computed any foreign-yield-conditioned statistic
(only the fetched files' first and last dates were looked at). Changes after this point go under
"Amendments" with a date and a reason; the original text stays.

Category: Cross-market rates › Global yield spillover (book D: a week). Study level **L1**
(`PROCESS.md` section 1; candidate card 21 in `QUEUE_proposal_2026-12-04.md`), on the fast track
(section 2a): Claude and Codex first, Grok and Antigravity from `research/signals/pending_studies.toml`.

```
name / family / version: INTL-1 / cross_market.us_foreign_spread / v1
lineage:        Kim and Ochoa, "International Yield Spillovers", JFQA 2023 (FEDS 2021-001,
                https://www.federalreserve.gov/econres/feds/files/2021001pap.pdf): weekly 2000-2019, a
                wide spread of the US 10-year over the GDP-weighted German, Japanese and UK 10-year
                predicts a fall in the US 10-year the next week (univariate beta -1.67 bp per 100 bp,
                NW t -2.54, R-squared 0.55%); the predictability sits outside announcement windows.
mechanism:      Global investors arbitrage slowly between sovereign markets; when US yields are high
                relative to foreign ones, foreign demand flows into Treasuries and pulls US yields
                down over the following days.
question:       Does a ZN position set by the forecast from the US-foreign spread, held a week, earn
                money after the desk's cost after 2010, and more than holding ZN long?
target:         H1 (decides). Weekly P&L in yield bp per USD 3k DV01, and USD.
inputs+latency: GSW 10-year zero yield (a row is usable from its available_at); Bund, Gilt and JGB
                10-year yields (a value dated d is usable from 15:00 New York on the next business
                day); annual GDP in USD (year Y - 2 in year Y); ZN 1-minute bars (15:00 marks).
universe/time:  weeks 2010-06 .. 2026-11; regression burn-in 2000-01 .. 2010-05.
landing shape:  book D, one decision a week.
kill criteria:  section 7, fixed now.
```

## 1. Definitions

1. **Marks and returns**: `PROCESS.md` section 2b (C1) and TSM-1 section 1: 14:59 bar close of the
   front contract; single-contract returns in yield bp with D = 1.9 (ZT), 4.1 (ZF), 6.3 (ZN); rolls
   at 15:00 on the session before the front switches.
2. **Decision.** 15:00 New York on the last trading session of each week (decision t).
3. **Foreign yield.** For c in Germany (Bund 10-year zero, Bundesbank), UK (Gilt 10-year zero, Bank
   of England), Japan (JGB 10-year par yield, MOF; a par yield, not a zero): the latest value usable
   at t (dated at least one business day before t). Weights w_c = GDP_c / Σ GDP, current USD, of year
   Y − 2 for decisions in year Y. Y_F,t = Σ_c w_c y_c.
4. **Spread.** S_t = y_US,t − Y_F,t, with y_US the GSW 10-year zero from the latest row usable at t
   (bp throughout).
5. **Forecast.** Weekly pairs (S_{k−1}, Δy_US,k), where Δy_US,k is the change in the GSW 10-year
   between the rows used at decisions k − 1 and k; at decision t the regression Δy = α + β S + e is
   fitted by OLS on every pair with k ≤ t from the first decision of 2000 on (the burn-in 2000-01 ..
   2010-05 uses the same weekly construction); f_t = α̂ + β̂ S_t.
6. **H1.** Target w_t = clip(−f_t / σ̂_f, −1, 1) units of ZN (one unit = USD 3k DV01; positive = long,
   i.e. long when a yield decline is forecast), with σ̂_f the standard deviation of the in-sample
   fitted values at t; trade to the target only when |w_t − w_held| ≥ 0.25. Hold to the next decision.
7. **Costs (decision, `desk-v1`).** The desk's all-in cost per order at USD 3k DV01, |Δw| orders at a
   trade, 2|w| at a roll. **Stress (`tick-v1`):** one tick + USD 2.50 per contract per round trip.

## 2. Windows (`configs/holdouts.toml`, `[intl1]`; by decision date)

| window | dates | use |
|---|---|---|
| development | 2010-06-07 .. 2018-12-31 | design (inside the paper's sample: not out of sample for the paper) |
| validation | 2019-01-01 .. 2022-12-31 | confirm (2020-2022 is after the paper's sample) |
| holdout | 2023-01-01 .. 2026-11-20 | declared; not run at L1 |

Data: `data/studies/intl1` (reader `ustalpha.studies.intl1`; built by `scripts/study_extract_intl1.py`
from `scripts/fetch_intl_yields.py`): the CARRY-1 extract copied unchanged plus Bund, Gilt and JGB
10-year yields dated before 2023 and annual GDP to 2021.

**Prior exposure, stated now.** EOM-1, FOMC-1 and SEAS-1 holdouts read some 2023-2026 ZN 15:00
prices; TSM-1 and CYCLE-1 (running) read ZT/ZF/ZN trend and yield level before 2023. No statistic
conditioned on foreign yields was computed in any year.

## 3. Statistics

Per window: weeks, mean |w|, share long / short, turnover, mean weekly gross and net (bp per unit),
NW t (lag max(floor(4(T/100)^(2/9)), 2)), annualised Sharpe, hit rate, best and worst week and the mean
without each, leave-one-year-out t range, the stress, USD per week at one unit; by year; β̂ and its
NW t at each year end (the regression's own drift).

**Benchmark (reported, not a test).** Always long ZN at the development mean |w| (rolls only); H1
minus it with its NW t. **Diagnostics:** the correlation of w with CYCLE-1-style yield level (y_US
minus its expanding mean); the share of weekly ZN P&L earned in 08:30, 10:00 and 14:00 event hours
versus the rest (the paper finds the predictability outside announcements).

## 4. Power, written down now

About 440 development weeks, but the spread is very persistent (weekly AR(1) about 0.99 in the
paper), so development holds only a handful of spread cycles. The paper's univariate t of −2.54 over
20 years scales to about 1.65 over 8.5 years if the effect is unchanged: borderline. Development lies
inside the paper's sample, so a pass there is a replication in futures, not new evidence; validation
2020-2022 is the first out-of-sample stretch.

## 5. Secondary family (development only; every variant counted; Holm)

1. z-score rule: w = clip((S_t − mean of S over the previous 156 weeks) / its standard deviation,
   −1, 1) (positive = long ZN; robust to secular drift in S).
2. ZF instead of ZN.
3. Equal country weights (the paper's Table A.2).
4. Germany and UK only (Japan's yield-curve control pinned the JGB from 2016).
5. Curve version: the same w as a DV01-neutral ZT-ZN flattener (long ZN, short ZT, USD 3k DV01 per
   leg per unit; the paper finds distant forwards respond more).

5 tests. Reported, not counted: the stress, by year, the benchmark, the diagnostics.

## 6. Expectations written down now

The US-foreign spread widened through most of 2010-2018 as Bund and JGB yields fell to zero and
below, while US yields rose with the 2016-2018 hikes; an expanding regression may then say "long ZN"
for years, so H1 partly loads on the duration premium, which the benchmark separates. 2022: US yields
rose faster than foreign ones, so H1 was likely long into the selloff. A flat development result is
plausible even if the paper is right, because development holds few spread cycles.

## 7. Kill criteria (fixed now)

1. **Development:** mean weekly net ≤ 0 or NW t < 1.5 → reject.
2. **Validation:** mean weekly net ≤ 0 → reject.
3. **L1 → L2:** if 1-2 pass, Grok and Antigravity study it blind from the same brief, then one
   holdout run by Claude (mean net ≤ 0 → reject; `validated` if NW t ≥ 1.0, else `watch`). If CYCLE-1
   also passes and their development positions correlate above 0.5, they are merged.

## 8. Process

`research/signals/PROCESS.md` (fast track, section 2a; conventions, section 2b): this file and
`[intl1]` before any study; Claude and Codex study it alone from `research/briefs/signal_intl1_study.md`;
review; FINAL, `decision.json`, trials, registry, page.

## Amendments
