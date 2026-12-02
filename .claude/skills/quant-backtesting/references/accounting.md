# Reconcile cash, inventory and P&L

## Ledger identities

Let `q0` be the prior units, `dq` the executed signed trade, `M` the quote currency per unit per
price point and `F` the book currency per unit of quote currency. For bonds define the marked
price `p` and fill price `x` as clean plus their respective accrued price. Both prices are in
quoted points. Carry is supplied as money per unit and is applied to `q0`.

```text
end units           = q0 + dq
market and carry    = M * (q0 * (p - previous mark) + dq * (p - reference)) + carry
execution cost      = M * dq * (x - reference)
cash trade          = -M * dq * x                         for principal assets
inventory mark      = M * end units * p                   for principal assets
futures variation   = M * (q0 * (p - previous mark) + dq * (p - x))
quote cash change   = cash trade + futures variation + carry - fees
NAV                 = initial book cash + F * (quote cash + inventory mark)
net book P&L        = F * (market and carry - execution cost - fees)
                      + previous quote equity * (F - previous F)
```

The reference includes the same accrual as the fill, making the execution difference incremental
to that fill convention. A fee or execution penalty lowers net NAV once. `principal_quote` is zero
for futures. `variation_quote` is zero for principal assets. Initial capital stays in book
currency and the engine retains quote balances, including negative funding balances. Supply FX
fixes or contemporaneous marks consistent with that assumption. Turnover in the bundled ledger
uses the same bar FX mark. If fill-time conversion matters, retain each fill's FX rate. A hedge,
an FX sweep or a collateral account needs its own cash flows and timing. [BIS spot definition](https://data.bis.org/help/glossary?item=Spot)

## Instrument details

- **Futures.** Check the quote convention and multiplier against the specific contract. Verify
  one tick × multiplier × contracts by hand. Bar marks are an intraday variation proxy. For
  clearing-cash reconciliation use settlement marks, exchange rounding and the real settlement
  schedule. A roll is a paid exit and re-entry on dated contracts. The old-to-new price gap
  never becomes a position return. With a cheapest-to-deliver bond, the approximate futures DV01
  is the cash DV01 on matched face divided by its conversion factor. In the ledger, signed DV01
  is position × contract DV01 × FX and approximate yield-shock P&L is `-signed_dv01 * change_bp`.
  [CME mark-to-market](https://www.cmegroup.com/education/courses/introduction-to-futures/mark-to-market), [CME Treasury analytics](https://www.cmegroup.com/tools-information/quikstrike/quikstrike-treasury-analytics-user-guide.html), [CME roll guide](https://www.cmegroup.com/trading/paceoftheroll/user-guide.html)
- **Cash bonds.** Use settlement-date accrual and match coupon eligibility to holdings. If price
  is quoted per 100 face and one unit is 1,000 face, the multiplier is 10. Book paid coupon in
  quote cash when earned under the chosen entitlement convention, and reconcile its interaction
  with the accrual reset. Model repo financing, short borrow or index-linked adjustments as
  appropriate. The supplied carry input scales by signed units, so asymmetric financing needs
  a separate cash entry. Roll-down is represented in the marks.
  [TreasuryDirect price examples](https://treasurydirect.gov/marketable-securities/understanding-pricing/)
- **Equities.** Use tradable unadjusted prices and explicit split changes in share units when
  spanning splits. Book dividends on the modeled entitlement cash timeline. The small engine
  handles cash payments to prior units and requires an extension to represent split-induced
  inventory changes without an order. Fees, dividends, borrow and corporate-action cash must
  agree with the price series convention. [LEAN data normalization](https://www.quantconnect.com/docs/v2/writing-algorithms/securities/asset-classes/us-equity/requesting-data)
- **Spot FX.** For EUR/USD the traded units are EUR and the price is USD per EUR. Buying EUR adds
  EUR inventory and spends USD cash. In a USD book use `fx_to_base=1` for those USD balances. In
  another book translate both with the same contemporaneous USD-to-book rate. Apply funding or
  rollover under its own settlement rules when relevant. [BIS spot definition](https://data.bis.org/help/glossary?item=Spot)

`backtest.py reconcile` checks the inventory change, cash movements, NAV, FX translation, fee
conversion and P&L attribution with an absolute tolerance. Also reconcile each fill and a hand
example. An internally balanced ledger can still reflect an infeasible fill or a wrong multiplier.
