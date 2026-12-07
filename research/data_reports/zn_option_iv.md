# Daily ZN futures-option implied volatility

> **Note (2026-12-07).** The local panel `features/v1/zn_option_iv/` was built before the fix of
> Antigravity review finding F1 ([review_agy/OPTION_CHAIN_FIXES.md](review_agy/OPTION_CHAIN_FIXES.md)):
> on days when a newly listed option had an overnight theoretical reference mark, that mark could
> win over the afternoon actual settlement. The shared `MARKS_SQL` is fixed; the panel and the
> counts below are from the old build until it is rebuilt. Studies that used the panel (VOL-1, FPUT-1)
> read at-the-money options that were listed long before, where the overnight mark does not occur.

Archive snapshot checked on 2026-12-03. The inputs are the local Databento GLBX normalized
definitions and statistics, the ZN futures daily reference statistics, and the instrument
reference. The ZN session-volume reference supplies dates of electronic trading when available.
All reads use the local DuckDB store. [Repository data layout](../../docs/DATA_LAYOUT.md)

## Build and read

Run `uv run --locked python scripts/build_option_iv.py` to create
`features/v1/zn_option_iv/` under `USTALPHA_DATA_DIR` or the repository's default data root.
The builder publishes the directory after all years succeed and requires a fresh destination.
`--output` accepts a different new directory. Validation used temporary Parquet output with the
shared input tree read-only.

| Table | Key and contents |
| --- | --- |
| `instruments.parquet` | Option root, instrument ID, raw symbol and definition receipt. One row per active definition version, including contract, strike, side, expiry and listing interval. |
| `expiries/year=*/part.parquet` | Trade date, option root, series, expiry timestamp and underlying symbol and ID. Futures settlement, listed strikes, mark provenance, ATM, straddle, 25-delta smile and quality counts. |
| `constant_maturity/year=*/part.parquet` | Trade date and target of 7 or 30 calendar days. ATM IV, both bracketing series and futures IDs, and term-structure flags. |

Read a table's Parquet partitions together. Use `available_at <= decision_at` for as-of joins.
`trade_date` groups the session and `valuation_at` sets the model clock. The monthly series key
is the option's contract month code. `expiry_date` is the Chicago date of the definition's
`expiry_at`.

## Instrument mapping and timing

- The normalized outright definitions supply C/P, strike in points, expiry, activation, and the
  underlying ZN symbol **and** instrument ID. Definitions use the latest version received by
  `valuation_at` after activation, with a version closed by a later update or deletion.
  Duplicate snapshots at the same receipt are ordered by event time and then by definition
  fields. The listing key includes the raw symbol because numeric IDs and abbreviated contract
  codes can recur. If multiple active IDs describe the same strike and side in one series, the
  most recently listed definition wins, with receipt time and ID as tie-breakers.
- OZN is quarterly when the option month code is H/M/U/Z and serial monthly otherwise.
  Weekly family labels come from the prefixes VY, GY, WY, HY and ZN for Monday through Friday.
  Actual dates and times, including shifts around holidays, come from the definitions. Every
  weekly maps directly to the dated underlying in its own definition. For example the Friday
  `ZN1M6` expiring 2026-06-05 at 21:00 UTC and Wednesday `WY1M6` expiring 2026-06-03 at
  19:00 UTC both name `ZNU6`, ID 42001136. The day's futures price is joined on its trade date,
  symbol and ID. [CME 10-year note options](https://www.cmegroup.com/markets/interest-rates/us-treasury/10-year-us-treasury-note/specs/options) · [CME Treasury weeklies](https://www.cmegroup.com/markets/interest-rates/weekly-treasury-options.html)
- GY and HY outright definitions establish Tuesday and Thursday coverage in the local archive.
  TYA definitions are futures spreads. The normalized files for ZN3, ZN5, VY1, WY5, GY5, HY4
  and HY5 contain no outright ZN call or put definitions in this snapshot. The coverage
  denominator is local point-in-time listings.
- Valuation dates are weekdays with a timely ZN futures settlement or positive ZN electronic
  session volume known by the snapshot cutoff. The settlement calendar is available by itself
  when the session-volume reference is absent. The normal mark clock is 14:00 Chicago
  (`valuation_at`). The fixed clock approximates early-close days. Time to expiry uses the
  definition timestamp minus that clock in UTC, with 86,400 seconds per day and an inclusive
  1–120 day window. The vendor expiry timestamp is the model input and can differ from the
  option's last trading or fixing time. [CME Treasury daily settlement details](https://cmegroupclientsite.atlassian.net/wiki/spaces/EPICSANDBOX/pages/457219006/Treasuries)
- `available_at` is 17:00 UTC on the next **calendar** day. Only messages received strictly
  before that timestamp enter the snapshot. Statistic reference dates determine trade dates.
  Futures use the published reference settlement when timely. For delayed reference rows, the
  builder selects the latest published final, otherwise the last published mark for that exact
  contract and reference date from normalized statistics. Option settlements follow the same
  final-first order as of the cutoff. Friday settlements can use preliminary marks while the
  official finals arrive on Sunday. A missing or invalid future price leaves the series unpriced.
  [Reference-statistics implementation](../../src/ustalpha/data/reference.py)

## Model and quality rules

- Invert European Black–76 with continuous discount `exp(-0.03 T)`, a fixed annual 3% rate and
  ACT/365 elapsed time. This is a volatility convention for the exchange's American-style
  marks. The estimator uses the discounted intrinsic as the floor and discounted F (call)
  or K (put) as the ceiling. The builder drops prices outside that interval, allowing for
  floating-point rounding. A floor mark has zero IV and a ceiling mark has no finite IV. Both
  are omitted from the smile. Bounds are checked per option. [Black (1976)](https://doi.org/10.1016/0304-405X(76)90024-6)
- The lower and upper strikes are the closest **listed** strikes at or below and at or above F.
  Store both call and put marks at both strikes. Interpolate the lower-strike OTM put IV and
  upper-strike OTM call IV linearly in strike. An exact F strike uses the mean of its call and
  put IVs. Both IVs must be positive. The ATM strike is the nearest listed strike, with ties
  going to the lower strike. The straddle adds the two bounds-valid settlements at that strike.
- 25-delta wings use undiscounted futures delta, `N(d1)` for calls and `-N(-d1)` for puts.
  Interpolate IV linearly in absolute delta across the first observed pair that brackets 0.25
  moving outward on each wing, including the ATM strike when it equals F. Report the bracket
  strikes. Risk reversal is call IV minus put IV, so a positive number denotes a richer
  futures-price upside and yield downside. Butterfly is the mean wing IV less ATM IV.
- Columns ending in `_iv_ann` hold decimal annually scaled price IV or signed IV spreads.
  The daily yield volatility in bp is `price IV × 10,000 / (6.3 × sqrt(252))`. The 6.3-year
  modified-duration proxy is the project's ZN convention. Actual futures duration varies with
  the deliverable basket and CTD. [Project duration convention](../signals/CRV-1/README.md)
- Explicitly theoretical settlements are excluded from 2015-11-20 onward using the actual
  flag. Earlier flags do not consistently identify actual marks. Pre-transition settlements
  can enter after the bounds check. A stale flag marks a repeated settlement on adjacent
  observed ZN sessions with no positive same-date cleared volume published by the cutoff.
  This is a liquidity proxy. OI and volume use messages published for that trade date by
  the cutoff. Legacy undated quantities attach to the most recent settlement's first receipt
  for the same root, ID and symbol, subject to the same time window. Zero OI is distinct from
  absent OI. Stale and zero-OI flags accompany usable values. `mark_status` distinguishes
  missing, theoretical, no future, out-of-bounds and boundary marks on the four bracket legs.
- Constant maturity uses the nearest valid ATM expiry on each side of 7 or 30 elapsed days.
  Interpolate `T × IV²` in time and divide by target T before taking the square root.
  An exact tenor uses its observed IV. Equal maturities prefer an ATM pair with neither
  stale nor zero-OI flags, then product root, series and dated underlying. A missing endpoint
  yields a null IV. The output flags endpoints on different futures and decreasing total
  variance, keeping the source series visible for each estimate.

## Coverage

The instrument reference contains the dated underlying symbol and ID of every mapped
definition version. Counts below distinguish the instrument key from changes to its terms.

| Family | Roots with outright definitions | Instrument keys | Active versions | First definition received (UTC date) |
| --- | --- | ---: | ---: | --- |
| Quarterly | OZN | 25,560 | 25,760 | 2010-06-07 |
| Serial monthly | OZN | 48,888 | 51,178 | 2010-06-07 |
| Monday | VY2–VY5 | 25,754 | 25,754 | 2023-10-22 |
| Tuesday | GY1–GY4 | 15,152 | 15,152 | 2025-06-01 |
| Wednesday | WY1–WY4 | 113,670 | 118,634 | 2017-05-21 |
| Thursday | HY1–HY3 | 10,340 | 10,340 | 2025-06-15 |
| Friday | ZN1, ZN2, ZN4 | 108,048 | 108,664 | 2011-01-23 |
| **Total** | | **347,412** | **355,482** | |

## Event-date sanity check

The marks below are constant-maturity ATM IVs. Dates refer to the valuation session and
the publication cutoff applies to all values. The March 2020 check includes the first
session following the Sunday, March 15 FOMC announcement. The June 2013 and September 2022
checks center on their scheduled FOMC dates. [Project FOMC calendar](../../configs/calendars/fomc_events.csv) · [Federal Reserve FOMC calendars](https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm)

| Trade date | 7-day annual price IV (%) | 30-day annual price IV (%) | 30-day yield IV (bp/day) |
| --- | ---: | ---: | ---: |
| 2013-06-18 | 7.02 | 5.84 | 5.84 |
| 2013-06-19 | 7.46 | 6.26 | 6.26 |
| 2013-06-20 | 7.07 | 6.59 | 6.59 |
| 2020-03-13 | 10.13 | 8.90 | 8.90 |
| 2020-03-16 | 10.99 | 8.67 | 8.67 |
| 2020-03-18 | 9.58 | 11.43 | 11.43 |
| 2022-09-20 | 9.29 | 8.55 | 8.55 |
| 2022-09-21 | 8.31 | 8.05 | 8.04 |
| 2022-09-22 | 8.37 | 8.64 | 8.64 |
| 2022-09-26 | 11.99 | 10.56 | 10.56 |
