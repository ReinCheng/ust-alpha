# SEAS-1 · Intraday momentum into the 15:00 close

Researcher: Grok. Pre-registration: `research/signals/SEAS-1/README.md`
(Baltussen, Da, Lammers and Martens, Journal of Financial Economics 142 (2021)
377–403, https://doi.org/10.1016/j.jfineco.2021.06.010). Full precision is in
`results.json`. Desk-cost parameters are withheld. P&L is in yield basis points
and in USD at USD 3,000 DV01 per order. Annual Sharpe is √252 times the daily
mean over the daily standard deviation. Flat days stay in that series as zeros.

## (a) What was done, and every deviation

The pre-registration was run on the study extract, sessions 2010-06-08 through
2022-12-30. Bars from 2023-01-01 on are absent, so the holdout was left for
Claude. Development (through 2018-12-31) and validation (2019-01-01 through
2022-12-31) are never pooled. Every cut that needs a threshold uses only
observations strictly before the decision day.

H1, which decides the status: ZN. The contract is the session front, or the
second contract when the front's first-notice day falls on or before the
session. The previous close is the 15:00 price of the previous trading day in
that same contract. At 14:30 New York the position is the sign of
r_ROD = P(14:30) / P(previous 15:00) − 1, and it is flat when that return is
zero. Exit is 15:00. Yield bp equals price bps divided by 6.3. The decision
cost is two orders of USD 3k DV01. The stress is one tick plus USD 2.50 per
round trip, converted at that day's entry price and the tick that was valid
on that date.

A trading day is a regular session with a bar starting at or after 14:59 New
York: 3,142 days, first 2010-06-08, last 2022-12-30.

Deviations from a literal reading, all causal:

1. Clock. The price at a clock is the close of the bar that starts in the
   immediately previous minute. An earlier bar is left unused. Early closes are
   already outside the trading-day rule, so on the days that remain this drops
   almost nothing.
2. Signal clock. On a window that opens before or after 14:30, r_ROD runs from
   the previous close to that window's own entry. The 14:30 price is unknown
   at a 14:00 decision. r_ONFH is always the previous close to 08:50. "Both
   agree" is flat unless the two signs match and both are nonzero. The z-score
   still uses r_ROD.
3. Trailing windows skip gaps. The 60-observation z, the 20-observation
   realised volatility, and the 252-observation tercile and volatility median
   are the last N finite values strictly before today. A calendar-row window
   never fills on a root whose exact-minute gaps are scattered, and the sized
   book would sit flat. Warmup leaves the position flat.
4. Ultra 10-year. TN starts on 2016-01-12. The older TN history is a different
   contract (1,398 days left unused).
5. Vendor gap. 2014-10-03 has no Treasury futures records. A day separated from
   its previous trading day by that date drops the pre-gap close. One day per
   root.
6. Point value. The extract's contract multiplier is unusable (2^31−1). The
   stress uses the CME point value: USD 2,000 per point for ZT and USD 1,000
   for ZF, ZN, TN, ZB and UB, because the quote is points per 100 par on faces
   of 200,000 and 100,000. `display_factor` is 1, so the bars are already in
   points.
7. Baskets. The equal-DV01 book is the mean of the leg yield-bp P&Ls, and each
   leg is charged as its own USD 3k DV01 order. Reported USD is that mean times
   3,000: the average leg, which is the paper's 1/N of owner budgets. Curves
   and the fly sum the legs, because net DV01 is about zero. The fly body is
   two units of ZN (USD 6k DV01), inside the fitted size range.
8. FOMC. The conditioner marks every statement date. The exploratory filter
   treats a statement as known before 14:30 only when it is scheduled or its
   clock time is strictly before 14:30. Two statements are timed at or after
   15:00.
9. Sample start. The file says development begins 2010-06-07. The first session
   is 2010-06-08, and that day has no previous close, so the first usable day
   is the next trading day.
10. Missing inputs. A missing price or tick drops the day from the desk series
    and from the stress series together. A flat day is a zero and pays no cost.

The causal check passed. Replacing every ZN close from 14:30 onward leaves all
3,128 finite 14:30 entry prices unchanged and moves all 3,128 of the 15:00
exit prices. The entry is the 14:29 bar.

## (b) Results and kill verdicts

H1 fails. The decision is **reject**. Development mean net is positive and the
Newey-West t is 0.41, short of 2.0. Validation mean net is positive, so that
gate alone would pass, and it does not override development. The holdout was
not run. The one-tick stress loses in both windows.

Development, desk cost, 2,130 days, 2,091 traded. Mean net 0.0088 yield bp per
day, mean gross 0.0621, USD 26 per day. Newey-West t 0.41 (lag 7). Hit rate
43.1 percent. Sign accuracy, the share of traded days whose gross price move
has the trade's sign, is 43.9 percent. Annual Sharpe 0.15. The median day is
−0.054 yield bp. The 5 percent winsorised mean is −0.014 yield bp, so the
positive mean sits in the right tail. The largest day is 2011-08-09 at +12.27
yield bp; without it the mean is 0.003 and the t is 0.15. The smallest day is
2011-08-10 at −5.03 yield bp. Leave-one-out t runs from 0.15 to 0.50.

Development stress: mean net −0.161 yield bp, t −7.48, Sharpe −2.78, hit rate
32.8 percent.

By year, desk, development: 2010 (142 days) mean 0.257, t 2.18, Sharpe 2.97;
2011 (251) 0.197, t 2.75, Sharpe 2.49; 2012 (248) −0.147, t −4.27, Sharpe
−3.46; 2013 (247) −0.122, t −1.81, Sharpe −1.96; 2014 (245) −0.014, t −0.24;
2015 (250) 0.082, t 1.29, Sharpe 1.33; 2016 (249) −0.041, t −0.83; 2017 (249)
−0.038, t −1.00; 2018 (249) 0.009, t 0.22. The development mean is 2010 and
2011.

Validation, desk, 997 days, 976 traded. Mean net 0.0167 yield bp, mean gross
0.0699, USD 50 per day. t 0.49 (lag 6). Hit rate 47.2 percent. Sign accuracy
48.3 percent. Sharpe 0.25. Median −0.054 yield bp. Winsorised mean +0.013, so
validation keeps a small positive after the tails are capped. Largest day
2022-05-04 at +7.47 yield bp. Smallest day 2022-11-02 at −6.75. Leave-one-out
t runs from 0.28 to 0.70. By year: 2019 −0.020, 2020 −0.023, 2021 −0.021, and
2022 +0.130 (t 1.40, Sharpe 1.40). The validation mean is 2022.

Validation stress: mean net −0.150 yield bp, t −4.39, Sharpe −2.19.

`h1_cumulative_usd.png` is the cumulative desk-cost USD of H1, with a dashed
line at 2019-01-01. It contains no prices.

Kill criteria, at the desk cost: development reject; validation pass; holdout
not run; decision reject. The stress and the placebo sit beside that decision
in the next sections. Exploratory cells do not reopen the H1 verdict.

## (c) Comparison with Baltussen, Da, Lammers and Martens

The pre-registration quotes the paper, and these are the figures used here.
Pooled government-bond futures: slope 1.90 (t 5.97), out-of-sample R² 0.60
percent. The timing strategy sign(r_ROD) on a 1/N portfolio of 16 bond futures,
1974–2020, before costs: 2.16 percent a year, volatility 1.33 percent, Sharpe
1.62, right on 55 percent of days. The effect reverts over the following days.
Their Treasury futures are TU, FV, TY, US and UB, 08:20–15:00 New York.

This study is one contract for the decision (ZN), 2010–2022, after the desk's
cost. Development lies inside their sample. A single contract should be weaker
than a 16-contract portfolio, and H1 is weaker.

A side regression, outside the 131 tests, fits the simple 14:30-to-15:00 price
return on r_ROD. The slope is dimensionless. R² is in sample. It is a different
statistic from their out-of-sample 0.60 percent.

- Development: n 2,130, slope 0.0207, HAC t 3.48, in-sample R² 1.08 percent.
- Validation: n 997, slope 0.0281, HAC t 3.28, in-sample R² 1.99 percent.

The last half hour continues about 2 percent of the earlier move, and the t
stays above 3 out of sample in calendar time. The association is real and
small. Their published slope of 1.90 is in different units from this
regression. One hundred times the development slope is about 2.1, close to
1.90, which would fit a "coefficient times 100" table. That convention was
not checked against the paper. The slope of 1.90 is unreplicated here. A slope
near 2 in these units would say the last half hour continues twice the whole
prior move, which is hard to square with an R² of 0.60 percent, because the
rest of the day is more volatile than the last half hour.

Their timing rule is right on 55 percent of days before costs. H1 sign
accuracy is 43.9 percent in development and 48.3 percent in validation. The
development gross mean is 0.062 yield bp per day and the net mean is 0.0088.
The stress mean is −0.161. The gross edge is a few hundredths of a yield
basis point, and one tick is larger than that edge. Their Sharpe of 1.62 is
before costs on 16 bond futures over 1974–2020. H1 after the desk cost has
Sharpe 0.15 in development and 0.25 in validation.

## (d) Family, conditioners, placebo, robustness

Placebo, same ZN sign rule on 11:00–11:30, with the signal measured from the
previous close to 11:00. It is reported beside the decision and is outside the
131 tests.

- Development, desk: 2,138 days, 2,093 traded, mean net −0.0562 yield bp, gross
  mean −0.0030, t −2.91, Sharpe −0.95, sign accuracy 44.7 percent. Median
  −0.054. Largest day 2013-06-21. Smallest day 2017-12-01.
- Validation, desk: 998 days, 978 traded, mean net −0.0825 yield bp, gross mean
  −0.0293, t −2.61, Sharpe −1.27. Largest day 2020-03-03. Smallest day
  2022-10-18.
- Stress t is −11.7 in development and −7.87 in validation.

The midday half hour loses money while the close is a small positive. The
close is a different slot from generic intraday autocorrelation. The
close-minus-placebo gap was left out of the Holm family, because it was not
pre-registered as one of the 131.

The secondary family is 7 books (ZT, ZF, ZN, TN, ZB, UB, and the equal-DV01
basket of ZF, ZN, ZB, UB) times 3 predictors (r_ROD, r_ONFH, both agree) times
3 windows (14:30–15:00, 14:00–15:00, 14:45–15:00) times 2 sizings (sign, and
sign times min(|z|, 2)) = 126 cells. All are development. Holm is one-sided
for these cells and two-sided for the five H1 conditioners, 131 tests in one
family. Fifty-eight cells have a positive mean. Zero cells have Holm p below
0.05.

Five cells have Holm p below 1, all of them Ultra Bond:

| cell | days | traded | mean net bp | t | Sharpe | Holm p |
|---|---:|---:|---:|---:|---:|---:|
| UB rod 14:30–15:00 zclip | 1983 | 1906 | 0.0644 | 3.18 | 1.19 | 0.097 |
| UB rod 14:30–15:00 sign | 1983 | 1965 | 0.0601 | 2.94 | 1.06 | 0.211 |
| UB agree 14:30–15:00 zclip | 1930 | 1385 | 0.0517 | 2.69 | 1.02 | 0.462 |
| UB agree 14:45–15:00 zclip | 1948 | 1410 | 0.0339 | 2.57 | 0.98 | 0.651 |
| UB agree 14:30–15:00 sign | 1930 | 1434 | 0.0459 | 2.49 | 0.93 | 0.803 |

Nearby cells that Holm sends to 1: TN agree 14:45–15:00 zclip, Sharpe 0.93 on
607 days (t 1.47); basket4 rod 14:30–15:00 zclip, mean 0.0491, t 2.37, Sharpe
0.93; UB rod 14:45–15:00 zclip, mean 0.0340, t 2.36, Sharpe 0.88. The
pre-registered H1 cell matches the primary ZN series and sits far from this
list.

Deflated Sharpe of the family-best cell, UB rod 14:30–15:00 zclip, follows
Bailey and Lopez de Prado (2014) with the cross-sectional variance of the 126
per-day Sharpes. Achieved per-day Sharpe 0.0748. Trial hurdle sr0 0.0808.
Deflated Sharpe probability 0.39 (z −0.27). All 126 Sharpes are finite.
Skewness 0.52, Pearson kurtosis 27.4. The hurdle is above the achieved Sharpe.
A raw t of 3.18 is what this many looks can produce.

Conditioners on H1, development only, two-sided contrasts. Every Holm p is 1.

| conditioner | n | n high | mean high | mean low | diff bp | t | raw p |
|---|---:|---:|---:|---:|---:|---:|---:|
| FOMC statement | 2130 | 69 | 0.883 | −0.020 | 0.903 | 2.61 | 0.0090 |
| payroll or CPI | 2130 | 200 | 0.049 | 0.005 | 0.044 | 0.64 | 0.53 |
| last three sessions of the month | 2130 | 306 | 0.024 | 0.006 | 0.017 | 0.30 | 0.76 |
| |r_ROD| in the top trailing tercile | 1878 | 593 | 0.034 | −0.037 | 0.070 | 1.58 | 0.11 |
| 20-day RV above its trailing median | 1858 | 732 | 0.046 | −0.048 | 0.095 | 1.99 | 0.047 |

The entire H1 development mean comes from 69 FOMC statement days; the other
2,061 days average −0.020 yield bp. That contrast has the smallest raw p-value
in the study and still fails Holm on 131 tests. It is a description of the
sample, and it is not a book. The realised-volatility contrast is the next
largest raw result and also fails Holm.

Robustness of H1, reported, outside the 131. Desk cost unless noted.

- 2010–2014: 1,133 days, mean 0.0140, t 0.42, Sharpe 0.21. Stress mean −0.156,
  t −4.74.
- 2015–2018: 997 days, mean 0.0029, t 0.11, Sharpe 0.06. Stress mean −0.167,
  t −6.58.
- Development Mondays: 399 days, mean −0.043, t −1.25, Sharpe −1.02.
- Development Fridays: 422 days, mean −0.060, t −1.46, Sharpe −1.26.
- Validation Mondays: 187 days, mean +0.050, t 0.96, Sharpe 1.04. Stress
  Sharpe −2.43.
- Validation Fridays: 196 days, mean +0.082, t 1.36, Sharpe 1.48, sign
  accuracy 53.7 percent. This is the only slice near the paper's 55 percent.
  The sample is small, and the stress Sharpe is −1.48.
- MDP2, through 2015-11-19 inclusive: 1,357 days, mean +0.029, t 0.96, Sharpe
  0.45. Stress Sharpe −2.17.
- After MDP2, through 2018-12-31: 773 days, mean −0.027, t −1.05, Sharpe −0.62.
  Stress Sharpe −4.54.

The weak development positive sits in 2010–2011 and in the MDP2 era, when
spread-leg prints can enter the bars. From late 2015 through 2018 the H1 mean
is negative.

## Exploratory search

Labelled EXPLORATORY. 566 variants, specified in code before any validation
number was read. Selection is the maximum development annual Sharpe among
cells with at least 200 trades, tie-broken by Newey-West t and then by id.
Validation was computed twice: for the selected cell, and for the pre-declared
mechanism book `basket4|session|1430_1500|none|sign` (the move from 08:50 to
14:30, continued to 15:00, equal-DV01 ZF, ZN, ZB and UB). Ranks 2 through 5
have development numbers only.

The grid is 5 books (ZN, ZB, UB, basket4, and ZT+ZF+ZN+ZB+UB) times 4
predictors (rest-of-day, session, mid-morning from 10:00, both agree) times 4
windows (14:30, 14:45, 14:00, 14:50 to 15:00) times 6 filters (none, |z| at
least 1, top tercile, high realised vol, skip tradable FOMC, Tuesday–Thursday)
= 480, all sign-sized. Plus ZN times {rest-of-day, session} times {14:15–15:00,
14:30–14:55} times the 6 filters = 24. Plus {ZN, basket4} times {rest-of-day,
session} times {14:30, 14:45} times {long only, short only}, and the same four
clocks with z-clip on {none, tercile} = 32. Plus four curves (ZN−ZB, ZF−ZN,
ZF−ZB, ZT−UB) times {rest-of-day, session} times {none, tercile, skip FOMC} =
24. Plus the ZF − 2·ZN + ZB fly on the same three filters and two predictors =
6. Total 566.

Selected cell: UB, sign of the rest-of-day return into 14:30, exit 15:00, flat
on tradable FOMC days.

Development: 1,983 days, 1,897 traded, mean net 0.0557 yield bp, gross 0.101,
USD 167 per day, t 3.05 (lag 7), hit rate 49.9 percent, sign accuracy 52.2
percent, Sharpe 1.17. Median 0. Winsorised mean 0.052. Largest day 2011-11-01
at +4.39 yield bp; without it the mean is 0.053 and the t is 2.98.
Leave-one-out t runs from 2.96 to 3.18. Stress: mean −0.0119, t −0.66, Sharpe
−0.25.

Validation: 981 days, 938 traded, mean net 0.0491 yield bp, gross 0.095, USD
147 per day, t 1.33 (lag 6), hit rate 49.4 percent, sign accuracy 51.7 percent,
Sharpe 0.80. Median 0. Winsorised mean 0.048. Largest day 2020-03-17 at +10.69
yield bp; without it the mean is 0.038 and the t is 1.13. Smallest day
2020-03-25 at −8.01. Leave-one-out t runs from 1.13 to 1.70. Stress: mean
−0.0016, t −0.04, Sharpe −0.03. After one tick the validation book is a coin
flip.

Deflated Sharpe of this cell against the 566 exploratory trials: per-day
Sharpe 0.0737, hurdle 0.183, probability 4.7×10⁻⁷, z −4.91. All 566 Sharpes
are finite. Pooled with the 126 family cells (692 trials): hurdle 0.174,
probability 3.5×10⁻⁶, z −4.49. Multiple testing puts the result at chance.
Sharpe 0.80 in validation is well short of the desk's 2–3 target.

Top five on development, same idea each time (long-end continuation into the
close):

1. UB rest-of-day 14:30–15:00, skip FOMC, sign. Sharpe 1.17, t 3.05, 1,897 trades.
2. UB rest-of-day 14:30–15:00, |z| ≥ 1, sign. Sharpe 1.08, t 2.70, 584 trades.
3. UB rest-of-day 14:30–15:00, sign. Sharpe 1.06, t 2.94, 1,965 trades. This is
   the family sign cell.
4. basket4 rest-of-day 14:30–15:00, |z| ≥ 1, sign. Sharpe 1.03, t 2.60, 839 trades.
5. UB, both predictors agree, 14:30–15:00, skip FOMC, sign. Sharpe 1.03, t 2.63,
   1,382 trades.

Mechanism book, pre-declared. Development: 1,865 days, all traded, mean net
0.0148 yield bp, gross 0.0565, t 0.89, Sharpe 0.33, sign accuracy 52.9 percent.
Stress mean −0.121, t −7.33, Sharpe −2.67. Validation: 952 days, mean net
0.0127, t 0.41, Sharpe 0.22, sign accuracy 53.8 percent. Stress Sharpe −2.01.
Dropping the overnight leaves a fractional-basis-point edge that fails t ≥ 2
and fails one tick. The mechanism prior lost to the plain UB cell on
development, and its validation is weaker.

One fly cell shows the other side of the same search. Continuing the session
butterfly (ZF − 2·ZN + ZB) into the close, flat on tradable FOMC days, has
development mean −0.252 yield bp, t −22.2, Sharpe −8.06, on 2,042 days. A
single cell should be read lightly, and the sign is unambiguous: carrying
curvature into the close loses.

## (e) Data problems

- The extract ends 2022-12-30. The holdout is absent. The first session is
  2010-06-08, one day after the declared development start, and that session
  has no previous close.
- Exact-minute clocks drop a session with no bar in the minute before the
  clock. Days moved to the second contract because first notice falls on or
  before the session: ZT 21, ZF 23, ZN 29, TN 9, ZB 29, UB 29. No expiry-date
  conflicts. No tick misses on days that entered the P&L.
- TN is missing for 1,398 days before 2016-01-12. The original 3-year note and
  the 2020 relaunch are separate contracts and were left unused. `quality.csv`
  says both histories must stay unspliced.
- 2014-10-03 is a vendor gap (a payrolls day; the dataset was marked available;
  the vendor has zero Treasury futures records). One straddling day per root
  is dropped. TN has no history in 2014, so its counter is zero.
- Fourteen finite H1 days fall on degraded `dataset_condition` dates. They
  were kept.
- Two FOMC statements are timed at or after 15:00. The ex-post conditioner
  still marks the date. The tradable filter ignores an unscheduled statement
  that is not known before 14:30.
- MDP 2 runs through 2015-11-19 inclusive. Spread-leg prints can enter the
  OHLCV bars, and settlements carry no final flag. The robustness split puts
  the weak H1 positive inside that era.
- `contract_multiplier` is 2^31−1. Point values are the CME face convention
  above. `display_factor` is 1.
- `quality.csv` also records the 2025-11-28 Globex incident. That date is
  outside the extract.
- Sunday 2018-08-05 is the one non-regular session (a single bar) and is
  excluded. Early closes are outside the trading-day rule, so the previous
  close skips them.
- The manual Newey-West t and a constant-only HAC t on H1 development net
  differ by 6×10⁻¹⁶. Headlines use the manual t. Contrasts use HAC.

## (f) How far the signal can be pushed

On this extract the signal does not reach an annual Sharpe of 2–3 after the
desk's cost.

The highest honest path in the closed grid is the Ultra Bond rest-of-day sign
into the 15:00 close, flat on tradable FOMC days: development Sharpe 1.17,
validation Sharpe 0.80, a deflated probability near zero, and a loss or a coin
flip after one tick. The same cell with no FOMC filter is the family sign cell
(development Sharpe 1.06, Holm p 0.21). Z-clipping that cell is the family
Sharpe maximum (1.19) and still fails deflation: the hurdle sits above the
achieved Sharpe, and the probability is 0.39.

The search already moved the entry (14:00, 14:15, 14:45, 14:50, and an exit at
14:55), replaced the overnight-inclusive signal with the session move and with
the move since 10:00, required agreement with the opening half hour, scaled by
a capped z-score, traded only large signals or high-volatility days, skipped
FOMC, took long-only and short-only books, traded four curves, and traded the
fly. The five development leaders are the same long-end continuation. The
pre-registered ZN book is a few hundredths of a yield basis point. Its
positive mean is 2010–2011 in development and 2022 in validation, and
development winsorisation takes the mean through zero.

Two conditions would have to hold before this was a desk book, and this
extract has neither. The long-end round trip would have to cost less than one
tick, which the stress rejects. Or the book would have to be the paper's
portfolio: many bond futures over a much longer history. Six CME Treasury
roots from mid-2010 through 2022 are what was tested. No variant was added
after validation was read.

## (g) In plain language

The trade follows the day's Treasury move into the 3pm futures close, on the
idea that option hedgers have to buy or sell with the market near the end of
the day. On the 10-year note, from 2010 to 2018, that trade made about 26
dollars a day on a 3,000-dollar risk position after the desk's cost. The
result is too noisy to trust: a typical day lost money, two early years carry
the average, and one tick of cost turns the book into a steady loss. From
2019 to 2022 the same rule still made a small profit, almost all of it in
2022. The pre-registered test therefore fails. The strongest version in a
search of 566 alternatives is the same trade on the Ultra Bond, skipping Fed
decision days. It earned about a 1.2 Sharpe in the early sample and about 0.8
later, which is still short of what the desk wants. Once the hundreds of
versions are counted, that result is what a search of this size produces, and
it does not survive a one-tick cost. I would leave it untraded.
