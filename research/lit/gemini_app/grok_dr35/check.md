# DR#35 number check (Grok, 2026-12-07)

Checked against pages opened on 2026-12-07. The object is Claude's summary
`research/lit/gemini_app/rates_strategies_2026-12-07.md`. No account was
created and no terms page was accepted. A number is used only if it rendered
on a page that opened. Where a PDF text layer scrambled a table, that is said.
The full Gemini report is not in the repo, so a figure the summary attributes
to the report's own estimate is marked not verified.

## Claim 1. Heston and Todorov, 10-year gross Sharpe 2.97 and 30-year 1.41

**Verdict: the printed annualised Sharpes are -2.97 (10-year) and -1.41
(30-year) on the long variance portfolio, sample generally 2006-2020. A short
of that portfolio is +2.97 and +1.41. Those Sharpes are before bid-ask. The
report's 1.59-2.28 net is not in the paper. No post-2020 result opened.**

Paper: Steven L. Heston and Karamfil Todorov, "Exploring the Variance Risk
Premium Across Assets" (the SSRN title is also "The Variance and Return
Premiums across Assets"). SSRN 4373509, posted 4 March 2023, last revised 4
November 2025 on the SSRN landing page. The November 2025 PDF did not open.
What opened is the AFA submission text at
https://afajof.org/management/viewp.php?n=41580
and the ASSA January 2024 slides at
https://www.aeaweb.org/conference/2024/program/powerpoint/r5t36dhA.
It was on the January 2024 ASSA/AFA programme. It is a working paper, not a
journal article, in the pages that opened.

Design, from the AFA text. Twenty futures, including 10-year and 30-year
CBOT Treasury note options. Option portfolios use contracts with 28 days to
expiry (29 or 30 days if the 28-day contract is missing). Portfolios are held
to expiry over non-overlapping 28-day windows. The hedge is daily and
model-free: the delta of the ideal variance portfolio sells `2/F^2` of the
underlying forward, with `F` the forward price. The slides put the same idea
as a daily hedge in the forward. The instrument is the futures, not a Treasury
cash hedge and not a once-a-day 14:55 CT hedge.

Table 3 of the AFA text says means and standard deviations are in percent and
the Sharpe ratio is annualised. The sample caption is January 2006 to October
2020, with missing 28-day months for some assets. The slides print, for the
long hedged variance portfolio:

- 10-year UST: mean -25.8 percent, standard deviation 31.5 percent, Sharpe
  -2.97 (marked significant at 1 percent). A second slide row prints mean
  -25.79 and Sharpe -2.97.
- 30-year UST: mean -14.44 percent, Sharpe -1.41.

The summary's +2.97 and +1.41 are the sign flip of those long-variance
Sharpes. That is the right sign for a short of the paper's portfolio. The
paper itself prints the negative numbers.

Rounded mean divided by rounded standard deviation, times the square root of
12, is about -2.84 for the 10-year row, not -2.97. The paper says the Sharpe
is annualised. The gap is in the slide's rounded cells. It is not large, and
it is not resolved, because the unrounded Table 3 cells did not render as a
clean grid.

Costs. The AFA text says holding to expiry avoids paying the bid-ask on each
roll, which "reduces the impact of transaction costs." It also says bid-ask
data were too poor to use as a liquidity measure. No table subtracts a tick
schedule. The -2.97 is a gross Sharpe of the long portfolio. Calling +2.97
"gross" matches that. The summary's net band of 1.59-2.28 is described there
as the report's own drag estimate. It is not in the Heston-Todorov text or
slides that opened.

Post-2020. The opened text and the January 2024 slides end in 2020. The
slides' date list, if read in the paper's asset order, puts the 10-year on
CBOT from February 2006 to April 2020 and the 30-year from February 2006 to
March 2020. The paper caption says the sample runs to October 2020. Those two
end dates are not reconciled. Nothing opened covers 2022, March 2023, or
April 2025. The slides do split the S&P 500 into a pre-Covid Sharpe of -0.86
against a full-sample -0.23. No such split is printed for Treasuries.

Early exercise. The opened text does not measure an American early-exercise
cost on Treasury options. It says the futures-versus-forward difference is
small for short-dated options, citing Eurodollar evidence (Flesaker 1993;
Cakici and Zhu 2001).

## Claim 2. Choi, Mueller and Vedolin, short one-month Treasury variance swaps, Sharpe almost 2 after costs and margin

**Verdict: the paper and the phrase "almost two" are real. The almost-two
figure is the pre-cost summary. After the bid-ask the paper prints 1.1 to
2.4, not a single net Sharpe of almost 2. The sample ends in May 2012.**

Paper: Hoyong Choi, Philippe Mueller and Andrea Vedolin, "Bond Variance Risk
Premiums," *Review of Finance* 21(3), May 2017, pp. 987-1022,
doi:10.1093/rof/rfw072. The file that opened is the November 2016 accepted
manuscript:
https://wrap.warwick.ac.uk/id/eprint/94008/1/WRAP-bond-variance-risk-premiums-Mueller-2017.pdf.
Table numbers below are from that manuscript, not from the typeset journal
pages. The journal PDF did not open.

What is traded. A one-month generalised Treasury variance swap on American
options on 5-year, 10-year and 30-year Treasury futures, replicated by a
static option strip and a dynamic position in the futures. The baseline
results use the common sample that starts in June 1990. Raw option data run
from October 1982 (30-year), May 1985 (10-year) and June 1990 (5-year), each
through May 2012. The manuscript says the baseline is the June 1990 start so
the three tenors match. Monthly. At most 264 months in the common window.

Introduction, before costs. Shorting the one-month swap: average excess
return about 20 percent a month. Printed points: 21.2 percent a month on the
30-year (t 8.98), 27.6 percent on the 10-year (t 12.71), 18.7 percent on the
5-year (t 6.61). "The associated annual Sharpe ratio is just below two."

Table III discussion, still before the bid-ask. Annualised Sharpe ratios
"ranging between 1.4 for the 5y and 2.7 for the 10y." Alphas are close to the
average returns (about 18 to 27 percent a month). These are returns on the
variance-swap payoff, on the order of 20 percent a month. They are not a
return on posted margin and they are not a DV01-book Sharpe.

A one-month delta-hedged at-the-money straddle, same sample, is smaller.
Table III, Panel C: average returns about -3.4 percent a month (30-year) to
-7 percent (10-year) on the long straddle, so the short earns the opposite.
Annualised Sharpe ratios 0.5 (30-year) and 1.1 (10-year). The manuscript also
says an unhedged short at-the-money Treasury straddle is close to zero and
not significant. The variance-swap Sharpe is not the straddle Sharpe.

Costs. Section 3.1.4 buys at the ask and sells at the bid and reprints the
statistics as Table VI. Annualised Sharpe ratios "vary between 1.1 and 2.4
for the variance swaps." Average returns fall by up to one third. Alphas stay
significant. The abstract's last sentence, that returns "remain highly
statistically significant even when accounting for transaction costs and
margin requirements," matches the significance claim. It does not say the
Sharpe stays at almost 2.

Margin. Section 3.1.5 sets margin at nine times vega notional and rescales
the book (Table VII). The manuscript says margined returns stay large. At a
5 to 10 percent vega notional, the 30-year short variance swap "deliver[s] on
average around 40 percent return per year" over 22 years, against just above
6 percent for the S&P 500. It does not print a margined Sharpe of almost 2,
and it warns that Table VII returns are defined differently from Table III.

The summary's "almost 2.0 after costs and margin" is therefore stronger than
the paper. The honest post-spread range in the opened manuscript is 1.1 to
2.4, on a sample that ends in May 2012, on a variance-swap return rather than
on a futures-margin Sharpe. About two years of that sample are after 2010.

## Claim 3. Other post-2010 Treasury or STIR option variance-premium evidence, stress years, and the OZN/OZF tick

**Verdict: the other opened papers do not give a post-2010 Treasury-futures
option short-vol Sharpe that has survived 2013, 2020, 2022, March 2023 and
April 2025. The exchange minimum tick is one tick, not a measured bid-ask.
No opened study shows a short-vol net Sharpe after 1-2 ticks per OZN or OZF
leg.**

Trolle and Schwartz. NBER Working Paper 16549, November 2010, "An Empirical
Analysis of the Swaption Cube,"
https://www.nber.org/system/files/working_papers/w16549/w16549.pdf.
Inter-dealer swaption quotes, "more than eight years from 2001 to 2010," USD
and EUR. The opened text defines a volatility risk premium as physical
volatility minus risk-neutral volatility. It does not print a trading Sharpe.
Choi, Mueller and Vedolin cite Trolle and Schwartz (2014) for variance-swap
average returns of 44 to 66 percent a month, with Sharpes "in line with" their
own. That sentence is in the Choi manuscript. The 44 to 66 percent figure was
not in the 2010 NBER file that opened. The published *Review of Financial
Studies* version was not opened. Swaptions, not OZN or OZF, and the sample
ends in 2010.

Duyvesteyn and de Zwart. "Riding the swaption curve," *Journal of Banking &
Finance* 59, 2015, pp. 57-75. Publisher abstract:
https://www.sciencedirect.com/science/article/abs/pii/S0378426615001545.
At-the-money straddles on the 10-year swap rate, maturities 1 to 12 months,
USD, JPY, EUR and GBP, April 1996 to December 2011. Long-short combinations,
not an outright short of Treasury-futures options. Across the four markets,
the 3-versus-12-month delta-gamma neutral strategy has average return 1.89
percent (t 4.33) and annualised Sharpe 1.35. The delta-vega neutral strategy
has average return 1.14 percent (t 3.69) and annualised Sharpe 0.95. The
abstract does not say these are net of the bid-ask, and it does not give a
USD-only Sharpe. The sample ends in December 2011. A later TopQuants slide
deck (18 November 2015,
http://www.topquants.nl/wordpress/wp-content/uploads/2016/04/De-Zwart-Duyvesteyn-Riding-the-swaption-curve.pdf)
repeats the April 1996-2011 window and does not extend it.

Mueller, Sabtchevsky, Vedolin and Whelan, "Variance Risk Premia on Stocks and
Bonds," AEA 2017 slides:
https://www.aeaweb.org/conference/2017/preliminary/paper/8NA2SfhZ.
Ex-ante variance risk premia, monthly, in squared percent: equity -13.48;
30-year, 10-year and 5-year Treasury futures -3.24, -1.59 and -0.54. These
are premium levels, not Sharpes of a short-vol book, and the slides do not
state a sample end date in the lines that rendered.

Stress windows named in the summary. None of the opened academic samples
include a reported short-vol P&L for the 2013 taper, March 2020, the 2022
bear market, March 2023, or April 2025.

- Choi's trading sample ends May 2012.
- Heston and Todorov's opened sample ends in 2020, with no Treasury subperiod
  Sharpe for March 2020.
- Duyvesteyn and de Zwart end in December 2011.
- Trolle and Schwartz's opened file ends in 2010.

MOVE at 198.7 is a volatility level, not a strategy result. A Diamond Hill
note dated from a Bloomberg chart prints the ICE BofA MOVE index at 198.7 on
15 March 2023
(https://www.diamond-hill.com/sitefiles/live/documents/insights/FixedIncomePersp/A-540/2304_Fixed_Income_Monthly_Commentary.pdf).
SoFi's March 2023 lookback prints the same 198.7 on 15 March 2023
(https://www.sofi.com/article/investment-strategy/march-2023-market-lookback/).
SIFMA, as relayed by Finadium, prints a peak of 198.71
(https://finadium.com/sifma-march-market-metrics-related-to-us-regional-bank-turmoil/).
The 198.7 level is consistent across those three secondary pages. It is not
a short-vol P&L. October 2014, 2022, and April 2025 were not given a MOVE
print or a strategy P&L on a page that opened for this check.

Ticks, from the rulebook, not from a spread study.

- Standard options on 10-year note futures (the OZN complex): CBOT Rulebook
  chapter 19A, as copied in CME SER-7754
  (https://www.cmegroup.com/content/dam/cmegroup/notices/ser/2016/10/SER-7754.pdf).
  Minimum fluctuation is 1/64 of one point, $15.625 per option. Cabinet
  trades can be $1 to $15.
- Standard options on 5-year note futures (OZF): current CBOT chapter 20A
  (https://www.cmegroup.com/rulebook/CBOT/II/20A.pdf).
  Minimum fluctuation is one half of 1/64 of one point, $7.8125 per option.
  CME advisory Q2008-035 says that cut took effect on 3 March 2008, from a
  previous 1/64 ($15.625)
  (https://www.cmegroup.com/tools-information/lookups/advisories/market-data/Q2008-035.html).

The minimum increment is the smallest price change. It is not evidence that
the bid-ask is one or two ticks. No opened paper takes a Treasury-futures
option short-vol backtest and subtracts 1-2 ticks per leg. Choi's 1.1-2.4 is
the closest costed number, and it is the full historical bid-ask on a
variance-swap strip through May 2012, not a 1-2 tick OZN assumption after
2010. Whether a short-vol Sharpe near 2 survives one or two OZN ticks is not
answered by the pages that opened.

## Claim 4. FOMC one-day short straddles on SOFR or Eurodollar options, gross Sharpe 1.4-2.2

**Verdict: the band 1.4 to 2.2 is printed, for short Eurodollar straddles, as
a gross one-day Sharpe annualised by the square root of 8. The file's title,
authors and sample dates did not render. It is not a SOFR result, and it is
not net of the bid-ask.**

A PDF at https://figshare.com/ndownloader/files/68701426 rendered Table C.3
and the paragraph above it on the first retrieval. A later direct fetch of
the same URL failed, and the title page never rendered. Authors, journal and
sample dates are therefore not verified. Do not treat the attribution as
settled.

What did render. "The Sharpe ratios are large, ranging from about 1.4 at
longer contracts to 2.2 at shorter contracts," for short straddle positions
around FOMC meetings. Annualisation is the square root of 8 times the
per-meeting Sharpe, "since there are typically eight scheduled FOMC meetings
per year," the same scaling as Lucca and Moench (2015). Holding period: one
day, close the day before the meeting to close on the meeting day.

Table C.3, "Returns on Eurodollar option straddles around FOMC announcements."
Relative returns, in percent, for short-straddle Sharpes:

| contract | mean relative return, percent | t | Sharpe |
|---|---|---|---|
| ED1 | -9.1 | -10.8 | 2.2 |
| ED2 | -4.5 | -10.5 | 2.1 |
| ED3 | -3.0 | -9.2 | 1.8 |
| ED4 | -2.3 | -7.8 | 1.6 |
| ED5 | -2.1 | -8 | 1.6 |
| ED6 | -1.6 | -6.8 | 1.4 |

The means are on the long straddle (negative). The Sharpe column is defined
for the short. A footnote in the extract says the position has a small
residual exposure to the underlying. No bid-ask, fee, or margin line rendered
with the table. The contracts are Eurodollar option straddles, not SOFR and
not fed funds options. The summary's "SOFR/Eurodollar" and "1.4-2.2 gross"
matches the band and the gross reading. The SOFR half is not in the table
that rendered.

## Claim 5. Klingler and Sundaresan, unconditional OIS or swap-spread Sharpe about 0.72-0.78

**Verdict: not verified. The opened Klingler and Sundaresan draft does not
print 0.72 or 0.78. The published pension paper's landing page has no Sharpe.**

Two different papers carry these names.

1. Sven Klingler and Suresh Sundaresan, "An Explanation of Negative Swap
   Spreads: Demand for Duration from Underfunded Pension Plans," *Journal of
   Finance* 74(2), April 2019, pp. 675-710. BIS Working Paper 705 landing
   page: https://www.bis.org/publ/work705.htm (the fetch followed to the HTML
   publication page). The HTML has no Sharpe ratio. The PDF of the working
   paper did not open as a text layer with the word Sharpe. This paper is
   about 30-year swap spreads and pension underfunding. It is not, on the
   page that opened, a trading-Sharpe paper.

2. Sven Klingler and Suresh Sundaresan, "How Safe Are Safe Havens?
   International Post-Crisis Evidence," draft dated 10 May 2019:
   https://www.hec.ca/finance/Fichier/Klingler2019.pdf.
   This is the OIS-Treasury paper. Appendix B describes a near-arbitrage:
   buy the Treasury, finance it in repo, and pay fixed in OIS, which earns
   the EFFR-repo spread plus a negative OIS-Treasury spread, and can lose
   money if EFFR-repo is negative. Sample for the return table: July 2009 to
   September 2018. The text says maturities of one year and above earn
   statistically significant returns.

   The return table's text layer is scrambled. The caption says SR (%) is
   the Sharpe ratio. Digits that sit in the SR column, read in the order the
   text layer produced them, include -6.5 and 8.7 on the 3-month and 6-month
   and 19, 22.6, 16.9, 16 and 20.9 on the 1-year through the average. Those
   are not 0.72 or 0.78. Because the columns are misaligned, this check does
   not convert them into a clean Sharpe. It does say the digits 0.72 and
   0.78 are not in that table.

A related, different paper that did open is Duarte, Longstaff and Yu, "Risk
and Return in Fixed-Income Arbitrage: Nickels in Front of a Steamroller?"
(UCLA working-paper text:
https://www.anderson.ucla.edu/documents/areas/fac/finance/769.pdf).
Swap-spread arbitrage, monthly excess returns, annualised Sharpes in their
Table 1: 0.655 (2-year), 0.571 (3-year), 0.366 (5-year), 0.376 (10-year),
and 0.597 equal-weighted, n = 193 months. Those are not 0.72-0.78, they are
not labelled unconditional OIS spreads, and they are not Klingler and
Sundaresan. They are recorded so the 0.72-0.78 is not silently reassigned
to this table.

## Claim 6. Cash auction-cycle decay of more than 50 percent since 2015, and 0.39-0.49 net in futures

**Verdict: the "more than half" phrase is in Fleming, Liu and Nguyen for the
intraday cash yield effect after 2014. The 0.39-0.49 net futures Sharpe was
not found. Lou, Yan and Zhang is a cash Sharpe near 1 on a sample that ends
in 2008.**

Fleming, Liu and Nguyen, "Intraday Price Pressure and Order Flow Around U.S.
Treasury Auctions," Federal Reserve Bank of New York Staff Report 1188,
March 2026, revised text that opened at
https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr1188.pdf.
Cash on-the-run yields, interdealer trades, 1991-2024. The object is a
six-hour window around the auction, not a multi-day futures trade.

Table 2, Panel A: full-sample six-hour yield pressure about 0.7 to 1.2 basis
points across maturities, significant at 1 percent. A 10-day daily window in
the same paper averages roughly 2 to 5 basis points; the six-hour window is
about 25 percent of that 10-day effect.

Panel B splits 1991-2006, 2007-2014 and 2015-2024. Yield pressure is 0.9 to
1.7 basis points in 2007-2014 and 0.7 to 2.1 basis points in 1991-2006 for
most securities. "In contrast, the post-2015 period displays markedly weaker
yield pressure — less than half the earlier magnitudes." F-tests: the decline
after 2014 is significant for the 3-year and the 10-year. The same section
says the multi-day cycle in Lou, Yan and Zhang, whose sample ends in 2008,
"do[es] not persist at the same magnitude" through 2024. This supports a
"more than half" drop in the intraday cash yield effect after 2014. It is
not a futures backtest, it is not a Sharpe, and it is not net of a tick.

Lou, Yan and Zhang, "Anticipated and Repeated Shocks in Liquid Markets,"
published text at
https://researchonline.lse.ac.uk/id/eprint/43120/1/Anticipated%20and%20repeated%20shocks%20in%20liquid%20markets(published).pdf.
Cash on-the-run notes, sample 1980-2008. The strategy is short the on-the-run
2-year and long a duration-matched bill and 10-year for the 10 days before
each 2-year auction, then the reverse for 10 days after. Annualised Sharpe
1.08. In 1998-2008 the Sharpe is 1.44, and "even after accounting for the
bid-ask spread, it remains close to 1." No year after 2008. No futures Sharpe
of 0.39 or 0.49.

The summary's "0.39-0.49 net unhedged in futures" was not on any page opened
for this check. It is not in Staff Report 1188 and it is not in Lou, Yan and
Zhang. Mark that half of the sentence not verified.

## What this does to the summary's rank-1 case

The summary is right that a peer-reviewed or conference paper prints a
Treasury option variance premium with an annualised Sharpe near 3 in absolute
value, and that Choi, Mueller and Vedolin print a one-month Treasury variance
swap with a Sharpe of that order. Both numbers are gross of a realistic
modern tick, or, in Choi, net only of the bid-ask through May 2012 on a
variance-swap return. Neither paper is a 2010-2026 OZN/OZF short-straddle
test with a daily 14:55 CT hedge. The 1.5-2.0 net the summary attributes to
the report is the report's estimate. It is not a number in the papers that
opened. The FOMC Eurodollar band 1.4-2.2 is in one PDF whose authors did not
render, and it is gross. The 0.72-0.78 OIS Sharpe and the 0.39-0.49 futures
auction Sharpe were not found.
