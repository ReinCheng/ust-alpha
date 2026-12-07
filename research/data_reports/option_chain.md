# Treasury option settlement chain (ZN, ZF, ZB options), 2010-06 .. 2026-11

> **Not fit for a P&L study as built (Antigravity review, 2026-12-07,
> [review_agy/OPTION_CHAIN_REVIEW.md](review_agy/OPTION_CHAIN_REVIEW.md)).** Three blockers: overnight
> theoretical marks can override the afternoon actual settlement (shared with the IV panel's
> `MARKS_SQL`); a 2016 ZB symbol rename and 2017 Wednesday re-listings leave duplicate option-days;
> expiry-day settlements of out-of-the-money options change convention (1/64 cabinet to 0) and must not
> be used as an exit mark. Several statements below are wrong in detail (the four 2014 holidays have no
> futures marks either; the "theoretical" flag in 2015-11..2017-05 is partly the rounded-preliminary
> bit on Fridays). Fixes are in progress; this report will be regenerated.

Built 2026-12-07 by `uv run --locked python scripts/build_option_chain.py --report <file>` into
`features/v1/option_chain/root=<ZN|ZF|ZB>/year=*/part.parquet` (local, about 430 MB, not committed).
One row per (trade date, option instrument): definition fields, settlement with provenance
(final / preliminary / theoretical where knowable), open interest and cleared volume, the underlying
future and its settlement, Black-76 IV and futures delta, `available_at`. Timing, definition and
settlement rules are those of the IV panel (`zn_option_iv.md`), imported, not forked. Code by Codex
(ran out of quota before finishing); four bugs fixed and the build run by Claude. **No option P&L,
return or implied-versus-realized comparison was computed.** The tables below are counts and
open-interest and volume medians only.

## What a study can use (Claude's reading of the tables below)

- **Standard monthly options (quarterly + serial, `OZN`, `OZF`, `OZB`), 5-45 days to expiry: usable
  from 2010-06 for all three roots.** The at-the-money pair locked at entry has a settlement on every
  expected session to expiry for almost every expiry, with two exceptions:
  - **2014:** the archive has no option settlements at all on seven sessions (2014-03-11, 03-12,
    06-12, 06-13, 09-23, 09-24, 09-25), so 6 of 8 serial ZN paths (and most ZF and ZB serial paths) are
    "incomplete". A study must carry positions across a missing settlement (no re-hedge that day,
    marked at the next settlement), not drop the expiry.
  - Holidays with a futures mark but no option settlement (for example 2014-05-26, 07-04, 09-01,
    11-27) also count as gaps here; the same carry rule applies.
- **Theoretical flags:** from 2015-11-20 the actual/theoretical flag is read; in 2016 about a quarter
  of at-the-money settlements carry the theoretical flag every month, then almost none from 2017.
  This is the vendor's flag behaviour, not missing data. Settlements are the exchange's official
  marks either way; a study should use them and report a sensitivity that drops flagged days.
  Before 2015-11-20 the flag cannot be read ("unknown publication").
- **Friday weeklies (ZN1/2/4, ZF1/2/4, ZB1/2/4) from 2011; Wednesday weeklies (WY, WF, WB) from
  2017-06.** Paths are mostly complete, but weekly open interest at the money is small (medians of
  tens to a few hundred contracts) and often not reported, so weekly results carry more mark risk.
  Monday, Tuesday and Thursday weeklies (ZN from 2023 and 2025) are not in this chain.
- **Modal strike step** at entry (table at the end): ZN monthly 0.5 points, ZN weeklies 0.5 then
  0.25 (from about 2016); ZF 0.25 everywhere; ZB monthly 1.0, ZB weeklies 1.0 then 0.5 from 2016.
  The step is the modal gap between listed strikes with a row, not the exchange's listing rule.
- Open interest at the money in standard months: thousands to tens of thousands of contracts
  (medians below), so a few hundred contracts are small; weeklies are thin.

---

Observed settlement-session window runs from 2010-06-07 through 2026-11-27.

## Annual listings and settlement provenance

### ZB

| Year   | Family         | Expiries   | Globex option roots (expiries)         | Marks   | Final   | Prelim.   | Unknown publication   | Theoretical   | Missing   |
|:-------|:---------------|:-----------|:---------------------------------------|:--------|:--------|:----------|:----------------------|:--------------|:----------|
| 2011   | friday         | 25         | ZB1 (11), ZB2 (11), ZB4 (3)            | 61776   | 595     | 0         | 61181                 | 0             | 1764      |
| 2012   | friday         | 27         | ZB1 (12), ZB2 (12), ZB4 (3)            | 65904   | 7178    | 0         | 58726                 | 0             | 2440      |
| 2013   | friday         | 26         | ZB1 (12), ZB2 (12), ZB4 (2)            | 62728   | 2094    | 0         | 60634                 | 0             | 1060      |
| 2014   | friday         | 28         | ZB1 (12), ZB2 (12), ZB4 (4)            | 65414   | 133     | 0         | 65281                 | 0             | 3414      |
| 2015   | friday         | 28         | ZB1 (13), ZB2 (12), ZB4 (3)            | 70060   | 5012    | 1538      | 63510                 | 1538          | 1800      |
| 2016   | friday         | 26         | ZB1 (11), ZB2 (12), ZB4 (3)            | 115306  | 92212   | 23094     | 0                     | 10933         | 3222      |
| 2017   | friday         | 26         | ZB1 (12), ZB2 (12), ZB4 (2)            | 126139  | 100230  | 25909     | 0                     | 4449          | 3411      |
| 2018   | friday         | 27         | ZB1 (12), ZB2 (12), ZB4 (3)            | 130832  | 103984  | 26848     | 0                     | 12            | 3240      |
| 2019   | friday         | 26         | ZB1 (12), ZB2 (12), ZB4 (2)            | 91086   | 72272   | 18814     | 0                     | 8             | 2314      |
| 2020   | friday         | 28         | ZB1 (13), ZB2 (12), ZB4 (3)            | 95960   | 76042   | 19918     | 0                     | 8             | 3152      |
| 2021   | friday         | 25         | ZB1 (11), ZB2 (12), ZB4 (2)            | 84098   | 66944   | 17154     | 0                     | 12            | 2036      |
| 2022   | friday         | 28         | ZB1 (12), ZB2 (12), ZB4 (4)            | 97362   | 77138   | 20224     | 0                     | 26            | 2528      |
| 2023   | friday         | 26         | ZB1 (12), ZB2 (12), ZB4 (2)            | 88232   | 69694   | 18538     | 0                     | 4             | 2420      |
| 2024   | friday         | 26         | ZB1 (12), ZB2 (12), ZB4 (2)            | 86246   | 67692   | 18554     | 0                     | 8             | 2744      |
| 2025   | friday         | 28         | ZB1 (12), ZB2 (12), ZB4 (4)            | 92106   | 72451   | 19655     | 0                     | 0             | 2882      |
| 2026   | friday         | 28         | ZB1 (13), ZB2 (12), ZB4 (3)            | 87050   | 69283   | 17767     | 0                     | 29            | 2952      |
| 2010   | quarterly      | 2          | OZB (2)                                | 29064   | 0       | 0         | 29064                 | 0             | 698       |
| 2011   | quarterly      | 4          | OZB (4)                                | 98832   | 294     | 0         | 98538                 | 0             | 3548      |
| 2012   | quarterly      | 4          | OZB (4)                                | 100658  | 12758   | 0         | 87900                 | 0             | 5980      |
| 2013   | quarterly      | 4          | OZB (4)                                | 93174   | 11271   | 0         | 81903                 | 0             | 3736      |
| 2014   | quarterly      | 4          | OZB (4)                                | 87316   | 12339   | 0         | 74977                 | 0             | 6180      |
| 2015   | quarterly      | 4          | OZB (4)                                | 101590  | 15327   | 174       | 86089                 | 174           | 6848      |
| 2016   | quarterly      | 4          | OZB (4)                                | 107267  | 84927   | 16704     | 5636                  | 10387         | 34533     |
| 2017   | quarterly      | 4          | OZB (4)                                | 93769   | 76593   | 17176     | 0                     | 10745         | 22155     |
| 2018   | quarterly      | 4          | OZB (4)                                | 68494   | 54304   | 14190     | 0                     | 18            | 40022     |
| 2019   | quarterly      | 4          | OZB (4)                                | 71574   | 56872   | 14702     | 0                     | 8             | 40446     |
| 2020   | quarterly      | 4          | OZB (4)                                | 99286   | 79104   | 20182     | 0                     | 132           | 29424     |
| 2021   | quarterly      | 4          | OZB (4)                                | 95162   | 75794   | 19368     | 0                     | 66            | 28556     |
| 2022   | quarterly      | 4          | OZB (4)                                | 83844   | 66710   | 17134     | 0                     | 12            | 34104     |
| 2023   | quarterly      | 4          | OZB (4)                                | 110524  | 87438   | 23086     | 0                     | 6             | 6656      |
| 2024   | quarterly      | 4          | OZB (4)                                | 110274  | 87684   | 22590     | 0                     | 2             | 6364      |
| 2025   | quarterly      | 4          | OZB (4)                                | 108952  | 84989   | 23963     | 0                     | 56            | 2790      |
| 2026   | quarterly      | 4          | OZB (4)                                | 100852  | 80569   | 20283     | 0                     | 10            | 2648      |
| 2027   | quarterly      | 2          | OZB (2)                                | 21944   | 17588   | 4356      | 0                     | 0             | 660       |
| 2010   | serial_monthly | 5          | OZB (5)                                | 32854   | 0       | 0         | 32854                 | 0             | 778       |
| 2011   | serial_monthly | 8          | OZB (8)                                | 69612   | 70      | 0         | 69542                 | 0             | 1728      |
| 2012   | serial_monthly | 8          | OZB (8)                                | 68487   | 2406    | 0         | 66081                 | 0             | 1911      |
| 2013   | serial_monthly | 8          | OZB (8)                                | 66258   | 2237    | 0         | 64021                 | 0             | 498       |
| 2014   | serial_monthly | 8          | OZB (8)                                | 63300   | 372     | 0         | 62928                 | 0             | 2908      |
| 2015   | serial_monthly | 8          | OZB (8)                                | 98080   | 13814   | 828       | 83438                 | 828           | 5004      |
| 2016   | serial_monthly | 8          | OZB (8)                                | 120833  | 95709   | 21176     | 3948                  | 16633         | 24241     |
| 2017   | serial_monthly | 8          | OZB (8)                                | 111768  | 89476   | 22292     | 0                     | 4198          | 16660     |
| 2018   | serial_monthly | 8          | OZB (8)                                | 100958  | 80146   | 20812     | 0                     | 16            | 23200     |
| 2019   | serial_monthly | 8          | OZB (8)                                | 99942   | 79202   | 20740     | 0                     | 14            | 30174     |
| 2020   | serial_monthly | 8          | OZB (8)                                | 122788  | 97608   | 25180     | 0                     | 8             | 25614     |
| 2021   | serial_monthly | 8          | OZB (8)                                | 107862  | 85640   | 22222     | 0                     | 62            | 22892     |
| 2022   | serial_monthly | 8          | OZB (8)                                | 118178  | 93776   | 24402     | 0                     | 38            | 17030     |
| 2023   | serial_monthly | 8          | OZB (8)                                | 129654  | 102616  | 27038     | 0                     | 22            | 3624      |
| 2024   | serial_monthly | 8          | OZB (8)                                | 129228  | 101942  | 27286     | 0                     | 8             | 3726      |
| 2025   | serial_monthly | 8          | OZB (8)                                | 123402  | 96815   | 26587     | 0                     | 0             | 3640      |
| 2026   | serial_monthly | 8          | OZB (8)                                | 116464  | 93335   | 23129     | 0                     | 18            | 3654      |
| 2027   | serial_monthly | 2          | OZB (2)                                | 9038    | 7220    | 1818      | 0                     | 0             | 264       |
| 2017   | wednesday      | 27         | WB1 (6), WB2 (7), WB3 (7), WB4 (7)     | 64932   | 45288   | 19644     | 0                     | 246           | 3698      |
| 2018   | wednesday      | 49         | WB1 (13), WB2 (12), WB3 (12), WB4 (12) | 114484  | 79224   | 35260     | 0                     | 26            | 2702      |
| 2019   | wednesday      | 49         | WB1 (13), WB2 (12), WB3 (12), WB4 (12) | 81616   | 56246   | 25370     | 0                     | 24            | 2072      |
| 2020   | wednesday      | 47         | WB1 (11), WB2 (12), WB3 (12), WB4 (12) | 78986   | 54972   | 24014     | 0                     | 192           | 2374      |
| 2021   | wednesday      | 48         | WB1 (12), WB2 (12), WB3 (12), WB4 (12) | 78788   | 54800   | 23988     | 0                     | 18            | 2014      |
| 2022   | wednesday      | 48         | WB1 (12), WB2 (12), WB3 (12), WB4 (12) | 79868   | 54992   | 24876     | 0                     | 62            | 2380      |
| 2023   | wednesday      | 48         | WB1 (12), WB2 (12), WB3 (12), WB4 (12) | 79438   | 54634   | 24804     | 0                     | 28            | 2024      |
| 2024   | wednesday      | 49         | WB1 (13), WB2 (12), WB3 (12), WB4 (12) | 79470   | 53964   | 25506     | 0                     | 18            | 2180      |
| 2025   | wednesday      | 47         | WB1 (11), WB2 (12), WB3 (12), WB4 (12) | 76374   | 52213   | 24161     | 0                     | 4             | 2344      |
| 2026   | wednesday      | 46         | WB1 (12), WB2 (12), WB3 (11), WB4 (11) | 72270   | 50271   | 21999     | 0                     | 14            | 2680      |

### ZF

| Year   | Family         | Expiries   | Globex option roots (expiries)         | Marks   | Final   | Prelim.   | Unknown publication   | Theoretical   | Missing   |
|:-------|:---------------|:-----------|:---------------------------------------|:--------|:--------|:----------|:----------------------|:--------------|:----------|
| 2011   | friday         | 25         | ZF1 (11), ZF2 (11), ZF4 (3)            | 31482   | 1812    | 0         | 29670                 | 0             | 1152      |
| 2012   | friday         | 27         | ZF1 (12), ZF2 (12), ZF4 (3)            | 61780   | 22303   | 0         | 39477                 | 0             | 5824      |
| 2013   | friday         | 26         | ZF1 (12), ZF2 (12), ZF4 (2)            | 62368   | 5950    | 0         | 56418                 | 0             | 2064      |
| 2014   | friday         | 28         | ZF1 (12), ZF2 (12), ZF4 (4)            | 66342   | 140     | 0         | 66202                 | 0             | 3472      |
| 2015   | friday         | 28         | ZF1 (13), ZF2 (12), ZF4 (3)            | 69612   | 5086    | 1528      | 62998                 | 1528          | 1774      |
| 2016   | friday         | 26         | ZF1 (11), ZF2 (12), ZF4 (3)            | 64872   | 51916   | 12956     | 0                     | 5048          | 1624      |
| 2017   | friday         | 26         | ZF1 (12), ZF2 (12), ZF4 (2)            | 63582   | 50562   | 13020     | 0                     | 1452          | 1592      |
| 2018   | friday         | 27         | ZF1 (12), ZF2 (12), ZF4 (3)            | 65764   | 52284   | 13480     | 0                     | 8             | 1636      |
| 2019   | friday         | 26         | ZF1 (12), ZF2 (12), ZF4 (2)            | 53330   | 42332   | 10998     | 0                     | 10            | 1458      |
| 2020   | friday         | 28         | ZF1 (13), ZF2 (12), ZF4 (3)            | 54832   | 43510   | 11322     | 0                     | 6             | 1942      |
| 2021   | friday         | 25         | ZF1 (11), ZF2 (12), ZF4 (2)            | 49634   | 39498   | 10136     | 0                     | 0             | 1412      |
| 2022   | friday         | 28         | ZF1 (12), ZF2 (12), ZF4 (4)            | 59210   | 46870   | 12340     | 0                     | 22            | 1642      |
| 2023   | friday         | 26         | ZF1 (12), ZF2 (12), ZF4 (2)            | 54070   | 42688   | 11382     | 0                     | 0             | 1490      |
| 2024   | friday         | 26         | ZF1 (12), ZF2 (12), ZF4 (2)            | 52162   | 41021   | 11141     | 0                     | 4             | 1662      |
| 2025   | friday         | 28         | ZF1 (12), ZF2 (12), ZF4 (4)            | 55960   | 44019   | 11941     | 0                     | 0             | 1750      |
| 2026   | friday         | 28         | ZF1 (13), ZF2 (12), ZF4 (3)            | 52452   | 41743   | 10709     | 0                     | 5             | 1772      |
| 2010   | quarterly      | 2          | OZF (2)                                | 17881   | 0       | 0         | 17881                 | 0             | 421       |
| 2011   | quarterly      | 4          | OZF (4)                                | 78823   | 4369    | 0         | 74454                 | 0             | 6115      |
| 2012   | quarterly      | 4          | OZF (4)                                | 128595  | 60194   | 0         | 68401                 | 0             | 19641     |
| 2013   | quarterly      | 4          | OZF (4)                                | 152122  | 80374   | 0         | 71748                 | 0             | 23330     |
| 2014   | quarterly      | 4          | OZF (4)                                | 147071  | 84601   | 0         | 62470                 | 0             | 28049     |
| 2015   | quarterly      | 4          | OZF (4)                                | 144081  | 79382   | 160       | 64539                 | 160           | 27269     |
| 2016   | quarterly      | 4          | OZF (4)                                | 134045  | 118421  | 11892     | 3732                  | 21805         | 21121     |
| 2017   | quarterly      | 4          | OZF (4)                                | 82200   | 67596   | 14604     | 0                     | 11674         | 20944     |
| 2018   | quarterly      | 4          | OZF (4)                                | 59760   | 47316   | 12444     | 0                     | 14            | 37556     |
| 2019   | quarterly      | 4          | OZF (4)                                | 65151   | 51615   | 13536     | 0                     | 6             | 36425     |
| 2020   | quarterly      | 4          | OZF (4)                                | 81847   | 65067   | 16780     | 0                     | 50            | 28713     |
| 2021   | quarterly      | 4          | OZF (4)                                | 61244   | 48632   | 12612     | 0                     | 2             | 37528     |
| 2022   | quarterly      | 4          | OZF (4)                                | 82798   | 66094   | 16704     | 0                     | 30            | 30544     |
| 2023   | quarterly      | 4          | OZF (4)                                | 108174  | 85394   | 22780     | 0                     | 20            | 7594      |
| 2024   | quarterly      | 4          | OZF (4)                                | 97618   | 77634   | 19984     | 0                     | 6             | 4976      |
| 2025   | quarterly      | 4          | OZF (4)                                | 97814   | 76531   | 21283     | 0                     | 2             | 2686      |
| 2026   | quarterly      | 4          | OZF (4)                                | 93100   | 74465   | 18635     | 0                     | 24            | 2512      |
| 2027   | quarterly      | 2          | OZF (2)                                | 20346   | 16150   | 4196      | 0                     | 0             | 802       |
| 2010   | serial_monthly | 5          | OZF (5)                                | 17370   | 0       | 0         | 17370                 | 0             | 396       |
| 2011   | serial_monthly | 8          | OZF (8)                                | 38982   | 32      | 0         | 38950                 | 0             | 942       |
| 2012   | serial_monthly | 8          | OZF (8)                                | 64730   | 6904    | 0         | 57826                 | 0             | 2764      |
| 2013   | serial_monthly | 8          | OZF (8)                                | 66348   | 3339    | 0         | 63009                 | 0             | 750       |
| 2014   | serial_monthly | 8          | OZF (8)                                | 64326   | 874     | 0         | 63452                 | 0             | 3356      |
| 2015   | serial_monthly | 8          | OZF (8)                                | 94308   | 14294   | 864       | 79150                 | 864           | 5064      |
| 2016   | serial_monthly | 8          | OZF (8)                                | 101411  | 82117   | 15992     | 3302                  | 20536         | 7405      |
| 2017   | serial_monthly | 8          | OZF (8)                                | 89262   | 71122   | 18140     | 0                     | 2454          | 19328     |
| 2018   | serial_monthly | 8          | OZF (8)                                | 75332   | 59500   | 15832     | 0                     | 14            | 27448     |
| 2019   | serial_monthly | 8          | OZF (8)                                | 82978   | 65740   | 17238     | 0                     | 4             | 25468     |
| 2020   | serial_monthly | 8          | OZF (8)                                | 95264   | 75610   | 19654     | 0                     | 32            | 20870     |
| 2021   | serial_monthly | 8          | OZF (8)                                | 74810   | 59344   | 15466     | 0                     | 4             | 29862     |
| 2022   | serial_monthly | 8          | OZF (8)                                | 104102  | 82480   | 21622     | 0                     | 48            | 18450     |
| 2023   | serial_monthly | 8          | OZF (8)                                | 115047  | 91011   | 24036     | 0                     | 2             | 3832      |
| 2024   | serial_monthly | 8          | OZF (8)                                | 109174  | 86490   | 22684     | 0                     | 4             | 3038      |
| 2025   | serial_monthly | 8          | OZF (8)                                | 104706  | 82121   | 22585     | 0                     | 6             | 2930      |
| 2026   | serial_monthly | 8          | OZF (8)                                | 100494  | 80478   | 20016     | 0                     | 10            | 2878      |
| 2027   | serial_monthly | 2          | OZF (2)                                | 9248    | 7382    | 1866      | 0                     | 0             | 274       |
| 2017   | wednesday      | 27         | WF1 (6), WF2 (7), WF3 (7), WF4 (7)     | 32242   | 22388   | 9854      | 0                     | 0             | 1396      |
| 2018   | wednesday      | 49         | WF1 (13), WF2 (12), WF3 (12), WF4 (12) | 57560   | 39842   | 17718     | 0                     | 10            | 1366      |
| 2019   | wednesday      | 49         | WF1 (13), WF2 (12), WF3 (12), WF4 (12) | 48922   | 33784   | 15138     | 0                     | 18            | 1118      |
| 2020   | wednesday      | 47         | WF1 (11), WF2 (12), WF3 (12), WF4 (12) | 45386   | 31588   | 13798     | 0                     | 110           | 1902      |
| 2021   | wednesday      | 48         | WF1 (12), WF2 (12), WF3 (12), WF4 (12) | 46892   | 32562   | 14330     | 0                     | 4             | 1394      |
| 2022   | wednesday      | 48         | WF1 (12), WF2 (12), WF3 (12), WF4 (12) | 48602   | 33436   | 15166     | 0                     | 36            | 1456      |
| 2023   | wednesday      | 48         | WF1 (12), WF2 (12), WF3 (12), WF4 (12) | 48506   | 33356   | 15150     | 0                     | 12            | 1246      |
| 2024   | wednesday      | 49         | WF1 (13), WF2 (12), WF3 (12), WF4 (12) | 48038   | 32809   | 15229     | 0                     | 16            | 1316      |
| 2025   | wednesday      | 47         | WF1 (11), WF2 (12), WF3 (12), WF4 (12) | 46166   | 31490   | 14676     | 0                     | 6             | 1616      |
| 2026   | wednesday      | 46         | WF1 (12), WF2 (12), WF3 (11), WF4 (11) | 44020   | 30615   | 13405     | 0                     | 10            | 1634      |

### ZN

| Year   | Family         | Expiries   | Globex option roots (expiries)         | Marks   | Final   | Prelim.   | Unknown publication   | Theoretical   | Missing   |
|:-------|:---------------|:-----------|:---------------------------------------|:--------|:--------|:----------|:----------------------|:--------------|:----------|
| 2011   | friday         | 26         | ZN1 (11), ZN2 (11), ZN4 (4)            | 100688  | 78      | 0         | 100610                | 0             | 4796      |
| 2012   | friday         | 27         | ZN1 (12), ZN2 (12), ZN4 (3)            | 107584  | 3292    | 0         | 104292                | 0             | 2704      |
| 2013   | friday         | 26         | ZN1 (12), ZN2 (12), ZN4 (2)            | 103404  | 1834    | 0         | 101570                | 0             | 878       |
| 2014   | friday         | 28         | ZN1 (12), ZN2 (12), ZN4 (4)            | 107366  | 13      | 0         | 107353                | 0             | 5588      |
| 2015   | friday         | 28         | ZN1 (13), ZN2 (12), ZN4 (3)            | 112238  | 8062    | 2476      | 101700                | 2476          | 2792      |
| 2016   | friday         | 26         | ZN1 (11), ZN2 (12), ZN4 (3)            | 186144  | 149044  | 37100     | 0                     | 16133         | 3830      |
| 2017   | friday         | 26         | ZN1 (12), ZN2 (12), ZN4 (2)            | 205644  | 163638  | 42006     | 0                     | 6286          | 5048      |
| 2018   | friday         | 27         | ZN1 (12), ZN2 (12), ZN4 (3)            | 212876  | 169340  | 43536     | 0                     | 6             | 5308      |
| 2019   | friday         | 26         | ZN1 (12), ZN2 (12), ZN4 (2)            | 117022  | 92864   | 24158     | 0                     | 10            | 2924      |
| 2020   | friday         | 28         | ZN1 (13), ZN2 (12), ZN4 (3)            | 113254  | 89872   | 23382     | 0                     | 6             | 3990      |
| 2021   | friday         | 25         | ZN1 (11), ZN2 (12), ZN4 (2)            | 102190  | 81434   | 20756     | 0                     | 2             | 2490      |
| 2022   | friday         | 28         | ZN1 (12), ZN2 (12), ZN4 (4)            | 118958  | 94332   | 24626     | 0                     | 32            | 3074      |
| 2023   | friday         | 26         | ZN1 (12), ZN2 (12), ZN4 (2)            | 108498  | 85766   | 22732     | 0                     | 6             | 2984      |
| 2024   | friday         | 26         | ZN1 (12), ZN2 (12), ZN4 (2)            | 105826  | 83287   | 22539     | 0                     | 4             | 3372      |
| 2025   | friday         | 28         | ZN1 (12), ZN2 (12), ZN4 (4)            | 113630  | 89435   | 24195     | 0                     | 0             | 3558      |
| 2026   | friday         | 28         | ZN1 (13), ZN2 (12), ZN4 (3)            | 106340  | 84697   | 21643     | 0                     | 8             | 3598      |
| 2010   | quarterly      | 2          | OZN (2)                                | 46924   | 0       | 0         | 46924                 | 0             | 1058      |
| 2011   | quarterly      | 5          | OZN (5)                                | 221305  | 32      | 0         | 221273                | 0             | 7393      |
| 2012   | quarterly      | 4          | OZN (4)                                | 267056  | 79738   | 0         | 187318                | 0             | 29190     |
| 2013   | quarterly      | 4          | OZN (4)                                | 234314  | 118380  | 0         | 115934                | 0             | 35320     |
| 2014   | quarterly      | 4          | OZN (4)                                | 231797  | 121011  | 0         | 110786                | 0             | 39549     |
| 2015   | quarterly      | 4          | OZN (4)                                | 232067  | 94924   | 230       | 136913                | 230           | 37333     |
| 2016   | quarterly      | 4          | OZN (4)                                | 230497  | 174693  | 22416     | 33388                 | 30747         | 28391     |
| 2017   | quarterly      | 4          | OZN (4)                                | 143500  | 117073  | 26427     | 0                     | 16439         | 29856     |
| 2018   | quarterly      | 4          | OZN (4)                                | 108212  | 86044   | 22168     | 0                     | 20            | 60836     |
| 2019   | quarterly      | 4          | OZN (4)                                | 115134  | 91444   | 23690     | 0                     | 4             | 55136     |
| 2020   | quarterly      | 4          | OZN (4)                                | 131732  | 105250  | 26482     | 0                     | 280           | 51588     |
| 2021   | quarterly      | 4          | OZN (4)                                | 129726  | 103526  | 26200     | 0                     | 24            | 42072     |
| 2022   | quarterly      | 4          | OZN (4)                                | 151870  | 121158  | 30712     | 0                     | 22            | 28780     |
| 2023   | quarterly      | 4          | OZN (4)                                | 171634  | 135724  | 35910     | 0                     | 8             | 10156     |
| 2024   | quarterly      | 4          | OZN (4)                                | 169182  | 134278  | 34904     | 0                     | 28            | 7330      |
| 2025   | quarterly      | 4          | OZN (4)                                | 168022  | 131436  | 36586     | 0                     | 0             | 4222      |
| 2026   | quarterly      | 4          | OZN (4)                                | 161772  | 129276  | 32496     | 0                     | 0             | 4048      |
| 2027   | quarterly      | 2          | OZN (2)                                | 34846   | 27940   | 6906      | 0                     | 0             | 1062      |
| 2010   | serial_monthly | 5          | OZN (5)                                | 52614   | 0       | 0         | 52614                 | 0             | 1122      |
| 2011   | serial_monthly | 8          | OZN (8)                                | 113438  | 52      | 0         | 113386                | 0             | 2758      |
| 2012   | serial_monthly | 8          | OZN (8)                                | 107612  | 3722    | 0         | 103890                | 0             | 3208      |
| 2013   | serial_monthly | 8          | OZN (8)                                | 107168  | 628     | 0         | 106540                | 0             | 208       |
| 2014   | serial_monthly | 8          | OZN (8)                                | 102764  | 416     | 0         | 102348                | 0             | 4488      |
| 2015   | serial_monthly | 8          | OZN (8)                                | 149165  | 19266   | 1296      | 128603                | 1296          | 7515      |
| 2016   | serial_monthly | 8          | OZN (8)                                | 186880  | 142508  | 32828     | 11544                 | 24946         | 9050      |
| 2017   | serial_monthly | 8          | OZN (8)                                | 182418  | 145338  | 37080     | 0                     | 5315          | 19730     |
| 2018   | serial_monthly | 8          | OZN (8)                                | 161568  | 128200  | 33368     | 0                     | 14            | 36792     |
| 2019   | serial_monthly | 8          | OZN (8)                                | 166080  | 131760  | 34320     | 0                     | 6             | 39080     |
| 2020   | serial_monthly | 8          | OZN (8)                                | 185662  | 147806  | 37856     | 0                     | 76            | 24262     |
| 2021   | serial_monthly | 8          | OZN (8)                                | 181038  | 144398  | 36640     | 0                     | 10            | 19718     |
| 2022   | serial_monthly | 8          | OZN (8)                                | 193192  | 153482  | 39710     | 0                     | 16            | 16206     |
| 2023   | serial_monthly | 8          | OZN (8)                                | 203394  | 161054  | 42340     | 0                     | 18            | 5720      |
| 2024   | serial_monthly | 8          | OZN (8)                                | 202038  | 159907  | 42131     | 0                     | 2             | 5858      |
| 2025   | serial_monthly | 8          | OZN (8)                                | 198020  | 155478  | 42542     | 0                     | 1             | 5766      |
| 2026   | serial_monthly | 8          | OZN (8)                                | 187440  | 150220  | 37220     | 0                     | 2             | 5882      |
| 2027   | serial_monthly | 2          | OZN (2)                                | 14620   | 11686   | 2934      | 0                     | 0             | 424       |
| 2017   | wednesday      | 27         | WY1 (6), WY2 (7), WY3 (7), WY4 (7)     | 106830  | 74694   | 32136     | 0                     | 406           | 5694      |
| 2018   | wednesday      | 49         | WY1 (13), WY2 (12), WY3 (12), WY4 (12) | 187424  | 129640  | 57784     | 0                     | 414           | 4862      |
| 2019   | wednesday      | 49         | WY1 (13), WY2 (12), WY3 (12), WY4 (12) | 105374  | 72658   | 32716     | 0                     | 232           | 2458      |
| 2020   | wednesday      | 47         | WY1 (11), WY2 (12), WY3 (12), WY4 (12) | 94162   | 65730   | 28432     | 0                     | 228           | 3332      |
| 2021   | wednesday      | 48         | WY1 (12), WY2 (12), WY3 (12), WY4 (12) | 96472   | 67076   | 29396     | 0                     | 12            | 2676      |
| 2022   | wednesday      | 48         | WY1 (12), WY2 (12), WY3 (12), WY4 (12) | 98826   | 68188   | 30638     | 0                     | 58            | 2542      |
| 2023   | wednesday      | 48         | WY1 (12), WY2 (12), WY3 (12), WY4 (12) | 97912   | 67322   | 30590     | 0                     | 18            | 2716      |
| 2024   | wednesday      | 49         | WY1 (13), WY2 (12), WY3 (12), WY4 (12) | 97890   | 66815   | 31075     | 0                     | 14            | 2894      |
| 2025   | wednesday      | 47         | WY1 (11), WY2 (12), WY3 (12), WY4 (12) | 94808   | 64876   | 29932     | 0                     | 6             | 2700      |
| 2026   | wednesday      | 46         | WY1 (12), WY2 (12), WY3 (11), WY4 (11) | 89588   | 62341   | 27247     | 0                     | 12            | 3330      |

## Fixed-entry ATM settlement paths and entry quantities

### ZB

| Year   | Family         | Entry DTE   | Eligible   | Censored   | Complete   | Complete %   | No flagged theory   | With daily delta   | OI median   | OI n   | Volume median   | Volume n   |
|:-------|:---------------|:------------|:-----------|:-----------|:-----------|:-------------|:--------------------|:-------------------|:------------|:-------|:----------------|:-----------|
| 2011   | friday         | 5-45        | 25         | 0          | 22         | 88.0         | 22                  | 22                 | 110.5       | 2      | 110.5           | 2          |
| 2011   | friday         | 5-14        | 25         | 0          | 23         | 92.0         | 23                  | 23                 | 205.0       | 2      | 0.0             | 2          |
| 2011   | friday         | 15-30       | 24         | 0          | 21         | 87.5         | 21                  | 21                 | 110.5       | 2      | 110.5           | 2          |
| 2011   | friday         | 31-45       | 2          | 0          | 1          | 50.0         | 1                   | 1                  |             | 0      |                 | 0          |
| 2012   | friday         | 5-45        | 27         | 0          | 20         | 74.1         | 20                  | 20                 |             | 0      |                 | 0          |
| 2012   | friday         | 5-14        | 27         | 0          | 26         | 96.3         | 26                  | 26                 |             | 0      |                 | 0          |
| 2012   | friday         | 15-30       | 27         | 0          | 20         | 74.1         | 20                  | 20                 |             | 0      |                 | 0          |
| 2013   | friday         | 5-45        | 26         | 0          | 20         | 76.9         | 20                  | 20                 | 87.5        | 2      | 87.5            | 2          |
| 2013   | friday         | 5-14        | 26         | 0          | 21         | 80.8         | 21                  | 21                 | 26.5        | 2      | 25.0            | 2          |
| 2013   | friday         | 15-30       | 26         | 0          | 20         | 76.9         | 20                  | 20                 | 87.5        | 2      | 87.5            | 2          |
| 2014   | friday         | 5-45        | 28         | 0          | 20         | 71.4         | 20                  | 20                 | 11.0        | 9      | 11.0            | 9          |
| 2014   | friday         | 5-14        | 28         | 0          | 24         | 85.7         | 24                  | 24                 | 135.5       | 4      | 53.5            | 4          |
| 2014   | friday         | 15-30       | 28         | 0          | 20         | 71.4         | 20                  | 20                 | 11.0        | 9      | 11.0            | 9          |
| 2015   | friday         | 5-45        | 28         | 0          | 28         | 100.0        | 24                  | 24                 | 40.0        | 16     | 43.0            | 16         |
| 2015   | friday         | 5-14        | 28         | 0          | 28         | 100.0        | 24                  | 24                 | 325.0       | 3      | 1.0             | 3          |
| 2015   | friday         | 15-30       | 28         | 0          | 28         | 100.0        | 24                  | 24                 | 40.0        | 16     | 43.0            | 16         |
| 2016   | friday         | 5-45        | 26         | 0          | 25         | 96.2         | 0                   | 0                  | 183.0       | 8      | 183.0           | 8          |
| 2016   | friday         | 5-14        | 26         | 0          | 25         | 96.2         | 0                   | 0                  | 110.5       | 4      | 17.0            | 4          |
| 2016   | friday         | 15-30       | 26         | 0          | 25         | 96.2         | 0                   | 0                  | 183.0       | 8      | 183.0           | 8          |
| 2017   | friday         | 5-45        | 26         | 0          | 25         | 96.2         | 12                  | 12                 | 30.0        | 8      | 30.0            | 8          |
| 2017   | friday         | 5-14        | 26         | 0          | 26         | 100.0        | 15                  | 15                 | 155.5       | 4      | 60.5            | 4          |
| 2017   | friday         | 15-30       | 26         | 0          | 25         | 96.2         | 12                  | 12                 | 30.0        | 8      | 30.0            | 8          |
| 2018   | friday         | 5-45        | 27         | 0          | 27         | 100.0        | 27                  | 27                 | 20.0        | 7      | 22.0            | 7          |
| 2018   | friday         | 5-14        | 27         | 0          | 27         | 100.0        | 27                  | 27                 | 139.0       | 4      | 42.0            | 4          |
| 2018   | friday         | 15-30       | 27         | 0          | 27         | 100.0        | 27                  | 27                 | 20.0        | 7      | 22.0            | 7          |
| 2019   | friday         | 5-45        | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 56.5        | 8      | 56.5            | 8          |
| 2019   | friday         | 5-14        | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 288.5       | 2      | 3.5             | 2          |
| 2019   | friday         | 15-30       | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 56.5        | 8      | 56.5            | 8          |
| 2020   | friday         | 5-45        | 28         | 0          | 25         | 89.3         | 25                  | 25                 |             | 0      |                 | 0          |
| 2020   | friday         | 5-14        | 28         | 0          | 26         | 92.9         | 26                  | 26                 | 481.0       | 3      | 2.0             | 3          |
| 2020   | friday         | 15-30       | 28         | 0          | 25         | 89.3         | 25                  | 25                 |             | 0      |                 | 0          |
| 2021   | friday         | 5-45        | 25         | 0          | 25         | 100.0        | 25                  | 25                 | 6.0         | 9      | 6.0             | 9          |
| 2021   | friday         | 5-14        | 25         | 0          | 25         | 100.0        | 25                  | 25                 | 503.5       | 2      | 164.0           | 2          |
| 2021   | friday         | 15-30       | 25         | 0          | 25         | 100.0        | 25                  | 25                 | 6.0         | 9      | 6.0             | 9          |
| 2022   | friday         | 5-45        | 28         | 0          | 28         | 100.0        | 28                  | 28                 | 2.5         | 4      | 2.5             | 4          |
| 2022   | friday         | 5-14        | 28         | 0          | 28         | 100.0        | 28                  | 28                 | 1240.5      | 2      | 22.0            | 2          |
| 2022   | friday         | 15-30       | 28         | 0          | 28         | 100.0        | 28                  | 28                 | 2.5         | 4      | 2.5             | 4          |
| 2023   | friday         | 5-45        | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 2.0         | 9      | 2.0             | 9          |
| 2023   | friday         | 5-14        | 26         | 0          | 26         | 100.0        | 26                  | 26                 |             | 0      |                 | 0          |
| 2023   | friday         | 15-30       | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 2.0         | 9      | 2.0             | 9          |
| 2024   | friday         | 5-45        | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 2.0         | 16     | 2.0             | 16         |
| 2024   | friday         | 5-14        | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 346.0       | 2      | 394.0           | 2          |
| 2024   | friday         | 15-30       | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 2.0         | 16     | 2.0             | 16         |
| 2025   | friday         | 5-45        | 28         | 0          | 28         | 100.0        | 28                  | 28                 | 4.5         | 12     | 1.5             | 12         |
| 2025   | friday         | 5-14        | 28         | 0          | 28         | 100.0        | 28                  | 28                 | 870.0       | 2      | 763.0           | 2          |
| 2025   | friday         | 15-30       | 28         | 0          | 28         | 100.0        | 28                  | 28                 | 4.5         | 12     | 1.5             | 12         |
| 2026   | friday         | 5-45        | 26         | 2          | 25         | 96.2         | 25                  | 25                 | 35.0        | 21     | 35.0            | 21         |
| 2026   | friday         | 5-14        | 25         | 2          | 25         | 100.0        | 25                  | 25                 | 543.0       | 2      | 309.0           | 2          |
| 2026   | friday         | 15-30       | 26         | 2          | 25         | 96.2         | 25                  | 25                 | 35.0        | 21     | 35.0            | 21         |
| 2010   | quarterly      | 5-45        | 2          | 0          | 2          | 100.0        | 2                   | 2                  | 3163.0      | 4      | 1000.5          | 4          |
| 2010   | quarterly      | 5-14        | 2          | 0          | 2          | 100.0        | 2                   | 2                  |             | 0      |                 | 0          |
| 2010   | quarterly      | 15-30       | 2          | 0          | 2          | 100.0        | 2                   | 2                  | 8691.0      | 4      | 2709.5          | 4          |
| 2010   | quarterly      | 31-45       | 2          | 0          | 2          | 100.0        | 2                   | 2                  | 3163.0      | 4      | 1000.5          | 4          |
| 2011   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 4797.5      | 8      | 557.5           | 8          |
| 2011   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |             | 0      |                 | 0          |
| 2011   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 6598.5      | 8      | 461.0           | 8          |
| 2011   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 4797.5      | 8      | 557.5           | 8          |
| 2012   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 6451.5      | 8      | 428.0           | 8          |
| 2012   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |             | 0      |                 | 0          |
| 2012   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 14687.5     | 8      | 746.5           | 8          |
| 2012   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 6451.5      | 8      | 428.0           | 8          |
| 2013   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 7843.0      | 8      | 1362.5          | 8          |
| 2013   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |             | 0      |                 | 0          |
| 2013   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 3                  | 8541.0      | 8      | 1863.0          | 8          |
| 2013   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 7843.0      | 8      | 1362.5          | 8          |
| 2014   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 6002.0      | 8      | 395.0           | 8          |
| 2014   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |             | 0      |                 | 0          |
| 2014   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 9144.5      | 8      | 711.5           | 8          |
| 2014   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 6002.0      | 8      | 395.0           | 8          |
| 2015   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 3                   | 3                  | 2459.5      | 8      | 848.0           | 8          |
| 2015   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 3                   | 3                  |             | 0      |                 | 0          |
| 2015   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 3                   | 3                  | 5867.5      | 8      | 1460.0          | 8          |
| 2015   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 3                   | 3                  | 2459.5      | 8      | 848.0           | 8          |
| 2016   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 0                   | 0                  | 4560.0      | 8      | 1592.5          | 8          |
| 2016   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 0                   | 0                  |             | 0      |                 | 0          |
| 2016   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 0                   | 0                  | 7669.5      | 8      | 1698.0          | 8          |
| 2016   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 0                   | 0                  | 4560.0      | 8      | 1592.5          | 8          |
| 2017   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 3                   | 3                  | 4580.5      | 8      | 744.0           | 8          |
| 2017   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 3                   | 3                  |             | 0      |                 | 0          |
| 2017   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 3                   | 3                  | 6903.0      | 8      | 3989.0          | 8          |
| 2017   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 3                   | 3                  | 4580.5      | 8      | 744.0           | 8          |
| 2018   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 6651.0      | 8      | 1934.0          | 8          |
| 2018   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |             | 0      |                 | 0          |
| 2018   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 11406.0     | 8      | 3815.5          | 8          |
| 2018   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 6651.0      | 8      | 1934.0          | 8          |
| 2019   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 5904.0      | 8      | 2213.0          | 8          |
| 2019   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |             | 0      |                 | 0          |
| 2019   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 15484.5     | 8      | 3535.5          | 8          |
| 2019   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 5904.0      | 8      | 2213.0          | 8          |
| 2020   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 3516.5      | 8      | 976.5           | 8          |
| 2020   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |             | 0      |                 | 0          |
| 2020   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 4570.5      | 8      | 2727.5          | 8          |
| 2020   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 3516.5      | 8      | 976.5           | 8          |
| 2021   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 7081.0      | 8      | 970.5           | 8          |
| 2021   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |             | 0      |                 | 0          |
| 2021   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 7340.0      | 8      | 1957.0          | 8          |
| 2021   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 7081.0      | 8      | 970.5           | 8          |
| 2022   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 4737.0      | 8      | 907.0           | 8          |
| 2022   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |             | 0      |                 | 0          |
| 2022   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 1542.5      | 8      | 1007.0          | 8          |
| 2022   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 4737.0      | 8      | 907.0           | 8          |
| 2023   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 4894.5      | 8      | 1172.0          | 8          |
| 2023   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |             | 0      |                 | 0          |
| 2023   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 4815.5      | 8      | 1629.5          | 8          |
| 2023   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 4894.5      | 8      | 1172.0          | 8          |
| 2024   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 6210.5      | 8      | 1842.0          | 8          |
| 2024   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |             | 0      |                 | 0          |
| 2024   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 13437.5     | 8      | 3754.5          | 8          |
| 2024   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 6210.5      | 8      | 1842.0          | 8          |
| 2025   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 7492.0      | 8      | 1623.5          | 8          |
| 2025   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |             | 0      |                 | 0          |
| 2025   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 12782.5     | 8      | 4365.5          | 8          |
| 2025   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 7492.0      | 8      | 1623.5          | 8          |
| 2026   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 15503.0     | 8      | 3220.5          | 8          |
| 2026   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |             | 0      |                 | 0          |
| 2026   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 21382.5     | 8      | 4434.5          | 8          |
| 2026   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 15503.0     | 8      | 3220.5          | 8          |
| 2010   | serial_monthly | 5-45        | 4          | 1          | 4          | 100.0        | 4                   | 4                  | 1214.5      | 8      | 131.0           | 8          |
| 2010   | serial_monthly | 5-14        | 5          | 0          | 5          | 100.0        | 5                   | 5                  | 3132.5      | 2      | 856.0           | 2          |
| 2010   | serial_monthly | 15-30       | 4          | 1          | 4          | 100.0        | 4                   | 4                  | 3198.0      | 8      | 630.0           | 8          |
| 2010   | serial_monthly | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 1214.5      | 8      | 131.0           | 8          |
| 2011   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 938.0       | 15     | 50.0            | 15         |
| 2011   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 3371.5      | 2      | 1075.0          | 2          |
| 2011   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 1693.0      | 14     | 237.5           | 14         |
| 2011   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 938.0       | 15     | 50.0            | 15         |
| 2012   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 997.5       | 16     | 47.5            | 16         |
| 2012   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  |             | 0      |                 | 0          |
| 2012   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 3483.5      | 14     | 513.0           | 14         |
| 2012   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 997.5       | 16     | 47.5            | 16         |
| 2013   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 2456.0      | 16     | 680.5           | 16         |
| 2013   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  |             | 0      |                 | 0          |
| 2013   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 3610.0      | 14     | 566.5           | 14         |
| 2013   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 2456.0      | 16     | 680.5           | 16         |
| 2014   | serial_monthly | 5-45        | 8          | 0          | 2          | 25.0         | 2                   | 2                  | 2240.0      | 14     | 116.0           | 14         |
| 2014   | serial_monthly | 5-14        | 8          | 0          | 5          | 62.5         | 5                   | 5                  |             | 0      |                 | 0          |
| 2014   | serial_monthly | 15-30       | 8          | 0          | 4          | 50.0         | 4                   | 4                  | 6971.0      | 12     | 445.5           | 12         |
| 2014   | serial_monthly | 31-45       | 8          | 0          | 2          | 25.0         | 2                   | 2                  | 2240.0      | 14     | 116.0           | 14         |
| 2015   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 7                   | 7                  | 839.5       | 16     | 113.0           | 16         |
| 2015   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 7                   | 7                  | 6657.5      | 2      | 1410.5          | 2          |
| 2015   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 7                   | 7                  | 2205.0      | 14     | 824.5           | 14         |
| 2015   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 7                   | 7                  | 839.5       | 16     | 113.0           | 16         |
| 2016   | serial_monthly | 5-45        | 8          | 0          | 7          | 87.5         | 0                   | 0                  | 2018.5      | 16     | 514.5           | 16         |
| 2016   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 0                   | 0                  | 793.0       | 2      | 431.0           | 2          |
| 2016   | serial_monthly | 15-30       | 8          | 0          | 7          | 87.5         | 0                   | 0                  | 4544.5      | 14     | 743.5           | 14         |
| 2016   | serial_monthly | 31-45       | 8          | 0          | 7          | 87.5         | 0                   | 0                  | 2018.5      | 16     | 514.5           | 16         |
| 2017   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 5                   | 5                  | 3234.0      | 16     | 302.5           | 16         |
| 2017   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 5                   | 5                  |             | 0      |                 | 0          |
| 2017   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 5                   | 5                  | 7377.0      | 16     | 2552.0          | 16         |
| 2017   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 5                   | 5                  | 3234.0      | 16     | 302.5           | 16         |
| 2018   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 3751.0      | 16     | 544.5           | 16         |
| 2018   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  |             | 0      |                 | 0          |
| 2018   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 7205.0      | 16     | 1684.5          | 16         |
| 2018   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 3751.0      | 16     | 544.5           | 16         |
| 2019   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 3404.0      | 16     | 748.0           | 16         |
| 2019   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  |             | 0      |                 | 0          |
| 2019   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 4787.0      | 16     | 1151.0          | 16         |
| 2019   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 3404.0      | 16     | 748.0           | 16         |
| 2020   | serial_monthly | 5-45        | 8          | 0          | 7          | 87.5         | 7                   | 7                  | 1952.5      | 16     | 553.5           | 16         |
| 2020   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 7114.5      | 4      | 371.0           | 4          |
| 2020   | serial_monthly | 15-30       | 8          | 0          | 7          | 87.5         | 7                   | 7                  | 5688.0      | 16     | 857.5           | 16         |
| 2020   | serial_monthly | 31-45       | 8          | 0          | 7          | 87.5         | 7                   | 7                  | 1952.5      | 16     | 553.5           | 16         |
| 2021   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 2949.5      | 16     | 1345.0          | 16         |
| 2021   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 3670.0      | 2      | 556.5           | 2          |
| 2021   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 8092.5      | 16     | 2058.5          | 16         |
| 2021   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 2949.5      | 16     | 1345.0          | 16         |
| 2022   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 1323.0      | 16     | 712.5           | 16         |
| 2022   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  |             | 0      |                 | 0          |
| 2022   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 3501.5      | 16     | 903.0           | 16         |
| 2022   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 1323.0      | 16     | 712.5           | 16         |
| 2023   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 2749.5      | 16     | 1267.5          | 16         |
| 2023   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  |             | 0      |                 | 0          |
| 2023   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 4175.5      | 16     | 1815.0          | 16         |
| 2023   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 2749.5      | 16     | 1267.5          | 16         |
| 2024   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 2144.5      | 16     | 697.5           | 16         |
| 2024   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  |             | 0      |                 | 0          |
| 2024   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 4728.0      | 16     | 1837.0          | 16         |
| 2024   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 2144.5      | 16     | 697.5           | 16         |
| 2025   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 3945.0      | 16     | 1259.0          | 16         |
| 2025   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  |             | 0      |                 | 0          |
| 2025   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 8407.0      | 16     | 1839.5          | 16         |
| 2025   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 3945.0      | 16     | 1259.0          | 16         |
| 2026   | serial_monthly | 5-45        | 7          | 1          | 7          | 100.0        | 7                   | 7                  | 6390.5      | 14     | 1501.5          | 14         |
| 2026   | serial_monthly | 5-14        | 7          | 0          | 7          | 100.0        | 7                   | 7                  |             | 0      |                 | 0          |
| 2026   | serial_monthly | 15-30       | 7          | 1          | 7          | 100.0        | 7                   | 7                  | 6217.5      | 14     | 1726.5          | 14         |
| 2026   | serial_monthly | 31-45       | 7          | 1          | 7          | 100.0        | 7                   | 7                  | 6390.5      | 14     | 1501.5          | 14         |
| 2017   | wednesday      | 5-45        | 27         | 0          | 23         | 85.2         | 23                  | 23                 |             | 0      |                 | 0          |
| 2017   | wednesday      | 5-14        | 27         | 0          | 23         | 85.2         | 23                  | 23                 |             | 0      |                 | 0          |
| 2017   | wednesday      | 15-30       | 2          | 0          | 1          | 50.0         | 1                   | 1                  |             | 0      |                 | 0          |
| 2018   | wednesday      | 5-45        | 48         | 0          | 47         | 97.9         | 47                  | 46                 | 30.0        | 2      | 30.0            | 2          |
| 2018   | wednesday      | 5-14        | 48         | 0          | 47         | 97.9         | 47                  | 46                 | 30.0        | 2      | 30.0            | 2          |
| 2019   | wednesday      | 5-45        | 49         | 0          | 47         | 95.9         | 47                  | 44                 | 43.0        | 4      | 43.0            | 4          |
| 2019   | wednesday      | 5-14        | 49         | 0          | 47         | 95.9         | 47                  | 44                 | 43.0        | 4      | 43.0            | 4          |
| 2020   | wednesday      | 5-45        | 47         | 0          | 45         | 95.7         | 45                  | 45                 |             | 0      |                 | 0          |
| 2020   | wednesday      | 5-14        | 47         | 0          | 45         | 95.7         | 45                  | 45                 |             | 0      |                 | 0          |
| 2021   | wednesday      | 5-45        | 48         | 0          | 48         | 100.0        | 48                  | 48                 | 2.0         | 2      | 2.0             | 2          |
| 2021   | wednesday      | 5-14        | 48         | 0          | 48         | 100.0        | 48                  | 48                 | 2.0         | 2      | 2.0             | 2          |
| 2022   | wednesday      | 5-45        | 48         | 0          | 46         | 95.8         | 46                  | 46                 | 11.5        | 4      | 11.5            | 4          |
| 2022   | wednesday      | 5-14        | 48         | 0          | 46         | 95.8         | 46                  | 46                 | 11.5        | 4      | 11.5            | 4          |
| 2023   | wednesday      | 5-45        | 48         | 0          | 48         | 100.0        | 48                  | 48                 | 50.0        | 4      | 50.0            | 4          |
| 2023   | wednesday      | 5-14        | 48         | 0          | 48         | 100.0        | 48                  | 48                 | 50.0        | 4      | 50.0            | 4          |
| 2024   | wednesday      | 5-45        | 49         | 0          | 49         | 100.0        | 49                  | 46                 | 105.5       | 2      | 105.5           | 2          |
| 2024   | wednesday      | 5-14        | 49         | 0          | 49         | 100.0        | 49                  | 46                 | 105.5       | 2      | 105.5           | 2          |
| 2025   | wednesday      | 5-45        | 47         | 0          | 46         | 97.9         | 46                  | 45                 | 16.0        | 7      | 16.0            | 7          |
| 2025   | wednesday      | 5-14        | 47         | 0          | 46         | 97.9         | 46                  | 45                 | 16.0        | 7      | 16.0            | 7          |
| 2026   | wednesday      | 5-45        | 44         | 2          | 44         | 100.0        | 44                  | 44                 | 4.0         | 6      | 4.0             | 6          |
| 2026   | wednesday      | 5-14        | 44         | 2          | 44         | 100.0        | 44                  | 44                 | 4.0         | 6      | 4.0             | 6          |

### ZF

| Year   | Family         | Entry DTE   | Eligible   | Censored   | Complete   | Complete %   | No flagged theory   | With daily delta   | OI median   | OI n   | Volume median   | Volume n   |
|:-------|:---------------|:------------|:-----------|:-----------|:-----------|:-------------|:--------------------|:-------------------|:------------|:-------|:----------------|:-----------|
| 2011   | friday         | 5-45        | 25         | 0          | 21         | 84.0         | 21                  | 21                 |             | 0      |                 | 0          |
| 2011   | friday         | 5-14        | 25         | 0          | 21         | 84.0         | 21                  | 21                 |             | 0      |                 | 0          |
| 2011   | friday         | 15-30       | 24         | 0          | 20         | 83.3         | 20                  | 20                 |             | 0      |                 | 0          |
| 2011   | friday         | 31-45       | 1          | 0          | 1          | 100.0        | 1                   | 1                  |             | 0      |                 | 0          |
| 2012   | friday         | 5-45        | 27         | 0          | 8          | 29.6         | 8                   | 8                  |             | 0      |                 | 0          |
| 2012   | friday         | 5-14        | 27         | 0          | 14         | 51.9         | 14                  | 14                 |             | 0      |                 | 0          |
| 2012   | friday         | 15-30       | 27         | 0          | 8          | 29.6         | 8                   | 8                  |             | 0      |                 | 0          |
| 2013   | friday         | 5-45        | 26         | 0          | 14         | 53.8         | 14                  | 14                 |             | 0      |                 | 0          |
| 2013   | friday         | 5-14        | 26         | 0          | 20         | 76.9         | 20                  | 20                 |             | 0      |                 | 0          |
| 2013   | friday         | 15-30       | 26         | 0          | 14         | 53.8         | 14                  | 14                 |             | 0      |                 | 0          |
| 2014   | friday         | 5-45        | 28         | 0          | 20         | 71.4         | 20                  | 20                 | 100.0       | 15     | 100.0           | 15         |
| 2014   | friday         | 5-14        | 28         | 0          | 24         | 85.7         | 24                  | 24                 | 300.0       | 3      | 73.0            | 3          |
| 2014   | friday         | 15-30       | 28         | 0          | 20         | 71.4         | 20                  | 20                 | 100.0       | 15     | 100.0           | 15         |
| 2015   | friday         | 5-45        | 28         | 0          | 28         | 100.0        | 24                  | 24                 | 52.0        | 20     | 52.0            | 20         |
| 2015   | friday         | 5-14        | 28         | 0          | 28         | 100.0        | 24                  | 24                 | 250.5       | 4      | 223.5           | 4          |
| 2015   | friday         | 15-30       | 28         | 0          | 28         | 100.0        | 24                  | 24                 | 52.0        | 20     | 52.0            | 20         |
| 2016   | friday         | 5-45        | 26         | 0          | 26         | 100.0        | 0                   | 0                  | 55.0        | 16     | 55.0            | 16         |
| 2016   | friday         | 5-14        | 26         | 0          | 26         | 100.0        | 0                   | 0                  | 482.0       | 4      | 13.0            | 4          |
| 2016   | friday         | 15-30       | 26         | 0          | 26         | 100.0        | 0                   | 0                  | 55.0        | 16     | 55.0            | 16         |
| 2017   | friday         | 5-45        | 26         | 0          | 26         | 100.0        | 15                  | 15                 | 175.0       | 10     | 175.0           | 10         |
| 2017   | friday         | 5-14        | 26         | 0          | 26         | 100.0        | 15                  | 15                 | 843.5       | 4      | 55.5            | 4          |
| 2017   | friday         | 15-30       | 26         | 0          | 26         | 100.0        | 15                  | 15                 | 175.0       | 10     | 175.0           | 10         |
| 2018   | friday         | 5-45        | 27         | 0          | 27         | 100.0        | 27                  | 27                 | 123.0       | 5      | 123.0           | 5          |
| 2018   | friday         | 5-14        | 27         | 0          | 27         | 100.0        | 27                  | 27                 | 911.5       | 4      | 68.0            | 4          |
| 2018   | friday         | 15-30       | 27         | 0          | 27         | 100.0        | 27                  | 27                 | 123.0       | 5      | 123.0           | 5          |
| 2019   | friday         | 5-45        | 26         | 0          | 25         | 96.2         | 25                  | 25                 | 91.5        | 6      | 91.5            | 6          |
| 2019   | friday         | 5-14        | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 938.0       | 2      | 1.5             | 2          |
| 2019   | friday         | 15-30       | 26         | 0          | 25         | 96.2         | 25                  | 25                 | 91.5        | 6      | 91.5            | 6          |
| 2020   | friday         | 5-45        | 28         | 0          | 24         | 85.7         | 24                  | 24                 | 100.0       | 5      | 100.0           | 5          |
| 2020   | friday         | 5-14        | 28         | 0          | 26         | 92.9         | 26                  | 26                 | 354.5       | 4      | 0.0             | 4          |
| 2020   | friday         | 15-30       | 28         | 0          | 24         | 85.7         | 24                  | 24                 | 100.0       | 5      | 100.0           | 5          |
| 2021   | friday         | 5-45        | 25         | 0          | 23         | 92.0         | 23                  | 23                 | 58.0        | 4      | 58.0            | 4          |
| 2021   | friday         | 5-14        | 25         | 0          | 25         | 100.0        | 25                  | 25                 | 712.5       | 2      | 0.0             | 2          |
| 2021   | friday         | 15-30       | 25         | 0          | 23         | 92.0         | 23                  | 23                 | 58.0        | 4      | 58.0            | 4          |
| 2022   | friday         | 5-45        | 28         | 0          | 27         | 96.4         | 27                  | 27                 | 25.0        | 3      | 25.0            | 3          |
| 2022   | friday         | 5-14        | 28         | 0          | 28         | 100.0        | 28                  | 28                 | 181.0       | 2      | 0.0             | 2          |
| 2022   | friday         | 15-30       | 28         | 0          | 27         | 96.4         | 27                  | 27                 | 25.0        | 3      | 25.0            | 3          |
| 2023   | friday         | 5-45        | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 117.0       | 8      | 117.0           | 8          |
| 2023   | friday         | 5-14        | 26         | 0          | 26         | 100.0        | 26                  | 26                 |             | 0      |                 | 0          |
| 2023   | friday         | 15-30       | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 117.0       | 8      | 117.0           | 8          |
| 2024   | friday         | 5-45        | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 100.0       | 5      | 100.0           | 5          |
| 2024   | friday         | 5-14        | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 4027.0      | 2      | 2462.0          | 2          |
| 2024   | friday         | 15-30       | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 100.0       | 5      | 100.0           | 5          |
| 2025   | friday         | 5-45        | 28         | 0          | 28         | 100.0        | 28                  | 28                 | 100.0       | 3      | 100.0           | 3          |
| 2025   | friday         | 5-14        | 28         | 0          | 28         | 100.0        | 28                  | 28                 | 622.5       | 2      | 218.0           | 2          |
| 2025   | friday         | 15-30       | 28         | 0          | 28         | 100.0        | 28                  | 28                 | 100.0       | 3      | 100.0           | 3          |
| 2026   | friday         | 5-45        | 26         | 2          | 25         | 96.2         | 25                  | 25                 | 89.5        | 10     | 89.5            | 10         |
| 2026   | friday         | 5-14        | 25         | 2          | 25         | 100.0        | 25                  | 25                 | 984.5       | 2      | 223.0           | 2          |
| 2026   | friday         | 15-30       | 26         | 2          | 25         | 96.2         | 25                  | 25                 | 89.5        | 10     | 89.5            | 10         |
| 2010   | quarterly      | 5-45        | 2          | 0          | 2          | 100.0        | 2                   | 2                  | 5034.0      | 4      | 75.0            | 4          |
| 2010   | quarterly      | 5-14        | 2          | 0          | 2          | 100.0        | 2                   | 2                  |             | 0      |                 | 0          |
| 2010   | quarterly      | 15-30       | 2          | 0          | 2          | 100.0        | 2                   | 2                  | 15611.0     | 4      | 2060.5          | 4          |
| 2010   | quarterly      | 31-45       | 2          | 0          | 2          | 100.0        | 2                   | 2                  | 5034.0      | 4      | 75.0            | 4          |
| 2011   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 9386.0      | 8      | 725.0           | 8          |
| 2011   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |             | 0      |                 | 0          |
| 2011   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 18039.5     | 8      | 1936.5          | 8          |
| 2011   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 9386.0      | 8      | 725.0           | 8          |
| 2012   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 12267.0     | 8      | 774.0           | 8          |
| 2012   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |             | 0      |                 | 0          |
| 2012   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 24152.5     | 8      | 6411.5          | 8          |
| 2012   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 12267.0     | 8      | 774.0           | 8          |
| 2013   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 15577.0     | 8      | 2510.5          | 8          |
| 2013   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |             | 0      |                 | 0          |
| 2013   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 17107.5     | 8      | 2041.5          | 8          |
| 2013   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 15577.0     | 8      | 2510.5          | 8          |
| 2014   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 14266.0     | 8      | 535.0           | 8          |
| 2014   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |             | 0      |                 | 0          |
| 2014   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 13715.5     | 8      | 2078.5          | 8          |
| 2014   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 14266.0     | 8      | 535.0           | 8          |
| 2015   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 3                   | 3                  | 4621.0      | 8      | 2496.0          | 8          |
| 2015   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 3                   | 3                  |             | 0      |                 | 0          |
| 2015   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 3                   | 3                  | 11784.0     | 8      | 1355.0          | 8          |
| 2015   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 3                   | 3                  | 4621.0      | 8      | 2496.0          | 8          |
| 2016   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 0                   | 0                  | 3786.0      | 8      | 2098.5          | 8          |
| 2016   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 0                   | 0                  |             | 0      |                 | 0          |
| 2016   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 0                   | 0                  | 7076.0      | 8      | 920.0           | 8          |
| 2016   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 0                   | 0                  | 3786.0      | 8      | 2098.5          | 8          |
| 2017   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 3                   | 3                  | 8844.0      | 8      | 573.5           | 8          |
| 2017   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 3                   | 3                  |             | 0      |                 | 0          |
| 2017   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 3                   | 3                  | 18610.0     | 8      | 3411.0          | 8          |
| 2017   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 3                   | 3                  | 8844.0      | 8      | 573.5           | 8          |
| 2018   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 17634.5     | 8      | 2914.0          | 8          |
| 2018   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |             | 0      |                 | 0          |
| 2018   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 23971.5     | 8      | 6934.5          | 8          |
| 2018   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 17634.5     | 8      | 2914.0          | 8          |
| 2019   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 25763.5     | 8      | 4388.5          | 8          |
| 2019   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |             | 0      |                 | 0          |
| 2019   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 29626.5     | 8      | 6813.0          | 8          |
| 2019   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 25763.5     | 8      | 4388.5          | 8          |
| 2020   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 16047.0     | 8      | 712.5           | 8          |
| 2020   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |             | 0      |                 | 0          |
| 2020   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 16303.0     | 8      | 1962.0          | 8          |
| 2020   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 16047.0     | 8      | 712.5           | 8          |
| 2021   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 26735.0     | 8      | 2899.0          | 8          |
| 2021   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |             | 0      |                 | 0          |
| 2021   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 30185.5     | 8      | 3917.0          | 8          |
| 2021   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 26735.0     | 8      | 2899.0          | 8          |
| 2022   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 8310.5      | 8      | 1536.0          | 8          |
| 2022   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |             | 0      |                 | 0          |
| 2022   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 14012.0     | 8      | 6417.5          | 8          |
| 2022   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 8310.5      | 8      | 1536.0          | 8          |
| 2023   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 8393.5      | 8      | 1520.5          | 8          |
| 2023   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |             | 0      |                 | 0          |
| 2023   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 13754.5     | 8      | 3398.0          | 8          |
| 2023   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 8393.5      | 8      | 1520.5          | 8          |
| 2024   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 6797.5      | 8      | 2782.0          | 8          |
| 2024   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |             | 0      |                 | 0          |
| 2024   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 11121.5     | 8      | 3283.5          | 8          |
| 2024   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 6797.5      | 8      | 2782.0          | 8          |
| 2025   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 9526.5      | 8      | 3377.0          | 8          |
| 2025   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |             | 0      |                 | 0          |
| 2025   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 15999.0     | 8      | 3780.5          | 8          |
| 2025   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 9526.5      | 8      | 3377.0          | 8          |
| 2026   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 18699.0     | 8      | 2596.0          | 8          |
| 2026   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |             | 0      |                 | 0          |
| 2026   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 29478.0     | 8      | 6103.0          | 8          |
| 2026   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 18699.0     | 8      | 2596.0          | 8          |
| 2010   | serial_monthly | 5-45        | 4          | 1          | 4          | 100.0        | 4                   | 4                  | 1937.0      | 7      | 0.0             | 7          |
| 2010   | serial_monthly | 5-14        | 5          | 0          | 5          | 100.0        | 5                   | 5                  | 3781.5      | 2      | 1528.5          | 2          |
| 2010   | serial_monthly | 15-30       | 4          | 1          | 4          | 100.0        | 4                   | 4                  | 3321.0      | 8      | 357.0           | 8          |
| 2010   | serial_monthly | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 1937.0      | 7      | 0.0             | 7          |
| 2011   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 1589.5      | 14     | 251.5           | 14         |
| 2011   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 8842.5      | 2      | 1615.0          | 2          |
| 2011   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 3748.5      | 14     | 834.5           | 14         |
| 2011   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 1589.5      | 14     | 251.5           | 14         |
| 2012   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 1291.0      | 15     | 2.0             | 15         |
| 2012   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  |             | 0      |                 | 0          |
| 2012   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 7741.0      | 13     | 200.0           | 13         |
| 2012   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 1291.0      | 15     | 2.0             | 15         |
| 2013   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 2010.5      | 16     | 50.0            | 16         |
| 2013   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  |             | 0      |                 | 0          |
| 2013   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 5053.0      | 13     | 775.0           | 13         |
| 2013   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 2010.5      | 16     | 50.0            | 16         |
| 2014   | serial_monthly | 5-45        | 8          | 0          | 1          | 12.5         | 1                   | 1                  | 2700.5      | 14     | 622.5           | 14         |
| 2014   | serial_monthly | 5-14        | 8          | 0          | 5          | 62.5         | 5                   | 5                  |             | 0      |                 | 0          |
| 2014   | serial_monthly | 15-30       | 8          | 0          | 3          | 37.5         | 3                   | 3                  | 10273.5     | 12     | 1715.0          | 12         |
| 2014   | serial_monthly | 31-45       | 8          | 0          | 1          | 12.5         | 1                   | 1                  | 2700.5      | 14     | 622.5           | 14         |
| 2015   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 7                   | 7                  | 2259.0      | 16     | 201.5           | 16         |
| 2015   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 7                   | 7                  | 11575.5     | 2      | 1810.0          | 2          |
| 2015   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 7                   | 7                  | 8322.0      | 14     | 2206.0          | 14         |
| 2015   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 7                   | 7                  | 2259.0      | 16     | 201.5           | 16         |
| 2016   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 0                   | 0                  | 3135.0      | 16     | 195.5           | 16         |
| 2016   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 0                   | 0                  | 11018.0     | 2      | 3037.5          | 2          |
| 2016   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 0                   | 0                  | 10899.5     | 14     | 840.0           | 14         |
| 2016   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 0                   | 0                  | 3135.0      | 16     | 195.5           | 16         |
| 2017   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 5                   | 5                  | 3843.5      | 16     | 692.0           | 16         |
| 2017   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 5                   | 5                  |             | 0      |                 | 0          |
| 2017   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 5                   | 5                  | 7664.0      | 16     | 2057.5          | 16         |
| 2017   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 5                   | 5                  | 3843.5      | 16     | 692.0           | 16         |
| 2018   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 9531.0      | 16     | 1774.5          | 16         |
| 2018   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  |             | 0      |                 | 0          |
| 2018   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 15908.0     | 16     | 5119.5          | 16         |
| 2018   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 9531.0      | 16     | 1774.5          | 16         |
| 2019   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 11229.0     | 16     | 635.0           | 16         |
| 2019   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  |             | 0      |                 | 0          |
| 2019   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 14379.0     | 16     | 1929.5          | 16         |
| 2019   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 11229.0     | 16     | 635.0           | 16         |
| 2020   | serial_monthly | 5-45        | 8          | 0          | 7          | 87.5         | 7                   | 7                  | 8036.5      | 16     | 1666.5          | 16         |
| 2020   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 22483.5     | 4      | 713.0           | 4          |
| 2020   | serial_monthly | 15-30       | 8          | 0          | 7          | 87.5         | 7                   | 7                  | 10974.5     | 16     | 2241.0          | 16         |
| 2020   | serial_monthly | 31-45       | 8          | 0          | 7          | 87.5         | 7                   | 7                  | 8036.5      | 16     | 1666.5          | 16         |
| 2021   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 4691.5      | 16     | 360.5           | 16         |
| 2021   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 22451.5     | 2      | 1872.0          | 2          |
| 2021   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 15109.0     | 16     | 1254.0          | 16         |
| 2021   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 4691.5      | 16     | 360.5           | 16         |
| 2022   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 2064.5      | 16     | 398.5           | 16         |
| 2022   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  |             | 0      |                 | 0          |
| 2022   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 13242.5     | 16     | 3146.5          | 16         |
| 2022   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 2064.5      | 16     | 398.5           | 16         |
| 2023   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 5100.5      | 16     | 695.0           | 16         |
| 2023   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  |             | 0      |                 | 0          |
| 2023   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 8774.0      | 16     | 2015.5          | 16         |
| 2023   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 5100.5      | 16     | 695.0           | 16         |
| 2024   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 3237.0      | 16     | 543.5           | 16         |
| 2024   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  |             | 0      |                 | 0          |
| 2024   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 7382.0      | 16     | 949.0           | 16         |
| 2024   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 3237.0      | 16     | 543.5           | 16         |
| 2025   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 8721.0      | 16     | 1564.0          | 16         |
| 2025   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  |             | 0      |                 | 0          |
| 2025   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 12049.5     | 16     | 2106.5          | 16         |
| 2025   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 8721.0      | 16     | 1564.0          | 16         |
| 2026   | serial_monthly | 5-45        | 7          | 1          | 7          | 100.0        | 7                   | 7                  | 12180.0     | 14     | 1755.5          | 14         |
| 2026   | serial_monthly | 5-14        | 7          | 0          | 7          | 100.0        | 7                   | 7                  |             | 0      |                 | 0          |
| 2026   | serial_monthly | 15-30       | 7          | 1          | 7          | 100.0        | 7                   | 7                  | 17926.5     | 14     | 3538.0          | 14         |
| 2026   | serial_monthly | 31-45       | 7          | 1          | 7          | 100.0        | 7                   | 7                  | 12180.0     | 14     | 1755.5          | 14         |
| 2017   | wednesday      | 5-45        | 27         | 0          | 21         | 77.8         | 21                  | 21                 |             | 0      |                 | 0          |
| 2017   | wednesday      | 5-14        | 27         | 0          | 21         | 77.8         | 21                  | 21                 |             | 0      |                 | 0          |
| 2017   | wednesday      | 15-30       | 2          | 0          | 1          | 50.0         | 1                   | 1                  |             | 0      |                 | 0          |
| 2018   | wednesday      | 5-45        | 48         | 0          | 47         | 97.9         | 47                  | 46                 |             | 0      |                 | 0          |
| 2018   | wednesday      | 5-14        | 48         | 0          | 47         | 97.9         | 47                  | 46                 |             | 0      |                 | 0          |
| 2019   | wednesday      | 5-45        | 49         | 0          | 48         | 98.0         | 48                  | 45                 | 196.5       | 4      | 196.5           | 4          |
| 2019   | wednesday      | 5-14        | 49         | 0          | 48         | 98.0         | 48                  | 45                 | 196.5       | 4      | 196.5           | 4          |
| 2020   | wednesday      | 5-45        | 47         | 0          | 41         | 87.2         | 41                  | 41                 |             | 0      |                 | 0          |
| 2020   | wednesday      | 5-14        | 47         | 0          | 41         | 87.2         | 41                  | 41                 |             | 0      |                 | 0          |
| 2021   | wednesday      | 5-45        | 48         | 0          | 47         | 97.9         | 47                  | 47                 | 600.0       | 2      | 600.0           | 2          |
| 2021   | wednesday      | 5-14        | 48         | 0          | 47         | 97.9         | 47                  | 47                 | 600.0       | 2      | 600.0           | 2          |
| 2022   | wednesday      | 5-45        | 48         | 0          | 46         | 95.8         | 46                  | 46                 | 100.0       | 3      | 100.0           | 3          |
| 2022   | wednesday      | 5-14        | 48         | 0          | 46         | 95.8         | 46                  | 46                 | 100.0       | 3      | 100.0           | 3          |
| 2023   | wednesday      | 5-45        | 48         | 0          | 48         | 100.0        | 48                  | 48                 | 149.0       | 2      | 149.0           | 2          |
| 2023   | wednesday      | 5-14        | 48         | 0          | 48         | 100.0        | 48                  | 48                 | 149.0       | 2      | 149.0           | 2          |
| 2024   | wednesday      | 5-45        | 49         | 0          | 49         | 100.0        | 49                  | 46                 | 159.5       | 6      | 159.5           | 6          |
| 2024   | wednesday      | 5-14        | 49         | 0          | 49         | 100.0        | 49                  | 46                 | 159.5       | 6      | 159.5           | 6          |
| 2025   | wednesday      | 5-45        | 47         | 0          | 44         | 93.6         | 44                  | 43                 |             | 0      |                 | 0          |
| 2025   | wednesday      | 5-14        | 47         | 0          | 44         | 93.6         | 44                  | 43                 |             | 0      |                 | 0          |
| 2026   | wednesday      | 5-45        | 44         | 2          | 44         | 100.0        | 44                  | 44                 | 100.0       | 5      | 200.0           | 5          |
| 2026   | wednesday      | 5-14        | 44         | 2          | 44         | 100.0        | 44                  | 44                 | 100.0       | 5      | 200.0           | 5          |

### ZN

| Year   | Family         | Entry DTE   | Eligible   | Censored   | Complete   | Complete %   | No flagged theory   | With daily delta   | OI median   | OI n   | Volume median   | Volume n   |
|:-------|:---------------|:------------|:-----------|:-----------|:-----------|:-------------|:--------------------|:-------------------|:------------|:-------|:----------------|:-----------|
| 2011   | friday         | 5-45        | 26         | 0          | 23         | 88.5         | 23                  | 23                 | 295.0       | 3      | 295.0           | 3          |
| 2011   | friday         | 5-14        | 26         | 0          | 24         | 92.3         | 24                  | 24                 |             | 0      |                 | 0          |
| 2011   | friday         | 15-30       | 24         | 0          | 22         | 91.7         | 22                  | 22                 | 295.0       | 3      | 295.0           | 3          |
| 2011   | friday         | 31-45       | 2          | 0          | 1          | 50.0         | 1                   | 1                  |             | 0      |                 | 0          |
| 2012   | friday         | 5-45        | 27         | 0          | 25         | 92.6         | 25                  | 25                 | 50.0        | 2      | 50.0            | 2          |
| 2012   | friday         | 5-14        | 27         | 0          | 27         | 100.0        | 27                  | 27                 |             | 0      |                 | 0          |
| 2012   | friday         | 15-30       | 27         | 0          | 25         | 92.6         | 25                  | 25                 | 50.0        | 2      | 50.0            | 2          |
| 2013   | friday         | 5-45        | 26         | 0          | 23         | 88.5         | 23                  | 23                 | 200.0       | 5      | 200.0           | 5          |
| 2013   | friday         | 5-14        | 26         | 0          | 23         | 88.5         | 23                  | 23                 | 387.0       | 2      | 12.5            | 2          |
| 2013   | friday         | 15-30       | 26         | 0          | 23         | 88.5         | 23                  | 23                 | 200.0       | 5      | 200.0           | 5          |
| 2014   | friday         | 5-45        | 28         | 0          | 20         | 71.4         | 20                  | 20                 | 250.0       | 34     | 250.0           | 34         |
| 2014   | friday         | 5-14        | 28         | 0          | 24         | 85.7         | 24                  | 24                 | 586.0       | 4      | 280.5           | 4          |
| 2014   | friday         | 15-30       | 28         | 0          | 20         | 71.4         | 20                  | 20                 | 250.0       | 34     | 250.0           | 34         |
| 2015   | friday         | 5-45        | 28         | 0          | 28         | 100.0        | 24                  | 24                 | 175.0       | 36     | 182.0           | 36         |
| 2015   | friday         | 5-14        | 28         | 0          | 28         | 100.0        | 24                  | 24                 | 364.5       | 4      | 120.0           | 4          |
| 2015   | friday         | 15-30       | 28         | 0          | 28         | 100.0        | 24                  | 24                 | 175.0       | 36     | 182.0           | 36         |
| 2016   | friday         | 5-45        | 26         | 0          | 26         | 100.0        | 0                   | 0                  | 101.0       | 27     | 131.0           | 27         |
| 2016   | friday         | 5-14        | 26         | 0          | 26         | 100.0        | 0                   | 0                  | 3658.5      | 4      | 2956.0          | 4          |
| 2016   | friday         | 15-30       | 26         | 0          | 26         | 100.0        | 0                   | 0                  | 101.0       | 27     | 131.0           | 27         |
| 2017   | friday         | 5-45        | 26         | 0          | 26         | 100.0        | 14                  | 14                 | 100.0       | 19     | 100.0           | 19         |
| 2017   | friday         | 5-14        | 26         | 0          | 26         | 100.0        | 15                  | 15                 | 2341.0      | 4      | 626.0           | 4          |
| 2017   | friday         | 15-30       | 26         | 0          | 26         | 100.0        | 14                  | 14                 | 100.0       | 19     | 100.0           | 19         |
| 2018   | friday         | 5-45        | 27         | 0          | 27         | 100.0        | 27                  | 27                 | 102.0       | 15     | 102.0           | 15         |
| 2018   | friday         | 5-14        | 27         | 0          | 27         | 100.0        | 27                  | 27                 | 3636.5      | 4      | 2444.5          | 4          |
| 2018   | friday         | 15-30       | 27         | 0          | 27         | 100.0        | 27                  | 27                 | 102.0       | 15     | 102.0           | 15         |
| 2019   | friday         | 5-45        | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 150.0       | 20     | 150.0           | 20         |
| 2019   | friday         | 5-14        | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 3767.5      | 2      | 151.0           | 2          |
| 2019   | friday         | 15-30       | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 150.0       | 20     | 150.0           | 20         |
| 2020   | friday         | 5-45        | 28         | 0          | 24         | 85.7         | 24                  | 24                 | 198.0       | 10     | 198.0           | 10         |
| 2020   | friday         | 5-14        | 28         | 0          | 26         | 92.9         | 26                  | 26                 | 1755.5      | 4      | 1185.5          | 4          |
| 2020   | friday         | 15-30       | 28         | 0          | 24         | 85.7         | 24                  | 24                 | 198.0       | 10     | 198.0           | 10         |
| 2021   | friday         | 5-45        | 25         | 0          | 25         | 100.0        | 25                  | 25                 | 96.0        | 20     | 96.0            | 20         |
| 2021   | friday         | 5-14        | 25         | 0          | 25         | 100.0        | 25                  | 25                 | 2308.0      | 2      | 531.0           | 2          |
| 2021   | friday         | 15-30       | 25         | 0          | 25         | 100.0        | 25                  | 25                 | 96.0        | 20     | 96.0            | 20         |
| 2022   | friday         | 5-45        | 28         | 0          | 28         | 100.0        | 28                  | 28                 | 110.5       | 10     | 110.5           | 10         |
| 2022   | friday         | 5-14        | 28         | 0          | 28         | 100.0        | 28                  | 28                 | 1844.0      | 2      | 195.5           | 2          |
| 2022   | friday         | 15-30       | 28         | 0          | 28         | 100.0        | 28                  | 28                 | 110.5       | 10     | 110.5           | 10         |
| 2023   | friday         | 5-45        | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 54.0        | 22     | 59.5            | 22         |
| 2023   | friday         | 5-14        | 26         | 0          | 26         | 100.0        | 26                  | 26                 |             | 0      |                 | 0          |
| 2023   | friday         | 15-30       | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 54.0        | 22     | 59.5            | 22         |
| 2024   | friday         | 5-45        | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 44.0        | 26     | 44.0            | 26         |
| 2024   | friday         | 5-14        | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 3040.0      | 2      | 1635.0          | 2          |
| 2024   | friday         | 15-30       | 26         | 0          | 26         | 100.0        | 26                  | 26                 | 44.0        | 26     | 44.0            | 26         |
| 2025   | friday         | 5-45        | 28         | 0          | 28         | 100.0        | 28                  | 28                 | 100.0       | 21     | 100.0           | 21         |
| 2025   | friday         | 5-14        | 28         | 0          | 28         | 100.0        | 28                  | 28                 | 1217.0      | 2      | 710.5           | 2          |
| 2025   | friday         | 15-30       | 28         | 0          | 28         | 100.0        | 28                  | 28                 | 100.0       | 21     | 100.0           | 21         |
| 2026   | friday         | 5-45        | 26         | 2          | 25         | 96.2         | 25                  | 25                 | 193.0       | 35     | 193.0           | 35         |
| 2026   | friday         | 5-14        | 25         | 2          | 25         | 100.0        | 25                  | 25                 | 6313.5      | 2      | 4614.0          | 2          |
| 2026   | friday         | 15-30       | 26         | 2          | 25         | 96.2         | 25                  | 25                 | 193.0       | 35     | 193.0           | 35         |
| 2010   | quarterly      | 5-45        | 2          | 0          | 2          | 100.0        | 2                   | 2                  | 15329.0     | 4      | 2132.5          | 4          |
| 2010   | quarterly      | 5-14        | 2          | 0          | 2          | 100.0        | 2                   | 2                  |             | 0      |                 | 0          |
| 2010   | quarterly      | 15-30       | 2          | 0          | 2          | 100.0        | 2                   | 2                  | 61474.0     | 4      | 7425.0          | 4          |
| 2010   | quarterly      | 31-45       | 2          | 0          | 2          | 100.0        | 2                   | 2                  | 15329.0     | 4      | 2132.5          | 4          |
| 2011   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 17794.0     | 8      | 4301.5          | 8          |
| 2011   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |             | 0      |                 | 0          |
| 2011   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 31870.0     | 8      | 2899.0          | 8          |
| 2011   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 17794.0     | 8      | 4301.5          | 8          |
| 2012   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 16701.0     | 8      | 2922.5          | 8          |
| 2012   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |             | 0      |                 | 0          |
| 2012   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 36031.5     | 8      | 9529.0          | 8          |
| 2012   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 16701.0     | 8      | 2922.5          | 8          |
| 2013   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 29546.5     | 8      | 10768.0         | 8          |
| 2013   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |             | 0      |                 | 0          |
| 2013   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 38000.0     | 8      | 11058.0         | 8          |
| 2013   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 29546.5     | 8      | 10768.0         | 8          |
| 2014   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 42090.5     | 8      | 4482.5          | 8          |
| 2014   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |             | 0      |                 | 0          |
| 2014   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 52418.0     | 8      | 8409.5          | 8          |
| 2014   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 42090.5     | 8      | 4482.5          | 8          |
| 2015   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 3                   | 3                  | 25283.5     | 8      | 5571.5          | 8          |
| 2015   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 3                   | 3                  |             | 0      |                 | 0          |
| 2015   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 3                   | 3                  | 34257.0     | 8      | 7780.0          | 8          |
| 2015   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 3                   | 3                  | 25283.5     | 8      | 5571.5          | 8          |
| 2016   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 0                   | 0                  | 21169.0     | 8      | 5741.0          | 8          |
| 2016   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 0                   | 0                  |             | 0      |                 | 0          |
| 2016   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 0                   | 0                  | 39862.0     | 8      | 12796.5         | 8          |
| 2016   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 0                   | 0                  | 21169.0     | 8      | 5741.0          | 8          |
| 2017   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 3                   | 3                  | 31405.0     | 8      | 8701.0          | 8          |
| 2017   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 3                   | 3                  |             | 0      |                 | 0          |
| 2017   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 3                   | 3                  | 49449.0     | 8      | 16651.0         | 8          |
| 2017   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 3                   | 3                  | 31405.0     | 8      | 8701.0          | 8          |
| 2018   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 38839.5     | 8      | 13702.0         | 8          |
| 2018   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |             | 0      |                 | 0          |
| 2018   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 59908.5     | 8      | 26781.0         | 8          |
| 2018   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 38839.5     | 8      | 13702.0         | 8          |
| 2019   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 31308.5     | 8      | 5278.5          | 8          |
| 2019   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |             | 0      |                 | 0          |
| 2019   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 52147.5     | 8      | 12556.5         | 8          |
| 2019   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 31308.5     | 8      | 5278.5          | 8          |
| 2020   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 35502.0     | 8      | 5461.0          | 8          |
| 2020   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |             | 0      |                 | 0          |
| 2020   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 39940.0     | 8      | 10104.5         | 8          |
| 2020   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 35502.0     | 8      | 5461.0          | 8          |
| 2021   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 43498.5     | 8      | 11030.0         | 8          |
| 2021   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |             | 0      |                 | 0          |
| 2021   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 31412.0     | 8      | 8794.5          | 8          |
| 2021   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 43498.5     | 8      | 11030.0         | 8          |
| 2022   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 20098.5     | 8      | 8883.5          | 8          |
| 2022   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |             | 0      |                 | 0          |
| 2022   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 32465.0     | 8      | 13896.5         | 8          |
| 2022   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 20098.5     | 8      | 8883.5          | 8          |
| 2023   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 21170.0     | 8      | 6898.0          | 8          |
| 2023   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |             | 0      |                 | 0          |
| 2023   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 25991.5     | 8      | 4482.5          | 8          |
| 2023   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 21170.0     | 8      | 6898.0          | 8          |
| 2024   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 22342.5     | 8      | 7370.5          | 8          |
| 2024   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |             | 0      |                 | 0          |
| 2024   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 38161.5     | 8      | 9037.0          | 8          |
| 2024   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 22342.5     | 8      | 7370.5          | 8          |
| 2025   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 39360.5     | 8      | 16437.5         | 8          |
| 2025   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |             | 0      |                 | 0          |
| 2025   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 68130.0     | 8      | 17984.5         | 8          |
| 2025   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 39360.5     | 8      | 16437.5         | 8          |
| 2026   | quarterly      | 5-45        | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 52784.0     | 8      | 16270.5         | 8          |
| 2026   | quarterly      | 5-14        | 4          | 0          | 4          | 100.0        | 4                   | 4                  |             | 0      |                 | 0          |
| 2026   | quarterly      | 15-30       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 76242.5     | 8      | 27983.5         | 8          |
| 2026   | quarterly      | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 52784.0     | 8      | 16270.5         | 8          |
| 2010   | serial_monthly | 5-45        | 4          | 1          | 4          | 100.0        | 4                   | 4                  | 4067.5      | 8      | 1336.5          | 8          |
| 2010   | serial_monthly | 5-14        | 5          | 0          | 5          | 100.0        | 5                   | 5                  | 11396.0     | 2      | 4093.0          | 2          |
| 2010   | serial_monthly | 15-30       | 4          | 1          | 4          | 100.0        | 4                   | 4                  | 5652.5      | 8      | 2872.5          | 8          |
| 2010   | serial_monthly | 31-45       | 4          | 0          | 4          | 100.0        | 4                   | 4                  | 4067.5      | 8      | 1336.5          | 8          |
| 2011   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 4001.5      | 16     | 1040.5          | 16         |
| 2011   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 24211.5     | 2      | 4908.5          | 2          |
| 2011   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 13674.5     | 14     | 4181.0          | 14         |
| 2011   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 4001.5      | 16     | 1040.5          | 16         |
| 2012   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 6358.5      | 16     | 1152.5          | 16         |
| 2012   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  |             | 0      |                 | 0          |
| 2012   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 18115.0     | 14     | 3487.5          | 14         |
| 2012   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 6358.5      | 16     | 1152.5          | 16         |
| 2013   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 13126.5     | 16     | 2736.5          | 16         |
| 2013   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  |             | 0      |                 | 0          |
| 2013   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 22942.0     | 14     | 6705.5          | 14         |
| 2013   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 13126.5     | 16     | 2736.5          | 16         |
| 2014   | serial_monthly | 5-45        | 8          | 0          | 2          | 25.0         | 2                   | 2                  | 14087.5     | 14     | 4561.0          | 14         |
| 2014   | serial_monthly | 5-14        | 8          | 0          | 5          | 62.5         | 5                   | 5                  |             | 0      |                 | 0          |
| 2014   | serial_monthly | 15-30       | 8          | 0          | 4          | 50.0         | 4                   | 4                  | 40638.5     | 12     | 6374.5          | 12         |
| 2014   | serial_monthly | 31-45       | 8          | 0          | 2          | 25.0         | 2                   | 2                  | 14087.5     | 14     | 4561.0          | 14         |
| 2015   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 7                   | 7                  | 11697.5     | 16     | 4635.5          | 16         |
| 2015   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 7                   | 7                  | 32337.5     | 2      | 7612.5          | 2          |
| 2015   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 7                   | 7                  | 28696.5     | 14     | 8867.5          | 14         |
| 2015   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 7                   | 7                  | 11697.5     | 16     | 4635.5          | 16         |
| 2016   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 0                   | 0                  | 11981.0     | 16     | 4193.0          | 16         |
| 2016   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 0                   | 0                  | 627.5       | 2      | 454.0           | 2          |
| 2016   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 0                   | 0                  | 26232.5     | 14     | 5979.0          | 14         |
| 2016   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 0                   | 0                  | 11981.0     | 16     | 4193.0          | 16         |
| 2017   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 5                   | 5                  | 17252.5     | 16     | 3742.5          | 16         |
| 2017   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 5                   | 5                  |             | 0      |                 | 0          |
| 2017   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 5                   | 5                  | 24608.5     | 16     | 8693.5          | 16         |
| 2017   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 5                   | 5                  | 17252.5     | 16     | 3742.5          | 16         |
| 2018   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 19510.0     | 16     | 5635.0          | 16         |
| 2018   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  |             | 0      |                 | 0          |
| 2018   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 35677.5     | 16     | 16719.0         | 16         |
| 2018   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 19510.0     | 16     | 5635.0          | 16         |
| 2019   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 21901.0     | 16     | 10021.5         | 16         |
| 2019   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  |             | 0      |                 | 0          |
| 2019   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 45100.5     | 16     | 8080.5          | 16         |
| 2019   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 21901.0     | 16     | 10021.5         | 16         |
| 2020   | serial_monthly | 5-45        | 8          | 0          | 7          | 87.5         | 7                   | 7                  | 19017.0     | 16     | 4239.0          | 16         |
| 2020   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 49257.0     | 4      | 2098.5          | 4          |
| 2020   | serial_monthly | 15-30       | 8          | 0          | 7          | 87.5         | 7                   | 7                  | 12508.0     | 16     | 2981.0          | 16         |
| 2020   | serial_monthly | 31-45       | 8          | 0          | 7          | 87.5         | 7                   | 7                  | 19017.0     | 16     | 4239.0          | 16         |
| 2021   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 14219.0     | 16     | 4333.5          | 16         |
| 2021   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 39493.5     | 2      | 4581.0          | 2          |
| 2021   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 34899.5     | 16     | 10366.0         | 16         |
| 2021   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 14219.0     | 16     | 4333.5          | 16         |
| 2022   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 11095.5     | 16     | 4786.0          | 16         |
| 2022   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  |             | 0      |                 | 0          |
| 2022   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 23389.5     | 16     | 11133.5         | 16         |
| 2022   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 11095.5     | 16     | 4786.0          | 16         |
| 2023   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 8291.5      | 16     | 4653.0          | 16         |
| 2023   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  |             | 0      |                 | 0          |
| 2023   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 17184.5     | 16     | 6040.5          | 16         |
| 2023   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 8291.5      | 16     | 4653.0          | 16         |
| 2024   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 13776.5     | 16     | 5036.0          | 16         |
| 2024   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  |             | 0      |                 | 0          |
| 2024   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 25251.0     | 16     | 6594.0          | 16         |
| 2024   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 13776.5     | 16     | 5036.0          | 16         |
| 2025   | serial_monthly | 5-45        | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 25312.0     | 16     | 7170.5          | 16         |
| 2025   | serial_monthly | 5-14        | 8          | 0          | 8          | 100.0        | 8                   | 8                  |             | 0      |                 | 0          |
| 2025   | serial_monthly | 15-30       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 34353.0     | 16     | 9170.5          | 16         |
| 2025   | serial_monthly | 31-45       | 8          | 0          | 8          | 100.0        | 8                   | 8                  | 25312.0     | 16     | 7170.5          | 16         |
| 2026   | serial_monthly | 5-45        | 7          | 1          | 7          | 100.0        | 7                   | 7                  | 43424.0     | 14     | 16371.0         | 14         |
| 2026   | serial_monthly | 5-14        | 7          | 0          | 7          | 100.0        | 7                   | 7                  |             | 0      |                 | 0          |
| 2026   | serial_monthly | 15-30       | 7          | 1          | 7          | 100.0        | 7                   | 7                  | 66358.0     | 14     | 17062.0         | 14         |
| 2026   | serial_monthly | 31-45       | 7          | 1          | 7          | 100.0        | 7                   | 7                  | 43424.0     | 14     | 16371.0         | 14         |
| 2017   | wednesday      | 5-45        | 27         | 0          | 24         | 88.9         | 24                  | 24                 | 50.0        | 2      | 50.0            | 2          |
| 2017   | wednesday      | 5-14        | 27         | 0          | 24         | 88.9         | 24                  | 24                 | 100.0       | 4      | 100.0           | 4          |
| 2017   | wednesday      | 15-30       | 2          | 0          | 1          | 50.0         | 1                   | 1                  |             | 0      |                 | 0          |
| 2018   | wednesday      | 5-45        | 48         | 0          | 46         | 95.8         | 45                  | 44                 | 100.0       | 11     | 100.0           | 11         |
| 2018   | wednesday      | 5-14        | 48         | 0          | 46         | 95.8         | 45                  | 44                 | 100.0       | 11     | 100.0           | 11         |
| 2019   | wednesday      | 5-45        | 49         | 0          | 48         | 98.0         | 47                  | 45                 | 100.0       | 6      | 100.0           | 6          |
| 2019   | wednesday      | 5-14        | 49         | 0          | 48         | 98.0         | 47                  | 45                 | 100.0       | 6      | 100.0           | 6          |
| 2020   | wednesday      | 5-45        | 47         | 0          | 43         | 91.5         | 43                  | 43                 | 1.0         | 1      | 1.0             | 1          |
| 2020   | wednesday      | 5-14        | 47         | 0          | 43         | 91.5         | 43                  | 43                 | 1.0         | 1      | 1.0             | 1          |
| 2021   | wednesday      | 5-45        | 48         | 0          | 47         | 97.9         | 47                  | 47                 | 25.0        | 5      | 25.0            | 5          |
| 2021   | wednesday      | 5-14        | 48         | 0          | 47         | 97.9         | 47                  | 47                 | 25.0        | 5      | 25.0            | 5          |
| 2022   | wednesday      | 5-45        | 48         | 0          | 48         | 100.0        | 48                  | 48                 | 50.0        | 3      | 50.0            | 3          |
| 2022   | wednesday      | 5-14        | 48         | 0          | 48         | 100.0        | 48                  | 48                 | 50.0        | 3      | 50.0            | 3          |
| 2023   | wednesday      | 5-45        | 48         | 0          | 47         | 97.9         | 47                  | 47                 | 100.0       | 13     | 100.0           | 13         |
| 2023   | wednesday      | 5-14        | 48         | 0          | 47         | 97.9         | 47                  | 47                 | 100.0       | 13     | 100.0           | 13         |
| 2024   | wednesday      | 5-45        | 49         | 0          | 48         | 98.0         | 48                  | 45                 | 96.0        | 17     | 96.0            | 17         |
| 2024   | wednesday      | 5-14        | 49         | 0          | 48         | 98.0         | 48                  | 45                 | 96.0        | 17     | 96.0            | 17         |
| 2025   | wednesday      | 5-45        | 47         | 0          | 47         | 100.0        | 47                  | 46                 | 78.0        | 9      | 78.0            | 9          |
| 2025   | wednesday      | 5-14        | 47         | 0          | 47         | 100.0        | 47                  | 46                 | 78.0        | 9      | 78.0            | 9          |
| 2026   | wednesday      | 5-45        | 44         | 2          | 44         | 100.0        | 44                  | 44                 | 90.0        | 5      | 90.0            | 5          |
| 2026   | wednesday      | 5-14        | 44         | 2          | 44         | 100.0        | 44                  | 44                 | 90.0        | 5      | 90.0            | 5          |

## Session gaps and early closes

| Year   | Expected settlement dates   | Shortened with settlements   | Shortened without settlements   | Missing futures date   | Missing futures dates   |
|:-------|:----------------------------|:-----------------------------|:--------------------------------|:-----------------------|:------------------------|
| 2010   | 146                         | 2                            | 3                               | 0                      |                         |
| 2011   | 252                         | 1                            | 6                               | 0                      |                         |
| 2012   | 253                         | 4                            | 5                               | 0                      |                         |
| 2013   | 252                         | 2                            | 0                               | 0                      |                         |
| 2014   | 251                         | 2                            | 4                               | 0                      |                         |
| 2015   | 253                         | 3                            | 6                               | 0                      |                         |
| 2016   | 252                         | 1                            | 6                               | 0                      |                         |
| 2017   | 251                         | 1                            | 6                               | 0                      |                         |
| 2018   | 252                         | 2                            | 6                               | 0                      |                         |
| 2019   | 252                         | 2                            | 6                               | 0                      |                         |
| 2020   | 252                         | 2                            | 7                               | 1                      | 2020-02-27              |
| 2021   | 253                         | 2                            | 6                               | 0                      |                         |
| 2022   | 251                         | 1                            | 7                               | 0                      |                         |
| 2023   | 251                         | 2                            | 7                               | 0                      |                         |
| 2024   | 252                         | 2                            | 7                               | 0                      |                         |
| 2025   | 251                         | 3                            | 7                               | 0                      |                         |
| 2026   | 229                         | 2                            | 8                               | 0                      |                         |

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
| ZB     | friday         | ZB1                  | 2011-01-23                    | 2011-02-04     | 2026-12-04           | 8                            | 0                            |
| ZB     | friday         | ZB2                  | 2011-01-23                    | 2011-02-11     | 2026-12-11           | 2                            | 0                            |
| ZB     | friday         | ZB4                  | 2011-01-23                    | 2011-02-25     | 2026-11-27           | 0                            | 0                            |
| ZB     | quarterly      | OZB                  | 2010-06-07                    | 2010-08-27     | 2027-05-21           | 0                            | 0                            |
| ZB     | serial_monthly | OZB                  | 2010-06-07                    | 2010-06-25     | 2027-03-25           | 8                            | 2                            |
| ZB     | wednesday      | WB1                  | 2017-06-21                    | 2017-07-05     | 2026-12-02           | 4                            | 5                            |
| ZB     | wednesday      | WB2                  | 2017-05-21                    | 2017-06-14     | 2026-12-09           | 0                            | 1                            |
| ZB     | wednesday      | WB3                  | 2017-06-04                    | 2017-06-21     | 2026-11-18           | 1                            | 0                            |
| ZB     | wednesday      | WB4                  | 2017-06-14                    | 2017-06-28     | 2026-11-25           | 2                            | 3                            |
| ZF     | friday         | ZF1                  | 2011-01-23                    | 2011-02-04     | 2026-12-04           | 8                            | 0                            |
| ZF     | friday         | ZF2                  | 2011-01-23                    | 2011-02-11     | 2026-12-11           | 2                            | 0                            |
| ZF     | friday         | ZF4                  | 2011-01-23                    | 2011-02-25     | 2026-11-27           | 0                            | 0                            |
| ZF     | quarterly      | OZF                  | 2010-06-07                    | 2010-08-27     | 2027-05-21           | 0                            | 0                            |
| ZF     | serial_monthly | OZF                  | 2010-06-07                    | 2010-06-25     | 2027-03-25           | 8                            | 2                            |
| ZF     | wednesday      | WF1                  | 2017-06-21                    | 2017-07-05     | 2026-12-02           | 4                            | 5                            |
| ZF     | wednesday      | WF2                  | 2017-05-21                    | 2017-06-14     | 2026-12-09           | 0                            | 1                            |
| ZF     | wednesday      | WF3                  | 2017-06-04                    | 2017-06-21     | 2026-11-18           | 1                            | 0                            |
| ZF     | wednesday      | WF4                  | 2017-06-14                    | 2017-06-28     | 2026-11-25           | 2                            | 3                            |
| ZN     | friday         | ZN1                  | 2011-01-23                    | 2011-02-04     | 2026-12-04           | 8                            | 0                            |
| ZN     | friday         | ZN2                  | 2011-01-23                    | 2011-02-11     | 2026-12-11           | 2                            | 0                            |
| ZN     | friday         | ZN4                  | 2011-01-23                    | 2011-02-25     | 2026-11-27           | 0                            | 0                            |
| ZN     | quarterly      | OZN                  | 2010-06-07                    | 2010-08-27     | 2027-05-21           | 1                            | 0                            |
| ZN     | serial_monthly | OZN                  | 2010-06-07                    | 2010-06-25     | 2027-03-25           | 8                            | 2                            |
| ZN     | wednesday      | WY1                  | 2017-06-21                    | 2017-07-05     | 2026-12-02           | 4                            | 5                            |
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
| ZB     | friday         | 2026   | 0.5 (28)           |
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
| ZF     | friday         | 2026   | 0.25 (28)          |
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
| ZN     | friday         | 2026   | 0.25 (28)          |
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
