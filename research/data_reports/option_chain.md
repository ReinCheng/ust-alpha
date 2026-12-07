# Treasury option settlement chain (ZN, ZF, ZB options), 2010-06 .. 2026-11

Rebuilt 2026-12-07 after the Antigravity point-in-time review
([review_agy/OPTION_CHAIN_REVIEW.md](review_agy/OPTION_CHAIN_REVIEW.md); fixes and tests in
[review_agy/OPTION_CHAIN_FIXES.md](review_agy/OPTION_CHAIN_FIXES.md)). The first build of the same
day was not fit for a P&L study (overnight theoretical marks could replace the afternoon actual
settlement; the 2016 ZB strike rename and 2017 Wednesday re-listings left duplicate option-days; the
expiry-day settlement of out-of-the-money options is not an exit price). This report replaces it.

Built by `uv run --locked python scripts/build_option_chain.py --report <file>` into
`features/v1/option_chain/root=<ZN|ZF|ZB>/year=*/part.parquet` (local, about 450 MB, not committed).
One row per (trade date, live option contract): definition fields, the settlement with provenance
(`settle_final`; `settle_theoretical` and `settle_rounded` where the flag is readable, from
2015-11-20), `unchanged_from_prev`, open interest and cleared volume, the underlying future and its
settlement, Black-76 IV and futures delta with `delta_source`, `intrinsic_px` on the futures
settlement, `contract_key` (option root, series, side, strike), and `available_at` (trade date + 41 h).
Timing, definition and settlement rules are those of the IV panel (`zn_option_iv.md`), imported, not
forked. Code by Codex; review fixes by Claude. **No option P&L, return or implied-versus-realized
comparison was computed.** The tables below are counts and open-interest and volume medians only.

Checks on the rebuilt files: no (trade date, `contract_key`) appears twice; `expiry_date` and
`trade_date` are dates (633,454 rows with zero calendar days to expiry, all with trade date equal to
expiry date); among settled rows with a futures settlement and 1-45 calendar days to expiry, 3,104
have no delta (1,358 theoretical marks, 1,746 prices outside the no-arbitrage bounds).

## What a study can use (Claude's reading of the tables below)

- **Standard monthly options (quarterly + serial, `OZN`, `OZF`, `OZB`), entry 5-45 days to expiry:
  usable from 2010-06 for all three roots.** The at-the-money pair fixed at entry has both settlements
  and the futures settlement on every expected session to expiry, with two exceptions:
  - **2014:** the archive has no option settlements on seven sessions (2014-03-11, 03-12, 06-12,
    06-13, 09-23, 09-24, 09-25; a handful of stray marks on some of them, differing by root), so 6 of
    8 serial ZN paths are incomplete.
  - **2020-02-27:** option settlements but no futures settlements; one ZN serial path is incomplete.
  A study carries the position across such a session (no re-hedge, booked at the next complete
  session) rather than dropping the expiry. The four 2014 holidays (05-26, 07-04, 09-01, 11-27) have
  no futures marks either and are not expected sessions.
- **Theoretical flags** (from 2015-11-20, when the flag can be read): about a quarter of settled rows
  in the last weeks of 2015 and about 9% in 2016 are theoretical, about 0.1% in 2017 and none after;
  the rounded-preliminary bit (Friday and pre-holiday preliminaries, 2015-11 to 2017-05) is reported
  apart and is not theoretical. On at-the-money paths, judged on the days before expiry, no ZN monthly
  path has a theoretical leg.
- **Expiry day:** value the exit at `intrinsic_px` on the futures settlement, never at the expiry-day
  option settlement (out-of-the-money options settled at the 1/64 cabinet before 2021 and at zero
  after).
- **Friday marks** are preliminary under the +41 h publication cutoff, and Friday open interest and
  volume are usually not yet published by then; the quantity medians below use Monday-Thursday
  entries and count Friday-entry legs apart.
- **Friday weeklies** (ZN1/2/4, ZF1/2/4, ZB1/2/4; ZN3/ZN5 and their ZF, ZB twins have no definitions in
  this archive) from 2011, **Wednesday weeklies** (WY, WF, WB) from 2017-06. ZN Friday weekly paths are
  71-100% complete, Wednesday 89-100%; at-the-money open interest at entry is small (medians of tens to
  a few hundred contracts), so weekly results carry more mark risk. Monday, Tuesday and Thursday
  weeklies are not in this chain.
- **Series codes repeat every ten years** (`OZBH6` is March 2016 and March 2026): `contract_key`
  identifies a contract among those live on a date, and the tables key expiries by series and listing
  cycle. Expiry dates the vendor moved (2011 `OZNU1`, the 2018-12-05 day of mourning, 2026 Good
  Friday) stay one expiry, dated by the last date seen.
- **Window:** observed settlement sessions run from 2010-06-07 to 2026-11-27; 2026-11-30 is in the
  files as a partial session (option marks, no futures marks) and is not an expected session.
- **Modal strike step** at entry (table at the end): the modal gap between listed strikes with a row,
  not the exchange's listing rule.
- Open interest at the money in standard months: thousands to tens of thousands of contracts, so a
  few hundred contracts are small; weeklies are thin.

---

Observed settlement-session window runs from 2010-06-07 through 2026-11-27.

## Annual listings and settlement provenance

### ZB

| Year   | Family         | Expiries (by expiry year)   | Globex option roots (expiries)         | Marks   | Final   | Prelim.   | Unknown publication   | Theoretical   | Missing   |
|:-------|:---------------|:----------------------------|:---------------------------------------|:--------|:--------|:----------|:----------------------|:--------------|:----------|
| 2011   | friday         | 25                          | ZB1 (11), ZB2 (11), ZB4 (3)            | 64484   | 1497    | 0         | 62987                 | 0             | 2018      |
| 2012   | friday         | 27                          | ZB1 (12), ZB2 (12), ZB4 (3)            | 66372   | 6276    | 0         | 60096                 | 0             | 2190      |
| 2013   | friday         | 26                          | ZB1 (12), ZB2 (12), ZB4 (2)            | 62912   | 2082    | 0         | 60830                 | 0             | 1056      |
| 2014   | friday         | 28                          | ZB1 (12), ZB2 (12), ZB4 (4)            | 65748   | 0       | 0         | 65748                 | 0             | 3420      |
| 2015   | friday         | 28                          | ZB1 (13), ZB2 (12), ZB4 (3)            | 68012   | 6504    | 1664      | 59844                 | 0             | 1798      |
| 2016   | friday         | 26                          | ZB1 (11), ZB2 (12), ZB4 (3)            | 119346  | 95118   | 24228     | 0                     | 0             | 2572      |
| 2017   | friday         | 26                          | ZB1 (12), ZB2 (12), ZB4 (2)            | 126269  | 100320  | 25949     | 0                     | 0             | 3407      |
| 2018   | friday         | 27                          | ZB1 (12), ZB2 (12), ZB4 (3)            | 131254  | 104416  | 26838     | 0                     | 0             | 3240      |
| 2019   | friday         | 26                          | ZB1 (12), ZB2 (12), ZB4 (2)            | 89432   | 71010   | 18422     | 0                     | 0             | 2314      |
| 2020   | friday         | 28                          | ZB1 (13), ZB2 (12), ZB4 (3)            | 93538   | 74312   | 19226     | 0                     | 8             | 3152      |
| 2021   | friday         | 25                          | ZB1 (11), ZB2 (12), ZB4 (2)            | 85808   | 68302   | 17506     | 0                     | 8             | 2036      |
| 2022   | friday         | 28                          | ZB1 (12), ZB2 (12), ZB4 (4)            | 97536   | 76902   | 20634     | 0                     | 2             | 2528      |
| 2023   | friday         | 26                          | ZB1 (12), ZB2 (12), ZB4 (2)            | 88202   | 69664   | 18538     | 0                     | 0             | 2420      |
| 2024   | friday         | 26                          | ZB1 (12), ZB2 (12), ZB4 (2)            | 86968   | 68400   | 18568     | 0                     | 0             | 2744      |
| 2025   | friday         | 28                          | ZB1 (12), ZB2 (12), ZB4 (4)            | 92180   | 72595   | 19585     | 0                     | 0             | 2882      |
| 2026   | friday         | 27                          | ZB1 (12), ZB2 (12), ZB4 (3)            | 82238   | 65275   | 16963     | 0                     | 1             | 2952      |
| 2010   | quarterly      | 2                           | OZB (2)                                | 57986   | 0       | 0         | 57986                 | 0             | 2186      |
| 2011   | quarterly      | 4                           | OZB (4)                                | 100058  | 6274    | 0         | 93784                 | 0             | 4674      |
| 2012   | quarterly      | 4                           | OZB (4)                                | 96930   | 13403   | 0         | 83527                 | 0             | 5800      |
| 2013   | quarterly      | 4                           | OZB (4)                                | 93398   | 9987    | 0         | 83411                 | 0             | 3350      |
| 2014   | quarterly      | 4                           | OZB (4)                                | 88453   | 10949   | 0         | 77504                 | 0             | 6367      |
| 2015   | quarterly      | 4                           | OZB (4)                                | 100336  | 31137   | 1202      | 67997                 | 1680          | 8596      |
| 2016   | quarterly      | 4                           | OZB (4)                                | 108207  | 88881   | 19326     | 0                     | 13964         | 7165      |
| 2017   | quarterly      | 4                           | OZB (4)                                | 76066   | 60470   | 15596     | 0                     | 2             | 36424     |
| 2018   | quarterly      | 4                           | OZB (4)                                | 66262   | 52592   | 13670     | 0                     | 12            | 42290     |
| 2019   | quarterly      | 4                           | OZB (4)                                | 83630   | 66430   | 17200     | 0                     | 126           | 30566     |
| 2020   | quarterly      | 4                           | OZB (4)                                | 95296   | 76320   | 18976     | 0                     | 8             | 34494     |
| 2021   | quarterly      | 4                           | OZB (4)                                | 89616   | 71096   | 18520     | 0                     | 42            | 32142     |
| 2022   | quarterly      | 4                           | OZB (4)                                | 103544  | 82088   | 21456     | 0                     | 8             | 17106     |
| 2023   | quarterly      | 4                           | OZB (4)                                | 110312  | 87240   | 23072     | 0                     | 2             | 6000      |
| 2024   | quarterly      | 4                           | OZB (4)                                | 111112  | 87730   | 23382     | 0                     | 0             | 5100      |
| 2025   | quarterly      | 4                           | OZB (4)                                | 106500  | 83987   | 22513     | 0                     | 0             | 2876      |
| 2026   | quarterly      | 4                           | OZB (4)                                | 94870   | 75759   | 19111     | 0                     | 0             | 2540      |
| 2010   | serial_monthly | 5                           | OZB (5)                                | 39970   | 0       | 0         | 39970                 | 0             | 912       |
| 2011   | serial_monthly | 8                           | OZB (8)                                | 69509   | 370     | 0         | 69139                 | 0             | 1875      |
| 2012   | serial_monthly | 8                           | OZB (8)                                | 67400   | 2630    | 0         | 64770                 | 0             | 2002      |
| 2013   | serial_monthly | 8                           | OZB (8)                                | 66296   | 1849    | 0         | 64447                 | 0             | 248       |
| 2014   | serial_monthly | 8                           | OZB (8)                                | 65124   | 122     | 0         | 65002                 | 0             | 2922      |
| 2015   | serial_monthly | 8                           | OZB (8)                                | 104722  | 23600   | 1508      | 79614                 | 3033          | 6352      |
| 2016   | serial_monthly | 8                           | OZB (8)                                | 123001  | 99583   | 23418     | 0                     | 10515         | 5993      |
| 2017   | serial_monthly | 8                           | OZB (8)                                | 109918  | 87452   | 22466     | 0                     | 4             | 15950     |
| 2018   | serial_monthly | 8                           | OZB (8)                                | 94000   | 74678   | 19322     | 0                     | 12            | 30958     |
| 2019   | serial_monthly | 8                           | OZB (8)                                | 102734  | 81556   | 21178     | 0                     | 6             | 27166     |
| 2020   | serial_monthly | 8                           | OZB (8)                                | 121744  | 96968   | 24776     | 0                     | 10            | 27034     |
| 2021   | serial_monthly | 8                           | OZB (8)                                | 107952  | 85498   | 22454     | 0                     | 58            | 23274     |
| 2022   | serial_monthly | 8                           | OZB (8)                                | 125910  | 99654   | 26256     | 0                     | 6             | 10010     |
| 2023   | serial_monthly | 8                           | OZB (8)                                | 128916  | 102022  | 26894     | 0                     | 24            | 3616      |
| 2024   | serial_monthly | 8                           | OZB (8)                                | 128550  | 101254  | 27296     | 0                     | 0             | 3720      |
| 2025   | serial_monthly | 8                           | OZB (8)                                | 122440  | 96583   | 25857     | 0                     | 0             | 3624      |
| 2026   | serial_monthly | 8                           | OZB (8)                                | 110520  | 88357   | 22163     | 0                     | 0             | 3664      |
| 2017   | wednesday      | 27                          | WB1 (6), WB2 (7), WB3 (7), WB4 (7)     | 66898   | 46510   | 20388     | 0                     | 242           | 1766      |
| 2018   | wednesday      | 48                          | WB1 (12), WB2 (12), WB3 (12), WB4 (12) | 114720  | 79440   | 35280     | 0                     | 0             | 2944      |
| 2019   | wednesday      | 49                          | WB1 (13), WB2 (12), WB3 (12), WB4 (12) | 80068   | 55246   | 24822     | 0                     | 0             | 1830      |
| 2020   | wednesday      | 47                          | WB1 (11), WB2 (12), WB3 (12), WB4 (12) | 79320   | 55440   | 23880     | 0                     | 164           | 2374      |
| 2021   | wednesday      | 48                          | WB1 (12), WB2 (12), WB3 (12), WB4 (12) | 79126   | 54786   | 24340     | 0                     | 0             | 2014      |
| 2022   | wednesday      | 48                          | WB1 (12), WB2 (12), WB3 (12), WB4 (12) | 79888   | 54780   | 25108     | 0                     | 0             | 2380      |
| 2023   | wednesday      | 48                          | WB1 (12), WB2 (12), WB3 (12), WB4 (12) | 79414   | 54586   | 24828     | 0                     | 0             | 2024      |
| 2024   | wednesday      | 49                          | WB1 (13), WB2 (12), WB3 (12), WB4 (12) | 78800   | 53614   | 25186     | 0                     | 0             | 2180      |
| 2025   | wednesday      | 47                          | WB1 (11), WB2 (12), WB3 (12), WB4 (12) | 76376   | 52211   | 24165     | 0                     | 0             | 2344      |
| 2026   | wednesday      | 46                          | WB1 (12), WB2 (12), WB3 (11), WB4 (11) | 71616   | 49765   | 21851     | 0                     | 0             | 2680      |

### ZF

| Year   | Family         | Expiries (by expiry year)   | Globex option roots (expiries)         | Marks   | Final   | Prelim.   | Unknown publication   | Theoretical   | Missing   |
|:-------|:---------------|:----------------------------|:---------------------------------------|:--------|:--------|:----------|:----------------------|:--------------|:----------|
| 2011   | friday         | 25                          | ZF1 (11), ZF2 (11), ZF4 (3)            | 34112   | 3520    | 0         | 30592                 | 0             | 1400      |
| 2012   | friday         | 27                          | ZF1 (12), ZF2 (12), ZF4 (3)            | 61672   | 22049   | 0         | 39623                 | 0             | 6210      |
| 2013   | friday         | 26                          | ZF1 (12), ZF2 (12), ZF4 (2)            | 63286   | 4572    | 0         | 58714                 | 0             | 1430      |
| 2014   | friday         | 28                          | ZF1 (12), ZF2 (12), ZF4 (4)            | 66624   | 0       | 0         | 66624                 | 0             | 3482      |
| 2015   | friday         | 28                          | ZF1 (13), ZF2 (12), ZF4 (3)            | 67550   | 6600    | 1656      | 59294                 | 0             | 1768      |
| 2016   | friday         | 26                          | ZF1 (11), ZF2 (12), ZF4 (3)            | 66126   | 52652   | 13474     | 0                     | 0             | 1622      |
| 2017   | friday         | 26                          | ZF1 (12), ZF2 (12), ZF4 (2)            | 63524   | 50518   | 13006     | 0                     | 0             | 1590      |
| 2018   | friday         | 27                          | ZF1 (12), ZF2 (12), ZF4 (3)            | 66054   | 52558   | 13496     | 0                     | 0             | 1636      |
| 2019   | friday         | 26                          | ZF1 (12), ZF2 (12), ZF4 (2)            | 52918   | 42032   | 10886     | 0                     | 0             | 1458      |
| 2020   | friday         | 28                          | ZF1 (13), ZF2 (12), ZF4 (3)            | 53372   | 42462   | 10910     | 0                     | 6             | 1942      |
| 2021   | friday         | 25                          | ZF1 (11), ZF2 (12), ZF4 (2)            | 50678   | 40334   | 10344     | 0                     | 0             | 1412      |
| 2022   | friday         | 28                          | ZF1 (12), ZF2 (12), ZF4 (4)            | 59304   | 46720   | 12584     | 0                     | 4             | 1642      |
| 2023   | friday         | 26                          | ZF1 (12), ZF2 (12), ZF4 (2)            | 54068   | 42680   | 11388     | 0                     | 0             | 1490      |
| 2024   | friday         | 26                          | ZF1 (12), ZF2 (12), ZF4 (2)            | 52580   | 41437   | 11143     | 0                     | 0             | 1662      |
| 2025   | friday         | 28                          | ZF1 (12), ZF2 (12), ZF4 (4)            | 56060   | 44147   | 11913     | 0                     | 0             | 1750      |
| 2026   | friday         | 27                          | ZF1 (12), ZF2 (12), ZF4 (3)            | 49524   | 39318   | 10206     | 0                     | 0             | 1772      |
| 2010   | quarterly      | 2                           | OZF (2)                                | 50969   | 0       | 0         | 50969                 | 0             | 3285      |
| 2011   | quarterly      | 4                           | OZF (4)                                | 93333   | 39256   | 0         | 54077                 | 0             | 14349     |
| 2012   | quarterly      | 4                           | OZF (4)                                | 156017  | 91716   | 0         | 64301                 | 0             | 28217     |
| 2013   | quarterly      | 4                           | OZF (4)                                | 151700  | 78758   | 0         | 72942                 | 0             | 23270     |
| 2014   | quarterly      | 4                           | OZF (4)                                | 143026  | 77517   | 0         | 65509                 | 0             | 27860     |
| 2015   | quarterly      | 4                           | OZF (4)                                | 140834  | 84448   | 926       | 55460                 | 6774          | 23990     |
| 2016   | quarterly      | 4                           | OZF (4)                                | 91185   | 77197   | 13988     | 0                     | 23185         | 8653      |
| 2017   | quarterly      | 4                           | OZF (4)                                | 66680   | 52980   | 13700     | 0                     | 0             | 34006     |
| 2018   | quarterly      | 4                           | OZF (4)                                | 59492   | 47174   | 12318     | 0                     | 12            | 38042     |
| 2019   | quarterly      | 4                           | OZF (4)                                | 71418   | 56538   | 14880     | 0                     | 2             | 32440     |
| 2020   | quarterly      | 4                           | OZF (4)                                | 79262   | 63398   | 15864     | 0                     | 48            | 29878     |
| 2021   | quarterly      | 4                           | OZF (4)                                | 59886   | 47416   | 12470     | 0                     | 12            | 39556     |
| 2022   | quarterly      | 4                           | OZF (4)                                | 99648   | 79138   | 20510     | 0                     | 10            | 17358     |
| 2023   | quarterly      | 4                           | OZF (4)                                | 108060  | 85426   | 22634     | 0                     | 20            | 4916      |
| 2024   | quarterly      | 4                           | OZF (4)                                | 98400   | 77844   | 20556     | 0                     | 6             | 5114      |
| 2025   | quarterly      | 4                           | OZF (4)                                | 95132   | 75055   | 20077     | 0                     | 2             | 2512      |
| 2026   | quarterly      | 4                           | OZF (4)                                | 87628   | 69895   | 17733     | 0                     | 0             | 2780      |
| 2010   | serial_monthly | 5                           | OZF (5)                                | 21230   | 0       | 0         | 21230                 | 0             | 468       |
| 2011   | serial_monthly | 8                           | OZF (8)                                | 39950   | 830     | 0         | 39120                 | 0             | 1138      |
| 2012   | serial_monthly | 8                           | OZF (8)                                | 65810   | 6811    | 0         | 58999                 | 0             | 2866      |
| 2013   | serial_monthly | 8                           | OZF (8)                                | 66094   | 2710    | 0         | 63384                 | 0             | 762       |
| 2014   | serial_monthly | 8                           | OZF (8)                                | 66356   | 1238    | 0         | 65118                 | 0             | 3240      |
| 2015   | serial_monthly | 8                           | OZF (8)                                | 101372  | 24518   | 1584      | 75270                 | 3673          | 6584      |
| 2016   | serial_monthly | 8                           | OZF (8)                                | 103535  | 84959   | 18576     | 0                     | 14535         | 6509      |
| 2017   | serial_monthly | 8                           | OZF (8)                                | 81548   | 64732   | 16816     | 0                     | 4             | 24370     |
| 2018   | serial_monthly | 8                           | OZF (8)                                | 80114   | 63314   | 16800     | 0                     | 4             | 23376     |
| 2019   | serial_monthly | 8                           | OZF (8)                                | 77148   | 61156   | 15992     | 0                     | 2             | 31552     |
| 2020   | serial_monthly | 8                           | OZF (8)                                | 97646   | 77876   | 19770     | 0                     | 26            | 17716     |
| 2021   | serial_monthly | 8                           | OZF (8)                                | 73428   | 58004   | 15424     | 0                     | 0             | 32262     |
| 2022   | serial_monthly | 8                           | OZF (8)                                | 112260  | 88720   | 23540     | 0                     | 16            | 11546     |
| 2023   | serial_monthly | 8                           | OZF (8)                                | 113809  | 90023   | 23786     | 0                     | 2             | 3822      |
| 2024   | serial_monthly | 8                           | OZF (8)                                | 109638  | 86605   | 23033     | 0                     | 0             | 3050      |
| 2025   | serial_monthly | 8                           | OZF (8)                                | 103012  | 81310   | 21702     | 0                     | 6             | 2902      |
| 2026   | serial_monthly | 8                           | OZF (8)                                | 94942   | 75902   | 19040     | 0                     | 10            | 2892      |
| 2017   | wednesday      | 27                          | WF1 (6), WF2 (7), WF3 (7), WF4 (7)     | 33224   | 23000   | 10224     | 0                     | 0             | 1380      |
| 2018   | wednesday      | 48                          | WF1 (12), WF2 (12), WF3 (12), WF4 (12) | 57814   | 40086   | 17728     | 0                     | 0             | 1366      |
| 2019   | wednesday      | 49                          | WF1 (13), WF2 (12), WF3 (12), WF4 (12) | 48082   | 33198   | 14884     | 0                     | 0             | 1118      |
| 2020   | wednesday      | 47                          | WF1 (11), WF2 (12), WF3 (12), WF4 (12) | 45578   | 31868   | 13710     | 0                     | 100           | 1902      |
| 2021   | wednesday      | 48                          | WF1 (12), WF2 (12), WF3 (12), WF4 (12) | 47094   | 32560   | 14534     | 0                     | 0             | 1394      |
| 2022   | wednesday      | 48                          | WF1 (12), WF2 (12), WF3 (12), WF4 (12) | 48616   | 33314   | 15302     | 0                     | 0             | 1456      |
| 2023   | wednesday      | 48                          | WF1 (12), WF2 (12), WF3 (12), WF4 (12) | 48496   | 33334   | 15162     | 0                     | 0             | 1246      |
| 2024   | wednesday      | 49                          | WF1 (13), WF2 (12), WF3 (12), WF4 (12) | 47644   | 32599   | 15045     | 0                     | 0             | 1316      |
| 2025   | wednesday      | 47                          | WF1 (11), WF2 (12), WF3 (12), WF4 (12) | 46162   | 31482   | 14680     | 0                     | 0             | 1616      |
| 2026   | wednesday      | 46                          | WF1 (12), WF2 (12), WF3 (11), WF4 (11) | 43624   | 30307   | 13317     | 0                     | 0             | 1634      |

### ZN

| Year   | Family         | Expiries (by expiry year)   | Globex option roots (expiries)         | Marks   | Final   | Prelim.   | Unknown publication   | Theoretical   | Missing   |
|:-------|:---------------|:----------------------------|:---------------------------------------|:--------|:--------|:----------|:----------------------|:--------------|:----------|
| 2011   | friday         | 26                          | ZN1 (11), ZN2 (11), ZN4 (4)            | 105434  | 0       | 0         | 105434                | 0             | 4796      |
| 2012   | friday         | 27                          | ZN1 (12), ZN2 (12), ZN4 (3)            | 107990  | 3250    | 0         | 104740                | 0             | 2708      |
| 2013   | friday         | 26                          | ZN1 (12), ZN2 (12), ZN4 (2)            | 103836  | 1822    | 0         | 102014                | 0             | 874       |
| 2014   | friday         | 28                          | ZN1 (12), ZN2 (12), ZN4 (4)            | 107772  | 0       | 0         | 107772                | 0             | 5596      |
| 2015   | friday         | 28                          | ZN1 (13), ZN2 (12), ZN4 (3)            | 108940  | 10526   | 2684      | 95730                 | 0             | 2788      |
| 2016   | friday         | 26                          | ZN1 (11), ZN2 (12), ZN4 (3)            | 192842  | 153888  | 38954     | 0                     | 0             | 3828      |
| 2017   | friday         | 26                          | ZN1 (12), ZN2 (12), ZN4 (2)            | 205628  | 163624  | 42004     | 0                     | 0             | 5046      |
| 2018   | friday         | 27                          | ZN1 (12), ZN2 (12), ZN4 (3)            | 213696  | 170154  | 43542     | 0                     | 0             | 5308      |
| 2019   | friday         | 26                          | ZN1 (12), ZN2 (12), ZN4 (2)            | 112448  | 89278   | 23170     | 0                     | 0             | 2924      |
| 2020   | friday         | 28                          | ZN1 (13), ZN2 (12), ZN4 (3)            | 110282  | 87744   | 22538     | 0                     | 6             | 3990      |
| 2021   | friday         | 25                          | ZN1 (11), ZN2 (12), ZN4 (2)            | 104302  | 83122   | 21180     | 0                     | 0             | 2490      |
| 2022   | friday         | 28                          | ZN1 (12), ZN2 (12), ZN4 (4)            | 119118  | 94006   | 25112     | 0                     | 4             | 3074      |
| 2023   | friday         | 26                          | ZN1 (12), ZN2 (12), ZN4 (2)            | 108476  | 85742   | 22734     | 0                     | 4             | 2984      |
| 2024   | friday         | 26                          | ZN1 (12), ZN2 (12), ZN4 (2)            | 106732  | 84160   | 22572     | 0                     | 0             | 3372      |
| 2025   | friday         | 28                          | ZN1 (12), ZN2 (12), ZN4 (4)            | 113798  | 89682   | 24116     | 0                     | 0             | 3558      |
| 2026   | friday         | 27                          | ZN1 (12), ZN2 (12), ZN4 (3)            | 100368  | 79754   | 20614     | 0                     | 3             | 3598      |
| 2010   | quarterly      | 2                           | OZN (2)                                | 137873  | 0       | 0         | 137873                | 0             | 5203      |
| 2011   | quarterly      | 4                           | OZN (4)                                | 268332  | 56434   | 0         | 211898                | 0             | 23630     |
| 2012   | quarterly      | 4                           | OZN (4)                                | 249592  | 122724  | 0         | 126868                | 0             | 39576     |
| 2013   | quarterly      | 4                           | OZN (4)                                | 235968  | 115394  | 0         | 120574                | 0             | 33786     |
| 2014   | quarterly      | 4                           | OZN (4)                                | 228690  | 96620   | 0         | 132070                | 0             | 38504     |
| 2015   | quarterly      | 4                           | OZN (4)                                | 225212  | 100535  | 1350      | 123327                | 10143         | 30782     |
| 2016   | quarterly      | 4                           | OZN (4)                                | 158031  | 131327  | 26704     | 0                     | 27867         | 14037     |
| 2017   | quarterly      | 4                           | OZN (4)                                | 117046  | 93230   | 23816     | 0                     | 2             | 54398     |
| 2018   | quarterly      | 4                           | OZN (4)                                | 113776  | 90526   | 23250     | 0                     | 12            | 55462     |
| 2019   | quarterly      | 4                           | OZN (4)                                | 115070  | 91478   | 23592     | 0                     | 204           | 56698     |
| 2020   | quarterly      | 4                           | OZN (4)                                | 140540  | 112720  | 27820     | 0                     | 70            | 41546     |
| 2021   | quarterly      | 4                           | OZN (4)                                | 137352  | 109246  | 28106     | 0                     | 24            | 35796     |
| 2022   | quarterly      | 4                           | OZN (4)                                | 161810  | 128584  | 33226     | 0                     | 18            | 21298     |
| 2023   | quarterly      | 4                           | OZN (4)                                | 171580  | 135516  | 36064     | 0                     | 12            | 8656      |
| 2024   | quarterly      | 4                           | OZN (4)                                | 171130  | 135256  | 35874     | 0                     | 18            | 5704      |
| 2025   | quarterly      | 4                           | OZN (4)                                | 165922  | 131092  | 34830     | 0                     | 0             | 4180      |
| 2026   | quarterly      | 4                           | OZN (4)                                | 151666  | 121134  | 30532     | 0                     | 0             | 4064      |
| 2010   | serial_monthly | 5                           | OZN (5)                                | 64160   | 0       | 0         | 64160                 | 0             | 1338      |
| 2011   | serial_monthly | 8                           | OZN (8)                                | 112680  | 1432    | 0         | 111248                | 0             | 3184      |
| 2012   | serial_monthly | 8                           | OZN (8)                                | 106792  | 2884    | 0         | 103908                | 0             | 2768      |
| 2013   | serial_monthly | 8                           | OZN (8)                                | 107054  | 404     | 0         | 106650                | 0             | 6         |
| 2014   | serial_monthly | 8                           | OZN (8)                                | 106002  | 815     | 0         | 105187                | 0             | 4722      |
| 2015   | serial_monthly | 8                           | OZN (8)                                | 161058  | 29728   | 3446      | 127884                | 765           | 7770      |
| 2016   | serial_monthly | 8                           | OZN (8)                                | 188476  | 152446  | 36030     | 0                     | 14978         | 9706      |
| 2017   | serial_monthly | 8                           | OZN (8)                                | 172959  | 137250  | 35709     | 0                     | 4             | 26589     |
| 2018   | serial_monthly | 8                           | OZN (8)                                | 164770  | 131164  | 33606     | 0                     | 8             | 34588     |
| 2019   | serial_monthly | 8                           | OZN (8)                                | 163220  | 129674  | 33546     | 0                     | 2             | 41412     |
| 2020   | serial_monthly | 8                           | OZN (8)                                | 191744  | 153298  | 38446     | 0                     | 30            | 18388     |
| 2021   | serial_monthly | 8                           | OZN (8)                                | 183820  | 146128  | 37692     | 0                     | 10            | 17882     |
| 2022   | serial_monthly | 8                           | OZN (8)                                | 193834  | 153454  | 40380     | 0                     | 8             | 16222     |
| 2023   | serial_monthly | 8                           | OZN (8)                                | 202194  | 160084  | 42110     | 0                     | 16            | 5714      |
| 2024   | serial_monthly | 8                           | OZN (8)                                | 201810  | 159489  | 42321     | 0                     | 0             | 5860      |
| 2025   | serial_monthly | 8                           | OZN (8)                                | 196722  | 155246  | 41476     | 0                     | 1             | 5950      |
| 2026   | serial_monthly | 8                           | OZN (8)                                | 177816  | 142230  | 35586     | 0                     | 0             | 5688      |
| 2017   | wednesday      | 27                          | WY1 (6), WY2 (7), WY3 (7), WY4 (7)     | 110058  | 76708   | 33350     | 0                     | 404           | 2478      |
| 2018   | wednesday      | 48                          | WY1 (12), WY2 (12), WY3 (12), WY4 (12) | 188248  | 130448  | 57800     | 0                     | 402           | 4862      |
| 2019   | wednesday      | 49                          | WY1 (13), WY2 (12), WY3 (12), WY4 (12) | 102140  | 70406   | 31734     | 0                     | 202           | 2458      |
| 2020   | wednesday      | 47                          | WY1 (11), WY2 (12), WY3 (12), WY4 (12) | 94564   | 66312   | 28252     | 0                     | 204           | 3332      |
| 2021   | wednesday      | 48                          | WY1 (12), WY2 (12), WY3 (12), WY4 (12) | 96884   | 67066   | 29818     | 0                     | 0             | 2676      |
| 2022   | wednesday      | 48                          | WY1 (12), WY2 (12), WY3 (12), WY4 (12) | 98846   | 67942   | 30904     | 0                     | 0             | 2542      |
| 2023   | wednesday      | 48                          | WY1 (12), WY2 (12), WY3 (12), WY4 (12) | 97894   | 67290   | 30604     | 0                     | 0             | 2716      |
| 2024   | wednesday      | 49                          | WY1 (13), WY2 (12), WY3 (12), WY4 (12) | 97072   | 66393   | 30679     | 0                     | 0             | 2894      |
| 2025   | wednesday      | 47                          | WY1 (11), WY2 (12), WY3 (12), WY4 (12) | 94804   | 64868   | 29936     | 0                     | 0             | 2700      |
| 2026   | wednesday      | 46                          | WY1 (12), WY2 (12), WY3 (11), WY4 (11) | 88776   | 61719   | 27057     | 0                     | 0             | 3330      |

## Fixed-entry ATM settlement paths and entry quantities

### ZB

| Year   | Family         | Entry DTE   | Eligible   | Censored   | Complete   | Complete %   | No flagged theory   | With daily delta   | OI median (Mon-Thu entry)   | OI n   | Volume median (Mon-Thu entry)   | Volume n   | Friday-entry legs   |
|:-------|:---------------|:------------|:-----------|:-----------|:-----------|:-------------|:--------------------|:-------------------|:----------------------------|:-------|:--------------------------------|:-----------|:--------------------|
| 2011   | friday         | 5-45        | 25         | 0          | 22         | 88.0         | 23                  | 23                 | 110.5                       | 2      | 110.5                           | 2          | 0                   |
| 2011   | friday         | 5-14        | 25         | 0          | 23         | 92.0         | 24                  | 24                 | 205.0                       | 2      | 0.0                             | 2          | 46                  |
| 2011   | friday         | 15-30       | 24         | 0          | 21         | 87.5         | 22                  | 22                 | 110.5                       | 2      | 110.5                           | 2          | 0                   |
| 2011   | friday         | 31-45       | 2          | 0          | 1          | 50.0         | 1                   | 1                  |                             | 0      |                                 | 0          | 0                   |
| 2012   | friday         | 5-45        | 27         | 0          | 20         | 74.1         | 21                  | 21                 |                             | 0      |                                 | 0          | 0                   |
| 2012   | friday         | 5-14        | 27         | 0          | 26         | 96.3         | 27                  | 27                 |                             | 0      |                                 | 0          | 54                  |
| 2012   | friday         | 15-30       | 27         | 0          | 20         | 74.1         | 21                  | 21                 |                             | 0      |                                 | 0          | 0                   |
| 2013   | friday         | 5-45        | 26         | 0          | 20         | 76.9         | 22                  | 22                 | 87.5                        | 2      | 87.5                            | 2          | 0                   |
| 2013   | friday         | 5-14        | 26         | 0          | 21         | 80.8         | 23                  | 23                 | 26.5                        | 2      | 25.0                            | 2          | 50                  |
| 2013   | friday         | 15-30       | 26         | 0          | 20         | 76.9         | 22                  | 22                 | 87.5                        | 2      | 87.5                            | 2          | 0                   |
| 2014   | friday         | 5-45        | 28         | 0          | 20         | 71.4         | 20                  | 20                 | 11.0                        | 9      | 11.0                            | 9          | 0                   |
| 2014   | friday         | 5-14        | 28         | 0          | 24         | 85.7         | 24                  | 24                 | 135.5                       | 4      | 53.5                            | 4          | 52                  |
| 2014   | friday         | 15-30       | 28         | 0          | 20         | 71.4         | 20                  | 20                 | 11.0                        | 9      | 11.0                            | 9          | 0                   |
| 2015   | friday         | 5-45        | 28         | 0          | 28         | 100.0        | 28                  | 28                 | 40.0                        | 16     | 43.0                            | 16         | 0                   |
| 2015   | friday         | 5-14        | 28         | 0          | 28         | 100.0        | 28                  | 28                 | 325.0                       | 3      | 1.0                             | 3          | 52                  |
| 2015   | friday         | 15-30       | 28         | 0          | 28         | 100.0        | 28                  | 28                 | 40.0                        | 16     | 43.0                            | 16         | 0                   |
| 2016   | friday         | 5-45        | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 183.0                       | 8      | 183.0                           | 8          | 0                   |
| 2016   | friday         | 5-14        | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 110.5                       | 4      | 17.0                            | 4          | 48                  |
| 2016   | friday         | 15-30       | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 183.0                       | 8      | 183.0                           | 8          | 0                   |
| 2017   | friday         | 5-45        | 26         | 0          | 25         | 96.2         | 25                  | 25                 | 30.0                        | 8      | 30.0                            | 8          | 0                   |
| 2017   | friday         | 5-14        | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 155.5                       | 4      | 60.5                            | 4          | 48                  |
| 2017   | friday         | 15-30       | 26         | 0          | 25         | 96.2         | 25                  | 25                 | 30.0                        | 8      | 30.0                            | 8          | 0                   |
| 2018   | friday         | 5-45        | 27         | 0          | 27         | 100.0        | 27                  | 27                 | 20.0                        | 7      | 22.0                            | 7          | 0                   |
| 2018   | friday         | 5-14        | 27         | 0          | 27         | 100.0        | 27                  | 27                 | 269.5                       | 2      | 70.5                            | 2          | 52                  |
| 2018   | friday         | 15-30       | 27         | 0          | 27         | 100.0        | 27                  | 27                 | 20.0                        | 7      | 22.0                            | 7          | 0                   |
| 2019   | friday         | 5-45        | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 56.5                        | 8      | 56.5                            | 8          | 0                   |
| 2019   | friday         | 5-14        | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 288.5                       | 2      | 3.5                             | 2          | 50                  |
| 2019   | friday         | 15-30       | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 56.5                        | 8      | 56.5                            | 8          | 0                   |
| 2020   | friday         | 5-45        | 28         | 0          | 25         | 89.3         | 25                  | 25                 |                             | 0      |                                 | 0          | 0                   |
| 2020   | friday         | 5-14        | 28         | 0          | 26         | 92.9         | 26                  | 26                 | 481.0                       | 3      | 2.0                             | 3          | 50                  |
| 2020   | friday         | 15-30       | 28         | 0          | 25         | 89.3         | 25                  | 25                 |                             | 0      |                                 | 0          | 0                   |
| 2021   | friday         | 5-45        | 25         | 0          | 25         | 100.0        | 25                  | 25                 | 6.0                         | 9      | 6.0                             | 9          | 0                   |
| 2021   | friday         | 5-14        | 25         | 0          | 25         | 100.0        | 25                  | 25                 | 503.5                       | 2      | 164.0                           | 2          | 48                  |
| 2021   | friday         | 15-30       | 25         | 0          | 25         | 100.0        | 25                  | 25                 | 6.0                         | 9      | 6.0                             | 9          | 0                   |
| 2022   | friday         | 5-45        | 28         | 0          | 28         | 100.0        | 28                  | 28                 | 2.5                         | 4      | 2.5                             | 4          | 0                   |
| 2022   | friday         | 5-14        | 28         | 0          | 28         | 100.0        | 28                  | 28                 | 1240.5                      | 2      | 22.0                            | 2          | 54                  |
| 2022   | friday         | 15-30       | 28         | 0          | 28         | 100.0        | 28                  | 28                 | 2.5                         | 4      | 2.5                             | 4          | 0                   |
| 2023   | friday         | 5-45        | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 2.0                         | 9      | 2.0                             | 9          | 0                   |
| 2023   | friday         | 5-14        | 26         | 0          | 26         | 100.0        | 26                  | 26                 |                             | 0      |                                 | 0          | 52                  |
| 2023   | friday         | 15-30       | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 2.0                         | 9      | 2.0                             | 9          | 0                   |
| 2024   | friday         | 5-45        | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 2.0                         | 16     | 2.0                             | 16         | 0                   |
| 2024   | friday         | 5-14        | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 346.0                       | 2      | 394.0                           | 2          | 50                  |
| 2024   | friday         | 15-30       | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 2.0                         | 16     | 2.0                             | 16         | 0                   |
| 2025   | friday         | 5-45        | 28         | 0          | 28         | 100.0        | 28                  | 28                 | 4.5                         | 12     | 1.5                             | 12         | 0                   |
| 2025   | friday         | 5-14        | 28         | 0          | 28         | 100.0        | 28                  | 28                 | 870.0                       | 2      | 763.0                           | 2          | 54                  |
| 2025   | friday         | 15-30       | 28         | 0          | 28         | 100.0        | 28                  | 28                 | 4.5                         | 12     | 1.5                             | 12         | 0                   |
| 2026   | friday         | 5-45        | 25         | 2          | 25         | 100.0        | 25                  | 25                 | 35.0                        | 21     | 35.0                            | 21         | 0                   |
| 2026   | friday         | 5-14        | 25         | 2          | 25         | 100.0        | 25                  | 25                 | 543.0                       | 2      | 309.0                           | 2          | 48                  |
| 2026   | friday         | 15-30       | 25         | 2          | 25         | 100.0        | 25                  | 25                 | 35.0                        | 21     | 35.0                            | 21         | 0                   |
| 2010   | quarterly      | 5-45        | 2          | 0          | 2          | 100.0        | 2                   | 2                  | 3163.0                      | 4      | 1000.5                          | 4          | 0                   |
| 2010   | quarterly      | 5-14        | 2          | 0          | 2          | 100.0        | 2                   | 2                  |                             | 0      |                                 | 0          | 4                   |
| 2010   | quarterly      | 15-30       | 2          | 0          | 2          | 100.0        | 2                   | 2                  | 8691.0                      | 4      | 2709.5                          | 4          | 0                   |
| 2010   | quarterly      | 31-45       | 2          | 0          | 2          | 100.0        | 2                   | 2                  | 3163.0                      | 4      | 1000.5                          | 4          | 0                   |
| 2011   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 4797.5                      | 8      | 557.5                           | 8          | 0                   |
| 2011   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |                             | 0      |                                 | 0          | 8                   |
| 2011   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 6598.5                      | 8      | 461.0                           | 8          | 0                   |
| 2011   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 4797.5                      | 8      | 557.5                           | 8          | 0                   |
| 2012   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 6451.5                      | 8      | 428.0                           | 8          | 0                   |
| 2012   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |                             | 0      |                                 | 0          | 8                   |
| 2012   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 14687.5                     | 8      | 746.5                           | 8          | 0                   |
| 2012   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 6451.5                      | 8      | 428.0                           | 8          | 0                   |
| 2013   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 7843.0                      | 8      | 1362.5                          | 8          | 0                   |
| 2013   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |                             | 0      |                                 | 0          | 8                   |
| 2013   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 3                  | 8541.0                      | 8      | 1863.0                          | 8          | 0                   |
| 2013   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 7843.0                      | 8      | 1362.5                          | 8          | 0                   |
| 2014   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 6002.0                      | 8      | 395.0                           | 8          | 0                   |
| 2014   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |                             | 0      |                                 | 0          | 8                   |
| 2014   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 9144.5                      | 8      | 711.5                           | 8          | 0                   |
| 2014   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 6002.0                      | 8      | 395.0                           | 8          | 0                   |
| 2015   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 2459.5                      | 8      | 848.0                           | 8          | 0                   |
| 2015   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |                             | 0      |                                 | 0          | 8                   |
| 2015   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 5867.5                      | 8      | 1460.0                          | 8          | 0                   |
| 2015   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 2459.5                      | 8      | 848.0                           | 8          | 0                   |
| 2016   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 4560.0                      | 8      | 1592.5                          | 8          | 0                   |
| 2016   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |                             | 0      |                                 | 0          | 8                   |
| 2016   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 7669.5                      | 8      | 1698.0                          | 8          | 0                   |
| 2016   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 4560.0                      | 8      | 1592.5                          | 8          | 0                   |
| 2017   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 4580.5                      | 8      | 744.0                           | 8          | 0                   |
| 2017   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |                             | 0      |                                 | 0          | 8                   |
| 2017   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 6903.0                      | 8      | 3989.0                          | 8          | 0                   |
| 2017   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 4580.5                      | 8      | 744.0                           | 8          | 0                   |
| 2018   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 6651.0                      | 8      | 1934.0                          | 8          | 0                   |
| 2018   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |                             | 0      |                                 | 0          | 8                   |
| 2018   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 11406.0                     | 8      | 3815.5                          | 8          | 0                   |
| 2018   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 6651.0                      | 8      | 1934.0                          | 8          | 0                   |
| 2019   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 5904.0                      | 8      | 2213.0                          | 8          | 0                   |
| 2019   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |                             | 0      |                                 | 0          | 8                   |
| 2019   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 15484.5                     | 8      | 3535.5                          | 8          | 0                   |
| 2019   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 5904.0                      | 8      | 2213.0                          | 8          | 0                   |
| 2020   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 3516.5                      | 8      | 976.5                           | 8          | 0                   |
| 2020   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |                             | 0      |                                 | 0          | 8                   |
| 2020   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 4570.5                      | 8      | 2727.5                          | 8          | 0                   |
| 2020   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 3516.5                      | 8      | 976.5                           | 8          | 0                   |
| 2021   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 7081.0                      | 8      | 970.5                           | 8          | 0                   |
| 2021   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |                             | 0      |                                 | 0          | 8                   |
| 2021   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 7340.0                      | 8      | 1957.0                          | 8          | 0                   |
| 2021   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 7081.0                      | 8      | 970.5                           | 8          | 0                   |
| 2022   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 4737.0                      | 8      | 907.0                           | 8          | 0                   |
| 2022   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |                             | 0      |                                 | 0          | 8                   |
| 2022   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 1542.5                      | 8      | 1007.0                          | 8          | 0                   |
| 2022   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 4737.0                      | 8      | 907.0                           | 8          | 0                   |
| 2023   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 4894.5                      | 8      | 1172.0                          | 8          | 0                   |
| 2023   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |                             | 0      |                                 | 0          | 8                   |
| 2023   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 4815.5                      | 8      | 1629.5                          | 8          | 0                   |
| 2023   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 4894.5                      | 8      | 1172.0                          | 8          | 0                   |
| 2024   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 6210.5                      | 8      | 1842.0                          | 8          | 0                   |
| 2024   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |                             | 0      |                                 | 0          | 8                   |
| 2024   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 13437.5                     | 8      | 3754.5                          | 8          | 0                   |
| 2024   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 6210.5                      | 8      | 1842.0                          | 8          | 0                   |
| 2025   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 7492.0                      | 8      | 1623.5                          | 8          | 0                   |
| 2025   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |                             | 0      |                                 | 0          | 8                   |
| 2025   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 12782.5                     | 8      | 4365.5                          | 8          | 0                   |
| 2025   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 7492.0                      | 8      | 1623.5                          | 8          | 0                   |
| 2026   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 15503.0                     | 8      | 3220.5                          | 8          | 0                   |
| 2026   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |                             | 0      |                                 | 0          | 8                   |
| 2026   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 21382.5                     | 8      | 4434.5                          | 8          | 0                   |
| 2026   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 15503.0                     | 8      | 3220.5                          | 8          | 0                   |
| 2010   | serial_monthly | 5-45        | 4          | 1          | 4          | 100.0        | 4                   | 4                  | 1214.5                      | 8      | 131.0                           | 8          | 0                   |
| 2010   | serial_monthly | 5-14        | 5          | 0          | 5          | 100.0        | 5                   | 5                  | 3132.5                      | 2      | 856.0                           | 2          | 8                   |
| 2010   | serial_monthly | 15-30       | 4          | 1          | 4          | 100.0        | 4                   | 4                  | 3198.0                      | 8      | 630.0                           | 8          | 0                   |
| 2010   | serial_monthly | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 1214.5                      | 8      | 131.0                           | 8          | 0                   |
| 2011   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 938.0                       | 15     | 50.0                            | 15         | 0                   |
| 2011   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 3371.5                      | 2      | 1075.0                          | 2          | 14                  |
| 2011   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 1693.0                      | 14     | 237.5                           | 14         | 0                   |
| 2011   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 938.0                       | 15     | 50.0                            | 15         | 0                   |
| 2012   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 997.5                       | 16     | 47.5                            | 16         | 0                   |
| 2012   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  |                             | 0      |                                 | 0          | 16                  |
| 2012   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 3483.5                      | 14     | 513.0                           | 14         | 0                   |
| 2012   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 997.5                       | 16     | 47.5                            | 16         | 0                   |
| 2013   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 2456.0                      | 16     | 680.5                           | 16         | 0                   |
| 2013   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  |                             | 0      |                                 | 0          | 16                  |
| 2013   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 3610.0                      | 14     | 566.5                           | 14         | 0                   |
| 2013   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 2456.0                      | 16     | 680.5                           | 16         | 0                   |
| 2014   | serial_monthly | 5-45        | 8          | 0          | 2          | 25.0         | 2                   | 2                  | 2240.0                      | 14     | 116.0                           | 14         | 0                   |
| 2014   | serial_monthly | 5-14        | 8          | 0          | 5          | 62.5         | 5                   | 5                  |                             | 0      |                                 | 0          | 16                  |
| 2014   | serial_monthly | 15-30       | 8          | 0          | 4          | 50.0         | 4                   | 4                  | 6971.0                      | 12     | 445.5                           | 12         | 0                   |
| 2014   | serial_monthly | 31-45       | 8          | 0          | 2          | 25.0         | 2                   | 2                  | 2240.0                      | 14     | 116.0                           | 14         | 0                   |
| 2015   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 839.5                       | 16     | 113.0                           | 16         | 0                   |
| 2015   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 6657.5                      | 2      | 1410.5                          | 2          | 14                  |
| 2015   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 2205.0                      | 14     | 824.5                           | 14         | 0                   |
| 2015   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 839.5                       | 16     | 113.0                           | 16         | 0                   |
| 2016   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 2018.5                      | 16     | 514.5                           | 16         | 0                   |
| 2016   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 793.0                       | 2      | 431.0                           | 2          | 14                  |
| 2016   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 4544.5                      | 14     | 743.5                           | 14         | 0                   |
| 2016   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 2018.5                      | 16     | 514.5                           | 16         | 0                   |
| 2017   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 3234.0                      | 16     | 302.5                           | 16         | 0                   |
| 2017   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  |                             | 0      |                                 | 0          | 16                  |
| 2017   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 7377.0                      | 16     | 2552.0                          | 16         | 0                   |
| 2017   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 3234.0                      | 16     | 302.5                           | 16         | 0                   |
| 2018   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 3751.0                      | 16     | 544.5                           | 16         | 0                   |
| 2018   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  |                             | 0      |                                 | 0          | 16                  |
| 2018   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 7205.0                      | 16     | 1684.5                          | 16         | 0                   |
| 2018   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 3751.0                      | 16     | 544.5                           | 16         | 0                   |
| 2019   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 3404.0                      | 16     | 748.0                           | 16         | 0                   |
| 2019   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  |                             | 0      |                                 | 0          | 16                  |
| 2019   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 4787.0                      | 16     | 1151.0                          | 16         | 0                   |
| 2019   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 3404.0                      | 16     | 748.0                           | 16         | 0                   |
| 2020   | serial_monthly | 5-45        | 8          | 0          | 7          | 87.5         | 7                   | 7                  | 1952.5                      | 16     | 553.5                           | 16         | 0                   |
| 2020   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 7114.5                      | 4      | 371.0                           | 4          | 12                  |
| 2020   | serial_monthly | 15-30       | 8          | 0          | 7          | 87.5         | 7                   | 7                  | 5688.0                      | 16     | 857.5                           | 16         | 0                   |
| 2020   | serial_monthly | 31-45       | 8          | 0          | 7          | 87.5         | 7                   | 7                  | 1952.5                      | 16     | 553.5                           | 16         | 0                   |
| 2021   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 2949.5                      | 16     | 1345.0                          | 16         | 0                   |
| 2021   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 3670.0                      | 2      | 556.5                           | 2          | 14                  |
| 2021   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 8092.5                      | 16     | 2058.5                          | 16         | 0                   |
| 2021   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 2949.5                      | 16     | 1345.0                          | 16         | 0                   |
| 2022   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 1323.0                      | 16     | 712.5                           | 16         | 0                   |
| 2022   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  |                             | 0      |                                 | 0          | 16                  |
| 2022   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 3501.5                      | 16     | 903.0                           | 16         | 0                   |
| 2022   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 1323.0                      | 16     | 712.5                           | 16         | 0                   |
| 2023   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 2749.5                      | 16     | 1267.5                          | 16         | 0                   |
| 2023   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  |                             | 0      |                                 | 0          | 16                  |
| 2023   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 4175.5                      | 16     | 1815.0                          | 16         | 0                   |
| 2023   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 2749.5                      | 16     | 1267.5                          | 16         | 0                   |
| 2024   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 2144.5                      | 16     | 697.5                           | 16         | 0                   |
| 2024   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  |                             | 0      |                                 | 0          | 16                  |
| 2024   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 4728.0                      | 16     | 1837.0                          | 16         | 0                   |
| 2024   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 2144.5                      | 16     | 697.5                           | 16         | 0                   |
| 2025   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 3945.0                      | 16     | 1259.0                          | 16         | 0                   |
| 2025   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  |                             | 0      |                                 | 0          | 16                  |
| 2025   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 8407.0                      | 16     | 1839.5                          | 16         | 0                   |
| 2025   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 3945.0                      | 16     | 1259.0                          | 16         | 0                   |
| 2026   | serial_monthly | 5-45        | 7          | 1          | 7          | 100.0        | 7                   | 7                  | 6390.5                      | 14     | 1501.5                          | 14         | 0                   |
| 2026   | serial_monthly | 5-14        | 7          | 0          | 7          | 100.0        | 7                   | 7                  |                             | 0      |                                 | 0          | 14                  |
| 2026   | serial_monthly | 15-30       | 7          | 1          | 7          | 100.0        | 7                   | 7                  | 6217.5                      | 14     | 1726.5                          | 14         | 0                   |
| 2026   | serial_monthly | 31-45       | 7          | 1          | 7          | 100.0        | 7                   | 7                  | 6390.5                      | 14     | 1501.5                          | 14         | 0                   |
| 2017   | wednesday      | 5-45        | 27         | 0          | 23         | 85.2         | 23                  | 23                 |                             | 0      |                                 | 0          | 2                   |
| 2017   | wednesday      | 5-14        | 27         | 0          | 23         | 85.2         | 23                  | 23                 |                             | 0      |                                 | 0          | 2                   |
| 2017   | wednesday      | 15-30       | 2          | 0          | 1          | 50.0         | 1                   | 1                  |                             | 0      |                                 | 0          | 0                   |
| 2018   | wednesday      | 5-45        | 48         | 0          | 48         | 100.0        | 48                  | 48                 | 30.0                        | 2      | 30.0                            | 2          | 2                   |
| 2018   | wednesday      | 5-14        | 48         | 0          | 48         | 100.0        | 48                  | 48                 | 30.0                        | 2      | 30.0                            | 2          | 2                   |
| 2019   | wednesday      | 5-45        | 49         | 0          | 47         | 95.9         | 47                  | 47                 | 43.0                        | 4      | 43.0                            | 4          | 4                   |
| 2019   | wednesday      | 5-14        | 49         | 0          | 47         | 95.9         | 47                  | 47                 | 43.0                        | 4      | 43.0                            | 4          | 4                   |
| 2020   | wednesday      | 5-45        | 47         | 0          | 46         | 97.9         | 46                  | 46                 |                             | 0      |                                 | 0          | 4                   |
| 2020   | wednesday      | 5-14        | 47         | 0          | 46         | 97.9         | 46                  | 46                 |                             | 0      |                                 | 0          | 4                   |
| 2021   | wednesday      | 5-45        | 48         | 0          | 48         | 100.0        | 48                  | 48                 | 2.0                         | 2      | 2.0                             | 2          | 2                   |
| 2021   | wednesday      | 5-14        | 48         | 0          | 48         | 100.0        | 48                  | 48                 | 2.0                         | 2      | 2.0                             | 2          | 2                   |
| 2022   | wednesday      | 5-45        | 48         | 0          | 46         | 95.8         | 46                  | 46                 | 11.5                        | 4      | 11.5                            | 4          | 2                   |
| 2022   | wednesday      | 5-14        | 48         | 0          | 46         | 95.8         | 46                  | 46                 | 11.5                        | 4      | 11.5                            | 4          | 2                   |
| 2023   | wednesday      | 5-45        | 48         | 0          | 48         | 100.0        | 48                  | 48                 | 50.0                        | 4      | 50.0                            | 4          | 2                   |
| 2023   | wednesday      | 5-14        | 48         | 0          | 48         | 100.0        | 48                  | 48                 | 50.0                        | 4      | 50.0                            | 4          | 2                   |
| 2024   | wednesday      | 5-45        | 49         | 0          | 49         | 100.0        | 49                  | 49                 | 105.5                       | 2      | 105.5                           | 2          | 4                   |
| 2024   | wednesday      | 5-14        | 49         | 0          | 49         | 100.0        | 49                  | 49                 | 105.5                       | 2      | 105.5                           | 2          | 4                   |
| 2025   | wednesday      | 5-45        | 47         | 0          | 46         | 97.9         | 46                  | 46                 | 16.0                        | 7      | 16.0                            | 7          | 4                   |
| 2025   | wednesday      | 5-14        | 47         | 0          | 46         | 97.9         | 46                  | 46                 | 16.0                        | 7      | 16.0                            | 7          | 4                   |
| 2026   | wednesday      | 5-45        | 44         | 2          | 44         | 100.0        | 44                  | 44                 | 4.0                         | 6      | 4.0                             | 6          | 4                   |
| 2026   | wednesday      | 5-14        | 44         | 2          | 44         | 100.0        | 44                  | 44                 | 4.0                         | 6      | 4.0                             | 6          | 4                   |

### ZF

| Year   | Family         | Entry DTE   | Eligible   | Censored   | Complete   | Complete %   | No flagged theory   | With daily delta   | OI median (Mon-Thu entry)   | OI n   | Volume median (Mon-Thu entry)   | Volume n   | Friday-entry legs   |
|:-------|:---------------|:------------|:-----------|:-----------|:-----------|:-------------|:--------------------|:-------------------|:----------------------------|:-------|:--------------------------------|:-----------|:--------------------|
| 2011   | friday         | 5-45        | 25         | 0          | 21         | 84.0         | 22                  | 22                 |                             | 0      |                                 | 0          | 0                   |
| 2011   | friday         | 5-14        | 25         | 0          | 21         | 84.0         | 22                  | 22                 |                             | 0      |                                 | 0          | 46                  |
| 2011   | friday         | 15-30       | 24         | 0          | 20         | 83.3         | 21                  | 21                 |                             | 0      |                                 | 0          | 0                   |
| 2011   | friday         | 31-45       | 1          | 0          | 1          | 100.0        | 1                   | 1                  |                             | 0      |                                 | 0          | 0                   |
| 2012   | friday         | 5-45        | 27         | 0          | 8          | 29.6         | 9                   | 9                  |                             | 0      |                                 | 0          | 0                   |
| 2012   | friday         | 5-14        | 27         | 0          | 14         | 51.9         | 15                  | 15                 |                             | 0      |                                 | 0          | 54                  |
| 2012   | friday         | 15-30       | 27         | 0          | 8          | 29.6         | 9                   | 9                  |                             | 0      |                                 | 0          | 0                   |
| 2013   | friday         | 5-45        | 26         | 0          | 14         | 53.8         | 15                  | 15                 |                             | 0      |                                 | 0          | 0                   |
| 2013   | friday         | 5-14        | 26         | 0          | 20         | 76.9         | 22                  | 22                 |                             | 0      |                                 | 0          | 50                  |
| 2013   | friday         | 15-30       | 26         | 0          | 14         | 53.8         | 15                  | 15                 |                             | 0      |                                 | 0          | 0                   |
| 2014   | friday         | 5-45        | 28         | 0          | 20         | 71.4         | 20                  | 20                 | 100.0                       | 15     | 100.0                           | 15         | 0                   |
| 2014   | friday         | 5-14        | 28         | 0          | 24         | 85.7         | 24                  | 24                 | 300.0                       | 3      | 73.0                            | 3          | 52                  |
| 2014   | friday         | 15-30       | 28         | 0          | 20         | 71.4         | 20                  | 20                 | 100.0                       | 15     | 100.0                           | 15         | 0                   |
| 2015   | friday         | 5-45        | 28         | 0          | 28         | 100.0        | 28                  | 28                 | 52.0                        | 20     | 52.0                            | 20         | 0                   |
| 2015   | friday         | 5-14        | 28         | 0          | 28         | 100.0        | 28                  | 28                 | 250.5                       | 4      | 223.5                           | 4          | 52                  |
| 2015   | friday         | 15-30       | 28         | 0          | 28         | 100.0        | 28                  | 28                 | 52.0                        | 20     | 52.0                            | 20         | 0                   |
| 2016   | friday         | 5-45        | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 55.0                        | 16     | 55.0                            | 16         | 0                   |
| 2016   | friday         | 5-14        | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 482.0                       | 4      | 13.0                            | 4          | 48                  |
| 2016   | friday         | 15-30       | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 55.0                        | 16     | 55.0                            | 16         | 0                   |
| 2017   | friday         | 5-45        | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 175.0                       | 10     | 175.0                           | 10         | 0                   |
| 2017   | friday         | 5-14        | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 843.5                       | 4      | 55.5                            | 4          | 48                  |
| 2017   | friday         | 15-30       | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 175.0                       | 10     | 175.0                           | 10         | 0                   |
| 2018   | friday         | 5-45        | 27         | 0          | 27         | 100.0        | 27                  | 27                 | 123.0                       | 5      | 123.0                           | 5          | 0                   |
| 2018   | friday         | 5-14        | 27         | 0          | 27         | 100.0        | 27                  | 27                 | 992.0                       | 2      | 26.5                            | 2          | 52                  |
| 2018   | friday         | 15-30       | 27         | 0          | 27         | 100.0        | 27                  | 27                 | 123.0                       | 5      | 123.0                           | 5          | 0                   |
| 2019   | friday         | 5-45        | 26         | 0          | 25         | 96.2         | 25                  | 25                 | 91.5                        | 6      | 91.5                            | 6          | 0                   |
| 2019   | friday         | 5-14        | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 938.0                       | 2      | 1.5                             | 2          | 50                  |
| 2019   | friday         | 15-30       | 26         | 0          | 25         | 96.2         | 25                  | 25                 | 91.5                        | 6      | 91.5                            | 6          | 0                   |
| 2020   | friday         | 5-45        | 28         | 0          | 24         | 85.7         | 24                  | 24                 | 100.0                       | 5      | 100.0                           | 5          | 0                   |
| 2020   | friday         | 5-14        | 28         | 0          | 26         | 92.9         | 26                  | 26                 | 354.5                       | 4      | 0.0                             | 4          | 50                  |
| 2020   | friday         | 15-30       | 28         | 0          | 24         | 85.7         | 24                  | 24                 | 100.0                       | 5      | 100.0                           | 5          | 0                   |
| 2021   | friday         | 5-45        | 25         | 0          | 23         | 92.0         | 23                  | 23                 | 58.0                        | 4      | 58.0                            | 4          | 0                   |
| 2021   | friday         | 5-14        | 25         | 0          | 25         | 100.0        | 25                  | 25                 | 712.5                       | 2      | 0.0                             | 2          | 48                  |
| 2021   | friday         | 15-30       | 25         | 0          | 23         | 92.0         | 23                  | 23                 | 58.0                        | 4      | 58.0                            | 4          | 0                   |
| 2022   | friday         | 5-45        | 28         | 0          | 27         | 96.4         | 27                  | 27                 | 25.0                        | 3      | 25.0                            | 3          | 0                   |
| 2022   | friday         | 5-14        | 28         | 0          | 28         | 100.0        | 28                  | 28                 | 181.0                       | 2      | 0.0                             | 2          | 54                  |
| 2022   | friday         | 15-30       | 28         | 0          | 27         | 96.4         | 27                  | 27                 | 25.0                        | 3      | 25.0                            | 3          | 0                   |
| 2023   | friday         | 5-45        | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 117.0                       | 8      | 117.0                           | 8          | 0                   |
| 2023   | friday         | 5-14        | 26         | 0          | 26         | 100.0        | 26                  | 26                 |                             | 0      |                                 | 0          | 52                  |
| 2023   | friday         | 15-30       | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 117.0                       | 8      | 117.0                           | 8          | 0                   |
| 2024   | friday         | 5-45        | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 100.0                       | 5      | 100.0                           | 5          | 0                   |
| 2024   | friday         | 5-14        | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 4027.0                      | 2      | 2462.0                          | 2          | 50                  |
| 2024   | friday         | 15-30       | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 100.0                       | 5      | 100.0                           | 5          | 0                   |
| 2025   | friday         | 5-45        | 28         | 0          | 28         | 100.0        | 28                  | 28                 | 100.0                       | 3      | 100.0                           | 3          | 0                   |
| 2025   | friday         | 5-14        | 28         | 0          | 28         | 100.0        | 28                  | 28                 | 622.5                       | 2      | 218.0                           | 2          | 54                  |
| 2025   | friday         | 15-30       | 28         | 0          | 28         | 100.0        | 28                  | 28                 | 100.0                       | 3      | 100.0                           | 3          | 0                   |
| 2026   | friday         | 5-45        | 25         | 2          | 25         | 100.0        | 25                  | 25                 | 89.5                        | 10     | 89.5                            | 10         | 0                   |
| 2026   | friday         | 5-14        | 25         | 2          | 25         | 100.0        | 25                  | 25                 | 984.5                       | 2      | 223.0                           | 2          | 48                  |
| 2026   | friday         | 15-30       | 25         | 2          | 25         | 100.0        | 25                  | 25                 | 89.5                        | 10     | 89.5                            | 10         | 0                   |
| 2010   | quarterly      | 5-45        | 2          | 0          | 2          | 100.0        | 2                   | 2                  | 5034.0                      | 4      | 75.0                            | 4          | 0                   |
| 2010   | quarterly      | 5-14        | 2          | 0          | 2          | 100.0        | 2                   | 2                  |                             | 0      |                                 | 0          | 4                   |
| 2010   | quarterly      | 15-30       | 2          | 0          | 2          | 100.0        | 2                   | 2                  | 15611.0                     | 4      | 2060.5                          | 4          | 0                   |
| 2010   | quarterly      | 31-45       | 2          | 0          | 2          | 100.0        | 2                   | 2                  | 5034.0                      | 4      | 75.0                            | 4          | 0                   |
| 2011   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 9386.0                      | 8      | 725.0                           | 8          | 0                   |
| 2011   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |                             | 0      |                                 | 0          | 8                   |
| 2011   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 18039.5                     | 8      | 1936.5                          | 8          | 0                   |
| 2011   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 9386.0                      | 8      | 725.0                           | 8          | 0                   |
| 2012   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 12267.0                     | 8      | 774.0                           | 8          | 0                   |
| 2012   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |                             | 0      |                                 | 0          | 8                   |
| 2012   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 24152.5                     | 8      | 6411.5                          | 8          | 0                   |
| 2012   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 12267.0                     | 8      | 774.0                           | 8          | 0                   |
| 2013   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 15577.0                     | 8      | 2510.5                          | 8          | 0                   |
| 2013   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |                             | 0      |                                 | 0          | 8                   |
| 2013   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 17107.5                     | 8      | 2041.5                          | 8          | 0                   |
| 2013   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 15577.0                     | 8      | 2510.5                          | 8          | 0                   |
| 2014   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 14266.0                     | 8      | 535.0                           | 8          | 0                   |
| 2014   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |                             | 0      |                                 | 0          | 8                   |
| 2014   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 13715.5                     | 8      | 2078.5                          | 8          | 0                   |
| 2014   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 14266.0                     | 8      | 535.0                           | 8          | 0                   |
| 2015   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 4621.0                      | 8      | 2496.0                          | 8          | 0                   |
| 2015   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |                             | 0      |                                 | 0          | 8                   |
| 2015   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 11784.0                     | 8      | 1355.0                          | 8          | 0                   |
| 2015   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 4621.0                      | 8      | 2496.0                          | 8          | 0                   |
| 2016   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 3786.0                      | 8      | 2098.5                          | 8          | 0                   |
| 2016   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |                             | 0      |                                 | 0          | 8                   |
| 2016   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 7076.0                      | 8      | 920.0                           | 8          | 0                   |
| 2016   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 3786.0                      | 8      | 2098.5                          | 8          | 0                   |
| 2017   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 8844.0                      | 8      | 573.5                           | 8          | 0                   |
| 2017   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |                             | 0      |                                 | 0          | 8                   |
| 2017   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 18610.0                     | 8      | 3411.0                          | 8          | 0                   |
| 2017   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 8844.0                      | 8      | 573.5                           | 8          | 0                   |
| 2018   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 17634.5                     | 8      | 2914.0                          | 8          | 0                   |
| 2018   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |                             | 0      |                                 | 0          | 8                   |
| 2018   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 23971.5                     | 8      | 6934.5                          | 8          | 0                   |
| 2018   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 17634.5                     | 8      | 2914.0                          | 8          | 0                   |
| 2019   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 25763.5                     | 8      | 4388.5                          | 8          | 0                   |
| 2019   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |                             | 0      |                                 | 0          | 8                   |
| 2019   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 29626.5                     | 8      | 6813.0                          | 8          | 0                   |
| 2019   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 25763.5                     | 8      | 4388.5                          | 8          | 0                   |
| 2020   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 16047.0                     | 8      | 712.5                           | 8          | 0                   |
| 2020   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |                             | 0      |                                 | 0          | 8                   |
| 2020   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 16303.0                     | 8      | 1962.0                          | 8          | 0                   |
| 2020   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 16047.0                     | 8      | 712.5                           | 8          | 0                   |
| 2021   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 26735.0                     | 8      | 2899.0                          | 8          | 0                   |
| 2021   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |                             | 0      |                                 | 0          | 8                   |
| 2021   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 30185.5                     | 8      | 3917.0                          | 8          | 0                   |
| 2021   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 26735.0                     | 8      | 2899.0                          | 8          | 0                   |
| 2022   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 8310.5                      | 8      | 1536.0                          | 8          | 0                   |
| 2022   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |                             | 0      |                                 | 0          | 8                   |
| 2022   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 14012.0                     | 8      | 6417.5                          | 8          | 0                   |
| 2022   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 8310.5                      | 8      | 1536.0                          | 8          | 0                   |
| 2023   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 8393.5                      | 8      | 1520.5                          | 8          | 0                   |
| 2023   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |                             | 0      |                                 | 0          | 8                   |
| 2023   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 13754.5                     | 8      | 3398.0                          | 8          | 0                   |
| 2023   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 8393.5                      | 8      | 1520.5                          | 8          | 0                   |
| 2024   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 6797.5                      | 8      | 2782.0                          | 8          | 0                   |
| 2024   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |                             | 0      |                                 | 0          | 8                   |
| 2024   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 11121.5                     | 8      | 3283.5                          | 8          | 0                   |
| 2024   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 6797.5                      | 8      | 2782.0                          | 8          | 0                   |
| 2025   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 9526.5                      | 8      | 3377.0                          | 8          | 0                   |
| 2025   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |                             | 0      |                                 | 0          | 8                   |
| 2025   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 15999.0                     | 8      | 3780.5                          | 8          | 0                   |
| 2025   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 9526.5                      | 8      | 3377.0                          | 8          | 0                   |
| 2026   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 18699.0                     | 8      | 2596.0                          | 8          | 0                   |
| 2026   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |                             | 0      |                                 | 0          | 8                   |
| 2026   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 29478.0                     | 8      | 6103.0                          | 8          | 0                   |
| 2026   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 18699.0                     | 8      | 2596.0                          | 8          | 0                   |
| 2010   | serial_monthly | 5-45        | 4          | 1          | 4          | 100.0        | 4                   | 4                  | 1937.0                      | 7      | 0.0                             | 7          | 0                   |
| 2010   | serial_monthly | 5-14        | 5          | 0          | 5          | 100.0        | 5                   | 5                  | 3781.5                      | 2      | 1528.5                          | 2          | 8                   |
| 2010   | serial_monthly | 15-30       | 4          | 1          | 4          | 100.0        | 4                   | 4                  | 3321.0                      | 8      | 357.0                           | 8          | 0                   |
| 2010   | serial_monthly | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 1937.0                      | 7      | 0.0                             | 7          | 0                   |
| 2011   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 1589.5                      | 14     | 251.5                           | 14         | 0                   |
| 2011   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 8842.5                      | 2      | 1615.0                          | 2          | 14                  |
| 2011   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 3748.5                      | 14     | 834.5                           | 14         | 0                   |
| 2011   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 1589.5                      | 14     | 251.5                           | 14         | 0                   |
| 2012   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 1291.0                      | 15     | 2.0                             | 15         | 0                   |
| 2012   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  |                             | 0      |                                 | 0          | 16                  |
| 2012   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 7741.0                      | 13     | 200.0                           | 13         | 0                   |
| 2012   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 1291.0                      | 15     | 2.0                             | 15         | 0                   |
| 2013   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 2010.5                      | 16     | 50.0                            | 16         | 0                   |
| 2013   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  |                             | 0      |                                 | 0          | 16                  |
| 2013   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 5053.0                      | 13     | 775.0                           | 13         | 0                   |
| 2013   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 2010.5                      | 16     | 50.0                            | 16         | 0                   |
| 2014   | serial_monthly | 5-45        | 8          | 0          | 1          | 12.5         | 1                   | 1                  | 2700.5                      | 14     | 622.5                           | 14         | 0                   |
| 2014   | serial_monthly | 5-14        | 8          | 0          | 5          | 62.5         | 5                   | 5                  |                             | 0      |                                 | 0          | 16                  |
| 2014   | serial_monthly | 15-30       | 8          | 0          | 3          | 37.5         | 3                   | 3                  | 10273.5                     | 12     | 1715.0                          | 12         | 0                   |
| 2014   | serial_monthly | 31-45       | 8          | 0          | 1          | 12.5         | 1                   | 1                  | 2700.5                      | 14     | 622.5                           | 14         | 0                   |
| 2015   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 2259.0                      | 16     | 201.5                           | 16         | 0                   |
| 2015   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 11575.5                     | 2      | 1810.0                          | 2          | 14                  |
| 2015   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 8322.0                      | 14     | 2206.0                          | 14         | 0                   |
| 2015   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 2259.0                      | 16     | 201.5                           | 16         | 0                   |
| 2016   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 3135.0                      | 16     | 195.5                           | 16         | 0                   |
| 2016   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 11018.0                     | 2      | 3037.5                          | 2          | 14                  |
| 2016   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 10899.5                     | 14     | 840.0                           | 14         | 0                   |
| 2016   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 3135.0                      | 16     | 195.5                           | 16         | 0                   |
| 2017   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 3843.5                      | 16     | 692.0                           | 16         | 0                   |
| 2017   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  |                             | 0      |                                 | 0          | 16                  |
| 2017   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 7664.0                      | 16     | 2057.5                          | 16         | 0                   |
| 2017   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 3843.5                      | 16     | 692.0                           | 16         | 0                   |
| 2018   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 9531.0                      | 16     | 1774.5                          | 16         | 0                   |
| 2018   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  |                             | 0      |                                 | 0          | 16                  |
| 2018   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 15908.0                     | 16     | 5119.5                          | 16         | 0                   |
| 2018   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 9531.0                      | 16     | 1774.5                          | 16         | 0                   |
| 2019   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 11229.0                     | 16     | 635.0                           | 16         | 0                   |
| 2019   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  |                             | 0      |                                 | 0          | 16                  |
| 2019   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 14379.0                     | 16     | 1929.5                          | 16         | 0                   |
| 2019   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 11229.0                     | 16     | 635.0                           | 16         | 0                   |
| 2020   | serial_monthly | 5-45        | 8          | 0          | 7          | 87.5         | 7                   | 7                  | 8036.5                      | 16     | 1666.5                          | 16         | 0                   |
| 2020   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 22483.5                     | 4      | 713.0                           | 4          | 12                  |
| 2020   | serial_monthly | 15-30       | 8          | 0          | 7          | 87.5         | 7                   | 7                  | 10974.5                     | 16     | 2241.0                          | 16         | 0                   |
| 2020   | serial_monthly | 31-45       | 8          | 0          | 7          | 87.5         | 7                   | 7                  | 8036.5                      | 16     | 1666.5                          | 16         | 0                   |
| 2021   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 4691.5                      | 16     | 360.5                           | 16         | 0                   |
| 2021   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 22451.5                     | 2      | 1872.0                          | 2          | 14                  |
| 2021   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 15109.0                     | 16     | 1254.0                          | 16         | 0                   |
| 2021   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 4691.5                      | 16     | 360.5                           | 16         | 0                   |
| 2022   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 2064.5                      | 16     | 398.5                           | 16         | 0                   |
| 2022   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  |                             | 0      |                                 | 0          | 16                  |
| 2022   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 13242.5                     | 16     | 3146.5                          | 16         | 0                   |
| 2022   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 2064.5                      | 16     | 398.5                           | 16         | 0                   |
| 2023   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 5100.5                      | 16     | 695.0                           | 16         | 0                   |
| 2023   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  |                             | 0      |                                 | 0          | 16                  |
| 2023   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 8774.0                      | 16     | 2015.5                          | 16         | 0                   |
| 2023   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 5100.5                      | 16     | 695.0                           | 16         | 0                   |
| 2024   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 3237.0                      | 16     | 543.5                           | 16         | 0                   |
| 2024   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  |                             | 0      |                                 | 0          | 16                  |
| 2024   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 7382.0                      | 16     | 949.0                           | 16         | 0                   |
| 2024   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 3237.0                      | 16     | 543.5                           | 16         | 0                   |
| 2025   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 8721.0                      | 16     | 1564.0                          | 16         | 0                   |
| 2025   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  |                             | 0      |                                 | 0          | 16                  |
| 2025   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 12049.5                     | 16     | 2106.5                          | 16         | 0                   |
| 2025   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 8721.0                      | 16     | 1564.0                          | 16         | 0                   |
| 2026   | serial_monthly | 5-45        | 7          | 1          | 7          | 100.0        | 7                   | 7                  | 12180.0                     | 14     | 1755.5                          | 14         | 0                   |
| 2026   | serial_monthly | 5-14        | 7          | 0          | 7          | 100.0        | 7                   | 7                  |                             | 0      |                                 | 0          | 14                  |
| 2026   | serial_monthly | 15-30       | 7          | 1          | 7          | 100.0        | 7                   | 7                  | 17926.5                     | 14     | 3538.0                          | 14         | 0                   |
| 2026   | serial_monthly | 31-45       | 7          | 1          | 7          | 100.0        | 7                   | 7                  | 12180.0                     | 14     | 1755.5                          | 14         | 0                   |
| 2017   | wednesday      | 5-45        | 27         | 0          | 21         | 77.8         | 21                  | 21                 |                             | 0      |                                 | 0          | 2                   |
| 2017   | wednesday      | 5-14        | 27         | 0          | 21         | 77.8         | 21                  | 21                 |                             | 0      |                                 | 0          | 2                   |
| 2017   | wednesday      | 15-30       | 2          | 0          | 1          | 50.0         | 1                   | 1                  |                             | 0      |                                 | 0          | 0                   |
| 2018   | wednesday      | 5-45        | 48         | 0          | 48         | 100.0        | 48                  | 48                 |                             | 0      |                                 | 0          | 2                   |
| 2018   | wednesday      | 5-14        | 48         | 0          | 48         | 100.0        | 48                  | 48                 |                             | 0      |                                 | 0          | 2                   |
| 2019   | wednesday      | 5-45        | 49         | 0          | 48         | 98.0         | 48                  | 48                 | 196.5                       | 4      | 196.5                           | 4          | 4                   |
| 2019   | wednesday      | 5-14        | 49         | 0          | 48         | 98.0         | 48                  | 48                 | 196.5                       | 4      | 196.5                           | 4          | 4                   |
| 2020   | wednesday      | 5-45        | 47         | 0          | 42         | 89.4         | 42                  | 42                 |                             | 0      |                                 | 0          | 4                   |
| 2020   | wednesday      | 5-14        | 47         | 0          | 42         | 89.4         | 42                  | 42                 |                             | 0      |                                 | 0          | 4                   |
| 2021   | wednesday      | 5-45        | 48         | 0          | 47         | 97.9         | 47                  | 47                 | 600.0                       | 2      | 600.0                           | 2          | 2                   |
| 2021   | wednesday      | 5-14        | 48         | 0          | 47         | 97.9         | 47                  | 47                 | 600.0                       | 2      | 600.0                           | 2          | 2                   |
| 2022   | wednesday      | 5-45        | 48         | 0          | 46         | 95.8         | 46                  | 46                 | 100.0                       | 3      | 100.0                           | 3          | 2                   |
| 2022   | wednesday      | 5-14        | 48         | 0          | 46         | 95.8         | 46                  | 46                 | 100.0                       | 3      | 100.0                           | 3          | 2                   |
| 2023   | wednesday      | 5-45        | 48         | 0          | 48         | 100.0        | 48                  | 48                 | 149.0                       | 2      | 149.0                           | 2          | 2                   |
| 2023   | wednesday      | 5-14        | 48         | 0          | 48         | 100.0        | 48                  | 48                 | 149.0                       | 2      | 149.0                           | 2          | 2                   |
| 2024   | wednesday      | 5-45        | 49         | 0          | 49         | 100.0        | 49                  | 49                 | 159.5                       | 6      | 159.5                           | 6          | 4                   |
| 2024   | wednesday      | 5-14        | 49         | 0          | 49         | 100.0        | 49                  | 49                 | 159.5                       | 6      | 159.5                           | 6          | 4                   |
| 2025   | wednesday      | 5-45        | 47         | 0          | 44         | 93.6         | 44                  | 44                 |                             | 0      |                                 | 0          | 4                   |
| 2025   | wednesday      | 5-14        | 47         | 0          | 44         | 93.6         | 44                  | 44                 |                             | 0      |                                 | 0          | 4                   |
| 2026   | wednesday      | 5-45        | 44         | 2          | 44         | 100.0        | 44                  | 44                 | 100.0                       | 5      | 200.0                           | 5          | 4                   |
| 2026   | wednesday      | 5-14        | 44         | 2          | 44         | 100.0        | 44                  | 44                 | 100.0                       | 5      | 200.0                           | 5          | 4                   |

### ZN

| Year   | Family         | Entry DTE   | Eligible   | Censored   | Complete   | Complete %   | No flagged theory   | With daily delta   | OI median (Mon-Thu entry)   | OI n   | Volume median (Mon-Thu entry)   | Volume n   | Friday-entry legs   |
|:-------|:---------------|:------------|:-----------|:-----------|:-----------|:-------------|:--------------------|:-------------------|:----------------------------|:-------|:--------------------------------|:-----------|:--------------------|
| 2011   | friday         | 5-45        | 26         | 0          | 23         | 88.5         | 24                  | 24                 | 295.0                       | 3      | 295.0                           | 3          | 2                   |
| 2011   | friday         | 5-14        | 26         | 0          | 24         | 92.3         | 25                  | 25                 |                             | 0      |                                 | 0          | 48                  |
| 2011   | friday         | 15-30       | 24         | 0          | 22         | 91.7         | 23                  | 23                 | 295.0                       | 3      | 295.0                           | 3          | 0                   |
| 2011   | friday         | 31-45       | 2          | 0          | 1          | 50.0         | 1                   | 1                  |                             | 0      |                                 | 0          | 0                   |
| 2012   | friday         | 5-45        | 27         | 0          | 25         | 92.6         | 25                  | 25                 | 50.0                        | 2      | 50.0                            | 2          | 0                   |
| 2012   | friday         | 5-14        | 27         | 0          | 27         | 100.0        | 27                  | 27                 |                             | 0      |                                 | 0          | 54                  |
| 2012   | friday         | 15-30       | 27         | 0          | 25         | 92.6         | 25                  | 25                 | 50.0                        | 2      | 50.0                            | 2          | 0                   |
| 2013   | friday         | 5-45        | 26         | 0          | 23         | 88.5         | 25                  | 25                 | 200.0                       | 5      | 200.0                           | 5          | 0                   |
| 2013   | friday         | 5-14        | 26         | 0          | 23         | 88.5         | 25                  | 25                 | 387.0                       | 2      | 12.5                            | 2          | 50                  |
| 2013   | friday         | 15-30       | 26         | 0          | 23         | 88.5         | 25                  | 25                 | 200.0                       | 5      | 200.0                           | 5          | 0                   |
| 2014   | friday         | 5-45        | 28         | 0          | 20         | 71.4         | 20                  | 20                 | 250.0                       | 34     | 250.0                           | 34         | 0                   |
| 2014   | friday         | 5-14        | 28         | 0          | 24         | 85.7         | 24                  | 24                 | 586.0                       | 4      | 280.5                           | 4          | 52                  |
| 2014   | friday         | 15-30       | 28         | 0          | 20         | 71.4         | 20                  | 20                 | 250.0                       | 34     | 250.0                           | 34         | 0                   |
| 2015   | friday         | 5-45        | 28         | 0          | 28         | 100.0        | 28                  | 28                 | 175.0                       | 36     | 182.0                           | 36         | 0                   |
| 2015   | friday         | 5-14        | 28         | 0          | 28         | 100.0        | 28                  | 28                 | 364.5                       | 4      | 120.0                           | 4          | 52                  |
| 2015   | friday         | 15-30       | 28         | 0          | 28         | 100.0        | 28                  | 28                 | 175.0                       | 36     | 182.0                           | 36         | 0                   |
| 2016   | friday         | 5-45        | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 101.0                       | 27     | 131.0                           | 27         | 0                   |
| 2016   | friday         | 5-14        | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 3658.5                      | 4      | 2956.0                          | 4          | 48                  |
| 2016   | friday         | 15-30       | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 101.0                       | 27     | 131.0                           | 27         | 0                   |
| 2017   | friday         | 5-45        | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 100.0                       | 19     | 100.0                           | 19         | 0                   |
| 2017   | friday         | 5-14        | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 2341.0                      | 4      | 626.0                           | 4          | 48                  |
| 2017   | friday         | 15-30       | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 100.0                       | 19     | 100.0                           | 19         | 0                   |
| 2018   | friday         | 5-45        | 27         | 0          | 27         | 100.0        | 27                  | 27                 | 102.0                       | 15     | 102.0                           | 15         | 0                   |
| 2018   | friday         | 5-14        | 27         | 0          | 27         | 100.0        | 27                  | 27                 | 1078.5                      | 2      | 788.5                           | 2          | 52                  |
| 2018   | friday         | 15-30       | 27         | 0          | 27         | 100.0        | 27                  | 27                 | 102.0                       | 15     | 102.0                           | 15         | 0                   |
| 2019   | friday         | 5-45        | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 150.0                       | 20     | 150.0                           | 20         | 0                   |
| 2019   | friday         | 5-14        | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 3767.5                      | 2      | 151.0                           | 2          | 50                  |
| 2019   | friday         | 15-30       | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 150.0                       | 20     | 150.0                           | 20         | 0                   |
| 2020   | friday         | 5-45        | 28         | 0          | 24         | 85.7         | 24                  | 24                 | 198.0                       | 10     | 198.0                           | 10         | 0                   |
| 2020   | friday         | 5-14        | 28         | 0          | 26         | 92.9         | 26                  | 26                 | 1755.5                      | 4      | 1185.5                          | 4          | 50                  |
| 2020   | friday         | 15-30       | 28         | 0          | 24         | 85.7         | 24                  | 24                 | 198.0                       | 10     | 198.0                           | 10         | 0                   |
| 2021   | friday         | 5-45        | 25         | 0          | 25         | 100.0        | 25                  | 25                 | 96.0                        | 20     | 96.0                            | 20         | 0                   |
| 2021   | friday         | 5-14        | 25         | 0          | 25         | 100.0        | 25                  | 25                 | 2308.0                      | 2      | 531.0                           | 2          | 48                  |
| 2021   | friday         | 15-30       | 25         | 0          | 25         | 100.0        | 25                  | 25                 | 96.0                        | 20     | 96.0                            | 20         | 0                   |
| 2022   | friday         | 5-45        | 28         | 0          | 28         | 100.0        | 28                  | 28                 | 110.5                       | 10     | 110.5                           | 10         | 0                   |
| 2022   | friday         | 5-14        | 28         | 0          | 28         | 100.0        | 28                  | 28                 | 1844.0                      | 2      | 195.5                           | 2          | 54                  |
| 2022   | friday         | 15-30       | 28         | 0          | 28         | 100.0        | 28                  | 28                 | 110.5                       | 10     | 110.5                           | 10         | 0                   |
| 2023   | friday         | 5-45        | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 54.0                        | 22     | 59.5                            | 22         | 0                   |
| 2023   | friday         | 5-14        | 26         | 0          | 26         | 100.0        | 26                  | 26                 |                             | 0      |                                 | 0          | 52                  |
| 2023   | friday         | 15-30       | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 54.0                        | 22     | 59.5                            | 22         | 0                   |
| 2024   | friday         | 5-45        | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 44.0                        | 26     | 44.0                            | 26         | 0                   |
| 2024   | friday         | 5-14        | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 3040.0                      | 2      | 1635.0                          | 2          | 50                  |
| 2024   | friday         | 15-30       | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 44.0                        | 26     | 44.0                            | 26         | 0                   |
| 2025   | friday         | 5-45        | 28         | 0          | 28         | 100.0        | 28                  | 28                 | 100.0                       | 21     | 100.0                           | 21         | 0                   |
| 2025   | friday         | 5-14        | 28         | 0          | 28         | 100.0        | 28                  | 28                 | 1217.0                      | 2      | 710.5                           | 2          | 54                  |
| 2025   | friday         | 15-30       | 28         | 0          | 28         | 100.0        | 28                  | 28                 | 100.0                       | 21     | 100.0                           | 21         | 0                   |
| 2026   | friday         | 5-45        | 25         | 2          | 25         | 100.0        | 25                  | 25                 | 193.0                       | 35     | 193.0                           | 35         | 0                   |
| 2026   | friday         | 5-14        | 25         | 2          | 25         | 100.0        | 25                  | 25                 | 6313.5                      | 2      | 4614.0                          | 2          | 48                  |
| 2026   | friday         | 15-30       | 25         | 2          | 25         | 100.0        | 25                  | 25                 | 193.0                       | 35     | 193.0                           | 35         | 0                   |
| 2010   | quarterly      | 5-45        | 2          | 0          | 2          | 100.0        | 2                   | 2                  | 15329.0                     | 4      | 2132.5                          | 4          | 0                   |
| 2010   | quarterly      | 5-14        | 2          | 0          | 2          | 100.0        | 2                   | 2                  |                             | 0      |                                 | 0          | 4                   |
| 2010   | quarterly      | 15-30       | 2          | 0          | 2          | 100.0        | 2                   | 2                  | 61474.0                     | 4      | 7425.0                          | 4          | 0                   |
| 2010   | quarterly      | 31-45       | 2          | 0          | 2          | 100.0        | 2                   | 2                  | 15329.0                     | 4      | 2132.5                          | 4          | 0                   |
| 2011   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 17794.0                     | 8      | 4301.5                          | 8          | 0                   |
| 2011   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |                             | 0      |                                 | 0          | 8                   |
| 2011   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 31870.0                     | 8      | 2899.0                          | 8          | 0                   |
| 2011   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 17794.0                     | 8      | 4301.5                          | 8          | 0                   |
| 2012   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 16701.0                     | 8      | 2922.5                          | 8          | 0                   |
| 2012   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |                             | 0      |                                 | 0          | 8                   |
| 2012   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 36031.5                     | 8      | 9529.0                          | 8          | 0                   |
| 2012   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 16701.0                     | 8      | 2922.5                          | 8          | 0                   |
| 2013   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 29546.5                     | 8      | 10768.0                         | 8          | 0                   |
| 2013   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |                             | 0      |                                 | 0          | 8                   |
| 2013   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 38000.0                     | 8      | 11058.0                         | 8          | 0                   |
| 2013   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 29546.5                     | 8      | 10768.0                         | 8          | 0                   |
| 2014   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 42090.5                     | 8      | 4482.5                          | 8          | 0                   |
| 2014   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |                             | 0      |                                 | 0          | 8                   |
| 2014   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 52418.0                     | 8      | 8409.5                          | 8          | 0                   |
| 2014   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 42090.5                     | 8      | 4482.5                          | 8          | 0                   |
| 2015   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 25283.5                     | 8      | 5571.5                          | 8          | 0                   |
| 2015   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |                             | 0      |                                 | 0          | 8                   |
| 2015   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 34257.0                     | 8      | 7780.0                          | 8          | 0                   |
| 2015   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 25283.5                     | 8      | 5571.5                          | 8          | 0                   |
| 2016   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 21169.0                     | 8      | 5741.0                          | 8          | 0                   |
| 2016   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |                             | 0      |                                 | 0          | 8                   |
| 2016   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 39862.0                     | 8      | 12796.5                         | 8          | 0                   |
| 2016   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 21169.0                     | 8      | 5741.0                          | 8          | 0                   |
| 2017   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 31405.0                     | 8      | 8701.0                          | 8          | 0                   |
| 2017   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |                             | 0      |                                 | 0          | 8                   |
| 2017   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 49449.0                     | 8      | 16651.0                         | 8          | 0                   |
| 2017   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 31405.0                     | 8      | 8701.0                          | 8          | 0                   |
| 2018   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 38839.5                     | 8      | 13702.0                         | 8          | 0                   |
| 2018   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |                             | 0      |                                 | 0          | 8                   |
| 2018   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 59908.5                     | 8      | 26781.0                         | 8          | 0                   |
| 2018   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 38839.5                     | 8      | 13702.0                         | 8          | 0                   |
| 2019   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 31308.5                     | 8      | 5278.5                          | 8          | 0                   |
| 2019   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |                             | 0      |                                 | 0          | 8                   |
| 2019   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 52147.5                     | 8      | 12556.5                         | 8          | 0                   |
| 2019   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 31308.5                     | 8      | 5278.5                          | 8          | 0                   |
| 2020   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 35502.0                     | 8      | 5461.0                          | 8          | 0                   |
| 2020   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |                             | 0      |                                 | 0          | 8                   |
| 2020   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 39940.0                     | 8      | 10104.5                         | 8          | 0                   |
| 2020   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 35502.0                     | 8      | 5461.0                          | 8          | 0                   |
| 2021   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 43498.5                     | 8      | 11030.0                         | 8          | 0                   |
| 2021   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |                             | 0      |                                 | 0          | 8                   |
| 2021   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 31412.0                     | 8      | 8794.5                          | 8          | 0                   |
| 2021   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 43498.5                     | 8      | 11030.0                         | 8          | 0                   |
| 2022   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 20098.5                     | 8      | 8883.5                          | 8          | 0                   |
| 2022   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |                             | 0      |                                 | 0          | 8                   |
| 2022   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 32465.0                     | 8      | 13896.5                         | 8          | 0                   |
| 2022   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 20098.5                     | 8      | 8883.5                          | 8          | 0                   |
| 2023   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 21170.0                     | 8      | 6898.0                          | 8          | 0                   |
| 2023   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |                             | 0      |                                 | 0          | 8                   |
| 2023   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 25991.5                     | 8      | 4482.5                          | 8          | 0                   |
| 2023   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 21170.0                     | 8      | 6898.0                          | 8          | 0                   |
| 2024   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 22342.5                     | 8      | 7370.5                          | 8          | 0                   |
| 2024   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |                             | 0      |                                 | 0          | 8                   |
| 2024   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 38161.5                     | 8      | 9037.0                          | 8          | 0                   |
| 2024   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 22342.5                     | 8      | 7370.5                          | 8          | 0                   |
| 2025   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 39360.5                     | 8      | 16437.5                         | 8          | 0                   |
| 2025   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |                             | 0      |                                 | 0          | 8                   |
| 2025   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 68130.0                     | 8      | 17984.5                         | 8          | 0                   |
| 2025   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 39360.5                     | 8      | 16437.5                         | 8          | 0                   |
| 2026   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 52784.0                     | 8      | 16270.5                         | 8          | 0                   |
| 2026   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |                             | 0      |                                 | 0          | 8                   |
| 2026   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 76242.5                     | 8      | 27983.5                         | 8          | 0                   |
| 2026   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 52784.0                     | 8      | 16270.5                         | 8          | 0                   |
| 2010   | serial_monthly | 5-45        | 4          | 1          | 4          | 100.0        | 4                   | 4                  | 4067.5                      | 8      | 1336.5                          | 8          | 0                   |
| 2010   | serial_monthly | 5-14        | 5          | 0          | 5          | 100.0        | 5                   | 5                  | 11396.0                     | 2      | 4093.0                          | 2          | 8                   |
| 2010   | serial_monthly | 15-30       | 4          | 1          | 4          | 100.0        | 4                   | 4                  | 5652.5                      | 8      | 2872.5                          | 8          | 0                   |
| 2010   | serial_monthly | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 4067.5                      | 8      | 1336.5                          | 8          | 0                   |
| 2011   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 4001.5                      | 16     | 1040.5                          | 16         | 0                   |
| 2011   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 24211.5                     | 2      | 4908.5                          | 2          | 14                  |
| 2011   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 13674.5                     | 14     | 4181.0                          | 14         | 0                   |
| 2011   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 4001.5                      | 16     | 1040.5                          | 16         | 0                   |
| 2012   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 6358.5                      | 16     | 1152.5                          | 16         | 0                   |
| 2012   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  |                             | 0      |                                 | 0          | 16                  |
| 2012   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 18115.0                     | 14     | 3487.5                          | 14         | 0                   |
| 2012   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 6358.5                      | 16     | 1152.5                          | 16         | 0                   |
| 2013   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 13126.5                     | 16     | 2736.5                          | 16         | 0                   |
| 2013   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  |                             | 0      |                                 | 0          | 16                  |
| 2013   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 22942.0                     | 14     | 6705.5                          | 14         | 0                   |
| 2013   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 13126.5                     | 16     | 2736.5                          | 16         | 0                   |
| 2014   | serial_monthly | 5-45        | 8          | 0          | 2          | 25.0         | 2                   | 2                  | 14087.5                     | 14     | 4561.0                          | 14         | 0                   |
| 2014   | serial_monthly | 5-14        | 8          | 0          | 5          | 62.5         | 5                   | 5                  |                             | 0      |                                 | 0          | 16                  |
| 2014   | serial_monthly | 15-30       | 8          | 0          | 4          | 50.0         | 4                   | 4                  | 40638.5                     | 12     | 6374.5                          | 12         | 0                   |
| 2014   | serial_monthly | 31-45       | 8          | 0          | 2          | 25.0         | 2                   | 2                  | 14087.5                     | 14     | 4561.0                          | 14         | 0                   |
| 2015   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 11697.5                     | 16     | 4635.5                          | 16         | 0                   |
| 2015   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 32337.5                     | 2      | 7612.5                          | 2          | 14                  |
| 2015   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 28696.5                     | 14     | 8867.5                          | 14         | 0                   |
| 2015   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 11697.5                     | 16     | 4635.5                          | 16         | 0                   |
| 2016   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 11981.0                     | 16     | 4193.0                          | 16         | 0                   |
| 2016   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 627.5                       | 2      | 454.0                           | 2          | 14                  |
| 2016   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 26232.5                     | 14     | 5979.0                          | 14         | 0                   |
| 2016   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 11981.0                     | 16     | 4193.0                          | 16         | 0                   |
| 2017   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 17252.5                     | 16     | 3742.5                          | 16         | 0                   |
| 2017   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  |                             | 0      |                                 | 0          | 16                  |
| 2017   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 24608.5                     | 16     | 8693.5                          | 16         | 0                   |
| 2017   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 17252.5                     | 16     | 3742.5                          | 16         | 0                   |
| 2018   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 19510.0                     | 16     | 5635.0                          | 16         | 0                   |
| 2018   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  |                             | 0      |                                 | 0          | 16                  |
| 2018   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 35677.5                     | 16     | 16719.0                         | 16         | 0                   |
| 2018   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 19510.0                     | 16     | 5635.0                          | 16         | 0                   |
| 2019   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 21901.0                     | 16     | 10021.5                         | 16         | 0                   |
| 2019   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  |                             | 0      |                                 | 0          | 16                  |
| 2019   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 45100.5                     | 16     | 8080.5                          | 16         | 0                   |
| 2019   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 21901.0                     | 16     | 10021.5                         | 16         | 0                   |
| 2020   | serial_monthly | 5-45        | 8          | 0          | 7          | 87.5         | 7                   | 7                  | 19017.0                     | 16     | 4239.0                          | 16         | 0                   |
| 2020   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 49257.0                     | 4      | 2098.5                          | 4          | 12                  |
| 2020   | serial_monthly | 15-30       | 8          | 0          | 7          | 87.5         | 7                   | 7                  | 12508.0                     | 16     | 2981.0                          | 16         | 0                   |
| 2020   | serial_monthly | 31-45       | 8          | 0          | 7          | 87.5         | 7                   | 7                  | 19017.0                     | 16     | 4239.0                          | 16         | 0                   |
| 2021   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 14219.0                     | 16     | 4333.5                          | 16         | 0                   |
| 2021   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 39493.5                     | 2      | 4581.0                          | 2          | 14                  |
| 2021   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 34899.5                     | 16     | 10366.0                         | 16         | 0                   |
| 2021   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 14219.0                     | 16     | 4333.5                          | 16         | 0                   |
| 2022   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 11095.5                     | 16     | 4786.0                          | 16         | 0                   |
| 2022   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  |                             | 0      |                                 | 0          | 16                  |
| 2022   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 23389.5                     | 16     | 11133.5                         | 16         | 0                   |
| 2022   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 11095.5                     | 16     | 4786.0                          | 16         | 0                   |
| 2023   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 8291.5                      | 16     | 4653.0                          | 16         | 0                   |
| 2023   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  |                             | 0      |                                 | 0          | 16                  |
| 2023   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 17184.5                     | 16     | 6040.5                          | 16         | 0                   |
| 2023   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 8291.5                      | 16     | 4653.0                          | 16         | 0                   |
| 2024   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 13776.5                     | 16     | 5036.0                          | 16         | 0                   |
| 2024   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  |                             | 0      |                                 | 0          | 16                  |
| 2024   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 25251.0                     | 16     | 6594.0                          | 16         | 0                   |
| 2024   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 13776.5                     | 16     | 5036.0                          | 16         | 0                   |
| 2025   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 25312.0                     | 16     | 7170.5                          | 16         | 0                   |
| 2025   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  |                             | 0      |                                 | 0          | 16                  |
| 2025   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 34353.0                     | 16     | 9170.5                          | 16         | 0                   |
| 2025   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 25312.0                     | 16     | 7170.5                          | 16         | 0                   |
| 2026   | serial_monthly | 5-45        | 7          | 1          | 7          | 100.0        | 7                   | 7                  | 43424.0                     | 14     | 16371.0                         | 14         | 0                   |
| 2026   | serial_monthly | 5-14        | 7          | 0          | 7          | 100.0        | 7                   | 7                  |                             | 0      |                                 | 0          | 14                  |
| 2026   | serial_monthly | 15-30       | 7          | 1          | 7          | 100.0        | 7                   | 7                  | 66358.0                     | 14     | 17062.0                         | 14         | 0                   |
| 2026   | serial_monthly | 31-45       | 7          | 1          | 7          | 100.0        | 7                   | 7                  | 43424.0                     | 14     | 16371.0                         | 14         | 0                   |
| 2017   | wednesday      | 5-45        | 27         | 0          | 24         | 88.9         | 24                  | 24                 | 50.0                        | 2      | 50.0                            | 2          | 2                   |
| 2017   | wednesday      | 5-14        | 27         | 0          | 24         | 88.9         | 24                  | 24                 | 100.0                       | 4      | 100.0                           | 4          | 2                   |
| 2017   | wednesday      | 15-30       | 2          | 0          | 1          | 50.0         | 1                   | 1                  |                             | 0      |                                 | 0          | 0                   |
| 2018   | wednesday      | 5-45        | 48         | 0          | 47         | 97.9         | 46                  | 46                 | 100.0                       | 11     | 100.0                           | 11         | 2                   |
| 2018   | wednesday      | 5-14        | 48         | 0          | 47         | 97.9         | 46                  | 46                 | 100.0                       | 11     | 100.0                           | 11         | 2                   |
| 2019   | wednesday      | 5-45        | 49         | 0          | 48         | 98.0         | 47                  | 47                 | 100.0                       | 6      | 100.0                           | 6          | 4                   |
| 2019   | wednesday      | 5-14        | 49         | 0          | 48         | 98.0         | 47                  | 47                 | 100.0                       | 6      | 100.0                           | 6          | 4                   |
| 2020   | wednesday      | 5-45        | 47         | 0          | 44         | 93.6         | 44                  | 44                 | 1.0                         | 1      | 1.0                             | 1          | 4                   |
| 2020   | wednesday      | 5-14        | 47         | 0          | 44         | 93.6         | 44                  | 44                 | 1.0                         | 1      | 1.0                             | 1          | 4                   |
| 2021   | wednesday      | 5-45        | 48         | 0          | 47         | 97.9         | 47                  | 47                 | 25.0                        | 5      | 25.0                            | 5          | 2                   |
| 2021   | wednesday      | 5-14        | 48         | 0          | 47         | 97.9         | 47                  | 47                 | 25.0                        | 5      | 25.0                            | 5          | 2                   |
| 2022   | wednesday      | 5-45        | 48         | 0          | 48         | 100.0        | 48                  | 48                 | 50.0                        | 3      | 50.0                            | 3          | 2                   |
| 2022   | wednesday      | 5-14        | 48         | 0          | 48         | 100.0        | 48                  | 48                 | 50.0                        | 3      | 50.0                            | 3          | 2                   |
| 2023   | wednesday      | 5-45        | 48         | 0          | 47         | 97.9         | 47                  | 47                 | 100.0                       | 13     | 100.0                           | 13         | 2                   |
| 2023   | wednesday      | 5-14        | 48         | 0          | 47         | 97.9         | 47                  | 47                 | 100.0                       | 13     | 100.0                           | 13         | 2                   |
| 2024   | wednesday      | 5-45        | 49         | 0          | 48         | 98.0         | 48                  | 48                 | 96.0                        | 17     | 96.0                            | 17         | 4                   |
| 2024   | wednesday      | 5-14        | 49         | 0          | 48         | 98.0         | 48                  | 48                 | 96.0                        | 17     | 96.0                            | 17         | 4                   |
| 2025   | wednesday      | 5-45        | 47         | 0          | 47         | 100.0        | 47                  | 47                 | 78.0                        | 9      | 78.0                            | 9          | 4                   |
| 2025   | wednesday      | 5-14        | 47         | 0          | 47         | 100.0        | 47                  | 47                 | 78.0                        | 9      | 78.0                            | 9          | 4                   |
| 2026   | wednesday      | 5-45        | 44         | 2          | 44         | 100.0        | 44                  | 44                 | 90.0                        | 5      | 90.0                            | 5          | 4                   |
| 2026   | wednesday      | 5-14        | 44         | 2          | 44         | 100.0        | 44                  | 44                 | 90.0                        | 5      | 90.0                            | 5          | 4                   |

## Session gaps and early closes

| Root   | Year   | Expected settlement dates   | Shortened with settlements   | Shortened without settlements   | Missing futures date   | Missing futures dates   |
|:-------|:-------|:----------------------------|:-----------------------------|:--------------------------------|:-----------------------|:------------------------|
| ZB     | 2010   | 146                         | 2                            | 3                               | 0                      |                         |
| ZB     | 2011   | 252                         | 1                            | 6                               | 0                      |                         |
| ZB     | 2012   | 253                         | 4                            | 5                               | 0                      |                         |
| ZB     | 2013   | 252                         | 2                            | 0                               | 0                      |                         |
| ZB     | 2014   | 251                         | 2                            | 4                               | 0                      |                         |
| ZB     | 2015   | 253                         | 3                            | 6                               | 0                      |                         |
| ZB     | 2016   | 252                         | 1                            | 6                               | 0                      |                         |
| ZB     | 2017   | 251                         | 1                            | 6                               | 0                      |                         |
| ZB     | 2018   | 252                         | 2                            | 6                               | 0                      |                         |
| ZB     | 2019   | 252                         | 2                            | 6                               | 0                      |                         |
| ZB     | 2020   | 252                         | 2                            | 7                               | 1                      | 2020-02-27              |
| ZB     | 2021   | 253                         | 2                            | 6                               | 0                      |                         |
| ZB     | 2022   | 251                         | 1                            | 7                               | 0                      |                         |
| ZB     | 2023   | 251                         | 2                            | 7                               | 0                      |                         |
| ZB     | 2024   | 252                         | 2                            | 7                               | 0                      |                         |
| ZB     | 2025   | 251                         | 3                            | 7                               | 0                      |                         |
| ZB     | 2026   | 229                         | 2                            | 8                               | 0                      |                         |
| ZF     | 2010   | 146                         | 2                            | 3                               | 0                      |                         |
| ZF     | 2011   | 252                         | 1                            | 6                               | 0                      |                         |
| ZF     | 2012   | 253                         | 4                            | 5                               | 0                      |                         |
| ZF     | 2013   | 252                         | 2                            | 0                               | 0                      |                         |
| ZF     | 2014   | 251                         | 2                            | 4                               | 0                      |                         |
| ZF     | 2015   | 253                         | 3                            | 6                               | 0                      |                         |
| ZF     | 2016   | 252                         | 1                            | 6                               | 0                      |                         |
| ZF     | 2017   | 251                         | 1                            | 6                               | 0                      |                         |
| ZF     | 2018   | 252                         | 2                            | 6                               | 0                      |                         |
| ZF     | 2019   | 252                         | 2                            | 6                               | 0                      |                         |
| ZF     | 2020   | 252                         | 2                            | 7                               | 1                      | 2020-02-27              |
| ZF     | 2021   | 253                         | 2                            | 6                               | 0                      |                         |
| ZF     | 2022   | 251                         | 1                            | 7                               | 0                      |                         |
| ZF     | 2023   | 251                         | 2                            | 7                               | 0                      |                         |
| ZF     | 2024   | 252                         | 2                            | 7                               | 0                      |                         |
| ZF     | 2025   | 251                         | 3                            | 7                               | 0                      |                         |
| ZF     | 2026   | 229                         | 2                            | 8                               | 0                      |                         |
| ZN     | 2010   | 146                         | 2                            | 3                               | 0                      |                         |
| ZN     | 2011   | 252                         | 1                            | 6                               | 0                      |                         |
| ZN     | 2012   | 253                         | 4                            | 5                               | 0                      |                         |
| ZN     | 2013   | 252                         | 2                            | 0                               | 0                      |                         |
| ZN     | 2014   | 251                         | 2                            | 4                               | 0                      |                         |
| ZN     | 2015   | 253                         | 3                            | 6                               | 0                      |                         |
| ZN     | 2016   | 252                         | 1                            | 6                               | 0                      |                         |
| ZN     | 2017   | 251                         | 1                            | 6                               | 0                      |                         |
| ZN     | 2018   | 252                         | 2                            | 6                               | 0                      |                         |
| ZN     | 2019   | 252                         | 2                            | 6                               | 0                      |                         |
| ZN     | 2020   | 252                         | 2                            | 7                               | 1                      | 2020-02-27              |
| ZN     | 2021   | 253                         | 2                            | 6                               | 0                      |                         |
| ZN     | 2022   | 251                         | 1                            | 7                               | 0                      |                         |
| ZN     | 2023   | 251                         | 2                            | 7                               | 0                      |                         |
| ZN     | 2024   | 252                         | 2                            | 7                               | 0                      |                         |
| ZN     | 2025   | 251                         | 3                            | 7                               | 0                      |                         |
| ZN     | 2026   | 229                         | 2                            | 8                               | 0                      |                         |

## Friday coverage

| Root   | Year   | Friday sessions   | Weekly expiry that week   | Standard expiry only   | Neither   | Dates with neither                                                                                                                                                                 |
|:-------|:-------|:------------------|:--------------------------|:-----------------------|:----------|:-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| ZB     | 2011   | 47                | 25                        | 10                     | 12        | 2011-03-18, 2011-04-15, 2011-04-29, 2011-06-17, 2011-07-15, 2011-07-29, 2011-08-19, 2011-09-16, 2011-09-30, 2011-11-18, 2011-12-16, 2011-12-30                                     |
| ZB     | 2012   | 52                | 27                        | 12                     | 13        | 2012-01-20, 2012-02-17, 2012-03-16, 2012-03-30, 2012-05-18, 2012-06-15, 2012-06-29, 2012-07-20, 2012-08-17, 2012-08-31, 2012-10-19, 2012-11-16, 2012-11-30                         |
| ZB     | 2013   | 51                | 26                        | 12                     | 13        | 2013-01-18, 2013-02-15, 2013-03-15, 2013-04-19, 2013-05-17, 2013-05-31, 2013-07-19, 2013-08-16, 2013-08-30, 2013-10-18, 2013-11-15, 2013-11-29, 2013-12-20                         |
| ZB     | 2014   | 49                | 26                        | 12                     | 11        | 2014-01-17, 2014-01-31, 2014-05-16, 2014-05-30, 2014-07-18, 2014-08-15, 2014-08-29, 2014-09-19, 2014-10-17, 2014-10-31, 2014-12-19                                                 |
| ZB     | 2015   | 50                | 26                        | 11                     | 13        | 2015-01-16, 2015-01-30, 2015-03-20, 2015-04-17, 2015-05-15, 2015-05-29, 2015-06-19, 2015-07-17, 2015-07-31, 2015-09-18, 2015-10-16, 2015-10-30, 2015-12-18                         |
| ZB     | 2016   | 51                | 26                        | 11                     | 14        | 2016-01-15, 2016-01-29, 2016-03-18, 2016-04-15, 2016-04-29, 2016-06-17, 2016-07-15, 2016-07-29, 2016-08-19, 2016-09-16, 2016-09-30, 2016-11-18, 2016-12-16, 2016-12-30             |
| ZB     | 2017   | 51                | 25                        | 12                     | 14        | 2017-01-20, 2017-02-17, 2017-03-17, 2017-03-31, 2017-05-19, 2017-06-16, 2017-06-30, 2017-08-18, 2017-09-15, 2017-09-29, 2017-10-20, 2017-11-17, 2017-12-15, 2017-12-29             |
| ZB     | 2018   | 51                | 27                        | 12                     | 12        | 2018-01-19, 2018-02-16, 2018-03-16, 2018-05-18, 2018-06-15, 2018-06-29, 2018-07-20, 2018-08-17, 2018-08-31, 2018-10-19, 2018-11-16, 2018-11-30                                     |
| ZB     | 2019   | 51                | 26                        | 12                     | 13        | 2019-01-18, 2019-02-15, 2019-03-15, 2019-03-29, 2019-05-17, 2019-05-31, 2019-07-19, 2019-08-16, 2019-08-30, 2019-10-18, 2019-11-15, 2019-11-29, 2019-12-20                         |
| ZB     | 2020   | 49                | 25                        | 11                     | 13        | 2020-01-17, 2020-01-31, 2020-03-20, 2020-04-17, 2020-05-15, 2020-05-29, 2020-06-19, 2020-07-17, 2020-07-31, 2020-09-18, 2020-10-16, 2020-10-30, 2020-12-18                         |
| ZB     | 2021   | 51                | 25                        | 11                     | 15        | 2021-01-15, 2021-01-29, 2021-03-19, 2021-04-16, 2021-04-30, 2021-06-18, 2021-07-16, 2021-07-30, 2021-08-20, 2021-09-17, 2021-10-15, 2021-10-29, 2021-11-19, 2021-12-17, 2021-12-31 |
| ZB     | 2022   | 51                | 28                        | 12                     | 11        | 2022-03-18, 2022-04-29, 2022-06-17, 2022-07-15, 2022-07-29, 2022-08-19, 2022-09-16, 2022-09-30, 2022-11-18, 2022-12-16, 2022-12-30                                                 |
| ZB     | 2023   | 52                | 26                        | 12                     | 14        | 2023-01-20, 2023-02-17, 2023-03-17, 2023-03-31, 2023-05-19, 2023-06-16, 2023-06-30, 2023-08-18, 2023-09-15, 2023-09-29, 2023-10-20, 2023-11-17, 2023-12-15, 2023-12-29             |
| ZB     | 2024   | 51                | 26                        | 12                     | 13        | 2024-01-19, 2024-02-16, 2024-03-15, 2024-04-19, 2024-05-17, 2024-05-31, 2024-07-19, 2024-08-16, 2024-08-30, 2024-10-18, 2024-11-15, 2024-11-29, 2024-12-20                         |
| ZB     | 2025   | 50                | 27                        | 12                     | 11        | 2025-01-17, 2025-01-31, 2025-05-16, 2025-05-30, 2025-07-18, 2025-08-15, 2025-08-29, 2025-09-19, 2025-10-17, 2025-10-31, 2025-12-19                                                 |
| ZB     | 2026   | 46                | 24                        | 11                     | 11        | 2026-01-16, 2026-01-30, 2026-03-20, 2026-04-17, 2026-05-15, 2026-05-29, 2026-07-17, 2026-07-31, 2026-09-18, 2026-10-16, 2026-10-30                                                 |
| ZF     | 2011   | 47                | 25                        | 10                     | 12        | 2011-03-18, 2011-04-15, 2011-04-29, 2011-06-17, 2011-07-15, 2011-07-29, 2011-08-19, 2011-09-16, 2011-09-30, 2011-11-18, 2011-12-16, 2011-12-30                                     |
| ZF     | 2012   | 52                | 27                        | 12                     | 13        | 2012-01-20, 2012-02-17, 2012-03-16, 2012-03-30, 2012-05-18, 2012-06-15, 2012-06-29, 2012-07-20, 2012-08-17, 2012-08-31, 2012-10-19, 2012-11-16, 2012-11-30                         |
| ZF     | 2013   | 51                | 26                        | 12                     | 13        | 2013-01-18, 2013-02-15, 2013-03-15, 2013-04-19, 2013-05-17, 2013-05-31, 2013-07-19, 2013-08-16, 2013-08-30, 2013-10-18, 2013-11-15, 2013-11-29, 2013-12-20                         |
| ZF     | 2014   | 49                | 26                        | 12                     | 11        | 2014-01-17, 2014-01-31, 2014-05-16, 2014-05-30, 2014-07-18, 2014-08-15, 2014-08-29, 2014-09-19, 2014-10-17, 2014-10-31, 2014-12-19                                                 |
| ZF     | 2015   | 50                | 26                        | 11                     | 13        | 2015-01-16, 2015-01-30, 2015-03-20, 2015-04-17, 2015-05-15, 2015-05-29, 2015-06-19, 2015-07-17, 2015-07-31, 2015-09-18, 2015-10-16, 2015-10-30, 2015-12-18                         |
| ZF     | 2016   | 51                | 26                        | 11                     | 14        | 2016-01-15, 2016-01-29, 2016-03-18, 2016-04-15, 2016-04-29, 2016-06-17, 2016-07-15, 2016-07-29, 2016-08-19, 2016-09-16, 2016-09-30, 2016-11-18, 2016-12-16, 2016-12-30             |
| ZF     | 2017   | 51                | 25                        | 12                     | 14        | 2017-01-20, 2017-02-17, 2017-03-17, 2017-03-31, 2017-05-19, 2017-06-16, 2017-06-30, 2017-08-18, 2017-09-15, 2017-09-29, 2017-10-20, 2017-11-17, 2017-12-15, 2017-12-29             |
| ZF     | 2018   | 51                | 27                        | 12                     | 12        | 2018-01-19, 2018-02-16, 2018-03-16, 2018-05-18, 2018-06-15, 2018-06-29, 2018-07-20, 2018-08-17, 2018-08-31, 2018-10-19, 2018-11-16, 2018-11-30                                     |
| ZF     | 2019   | 51                | 26                        | 12                     | 13        | 2019-01-18, 2019-02-15, 2019-03-15, 2019-03-29, 2019-05-17, 2019-05-31, 2019-07-19, 2019-08-16, 2019-08-30, 2019-10-18, 2019-11-15, 2019-11-29, 2019-12-20                         |
| ZF     | 2020   | 49                | 25                        | 11                     | 13        | 2020-01-17, 2020-01-31, 2020-03-20, 2020-04-17, 2020-05-15, 2020-05-29, 2020-06-19, 2020-07-17, 2020-07-31, 2020-09-18, 2020-10-16, 2020-10-30, 2020-12-18                         |
| ZF     | 2021   | 51                | 25                        | 11                     | 15        | 2021-01-15, 2021-01-29, 2021-03-19, 2021-04-16, 2021-04-30, 2021-06-18, 2021-07-16, 2021-07-30, 2021-08-20, 2021-09-17, 2021-10-15, 2021-10-29, 2021-11-19, 2021-12-17, 2021-12-31 |
| ZF     | 2022   | 51                | 28                        | 12                     | 11        | 2022-03-18, 2022-04-29, 2022-06-17, 2022-07-15, 2022-07-29, 2022-08-19, 2022-09-16, 2022-09-30, 2022-11-18, 2022-12-16, 2022-12-30                                                 |
| ZF     | 2023   | 52                | 26                        | 12                     | 14        | 2023-01-20, 2023-02-17, 2023-03-17, 2023-03-31, 2023-05-19, 2023-06-16, 2023-06-30, 2023-08-18, 2023-09-15, 2023-09-29, 2023-10-20, 2023-11-17, 2023-12-15, 2023-12-29             |
| ZF     | 2024   | 51                | 26                        | 12                     | 13        | 2024-01-19, 2024-02-16, 2024-03-15, 2024-04-19, 2024-05-17, 2024-05-31, 2024-07-19, 2024-08-16, 2024-08-30, 2024-10-18, 2024-11-15, 2024-11-29, 2024-12-20                         |
| ZF     | 2025   | 50                | 27                        | 12                     | 11        | 2025-01-17, 2025-01-31, 2025-05-16, 2025-05-30, 2025-07-18, 2025-08-15, 2025-08-29, 2025-09-19, 2025-10-17, 2025-10-31, 2025-12-19                                                 |
| ZF     | 2026   | 46                | 24                        | 11                     | 11        | 2026-01-16, 2026-01-30, 2026-03-20, 2026-04-17, 2026-05-15, 2026-05-29, 2026-07-17, 2026-07-31, 2026-09-18, 2026-10-16, 2026-10-30                                                 |
| ZN     | 2011   | 47                | 26                        | 9                      | 12        | 2011-03-18, 2011-04-15, 2011-04-29, 2011-06-17, 2011-07-15, 2011-07-29, 2011-08-19, 2011-09-16, 2011-09-30, 2011-11-18, 2011-12-16, 2011-12-30                                     |
| ZN     | 2012   | 52                | 27                        | 12                     | 13        | 2012-01-20, 2012-02-17, 2012-03-16, 2012-03-30, 2012-05-18, 2012-06-15, 2012-06-29, 2012-07-20, 2012-08-17, 2012-08-31, 2012-10-19, 2012-11-16, 2012-11-30                         |
| ZN     | 2013   | 51                | 26                        | 12                     | 13        | 2013-01-18, 2013-02-15, 2013-03-15, 2013-04-19, 2013-05-17, 2013-05-31, 2013-07-19, 2013-08-16, 2013-08-30, 2013-10-18, 2013-11-15, 2013-11-29, 2013-12-20                         |
| ZN     | 2014   | 49                | 26                        | 12                     | 11        | 2014-01-17, 2014-01-31, 2014-05-16, 2014-05-30, 2014-07-18, 2014-08-15, 2014-08-29, 2014-09-19, 2014-10-17, 2014-10-31, 2014-12-19                                                 |
| ZN     | 2015   | 50                | 26                        | 11                     | 13        | 2015-01-16, 2015-01-30, 2015-03-20, 2015-04-17, 2015-05-15, 2015-05-29, 2015-06-19, 2015-07-17, 2015-07-31, 2015-09-18, 2015-10-16, 2015-10-30, 2015-12-18                         |
| ZN     | 2016   | 51                | 26                        | 11                     | 14        | 2016-01-15, 2016-01-29, 2016-03-18, 2016-04-15, 2016-04-29, 2016-06-17, 2016-07-15, 2016-07-29, 2016-08-19, 2016-09-16, 2016-09-30, 2016-11-18, 2016-12-16, 2016-12-30             |
| ZN     | 2017   | 51                | 25                        | 12                     | 14        | 2017-01-20, 2017-02-17, 2017-03-17, 2017-03-31, 2017-05-19, 2017-06-16, 2017-06-30, 2017-08-18, 2017-09-15, 2017-09-29, 2017-10-20, 2017-11-17, 2017-12-15, 2017-12-29             |
| ZN     | 2018   | 51                | 27                        | 12                     | 12        | 2018-01-19, 2018-02-16, 2018-03-16, 2018-05-18, 2018-06-15, 2018-06-29, 2018-07-20, 2018-08-17, 2018-08-31, 2018-10-19, 2018-11-16, 2018-11-30                                     |
| ZN     | 2019   | 51                | 26                        | 12                     | 13        | 2019-01-18, 2019-02-15, 2019-03-15, 2019-03-29, 2019-05-17, 2019-05-31, 2019-07-19, 2019-08-16, 2019-08-30, 2019-10-18, 2019-11-15, 2019-11-29, 2019-12-20                         |
| ZN     | 2020   | 49                | 25                        | 11                     | 13        | 2020-01-17, 2020-01-31, 2020-03-20, 2020-04-17, 2020-05-15, 2020-05-29, 2020-06-19, 2020-07-17, 2020-07-31, 2020-09-18, 2020-10-16, 2020-10-30, 2020-12-18                         |
| ZN     | 2021   | 51                | 25                        | 11                     | 15        | 2021-01-15, 2021-01-29, 2021-03-19, 2021-04-16, 2021-04-30, 2021-06-18, 2021-07-16, 2021-07-30, 2021-08-20, 2021-09-17, 2021-10-15, 2021-10-29, 2021-11-19, 2021-12-17, 2021-12-31 |
| ZN     | 2022   | 51                | 28                        | 12                     | 11        | 2022-03-18, 2022-04-29, 2022-06-17, 2022-07-15, 2022-07-29, 2022-08-19, 2022-09-16, 2022-09-30, 2022-11-18, 2022-12-16, 2022-12-30                                                 |
| ZN     | 2023   | 52                | 26                        | 12                     | 14        | 2023-01-20, 2023-02-17, 2023-03-17, 2023-03-31, 2023-05-19, 2023-06-16, 2023-06-30, 2023-08-18, 2023-09-15, 2023-09-29, 2023-10-20, 2023-11-17, 2023-12-15, 2023-12-29             |
| ZN     | 2024   | 51                | 26                        | 12                     | 13        | 2024-01-19, 2024-02-16, 2024-03-15, 2024-04-19, 2024-05-17, 2024-05-31, 2024-07-19, 2024-08-16, 2024-08-30, 2024-10-18, 2024-11-15, 2024-11-29, 2024-12-20                         |
| ZN     | 2025   | 50                | 27                        | 12                     | 11        | 2025-01-17, 2025-01-31, 2025-05-16, 2025-05-30, 2025-07-18, 2025-08-15, 2025-08-29, 2025-09-19, 2025-10-17, 2025-10-31, 2025-12-19                                                 |
| ZN     | 2026   | 46                | 24                        | 11                     | 11        | 2026-01-16, 2026-01-30, 2026-03-20, 2026-04-17, 2026-05-15, 2026-05-29, 2026-07-17, 2026-07-31, 2026-09-18, 2026-10-16, 2026-10-30                                                 |

## Listing changes

| Root   | Family         | Globex option root   | First definition (UTC date)   | First expiry   | Last listed expiry   | Nonstandard expiry weekday   | Multiple expiry timestamps   |
|:-------|:---------------|:---------------------|:------------------------------|:---------------|:---------------------|:-----------------------------|:-----------------------------|
| ZB     | friday         | ZB1                  | 2011-01-23                    | 2011-02-04     | 2026-12-04           | 7                            | 1                            |
| ZB     | friday         | ZB2                  | 2011-01-23                    | 2011-02-11     | 2026-12-11           | 2                            | 0                            |
| ZB     | friday         | ZB4                  | 2011-01-23                    | 2011-02-25     | 2026-11-27           | 0                            | 0                            |
| ZB     | quarterly      | OZB                  | 2010-06-07                    | 2010-08-27     | 2027-05-21           | 0                            | 0                            |
| ZB     | serial_monthly | OZB                  | 2010-06-07                    | 2010-06-25     | 2027-03-25           | 8                            | 2                            |
| ZB     | wednesday      | WB1                  | 2017-06-21                    | 2017-07-05     | 2026-12-02           | 4                            | 6                            |
| ZB     | wednesday      | WB2                  | 2017-05-21                    | 2017-06-14     | 2026-12-09           | 0                            | 1                            |
| ZB     | wednesday      | WB3                  | 2017-06-04                    | 2017-06-21     | 2026-11-18           | 1                            | 0                            |
| ZB     | wednesday      | WB4                  | 2017-06-14                    | 2017-06-28     | 2026-11-25           | 2                            | 3                            |
| ZF     | friday         | ZF1                  | 2011-01-23                    | 2011-02-04     | 2026-12-04           | 7                            | 1                            |
| ZF     | friday         | ZF2                  | 2011-01-23                    | 2011-02-11     | 2026-12-11           | 2                            | 0                            |
| ZF     | friday         | ZF4                  | 2011-01-23                    | 2011-02-25     | 2026-11-27           | 0                            | 0                            |
| ZF     | quarterly      | OZF                  | 2010-06-07                    | 2010-08-27     | 2027-05-21           | 0                            | 0                            |
| ZF     | serial_monthly | OZF                  | 2010-06-07                    | 2010-06-25     | 2027-03-25           | 8                            | 2                            |
| ZF     | wednesday      | WF1                  | 2017-06-21                    | 2017-07-05     | 2026-12-02           | 4                            | 6                            |
| ZF     | wednesday      | WF2                  | 2017-05-21                    | 2017-06-14     | 2026-12-09           | 0                            | 1                            |
| ZF     | wednesday      | WF3                  | 2017-06-04                    | 2017-06-21     | 2026-11-18           | 1                            | 0                            |
| ZF     | wednesday      | WF4                  | 2017-06-14                    | 2017-06-28     | 2026-11-25           | 2                            | 3                            |
| ZN     | friday         | ZN1                  | 2011-01-23                    | 2011-02-04     | 2026-12-04           | 7                            | 1                            |
| ZN     | friday         | ZN2                  | 2011-01-23                    | 2011-02-11     | 2026-12-11           | 2                            | 0                            |
| ZN     | friday         | ZN4                  | 2011-01-23                    | 2011-02-25     | 2026-11-27           | 0                            | 0                            |
| ZN     | quarterly      | OZN                  | 2010-06-07                    | 2010-08-27     | 2027-05-21           | 0                            | 1                            |
| ZN     | serial_monthly | OZN                  | 2010-06-07                    | 2010-06-25     | 2027-03-25           | 8                            | 2                            |
| ZN     | wednesday      | WY1                  | 2017-06-21                    | 2017-07-05     | 2026-12-02           | 4                            | 6                            |
| ZN     | wednesday      | WY2                  | 2017-05-21                    | 2017-06-14     | 2026-12-09           | 0                            | 1                            |
| ZN     | wednesday      | WY3                  | 2017-06-04                    | 2017-06-21     | 2026-11-18           | 1                            | 0                            |
| ZN     | wednesday      | WY4                  | 2017-06-14                    | 2017-06-28     | 2026-11-25           | 2                            | 3                            |

## Modal strike-grid spacing at first entry (points)

| Root   | Family         | Year   | Step (expiries)    |
|:-------|:---------------|:-------|:-------------------|
| ZB     | friday         | 2011   | 1.0 (25)           |
| ZB     | friday         | 2012   | 1.0 (27)           |
| ZB     | friday         | 2013   | 1.0 (26)           |
| ZB     | friday         | 2014   | 1.0 (28)           |
| ZB     | friday         | 2015   | 1.0 (28)           |
| ZB     | friday         | 2016   | 0.5 (20), 1.0 (6)  |
| ZB     | friday         | 2017   | 0.5 (26)           |
| ZB     | friday         | 2018   | 0.5 (27)           |
| ZB     | friday         | 2019   | 0.5 (26)           |
| ZB     | friday         | 2020   | 0.5 (28)           |
| ZB     | friday         | 2021   | 0.5 (25)           |
| ZB     | friday         | 2022   | 0.5 (28)           |
| ZB     | friday         | 2023   | 0.5 (26)           |
| ZB     | friday         | 2024   | 0.5 (26)           |
| ZB     | friday         | 2025   | 0.5 (28)           |
| ZB     | friday         | 2026   | 0.5 (27)           |
| ZB     | quarterly      | 2010   | 1.0 (2)            |
| ZB     | quarterly      | 2011   | 1.0 (4)            |
| ZB     | quarterly      | 2012   | 1.0 (4)            |
| ZB     | quarterly      | 2013   | 1.0 (4)            |
| ZB     | quarterly      | 2014   | 1.0 (4)            |
| ZB     | quarterly      | 2015   | 1.0 (4)            |
| ZB     | quarterly      | 2016   | 1.0 (4)            |
| ZB     | quarterly      | 2017   | 1.0 (4)            |
| ZB     | quarterly      | 2018   | 1.0 (4)            |
| ZB     | quarterly      | 2019   | 1.0 (4)            |
| ZB     | quarterly      | 2020   | 1.0 (4)            |
| ZB     | quarterly      | 2021   | 1.0 (4)            |
| ZB     | quarterly      | 2022   | 1.0 (4)            |
| ZB     | quarterly      | 2023   | 1.0 (4)            |
| ZB     | quarterly      | 2024   | 1.0 (4)            |
| ZB     | quarterly      | 2025   | 1.0 (4)            |
| ZB     | quarterly      | 2026   | 1.0 (4)            |
| ZB     | serial_monthly | 2010   | 1.0 (5)            |
| ZB     | serial_monthly | 2011   | 1.0 (8)            |
| ZB     | serial_monthly | 2012   | 1.0 (8)            |
| ZB     | serial_monthly | 2013   | 1.0 (8)            |
| ZB     | serial_monthly | 2014   | 1.0 (8)            |
| ZB     | serial_monthly | 2015   | 1.0 (8)            |
| ZB     | serial_monthly | 2016   | 1.0 (8)            |
| ZB     | serial_monthly | 2017   | 1.0 (8)            |
| ZB     | serial_monthly | 2018   | 1.0 (8)            |
| ZB     | serial_monthly | 2019   | 1.0 (8)            |
| ZB     | serial_monthly | 2020   | 1.0 (8)            |
| ZB     | serial_monthly | 2021   | 1.0 (8)            |
| ZB     | serial_monthly | 2022   | 1.0 (8)            |
| ZB     | serial_monthly | 2023   | 1.0 (8)            |
| ZB     | serial_monthly | 2024   | 1.0 (8)            |
| ZB     | serial_monthly | 2025   | 1.0 (8)            |
| ZB     | serial_monthly | 2026   | 1.0 (8)            |
| ZB     | wednesday      | 2017   | 0.5 (26)           |
| ZB     | wednesday      | 2018   | 0.5 (48)           |
| ZB     | wednesday      | 2019   | 0.5 (49)           |
| ZB     | wednesday      | 2020   | 0.5 (47)           |
| ZB     | wednesday      | 2021   | 0.5 (48)           |
| ZB     | wednesday      | 2022   | 0.5 (48)           |
| ZB     | wednesday      | 2023   | 0.5 (48)           |
| ZB     | wednesday      | 2024   | 0.5 (49)           |
| ZB     | wednesday      | 2025   | 0.5 (47)           |
| ZB     | wednesday      | 2026   | 0.5 (46)           |
| ZF     | friday         | 2011   | 0.5 (25)           |
| ZF     | friday         | 2012   | 0.25 (27)          |
| ZF     | friday         | 2013   | 0.25 (26)          |
| ZF     | friday         | 2014   | 0.25 (28)          |
| ZF     | friday         | 2015   | 0.25 (28)          |
| ZF     | friday         | 2016   | 0.25 (26)          |
| ZF     | friday         | 2017   | 0.25 (26)          |
| ZF     | friday         | 2018   | 0.25 (27)          |
| ZF     | friday         | 2019   | 0.25 (26)          |
| ZF     | friday         | 2020   | 0.25 (28)          |
| ZF     | friday         | 2021   | 0.25 (25)          |
| ZF     | friday         | 2022   | 0.25 (28)          |
| ZF     | friday         | 2023   | 0.25 (26)          |
| ZF     | friday         | 2024   | 0.25 (26)          |
| ZF     | friday         | 2025   | 0.25 (28)          |
| ZF     | friday         | 2026   | 0.25 (27)          |
| ZF     | quarterly      | 2010   | 0.5 (2)            |
| ZF     | quarterly      | 2011   | 0.5 (4)            |
| ZF     | quarterly      | 2012   | 0.25 (4)           |
| ZF     | quarterly      | 2013   | 0.25 (4)           |
| ZF     | quarterly      | 2014   | 0.25 (4)           |
| ZF     | quarterly      | 2015   | 0.25 (4)           |
| ZF     | quarterly      | 2016   | 0.25 (4)           |
| ZF     | quarterly      | 2017   | 0.25 (4)           |
| ZF     | quarterly      | 2018   | 0.25 (4)           |
| ZF     | quarterly      | 2019   | 0.25 (4)           |
| ZF     | quarterly      | 2020   | 0.25 (4)           |
| ZF     | quarterly      | 2021   | 0.25 (4)           |
| ZF     | quarterly      | 2022   | 0.25 (4)           |
| ZF     | quarterly      | 2023   | 0.25 (4)           |
| ZF     | quarterly      | 2024   | 0.25 (4)           |
| ZF     | quarterly      | 2025   | 0.25 (4)           |
| ZF     | quarterly      | 2026   | 0.25 (4)           |
| ZF     | serial_monthly | 2010   | 0.5 (5)            |
| ZF     | serial_monthly | 2011   | 0.5 (8)            |
| ZF     | serial_monthly | 2012   | 0.25 (8)           |
| ZF     | serial_monthly | 2013   | 0.25 (8)           |
| ZF     | serial_monthly | 2014   | 0.25 (8)           |
| ZF     | serial_monthly | 2015   | 0.25 (8)           |
| ZF     | serial_monthly | 2016   | 0.25 (8)           |
| ZF     | serial_monthly | 2017   | 0.25 (8)           |
| ZF     | serial_monthly | 2018   | 0.25 (8)           |
| ZF     | serial_monthly | 2019   | 0.25 (8)           |
| ZF     | serial_monthly | 2020   | 0.25 (8)           |
| ZF     | serial_monthly | 2021   | 0.25 (8)           |
| ZF     | serial_monthly | 2022   | 0.25 (8)           |
| ZF     | serial_monthly | 2023   | 0.25 (8)           |
| ZF     | serial_monthly | 2024   | 0.25 (8)           |
| ZF     | serial_monthly | 2025   | 0.25 (8)           |
| ZF     | serial_monthly | 2026   | 0.25 (8)           |
| ZF     | wednesday      | 2017   | 0.25 (26)          |
| ZF     | wednesday      | 2018   | 0.25 (48)          |
| ZF     | wednesday      | 2019   | 0.25 (49)          |
| ZF     | wednesday      | 2020   | 0.25 (47)          |
| ZF     | wednesday      | 2021   | 0.25 (48)          |
| ZF     | wednesday      | 2022   | 0.25 (48)          |
| ZF     | wednesday      | 2023   | 0.25 (48)          |
| ZF     | wednesday      | 2024   | 0.25 (49)          |
| ZF     | wednesday      | 2025   | 0.25 (47)          |
| ZF     | wednesday      | 2026   | 0.25 (46)          |
| ZN     | friday         | 2011   | 0.5 (26)           |
| ZN     | friday         | 2012   | 0.5 (27)           |
| ZN     | friday         | 2013   | 0.5 (26)           |
| ZN     | friday         | 2014   | 0.5 (28)           |
| ZN     | friday         | 2015   | 0.5 (28)           |
| ZN     | friday         | 2016   | 0.25 (20), 0.5 (6) |
| ZN     | friday         | 2017   | 0.25 (26)          |
| ZN     | friday         | 2018   | 0.25 (27)          |
| ZN     | friday         | 2019   | 0.25 (26)          |
| ZN     | friday         | 2020   | 0.25 (28)          |
| ZN     | friday         | 2021   | 0.25 (25)          |
| ZN     | friday         | 2022   | 0.25 (28)          |
| ZN     | friday         | 2023   | 0.25 (26)          |
| ZN     | friday         | 2024   | 0.25 (26)          |
| ZN     | friday         | 2025   | 0.25 (28)          |
| ZN     | friday         | 2026   | 0.25 (27)          |
| ZN     | quarterly      | 2010   | 0.5 (2)            |
| ZN     | quarterly      | 2011   | 0.5 (4)            |
| ZN     | quarterly      | 2012   | 0.5 (4)            |
| ZN     | quarterly      | 2013   | 0.5 (4)            |
| ZN     | quarterly      | 2014   | 0.5 (4)            |
| ZN     | quarterly      | 2015   | 0.5 (4)            |
| ZN     | quarterly      | 2016   | 0.5 (4)            |
| ZN     | quarterly      | 2017   | 0.5 (4)            |
| ZN     | quarterly      | 2018   | 0.5 (4)            |
| ZN     | quarterly      | 2019   | 0.5 (4)            |
| ZN     | quarterly      | 2020   | 0.5 (4)            |
| ZN     | quarterly      | 2021   | 0.5 (4)            |
| ZN     | quarterly      | 2022   | 0.5 (4)            |
| ZN     | quarterly      | 2023   | 0.5 (4)            |
| ZN     | quarterly      | 2024   | 0.5 (4)            |
| ZN     | quarterly      | 2025   | 0.5 (4)            |
| ZN     | quarterly      | 2026   | 0.5 (4)            |
| ZN     | serial_monthly | 2010   | 0.5 (5)            |
| ZN     | serial_monthly | 2011   | 0.5 (8)            |
| ZN     | serial_monthly | 2012   | 0.5 (8)            |
| ZN     | serial_monthly | 2013   | 0.5 (8)            |
| ZN     | serial_monthly | 2014   | 0.5 (8)            |
| ZN     | serial_monthly | 2015   | 0.5 (8)            |
| ZN     | serial_monthly | 2016   | 0.5 (8)            |
| ZN     | serial_monthly | 2017   | 0.5 (8)            |
| ZN     | serial_monthly | 2018   | 0.5 (8)            |
| ZN     | serial_monthly | 2019   | 0.5 (8)            |
| ZN     | serial_monthly | 2020   | 0.5 (8)            |
| ZN     | serial_monthly | 2021   | 0.5 (8)            |
| ZN     | serial_monthly | 2022   | 0.5 (8)            |
| ZN     | serial_monthly | 2023   | 0.5 (8)            |
| ZN     | serial_monthly | 2024   | 0.5 (8)            |
| ZN     | serial_monthly | 2025   | 0.5 (8)            |
| ZN     | serial_monthly | 2026   | 0.5 (8)            |
| ZN     | wednesday      | 2017   | 0.25 (26)          |
| ZN     | wednesday      | 2018   | 0.25 (48)          |
| ZN     | wednesday      | 2019   | 0.25 (49)          |
| ZN     | wednesday      | 2020   | 0.25 (47)          |
| ZN     | wednesday      | 2021   | 0.25 (48)          |
| ZN     | wednesday      | 2022   | 0.25 (48)          |
| ZN     | wednesday      | 2023   | 0.25 (48)          |
| ZN     | wednesday      | 2024   | 0.25 (49)          |
| ZN     | wednesday      | 2025   | 0.25 (47)          |
| ZN     | wednesday      | 2026   | 0.25 (46)          |
