# Fast screens and the technical-analysis scan

From 6 December 2026 new ideas first pass a fast screen (L0) on development data only
(2010-06 to 2018-12): net Newey-West t of at least 2, the same sign in two of three sub-periods,
gross at least three times the desk round trip, and enough trades for the validation window to
detect the development mean. Only a card that passes goes on to a full study with independent
implementations and a holdout. The cost is the desk's own (`desk-v1`) at USD 3k DV01 per order,
about 0.06 bp of yield for a round trip.

## The fourteen cards

| Card | What it trades | Net per trade (bp of yield) | Why it stopped |
|---|---|---|---|
| THR-1 | ZF against the bond flow when a 60/40 portfolio breaches its band early in the month | +3.05 (t 1.0, 4 trades) | too few events |
| WKD-1 | long ZN over long weekends and holidays | +0.54 (t 2.5, 419 nights) | an ordinary night earns the same; validation could not detect it |
| PEX-1 | fed funds futures after a weak equity month | -0.54 (13) | all four rules fail |
| CTA-1 | ZN when the CTA trend signal flips | +0.36 (t 0.9, 130) | t and power |
| CVX-1 | ZN after a new one-year yield high or low | +0.29 (t 0.2, 25) | t and power |
| RPV-1 | short ZN after a jump in realised volatility | +0.19 (t 0.1, 11) | t and power |
| FTQ-1 | short ZN the day after a flight-to-quality rally | +1.09 (t 0.9, 25) | t and power |
| CUST-1 | ZN after falls in foreign official custody holdings | +0.15 (t 0.1, 111) | t and power |
| THR-2 | 60/40 drift without a calendar reset | +0.64 (t 0.4, 19) | t and power |
| MOM-1 | the owner's quiet-hour EMA trend entry, 1-60 minutes | -0.068 (gross -0.014, 12,958 trades) | negative before costs |
| MOM-2 | the owner's quiet 30-minute range breakout | -0.084 (gross -0.030, 5,631) | negative before costs |
| LETF-1 | UB into the 16:00 leveraged-ETF rebalance on big days | -0.007 (gross +0.040, 71) | no edge, little power |
| PIN-1 | ZN pinned to the nearest option strike on Friday afternoons | -0.098 (39) | no pin |
| CSR-1 | fade the ZN calendar spread's residual | -0.179 (gross +0.024, 51) | no gross edge; listed spreads are stale outside the roll |

Two lessons came out of the cards. Rare events cannot reach power: a card with fewer than about
a hundred events needs an effect of several basis points to be seen at all. And price-only rules on
one-minute bars have no edge before costs, so trading more often only adds cost.

## TA-SCAN: every textbook technical rule

The owner asked for a systematic pass through technical analysis, from the beginner's books to the
advanced literature (map and sources: `research/lit/technical_analysis/README.md`). Wave 1 took 82
rules with their textbook default parameters (no tuning):

- trend following: moving-average crosses, MACD, Donchian and Turtle breakouts, Bollinger, Keltner,
  ADX, Parabolic SAR, Supertrend, Ichimoku, Aroon, KAMA and others;
- oscillators: RSI, Connors RSI(2), Stochastic, Williams %R, CCI, money flow, divergences;
- volatility: squeeze, NR7, inside bars, range expansion;
- session levels: opening-range breakouts, initial balance, prior-day and overnight high and low,
  floor pivots, VWAP and its bands, round numbers, the Market Profile 80% rule, the gap, Fibonacci;
- published intraday momentum (Gao et al. 2018; Baltussen et al. 2021), volume rules, Nison
  candlesticks, the Lo-Mamaysky-Wang chart patterns, multi-timeframe alignment and ES lead rules.

Each ran on 5, 15, 30 and 60-minute bars, with and without the owner's quiet-hours filter: 512
settings on each of ZN, ZF, TN, ZB and UB, 2,560 in all. Fills came one minute after the signal;
every position was flat by 14:55. Because so many settings were tried, the decision used
Romano-Wolf stepdown (family-wise error 5%), Hansen's SPA test and Benjamini-Hochberg (FDR 10%).
Claude and Codex implemented the scan independently.

**Result: nothing survives on any contract.** Romano-Wolf rejects no setting on any of the five
contracts in either implementation, the Benjamini-Hochberg set is empty, and SPA p-values for the
best setting are 0.76-1.00. The best ZN setting (a Lo-Mamaysky-Wang broadening pattern on 60-minute
bars) has a t of 1.8-2.0, about what the best of 512 random rules gives. Both implementations pick
the same best settings on ZN, ZF and ZB, and their gross maps agree to about 0.01 bp.

| Family | Mean gross per trade on ZN, by bar size (bp of yield; 5 / 15 / 30 / 60 minutes) |
|---|---|
| Trend following | -0.004 / +0.016 / -0.022 / -0.012 |
| Oscillators (fade) | +0.008 / -0.001 / +0.018 / +0.009 |
| Volatility | -0.012 / +0.008 / -0.006 / +0.015 |

The round trip is about 0.06 bp and a rule needs roughly 0.16 bp before costs to pass the
three-times rule. Almost every family, bar size and contract sits within +/-0.05 bp. The loose
shapes in the map (oscillator fades slightly positive on ZF, ZN and TN; trend slightly positive on
ZB and UB) do not survive the family test.

Wave 2 tests 45 setups that practitioners describe with fixed parameters and that wave 1 did not
cover (Crabel's opening range after narrow-range days, Raschke and Connors, Larry Williams, Taylor,
Market Profile day types, anchored VWAP from the 08:30 release, the London range, Camarilla
levels, and a published bond-futures intraday momentum rule), found by Grok on the web and on X
(`research/lit/technical_analysis/grok/wave2.md`). It was pre-registered on 7 December and
screened by two independent implementations. **Nothing passes on any contract.** Rules that enter
with stop orders lose about one tick of slippage on the stop, three to four times the round trip;
rules that enter at market, including the published bond intraday momentum rule, earn about zero
before costs. One rule (a three-day overlap, then the first-hour break) looked like t 9 in one
build: the review found the stop could sit on the winning side of the entry and fill at a price
better than the market; built correctly it loses 0.21 bp a trade on ZN. Together the two waves
tested 2,650 settings.

## Batches 15-17: slow sleeves on futures (7 December 2026)

When the target became a book of many weakly correlated sleeves, the screen moved to holds of one
day to four weeks, with a shared harness (`src/ustalpha/screen/`) whose positive control is the
month-end rule. A card now also needed to pass book admission: positive in development and
validation, development t of at least 1, not driven by its best days or one year, and correlation
below 0.3 with the month-end sleeve. Thirty-two cards were screened; none passed either test.

| Card | What it trades | Development t | Why it stopped |
|---|---|---|---|
| SLOPEMOM-1 | 2s10s curve momentum, 63 sessions | +2.37 | 23 trades; one period carries it; weak in validation |
| QTRBILL-1 | ZT long into quarter-end | +2.49 | it is the month-end effect again; flat in validation |
| OILCRV-1 | curve after oil shocks | +1.84 | 2015 is two thirds of it; flat in validation |
| FLYPCA-1 | PCA butterfly reversion | +1.47 | negative in validation |
| OSKEW-1 | option skew into the 5s30s curve | +1.37 | profit from five trades |
| LIBOIS-1 | funding stress into the front end | +1.08 | loses 10 bp a trade in validation |
| STIRCARRY-1 | carry on the SOFR/Eurodollar strip | +1.02 | one year is all of it |
| 25 others | macro trends, positioning (CFTC, dealers, custody), auctions, tax days, holidays, option volatility, put-call ratios, payroll reversals, FOMC curve moves, swap spreads, SOMA lending | -2.39 to +0.61 | no edge |

Batch files: `research/signals/L0/batch_2026-12-07_b15_slow.md`, `..._b16_sleeves.md`,
`..._b17_sleeves.md`. With batches 13-14 this closed the futures-only, public-information route and
moved the work to cash Treasuries: see [Cash Treasuries and the basis](cash.md).

## PAT-2: chart patterns traded as practitioners trade them (8 December 2026)

The owner's view was that patterns many traders use should create their own flows. An audit found
the earlier pattern tests unfair to practice: no confirmation of the neckline or boundary break,
tolerances that never bound on minute bars, no volume, no pattern stops or targets, many patterns
missing, and two builds that disagreed on trade counts by up to 16x. PAT-2 fixed that: 24 patterns
as written in practitioner sources (head-and-shoulders, double and triple tops, triangles,
rectangles, flags, pennants, wedges, broadening formations, cup-and-handle, saucers, channels, gaps,
islands, key-level breakouts, failed breakouts, swing-structure breaks), each traded both with and
against the breakout, on 5-minute to daily bars, plus Osler-style tests of round numbers and prior
highs and lows. Six independent builds; 2010-2018 to screen, 2019-2024 (never read by any pattern
rule) to decide.

| part | 2010-2018 | 2019-2024 |
|---|---|---|
| intraday patterns, 5-60 minutes (two builds) | no setting survives the family correction (0 of 192 on the 10-year) | the five best fail in both builds |
| multi-day patterns, 2 hours to daily (two builds) | 0 of 144 | the five best fail |
| round numbers and prior highs and lows (two builds) | price does not stop at them more often than at random prices; crossings bring more short-term volatility but no direction; breakout and failed-breakout rules lose before costs | fail |

Classic shapes are rare once a confirmed break is required (about 16 head-and-shoulders on 10-year
15-minute bars in nine years), and the level rules, which trade thousands of times, lose in both
directions. What patterns do mark is activity: volume after a confirmation is about 16% above
normal for the time of day and volatility a little higher, but the direction does not pay. The
owner's lower cost tier changes no verdict. One lead, found after the fact and not yet tested: when
a release breaks the prior session's low, the drop continues slightly more than after crossing a
random price, which fits stop-loss orders clustered under prior lows.

## Methods from practitioner channels (8 December 2026)

The owner asked for methods that traders share outside papers and books. Four scouts read public
pages without an account: video and podcast pages, open TradingView scripts, forums and newsletters,
and Chinese broker and futures-house research. They computed no returns. The 13 methods new to
this project were written as exact rules, registered before any test, and screened by two
independent builds (`research/signals/L0/batch_2026-12-08_b36_unconv_intraday.md`,
`..._b37_unconv_daily.md`; sources in `research/ideas/unconventional_2026-12-08/`).

| method (source) | 2010-2018 | 2019-2024 | verdict |
|---|---|---|---|
| tail-reversal shape two days in three, hold the next day (CICC) | -0.3 bp a trade | negative | rejected |
| the 10-year's swing break not confirmed by the 30-year bond future, fade it (TradingView "SMT") | -0.3 bp, t -7 | negative | rejected: over 80% of trades end at the stop |
| whole overnight session on one side of the settlement, fade back to it (TradingView) | -0.19 bp, t -2.7 | negative | rejected |
| prior settlement as an overnight level (Topstep video) | price does stop there about 5 points more often than at random prices (t 3-5) | same | rejected: the effect is too small to pay for a trade |
| volume burst at a regional session open, follow it for an hour (Crabel podcast) | -0.1 bp | negative | rejected |
| fair value gap retest, "ICT silver bullet" (TradingView) | -0.4 bp, t -8 | negative | rejected: over 80% of trades end at the stop |
| a release breaks the prior session's low, follow it (the PAT-2 lead) | -0.5 bp | +0.4 to +0.9 bp, t below 1 | rejected: about 8 trades a year, far short of the bar |
| net basis turning, used to time the outright future (Chinese futures houses) | +0.9 bp, t 1.9-2.0 | negative | rejected; part of the early edge was a 15:00 vs 15:30 clock gap |
| non-news opening volume shock held for days (Chinese brokers) | 1 event | 1 event | untestable: US volume shocks are almost all news days |
| price and open interest accelerating together; roll-spread pressure (Chinese brokers) | 22-40 events | sign flips | rejected, too few events |
| eight-day run then the first close back through the 5-day average (TradingView) | +0.9 bp, t 0.8 | one year carries it | rejected |
| trading days 10-12 of each month (newsletter seasonal) | +1.0 bp, t 1.2 | loses 2022-2024 | rejected |

| Treasury withheld-tax deposits as an early read of payrolls, held from the day before into the release (newsletter; new public data) | the signal does not anticipate the release-minute move (correlation -0.04) | the wrong way in 2019-2022 (-0.43, t -3.4, mostly the pandemic) | rejected |
| investment-grade bond supply days (SEC filings, new public data): sell Treasuries before pricing the next day, buy back after (Reuters and MNI rate-lock reports) | -0.2 bp, t -1.7 to -1.8 | about zero | rejected: supply days cluster (0.38 vs 0.21) but even on the day itself prices show no rate-lock footprint |

Most traders in these channels read the order book by eye, which needs depth data we hold only
from 2025. The structural stops that practitioner rules use pay the spread and slippage on most
trades. Of the three ideas that needed new free data, the tax-deposit file and the SEC filing index were
downloaded and tested (above); CFTC bank positions before 2025 are no longer on the CFTC site.

## Fed purchases and STRIPS on the 2011-2017 cash history (9 December 2026)

The owner's cash prices for 2011-2017 cover Operation Twist and QE3: 660 Fed bond purchase
operations with the amount bought of each bond. Two cash rules were read once on these years by two
independent builds (`research/signals/L0/batch_2026-12-09_b40_presample.md`).

| rule | 2011-2017 | verdict |
|---|---|---|
| after each Fed purchase, short the bonds it bought most and buy those it bought none of, for five days (the direction 2018-2022 suggested) | -0.15 bp an operation, t -4.4 to -4.7, negative in every year 2011-2014 | rejected |
| bonds being stripped into STRIPS against their same-maturity twin, monthly | about zero (-0.08 and +0.04 bp, t -0.2) | rejected |

During QE3 the bonds the Fed bought kept getting richer for weeks after each operation (about
+0.3 bp by day 20): the Fed held them, so their float shrank for good. In 2018-2022 the same bonds
cheapened after the operation instead. The sign depends on the policy regime, so neither direction
is a trading rule.

## Closing the gap scan (9 December 2026)

The last four untested ideas of the 7 December gap scan were screened by two independent builds each
(`research/signals/L0/batch_2026-12-09_b41_closure.md`). All four fail.

| idea | 2010-2018 | verdict |
|---|---|---|
| mortgage convexity hedging: after a large 10-year yield break, follow it to the next day | -1.2 to -1.3 bp a trade: breaks partly reverse | rejected |
| speeches by Fed governors other than the Chair: follow the first 15 minutes for the next 1.7 hours | -0.24 bp, t -1.5 to -2.1 | rejected: the speech is priced at once |
| one-sided one-second "drift bursts" in the 10-year and bond futures, faded | almost never fires (0 to 8 trades in 15 years) | closed: untestable as written |
| on CPI and payroll mornings, the part of the 2-year move not explained by the next Fed meeting, followed for half an hour | +0.03 to +0.09 bp, t under 0.5 | rejected: the 2019-2022 gain is 2022 alone |

## Breadth designs (9 December 2026)

Seven designs from idea round 42 were screened by two independent builds each
(`research/signals/L0/batch_2026-12-09_b42_breadth.md`, `..._b43_breadth2.md`).

| design | result | verdict |
|---|---|---|
| clock book: every public clock x window x futures instrument, chosen each year from earlier years | 2019-2024 Sharpe 1.04; unseen 2025-2026 1.25 | **forward candidate** (see the book page) |
| the same clock book with three times more clocks, instruments and windows | 2019-2024 Sharpe 0.81-0.85, below the original 1.04: the added cells are mostly noise and dilute the winners | rejected |
| the clock book run on cash spreads (on-the-run vs off-the-run, cash vs futures, cash curve) | 2014-2018 Sharpe 0.74-0.92, but 2019-2024 only 0.20-0.30 after cash costs | rejected |
| the clock book sized by recent volatility | better in 2013-2018, worse in 2019-2024 | rejected |
| an ensemble of 21 clock books with different settings | worse in both periods; the chosen setting is near the top | rejected |
| the clock machine on minute windows around the events | 2019-2024 Sharpe 0.30, no better than fake calendars | rejected |
| the same walk-forward machine on 19 market states (trend, volatility, stocks, VIX, oil, dollar, funding, positioning ...) | 2019-2024 Sharpe 0.90-1.06, uncorrelated with the clock book; unseen 2025-2026 only 0.11-0.54 (2025 flat or negative) | forward watch (weak) |
| TIPS at month-end against a nominal hedge | positive only in 2011-2020; the later gain is inflation accrual | rejected |
| seasoned bonds against the on-the-run at month-end | a level bet in the 2-year bucket, correlated with month-end | rejected |
| fade one contract's order-flow shock against its neighbours | real but 0.02-0.03 bp before costs, a quarter of the round trip | rejected |
| curve converging to its release-day beta, pooled | about zero before costs | rejected |
| auction concession as a curve fly, pooled | 2010-2018 t 0.3 | rejected |
| walk-forward ranking of the six futures contracts | Sharpe -0.35 to 0.15 | rejected |
| walk-forward model over 15 characteristics of individual bonds, long-short inside each maturity bucket | ranks bonds better than every placebo, but net Sharpe 0.37-0.48 | rejected (cost-bound; a possible input to a cash book) |

## Datasets we had barely used (10 December 2026)

Five cards built on data never used as signal inputs before, each meant to be uncorrelated with the
clock book (`research/signals/L0/batch_2026-12-09_b46_data.md`), two builds each. All five fail, and
all are indeed uncorrelated with it (|r| below 0.07).

| idea | 2010-2018 | verdict |
|---|---|---|
| offer-to-cover of the Fed's bond purchases, traded as a sector futures pair | about -0.1 bp a trade | rejected |
| reserve drain (Treasury cash balance plus reverse repo) → short fed funds futures | -0.8 bp, t -3.3 to -3.7 | rejected |
| dealers' repo financing growth → short the 10-year | about zero; the series is withheld in most weeks after 2013 | rejected |
| hawk/dove tone of the full text of Fed speeches | +0.2 to +0.6 bp, t under 1; negative after 2018 | rejected |
| Treasury settlement fails → on-the-run premium | below cash costs | rejected |

## Ideas from the AI advisers (10 December 2026)

After we told every AI adviser where the research stands, Gemini Deep Research proposed ways to get
more from the data we hold. The top four, plus a continuous version of one of them, were screened by
two independent builds each (`research/signals/L0/batch_2026-12-10_b49_advisers.md`,
`..._b49b_rebaldr.md`). All five fail; both builds agree on each.

| idea | result | verdict |
|---|---|---|
| clock book with shrinkage (keep every cell of a clock, weighted by its shrunk evidence, instead of the single best cell) | 2013-2018 Sharpe 0.45, 2019-2024 0.72, both below the original book (0.58, 1.04): about 20 overlapping cells per clock dilute the risk | rejected |
| the bond-characteristics model traded slowly (move 10% a day towards a smoothed target) | turnover falls five to ten times and it survives double costs, but the edge before costs falls too: 2019-2024 net Sharpe 0.33-0.44 | rejected (the signal, not the cost, is the limit) |
| 60/40 rebalancing: trade the 10-year after the equity weight drifts 1.5-2.5% from target | positive in all three periods (+1 to +5 bp a trade, 20-30 times the cost) but only about seven trades a year, t about 1 | rejected (too rare to prove) |
| the same, continuously (position in proportion to the drift every day) | about 1,800 trading days, but the edge per day is tiny: t about 1, 2023-2024 flat or negative | rejected |
| sign of the shock after FOMC statements and Chair speeches (rates and equities moving opposite = a pure policy shock) | positive before 2023, negative in 2023-2024; the hawkish leg loses | rejected |

The remaining three adviser ideas (`research/signals/L0/batch_2026-12-10_b50_advisers2.md`) also fail,
both builds agreeing:

| idea | result | verdict |
|---|---|---|
| governors' speeches aligned with the Chair's latest text: follow the rate move; not aligned: fade it | +0.1 to +0.9 bp a trade, t at most 1.2; the alignment score does not separate follow from fade | rejected |
| Treasury variance risk premium (implied minus forecast realised variance) → long the 10-year weekly | negative in 2012-2018, positive only in 2023-2024 | rejected |
| SOFR futures slope against the Treasury forward slope after convexity, fade extremes | loses in 2010-2018 and 2019-2022; only 2023 positive | rejected |

## Price-rule events, the predictable FOMC surprise, options expiry (10 December 2026)

Auto research round 51 (`research/signals/L0/batch_2026-12-10_b51_ruleflows.md`); all three fail,
both builds agreeing.

| idea | result | verdict |
|---|---|---|
| the clock machine run on price-rule events (trend-follower signal flips, breakouts, volatility-band crossings) | 2014-2018 Sharpe 0.59-0.68, 2019-2024 about zero, no better than shifted placebos | rejected |
| fade the FOMC surprise predicted by stock and commodity moves since the last meeting (Bauer and Swanson) | works in the paper's own years (2012-2018), reverses in 2019-2022 | rejected |
| Treasury options expiry as an extra clock | never strong enough in training to be chosen; the book is unchanged | rejected |

## Reaction-signed clocks, month-end intraday slots, quiet-minute fills (10 December 2026)

Auto research round 52 (`research/signals/L0/batch_2026-12-10_b52_reaction.md`); all three fail,
both builds agreeing.

| idea | result | verdict |
|---|---|---|
| the clock machine with each position signed by the market's first five-minute reaction (follow or fade chosen per clock); arm: the stock-bond joint reaction as a news-type label | 2019-2024 Sharpe 0.05 (arm -0.42), no better than shuffled reaction signs; adding it to the clock book lowers the book | rejected |
| month-end and quarter-end days split into five intraday slots inside the clock machine | slots were eligible every year but never beat the whole-day windows; the book is unchanged. Most month-end gain sits in the three days before month-end, not in one hour | rejected |
| fill the clock book's release legs five minutes away from the release minute | keeps the gross but adds under 0.02 Sharpe. Quotes show the spread stays one tick at the release minute and only depth thins, so the release-minute cost risk was overstated | rejected |

## Intraday forecast with optimal trading (10 December 2026)

A deep search (`research/STRATEGY_2026-12-10.md`) found that the intraday forecast INTRA-1 failed partly because
of its trading rule (trade only the strongest tenth of signals, pay a full round trip each time). Holding the
same forecast as a smoothly adjusted position would have kept most of its gross on the years that chose the
model. Batch 53 (`research/signals/L0/batch_2026-12-10_b53_intragp.md`) first asked whether the forecast is
still good enough for any rule: it needs a rank correlation (IC) of about 0.020 with the next 30 minutes in both
2014-2018 and 2023-2024. Both builds say no.

| forecast | IC 2014-2018 | IC 2019-2022 | IC 2023-2024 | verdict |
|---|---|---|---|---|
| blend of three models (two builds) | 0.013-0.019 | 0.021-0.027 | 0.011-0.014 | rejected before any money was computed |
| gradient-boosting model alone | 0.032-0.033 | 0.026-0.027 | 0.014-0.015 | below the bar in 2023-2024 |

The same search tested the order book on one disclosed month (December 2025): the imbalance between bid and
offer queues predicts the next 10-60 seconds strongly, but the predicted move is a fraction of a tick, less
than the cost of crossing the spread. It belongs in execution, not in a sleeve.

## Treasury ETF flows and the ECB clock (10 December 2026)

The owner approved downloading free public data: daily shares outstanding of 13 Treasury ETFs (iShares, SPDR,
ProShares) and the ECB's decision calendar. Free month-end index-extension histories do not exist (Bloomberg
Terminal only). Batch 54 (`research/signals/L0/batch_2026-12-10_b54_etfecb.md`); both ideas fail, both builds
agreeing.

| idea | result | verdict |
|---|---|---|
| the clock machine run on large daily ETF creations and redemptions (long, medium and short maturities) | no flow cell was strong enough to hold in 2019-2024; the two held in 2013-2018 lost. Medium-maturity flows mildly follow past prices | rejected |
| the ECB decision as an extra clock | never strong enough in training to be chosen; the book is unchanged | rejected |

## Calendar audit of the held book (10 December 2026)

Round 55 tried three new lenses. A slow-factor machine (carry, momentum and value held for weeks to
months) and clocks of other markets (mortgage settlement days, equity option expiries, futures
delivery days) were not screened: the first repeats machines already rejected and cannot be detected in
six years, and every forced flow from the second lands on days the book already holds. The third lens,
a forensic audit, found real calendar errors. Batch 55
(`research/signals/L0/batch_2026-12-10_b55_repair.md`) re-ran both affected studies with the errors
fixed; two builds each, all agreeing.

| study | errors fixed | result | verdict |
|---|---|---|---|
| the held clock book (CLOCKWF-1) | four days missing from the price data; new 2-, 3- and 5-year notes filed as 7- or 10-year auctions, and three test auctions; Conference Board December and ISM January dates | Sharpe 2013-2018 0.58 to 0.42; 2019-2024 1.04 to 0.86 (still above 199 of 200 fake calendars); 2025-2026 1.25 to 1.20 | kept (pre-registered bar 0.70); 0.86 is now the honest 2019-2024 figure; the forward book uses the repaired calendars |
| short the on-the-run note before a new issue (OTRPRE-1, closed at t 1.96 against 2.0) | the same reopening error in its definition of a new issue | the fix lowers both builds (2.15 to 2.14, 1.96 to 1.88) | stays closed |

## What the screens say

Bars alone carry no tradable information for Treasury futures at 5 to 60 minutes. That agrees with
the literature: technical rules that looked profitable in older data rarely survive corrections
for data snooping, and Treasury futures are among the most liquid and most automated markets.
The next step is not more bar rules but more information per trade: see
[where we go next](next.md).
