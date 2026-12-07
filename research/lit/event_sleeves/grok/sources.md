# Sources for the event-sleeve cards

Each entry is a source used in `cards.md`. The one-line note is what that source is used for there. Effect sizes are the ones already stated in the cards. A paper named only inside another paper, and not opened, is marked "not opened" and has no URL.

## Auction path (AUC-3, PRE-2)

- Fleming, Liu and Nguyen, Federal Reserve Bank of New York Staff Report 1188, March 2026, revised October 2026. https://doi.org/10.59576/sr.1188 and https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr1188.pdf — BrokerTec/GovPX 1991–July 2024: yields rise 0.36–0.63 bp in the 180 minutes before the close and fall 0.32–0.75 bp in the 180 minutes after the result (about zero for the 30-year); the post window starts the minute after the result; post-2015 pressure is less than half; they also cite a 0.5–1.5 bp post-FOMC decline over three hours.
- Somogyi, Wallen and Xu, "What Treasury Auctions Reveal About Investor Demand," SSRN 5025427, 18 November 2024, revised 15 April 2026. https://papers.ssrn.com/sol3/papers.cfm?abstract_id=5025427 — Demand slope about 2 yield bp per 1 percent of supply before 2010 and about 10 since; secondary-market long-term yields fell 1.6–1.8 bp at auctions before 2010 and, on the abstract, no longer fall after 2010.
- Somogyi, Wallen and Xu, FRBSF slides, "Treasury Auctions and Long-Term Bond Yields." https://www.frbsf.org/wp-content/uploads/Somogyi-Slides.pdf — A 3-day window around long-term auctions in which US yields fall 1.04 bp (t about 2.5), much of it on the second day; not confirmed to be the same paper as the SSRN draft.
- Lou, Yan and Zhang, "Anticipated and Repeated Shocks in Liquid Markets," *Review of Financial Studies* 26(8), 2013, 1891–1912. https://doi.org/10.1093/rfs/hht034 — Cash notes, 1980–2008: 5-day pre-minus-post price returns of −8.89, −22.54 and −23.84 price bp for the 2-year, 5-year and 10-year. Multi-day, not the prior session and not futures.
- Traders MBA, "Treasury Auction Tail, When-Issued Yield, Demand," 14 November 2026. https://traders.mba/education/treasury-auction-tail-when-issued-yield-demand/ — Grade E: neither a tail nor a stop-through "proves whether the next day's Treasury market will rally, sell off or reverse."
- James Lavish, 8 August 2024. https://x.com/jameslavish/status/1821605943752454290 — A 3.1 bp 30-year tail as it printed. Grade C for the print, not the afternoon path. The status URL is the identifier.
- James Lavish, 21 February 2024. https://x.com/jameslavish/status/1760414787274731622 — A 3.3 bp 20-year tail, "largest on record." Same grade: the print, not the next hour.
- Neil Sethi, 23 November 2026. https://x.com/neilsethinew/status/2125167555480330467 — A 0.3 bp 2-year stop-through, with no forecast of the next hour. The status URL is the identifier.
- Wang and Zhao, SSRN 4764295, draft of 16 July 2025 as read in this repo. https://papers.ssrn.com/sol3/papers.cfm?abstract_id=4764295 and `research/lit/ref1_wang_zhao_2025.md` — Pre-TRA day (usually the Friday before borrowing-estimates Monday): 10-year CRSP return 12.62 price bp (N = 129), yield-space about −1.54 bp. This is REF-1, not the day before the auction.

## 08:30 releases and post-jump features (REL-1, INTRA-2)

- Fleming and Remolona, "Price Formation and Liquidity in the U.S. Treasury Market: The Response to Public Information," *Journal of Finance* 54(5), 1999, 1901–1915. https://doi.org/10.1111/0022-1082.00172 — The announcement price change is nearly instantaneous and happens with lower volume; the next stage is high volume, volatility and wider spreads (disagreement), not a continuation premium.
- Fleming and Remolona, New York Fed Staff Report 76, May 1999. https://www.newyorkfed.org/research/staff_reports/sr76.html — Surprise responses are hump-shaped in maturity, so the 2-year, 5-year and 10-year do not move as one size.
- Balduzzi, Elton and Green, "Economic News and Bond Prices," *Journal of Financial and Quantitative Analysis* 36(4), 2001, 523–543. https://doi.org/10.2307/2676223 — Seventeen releases move at least one of the bill, 2-year, 10-year and 30-year; "the adjustment to news generally occurs within one minute." 1990s interdealer cash, not a post-minute drift regression.
- Lin, Lo and Qiao, "Macroeconomic news announcements and market efficiency," *Journal of Banking and Finance* 133, 2021, 106252. https://doi.org/10.1016/j.jbankfin.2021.106252 — The cash Treasury market is less efficient in the five minutes before scheduled news. No post-release continuation premium is reported.
- Lin and Qiao, *Economics Letters* 260, 2026. https://doi.org/10.1016/j.econlet.2026.112808 — Workup volume jumps after scheduled news, the news impact weakens after five minutes, and "the U.S. Treasury market incorporates new information very quickly."
- Kurov, Sancetta, Strasser and Wolfe, *Journal of Financial and Quantitative Analysis* 54(1), 2019, 449–479. https://doi.org/10.1017/S0022109018000625 — For 9 of 20 market-moving releases, Treasury and equity futures drift the correct way from about 30 minutes before the release, about 40 percent of the total adjustment. That predicts the jump, not the residual after it.

## FOMC press conference (FOMC-2)

- Gómez-Cram and Grotteria, "Real-time price discovery via verbal communication," *Journal of Financial Economics* 143(3), 2022, 993–1025. https://doi.org/10.1016/j.jfineco.2021.12.004 — Statement-window returns predict press-conference-window returns (correlation 58 percent in medium-term Eurodollar futures, 44 percent in the S&P 500), from minutes when the Chair discusses statement changes. No ZN yield-bp mean after costs.
- Slide deck from the same project. https://www.cemla.org/actividades/2020-final/2020-10-xxv-meeting-cbrn/Session%205/1.%20SLIDES%20Real-time%20Price%20DIscovery.pdf — Press-conference mean price changes near zero in several Eurodollar buckets while statement means are not.
- Acosta, Ajello, Bauer, Loria and Miranda-Agrippino, "Financial Market Effects of FOMC Communication," FRBSF Working Paper 2025-30, 27 August 2026. https://doi.org/10.24148/wp2025-30 and https://www.frbsf.org/wp-content/uploads/wp2025-30.pdf — Through December 2024, 265 meetings and 81 press conferences; statement and press-conference surprises correlate positively before March 2022 and negatively after; since March 2022 statement-surprise volatility is 3.5 bp and press-conference volatility exceeds 4 bp in a normalized one-year-rate factor, not a ZN yield standard deviation. Their window is 70 minutes and ends after 15:00.
- Brooks, Katz and Lustig, "Post-FOMC Announcement Drift in U.S. Bond Markets," NBER Working Paper 25127, 2018. https://www.nber.org/papers/w25127 — Same-day 10-year response to a 10 bp funds surprise is 1.7 yield bp; the 50-day response is 14 yield bp. Days, not 14:30–15:00.
- Indriawan, Jiao and Tse (2021). Not opened. Named only because Fleming, Liu and Nguyen point at it, with Brooks, Katz and Lustig, for the 0.5–1.5 bp three-hour post-FOMC decline. No URL is attached here.
- Eclipse, 7 December 2026. https://x.com/PetalSilkpyz/status/2129765460665143783 — Grade E, gold, not Treasuries: the first spike is often a fakeout and the press conference sets the direction.

## Settlement window (SET-1)

- CME, "FAQ: Trading at Settlement (TAS) for U.S. Treasury Futures." https://www.cmegroup.com/articles/faqs/faq-trading-at-settlement-tas-for-us-treasury-futures.html — TAS trades at a spread to the 15:00 New York settlement, described as useful for replicating an index, on ZT, ZF, ZN, TN, ZB, UB, front month and calendar spreads. Buyers and sellers both want the VWAP.
- Brian Gierke (CME), 5 October 2021. https://x.com/BrianGierke/status/1445368365275566082 — TAS in Treasury futures from 15 November 2021. A launch date, not a price impact.
- CME client-systems wiki, "Treasuries." https://cmegroupclientsite.atlassian.net/wiki/spaces/EPICSANDBOX/pages/457219006/Treasuries — Lead-month daily settlement is the VWAP of Globex trades from 13:59:30 to 14:00:00 Chicago, which is 14:59:30–15:00:00 New York.
- Dyer, Fleming and Shachar, "Treasury Trading at the Close," Liberty Street Economics, 22 September 2026. https://libertystreeteconomics.newyorkfed.org/2026/09/treasury-trading-at-the-close/ — Cash volume moved from about 15:00 to about 16:00 after an index provider moved its strike in January 2021; month-end 2025 volume clusters in 15:45–16:15 and especially 15:55–16:00. Volume, not a signed futures return. Futures settlement did not move.

## Fed operations (OPS-2)

- D'Amico and King, "Flow and stock effects of large-scale treasury purchases," *Journal of Financial Economics* 108, 2013. https://doi.org/10.1016/j.jfineco.2012.11.007 — March–October 2009: stock effect about 30 yield bp; same-day flow effect about 3.5 yield bp in the purchased sector, except at very long maturities. The whole day, in cash, not the close-to-result minutes.
- D'Amico, Gillet, Schulhofer-Wohl and Seida, New York Fed Staff Report 1183, February 2026. https://doi.org/10.59576/sr.1183 — Intended size and composition are fully known before each operation. A typical $7bn operation reduces sector yields by about one basis point, about three times that at longer maturities; flow effects are larger in the 2020 market-functioning phase than in later QE and then shrink.
- Federal Reserve Bank of New York, Treasury securities purchase schedule, 12 December 2025–14 January 2026. https://www.newyorkfed.org/medialibrary/media/markets/treasury-securities-schedule-past/HTPC_1212_0114_2026.pdf — The opened recent schedule is bill purchases, offers 9:00–9:20 a.m. Eastern, not coupon-sector operations that map onto ZN.
- Federal Reserve Bank of New York, reserve-management reinvestment purchases FAQ. https://www.newyorkfed.org/markets/reserve-management-reinvestment-purchases-faq — Participating dealers receive their own fills immediately after the auction close; public totals are posted on the site.
- Fleming, Nguyen and coauthors, "The Fed's Treasury Purchase Prices During the Pandemic," Liberty Street Economics, 8 July 2025. https://libertystreeteconomics.newyorkfed.org/2025/07/the-feds-treasury-purchase-prices-during-the-pandemic/ — 2020 market-functioning buys more than 4.5/32 below the offer, nearly 20/32 in the 20–30 year sector. Execution versus the offer, not secondary-market drift after the result.

## Quarter-end and month-end (QE-1)

- Hartley and Schwarz, "Predictable End-of-Month Treasury Returns," 22 November 2019. https://www.kristaschwarz.com/EOM.pdf — Coupon Treasuries, 1990–2018: excess returns positive in the last few days of the month, not on other days; annualized Sharpe around 1 for a long of those days. Every month-end, not the last hour, and not quarter-ends alone. Table 8 is their futures check; its cells were not re-read line by line.
- Etula, Rinne, Suominen and Vaittinen, "Dash for Cash," *Review of Financial Studies* 33(1), 2020, 75–111. https://doi.org/10.1093/rfs/hhz054 — Month-end cash needs raise funding rates and are associated with higher bond yields into the days before month-end; Treasury selling can run until about T−2. Opposite sign and a different clock from a 14:00–15:00 duration bid.
- Fleming and coauthors, "End-of-Month Liquidity in the Treasury Market," Liberty Street Economics, 24 September 2024. https://libertystreeteconomics.newyorkfed.org/2024/09/end-of-month-liquidity-in-the-treasury-market/ — Since 2020, benchmark-note volume is on the order of 46 percent higher on the last trading day and price impact is smaller. They cite Hartley and Schwarz and Etula, Rinne, Suominen and Vaittinen for the return fact.

## Auction calendar actually read

- `.claude/skills/ust-market-microstructure/references/cash-market.md`, section "Auctions." The cards' count (84 nominal coupon auctions a year once the 20-year exists in May 2020, 72 before, about 12 TIPS, coupon competitive close usually 13:00, refunding months February/May/August/November) is this note's financing pattern, which attributes it to TreasuryDirect's "General Auction Timing," "When Auctions Happen," and "How Auctions Work." Those HTML pages were not re-opened in this writing pass, so no TreasuryDirect URL is attached. Bills at 11:30 and the 2-year FRN clock are in the same note and are out of the futures map used in the cards.

## Desk records the cards use for what already failed

These have no public URL. They are the workspace files behind the rejected-cousin paragraphs. They are not new evidence for the sleeves.

- `research/STRATEGY_2026-12-07.md` — The plan: event sleeves, the 0.18 yield bp bar, and the clocks the cards compare against the task wording.
- `research/CONCLUSIONS.md` — Scoreboard of rejected and still-open studies. Alive names used in the cards: FOMC-1 H1, EOM-1, OPS-1.
- `research/signals/AUC-1/FINAL.md` — Unconditional inverted-V on 13:00 auctions: development gross +0.441 yield bp (t 3.02, 386 auctions), post leg +0.272, validation net −0.094. AUC-3 is this afternoon with a sign and a dealer filter.
- `research/signals/AUC-1/FINAL.md` (section "AUC-1b") and `research/signals/AUC-1/AUC-1b.md` — The improved long-end design was pre-registered in `AUC-1b.md` and rejected on its one holdout after July 2024. The rejection result is in `FINAL.md`; `AUC-1b.md` is the rule that was frozen before that run.
- `research/signals/AUC-2/FINAL.md` — Five-session concession into the long end, a 2010–2014 episode being closed. Neighbor of PRE-2, not the same rule.
- `research/signals/GK-112/FINAL.md` — Fade and ride of the first minute after 08:30. The ride (GK-112C) is a 2010–2015 episode. REL-1 is that ride with a curve-agreement filter.
- `research/signals/FOMC-1/FINAL.md` — H2 followed or faded the statement at the press conference with a trailing eight-meeting correlation: development +4.43 a trade (t 1.16, 26 trades), validation lost 2.42; ZN correlation +0.49 then −0.62 after March 2022. Closed. FOMC-2 is the same hour without the rolling switch.
- `research/signals/REF-1/FINAL.md` — Long ZB the day before the quarterly borrowing-estimates release: +2.18 yield bp in 2010–2018, gone after 2018. Not the day before the auction.
- `research/signals/INV-1/FINAL.md` — Multi-day return around coupon issue settlement, rejected. Not the daily futures VWAP.
- `research/signals/SEAS-1/FINAL.md` — Close momentum, rejected. A "follow 14:30–14:45 into 14:59" rule would be this again.
- `research/signals/SEAS-2/FINAL.md` — Time-of-day drift, rejected.
- `research/signals/ANN-1/FINAL.md` — Announcement premium for holding through the release, rejected. REL-1 is the half hour after the print.
- `research/signals/XA-1/FINAL.md` — Equity-lead gross edge was ZN's own reversal. A cross-asset feature in INTRA-2 has to beat the ZN lag.
- `research/signals/VOL-1/FINAL.md` — Option-skew positioning, rejected. Left out of the first INTRA-2 feature list.
- `research/CONCLUSIONS.md` (OPS-1 row) and `research/signals/OPS-1/review_r1.md` — Purchased sector versus the unpurchased neighbor: +0.185 yield bp a pair in development (t 3.6) and +0.115 in validation (t 1.7), almost all UB versus ZB, and no long-end coupon purchases since 2022. There is no `FINAL.md` yet. Round 2 and the buyback holdout are still open, so OPS-2 must not use those days.
- `research/signals/EOM-1/FINAL.md` — Long ZN over the last three trading days of the month: pooled 196 months, +14.0 price bp, t 4.0. QE-1 is a last-hour, four-date slice of this.

## Not found, so not listed as evidence

Stated in the cards' Gaps section and repeated here so a missing URL is not mistaken for an omitted source: no opened paper gives the next 30 minutes of Treasury futures signed by the auction tail or by 2s/5s/10s agreement; no TAS imbalance series; no quoted 30-minute ZN yield standard deviation inside 14:30–15:00 on press-conference days; no desk post measuring the afternoon residual, the settlement imbalance, or the quarter-end last hour. X searches in this pass returned the auction-print posts and the gold press-conference post above. Non-English rates-desk posts on these eight rules were not in the results. A bill quarter-end yield number was not re-verified and is not used.
