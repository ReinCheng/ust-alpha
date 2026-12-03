# Federal Reserve daily nominal Treasury curve

The local snapshot of `data/curves/feds200628.csv` was inspected on 2026-12-03.
Gürkaynak, Sack and Wright (2007) fit a smooth nominal curve to Treasury coupon securities.
The Fed describes the current series as an off-the-run curve. Its inputs exclude bills,
floating-rate notes, and the on-the-run and first-off-the-run notes and bonds.
[Federal Reserve data and FAQ](https://www.federalreserve.gov/data/nominal-yield-curve.htm) · [FEDS 2006-28, sections 3–4 and Table 1](https://www.federalreserve.gov/pubs/feds/2006/200628/index.html)

## Coverage and gaps

The file spans **1961-06-14 through 2026-11-27**, inclusive, with 17,078 unique dates and a
row for every Monday–Friday. The 6,830 intervening weekend dates are absent. Both published
yield families are populated on 16,327 weekdays. On the other 751 weekdays, every published
zero and par yield is `NA`. Those gaps comprise 733 runs of one weekday and nine runs of
two consecutive weekdays. The count uses weekdays as the denominator and includes market
holidays. The six fit parameters are absent on 750 of the 751 yield-gap dates. One date in
March 2008 has parameters without any published yields.

The table gives the published integer maturities on days with yields. Zero and par coverage
match, with all maturities from 1 year to the cap present on each such day.

| First to last observation with that maturity cap | Published maturities | Weekdays with yields |
| --- | --- | ---: |
| 1961-06-14 to 1971-08-13 | 1–7 years | 2,536 |
| 1971-08-16 to 1971-11-12 | 1–10 years | 61 |
| 1971-11-15 to 1981-07-01 | 1–15 years | 2,398 |
| 1981-07-02 to 1985-11-22 | 1–20 years | 1,095 |
| 1985-11-25 to 2026-11-27 | 1–30 years | 10,237 |

Coverage comes from the existing local CSV with SHA-256
`87e048ddcd2633558a3c8c0e20f6d9559f2c88299cc40ffe9d31a1c7b59c13b2`.
[Federal Reserve nominal curve CSV](https://www.federalreserve.gov/data/yield-curve-tables/feds200628.csv)

## Loading and timing

`ustalpha.data.gsw.load_gsw_curve()` reads that path under the configured local data root.
It preserves the Fed's uppercase names, `SVENY01`–`SVENY30` in continuously compounded
percent and `SVENPY01`–`SVENPY30` in coupon-equivalent percent, plus `BETA0`–`BETA3`
in percent and `TAU1`–`TAU2` in years. `date` is the observation-date label at UTC midnight.
The loader retains blank weekdays and leaves missing yields as NaN.
[FEDS 2006-28, Table 1](https://www.federalreserve.gov/pubs/feds/2006/200628/index.html)

`available_at` is **00:00 UTC on the tenth following weekday**. Count Monday through Friday,
including weekday holidays. The Fed generally posts on Tuesday through the previous Friday.
The ten-weekday rule allows extra time beyond that typical schedule and estimates availability.
Longer delays can exceed it. For a backward as-of join, filter for usable tenor coverage
and match the most recent row with `available_at <= decision_at` using a UTC decision time.
Retain `date` to measure the age of the curve carried through a gap.
[Federal Reserve publication FAQ](https://www.federalreserve.gov/data/nominal-yield-curve.htm)

The Fed can revise old values and change the estimation methodology. A fixed lag addresses
routine release timing, while revised values can still introduce look-ahead. Strict historical
replay requires dated vintages and their receipt times. For future refreshes,
`uv run --locked python scripts/fetch_gsw_curve.py` saves the vendor bytes and a
`feds200628.json` sidecar with the source URL, UTC download time, and CSV SHA-256.
[Federal Reserve revision and release caveats](https://www.federalreserve.gov/data/nominal-yield-curve.htm)

## Svensson yield and carry

`zero_yield(frame, maturity_years)` evaluates GSW equation (22) using that row's fitted
parameters. Pre-1980 Nelson–Siegel fits have `BETA3 = 0`. The helper treats the
inactive second term as zero even when `TAU2` carries the Fed's negative placeholder.
It accepts fractional maturities and the zero-maturity limit. Across 383,342 published
zero-yield cells in this snapshot the maximum absolute difference is about 0.038 bp.
The test uses a 0.05 bp absolute tolerance. A computed value beyond the day's published
long-end cap is an extrapolation and should be excluded from tests that require published
maturity support. [FEDS 2006-28, equations (21)–(22) and section 4](https://www.federalreserve.gov/pubs/feds/2006/200628/index.html)

`carry_rolldown_bp(frame, maturity_years, horizon_months)` uses a synthetic long zero at
initial maturity `T`. Convert the horizon to years with `h = horizon_months / 12`, where
`0 < h <= T`. Let `y(u)` be the continuously compounded zero yield in percent at
maturity `u`, taken from one observation. Holding the curve fixed as the bond ages and
using `y(h)` as the financing rate gives

```text
carry_rolldown_bp = 100 × [h × (y(T) − y(h)) + (T − h) × (y(T) − y(T − h))] / T
```

The first term accrues the starting yield over the same-curve funding rate. The second
reprices the zero at its shorter remaining maturity. The initial duration `T` converts
the continuously compounded excess carry to yield-equivalent basis points, positive for
favorable carry on a long. This is the log, duration-scaled form of the zero-coupon
carry framework in Koijen, Moskowitz, Pedersen and Vrugt (2018), sections 2.5–2.6.
For sub-year horizons the funding input comes from a fitted maturity below the first
published tenor. [Carry, equations (11)–(14)](https://doi.org/10.1016/j.jfineco.2017.11.002) · [Paper with full equations](https://spinup-000d1a-wp-offload-media.s3.amazonaws.com/faculty/wp-content/uploads/sites/3/2019/04/Carry.pdf)

## CME Treasury futures mapping

The curve tenors below approximate the maturity sectors of the deliverable baskets.
Remaining term follows the exchange's eligibility convention for each contract.
[CME deliverable grades](https://www.cmegroup.com/articles/2024/calculating-us-treasury-futures-conversion-factors.html)

| Globex root | Deliverable maturity sector for fixed-coupon Treasuries | Illustrative GSW tenor |
| --- | --- | --- |
| ZT | 1 year 9 months to 2 years | 2 years |
| ZF | At least 4 years 2 months remaining, with original maturity up to 5 years 3 months | 5 years |
| ZN | At least 6 years 6 months and under 8 years | 7 years |
| TN | 9 years 5 months to 10 years | 10 years |
| ZB | At least 15 years and under 25 years for noncallable bonds | 20 years |
| UB | At least 25 years | 25–30 years |

Historical eligibility must follow the dated contract. For example, the ZN upper end
narrowed from 10 years starting with September 2023 delivery. For contract-specific exposure,
use the actual basket, conversion factors and cheapest-to-deliver security (CTD).
The CTD can change with bond prices and financing, and the short controls delivery within
the contract rules. GSW smooths issue-level prices and has no CTD, repo, or delivery-option
inputs. [CME ZN rule change](https://www.cmegroup.com/notices/ser/2022/12/SER-9102.pdf) · [CME delivery process](https://www.cmegroup.com/trading/interest-rates/files/us-treasury-futures-delivery-process.pdf)

## Potential use in CARRY-1

A future study can build a lagged daily curve-shape input from published tenors or supported
interpolations and use the synthetic-zero calculation to compare carry and roll-down across
maturities. Intraday availability, instrument-specific funding and coupons, and actual
futures outcomes require separate point-in-time inputs. The current-vintage revision risk
also applies to historical values selected using the lag.
