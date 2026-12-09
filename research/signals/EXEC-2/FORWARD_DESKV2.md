# Forward desk-v2 views for SEAS-1 H1, SEAS-2 V07 and OFI-1b (frozen 2026-12-09)

Claude, 2026-12-09, from [FINAL.md](FINAL.md). Written before any data from the windows below
exist. These are shadow ledgers of simulated orders on market data: nothing here places an order.
A change to a rule, clock, contract, size, cost or window after today is a dated amendment and
restarts the window.

## Ledgers

| Ledger | Frozen rule (unchanged from its study) | Window |
|---|---|---|
| SEAS-1 H1 forward | ZN front (the second contract when the front's first notice day is on or before the session), position sign(r_ROD) at 14:30 New York with r_ROD = P(14:30) / P(previous session 15:00) - 1, exit 15:00; prices = close of the last 1-minute bar starting before the clock; sessions that trade to 15:00 (`research/signals/SEAS-1/README.md` section 1) | 2027-01-04 .. 2027-12-31 |
| SEAS-2 V07 forward | ZN front, long from the open of the 18:00 minute to 19:00 only when the previous session's 15:00 -> 17:00 return is negative (`research/signals/SEAS-2/claude/round2.py`, variant V07) | sessions opening 2027-01-03 18:00 .. 2027-12-30 |
| OFI-1b desk-v2 view | the OFI-1F forward holdout rule and the COMBO-1 OFI-1b sleeve exactly as frozen; only a reported cost view is added | OFI-1F: 2026-12-01 .. 2027-02-26; COMBO-1: 2027-01-04 .. 2027-12-31 |

## Costs and reporting

- Three cost views per ledger, USD 3k DV01 per order: `desk-v1` (as in each study), clock-adjusted
  `desk-v2` (the private figure from `UST_DESK_V2_BP` times the EXEC-2 P0 clock ratio of each order's
  clock: SEAS-1 0.99 and 0.99, SEAS-2 1.09 and 1.02, OFI-1b 0.99 and 1.01), and a stress of one
  tick plus USD 2.50 a round trip.
- Statistics, once at the window's end: trades, gross and net per trade, Newey-West t (5 lags) of
  daily net, sign by quarter. Private cost figures are never written; the public line states net
  and t only.

## Gate (frozen)

A ledger earns a pre-registered sleeve proposal only if **all** hold at the window's end:
1. net at clock-adjusted desk-v2 > 0 over the window, and positive in at least 3 of 4 quarters;
2. gross per trade at least 3x the clock-adjusted desk-v2 round trip;
3. the owner has supplied the desk's own all-in cost (implementation shortfall against the decision
   mid, unfilled and chased orders included) at these clocks, and that cost is at most the
   clock-adjusted desk-v2 figure used here.

**Power, stated now.** One year of SEAS-1 H1 is about 250 trades; at the development mean the
expected forward t is about 2.0 x sqrt(250 / 2,100) = 0.7 (development has about 2,100 sessions), so the window can confirm the sign, not
significance. SEAS-2 V07 trades on about half the sessions and OFI-1b on about 0.6 a day; both have
the same limit. A pass is permission to write a sleeve proposal, not a sleeve.

OFI-1F's own frozen verdict is unchanged: its holdout is judged on its registered cost; the desk-v2
line is reported beside it.

## Build

The ledgers need a forward script that reads the weekly data top-up (not built yet; it joins the
BOOK-2 forward script). It must be written and pushed before the first scoring; it may not be tuned
on forward data.

## Owner statement, 2026-12-09 (after the run; changes no rule above)

The owner confirmed that the `desk-v2` figure is the desk's **average** all-in cost for TY (ZN)
futures at **10 contracts per order, either side**. What this settles and what it leaves open for
gate 3:

- **Side:** settled (buy and sell cost the same).
- **Time of day:** not stated, but EXEC-2 found the near misses' clocks no harder to cross than
  ordinary minutes (ratio 0.97-1.12), so an average figure is a reasonable stand-in at 14:30, 15:00,
  18:00 and 19:00.
- **Size:** open. 10 contracts is about USD 650 DV01; the verdict size is USD 3k DV01 (about 46
  contracts). The t of a trade does not depend on size if the cost per DV01 is the same, so the
  verdicts above hold at 10 contracts; the dollars are about one fifth.
- **Benchmark:** open. Whether the average is measured from the mid when the order is sent,
  including orders that do not fill or must be chased.
- **Contracts:** the statement covers ZN only, so it applies to SEAS-1 H1 and SEAS-2 V07; OFI-1b
  trades ZF.

## Owner statement on size, 2026-12-09 (reported view; changes no rule above)

At the verdict size (USD 3k DV01, about 46 ZN contracts) the owner puts the desk's cost at about
**twice** the 10-contract figure. With cost rising linearly with size between those two points, the
two ZN ledgers re-scored from the same recorded results (P0 clock factors; figures private, t to one
decimal):

| Ledger | t at 10 contracts (dev / validation) | t at USD 3k DV01 (dev / validation) | Gate at 3k |
|---|---|---|---|
| SEAS-1 H1 | 2.0 / 1.4 | 1.1 / 0.9 | fails |
| SEAS-2 V07 | 2.7 / 4.5 | 1.9 / 4.1 | fails narrowly (development t below 2.0) |

At 10 contracts both pass, but the expected development profit is **tens of dollars a day** each;
the size that maximises expected dollars is near or above USD 3k DV01, where the t no longer
passes. Gate 3 therefore fails at the verdict size. The shadow ledgers still run (they cost
nothing) and report both sizes, but neither can contribute materially to the book's target.
