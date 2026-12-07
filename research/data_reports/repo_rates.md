# Repo and overnight rates: NY Fed reference rates, OFR Short-term Funding Monitor, DTCC GCF

Built 2026-12-06 by `scripts/fetch_nyfed.py --datasets rates` and `scripts/fetch_ofr.py`. Read
them with `ustalpha.data.funding.reference_rates()` and `ofr_repo(vintage)`.

## 1. NY Fed reference rates

**Source.** The Markets API, one request per calendar year:
`https://markets.newyorkfed.org/api/rates/all/search.json?startDate=..&endDate=..`
(no key). Terms: the New York Fed terms of use. Its reference-rate data must be shown with
the notice "... is subject to the Terms of Use posted at newyorkfed.org"
([terms](https://www.newyorkfed.org/privacy/termsofuse)).

**Files.** Raw: `data/raw/nyfed/rates/YYYY.json.gz` (27 files). Clean:
`data/funding/nyfed_rates/year=YYYY/`, one row per `(date, rate_type)`, with these columns:

- `rate_pct` and the 1st, 25th, 75th and 99th percentiles (`p01_pct` ... `p99_pct`)
- `volume_usd_bn` (USD bn)
- `target_from_pct` and `target_to_pct` (EFFR)
- the old EFFR fields `intraday_low_pct`, `intraday_high_pct` and `std_dev_pct` (to 2016-02)
- `avg30d_pct`, `avg90d_pct`, `avg180d_pct` and `sofr_index` (SOFRAI rows)
- `revision_indicator` (`r` for revised) and `available_at`.

| rate | first | last | rows | revised |
|---|---|---|---:|---:|
| EFFR | 2000-07-03 | 2026-12-03 | 6,639 | 35 |
| OBFR | 2016-03-01 | 2026-12-03 | 2,703 | 1 |
| SOFR, BGCR, TGCR | 2018-04-02 | 2026-12-03 | 2,166 each | 0 |
| SOFRAI (30/90/180-day averages, index) | 2020-03-02 | 2026-12-04 | 1,689 | 0 |

EFFR before 2016-03-01 has no volume or percentiles (3,936 rows). Before then it was a
brokered-trade rate with intraday high, low and standard deviation, which is a methodology break.

**Release timing.** SOFR, BGCR and TGCR for business day t are published at about 08:00 New York
on the next business day. EFFR and OBFR are published at about 09:00. A rate can be revised at
about 14:30 the same day when the change exceeds 1 bp
([NY Fed](https://www.newyorkfed.org/markets/reference-rates/additional-information-about-reference-rates)).
`available_at` sets the "next business day" to **that series' own next observation date**,
because SOFR follows the bond-market calendar while EFFR follows the Fed calendar. The latest
row falls back to the federal calendar. Rows flagged `r` are dated at 14:30, because the API
serves the revised value. SOFRAI rows are dated by their publication day, since they compound
SOFR through the previous day. They are therefore public at 08:00 on their own date: on
Sunday 2026-12-06, the latest SOFRAI row is dated Friday 12-04, while the latest SOFR row is
dated Thursday 12-03.

**Checks.**

| check | result |
|---|---|
| duplicate `(date, rate_type)` | 0 |
| percentile order p01 ≤ p25 ≤ rate ≤ p75 ≤ p99 | 0 violations |
| SOFR vs the existing `data/macro/sofr.csv` (FRED) | 2,165 common dates, max difference 0.0 bp |
| EFFR vs `data/macro/effr.csv` (FRED) | 6,632 common dates, max difference 0.0 bp |
| SOFR − TGCR | mean 1.8 bp, sd 1.5 bp, range −4 to 13 bp |
| SOFR business days missing a value | Good Fridays 2019-2026 (bond market closed; expected) |
| EFFR dated on a weekend | 1 row: 2003-07-20 (Sunday), 1.02%; a source oddity, kept |
| publication lag in calendar days | 1 to 4 (SOFRAI 0) |

## 2. OFR Short-term Funding Monitor: repo

**Source.** The OFR API ("does not require tokens or registration"), one request per calendar
year: `https://data.financialresearch.gov/v1/series/dataset?dataset=repo&start_date=..&end_date=..`
([API](https://www.financialresearch.gov/short-term-funding-monitor/api/),
[dataset](https://www.financialresearch.gov/short-term-funding-monitor/datasets/repo/)).
Terms: the OFR's legal notice says "No copyright may be claimed for any work on this website"
and asks for credit ([legal notices](https://www.financialresearch.gov/legal-notices/)). The
rates are "not intended to be referenced in contracts".

**Files.** Raw: `data/raw/ofr/repo/YYYY.json.gz` (2014-2026). Clean: `data/funding/ofr_repo/year=YYYY/`,
one row per `(date, mnemonic)`, and `data/funding/ofr_repo_metadata.parquet`, which holds the
name, description, unit, start date and last update of each mnemonic. The mnemonic
`REPO-<service>_<measure>_<segment>-<P|F>` is split into these columns:

- `service`: DVP (FICC's centrally cleared delivery-versus-payment service), GCF (FICC's General
  Collateral Finance service), TRI (tri-party) or TRIV1 (tri-party excluding Federal Reserve
  transactions).
- `measure`: `average_rate` goes in `rate_pct`; outstanding and transaction volume go in
  `volume_usd` (USD).
- `segment`: T (Treasury), AG (agency and GSE), CORD (corporate debt), O (other), TOT (total), or a
  term bucket (OO overnight/open, B27 2-7 days, B830 8-30 days, LE30 ≤ 30 days, G30 > 30 days).
- `vintage`: preliminary or final. The two are **kept apart** and never mixed by the reader.

The DVP series are broken down by term only; there is no DVP collateral split. There are no
DVP percentiles. 160 of the 164 listed mnemonics have data.

| service | vintage | first | last | rows |
|---|---|---|---|---:|
| DVP | preliminary | 2018-05-07 | 2026-12-03 | 25,921 |
| DVP | final | 2018-05-07 | 2026-06-30 | 24,370 |
| GCF | preliminary | 2018-05-07 | 2026-12-03 | 26,751 |
| GCF | final | 2018-05-07 | 2026-06-30 | 25,466 |
| TRI | preliminary | 2014-08-22 | 2026-12-02 | 49,375 |
| TRI | final | 2014-08-22 | 2026-06-30 | 47,481 |
| TRIV1 | preliminary | 2014-08-22 | 2026-12-02 | 49,268 |
| TRIV1 | final | 2014-08-22 | 2026-06-30 | 47,369 |

Missing observations (no trading, or disclosure edits) are dropped.

**Release timing.** "The preliminary release is published daily at 3 p.m." Centrally cleared data
(DVP, GCF) "generally" come with a one-day lag and tri-party with a two-day lag. "Final series
are updated on a quarterly basis, covering data for the previous quarter", and releases are not
published on government holidays. `available_at` for preliminary rows is 15:00 New York, 1 federal
business day (DVP, GCF) or 2 (TRI, TRIV1) after the date. This matches the latest dates on
Sunday 2026-12-06 (DVP/GCF 12-03, TRI 12-02). The final-row date is a **conservative bound**: the
start of the third quarter after the value's quarter (e.g. Q1 to 1 October). On 2026-12-06 the
final series still ended at 2026-06-30, so Q3 finals had not appeared 67 days after the quarter
ended, and a bound of the next quarter's end would have been too tight. Studies should use the
preliminary vintage.

**Checks.**

| check | result |
|---|---|
| duplicate `(date, mnemonic)` | 0 |
| units: rates in Percent, volumes in USD (metadata) | all match |
| final − preliminary rate (common dates) | 61,978 pairs; 0.1% differ, all in TRI, max 51 bp |
| final / preliminary volume | median and p99 difference 0%, max 36% |
| OFR TRI Treasury rate − TGCR | mean 0.5 bp, sd 1.7 bp |
| OFR GCF Treasury rate − BGCR | mean 6.2 bp, sd 5.7 bp (GCF trades above tri-party) |
| OFR DVP total rate − SOFR | mean −1.0 bp, sd 3.8 bp |

**Doubt.** Final and preliminary agree on 99.9% of common dates. Either revisions are rare, or the
API's preliminary series have been overwritten by corrected values. Without archived vintages
this cannot be told apart. If the second is true, the "preliminary" history is not exactly what
was public on the day.

## 3. DTCC GCF Repo Index: not built

A public download exists. The index page
(`https://cms-prod.dtcc.com/globalassets/ftp/ficc/gcfindex.html`, linked from
[DTCC GCF Repo Index](https://www.dtcc.com/market-index-data/charts/dtcc-gcf-repo-index)) offers a
one-year CSV (`/data/gcfindex.csv`, 13 KB) and a "Historical Index Data" workbook
(`GCF-Index-Graph.xlsx`, 589 KB, last modified 2025-11-25). It was **not downloaded**, for two reasons:

- The page says "By downloading the data you agree to DTCC's terms and conditions". The data
  is "provided under limited license", so downloading means accepting terms on the owner's
  behalf.
- The [DTCC Terms of Use](https://www.dtcc.com/terms) forbid compiling the Content "into a database",
  and also forbid using "any automated device, computer program, tool, algorithm, bot or similar process to mine or
  systematically scrape or extract" it.

So no `scripts/fetch_dtcc_gcf.py` was written. The owner can read the terms and decide whether
to download the workbook by hand and whether research use is allowed. Without DTCC, the
nearest free substitutes are the OFR GCF Treasury and agency rates (from 2018-05) and BGCR (from 2018-04).
