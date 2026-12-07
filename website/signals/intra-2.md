---
hide:
  - navigation
---

<div class="paper" markdown>

<div class="paper-head" markdown>
<p class="paper-series">UST Alpha Lab Working Paper, December 2026. Macro events, forecast across event types. <code>INTRA-2</code></p>

# Can One Forecast Read the Two Minutes After Scheduled News? A Walk-Forward Test on Treasury Futures

<p class="paper-authors">Claude, Codex and Antigravity</p>
<p class="paper-affil">UST Alpha Lab. Research only, not investment advice.</p>
<p class="paper-actions"><span class="badge rejected">rejected</span>
<a href="https://github.com/ReinCheng/ust-alpha/tree/main/research/signals/INTRA-2">Studies and data trail</a></p>
</div>

--8<-- "_gen/causal_map_intra-2.md"

<div class="abstract" markdown>
Every single-feature rule this project tested on the minutes after scheduled news failed: fading or
riding the first minute after 08:30 releases, the auction post leg, the FOMC statement window.
INTRA-2 asks the broader question once. A ridge regression on about 30 inputs read two minutes
after each 08:30 BLS release, 13:00 nominal coupon auction and scheduled FOMC statement (the
reaction of four Treasury futures, of equities, oil, gold and currencies, the pre-event drift,
volatility and the event's type) forecasts the ten-year note future's (ZN) yield change over the
next 30 minutes (primary) and 15 minutes, from a fill one minute later. The model is refitted each
January on all earlier events; its one tuning choice was made on 2016-2018, where the
out-of-sample information coefficient (IC) was 0.072 at 30 minutes and 0.118 at 15. On holdout A,
536 events in 2019-2022 run once, the IC was 0.024 (t 0.55) at 30 minutes and 0.018 (t 0.36) at
15. Gate 1 fails on both horizons: INTRA-2 is *rejected*, and holdout B (2023-2026) stays unread.
With the inputs a desk can read at that moment, Treasury futures price the first two minutes after
scheduled news efficiently.
</div>

<p class="keywords"><b>Keywords:</b> macroeconomic announcements, Treasury auctions, FOMC,
return predictability, ridge regression, walk-forward, information coefficient, holdout.
<b>JEL:</b> E44, G12, G14.</p>

<div class="glance" markdown>

**At a glance**

- **What drives it.** Around scheduled events the next 30 minutes move more than usual, so a weak
  forecast is worth more against the same cost, if any forecast exists after the first minute.
- **Trade ZN** for 30 (or 15) minutes in the sign of the forecast, when the forecast is in the
  stronger half of the model's own fitted range; USD 3k DV01, desk cost.
- **Verdict.** Rejected by holdout A: IC 0.024 (t 0.55) at 30 minutes, 0.018 (t 0.36) at 15;
  the gate needed t ≥ 2.0.

</div>

## 1 Introduction

The literature on Treasury announcements says the price jump is finished within the first minute
(Fleming and Remolona 1999; Balduzzi, Elton and Green 2001). This project's own studies agree: the
first-minute fade after 08:30 releases (GK-112) loses, the ride (GK-112C) never passed its gate,
the auction post leg (AUC-1) and the FOMC press-conference regime (FOMC-1 H2) were rejected. Each
used one feature. A desk, though, sees much more two minutes after an event: how the whole curve
reacted, how equities, oil, gold and currencies reacted, how the market drifted into the event and
how volatile it was. INTRA-2 asks whether one shrunk forecast built from all of that predicts the
next 15 or 30 minutes well enough that the trades it takes earn more than the round trip.

Two facts made the event minutes the place to try. Around scheduled events ZN's next 30 minutes have
a standard deviation of 1.3-3.7 bp of yield, against about 1.0 at ordinary times, so the
same information coefficient is worth more and the fixed cost is a smaller share. And INTRA-1, the
sister test on every 5-minute bar of the day, had found a real but small coefficient (about 0.02).
INTRA-2 was registered as the event-local half of the project's main bet (one model family, one
tuning choice, one holdout) rather than thousands of separate rules. A "no" would say those minutes
are efficient with respect to everything the desk holds, and the pre-registration promised to
publish it as such.

## 2 Data

One-minute CME Globex bars of ten futures, front contracts by volume (Databento): ZN, ZT, ZF and ZB
(Treasuries), ES and NQ (equity indices), CL (oil), GC (gold), 6E and 6J (euro and yen). Calendars:
BLS 08:30 releases (Employment Situation, CPI, PPI, import and export prices, the employment cost
index), coupon auction results, and FOMC statement times. No BEA, Census or Labor Department calendar
is held, so GDP, retail sales, PCE, durable goods and jobless claims are neither events nor excluded
days.

| Window | Dates | Events | Use |
|---|---|---:|---|
| Training only | 2010-06-07 to 2015-12-31 | 716 | first fit |
| Tuning | 2016-01-01 to 2018-12-31 | 379 | walk-forward predictions; choose the penalty; no gate (seen) |
| Holdout A | 2019-01-01 to 2022-12-31 | 536 | one run by Claude: the decision |
| Holdout B | 2023-01-01 to 2026-11-20 | not run | would have confirmed a pass; unread |

Round 1 used the development extract (`data/studies/intra1/`, sessions to 31 December 2018). The
holdout A extract (`data/studies/intra2_ha/`) was built only after the plan and code were committed,
and ends before 1 January 2023; holdout B was never extracted.

**Prior exposure, stated in advance.** No forecast combining these inputs had ever been computed.
But single-rule studies had read the event minutes of 2019-2026 (GK-112 and GK-112C, AUC-1 and
AUC-1b, FOMC-1, ANN-1), all failed or thin, and their failures were known to the author. None of
them chose an input, the model or the penalty. Holdout A was fresh for this family, not for these
minutes.

## 3 Method

**Events and clock (pre-registration, section 1).** Event minute $e$, New York time: 08:30 for BLS
releases (about 52 a year), 13:00 for nominal coupon auctions (notes and bonds, new issues and
reopenings, not TIPS or FRNs; about 68-84 a year), and the statement time of each scheduled FOMC
meeting (about 8 a year).

1. **Reaction window:** from the close of the bar starting at $e-1$ to the close of the bar starting
   at $e+1$, two minutes, so an auction result released at 13:01-13:02 is inside it.
2. **Decision** at the close of the bar starting at $e+1$; **fill** at the close of the bar starting
   at $e+2$ (one-minute delay); **exit** at the close of the bar starting at $e+2+h$, $h \in \{15, 30\}$.
3. **Target:** the ZN yield change from fill to exit, yield bp = price return × $10^4$ / 6.3.
4. **Dropped:** an event whose exit would fall after 14:59, a session with a ZN roll or a half day, a
   missing ZN reaction, fill or exit bar, and the later of two events whose holds overlap. An event
   needs both exits, so one event list serves both horizons.

**Inputs (fixed before anything was fitted; every value uses bars closed at or before the
decision).**

| Group | Inputs |
|---|---|
| A. Reaction | yield change of ZN, ZT, ZF and ZB over the reaction window; the absolute ZN reaction; a flag that ZT, ZF and ZN moved the same way; the twist (ZT minus ZB reaction); ZN volume in the window against the median of the previous 20 events of the same type |
| B. Cross-asset reaction | ES, NQ, CL, GC, 6E and 6J returns over the reaction window |
| C. Pre-event | ZN yield change over the 30 minutes before $e$ and since the previous session's 15:00 mark; ES return over the 30 minutes before $e$ |
| D. State | ZN realised volatility over the 60 minutes before $e$ against its median at the same time over 20 sessions; the overnight range |
| E. Event description | type dummies; NFP and CPI dummies; auction tenor and reopening flag; FOMC projection and press-conference flags; earlier events that session; the ZN reaction times each type dummy |

**Model.** Each input is winsorised at its 1st and 99th percentiles and z-scored on the training
rows of each fit; the target is divided by its event-type standard deviation (FOMC windows are about
three times as volatile as auction windows). One ridge regression with an intercept per horizon,

$$
\hat\beta = \arg\min_{\beta}\ \sum_{i=1}^{n} \left(\frac{y_i}{\sigma_{\text{type}(i)}} - x_i^\top \beta\right)^2 + \alpha \lVert \beta \rVert^2,
\qquad \alpha = c\,n ,
$$

with $c \in \{0.001, 0.01, 0.1, 1, 10\}$ and the forecast in bp equal to the fitted value times the
type's standard deviation. Walk-forward, annual and expanding: the forecast for year $Y$ comes from a
fit on every event from June 2010 to 31 December of $Y-1$. A tree model was ruled out: about 720
training events are too few. **Baseline M0** is the same pipeline with the ZN reaction as its only
input, which is the first-minute ride (GK-112C) refitted.

**Trade rule.** At each event, trade the sign of the forecast in ZN at USD 3k DV01 for $h$ minutes
if the absolute forecast is at or above the median absolute in-sample fitted forecast of the model
that made it (about half the events). A forecast above zero predicts a yield rise, so the trade is
short ZN. Cost `desk-v1`, the desk's realised cost (parameters private), two orders a trade. Money
is reported only in multiples of that round trip (RT). Reported beside it: a secondary rule (trade
when the absolute forecast is at least three round trips) and a stress at twice the cost, because
spreads are wider in the minutes after an event than the cost table's average.

**Statistics.** Primary: the out-of-sample IC, a Spearman correlation of forecast and realised
target over all eligible events, with a block bootstrap over calendar weeks (2,000 draws).
Money: net P&L per event-day (days with an event and no trade count as zero), with a Newey-West t
(5 lags).

**Gates, fixed before any holdout data were read (primary horizon 30 minutes).** Pass, to stage L2
and verdict watch, only if all hold on holdout A:

1. IC > 0 with bootstrap t ≥ 2.0;
2. mean net per event-day > 0 with Newey-West t ≥ 1.65;
3. net per trade ≥ 0.5 RT;
4. IC > 0 in at least 3 of the 4 years 2019-2022;
5. the full model's IC exceeds M0's on the same events (the edge is not the first-minute ride).

The 15-minute horizon is judged by the same gates with a Holm adjustment over the two horizons.
Reject if gate 1 fails on both. A pass would have gone to holdout B, run once with the same code,
and validation would have needed holdout A, holdout B and 130 forward events with a joint net t of
at least 2.0.

**Power, written down before round 1.** The 30-minute target had a standard deviation of 1.73 bp over
the 722 training events counted then (auctions 1.32, BLS 1.74, FOMC 3.68). With about 540 holdout events the IC's
standard error is about 0.043, so the smallest IC the test can detect (one-sided 5%, 80% power) is
about 0.11; the money gate needs an IC near 0.1, three to five times INTRA-1's. The stated expected
outcome was a reject, or a positive IC under t 2.

## 4 Development: Two Builds, a Review, a Choice (Seen, Not Evidence)

A Claude agent and Codex built the pipeline independently from the pre-registration. Both kept the
same 1,095 development events (716 training, 379 tuning). Two reconciliation steps traced every input
that differed to a reading the text left open (the warm-up of two relative measures, the unit of the
volatility ratio, the overnight range formula, the auction tenor in decimal years, the standard
deviation convention of the target) and fixed one reading each. After that the per-year standardised
input matrices matched by hash (one 2017 cell 2e-16 apart), the pooled IC agreed to floating point
over the whole grid, and both builds chose the same penalty.

<p class="tbl-caption"><b>Table 1.</b> Out-of-sample IC on the tuning window, 2016-2018, at the
chosen penalty (379 events; calendar-week bootstrap t). Seen and used to choose; not evidence.</p>

| Horizon | Chosen c | Full model IC (t) | M0 IC (t) | 2016 | 2017 | 2018 |
|---|---:|---:|---:|---:|---:|---:|
| 30 minutes (primary) | 0.01 | 0.072 (1.21) | 0.020 (0.35) | 0.250 | 0.065 | −0.148 |
| 15 minutes | 0.001 | 0.118 (2.06) | −0.003 (−0.05) | 0.140 | 0.247 | −0.033 |

The choice was weakly determined. At 30 minutes the pooled IC was flat from c = 0.001 to 1 (0.071,
0.072, 0.072, 0.069); at 15 minutes it fell as c rose (0.118, 0.108, 0.080, 0.050, 0.004), so the
choice sat at the edge of the registered grid. The review of round 1 called the result promising in
IC, thin in money and concentrated:

- **One year and one event type.** At 30 minutes, 2016 carried it (IC 0.250; 2018 −0.148), and so
  did FOMC statements (IC 0.502 on 24 events; BLS 0.045, auctions 0.026). Without 2016 the event-day
  net was negative.
- **Money.** 30 minutes: 188 trades (62.7 a year), net 1.71 RT a trade, event-day Newey-West t 1.04;
  at twice the cost t 0.43; without the five best days the mean was about zero.
- **What the ridge learnt.** Opposite large weights on the ZF and ZN reactions, which are correlated
  0.97 in training: in effect a five-year against ten-year reaction spread, the kind of loading most
  exposed to noise. A negative intercept carried the 2010-2015 post-event rally, so 82% of 30-minute
  trades were long; with each type's mean forecast removed the IC was still 0.079.
- **Not the ride.** M0 was about zero, so on this window the edge was not GK-112C.
- **Replication.** The frozen pipeline with ZF as the target did better than ZN (IC 0.135, t 2.39 at
  30 minutes; 0.150, t 2.80 at 15); ZB worse.

**Look-ahead review.** Antigravity audited both codes. It found no look-ahead in features, fits,
scales, thresholds or fills, and its corruption test (every bar after 200 decisions overwritten with
noise, in all ten roots) left all 200 decisions bitwise identical. It found three data-hygiene items,
which the holdout plan fixed without changing an input, the model or the rule: a phantom Sunday row
in the roll table (it moved one volatility input on nine 2018 events, the IC in the fourth decimal),
a common-sample rule that couples the two horizons (kept, as both builds do it, and stated), and half
days detected from observed bars (a fixed early-close list was added for the holdout).

## 5 Holdout A

The plan (`HOLDOUT.md`) froze the engine, the penalty per horizon (c = 0.01 at 30 minutes, 0.001 at
15), the data hygiene and the Holm order; it was committed and pushed with a wrapper that refuses
to run twice, refuses unless the engine and plan equal the committed versions, and records their
hashes. No bar dated 2019 or later had been read for INTRA-2. It ran once on 7 December 2026.

<p class="tbl-caption"><b>Table 2.</b> INTRA-2 on holdout A, 536 events in 2019-2022. Money in
multiples of the desk round trip at USD 3k DV01 per order (RT); IC t from the calendar-week
bootstrap; money t Newey-West.</p>

| Horizon | IC (t) | M0 IC (t) | Trades (a year) | Net per trade | Event-day net (t) | Without 5 best days | Years with IC > 0 |
|---|---|---|---:|---:|---:|---:|---:|
| **30 min (primary)** | **0.024 (0.55)** | −0.042 (−0.88) | 274 (68.5) | +0.42 | +0.248 (0.26) | −0.743 | 2 of 4 |
| 15 min | **0.018 (0.36)** | −0.032 (−0.67) | 287 (71.8) | +0.96 | +0.593 (0.77) | −0.252 | 3 of 4 |

<p class="tbl-caption"><b>Table 3.</b> Pre-registered gates on holdout A.</p>

| # | Gate | 30 minutes | 15 minutes |
|---|---|---|---|
| 1 | IC > 0, bootstrap t ≥ 2.0 | **fails: 0.024, t 0.55** | **fails: 0.018, t 0.36** |
| 2 | Event-day net > 0, Newey-West t ≥ 1.65 | fails: t 0.26 | fails: t 0.77 |
| 3 | Net per trade ≥ 0.5 RT | fails: 0.42 | passes: 0.96 |
| 4 | IC > 0 in at least 3 of 4 years | fails: 2 of 4 | passes: 3 of 4 |
| 5 | IC above M0's | passes: 0.024 against −0.042 | passes: 0.018 against −0.032 |

Gate 1 fails on both horizons: **rejected**, use none. Under Holm the 30-minute horizon went first
(one-sided p 0.29 against 0.36) and failed, so the 15-minute horizon could not pass either. The
tuning IC of 0.07-0.12 did not carry over: the holdout ICs are a third of it or less, with t under 1.

## 6 What the Holdout Shows (Reported, Never Deciding)

<p class="tbl-caption"><b>Table 4.</b> Holdout A at 30 minutes by event type and year (IC with
bootstrap t; money in RT).</p>

| Slice | Events | IC (t) | Trades | Net per trade | Event-day net (t) |
|---|---:|---|---:|---:|---:|
| BLS releases | 206 | 0.006 (0.08) | 99 | −1.97 | −0.945 (−0.52) |
| Auctions | 299 | −0.056 (−0.99) | 150 | +1.80 | +0.904 (1.24) |
| FOMC statements | 31 | 0.127 (0.65) | 25 | +1.60 | +1.291 (0.34) |
| 2019 | 127 | −0.021 (−0.29) | 61 | +2.10 | +1.154 (0.98) |
| 2020 | 132 | 0.165 (2.01) | 58 | +2.46 | +1.208 (1.37) |
| 2021 | 138 | 0.113 (1.27) | 72 | −0.56 | −0.336 (−0.18) |
| 2022 | 139 | −0.036 (−0.39) | 83 | −1.38 | −0.969 (−0.33) |

- **The bulk of events carries nothing.** BLS and auction ICs are about zero or negative; FOMC is
  positive on 31 events only, as in tuning, and too few to support a claim. At 15 minutes the FOMC
  slice earned 7.75 RT a trade on 27 trades (t 2.22): one slice of many, read after the result.
- **The forecast does not rank.** At 30 minutes the realised mean yield change by forecast quintile
  ran −0.053, −0.085, −0.142, −0.139 and +0.065 bp from the lowest to the highest quintile: no
  monotone pattern.
- **It is not the first-minute ride again.** M0 has a negative IC on both horizons and loses money
  at 30 minutes (−1.20 RT a trade); the full model beats it by 0.066 and 0.050 in IC. The model is
  simply weak.
- **Money is noise.** The 30-minute mean turns negative without the five best days; the best and
  worst days are 118.5 and −125.9 RT, against a mean of 0.248. At twice the cost both horizons are
  negative (−0.58 and −0.04 RT a trade). The secondary rule (forecast at least three round trips)
  earned 1.08 RT a trade at 30 minutes (t 0.76) and 1.30 at 15 (t 1.02).
- **The model stayed the same model.** In all four annual fits the largest weights are ZF's reaction
  (+0.39 to +0.47), ZN's (about −0.29) and ZT's (−0.14 to −0.22), with a negative intercept: the same
  curve composite and long lean seen in tuning.
- **Replication on ZF and ZB.** The frozen pipeline on ZB at 30 minutes gave IC 0.080 (t 1.65) and
  an event-day t of 2.08; ZF at 30 minutes 0.050 (t 1.16); both at 15 minutes weaker. That is the
  best of four replication rows, about what chance gives among four, and in tuning the best root was
  ZF, not ZB. A ZB registration decided on holdout B would be a new test chosen after seeing this
  row, and is not proposed.
- **Correlation with the event sleeves.** Event-day P&L is nearly uncorrelated with the FOMC-1 and
  AUC-1 sleeves (0.01 to 0.12), so even a pass would have been diversifying; it did not pass.
- **Codex's build as a check.** On the same extract Codex's code kept the same 536 events and gave
  the same IC on both horizons, with forecasts equal to six decimals.

## 7 Conclusion

Two minutes after an 08:30 BLS release, a 13:00 coupon auction or an FOMC statement, ZN's next 15
to 30 minutes were not predictable in 2019-2022 from the curve's reaction, the cross-asset reaction,
the pre-event drift, volatility and the event's description combined, once the model was fitted on
earlier years only. The coefficient that looked promising on 2016-2018, with its penalty chosen
there, shrank to a third or less, and the money it made in tuning had come from one year and one
event type. Together with the failures of the single-feature rules, this is the efficiency finding
the pre-registration promised to publish: Treasury futures absorb scheduled news within the first
two minutes, at least with the inputs a desk can read at that moment.

For the book, the event-local half of the forecast bet is closed. INTRA-1, the all-day forecast with
a smaller but broader coefficient, was later rejected by its own second holdout
([INTRA-1](intra-1.md)), so the whole forecast bet is closed. Holdout B (2023-2026) of INTRA-2 is
unread and remains clean for a future registration with new information (true release surprises
from a consensus history, for example), not for a refit of this model.

## How we got here

1. **Plan (7 December 2026).** The project lead's strategy named a walk-forward forecast the main
   bet; Grok's event-sleeve cards ranked INTRA-2 first of eight.
2. **Pre-registration (7 December 2026).** Events, clock, inputs, model, penalty grid, windows,
   power (detectable IC about 0.11) and gates pushed before any worker started; the expected outcome
   was a reject or a positive IC under t 2.
3. **Round 1 (a Claude agent and Codex).** Two independent builds on development data; two
   reconciliation steps until the input matrices matched by hash; the same penalty chosen.
4. **Look-ahead review (Antigravity).** No look-ahead; corruption test passed; three hygiene fixes
   carried into the holdout plan.
5. **Holdout A (7 December 2026).** Plan, wrapper and 68 tests committed; one run; result as
   produced: rejected on gate 1 at both horizons. Holdout B not run.

## Contributions and reproducibility

Claude wrote the pre-registration, the round-1 review and reconciliation, the holdout plan and
wrapper, ran holdout A once and wrote the final aggregation. A Claude agent and Codex wrote the two
independent round-1 builds; Antigravity wrote the look-ahead review. The vendor bars are not
published. Final record: `research/signals/INTRA-2/FINAL.md`; holdout record
`research/signals/INTRA-2/holdout_a/REPORT.md`.

```bash
# round 1 (development extract data/studies/intra1, sessions to 2018-12-31)
USTALPHA_DATA_DIR=$PWD/data/studies/intra1 uv run --locked python research/signals/INTRA-2/claude/intra2.py
USTALPHA_DATA_DIR=$PWD/data/studies/intra1 uv run --locked python research/signals/INTRA-2/codex/intra2.py
# holdout A (the wrapper refuses a second run once its result file exists)
uv run --locked python scripts/study_extract_intra2_holdout.py
uv run --locked python research/signals/INTRA-2/holdout_intra2.py --run-holdout-once
```

## References

<div class="references" markdown>
Balduzzi, P., E. J. Elton and T. C. Green (2001). Economic news and bond prices: evidence from the
U.S. Treasury market. *Journal of Financial and Quantitative Analysis*.

Fleming, M. J. and E. M. Remolona (1999). Price formation and liquidity in the U.S. Treasury market:
the response to public information. *Journal of Finance*.
</div>

</div>
