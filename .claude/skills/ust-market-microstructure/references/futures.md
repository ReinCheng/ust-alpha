# Treasury futures

Outright face, tick, quote scheme, delivery group, conversion-factor month step,
and basket text are the `SPECS` tuple in `scripts/ust_micro.py`. Bloomberg aliases
TU, 3Y, FV, TY, UXY, US, and WN resolve to the same rows. The CME basics page is
the table this tuple was checked against; the live ZN specs page is the override
for that contract's outright tick ($15.625), face ($100,000), and last-trade
clock. If those pages move, change `SPECS` and the tests together.

## Quotes

`110-165` and `110'165` are handle, then two 32nds digits, then an optional
fraction digit.

| Scheme | Roots | Third digit |
| --- | --- | --- |
| eighth | ZT, Z3N | 0-7 means that many eighths of a 32nd. 4 is a half. |
| quarter | ZF | 0, 2, 5, 7 mean 0, 1/4, 1/2, 3/4 of a 32nd. |
| half | ZN, TN | 0 or 5, read as tenths of a 32nd. 5 is a half. |
| plain | TWE, ZB, UB | No third digit. |

A decimal such as `110.515625` is accepted as points. Contract dollars are
points / 100 times face. One ZN tick is $15.625 exactly; two ticks are $31.25.
Do not round the tick to the cent before multiplying by a size.

Spread ticks are not in `SPECS`. On the ZN specs page retrieved for this skill
the calendar spread was 1/8 of 1/32, $3.90625, while the outright stayed 1/2 of
1/32. Read the current specs page for the root you trade.

## Delivery

Sources: CME's Treasury futures delivery-process note, the basis-spreads note,
the ZN specs page, and CME's delivery-process course (the March 2017 example).

The process is three business days and is not shortened: intention, notice,
delivery. For every root:

- First intention (also first position day) is two business days before the
  first business day of the delivery month.
- First notice is the next business day.
- First delivery is the first business day of the delivery month.
- The short's intention deadline is 6:00 p.m. Chicago.

Long group, ZN, TN, TWE, ZB, UB:

- Last trade is the 7th business day before the last business day of the
  delivery month.
- Last intention is two business days before that last business day. Last
  notice is the next-to-last business day. Last delivery is the last business
  day.
- The ZN specs page says trading terminates at 12:01 p.m. Chicago. The script
  stores that clock on every long root and says to confirm it per root.

Short group, ZT, Z3N, ZF:

- Last trade is the last business day of the delivery month. The pages used
  here do not state a 12:01 p.m. stop for these roots. The script leaves the
  clock empty.
- Last intention is the first business day of the next month. Last notice and
  last delivery are the next two business days, so last delivery is the third
  business day of the following month.

The default holiday set is a research calendar: New Year's Day, MLK Day,
Presidents Day, Good Friday, Memorial Day, Juneteenth from 2021, Independence
Day, Labor Day, Thanksgiving, and Christmas, with Saturday observed Friday and
Sunday observed Monday, plus the Friday before a Saturday New Year. Columbus
Day and Veterans Day are not in it, because the recommended close changes by
year. Good Friday is sometimes only an early close. Pass `--extra-holidays` or
`--drop-good-friday`. This set is not the CME product calendar.

Worked checks locked in the tests: ZN June 2022 first intention 27 May (Memorial
Day is 30 May), first notice 31 May, last trade 21 June (Juneteenth observed 20
June). ZF June 2022 last trade 30 June, last intention 1 July, last delivery 6
July (4 July is a Monday). March 2017 first intention is 27 February, the
example on CME's delivery course. ZN June 2026 last trade is 18 June because
Juneteenth is Friday 19 June.

## Roll

Quantitative Brokers (1 February 2022) describes the roll as concentrated in the
two to four days before first intention, with longs wanting to be done by
6:00 p.m. Chicago on first intention because that is when they can be assigned.
`roll_window_start` is five business days ending on first intention: a research
window around that description, not an exchange roll date and not the day open
interest switches. Measure the switch. Do not splice a return across two
contracts.

## Conversion factor, invoice, basis

`conversion_factor` is the CME 6 percent factor. Remaining term is whole years
`n` and whole months `z` after the contract's own rounding (three-month steps
on the long group, one-month steps on the short group), measured from the first
day of the delivery month. The coupon is rounded to the nearest eighth of a
percent, ties up, then the standard discount to 6 percent is rounded to four
decimals. A 6 percent coupon with `z = 0` is 1.0000. The 2024 CME article's
formula graphics did not all come through as text; the function follows the
variable definitions on that page (n, z, v, a, b, c, d). Do not treat an
unrounded intermediate as a published factor.

Invoice principal, before accrued on the delivered CUSIP, is futures points /
100 times factor times face. Gross basis in price points is cash clean minus
futures points times factor. Implied repo is actual/360 simple, with each
intervening coupon reinvested flat to delivery:

`r = (invoice_dirty + sum of coupons - cash_dirty) * 360 / (cash_dirty * days - sum of coupon * days_to_delivery)`.

Rank deliverables by implied repo minus that issue's own repo. The same
financing rate for every issue makes this the same order as implied repo.
Futures DV01 ≈ CTD dollar DV01 / factor, and it ignores the delivery options.

## Sessions and settlement

ZN futures specs: CME Globex Sunday-Friday 5:00 p.m. to 4:00 p.m. Chicago. The
10-year options specs page states a daily maintenance period from 4:00 p.m. to
5:00 p.m. Chicago. The script treats Monday-Thursday 5:00-6:00 p.m. New York
as maintenance, Friday from 5:00 p.m. New York as the weekend, and Sunday
before 6:00 p.m. New York as the weekend. Confirm the minute if a study cares
about the halt itself.

Lead-month daily settlement uses trades from 13:59:30 to 14:00:00 Chicago
(CME client-systems wiki, the settlements-details page, and the daily
settlement time-ranges PDF). That is 14:59:30-15:00:00 New York, and the
clock flags that window inclusive of both endpoints. Early closes move it.

## Outside this table

Cash-settled micro Treasury futures are not in `SPECS`. Read their own specs
page before using a micro tick or a DV01.
