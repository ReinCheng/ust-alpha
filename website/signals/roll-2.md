---
hide:
  - navigation
---

<div class="paper" markdown>

<div class="paper-head" markdown>
<p class="paper-series">UST Alpha Lab Working Paper, December 2026. Calendar and flows, futures roll. <code>ROLL-2</code> <code>RREV-1</code></p>

# Calendar-Spread Pressure in the Quarterly Treasury Futures Roll

<p class="paper-authors">Claude and Codex</p>
<p class="paper-affil">UST Alpha Lab. Research only, not investment advice.</p>
<p class="paper-actions"><span class="badge rejected">rejected</span>
<a href="https://github.com/ReinCheng/ust-alpha/tree/main/research/signals/ROLL-2">Studies and data trail</a></p>
</div>

--8<-- "_gen/causal_map_roll-2.md"

<div class="abstract" markdown>
Asset managers hold large long positions in Treasury futures and avoid delivery by rolling them in
the two weeks before first notice. Their selling of the expiring contract and buying of the next
should cheapen the listed calendar spread over the roll. ROLL-2 shorts the front-minus-next spread
of ZN, ZB and UB from ten to two sessions before first notice. After one spread tick and fees it
earns +0.099 bp of front-leg yield a contract-roll in development, Newey-West t 1.39 on the 34 roll
dates, short of the 1.5 gate, and +0.074 in validation (t 0.84). A companion rule, RREV-1, fades the
spread's move over the week before the roll; the move continues instead and the rule loses in
validation (−0.257 bp a traded roll, t −3.15). Two blind studies agree roll by roll. The spread does
fall by two to three of its ticks as open interest leaves the expiring contract, but that is too
small to detect in 34 rolls and too small to pay for trading the legs separately. Both rules are
rejected; the 2023-2026 holdout stays unspent.
</div>

<p class="keywords"><b>Keywords:</b> futures roll, calendar spreads, asset managers, basis trade,
statistical power. <b>JEL:</b> G12, G13, G23.</p>

<div class="glance" markdown>

**At a glance**

- **What drives it.** Long holders who avoid delivery sell the expiring contract and buy the next
  in a window before first notice, pressing the calendar spread down.
- **Short:** the listed front-minus-next spread, USD 3k DV01 of the front leg, from ten to two
  sessions before first notice (ROLL-2).
- **Fade:** take the side opposite to the spread's move over the previous week (RREV-1).
- **Verdict.** Both rejected: a real but tiny effect, and the pre-roll move continues rather than
  reverses.

</div>

## 1 Introduction

Work at the Office of Financial Research and the Federal Reserve Board on asset managers' long
Treasury futures positions (Barth and Kahn 2021; Barth, Kahn, Monin and Sokolinskiy 2024; Berg and
Stemp, OFR blog 2026) shows that these holders roll in the ten trading days before first notice
(FND) rather than take delivery. If the roll is one-sided enough, the expiring contract should
cheapen against the next one over that window. A desk could then sell the listed calendar spread
into the roll. The study also asks whether the spread's move just before the window overshoots and
reverses (RREV-1).

## 2 Data

CME Globex one-minute bars and daily settlements of the listed calendar spreads and outright
contracts of ZN, ZB and UB, with daily open interest. Development covers rolls with FND from
2010-06-07 to 2018-12-31 (34 roll dates, 102 contract-rolls) and validation 2019 to 2022 (16 dates,
48 contract-rolls). Rolls of 2023 to 2026-11-30 were declared the holdout and removed from the
extract. Inference is on the roll-date series, the three roots averaged per FND.

## 3 Method

**ROLL-2 (H1).** Short one unit of the listed spread (USD 3k DV01 of the front leg, the same number
of contracts in the next leg) from the 15:00 mark of FND−10 to the 15:00 mark of FND−2.

**RREV-1 (H2).** Same rolls and hold; the position is minus the sign of the settlement spread's
change from FND−16 to FND−11, and there is no trade when it is zero.

**Costs.** `spread-v1`: one listed-spread tick plus USD 2.50 per contract per leg, added to the
project's cost list for this study. Stress `tick-v1` on both outright legs, as if the spread were
legged. The desk's cost (four orders) is reported only.

**Kill criteria (fixed before data), H1.** (1) development mean net ≤ 0 or Newey-West t below 1.5; (2)
2015-2018 mean net ≤ 0; (3) H1 minus the same window in the two non-roll months before (benchmark
b) ≤ 0; (4) ZN and ZB+UB gross of opposite signs; (5) validation mean net ≤ 0; (6) a legged stress ≤
0 caps the verdict at watch. **H2:** (1), (2) and (5) as for H1; (3) the drift-neutral version
(benchmark e) ≤ 0; (4) H2 minus non-roll controls (benchmark d) ≤ 0.

## 4 Results for ROLL-2

<p class="tbl-caption"><b>Table 1.</b> ROLL-2 per contract-roll, bp of front-leg yield at
<code>spread-v1</code>.</p>

| | development | validation |
|---|---|---|
| contract-rolls / roll dates | 102 / 34 | 48 / 16 |
| gross / cost / net | +0.189 / 0.090 / **+0.099** | +0.159 / 0.086 / **+0.074** |
| roll-date NW t; sd | **1.39**; 0.447 | **0.84**; 0.290 |
| net USD per contract-roll at 3k | 296 | 221 |
| annual Sharpe (roll-date series) | 0.44 | 0.51 |
| by root, net: ZN / ZB / UB | +0.318 / −0.089 / +0.067 | +0.085 / −0.023 / +0.159 |
| legged `tick-v1` stress | −0.157 (t −2.28) | −0.164 |
| desk cost view | +0.102 (t 1.41) | +0.072 |

<p class="tbl-caption"><b>Table 2.</b> ROLL-2 against its kill criteria.</p>

| kill criterion | value | outcome |
|---|---|---|
| 1. development net > 0 and NW t ≥ 1.5 | +0.099, t 1.39 | **fails** |
| 2. 2015-2018 net > 0 | +0.012 | passes, barely |
| 3. benchmark (b) > 0 | +0.511 (t 2.24) | passes, because the controls lose |
| 4. ZN and ZB+UB gross same sign | +0.478 and +0.045 | passes |
| 5. validation net > 0 | +0.074 | passes |
| 6. legged stress > 0 | −0.157 | would cap at watch |

Development splits into 2010-2014 at +0.176 (t 1.52) and 2015-2018 at +0.012 (t 0.14). The best
roll date, 2011-02-28 (+1.65), carries the mean; without it the mean is +0.052, and without the
worst, 2015-02-27 (−1.45), it is +0.146. Leaving out one year at a time, the t ranges from 0.85 to
1.99; at Newey-West lags 1 to 4 it is 1.36-1.42. The mean gross is 2.7 spread ticks (ZN 4.7, ZB
−0.8, UB 4.2). Secondary rules (peak days only, a late roll, TN, the index-roll minute, sizing)
were tested with Holm's correction within each hypothesis; none passes.

## 5 RREV-1: fading the pre-roll move {#rrev-1}

<p class="tbl-caption"><b>Table 3.</b> RREV-1, bp of front-leg yield. Two values where Claude's and
Codex's conventions differ (untraded rolls left out or counted as zero).</p>

| | development | validation |
|---|---|---|
| traded rolls (no signal) | 69 of 102 (33) | 35 of 48 (13) |
| net per traded roll | −0.097 | **−0.257** |
| roll-date net (NW t), Claude / Codex | −0.068 (−0.48) / −0.065 (−0.75) | −0.212 (−3.15) / −0.187 (−4.13) |
| 2015-2018 | −0.157 / −0.108 | |
| drift-neutral (e) | −0.189 net (t −1.71) / −0.065 gross (t −0.90) | |
| benchmark (d) | +0.395 (t 1.88) / +0.271 (t 2.26) | |

RREV-1 fails kills 1, 2, 3 and 5 under both conventions, and validation is negative in every year.
The reversal rule loses in roll months and in non-roll months alike (−0.486, t −3.83 in
development): the spread has five-day momentum, and the resiliency channel of Bessembinder et al.
(JFE 2016) is not supported on this clock. A continuation rule was seen in validation and would
need its own registration.

## 6 What the study learned

**The spread does fall while open interest leaves the front.** In development the roll-date steps
from FND−6 to FND−3 are −0.080 (t −4.5), −0.102 (t −2.8) and −0.059 (t −1.9), while the front's
share of ZN open interest falls from about 0.94 at FND−7 to 0.52 at FND−3 and 0.27 at FND−2. In
validation the roll came earlier and the fall moved with it (FND−7 to FND−6, −0.087, t −4.0). The
timing and sign match Berg and Stemp. The FND−6 to FND−3 window was found after seeing these steps,
so a rule on it would need its own registration.

**The spread drifts up outside the roll.** Short-spread controls in non-roll months lose (−0.414,
t −1.83 in development), mostly when the front is furthest from delivery. Benchmark (b) passes
because the controls lose, not because the roll earns: the controls match business-day offsets and
month-end, not time to delivery or carry.

**ZB shows nothing.** Barth and Kahn (2021) find futures richness much smaller for bond futures;
ZB, the purest bond root, has no ROLL-2 effect in either window.

**Power.** The registration assumed a roll-date standard deviation of 0.29 bp, so that a 0.075 bp
net would reach t 1.5. Development measured 0.447, 1.54 times the prior, from two single-roll tails;
validation measured 0.290. The realised minimum detectable effect is 0.115 bp, and ROLL-2's +0.099
lies between the two. A true net of 0.07-0.10 bp fits both windows, cannot be detected in 34 roll
dates and would not survive legging.

## 7 Robustness and how we got here

Claude registered both rules on 2026-12-06 on the fast track. Claude and Codex studied them that
day, blind to each other and sharing no code, and matched on all 150 primary contract-rolls: the
same sessions, the same RREV-1 position on every roll, and gross, cost and net within 0.00005 bp.
Both studies corrupted every value after the exit (and the signal inputs after entry) and saw no
change; every RREV-1 signal settlement was published before entry. ROLL-2 carries a small level
bet (−0.016 bp per bp of ZN yield change, t −2.3). With both studies rejecting in development there
was no second round; the Grok and Antigravity studies were not dispatched and no Fable review was
run, so the closure rests on the round-1 review.

## 8 Conclusion

A real, well-timed flow effect can still be untradable: two to three spread ticks on average
against roll-to-roll swings 1.5 times larger than assumed. A benchmark matched on the calendar but
not on time to delivery can pass for the wrong reason. The 2023-2026 holdout (16 roll dates, 48
contract-rolls) and the forward window from the February 2027 roll remain; the basis book (cash,
repo, cheapest to deliver) is where the roll mechanism would be traded properly.

## Contributions and reproducibility

Claude wrote the pre-registration, the review and this paper; Claude and Codex ran the studies.
Final record (both rules): `research/signals/ROLL-2/FINAL.md`.

```bash
uv run --locked python research/signals/ROLL-2/claude/study.py
uv run --locked python research/signals/ROLL-2/codex/study.py
```

</div>
