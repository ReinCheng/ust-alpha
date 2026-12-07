# NY Fed SOMA securities lending by CUSIP

Built 2026-12-06 by `scripts/fetch_nyfed.py --datasets seclending`; read with
`ustalpha.data.funding.seclending_details()` and `seclending_operations()`.

## Source and terms

The New York Fed lends SOMA Treasury holdings overnight against Treasury collateral in a daily
auction. Every operation's results, with one line per CUSIP, come from the Markets API,
one request per calendar month:
`https://markets.newyorkfed.org/api/seclending/all/results/details/search.json?startDate=..&endDate=..`
(no key). The New York Fed's terms grant a "non-exclusive license ... to use, copy, and
distribute Content", with attribution to the New York Fed
([terms of use](https://www.newyorkfed.org/privacy/termsofuse), last updated 2023-06-09).
[Program page](https://www.newyorkfed.org/markets/desk-operations/securities-lending) ·
[FAQ](https://www.newyorkfed.org/markets/sec_faq)

## Files

- Raw: `data/raw/nyfed/seclending/YYYY-MM.json.gz`. These are the API's JSON bytes, gzip-compressed,
  in 333 files totalling 16 MB. `manifest.jsonl` logs each file's URL, download time, size and SHA-256.
- `data/funding/nyfed_seclending/operations/year=YYYY/`: one row per operation. The primary key
  is `operation_id`. Columns: type (`Securities Lending` or `Extensions`), operation,
  settlement and maturity dates, `release_time_ny` and `close_time_ny` (New York clock text),
  `last_updated_ny` (UTC), and total par submitted, accepted or extended in USD. Also `note` and
  `available_at`.
- `data/funding/nyfed_seclending/details/year=YYYY/`: one row per operation and CUSIP. The primary
  key is `(operation_id, cusip, detail_seq)`. Columns: `par_submitted_usd`, `par_accepted_usd`,
  `par_extended_usd` (extensions only), and `wavg_rate_pct`, the weighted average fee in
  percent as published. `wavg_fee_bp` is the same fee in bp. Also `soma_holdings_usd`,
  `theo_avail_to_borrow_usd`, `actual_avail_to_borrow_usd`, `outstanding_loans_usd`, and
  `available_at`.

## Release timing

The operation date is a New York business day. Results are public at **the operation's
close (`closeTime`, 12:15 New York on 6,829 of 6,862 lending operations) plus 5 minutes**. If the API's
`lastUpdated` stamp falls later on the same day, or within 3 days of that time, the
row is dated at the stamp instead. Later stamps are archive backfills, such as 2006 stamps on
1999 rows, and are ignored. Since 2010, `lastUpdated` minus the close has a median of
1 minute, a 99th percentile of 4 minutes and a maximum of 5 minutes, so the 5-minute allowance covers
every case. Overnight extensions (`EX ...`, from 2006-12-13) are posted the next morning.
Their `available_at` is the next federal business day at 06:00 New York, or the later
`lastUpdated` stamp (typically 06:00 to 06:04).

## History

- **1999-04-29 to 2026-12-04.** The table has 9,590 operations: 6,862 lending operations and
  2,728 extensions. It has 582,456 detail rows, of which 576,254 are lending rows covering
  3,091 CUSIPs, with a median of 96 CUSIPs per operation.
- Most days have one lending operation. On 17 days from 2018 to 2026 there is a second small
  operation with id suffix ` 99`, accepting about USD 70-80 million. These look like test or
  small-value operations, so filter on `operation_id` when that matters.
- Federal business days with no lending operation: 84 in total, mostly 1999-2004 (2002: 22),
  then one a year, around year end. On 13 days there is an operation but the federal calendar
  shows a closure. Those are Saturday-holiday Fridays and national days of mourning, when the
  Fed was open.
- `soma_holdings_usd` is zero in every row before 2005 and in 87% of 2005 rows. The field
  was not populated before then, so it must not be read as zero holdings.

## Fee floor (the minimum winning fee changed over time)

The fee is a specialness proxy only above the program's minimum fee. The **observed** daily
minimum accepted fee, from the data (all lending lines with accepted par > 0), is:

| period | floor (bp) |
|---|---:|
| 1999-04-29 to 2001-09-17 | 150 |
| 2001-09-18 to 2003-06-25 | 100 |
| 2003-06-26 to 2004-06-30 | 75 |
| 2004-07-01 to 2007-08-20 | 100 |
| 2007-08-21 to 2008-10-07 | 50 |
| 2008-10-08 to 2008-12-17 | 10 |
| 2008-12-18 to 2009-04-07 | 1 |
| 2009-04-08 to 2026-12-04 | 5 |

The current FAQ states "The minimum bid rate is 5 basis points". The earlier floors are
inferred from the data and are not taken from a published schedule. Before 2008 the minimum fee
appears to have been set by the Desk and changed with the rate level. The median fee equals the
floor in most years since 2009; the 99th percentile is 5-50 bp and the maximum 300-680 bp.
Use `wavg_fee_bp - floor` as specialness.

## Checks run (2026-12-06)

| check | result |
|---|---|
| duplicate `operation_id` | 0 |
| duplicate `(operation_id, cusip)` | 1: `SL 052710 1` lists 912810DP0 twice (180 mn at 23.7 bp, 3 mn at 5 bp); both kept, `detail_seq` 0 and 1 |
| sum of CUSIP par = operation totals (submitted and accepted) | 6,862 of 6,862 match |
| accepted > submitted | 0 |
| fee missing | 3,416 rows, all with accepted par 0 (the API writes `"N/A"`) |
| fee present with accepted 0 | 3 rows |
| operations with a note | 5 ("No propositions were received for this operation.") |
| earliest lending `available_at` (New York clock) | 11:50, one operation with an 11:45 close; 2 operations (2006-12-06, 2006-12-07) moved to 2006-12-08 19:19 by their `lastUpdated` |
| `available_at` earlier than `lastUpdated` | 1,845 lending operations, all archive backfills (stamp more than 3 days later) |

## Gaps and doubts

- Values are the API's current snapshot, so later corrections to old operations cannot be dated.
- Close times other than 12:15 appear (11:45-15:35) on a few days, and `available_at` follows the field.
- Specialness against the general collateral (GC) rate is not in this table. Join on the operation date with `reference_rates(["TGCR"])`
  (from 2018) or OFR GCF rates if needed.
