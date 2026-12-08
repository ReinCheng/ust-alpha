# CRES-2 development screen

Run `codex-r0-20261208`. Sample 2018-01-02 through 2020-12-31. Decision cost `desk-v1`. The development screen checks the implementation. The registered tests are 2021–2022 and 2023–2024. [Batch 29 registration](../../batch_2026-12-08_b29_cres2.md)

## Rulings frozen before returns

1. **Tau grid.** Use the 18b grid in years. Tau1 is 0.5, 1, 2, 3, or 5. Tau2 is 5, 8, 12, or 20. Keep the 17 pairs with tau2 at least twice tau1. Fit four coefficients independently each survey day. Weight squared dirty-price errors by inverse squared modified duration, normalized to one per hedge bucket for that day. Add the daily losses over development. A pair must converge on every day to compete. Break an exact tie in grid order, starting with the shorter tau1 and then the shorter tau2. Write the winner to `results.json` before any return is computed. For the free comparison, take each day's lowest loss across the same grid. Report weighted price RMSE per 100 par.
2. **Clock and warm-up.** Use the 18b survey universe, stale filter, 13:00 decision and 15:30 EOD mark. The signal uses the previous 60 survey sessions with at least 40 eligible observations. Each sample starts with its own warm-up. The later runs load the frozen pair. They fit daily coefficients using that day's survey and apply the same rule. [18b registration](../../batch_2026-12-08_b18b_cash.md), [FedInvest audit](../../../../data_reports/fedinvest.md), [NOISE-1 report](../../claude/b28w1/REPORT.md)
3. **Orders and marks.** Use the 18b/18c order and hedge code. The 13:00 inventory includes positions due out at 15:30. Skip a name held as either a main or hedge leg and try the next-ranked long. Reserve the day's intended longs before selecting fair shorts. Failed fills consume the slot. The 10-session hold counts shortened survey sessions. No entry takes place on those days. Move a due exit to the next full session and apply the joint spike and missing-price rules. Use T+1 and the audited development holiday calendar. For later samples use the same bond-calendar rules, with in-window price dates observed as open for settlement. [18c registration](../../batch_2026-12-08_b18c_cash.md), [SIFMA holiday recommendations](https://www.sifma.org/resources/general/holiday-schedule/)
4. **Controls.** Repeat D0 and all five C0 checks in development. Keep the 18b futures placebo and its lag-10 gross t and cost reconciliation for continuity. Also draw one eligible long uniformly at random per available bucket and full session, with CUSIPs in ascending order and seed `20261208`. Use the CRES-2 cash hedge, cap, inventory, timing, funding and costs for that book. Require its signed gross mean per filled trade to be at most +0.05 bp. Apply the inherited absolute daily gross t limit of 2 and the same cost identity. A failed control stops the run before CRES-2 returns. The causality check conditions on the frozen pair. Calibrating it on the full development sample is the registered in-sample design step.
5. **Costs.** Size the main bond at USD 3,000 DV01. Use desk-v1 for each cash order at its own size and bucket. Apply the published SOMA fee above 5 bp to each short's funded nights, as in 18c. The registered stress doubles every desk cost and adds 10 bp to SOFR-funded long nights. Also show the legacy 18b stress gate. The survey sensitivity uses the nonnegative yield of SELL less the yield of BUY on each order date. This is the yield equivalent of BUY price less SELL price. Apply it to the same fills and weight by each leg's DV01 share. Report coverage when a quote is missing. [Fiscal Service price definitions](https://tfx.treasury.gov/system/files/2024-05/Appendix-1-2-4300.pdf), [New York Fed securities lending](https://www.newyorkfed.org/markets/desk-operations/securities-lending)
6. **Aggregation.** Daily net includes flat survey days. Use the 18b SE floor and one-session delay with the same names and DV01 shares. A missed delayed fill contributes zero against the original trade count. Yearly trade means use entry year. Yearly daily net uses the P&L date. Report fallback share over fills and SOMA fee share over short legs, where each leg is counted once if charged on any financed night. Show the residual path for filled longs and hedges. Show dependence-aware bands on the gross P&L path. The 18b development gates are descriptive.
7. **Test-window handling.** Later runs require the development tau and matching code hash. Each test window has its own output record. The per-window gates use marked calendar-year totals, the floored daily t and net after removing the five best days. Pooled t uses the two saved daily book aggregates after both test runs are complete. Book admission follows the separate book review. [Research process](../../../PROCESS.md)
8. **Pre-mortem.** Dealers may need to sell individual off-the-runs to cut inventory. The curve hedge can remove broad rate moves while those bonds recover. In a funding squeeze, cheap issues can stay cheap and stale survey marks can look like reversal. Stable tau should help most when curves change sharply. A spread wide enough to absorb the residual move would still erase the edge.

## Run results

The fixed taus are **2 and 5 years**. The grid used 750 survey days. Pooled weighted RMSE was 0.33546 versus 0.31532 price points per 100 par. The fixed fit raised RMSE by 6.4%. The free fit changed pairs on 128 days. Median daily RMSE was 0.28631 versus 0.26641.

**D0 passed.** 22 of 22 covered EOD profiles peak from 15:00 through 16:00 New York. The stale filter removed 184 of 164,868 bond-days. `results.json` has the timing, quote coverage, and spike counts.

**C0 passed.** The month-end replica correlation was 0.979. The inherited futures placebo daily gross t was 1.077.

The cash placebo filled 2262 trades. Gross was **+0.0168 bp/trade** against the +0.05 bp limit. Daily gross t was 0.349. The cost identity error was 3.79e-17 bp/day. Its four-year daily MDE was 0.435 bp per USD 3k DV01.

| Bucket | Paired days | Cash-future correlation | Cash-on-future slope |
| --- | ---: | ---: | ---: |
| ZT | 697 | 0.920 | 0.881 |
| ZF | 702 | 0.986 | 0.951 |
| ZN | 703 | 0.992 | 0.970 |
| TN | 696 | 0.995 | 0.970 |
| ZB | 698 | 0.990 | 1.048 |
| UB | 698 | 0.994 | 1.093 |

**CRES-2 filled 983 trades.** Gross was +0.096 bp/trade and 1.44 times the round trip. Desk-v1 net was +0.030 bp/trade and +0.039 bp/day. The floored daily t was +0.06. The one-session delay earned +0.135 gross bp per original fill.

| Cost case | Net bp/trade | Net bp/day | Priced trades |
| --- | ---: | ---: | ---: |
| Desk-v1 | +0.030 | +0.039 | 983 |
| Double desk-v1 plus funding stress | -0.131 | -0.172 | 983 |
| Survey half-spread | -2.993 | -3.923 | 983 |
| 18b cost gate | -2.998 | -3.930 | 983 |

| Entry year | Trades | Gross bp/trade | Round trip bp | Net bp/trade |
| --- | ---: | ---: | ---: | ---: |
| 2018 | 303 | +0.144 | 0.065 | +0.079 |
| 2019 | 394 | +0.152 | 0.068 | +0.084 |
| 2020 | 286 | -0.032 | 0.066 | -0.098 |

| Hedge bucket | Trades | Gross bp/trade | Round trip bp | Net bp/trade |
| --- | ---: | ---: | ---: | ---: |
| TN | 66 | -0.119 | 0.054 | -0.173 |
| UB | 196 | -0.011 | 0.081 | -0.092 |
| ZB | 123 | +0.124 | 0.090 | +0.034 |
| ZF | 176 | +0.227 | 0.055 | +0.173 |
| ZN | 94 | +0.290 | 0.058 | +0.232 |
| ZT | 328 | +0.066 | 0.060 | +0.006 |

Fallbacks were 623 of 983 fills (63.4%). SOMA fees hit 12 of 1343 short legs (0.9%). Failed gates were net and t, regime, gross cost, stressed cost.

The EOD marks proxy execution. The survey spread comes from the morning dealer poll. The SOMA charge measures published lending fees. The cost and funding sensitivities keep the same order list. `results.json` has date-marked regimes, concentration, exposure, fallback reasons, and residual path coverage.

### Reading the development result

- The accounting and causality fixtures passed. The largest daily-to-trade difference across the live ledgers was 4.55e-13 bp.
- The bought bonds' mean residual went from +1.071 bp at entry to +0.768 bp at session 10. The hedge legs went from -0.082 to +0.154 bp. Session one earned 24.3% of the mean 10-session gross. The figure shows the gross path with 95% Newey–West bands and the residual means with available observations. The 2019–21 regime shown in the legend ends in 2020 for this sample. [Impulse figure](impulse.png)
- Removing the five best days changes cumulative desk-v1 net from +29.0 to -482.2 book bp. The trailing PCA check finds a mean slope beta of -0.864 on 542 matched days. Single-bond fallbacks were common. The 18b gates describe these development results. The registered test windows remain sealed.

Reproduce the development run from the repository root.

```sh
uv run --locked python research/signals/L0/codex/b29/run_b29.py --sample development
```
