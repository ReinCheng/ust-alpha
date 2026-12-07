# DR#37 claim check (Grok, 2026-12-07)

Checked against pages opened on 2026-12-07. The object is Claude's summary
`research/lit/gemini_app/sofr_vrp_2026-12-07.md` and the nine claims in the
brief. No account was created and no terms page was accepted. A number is
used only if it rendered on a page that opened. Where a PDF text layer
dropped a decimal or mixed two columns, that is said. Quotes are the
source's words and are under fifteen words.

The existing card of the February 2021 working paper is
`research/lit/event_variance/grok/cards.md`. This note confirms that card
and records only what the re-read adds or corrects. The same-day STIR card
is used as a cross-check, not as a substitute for a page opened here.

## Claim 1. Bauer, Lakdawala and Mueller, Table C.3

**Verdict: supported, with two corrections to the note in Claude's summary.**

Paper read: Michael D. Bauer, Aeimit Lakdawala and Philippe Mueller,
"Market-Based Monetary Policy Uncertainty", Federal Reserve Bank of San
Francisco Working Paper 2019-12, version 20 February 2021:
https://www.frbsf.org/wp-content/uploads/wp2019-12.pdf.
The online appendix dated 24 September 2021 agrees on the table:
https://www.michaeldbauer.com/files/mpu_online_appendix.pdf.
The author page identifies the journal article as *Economic Journal*, May
2022, DOI 10.1093/ej/ueab086. The typeset journal PDF was not opened. Table
numbers below are from the working paper and that appendix, not from the
journal pages. SSRN 3371160, last revised 4 January 2022, still said
"forthcoming" and was not used for a cell.

Table C.3 is one-day at-the-money Eurodollar straddles, close the day before
a scheduled meeting to the close on the meeting day. Sample January 1994 to
September 2020, excluding July 2007 to June 2009. Observations: 197 meetings
for ED1–ED5 and 194 for ED6. Prices are daily settlement prices. Costs are
"not systematically" included. The printed means and t-statistics are for
the long straddle. The Sharpe column is "calculated for short straddles" and
"annualized by multiplying by 8".

Not delta-hedged. The footnote says a delta-neutral book is "in our case not
necessary".

Relative returns, percent, long straddle. Columns are mean, median, standard
deviation, skewness, kurtosis, t, and the short Sharpe.

| Contract | Mean | Kurtosis | t | Short Sharpe |
|---|---:|---:|---:|---:|
| ED1 | −9.1 | 5.5 | −10.8 | 2.2 |
| ED2 | −4.5 | 7.6 | −10.5 | 2.1 |
| ED3 | −3.0 | 7.4 | −9.2 | 1.8 |
| ED4 | −2.3 | 19.4 | −7.8 | 1.6 |
| ED5 | −2.1 | 23.5 | −8 | 1.6 |
| ED6 | −1.6 | 14.7 | −6.8 | 1.4 |

The ED5 t-statistic rendered as "−8", not "−8.0". The prior card wrote
−8.0. That second decimal was not in the text layer on this re-read.

Absolute returns, basis points, long straddle. Means are −1.3, −1.3, −1.4,
−1.4, −1.4, −1.3 for ED1–ED6. The prose says "around -1.4 bps". Kurtosis in
this column is 6.3, 6.7, 5.6, 6.7, 8, 6.7. Absolute t-statistics rendered as
−10.2, −10, −8.6, −8.7, −8.5, −7.9. Absolute short Sharpes rendered as 2.1,
2, 1.7, 1.7, 1.7, 1.6. Trailing zeros are what the text layer dropped. They
are not filled back in.

What differs from Claude's note (gross Sharpe 1.6–2.1, t 6.8–10.8, kurtosis
5.5–23.5, about +1.3 to +1.4 bp):

- The relative-return short Sharpes print as 1.4 to 2.2, not 1.6 to 2.1.
  The 1.6–2.1 band is the absolute-return short-Sharpe column.
- t of 6.8 to 10.8 matches the relative-return column. Absolute |t| runs
  from 7.9 to 10.2, with ED2 printed as 10.
- About +1.3 to +1.4 bp a meeting is the short of those absolute means.
- Kurtosis 5.5 to 23.5 is the relative-return column only. The column header
  says "Kurtosis". The prose says "high excess kurtosis". Absolute kurtosis
  is about 5.6 to 8.

The spread sentence is in the working paper: quoted spreads of "0.5 to 1.0
basis points" would "eat up most of the returns". The next clause says costs
in liquid markets "tend to be much lower than quoted bid-ask spreads". The
prior card already had the 0.5–1.0 sentence. This re-read does not change it.

> "in our case not necessary"

> "annualized by multiplying by 8"

> "0.5 to 1.0 basis points"

> "eat up most of the returns"

> "high excess kurtosis"

## Claim 2. Baxa et al. (2023), FOMC uncertainty decline including 2007–2009

**Verdict: supported, as a discussion-paper comment, with one caveat.**

Jaromir Baxa, Nino Buliskeria, Ali Elminejad, Tomas Havranek, Zuzana
Havrankova and Suranjana Kundu, "A comment on Bauer, Lakdawala, Mueller:
Market-Based Monetary Policy Uncertainty (2022)", I4R Discussion Paper
Series 77, Institute for Replication, 2023:
https://ideas.repec.org/p/zbw/i4rdps/77.html.
This is not a journal article.

The RePEc abstract that opened says the uncertainty cycle "is confirmed when
the crisis period is included". It also says the cycle "does not appear" if
the Husted, Rogers and Sun (2020) index or the Baker, Bloom and Davis (2016)
index replaces the option measure. The abstract says the replication had
"Matlab version-specific issues".

The abstract does not print the years 2007–2009. Those years, and the
sentence that the fall "is even higher", were in the first open of
https://www.econstor.eu/bitstream/10419/278111/1/I4R-DP077.pdf.
A later open of that PDF returned a bot wall and did not repeat them. The
year range is not re-confirmed on the page that rendered cleanly.

> "confirmed when the crisis period is included"

> "does not appear"

## Claim 3. Chaput and Ederington (2005)

**Verdict: partly supported.**

The numbers are in the August 2002 working paper, not in a journal PDF that
was opened. J. Scott Chaput and Louis H. Ederington, "Volatility Trade
Design", University of Oklahoma working paper, August 2002, © 2002:
https://www.ou.edu/dam/price/Finance/CFS/paper/pdf/Ederington.pdf.
Six strategies: straddles, strangles, guts, butterflies, iron butterflies
and condors.

The journal article exists. RePEc:
https://ideas.repec.org/a/wly/jfutmk/v25y2005i3p243-279.html.
*Journal of Futures Markets* 25(3), March 2005, pages 243–279. The published
abstract adds option/asset combinations as a seventh strategy. The Wiley
abstract page did not open on the re-try. The RePEc abstract does not print
73.1%, 53.9% or 63.0%. The published version may differ because of that
seventh strategy.

From the working paper. The market is Eurodollar options on futures. The
observer is "at the periphery of the Eurodollar option and futures pits".
Trades of 100 or more contracts, 385 of 459 days in May 1994–May 1995,
April–September 1999, and March–July 2000. "Floor" here is the pit sample,
not an electronic-versus-floor split.

The working-paper abstract: straddles are 73.1% of large volatility trades,
strangles 20.8%, butterflies 4.7%. The body says "53.9% of straddles and
63.0% of strangles are short volatility". Table 8, "Percent Short Volatility
Positions", prints 53.9% for straddles (n = 1751). The strangle-by-gap cells
are 66.7%, 64.2%, 63.2% and 45.6%. There is no single 63.0% cell. 63.0% is
the text's all-strangle figure. Footnote 16 repeats both figures.

Implied versus realised is one qualitative sentence: "implied volatilities
generally exceed actual volatility". No IV-minus-RV table was in the pages
read. They cannot split opening trades from closing trades. The short share
of new positions "are even higher", but "the percentages are unclear."

> "53.9% of straddles and 63.0% of strangles"

> "implied volatilities generally exceed actual"

## Claim 4. Duyvesteyn and de Zwart (2015), Sharpe 1.31, 0.95, 1.42

**Verdict: partly supported. 0.95 is printed. 1.31 and 1.42 were not found.**

Johan Duyvesteyn and Gerben de Zwart, "Riding the swaption curve", *Journal
of Banking & Finance* 59 (2015), 57–75, DOI 10.1016/j.jbankfin.2015.05.012.
SSRN 2008841. Design, from the abstract: long-short at-the-money straddles
in USD, JPY, EUR and GBP, both delta–vega and delta–gamma neutral. That is
a calendar straddle.

The ScienceDirect page, opened in the first half and matched by a later
search extract of the same URL, prints the four-market average:

- 3-versus-12-month delta–gamma: return 1.89%, t-statistic 4.33, annualised
  Sharpe 1.35.
- Same pair, delta–vega: return 1.14%, t-statistic 3.69, annualised Sharpe
  0.95.
- 3-versus-6-month: SABR return 0.89%, Sharpe 0.60; Black return 0.85%,
  Sharpe 0.54.

A direct re-open of the ScienceDirect URL failed at the end of this check.
The 1.35 and 0.95 figures are from the earlier successful open of that page.
The same extract prints: after break-even costs versus expected trading
costs, the returns "are not realizable by investors". The Scribd HTML of the
paper prints the same sentence. Full result tables behind the paywall were
not opened. 1.31 and 1.42 are not on the page, the SSRN abstract, the
RePEc record, or the TopQuants slides of 18 November 2015. A search of those
slides for those three Sharpes returned no match. Axis labels on the slides
are not Sharpes.

> "are not realizable by investors"

## Claim 5. Shirokawa et al. (2025)

**Verdict: the paper exists. The cost sentence is supported at abstract
level for one strategy. The title is not "calendar straddles".**

Hiroaki Shirokawa, Kohei Yamaguchi, Takahiro Obata and Ryuta Sakemoto,
"USD Interest Rate Swaption Strategies During the Unconventional Monetary
Policy and Pandemic Eras", *Journal of Futures Markets* 45(3), 2025, pages
208–223. First published 20 January 2025. Print March 2025. DOI
10.1002/fut.22561.
https://onlinelibrary.wiley.com/doi/10.1002/fut.22561.
EconPapers and the authors' researchmap record agree on the volume, issue
and pages. The full text was not opened.

The design in the abstract is "long–short portfolio swaption straddles using
longer tenors and maturities". That is a fair description of a calendar
straddle. It is not the title. The equally weighted strategy "generates a
higher Sharpe ratio" than the delta–gamma neutral strategy in the
unconventional-policy window, and that result is "robust, including
transaction costs." No Sharpe number is on the abstract. The cost sentence
is for that equally weighted result, not for every strategy in the paper.

> "robust, including transaction costs"

> "long–short portfolio swaption straddles"

## Claim 6. Fallon, Park and Yu (2015), fixed-income VRP Sharpe about 0.5

**Verdict: the 0.5 figure was not found. The paper, and an overall short-vol
Sharpe of about 1.0, are supported.**

William Fallon, James Park and Danny Yu, "Asset Allocation Implications of
the Global Volatility Premium", *Financial Analysts Journal* 71(5), 1
September 2015, pages 38–56, DOI 10.2469/faj.v71.n5.4.
https://rpc.cfainstitute.org/research/financial-analysts-journal/2015/asset-allocation-implications-of-the-global-volatility-premium.

The abstract says shorting volatility has a "Sharpe ratio of approximately
1.0" and substantial tail risk. A modest allocation raises the combined
portfolio Sharpe "by 12%." The full article is CFA member content and was
not opened. Searches for a fixed-income, swaption or interest-rate Sharpe of
about 0.5 in this paper did not return a table cell. No opened page printed
that 0.5.

> "Sharpe ratio of approximately 1.0"

## Claim 7. CME facts

### SER-9596, tick change on 21/22 September 2025

**Verdict: the effective date is supported. The tick table did not render
cleanly.**

https://www.cmegroup.com/content/dam/cmegroup/notices/ser/2025/08/ser-9596.pdf,
dated 21 August 2025, SER 9596. It amends Rule 460A01.C, minimum
fluctuations, for options on Three-Month SOFR futures. The notice says
"Effective Sunday, September 21, 2025" for "trade date Monday, September 22,
2025", pending CFTC review. A later sentence that stayed attached: contracts
"with less than one (1) year to expiration", excluding mid-curve options
under Rules 460A01.D.3–D.7, are the ones affected.

The extracted table mixes the current and amended columns. Both 0.0025 and
0.005 appear, including the old premium test. This check does not
reconstruct the post-amendment grid from that extract. A separate 2026 CME
article, opened the same day, prints a minimum-fluctuation row with 0.0025
on the four nearest quarterlies and on serials, and 0.005 with a 0.0025
cabinet on "All other Quarterly". That row is an article exhibit, not the
SER table.

> "Effective Sunday, September 21, 2025"

> "trade date Monday, September 22, 2025"

> "less than one (1) year to expiration"

### SER-9379 and May 2024 fees of USD 0.89 and 0.69

**Verdict: not found.**

Searches for "SER-9379" and "SER#: 9379" returned no CME notice with that
number. An X search for the same notice, latest posts, returned no posts.
Nearby notices that did appear (fee amendments in other products) do not
print these SOFR option dollars. A May 2024 CME fee file found in the search
is an agricultural and equity schedule, not these cells.

The same dollar amounts are on a later schedule, already recorded in
`research/lit/stir_options/grok/sources.md`: the CME interest-rate workbook
dated 23 November 2026, non-member Globex options USD 0.89 and
exercise/assignment on the options line USD 0.69. That workbook was not
re-opened for this check. It is not SER-9379 and it is not a May 2024
notice.

### SOFR option daily settlement

**Verdict: supported.**

https://www.cmegroup.com/confluence/display/EPICSANDBOX/CME%2C+CBOT%2C+NYMEX%2C+COMEX+Daily+Option+Settlement+Procedures
resolved to the CME client wiki. Out-of-the-money settlements come from
market activity. After the futures settlement, implied-volatility skews and
that futures price derive the option settlements. "In-the-money options are
settled automatically" by "the put-call parity equation", with cost of carry
rounded to the futures minimum increment. The interest rate is the SOFR-curve
rate for that expiration, except E-mini S&P 500 options. The algebraic
formula was not in the text.

Under "3-Month SOFR Options Settlement Guidelines", the items that rendered
are: (1) outright orders, out of the money only; (2) straddles, at the money
only, no contingent futures; (3) strangles equidistant from at the money;
(4) call and put spreads, out of the money or at the money; (5) butterflies,
iron butterflies and 1x2 ratios; then (8) intermonth straddles at the money
and call or put spreads out of the money. The extract jumped from item 5 to
item 8. Items 6 and 7 were not in that window and are not restated here.
Notes that rendered: orders outside the list are ignored; "No spreads with 2
or more legs that are in-the-money"; no spread with a cabinet-offered leg;
put-call parity is not to be violated; orders must be "openly bid or offered
at least two minutes prior to the close"; "Settlements should reflect
mid-market prices whenever possible."

> "put-call parity equation"

> "two minutes prior to the close"

> "reflect mid-market prices whenever possible"

### Venue split and open interest in December 2026

**Verdict: not confirmed on the file that opened.**

https://www.cmegroup.com/reports/sofr-market-overview-report.pdf opened as
the report as of 30 October 2026. Headers include "as of: 10/30/26". A later
fetch of the same URL failed with a send error. A search index of the same
URL, marked published 5 December 2026, printed a December table. Those
December lines were not in the PDF text that rendered. Pattern searches for
12/04/2026, 40,329,884, 39.4 and 58.1 found no match in the opened file.

What the opened file supports, 30 October 2026:

- Options volume 2,092,064. Globex 500,436, floor 1,581,628, block 10,000.
- Options open interest 36,369,626. Futures open interest 14,625,604.
  Combined open interest 50,995,230.
- October month-to-date average options volume 1,064,597. Venue shares:
  Globex 350,083 (32.9%), floor 687,530 (64.6%), block 26,984 (2.5%).
- The December 2026 contract month had options open interest of 16,673,139
  on that date, 45.8% of options open interest. That is one expiry, not
  total open interest.

The report's "floor about 58%, Globex 39%, block 2.5%" and "about 40
million" in December 2026 are the unconfirmed search-index rows (4 December
2026 options open interest 40,329,884; month-to-date Globex 39.4%, floor
58.1%, block 2.5%). They are not graded as supported. Floor is the largest
venue, and the block share is 2.5%, in the October window that did open.
"About 40 million" is not the 36.4 million on 30 October.

A different page, the 2026 CME article opened the same day, says first-quarter
2026 open interest "reached a massive 42 million contracts", with no table.
That is not the December claim.

A search extract of the November month-end CME open-interest report was not
opened as a full page and is not used as a December number.

### Nearby and deferred monthly options, 17 June 2024

**Verdict: supported. The trade date is 17 June 2024. Globex opened the
prior Sunday.**

CME submission 24-204, filing date 29 May 2024:
https://www.cmegroup.com/content/dam/cmegroup/market-regulation/rule-filings/2024/5/24-204_4.pdf.
"Four (4) Nearby and Four (4) Deferred Monthly Options on Three-Month SOFR
Futures", "effective on Sunday, June 16, 2024, for trade date Monday, June
17, 2024", on Globex, ClearPort and the floor.

> "trade date Monday, June 17, 2024"

### Three-, six- and nine-month mid-curves delisted

**Verdict: supported. The filing date is 13 May 2024, effective immediately.**

CME submission 24-211:
https://www.cmegroup.com/content/dam/cmegroup/market-regulation/rule-filings/2024/5/24-211.pdf.
Filing date 13 May 2024. Delisting of three-, six- and nine-month mid-curve
options on Three-Month SOFR futures, codes TS2, TS3 and TS4, chapter 460A.
The heading says "Delisting (No Open Interest)". Removed from Globex, the
trading floor and ClearPort, "effective immediately."

> "effective immediately"

## Claim 8. Policy facts for 2025–2026

**Verdict: all three are supported. The GDP figure is the second estimate.**

Federal Reserve implementation note and statement, 16 September 2026:
https://www.federalreserve.gov/monetarypolicy/files/monetary20260916a1.pdf.
The Committee "approved the following statement" by a "12 – 0 vote" and
decided to "raise the target range" "by 1/4 percentage point to 3-3/4 to 4
percent". The implementation note of that date sets interest on reserve
balances at 3.90 percent effective 17 September 2026, the standing reverse
repo rate at 3.75 percent, and primary credit at 4.0 percent. A 25 bp hike
to 3.75–4.00% is what the statement says.

Bureau of Economic Analysis, "Personal Income and Outlays, October 2026",
release 25 November 2026, BEA 26–51:
https://www.bea.gov/news/2026/personal-income-and-outlays-october-2026.
"the PCE price index for October increased 3.8 percent" from a year earlier.
Core PCE "increased 3.3 percent from one year ago." Both rose 0.3 percent
on the month.

Bureau of Economic Analysis, "Gross Domestic Product (Second Estimate) and
Corporate Profits (Preliminary), Third Quarter 2026", release 25 November
2026, BEA 26–50:
https://www.bea.gov/news/2026/gdp-second-estimate-and-corporate-profits-3rd-quarter-2026.
Real GDP "increased at an annual rate of 4.3 percent" in the third quarter
of 2026. The table prints advance 3.4 and second estimate 4.3, "revised up
0.9 percentage point". This is not a third estimate. The page that opened
does not itself date the third estimate. As of 7 December 2026 the 4.3%
figure on the official page is the second estimate.

> "by 1/4 percentage point to 3-3/4 to 4 percent"

> "PCE price index for October increased 3.8 percent"

> "increased at an annual rate of 4.3 percent"

## Claim 9. Last trading time on the expiry Friday

**Verdict: partly supported.**

Chapter 460A, as posted:
https://www.cmegroup.com/rulebook/CME/V/450/460A/460A.pdf.

Rule 460A01.J.1: quarterly standard, serial standard, quarterly mid-curve,
serial mid-curve and monthly options "shall terminate at the close of
trading on the Friday preceding the third Wednesday". A holiday moves that
to the preceding business day. If the underlying futures market does not
open, trading extends to the next day it is open. The rule does not print
"4:00 p.m." or "16:00".

Rule 460A02.A: an exercise notice must be presented "by 5:30 p.m. on the day
of exercise." In-the-money options are exercised automatically unless
contrary instructions arrive "no later than 5:30 p.m. on the last day of
trading." In the money means the futures settlement "lies strictly above"
the strike for a call, or "strictly below" for a put. The 17:30 Central
exercise cutoff is in the rule. The rule text that rendered does not add the
letters "CT" next to 5:30 p.m.

The clock for the close is on the education pages, not in 460A01.J. The 2022
"Trading SOFR Options" page says trading "terminates at close of trading –
typically 4pm" on the Friday before the third Wednesday, and prints Globex
hours "5pm to 4pm, Sun-Fri":
https://www.cmegroup.com/education/articles-and-reports/trading-sofr-options.html.
The 2026 article says the same Friday "typically is the close of Globex
trading" and prints Globex hours "5:00 p.m. – 4:00 p.m. CT, Sunday through
Friday":
https://www.cmegroup.com/articles/2026/sofr-options-the-new-criteria-to-hedge-interest-rate-risk.html.

So 16:00 Central is the usual Globex close, stated as "typically 4pm". It is
not a time printed inside Rule 460A01.J. The 17:30 exercise cutoff matches
Rule 460A02.A.

> "at the close of trading on the Friday"

> "by 5:30 p.m. on the day of exercise"

> "typically 4pm"

## Gaps

X was searched for SER-9379. No posts came back. No opened X post supplied
the venue split, the December open-interest figure, or the fee cells. News
items that mention a "$40 million" SOFR option premium are a premium on one
position, not exchange open interest, and were not used.

Journal PDFs not opened: *Economic Journal* 2022 for Bauer, *Journal of
Futures Markets* 2005 for Chaput and Ederington, the full *Journal of
Banking & Finance* tables for Duyvesteyn, the full Shirokawa article, and
the full Fallon article. The EconStor PDF of Baxa et al. did not re-render
after the first extract. The December SOFR overview table remains unconfirmed
because the file that opened is dated 30 October 2026.
