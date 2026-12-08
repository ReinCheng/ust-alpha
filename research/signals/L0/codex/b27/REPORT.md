# TURN-1. L0 screen of the SR1 turn

Run `codex-r0-20261208`. The batch 27 card, batch 20 cash-lane rules, batch 13 STIR
conventions and PROCESS apply in that order where they differ.

## Rulings fixed before returns

1. **Contracts and size.** Map the previous month, body month and next month to three
   SR1 outrights by their delivery months and dated contract keys. Keep those keys through
   liquidation. Buy USD 3,000 per rate bp of the body. Sell USD 1,500 per bp in each wing.
   These are exact DV01-equivalent sizes, about 72, 36 and 36 contracts. Keep the contract
   quantities fixed as fixings accrue. [CME Rule 461](https://www.cmegroup.com/rulebook/CME/IV/400/461.pdf)
2. **Calendar and clock.** Start on the May 7, 2018 listing. Count back 20 scheduled
   settlement sessions strictly before the first calendar day of the body month. Use the
   repository's CME full-holiday rules, with the shortened April 2, 2021 and April 7, 2023
   Good Friday sessions open for this count. An unexpected gap never rewrites the
   schedule. Release the calendar order at 13:00 New York using definitions known by then.
   The trade-day CME daily settlement is the 15:00 execution proxy. Keep shortened
   sessions with official settlements. The two shortened Good Fridays count in the
   calendar and cannot fill a 13:00 entry. An entry also needs settlement receipts
   later than the decision clock.
3. **Expiry.** Close the previous-month wing at its own contract's last trading-day
   daily settlement. Close the body and still-live next-month wing at the daily
   settlement on the body's last trading day. Use the expiry dates in definitions
   known at entry. A daily settlement on expiry is an execution proxy. The realised
   SOFR average and the subsequent final cash settlement can differ from that mark.
4. **Mark coverage.** Accept the strip's official daily value if the selected exchange
   message was received on the New York trade date. Treat its receipt clock as when the
   value becomes observable. The strip snapshot cutoff also covers later metadata.
   Omit a trade with a missing entry leg and count the eligible event as flat. Carry an
   interior mark gap within the same held contract and book the move on the next
   marked session. A missing required exit stops the replay with a coverage error.
   Keep finite, positive published settlements without a FedInvest survey spike screen.
   [STIR strip conventions](../../../../data_reports/stir_strip.md)
5. **Realised fly.** Average SOFR over the calendar days of each delivery month. A
   weekend or scheduled repo closure inherits the last valid fixing, even at the start
   of a month. The NY Fed fixing calendar uses the federal holidays and Good Friday,
   with Dec. 5, 2018 closed and June 18 and Dec. 31, 2021 open. A missing expected
   fixing makes the month unavailable. Use the unrounded mean for the premium. Wait
   for every required fixing to be published within the authorised read.
   [New York Fed rate conventions](https://www.newyorkfed.org/markets/reference-rates/additional-information-about-reference-rates)
6. **FOMC flag.** Use `configs/calendars/fomc_dates.csv`. Count regular and unscheduled
   FOMC statements dated from the first day of the earlier wing month to the last day
   of the later wing month. Use the flag only in the outcome report. If coverage ends
   inside that interval and no decision is already known within it, leave the flag
   undetermined. [Federal Reserve meeting calendar](https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm)
7. **Sample edges.** Assign events by the body month. Each sample starts and ends flat.
   An entry before that sample's start is outside the screen. H1 reads development
   and validation together. December 2020 can use January 2021 fixings in that read.
   December 2022 can contribute to marked P&L. Its full premium needs January 2023,
   so it stays outside the initial premium statistic. For development-only S1 and S2,
   stop fixings at the development cut. The same rule leaves the December 2024 premium
   unavailable if recent opens. Use the December P&L whenever the registered close is
   inside its window and marked.
8. **L0 gates.** H1 uses the pooled, equal-event premium t with threshold 2.0. Require
   positive mean premium and positive net P&L in each of development and validation.
   The premium denominator is events with an entry and three complete realised months.
   P&L per eligible event counts missed entries as zero. Apply the inherited gross,
   regime, delay and stress gates to development. Use the floored daily net t as a
   diagnostic and for the book track. Open recent only after the H1 gates pass.
   Recent requires positive premium and positive net. Score S1 and S2 on development
   first. Open their later samples only after H1 passes recent. S2 is descriptive.
9. **Delay and costs.** Delay the filled entry one scheduled session and keep the
   original exit dates. An infeasible delayed entry stays flat. The first-session
   share uses the first mark after entry. Apply `tick-v1` on every leg's entry and
   exit using the tick in its dated definition. Use `tick-1.5` for stress. There is
   no separate cash financing for SR1 futures. Charge the legged round trip for each
   event, including when S1 events overlap.
10. **Book checks.** The batch 20 flag requires H1 to fail only on the t hurdle,
    development floored daily net t of at least 1.0 and absolute EOM-1 daily-MTM
    correlation below 0.30. Show both windows' five-best-day and top-year checks
    when authorised. Match daily net to the EOM-1 MTM proxy, and exit-booked net
    to the EOM-1 booked ledger. Report joint-active and high-volatility comparisons
    when defined. The book flag is for owner review.

## Round trips fixed before returns

Per order, charge half of the leg's dated tick plus half the public round-trip
fee, scaled by contracts. One rate bp equals USD 3,000 at this fly size. Across
the two SR1 tick sizes, the all-leg cost bounds are 0.6200 to 1.1200 rate bp
(USD 1,860 to USD 3,360). At stress they are 0.8700 to 1.6200 bp. The run records
the exact realised order-date mix below before computing P&L.

<!-- Order-date cost schedule -->

| Rule | Sample | Orders | Flies | Min bp | Mean bp | Max bp | Mean USD | Stress bp |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| H1 | development | 60 | 10 | +0.8075 | +0.8387 | +0.8700 | +2516.22 | +1.1981 |
| H1 | validation | 48 | 8 | +0.8075 | +0.8387 | +0.8700 | +2516.22 | +1.1981 |
| S1 | development | 180 | 30 | +0.8075 | +0.8408 | +0.8700 | +2522.47 | +1.2012 |
| S2 | development | 18 | 3 | +0.8075 | +0.8283 | +0.8700 | +2484.97 | +1.1825 |

<!-- Screen results -->
## Verdict

**Rejected at L0.** The H1 pooled premium is **+1.684 bp per event** over 17 paired events. The event t is **+1.14**. The measured event standard deviation is +6.109 bp. The two-standard-error detectable effect is +2.963 bp.

The initial gates kept the 2023-2024 test unopened. S1 and S2 used development only.

## H1 gates

| Gate | Result |
|---|---|
| Pooled premium t at least 2.0 | Fail |
| Positive development premium | Pass |
| Positive validation premium | Pass |
| Positive development net | Fail |
| Positive validation net | Pass |
| Positive net in at least two development years | Fail |
| Positive development net outside March-April 2020 | Fail |
| Gross per trade at least three round trips | Fail |
| Positive gross with a one-session entry delay | Pass |
| First session contributes at most half of gross | Pass |
| Positive net at tick-1.5 | Fail |

## Sample results

All fly and P&L figures are rate bp. Multiply P&L by USD 3,000 for one fly. The implied and realised means use the paired premium sample. The P&L columns include all eligible events. S1 overlaps adjacent holds and realised months. Its t is descriptive. S2 is a small year-end sample.

| Rule | Sample or year | Trades / eligible | Premium n | Implied | Realised | Premium | Premium t | Gross/event | Net/event | Net/trade | Stress/event |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| H1 | development | 10/10 | 10 | +0.662 | -0.958 | +1.621 | +0.66 | +0.788 | -0.051 | -0.051 | -0.411 |
| H1 | validation | 8/8 | 7 | -1.714 | -3.490 | +1.776 | +1.68 | +1.250 | +0.411 | +0.411 | +0.052 |
| S1 | development | 30/30 | 28 | -0.094 | +0.138 | -0.231 | -0.10 | +0.929 | +0.088 | +0.088 | -0.272 |
| S2 | development | 3/3 | 2 | +1.875 | -0.974 | +2.849 | +1.21 | +0.958 | +0.130 | +0.130 | -0.224 |

## By year

| Rule | Sample or year | Trades / eligible | Premium n | Implied | Realised | Premium | Premium t | Gross/event | Net/event | Net/trade | Stress/event |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| H1 | 2018 | 2/2 | 2 | -3.687 | -3.597 | -0.090 | -0.15 | -1.000 | -1.839 | -1.839 | -2.198 |
| H1 | 2019 | 4/4 | 4 | +3.437 | +3.538 | -0.101 | -0.02 | -1.438 | -2.276 | -2.276 | -2.636 |
| H1 | 2020 | 4/4 | 4 | +0.062 | -4.135 | +4.197 | +0.98 | +3.906 | +3.068 | +3.068 | +2.708 |
| H1 | 2021 | 4/4 | 4 | -0.063 | -0.223 | +0.161 | +0.75 | +0.219 | -0.620 | -0.620 | -0.979 |
| H1 | 2022 | 4/4 | 3 | -3.917 | -7.845 | +3.929 | +2.06 | +2.281 | +1.443 | +1.443 | +1.083 |
| S1 | 2018 | 6/6 | 6 | +0.479 | -0.474 | +0.954 | +2.32 | +0.417 | -0.432 | -0.432 | -0.797 |
| S1 | 2019 | 12/12 | 12 | -0.479 | +0.546 | -1.025 | -0.46 | -0.490 | -1.323 | -1.323 | -1.680 |
| S1 | 2020 | 12/12 | 10 | +0.025 | +0.015 | +0.010 | +0.00 | +2.604 | +1.760 | +1.760 | +1.398 |
| S2 | 2018 | 1/1 | 1 | +0.000 | -0.504 | +0.504 | — | -1.750 | -2.557 | -2.557 | -2.901 |
| S2 | 2019 | 1/1 | 1 | +3.750 | -1.444 | +5.194 | — | +5.500 | +4.693 | +4.693 | +4.349 |
| S2 | 2020 | 1/1 | 0 | — | — | — | — | -0.875 | -1.745 | -1.745 | -2.120 |

## FOMC attribution

Every fill in the screen was flagged. Share uses signed net P&L. For a losing sample, the share measures contribution to the net loss.

| Rule | Sample | FOMC flag | Trades | Premium n | Premium | Net total | Share of net |
|---|---|---|---:|---:|---:|---:|---:|
| H1 | development | Flagged | 10 | 10 | +1.621 | -0.512 | 100.0% |
| H1 | validation | Flagged | 8 | 7 | +1.776 | +3.290 | 100.0% |
| S1 | development | Flagged | 30 | 28 | -0.231 | +2.650 | 100.0% |
| S2 | development | Flagged | 3 | 2 | +2.849 | +0.390 | 100.0% |

## Execution and concentration

| Rule | Sample | Floored daily t | Gross/RT | Delayed gross/event | First-session share | Ex-top-five-day mean | Top-year share | Best event share | Ex-best-1% net total |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| H1 | development | -0.02 | +0.94 | +0.812 | -3.2% | -0.0378 | — | — | -17.767 |
| H1 | validation | +0.42 | +1.49 | +1.094 | 12.5% | -0.0117 | 175.4% | 108.4% | -0.277 |
| S1 | development | +0.08 | +1.11 | +0.979 | -5.4% | -0.0536 | 710.2% | 950.6% | -22.542 |
| S2 | development | +0.08 | +1.16 | +0.958 | 0.0% | -0.0056 | 1203.1% | 1203.1% | -4.302 |

Session one may contribute up to 50% of total gross. A blank share accompanies nonpositive total gross. The pooled t is the H1 inference gate. Daily t uses the largest of the IID and Newey-West 10- and 21-session standard errors.

### Secondary gates on development

**S1**

| Gate | Result |
|---|---|
| Positive development net | Pass |
| Floored daily net t at least 2.0 | Fail |
| Positive net in at least two development years | Fail |
| Positive development net outside March-April 2020 | Fail |
| Gross per trade at least three round trips | Fail |
| Positive gross with a one-session entry delay | Pass |
| First session contributes at most half of gross | Pass |
| Positive net at tick-1.5 | Fail |

**S2**

| Gate | Result |
|---|---|
| Positive development net | Pass |
| Floored daily net t at least 2.0 | Fail |
| Positive net in at least two development years | Fail |
| Positive development net outside March-April 2020 | Pass |
| Gross per trade at least three round trips | Fail |
| Positive gross with a one-session entry delay | Pass |
| First session contributes at most half of gross | Pass |
| Positive net at tick-1.5 | Fail |

## Book checks

| Rule | Sample | MTM r (n) | Exit-booked r (n) | Joint-active r (n) | High-vol r (n) | ZN beta | ZN-ZT beta | Level-residual daily t |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| H1 | development | -0.023 (661) | +0.106 (666) | -0.208 (62) | -0.027 (34) | -0.010 | -0.020 | -0.31 |
| H1 | validation | -0.181 (501) | +0.487 (504) | -0.509 (50) | -0.463 (26) | +0.013 | -0.009 | -0.10 |
| S1 | development | -0.062 (661) | +0.083 (666) | -0.387 (93) | -0.082 (34) | +0.000 | -0.034 | +0.22 |
| S2 | development | -0.056 (661) | -0.204 (666) | -0.429 (18) | -0.058 (34) | +0.001 | -0.001 | -0.07 |
| H1 | Pooled | -0.064 (1162) | +0.148 (1170) | -0.339 (112) | -0.173 (59) | — | — | — |

The high-volatility rows use the top 5% of absolute ZN yield moves. Exposure betas use ZN daily yield changes and the ZN-minus-ZT change as a slope proxy. The batch 20 owner-review flag is **off**.

| Gate | Result |
|---|---|
| Positive development net | Fail |
| Development net positive outside the five best days | Fail |
| Top year at most 40% of development net | Fail |
| Positive validation net | Pass |
| Validation net positive outside the five best days | Fail |
| Top year at most 60% of validation net | Fail |
| Both absolute EOM-1 correlations below 0.30 | Pass |
| Floored development daily net t at least 1.0 | Fail |

## Event results

Each row combines the three dated legs. A blank premium means one or more components are unavailable under that sample's read cut.

| Rule | Sample | Month | Implied | Realised | Premium | Gross | Net | FOMC | Status |
|---|---|---|---:|---:|---:|---:|---:|---|---|
| H1 | development | 2018-06 | — | — | — | — | — | Yes | outside sample or insufficient listed lead |
| H1 | development | 2018-09 | -7.375 | -6.690 | -0.685 | -0.250 | -1.120 | Yes | filled |
| H1 | development | 2018-12 | +0.000 | -0.504 | +0.504 | -1.750 | -2.557 | Yes | filled |
| H1 | development | 2019-03 | +2.500 | -1.179 | +3.679 | -0.500 | -1.370 | Yes | filled |
| H1 | development | 2019-06 | +2.250 | -3.106 | +5.356 | +2.000 | +1.130 | Yes | filled |
| H1 | development | 2019-09 | +5.250 | +19.883 | -14.633 | -12.750 | -13.557 | Yes | filled |
| H1 | development | 2019-12 | +3.750 | -1.444 | +5.194 | +5.500 | +4.693 | Yes | filled |
| H1 | development | 2020-03 | -0.250 | -17.324 | +17.074 | +18.125 | +17.255 | Yes | filled |
| H1 | development | 2020-06 | +0.500 | +0.320 | +0.180 | -1.500 | -2.307 | Yes | filled |
| H1 | development | 2020-09 | +0.375 | -0.028 | +0.403 | -0.125 | -0.932 | Yes | filled |
| H1 | development | 2020-12 | -0.375 | +0.492 | -0.867 | -0.875 | -1.745 | Yes | filled |
| H1 | validation | 2021-03 | -0.500 | -0.906 | +0.406 | +0.625 | -0.245 | Yes | filled |
| H1 | validation | 2021-06 | +0.500 | -0.133 | +0.633 | +0.375 | -0.432 | Yes | filled |
| H1 | validation | 2021-09 | +0.000 | +0.113 | -0.113 | +0.000 | -0.807 | Yes | filled |
| H1 | validation | 2021-12 | -0.250 | +0.032 | -0.282 | -0.125 | -0.995 | Yes | filled |
| H1 | validation | 2022-03 | -0.250 | -0.477 | +0.227 | +0.375 | -0.432 | Yes | filled |
| H1 | validation | 2022-06 | +0.375 | -6.187 | +6.562 | +4.375 | +3.568 | Yes | filled |
| H1 | validation | 2022-09 | -11.875 | -16.872 | +4.997 | +4.375 | +3.505 | Yes | filled |
| H1 | validation | 2022-12 | +5.125 | — | — | +0.000 | -0.870 | Yes | filled |
| S1 | development | 2018-05 | — | — | — | — | — | Yes | outside sample or insufficient listed lead |
| S1 | development | 2018-06 | — | — | — | — | — | Yes | outside sample or insufficient listed lead |
| S1 | development | 2018-07 | +4.625 | +3.976 | +0.649 | +1.000 | +0.193 | Yes | filled |
| S1 | development | 2018-08 | -1.750 | -3.647 | +1.897 | +1.125 | +0.255 | Yes | filled |
| S1 | development | 2018-09 | -7.375 | -6.690 | -0.685 | -0.250 | -1.120 | Yes | filled |
| S1 | development | 2018-10 | +10.000 | +8.059 | +1.941 | +2.500 | +1.630 | Yes | filled |
| S1 | development | 2018-11 | -2.625 | -4.041 | +1.416 | -0.125 | -0.995 | Yes | filled |
| S1 | development | 2018-12 | +0.000 | -0.504 | +0.504 | -1.750 | -2.557 | Yes | filled |
| S1 | development | 2019-01 | +4.500 | +9.812 | -5.312 | -3.375 | -4.182 | Yes | filled |
| S1 | development | 2019-02 | -3.875 | -4.301 | +0.426 | +2.375 | +1.568 | Yes | filled |
| S1 | development | 2019-03 | +2.500 | -1.179 | +3.679 | -0.500 | -1.370 | Yes | filled |
| S1 | development | 2019-04 | -0.875 | +5.174 | -6.049 | -4.750 | -5.557 | Yes | filled |
| S1 | development | 2019-05 | -1.250 | -2.316 | +1.066 | +3.750 | +2.880 | Yes | filled |
| S1 | development | 2019-06 | +2.250 | -3.106 | +5.356 | +2.000 | +1.130 | Yes | filled |
| S1 | development | 2019-07 | +3.250 | +18.513 | -15.263 | -11.375 | -12.182 | Yes | filled |
| S1 | development | 2019-08 | -12.375 | -19.216 | +6.841 | +0.750 | -0.120 | Yes | filled |
| S1 | development | 2019-09 | +5.250 | +19.883 | -14.633 | -12.750 | -13.557 | Yes | filled |
| S1 | development | 2019-10 | -2.500 | -2.515 | +0.015 | +1.750 | +0.943 | Yes | filled |
| S1 | development | 2019-11 | -6.375 | -12.757 | +6.382 | +10.750 | +9.880 | Yes | filled |
| S1 | development | 2019-12 | +3.750 | -1.444 | +5.194 | +5.500 | +4.693 | Yes | filled |
| S1 | development | 2020-01 | +3.000 | -1.971 | +4.971 | +5.375 | +4.505 | Yes | filled |
| S1 | development | 2020-02 | +1.000 | +49.796 | -48.796 | -12.000 | -12.870 | Yes | filled |
| S1 | development | 2020-03 | -0.250 | -17.324 | +17.074 | +18.125 | +17.255 | Yes | filled |
| S1 | development | 2020-04 | -4.625 | -31.841 | +27.216 | +26.000 | +25.193 | Yes | filled |
| S1 | development | 2020-05 | +0.375 | -0.320 | +0.695 | +0.125 | -0.745 | Yes | filled |
| S1 | development | 2020-06 | +0.500 | +0.320 | +0.180 | -1.500 | -2.307 | Yes | filled |
| S1 | development | 2020-07 | +0.000 | +2.388 | -2.388 | -2.750 | -3.620 | Yes | filled |
| S1 | development | 2020-08 | -0.500 | -1.107 | +0.607 | +0.125 | -0.682 | Yes | filled |
| S1 | development | 2020-09 | +0.375 | -0.028 | +0.403 | -0.125 | -0.932 | Yes | filled |
| S1 | development | 2020-10 | +0.375 | +0.240 | +0.135 | -0.125 | -0.995 | Yes | filled |
| S1 | development | 2020-11 | -0.750 | — | — | -1.125 | -1.932 | Yes | filled |
| S1 | development | 2020-12 | -0.375 | — | — | -0.875 | -1.745 | Yes | filled |
| S2 | development | 2018-12 | +0.000 | -0.504 | +0.504 | -1.750 | -2.557 | Yes | filled |
| S2 | development | 2019-12 | +3.750 | -1.444 | +5.194 | +5.500 | +4.693 | Yes | filled |
| S2 | development | 2020-12 | -0.375 | — | — | -0.875 | -1.745 | Yes | filled |

## Doubts

- The test has few independent quarter-ends and three delivery months per premium. FOMC statements can affect all three months. A calendar flag alone cannot separate the funding effect from changes in expected policy.
- The earlier wing expires a month before the body. The surviving position then has outright rate exposure. The later wing closes before its reference month fixes. Premium and marked P&L measure different outcomes.
- The 15:00 and shortened-session settlements are fill proxies. Historical three-leg executable quotes, market impact and available size were unmeasured. Daily expiry marks may differ from the later official cash settlement.

## Reproduction

Use the shared read-only data tree as `USTALPHA_DATA_DIR`. Run `uv run --locked python research/signals/L0/codex/b27/run_b27.py`.

![H1 cumulative gross from entry in scheduled sessions](turn1_impulse.png)

Bands span one event standard error on either side of the mean. Each path stays flat after its last liquidation.
