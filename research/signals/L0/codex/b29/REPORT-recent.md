# CRES-2 recent window

**CRES-2 filled 595 trades.** Gross was +0.039 bp/trade and 0.57 times the round trip. Desk-v1 net was -0.030 bp/trade and -0.035 bp/day. The floored daily t was -0.06. The one-session delay earned +0.061 gross bp per original fill.

| Cost case | Net bp/trade | Net bp/day | Priced trades |
| --- | ---: | ---: | ---: |
| Desk-v1 | -0.030 | -0.035 | 595 |
| Double desk-v1 plus funding stress | -0.176 | -0.209 | 595 |
| Survey half-spread | -4.324 | -5.136 | 595 |
| 18b cost gate | -4.325 | -5.136 | 595 |

| Entry year | Trades | Gross bp/trade | Round trip bp | Net bp/trade |
| --- | ---: | ---: | ---: | ---: |
| 2023 | 291 | -0.017 | 0.070 | -0.088 |
| 2024 | 304 | +0.094 | 0.068 | +0.026 |

| Hedge bucket | Trades | Gross bp/trade | Round trip bp | Net bp/trade |
| --- | ---: | ---: | ---: | ---: |
| TN | 23 | +0.061 | 0.055 | +0.006 |
| UB | 143 | +0.355 | 0.082 | +0.273 |
| ZB | 115 | -0.034 | 0.086 | -0.120 |
| ZF | 120 | -0.037 | 0.056 | -0.093 |
| ZN | 86 | -0.152 | 0.058 | -0.210 |
| ZT | 108 | -0.067 | 0.061 | -0.128 |

Fallbacks were 467 of 595 fills (78.5%). SOMA fees hit 15 of 723 short legs (2.1%). Failed gates were net positive and daily t ge 1, both years positive, net without top five positive, gross ge 3x round trip, stress net positive.

The EOD marks proxy execution. The survey spread comes from the morning dealer poll. The SOMA charge measures published lending fees. The cost and funding sensitivities keep the same order list. `results.json` has date-marked regimes, concentration, exposure, fallback reasons, and residual path coverage.
