# One-cost relative-value cards (Grok, 2026-12-07)

Scope: five sleeves for the book in `research/BOOK_2026-12-07.md`, asked for in WS4 of
`research/STRATEGY_2026-12-07.md`. The book wants relative value that pays one cost. The
candidates are the listed CME Treasury inter-commodity spreads (ICS), a fade of those
spreads, a single leg of a fly, a one-minute residual of ZN on the other futures, and a
calendar or basis trade that is still open after ROLL-2, RREV-1 and CSR-1.

Units: "yield bp" is a basis point of yield. "price bp" is a basis point of price. A tick
of a futures contract is a price increment. They are not interchangeable. The desk round
trip on an outright ZN is about 0.06 yield bp, so the book's 3× bar on that outright is
about 0.18 yield bp. One ICS round trip is a different number. It is not 0.06, and this
file does not treat it as 0.06. `PROCESS.md` already has `spread-v1` for a listed calendar
spread (one spread tick plus USD 2.50 per contract per leg). That identity was used by
ROLL-2. It is not a measured ICS curve-spread round trip.

Gemini Deep Research #17 (`research/lit/gemini_app/rv_2026-12-03.md`) labels its own
per-rule edges unverified. None of those edges are used below.

## How the minimum detectable effect is computed

For a one-sided 5 percent test with 80 percent power,

`MDE = 2.49 * s / sqrt(N)`,

where 2.49 is 1.645 + 0.842. The mean that would print a t-statistic of 2 is
`2 * s / sqrt(N)`. `N` is the event count in the window.

No published standard deviation of the 5–60 minute Treasury ICS yield change was found.
Where a table uses `s = 0.50` yield bp, that is a planning assumption for a 60-minute
DV01-neutral curve change. Where it uses `s = 1.0` yield bp, that is a planning assumption
for a 1–5 day curve change. Neither is a measurement. The slow-sleeve cards use 6 yield bp
as a daily outright ZN assumption. That figure is too wide for a hedged curve, and it is
the right order for an unhedged single leg. ROLL-2's roll-date standard deviation (0.447
yield bp of an eight-session calendar hold in development) is the calendar spread's, and
it is not reused here as a curve standard deviation.

A development window is 2010–2017, validation 2018–2021, holdout 2022–2025, unless the
contract did not exist. CRV-1's own windows are 2010-06-07 through 2018 and 2019 through
2022. A card that copies CRV-1 says so.

## What already failed

| Desk study | What was traded | Verdict |
|---|---|---|
| CRV-1 | Fade a DV01-neutral 2s10s move, 60-minute lookback, \|z\| ≥ 2, hold 60 minutes, USD 3k DV01 per leg | Rejected. Gross about +0.045 yield bp a trade in both windows. Development daily net −0.071 (t −2.58). About 1.5 trades a day (Codex: 3,403 trades on 2,142 development sessions). Holdout `[crv1]` unspent. Four studies agree |
| FLY-1 | Weekly DV01-neutral ZT–ZF–ZN butterfly on value and carry | Rejected by the first studies. Codex: +0.130 yield bp a week in development (NW t 0.81, 239 weeks), −0.139 in validation (t −0.61, 208 weeks). Not a registry row |
| CARRY-1 | Weekly DV01-neutral 2s10s, signed by carry | Rejected. Negative before costs. Development −0.033 yield bp a week (t −0.10) |
| ROLL-2 | Short the listed front-minus-next calendar of ZN, ZB and UB, FND−10 to FND−2, cost `spread-v1` | Rejected. Development net +0.099 yield bp of the front leg a contract-roll (NW t 1.39, 34 roll dates). Validation +0.074 (t 0.84). Holdout 2023–2026 unspent |
| RREV-1 | Same rolls, fade the prior five-session move | Rejected. Validation −0.257 yield bp a traded roll (roll-date t −3.15). The move continues |
| CSR-1 | Calendar-spread residual, \|z\| > 2, ZN and ZB. Stopped at L0 | ZN: 51 trades, gross +0.024, net −0.179, NW t −1.57, gross/round-trip 0.12×. ZB gross +0.080 from 2013–15, net about zero |

CRV-1's reversion is real and small. The placebo earns nothing. The cost of two or three
legs is about twice the edge. The FINAL says the structure could pay only as one order
(the listed 2s10s, TUT) or passively, and that both need a spread quote and a spread cost
the desk table does not have. The signal choice is spent. The fill cost is the open item.

## RV-A. Listed Treasury inter-commodity spreads

**Mechanism.** An ICS is its own central limit order book. Buying the spread buys the
front leg (the shorter maturity) and sells the back leg. CME calls that a steepener.
The people who use it are curve hedgers and relative-value accounts who do not want to
leg two outright books. The matching engine also implies orders from the outright books
into the spread, and from the spread back into the outrights. A direct spread order at a
price takes precedence over an implied order at that price. Implied bids do not trade
against implied offers. The residual that a trader might fade is not created by the
listing. The listing is a way to transfer a residual that already exists in the legs.
Whether that transfer is cheaper than legging is a width question, and the width was not
found as a distribution.

**What is listed, and at what ratio.** The live ratio file is
[ics-ratios-2027-02.pdf](https://www.cmegroup.com/trading/interest-rates/files/ics-ratios-2027-02.pdf).
The header on the first table is "Implied Treasury Spreads (Dec 2026)". The second cycle
is "Implied Treasury Spreads (March 2027)". The footnote says leg quantity and price
ratios are subject to change. Highlight colors for "new" versus "fixed" did not survive
the text extract, so this card does not say which rows CME shaded.

Quantity ratio is the DV01 ratio CME sets from the CTD of each leg. Price ratio equals
front quantity over back quantity, and price ratios that include the 2-year or the 3-year
are doubled because those contracts are USD 200,000 notional. TYT is the exception: both
of its legs are USD 200,000, so its price ratio is not doubled. The file's footer says
all spreads are based on USD 100k contract values. CME's 21 April 2020 note states the
same rules and gives the worked FYT example of that cycle: external name `FYT 03-02 M0`,
quantity 3:2, price ratio 1.5000.

Ratios for the four names in the brief, read from that PDF:

| Spread | Legs | Dec 2026 (Z6) | Mar 2027 (H7) | External name |
|---|---|---|---|---|
| TUT | ZT vs ZN | quantity 2:1, price 4.0000 | quantity 7:4, price 3.5000 | `TUT 02-01 Z6`, `TUT 07-04 H7` |
| FYT | ZF vs ZN | 3:2, price 1.5000 | 3:2, price 1.5000 | `FYT 03-02 Z6`, `FYT 03-02 H7` |
| NOB | ZN vs ZB | 2:1, price 2.0000 | 2:1, price 2.0000 | `NOB 02-01` |
| BOB | ZB vs UB | 2:1, price 2.0000 | 5:4, price 1.2500 | `BOB 02-01 Z6`, `BOB 05-04 H7` |

FYT and NOB are unchanged across these two expiries. TUT and BOB change. The overview PDF
adds that the FYT ratio has been 3:2 except the June and September 2015 expiries, which
were 5:3. In the first quarter of 2020 CME described FIT, the other 5s10s, as +5 ZF
against −3 ZN. In the December 2026 file FIT is 2:1. The implied-spread wiki still
carries a worked example, `TUT 16600 H8`, with price ratio 1.6600 and defined ratio 10:6.
That example is evidence that a ratio has been non-integer. It is not the current spec.
A backtest that pins one ratio for the whole sample is wrong on the expiries where CME
changed it. Integer ratios can leave a DV01 residual. That is a hypothesis. It is not a
measured yield-bp cost.

The same PDF lists many other Treasury ICS (TYT, TFY, TUF, TAF, NON, TEX, NCB, and
others) and the Eris and Eris-versus-Treasury spreads. The card does not repeat every
row. The volume tables below say which pairs actually trade.

**How the price is formed and how it fills.** CME's client wiki states the convention
in full:

> Treasury Spread prices are expressed in terms of each leg's net change from the
> previous trade date settlement price. Daily settlement prices for each leg are
> determined at 2:00 pm CT for every trade date. Treasury ICS prices are then reset
> during the 4:00-4:45 pm CT CME Globex maintenance window using the 2 pm settlement
> prices as "0" for each leg in the new session. When trading begins again at 5:00 pm
> CT for the following business day, Treasury ICS prices are displayed in terms of net
> change from the 2:00 pm settlement price.

The identity in the same page's example is

`ICS = (leg 1 price − leg 1 settlement) − ((leg 2 price − leg 2 settlement) / price ratio)`.

The raw ICS quote is a within-session net change. A multi-day curve level is a different
object. QuikStrike publishes that level as the Index Value, and a yield version beside
it. The user guide prints:

- Index Value = (front price × front quantity) − (back price × back quantity). The
  guide's brackets are unbalanced; this is the reading.
- Yield Spread = back-leg CTD implied yield − front-leg CTD implied yield.
- Hedge Ratio = back-leg DV01 / front-leg DV01. This is the 1:1 hedge, not the listed
  quantity ratio.

Both legs of an ICS share an expiry. The deferred contract is listed around the middle
of the month before the expiry month. GTC and GTD qualifiers are not supported. Orders
are entered on standard fractions of a 32nd (0.25, 0.50, 0.75, 1.0). The minimum tick
equals the minimum tick of the front leg. The 2023 liquidity article states that ZF's
minimum price increment is a quarter of a 32nd and ZN's and TN's are a half of a 32nd.
When the engine legs an order, the fill can be inside that tick. CME's sentence, in the
2020 note and again in the overview, is that ICS orders "are frequently matched at
bid/ask spreads narrower than standard tick increments." No fraction is published.
Incoming spread orders match a resting spread order first. If none is there, Globex legs
the order and can give the aggressor a better differential than the limit. On an
implied-in match, rounding of an off-tick implied price benefits the ICS aggressor: bids
are rounded down and offers up, onto an eligible tick, and the aggressor is filled at
the unrounded price. Implied-out orders for a ratio other than 1:1 are calculated and
can trade, and they are not disseminated.

Before a direct quote improves it, the implied-in market is the cost of crossing both
outright books. The 2023 article's NON example (ZN against TN, ratio 1:1, both legs a
half of a 32nd) has an implied width of 1/32, the sum of the two outright widths. In
that one screenshot the live NON bid is tighter than the implied bid because of a direct
bid of 2 lots at −3/32 against an implied bid of −3.5/32. The offer is 375 lots, of
which the implied quantity is min(1344, 330) = 330 and 45 are direct. That is one
picture of one spread on one day. It is not a distribution of width or of size, and it
is not FYT, TUT, NOB or BOB. Hour-by-hour width and typical size at the touch: not found.
CME's liquidity commentary in the 2025 review is about outright book depth. An ICS
width-by-hour table was not in it.

**One tick in dollars, and a yield-bp scale check.** The 2020 note's P&L row is the
identity to use. For FYT, a spread price of 0.25/32 on 600 front-leg contracts is

`0.25/32 × $31.25 × 600 = $4,687.50`.

So one front-leg tick is $7.8125 per ZF contract. One 3:2 unit has three front contracts,
and one tick on that unit is `3 × $7.8125 = $23.4375`.

CME does not convert that tick into yield bp. The conversion below is a scale check.
Take a ZF CTD modified duration of 4.3 and a futures price of 110 on the USD 100,000
5-year contract, so the contract value is USD 110,000 and

`DV01 ≈ 4.3 × 110,000 / 10,000 = $47.3`.

One ZF tick is then `$7.8125 / $47.3 ≈ 0.17` yield bp. Under duration 3.5 to 5.0 and
price 105 to 115 the same tick is about 0.14 to 0.21 yield bp. If the listed 3:2 ratio
is close to DV01-neutral, one FYT tick is that order of magnitude in curve yield. One
such tick is already about the book's entire 0.18 outright bar. Three times one such
tick is about 0.4 to 0.6 yield bp. A round trip that crosses one tick on the way in and
one tick on the way out is two ticks. Crossing the implied market, before a direct
quote, costs the sum of the two outright markets, which is wider than one front-leg tick.
A passive fill inside the tick can be cheaper. "Frequently" is CME's word. The frequency
is unmeasured.

A ZN tick is half of a 32nd, so `$31.25 / 2 = $15.625`. At a 10-year DV01 of about $70
to $80 that tick is about 0.20 to 0.22 yield bp. The desk's 0.06 yield bp outright round
trip is a fraction of a ZN tick. The desk is inside the tick on the outright. That fact
does not imply that an ICS round trip is inside the tick.

**Volume.** The overview PDF's table is labeled 2025 ADV. Two columns both extract as
"2025 ADV". The 2025 liquidity review, in a table it headers "Top pairs traded in 2026",
prints almost the same figures with the columns named. The larger number is contract
legs. The smaller number is spreads. The two tables are not two independent years.

| Pair | Overview, labeled 2025 (smaller figure, then larger) | Review table, labeled 2026 (legs, then spreads) |
|---|---|---|
| 5y/10y | FYT/FIT/FYN: 19,329 and 91,846 | FIT/FYT: 91,764 legs, 19,288 spreads |
| 2y/5y | TFY/TUF/TAF: 12,953 and 60,185 | TUF/TFY: 60,153 legs, 12,947 spreads |
| 10y / ultra 10y | NON/TEX/TOX: 9,036 and 43,201 | TEX/NON/TOX: 43,201 legs, 9,036 spreads |
| 10y/30y | NOB/NBY/NIB: 6,567 and 19,699 | NOB: 19,692 legs, 6,564 spreads |
| Ultra 10y/30y | NCB: 3,422 and 17,112 | NCB: 17,112 legs, 3,422 spreads |

The five smaller figures in the overview sum to about 51,300 spread tickets a day. That
is the same order as CME's first-quarter 2020 count of nearly 50,000 spread combinations
a day, which was a volatility quarter, up 99 percent on 2019, and about 250,000 leg
contracts a day. The review's historical chart is an image. Its yearly totals came out
of the extractor with tildes. They are not used. TUT and BOB do not appear in either top
five. No ADV for either was found. That is not a printed zero.

FYT was the most active ICS in the first quarter of 2020. The liquid pairs in the recent
tables are 5s10s, 2s5s, the 10-year against the ultra 10-year, then NOB, then NCB. The
brief's TUT (2s10s) and BOB (bond against ultra bond) are outside that list.

**Databento GLBX.MDP3.** Parent symbology is `[ROOT].FUT`, and the root is the `asset`
field of the definition. Databento's own example is that `ES.FUT` contains the E-mini
outrights and the E-mini futures spreads. An ICS is its own product, so the parent is
`TUT.FUT`, `FYT.FUT`, `NOB.FUT`, `BOB.FUT`, and the same for TUF and NON. The repo's
download script already names those six parents. Continuous symbology (`ZN.v.0` and its
siblings) is documented for outright ranks. No Databento page was found that prints a
Treasury ICS `raw_symbol`. CME's external display looks like `FYT 03-02 M0`. Inventing
`FYTH7` or `FYT.v.0` would be a guess. `raw_symbol` is the symbol the exchange published.
The instrument class of an ICS row is a spread. CME's instrument type for these books is
IV.

`ohlcv-1m` is a trade aggregate. A minute with no ICS trade has no bar. The sub-tick
matches CME describes are inside the trade price when a trade occurs, and they are
invisible in a bar that does not exist. Quoted width needs `bbo` or `mbp`. The desk's
`bbo-1s` file is the six outrights from August 2025 through November 2026. It is not an
ICS quote file.

**Effect size and sample.** RV-A is an instrument. It has no return. The measured return
that would have to clear this instrument's cost is CRV-1's, and that return is on the
2s10s, whose listed name is TUT. See RV-B.

**Events a year.** The market prints on the order of 19,000 five-year/ten-year spread
tickets a day and about 6,600 ten-year/thirty-year tickets a day, on the tables above.
A desk that trades 1.5 times a day, which is CRV-1's rate, is not limited by that
ticket count. It is limited by the width of the ticket it chooses. TUT's ticket count
was not published.

**MDE.** A width measurement does not use this return MDE. For the return that RV-B
would hang on this instrument, with the planning `s = 0.50` yield bp and Codex's 3,403
development trades,

`MDE = 2.49 × 0.50 / sqrt(3,403) ≈ 0.021` yield bp.

Power is not the constraint. The tick is.

**Does a plausible net edge clear 3× the one-cost round trip?** The one-cost round trip
in yield bp was not found. The scale check says one front-leg tick is already about
0.14 to 0.21 yield bp, which is the book's 3× outright bar, and a crossed round trip is
two of those ticks unless the fill is inside the tick. CRV-1's +0.045 gross is about a
quarter of one such tick. It clears 3× the one-cost round trip only if the effective
ICS round trip is well below 0.045 yield bp. Nothing published shows that.

**Data the desk holds.** One-minute outright futures bars since 2010, and `bbo-1s` for
ZT, ZF, ZN, TN, ZB and UB from August 2025 through November 2026, 07:00–16:59 New York.
`docs/DATA.md` lists CME ICS among the instruments missing from the audited archive.
`docs/DATA_PLAN_STANDARD.md` wave A plans `ohlcv-1m` for the ICS roots from 2010-06-07
on the free Standard tier. A plan is not a file. This pass did not open `data/`. A curve
built from the outright bars is the economic signal. It is not the exchange fill. The
fill has the ratio of that expiry, the implied match, and the daily reset.

**First rule to pre-register.** A measurement, not a return. On the front FYT only
(`FYT 03-02`, quantity 3:2, price ratio 1.5000 on the two expiries in the current file;
the ratio for every earlier expiry is read from that expiry's own listing, including
the 5:3 June and September 2015 contracts):

1. Pull definition, `ohlcv-1m` and, if purchased, `bbo-1s` or `mbp-1` for `FYT.FUT` and
   for the ZF and ZN parents, same sessions.
2. For each New York hour from 08:00 to 15:00, record the quoted width in front-leg
   ticks, the size at the touch, the implied width from the two outrights at the same
   second, and the fraction of ICS trades whose price is inside that implied width.
3. The sample starts the day the quote file starts. There is no 2010–2017 quote window
   in the data the desk holds. Trade bars alone cannot answer the width question.
4. No return, no threshold, no holdout claim. The return holdouts `[crv1]` and the
   calendar holdout stay unspent.

NOB is the second book to measure, with the same statistics, because it is in the
published top five and it is smaller. TUT and BOB are measured only after FYT and NOB,
and only if the desk still wants the 2s10s and the bond-ultra pair. Their absence from
the top five is a reason to measure them later.

**Correlation with EOM-1, OPS-1, FOMC-1.** A width study has no position. A later book
that is DV01-neutral and flat on FOMC days has a low expected correlation with EOM-1
(a month-end level), OPS-1 (a purchase-sector level) and FOMC-1 (an outright meeting
drift). CRV-1's losses on FOMC days and on 08:30 release days are a calendar of bad
days for a fade. They are not a shared position with FOMC-1. That expectation is not a
measured correlation.

**Main failure.** The phrase "one cost" is easy to read as "cheaper than the desk's
0.06." The implied market is the sum of two outright markets until a direct order
improves it. One front-leg tick is already about the whole 0.18 bar. The raw quote
resets every afternoon, so a multi-day backtest of the raw ICS price is a backtest of
a session residual.

## RV-B. Mean reversion of those spreads, 5–60 minutes and 1–5 days

**Mechanism.** A curve residual persists when the account that pushed one tenor cannot
finish the hedge in the other tenor immediately, or when a dealer who facilitated the
flow is still long the rich leg. The forced trader is that dealer, or a rebalancing
account whose weights are fixed in DV01 and whose trade is mechanical. If the residual
is information (a data print, an FOMC sentence), there is no one left who must take the
other side, and the fade loses. CRV-1's worst days were FOMC days and 08:30 release
days. That split is the mechanism's own prediction.

The economic curvature factor is slow. Diebold and Li, *Journal of Econometrics* 130
(2006) 337–364, fit monthly Fama-Bliss zeros from January 1985 through December 2000.
Their Table 1 defines curvature as twice the 2-year yield minus the 3-month and the
10-year, and the last three columns are sample autocorrelations at 1, 12 and 30 months.
The curvature row reads 0.896, 0.337, 0.015. A monthly autocorrelation of 0.896 has a
half-life of `ln(2) / −ln(0.896) ≈ 6.3` months. That half-life is a calculation from
their ρ(1). They do not print it. It is a monthly cash fact from 1985–2000. It is not
a 5–60 minute futures half-life after 2015. It does say that a 60-minute hold of
curvature is a very small slice of the factor. CRV-1's +0.045 yield bp is the size one
would expect from a slice that small.

**Best evidence after 2010, in the futures this desk trades.** CRV-1, H1, four
independent studies. Fade the 60-minute DV01-neutral 2s10s move when \|z\| ≥ 2, hold 60
minutes, USD 3,000 DV01 per leg.

| | Development | Validation |
|---|---|---|
| Claude daily net (t), gross per trade | −0.071 (−2.58), +0.042 | −0.054 (−1.09), +0.051 |
| Codex | −0.072 (−2.57), +0.045 | −0.056 (−1.13), +0.050 |
| Gemini | −0.068 (−2.46), +0.045 | −0.055 (−1.11), +0.051 |
| Codex trade count | 3,403 (1.589 a day) on 2,142 sessions | 1,001 sessions in the registry; the trade count is the development figure |

Codex's gross is +0.0448 yield bp a trade in development and +0.0504 in validation.
The one-minute delay cuts the development gross to +0.0284. Gemini's 15-minute
butterfly (5s10s30s) has a gross development t near +20, and about 60 percent of that
survives a one-minute delay. Round 2, at most 20 declared variants each, produced
nothing with a development desk-net t at or above 2.5 and a positive validation. The
reversion is real. The net is negative because each leg pays.

A published multi-year post-2015 study of CME Treasury futures curve reversion, in
yield bp, at 5–60 minutes or at 1–5 days: not found. The academic curvature fact is
monthly and ends in 2000.

A 1–5 day fade of the raw ICS price is the wrong object. The quote is reset to zero
from the 14:00 CT settlement every session. A multi-day study has to use the leg
prices, or the QuikStrike index, with the ratio of that expiry held fixed for that
expiry. CARRY-1 already held the 2s10s for a week, signed by carry, and it was
negative before costs. That is a different rule. It is evidence that a slow 2s10s book
did not pay on this desk.

**Effect size and sample.** The only measured post-2010 effect in the units this desk
uses is about +0.045 yield bp a trade, gross, on the 60-minute 2s10s fade, in both
CRV-1 windows. The 1–5 day effect size in spread bp, after 2015: not found.

**Events a year.** About 1.5 CRV-1 trades a day, so about 400 development trades a
year. The ICS market prints tens of thousands of tickets a day. The strategy does not.

**MDE.** Planning `s = 0.50` yield bp.

| Window | N | Mean at t = 2 | 80 percent MDE |
|---|---:|---:|---:|
| CRV-1 development trades | 3,403 | 0.017 | 0.021 |
| CRV-1 development days, one trade a day, `s = 1.0` (1–5 day assumption) | 2,142 | 0.043 | 0.054 |
| An outright-sized `s = 2.0` on the same 3,403 trades, as an upper bound only | 3,403 | 0.069 | 0.085 |

The measured +0.045 sits above the planning MDE of 0.021, which is why four studies
could see it, and it sits below the outright-sized MDE of 0.085. The curve residual is
quieter than an outright. At an entry threshold of 0.18 yield bp the trade count is
unknown, so the MDE cannot be computed. The average CRV-1 reversion is 0.045, which is
below that threshold, so a rule that waits for 0.18 does not take the average CRV-1
trade. The conditional mean above 0.18 is unpublished.

**Does the plausible net edge clear 3× the one-cost round trip?** The plausible gross
is +0.045 yield bp. Three times the desk's outright round trip is 0.18. Three times one
FYT front-leg tick, on the scale check, is about 0.4 to 0.6. The gross clears neither.
It clears one ICS round trip only when that round trip is well below 0.045. RV-A says
that number has not been measured, and the published tick is larger than 0.045.

**Data.** The outright one-minute bars since 2010 are enough to rebuild the economic
curve, with the ratio of each expiry taken from the listing and not from a full-sample
regression. They are not enough to cost the ICS fill. The spread instruments are in
the Databento parent schema and are absent from the audited archive. See RV-A.

**First rule to freeze, and only after RV-A.** The measured edge is the 2s10s. The
listed 2s10s is TUT, and TUT is not in the published top five. FYT is the 5s10s. It is
the liquid ticket, and it is a different trade. Copying the 2s10s rule onto FYT and
calling it the same test would be a new signal. CRV-1's round 2 already searched
structures, and nothing passed.

The only registration that does not re-open the signal is the frozen CRV-1 H1, filled
as one TUT order:

- Lookback 60 minutes, \|z\| ≥ 2, fade, hold 60 minutes, 2s10s.
- The z-score scale and the DV01 weights are the ones frozen in CRV-1. They are not
  re-estimated.
- The position is one TUT, quantity ratio and price ratio read from that contract's
  own listing (`TUT 02-01` is 2:1 in Z6; `TUT 07-04` is 7:4 in H7; earlier cycles from
  their own files).
- Flat on scheduled FOMC statement days and on 08:30 release days. Those are the days
  CRV-1 already found to be the worst, and using them as an off-switch was inside the
  round-2 search. Say that in the pre-registration. The development sample is the
  sample that chose the rule.
- Cost is the measured TUT round trip from RV-A, in yield bp of the spread. If that
  measurement does not exist, the rule is not registered.
- Windows stay CRV-1's: development through 2018, validation 2019–2022, holdout
  `[crv1]` still unspent and still one-shot. The prior is that the rule fails, because
  +0.045 is below one front-leg tick on the scale check.

A 5s10s fade on FYT is a new pre-registration. I would not write it. The liquid
instrument and the measured residual are different curves.

**Correlation.** A DV01-neutral 2s10s that is flat on FOMC days should have \|r\| below
0.3 with EOM-1, OPS-1 and FOMC-1. The overlap with those sleeves is the calendar of
days the fade is turned off, not the position. That correlation has not been computed
on a TUT fill, because the fill does not exist yet.

**Main failure.** The edge that was measured is smaller than one front-leg tick, and
the quote one would be tempted to backtest resets every session. A 1–5 day mean
reversion of the raw ICS price was not found because that price is not a multi-day
level.

## RV-C. Trade only the rich or cheap leg of a 2s5s10s fly

**Mechanism.** The idea is to avoid paying three legs. The trader sells the rich leg,
or buys the cheap leg, and holds the level, slope and whatever else the hedge would
have removed, for a short time, on the hope that the residual converges before the
factor moves. The person who is forced, if anyone is, is the same dealer as in RV-B.
Dropping the hedge does not create a new forced flow. It replaces hedge cost with the
variance of the outright.

**Best evidence.** A paper, or a desk study, that trades only the rich or cheap leg of
a Treasury futures fly and beats paying all three legs, after 2015: not found.

What was found is the hedged version, and it failed.

- FLY-1, Codex, weekly ZT–ZF–ZN, value plus carry, USD 3,000 per yield bp. Development
  +0.130 yield bp a week (NW t 0.81, 239 weeks). Validation −0.139 (t −0.61, 208
  weeks). The gross validation mean was already negative. The paired gain over a static
  long-belly book was +0.017 a week in development (t 0.13) and −0.177 in validation.
- Duarte, Longstaff and Yu, author manuscript, report after-cost Sharpes of 0.52 to
  0.76 for swap flies, 1988–2004. They entered on 5–10 bp dislocations from a
  two-factor affine curve and could hold until convergence or for 12 months. Swaps,
  multi-month, hedged, and the sample ends before 2015. That is the closest "trade the
  fly" evidence, and it is not a single-leg futures trade at 5–60 minutes.
- CRV-1's butterfly gross is real at 15 minutes and does not survive two or three desk
  legs. The FINAL's one-order alternative is an ICS, which is RV-A and RV-B, not a
  naked leg.
- ZT, ZF and ZN are roughly a 2-year, a 5-year and a 7-year futures fly. A cash
  2s5s10s fly needs the ultra 10-year (TN) as the long leg. A study that labels
  ZT–ZF–ZN as 2s5s10s is a different fly.

**Effect size and sample.** No single-leg effect size was found. The hedged weekly
fly is +0.130 yield bp a week in development and −0.139 in validation. The intraday
hedged curve reversion is +0.045 yield bp a trade. Putting the entire +0.045 into one
leg would be an optimistic assignment, and it would still miss a 0.06 outright round
trip and the 0.18 bar.

**Events a year.** FLY-1 scores every week, about 52 decisions a year, with turnover
of about 1.5 to 2.2 units a year in Codex's table. That is a slow book. An intraday
single-leg version of CRV-1 would have about 400 trades a year and would carry outright
risk on each of them.

**MDE.** Use the outright daily assumption of 6 yield bp as the honest noise of an
unhedged leg, and a one-hour slice `6 × sqrt(60/390) ≈ 2.4` yield bp if variance scales
with time through a 6.5-hour day. That scaling is an assumption.

| Book | N | s | 80 percent MDE |
|---|---:|---:|---:|
| One-hour single leg, CRV-1 development trade count | 3,403 | 2.4 | 0.10 |
| FLY-1 development weeks, weekly net | 239 | the study's own t and mean imply a wide week; the t is 0.81 on +0.130 | the study already ran; it missed t of 1.5 |

A 0.045 yield bp tilt against a 2.4 yield bp hour is about 2 percent of the noise of
the position. The MDE of 0.10 on 3,403 trades says a true 0.045 is below what an
unhedged book can detect. The hedged book can detect it, and then the hedge costs
more than the edge.

**Does it clear 3× the one-cost round trip?** The one cost here is the desk's outright
round trip, about 0.06, and 3× is 0.18. No measured single-leg edge clears 0.18. The
hedged edge of 0.045 does not clear 0.06 either. Paying one leg is cheaper than paying
three. The thing that is cheaper is also a different bet, and the different bet is
mostly duration.

**Data.** Outright one-minute bars since 2010 are sufficient to build the fly residual
and to trade one leg. No spread instrument is required. That is the only card in the
five for which the held outright panel is the right panel.

**First rule to freeze.** I would not pre-register one. If a registration is forced,
it has to be worse than the hedged rule on purpose, and it has to say so:

- The fly is ZT, ZF, TN (the 2s5s10s futures fly, not ZT–ZF–ZN).
- The residual and its 60-minute z-score are frozen on 2010–2017 only. TN is thin in
  the early years; the development window starts when TN's own volume is continuous,
  and that date is read from the definition file rather than assumed.
- Trade only the leg with the largest contribution to the residual, one outright,
  USD 3k DV01, hold 60 minutes, \|z\| ≥ 2, fade.
- Cost `desk-v1` on that one leg.
- Kill if development net ≤ 0. The prior is that factor variance swamps the residual.
  Validation 2018–2021, holdout 2022–2025. This is a new holdout. It is not `[crv1]`.

**Correlation.** High with EOM-1, OPS-1 and FOMC-1. The position is outright duration
for an hour, and those three sleeves are duration on known days. A book that admits
sleeves at \|r\| < 0.3 should expect this one to fail the cap. The hedged fly would have
had a low correlation. The hedged fly is the trade that already failed, and it paid
three legs.

**Main failure.** The hedge was the point of the trade. Removing it to save the
round trip leaves the level factor, and the level factor moves by whole basis points
while the residual moves by hundredths.

## RV-D. ZN against a fitted value from ZT, ZF, ZB, and SR3

**Mechanism.** If one tenor is the place where the next piece of information lands, a
residual of the others on that tenor is a lead, and a trader who is slow on the quiet
tenor is the forced counterparty for a few minutes. If the tenors move together inside
the same second, the residual is a mispricing only when the hedge ratio is wrong, and
the lead is zero.

**Best evidence.** Dobrev and Schaumburg, Liberty Street Economics, 19 August 2015,
measure cross-market trading with millisecond stamps. Cash (BrokerTec, Secaucus) and
CME futures (Aurora) co-trade at about ±5 milliseconds, the microwave hop. Sometimes
futures lead cash. Sometimes cash leads futures. The 5-year and the 10-year cash notes,
on the same platform, peak at a zero offset: about 8 percent of activity on a normal
day in October 2014, and up to about 15 percent on 15 October 2014. The 5-year and
10-year futures also peak at zero, with a wider millisecond smear. From 2004 to 2006
there was essentially no simultaneous 5-year/10-year cash trading; after the March
2012 matching-engine upgrade the share more than doubled, and by mid-2013 it was
around 10 percent. That is co-trading at a zero lag. It is a description of how tight
the curve is at high frequency. It is not a one-minute lead, and it has no yield-bp
mean for a residual a desk could hold.

A documented lead of one Treasury futures tenor over another at a one-minute horizon,
after 2015, with an effect size in yield bp: not found.

Diebold and Li's curvature half-life, about 6.3 months on monthly data through 2000,
says the factor a residual is made of does not turn over inside an hour. CRV-1 is the
desk's own measurement of the intraday residual, and its gross is +0.045 yield bp.
Brandt and Kavajecz, *Journal of Finance* 59 (2004), is the standard citation for cash
order flow moving Treasury yields on the same day, with the move treated as a permanent
impact rather than a bounce. The working-paper PDF did not open on the retry in this
pass, so no coefficient from that paper is used. A permanent impact is the wrong sign
for a fade.

SR3 cannot enter a 2010–2017 rule. The slow-sleeve cards date the contract from May
2018. This pass did not re-open the listing notice, so the first session is whatever
the definition file says, and it is not in the development window.

**Effect size and sample.** Not found at the one-minute horizon. The nearest measured
number remains CRV-1's +0.045 yield bp on a 60-minute curve move, which is a
contemporaneous residual fading, not a lagged lead.

**Events a year.** Unknown once the entry is "the residual exceeds 0.18 yield bp."
CRV-1's 1.5 trades a day are the trades whose average reversion is 0.045. A 0.18
threshold sits above that average. How many minutes clear 0.18 is a property of the
residual's tails, and those tails have not been counted without a fitted model. Fitting
the model on the full sample and then counting would be lookahead.

**MDE.** Cannot be computed. `N` at the 0.18 threshold is unknown. Using CRV-1's 3,403
trades would describe a different rule, the \|z\| ≥ 2 rule, whose mean is below the
threshold this rule requires.

**Does the plausible net edge clear 3× the one-cost round trip?** The plausible gross
that has actually been measured, +0.045, does not clear 0.18. A rule that enters only
above 0.18 needs a conditional mean above 0.18 just to tie the bar before costs, and
that conditional mean is unpublished. Two legs (ZN and the hedge) would make the bar
higher. One ICS leg brings the question back to RV-A, where one tick is already about
0.18.

**Data.** One-minute ZT, ZF, ZN and ZB since 2010 are held and are the right panel for
a residual that excludes SR3. SR3 is in the download plan and was missing from the
audited archive described in `docs/DATA.md`. The ICS books are not required to compute
the residual. They are required to claim a one-cost fill. A full-sample regression or
a full-sample PCA loading is lookahead. Coefficients have to be fit on development
only, stored, and applied forward.

**First rule to freeze.** I would not pre-register it. The rule, if it is written
down so that nobody writes a looser one later:

- Dependent variable: the 60-minute ZN yield change.
- Regressors: the 60-minute yield changes of ZT, ZF and ZB. No SR3 in this rule.
- Coefficients estimated on 2010–2017 only, causal (the row at t uses prices
  timestamped at or before t).
- Enter when the absolute residual exceeds 0.18 yield bp. Fade it. Hold 60 minutes.
  Flat on FOMC statement days and on 08:30 days.
- Cost: two outright desk round trips if the hedge is legged, or the measured ICS
  round trip if the expression is one listed spread. The expression of ZN on ZT, ZF
  and ZB is not one listed ICS. It is a package. Costing it as one tick would be a
  second assumption.
- Kill if the development net mean is ≤ 0 or if the trade count is too small for the
  MDE to sit under 0.18. Validation 2018–2021. Holdout 2022–2025, a new holdout.
- A second rule that adds SR3 starts at the first SR3 session and has an empty
  2010–2017 window. It is not this rule.

**Correlation.** A residual that is orthogonal to ZT, ZF and ZB by construction, on
the development fit, should have a low correlation with level sleeves. The orthogonality
dies as soon as the development betas are wrong for 2022–2025, and the leftover is
duration, which correlates with FOMC-1, EOM-1 and OPS-1. I would estimate that
correlation on validation before any holdout, and I would drop the sleeve if \|r\| with
any of the three is 0.3 or higher.

**Main failure.** The high-frequency evidence says the tenors trade together at a zero
lag, inside a few milliseconds. The one-minute residual is then a noisy hedge error.
The entry bar of 0.18 yield bp is larger than the reversion this desk has measured.

## RV-E. Calendar rolls and basis, only if they pay one cost and are still open

**Mechanism, and why the tested versions failed.** Into first notice, asset managers
who are long the front contract sell it and buy the next one. The listed calendar
(front minus next) cheapens while open interest leaves the front. ROLL-2 traded that
mechanism as one listed spread, which is already one cost, and it missed the
development t gate.

The spread does fall. On development roll dates the steps are FND−6 to FND−5, −0.080
yield bp of the front leg (t −4.5); FND−5 to FND−4, −0.102 (t −2.8); FND−4 to FND−3,
−0.059 (t −1.9). In validation the fall moved earlier (FND−7 to FND−6, −0.087, t −4.0).
The window from FND−6 to FND−3 was chosen after those steps were seen. A rule on that
window needs its own registration. This card does not write it. Thirty-four roll dates
cannot detect a net of 0.07 to 0.10 yield bp cleanly. ROLL-2's own realised development
MDE, at the measured roll-date standard deviation of 0.447 and at the t = 1.5 gate, is
0.115 yield bp. H1's +0.099 sits between the prior MDE (0.075, on a standard deviation
of 0.29) and that realised MDE.

**What would have to be different from the rejected rules.**

- ROLL-2 already paid one listed-spread cost (`spread-v1`: one spread tick plus USD
  2.50 per contract per leg). Development net +0.099 (t 1.39 on 34 dates, gate 1.5),
  2015–2018 +0.012, validation +0.074 (t 0.84). Mean gross about 2.7 spread ticks.
  The legged stress was negative (−0.157, t −2.28). A new calendar rule that legs the
  outrights pays more, not less. A new calendar rule on the same FND−10 to FND−2
  window repeats a rejected test. The migration window was looked at.
- RREV-1 faded the five-session move into that window. The move continues. Validation
  −0.257 yield bp a traded roll, roll-date t −3.15. A continuation rule was visible in
  validation. Registering it from that look would spend the sample that suggested it.
- CSR-1 is calendar-residual mean reversion, not an ICS curve. The ZN arm's gross is
  0.12 times its round trip (51 trades, gross +0.024, net −0.179). The one-cost version
  of "fade a rich calendar" already lost. The legged version was not evidence: the
  deferred contract's price was more than five minutes stale on 65 percent of trades.

The thing that is different, and that was not tested, is a futures-versus-swap package
or a futures-versus-cash package, each as one order.

CME's invoice-swap page describes a package of a Treasury future and a related
forward-starting interest-rate swap, traded on Globex as an intercommodity spread or
submitted as an exchange-for-risk. The page's volume line is a record of 114,000
contracts, USD 16 billion notional, a day in 2019, up 27 percent on the year. That is
2019. No 2025 figure was on the page. The contract-specification PDF was not re-read,
so this card states no tick size. The page says the package is highly correlated with
swap spreads. It is a swap-spread trade. It is not the quarterly roll, and it is not
the cash-futures basis. Eris-versus-Treasury ICS (ETU, EWV, EBN, EYT) are in the same
ratio file, at quantity ratios printed there (ETU 2:1, the others 1:1 on the rows
extracted). The slow-sleeve cards date Eris SOFR swap futures from the 5 October 2020
listing notice. This pass did not re-open that notice. Windows for any of these start
at the listing date. The 2010–2017 window is empty.

The 2026 CME article on Treasury Link (cash on BrokerTec against the future, as one
order) was not read in full. No claim about its width, its go-live status, or its cost
is taken from it. Cash Treasuries are not in the held data. The true cash-futures basis
remains blocked.

**Effect size and sample.** The calendar effect that was measured is the ROLL-2 gross
of +0.189 yield bp a contract-roll in development and a net of +0.099 after one spread
tick, on 102 contract-rolls (34 dates). The invoice and Eris packages have no measured
holding-period yield bp in this repo.

**Events a year.** Four roll dates a year, three roots in ROLL-2, so twelve
contract-rolls a year. Invoice volume of 114,000 contracts a day in 2019 is the
market, not a strategy. A strategy's trade count was not found.

**MDE.** ROLL-2 already computed it. At the measured development roll-date standard
deviation of 0.447 and 34 dates, the MDE at the study's t = 1.5 gate is 0.115 yield bp
of net, and +0.099 did not clear that gate. The 80 percent MDE from the formula in the
preamble is larger (`2.49 × 0.447 / sqrt(34) ≈ 0.19`). Adding years does not repair a
window that was used to pick a shorter sub-window. An invoice study has no MDE until a
holding-period mean and a standard deviation exist.

**Does the plausible net edge clear 3× the one-cost round trip?** ROLL-2's net of
+0.099 is the result after one spread cost, and it did not clear the study's own t
gate. Three times the desk's 0.06 is 0.18, and +0.099 is below 0.18 as well. The
invoice package is quoted as a swap spread. Whether its round trip is below a third of
a plausible edge is unknown, because the edge is unknown.

**Data.** Listed calendar spreads of ZN, ZB and UB were available to ROLL-2, so that
panel exists for the rejected test. Invoice and Eris roots are in the Standard-tier
plan. Bar counts were not confirmed on disk in this pass. Cash versus futures needs
cash, which is not held.

**First rule to freeze.** None of the calendar rules. The FND−6 to FND−3 shortcut is
the one that must not be registered from this note.

An invoice or Eris-Treasury rule belongs to the slow swap-spread sleeve, and only
after the instrument is confirmed still listed and the settlements are on disk:

- One listed invoice spread, or one Eris-versus-Treasury ICS, at the tenor whose
  listing is continuous.
- The signal, the hold and the cost are written in that sleeve's pre-registration,
  with the first window equal to the listing date.
- This card does not choose the sign or the hold. Choosing them here would be a second
  study of a book this file did not test.

**Correlation.** A roll book overlaps quarter-end, and first notice often sits on
quarter-end, so it overlaps EOM-1. That is one reason ROLL-2 was never a clean
diversifier. An invoice book should correlate with the slow swap-spread sleeve and
should be checked against EOM-1, OPS-1 and FOMC-1 before admission. The CME page's
"highly correlated with swap spreads" is the relevant sentence. A number for \|r\| with
the three live sleeves was not computed.

**Main failure.** The one-cost calendar trade has already been run. It earned less
than the gate on 34 dates, and the sharper window was selected after the fact. The
packages that really are a different one-cost trade are swap spreads, and they are a
slow book with a 2019 volume quote and no holding-period result.

## Rank

The score is whether a new sleeve adds a return the book does not already have, after
one cost, with a sample that can see the effect. RV-A is first because it is the
measurement the other four need. It is not a return.

| Rank | Card | Why it is here |
|---:|---|---|
| 1 | RV-A, FYT then NOB, as a width measurement | The liquid tickets are 5s10s and, second, the 10s30s complex. One front-leg tick is about 0.14 to 0.21 yield bp on the stated assumptions. Until the quoted width and the inside-tick fill rate are measured, every return card is a guess about the cost |
| 2 | RV-B, the frozen 2s10s fade, filled as TUT | The only measured post-2010 effect is +0.045 yield bp gross. It is real, it is smaller than one tick on the scale check, and its listed ticket is TUT, which is outside the published top five. Registered only if the TUT round trip comes in well below 0.045. The prior is that it does not |
| 3 | RV-E, invoice or Eris-Treasury, inside the slow swap-spread sleeve | A genuine one-order package, and a different bet from the roll. Volume on the page is a 2019 record. No holding-period yield bp. Empty before the listing date. The calendar rules stay closed |
| 4 | RV-D, the one-minute ZN residual | The cross-tenor evidence that was found is a zero lag at milliseconds. The 0.18 entry sits above the reversion this desk measured. `N` is unknown |
| 5 | RV-C, the naked fly leg | The hedged fly failed (FLY-1). Dropping the hedge saves rounds trips and keeps the level factor. Expected correlation with the duration sleeves is high |

## What I would pre-register first

Two names, and the second one is not a return.

1. **FYT width, then NOB width.** The rule in the RV-A card. Quoted width, size at the
   touch, and the share of trades inside the implied sum of the two outright widths,
   by New York hour. The sample is the quote file's sample. No 2010–2017 pretence.
   No P&L. No holdout.

2. **Nothing, until that width is a number.** The second slot stays empty on purpose.
   A return sleeve is justified only if the measured one-spread round trip is
   materially below the +0.045 yield bp CRV-1 already earned gross. If that happens
   for TUT, the return registration is the frozen CRV-1 H1 filled as one TUT, with
   the ratio of each expiry, flat on FOMC and 08:30, and with `[crv1]` still the
   one-shot holdout. If it happens for FYT and not for TUT, FYT is a new 5s10s rule
   and I would still not write it from this card, because the signal search was spent
   on CRV-1. If the width is never measured, neither return is registered.

I would not pre-register RV-C or RV-D. I would not pre-register a calendar variant of
ROLL-2, RREV-1 or CSR-1. The invoice and Eris packages wait for the slow swap-spread
pre-registration, and they are not one of these two.

## Gaps

- No published table of ICS quoted width or size at the touch, by hour or in
  distribution. The NON 2-lot bid against a 375-lot offer is one screenshot in the
  2023 article.
- CME says fills are frequently inside the standard tick. No fraction was found.
- The yield-bp value of one FYT tick is a scale check under a stated duration and
  price. It moves with the CTD. It is not a CME figure.
- The overview PDF's two ADV columns both extract as "2025 ADV". The review file
  labels a near-duplicate "2026 ADV" and names the columns legs and spreads. The year
  labels disagree. TUT and BOB are in neither top five. That is not a printed ADV of
  zero.
- Highlight colors for new versus fixed ratios did not survive the text extract of
  the ratio PDF. TUT and BOB already differ between the December 2026 and March 2027
  tables, which is enough to show that a single ratio is unsafe.
- No Databento page was found that prints a Treasury ICS `raw_symbol`. Parent symbols
  `FYT.FUT` and the others follow the documented parent rule. Whether those files are
  on disk was not checked. The audited archive in `docs/DATA.md` did not have them.
- No post-2015 published yield-bp mean was found for 5–60 minute or 1–5 day reversion
  of CME Treasury futures curves. CRV-1 is internal. Diebold and Li's half-life is
  monthly, 1985–2000.
- No comparison of one fly leg against three fly legs was found.
- No one-minute cross-tenor lead with a yield-bp mean, after costs, was found.
  Dobrev and Schaumburg are milliseconds and a zero lag.
- Brandt and Kavajecz (2004) is the usual cash order-flow citation. The PDF did not
  open on the retry, so no coefficient from it is used.
- The invoice minimum tick was not re-read from the specification PDF. The 114,000
  contract figure is 2019. Treasury Link's 2026 article was not read in full. SR3's
  first session was not re-read from a CME notice.
- X search returned descriptions of which spreads people watch (TUT, FYT, NOB) and
  one day's comment that the TUT flattened. It did not return a measured width, a
  touch size, or a post-2015 mean reversion in spread bp. The PolarityRadio thread
  is a multi-asset forecast with no sample and no cost. Grades are in `sources.md`.
- Gemini DR#17's per-rule edges are unverified and are not used.
- A full-sample z-score, PCA loading, or regression of ZN on the other tenors would
  look through the holdout. Any later study fits those on development only.
