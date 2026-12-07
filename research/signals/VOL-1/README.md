# VOL-1 · Option-implied yield skewness and the next month of Treasury futures: pre-registration

Written by Claude on 2026-12-03, before any futures return conditioned on option data was computed by
this project (only the option panel's coverage and an event-date sanity table, in
`research/data_reports/zn_option_iv.md`, were looked at). Changes after this point go under
"Amendments" with a date and a reason; the original text stays.

Category: Volatility and options › Option-implied skew (book E: one month).

```
name / family / version: VOL-1 / options.implied_yield_skew / v1
lineage:        Bauer and Chernov, "Interest Rate Skewness and Biased Beliefs", Journal of Finance
                79(1), 2024, 173-217: option-implied yield skewness (ISK) of 10-year note futures
                predicts Treasury excess returns over one to three months (high ISK -> lower
                returns; t -2.83 full sample, -2.40 in 2010-2021) and FOMC surprises. Gemini Deep
                Research #15 rule 2 (research/lit/gemini_app/options_2026-12-03.md). The desk trades
                futures only; options are the predictor.
mechanism:      When option buyers pay up for protection against a jump in yields (puts on note
                futures rich against calls), investors' beliefs about higher rates are skewed; the
                paper argues these beliefs are biased, so bonds subsequently outperform less (or
                underperform). Skewness is a slow, monthly signal: one trade a month, a cost of one
                round trip against an expected edge of several basis points.
question:       Does the 25-delta risk reversal of one-month ZN options, observable before each
                month-end, predict the next month's ZN return, after costs, out of sample?
target:         H1 (decides the status). Yield bp per trade and USD at USD 3k DV01 per order.
inputs+latency: the ZN option panel `data/features/v1/zn_option_iv` (CME settlements; each day's
                values are available from 17:00 UTC the next calendar day, `available_at`), and ZN
                futures 1-minute bars; the decision at 15:00 New York on a month's last trading day
                uses only option rows with available_at at or before 14:59 that day (in practice the
                settlements of the previous session and earlier).
universe/time:  month-ends 2010-07 .. 2026-10.
landing shape:  book E, one trade a month at most.
kill criteria:  section 7, fixed now.
```

## 1. Definitions

1. **Skew measure.** For each trade date, the option expiry of the quarterly and serial (OZN) family
   whose time to expiry is closest to 30 calendar days among those between 14 and 60 days; its
   25-delta risk reversal `rr25_iv_ann` (call minus put implied volatility, price terms). The
   yield-skew proxy is **ISK = −rr25** (puts rich against calls = upside skew in yields). Rows with a
   stale or zero-open-interest flag on either 25-delta wing are dropped.
2. **Signal at month-end M.** The mean of ISK over the last five trade dates available by 14:59 on
   M's last trading day; standardised with the expanding mean and standard deviation of all earlier
   month-end signals (at least 24 earlier months). z_M.
3. **H1.** If z_M ≥ +0.84: short ZN; if z_M ≤ −0.84: long ZN; otherwise flat (about the top and bottom
   quintiles, as in rule 2). Entry at the 15:00 price of M's last trading day, exit at the 15:00 price
   of the next month's last trading day, in the contract held at entry (front, or second from first
   notice; a position crossing a roll is rolled at the 15:00 price of the switch day, two orders).
4. **Costs (decision).** The desk's all-in cost per order at USD 3k DV01, two orders per trade (and
   two per roll). **Stress:** one tick + USD 2.50 per contract per round trip.

## 2. Windows (`configs/holdouts.toml`, `[vol1]`; by entry month)

| window | month-ends | use |
|---|---|---|
| development | 2010-07 .. 2018-12 | design (inside the paper's sample) |
| validation | 2019-01 .. 2022-12 | confirm (the paper's sample ends in 2021) |
| holdout | 2023-01 .. 2026-10 | run once, by Claude |

The study extract removes every option row and every futures bar after 2022-12-31 (a December 2022
trade exits at the January 2023 month-end and is the one exception: its exit price is kept, and it
is counted in validation). **What the holdout is not blind to:** the EOM-1 holdout read ZN 15:00
prices of month-end days 2022-07..2026-10 (the same entry and exit clocks), and other holdout runs
read some 2023-2026 prices; no option-conditioned statistic was ever computed.

## 3. Statistics

Per window: trades, mean net and gross per trade (bp of yield), NW t (lag max(floor(4(T/100)^(2/9)),
2)), hit rate, worst and best trade and the mean without each, stress, USD per trade at USD 3k DV01,
per month including flat months; by year; the correlation of H1's monthly P&L with EOM-1's.

## 4. Power, written down now

About 40% of month-ends trade: about 40 development trades. A one-month ZN return has a standard
deviation of about 25 bp of yield; t ≥ 1.5 needs a mean of about 6 bp a trade, at the top of
Gemini's 2.8-4.5 bp estimate. The test is underpowered; a pass would need the effect to be large.

## 5. Secondary family (development only; every variant counted; Holm)

1. ZF instead of ZN. 2. Always in the market: −sign(z). 3. A three-month hold in three overlapping
monthly tranches. 4. ISK residualised on the level of 10-year implied volatility (expanding OLS).
5. H1 only when 30-day ATM implied volatility is below its expanding median (the regime filter of
Gemini's rule 6). 6. A variance-premium signal: 30-day ATM implied variance minus the trailing
21-day realized variance of ZN, z-scored; long ZN when z ≥ +0.84, flat otherwise (Gemini's rule 5,
one-month hold). 6 tests. Reported, not counted: the stress, by year, flat months as zeros.

## 6. Expectations written down now

The paper's own evidence after 2010 is weaker than the full sample, and no study covers futures after
2022. The 25-delta risk reversal is a cruder skew measure than the model-free ISK. A flat or negative
development result is the likely outcome; a positive one would be the first uncorrelated monthly
signal in the library.

## 7. Kill criteria (fixed now)

1. **Development:** mean net per trade ≤ 0 or NW t < 1.5 → reject.
2. **Validation:** mean net per trade ≤ 0 → reject.
3. **Holdout** (run once, only if 1-2 pass): mean net ≤ 0 → reject; `validated` if NW t ≥ 1.0, else
   `watch`.

## 8. Process

`research/signals/PROCESS.md`: this file and `[vol1]` before the extract; independent studies from one
brief; review; one improvement round (at most ten variants declared before scoring); one holdout run
by Claude; FINAL, trials, registry, paper and page.

## Amendments

### Amendment 1 (2026-12-03, before the extract was built; no data read)
The December 2022 trade (it exits at the January 2023 month-end) belongs to the holdout, so the
extract ends at 2022-12-31 with no exception: every option row available after 2022-12-31 23:59 UTC
and every futures bar after that date are removed. Validation is month-ends 2019-01 .. 2022-11.

### Amendment 2 (2026-12-06, at close; correction of the lineage, no rule change)
The Fable review (`research/audit/fable_review_2026-12-05/VOL-1.md`, section 2, item 1) found that
the lineage line above misquotes Bauer and Chernov. In the paper (NBER Working Paper 28954, December
2021 revision, Tables 4 and B.2) both quoted t-statistics (−2.83 full sample, −2.40 post-crisis) are
for **three-month** returns with the **level, slope and curvature of the yield curve as controls**;
ISK alone gives a coefficient of −0.19 (s.e. 0.10, t about −1.9, R² 0.02), which the authors call
"marginally significant", and the paper has no one-month regression. H1 therefore tested the paper's
weak form (ISK alone) at a third of its horizon. The verdict does not change: kill criterion 1 fired
in all three studies. The original lineage text above is kept as registered.
