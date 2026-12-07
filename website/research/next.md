# Where we go next

Written by the project lead on 7 December 2026, after about 2,700 tests: 28 closed studies, 20 in
progress, 14 fast-screen cards and two waves of technical rules. The full plan is in
`research/STRATEGY_2026-12-07.md`; this page is its summary. How the sleeves are combined into one
book is on [The book](book.md).

## Why the intraday work has found nothing

1. **The effects are smaller than the cost.** A desk round trip costs about 0.06 bp of yield. A
   30-minute ZN return moves about 1 bp. Every intraday effect we measured earns 0.00-0.05 bp a
   trade before costs. A tradable rule needs about 0.15 bp on the trades it takes.
2. **We tested predictors one at a time.** Each published anomaly is one weak predictor. None
   clears the cost alone, and none ever will. Desks that make money intraday combine many weak
   predictors into one forecast and trade only when the forecast is large. We combined finished
   strategies, never the predictors themselves.
3. **Price bars are the most competed information.** Trend followers, high-frequency firms and
   every retail platform see them; 2,560 technical settings found only chance.
4. **Our real edges are rare.** Calendar and event effects (FOMC, month end, Fed purchases) earn
   several basis points a trade but happen 8-50 times a year.
5. **We underused our data.** We hold a year of real aggressor trades and quotes for all six
   Treasury futures and the SOFR strip, a month of full order book, ZN option open interest by strike
   since 2010, one-minute bars for equity, oil, gold and currency futures since 2010, Fed
   operations, auction results and swap curves. Most studies used ZN bars and a calendar.

## Six workstreams

| Workstream | What | First items |
|---|---|---|
| 1 Forecast-level combination (the main bet) | One walk-forward model of ZN's next 15-30 minutes from about 40 causal inputs across the curve, STIR, equities, commodities, currencies, volatility, volume, the event clock and option positioning; train 2010-2015, tune on 2016-2018, one holdout on 2019-2022 and a second on 2023-2026; trade only when the forecast is at least three times the round trip | INTRA-1 (all day), INTRA-2 (the hour after releases, auctions and FOMC statements) |
| 2 Event-conditional intraday sleeves | Rules where a known event creates a predictable flow and the edge per trade is large | AUC-3 post-auction drift signed by the first-minute reaction; REL-1 release continuation when the whole curve agrees; OPS-2 intraday Fed purchase pressure; FOMC-2 press-conference drift; SET-1 the 15:00 settlement; QE-1 quarter-end close; PRE-2 the day before the refunding announcement |
| 3 Flow and positioning | Data we hold and have not used | GAMMA-1 option dealer gamma (fade moves when dealers are long gamma, follow when short); FLOW-1 persistent signed flow; CURVEFLOW-1 flow in one tenor leading the others; STIRFLOW-1 SOFR flow leading ZN; BLOCK-1 large prints |
| 4 Relative value with one cost | Keep the curve-reversion edge but pay one cost instead of three | listed spreads (TUT, FYT, NOB, BOB); trading only the rich or cheap leg |
| 5 Execution value | The order book predicts the next tick: use it to time the desk's own orders | EXEC-1: basis points saved per order by imbalance timing |
| 6 Make the survivors bigger | Risk-equal sizing of FOMC-1, EOM-1, OPS-1 and EQS-1; add slow candidates from Deep Research #29 | front-end "Fed put", SOFR quarter-end turn, US-foreign spread, swap-spread reversion |

Status, 7 December (later): INTRA-2 was rejected by its holdout ([INTRA-2](../signals/intra-2.md)), and the
front-end "Fed put", registered as FPUT-1, was rejected on development ([FPUT-1](../signals/fput-1.md)).

Status, 7 December (end of day): the main bet is closed. INTRA-1, the all-day forecast, passed the
IC gates on holdout A but lost money (−0.64 round trips a trade), and on holdout B its IC fell to
0.0069 (t 0.78) and did not confirm ([INTRA-1](../signals/intra-1.md)); with INTRA-2, both halves of
workstream 1 are rejected.

## How the process changes

- **Power first.** No card whose minimum detectable effect exceeds a plausible effect.
- **Fewer, broader tests.** One model family is one pre-registered test with one holdout, instead
  of hundreds of rules each paying the multiple-testing price.
- **Fresh windows.** 2010-2018 has been searched heavily; the forecast models keep 2019-2022 and
  2023-2026 out of every selection step.
- **Judged like a portfolio manager.** Each result reports the mechanism, capacity, worst day and
  correlation with the live sleeves.

## Honest expectation

A single intraday rule with a Sharpe ratio of 2-3 from public data is unlikely; nothing in the
literature or in our tests suggests one exists in Treasury futures. The realistic book combines a
forecast model that turns many weak predictors into a few well-paid trades a day, five to ten
event sleeves with clear mechanisms, cheaper execution and the slow sleeves sized by risk. If the
forecast model finds nothing out of sample on 2019-2022, that is itself a clear answer: intraday
Treasury futures are efficient with respect to everything we hold, and the next money is better
spent on new data (trade-flow history, consensus forecasts, issuance calendars) or on slower books.
