# CRES-2 validation window

**CRES-2 filled 628 trades.** Gross was +0.127 bp/trade and 1.82 times the round trip. Desk-v1 net was +0.057 bp/trade and +0.072 bp/day. The floored daily t was +0.17. The one-session delay earned +0.138 gross bp per original fill.

| Cost case | Net bp/trade | Net bp/day | Priced trades |
| --- | ---: | ---: | ---: |
| Desk-v1 | +0.057 | +0.072 | 628 |
| Double desk-v1 plus funding stress | -0.085 | -0.107 | 628 |
| Survey half-spread | -3.543 | -4.449 | 628 |
| 18b cost gate | -3.543 | -4.451 | 628 |

| Entry year | Trades | Gross bp/trade | Round trip bp | Net bp/trade |
| --- | ---: | ---: | ---: | ---: |
| 2021 | 317 | +0.260 | 0.070 | +0.189 |
| 2022 | 311 | -0.009 | 0.069 | -0.078 |

| Hedge bucket | Trades | Gross bp/trade | Round trip bp | Net bp/trade |
| --- | ---: | ---: | ---: | ---: |
| TN | 14 | +0.374 | 0.056 | +0.319 |
| UB | 137 | -0.024 | 0.084 | -0.109 |
| ZB | 120 | -0.133 | 0.091 | -0.224 |
| ZF | 141 | +0.308 | 0.055 | +0.253 |
| ZN | 104 | +0.168 | 0.058 | +0.110 |
| ZT | 112 | +0.292 | 0.060 | +0.232 |

Fallbacks were 439 of 628 fills (69.9%). SOMA fees hit 54 of 817 short legs (6.6%). Failed gates were net positive and daily t ge 1, both years positive, net without top five positive, gross ge 3x round trip, stress net positive.

The EOD marks proxy execution. The survey spread comes from the morning dealer poll. The SOMA charge measures published lending fees. The cost and funding sensitivities keep the same order list. `results.json` has date-marked regimes, concentration, exposure, fallback reasons, and residual path coverage.
