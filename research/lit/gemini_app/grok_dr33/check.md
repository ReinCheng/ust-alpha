# DR#33 number check (Grok, 2026-12-07)

Checked against primary pages opened on 2026-12-07. The object is Claude's summary
`research/lit/gemini_app/book_construction_2026-12-07.md`, plus the benchmark and
execution figures named in the brief (SG Trend 0.28, Aurum FIRV 1.95, Mariner
Atlantic 3.21, Kurth, CFTC/CFM). No shell and no Python. Arithmetic is written out.
Where a page did not load, that is said.

Formula used below, equal Sharpe `s`, equal risk, average pairwise correlation `rho`,
`N` sleeves:

`SR(N) = s * sqrt( N / (1 + (N - 1) * rho) )`.

Limit as `N` grows: `s / sqrt(rho)`.

## Claim 1. Sharpe 3 is out of reach; above about 1.4-1.8 is structurally improbable

**Verdict: the 1.4-1.8 band is the correlation cap in claim 3, not a separate
measurement. Sharpe 3 is out of reach under the report's own inputs. It is not a
structural law of US Treasury calendar sleeves.**

Opened: the arithmetic is in claim 3. No external source states "1.4-1.8".

With sleeve Sharpe 0.35 and `rho` 0.05 the infinite-book cap is 1.57, which sits
inside 1.4-1.8. Sharpe 3 would need either much higher sleeve Sharpes or pairwise
correlation well below 0.05. Three yield-curve factors (claim 3) make `rho` 0.05
implausible for sleeves that are all exposed to level.

For a book of thin US Treasury futures sleeves: do not plan on Sharpe 3 from
calendar-event duration. The 1.4-1.8 figure is only a ceiling if the live sleeves
really are 0.35 Sharpe and really are 0.05 correlated.

## Claim 2. Decay: 26% and 58% (McLean-Pontiff), 50-60% haircuts, 73-75% on 215 bank QIS, live 0.2-0.45

### McLean and Pontiff (2016): 26% out of sample, 58% after publication, 97 anomalies

**Verdict: confirmed, as the paper states it. The object is US equity cross-section,
not Treasury futures.**

Opened: https://gwern.net/doc/economics/2016-mclean.pdf (Journal of Finance 71(1),
February 2016, DOI 10.1111/jofi.12365). Abstract and findings section: 97 variables,
long-short quintile returns "26% lower out-of-sample and 58% lower post-publication."
The 26% is an upper bound on statistical bias. The publication piece is the gap,
32% = 58% − 26%. Wiley's DOI page did not load; the PDF text did.

For the book: a published equity anomaly kept about 42% of its in-sample long-short
return. A Treasury calendar sleeve that was never a published equity factor can decay
by less or by more. The 58% is not a Treasury parameter.

### Harvey-Liu haircuts of 50-60% on modest Sharpes

**Verdict: misattributed as a flat band. One worked example is a 60% cut. The paper's
point is that a flat 50% is the wrong rule, and that modest Sharpes are cut by more
than that.**

Opened: https://www.cmegroup.com/education/files/backtesting.pdf (Harvey and Liu,
"Backtesting", version 28 July 2015; Journal of Portfolio Management). Page 1: the
industry "discount[s] the reported Sharpe ratios by 50%." The authors: "it is a
serious mistake to use the rule of thumb 50% haircut. Our results show that the
multiple testing haircut is nonlinear. The highest Sharpe ratios are only moderately
penalized while the marginal Sharpe ratios are heavily penalized."

Their independent-test example, 20 years of monthly data (`T` = 240), annual Sharpe
0.75, `N` = 200 tests: single-test p-value 0.0008, multiple-test p-value 0.15,
haircut Sharpe 0.32, "reduces the original Sharpe ratio by approximately 60%
(= (0.75 − 0.32) / 0.75)." That 60% is one case at Sharpe 0.75, not a 50-60% band
for modest Sharpes. A marginal Sharpe, in their words, should be thrown out.

For the book: a 0.3-0.8 research Sharpe is in the region they penalize hardest. A
mechanical 50% haircut is what they tell the reader not to use. It can be too kind.

### 73-75% median live drop, 215 bank QIS strategies

**Verdict: the median is 73%, not a 73-75% range. The 75% is one charted strategy.
The paper's name is alternative beta, not a product called QIS. Year: working paper
2016, Journal of Portfolio Management Winter 2017.**

Who: Antti Suhonen, Matthias Lennkh and Fabrice Perez, "Quantifying Backtest
Overfitting in Alternative Beta Strategies", Journal of Portfolio Management 43(2),
Winter 2017. Sample: 215 strategies from 15 investment banks, five asset classes,
daily USD returns, backtests averaging 10.7 years, live periods averaging 4.6 years,
live dates mostly 2005-2015.

Opened: https://www.cxoadvisory.com/big-ideas/live-performance-of-alternative-beta-products/
(19 April 2016), which quotes the paper. SSRN abstract `abstract_id=2757113` did not
load on a direct fetch; the same abstract was returned by search and states "a median
73% deterioration in Sharpe ratios." CXO: median backtest Sharpe 1.20, median live
Sharpe 0.31, "73% lower." One strategy "representative of the median" goes from 1.42
to 0.36, "a deterioration of 75%." Check: (1.42 − 0.36) / 1.42 = 0.746. That 75% is
not the median of the 215.

CXO, from the paper's chart: full-sample deterioration is at least 50% in every asset
class, most pronounced in currencies and in event-driven, value and carry, least
pronounced in multi-asset, fixed income, volatility and trend-following. The
all-asset 73% is harsher than the paper's own fixed-income bar. The fixed-income bar
itself was not printed as a digit on the page; only "at least 50%" and "least
pronounced."

Map of a 0.3-0.8 backtest under each rule (kept fraction times the band):

| Rule | Kept | On 0.3-0.8 |
|---|---|---|
| McLean-Pontiff 26% out-of-sample | 74% | 0.22-0.59 |
| McLean-Pontiff 58% post-publication | 42% | 0.13-0.34 |
| Flat 50% haircut | 50% | 0.15-0.40 |
| The Harvey-Liu example, 60% | 40% | 0.12-0.32 |
| Suhonen median, 73% | 27% | 0.08-0.22 |

**The summary's "realise about 0.2-0.45 live" does not fall out of these three
facts.** It matches the mild end (26% decay, or a bit less than a 50% cut). The QIS
median alone would put 0.3-0.8 at about 0.08-0.22. A fixed-income reading of Suhonen
("at least half, and less than the 73% median") puts the top of the band near 0.40
and the bottom at or below 0.15.

For the book: do not budget a live sleeve at 0.45 because a backtest said 0.8. For
a rates sleeve the usable caution from this literature is "keep at most about half,"
and the equity-anomaly 58% and the all-asset QIS 73% are harsher samples than
fixed income. None of the three papers is a Treasury-futures calendar study.

## Claim 3. Three components, 97-98% of variance; cap 1.57; 76 sleeves of 0.5 reach 2.0 and never 2.5

### The ceiling arithmetic

**Verdict: confirmed. Both figures are exact under the formula, `s` and `rho` as stated.**

`sqrt(0.05) = 0.2236068`.

Infinite book, `s` = 0.35: `0.35 / 0.2236068 = 1.565`, which rounds to 1.57.

Infinite book, `s` = 0.5: `0.5 / 0.2236068 = 2.236`. That is below 2.5, so no finite
`N` reaches 2.5. Solving `2.5 = 0.5 * sqrt(N / (0.95 + 0.05 N))` gives
`23.75 = -0.25 N`, which is impossible.

Sharpe 2.0 at `s` = 0.5 and `rho` = 0.05:

`2 = 0.5 * sqrt(N / (0.95 + 0.05 N))` leads to `16 = N / (0.95 + 0.05 N)`, so
`15.2 + 0.8 N = N`, so `N = 76` exactly.

Check: `1 + 75 * 0.05 = 4.75`, `76 / 4.75 = 16`, `sqrt(16) = 4`, `0.5 * 4 = 2`.

To get a cap of 2.5 at sleeve Sharpe 0.5 you need `rho` at or below 0.04, because
`0.5 / sqrt(rho) >= 2.5` means `sqrt(rho) <= 0.2`.

### Three principal components, 97-98% of Treasury return variance

**Verdict: the right neighborhood, not confirmed as that sentence. I did not open
Litterman and Scheinkman (1991); the Journal of Fixed Income PDF is paywalled
(DOI 10.3905/jfi.1991.692347).**

Opened statements, which are not the same object:

- Riccardo Rebonato, *Bond Pricing and Yield Curve Modeling* (Cambridge, 2018),
  chapter 7, https://www.cambridge.org/core/books/bond-pricing-and-yield-curve-modeling/principal-components-empirical-results/EE31CBAC58AFD27A8777C5EC73B7594A :
  the first eigenvalue "explains more than 90%" of yield variance, the first two
  "about 95%", and three components "close to 98–99% of the yield curve variance",
  "depending on the currency and the time period." Yields, not futures returns, and
  not a single 97-98.
- An MIT OCW case-study extract
  (https://ocw.mit.edu/courses/18-s096-topics-in-mathematics-with-applications-in-finance-fall-2013/3f158673e3188faeb6cffa71ecb9d254_MIT18_S096F13_CaseStudy7.pdf)
  has one small yield-change sample whose first three components are 97.0% of
  variance. A homework, not a Treasury-futures covariance matrix.
- A textbook restatement (Fabozzi-style, via
  https://dokumen.pub/financial-econometrics-from-basics-to-advanced-modeling-techniques.html)
  attributes to Litterman and Scheinkman about 90% / 8% / 2% of zero-coupon Treasury
  *return* variance. That sums to about 100%, which is a rounded secondary sentence,
  not a table I opened.

For the book: level, slope and curvature dominate Treasury risk. Sleeves that all
trade the level factor around calendar events will not have average pairwise
correlation 0.05. At `rho` 0.30 the cap is `0.35 / sqrt(0.30) = 0.64` or, at sleeve
Sharpe 0.5, `0.91`. The 1.57 ceiling is an identity about uncorrelated sleeves. It
is not a forecast for a book of US rates calendar trades. Correlation 0.05 is a
target for residual, curve-hedged, or cross-asset sleeves, and it has to be measured.

## Claim 4. Benchmarks: post-2010 systematic futures and single-domain rates at 0.3-0.8; high-Sharpe books need many teams

### SG CTA 0.56 and SG Trend 0.28

**Verdict: 0.56 not found. 0.28 is a long-sample euro calculator, not a post-2010
USD excess Sharpe. The opened long-sample USD excess figure for both indices is 0.34.**

Opened:

- https://x.com/GestaltU/status/2126335421588046105 (Adam Butler, 27 November 2026).
  SG CTA Index and SG Trend Index, 3 January 2000 to 30 September 2026, excess of
  Treasury bills: both **0.34** net of manager fees. His before-fee estimates, from
  an assumed fee schedule (2 and 20, then 1.75 and 19, then 1.25 and 17), are 0.62
  (CTA) and 0.54 (Trend). Those are his model, not Société Générale's.
- https://curvo.eu/backtest/lt/indeksas/sg-trend . SG Trend in euros, January 2000
  to August 2026: compound growth 4.92%, standard deviation 15.73%, **Sharpe 0.28**.
  The English Curvo page did not render (it needs JavaScript).
- https://junglerockcapital.com/white-papers/alpha-on-trend-following-beta-a-case-study-of-the-soc-gen-trend-index
  prints SG Trend Sharpe 0.27 from 1 January 2000 to 30 November 2024, and 0.23 from
  1 January 2017 to 30 November 2024. The page does not say whether cash is subtracted.

Société Générale's own index pages describe construction (20 largest CTAs; 10 largest
trend followers; equal weight; reconstituted each January; net of fees) and did not
print these Sharpes. A post-2010 official 0.56 was not on any page opened. Universa's
2010-2022 Q3 SG CTA annualized return of 3.9%
(https://universa.net/UniversaResearch_CTAs_202211.pdf) is a return, not a Sharpe,
and the matching volatility cell was not in the extract.

For the book: the clean public number for diversified futures managers since 2000 is
about 0.3 net, not 0.56. A 0.56 would have to be a different window, a gross series,
or a fee add-back. It should not be used as the post-2010 net benchmark until the
window is named.

### MPI Barclay Elite Systematic 0.39

**Verdict: source not found for 0.39.**

The index is real: MPI Barclay Elite Systematic Traders (Bloomberg MPBEST20), the
average of the 20 largest systematic traders in the BarclayHedge database.
https://www.markovprocesses.com/blog/managed-futures-a-john-bogle-moment/ uses it
from January 2003 to March 2023 inside a 60/40 mix and does not print the index
Sharpe. https://autumngold.com/ascent/gold_report.php?id=115414 prints, for a report
window January 2021 to February 2026, compound return 4.69%, standard deviation 7.9%,
**Sharpe 0.57**. That is not 0.39, and it is not "post-2010".

For the book: do not cite 0.39 until someone shows the window and the cash rate.
The index is a diversified CTA benchmark, not a US rates book.

### BarclayHedge Fixed Income Arbitrage, 0.32 excess, 2022-2026

**Verdict: number differs. Barclay does not publish 0.32. Recomputed on the monthly
table, excess of the 3-month bill (discount basis), January 2022 through November
2026, the Sharpe is about 0.35.**

Opened: the index table via
https://portal.barclayhedge.com/cgi-bin/indices/displayHfIndex.cgi?indexCat=Barclay-Hedge-Fund-Indices&indexName=Fixed-Income-Arbitrage-Index
(reader extract, stamped 7 December 2026). Bills:
https://fred.stlouisfed.org/data/TB3MS (TB3MS, monthly, discount basis, through
November 2026).

Monthly index percent, as printed. October 2026 (−1.80%) is an estimate from 16
funds. November 2026 (−1.48%) is an estimate from 6 funds. Year totals below are
sums of the printed months; Barclay's YTD is compounded and matches the cross-product
gap.

| Year | Sum of months | Barclay YTD |
|---|---|---|
| 2022 | −1.65 | −1.69 |
| 2023 | 8.18 | 8.45 |
| 2024 | 10.88 | 11.42 |
| 2025 | 7.51 | 7.75 |
| 2026 to Nov | −0.05 | −0.13 |

59 months. Sum of monthly returns 24.87, mean 0.4215% a month, 5.06% if multiplied
by 12. Sum of squared monthly returns 57.69. Sample standard deviation 0.902% a
month, 3.13% times `sqrt(12)`.

Sum of TB3MS over the same 59 months is 234.69, mean bill 3.98% a year, 0.3315% a
month. Excess mean 0.090% a month, 1.08% a year. Excess Sharpe `1.08 / 3.13 = 0.35`.
This uses the standard deviation of the index, not of the excess, and a discount
bill rather than an investment yield. An investment yield about 10 basis points
richer would move the Sharpe to about 0.31. So 0.32 is inside the cash-rate
convention, and it is not a printed Barclay statistic. The index is global
fixed-income arbitrage (swap, government bond, curve), net of hedge-fund fees, not
a US Treasury futures calendar book.

For the book: a broad fixed-income arbitrage peer group over 2022-2026 has an excess
Sharpe around one-third, on about 3% annual volatility. That is the same neighborhood
as the report's 0.3-0.8 band. It is not evidence that a Treasury futures sleeve earns
0.32.

### Aurum FIRV 1.95

**Verdict: confirmed as one snapshot. It moves.**

Opened: https://www.aurum.com/wp-content/uploads/Aurums-Macro-strategy-analytics-pack-2024-1.pdf
and the same row in
https://www.aurum.com/wp-content/uploads/Aurum-Industry-Deep-Dive-2024-review.pdf .
Macro – FIRV, five years to December 2024, asset-weighted, net: 2020 8.75%, 2021
3.30%, 2022 8.80%, 2023 10.88%, 2024 7.56%, compound 7.83%, volatility 2.51%,
**Sharpe 1.95**. Aurum's prose rounds this to "Sharpe: 2.0". The same engine, five
years to March 2025
(https://www.aurum.com/wp-content/uploads/Aurum-Hedge-Fund-Industry-Deep-Dive-Q1-2025.pdf),
prints FIRV Sharpe **2.34** (compound 8.35%, volatility 2.24%).

Aurum's definition, same PDFs: fixed-income relative value across G10 (and some
emerging markets), mostly duration-neutral or DV01-matched, with leverage, and a
minority of directional macro allowed. This is a fund-of-funds composite, not one
Treasury futures sleeve.

Multi-strategy, same December 2024 table: five-year Sharpe **2.22** (compound
11.27%, volatility 3.64%). That matches the summary's "2.2" at the bottom of
"2.2-3.6". A 3.6 was not in the tables opened.

### Mariner Atlantic 3.21

**Verdict: source not found.**

The fund is real. Mariner Atlantic Multi-Strategy is a multi-strategy relative-value
fund (credit, rates, opportunistic), adviser Mariner Investment Group. Opened: the
Form ADV brochure text at
https://files.adviserinfo.sec.gov/IAPD/Content/Common/crd_iapd_Brochure.aspx?BRCHR_VRSN_ID=1056439
and https://alternativefundinsight.com/lacera-commits-600m-to-mariner-atlantic-multi-strategy-fund/ .
No page opened states a Sharpe of 3.21. A commercial estimator
(https://ppli.com/hedge-funds/mariner-atlantic-multi-strategy-master-fund/) gives
very wide return guesses, not a Sharpe, and those guesses are not used here.

For the book: Aurum's 1.95-2.3 FIRV Sharpe and 2.2 multi-strategy Sharpe are real
net-of-fee composites of many teams, cash, swaps, mortgages and leverage. They are
not a forecast for a handful of US Treasury futures calendar rules. Mariner's 3.21
should be dropped until a primary document shows the window.

## Claim 5. At USD 5k a day, capacity does not bind; active-day risk about USD 4.4k-11.9k per bp (70-188 ZN)

**Verdict: the contract count matches a DV01 near USD 63 per basis point. The
4.4k-11.9k figure is the report's own sizing, not a published market statistic. The
CFTC large-order study supports "impact is small next to a half-tick at this size"
only as an extrapolation below the sample. A Treasury-specific CFM square-root
threshold was not found.**

`70 * 63.3 = 4,431` and `188 * 63.3 = 11,900`. So "USD 4.4k-11.9k per bp" and
"70-188 ZN" are one statement, using about USD 63 of DV01 per ZN contract per yield
basis point (modified duration near 6.3 years on USD 100,000 face). I did not find
the duty cycle, the yield volatility, or the day count that turn Sharpe 2-3 and
USD 5k a day into that DV01. Those inputs are not in the summary. The range is not
checked past the DV01 conversion.

### CFTC

**Verdict: the study and the 0.27 price-basis-point mean are confirmed. It is not a
yield-basis-point cost, and the sample starts at 1,000 contracts.**

Opened: Eleni Gousgounis, Esen Onur and Bruce Tuckman, "Large Order Size Liquidity
in Treasury Markets", CFTC Office of the Chief Economist, 29 June 2020,
https://www.cftc.gov/sites/default/files/2020-07/Paper_largeorders_cover_ada.pdf .
Ten-year Treasury note futures, 2012-2017. Parent orders of at least 1,000
contracts. Mean size about 2,000 contracts, about 40 child orders, about 200 prints,
about 1 hour and 20 minutes (95th percentile about 6.25 hours). Mean implementation
shortfall **0.27 basis points**, standard deviation **7**, 5th to 95th percentile
about **−9 to +9**. Shortfall is the volume-weighted execution price versus the
pre-trade mark, in price basis points. A yield basis point is that number divided
by duration, roughly 0.27 / 6 ≈ 0.04 yield bp at duration 6, which is an assumption
this check does not take from the paper.

70-188 contracts is below the 1,000-contract cutoff. The measured mean does not
price those orders. A half-tick of ZN is 1/128 of a point. At a futures price near
110 that is about 0.7 price basis points
(`(0.5/64) / 110 * 10,000 = 0.71`), several times the 0.27 price bp mean on a
2,000-lot worked order. Impact at 70-188 lots is not what makes a multi-day event
trade untradable. The half-tick is.

### CFM square-root law

**Verdict: the law is real and is not a Treasury-futures threshold. No page opened
states a CFM coefficient for ZN or a participation-rate cutoff that equals the
report's "thresholds".**

Opened: https://arxiv.org/html/1311.6262v2 (Mastromatteo, Tóth, Bouchaud), which
treats the square-root impact law as a generic property of a latent-liquidity model
and does not give a Treasury `Y`. The empirical CFM futures calibration (Tóth and
coauthors, order-one `Y`, exponent near one-half on small-tick contracts) was
described on secondary pages and was not opened as a primary PDF in this pass, so
it is not used as a digit. Applying `I = Y * sigma * sqrt(Q/V)` to 70-188 ZN
requires a `Y` and a volatility this check does not have.

For the book: at USD 5k a day the binding constraints the report names next to
capacity (breadth, out-of-sample decay, half-tick on intraday trades) are the ones
the opened evidence supports. Do not treat an unstated square-root threshold as a
measured ZN cost.

## Claim 6. How to build the book

**Verdict: a recommendation, not a measured number. Not scored as confirmed or
false.**

The named tools exist as methods: Ledoit-Wolf shrinkage, hierarchical risk parity,
the Gârleanu-Pedersen partial adjustment (claim 9), and sizing off instrument
volatility rather than a Kelly fraction. Nothing opened estimates how many
"independent bets" 15-25 is for this desk's data, or that an equal-Sharpe prior
beats another prior on Treasury futures.

For the book: claim 6 is a design choice. It needs its own pre-registration. The
correlation arithmetic in claim 3 says the 15-25 only helps if the added sleeves
are not the same level bet.

## Claim 7. A 12-day month-end sleeve risks 4.6 times a daily sleeve's day

**Verdict: confirmed, under one convention. `sqrt(252 / 12) = sqrt(21) = 4.583`,
which rounds to 4.6.**

Equal annual dollar volatility means the active-day volatility scales with
`1 / sqrt(number of active days)`. A sleeve in the market 12 days a year versus one
in the market 252 days is `sqrt(21)` times as large on the day it trades.
`sqrt(250 / 12) = 4.56` and `sqrt(260 / 12) = 4.65`, so 4.6 is the 252-day year.
"12-day" has to mean 12 active days a year (one month-end day each month, or a
similar calendar), not 12 days inside one month.

For the book: trailing P&L volatility between events will understate the risk of
the day the event trades. Size the event off the instrument's conditional yield
volatility and cap the DV01 of that day. The 4.6 is a duty-cycle identity, not a
measured month-end loss.

## Claim 8. Volatility targeting does not raise Sharpe in bonds or rate futures, and roughly halves vol-of-vol

**Verdict: the Sharpe sentence is confirmed in the authors' words ("negligible").
"Roughly halves vol-of-vol" was not in the pages opened, and was not bond-specific
there.**

Opened: Campbell R. Harvey, Edward Hoyle, Russell Korgaonkar, Sandy Rattray, Matthew
Sargaison and Otto Van Hemert, "The Impact of Volatility Targeting", Journal of
Portfolio Management 45(1), 14-33 (2018). Man Institute text:
https://www.man.com/insights/the-impact-of-volatility-targeting . SSRN abstract:
https://papers.ssrn.com/sol3/papers.cfm?abstract_id=3175538 .

The Man page: for bonds, currencies and commodities "the impact on the Sharpe ratio
is negligible." Volatility targeting "reduce[s] the likelihood of extreme returns
(and the volatility of volatility) across our 60+ assets." Section 4 of that note
covers fixed-income futures. The page does not say the vol-of-vol cut is one-half,
and it does not print the bond exhibit. A secondary table that quotes equity
vol-of-vol falling from 4.6% to 1.8%, and a 60/40 from 3.4% to 1.3%, was not the
paper, so those digits are not used.

For the book: do not expect volatility targeting to turn a 0.4 rates sleeve into a
0.8 sleeve. It is a risk-control overlay. The "halves vol-of-vol" phrase should be
dropped or tied to a cited exhibit before it is used.

## Claim 9. Execution: netting and bands; passive limits do not rescue directional futures signals

### Novy-Marx and Velikov (2016); Gârleanu and Pedersen (2013)

**Verdict: confirmed as the papers' own mechanisms. Mis-applied if read as a
measured result about netting US Treasury futures sleeves, or as "execution adds a
Sharpe point."**

Opened: https://ideas.repec.org/a/oup/rfinst/v29y2016i1p104-147..html . Robert
Novy-Marx and Mihail Velikov, Review of Financial Studies 29(1), 104-147 (2016).
"Introducing a buy/hold spread, with more stringent requirements for establishing
positions than for maintaining them, is the most effective cost mitigation
technique." Equity anomalies. Most anomalies under 50% turnover a month still have
a significant net spread after cost mitigation; few above that turnover do.

Opened via the journal page content:
https://onlinelibrary.wiley.com/doi/10.1111/jofi.12080 . Nicolae Gârleanu and Lasse
Heje Pedersen, Journal of Finance 68(6), 2309-2340 (December 2013). Optimal policy:
aim in front of the Markowitz target, and trade partially toward that aim. Slower
signals get more weight. Their implementation is commodity futures, and net returns
beat naive benchmarks in that exercise.

Neither paper measures overlapping Treasury-futures sleeves, and neither says
execution alone adds one Sharpe point. I found no primary source that makes the
"+1 Sharpe from execution" claim either. The report's "no independent evidence" for
that claim stands as an absence, not as a cited disproof.

For the book: a no-trade band and partial adjustment are the cost tools these papers
actually support. Netting several sleeves into one ZN position is the same idea
(do not cross the spread on gross flow that cancels). It has not been measured here
as a Sharpe gain.

### Kurth, Eisler, Rej and Bouchaud (2026), passive limits

**Verdict: confirmed on missed-opportunity cost. The CME FIFO / co-location clause
is not in the paper.**

Opened: https://arxiv.org/html/2607.01550 and https://arxiv.org/abs/2607.01550 .
Jutta G. Kurth, Zoltan Eisler, Adam Rej and Jean-Philippe Bouchaud, "Is Trend Still
Your Friend? A Microstructural Account of the Demise of Short-Term Trend-Following",
arXiv:2607.01550, 2 July 2026. About 100 liquid futures, 1995-2025. Short-term trend
PnL collapses after 2008 on small-tick contracts and "remain[s] essentially intact
on large-tick ones." Section 6.4: a passive bid "will be filled preferentially in
the bad states of the world" and missed when the price runs with the signal.
"Limit-order execution therefore does not save costs; it re-labels them." Passive
execution also "forfeits the self-reinforcement channel." The conclusion: "Switching
from aggressive to passive execution is not an option."

The HTML has a CME Globex electronification figure and a discussion of queueing rent
on large-tick books. It does not say co-located firms dominate queue priority on
CME FIFO Treasury outrights. That institutional sentence should not be cited to
this paper. Treasury futures are large-tick markets, which in this paper are the
contracts where trend survived. The paper is not a license to say passive limits
fail specifically on ZN calendar trades; it says they fail as a rescue for
directional trend on the contracts where the signal already died.

For the book: do not plan on resting limits to turn a directional ZN signal into a
free fill. The cost of a missed fill when the event goes the right way is the cost
that matters. Whether ZN's large tick puts it in the paper's "trend still works"
bucket is a separate question and is not a result about calendar sleeves.

## What survives

These pieces survive as stated, or as a tight restatement:

1. The correlation identity. At pairwise correlation 0.05, Sharpe 0.35 sleeves cap
   at 1.57, and 76 sleeves of Sharpe 0.5 reach 2.0 and cannot reach 2.5. Sharpe 3
   is out of reach on those inputs.
2. McLean and Pontiff's 26% and 58% on 97 equity anomalies, with the 26% labeled as
   an upper bound on statistical bias.
3. Suhonen, Lennkh and Perez (JPM, Winter 2017): median Sharpe deterioration of 73%
   on 215 bank alternative-beta strategies (1.20 backtest, 0.31 live). Fixed income
   deteriorated less than the median and still by at least half.
4. Harvey and Liu's warning that modest backtest Sharpes are haircut harder than a
   flat 50%, including their 0.75 to 0.32 example (about 60%) under 200 tests.
5. The duty-cycle identity: equalizing annual dollar vol makes a 12-day-a-year
   sleeve about 4.6 times as large on the day it trades as a 252-day sleeve.
6. Harvey, Hoyle, Korgaonkar, Rattray, Sargaison and Van Hemert (2018): volatility
   targeting does not meaningfully raise Sharpe for bonds, currencies or commodities.
   It does cut tail risk and vol-of-vol. The factor of one-half is not checked.
7. Novy-Marx and Velikov's buy/hold spread, and Gârleanu and Pedersen's partial
   adjustment, as the right execution ideas. Kurth, Eisler, Rej and Bouchaud (2026):
   passive limits do not rescue a directional futures signal; they replace slippage
   with missed-opportunity cost.
8. Gousgounis, Onur and Tuckman (CFTC, 2020): a worked ZN parent of about 2,000
   contracts in 2012-2017 had mean implementation shortfall of 0.27 price basis
   points, with a standard deviation of 7. At 70-188 contracts the half-tick is the
   larger cost. Capacity is not the binding constraint at a USD 5k-a-day book if
   the trades are multi-day and the size stays in that contract range.
9. Aurum's published composites: FIRV five-year Sharpe 1.95 through December 2024
   (2.34 through March 2025); multi-strategy 2.22 through December 2024. Those books
   are many strategies, many instruments, and leverage.
10. A broad fixed-income arbitrage index over 2022-2026 earns an excess Sharpe around
    one-third (about 0.35 on the recomputation above), in the report's 0.3-0.8 band.

These do not survive as stated:

1. "Live 0.2-0.45" as the implication of the three decay facts. The QIS median
   implies about 0.08-0.22. The 0.2-0.45 band is a milder judgment.
2. A flat "50-60% haircut on modest Sharpes" as Harvey and Liu's result.
3. "73-75% median." The median is 73%. The 75% is one example.
4. Pairwise correlation 0.05, and therefore the 1.57 cap, as a description of US
   Treasury calendar sleeves. Three factors dominate the curve. Directional sleeves
   share them.
5. "97-98% of Treasury return variance" as a pinned primary number.
6. SG CTA 0.56, SG Trend 0.28 as a post-2010 USD excess pair, MPI Elite Systematic
   0.39, and Mariner Atlantic 3.21. Not found, or found for a different window.
   Barclay fixed-income arbitrage is about 0.35 excess on this recomputation, not a
   published 0.32.
7. "Roughly halves vol-of-vol" in bonds, the CME FIFO co-location sentence as a
   Kurth result, and a CFM square-root threshold for ZN.
8. Any reading in which execution, by itself, is worth a full Sharpe point.

What this means for the desk's book: breadth has to be real residual breadth, not
more calendar bets on the same level factor. Decay should be budgeted as "keep at
most about half of a thin backtest," with the equity and all-asset QIS numbers as
downside cases rather than as the base. Size event days off conditional yield
volatility. Do not spend the research budget on passive-limit rescue or on a
volatility-targeting Sharpe boost in rates. The high Sharpes in the Aurum tables
belong to multi-team relative-value platforms, which is scope the desk does not
have until the owner adds instruments.

## Gaps

- Litterman and Scheinkman (1991) was not opened. The 97-98% sentence is unchecked
  against their table.
- Suhonen's fixed-income deterioration is "at least 50%" and "least pronounced" on
  the page opened. The bar height was not a digit.
- Harvey and coauthors' bond vol-of-vol exhibit was not in the Man Institute HTML.
- No official Société Générale factsheet Sharpe was found for a post-2010 window.
- Mariner Atlantic's Sharpe was not in any public filing opened.
- The report's square-root "thresholds" and the path from Sharpe 2-3 and USD 5k a
  day to 70-188 ZN were not in the summary, so they could not be reproduced past
  the DV01 identity `70 * 63.3 ≈ 4,400` and `188 * 63.3 = 11,900`.
- The Wiley DOI pages for McLean-Pontiff and for Gârleanu-Pedersen did not all
  load. The Journal of Finance text used for McLean-Pontiff is the Gwern PDF of the
  published paper. Gârleanu-Pedersen is cited from the Wiley abstract text returned
  when that URL was fetched by search.
