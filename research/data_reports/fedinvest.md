# FedInvest cash Treasury prices per CUSIP and the security master

Built 2026-12-06 for Part D1 of `research/briefs/data_free_build.md`.
Status: **automated fetch stopped; history by hand (owner, 2026-12-06)**, see [Fetch status and terms](#fetch-status-and-terms).
The initial HTML fetch covered 263 price dates, from 2025-12-01 to 2026-12-04 plus nine probe
dates in 2008 to 2015. The [manual inbox audit](#manual-inbox-2018-10-to-2026-12) extends the
coverage, quality and timing checks. The earlier tables describe the HTML sample.

## Sources

| table | source | access |
| --- | --- | --- |
| `data/cash/fedinvest/` | TreasuryDirect FedInvest "Historical Prices", [form](https://www.treasurydirect.gov/GA-FI/FedInvest/selectSecurityPriceDate) | HTML form, one page per date |
| `data/cash/securities/` | Fiscal Data [`auctions_query`](https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/accounting/od/auctions_query), every auction since 1979-10-31 | JSON API |
| (gap fill) | TreasuryDirect [`TA_WS/securities/auctioned`](https://www.treasurydirect.gov/TA_WS/securities/auctioned?format=json&days=60) | JSON API |

The FedInvest form needs a browser-like session. The script sends a GET for the form, which
returns a session cookie and a hidden `_csrf` token. It then POSTs `priceDate`, `_csrf`
and `submit=Show Prices` with the form URL as Referer. Finally it follows the 302 to
`securityPriceDetail` with the same cookie and Referer. A POST without the session gets
HTTP 403. Each detail page also carries a fresh `_csrf`, so one session covers every date:
two requests per date, at least 2 s apart. The page also offers CSV and XML exports. They
were not used, because the brief asks for the HTML to be kept.

## What BUY, SELL and END OF DAY are

The Fiscal Service's terms for market-based Treasury special securities define the two
intraday prices. Appendix 1, [purchase and sale prices](https://tfx.treasury.gov/system/files/2024-05/Appendix-1-2-4300.pdf),
applies to bills, fixed-coupon notes and bonds, FRNs and TIPS:

- **BUY** (purchase price) is the "average of the prevailing bid and offered Prices". It is
  the **bid-offer mean**.
- **SELL** (redemption price) is the "prevailing bid Price". It is the **bid**.
- Both come from a New York Fed survey of dealers. The survey runs "between approximately
  11:15 a.m. and 11:45 a.m. (Eastern Time)" each business day. For bills, the survey gives
  discount rates and Treasury converts them to prices.
- **END OF DAY** has no formal definition that we could find. The Fiscal Service dataset
  entry says the file holds investment and redemption prices and "end of day portfolio
  valuations" ([data.gov](https://catalog.data.gov/dataset/federal-investments-program-rates-and-prices)).
  The data below place it at about **15:30 New York**.
- Release: the Today's Prices page says current-day prices are not available until after
  1:00 p.m. ([page](https://www.treasurydirect.gov/GA-FI/FedInvest/todaySecurityPriceDate.htm),
  read 2026-12-06).
  END OF DAY comes later. The 2026-12-04 (Friday) page fetched on Sunday 2026-12-06 at
  20:54 New York still had every END OF DAY as 0.000000, while 2026-12-03 was complete.
  So END OF DAY for day d is filled in on a later business day.

### Check against futures: the clock time of each price

Method (`ustalpha.data.cash.snapshot_time_profile`): for each New York clock time t at
1-minute resolution, take the futures change from the previous cash date to this one at t
(front contract from the `rates_1m` panel, same contract both days). Correlate it with the
daily change in the on-the-run issue's yield (same CUSIP both days). The clock time with
the highest R² is where the cash price was taken.

On-the-run yield changes against front futures, 2025-12-01 to 2026-11-27:

| term / futures | price | day pairs | best time (ET) | R² best | R² 11:30 | R² 13:00 | R² 15:00 | R² 15:30 | R² 16:00 |
| --- | --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2y / ZT | BUY | 184 | 11:30 | 0.982 | 0.982 | 0.839 | 0.665 | 0.558 | 0.508 |
| 2y / ZT | SELL | 184 | 11:30 | 0.970 | 0.970 | 0.824 | 0.654 | 0.549 | 0.499 |
| 2y / ZT | EOD | 178 | 15:30 | 0.974 | 0.541 | 0.632 | 0.918 | 0.974 | 0.942 |
| 5y / ZF | BUY | 190 | 11:30 | 0.994 | 0.994 | 0.839 | 0.698 | 0.611 | 0.571 |
| 5y / ZF | SELL | 190 | 11:30 | 0.992 | 0.992 | 0.836 | 0.697 | 0.608 | 0.568 |
| 5y / ZF | EOD | 186 | 15:29 | 0.992 | 0.614 | 0.695 | 0.936 | 0.992 | 0.971 |
| 10y / ZN | BUY | 226 | 11:30 | 0.969 | 0.969 | 0.800 | 0.681 | 0.632 | 0.591 |
| 10y / ZN | SELL | 226 | 11:30 | 0.970 | 0.970 | 0.801 | 0.683 | 0.634 | 0.592 |
| 10y / ZN | EOD | 222 | 15:31 | 0.972 | 0.655 | 0.722 | 0.900 | 0.971 | 0.947 |
| 30y / ZB | BUY | 226 | 11:30 | 0.972 | 0.972 | 0.823 | 0.722 | 0.653 | 0.634 |
| 30y / ZB | SELL | 226 | 11:30 | 0.972 | 0.972 | 0.822 | 0.721 | 0.652 | 0.632 |
| 30y / ZB | EOD | 218 | 15:30 | 0.970 | 0.652 | 0.713 | 0.899 | 0.970 | 0.936 |

In plain terms:

- **BUY and SELL are 11:30 New York snapshots.** This matches the survey window.
- **END OF DAY is a 15:30 New York snapshot.** That is close to the CME settlement window
  (14:59 to 15:00 Central, which is 15:59 to 16:00 New York). It is not the 17:00 close.
  The peaks are sharp: R² falls by 0.03 to 0.08 at 15:00 and at 16:00.
- The check covers 2025-2026 only. It should be rerun by period (the script splits at
  2012, 2017 and 2022) once the history is on disk. The survey time or the EOD source
  could have changed over the years.

Also consistent: END OF DAY tracks the Fed's end-of-day GSW curve more closely than BUY
does. For the on-the-run 5y, the sd of the gap is 0.4 bp for EOD and 1.6 bp for BUY in
December 2025 (see the GSW table below).

### Release times used in the table

| column | available from (`*_available_at`, UTC) | basis |
| --- | --- | --- |
| `buy_px`, `sell_px` | 13:00 New York on `date` | the 1:00 p.m. posting note; the quotes are from about 11:30 |
| `eod_px` | 13:00 New York on the **next FedInvest price date** (the next weekday if `date` is the last one) | Friday's EOD was still empty on Sunday night. The exact posting time is unknown, so this is the conservative choice |

A study may use a price only from its `*_available_at`. The snapshot times above (11:30
and 15:30) say what market state the price reflects. They do not say when it can be known.

## Tables and fields

### `data/cash/fedinvest/year=<Y>/part.parquet`, primary key `(date, cusip)`

| column | unit / meaning |
| --- | --- |
| `date` | price date (calendar date, `datetime64`) |
| `cusip` | 9-character CUSIP |
| `type_raw` | SECURITY TYPE as printed (`MARKET BASED BILL/NOTE/BOND/FRN`, `TIPS`; blank on early pages) |
| `security_type` | `bill`, `note`, `bond`, `tips`, `frn` (from the page, else the security master, else the CUSIP prefix) |
| `coupon_pct` | annual coupon, percentage points (FRN: the printed rate; bills 0) |
| `maturity`, `call_date` | dates (`call_date` only for old callable bonds) |
| `buy_px`, `sell_px`, `eod_px` | clean price per 100 par; source `0.000000` stored as NaN; TIPS prices are real (not index-adjusted) |
| `terms_from_master` | True where the page printed no maturity, so coupon and maturity come from the master |
| `buy_sell_available_at`, `eod_available_at` | UTC, see above |

Yields (`prices(..., with_yields=True)` or `add_yields`): `buy_yield_pct`,
`sell_yield_pct` and `eod_yield_pct`, all in percent. The convention is actual/actual,
semiannual street convention, with simple interest in the final coupon period. Bills use
the same rule on a six-month grid back from maturity. Callable bonds get yield to worst;
FRNs get NaN. Settlement is **T+0 for bills and T+1 for coupon securities**. This was found
empirically: with T+1 for bills, the yield of a 20 to 60 day bill jumps by +21.9 bp on
average on Fridays, and the pattern disappears with T+0. For notes under 120 days, T+0
gives a -3.1 bp Friday pattern and T+1 gives none. Market holidays are ignored in the
settlement step. Odd first coupons are not modelled. Checks: the yield matches an
independent cash-flow sum to 1e-7 % (tests), and price-to-yield-to-price round trips over
random inputs (hypothesis). BUY yield on auction day minus the auction high yield
(11:30 vs 13:00) is +0.41 bp with an sd of 1.75 bp over 22 auctions in 2026.

### `data/cash/securities/auctions.parquet`, primary key `(cusip, auction_date)`

The table has 11,206 auctions from 1979-10-31 to 2026-12-03. Of these, 11,154 rows come
from Fiscal Data and 52 recent ones from TreasuryDirect, because Fiscal Data's newest
auction is 2026-10-22. Fiscal Data values win; empty Fiscal Data fields are filled from
TreasuryDirect (for example the coupon of the October 2026 5y TIPS). Fields:
`security_type`, `security_term`, `original_security_term`, `term_years`, `reopening`,
`cash_management_bill`, `announcement_date`, `close_time_et`, `results_at_utc`
(close + 2 min), `issue_date`, `original_issue_date`, `dated_date`,
`original_dated_date`, `first_coupon_date`, `maturity`, `call_date`, `coupon_pct`,
`high_yield_pct`, `offering_amt_usd`, `total_accepted_usd` and `source`. The close time,
and so `results_at_utc`, is missing for every auction before 2008 and for 77% of those in
2000-2009.

### `data/cash/securities/securities.parquet`, primary key `cusip`

The master has 5,124 CUSIPs: 3,034 bills, 1,755 notes, 173 bonds, 110 TIPS and 52 FRNs.
Each row carries the type, original term, coupon, original issue date, dated date, first
coupon date, maturity, call date, first and last auction dates, `n_auctions`,
`n_reopenings` and a CMB flag. Every FedInvest CUSIP fetched so far is in the master.

### Reader `ustalpha.data.cash`

The reader offers:

- `prices(start, end, cusips=None, with_yields=False)`, `securities()` and `auctions()`.
- `on_the_run(date, term, kind="note")`, plus `on_the_run_history` and `on_the_run_panel`.
  These return the most recently auctioned **new** issue of that original term as of the
  date, using the auction date. Reopenings do not count. Notes and bonds are pooled, and an
  odd original term such as 29 years 9 months rounds to 30. TIPS, FRNs and bills (CMBs
  excluded) are kept separate.
- Caveat: a new issue first appears in FedInvest on its **issue date**. This was true for
  all 148 new issues issued in 2026 (lag 0 business days). That is 2 to 8 business days
  after the auction, so `on_the_run` by auction date has no FedInvest price during the
  when-issued days.

## Coverage and gaps (fetched so far)

- **First date that answers: between 2008-05-16 and 2008-06-02.** These probes returned an
  empty table: 1999-12-30, 2000-01-03, 2002-01-02, 2005-01-03, 2007-01-03, 2008-01-02,
  2008-04-01, 2008-05-01 and 2008-05-15. The 2008-06-02 page has prices. The full fetch
  starts at 2008-05-01, so it will pin the exact day.
- Rows per day: about 226 in mid-2008, 256 in 2010, 379 in 2015 and 458 to 465 in
  2025-2026. In 2026 a day averages 49 bills, 241 notes, 110 bonds, 53 TIPS and 8 FRNs.
  FRNs first appear between 2010 and 2015, which fits the first FRN auction in January 2014.
- From 2025-12-01 to 2026-12-04 there are 254 price dates. All 11 weekdays without prices
  in that window are federal holidays. A date without prices returns the page with an empty
  table, and that page is stored too.
- Early pages (seen through at least 2008-07-01; by 2008-10-01 they are complete) print no
  SECURITY TYPE, a 0.000% rate and no maturity. The type, coupon, maturity and call date
  then come from the security master (`terms_from_master`).
- Missing prices (source zero): SELL 0%. BUY: notes 10.6%, FRNs 12.3%, TIPS 4.7%, bills
  3.2%, bonds 1.3%; these are mostly issues near maturity. EOD 0.4%, all from 2026-12-04.
  The EOD for 2026-12-04 is not yet filled: run with `--dates 2026-12-04` after 13:00 New
  York on Monday (the manifest marks that page as not final, so any run fetches it again).
- Duplicate `(date, cusip)` rows: 0 (the build fails on any).
- BUY minus SELL: median 0.5/32, never negative, and zero in 7.1% of rows.

## Checks

### Price outliers (yield more than 25 bp above, or below, both neighbours)

This covers 2025-12-01 to 2026-12-04 and maturities over 30 days, 113,698 rows. A steady
move is not flagged. Run on all dates, the check also flags the sparse 2008-2015 probe
dates, because their neighbours are years apart. Those flags are artefacts of the gaps.

| price | flagged rows | by type |
| --- | ---: | --- |
| BUY | 0 | |
| SELL | 39 | bond 18, note 11, TIPS 10 |
| EOD | 63 | bill 17, bond 16, note 12, TIPS 18 |

The flags fall into three groups:

- Old bonds and notes within a year or two of maturity, such as 912810EY0 and 912810EX2.
  Near maturity, a 1/32 price step moves the yield by many bp.
- Short TIPS: the 2026 maturities have real yields between -5% and +3%.
- EOD bill prices on the business day before a market holiday: 2026-01-16, 02-13, 05-22,
  06-18, 07-02, 09-04 and 10-09. Their yields are about 25 to 33 bp too low, as if the EOD
  bill price counted days from the next business day. On ordinary Fridays EOD bills are
  fine. This is not corrected; filter it if you use EOD bills on those days.

### On-the-run yield minus GSW par yield (bp)

The GSW par yield is interpolated at the issue's remaining maturity on the same date. GSW
excludes on-the-run and first off-the-run issues, so a negative value means the on-the-run
issue is rich. Each cell is mean (sd).

| year | price | 2y | 3y | 5y | 7y | 10y | 20y | 30y |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2025 (Dec) | BUY | -2.1 (1.8) | -0.7 (1.1) | -0.1 (1.6) | 0.1 (1.4) | -4.9 (1.2) | 2.6 (1.1) | -3.5 (1.7) |
| 2025 (Dec) | EOD | -2.8 (0.5) | -0.7 (0.8) | -0.1 (0.4) | 0.1 (0.7) | -4.9 (0.6) | 2.7 (0.7) | -3.4 (1.1) |
| 2026 (to Nov 27) | BUY | 0.8 (3.3) | 0.1 (2.8) | -2.0 (2.6) | -1.0 (3.1) | -5.0 (3.1) | 3.0 (2.0) | -5.0 (2.8) |
| 2026 (to Nov 27) | EOD | 1.0 (2.6) | 0.3 (1.7) | -1.9 (1.3) | -0.9 (2.2) | -4.8 (2.2) | 3.2 (1.0) | -4.8 (2.1) |

The 10y and 30y on-the-runs are 4 to 5 bp rich and the 20y is about 3 bp cheap. Those are
the known on-the-run premium and the cheap 20-year sector. On the few 2008-2010 probe dates
the 10y on-the-run sits 16 to 70 bp below GSW. That gap was not investigated; rerun the
check on the full history before relying on it.

## Fetch status and terms

- The background fetch ran from 20:56 to 21:13 New York on 2026-12-06. It fetched 250 of
  4,837 dates (newest first, about 4 s per date) and was **stopped by the agent**, not by
  the site. All replies were HTTP 200; there was no 403 or 429.
- Reason for the stop: [robots.txt](https://www.treasurydirect.gov/robots.txt) allows only
  `usasearch` (with a 2 s crawl delay) and sets `User-agent: * Disallow: /`. The
  [site terms](https://www.treasurydirect.gov/terms.htm) allow viewing and downloading for
  "non-commercial personal use only" and bar redistribution without written consent. The
  brief says to stop and report when a source refuses automated clients, so the owner
  should decide whether this use is acceptable. If it is acceptable, resume with the
  command below. It skips dates already fetched and needs about 5.4 hours. If it is not, ask
  the Fiscal Service for the history, or use a licensed vendor.
- **Owner's decision (2026-12-06): no automated fetching; the owner downloads pages by hand.**
  Pages saved from a browser are filed with `scripts/fetch_fedinvest.py --import <folder>`
  (dated by each page's "Prices For:" heading, manifest `source` = `manual`), which also
  rebuilds the table. The resume command below is kept for reference only and is not to be run.
- The Fiscal Data API has no such restriction. The TA_WS gap fill (one request) sits under
  the same robots.txt.
- Whatever is decided, never commit or publish FedInvest raw pages or prices. Publish only
  aggregates.

Resume and rebuild (run from a checkout, with the data tree as `USTALPHA_DATA_DIR`):

```
USTALPHA_DATA_DIR=<data> nohup uv run --locked python scripts/fetch_fedinvest.py \
    --start 2008-05-01 --end <today> >> <data>/raw/fedinvest/fetch.log 2>&1 &
USTALPHA_DATA_DIR=<data> uv run --locked python scripts/fetch_treasury_securities.py
USTALPHA_DATA_DIR=<data> uv run --locked python scripts/fetch_fedinvest.py --build
USTALPHA_DATA_DIR=<data> uv run --locked python scripts/fetch_fedinvest.py --checks
```

Raw files: `data/raw/fedinvest/html/<year>/<date>.html.gz`. A refetch is stored beside the
first copy as `<date>__<UTC stamp>.html.gz`, and the newest manifest record wins.
`manifest.jsonl` holds one record per request (status, rows, `eod_rows`, SHA-256, path,
fetch time). The security snapshots are in `securities/<UTC stamp>/`. The script stops with
exit code 3 on a 429, or on a 403 that persists after one session renewal. A lock file
stops two runs from overlapping.

## Open doubts

1. The exact END OF DAY source and its posting time are unconfirmed. The 15:30 estimate
   comes from data, and the release rule (13:00 on the next price date) is a conservative
   guess.
2. The GSW comparison covers 2025-2026. The manual inbox timing check below covers 2019-2026.
3. The cause of the 2008-2010 10y gap to GSW is unknown.
4. The EOD bill prices on the day before a holiday look about two days off.
5. Terms of use and robots.txt, as above.

## Manual inbox 2018-10 to 2026-12

The audited inbox contains **962,261 rows on 2,233 price dates** from 2018-01-02 through 2026-12-04.
The requested October-start window accounts for **888,558 rows on 2,045 dates**. The earlier
nine months add 188 dates. All 108 monthly ZIPs were read in place. The 23 loose CSVs for
November and December 2026 match their archived copies. The normalized inbox has zero duplicate
`(date, cusip)` keys. The combined build yields **964,486 rows on 2,242 dates in 13 year partitions**,
including nine HTML-only historical probe dates. [FedInvest Historical Prices](https://www.treasurydirect.gov/GA-FI/FedInvest/selectSecurityPriceDate)

The builder uses the manual CSV on overlapping dates and keeps the HTML-only dates. Both sources
use the same price and date parser. CSV rates are decimal fractions and are converted to percentage
points at the HTML display precision of three decimals. Zero prices become NaN. BUY and SELL are
available at 13:00 New York on the price date. EOD is available at 13:00 New York on the next
observed FedInvest price date, or the next weekday after the latest date. The output stores the
release timestamps in UTC.

To rebuild the year partitions under the configured `USTALPHA_DATA_DIR`, run
`uv run --locked python scripts/ingest_fedinvest_inbox.py`. Add `--audit-only` to reproduce the
aggregate tables with the local security master, auction table and futures panel.

### Coverage and calendars

The calendar comparison runs from the first through the last supplied CSV date. The repository's
default Treasury bond calendar omits Columbus Day and Veterans Day and allows extra full closures.
Its 18 unobserved dates comprise nine Columbus Days, eight Veterans Day observances and one
national day of mourning. The repository federal calendar includes these closures. Removing Good
Friday from its business-day set leaves zero missing dates and nine dates with prices outside the
set. This second check is an operating-calendar proxy. It includes some early closes among its
exclusions. [Treasury calendar conventions](../../.claude/skills/ust-market-microstructure/references/futures.md), [federal calendar and national days of mourning](../../src/ustalpha/data/funding.py).

| Year | Price days | CUSIPs min | CUSIPs median | CUSIPs max | Missing vs. default bond calendar | Missing vs. federal calendar with Good Friday excluded | Observed outside the latter calendar |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2018 | 249 | 388 | 393 | 404 | 3 | 0 | 0 |
| 2019 | 250 | 401 | 403 | 406 | 2 | 0 | 0 |
| 2020 | 251 | 403 | 420 | 425 | 2 | 0 | 0 |
| 2021 | 251 | 421 | 425 | 430 | 2 | 0 | 3 |
| 2022 | 249 | 426 | 431 | 437 | 2 | 0 | 0 |
| 2023 | 250 | 436 | 441 | 446 | 1 | 0 | 2 |
| 2024 | 251 | 444 | 452 | 456 | 2 | 0 | 1 |
| 2025 | 250 | 453 | 457 | 461 | 2 | 0 | 2 |
| 2026, through Dec 4 | 232 | 458 | 462 | 465 | 2 | 0 | 1 |
| Full inbox | 2,233 | 388 | 431 | 465 | 18 | 0 | 9 |

October through December 2018 alone contains 61 price dates with 395, 400 and 404 daily CUSIPs
at the minimum, median and maximum. All three 2018 calendar exceptions in the table fall in that
quarter.

### HTML overlap and security master

The sources share **254 dates and 117,214 `(date, cusip)` keys**. There are zero source-only
keys on overlapping dates, zero one-sided missing prices and zero normalized differences in type,
coupon, maturity or call date.

| Field | Paired nonmissing prices | Different prices | Maximum absolute difference per 100 par |
| --- | ---: | ---: | ---: |
| BUY | 109,092 | 0 | 0.000000 |
| SELL | 117,214 | 0 | 0.000000 |
| EOD | 116,749 | 0 | 0.000000 |

All 1,897 manual CUSIPs match the security master by CUSIP. **Zero maturities and zero fixed
coupons differ.** The maturity check covers all 1,897 CUSIPs. The coupon check covers 1,853
including zero-coupon bills. The other 44 are FRNs, whose printed rates reset.
[Fiscal Data auction records](https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/accounting/od/auctions_query).

### Missing prices and yield flags

The shares are percentages of rows in each year and security type. Across the complete inbox,
7.19% of BUY, 0.094% of SELL and 0.048% of EOD prices are missing. All 465 EOD missing values
are on the latest delivered date, 2026-12-04. SELL is missing across all CUSIPs on one date in
2024 and one in 2025, with one other missing SELL observation in 2020.

| Year | Security type | Rows | BUY missing % | SELL missing % | EOD missing % |
| --- | --- | ---: | ---: | ---: | ---: |
| 2018 | bill | 8,352 | 2.502 | 0.000 | 0.000 |
| 2018 | bond | 17,990 | 1.723 | 0.000 | 0.000 |
| 2018 | frn | 1,992 | 12.299 | 0.000 | 0.000 |
| 2018 | note | 59,365 | 10.254 | 0.000 | 0.000 |
| 2018 | tips | 10,387 | 3.553 | 0.000 | 0.000 |
| 2019 | bill | 10,170 | 3.943 | 0.000 | 0.000 |
| 2019 | bond | 18,439 | 1.508 | 0.000 | 0.000 |
| 2019 | frn | 2,000 | 12.300 | 0.000 | 0.000 |
| 2019 | note | 59,485 | 10.490 | 0.000 | 0.000 |
| 2019 | tips | 10,719 | 3.461 | 0.000 | 0.000 |
| 2020 | bill | 12,608 | 3.141 | 0.000 | 0.000 |
| 2020 | bond | 19,112 | 1.952 | 0.000 | 0.000 |
| 2020 | frn | 2,008 | 12.351 | 0.050 | 0.000 |
| 2020 | note | 59,487 | 10.712 | 0.000 | 0.000 |
| 2020 | tips | 11,264 | 3.303 | 0.000 | 0.000 |
| 2021 | bill | 12,786 | 3.207 | 0.000 | 0.000 |
| 2021 | bond | 20,297 | 1.833 | 0.000 | 0.000 |
| 2021 | frn | 2,008 | 12.301 | 0.000 | 0.000 |
| 2021 | note | 59,847 | 10.580 | 0.000 | 0.000 |
| 2021 | tips | 11,772 | 3.160 | 0.000 | 0.000 |
| 2022 | bill | 12,327 | 3.188 | 0.000 | 0.000 |
| 2022 | bond | 21,506 | 1.586 | 0.000 | 0.000 |
| 2022 | frn | 1,992 | 12.299 | 0.000 | 0.000 |
| 2022 | note | 59,335 | 10.200 | 0.000 | 0.000 |
| 2022 | tips | 12,177 | 3.039 | 0.000 | 0.000 |
| 2023 | bill | 12,388 | 3.221 | 0.000 | 0.000 |
| 2023 | bond | 22,902 | 0.672 | 0.000 | 0.000 |
| 2023 | frn | 2,000 | 12.300 | 0.000 | 0.000 |
| 2023 | note | 60,250 | 10.568 | 0.000 | 0.000 |
| 2023 | tips | 12,725 | 2.923 | 0.000 | 0.000 |
| 2024 | bill | 12,425 | 3.565 | 0.402 | 0.000 |
| 2024 | bond | 24,776 | 1.271 | 0.392 | 0.000 |
| 2024 | frn | 2,008 | 12.649 | 0.398 | 0.000 |
| 2024 | note | 60,826 | 10.721 | 0.396 | 0.000 |
| 2024 | tips | 13,217 | 5.031 | 0.401 | 0.000 |
| 2025 | bill | 12,374 | 3.556 | 0.404 | 0.000 |
| 2025 | bond | 26,150 | 1.338 | 0.394 | 0.000 |
| 2025 | frn | 2,000 | 12.650 | 0.400 | 0.000 |
| 2025 | note | 60,539 | 11.008 | 0.400 | 0.000 |
| 2025 | tips | 13,174 | 5.093 | 0.395 | 0.000 |
| 2026 | bill | 11,483 | 3.187 | 0.000 | 0.435 |
| 2026 | bond | 25,588 | 1.383 | 0.000 | 0.442 |
| 2026 | frn | 1,856 | 12.284 | 0.000 | 0.431 |
| 2026 | note | 55,932 | 10.545 | 0.000 | 0.431 |
| 2026 | tips | 12,223 | 4.639 | 0.000 | 0.434 |

`yield_outliers` used the existing 25 bp threshold against both finite neighbours for each
CUSIP and price field. The input contains 932,772 rows with over 30 days to maturity before
checking for finite yields. The count is assigned to the year of the flagged price date.

| Year | BUY flags | SELL flags | EOD flags |
| --- | ---: | ---: | ---: |
| 2018 | 0 | 55 | 45 |
| 2019 | 0 | 25 | 23 |
| 2020 | 0 | 72 | 79 |
| 2021 | 0 | 39 | 41 |
| 2022 | 7 | 99 | 133 |
| 2023 | 142 | 172 | 163 |
| 2024 | 2 | 35 | 157 |
| 2025 | 15 | 55 | 69 |
| 2026 | 0 | 33 | 57 |
| Total | 166 | 585 | 767 |

### Snapshot time by year, 2019–2026

The existing `snapshot_time_profile` compares on-the-run Treasury yield changes with changes
in the matching `rates_1m/v2` front future at each one-minute bar end. Pairs stay within the
calendar year and require the same cash CUSIP and futures contract on both dates, with at least
50 pairs per minute. Each peak cell shows New York time, day-pair count and R². The three EOD
anchors show R². In the 2026 futures panel, the last 15:00 bar end available across all four
roots is 2026-11-25.

| Year | Tenor / root | BUY peak (pairs, R²) | SELL peak (pairs, R²) | EOD peak (pairs, R²) | EOD 15:00 | EOD 15:30 | EOD 16:00 |
| --- | --- | --- | --- | --- | ---: | ---: | ---: |
| 2019 | 2y / ZT | 11:32 (186, 0.977) | 11:32 (186, 0.969) | 15:30 (160, 0.973) | 0.928 | 0.973 | 0.935 |
| 2019 | 5y / ZF | 11:30 (199, 0.994) | 11:30 (199, 0.992) | 15:30 (196, 0.993) | 0.949 | 0.993 | 0.971 |
| 2019 | 10y / ZN | 11:30 (217, 0.981) | 11:30 (217, 0.980) | 15:30 (210, 0.976) | 0.948 | 0.976 | 0.959 |
| 2019 | 30y / ZB | 11:29 (215, 0.970) | 11:29 (215, 0.970) | 15:30 (201, 0.970) | 0.925 | 0.970 | 0.941 |
| 2020 | 2y / ZT | 11:26 (185, 0.703) | 11:26 (185, 0.691) | 15:03 (180, 0.702) | 0.695 | 0.672 | 0.652 |
| 2020 | 5y / ZF | 11:30 (194, 0.959) | 11:30 (194, 0.954) | 15:30 (189, 0.944) | 0.921 | 0.944 | 0.873 |
| 2020 | 10y / ZN | 11:33 (227, 0.948) | 11:39 (227, 0.946) | 15:30 (220, 0.965) | 0.927 | 0.965 | 0.897 |
| 2020 | 30y / ZB | 11:30 (231, 0.933) | 11:30 (231, 0.934) | 15:38 (212, 0.949) | 0.866 | 0.946 | 0.901 |
| 2021 | 2y / ZT | 11:27 (178, 0.876) | 11:33 (167, 0.847) | 15:29 (150, 0.851) | 0.829 | 0.841 | 0.782 |
| 2021 | 5y / ZF | 11:30 (188, 0.987) | 11:30 (188, 0.984) | 15:30 (190, 0.984) | 0.958 | 0.984 | 0.955 |
| 2021 | 10y / ZN | 11:30 (228, 0.928) | 11:30 (228, 0.926) | 15:30 (223, 0.919) | 0.879 | 0.919 | 0.887 |
| 2021 | 30y / ZB | 11:29 (232, 0.944) | 11:29 (232, 0.944) | 15:30 (226, 0.947) | 0.905 | 0.947 | 0.908 |
| 2022 | 2y / ZT | 11:30 (185, 0.983) | 11:30 (185, 0.980) | 15:31 (178, 0.982) | 0.942 | 0.982 | 0.953 |
| 2022 | 5y / ZF | 11:30 (199, 0.994) | 11:30 (199, 0.993) | 15:30 (199, 0.991) | 0.947 | 0.991 | 0.954 |
| 2022 | 10y / ZN | 11:30 (227, 0.961) | 11:30 (227, 0.961) | 15:30 (225, 0.962) | 0.926 | 0.962 | 0.926 |
| 2022 | 30y / ZB | 11:30 (231, 0.908) | 11:30 (231, 0.907) | 15:30 (228, 0.904) | 0.870 | 0.904 | 0.860 |
| 2023 | 2y / ZT | 11:30 (185, 0.995) | 11:30 (185, 0.993) | 15:30 (184, 0.994) | 0.968 | 0.994 | 0.970 |
| 2023 | 5y / ZF | 11:30 (195, 0.994) | 11:30 (195, 0.994) | 15:30 (194, 0.994) | 0.969 | 0.994 | 0.965 |
| 2023 | 10y / ZN | 11:30 (222, 0.966) | 11:30 (222, 0.966) | 15:30 (220, 0.965) | 0.938 | 0.965 | 0.942 |
| 2023 | 30y / ZB | 11:30 (220, 0.934) | 11:30 (220, 0.934) | 15:30 (216, 0.936) | 0.898 | 0.936 | 0.910 |
| 2024 | 2y / ZT | 11:31 (184, 0.988) | 11:31 (184, 0.985) | 15:28 (171, 0.985) | 0.960 | 0.984 | 0.968 |
| 2024 | 5y / ZF | 11:30 (193, 0.995) | 11:30 (193, 0.993) | 15:30 (195, 0.995) | 0.975 | 0.995 | 0.968 |
| 2024 | 10y / ZN | 11:30 (217, 0.982) | 11:30 (217, 0.980) | 15:30 (210, 0.979) | 0.952 | 0.979 | 0.953 |
| 2024 | 30y / ZB | 11:30 (219, 0.977) | 11:30 (219, 0.976) | 15:30 (204, 0.977) | 0.947 | 0.977 | 0.946 |
| 2025 | 2y / ZT | 11:30 (180, 0.984) | 11:30 (180, 0.982) | 15:29 (163, 0.982) | 0.958 | 0.980 | 0.953 |
| 2025 | 5y / ZF | 11:30 (196, 0.993) | 11:30 (196, 0.991) | 15:29 (186, 0.992) | 0.961 | 0.992 | 0.953 |
| 2025 | 10y / ZN | 11:30 (220, 0.969) | 11:30 (220, 0.969) | 15:29 (208, 0.964) | 0.912 | 0.960 | 0.941 |
| 2025 | 30y / ZB | 11:30 (223, 0.977) | 11:30 (223, 0.976) | 15:29 (194, 0.973) | 0.905 | 0.971 | 0.947 |
| 2026 | 2y / ZT | 11:30 (169, 0.982) | 11:30 (169, 0.971) | 15:30 (165, 0.975) | 0.919 | 0.975 | 0.943 |
| 2026 | 5y / ZF | 11:30 (174, 0.994) | 11:30 (174, 0.992) | 15:29 (170, 0.993) | 0.940 | 0.992 | 0.971 |
| 2026 | 10y / ZN | 11:30 (204, 0.970) | 11:30 (204, 0.971) | 15:31 (202, 0.972) | 0.902 | 0.971 | 0.947 |
| 2026 | 30y / ZB | 11:29 (202, 0.972) | 11:29 (202, 0.972) | 15:30 (202, 0.970) | 0.899 | 0.970 | 0.936 |

BUY and SELL peak inside the 11:15–11:45 survey window in all eight years. EOD peaks after
15:00 in every year and tenor. The 15:30 bar fits better than 15:00 in 31 of 32 comparisons.
The 2020 2y profile is the exception at those anchors and peaks at 15:03 with R² of 0.702.
The 2020 30y peaks at 15:38, with a similar fit at 15:30. The other 30 EOD peaks fall between
15:28 and 15:31. Correlation estimates the market snapshot clock. The exact valuation source,
posting time and reason for the weaker 2020 2y fit remain open.

## Correction (2026-12-08): settlement of end-of-day bill prices

Batch 20 agent P found that in 2018-2020 the end-of-day (`eod_px`) price of a bill is for T+1
settlement, not same-day: a bill maturing in two days carries one day of accrual, and the end-of-day
price is exactly 100 the day before maturity. Under T+1 the end-of-day yield sits 0.5-1.5 bp from the
survey yield at every maturity and weekday; under T+0 it is 13-17 bp off for short bills and on
Fridays. Survey prices (`buy_px`, `sell_px`) remain same-day. Any bill yield from `eod_px` should use
T+1 day counts (`research/signals/L0/claude/b20p/REPORT.md`, amendment R3a).
