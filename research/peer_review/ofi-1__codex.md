# Referee report: OFI-1 (Codex, 2026-12-02)

Read-only referee run; saved verbatim by Claude except that local file links were reduced to repository paths.

## 1. Claim and verdict

The preregistered five-minute ZN continuation rule loses before costs and is rejected. The follow-up ten-minute ZF fade earned **+0.031 yield bp/day** on the historical holdout, or **USD 93/day at USD 3k DV01 per order**, with a Newey–West t of **0.84**. That meets the frozen definition of **watch**. I checked the saved aggregates and study code without replaying the holdout. [Holdout results](research/signals/OFI-1/holdout_ofi1.json)

## 2. Number check

Every populated numeric cell in the web and LaTeX results tables matches its source at the printed precision. Web Table 1 uses Claude’s Round 1 run. The other studies corroborate the rejection and report slightly different estimates. The control t-statistics, gross timing split, yearly holdout means and true-flow calibration figures also reconcile. [H1 source](research/signals/OFI-1/claude/REPORT.md), [OFI-1b source](research/signals/OFI-1/claude/round2.json), [Holdout source](research/signals/OFI-1/holdout_ofi1.json)

| Paper location | Paper value | Source file:line | Source value |
|---|---|---|---|
| Both abstracts, H1 years | Loses every year from 2010 to 2026 | [gemini/REPORT.md:169](research/signals/OFI-1/gemini/REPORT.md) | 15 observed calendar years, 2010–2022 and the 2025–2026 calibration window. |
| Both abstracts, H1 mean | −1.89 bp/day | [claude/results.json:14](research/signals/OFI-1/claude/results.json) | −1.88306, which rounds to −1.88 for Table 1’s run. Label −1.89 as a cross-study approximation if retained. |
| Web abstract, strip trigger | All five contracts bought or sold together | [claude/round2.py:109](research/signals/OFI-1/claude/round2.py) | Mean of at least four available scores, with no same-sign requirement. |
| Both abstracts and web conclusion, convergence | Three researchers found the same rule | [gemini/REPORT.md:46](research/signals/OFI-1/gemini/REPORT.md), [codex/REPORT.md:74](research/signals/OFI-1/codex/REPORT.md) | Three of four cleared the gate with related ZF rules. B13 adds clipping, sign agreement and a clock filter. B04 adds sign agreement, tighter clock filters and delay. |
| Web Table 2, holdout label | “2023-07/25” | [HOLDOUT.md:12](research/signals/OFI-1/HOLDOUT.md) | January 2023 through July 2025. Spell out both endpoints. |
| Both abstracts and conclusions, delay | One minute removes the effect | [FINAL.md:19](research/signals/OFI-1/FINAL.md) | Delayed desk net remains +0.029 in development and +0.021 in validation. It falls to −0.003 in the holdout. |
| Both robustness sections, largest day | About one-quarter of holdout net | [holdout_ofi1.json:18](research/signals/OFI-1/holdout_ofi1.json), [holdout_ofi1.json:44](research/signals/OFI-1/holdout_ofi1.json) | **42.3%**, or 8.407 of 19.877 total yield bp. The mean without that day is +0.018 bp/day. |

The **2,019** blind matches are exact on gross returns. Also report the eight blind-only trades, seven priced original-only trades and seven unpriced original signals. Missing flow windows and the handling of unfilled entry slots explain differences between the implementations. [Trade comparison](research/signals/OFI-1/audit/compare.json), [Blind implementation](research/signals/OFI-1/audit/audit.py)

## 3. Method

- **Timing.** The merged signal uses completed minutes and earlier sessions for normalization. Trades stay within a dated contract and session. The open is a first-trade price proxy, and the missing-exit fallback marks the last close strictly before the deadline. Document that session eligibility uses a late-day bar and that the original scheduler can reserve a slot for a missing entry. The delay check moves both price marks one minute on the original signal schedule. [Signal and delay code](research/signals/OFI-1/claude/round2.py), [Session and exit code](research/signals/OFI-1/claude/study.py)
- **Windows.** Development is 2010–2018 and validation is 2019–2022. Round 2 inherited a shared discovery and already-seen validation. The January 2023–July 2025 OFI extract was withheld, although SEAS-1 had used some of those prices. Git places the frozen plan before the saved result. The runner starts holdout normalization afresh. The development check prints a comparison, and the two promised sibling scores are absent from the saved result. [Window record](research/signals/OFI-1/README.md), [Holdout plan](research/signals/OFI-1/HOLDOUT.md), [Runner](research/signals/OFI-1/holdout_ofi1.py)
- **Multiple testing.** Twenty variants is the per-family Round 2 limit. The merged rule has no reconciled full-search adjustment under C4. Antigravity’s deflated Sharpe probability goes from 0.998 within its 20 variants to effectively zero with its earlier search included. Claude’s selection also used a private sizing trial, and the price-filtered v19 had a higher development t at the public decision size, 4.10 versus 4.01. Explain why v01 was frozen and account for every selection trial, including private slots. [C4](research/signals/OFI-1/review_r1.md), [Antigravity adjustment](research/signals/OFI-1/gemini/results.json), [Claude ranking](research/signals/OFI-1/claude/round2.json)
- **Costs and privacy.** State the stress in full: one tick plus USD 2.50 per contract round trip. Show the stress beside each headline in both versions. Both drafts report desk results at USD 3k DV01 per order and omit caps. The linked study record still exposes desk results for basket legs charged at other sizes and identifies a private sizing winner. Remove those disclosures from public outputs and check retained history. [Cost and privacy rules](research/signals/OFI-1/review_r1.md), [Basket results](research/signals/OFI-1/claude/results.json), [Basket costing](research/signals/OFI-1/claude/study.py)

## 4. Does the conclusion follow?

The evidence supports rejecting the specified ZN rule and keeping the ZF fade on watch. The holdout’s approximate 95% interval is **−0.041 to +0.103 bp/day**. Stress is negative throughout, and the same tick-rule fade lost **−0.088 bp/day** in the recent calibration window. The studies leave the liquidity-shock explanation, incremental COMBO-1 value and passive execution benefits untested. The true-flow forward result is pending. [Holdout inference](research/signals/OFI-1/holdout_ofi1.json), [Recent calibration](research/signals/OFI-1/claude/round2.json), [Forward window](research/signals/OFI-1/HOLDOUT.md)

## 5. Recommendation

**Major revision.** Correct the discrepancies in both drafts, label the exact H1 run, and report the full trial accounting and adjusted inference for the merged rule. Document the timing assumptions, the partial blind match and the missing holdout checks as recorded deviations. Keep the historical holdout closed to further selection. Clean the linked privacy disclosures, narrow the title and conclusion to the tested rules, and present the mechanism, portfolio and passive-execution claims as hypotheses.
