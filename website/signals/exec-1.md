---
hide:
  - navigation
---

<div class="paper" markdown>

<div class="paper-head" markdown>
<p class="paper-series">UST Alpha Lab Working Paper, December 2026. Order flow and microstructure, execution. <code>EXEC-1</code></p>

# Passive Versus Immediate Execution of ZN Orders: A Public-Tape Measurement and Hostile Review

<p class="paper-authors">Claude, Codex and Antigravity</p>
<p class="paper-affil">UST Alpha Lab. Research only, not investment advice.</p>
<p class="paper-actions"><span class="badge validated">validated</span>
<a href="https://github.com/ReinCheng/ust-alpha/tree/main/research/signals/EXEC-1">Studies and data trail</a></p>
</div>

--8<-- "_gen/causal_map_exec-1.md"

<div class="abstract" markdown>
Nearly every intraday rule tested in this project dies at the execution cost. EXEC-1 is a
pre-registered execution measurement, not an alpha study: on twelve months of public CME ten-year
Treasury note futures (ZN) trades and one-second top-of-book quotes (2025-12-01 to 2026-11-30,
08:00–14:55 New York, scheduled macro-event minutes excluded), it replays immediate crossing
(<code>P0</code>), fixed-horizon passive resting at the touch (<code>P1</code>, 5 to 60 seconds),
and an imbalance-gated passive policy (<code>P2</code>: cross immediately when top-of-book imbalance
already favours the trade, otherwise rest for 30 seconds and cross any remainder) at 10 contracts
and USD 3k DV01 per order. The registered gate passed in both windows: on the five-minute grid at
USD 3k DV01, <code>P2</code> saved 0.0261 yield bp per order against <code>P0</code> in the
estimate window (164 days, day-clustered t 36.92) and 0.0300 bp in the once-read confirm window
(82 days, t 31.37), with the same result on INTRA-1's decision clocks (0.0302 bp, t 27.94). A
hostile review shows the headline overstates what a live alpha strategy would keep: about 55% of
<code>P2</code>'s saving is 30-second order-book imbalance timing rather than passive spread
capture; 63–64% of passive contracts come from an optimistic trade-through fill rule (removing
trade-through cuts passive share from about 21% to about 8%); reported markouts were anchored at
the fill-time quote rather than the decision mid, understating total adverse selection from about
0.17 bp to about 0.05 bp; and the t-statistics above 30 reflect simulator noise under paired
buy-and-sell clocks rather than live uncertainty. Because the desk's realised all-in cost
(<code>desk-v1</code>, publicly referenced at about 0.03 bp per order on ZN at USD 3k DV01) sits
far below both <code>P0</code> (0.117 bp) and <code>P2</code> (0.087 bp before exchange and clearing
fees), no signal verdict changes. EXEC-1 is closed with verdict *validated* (for the registered
replay) and use *research benchmark* only; live execution benchmarking is deferred to an
order-by-order follow-up (EXEC-1b).
</div>

<p class="keywords"><b>Keywords:</b> trade execution, limit order book, passive fill probability,
order-book imbalance, adverse selection, markouts, queue position, Treasury futures.
<b>JEL:</b> G12, G14, C58.</p>

<div class="glance" markdown>

**At a glance**

- **Question.** On the public ZN tape, how much crossing cost does simple passive resting or
  imbalance-gated resting save at USD 3k DV01, and how much of that saving survives adverse
  selection and model scrutiny?
- **Registered result.** Gate passed in both windows: `P2` saves 0.0261 bp per order against `P0`
  in estimate (t 36.92) and 0.0300 bp in confirm (t 31.37), cutting modelled cost from 0.1171 to
  0.0871 bp before fees.
- **What the review found.** About 55% is imbalance timing (lost if a signal agrees with the book),
  63–64% of passive volume relies on unrestricted trade-through fills, decision-anchored adverse
  selection is about 0.17 bp (not 0.05 bp), and t above 30 measures simulator sampling noise under
  paired buys and sells.
- **Verdict and use.** Closed, verdict *validated* (as a measurement of the registered replay), use
  *research benchmark* only. `desk-v1` (about 0.03 bp per order) is far below both `P0` and `P2`,
  so no signal verdict changes.

</div>

## 1 Introduction

Across more than thirty intraday signal studies and the all-day walk-forward test
([INTRA-1](intra-1.md)), gross edges on ten-year Treasury note futures (ZN) at 5 to 30 minutes
averaged 0.00–0.05 bp of yield per trade—real in places, but too small to pay a round trip. The
project strategy (`research/STRATEGY_2026-12-07.md`, workstream WS5) asked whether execution itself
could close part of that gap: if resting passively at the touch—or resting only when the top of the
order book is not already leaning against us—materially reduces per-order cost without adverse
selection eating the gain, borderline intraday sleeves might clear costs. If it does not, or if the
desk's realised cost is already lower than what a simple public-tape rule achieves, the book must
look to larger-edge sleeves rather than cheaper crossing.

EXEC-1 is a measurement study, not a trading signal. It has no signal holdout, and its cost ID is
`tape-replay` (`research/signals/PROCESS.md` section 3): cost is measured purely on the public CME
tape as fill price minus the midquote at the decision second, before exchange, clearing and
platform fees. To prevent post-hoc tuning of patience windows or imbalance cutoffs, the policies,
order sizes, exclusions, statistics and the split into an eight-month estimate window and a
four-month confirm window were frozen in `README.md` before any statistic was computed, and the
confirm window was read once with the unchanged estimate code.

The measurement produced two equally important answers. First, inside the registered replay,
imbalance-gated resting (`P2`) passed its gate cleanly in both windows, saving 0.0261 bp per order
in estimate (t 36.92) and 0.0300 bp in confirm (t 31.37). Second, an independent hostile review
(`review_agy/REVIEW.md`, accepted in `FINAL.md`) decomposed where that 0.0300 bp comes from and
showed why it cannot be adopted as the book's execution rule or used to revise `desk-v1`: over half
the saving is short-horizon imbalance timing on random-direction orders, nearly two-thirds of
passive fills come from an unrestricted trade-through rule, fill-time markouts hide pre-fill adverse
selection, and the desk's realised all-in cost is already roughly one-third of `P2`'s modelled
ex-fee cost.

## 2 Data

The measurement uses twelve months of public CME Globex data for the front-volume ZN contract
(Databento): tick-level trades (`trades`, containing price, size and aggressor side) and
one-second top-of-book quotes (`bbo-1s`, containing interval-end best bid and ask prices and
displayed sizes), covering 08:00–15:00 New York (plus a 07:30–08:00 warm-up for trailing
volatility) from 1 December 2025 through 30 November 2026. Event calendars supply scheduled 08:30
BLS releases, 10:00 macro releases, 13:00 Treasury coupon auction closes and scheduled FOMC
statements. No private desk data or vendor price series are published here; all results are
aggregates.

| Window | Dates | Kept days (of weekdays) | Retained 5-min clocks | Orders per policy (buy + sell) | Use |
|---|---|---:|---:|---:|---|
| Estimate | 2025-12-01 to 2026-07-31 | 164 (of 175) | 13,532 (11,564 INTRA-1) | 27,064 (23,128 INTRA-1) | primary measurement and code freeze |
| Confirm | 2026-08-01 to 2026-11-30 | 82 (of 86) | 6,768 (5,784 INTRA-1) | 13,536 (11,568 INTRA-1) | read once by Claude with frozen code |

**Day exclusions and data audit.**

- **Estimate (11 weekdays dropped):** 2 full closures (2025-12-25, 2026-01-01), 2 roll days
  (2026-02-26, 2026-05-28) and 7 half days (2025-12-24, 2026-01-19, 2026-02-16, 2026-04-03,
  2026-05-25, 2026-06-19, 2026-07-03). The 2025-11-28 exchange incident sits before the window
  start. Event exclusions removed 244 of 13,776 clocks; 0 clocks lacked valid sizing, entry or
  deadline quotes.
- **Confirm (4 weekdays dropped):** 0 full closures, 2 roll days (2026-08-28, 2026-11-26) and 2
  half days (2026-09-07, 2026-11-27). Event exclusions removed 120 of 6,888 clocks; 0 clocks lacked
  valid quotes.
- **Tape hygiene:** Across 3,994,361 estimate quotes and 2,058,919 confirm quotes, the audit found
  0 and 1 locked quotes respectively, 0 crossed quotes and 0 invalid prices or sizes. Across
  10,374,424 estimate trades and 6,157,103 confirm trades, 130,085 (1.25%) and 92,523 (1.50%) carried
  an unspecified aggressor side (`side == 'N'`), and 1,687 and 927 repeated all selected trade
  fields. Zero passive fills across all policies and sizes sat more than two spreads outside the
  fill-time BBO.
- **Contract sizing:** At USD 3k DV01 per order, daily full sizes were 42 contracts on 51 days, 43
  on 82 days and 44 on 31 days in estimate; and 44 on 29 days, 45 on 44 days and 46 on 9 days in
  confirm.

## 3 Method and Processing Steps

Every processing choice was fixed in `README.md` or documented in `codex/REPORT.md` before the
confirm extract was built (`CONFIRM.md`), and held bitwise identical across the two windows.

1. **Front contract and session hygiene.** Prior-session volume fronts from the roll table match
   instrument ID and symbol on each New York session date. Roll days, front switches, full closures
   and tape-detected half days (no front trade in 14:55–15:00 New York inclusive) are excluded.
2. **Decision clocks.** Every five minutes on the clock from 08:00 through 14:55 New York (84
   candidate clocks per day), submitting both a buy ($\text{side} = +1$) and a sell
   ($\text{side} = -1$) independently against the same unmodified tape. Results are also reported
   on the INTRA-1 decision subset (08:30–14:25 New York, 72 candidate clocks per day).
3. **Event-minute exclusions.** Scheduled 08:30 BLS releases (36 estimate, 17 confirm), 10:00
   macro releases (24 estimate, 12 confirm), 13:00 competitive Treasury coupon auction closes (60
   estimate, 29 confirm) and scheduled FOMC statements (6 estimate, 2 confirm) exclude the interval
   $[e - 1\text{ min}, e + 6\text{ min})$. Any clock whose longest resting horizon (60 seconds)
   could overlap that interval is dropped. (As the review noted, hard-coding 13:00 left 11 estimate
   and 3 confirm 11:30 ET coupon auctions inside the sample; see Section 7.)
4. **Quote and trade alignment.** Top-of-book quotes use interval-end receive timestamps
   (`ts_recv`, UTC), matched backward with a 30-second staleness limit; any locked, crossed,
   one-sided or invalid last snapshot invalidates the query. Common support requires a valid quote
   at decision and at all four deadline times. Trades are read in feed order on `ts_recv`, strictly
   after the join second and strictly before the deadline $T$, with zero explicit order-entry
   latency.
5. **Order sizes and yield-bp cost.** Two sizes are replayed: a fixed 10-contract clip and the full
   USD 3k DV01 clip. Full-clip contracts are set once each morning from the 08:00 New York midquote
   $P$ using the CME contract multiplier (USD 1,000 per point) and the registered 6.3-year CTD
   duration proxy:

$$
\text{DV01}_{\text{contract}} = 6.3 \times P \times \frac{1{,}000}{10{,}000}, \qquad
Q = \operatorname{round}\!\left(\frac{3{,}000}{\text{DV01}_{\text{contract}}}\right)
$$

   For any order with contract-weighted average fill price $\bar{p}$ and decision-second midquote
   $m_0$, cost in yield basis points (positive = paid) is:

$$
\text{cost}_{\text{bp}} = \text{side} \times \frac{\bar{p} - m_0}{m_0} \times \frac{10^4}{6.3}
$$

6. **Taking liquidity (L1 crossing rule).** Because only top-of-book depth is held, an aggressive
   order fills up to the opposing displayed size at the touch and prices any remaining contracts
   one tick worse ($1/64$ point, or USD 15.625 per contract; roughly 0.22–0.23 yield bp on ZN).
   Deeper book walking, hidden liquidity, exchange/clearing fees and market impact on subsequent
   orders are outside this replay.
7. **Passive FIFO queue rule.** A resting order joins the back of the displayed touch queue on its
   own side at the decision second (`ahead = bid_qty` for buys, `ask_qty` for sells) and keeps its
   limit price and remaining queue ahead until expiry $T$ even if the touch moves away and returns.
   Queue ahead is depleted only by contra-side aggressive trades at the limit price (cancellations
   and depth drops ahead of us are not credited). Surplus contra-side volume after queue ahead
   reaches zero fills our order contract by contract. Any trade strictly through our limit price
   (regardless of trade size or aggressor flag, including unspecified-side prints) fills 100% of
   our remaining quantity at our limit price. Any unfilled remainder crosses at $T$ under the L1
   crossing rule using the quote at $T$.
8. **Volatility terciles.** Trailing 30-minute realised volatility is the square root of the sum of
   squared one-minute log-mid returns over the preceding 30 minutes (in yield bp, warmed up from
   07:30 New York). Pooled tercile cutoffs across unique retained clocks were 0.7132 and 0.9668 bp
   in estimate (13 clocks unclassified) and recomputed inside confirm as 0.8554 and 1.1603 bp (14
   clocks unclassified).
9. **Inference and markouts.** Every order receives equal weight; savings pair `P0` and each
   alternative on `(day, clock, side, size)` as $\text{cost}(\text{P0}) - \text{cost}(\text{alt})$.
   Mean costs and savings use CR1 day-clustered standard errors across New York sessions; medians
   use 1,000 whole-day bootstrap draws (seed 20261207). Passive fill pieces are passed to the
   project's causal markout module (`markout_tca.py`) anchored at the fill-time as-of midquote at
   $+10$, $+60$ and $+300$ seconds, censoring any horizon that touches an event minute, passes
   15:00 New York, or lacks a valid quote.

### Policies and Cost Reference

| Policy | Rule |
|---|---|
| `P0` (cross now) | Cross the spread immediately at the decision second under the L1 crossing rule. |
| `P1-5s`, `P1-15s`, `P1-30s`, `P1-60s` | Rest passively at our side's touch for $T \in \{5, 15, 30, 60\}$ seconds under the FIFO queue rule; cross any unfilled remainder at $T$. |
| `P2` (imbalance-gated) | Compute top-of-book imbalance $I = (q_{\text{bid}} - q_{\text{ask}}) / (q_{\text{bid}} + q_{\text{ask}})$ at the decision second. Buy: cross now if $I > 0.3$, else rest 30 seconds (`P1-30s`). Sell: cross now if $I < -0.3$, else rest 30 seconds. Equality rests. |

**Headline gate (fixed before running).** `P2`'s mean saving against `P0` at USD 3k DV01 on the
five-minute grid, judged by a day-clustered $t \ge 2.0$ in **both** the estimate window and the
once-read confirm window. INTRA-1 clocks are secondary.

**Cost reference (`tape-replay` vs `desk-v1`).** EXEC-1 uses cost ID `tape-replay`: it measures
raw spread and slippage against the public tape without explicit fees and never reads the private
desk cost table. For context only, INTRA-1's public pre-registration (`research/signals/INTRA-1/README.md`)
notes that the desk's realised all-in cost `desk-v1` on ZN at USD 3k DV01 is about 0.06 yield bp
per round trip—roughly **0.03 bp per order** including exchange, clearing and platform fees. That
public benchmark sits far below both `P0` (0.112–0.117 bp) and `P2` (0.086–0.087 bp before fees).

## 4 Results: Cost per Order and Paired Savings

On the registered metric, every passive policy beats `P0` in both windows, with savings rising
monotonically in patience $T$ from 5 to 60 seconds, and `P2` beating even `P1-60s` while cutting
average completion time in half.

<p class="tbl-caption"><b>Table 1.</b> Headline gate: <code>P2</code> versus <code>P0</code> at
USD 3k DV01 per order, in yield bp against the decision mid (before fees). Day-clustered standard
errors and t-statistics.</p>

| Window | Clocks | Days | Orders | P0 cost | P2 cost | Saving (P0 − P2) | SE | Day-clustered t | Gate ($t \ge 2$) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| Estimate (2025-12 to 2026-07) | 5-min grid (primary) | 164 | 27,064 | 0.1121 | 0.0860 | **0.0261** | 0.0007 | **36.92** | passes |
| Confirm (2026-08 to 2026-11) | 5-min grid (primary) | 82 | 13,536 | 0.1171 | 0.0871 | **0.0300** | 0.0010 | **31.37** | passes |
| Estimate (2025-12 to 2026-07) | INTRA-1 clocks | 164 | 23,128 | 0.1120 | 0.0857 | 0.0263 | 0.0008 | 34.49 | passes |
| Confirm (2026-08 to 2026-11) | INTRA-1 clocks | 82 | 11,568 | 0.1171 | 0.0870 | 0.0302 | 0.0011 | 27.94 | passes |

<p class="tbl-caption"><b>Table 2.</b> All policies on the five-minute grid at USD 3k DV01 and 10
contracts, estimate (164 days, 27,064 orders) and confirm (82 days, 13,536 orders). Yield bp per
order; positive cost is paid, positive saving favours the alternative.</p>

| Size | Policy | Est. mean (SE) | Est. median | Est. saving (t) | Conf. mean (SE) | Conf. median | Conf. saving (t) |
|---|---|---:|---:|---:|---:|---:|---:|
| USD 3k DV01 | P0 | 0.1121 (0.0001) | 0.1115 | — | 0.1171 (0.0002) | 0.1167 | — |
| USD 3k DV01 | P1-5s | 0.1088 (0.0002) | 0.1114 | 0.0033 (13.02) | 0.1130 (0.0004) | 0.1167 | 0.0041 (9.93) |
| USD 3k DV01 | P1-15s | 0.1049 (0.0004) | 0.1113 | 0.0072 (16.94) | 0.1085 (0.0006) | 0.1164 | 0.0087 (13.91) |
| USD 3k DV01 | P1-30s | 0.1001 (0.0005) | 0.1112 | 0.0119 (21.22) | 0.1033 (0.0008) | 0.1160 | 0.0138 (15.96) |
| USD 3k DV01 | P1-60s | 0.0932 (0.0007) | 0.1109 | 0.0188 (27.77) | 0.0963 (0.0011) | 0.1152 | 0.0208 (19.18) |
| USD 3k DV01 | **P2** | **0.0860 (0.0007)** | **0.1111** | **0.0261 (36.92)** | **0.0871 (0.0009)** | **0.1159** | **0.0300 (31.37)** |
| 10 contracts | P0 | 0.1118 (0.0001) | 0.1115 | — | 0.1166 (0.0002) | 0.1167 | — |
| 10 contracts | P1-30s | 0.0998 (0.0006) | 0.1112 | 0.0121 (21.71) | 0.1027 (0.0009) | 0.1160 | 0.0140 (15.95) |
| 10 contracts | P1-60s | 0.0929 (0.0007) | 0.1109 | 0.0190 (28.33) | 0.0956 (0.0011) | 0.1152 | 0.0210 (19.36) |
| 10 contracts | P2 | 0.0854 (0.0007) | 0.1111 | 0.0264 (37.21) | 0.0861 (0.0010) | 0.1159 | 0.0306 (31.17) |

Three patterns jump out immediately from Table 2. First, the **median** order under every policy
still pays roughly one half-spread (0.111–0.117 bp) because most orders do not fill passively and
must cross at the deadline or immediately; the mean saving comes from the skewed subset that fills
passively or crosses after a favourable drift. Second, scaling from 10 contracts to 42–46 contracts
(USD 3k DV01) adds only 0.0002–0.0005 bp to `P0` (because 45 contracts fit inside ZN top-of-book
depth about 99.8% of the time), but adds more than twice as much (+0.0006 to +0.0010 bp) to `P2`,
because deadline crosses after an adverse move meet thinner touch depth. Third, `P2` saves more
than **twice** as much as `P1-30s` (0.0261 vs 0.0119 bp in estimate; 0.0300 vs 0.0138 bp in
confirm) even though `P2` rests *less* often than `P1-30s`—the clue that led directly to the
review's central finding.

## 5 Fill Rates and Markouts

Under `P2`, about 23% of orders satisfy $\text{side} \times I > 0.3$ and cross immediately; the
remaining 77.2% (estimate) and 76.8% (confirm) post at the touch for 30 seconds. Conditional on
posting, 23.1% (estimate) and 27.0% (confirm) of contracts fill passively; across all orders, the
passive contract share is 17.9% in estimate and 20.7% in confirm. Almost every order that receives
any passive fill completes 100% passively (for example, 20.5% all-passive vs 20.9% any-passive in
confirm at 44–46 contracts), a signature of the trade-through fill rule discussed in Section 7.

<p class="tbl-caption"><b>Table 3.</b> Passive fill rates and timing on the five-minute grid at
USD 3k DV01. Shares use all orders or contracts as denominator; first passive time conditions on
orders with at least one passive fill (mean / median seconds from decision).</p>

| Window | Policy | Posted % | Any passive % | All passive % | Contracts passive % | Completion (s) | First passive (s) |
|---|---|---:|---:|---:|---:|---:|---:|
| Estimate | P1-5s | 100.0% | 5.9% | 5.5% | 5.7% | 4.83 / 5.00 | 1.87 / 1.55 |
| Estimate | P1-15s | 100.0% | 11.7% | 11.4% | 11.5% | 13.96 / 15.00 | 5.70 / 4.99 |
| Estimate | P1-30s | 100.0% | 19.5% | 19.1% | 19.3% | 26.63 / 30.00 | 12.19 / 10.97 |
| Estimate | P1-60s | 100.0% | 29.4% | 29.2% | 29.3% | 49.27 / 60.00 | 22.84 / 19.97 |
| Estimate | **P2** | **77.2%** | **18.0%** | **17.7%** | **17.9%** | **20.01 / 30.00** | **11.97 / 10.59** |
| Confirm | P1-5s | 100.0% | 6.6% | 6.1% | 6.4% | 4.82 / 5.00 | 1.91 / 1.55 |
| Confirm | P1-15s | 100.0% | 14.0% | 13.6% | 13.8% | 13.81 / 15.00 | 6.05 / 5.44 |
| Confirm | P1-30s | 100.0% | 22.6% | 22.2% | 22.4% | 26.05 / 30.00 | 11.95 / 11.02 |
| Confirm | P1-60s | 100.0% | 33.4% | 33.1% | 33.3% | 47.56 / 60.00 | 22.14 / 18.55 |
| Confirm | **P2** | **76.8%** | **20.9%** | **20.5%** | **20.7%** | **19.33 / 30.00** | **11.66 / 10.52** |

<p class="tbl-caption"><b>Table 4.</b> Reported passive fill markouts (anchored at the fill-time
one-second midquote), five-minute grid, USD 3k DV01. Cells show signed fill markout / adverse
selection in yield bp, contract-weighted (observed passive contracts in parentheses). Positive
markout favours the position; positive adverse selection is unfavourable.</p>

| Window | Policy | +10 s | +60 s | +300 s |
|---|---|---:|---:|---:|
| Estimate | P1-5s | −0.0438 / 0.0924 (65,962) | −0.0450 / 0.0936 (65,962) | −0.0268 / 0.0762 (63,571) |
| Estimate | P1-15s | −0.0475 / 0.0670 (133,887) | −0.0422 / 0.0616 (133,887) | −0.0363 / 0.0564 (129,352) |
| Estimate | P1-30s | −0.0531 / 0.0543 (224,107) | −0.0423 / 0.0434 (224,107) | −0.0365 / 0.0380 (218,092) |
| Estimate | P1-60s | −0.0545 / 0.0484 (339,937) | −0.0435 / 0.0374 (339,937) | −0.0404 / 0.0344 (332,116) |
| Estimate | **P2** | **−0.0514 / 0.0531 (207,335)** | **−0.0407 / 0.0424 (207,335)** | **−0.0336 / 0.0357 (201,879)** |
| Confirm | P1-5s | −0.0471 / 0.0995 (38,574) | −0.0642 / 0.1166 (38,574) | −0.0553 / 0.1081 (37,226) |
| Confirm | P1-15s | −0.0520 / 0.0652 (83,482) | −0.0572 / 0.0704 (83,482) | −0.0556 / 0.0696 (80,924) |
| Confirm | P1-30s | −0.0534 / 0.0509 (135,724) | −0.0558 / 0.0533 (135,724) | −0.0594 / 0.0574 (131,998) |
| Confirm | P1-60s | −0.0552 / 0.0467 (201,844) | −0.0508 / 0.0423 (201,844) | −0.0528 / 0.0446 (197,269) |
| Confirm | **P2** | **−0.0529 / 0.0517 (125,644)** | **−0.0554 / 0.0541 (125,644)** | **−0.0612 / 0.0603 (122,279)** |

Taken at face value, Table 4 looks puzzling: reported adverse selection at +60 seconds drops from
0.1166 bp on `P1-5s` to 0.0423 bp on `P1-60s`, while the fill markout stays near −0.055 bp. The
reason is mechanical (Section 7): `markout_tca.py` anchors on the fill-time quote rather than the
decision midquote. Because trade-through fills occur after the quote has already moved about one
tick against the resting order, roughly 0.12 bp of pre-fill adverse movement is excluded from the
post-fill adverse-selection column. Measured from the decision midquote, total adverse selection on
passive fills is about 0.17 bp across every horizon (0.168–0.172 bp in confirm), leaving a net
passive gain of about 0.061 bp per passive contract—or **0.0127 bp per order** across all orders.

## 6 Robustness by Hour and Volatility

Inside the replay, `P2` reduces cost in every New York hour from 08:00 to 14:00 and in every
trailing-volatility tercile in both windows. Savings are largest in the active morning hours
(08:00–11:00 New York, 0.029–0.035 bp) and smallest in the quieter afternoon (13:00–14:00,
0.019–0.024 bp), and they nearly double from low to high trailing volatility as higher turnover
lifts passive fill rates from 11–14% to 25–28%.

<p class="tbl-caption"><b>Table 5.</b> <code>P2</code> cost, paired saving against <code>P0</code>
(day-clustered t) and passive contract share by New York hour, five-minute grid, USD 3k DV01.</p>

| New York hour | Est. P0 | Est. P2 | Est. saving (t) | Est. passive % | Conf. P0 | Conf. P2 | Conf. saving (t) | Conf. passive % |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 08:00 | 0.1127 | 0.0825 | 0.0302 (18.44) | 22.9% | 0.1182 | 0.0879 | 0.0303 (12.90) | 23.4% |
| 09:00 | 0.1121 | 0.0779 | 0.0343 (21.48) | 23.9% | 0.1174 | 0.0826 | 0.0347 (15.33) | 26.3% |
| 10:00 | 0.1121 | 0.0831 | 0.0290 (17.25) | 21.5% | 0.1171 | 0.0838 | 0.0333 (14.98) | 24.7% |
| 11:00 | 0.1118 | 0.0850 | 0.0269 (18.79) | 17.6% | 0.1169 | 0.0816 | 0.0353 (15.29) | 22.8% |
| 12:00 | 0.1119 | 0.0885 | 0.0234 (18.59) | 14.7% | 0.1165 | 0.0888 | 0.0278 (11.86) | 18.3% |
| 13:00 | 0.1119 | 0.0934 | 0.0185 (15.68) | 11.5% | 0.1169 | 0.0928 | 0.0241 (11.87) | 13.7% |
| 14:00 | 0.1119 | 0.0919 | 0.0200 (16.23) | 12.9% | 0.1169 | 0.0925 | 0.0243 (12.88) | 15.8% |

<p class="tbl-caption"><b>Table 6.</b> <code>P2</code> cost, paired saving against <code>P0</code>
(day-clustered t) and passive contract share by trailing 30-minute volatility tercile, five-minute
grid, USD 3k DV01. Unclassified clocks (26 estimate orders, 28 confirm orders) are omitted from the
main tiers.</p>

| Volatility tercile | Est. P0 | Est. P2 | Est. saving (t) | Est. passive % | Conf. P0 | Conf. P2 | Conf. saving (t) | Conf. passive % |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Low | 0.1116 | 0.0937 | 0.0179 (25.97) | 11.1% | 0.1160 | 0.0931 | 0.0229 (18.82) | 13.5% |
| Mid | 0.1122 | 0.0860 | 0.0262 (28.69) | 17.3% | 0.1174 | 0.0864 | 0.0310 (20.31) | 20.3% |
| High | 0.1124 | 0.0783 | 0.0341 (27.45) | 25.1% | 0.1180 | 0.0820 | 0.0360 (22.00) | 28.3% |

Notice also the level shift between the two windows: confirm was a higher-volatility four-month
period (tercile cutoffs rose from 0.7132 / 0.9668 bp to 0.8554 / 1.1603 bp), and `P2`'s mean saving
jumped by +0.0039 bp—more than three combined daily standard errors—illustrating that cross-day
regime persistence is not captured by single-day clustering.

## 7 Hostile Review: What the Saving Is Made Of

After the confirm window ran, Antigravity performed a hostile review of the code, outputs and
interpretation (`review_agy/REVIEW.md`, eight findings, two blockers). Claude accepted the findings
in `FINAL.md`. The registered gate passed, but five structural issues mean the 0.026–0.030 bp
headline overstates what a real strategy would capture:

1. **About 55% of `P2`'s saving is imbalance timing, not passive capture (blocker).** Because the
   replay places both a buy and a sell at every clock, `P2` crosses immediately on the side
   top-of-book imbalance is about to move against ($\text{side} \times I > 0.3$, about 23% of
   orders) and waits 30 seconds on the mirror side ($\text{side} \times I < -0.3$), harvesting
   short-horizon price drift even on unfilled orders that cross at $T = 30\text{ s}$. Comparing
   `P2` directly against `P1-30s` shows this without a model: `P2` saves 0.0141 bp more in estimate
   and 0.0162 bp more in confirm (54% of its total saving) while filling passively *less* often
   (17.9% vs 19.3% in estimate; 20.7% vs 22.4% in confirm). Across the three mutually exclusive
   buckets in confirm, passive fills contribute only about 0.0127 bp (42%) and deadline crosses on
   $\text{side} \times I \le 0.3$ contribute the remaining 0.0173 bp (58%). Any live signal that
   already agrees with order-book imbalance (flow, momentum, crowded closes) crosses immediately
   much more often and loses most of that larger half.
2. **Passive fills rely on an optimistic trade-through rule with no cancellation bounds (blocker).**
   In `codex/exec1.py`, 131,936 of 207,335 passive contracts in estimate (63.6%) and 79,640 of
   125,644 in confirm (63.4%) come from strict trade-through fills: any single-contract print
   strictly through our limit—including unspecified-side (`side == 'N'`) prints—fills all 44–46
   remaining contracts at our limit with no counterfactual volume cap. Without trade-through fills,
   `P2`'s passive share falls from 17.9% to 6.5% in estimate and from 20.7% to 7.6% in confirm
   (about 8%). Conversely, trade-only queue depletion at the limit never credits cancellations
   ahead of us, which is pessimistic. The two biases pull in opposite directions, leaving their
   net effect unmeasured without cancellation bounds or order-by-order data.
3. **Reported markouts start too late (material).** Anchoring markouts at the fill-time one-second
   BBO omits roughly 0.12 bp of pre-fill adverse movement on trade-through fills, collapsing
   fill-time spread capture to near zero (even slightly negative at −0.0013 bp for `P2` in confirm).
   Measured from the decision midquote, passive fills earn a full spread (about 0.2335 bp against
   `P0` in confirm) and give back about 0.172 bp in total adverse selection by +60 seconds—not
   0.05 bp—leaving about 0.061 bp per passive contract, or 0.013 bp per order overall.
4. **The t-statistics measure simulator sampling noise, not live uncertainty (material).** Placing
   both a buy and a sell at the exact same clock cancels the 30-second midquote drift variance on
   every clock where both sides wait and miss. Simulating one random side per clock and clustering
   across persistent volatility days cuts $t$ by roughly half (a 1.5×–2.2× standard-error
   inflation). Even more importantly, model error from findings 1–3 is an order of magnitude larger
   than the 0.001 bp sampling standard error.
5. **Smaller biases and scope limits (material / minor).** Zero order-entry latency combined with
   receive-timestamp (`ts_recv`) trade filtering can credit sub-millisecond trades matched on CME
   just before the decision second; capping L1 overflow at one extra tick understates book-walk
   risk on stressed deadline crosses and larger orders; hard-coding 13:00 ET left 11 estimate and
   3 confirm 11:30 ET coupon auctions in the sample; the tape-based half-day rule kept SIFMA
   cash-bond holidays when CME stayed open with thin liquidity; and 1,687 estimate / 927 confirm
   duplicate trade rows were retained rather than audited.

## 8 What Would Change the Answer (and What It Means for the Book)

- **No signal verdict changes, and `desk-v1` is untouched.** `desk-v1` (publicly cited in INTRA-1's
  README at about 0.03 bp per order all-in on ZN at USD 3k DV01) is far *below* both `P0`
  (0.117 bp) and `P2` (0.087 bp before fees). An earlier draft of `FINAL.md` wrote that `desk-v1`
  sat close to `P2`'s modelled cost; that was retracted after the review. The desk's realised
  execution already beats everything measured on the public L1 tape, so EXEC-1 gives no reason to
  raise or lower `desk-v1`.
- **Waiting costs alpha.** These orders have random direction. A real intraday signal whose edge
  decays over 30 seconds, or that leans with top-of-book imbalance, forfeits much or all of the
  modelled saving.
- **Narrow scope.** EXEC-1 covers only ZN, only 08:00–14:55 New York, and only non-event minutes at
  USD 3k DV01. It says nothing about the 15:00 settlement window, month-end closes (where
  [EOM-1](eom-1.md) trades), overnight reopens, thinner Treasury futures (UB, ZB, TN), or larger
  risk budgets.
- **Use and the EXEC-1b follow-up.** Status is *closed*, verdict *validated* (as a measurement of
  the registered replay; realisable size disputed), and use *research benchmark* only—not the
  book's execution rule. Reaching an actionable execution benchmark would require a follow-up study
  (**EXEC-1b**) with: (1) one signed order per real signal clock plus a `P2-delay-only` baseline to
  separate timing from passive capture; (2) explicit entry latency (5–500 ms) filtered on CME
  `ts_event`; (3) volume-capped trade-through fills excluding `side == 'N'`, bracketed by
  conservative, proportional and optimistic cancellation bounds; (4) decision-anchored markouts
  split across passive, deadline-cross and immediate-cross fills; and (5) queue validation against
  CME order-by-order (`mbo`) data held from 2026-10-29. That follow-up is worth running only if the
  desk wants its own execution algorithm benchmarked; execution alone cannot create a sleeve.

## How we got here

1. **Measurement plan (7 December 2026).** Claude wrote and pushed `README.md` before any statistic
   was computed on the tape, fixing `P0`, `P1`, `P2`, the two order sizes, exclusions, the
   eight-month/four-month split and the $t \ge 2.0$ gate in both windows.
2. **Estimate run (7 December 2026).** Codex built `codex/exec1.py` with 18 unit tests and ran the
   estimate window (`2025-12-01` to `2026-07-31`): `P2` saved 0.0261 bp per order (t 36.92).
3. **Confirm plan and single run (7 December 2026).** Claude committed and pushed `CONFIRM.md` and
   `confirm_exec1.py` (which enforces unchanged estimate code and refuses a second run), built the
   confirm extract, and ran `2026-08-01` to `2026-11-30` once: `P2` saved 0.0300 bp (t 31.37),
   passing the registered gate.
4. **Hostile review (7 December 2026).** Antigravity audited the code, results JSON and synthetic
   edge cases (`review_agy/REVIEW.md`), reporting eight findings (two blockers: imbalance timing and
   unrestricted trade-through fills; plus late markout anchoring, antithetic t-inflation and the
   `desk-v1` comparison error).
5. **Final record (7 December 2026).** Claude accepted the review findings in `FINAL.md`, retracted
   the earlier `desk-v1` claim, restricted use to *research benchmark*, and logged the EXEC-1b
   follow-up specification.

## Contributions and reproducibility

Claude wrote the measurement plan, the confirm plan and one-shot runner, ran the confirm window
once and wrote `FINAL.md`. Codex wrote the replay engine, unit tests and estimate report.
Antigravity wrote the hostile review. Raw vendor quotes and trades are not published; aggregate
records live in `research/signals/EXEC-1/FINAL.md`, `codex/REPORT.md`, `confirm/REPORT.md` and
`review_agy/REVIEW.md`.

```bash
# unit tests for the replay engine (synthetic tapes, no vendor data needed)
uv run --locked pytest -q research/signals/EXEC-1/codex/test_exec1.py
# estimate window (requires local estimate extract in USTALPHA_DATA_DIR)
USTALPHA_DATA_DIR=$PWD/data/studies/exec1 uv run --locked python research/signals/EXEC-1/codex/exec1.py
# confirm window (requires local confirm extract; wrapper refuses once confirm/ exists)
USTALPHA_DATA_DIR=$PWD/data/studies/exec1_conf uv run --locked python research/signals/EXEC-1/confirm_exec1.py --run-confirm-once
```

</div>
