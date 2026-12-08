# L0 batch 21 screen (Claude): G1 IDXDUR-1, size the month-end trade by the index extension

## Verdict

Sizing does not help. Scaling EOM-1 by the projected index extension lowers both Sharpe and NW t. This holds in development and validation, and on ZN and ZF.

- **H1** passes the L0 gates, but only because it is almost the same trade as the baseline (daily correlation 0.98 in development). It is **not** a replacement sizing for EOM-1 (ruling R9).
- **S1** fails L0 (t 1.62, and the power check fails).
- Neither is a book candidate. Both are resizings of EOM-1, so their correlation with it is 0.97 (H1) and 0.68 (S1).
- In both windows, months with a bigger extension earned slightly **less**, not more.

| ZN, desk-v1, 3k DV01 per unit | dev trades | dev net bp/trade | dev NW t | dev Sharpe | dev USD/day | val trades | val net bp/trade | val NW t | val Sharpe | val USD/day | L0 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| B0 `IDXDUR-1/B0/unsized` (baseline) | 103 | +2.71 | 3.52 | 1.10 | 391 | 48 | +3.12 | 2.22 | 1.14 | 450 | pass |
| H1 `IDXDUR-1/H1/scaled` | 103 | +2.53 | 3.25 | 1.01 | 365 | 48 | +2.95 | 1.94 | 1.00 | 425 | pass |
| S1 `IDXDUR-1/S1/top` | 49 | +1.89 | 1.62 | 0.52 | 130 | 24 | +1.91 | 1.05 | 0.55 | 137 | fail |

Units: yield bp per USD 3k DV01 unit, on 15:00 New York marks. USD/day is at each rule's own sizes. Development is 2010-06-07 to 2018-12-31; validation is 2019 to 2022. Nothing dated 2023 or later was read; auction records from 2023 on were never loaded.

## Rulings (written before any return was computed)

Before these were written I had computed two things only: the marked-session calendar (dates) and the extension series itself (auction records, no prices).

1. **Projected extension X_m.**
   - Universe: nominal fixed-coupon notes and bonds. TIPS and FRNs are out.
   - Par of an issue on day T: the sum of the offering amounts of all its tranches settled by T (first auction plus reopenings). Buybacks, SOMA add-ons and amounts above the offering are ignored.
   - Eligible on T: maturity on or after T plus one calendar year.
   - A callable bond counts as called on its first call date. This affects only months before 2010; the last call date in the data is 2009-11.
   - Duration: modified duration at a flat yield equal to the coupon, semiannual street convention, settlement on T. The universe figure is the par-weighted mean.
   - X_m = duration of the projected universe as of L_m, minus duration of the universe as of L_{m-1}. **Both are valued on L_m.**
   - Why the same day: X should be the jump in index duration at the month-end rebalance, which is what index funds must buy. The month's ageing hits their holdings and the index alike and needs no trade.
   - The published figures the card asks for are also same-day numbers. The literal cross-date difference (ageing included, mean about +0.01 year) is reported as a diagnostic only.
2. **L_m** is the last US federal business day of month m (a weekday that is not a federal holiday).
3. **Decision time** is 13:00 New York on the entry session.
   - Entry session = E-3 on the harness calendar of the traded root.
   - The target row is stamped 13:00 of E-3 and executes at E-3's 15:00 mark. The exit row is stamped 13:00 of E and executes at E's mark.
   - Months before the harness calendar starts (2010-06-08) are used only inside trailing medians. For those, E-3 comes from the federal business-day calendar.
4. **Causality.**
   - A tranche counts only if its auction result was public by the decision time: competitive close plus 2 minutes. A missing close time counts as 23:59 of the auction day.
   - An auction held on the entry session itself (results at 13:02) is therefore excluded.
   - In 109 of 204 months at least one tranche settling in the month was cut off this way. These are mostly the late 2-, 5- and 7-year notes.
5. **Trailing median and H1 size.**
   - The median of month m uses months m-36 to m-1 only, each as projected at its own decision time. It needs at least 24 values.
   - The series starts in 2006-01, so every traded month has 36 earlier values.
   - H1 size = X / median, clipped to between 0 and 2, fixed for the whole trade.
   - If the median is undefined or not positive, the size is 1. This never happened.
6. **S1 size** is 1 if X is strictly above the median, 0 otherwise.
7. **Trade (the harness EOM proxy).**
   - The proxy is `reference.eom_last3`: +1 unit of the **ZN** front contract, rolled by the harness at 15:00 the session before the switch.
   - It is held after the 15:00 marks of E-3, E-2 and E-1 and is flat at E's mark. It earns the returns into E-2, E-1 and E.
   - The card's text says ZF. The proxy, the registered EOM-1 H1 and the book's admitted sleeve (ledger v1.1) are all ZN, so **ZN decides**. The same three rules on ZF are a sensitivity only.
   - The run checks that B0's daily net equals the harness's EOM-1 reference series exactly. It does.
8. **Costs.**
   - Decision: the harness's desk-v1 at the 3k per-unit cost, applied to each rule's sizes.
   - Stress (reported only): every order costed at its own size, up to 6k DV01, which is inside the fitted range.
9. **Verdict rules.**
   - L0 gates and book admission are the harness's.
   - H1 is a replacement candidate only if all of these hold: it passes L0, its development Sharpe and NW t both beat B0's, and its validation Sharpe is not below B0's.
   - S1 gets Holm over {H1, S1} and never decides.
10. **Diagnostics are descriptive:**
    - X by year and by month type (refunding months, quarter ends, others);
    - B0's monthly P&L against X;
    - B0 in months above versus at-or-below the median;
    - a same-risk paired difference (H1 rescaled to B0's daily volatility within the window, minus B0);
    - projected against realised extension.
11. **Statistics** are the harness's: NW lag 10, Sharpe on 252 sessions. Run id `claude-r0-20261208`.

## The projected-extension series (years of duration)

| window | months | mean | median | sd | literal mean | realised mean |
|---|---|---|---|---|---|---|
| history 2006-01..2010-05 | 53 | 0.073 | 0.063 | 0.064 | 0.012 | 0.063 |
| development | 103 | 0.082 | 0.084 | 0.019 | 0.013 | 0.080 |
| validation | 48 | 0.092 | 0.090 | 0.030 | 0.022 | 0.089 |

| mean by month type | refunding (Feb, May, Aug, Nov) | quarter end | other |
|---|---|---|---|
| development | 0.099 | 0.076 | 0.070 |
| validation | 0.123 | 0.077 | 0.075 |

| year | 2010 | 2011 | 2012 | 2013 | 2014 | 2015 | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| mean X | .073 | .085 | .082 | .082 | .081 | .090 | .086 | .077 | .075 | .078 | .108 | .094 | .086 |
| min | .033 | .061 | .054 | .053 | .051 | .065 | .076 | .050 | .034 | .034 | .046 | .060 | .059 |
| max | .096 | .098 | .116 | .111 | .116 | .121 | .095 | .111 | .117 | .140 | .162 | .128 | .123 |

- Duration of the index-eligible universe rises from 5.0 years (end of 2010) to 7.0 years (end of 2022).
- Comparison with published figures: we compute 0.064 for January 2020; the street estimate was 0.07. Our averages of 0.08 to 0.09 match the 0.06 to 0.09 found across index providers.
- Our refunding months (0.10 to 0.12) come out below the quoted 0.13 to 0.14. No free monthly history exists, so this is the whole comparison.
- Projected and realised extension correlate at 0.97. Projected and literal correlate at 0.96. The cut-off is not what drives the result.
- H1 sizes:
  - Development: mean 0.97, range 0.41 to 1.43, never capped, never zero.
  - Validation: mean 1.08, range 0.42 to 2.0, one month of 48 at the cap.
- S1 is on in 49 of 103 development months and 24 of 48 validation months.

## The question that matters: does sizing raise Sharpe and t?

No.

| | dev Sharpe | dev NW t | val Sharpe | val NW t | same-risk difference vs B0, NW t (dev / val) |
|---|---|---|---|---|---|
| B0 ZN | 1.10 | 3.52 | 1.14 | 2.22 | n/a |
| H1 ZN | 1.01 | 3.25 | 1.00 | 1.94 | -1.32 / -0.91 |
| S1 ZN | 0.52 | 1.62 | 0.55 | 1.05 | -2.38 / -1.30 |
| B0 ZF | 1.30 | 4.04 | 1.29 | 2.62 | n/a |
| H1 ZF | 1.20 | 3.74 | 1.24 | 2.42 | -1.63 / -0.38 |
| S1 ZF | 0.63 | 1.93 | 0.80 | 1.55 | -2.73 / -1.10 |

Replacement test for H1 on ZN:

| check | result |
|---|---|
| passes L0 | yes |
| development Sharpe above B0 | no |
| development t above B0 | no |
| validation Sharpe not below B0 | no |
| **replacement candidate** | **no** |

ZF gives the same answer.

**Monthly P&L against X (B0, ZN):**

| | development | validation |
|---|---|---|
| Pearson correlation | -0.07 | -0.13 |
| Spearman correlation | -0.08 | -0.17 |
| OLS slope, net bp per year of extension (HC1 t) | -26 (-0.76) | -40 (-1.13) |
| same, against the literal measure: Pearson | -0.07 | -0.11 |

**The card's bottom-half check (B0 ZN, net bp per trade, simple t):**

| | dev, X above median | dev, X at or below | val, X above median | val, X at or below |
|---|---|---|---|---|
| trades | 49 | 54 | 24 | 24 |
| net bp per trade (t) | +1.89 (1.64) | **+3.45 (3.55)** | +1.91 (1.04) | **+4.34 (2.06)** |

The small-extension months earned more in both windows. ZF shows the same: +2.21 against +3.67 in development, +2.85 against +4.62 in validation.

**By month type (B0 ZN, net bp per trade, simple t):**

| | development | validation |
|---|---|---|
| refunding | +2.11 (2.08) | +2.34 (0.84) |
| quarter end | +2.52 (1.76) | +3.92 (1.64) |
| other | +3.50 (2.46) | +3.11 (1.44) |

Refunding months have the largest extension and earned the least in development.

## L0 gates (development)

| gate | B0 | H1 | S1 |
|---|---|---|---|
| NW t ≥ 2 | 3.52 pass | 3.25 pass | 1.62 **fail** |
| sign right in 2 of 3 sub-periods (bp/day) | +0.194, +0.076, +0.130 pass | +0.176, +0.068, +0.129 pass | +0.065, +0.005, +0.063 pass |
| 2016-18 positive | pass | pass | pass |
| gross ≥ 3 × round trip | 50.9× pass | 48.9× pass | 35.8× pass |
| validation MDE ≤ development mean per trade | 2.19 ≤ 2.71 pass | 2.23 ≤ 2.53 pass | 3.37 > 1.89 **fail** |
| **L0** | pass | **pass** | **fail** |

Holm over {H1, S1} on ZN:

| | H1 | S1 |
|---|---|---|
| development | 0.002 | 0.11 |
| validation | 0.10 | 0.29 |

## Book admission (harness checks)

| check | B0 | H1 | S1 |
|---|---|---|---|
| development mean > 0 (bp/day) | +0.130 pass | +0.122 pass | +0.043 pass |
| validation mean > 0 (bp/day) | +0.150 pass | +0.142 pass | +0.046 pass |
| development NW t ≥ 1 | 3.48 pass | 3.22 pass | 1.61 pass |
| development mean without best 5 days > 0 | +0.093 pass | +0.083 pass | +0.010 pass |
| validation mean without best 5 days > 0 | +0.060 pass | +0.047 pass | -0.014 **fail** |
| development year share ≤ 40% | 19% pass | 21% pass | 38% pass |
| validation year share ≤ 60% | 40% pass | 49% pass | 62% **fail** |
| correlation with EOM-1 < 0.3 | 1.00 fail | 0.97 **fail** | 0.68 **fail** |
| **book candidate** | no | no | no |

The correlation check cannot pass for a resizing of EOM-1, so the replacement test above is the one that decides.

## Cost stress (every order costed at its own size)

The effect is negligible. H1's development t goes from 3.25 to 3.249, and validation from 1.94 to 1.937.

## By year (ZN; net bp per trade, with annual Sharpe in brackets)

| year | B0 | H1 | S1 (trades) |
|---|---|---|---|
| 2010 | 6.00 (1.44) | 5.10 (1.17) | 3.04 (3) |
| 2011 | 2.49 (0.73) | 2.21 (0.62) | 0.44 (9) |
| 2012 | 4.41 (2.01) | 4.25 (2.00) | 4.11 (7) |
| 2013 | 0.99 (0.69) | 0.93 (0.65) | 1.41 (6) |
| 2014 | 2.42 (1.33) | 2.52 (1.41) | 5.41 (4) |
| 2015 | 1.32 (0.50) | 0.79 (0.31) | -3.33 (8) |
| 2016 | 4.30 (2.01) | 4.58 (2.13) | 7.05 (5) |
| 2017 | 0.28 (0.16) | -0.37 (-0.23) | -2.22 (3) |
| 2018 | 3.54 (1.54) | 3.85 (1.56) | 4.66 (4) |
| 2019 | 3.30 (1.66) | 2.51 (1.16) | 0.87 (5) |
| 2020 | 4.68 (2.84) | 5.76 (2.46) | 3.15 (9) |
| 2021 | -0.41 (-0.17) | -1.03 (-0.36) | 0.47 (7) |
| 2022 | 4.93 (1.17) | 4.56 (1.14) | 3.26 (3) |

H1 beats B0 per trade in only 4 of 13 years.

## Doubts

- **H1's L0 pass is not real evidence.** It inherits the gates from EOM-1 itself. The question that matters is the comparison with B0, and that goes the wrong way.
- **Development has little variation to exploit.** X has a standard deviation of only 0.019 year in development. Most of it is refunding months versus the rest, so H1 is close to "overweight refunding months", and those earned least.
- **Par is approximate.** It comes from offering amounts, not actual amounts outstanding. Buybacks, SOMA holdings and amounts above the offering (accepted is on average 1.09 times the offering) are ignored. Heavy Fed buying in 2011-14 and 2020-22 may move the real index weights away from ours.
- **The early part of the series is noisier.** Before 2010 the series has a standard deviation of 0.064 against 0.019 after. It lacks bonds auctioned before 1979-10 and assumes callables were called at first call. It enters only the medians of the first development months, where the median is about 0.075, close to the later level.
- **Only one dated published value could be checked** (January 2020: our 0.064 against the street's 0.07). The correlation with the published index extension that the card asked for cannot be computed, because there is no free monthly history.
- **The same-risk difference is scaled in-sample.** It is descriptive only.
- **The trade is the harness proxy, not the registered EOM-1.** Its contract roll and calendar differ from EOM-1's (inherited). ZF gives the same answer.
- **A second screen is due.** The batch file assigns G1 to Codex too, so this is one of two independent screens. A Codex screen should match these numbers trade by trade before G1 is closed.

Files (`research/signals/L0/claude/b21g1/`):
- `screen_b21g1.py`
- `test_screen_b21g1.py`
- `results.json`
- `trials.jsonl`
- `fig1_projected_extension.png`
- `fig2_cumulative_net.png`
