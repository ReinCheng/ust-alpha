# Intraday curve and butterfly mean reversion `CRV-1`

Curve and relative value › Curve and butterfly &nbsp;·&nbsp;
<span class="badge rejected">rejected</span> &nbsp;·&nbsp; Book A/B (minutes to hours) &nbsp;·&nbsp;
updated 2026-12-01

!!! abstract "In one sentence"
    When the 2-year and 10-year futures move apart sharply within an hour, they do drift back a
    little (about +0.045 bp of yield a trade), but a curve trade pays the execution cost on both
    legs, about twice what it earns: −0.07 bp a day in 2010-2018 at USD 3k DV01 per leg (t −2.5).

!!! info "How to read this page"
    Sections 1-5 are the **pre-registration** (`README.md`). Sections 6-9 are the results of four
    independent studies (Claude, Codex, Gemini, Grok), which agree to the second decimal. The
    holdout was not used. The [notebook](../notebooks/12_crv1_curve_reversion.ipynb) recomputes the
    main numbers.

## 1. The idea

Large one-sided flows in one tenor (hedging, auctions, index and convexity flows) can push a curve
(2s10s, 5s30s, …) or a butterfly away from its recent level; relative-value traders then push it back
over minutes to hours, unless the move reflects news about the path of policy. Curve trades are
DV01-neutral, so they do not depend on the direction of rates and can fire several times a day. The
evidence is thin: we found no peer-reviewed study of intraday futures curve reversion.

## 2. Data in

| Input | Source | Known at |
|---|---|---|
| 1-minute trade bars, front and second contract, ZT ZF ZN ZB UB (TN from 2016), 2010-06 .. 2022-12 | Databento CME Globex (the SEAS-1 extract; nothing from 2023 on) | the bar's end |
| FOMC, 08:30 release and auction calendars | Federal Reserve, BLS, Treasury | in advance |
| The desk's execution cost | the desk's own fills (order-size model; parameters private) | — |

## 3. Step by step

!!! example "Recipe (pre-registered, H1)"
    1. Each minute from 08:35 to 14:55 (13:59-14:30 skipped on FOMC days), compute the 2s10s move over
       the last 60 minutes: the ZN return minus the ZT return, each in bp of yield (price bps /
       duration), at USD 3k DV01 per leg.
    2. Divide by the standard deviation of that move at the same clocks over the previous 20 trading
       days: z.
    3. If |z| ≥ 2, fade it: if the curve flattened (ZN outperformed), sell ZN and buy ZT, and the
       reverse; enter at the next minute's open, hold 60 minutes, one position at a time.
    4. Each leg pays the desk's all-in cost for two orders; stress: one tick + USD 2.50 per leg.

## 4. The decision

**Rejected.** A real but tiny reversion that two legs of execution cost overwhelm.

## 5. Costs

A 2s10s round trip pays the desk's cost on both legs, about 0.09 bp of yield at USD 3k DV01 per leg,
twice the average reversion. A butterfly pays it on three legs (the belly at double size).

## 6. Results

Net bp of yield per day at USD 3k DV01 per leg, desk cost (Newey-West t):

| Researcher | Development 2010-2018 | Validation 2019-2022 | Gross per trade, dev / val |
|---|---|---|---|
| Claude | −0.071 (−2.58) | −0.054 (−1.09) | +0.042 / +0.051 |
| Codex | −0.072 (−2.57) | −0.056 (−1.13) | +0.045 / +0.050 |
| Gemini | −0.068 (−2.46) | −0.055 (−1.11) | +0.045 / +0.051 |
| Grok | −0.075 (−2.66) | −0.053 (−1.09) | positive, similar |

About 1.5 trades a day; in USD, about −$215 a day in development and −$165 in validation.

![The cost wall, the family and the exploratory search (Gemini)](../figures/crv-1/gemini/crv1_summary.png)

Panel A: the gross P&L of the fade rises steadily for twelve years while the net P&L after both legs'
cost falls. Panel B: every one of the 252 family cells, gross t against net t; the most significant
gross cells (short holds, flies) are the worst after cost. Panel C: Gemini's exploratory portfolios
worked in 2010-2015 and broke in the 2021-2022 hiking cycle.

## 7. Robustness and the family

- **The reversion is real.** A placebo that borrows the signal of a random earlier day earns nothing
  gross; fading beats following in every structure.
- **Butterflies revert most**: 5s10s30s over 15 minutes has a gross development t of +20, about 60% of
  which survives a one-minute entry delay (the rest is bid-ask bounce). Three legs of cost turn it into
  t −42.7.
- **Searches**: 252 registered cells per researcher, Codex's 4,847 exploratory trials (best: a TN-UB
  fade on release mornings, Sharpe 1.49 in development, −0.96 in validation), Grok's 64 declared
  variants. Holm p 1.0, deflated Sharpe 0.
- **Worst on news days**: FOMC and 08:30 release days, when the curve moves for good.

## 8. Kill criteria

| # | Criterion | Outcome |
|---|---|---|
| 1 | Development daily net ≤ 0 or t < 2.0 | **fires**: −0.07, t −2.5 (all four studies) |
| 2 | Validation daily net ≤ 0 | **fires**: −0.05 |
| 3 | Holdout | not run; stays clean |

## 9. How we got here and what it leaves

Pre-registration, four independent studies, no second round (nothing passes development at the
desk's cost). What it leaves is an execution question: the reversion would be tradable only if the
whole curve or fly were executed as a single exchange spread order, or passively. Every study:
[research/signals/CRV-1](https://github.com/ReinCheng/ust-alpha/tree/main/research/signals/CRV-1).

## 10. Reproduce

```bash
uv run --locked python scripts/study_extract_seas1.py
uv run --locked python research/signals/CRV-1/claude/study.py
```
