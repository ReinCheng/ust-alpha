# Chart patterns: evidence review (2026-12-08)

Scope: classic chart patterns (head-and-shoulders and its inverse, double and triple tops and bottoms,
triangles, rectangles, flags, pennants, wedges, broadening formations, cup-and-handle, channels, gaps and
island reversals) and price levels (support, resistance, round numbers). The question is whether they
predict returns, volatility or volume, with weight on futures, FX and bond markets, at intraday and daily
horizons. The last section turns the evidence into a test design for US Treasury futures, 2010-2024.

Rules used here. Every source below was opened, and the URL is the copy that was read. "Read in full"
means the full text was read. "Abstract only" means only the abstract or a catalogue page was read.
"Via survey" means the facts come from a survey that was read, not from the original paper. Anything
not checked is marked UNVERIFIED. No result in this file comes from memory.

Reading note on conversions. A Treasury futures tick is a small fraction of a basis point of yield. FX
effects below are quoted in percent of price. For ZN, 0.01% of price is roughly 0.1-0.15 bp of yield at
typical duration (approximate; check with the `ust-market-microstructure` scripts before using).

---

## 1. Summary in ten lines

1. No peer-reviewed study of chart patterns on US Treasury futures, intraday or daily, was found. The
   closest work is a 2006 Durham PhD thesis on daily government bond yields; it finds chart patterns carry
   little usable information, with a possible exception for head-and-shoulders tops in US yields.
2. The best evidence for any "chart" effect is for **price levels**, not shapes: published support and
   resistance levels and round numbers in intraday FX. Prices stop at them a few percentage points more
   often than at random levels (about 61% versus 56%), and moves speed up after round numbers are crossed.
   The mechanism is documented: take-profit orders sit on round numbers, stop-loss orders sit just beyond
   them. The effect is small, lasts minutes to hours, and is stronger in calm markets.
3. **Head-and-shoulders** is the most tested shape. Results: profitable for two of six currencies on daily
   data 1973-94 but beaten by simple moving-average rules; unprofitable in US stocks; loss-making on
   intraday GBP/USD; some risk-adjusted value in 1990s US stocks at 1-3 month horizons with filters.
4. The pattern does **create volume**. Neckline breaks come with abnormal volume (about one fifth of a
   day's volume over three days in US stocks). The price push is real but temporary and reverses within
   about two weeks. This is evidence for a self-fulfilling flow that is not profitable to follow.
5. Lo-Mamaysky-Wang (2000) show that patterns change the **distribution** of next-day returns in US stocks
   1962-96. The mean shifts are tiny (a few hundredths of a standard deviation). The clearer change is
   lower dispersion after most patterns, which hints at a volatility signal rather than a direction signal.
6. Double tops and bottoms on 5-minute EUR/USD were the only shapes with significant profit, about 1 bp
   per trade, below the 3-5 bp spread. Triangles had the best "target reached" ratio but no profit.
7. Flags, pennants, triangles and wedges have the weakest and most decayed practitioner statistics
   (Bulkowski, stocks): post-breakout moves fell sharply from the 1990s to the 2010s.
8. Gaps: in futures most daily gaps are filled within 20 days, but the gap does not give a reliable trading
   signal. In US stock indices, gaps tend to continue, not fill.
9. Machine-learned image patterns (Jiang, Kelly and Xiu 2023) predict the cross-section of US stock
   returns out of sample, but the learned patterns are not the classic shapes. A simple proxy is "close
   near the bottom of its recent high-low range predicts higher returns", a short-term reversal.
10. Technical trading profits in futures and FX broadly decayed after the early 1990s, and much of the
    older evidence does not survive data-snooping corrections or small transaction costs.

---

## 2. Source-by-source evidence

Format per source: market, sample, horizon, detection method, main finding with effect sizes, costs,
out-of-sample status, decay.

### 2.1 Foundations: automated pattern detection

**Lo, Mamaysky and Wang (2000), "Foundations of Technical Analysis", Journal of Finance 55(4).**
Read in full: [course copy](https://bashtage.github.io/kevinsheppard.com/files/teaching/mfe/advanced-econometrics/Lo_Mamaysky_Wang.pdf);
also listed at [NBER w7613](https://www.nber.org/papers/w7613) (page returned an error when fetched).
- Market and sample: daily CRSP stocks, NYSE/AMEX and Nasdaq, 1962-1996, seven 5-year subperiods, 50
  random stocks per subperiod (10 per size quintile).
- Horizon: one-day return, starting the day after detection.
- Detection: kernel regression (Gaussian kernel) on rolling 38-day windows (l = 35, d = 3). Bandwidth is
  0.3 times the cross-validation bandwidth; the authors chose the 0.3 factor by showing fits to analysts.
  Local extrema of the smoothed curve are mapped back to the raw price within one day. The last extremum
  must fall on day t+l-1, and the return is measured from the close of day t+l+d. This lag d is what
  removes look-ahead.
- Definitions (five consecutive extrema E1..E5):
  - HS: E1 a max; E3 > E1 and E3 > E5; E1 and E5 within 1.5% of their mean; E2 and E4 within 1.5%.
    IHS is the mirror.
  - Broadening top: E1 max, E1 < E3 < E5, E2 > E4. Bottom mirrored.
  - Triangle top: E1 max, E1 > E3 > E5, E2 < E4. Bottom mirrored.
  - Rectangle: tops within 0.75% of their mean, bottoms within 0.75%, lowest top above highest bottom.
  - Double top: E1 a max; the highest later max Ea within 1.5% of E1; at least 22 trading days apart.
- Volume: "increasing" or "decreasing" volume trend when turnover in one half of the subperiod is 20%
  above the other half.
- Findings: patterns are common (about 2,000 double tops and 1,600 HS on NYSE/AMEX). They are not just
  random-walk artefacts: simulated GBM produced 577 HS versus 1,611 in the data, and far fewer rectangles
  and double tops. The goodness-of-fit test rejects "no information" for 7 of 10 patterns on NYSE/AMEX and
  all 10 on Nasdaq. The Kolmogorov-Smirnov test rejects for 5 of 10 on NYSE/AMEX (HS, BBOT, RTOP, RBOT,
  DTOP) and all 10 on Nasdaq. Volume trend adds little; the increasing-versus-decreasing difference is
  significant only for triangle bottoms.
- Effect sizes (Table III, normalized returns, all NYSE/AMEX stocks): conditional means are tiny, for
  example HS -0.038 sd, IHS +0.040 sd, BBOT -0.062 sd. The standard deviation after most patterns is below 1
  (HS 0.867, RTOP 0.865, RBOT 0.883, DTOP 0.910). My reading: the main measurable effect is lower next-day
  dispersion after a pattern, not a directional shift. The paper itself does not frame it this way.
- Costs: none. No trading test. Authors say informativeness does not imply profit.
- Out-of-sample: the lag d makes returns out-of-sample in time. The bandwidth factor was chosen by eye on
  the same data. Tests assume IID returns, which the authors flag as implausible.
- Decay: not tested formally. Subperiod results vary.

**Neftci (1991), "Naive Trading Rules in Financial Markets and Wiener-Kolmogorov Prediction Theory",
Journal of Business 64(4).** Abstract only: [RePEc](https://ideas.repec.org/a/ucp/jnlbus/v64y1991i4p549-71.html).
- Asks whether technical rules are well-defined (formal algorithms using only past data) and when they
  could capture non-linear structure missed by linear forecasts.
- Chang and Osler (1999, footnote 8, read in full) report that Neftci asserts head-and-shoulders requires
  future information under his representation. They reply that this depends on his definition, which
  requires near-identical troughs. Neftci's own empirical results: UNVERIFIED.
- Use for this project: the "Markov time" test. A rule is valid only if the decision at time t uses data
  up to t. Many chart definitions fail this when a pivot is dated at its extreme rather than when it is
  confirmed.

### 2.2 Head-and-shoulders

**Chang and Osler (1999), "Methodical Madness: Technical Analysis and the Irrationality of Exchange-rate
Forecasts", Economic Journal 109(458).** Read in full: [copy](http://reversal-patterns.technicalanalysis.org.uk/ChOs99.pdf);
[RePEc](https://ideas.repec.org/a/ecj/econjl/v109y1999i458p636-61.html). Earlier version: Osler and
Chang (1995), NY Fed Staff Report 4 ([page](https://www.newyorkfed.org/research/staff_reports/sr4.html);
the PDF is a scanned image and could not be read).
- Market and sample: daily spot DEM, JPY, GBP, CHF, FRF, CAD against USD, March 1973 to June 1994.
- Detection: zigzag. A peak is a local max at least x% above the prior trough; a trough at least x%
  below the prior peak. Ten scans with x = 1.0, 1.25, 1.5, 1.75, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5 times the
  daily standard deviation. Duplicates within two days are dropped. Symmetry and slope filters are in
  their appendix. Only 25-40% of identified patterns are confirmed by a neckline break.
- Entry: close on the day of the neckline break. If the right shoulder is not yet confirmed as a pivot
  (price has not yet moved the cutoff away from it), entry waits until it is. This avoids look-ahead.
- Exit: endogenous. Exit when the next zigzag trough is confirmed. Stop-loss 1%. "Bounce" rule: if price
  turns back before covering 25% of the head-to-neckline distance, hold until a 1% stop or a second trough.
- Findings: JPY average 1.52% per position (p = 0.0035, 20 trades), DEM 0.78% (p = 0.044, 32 trades);
  other four not significant. Annualized about 19% (JPY) and 13% (DEM); Sharpe 1.47 and 1.00. Fixed
  holding periods (1 to 60 days) are mostly insignificant: the exit rule matters.
- Costs: 0.05% per round trip plus interest differentials. Profits survive.
- Out-of-sample: claimed relative to the pre-1930 stock data that gave rise to the pattern. Robust to
  half-samples (1973-83, 1984-94), parameter changes and a GARCH null.
- Key negative: simple moving-average and momentum rules beat HS for all six currencies on profit and
  Sharpe (for JPY the simple rules' Sharpe ratios are 0.68-1.21 against 0.55 for HS in their comparison
  table). Adding HS to simple rules raised risk without adding significant profit. Hence "profitable but
  not efficient".
- Very small samples: 20-33 trades per currency over 21 years.

**Osler (1998), "Identifying Noise Traders: The Head-and-Shoulders Pattern in U.S. Equities", NY Fed
Staff Report 42.** Read in full: [PDF](https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr42.pdf).
- Market and sample: daily, 100 random US stocks with CRSP data from July 1962 to December 1993.
- Detection: same zigzag family as Chang-Osler, cutoffs 1.5 to 6.0 times daily sd, symmetry filters
  (shoulder spacing ratio within 1/2.5 to 2.5). Robustness variants include a volume rule (left-shoulder
  volume above head volume) and high-low-close prices.
- Volume: abnormal volume (residual from a model with 50 own lags, trend and absolute returns) is
  positive on the neckline-crossing day for 77 of 100 firms, about 11% of a day's volume. Over the
  crossing day plus two days it totals about one fifth of a day's volume. A placebo with shifted dates
  shows no effect.
- Profit: average -0.24% per position (average hold 10 days) versus -0.03% in bootstrap simulations; not
  significant (p = 0.12). No evidence that the pattern predicts direction. Higher-volume firms are not
  more profitable.
- Price impact: next-day return in the pattern direction is about 0.06% above the simulated null
  (significant). The push starts reversing by day 3 and is gone within two weeks. The reversal was faster
  in the second half of the sample. Too small to trade after costs (author's statement).
- Read for this project: pattern traders exist and move volume and prices briefly. The push is liquidity
  pressure that reverses. That points to a fade, not a follow.

**Bender, Osler and Simon (2013), "Noise Trading and Illusory Correlations in US Equity Markets", Review
of Finance 17(2).** Abstract only: [RePEc](https://ideas.repec.org/a/oup/revfin/v17y2013i2p625-652.html).
- HS is associated with a substantial rise in volume but does not profitably predict direction. It is also
  associated with lower bid-ask spreads. Sample details: UNVERIFIED.

**Savin, Weller and Zvingelis (2007), "The Predictive Power of Head-and-Shoulders Price Patterns in the
U.S. Stock Market", Journal of Financial Econometrics 5(2).** Read in full (revised Oct 2006 version):
[PDF](https://www.biz.uiowa.edu/faculty/gsavin/papers/HSrevision_paw_10%2019%2006.pdf);
[RePEc](https://ideas.repec.org/a/oup/jfinec/v5yi2p243-265.html).
- Market and sample: daily S&P 500 and Russell 2000 constituents, 1990-1999.
- Detection: LMW kernel method with changes. Window 63 days (Bulkowski's average HS completion time).
  Bandwidth 1, 1.5, 2 or 2.5 times the cross-validation bandwidth. Shoulder tolerance relaxed to 4%.
  "Bulkowski restrictions" calibrated on 11 Bulkowski examples: shoulder height 25-70% of head height
  above the neckline; head at least 3% of price above the neckline; limits on horizontal asymmetry. Price
  must break the neckline on the way to the next extremum E6. Returns start three days after E6.
- Horizons: 20, 40, 60 trading days.
- Findings: raw short returns are weak. Risk-adjusted (factor-model intercepts) excess returns are about
  5-7% per year at 60 days. For example, the S&P 500 intercept is -0.4% per month at 60 days with
  bandwidth 2.5 (short side gains). Part of the effect is the pattern picking negative-momentum stocks.
- Costs: break-even one-way cost for raw Russell 2000 returns is only 6, 26 and 39.5 bp at 20, 40, 60
  days, so "little support" for a stand-alone strategy. Risk-adjusted 60-day break-evens are 80-90 bp;
  with 20 bp one-way costs, net 3.6% (S&P 500) and 4.2% (Russell 2000) per year.
- Out-of-sample: different period from LMW; no holdout within the paper. Several bandwidths and filters
  were tried.

**Dempster and Jones (1998), "Can Technical Pattern Trading Be Profitably Automated? 2. The Head &
Shoulders", Cambridge working paper.** Read in full: [PDF](https://www.statslab.cam.ac.uk/~mrt31//CFR/publications/content/papers/H&S-part2.pdf).
- Market and sample: GBP/USD spot tick data 1989-97, built into 1-minute to daily bars; test year
  April-December 1997 held out.
- Detection: local maxima/minima with shape constraints; entry on neckline cross at minute resolution.
- Rules: three entry/exit families tried on 60-minute patterns; best was a 30-pip trailing stop with a
  time-out. Then applied to daily, 480, 240, 60 and 1-minute bars.
- Costs: 10 pips per round turn plus 2.5-5 pips slippage by session.
- Findings: average profits are negative at every frequency, and losses exceed the slippage, so the rule
  loses even before costs. Filters built from pattern attributes improved results out of sample, but
  rarely made the strategy profitable.
- Companion paper on "the channel" (part 1) is cited as also unprofitable: UNVERIFIED (not opened).

**Lucke (2003), Applied Economics.** Via survey (Park and Irwin 2004, Table 7, read in full; see 2.6).
Daily USD, DEM, GBP, JPY, CHF 1973-99. HS rules fail to give positive mean returns for 1 to 15 day holds,
except one day. Profits not linked to central-bank intervention.

### 2.3 Support, resistance and round numbers (the self-fulfilling mechanism)

**Osler (2000), "Support for Resistance: Technical Analysis and Intraday Exchange Rates", FRBNY Economic
Policy Review, July 2000.** Read in full: [PDF](https://www.newyorkfed.org/medialibrary/media/research/epr/00v06n2/0007osle.html).
- Market and sample: USD/DEM, USD/JPY, GBP/USD, Reuters indicative quotes sampled each minute,
  09:00-16:00 New York, January 1996 to March 1998.
- Levels: the actual daily support and resistance levels published by six firms (banks and data vendors).
- Test: a "hit" is the bid (ask) coming within 0.01% of a support (resistance). A "bounce" is the rate not
  being beyond the level 15 minutes later (30 minutes as a check). Bounce frequency is compared with
  10,000 sets of artificial levels drawn at random within the day's typical range, month by month.
- Findings: bounce frequency is 60.8% at published levels versus 56.2% at artificial levels. Published
  levels beat artificial levels in all 16 firm-currency pairs, significant at 5% in all but three. The
  excess is 4.2 pp (DEM), 5.6 pp (JPY), 4.0 pp (GBP). The best firm reached +9.2 pp on JPY.
- Persistence: levels still work five days after publication, 1.7 pp weaker on average.
- Agreement between firms adds nothing measurable. Published "strength" ratings are not meaningful.
- Regime: in the calmer first half the effect is significant almost everywhere; in the second half it is
  significant in only half the cases.
- Round numbers: over 70% of published levels end in 0 and 96% in 0 or 5, against 10% and 20% by chance.
- Costs and profit: not tested. This is a predictability test, not a trading test.
- Decay: only the within-sample split above.

**Osler (2001/2003), "Currency Orders and Exchange-Rate Dynamics: Explaining the Success of Technical
Analysis", NY Fed Staff Report 125 (published in Journal of Finance 2003, journal version not opened).**
Read in full (March 2001 version): [PDF](https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr125.pdf).
- Data: 9,667 stop-loss and take-profit orders at a large dealing bank, September 1999 to April 2000;
  43% USD/JPY, 33% EUR/USD, 24% GBP/USD.
- Findings: requested execution rates cluster at round numbers. About 8.7% of orders sit at rates
  ending in 00, with weaker clusters at 50, other 0s, then 5s; no cluster at 25 or 75. Take-profit orders
  cluster more on the exact round number (9.3% at 00) than stop-loss orders (4.4%). Stop-loss buys sit
  just above round numbers (14.4% end in 01-10 versus 7.4% in 90-99); stop-loss sells sit just below.
- Mechanism (author's argument): take-profit orders at the round number stop trends there (support and
  resistance). Stop-loss orders just beyond the round number accelerate the move once it is crossed.

**Osler (2002), "Stop-Loss Orders and Price Cascades in Currency Markets", NY Fed Staff Report 150.**
Read in full: [PDF](https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr150.pdf).
- Data: 1-minute Reuters quotes, USD/DEM, USD/JPY, GBP/USD, 09:00-16:00 New York, January 1996 to April
  1998. Uses the order-clustering facts above.
- Test: "reaching" a number is coming within 0.01%. "Crossed" means beyond it 15 minutes later. Compare
  round numbers (00, 50) with arbitrary numbers over 58 ten-day blocks.
- Findings: after crossing a round number, moves are faster. For USD/DEM the 15-minute move averages
  0.061% after a round-number cross versus 0.054% after an arbitrary-number cross. USD/JPY moves 0.013%
  more. Reversal frequency at round numbers is 59.3% versus 54.8% at arbitrary numbers. The crossing
  effect stays significant for at least two hours. The reversal effect fades in less than 30 minutes.
  Nothing is significant at one or two days.
- Costs: none; predictability only.

**Kavajecz (2004), "Technical Analysis and Liquidity Provision", Review of Financial Studies 17(4).**
Abstract only: [RePEc](https://ideas.repec.org/a/oup/rfinst/v17y2004i4p1043-1071.html). (Some catalogues
list Odders-White as co-author; RePEc lists Kavajecz alone.)
- Support and resistance levels coincide with peaks in limit-order-book depth. Moving-average forecasts
  carry information on where depth sits. The author argues technical rules find depth that is already
  there, rather than causing it. Market and sample: UNVERIFIED (NYSE limit orders per secondary sources).

**Garzarelli, Cristelli, Pompa, Zaccaria and Pietronero (2014), "Memory effects in stock price dynamics:
evidences of technical trading", Scientific Reports 4:4487.** Read in full:
[PDF](https://lims.ac.uk/wp-content/uploads/garzarelli2014memory.pdf); [arXiv](https://www.arxiv.org/abs/1110.5197).
- Data: tick-by-tick trades of 9 London Stock Exchange stocks, 2002 (251 days); time scales of about 45
  and 60 seconds and up.
- Finding: the probability that price bounces off a prior local max or min (rather than crossing) is above
  the shuffled-returns benchmark, and it rises with the number of earlier bounces at the same level.
- Caveat (mine): shuffling returns destroys bid-ask bounce and short-term reversal, so part of the excess
  may be microstructure, not belief. No trading test, no costs.

**Bhattacharya, Holden and Jacobsen (2012), "Penny Wise, Dollar Foolish: Buy-Sell Imbalances On and
Around Round Numbers", Management Science 58(2).** Abstract only:
[RePEc](https://ideas.repec.org/a/inm/ormnsc/v58y2012i2p413-431.html).
- US stocks, over 100 million trades. Liquidity takers buy one cent below and sell one cent above round
  numbers. The imbalance grows with roundness (whole dollar > half dollar). Buying pressure is stronger
  when the ask falls to a whole number than when it crosses it. 24-hour returns vary by price point,
  driven by these imbalances.

**Dowling, Cummins and Lucey (2016), "Psychological Barriers in Oil Futures Markets", Energy Economics
(SSRN 2137681).** Abstract and introduction read: [PDF](https://strathprints.strath.ac.uk/82387/1/Dowling_etal_EE_2014_Psychological_barriers_in_oil_futures_markets.pdf).
- Daily WTI and Brent futures. Barriers at USD 10 levels exist in Brent, not WTI; Brent resists breaches
  from below. Similar USD 1 barriers in the WTI-Brent spread. Effects are mainly in the 1-5 days after a
  breach. Multiple-testing corrections used. (Publication year per repository record; the PDF header says
  2014.)

**Curcio, Goodhart, Guillaume and Payne (1997) and Guillaume (2000).** Via survey (Park and Irwin 2004,
Table 7). Hourly DEM, JPY, GBP in April-June 1989 and January-June 1994, using published support and
resistance levels and 0.1% band range breakouts, net of bid-ask spreads. Some rules made significant net
profits in the trending 1989 period, especially USD/JPY. None did in 1994. Support-resistance rules did
better than max-min rules.

### 2.4 Other shapes: double tops, triangles, flags, rectangles, gaps

**Ben Omrane and Van Oppens (2004), "The Predictive Success and Profitability of Chart Patterns in the
Euro/Dollar Foreign Exchange Market", CORE Discussion Paper 2004/35 (journal version: Empirical Economics
30(4), 2006).** Read in full: [PDF](https://research.dial.uclouvain.be/bitstreams/b4472704-16de-4786-8a0d-5a575d0b4e11/download);
[RePEc](https://ideas.repec.org/p/cor/louvco/2004035.html).
- Market and sample: EUR/USD 5-minute mid-quotes, May 15 to November 14, 2001.
- Detection: rolling window of 36 bars; patterns must start and end inside the window. Two extrema
  methods: close prices only (M1), and highs and lows (M2). Twelve patterns: HS, IHS, double and triple
  tops and bottoms, rectangles, broadening and triangle tops and bottoms. Definitions follow LMW-type
  extrema rules from Murphy and Bechu-Bertrand. Price objective = pattern height from the breakout,
  within a window equal to the pattern's length.
- Findings: some patterns occur more than in Monte Carlo series (DT, DB, RT, RB significant for both
  methods). Only DT and DB reach their objective significantly more than chance. HS reached its objective
  40% of the time, which was worse than 91% of simulated series. "Predictability" (move over pattern
  height) is significant for over half the patterns, best for triangles.
- Profit: only DT and DB are significant, about 1 bp per trade. The spread is 3-5 bp. Not profitable.
- Caveat: their "maximum profitability" uses the best price after the pattern, which is hindsight.
- Costs: compared with spread. Out-of-sample: no. Decay: not testable (six months).

**Bulkowski, Encyclopedia of Chart Patterns, and thepatternsite.com statistics (practitioner).** Read the
site pages, not the book: [HS top](https://www.thepatternsite.com/hst.html),
[confirmation](https://www.thepatternsite.com/Confirmation.html),
[busted HS top](https://www.thepatternsite.com/BustHST.html),
[glossary](https://www.thepatternsite.com/glossary.html),
[decades](https://www.thepatternsite.com/TimePerformance.html),
[failure ranks](https://www.thepatternsite.com/id84.html). (The site blocks some automated fetchers; it
was read with a normal browser user agent.)
- Market: US stocks, daily, mostly 1990s-2010s; bull-market tables. Not futures, not intraday.
- Measurement: performance is measured from the open the day after breakout to the "ultimate high/low",
  the extreme reached before a 20% reversal. This uses hindsight and is not a tradable return. "Break-even
  failure" means a move of less than 5% after breakout. "Perfect trades" is his term for this measure.
- HS top (stats updated 2020): rank 9 of 36; break-even failure 19%; average decline 16%; pullback to the
  neckline 68%; price target met 51%; over 2,800 patterns. Confirmation: close below an up-sloping
  neckline, or below the right armpit if the neckline slopes down. He advises multiplying the measured
  move by the hit rate (about half) to set a target.
- Confirmation study (1,000+ stocks, 1970s-2011, automated): trading before confirmation fails often. In
  bull markets 63% of potential double tops, 65% of triple tops and 38% of HS tops never confirm; for
  bottoms 44%, 43% and 24%.
- Busted HS top (price breaks down less than 10%, then closes above the pattern top): average later rise
  35% (all busts) and 67% for single busts, measured to the ultimate high.
- Decay by decade (up breakouts, average rise to ultimate high, 1990s / 2000s / 2010s): ascending
  triangle 47 / 47 / 35%; descending triangle 51 / 37 / 27%; symmetrical triangle 41 / 38 / 29%;
  rectangle top 55 / 59 / 38%; flags 14 / 12 / 6%; pennants 10 / 7 / 4%; HS bottom 45 / 46 / 44%; cup with
  handle 49 / 54 / 55%. Down breakouts: HS top 20 / 14 / 15%; rising wedge 13 / 8 / 7%.
- Failure ranks (bull, up breakouts): triangles, wedges, diamond tops and island bottoms are near the
  bottom; cup with handle, rounding bottom and complex HS bottom near the top.
- Use: a guide to which shapes practitioners rate, and to typical failure and pullback rates. Not
  evidence of tradable edge. No costs, no null model, hindsight measure.

**Leigh, Paz and Purvis (2002) and Leigh et al. (2002), bull flags on the NYSE Composite.** Via survey
(Park and Irwin 2004). 10x10 template matching; positive excess returns over buy-and-hold before costs.
The survey notes this was the only chart study in its set with parameter optimization and
out-of-sample tests.

**Wang and Chan (2007), bull flags on Nasdaq and the Taiwan index.** Search-result summary only; full
text not opened. UNVERIFIED.

**Cervello-Royo, Guijarro and Michniuk (2015), Expert Systems with Applications 42(14).** Abstract only:
[repository record](https://riunet.upv.es/handle/10251/63114?show=full).
- A new flag definition with fixed take-profit and stop-loss; 91,307 intraday DJIA observations; 96
  parameter configurations; replicated on DAX and FTSE with higher returns there. Bar size and costs not
  stated in the abstract.

**Arevalo, Garcia, Guijarro and Peris (2017), Expert Systems with Applications 81.** Abstract only:
[repository record](https://riunet.upv.es/handle/10251/102317?show=full).
- Same flag rule with quarterly updated stops and targets, an EMA trend filter on 15-minute and daily
  bars, and a 100-point loss cap; 91,309 DJIA intraday observations; reported to beat buy-and-hold after
  costs. Bar size and cost level not given in the abstract. Many design choices; no snooping control
  mentioned in the abstract.

**Tsinaslanidis and Guijarro (2021), "What makes trading strategies based on chart pattern recognition
profitable?", Expert Systems 38(5).** Abstract only:
[repository record](https://riunet.upv.es/handle/10251/185285?show=full).
- Generic patterns found by dynamic time warping on 560 NYSE stocks, with data-snooping and cost controls.
  Profit depends on pattern length, take-profit and stop-loss levels, and how well past matching patterns
  did. 92.5% of experiments stay profitable after costs when parameters are restricted to values typical
  of technical analysis.

**Wong (2006), "An empirical investigation of technical analysis in fixed income markets", PhD thesis,
Durham University.** Read the relevant chapters: [record](https://etheses.durham.ac.uk/id/eprint/2683/),
[PDF](https://etheses.durham.ac.uk/id/eprint/2683/1/2683_696.pdf). The only bond chart-pattern study found.
- Chapter 2 (bond futures, daily): 7,991 trading systems (moving average, breakout, volatility, price
  distribution) on bond futures including US 5-year, 10-year and 30-year, UK long gilt, Bund and JGB.
  White's Reality Check. Some contracts show significant profits after costs (for example the US 30-year
  bond, 1977-1999). Profits declined in recent periods. Mixed overall.
- Chapter 3 (chart patterns, daily): LMW kernel and a local-polynomial version on government benchmark
  yields for the US, UK, Germany, Japan, Australia, Canada and Hong Kong (34 yield series, 204,816
  observations, start dates from 1962) and 43 yield spreads. Twelve patterns. Patterns exist in yields,
  but conditional returns are not systematically different. Signs do not match the expected direction
  across countries. With the better detector (more patterns), fewer are significant. The possible
  exception is the HS top in US yields, which rejects both tests under both smoothers. Yield spreads:
  few patterns and no information. Patterns rarely form when yields trend fast (for example US
  1979-81).
- Chapter 4 (gaps, daily, 28 futures across asset classes): five gap types. Over 75% of gaps of every type
  fill within 20 days. Day-1 conditional returns are often significant, but the sign varies from day 2 to
  day 5, so no reliable trade. Volume does not help after day 1. The largest exhaustion gaps are the
  exception, with consistent signs for five days. Adding chart patterns does not help.
- Caveat (mine): a fill rate needs a random-walk benchmark. Small gaps fill often by chance.

**Plastun, Sibande, Gupta and Wohar (2019), "Price Gap Anomaly in the US Stock Market: The Whole Story",
University of Pretoria WP 201963.** Abstract only: [RePEc](https://econpapers.repec.org/RePEc:pre:wpaper:201963).
- Daily Dow, S&P 500, Nasdaq 1928-2018. On gap days prices tend to move in the gap's direction. The
  effect is temporary. Gaps do not tend to get filled.

**Janse van Rensburg and Van Zyl (2025), "Price Gaps and Volatility: Do Weekend Gaps Tend to Close?",
JRFM 18(3):132.** Read (summary of full page): [MDPI](https://mdpi.com/1911-8074/18/3/132).
- 5-minute DJIA, Nasdaq 100 and DAX, 2013-2023, weekend gaps over 20 points. No universal bias toward
  closing the gap at short distances. Bigger gaps go with higher volatility. No costs.

### 2.5 Machine-learned chart images

**Jiang, Kelly and Xiu (2023), "(Re-)Imag(in)ing Price Trends", Journal of Finance 78(6).** Read in full:
[PDF](https://economics.yale.edu/sites/default/files/2023-11/The%20Journal%20of%20Finance%20-%202023%20-%20JIANG%20-%20Re%25E2%2580%2590%20Imag%20in%20ing%20Price%20Trends_0.pdf);
[SSRN](https://papers.ssrn.com/abstract=3756587).
- Market and sample: US stocks (NYSE, AMEX, Nasdaq), daily, 1993-2019. CNN trained on 1993-2000, fixed,
  then tested on 2001-2019.
- Input: OHLC bar images with volume bars and a moving average, for 5, 20 or 60 days. Each image is scaled
  so the window's high and low fill the frame.
- Findings: weekly decile spreads earn out-of-sample gross Sharpe ratios up to 7.2 equal-weight and 1.7
  value-weight, against 2.9 and 2.8 for the best simple competitors (trend and weekly reversal). Monthly
  and quarterly versions reach 2.4 and 1.3 equal-weight. Most of the monthly return comes in the first five
  days. Turnover is about 690% a month for the weekly strategy, similar to weekly reversal. Profits stay
  positive after standard cost adjustments at lower rebalancing frequencies. Patterns transfer to 26
  international markets and to other time scales.
- Interpretation: known signals explain only about 10% of the CNN forecast. A logistic proxy works after
  the same scaling. One example: a close near the bottom of the recent high-low range predicts higher
  returns.
- Relevance: cross-sectional stock evidence. For a single futures time series, the transferable idea is
  the range-scaled input (where the close sits in the recent range), not the CNN itself.

### 2.6 Surveys and data snooping

**Park and Irwin (2007), "What Do We Know about the Profitability of Technical Analysis?", Journal of
Economic Surveys 21(4).** Abstract read: [RePEc](https://ideas.repec.org/a/bla/jecsur/v21y2007i4p786-826.html).
Working version read in full: Park and Irwin (2004), AgMAS Research Report 2004-04,
[PDF](https://farmdoc.illinois.edu/assets/marketing/agmas/AgMAS04_04.pdf).
- Early studies: profitable in FX and futures, not stocks. Modern studies: consistent profits in many
  speculative markets at least until the early 1990s (published version: 56 of 95 positive, 20 negative,
  19 mixed). Most studies suffer from data snooping, ex post rule selection, and weak risk and cost
  estimates.
- Chart-pattern section: Levy (1971) found none of 32 five-point patterns beat average opportunities on
  NYSE stocks. Dawson and Steeley (2003) applied LMW to UK stocks: distributions differ, but average
  market-adjusted returns are negative for all patterns and periods. Their summary: chart results vary by
  pattern, market and period; apart from Leigh et al., none of the chart studies optimized parameters,
  tested out of sample or addressed data snooping.
- Treasury: Taylor (1988), daily CBOT Treasury bond futures 1978-87, ARMA-based trend rules, 0.2% round
  trip: 4.4-6.8% per year excess returns, none significant at 5%; buy-and-hold beat every rule in
  1982-87 (via the survey table).

**Park and Irwin (2005), "The Profitability of Technical Trading Rules in US Futures Markets: A Data
Snooping Free Test", AgMAS Research Report 2005-04.** Read abstract and method:
[PDF](https://farmdoc.illinois.edu/assets/marketing/agmas/AgMAS05_04.pdf).
- Replicates a 1978-84 study on 12 futures (including T-bills, British pound, Deutsche mark) and re-runs
  the same rules on new data. Large profits in 1978-84 are gone in 1985-2003. Clear decay.

**Park and Irwin (2010), "A Reality Check on Technical Trading Rule Profits in the U.S. Futures
Markets", Journal of Futures Markets 30(7).** Abstract only:
[RePEc](https://ideas.repec.org/a/wly/jfutmk/v30y2010i7p633-659.html).
- 17 US futures, 1985-2004. After White's Reality Check and Hansen's SPA, the best rules make significant
  profits in only 2 of 17 markets. Which markets, and whether Treasury futures are among them: UNVERIFIED.

**Bajgrowicz and Scaillet (2012), "Technical Trading Revisited: False Discoveries, Persistence Tests, and
Transaction Costs", Journal of Financial Economics 106(3).** Read in full:
[PDF](https://bashtage.github.io/kevinsheppard.com/files/teaching/mfe/advanced-econometrics/Bajgrowicz_Scaillet.pdf);
[RePEc](https://ideas.repec.org/a/eee/jfinec/v106y2012i3p473-491.html).
- Daily DJIA 1897-2011; the 7,846-rule universe of Sullivan, Timmermann and White (filters, moving
  averages, support and resistance, channel breakouts, on-balance volume). False discovery rate control.
- Findings: many rules show predictive power before the 1960s. One-way costs of 16, 35 and 70 bp erase
  all outperformance in the three early subperiods. From 1962 to 2011 no rule outperforms even at zero
  cost. Persistence tests show an investor could not have picked the future winners in advance. With
  costs, the surviving rules use long windows (for example 250 days instead of 2).

**Neely and Weller (2003), "Intraday technical trading in the foreign exchange market", Journal of
International Money and Finance 22.** Read abstract and design: [PDF](https://sci2s.ugr.es/keel/pdf/specific/articulo/science2_13.pdf).
- Half-hourly FX; rules found by genetic programming and by optimized linear models, tested out of sample.
  With realistic costs and trading hours, no excess returns. The rules do find stable patterns in the data.

---

## 3. Conclusions

### 3.1 Which pattern families and conditions have the best evidence

Ranked by strength of evidence for a real effect (not for net profit):

1. **Price levels where orders cluster: round numbers and widely published support and resistance.**
   Intraday FX evidence (Osler 2000, 2002, 2003) is direct, uses minute data, has a documented mechanism
   (order clustering), and a proper null (random levels). The effect has two parts. At the level: a few
   percentage points more stops than at random levels, fading within 30 minutes. Through the level: faster
   continuation, significant for hours. It is stronger in calm markets. Stock-market evidence (Kavajecz;
   Bhattacharya et al.; Garzarelli et al.) agrees on the mechanism. Oil futures show barriers at USD 10
   levels in Brent only. No Treasury evidence found.
2. **Volume and short-lived price pressure at pattern confirmation.** HS neckline breaks bring abnormal
   volume and a small push that reverses within two weeks (Osler 1998; Bender et al. 2013). This is the
   cleanest evidence of a self-fulfilling flow. It predicts volume and a temporary move, not a lasting
   trend.
3. **Distribution and volatility changes after patterns.** LMW find significant shape differences on
   daily stocks, with lower dispersion after most patterns. The bond-yield replication (Wong 2006) finds
   much weaker effects.
4. **Head-and-shoulders direction.** Mixed. Positive only for DEM and JPY in 1973-94 (beaten by simpler
   rules), for 1990s US stocks at 1-3 months with filters and risk adjustment, and possibly HS tops in US
   yields. Negative in US stocks (Osler), intraday GBP/USD (Dempster-Jones) and FX 1973-99 (Lucke).
5. **Double tops and bottoms intraday.** Statistically real in 5-minute EUR/USD, about 1 bp, below costs.
6. **Flags, pennants, triangles, wedges, broadening, gaps.** Weak or decayed. Flag studies on intraday
   indices report profits but with many tuned parameters. Bulkowski's own numbers show these shapes
   decayed most from the 1990s to the 2010s. Gaps fill often in futures but give no reliable trade.

Conditions that recur in the positive results: the rule waits for **confirmation** (a close beyond the
neckline or boundary); the exit is **endogenous** (trail until the move stops) rather than a fixed horizon;
patterns are **scaled to volatility**; and effects are stronger in **calm, range-bound** periods for levels,
and in **trending** periods for breakouts.

### 3.2 Exact detection and trading definitions used where results were positive

- **Chang-Osler HS (FX, daily, positive for DEM and JPY).** Zigzag with cutoff x in {1.0, 1.25, 1.5, 1.75,
  2.0, 2.5, 3.0, 3.5, 4.0, 4.5} times the daily return sd; drop duplicates within two days; second peak
  highest; reversal context; symmetry and slope limits. Entry at the close that crosses the neckline, and
  only once the right shoulder is a confirmed pivot. Exit when the next opposite zigzag pivot is confirmed.
  Stop 1%. If price turns back before 25% of the head-to-neckline distance, hold until a 1% stop beyond the
  neckline or a second pivot.
- **Savin-Weller-Zvingelis HS (US stocks, daily, positive risk-adjusted).** LMW kernel on 63-day windows,
  bandwidth 1-2.5 times cross-validation; shoulders within 4% of their mean, troughs within 4%; shoulder
  height 25-70% of head height above the neckline; head at least 3% above the neckline; horizontal
  asymmetry limit; neckline must be broken before E6; returns from three days after E6; hold 20-60 days.
- **LMW ten patterns (US stocks, daily, distributional effect).** As in 2.1: five-extrema definitions with
  1.5% (HS, double) and 0.75% (rectangle) tolerances, 22-day separation for doubles, 38-day window, lag 3.
- **Osler support and resistance (FX, 1-minute).** Hit = within 0.01% of the level. Bounce = not beyond the
  level 15 minutes later. Levels = published daily levels (mostly round numbers). Benchmark = random levels
  in the day's range.
- **Osler round-number cascades (FX, 1-minute).** Reach = within 0.01% of a number ending in 00 or 50. Cross
  = beyond it 15 minutes later. Compare the 15-minute to 2-hour move with arbitrary numbers.
- **Ben Omrane-Van Oppens double tops and bottoms (EUR/USD, 5-minute; significant but below cost).** 36-bar
  rolling window, pattern fully inside the window; extrema from closes (M1) or highs and lows (M2); target =
  pattern height, within a horizon equal to the pattern's length.

### 3.3 What this implies for a fair test on Treasury futures, 2010-2024

The evidence does not justify expecting a large directional edge from classic shapes. It does justify a
clean, small test of (a) levels and (b) post-confirmation volume and volatility, with shapes as a
secondary family. Design proposals, written to fit `catalogue.md` (P01-P06) and the project's L0 rules:

**Data and instruments**
- ZN first; ZF, TN, ZB, UB, TU as replication. Front contract, one-minute bars, never across a roll or a
  session break. Run detection on the **actual traded contract price**, not a back-adjusted series:
  back-adjustment moves round numbers and prior levels.
- Sessions: RTH 08:20-15:00 New York for the intraday book; daily patterns on RTH session bars (as in
  `grok/wave2.md`). Report Globex overnight separately.
- Split: follow PROCESS section 4 and `configs/holdouts.toml`. As of 2026-12-08 the shared seal is
  2025-01-01, so 2010-2024 is research data (for example development 2010-2017, validation 2018-2021,
  `recent` 2022-2024) and the one-time holdout is 2025 onward. Report by year to see decay. Note the
  regimes: zero-rate years 2010-15 and 2020-21 with compressed front-end volatility, and the 2022 selloff.
- Context: TA-SCAN wave 1 already screened catalogue P01-P06 with the rest of the technical catalogue,
  and batch 14 closed the TA lane for standalone sleeves (see `CLAUDE.md`). This review supports that
  call for shapes. The untested part is the level and volume work below, which is closer to a
  microstructure study than a chart rule.

**Bar sizes**
- 5, 15, 30, 60 minutes and daily, fixed in advance (as in the catalogue). The JKX "transfer across time
  scales" result supports testing the same definition at every bar size rather than tuning per size.

**Detection (two detectors, both causal)**
- Zigzag (Chang-Osler style). Cutoff in multiples of trailing bar-return sd or ATR(14), a fixed grid such
  as {1.5, 2, 3, 4}. A pivot exists only from the bar where price has moved the cutoff away from it.
  Patterns are dated at confirmation, never at the extreme.
- Kernel (LMW style). Rolling window of 38 bars with d = 3 bars lag, bandwidth 0.3 times the CV bandwidth
  as published (do not retune). Returns start at the close of the bar after the window ends.
- Replace LMW's percent tolerances (1.5%, 0.75%) with volatility-scaled ones, for example 0.5 x ATR of the
  bar size; 1.5% of a ZN price is many days of movement. Pre-register the scale; do not search it.
- Before any return test, compare pattern counts with simulated series (block bootstrap of returns and a
  GARCH null), as LMW and Chang-Osler did. A pattern that is no more frequent than in random series is
  not a market phenomenon.

**Confirmation and entry**
- Enter only on a bar close beyond the neckline or boundary (Bulkowski shows trading before confirmation
  fails 24-65% of the time). Fill at the close of the first minute after the bar (catalogue convention).
- Pre-register a second, opposite hypothesis: fade the confirmation bar, exit in 1-3 days or less. Osler
  found the post-break push reverses. Run both; they are two hypotheses, not a tuned choice.

**Volume**
- Use time-of-day adjusted volume: bar volume divided by the median volume of the same bar time over the
  prior 20 sessions. Treasury volume has strong clock effects (08:30, 10:00, auctions, 15:00 settlement),
  so raw volume would mostly find the clock.
- Test volume as an outcome (does confirmation predict abnormal volume, as in Osler?) and as a filter
  (breakout volume above 1.5x the time-of-day median), each fixed in advance.

**Levels (the strongest prior)**
- Candidate levels: round handles in the contract price (whole points and half points for ZN; check the
  tick ladder), prior RTH high and low, overnight high and low, prior-week high and low, and earlier
  bounce points.
- Bounce test as in Osler 2000: hit = within 1 tick; bounce = not beyond the level 15 and 30 minutes later.
  Benchmark: random levels drawn in the day's range, many draws, month-by-month counts. Report the excess
  bounce rate in percentage points.
- Cascade test as in Osler 2002: move over 15 minutes to 2 hours after crossing a round handle versus after
  crossing a random level.
- Split by volatility regime (Osler found the bounce effect in calm periods) and exclude release windows.

**Stops, targets and exits (fixed, not tuned)**
- Stop beyond the pattern's last extreme (right shoulder, second top) or 1 x ATR, whichever is nearer.
- Target 0.5 times the measured move (Bulkowski: the full measure is met about half the time).
- Time stop: 6 bars (catalogue P01-P06), and flat by 14:55. Also run the Chang-Osler endogenous exit as one
  pre-registered alternative.
- Report MFE and MAE per trade only as diagnostics, never as profit.

**Outcomes**
- Direction: signed return over 1, 3, 6 bars and to the exit.
- Volatility: absolute return and realized volatility over the next 6 bars, against matched non-pattern
  bars at the same time of day. LMW's lower post-pattern dispersion suggests this may be the more useful
  output (for sizing or as a regime input to the optimizer).
- Volume: time-of-day adjusted volume over the next bars.

**Benchmarks and incremental value**
- Must beat simple rules on the same bars (Chang-Osler: HS lost to moving averages). Regress pattern
  outcomes on controls: recent trend, short-term reversal, and where the close sits in its recent range
  (the JKX proxy). The pattern must add information beyond these.

**Statistics and costs**
- Count all variants (patterns x bar sizes x detectors x cutoffs x entry types). Use FDR or SPA across the
  whole set, not per pattern. Expect few trades per pattern; report counts and do not over-read a handful
  of trades (Chang-Osler had 20-33 per currency).
- Desk cost is about 0.03 bp of yield per order at 3k DV01, so cost is a low hurdle. Intraday FX pattern
  edges were about 1 bp of price per trade, which in ZN is a fraction of a tick. The binding constraint is
  statistical, not cost.
- Release windows: use the catalogue's "quiet" variant. Patterns that straddle 08:30, auctions or FOMC are
  news, not charts.

### 3.4 Known pitfalls

1. **Look-ahead from smoothing.** A centered kernel or moving average uses future prices. LMW avoid it with
   a lag d; the test must do the same and start returns after the window ends.
2. **Look-ahead from pivots.** A zigzag peak is known only after price falls by the cutoff. Dating the
   pattern at the peak, or entering on a neckline cross before the right shoulder is confirmed, uses
   future data (Chang-Osler handle this explicitly; Neftci's Markov-time point).
3. **Hindsight outcome measures.** Bulkowski's "ultimate high/low" and Ben Omrane-Van Oppens' "maximum
   profit" use the best later price. They overstate any tradable return.
4. **Selection by confirmation using future bars.** Keeping only patterns that "completed" or "met the
   target" conditions on the future. Define the sample at the decision time.
5. **Researcher choices in smoothing.** LMW set the bandwidth factor by eye; SWZ tried four bandwidths and
   several filters. Fix these before seeing results.
6. **Data snooping.** Many shapes, sizes, tolerances, exits and bar sizes multiply quickly (96
   configurations in one flag study). Older positive results mostly vanish under Reality Check, SPA or FDR
   (Park-Irwin 2010; Bajgrowicz-Scaillet 2012).
7. **Random walks make patterns.** Patterns appear in simulated series. Always compare with a matched
   simulated null that keeps volatility clustering.
8. **Percent tolerances.** Stock-based tolerances (1.5%, 3%) mean nothing for intraday Treasury bars. Scale
   to volatility.
9. **Drift bias.** Short signals in a rising market lose for reasons unrelated to the pattern (Osler 1998).
   Treasury futures rallied for most of 2010-2020 and sold off in 2022. Compare against drift and report
   tops and bottoms separately.
10. **Microstructure in level tests.** Bid-ask bounce and quote noise inflate "bounce" rates on tick data.
    Use mid prices or 1-minute bars, and a random-level null drawn from the same days.
11. **Back-adjusted futures.** Back-adjusted series move round numbers and prior levels. Detect levels on
    the traded contract.
12. **Volume seasonality.** Raw volume spikes are mostly the clock and the data calendar. Normalize by time
    of day.
13. **Small samples and dependence.** Few independent patterns, overlapping windows, and cross-contract
    correlation (ZN, ZF, ZB patterns are not independent events). Bootstrap by day or block.
14. **Decay.** Every long sample shows weaker results later: Park-Irwin futures, Bajgrowicz-Scaillet DJIA,
    Bulkowski by decade, Osler's faster reversal after 1977, Wong's bond futures. Test 2010-2024 by year.

---

## 4. Gaps in the evidence

- No peer-reviewed study of chart patterns or round-number levels on US Treasury futures was found,
  intraday or daily. Wong (2006) covers daily yields and bond futures trading systems only.
- No study of stop-loss clustering in Treasury futures order books was found. The FX order data (Osler)
  are from 1999-2000; whether ZN stops cluster at whole handles is an open, testable question.
- Not opened (UNVERIFIED): Osler and Chang (1995) scanned PDF; Osler (2003) Journal of Finance version;
  Park and Irwin (2010) market-level results; Kavajecz (2004) full text; Wang and Chan (2007); Dempster and
  Jones part 1 (channels); Neftci's empirical results; Bulkowski's book itself (only his site was read).
