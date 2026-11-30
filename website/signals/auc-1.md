# AUC-1 · Treasury auction price pressure

<span class="badge pre-registered">pre-registered</span> &nbsp; Book B (intraday, hours) &nbsp;·&nbsp;
ZF, ZN, ZB, UB on 5- to 30-year auctions &nbsp;·&nbsp; updated 2026-11-30

!!! abstract "In one sentence"
    Every Treasury coupon auction adds billions of dollars of duration at a time known weeks
    ahead; dealers sell before the 13:00 ET close and buy back after the results, so yields rise
    into the auction and fall after it. We test whether trading that pattern in futures pays after
    costs.

!!! info "Status of this page"
    This chapter is the **pre-registration**, fixed on 2026-11-30 before any auction-day return was
    computed. Results are filled in after the four independent studies (Codex, Grok, Gemini,
    Claude), the critique round and the aggregation.

## 1. The idea

The US Treasury sells new 2-, 3-, 5-, 7-, 10-, 20- and 30-year securities at monthly auctions;
bids close at 13:00 ET and the results come out a minute or two later. The supply is fully known in
advance, yet it moves prices. Dealers, who take a large share of each auction, have limited room on
their balance sheets: they sell or hedge in the hours before the auction and buy back once they know
their allotment.

Fleming, Liu and Nguyen (Federal Reserve Bank of New York Staff Report 1188, 2026) measure this
minute by minute over 33 years (1991-2024) of interdealer cash Treasury data. Yields of the
on-the-run security rise in the 180 minutes before the close and fall in the 180 minutes after the
results: 0.7-1.2 basis points of yield in total, 0.3-0.9 since 2015. The pattern is absent on
matched days without an auction and around FOMC and payroll announcements, and order flow (net
selling before, net buying after) explains most of it.

The question for us: do Treasury **futures** show the same inverted V, and is it big enough to pay
for crossing the spread twice?

## 2. Data in

| Input | Source | Known at |
|---|---|---|
| Auction calendar: date, tenor, closing time, new issue or reopening, size | Treasury FiscalData (`configs/calendars/treasury_auctions_notes_bonds.csv`) | days before the auction |
| Auction results: yields, bid-to-cover, awards by bidder class | same | after the results (we use them only from close + 5 min) |
| FOMC statement days | Federal Reserve calendars (`configs/calendars/fomc_dates.csv`) | in advance |
| Front-contract 1-second trade bars, 09:45-16:30 ET | Databento CME Globex (study extract) | bar start + 1 s |
| Tick size by contract and date | Databento definitions (`instruments`) | static |

## 3. Step by step

!!! example "Recipe (pre-registered, `research/signals/AUC-1/README.md`)"
    1. **Auctions.** Nominal fixed-coupon note and bond auctions closing at 13:00 ET; excluded:
       FOMC statement days, early-close sessions, degraded data days.
    2. **Future.** 5-year → ZF, 7-year → ZN, 10-year → ZN, 20-year → ZB, 30-year → UB (2- and
       3-year → ZT are tested separately: their costs are too high to pass).
    3. **Pre-leg.** Sell one unit of duration risk at the first trade from 10:00:00 ET; buy it back
       at the last trade before 12:59:00.
    4. **Post-leg.** Buy one unit at the first trade from 13:05:00 (results are out); sell at the
       last trade before 16:05:00.
    5. **P&L.** Price change in basis points of each leg, divided by the contract's duration
       (ZF 4.1, ZN 6.3, ZB 13.5, UB 18.5) so every tenor is measured in basis points of yield.
    6. **Costs.** One tick plus USD 2.50 per leg, at that day's price.

## 4. The decision

A calendar rule, no forecast: on every eligible auction day, short the auctioned tenor's future from
10:00 to 12:59 ET and long it from 13:05 to 16:05 ET. *Results pending.*

## 5. Costs and execution

Two round trips per auction. In yield terms: ZF about 0.42 bp, ZN 0.45, ZB 0.34, UB 0.23 (2-year on
ZT about 0.8 bp, which is why the short end cannot pass). Our prior, written down before the test:
the effect exists in futures but is smaller than in the on-the-run cash bond, so the net is close to
zero, best on the 30-year.

## 6. Results

*Pending.* Windows, fixed now:

| Window | Dates | Use |
|---|---|---|
| Development | 2010-06-07 to 2018-12-31 | all design work |
| Validation | 2019-01-01 to 2024-07-31 | confirm, no re-tuning (ends with the paper's sample) |
| Holdout | 2024-08-01 to 2026-11-20 | after the paper's sample; run once, by Claude |

## 7. Robustness (planned)

Control days (same weekday a week before and after, no auction, same clock times); each leg
separately; each tenor; 30-, 60-, 120- and 180-minute windows; post-leg start 2, 5 or 10 minutes
after the close; dealer share, concession size, new issue versus reopening and auction size as
conditioners; minutes days and month-ends dropped; 1.5-tick costs.

## 8. Kill criteria

Rejected as a trade if the development mean net is ≤ 0 or its t-statistic is below 2, or the
validation mean net is ≤ 0, or control days show at least half the effect with t ≥ 2. If the gross
effect exists but does not pay, the status becomes *watch* (a supply-timing conditioner).

## 9. How we got here

*Pending.*

## 10. Reproduce

*Pending:* the notebook and commands.
