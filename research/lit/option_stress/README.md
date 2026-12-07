# Stress losses and practice of selling Treasury option volatility (2026-12-07)

Grok (grok-4.7, xhigh) searched the web and X for what short Treasury (and rates) volatility lost in
named stresses, published track records after 2012, the event variance premium after 2011, desk
practice, and any measured at-the-money width. No account, trial, terms gate or purchase. Cards:
[grok/cards.md](grok/cards.md); every URL opened: [grok/sources.md](grok/sources.md). Checked by
Claude for leaks and unsupported claims before intake.

What it says, in short:

- **No public profit and loss of a delta-hedged at-the-money short in Treasury futures options
  exists after 2012**, net or gross, through the taper tantrum, October 2014, March 2020, 2022,
  March 2023 or April 2025. The academic evidence stops at May 2012 (Choi, Mueller and Vedolin,
  after bid-ask) or 2020 (Heston and Todorov, gross). A VRP-1 backtest would be the first
  post-2012, net-of-cost record we know of.
- **Settlement-based evidence that the seller earns:** Bakshi, Crosby and Gao (AFA slides, 2019)
  build option returns from CME settlements; a long 10-year futures straddle held to expiry averages
  about -11% of premium (90% interval -18% to -3%), 30-year about -9%. Unhedged, no Sharpe, sample
  dates not on the slide.
- **Stress is real as volatility, and named losses are other books:** MOVE above 160 (October 2022),
  198.7 (15 March 2023), 101 to nearly 140 in a week (April 2025); a reported large loss on one
  bank's rate-options desk in March 2023 and dealer losses on short payer skew in March 2026 are
  OTC books, not listed at-the-money straddles.
- **Event premium:** Wright (NBER 28306, 2020): 10-year FOMC premium 0.031 (s.e. 0.015) and payroll
  premium 0.077 (0.018) in non-annualised price variance, samples 2011-2020 (payroll) and 2017-2020
  (FOMC); no decay test, no CPI. About a third of the payroll-day implied rise is premium.
- **Practice:** no published vega limit, stop rule or wing hedge for a listed Treasury option book;
  daily delta hedging is a research convention, not a documented Treasury desk norm.
- **At-the-money bid-ask in `OZN`/`OZF`: still not found** (second search). The cost stays an
  assumption (`research/lit/option_costs/README.md`).

Consequences for VRP-1: kill criteria cannot borrow a published worst month; they must be written
on the study's own stress windows (2013-05..06, 2014-10, 2020-03, 2022, 2023-03, 2025-04, 2026-03)
and on a cost sensitivity (one, two and three ticks), with a short-volatility tail rule that a
holdout can fail.
