# ZN execution cost at 18:30 New York

**Desk-v1 is too low for immediate crossing at 18:30.** At $3,000 DV01, desk-v1 charges
**0.02717 yield bp per order** all-in, or **0.05434 bp round trip**. The median quoted half-spread
was **0.1116 bp per order**, implying **0.2232 bp round trip** before fees, **4.1×** the desk
figure. Displayed depth covered a 43-contract order on both sides in **98.23%** of the minute's
seconds. The one-tick spread accounts for the gap even when there is enough displayed depth.

| New York minute | Usable seconds | Mean spread (ticks) | One-tick share | Mean bid / ask size | Buy fits | Sell fits | Both fit |
|---|---:|---:|---:|---:|---:|---:|---:|
| 09:30 | 15,540 | 1.0001 | 99.99% | 2,717 / 2,754 | 99.70% | 99.76% | 99.46% |
| 18:00 | 15,281 | 1.0177 | 98.23% | 326 / 331 | 95.31% | 94.36% | 89.98% |
| 18:30 | 15,540 | 1.0006 | 99.94% | 813 / 813 | 99.21% | 99.02% | 98.23% |
| 19:00 | 15,451 | 1.0000 | 100.00% | 844 / 836 | 99.31% | 99.37% | 98.68% |
| 20:00 | 15,363 | 1.0004 | 99.96% | 1,205 / 1,252 | 99.23% | 99.10% | 98.33% |

Buy capacity uses the ask size and sell capacity uses the bid size. Shares use valid two-sided
quote seconds. The repo's $70 DV01 per contract approximation gives 43 contracts, or about
$3,010 DV01. The dated definitions give $15.625 per tick, equivalent to 0.2232 yield bp with that
DV01. [Repo DV01 convention](../README.md#1-definitions) · [CME Treasury futures specifications](https://www.cmegroup.com/trading/interest-rates/basics-of-us-treasury-futures.html)

## Round-trip estimates at 18:30

Both legs use the same 18:30 quote. Case (a) charges half the spread on each leg. Case (b)
charges the full spread on each leg. Case (c) adds one tick to (b) for each leg whose displayed
size is below 43. Each session contributes the mean cost over its 60 seconds. In the full sample
and in every quarter, P25, median, P75 and P90 were all **0.2232 bp** in (a) and **0.4464 bp** in (b).

| Session quarter | Sessions | (c) P25 | (c) median | (c) P75 | (c) P90 |
|---|---:|---:|---:|---:|---:|
| All | 259 | 0.4464 | 0.4464 | 0.4464 | 0.4539 |
| 2025 Q4 | 22 | 0.4464 | 0.4464 | 0.4464 | 0.4598 |
| 2026 Q1 | 63 | 0.4464 | 0.4464 | 0.4464 | 0.4531 |
| 2026 Q2 | 65 | 0.4464 | 0.4464 | 0.4464 | 0.4539 |
| 2026 Q3 | 66 | 0.4464 | 0.4464 | 0.4464 | 0.4464 |
| 2026 Q4 | 43 | 0.4464 | 0.4464 | 0.4539 | 0.4680 |

The costs are quote-based estimates in yield bp. Realized cost also depends on the execution
method, fees, depth beyond the top of book, and the quote at the 03:00 exit.

## Coverage

All 259 front-mapped sessions from 2025-12-01 through 2026-11-30 had 60 usable seconds at 18:30.
The UTC quote partitions extend to December 1, but the supplied roll table ends on November 30.
The December 1 session and the partial December 2 session had quotes without a front mapping.
The quarter at each end of the sample is partial.

The minute profiles pool seconds across sessions for 09:30–14:59 and 17:00–20:59
New York. The 17:00–17:59 maintenance break has zero trading seconds. Each second uses the last
available BBO inside the active window, with a 09:00 seed for the daytime reference. Holiday
cutoffs exclude quotes in halted hours. The first reopening second lacks a post-open snapshot,
and flagged snapshots interrupt coverage at 19:00 or 20:00 around UTC midnight. [Minute profiles](results.json) · [Databento BBO schema](https://databento.com/docs/schemas/bbo) · [Databento quality flags](https://databento.com/docs/conventions/common-fields-enums-types) · [CME Globex hours](https://www.cmegroup.com/trading-hours) · [2025 Christmas Eve schedule](https://iqhelp.dtn.com/christmas-new-year-holiday-hours-2025/)

```sh
uv run --locked python research/signals/ONI-1/cost_overnight/cost_overnight.py /path/to/main-checkout/data
```

## Note added by Claude (2026-12-06): how to read this against desk-v1

The desk confirmed that desk-v1 (about 0.03 bp per order at USD 3k DV01) is the AVERAGE realized
cost against the mid across all its fills, and that on average the desk never earns on execution:
it crosses the spread more often than it fills passively. With a one-tick ZN spread (half-spread
about 0.11 bp), that average implies roughly two-thirds crossing and one-third passive. At 18:30
New York the spread is one tick in 99.9% of seconds, as in the day session, and displayed size covers
a 3k order 98% of the time, so desk-v1 is a fair overnight decision cost if the same execution is
used. Crossing on every order (0.22 bp round trip at half-spread) is the stress line, to be reported
beside the decision line in ONI-1's holdout.
