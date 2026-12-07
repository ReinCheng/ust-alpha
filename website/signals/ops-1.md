---
hide:
  - navigation
---

<div class="paper" markdown>

<div class="paper-head" markdown>
<p class="paper-series">UST Alpha Lab Working Paper, December 2026. Macro events, official purchase operations. <code>OPS-1</code></p>

# Official Purchase Operations and the Purchased Sector of the Treasury Futures Curve

<p class="paper-authors">Claude, Codex, Grok and Antigravity</p>
<p class="paper-affil">UST Alpha Lab. Research only, not investment advice.</p>
<p class="paper-actions"><span class="badge validated">validated</span>
<a href="https://github.com/ReinCheng/ust-alpha/tree/main/research/signals/OPS-1">Studies and data trail</a></p>
</div>

--8<-- "_gen/causal_map_ops-1.md"

<div class="abstract" markdown>
When the Federal Reserve buys Treasuries in one maturity sector, the purchased securities richen
on the operation day (D'Amico and King 2013). We test a futures version, pre-registered before any
operation-day return was computed: on each Fed coupon-purchase day, hold a DV01-neutral pair, long
the future whose deliverable sector the Fed buys and short its nearest unpurchased neighbour, from
15:00 New York on the session before to the operation's close. Four independent implementations
trade the same 984 pairs. Net of the desk's cost (two round trips a pair at USD 3k DV01 a leg) the
rule earns +0.185 bp of yield a pair in 2010–2018 (Newey-West t 3.65) and +0.115 in 2019–2022
(t 1.67), and it beats the same pairs on nearby days without an operation. On the one-time holdout,
137 Treasury buybacks from May 2024 to November 2026, it earns +0.139 bp a pair (127 pairs,
t 1.23), above the pre-registered bar of 1.0: OPS-1 H1 is *validated*, thinly. Without its five best
days the holdout mean is zero, 2025 lost money and the rule loses at one tick of cost. The
round-2 long-end rule (R1, ultra bond against bond), the strongest in development, lost on the
buybacks (−0.058 bp a pair, t −0.48) and is *rejected*. The desk use is forward watch.
</div>

<p class="keywords"><b>Keywords:</b> quantitative easing, Treasury buybacks, local supply,
Treasury futures, relative value, pre-registration, holdout. <b>JEL:</b> E52, E58, G12, H63.</p>

<div class="glance" markdown>

**At a glance**

- **What drives it.** A large, price-insensitive buyer in one maturity sector on a pre-announced
  day; dealers pre-position and the sector richens against its neighbour into the operation's
  close.
- **Long** the future whose deliverable sector is being bought; **short** the nearest future that
  no operation that day covers, at equal DV01; 15:00 the session before to the operation close.
- **Verdict.** H1 validated by a thin margin on Treasury buybacks; the long-end refinement R1
  rejected. Use: forward watch.

</div>

## 1 Introduction

Between 2009 and 2014, and again from 2019 to 2022, the New York Fed's Desk bought Treasury coupon
securities in published maturity ranges on pre-announced days. D'Amico and King (2013) find that
in the 2009 programme the purchased securities' yields fell about 3.5 bp on operation days: a
*flow* effect of local supply on top of the *stock* effect of the programme. D'Amico, Gillet, Schulhofer-Wohl and Seida (2026) report that
in 2020–2022 operation flow effects worked mostly through relative prices within and across sectors,
strongest in the 2–7 year sector.

A futures desk cannot buy the particular bonds the Fed targets, but each Treasury future tracks a
deliverable basket with a known maturity range. If the purchased sector richens against its
unpurchased neighbour, a DV01-neutral pair of futures should collect part of that move without
taking a view on the level of rates. Futures see a sector only through one deliverable, so the
pre-registration set a tenth of the security-level effect as the floor to be tested for, about
0.35 bp of yield a pair. The study asks whether that pair earns money after the desk's cost, and
more than the same pair on matched days without an operation.

From 2023 the Fed made no coupon purchase of size while it ran down its balance sheet. The holdout therefore uses a related flow declared in
advance: the Treasury's own buyback programme, which from 2024 buys off-the-run nominal coupons in
published maturity buckets on scheduled days. A pass on buybacks is transfer evidence for the
mechanism; a failure rejects the rule for use on buybacks without refuting the Fed-purchase result.

## 2 Data

Fed operations come from the New York Fed's Treasury operation results (markets API, from 2010-07):
date, window open and close (New York time), maturity range, direction and par accepted. Treasury
buybacks come from the Fiscal Data buyback table: date, start and close time, operation type
(Liquidity Support or Cash Management), security type and maturity bucket. Prices are Databento CME
Globex one-minute trade bars for ZT, ZF, ZN, TN, ZB and UB with contract definitions and
volume-based roll tables. The study extract physically removed every bar from 2023 onward and every
buyback row; the holdout extract was built only after round 2 and the blind replication.

| Window | Dates (operation date) | Eligible days | Pairs | Use |
|---|---|---:|---:|---|
| Development | 2010-08-01 to 2018-12-31 | 764 | 532 | design, secondary family, round 2 choice |
| Validation | 2019-01-01 to 2022-12-31 | 405 | 452 | confirm without re-tuning; veto only in round 2 |
| Gap | 2023-01 to 2024-04 | none | none | no Fed coupon operation of size (balance-sheet runoff) |
| Holdout | 2024-05-01 to 2026-11-20 | 137 | 127 | Treasury buybacks; one run, after design was frozen |

Development operations run from August 2010 to October 2014 (QE2, Operation Twist, QE3), plus a few
2016–2017 small-value exercises that pass the size filter (6 pairs). Validation covers reinvestment
from August 2019 and the 2020–2022 programme. All 1,592 rows of the Fed operation file are
accounted for: 935 map to a traded future and 657 are excluded with a reason (other security types
270, below USD 100 million 6, no future's deliverable inside the range 288, no unpurchased hedge on
full-curve days in March–April 2020 92, no exit bar 1).

## 3 Method

**Processing steps (definitions 1–8 of the pre-registration).**

1. **Operations.** Fed "Outright Coupon Purchase" rows (direction +1) and "Outright Coupon Sale"
   rows (direction −1) with par accepted of at least USD 100 million; TIPS, bills, FRNs and agency
   debt excluded. For buybacks, every nominal-coupon Liquidity Support or Cash Management operation
   with par accepted above zero, direction +1; its maturity bucket ("a to b" from the operation
   date) is the range.
2. **Sector of a future.** For each future $F$ with minimum remaining term $m_F$ (ZT 1y9m, ZF 4y2m,
   ZN 6y6m, TN 9y5m from its 2016 launch, ZB 15y, UB 25y), the sector date $S_F(d)$ is the first
   day of the delivery month of $F$'s front contract on session $d$ plus $m_F$: the shortest
   deliverable maturity, a stated approximation of the cheapest to deliver. An operation *covers*
   $F$ if its range contains $S_F(d)$.
3. **Purchased futures.** $F$ is purchased on day $d$ if some operation that day covers it and all
   covering operations have the same direction; its exit is the latest close among them.
4. **Hedge.** $G$ is the future nearest to $F$ by $|m_G - m_F|$ (ties to the shorter) that no
   operation of the day covers; if none exists, $F$ is skipped.
5. **Position.** One unit per purchased $F$: direction × (long $F$, short $G$), USD 3k DV01 per
   leg, both legs on the contract that is front on day $d$.
6. **Marks.** Entry is the 15:00 mark of the session before $d$ (close of the 14:59 bar, fallback
   the last bar from 14:00). Exit is the close of the one-minute bar starting one minute before the
   operation's close time (fallback: the last bar in the 15 minutes before, same session).
7. **Returns.** With $P$ the futures price and $D$ a fixed modified duration (ZT 1.9, ZF 4.1, ZN
   6.3, TN 8.4, ZB 13.5, UB 18.5), each leg's P&L in yield basis points per unit long and the pair's
   P&L are

$$
r_X = \frac{10^{4}}{D_X}\,\frac{P_X^{\text{exit}} - P_X^{\text{entry}}}{P_X^{\text{entry}}}, \qquad
\pi = s\,(r_F - r_G), \qquad \pi^{\text{net}} = \pi - c ,
$$

   where $s$ is the direction and $c$ the cost of the pair.
8. **Costs.** The decision cost (`desk-v1`) is the desk's realised all-in cost (parameters private)
   for four orders of USD 3k DV01 a pair: one round trip in each leg. The stress (`tick-v1`) is one
   tick plus USD 2.50 per contract per round trip on both legs.

Statistics are per pair (the decision metric) and on the daily series of every eligible operation
day, a day with no tradable pair counting zero (Amendment 2), with the Newey-West $t$ at lag
$\max(\lfloor 4(T/100)^{2/9} \rfloor, 2)$.

**Worked example (mapping only).** A buyback in the "20Y to 30Y" bucket covers UB, whose shortest
deliverable sits 25 years after its delivery month, but not ZB (15 years). The nearest uncovered
future to UB is ZB, so the position is long UB, short ZB at equal DV01 from 15:00 the session before
to the 14:00 close. A "10Y to 20Y" buyback covers ZB; TN (9y5m) and UB (25y) are uncovered and TN
is nearer, so the pair is long ZB, short TN. In the holdout every UB pair was hedged with ZB and
every ZB pair with TN.

**Power and pre-registered gates.** A two-future pair over about 20 hours has a standard deviation
near 2 bp, so $t \ge 1.5$ on the development sample needs about 0.12 bp a pair. The kill criteria,
fixed before any statistic was computed: (1) development mean net per pair $\le 0$ or daily NW
$t < 1.5$ → reject; (2) validation mean net per pair $\le 0$ → reject; (3) if H1 does not beat
benchmark (b), matched non-operation days, in development, the verdict is at most *watch*; (4) after
two further blind studies, one holdout run on buybacks: mean net $\le 0$ → reject, *validated* if
the daily NW $t \ge 1.0$, else *watch*.

## 4 Results

Claude and Codex (round 1) and Grok and Antigravity (level-2 studies) trade the same 984
development and validation pairs, with the same (date, purchased future, hedge, direction) tuples
and daily gross equal to 0.0001 bp. Table 1 reports H1 across the three windows.

<p class="tbl-caption" markdown><b>Table 1.</b> OPS-1 H1, net of the desk cost at USD 3k DV01 per
order (four orders a pair). Yield basis points per pair; NW $t$ on the daily series of all eligible
days.</p>

| Window | Days | Pairs | Gross | Net | Daily NW t | `tick-v1` net | Hit | USD a pair net |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Development 2010–2018 | 764 | 532 | +0.268 | **+0.185** | **3.65** | −0.104 | 59% | +554 |
| Validation 2019–2022 | 405 | 452 | +0.199 | **+0.115** | 1.67 | −0.150 | 53% | +346 |
| Holdout 2024-05 to 2026-11 (buybacks) | 137 | 127 | +0.218 | **+0.139** | **1.23** | −0.225 | 53% | +418 |

**Development and validation.** Every development year with operations is positive (2010 +0.76,
2011 +0.23, 2012 +0.12, 2013 +0.13, 2014 +0.11 bp a pair); leaving out any year keeps the $t$
between 3.07 and 3.66. Validation is thin: 2019 −0.33, 2020 +0.08, 2021 +0.24, 2022 −0.01, so
dropping 2021 lowers the $t$ to 0.30. Against section 6 of the pre-registration, which expected
the gain inside the operation window, about half of it is in place before 09:00 (development
overnight +0.141, intraday +0.128 bp gross). Most development net is one pair: UB bought, hedged
with ZB on 272 of 278 pairs, earns +0.254 bp a pair (pair $t$ 6.65) and carries 72% of development
and 67% of validation net.

**Holdout.** On the 137 buyback days H1 earns +0.139 bp a pair net (USD 418 a pair, about USD 390 a
buyback day), with an annualised Sharpe of 0.81. The gain sits in the operation morning this time
(overnight +0.061, intraday +0.157 bp gross, intraday $t$ 2.38). Table 2 splits it, beside the
decision.

<p class="tbl-caption" markdown><b>Table 2.</b> H1 on the buyback holdout by subgroup (desk net, bp a
pair; daily NW $t$). Reported beside the decision, never deciding.</p>

| Split | Pairs | Net | t |
|---|---:|---:|---:|
| 2024 | 24 | +0.650 | 2.06 |
| 2025 | 48 | −0.216 | −1.10 |
| 2026 | 55 | +0.226 | 1.99 |
| ZT bought (1 month–2 years), hedge ZF | 38 | +0.361 | 1.26 |
| ZB bought (10–20 years), hedge TN | 29 | +0.286 | 1.58 |
| UB bought (20–30 years), hedge ZB = R1 | 30 | −0.058 | −0.48 |
| ZF, ZN, TN bought (3–10 years) | 30 | −0.012 to −0.159 | −0.04 to −0.64 |
| Liquidity Support | 100 | +0.159 | 1.45 |
| Cash Management | 27 | +0.067 | 0.22 |
| On a coupon auction day | 54 | −0.072 | −0.38 |
| No coupon auction | 73 | +0.296 | 2.07 |

The ten "2Y to 3Y" buybacks cover no future's deliverable and count as flat days.

## 5 Round 2: the Long End (R1)

Because two thirds of the Fed-day profit came from one pair, Amendment 3 allowed a round 2 before
the holdout. Eight variants were declared and committed before any was scored, chosen on development
only by the highest daily NW $t$ among variants with positive development `tick-v1` net; validation
could only veto.

<p class="tbl-caption" markdown><b>Table 3.</b> Round 2 variants (desk net, bp a pair; daily NW $t$;
`tick-v1` net in development). Claude and Codex agree to the fourth decimal.</p>

| Variant | Dev net (t) | Dev `tick-v1` | Val net (t) | Outcome |
|---|---:|---:|---:|---|
| H1 as registered | +0.185 (3.65) | −0.104 | +0.115 (1.67) | unchanged |
| R1 long end (UB bought) | +0.254 (6.39) | +0.030 | +0.271 (2.96) | **chosen** |
| R2 long end, par-bond durations | +0.264 (6.03) | +0.009 | +0.215 (3.02) | eligible, second |
| R3 long end, then fade to 15:00 | +0.324 (5.53) | −0.124 | +0.338 (2.47) | fails tick stress |
| R4 risk-weighted H1 | +0.253 (4.86) | −0.114 | +0.079 (1.47) | fails tick stress |
| R5 risk-weighted with the fade | +0.319 (4.50) | −0.416 | −0.001 (−0.02) | vetoed |
| R6 no ZT leg | +0.198 (3.99) | −0.077 | +0.113 (1.47) | fails tick stress |
| R7 entry conventions repaired | +0.166 (3.25) | −0.123 | +0.133 (2.01) | fails tick stress |
| R8 clean hedge | +0.299 (4.81) | +0.006 | +0.233 (3.26) | eligible, third |

R1 was the strongest result in the study: development $t$ 5.86 without its five best days,
leave-one-year-out 4.88 to 6.45, deflated Sharpe 0.9997 over 15 trials, and Antigravity's blind
replication from the pre-registration alone reproduced it to the fourth decimal. But its choice was
not blind (the UB split had been reported on both windows before Amendment 3), it was narrow, and on
Fed days the UB pair peaked at the operation close and was given back by the next afternoon. Only
30 buybacks in the holdout reached the UB sector, so its expected holdout $t$ was about 0.7 even if
the effect were as large as in development. On the buybacks R1 lost −0.058 bp a pair (30 pairs,
$t$ −0.48; −0.266 without its five best days): rejected. The long-end flow effect found on Fed
purchase days did not appear on Treasury buybacks.

## 6 Robustness

**Matched non-operation days (benchmark b).** For each pair, the same pair with the same clocks on
sessions 7 and 14 days before and after with no operation. In development H1 beats them by +0.207 bp
a pair ($t$ 2.34, 370 pairs matched), in validation by +0.126 ($t$ 1.20). On the holdout the matched
sessions lost −0.186 bp a pair ($t$ −2.58) and buyback days beat them by +0.433 ($t$ 3.70, 120
days): the pairs drifted against the purchased leg in 2024–2026 and buyback days reversed that
drift. This is the strongest holdout evidence for the mechanism, but it was not the decision. On
days the Fed bought a different sector the same UB/ZB pair earns about zero gross in both windows.

**Path around the close.** On Fed days the all-pairs gain is +0.141 bp at 08:59, +0.268 at the exit
and +0.118 at 15:00 the same day, and gone (−0.005) by 15:00 the next session in development;
the UB pair peaks at the close (+0.332 development, +0.350 validation) and is back near zero by the
next afternoon in both windows. On buybacks holding on from the close to 15:00 adds +0.016 bp
($t$ 0.43): no give-back.

**Concentration.** Holdout best day 19 December 2024, the session after the December 2024 FOMC
meeting (+5.48 bp); without it the mean is +0.090, without the worst day (23 April 2025, −2.79)
+0.151. Without the five best days the mean is −0.003 ($t$ −0.03). Leaving out 2024 drops the $t$ to
0.17, leaving out 2026 to 0.42.

**Costs.** The edge is smaller than one tick: at `tick-v1` H1 loses in every window (−0.104,
−0.150, −0.225 bp a pair; daily $t$ about −2). The rule exists only at the desk's cost, and the exit
falls when operation results are published, when fills may cost more than the desk's average.

**Hedge, timing and inputs.** Grok's red team found the hedge future's own basket often overlaps the
purchase range; replacing such hedges raises the mean (R8), so the edge is not made by a dirty hedge.
The pair's beta to the 10-year yield is 0.07. Dropping the 18 pairs whose contract switched front
around entry leaves development at +0.164 ($t$ 3.21) and validation at +0.108. Validation without
the day-by-day schedules of 12 March to 30 April 2020 is +0.080 ($t$ 1.17). The operation file holds
results, not schedule vintages, so a schedule released after 15:00 on the day before could not be
checked. All four studies share one sector map, one duration table and one operation file;
only the buyback holdout used new prices.

**Multiple testing.** Six pre-registered secondaries ran on development with Holm adjustment:
the purchased future alone (+0.738 bp a day, $t$ 4.82), entry at 08:44 ($t$ 2.12), the post-close
give-back ($t$ 2.06), size by par accepted (a diagnostic, since par is published after the close),
agency MBS days long ZN against ZF ($t$ −1.14) and purchases only ($t$ 4.03). The deflated Sharpe of
H1 in development is 0.58 to 0.82.

<p class="tbl-caption"><b>Table 4.</b> Pre-registered kill criteria for OPS-1.</p>

| # | Kill criterion | Outcome |
|---|---|---|
| 1 | Development net per pair ≤ 0 or daily NW t below 1.5 | does not fire: +0.185, t 3.65 |
| 2 | Validation net per pair ≤ 0 | does not fire: +0.115 |
| 3 | H1 not above matched non-operation days in development (caps at watch) | does not fire: +0.207, t 2.34 |
| 4 | Holdout (H1): net ≤ 0 reject; t ≥ 1.0 validated; else watch | **+0.139, t 1.23: validated** |
| 4 | Holdout (R1): same rule | **−0.058, t −0.48: rejected** |

## 7 Conclusion

The purchased-sector richening on Fed coupon-purchase days carries over to a DV01-neutral futures
pair: about a quarter of a basis point gross per pair in 2010–2018, eight per cent of the
security-level flow effect, present on operation days and not on nearby days. On the Treasury's
buybacks the registered rule passes its holdout bar (t 1.23 against 1.0) and is *validated* in that
sense only. The evidence rests on a handful of days in 2024 and 2026; 2025 lost; the rule loses at
one tick. This was the eighth one-time holdout run in the project, and a $t$ of 1.23 is within what
the best of eight noise holdouts would show, so the use is **forward watch**, as for
[FOMC-1](fomc-1.md). At about 55 buybacks a year and USD 390 a buyback day, one unit earns about
USD 21k a year at a Sharpe near 0.8 on the holdout window: small, and thin.

The long-end rule R1 leaves the book. Following the Antigravity audit and ledger v1.1 (7 December
2026), OPS-1 H1 is also not admitted to the book—it fails the family-overlap rule once R1's failed
UB pairs are excluded and fails validation single-year concentration after leaving out the
daily-announced March–April 2020 pairs—so it remains a thin validated rule tracked separately on
forward watch. R1 stays a forward watch for the next Fed purchase programme
that covers 20–30 years, since the buyback failure does not test the Fed buyer. The front-end (ZT)
and 10–20 year (ZB) buyback pairs, and dropping coupon auction days, look better on the holdout but
were chosen by reading it; each needs its own pre-registration and a new holdout.

**Next.** A forward ledger of every buyback from 8 December 2026, H1 at `desk-v1`, read after 55
buybacks (about a year). The use stays forward watch until then.

## How we got here

1. **Pre-registration (5 December 2026).** Definitions, windows, the buyback holdout, power and kill
   criteria written before any operation-conditioned statistic; Amendment 1 fixed a sign typo in the
   leg return and labelled size-by-par a diagnostic, Amendment 2 fixed readings (daily series with
   flat days) before the level-2 studies.
2. **Round 1 (Claude, Codex) and level 2 (Grok, Antigravity).** The same 984 pairs and every decision
   number equal; kill criteria 1–3 pass; verdict *watch*, because the tick stress was negative,
   validation leaned on 2021 and UB/ZB carried most of the profit.
3. **Fable review and red team.** The review showed the concentration in one pair (Amendment 3:
   by-future, control and path reports, and a round 2); Grok's red team attacked the shared
   assumptions (hedge overlap, timing, concentration) and added R8 (Amendment 4).
4. **Round 2 (Claude, Codex) and blind replication (Antigravity).** Both chose R1; Antigravity
   rebuilt H1 and R1 from the pre-registration alone with identical numbers.
5. **Holdout (7 December 2026).** The plan, the power note (at most 30 UB days; 137 eligible days,
   not 139, because two rows fail the par filter) and the script were committed before the run; the
   script ran once and its result is reported as produced.

## Contributions and reproducibility

Claude wrote the pre-registration and amendments, the study extracts, the round-1 study, the reviews,
the round-2 study, the holdout plan and the single holdout run. Codex produced an independent
round-1 study and round-2 recomputation (same choice, same numbers) and the deflated Sharpe over
15 rules. Grok's level-2 study added the by-future split, the other-sector control and the path
around the close; its red team found the hedge overlap. Antigravity's level-2 study settled the
UB give-back by sleeve, and its blind replication reproduced H1 and R1. The vendor bars are not
published; the operation and buyback tables are public.

```bash
uv run --locked python scripts/fetch_ops.py
uv run --locked python scripts/study_extract_ops1.py
uv run --locked python research/signals/OPS-1/claude/study.py
uv run --locked python research/signals/OPS-1/claude_r2/round2.py
uv run --locked python scripts/study_extract_ops1_holdout.py
# the holdout script refuses a second run once its result file exists
uv run --locked python research/signals/OPS-1/holdout_ops1.py --run-holdout-once
```

## References

<div class="references" markdown>
Arnott, R., C. R. Harvey and H. Markowitz (2019). A backtesting protocol in the era of machine
learning. *Journal of Financial Data Science* 1(1), 64–74.

Bailey, D. H. and M. López de Prado (2014). The deflated Sharpe ratio. *Journal of Portfolio
Management* 40(5), 94–107.

D'Amico, S. and T. B. King (2013). Flow and stock effects of large-scale treasury purchases:
Evidence on the importance of local supply. *Journal of Financial Economics* 108(2), 425–448.

D'Amico, S., Gillet, Schulhofer-Wohl and Seida (2026). Federal Reserve Bank of New York Staff
Report 1183.
</div>

</div>
