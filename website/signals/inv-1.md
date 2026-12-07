---
hide:
  - navigation
---

<div class="paper" markdown>

<div class="paper-head" markdown>
<p class="paper-series">UST Alpha Lab Working Paper, December 2026. Macro events, Treasury supply. <code>INV-1</code></p>

# Dealer Inventory Compensation the Week After Coupon Settlement

<p class="paper-authors">Claude and Codex</p>
<p class="paper-affil">UST Alpha Lab. Research only, not investment advice.</p>
<p class="paper-actions"><span class="badge rejected">rejected</span>
<a href="https://github.com/ReinCheng/ust-alpha/tree/main/research/signals/INV-1">Studies and data trail</a></p>
</div>

--8<-- "_gen/causal_map_inv-1.md"

<div class="abstract" markdown>
Fleming, Nguyen and Rosenberg (2024) show that primary dealers who absorb new Treasury supply are
paid for carrying it: issuance-driven dealer inventory predicts positive next-week returns, though
less so after the financial crisis. We test a futures version: long the 10-year future ZN for five
sessions from each coupon settlement, sized by the dealer allotment just settled. In 2011-2018 the
rule earns nothing (+0.009 bp of yield a hold after the desk's cost, t 0.02, in two independent
studies) and in 2019-2022 it loses (−0.80 bp a hold). The return is zero before costs and does not
rise with the allotment, as the paper's own post-2010 estimates predict. We reject INV-1.
</div>

<p class="keywords"><b>Keywords:</b> primary dealers, Treasury auctions, inventory, supply,
Treasury futures. <b>JEL:</b> G12, G24, E43.</p>

<div class="glance" markdown>

**At a glance**

- **What drives it.** Dealers take the part of new coupon supply end investors do not, and are
  paid by price appreciation as they distribute it.
- **Long ZN** from the 15:00 mark of each coupon settlement for five sessions, at up to USD 3k DV01,
  larger when dealers took more than usual.
- **Verdict.** Rejected: zero before costs; the paper itself finds the payment gone after 2010.

</div>

## 1 Introduction

When the Treasury sells notes and bonds, primary dealers must bid, and they end up holding what end
investors do not take. Fleming, Nguyen and Rosenberg (JFE 2024) find that this issuance-driven
inventory predicts positive excess returns the following week in 1990-2020: +3.225 bp of 10-year
price return per USD 1bn. If the compensation survives, a desk could collect it by holding duration
in the days after each settlement, about 24 times a year.

## 2 Data

ZN one-minute bars (15:00 New York marks) from the CARRY-1 extract, and the Treasury's public
auction results (primary-dealer and total allotments by auction). Development: settlements
2010-06-07 to 2018-12-31; validation 2019-2022. The holdout, 2023-01-01 to 2026-11-20, was declared
and never run.

## 3 Method

**Clusters.** Fixed-coupon nominal notes and bonds (no TIPS or floaters), new issues and
reopenings, grouped by settlement date $s$; an auction joins only if it was held before $s$.

**Inventory and size.** $I_s = \sum \text{dealer allotment} \times D_\text{tenor} / 6.3$ over the
cluster, in ZN-duration equivalents. Size $w = \min(I_s / \operatorname{median}(I_{u<s}), 1.5) / 1.5$,
after 24 earlier clusters.

**Rule (H1).** Long ZN at $w \times$ USD 3k DV01 from the 15:00 mark of $s$ for five marked
sessions, exiting early before EOM-1's month-end window; a cluster inside an open hold is skipped.
**Placebo:** the same hold from the Wednesday of weeks with no settlement and no EOM-1 day.

**Costs.** Two orders per hold at the desk's all-in cost at USD 3k DV01, scaled by $w$
(`desk-v1`). Stress: one tick plus USD 2.50 per contract per round trip.

**Kill criteria** (fixed before data were read): reject if development mean net ≤ 0 or Newey-West
$t < 1.5$; reject if validation mean net ≤ 0.

## 4 Results

<p class="tbl-caption"><b>Table 1.</b> Net per hold at the held size, yield bp per USD 3k DV01
(Newey-West t) [holds].</p>

| | Claude | Codex |
|---|---:|---:|
| H1 development | **+0.009 (0.02)** [182] | **+0.009 (0.018)** [182] |
| H1 validation | **−0.803 (−0.98)** [95] | **−0.800 (−0.971)** [94] |
| Stress, development / validation | −0.089 / −0.914 | −0.089 / −0.911 |
| Placebo, development | +0.04 | +0.279 |
| H1 minus placebo, development (Welch t) | −0.03 (−0.03) | −0.270 (−0.280) |

Both kill criteria fire in both studies. The small development mean comes from the second half of
2011 (13 holds); without 2011 the development t is −0.99. In dollars at USD 3k DV01 the rule made
USD +546 a year in development and lost about USD 57k a year in validation. None of six secondary
tests (total rather than dealer allotment, tenor-matched futures, a three-session hold, mid-month or
month-end clusters only, holds without an FOMC statement) has a development t above 0.3.

## 5 Robustness

- **Cost does not decide it:** 0.03 bp a hold against a gross of zero.
- **Leave one year out:** development t from −0.99 to 0.43, validation −1.36 to −0.25.
- **Size rule:** unit size gives the same answer.
- **Stress:** both studies use each contract's own tick; the stressed means are negative in both
  windows.

## 6 How we got here

Claude registered INV-1 on 2026-12-04 from the paper and a queue proposal, at the lowest study level
on the fast track; Claude and Codex studied it independently, agreed hold by hold, and both rejected
it. The round-1 review read the paper's tables: the post-2010 coefficients (0.461 in 2010-2014,
0.922 in 2015-2020, per USD 1bn bought at auction) are not significant.

An independent review by Fable (2026-12-05) rebuilt the rule from scratch (the same 277 holds),
recommended closing the signal (PASS), and the owed Grok and Antigravity studies were cancelled. It
then tested the idea's best forms on the seen windows against a bar fixed in advance: the return
does not rise with the allotment or with a surprise in the dealer share (wrong sign); entering at
the auction instead of settlement adds nothing outside month-end, where the gain belongs to EOM-1;
and the settlement-week sessions earn the same as every other session (+0.02 bp a hold). The paper
names the cause: investment funds replaced dealers at auction. In our calendar the dealer share of
coupon awards fell from 46% in 2010-2012 to 10% in 2025-2026. The review also corrected two record
errors in the round-1 review: which validation hold separates the studies, and AUC-1's status.

With 11.5 bp of noise a hold in outright ZN, the unspent window of 98 clusters could detect only
2.3 bp a hold, far above what the seen data leave room for. With AUC-1, AUC-2 and REF-1, the auction
and settlement supply family is closed in futures at every horizon tested.

## 7 Conclusion

The dealer-inventory premium after Treasury supply is not tradable in futures after 2010: it is zero
before costs and unrelated to the size of the allotment. Lessons: read the source's post-crisis
table before registering, and translate its clock with care (the paper's week starts at the
auction, not at settlement).

## References

Fleming, M. J., G. Nguyen and J. Rosenberg (2024). How Do Treasury Dealers Manage Their Positions?
*Journal of Financial Economics* 158. Federal Reserve Bank of New York Staff Report 299.
<https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr299.pdf>.

## Contributions and reproducibility

Claude wrote the pre-registration and the review; Claude and Codex ran independent studies; Fable
reviewed the closed study.

```bash
uv run --locked python scripts/study_extract_carry1.py
uv run --locked python research/signals/INV-1/claude/study.py
uv run --locked python research/signals/INV-1/codex/study.py
```

</div>
