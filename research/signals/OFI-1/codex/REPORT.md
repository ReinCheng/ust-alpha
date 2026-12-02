# OFI-1 · Treasury futures trade-flow imbalance

## Round 2

**H1 still rejects. OFI-1b clears Amendment 1. Neither fade reaches the desk's Sharpe target of
2–3.** The delayed tick-rule ZF fade earned **+$113/day** in development (NW t 2.88, Sharpe 0.98)
and **+$56/day** in validation (t 0.90, Sharpe 0.43). The frozen true-flow ZF fade earned **+$19/day**
in calibration (t 0.15, Sharpe 0.16). Both lost money under one-tick stress. The historical and
true-flow forward holdouts remain sealed. [Amendment 1](../README.md#amendments),
[Round 1 review](../review_r1.md).

### Changes from Round 1

- **C1.** H1 blocks new entries from 13:59 through 14:55 ET on scheduled FOMC statement dates.
  It retains 14:31–14:55 decisions on other dates and retains the full pool of historical clocks
  for its threshold. OFI-1b and OFI-1F skip scheduled statement dates and stop decisions at 14:30
  on other dates, with exits due by 15:00. All daily statistics retain regular ZN sessions with
  zero fills, including embargo and warmup days. [Scheduled calendar](../../../../configs/calendars/fomc_events.csv).
- **C2.** H1 marks the next bar's open at the decision boundary `t`. The strip rules enter at
  `t+1m` and hold 10–30 minutes. Each delay comparison re-marks the primary rule's scheduled trades
  at the listed entry and fixes the primary exit. The gross split uses fills with both entry
  opens and the immediate open's denominator for both legs. The timing checks keep the primary
  trade schedule and omit a re-mark if the required open is absent or under the embargo.
- **C3.** The main trade and timing marks charge two desk orders at USD 3,000 DV01 or, for stress,
  one tick plus USD 2.50 per contract round trip. USD results multiply yield-bp P&L by 3,000.
  Sharpe annualizes the zero-inclusive daily series with √252. Newey–West uses Bartlett weights
  and lag `floor(4(T/100)^(2/9))`.
- **C4.** Each declared selection family gets one-sided Holm adjustment. H1 gets a four-window
  one-sided adjustment. Paired contrasts use two-sided Holm by P&L mark within each window and
  rule, with the H1 partial-flow slope in the desk family. The deflated Sharpe benchmark counts
  **5,718** trials and controls, including 5,666 from Round 1, 40 selection cells and 12 fixed
  rules and checks.
  The 5,705 finite trial Sharpes have cross-sectional daily Sharpe variance 0.18088 and an
  expected maximum daily Sharpe of 1.58288 under the zero-mean benchmark. The dispersion combines
  different windows and trading frequencies, so the study-wide screen is conservative for this
  sparse family. [Bailey and López de Prado (2014)](https://doi.org/10.3905/jpm.2014.40.5.094).
- **C5.** All Round 2 selections and public figures use USD 3,000 DV01 per order. The private
  desk file contains the size curves and maximum-P&L sizes for the frozen tapes. It also
  retains Round 1's split-order and tapered-size metrics. The public Round 1 ledger retains their
  trial IDs and the full Sharpe dispersion enters C4. [Trial ledger](trials.csv).

### H1 · ZN continuation

At each minute end from 08:35 to 14:55 ET, go with the sign of the preceding five minutes'
signed volume divided by classified volume when its magnitude reaches the causal 80th
percentile. Hold five minutes. Development net moved from −1.888 to −1.885 bp/day after applying
C1. Validation moved from −1.798 to −1.804. True-flow H1 net is −$453/day below the matched
tick-rule H1 series (paired t −1.13, two-sided p 0.258).

| Window | Days | Trades | Trades/day | Gross bp/trade | Desk bp/trade | Desk bp/day | Desk USD/day | NW t | Sharpe |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Development, tick | 2,142 | 60,879 | 28.42 | −0.0120 | −0.0663 | −1.8849 | −$5,655 | −40.78 | −15.34 |
| Validation, tick | 1,001 | 28,422 | 28.39 | −0.0092 | −0.0635 | −1.8041 | −$5,412 | −25.78 | −14.33 |
| Calibration, true | 248 | 6,537 | 26.36 | −0.0126 | −0.0669 | −1.7634 | −$5,290 | −13.37 | −14.53 |
| Calibration, tick | 248 | 6,685 | 26.96 | −0.0055 | −0.0598 | −1.6124 | −$4,837 | −12.74 | −13.29 |

| Window | Stress bp/trade | Stress bp/day | Stress USD/day | Stress NW t | Stress Sharpe |
|---|---:|---:|---:|---:|---:|
| Development, tick | −0.2395 | −6.8080 | −$20,424 | −78.79 | −38.51 |
| Validation, tick | −0.2334 | −6.6282 | −$19,885 | −46.55 | −36.15 |
| Calibration, true | −0.2754 | −7.2597 | −$21,779 | −23.11 | −34.25 |
| Calibration, tick | −0.2683 | −7.2332 | −$21,700 | −23.35 | −35.42 |

**Kill 1 triggered** on development mean and NW t. **Kill 2 triggered** on validation mean.
**Kill 3 is ineligible** after kills 1 and 2. **Kill 4 is pending** for the frozen OFI-1F
rule below. H1's positive-net strategy Holm p is 1.00 in all four windows, and its deflated
Sharpe probabilities round to zero. For both historical windows the price-sign and price-only
controls also lose at desk cost. The partial-flow slope after controlling for the prior move is
−0.00692 bp per unit of imbalance in development (Holm p 0.000058) and −0.00490 in validation
(Holm p 0.060). The incremental R² is below 0.00006 in both. [Per-window results](results.json).

### OFI-1b and OFI-1F · Declared strip fades

Sum buy minus sell volume over the ten completed minutes ending at each decision `t` for
each of ZT, ZF, ZN, ZB and UB. Divide each sum by its same-clock RMS over the preceding
20 regular ZN sessions. Each root needs positive classified volume in the current ten-minute
window and at least 10 valid historical sessions at that clock. Average the five standardized
flows with equal weights. When the average has absolute magnitude at or above the declared
cutoff and at least four root scores share its sign, fade the sign in the specified outright.
The optional price gate further requires that the target's prior five-minute price move share
the strip sign and reach its lagged absolute 90th percentile. That percentile pools the full
registered clocks of the preceding 20 sessions with at least 10 usable sessions. Price moves
use the latest same-contract closes strictly before the two measurement boundaries.

Allow decisions from 08:35 through 14:30 ET on non-FOMC dates. Submit at the open one minute
later and exit at the open after the specified hold, with the deadline no later than 15:00 ET.
Require an exact entry open. For a missing scheduled exit open, use the last same-contract close
strictly before the deadline. Take one position at a time and release its slot at the scheduled
exit. Select the dated front from prior-session volume and use the eligible second contract
when necessary under the first-notice rule. Validation carries the previous historical sessions
as feature history. Calibration starts its own history. [Study specification](../README.md),
[Roll reference](../../../../src/ustalpha/data/reference.py).

Both 20-cell lists were written to `results.json` before scoring. OFI-1b used only 2010–2018
tick-rule flow to choose. It required 100 trades and 60 active days to rank, preferred cells
meeting development NW t 2.5 when available, and maximized annualized desk Sharpe within that
set. OFI-1F ranked only the December 2025–November 2026 true-flow calibration year with 40
trades and 30 active days required. For both, higher NW t and then declaration order break
ties. Without a supported cell the rule would rank all estimable Sharpes. Only B04 was scored
in historical validation. [Variant registry and individual tests](results.json).

| Tick / true IDs | Target | Cutoff | Hold (min) | Price gate | Development tick t / Sharpe | Calibration true t / Sharpe |
|---|---|---:|---:|---|---:|---:|
| B01 / F01 | ZF | 2.5 | 10 | Off | 0.98 / 0.36 | −0.07 / −0.09 |
| B02 / F02 | ZF | 2.5 | 20 | Off | −0.16 / −0.06 | −0.02 / −0.02 |
| B03 / F03 | ZF | 2.5 | 30 | Off | −0.65 / −0.22 | −0.43 / −0.46 |
| **B04** / F04 | ZF | 3.0 | 10 | Off | **2.88 / 0.98** | 0.14 / 0.156 |
| B05 / F05 | ZF | 3.0 | 20 | Off | 1.51 / 0.54 | −0.13 / −0.14 |
| B06 / F06 | ZF | 3.0 | 30 | Off | 0.82 / 0.29 | −0.59 / −0.64 |
| B07 / F07 | ZF | 3.5 | 10 | Off | 2.26 / 0.76 | −0.27 / −0.29 |
| B08 / F08 | ZF | 3.5 | 20 | Off | 1.25 / 0.43 | −0.46 / −0.49 |
| B09 / F09 | ZF | 3.5 | 30 | Off | 1.09 / 0.38 | −0.59 / −0.67 |
| B10 / F10 | ZF | 2.5 | 10 | On | 1.26 / 0.44 | 0.00 / 0.00 |
| B11 / F11 | ZF | 2.5 | 20 | On | 0.06 / 0.02 | 0.02 / 0.02 |
| B12 / **F12** | ZF | 3.0 | 10 | On | 2.76 / 0.94 | **0.15 / 0.162** |
| B13 / F13 | ZF | 3.0 | 20 | On | 1.29 / 0.47 | −0.03 / −0.03 |
| B14 / F14 | ZN | 3.0 | 10 | Off | 1.73 / 0.58 | −0.49 / −0.54 |
| B15 / F15 | ZN | 3.0 | 20 | Off | 0.55 / 0.19 | −0.60 / −0.60 |
| B16 / F16 | ZB | 3.0 | 10 | Off | 1.76 / 0.59 | −0.14 / −0.17 |
| B17 / F17 | ZB | 3.0 | 20 | Off | 0.68 / 0.24 | −0.93 / −1.06 |
| B18 / F18 | UB | 3.0 | 10 | Off | 0.44 / 0.15 | −0.36 / −0.43 |
| B19 / F19 | UB | 3.0 | 20 | Off | −0.44 / −0.15 | −1.01 / −1.13 |
| B20 / F20 | ZF | 4.0 | 10 | Off | 2.38 / 0.78 | 0.69 / 0.75 (33 trades) |

### OFI-1b · B04, tick-rule flow

Fade ZF at strip magnitude 3 with no price gate, a one-minute entry delay and a ten-minute hold.
Development selected B04 over B12, the rule with a large same-side price move. Both exceeded the
development NW t floor. B04 had the higher desk Sharpe. The 20-minute and 30-minute holds and
neighboring cutoffs were weaker. The one-sided 20-cell Holm p is 0.040. The study-wide deflated
Sharpe probability rounds to zero. **Amendment 1 passes** with development NW t 2.88 and positive
validation net. Its one-sided validation p is 0.183. Claude may run the merged rule once on the
2023-01-01 through 2025-07-31 historical holdout if the merged rule meets the same gate.

Validation made money in 2021 and 2022 and lost money in 2019 and 2020. Its best day accounts
for 46% of validation net. Removing that day leaves +$30/day. The delayed gross reversion
remains positive in validation and a second minute of delay leaves +$47/day desk net. Both
execution timings lose under stress. A desk could fade a temporary, broad inventory shock if
the reversal survives the latency and can clear execution. The measured edge supports the
registered holdout test. Validation Sharpe and the stress loss leave the live trade case weak.

### OFI-1F · F12, true aggressor flow

Freeze the same ZF cutoff, delay and hold with the same-side five-minute price gate enabled.
F12 ranks just ahead of the otherwise identical ungated F04 (Sharpe 0.162 versus 0.156).
F20's higher Sharpe came from 33 trades, below the declared minimum. The selected cell's one-sided
Holm p is 1.00, and its study-wide deflated Sharpe probability is approximately 1.9 × 10⁻¹³⁵. The
maximum day exceeds the net profit for the whole calibration year, and another minute of
entry delay takes the mean below zero. The broad-flow fade has a plausible inventory mechanism.
Calibration gives little evidence that the reversion after execution can fund a standalone trade.

Submit F12 for Claude's merge and the single forward test on **2026-12-01 through 2027-02-26**.
Carry the frozen same-clock history from eligible calibration and earlier forward sessions.
Omit dates between the two windows and use an ex-ante FOMC schedule that covers the whole forward
window. Kill 4 rejects at nonpositive desk net, validates at positive net and NW t at least 1.5,
and assigns `watch` to other positive-net results. Forward results are pending.

| Rule and window | Days | Trades | Trades/day | Gross bp/trade | Desk bp/trade | Desk bp/day | Desk USD/day | NW t | Sharpe |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| B04 development | 2,142 | 1,260 | 0.588 | +0.10394 | +0.06428 | +0.03781 | +$113 | 2.88 | 0.98 |
| B04 validation | 1,001 | 552 | 0.551 | +0.07350 | +0.03384 | +0.01866 | +$56 | 0.90 | 0.43 |
| F12 calibration | 248 | 91 | 0.367 | +0.05687 | +0.01721 | +0.00632 | +$19 | 0.15 | 0.16 |

| Rule and window | Stress bp/trade | Stress bp/day | Stress USD/day | Stress NW t | Stress Sharpe |
|---|---:|---:|---:|---:|---:|
| B04 development | −0.10574 | −0.06220 | −$187 | −4.53 | −1.57 |
| B04 validation | −0.13727 | −0.07570 | −$227 | −3.53 | −1.67 |
| F12 calibration | −0.17961 | −0.06590 | −$198 | −1.57 | −1.64 |

### Timing, placebo and concentration

The fixed exit is `t+5m` for H1 and `t+11m` for B04 and F12. Alternative entries use the original
signal clocks and omit unavailable or embargoed fills. They serve as matched timing checks.
Negative H1 gross means prices moved against the continuation position. Positive strip gross
means prices moved in the fade direction.

| Rule and window | Alternative entry | Trades | Desk bp/day | Desk USD/day | Desk NW t | Stress bp/day | Stress NW t |
|---|---|---:|---:|---:|---:|---:|---:|
| H1 development | `t+1m` | 60,637 | −1.71439 | −$5,143 | −43.52 | −6.61795 | −80.53 |
| H1 validation | `t+1m` | 28,343 | −1.61986 | −$4,860 | −24.68 | −6.43074 | −47.26 |
| H1 calibration, true | `t+1m` | 6,528 | −1.54392 | −$4,632 | −13.26 | −7.03275 | −24.41 |
| H1 calibration, tick | `t+1m` | 6,676 | −1.42548 | −$4,276 | −12.77 | −7.03886 | −23.73 |
| B04 development | `t` | 1,253 | +0.05838 | +$175 | 4.37 | −0.04107 | −3.01 |
| B04 development | `t+2m` | 1,256 | +0.02686 | +$81 | 2.29 | −0.07284 | −5.83 |
| B04 validation | `t` | 551 | +0.01342 | +$40 | 0.61 | −0.08078 | −3.66 |
| B04 validation | `t+2m` | 552 | +0.01566 | +$47 | 0.82 | −0.07871 | −3.95 |
| F12 calibration | `t` | 91 | +0.00461 | +$14 | 0.11 | −0.06761 | −1.57 |
| F12 calibration | `t+2m` | 91 | −0.01329 | −$40 | −0.37 | −0.08551 | −2.27 |

| Rule and window | Matched trades | Gross 0→1m bp/trade | Gross 1m→exit bp/trade | Later gross NW t |
|---|---:|---:|---:|---:|
| H1 development | 60,637 | −0.00583 | −0.00622 | −4.96 |
| H1 validation | 28,343 | −0.00604 | −0.00287 | −1.35 |
| H1 calibration, true | 6,528 | −0.00846 | −0.00431 | −1.07 |
| H1 calibration, tick | 6,676 | −0.00629 | +0.00139 | 0.41 |
| B04 development | 1,253 | +0.03571 | +0.10376 | 4.60 |
| B04 validation | 551 | −0.00932 | +0.07336 | 1.95 |
| F12 calibration | 91 | −0.00466 | +0.05689 | 0.51 |

The seeded placebos borrow flow and, for strip trades, its breadth from one earlier date at the
same clock. F12 still uses the current day's target price gate. Placebo gross NW t stays within
±1.57 across the seven windows. In B04 validation the paired desk comparison with placebo has
t 0.76 (Holm p 0.891). F12's control trades 12 times and the paired desk comparison has t 0.03
(Holm p 0.980). By-year results, paired tests and stress concentration are in the JSON.
[Timing and controls](results.json).

| Rule and window | Placebo trades | Gross NW t | Desk bp/day | Stress bp/day |
|---|---:|---:|---:|---:|
| H1 development | 60,547 | 1.56 | −1.46748 | −6.36493 |
| H1 validation | 28,029 | −1.34 | −1.61632 | −6.36904 |
| H1 calibration, true | 6,868 | −1.16 | −1.65160 | −7.42679 |
| H1 calibration, tick | 6,933 | −0.36 | −1.55942 | −7.39491 |
| B04 development | 1,281 | −0.82 | −0.03080 | −0.13256 |
| B04 validation | 572 | 1.27 | −0.00171 | −0.09989 |
| F12 calibration | 12 | 0.83 | +0.00530 | −0.00420 |

| Rule and window | Median day bp | 5% winsor mean bp/day | Best day, bp | Mean ex best bp/day | Leave-one-out NW t |
|---|---:|---:|---|---:|---|
| H1 development | −1.794 | −1.876 | 2011-01-18, +5.860 | −1.889 | −41.29 to −40.48 |
| H1 validation | −1.793 | −1.815 | 2022-10-18, +6.829 | −1.813 | −26.68 to −25.40 |
| H1 calibration, true | −1.613 | −1.750 | 2026-03-25, +3.168 | −1.783 | −13.71 to −13.03 |
| H1 calibration, tick | −1.730 | −1.624 | 2026-10-29, +3.723 | −1.634 | −13.12 to −12.38 |
| B04 development | 0 | +0.02768 | 2011-03-16, +10.357 | +0.03299 | 2.70 to 3.09 |
| B04 validation | 0 | +0.00976 | 2022-12-02, +8.677 | +0.01000 | 0.51 to 1.17 |
| F12 calibration | 0 | +0.01036 | 2026-11-05, +3.362 | −0.00727 | −0.19 to 0.49 |

Causality tests perturb and truncate minute inputs at their UTC availability times across the
rolling strip history. Synthetic fills check the FOMC boundary, same-contract exit deadline,
strictly earlier fallback close and the additive gross split. B04 used seven fallback exits in
development and one in validation, all from bars starting one minute before the deadline. F12
used exact exit opens throughout calibration. The extract marks trades using transaction bars.
Executable prices and displayed depth at the decision size remain uncertain, especially on
the largest event days.
Replay Round 2 with `uv run --locked --offline python -B research/signals/OFI-1/codex/study.py`.
[Study code](study.py), [Complete aggregates](results.json).

## Round 1 archive

**Reject OFI-1L.** ZN five-minute continuation lost money before costs in every calendar year
from 2010 through 2022. Both historical kill criteria failed. The historical holdout remains
sealed. The best development rule was a TN reversal that lost money in validation and at one tick
in every comparison. The true-aggressor calibration year leaves a small TN reversal lead for
research. The OFI-1F verdict is pending a frozen round-two rule and forward data.

### H1 economics and kill criteria

From 08:35 through 14:55 New York, H1 buys or sells ZN in the direction of
`(buy − sell) / (buy + sell)` over the preceding five minutes when the absolute imbalance
reaches its causal 80th percentile. The hold is five minutes.

Daily figures include eligible sessions with zero trades. P&L is in yield bp, positive for a gain
on the chosen side. USD figures use $3,000 of DV01. Sharpe is annualized from daily P&L.

| Window | Days | Trades | Trades/day | Gross bp/day | Desk bp/trade | Desk bp/day | Desk USD/day | NW t | Sharpe | Desk hit rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Development | 2,142 | 60,954 | 28.46 | −0.341 | −0.0663 | −1.888 | −$5,663 | −40.87 | −15.36 | 34.5% |
| Validation | 1,001 | 28,446 | 28.42 | −0.254 | −0.0633 | −1.798 | −$5,395 | −25.88 | −14.29 | 33.8% |

| One-tick stress | Net bp/trade | Net bp/day | USD/day | NW t | Sharpe |
|---|---:|---:|---:|---:|---:|
| Development | −0.2396 | −6.817 | −$20,451 | −78.90 | −38.57 |
| Validation | −0.2332 | −6.626 | −$19,879 | −46.62 | −36.19 |

Development failed on both net mean and the NW t threshold of 2.0. Validation failed on net mean.
The move to the one-tick stress deepens both losses. Exact exit opens on the same entries give
−1.875 and −1.795 desk bp/day. Moving both fills one minute later gives −1.752 and −1.639.
The year-by-year P&L, turnover and inference are in [results.json](results.json).

The historical holdout required a pass on both gates. For an eligible historical or forward
holdout, nonpositive net rejects. Positive net with NW t of at least 1.5 validates, and positive
net with a lower t stays on watch.

### Implementation

- Applied the ZN regular-session rule and own-date 14:59 bar check, as in SEAS-1. The dated front
  advances to the second if first notice is on or before the trade date. First notice is the
  business day before the delivery month using the SEAS-1 holiday convention. The tick lookup
  requires both the instrument ID and raw symbol, with the session date inside the definition’s
  validity interval. Each leg keeps that dated contract through its exit.
- Built each feature from minutes starting strictly before its decision time. The percentile pools
  all 381 clocks from the preceding 20 regular sessions and requires ten sessions with usable
  scores. The development and validation P&L windows are separate. Validation carries the
  immediately preceding historical days as feature history. Calibration starts a new history.
  TN-based rules begin at the January 2016 launch. Warmup days count as flats.
- The scheduled entry is at the bar’s open. The scheduler drops an entry if any traded leg lacks
  that open, then locks a filled position until its scheduled exit. It can reopen at the exit
  clock. When an exit open is absent, the fallback is the last same-contract close strictly before
  the deadline. The family retains the registered clock range even for holds that extend past
  15:00. Exact-exit and one-minute-delay diagnostics re-mark the original entries without
  rescheduling trades.
- Used two desk orders per round trip, and one dated tick plus $2.50 per contract for stress.
  Converted each leg’s price return in bps to its yield-bp P&L using the specified fixed duration.
  The registered equal-DV01 basket uses ZF, ZN, ZB and UB to span the full sample. A structure’s
  signed weights sum to one in absolute value, and the gross $3,000 DV01 is split across its
  legs. The same signed weights combine normalized leg imbalances and returns. Stress and desk
  charges use absolute leg exposure and continuous DV01 sizing.
- Defined the prior five-minute move close-to-close with the latest observed close strictly
  before each boundary. H2 gates only on the price move’s 90th percentile. Family reversal
  cells apply that same move gate in addition to their registered imbalance cutoff. H2’s
  one-sided desk p values are adjusted as a separate two-window family. The three time bands form
  one two-degree-of-freedom conditioner test. The remaining four conditioners are two-group
  comparisons.

The implementation choices above resolve details left open by the pre-registration. The trial
ledger records the Round 1 variants. The command above recalculates Round 2 with the extract
available through `USTALPHA_DATA_DIR`. [Pre-registration](../README.md), [trials.csv](trials.csv).

### H2, placebo and flow beyond price

| Rule and window | Trades | Trades/day | Gross bp/day | Desk bp/trade | Desk USD/day | NW t | Sharpe | Stress bp/day |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| H2 development | 36,582 | 17.08 | +0.357 | −0.0334 | −$1,712 | −11.23 | −4.05 | −3.537 |
| H2 validation | 17,100 | 17.08 | +0.143 | −0.0459 | −$2,355 | −8.56 | −4.84 | −3.680 |
| Placebo development | 60,929 | 28.44 | +0.074 | −0.0517 | −$4,414 | −32.11 | −10.58 | −6.400 |
| Placebo validation | 28,217 | 28.19 | −0.094 | −0.0577 | −$4,876 | −21.68 | −11.16 | −6.410 |

H2's gross daily Sharpe falls from 2.62 to 0.92 and both desk Holm p values are 1.00. The seeded
placebo draws one earlier day per target date, retains its clock alignment and uses the target
date’s historical threshold. Its gross NW t is +1.66 in development and −1.28 in validation.

Swapping only H1’s direction for the prior-return sign gives −$5,082 and −$5,095 per day.
Triggering on the prior return’s own 80th percentile gives −$6,165 and −$6,354. The sign swap
trades less because prior returns can be exactly zero. On the shared flow trigger, both sign rules
lose about 0.06–0.07 bp per trade.

The forward-return regression uses all eligible clocks with both predictors and a target.
Standard errors cluster the minute observations by session and apply the registered Newey–West
lag across session scores. Controlling for the past move, the flow coefficient points toward
reversal. The incremental fit is small.

| Window | Clocks | Flow slope, bp per unit of imbalance | HAC t | Incremental R² | Holm p |
|---|---:|---:|---:|---:|---:|
| Development | 813,832 | −0.00671 | −3.80 | 0.000049 | 0.00029 |
| Validation | 380,378 | −0.00587 | −2.50 | 0.000036 | 0.0502 |

### Registered family and conditioners

The 341 tests cover 336 strategies and five two-sided conditioners. Strategy p values are
one-sided for positive net. Zero tests pass Holm at 5%. One strategy is positive in development
and ten are positive in validation, with zero overlap. The leading registered cell fades a
15-minute basket imbalance at the 95th percentile after a large price move and holds for five
minutes. Its split-order metrics are in the private desk file.

Conditioners label the realized H1 trades and use a two-sided HAC contrast of net bp per trade.
This accounts for differences in turnover without giving a short clock band fewer days in the
inference. The FOMC row compares the same 14:00–14:55 clocks on realized statement dates and
control dates. The 08:30 release labels come from the supplied BLS calendars. The volatility gate
uses the RMS of prior 20-session daily realized ZN volatility from 08:30–15:00, compared with its
strictly earlier expanding median.

| Conditioner | Development desk bp/trade, named group(s) vs comparison | Raw p | Holm p |
|---|---|---:|---:|
| Time of day (08:35–10:29, 10:30–13:29, 13:30–14:55) | −0.0652 / −0.0673 / −0.0655 | 0.789 | 1.00 |
| 08:30 release vs other dates | −0.0710 / −0.0653 | 0.136 | 1.00 |
| FOMC 14:00–14:55 vs same clocks on other dates | −0.0856 / −0.0648 | 0.843 | 1.00 |
| High trailing volatility vs low | −0.0703 / −0.0641 | 0.117 | 1.00 |
| 14:50–14:55 vs other clocks | −0.0543 / −0.0666 | 0.169 | 1.00 |

The validation FOMC slice has 44 trades and earns +0.113 desk bp per statement day, t 0.70.
The same slice loses under stress, and the validation contrast p is 0.331.

### Exploratory development search

| Search block | Unique rules |
|---|---:|
| Contracts, baskets, DV01-neutral curves and fly, lookbacks, holds and thresholds | 2,268 |
| Trailing-volume and z-score normalizations | 672 |
| Agreement, disagreement and reversal with the past price move | 504 |
| Decision-time, release, scheduled FOMC and prior-volatility filters | 924 |
| Cross-contract flow leading another contract | 780 |
| Half-to-full DV01 taper by signal strength | 168 |
| **Total exploratory** | **5,316** |

The full ledger counts **5,666** specifications and tests, including the registered family, eight
named trading or fill checks and one incremental regression. Repeat scoring in a new window and
subgroup breakdowns use the same trial IDs. The ranking minimum was 252 eligible days, 60 active
days and 100 trades. Of 5,173 eligible exploratory cells, the maximum development desk Sharpe
and maximum eligible USD/day picked the same rule. A total of 108 exploratory cells had positive
development net. Deflated Sharpe uses the cross-sectional variance of finite trial Sharpes and
the full count, including unestimable cells. [Bailey and López de Prado (2014)](https://doi.org/10.3905/jpm.2014.40.5.094).

**Best development rule.** Trade TN. Divide signed volume over the preceding 15 minutes by the
mean classified volume in that same 15-minute clock window over the preceding 20 sessions.
Require the absolute score to reach its causal 95th percentile and the preceding five-minute
TN move to reach its causal absolute 90th percentile. Fade the score at $3,000 DV01 and hold
30 minutes. The rule, the maximum-USD criterion and the neighboring cells were frozen before
validation scoring.

| Window | Days | Trades | Trades/day | Gross bp/day | Desk bp/trade | Desk USD/day | NW t | Sharpe | Stress USD/day | Stress t |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Development | 744 | 879 | 1.18 | +0.085 | +0.0311 | +$110 | 0.97 | 0.55 | −$318 | −2.81 |
| Validation | 1,001 | 1,132 | 1.13 | +0.013 | −0.0287 | −$97 | −0.70 | −0.36 | −$479 | −3.38 |

Its deflated Sharpe probability rounds to zero under both the exploratory and study-wide
benchmarks. One day, 9 November 2016, contributes 41% of its development net P&L. Removing
fallback exits cuts its development mean to +$50/day, and a one-minute delay cuts it to +$78/day.
Both sensitivities lose money in validation.

| Already-counted TN neighbor | Development USD/day | Validation USD/day |
|---|---:|---:|
| Hold 15 minutes | −$74 | −$81 |
| Flow lookback 5 minutes | −$130 | −$339 |
| Imbalance cutoff 80th percentile | −$250 | −$629 |
| Normalize by current volume | −$39 | −$3 |
| Unconditioned continuation | −$470 | −$598 |

### Calibration with true aggressor flow

Both flow sources use the same 248 sessions and execution marks. Each gets its own causal
thresholds, using only its earlier calibration dates. Both use the development TN specification.
This year was seen in the earlier quick tests and is for design.

| Rule and feed | Trades | Trades/day | Gross bp/day | Desk bp/trade | Desk USD/day | NW t | Sharpe | Stress USD/day | Stress t |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| H1 ZN, true | 6,545 | 26.39 | −0.325 | −0.0667 | −$5,279 | −13.15 | −14.36 | −$21,788 | −23.05 |
| H1 ZN, tick | 6,689 | 26.97 | −0.139 | −0.0595 | −$4,815 | −12.70 | −13.22 | −$21,687 | −23.34 |
| Frozen TN, true | 262 | 1.06 | +0.106 | +0.0595 | +$189 | 1.00 | 0.98 | −$298 | −1.59 |
| Frozen TN, tick | 318 | 1.28 | +0.108 | +0.0433 | +$167 | 0.77 | 0.72 | −$424 | −1.90 |

True minus tick net is −$464/day for ZN H1 (paired t −1.16, Holm p 0.498) and +$22/day for the
TN reversal (paired t 0.08, Holm p 0.938). ZN’s five-minute score correlation is 0.626, with 73%
nonzero sign agreement, while the entry-clock overlap is 12% by intersection over union. TN’s
trailing-volume score correlation is 0.439 and its entry overlap is 10%. At one minute, on matched
07:00–16:00 bars of the selected contracts, ZN’s correlation is 0.658 and TN’s is 0.474. ZN’s
partial flow slope in calibration is −0.0114 bp with true flow (t −1.32) and −0.00233 with tick
flow (t −0.48). The ZN shifted-day placebos lose $4,930/day with true flow and $4,902/day with tick
flow at desk cost, with gross t of −1.01 and −0.90.

### Concentration at the desk cost

The median, 5% winsorized mean, best day and mean excluding that day are in yield bp. The
leave-one-out range re-estimates the daily NW t after deleting each eligible session. The JSON
also carries stress concentration, dates and the worst days.

| Headline | Median | Winsorized mean | Best day | Mean ex best | Leave-one-out t |
|---|---:|---:|---:|---:|---|
| H1 development | −1.794 | −1.879 | +5.860 | −1.891 | −41.39 to −40.57 |
| H1 validation | −1.793 | −1.812 | +6.829 | −1.807 | −26.79 to −25.50 |
| H2 development | −0.415 | −0.564 | +15.878 | −0.578 | −11.52 to −11.02 |
| H2 validation | −0.466 | −0.745 | +11.559 | −0.797 | −8.85 to −8.42 |
| Placebo development | −1.414 | −1.457 | +8.327 | −1.476 | −32.40 to −31.83 |
| Placebo validation | −1.468 | −1.584 | +7.926 | −1.635 | −23.55 to −21.37 |
| Exploratory TN development | 0 | +0.023 | +11.098 | +0.022 | +0.61 to +1.14 |
| Exploratory TN validation | 0 | −0.012 | +13.799 | −0.046 | −1.02 to −0.53 |
| Calibration H1 true | −1.613 | −1.748 | +3.168 | −1.780 | −13.50 to −12.82 |
| Calibration H1 tick | −1.729 | −1.616 | +3.723 | −1.627 | −13.08 to −12.34 |
| Calibration TN true | 0 | +0.089 | +4.638 | +0.044 | +0.67 to +1.51 |
| Calibration TN tick | 0 | +0.081 | +4.729 | +0.037 | +0.52 to +1.11 |

### Data and falsification checks

The development window begins in the declaration on 7 June 2010. The extract’s first ZN
session is 8 June. The supplied quality file documents the 3 October 2014 vendor gap and
potential system-priced spread-leg prints through 19 November 2015. Excluding the MDP 2 era
gives −1.825 desk bp/day on post-MDP 2 development sessions. Eight development, eight
validation and two calibration sessions carry the vendor’s degraded flag. Removing flagged
booked dates gives −1.889 and −1.800 historical bp/day for H1. The calendar excludes each
short session under the declared own-date close rule. ZN used the second contract on 29
eligible dates across the three windows.

The selected tick-flow keys match the minute price keys for every root. True-flow rows also
match the calibration price keys. NULL side aggregates mean zero trades on that side.
Unsigned volume is excluded from the imbalance denominator. The upstream tick-rule builder
carries the last nonzero sign by vendor instrument ID. Resetting that upstream state would
require the second bars. ZN H1 used 282 development
fallback exits and 74 validation fallback exits, with maximum lags of three and two
minute-start slots, respectively. The TN lead used 63 and 15. Filling each structure at
bar opens is an assumption about tradability. Firm quotes and displayed size require quote data.

Synthetic fixtures verify the exact open, the strict earlier close when an exit open is
missing, the one-position boundary, trailing thresholds and leave-one-out inference. The
library test checks future corruption and truncation at minute availability time. The
extract checks replace the open, close and both decision-flow inputs across all six roots
from the cut clock through the end of each tested window. The decision score, prior-return
gate, threshold, direction and outstanding-position state are identical at the cut.

### Literature and what I would change

Brandt and Kavajecz document persistent cash-market impact of daily order imbalance, with up to
26% of daily yield variation explained on non-announcement days. Green and Pasquariello–Vega
find that the informativeness of Treasury trade flow depends on announcement context and
belief dispersion. These studies explain price discovery. The present regression instead
asks whether an already observed imbalance forecasts the next five minutes and finds a small
reversal slope.
[Brandt and Kavajecz (2004)](https://doi.org/10.1111/j.1540-6261.2004.00711.x),
[Green (2004)](https://doi.org/10.1111/j.1540-6261.2004.00660.x),
[Pasquariello and Vega (2007), Review of Financial Studies](https://doi.org/10.1093/rfs/hhm034).

Cont, Kukanov and Stoikov find short-interval price impact from equity order-book events.
Fleming, Mizrach and Nguyen show that both trades and limit orders matter in BrokerTec.
Dobrev and coauthors describe a Treasury futures imbalance that amplified a price move during
a tariff-rumor episode. Those mechanisms motivate measuring quote depth and replenishment during
extreme flow. The minute-bar extract allows trade-direction and price-path tests.
[Cont, Kukanov and Stoikov (2014)](https://doi.org/10.1093/jjfinec/nbt003),
[Fleming, Mizrach and Nguyen (2018)](https://doi.org/10.1016/j.finmar.2017.05.004),
[Dobrev et al. (2025)](https://doi.org/10.17016/2380-7172.3954).

The $3,000/day and Sharpe 2–3 targets require materially more edge at the stated DV01. The
true-flow TN calibration mean is about one-sixteenth of the daily P&L target. If the desk
continues research, I would spend the round-two budget of at most 20 declared
variants on a small TN tail-reversal design and a matched past-return-only reversal benchmark.
With quote data, I would test executable entry and exit prices, flow after a large move per unit
of visible depth, and delay sensitivity before choosing any forward rule. The
2026-12-01 through 2027-02-26 window is the first fresh true-flow test.

**Plain language.** Buying after a burst of buying and selling after a burst of selling lost
money, even before paying for trades. Trying the other side after an unusually large price move
sometimes helped. The best version made a little money in the year with actual buyer and seller
labels, but it lost in the earlier validation years and under harsher execution assumptions.
It falls well short of what the desk needs to trade it.
