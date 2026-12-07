---
hide:
  - navigation
---

<div class="paper" markdown>

<div class="paper-head" markdown>
<p class="paper-series">UST Alpha Lab Working Paper, December 2026. Order flow and microstructure, trade flow. <code>ONI-1</code></p>

# End-of-Day Order Imbalance and the Overnight Reversal in Ten-Year Treasury Futures

<p class="paper-authors">Claude, Codex, Grok and Antigravity</p>
<p class="paper-affil">UST Alpha Lab. Research only, not investment advice.</p>
<p class="paper-actions"><span class="badge rejected">rejected</span>
<a href="https://github.com/ReinCheng/ust-alpha/tree/main/research/signals/ONI-1">Studies and data trail</a></p>
</div>

--8<-- "_gen/causal_map_oni-1.md"

<div class="abstract" markdown>
When the US afternoon ends with one-sided order flow across the Treasury futures strip, dealers may
carry the imbalance overnight and unload it at a concession once liquidity returns. We fade that
imbalance in ZN from the 18:30 reopen to 03:00 New York. At the desk's cost the rule earned +0.164
bp of yield a trade in development (387 trades, daily Newey-West t 2.18) and +0.209 in validation
(173 trades, t 1.78); four independent implementations agreed to the third decimal. The one holdout
run, on 172 trades in 2023-2026, returned −0.033 bp a trade (t −0.22): the gross effect was gone
(+0.021) and the overnight return no longer moved with the imbalance (slope t 0.20). A measured
overnight spread put the cost of crossing both sides at 0.2232 bp, and every stress line was
negative. We reject ONI-1; its family has spent its 2023-2026 data.
</div>

<p class="keywords"><b>Keywords:</b> order imbalance, overnight returns, liquidity provision,
Treasury futures, holdout test. <b>JEL:</b> G12, G14.</p>

<div class="glance" markdown>

**At a glance**

- **What drives it.** Dealers absorb end-of-day selling (or buying) and lay it off overnight at a
  price concession, so the overnight move should reverse the afternoon's flow.
- **Long:** ZN from 18:30 to 03:00 after a strongly sell-side afternoon.
- **Short:** ZN over the same hours after a strongly buy-side afternoon.
- **Verdict.** Rejected: positive in development and validation, flat to negative in the holdout.

</div>

## 1 Introduction

Boyarchenko, Larsen and Whelan (RFS 2023) find that US equity index futures earn a positive
overnight drift around the European open, tied to order imbalances at the previous US close:
sell-offs reverse strongly, rallies much less. The mechanism is the Grossman and Miller (1988)
market maker who absorbs an imbalance and unloads it at a concession when liquidity returns. ONI-1
transfers the idea to Treasury futures, where the evening reopen and the European morning are the
natural moments for that unwinding.

## 2 Data

CME Globex one-minute bars and tick-rule signed volume of ZT, ZF, ZN, ZB and UB, all hours.
Development 2010-06-07 to 2018-12-31 (first signal in mid-2011, after 250 sessions of history),
validation 2019 to 2022, holdout 2023-01-01 to 2026-11-20, physically absent from the study
extract until the holdout run. Codex measured the overnight spread from ZN one-second quotes of
2025-12-01 to 2026-11-30.

## 3 Method

**Signal.** The DV01-weighted tick-rule imbalance of the five contracts over 13:00-15:59 New York,
buy minus sell over buy plus sell, scaled by its expanding standard deviation (at least 250 earlier
sessions) into a z score.

**Rule (H1).** If |z| ≥ 1.28, take −sign(z) × USD 3k DV01 in the ZN front contract from the first
bar at or after 18:30 to the close of the 02:59 bar, at most one trade a session.

**Costs.** The desk's cost per order at USD 3k DV01, two orders a trade; stress `tick-v1`.

**Kill criteria (fixed before data).** (1) development mean net ≤ 0 or daily Newey-West t below 1.5;
(2) validation mean net ≤ 0; (3) a non-positive development net at the stress caps the verdict at
watch; (4) one holdout run, where a mean net ≤ 0 rejects.

## 4 Development and validation

<p class="tbl-caption"><b>Table 1.</b> H1 by study, bp of yield a trade at the desk cost.</p>

| | Claude | Codex | Grok | Antigravity |
|---|---|---|---|---|
| development trades | 387 | 387 | 387 | 386 |
| gross / net | +0.219 / +0.164 | +0.219 / +0.164 | +0.219 / +0.164 | +0.216 / +0.162 |
| daily NW t | 2.18 | 2.17 | 2.17 | 2.14 |
| validation net (NW t), 173 trades | +0.209 (1.78) | same | +0.209 (1.78) | +0.209 (1.78) |
| stress, development | −0.009 | −0.009 | −0.009 | −0.011 |

Kills 1 and 2 passed and kill 3 capped the verdict at watch: at one tick per round trip the
development edge was gone. Antigravity's one-trade difference is a session missing from the
extract's session list. Round 1 also showed the weak points: the long side after selling carried
the effect (+0.276, t 2.87), and in validation the same rule on the afternoon price move earned
more (+0.765, t 2.43).

**The overnight cost.** From a year of one-second quotes, at 18:30 the ZN spread is one tick in
99.94% of seconds and displayed size covers a USD 3k order on both sides in 98.23% of them; crossing
at the half-spread costs 0.2232 bp a round trip, 4.1 times the desk figure. The desk confirmed that
its figure is an average all-in cost against the mid, so it stayed the decision cost and crossing
both sides became a stress line of the holdout.

## 5 The holdout

The plan and script were committed before the run. The script imports the round-1 study unchanged
and first reproduced development and validation field by field. It then counted signals from flow
alone, before any price was read: 172 signals (83 long, 89 short) in 1,006 sessions.

<p class="tbl-caption"><b>Table 2.</b> Holdout 2023-2026, one run, per trade at USD 3k DV01 per
order.</p>

| line | trades | mean bp | daily NW t | USD per session |
|---|---:|---:|---:|---:|
| **desk cost (decision)** | 172 | **−0.03306** | −0.22 | −16.96 |
| one side crossed | 172 | −0.11749 | −0.78 | −60.26 |
| both sides crossed (0.2232 bp) | 172 | −0.20192 | −1.35 | −103.57 |
| `tick-v1` (registered stress) | 172 | −0.238516 | −1.59 | −122.34 |
| gross | 172 | +0.02128 | 0.14 | +10.92 |

The slope of the overnight return on z was +0.01346 bp per unit (t 0.20, 971 sessions), against
−0.113 (t −3.38) in development and −0.169 (t −2.64) in validation. The long side after selling earned
(−0.108, 83 trades); the short side after buying made +0.037 (89). By year the net per trade was
2023 −0.059, 2024 +0.248, 2025 +0.015 and 2026 −0.298. Entering 30 or 60 minutes later did not help
(gross +0.004 and −0.071). A replay on real quotes from 2025-11-30 (58 trades) earned −0.606 a trade
(t −2.34) with marketable orders and −0.572 resting. Mean net at the desk cost ≤ 0: **rejected**.

**A crash before the result.** The first attempt (claim at 19:39:51 UTC) crashed in the quote
replay, a side line, when quote timestamps without a time zone met UTC trade clocks; nothing was
written or printed and no number was seen. After a one-line fix that changed no rule, window, cost
or gate, the run was executed once more from commit 50e52d7 (claim 19:40:59 UTC). That run is the
result of record, and both claims are kept in the trail.

## 6 Robustness

An independent review (Fable) re-ran three of the studies before the holdout, found no difference
in any field, and asked for three changes, all made: count signals before reading prices, measure
the overnight cost, and fix the use rule in advance. It also found that SEAS-2 had scored a
price-conditioned overnight ZN reversal on the same windows two days before ONI-1 was registered,
so validation was weak confirmation; that the long side's advantage was partly the unconditional
overnight drift; and that the fade was undone by the next US session, pointing to a night session
leaning against pressure that resumes rather than a concession that restores a fair price.

## 7 How we got here

Claude registered ONI-1 on 2026-12-04 on the fast track. Claude and Codex ran round 1, Grok and
Antigravity the L2 studies; the overnight cost study and the Fable review followed, and Claude ran
the one holdout on 2026-12-06. Nothing in 2023-2026 remains for this family (ONI-1, its price fade
and the SEAS-2 reopen lead): any further rule is judged on forward data from December 2026, with
real quotes and true aggressor flow.

## 8 Conclusion

Four implementations that agree to the third decimal check the code, not the effect: they all read
the same data. The holdout, run once with its stress lines, slope test and use rule fixed in
advance, gave an unambiguous answer: every line was flat or negative. The equity version of the
overnight drift also faded after 2021; effects tied to end-of-day inventory can vanish as market
structure changes.

## Contributions and reproducibility

Claude wrote the pre-registration, the reviews, the holdout plan and this paper; Claude, Codex, Grok
and Antigravity ran the studies; Codex measured the overnight cost; the Fable review checked them.
Final record: `research/signals/ONI-1/FINAL.md`; holdout record `research/signals/ONI-1/HOLDOUT.md`.

```bash
uv run --locked python research/signals/ONI-1/claude/study.py
uv run --locked python research/signals/ONI-1/holdout_oni1.py --dry-run-dev
```

The holdout script refuses a second run.

</div>
