# Referee report: EOM-1 (grok, 2026-12-02)

Read-only referee run; saved verbatim by Claude except that local file links were reduced to repository paths.

I will read the EOM-1 web paper, the LaTeX paper if it exists, and the study record, then check every published number against those files.

The web page is loaded. Next I will compare the LaTeX paper and the study files number by number.

Primary totals match the holdout file. I am checking the robustness grid, placebo, costs, and the worked example against the study reports.

The verdict **watch** is the right call under the pre-registered cost. Tables 1 and 2, the contract grid, the kill table, the holdout path by year, and the June 2015 example match the study files at the printed precision. The abstract and the conclusion overstate agreement, decay, and the next-month reversal. **Minor revision.**

## 1. Claim and verdict

The paper tests a pre-registered long in CME 10-year futures (ZN): buy at 15:00 ET three trading days before the last trading day of the month and sell at 15:00 ET on that day. After one tick plus USD 2.50, development (2010–18, 103 months) is +17.35 price basis points a month (Newey–West t = 4.17) and validation (2019–22, 41 months) is +15.85 (t = 1.90). The single holdout (July 2022–October 2026, 52 months) is +5.94 (t = 0.88). The pre-registered rule is reject if holdout net is not positive, *validated* if t ≥ 1, otherwise *watch*. That rule produces *watch*. Round 2 of Codex, Grok, and Claude match the primary to the last digit (+17.352, t = 4.175).

## 2. Number check

These match Claude’s `results.json`, `holdout_eom1.json`, and `desk_cost_decision.json` when rounded as printed: Table 1 gross, net, yield basis points, t, and hit rate on all three windows; round-2 +17.352 and t = 4.175; Table 2 at USD 3k DV01 (including ZF holdout +1.606, t = 1.38, Sharpe 0.65, +57,821 USD a year); the 15:00 yield-basis-point grid; 31 of 70 Holm survivors; deflated Sharpe 0.965 printed as 0.97; 1.5-tick +16.7 (t = 4.0); 16:00 clock +17.0 (t = 4.1); FOMC/payrolls dropped +19.2 (t = 4.4); 2010–14 +21.7 (t = 3.7) and 2015–18 +12.3 (t = 2.3); basket +2.60 (t = 4.5); holdout years +15.3, −0.7, +10.5, +15.4, −8.5; June 2015 prices, +43.54, cost 1.44, net +42.09, +6.7 yield basis points; June 2016 about −26. The LaTeX desk-cost line (+1.15, t = 1.07; ZF +1.61, t = 1.38) is the same JSON rounded to two decimals.

Mismatches:

- Abstract, both papers | “four” implementations agree on +17.35 | `review_r1.md:12-17`, `FINAL.md:34-35` | Round 2 is three studies. Gemini’s only result is the round-1 literal rule: +16.01, t = 3.70, 99 months. Gemini did not re-run.
- Abstract, both papers | +17.35 “after a one-tick cost” | `claude/results.json:15-16`, `README.md:52-54` | That net is one tick plus USD 2.50. Mean cost is 1.436 price basis points, not one tick alone.
- Website robustness | +7.6 gross “in the 2022–2023 sell-off” | `holdout_eom1.json:33-55` and `holdout_eom1_months_ZN.csv` | July 2022–December 2023 gross mean is +6.21. The +7.57 that rounds to +7.6 is the full holdout through October 2026 (`holdout_eom1.json:16`).
- LaTeX robustness | “70 cells (six contracts, five holding lengths, two clocks)” | `README.md:81-84` | Six times five times two is 60. The 70 counts a seventh sleeve, the DV01 basket: 7 × 5 × 2.
- Website and LaTeX results | “nothing is given back” at the start of the next month | `codex/REPORT.md:118`, `grok/results.json:5861-5867` | Next-month three-day hold in development is −9.06 gross (Codex) and −9.73 gross, t = −1.80 (Grok). Only Claude is near zero (−0.56, `claude/results.json:292`).
- Conclusion, both papers | the effect “roughly halved” after publication | `claude/results.json:6-22`, `holdout_eom1.json:11` | Validation, the post-2019 window, is +15.85, about 91% of +17.35. The holdout point estimate +5.94 is about one third of development, not one half.

The published validation placebo (−6.1, t = −1.4) matches Claude (−6.14, t = −1.43). Codex and Grok are −6.31, t = −1.45, which prints as −6.3 (t = −1.5). The paper does not say it is following Claude.

## 3. Method

No look-ahead in the primary rule. The entry price is the last one-minute bar starting before 15:00 ET, the contract is chosen on the entry day, and the holdout was removed from the extract before the studies. The first-notice and holiday fixes were written after round 1, once everyone saw that the literal rule could not price 19 months. That is disclosed in the study record and not in the paper: round 1 was +16.01 (t = 3.70, 99 and 27 months), not the published +17.35. The economic fix is sound, and it moved the result up.

The Holm count of 31 is right and was done over 74 tests (70 cells plus four conditioners), not 70. The deflated Sharpe uses N = 74 and does not include the extra round-2 refinement searches. The primary itself was pre-registered, so its t is not a selected maximum. The paper never states the lag, which is floor(4(T/100)^(2/9)) (4, 3, and 3). Yield basis points divide by fixed durations (ZN = 6.3), not by each contract’s cheapest-to-deliver duration. The phrase “the contract’s duration” overstates that. Ultra 10-year cells have 35–36 months, not 103, and the grid does not say so. February 2020 is the missing validation month (42 declared, 41 priced).

The decision cost is the pre-registered one tick plus USD 2.50. The 1.5-tick stress still has development t = 4.03. Desk cost is a later re-price. The public file and both papers show it only at USD 3k DV01 per order. No other size and no size cap appear. That satisfies the privacy rule. Under that desk cost the holdout t is 1.07, which clears the written bar of 1. The paper keeps *watch* and does not say that the two costs disagree on the bar.

## 4. Does the conclusion follow?

The classification follows the pre-registered rule: holdout net is positive and t is below 1. “Real in 2010–2022, specific to month-end rather than to other days, and too weak to validate” follows from Table 1 and the placebo (+1.0, t = 0.3 in development; −10.6, t = −3.1 on the full holdout).

These claims do not follow. “Four implementations agree to the last digit” describes three round-2 studies, not the published design’s full set. “Roughly halved after publication” treats a noisy holdout point estimate as the effect and ignores validation, which did not decay. A holdout standard error near 6.7 price basis points leaves a 95% interval on the order of −7 to +19, so the holdout rejects neither zero nor the development mean. “Nothing is given back” is one implementation; the other two round-2 studies give back about 9–11 price basis points over the next three days (t about −1.5 to −1.8). The bid on the last two days is fair for the significant days (E−2 and E). The traded window is three days, and E−1 is +4.9 (t = 1.6) in development and −1.6 in validation. The quote replay does show a one-tick spread, and it also loses −9.7 price basis points over the 11 months from 30 November 2025 (`holdout_eom1.json:100-103`). The conclusion cites the spread and omits the loss. “Leading candidate for paper trading” is a policy sentence, not a result.

## 5. Recommendation

**Minor revision.** Keep *watch*. Do not upgrade it because the desk-cost t is 1.07. That cost was not the pre-registered decision cost.

Change the papers as follows.

1. Replace “four … agree to the last digit” with three round-2 studies, and print the round-1 literal result beside them: 99 months, +16.01, t = 3.70.
2. Say the cost in the abstract is one tick plus USD 2.50, at that month’s entry price.
3. Delete or recompute “+7.6 in the 2022–2023 sell-off.” State the July 2022–December 2023 mean separately from the full-holdout +7.57.
4. In the LaTeX paper, define 70 as seven sleeves times five holds times two clocks. Footnote that Ultra 10-year cells have about 36 months, and that February 2020 is excluded.
5. Replace “nothing is given back” with the range across studies, or explain why Claude’s −0.6 replaces Codex and Grok’s −9 to −10.
6. Replace “roughly halved” with the two post-2019 numbers and a holdout interval. State the Newey–West lag and that yield basis points use the fixed durations in the pre-registration.
7. State that the verdict is locked to the pre-registered cost, and that the USD 3k desk-cost holdout t of 1.07 is not used to upgrade it. Label the ZF row as a refinement that does not decide.
8. Next to the one-tick quote-replay sentence, report the 11-month replay P&L of −9.7 price basis points.
