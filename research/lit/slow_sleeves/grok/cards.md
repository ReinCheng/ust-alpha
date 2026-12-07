# Slow-sleeve cards (Grok, 2026-12-07)

Scope: the ten daily-to-weekly rules in Gemini Deep Research #29, as summarised in
`research/lit/gemini_app/daily_weekly_2026-12-07.md`, plus the pre-FOMC day in Treasury futures.
The book these would enter is `research/BOOK_2026-12-07.md`: many sleeves, equal risk, shrunk
correlations, admission on development and validation at a lower bar than a standalone strategy.
The desk round trip on ZN is about 0.06 yield bp, so one entry and one exit needs about 0.18 yield
bp of expected move before it is worth taking. A two-leg trade pays that twice, and a STIR spread
pays the ticks of both contracts, which is a different number.

Units: "yield bp" is a basis point of yield. "price bp" is a basis point of price return. "rate bp"
is a basis point of a funding or futures rate (SOFR, EFFR, SR1, ZQ). They are not interchangeable.
On a 10-year note, modified duration is roughly 7 to 8, so 1 price bp is on the order of 0.13 yield
bp. On the cash 30-year, duration is closer to 17. Those conversions are scale checks. REF-1 priced
ZB futures at a fixed duration of 13.5.

Gemini's Sharpe column (0.25 to 0.60) is the report's own desk estimate. No paper below reports
those Sharpes. They are not used as evidence.

## How the minimum detectable effect is computed

For a one-sided 5 percent test with 80 percent power,

`MDE = 2.49 * s / sqrt(N)`,

where 2.49 is 1.645 + 0.842. The mean that would print a t-statistic of 2 is `2 * s / sqrt(N)`.
`N` is the event count in the window, not events per year. The brief's volatility is a daily ZN
yield standard deviation of 6 bp, scaled by the square root of holding days in US trading sessions.
That figure is an outright-ZN assumption. It is too wide for a hedged curve, a swap spread, a TIPS
real yield, or an SR1-ZQ spread, and it is too wide for the front end. Where a source gives the
standard deviation of the object actually traded, that number is used beside the formula and the
substitution is named. Overlapping weekly positions are not 52 independent draws; the tables use
non-overlapping holds.

A development window is 2010–2017 (8 years), validation 2018–2021 (4 years), holdout 2022–2025
(4 years), unless the contract did not exist. A rule whose development MDE sits above the published
effect cannot clear a t of 2 inside the first window. The book's admission bar is a Newey-West t of
1.0, which is a lower hurdle and does not repair a window with no observations.

## What already failed, and which of these ten it is

| Desk study | What was traded | Verdict | Which Gemini rule it already is |
|---|---|---|---|
| REF-1 | Long ZB from 15:00 the day before the pre-TRA day to 15:00 on the pre-TRA day | Rejected. Development +2.18 yield bp (t 2.65, 34 events, 2010–2018). Validation −0.42 (t −0.58, 16 events, 2019–2022) | Rule 1. The summary's "different clock" is the clock REF-1 traded |
| INTL-1 | Weekly ZN position from the US 10-year minus a GDP-weighted Bund, gilt and JGB 10-year | Rejected. Development −0.085 yield bp a week (NW t −0.27, 447 weeks). Validation +0.693 (NW t 1.43) | Rule 2, without Gemini's 2-year z-score |
| PFD-1 | ZN for 20 sessions after FOMC, signed by the meeting's 2-year move | Rejected. Development −1.84 yield bp a meeting (NW t −0.95, 61 meetings) | Rule 5's family. Gemini's hold is one day and adds a filter the paper does not contain |
| AUC-2 | DV01-neutral short of UB or ZB against ZN from five sessions before a 30-year or 20-year auction to auction day | Closed. 20-year leg in validation −0.57 yield bp (t −0.79, 29 events). The pre-2012 30-year episode does not survive | Rule 6 |
| STIR-1 | SR1 against ZQ, including the month-end carry and the quarterly tax dates | Rejected. Development gross +0.25 to +0.42 rate bp, below a two-leg cost of 0.83 to 1.12 rate bp | Rule 4's futures implementation. The cash spike is real. The futures edge is smaller than the tick |
| TSM-1, XMOM-1, CYCLE-1 | Front-end yield momentum, equity-bond time-series momentum, a yield-cycle value rule | Rejected at the first gate | Cousins of rule 7, not the same composite |

## 1. Pre-refunding day (pre-TRA)

**Mechanism.** Once a quarter the Treasury releases marketable borrowing estimates, typically Monday
at 15:00 New York. Wang and Zhao argue that issuance uncertainty is resolved as that release
approaches, Treasury implied volatility falls on the prior session, and long-term bond prices rise
through that session. The forced trader is anyone who had been paid to bear fiscal uncertainty and
who sheds it before the number. The price would rise through the day, rather than jump at Monday
15:00, if the uncertainty comes out of dealer quotes and positioning during the prior session. Their
own leakage tests do not line the return up with the borrowing surprise.

**What this desk already did.** REF-1 bought ZB for that session. The pre-registration defined the
TRA as the Monday borrowing-estimates release and the trade as settlement to settlement on the
preceding session. Development matched the paper's sign and size. Validation did not. The gain was
there through 2018 and absent after. In development, 26 of 34 events fell in the last three sessions
of the month and earned +3.16 yield bp (t 3.68); the 8 events earlier in the month earned −0.99.
The Fable correction: those month-end pre-TRA days still beat other month-end days by about 2.8 yield
bp in 2010–2018 (t 3.22), and that excess was −0.85 in 2019–2022 (t −0.97, 12 events). The effect
was real in the first window and then gone. It was not "only EOM-1" in 2010–2018, and it is not a
new clock.

**Citations checked.**

- Wang and Zhao, "Pre-Refunding Announcement Gains in U.S. Treasurys." SocArXiv, DOI
  [10.31235/osf.io/xucf8](https://doi.org/10.31235/osf.io/xucf8). Conference draft whose introduction states the
  price returns:
  [NBER conference PDF](https://users.nber.org/~confer/conf_papers/2510/f251029/f251029.pdf).
  Author PDF of the 16 July 2025 draft: [chenwang.one/files/pretra.pdf](https://chenwang.one/files/pretra.pdf).
  The introduction of the conference draft says 10-year notes earn 12.6 bp on pre-TRA days and
  30-year bonds earn 24.3 bp. Those are price returns. The yield changes in Table 2 Panel B of the
  16 July 2025 draft, as extracted in `research/lit/ref1_wang_zhao_2025.md` and not re-typed from
  the PDF in this pass, are −1.54 yield bp (10-year, SD 5.75) and −1.71 yield bp (30-year, SD 5.88),
  N = 129, 1991Q4–2023. Table 6 t-statistics of the price means are 3.32 and 3.27. With day-of-week
  and end-of-month controls the 30-year regression coefficient falls to about +14.8 price bp, implied
  t about 1.9. Gemini's "t 2.5–3.3" is the uncontrolled range. The end-of-month control, which is
  the overlap with EOM-1, pushes the long-bond t under 2.
- The 2002–2023 price mean is larger than the 1991–2001 mean (30-year +27.55 price bp, t 2.85, in
  the same extraction). That split is not a post-2015 split. The futures test is the post-2015
  evidence this desk has: positive through 2018, negative in 2019–2022, inside the paper's cash
  sample. The 2023–2026 holdout was not run, because validation had already failed.

**Events a year.** Four. The pre-TRA session is usually a Friday. Employment Friday is a real
overlap when that Friday is the first Friday of the month. Refunding Mondays are not always that
week. The overlap has to be flagged per date, not assumed for all four.

**MDE, one session, s = 6 yield bp.**

| Window | N | Mean at t = 2 | 80 percent MDE |
|---|---:|---:|---:|
| 2010–2025, 4 a year | 64 | 1.50 | 1.87 |
| Development, 8 years | 32 | 2.12 | 2.64 |
| Validation or holdout, 4 years | 16 | 3.00 | 3.74 |
| Wang and Zhao, their yield SD 5.75, N = 129 | 129 | 1.01 | 1.26 |

Their 1.5 yield bp effect is detectable in their sample and is below this desk's development MDE.
REF-1's development mean (+2.18 on ZB) cleared that MDE and still died in the next window. Power
was never the reason for the rejection.

**Does it clear 0.18 yield bp?** The published yield move, about 1.5 to 1.7 bp, clears one round
trip by a wide margin. The futures validation mean does not. A volatility filter (scale up when
TYVY is high) is a second look at a rejected event. I would not register it.

**Data.** Held: 1-minute ZB and ZN since 2010, and the refunding calendar already used by REF-1.
Treasury implied volatility from futures options is not in the held list named in the brief.

**First rule, if anyone freezes one anyway.** Do not. The frozen rule already exists and failed.
A new filter on the same four days is a round 2 that REF-1's review declined to open.

**Correlation.** High with EOM-1: most pre-TRA sessions in 2010–2018 were inside EOM-1's last three
days, and 37 percent of ZN's development month-end gross P&L came from those 26 days (REF-1 final).
Some overlap with FOMC-1, because the paper finds a larger pre-TRA return when an FOMC meeting fell
in the prior five business days. Little overlap with OPS-1.

**Main failure.** The futures gain stopped after 2018. The same days load on the month-end bid.
Four events a year cannot tell a resumed 1.5 bp effect from zero inside a four-year window (MDE
3.74).

## 2. US minus foreign 10-year, mean reversion

**Mechanism.** Kim and Ochoa: when the US 10-year sits wide of a GDP-weighted German, Japanese and
UK 10-year, global investors buy the higher-yielding Treasury and the US yield falls over subsequent
weeks. The slow part is portfolio rebalancing across sovereign markets, and they argue it shows up
in the term premium rather than in near-term policy expectations. The flow is not a scheduled
forced trade. It is a relative-price pull.

**What this desk already did.** INTL-1 is this regression, implemented as a clipped weekly ZN
weight, with foreign yields lagged one business day and GDP weights lagged two years. It lost money
in development and was rejected before validation's positive sign could be used. Gemini's version
replaces the expanding regression with a 2-year rolling z-score, clipped at ±2, and adds the
paper's own controls (US 10-year minus 3-month, and the Aaa spread). The controls are in the paper.
They are not a new dataset. Using them after INTL-1 failed is a second specification on a spread
this desk has already traded.

**Citations checked.**

- Don H. Kim and Marcelo Ochoa, "International Yield Spillovers," Finance and Economics Discussion
  Series 2021-001
  ([PDF](https://www.federalreserve.gov/econres/feds/files/2021001pap.pdf)),
  Journal of Financial and Quantitative Analysis 58(8), 2023, 3613–3643
  ([Cambridge](https://www.cambridge.org/core/journals/journal-of-financial-and-quantitative-analysis/article/abs/international-yield-spillovers/4770A84FF0F8E4AC20D32BE15E21C4B7)).
  Weekly, January 2000–December 2019. A 100 bp wider US–foreign 10-year spread predicts a 1.67 bp
  decline in the US 10-year over the next week. The table's Newey-West t on that coefficient is
  −2.54. With the forward spread, the near-term spread, the Aaa–Treasury spread and MBS duration,
  the coefficient is about twice as negative (the text's figure is −3.62) and the R-squared of the
  regression rises from 0.55 percent (controls alone) to 1.53 percent. A one-standard-deviation
  widening, about 50 bp, is extrapolated through the spread's persistence to a 36 bp decline over
  the following year. That 36 bp is an autoregressive sum, not 36 bp locked in by one trade.
  Predictability sits outside US announcement windows. The sample ends in 2019. There is no
  2020–2025 result in the paper.
- INTL-1's futures implementation, 2010–2018, mean weekly net −0.085 yield bp. The paper's weekly
  object did not appear in ZN after costs in the window that sits inside the paper's sample.

**Events a year.** Fifty-two weekly decisions if the position is reset every week. Independent
holds, if the trade is non-overlapping, are the same 52 only when the holding period is one week
and positions do not stack. A z-score rule is in the market most weeks.

**MDE, 5 trading days, s = 6 × √5 = 13.42 yield bp.**

| Window | N (non-overlapping weeks) | Mean at t = 2 | 80 percent MDE |
|---|---:|---:|---:|
| 2010–2025 | 832 | 0.93 | 1.16 |
| Development | 416 | 1.32 | 1.64 |
| Validation | 208 | 1.86 | 2.32 |

A 100 bp signal predicts 1.67 bp next week, which development can just see. A typical 50 bp
deviation predicts about 0.8 bp, which is under the development MDE. INTL-1's realised weekly net
was a few hundredths of a bp. The cost hurdle of 0.18 is not the binding constraint. The signal
size is.

**Does it clear 0.18 yield bp?** A full-unit week that captured the univariate 1.67 bp would.
The position this desk actually formed did not. I would not register a z-score variant.

**Data.** Foreign 10-year yields and lagged GDP were built for INTL-1 (Bundesbank, Bank of England,
Japan Ministry of Finance, with a one-day lag). ZN futures are held. Aaa yields are on FRED. The
failed study already spent the design on this spread.

**First rule.** Do not freeze a second one. If a record is required, it is INTL-1's H1, already
rejected: weekly, ZN, sign from the lagged spread, development 2010–2018, validation 2019–2022.

**Correlation.** The paper says the forecast works outside announcement weeks, so the overlap with
FOMC-1's three days and with EOM-1's three days is a small share of weekly P&L. The position is
still outright duration, so it shares the sign of any other duration sleeve in the same week. OPS-1
is a sector spread on purchase days and should be close to uncorrelated. A measured correlation was
never the point: development mean was negative.

**Main failure.** The same spread, lagged and traded in ZN, lost money in 2010–2018. The published
R-squared is about 1.5 percent a week. A 2-year z-score estimated on the same years is a second
look, and the sample the paper stops in 2019 does not cover the rate reset.

## 3. Front end after an equity drawdown (the "Fed put")

**Mechanism.** After a large equity decline, the Fed has eased by more than money-market investors
had priced. The people who are wrong are the investors in fed-funds futures and OIS, who learn the
reaction function slowly because large easing episodes are rare. The excess return is an expectation
error, not a term premium: Schmeling, Schrimpf and Steffensen decompose the two and find the term
premium negligible. Cieslak (2018) is the same fact at a one-year horizon in Treasury bonds: in
downturns, investors overestimate the future short rate. Cieslak and Vissing-Jorgensen (2021)
document the policy response itself. None of these papers is a two-to-four-week SR3 rule with a
breakeven filter and an exit when equities have retraced half the drop.

**Citations checked.**

- Anna Cieslak, "Short-Rate Expectations and Unexpected Returns in Treasury Bonds," Review of
  Financial Studies 31(9), 2018, 3265–3306
  ([DOI 10.1093/rfs/hhy051](https://doi.org/10.1093/rfs/hhy051)).
  One-year horizon. Forecast errors about the real rate are about 80 percent of short-rate error
  variance, and more than half of that is the Fed easing by more than the public expected. This is
  not a 20-day, 1.5-standard-deviation trading rule, and it is not estimated on SR3.
- Anna Cieslak and Annette Vissing-Jorgensen, "The Economics of the Fed Put," Review of Financial
  Studies 34(11), 2021
  ([DOI 10.1093/rfs/hhaa116](https://doi.org/10.1093/rfs/hhaa116)).
  Negative stock returns in the intermeeting period predict accommodation. The paper measures the
  Fed's response, not a futures holding-period return.
- Sigurd Steffensen, Andreas Schrimpf and Maik Schmeling, Danmarks Nationalbank Working Paper 175,
  13 April 2021
  ([PDF](https://www.nationalbanken.dk/media/0xanbu2c/mpee-wp-175.pdf));
  same authors, BIS Working Paper 996, January 2022
  ([PDF](https://www.bis.org/publ/work996.htm));
  Journal of Financial Economics 146(3), 2022, 841–858
  ([DOI 10.1016/j.jfineco.2022.09.005](https://doi.org/10.1016/j.jfineco.2022.09.005)).
  Falling stock prices predict higher excess returns on fed-funds futures and OIS, in sample and
  out of sample. The link is asymmetric: higher stock prices do not predict the opposite. The open
  pages I could read do not contain "+24 bp", "t = −3.8" or "t = −4.4". Those figures are
  **could not confirm**. The horizon in the paper is the maturity of the futures and the OIS, which
  runs to several quarters, not two to four weeks. The samples discussed in the working paper cover
  the decades through the 2010s. They do not include the 2022–2023 hiking cycle, which is the
  episode in which equities fell and the Fed tightened.

Gemini's extra filters — 20-day S&P excess return below −1.5 standard deviations, 5y5y breakeven
not up more than 15 bp, exit when equities have recovered half, equal-DV01 strip of the 3rd through
6th SR3 — are the report's implementation. They are not in the abstracts or the pages opened here.
The breakeven filter is an admission that the mechanism failed when inflation was the shock. Fitting
it on 2022 would spend the holdout.

**Events a year.** A −1.5 standard deviation 20-day equity move is a handful of episodes a year,
and they cluster (2008, 2011, 2015–16, 2018, 2020, 2022). Gemini's 8–15 counts the days inside
clusters as separate trades. Non-overlapping episodes are closer to 3–8 a year in a normal decade
and to zero in a quiet one. I did not re-count the threshold on a price series in this pass.

**MDE, 15 trading days, s = 6 × √15 = 23.2 yield bp.** This uses the brief's ZN volatility, which
overstates front-end yield volatility, so the MDE is too large if the trade is ZT or SR3. It is the
number the brief asked for.

| Window | N at 8 a year | Mean at t = 2 | 80 percent MDE |
|---|---:|---:|---:|
| 2010–2025 | 128 | 4.11 | 5.12 |
| Development | 64 | 5.81 | 7.23 |
| 2018–2025 only, SR3's life, 8 a year | 64 | 5.81 | 7.23 |

A multi-month excess return of the size the report claims, if it were real, would be visible. A
two-week slice of a multi-month expectation error is a different, smaller object, and this window
cannot see a 2 bp front-end move. SR3 did not exist in 2010–2017. Three-month SOFR futures list
from May 2018. ZT is the contract that fills the development window.

**Does it clear 0.18 yield bp?** I cannot say the 24 bp figure clears it, because I could not find
it. A true multi-month expectation error of several rate bp would clear one ZT round trip. The
two-to-four-week rule with a half-retracement exit does not inherit that statement. The 2022–2023
episode is the obvious place the unconditional rule loses.

**Data.** Held: ZT 1-minute bars since 2010. A daily S&P level is on FRED (`SP500`). Five-year
five-year forward inflation is on FRED (`T5YIFR`), with the vintage problem of any breakeven that
gets revised; the rule should use the daily print as published that day, or drop the filter. SR3
settlements exist only from 2018. The 3rd-to-6th quarterly strip is a 2020s object.

**First rule to freeze.** Long the front ZT, one unit, no strip and no breakeven filter. Enter at
15:00 New York on the session when the trailing 20-session S&P 500 excess return, known at that
close, first falls below −1.5 standard deviations of its own trailing 252 sessions, the threshold
multiplier frozen before any P&L is read. Hold 60 trading sessions, the horizon on which the
expectation-error papers actually speak, and exit earlier only at the next scheduled FOMC statement's
15:00 so the position is not a second copy of FOMC-1's three-day hold. One position at a time; a
deeper decline does not add. Development 2010–2017, validation 2018–2021, holdout 2022–2025. The
holdout is where the inflation regime lives, so it is the test, not a sample for adding the
breakeven filter. Kill if development net mean is at or below 0. Report the 2022–2023 trades
separately inside the holdout rather than dropping them.

**Correlation.** The clock is equity-drawdown episodes, not the FOMC calendar, month-end, or
purchase days. Overlap happens when a crash contains an FOMC meeting (March 2020). Expected
correlation with FOMC-1, EOM-1 and OPS-1 is low in a normal year and can spike in a crisis month.
That is acceptable for the book if the crisis month is not the whole P&L. It will correlate with
rule 9 if both buy duration after risk-off flows.

**Main failure.** The Fed did not ease into the 2022 equity drawdown. Any filter that removes 2022
is selected on the holdout. The published object is a multi-month money-market excess return; a
two-week SR3 strip is a different trade, and the +24 bp claim is unverified.

## 4. Quarter-end and year-end SOFR–EFFR turn

**Mechanism.** Banks cut repo lending into reporting dates. SOFR, which is secured and includes
that market, jumps. EFFR, which is unsecured fed funds, barely moves. The forced traders are the
balance-sheet managers. The futures question is different: SR1 settles to the month's average SOFR,
so a one-day spike is diluted by the other days, and the futures price the spike before the date
if the calendar is public. The trade earns money only when the futures underprice the spike. The
cash spike itself is not a P&L.

**Citations checked.**

- Conrad Voigt, "Regime Dynamics in Overnight Funding Markets: Modeling the SOFR–EFFR Spread,"
  March 2026
  ([PDF](https://conradvoigt.github.io/Regime%20Dynamics%20in%20Overnight%20Funding%20Markets%20SOFR%20vs%20EFFR.pdf)).
  Unpublished. 1,986 trading days, 4 April 2018–18 March 2026. A SETAR threshold at about
  USD 1.641 trillion of lagged reserves. Table 2, read off the PDF text layer: normal days
  n = 1,497, mean −0.0077 percent (−0.77 bp); quarter-turn days n = 85, mean 0.0287 percent
  (+2.87 bp); year-end dates n = 33, mean 0.0712 percent (+7.12 bp), standard deviation 0.1696
  percent. The +2.9 and +7.1 figures match. The month-end +1.3 bp is **could not confirm**: the
  table has a month-turn row, and the lines I could read did not give its mean. This paper fits
  the cash spread. It does not trade SR1, SR3 or ZQ.
- STIR-1 already sold the SR1–ZQ spread into month-end carry (H2) and into quarterly tax dates
  (H3), and held the basis to settlement (H1). Development gross was +0.255, +0.319 and +0.420
  rate bp. The two-leg cost at the entry-date tick is 0.83 to 1.12 rate bp (Fable review). Net
  was negative in development and in validation for all three. A round-2 gate that kept quarter-end
  months, and another that required ON RRP below USD 100 billion, also failed. Gemini's tightness
  score (TGA build, RRP under USD 100 billion, reserves, priced turn below its median) is a cousin
  of gates this desk already tried.

**Events a year.** Four quarter-ends, or twelve month-ends if the rule is broadened. Year-end is
one of the four. The cash spike is largest at year-end. Eight years of SOFR history give about 32
quarter-ends.

**MDE.** The ZN formula does not apply. The traded object is a rate spread whose development gross
was about 0.3 rate bp against a cost near 1 rate bp. On the cash spread, Voigt's normal-day
standard deviation is 4.0 bp and the year-end standard deviation is 17 bp. A one-day cash spike of
7 bp is detectable in his 33 year-ends. Diluted into a monthly average it is a few tenths of a
rate bp, which is what STIR-1 measured, and that does not clear the tick.

**Does it clear 0.18?** In yield-bp terms the question is the wrong unit. In rate bp, three times
a two-leg round trip is about 2.5 to 3.4 rate bp. The measured futures gross is about 0.3. It does
not clear. The cash year-end spike of 7 bp would clear if it were a one-day unhedged position in a
contract that settles to that day's SOFR. SR1 does not. SR3's quarterly contract contains one turn
inside a three-month average, which dilutes a one-day spike by roughly ninety days.

**Data.** Held: SR1 and ZQ settlements from 2018, FRED SOFR, EFFR, ON RRP (`RRPONTSYD`), reserves
and the TGA. The priced turn is a function of those settlements. Reserve-demand elasticity from the
New York Fed is a published model output; it was not needed for STIR-1 and is not required for a
first rule. Nothing here is missing except a reason to repeat the test.

**First rule.** Do not freeze another calendar short in SR1–ZQ. The rejected rules are STIR-1 H1,
H2 and H3.

**Correlation.** The P&L is funding, not duration, so correlation with FOMC-1 and OPS-1 should be
low. Quarter-end dates sit inside EOM-1's March, June, September and December windows, but the
instruments differ. A large negative correlation is unlikely. The book's problem is the cost, not
the correlation.

**Main failure.** The spike is in the fixing, the futures already price a turn, and what is left
is smaller than two ticks. Conditioning on reserves or RRP was tried and did not produce a rule
that survived validation.

## 5. Conditional post-FOMC drift, one day

**Mechanism.** Brooks, Katz and Lustig: after a funds-target surprise, bond-fund investors sell
duration over the following weeks, and longer yields keep moving in the direction of the surprise.
The slow traders are the fund investors. The same-day response of the 10-year is small relative to
the 50-day response, which is the whole point of their drift. A trade entered at 14:35 and held
one day is the announcement response plus a few hours, which is the part of the path their paper
says is the small part.

**Citations checked.**

- Jordan Brooks, Michael Katz and Hanno Lustig, "Post-FOMC Announcement Drift in U.S. Bond
  Markets," NBER Working Paper 25127, October 2018
  ([nber.org/papers/w25127](https://www.nber.org/papers/w25127)).
  Per 10 bp of fed-funds surprise, the same-day 10-year yield move is 1.7 bp and the 50-day move
  is 14 bp. The drift is concentrated in meetings that changed the target, mostly hawkish ones.
  The sample of target changes runs through October 2008. There is no post-2015 result.
- PFD-1 traded the post-2010 version in ZN, signed by the 2-year move, entered at 15:00 the
  session after the statement, held 20 sessions. Development mean net −1.84 yield bp (NW t −0.95,
  61 meetings). The post-liftoff subset was also negative. Validation's positive sign rested on
  two meetings. Rejected.
- I could not find a paper that trades the high-frequency surprise from 14:35 for one day only
  when policy uncertainty, or statement dissimilarity, is above a 16-meeting median. Textual
  similarity of FOMC statements is a real literature. A gated one-day futures rule with that
  median is **could not confirm**. Gemini's "about 4 a year" and the 0.30–0.50 Sharpe are the
  report's estimates.

**Events a year.** Eight scheduled meetings. A median split keeps about four. From 2010 that is
about 64 trades in the kept half, before any second filter.

**MDE, one session, s = 6.**

| Window | N | Mean at t = 2 | 80 percent MDE |
|---|---:|---:|---:|
| Kept half, 2010–2025 | 64 | 1.50 | 1.87 |
| Development | 32 | 2.12 | 2.64 |

The same-day 1.7 bp in Brooks, Katz and Lustig is the response per 10 bp of surprise, including
the announcement jump, in a pre-2009 target-change sample. It is not the expected P&L of a one-day
trade entered at 14:35. A leftover after 14:35 of 1.9 yield bp would be a large continuation. The
Treasury microstructure result this desk has already used is that the cash price adjusts inside
the first minutes of a scheduled release.

**Does it clear 0.18 yield bp?** The published multi-week drift would, in the 1989–2008 target-change
sample, and it did not in this desk's 2010–2018 20-day test. The one-day conditional rule has no
published mean. I would not treat 0.18 as cleared.

**Data.** Held: 1-minute ZN and the FOMC calendar. A statement-dissimilarity score is not held. It
can be built from public statements, and building it after looking at returns would be a second
design. The first rule should not depend on it.

**First rule.** Do not freeze one. PFD-1 is the registered test of the published drift, and it
failed. A one-day rule from 14:35 on the same meetings is a slice of a rejected family and overlaps
the hours FOMC-1 already holds through the next day's 15:00.

**Correlation.** The meetings are FOMC-1's meetings. The one-day hold from 14:35 sits inside
FOMC-1's window, which runs from 15:00 two days before to 15:00 the day after. The correlation
with FOMC-1 is the correlation of a piece with the position that contains it. Month-end overlap is
the one already measured for FOMC-1 (a large share of meetings fall in EOM-1's window). OPS-1 is
a different calendar.

**Main failure.** The slow drift the paper measured did not survive 2010 in the futures test this
desk ran. The one-day rule keeps the announcement and drops the weeks in which the paper says the
drift accrues. The dissimilarity gate is unpublished. With four trades a year the development MDE
is 2.64 yield bp.

## 6. Twenty-year auction, hedged curve

**Mechanism.** The 20-year point is a supply point that did not exist between 1986 and May 2020.
Dealers and funds make room for the new duration in the days before the auction, so the sector
cheapens against the 10-year, and the concession retraces after the auction if the paper was the
reason for the cheapening. The forced traders are anyone hedging the upcoming award. Lou, Yan and
Zhang measured that pattern in 2-, 5- and 10-year notes from 1980 to 2008. The 20-year is the
same story on a bond that has a short history.

**Citations checked.**

- The +17.0 bp ex-month-end gross, t 2.5, and +8.2 bp net, 2020–2026, are **could not confirm**.
  No paper, note or desk study opened in this pass reports those figures. They are treated as the
  report's own estimate.
- AUC-2 traded the listed version: short UB (30-year auctions) or ZB (20-year auctions) against
  long ZN, DV01-neutral, from 15:00 five sessions before the auction to 15:00 on auction day,
  dropping windows that contain an FOMC statement or a month-end. The 20-year leg in validation
  was −0.57 yield bp (t −0.79, 29 events). The whole strategy's validation mean was +0.006, and
  one CPI day (10 November 2022, +26.9) accounted for the sign. Pooled 2012–2022, 156 events,
  +0.25 yield bp (NW t 0.59). The pre-auction slice from T−5 to T−1, which is the leg no earlier
  study had read, was +1.05 in development (t 2.39) and +0.18 in validation (t 0.33). The flip
  from short the long end to long the long end at T−1, held to T+4, was not the registered trade.
  The full inverted V was a development result (+2.24, t 2.51) driven by the same early years.
- Fleming, Liu and Nguyen, New York Fed Staff Report 1188, as quoted in AUC-2's pre-registration
  from their online appendix Table A2: the 30-year pre-auction rise over ten days is 1.61 bp in
  2015–2024 and not significant, against 5.64 bp in 1991–2006. I did not re-extract that table
  from the PDF in this pass. The staff report is
  [doi.org/10.59576/sr.1188](https://doi.org/10.59576/sr.1188).
- Lou, Yan and Zhang, Review of Financial Studies 26(8), 2013
  ([DOI 10.1093/rfs/hht034](https://doi.org/10.1093/rfs/hht034)),
  is the 1980–2008 note result. It has no 20-year and no year after 2008.

A 17 bp curve move over a week would have been obvious in AUC-2's 20-year events. Those events
printed about zero to a small negative number. The 17 bp claim is not a unit confusion I can
repair: even as price bp of one leg it is large, and AUC-2's unit is yield bp of a DV01-neutral
spread.

**Events a year.** Twelve 20-year auctions once the bond exists (May 2020). Zero before that.
The development window 2010–2017 contains no 20-year auction. A rule that needs those years cannot
be registered on this bond.

**MDE, 5 trading days, s = 13.42 yield bp of outright ZN, which overstates a hedged-curve
standard deviation.**

| Window | N | Mean at t = 2 | 80 percent MDE |
|---|---:|---:|---:|
| 2020–2025, 12 a year | 72 | 3.16 | 3.94 |
| A 4-year slice | 48 | 3.87 | 4.82 |

AUC-2's validation mean near zero is far below this MDE, which is why a small effect could not be
confirmed and a 17 bp effect would have been. Using a tighter curve volatility would shrink the
MDE and would still leave 17 bp as many standard deviations of the measured sample.

**Does it clear 0.18 yield bp?** The published post-2015 nominal concession, about 1.6 bp over ten
days and not significant, clears 0.18 before costs in point estimate and did not survive this
desk's validation once the early years were separated. The 20-year leg specifically did not. The
flip to T+4 doubles the trades and the cost (four orders, about 0.10 yield bp in AUC-2's cost
note, so three times that is about 0.30). I would not register it.

**Data.** Held: ZN and ZB since 2010, the auction calendar, FiscalData results. UB exists for the
30-year map. None of that is the constraint. The constraint is that the test has been run.

**First rule.** Do not freeze one. AUC-2's H1 is the registered test, and the family was closed
without spending the 2023–2026 holdout. A new flip rule on the same auctions would spend a window
the final deliberately left unread, or it would re-use the validation that already failed.

**Correlation.** Auction weeks are not FOMC weeks in AUC-2's design, and month-end auctions were
dropped. OPS-1 is the Fed buying, not the Treasury selling. Expected correlation with the three
live sleeves is low. That does not revive the mean.

**Main failure.** The 20-year sample is short, sits entirely inside the years when the nominal
auction cycle had already shrunk, and this desk's hedged version of it lost money in validation.
The +17 bp figure has no source I could open.

## 7. Free-data economic trend composite

**Mechanism.** Asset prices under-react to news about growth, inflation, policy and risk, so a
position that follows those trends, rather than price trends, earns a premium. The slow traders
are anyone whose allocation lags the macro data. There is no single forced order. This is a
slow-moving directional bet, rebalanced every two weeks, short duration when growth, inflation and
risk are strengthening together.

**Citations checked.**

- Jordan Brooks, Noah Feilbogen, Yao Hua Ooi and Adam Akant, "Economic Trend," 30 January 2024,
  SSRN 4710868 ([abstract](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=4710868));
  AQR white paper
  ([PDF](https://www.aqr.com/-/media/AQR/Documents/White-Papers/Economic-Trend_.pdf)).
  Directional implementation across equities, bonds, currencies and commodities, January 1970–
  December 2022. Gross of fees and transaction costs. Full-sample excess return 13.3 percent, a
  year, volatility 12.2 percent, Sharpe 1.1, correlation with US 10-year bond returns about 0.0.
  By decade: 2010–2019 excess 4.1 percent, volatility 9.9 percent, Sharpe 0.4; 2020–2022 excess
  15.2 percent, Sharpe 1.2, correlation with US 10-year bonds −0.5. Hypothetical. Not a ZN
  futures backtest, and not net of a 0.06 yield bp round trip.
- Jordan Brooks, "A Half Century of Macro Momentum," AQR, 2017
  ([PDF](https://www.aqr.com/-/media/AQR/Documents/Insights/White-Papers/A-Half-Century-of-Macro-Momentum.pdf)).
  The bond sleeve of that earlier composite, 1970–2016, is about 5.6 percent excess a year, Sharpe
  about 0.5, inside a four-asset-class book. The 2010–2016 aggregate Sharpe in that paper is 0.7.
- This desk rejected TSM-1 (front-end yield-curve momentum), XMOM-1 (equity-bond time-series
  momentum) and CYCLE-1 (a Cieslak-Povala style yield cycle). Those are price or yield rules, not
  this fundamental composite. They are the reason a ZN-only trend is not a fresh idea, and they
  are not a replication of AQR's multi-asset book.

Gemini's ingredients — the weekly economic index, GDPNow revisions, 10-year breakevens, 5y5y,
the 13-week change in ZT versus SR3, S&P excess returns, high-yield OAS — are a free-data sketch
of the AQR themes. GDPNow and the weekly economic index are revised. Using the latest vintage is
lookahead. ALFRED vintages exist for some of these series and not, in a clean daily form, for
every one of them.

**Events a year.** Thirteen to twenty-six rebalances. The position is on most of the time, so the
event count overstates the number of independent bets. One regime can last a year.

**MDE, 10 trading days, s = 18.97 yield bp.**

| Window | N | Mean at t = 2 | 80 percent MDE |
|---|---:|---:|---:|
| 26 a year, 2010–2025 | 416 | 1.86 | 2.32 |
| Development | 208 | 2.63 | 3.28 |

A ZN strategy with a Sharpe of 0.5 earns about 0.5 × 6 × √252 ≈ 48 yield bp a year, or about
1.8 yield bp per fortnight. That sits under the development MDE. The 2010s multi-asset Sharpe of
0.4 is the relevant decade, and a single-asset slice of it is smaller. Development cannot see an
AQR-sized ZN trend at this volatility.

**Does it clear 0.18 yield bp?** A fortnightly 1.8 yield bp would. That number is a translation of
a multi-asset gross Sharpe into a ZN unit, not a result. Net of turnover, and in the decade the
paper itself shows as weak, I would not claim it clears. Biweekly rebalancing of a one-unit ZN
position pays 0.06 yield bp a round trip, which is small next to 1.8 and large next to a realised
edge of a few tenths.

**Data.** FRED holds the weekly economic index, breakevens, high-yield OAS and the S&P. ZT and ZN
futures are held. SR3 is held only from 2018, so the policy leg cannot use SR3 in development; ZT
versus a short-rate futures that exists in 2010 (ZQ, or the ZT yield itself) has to be named in
the pre-registration. GDPNow vintages are the lookahead risk. CFTC positioning is held and is not
required.

**First rule to freeze, if it is frozen.** One series, not four. At 15:00 New York on the last
session of every second week, short one ZN unit when the 13-week change in the 10-year breakeven
(`T10YIE`, the daily print, not a revised vintage) is positive, and long one unit when it is
negative. Hold to the next decision. No vol-scaling and no second series in the first test.
Development 2010–2017, validation 2018–2021, holdout 2022–2025. Kill if development net mean is
at or below 0. Adding growth, the S&P and high-yield OAS is a second study, and only if the first
mean is positive. The S&P leg is the object XMOM-1 already rejected as a lead for ZN.

**Correlation.** A slow duration position overlaps every other duration sleeve on the days both
are on. With FOMC-1 that is three days a meeting, eight times a year, so the weight in annual P&L
is limited unless the trend happens to be long through those days for fundamental reasons.
Correlation with EOM-1 is the same calendar arithmetic. OPS-1 is a spread. A cutting cycle can
push the correlation with FOMC-1 through 0.3 for a year even if the full-sample correlation is
low. AQR's own full-sample correlation with 10-year bond returns is about zero, and it is −0.5
in 2020–2022, which is the holdout.

**Main failure.** The 2010s are the weak decade in the paper that motivates the rule, the
implementation here would be one contract rather than four asset classes, and the nowcast inputs
are revised. Price-trend cousins on this desk already failed.

## 8. Dealer-conditioned swap-spread mean reversion

**Mechanism.** Hanson, Malkhozov and Venter: the long-term swap spread prices the scarcity of
dealer balance sheet and the risk that a future demand-supply imbalance will push the spread
further away. Primary dealers' net Treasury position is their proxy for how much of the
receive-fixed trade dealers are warehousing. That position flipped sign in the global financial
crisis, when swap spreads went negative, and it predicts excess returns on the swap-spread trade.
The forced trader is the dealer who cannot add the arbitrage because the balance sheet is full.
The speed is the weekly dealer report, which comes out with a lag, plus the time it takes an
end-user flow to be absorbed.

**Citations checked.**

- Samuel G. Hanson, Aytek Malkhozov and Gyuri Venter, "Demand-and-Supply Imbalance Risk and
  Long-Term Swap Spreads," Journal of Financial Economics 154, April 2024, 103814
  ([DOI 10.1016/j.jfineco.2024.103814](https://doi.org/10.1016/j.jfineco.2024.103814);
  [SSRN 4301140](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=4301140)).
  I could read the abstract and a discussion slide, not the regression tables. The confirmed
  claims are: dealer net Treasury positions proxy the intermediated swap quantity; the sign
  flipped in the crisis as spreads turned negative; the variable predicts excess returns on
  swap-spread trades; demand and supply both move the spread. A weekly z-score threshold of −1.5,
  a 2-to-4-week hold, an 8-day lag rule, and an off-switch when OFR repo minus SOFR exceeds 15 bp
  are **could not confirm** as results. They are Gemini's implementation. I could not confirm a
  post-2015 mean excess return in yield bp from an open page. The paper's sample is the OTC swap
  market over the decades that include the crisis, not Eris futures.

**Events a year.** A −1.5 z-score on a 2-year window fires in the tails. Thirteen to twenty-six
is a count of rebalance dates, not of independent episodes. Clusters of wide spreads can last a
quarter. A planning number of 8 to 12 entries a year is more honest, and it has to be measured
on development before it is quoted.

**MDE.** Applying the ZN formula to a 15-day hold and 15 trades a year gives a full-sample MDE of
about 3.7 yield bp of outright ZN. That is the wrong risk. A DV01-hedged swap spread has a much
smaller daily standard deviation than 6 yield bp. I do not have a sourced daily standard deviation
for the Eris-versus-TN spread, so I will not invent one. Power has to be computed on the spread's
own P&L. The outright formula cannot reject or bless this rule.

**Does it clear 0.18 yield bp?** Unknown, in the instrument we would trade. The economic content
of the paper is a predictable excess return on a hedged spread, which can be a few tenths of a
bp of the spread and still matter, or it can be smaller than the Eris bid-ask. Eris SOFR swap
futures were listed for trade date 5 October 2020 (CME Special Executive Report 8625,
[SER-8625](https://www.cmegroup.com/notices/ser/2020/07/SER-8625.pdf)).
The Eris-versus-Treasury intercommodity spreads were announced as live in January 2024, with a
first trade date the note places in November 2023
([Eris Futures, 18 January 2024](https://www.erisfutures.com/news/eris-sofrust-futures-swap-spreads-now-live)).
There is no 2010–2017 sample. A round trip in Eris plus a Treasury future is two legs. Clarus,
16 September 2026, says Eris SOFR open interest reached only USD 3.1 billion during 2022, while
Eris LIBOR open interest was still USD 22.1 billion, and dates the next participation step to
February 2023, when CME added Eris to portfolio margin against swaps
([Clarus](https://www.clarusft.com/derivatives-innovation-h1-2026-eris-swap-futures-exceed-10-of-mac-sofr-swaps/)).
Three times a wide Eris spread can exceed 0.18 yield bp easily. The cost assumption of 0.06 is
a ZN assumption.

**Data.** Primary dealer net positions are free, weekly, from the New York Fed, released on
Thursday for the week ending the previous Wednesday
([primary dealer statistics](https://www.newyorkfed.org/markets/counterparties/primary-dealers-statistics)).
The lag is real. OFR repo-minus-SOFR is free and is a second filter, not needed for a first rule.
TN and UB futures are held. Eris is not in the brief's held list. Gemini's summary says a D3 swap
curve has been built; that curve, if it is OTC, is a different object from a fillable Eris price,
and this card does not treat it as a backtestable execution price unless the build includes a
tradable futures settlement. CFTC COT is held and is a worse proxy than the dealer report, because
the basis trade has dominated the futures positioning since 2021.

**First rule to freeze.** Only after the Eris settlement file is confirmed. Long the Treasury
future and pay fixed in the matching Eris contract (receive the Treasury, pay the swap: the side
that gains when the swap spread, swap rate minus Treasury yield, rebounds from an extremely
negative reading). Tenor: 10-year, Eris `YIY` against TN, DV01-neutral, one unit. Signal: the
latest primary-dealer net coupon position, known on the release Thursday, minus its mean over the
prior 104 weeks, divided by the standard deviation of that same window. Enter at 15:00 the
session after the release when that z-score is below −1.5. The −1.5 is frozen now, not searched.
Hold 20 trading sessions. No OFR filter in the first test. The position is skipped when the Eris
contract's daily volume is below a floor set on the first year of listings and then frozen.
Windows: there is no 2010–2017 sample. Development is listings from 5 October 2020 through 2022,
validation 2023, holdout 2024–2025, and those labels have to be written down before anyone reads
the spread's P&L. If 2022–2025 has already been used to choose the tenor or the threshold, the
holdout is spent and the rule should not be registered. Kill if the development net mean, at a
cost that uses the Eris tick plus the Treasury tick on the entry date, is at or below 0.

**Correlation.** A hedged swap spread is not outright duration, so the expected correlation with
FOMC-1 and EOM-1 is low in construction. It rises if the hedge ratio is stale and the book is
accidentally long or short DV01. OPS-1 is a Treasury-sector spread on purchase days; overlap is
occasional. This is the sleeve whose correlation the book actually wants, if the mean is real
and the cost is survivable.

**Main failure.** The listed instrument that implements the paper begins in October 2020, and the
liquid years are the holdout years. The OTC result can be true and the Eris trade can still lose
the bid-ask. A negative swap spread can be a new level, set by the supplementary leverage ratio
and by the basis trade, rather than a gap that closes in four weeks. Fading that level is the
way the rule loses for a year at a time.

## 9. Bond-fund outflow, then reversal

**Mechanism.** Bond mutual funds meet redemptions by selling Treasuries first, because Treasuries
are the liquid line. That selling pushes Treasury prices down for a reason that is not a change
in the Treasury's value, and the price retraces when the selling stops. The forced traders are
the funds. Huang, Jiang, Liu and Liu study which Treasury is held by funds that manage liquidity
this way. Ma, Xiao and Zeng study March 2020, when the same pecking order concentrated selling
in Treasuries and high-quality credit. Neither paper is "buy ZN for five to ten days after ICI
flows are very negative and ZN has had one up day."

**Citations checked.**

- Shiyang Huang, Wenxi Jiang, Xiaoxi Liu and Xin Liu, "Does Liquidity Management Induce Fragility
  in Treasury Prices? Evidence from Bond Mutual Funds," Review of Financial Studies 38(2),
  February 2025, 337–380
  ([DOI 10.1093/rfs/hhae082](https://doi.org/10.1093/rfs/hhae082);
  [SSRN 3689674](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=3689674)).
  The published abstract is about excess volatility and the SEC's 2017 liquidity rule, including
  a COVID episode. The December 2021 draft on the AEA site
  ([98F3TBZn](https://www.aeaweb.org/conference/2023/program/paper/98F3TBZn))
  says a one-standard-deviation outflow-induced flow-to-trade measure implies a 7.76 bp lower
  beta-adjusted return in the same month, about 13.6 percent of the interquartile range of those
  returns, and that the pressure is followed by a reversal. The 7.76 bp is a monthly,
  cross-sectional, beta-adjusted bond return, not a ZN futures trade. The draft says the reversal
  is there; the published abstract I could read leads with volatility. I could not confirm a
  post-2015 futures holding-period mean.
- Yiming Ma, Kairong Xiao and Yao Zeng, "Mutual Fund Liquidity Transformation and Reverse Flight
  to Liquidity," Review of Financial Studies 35(10), 2022, 4674–4711
  ([DOI 10.1093/rfs/hhac007](https://doi.org/10.1093/rfs/hhac007)).
  March 2020. Fund selling accounted for about a third of the rise in Treasury yields and about
  a quarter of the rise in corporate-bond yields during that crisis. One episode. The reversal
  in that episode coincided with the Fed's announcement that it would buy. A rule that buys after
  outflows would have been buying into the Fed, which is OPS-1's calendar in March 2020, not a
  general five-day pattern.

Gemini's LQD and IEF discount-to-NAV filter is a second condition. The report's own data map
lists ETF NAV history as not free. ICI weekly taxable-bond flows are free and are published with
a lag of several days. The "wait for one positive ZN day" entry is a momentum filter on top of a
reversal story. It is not in either paper.

**Events a year.** ICI weeks below −1.5 standard deviations are on the order of 5 to 15 a year if
the threshold is estimated in sample, and fewer if it is frozen on an early window. Gemini's
10–20 counts the weeks a loose threshold would keep. Clusters sit in 2013, 2016, 2020 and 2022.

**MDE, 7 trading days, s = 15.87 yield bp, 12 trades a year.**

| Window | N | Mean at t = 2 | 80 percent MDE |
|---|---:|---:|---:|
| 2010–2025 | 192 | 2.29 | 2.85 |
| Development | 96 | 3.24 | 4.03 |

The draft's 7.76 bp monthly cross-sectional number is above these MDEs and is not the trade.
A futures reversal of 0.18 yield bp is far below them. Development cannot see a small reversal.

**Does it clear 0.18 yield bp?** The monthly cross-sectional pressure might, in the bond that the
funds hold, in the month of the flow. The five-to-ten-day ZN reversal after a lag and after an
up day is unmeasured. I would not treat it as cleared. March 2020 clears any cost hurdle and is
one month.

**Data.** ICI weekly flows are free
([ici.org/research/stats/flows](https://www.ici.org/research/stats/flows)).
ZN and ZB futures are held. A fund-level holdings file, which is what Huang, Jiang, Liu and Liu
actually use, is not in the held list. LQD and IEF NAVs are the series the report itself marks
as not free. The first rule should not use them.

**First rule to freeze.** I would not freeze the Gemini rule. The closest honest rule is a
diagnostic, not a sleeve: the ZN yield change over the ten sessions after an ICI taxable-bond
outflow week that is below −1.5 standard deviations of outflows, the threshold frozen on
2010–2017, entry at 15:00 on the first session after the ICI release. No price filter and no ETF
discount. If that diagnostic mean is at or below 0 in development, stop. It should not be
admitted to the book on this card's evidence.

**Correlation.** Large outflow weeks coincide with equity stress, so the P&L will correlate with
rule 3 when both are long duration after a selloff. March 2020 also coincides with OPS-1.
Correlation with EOM-1 is incidental. Correlation with FOMC-1 is incidental except when the
outflow week contains a meeting.

**Main failure.** The published object is a cross-section of cash bonds, monthly, or a single
crisis. The futures rule adds a lag, an up-day filter and an ETF premium the desk may not have.
Outflows in a hiking cycle (2022) were followed by further yield increases, which is the reversal
failing.

## 10. TIPS auction, long the TIPS

**Mechanism.** TIPS auctions have the same pre-auction cheapening and post-auction retracement as
nominal auctions. Someone reduces demand in the days before the auction. Amin and Tédongap argue
it is not the primary dealer: dealers' share of TIPS awards fell by more than 45 percent over
their sample while the auction cycle did not shrink, and investment-fund inflows just before
auctions do not show up as demand. The slow capital is the end investor who waits. The post-auction
leg is the retracement. Gemini's rule buys at 13:05 on auction day and holds to T+5, which is
that retracement, and hedges with ZF or ZN.

**Citations checked.**

- Shehryar Amin and Roméo Tédongap, "The changing landscape of treasury auctions," Journal of
  Banking and Finance 148, March 2023, 106714
  ([DOI 10.1016/j.jbankfin.2022.106714](https://doi.org/10.1016/j.jbankfin.2022.106714)).
  The full-sample TIPS auction cycle is about 6.71 yield bp, and the zero-coupon inflation-swap
  cycle is about 3.99 bp. For the 10-year TIPS, the later half of the sample is 5.75 bp against
  5.20 bp in the earlier half. The cycle did not fade as dealer awards fell. They give an
  issuance-cost figure for 2019, so the later half reaches the end of the 2010s. I could not
  confirm a 2020–2026 split. The cycle is the full V, days before plus days after. Half of 6 bp
  is a rough scale for the post-auction leg, about 3 yield bp of the TIPS real yield, and the
  paper does not report that half as a separate mean. A trade from 13:05 to T+5 in futures is
  **could not confirm**.
- Fleming, Liu and Nguyen, Staff Report 1188, cite this paper for a TIPS V-shape. Nominal
  auctions are the AUC-1 and AUC-2 record: the nominal cycle shrank after 2014, and this desk's
  futures versions failed. The TIPS paper is the one auction-cycle result in this set that says
  the later sample did not shrink. That is a real difference. It is a difference in cash TIPS
  yields, not in ZF or ZN.

**Events a year.** The current coupon pattern is about twelve TIPS auctions: 5-year four times,
10-year six times, 30-year twice. The early 2010s had fewer. Gemini's twelve matches the current
calendar. I did not re-count `treasury_auctions_notes_bonds.csv` in this pass.

**MDE, 5 trading days, outright ZN s = 13.42, which is the wrong volatility for a TIPS real yield
and for a TIPS-versus-nominal spread.**

| Window | N at 12 a year | Mean at t = 2 | 80 percent MDE |
|---|---:|---:|---:|
| 2010–2025 | 192 | 1.94 | 2.41 |
| Development | 96 | 2.74 | 3.41 |

A 3 bp post-auction real-yield retracement is around the full-sample outright MDE and below the
development MDE. If the TIPS-versus-nominal spread is quieter than outright ZN, the MDE falls and
the test becomes feasible. That tighter volatility has to be measured, not assumed.

**Does it clear 0.18 yield bp?** The full cash cycle of about 6 real-yield bp does, as a
multi-day V in a sample that still shows it in the later half. The tradable post-auction half is
an inference. Hedging with ZF or ZN converts the trade into a breakeven position: long real
duration, short nominal duration. That is an inflation bet the paper did not test, and it can
lose the entire concession to a breakeven move on CPI week. A TIP-ETF version has its own
premium to NAV. Three times a futures round trip is 0.18 yield bp on the hedge leg alone, before
the TIPS leg's cost. Cash TIPS are wider than ZN futures.

**Data.** The auction calendar and FiscalData results are held. A secondary TIPS price, a TIP ETF
price, and an ETF NAV are not in the brief's held list. Gemini's data map lists ETF NAV history
as not free. Without a TIPS price the rule cannot be tested. ZN and ZF hedges are held and are
the wrong instrument on their own.

**First rule to freeze.** Blocked until a TIPS price is in the study extract. When it is: long
the on-the-run TIPS sector that was auctioned, hedged only if the hedge is a matched-duration
nominal of the same maturity and the P&L is reported as a breakeven as well as a real-yield
change. Enter at the first mark after 13:05 New York. Exit at 15:00 five sessions later. No tail
filter in the first test. Development 2010–2017, validation 2018–2021, holdout 2022–2025. Kill
if development net mean is at or below 0. Do not use the 2023–2026 nominal-auction window that
AUC-2 left unread as if it were a fresh holdout for a nominal leg. This rule's holdout is the
TIPS price, which that study did not read.

**Correlation.** TIPS auction days are a different calendar from FOMC, month-end and Fed
purchases, with occasional collisions. The outright TIPS leg is duration and will correlate with
FOMC-1 and EOM-1 when the dates overlap. The hedged breakeven should not, except through
inflation news that lands on those days. Expected correlation of a hedged version with the three
sleeves is low. Expected correlation of an unhedged TIP ETF with EOM-1 is the correlation of two
duration longs.

**Main failure.** The desk does not hold the instrument the paper measured. A futures hedge
changes the bet from "the auction cycle retraces" to "breakevens rally after TIPS auctions."
Nominal auction cycles on this desk did not survive 2015, and the TIPS evidence that they did is
a cash sample ending around 2019.

## 11. The day before FOMC, in Treasury futures

**Mechanism.** Pan and Peng: on the day before a scheduled FOMC announcement, which is also the
first day of the two-day meeting, the 10-year yield falls and the term premium accounts for
almost all of the fall. The 2-year barely moves, and fed-funds futures do not rally, so the
session is not a bet on the target rate. They read it as a premium for labour-market uncertainty
that resolves before the announcement. The slow part is that premium being priced through the
overnight hours, from the Tokyo open on day −2 to the London close on day −1, rather than as a
jump at a headline. There is no forced order. It is a risk premium for a known clock.

**Citations checked.**

- Jun Pan and Qing Peng, "The Pre-FOMC Drift in Long-Term Treasury Bonds," draft of 2 June 2026
  ([PDF](https://en.saif.sjtu.edu.cn/junpan/FOMC_new.pdf);
  [SSRN 4764451](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=4764451)).
  Over the window that ends at the close of the day before the announcement, the 10-year
  zero-coupon yield falls by 0.79 bp (N = 250, standard deviation 5.20 bp in their Table 1).
  Other days average about −0.01 bp (N = 7,570, standard deviation 5.98). The t-statistic implied
  by that mean and standard deviation is about −2.4. The 2-year falls by an insignificant 0.25 bp.
  The term-premium component is −0.71 bp (they report t −2.34). Excluding 2008–2009, the 10-year
  change is about −0.7 bp. Conditioning on above-median unemployment attention three days before
  the meeting adds 1.42 bp, so the high-attention total is about 1.5 bp; below the median the
  pre-FOMC change is insignificant and close to zero. The futures plot, January 2004–June 2025,
  shows the Treasury-futures drift outside New York hours: it starts around the Tokyo open on
  day −2 and peaks around the London close on day −1. Inside the 24-hour window in which the
  equity pre-FOMC drift is usually measured, the 10-year future does not move much. The cumulative
  pre-FOMC yield decline from June 1989 through December 2025 is −3.09 percentage points in their
  introduction. I could not find a post-2015 coefficient. The 2004–2025 futures figure includes
  those years and is not split.
- Gemini's upgrade sentence, "−1.61 bp in high-attention regimes versus −0.01 in low," does not
  match the paper's yield table. The −0.01 is the non-FOMC daily mean. The high-attention yield
  effect in the text is about −1.5 bp, not −1.61. In the Cavalcade slides
  ([slide_FOMC_CAP.pdf](https://en.saif.sjtu.edu.cn/junpan/slide_FOMC_CAP.pdf))
  a coefficient of −1.61 appears where the dependent variable is the pre-FOMC S&P return, with
  the bond yield change on the right-hand side. That is an equity slope, not a yield change.
  VIX and MOVE not predicting the bond drift is consistent with the paper: the conditioning
  variable that works is labour-market attention, and VIX is described as the equity predictor.
- Lucca and Moench, Journal of Finance 2015, is the equity pre-FOMC drift. Pan and Peng's point
  is that the bond drift is on the earlier day. I did not re-open Lucca and Moench.
- FOMC-1 is long ZN from 15:00 New York two days before the statement to 15:00 the day after.
  That window contains the Tokyo-to-London hours in which Pan and Peng say the futures drift
  lives. The pooled FOMC-1 result is +12.86 price bp a meeting (plain t 2.10; Newey-West t 1.75)
  over 131 meetings, and about +5.74 (t 0.95) from 2012 on. A day −1 sleeve is a slice of a
  position the book already holds.

**Events a year.** Eight scheduled meetings. A median attention split keeps about four. The
attention index (Fisher, Martineau and Sheng's macro attention index, as used by Pan and Peng)
is not in the held list. The unconditional day is the one that can be traded with the calendar
alone.

**MDE, one session, s = 6. Their own pre-FOMC standard deviation is 5.20, which is close.**

| Window | N | Mean at t = 2 | 80 percent MDE |
|---|---:|---:|---:|
| 8 a year, 2010–2025 | 128 | 1.06 | 1.32 |
| Development | 64 | 1.50 | 1.87 |
| High-attention half, development | 32 | 2.12 | 2.64 |
| Their sample, their SD 5.20, N = 250 | 250 | 0.66 | 0.82 |

The published 0.79 bp is below this desk's full-sample MDE and well below the development MDE.
Their larger sample can see it; an eight-year development window cannot. The high-attention 1.5 bp
is also below the development MDE of the half-sample. A day −1 rule will not print a t of 2 on
2010–2017 if the true mean is the published one. It might print a t near 1, which is the book's
admission bar, and it might not.

**Does it clear 0.18 yield bp?** The cash close-to-close mean of 0.79 yield bp does, and the
high-attention mean of about 1.5 does, in a sample that runs through 2025 and is not split at
2015. The New York day session on day −1 does not: the futures drift they plot is overnight,
before London closes on day −1. A trade that buys the New York morning and sells the New York
close is the part of the path their figure says is flat. The overnight is already inside FOMC-1.
Paying a second round trip to hold a subset of an existing position does not clear 0.18 of
incremental edge. FOMC-1's own pooled edge is thin (Sharpe about 0.4 to 0.5).

**Data.** Held: 1-minute ZN since 2010, including the overnight hours, and the FOMC calendar.
The unemployment attention index is not held. It can be built from a public macro-attention
series if the authors' data are posted; until then the unconditional day is the only rule that
uses held data.

**First rule to freeze.** As a diagnostic reported next to FOMC-1, not as a new sleeve. On each
scheduled meeting, the ZN yield change from 15:00 New York on T−2 to 15:00 New York on T−1, one
long unit, costed, beside the full FOMC-1 window on the same meetings. No attention filter until
the index is in the extract and the threshold is frozen on 2010–2017 only. If the correlation of
this slice with FOMC-1's meeting P&L is above 0.3, the book does not admit it. That correlation
is the correlation of a part with the whole and will be above 0.3 unless day 0 and day +1
dominate with the opposite sign. Pan and Peng say the day-of and day-after yield changes are not
significant and are similar in magnitude to day −1, same sign in the cumulative accounting. I
expect the correlation to fail the book's 0.3 cap. I would not open a separate pre-registration.

**Correlation.** With FOMC-1, high by construction. With EOM-1, the overlap FOMC-1 already has:
a large share of meetings fall in the last days of the month. With OPS-1, low, except when a
purchase program was operating on meeting weeks.

**Main failure.** The drift is a piece of FOMC-1's hold, it is concentrated outside the New York
day, and an eight-year window cannot distinguish 0.79 yield bp from zero at this volatility.
Splitting the same meetings into a second sleeve double-counts the one policy premium the book
already has.

## Rank

The score is for a new sleeve in this book: a confirmed or still-open edge, times events a year,
against the chance the rule is already dead, unmeasured, or the wrong instrument. Ranks 7 through
11 are rules this desk has already rejected or whose headline number I could not find. They are
ordered by how little incremental information a second study would add.

| Rank | Rule | Why it is here |
|---:|---|---|
| 1 | 3. Front end after an equity drawdown | The expectation-error fact is in two journals and a central-bank working paper. This desk has not traded it. ZT exists for the whole sample. The 24 bp figure and the two-week exit are not the paper. |
| 2 | 8. Dealer-conditioned swap spread | The mechanism is peer-reviewed and the position is not outright duration, which is what the book lacks. The listed Eris leg starts in October 2020, so the standard windows are empty and the cost is unproven. |
| 3 | 10. TIPS auction retracement | The one auction-cycle paper in this set whose later sample did not shrink. Blocked until a TIPS price exists. A ZF or ZN hedge is a different bet. |
| 4 | 11. Day before FOMC | The cleanest yield-bp mean in the eleven (−0.79 bp, about −1.5 bp when labour-market attention is high), through a sample that includes 2025. It is inside FOMC-1, and the futures path is overnight. |
| 5 | 7. Economic trend | A real multi-asset literature whose 2010s Sharpe is 0.4 gross. One ZN contract, revised nowcasts, and rejected price-trend cousins. |
| 6 | 9. Bond-fund outflows | Real monthly cross-section and one crisis. The five-day futures reversal is not what the papers measured. |
| 7 | 2. US–foreign 10-year | INTL-1 already lost money in development on this spread. |
| 8 | 1. Pre-TRA day | REF-1 already bought that day and lost it after 2018. |
| 9 | 5. One-day post-FOMC, conditional | The published drift is measured in weeks and failed here as PFD-1. The dissimilarity gate has no source I could open. |
| 10 | 6. 20-year hedged curve | The +17 bp figure has no source. AUC-2's 20-year validation leg was negative. |
| 11 | 4. SOFR–EFFR turn in futures | The cash spike is real (+2.9 bp quarter-turn, +7.1 bp year-end). STIR-1's futures gross was about 0.3 rate bp against a tick cost near 1. |

## What I would pre-register first

Three, and only these, and the third is blocked on data.

1. **Rule 3, in ZT, at a 60-session horizon, with no breakeven filter and no half-retracement
   exit.** It is the only rule in the ten that is both new to this desk and runnable on held
   data across 2010–2017. The holdout 2022–2025 is the inflation regime, so the test is honest.
   The kill is a development net mean at or below zero. I would not add SR3 until that ZT test
   has a positive development mean.

2. **Rule 8, Eris `YIY` against TN, dealer z-score below −1.5, 20 sessions, costed at both
   ticks.** Only once the Eris settlement file is confirmed, and only with windows that start at
   the 5 October 2020 listing. I would not backfill with an OTC curve. If those short windows
   have already been used to pick the tenor, the registration is spent and should wait.

3. **Rule 10, the post-auction TIPS leg, the day the extract contains a TIPS price.** Until
   then it is not a registration. I would not substitute ZF or ZN.

I would not pre-register rules 1, 2, 4, 5 or 6. Each is a study this desk has closed, or a
headline number with no source. Rule 11 should be a column in the FOMC-1 report, the overnight
from T−2 to T−1, and should become a sleeve only if its correlation with FOMC-1 comes in under
0.3, which I do not expect. Rule 7 is a candidate only after a one-series breakeven test, and I
would not spend a pre-registration on the four-series composite. Rule 9 is a diagnostic on ICI
weeks, not a sleeve.

## Gaps

- The +24 bp front-end excess return and the t-statistics −3.8 to −4.4 were not on the working
  paper, the BIS page, or the journal abstract I opened.
- The +17.0 bp gross, +8.2 bp net, and t of 2.5 on the 20-year curve, 2020–2026, have no source.
- Voigt's month-end mean of +1.3 bp was not on the lines I could read. The quarter-turn mean of
  +2.87 bp and the year-end mean of +7.12 bp were.
- The one-day post-FOMC rule gated on a 16-meeting dissimilarity median has no source.
- Hanson, Malkhozov and Venter's weekly coefficient, in bp of excess return, was not on an open
  page. The abstract's prediction claim is what this card uses.
- Pan and Peng's −1.61 bp figure, as quoted in the Gemini summary, is the wrong object. The yield
  numbers in their tables are −0.79 bp unconditional and about −1.5 bp in the high labour-attention
  half.
- Wang and Zhao's 12.6 and 24.3 are price bp. The yield changes are about −1.5 and −1.7. REF-1
  already translated the price result into ZB and lost it after 2018.
- No post-2015 split was stated in Pan and Peng, in the AQR bond sleeve, or in the TIPS paper's
  2020–2026 years. The TIPS "later half" reaches about 2019. The futures evidence after 2018 is
  this desk's, and it is negative for the auction, refunding, foreign-spread and post-FOMC rules.
- Eris SOFR futures do not exist before October 2020. SR3 does not exist before May 2018. The
  20-year bond does not exist before May 2020. The standard 2010–2017 window is empty for those
  three.
- Cash TIPS prices, ETF NAVs, and the macro-attention index are not in the held list. ICI flows,
  FRED, dealer statistics, FiscalData and the futures are.
- GDPNow and the weekly economic index are revised. A study that uses the latest vintage has
  lookahead.
- This pass did not find a practitioner print, on a public page, that measures any of these
  eleven holding-period means in futures. The desk-chatter gap is the absence of that measurement,
  not a missing link to a known thread.
- Gemini's Sharpe range is an internal estimate. It is not a result to replicate.
