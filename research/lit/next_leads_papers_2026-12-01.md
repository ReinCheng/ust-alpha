# Paper details for the next leads: pre-FOMC day −1 drift and 60/40 rebalancing (Grok, 2026-12-01)

Brief: `research/briefs/next_leads_paper_details.md`. Grok 4.7 xhigh, web search. Unverified by hand; citations to be spot-checked before any pre-registration.

The newest public full text of Paper A is Jun Pan and Qing Peng, “The Pre-FOMC Drift in Long-Term Treasury Bonds,” current draft 2 June 2026, at https://en.saif.sjtu.edu.cn/junpan/FOMC_new.pdf (SSRN 4764451, last revised 2 June 2026). An earlier title was “The Pre-FOMC Drift and the Secular Decline in Long-Term Interest Rates.” Numbers below are from that June 2026 draft unless a draft is named. The July 2, 2025 CUHK draft (https://www.cuhk.edu.hk/fin/event/CUHK-RAPS-RCFS-Conference2025/CUHK-RAPS-040.pdf) had a 10-year drop of 0.81 bp (t = 2.42) through December 2022. The December 26, 2025 AEA draft (https://www.aeaweb.org/conference/2026/program/paper/nNSh7NKz) already had 0.79 bp.

The full text opened for Paper B is NBER Working Paper 33554, March 2025, https://www.nber.org/system/files/working_papers/w33554/revisions/w33554.rev0.pdf. SSRN 5172097 was last revised 8 March 2026, and a Fisher College version is dated 14 January 2026 (SSRN 5122748). Those later full PDFs were not publicly readable here, so every B quote is from the March 2025 NBER file.

## A1. Window, close, one-day and unscheduled meetings

Day 0 is the scheduled announcement day. The pre-FOMC Treasury drift is the yield change from the close of day −2 to the close of day −1. Section 2: “we define the pre-FOMC UST drift as the yield change from day −2 to day −1 prior to the FOMC announcement, which does not contain the FOMC meeting outcome.” Table 7’s note: “The pre-FOMC change in the 10-year yield is measured from the close of day −2 to the close of day −1.” The introduction calls this “the 24-hour window that ends at the market close of the day before the FOMC announcement” and says that day “is also the first day of the two-day FOMC meeting.”

The clock of that yield close is not stated. The paper does not say 15:00 ET, 16:00 ET, Bloomberg, or the FRB cash close for the Adrian–Crump–Moench zero-coupon series. Figure 2 uses 16:00 ET as the end of the U.S. stock day, and says Treasury and equity futures “close at 17:00 ET and reopen at 18:00 ET.”

Main sample: September 1994–December 2025, 250 scheduled announcements (Section 2). Unscheduled meetings are out of that sample. They enter only the Hillenbrand-style cumulative plot. Figure 4, Panel A, “includes scheduled and unscheduled FOMC meetings.” Footnote 12: before 1994, day 0 for a scheduled meeting is the day after the meeting; for an unscheduled meeting before 1994, day 0 is “the meeting day when the market learned about changes in the federal funds rate as identified by Kuttner (2001).”

One-day meetings are not given a separate rule. Appendix B says that after 1994 “day 0 is the actual announcement day, which is the second day of the two-day FOMC meetings.” The paper does not say it drops one-day meetings or remaps them.

## A2. Instruments, maturities, sizes, t-statistics

Instruments in the main table are daily zero-coupon yields, term premia, and expected-short-rate components from Adrian, Crump, and Moench (2013), plus one-year forward rates starting 9, 4, and 1 years ahead from Gürkaynak, Sack, and Wright (2007). Federal funds futures are FF7, FF4, and FF1 (6-month-ahead, 3-month-ahead, current month). Robustness adds FRB constant-maturity yields, CRSP on-the-run transaction yields, and CRSP Fixed Term Index returns (footnote 7 and Appendix B). Units in Table 2 are basis points of yield, or of the term-premium and expectations components.

Table 2, Panel A, FOMC[−1], September 1994–December 2025, t-statistics in brackets:

| Series | Mean (bp) | t |
|---|---|---|
| UST10 | −0.79 | −2.39 |
| TP10 | −0.71 | −2.34 |
| EH10 | −0.08 | −0.35 |
| UST5 | −0.63 | −1.91 |
| TP5 | −0.59 | −2.61 |
| EH5 | −0.04 | −0.14 |
| UST2 | −0.25 | −0.81 |
| TP2 | −0.33 | −1.74 |
| EH2 | +0.08 | +0.26 |
| FF4 | +0.33 | +1.16 |
| FF1 | +0.50 | +1.23 |
| FF7 | +0.28 | +0.90 |
| All days, UST10 | −0.04 | −0.58 |

Same window, other days: FOMC[0] UST10 −0.78 (t = −1.83), UST5 −0.96 (−2.05), UST2 −0.75 (−1.80). FOMC[1] UST10 −0.53 (−1.12). Table 1 means match: pre-FOMC UST10 −0.79 bp (std 5.20, N = 250); other days −0.01 bp (N = 7,570). Section 3.2: the day−1 raw return of the 10-year zero is “around 10 basis points”; the 6-month return is “statistically indistinguishable” from other days. A 30-year yield is not reported.

Subsample that is tabulated, Table A2, Panel C, excluding 2008–2009, N = 234: UST10 −0.70 (t = −2.25), forward 10-year −0.92 (−2.50), TP10 −0.79 (−2.69), UST2 −0.01 (−0.03), TP2 −0.35 (−1.84), FF4 +0.51 (+1.87). Section 3.4’s prose matches: about −0.7 bp at 10 years and −0.01 bp at 2 years, with the term premium “larger in magnitude” than the full-sample −0.71.

A pre/post-2008 split, a post-2015 split, and a ZLB split of the day−1 mean are not stated. Table A2, Panel A, an easing-cycle dummy on UST10[−1] is −0.75 (t = −1.26). Panel B, QE1, QE2, QE3, and QT dummies on UST10[−1] are −0.10 (−0.07), −2.23 (−1.43), +0.84 (+1.28), and +0.32 (+0.35). The unemployment-MAI coefficient in that same column stays −0.87 (t = −2.28). Section 3.3 says that before March 2022 the three-day decline was concentrated on the day before the announcement, and that after March 2022 the day-0 decline is “large and statistically significant” and “largely unfolds during the post-meeting press conference.” No separate post-2022 t-statistic for day −1 is given.

Cumulative, June 1989–December 2025, scheduled and unscheduled, FRB constant-maturity 10-year: the day−1 window contributes about −3.09 percentage points, “nearly 40% of the total 7.91 percentage-point decline” over the three-day window (Section 3.3).

## A3. Intraday path and futures

Yes. Tick-by-tick E-mini 10-year Treasury note futures and E-mini S&P 500 futures from CME, January 2004–June 2025. The most active contract by volume is kept, following Hu, Pan, Wang, and Zhu (2022). One missing scheduled day named is 29 January 2014 (footnote 8). Figure 1 is a minute-by-minute average cumulative return, so ticks are aggregated at least to the minute. One-minute bars of ZN, TN, ZB, or UB are not stated. Only the 10-year note future is plotted.

Section 3.1 and Figure 2: the futures return “begins to rise at 19:00 ET on day −2,” the Tokyo open, “and peaks at 12:00 ET on day −1,” the London close. Tokyo is 19:00–04:00 ET. London is 03:00–12:00 ET. Over that non-U.S. window the average 10-year futures return is “approximately 7.26 basis points, with a statistically significant t-statistic of 2.82.” From 12:00 to 17:00 ET on day −1 the return is “around −2.05 basis points, with a t-statistic of −1.76.” Those are futures price basis points, not yield basis points. The equity drift in the same figure starts later. Lucca and Moench’s stock window is described as rising after 14:00 ET on day −1. The vertical line on the figure is 14:15 ET.

## A4. Macro Attention Index and other conditioners

Definition, Section 2 and Section 4.3, citing Fisher, Martineau, and Sheng (2022, Review of Financial Studies): MAI is the share of New York Times and Wall Street Journal articles on a day that concern a named macro topic. The series used are demeaned unemployment MAI and monetary MAI. “We thank Jinfei Sheng for sharing the updated data which ends in 2025.” UMAI in the regressions is the unemployment-MAI level on day −3. HMAI equals 1 if that level is above its median. The sample over which the median is computed is not stated. ΔUMAI is the change from day −5 to day −3.

Whether the index is on a public real-time feed before day −1 is not stated. The paper treats the day−3 value as ex ante for the day−2 to day−1 yield change. The series itself is author-shared through 2025.

Table 6, Panel A, N = 250. On UST10[−1], constant −0.08 (t = −0.17) and HMAI −1.42 (t = −2.02). The high-MAI meetings therefore average about −1.50 bp and the low-MAI meetings about −0.08 bp. The prose says the 10-year yield “decreases by an additional 1.42 basis points.” Same column family: forward 10-year HMAI −1.94 (t = −2.71), TP10 −1.80 (−3.30), UST2 −0.56 (−0.78), TP2 −1.20 (−3.34). Panel B: a one-standard-deviation rise in ΔUMAI is associated with an extra −0.70 bp in the 10-year yield (t = −2.24) and −0.86 bp in TP10 (t = −3.27). Panel C: monetary MAI on day −3 has coefficient +0.23 (t = 0.77) on UST10[−1] once unemployment MAI is included. The July 2025 abstract’s “1.61 bp” and the December 2025 abstract’s “1.91 bp” are earlier-draft figures. They are not the June 2026 table.

Table 3, Panel B, high-MAI days versus all days: FOMC[−1] coefficient on the 10-year change is −1.48 (t = −2.93). The FF4 × high-MAI interaction is −0.40 (t = −2.73). Panel C, low MAI: −0.04 (t = −0.09) and interaction −0.03 (t = −0.16).

Other conditioners that are in the paper: VIX on day −3 does not explain the bond drift (Table 7, Panel A, −0.17, t = −0.40) and does explain the equity drift (+24.01 bp per standard deviation, t = 4.75, R² = 14.52%). Previous-month financial uncertainty and macro uncertainty (Jurado, Ludvigson, and Ng, 2015) do load on the bond drift (Table 7). MOVE, orthogonalized to VIX, falls on day −1 (Table 4, ΔMOVE⊥ coefficient −0.60, t = −2.29). A one-point decline in that residual lines up with a 0.33 bp decline in TP10 and 7% of its variation (Section 4.1; Figure 6 prints TP = −0.53 + 0.33 × MOVE, t = 3.35, R² = 7.0%). A blackout dummy and a Fed-speech dummy are not stated.

## A5. What a ZN, TN, ZB, UB desk would copy

The paper’s tradeable clock for the yield fact is close of day −2 to close of day −1, for scheduled meetings only. The futures path says the price rise is from about 19:00 ET on day −2 to about 12:00 ET on day −1, with a give-back from 12:00 to 17:00 ET. The paper never states a futures settlement clock, a 1-minute execution rule, or results for TN, ZB, or UB.

Expected size the paper does report, per scheduled meeting:

- 10-year zero yield: −0.79 bp, t = −2.39, N = 250, September 1994–December 2025. 5-year −0.63 (t = −1.91). 2-year −0.25 (t = −0.81).
- 10-year note futures, price basis points, not yield: +7.26 bp from 19:00 ET day −2 to 12:00 ET day −1 (t = 2.82), and −2.05 bp from 12:00 to 17:00 ET (t = −1.76), January 2004–June 2025.
- Day−1 raw return of the 10-year zero: about +10 price bp (Section 3.2).

A futures yield in basis points for ZN, TN, ZB, or UB is not stated. The 7.26 figure is a futures price return.

## B1. Threshold signal, grid, weights, calendar signal

Section 2.2. A simulated portfolio is 60% S&P 500 and 40% 10-year Treasury note. Main construction uses daily futures returns, 10 September 1997–17 March 2023. Footnote 2: “while we use futures for their liquidity… our results are largely unchanged when we use spot market returns.” The signal on day t is the equity-weight gap from target at the end of day t−1.

If equities rise 10% and bonds are unchanged, the weight goes from 60% to 66/106 ≈ 62%, and the rebalancing trade is 0.60 × 0.40 × 10% = 2.4% (footnote 12). Footnote 17: since the last rebalance, the equity-weight gap is approximately 0.24 times equity return minus bond return.

Threshold. Rebalance back to 60/40 when the weight is more than δ from target. Equation (1): next-day equity-minus-bond futures return on Threshold^δ. Figure 1 plots the t-statistic of that slope for δ from 0 to 4%. Predictability “fades for values of δ above 2.5%.” At δ = 0 the book rebalances every day. At δ = 1.1%, about monthly. At δ = 2.5%, about quarterly. Equation (2): the signal used in the rest of the paper is the average of the threshold signals for δ = 0%, 0.1%, …, 2.5%.

Calendar. The simulated book is put back to 60/40 on the last business day of the month. Equation (3) interacts that weight gap with a dummy for the last N days of the month. Figure 2: the interaction t-statistic “peaks in the last four days of the month.” From there on, “week4” is the dummy for the last five days. The authors read the last-day fade as funds spreading trades rather than trading only the final session.

Sign. A positive signal means equities are overweight, so rebalancers sell equities and buy bonds. The front-runner takes that same direction: short equities and long bonds when the signal is positive (Section 5).

## B2. Trading rule, futures, times, Sharpe

Section 5. Instruments are an S&P 500 futures contract and a 10-year Treasury note futures contract. Appendix A: Bloomberg ES1 and ES2, and TY1 and TY2 Comdty, front month, from the first E-mini S&P 500 print on 10 September 1997. TY is the 10-year note, the Bloomberg name for ZN. No other Treasury future is traded.

The return is next-day close to close:

R^Strategy_t = (R^SP500_t − R^10y_t) × w_t.

w_t is the average of a rescaled threshold signal and a modified calendar signal. The threshold piece is −(Threshold) / 1.5%, “to ensure that both rebalancing signals contribute approximately equal risk,” and the minus sign makes a positive gap a short-equity, long-bond position. The calendar piece is the sign of minus the calendar signal on the last week of the month, the sign of the signal from four days earlier on the first business day of the next month (“to capture potential reversal”), and zero on other days. No contract count, DV01, or notional is stated. The entry and exit clocks inside the day are not stated.

Table 7, Panel A, 10 September 1997–17 March 2023, annualized excess returns:

| Book | Mean | Vol | Sharpe | Skew |
|---|---|---|---|---|
| S&P 500 futures | 7.62% | 20.03% | 0.38 | −0.07 |
| 10-year note futures, long-only | 2.91% | 5.88% | 0.50 | 0.01 |
| Combined strategy | 9.92% | 9.20% | 1.08 | 5.14 |

Panel B alphas of the combined book are 9.39%, 9.42%, 9.30%, and 9.23% on CAPM, Carhart, Fama–French five-factor, and q-factor, each with a standard error near 1.75–1.79, so t above 4. Footnote 43: after the transaction-cost assumptions in Harvey et al. (2018), “the Sharpe ratio net of transaction costs remains close to 1.” Dropping September 2008–March 2009 and March 2020 leaves a Sharpe of 0.90.

A Sharpe, mean, and t-statistic for a bond-only version of the strategy are not stated. The bond market’s 0.50 Sharpe above is the long-only future, not the strategy’s bond leg. The bond leg of the predictive regression is significant. Table 3, 10-year note futures excess return: Threshold 0.0902 (SE 0.0244), Calendar × week4 0.0376 (SE 0.0126), both marked at 1%. Section 4.2: a one-standard-deviation decrease in Threshold (Calendar) lines up with a 4.4 bp (2.4 bp) decrease in next-day bond returns, and a 15.6 bp (17 bp) increase in equity returns. The introduction’s rounding of the opposite sign is a one-standard-deviation increase cutting equity returns by about 16 bp (17 bp) and raising bond returns by about 4 bp (2 bp). Table 1, equity minus bond: a one-standard-deviation decrease in Threshold (Calendar) raises the spread by about 20 bp (19.4 bp). Column (1) coefficients: Threshold −0.4127 (SE 0.1104), Calendar × week4 −0.3048 (SE 0.0804). The calendar main effect is 0.0580 (SE 0.0701) and is not significant. The text says both signals have “t-statistics around 4.”

## B3. Subsamples and intraday evidence

A pre/post-2008 split, a post-2015 split, and a by-decade split are not stated.

What is stated:

- Table 4, French equity total returns minus a Gürkaynak–Sack–Wright 10-year total return. 1961–1997: Threshold −0.0157 (SE 0.0576), Calendar × week4 −0.0284 (SE 0.0596), both insignificant. 1997–2023: Threshold −0.3685 (SE 0.1103), Calendar × week4 −0.2569 (SE 0.0670).
- Table 2, Panel B, third month of the quarter is the strongest: Threshold −0.7044 (SE 0.2128), Calendar × week4 −0.3587 (SE 0.1301). First month of the quarter: Threshold −0.2238 (SE 0.1956), not significant.
- The bond leg is significant on its own in Table 3, as quoted in B2.
- Strategy Sharpe 0.90 after removing the financial-crisis window and March 2020 (Section 5).

Intraday evidence is not stated. There is no hour split and no cash-close or futures-settlement split. Predictability is for the next trading day, and the price impact in Figure 3 is mostly gone by day 8 or 9 and “nearly revert[s] within 15 days.”

## B4. Real-time data and lookahead

To compute the signal the desk needs daily returns of the S&P 500 and of the 10-year note, a 60/40 weight path, the δ grid, and a month-end calendar. The paper’s own series are Bloomberg front-month E-mini S&P 500 and 10-year note futures. ES and ZN are the instruments, not stand-ins. TY1 Comdty is that 10-year note future. Appendix Table C.2 replaces futures with the S&P 500 total-return index minus the Bloomberg U.S. Aggregate Bond total-return index and says the results are “qualitatively and quantitatively the same.” Table 4 uses French equity total returns and a yield-curve total return. So a cash total-return pair is a checked alternative. The paper does not say the futures settlement time.

Lookahead in the construction, as the paper describes it:

- The signal value on day t uses only information through the previous close (Section 2.2). That step is causal.
- The 2.5% cap and the 0–2.5% average are chosen from the full-sample Figure 1. Footnote 14 says the authors repeated the δ plot on the first half of the sample and “found qualitatively similar results, with predictability becoming insignificant for values of δ greater than 2.5%.” The grid is still selected on the estimation sample.
- week4, the last five sessions, is chosen because the full-sample Figure 2 peaks in the last four days.
- The 60/40 target is imposed. Footnote 17 says 50/50 and 70/30 do not change the qualitative result. An 86/14 check is in Section 3.4.
- The generic front-month roll rule is stated (third Friday for ES; seventh business day before the end of the delivery month for the note). No further roll-lookahead discussion is given.

## C. Newer work, 2024–2026

Pan and Peng’s own 2 June 2026 draft is the only public update of Paper A that was readable in full. Extending the sample from December 2022 to December 2025 moves the 10-year day−1 mean from −0.81 bp (t = 2.42 in the 2 July 2025 draft) to −0.79 bp (t = −2.39). That is the authors’ sample extension, not an independent out-of-sample test. https://en.saif.sjtu.edu.cn/junpan/FOMC_new.pdf

Sebastian Hillenbrand, “The Fed and the Secular Decline in Interest Rates,” Review of Financial Studies 38(4), April 2025, 981–1013, https://doi.org/10.1093/rfs/hhae089, is the paper Pan and Peng decompose. Hillenbrand finds that a narrow window around Fed meetings captures the secular decline in Treasury yields, and he reads the announcement as forward guidance about the long-run short rate. His abstract says the model rules out risk premia as the explanation of that window. Pan and Peng’s Section 3.3 says about 3.09 of the 7.91 percentage points in that window, from June 1989 to 2025, accrue on day −1 and are term premium. Hillenbrand does not publish a day−1 versus day-0 split, so he neither confirms nor rejects the day−1 number. Hanno Lustig’s 30 July 2026 post restates Hillenbrand’s “between meetings, not much” figure and does not mention the day−1 split: https://x.com/HannoLustig/status/2082861808608743507

QuantReturns, 3 July 2025, https://quantreturns.com/strategy-review/front-running-the-rebalancers/, says its replication of Harvey, Mazzoleni, and Melone “tracks the paper’s performance closely,” and reports a scaled 3 January 2007–1 June 2025 backtest with Sharpe 1.42, CAGR 30.06%, volatility 19.98%, max drawdown −25%, and a beta near zero. That is the combined equity-bond front-run on their scaling, not a Treasury-only leg, and the numbers were not recomputed here. It is a 2025 confirmation of the combined trade through June 2025.

Finance Paper Mill, 9 September 2026, https://financepapermill.com/research/stockbond-portfolio-rebalancing, is the closest desk note on ES and ZN. The public paragraph says that after a 2020 burn-in, 1,256 observations through 17 April 2026, a futures implementation of the paper had a gross Sharpe of 0.38 before a turnover charge, with parameters rerun and not re-optimized. A 277-observation slice after the March 2025 issue date is behind the paywall. That public gross Sharpe is well below the paper’s 1.08. It is one house implementation, and the page says the ETF version looks better for reasons they do not attribute to the rebalancing mechanism.

Quantitativo, 14 July 2025, https://www.quantitativo.com/p/the-unintended-consequences-of-rebalancing, implements the same long-short futures rule and reports that adding it to an existing portfolio raised that portfolio’s Sharpe from 1.08 to 1.30. The 1.08 there is their starting book, not a reprint of Table 7.

X searches for the two papers did not return a post that measures either result. Month-end rebalancing is ordinary desk chatter. A 30 November 2026 futures note mentions “month-end institutional rebalancing” and the Fed blackout in the same weekly outlook, with no return test: https://x.com/pf02101963/status/2127406488855400951. A 23 November 2026 pre-market note states the Harvey sign rule as a reason for a bounce (“month-end rebalancing after a month of sharp equity losses and a bond rally means balanced funds have to buy stocks”) and does not measure it: https://x.com/_Sentinel_Alpha/status/2124863956699193720. Both are folklore relative to the papers (grade E as evidence).

## URLs opened

- https://en.saif.sjtu.edu.cn/junpan/FOMC_new.pdf (Paper A, draft 2 June 2026, the text quoted)
- https://www.cuhk.edu.hk/fin/event/CUHK-RAPS-RCFS-Conference2025/CUHK-RAPS-040.pdf (draft 2 July 2025)
- https://www.aeaweb.org/conference/2026/program/paper/nNSh7NKz (draft 26 December 2025)
- https://papers.ssrn.com/sol3/papers.cfm?abstract_id=4764451
- https://www.nber.org/system/files/working_papers/w33554/revisions/w33554.rev0.pdf (Paper B, March 2025, the text quoted)
- https://www.nber.org/papers/w33554
- https://papers.ssrn.com/sol3/papers.cfm?abstract_id=5172097
- https://papers.ssrn.com/sol3/papers.cfm?abstract_id=5122748
- https://doi.org/10.1093/rfs/hhae089
- https://www.hbs.edu/faculty/Pages/item.aspx?num=67591
- https://quantreturns.com/strategy-review/front-running-the-rebalancers/
- https://www.quantitativo.com/p/the-unintended-consequences-of-rebalancing
- https://financepapermill.com/research/stockbond-portfolio-rebalancing
- https://x.com/HannoLustig/status/2082861808608743507
- https://x.com/pf02101963/status/2127406488855400951
- https://x.com/_Sentinel_Alpha/status/2124863956699193720
