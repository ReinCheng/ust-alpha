# COI-1 and VVR-1 extract coverage

Data audit on 2026-12-04. The builders use the development, validation and holdout windows
in [`configs/holdouts.toml`](../../configs/holdouts.toml). The new CME tables start on
2010-06-07 or at that month's decision. The CFTC table starts at the January 1990 decision.
Every new table cuts off by 2022-12-31. The builders were exercised end to end on synthetic
fixtures. The real-source coverage below comes from running their table queries in memory
against the existing local data. The contribution contract kept `data/` read-only, so the two
production directories and their manifests were left for the owner to build.

Both builders copy the local `data/studies/carry1/` files byte for byte and replace the root
manifest with one identifying the new study. The source manifest records the expected
observation window. CARRY-1's inherited `dataset_condition.parquet` and `instruments.parquet`
are reference metadata with dates extending into December 2026. The cutoff in this report
applies to the new tables and the copied study observations. See the
[CARRY-1 builder](../../scripts/study_extract_carry1.py) and [data layout](../../docs/DATA_LAYOUT.md).

## COI-1

### Decisions and CFTC availability

- Decisions are at 15:00 New York (UTC in storage) on the last local-date session of each
  month. From June 2010 the session calendar comes from CARRY-1's ZN bar inventory, including
  shortened sessions. Earlier decisions use the last weekday excluding Good Friday as a calendar
  approximation. Exchange-day exceptions in that earlier period are unresolved.
- `data/cftc/cot_legacy_futures.csv` contains as-of dates, names, codes and legacy futures-only OI.
  Its leading metadata line is skipped explicitly so literal `#` characters in the Copper and
  Heating Oil market names survive. The input snapshot has no dedicated release schedule.
  An input `release_time` with its offset or a `release_date` takes precedence when supplied.
  The join uses the latest public issue with release time strictly before the decision. A market
  absent from that issue has a blank OI cell. [CFTC historical files](https://www.cftc.gov/MarketReports/CommitmentsofTraders/HistoricalCompressed/index.htm),
  [CFTC file format](https://www.cftc.gov/MarketReports/CommitmentsofTraders/HistoricalViewable/deanexplanatory.html).
- The regular estimate is the third federal business day after the as-of Tuesday at 15:30 New York.
  A Monday as-of date retains the normal processing clock. The federal calendar captures the usual
  Wednesday-through-Friday holiday delays. Documented dates override it, including Christmas 2008,
  2014 and 2020, Independence Day 2014 and 2015, Juneteenth 2021, and the 2018–19 shutdown catch-up.
  For October 2013 the first catch-up issue uses the announced October 25 release. Unresolved later
  catch-up issues use the announced November 8 resumption date, so the October decision uses older
  data if another issue was already public. The compressed file can contain later corrections to
  historical OI, so the result is an availability reconstruction from an archive snapshot.
  [CFTC release schedule](https://www.cftc.gov/MarketReports/CommitmentsofTraders/ReleaseSchedule/index.htm),
  [special announcements](https://www.cftc.gov/MarketReports/CommitmentsofTraders/HistoricalSpecialAnnouncements/index.htm),
  [October 2013 notice](https://www.cftc.gov/PressRoom/PressReleases/6745-13),
  [2018–19 catch-up schedule](https://www.cftc.gov/PressRoom/PressReleases/7864-19).
- The early archive contains non-Tuesday as-of dates and records that were published together.
  Through October 1990 the rule keeps month-end reports with the next month's 11th rolled forward
  to a federal business day. Through September 1992 it uses a six-federal-business-day lag. From
  October 1992 until weekly release began in October 2000, two observations share alternating
  release Fridays anchored on October 16, 1992. Ties go to the newer as-of date. The historical days
  are estimates under the cited schedules and use the standard 15:30 timestamp for eligibility.
  [CFTC reporting history](https://www.cftc.gov/MarketReports/CommitmentsofTraders/AbouttheCOTReports/cot_about.html),
  [CFTC FY 2001 annual report, p. 62](https://www.cftc.gov/sites/default/files/files/anr/anr2001.pdf#page=66),
  [Briese's contemporaneous release log, Appendix B](https://studylib.net/doc/27879568/the-commitments-of-traders-bible---how-to-profit-from-ins-#:~:text=October%2016%2C%201992).

### Market codes and predecessors

All 24 primary codes below matched their CFTC market and venue names in the local archive.
Abbreviations and historical titles were checked by code. The `code` column keeps the actual
report code, including the older grain code on a joined observation. [CFTC historical files](https://www.cftc.gov/MarketReports/CommitmentsofTraders/HistoricalCompressed/index.htm),
[CFTC market-name changes](https://www.cftc.gov/MarketReports/CommitmentsofTraders/HistoricalSpecialAnnouncements/index.htm).

| Root | Code | Verified market |
|---|---|---|
| CL | `067651` | NYMEX Light Sweet Crude Oil / WTI Physical |
| HO | `022651` | NYMEX No. 2 New York Harbor Heating Oil / NY Harbor ULSD |
| RB | `111659` | NYMEX Gasoline Blendstock (RBOB) |
| NG | `023651` | NYMEX Natural Gas |
| GC | `088691` | COMEX Gold |
| SI | `084691` | COMEX Silver |
| HG | `085692` | COMEX Copper Grade 1 |
| PL | `076651` | NYMEX Platinum |
| PA | `075651` | NYMEX Palladium |
| ZC | `002602` | CBOT Corn |
| ZS | `005602` | CBOT Soybeans |
| ZW | `001602` | CBOT Chicago Wheat / Soft Red Winter Wheat |
| KE | `001612` | Kansas City Wheat / CBOT Hard Red Winter Wheat |
| ZL | `007601` | CBOT Soybean Oil |
| ZM | `026603` | CBOT Soybean Meal |
| ZO | `004603` | CBOT Oats |
| LE | `057642` | CME Live Cattle |
| HE | `054642` | CME Lean Hogs |
| GF | `061641` | CME Feeder Cattle |
| ZT | `042601` | CBOT 2-Year U.S. Treasury Note |
| ZF | `044601` | CBOT 5-Year U.S. Treasury Note |
| ZN | `043602` | CBOT 10-Year U.S. Treasury Note |
| ZB | `020601` | CBOT U.S. Treasury Bond |
| UB | `020604` | CBOT Ultra U.S. Treasury Bond (initially labelled Long-Term) |

| Root | Joined code | Evidence at the change |
|---|---|---|
| ZC | `002601` → `002602` | Same CFTC Corn and Chicago Board of Trade labels |
| ZS | `005601` → `005602` | Same CFTC Soybeans and Chicago Board of Trade labels |
| ZW | `001601` → `001602` | Same CFTC Wheat and Chicago Board of Trade labels |
| KE | `001611` → `001612` | Same CFTC Wheat and Kansas City Board of Trade labels |
| ZO | `004601` → `004603` | Same CFTC Oats and Chicago Board of Trade labels |

All five older codes last report on 1997-12-30. Their replacements first report on 1998-01-06.
The 1998 switch converts thousands of bushels to 5,000-bushel contracts. The builder divides the
old OI for those codes by five and checks for an exact integer result over the input window.
Soybean oil and meal keep their original reports in contracts. The CFTC's separate 2000 delivery
specification changes for corn and soybeans are already within the successor codes. The 2013 KE
exchange transfer and HO grade change are each within an existing CFTC code.
[CFTC grain reporting note](https://www.cftc.gov/MarketReports/CommitmentsofTraders/HistoricalCompressed/index.htm),
[CFTC contract-size table](https://www.cftc.gov/sites/default/files/anr/anrfuturesexchange98.htm),
[Briese's unit reconciliation](https://studylib.net/doc/27879568/the-commitments-of-traders-bible---how-to-profit-from-ins-#:~:text=Historically%2C%20COT%20reports%20listed%20open%20interest),
[CFTC corn and soybean order](https://www.cftc.gov/sites/default/files/opa/press98/opa4143-98.htm),
[CME wheat transfer](https://www.cmegroup.com/tools-information/lookups/advisories/clearing/Chadv13-572.html),
[CME HO quality specification](https://www.cmegroup.com/tools-information/lookups/advisories/market-regulation/SER-6625.html).

| Root | Predecessor candidates declined | Evidence |
|---|---|---|
| RB | `111652`, `111651`, `111655` and RBOB financial or swap codes `11165J`, `11165K`, `11165L` | New York Harbor unleaded (`111652`) overlaps RBOB in 2006. The CFTC describes RBOB as a separate contract with a changed deliverable. The other candidates have different locations, grades or settlement. [CFTC NYMEX report](https://www.cftc.gov/sites/default/files/files/dea/cotarchives/2006/futures/deanymesf062006.htm), [CFTC market review](https://www.cftc.gov/sites/default/files/idc/groups/public/%40iodcms/documents/file/rernymercex051908.pdf#page=28). |
| HE | `054641` and `054631` | Live Hogs at CME was physically delivered and overlaps cash-settled Lean Hogs in 1996. `054631` was at MidAmerica. [CME contract history](https://www.cmegroup.com/openmarkets/commodities/2020/export-demand-has-fast-tracked-the-evolution-of-pork-markets.html). |
| HG | `085691` | Grade 2 copper overlapped Grade 1 in 1989. The CFTC approved a change of the underlying grade. [CFTC testimony](https://www.cftc.gov/PressRoom/SpeechesTestimony/metalmarkets032510_berkovitz). |
| NG | `023611` and `023391` | The archive identifies Kansas City Board of Trade Natural Gas and ICE Henry Hub. The NYMEX contract starts in the requested period. [CFTC historical files](https://www.cftc.gov/MarketReports/CommitmentsofTraders/HistoricalCompressed/index.htm). |
| ZC, ZS | `002631`, `005631`, `005603` | MidAmerica corn and soybeans and the CBOT mini soybean contract have a different venue or size. [CFTC contract-size table](https://www.cftc.gov/sites/default/files/anr/anrfuturesexchange98.htm), [CME grains overview](https://www.cmegroup.com/education/courses/introduction-to-agriculture/grains-oilseeds/grain-and-oilseed-overview). |
| ZW, KE | `001621`, `001626`, `001631`, or the other wheat series | Minneapolis wheat and MidAmerica wheat use other markets. Kansas City HRW and Chicago SRW are different deliverables. [CME wheat specifications](https://www.cmegroup.com/education/brochures-and-handbooks/wheat-futures-and-options). |
| ZT, ZF | `042661`, `044661`, `044662` | The archive labels these New York Cotton Exchange notes, a separate venue. [CFTC historical files](https://www.cftc.gov/MarketReports/CommitmentsofTraders/HistoricalCompressed/index.htm). |
| UB | `020601` | Conventional and Ultra Treasury Bonds have separate CFTC codes and overlapping reports. [CFTC market-name changes](https://www.cftc.gov/MarketReports/CommitmentsofTraders/HistoricalSpecialAnnouncements/index.htm). |

### CME open interest and marks

- `cme/daily_oi.parquet` uses `data/norm/v1/statistics` via the store. Explicit reference dates
  take precedence. When a record has no reference date, the builder uses the most recent dated
  settlement already received for that instrument and symbol, following the store's legacy
  convention. It sums the latest OI from each outright expiry and retains the contributing expiry
  count. The UTC `available_at` is the last contributing publication, usually the next business
  morning. Join populated rows with `available_at < decision_time`. When the daily total needs a
  publication at or after the cutoff, the cell stays blank. The date spine includes observed ZN
  sessions and additional weekday CME statistics dates. [Store](../../src/ustalpha/data/store.py),
  [reference conventions](../../src/ustalpha/data/reference.py).
- `cme/month_end_marks.parquet` uses normalized commodity 1-minute bars and the store's prior-session
  volume front. It records the front symbol and the UTC start of the 14:59 New York bar when
  present. The fallback is the latest bar in 14:00–14:59 for that session and that same contract.
  An empty hour remains blank. [Daily mark rule](../signals/PROCESS.md#2b-shared-conventions-for-daily-mark-studies-from-the-tsm-1-hlw-1-and-ann-1-reviews).

## VVR-1

`equity/daily.parquet` uses `data/norm/v1/ohlcv-1m` and the store's volume-selected fronts. The equity
session runs from 18:00 New York on the preceding evening to 17:00 on the session date, with an
exclusive right edge. The date grid uses Monday–Friday sessions with outright bars in at least one
equity root. A listed root contributes a row on every date in the grid, including blank rows before
its listing. RTY is held and included. MES has volume from 2019-05-06 and RTY from 2017-07-10.
[CME Micro E-mini listing and size](https://www.cmegroup.com/articles/faqs/frequently-asked-questions-micro-e-mini-equity-index-futures.html).

The 15:59 close uses the store front. The prior close is the mark of the same symbol on the previous
equity session, including when that symbol becomes the new front. Both marks allow a 15:00–15:59
fallback. The extract exposes UTC bar starts and a flag for misses and fallback use. `volume_contracts`
sums the whole session across outright symbols. The outright-symbol filter excludes spread symbols.
Before the MDP 3 change on 2015-11-20, the vendor's outright bars may already include spread-leg
prints. The multipliers from the brief are ES 50, MES 5, NQ 20, YM 5 and RTY 50 USD per index point.
`available_at` is conservatively set to 17:00 New York because the row carries full-session volume.
[Data layout](../../docs/DATA_LAYOUT.md), [MDP era flag](../../src/ustalpha/data/sessions.py).

Holiday shortening is flagged when a holiday candidate has its last observed outright bar across
the equity roots before 16:00. Candidates cover federal holidays, Good Friday, the Friday after
Thanksgiving, adjacent Independence Day and year-end dates, and the 2018 national day of mourning.
This reconciles holiday dates with trading in the local files. An incomplete feed on a candidate
date can resemble a shortened session. [CME holiday schedules](https://www.cmegroup.com/trading-hours),
[CME 2018 mourning schedule](https://www.cmegroup.com/content/dam/cmegroup/notices/ser/2018/12/SER-8289.pdf#page=1).

## Coverage by root and year

Rows and counts in the following tables apply to **each** listed root. Roots share a line when
their coverage matches. First and last refer to populated decision or session dates. Missing
shares use all rows on that table's grid, including dates before a market's first local observation.

### CFTC monthly open interest

9,504 rows and 8,941 populated rows.

| Year | Roots | Rows | Populated | First | Last | Missing OI |
|---|---|---|---|---|---|---|
| 1990 | CL, GC, GF, HG, HO, KE, LE, PA, PL, SI, ZB, ZC, ZF, ZL, ZM, ZN, ZO, ZS, ZW | 12 | 12 | 1990-01-31 | 1990-12-31 | 0.00% |
| 1990 | HE, RB, UB | 12 | 0 | — | — | 100.00% |
| 1990 | NG | 12 | 8 | 1990-05-31 | 1990-12-31 | 33.33% |
| 1990 | ZT | 12 | 6 | 1990-07-31 | 1990-12-31 | 50.00% |
| 1991 | CL, GC, GF, HG, HO, KE, LE, NG, PA, PL, SI, ZB, ZC, ZF, ZL, ZM, ZN, ZO, ZS, ZT, ZW | 12 | 12 | 1991-01-31 | 1991-12-31 | 0.00% |
| 1991 | HE, RB, UB | 12 | 0 | — | — | 100.00% |
| 1992 | CL, GC, GF, HG, HO, KE, LE, NG, PA, PL, SI, ZB, ZC, ZF, ZL, ZM, ZN, ZO, ZS, ZT, ZW | 12 | 12 | 1992-01-31 | 1992-12-31 | 0.00% |
| 1992 | HE, RB, UB | 12 | 0 | — | — | 100.00% |
| 1993 | CL, GC, GF, HG, HO, KE, LE, NG, PA, PL, SI, ZB, ZC, ZF, ZL, ZM, ZN, ZO, ZS, ZT, ZW | 12 | 12 | 1993-01-29 | 1993-12-31 | 0.00% |
| 1993 | HE, RB, UB | 12 | 0 | — | — | 100.00% |
| 1994 | CL, GC, GF, HG, HO, KE, LE, NG, PA, PL, SI, ZB, ZC, ZF, ZL, ZM, ZN, ZO, ZS, ZT, ZW | 12 | 12 | 1994-01-31 | 1994-12-30 | 0.00% |
| 1994 | HE, RB, UB | 12 | 0 | — | — | 100.00% |
| 1995 | CL, GC, GF, HG, HO, KE, LE, NG, PA, PL, SI, ZB, ZC, ZF, ZL, ZM, ZN, ZO, ZS, ZT, ZW | 12 | 12 | 1995-01-31 | 1995-12-29 | 0.00% |
| 1995 | HE, RB, UB | 12 | 0 | — | — | 100.00% |
| 1996 | CL, GC, GF, HG, HO, KE, LE, NG, PA, PL, SI, ZB, ZC, ZF, ZL, ZM, ZN, ZO, ZS, ZT, ZW | 12 | 12 | 1996-01-31 | 1996-12-31 | 0.00% |
| 1996 | HE | 12 | 8 | 1996-05-31 | 1996-12-31 | 33.33% |
| 1996 | RB, UB | 12 | 0 | — | — | 100.00% |
| 1997 | CL, GC, HG, HO, NG, PA, PL, SI | 12 | 11 | 1997-01-31 | 1997-11-28 | 8.33% |
| 1997 | GF, HE, KE, LE, ZB, ZC, ZF, ZL, ZM, ZN, ZO, ZS, ZT, ZW | 12 | 12 | 1997-01-31 | 1997-12-31 | 0.00% |
| 1997 | RB, UB | 12 | 0 | — | — | 100.00% |
| 1998 | CL, GC, GF, HE, HG, HO, KE, LE, NG, PA, PL, SI, ZB, ZC, ZF, ZL, ZM, ZN, ZO, ZS, ZT, ZW | 12 | 12 | 1998-01-30 | 1998-12-31 | 0.00% |
| 1998 | RB, UB | 12 | 0 | — | — | 100.00% |
| 1999 | CL, GC, GF, HE, HG, HO, KE, LE, NG, PA, PL, SI, ZB, ZC, ZF, ZL, ZM, ZN, ZO, ZS, ZT, ZW | 12 | 12 | 1999-01-29 | 1999-12-31 | 0.00% |
| 1999 | RB, UB | 12 | 0 | — | — | 100.00% |
| 2000 | CL, GC, GF, HE, HG, HO, KE, LE, NG, PL, SI, ZB, ZC, ZF, ZL, ZM, ZN, ZO, ZS, ZT, ZW | 12 | 12 | 2000-01-31 | 2000-12-29 | 0.00% |
| 2000 | PA | 12 | 10 | 2000-01-31 | 2000-12-29 | 16.67% |
| 2000 | RB, UB | 12 | 0 | — | — | 100.00% |
| 2001 | CL, GC, GF, HE, HG, HO, KE, LE, NG, PL, SI, ZB, ZC, ZF, ZL, ZM, ZN, ZO, ZS, ZT, ZW | 12 | 12 | 2001-01-31 | 2001-12-31 | 0.00% |
| 2001 | PA | 12 | 2 | 2001-01-31 | 2001-07-31 | 83.33% |
| 2001 | RB, UB | 12 | 0 | — | — | 100.00% |
| 2002 | CL, GC, GF, HE, HG, HO, KE, LE, NG, PL, SI, ZB, ZC, ZF, ZL, ZM, ZN, ZO, ZS, ZT, ZW | 12 | 12 | 2002-01-31 | 2002-12-31 | 0.00% |
| 2002 | PA | 12 | 8 | 2002-04-30 | 2002-12-31 | 33.33% |
| 2002 | RB, UB | 12 | 0 | — | — | 100.00% |
| 2003 | CL, GC, HG, HO, NG, PA, PL, SI | 12 | 11 | 2003-01-31 | 2003-12-31 | 8.33% |
| 2003 | GF, HE, KE, LE, ZB, ZC, ZF, ZL, ZM, ZN, ZO, ZS, ZT, ZW | 12 | 12 | 2003-01-31 | 2003-12-31 | 0.00% |
| 2003 | RB, UB | 12 | 0 | — | — | 100.00% |
| 2004 | CL, GC, GF, HE, HG, HO, KE, LE, NG, PA, PL, SI, ZB, ZC, ZF, ZL, ZM, ZN, ZO, ZS, ZT, ZW | 12 | 12 | 2004-01-30 | 2004-12-31 | 0.00% |
| 2004 | RB, UB | 12 | 0 | — | — | 100.00% |
| 2005 | CL, GC, GF, HE, HG, HO, KE, LE, NG, PA, PL, SI, ZB, ZC, ZF, ZL, ZM, ZN, ZO, ZS, ZT, ZW | 12 | 12 | 2005-01-31 | 2005-12-30 | 0.00% |
| 2005 | RB, UB | 12 | 0 | — | — | 100.00% |
| 2006 | CL, GC, GF, HE, HG, HO, KE, LE, NG, PA, PL, SI, ZB, ZC, ZF, ZL, ZM, ZN, ZO, ZS, ZT, ZW | 12 | 12 | 2006-01-31 | 2006-12-29 | 0.00% |
| 2006 | RB | 12 | 11 | 2006-02-28 | 2006-12-29 | 8.33% |
| 2006 | UB | 12 | 0 | — | — | 100.00% |
| 2007 | CL, GC, GF, HE, HG, HO, KE, LE, NG, PA, PL, RB, SI, ZB, ZC, ZF, ZL, ZM, ZN, ZO, ZS, ZT, ZW | 12 | 12 | 2007-01-31 | 2007-12-31 | 0.00% |
| 2007 | UB | 12 | 0 | — | — | 100.00% |
| 2008 | CL, GC, GF, HE, HG, HO, KE, LE, NG, PA, PL, RB, SI, ZB, ZC, ZF, ZL, ZM, ZN, ZO, ZS, ZT, ZW | 12 | 12 | 2008-01-31 | 2008-12-31 | 0.00% |
| 2008 | UB | 12 | 0 | — | — | 100.00% |
| 2009 | CL, GC, GF, HE, HG, HO, KE, LE, NG, PA, PL, RB, SI, ZB, ZC, ZF, ZL, ZM, ZN, ZO, ZS, ZT, ZW | 12 | 12 | 2009-01-30 | 2009-12-31 | 0.00% |
| 2009 | UB | 12 | 0 | — | — | 100.00% |
| 2010 | CL, GC, GF, HE, HG, HO, KE, LE, NG, PA, PL, RB, SI, ZB, ZC, ZF, ZL, ZM, ZN, ZO, ZS, ZT, ZW | 12 | 12 | 2010-01-29 | 2010-12-31 | 0.00% |
| 2010 | UB | 12 | 10 | 2010-03-31 | 2010-12-31 | 16.67% |
| 2011 | CL, GC, GF, HE, HG, HO, KE, LE, NG, PA, PL, RB, SI, UB, ZB, ZC, ZF, ZL, ZM, ZN, ZO, ZS, ZT, ZW | 12 | 12 | 2011-01-31 | 2011-12-30 | 0.00% |
| 2012 | CL, GC, GF, HE, HG, HO, KE, LE, NG, PA, PL, RB, SI, UB, ZB, ZC, ZF, ZL, ZM, ZN, ZO, ZS, ZT, ZW | 12 | 12 | 2012-01-31 | 2012-12-31 | 0.00% |
| 2013 | CL, GC, GF, HE, HG, HO, KE, LE, NG, PA, PL, RB, SI, UB, ZB, ZC, ZF, ZL, ZM, ZN, ZO, ZS, ZT, ZW | 12 | 12 | 2013-01-31 | 2013-12-31 | 0.00% |
| 2014 | CL, GC, GF, HE, HG, HO, KE, LE, NG, PA, PL, RB, SI, UB, ZB, ZC, ZF, ZL, ZM, ZN, ZO, ZS, ZT, ZW | 12 | 12 | 2014-01-31 | 2014-12-31 | 0.00% |
| 2015 | CL, GC, GF, HE, HG, HO, KE, LE, NG, PA, PL, RB, SI, UB, ZB, ZC, ZF, ZL, ZM, ZN, ZO, ZS, ZT, ZW | 12 | 12 | 2015-01-30 | 2015-12-31 | 0.00% |
| 2016 | CL, GC, GF, HE, HG, HO, KE, LE, NG, PA, PL, RB, SI, UB, ZB, ZC, ZF, ZL, ZM, ZN, ZO, ZS, ZT, ZW | 12 | 12 | 2016-01-29 | 2016-12-30 | 0.00% |
| 2017 | CL, GC, GF, HE, HG, HO, KE, LE, NG, PA, PL, RB, SI, UB, ZB, ZC, ZF, ZL, ZM, ZN, ZO, ZS, ZT, ZW | 12 | 12 | 2017-01-31 | 2017-12-29 | 0.00% |
| 2018 | CL, GC, GF, HE, HG, HO, KE, LE, NG, PA, PL, RB, SI, UB, ZB, ZC, ZF, ZL, ZM, ZN, ZO, ZS, ZT, ZW | 12 | 12 | 2018-01-31 | 2018-12-31 | 0.00% |
| 2019 | CL, GC, GF, HE, HG, HO, KE, LE, NG, PA, PL, RB, SI, UB, ZB, ZC, ZF, ZL, ZM, ZN, ZO, ZS, ZT, ZW | 12 | 12 | 2019-01-31 | 2019-12-31 | 0.00% |
| 2020 | CL, GC, GF, HE, HG, HO, KE, LE, NG, PA, PL, RB, SI, UB, ZB, ZC, ZF, ZL, ZM, ZN, ZS, ZT, ZW | 12 | 12 | 2020-01-31 | 2020-12-31 | 0.00% |
| 2020 | ZO | 12 | 10 | 2020-01-31 | 2020-12-31 | 16.67% |
| 2021 | CL, GC, GF, HE, HG, HO, KE, LE, NG, PA, PL, RB, SI, UB, ZB, ZC, ZF, ZL, ZM, ZN, ZO, ZS, ZT, ZW | 12 | 12 | 2021-01-29 | 2021-12-31 | 0.00% |
| 2022 | CL, GC, GF, HE, HG, HO, KE, LE, NG, PA, PL, RB, SI, UB, ZB, ZC, ZF, ZL, ZM, ZN, ZS, ZT, ZW | 12 | 12 | 2022-01-31 | 2022-12-30 | 0.00% |
| 2022 | ZO | 12 | 4 | 2022-09-30 | 2022-12-30 | 66.67% |

### CME daily open interest

77,904 rows and 75,283 populated rows.

| Year | Roots | Rows | Populated | First | Last | Missing OI |
|---|---|---|---|---|---|---|
| 2010 | CL, GC, GF, HE, HG, HO, LE, NG, PA, PL, RB, SI, UB, ZB, ZC, ZF, ZL, ZM, ZN, ZO, ZS, ZT, ZW | 150 | 146 | 2010-06-07 | 2010-12-31 | 2.67% |
| 2010 | KE | 150 | 0 | — | — | 100.00% |
| 2011 | CL, GC, GF, HE, HG, HO, LE, NG, PA, PL, RB, SI, UB, ZB, ZC, ZF, ZL, ZM, ZN, ZO, ZS, ZT, ZW | 259 | 252 | 2011-01-03 | 2011-12-30 | 2.70% |
| 2011 | KE | 259 | 0 | — | — | 100.00% |
| 2012 | CL, HG, HO, NG, PA, PL, RB, SI, UB, ZB, ZC, ZF, ZL, ZM, ZN, ZO, ZS, ZT, ZW | 258 | 253 | 2012-01-03 | 2012-12-31 | 1.94% |
| 2012 | GC | 258 | 252 | 2012-01-03 | 2012-12-31 | 2.33% |
| 2012 | GF, HE, LE | 258 | 248 | 2012-01-03 | 2012-12-31 | 3.88% |
| 2012 | KE | 258 | 0 | — | — | 100.00% |
| 2013 | CL, GC, HG, HO, NG, PA, PL, RB, SI | 253 | 251 | 2013-01-02 | 2013-12-31 | 0.79% |
| 2013 | GF, HE, LE, UB, ZB, ZC, ZF, ZL, ZM, ZN, ZO, ZS, ZT, ZW | 253 | 252 | 2013-01-02 | 2013-12-31 | 0.40% |
| 2013 | KE | 253 | 12 | 2013-12-13 | 2013-12-31 | 95.26% |
| 2014 | CL, HO, NG, PA, PL, RB | 257 | 248 | 2014-01-02 | 2014-12-31 | 3.50% |
| 2014 | GC, HG, LE, SI | 257 | 247 | 2014-01-02 | 2014-12-31 | 3.89% |
| 2014 | GF, HE | 257 | 246 | 2014-01-02 | 2014-12-31 | 4.28% |
| 2014 | KE, ZC, ZL, ZM, ZO, ZS, ZW | 257 | 250 | 2014-01-02 | 2014-12-31 | 2.72% |
| 2014 | UB, ZB, ZF, ZN, ZT | 257 | 251 | 2014-01-02 | 2014-12-31 | 2.33% |
| 2015 | CL, GC, GF, HE, HG, HO, KE, LE, NG, PA, PL, RB, SI, UB, ZB, ZC, ZF, ZL, ZM, ZN, ZO, ZS, ZT, ZW | 259 | 253 | 2015-01-02 | 2015-12-31 | 2.32% |
| 2016 | CL, GC, GF, HE, HG, HO, KE, LE, NG, PA, PL, RB, SI, UB, ZB, ZC, ZF, ZL, ZM, ZN, ZO, ZS, ZT, ZW | 258 | 252 | 2016-01-04 | 2016-12-30 | 2.33% |
| 2017 | CL, GC, GF, HE, HG, HO, KE, LE, NG, PA, PL, RB, SI, UB, ZB, ZC, ZF, ZL, ZM, ZN, ZO, ZS, ZT, ZW | 258 | 253 | 2017-01-03 | 2017-12-29 | 1.94% |
| 2018 | CL, GC, GF, HE, HG, HO, KE, LE, NG, PA, PL, RB, SI, UB, ZB, ZC, ZF, ZL, ZM, ZN, ZO, ZS, ZT, ZW | 259 | 257 | 2018-01-02 | 2018-12-31 | 0.77% |
| 2019 | CL, GC, GF, HE, HG, HO, KE, LE, NG, PA, PL, RB, SI, UB, ZB, ZC, ZF, ZL, ZM, ZN, ZO, ZS, ZT, ZW | 258 | 252 | 2019-01-02 | 2019-12-31 | 2.33% |
| 2020 | CL, GC, HG, HO, KE, NG, PA, PL, RB, SI, UB, ZB, ZC, ZF, ZL, ZM, ZN, ZO, ZS, ZT, ZW | 259 | 252 | 2020-01-02 | 2020-12-31 | 2.70% |
| 2020 | GF, HE, LE | 259 | 253 | 2020-01-02 | 2020-12-31 | 2.32% |
| 2021 | CL, GC, HE, HG, HO, KE, LE, NG, PA, PL, RB, SI, UB, ZB, ZC, ZF, ZL, ZM, ZN, ZO, ZS, ZT, ZW | 259 | 253 | 2021-01-04 | 2021-12-31 | 2.32% |
| 2021 | GF | 259 | 252 | 2021-01-04 | 2021-12-31 | 2.70% |
| 2022 | CL, GC, GF, HE, HG, HO, KE, LE, NG, PA, PL, RB, SI, UB, ZB, ZC, ZF, ZL, ZM, ZN, ZO, ZS, ZT, ZW | 259 | 251 | 2022-01-03 | 2022-12-29 | 3.09% |

### CME commodity marks

2,869 rows and 2,705 populated rows.

| Year | Roots | Rows | Populated | First | Last | Missing mark |
|---|---|---|---|---|---|---|
| 2010 | CL, GC, HG, HO, NG, PA, PL, RB, SI | 7 | 7 | 2010-06-30 | 2010-12-31 | 0.00% |
| 2010 | GF, HE, LE, ZC, ZL, ZM, ZO, ZS, ZW | 7 | 6 | 2010-06-30 | 2010-11-30 | 14.29% |
| 2010 | KE | 7 | 0 | — | — | 100.00% |
| 2011 | CL, GC, GF, HE, HG, HO, LE, NG, PA, PL, RB, SI, ZC, ZL, ZM, ZO, ZS, ZW | 12 | 12 | 2011-01-31 | 2011-12-30 | 0.00% |
| 2011 | KE | 12 | 0 | — | — | 100.00% |
| 2012 | CL, GC, GF, HE, HG, HO, LE, NG, PA, PL, RB, SI, ZC, ZL, ZM, ZO, ZS, ZW | 12 | 12 | 2012-01-31 | 2012-12-31 | 0.00% |
| 2012 | KE | 12 | 0 | — | — | 100.00% |
| 2013 | CL, GC, GF, HE, HG, HO, LE, NG, PA, PL, RB, SI, ZC, ZL, ZM, ZO, ZS, ZW | 12 | 11 | 2013-01-31 | 2013-12-31 | 8.33% |
| 2013 | KE | 12 | 1 | 2013-12-31 | 2013-12-31 | 91.67% |
| 2014 | CL, HO, KE, NG, PA, PL, RB, ZC, ZL, ZM, ZO, ZS, ZW | 12 | 11 | 2014-01-31 | 2014-12-31 | 8.33% |
| 2014 | GC, GF, HE, HG, LE, SI | 12 | 10 | 2014-01-31 | 2014-10-31 | 16.67% |
| 2015 | CL, GC, GF, HE, HG, HO, KE, LE, NG, PA, PL, RB, SI, ZC, ZL, ZM, ZO, ZS, ZW | 12 | 12 | 2015-01-30 | 2015-12-31 | 0.00% |
| 2016 | CL, GC, GF, HE, HG, HO, KE, LE, NG, PA, PL, RB, SI, ZC, ZL, ZM, ZO, ZS, ZW | 12 | 12 | 2016-01-29 | 2016-12-30 | 0.00% |
| 2017 | CL, GC, GF, HE, HG, HO, KE, LE, NG, PA, PL, RB, SI, ZC, ZL, ZM, ZO, ZS, ZW | 12 | 12 | 2017-01-31 | 2017-12-29 | 0.00% |
| 2018 | CL, GC, GF, HE, HG, HO, KE, LE, NG, PA, PL, RB, SI, ZC, ZL, ZM, ZO, ZS, ZW | 12 | 12 | 2018-01-31 | 2018-12-31 | 0.00% |
| 2019 | CL, GC, GF, HE, HG, HO, KE, LE, NG, PA, PL, RB, SI, ZC, ZL, ZM, ZO, ZS, ZW | 12 | 11 | 2019-01-31 | 2019-12-31 | 8.33% |
| 2020 | CL, GC, HG, HO, KE, NG, PA, PL, RB, SI, ZC, ZL, ZM, ZO, ZS, ZW | 12 | 10 | 2020-01-31 | 2020-12-31 | 16.67% |
| 2020 | GF, HE, LE | 12 | 12 | 2020-01-31 | 2020-12-31 | 0.00% |
| 2021 | CL, GC, GF, HE, HG, HO, KE, LE, NG, PA, PL, RB, SI, ZC, ZL, ZM, ZO, ZS, ZW | 12 | 11 | 2021-01-29 | 2021-12-31 | 8.33% |
| 2022 | CL, GC, GF, HE, HG, HO, KE, LE, NG, PA, PL, RB, SI, ZC, ZL, ZM, ZO, ZS, ZW | 12 | 12 | 2022-01-31 | 2022-12-30 | 0.00% |

### CME equity daily inputs

16,195 rows and 11,367 populated rows.

| Year | Roots | Rows | Populated | First | Last | Missing close | Missing previous close | Missing volume |
|---|---|---|---|---|---|---|---|---|
| 2010 | ES, NQ, YM | 149 | 141 | 2010-06-08 | 2010-12-31 | 3.36% | 3.36% | 0.00% |
| 2010 | MES, RTY | 149 | 0 | — | — | 100.00% | 100.00% | 100.00% |
| 2011 | ES, NQ, YM | 258 | 245 | 2011-01-03 | 2011-12-30 | 2.71% | 2.71% | 0.00% |
| 2011 | MES, RTY | 258 | 0 | — | — | 100.00% | 100.00% | 100.00% |
| 2012 | ES, NQ, YM | 258 | 238 | 2012-01-03 | 2012-12-31 | 4.26% | 4.26% | 0.00% |
| 2012 | MES, RTY | 258 | 0 | — | — | 100.00% | 100.00% | 100.00% |
| 2013 | ES, NQ, YM | 252 | 246 | 2013-01-02 | 2013-12-31 | 1.19% | 1.19% | 0.00% |
| 2013 | MES, RTY | 252 | 0 | — | — | 100.00% | 100.00% | 100.00% |
| 2014 | ES, NQ | 256 | 236 | 2014-01-02 | 2014-12-30 | 5.08% | 5.86% | 2.34% |
| 2014 | MES, RTY | 256 | 0 | — | — | 100.00% | 100.00% | 100.00% |
| 2014 | YM | 256 | 242 | 2014-01-02 | 2014-12-31 | 3.12% | 3.52% | 0.39% |
| 2015 | ES, NQ | 259 | 241 | 2015-01-05 | 2015-12-31 | 3.47% | 3.86% | 0.00% |
| 2015 | MES, RTY | 259 | 0 | — | — | 100.00% | 100.00% | 100.00% |
| 2015 | YM | 259 | 242 | 2015-01-02 | 2015-12-31 | 3.47% | 3.47% | 0.00% |
| 2016 | ES, NQ, YM | 258 | 245 | 2016-01-04 | 2016-12-30 | 2.71% | 2.71% | 0.00% |
| 2016 | MES, RTY | 258 | 0 | — | — | 100.00% | 100.00% | 100.00% |
| 2017 | ES, NQ, YM | 257 | 243 | 2017-01-03 | 2017-12-29 | 3.11% | 3.11% | 0.00% |
| 2017 | MES | 257 | 0 | — | — | 100.00% | 100.00% | 100.00% |
| 2017 | RTY | 257 | 118 | 2017-07-11 | 2017-12-29 | 53.31% | 53.31% | 51.75% |
| 2018 | ES, NQ, RTY, YM | 258 | 240 | 2018-01-02 | 2018-12-31 | 3.88% | 3.88% | 0.00% |
| 2018 | MES | 258 | 0 | — | — | 100.00% | 100.00% | 100.00% |
| 2019 | ES, NQ, RTY, YM | 258 | 242 | 2019-01-02 | 2019-12-31 | 3.49% | 3.49% | 0.00% |
| 2019 | MES | 258 | 158 | 2019-05-07 | 2019-12-31 | 36.82% | 36.82% | 33.72% |
| 2020 | ES, MES, NQ, RTY | 259 | 244 | 2020-01-02 | 2020-12-31 | 3.09% | 3.09% | 0.00% |
| 2020 | YM | 259 | 240 | 2020-01-02 | 2020-12-31 | 3.86% | 3.86% | 0.00% |
| 2021 | ES, MES, NQ, RTY, YM | 259 | 244 | 2021-01-04 | 2021-12-31 | 3.09% | 3.09% | 0.00% |
| 2022 | ES, MES, NQ, RTY, YM | 258 | 243 | 2022-01-03 | 2022-12-30 | 3.10% | 3.10% | 0.00% |

In the equity table, populated means both same-contract closes and session volume are present.
The equity grid has 3,239 dates and 96 flagged holiday-shortened dates.
The selected commodity marks include 1,435 fallback marks. The equity table has 0 current-mark fallbacks in this snapshot.

The commodity history reaches back far enough to supply a long CFTC input window, with
separate starts for RBOB, Lean Hogs and Ultra Bonds. CME supplies a shorter comparison window.
The December 30, 2022 daily CME OI totals extend into January by publication time, so the
last populated daily OI trade date is December 29. The equity inputs keep overnight trading
and retain the same-contract previous close across a front change. A session with no mark in
the allowed hour stays visibly blank for whichever endpoint is missing.
