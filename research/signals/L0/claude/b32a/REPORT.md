# L0 batch 32 screen A (Claude): EXLIQ-1, BILLREOP-1, MARGIN-1

Run id `claude-r0-20261208`, cost `desk-v1` at USD 3k DV01 per order. Binding text: the three card
sections of `research/ideas/gap_scan_2026-12-08/CARDS.md` (Rank 5, 7, 8), the pre-registration
`research/signals/L0/batch_2026-12-08_b32_flows.md` and the common rules of
`batch_2026-12-08_b31_clocks.md`. Code `run_b32a.py`, tests `test_run_b32a.py`.

## Rulings (written 2026-12-08 before any return was computed)

The card text is silent on the points below. Each ruling was fixed before the first run.

### Common

1. **Seal.** Every reader lists only partitions with year <= 2024 and filters rows to dates before
   2025-01-01 before loading. The script asserts after every read that the latest date is before
   2025-01-01, and a test checks the guard.
2. **Windows.** Futures cards: development 2010-06-07..2018-12-31, validation 2019-2022, recent
   2023-2024. BILLREOP-1: development 2018-01-02..2020-12-31, validation 2021-2022, recent 2023-2024.
   A futures event belongs to the window of its trade session (EXLIQ-1: the expiry day, S1: the
   Monday session; MARGIN-1: d+1). A cash event belongs to the window of its auction date, and its
   entry and exit marks must both lie inside that window (the cash readers are bounded by window).
   Events that straddle a window edge are dropped and counted.
3. **Clock.** New York time from tz-aware UTC timestamps with `zoneinfo`. Bars are labelled by their
   start. "The last trade at or before T" is the close of the last bar with volume > 0 that starts
   before T in the same contract and session. If that bar starts more than 10 minutes before T the
   price is stale and the event is dropped (counted).
4. **P&L units (REL-1).** Futures: side x 10^4 x (exit price / entry price - 1) / duration proxy
   (ZT 1.9, ZF 4.5, ZN 6.3, ZB 15, UB 22), in bp of yield per USD 3k DV01. Cash: the pair's P&L in USD
   divided by USD 3k per bp (the DV01 of each leg at entry).
5. **Costs.** desk-v1 through `ustalpha.eval.desk_cost`, never printed. ZT, ZF, ZN and ZB come from the
   extract copy `data/studies/l0b30/desk_cost.toml`. UB (MARGIN-1 S2) and the cash 2-year bucket
   (BILLREOP-1) are not in that copy, so they come from the same desk-v1 table through
   `desk_cost.load()` (the default private file). A futures trade has two orders, the cash pair four.
   Stress: futures pay one tick of the traded contract per order (tick looked up by instrument and
   date in `ref/v1/instruments.parquet`) plus USD 2.50 per contract per round trip (the `tick-v1`
   fee), with contracts = USD 3k / contract DV01 at entry. Cash: desk-v1 x 2.
6. **Excluded sessions (intraday futures).** Scheduled FOMC statement days
   (`configs/calendars/fomc_events.csv`, `scheduled == 1`); SIFMA early closes (rule list: the
   business day before Good Friday, the Friday before Memorial Day, the business day before the
   observed Independence Day, the day after Thanksgiving, the business days before the observed
   Christmas and New Year's Day, united with `cashrv.windows.EARLY_CLOSES` for 2018-2024 and any
   session whose ZN bars end before 15:00 New York); full-closure eves (the session whose next
   weekday is a bond-market holiday from the microstructure skill's `bond_holidays`); `exclude` rows
   of `configs/data_quality.csv`. `flag` rows are not exclusions; missing bars drop the event.
7. **BLS calendar.** `configs/events/us_bls_0830_2009_2026.csv` (all 08:30 BLS releases), rows
   before 2025. It equals the batch 30 extract calendar through 2022 and is the only one that covers
   2023-2024.
8. **Statistics.** Event t: mean / (sd / sqrt(n)), iid across events (every card has at most one
   event per date; MARGIN-1 S2 pools roots into one event per date, which is the date cluster).
   Daily ledger: the event's net booked on its trade session (futures) or the pair's daily
   mark-to-market (cash), zero on other sessions of the window; floored t = mean / max(iid SE,
   NW lag 10 SE, NW lag 21 SE). **The L0 t gate uses the smaller of the event t and the floored daily
   t** (conservative). Sub-periods: 2010-12, 2013-15, 2016-18 (futures), 2018, 2019, 2020 (cash).
   Validation MDE = 2 x sd(development net per event) / sqrt(n), with n the development event rate
   times the validation length (4 years futures, 2 years cash). Cards with fewer than 100
   development events are underpowered and cannot pass L0 on t alone.
9. **L0 gates (development, PROCESS section 1).** t >= 2.0 (ruling 8); net positive in at least 2 of
   3 sub-periods; gross >= 3x the mean round trip; validation MDE <= development net.
10. **Book admission (batch 16, plus batch 31).** Net > 0 in development and validation;
    development t >= 1.0 (ruling 8's t); daily-ledger mean without the five best days > 0 in each
    window; no calendar year above 40% of development net or 60% of validation net; daily
    correlation with the EOM-1 proxy below 0.3; recent net > 0. The recent mean without its five best
    days is reported but is not a gate.
11. **EOM-1 proxy.** `ustalpha.screen.reference.eom1_mtm(sample)` (long ZN over the last three
    sessions of each month, 15:00 marks, net), per futures window. Pearson correlation of the daily
    ledgers on common sessions, development and validation pooled for the gate, each window also
    reported. For the cash card the proxy is clipped to the cash window dates.
12. **Secondaries** are reported with Holm-adjusted p values within each card; H1 alone decides.
13. **Trials.** Every number goes to `trials.jsonl` with a finite value; a statistic that is not
    defined (for example a t with fewer than three events) is left out rather than written as null.

### EXLIQ-1

14. **Expiries.** The distinct expiration dates (New York) of the standard OZN calls and puts in
    `ref/v1/instruments.parquet` (the definitions of `norm/v1/definition/root=OZN/` collected per
    instrument). Thursday expiries (Good Friday weeks) are kept. Expiries whose expiration stamp is
    before 15:00 New York (early-close days) are excluded: the 15:00 settlement and the 15:01 entry do
    not exist. Weekly options (other roots) are not run: they are "reported only" in the card and are
    not in the OZN daily table.
15. **Open interest.** From `ref/v1/daily_stats/root=OZN/` (the per-instrument reduction of
    `norm/v1/statistics/root=OZN/` with each value's `open_interest_at`). For each option of the
    expiring series: the value with the latest `open_interest_at` strictly before 15:00:00 New York
    on expiry day, from a trade date within the previous 7 calendar days. A test asserts that no OI
    used was published at or after 15:00 on expiry day.
16. **Settlement proxy and moneyness.** Volume-weighted close of the 1-second bars of the option's
    underlying starting 14:59:30..14:59:59 (sum close x volume / sum volume); if none traded, the last
    trade before 15:00:00. A call is in the money if strike < proxy - one tick, a put if strike >
    proxy + one tick (tick = the underlying's minimum increment, 1/64 point for ZN); strikes within one
    tick are dropped. D = OI of in-the-money calls - OI of in-the-money puts, in contracts.
17. **Filter.** |D| >= the median |D| of the previous 12 expiries with D defined; the first 12
    expiries (from 2010-06) only build history. D = 0 gives no trade. Side = -sign(D).
18. **Instrument.** The option's underlying contract (as the card says), traded on its own bars.
    How often it differs from the volume front (`rolls_volume.parquet`) is reported.
19. **Clock.** Entry: last trade at or before 15:01:00 on expiry day; exit: last trade at or before
    16:55:00 (ruling 3).
20. **S1.** The first session after expiry that is a full session (not excluded by ruling 6); entry
    at the last trade at or before 07:00:00, exit at or before 10:00:00 that day, same contract and
    side, H1's filter.
21. **S2.** Every expiry with a defined median: weight w = clip(|D| / median, 0, 2), side -sign(D),
    P&L x w, each order costed at USD 3w k DV01 (the bp cost of the smallest fitted size below it),
    scaled by w.

### BILLREOP-1

22. **Events.** Every 13-week bill auction in `data/cash/securities/auctions.parquet` with
    `reopening` true and not a cash-management bill (all 13-week auctions 2018-2024 are reopenings).
23. **Pair.** Long the auctioned CUSIP. Short the non-CMB bill (security master) maturing 6-8 days
    after it with a price on the entry day; if several, the one nearest +7 days. No such bill: dropped.
24. **Marks.** Entry: `eod_px` (15:30 snapshot) of the auction day. Exit: `eod_px` of the first
    FedInvest session strictly after the new issue's settlement (`issue_date`). S1: entry at `eod_px`
    of the FedInvest session before the auction day, same exit.
25. **Bill arithmetic.** Money-market yield (ACT/360). `eod_px` uses days from the T+1 settlement if
    the median EOD-minus-survey yield gap of 3-30 day bills is smaller under T+1 than under T+0 (checked
    per window and reported, as batch 27). DV01 per 100 = P^2 n / 36,000 x 10^-4. Each leg holds USD
    3k DV01 at entry; sizes are fixed for the hold.
26. **Spike check (batch 20 R4).** A leg's 15:30 mark is usable if its survey and EOD money-market
    yields differ by at most 10 bp. An event whose legs fail the check at entry or exit is dropped
    (holds are four sessions, so the mark is not moved).
27. **Financing.** Both legs at general collateral (SOFR; EFFR before 2018-04-02), ACT/360 on the entry
    price over the financed nights between the T+1 entry and exit settlements
    (`cashrv.financing.financing_fractions`, `cashrv.windows.settlement_holidays`): the long pays, the
    short earns. No SOMA fee (the card says general collateral).
28. **Cost.** desk-v1 2-year bucket (batch 20 ruling for bills), four orders at USD 3k DV01.
29. **S2.** Change = this week's 13-week offering amount minus the previous 13-week auction's; scale
    = median of the non-zero absolute changes over the previous 52 13-week auctions (any window,
    before 2025); w = clip(change / scale, -2, 2); trade only when w > 0, P&L x w, orders at 3w k
    (ruling 21's cost rule).
30. **Daily ledger.** Daily mark-to-market of each pair on FedInvest sessions from entry to exit
    (price changes plus that session's financing, costs on the entry and exit sessions); daily and
    trade sums must agree.

### MARGIN-1

31. **Price move.** For root R and settled session d: the volume front on d (`rolls_volume`), its
    `settle_px` on d and on the previous settled session; change in yield bp = -10^4 x (S_d / S_prev -
    1) / duration. z = (change - mean) / sd (ddof 1) over the previous 60 sessions with a change; 60
    required.
32. **Open interest.** Outright contracts of R (four-character symbols) in `ref/v1/daily_stats`.
    Change on d = sum over contracts reported on d of (OI on d - OI on the previous reporting
    session, 0 if the contract was not reported then); a contract that stops being reported after
    its last trading day drops out (expiry is not position closing). The publication time of d's OI
    = the latest `open_interest_at` over those contracts.
33. **Trade.** d+1 = the next settled session. Entry time T = max(publication, 10:00 New York on
    d+1); the publication must fall on d+1's New York date and before 14:59, else the event is
    dropped (counted). Entry at the open of the first 1-minute bar with volume starting at or after T
    (front contract of d+1); exit at the 15:00 mark (close of the 14:59 bar, PROCESS 2b C1; fallback
    the last bar 14:00-14:59). Same contract at entry and exit. A test asserts no entry bar starts
    before the publication time.
34. **Exclusions.** d or d+1 inside a roll window (from 10 sessions before the first business day of
    a contract's delivery month to its last trading day, any contract of R); d or d+1 a scheduled
    FOMC statement day; d a BLS 08:30 day; d+1 excluded by ruling 6; d with |z| < 1.5 or no OI change.
35. **Sides.** H1: OI change < 0, side = -sign(price change on d). S1: OI change > 0, side =
    +sign(price change on d).
36. **S2.** H1 on ZT, ZF, ZN, ZB and UB, each with its own settlement, OI, roll windows and costs;
    one event per date = the mean of the roots that trade that date.
37. **Month-end.** The card section does not exclude month-end; events with d+1 in the last three
    sessions of a month are kept in H1 and also reported apart.

### Amendment after the first run (it does not change any verdict)

23a. **Which bills count as "regular".** Ruling 23 dropped short-leg bills flagged as cash-management
    bills in the security master. The first run showed that this flag is set when **any** auction of
    the CUSIP was a CMB, so a regular 26- or 52-week bill that was later reopened as a CMB was
    dropped. That removed the one-week-later bill in 57 of 157 development events and 93 of 105 recent
    events. The fix is a data definition, not a choice made on returns: a bill is regular when its
    **first** auction was not a CMB. The fixed run is the record. For transparency, the first run
    gave H1 development 100 events, net +0.07 bp, event t 0.38; validation 55 events, +2.22 bp, t
    4.53; recent 9 events, +3.78 bp. It also failed L0 and book admission.

## Results

Code `run_b32a.py`, sha256 `79351253…5605`. The whole run takes about 20 seconds. `results.json`
holds every number. `trials.jsonl` has 561 rows. Units: bp of yield per USD 3k DV01 and per event,
net of desk-v1. t(ev) is the iid event t. t(day) is the floored daily-ledger t. The L0 gate uses the
smaller of the two (ruling 8).

### Verdict

**No candidate passes L0, and none is a book candidate.** Every H1 fails at least three L0 gates.
Every secondary also fails L0. The secondaries do not survive Holm within their card: every Holm p
is 0.59 or more.

| card | events dev / val / rec | net dev / val / rec | t(ev) dev / val / rec | L0 | book |
|---|---|---|---|---|---|
| EXLIQ-1 H1 | 40 / 19 / 9 | -0.05 / -0.21 / -0.08 | -0.31 / -0.53 / -0.42 | fail | no |
| EXLIQ-1 S1 (Monday 07-10) | 40 / 19 / 9 | -0.03 / +0.75 / +2.05 | -0.07 / 1.07 / 2.44 | fail | no |
| EXLIQ-1 S2 (sized) | 74 / 40 / 20 | -0.12 / -0.21 / -0.03 | -0.67 / -0.58 / -0.21 | fail | no |
| BILLREOP-1 H1 | 156 / 88 / 99 | +0.13 / +1.39 / +0.69 | 0.92 / 4.12 / 1.78 | fail | no |
| BILLREOP-1 S1 (pre-auction entry) | 155 / 87 / 100 | -0.18 / +1.03 / -0.13 | -1.25 / 2.96 / -0.34 | fail | no |
| BILLREOP-1 S2 (size change) | 16 / 6 / 15 | -0.19 / +0.70 / +3.35 | -0.31 / 0.78 / 1.10 | fail | no |
| MARGIN-1 H1 | 56 / 16 / 12 | +0.07 / +0.19 / -2.00 | 0.21 / 0.31 / -1.90 | fail | no |
| MARGIN-1 S1 (OI rising, follow) | 75 / 36 / 13 | -0.20 / +0.30 / +0.93 | -0.69 / 0.78 / 1.01 | fail | no |
| MARGIN-1 S2 (five roots pooled) | 171 / 78 / 34 | -0.23 / -0.61 / -0.99 | -1.29 / -1.73 / -1.56 | fail | no |

### EXLIQ-1 (trade against exercised option deltas, 15:01 to 16:55)

- **H1 development.** 40 events, underpowered. Gross +0.003 bp against a 0.054 bp round trip, so
  net -0.05 bp. t(ev) -0.31, t(day) -0.31. The one-tick stress gives -0.42 bp.
- **L0 gates.** t fails. Sub-periods: 2010-12 -0.58, 2013-15 +0.06, 2016-18 -0.01, so only 1 of 3
  is positive. Gross is not 3x the round trip. The validation MDE (0.49 bp) is above the net.
- **By year (development, net per event).** 2011 -0.24, 2012 -0.66, 2013 +0.01, 2014 +0.08,
  2015 +0.11, 2016 -1.18, 2017 +0.74, 2018 -0.26.
- **Long and short.** Longs (D < 0, net puts exercised) earn +0.07 bp over 18 events. Shorts lose
  -0.15 bp over 22 events.
- **Validation and recent.** Validation is -0.21 bp (t -0.53), recent -0.08 bp (t -0.42). Daily
  correlation with EOM-1 is -0.01.
- **Path (development, mean signed bp from entry).** 15:30 +0.03, 16:00 +0.08, 16:30 -0.03, 16:55
  +0.00. The path is flat, so there is no sale of exercised deltas after expiry to trade.
- **S1 (the Monday after expiry).** Nothing in development (-0.03 bp). Positive in validation
  (+0.75 bp, t 1.07, with 98% of the net in 2022) and in recent (+2.05 bp, t 2.44 on 9 events, top-5
  share 1.05). It fails on development; the recent figure rests on 9 events.
- **S2 (sized by |D|).** Negative in every window.
- **Data notes.**
  - The OI used is Thursday's OI published Friday morning: lag 1 day in 162 of 164 expiries.
  - A test asserts that no OI value used was published at or after 15:00. 134 values were checked.
  - The underlying was the volume front in every H1 event.
  - Development exclusions:
    - 18 expiries fell on SIFMA early-close days (ruling 6; the Friday before Memorial Day, the day after Thanksgiving, the session before Christmas and the Thursday before Good Friday; CME traded normally on some of these days);
    - 1 expiry had an early expiry stamp;
    - 1 fell on a closure eve;
    - 9 were in the first-12-expiry history;
    - 34 were below the median |D|.

### BILLREOP-1 (long the reopened 13-week bill, short the bill one week longer)

- **H1 development.** 156 events. Gross +0.20 bp against a 0.068 bp four-order round trip (gross /
  round trip 2.9), so net +0.13 bp. t(ev) 0.92, t(day) 0.61. The 2x cost stress gives +0.06 bp.
- **L0 gates.** t fails. Sub-periods: 2018 +0.39, 2019 -0.10, 2020 +0.09, so 2 of 3 pass. Gross is
  not 3x the round trip (it falls just short). The validation MDE (0.35 bp) is above the net (0.13).
  Without the best five events the mean is -0.03 bp, and the top-5 share is 1.19.
- **Validation.** +1.39 bp, t(ev) 4.12, t(day) 2.89, but it is all 2022: 2021 -0.07 bp over 52
  events, 2022 +3.48 bp over 36 events. The year share is 103%, above the 60% cap. 16 validation
  events were dropped by the 10 bp spike check.
- **Recent.** +0.69 bp, t(ev) 1.78, again one year: 2023 +1.51, 2024 -0.08.
- **Book admission fails.** Development t is below 1.0. The development year share is 79% (2018),
  above 40%. The validation year share is above 60%. The net is above zero in all three windows and
  the EOM-1 correlation is 0.06.
- **Exposure.** The beta of event gross to the legs' mean yield change is about -0.02 (development
  and validation) and 0.26 (recent). The level does not explain the 2022 gain.
- **Reading.**
  - The gain comes in the 2022-23 hiking cycle. It is consistent with the bill curve one week out
    steepening as hikes were priced, not with a reopening concession that recovers.
  - The 2018-2021 years, when supply cycles were just as regular, show no effect.
  - S1, which enters the session before the auction to include any concession, loses in
    development (-0.18 bp) and in recent (-0.13 bp).
- **EOD convention (ruling 25).** EOD bill prices are T+1 in development and recent and T+0 in
  validation by the median-gap check: 0.0 bp under T+0 against 1.0 bp under T+1.

### MARGIN-1 (fade a big day on which open interest fell, d+1 10:00 to 15:00)

- **H1 development.** 56 events, underpowered. Of 266 ZN days with |z| >= 1.5, the dropped ones
  were: 48 roll windows, 56 BLS days, 20 FOMC, 7 early closes, 2 closure eves, and the days with OI
  rising. Gross +0.12 bp, net +0.07 bp. t(ev) 0.21, t(day) 0.21. The one-tick stress gives -0.30 bp.
  The top-5 share is 7.0, so the small net is a few days.
- **L0 gates.** t fails. 2 of 3 sub-periods are positive (+0.08, +0.24, -0.15). Gross is not 3x the
  round trip. The validation MDE (0.92 bp) is above the net.
- **Validation and recent.** Validation is +0.19 bp (t 0.31). Recent is -2.00 bp (t -1.90 over 12
  events). Book admission fails on development t, the five-best-days test and recent net.
- **Month-end subset (ruling 37).** Development 14 events at +0.26 bp. Without them, H1
  development is +0.00 bp over 42 events.
- **S1 (OI rising, follow the move).** -0.20 bp in development.
- **S2 (five roots pooled, 171 development dates).** Negative in all three windows: -0.23, -0.61,
  -0.99 bp. Fading big OI-falling days loses on the broader set.
- **Timing.** A test asserts that no entry bar starts before the OI publication. 663 entries were
  checked. 1-2 events per arm were dropped for missing bars or a publication after 14:59.

### What this batch adds

None of the three forced-flow stories shows up as a tradable effect at the stated clocks.
- Option exercise after expiry is flat.
- The weekly bill reopening shows a pair return only in the 2022-23 hiking years, which points to
  curve shape rather than supply.
- Open-interest-filtered reversals are noise in ZN and negative across the curve.
- The only positive recent results are EXLIQ-1 S1 (9 events) and BILLREOP-1 H1 and S2. All three
  are concentrated in one year and fail development, so they are not leads.
