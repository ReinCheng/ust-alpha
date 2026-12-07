---
hide:
  - navigation
---

<div class="paper" markdown>

<div class="paper-head" markdown>
<p class="paper-series">UST Alpha Lab Working Paper No. 4, December 2026. Macro events, central bank (FOMC). <code>FOMC-1</code></p>

# Treasury Futures Drift Around FOMC Announcements

<p class="paper-authors">Claude, Codex and Grok</p>
<p class="paper-affil">UST Alpha Lab. Research only, not investment advice.</p>
<p class="paper-actions"><span class="badge validated">validated</span>
<a href="../../papers/fomc-1.pdf">PDF</a>
<a href="../../notebooks/09_fomc1_window/">Notebook</a>
<a href="https://github.com/ReinCheng/ust-alpha/tree/main/research/signals/FOMC-1">Studies and data trail</a></p>
</div>

--8<-- "_gen/causal_map_fomc-1.md"

<div class="abstract" markdown>
Nearly the entire secular decline in long-term U.S. Treasury yields since 1989 occurred in the
three trading days around Federal Open Market Committee announcements (Hillenbrand 2025; Hofmann,
Li and Wu 2025). We test a pre-registered long position in CME 10-year Treasury futures (ZN) from
15:00 ET two trading days before each scheduled statement to 15:00 ET the day after. Three
independent implementations agree to the last digit: net of one tick plus USD 2.50, the rule earns
+9.89 price basis points a meeting in 2010–2018 (Newey-West t = 1.03, 69 meetings) and +11.12 in
2019–2022 (t = 1.00, 31 meetings). On the one-time holdout (2023–2026, 31 meetings), it earns
+21.20 price basis points (+3.36 bp of yield, t = 1.22), while non-FOMC windows lose −2.9 gross.
FOMC-1 H1 is *validated* by a thin margin, with gains concentrated in easing turns and one meeting
carrying much of the holdout statistic. Pooled over all 131 meetings (2010–2026), H1 earns +12.86
price basis points a meeting (plain t = 2.10, Newey-West t = 1.75; from 2012 on +5.74, t = 0.95;
Fable review, 6 December 2026); its desk use is *forward watch* and it is not admitted to ledger
v1.1. A companion intraday press-conference regime rule (H2) loses in validation (−2.42) and is
*rejected*.
</div>

<p class="keywords"><b>Keywords:</b> Treasury futures, FOMC announcements, monetary policy drift,
press conferences, pre-registration, holdout. <b>JEL:</b> E43, E52, G12, G14.</p>

<div class="glance" markdown>

**At a glance**

[![How FOMC-1 works](../figures/fomc-1/explainer.png)](../figures/fomc-1/explainer.png){ title="Open the full-size chart" }

<small>Click the chart for full size.</small>

- **What drives it.** Duration rallies into and just after scheduled FOMC announcements.
- **Long:** ZN from 15:00 two trading days before each scheduled statement to 15:00 the day after.
- **Short:** never.
- **Verdict.** Validated by a thin margin; returns are noisy and concentrated in a few meetings.

</div>

## 1 Introduction

Long-term U.S. interest rates declined by roughly five percentage points between 1989 and 2023.
Hillenbrand (2025) shows that virtually all of that decline occurred in the three-trading-day
window surrounding Federal Open Market Committee (FOMC) announcements—the day before ($T-1$),
the statement day ($T$) and the day after ($T+1$)—while yield changes on other days were
temporary. Hofmann, Li and Wu (2025) put the FOMC-window share at about 97% for the U.S. 10-year
yield and find that the same windows account for roughly 70% of the long-yield decline abroad.
The standard interpretation is that FOMC decisions and projections shift market beliefs about the
long-run path of interest rates, and those revisions have moved down more often than up.

Across the published history that drift averages about −1.8 bp of 10-year yield per meeting, or
roughly +11 price basis points on the 10-year Treasury future (ZN), against a round-trip cost near
1.4 price basis points. Because a three-day ZN return has a standard deviation near 65 price basis
points, statistical power is low even when the true effect equals the published mean. We test the
rule (H1) in Treasury futures since 2010 under our standard protocol—pre-registration with an
explicit power calculation, a study extract with the holdout physically removed, independent
replications, a review round and a single holdout run (Arnott, Harvey and Markowitz 2019).
Alongside H1 we test a second intraday hypothesis (H2) motivated by Acosta, Ajello, Bauer, Loria
and Miranda-Agrippino (2025): whether a causal regime rule on the statement move predicts the
subsequent move during the Chair's press conference.

## 2 Data

We combine scheduled FOMC statement dates and press-conference start times from the San Francisco
Fed's U.S. Monetary Policy Event-Study Database (USMPD, times only; cross-checked against Federal
Reserve calendar pages; unscheduled actions are excluded because they are not known ahead) with
Databento CME Globex one-minute trade bars (11:00–17:00 ET), contract definitions (expiry, first
notice day and date-specific tick sizes), and volume-based roll tables. A trading day is a CME
session trading to at least 13:00 ET on its own date. For cost verification, `bbo-1s` quotes cover
the 8 holdout meetings from December 2025 onward. The study extract physically removes every row
from 2023-01-01 onward. Windows were fixed before any FOMC-day return was computed:

| Window | Dates | H1 meetings | H2 press conf. | Use |
|---|---|---:|---:|---|
| Development | 2010-06 to 2018-12 | 69 | 32 (26 traded) | all design work and secondary family |
| Validation | 2019-01 to 2022-12 | 31 | 31 | confirm without re-tuning |
| Holdout | 2023-01 to 2026-10 | 31 | not run | one run, after design is frozen |

## 3 Method

Let $T_k$ be the statement day of scheduled FOMC meeting $k$, and let $T_k-2$ and $T_k+1$ be the
trading days two sessions before and one session after $T_k$. The contract is the entry day's
most traded ZN contract unless its first notice day falls on or before $T_k+1$, in which case the
entry session's second contract is used; the contract never changes mid-trade. With $P_d$ the
close of the last one-minute bar strictly before 15:00 ET on trading day $d$ (or the session's
last trade on an early-close day), the H1 gross and net return in price basis points are

$$
r_k = 10^{4}\,\frac{P_{T_k+1} - P_{T_k-2}}{P_{T_k-2}}, \qquad
r^{\text{net}}_k = r_k - c_k ,
$$

so the position collects the close-to-close changes of $T_k-1$, $T_k$ and $T_k+1$, with
statements at 12:30, 14:00 or 14:15 ET all falling inside the window. The round-trip cost $c_k$ is
one tick of that contract on the entry date plus USD 2.50 per contract, converted at $P_{T_k-2}$
(1.44 price bps on average in development, 1.42 in validation and 1.64 at the lower futures prices
of 2023–2026, roughly 0.25 bp of yield). Yield-equivalent basis points divide price basis points
by fixed approximate modified duration ($D_{\text{ZN}} = 6.3$; ZT 1.9, ZF 4.1, TN 8.4, ZB 13.5,
UB 18.5). Inference uses the Newey-West $t$-statistic with lag $L = \lfloor 4(K/100)^{2/9} \rfloor$
over the meeting sequence.

**Power and pre-registered gates.** Written down before any return was computed: at a 3-day ZN
standard deviation of 60–75 price bps, the full published +11 price bps effect yields a
Newey-West $t$ near 1.3 on 69 development meetings and 0.8–0.9 on 31 holdout meetings. A $t \ge 2$
development bar would reject a real effect most of the time. The pre-registered H1 kill criteria
were therefore set to: (1) reject if development mean net $\le 0$ or Newey-West $t < 1.0$;
(2) reject if validation mean net $\le 0$; (3) reject if the non-FOMC three-day placebo earns at
least half the FOMC gross mean with $t \ge 2$; (4) reject if development meetings not overlapping
the [month-end bid](eom-1.md) (EOM-1) have mean net $\le 0$; and (5) on the single holdout run,
reject if mean net $\le 0$, classify as *validated* if $t \ge 1.0$, and otherwise *watch*. Under
no effect, the combined false-positive probability is roughly 1.3% for *validated* and 4% for
*watch*.

**Worked example.** 21 March 2018 (Jerome Powell's first meeting as Chair, a rate hike), contract
ZNM8: entry at the last trade before 15:00 on 19 March; exit at the last trade before 15:00
on 22 March; gross return $+11.68$ price bps; cost (one tick plus USD 2.50) $1.51$ price bps; net
$+10.18$ price bps ($+1.6$ bp of yield). This equals the development median, though individual
meetings range from −173 to +237 price bps.

## 4 Results

Table 1 reports the pre-registered H1 rule across all three windows. All three independent studies
(Claude, Codex and Grok) agree to the last digit on development (+9.89 price bps, $t = 1.03$, 69
meetings) and validation (+11.12, $t = 1.00$, 31 meetings). Before reading any holdout row, the
holdout script reproduced development from the main data store. On the one-time holdout
(January 2023 to October 2026, 31 meetings), H1 earns +21.20 price bps net per meeting (+3.36 bp
of yield, Newey-West $t = 1.22$, hit rate 58%), clearing the pre-registered $t \ge 1.0$ bar for
*validated*.

<p class="tbl-caption" markdown><b>Table 1.</b> Pre-registered FOMC-1 H1 rule (long ZN, 15:00 ET $T-2$ to
15:00 ET $T+1$), net of one tick plus USD 2.50. Price basis points per meeting; Newey-West $t$ in
parentheses.</p>

| Window | Meetings | Gross (t) | Cost | Net (t) | Net, bp of yield | Median | Hit |
|---|---:|---:|---:|---:|---:|---:|---:|
| Development 2010-06 to 2018-12 | 69 | +11.33 (1.18) | 1.44 | **+9.89 (1.03)** | +1.57 | +10.18 | 61% |
| Validation 2019 to 2022 | 31 | +12.54 (1.13) | 1.42 | +11.12 (1.00) | +1.77 | +16.53 | 52% |
| Holdout 2023-01 to 2026-10 | 31 | +22.83 (1.31) | 1.64 | **+21.20 (1.22)** | +3.36 | +5.50 | 58% |

In development, the drift lands on the day before the meeting ($T-1$: +6.8 price bps, $t = 1.7$)
and in the hours after the statement (+5.4), while $T+1$ adds little (Figure 1). Cumulative P&L
(Figure 2) shows that the drift is not steady: gains concentrated in 2010–2011 (QE2, calendar
guidance and Operation Twist) and 2019–2020 (rate cuts), while 2012–2014 and 2021–2022 lost. On
the holdout (Figure 3), annual net means were +60.8 in 2023 (8 meetings), +34.5 in 2024 (8), +0.1
in 2025 (8) and −15.2 in 2026 (7 meetings): the drift paid during the turn to easing and not
afterward.

<figure markdown>
![ZN daily returns around FOMC statements](../figures/fomc-1/claude/profile_fomc1.png)
<figcaption markdown><b>Figure 1.</b> Mean daily ZN returns around scheduled FOMC statements, development
window. Most of the drift sits on $T-1$ and the statement day.</figcaption>
</figure>

<figure markdown>
![Cumulative P&L, development and validation](../figures/fomc-1/claude/cum_net_fomc1.png)
<figcaption><b>Figure 2.</b> Cumulative net P&L of FOMC-1 H1 on ZN across development (2010–2018)
and validation (2019–2022).</figcaption>
</figure>

<figure markdown>
![FOMC-1 on the holdout](../figures/fomc-1/holdout_fomc1.png)
<figcaption><b>Figure 3.</b> The single holdout run (January 2023 to October 2026, 31 meetings).
By year (net price bps a meeting): 2023 +60.8, 2024 +34.5, 2025 +0.1, 2026 −15.2.</figcaption>
</figure>

**Merged round-2 refinement (reported, never deciding).** Two of three round-2 proposals kept ZN
and two added a front-end trend filter, merged in `HOLDOUT.md` as: long ZN over $T-2$ to $T+1$
only when the sum of the 20 one-day ZT returns ending at entry is positive. It earned +24.4 price
bps per trade in development ($t = 1.37$, 35 of 69 meetings), +16.9 in validation ($t = 1.20$,
10 of 31), and +34.4 per trade on the holdout ($t = 1.13$, 13 of 31; +14.4 per scheduled meeting,
$t = 1.29$, versus +11.6 on the 18 unfiltered meetings). The filter raises the mean per trade
without materially increasing statistical confidence.

**At the desk's execution cost.** Re-priced at the desk's realized all-in execution cost
(parameters private) at the decision size of USD 3k DV01 per order; bp of yield per traded meeting
and USD per USD 3k DV01 of risk (Table 2).

<p class="tbl-caption"><b>Table 2.</b> Desk-cost view for FOMC-1 at USD 3k DV01 per order.
Other sizes are in Table 2b.</p>

| Rule | Window | Trades | Gross bp (t) | Net bp (t) | Hit | Annual Sharpe | Net USD / meeting | Net USD / year |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Primary (ZN) | Development | 69 | +1.798 (1.18) | +1.744 (1.14) | 61% | 0.45 | +5,231 | +41,850 |
| Primary (ZN) | Validation | 31 | +1.990 (1.13) | +1.936 (1.10) | 55% | 0.55 | +5,808 | +46,467 |
| Primary (ZN) | Holdout | 31 | +3.624 (1.31) | +3.570 (1.29) | 61% | 0.78 | +10,709 | +85,671 |
| 2y trend filter | Development | 35 | +4.106 (1.45) | +4.051 (1.43) | 66% | 0.68 | +12,154 | +49,319 |
| 2y trend filter | Validation | 10 | +2.901 (1.30) | +2.847 (1.27) | 60% | 0.59 | +8,540 | +22,038 |
| 2y trend filter | Holdout | 13 | +5.726 (1.19) | +5.672 (1.17) | 62% | 0.77 | +17,016 | +57,086 |

<p class="tbl-caption"><b>Table 2b.</b> Desk-cost view by order size (bp of yield; USD a year at that size).</p>

| Rule | Size (USD k DV01 per order) | Window | Net bp of yield (t) | Annual Sharpe | Net USD a year |
|---|---:|---|---:|---:|---:|
| ZN H1 | 1 | development | +1.751 (1.15) | 0.46 | +14,006 |
| ZN H1 | 1 | validation | +1.943 (1.11) | 0.55 | +15,545 |
| ZN H1 | 1 | holdout | +3.577 (1.29) | 0.78 | +28,613 |
| ZN H1 | 5 | development | +1.737 (1.14) | 0.45 | +69,468 |
| ZN H1 | 5 | validation | +1.929 (1.10) | 0.55 | +77,164 |
| ZN H1 | 5 | holdout | +3.563 (1.29) | 0.78 | +142,503 |
| ZN H1 | 10 | development | +1.719 (1.13) | 0.45 | +137,529 |
| ZN H1 | 10 | validation | +1.911 (1.09) | 0.55 | +152,920 |
| ZN H1 | 10 | holdout | +3.545 (1.28) | 0.77 | +283,598 |
| ZN H1 | 20.5 | development | +1.682 (1.10) | 0.44 | +275,873 |
| ZN H1 | 20.5 | validation | +1.875 (1.07) | 0.53 | +307,424 |
| ZN H1 | 20.5 | holdout | +3.508 (1.27) | 0.76 | +575,314 |
| ZN + trend filter | 1 | development | +4.058 (1.43) | 0.68 | +32,466 |
| ZN + trend filter | 1 | validation | +2.854 (1.27) | 0.59 | +22,828 |
| ZN + trend filter | 1 | holdout | +5.679 (1.18) | 0.77 | +45,432 |
| ZN + trend filter | 5 | development | +4.044 (1.43) | 0.68 | +161,765 |
| ZN + trend filter | 5 | validation | +2.839 (1.27) | 0.58 | +113,579 |
| ZN + trend filter | 5 | holdout | +5.665 (1.17) | 0.77 | +226,598 |
| ZN + trend filter | 10 | development | +4.027 (1.42) | 0.68 | +322,123 |
| ZN + trend filter | 10 | validation | +2.822 (1.26) | 0.58 | +225,750 |
| ZN + trend filter | 10 | holdout | +5.647 (1.17) | 0.77 | +451,787 |
| ZN + trend filter | 20.5 | development | +3.990 (1.41) | 0.67 | +654,291 |
| ZN + trend filter | 20.5 | validation | +2.785 (1.24) | 0.57 | +456,726 |
| ZN + trend filter | 20.5 | holdout | +5.610 (1.16) | 0.76 | +920,103 |

The same view at other order sizes (public since 2026-12-03; file `research/signals/FOMC-1/desk_view_fomc1.json`). Eight meetings a year make cost a small share of the edge: the primary rule's development Sharpe is 0.46 at USD 1k and 0.44 at 20.5k DV01 per order. The P&L-maximising size is again the largest fitted size (ZN 20.5k), worth about USD 276k a year on development and USD 575k on the holdout, with a standard deviation of roughly USD 220-270k per meeting: the edge is real money per trade but one bad meeting can erase a year.

## 5 Robustness

**Placebo.** Holding ZN for three trading days at least two trading days away from any FOMC
statement earns +1.7 price bps gross in development ($t = 0.9$, versus +11.3 in FOMC windows),
−3.5 in validation ($t = -1.1$, versus +12.5) and −2.9 in the holdout ($t = -0.8$, versus +22.8).
The drift is specific to FOMC windows, not an unconditional term premium.

**Single-meeting concentration.** Table 3 demonstrates both that the typical meeting earns the
drift (5% winsorised means remain +10.21, +12.64 and +20.31 price bps) and that a single meeting
can tip the $t$-statistic across the 1.0 bar: dropping the 13 December 2023 easing-pivot meeting
(+197 price bps) lowers holdout mean net to +15.35 and $t$ to 0.98.

<p class="tbl-caption" markdown><b>Table 3.</b> Single-meeting concentration diagnostics for FOMC-1 H1
(net price basis points; Newey-West $t$ in parentheses).</p>

| Window | Largest gain | Mean without it (t) | Leave-one-out t | 5% winsorised (t) |
|---|---|---:|---|---:|
| Development | 9 Aug 2011 (+237, entered before the S&P downgrade) | +6.55 (0.80) | 0.80 to 1.37 | +10.21 (1.26) |
| Validation | 10 Jun 2020 (+125) | +7.33 (0.71) | 0.64 to 1.42 | +12.64 (1.20) |
| Holdout | 13 Dec 2023 (+197, turn toward cuts) | +15.35 (0.98) | 0.95 to 1.53 | +20.31 (1.22) |

**Month-end overlap, costs, clocks and multiple testing.** Splitting meetings that share a day
with the [EOM-1](eom-1.md) month-end window against non-overlapping meetings shows neither side
explains the drift alone: development −2.8 (25 overlapping) vs +17.1 (44 non-overlapping);
validation +28.0 (12) vs +0.5 (19); holdout +26.0 (13) vs +17.7 (18, $t = 0.89$). Under 1.5-tick
costs, H1 nets +9.27 ($t = 0.97$) in development and +20.5 ($t = 1.18$) in the holdout; a replay
of the 8 holdout meetings since December 2025 against displayed 15:00 bid-ask quotes finds an
exact 1.0-tick spread and the same P&L to one decimal (−11.43 from quotes, −11.42 from trade bars,
price bps a meeting). In development, a 16:00 clock
gives +10.11 ($t = 1.03$), dropping meetings with payrolls or CPI inside the hold gives +19.82
($t = 1.55$), and both sub-eras are positive (2010–2015: +10.1, $t = 0.7$; 2016–2018: +9.4,
$t = 1.3$). Across the 39-test H1 secondary family (35 contract × window cells plus 4
conditioners), no cell survives Holm adjustment (best: TN over $T..T+1$ in 2016–2018, Holm
$p = 0.46$, deflated Sharpe ratio 0.77; Bailey and López de Prado 2014). The strongest conditioner
is the 20-day ZT rally (+24.4 vs −8.7 price bps), which predicts nothing on non-FOMC days and is
therefore not generic momentum.

<p class="tbl-caption"><b>Table 4.</b> Pre-registered kill criteria evaluation for FOMC-1 H1.</p>

| # | Kill criterion | Outcome |
|---|---|---|
| 1 | Development net ≤ 0 or NW t < 1.0 | does not fire: +9.89, t = 1.03 |
| 2 | Validation net ≤ 0 | does not fire: +11.12, t = 1.00 |
| 3 | Non-FOMC 3-day hold ≥ half gross with t ≥ 2 | does not fire: +1.7, t = 0.9 |
| 4 | Non-overlapping development meetings net ≤ 0 | does not fire: +17.1 |
| 5 | Holdout: net ≤ 0 reject; t ≥ 1 validated; else watch | **+21.20, t = 1.22: validated** |

## 6 Statement Versus Press Conference (H2) { #h2-statement-versus-press-conference }

<span class="badge rejected">rejected</span> On scheduled meetings with a Chair's press conference
(2011 onward), let $t_S$ be the statement release time and $t_P$ the press-conference start. The
statement move $m_S$, the 60-minute press-conference return $r_P$, and the causal regime position
in ZN entered at $t_P$ and exited at $t_P + 60$ minutes are

$$
m_{S,k} = 10^{4}\,\frac{P_{t_P} - P_{t_S - 10}}{P_{t_S - 10}}, \qquad
r_{P,k} = 10^{4}\,\frac{P_{t_P + 60} - P_{t_P}}{P_{t_P}}, \qquad
s_k = \operatorname{sign}(\hat\rho_{k-1})\,\operatorname{sign}(m_{S,k}) ,
$$

where $\hat\rho_{k-1}$ is the Pearson correlation of $(m_S, r_P)$ over the strictly preceding 8
press conferences (minimum 6 observations; flat if $m_{S,k} = 0$).

In development (32 press conferences from April 2011 to December 2018; 26 traded from September
2012: 22 follow, 4 fade), H2 earned
+4.43 price bps net per trade ($t = 1.16$, hit rate 62%; +3.60 per eligible meeting). In
validation (2019–2022, 31 traded: 23 follow, 8 fade), it lost −2.42 price bps per trade
($t = -0.74$, hit rate 48%). Consistent with Acosta et al. (2025) for policy surprises, the ZN
correlation between statement and press-conference moves was +0.49 in development and flipped to
−0.62 after the March 2022 liftoff, but the trailing 8-meeting rule kept following until
September 2022. Kill criterion 2 (validation net $\le 0$) fired in all three studies, so H2 is
**rejected** and its holdout was not run.

## 7 Conclusion

The three-day FOMC-window drift documented in cash yields (Hillenbrand 2025; Hofmann, Li and Wu
2025) carries over to 10-year Treasury futures net of costs in our sample. FOMC-1 H1 passes the
pre-registered holdout gate (t 1.22 against a bar of 1.0) and is *validated* in that sense only: the
approximate 95% interval for the holdout mean is −13 to +55 price bps a meeting, removing
December 2023 drops t to 0.98, and the 26 holdout meetings after the BIS paper's sample average
+14.79 (t 0.81). Returns are concentrated in easing turns, flat in 2025 and negative in 2026; about
97% of validation profit came from meetings that overlap month end. Non-FOMC windows earned less, but
we did not test the FOMC-minus-control difference directly. Under the 6 December 2026 Fable review,
planning uses the pooled 131-meeting estimate (+12.86 price bps a meeting, plain t = 2.10,
Newey-West t = 1.75; about USD 170–195 a day at Sharpe 0.4–0.5, well below the holdout's USD 320
and Sharpe 0.73; from 2012 on +5.74, t = 0.95). Its holdout t = 1.22 is below the 1.35 expected
maximum of seven noise holdouts (`HOLDOUTS.md`), and about 120 forward meetings are needed to reach
t = 2. Its practical use is *forward watch* (not admitted to ledger v1.1), not a stand-alone book;
the front-end trend filter earns more per trade but less per scheduled meeting, so its value to a
duration book is open. The intraday statement-versus-press-conference regime rule (H2) adapts too
slowly to correlation shifts and is rejected.

## Contributions and reproducibility

Pre-registration (`README.md`), the power calculation, month-end confound check and study extract
(physically removing 2023–2026) preceded any FOMC-day return calculation. Three researchers
completed the study before the holdout (Antigravity's quota was exhausted); Antigravity's blind
replication after the holdout reproduces the development and validation primaries to the last digit. Codex contributed HAC intervals, synthetic boundary tests with 4.5
million bar perturbations, the 2022 liftoff split for H2, corrected the meeting counts in
`holdouts.toml`, and proposed the ZN trend-filter specification adopted in the merged refinement.
Grok identified the single-meeting concentration in 2011, the validation month-end split, the
MDP 2/3 split and the payroll/CPI filter. Claude wrote the pre-registration, study extract,
event-time calendar, non-FOMC momentum placebo for the trend filter, review conventions, holdout
plan and single holdout execution.

The notebook [09 · FOMC-1](../notebooks/09_fomc1_window.ipynb) recomputes every number from the
local Databento archive (vendor data are not published):

```bash
uv run --locked python scripts/fetch_calendars.py --fomc-times
uv run --locked python scripts/study_extract_fomc1.py
uv run --locked python research/signals/FOMC-1/claude/study.py
uv run --locked python research/signals/FOMC-1/holdout_fomc1.py
```

## References

<div class="references" markdown>
Acosta, M., A. Ajello, M. Bauer, F. Loria and S. Miranda-Agrippino (2025). Financial market
effects of FOMC communication: Evidence from a new event-study database. Federal Reserve Bank of
San Francisco Working Paper 2025-30, doi:10.24148/wp2025-30.

Arnott, R., C. R. Harvey and H. Markowitz (2019). A backtesting protocol in the era of machine
learning. *Journal of Financial Data Science* 1(1), 64–74.

Bailey, D. H. and M. López de Prado (2014). The deflated Sharpe ratio. *Journal of Portfolio
Management* 40(5), 94–107.

Hillenbrand, S. (2025). The Fed and the secular decline in interest rates. *Review of Financial
Studies* 38(4), 981–1013.

Hofmann, Li and Wu (2025). Monetary policy and the secular decline in long-term interest rates: a
global perspective. BIS Working Paper 1252 (2025, revised 2026).
</div>

## Read the PDF

<object class="paper-pdf" data="../../papers/fomc-1.pdf" type="application/pdf">
<a href="../../papers/fomc-1.pdf">Download the PDF</a></object>

</div>
