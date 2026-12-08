# Grok scout, 7 December 2026

New ideas only. The tested list in the brief is excluded. Where a paper is close to a tested rule, the difference is stated. Holding periods are 5 minutes to 4 weeks. Options are not traded. No other country's bond is the traded asset.

Eight ideas are ranked by how credible the post-2018 evidence is. None of them publishes a futures P&L net of the desk's cost table. Several are regressions, not trading-rule backtests. The rule below is the paper's result, or a direct translation of it, and the text says which.

## Ranked list

1. Quarter-end bid for Treasury bills (Sun and Tian, 2026). Full post-2018 span inside a daily security-level study. Calendar is known in advance. Effect dies past one year, so it is a bill trade.
2. Treasury buyback listing (Zhou, IMF, May 2025). The whole sample is the live program from May 2024. Short. Measured in cash off-the-runs, not in futures.
3. Pre-FOMC day only when labor-market attention is high (Peng and Pan, draft 26 December 2025). The unconditional day is already inside FOMC-1. The split is the new piece. No post-2018-only table was visible.
4. Month-end trend in the 2-year future (Vojtko and Dujava, 4 March 2026). Sample runs through January 2026. Performance tables were behind a login. Reported before costs. The 1-month rule overlaps rejected TSM-1.
5. Hedging pressure in Treasury futures (Gao, Hu, Li, and Liu, Journal of Banking and Finance, May 2026). Sign is clear. Sample ends June 2022. No trading-rule P&L in the pages that opened.
6. One-month Treasury excess returns, gated by PMI (Li and Rockinger, December 2025 draft). Horizon fits. The draft says "do not cite." Sharpe table was not in the text that extracted.
7. Jump-based volatility timing of Treasury futures (Zhang, Hung, and Chiu, Journal of Futures Markets, 20 January 2025). Out-of-sample economic value, and they say it survives costs. Sharpe, contracts, and the exact rule did not open.
8. Switch a negative bond-return forecast to the historical average (Wan and Xing, Finance Research Letters, April 2025). Abstract gives utility gains. Horizon and sample end did not open. If the return is the usual one-year excess return, it sits outside this book.

## 1. Quarter-end bid for Treasury bills

Source. Jialu Sun and Yuan Tian, "Private Money, Public Debt: Quarter-End Price Pressure in Treasury Bills." SSRN posted 3 July 2026, revised 21 September 2026, abstract 6913784. The July 2026 draft is the AFA file at `https://afajof.org/management/viewp.php?n=261604`. That draft is the one read here.

Rule. Cash Treasury bills with remaining maturity under one year. Yields start falling about two weeks before quarter-end, bottom on the quarter-end day, and take about two weeks to recover. Notes and bonds longer than one year do not show the pattern. A translation that stays inside four weeks: buy bills at the close 10 business days before quarter-end and sell at the quarter-end close, or sell the rich bills at the quarter-end close and cover 10 business days later. They do not say which leg is larger, and they do not run this as a trading rule. Do not express it in SR1 or ZQ. Those contracts track overnight funding, which spikes the other way on the same dates (Bostrom, Bowman, Rose, and Xia, FEDS Note, 6 June 2025). Do not express it in ZT. The paper says the effect is absent past one year.

Sample. Daily security-level Treasuries, 2012 through 2024. Every year from 2019 through 2024 is inside that sample. It is not a sealed post-2018 holdout. The authors say the date is known in advance and the move is not arbitraged away.

Numbers. Quarter-end spreads are 3 to 9 basis points lower than other days, after controls for security traits, monetary policy, auctions, and issuance type. The gap shrinks as maturity rises, inside the bill sector. A money-fund inflow equal to 1 percent of bill market value lowers bill yield spreads by 4.9 basis points. No gross trading P&L, no net P&L, no Sharpe, no cost assumption.

Costs. Not stated. Bill bid-ask is the relevant cost. Futures ticks are not.

Testable here. Yes for a constant-maturity bill proxy: Treasury and FRED bill rates, plus the quarter-end calendar. The paper's security-level design needs CUSIP prices. Those are public in principle and are not in the futures bar file. ZT, ZN, SR1, and ZQ are the wrong instruments.

Flag. Academic working paper. Not a vendor blog. Not a net-of-cost backtest.

## 2. Treasury buyback listing

Source. Jing Zhou, "Testing the Liquidity Support Effects of the U.S. Treasury Buyback Program," IMF Working Paper 2025/088, 9 May 2025. `https://www.imf.org/en/publications/wp/issues/2025/05/09/testing-the-liquidity-support-effects-of-the-u-s-566801` and the eLibrary text of the same paper.

Rule. Liquidity-support buybacks started in May 2024. The sector and the date are on the public schedule. The CUSIP list is released before the operation. On the list-release day, listed off-the-run bonds are compared with unlisted bonds in the same maturity bucket. The paper's result is a listing effect, larger than the later purchase effect. A translation: at the list timestamp, buy the listed sector and hold through the operation, then flatten. The measured objects are cash CUSIPs. A futures version (ZT, ZF, ZN, TN, ZB, or UB matched to the bucket) is a transfer, not a result in the paper. This is not OPS-1. OPS-1 is Fed purchases. It is not INV-1. INV-1 is dealer inventory after coupon settlement.

Sample. The program from May 2024. The paper is dated 9 May 2025 and discusses the April 2025 selloff, so the write-up reaches early 2025. The regression end date was not in the text that opened. The whole sample is post-2018. It is short.

Numbers. Listed bonds' bid-ask spreads narrow by 0.2 basis point versus unlisted bonds in the same bucket. That spread effect is mostly on the listing day. Bid and ask prices rise by about 10 cents and 4 cents after listing and purchase, respectively. The price effect lasts past the buyback date. The listing effect is stronger in the shortest buckets (bid-to-cover about eight, versus about three elsewhere) and when primary dealers already hold a large position in the bucket. No Sharpe. No futures P&L.

Costs. The 0.2 basis point spread narrowing is a liquidity result, not a round-trip trading cost. Price moves are in cents per 100 of face. No futures tick cost.

Testable here. The schedule, the list, and the results are on Treasury Fiscal Data. Futures bars can proxy the sector. The paper's CUSIP prices and dealer positions are not in the futures file. A futures test can falsify the spillover. It cannot reproduce Zhou's CUSIP regression.

Flag. IMF working paper. Live sample, not a long out-of-sample test.

## 3. Pre-FOMC day, only in high labor-market attention

Source. Qing Peng and Jun Pan, "The Pre-FOMC Drift and the Secular Decline in Long-Term Interest Rates." Current draft 26 December 2025, on the AEA 2026 program page `https://www.aeaweb.org/conference/2026/program/paper/nNSh7NKz`. SSRN 4764451, first written 15 March 2024, revised 2 June 2026. The numbers below are from the 26 December 2025 draft.

Rule. On the day before a scheduled FOMC announcement, the 10-year zero-coupon yield falls. The 2-year yield does not, in any reliable way. The fall is there when labor-market uncertainty, measured by their unemployment attention index, is above its median. It is absent when that index is below the median. Translation: if unemployment attention is above its trailing median at the prior close, buy ZN or UB at the close two sessions before the statement and sell at the close on the day before the statement. If attention is below the median, do nothing. Do not use ZT. FOMC-1 already trades the unconditional day before the meeting, inside the three-day window, and that day carried the development result. The new piece is the attention split. Re-running the unconditional day would repeat FOMC-1.

Sample. The draft's yield decline is a long sample (the text discusses 1989 through 2025). Meetings through December 2025 are in the current draft. A table that isolates 2019 onward did not appear in the pages that opened. Post-2018 evidence is "inside the full sample," not a dated forward test.

Numbers. Unconditional 10-year yield change on that day: −0.79 basis point, t-statistic 2.40, against a full-sample daily average of −0.04 basis point. Of that, the term-premium piece is −0.71 basis point, t-statistic 2.35. Above-median labor-market uncertainty: −1.91 basis points, which they call significant. Below median: −0.01 basis point, not significant. The 2-year yield change on the same day is about −0.24 to −0.25 basis point and insignificant. The two sentences in the draft differ by 0.01 basis point. No futures price P&L, no cost, no Sharpe.

Costs. Not stated. One ZN round trip is the relevant cost. The gross yield move is under 2 basis points, so costs can eat it.

Testable here. FOMC dates and ZN or UB settlements, yes. The attention index is Fisher, Martineau, and Sheng's series. It is not a FRED series in the brief's data list. A public substitute would be a different test.

Flag. Academic draft. The unconditional day is already tested. The split is not.

## 4. Month-end trend in the 2-year future

Source. Radovan Vojtko and Cyril Dujava, "2-Year Notes Momentum: Extracting Term Structure Anomalies from FOMC Cycles," Quantpedia, 4 March 2026. `https://quantpedia.com/2-year-notes-momentum-extracting-term-structure-anomalies-from-fomc-cycles/`. SSRN 6344979, posted 27 April 2026. A Quantpedia video of 15 March 2026 is `https://www.youtube.com/watch?v=mbucjS_F5_g`.

Rule. CME 2-year note future (TU), continuous series, first-of-month roll, backward-ratio adjustment. Sampled at month-end, July 1990 through January 2026. Rate-of-change lookbacks of 1, 2, 3, 6, 9, 12, and 24 months: long if that lookback return is positive, short if it is negative, otherwise the long-only and short-only variants stay flat. A moving-average version uses windows of 2, 3, 4, 5, 6, 9, 12, and 24 months. Execution at the month-end close. They argue the front end trends because the Fed moves in long cycles, and that price momentum picks the cycle up without a macro model. The position is reset monthly, so the decision horizon is about one month. A trend can stay on for much longer than four weeks. That is at the edge of this book's holding-period cap. TSM-1 already rejected one-month time-series momentum in this future. The 1-month rate-of-change is that rule. The difference is the longer lookbacks, and the moving-average versions. TREND-1 was daily multi-speed trend in the 10-year and Ultra 10-year, not this contract and not this monthly clock.

Sample. July 1990 to January 2026. Years after 2018 are inside the same backtest. They do not report a separate 2019-onward holdout on the page that opened.

Numbers that were visible. Passive long-only: about 0.42 percent a year, Sharpe about 0.5 with a zero risk-free rate, cumulative value from 1.00 in 1994 to 1.16 by 2025, and a drawdown of about 5 percent from 2021 to 2023 (1.22 down to 1.16). Active-rule tables did not open. They are behind the site login. The page says results are before transaction costs. A transcript fragment from the 15 March 2026 video, returned by search, puts the 12-month long-short Sharpe near 0.8. That figure was not on the article page. Treat it as unverified.

Costs. None. They say the numbers are an upper bound before costs.

Testable here. Yes. Daily TU settlements from 2010, month-end sampling, their roll rule.

Flag. Practitioner research shop. Gross of costs. Tables not opened. One-month version overlaps a rejected test.

## 5. Hedging pressure and the futures risk premium

Source. Xin Gao, Guanglian Hu, Bingxin Li, and Rui Liu, "Risk Premiums in the U.S. Treasury Futures," Journal of Banking and Finance, volume 186, May 2026, article 107669. SSRN 6754141, written 3 November 2025, posted 13 May 2026.

Rule. They price coupon-bond futures with a no-arbitrage model (latent factors plus a GARCH volatility factor) and relate the model premium to trader positions. The premium is lower when commercial traders and asset managers are more net long, and higher when leveraged funds and dealers are more net long. That is the hedging-pressure sign. A translation, which is not their backtest: after each CFTC report, if asset-manager net length in the note or bond future is in the top part of its own history, underweight the long futures premium for the next month. The regression coefficients, the cutoff, and any portfolio Sharpe were behind the Elsevier paywall. The open page says they use two note contracts and the bond contract. The tenor digits were stripped from the extract, so the tenors are not stated here.

Sample. Monthly closes, March 2000 through June 2022. Contract maturities from one to nine months. 2019 through mid-2022 sits inside the estimation sample. Nothing after June 2022 was reported in the pages that opened.

Numbers. Model futures risk premiums are positive on average and larger for longer-maturity bonds and longer-dated contracts. The position link is "robust" and "significant" in their words. No basis-point premium, no t-statistic, and no Sharpe were in the open text.

Costs. Not a trading simulation. None stated.

Testable here. Yes, as a new test: CFTC TFF or COT, plus ZF, ZN, and ZB settlements. Extending past June 2022 is the part they did not publish. Onur, Orlov, and Robe (SSRN 4856483, revised 18 September 2025) show that much of what the TFF calls a "spread" in Treasury futures is a directional offset, not a calendar spread. Leveraged-fund shorts also mix the cash-futures basis trade with outright shorts. A raw net-position signal inherits that mix.

Flag. Peer-reviewed. In-sample through June 2022. Not a published trading rule. Not evidence after June 2022.

## 6. One-month excess returns, PMI gate

Source. Yao Li and Michael Rockinger, "Treasury Bond Excess Return Prediction: Machine Learning Insights," December 2025. PDF at `http://wp.lancs.ac.uk/fofi2026/files/2026/03/FoFI-2026-125-Yao-Li.pdf`. The cover says "First Draft. Do not cite. Do not disseminate." It is listed here because it was opened. It should not be cited as a finished paper.

Rule. One-month excess holding-period return on Treasury zeros (h = 1 month). Forecasts from January 1990, expanding window, parameters re-estimated every two years. The predictors that survive their selection are stock-market momentum, Ludvigson financial uncertainty, the US PMI, Cieslak-Povala trend inflation, and a yield-curve slope. PMI prints around the first and third business day, so it is known in time for that month's forecast. Nonlinear models, and an elastic-net plus neural-net hybrid, do better when PMI is low. A translation: once a month, after the PMI release, go long the maturity bucket whose one-month forecast is positive, using ZF or ZN as the futures stand-in for the two-year to ten-year zeros. Exact weights were not extracted. CYCLE-1 already tested yields against trend inflation. POL-1 tested news-based policy uncertainty, which is a different series from Ludvigson's financial-uncertainty index. TSM-1 tested one-month price momentum as a standalone rule. The package, and the low-PMI nonlinear gate, is the difference.

Sample. Gurkaynak-Sack-Wright yields from 14 June 1961 to 12 September 2025. Evaluation from January 1990. 2019 through 2025 is inside the expanding window. A frozen post-2018 block was not extracted.

Numbers. The text claims out-of-sample R-squared gains and certainty-equivalent and Sharpe improvements, especially for short and medium maturities in normal and low-PMI states. The table values did not come through in the text extract. No number is invented here.

Costs. Not extracted. A one-month futures roll is the practical cost.

Testable here. Yes, in a simpler form: PMI, CPI, a public uncertainty index, equity momentum, the yield slope, and ZF or ZN monthly returns. Their neural net is a new specification, not a one-line rule.

Flag. Authors' draft forbids citation. Numbers not verified from a table.

## 7. Jump-based volatility timing

Source. Xueer Zhang, Jui-Cheng Hung, and Chien-Liang Chiu, "Do Price Jumps Matter in Volatility Forecasts of US Treasury Futures?," Journal of Futures Markets, volume 45, issue 4, pages 326–342. First published 20 January 2025. DOI 10.1002/fut.22567. Received 17 May 2024, revised 21 September 2024, accepted 8 January 2025.

Rule. From the open abstract only. Forecast Treasury-futures volatility with a model that includes price jumps, and run a volatility-timing strategy. They compare it with forecasts that ignore jumps. The gain is larger in the sharp rate-rise subsample. They say the result holds for the nonparametric jump tests they use, for transaction costs, and for the rebalancing method. Contracts, lookback, position sign, and rebalance clock are in the paper. They did not open.

Sample. Not in the abstract. "The entire out-of-sample period" and a sharp rate-rise subperiod are mentioned. A 2019 split was not visible. This is the weakest date claim in the eight.

Numbers. "Substantial enhancements" in statistical and economic terms. No Sharpe, no basis points, no cost in ticks. Those figures are paywalled.

Costs. They say the economic result is robust to transaction costs. The cost level was not visible.

Testable here. Yes if the paper's contracts are the CME Treasury futures. One-second bars can build jumps. Do not implement until the PDF is opened. The rule above is not complete enough to code.

Flag. Peer-reviewed. Body not opened. In-sample versus post-2018 status unknown.

## 8. Replace a negative bond forecast with the historical average

Source. Runqing Wan and Bingxin Ann Xing, "Can switching between predictive models and the historical average improve bond return predictability?," Finance Research Letters, volume 75, April 2025, article 106874.

Rule. From the abstract. Forecast Treasury bond returns with a predictive model. If that forecast is negative, throw it out and use the historical average instead. They say this beats the raw forecast and also beats setting negative forecasts to zero.

Sample. Not in the abstract. The article body did not open. Whether 2019 onward is a separate block is unknown.

Numbers. In their main analysis, the original models' average return and certainty-equivalent return are 0.76 percent and −0.38 percent. Switching raises those averages to 2.27 percent and 0.63 percent. Units are as printed in the abstract. Horizon is not stated. If these are annual excess returns, the hold is outside the four-week cap and the idea drops out of this book.

Costs. Not in the abstract. The certainty-equivalent figure is an investor utility, not a futures tick cost.

Testable here. Only after the horizon is checked. Predictors in this literature are yields and macro series on FRED, mapped to ZN monthly returns. Not worth a build until the PDF confirms a one-month return.

Flag. Peer-reviewed abstract only. Horizon unconfirmed. Possible miss on the holding-period cap.

## Seen, and not ranked as a trade

Supply shocks are identified inside the announcement window. Huixin Bi, Maxime Phillot, and Sarah Zubairy, "Treasury Supply Shocks: Propagation Through Debt Expansion and Maturity Adjustment," NBER Working Paper 35098, 20 April 2026. A shock that raises debt-to-GDP by 1 percentage point over two years lifts the 10-year yield by 1.7 basis points on impact and 2.8 basis points at the peak, mostly through the term premium. A maturity-extension shock that lengthens weighted-average maturity by one month over two years steepens 10s2s by 1.7 basis points on impact. The Kansas City Fed summary of the same project says the 10-year yield rises 1.3 basis points on impact for a 1 percent debt-to-GDP path. The futures move in a narrow window around the auction announcement is the shock itself. There is no slow post-window trade in what was opened. Daniel O. Beltran and Canlin Li, International Finance Discussion Paper 1447, 18 September 2026, say a $100 billion increase in Treasury supply now raises five-year yields by about 3 basis points. That is an elasticity for sizing, not a timed entry.

Off-the-run liquidity is a cost fact. Alain Chaboud, Ellen Correia Golay, Michael J. Fleming, Yesol Huh, Frank M. Keane, and Or Shachar, Liberty Street Economics, 30 June 2026. In the 2-year sector, the average effective spread is 0.66 basis point on the on-the-run, 1.22 on the first off-the-run, and 2.23 on the second off-the-run. Cheapest-to-deliver bonds trade more than other off-the-runs of similar age. No return rule.

Month-end volume is not a new return. Michael J. Fleming, Jonathan Palash-Mizner, and Or Shachar, Liberty Street Economics, 9 October 2025. Treasury volume is about 58 percent higher on the last trading day than on other days. Off-the-runs are about twice as active. The rise is larger in the dealer-to-customer segment and larger for TIPS and floating-rate notes than for notes and bonds. A 24 September 2024 post by Henry Dyer, Fleming, and Or Shachar says benchmark price impact has been about 28 percent lower on that day since 2020. EOM-1 already tests the duration bid. These posts do not add a return.

Quarter-end funding is the other side of idea 1, and it was already in the public notes. Bostrom, Bowman, Rose, and Xia, 6 June 2025: since March 2023, SOFR has risen above the overnight reverse-repo rate at quarter-ends, by as much as 25 basis points in September 2024 and at year-end 2024. That is a spot-rate fact. It does not say the futures were cheap before the date.

Basis sensitivity is a risk limit, not an entry. Srini Ramaswamy, Hugo De Vere, Matthew McCormick, and Seth Searls, Dallas Fed, 15 July 2025. Even with a full three months to delivery, a 40 to 50 basis point repo-rate increase is what it takes to move the basis by about 3 ticks. Monthly net-basis volatility has been about 3 ticks. A small funding wiggle is not, on their arithmetic, a 3-tick stop.

TFF "spreads" are often outright risk. Esen Onur, Alexei G. Orlov, and Michel A. Robe, SSRN 4856483, revised 18 September 2025. Using regulatory data, much of what is labeled a spread in Treasury futures is a non-cancelling directional offset. Calendar-spread signals built from the public spread column mis-read the position. ROLL-2 and RREV-1 already tested calendar-spread rules.

SOFR futures versus realized SOFR is a tight pricing link in the older evidence these papers still cite. Matthew Bickersteth, Yining Ding, and Marek Rutkowski, Mathematical Finance, 2026, cite Heitfield and Park (2019): futures-implied SOFR term rates predict realized compounded SOFR accurately in most periods. That citation is not a new post-2018 trading edge. The 2026 paper is a pricing article. A Portuguese thesis opened in search (Universidade Católica Portuguesa, file dated in the fetch metadata as 6 July 2026) reports a maximum absolute gap of 1.25 basis points between a synthetic three-month SOFR future and the market price. That is a pricing error, not a strategy, and the thesis was not read in full.

Duffie, Fleming, Shachar, Van Tassel, and Wycherley, NBER conference slides, 18 September 2025, are a buyback project in progress. The slides show high offer-to-max ratios in the 20-year to 30-year bucket. They are not a return table. An Odd Lots interview in the search results has Duffie saying the research was still in progress.

QuantSeeker, 4 December 2026, revisits month-end Treasury futures and ETFs from 2010 to 2026, citing Martinetti, Soebhag, and Verwijmeren (2026). The article is paid. No number from it is used. EOM-1 already covers that trade.

## Social sources

X was searched. The posts below are views. None has a backtest, a cost, or a dated forward test. Grade E.

Jorge Adrian, 5 December 2026, `https://x.com/JorgeCalderonMx/status/2129299598384435644`. Says the three-month SOFR futures curve shifted within a month and that wider spreads, "specifically for 3Q27," are interesting. No rule and no P&L.

James E. Thorne, 5 October 2026, `https://x.com/DrJStrategy/status/2107213347284455784`. Quotes a two-year SOFR swap spread of −14.55 basis points and a five-year spread of −29.10, plus auction bid-to-cover and a 2.7 basis point 30-year stop-through. The conclusion is a policy view. AUC-1 and AUC-2 already tested auction pressure.

Ben Kizemchuk, 2 December 2026, `https://x.com/BenKizemchuk/status/2128243573946532109`. Says the ratio of three-month to one-month SOFR futures has turned up from its weakest momentum since 2022, and that the next surprise is more likely dovish. No sample and no P&L.

Financelot, 31 August 2026, `https://x.com/FinanceLancelot/status/2094565913253024095`. Says SOFR volume fell from $3.5 trillion to $2.84 trillion and that this means hedge funds are leaving the basis trade, so Treasury demand falls and yields rise. Official notes opened in this scout (Dallas Fed, 15 July 2025; the Treasury buyback paper's account of April 2025) describe the basis book as stable in that stress. The post is a mechanism story, not a measured unwind.

A keyword search for Joseph Wang (`FedGuy12`) in 2026 returned no posts. A latest-keyword search on "Treasury futures" plus "Sharpe" or "backtest" since 1 January 2026 did not return a named practitioner with a costed rule. The hits were market wraps and a job advert.

## Gaps

- Elsevier and Wiley blocked the Gao, Zhang, and Wan tables. Tenor digits in the Gao extract were stripped by the page text.
- Quantpedia's active-rule tables need a login. The 0.8 Sharpe is a video-transcript fragment, not a table.
- Li and Rockinger's performance tables did not extract, and the draft forbids citation.
- Zhou's regression end date, Peng and Pan's post-2018 split, and Zhang's sample dates were not in the opened text.
- No 2023–2026 paper opened here gives a net futures Sharpe, after a stated tick cost, on a sample that starts in 2019 or is a sealed holdout.
- Cash CUSIP prices, dealer inventories, and the unemployment attention index are outside the futures-plus-FRED set. Ideas 1, 2, and 3 are only partly testable on the free futures file.
- The basis and implied-repo comments in the Q4 2026 TBAC charge PDF were seen as a search extract, not a full read. They are not used as a ranked idea. Implied repo needs cheapest-to-deliver prices and repo, which this desk's public file does not hold in the form those trades need.
