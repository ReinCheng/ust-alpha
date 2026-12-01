# OFI-1 · Treasury futures trade-flow imbalance

**Reject OFI-1L.** ZN five-minute continuation lost money before costs in every calendar year
from 2010 through 2022. Both historical kill criteria failed. The historical holdout remains
sealed. The best development rule was a TN reversal that lost money in validation and at one tick
in every comparison. The true-aggressor calibration year leaves a small TN reversal lead for
research. The OFI-1F verdict is pending a frozen round-two rule and forward data.

## H1 economics and kill criteria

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

## Implementation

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

The implementation choices above resolve details left open by the pre-registration. The registered
windows, trade directions, costs and kill criteria were applied as written. The trial ledger is
local to the authorized folder. To reproduce the numerical artifacts, run
`.venv/bin/python -B research/signals/OFI-1/codex/study.py` with the extract available through
`USTALPHA_DATA_DIR`. [Pre-registration](../README.md), [study.py](study.py), [trials.csv](trials.csv).

## H2, placebo and flow beyond price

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

## Registered family and conditioners

The 341 tests cover 336 strategies and five two-sided conditioners. Strategy p values are
one-sided for positive net. Zero tests pass Holm at 5%. One strategy is positive in development
and ten are positive in validation, with zero overlap. The desk-size table is therefore empty.
The leading registered cell fades a 15-minute basket imbalance at the 95th percentile after a
large price move and holds for five minutes. It earns **+$6/day** in development (t 0.22, Sharpe
0.07, stress −0.167 bp/day) and **−$109/day** in validation (t −2.58, Sharpe −1.30, stress
−0.170 bp/day). Its Holm p is 1.00 and its deflated Sharpe probability rounds to zero.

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

## Exploratory development search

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

## Calibration with true aggressor flow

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

## Concentration at the desk cost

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
| Registered basket leader, development | 0 | +0.010 | +2.970 | +0.0005 | +0.06 to +0.42 |
| Registered basket leader, validation | 0 | −0.014 | +1.541 | −0.038 | −2.69 to −2.38 |
| Exploratory TN development | 0 | +0.023 | +11.098 | +0.022 | +0.61 to +1.14 |
| Exploratory TN validation | 0 | −0.012 | +13.799 | −0.046 | −1.02 to −0.53 |
| Calibration H1 true | −1.613 | −1.748 | +3.168 | −1.780 | −13.50 to −12.82 |
| Calibration H1 tick | −1.729 | −1.616 | +3.723 | −1.627 | −13.08 to −12.34 |
| Calibration TN true | 0 | +0.089 | +4.638 | +0.044 | +0.67 to +1.51 |
| Calibration TN tick | 0 | +0.081 | +4.729 | +0.037 | +0.52 to +1.11 |

## Data and falsification checks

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

## Literature and what I would change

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
