# Intraday momentum into the 15:00 settlement `SEAS-1`

Calendar and flows › Intraday seasonality &nbsp;·&nbsp;
<span class="badge rejected">rejected</span> &nbsp;·&nbsp; Book A/B (intraday, 30 minutes) &nbsp;·&nbsp;
updated 2026-12-01

!!! abstract "In one sentence"
    The direction Treasury futures have moved since the previous afternoon tends to continue into
    the 15:00 settlement, a Sharpe-1 effect before costs in 2010-2022. The desk's execution cost
    leaves nothing on the 10-year. The best follow-up, the Ultra bond sized by signal strength,
    passed development and validation, then lost money in the 2023-2026 holdout (−0.037 bp a day,
    t −1.76).

!!! info "How to read this page"
    Sections 1-5 are the **pre-registration** (`README.md`). Sections 6-9 are the results of three
    independent studies (Codex, Grok, Claude), a second round in which each researcher declared at
    most 20 follow-up variants, and a **single holdout run** fixed in advance (`HOLDOUT.md`). The
    [notebook](../notebooks/11_seas1_close_momentum.ipynb) recomputes the numbers.

## 1. The idea

Baltussen, Da, Lammers and Martens ("Hedging demand and market intraday momentum", *Journal of
Financial Economics* 2021) found in 60+ futures markets, 1974-2020, that the return from the
previous close to 30 minutes before today's close predicts the last 30 minutes. For government bond
futures pooled the slope is 1.90 (t 6.0), and timing the last half hour by the sign of the earlier
move earned a Sharpe of 1.62 before costs. The proposed mechanism: hedgers who are short options
(gamma), leveraged-ETF rebalancers and portfolio insurers must trade with the day's move, much of it
into the close. Treasury futures settle at 15:00 New York, so the question is: does the move since
yesterday's 15:00 predict 14:30 → 15:00, after the desk's cost?

## 2. Data in

| Input | Source | Known at |
|---|---|---|
| 1-minute trade bars, front and second contract, ZT ZF ZN TN ZB UB, 2010-06 .. 2026-11 | Databento CME Globex (study extract without 2023 onward until the holdout) | the bar's end |
| Front contract each session, first notice days | volume-based roll table; contract month codes | the session |
| Scheduled FOMC statement days | Federal Reserve calendar | in advance |
| The desk's execution cost | the desk's fills (order-size model; parameters private) | — |

The price at a clock is the close of the last 1-minute bar starting before it. The previous close is
the previous trading day's 15:00 price **in today's contract**, so no roll is ever crossed.

## 3. Step by step

!!! example "Recipe (pre-registered, H1)"
    1. Each trading day that trades to 15:00, take the 10-year future (ZN): the session's front, or
       the second once the front's first notice day has arrived.
    2. Signal r = P(14:30) / P(previous 15:00) − 1.
    3. At 14:30 go long if r > 0, short if r < 0; close at 15:00.
    4. Profit in bp of yield = price return in bp / duration (6.3 for ZN); cost: the desk's
       all-in cost for two orders of USD 3k DV01. Stress: one tick + USD 2.50.

!!! example "The follow-up that used the holdout (SEAS-1b)"
    The same trade in the Ultra bond (UB, duration 18.5), sized sign(r) × min(|r| / s, 2), where s is
    the standard deviation of the previous 60 signals. Size 1 = USD 3k DV01; the desk cost grows with
    the order size.

## 4. The decision

**Rejected.** The effect is real before costs but too small and too unstable to trade: it
disappears into the desk's cost on the 10-year, and the best contract of 2010-2022 reversed in
2025-2026.

## 5. Costs

At USD 3k DV01 per order the desk's round trip on ZN takes about 0.05 bp of yield, most of a
0.06 bp gross edge. One tick plus fees costs about 0.23 bp on ZN, four times the edge: at the research cost
every variant loses heavily.

## 6. Results

Net bp of yield per trading day at USD 3k DV01 per unit, desk cost (Newey-West t in brackets):

| Rule | Development 2010-2018 | Validation 2019-2022 | **Holdout 2023-2026** | Holdout at one tick |
|---|---|---|---|---|
| H1: ZN, sign, 14:30 → 15:00 | +0.009 (0.42) | +0.015 (0.43) | +0.057 (1.81) | −0.146 |
| **SEAS-1b: UB, sized by signal, 14:30 → 15:00** | +0.065 (3.21) | +0.044 (1.05) | **−0.037 (−1.76)** | −0.112 |
| Codex's pick: UB, sign, scheduled FOMC days skipped | +0.049 (2.84) | +0.038 (1.06) | −0.053 (−2.98) | −0.150 |
| SEAS-1c (exploratory): TN, 14:55 → 15:00, filtered | +0.023 (3.42) | +0.045 (3.62) | +0.011 (1.38) | −0.029 |
| Placebo: UB, sign, 11:00 → 11:30 | −0.029 (−1.60) | −0.062 (−1.83) | −0.076 (−2.78) | −0.176 |

In US dollars at USD 3k DV01: SEAS-1b made about +USD 196 a day in development, +USD 132 in
validation and **−USD 111 in the holdout**.

![Cumulative desk-net P&L](../figures/seas-1/seas1_cumulative.png)

Read the picture from left to right: the Ultra bond rule (blue) made most of its money in 2010-2011
and 2022, kept rising into early 2025, then lost steadily through 2026; the 10-year rule (H1, orange),
rejected at the start, lost through 2012-2014 and rose in 2022-2024; the five-minute TN rule (green)
rose slowly from 2016 and flattened in 2025-2026. None of the three is a steady line.

## 7. Robustness and the family

- **Where the effect sits.** On ZN almost all of it came on FOMC statement days (statement at 14:00,
  press conference inside the traded half hour): +0.88 bp on 69 development days against −0.02 on
  the rest. On UB about three quarters of the development net came in the last five minutes
  (positions closed at 14:55 earned +0.016).
- **The family.** 126 registered cells (contract × predictor × window × sizing), five conditioners,
  52 declared follow-ups across three researchers, and Codex's 8,598 exploratory rules, every one
  counted. The best registered cell (UB, sized) had Holm p 0.05 within the family; across all trials
  its deflated Sharpe is near zero.
- **One minute of latency** (signal from 14:29) changes nothing: +0.067 / +0.045 / −0.036.
- **Holdout by year (SEAS-1b):** 2023 +0.046, 2024 +0.030, 2025 −0.101, 2026 −0.134 bp a day. The
  median day is negative and the 5% winsorised mean is −0.034 (t −2.8): the loss is broad, not one
  bad day.

## 8. Kill criteria

| # | Criterion | Outcome |
|---|---|---|
| 1 | H1 development net ≤ 0 or t < 2.0 | **fires**: +0.009, t 0.42 |
| 2 | H1 validation net ≤ 0 | does not fire: +0.015 |
| A2 | SEAS-1b may use the holdout if development t ≥ 2.5 and validation > 0 | passes: t 3.21, +0.044 |
| 3 | SEAS-1b holdout net ≤ 0 → reject | **fires**: −0.037 (t −1.76) |

## 9. How we got here and what it leaves

Pre-registration and holdout before any return; three independent round-1 studies (H1 rejected by
all three); a review fixing four conventions; a second round in which Claude and Grok independently
chose the same Ultra bond rule; a holdout plan and script committed before one run that first
reproduced the development numbers exactly. What it leaves: the closing half hour is not a stable
trade, but the last five minutes before the 15:00 settlement carried most of what there was. That
is a question about settlement-window order flow, taken up by the order-flow study (OFI-1). Every
study: [research/signals/SEAS-1](https://github.com/ReinCheng/ust-alpha/tree/main/research/signals/SEAS-1).

## 10. Reproduce

```bash
uv run --locked python scripts/study_extract_seas1.py
uv run --locked python research/signals/SEAS-1/claude/study.py
uv run --locked python research/signals/SEAS-1/claude/round2.py
uv run --locked python scripts/study_extract_seas1.py --holdout-run
uv run --locked python research/signals/SEAS-1/holdout_seas1.py --check-development
uv run --locked python research/signals/SEAS-1/holdout_seas1.py
uv run --locked python research/signals/SEAS-1/figures_seas1.py
```
