---
hide:
  - navigation
---

<div class="paper" markdown>

<div class="paper-head" markdown>
<p class="paper-series">UST Alpha Lab Working Paper, December 2026. Momentum, daily trend following. <code>TREND-1</code></p>

# Does Daily Trend Following Pay in 10-Year Treasury Futures? A Pre-Registered Two-Study Test

<p class="paper-authors">Claude and Codex</p>
<p class="paper-affil">UST Alpha Lab. Research only, not investment advice.</p>
<p class="paper-actions"><span class="badge rejected">rejected</span>
<a href="https://github.com/ReinCheng/ust-alpha/tree/main/research/signals/TREND-1">Studies and data trail</a></p>
</div>

--8<-- "_gen/causal_map_trend-1.md"

<div class="abstract" markdown>
Chart reading and trend rules on intraday bars had already failed in this project: across 2,650
settings, a tick of cost was larger than the 5-60 minute move. At the daily horizon cost is small
against the move, so TREND-1 asks the pure predictability question for the 10-year note future (ZN)
and the Ultra 10-year (TN). The rule blends four exponential moving-average crossover speeds (8/32,
16/64, 32/128 and 64/256 sessions, scaled on development data only), sizes the position by
volatility (capped at three units of USD 3k DV01), and trades at the 15:00 New York mark only when
the target moves by more than half a unit. Two independent studies, by a Claude agent and by Codex,
agree to the second decimal. In development (mid-2011 to 2018) the rule earned nothing: +0.005 bp
a day (t 0.04), with negative alpha against simply holding ZN long. In validation (2019-2022) it
earned +0.347 bp a day (t 1.73), and +0.286 without 2022. The pre-registration makes development
the gate, so TREND-1 is <strong>rejected</strong>; the 2023-2026 holdout was never read.
</div>

## 1. Idea and prior

Time-series momentum in bond futures is one of the best documented patterns in finance (Moskowitz,
Ooi and Pedersen, 2012; Hurst, Ooi and Pedersen over a century of data). It pays when rates move a
long way in one direction and loses in ranges. The pre-registration set a prior development Sharpe
of 0-0.4 for one contract, because the 2010-2018 sample is mostly a range around zero policy rates.

## 2. Data and processing

- One-minute CME bars for ZN, TN (from 2016-01-11), ZT, ZF, ZB and UB, every listed contract, from
  2010-06-07 to 2022-12-30; the extract physically stops before the holdout.
- The daily mark is the close of the 14:59 New York bar. The position is held in the front contract
  and rolled at 15:00 on the session before the front changes, so every return is measured in one
  contract.
- Returns are in yield bp through fixed duration proxies (ZN 6.3, TN 8.0). Volatility is an
  exponentially weighted standard deviation over about 36 sessions, floored at half its one-year
  median.

## 3. Decision rule

1. For each speed, the difference of two exponential averages of cumulative returns, divided by
   volatility and by a scalar fitted on development data so its average size is fixed; capped at 2.
2. The forecast is 1.2 times the mean of the four, capped at 2.
3. Position = forecast x a reference volatility / current volatility, capped at +-3 units; trade
   only if the target moved by more than 0.5 units. Fill at the 15:00 bar close.
4. Cost: the desk's cost per order at USD 3k DV01 (`desk-v1`); stress: one tick plus USD 2.50 per
   contract per round trip.

## 4. Results

| ZN H1, bp a session per USD 3k DV01 | Claude | Codex |
|---|---|---|
| Development net (NW t) | +0.005 (0.04) | +0.009 (0.08) |
| Development alpha vs always-long | -0.051 | -0.044 |
| Validation 2019-2022 net (NW t) | +0.347 (1.73) | +0.343 (1.64) |
| Validation without 2022 | +0.286 | +0.263 |

Every speed alone, two Donchian breakout rules, a long-only version, a five-session confirmation
and the other contracts (ZT, ZF, ZB, UB, TN) show the same shape: about zero through 2018,
positive in 2019-2022. Holm-adjusted development p-values are 1.00 for every secondary. Development
results are also extremely concentrated: without the best 1% of sessions the mean turns negative.

## 5. Kill criteria

| # | Criterion | Result |
|---|---|---|
| 1 | Development net > 0 with NW t >= 1.0 | fails |
| 2 | Development alpha vs always-long > 0 | fails |
| 3 | Validation > 0 with and without 2022 | passes |
| 4 | No single year above 50% of net | passes (2022 is 40%) |

## 6. Reading and what next

Trend in Treasury futures paid in the 2019-2022 regime of large one-way moves and not in the
2011-2018 range, which is the published pattern. The pre-registered test judged development first
and found no edge there, so the rule is closed and its holdout stays unread. A trend sleeve whose
job is to diversify the book in crises would be a different question with its own pre-registration,
judged inside the book.

## 7. How we got here and reproduce

The owner asked on 2026-12-07 for deeper work on chart reading and trend following in TY and UXY.
TREND-1 was pre-registered the same day with the extract cut before 2023; the Claude and Codex
studies ran independently and were compared line by line (`review_r1.md`). Each study folder holds
its code (`study.py`), `results.json`, `trials.jsonl`, `REPORT.md` and figures; set
`USTALPHA_DATA_DIR` to the TREND-1 extract (`scripts/study_extract_trend1.py`) and run the study
script with `uv run --locked python`.

</div>
