# Treasury drift around FOMC meetings `FOMC-1`

Macro events › Central bank (FOMC) &nbsp;·&nbsp;
<span class="badge validated">validated</span> &nbsp; Book C (overnight to days) &nbsp;·&nbsp; ZN
&nbsp;·&nbsp; updated 2026-11-30

!!! abstract "In one sentence"
    Owning the 10-year Treasury future from two trading days before each scheduled Fed decision to
    the day after earned about +10 price basis points a meeting after costs in 2010-2018 (t = 1.03)
    and 2019-2022 (t = 1.00), and +21 on the one-time holdout 2023-2026 (t = 1.22): it passed the
    bar we set, by a small margin, with one meeting carrying much of it.

!!! info "How to read this page"
    Sections 1-5 are the **pre-registration** (fixed before any return on an FOMC day was computed;
    dated amendments in `README.md`). Sections 6-10 are the results of three independent studies
    (Codex, Grok, Claude), which agree to the last digit, and the single holdout run. The
    [notebook](../notebooks/09_fomc1_window.ipynb) recomputes every number.

## 1. The idea

Long-term US interest rates fell by about five percentage points between 1989 and 2023. Sebastian
Hillenbrand ("The Fed and the Secular Decline in Interest Rates", *Review of Financial Studies*
2025) showed that almost all of that fall happened in the three trading days around Federal Open
Market Committee announcements, the day before, the day of and the day after, while moves on other
days were temporary. A BIS working paper (Hofmann, Li and Wu, WP 1252) puts the share at about
97% for the 10-year yield and finds the same FOMC windows behind about 70% of the decline abroad.
The usual reading: the Fed's decisions and projections move the market's view of where rates will
settle, and that view has moved down far more often than up.

On average that is about -1.8 bp of 10-year yield per meeting, about +11 price basis points on the
10-year future, against a round-trip cost of about 1.4. The catch is noise: a three-day move has a
standard deviation of about 65 price bps, so even the full published effect shows a t-statistic of
only about 1.3 on our 69 development meetings. We wrote that down before looking.

A second idea (H2) was tested alongside: the Chair's press conference often moves markets more than
the statement, and the San Francisco Fed's event database shows the two moved together before the
2022 liftoff and in opposite directions after it.

## 2. Data in

| Input | Source | Known at |
|---|---|---|
| Scheduled FOMC dates, statement and press-conference times | San Francisco Fed US Monetary Policy Event-Study Database (times only) | weeks ahead |
| Trading calendar | Databento CME Globex 1-minute bars | in advance |
| Contract and its first notice day | Databento definitions and the roll table | in advance |
| 1-minute trade bars of the chosen contract, 11:00-17:00 ET | Databento CME Globex (study extract, holdout removed) | bar start + 1 minute |
| Tick size by contract and date | Databento definitions | static |

## 3. Step by step

!!! example "Recipe (pre-registered)"
    1. **Calendar.** A trading day is a CME session that trades to at least 13:00 ET. T = the
       statement day of a scheduled meeting (unscheduled actions cannot be known ahead and are
       left out).
    2. **Contract.** The most traded ZN contract on the entry day, unless its first notice day
       falls inside the trade; then the next contract. Never switched mid-trade.
    3. **Trade.** Buy at the last trade before 15:00 ET on T-2; sell at the last trade before
       15:00 ET on T+1. The position earns the close-to-close moves of T-1, T and T+1.
    4. **Costs.** One tick plus USD 2.50 per round trip, at the entry price.

### One meeting, worked by hand

21 March 2018, Jerome Powell's first meeting as Chair (a rate hike), contract ZNM8:

| Step | Value |
|---|---|
| entry: last trade before 15:00 on 19 March | 120.375000 |
| exit: last trade before 15:00 on 22 March | 120.515625 |
| return = 1e4 × (exit − entry) / entry | +11.68 price bps |
| cost: one tick + USD 2.50 | 1.51 price bps |
| **net** | **+10.18 price bps (+1.6 bp of yield)** |

That is the median development meeting. The mean is the same size, but single meetings range from
-140 to +237.

## 4. The decision

A calendar rule, no forecast: long ZN over the three days around every scheduled FOMC meeting.
Status **`validated`**: it passed the pre-registered bar on data nobody had seen. With a holdout t of
1.22 and the gains concentrated in the 2023-2024 turn to easing, it is a candidate for a small
paper-trading position and a conditioner for duration books into scheduled meetings, not a
stand-alone book.

## 5. Costs and execution

One round trip per meeting: 1.44 price bps on ZN in 2010-2022 and 1.64 at the lower prices of
2023-2026 (about 0.25 bp of yield). A replay of the 8 holdout meetings since December 2025 against
the displayed bid and offer at 15:00 found a one-tick spread and the same P&L as the trade prices:
the cost model is accurate. The trade also earns its result at 1.5 ticks.

## 6. Results

| Window | Meetings | Gross (t) | Cost | Net (t) | Net, bp of yield | Median | Hit |
|---|---|---|---|---|---|---|---|
| Development 2010-06 to 2018-12 | 69 | +11.33 (1.18) | 1.44 | **+9.89 (1.03)** | +1.57 | +10.18 | 61% |
| Validation 2019 to 2022 | 31 | +12.54 (1.13) | 1.42 | +11.12 (1.00) | +1.77 | +16.53 | 52% |
| **Holdout 2023-01 to 2026-10** | 31 | +22.83 (1.31) | 1.64 | **+21.20 (1.22)** | +3.36 | +5.50 | 58% |

**Where the drift sits.** Mostly on the day before the meeting and in the hours after the
statement; the day after adds little:

![ZN daily returns around FOMC statements](../figures/fomc-1/claude/profile_fomc1.png)

![Cumulative P&L, development and validation](../figures/fomc-1/claude/cum_net_fomc1.png)

The drift is not steady: it made its money in 2010-2011 (QE2, calendar guidance, Operation Twist)
and 2019-2020 (cuts), and lost in 2012-2014 and 2021-2022.

## 7. Robustness

=== "Placebo"

    The same three-day hold on days at least two trading days away from any FOMC statement:

    | Window | Other days, gross | FOMC window, gross |
    |---|---|---|
    | Development | +1.7 (t 0.9) | +11.3 |
    | Validation | −3.5 (t −1.1) | +12.5 |
    | Holdout | **−2.9 (t −0.8)** | +22.8 |

    It is an FOMC effect, not the term premium.

=== "One meeting"

    | Window | Largest meeting | Mean without it (t) | Leave-one-out t | 5% winsorised mean (t) |
    |---|---|---|---|---|
    | Development | 9 Aug 2011, +237 (entered hours before the S&P downgrade) | +6.55 (0.80) | 0.80 to 1.37 | +10.21 (1.26) |
    | Validation | 10 Jun 2020, +125 | +7.33 (0.71) | 0.64 to 1.42 | +12.64 (1.20) |
    | Holdout | 13 Dec 2023, +197 (the turn towards cuts) | +15.35 (0.98) | 0.95 to 1.53 | +20.31 (1.22) |

    The typical meeting earns the drift; one meeting can decide whether the t is above 1.

=== "Month end"

    Many meetings end in the last days of a month, when the [month-end bid](eom-1.md) is at work.
    Net price bps, meetings that share a day with the EOM-1 window versus the others:

    | Window | Overlapping | Not overlapping |
    |---|---|---|
    | Development | −2.8 (25) | +17.1 (44) |
    | Validation | +28.0 (12) | +0.5 (19) |
    | Holdout | +26.0 (13) | +17.7 (18) |

    Neither side explains it on its own.

=== "Costs, clocks, releases"

    | Check (development) | Net pbps (t) |
    |---|---|
    | costs at 1.5 ticks | +9.27 (0.97) |
    | 16:00 clock instead of 15:00 | +10.11 (1.03) |
    | meetings with payrolls or CPI inside the window dropped | +19.82 (1.55) |
    | 2010-2015 / 2016-2018 | +10.1 (0.7) / +9.4 (1.3) |

=== "Multiple testing"

    35 cells (six contracts and a DV01 basket × five windows) and four conditioners, Holm-adjusted:
    no cell survives (best: the Ultra 10-year over T and T+1, 2016-2018 only, Holm p 0.46,
    deflated Sharpe 0.77). The strongest conditioner: when the 2-year future had rallied over the
    20 days before entry, +24.4 price bps a trade; otherwise −8.7. The same signal predicts nothing
    on ordinary days, so it is not momentum.

## 8. Kill criteria

| # | Criterion | Outcome |
|---|---|---|
| 1 | Development net ≤ 0 or t < 1.0 | does not fire: +9.89, t 1.03 |
| 2 | Validation net ≤ 0 | does not fire: +11.12 |
| 3 | Other days earn ≥ half with t ≥ 2 | does not fire: +1.7, t 0.9 |
| 4 | Non-overlapping development meetings net ≤ 0 | does not fire: +17.1 |
| 5 | Holdout net ≤ 0 → reject; t ≥ 1 → validated; else watch | **+21.20, t 1.22 → validated** |

## The holdout, run once

![FOMC-1 on the holdout](../figures/fomc-1/holdout_fomc1.png)

By year (net price bps a meeting): 2023 +60.8, 2024 +34.5, 2025 +0.1, 2026 −15.2 (seven meetings).
The merged round-2 refinement, ZN only when the 2-year rallied into the meeting, reported beside it
and never deciding: +34.4 per trade on 13 of 31 meetings (t 1.13), +14.4 per scheduled meeting
(t 1.29).

## H2 · Statement versus press conference

At the start of the Chair's press conference, follow the statement's ZN move if, over the last
eight press conferences, press-conference moves had gone the same way as statement moves; fade it
if they had gone the other way; exit after 60 minutes. +4.4 price bps per trade in 2012-2018
(t 1.16, 26 trades), −2.4 in 2019-2022: **rejected**. The correlation was positive in most years
to 2021 and −0.6 after the March 2022 liftoff (as the San Francisco Fed found), but the rule kept
following until September 2022.

## Desk view: P&L at the desk's execution cost

The same trades re-priced at the desk's realized execution cost (all-in; its parameters are private), at the decision size of USD 3k DV01 per order. Gross is before any cost, net after the desk cost; bp of yield a traded meeting; USD per USD 3k DV01 of risk. Source: `research/signals/FOMC-1/desk_cost_decision.json` written by `desk_view_fomc1.py`. Results at other sizes stay private.

**Primary**

| window | trades | gross bp (t) | net bp (t) | net hit rate | net annual Sharpe | net USD a traded meeting | net USD a year |
|---|---|---|---|---|---|---|---|
| development | 69 | +1.798 (1.18) | +1.744 (1.14) | 61% | 0.45 | +5,231 | +41,850 |
| validation | 31 | +1.990 (1.13) | +1.936 (1.10) | 55% | 0.55 | +5,808 | +46,467 |
| holdout | 31 | +3.624 (1.31) | +3.570 (1.29) | 61% | 0.78 | +10,709 | +85,671 |

**Refinement (2-year trend filter)**

| window | trades | gross bp (t) | net bp (t) | net hit rate | net annual Sharpe | net USD a traded meeting | net USD a year |
|---|---|---|---|---|---|---|---|
| development | 35 | +4.106 (1.45) | +4.051 (1.43) | 66% | 0.68 | +12,154 | +49,319 |
| validation | 10 | +2.901 (1.30) | +2.847 (1.27) | 60% | 0.59 | +8,540 | +22,038 |
| holdout | 13 | +5.726 (1.19) | +5.672 (1.17) | 62% | 0.77 | +17,016 | +57,086 |

## 9. How we got here

1. **Pre-registration** and holdout declaration before any result; the power calculation and the
   month-end confound written down; study extract without the holdout.
2. **Round 1**: three independent studies at maximum reasoning effort (Gemini's quota was used up;
   it will run and check the study later). All three agree to the last digit.
3. **Review**: six shared conventions (placebo anchor, trend definition, reporting, multiple
   testing, concentration lines, month-end overlap).
4. **Round 2**: each researcher proposed one refinement; two of three chose the 2-year trend
   filter, two of three kept ZN; merged.
5. **Holdout**: plan and script committed first; the script reproduced development from the main
   data store before it read a holdout row; one run.

| Researcher | Best contribution |
|---|---|
| Codex | HAC intervals; synthetic boundary tests and 4.5 million bar perturbations; the liftoff split for H2; the merged refinement |
| Grok | the concentration finding (one 2011 meeting decides the development t); the validation month-end split; the payroll/CPI filter |
| Claude | pre-registration, extract, event-time calendar, the momentum placebo for the trend filter, review, holdout |

Every study and the summary:
[research/signals/FOMC-1](https://github.com/ReinCheng/ust-alpha/tree/main/research/signals/FOMC-1).

## 10. Reproduce

- **Notebook:** [09 · FOMC-1 walk-through](../notebooks/09_fomc1_window.ipynb).
- **Commands** (need the local Databento data, which is not published):

```bash
uv run --locked python scripts/fetch_calendars.py --fomc-times
uv run --locked python scripts/study_extract_fomc1.py
uv run --locked python research/signals/FOMC-1/claude/study.py
uv run --locked python research/signals/FOMC-1/holdout_fomc1.py
```
