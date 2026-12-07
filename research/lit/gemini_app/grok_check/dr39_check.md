# DR#39 claim check (Grok, 2026-12-07)

Checked against pages opened on 2026-12-07. The object is Claude's summary
`research/lit/gemini_app/intraday_edges_2026-12-07.md`, items 1 and 5 and
rules 3, 4 and 7, plus the Dobrev lead-lag sentence. No account was created
and no terms page was accepted. A number is used only if it rendered on a
page that opened. Quotes are the source's words and are under fifteen words.

Direct fetches of SSRN hit an interstitial. Where an abstract is used, that
is said. A PDF text layer that splits a table from its header is said.

## 1. Liberty Street, "Treasury Trading at the Close"

**Verdict: PARTLY.**

The post exists and the two volume facts match. It does not measure a
futures price rise into 16:00 or a fade after 16:00. No opened page prints
a month-end 15:15–16:00 futures move, or a post-16:00 fade, in basis points.

Henry Dyer, Michael J. Fleming and Or Shachar, "Treasury Trading at the
Close", Federal Reserve Bank of New York *Liberty Street Economics*, 22
September 2026, https://libertystreeteconomics.newyorkfed.org/2026/09/treasury-trading-at-the-close/,
DOI 10.59576/lse.20260922. Also listed as Liberty Street Economics no.
20260922.

What the post says:

- Clock and sample. BrokerTec trades in on-the-run notes and bonds, the
  interdealer cash market. Windows are 14:55–15:05 and 15:55–16:05. Month-end
  means the last trading day. Early closes are dropped. Charts run January
  2016 to December 2025. This is cash volume, not CME futures prices.
- The month-end ten minutes around 16:00 "increased from an average of 11.6
  percent in 2021 to 20.4 percent in 2025." The same window on all days is
  2.5 percent in 2021 and 3.5 percent in 2025. The pre-change month-end
  window around 15:00 is 8.1 percent in 2016 and 12.1 percent in 2020.
- "On January 14, 2021, Bloomberg Barclays" moved the strike for its "U.S.
  dollar-denominated indexes from 3 p.m. to 4 p.m." The post cites the NISA
  note below for a motive (4 p.m. fund pricing). It does not say the change
  was Treasury-only.
- On month-end days in 2025, 15:45–16:15 "accounts for more than one quarter"
  of daily activity, "with about half of that between 3:55 and 4:00 p.m.
  alone." Still a volume share.

The date is also in Kyle Fekete, Callan, "Bloomberg Aggregate Pricing Time
Change", posted 16 March 2021:
https://www.callan.com/blog/bloomberg-barclays-pricing-time/. "On Jan. 14"
the close moved from 3 p.m. to 4 p.m. ET for USD indices, named as the US
Aggregate, Long Government/Credit, US High Yield and US TIPS. The year is
the post's year. One afternoon is given as a reporting example, not a
month-end rule: on 26 February, 30-year yields "declined just over 7 basis
points" between 15:00 and 16:00.

The futures price claim. Gemini's 0.6–1.4 bp for a 15:15–16:00 long and a
post-16:00 fade is marked in Claude's note as Gemini's own estimate, with a
blank practitioner citation. Nothing opened prints that window or that band.

A different paper's abstract does give a full last-day futures return.
Amar Soebhag, Patrick Verwijmeren and Fabio Martinetti, "Buying Duration:
Index Rebalancing and Price Pressure in Government Bond Markets", SSRN
7601879, written 12 October 2026, 60 pages:
https://papers.ssrn.com/sol3/papers.cfm?abstract_id=7601879.
The abstract says duration-scaled government bond futures earn 1.19 basis
points on the last trading day, versus 0.07 on other days, and that
month-ends account for 47 percent of average monthly returns. The effect
"peaks around the index pricing snapshot, partially reverses afterward" and
"shifts after Bloomberg changed its index pricing time." The direct fetch
stopped on an interstitial. The PDF was not opened, so the clock of that
peak, the contract list, and the sample years were not read here. A German
relay (Absolut Research, 13 November 2026) restates 1.19 bp and adds a
2003–2024 US and German futures sample. That sample is not used, because it
was not in the abstract.

Hartley and Schwarz, the paper the September 2024 Liberty Street post cites
for higher end-of-month Treasury returns, is a multi-day result. It was not
re-opened. It is not a 15:15–16:00 print.

## 2. Rule 3. Weekly Treasury options and dealer gamma in ZN

**Verdict: PARTLY.**

The listing date, the 15:00 ET stop, and the ban on contrary instructions
match CME. No opened CME page, and no paper opened here, measures dealer
gamma hedging moving ZN from 13:30 to 15:00.

CME Group, Special Executive Report SER-9566, 20 May 2025:
https://www.cmegroup.com/content/dam/cmegroup/notices/ser/2025/05/ser-9566.pdf.
Initial listing of Tuesday and Thursday weekly options on 2-year, 5-year,
10-year (6½ to 8-year), Ultra 10-year, bond and Ultra bond futures.
"Effective Sunday, June 15, 2025 for trade date Monday, June 16, 2025."
Trading "terminates on Tuesday of the contract week at 2:00 p.m. Central
Time" and the same clock on Thursday. After the stop, in-the-money options
are automatically exercised "with no allowance for contrary instruction."
Exercise is American before expiry, notice to clearing by 17:30 CT. The
text layer scrambles some spec tables; those two termination lines and the
contrary-instruction sentence rendered cleanly.

CME Group, "FAQ: New Treasury options for each day of the week":
https://www.cmegroup.com/articles/faqs/faq-new-treasury-options-for-each-day-of-the-week.html.
Monday through Thursday weeklies: the 14:00 CT futures settlement decides
moneyness, "Trading in the options will cease at 2:00 p.m. CT," and
"Contrary instructions will not be allowed." 14:00 CT is 15:00 ET. Friday
weeklies are different: they keep trading until 16:00 CT and contrary
instructions are allowed. The FAQ's first Tuesday expiries in the example
are 17 June and 24 June 2025, the weeks after the 16 June trade-date start.
Two Monday–Thursday expiries are listed at a time. The page now describes
expiries every weekday, Monday through Friday. It does not date the older
Monday, Wednesday and Friday listings. A separate CME education page,
"Hedging Weekend Event Risk with Monday Weekly Treasury Options"
(https://www.cmegroup.com/education/articles-and-reports/hedging-weekend-event-risk.html),
describes the suite when it was Monday, Wednesday and Friday only, with
Monday and Wednesday expiring at 14:00 CT and no contrary instructions.
That page was read from search extracts, not as a full fetch.

What was not found. No CME rule notice or research page opened here reports
a ZN return, a pin frequency, or a dealer hedge flow from 13:30 to 15:00 ET
on these expiries. Gemini's own summary already says no study measures the
hedge directly. The 0.25–0.70 bp band is not on these CME pages. Vendor
gamma screens that turned up in search were not used.

## 3. Rule 4. Non-news drift-burst reversal in Treasury futures

**Verdict: PARTLY.**

Christensen, Oomen and Renò document drift bursts and later reversion in
10-year note futures. The ZN regression that rendered is not split into
news and non-news.

Kim Christensen, Roel Oomen and Roberto Renò, "The drift burst hypothesis",
*Journal of Econometrics* 227(2), 2022, pages 461–497. The text read here is
the HTML of arXiv:2601.08974v2, https://arxiv.org/html/2601.08974v2. The
ScienceDirect record gives DOI 10.1016/j.jeconom.2020.11.004. The typeset
journal PDF was not opened. Numbers below are from the arXiv HTML.

What it says:

- ZN is one of six CME futures. Sample January 2012–December 2017, 1,542
  days. Average daily volume 1,121,122 contracts. The clock kept for the
  test is 01:00–15:15 Chicago time. The statistic is computed every five
  seconds. At a critical value of 4.0 the count is 105 bursts; at 4.5 it is
  46 (Table 3).
- The burst itself, pooled across the six contracts, is usually 25 to 200
  basis points of price, with a few moves of 3 to 8 percent. That band is
  not a ZN-only figure.
- Reversion is the next five minutes against the previous five (equation 35).
  Table 4, critical value 4.0, ZN, all events: 105 observations, slope
  −0.25 (t −5.30), R² 21.3 percent, 65.7 percent reverse. Dropping the top
  decile of moves, not a news filter: 95 observations, slope −0.16
  (t −3.09), 64.2 percent reverse. At critical value 4.5 the ZN slope is
  −0.29 (t −3.89, n = 46) and −0.13 (t −1.76, n = 41) without the top
  decile. The second of those is not significant on the printed t.
- The abstract says the reversal "is found to be stronger for negative drift
  bursts with large trading volume." Section 5.4 estimates that asymmetry
  on E-mini S&P 500 futures. It says the other assets are in an online
  appendix. That appendix was not opened, so no ZN volume split was read.
- Scheduled news is mentioned as a case where a drift burst can be a
  continuation ("gradual jump"), not as a filter that removes those minutes
  from the ZN regression.

The paper is after 2015. It supports "ZN often reverses in the five minutes
after a detected burst." It does not support "fade only non-news bursts" as
a result reported for Treasury futures. No other post-2015 Treasury-futures
drift-burst study with its own number was opened.

## 4. Rule 7. SR1–ZQ around month-ends and the 08:00 ET SOFR print

**Verdict: PARTLY.**

The 08:00 ET publication is on the New York Fed's own page. Quarter-end and
month-end moves are documented for cash SOFR, not for SR1 versus ZQ
futures, and not as an intraday path around the morning print.

Publication. Federal Reserve Bank of New York, "Secured Overnight Financing
Rate Data", https://www.newyorkfed.org/markets/reference-rates/sofr:
"Each business day, the New York Fed publishes the SOFR on the New York Fed
website at approximately 8:00 a.m. ET." The rate is a volume-weighted median
for the previous business day's overnight Treasury repo. The additional-
information page
(https://www.newyorkfed.org/markets/reference-rates/additional-information-about-reference-rates)
says the SOFR averages and index follow that 08:00 print, and that a
revision may be published at about 14:30. The OFR short-term funding monitor
(https://www.financialresearch.gov/short-term-funding-monitor/datasets/fnyr/)
says secured rates are published at approximately 8 a.m. Eastern and
unsecured rates, including the effective federal funds rate, at approximately
9 a.m. That page was read from search extracts.

Cash quarter-ends, not futures. Erik Bostrom, David Bowman, Amy Rose and
Andy Xia, "What Happens on Quarter-Ends in the Repo Market", FEDS Notes,
6 June 2025, https://doi.org/10.17016/2380-7172.3787,
https://www.federalreserve.gov/econres/notes/feds-notes/what-happens-on-quarter-ends-in-the-repo-market-20250606.html.
SOFR minus the overnight reverse-repo rate rose 7 basis points at the end of
March 2023 and "as much as 25 basis points" at the following September and
year-end. In 2017, SOFR "regularly rose 5 to 10 basis points" versus ON RRP
around month-ends. Quarter-end windows in Figure 1 are plus or minus two
business days. The note is daily cash rates and dealer balance-sheet
behaviour. It has no SR1 price, no ZQ price, and no clock inside the futures
session. A composition calculation for December 2024 puts about 2 basis
points of that quarter-end SOFR move on extra sponsored lending. That is
still a cash-rate decomposition.

Futures. CME describes an SR1:ZQ intercommodity spread (one SR1 against one
ZQ, quoted as SR1 price minus ZQ price) in "Understanding SOFR Futures"
(https://www.cmegroup.com/education/articles-and-reports/understanding-sofr-futures.html)
and in an older 2019 note. A CME Interest Rates post on X (9 June 2026)
says that from 15 June 2026 the spread's minimum increment is 0.25 across
all months. Those pages specify the contract. They do not report a
month-end or 08:00 return. A practitioner note at
https://www.stirfutures.co.uk/?p=613 (18 September 2025) sketches buying
SR1 and selling ZQ into quarter-end. The only numbers are a hypothetical
example (−15 bp to −10 bp). No sample, no clock, no test.

No opened page gives an intraday SR1–ZQ futures result around month-end,
quarter-end, or the 08:00 SOFR release. Gemini's 0.25–0.60 bp is not in
these sources.

## 5. The 2026 staff report and "0.3–0.9 bp after 2015"

**Verdict: PARTLY.**

The report exists. Intraday yield pressure is smaller in 2015–2024 than
before. The cells that rendered run from 0.34 to 0.92 yield basis points.
"0.3–0.9" is a one-decimal rounding of that range. The paper does not print
the phrase. The object is cash on-the-run yields over six hours around the
auction, not a futures concession.

Michael J. Fleming, Weiling Liu and Giang Nguyen, "Intraday Price Pressure
and Order Flow Around U.S. Treasury Auctions", Federal Reserve Bank of New
York Staff Reports no. 1188. HTML record:
https://www.newyorkfed.org/research/staff_reports/sr1188.html.
PDF read here:
https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr1188.pdf,
DOI 10.59576/sr.1188. The PDF text layer is stamped March 2026, revised
July 2026. The HTML listing returned by search says revised October 2026.
If an October file changed a cell, that file was not the text layer read
here. SSRN 6447502 matches the title and the July/October revision note on
its landing page; the PDF there was not opened.

Design, from the July-stamped PDF. On-the-run 2-, 3-, 5-, 7-, 10- and
30-year notes and bonds around the auction of the next security. GovPX from
June 1991, BrokerTec from January 2001. The body says the sample ends 25
July 2024; Table 2's caption says 24 July 2024. Yields are sampled at one
minute. Yield pressure is the pre-auction yield increase over 180 minutes
minus the post-auction yield change over the next 180 minutes, skipping the
announcement minute. Competitive bids typically close at 13:00 ET. The full
sample, 1991–2024, is "about 0.7 to 1.2 bps across maturities," significant
at 1 percent. A 10-day daily window in the same paper is "roughly 2–5 bps."
Lou, Yan and Zhang (2013) is cited for a 2–3 bp multi-day cycle through
June 2008. That citation was not re-opened.

Table 2, Panel B, three rows. The header row did not sit on the extracted
line with the cells. The paper's maturity order everywhere else is 2-, 3-,
5-, 7-, 10-, 30-year, and the prose bands for the first two rows match
these cells, so the columns are read in that order.

| Row | 2y | 3y | 5y | 7y | 10y | 30y |
|---|---:|---:|---:|---:|---:|---:|
| 1991–2006 | 0.734** | 0.988 | 0.869** | 2.131** | 1.491*** | 0.394 |
| 2007–2014 | 1.019*** | 1.248*** | 1.436*** | 0.887*** | 1.732*** | 1.448*** |
| 2015–2024 | 0.419*** | 0.340* | 0.919*** | 0.417* | 0.593* | 0.592 |

The prose says 2007–2014 is 0.9 to 1.7 bp, 1991–2006 is 0.7–2.1 bp "across
most securities," and the post-2015 period is "less than half the earlier
magnitudes." F-tests "decline significantly after 2014 for the 3- and
10-year notes." The 30-year 2015–2024 cell has no star. Goldreich (2007)
underpricing of "roughly 0.3 bps" is a different object (primary versus
when-issued) and is not this table.

So the summarised claim is the right direction and the right rounded band
for this yield-pressure statistic. It is not a printed sentence, it is not
significant for every maturity, and it is not a futures price.

## 6. Dobrev and co-authors on STIR-to-Treasury lead-lag

**Verdict: PARTLY.**

Dobrev and Schaumburg measure cash Treasury notes against Treasury futures
at about five milliseconds. They do not measure Eurodollar or SOFR futures
against ZT or ZF, and they do not say a 1–10 minute STIR lead closes inside
a minute. Mixon and Tuzun locate level discovery in 10-year futures order
flow. They do not time a STIR lead.

Dobrislav Dobrev and Ernst Schaumburg, "High-Frequency Cross-Market Trading
in U.S. Treasury Markets", *Liberty Street Economics*, 19 August 2015:
https://libertystreeteconomics.newyorkfed.org/2015/08/high-frequency-cross-market-trading-in-us-treasury-markets/.
BrokerTec cash notes and CME Treasury futures, millisecond trades, charts
for October 2014. Cash versus futures ten-year activity peaks at "+/-5
milliseconds." Futures lead cash at +5 milliseconds "and other times the
cash market leads futures." The conclusion: "Although futures usually lead
cash, the reverse is also often true." Five-year versus ten-year cash on
the same platform peaks at a zero offset. The post never mentions
Eurodollar futures, SOFR, or a one-minute horizon. A five-millisecond venue
lag is inside a minute, and it is evidence against a multi-minute lag
between cash Treasuries and Treasury futures. It is the wrong pair for
"Eurodollar/SOFR reds into ZT/ZF."

A longer Dobrev–Schaumburg draft ("High-Frequency Cross-Market Trading:
Model Free Measurement and Applications") shows the same +/−5 millisecond
cash-versus-futures peaks. Slides in search mention appendix figures of
10-year cash against Eurodollar futures. Those figures were not opened, and
no lead time was read off them. They are not used.

Scott Mixon and Tugkan Tuzun, "Price Pressure and Price Discovery in the
Term Structure of Interest Rates", Finance and Economics Discussion Series
2018-065, 21 September 2018, DOI 10.17016/FEDS.2018.065. PDF opened:
https://www.federalreserve.gov/econres/feds/files/2018065pap.pdf.
The abstract says price discovery in the level "is most strongly linked to
non-dealer order flow in the 10-year futures contract," and slope discovery
"to order flow in the 10-year futures and the 5-year cash market." The
introduction repeats that the 5-year link is the cash note, through the
slope factor, and the 10-year link is the future, through level and slope.
Positions are weekly dealer inventories. One passage describes dealers as
"typically short Treasury exposure during the 2001–2013 period." This is
not an intraday lead-lag clock, and Eurodollar or SOFR futures are not the
instrument. A 2025 *Journal of Fixed Income* version
(DOI 10.3905/jfi.2025.1.212) was not opened; its abstract, read in search,
still talks about Treasury cash and futures, not STIR.

The summarised sentence is therefore half right as a description of where
Treasury price discovery sits (10-year futures for the level; 5-year cash
as well as 10-year futures for the slope), and not supported as a finding
that STIR-versus-Treasury gaps die inside one minute.

## Gaps

- The Buying Duration PDF did not open. The 1.19 bp figure is the SSRN
  abstract only. The 15:15–16:00 and post-16:00 futures price in basis
  points was not found.
- No measured ZN gamma result for the 13:30–15:00 window was found. CME
  pages cover contract design.
- The drift-burst online appendix, where other assets' volume splits would
  sit, was not opened. The journal typeset PDF was not opened.
- No intraday SR1–ZQ study around month-end or 08:00 ET was found. Cash
  SOFR quarter-end spikes are a different object.
- Staff report 1188: the HTML page and the PDF stamp disagree on July
  versus October 2026. Cells are from the July-stamped text layer. The
  Table 2 header was inferred from the paper's maturity order.
- Dobrev and Schaumburg were not found, in a page that opened, testing
  Eurodollar or SOFR reds against ZT or ZF at a one-minute horizon.
