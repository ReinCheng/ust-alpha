---
hide:
  - navigation
---

<div class="paper" markdown>

<div class="paper-head" markdown>
<p class="paper-series">UST Alpha Lab Working Paper No. 2, December 2026. Macro events, Treasury supply (auctions). <code>AUC-1</code></p>

# Intraday Price Pressure Around U.S. Treasury Auctions in Futures

<p class="paper-authors">Claude, Codex, Grok and Antigravity</p>
<p class="paper-affil">UST Alpha Lab. Research only, not investment advice.</p>
<p class="paper-actions"><span class="badge rejected">rejected</span>
<a href="../../papers/auc-1.pdf">PDF</a>
<a href="../../notebooks/07_auc1_auction_pressure/">Notebook</a>
<a href="https://github.com/ReinCheng/ust-alpha/tree/main/research/signals/AUC-1">Studies and data trail</a></p>
</div>

--8<-- "_gen/causal_map_auc-1.md"

<div class="abstract" markdown>
Primary dealers hedge anticipated Treasury supply ahead of 13:00 ET coupon auctions and unwind
once allotments are known, producing an intraday inverted-V yield pattern in cash bonds (Fleming,
Liu and Nguyen 2026). We test whether this pressure is tradable in CME Treasury futures (ZF, ZN,
ZB, UB) by shorting the tenor-matched front future from 10:00 to 12:59 ET and buying it from
13:05 to 16:05 ET. Four independent implementations agree to the third decimal: the pre-registered
rule earns +0.441 bp of yield gross per auction in 2010–2018 (Newey-West t = 3.02, 386 auctions)
and +0.299 in 2019–July 2024 (t = 1.62, 317 auctions), whereas matched control days lose −0.34 bp in development.
Two round trips cost 0.391 bp in development (0.393 in validation), leaving net returns near zero (+0.051 development, −0.094
validation); AUC-1 is *rejected* (validation net ≤ 0, kill criterion 2; corrected 2026-12-05 from
*watch*). An improved design trading 5-, 10-, 20- and 30-year auctions
on UB (AUC-1b) passed development (+0.382, t = 2.79) and validation (+0.347, t = 2.17), then
failed the August 2024–November 2026 holdout (gross +0.028, net −0.281, t = −1.25, 109 auctions)
and is *rejected*.
</div>

<p class="keywords"><b>Keywords:</b> Treasury futures, Treasury auctions, primary dealers, price
pressure, pre-registration, holdout. <b>JEL:</b> G12, G14, E43.</p>

<div class="glance" markdown>

**At a glance**

[![How AUC-1 works](../figures/auc-1/explainer.png)](../figures/auc-1/explainer.png){ title="Open the full-size chart" }

<small>Click the chart for full size.</small>

- **What drives it.** Dealers absorb new Treasury supply: yields drift up before the 13:00 auction close and ease afterwards.
- **Long:** 13:05-13:55 after a coupon auction.
- **Short:** 10:00-12:59 before the auction.
- **Verdict.** Rejected: the pattern was real before costs, but two round trips cost about as much as it earned, validation net was negative, and the follow-up failed its holdout.

</div>

## 1 Introduction

The U.S. Treasury sells new 2- to 30-year nominal notes and bonds at scheduled monthly auctions;
competitive bids close at 13:00 ET and results are released a few minutes later. Although auction
supply is announced days in advance, primary dealers absorb a large share of each offering under
balance-sheet constraints, selling or hedging duration ahead of the close and covering once
allotments are known. Fleming, Liu and Nguyen (2026) measure this inverted-V pattern minute by
minute over 33 years (1991–2024) of interdealer cash Treasury trading: yields rise over the
180 minutes before the close and fall over the 180 minutes after results by 0.68–1.19 bp in total
(0.33–0.91 bp since 2015), absent on matched non-auction days and largely explained by net order
flow.

We ask whether the same auction price pressure appears in CME Treasury futures—which track
cheapest-to-deliver issues rather than cash on-the-runs—and whether it is large enough to pay for
crossing the bid-offer twice. Following our working-paper protocol (Arnott, Harvey and Markowitz
2019), we pre-registered the primary rule, built a study extract with the post-sample holdout
physically removed, ran four independent implementations, reconciled conventions in a review
round, and tested the single winning follow-up design (AUC-1b) once on the untouched holdout.

## 2 Data

We combine the Treasury nominal fixed-coupon auction calendar and results from Treasury FiscalData
(supplemented by TreasuryDirect for auctions newer than FiscalData's 2026-10-08 record; floating
rate notes are retained solely to exclude their dates from control days), Federal Reserve FOMC
statement and minutes calendars, Databento CME Globex one-second front-contract trade bars
(09:45–16:30 ET, excluding the 08:25–09:05 windows of the GK-112 holdout), contract- and
date-specific tick sizes, and `bbo-1s` quotes from 2025-11-30 onward for spread verification.
Exclusions remove non-13:00 closing times, FOMC statement days, early-close sessions, Databento
degraded days, quality-excluded sessions, and the USD 25 million contingency test reopening on
2021-12-02. Windows were fixed before any return was computed:

| Window | Dates | Use |
|---|---|---|
| Development | 2010-06-07 to 2018-12-31 | all design work, secondary family and conditioners |
| Validation | 2019-01-01 to 2024-07-31 | confirm sign and size (ends with SR 1188 sample) |
| Holdout | 2024-08-01 to 2026-11-20 | after the cash paper's sample (July 2024); one run, after design is frozen |

## 3 Method

The primary set $P$ comprises nominal fixed-coupon 5-, 7-, 10-, 20- and 30-year auctions closing
at 13:00 ET (20-year auctions begin in May 2020; 2- and 3-year auctions on ZT are secondary only
because ZT's round-trip yield cost alone exceeds the cash effect). Each original tenor maps to a
front-contract future held fixed for the entire day: 5-year to ZF, 7- and 10-year to ZN, 20-year
to ZB and 30-year to UB.

On each eligible auction $a$ with competitive close $T_c = 13{:}00$ ET, four trade prices are taken
from one-second front-contract bars: pre-leg entry $A$ (first trade at or after 10:00:00), pre-leg
exit $B$ (last trade before 12:59:00), post-leg entry $C$ (first trade at or after 13:05:00, once
results are public) and post-leg exit $D$ (last trade before 16:05:00). The pre- and post-leg price
returns (in price basis points) and the yield-equivalent gross and net P&L (in basis points of
yield per auction) are

$$
r_{\text{pre},a} = 10^{4}\,\frac{B_a - A_a}{A_a}, \qquad
r_{\text{post},a} = 10^{4}\,\frac{D_a - C_a}{C_a},
$$

$$
g_a = \frac{-r_{\text{pre},a} + r_{\text{post},a}}{D_{\text{root}}}, \qquad
n_a = g_a - c_{\text{pre},a} - c_{\text{post},a},
$$

where the rule is short one DV01 unit over the pre-leg and long one DV01 unit over the post-leg,
using fixed approximate CTD modified durations $D_{\text{root}}$: ZF 4.1, ZN 6.3, ZB 13.5 and
UB 18.5 (ZT 1.9 and TN 8.4 in secondary tests). Each leg pays one tick (the contract's tick on
that date) plus USD 2.50 per contract, converted at that leg's entry price and divided by
$D_{\text{root}}$. Two round trips average 0.39 bp of yield (ZF 0.42, ZN 0.46, ZB 0.35, UB 0.24;
ZT 0.87 before its tick halved in December 2018). Inference uses Newey-West $t$-statistics with
lag $L = \lfloor 4(T/100)^{2/9} \rfloor$ over time-ordered auctions. Matched control days take the
same weekday one week before and one week after each auction (shifted to the nearest clean trading
day without any note, bond or FRN auction, FOMC statement, early close or degraded session).

**Worked example.** 30-year bond auction, 9 February 2012, on UB (a large realization illustrating
the mechanics; the median auction earns near zero): $A = 153.90625$, $B = 152.96875$ (pre-leg
$-60.91$ price bps); $C = 153.21875$, $D = 153.75000$ (post-leg $+34.67$ price bps); gross
$= (60.91 + 34.67)/18.5 = +5.17$ bp of yield; cost for two round trips $= 0.24$ bp; net
$= +4.93$ bp.

**Kill criteria** (fixed in advance for AUC-1): (1) reject as a stand-alone trade if development
mean net $\le 0$ or Newey-West $t < 2.0$; (2) reject if validation mean net $\le 0$; (3) reject
if control-day mean gross is at least 50% of auction-day gross with $t \ge 2$; (4) flag (not kill)
if starting the post-leg at $T_c + 15$ min removes more than 75% of post-leg gross; (5) reject if
holdout mean net $\le 0$. If criterion 1 fires but the existence test passes (development gross
$> 0$ with $t \ge 2$ and criterion 3 does not fire), the pre-registered status is *watch*.

## 4 Results

Table 1 reports the pre-registered primary rule across set $P$. All four independent studies agree
to the third decimal. In development (2010–2018), gross P&L is +0.441 bp of yield per auction
($t = 3.02$), with both the pre-leg (+0.170) and post-leg (+0.272) positive, confirming that the
SR 1188 inverted V carries over to futures at roughly half the cash magnitude. However, two round
trips cost 0.391 bp, leaving net P&L at +0.051 bp ($t = 0.35$). In validation (2019–July 2024),
gross shrinks to +0.299 bp ($t = 1.62$) and net is −0.094 bp ($t = -0.51$), with the post-leg
falling to +0.023 bp.

<p class="tbl-caption" markdown><b>Table 1.</b> Pre-registered AUC-1 calendar rule on primary set $P$ (5-,
7-, 10-, 20- and 30-year auctions), yield-equivalent bp per auction; Newey-West $t$ in
parentheses.</p>

| Window | Dates | Auctions | Gross (t) | Cost | Net (t) | Pre-leg | Post-leg |
|---|---|---:|---:|---:|---:|---:|---:|
| Development | 2010-06 to 2018-12 | 386 | **+0.441 (3.02)** | 0.391 | +0.051 (0.35) | +0.170 | +0.272 |
| Validation | 2019-01 to 2024-07 | 317 | +0.299 (1.62) | 0.393 | −0.094 (−0.51) | +0.276 | +0.023 |

Figure 1 shows the average auction-day yield path against matched non-auction control days. Yields
rise into the 13:00 close and fall after results, whereas matched control days display the mirror
image (−0.34 bp gross in development, −0.01 in validation). The auction-minus-control gap is large (+0.78 bp, $t = 4.8$),
but a trader earns the auction-day path, not the gap. Figure 2 plots cumulative gross and net P&L
across development and validation.

<figure markdown>
![Average auction-day path versus control days](../figures/auc-1/claude/path_auc1.png)
<figcaption><b>Figure 1.</b> Average yield-equivalent path on auction days versus matched control
days from 10:00 to 16:05 ET.</figcaption>
</figure>

<figure markdown>
![Cumulative gross and net P&L of the pre-registered rule](../figures/auc-1/claude/cum_net_auc1.png)
<figcaption><b>Figure 2.</b> Cumulative gross and net P&L of the pre-registered AUC-1 rule across
development (2010–2018) and validation (2019–July 2024).</figcaption>
</figure>

**At the desk's execution cost.** Re-priced at the desk's realized all-in execution cost
(parameters private) at the decision size of USD 3k DV01 per order; bp of yield per auction and
USD per USD 3k DV01 of risk (Table 2).

<p class="tbl-caption"><b>Table 2.</b> Desk-cost view for primary AUC-1 at USD 3k DV01 per order.
Other sizes are in Table 2b.</p>

| Window | Auctions traded (two round trips each) | Gross bp (t) | Net bp (t) | Hit | Annual Sharpe | Net USD / auction | Net USD / year |
|---|---:|---:|---:|---:|---:|---:|---:|
| Development | 386 | +0.441 (3.02) | +0.343 (2.34) | 56% | 0.80 | +1,028 | +46,428 |
| Validation | 317 | +0.299 (1.62) | +0.207 (1.12) | 53% | 0.51 | +621 | +35,531 |

<p class="tbl-caption"><b>Table 2b.</b> Desk-cost view by order size (bp of yield; USD a year at that size).</p>

| Rule | Size (USD k DV01 per order) | Window | Net bp of yield (t) | Annual Sharpe | Net USD a year |
|---|---:|---|---:|---:|---:|
| Primary | 1 | development | +0.364 (2.49) | 0.85 | +16,426 |
| Primary | 1 | validation | +0.227 (1.23) | 0.56 | +12,997 |
| Primary | 5 | development | +0.322 (2.20) | 0.75 | +72,630 |
| Primary | 5 | validation | +0.187 (1.01) | 0.46 | +53,450 |
| Primary | 10 | development | +0.274 (1.87) | 0.64 | +123,490 |
| Primary | 10 | validation | +0.140 (0.76) | 0.35 | +80,064 |

The same view at other order sizes (public since 2026-12-03; file `research/signals/AUC-1/desk_view_auc1.json`). Unlike the monthly and meeting trades, AUC-1 trades often and pays two round trips per auction, so cost bites as size grows: the development Sharpe falls from 0.85 at USD 1k to 0.64 at 10k DV01 per order, and validation from 0.56 to 0.35. On validation the P&L-maximising size by contract is ZF 11k (about USD 87k a year), ZB 10k (USD 11k) and UB 8k (USD 14k); ZN has no positive size.

## 5 Robustness

**By tenor.** Table 3 disaggregates set $P$ by tenor. The 5-, 10- and 30-year auctions each earn
nearly +0.58 bp gross in development, with 30-year on UB netting +0.346 bp because of UB's lower
cost per bp of yield. The 7-year auction shows no effect in either window; 72% of 7-year auctions
fall in the last days of the month, when month-end index-extension buying lifts duration. As
expected in the pre-registration, 2- and 3-year auctions on ZT lose about 0.6 bp net.

<p class="tbl-caption" markdown><b>Table 3.</b> AUC-1 gross and net yield-equivalent bp per auction by
tenor and mapped futures contract (Newey-West $t$ in parentheses).</p>

| Tenor → contract | Dev gross (t) | Dev net | Val gross (t) | Val net |
|---|---:|---:|---:|---:|
| 5-year → ZF | +0.585 (1.85) | +0.165 | +0.840 (2.10) | +0.404 |
| 7-year → ZN | +0.020 (0.12) | −0.436 | −0.157 (−0.49) | −0.626 |
| 10-year → ZN | +0.573 (1.67) | +0.117 | +0.295 (0.68) | −0.172 |
| 20-year → ZB | — | — | +0.205 (0.77) | −0.151 |
| 30-year → UB | +0.584 (2.30) | +0.346 | +0.335 (0.51) | +0.111 |

**Decay over time, FOMC minutes and cost stress.** Consistent with SR 1188's cash findings, the
futures effect more than halved after 2014: 2010–2014 (196 auctions) earned +0.660 bp gross
($t = 2.78$, net +0.270), whereas 2015–2018 (190 auctions) fell to +0.215 gross ($t = 1.29$,
net −0.176) and 2019–July 2024 (317 auctions) earned +0.299 gross ($t = 1.62$, net −0.094).
Dropping FOMC-minutes days reduces development net to −0.060 ($t = -0.40$) and validation net to
−0.121 ($t = -0.65$): the 22 development auctions on FOMC-minutes days (minutes released at 14:00,
inside the post-leg) averaged +2.3 bp gross and carried the entire development net. Stressing
costs to 1.5 ticks lowers net to −0.115 ($t = -0.78$) in development and −0.262 ($t = -1.42$) in
validation.

**Cross-curve spillover and multiple testing.** Ten-year auctions move the long end of the curve
strongly, matching SR 1188 Table 4: trading 10-year auctions on ZF yields +0.843 gross ($t = 2.54$,
dev net +0.421, val net −0.078), on ZB +0.628 gross ($t = 2.10$, dev net +0.280, val net +0.263),
and on UB +0.885 gross ($t = 2.86$, dev net +0.648, val net +0.382). Across the secondary family
of 224 distinct cells plus 4 pre-registered conditioners (228 tests on dealer share, concession
size and offering size), no positive cell survives Holm adjustment; all 45 Holm-significant cells are
net losses (40 on 2- and 3-year ZT auctions, five on ZN), and the deflated Sharpe ratio (Bailey and López de
Prado 2014) of the best cell is approximately $1\times 10^{-8}$.

<p class="tbl-caption"><b>Table 4.</b> Pre-registered kill criteria evaluation for AUC-1.</p>

| # | Kill criterion | Outcome |
|---|---|---|
| 1 | Development net ≤ 0 or NW t < 2.0 | **fires**: +0.051, t = 0.35 |
| 2 | Validation net ≤ 0 | **fires**: −0.094, t = −0.51 |
| 3 | Control days ≥ half of gross with t ≥ 2 | does not fire: control days −0.34 |
| 4 | Post-leg entry at +15 min loses > 75% | no flag: 53% lost in development (validation: +0.023 to −0.068) |
| — | Existence: development gross > 0, t ≥ 2 | passes (a note; the *watch* clause covers kill 1 only, and kill 2 fires) |

*Correction 2026-12-05 (results audit, finding M1).* This page first gave AUC-1 the status *watch*
because the existence test passes. The pre-registered *watch* clause applies only when criterion 1
fires and the existence test passes; criterion 2 (validation net ≤ 0) also fires, and it is a
rejection on its own. AUC-1 is therefore *rejected*; the development existence result stays as a
note. AUC-1b is unchanged.

## 6 Improved Design and Holdout (AUC-1b) { #auc-1b-the-improved-design-and-the-holdout }

<span class="badge rejected">rejected</span> In round 2 each researcher proposed one improved
design selected strictly on development data (171 variants searched in total), facing a fixed
advancement gate of development net Newey-West $t \ge 2.5$ and positive validation net (Table 5).

<p class="tbl-caption" markdown><b>Table 5.</b> Round-2 improved auction designs (AUC-1b candidates),
yield-equivalent bp per auction; Newey-West $t$ in parentheses.</p>

| Proposer | Design | Dev net (t) | Val net (t) | Gate |
|---|---|---:|---:|---|
| Antigravity | 5/10/20/30y auctions on UB; 10:00–12:59, 13:05–13:55 | +0.382 (2.79) | +0.347 (2.17) | pass, **chosen** |
| Codex | 10y reopenings on UB; long 13:05–13:30 | +0.336 (2.66) | +0.072 (0.44) | pass (51 auctions) |
| Claude | 10/20/30y auctions on UB; both full legs | +0.419 (1.88) | +0.356 (1.40) | fail |
| Grok | 10/30y auctions on UB; long 13:05–14:05 | +0.209 (2.03) | −0.075 (−0.52) | fail |

Antigravity's design was chosen, with one change: Antigravity defined tenors by remaining maturity
(288 development auctions); the frozen holdout rule uses original term (290). It trades the broadest
sample (290 development auctions
vs 51 for Codex), routes every eligible 5-, 10-, 20- and 30-year auction through UB (the lowest
cost per bp of yield, about 0.11 bp per leg), and exits the post-leg at 13:55 ET, before the
14:00 FOMC-minutes release and capturing the fast portion of the rebound. Claude reproduced it
independently using exact original-term tenor parsing (development +0.346, $t = 2.53$; validation
+0.369, $t = 2.28$). Figure 3 shows development and validation performance. The pre-registration
(`AUC-1b.md`) and holdout script were committed before any holdout row was read.

<figure markdown>
![AUC-1b in development and validation](../figures/auc-1/gemini/fig4_auc1b_proposal.png)
<figcaption><b>Figure 3.</b> AUC-1b cumulative P&L and diagnostics in development and validation
prior to the single holdout run.</figcaption>
</figure>

**The single holdout run (2024-08-01 to 2026-11-20, 109 auctions).** Table 6 and Figure 4 report
the untouched post-sample holdout. Gross auction-day return collapsed to +0.028 bp
($t = 0.12$; pre-leg +0.06, $t = 0.28$), leaving net P&L at −0.281 bp ($t = -1.25$). Every holdout
year was negative (2024 −0.14, 2025 −0.29, 2026 −0.33); by tenor, only the 10-year remained
positive (+0.32 net on 28 auctions, a subgroup and not evidence). Matched control days earned
+0.195 bp gross ($t = 0.88$), putting auction minus control at −0.167 bp.

<p class="tbl-caption" markdown><b>Table 6.</b> AUC-1b one-time holdout results (109 auctions,
2024-08-01 to 2026-11-20), yield-equivalent bp per auction; Newey-West $t$ in parentheses.</p>

| Check | Auctions | Gross (t) | Cost | Net (t) |
|---|---:|---:|---:|---:|
| All eligible auctions | 109 | +0.028 (0.12) | 0.309 | **−0.281 (−1.25)** |
| Without FOMC-minutes days | 91 | +0.050 (0.24) | 0.308 | −0.259 (−1.27) |
| Costs at 1.5 ticks | 109 | +0.028 (0.12) | — | −0.424 (−1.89) |
| Control days (same clocks) | 109 | +0.195 (0.88) | — | auction − control: −0.167 |

<figure markdown>
![AUC-1b on the holdout](../figures/auc-1/holdout_auc1b.png)
<figcaption><b>Figure 4.</b> AUC-1b on the untouched post-sample holdout (August 2024 to
November 2026, 109 auctions).</figcaption>
</figure>

Replaying the 48 holdout auctions from 9 December 2025 (quotes available from 28 November) against
displayed `bbo-1s` UB quotes gave an average quoted spread of 1.01 ticks (the largest four-clock
auction average 1.25) and net P&L of −0.281 bp against −0.334 from trade bars on the same auctions:
the one-tick cost assumption is about right (the replay does not check quote age or depth), and what
failed was the gross effect itself. The mean stress cost on the holdout is 0.452 bp, and the
control row counts the 109 auctions with matched controls. Seven of the 109 holdout auctions
(7 October to 18 November 2026) fall in a date range an earlier project had already used; it
tested no auction rule, so the holdout is fresh for this rule but not for every price in it.
Four of the five pre-registered
holdout kill criteria fire (kill 1 net $\le 0$, kill 3 ex-minutes net $\le 0$, kill 4 auction minus
control $\le 0$, and kill 5 1.5-tick net $\le 0$; kill 2 pre-leg $\le 0$ does not). **AUC-1b is
rejected.**

## 7 Conclusion

The intraday auction pattern documented by Fleming, Liu and Nguyen (2026) in cash Treasuries shows up
in Treasury futures as a gross auction-day pattern, strongest early in development (2010-2014). We
measured cash and futures on different clocks and samples, so we do not claim a ratio between them.
Even in sample, two round-trip spreads consumed the gross edge of the pre-registered rule
(validation post-leg +0.023 bp, t 0.17). On the August 2024–November 2026 holdout the UB follow-up
earned +0.028 bp gross (95% interval about −0.41 to +0.47), which rejects the tradable rule but does
not rule out a small effect; the change in buyer mix described by SR 1188 is a plausible explanation
that we did not test. AUC-1b is rejected, and AUC-1 is rejected too (validation net ≤ 0); the
auction-day pattern may still be re-measured on future data as a research note, not for live
trading or conditioning.

## Contributions and reproducibility

Pre-registration (`README.md`), the holdout declaration and the study extract (physically removing
the holdout and the GK-112 08:30 windows) preceded all return calculations. Codex contributed the
strictest inference (HAC intervals, paired clustered controls, 36.5 million corrupted inputs in the
causal check) and identified the missing FRN dates in the round-1 calendar fetch. Antigravity
contributed the sharpest structural diagnostics (FOMC-minutes concentration, fast rebound, closest
contract), spotted the USD 25 million contingency test auction and designed AUC-1b. Grok enforced
the strictest reading of `watch`, audited fills and contracts, and tested the 2015 feed split.
Claude wrote the pre-registration, study extract, review conventions, independent reproduction of
AUC-1b, and ran the single holdout script and desk-cost evaluation.

The notebook [07 · AUC-1](../notebooks/07_auc1_auction_pressure.ipynb) recomputes every number
from the local Databento archive (vendor data are not published):

```bash
uv run --locked python scripts/fetch_calendars.py
uv run --locked python scripts/study_extract_auc1.py
uv run --locked python research/signals/AUC-1/claude/study.py
uv run --locked python research/signals/AUC-1/holdout_auc1b.py
```

## References

<div class="references" markdown>
Arnott, R., C. R. Harvey and H. Markowitz (2019). A backtesting protocol in the era of machine
learning. *Journal of Financial Data Science* 1(1), 64–74.

Bailey, D. H. and M. López de Prado (2014). The deflated Sharpe ratio. *Journal of Portfolio
Management* 40(5), 94–107.

Fleming, M. J., W. Liu and G. Nguyen (2026). Intraday price pressure and order flow around U.S.
Treasury auctions. Federal Reserve Bank of New York Staff Report 1188 (March 2026, revised October
2026), doi:10.59576/sr.1188.
</div>

## Read the PDF

<object class="paper-pdf" data="../../papers/auc-1.pdf" type="application/pdf">
<a href="../../papers/auc-1.pdf">Download the PDF</a></object>

</div>
