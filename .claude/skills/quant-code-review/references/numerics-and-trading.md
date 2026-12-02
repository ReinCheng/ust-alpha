# Numerics and trading

## Numeric checks

| Lead | Bug example | Test that exposes it |
| --- | --- | --- |
| QCR301 | `(0.1 + 0.2) == 0.3` makes a rounded comparison with different binary representations. | Exercise the exact threshold and values just to each side. Use exact integral ticks where available. For approximate values choose tolerance in the variable's unit and test a true off-grid value as well. |
| QCR302 / QCR304 | `x == np.nan` misses NaNs, or `fillna(0)` turns a missing volatility estimate into zero. `sum()` can return zero on all-missing input. | Feed a valid zero, an unavailable value and an all-missing group. Assert the validity mask and the explicit hold, skip or error outcome. For an aggregation that must keep all-missing values missing, test `min_count=1`. |
| QCR303 | `2 / vol` over `[0, 2, NaN, inf]` sends infinities, NaNs or an artificial zero downstream. | Define invalid states. For a policy that preserves unavailable output, expect `[NaN, 1, NaN, NaN]`. Use `np.divide` with an initialized `out` and a finite nonzero mask. Test the all-invalid group too. |
| QCR305 | `.astype(int)` truncates `1.75` to `1`. Converting the IDs `2**53` and `2**53 + 1` to float64 makes them equal. | Check shape, domain, precision, missingness and dtypes before and after casting. Include an out-of-range value and a large ID that must stay distinct. |
| QCR306 | `df["position"][mask] = 0` updates an intermediate object. | Check the parent at a matching and a nonmatching row. Use `.loc[mask, "position"]` and, if the API promises purity, assert the input is unchanged and the returned frame is updated. |
| QCR307 | `to_datetime` leaves naive exchange-local timestamps or `tz_localize(None)` removes offset information. | The two `01:30` readings with UTC offsets `−04:00` and `−05:00` must remain distinct at `05:30Z` and `06:30Z`. Test a missing spring-forward wall time and the documented ambiguity policy. |

`np.isclose(a, b)` scales relative tolerance by the magnitude of `b`. Choose `rtol` and `atol`
for the calculation, and check missingness separately when absence changes behavior. For masked
division, prefill the output for masked rows. `np.where(valid, num / denom, fallback)` evaluates
the division before selecting the result. [NumPy `isclose`](https://numpy.org/doc/stable/reference/generated/numpy.isclose.html), [NumPy `divide`](https://numpy.org/doc/stable/reference/generated/numpy.divide.html)

Under pandas Copy-on-Write, assign to the object intended to change in a single indexing
operation. For timestamps with explicit offsets, normalize to UTC at ingestion. For naive local
input, attach the declared source zone with an explicit DST policy before converting to UTC.
Reconstruct exchange sessions in their local zone with the applicable calendar.
[pandas Copy-on-Write](https://pandas.pydata.org/docs/user_guide/copy_on_write.html), [pandas `tz_localize`](https://pandas.pydata.org/pandas-docs/stable/reference/api/pandas.Timestamp.tz_localize.html)

## Independent money ledger

- **Sign and yield units.** Declare positive quantity for long exposure and define whether DV01
  is a magnitude or a signed sensitivity. For a conventional long bond with positive DV01
  magnitude, first-order P&L is `−quantity × DV01_usd_per_bp_per_unit × delta_yield_bp`.
  `4.10% → 4.08%` is `−0.02` percentage points or `−2` bp. In decimal yield the change is
  `−0.0002`. Multiply percentage points by `100` or decimal yield changes by `10,000` to get bp.
  Three units with `$25/bp` each imply `+$150` long, `−$150` short and `$0` flat before other cash
  flows. Exercise a rising-yield case and both legs of a hedge. Check the contract convention
  for yield-quoted products.
  [CME Treasury analytics and DV01](https://www.cmegroup.com/tools-information/quikstrike/quikstrike-treasury-analytics-user-guide.html), [CME yield futures conventions](https://www.cmegroup.com/education/courses/understanding-micro-futures-contracts-at-cme-group/micro-rates-products/yield-futures-overview)
- **Price ticks and multiplier.** For a simple linear contract, market P&L for a held interval is
  `signed_units_held × delta_price_points × usd_per_point_per_unit`. With two contracts, a
  `1/64`-point tick and `$1,000` per point per contract, one upward tick gives `+$31.25` for a
  long before rounding rules and fees. Reconcile a round trip with adverse fills and distinct
  costs per leg. For QCR401, add only after converting both inputs to the same unit. For example,
  `pnl_usd - fee_bps` needs a fee base and conversion to money.
  [CME clearing money calculations](https://www.cmegroup.com/clearing/files/CME-Money-Calculations-Futures-and-Options.pdf#page=3)
- **Rolls and sessions.** For QCR402, start long three old contracts at `90.00`, close them at
  `90.125`, open three new contracts at `93.00`, then mark them at `93.25`. At `$1,000` per point
  per contract, gross P&L is `$375 + $750 = $1,125`. With `$3` per contract on each roll leg, roll
  fees total `$18` and net P&L is `$1,107`. Preserve separate prices, timestamps and contract IDs.
  The `2.875`-point gap contributes zero to this ledger. Repeat with an unavailable roll quote
  and test the segment policy. Check mapping availability and adjustment vintages even when
  continuous prices serve as features. [LEAN continuous and mapped futures contracts](https://www.quantconnect.com/docs/v2/writing-algorithms/universes/futures)

Trace trade direction, hedge direction and quantities into the solver or order-intent log. Use
the position held over the marked interval and charge the declared costs once per fill. For a
short-to-long reversal from `−2` to `+2`, the traded quantity is `4`. Also exercise a missed fill,
a flat book, and a calendar break. Use the applicable exchange or valuation specification for
instrument-specific multipliers, currency conversion, price quote conventions and rounding.
