# US Treasury return-predictability catalogue (Gemini Deep Research #6, unverified)

Source: Gemini Deep Research "US Treasury Return Predictability Catalogue" (Gemini app, Neon High,
2026-12-01), asked for every documented effect, successful and failed, for the textbook. Transcribed
and shortened from Gemini's one-line list: effect | instrument | horizon and timing (ET) | reported
size | sample | survives after 2015 | source. **All numbers and citations are Gemini's and
unverified.** "ohlcv.io" is a blog. bp = basis point of yield unless "return bp" (price).

## Calendar and scheduled flows
1. Month-end index extension | 2/5/10-year cash, ZT-UB | buy close T−3..T−1, exit month-end close |
   +20-25 return bp a month on the 10-year (about 2.5-3.1 bp, t 2.7-3.0) | 1990-2019 cash, 2010-2026
   futures | yes | Hartley and Schwarz 2019
2. Quarter-end premium | 2/5/10-year cash | same, quarter-ends | smaller than other month-ends |
   1990-2018 | no | Hartley and Schwarz 2019
3. 60/40 intra-month threshold rebalancing | ZN | enter after the close when a simulated 60/40
   drifts about 2%; exit next close (reverts over 2 weeks) | +4 return bp per 1-SD signal (about
   0.57-0.62 bp) | 1997-2023 | yes | Harvey, Mazzoleni and Melone 2025
4. 60/40 month-end calendar rebalancing | ZN | last 4-5 days on trailing drift, exit next close |
   +2 return bp per 1 SD (about 0.29 bp; too small net of costs) | 1997-2023 | no | same
5. Multi-day auction cycle | cash 2-30y, ZT-UB | short T−6..T−1, long T−1..T+4 at 15:00 | 4.85 bp
   2-year swing (orig.); 1.04-2.50 bp after 2015 cash; futures outside month-end t −0.4 to 1.3 |
   1980-2026 | no | Lou, Yan and Zhang 2013
6. Pre-refunding-announcement drift | 5/10/30-year cash, ETFs | buy 07:30 on the day before the
   Monday 08:30 announcement, exit 17:00 | about 1.4-1.8 bp (10y +12.6 return bp, t 3.32) |
   1991-2023 | yes | Wang and Zhao 2025
7. Mid-month coupon and redemption reinvestment | cash 2-30y | into the 15th of Feb/May/Aug/Nov |
   unreported in bp | 1990-2020 | unknown | Fleming, Nguyen and Rosenberg 2024
8. Quarterly roll directional pressure | futures calendar spreads | sell nearby-minus-deferred about
   2 weeks before first notice | unreported, untested | unknown | CME; TBAC 2024
9. Tax dates and Treasury General Account reserve drains | SR1, repo, bills | into Apr/Jun/Sep/Dec 15
   | episodic (Sep 2019 spike) | 2015-2026 | unknown | Anbil, Anderson and Senyuz 2020
10. Turn-of-month bill maturity kink | bills | short bills maturing in the month's last week |
    −1.0 bp | 1985-1991 | unknown | Park and Reinganum 1986; Simon 1994
11. Japanese fiscal year-end flows | 5/10-year cash, USD/JPY swaps | late March / early April |
    no seasonal bp reported | 1994-2026 | unknown | Beltran et al. 2013; Du and Huber 2026
28. Day of week (negative Monday, positive Tuesday) | futures, cash | 1 day | significant before
    1982-84 only | no | Johnston, Kracaw and McConnell 1991

## Monetary policy (FOMC and the Fed)
12. 24-hour pre-FOMC drift | cash, ZN/ZB | 14:00 day −1 -> 13:45 day 0 | about 0 in Treasuries |
    1994-2018 | no | Lucca and Moench 2015
13. Day −1 pre-FOMC drift in the long end | 10y cash, ZN | 16:00 day −2 -> 16:00 day −1 | −0.81 bp
    yield (t 2.42; −1.61 when unemployment attention is high) | 1989-2022 | yes | Pan and Peng 2025
14. Three-day FOMC-window yield decline | 10y cash (G10) | day −1 -> day +1 | about −2.2 to −2.5 bp
    a meeting before 2012; under 0.5% cumulative 2012-2024 | no | Hillenbrand 2025; Hofmann, Li and
    Wu 2026
15. Post-FOMC target-change drift | 2-30y cash | short at the close after a hawkish surprise, hold
    20-50 days | +1.7-2.4 bp per 1 bp shock (sign flipped 2010-2021) | 1982-2021 | no | Brooks, Katz
    and Lustig 2019; Adrian et al. 2024
16. FOMC even-week cycle | 10y cash, ZQ | weeks 0, 2, 4, 6 | 0 in 10-year Treasuries | 1994-2016 |
    no | Cieslak, Morse and Vissing-Jorgensen 2019
20. Fed speeches, minutes, projections, political jawboning | ZT/ZF/ZN, ZQ, SR1 | around events | 0
    unconditional drift; about −1.0 bp in near STIR per dovish jawboning | 1988-2023 | no | Swanson
    and Jayawickrema 2024; Morse and Vissing-Jorgensen 2021
23. QE/QT announcement reversal fade | 1-30y | days to weeks | QT +5.8-7.6 bp persistent; no
    reliable fade | 2014-2023 | no | Du, Forbes and Luzzetti 2024; Bernanke 2020
24. QE reverse-auction cheap-CUSIP offering | off-the-run cash | intraday | about 0.09 bp (dealers
    only) | 2010-2020 | no | Song and Zhu 2018; Tsujimoto 2023

## Macro releases
17. Announcement-day bond premium (payrolls, CPI, PPI) | 5-30y cash vs bills | close before ->
    close of release day | +3.0-5.7 return bp (about 0.35-0.70 bp) | 1961-2013 | no | Jones, Lamont
    and Lumsdaine 1998; Savor and Wilson 2013
18. Pre-release informed drift | ZN (ZB) | 30 minutes before 08:30/10:00 releases | about 50% of the
    move; slope t −7.25 | 2003-2014 | no | Kurov, Sancetta, Strasser and Wolfe 2016/2019
19. Post-08:30 overreaction or drift | ZT/ZF/ZN, cash | 08:31-08:35 -> intraday or close | about 0
    (price adjusts within 5 minutes) | 1991-2019 | no | Fleming and Remolona 1999; Foucault et al.
    2019

## Auctions, cash supply and relative value
21. Intraday auction V-shape | cash 2-30y, ZT-UB | short 10:00-10:30, long about 13:01, exit 16:00 |
    0.68-1.19 bp cash; futures gross 0.5-0.8 bp (t 2.0-3.4), net −0.1 to +4.2 price bp; UB −5.2
    after 2020 | 1991-2026 | no | Fleming, Liu and Nguyen 2026; ohlcv.io 2026
22. Buyback eligible-CUSIP listing effect | off-the-run cash | 11:00 list -> 13:40-14:00 operation |
    −2.4 to −2.9 bp listed compression (t −7.5); bucket +0.96 bp | 2024-2026 | yes | Zhou 2025;
    Cabossioras, Selgrad and Wiegand 2026
44. Spline rich-cheap CUSIP mean reversion | off-the-run cash | days to weeks | significant (exact
    bp paywalled) | 1990-2015 | yes | Hu, Pan and Wang 2013; Nielsen and Pungaliya 2017
45. TIPS-Treasury and FRN mispricing | TIPS + inflation swaps, FRNs | weeks | TIPS-nominal about 54.5
    bp; FRN 5.9-9.8 bp | 2004-2018 | yes | Fleckenstein, Longstaff and Lustig 2014
46. Bill moneyness kink and roll-down | 4-13 week bills | 2-12 weeks | 4-week −40 bp, 1-week −60 bp vs
    curve | 1983-2016 | yes | Greenwood, Hanson and Stein 2015
47. Debt-ceiling X-date bill kink | bills vs OIS | 1-6 weeks, episodic | +12.8-139 bp across 9
    episodes | 2011-2023 | yes | Cassidy and Mirani 2024
48. On-the-run bill discount and 26-week reopening | bills | 4 weeks | −1.7 to −3.5 bp, but about 60
    bp special repo kills the short leg | 2010-2025 | no | Gao 2026
52. On-the-run / off-the-run bond convergence | 10/30y cash, repo-funded | 1-6 months | gross 12 -> 3
    bp, net about 0 after special repo carry | 1995-2020 | no | Krishnamurthy 2002; D'Amico and
    Pancost 2022
56. Repo specialness pass-through | cash on/off-the-run | weeks to 3 months | +0.4 bp per 1 bp
    predicted scarcity | 2009-2025 | yes | D'Amico, Fan and Kitsul 2014

## Futures basis, delivery and roll
49. Cash-futures basis trade | CTD notes vs ZT/ZF/ZN | weeks to delivery | about 50-59 bp a year
    unlevered; March 2020 losses | 1991-2026 | yes | Fleckenstein and Longstaff 2020; Barth and Kahn
    2025
50. Delivery options (CTD switch, wild card) | ZB/UB/ZN | days to 3 months | no systematic mispricing
    after 2015 (re-awakened above 5% yields in 2023) | unknown | Hemler 1990; TBAC 2024
51. Calendar spread vs special repo | futures calendars | days to 3 weeks before the roll | untested
    publicly | unknown | Bear Stearns 2006; CME
53. CFTC positioning contrarian | futures | 1-4 weeks after the Friday report | 0 (asset-manager vs
    leveraged-fund R² 0.92 after 2015 because of basis trades) | 2006-2024 | no | TBAC 2024; Glicoes
    et al. 2024

## Order flow, intraday sessions and momentum
25. Overnight vs daytime returns | ZT-UB | day 09:30-16:00 vs night | ZB day +1.2 return bp (t 2.0),
    night −0.3 | 1992-2016 | no | Hendershott, Livdan and Rösch 2020
26. Tokyo and London session overshoot | cash | fade into the New York open | 0 | 1994 | no | Fleming
    1997
27. 15:00 settlement vs 16:00 cash close | cash, futures | 14:55-15:05 or 15:55-16:05 on month-ends |
    20.4% of month-end cash volume now 15:55-16:05; no directional bp | 2016-2025 | unknown | Dyer,
    Fleming and Shachar 2026
36. Last-half-hour intraday momentum | sovereign futures incl. ZT-ZB | enter 30 minutes before the
    15:00 settle in the direction of the day | beta 1.90 (t 5.97), about 0.10 bp; weaker 2000-2020 |
    1974-2020 | no | Baltussen, Da, Lammers and Martens 2021
37. Short-term reversal (1-5 days) | cash, ZT-ZB | fade 1-5 day moves | 0 or negative (flow impact is
    permanent) | 1960-2019 | no | Fleming and Mizrach 2009; Lewellen 2025
54. Primary dealer inventory absorption | cash | 1 week after inventory builds (public with 8-day
    lag) | positive, eroded after the crisis | 1990-2020 | no | Fleming, Nguyen and Rosenberg 2024
55. Multi-day interdealer order-flow imbalance | BrokerTec cash, ZF/ZN | 1-5 days | 0 lagged
    (contemporaneous R² up to 26%) | 2001-2025 | no | Brandt and Kavajecz 2004; Mixon and Tuzun 2018

## Cross-asset
29. Equity-to-bond time-series momentum | 10y and G10 bonds, ZN | 1 month, short bonds after strong
    S&P 500 | +45% portfolio Sharpe lift (US alone unreported) | 1980-2016 | unknown | Pitkäjärvi,
    Suominen and Vaittinen 2020
30. Stock-bond correlation regime filter | ZN, ES | conditioning filter | safety days ρ −0.63, risk
    days +0.19 (yield beta triples) | 2004-2025 | yes | Hu, Jin and Pan 2025
31. US-foreign yield-spread lead | 10y cash, ZN | weekly | −2 to −5 bp per +100 bp spread (t
    2.9-4.7) | 2000-2019 | yes | Kim and Ochoa 2021
32. FX cross-currency basis and dollar safe haven | cash, ZN vs USD/JPY, EUR/USD swaps | 1 day to 1
    week | unreported lagged return | 2015-2026 | unknown | Du, Hébert and Li 2023; Torul 2026
33. Oil supply shocks | TIPS breakevens, ZF/ZN | after OPEC news | untested lagged rule | unknown |
    Känzig 2021
35. Credit (CDX) leading Treasuries | ZN/ZB | 1 day to 2 weeks | 0 (causality runs from Treasuries
    to credit) | 1998-2024 | no | Morris, Neal and Rolph 1998; Gadgil 2024
60. Equity crash probability (S&P options) predicting Treasury returns | 1-10y, ZN | 1 month |
    significant (p < 0.01; size not given) | 1996-2024 | unknown | Zhang 2026

## Slow factors and risk premia (monthly and longer)
34. Swap-spread arbitrage and dealer inventory | 10/30y swap spreads | 1-3 months | 30-year R²
    13.2% | 1988-2018 | yes | Hanson, Malkhozov and Venter 2023
38. One-month front-end momentum | 1-5y cash, ZT/ZF | 1 month | 2-year about 8.5 bp a month (Sharpe
    0.82) | 1971-2019 | yes | Sihvonen 2024
39. 12-month time-series momentum | ZT-ZB | monthly | pooled t 4.34 fails a bootstrap check; only
    the 2-year significant out of sample | 1985-2015 | no | Moskowitz, Ooi and Pedersen 2012; Huang
    et al. 2020
40. Curve carry and roll-down | 1-10y cash, ZT-ZB | monthly, duration-neutral | +48 bp a year carry
    (Sharpe 0.78) | 1971-2014 | yes | Koijen, Moskowitz, Pedersen and Vrugt 2018
41. Fed funds / SOFR futures risk premium | ZQ, SR3 | 1-6 months | +3-5 bp a month | 1981-2005 | no
    | Piazzesi and Swanson 2008
42. Cochrane-Piazzesi forward-rate factor | 2-5y vs bills | 1 month to 1 year | in-sample R² over 30%;
    no real-time out-of-sample alpha | 1964-2017 | no | Cochrane and Piazzesi 2005; Thornton and
    Valente 2012
43. Curve and butterfly factor-neutral arbitrage | ICS flies, swaps | days to 1 month | fixed-income
    arbitrage +40-70 return bp a month (Sharpe 0.72) | 1988-2021 | yes | Duarte, Longstaff and Yu
    2007
57. Bond variance risk premium | 5/10/30y options | 1 month, sell variance | strongly negative
    premium (>99% of 10-year months) | 1991-2014 | unknown | Choi, Mueller and Vedolin 2017
58. Option-implied yield skewness | 1-10y, ZN (ZN options) | 1-3 months | coefficient −0.34 (t −2.83);
    1-day skew fails costs | 1990-2021 | yes | Bauer and Chernov 2024
59. Volatility-managed bond portfolios | Treasuries, futures | monthly | 0 out-of-sample gain | 1926-2026
    | no | Moreira and Muir 2017; Cederburg et al. 2020

## Claude's reading

**The scoreboard.** Of 60 effects, Gemini marks 19 as surviving after 2015, 25 as not, and 16 as
unknown. Almost all the survivors are (a) scheduled flows measured in days (month-end, 60/40
rebalancing, pre-refunding, pre-FOMC day −1), (b) cash-market relative value that needs repo,
CUSIP-level data and balance sheet (basis, buybacks, bills, TIPS, specials), or (c) monthly risk
premia (carry, front-end momentum, skewness, swap spreads). **No intraday effect survives** after
2015 in this catalogue: the 08:30 drifts (18, 19), the intraday auction V-shape (21), last-half-hour
momentum (36), the session effects (25, 26) and short-term reversal (37) are all marked "no".

**Our own studies line up with it:**
- GK-112 (fade the first minute after 08:30) rejected: catalogue 18-19 "no".
- AUC-1 (auction price pressure) watch, with the 1.4-cost version not surviving: catalogue 5 and 21
  "no" for futures.
- EOM-1 (month-end) watch, positive but smaller holdout: catalogue 1 "yes", 2 "no".
- FOMC-1 H1 validated thin: catalogue 13 "yes" (day −1), 12 and 14 "no".
- ZQ-1 (Fed funds futures premium) rejected: catalogue 41 "no".
- SEAS-1 (momentum into the 15:00 settlement) rejected on its holdout: catalogue 36 "no".
- OFI-1 (order flow): minute-level flow has no next-minute edge, which agrees with 55
  (contemporaneous only). Our thin OFI-1b lead (fading strip-wide extremes) is not in the catalogue.
- REF-1 (pre-refunding): Gemini says 6 "yes"; our Grok and Gemini round-1 studies find its gain sits
  on month-end days. A conflict to resolve in REF-1's review.

**What this means for the owner's target (about 1 bp a day, Sharpe 2-3):** the published record
offers no intraday futures anomaly that survives recent data and costs. The realistic sources are
(i) many slow sleeves of 0.3-3 bp a trade combined (month-end, 60/40 rebalancing, FOMC day −1,
refunding, carry, front-end momentum, skewness), and (ii) intraday edges that are not published:
the desk's own execution advantage and order-book signals (OFI-1-type), which must be found in our
own data. COMBO-1 has to be built mostly from (i).

**New to test** (in order of data we hold): 60/40 rebalancing signal (3, 4; S&P 500 and ZN daily),
option-implied skewness (58; needs ZN options), front-end momentum and curve carry (38, 40; monthly,
slow book), stock-bond correlation regime as a conditioner (30) for every intraday signal.

**Citations to check first:** Harvey, Mazzoleni and Melone 2025; Wang and Zhao 2025; Pan and Peng
2025; Dyer, Fleming and Shachar 2026; Fleming, Liu and Nguyen 2026; Zhang 2026; Torul 2026.
