# Forums and newsletters scout: Treasury futures, cash and STIR practitioner methods (2026-12-08)

Scout: Claude (Opus), one pass, public pages only. No logins, no paywalled posts, no consent clicks,
no bulk scraping. No returns were computed. Every claim below is the source's claim and is
unverified unless it says otherwise. The novelty check covers `research/trials.csv`,
`research/signals/registry.toml`, `research/signals/L0/batch_*.md`,
`research/ideas/gap_scan_2026-12-08/*.md` and `research/ideas/catalog.csv` (932 catalogued ideas).
"Snippet" means the claim was read in a search-engine result for that URL; the page itself did not
load (blocked, timed out or 404). Treat snippet claims as weaker.

## 0. What the channels gave (read this first)

| Channel | Access from this machine | Yield |
|---|---|---|
| Reddit (r/FuturesTrading, r/bonds, r/quant, r/algotrading, r/Daytrading, r/fixedincome) | **Blocked.** `old.reddit.com` and `reddit.com` both refuse the fetcher, and the search tool refuses `reddit.com` as a domain. No Reddit content was read. | none |
| futures.io / NexusFi | Thread pages return HTTP 403; search snippets only | thin: session clocks, scalping tick sizes, one "wait for the 10:00 move" claim |
| Elite Trader | Public threads load | thin: NOB 3:1 ratio, ATR screen, 2 a.m. CT London volume, "basis trading inflates ZN volume" |
| Traders Laboratory, Trade2Win | TLS error / 403; snippets only | anecdotes (pre-equity-open bond trades, 1-2 tick scalps) |
| CME Group (education, OpenMarkets, rates recaps) | Pages time out; snippets only | data tools (Pace of the Roll, CVOL, LOIH counts), Treasury Link |
| Substack and blogs | Mostly loads; many posts paywalled | best yield: SentimenTrader (Kaeppel), Beyond Passive, Quantified Strategies, morvs.ai on the DTS, CTA trigger-level writers |
| News wraps (MNI, Reuters, Newsquawk) | Partly loads; many MNI links 404 | flow anecdotes: rate locks, Asia dip-buying, pension flatteners, JGB auction |

Bottom line: the communities hold very little mechanical, Treasury-specific method. Most "methods" are
already in the repo's tested set or the catalogue. Four things are new against the repo: a payroll
nowcast from DTS withheld taxes, a free EDGAR proxy for investment-grade supply (rate-lock flow),
the CFTC Bank Participation Report, and bond-sentiment surveys. A mid-month trading-day window and an
election-cycle filter are partly new variants.

## 1. Candidate methods, ranked by prior and novelty

### M1. DTSPAY-1: withheld-tax deposits as a payroll nowcast, traded into the payrolls release (NEW)

- **Source.** "Treasury DTS" technical note, AI Analytics / MORVS, 2026-05-24,
  https://morvs.ai/writing/treasury-dts/ (formerly ai-analytics.org/writing/treasury-dts/). It calls
  withheld individual income and FICA deposits in DTS Table II "one of the best real-time indicators
  of payroll growth". It also says bond traders and hedge funds read the DTS. It gives no adjustment
  method and no trading rule.
- **What practitioners do (as claimed).** They track daily withheld-tax deposits for a labour-market
  read before the BLS survey.
- **Candidate rule (ours, not the source's).** Compute W = the sum of withheld-tax deposits over the
  last 20 business days before the last DTS published before payrolls (DTS for day d is out at about
  16:00 ET on d+1), as a year-over-year growth rate. Adjust for the number of business days and for
  paydays (1st, 15th, Fridays) by comparing like-for-like windows from one year earlier. Signal S =
  W growth minus its trailing 12-month mean (or minus the previous month's growth). On the session
  before payrolls, at 15:00 ET: long ZN (or ZF) if S is in its bottom tercile (weak payrolls
  expected), short if top tercile. Exit at 08:35 on the release day (H1), or at 15:00 on the release
  day (H2). The contract is 3k DV01. As a cleaner first test, run the information test before any
  trade: does S predict the sign of the payroll surprise, measured as the actual minus the
  pre-release ZN move?
- **Claims.** Qualitative only. No hit rate is published.
- **Data.** The DTS is held (`data/macro/dts_deposits_withdrawals.csv`), but the line
  "Taxes - Withheld Individual/FICA" starts only on **2023-02-14**. For 2005-2023 the withheld series
  is in DTS Table IV, "Federal Tax Deposits" (Fiscal Data API, free). It is not yet pulled. PAYEMS is
  held. ZN 1-minute bars are held.
- **Closest test.** None. ATT-1 (pre-release attention), NFPREV-1 (payroll reversal) and GK-112 use
  price and volume, not a fundamental nowcast. The catalogue has CX-051, "Payroll surprise using a
  second measurement", but no DTS withholding. NOWCPI-1/2/3 are the inflation-nowcast analogue.
- **Novelty vs repo: new.** Caveat: about 12 payrolls a year. Payroll-tax deposits lag pay periods,
  and tax-law changes (2018 withholding tables, 2020 deferrals) break year-over-year comparisons.
  Expect low power, so treat it as a sleeve input, not a standalone.

### M2. ISSLOCK-1: investment-grade supply days, rate-lock selling before pricing and its unwind (NEW data proxy)

- **Sources.**
  - Reuters (Tracy, Barbuscia), "Post-Labor Day corporate debt spree revives U.S. Treasury selloff",
    2023-09-05, https://ca.finance.yahoo.com/news/post-labor-day-corporate-debt-193515861.html. On a
    heavy IG day, investors "sell Treasuries and existing credit to make room for new issuance"
    (TD strategist). The 10y and 30y rose about 9 bp. September is the second-busiest issuance month.
  - Reuters analysis via AOL, "Corporate hedging to save debt costs may have worsened 10yr sell-off"
    (snippet), https://www.aol.com/news/analysis-corporate-hedging-save-debt-111243784.html.
    Companies "short sell Treasuries in advance of their bond offerings" and hedge "close to half"
    of the planned size.
  - MNI daily rates wrap (snippet; the probable URL
    https://marketnews.com/high-grade-issuance-surge-tsy-auctions-weighed-on-rates now returns 404).
    The breadth of corporate issuance "spurred speculative selling to get ahead of rate lock hedging",
    and a "midday rebound ... stalled as rate locks came back on".
  - Risk.net, "Swap spread swings push US corporates to rethink locks" (snippet),
    https://www.risk.net/markets/7964315/swap-spread-swings-push-us-corporates-to-rethink-locks.
    Issuers choose between Treasury locks and swap locks. The choice moves the flow between
    Treasuries and swaps.
  - Dallas Fed, 2026-02-10 (snippet), https://www.dallasfed.org/research/economics/2026/0210-searls-aifinancing:
    AI-related IG issuance could add up to USD 360bn of 10-year equivalents of duration supply in
    2026.
- **Candidate rule.** The supply proxy is free: the count and par of SEC EDGAR 424B2 and FWP filings
  by IG shelf issuers each day (EDGAR daily and full index, https://www.sec.gov/Archives/edgar/full-index/,
  from 1993; filings carry acceptance timestamps). A causal version uses filings accepted before
  10:30 ET (preliminary supplements and launch term sheets). Day D is "heavy" if that count is in the
  top quintile of its trailing 250 days.
  - H1 (pre-pricing lock): short ZN and ZF, DV01-weighted toward the 10y, from 10:30 to 12:30 ET.
  - H2 (unwind after pricing): long the same from 14:00 to 15:00.
  - A secondary is the next-day version: D-1 heavy, so short ZN from 08:20 to 12:00 on D.
- **Claims.** Rate-lock selling cheapens Treasuries before pricing, and the hedge comes off after
  pricing. The sources give no size per event.
- **Data.** Not held. EDGAR is free (scrape politely with a declared user agent). Paid
  alternatives: IFR, Informa IGM, Bloomberg. SIFMA monthly is too coarse. ZN and ZF bars are held.
- **Closest test.** None. The catalogue lists "Investment-grade corporate issuance by day"
  (gap_scan_2026-12-07/GAP_SCAN.md, "ISS-1") as a **paid-data** blocker. WKD-1/2 (weekday) and
  AUC-1/2 (Treasury supply) are different counterparties.
- **Novelty vs repo: new (free proxy for a known-but-blocked idea).** Main risks: EDGAR acceptance
  time is not pricing time, and many FWPs are structured notes, not IG benchmark deals. Filter by
  issuer SIC code and by exclusion lists of structured-note shelves.

### M3. Mid-month trading-day window and election-cycle months (JK Seasonal Bond Calendar) (VARIANT plus a partly new filter)

- **Source.** Jay Kaeppel, "Introducing the JK Seasonal Bond Calendar", SentimenTrader blog,
  2026-01-02, https://sentimentrader.com/blog/introducing-the-jk-seasonal-bond-calendar.
  - Trading-day-of-month (TDM) favourable days: the **10th, 11th and 12th trading days** plus the
    **last 5 trading days** of every month.
  - Election-cycle months (ECM): 22 favourable months of the 48-month US presidential cycle (the
    table is an image and the months are not in the text).
  - Model = ECM + TDM, scored 0/1/2: long at +2, short at +1, flat at 0. 30-year bond futures,
    1977-08 to 2025-12, before costs.
  - Claims: TDM long/short +USD 416,974 per contract. Favourable days +225,205; other days -191,768.
- **Related.** Kaeppel, "It's time to keep an eye on T-bonds", 2023-05-04,
  https://sentimentrader.com/blog/its-time-to-keep-an-eye-on-t-bonds, uses trading-day-of-year
  windows (long TDY 91-169 and 217-10; short TDY 10-91 and 169-217) from 1978.
- **Candidate rule.** ZN (or ZB), at the 15:00 settlement mark: long from the close of TDM 9 to the
  close of TDM 12, every month. Read separately from the "last 5 days" leg, which EOM-1 already
  covers.
- **Data.** Held (futures bars and settlements 2010-2024).
- **Closest tests.**
  - COUPON15-1 tested +ZN for 3 sessions before the 15th, but **only in refunding months** (Feb,
    May, Aug, Nov).
  - EOM-1 and EOMREV-1 tested the last days of the month.
  - SEAS-3 tested an annual cycle (long Sep-Nov, short Mar-May).
  - No test of TDM 10-12 in every month, and no election-cycle test (the catalogue has no
    election-cycle seasonal).
- **Novelty vs repo.** TDM 10-12 is a variant of COUPON15-1 extended to all 12 months. ECM is new
  but has a very weak prior: there are 48-month cycles, but only about 3.5 cycles fall in our
  2010-2024 window, so it cannot be tested. Drop ECM.

### M4. BPR-1: banks' positions in Treasury futures from the CFTC Bank Participation Report (NEW data)

- **Source.** CFTC Bank Participation Reports, explanatory notes,
  https://www.cftc.gov/MarketReports/BankParticipationReports/ExplanatoryNotes/index.htm, and monthly
  pages such as https://www.cftc.gov/MarketReports/BankParticipation/deajun26f (snippet).
  - The reports are monthly and give aggregate gross long and gross short futures positions of US
    banks and non-US banks, by market, including the CBT bond, 10y, 5y and 2y rows.
  - The as-of date is the first Tuesday of the month, published on the first Friday after 15:30 ET.
  - The site keeps only the last 25 months. The data.gov catalogue entry is
    https://catalog.data.gov/dataset/bank-participation-report.
- **Practitioner use.** None found. CME's rates recaps use a related count, large open interest
  holders (LOIH, from the COT): https://www.cmegroup.com/news/2026/2026-03-rates-recap.html (snippet).
- **Candidate rule.** Use the bank net position in TY/FV/TU/US as a DV01-weighted share of open
  interest, as a monthly z-score over 36 reports. Bank dealers are the other side of the basis and
  rate-lock flows. When bank net short duration is at an extreme (bottom decile), go long ZN for 20
  sessions from the first 15:00 mark after publication. A curve version uses bank TU versus US net.
- **Data.** Not held. History before the last 25 months needs the Wayback Machine or data.gov
  copies, which is a coverage risk.
- **Closest test.** TFF-1, TFFAM-1 and CTACRD-1 (CFTC TFF categories), and FRINV-1 (NY Fed
  primary-dealer inventory, rejected). Banks sit inside TFF "dealer/intermediary" but are split out
  differently.
- **Novelty vs repo: new data, but probably redundant with TFF dealer positions.** Low priority.
  First check the correlation with the TFF dealer net position. If it is above 0.9, drop it.

### M5. Asia-session dip-buying after a New York sell-off (VARIANT)

- **Sources.** MNI Asia wraps:
  - "Asia happy to buy the dip in Tsys again" (snippet), https://marketnews.com/asia-happy-to-buy-the-dip-in-tsys-again.
  - "Asia buys Tsys post-FOMC" (snippet), https://marketnews.com/asia-buys-tsys-post-fomc.
  - Desk colour citing "real money" demand in the 10y zone during Asia hours, in "Tsys futures edge
    higher through Asia session, volumes light" (snippet),
    https://marketnews.com/tsys-futures-edge-higher-through-asia-session-volumes-light.
  - Counter-evidence: Risk.net, "Asia's bond investors hesitant to buy US dip, say dealers" (snippet),
    https://www.risk.net/node/7961406.
  - Elite Trader: the Asian session is thin, with "the occasional big player every couple of hours"
    (thread "Does anyone trade the ZN?", 2018, https://www.elitetrader.com/et/threads/does-anyone-trade-the-zn.322938/).
- **Candidate rule.** Let R = the ZN return from 08:20 to 15:00 ET, scaled by its 60-session sd. If
  R ≤ -2 (a large NY sell-off), go long ZN from the 18:00 reopen to 02:00 ET (Asia only, ending at
  the London open). The mirror case (fade a big NY rally) is the secondary. Exclude FOMC days and
  month-end.
- **Claims.** Anecdotal. Regional accounts buy dips in the Tokyo session.
- **Data.** Held.
- **Closest tests.**
  - ONI-1 (overnight reversal of end-of-day order imbalance).
  - SEAS-2 (hour-of-day book, including an overnight reversal leg) and SEAS-2c (UB 18:00-00:00
    long, failed holdout).
  - GAP-1 (closure gaps).
  - Catalogue GK-002 ("flight-to-quality then multi-day give-back") and GM-018 (close-to-open gap
    reversal).
- **Novelty vs repo: variant of ONI-1/SEAS-2.** The new parts are the conditioning on the size of
  the NY-session move and the Asia-only exit at 02:00. Low prior given the SEAS-2c failure.

### M6. Pace of the roll as a conditioner of the calendar spread (already catalogued)

- **Source.** CME Group, "Pace of the Roll" tool user guide (snippet),
  https://www.cmegroup.com/trading/paceoftheroll/user-guide.html. It shows the daily percentage
  rolled against the average and range of the last 20 rolls. Also MNI roll-pace notes, e.g.
  https://marketnews.com/roll-pace-for-treasuries-and-gilt (snippet). Elite Trader roll threads
  (2003-2006) give only roll-date conventions.
- **Rule.** Compute roll percentage = deferred OI / (front OI + deferred OI) from held daily OI.
  Fade the calendar spread when the roll runs ahead of (or behind) the 20-roll band.
- **Closest tests.** ROLL-2, RREV-1, CSR-1, ROLLFV-1 and SQZ-1 are tested. Catalogue CL-030 and
  CX-128 are the same idea.
- **Novelty vs repo: already catalogued (CL-030); a close variant of ROLL-2/RREV-1.** Skip unless the
  roll lane reopens.

### M7. Long-end pension flatteners into year-end and quarter-end (VARIANT)

- **Sources.**
  - National Bank of Canada market view, 2025-11-26 (snippet),
    https://www.nbc.ca/content/dam/bnc/taux-analyses/analyse-eco/mkt-view/market_view_251126.pdf:
    December cash flows and a pre-December flattening thesis (on the Canada curve).
  - MNI, "US Tsys: flatteners back in force, early pension rebalancing" (snippet; page 404),
    https://marketnews.com/us-tsys-flatteners-back-in-force-early-pension-rebalancing.
  - MNI, "BofA: pension de-risking to boost Tsy duration bid" (snippet; page 404),
    https://marketnews.com/bofa-pension-de-risking-to-boost-tsy-duration-bid.
  - Counter-evidence: a search result in the same query reported that the curve steepened into
    year-end in 4 of the last 7 years. Its exact page was not confirmed. The candidate is
    https://www.wealthmanagement.com/fixed-income/seasonal-market-change, but treat the claim as
    unsourced.
- **Rule.** A DV01-neutral 10s30s flattener (long UB or ZB, short ZN) from the 15:00 mark on the 10th
  business day of December to the last session of December.
- **Closest tests.** REB-1 and THR-1/2 (60/40 rebalancing, ZN side), EOM-1, and QTRBILL-1. Catalogue
  GK-055 ("disappointing January pension flows flatten 10s30s") and GK-056.
- **Novelty vs repo: variant.** Only 15 Decembers in sample, so it cannot pass a gate. Information
  only.

### M8. Turn-of-month TLT rules from newsletters (ALREADY TESTED)

- **Sources.**
  - Quantified Strategies, "Long-term Treasuries calendar effects" (snippet),
    https://quantifiedstrategies.substack.com/p/long-term-treasuries-calendar-effects, with a
    third-party replication on Deepnote:
    https://deepnote.com/explore/tlt-month-based-algorithmic-trading-strategy-exploiting-calendar-anomalies-in-treasury-bond-etfs
    (snippet). Long TLT from 7 trading days before month-end to 1 day before. Short from the 1st
    trading day for 5 days. Claims: 255 trades, CAGR 4.7%, average 0.4% per trade.
  - Beyond Passive Investing, "Two Calendar Effects at the Month Boundary", 2026-04-05,
    https://beyondpassive.substack.com/p/two-calendar-effects-at-the-month. Long TLT over the last 5
    trading days unconditionally. Short TLT over the first 5 days of the next month **only when
    stocks beat bonds over the first 15 trading days**. Claims: permutation-test percentiles of 99.9
    and 100. It reports that Kris Longmore (Robot Wealth) stopped trading the bond seasonality in a
    flat 2023-2024 stretch.
  - Robot Wealth (gated), "EOM seasonality of US Treasuries", Lee Green, 2020,
    https://robotwealth.com/rwi-excel-quant-eom-seasonality-of-us-treasuries-from-lee-green.
- **Closest tests.** EOM-1, EOMC-1 and EOMREV-1 (month-end and after), EMR-1 (the give-back after
  month-end signed by the equity month, which is the Beyond Passive conditional rule almost exactly),
  REB-1, and IDXDUR-1.
- **Novelty vs repo: already tested (EOM-1, EMR-1).** Useful only as outside replication: one
  practitioner reports the same decay that the repo saw.

### M9. Annual seasonal windows from MRCI and Kaeppel (ALREADY TESTED as SEAS-3)

- **Sources.**
  - Moore Research figures quoted by Barchart, "Seasonal tailwinds are aligning for 30 & 10-year
    Treasuries" (snippet; page body empty to the fetcher),
    https://www.barchart.com/story/news/1858590/seasonal-tailwinds-are-aligning-for-30-10-year-treasuries-here-s-the-setup.
    Long Sep 30-year from about May 10 to about Aug 4: higher in 13 of 15 years. Short from about
    Jan 31 to about Feb 15: 87%. Long Sep 10-year from about Jul 7 to about Aug 2: 13 of 15.
  - Kaeppel's TDY windows (see M3).
- **Closest test.** SEAS-3 (long Sep-Nov, short Mar-May; failed: dev t -0.78, val t -1.23).
- **Novelty vs repo: variant of SEAS-3, with different windows.** Do not open. Picking windows from a
  15-year hit rate is the multiple-testing trap SEAS-3 already paid for.

### M10. CTA trigger levels (ALREADY TESTED)

- **Sources.**
  - Danny Dayan, "Weekly Indicators", Macro Musings (partly paywalled; snippet),
    https://dannydayan.substack.com/p/weekly-indicators. He tracks distance to two CTA trigger
    levels per asset.
  - C. Scott Garliss, "CTAs Are Poorly Positioned for A Bond Market Rally" (snippet),
    https://cscottgarliss.substack.com/p/ctas-are-poorly-positioned-for-a.
  - Tickmill relaying Citi CTA levels (snippet),
    https://www.tickmill.com/blog/institutional-insights-citi-cta-update-positioning-key-levels.
  - A JPMorgan note via Crypto Briefing (snippet),
    https://cryptobriefing.com/jpmorgan-cta-buying-10y-yield-5-percent/: possible CTA buying as the
    10y nears 5%.
- **Closest tests.** CTA-1 (trend-sign flip), CTACRD-1 (exhaustion fade) and TREND-1.
- **Novelty vs repo: already tested.**

### M11. Auction-cycle and refunding colour (ALREADY TESTED)

- **Sources.**
  - TradeFundrr, "Trading the Treasury auction cycle", 2026-09-03 (AI-assisted, prop-firm marketing),
    https://tradefundrr.com/blog/trading-the-treasury-auction-cycle. Fast repricing 13:00-13:05, then
    the rest of the curve catches up 13:05-13:45. A sub-basis-point tail is "noise". A 2 bp tail in
    the 10y is a real event.
  - StoneX, refunding commentary, 2026-10-09 (no rule),
    https://www.stonex.com/en-us/insights/treasury-refunding-playbook-from-2023-meets-a-new-surge-in-yields/.
  - Blind Capital, "A Framework for Understanding U.S. Treasury Auctions" (educational),
    https://blindcapital.substack.com/p/a-framework-for-understanding-us.
- **Closest tests.** AUC-1/1b/2/3, TAIL-1, AUCRES-1, AUCMID-1, AUCRV-1, REF-1, QRASIZE-1, and
  catalogue GK-032 (Monday 15:00 financing estimates).
- **Novelty vs repo: already tested.** One open detail: a curve catch-up between 13:05 and 13:45
  (the auctioned tenor leads its neighbours). AUCRV-1 tested the tenor against its neighbour after
  13:00 and stopped at L0.

### M12. Benchmark close concentration (ALREADY TESTED)

- **Source.** Dyer, Fleming and Shachar, "Treasury Trading at the Close", Liberty Street Economics,
  2026-09-22, https://libertystreeteconomics.newyorkfed.org/2026/09/treasury-trading-at-the-close/.
  - The 16:00 window's share of daily interdealer volume rose from 2.5% (2021) to 3.5% (2025).
  - On month-end days it rose from 11.6% to 20.4%.
  - In 2025, 15:45-16:15 was more than a quarter of month-end volume, and about half of that fell
    in 15:55-16:00.
  - BrokerTec on-the-run issues only. Volume only, no price result.
- **Closest tests.** CLOSE16-1, LDNFIX-1, EOM-1, IDXDUR-1, SETREV-1 and SETMOM-1.
- **Novelty vs repo: already tested.** It does confirm the clock: on month-ends the push sits at
  15:55-16:00, not at 15:00 (Bloomberg moved its strike from 15:00 to 16:00 on 2021-01-14).

### M13. JGB 30-year auction result at 12:35 JST as an overnight clock for UB/ZB (CATALOGUED, untested)

- **Sources.**
  - MNI, "JGBs: Market quickly reverses initial weakness after poor 30Y auction" (snippet),
    https://www.mnimarkets.com/articles/market-quickly-reverses-initial-weakness-after-poor-30y-auction-1749099685574.
  - BondBeat (Substack, "steve"), "While we slept: USTs and global wall" (snippet),
    https://thebondbeat.substack.com/p/while-we-slept-usts-and-global-wall: UST futures sold in
    several small blocks into a 30-year JGB auction.
- **Rule.** Sign of the JGB 30y tail (MoF result) → UB from 23:36 to 02:00 ET (summer time;
  22:36 in winter). Fade if the first-minute UB move exceeds 1 sd.
- **Data.** UB bars are held. JGB auction results are free from Japan's MoF but not held.
- **Closest catalogue items.** GK-130, GK-286, GK-287 and CX-077, all catalogued with no trial.
- **Novelty vs repo: catalogued, never tested.** Owner rule: UST is the traded asset, so the JGB is
  an input only. The evidence suggests the influence runs mostly US→Japan. Low prior.

### M14. Forum day-trading folklore (ALREADY TESTED or not mechanical)

- **NexusFi.** "When to trade ZB/ZN?" (snippet), https://nexusfi.com/treasury-notes-bonds/35404-when-trade-zb-zn-2.html:
  since 08:30 ET news lands on most days, skip the open and wait for the 10:00 move. Also ZN chops
  1-2 ticks, ZB 2-3 and UB 3-4. Related tests: GK-112 (first-minute release reversal) and SEAS-2.
- **NexusFi Academy.** Market hours (snippet), https://nexusfi.com/a/exchanges/market-hours: the
  day session starts at 07:20 CT. Already in the repo clocks.
- **Traders Laboratory.** "Simple Bond Strategies" (snippet),
  http://www.traderslaboratory.com/forums/topic/1131-simple-bond-strategies/: some traders open
  positions in bonds before the equity open. Related tests: SEAS-2 and XA-1.
- **Elite Trader.**
  - "How do retail traders trade interest rates?", fube, 2018-12-17,
    https://www.elitetrader.com/et/threads/how-do-retail-traders-trade-interest-rates.328033/:
    a NOB spread at 3 ZN : 1 ZB. Related test: CRV-1.
  - "Treasury Futures and Treasury Futures Options", comagnum, 2019-11-12,
    https://www.elitetrader.com/et/threads/treasury-futures-and-treasury-futures-options.337744/:
    UB ranks in the top 12 of 60+ futures by ATR (5- and 20-day), so it suits swing trading. This is
    a screen, not a signal.
  - "Does anyone trade the ZN?", 2018, https://www.elitetrader.com/et/threads/does-anyone-trade-the-zn.322938/:
    a disputed volume rise around 2 a.m. CT (London open), and "basis trading" said to dominate ZN
    volume.
- **Novelty: nothing new.** The 2 a.m. CT London-open clock is covered by SEAS-2 and catalogue
  GK-097 ("fade the first London push").

## 2. Sentiment surveys as contrarian inputs (NEW data class, not held)

None of these appears in the catalogue or the trials. All are slow (daily to weekly), and all are
paid or come second-hand through the news.

| Series | What | Access | Source |
|---|---|---|---|
| J.P. Morgan Treasury Client Survey | Weekly since 1991. Share of clients long, neutral or short; all clients and active clients. | Bloomberg; news summaries (Newsquawk, Bloomberg) | https://www.newsquawk.com/headlines/jpm-treasury-client-survey-we-jan-12th-survey-shows-fewest-net-longs-since-october-2024-and-most-outright-shorts-since-october-6th-2026 (snippet); Bloomberg 2023-06-06, https://www.bloomberg.com/news/articles/2023-06-06/stretched-positions-obscure-view-of-treasury-investor-sentiment (snippet; JPM itself says extremes were "not an impediment" to lower yields) |
| Daily Sentiment Index (DSI), T-bonds | Daily share of bullish futures traders since 1987. Extremes are 85%+ and about 12%. | Paid (trade-futures.com) | https://trade-futures.com/dsi.php (snippet) |
| Market Vane Bullish Consensus, T-bonds | Advisor and CTA recommendations, compiled daily. Tops claimed above 70%. | Paid | https://safehaven.com/article/14391/bond-sentiment-circumstances-are-different (snippet) |
| SentimenTrader Bond Optimism Index (Optix) | Composite. Below 22% over 20 days is one of the lowest readings in 30 years. | Paid | https://sentimentrader.com/blog/a-contrarian-play-in-bonds (snippet) |

Candidate rule if a series were held: JPM active-client net longs in their bottom decile (156
weeks) → long ZN 20 sessions from the first 15:00 mark after the Tuesday release. **Novelty: new
data class.** The prior is weak (JPM's own strategists dispute the contrarian reading), and TFF-1 and
TFFAM-1 already capture positioning.

## 3. Data sources mentioned (free or paid)

| Source | Free? | Held? | Use | URL |
|---|---|---|---|---|
| DTS Table IV "Federal Tax Deposits" (withheld taxes, 2005-2023) | free | **no** (the held DTS file has withheld taxes only from 2023-02-14) | M1 payroll nowcast | https://fiscaldata.treasury.gov/ (DTS datasets); https://morvs.ai/writing/treasury-dts/ |
| SEC EDGAR daily and full index (424B2, FWP, 424B5 with acceptance times) | free | no | M2 IG-supply proxy | https://www.sec.gov/Archives/edgar/full-index/ |
| CFTC Bank Participation Report (monthly; site keeps 25 months) | free | no | M4 | https://www.cftc.gov/MarketReports/BankParticipationReports/ExplanatoryNotes/index.htm ; https://catalog.data.gov/dataset/bank-participation-report |
| CME Pace of the Roll (IR) | free to view, no download found | can rebuild from held OI | M6 | https://www.cmegroup.com/trading/paceoftheroll/user-guide.html |
| CME CVOL TYVL/TYVY (10y price and yield implied vol, skew) | daily values public; history paid (DataMine, up to 9 years) | check (VOL-1 and OSKEW-1 used options data) | regime conditioner | https://www.cmegroup.com/articles/2025/mastering-cvols-tvl-index-a-comprehensive-guide-to-treasury-futures-volatility.html (snippet) |
| CME LOIH counts (from the COT) in monthly "rates recap" | free | derivable from held COT | participation proxy | https://www.cmegroup.com/news/2026/2026-03-rates-recap.html (snippet) |
| CME Treasury Link (cash vs futures spreads, listed the day after each auction, 2026) | product | no (after 2024) | basis execution | https://www.cmegroup.com/articles/2026/beyond-the-basis-trade-spreading-cash-and-futures-using-treasury-link.html (snippet) |
| Treasury futures block-trade headlines (Newsquawk and MNI "Tsy flows") | paid feeds; CME block reports public | no (blocks are not in our bar data) | catalogue CL-009 / CX-308 | https://www.newsquawk.com/headlines/treasury-block-trades-rolling-headline-16th-november-2026 (snippet) |
| JPM client survey, DSI, Market Vane, Optix | paid or second-hand | no | section 2 | above |
| Japan MoF JGB auction results | free | no | M13 | (MoF site; not fetched) |
| IFR, Informa IGM, Bloomberg IG pipeline | paid | no | M2 (exact version) | named in the Reuters article above |
| BrokerTec interdealer (used by Liberty Street) | paid | no | M12 clock evidence | Liberty Street URL above |

## 4. Suggested next step (no returns computed here)

1. **M1 DTSPAY-1.** Pull DTS Table IV (federal tax deposits) for 2005-2023 and stitch it to the
   held 2023+ withheld line. Pre-register only the information test (S versus the payroll surprise
   sign) before any trade. It is cheap and new.
2. **M2 ISSLOCK-1.** Build the EDGAR count (424B2/FWP, IG shelf issuers, acceptance time before
   10:30 ET). Run a coverage check against known record IG days, e.g. 2020-03/04 and the post-Labor
   Day weeks, before reading any futures price.
3. **M3, TDM 10-12 only.** Write a one-card L0 as a pre-registered extension of COUPON15-1 to all
   months. Drop the election cycle.
4. M4 and the section 2 surveys only if a free history is confirmed. M5-M14 are variants or already
   tested: do not open them.
