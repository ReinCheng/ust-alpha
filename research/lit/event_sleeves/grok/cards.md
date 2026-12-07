# Event-sleeve cards (Grok, 2026-12-07)

Scope: eight intraday sleeves from `research/STRATEGY_2026-12-07.md` sections 2–5. The book is flat by the 15:00 New York futures settlement. The desk round trip is about 0.06 yield bp, so a trade needs about 0.18 yield bp of expected move (three times the round trip) before it is worth taking. Rejected cousins, from `research/CONCLUSIONS.md`, are named on each card. A card that repeats one of those rules is not a new test.

Units: "yield bp" is a basis point of yield. "price bp" is a basis point of price return. They are not the same. A 10-year note has a modified duration of roughly 7 to 8, so 1 price bp is on the order of 0.13 yield bp. That conversion is a scale check, not a pricing formula.

## How the minimum detectable effect is computed

For a one-sided 5 percent test with 80 percent power, the smallest mean a sample can see is

`MDE = 2.49 * s / sqrt(N)`,

where 2.49 is 1.645 + 0.842. The mean that would print a t-statistic of 2 is `2 * s / sqrt(N)`. `N` is the event count in the window named beside it, not events per year.

The brief's volatility assumptions, used unless a source gives a better figure for that window:

- 30-minute ZN standard deviation after an 08:30 release: 2.0 yield bp.
- 30-minute ZN standard deviation after an auction: 1.5 yield bp.
- Other 30-minute event windows: 2.0 yield bp.

The 2.0 bp figure is a lower bound for FOMC windows. Acosta, Ajello, Bauer, Loria and Miranda-Agrippino (2026) report press-conference policy-surprise volatility above 4 bp since March 2022. That 4 bp is a funds-futures factor, not a ZN yield standard deviation, so it is not substituted into the formula. If the true ZN standard deviation is larger than 2.0, every FOMC MDE below is too small.

Sample length for the full-history rows is 2010–2025 (16 years) unless the event did not exist for all of those years. A development half is about eight years. A rule whose development MDE sits above 0.18 yield bp cannot clear the cost bar inside a normal first window.

Auction count used below, from TreasuryDirect's current financing pattern: monthly 2-, 3-, 5-, 7-, 10-, 20- and 30-year nominal auctions are 84 a year once the 20-year exists (May 2020), and 72 a year before that. TIPS add about 12 auctions a year. The strategy's "about 130" is higher than this calendar. Bills are 11:30 and are out. Rows below use about 1,200 nominal coupon auctions over 2010–2025 (about 75 a year), which matches a 5- to 30-year universe of the kind AUC-1 used (386 auctions in 2010–2018).

## AUC-3. Post-auction drift signed by the first minute

**Mechanism.** Primary dealers who are awarded paper they did not want sell it in the secondary market after a weak auction, so a tail (stop-out yield above the when-issued yield) is argued to keep cheapening the auctioned sector through the afternoon. A stop-through is argued to do the opposite. The price would fail to jump to the full afternoon level at 13:00 if end investors move slowly or if dealers shed inventory in pieces. That continuation story is a different mechanism from the published auction cycle, which is an inventory concession *before* the auction and a reversal *after* the result.

**What is different from a rejected rule.** AUC-1 shorted the auctioned future from 10:00 to 12:59 and bought it from 13:05 to 16:05, with no tail filter. Development gross was +0.441 yield bp (t 3.02, 386 auctions), the post leg +0.272; validation net was −0.094 (t −0.51). AUC-1b's post-July-2024 holdout was rejected. AUC-3 is one leg, entered after the result, and signed by the first-minute futures move, with a dealer-award filter. It is still the same auctions and the same afternoon.

**Best evidence.** Fleming, Liu and Nguyen, Federal Reserve Bank of New York Staff Report 1188, March 2026, revised October 2026 (https://doi.org/10.59576/sr.1188, PDF https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr1188.pdf). BrokerTec and GovPX on-the-run cash, 1991–2024. Yields rise in the 180 minutes before the competitive close and fall in the 180 minutes after the result. They start the post window the minute *after* the result so the information jump is excluded. Full-sample six-hour inverted V is 0.7 to 1.2 yield bp. Pre-auction run-up is 0.36 to 0.63 yield bp for most maturities. Post-auction reversal is −0.32 to −0.75 yield bp for most maturities, and about zero for the 30-year. Post-2015 pressure is less than half the earlier magnitudes. Control days are about zero. Net order flow is selling before and buying after.

Somogyi, Wallen and Xu, "What Treasury Auctions Reveal About Investor Demand," SSRN 5025427, 18 November 2024, revised 15 April 2026 (https://papers.ssrn.com/sol3/papers.cfm?abstract_id=5025427). From bidding data, 1992–2010 demand was about 2 yield bp per 1 percent of same-tenor supply; since 2010 bidders demand about 10 yield bp per 1 percent. Secondary-market long-term yields fell 1.6 to 1.8 bp at auctions before 2010, concentrated in strong-demand auctions. After 2010, yields no longer fall at auctions.

The same authors' FRBSF slides, "Treasury Auctions and Long-Term Bond Yields" (https://www.frbsf.org/wp-content/uploads/Somogyi-Slides.pdf), report a 3-day window around long-term auctions in which US yields fall 1.04 bp (t about 2.5) and say much of the decline is on the second day after the auction, not in the first hour. I could not confirm that the slides and the SSRN draft are one paper. Both say the same qualitative thing for a desk that wants an afternoon continuation: the measured post-auction path is a small yield decline, and the post-2010 secondary-market version of it is gone.

Lou, Yan and Zhang, "Anticipated and Repeated Shocks in Liquid Markets," *Review of Financial Studies* 26(8), 2013, 1891–1912 (https://doi.org/10.1093/rfs/hht034). Cash notes, 1980–2008. The 5-day pre-auction price return minus the 5-day post-auction price return is −8.89 price bp for the 2-year (t 2.93), −22.54 for the 5-year (t 3.67) and −23.84 for the 10-year (t 1.78). Multi-day, and in price bp. Fleming, Liu and Nguyen say their six-hour window is about a quarter of the 10-day effect (about 2 to 5 yield bp over 10 days in their own daily check).

**Effect I could not find.** A published sample of the next 30 to 120 minutes of Treasury futures signed by the first-minute reaction or by the tail. Practitioner pages describe the tail and then stop. Traders MBA (https://traders.mba/education/treasury-auction-tail-when-issued-yield-demand/, 14 November 2026) says neither a tail nor a stop-through "proves whether the next day's Treasury market will rally, sell off or reverse." Grade E: a definition, not a measurement. James Lavish records ugly auctions as they print, not the afternoon path: a 3.1 bp 30-year tail on 8 August 2024 (https://x.com/jameslavish/status/1821605943752454290) and a 3.3 bp 20-year tail, "largest on record," on 21 February 2024 (https://x.com/jameslavish/status/1760414787274731622). Grade C as a description of the print. Neil Sethi grades a 0.3 bp 2-year stop-through on 23 November 2026 and does not forecast the next hour (https://x.com/neilsethinew/status/2125167555480330467).

**Events a year.** About 75 nominal coupon auctions in a 5- to 30-year map, about 96 if every 2-, 3- and TIPS auction at 13:00 is included. A dealer-share filter at the development median keeps about half.

**MDE, auction sd 1.5 yield bp.**

| Window | N | Mean at t = 2 | 80 percent MDE |
|---|---:|---:|---:|
| All nominal, 2010–2025 | 1,200 | 0.087 | 0.108 |
| Development half | 600 | 0.122 | 0.153 |
| Dealer-share filter, development half | 300 | 0.173 | 0.216 |
| 10-year only, full sample | 192 | 0.217 | 0.269 |

Pooled, the sample can see 0.18 yield bp. The filtered development window and a 10-year-only rule cannot. AUC-1's own development post leg (+0.272 gross) was above this MDE and still failed the desk's cost out of sample.

**Does it clear 0.18 yield bp?** The unconditional post-result reversal of 0.32 to 0.75 yield bp over 180 minutes does, in the 1991–2014 cash sample, and does not in this desk's validation. A continuation signed by the first minute fights that reversal whenever the auction tails, because the average post-result move is a yield decline. The plausible net edge of the conditional rule is below 0.18, and it may have the wrong sign on tails. I would not treat 0.18 as cleared.

**Data.** Held: 1-minute futures since 2010, the auction calendar, and FiscalData results (high yield, dealer share, bid-to-cover). Not required for the first rule: a when-issued tick at 13:00. The first-minute futures return is the tail proxy the strategy named. A true tail needs the when-issued yield at the deadline, which FiscalData does not publish.

**First rule to freeze.** Nominal 5-, 7-, 10-, 20- and 30-year auctions with a 13:00 close. Map 5-year to ZF, 7- and 10-year to ZN, 20-year to ZB, 30-year to UB. At 13:01 New York, or one minute after the result if it is late, let `s` be the sign of that future's yield change from 12:59 to 13:01. Trade `s` (short the future if the yield rose) only when the primary-dealer competitive award share is above the median computed on 2010–2017 and then frozen. Exit at 14:59. One leg. Cost at that day's price and that date's tick. No other filter. Development 2010–2017, validation 2018–2021, one holdout 2022–2025. Kill if development net mean is at or below 0, or if the gross mean is at or below 0.18.

**Main failure.** The rule is a dressed-up post leg of AUC-1. Fleming, Liu and Nguyen already remove the result jump and still find a yield decline afterward, which is the opposite of following a tail. Somogyi, Wallen and Xu say that decline disappeared after 2010. Dealer takedown and the first-minute sign will be fit on a sample this desk has already searched.

## REL-1. Continuation after 08:30 when 2s, 5s and 10s agree

**Mechanism.** A release that moves the 2-year, 5-year and 10-year the same way is a level shock. Real-money accounts are argued to keep trading that level for the next half hour, so the first minute continues. A curve that twists is argued to be disagreement or a hedge, and to reverse. The price would not finish adjusting at 08:30 if those accounts are slow.

**What is different from a rejected rule.** GK-112 faded the first minute after 08:30 releases and was rejected. GK-112C rode it. No ride proposal passed the development gate, and the gross edge is a 2010–2015 episode (gone since 2020 outside 2022). REL-1 rides only when ZT, ZF and ZN agree. XA-1's equity lead was ZN's own reversal. ANN-1, the announcement premium for holding *through* the release, was rejected. REL-1 is the half hour *after* the print.

**Best evidence.** The Treasury microstructure papers say the price jump is finished inside the first minute, and that what persists is volume and volatility.

- Fleming and Remolona, "Price Formation and Liquidity in the U.S. Treasury Market: The Response to Public Information," *Journal of Finance* 54(5), 1999, 1901–1915 (https://doi.org/10.1111/0022-1082.00172). The announcement causes a sharp, nearly instantaneous price change with *lower* volume. A second stage then has high volume, high volatility and wider spreads, which they read as investors trading out residual disagreement. Disagreement trading is a reason the next half hour is noisy, not a reason it continues.
- Fleming and Remolona, New York Fed Staff Report 76, May 1999 (https://www.newyorkfed.org/research/staff_reports/sr76.html). Surprise responses are hump-shaped in maturity: intermediate yields move most. The 2-year, 5-year and 10-year do not move as one number. Sign agreement can still be common because the hump is usually the same sign.
- Balduzzi, Elton and Green, "Economic News and Bond Prices," *Journal of Financial and Quantitative Analysis* 36(4), 2001, 523–543 (https://doi.org/10.2307/2676223). Seventeen releases move at least one of the bill, 2-year, 10-year and 30-year. "The adjustment to news generally occurs within one minute." Volume and volatility stay high. Spreads are back to normal in 5 to 15 minutes. Sample is interdealer cash, not a 2010–2026 futures panel, and they do not report a tradable post-minute drift.
- Lin, Lo and Qiao, "Macroeconomic news announcements and market efficiency: Evidence from the U.S. Treasury market," *Journal of Banking and Finance* 133, 2021, 106252 (https://doi.org/10.1016/j.jbankfin.2021.106252). The cash market is less efficient in the five minutes *before* the release. They do not report a post-release continuation premium.
- Lin and Qiao, *Economics Letters* 260, 2026 (https://doi.org/10.1016/j.econlet.2026.112808). Workup volume jumps after scheduled news and the news impact weakens after five minutes. "The U.S. Treasury market incorporates new information very quickly, and the market efficiency is improved after news announcements."

**Effect I could not find.** A paper that conditions the post-08:30 Treasury futures return on 2s/5s/10s sign agreement, with a yield-bp mean and a sample. Curve agreement as a continuation filter: not found.

**Events a year.** The strategy's "about 100" is a fair count of tier-1 08:30 releases if weekly claims are included (claims alone are about 52, plus CPI, PPI, payrolls, GDP, retail sales, PCE and durables). Payrolls plus CPI alone are 24. Sign agreement of three correlated contracts is probably well above one quarter and was not measured here. A 50 percent keep-rate is the planning number below, and it has to be estimated on development and frozen.

**MDE, release sd 2.0 yield bp.**

| Window | N | Mean at t = 2 | 80 percent MDE |
|---|---:|---:|---:|
| 100 releases × 16 years | 1,600 | 0.100 | 0.125 |
| Agreement keeps half, full sample | 800 | 0.141 | 0.176 |
| Agreement keeps half, development half | 400 | 0.200 | 0.249 |
| Payrolls and CPI only, full sample | 384 | 0.204 | 0.254 |

The development window of a curve-agreement rule cannot see 0.18 yield bp. The full sample is on the line. That is before any second filter.

**Does it clear 0.18 yield bp?** The published fact is that the price adjustment is inside the first minute. The persisting object is volatility, which raises the standard deviation and makes the MDE worse. A continuation of economic size after that minute was not found, and this desk's unconditional ride died after 2015. Plausible net edge is below 0.18.

**Data.** Held: 1-minute ZT, ZF and ZN since 2010, and BLS/BEA release times. Not held, and not needed for the first rule: a consensus surprise history. The strategy's section 7 is right that a true surprise needs a paid history. The first-minute return is the surprise proxy.

**First rule to freeze.** Pre-register the release list before looking at returns: employment situation, CPI, PPI, advance GDP, retail sales, personal income and outlays, durable goods, and initial claims. At 08:31, compute the 08:30–08:31 yield change in ZT, ZF and ZN. Trade ZN in that common sign from 08:31 to 09:00 only when all three signs match and each absolute change exceeds a threshold frozen on 2010–2015 (start the search at 0.25 yield bp and do not retune it after 2015). One leg. Flat at 09:00, which is before 15:00. Kill if development net mean ≤ 0.

**Main failure.** The filter selects the releases that already jumped, and the literature says the jump is the whole price response. Agreement will be highly correlated with a large ZN first minute, so the rule collapses toward GK-112C. Claims will dominate the count and dilute the mean. Any threshold chosen after seeing 2010–2018 is a second look at a searched sample.

## FOMC-2. Drift from 14:30 to 15:30 on press-conference days

**Mechanism.** The statement at 14:00 and the Chair's press conference at 14:30 are two draws of the same policy news. Investors who wait for the Chair's words, or who re-read the statement when the Chair repeats it, trade in the statement's direction during the press conference. Gómez-Cram and Grotteria's account is sequential signals and slow expectation adjustment, concentrated in the minutes when the Chair discusses what changed in the statement.

**What is different from a rejected rule.** FOMC-1 H2 followed or faded the statement move at the press conference according to the sign of a trailing eight-meeting correlation. Development was +4.43 a trade (t 1.16, 26 trades) and validation lost 2.42. The rule kept following into 2022, when press conferences reversed statements (ZN correlation +0.49 in development, −0.62 after the March 2022 liftoff). The Fable review closed H2. FOMC-2 as a fixed "trade only when the Chair's first 10 minutes agree" is a cleaner rule than a rolling regime switch. It is the same hour of the same eight days.

**Best evidence.** Gómez-Cram and Grotteria, "Real-time price discovery via verbal communication: Method and application to Fedspeak," *Journal of Financial Economics* 143(3), 2022, 993–1025 (https://doi.org/10.1016/j.jfineco.2021.12.004). The statement-window price change predicts the press-conference window. Correlation is 58 percent for medium-term Eurodollar futures and 44 percent for the S&P 500. The correlation comes from minutes in which the Chair discusses statement changes. They do not report a ZN yield-bp mean for 14:30–15:00 after costs. Their press-conference clock runs about an hour. A slide deck from the same project shows press-conference mean price changes near zero in several Eurodollar buckets while statement means are not (https://www.cemla.org/actividades/2020-final/2020-10-xxv-meeting-cbrn/Session%205/1.%20SLIDES%20Real-time%20Price%20DIscovery.pdf). A high correlation with a small press-conference mean is not a 0.18 yield bp edge.

Acosta, Ajello, Bauer, Loria and Miranda-Agrippino, "Financial Market Effects of FOMC Communication," FRBSF Working Paper 2025-30, 27 August 2026 (https://doi.org/10.24148/wp2025-30, PDF https://www.frbsf.org/wp-content/uploads/wp2025-30.pdf). Sample through December 2024: 265 meetings, 81 press conferences. Press conferences are now the larger source of policy news. The correlation between statement surprises and press-conference surprises was modestly positive before the March 2022 liftoff and negative since, "as press conferences have tended to counteract the shift in rate expectations caused by the statement release." Since March 2022, statement-surprise volatility is 3.5 bp and press-conference volatility exceeds 4 bp, in their normalized one-year-rate factor. Their press-conference window is 70 minutes, from 10 minutes before the start to 60 minutes after. That window ends around 15:30, after this book is flat.

Brooks, Katz and Lustig, "Post-FOMC Announcement Drift in U.S. Bond Markets," NBER Working Paper 25127, 2018 (https://www.nber.org/papers/w25127). The same-day 10-year response to a 10 bp fed-funds surprise is 1.7 yield bp, and the 50-day response is 14 yield bp. That drift is measured in days. It is the wrong clock for a 14:30–15:00 trade. Fleming, Liu and Nguyen cite a post-FOMC yield decline of 0.5 to 1.5 bp over three hours and point at this paper and at Indriawan, Jiao and Tse (2021). Three hours is not the press-conference half hour, and the decline is unconditional rather than signed by the statement.

Desk chatter that the press conference is "the move" is real and not a measured drift. A gold-market post on 7 December 2026 says the first spike is often a fakeout and that the press conference, not the statement, sets the direction (https://x.com/PetalSilkpyz/status/2129765460665143783). Grade E, and it is not a Treasury sample. It does match the post-2022 reversal fact.

**Events a year.** Eight scheduled meetings since 2019, each with a press conference. About four a year from 2011 to 2018. About 88 press conferences from 2011 through 2025. The Chair's first 10 minutes agree with the statement on an unknown fraction. Acosta and coauthors say that fraction fell after 2022.

**MDE, using the brief's 2.0 yield bp, which is too low if anything.**

| Window | N | Mean at t = 2 | 80 percent MDE |
|---|---:|---:|---:|
| All press conferences, 2011–2025 | 88 | 0.43 | 0.53 |
| Agreement keeps half | 44 | 0.60 | 0.75 |
| 2019–2025 only, eight a year | 56 | 0.53 | 0.66 |

A 0.18 yield bp mean is not detectable. A multi-basis-point press-conference move would be. The published press-conference *mean* signed by the statement is not a number I could find in yield bp, and the sign of the link has flipped.

**Does it clear 0.18 yield bp?** On a single meeting the press conference can move yields by several basis points. The expected value of "follow the statement when the Chair agrees," as a rule that would have been held fixed since 2011, does not have a published mean above 0.18 after 2022. This desk already lost money following the statement into that regime. The book also cannot hold 14:30–15:30. Settlement is 15:00. The tradable slice is about 14:40–14:59 once the Chair's opening is known, which is the prepared remarks, while Acosta and coauthors' information window runs a further half hour past the flat time.

**Data.** Held: 1-minute ZN and the FOMC calendar. The statement time and the press-conference start are public. A transcript of which minute discussed the statement is not needed for the crude rule below. It would be needed to copy Gómez-Cram and Grotteria literally.

**First rule to freeze, if it is frozen at all.** Scheduled FOMC days with a Chair press conference. Statement sign: ZN yield change from 13:50 to 14:10. Chair sign: ZN yield change from 14:30 to 14:40. If the signs match, trade that sign in ZN from 14:41 to 14:59. Flat at 14:59. No regime switch. One holdout, and no path that reuses H2's validation result as a tuning sample.

**Main failure.** The post-2022 correlation is negative, so "agree and continue" selects the meetings the recent sample says not to take, and "wait for agreement" leaves twenty minutes of a shock whose information arrives until about 15:30. With fewer than 90 events, the rule cannot distinguish a 0.18 yield bp edge from zero. H2 is closed. This is the same hour.

## SET-1. The 14:30–15:00 settlement window

**Mechanism.** Someone must trade at the CME lead-month settlement, so their order flow is argued to push the futures price in a predictable direction into the 14:59:30–15:00:00 New York VWAP. The candidate someone is a TAS user (trade at settlement), an index hedger, or a desk matching the daily mark.

**Who actually trades it.** CME's TAS FAQ (https://www.cmegroup.com/articles/faqs/faq-trading-at-settlement-tas-for-us-treasury-futures.html) says TAS lets a user trade at a spread to the 15:00 New York settlement, "particularly useful when replicating an index," on ZT, ZF, ZN, TN, ZB and UB, front month and calendar spreads. TAS went live in Treasury futures on 15 November 2021 (Brian Gierke, CME, 5 October 2021, https://x.com/BrianGierke/status/1445368365275566082). The lead-month daily settlement is the VWAP of Globex trades from 13:59:30 to 14:00:00 Chicago, which is 14:59:30–15:00:00 New York (CME client-systems wiki, https://cmegroupclientsite.atlassian.net/wiki/spaces/EPICSANDBOX/pages/457219006/Treasuries). A TAS buyer and a TAS seller both want that VWAP. Their demand does not have a sign unless buy TAS and sell TAS are systematically unbalanced. I did not find a published series of that imbalance.

The index hedger is on a different clock. Dyer, Fleming and Shachar, "Treasury Trading at the Close," Liberty Street Economics, 22 September 2026 (https://libertystreeteconomics.newyorkfed.org/2026/09/treasury-trading-at-the-close/) document volume, not a directional push. Cash trading moved from about 15:00 to about 16:00 after a major index provider moved its strike from 15:00 to 16:00 in January 2021. On month-end days in 2025, the half hour from 15:45 to 16:15 is more than a quarter of the day's cash activity, and about half of that quarter is 15:55–16:00. The futures settlement did not move. A 14:30–15:00 futures trade is an hour before the post-2021 cash strike.

**What is different from a rejected rule.** INV-1 was the multi-day return around coupon *issue* settlement (when the auctioned bonds settle), not the daily futures mark. It was rejected, and the auction-and-settlement family was closed in futures. SEAS-1 was close momentum and was rejected. SEAS-2 was time-of-day drift and was rejected. SET-1 is the half hour into the futures VWAP.

**Best evidence of a directional push.** Not found. The sources above are about the existence of TAS, the 30-second VWAP formula, and a volume spike at the cash strike. None reports a mean futures return from 14:30 to 15:00, in yield bp or in ticks, on a stated sample.

**Events a year.** About 250 sessions. High-volume or month-end subsets are 12 to 50.

**MDE, sd 2.0 yield bp.** At 250 × 16 = 4,000 sessions, the t = 2 mean is 0.063 yield bp and the 80 percent MDE is 0.078. Power is not the constraint. The settlement half hour is likely quieter than an event window, which would make these numbers smaller still. A real 0.18 yield bp push would have been obvious. The absence of a published mean is itself evidence that the push is small or unsigned.

**Does it clear 0.18 yield bp?** Nothing I found says it does. The plausible mean is around zero. TAS flow wants the settlement price. Index flow, since January 2021, wants 16:00 cash.

**Data.** Held: 1-minute futures since 2010, so the path into 15:00 is held. Not held over the full sample: TAS volume and the sign of TAS imbalance. The 2025–2026 trade tape can measure TAS prints for one year. That year cannot validate a 0.18 yield bp effect at this volatility, and it starts long after TAS began.

**First rule to freeze.** I would not freeze a directional rule. The only honest pre-registered object is a mean test: the ZN yield change from 14:30 to 14:59, on all sessions and on the last session of the month, against other half hours of the same day. A non-zero mean is the hypothesis. A momentum rule ("follow 14:30–14:45 into 14:59") is SEAS-1 again.

**Main failure.** There is no sign. The economic flow that has a clock has been at 16:00 cash since January 2021, and this book is flat at 15:00. A positive mean on month-end afternoons would be EOM-1 leaking into the last hour.

## OPS-2. Purchased sector from the operation's close to its result

**Mechanism.** The Fed is a price-insensitive buyer of a known sector. Dealers who will offer bonds into the operation buy them first, and the sector richens. The strategy table puts that richening from the operation's close (it names a 10:00/11:00 window) to 15:00. The task text is narrower: the move between the close of offers and the publication of results.

**Timing, which decides whether the rule exists.** The sector, the maximum size and the offer window are announced before the window opens. D'Amico, Gillet, Schulhofer-Wohl and Seida, New York Fed Staff Report 1183, February 2026 (https://doi.org/10.59576/sr.1183), say the intended size and composition are fully known before each operation, and that flow effects are the relative-price impact of that known demand. Between the close of offers and the result, the public learns nothing except that bidding has ended. Results are posted after the close, and in recent bill operations the offer window itself is twenty minutes (New York Fed schedule for 12 December 2025–14 January 2026, offers 9:00–9:20 a.m. Eastern, bills only: https://www.newyorkfed.org/medialibrary/media/markets/treasury-securities-schedule-past/HTPC_1212_0114_2026.pdf). The New York Fed's current FAQ says participating dealers receive their own fills immediately after the auction close, and the public totals are posted on the site (https://www.newyorkfed.org/markets/reserve-management-reinvestment-purchases-faq). The literal close-to-result gap is minutes, and it is not a 5–60 minute trade with a new public signal. The tradable object is the path *after* the result, or the path *after the announcement and before the window*, when the sector is already known.

**What is different from a rule on watch.** OPS-1 trades the purchased sector's future against the unpurchased neighbor on purchase days. Round 1: +0.185 yield bp a pair in development (t 3.6) and +0.115 in validation (t 1.7), almost all of it UB versus ZB on 20–30 year purchase days. The Fed has run no long-end coupon purchases since 2022. OPS-1's round 2 and buyback holdout are still open. OPS-2 is the outright of the purchased sector, intraday. It uses the same days. It must not be tuned on a sample that OPS-1's holdout will still need.

**Best evidence.** The same-day flow effect is real in cash, and it is not the close-to-result gap.

- D'Amico and King, "Flow and stock effects of large-scale treasury purchases," *Journal of Financial Economics* 108, 2013 (https://doi.org/10.1016/j.jfineco.2012.11.007). March–October 2009. Stock effect about 30 yield bp over the program. Flow effect: purchases lowered yields in the purchased sector by about 3.5 yield bp on the day, except at very long maturities, and the effect was in securities with less than 15 years left that were eligible that day. Own- and cross-elasticities inside the eligible set were similar. This is a same-day cash yield change in 2009, before the desk's futures sample is dense, and it is the whole day.
- D'Amico, Gillet, Schulhofer-Wohl and Seida, Staff Report 1183. On 2020–2022 purchases, flow effects are larger in the market-functioning phase than in the later QE phase, largest at the 20–30 year sector. "A typical operation ($7bn) would reduce sector yields by one basis point, but at longer maturities its impact would be three times larger." Those flow effects shrink as the crisis fades. Stock effects are about zero while the stated goal is market functioning, and they become large only once size and maturity mix are predictable. A 1 yield bp same-day sector move can clear 0.18. How much of it is left after the result prints is not in the paper.
- Fleming, Nguyen and coauthors' Liberty Street note of 8 July 2025 (https://libertystreeteconomics.newyorkfed.org/2025/07/the-feds-treasury-purchase-prices-during-the-pandemic/) measures the Fed's execution against the offer, not the secondary-market drift after the result. In the 2020 market-functioning purchases the Fed bought notes and bonds more than 4.5 thirty-seconds below the offer, and nearly 20 thirty-seconds in the 20–30 year sector. That is a purchase-price fact.

**Events a year.** Not about 100 in a typical year of this sample. Coupon purchases are episodic: QE2 in 2010–11, the maturity extension program in 2011–12, QE3 in 2012–14, and the 2020–22 program. Since 2022 the public schedule I opened is bill purchases and small-value tests, on the order of a few operations a month, at 9:00–9:20, in bills. Bills do not map onto ZN. Forward coupon-sector events are about zero until the Fed resumes them. A historical count of a few hundred coupon operations is plausible. I did not re-count the desk's Fed-operations file in this pass.

**MDE, sd 2.0, if N = 400 historical coupon operations.** Mean at t = 2 is 0.20 yield bp. Eighty percent MDE is 0.25. A full 1 yield bp flow effect is detectable. A 0.18 leftover after the result is not, at this N and this volatility. Development half (N = 200) has a t = 2 threshold of 0.28.

**Does it clear 0.18 yield bp?** The 2009 same-day 3.5 yield bp and the 2020 long-end "three times one basis point" do, as same-day sector moves. The slice between close and result was not measured, and the post-2022 event count does not support a book. Overlap with OPS-1 means a second study of the same days can look like confirmation when it is the same flow.

**Data.** Held: the New York Fed operations history (sector, close, size accepted) and 1-minute futures. The result timestamp has to be taken from the historical release, not from the calendar date alone. Bill operations should be dropped in the rule, not discovered after the fact.

**First rule to freeze.** Coupon purchase operations only, 2010–2021, excluding bill operations and small-value tests. Enter one minute after the public result time, long the future of the purchased sector (2–7 year to ZF, 7–10 to ZN, 10–20 to TN or ZB, 20–30 to UB; the map frozen before the run). Exit at 14:59. One unit, not scaled by size, in the first test. Do not trade the spread against the neighbor: that is OPS-1. Do not read any 2022–2026 purchase day until OPS-1's buyback holdout has been run, and do not use those days as this rule's holdout either. The close-to-result return is a reported diagnostic, not the trade, because it is inside the latency.

**Main failure.** The information is public before the window. The richening, if it is coming, is available to anyone who read the morning schedule, which is a different and more crowded trade, and the part that shows up in the cross-section is already OPS-1. The long end, where the flow effect was largest, has not been purchased since 2022.

## QE-1. Quarter-end last hour, index extension and window dressing

**Mechanism.** Two flows get conflated in the sleeve name. Index funds buy duration as the Treasury index extends at the provider's strike, which happens every month-end and is larger when new long bonds enter the index. Separately, quarter-end and year-end balance-sheet constraints change funding and bill demand. The sleeve asks whether either flow pushes ZN in a predictable direction from 14:00 to 15:00 on the last session of the quarter.

**What is different from a rule on watch.** EOM-1 is long ZN over the last three trading days of every month. It is on watch: pooled 196 months, +14.0 price bp, t 4.0, and the month-end-minus-other-days gap held in the holdout even though the long-only holdout mean shrank. QE-1 keeps the long and cuts the calendar to four days a year and the clock to the last hour. That is a slice of EOM-1, plus a quarter-end label.

**Best evidence.** The multi-day month-end bid is documented. The last-hour futures push at quarter-end is not, in the sources I could open.

- Hartley and Schwarz, "Predictable End-of-Month Treasury Returns," 22 November 2019 (https://www.kristaschwarz.com/EOM.pdf). Coupon Treasuries, 1990–2018. Excess returns are positive in the last few days of the month and not distinguishable from zero on other days. A long position for those days has an annualized Sharpe around 1. They attribute it to window dressing and index demand. Their futures check is in the paper's Table 8. They do not isolate 14:00–15:00, and they do not single out quarter-ends.
- Etula, Rinne, Suominen and Vaittinen, "Dash for Cash: Monthly Market Impact of Institutional Liquidity Needs," *Review of Financial Studies* 33(1), 2020, 75–111 (https://doi.org/10.1093/rfs/hhz054). Month-end cash needs raise repo, Libor and fed-funds rates, and they associate the same dates with higher equity and bond yields into the days before month-end. In Treasuries, the 1-day settlement convention lets liquidity-driven selling run until about T−2. That is selling pressure into the days before month-end, which is a different sign and a different clock from "buy duration from 14:00 to 15:00 on the last day."
- Dyer, Fleming and Shachar, Liberty Street Economics, 22 September 2026, cited above. The volume spike moved from 15:00 to 16:00 in January 2021, and it is larger on month-ends. Volume is not a return.
- Fleming and coauthors, "End-of-Month Liquidity in the Treasury Market," Liberty Street Economics, 24 September 2024 (https://libertystreeteconomics.newyorkfed.org/2024/09/end-of-month-liquidity-in-the-treasury-market/). Since 2020, benchmark-note volume is on the order of 46 percent higher on the last trading day, and price impact is smaller, not larger. They cite Hartley and Schwarz and Etula, Rinne, Suominen and Vaittinen for the return fact. A more liquid close is a worse place to expect a sticky push.

Quarter-end balance-sheet effects in bills and repo are a real literature. I did not re-verify a bill-yield number in this pass, and a bill result would not be a ZN 14:00–15:00 result anyway. Refunding-month index extensions (February, May, August, November) are not the calendar quarter-ends (March, June, September, December). A sleeve that mixes them will mix two calendars.

**Events a year.** Four quarter-ends, or one year-end. Sixteen years give 64 quarter-ends.

**MDE, sd 2.0.** N = 64: mean at t = 2 is 0.50 yield bp, 80 percent MDE is 0.62. N = 16 year-ends: t = 2 at 1.00 yield bp. A 0.18 yield bp last-hour effect is not detectable. EOM-1's edge is several price bp over three days, which can clear a coarse test. Cutting it to one hour and four dates a year throws the power away. Using a full-session standard deviation instead of 2.0 would make the MDE larger.

**Does it clear 0.18 yield bp?** The three-day month-end effect can. I found no measurement of the 14:00–15:00 quarter-end slice that clears 0.18 in yield bp. After January 2021 the index strike is 16:00, so the forced buying is after this book is flat.

**Data.** Held: futures bars and a calendar. The index-extension forecast (how many years of duration the index adds) is a dealer worksheet. Bloomberg publishes the strike time. The desk does not need it to run the crude long. It does need it to claim the mechanism.

**First rule to freeze.** I would not freeze one. If a test is required: long ZN from 14:00 to 14:59 on the last trading day of March, June, September and December, one unit, no fit. Report the same hour on the other eight month-ends as the EOM-1 control. A shadow from 15:00 to 16:00 answers the strike-time question and cannot sit in the flat-by-15:00 book.

**Main failure.** It is EOM-1 with worse power and, since 2021, the wrong hour. Quarter-end funding stress can cheapen the long end or richen bills. The sign is not identified tightly enough to pre-register a long.

## PRE-2. The day before refunding 3-year and 10-year auctions

**Mechanism.** Dealers hedge the auction they will have to take down, so they sell the sector the day before and the sector cheapens. That is the Lou, Yan and Zhang concession, pulled forward by one session and restricted to the quarterly refunding 3-year and 10-year.

**What is different from rejected rules.** REF-1 bought ZB on the day before the quarterly borrowing-estimates release (usually a Friday before a Monday 15:00 release). That is a richness effect, the opposite sign, on a different day. It replicated in 2010–2018 (+2.18 yield bp in the desk's futures test) and failed after 2018 (kill 2). Wang and Zhao's pre-TRA day is that day, not the day before the auction. AUC-2 was a five-session concession into 30-year and, from May 2020, 20-year auctions. It passed round 1 only as a 2010–2014 episode and is being closed. PRE-2 is one session, before the 3-year and the 10-year, and it is a cheapening.

**Calendar problem.** In a refunding week the 3-year is auctioned on Tuesday and the 10-year on Wednesday. The session before the 10-year auction is the 3-year auction day. A "day before the 10-year" trade is an auction-day trade in another tenor. The clean object is the session before the refunding 3-year only, which is the Monday of auction week. There are four of those a year. The 10-year new issue is also four a year, and its prior session is contaminated. Monthly 3-year and 10-year reopenings are a different, larger set (24 auctions). The task names refunding auctions.

**Best evidence.** Lou, Yan and Zhang, cited above: prices fall in the few days before the auction and recover after, 1980–2008 cash. The 5-day price gaps are 9 to 24 price bp, not a one-day futures yield change. Fleming, Liu and Nguyen put 0.36 to 0.63 yield bp of the concession in the 180 minutes *before the close on auction day*, inside the auction session, not on the prior day. Their six-hour window is about a quarter of the 10-day effect. The day before is the rest of a multi-day pattern that this desk's long-end version (AUC-2) did not keep after 2014.

Wang and Zhao, SSRN 4764295, draft of 16 July 2025 read in `research/lit/ref1_wang_zhao_2025.md` (https://papers.ssrn.com/sol3/papers.cfm?abstract_id=4764295). Pre-TRA 10-year mean CRSP return 12.62 price bp (N = 129, 1991Q4–2023Q4), regression gap about 10.8 price bp. The yield-space check is −1.54 yield bp that day. The intraday gain accrues through the New York session of the pre-TRA day. That day is usually the Friday before the borrowing-estimates Monday. It is not the day before the auction, and REF-1 already tested the futures version.

**Events a year.** Four Mondays before the refunding 3-year, if the contaminated 10-year prior session is dropped. Eight if both are kept. Sixty-four or 128 events in 16 years.

**MDE.** A full prior session is not a 30-minute window. Using the brief's 1.5 auction figure anyway, as a lower bound on volatility: N = 64 gives a t = 2 mean of 0.38 yield bp and an 80 percent MDE of 0.47. N = 128 gives 0.27 and 0.33. A full-day standard deviation is larger than 1.5, so the true MDE is larger. A 0.18 yield bp prior-day effect is not detectable at four or eight events a year.

**Does it clear 0.18 yield bp?** The auction-morning concession of 0.36 to 0.63 yield bp over three hours can, and it is on the auction day, which is AUC-1's pre leg (development pre-leg +0.170 gross, and the round trip removed it). The prior day's piece was not given a yield-bp mean I can cite for 2010–2025 futures. AUC-2 says the multi-session long-end version is an early-sample episode.

**Data.** Held: auction calendar and futures bars. The refunding Monday has to be built from the announcement dates, not from "the Wednesday of refunding week," because the financing statement and the auctions are different days.

**First rule to freeze.** I would not freeze one. The least contaminated version is: short ZF from 10:00 to 14:59 on the session before each quarterly refunding 3-year auction, four times a year, no threshold. Do not add the 10-year's prior session. Do not use the pre-TRA Friday: that is REF-1.

**Main failure.** The concession that has been measured intraday sits on the auction morning, and this desk already failed to keep it after costs. The prior-day rule is underpowered, and the 10-year leg is the 3-year auction day.

## INTRA-2. Which features predict the 5–60 minutes after a release

**Mechanism.** The same accounts as REL-1, AUC-3 and FOMC-2, pooled. A walk-forward forecast trades only when the sum of weak features is large relative to the round trip. The strategy's diagnosis is that single features of 0.01–0.03 information coefficient never clear 0.18 yield bp alone, and that the minutes after a scheduled event are where the move is 3 to 10 times a normal half hour, so the same coefficient is worth more basis points.

**What is different from the rejected single rules.** One model, one holdout, features shrunk together. It is allowed to rediscover GK-112C, AUC-1's post leg and FOMC-1 H2 as coefficients. It is not allowed to report those coefficients as new sleeves. XA-1's lesson binds: a cross-asset coefficient has to beat ZN's own lagged return.

**What the literature says about each feature.**

| Feature | What the opened sources say | Use in a 5–60 minute forecast |
|---|---|---|
| First-minute reaction | Balduzzi, Elton and Green (2001): adjustment within one minute. Fleming and Remolona (1999): the price change does not require trading. Lin and Qiao (2026): news impact weakens after five minutes and efficiency improves after the print. This desk: fade and ride of that minute both failed recently. | It is the surprise. It explains the jump that has already happened by the time a one-minute bar lets you trade. It is a weak candidate for the *next* 30 minutes. |
| Curve pattern of that minute | Fleming and Remolona (Staff Report 76): the response is hump-shaped, so tenors differ in size. No paper opened here tests sign agreement as a predictor of the next half hour. | Include it. Expect it to collapse into the ZN first minute. |
| Pre-event drift | Kurov, Sancetta, Strasser and Wolfe, *Journal of Financial and Quantitative Analysis* 54(1), 2019, 449–479 (https://doi.org/10.1017/S0022109018000625). Treasury and equity futures, 30 announcements. For nine of twenty market-moving releases, prices drift the "correct" way from about 30 minutes before the release. That drift is about 40 percent of the total adjustment. Lin, Lo and Qiao (2021): the market is less efficient in the five minutes before news. | The pre-drift forecasts the jump, which includes the first minute. Once the number has printed, the pre-drift is stale for the post-jump residual. Include it as a control so the model can learn that, and do not expect it to carry the book. |
| Cross-asset reaction | Not re-opened as a primary paper in this pass. This desk's XA-1 gross edge was ZN's own reversal. A cross-asset feature that does not beat the ZN lag is the same finding again. | Include ES and a euro future, and require the horse race against ZN's own return. |
| Positioning | Not found as a measured predictor of the next 5–60 minutes. CFTC commitments are weekly. Primary-dealer statistics are weekly. Option skew was VOL-1 and was rejected. | Leave it out of the first model. |
| Surprise size | Balduzzi, Elton and Green: the surprise, not the headline, is what moves the price, inside one minute. A larger surprise means a larger jump. A larger *subsequent* drift was not given a yield-bp estimate in the sources opened here. Consensus history is the paid feed the strategy says the desk does not have. | Use the first-minute return as the size proxy. Do not wait for a consensus vendor for the first test. |
| Statement move into the press conference | Gómez-Cram and Grotteria (2022): correlation 58 percent in Eurodollar futures. Acosta and coauthors (2026): that link is negative since March 2022. | FOMC rows only, and the coefficient must be allowed to change sign across 2022. With eight meetings a year it will be estimated badly. |

The ranking the sources support, for the *post-jump* 30 minutes: nothing opened here has a published mean above the cost bar. The first minute, the pre-drift and the surprise size all describe the jump itself. The one feature that predicts a *later* window is the FOMC statement predicting the press conference, and that relationship has changed sign. Curve agreement and positioning were not found as tested predictors.

**Events a year.** About 100 tier-1 08:30 releases, about 75 nominal coupon auctions, and 8 FOMC statements: about 180 event windows. Many FOMC statements are at 14:00, so a 30-minute hold fits before 15:00. A 60-minute hold does not.

**MDE, sd 2.0, one coefficient, one test.** N = 180 × 16 = 2,880: t = 2 at 0.075 yield bp, 80 percent MDE 0.093. If the model trades only when the forecast exceeds three times the round trip, and that is a quarter of windows, N = 720: t = 2 at 0.149, MDE 0.186. Development 2010–2015 (six years, all windows) is about 1,080 events: t = 2 at 0.122. The traded subset in development can easily fall below the count needed to see 0.18. The strategy's 2019–2022 holdout is four years, about 720 windows, MDE about 0.19 if every window is a trade and worse if the model abstains. Power is acceptable for "is the information coefficient zero?" and tight for "is the traded mean above 0.18?"

**Does a feature clear 0.18 yield bp?** No single feature in the table has a published post-jump mean that does, in a sample that is still alive. The model's *conditional* mean, on the forecasts that pass the cost filter, could. That is a hope, not a cited number. The honest expectation in the strategy note applies here: a zero out-of-sample information coefficient on 2019–2022 would say these event minutes are efficient with respect to the features the desk holds.

**Data.** Held: 1-minute ZT, ZF, ZN, ES and a euro future since 2010, release times, auction times, FOMC times. Not held: a long consensus-surprise history, COT at a useful lag, and a tick-level surprise. The first model should not depend on them.

**First rule to freeze.** One ridge. Target: ZN yield change from `t+1 minute` to `t+30 minutes`, where `t` is 08:30 for the pre-registered release list, the auction-result minute for 5- to 30-year 13:00 auctions, and 14:00 for scheduled FOMC statements. Drop any window whose exit would be after 14:59. Features known at `t+1 minute`: ZN yield change over the first minute; a dummy for whether ZT, ZF and ZN first-minute signs agree; ZN yield change from `t−30` to `t`; ES return and euro-futures return over the first minute; an event-type dummy. No full-sample scaling. Train 2010–2015. Choose the ridge penalty on 2016–2018 only. One holdout, 2019–2022. Leave 2023–2026 untouched. Trade one unit of ZN when the forecast exceeds 0.18 yield bp in absolute value, in the forecast's sign. Report the information coefficient by year on all windows, including the ones not traded. The kill is a holdout traded-mean at or below zero, pre-registered, not a search over features after the holdout.

**Main failure.** The features are transformations of the jump, and the jump is over before the trade. Shrinkage will put weight on the first minute, which is GK-112C, and on the auction flag, which is AUC-1's post leg. A positive development information coefficient on 2010–2015 is the period this desk has already found does not survive. The holdout has to be the only number that counts.

## Ranking

Score used: my skeptical net yield bp a trade, times events a year the rule would still take, divided by a failure weight. The failure weight is 1 for a clean new mechanism with power, and 4 or 5 when the rule collides with a rejected study, has the wrong clock, or cannot see 0.18 yield bp. The net-bp column is a judgment from the sources above, not a backtest.

| Rank | Sleeve | Skeptical net, yield bp | Events taken / year | Failure weight | Score | Why it sits here |
|---|---|---:|---:|---:|---:|---|
| 1 | INTRA-2 | 0.08 on the trades the filter keeps | 40 | 3 | 1.1 | One test, on the minutes where volatility is largest. No published feature clears 0.18 alone. A zero holdout is a useful answer. |
| 2 | AUC-3 | 0.05 | 40, after the dealer filter | 4 | 0.5 | Power is real if tenors are pooled. The published afternoon path is a reversal, and it faded after 2010. Too close to AUC-1. |
| 3 | REL-1 | 0.02 | 40 | 4 | 0.2 | The jump is inside the first minute. Development MDE of the agreement filter is above 0.18. Fold the feature into INTRA-2. |
| 4 | OPS-2 | 0.00 forward; historical same-day flow is 1 to 3.5 | about 0 coupon operations now | 4 | 0 | The measured effect is same-day and largely known before the window. The long end has not been purchased since 2022. OPS-1 owns the cross-section. |
| 5 | SET-1 | 0.00 | 250 | 5 | 0 | No signed evidence. Power would detect 0.18 easily, which is why the missing evidence matters. Wrong clock versus the 16:00 strike. |
| 6 | QE-1 | unknown last hour; the three-day effect is EOM-1 | 4 | 4 | 0 | Underpowered. Slice of a sleeve already on watch. Strike moved to 16:00 in 2021. |
| 7 | PRE-2 | under 0.18 and not separately measured | 4 | 4 | 0 | Underpowered. Auction-day concession is AUC-1's pre leg. The 10-year's prior session is the 3-year auction. REF-1 and AUC-2 already failed the neighboring designs. |
| 8 | FOMC-2 | the follow-the-statement link changed sign in 2022 | 8, fewer if agreement is required | 5 | 0 | H2 is closed. MDE is about 0.5 yield bp. Half the press conference is after 15:00. |

The scores are not a utility. They are a way to keep "a famous paper exists" from outranking "the tradable leftover is small, rare, or already rejected."

## Which two to pre-register first

**INTRA-2 first.** It is the only design that matches both the literature and this desk's record. Single-feature continuation after the jump is what Fleming and Remolona, Balduzzi, Elton and Green, and Lin and Qiao describe as already finished, and it is what GK-112C, AUC-1 and FOMC-1 H2 failed to keep. Pooling those features in one shrunk forecast, trading only above 0.18 yield bp, and spending one holdout on 2019–2022 is the test the strategy's section 4 asks for. The release list, the auction map and the feature list above are enough to write the pre-registration without a new data purchase.

**AUC-3 second, and only in the narrow form.** It is the only other sleeve with a mechanism that still happens about every other day (a dealer award at 13:00), with the data already in house, and with a full-sample MDE below 0.18 yield bp. The rule has to be one leg, after the result, signed by the first minute, and restricted to high dealer awards, with the median frozen on development. If that specification slips back to "buy the auctioned future every afternoon," it is AUC-1 and it should not be registered.

I would not pre-register the other six now.

- REL-1's curve-agreement flag belongs inside INTRA-2. As its own rule, the development sample cannot see 0.18 yield bp.
- FOMC-2 repeats a closed hypothesis, on too few days, on a clock the book cannot hold.
- SET-1 has no sign. A mean test would come back zero or would be month-end.
- OPS-2 should wait until coupon purchases resume, and until OPS-1's holdout is done. The close-to-result gap is shorter than the latency.
- QE-1 is EOM-1 at the wrong hour.
- PRE-2 is underpowered, and the interesting 10-year date is not a clean prior day.

## Gaps

- No opened paper reports the next 30 minutes of Treasury *futures*, signed by the auction tail or by 2s/5s/10s agreement, in yield bp, on a post-2015 sample.
- X searches returned auction-print commentary (Lavish, Sethi) and press-conference folklore about gold. They did not return a desk measuring the afternoon residual, the settlement imbalance, or the quarter-end last hour. Non-English rates-desk posts on these eight rules were not in the results of this pass.
- TAS imbalance for Treasury futures: not found.
- A quoted standard deviation of the 30-minute ZN yield change inside 14:30–15:00 on press-conference days: not found. The MDE uses 2.0 yield bp and is then too optimistic.
- Somogyi, Wallen and Xu's SSRN draft and their FRBSF slide deck may be one project or two. Both are cited. The post-2010 "yields no longer fall" sentence is from the SSRN abstract.
- I did not re-count the desk's Fed-operations file. The "few hundred" historical coupon operations is an order of magnitude, not a census.
