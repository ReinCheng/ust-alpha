# Treasury futures depth and impact: what a larger DV01 order meets

Grok, 2026-12-07. Web note for the book-size question in `research/BOOK_2026-12-07.md`.
The book as described there earns about USD 220 a day per USD 3k DV01 unit, so about
USD 5k a day is roughly 22-23 such units, about USD 66-69k DV01 on one order. Every
verdict so far is sized at USD 3k DV01. This note collects public numbers for what a
larger order in ZF (5-year note futures) and ZN (10-year note futures) meets, and it
records the same facts for ZT, TN, ZB and UB where a page actually printed them.

This note does not use this desk's cost table. It does not estimate that table.

Labels used below:

- **Measured.** A number printed by the source, for the sample the source names.
- **Model.** A formula fitted or extrapolated by the source, not a fill in Treasury futures.
- **Assumption.** A step this note adds. The arithmetic is shown. The step is not a measurement.

A number that was not on a page opened for this note is written as **not found**.

## 1. What was found, in one page

Futures top-of-book size in contracts is public for 2016-2018, as a day average over
regular trading hours, and for six weeks in 2011 as a median for ZN only. It is **not
found** after 2018, and it is **not found** at 08:30-08:35, 10:00, 13:00-13:05,
14:00-14:05, or the 15:00 New York settlement window.

From 2021 onward CME publishes a different object: the average cost, in ticks, of
buying or selling a fixed lot by walking the displayed book (cost to trade). For
2025 that cost is 1.22 ticks for 1,000 ZF lots and 1.03 ticks for 500 ZN lots.
Those are day averages. They are not a 15:00 print.

A 15-minute futures volume share at 15:00 New York, or at any other clock, is **not
found**. The futures daily settlement window itself is 30 seconds: 13:59:30-14:00:00
Chicago, which is 14:59:30-15:00:00 New York. Cash trading on BrokerTec does have
intraday shares. Those shares are reported below and are not used as futures volume.

The only direct study of large futures orders that printed a cost is a CFTC paper on
ZN parent orders of at least 1,000 contracts, February 2012-November 2017. The mean
implementation shortfall is 0.27 price-return basis points, on orders that averaged
about 2,000 contracts and about 80 minutes. The standard deviation is 7 price-return
basis points. That mean is a worked order, not a sweep of the book.

## 2. Contract size, tick, and DV01

### 2.1 Face and tick (measured)

CME's Treasury futures white paper prints the outright contract terms. Ultra 10-year
(TN) is not in that table. TN's tick is taken from CME's February 2021 contract card.

| Root | Face | Minimum price increment | Dollar per tick | Source |
|---|---:|---|---:|---|
| ZT 2-year | USD 200,000 | one-quarter of 1/32 of 1 point | USD 15.625 | CME insights white paper |
| ZF 5-year | USD 100,000 | one-quarter of 1/32 of 1 point | USD 7.8125 | same, and the worked example on that page |
| ZN 10-year | USD 100,000 | one-half of 1/32 of 1 point | USD 15.625 | same |
| TN ultra 10-year | USD 100,000 | one-half of 1/32 of 1 point | USD 15.625 | CME, "Ultra 10-Year Note futures: A $100B Market" (4 Feb 2021) |
| ZB classic bond | USD 100,000 | one 1/32 of 1 point | USD 31.25 | CME insights white paper |
| UB ultra bond | USD 100,000 | one 1/32 of 1 point | USD 31.25 | same |

The same white paper says the 3-year contract is also USD 200,000 face and USD 15.625
per tick. One point is USD 1,000 per contract on the USD 100,000-face contracts and
USD 2,000 per contract on the USD 200,000-face contracts. A calendar-spread tick is
finer than the outright tick. This note uses outright ticks only.

Globex hours on the TN card: Sunday-Friday 5:00 p.m.-4:00 p.m. Chicago, with a break
4:00-5:00 p.m. Chicago. That is 23 hours, 1,380 minutes. The insights white paper
prints the same clock without a timezone label.

### 2.2 Two dated DV01 snapshots (measured, CTD method)

Futures DV01 is the cheapest-to-deliver note's dollar value of one yield basis point,
divided by that note's conversion factor. It moves when yields move and when the
deliverable bond changes. Two CME pages print a full curve. They are not a min-max
over 2010-2026. A 2025 or 2026 CTD table was **not found**.

**December 2016 contracts.** CME, "U.S. Treasury Futures: Practical Concepts." The
page labels the column "DV01 (per contract)" and the CTD. The 2-year figure is marked
as already adjusted to the USD 200,000 contract.

| Root | CTD named on the page | CTD modified duration, years | DV01 per contract, USD |
|---|---|---:|---:|
| ZT | 1-3/8% of 30 Sep 2018 | 1.80 | 39.15 |
| ZF | 1-1/8% of 28 Feb 2021 | 4.11 | 48.64 |
| ZN | 2-1/2% of 15 Aug 2023 | 6.10 | 76.75 |
| TN | 1-5/8% of 15 May 2026 | 8.66 | 116.18 |
| ZB | 5% of 15 May 2037 | 13.89 | 209.89 |
| UB | 3-1/8% of 15 Feb 2042 | 17.22 | 277.38 |

**January 2024, example values.** CME, "Understanding Yield Futures." The page says
these are example values from January 2024, subject to market moves, and points to
the Treasury Analytics tool for a live value. It does not name the CTD. The 3-year
and the 20-year are on the same table and are not part of the six-root list. The
3-year figure is a USD 200,000-face contract, which is why it can exceed the 5-year
figure.

| Contract as labeled by CME | DV01 per contract, USD, January 2024 example |
|---|---:|
| 2-year | 34 |
| 3-year | 53 |
| 5-year (ZF) | 42 |
| 10-year (ZN) | 63 |
| Ultra 10-year (TN) | 91 |
| 30-year (ZB) | 137 |
| 20-year | 163 |
| Ultra 30-year (UB) | 215 |

A third CME course page ("How Can You Measure Risk in Treasuries?") prints an undated
summary (ZT 36.97, ZF 47.94, ZN 76.55, ultra 10-year 115.84, 30-year 213.14, ultra
30-year 289.34) and a separate worked example: March 2017 5-year, CTD 1.375% of
31 May 2021, cash BPV 42.45 per USD 100,000, conversion factor 0.8317, futures DV01
42.45 / 0.8317 = 51.04 dollars per contract. The summary table has no date, so it is
not used for the order counts. The worked example is one more ZF point: USD 51.04 in
that March 2017 basket, against USD 48.64 in December 2016 and USD 42 in the January
2024 example.

The range this note will actually use for ZF is therefore USD 42 (January 2024
example) to USD 48.64 (December 2016 CTD), with the March 2017 worked example at
USD 51.04 sitting just above that. For ZN the range is USD 63 to USD 76.75. Higher
yields in 2024 mean a smaller DV01 and more contracts per dollar of risk. The order
table below shows both, and uses January 2024 when a single column is required,
because that case uses more contracts.

### 2.3 Yield basis points per tick (arithmetic from the two tables)

One tick of futures price, divided by the contract DV01, is the yield move that
matches that tick.

January 2024 example DV01:

- ZF: 7.8125 / 42 = 0.1860 yield bp per tick.
- ZN: 15.625 / 63 = 0.2480 yield bp per tick.

December 2016 CTD DV01:

- ZF: 7.8125 / 48.64 = 0.1606 yield bp per tick.
- ZN: 15.625 / 76.75 = 0.2036 yield bp per tick.

Same price tick, fewer yield basis points when the contract's DV01 is larger.

## 3. Displayed depth

### 3.1 Futures book, 2016-2018 (measured)

CME, "Interest Rate Futures Liquidity Update" (the 2018 update). Average central-limit
order-book size, outright front month only, regular trading hours 7:00 a.m. to
4:00 p.m. Chicago. The page says the best bid/offer spread equalled the contract's
minimum tick for more than 99 percent of each trading day, for every Treasury futures
product. The page does **not** say whether "book size at the best bid/offer level" is
one side, the average of the two sides, or the sum of both sides. The shares in
section 6 use the printed number as the denominator and do not divide by two. If the
printed number is the sum of both sides, every share in that section is about twice
too small.

| Root | Best level, contracts, 2016 | 2017 | 2018 | Best 3 levels, 2016 | 2017 | 2018 |
|---|---:|---:|---:|---:|---:|---:|
| ZT | 3,854 | 38,852 | 99,471 | 13,760 | 74,152 | 131,254 |
| ZF | 596 | 866 | 1,319 | 3,172 | 4,465 | 6,632 |
| ZN | 1,166 | 1,649 | 2,507 | 6,360 | 8,324 | 12,322 |
| TN | 96 | 138 | 246 | 538 | 847 | 1,388 |
| ZB | 154 | 253 | 377 | 843 | 1,309 | 1,898 |
| UB | 50 | 70 | 110 | 309 | 414 | 580 |

The page's own growth column for 2018 versus 2017 matches these cells (ZT best level
+156 percent, ZF and ZN +52 percent, TN +78 percent, ZB +49 percent, UB +57 percent).
The ZT jump from 3,854 in 2016 to 99,471 in 2018 is what the page prints. The page
does not explain it. This note does not invent a cause.

No later CME liquidity review opened for this note printed book size in contracts.
From 2021 the published liquidity statistic is cost-to-trade in ticks (section 4).

### 3.2 Futures book, six weeks in 2011, ZN only (measured)

CME, "Bottom Line vs Top of Book," 3 October 2011. Lead 10-year note futures, median
depth, Monday 1 August through Friday 9 September 2011. The prose says a trader could
"transact well over 250 lots entirely at best bid or offer." The table's first level
is 417 contracts. This is a median, one resting side, not the 2018 average.

| Price level | Contracts at that level | Cumulative |
|---|---:|---:|
| 1st (best bid/offer) | 417 | 417 |
| 2nd | (cell not read cleanly; cumulative 1,434) | 1,434 |
| 3rd | 1,137 | 2,571 |
| 4th | (cumulative 3,639) | 3,639 |
| 5th | 936 | 4,575 |

Same note, one day, not an average: on Friday 5 August 2011, in the two minutes
before the 8:30 a.m. New York employment headline, resting size at the best bid and
offer "fluctuate around 150 contracts," and within 45 seconds after the headline it
is "back to around 250 contracts." That is the only futures print opened here that
sits on an 08:30 clock, and it is one morning in 2011.

Median all-in cost of a 250-lot ZN market order over that six-week window, sampled
through the U.S. day (the note says every 10 seconds from 8:00 a.m. to 5:00 p.m.
New York): USD 16.50 per contract at member exchange fees, USD 16.95 at non-member
fees. At the 2011-era tick of USD 15.625, USD 16.50 is 1.06 ticks. That is a sweep
of 250 lots, not a worked order.

### 3.3 Cash depth, 2019-2023 (measured, not futures)

Fleming, Krogh and Nelson, Liberty Street Economics, 12 February 2024, BrokerTec
on-the-run notes. Depth is the average of the bid side and the offer side, in
millions of dollars of par, averaged through the day and then across 1 January 2019
to 31 December 2023. New York hours, not the full Globex day. This is the cash
interdealer book. It is not ZT, ZF or ZN.

| Price tiers | 2-year, USD million par | 5-year | 10-year |
|---|---:|---:|---:|
| 1 (inside) | 72 | 37 | 33 |
| 3 | 278 | 158 | 145 |
| 5 | 446 | 256 | 237 |
| 10 | 740 | 446 | 426 |

One snapshot, on-the-run 5-year, 15 December 2023, 10:30 a.m.: best bid USD 35
million par, best offer USD 14 million par. One tick on that note is one-quarter of
1/32 of a point. Average bid and offer depth over the full sample are almost the
same (USD 36.4 million and USD 36.6 million for the 5-year). The path, not a second
table of levels: depth fell in March 2020, again in late 2021 and 2022, and again
in March 2023 after the bank failures, then recovered. The same post says cash depth
is higher in New York hours (roughly 7:00 a.m. to 5:00 p.m.) than over the global
day. The minute-by-minute chart has no numbers in the text, so a cash depth at
08:30 or at 15:00 is **not found** either.

A September 2024 Liberty Street post describes the same cash inside-market series
through August 2024 (down in March 2020, again into the 2022 hiking cycle and
March 2023, then up toward early-2022 levels, with a dip in early August 2024). It
does not add a new level in millions. Futures depth for those episodes is **not
found**.

### 3.4 Clocks asked for, and the answer

| Clock (New York) | Futures depth in contracts | What was opened instead |
|---|---|---|
| 08:30-08:35 | **not found** as an average | one ZN morning, 5 Aug 2011, about 150 then about 250 contracts at the touch (section 3.2) |
| 10:00 | **not found** | cash research says volume spikes at 10:00 data releases; no depth figure |
| 13:00-13:05 | **not found** | cash research says auction results shortly after 13:00 are a volume spike; no depth figure |
| 14:00-14:05 | **not found** | nothing numeric |
| 15:00 settlement | **not found** | the settlement window is 30 seconds, not 15 minutes (section 5.3) |

CME's own Treasury Market Profile tool can chart futures depth by time of day. The
help page opened here says the depth history is not public-domain data. Only futures
volume is described as public-domain on that page. The tool was not usable as a source
of numbers.

## 4. Cost to trade a fixed lot (measured sweep of the displayed book)

CME's liquidity-tool note defines cost to trade as the average cost, in ticks, of
buying or selling a fixed number of lots. For a buy, the benchmark that stays fixed
is the top-of-book bid. Size that is not at the best offer is filled at the next
offers. A one-tick market, filled entirely at the offer, therefore costs 1 tick by
this definition: the full spread, measured from the bid, not a half-spread measured
from the mid. From 1 April 2024 the statistic is computed on each book update. Before
that it was a time average inside each second. CME does not compute it when the book
is too thin for the lot.

The annual reviews print one number per product per year. They do not print a clock.

### 4.1 The series used (2022-2025)

The 2024 review prints a header row: 2022, 2023, 2024. The 2025 review's header row
was not in the text extract. Its first two columns match the 2024 review's 2023 and
2024 columns on all nine cells below. This note reads the third column as 2025 on
that overlap. That year label is an inference from the overlap, marked as such.

Cost to trade is for 1,000 lots in ZT and ZF, and for 500 lots in ZN. Average daily
volume is in millions of contracts. Average daily true range is in ticks (high-to-low
range, not a standard deviation).

| | 2022 | 2023 | 2024 | 2025 (overlap label) |
|---|---:|---:|---:|---:|
| ZT true range, ticks | 64.53 | 66.35 | 45.82 | 37.98 |
| ZT ADV, million contracts | 0.68 | 0.81 | 1.01 | 1.04 |
| ZT cost, 1,000 lots, ticks | 1.81 | 1.75 | 1.27 | 1.22 |
| ZF true range, ticks | 81.51 | 73.59 | 52.36 | 46.96 |
| ZF ADV, million contracts | 1.30 | 1.56 | 1.74 | 1.80 |
| ZF cost, 1,000 lots, ticks | 1.85 | 1.58 | 1.24 | 1.22 |
| ZN true range, ticks | 61.52 | 52.65 | 39.62 | 64.68 |
| ZN ADV, million contracts | 1.84 | 1.99 | 2.35 | 2.25 |
| ZN cost, 500 lots, ticks | 1.13 | 1.06 | 1.02 | 1.03 |

Read against section 3.1: a 2025 day-average cost of 1.03 ticks for 500 ZN lots means
the walk past a one-tick spread is about 0.03 ticks, if the spread is one tick. The
"spread equals one tick more than 99 percent of the day" sentence is from 2018, not
from 2025. Under that 2018 fact, 500 ZN lots in 2025 barely leave the touch on a
day-average sweep. For ZF, 1.22 ticks on 1,000 lots is 0.22 ticks of walk past a
one-tick spread, on the same reading.

TN, ZB and UB cost-to-trade and ADV for these years were charts in the same PDFs.
Digits for those three roots were **not found**.

### 4.2 A 2021 baseline, with a conflict

The 2023 review prints 2021 against 2023, and a ratio of cost-to-trade to the daily
true range. Its 2023 true-range and cost cells are close to the table above (ZF cost
1.60 ticks versus 1.58; ZN cost 1.07 versus 1.06; ZF true range 73.21 versus 73.59).
Its volume cells are not close: it prints 2023 average daily volume of 2.22 million
for the 2-year, 3.52 million for the 5-year and 5.65 million for the 10-year. The
2024 review prints 0.81, 1.56 and 1.99 million for the same year. A 10-year ADV of
5.65 million contracts is USD 565 billion of face by itself, which does not sit
comfortably next to the same publisher's statement that all Treasury futures averaged
USD 774 billion of notional a day in 2024 (section 5.1). This note does **not** use
the 2023 review's volume line.

The 2021 cost cells exist only in that file. They are reported here, with that
warning. The percent changes are the file's own.

| | 2021 | 2023 in that file | Change printed |
|---|---:|---:|---:|
| ZT true range, ticks | 15.23 | 65.21 | +328% |
| ZT cost, 1,000 lots, ticks | 1.10 | 1.78 | +62% |
| ZT cost / true range | 11.67% | 3.25% | -72% |
| ZF true range, ticks | 37.01 | 73.21 | +98% |
| ZF cost, 1,000 lots, ticks | 1.20 | 1.60 | +33% |
| ZF cost / true range | 3.92% | 2.52% | -36% |
| ZN true range, ticks | 34.31 | 52.58 | +53% |
| ZN cost, 500 lots, ticks | 1.03 | 1.07 | +4% |
| ZN cost / true range | 3.48% | 2.36% | -32% |

What survives the conflict: from 2021 to 2023 the daily range widened a lot and the
tick cost of a 500-lot ZN sweep did not (1.03 ticks to 1.07). The 2024-2025 table
says the same thing in the other direction. ZN's 2025 true range is 64.68 ticks,
wider than 2024's 39.62, and the 500-lot cost stays at 1.03 ticks. The displayed-book
cost of that lot, in ticks, did not track the daily range.

### 4.3 Those tick costs in yield basis points

Using section 2.3. This is measured ticks times a dated DV01. The DV01 is not from
the same year as every column. January 2024 is the nearest dated DV01 to 2024-2025.
December 2016 is the other snapshot. Both conversions are shown so the yield figure
is not hiding a DV01 choice.

2025 day-average sweep, January 2024 DV01:

- ZF, 1,000 lots: 1.22 ticks × 0.1860 yield bp per tick = **0.227 yield bp**.
- ZN, 500 lots: 1.03 ticks × 0.2480 yield bp per tick = **0.255 yield bp**.

Same ticks, December 2016 DV01:

- ZF, 1,000 lots: 1.22 × 0.1606 = **0.196 yield bp**.
- ZN, 500 lots: 1.03 × 0.2036 = **0.210 yield bp**.

A pure one-tick cross (the spread, if the book is one tick wide and the lot fits at
the offer), January 2024 DV01: ZF 0.186 yield bp, ZN 0.248 yield bp. The 2025
measured costs sit 0.041 and 0.007 yield bp above that one-tick line.

Dollar cost of the published lot, one way, January 2024 DV01. Yield bp times DV01
per contract times lots:

- ZF, 1,000 lots, 0.227 yield bp: 0.227 × 42 × 1,000 = about **USD 9,500**. The lot
  is 1,000 × 42 = USD 42,000 DV01.
- ZN, 500 lots, 0.255 yield bp: 0.255 × 63 × 500 = about **USD 8,000**. The lot is
  500 × 63 = USD 31,500 DV01.

That is one sweep. A round trip that crosses on the way in and on the way out pays
it twice, if both fills look like the day-average sweep. A worked order does not
(section 4.4).

### 4.4 Large worked orders in ZN, 2012-2017 (measured)

Gousgounis, Onur and Tuckman, CFTC Office of the Chief Economist, 29 June 2020.
ZN front-month outright trades, Globex, 15 February 2012 to 30 November 2017. They
rebuild parent orders from child orders in regulatory data. The sample keeps parents
of at least 1,000 contracts. That cut is inside the largest 1 percent of parents
they identified, and it drops orders that take more than a day.

Implementation shortfall is 10,000 times the signed gap between the order's
volume-weighted price and the price just before the first child, divided by that
pre-trade price. The unit is a **price-return basis point**, not a yield basis point.
Positive means the buyer paid more than the arrival price, or the seller received less.

Measured on that sample:

- Mean size about 2,000 contracts. About 40 child orders, about 200 prints, about
  1 hour 20 minutes.
- 95th percentile about 4,500 contracts, nearly 200 children, more than 500 prints,
  6.25 hours.
- Mean shortfall **0.27 price-return bp**. Standard deviation **7**. The 5th to 95th
  percentile runs from about **-9 to +9**. Shortfall is positive on a bit more than
  60 percent of parents.
- A customer order is more expensive than a house order. Traders who trade only
  house accounts have the lowest frontier.
- Relative to a 1,000-lot order, a 1,650-lot order has **46 percent** higher expected
  cost and **21 percent** higher variance of cost.
- For a customer, at sample-mean volatility, the mean-variance frontier of a
  1,000-lot order runs from mean 0.54 and variance 6.28 (most urgent) to mean 0.16
  and variance 15.7 (least urgent end of the plotted range). The paper says a
  5,000-lot frontier is much worse. The 5,000-lot means are in a figure and were
  **not found** as digits in the text.

Yield conversion. For a bond, a price-return basis point divided by modified duration
is approximately a yield basis point. The December 2016 ZN CTD duration on CME's
page is 6.10 years. That duration is the CTD's, not a futures-price duration, so the
step is an **assumption** that the futures price-return maps like the CTD's.

- Mean worked order, about 2,000 contracts: 0.27 / 6.10 = **0.044 yield bp**.
- Urgent customer, 1,000 contracts, frontier mean 0.54: 0.54 / 6.10 = **0.089 yield bp**.
- One standard deviation of shortfall, 7 price-return bp: 7 / 6.10 = **1.15 yield bp**.

The mean is small next to its own dispersion. A single order's shortfall is not
pinned down by the 0.044 figure. An average over many orders is.

Where those sizes sit in DV01, using the two snapshots:

- 1,000 ZN × USD 63 = USD 63,000 DV01 (January 2024). × USD 76.75 = USD 76,750 (December 2016).
- 2,000 ZN × USD 63 = USD 126,000 DV01. × USD 76.75 = USD 153,500.

So the CFTC mean of 0.044 yield bp is a 2012-2017 measurement for a worked ZN order
near the USD 150k row, not for a sweep, and not for ZF. There is no matching ZF study
in the pages opened.

Local slope only, not a fitted power: 1,650/1,000 = 1.65 and the expected cost rises
by a factor 1.46. The elasticity is ln(1.46) / ln(1.65). ln(1.46) is about 0.378 and
ln(1.65) is about 0.501, so the ratio is about **0.76**. That is one interval. It is
steeper than a square-root (0.5). This note does not push it out to 5,000 lots. The
paper's own statement on 5,000 lots is qualitative.

Kyle and Obizhaeva's fixed-income invariance note is a **model**, calibrated on stock
portfolio transitions and then relabeled with Treasury volume and variance. They write
that an average bet in the on-the-run 10-year note or the futures is about USD 20
million of market value, and that a bet of USD 120 million costs about 1 basis point
of value traded. Their "basis point" is a fraction of value, the same family as the
CFTC price-return basis point, not a yield basis point. At a futures price of 120
points, one ZN contract is worth about USD 120,000, so USD 120 million is about
1,000 contracts. Their extrapolated cost, 1 price-return bp, is about 1 / 6.10 =
0.16 yield bp on the December 2016 duration. That is the same order as the CFTC
urgent-customer mean (0.09 yield bp) and larger than the CFTC sample mean (0.04).
It is not a Treasury fill.

## 5. Volume

### 5.1 Daily volume (measured)

From the tables in section 4, 2025 average daily volume is 1.04 million ZT, 1.80
million ZF and 2.25 million ZN. In 2024 the same files print 1.01, 1.74 and 2.35
million. In 2022 they print 0.68, 1.30 and 1.84 million.

Notional, all Treasury futures together, from the 2024 review: **USD 774 billion a
day in 2024**, equal to 109 percent of cash Treasury volume on the comparison they
print (TRACE, with a pre-2019 backfill they describe). A 2025 notional sentence was
**not found** in that review's text.

Check on the 2024 contract volumes, at face, not at DV01. ZT 1.01 million × USD
200,000 = USD 202 billion. ZF 1.74 million × USD 100,000 = USD 174 billion. ZN 2.35
million × USD 100,000 = USD 235 billion. Those three sum to USD 611 billion. The gap
to USD 774 billion is USD 163 billion, which is the room left for the 3-year, TN, ZB
and UB. This note does not split that remainder. It is only a consistency check that
the contract ADVs and the USD 774 billion can live in the same year. The 2023
review's 5.65 million 10-year contracts would be USD 565 billion of face for ZN
alone and fails this check, which is why section 4.2 drops that volume line.

Older anchors, all Treasury futures, not by root:

- 2013: 2.69 million contracts a day (CME insights white paper).
- 2018: 4,234,461 contracts a day, which that page converts as more than USD 474
  billion of face a day (CME 2018 liquidity update).

The rates complex, which includes SOFR and fed-funds futures, is a different and
larger number. The 2024 review's rates section says average daily volume reached a
record 13.7 million contracts a day. The 2025 review's liquidity section says it
topped 14 million for the first time. Those are not Treasury-only.

### 5.2 Share of the day at a clock (futures: not found)

A futures volume share for any 15-minute window, including the window around 15:00
New York, was **not found**.

The flat-day arithmetic, which is an **assumption** and a poor one, is here only so
the table has a denominator that is not invented in silence. Session length 1,380
minutes (section 2.1). A 15-minute slice is 15 / 1,380 = 1.087 percent of the
session. Applied to 2025 ADV:

- ZF: 0.01087 × 1,800,000 = about **19,600 contracts**.
- ZN: 0.01087 × 2,250,000 = about **24,500 contracts**.

Real volume is not flat. The only intraday shares opened for this note are cash.

### 5.3 Cash intraday shares, and the futures settlement clock (measured, cash)

Dyer, Fleming and Shachar, Liberty Street Economics, 22 September 2026. BrokerTec,
on-the-run notes and bonds. Ten-minute windows.

- Around 15:00 New York (14:55-15:05): 2.3 percent of the day's cash volume in 2016,
  3.4 percent in 2020, then a drop after January 2021 when Bloomberg moved its index
  strike from 15:00 to 16:00.
- Around 16:00 (15:55-16:05): 2.5 percent in 2021, 3.5 percent in 2025.
- Month-end days, around 16:00: 11.6 percent in 2021, **20.4 percent in 2025**.
- Month-end days in 2025: the half-hour 15:45-16:15 is more than a quarter of that
  day's cash volume, and about half of that quarter sits in 15:55-16:00 alone.
- The text says the 2016 and 2025 cash patterns both spike at the 08:30 and 10:00
  releases, at auction results shortly after 13:00, and at the index strike. The
  five-minute bar heights are a chart. Digits for 08:30-08:35 or 10:00 were **not
  found**.

CME, "Understanding Yield Futures," gives the cash size inside the 15 minutes that
end at 15:00 New York, because that window is the BrokerTec benchmark used to settle
yield futures. Mean average daily volume, January 2022 through December 2023, in
that 15-minute bin: 2-year USD 398 million par, 5-year USD 805 million, 10-year
USD 668 million, 30-year USD 174 million. Monthly means for the 10-year ran from
USD 446 million to USD 1,021 million. This is cash par, not futures contracts, and
not a share of the cash day.

Futures daily settlement, from CME's settlement-time table: Treasuries use
**13:59:30-14:00:00 Chicago**, which is **14:59:30-15:00:00 New York**. Thirty
seconds. The yield-futures article says the 15:00 New York cash fixing lines up with
that futures settlement. It does not say the futures print a 15-minute volume bin there.

For a book that trades ZF at 15:00 New York on the last session of the month, the
cash evidence says the big cash spike on month-end is now around 16:00, not around
15:00. That is cash. It is not a measurement of the ZF book at 15:00.

## 6. The order table: ZF and ZN

Contract counts use the two DV01 snapshots in section 2.2. Shares of depth use the
2018 regular-hours average in section 3.1, which is seven years before the volume
used beside it. Shares of volume use 2025 ADV from section 4.1. The flat 15-minute
slice is the assumption in section 5.2. Impact is three columns that must not be
averaged together: a measured sweep where the lot matches a published cost, the CFTC
worked-order mean where the size is near that study, and a square-root illustration
that is a model with an assumption standing in for volatility.

### 6.1 Contracts

January 2024 example, the high-yield case (more contracts per dollar of DV01):

| Order, USD DV01 | ZF contracts = DV01 / 42 | ZN contracts = DV01 / 63 |
|---:|---:|---:|
| 3,000 | 71.4 | 47.6 |
| 15,000 | 357 | 238 |
| 30,000 | 714 | 476 |
| 70,000 | 1,667 | 1,111 |
| 150,000 | 3,571 | 2,381 |

Arithmetic: 3,000 / 42 = 71.43; 15,000 / 42 = 357.14; 30,000 / 42 = 714.29;
70,000 / 42 = 1,666.67; 150,000 / 42 = 3,571.43. For ZN, 3,000 / 63 = 47.62;
15,000 / 63 = 238.10; 30,000 / 63 = 476.19; 70,000 / 63 = 1,111.11;
150,000 / 63 = 2,380.95.

December 2016 CTD, the low-yield case:

| Order, USD DV01 | ZF contracts = DV01 / 48.64 | ZN contracts = DV01 / 76.75 |
|---:|---:|---:|
| 3,000 | 61.7 | 39.1 |
| 15,000 | 308 | 195 |
| 30,000 | 617 | 391 |
| 70,000 | 1,439 | 912 |
| 150,000 | 3,084 | 1,954 |

The rest of this section uses the January 2024 counts. They are the heavier load.
At the December 2016 DV01 every count is smaller by 42/48.64 = 0.86 for ZF and by
63/76.75 = 0.82 for ZN, and every share below shrinks by the same factor.

### 6.2 Share of the 2018 displayed book, and of 2025 volume

2018 average size at the best level: ZF 1,319 contracts, ZN 2,507. Best three
levels: ZF 6,632, ZN 12,322. 2025 ADV: ZF 1.80 million, ZN 2.25 million.

| Order | ZF lots | Share of 2018 ZF touch | Share of 2018 ZF top 3 | Share of 2025 ZF day | ZN lots | Share of 2018 ZN touch | Share of 2018 ZN top 3 | Share of 2025 ZN day |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| USD 3k | 71 | 5.4% | 1.1% | 0.0040% | 48 | 1.9% | 0.39% | 0.0021% |
| USD 15k | 357 | 27% | 5.4% | 0.020% | 238 | 9.5% | 1.9% | 0.011% |
| USD 30k | 714 | 54% | 11% | 0.040% | 476 | 19% | 3.9% | 0.021% |
| USD 70k | 1,667 | 126% | 25% | 0.093% | 1,111 | 44% | 9.0% | 0.049% |
| USD 150k | 3,571 | 271% | 54% | 0.20% | 2,381 | 95% | 19% | 0.11% |

Example of the arithmetic, USD 70k in ZF: 1,666.67 / 1,319 = 1.264, so 126 percent
of the 2018 average best level, and 1,666.67 / 6,632 = 0.251, so 25 percent of the
top three levels. 1,666.67 / 1,800,000 = 0.000926, so 0.093 percent of the 2025 day.

Against the flat 15-minute assumption (about 19,600 ZF and 24,500 ZN):

| Order | ZF lots / 19,600 | ZN lots / 24,500 |
|---|---:|---:|
| USD 3k | 0.36% | 0.19% |
| USD 15k | 1.8% | 0.97% |
| USD 30k | 3.6% | 1.9% |
| USD 70k | 8.5% | 4.5% |
| USD 150k | 18% | 9.7% |

These 15-minute shares are **assumptions**. A real 15:00 bin could be several times
larger or several times smaller. The cash month-end spike is at 16:00, not at the
futures settlement, and it is cash (section 5.3). No futures replacement was found.

Reading the depth column, not the volume column: on the 2018 average book, a USD 30k
ZF order (714 lots) is about half the touch, and a USD 70k ZF order (1,667 lots) is
larger than the touch and about a quarter of the top three levels. A USD 70k ZN order
(1,111 lots) is under half the 2018 ZN touch. A USD 150k ZN order is about the whole
2018 touch and about a fifth of the top three levels. The 2025 cost-to-trade numbers
say a day-average sweep of 1,000 ZF lots (USD 42k DV01 at the January 2024 DV01) and
of 500 ZN lots (USD 31.5k DV01) still costs only a small fraction of a tick past the
spread. The book in 2025 may be deeper than the 2018 average. That is a guess. CME
did not print the 2025 depth.

### 6.3 Impact in yield basis points

Three different objects.

**A. Sweep the displayed book (measured at two lot sizes, a bound elsewhere).**
The 2025 day-average cost, converted at the January 2024 DV01, is 0.227 yield bp for
1,000 ZF lots and 0.255 yield bp for 500 ZN lots (section 4.3). For any smaller
order, that figure is an upper bound on a sweep of the same book: a smaller lot
cannot walk further. It is not a lower bound, and it is not a 15:00 number. For any
larger order, CME did not print a cost. The 2018 depth says the ZF order crosses the
average touch between USD 30k and USD 70k, so the unprinted region is exactly the
region the book-size question cares about for ZF.

**B. Work the order for about an hour (measured for ZN near USD 63k-150k DV01,
2012-2017).** Mean 0.044 yield bp at about 2,000 ZN contracts. Urgent customer mean
0.089 yield bp at 1,000 ZN contracts. Dispersion about 1.15 yield bp, one standard
deviation. No ZF number.

**C. Square-root illustration (model plus an assumption).** The CFM futures result
opened here (section 7) is I = Y × daily volatility × (Q / daily volume)^δ, with Y
of order 1 and δ about one-half on small-tick futures and about 0.6 on large-tick
futures, for metaorders from a few hundredths of a percent of a day's volume up to a
few percent. Treasury futures are not broken out in the text that was retrieved. This
note sets Y = 1 and δ = 1/2 as an **assumption inside that stated range**, and it
does not have a Treasury-futures daily yield standard deviation. What it does have is
the 2025 average daily true range, which is larger than a standard deviation. Putting
the true range in the volatility slot **overstates** the impact. The column below is
that overstatement, labeled as such. The true square-root impact is this number times
(daily standard deviation / daily true range), and that ratio was **not found**.

Square root of (lots / 2025 ADV), then times the 2025 true range converted at the
January 2024 tick value.

- ZF true range in yield bp: 46.96 ticks × 0.1860 = 8.74 yield bp.
- ZN true range in yield bp: 64.68 ticks × 0.2480 = 16.04 yield bp.

| Order | ZF, sqrt(Q/V) | ZF illustration, yield bp, if volatility = true range | ZN, sqrt(Q/V) | ZN illustration, yield bp, if volatility = true range |
|---|---:|---:|---:|---:|
| USD 3k | 0.0063 | 0.055 | 0.0046 | 0.074 |
| USD 15k | 0.0141 | 0.123 | 0.0103 | 0.165 |
| USD 30k | 0.0199 | 0.174 | 0.0145 | 0.233 |
| USD 70k | 0.0304 | 0.266 | 0.0222 | 0.356 |
| USD 150k | 0.0445 | 0.389 | 0.0325 | 0.522 |

Example, USD 70k in ZN: lots / ADV = 1,111.11 / 2,250,000 = 0.0004938. The square
root is 0.02222. Times 16.04 yield bp is 0.356 yield bp. This is not a forecast. It
is the formula with the true range shoved into the volatility slot.

### 6.4 One row, written out: USD 70k DV01

This is the row nearest the 22-23 units of USD 3k DV01 in the book note.

**ZF, January 2024 DV01 of USD 42.** 70,000 / 42 = 1,667 contracts.

- 2018 average touch was 1,319 contracts. The order is 126 percent of that touch and
  25 percent of the top three levels (6,632). **Measured depth, 2018, day average,
  not 15:00.**
- 2025 ADV was 1.80 million. The order is 0.093 percent of the day. **Measured.**
- Flat 15-minute assumption: 8.5 percent of that imaginary slice. **Assumption.**
  A real 15:00 share was **not found**.
- Sweep cost published for 1,000 lots, not for 1,667. The published one-way cost is
  0.227 yield bp at this DV01, about USD 9,500 on the 1,000-lot (USD 42k DV01) order.
  The 1,667-lot sweep was **not found**. It is at least that tick cost per contract
  only if the book looks like the book CME averaged; it is not a number this note
  will extend.
- No CFTC-style worked-order study for ZF was found.
- Square-root illustration with the true range in place of volatility: 0.27 yield bp
  one way. **Model plus assumption, and an overstatement of unknown size.**

**ZN, January 2024 DV01 of USD 63.** 70,000 / 63 = 1,111 contracts.

- 2018 average touch was 2,507 contracts. The order is 44 percent of that touch and
  9 percent of the top three levels. **Measured, 2018.**
- 2025 ADV was 2.25 million. The order is 0.049 percent of the day. **Measured.**
- This size is next to the CFTC 1,000-lot customer frontier. Urgent mean about 0.089
  yield bp, sample mean of larger worked orders about 0.044 yield bp, one standard
  deviation about 1.15 yield bp. **Measured on 2012-2017 ZN, worked for about an
  hour, not a 15:00 sweep.** At USD 63 per contract the urgent case is
  0.089 × 63 × 1,000 = about USD 5,600 of implementation shortfall on a USD 63k DV01
  order, before the dispersion. The standard deviation on the same conversion is
  1.15 × 63 × 1,000 = about USD 72,000. The mean is not the risk of one print.
- 2025 sweep of 500 lots (half this order) costs 0.255 yield bp one way, about
  USD 8,000 on USD 31.5k DV01. The 1,111-lot sweep was **not found**.
- Square-root illustration: 0.36 yield bp if volatility equalled the 2025 true range.
  **Overstatement of unknown size.**

**USD 3k, for scale.** ZF is 71 contracts, 5 percent of the 2018 touch. ZN is 48
contracts, 2 percent of the 2018 touch. Both are far inside the lots whose 2025
sweep cost is about a quarter of a yield basis point, and that published cost is an
upper bound for a smaller sweep of the same book, not a measured cost at 50 lots.
A one-tick ZF cross at the January 2024 DV01 is 0.186 yield bp, which is
0.186 × USD 3,000 = about USD 560 one way. Whether the touch is still one tick wide
at 15:00 on a month-end was **not found**. The 2018 statement that it was one tick
for more than 99 percent of regular hours is the closest measurement, and it is not
a 15:00 measurement.

**USD 150k.** ZF is 3,571 contracts, 2.7 times the 2018 average touch and 0.20
percent of the 2025 day. ZN is 2,381 contracts, about the whole 2018 touch, and it
sits on top of the CFTC sample (mean parent about 2,000 contracts, mean shortfall
0.044 yield bp, standard deviation 1.15). The day's volume does not bind either
contract at this size. The displayed touch, on the 2018 average, does bind ZF and
is the whole of the ZN order.

## 7. Impact models, temporary versus permanent, hidden size

### 7.1 Square-root law (model, futures in general, not a Treasury coefficient)

Mastromatteo, Tóth and Bouchaud, writing up the CFM futures sample: about 500,000
metaorders from June 2007 to December 2010, across futures. Impact of a metaorder of
size Q is Y × daily volatility × (Q / daily volume)^δ. They report δ about 0.5 for
small-tick contracts and about 0.6 for large-tick contracts, for Q from a few
ten-thousandths of a day's volume up to a few percent. Y is described as order one.
The text retrieved here plots sterling futures as the example and does not print a
separate Y for Treasury futures. A later Bouchaud note (October 2026) restates the
same formula and the same "Y is order one," and argues about whether the law holds
for an isolated order or only for a stream of orders. Neither page is a Treasury
calibration.

Temporary versus permanent, from the same line of work (Bouchaud's UBS slides, 2020,
opened as the CFM deck hosted by UBS): the square-root piece decays after the order
stops, and a fraction is still there weeks later. The slides do not split that
fraction for Treasury futures. This note does not assign a permanent share.

The square-root object is a mid-price move over the life of a worked metaorder. CME's
cost-to-trade is a different object: the gap between a sweeping buy and the bid, on
the book as it stands, which is mostly the spread when the lot fits. They can be
similar in size by accident. They are not the same measurement. Section 6.3 keeps
them in separate columns.

### 7.2 Icebergs and hidden size (measured as a share of volume, not of the book)

Quantitative Brokers, "Hidden Liquidity in CME Futures," 15 September 2016. Sample
January-July 2016. They compare the quote before a trade with the quote after it,
using CME sequence numbers. Size that reappears above what the trade should have
removed is hidden. Two kinds: a direct iceberg (CME display-quantity / max-show; a
fully hidden order is not allowed), and implied size from spreads that the matching
engine can trade but does not display.

What they print as a number:

- Rates futures as a class: hidden liquidity uncovered "by accident" (the trade was
  not aimed at it) is **5 to 10 percent of daily trading volume**. ZT has less of it
  than the other rates contracts. The figure does not print a separate percent for
  ZF or ZN in the text.
- By comparison, on the same page: equity index and FX about 3 to 5 percent (E-mini
  S&P about 8), liquid energy and metals about 10, agricultural and illiquid energy
  about 15 to 20, and one illiquid natural-gas maturity as high as 26.
- Direct hidden size is usually larger than implied hidden size. In energy, implied
  is larger, because spreads are a bigger part of trading.
- One ZB example, 19 July 2016, September contract: a 15-lot sell hits a 34-lot bid
  made of 6 orders, and the next quote at that price is 119 lots, so about 100 lots
  had been hidden. Refreshed iceberg sizes on the six Treasury futures cluster on
  round numbers (20, 50, and similar). The note reads that as human, not algorithmic,
  order entry.
- CME also implies Treasury inter-commodity spreads into the outright books. A 2023
  CME note says some of those implied quantities are tradable and not disseminated.
  It does not print a Treasury size.

The 5 to 10 percent is a fraction of **volume**, a flow. It is not a statement that
the resting touch is 5 to 10 percent larger than it looks. Multiplying the 2018 book
by 1.10 and calling that capacity would misuse the note. The note also says a trader
who aims at hidden size would likely find more than the accidental fraction. No
aimed-order percent was printed.

## 8. What this does to the USD 70k question

On the numbers that were actually printed:

1. **Daily volume does not bind a USD 70k or even a USD 150k order** in ZF or ZN.
   Those orders are 0.05 to 0.20 percent of the 2025 day. A square-root model with a
   coefficient of order one then says the mid-price move is a few hundredths of one
   day's volatility. The day's true range is about 9 yield bp in ZF and about 16 in
   ZN on the 2025 average, so a few hundredths of a *standard deviation* is well
   under the 0.3 to 0.5 yield bp obtained by pretending the true range is the
   standard deviation.

2. **The displayed touch can bind ZF around this size, on the last book CME printed
   in contracts.** In 2018 the ZF touch averaged 1,319 contracts, and USD 70k is
   1,667 contracts at the January 2024 DV01. ZN's 2018 touch, 2,507 contracts, still
   covered a USD 70k order (1,111 contracts) and was about used up at USD 150k.
   The 2025 cost of a smaller sweep (1,000 ZF, 500 ZN) is only a hair over one tick,
   which says the day-average book in 2025 absorbed those smaller lots at the offer.
   Depth in contracts for 2019-2026 was **not found**, so "the book got deeper" is
   not a measurement. The tick cost of the published lots did not widen from 2022
   to 2025, including in 2025 when ZN's daily range jumped.

3. **A worked ZN order near this size, in 2012-2017, had a mean cost under a tenth
   of a yield basis point and a one-standard-deviation band of about one yield
   basis point.** The mean is the relevant object for a book that repeats the trade.
   The band is the relevant object for one afternoon. Customer orders paid more than
   house orders. ZF was not in that study.

4. **Nothing opened here measures the book at 15:00 New York, on a normal day or on
   the last day of the month.** The futures settlement is a 30-second window. The
   cash month-end spike has moved to 16:00. Using the day-average cost, or the
   day-average 2018 depth, as the cost of an order sent into that window is an
   assumption, and it is the assumption this note will not dress up as a measurement.

5. **Hidden size and implied spreads are real and are not a multiplier on the touch.**
   Rates futures hid on the order of 5 to 10 percent of 2016 volume. That does not
   turn a 1,300-lot touch into a 1,400-lot touch.

The open gap that decides the USD 70k ZF order is a post-2018, time-of-day book:
contracts at the best bid and at the next two ticks, at 14:45-15:00 New York, on
month-end sessions and on ordinary sessions. CME sells that book (the liquidity tool
and Market Depth FIX, from 2017 and from 2009). It is not in the public reviews
opened here.

## 9. Gaps

- Futures depth in contracts after 2018: **not found**.
- Futures depth or volume by the five clocks in the brief: **not found**, except one
  ZN employment morning in August 2011 and the 30-second settlement rule.
- TN, ZB, UB average daily volume and cost-to-trade for 2022-2025: charts only,
  digits **not found**.
- A Treasury-futures square-root coefficient Y, and a split of temporary versus
  permanent impact: **not found**. The general futures result was found.
- A published daily yield standard deviation for ZF or ZN paired with that model:
  **not found**. The average daily true range was found.
- Large-order implementation shortfall for ZF, TN, ZB, UB: **not found**. ZN,
  2012-2017, was found.
- DV01 with a named CTD after December 2016: the March 2017 ZF example, and an
  undated course table. The January 2024 curve is explicit about the month and silent
  about the bonds. A 2025-2026 CTD DV01 was **not found**.
- March 2020 and March 2023 futures depth in contracts: **not found**. The cash path
  was found. The futures tick-cost of a 500-lot ZN sweep was about 1.0 to 1.1 ticks
  in every year from 2021 through 2025 that a review printed.
- This desk's own cost table: not used, and not inferred.
