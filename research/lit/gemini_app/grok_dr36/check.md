# DR#36 claim check (Grok, 2026-12-07)

Checked against pages opened on 2026-12-07. The object is Claude's summary
`research/lit/gemini_app/option_vrp_2026-12-07.md`, claims 1–7 in the brief.
No account was created and no terms page was accepted. A number is used only
if it rendered on a page that opened. Where a PDF text layer dropped a minus
sign or merged two headings, that is said. Quotes are the source's words and
are under fifteen words.

## Claim 1. Heston and Todorov: variance Sharpe about 2.97; ATM straddle +0.29 (10-year) and −0.21 (30-year)

**Verdict: partly supported.**

Paper: Steven L. Heston and Karamfil Todorov, "Exploring the Variance Risk
Premium Across Assets." The SSRN landing page also lists the title "The
Variance and Return Premiums across Assets" (SSRN 4373509, posted 4 March
2023, last revised 4 November 2025, 43 pages). The November 2025 PDF did not
open. What opened is the AFA submission text at
https://afajof.org/management/viewp.php?n=41580
and the ASSA January 2024 slides at
https://www.aeaweb.org/conference/2024/program/powerpoint/r5t36dhA.
It is a working paper in the pages that opened.

The 2.97 is the 10-year row only. Table A.1 and the slides print the long
hedged variance portfolio:

- 10-year: mean return −25.79 percent, Sharpe −2.97.
- 30-year: mean return −14.44 percent, Sharpe −1.41.

The body says "10 Year Treasury Notes have the lowest average return to
variance portfolios at −25.8% per month." A short of the 10-year portfolio is
+2.97. The 30-year variance Sharpe in the same table is 1.41 in absolute
value. The caption says means and standard deviations are in percent and
"Sharpe ratio is annualized." The sample caption is "generally from January
2006 to October 2020." Table 1's date columns, read in asset order, put CBOT
10-year at February 2006–April 2020 (120 observations) and 30-year at February
2006–March 2020 (127 observations).

The portfolio is daily delta-hedged and held to expiry. The text says options
have "28 days to expiration," or 29 or 30 days if the 28-day contract is
missing, and "daily-rebalanced portfolio returns using non-overlapping 28-day
periods." The hedge "sells 2/F² shares of the underlying" forward. Quote:
"our VIX² option portfolios are already delta-hedged every day."

Gross. The text says holding to expiration "reduces the impact of transaction
costs" because the book does not pay the spread on each roll. It also says
"the data on bid-ask spreads is of poor quality" and was not used as a
liquidity measure. No table subtracts a tick schedule. Calling +2.97 gross
matches that.

ATM straddle. Table A.1 and the matching slide ("VSR vs hedged VIX² returns
and ATM straddles") print a long at-the-money straddle next to the variance
book:

- 10-year: mean −6.14, Sharpe −0.29.
- 30-year: mean +5.18, Sharpe +0.21.

The report's +0.29 (10-year) and −0.21 (30-year) are those two Sharpes with
the sign flipped. The paper prints the long-straddle signs. The column is
labelled "SR" for the straddle. The annualised wording sits on the variance
table, and the straddle column is not given its own sentence.

Delta hedge of the straddle. The word "hedged" in the table title is attached
to the VIX² returns. The body mentions "approaches of delta-hedging a single
option or straddle" as other papers' methods. Whether this paper's own
straddle column is delta-hedged is not stated.

Settlement or mid. "The data comes from IVolatility" for options on CME,
NYMEX and ICE. Prices are "observed prices." Zero bids and zero open interest
are dropped. The text does not say settlement versus mid.

> "delta-hedged every day"

> "28 days to expiration"

> "reduces the impact of transaction costs"

> "bid-ask spreads is of poor quality"

> "at-the-money straddle returns"

## Claim 2. Dew-Becker, Giglio and Kelly: Treasury gamma premium about twice as large in OTM strangles, vega near zero

**Verdict: partly supported.**

Ian Dew-Becker, Stefano Giglio and Bryan Kelly, "Hedging macroeconomic and
financial uncertainty and volatility," *Journal of Financial Economics* 142(1),
October 2021, pages 23–45, doi:10.1016/j.jfineco.2021.05.053. The author PDF
opened:
https://stefanogiglio.org/papers/dew-becker-giglio-kelly-jfe-2021.pdf.
The ScienceDirect abstract matches the journal citation. Yes, it is the JFE.

Design, from the PDF. Nineteen CME futures-option markets, "closing settlement
prices," 1983–2015. In each market they build straddles and strangles "at
maturities of one to five months" and "measure two-week holding period
returns." A strangle here is long a put and a call "one standard deviation"
out of the money, "with the delta set to zero." US Treasury bond futures are
one of the nineteen markets (Figure 1 plots them next to the S&P 500 and crude
oil). They are inside the financial group.

The twice-as-large sentence is across markets, not a Treasury-only ratio:

> "premiums for strangles are about twice as large"

The same paragraph: "Every single point estimate is now negative" for the
strangle gamma premium, and the financial-underlying average is −1.54. No
Treasury-only strangle-to-straddle ratio rendered.

Vega. The abstract says "the return premium for gamma is negative, while that
for vega is positive." For nonfinancials the uncertainty (vega) Sharpe is
0.43. For financial underlyings the text says the average Sharpe ratios "tend
to be near zero or weakly negative," and the group mean is "close to zero."
That near-zero statement is the financial group, which includes Treasury
bonds. A Treasury-only vega Sharpe did not render.

> "return premium for gamma is negative"

> "tend to be near zero or weakly negative"

> "closing settlement prices"

## Claim 3. Bakshi, Crosby, Gao and Hansen: 630 weekly OZN cycles, 2011–2023, negative OTM call and put excess returns

**Verdict: partly supported. The negative OTM excess returns are in the 2023 JFE abstract and in a 2019 draft with moneyness figures. The 630 weekly cycles, the 2011–2023 window, and any delta-hedged result were not found.**

Published paper: Gurdip Bakshi, John Crosby, Xiaohui Gao and Jorge W. Hansen,
"Treasury option returns and models with unspanned risks," *Journal of
Financial Economics* 150(3), December 2023, article 103736,
doi:10.1016/j.jfineco.2023.103736. The ScienceDirect page opened to the
abstract and section leads. The typeset PDF did not open.

The abstract says "average excess returns of out-of-the-money puts and calls
on bond futures are negative, both unconditionally and conditionally on
economic states." The highlights add that the average is "more pronounced for
deeper out-of-the-money options," on 10-year and 30-year Treasury bond
futures. No table of magnitudes, no cycle count, and no delta hedge rendered
on that page.

The 2019 draft that opened is the AEA 2020 preliminary paper, dated 27
December 2019, three authors (Hansen is not yet a coauthor), title "Unspanned
Risks, Negative Local Time Risk Premiums, and Empirical Consistency of Models
of Interest-Rate Claims":
https://www.aeaweb.org/conference/2020/preliminary/paper/yFy2TQ3h.
It is the predecessor: same result, and the authors say an earlier title was
"A Result and Finding to Differentiate Among Models of Interest-Rate Claims."
It is not the typeset 2023 article.

That draft, CME settlement prices, shortest-maturity option, average maturity
27.3 days, held over the expiration cycle. Sample: 10-year from 22 July 1991
to 24 December 2018, 330 cycles; 30-year from 24 December 1990 to 24 December
2018, 337 cycles. Moneyness buckets are 1%, 3% and 5% out of the money. The
text says the 5% OTM puts and calls are "highly negative," then prints
"an average of 93%" and "an average of 91%" over 27.3 days, not annualised.
The 3% and 1% put averages are printed as 71% and 41%; the 3% and 1% call
averages as 76% and 11%. The minus signs are not in the extracted text; the
sentence says the averages are negative. "The bid and ask option prices are
not reported separately." The return is the hold-to-expiry option return
(payoff over settlement price, minus one). No delta hedge is applied.

> "both negative"

> "highly negative"

> "settlement price of options"

> "not reported separately"

The 2024/2025 paper is a different study. Gurdip Bakshi, John Crosby, Xiaohui
Gao and Jorge Wolfgang Hansen, "A Theory of Small Maturity Effects and Data
Realities of 7DTE Treasury Options across Tenors," SSRN 4959006, dated 17
September 2024, 59 pages. The SSRN abstract and the OptionMetrics research
note of 17 January 2025 opened. They describe weekly (7-day) Treasury options,
a right-shift in the 30-year risk-neutral distribution, and the sign of return
skewness. The PDF did not open. The abstract does not report buyer excess
returns, a cycle count of 630, or the window 2011–2023.

A search for "630" with these authors and weekly OZN cycles returned no page
that states it.

## Claim 4. Choi, Mueller and Vedolin: variance-swap Sharpe almost two after costs and margin; delta-hedged ATM straddle Sharpe; sample end

**Verdict: partly supported.**

Hoyong Choi, Philippe Mueller and Andrea Vedolin, "Bond Variance Risk
Premiums," *Review of Finance* 21(3), May 2017, pages 987–1022,
doi:10.1093/rof/rfw072. The journal page opened to the abstract. The typeset
PDF did not open. Table numbers below are from the accepted manuscript at
https://wrap.warwick.ac.uk/id/eprint/94008/1/WRAP-bond-variance-risk-premiums-Mueller-2017.pdf
(November 2016), which the Warwick record ties to the 2017 article.

The phrase is real. The abstract: "Shorting a variance swap produces an
annualized Sharpe ratio of almost two." The manuscript says the one-month
short earns "around 20% per month" (21.2% on 30-year, t 8.98; 27.6% on
10-year, t 12.71; 18.7% on 5-year, t 6.61) and "the associated annual Sharpe
ratio is just below two."

"After costs and margin" is a second sentence, not a restatement of "almost
two." The abstract says the returns "remain highly statistically significant
even when accounting for transaction costs and margin requirements." In the
manuscript, bid-ask cuts average returns "by around 3%" and "Annualized Sharpe
ratios remain above one." The margin section says average returns and Sharpe
ratios "remain significant and economically large." It does not reprint
"almost two" after either adjustment.

Delta-hedged ATM straddle. The manuscript compares the variance swap with "a
delta-hedged at-the-money straddle." For the 10-year, "the average return
… is around −7%" with "t-statistic of 4.91" and "the annualized Sharpe ratio
is around 1.05." That Sharpe is on the long straddle. The text calls it
"about half in size compared to the GTVS."

Sample. Baseline results use "a sample starting in June 1990." The data
paragraph: 30-year from October 1982, 10-year from May 1985, 5-year from June
1990, "to May 2012." The common window is June 1990–May 2012.

> "annualized Sharpe ratio of almost two"

> "just below two"

> "Sharpe ratios remain above one"

> "Sharpe ratio is around 1.05"

> "starting in June 1990"

## Claim 5. Any post-2012 measured P&L of a short delta-hedged OTM Treasury futures strangle or iron condor

**Verdict: not found.**

Searches on 2026-12-07, web and X, for a measured (not model) profit and loss
of a short delta-hedged out-of-the-money Treasury futures strangle or iron
condor after 2012 returned no such sample. An X keyword search for iron
condor or strangle with OZN or "treasury options" returned no posts.

Nearby objects that are not this claim:

- Dew-Becker, Giglio and Kelly (claim 2) estimate factor premiums from long
  one-standard-deviation strangles, two-week holds, settlement prices,
  1983–2015. That sample overlaps 2012–2015. It is not a short iron-condor
  book and it is not split after 2012.
- Bakshi, Crosby, Gao and Hansen (claim 3) report long unhedged OTM option
  holding returns. The draft that opened ends in December 2018. It is not a
  delta-hedged strangle.
- CME Group, "Speculative Strategies with Treasury Options" (November 2013),
  https://www.cmegroup.com/education/files/speculative-strategies-with-treasury-options.pdf,
  works one December 2013 10-year example. It is a single illustration, not a
  measured sample.

Equity and SPX iron-condor backtests that did appear are a different
underlying.

## Claim 6. Friday weekly and monthly OZN options allow contrary instructions after the 14:00 CT settlement; Monday–Thursday weeklies do not

**Verdict: supported.**

The 10-year note option (Globex ZN, the contract the brief calls OZN) is CBOT
Rulebook Chapter 19A. The May 2025 certification reprints the chapter:
https://www.cmegroup.com/content/dam/cmegroup/market-regulation/rule-filings/2025/5/25-178.pdf
(CBOT submission 25-178, filed 20 May 2025). Rule 19A02.A is "Exercise."

For quarterly, serial and Friday weekly options the rule exercises an
in-the-money option automatically "in the absence of contrary instructions,"
delivered "no later than 5:30 p.m." A call is in the money when "the daily
settlement price" of the underlying future is strictly above the strike. The
PDF text layer merges the heading of that paragraph with the next sentence, so
the exclusion list as extracted is not reliable on its own.

For Monday, Tuesday, Wednesday and Thursday weeklies, Rule 19A02.A.2 through
19A02.A.5 say the clearing house exercises the option if it expires in the
money and abandons it if it expires out of the money, and "no such option that
expires out of the money shall be exercised." The Tuesday and Thursday
contract specifications in the same filing (Chapter 19A for the 6½-to-8-year
note future, code ZN) say trading "terminates … at 2:00 p.m. Central Time" and
"no allowance for contrary instruction," with automatic exercise against "the
daily settlement price."

CME's expiration guide, which includes Tuesday and Thursday, states the clock
in one place:
https://www.cmegroup.com/articles/2023/interest-rate-options-expirations.html.
"All options that expire on a Friday allow contrary instructions," due by
"5:30 p.m. CT." Treasury quarterly, serial and Friday weekly options "are
marked against the settlement price of their underlying futures at 2:00 p.m.
CT" and "can still be traded on Globex until 4:00 p.m. CT." "Unlike Friday
Weekly options or quarterly/serial options, contrary instructions are not
allowed for Monday, Tuesday, Wednesday or Thursday Weeklies," and "trading on
these options stops immediately at 2:00 p.m."

The June 2025 FAQ says the same:
https://www.cmegroup.com/articles/faqs/faq-new-treasury-options-for-each-day-of-the-week.html.

"Monthly" in the claim is the quarterly and serial options. The rulebook uses
those two words. Both expire on a Friday and sit in the contrary-instruction
group.

One extra fact the claim does not use. On Friday expiries the guide abandons
both at-the-money calls and puts. On Monday–Thursday weeklies an at-the-money
call is auto-exercised and an at-the-money put is abandoned. Rule 19A02.A
matches that: for the weekday weeklies a call is in the money if the
settlement is "at or above" the strike.

> "in the absence of contrary instructions"

> "no later than 5:30 p.m."

> "no allowance for contrary instruction"

> "not allowed for Monday, Tuesday, Wednesday or Thursday"

> "allow contrary instructions"

## Claim 7. Weekly listing dates: Friday January 2011, Wednesday 2017-06-05, Monday 2023-10-30, Tuesday and Thursday 2025-06-15

**Verdict: partly supported. Three dates match the trade date. The Tuesday and Thursday date in the claim is the Sunday effective date; the first trade date in the same notice is 16 June 2025.**

Friday weeklies, January 2011. CME's historical first-trade table lists
"Weekly Treasury Options" options on 23 January 2011:
https://www.cmegroup.com/media-room/historical-first-trade-dates.html.
The Globex notice of 3 January 2011 says "Weekly Treasury Options" are
"Effective Sunday, January 23" for "trade date, Monday, January 24," including
10-year notes, symbols ZN1–ZN5:
https://www.cmegroup.com/tools-information/lookups/advisories/electronic-trading/20110103.html.
The month is January 2011. CME's own table uses the Sunday date; the notice
uses Monday 24 January as the trade date.

Wednesday weeklies, 5 June 2017. Clearing advisory 17-179 lists "Trade Date
Monday, June 5, 2017" for Wednesday weekly options on 10-year note futures,
codes WY1–WY5:
https://www.cmegroup.com/notices/clearing/2017/05/Chadv17-179.pdf.
Market-surveillance notice MSN06-01-17B says the same "trade date Monday, June
5, 2017," citing SER-7907R:
https://www.cmegroup.com/notices/market-regulation/2017/06/MSN06_01_17B.pdf.

Monday weeklies, 30 October 2023. SER-9623 (3 October 2023): "Effective
Sunday, October 29, 2023, for trade date Monday, October 30, 2023," Monday
weekly options on the 6½-to-7¾-year note future, Chapter 19A, codes VY1–VY5:
https://www.cmegroup.com/notices/ser/2023/10/SER-9623.pdf.
Clearing advisory 23-298 has effective date 30 October 2023:
https://www.cmegroup.com/notices/clearing/2023/10/Chadv23-298.html.

Tuesday and Thursday weeklies. SER-9566 (20 May 2025) and SER-9566R (22 May
2025): "Effective Sunday, June 15, 2025 for trade date Monday, June 16, 2025,"
including the 10-year note option, Chapter 19A, codes GY1–5 and HY1–5:
https://www.cmegroup.com/content/dam/cmegroup/notices/ser/2025/05/ser-9566.pdf
and
https://www.cmegroup.com/content/dam/cmegroup/notices/ser/2025/05/ser-9566r.pdf.
CME's later article says "the recent listing of Tuesday and Thursday WTOs on
June 16, 2025" and "We listed Tuesday and Thursday WTOs on Monday, June 16,
2025":
https://www.cmegroup.com/articles/2025/trade-event-risk-with-tuesday-and-thursday-weekly-options-on-treasury-futures.html.
The CME Interest Rates account posted the trade date on 20 May 2025:
https://x.com/Interest_Rates/status/1924838192626155856
("Coming June 16").

> "Weekly Treasury Options"

> "Trade Date Monday, June 5, 2017"

> "trade date Monday, October 30, 2023"

> "Effective Sunday, June 15, 2025 for trade date Monday, June 16, 2025"

> "on Monday, June 16, 2025"

## What this means for the VRP-1 design

The published premium that is large and daily delta-hedged is the Heston–Todorov
variance portfolio (short 10-year Sharpe 2.97, gross, 28-day, through early
2020), not the ATM straddle. The straddle benchmark in that paper is about
0.3 in absolute Sharpe, and the paper does not say it is delta-hedged. The
Choi–Mueller–Vedolin delta-hedged 10-year ATM straddle Sharpe is about 1.05 on
the long, sample ending May 2012, against a variance-swap Sharpe they describe
as just below two before costs and still above one after the bid-ask. No
opened page measures a short delta-hedged 20-delta Treasury strangle with
5-delta wings. The Friday contrary-instruction window is a real rulebook fact
for a settlement backtest of Friday-expiring OZN options.
