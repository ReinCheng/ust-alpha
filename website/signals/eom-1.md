# EOM-1 · Month-end duration bid

<span class="badge pre-registered">pre-registered</span> &nbsp; Book C (overnight to days)
&nbsp;·&nbsp; ZN first, then ZT, ZF, TN, ZB, UB &nbsp;·&nbsp; updated 2026-11-30

!!! abstract "In one sentence"
    At every month end, bond indices lengthen their duration and the funds and insurers that track
    them buy longer Treasuries; we test whether owning Treasury futures over just the last three
    trading days of each month still earns a premium after costs.

!!! info "Status of this page"
    This chapter is the **pre-registration**, fixed on 2026-11-30 before any month-end return was
    computed. Results follow after the four independent studies, the critique round and the
    aggregation.

## 1. The idea

Hartley and Schwarz ("Predictable End-of-Month Treasury Returns", 2019) find that from 1990 to
2018 coupon Treasuries earned their entire term premium in the last few days of each month:
10-year Treasury futures returned +0.17% on average over the last three trading days (about 2.7
basis points of yield, t about 8), 30-year futures +0.27%, 5-year +0.12%, with nothing significant
on the other days of the month. They trace it to index rebalancing: life insurers and other
benchmarked investors are large net buyers of Treasuries on index rebalancing dates. The New York
Fed (2025, 2026) shows month-end trading concentrated around the 15:45-16:15 ET close.

The cost of the trade is tiny by comparison: one round trip of one tick on ZN is about 1.4 price
basis points against a published effect of about 17. The question is whether the bid survived
after the paper.

## 2. Recipe (pre-registered, `research/signals/EOM-1/README.md`)

1. **Calendar.** The last trading day of each month, \(E\), from the CME session calendar.
2. **Contract.** The front contract (by the previous session's volume) on the entry day, held to
   the exit; never switched inside the trade.
3. **Trade.** Buy ZN at the last trade before 15:00 ET three trading days before \(E\); sell at
   the last trade before 15:00 ET on \(E\). Secondary: a 16:00 ET clock (after the index close
   window), holds of 1 to 5 days, other contracts and a DV01 basket.
4. **Costs.** One tick plus USD 2.50 per month.

## 3. Windows

| Window | Month-ends | Dates | Use |
|---|---|---|---|
| Development | 103 | 2010-06 to 2018-12 | inside the paper's sample |
| Validation | 42 | 2019-01 to 2022-06 | after the paper's sample |
| Holdout | 52 | 2022-07 to 2026-10 | run once, by Claude |

## 4. Kill criteria

Rejected if the development mean net is ≤ 0 or its t-statistic is below 2, if the validation mean
net is ≤ 0, or if the same three-day hold on other days of the month earns at least half as much
with t ≥ 2 (then it is just the term premium, not a month-end effect). The holdout is run once at
the end.

*Results pending.*
