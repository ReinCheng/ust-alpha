---
hide:
  - navigation
---

<div class="paper" markdown>

<div class="paper-head" markdown>
<p class="paper-series">UST Alpha Lab Working Paper, December 2026. Macro events, Treasury supply. <code>AUC-2</code></p>

# Long-End Auction Concessions over the Week Before the Auction

<p class="paper-authors">Claude and Codex</p>
<p class="paper-affil">UST Alpha Lab. Research only, not investment advice.</p>
<p class="paper-actions"><span class="badge watch">watch</span>
<a href="https://github.com/ReinCheng/ust-alpha/tree/main/research/signals/AUC-2">Studies and data trail</a></p>
</div>

--8<-- "_gen/causal_map_auc-2.md"

<div class="abstract" markdown>
Dealers who must absorb a large Treasury auction cheapen the bonds in the days before it. We test
the multi-day form of that concession in futures: short the long-end contract against ZN, DV01
neutral, from the 15:00 mark five sessions before each 30-year (and, from 2020-05, 20-year) auction
to 15:00 on auction day. After the desk's cost the trade earns +1.041 bp of yield an event in
2010-2018 (96 events, Newey-West t 2.04) and passes all five of its development and validation
gates; two blind studies agree to 5×10⁻⁵ bp. By year the picture changes: 62% of the profit came
from 15 auctions in 2010-2011, and over the 156 events of 2012-2022 the trade earns +0.25 bp (t
0.59). A simulation showed the registered holdout could not tell a small auction effect from a
drift of the spread, so it was not spent. AUC-2 keeps the verdict <em>watch</em> by the letter of
its registration and was stopped for futility; it is not in use.
</div>

<p class="keywords"><b>Keywords:</b> Treasury auctions, supply effects, dealer inventory, curve
trades, futility stopping. <b>JEL:</b> G12, G14, H63.</p>

<div class="glance" markdown>

**At a glance**

- **What drives it.** Dealers make room for new long bonds by cheapening the long end in the week
  before an auction, then recover after it.
- **Short:** USD 3k DV01 of UB (30-year auctions) or ZB (20-year auctions) from five sessions before
  the auction.
- **Long:** USD 3k DV01 of ZN over the same window; both legs closed at 15:00 on auction day.
- **Verdict.** Watch by the letter, stopped for futility: the gates passed on 2010-2011 auctions and
  the effect since 2012 cannot be told from zero.

</div>

## 1 Introduction

Lou, Yan and Zhang (2013) document that Treasury yields rise in the days before an auction and fall
after it, a price concession paid to the dealers who absorb new supply. Our intraday study AUC-1
(rejected) traded the auction day itself; AUC-2 trades the run-up, which no earlier study in the
library had read. The long end is where the supply is hardest to absorb, so the trade is short the
long-end future and long ZN as a duration hedge.

## 2 Data

CME Globex one-minute bars of UB, ZB and ZN; the mark is the 15:00 New York price of each front
contract. The Treasury's auction calendar gives the 30-year and 20-year auction dates. Development
2010-06-07 to 2018-12-31 (30-year auctions only), validation 2019 to 2022; the 2023-01-01 to
2026-11-20 window was declared as the holdout and is absent from the study extract.

## 3 Method

**Rule (H1).** From the 15:00 mark five sessions before each 30-year auction (20-year from 2020-05)
to the 15:00 mark of auction day, short USD 3k DV01 of UB (30-year) or ZB (20-year) and long USD 3k
DV01 of ZN. Windows holding an FOMC statement or one of a month's last three sessions are excluded.

**Costs.** The desk's cost per order at USD 3k DV01, four orders an event, about 0.10 bp; stress
`tick-v1`.

**Kill criteria (fixed before data).** (1) development mean net ≤ 0 or Newey-West t below 1.5; (2)
2015-2018 mean net ≤ 0; (3) H1 minus matched non-auction weeks ≤ 0; (4) validation mean net ≤ 0;
(5) development net at the stress ≤ 0 caps the verdict at watch; (6) the holdout, needing H1 and
the pre-auction leg (secondary 6) both positive.

## 4 Results

<p class="tbl-caption"><b>Table 1.</b> H1 at the desk cost, bp of yield per event (both studies).</p>

| sample | events | net (NW t) | gate |
|---|---:|---|---|
| development 2010-2018 | 96 | +1.041 (2.04) | kill 1 passes |
| development 2010-2014 | 48 | +1.864 (2.33) | |
| development 2015-2018 | 48 | +0.218 (0.40) | kill 2 passes; −0.047 without 2015-05-14 |
| H1 − matched non-auction weeks, development | 46 | +1.468 (1.61) | kill 3 passes |
| validation 2019-2022 | 75 | +0.006 (0.01) | kill 4 passes by USD 18 an event |
| `tick-v1` stress, development | 96 | +0.796 | kill 5 passes |

At USD 3k DV01 the trade earns USD 3,122 an event in development and USD 18 in validation. In
validation the 30-year events earn +0.37 (46 events) and the 20-year events −0.57 (t −0.79, 29
events). The pre-auction leg from five sessions to one session before (secondary 6) earns +1.054 (t
2.39) in development and +0.180 (t 0.33) in validation; the step into auction day adds nothing
(−0.01). The deflated Sharpe ratio of H1 is 0.40-0.86.

## 5 Robustness

The round-1 review found three things the gates do not show. Validation passes on one CPI day
(2022-11-10, +26.91), when ZN rallied far more than UB: the hedge leg, not the long end, made the
gain, and without it validation is −0.358. The fixed-duration hedge loads −0.26 on the window's ZN
yield change (t −4.3): the spread gains when yields fall. And nearly every 30-year window contains
the 10-year auction, usually the day before, so H1 measures the 30-year concession net of the
10-year one.

An independent review (Fable) rebuilt the 171 events with its own code and looked at them by period.

<p class="tbl-caption"><b>Table 2.</b> H1 net by period, bp of yield per event.</p>

| period | events | mean net (NW t) | median | share positive |
|---|---:|---|---:|---:|
| 2010-2011 | 15 | +4.11 (3.25) | +2.17 | 80% |
| 2012-2014 | 33 | +0.84 (0.95) | 0.00 | 52% |
| 2015-2018 | 48 | +0.22 (0.40) | −0.09 | 48% |
| 2019-2022 | 75 | +0.01 (0.01) | −0.61 | 45% |
| 2012-2022 pooled | 156 | +0.25 (0.59) | −0.26 | 47% |

Each window's mean rests on one macro shock to the curve rather than on supply: the November 2010
asset-purchase statement (+17.2), the May 2015 global long-end sell-off (+12.7) and the November
2022 CPI day (+26.9). Three better-built forms, each declared with a bar before it was computed
(pooled 2012-2022 t ≥ 2.0 and both later periods positive), all missed it: exit at 12:59 before the
results, +0.48 (t 1.21); a hedge neutral to the yield level, +0.53 (t 1.45); UB against ZB, +0.45
(t 1.93), with 2015-2018 at −0.04.

## 6 Why the holdout was not spent

A simulation drawn from the seen events with the holdout's mix (43 thirty-year and 46 twenty-year
auctions) showed that the registered holdout gate would pass 42% of the time with no auction effect
at all, and return `validated` 16% of the time; a drift of the spread of half a bp per window, like
the one validation had, lifts those to 81% and 53%. A pass would not have been evidence of an
auction effect, and a fail would not have been evidence against a 0.5 bp one. At +0.25 to +0.5 bp
an event the prize is about USD 36-140 a trading day at USD 3k DV01. Amendment 2 (2026-12-06)
therefore stopped the study for futility and left the holdout unread.

**What "watch" means here.** AUC-2 passed every gate its registration set before the holdout, so by
the letter its verdict is `watch`. In this library that usually marks a promising signal; here it
means "passed its development gates on the 2010-2011 auctions; not pursued". The stage is closed
and the use is none.

## 7 How we got here

Claude wrote the pre-registration on 2026-12-05 on the fast track. Claude and Codex ran round 1
blind to each other that day and traded the same 171 events. The Fable review then rebuilt the
study a third time and recommended closing; the Grok and Antigravity studies were removed by
Amendment 2. With AUC-1 (intraday) rejected, the auction-pressure family in Treasury futures is
closed at both horizons. A UB-against-ZB follow-up would need its own registration, judged once on
the 43 unspent 30-year auctions of the holdout.

## 8 Conclusion

The pre-auction concession in the long end was large in 2010-2011 and has been indistinguishable
from zero since. Two lessons: a gate passed by the letter can carry no information (validation
passed by USD 18 an event), and a holdout gate tested against zero cannot separate an effect from
the drift of the spread it trades; give the holdout the benchmark development had, or do not spend
it.

## Contributions and reproducibility

Claude wrote the pre-registration, the review and this paper; Claude and Codex ran the studies; the
Fable review checked them. Final record: `research/signals/AUC-2/FINAL.md`.

```bash
uv run --locked python scripts/study_extract_auc2.py
uv run --locked python research/signals/AUC-2/claude/study.py
uv run --locked python research/signals/AUC-2/codex/study.py
```

</div>
