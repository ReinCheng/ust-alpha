# COMBO-1 sized-book replay

Among the five declared limits, this **historical combination baseline** first reaches the
owner's USD 3,000 per session target on validation at **USD 52,000 gross DV01**. With on-time
OFI-1b and sleeve-order costs, it earns **USD 3,730.05 per session**, with an **annualized Sharpe
of 1.175** and a **maximum drawdown of USD 1,461,426**. Charging 1.5 times the cost of every
order lowers the mean to **USD 3,400.04
per session** and Sharpe to **1.071**, with a **USD 1,532,491 drawdown**. The USD 24,000
limit earns USD 2,943.48 per session before the stress. At USD 52,000, both OFI timings and both
order-cost conventions clear USD 3,000 per session under stress. The sleeve-order worst day is
a USD 363,318 loss on 2021-02-25. [Aggregate results](sized.json)

## Validation frontier

On-time OFI-1b with sleeve-order costs, averaged over 871 shared sessions. Drawdown is stated
as a positive USD loss.

| Limit (USD DV01) | Net USD/session | Annual Sharpe | Max drawdown USD | Stress net USD/session | Stress Sharpe | Stress max drawdown USD |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 3,000 | 447.45 | 1.059 | 202,067 | 415.92 | 0.984 | 208,468 |
| 6,000 | 855.50 | 1.012 | 412,086 | 772.75 | 0.914 | 428,864 |
| 12,000 | 1,591.57 | 0.945 | 831,161 | 1,383.07 | 0.821 | 873,494 |
| 24,000 | 2,943.48 | 1.018 | 1,339,753 | 2,683.87 | 0.928 | 1,394,175 |
| 52,000 | 3,730.05 | 1.175 | 1,461,426 | 3,400.04 | 1.071 | 1,532,491 |

Note 2026-12-05 (Claude, results audit m16): the Sharpe is not monotone in the limit (1.059, 1.012,
0.945, 1.018, 1.175); the summary "size adds dollars, not Sharpe" means that no limit lifts the
Sharpe clearly above 1, not that it falls or stays flat with size.

![Validation net USD per session and annualized Sharpe at the five declared gross DV01 limits, with desk and stressed costs](sized_frontier.png)

## Sizing and accounting

**Development target sizes** are USD 20,500.00 DV01 for FOMC-1 H1 in ZN, USD 20,500.00 for
EOM-1 in ZN and USD 10,735.25 for OFI-1b in ZF. The calculation applies
`DeskCost.max_pnl_size` to the mean gross per trade on the shared development grid, using the
same trade counts and gross P&L as the capacity calculation. The three targets sum to
USD 51,735.25 DV01. The USD 52,000 limit lets each sleeve reach its target. [Capacity calculation](../claude/book.py)

A calendar order takes the smaller of its target size and its equal share of the limit at the
peak scheduled concurrency during its hold. For each session covered by a published calendar
hold, the book reserves that hold's peak scheduled allocation through its inclusive entry and
exit dates. A session can therefore reserve room for both calendar sleeves while one leg is
live. This carries forward the USD 3,000 calendar priority across all limits. OFI-1b uses the
smaller of its target and the room after that reservation, and skips orders below USD 1,000 DV01.
The reservation uses the schedule visible at the decision, including scheduled holds with
missing prices. The USD 3,000 limit reproduced the round-one fill ledger and matched the marked
dollar results to the cent in all three windows for both timings and order-cost conventions.
[Round-one schedule and replay](REPLAY.md#schedule-and-exposure)

Every sleeve position change and every dated-contract order checks gross DV01. Both layers
peaked at USD 3,000, 6,000, 12,000, 24,000 and 51,735.25 at the respective limits. Sleeve
orders charge every fill. Netted orders charge the residual of simultaneous changes in the
same dated ZN contract. The stress multiplies each executed order's USD charge by 1.5 at its
original size. The delayed replay releases each original OFI signal one minute later and uses
the same ten-minute holding rule. At USD 52,000 on validation, delay costs USD 75.94 per
session at normal sleeve-order cost, and netting adds USD 8,876 in total charges to the
on-time book. [Round-one marking and delay conventions](REPLAY.md#marked-risk-and-historical-comparison)

Daily cash P&L uses the 15:00 New York cutoff and the close of the 14:59 bar. Missing marks carry
the last observed price, and after-cutoff increments appear at the next cutoff. Each sample
uses the original shared session grid. The next shared mark picks up cash flows between shared
dates within that window. Daily SD is the sample standard deviation, Sharpe annualizes with
√252, and drawdown starts from zero cumulative P&L. Cost share divides the window's total charged
cost by gross P&L on the same marks. The reused holdout repeats dates consumed by the component
studies. [Window and publication conventions](../../PROCESS.md#4-windows-and-holdout-identity)

## Orders above the fitted cost range

**No** sleeve orders exceeded the upper fitted size in any replay. **Yes** for netted orders at
USD 24,000 and USD 52,000. At each of those limits there were 18 flagged ZN orders across all
replayed dates per timing and cost level. Eight were in development, six in validation, two in
the reused holdout and two outside the scored windows. Netted orders at the other three limits
had **zero** breaches. Flagged orders use extrapolated `desk-v1` charges. The replay uses bar-based
price proxies, and the 1.5 multiplier represents thinner depth as a modeled cost increase.
[Cost conventions](../../PROCESS.md#3-costs-which-model-decides-and-its-version)

## Results by window

With on-time OFI and sleeve-order pricing, development clears USD 3,000 per session at the
USD 24,000 limit under both cost levels. The reused holdout clears it at USD 12,000 under normal
costs and at USD 24,000 under stress. [Aggregate results](sized.json)

In the tables, USD means per session use cents, and the other USD figures use whole dollars.
Daily SD, worst day, cost and largest order describe the normal cost case. Largest orders are
shown ZN first and ZF second in USD DV01. Above-fit counts and largest order sizes also apply
under stress. The JSON includes unrounded results and the full stressed cost, daily SD and
worst-date statistics. [Aggregate results](sized.json)

<details>
<summary>Development · 2,142 sessions · 2010-06-08 to 2018-12-31</summary>

| Limit USD k | OFI timing | Orders | Net USD/session | SD USD | Sharpe | Drawdown USD | Worst day USD | Cost USD (% gross) | Max order ZN / ZF | Above fit | Stress net USD/session | Stress Sharpe | Stress drawdown USD |
| ---: | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | ---: | ---: |
| 3 | On time | Sleeve | 644.70 | 7,087 | 1.444 | 104,868 | -54,464 | 141,476 (9.3%) | 3,000 / 3,000 | No (0) | 611.67 | 1.370 | 109,265 |
| 3 | On time | Netted | 644.88 | 7,087 | 1.445 | 104,868 | -54,464 | 141,082 (9.3%) | 3,000 / 3,000 | No (0) | 611.95 | 1.370 | 109,265 |
| 3 | +1 min | Sleeve | 596.57 | 7,070 | 1.339 | 108,729 | -54,464 | 140,881 (9.9%) | 3,000 / 3,000 | No (0) | 563.68 | 1.265 | 110,974 |
| 3 | +1 min | Netted | 596.75 | 7,070 | 1.340 | 108,729 | -54,464 | 140,487 (9.9%) | 3,000 / 3,000 | No (0) | 563.96 | 1.266 | 110,974 |
| 6 | On time | Sleeve | 1,248.06 | 14,176 | 1.398 | 214,028 | -108,928 | 371,491 (12.2%) | 6,000 / 6,000 | No (0) | 1,161.34 | 1.300 | 237,984 |
| 6 | On time | Netted | 1,248.43 | 14,176 | 1.398 | 214,028 | -108,928 | 370,703 (12.2%) | 6,000 / 6,000 | No (0) | 1,161.90 | 1.301 | 237,685 |
| 6 | +1 min | Sleeve | 1,151.99 | 14,143 | 1.293 | 220,407 | -108,928 | 369,898 (13.0%) | 6,000 / 6,000 | No (0) | 1,065.65 | 1.196 | 233,513 |
| 6 | +1 min | Netted | 1,152.36 | 14,143 | 1.293 | 220,407 | -108,928 | 369,110 (13.0%) | 6,000 / 6,000 | No (0) | 1,066.20 | 1.196 | 233,608 |
| 12 | On time | Sleeve | 2,331.33 | 28,213 | 1.312 | 456,115 | -217,857 | 935,645 (15.8%) | 12,000 / 10,735 | No (0) | 2,112.92 | 1.188 | 603,809 |
| 12 | On time | Netted | 2,332.06 | 28,212 | 1.312 | 456,115 | -217,857 | 934,069 (15.8%) | 12,000 / 10,735 | No (0) | 2,114.02 | 1.189 | 603,401 |
| 12 | +1 min | Sleeve | 2,159.97 | 28,164 | 1.217 | 452,600 | -217,857 | 931,657 (16.8%) | 12,000 / 10,735 | No (0) | 1,942.50 | 1.094 | 567,010 |
| 12 | +1 min | Netted | 2,160.71 | 28,164 | 1.218 | 452,854 | -217,857 | 930,080 (16.7%) | 12,000 / 10,735 | No (0) | 1,943.60 | 1.095 | 566,602 |
| 24 | On time | Sleeve | 3,881.57 | 48,426 | 1.272 | 824,238 | -372,172 | 1,174,308 (12.4%) | 20,500 / 10,735 | No (0) | 3,607.46 | 1.182 | 973,287 |
| 24 | On time | Netted | 3,882.72 | 48,426 | 1.273 | 824,238 | -372,172 | 1,171,857 (12.4%) | 24,000 / 10,735 | Yes (8) | 3,609.17 | 1.183 | 974,284 |
| 24 | +1 min | Sleeve | 3,694.63 | 48,485 | 1.210 | 829,996 | -372,172 | 1,170,172 (12.9%) | 20,500 / 10,735 | No (0) | 3,421.48 | 1.120 | 950,989 |
| 24 | +1 min | Netted | 3,695.77 | 48,485 | 1.210 | 829,996 | -372,172 | 1,167,722 (12.9%) | 24,000 / 10,735 | Yes (8) | 3,423.19 | 1.120 | 951,985 |
| 52 | On time | Sleeve | 4,283.04 | 54,770 | 1.241 | 944,768 | -372,172 | 1,556,010 (14.5%) | 20,500 / 10,735 | No (0) | 3,919.82 | 1.136 | 1,177,622 |
| 52 | On time | Netted | 4,283.06 | 54,779 | 1.241 | 950,685 | -372,172 | 1,555,960 (14.5%) | 41,000 / 10,735 | Yes (8) | 3,919.86 | 1.136 | 1,187,371 |
| 52 | +1 min | Sleeve | 4,003.43 | 54,974 | 1.156 | 970,890 | -372,172 | 1,551,223 (15.3%) | 20,500 / 10,735 | No (0) | 3,641.33 | 1.052 | 1,178,258 |
| 52 | +1 min | Netted | 4,003.45 | 54,983 | 1.156 | 976,807 | -372,172 | 1,551,173 (15.3%) | 41,000 / 10,735 | Yes (8) | 3,641.37 | 1.051 | 1,188,006 |

</details>

<details>
<summary>Validation · 871 sessions · 2019-01-02 to 2022-06-30</summary>

| Limit USD k | OFI timing | Orders | Net USD/session | SD USD | Sharpe | Drawdown USD | Worst day USD | Cost USD (% gross) | Max order ZN / ZF | Above fit | Stress net USD/session | Stress Sharpe | Stress drawdown USD |
| ---: | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | ---: | ---: |
| 3 | On time | Sleeve | 447.45 | 6,707 | 1.059 | 202,067 | -53,169 | 54,925 (12.4%) | 3,000 / 3,000 | No (0) | 415.92 | 0.984 | 208,468 |
| 3 | On time | Netted | 447.39 | 6,707 | 1.059 | 202,067 | -53,169 | 54,973 (12.4%) | 3,000 / 3,000 | No (0) | 415.83 | 0.984 | 208,468 |
| 3 | +1 min | Sleeve | 423.09 | 6,702 | 1.002 | 199,200 | -53,169 | 54,806 (12.9%) | 3,000 / 3,000 | No (0) | 391.63 | 0.927 | 205,541 |
| 3 | +1 min | Netted | 423.04 | 6,702 | 1.002 | 199,200 | -53,169 | 54,854 (13.0%) | 3,000 / 3,000 | No (0) | 391.55 | 0.927 | 205,541 |
| 6 | On time | Sleeve | 855.50 | 13,416 | 1.012 | 412,086 | -106,337 | 144,160 (16.2%) | 6,000 / 6,000 | No (0) | 772.75 | 0.914 | 428,864 |
| 6 | On time | Netted | 855.28 | 13,416 | 1.012 | 412,086 | -106,337 | 144,350 (16.2%) | 6,000 / 6,000 | No (0) | 772.42 | 0.914 | 428,864 |
| 6 | +1 min | Sleeve | 806.89 | 13,408 | 0.955 | 406,271 | -106,337 | 143,841 (17.0%) | 6,000 / 6,000 | No (0) | 724.32 | 0.857 | 423,573 |
| 6 | +1 min | Netted | 806.67 | 13,407 | 0.955 | 406,271 | -106,337 | 144,031 (17.0%) | 6,000 / 6,000 | No (0) | 723.99 | 0.857 | 423,573 |
| 12 | On time | Sleeve | 1,591.57 | 26,725 | 0.945 | 831,161 | -212,674 | 363,194 (20.8%) | 12,000 / 10,735 | No (0) | 1,383.07 | 0.821 | 873,494 |
| 12 | On time | Netted | 1,590.69 | 26,724 | 0.945 | 831,161 | -212,674 | 363,955 (20.8%) | 12,000 / 10,735 | No (0) | 1,381.76 | 0.820 | 873,494 |
| 12 | +1 min | Sleeve | 1,504.85 | 26,718 | 0.894 | 821,224 | -212,674 | 362,397 (21.7%) | 12,000 / 10,735 | No (0) | 1,296.81 | 0.770 | 874,974 |
| 12 | +1 min | Netted | 1,503.97 | 26,717 | 0.894 | 821,224 | -212,674 | 363,157 (21.7%) | 12,000 / 10,735 | No (0) | 1,295.50 | 0.769 | 874,974 |
| 24 | On time | Sleeve | 2,943.48 | 45,879 | 1.018 | 1,339,753 | -363,318 | 452,237 (15.0%) | 20,500 / 10,735 | No (0) | 2,683.87 | 0.928 | 1,394,175 |
| 24 | On time | Netted | 2,939.98 | 45,874 | 1.017 | 1,339,753 | -363,318 | 455,278 (15.1%) | 24,000 / 10,735 | Yes (6) | 2,678.63 | 0.927 | 1,394,175 |
| 24 | +1 min | Sleeve | 2,863.43 | 45,919 | 0.990 | 1,328,717 | -363,318 | 451,439 (15.3%) | 20,500 / 10,735 | No (0) | 2,604.28 | 0.900 | 1,385,625 |
| 24 | +1 min | Netted | 2,859.94 | 45,914 | 0.989 | 1,328,717 | -363,318 | 454,481 (15.4%) | 24,000 / 10,735 | Yes (6) | 2,599.05 | 0.898 | 1,385,625 |
| 52 | On time | Sleeve | 3,730.05 | 50,415 | 1.175 | 1,461,426 | -363,318 | 574,869 (15.0%) | 20,500 / 10,735 | No (0) | 3,400.04 | 1.071 | 1,532,491 |
| 52 | On time | Netted | 3,719.86 | 50,393 | 1.172 | 1,461,426 | -363,318 | 583,745 (15.3%) | 41,000 / 10,735 | Yes (6) | 3,384.76 | 1.067 | 1,532,491 |
| 52 | +1 min | Sleeve | 3,654.11 | 50,491 | 1.149 | 1,451,621 | -363,318 | 574,072 (15.3%) | 20,500 / 10,735 | No (0) | 3,324.56 | 1.046 | 1,525,080 |
| 52 | +1 min | Netted | 3,643.92 | 50,469 | 1.146 | 1,451,621 | -363,318 | 582,947 (15.5%) | 41,000 / 10,735 | Yes (6) | 3,309.27 | 1.041 | 1,525,080 |

</details>

<details>
<summary>Reused holdout · 643 sessions · 2023-01-03 to 2025-07-31</summary>

| Limit USD k | OFI timing | Orders | Net USD/session | SD USD | Sharpe | Drawdown USD | Worst day USD | Cost USD (% gross) | Max order ZN / ZF | Above fit | Stress net USD/session | Stress Sharpe | Stress drawdown USD |
| ---: | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | ---: | ---: |
| 3 | On time | Sleeve | 805.77 | 8,970 | 1.426 | 112,712 | -48,147 | 38,695 (6.9%) | 3,000 / 3,000 | No (0) | 775.68 | 1.372 | 115,108 |
| 3 | On time | Netted | 805.75 | 8,970 | 1.426 | 112,712 | -48,147 | 38,711 (7.0%) | 3,000 / 3,000 | No (0) | 775.65 | 1.372 | 115,108 |
| 3 | +1 min | Sleeve | 720.07 | 8,896 | 1.285 | 126,113 | -48,147 | 38,576 (7.7%) | 3,000 / 3,000 | No (0) | 690.08 | 1.231 | 128,509 |
| 3 | +1 min | Netted | 720.05 | 8,896 | 1.285 | 126,113 | -48,147 | 38,592 (7.7%) | 3,000 / 3,000 | No (0) | 690.04 | 1.231 | 128,509 |
| 6 | On time | Sleeve | 1,574.24 | 17,944 | 1.393 | 228,318 | -96,293 | 101,374 (9.1%) | 6,000 / 6,000 | No (0) | 1,495.41 | 1.322 | 234,557 |
| 6 | On time | Netted | 1,574.14 | 17,944 | 1.393 | 228,318 | -96,293 | 101,438 (9.1%) | 6,000 / 6,000 | No (0) | 1,495.26 | 1.322 | 234,557 |
| 6 | +1 min | Sleeve | 1,402.97 | 17,797 | 1.251 | 255,121 | -96,293 | 101,056 (10.1%) | 6,000 / 6,000 | No (0) | 1,324.39 | 1.181 | 261,360 |
| 6 | +1 min | Netted | 1,402.88 | 17,797 | 1.251 | 255,121 | -96,293 | 101,119 (10.1%) | 6,000 / 6,000 | No (0) | 1,324.24 | 1.181 | 261,360 |
| 12 | On time | Sleeve | 3,019.31 | 35,616 | 1.346 | 472,836 | -192,587 | 255,600 (11.6%) | 12,000 / 10,735 | No (0) | 2,820.55 | 1.256 | 488,673 |
| 12 | On time | Netted | 3,018.92 | 35,616 | 1.346 | 472,836 | -192,587 | 255,853 (11.6%) | 12,000 / 10,735 | No (0) | 2,819.96 | 1.256 | 488,673 |
| 12 | +1 min | Sleeve | 2,713.23 | 35,385 | 1.217 | 520,792 | -192,587 | 254,802 (12.7%) | 12,000 / 10,735 | No (0) | 2,515.09 | 1.127 | 536,629 |
| 12 | +1 min | Netted | 2,712.84 | 35,385 | 1.217 | 520,792 | -192,587 | 255,056 (12.8%) | 12,000 / 10,735 | No (0) | 2,514.50 | 1.127 | 536,629 |
| 24 | On time | Sleeve | 5,340.05 | 61,175 | 1.386 | 850,774 | -377,539 | 323,821 (8.6%) | 20,500 / 10,735 | No (0) | 5,088.24 | 1.320 | 872,460 |
| 24 | On time | Netted | 5,338.47 | 61,175 | 1.385 | 850,774 | -377,539 | 324,835 (8.6%) | 24,000 / 10,735 | Yes (2) | 5,085.88 | 1.319 | 872,460 |
| 24 | +1 min | Sleeve | 5,018.30 | 60,986 | 1.306 | 894,434 | -377,539 | 323,023 (9.1%) | 20,500 / 10,735 | No (0) | 4,767.11 | 1.240 | 916,120 |
| 24 | +1 min | Netted | 5,016.72 | 60,986 | 1.306 | 894,434 | -377,539 | 324,037 (9.1%) | 24,000 / 10,735 | Yes (2) | 4,764.75 | 1.240 | 916,120 |
| 52 | On time | Sleeve | 6,456.63 | 71,924 | 1.425 | 980,372 | -655,663 | 402,017 (8.8%) | 20,500 / 10,735 | No (0) | 6,144.02 | 1.356 | 998,680 |
| 52 | On time | Netted | 6,452.03 | 71,923 | 1.424 | 980,372 | -655,663 | 404,975 (8.9%) | 41,000 / 10,735 | Yes (2) | 6,137.11 | 1.354 | 998,680 |
| 52 | +1 min | Sleeve | 6,093.66 | 71,671 | 1.350 | 1,036,271 | -657,583 | 401,219 (9.3%) | 20,500 / 10,735 | No (0) | 5,781.67 | 1.280 | 1,054,578 |
| 52 | +1 min | Netted | 6,089.06 | 71,670 | 1.349 | 1,036,271 | -657,583 | 404,177 (9.4%) | 41,000 / 10,735 | Yes (2) | 5,774.77 | 1.279 | 1,054,578 |

</details>

## Reproduction

With `USTALPHA_DATA_DIR` set to the read-only study bundle, run the declared cases.

```sh
uv run --locked python scripts/build_combo1_replay.py \
  --limits 3000 6000 12000 24000 52000 --cost-mult 1.5
```

The builder writes the aggregate JSON, frontier chart and `codex-r2-20261204` trial records.
The fill, order, mark-leg and daily ledgers are in the ignored `data/combo1/` directory.
The 40 replays reconcile each trade's marked P&L to exit booking and every order charge to
the marked cash ledger. [Builder](../../../../scripts/build_combo1_replay.py) ·
[Synthetic tests](../../../../tests/combo/test_replay.py) · [Trial records](../trials.jsonl)
