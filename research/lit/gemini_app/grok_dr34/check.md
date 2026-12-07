# DR#34 number check (Grok, 2026-12-07)

Checked against pages opened on 2026-12-07. The object is Claude's summary
`research/lit/gemini_app/g10_2026-12-07.md`. No shell and no Python. No account
was created, and no terms were accepted. Where a PDF text layer scrambled a
table, that is said. A number is used only if it was on a page whose text
rendered.

## Claim 1. Koijen, Moskowitz, Pedersen and Vrugt (2018, JFE), "Carry"

**Verdict: the 10-year level Sharpes are confirmed for the smoothed strategy,
on a 1983-2012 sample. The slope row is the same table and the same sample.
The summary's "0.5-0.8" turnover is one printed 0.6. These are not post-2010
numbers.**

Opened: https://spinup-000d1a-wp-offload-media.s3.amazonaws.com/faculty/wp-content/uploads/sites/3/2019/04/Carry.pdf
(Journal of Financial Economics 127(2), 2018, pp. 197-225; this file is the
published text). Global government bonds run from November 1983 to September
2012. Ten countries.

Table 9, half-spreads as the cost unit. Two strategies.

Current carry (carry1m), global 10-year level: turnover 1.4. Sharpe 0.52 at
zero cost, 0.51 at one half-spread, 0.51 at two, 0.49 at five. The same
table's 10-year minus 2-year slope, current carry: turnover 2.3, Sharpe 1.03,
0.93, 0.84, 0.55.

Smoothed carry (carry1-12, the average signal over twelve months), global
10-year level: turnover 0.6. Sharpe 0.46, 0.45, 0.45, 0.44 at zero, one, two
and five half-spreads. That is the row the summary uses (0.46 gross, 0.45 at
one and two half-spreads, 0.44 at five).

Smoothed slope, same table: 0.35, 0.32, 0.29, 0.20 at zero, one, two and five
half-spreads. The summary's 0.35 gross, 0.32 at one half-spread and 0.20 at
five matches. It leaves out 0.29 at two half-spreads.

The summary's turnover "0.5-0.8 a year" is the single printed 0.6 on the
smoothed 10-year level row. The strategy the paper treats as primary, current
carry, turns over 1.4 (level) and 2.3 (slope).

Costs are hypothetical half-spreads, not a futures tick schedule. The sample
ends in September 2012. Using 0.45 as the strongest post-2010 net evidence
puts a pre-2013 full-sample Sharpe into a later decade.

## Claim 2. HFR bank risk premia, 2010-2020, and Gorman (EDHEC)

**Verdict: the 3-6% band is confirmed, as a vol-scaled range for rates styles,
and the indices are net of fees. Gorman's sentence is real and is about
2018-2020, not about carry styles in general.**

Opened: https://rpc.cfainstitute.org/research/financial-analysts-journal/2021/hedge-funds-vs-alt-risk-premia
(CFA Institute summary of Philippe Jorion, "Hedge Funds vs. Alternative Risk
Premia", Financial Analysts Journal 77(4), fourth quarter 2021). HFR Bank
Systematic Risk Premia indices, about 1,125 products from 12 banks. Returns
are net of fees, in dollars, in excess of the risk-free rate. Sample
2010-2020. "Excess return for rates products was 3% to 6%" at a 10% target
volatility. The summary also says the swaps are fully investable because they
include transaction costs.

The paper PDF text at
https://www.tandfonline.com/doi/pdf/10.1080/0015198X.2021.1960133
was retrieved. A later direct fetch of that PDF did not load. The retrieved
text says the overall rates, rates carry, rates momentum and rates volatility
premia all have positive scaled returns "ranging from 3% to 6%." A 3% excess
return at 10% volatility is a Sharpe of 0.30. A 6% excess return is 0.60. The
summary's "about 0.30-0.60" is that conversion. It is a range across rates
styles, not a point estimate for rates carry alone, and it is not a G10 bond
futures backtest.

Opened: https://www.edhec.edu/sites/default/files/theses-phd/Alternative%20Risk%20Premium%20Workhorse%20or%20Trojan%20Horse_GORMAN_Stephen_FEB2022.pdf
(Stephen Gorman, "Alternative Risk Premium: Workhorse or Trojan Horse?",
EDHEC dissertation, October 2021; the file name says February 2022). Panel B,
the 2018-2020 window: "Only rates carry and commodity curve carry post a
positive net Sharpe ratio." The same passage says the recent Sharpe is at a
low versus history for every benchmark except FX carry and rates carry. The
sentence is about that three-year window, and it is about the whole set of
style benchmarks, not a finding that other carry styles have never been
positive net. Calling 2022 the year is the file date, not a journal year.

## Claim 3. Live trend funds: AQMIX 0.31, Man AHL 0.25, SG Trend 0.28, and -18.6%

**Verdict: AQMIX 0.31 is confirmed, since inception, multi-asset. Man AHL 0.25
is confirmed for one share class from 4 September 2012, with a zero risk-free
rate. SG Trend Sharpe 0.28 was not on an SG page. The -18.6% twelve-month
figure is on a secondary blog, and that blog's 0.28 is a MAR ratio.**

Opened: https://funds.aqr.com/funds/aqr-managed-futures-strategy-fund
(page statistics as of 30 September 2026). AQR Managed Futures Strategy Fund,
class I, AQMIX, inception 5 January 2010. Realized since-inception Sharpe
0.31. Realized since-inception volatility 9.97%. Realized beta to the S&P 500
since inception -0.13. The same fact-sheet download prints fixed-income risk
allocation 36.26%, equities 24.20%, commodities 28.22%, currencies 11.32%.
This is a multi-asset trend fund. It is not a G10 rates sleeve. The 0.31 uses
AQR's own since-inception calculation through 30 September 2026, which covers
the summary's 2010-2026 window at that date.

Opened: https://www.man.com/document?doc-type=GGP&locale=en-hk&instrument=le69108
(Man AHL Diversified Futures Ltd, quarterly report, 30 September 2026, A&B USD
share class, net of ongoing charges, performance fees and transaction costs).
Sharpe ratio with a zero risk-free rate: 0.44 since launch on 13 May 1998,
0.59 from launch to 3 September 2012, and 0.25 from 4 September 2012 to the
report date. Annualised return on that last window is 3.76%, annualised
standard deviation 14.98%. The 0.25 is not a 2008-2026 Sharpe. Since launch
the same page prints 0.44. The fund is multi-asset. As of 30 September 2026
its net sovereign-bond exposure was -76.19% in G10 and -18.64% outside G10,
so the live book was short rates, not a long-only bond sleeve.

Opened: https://www.aussieturtles.com/battle-of-the-trend-following-indexes-april-2025/
SG Trend Index, as that blog reads April 2025: -4.9% in April, -9.3%
year-to-date, and "over the last 12 months, it's down -18.6%." The same
sentence gives a max drawdown of 18.6% and a MAR ratio of 0.28. No Sharpe of
0.28 is printed there. An SG page with a 2008-2026 Sharpe of 0.28 did not
render. The -18.6% is a twelve-month return on that blog, described in the
same line as the max drawdown. It is not an SG primary print.

## Claim 4. Brooks and Moskowitz, "Yield Curve Premia"

**Verdict: 1.36 (t 2.49) is confirmed as a regression coefficient, not a
Sharpe. Country-level momentum is insignificant once value and carry are in
the regression. The correlation set 0.64 / 0.48 / 0.31 / 0.36 / 0.23 was not
the set in the paragraphs that rendered.**

Opened: https://spinup-000d1a-wp-offload-media.s3.amazonaws.com/faculty/wp-content/uploads/sites/3/2021/08/Yield-Curve-Premia.pdf
(Jordan Brooks and Tobias J. Moskowitz, first draft January 2017, this file
dated June 2019). SSRN abstract at
https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2956411
Value is the nominal yield minus a maturity-matched inflation forecast (the
real yield).

In the time-series section, once the Cochrane-Piazzesi factor is included,
"value continues to command a strong positive return premium of 1.36 with a
t-stat of 2.49." That is a regression coefficient. The country value
portfolio in the same draft earns 3.8% a year with standard deviation 5.9%
(Sharpe 0.65) and a t-statistic of 3.0. Reading 1.36 as a Sharpe, or as the
0.18-0.48 gross band in the summary, mixes two different objects.

Cross-section of country level returns: carry coefficient 0.25 (t 2.11) and
value 0.53 (t 3.56) one at a time. With all three styles, carry is 0.30
(t 2.64) and value is 0.50 (t 3.72). "Momentum remains insignificant and
actually has a negative point estimate." That matches "country momentum
insignificant after value and carry" for the level cross-section. The same
draft also reports a slope momentum portfolio with a Sharpe of 0.26, so
"insignificant" is the level regression, not every momentum portfolio in the
paper.

Correlations that did render, average pairwise:

- PC1 of yields, across countries: 0.94.
- PC2 of yields: 0.44. PC3: 0.27.
- Excess returns of the level portfolios: 0.65.
- Excess returns of the slope portfolios: 0.38. The yield correlation for
  those slope portfolios is 0.46.

The summary's 0.64 (level), 0.48 / 0.31 (slope) and 0.36 / 0.23 (fly), split
into "tradeable" and "zero-coupon", was not this list. The closest level
figure is 0.65 for excess returns, not 0.64, and the yield-level correlation
is 0.94. No sentence that rendered used the words tradeable and zero-coupon
for a 0.48 / 0.31 pair.

## Claim 5. Somogyi (2025), one global component of G10 10-year yields

**Verdict: confirmed, with the monthly level at 94% rather than 95%, and the
paper is a conference draft hosted by the San Francisco Fed, not a Fed staff
study.**

Opened: https://www.frbsf.org/wp-content/uploads/Somogyi-paper.pdf
(Fabricius Somogyi, Jonathan Wallen and Lingdi Xu, "Treasury Auctions and
Long-Term Bond Yields", this version 22 May 2025, linked from the San
Francisco Fed's fixed-income conference page). Figure 4 and the text: the
first principal component of long-term rates "explains almost 95 percent of
the daily variation in the level and nearly 50 percent of the daily variation
in changes." At the monthly frequency it "captures 94 percent of monthly
variation in levels and around 70 percent in changes." The figure note says
the first component explains 95% of the time-series and cross-sectional
variation of those 10-year rates. Currencies named on the note that rendered:
AUD, CAD, CHF, NZD, SEK and USD, with the euro area represented by the German
10-year. The note's list was cut in the text layer, so a full G10 roster was
not read off that sentence.

The summary's "95% of G10 10Y level variance, ~50% of daily and ~70% of
monthly changes" matches the daily level, the daily changes and the monthly
changes. The monthly level in the same paragraph is 94%, not 95%.

The paper's own result, which the summary does not use, is that long-term
yields fell over a three-day window around US Treasury auctions, by a
cumulative 537 basis points in the US and 490 basis points for G10 yields,
from 1994 to 2021, while the stock of long-term G10 sovereign debt rose from
2.8 trillion to 18.7 trillion dollars. That is a different auction fact from
the intraday pressure in claim 6.

## Claim 6. Auction cycles

**Verdict: the UK £76.0 million premium is confirmed, and it covers auctions
and tenders. The NY Fed full-sample yield-pressure range rounds to about
0.68-1.19 bp. The 0.753 bp decline is in the paper. The 2007-2014 versus
2015-2024 split was not next to that figure in the text that rendered. The
OAT/BTP band of +1.97 to +2.29 bp, and the purchase effects of -5.23 to
-6.63 bp, were not found.**

### Beetsma et al. (2016) and ECB Working Paper 2927

Opened: https://www.sciencedirect.com/science/article/abs/pii/S1042957314000734
(Roel Beetsma, Massimo Giuliodori, Frank de Jong and Daniel Widijanto, "Price
effects of sovereign debt auctions in the euro-zone: The role of the crisis",
Journal of Financial Intermediation, 2016). The abstract: an auction cycle
for Italian secondary-market debt, and little evidence for German debt. The
Italian cycle "ranges over an average of 13-17 basis points since mid-2007",
with estimated peaks of 80-130 basis points around the end of 2011. That is
not a +2 bp cycle, and it is the crisis subsample, not a full-sample OAT/BTP
band.

Opened: https://www.ecb.europa.eu/pub/pdf/scpwps/ecb.wp2927~e373af333e.en.pdf
(Federico Maria Ferrara, "Central bank asset purchases and auction cycles
revisited: new evidence from the euro area", ECB Working Paper 2927, April
2024). The paper's claim is that Eurosystem purchase flows mitigate yield
cycles around auctions and offset the amplification from volatility, more
clearly for medium-term purchases and for lower-rated jurisdictions. Sample
of countries includes Austria, Belgium, Finland, France, Germany, Italy, the
Netherlands, Portugal and Spain. A passage that rendered says an auction is
associated with a yield increase "in a range between 2 and 4.8 bps" when set
next to earlier work through December 2017. The coefficients +1.97 to +2.29,
the high-volatility band +2.55 to +3.69, and the purchase effects -5.23 to
-6.63 were not in the text layer. Bund "minimal" agrees with Beetsma et al.
(2016) for Germany. It does not agree with a +2 bp OAT/BTP cycle as a number
from that 2016 paper, whose Italian crisis cycle is 13-17 bp.

### UK DMO, 2025-26

Opened: https://www.dmo.gov.uk/media/zvypwjss/gar2026.pdf
(DMO Annual Review 2025-26, 21 August 2026). "The DMO was able to achieve a
premium of £76 million over 86 operations in 2025-26." The next paragraph:
"a total premium of £76.0 million" across the 86 gilt operations, which the
same section counts as 64 auctions and 22 gilt tenders, an average of
£0.9 million per operation. The premium is the gap between the accepted price
and the secondary-market mid at the close of bidding (lowest accepted price
for index-linked, average accepted price for conventionals). A premium means
the government sold above that mid. The £76.0 million figure is confirmed.
It is not auctions alone, and the review does not use the phrase "net
realised auction premium."

### NY Fed Staff Report 1188

Opened: https://www.newyorkfed.org/research/staff_reports/sr1188.html
(Michael Fleming, Weiling Liu and Giang Nguyen, Staff Report 1188, March
2026, revised October 2026). The HTML abstract: yields rise in the hours
before a nominal coupon auction and reverse afterward, over 33 years of
intraday data, and "price pressure has not increased in recent years." The
HTML page does not print 0.68, 1.19 or 0.753.

The PDF at
https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr1188.pdf
did not load on a direct fetch. Search retrieved its text. Table 2, full
sample 1991-2024, yield pressure in basis points: 0.677 (2-year), 0.765
(3-year), 1.026 (5-year), 0.731 (7-year), 1.188 (10-year), 0.899 (30-year),
each marked significant. Rounding 0.677 and 1.188 gives 0.68-1.19. That
range is the span of those six maturity estimates, not a confidence interval.
An aggregate decomposition in the retrieved text prints "Decline in price
pressure: -0.753" basis points, 100% of the decline, interval [-1.47, -0.12].
The labels "2007-2014" and "2015-2024" were not on the lines next to -0.753.
That split is not found. The object is US nominal coupon auctions, not G10
auctions.

## Claim 7. Soebhag, Verwijmeren and Martinetti (October 2026, SSRN 7601879)

**Verdict: the paper exists, and the abstract states 1.19 bp versus 0.07 bp.
Sample, contract list and net-of-cost result were not in the abstract. A
secondary write-up says US and German futures, 2003-2024, which does not
support the summary's "G10" label.**

Search retrieved the abstract at
https://papers.ssrn.com/sol3/papers.cfm?abstract_id=7601879
A direct fetch of that URL failed. Title: "Buying Duration: Index Rebalancing
and Price Pressure in Government Bond Markets." Authors: Amar Soebhag,
Patrick Verwijmeren and Fabio Martinetti. 60 pages, posted 14 October 2026.
Abstract: "Duration-scaled government bond futures earn 1.19 basis points on
the last trading day, versus 0.07 basis points on other days, with month-ends
accounting for 47% of average monthly returns." The effect peaks around the
index pricing snapshot, partly reverses, and moves when Bloomberg changes the
pricing time. The abstract does not name the futures, the sample dates, or a
net-of-cost Sharpe.

Opened: https://www.absolut-research.de/detail/n/rebalancing-von-anleiheindizes-als-tradingfaktor
(Absolut Research, 3 November 2026, a secondary note, not the paper). It says
the authors study US and German government-bond futures from 2003 to 2024,
and it repeats 1.19 bp versus 0.07 bp and the 47% share of the monthly
return. Net of trading costs: not found on either page. The summary's "G10
bond futures" is wider than what this note describes. Whether the paper
itself adds more countries was not found, because the PDF did not render.

## Claim 8. Brusa, Savor and Wilson (2020, Review of Finance)

**Verdict: confirmed for equities. The paper does not measure a bond
announcement premium.**

Opened: https://revfin.org/one-central-bank-to-rule-them-all/
(Francesca Brusa, Pavel Savor and Mungo Wilson, "One Central Bank to Rule
Them All", Review of Finance 24(2), March 2020, pp. 263-304,
https://doi.org/10.1093/rof/rfz015). "Stock markets across the globe
universally enjoy high returns on days surrounding FOMC meetings." "There is
no comparable result for other central banks either internationally or, more
surprisingly, domestically." The editor's figure is the two-day average
excess return, in basis points, on announcement days minus other days, for
equity markets in Germany, Japan, the United Kingdom and the United States,
around FOMC, Bank of England, Bank of Japan and ECB decisions.

The PDF text at
https://scispace.com/pdf/one-central-bank-to-rule-them-all-24k5o4mzch.pdf
says the same: equity returns on Bank of England, Bank of Japan and ECB
announcement days are not statistically different from other days, including
in the home market. The paper is about stocks. Using it as "no
announcement-day premium" for G10 government-bond futures states a result the
paper did not test.

## Claim 9. Data: Tick Data, the ASX tick, Databento XEUR.EOBI

**Verdict: the Eurex, gilt and JGB trade-start dates are confirmed, with
exceptions. The $1,000 minimum is not on the price page; one symbol's full
history is listed at $1,250. The ASX 0.5 bp change on trade date 21 July 2025
is confirmed. Databento XEUR.EOBI history begins 10 March 2025. Confirmed.**

### Tick Data

Opened: https://www.tickdata.com/historical-market-data-products/futures-data/available-futures-data/
and https://www.tickdata.com/futures-faq/
The futures FAQ: "We have futures quote data available for all symbols
starting Jan-4-2010." Quote data are top of book and include the trades.
Trade-start dates are by symbol. From the interest-rate table:

| Contract on the page | Symbol | Trade start | Quote start |
|---|---|---|---|
| Euro-Bund 10-year | BN | Jan-97 | Jan-10 |
| Euro-Bobl 5-year | BL | Jan-97 | Jan-10 |
| Euro-Schatz 2-year | BZ | Mar-97 | Jan-10 |
| Euro-Buxl 30-year | BX | Sep-05 | Jan-10 |
| Long Gilt | GL | Jul-98 | Jan-10 |
| Japanese 10-year, JPX | JB | Jul-03 | Jan-10 |
| Canadian 10-year | CB | Apr-90 | Jan-10 |
| Australian 10-year | AX | Jul-01 | Jul-11 |
| Australian 3-year | AY | Jul-01 | Jul-11 |

"Eurex trades from 1997 and quotes from 2010" fits Bund, Bobl and Schatz
(Schatz trades start in March 1997). Buxl trades start in September 2005, not
1997. Long Gilt trades from July 1998. JGB trades from July 2003. Quotes for
those bond contracts start in January 2010, except the two ASX bond futures,
whose quotes start in July 2011. Canadian 10-year trades start in April 1990.
The page is tickdata.com. It names OneTick as a delivery format. A sentence
that Tick Data is owned by OneMarketData was not on the pages that rendered.

Opened: https://store.tickdata.com/prices?productMarketId=PRODUCT_MARKET.FUTURES_INDICES
Futures and indices price list: complete dataset $30,000; one year of all
symbols $4,650; all data for one symbol $1,250; one symbol-year $180; 15
symbol-years at $90 each; 30 symbol-years at $65 each; daily updates $180 per
symbol per year. No minimum order of $1,000 is printed. No price that differs
by contract (Bund versus gilt versus JGB) is printed. The $1,250 is the
listed full history of one symbol, not a $1,000 floor.

### ASX 3-year tick

Opened: https://www.asxonline.com/public/notices/2025/march/0281.25.03.html
and https://www.asxonline.com/content/dam/asxonline/public/notices/2025/june/3-year-bond-fact-sheet.pdf
ASX re-established the 3-year Treasury Bond Futures minimum price increment
at 0.005%, which is 0.5 basis point, from 0.01%, which is 1 basis point.
Effective at the night session on 18 July 2025, trade date 21 July 2025.
Notice 0281.25.03 says the tick had been widened from 0.5 bp to 1 bp in
October 2022. The commodity code on the draft specification is YT. Confirmed.

### Databento XEUR.EOBI

Opened: https://databento.com/blog/eurex-now-available
(5 November 2025). "Historical coverage begins on March 10, 2025." Dataset
id `XEUR.EOBI`. Usage-based rates "starting at $5.00/GB." The same post names
Euro-Bund, Euro-Bobl, Euro-Schatz and Euro-BTP among the contracts. Euro-Buxl
is not in that sentence. The catalog page
https://databento.com/catalog/xeur/XEUR.EOBI/futures/FESX
prints "Since 2025-03-10 UTC" for EURO STOXX 50 futures, which is the same
dataset start. Confirmed.

## Claims in the summary that the pages do not support

- The lead conclusion treats the Koijen 0.45 net Sharpe as post-2010 evidence.
  The bond sample in the paper is November 1983 to September 2012.
- "Turnover only 0.5-0.8 a year" is the smoothed strategy's 0.6. Current
  10-year carry turns over 1.4, and the slope turns over 2.3.
- Slope carry at two half-spreads is 0.29 in Table 9. The summary jumps from
  0.32 at one half-spread to 0.20 at five.
- Brooks and Moskowitz's 1.36 (t 2.49) is a regression coefficient. The value
  portfolio in that draft has a Sharpe of 0.65. The cross-country correlations
  in the summary are not the averages printed in the June 2019 draft.
- Gorman's "only rates carry and commodity curve carry" line is the 2018-2020
  window.
- Brusa, Savor and Wilson is an equity result. It does not show that ECB, BoE
  and BoJ days have no premium in bond futures.
- Soebhag et al. is real, and 1.19 versus 0.07 is in the abstract. "G10" and
  a net Sharpe were not.
- The euro auction band of about +2.0-2.3 bp, and the purchase offsets of
  about -5 to -7 bp, were not in Beetsma et al. (2016) or in Working Paper
  2927 as those figures. Beetsma et al. (2016) put the Italian crisis cycle
  at 13-17 bp.
- The £76.0 million gilt premium includes 22 tenders as well as 64 auctions.
- SG Trend's 0.28, on the only page that printed a 0.28 next to that index,
  is a MAR ratio on a blog, beside a -18.6% twelve-month return. It was not
  found as an SG Sharpe.
- Man AHL 0.25 is from 4 September 2012 on one share class, with a zero
  risk-free rate. Since May 1998 the same page prints 0.44. AQMIX 0.31 is
  multi-asset.
- Tick Data's listed full history of one futures symbol is $1,250, not a
  $1,000 minimum. Buxl trades start in 2005. ASX bond quotes start in July
  2011, not January 2010.

## Post-2010 net evidence for G10 rates sleeves

The live rates evidence the summary already uses is the one that checked out.
Jorion's HFR bank indices, 2010-2020, net of fees, put rates products,
including rates carry and rates momentum, in a 3% to 6% excess-return band
at 10% volatility. That is a bank swap index, not a desk backtest of Bund,
gilt, JGB and Australian bond futures.

No page opened here added a post-2010 net Sharpe for a duration-neutral G10
bond-futures sleeve that the summary missed. The academic Sharpes that look
like that sleeve, Koijen's 0.45 and Brooks and Moskowitz's value portfolio
at 0.65, are full-sample results that end before or are not split at 2010.
AQMIX and Man AHL are multi-asset trend funds. Their since-inception Sharpes
are not a rates-only sleeve, and Man's post-2012 window is 0.25 only after
setting the risk-free rate to zero.

Somogyi, Wallen and Xu is the G10 fact the auction section does not use:
over 1994-2021, the cumulative three-day move in 10-year yields around US
Treasury auctions is down, by 537 bp in the US and 490 bp across the G10
average, while a single component still explains about 95% of daily G10
10-year level variation. That is integration and a supply-window result. It
is not a trading Sharpe.

## What did not load

- The SSRN HTML page for abstract 7601879, on a direct fetch. The abstract
  text above is from the search retrieval of that URL.
- The NY Fed PDF, on a direct fetch. The basis-point table above is from the
  search retrieval of that PDF URL. The staff-report HTML page did load.
- An SG primary page stating a Sharpe of 0.28 for the SG Trend Index.
- A per-contract Tick Data price, and any sentence stating a $1,000 minimum
  order.
- The regression coefficients +1.97, +2.29, +2.55, +3.69, -5.23 and -6.63 in
  Beetsma et al. (2016) or ECB Working Paper 2927.
