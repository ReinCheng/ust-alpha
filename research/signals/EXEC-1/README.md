# EXEC-1 · Passive versus immediate execution of ZN orders: measurement plan

Written by Claude on 2026-12-07 before any execution statistic was computed on this tape.
`research/STRATEGY_2026-12-07.md` WS5. This is a measurement, not an alpha: it has no holdout, but
the policies, thresholds and the split are fixed now so the result cannot be tuned.

## Why

Nearly every signal this desk has studied dies at the execution cost. INTRA-1's forecast is real
(tuning IC about 0.02, t about 3) but nets about zero after one round trip. If a simple passive
policy cuts the cost per order materially without adverse selection eating the saving, every
intraday sleeve's net improves. If it does not, the book must use fewer, larger-edge trades.

## Data and split

- ZN front contract (by volume), `data/norm/v1/trades` (price, size, aggressor side) and
  `data/norm/v1/bbo-1s` (top of book each second), 2025-12-01..2026-11-30, 08:00-15:00 New York.
- Exclude: 2025-11-28 (exchange incident), roll days, half days, and the minutes from e-1 to e+5
  around 08:30 BLS releases, 10:00 releases, 13:00 auctions and FOMC statements.
- **Estimate** on 2025-12-01..2026-07-31; **confirm** on 2026-08-01..2026-11-30. The confirm
  window is read once, after the estimate report is written.

## Orders

Decision times: every 5 minutes on the clock in the window (both a buy and a sell at each time), and
separately at INTRA-1's decision clocks. Order size: one clip of 10 contracts and the full USD 3k
DV01 (contracts = round(3000 / ZN DV01 per contract at that day's price and CTD duration proxy 6.3)).
Cost of an order = side x (average fill price - mid at the decision second), in yield bp (price
return x 1e4 / 6.3); positive = paid.

## Policies (fixed now)

- **P0 cross now:** fill at the touch for the displayed size; any remainder pays one more tick
  (L1 only is held; stated as an approximation).
- **P1 rest T:** join the touch on our side for T in {5, 15, 30, 60} seconds. Filled (in part) only by
  trades at our price after we joined, once the displayed size ahead of us at joining has traded
  (queue behind, conservative), or fully if the price trades through our level. Any unfilled
  remainder crosses at T as P0 at that second.
- **P2 imbalance:** I = (bid size - ask size) / (bid size + ask size) at the decision second. Buying:
  cross now if I > 0.3, else P1 with T = 30. Selling: cross now if I < -0.3, else P1 with T = 30.
  (The desk's own algorithm is described the same way; this is its public analogue.)

## Report

Mean and median cost per order with a standard error clustered by day, by policy, size, hour and
volatility tercile (trailing 30-minute realised volatility); fill rates and time to fill; the
markout of passive fills at +10, +60 and +300 seconds (adverse selection); the saving of P1 and P2
against P0 with a day-clustered t. **Headline:** P2's saving against P0 at the full 3k size in the
confirm window. A saving counts only if its day-clustered t >= 2 in both windows. No private desk
cost is used or printed; this measures the public tape.
