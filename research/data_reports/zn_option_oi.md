# Daily open interest by strike: ZN and ZF futures options

Archive snapshot checked on 2026-12-05. The panel is the shared open-interest input of the
OPX-1 (expiry pinning) and GAM-1 (dealer gamma) candidates, cards 31 and 34 of the
[2026-12-05 queue proposal](../signals/QUEUE_proposal_2026-12-05.md). It reads the local
Databento GLBX normalized option definitions and statistics and the ZN and ZF futures
settlement statistics through the local DuckDB store. [Repository data layout](../../docs/DATA_LAYOUT.md)

This report shows counts, spans, receipt times and aggregate open-interest (OI) sizes only. It
computes no statistic that relates OI or strikes to futures prices or returns; those belong to
the two studies after their pre-registrations.

## Build and read

Run `uv run --locked python scripts/build_option_oi.py` to create
`features/v1/zn_option_oi/` under `USTALPHA_DATA_DIR` (`--output` names another new directory).
The builder refuses an existing destination, writes to a sibling temporary directory and
renames it after every year has succeeded. The full build took about 155 seconds and produced
3,059,007 rows (ZN 1,886,507, ZF 1,172,500) in 71 MB.

| Table | Key and contents |
| --- | --- |
| `oi/year=*/part.parquet` | One row per trade date, family (ZN or ZF), option root, series, UTC `expiry_at`, underlying symbol and ID, strike in points and side. First-received `open_interest` (contracts) with its `ts_recv` and `available_at`, the last value and when it became known, message counts, the definition used, the option settlement and the underlying futures settlement with their receipt times. |
| `expiries.parquet` | One row per family, root, series, `expiry_at` and underlying. Weekday label, Chicago expiry date (also the last trade date), its weekday, first listing time, listing length, listed strikes and modal strike step. |
| `coverage.parquet` | The coverage and receipt-time counts below, per family, weekday label and year. |
| `MANIFEST.json` | Build time, per-year diagnostic counts, rows per root, roots without definitions or OI, and futures sessions without any OI. |

As-of rule for consumers: at decision time t use `open_interest` where `available_at <= t`,
and `open_interest_last` instead only where `last_changed_at <= t`. Settlement prices carry
their own `settle_at` and `future_settle_at`. A strike or day without a message has no row.
The panel never carries a value forward.

## Mapping and timing

- **Definitions** reuse the IV panel's code: the same definition query (one row per distinct
  version) and `map_option_definitions`, now parameterized by product so that OZF and the
  5-year weeklies map the same way. The listing key is root, instrument ID and raw symbol.
  Each OI row takes the latest definition version received at or before the statistic's own
  receipt; a deletion closes a version, so a message after it keeps the last listed terms.
  Weekly labels come from the prefixes VY/VF Monday, GY/GF Tuesday, WY/WF Wednesday, HY/HF
  Thursday and ZN1-5/ZF1-5 Friday. OZN and OZF are quarterly for H/M/U/Z months and serial
  otherwise. The underlying symbol and ID are the definition's own dated futures contract.
  [ZN option IV report](zn_option_iv.md) · [CME Treasury weeklies](https://www.cmegroup.com/markets/interest-rates/weekly-treasury-options.html)
- **Trade date** is the statistic's reference date. Before the MDP 3 change (2015-11-20) OI
  messages carry no reference date; as in the IV panel they take the last date whose
  settlement for the same listing was first received before them, here limited to ZN/ZF
  futures settlement sessions. Without that limit, OI of the session before an exchange
  holiday was labelled with the holiday's date in 2010-2015 (the holiday carries repeated
  option settlements). 462,068 rows (15%) have an inferred date.
- **Duplicates.** Repeated messages for one listing and date collapse to one row: the first
  value and receipt, plus the last value and the receipt of the first message that carried it
  (repeats never delay availability). If two instrument IDs describe the same strike and side
  of a series on one day, the most recently listed one is kept (the IV chain rule) and
  `duplicate_ids` and `duplicate_open_interest` record the others. No such case occurs in this
  archive.
- **Rejects.** 999 messages received on the first archive day (2010-06-07) precede any
  settlement and cannot be dated. 30 rows dated after their series' expiry (2018 and 2025) are
  dropped. Every other OI message maps to a definition.
- **Settlements.** Option and futures settlements follow the IV panel's order: the final mark,
  else the latest mark received within 41 hours of the trade date. 16,840 rows fall on
  exchange holidays (`futures_session` false): from 2017 CME sends OI dated on the holiday that
  repeats the prior session exactly (checked for 2024-03-29, 2025-06-19 and 2025-07-04). The
  archive also lacks ZN and ZF futures settlements for 2020-06-30, a regular session, so those
  OI rows are marked the same way.
- **Expiry timestamps.** The definitions give 16:00 Chicago for Friday weeklies and for OZN/OZF
  series, and 14:00 Chicago for Monday to Thursday weeklies (eight Wednesday series at 12:00
  on early-close days). Holiday shifts are visible in `expiry_weekday`: per family, 10 Friday
  series expired on a Thursday, 12 Wednesday series on a Tuesday and 7 Monday series on a
  Tuesday. OPX-1's 15:00 ET exit is the study's own rule, independent of this field.

## Receipt times

Receipt time is the `available_at` of each row, measured from New York midnight of the next
futures session after the trade date ("prev. evening" means the evening of the trade date
itself; a Friday's next session is Monday). "Last value" refers to `last_changed_at`.

| Family | Year | Rows | Median receipt (ET) | 95th pct (ET) | Before 08:00 | Before 10:00 | Last value before 10:00 | Revised |
| --- | ---: | ---: | --- | --- | ---: | ---: | ---: | ---: |
| ZF | 2010 | 12,417 | 02:28 | 03:10 | 99.2% | 100.0% | 99.5% | 1.0% |
| ZF | 2011 | 19,079 | 02:14 | 07:58 | 95.7% | 97.2% | 95.9% | 1.4% |
| ZF | 2012 | 20,086 | 02:10 | 02:17 | 96.7% | 99.8% | 99.7% | 0.9% |
| ZF | 2013 | 29,445 | 02:11 | 09:44 | 52.7% | 99.6% | 99.5% | 0.4% |
| ZF | 2014 | 38,268 | 02:07 | 09:58 | 87.7% | 96.3% | 96.1% | 0.7% |
| ZF | 2015 | 46,633 | 02:07 | 09:54 | 84.0% | 96.3% | 96.2% | 0.5% |
| ZF | 2016 | 54,341 | 02:07 | 09:50 | 85.7% | 97.4% | 97.3% | 0.3% |
| ZF | 2017 | 59,961 | 02:07 | 09:51 | 86.4% | 98.6% | 98.6% | 0.2% |
| ZF | 2018 | 86,945 | prev. evening 21:14 | prev. evening 22:49 | 99.7% | 100.0% | 100.0% | 0.6% |
| ZF | 2019 | 106,497 | prev. evening 21:12 | prev. evening 22:11 | 99.6% | 100.0% | 100.0% | 0.3% |
| ZF | 2020 | 78,246 | prev. evening 21:18 | prev. evening 23:13 | 98.9% | 99.2% | 99.1% | 0.2% |
| ZF | 2021 | 62,719 | prev. evening 21:25 | prev. evening 22:20 | 100.0% | 100.0% | 100.0% | 0.2% |
| ZF | 2022 | 104,318 | prev. evening 21:27 | prev. evening 22:21 | 100.0% | 100.0% | 100.0% | 0.3% |
| ZF | 2023 | 115,507 | prev. evening 21:25 | prev. evening 22:31 | 100.0% | 100.0% | 99.9% | 0.3% |
| ZF | 2024 | 105,400 | prev. evening 21:31 | prev. evening 22:27 | 100.0% | 100.0% | 99.9% | 0.3% |
| ZF | 2025 | 115,409 | prev. evening 21:34 | prev. evening 22:58 | 99.6% | 100.0% | 99.7% | 0.5% |
| ZF | 2026 | 116,368 | prev. evening 21:26 | prev. evening 22:37 | 99.6% | 99.6% | 99.3% | 0.5% |
| ZN | 2010 | 39,871 | 02:30 | 03:11 | 99.2% | 100.0% | 99.4% | 1.8% |
| ZN | 2011 | 56,005 | 02:15 | 07:58 | 97.4% | 98.8% | 95.1% | 4.0% |
| ZN | 2012 | 42,052 | 02:10 | 02:17 | 99.6% | 100.0% | 99.8% | 2.4% |
| ZN | 2013 | 46,315 | 02:09 | 02:11 | 98.7% | 100.0% | 99.8% | 2.9% |
| ZN | 2014 | 56,292 | 02:09 | 02:16 | 100.0% | 100.0% | 99.4% | 1.6% |
| ZN | 2015 | 66,903 | 02:09 | 02:10 | 100.0% | 100.0% | 99.6% | 1.8% |
| ZN | 2016 | 79,055 | 02:09 | 02:10 | 100.0% | 100.0% | 99.6% | 1.4% |
| ZN | 2017 | 92,457 | 02:10 | 02:10 | 99.6% | 99.6% | 99.5% | 0.8% |
| ZN | 2018 | 119,163 | prev. evening 21:14 | prev. evening 22:49 | 99.7% | 100.0% | 100.0% | 1.2% |
| ZN | 2019 | 151,675 | prev. evening 21:12 | prev. evening 22:11 | 99.6% | 100.0% | 100.0% | 0.7% |
| ZN | 2020 | 135,021 | prev. evening 21:18 | prev. evening 23:13 | 98.8% | 99.1% | 98.9% | 0.6% |
| ZN | 2021 | 140,662 | prev. evening 21:25 | prev. evening 22:20 | 100.0% | 100.0% | 100.0% | 0.5% |
| ZN | 2022 | 181,832 | prev. evening 21:28 | prev. evening 22:23 | 100.0% | 100.0% | 99.9% | 0.4% |
| ZN | 2023 | 169,877 | prev. evening 21:25 | prev. evening 22:27 | 100.0% | 100.0% | 99.9% | 0.6% |
| ZN | 2024 | 154,996 | prev. evening 21:31 | prev. evening 22:32 | 100.0% | 100.0% | 99.8% | 0.8% |
| ZN | 2025 | 181,216 | prev. evening 21:34 | prev. evening 23:08 | 99.6% | 100.0% | 99.4% | 1.0% |
| ZN | 2026 | 172,076 | prev. evening 21:26 | prev. evening 22:37 | 99.7% | 99.7% | 98.8% | 1.1% |

- **Is the previous session's OI known before 10:00 ET?** Yes, for 99.8% of ZN rows and 99.3%
  of ZF rows. Since 2018 the first message arrives about 21:15-21:35 ET on the trade date
  itself (95th percentile before 23:15 ET). In 2010-2017 it arrived about 02:10-02:30 ET the
  next morning.
- **Before 08:00 ET?** Yes for 99.6% of ZN rows and 96.0% of ZF rows. The exception is ZF
  Friday weeklies (ZF1, ZF2, ZF4) in 2011-2017 and ZF Wednesday weeklies in 2017, whose OI
  arrived about 09:40-10:10 ET: 0-31% before 08:00 and 10-98% before 10:00, by year.
- **Morning revisions.** About 09:30 ET the exchange resends OI; 24,828 rows (0.8%) change
  value then. Two thirds of those revisions arrive before 10:00 ET and 95% by about
  11:25 ET. A 10:00 decision therefore uses `open_interest_last` only when `last_changed_at`
  precedes it.
- **On expiry days** (OPX-1's clock), the expiring series had OI rows for the previous session
  on 96-99% of its expiry days (by family and period). Where present, every strike of the
  series was received before 10:00 ET on all ZN expiry days and on all ZF expiry days since
  2018; for ZF the share was 84% in 2010-2015 and 96% in 2016-2017, because of the late
  weeklies.

## Coverage

Rows exist only where CME sent an OI message; a listed strike without a message has no row.
Zero OI is rare for quarterly and serial series (under 0.5% of rows), up to 3% for Friday
weeklies and 5-18% for Monday to Thursday weeklies.
Series counts include every series with OI that year; expiry days count distinct expiry dates
in the year. Median series-day OI is the sum of call and put contracts over all strikes of
the series.

| Family | Label | Year | Series | Expiry days | Series-days | Strikes with OI > 0 per series-day | Rows with OI > 0 | Median series-day OI |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| ZF | quarterly | 2010 | 3 | 2 | 233 | 20.7 | 100.0% | 114,616 |
| ZF | quarterly | 2011 | 5 | 4 | 399 | 20.2 | 100.0% | 146,098 |
| ZF | quarterly | 2012 | 6 | 4 | 374 | 23.0 | 100.0% | 195,666 |
| ZF | quarterly | 2013 | 5 | 4 | 450 | 25.8 | 100.0% | 454,785 |
| ZF | quarterly | 2014 | 5 | 4 | 392 | 35.2 | 100.0% | 256,528 |
| ZF | quarterly | 2015 | 5 | 4 | 371 | 46.0 | 100.0% | 248,512 |
| ZF | quarterly | 2016 | 5 | 4 | 394 | 48.8 | 100.0% | 203,224 |
| ZF | quarterly | 2017 | 5 | 4 | 399 | 56.1 | 100.0% | 456,104 |
| ZF | quarterly | 2018 | 5 | 4 | 386 | 63.1 | 100.0% | 806,346 |
| ZF | quarterly | 2019 | 6 | 4 | 376 | 68.8 | 99.9% | 798,242 |
| ZF | quarterly | 2020 | 5 | 4 | 341 | 68.7 | 100.0% | 337,264 |
| ZF | quarterly | 2021 | 5 | 4 | 348 | 51.8 | 99.9% | 318,422 |
| ZF | quarterly | 2022 | 6 | 4 | 386 | 65.2 | 100.0% | 260,901 |
| ZF | quarterly | 2023 | 6 | 4 | 510 | 56.6 | 99.9% | 126,116 |
| ZF | quarterly | 2024 | 6 | 4 | 591 | 46.4 | 100.0% | 49,712 |
| ZF | quarterly | 2025 | 6 | 4 | 593 | 45.8 | 99.8% | 102,967 |
| ZF | quarterly | 2026 | 5 | 4 | 484 | 46.1 | 99.8% | 146,840 |
| ZF | serial monthly | 2010 | 6 | 5 | 264 | 15.4 | 100.0% | 48,372 |
| ZF | serial monthly | 2011 | 9 | 8 | 444 | 12.8 | 100.0% | 85,735 |
| ZF | serial monthly | 2012 | 9 | 8 | 428 | 13.6 | 100.0% | 81,868 |
| ZF | serial monthly | 2013 | 9 | 8 | 447 | 19.0 | 100.0% | 145,813 |
| ZF | serial monthly | 2014 | 9 | 8 | 460 | 24.5 | 100.0% | 203,232 |
| ZF | serial monthly | 2015 | 10 | 8 | 565 | 23.9 | 100.0% | 93,111 |
| ZF | serial monthly | 2016 | 11 | 8 | 552 | 32.5 | 100.0% | 182,112 |
| ZF | serial monthly | 2017 | 9 | 8 | 530 | 35.0 | 100.0% | 156,834 |
| ZF | serial monthly | 2018 | 9 | 8 | 545 | 41.2 | 100.0% | 240,938 |
| ZF | serial monthly | 2019 | 9 | 8 | 505 | 50.2 | 99.9% | 390,249 |
| ZF | serial monthly | 2020 | 9 | 8 | 478 | 49.5 | 99.9% | 210,014 |
| ZF | serial monthly | 2021 | 9 | 8 | 457 | 35.3 | 99.8% | 212,811 |
| ZF | serial monthly | 2022 | 11 | 8 | 518 | 46.0 | 99.9% | 145,720 |
| ZF | serial monthly | 2023 | 11 | 8 | 663 | 44.6 | 99.9% | 69,324 |
| ZF | serial monthly | 2024 | 10 | 8 | 708 | 42.1 | 99.9% | 52,906 |
| ZF | serial monthly | 2025 | 11 | 8 | 724 | 40.8 | 99.8% | 90,076 |
| ZF | serial monthly | 2026 | 9 | 8 | 650 | 38.7 | 99.8% | 127,618 |
| ZF | monday | 2023 | 7 | 6 | 58 | 8.1 | 93.4% | 1,244 |
| ZF | monday | 2024 | 41 | 41 | 331 | 9.6 | 95.0% | 2,256 |
| ZF | monday | 2025 | 41 | 40 | 358 | 11.2 | 88.3% | 3,779 |
| ZF | monday | 2026 | 34 | 34 | 335 | 12.2 | 84.0% | 5,673 |
| ZF | tuesday | 2025 | 27 | 26 | 220 | 8.3 | 82.5% | 2,722 |
| ZF | tuesday | 2026 | 46 | 46 | 401 | 10.6 | 84.0% | 4,102 |
| ZF | wednesday | 2017 | 28 | 27 | 219 | 3.8 | 91.9% | 1,397 |
| ZF | wednesday | 2018 | 52 | 49 | 413 | 6.6 | 94.6% | 3,406 |
| ZF | wednesday | 2019 | 53 | 49 | 382 | 13.0 | 94.5% | 3,494 |
| ZF | wednesday | 2020 | 46 | 45 | 268 | 5.4 | 92.4% | 487 |
| ZF | wednesday | 2021 | 49 | 48 | 365 | 4.8 | 91.5% | 1,389 |
| ZF | wednesday | 2022 | 49 | 48 | 394 | 10.7 | 90.0% | 2,054 |
| ZF | wednesday | 2023 | 50 | 48 | 407 | 12.5 | 91.3% | 5,234 |
| ZF | wednesday | 2024 | 53 | 49 | 416 | 9.9 | 92.4% | 5,820 |
| ZF | wednesday | 2025 | 49 | 47 | 396 | 10.8 | 86.1% | 6,656 |
| ZF | wednesday | 2026 | 46 | 46 | 404 | 11.7 | 83.2% | 12,590 |
| ZF | thursday | 2025 | 19 | 17 | 189 | 9.9 | 85.7% | 2,174 |
| ZF | thursday | 2026 | 32 | 32 | 300 | 12.3 | 85.6% | 4,788 |
| ZF | friday | 2011 | 24 | 22 | 168 | 1.8 | 99.4% | 250 |
| ZF | friday | 2012 | 25 | 24 | 199 | 2.4 | 99.6% | 318 |
| ZF | friday | 2013 | 28 | 26 | 315 | 4.4 | 99.8% | 2,000 |
| ZF | friday | 2014 | 30 | 28 | 425 | 8.0 | 99.9% | 5,641 |
| ZF | friday | 2015 | 28 | 27 | 483 | 11.2 | 99.9% | 8,002 |
| ZF | friday | 2016 | 28 | 26 | 473 | 12.0 | 99.9% | 10,144 |
| ZF | friday | 2017 | 28 | 26 | 468 | 13.6 | 99.9% | 17,660 |
| ZF | friday | 2018 | 29 | 27 | 482 | 18.3 | 99.9% | 17,356 |
| ZF | friday | 2019 | 28 | 26 | 462 | 30.3 | 99.6% | 25,340 |
| ZF | friday | 2020 | 29 | 28 | 416 | 13.4 | 99.4% | 6,914 |
| ZF | friday | 2021 | 27 | 25 | 452 | 14.8 | 99.7% | 16,150 |
| ZF | friday | 2022 | 30 | 28 | 493 | 26.5 | 99.7% | 25,232 |
| ZF | friday | 2023 | 28 | 26 | 464 | 25.7 | 99.8% | 29,872 |
| ZF | friday | 2024 | 28 | 26 | 460 | 23.0 | 100.0% | 38,246 |
| ZF | friday | 2025 | 30 | 28 | 495 | 19.5 | 98.9% | 37,400 |
| ZF | friday | 2026 | 26 | 26 | 451 | 21.8 | 98.6% | 55,610 |
| ZN | quarterly | 2010 | 6 | 2 | 481 | 40.5 | 100.0% | 5,112 |
| ZN | quarterly | 2011 | 6 | 4 | 836 | 30.8 | 100.0% | 999 |
| ZN | quarterly | 2012 | 6 | 4 | 495 | 34.3 | 100.0% | 397,167 |
| ZN | quarterly | 2013 | 6 | 4 | 511 | 30.8 | 100.0% | 367,213 |
| ZN | quarterly | 2014 | 6 | 4 | 559 | 38.9 | 100.0% | 221,804 |
| ZN | quarterly | 2015 | 5 | 4 | 564 | 43.5 | 100.0% | 197,292 |
| ZN | quarterly | 2016 | 6 | 4 | 498 | 52.1 | 100.0% | 300,756 |
| ZN | quarterly | 2017 | 5 | 4 | 429 | 64.6 | 100.0% | 805,538 |
| ZN | quarterly | 2018 | 6 | 4 | 441 | 59.2 | 99.9% | 833,560 |
| ZN | quarterly | 2019 | 6 | 4 | 415 | 72.9 | 99.9% | 804,039 |
| ZN | quarterly | 2020 | 5 | 4 | 386 | 88.3 | 99.9% | 636,222 |
| ZN | quarterly | 2021 | 6 | 4 | 492 | 68.4 | 100.0% | 370,236 |
| ZN | quarterly | 2022 | 6 | 4 | 561 | 75.1 | 99.9% | 212,508 |
| ZN | quarterly | 2023 | 6 | 4 | 605 | 71.4 | 99.8% | 128,186 |
| ZN | quarterly | 2024 | 6 | 4 | 611 | 55.6 | 99.8% | 82,665 |
| ZN | quarterly | 2025 | 6 | 4 | 668 | 56.3 | 99.7% | 127,462 |
| ZN | quarterly | 2026 | 5 | 4 | 514 | 61.9 | 99.7% | 377,186 |
| ZN | serial monthly | 2010 | 6 | 5 | 278 | 39.5 | 100.0% | 385,777 |
| ZN | serial monthly | 2011 | 9 | 8 | 473 | 32.7 | 100.0% | 256,295 |
| ZN | serial monthly | 2012 | 9 | 8 | 473 | 23.9 | 100.0% | 280,312 |
| ZN | serial monthly | 2013 | 10 | 8 | 480 | 27.1 | 100.0% | 431,076 |
| ZN | serial monthly | 2014 | 11 | 8 | 482 | 33.9 | 100.0% | 421,680 |
| ZN | serial monthly | 2015 | 11 | 8 | 645 | 31.6 | 100.0% | 238,062 |
| ZN | serial monthly | 2016 | 11 | 8 | 619 | 39.5 | 99.9% | 243,952 |
| ZN | serial monthly | 2017 | 10 | 8 | 599 | 45.5 | 100.0% | 368,169 |
| ZN | serial monthly | 2018 | 11 | 8 | 603 | 48.4 | 99.9% | 422,542 |
| ZN | serial monthly | 2019 | 10 | 8 | 546 | 63.8 | 99.9% | 596,981 |
| ZN | serial monthly | 2020 | 10 | 8 | 592 | 67.0 | 99.9% | 424,603 |
| ZN | serial monthly | 2021 | 10 | 8 | 557 | 53.4 | 99.9% | 421,928 |
| ZN | serial monthly | 2022 | 11 | 8 | 632 | 67.8 | 99.7% | 264,270 |
| ZN | serial monthly | 2023 | 11 | 8 | 714 | 60.1 | 99.9% | 130,453 |
| ZN | serial monthly | 2024 | 10 | 8 | 723 | 50.4 | 99.8% | 171,545 |
| ZN | serial monthly | 2025 | 11 | 8 | 732 | 55.1 | 99.5% | 341,201 |
| ZN | serial monthly | 2026 | 10 | 8 | 667 | 50.8 | 99.7% | 399,133 |
| ZN | monday | 2023 | 7 | 6 | 56 | 12.6 | 94.1% | 5,790 |
| ZN | monday | 2024 | 41 | 41 | 353 | 15.5 | 94.2% | 9,719 |
| ZN | monday | 2025 | 41 | 40 | 373 | 20.5 | 88.3% | 15,202 |
| ZN | monday | 2026 | 34 | 34 | 338 | 20.4 | 86.2% | 15,915 |
| ZN | tuesday | 2025 | 27 | 26 | 228 | 14.9 | 83.1% | 6,908 |
| ZN | tuesday | 2026 | 46 | 46 | 406 | 17.8 | 84.6% | 11,175 |
| ZN | wednesday | 2017 | 29 | 27 | 244 | 9.5 | 92.2% | 4,142 |
| ZN | wednesday | 2018 | 52 | 49 | 433 | 13.4 | 94.4% | 13,318 |
| ZN | wednesday | 2019 | 53 | 49 | 404 | 22.5 | 93.6% | 10,228 |
| ZN | wednesday | 2020 | 49 | 47 | 346 | 15.0 | 91.7% | 6,692 |
| ZN | wednesday | 2021 | 50 | 48 | 425 | 23.6 | 94.6% | 10,076 |
| ZN | wednesday | 2022 | 50 | 48 | 414 | 20.1 | 89.8% | 11,028 |
| ZN | wednesday | 2023 | 50 | 48 | 429 | 20.8 | 92.3% | 14,910 |
| ZN | wednesday | 2024 | 53 | 49 | 438 | 19.5 | 92.6% | 25,102 |
| ZN | wednesday | 2025 | 49 | 47 | 419 | 20.7 | 87.1% | 34,218 |
| ZN | wednesday | 2026 | 46 | 46 | 412 | 20.1 | 84.9% | 51,436 |
| ZN | thursday | 2025 | 19 | 17 | 191 | 19.0 | 86.8% | 7,018 |
| ZN | thursday | 2026 | 32 | 32 | 308 | 20.6 | 86.2% | 10,660 |
| ZN | friday | 2011 | 27 | 25 | 410 | 7.5 | 99.5% | 2,497 |
| ZN | friday | 2012 | 29 | 27 | 432 | 7.7 | 99.9% | 5,267 |
| ZN | friday | 2013 | 28 | 26 | 437 | 9.4 | 99.8% | 13,728 |
| ZN | friday | 2014 | 30 | 28 | 486 | 10.8 | 100.0% | 24,055 |
| ZN | friday | 2015 | 28 | 27 | 492 | 13.8 | 99.9% | 29,940 |
| ZN | friday | 2016 | 28 | 26 | 486 | 22.5 | 99.9% | 34,420 |
| ZN | friday | 2017 | 28 | 26 | 476 | 26.9 | 99.9% | 50,054 |
| ZN | friday | 2018 | 29 | 27 | 501 | 33.3 | 99.8% | 72,984 |
| ZN | friday | 2019 | 28 | 26 | 470 | 49.0 | 99.8% | 81,743 |
| ZN | friday | 2020 | 29 | 28 | 471 | 30.6 | 99.3% | 43,049 |
| ZN | friday | 2021 | 27 | 25 | 466 | 44.4 | 99.6% | 69,400 |
| ZN | friday | 2022 | 30 | 28 | 511 | 47.4 | 97.7% | 66,660 |
| ZN | friday | 2023 | 28 | 26 | 472 | 43.2 | 99.9% | 74,562 |
| ZN | friday | 2024 | 28 | 26 | 475 | 41.3 | 99.7% | 123,335 |
| ZN | friday | 2025 | 30 | 28 | 517 | 39.0 | 98.1% | 117,792 |
| ZN | friday | 2026 | 26 | 26 | 455 | 39.1 | 98.6% | 209,185 |

### First dates per weekly family

| Family | Label | Roots with OI | First listed (definition) | First expiry | First trade date with OI |
| --- | --- | --- | --- | --- | --- |
| ZN | Friday | ZN1, ZN2, ZN4 | 2011-01-23 | 2011-02-04 | 2011-01-24 |
| ZN | Wednesday | WY1-WY4 | 2017-05-21 | 2017-06-14 | 2017-06-05 |
| ZN | Monday | VY2-VY5 | 2023-10-27 | 2023-11-13 | 2023-11-01 |
| ZN | Tuesday | GY1-GY4 | 2025-06-01 | 2025-06-17 | 2025-06-16 |
| ZN | Thursday | HY1-HY3 | 2025-06-15 | 2025-07-10 | 2025-06-16 |
| ZF | Friday | ZF1, ZF2, ZF4 | 2011-01-23 | 2011-02-04 | 2011-01-27 |
| ZF | Wednesday | WF1-WF4 | 2017-05-21 | 2017-06-14 | 2017-06-08 |
| ZF | Monday | VF2-VF5 | 2023-10-27 | 2023-11-13 | 2023-10-30 |
| ZF | Tuesday | GF1-GF4 | 2025-06-01 | 2025-06-17 | 2025-06-16 |
| ZF | Thursday | HF1-HF3 | 2025-06-15 | 2025-07-10 | 2025-06-17 |

OZN and OZF quarterly and serial series start with the archive on 2010-06-07.

### Strike spacing

The modal step between adjacent listed strikes of a series, by expiry year:

| Series | 0.5 point | 0.25 point |
| --- | --- | --- |
| ZN quarterly, serial and Friday | expiries to 2015 | expiries from 2016 |
| ZN Monday to Thursday weeklies | none | always |
| ZF quarterly and serial | expiries to 2011 | expiries from 2012 |
| ZF Friday | 2011 expiries | expiries from 2012 |
| ZF Monday to Thursday weeklies | none | always |

Standard series expiring in 2027 have only far strikes listed so far and show 0.5. The panel
records strikes in points as defined; the step can be finer near the money than the mode.

### Roots

- **Definitions and OI:** OZN, ZN1, ZN2, ZN4, VY2-VY5, GY1-GY4, WY1-WY4, HY1-HY3; OZF, ZF1,
  ZF2, ZF4, VF2-VF5, GF1-GF4, WF1-WF4, HF1-HF3. Every root with outright definitions has OI.
- **No outright call or put definitions, hence no OI:** ZN3, ZN5, VY1, GY5, WY5, HY4, HY5,
  ZF3, ZF5, VF1, GF5, WF5, HF4, HF5. Their files hold only user-defined spreads and strategies
  (the IV report found the same for the ZN roots).
- **Futures sessions without any OI** (both families): 2014-03-10 to 03-12, 2014-06-11 to
  06-12, 2014-09-23 to 09-25 and 2018-02-23. These days stay missing.

## Limits

- The archive has OI messages for about 150-270 OZN strikes and sides a day in 2010-2015 and
  370-500 since 2019. Whether absent strikes hold zero OI or were not sent cannot be told from the
  feed; consumers should treat a missing strike as unknown, not zero.
- Pre-2015-11-20 trade dates are inferred from settlement receipts (`ref_date_inferred`).
- The ZF weekly receipt delay of 2011-2017 limits ZF uses at 08:00 in that period.
