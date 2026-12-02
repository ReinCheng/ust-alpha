# Month-end duration bid `EOM-1`

Calendar and flows › Month end &nbsp;·&nbsp;
<span class="badge watch">watch</span> &nbsp; Book C (overnight to days) &nbsp;·&nbsp; ZN; ZF
refinement &nbsp;·&nbsp; updated 2026-11-30

!!! abstract "In one sentence"
    Owning the 10-year Treasury future over just the last three trading days of each month earned
    +17.4 price basis points a month after costs in 2010-2018 (t = 4.2) and the same size after the
    paper that found it (2019-2022, t = 1.9); on the one-time holdout (Jul 2022 - Oct 2026) it
    stayed positive, +5.9 a month, but with t = 0.9, below the bar we set for `validated`.

!!! info "How to read this page"
    Sections 1-5 are the **pre-registration** (fixed before any month-end return was computed;
    dated amendments in `README.md`). Sections 6-10 are the results of four independent studies
    (Codex, Grok, Gemini, Claude), which agree to the last digit, and the single holdout run. The
    [notebook](../notebooks/08_eom1_month_end.ipynb) recomputes every number.

## 1. The idea

Bond indices (the ones pension funds, insurers and bond funds measure themselves against) are
rebalanced at every month end: newly issued, longer bonds join, aged ones drop out, and the index's
duration jumps. Investors who must match the index buy longer Treasuries in the last days of the
month. That demand is predictable and temporary.

Hartley and Schwarz ("Predictable End-of-Month Treasury Returns", Rodney L. White Center, 2019)
show that from 1990 to 2018 coupon Treasuries earned their entire term premium in the last few
days of the month: 10-year Treasury futures +0.17% over the last three trading days (t about 8),
30-year +0.27%, 5-year +0.12%, with nothing significant on other days; life insurers are large
net buyers on index rebalancing dates. The New York Fed (2025, 2026) shows month-end trading
concentrated around the close.

Unlike our first two signals, the cost is small next to the effect: one round trip of one tick on
ZN is about 1.4 price basis points against a published effect of about 17.

## 2. Data in

| Input | Source | Known at |
|---|---|---|
| Trading calendar (CME sessions) | Databento CME Globex 1-minute bars | in advance |
| Contract and its first notice day | Databento definitions and the roll table | in advance |
| 1-minute trade bars of the chosen contract, 11:00-17:00 ET | Databento CME Globex (study extract, holdout removed) | bar start + 1 minute |
| Tick size by contract and date | Databento definitions | static |
| Coupon issuance (for one conditioner) | Treasury auction calendar | at the auction announcement |

## 3. Step by step

!!! example "Recipe (pre-registered, with amendments 1-3)"
    1. **Calendar.** A trading day is a CME session that trades to at least 13:00 ET (US holidays
       have a short electronic session with no bond market). E = the last trading day of the month.
    2. **Contract.** The most traded ZN contract on the entry day, unless its first notice day
       (the last business day of the month before it expires) falls inside the trade, which happens
       in February, May, August and November; then the next contract. Never switched mid-trade.
    3. **Trade.** Buy at the last trade before 15:00 ET three trading days before E; sell at the
       last trade before 15:00 ET on E.
    4. **Costs.** One tick plus USD 2.50 per month, at the entry price.

### One month, worked by hand

June 2015, contract ZNU5:

| Step | Value |
|---|---|
| entry: last trade before 15:00 on 25 June | 125.609375 |
| exit: last trade before 15:00 on 30 June | 126.156250 |
| return = 1e4 × (exit − entry) / entry | +43.54 price bps |
| cost: one tick + USD 2.50 | 1.44 price bps |
| **net** | **+42.09 price bps (+6.7 bp of yield)** |

About a third of months lose (June 2016, the week after the Brexit vote, lost 26); the edge is the
average.

## 4. The decision

A calendar rule, no forecast: long ZN for the last three trading days of every month. Status
**`watch`**: keep measuring it; the strongest candidate for paper trading once more holdout-free
months accumulate; a natural conditioner for intraday books in the last days of a month.

## 5. Costs and execution

One round trip per month: 1.4 price bps on ZN in 2010-2022 and 1.6 at the lower prices of
2022-2026 (about 0.25 bp of yield), under 10% of the development effect. A replay of the holdout
months since December 2025 against the displayed bid and offer at 15:00 found a quoted spread of
exactly one tick: the cost model is accurate.

## 6. Results

| Window | Months | Gross (t) | Cost | Net (t) | Net, bp of yield | Hit |
|---|---|---|---|---|---|---|
| Development 2010-06 to 2018-12 | 103 | +18.79 (4.52) | 1.44 | **+17.35 (4.17)** | +2.75 | 66% |
| Validation 2019-01 to 2022-06 | 41 | +17.24 (2.06) | 1.39 | +15.85 (1.90) | +2.52 | 56% |
| **Holdout 2022-07 to 2026-10** | 52 | +7.57 (1.12) | 1.63 | **+5.94 (0.88)** | +0.94 | 56% |

**Where the bid sits.** The gain lands on the second-to-last and the last trading day; the days
before and after are noise, and nothing is given back at the start of the next month:

![ZN daily returns around month end](../figures/eom-1/claude/profile_eom1.png)

![Cumulative P&L, development and validation](../figures/eom-1/claude/cum_net_eom1.png)

## 7. Robustness

=== "Placebo"

    The same three-day hold ending on any other day of the month (6th trading day to E−6):

    | Window | Other days, gross | Month end, gross |
    |---|---|---|
    | Development | +1.0 (t 0.3) | +18.8 |
    | Validation | −6.1 (t −1.4) | +17.2 |
    | Holdout | **−10.6 (t −3.1)** | +7.6 |

    It is a month-end effect, not the term premium: in the 2022-2023 sell-off ordinary days lost
    money and the month-end window still made it.

=== "Contracts and holds"

    Net bp of yield per month, development, 15:00 clock:

    | Contract | 1 day | 2 days | 3 days | 4 days | 5 days |
    |---|---|---|---|---|---|
    | ZT | 0.42 | 0.73 | 1.64 | 1.60 | 1.71 |
    | ZF | 0.87 | 1.60 | 3.03 | 3.12 | 3.77 |
    | ZN | 0.53 | 1.31 | 2.75 | 2.76 | 3.51 |
    | TN | 0.90 | 0.30 | 2.73 | 2.76 | 3.17 |
    | ZB | 0.53 | 0.97 | 2.24 | 1.94 | 2.66 |
    | UB | 0.87 | 1.29 | 2.38 | 2.03 | 2.67 |

    31 of the 70 cells (contracts × holds × two clocks) pass Holm, all positive; deflated Sharpe of
    the best 0.97.

=== "Stress and subsamples"

    | Check (development) | Net pbps (t) |
    |---|---|
    | costs at 1.5 ticks | +16.7 (4.0) |
    | 16:00 clock instead of 15:00 | +17.0 (4.1) |
    | months with an FOMC statement or payrolls in the window dropped | +19.2 (4.4) |
    | 2010-2014 | +21.7 (3.7) |
    | 2015-2018 | +12.3 (2.3) |
    | ZF/ZN/ZB/UB duration-weighted basket (bp of yield) | +2.60 (4.5) |

=== "Conditioners"

    None helps: month-end coupon issuance above its trailing median (+17.0 vs +17.4), quarter ends
    (+17.3 vs +17.4), high volatility (+12.1 vs +19.0, t −0.7), and the 15:00-16:00 close window on
    the last day (−0.6: the bid comes before the close window).

## 8. Kill criteria

| # | Criterion | Outcome |
|---|---|---|
| 1 | Development net ≤ 0 or t < 2 | does not fire: +17.35, t 4.17 |
| 2 | Validation net ≤ 0 | does not fire: +15.85 |
| 3 | Other days earn ≥ half with t ≥ 2 | does not fire: +1.0, t 0.3 |
| 4 | Holdout net ≤ 0 → reject; t ≥ 1 → validated; else watch | **+5.94, t 0.88 → watch** |

## The holdout, run once

![EOM-1 on the holdout](../figures/eom-1/holdout_eom1.png)

By year (ZN, net price bps a month): 2022 +15.3 (six months), 2023 −0.7, 2024 +10.5, 2025 +15.4,
2026 −8.5 (ten months). The merged round-2 refinement, ZF over the same three days, reported beside
it and never deciding: +5.79 price bps (+1.41 bp of yield) a month, t 1.22.

## Desk view: P&L at the desk's execution cost

The same trades re-priced at the desk's realized execution cost (all-in; its parameters are private), at the decision size of USD 3k DV01 per order. Gross is before any cost, net after the desk cost; bp of yield a month; USD per USD 3k DV01 of risk. Source: `research/signals/EOM-1/desk_cost_decision.json` written by `desk_view_eom1.py`. Results at other sizes stay private.

**Primary (ZN)**

| window | trades | gross bp (t) | net bp (t) | net hit rate | net annual Sharpe | net USD a month | net USD a year |
|---|---|---|---|---|---|---|---|
| development | 103 | +2.982 (4.52) | +2.928 (4.44) | 66% | 1.35 | +8,784 | +105,408 |
| validation | 41 | +2.737 (2.06) | +2.683 (2.02) | 56% | 1.05 | +8,048 | +96,574 |
| holdout | 52 | +1.202 (1.12) | +1.147 (1.07) | 58% | 0.49 | +3,442 | +41,306 |

**Refinement (ZF)**

| window | trades | gross bp (t) | net bp (t) | net hit rate | net annual Sharpe | net USD a month | net USD a year |
|---|---|---|---|---|---|---|---|
| development | 103 | +3.239 (4.58) | +3.199 (4.53) | 67% | 1.51 | +9,598 | +115,174 |
| validation | 41 | +3.164 (2.56) | +3.124 (2.53) | 66% | 1.23 | +9,372 | +112,467 |
| holdout | 52 | +1.646 (1.42) | +1.606 (1.38) | 58% | 0.65 | +4,818 | +57,821 |

## 9. How we got here

1. **Pre-registration** and holdout declaration before any result; study extract without the
   holdout.
2. **Round 1**: four independent studies at maximum reasoning effort. Codex, Grok and Gemini
   implemented the literal rule and agree to the last digit (+16.01, t 3.70 on 99 months).
3. **Review**: all four found the same gap (the contract rule cannot price the first-notice
   months); I also found holiday sessions in the calendar. Amendments fix both for everyone.
4. **Round 2**: Codex, Grok and Claude agree to the last digit under the amendments (+17.35,
   t 4.17 on 103 months). Gemini's quota ran out; it will re-run and check the study later.
5. **Holdout**: plan and script committed first; the script reproduced development from the main
   data store before it read a holdout row; one run.

| Researcher | Best contribution |
|---|---|
| Codex | paired month-end-minus-other-days intervals; exact contract receipts; first to tie the missing months to rolls |
| Grok | the fullest audit (every excluded month, leave-one-out, exchange-feed split); the ZF refinement |
| Gemini | a causal first-notice rule; window isolation; 90.5 million corrupted bars in its causal check |
| Claude | pre-registration, extract, the calendar and contract fixes, review, holdout |

Every study and the summary:
[research/signals/EOM-1](https://github.com/ReinCheng/ust-alpha/tree/main/research/signals/EOM-1).

## 10. Reproduce

- **Notebook:** [08 · EOM-1 walk-through](../notebooks/08_eom1_month_end.ipynb).
- **Commands** (need the local Databento data, which is not published):

```bash
uv run --locked python scripts/study_extract_eom1.py
uv run --locked python research/signals/EOM-1/claude/study.py
uv run --locked python research/signals/EOM-1/holdout_eom1.py
```
