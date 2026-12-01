# SEAS-1 study: Claude

## Round 1

Script `study.py` (reads only the extract and the public calendars), results `results.json`,
per-day table `days_h1.csv` (derived returns only).

## (a) What I did

The pre-registration as written: trading days that trade to 15:00; prices at clocks; the session's
contract (second if the front's first notice day has passed), the previous 15:00 close in the same
contract; position sign(previous close → 14:30) held 14:30 → 15:00; the desk cost at USD 3k DV01
per order (decision) and one tick + USD 2.50 (stress). Self-check passes (corrupting every bar from
14:30 on leaves the 14:30 price, hence the position, unchanged). No deviations.

## (b) Results (H1, ZN, yield bp per day)

| | days | gross (t; annual Sharpe) | net at the desk cost (t; Sharpe) | net at one tick (t) | USD a day at USD 3k DV01 (desk) |
|---|---|---|---|---|---|
| development 2010-06..2018 | 2,141 | +0.062 (2.91; 1.08) | **+0.009 (0.42; 0.15)** | −0.161 (−7.5) | +27 |
| validation 2019..2022 | 1,001 | +0.068 (1.98; 0.99) | +0.015 (0.43; 0.21) | −0.152 (−4.4) | +44 |

Kill criterion 1 fires (development t 0.42 < 2.0): **H1 is rejected.** The momentum is real before
costs (gross Sharpe about 1 in both windows, placebo at 11:00 zero), but on ZN the desk's round trip
at USD 3k DV01 takes about 0.054 bp of a 0.062 bp edge.

## (c) Versus Baltussen et al.

Their pooled government-bond Sharpe of 1.62 (16 contracts, 1974-2020, before costs) compares with a
ZN gross Sharpe of about 1.0 here; the 11:00 placebo earns nothing, so the effect sits at the close
as they find. **But in ZN it sits almost entirely on FOMC days**: the 69 development FOMC statement
days earn +0.88 bp net (statement at 14:00 inside the signal window, the press conference inside the
traded window), the other 2,072 days −0.02 (Welch t 2.6). That is the statement-to-press-conference
follow pattern of FOMC-1 H2, which failed after 2018.

## (d) Family, conditioners, robustness

- The 126-cell family: the best cell is UB, previous close → 14:30, size sign × min(|z|, 2), held
  14:30-15:00: development +0.069 bp (t 3.37, Sharpe 1.21), Holm p 0.048, deflated Sharpe 0.45;
  validation +0.048 (t 1.15, Sharpe 0.57). The long end gives the most edge per unit of desk cost;
  ZB and the equal-DV01 basket are positive in both windows (basket z: +0.046 / +0.065, Sharpe
  0.87 / 0.89).
- Conditioners (ZN, development): FOMC days +0.88 vs −0.02 (t 2.6); a large signal (top tercile of
  |r_ROD|) +0.052 vs −0.009; high volatility +0.052 vs −0.016; payroll/CPI days and month ends no
  different. None survives Holm.
- By year (ZN, net): 2010 +0.26, 2011 +0.20, 2015 +0.08, 2022 +0.13; most other years slightly
  negative.
- Exploratory (counted): all six contracts on their own signals, equal DV01: +0.016 / +0.035
  (Sharpe 0.39 / 0.66); one common signal for all six: +0.024 / +0.028. Daily P&L correlation across
  contracts 0.52, so combining contracts helps only modestly.

## (e) Data problems

None found that change a number.

## (f) How far it can be pushed

At the desk cost this is a Sharpe-1 effect at best (UB, size scaled by signal strength), driven by
high-volatility and FOMC days. Directions for round 2: (1) trade only when the signal is large
(fewer trades, the same edge per trade, less cost); (2) the long end (UB, ZB) or a DV01 basket;
(3) separate FOMC days (a press-conference follow rule) from ordinary days; (4) passive entry at
14:30 (the desk's algo), which would cut the cost. It is not a Sharpe 2-3 signal on its own; as a
component of a combined intraday book it may add a Sharpe of about 0.5-1.

## (g) Plain-language explanation

Over the trading day, the direction Treasury futures have moved since the previous afternoon tends
to continue into the 15:00 settlement, as dealers who are short options and leveraged funds trade
with the move. From 2010 to 2022 that last half hour paid about 0.06 bp of yield a day on average
in the 10-year future before costs, a Sharpe of about 1; but on the 10-year almost all of it came on
Fed decision days, and after the desk's execution cost little remained. The 30-year bond, where the
move is larger, kept a Sharpe of about 1 after costs in 2010-2018 and about 0.6 in 2019-2022.
