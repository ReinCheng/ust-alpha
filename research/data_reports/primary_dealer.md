# NY Fed primary dealer statistics (FR 2004)

Built 2026-12-06 by `scripts/fetch_nyfed.py --datasets pd`. Read it with
`ustalpha.data.funding.primary_dealer(keyids)`.

## Source and terms

Weekly positions, transactions, financing and fails of the primary dealers, from the Markets API
([statistics page](https://www.newyorkfed.org/markets/counterparties/primary-dealers-statistics)).
The data come from four requests, no key:

- `https://markets.newyorkfed.org/api/pd/get/all/timeseries.csv`: every series and every as-of
  date in one 27 MB CSV. This is one request, rather than one per as-of date.
- `/api/pd/list/asof.json`: the as-of dates, with the series break of each.
- `/api/pd/list/timeseries.json`: key ids and descriptions, for the current break only.
- `/api/pd/list/seriesbreaks.json`: the breaks.

Terms: the New York Fed terms of use, which allow use, copying and distribution with attribution
([terms](https://www.newyorkfed.org/privacy/termsofuse)).

## Files

Raw files are in `data/raw/nyfed/pd/` (`timeseries_all.csv.gz`, `asof.json.gz`,
`list_timeseries.json.gz`, `seriesbreaks.json.gz`, and `manifest.jsonl`). The clean table is
`data/funding/nyfed_primary_dealer.parquet`, with one row per `(asof_date, keyid)` and these columns:

- `value_usd_mn`: USD millions; NaN when withheld.
- `value_flag`: empty for a number, `*` for withheld (88,383 rows), `N/A` for not available (614 rows).
- `series_break` and `description`.
- `available_at`.

## Series breaks (the reporting form changed; key ids change meaning across breaks)

| break | as-of dates | series | rows |
|---|---|---:|---:|
| SBP2001 | 1998-01-28 to 2001-06-27 | 79 | 14,141 |
| SBP2013 | 2001-07-04 to 2013-03-27 | 148 | 86,340 |
| SBN2013 | 2013-04-03 to 2014-12-31 | 652 | 59,984 |
| SBN2015 | 2015-01-07 to 2021-12-31 | 1,185 | 308,665 |
| SBN2022 | 2022-01-05 to 2024-06-28 | 1,485 | 149,050 |
| SBN2024 | 2024-07-03 to 2026-11-25 | 1,539 | 151,014 |

In total there are 769,194 rows, 2,290 key ids and 1,982 as-of dates. Do not splice a key id
across a break without checking its definition. Descriptions are available only for the 1,539
current-break key ids; 197,027 rows have none. A current key id that also appears in an older
break carries the current description on those older rows too, so check the old definition. The as-of dates are
1,505 Wednesdays, one every 7 days with no gaps, plus 477 other weekdays (2015-01-20 to
2026-11-19) that carry only agency MBS series dated by settlement or class (`PDMEF`, `PDCBF`,
`PDCAF`, `PDMEG` and `PDCCG` prefixes; the same families also have Wednesday rows).

## Release timing

"Data are updated on Thursdays at approximately 4:15 p.m. with the previous week's statistics."
On Sunday 2026-12-06 the latest as-of date is Wednesday 2026-11-25, which fits a release on
Thursday 2026-12-03, eight days later. `available_at` is the first Thursday at least 8 days
after the as-of date, at 16:15 New York. If that Thursday is a federal holiday, it moves to the
next federal business day: as-of 2026-11-18 is dated Friday 2026-11-27 (after Thanksgiving). For
the non-Wednesday MBS rows this is an upper bound (lags of 9-15 days). Release lags in the table:
8 days for 692,133 rows, 9-15 days for the rest.

## Checks run (2026-12-06)

| check | result |
|---|---|
| CSV header and duplicate `(asof_date, keyid)` | as expected; 0 duplicates |
| every as-of date has a series break | yes |
| Wednesday as-of spacing | 1,504 gaps of exactly 7 days |
| example: `PDPOSGST-TOT` (net UST positions excl. TIPS) | 2026-11-11 456,007; 11-18 452,842; 11-25 520,028 (USD mn) |

## Gaps and doubts

- The bulk CSV is the API's current snapshot. Dealers' resubmissions after the first release are
  not dated.
- The meaning of `*` is not defined on the statistics page. It is presumed to mark values withheld for
  confidentiality, and is stored as NaN with the flag.
- The release rule is the current one. Older eras, especially before 2013, may have used a
  different weekday or lag. This was not verified.
