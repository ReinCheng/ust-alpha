# Source check of Gemini Deep Research #43 (calendar spreads and implied repo)

Checked 2026-12-07 against pages opened that day. Quotes are under 15 words and are copied from the page. This is a source check, not legal advice. A return is gross of trading costs unless the source says otherwise.

The note being checked is `research/lit/gemini_app/calendar_roll_2026-12-07.md`. The ten items are the numbered list in the brief. Hartley and Schwarz, and Fleming, Liu and Nguyen, are named in that note and were checked in the DR#42 file. They are not repeated here.

## 1. ohlcv.io month-end and auction backtest (2026)

**Verdict: VERIFIED**

The post exists. No human author is named. Title: "The Treasury auction cycle, out of sample", Research, 22 October 2026. Page: <https://ohlcv.io/posts/treasury-auction-cycle>. Index: <https://ohlcv.io/posts/>.

What it says. The auction sample is 1,250 nominal auctions from 15 June 2010 to 30 September 2026. Futures are the continuous front month from June 2010. Units are basis points of price. On the last three trade dates, "ZT gained 1.2 basis points a day" on average (t 3.9), ZF 3.8 (t 4.7), ZN 5.2 (t 4.1), and UB 11.3 (t 3.5). Buying each future for those three dates, "one tick per round trip", "did better: 3.1 a month in ZT" (t 3.5, "Sharpe 0.86") and 10.8 in ZF (t 4.6, "Sharpe 1.13"). The tick is taken on the unadjusted contract price. ZT is 1/128 until January 2019 and 1/256 after that. ZF is 1/128. The text assumes half a tick on each side. Sharpe is annualised from the return per auction by the square root of auctions per year, with a flat book in between. Nothing else is deducted.

The auction alpha is the intercept from a regression of each auction trade's return on that month's month-end return. The intercept is "1.2 basis points in ZT" (t 0.9, interval −1.3 to +3.8) and "−2.2 in ZF" (interval −9.9 to +5.6). A t-statistic for the ZF intercept is not printed. The page says these two auction trades show no reliable return beyond their month-end exposure.

The three-day window was chosen in sample. The authors write that "our own choices weren't fixed in advance" and that "we only settled on three days after seeing the chart". They also write that the month-end figures are flattered by that choice. The last two days, instead of three, leave +2.4 in ZT (t 1.7) and +2.8 in ZF (t 0.7).

This supports the stated price-basis-point gains, the one-tick net Sharpes 0.86 and 1.13, the auction intercepts, and an in-sample choice of three days. The ZF auction result is an interval. It is not a printed t-statistic.

## 2. Open Family Office, curve carry and bond-futures term spread (2026)

**Verdict: VERIFIED**

Both pages exist in the public registry that builds the site. Repository: <https://github.com/8W9aG/open-familyoffice> (Will Sackfield, 2026, GPL-3). The README was opened. The public Cloudflare site URL was not opened. The pages below are the raw registry files.

Treasury curve carry. <https://raw.githubusercontent.com/8W9aG/open-familyoffice/main/registry/strategies/treasury-curve-carry.md> and the matching YAML. Title: "Monthly US Treasury duration timing on yield-curve carry." Once a month, hold IEF and TLT 50/50 while FRED DGS10 is above DTB3, and hold bills otherwise. Yahoo bars run from 2002-07-31 to 2026-12-01, 6,124 periods. Costs are an IBKR US-stock commission plus half the spread, and UK capital-gains tax. The benchmark is a 1/N mix of IEF and TLT. After decision-rule v6, a note dated 2026-12-03 (issue 1562) reports Sharpe +0.24 against buy-and-hold +0.16, drawdown 34% against 39%, and a deflated Sharpe of 0.884. The harness rejects the rule. An older table is still on the page. The page says that table is the run before the change. That table has net Sharpe +0.43 against +0.33, total return +139.4% against +101.7%, volatility 9.3% against 10.6%, and maximum drawdown −34.4% against −39.1%. In the 248 of 292 months with a positive slope, the bond excess over bills is +0.22% a month (t 1.25). The YAML status is prelive. This is a cash ETF rule. It is a real backtest of that harness. It is not a futures calendar-spread test.

Bond-futures term spread. <https://raw.githubusercontent.com/8W9aG/open-familyoffice/main/registry/strategies/bond-futures-term-spread.md> and the matching YAML. Title: "Treasury bond futures while the yield curve is steep." Quarterly. Yahoo continuous front-month ZB, 2000-10-03 to 2026-12-02, 6,577 periods. Hold ZB while FRED T10Y3M is above its trailing mean of 1,260 days, and hold bills otherwise. Net of costs, Sharpe over bills is −0.06 against −0.19 for always holding ZB. A year is +1.2% against −0.7%. Total return is +37.3% against −16.4%. Volatility is 7.2% against 10.7%. Maximum drawdown is −25.9% against −48.8%. ZB is held 40.9% of the time. Costs are 16.5% of capital and 30% of the pre-cost Sharpe. Deflated Sharpe is 0.851 against a 0.95 bar, so the harness rejects the rule. The page says Yahoo roll jumps sit inside the returns (issue 464). It flags a +10.4% bar on 2015-03-23 as a roll. The text cites Campbell and Shiller (1991) and Fama and Bliss (1987). The rule is the sign of one spread against a five-year mean. It is not those papers' regressions. This is a real backtest of outright ZB. It is not a peer-reviewed calendar-spread test.

## 3. CME SER-9725 and SER-9834

**Verdict: VERIFIED**

Both notices exist.

SER-9725. PDF dated 15 April 2026, SER# 9725: <https://www.cmegroup.com/content/dam/cmegroup/notices/ser/2026/04/ser-9725.pdf>. The subject is a "Change to the Minimum Price Increment" for the "Medium-Term U.S. Treasury Note Futures Calendar Spread (5-Year)" on CME Globex. The notice says "Effective Sunday, April 26, 2026, for trade date Monday, April 27, 2026" and that the exchange "shall reduce the minimum price increment" of that calendar spread, and move it from spread type SP to RT. Exhibit 1 labels the reduced minimum price increment 1/8 and the current increment 1/4 (2/8). The column extract did not yield one prose sentence that states both fractions the way SER-9834 does. The notice does not print the ticker ZF. The live 5-year specs pages returned almost no text, so the live ZF calendar tick was not read. The notice says RT was already offered for ZN, TN, TWE, ZB, and UB.

SER-9834. PDF dated 1 October 2026, SER# 9834: <https://www.cmegroup.com/content/dam/cmegroup/notices/ser/2026/10/ser-9834.pdf>. The notice says "Effective Sunday, November 1, 2026, for trade date Monday, November 2, 2026" and that the exchange shall reduce the minimum price increment of the "U.S. Treasury Note Futures (6½ to 8-Year)" calendar spread "from one-quarter of one thirty-second" of one point, "equal to $7.8125 per contract", "to one-eighth of one thirty-second" of one point, "equal to $3.90625 per contract". The strike-through in Rule 19102.C matches that. A search extract of the live 10-year specs page, stamped 2026-11-04, shows Globex ZN and a calendar spread of "1/8 of 1/32 of one point" equal to $3.90625. TN is the Ultra 10-year. The HTML notice URL was a search hit. The text used here is the PDF.

This supports the two trade dates and a cut to a 1/8 calendar tick. For ZF the 1/8 and 1/4 are exhibit labels. For ZN the "one-eighth of one thirty-second" sentence is in the notice.

## 4. TBAC Q4 2026 charge

**Verdict: PARTLY**

The charge exists. PDF: <https://home.treasury.gov/system/files/221/CombinedChargesforArchivesQ42026.pdf>. Section "Treasury Derivatives", Treasury Borrowing Advisory Committee, "November 4th, 2026". The filename is the Q4 2026 archive.

What it says. "Over the last two years", the "implied repo on TU, FV, TY and UXY" "ran roughly 0-15bp above matched SOFR OIS", "highest in TU and FV", cited to "Morgan Stanley, Sept. 2026". The words "late 2024" are not in that sentence. "Last two years" is dated from a September 2026 citation inside the 4 November 2026 charge. This is a cited range. It is not a backtest. No cover line naming Morgan Stanley as the presenter was found.

Asset managers: "asset managers have built a large net long position" in Treasury futures of "~$1.15tn notional", "peaking at ~$1.4tn in February 2026". The same paragraph sources that position to CFTC TFF, in line with a prior TBAC charge from Q1 2024, and not to Morgan Stanley. The 1.15 figure is the level then. The 1.4 figure is the February 2026 peak. The same charge also says Morgan Stanley puts the basis trade near $1.2tn in late September 2026, $1.35tn in late May, and a $1.5tn peak in January, and that Fed work (Monin 2026) puts the basis near $830bn and the swap-spread book near $305bn as of September 2025. Those figures are separate from the 1.15 and 1.4 pair.

The 0–15 bp band and the 1.15 and 1.4 notionals are in this charge. The implied-repo band is the Morgan Stanley citation. The asset-manager notionals are the CFTC citation. The charge does not call 1.15–1.4 a band that held for the whole window.

## 5. McCormick, Ramaswamy and De Vere (Dallas Fed, October 2026)

**Verdict: PARTLY**

The note exists. Matthew McCormick, Srini Ramaswamy, and Hugo De Vere, "Contract design, higher yields make basis trade alternatives attractive", Federal Reserve Bank of Dallas, 16 October 2026. Page: <https://www.dallasfed.org/research/economics/2026/1016>.

What it says. Note 9: "For the long basis position, we assume a skilled trader extracts roughly two ticks", "about 6.25 basis points", "per quarter in the classic bond contract." The two ticks are an input to a carry-to-risk proxy. That proxy is expected dollar carry over a one-year standard deviation of monthly spread changes. The note does not report a historical profit or a Sharpe ratio for that trader. The byline names all three authors. The "About the authors" block in the extract showed McCormick and Ramaswamy before the page was cut off.

This supports "about two ticks a quarter" as the authors' assumption on the classic bond contract, with their conversion of about 6.25 bp. It does not support a measured earning.

## 6. Siriwardane, Sunderam and Wallen (2025), Journal of Finance

**Verdict: PARTLY**

The paper exists. Emil N. Siriwardane, Adi Sunderam, and Jonathan Wallen, "Segmented Arbitrage", *Journal of Finance* 80(5), 2025, 2543–2590, first published 4 August 2025. DOI: <https://doi.org/10.1111/jofi.13469>. The Wiley abstract page was opened. The article body is behind a paywall and was not read. Numbers below are from the working papers.

NBER Working Paper 30561, October 2022: <https://www.nber.org/system/files/working_papers/w30561/w30561.pdf>. An HBS draft of October 2023: <https://www.hbs.edu/ris/Publication%20Files/24-030_1506d32b-3190-4144-8c75-a2326b87f81e.pdf>.

What the NBER PDF says. The extract breaks mid-sentence: "Average spreads vary significantly from 15 bps for the Treasury" and then "bps for the CDS-bond basis." The missing words were not recovered. Spreads are absolute annualised basis points of the gap between a no-arbitrage implied riskless rate and a benchmark. The HBS figure note dates a post-crisis window from 2010 to 29 February 2020. HBS Figure 2 lists 15 among the strategy averages. The Treasury strategy in that paragraph is the Treasury spot-futures spread. The full sentence that would lock "15 bps" to that strategy was not recovered.

On activity, the NBER text says hedge funds "earn the arbitrage spread on 60% of days" in Treasury futures, and dealers on 52% of days. "Earns" means the CFTC cohort's net futures position sits on the profitable side of the spread. It does not mean the funds pocket 15 bp of profit. The October 2023 HBS draft, which is closer to the journal version and uses 32 spreads, says Treasury-futures hedge funds earn the spread on 58% of days and dealers on 50%.

The 15 bp figure is the working-paper average absolute spread, in a broken sentence. The 60% figure is the 2022 working paper. The later draft says 58%. The published journal body was not opened.

## 7. Barth and Kahn (2025), Journal of Monetary Economics, and OFR WP 21-01

**Verdict: PARTLY**

Both versions exist. Daniel Barth and R. Jay Kahn.

Working paper. "Hedge Funds and the Treasury Cash-Futures Disconnect", OFR Working Paper 21-01, 1 April 2021. Page: <https://www.financialresearch.gov/working-papers/2021/04/01/hedge-funds-and-the-treasury-cash-futures-disconnect/>. PDF: <https://www.financialresearch.gov/working-papers/files/OFRwp-21-01-hedge-funds-and-the-treasury-cash-futures-disconnect.pdf>. The paper says that "at its peak" the hedge-fund positions associated with the basis trade were "between $400 – $500 billion". That was "more than 60%" of total hedge-fund Treasury exposure, "more than 70%" of hedge-fund repo borrowing, and more than 25% of dealers' repo lending. Total hedge-fund Treasury exposure went from $1.06tn at end-2017 to $2.02tn in September 2019. Repo borrowing went from $637bn in December 2017 to $1.19tn in September 2019. A large-basis-trader repo-gap estimate is $505bn in September 2019. Leverage is defined as gross assets divided by net assets. The text says the trade uses high leverage, margins, and haircuts. No single leverage multiple was in the extracts.

Journal. "Hedge funds and the Treasury cash-futures basis trade", *Journal of Monetary Economics* 155, 2025, 103823. DOI: <https://doi.org/10.1016/j.jmoneco.2025.103823>. The abstract on ScienceDirect and on EconPapers says: "At times, the trade has surpassed $1 trillion in gross exposures." Basis traders "account for more than 60%" of all hedge-fund Treasury positions and "70% of all hedge fund repo." The full journal PDF was not opened. The SSRN record 3817544 was seen. Its title had been updated toward the journal title, last revised 9 June 2025.

This supports a 2021 peak size of $400–500 billion and a 2025 abstract statement that gross exposure has surpassed $1 trillion, with the 60% and 70% shares. A numeric leverage multiple was not found.

## 8. Fleckenstein and Longstaff (2020), Review of Financial Studies

**Verdict: VERIFIED**

The paper exists. Matthias Fleckenstein and Francis A. Longstaff, "Renting Balance Sheet Space: Intermediary Balance Sheet Rental Costs and the Valuation of Derivatives", *Review of Financial Studies* 33(11), November 2020, 5051–5091, published online 16 March 2020. DOI: <https://doi.org/10.1093/rfs/hhaa033>. PDF opened: <https://www.anderson.ucla.edu/sites/default/files/document/2021-12/Renting%20Balance%20Sheet%20Space%20Intermediary%20File70.pdf>.

What it says. The paper says "we focus on 5-year Treasury notes and Treasury note futures." The funding basis is the implied repo from the 5-year note future minus the actual repo rate on 5-year notes. The sample is June 1991 to December 2018, 110 quarterly contracts, Bloomberg prices, and GovPX special repo. "The average funding basis is 58.70 basis points." Table 4 gives the same 58.70 for the full sample (pre-crisis 58.79, post-crisis 58.56), with N = 6,943. The basis reached 200 bp or more in 1998, 2000–02, and 2008. A positive basis means the future is rich: implied repo is above actual repo. This is a measured average basis. It is not a net trading Sharpe.

This supports an average five-year funding basis of +58.70 bp over 1991–2018.

## 9. Irwin, Sanders and Yan

**Verdict: VERIFIED**

The paper exists. Scott H. Irwin, Dwight R. Sanders, and Lei Yan, "The order flow cost of index rolling in commodity futures markets", *Applied Economic Perspectives and Policy* 45(2), June 2023, 1025–1050. DOI: <https://doi.org/10.1002/aepp.13297>. Author PDF dated 20 January 2022: <https://scotthirwin.com/wp-content/uploads/2022/02/Irwin_Sanders_Yan_AEPP_All.pdf>.

What it says. The spread between nearby and deferred commodity futures "decreases significantly" in 1991–2011 and reverses after the roll. "Spread impacts disappear in the post-financialization period" of 2012–2019. This is an event study of commodity-index rolls. It is not a study of CME Treasury calendar spreads. An X thread by Irwin on 8 July 2022, read through Thread Reader, says the 2012–2019 spread impact "disappears again entirely" and gives a maximum earlier impact of 40 bp per roll. The thread is secondary to the paper. Dollar totals in the PDF introduction were not needed for this claim.

This supports the claim that commodity index-roll impacts disappeared after 2012, on the paper's 2012–2019 window.

## 10. CME and Interactive Brokers CBOT fees

**Verdict: VERIFIED**

The IB schedule exists. "Fees Charged to Offset CBOT Exchange and Regulatory Fees Paid by IBKR": <https://www.interactivebrokers.com/en/accounts/fees/CBOT.php>. The page says the rates "generally reflect Non-Member rates charged by Globex."

Non-Members column, US dollars per contract: ZT, Z3N, and ZF 0.65; ZN and TN 0.80; ZB and TWE 0.87; UB 0.95. Equity Firms column: ZT, Z3N, and ZF 0.13; ZN, TN, ZB, TWE, and UB 0.14. The band 0.65–0.95 is the span of those non-member Treasury futures rows. The band 0.13–0.14 is the equity-firm column. These are exchange-fee recoveries. They are not a full commission. An NFA fee of about 0.02 for non-members is on the same page and is outside the claim. The page does not print the words "per side". A per-contract Globex exchange fee is the usual per-side charge.

The CME file "CBOT Financial Product Fee Schedules as of August 24, 2026", <https://www.cmegroup.com/company/files/cbot-fee-schedule-2026-08-24.pdf>, shows the same non-member Globex cluster, 0.65, 0.80, 0.87, and 0.95. The equity-member lines in that PDF extract were not cleanly paired to products. The 0.13 and 0.14 figures were read from the IB page. Search results included IB language mirrors. The US page is the one cited.

This supports non-member Treasury futures exchange fees of about 0.65–0.95 and equity-firm fees of 0.13–0.14, as a recovery of Globex rates. The product rows differ inside that band.
