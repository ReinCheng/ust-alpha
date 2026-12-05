# EOM-1 · Final aggregation (Claude, 2026-11-30)

**Decision: `watch`.** Owning Treasury futures over the last three trading days of each month
replicated the published month-end bid in 2010-2018 (ZN +17.4 price bps per month after costs,
t 4.2) and held its size after the paper's sample (2019-2022: +15.9, t 1.9). On the one-time
holdout (2022-07 to 2026-10) it stayed positive but weaker: +5.9 per month, t 0.9, below the
pre-registered bar of t ≥ 1.0 for `validated`. It is the first of our three signals whose
holdout is positive.

## How we got here

1. Evidence: Hartley and Schwarz, "Predictable End-of-Month Treasury Returns" (2019): over
   1990-2018 coupon Treasuries earn their whole term premium in the last days of the month;
   10-year futures +0.17% over the last 3 days; mechanism: index rebalancing (insurers and other
   benchmarked investors buy on rebalancing dates).
2. Pre-registration (`README.md`, committed eaf9b54) before any month-end return was computed;
   holdout 2022-07..2026-10 removed from the extract.
3. Round 1: four independent studies (Codex `max`, Grok `xhigh`, Gemini Neon `xhigh`, Claude).
4. Review (`review_r1.md`): all four found that the contract rule cannot price the
   first-notice months; amendments 1-6 fix the calendar, the contract rule and the statistics.
5. Round 2: Codex, Grok and Claude (Gemini's quota was exhausted; on the owner's instruction the
   study went ahead and Gemini will re-run and check everything later in one pass).
6. Holdout plan (`HOLDOUT.md`, 59f1f29) and script (60403ff) committed before the run; the
   script first reproduced the development result from the main data store; result b86a3b1.

## Primary result (ZN, long from 15:00 on E-3 to 15:00 on E)

| window | months | gross pbps (t) | cost | net pbps (t) | net yield bp | hit |
|---|---|---|---|---|---|---|
| development 2010-06..2018-12 | 103 | +18.79 (4.52) | 1.44 | **+17.35 (4.17)** | +2.75 | 66% |
| validation 2019-01..2022-06 | 41 | +17.24 (2.06) | 1.39 | +15.85 (1.90) | +2.52 | 56% |
| **holdout 2022-07..2026-10** | 52 | +7.57 (1.12) | 1.63 | **+5.94 (0.88)** | +0.94 | 56% |

Round 1 under the literal rule: Codex, Grok and Gemini identical (99/27 months, +16.01, t 3.70).
Round 2 under the amendments: Codex, Grok and Claude identical (103/41, +17.352, t 4.175).

- Placebo (the same 3-day hold ending on other days of the month): development +1.0 (t 0.3),
  validation -6.1, holdout **-10.6 (t -3.1)**. In the 2022-2023 sell-off ordinary days lost
  money; the month-end window still earned +7.6 gross.
- Daily profile: the bid sits on E-2 (+9.1 pbps, t 2.6) and E (+4.8, t 2.1) in development, the
  same in validation; no reversal in the first days of the next month.
- Development robustness: every contract positive at 3-5 day holds (31 of 70 cells survive
  Holm, all positive; deflated Sharpe 0.97); 1.5-tick costs t 4.0; 2015-2018 weaker but
  significant (+12.3, t 2.3); none of the four conditioners (index-extension size, quarter ends,
  volatility, the 15:00-16:00 close window) adds anything.
- Holdout by year (ZN): 2022 +15.3 (6 months), 2023 -0.7, 2024 +10.5, 2025 +15.4, 2026 -8.5
  (10 months). Quote replay since 2025-11-30: a 1.0-tick spread, as modelled.

## Merged refinement (reported, never deciding)

Claude proposed ZF over 5 days (development +3.77 bp, t 5.0), Grok ZF over 3 days (+3.03,
t 4.3), Codex ZB over 3 days (+2.24, t 4.0). Merged: ZF over the last 3 days. Holdout: +5.79
price bps (+1.41 bp of yield) per month, t 1.22.

## What we learned

- The month-end duration bid is the most robust effect we have tested: it replicates across
  contracts and windows, survives costs by an order of magnitude in development, and does not
  vanish after publication the way the auction pressure (AUC-1) did.
- It is smaller after 2022 in absolute terms; the holdout period had a strong bond bear market
  (other days -10.6 per 3 days), and the long-only trade carries that market risk.
- `watch` means: keep measuring it every month-end (the code is in place); it is the strongest
  candidate for a paper-trading book once more holdout-free months accumulate, and a natural
  conditioner for intraday books in the last days of the month.

## What each researcher contributed

- **Codex**: paired month-end-minus-other-days intervals; exact contract receipts; first to tie the
  missing validation months to rolls.
- **Grok**: the fullest audit (every excluded month, leave-one-out, MDP2 split, exit-front fill
  counted as a variant); its ZF 3-day proposal became the merged refinement.
- **Gemini** (round 1): a causal first-notice rule and window isolation; 90.5 million corrupted
  bars in the causal check; results reproduced byte for byte. Round 2 pending (quota).
- **Claude**: pre-registration, extract, the holiday and first-notice fixes, review, holdout.

## Desk view (PROCESS.md step 6, added 2026-11-30)

Re-priced at the desk's realized execution cost (parameters private). Results by order size and the P&L-maximising size were kept private until 2026-12-03, when the owner allowed them in public files; they are in `desk_view_eom1.json` and in Table 2b of the web page. Size barely matters for a trade this large per month: from USD 1k to 20.5k DV01 per order the ZN development Sharpe moves only from 1.35 to 1.32. The P&L-maximising size sits at the largest order the cost model was fitted on (ZN 20.5k, ZF 11k DV01 per order), where the expected P&L is about USD 705k a year for ZN on development and USD 267k on the holdout (ZF: USD 418k and 207k). The unconstrained optimum is far larger, so capacity is set by liquidity, not by cost.

Correction 2026-12-05 (results audit, finding M8): the commit hashes above were replaced with
the matching commits (same message and time) in the current history, after the 2026-12 history
rewrite: 9810f46 → eaf9b54, 5492f7f → 59f1f29, ad9ba3d → 60403ff, e2bccb3 → b86a3b1.
