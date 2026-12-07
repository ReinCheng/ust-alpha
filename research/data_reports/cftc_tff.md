# CFTC Traders in Financial Futures (TFF): Treasury, fed funds, SOFR and Eurodollar futures

Built 2026-12-06 by `scripts/fetch_cftc_tff.py`. Read it with
`ustalpha.data.positioning.tff(report_type, groups=...)`.

## Source

The data come from the CFTC historical compressed files
([index](https://www.cftc.gov/MarketReports/CommitmentsofTraders/HistoricalCompressed/index.htm)):

- futures only: `fin_fut_txt_2006_2016.zip` and `fut_fin_txt_<year>.zip`
- futures and options combined: `fin_com_txt_2006_2016.zip` and `com_fin_txt_<year>.zip`

They are at `https://www.cftc.gov/files/dea/history/`. The files are US government publications;
no licence statement was checked. Raw zips are stored as delivered in
`data/raw/cftc/tff/` (22 files, 16 MB). The legacy file `data/cftc/cot_legacy_futures.csv` was not
touched.

## Table

`data/positioning/cftc_tff/year=YYYY/` has one row per `(report_type, report_date,
contract_code)`. `report_type` is `futures_only` or `combined`. `report_date` is the as-of date
(UTC midnight), normally a Tuesday. Other identifying columns:

- `contract`: the CME root or a label.
- `group`: `treasury_2y`, `treasury_5y`, `treasury_10y`, `treasury_bond`, `fed_funds`, `sofr`,
  `eurodollar` or `repo`.
- `market`, `contract_code`, and the exchange, region, commodity and subgroup codes.
- `contract_units`.

The numeric columns, with units in the names, are all of the TFF fields:

- open interest and the long, short and spread positions of dealers, asset managers, leveraged
  funds, other reportables, total reportables and non-reportables (`*_contracts`)
- week-on-week changes (`chg_*_contracts`)
- percent of open interest (`pct_oi_*_pct`)
- trader counts (`traders_*_count`)
- 4- and 8-trader concentration ratios (`conc_*_pct`)

Two more columns are `available_at` and `release_estimated`.

Markets are selected by the first three characters of the contract code, which is the CFTC
commodity code: 020, 042, 043, 044, 045, 132 and 134. All market names in 2006-2026 were reviewed.
Under other codes, the Eris and deliverable swap futures, the one-month Eurodollar and ESTR are
left out.

| contract | code | group | first | last | weeks |
|---|---|---|---|---|---:|
| ZT | 042601 | treasury_2y | 2006-06-13 | 2026-12-01 | 1,069 |
| ZF | 044601 | treasury_5y | 2006-06-13 | 2026-12-01 | 1,069 |
| ZN | 043602 | treasury_10y | 2006-06-13 | 2026-12-01 | 1,069 |
| TN (Ultra 10) | 043607 | treasury_10y | 2016-03-08 | 2026-12-01 | 559 |
| ZB | 020601 | treasury_bond | 2006-06-13 | 2026-12-01 | 1,069 |
| UB (Ultra bond) | 020604 | treasury_bond | 2010-03-02 | 2026-12-01 | 875 |
| ZQ (30-day fed funds) | 045601 | fed_funds | 2006-06-13 | 2026-12-01 | 1,069 |
| SR3 | 134741 | sofr | 2018-07-24 | 2026-12-01 | 436 |
| SR1 | 134742 | sofr | 2018-07-03 | 2026-12-01 | 440 |
| SR3 at FMX | 134FM1 | sofr | 2026-08-25 | 2026-12-01 | 13 |
| GE (3-month Eurodollar) | 132741 | eurodollar | 2006-06-13 | 2023-06-13 | 888 |
| Micro 10-year yield | 04360Y | treasury_10y | 2022-04-12 | 2026-10-06 | 170 |
| DTCC GCF Repo Index futures (NYSE Liffe) | 045L2T | repo | 2012-08-07 | 2014-06-03 | 96 |

Each report type has 8,822 rows. CFTC market names change over time, for example "10-YEAR U.S.
TREASURY NOTES" became "UST 10Y NOTE" in 2022, so select on `contract` or `contract_code`, not on `market`.

## Release timing

From the CFTC: reports are "generally published each Friday at 3:30 pm Eastern Time", using the
preceding Tuesday's data, and "Federal holidays may delay release by one or two days"
([COT](https://www.cftc.gov/MarketReports/CommitmentsofTraders/index.htm),
[release schedule](https://www.cftc.gov/MarketReports/CommitmentsofTraders/ReleaseSchedule/index.htm)).
`available_at` is set in three ways:

- **Normal weeks.** Release is on the Friday of the as-of week at 15:30 New York. If a federal
  holiday falls after the as-of date and up to that Friday, release is the next federal business
  day after the Friday. This reproduces every date in the CFTC's 2026 schedule, including the six
  delayed releases (unit test).
- **2025 shutdown.** The as-of dates 2025-09-30 to 2025-12-16 use the CFTC's catch-up schedule in
  press release 9147-25 (first catch-up 2025-11-19, normal again from 2025-12-29). These are planned
  dates; the actual dates were not confirmed.
- **2013 and 2018-19 shutdowns** (`release_estimated = True`, 150 rows per report type).
  - 2013: as-of 2013-10-01 to 10-29 are dated 2013-11-08, when the CFTC expected to be back on
    schedule ([6745-13](https://www.cftc.gov/PressRoom/PressReleases/6745-13)).
  - 2018-19: as-of 2018-12-24 to 2019-03-05 are dated 2019-03-08. The catch-up started
    2019-02-01 at two reports a week "until the reports are current"
    ([7864-19](https://www.cftc.gov/PressRoom/PressReleases/7864-19)); 2019-03-08 is that
    schedule's end. The CFTC's end date was not found, so this is an estimate.

The rule raises an error for an as-of date on a Thursday, Friday or weekend day. On 2026-10-27
the CFTC announced reports twice a week by the end of 2026: Monday data on Wednesday and Wednesday
data on Friday ([9316-26](https://www.cftc.gov/PressRoom/PressReleases/9316-26)). When that
starts, Monday as-of dates will be dated Friday by the current rule. That is conservative but
two days late, so update `cot_release_date` then.

## Checks run (2026-12-06)

| check | result |
|---|---|
| duplicate keys | 0 |
| total reportable + non-reportable long (and short) = open interest | 0 violations |
| total reportable long = sum of category long + spread | 0 violations |
| combined open interest ≥ futures-only open interest (ZN) | 0 violations |
| ZN futures-only open interest vs the legacy COT file (`data/cftc/cot_legacy_futures.csv`) | 1,069 common weeks, 0 mismatches |
| as-of weekday | Tuesday 8,713 rows, Monday 103 (holiday weeks), Wednesday 6 |
| more than one as-of date in a week | none |
| ZN spacing between reports | 7 days (1,046), 6 or 8 days (11 each, holiday weeks) |
| release lag (days after as-of) | 3 days for 961 of 1,069 dates; 6-7 in holiday weeks; up to 74 in shutdowns |

## Gaps and doubts

- TFF history starts 2006-06-13; the CFTC did not publish TFF earlier.
- The annual files are current snapshots. CFTC corrections to past weeks overwrite values and are not dated.
- The 2018-19 bound and the 2025 planned dates (see above) are not confirmed actual release times.
