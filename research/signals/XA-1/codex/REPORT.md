# XA-1 · Cross-asset lead–lag

## Round 2

**Reject XA-1 at USD 3,000 DV01 per order.** The development pick was **GC → ZF** with a 15-minute lookback, a 15-minute hold, and `|z| ≥ 4`. It cleared the development threshold with desk-net daily Newey–West t of **2.53** and earned **+$132 per day**. It lost **$152 per day** in validation, so it failed the joint holdout gate. The best development desk-net annual Sharpe across the 18 candidates was **0.87**, below the desk’s 2–3 target. The frozen rule’s validation Sharpe was **−0.79**. The scored sample ends in 2022. [Amendment 1](../README.md#amendment-1-2026-12-02-round-2) · [Round-two results](results.json)

### Declaration and execution

The round-one review expected rejection because the registered gain per trade would need to roughly double to pay the desk round trip. I declared 18 candidates in code and wrote the list to `results.json` before scoring. The grid pairs 6J, GC, and 6E with ZF and UB, fixes the lookback at 15 minutes, and tests three combinations of hold and absolute z threshold `(15, 3)`, `(15, 4)`, and `(30, 3)` for each pair. I ranked the 18 development results by desk-net daily Newey–West t, then froze the pick before scoring validation and running its two execution checks. [Round-one review](../review_r1.md) · [Declaration and runner](round2.py) · [Trial ledger](trials.csv)

The rule buys or sells ZF in the direction of the gap between the move implied by GC and ZF’s own move. The slope and gap scale use prior-session histories, with 20 regular sessions and a minimum of ten observed sessions for each calculation. Eligible sessions without fills contribute zero to daily P&L. Orders enter at the open of the minute that starts as the signal minute closes, and the position exits at the open 15 minutes later, or at the last same-session close strictly before the deadline if that open is missing. The 15:00 New York cutoff applies to every exit. On scheduled FOMC statement dates, the 13:59–14:55 blackout applies to the decision clocks used for fitting and trading and to delayed entry clocks. The provisional run used the round-one blackout. After locating the OFI-1 review in local Git history, I reapplied C1 to the same declared grid and reran selection on development. The results below use the corrected schedule. [OFI-1 timing and stress definitions](../../OFI-1/README.md) · [Convention revision recorded in the results](results.json)

### Economics and execution checks

The desk series charges the actual desk model at the decision size. Stress charges one dated tick plus USD 2.50 per contract round trip. The one-minute delay moves both the entry and the exit one minute later, preserving the hold. The exact-exit check reproduces the base results because every exit used its scheduled minute open. [Execution and cost implementation](study.py) · [Window metrics and diagnostics](results.json)

| Entry | Window | Basis | Sessions | Trades | Trades/day | Net bp/trade | Net bp/day | USD/day | NW t | Annual Sharpe |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Base | Development | Desk | 2,142 | 747 | 0.349 | +0.1263 | +0.0440 | +132 | +2.53 | +0.87 |
| Base | Development | Stress | 2,142 | 747 | 0.349 | −0.0441 | −0.0154 | −46 | −0.89 | −0.31 |
| Base | Validation | Desk | 1,001 | 413 | 0.413 | −0.1229 | −0.0507 | −152 | −1.56 | −0.79 |
| Base | Validation | Stress | 1,001 | 413 | 0.413 | −0.2937 | −0.1212 | −364 | −3.38 | −1.76 |
| One minute later | Development | Desk | 2,142 | 748 | 0.349 | +0.0820 | +0.0286 | +86 | +1.76 | +0.61 |
| One minute later | Development | Stress | 2,142 | 748 | 0.349 | −0.0884 | −0.0309 | −93 | −1.91 | −0.66 |
| One minute later | Validation | Desk | 1,001 | 412 | 0.412 | −0.1539 | −0.0633 | −190 | −2.10 | −1.07 |
| One minute later | Validation | Stress | 1,001 | 412 | 0.412 | −0.3247 | −0.1336 | −401 | −3.99 | −2.09 |

The gross mean was +0.1659 bp per trade in development and −0.0832 in validation. On the original fills, about 21% of development gross came in the first minute. The balance remained positive in development and reversed in validation. The split uses the same entry price for both parts and exact one-minute opens for every fill. [Paired gross marks on the original trades](results.json)

| Window | First minute gross bp/trade | First minute gross bp/day | Remaining gross bp/trade | Remaining gross bp/day |
|---|---:|---:|---:|---:|
| Development | +0.0348 | +0.0121 | +0.1311 | +0.0457 |
| Validation | +0.0144 | +0.0059 | −0.0976 | −0.0403 |

### Concentration and annual results

| Window | Basis | Median USD/day | 5% winsorized USD/day | Largest absolute day, USD | USD/day excluding that day | Top five share of absolute P&L | Leave-one-out NW t |
|---|---|---:|---:|---|---:|---:|---|
| Development | Desk | 0 | +90 | 2010-11-10 (+29,687) | +118 | 6.4% | +2.35 to +2.77 |
| Development | Stress | 0 | −48 | 2010-11-10 (+27,163) | −59 | 6.7% | −1.19 to −0.67 |
| Validation | Desk | 0 | −59 | 2021-02-25 (−43,099) | −109 | 15.7% | −1.92 to −1.19 |
| Validation | Stress | 0 | −247 | 2021-02-25 (−50,401) | −314 | 16.3% | −3.74 to −3.17 |

The nominal 95% HAC intervals for desk net are [0.0099, 0.0782] bp/day in development and [−0.1146, 0.0132] in validation. The development t can fall below 2.5 when a single session is removed. Every validation year lost at desk cost, and removing validation’s largest loss still leaves a negative mean. [Concentration and confidence intervals](results.json)

| Window | Year | Sessions | Trades | Trades/day | Desk bp/day | Desk USD/day | Desk Sharpe | Stress bp/day | Stress USD/day | Stress Sharpe |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Development | 2010, partial | 143 | 59 | 0.413 | +0.1277 | +383 | +1.58 | +0.0577 | +173 | +0.74 |
| Development | 2011 | 251 | 84 | 0.335 | +0.1474 | +442 | +2.63 | +0.0904 | +271 | +1.69 |
| Development | 2012 | 249 | 87 | 0.349 | −0.0032 | −10 | −0.07 | −0.0603 | −181 | −1.23 |
| Development | 2013 | 250 | 94 | 0.376 | −0.0512 | −154 | −1.09 | −0.1137 | −341 | −2.29 |
| Development | 2014 | 249 | 88 | 0.353 | +0.0409 | +123 | +0.81 | −0.0193 | −58 | −0.42 |
| Development | 2015 | 250 | 81 | 0.324 | +0.0367 | +110 | +0.86 | −0.0184 | −55 | −0.43 |
| Development | 2016 | 251 | 98 | 0.390 | +0.1217 | +365 | +2.18 | +0.0557 | +167 | +1.04 |
| Development | 2017 | 250 | 72 | 0.288 | +0.0334 | +100 | +1.11 | −0.0167 | −50 | −0.61 |
| Development | 2018 | 249 | 84 | 0.337 | −0.0225 | −67 | −0.50 | −0.0837 | −251 | −1.68 |
| Validation | 2019 | 250 | 97 | 0.388 | −0.0066 | −20 | −0.15 | −0.0743 | −223 | −1.63 |
| Validation | 2020 | 250 | 93 | 0.372 | −0.0652 | −196 | −1.40 | −0.1258 | −377 | −2.33 |
| Validation | 2021 | 251 | 124 | 0.494 | −0.1127 | −338 | −1.46 | −0.1936 | −581 | −2.25 |
| Validation | 2022 | 250 | 99 | 0.396 | −0.0180 | −54 | −0.22 | −0.0907 | −272 | −1.11 |

At a 15-minute hold, tightening the GC → ZF threshold from 3 to 4 reduced development activity from 0.923 to 0.349 trades per day and raised desk t from 2.07 to 2.53. At threshold 3, extending the hold to 30 minutes lowered t to 1.01. Seventeen of 18 candidates were desk-positive in development and all 18 lost under stress. The winner’s one-sided Holm p was 0.103 across 18 candidates and 1.000 across all 4,180 hypotheses from both rounds. Its deflated Sharpe probability was approximately 1.3 × 10⁻²⁶⁸ across 4,171 strategy trials, including the execution checks. These results give no basis for advancing XA-1 to the holdout or expecting a desk Sharpe of 2–3. [Development grid and inference](results.json)

To reproduce, run `uv run --locked python research/signals/XA-1/codex/round2.py` with the XA-1 extract configured. The runner checks the single-leader feature with `assert_causal`, tests both holds and the delayed entry on synthetic minute boundaries, and verifies that appending validation reproduces the exact development fills and P&L for the pick and both execution checks. The bar opens proxy for executable prices and provide no order-book depth. [Reproduction and checks](round2.py)

## Round 1

**Reject the registered ES → ZN rule.** At USD 3,000 DV01 per order, H1 lost **$687 per session in development** and **$977 in validation** after desk costs. No registered family cell earned a positive desk-net mean in both windows. The development-selected exploratory rule reached **+$420 per session and a 1.04 annual Sharpe**, then fell to **−$463 and −0.92** in validation. [Pre-registration](../README.md) · [Full results](results.json)

### 1. Implementation and conventions

- At each one-minute decision from 08:35 through 14:55 New York time, the five-minute return uses the exact closes of bars starting at `t−1` and `t−6`. Returns are simple price changes in bps. The ZN return is divided by its fixed duration, so positive yield bp means a price gain for a long. The daily OLS fits an intercept and slope to the preceding 20 regular sessions at non-overlapping five-minute clocks anchored at 08:35. It requires paired observations on at least ten sessions. Only the slope enters the implied return. [Study code](study.py)
- I divided the uncentered gap by the pooled sample SD of gaps at all allowed clocks in the previous 20 sessions, with each past gap using its own then-known beta. I required ten sessions with finite gaps for this SD because the brief specifies the lookback and leaves the warm-up open. Sensitivities require gaps on all 20 sessions or apply the current beta to the historical returns when computing the SD. Missing feature endpoints suppress the decision. A separate sensitivity permits a close up to one minute older at either endpoint.
- I used the scheduled FOMC dates for the 13:59–14:30 decision blackout and the realized dates for the FOMC conditioner, following C2. The fixed blackout excludes new entries on those clocks and allows existing positions to reach their scheduled exits. The 08:30 cohort uses the repository BLS release calendar. Volatility is ES's prior-20-session SD at the non-overlapping five-minute clocks, compared with its expanding median through the previous session. I assigned the 10:30 and 13:30 boundaries to the later band. [C2–C4](../../SEAS-1/review_r1.md) · [FOMC calendar](../../../../configs/calendars/fomc_events.csv) · [BLS calendar](../../../../configs/events/us_bls_0830_2009_2026.csv)
- At `|z| ≥ 2`, H1 submits in the direction of the gap while flat. It enters at the open of the bar starting at `t` and exits at the open at `t+5`, or the last same-contract close strictly before `t+5` if the exit bar is absent. A missing entry bar leaves the order unfilled. A new ticket can enter at the preceding ticket's exit clock. All horizons must finish by 15:00. I used the prior-volume front or its second on or after first notice, approximated by the last business day before the delivery month under the repo's prior study convention. [Roll builder](../../../../src/ustalpha/data/reference.py) · [Prior convention](../../SEAS-1/codex/REPORT.md)
- Desk net includes two all-in orders per traded leg. The stress substitutes one dated tick plus $2.50 per contract per round trip. I used continuous DV01 with USD 3,000 per order, including each leg of a basket. The prescribed fly has USD 6,000 DV01 on the belly and USD 3,000 on each wing. Structure P&L in bp is total USD P&L divided by USD 3,000 reference DV01. For strength sizing I varied the probability of admitting a full ticket as `|z|` increased, which preserves the fixed order size. [Study code](study.py)
- Daily results include zero on eligible sessions without fills, including calibration days. Paired differences use common sessions with both scores available. Development ends in 2018 and validation covers 2019–2022. The code locks the exploratory choice on the development prefix before evaluating it on validation. Inference uses daily Newey–West t with Bartlett weights and lag `floor(4(n/100)^(2/9))`, and annual Sharpe uses √252. The same rule and fills are used for gross, desk and stress results within each window. [Timestamp and inference checks](study.py)

### 2. Registered H1 results and kill criteria

Development has 2,142 eligible sessions, 2,047 with fills, and 17,059 trades, or 7.96 trades per eligible session. Validation has 1,001 eligible sessions, 963 with fills, and 8,763 trades, or 8.75 per session.

| Window | P&L basis | Yield bp/trade | Yield bp/day | USD/day | NW t | Annual Sharpe | Winning trades |
|---|---|---:|---:|---:|---:|---:|---:|
| Development | Gross | +0.02559 | +0.20381 | +611 | +5.71 | +2.00 | 43.63% |
| Development | Desk | −0.02875 | −0.22896 | −687 | −6.18 | −2.20 | 43.63% |
| Development | Stress | −0.20195 | −1.60834 | −4,825 | −27.82 | −12.05 | 27.20% |
| Validation | Gross | +0.01713 | +0.14999 | +450 | +1.90 | +1.08 | 43.42% |
| Validation | Desk | −0.03721 | −0.32572 | −977 | −4.29 | −2.34 | 43.42% |
| Validation | Stress | −0.20651 | −1.80788 | −5,424 | −17.95 | −10.99 | 27.25% |

| Window | Basis | Median USD/day | 5% winsorized USD/day | Largest absolute day, USD | USD/day without that day | Top five share of absolute P&L | Leave-one-out NW t |
|---|---|---:|---:|---|---:|---:|---|
| Development | Gross | +555 | +584 | 2011-08-11 (+37,962) | +594 | 2.3% | +5.61 to +5.87 |
| Development | Desk | −234 | −674 | 2014-10-15 (−34,783) | −671 | 2.3% | −6.43 to −5.94 |
| Development | Stress | −3,287 | −4,626 | 2014-10-15 (−64,128) | −4,797 | 2.1% | −28.24 to −27.50 |
| Validation | Gross | +2 | +387 | 2020-03-03 (+92,241) | +358 | 6.7% | +1.69 to +2.04 |
| Validation | Desk | −399 | −1,006 | 2020-03-03 (+85,557) | −1,064 | 6.3% | −5.23 to −4.09 |
| Validation | Stress | −3,788 | −5,311 | 2020-03-03 (+66,129) | −5,495 | 3.8% | −18.42 to −17.60 |

Development fails both the positive-mean and NW t ≥ 2.0 requirements. Validation fails the positive-mean requirement. The 95% HAC intervals for desk USD/day are [−905, −469] and [−1,424, −530]. The holdout gate is ineligible. Its registered pass requires positive daily net and t ≥ 1.5 for `validated`, with `watch` for a positive mean below that t. [Results and kill criteria](results.json) · [Pre-registration](../README.md)

| H1 sensitivity | Development desk USD/day | Development stress USD/day | Validation desk USD/day | Validation stress USD/day |
|---|---:|---:|---:|---:|
| Exact exit open, with fallback fills removed after simulating inventory | −690 | −4,825 | −975 | −5,420 |
| Entry and exit delayed one minute | −1,082 | −5,211 | −1,396 | −5,833 |
| Feature closes allowed one minute older | −706 | −4,866 | −982 | −5,440 |
| Current beta used to compute the historical SD | −708 | −4,947 | −1,039 | −5,575 |
| All 20 prior sessions must have observed gaps | −681 | −4,669 | −977 | −5,424 |

| Window | Year | H1 trades | Gross USD/day | Desk USD/day | Stress USD/day | Desk Sharpe |
|---|---|---:|---:|---:|---:|---:|
| Development | 2010, partial | 1,118 | +1,414 | +140 | −4,013 | +0.43 |
| Development | 2011 | 1,916 | +978 | −266 | −4,292 | −0.63 |
| Development | 2012 | 1,972 | +593 | −698 | −4,566 | −2.45 |
| Development | 2013 | 1,983 | +742 | −551 | −4,573 | −1.75 |
| Development | 2014 | 1,787 | +621 | −549 | −4,322 | −1.80 |
| Development | 2015 | 1,897 | +302 | −935 | −4,831 | −2.84 |
| Development | 2016 | 2,050 | −404 | −1,735 | −5,836 | −5.72 |
| Development | 2017 | 2,040 | +1,099 | −231 | −4,520 | −0.98 |
| Development | 2018 | 2,296 | +503 | −1,000 | −6,125 | −4.25 |
| Validation | 2019 | 1,994 | +455 | −845 | −4,993 | −2.83 |
| Validation | 2020 | 2,277 | +1,167 | −318 | −4,569 | −0.70 |
| Validation | 2021 | 2,253 | +693 | −771 | −5,123 | −2.65 |
| Validation | 2022 | 2,239 | −515 | −1,975 | −7,010 | −3.54 |

### 3. Reversal, placebo and prior evidence

The β = 0 rule refits the trailing SD for pure ZN reversal. The placebo replaces the live ES move with the same-clock move from one randomly selected session among the previous 20, using one seeded draw per session. The placebo retains today's genuine beta, uses the trailing SD of its own historical gaps and still fades ZN's current move. [Control specifications](results.json)

Each P&L column reports USD/day, NW t and annual Sharpe in that order.

| Control | Window | Trades | Trades/day | Gross | Desk | Stress |
|---|---|---:|---:|---|---|---|
| ZN reversal | Development | 17,045 | 7.96 | +553 / +5.16 / +1.75 | −744 / −6.76 / −2.29 | −4,883 / −26.71 / −11.30 |
| ZN reversal | Validation | 8,906 | 8.90 | +285 / +1.49 / +0.76 | −1,165 / −5.95 / −3.04 | −5,671 / −18.04 / −11.48 |
| Earlier-day ES | Development | 17,963 | 8.39 | +382 / +3.54 / +1.25 | −985 / −8.80 / −3.15 | −5,345 / −29.50 / −13.03 |
| Earlier-day ES | Validation | 8,870 | 8.86 | +179 / +0.93 / +0.48 | −1,266 / −6.66 / −3.39 | −5,766 / −19.51 / −12.28 |

| Control | Window | Desk median USD/day | 5% winsorized USD/day | Largest absolute day, USD | USD/day without that day | Leave-one-out NW t |
|---|---|---:|---:|---|---:|---|
| ZN reversal | Development | −163 | −666 | 2014-10-15 (−57,512) | −718 | −7.02 to −6.50 |
| ZN reversal | Validation | −460 | −1,099 | 2022-06-24 (+49,914) | −1,216 | −6.34 to −5.62 |
| Earlier-day ES | Development | −489 | −939 | 2014-10-15 (−52,335) | −961 | −9.16 to −8.64 |
| Earlier-day ES | Validation | −648 | −1,217 | 2022-10-13 (−42,188) | −1,225 | −6.91 to −6.37 |

| Paired desk difference | Window | Common sessions | USD/day | 95% HAC interval, USD/day | NW t | Two-sided p |
|---|---|---:|---:|---|---:|---:|
| H1 minus ZN reversal | Development | 2,116 | +65 | [−81, +210] | +0.87 | 0.384 |
| H1 minus ZN reversal | Validation | 1,001 | +188 | [−137, +513] | +1.14 | 0.256 |
| H1 minus earlier-day ES | Development | 2,110 | +295 | [+122, +469] | +3.34 | 0.00084 |
| H1 minus earlier-day ES | Validation | 1,001 | +289 | [−41, +619] | +1.72 | 0.086 |

The development placebo contrast is nominally significant and its study-wide Holm p is 1.000. Pure ZN reversal earned most of H1's gross P&L. The same-session ES move improved the point estimate over reversal, with considerable uncertainty in both windows. [Paired estimates and concentration](results.json) · [Adjusted trial p-values](trials.csv)

Dobrev and Schaumburg found E-mini S&P 500 futures leading 10-year cash Treasuries at roughly five milliseconds. That market and clock differ from ZN at one to 15 minutes. The costs and weak incremental estimates here are consistent with rapid price discovery. Kurov et al. studied drift *before* some macro releases. For the 08:30 releases this study's earliest order is five minutes after the announcement, so that evidence concerns a different part of the price adjustment. [Dobrev and Schaumburg, 2015](https://libertystreeteconomics.newyorkfed.org/2015/08/high-frequency-cross-market-trading-in-us-treasury-markets/) · [Kurov et al., 2019](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2637528)

The pre-registration labels the Hu, Jin and Pan citation unverified. In this extract the trailing ES–ZN price beta was positive on 0 of 250 sessions in 2020, 90 of 251 in 2021 and 166 of 250 in 2022. The regime moved in the expected direction. The positive-minus-negative beta conditioner flipped from +0.199 bp/day in development to −0.242 in validation, and both confidence intervals include zero. [Beta counts and regime estimates](results.json)

### 4. Registered family, conditioners and desk view

The 324 strategy cells cover six leaders, three targets, three lookbacks, three holds and two thresholds. Holm combines their one-sided development tests with six two-sided conditioner contrasts. **Zero of 330 tests pass at 5%.** All adjusted p-values are 1.000. Development has 319 gross-positive cells and ten desk-positive cells. Validation has 271 gross-positive cells and three desk-positive cells. Zero cells have a positive desk-net mean in both windows, so the decision-size desk view is empty. The one-minute lookback produced zero desk-positive cells in either window, and all 324 cells lost under stress in both windows. [Family and desk view](results.json)

The best registered development Sharpe came from **6J → ZF**, with a 15-minute lookback, 15-minute hold and `|z| ≥ 2.5`. Its development family deflated Sharpe probability is approximately 9.0 × 10⁻²¹² using 324 strategy trials. Each P&L column reports USD/day, NW t and annual Sharpe.

| Window | Trades | Trades/day | Gross | Desk | Stress |
|---|---:|---:|---|---|---|
| Development | 4,286 | 2.00 | +369 / +4.02 / +1.48 | +131 / +1.44 / +0.52 | −893 / −8.75 / −3.33 |
| Validation | 2,029 | 2.03 | −27 / −0.16 / −0.07 | −268 / −1.56 / −0.71 | −1,309 / −6.81 / −3.29 |

Its desk median was zero in both windows. The 5% winsorized means were +$92 and −$209 per day. The largest absolute days were 2011-08-05 (+$34,095) and 2020-03-03 (−$57,994). Removing those days leaves +$115 and −$210 per day, with leave-one-out t ranges of [1.30, 1.64] and [−1.92, −1.30]. [Family concentration](results.json)

| H1 conditioner, left minus right | Unit | Development difference | Development p | Holm p | Validation difference | Validation p |
|---|---|---:|---:|---:|---:|---:|
| Positive beta − negative beta | bp/day | +0.1990 | 0.173 | 1.000 | −0.2423 | 0.193 |
| 08:30 BLS release − other days | bp/day | −0.0450 | 0.683 | 1.000 | −0.2029 | 0.287 |
| Realized FOMC − other days | bp/day | −0.2817 | 0.372 | 1.000 | −0.3970 | 0.659 |
| Morning − midday | bp/trade | −0.0080 | 0.358 | 1.000 | −0.0200 | 0.125 |
| Late − midday | bp/trade | +0.0043 | 0.765 | 1.000 | −0.0398 | 0.175 |
| High − low trailing ES volatility | bp/day | −0.0191 | 0.823 | 1.000 | −0.0386 | 0.765 |

Calendar and regime comparisons use cohort means per eligible session. Time-of-day tests assign each trade to its entry band and compare means per trade with day-level HAC. Each comparison preserves gaps between cohort days in the daily inference series. [Cohort counts, gross and stress](results.json)

### 5. Data and execution audit

- The extract starts in June 2010 and contains 3,237 session records. The regular-session and 14:59 ZN-bar requirements exclude one nonregular day and 93 shorter or interrupted sessions. The 3,143 eligible session rows run from 2010-06-08 to 2022-12-30. Eligibility uses the extract's observed session coverage, which is retrospective for an unexpected early interruption. The builder seeds each leader's first contract choice with same-day volume, so I excluded the initial leader date. Input checks enforce monotonic UTC minute-start timestamps, unique used contract/minute keys and no trade bars dated from 2023 onward. [Extract builder](../../../../scripts/study_extract_xa1.py) · [Coverage audit](results.json)
- ES and ZN have exact bars at 99.71% and 99.73% of decision clocks across eligible sessions. ZT, TN and UB have lower coverage at 90.49%, 94.74% and 96.80%. Six eligible sessions have no ES bars in the grid. H1 has scores on 2,116 development sessions and all validation sessions. The correct TN product starts on 2016-01-12. The first-notice rule routed ZN to the second contract on 29 dates. The 2014-10-03 outage is absent from the regular calendar even though the vendor flagged it available. [Data quality registry](../../../../configs/data_quality.csv) · [Coverage by root](results.json)
- The MDP 2 bars through 2015-11-19 may include spread-leg prints. H1 lost $511/day at desk cost in that part of development and $997/day in the subsequent development sessions. Dropping the eight vendor-degraded days in each window leaves desk means of −$689 and −$980 per day. H1 had ten exit fallbacks in development and four in validation. Removing these barely changes either result. The largest absolute validation day was 2020-03-03, when an unscheduled 10:00 FOMC release fell outside the afternoon blackout. [Feed-era and execution sensitivities](results.json) · [FOMC calendar](../../../../configs/calendars/fomc_events.csv)
- The one-minute trade bars lack executable quotes, contemporaneous depth and the ordering of first trades across legs. The next open and last-close fallback are execution proxies, especially for simultaneous basket fills. A one-minute order delay worsens H1, and the stress loses substantially even with the registered fill proxies. The fixed-duration conversion and continuous DV01 also approximate actual trade sizing. [Desk stress and delay results](results.json)
- Synthetic checks cover returns ending before the decision, exit-open and pre-deadline fallback boundaries, inventory, and the trailing beta and scale. The repository causality test covers the scoring modes. Corrupting and separately removing the opens and closes in every panel from three real decision clocks onward preserves all three H1 decisions, including two nonzero orders. Appending validation leaves every development H1 and winner fill and P&L mark identical. [Executable self-checks](study.py) · [Tested clocks](results.json)

### 6. Exploratory limits and follow-up

**EXPLORATORY.** The search maximizes development desk-net annual Sharpe with at least 100 filled development sessions. Ties use development USD/day and then rule ID. The same winner also maximizes development USD/day among those eligible. The breadth grid includes all six outright Treasury roots, a ZF/ZN/UB level basket, a ZF/UB slope and a ZF/ZN/UB fly. Multivariate leaders use a joint trailing OLS with an intercept. Leader-only scores use the implied move. Aligned gaps also require agreement with the implied move and an implied-move absolute z of at least one. [Search declaration](study.py)

| Grid | Tested dimensions | New rules |
|---|---|---:|
| Breadth | Six single leaders and three combinations, nine targets, 5-/15-minute lookbacks, 5-/15-/30-/60-minute holds, 1.5/2.5 thresholds, gap and leader-only scores | 2,448 |
| Regime, events and strength | Four leader sets, three targets, 5-/15-minute lookbacks, 5-/15-/30-minute holds, threshold 2, gap and leader-only, two beta signs, three calendar gates and strength-based admission | 864 |
| Leader agreement | Seven leader choices, four targets, 1-/5-/15-minute lookbacks, 5-/15-/30-minute holds, 2/3.5 thresholds | 504 |
| Total | Breadth overlaps 144 registered cells, counted once | **3,816** |

Of these, 3,645 met the minimum of 100 traded sessions. The 48 zero-fill rules paired entry after 14:30 with a 30-minute hold ending past 15:00. The round-one ledger has 4,151 distinct strategies including H1, both controls, five H1 sensitivities and three winner diagnostics. The historical mixed-size fly outcomes are in `desk_view_private.json`. Nine two-sided contrasts bring round-one Holm to 4,160 hypotheses, with zero adjusted rejections. Deflated Sharpe uses the empirical variance over 4,103 finite development Sharpes and counts all 4,151 attempted strategy variants. The H1 probability is effectively zero and the winner's is about 1.6 × 10⁻²⁷³. This is the nominal Bailey–López de Prado calculation. It uses daily return moments, and the strategy trials share data and are correlated. [Deflated Sharpe methodology](https://doi.org/10.3905/jpm.2014.40.5.094) · [Complete trial ledger](trials.csv)

**Frozen winner.** Joint ES, CL and 6J imply the 15-minute move of an equal-DV01 ZF/ZN/UB level basket. Enter all three legs in the direction of the gap at `|z| ≥ 2`, holding 30 minutes. Admit orders from 08:35 through 10:29 on 08:30 BLS release days, with one basket position at a time. It traded on 363 development dates and 181 validation dates. Its desk-net 95% HAC interval is [+157, +682] USD/day in development and [−940, +14] in validation. [Winner specification, metrics and annual results](results.json)

| Window | Trades | Trades/day | Basis | Yield bp/trade | Yield bp/day | USD/day | NW t | Annual Sharpe |
|---|---:|---:|---|---:|---:|---:|---:|---:|
| Development | 762 | 0.36 | Gross | +0.53477 | +0.19024 | +571 | +4.22 | +1.40 |
| Development | 762 | 0.36 | Desk | +0.39323 | +0.13989 | +420 | +3.14 | +1.04 |
| Development | 762 | 0.36 | Stress | −0.02140 | −0.00761 | −23 | −0.17 | −0.06 |
| Validation | 416 | 0.42 | Gross | −0.22995 | −0.09556 | −287 | −1.19 | −0.57 |
| Validation | 416 | 0.42 | Desk | −0.37149 | −0.15438 | −463 | −1.90 | −0.92 |
| Validation | 416 | 0.42 | Stress | −0.76715 | −0.31882 | −956 | −3.75 | −1.84 |

| Window | Basis | Median USD/day | 5% winsorized USD/day | Largest absolute day, USD | USD/day without that day | Top five share of absolute P&L | Leave-one-out NW t |
|---|---|---:|---:|---|---:|---:|---|
| Development | Gross | 0 | +440 | 2015-12-04 (+83,850) | +532 | 6.6% | +4.03 to +4.39 |
| Development | Desk | 0 | +326 | 2015-12-04 (+82,152) | +381 | 6.5% | +2.94 to +3.30 |
| Development | Stress | 0 | −74 | 2015-12-04 (+77,160) | −59 | 6.3% | −0.46 to −0.01 |
| Validation | Gross | 0 | −201 | 2022-07-13 (−90,339) | −197 | 12.4% | −1.45 to −0.82 |
| Validation | Desk | 0 | −348 | 2022-07-13 (−92,038) | −372 | 12.3% | −2.17 to −1.53 |
| Validation | Stress | 0 | −753 | 2022-07-13 (−97,399) | −860 | 12.2% | −4.02 to −3.41 |

At five- and 15-minute holds the winner's development desk Sharpe falls to 0.15 and 0.57. Restricting the same structure to neither scheduled FOMC nor 08:30 release days gives −$674/day. The same release-morning rule using the implied move alone gives −$296/day. The matched pure basket reversal gives +$231/day in development and −$116 in validation. The paired incremental P&L from the leaders is +$185/day and −$348/day, with two-sided p of 0.250 and 0.253. A one-minute delay changes the winner to +$363/day and −$430/day, and the exact-exit sensitivity gives +$414 and −$463/day. [One-parameter neighbors and winner diagnostics](results.json)

No eligible exploratory rule reached a desk Sharpe of 2 in development. The best development stress Sharpe was 0.17. I would retire this specification. A follow-up on news transmission would pre-register a specific release class and a narrow event clock, use synchronized quotes to distinguish price adjustment from bid–ask bounce, and compare against matched Treasury-only reversal on the same sessions and at executable marks. The incremental leader effect after costs is the quantity to confirm before any holdout evaluation.

### 7. In plain language

When stocks and Treasuries moved by unusually different amounts, Treasury prices often moved partway back. Fading Treasuries' own prior move produced much of the same gross gain. Trading roughly eight times a day cost more than that gain. A selective rule on economic-release mornings traded less often, but its best historical settings lost money in the next four years. The desk should reject XA-1.
