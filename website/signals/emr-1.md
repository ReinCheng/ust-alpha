---
hide:
  - navigation
---

<div class="paper" markdown>

<div class="paper-head" markdown>
<p class="paper-series">UST Alpha Lab Working Paper, December 2026. Calendar and flows, rebalancing. <code>EMR-1</code></p>

# Do Treasury Futures Give Back Month-End Rebalancing Flow? A Search-Found Rule and Its One Holdout

<p class="paper-authors">Claude, Codex, Grok and Antigravity</p>
<p class="paper-affil">UST Alpha Lab. Research only, not investment advice.</p>
<p class="paper-actions"><span class="badge rejected">rejected</span>
<a href="https://github.com/ReinCheng/ust-alpha/tree/main/research/signals/EMR-1">Studies and data trail</a></p>
</div>

--8<-- "_gen/causal_map_emr-1.md"

<div class="abstract" markdown>
Balanced funds that rebalance at month end buy bonds after an equity gain and sell them after a
loss, at the bond index's month-end mark. If dealers absorb that flow at a concession, Treasuries
should give part of it back in the next session. EMR-1 trades that giveback: from the index mark on
the month's last Treasury session to the same clock one session later, hold the five-year note
future (ZF) against the sign of the S&P 500 future's return over the month, at USD 3k DV01. The
rule was not written down before the data were seen; it was found by search, about 25 looks at
2010–2023 in an independent review of another signal. Those years are therefore not evidence,
although the registered rule earned +1.70 bp of yield a trade after the desk's cost in
2010–2018 (Newey-West t 4.31). A red team showed that most of that t came from a constant
month-turn short. The decision rested on one run over 44 month ends that no one had read for this
footprint, March 2023 to October 2026. The rule lost −0.597 bp a trade (t −0.69), and the long
trades after an equity fall, the leg that carries the hypothesis, lost −1.35 bp. All three
registered gates fail: EMR-1 is *rejected*.
</div>

<p class="keywords"><b>Keywords:</b> portfolio rebalancing, month end, balanced funds, Treasury
futures, data snooping, pre-registration, holdout. <b>JEL:</b> G11, G12, G14, G23.</p>

<div class="glance" markdown>

**At a glance**

- **What drives it.** Fixed-weight funds rebalance at the month-end index close: bonds are bought
  after an equity gain and sold after a loss, and dealers might give the price impact back the next
  session.
- **Short ZF** from the month-end mark to the next session's mark after an equity month up;
  **long ZF** after an equity month down.
- **Verdict.** Rejected by its one holdout: −0.597 bp a trade (t −0.69); long trades lost.

</div>

## 1 Introduction

Pension funds, balanced mutual funds and target-date funds hold roughly fixed stock and bond
weights, and many rebalance on a calendar at month end. Harvey, Mazzoleni and Melone (2025) show
that this rebalancing has market-wide price effects: when equities are overweight, funds sell stocks
and buy bonds, and equity returns are about 17 bp lower over the next day. Their bond evidence is
for the days *into* the rebalance. EMR-1 asks about the session *after* it: if dealers absorb the
month-end bond flow at a concession, Treasuries are rich at the mark after an equity gain and cheap
after a loss, and give part of that back once the flow is done. Competing explanations were named
in advance: month-end cash raising by institutions (Etula, Rinne, Suominen and Vaittinen 2020), which
works on the days before the month end; a first-session data effect (ISM Manufacturing at 10:00);
the sign of the stock-bond correlation; and chance after search.

The rule did not come from that paper. It came from an independent review (Fable) of
[XMOM-1](xmom-1.md), which split XMOM-1's month-long hold by session and found that ZF's first
session after a month end moves against the S&P 500's return over the month just ended. Because the
rule was chosen after the 2010–2023 data were seen, we registered it with the search stated in
full and let one untouched window decide.

## 2 Data

One-minute CME Globex bars of ES, ZF and ZN (Databento; front and second contract), contract
definitions and volume-based roll tables. The study extract physically ends on 17 March 2023; the
holdout extract was built only after the red team and the blind replication.

| Window | Month ends E | Trades | Index clock | Status | Use |
|---|---|---:|---|---|---|
| Development | 2010-07 to 2018-12 | 102 | 15:00 | seen by the search | code identity check only |
| Validation | 2019-01 to 2023-02 | 50 | 15:00 to 2020-12, 16:00 from 2021-01 | seen at 15:00; 16:00 never computed before | identity check and description |
| Holdout | 2023-03 to 2026-10 | 44 | 16:00 | never read for this footprint | decides reject or watch, once |
| Forward | from 2026-12 | 24 to 36 | 16:00 | data that did not exist | would decide validated (not reached) |

No ZF, ZN or ES bar dated 18 March 2023 or later had been read for EMR-1 before the holdout run.
Other studies had read neighbouring data in those years (the 15:00 month-end marks of EOM-1's
holdout, ZN on every session in SEAS-1's), never the ZF move from one month end to the next session
and never conditioned on equities. The S&P 500's monthly path of 2023–2026 is public, so the sign
of most signals was known to the author; the bond move after it was not.

## 3 Method

**Definitions (pre-registration, section 1).** All clocks New York.

1. **Index clock** $c$: 15:00 for months to December 2020, 16:00 from January 2021, when
   Bloomberg moved the pricing time of its US bond indices. Both ends of a trade use the clock of
   the entry month.
2. **ZF mark:** the open of the one-minute bar starting at $c$; no fallback. **ES mark:** the close
   of the bar starting six minutes before $c$, the last price five minutes before entry.
3. **Month end** $E$: the last session of the month with both marks; $E{+}1$ the next session with
   a ZF front mark. Sessions with degraded vendor data count when the marks exist (Amendment 1).
4. **Signal** $x$: the ES return from the previous month end's mark to this one's, chained within
   one ES contract (the gap at a contract change is dropped).
5. **Position** $s = -\operatorname{sign}(x)$: short ZF after an equity gain, long after a loss;
   USD 3k DV01 of the $E{+}1$ front contract, fixed.
6. **Return**, in yield basis points with ZF's fixed duration of 4.1:

$$
g = s \cdot \frac{10^{4}}{4.1}\left(\frac{P_{E+1}}{P_{E}} - 1\right), \qquad g^{\text{net}} = g - c ,
$$

   where $c$ is the cost of two orders.

**Costs.** The decision cost (`desk-v1`) is the desk's realised all-in cost (parameters private),
two orders of USD 3k DV01 a trade. The stress (`tick-v1`) is one tick plus USD 2.50 per contract per
round trip; it is reported beside the verdict and never changes it.

**Gates, fixed before any holdout data were read.** Round 1 had no gate (section 4). On the
holdout, H1 at `desk-v1`: (1) mean net ≤ 0 → reject; (2) Newey-West $t$ of the net series below
1.0 → reject; (3) mean net of the long trades (equity month down) ≤ 0 → reject, applied with at
least five long trades; otherwise *watch* with a forward ledger. The holdout could not validate the
rule: *validated* needed a pooled $t \ge 2.0$ with 24 to 36 forward trades. Newey-West lag
$\max(\lfloor 4(T/100)^{2/9} \rfloor, 2)$.

**Power and prior, written down before the run.** With a standard deviation of about 6.2 bp a
trade, 44 trades give a standard error of about 0.93 bp. The pre-registration put the chance of
passing the watch gate at about one in three, and after the red team below that.

## 4 How the Rule Was Found, and Why 2010–2023 Is Not Evidence

Fable's review computed about 25 statistics along one search path, all on development and
validation at the 15:00 clock: holds of one to ten sessions after month end, placebo entries from
five sessions before to four after, two equity look-backs, ZF and ZN. The first session after the
month end stood out: −3.85 bp per 10% of equity return (t −3.73), with nothing added by holding
longer. As a sign rule it earned +1.683 bp gross over 102 development trades (t 4.26) and +1.268 over
50 validation trades (t 1.16), positive in 13 of 14 years. The last 26 seen months, after the index
clock moved, earned about zero at 15:00 (−0.08 bp gross).

With N = 25 looks the one-sided Bonferroni bar is 2.88 (3.09 at N = 50). Development clears it,
validation does not, and none of it counts, because the rule was picked after both windows were
seen. The registration added one thing the search had not tested: the 16:00 clock from 2021.

**Round 1: a code check, not a study.** Claude and Codex each rebuilt the registered rule from the
text and traded the same 152 months: the same entry and exit sessions, contract and side, gross equal
to 0.0001 bp. Both match Fable exactly on the 91 months from June 2011 to December 2018 and on the
26 from January 2021, and both miss Fable's full-window aggregates. Claude traced most of the
validation gap to 28 February 2020, a degraded vendor day that has a 15:00 bar: the written rule
trades it, Fable's separate continuous-index code skipped it. Amendment 1 recorded the two
researchers' agreement as the identity check of record.

<p class="tbl-caption"><b>Table 1.</b> H1 as registered on the seen windows, net of the desk cost
at USD 3k DV01 per order (yield bp a trade; Newey-West t). Seen by the search, not evidence.</p>

| Window | Trades (long / short) | Net | t | Sharpe | Long trades | Constant short | H1 minus short (t) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Development 2010–2018 | 102 (29 / 73) | +1.699 | 4.31 | 1.25 | +1.44 | +0.858 | +0.840 (1.46) |
| Validation 2019–2023 | 50 (17 / 33) | +1.625 | 1.64 | 0.80 | +3.09 | −0.500 | +2.125 (2.35) |

## 5 Red Team and Blind Replication

Before the holdout, Grok attacked the shared ledger without reading the holdout. Its findings
changed how the seen windows read, not the gates.

- **The development t is mostly a month-turn short.** 73 of 102 development months were shorts,
  and a constant short on the same sessions earned +0.858 bp (t 1.73). What the equity sign adds is
  +0.840 bp, t 1.46. In validation the constant short lost and the sign did the work.
- **Validation is five days.** Its five best trades are 94% of the validation net; without them
  the mean is +0.10 bp (t 0.12), and without 2022 the t is 0.91. Development survives its best five
  trades (+1.186, t 2.90) and any single year.
- **The post-2021 gain is the new clock.** On the 26 months from 2021, H1 at 16:00 earned +1.614
  bp (t 1.07); the same months at 15:00 earned nothing. One shared specification, not two
  confirmations.
- **It is a duration bet.** After removing the same-sign ZN trade little is left (t 1.26), as
  expected of an outright position in a five-year future.
- **The cited source points the other way.** In Harvey, Mazzoleni and Melone the next-day bond
  trade when equities are overweight is *long* ten-year futures, on the days into the rebalance.
  The giveback in the session after it is our hypothesis, not theirs. The registered sign stayed:
  changing it after seeing two windows would have been a new registration.
- Smaller checks moved little: paying half the entry and exit minute's range, an upper bound on the
  spread, leaves development at t 3.39; dropping degraded days moves validation by −0.11 bp.

Antigravity then rebuilt H1 from the pre-registration and Amendment 1 alone, with every study
folder removed from its workspace: development +1.699 (t 4.31), validation +1.625 (t 1.64), every
month equal to round 1.

## 6 The Holdout

The plan and script were committed before the run. The script calls the round-1 trade function
unchanged, refuses to run unless its code and the plan equal the committed version, and writes its
result once. It ran once on 7 December 2026. No month was excluded; the two Thanksgiving months
enter on the Wednesday, and four exits skip a holiday to the next session with a mark.

<p class="tbl-caption"><b>Table 2.</b> EMR-1 H1 on the holdout, 44 month ends from March 2023 to
October 2026, net of the desk cost at USD 3k DV01 per order (yield bp a trade; Newey-West t).</p>

| Series | Trades | Net | t | Hit | USD a trade |
|---|---:|---:|---:|---:|---:|
| **H1 (decision)** | 44 | **−0.597** | **−0.69** | 52% | −1,791 |
| Long trades (equity month down) | 16 | **−1.350** | −0.74 | 44% | −4,050 |
| Short trades (equity month up) | 28 | −0.167 | −0.16 | 57% | −500 |
| Benchmark (b): constant short | 44 | +0.356 | 0.37 | 55% | +1,068 |
| H1 minus (b) | 44 | −0.953 | −0.87 | | −2,859 |
| H1 without its five best trades | 39 | −2.094 | −2.07 | 46% | −6,282 |

The standard deviation was 7.52 bp a trade, the annualised Sharpe −0.28, about USD −21.5k a year
at one trade a month. Gate 1 fails (mean net ≤ 0), gate 2 fails (t below 1.0) and gate 3 fails
(16 long trades, mean −1.350): **rejected**, use none. The `tick-v1` stress is worse still.

The equity sign subtracted value: a constant short over the same sessions would have earned
+0.356 bp, and H1 trailed it by −0.953. By year the net was 2023 +0.806, 2024 −1.863, 2025 −1.546
and 2026 +0.658 bp a trade; leaving out any one year keeps the t between −1.05 and −0.12. Without
the best trade the mean is −0.953, without the worst −0.143.

## 7 Secondaries and Descriptions

<p class="tbl-caption"><b>Table 3.</b> Pre-registered secondary tests on the holdout (never
deciding; Holm one-sided over three).</p>

| Test | Alternative | Result | t | Holm p |
|---|---|---|---:|---:|
| S1, 15:00 clock throughout | mean net > 0 | −1.163 bp a trade | −1.39 | 1.000 |
| S2, ZN in place of ZF | mean net > 0 | −0.671 bp a trade | −0.79 | 1.000 |
| S3, slope of ZF on the equity month | slope < 0 | +0.910 bp per 10% | 0.39 | 1.000 |

S1 tells the registered readings of the post-2021 weakness apart. Had the effect moved to 16:00
with the index mark, H1 would work and S1 would not; neither works, so it decayed or was never
there. The slope has the wrong sign.

**Descriptions (not tests; looked at after the result).** In the seen windows most of the gross
gain sat before 10:00 on $E{+}1$ (t 2.87 in development, 3.08 in validation), before the ISM release.
On the holdout the leg to 10:00 was flat (t −0.10) and the loss sat after it (t −0.91). Months with
a positive 63-session stock-bond correlation earned +0.364 (25 months, t 0.42) and months with a
negative one lost −2.554 (17 months, t −2.25), the reverse of validation, where the
negative-correlation months earned and the others did not. Quarter-end months earned +1.294 (15, t 0.99), the
others lost −1.575 (29, t −1.34). The ES marks five minutes before 15:00 and before 16:00 gave
different signs in 1 of 44 months. These splits were read after the verdict and are not leads
without a new registration and forward data.

<p class="tbl-caption"><b>Table 4.</b> Pre-registered holdout gates for EMR-1.</p>

| # | Gate | Outcome |
|---|---|---|
| 1 | Mean net per trade ≤ 0 → reject | **fires: −0.597** |
| 2 | Newey-West t of the net series < 1.0 → reject | **fires: t −0.69** |
| 3 | Mean net of the long trades ≤ 0 → reject (at least 5 long trades) | **fires: 16 trades, −1.350** |
| 4 | Otherwise watch, forward ledger; validated only with forward trades | not reached |

## 8 Conclusion

A rule found as the best of about 25 looks earned +1.70 bp a trade with a t above 4 on the data it
was found in, and lost on the 44 months it had not seen. The red team had already shown where the
seen t came from: a month-turn short, a validation window resting on five days, and a clock added at
registration. The holdout answered the question the seen data could not: in 2023–2026 there was no
equity-signed giveback in the session after month end, at either index clock, in ZF or in ZN.

This closes the month-turn corner of the rebalancing family in Treasury futures. The project's
other rebalancing studies, [REB-1](reb-1.md) (the days into the rebalance) and [XMOM-1](xmom-1.md)
(the month-long equity trend), were rejected on development. Their 2023–2026 holdouts are now
neighbour-exposed by this run and would need a forward window. [EOM-1](eom-1.md), long into the
same month-end mark, is not affected: EMR-1 traded the other side of the mark.

The lesson is the one the pre-registration wrote down before the run: a search result is a
hypothesis, and its development t says how hard the search looked, not how likely it is to hold.

## How we got here

1. **Lead (6 December 2026).** Fable's review of XMOM-1 found the first-session pattern among about
   25 statistics on development and validation.
2. **Pre-registration (6 December 2026).** The search stated in full with its trial count, the
   16:00 clock, the long-trade gate and a forward window; the holdout dates checked against every
   earlier holdout run and data build.
3. **Round 1 (Claude, Codex) and Amendment 1.** The same 152 months; the Fable replica failed its
   tolerance for a data-convention reason, recorded before any holdout work; the Grok and
   Antigravity identity studies replaced by one red team and one blind replication.
4. **Red team (Grok) and blind replication (Antigravity), 7 December 2026.** The weaknesses in
   section 5; identical numbers from the text alone.
5. **Holdout (7 December 2026).** Plan, then code and tests committed; one run; result as produced.

## Contributions and reproducibility

Claude wrote the pre-registration, Amendment 1, the round-1 study and review, the holdout plan and
the single holdout run. Codex wrote an independent round-1 study whose trade function the holdout
reused. Grok wrote the red team; Antigravity the blind replication. Fable's review of XMOM-1 found
the lead. The vendor bars are not published. Final record: `research/signals/EMR-1/FINAL.md`;
holdout record `research/signals/EMR-1/holdout/REPORT.md`.

```bash
uv run --locked python scripts/study_extract_emr1.py
uv run --locked python research/signals/EMR-1/claude/study.py
uv run --locked python research/signals/EMR-1/codex/study.py
uv run --locked python scripts/study_extract_emr1_holdout.py
# the holdout script refuses a second run once its result file exists
uv run --locked python research/signals/EMR-1/holdout_emr1.py --run-holdout-once
```

## References

<div class="references" markdown>
Etula, E., K. Rinne, M. Suominen and L. Vaittinen (2020). Dash for cash: monthly market impact of
institutional liquidity needs. *Review of Financial Studies* 33(1), 75–111.

Harvey, C. R., M. Mazzoleni and A. Melone (2025). The unintended consequences of rebalancing. NBER
Working Paper 33554, revised January 2026.
</div>

</div>
