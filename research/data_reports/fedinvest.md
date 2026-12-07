# FedInvest cash Treasury prices per CUSIP and the security master

Built 2026-12-06 for Part D1 of `research/briefs/data_free_build.md`.
Status: **automated fetch stopped; history by hand (owner, 2026-12-06)**, see [Fetch status and terms](#fetch-status-and-terms).
Only 263 price dates are on disk: 2025-12-01 to 2026-12-04 in full, plus nine probe
dates in 2008 to 2015. Every number below comes from those dates and must be rerun
once the fetch finishes.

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
2. All timing and GSW numbers cover 2025-2026 only.
3. The cause of the 2008-2010 10y gap to GSW is unknown.
4. The EOD bill prices on the day before a holiday look about two days off.
5. Terms of use and robots.txt, as above.
