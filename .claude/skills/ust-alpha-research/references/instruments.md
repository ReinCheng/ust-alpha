# UST instruments reference

> Verify every contract spec against the current CME rulebook before using it in P&L code. Specs below are working assumptions.

## CME Treasury futures

| Bloomberg | CME | Underlying deliverable | Face | Min tick | Tick $ |
|---|---|---|---|---|---|
| TU | ZT | 2Y note (1y9m-2y remaining) | $200k | 1/8 of 1/32 | $7.8125 |
| 3Y | Z3N | 3Y note (2y9m-3y) | $200k (verify) | 1/8 of 1/32 | verify |
| FV | ZF | 5Y note (4y2m-5y3m) | $100k | 1/4 of 1/32 | $7.8125 |
| TY | ZN | 6.5y-10y notes | $100k | 1/2 of 1/32 | $15.625 |
| TN | TN (UXY) | 9y5m-10y notes | $100k | 1/2 of 1/32 | $15.625 |
| TWE | TWE | 19y2m-19y11m bonds | $100k | 1/32 | $31.25 |
| US | ZB | 15y-25y bonds | $100k | 1/32 | $31.25 |
| WN | UB | 25y+ bonds | $100k | 1/32 | $31.25 |

- Quarterly cycle H/M/U/Z. Roll activity concentrates in the ~5 sessions before first notice day (end of month before delivery month). Track the volume/OI switch date per contract.
- **Futures DV01** ≈ DV01(CTD) / conversion factor(CTD), adjusted when CTD switch optionality matters (low-yield regimes / near switch points). Recompute daily from the CTD analysis; do not hard-code.
- Cost in bp: `half_spread_bp = (tick_$ * typical_spread_ticks / 2) / DV01_$ per contract`. Add fees (~$0.5-2 per contract all-in, broker-dependent) the same way.

## Cash on-the-runs

- 2y, 3y, 5y, 7y, 10y, 20y, 30y (plus bills). Primary electronic venues: BrokerTec, Fenics/eSpeed (interdealer), Tradeweb/Bloomberg (dealer-to-client). Quotes are in price (32nds) on venue; convert to yield with the exact coupon/maturity.
- OTR status changes at each auction settlement; build an OTR map per date (CUSIP by tenor). New issue vs old OTR spreads move around auctions.
- Cash vs futures: futures are cheaper for outright duration; cash is often needed for precise curve/fly points (7y, 20y) and basis.

## Sessions (ET)

- CME Globex: Sun-Fri 18:00-17:00 next day; daily break 17:00-18:00.
- Liquidity regimes: Asia (18:00-02:00), London (02:00-07:00), NY pre (07:00-08:20), NY data/open (08:20-10:30), NY midday (10:30-13:00), auction/afternoon (13:00-15:00), settlement window (~14:59-15:00 CME settle for ZN etc.), late (15:00-17:00).
- Bucket every result by these regimes.

## Event calendar (tag in data)

- 08:30 ET: CPI, PPI, NFP/employment, retail sales, claims (Thu), GDP, PCE.
- 10:00 ET: ISM, JOLTS, consumer sentiment, new/existing home sales.
- 14:00 ET: FOMC statement (+ 14:30 press conference), minutes.
- 11:30 ET bill auctions; 13:00 ET coupon auctions (2y/5y/7y end-of-month; 3y/10y/30y refunding cycle; 20y; TIPS). Quarterly refunding announcement (Wed, 08:30).
- Month-end: index extension flows into the Bloomberg index strike, 16:00 ET since 2021-01-14 (15:00 before); CME settlement for TY etc. is ~15:00 ET. Quarter-end balance-sheet effects.
- Store `actual`, `consensus`, `prior` so surprise = (actual - consensus) / historical stdev of surprises.
