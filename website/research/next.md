# Where we go next

!!! note "Paused on 10 December 2026"
    The project is paused. The closing synthesis, written as a textbook of every family we tried, is
    on [Findings](../findings.md); the full inventory is `research/SUMMARY_2026-12-10.md`. Work resumes
    when new data arrive (release consensus, CME order-book history, CUSIP repo specials, clean swap
    levels, the desk's own fills) or when the 2027 forward ledgers report. The plans below are the
    record up to the pause.

Written by the project lead on 7 December 2026, after about 2,700 tests (morning count: 28 closed
studies, 20 in progress; by end of day: 29 working papers covering 33 registry rows, plus 18
entries in `in_study.toml` of which 16 are closed and rejected after round 1, 1 is in study as
`watch` (`EQS-1`), and 1 (`COMBO-1`) is frozen), 14 fast-screen cards and two waves of technical
rules. The full plan is in `research/STRATEGY_2026-12-07.md`; this page is its summary. How the
sleeves are combined into one book is on [The book](book.md).

## Update, 8 December 2026 afternoon: better inputs, not more cards

Batches 18-27 screened about 47 cards in one day across cash relative value, the basis, single-security
flows, bills, floating-rate notes, TIPS, the SOFR quarter-end turn, month-end variants and a combined
forecast from 49 public daily predictors. None became a sleeve; EOM-1 is still the only one. The
failures share three patterns. Effects that do exist in prices are too small for the trade that would
capture them (the SOFR turn is over-priced by about 1.7 bp, about what a one-month SOFR fly costs).
What survives in the front end turns out to be a curve or basis position. Public daily information is
priced, alone or combined. The lead's memo (`research/STRATEGY_2026-12-08.md`, section 8) therefore
moves the bet from more cards to better inputs: cash prices a desk can act on (batch 28 measures how
much of the cash mispricing is noise in the daily survey), consensus forecasts for macro releases,
CFTC positions, and growing the book with the nearest candidates.

## Update, 8 December 2026: from futures to cash and the basis

After batches 15-17 (32 slow futures sleeves, none admitted) the lead wrote a second memo
(`research/STRATEGY_2026-12-08.md`). Its reading of the record: what works is forced,
price-insensitive flow on a known clock; what fails is forecasting the most efficient rates
instrument, CME futures, from public information; and the search had been where the desk has no
edge. Its ranking, which replaces the one below where they differ:

1. **Cash relative value across Treasury securities**, on daily prices for every CUSIP
   (FedInvest, 2018-2026), with futures or cash hedges and the desk's own cash costs.
2. **The cash-futures basis**: implied repo against SOFR, the cheapest-to-deliver issue, the
   quarterly roll.
3. **Forced flows on new clocks**, now at the level of single securities (index entry and exit,
   reopenings, Federal Reserve securities lending) and in bills.
4. Stop new futures-only cards built on public information; return to them only with a pooled
   design or a new clock.

First results and the cards now in screening are on [Cash Treasuries and the basis](cash.md):
the first cash study (fitted-curve residual reversion) is closed, and the basis and
single-security flow batches are running.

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
| 1 Forecast-level combination (the main bet — **closed 7 December**) | Walk-forward models of ZN's next 15-30 minutes across curve, STIR, equities, commodities, currencies, volatility, volume and event clocks; train 2010-2015, tune 2016-2018, holdout A 2019-2022, holdout B 2023-2026. `INTRA-1` used 70 causal inputs and traded the top tenth of forecasts; `INTRA-2` used about 30 inputs and traded the stronger half | INTRA-1 (all day, rejected on holdout B), INTRA-2 (event minutes, rejected on holdout A) |
| 2 Event-conditional intraday sleeves | Rules where a known event creates a predictable flow and the edge per trade is large | AUC-3 post-auction drift signed by the first-minute reaction; REL-1 release continuation when the whole curve agrees; OPS-2 intraday Fed purchase pressure; FOMC-2 press-conference drift; SET-1 the 15:00 settlement; QE-1 quarter-end close; PRE-2 the day before the refunding announcement |
| 3 Flow and positioning | Data we hold and have not used | FLOW-1 persistent signed flow; CURVEFLOW-1 flow in one tenor leading the others; STIRFLOW-1 SOFR flow leading ZN; BLOCK-1 large prints (`GAMMA-1` option dealer gamma closed without registration 7 December after Deep Research #32 found no direct evidence or public data that signs dealer gamma) |
| 4 Relative value with one cost | Keep the curve-reversion edge but pay one cost instead of three | listed spreads (TUT, FYT, NOB, BOB); trading only the rich or cheap leg |
| 5 Execution value | The order book predicts the next tick: use it to time the desk's own orders | EXEC-1: basis points saved per order by imbalance timing |
| 6 Make the survivors bigger | Under ledger v1.1 (`research/book/ledger.md`), only `EOM-1` is admitted (`FOMC-1`, `OPS-1` and `EQS-1` did not pass v1.1 admission); add slow candidates from Deep Research #29 | SOFR quarter-end turn, US-foreign spread, swap-spread reversion (front-end "Fed put" registered as `FPUT-1` and rejected on development 7 December) |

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
literature or in our tests suggests one exists in Treasury futures. The morning plan of 7 December
expected a realistic book to combine a forecast model turning weak predictors into a few well-paid
trades a day with five to ten event sleeves, cheaper execution and risk-sized slow sleeves, noting
that if the forecast model found nothing out of sample, that would itself be a clear answer.

**Resolution (7 December, end of day):** that conditional resolved in the negative. `INTRA-2` failed
holdout A (`2019-2022`, IC t 0.55) and `INTRA-1` failed to pay costs on holdout A (−0.64 round trips
a trade) and failed IC confirmation on holdout B (`2023-2026`, IC 0.0069, t 0.78). Intraday Treasury
futures are efficient with respect to the bar-level inputs we hold, and the next effort belongs on
new data (trade-flow history, consensus forecasts, issuance calendars) or on slower books.


## Update, 8 December 2026 evening: five batches, one lead

After the owner's instruction to keep searching until a high-Sharpe book is in reach, five more
batches ran (30-34, 23 cards), each screened by two independent builds. Two findings shape what comes
next.

1. **The aggregator test** (`research/book/AGGREGATOR_2026-12-08.md`, and the book page): books of
   our near-miss sleeves reach a Sharpe of 3.3-3.6 on the data used to pick them but about 0.4 on the
   holdouts each sleeve had already run. Combining sleeves cannot replace sleeves that hold out of
   sample. Five that did (month-end, FOMC on the two-year, the 15:00 settlement window, order flow, the
   long-bond auction rule) are frozen as an exploratory forward book, BOOK-2.
2. **New clocks and new inputs, no new sleeve.** The Cleveland Fed nowcast gives a usable CPI surprise
   (it explains a third of the first 15-minute move) but no drift to trade; benchmark clocks (after
   the 15:00 settlement, the 16:00 close, the London fix), one-second sweeps, money-fund eligibility,
   bill reopenings, option exercise, margin calls, delivery scarcity and tax thresholds all fail.
   The one lead is **OTRPRE-1**: shorting the current on-the-run note from the new issue's
   announcement to its issue earns +0.4 to +0.5 bp an event in every year 2018-2024 in both builds,
   but on too few events, and its real cost (the repo special on the shorted note) is not in our data.

What would move the search now is data, not more cards on the data we hold: bond-level repo rates
(OTRPRE-1's cost), a longer cash history (FedInvest before 2018, for power), consensus forecasts,
and the free Federal Reserve and Treasury files by bond (SOMA holdings, purchase results, STRIPS,
the Daily Treasury Statement). Each is an owner decision.
