# Sources for the one-cost relative-value cards

Each entry is a source used in `cards.md`. The one-line note is what that source is used for there. A paper named in the cards and not opened has no coefficient taken from it.

## RV-A, the listed spread

- CME Group, "Treasury Curve Trading Surges in Q1 2020," 21 April 2020. https://www.cmegroup.com/education/articles-and-reports/treasury-curve-trading-surges-in-q1-2020.html — Buy-the-spread means buy the front leg. Nearly 50,000 spread combinations a day in Q1 2020, about 250,000 leg contracts, FYT the most active. Minimum tick equals the front leg. External name `FYT 03-02 M0`, quantity 3:2, price ratio 1.5000. GTC and GTD are not supported. The P&L identity is `0.25/32 × $31.25 × 600 = $4,687.50`. Orders are often matched inside the standard tick. No fraction is given.
- CME Group, "Liquidity in implied inter-commodity spread markets," 2023. https://www.cmegroup.com/articles/2023/liquidity-in-implied-inter-commodity-spread-markets.html — Instrument type IV. Its own book. Direct orders take precedence over implied orders at the same price. Implied bids do not trade against implied offers. Implied-out for a ratio other than 1:1 is calculated and not disseminated. The NON screenshot: implied width 1/32, equal to the sum of the two outright widths; a direct bid of 2 lots; an offer of 375 lots of which 330 are implied. ZF's minimum increment is a quarter of a 32nd; ZN and TN are a half of a 32nd. One picture, not a distribution.
- CME Group, implied-ICS worksheet linked from that article. https://www.cmegroup.com/articles/files/2023/implied-ics-liquidity-worksheet-and-example.xlsx — The workbook the article points at. The card uses the article's prose, not a re-typed cell from the workbook.
- CME Group, client wiki, "Implied Intercommodity Ratio Spreads." https://cmegroupclientsite.atlassian.net/wiki/spaces/EPICSANDBOX/pages/457092911 — The daily reset. Settlements at 14:00 CT, the ICS price reset to zero in the 16:00–16:45 CT maintenance window, and the next session quoted as the net change from that settlement. The pricing identity. The historical `TUT 16600 H8` example at price ratio 1.6600 and quantity 10:6, which is not the current ratio.
- CME Group, Treasury ICS overview. https://www.cmegroup.com/trading/interest-rates/files/treasury-ics-overview.pdf — The 2025 ADV table: 5y/10y 19,329 and 91,846; 2y/5y 12,953 and 60,185; 10y/ultra 10y 9,036 and 43,201; 10y/30y 6,567 and 19,699; ultra 10y/30y 3,422 and 17,112. Both columns extract as "2025 ADV". The FYT ratio footnote: 3:2 except June and September 2015, which were 5:3. TUT and BOB are not in the top five.
- CME Group, "Interest Rate Liquidity Review" file dated in the path as 2025. https://www.cmegroup.com/articles/files/2026/ir-liquidity-review-2025.pdf — A near-duplicate top-pair table headed "2026 ADV", with columns named contract legs and spreads (FIT/FYT 91,764 legs and 19,288 spreads; NOB 19,692 and 6,564). The year label disagrees with the overview. The historical chart's yearly totals were image-extracted with tildes and are not used. The same file's SOFR-versus-Fed-Funds ICS chart is a different product and is not used.
- CME Group, live ICS ratio file. https://www.cmegroup.com/trading/interest-rates/files/ics-ratios-2027-02.pdf — December 2026 and March 2027 quantity and price ratios. TUT 2:1 price 4.0000 then 7:4 price 3.5000. FYT 3:2 price 1.5000 on both. NOB 2:1 price 2.0000 on both. BOB 2:1 price 2.0000 then 5:4 price 1.2500. FIT is 2:1 in this file. The 2-year and 3-year price ratios are doubled for the USD 200,000 notional; TYT is not. Footer: all spreads based on USD 100k contract values. Highlight colors for new versus fixed ratios were not recoverable.
- CME Group, QuikStrike Treasury Analytics ICS guide. https://www.cmegroup.com/tools-information/quikstrike/quikstrike-treasury-analytics-user-guide-ics.html — Index Value is the level, not the net-change quote. Yield Spread is the back CTD implied yield minus the front. Hedge Ratio is back DV01 over front DV01. The guide's Index Value brackets are unbalanced; the card reads it as the difference of the two quantity-weighted prices.
- Databento, symbology. https://databento.com/docs/standards-and-conventions/symbology — Parent `[ROOT].FUT` is the definition `asset`. `ES.FUT` contains outrights and futures spreads. Continuous symbols such as `ZN.v.0` are outright ranks. No Treasury ICS raw symbol is printed on this page.
- `scripts/databento_download.py` — The parents the repo already requests: `TUT.FUT`, `TUF.FUT`, `FYT.FUT`, `NOB.FUT`, `NON.FUT`, `BOB.FUT`.
- `docs/DATA.md` — The audited archive did not contain CME ICS spreads. Held outrights and the `bbo-1s` window are the desk's, as stated in the brief.
- `docs/DATA_PLAN_STANDARD.md` — Wave A plans `ohlcv-1m` for the ICS roots from 2010-06-07 on the free tier. A plan is not a file on disk. This pass did not open `data/`.
- `research/signals/PROCESS.md` — Cost identities. `spread-v1` is one listed calendar-spread tick plus USD 2.50 per contract per leg. The card does not treat that number as an ICS curve round trip, and it does not open the private desk cost table. The 0.06 yield bp outright round trip is the brief's figure.

## RV-B, reversion

- Diebold and Li, "Forecasting the term structure of government bond yields," *Journal of Econometrics* 130 (2006) 337–364. https://doi.org/10.1016/j.jeconom.2005.03.005 — Journal page.
- Diebold and Li, author PDF. https://www.sas.upenn.edu/~fdiebold/papers/paper49/Diebold-Li.pdf — Monthly Fama-Bliss zeros, January 1985–December 2000. Table 1: curvature is twice the 2-year minus the 3-month and the 10-year. The last three columns are autocorrelations at 1, 12 and 30 months. The curvature triple is 0.896, 0.337, 0.015. The 6.3-month half-life is this card's calculation from ρ(1). It is not printed in the paper. The slope row's 30-month sign was messy in the extract and is not used.
- `research/signals/CRV-1/FINAL.md` — H1 rejected. Gross about +0.045 yield bp a trade. Development daily net about −0.07 (t about −2.5). Four studies. Worst on FOMC and 08:30 days. Round 2 passed nothing. The one-order remark names TUT. Holdout `[crv1]` unspent.
- `research/signals/CRV-1/codex/REPORT.md` — 3,403 development trades (1.589 a day) on 2,142 sessions. Gross +0.0448 development and +0.0504 validation. A one-minute delay cuts the development gross to +0.0284.
- `research/signals/registry.toml` — CRV-1 events line: about 1.5 trades a day, 2,142 development days and 1,001 validation days. CARRY-1: −0.033 yield bp a week in development (t −0.10), negative before costs.
- `research/signals/CARRY-1` via the registry summary — The weekly 2s10s carry book. Used only as a slow 2s10s result that was negative before costs. The FINAL was not re-opened for a second figure.
- `research/STRATEGY_2026-12-07.md` — WS4, the one-cost relative-value ask.
- `research/BOOK_2026-12-07.md` — The book row for listed TUT, FYT, NOB and BOB, status "to pre-register". Admission at \|r\| < 0.3 is the book's rule.
- `research/lit/gemini_app/rv_2026-12-03.md` — Gemini's own label that every per-rule edge is unverified. No figure from that note is used.

## RV-C, the single leg

- `research/signals/FLY-1/codex/REPORT.md` — Weekly ZT–ZF–ZN. Development +0.130 yield bp a week (NW t 0.81, 239 weeks). Validation −0.139 (t −0.61, 208 weeks). The paired increment over a static long belly is +0.017 (t 0.13) and −0.177 (t −0.39).
- Duarte, Longstaff and Yu, author manuscript. https://escholarship.org/uc/item/6zx6m7fp — After-cost Sharpes 0.52–0.76 for swap flies, 1988–2004, entries on 5–10 bp dislocations, hold to convergence or 12 months. The figures are those quoted in the FLY-1 Codex report. This pass did not re-extract the manuscript. Swaps, hedged, multi-month, sample ends before 2015.
- `research/signals/FLY-1/README.md` — The registered butterfly is the hedged ZT–ZF–ZN book. Used to confirm the study exists and is not a single-leg rule.

## RV-D, the one-minute residual

- Dobrev and Schaumburg, "High-Frequency Cross-Market Trading in U.S. Treasury Markets," Liberty Street Economics, 19 August 2015. https://libertystreeteconomics.newyorkfed.org/2015/08/high-frequency-cross-market-trading-in-us-treasury-markets/ — Cash versus futures co-trading at about ±5 milliseconds. The 5-year and 10-year cash notes peak at a zero offset, about 8 percent of activity on a normal October 2014 day and up to about 15 percent on 15 October 2014. Futures 5-year versus 10-year also peak at zero. Simultaneous cash curve trading was essentially absent in 2004–2006 and reached around 10 percent after 2013. No yield-bp residual.
- Brandt and Kavajecz, *Journal of Finance* 59(6), December 2004, 2623–2654. https://doi.org/10.1111/j.1540-6261.2004.00711.x — Named as the standard cash order-flow paper. The NBER PDF did not open on the retry, so the card uses no coefficient from it.
- Brandt and Kavajecz, NBER Working Paper 9529. https://www.nber.org/papers/w9529 — The working-paper page of the same article. Same limit: no coefficient extracted in this pass.

## RV-E, rolls and packages

- `research/signals/ROLL-2/FINAL.md` — Both arms rejected. H1 net +0.099 yield bp a contract-roll in development (NW t 1.39, 34 dates, sd 0.447), +0.074 in validation (t 0.84). Gross about 2.7 spread ticks. Legged stress −0.157 (t −2.28). The FND−6 to FND−3 steps and the instruction that a rule on that window needs its own registration. Cost `spread-v1`.
- `research/signals/registry.toml` — ROLL-2 and RREV-1 summaries. RREV-1 validation −0.257 yield bp a traded roll (t −3.15).
- `research/signals/L0/claude/REPORT_b6.md` — CSR-1 stopped at L0. ZN: 51 trades, 6.2 a year, gross +0.024, net −0.179, NW t −1.57, gross/round-trip 0.12×. Deferred prices more than five minutes stale on 65 percent of the legged trades.
- CME Group, Treasury invoice swaps. https://www.cmegroup.com/trading/interest-rates/treasury-invoice-swaps.html — One package of a Treasury future and a related forward-starting swap, on Globex or as an exchange-for-risk. Record 114,000 contracts, USD 16 billion notional, a day in 2019, up 27 percent. The page says the package is highly correlated with swap spreads. The specification PDF was not re-read, so no tick size is stated.
- CME Group, invoice contract specifications. https://www.cmegroup.com/trading/interest-rates/files/treasury-invoice-contract-specifications.pdf — Linked from the invoice page. Not re-read in this pass. No tick is taken from it.
- CME Group, ratio file, Eris and Eris-versus-Treasury block. https://www.cmegroup.com/trading/interest-rates/files/ics-ratios-2027-02.pdf — ETU, EWV, EBN and EYT rows. ETU quantity 2:1; EWV, EBN and EYT quantity 1:1 on the rows extracted. Listing dates are not in this file.
- CME Special Executive Report 8625. https://www.cmegroup.com/notices/ser/2020/07/SER-8625.pdf — Cited by the slow-sleeve cards as the 5 October 2020 Eris SOFR listing. This pass did not re-open the notice. An Eris window starts at the listing date in the definition file.
- CME Group, "Beyond the basis trade: spreading cash and futures using Treasury Link." https://www.cmegroup.com/articles/2026/beyond-the-basis-trade-spreading-cash-and-futures-using-treasury-link.html — Not read in full. No width, go-live status, or cost is taken from it. Cash is not held.

## X / Twitter, 2015–2026

The search was keyword search on TUT, FYT, NOB and "note over bond" with Treasury curve words. It did not return a measured width, a size at the touch, or a mean reversion in spread bp.

- ACLLC, 24 September 2026. https://x.com/acllc2/status/2103205390523736294 — "The most commonly followed or traded are the TUT, FYT and NOB." Hedge ratio described as back DV01 over front DV01, pointing at QuikStrike. Grade C as a description of which spreads a curve account watches. Not a measurement of width, size, or a return.
- ACLLC, 25 November 2026. https://x.com/acllc2/status/2125591767995359656 — "TUT spread flattens" after a data print, with ZN and the ultra bond on the day. Grade C as a description of one session. Not a sample and not a half-life.
- PolarityRadio, 7 September 2026. https://x.com/PolarityRadio/status/2097046934468894773 — Calls the 5s10s "FIGHT" and the 10s30s "NOB", and forecasts a multi-month flattening mixed with equity, currency and policy claims. Grade E. No effect size, no sample, no cost.

## Named and not used as numbers

- Litterman and Scheinkman, *Journal of Fixed Income* 1 (1991). Cited by Diebold and Li. The paper was not opened. No figure is taken from it.
- Brandt, Kavajecz and Underwood, *Journal of Futures Markets* 27 (2007). Not opened in this pass. The card does not use it.
- Hu, Pan and Wang, *Journal of Finance* 68 (2013). Not opened in this pass. The "not found" on single-leg versus three-leg does not rest on this paper.
- Menkveld, Sarkar and van der Wel, *Journal of Financial and Quantitative Analysis* 47 (2012). Not opened in this pass. No 15-minute figure is used.
- A 2024 SOFR-futures elastic-string note (arXiv 2403.18126) and a Chinese index-futures lead-lag note (arXiv 2501.03171). Not opened. The wrong market, or the wrong contracts, for a Treasury futures residual. Neither is used.
- Gemini Deep Research #17, as above. Unverified edges are not evidence.
