# ONI-1 round 1 · Overnight ZN reversal

**Verdict `watch`.** H1 passed both desk-cost gates at USD 3,000 DV01 per order. It earned
**+0.0336 bp per scored session (USD 101, NW t 2.17)** in development and **+0.0362 bp (USD 109,
NW t 1.78)** in validation. The one-tick-plus-fee stress turned development slightly negative.
The price-fade benchmark earned more than H1 in validation. The holdout remains sealed.

## H1 at the registered order size

P&L is in basis points of yield per base DV01, with positive values denoting gains. Session means
include flats. Newey–West t, the 95% confidence intervals and annualized Sharpe use the daily
series. The intervals are in bp per session. The NW lags are seven in development and six in
validation. Hit rate is the fraction of trades with strictly positive desk net.

| Signal window | Scored sessions | Trades | Long / short | Gross bp/trade | Desk net bp/trade (USD) | Desk net bp/session (USD) | NW t | 95% CI | Sharpe | Hit rate | Stress bp/trade | Stress bp/session |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Development, 2010-06-07 to 2018-12-31 | 1,892 | 387 | 46.8% / 53.2% | +0.2186 | +0.1642 (493) | +0.0336 (101) | 2.17 | [0.0033, 0.0639] | 0.79 | 56.6% | −0.0087 | −0.0018 |
| Validation, 2019-01-01 to 2022-12-31 | 1,000 | 173 | 43.9% / 56.1% | +0.2636 | +0.2093 (628) | +0.0362 (109) | 1.78 | [−0.0036, 0.0760] | 0.85 | 52.6% | +0.0432 | +0.0075 |

| Window | Best desk-net trade, bp (signal date) | Without best, bp/trade and bp/session | Worst desk-net trade, bp (signal date) | Without worst, bp/trade and bp/session | Leave-one-year-out t |
|---|---:|---:|---:|---:|---:|
| Development | +4.126 (2018-11-01) | +0.1539 / +0.0314 | −6.947 (2014-08-07) | +0.1826 / +0.0373 | 1.33 to 2.60 |
| Validation | +6.241 (2021-01-05) | +0.1742 / +0.0300 | −5.609 (2020-04-06) | +0.2431 / +0.0419 | 0.91 to 2.56 |

2018 contributed 43% of development desk-net P&L. Omitting that year reduces the development t to
1.33. Even though the stress loss was small, the development stress t remained between −0.65 and
+0.25 on the one-year omissions. The observed HAC standard error and trade frequency imply roughly
0.113 bp net per trade to attain the development t gate of 1.5 at this sample's noise level. The
pre-registration estimated about 0.17 bp, with 380 trades and overnight yield volatility of 2–2.5 bp.
Observed unconditional overnight yield volatility on the H1 calendar was 1.81 bp in development
and 2.28 bp in validation.

| Signal year | Scored sessions | Trades | Desk net bp/session | NW t | Stress bp/session |
|---|---:|---:|---:|---:|---:|
| 2011 | 144 | 21 | −0.0350 | −0.40 | −0.0597 |
| 2012 | 249 | 62 | +0.0437 | 1.06 | +0.0034 |
| 2013 | 250 | 39 | −0.0143 | −0.37 | −0.0408 |
| 2014 | 249 | 60 | +0.0063 | 0.13 | −0.0360 |
| 2015 | 250 | 31 | +0.0312 | 1.01 | +0.0100 |
| 2016 | 251 | 44 | +0.0648 | 1.79 | +0.0354 |
| 2017 | 250 | 62 | +0.0342 | 0.92 | −0.0094 |
| 2018 | 249 | 68 | +0.1089 | 2.76 | +0.0582 |
| 2019 | 250 | 46 | +0.0289 | 0.78 | −0.0032 |
| 2020 | 250 | 55 | −0.0292 | −0.68 | −0.0633 |
| 2021 | 251 | 52 | +0.0666 | 1.43 | +0.0330 |
| 2022 | 249 | 20 | +0.0786 | 2.24 | +0.0635 |

H1 side attribution keeps the H1 session denominator and treats the opposite side as flat.

| Window | Side | Trades | Gross bp/trade | Desk net bp/trade | Desk net bp/session | NW t | Stress bp/trade |
|---|---|---:|---:|---:|---:|---:|---:|
| Development | Long after selling | 181 | +0.3303 | +0.2760 | +0.0264 | 2.87 | +0.1026 |
| Development | Short after buying | 206 | +0.1204 | +0.0660 | +0.0072 | 0.59 | −0.1065 |
| Validation | Long after selling | 76 | +0.3633 | +0.3090 | +0.0235 | 1.73 | +0.1421 |
| Validation | Short after buying | 97 | +0.1854 | +0.1311 | +0.0127 | 0.81 | −0.0343 |

## Registered kill criteria

1. **Development passed.** Desk net was +0.1642 bp per trade and daily NW t was 2.17 against a
   threshold of 1.5.
2. **Validation passed.** Desk net was +0.2093 bp per trade against a threshold of zero.
3. **Stress triggered.** With the first two gates passed, development stress of −0.0087 bp per
   trade caps the verdict at `watch`.
4. **L1 to L2 replication is eligible.** The two desk-cost passes meet the registered condition
   for independent Grok and Antigravity studies. The holdout decision is pending that process.

## Benchmarks and diagnostics

The zero benchmark earns 0 bp per session. Always-long holds on the H1 scoring calendar without a
signal threshold. Price-fade has its own causal burn-in and endpoint availability. The best and
worst columns give trade bp, then the daily mean after omitting the corresponding session. The
full concentration and yearly tables for gross, desk net and stress are in [results.json](results.json).

| Benchmark | Window | Sessions / trades | Desk net bp/trade | Desk net bp/session | NW t | Stress bp/session | Best / mean without | Worst / mean without | Leave-one-year-out t |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Afternoon price-fade | Development | 1,879 / 143 | +0.1044 | +0.0079 | 0.55 | −0.0052 | +6.978 / +0.0042 | −7.529 / +0.0120 | −0.15 to 1.77 |
| Afternoon price-fade | Validation | 998 / 113 | +0.7654 | +0.0867 | 2.43 | +0.0667 | +13.338 / +0.0734 | −17.164 / +0.1040 | 1.17 to 2.82 |
| Always long | Development | 1,892 / 1,885 | +0.0588 | +0.0586 | 1.56 | −0.1131 | +32.580 / +0.0414 | −10.838 / +0.0643 | 0.67 to 2.25 |
| Always long | Validation | 1,000 / 999 | −0.0091 | −0.0091 | −0.15 | −0.1786 | +13.338 / −0.0224 | −17.164 / +0.0081 | −1.07 to 0.53 |

On common sessions, H1 minus price-fade earned +0.0243 bp/session in development (1,879 sessions,
t 1.31) and −0.0504 in validation (998, t −1.33). The comparison provides no reliable evidence that
the signed-flow proxy adds to the afternoon price move. The strip RSV correlates −0.560 with the
afternoon ZN **yield** change in development (2,129 paired sessions) and −0.495 in validation (999).
Higher buy imbalances therefore coincide with higher futures prices.

The frozen OFI-1b design was replayed from the same extract using its 10-minute same-clock score,
ZF bars and scheduled FOMC entry block. Its development and validation session counts, trade
counts, daily net means and NW t reproduce the published v01 values. H1 and OFI-1b desk-net daily
P&L correlate −0.030 on 1,892 common signal dates and −0.009 on 1,000. UB contract ranks came from
the tick-flow flags because the extract carries UB flow but no UB price panel. Published aggregates
provide the independent check on the reconstruction. [OFI-1b design](../../OFI-1/HOLDOUT.md)

The 02:00 hour contributed 31.6% of H1 gross P&L in development (377 of 387 H1 trades matched)
and 28.0% in validation (171 of 173). The calculation uses the exact 02:00 open, the actual H1 exit,
and H1's entry-price denominator for both legs so that their gross P&L adds. The denominator is
total H1 gross on those same trades. The development 02:00-only secondary earned +0.0025 bp per
session at the desk cost and −0.0329 bp under stress.

## Six development-only secondary tests

Holm adjusts six one-sided normal p-values from the daily Newey–West t statistics. P&L for every
rule uses the fixed base DV01. S6 transacts two orders times the absolute position in base units.
Best and worst report trade bp and the daily mean after omitting the corresponding session.

| Rule | Trades | Gross bp/trade | Desk net bp/trade | Desk net bp/session | NW t | Raw p | Holm p | Stress bp/session | Best / mean without | Worst / mean without | Leave-one-year-out t |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| S1 Long after sell imbalance | 181 | +0.3303 | +0.2760 | +0.0264 | 2.87 | .0021 | .0125 | +0.0098 | +4.123 / +0.0242 | −3.605 / +0.0283 | 2.15 to 3.48 |
| S2 02:00–03:00 | 387 | +0.0664 | +0.0121 | +0.0025 | 0.29 | .3862 | .7723 | −0.0329 | +5.231 / −0.0003 | −5.857 / +0.0056 | −0.29 to 0.90 |
| S3 Exit 08:00 | 387 | +0.0831 | +0.0288 | +0.0059 | 0.27 | .3927 | .7723 | −0.0295 | +8.150 / +0.0016 | −14.363 / +0.0135 | −0.28 to 0.82 |
| S4 ZN-only imbalance | 425 | +0.1675 | +0.1131 | +0.0254 | 1.63 | .0520 | .2078 | −0.0134 | +4.506 / +0.0230 | −6.947 / +0.0291 | 0.48 to 2.31 |
| S5 14:00–15:00 imbalance | 400 | +0.1461 | +0.0918 | +0.0194 | 1.26 | .1039 | .3118 | −0.0171 | +5.112 / +0.0167 | −6.947 / +0.0231 | 0.64 to 1.75 |
| S6 Continuous size | 1,885 | +0.0590 | +0.0373 | +0.0372 | 2.09 | .0182 | .0911 | −0.0312 | +4.459 / +0.0349 | −6.947 / +0.0409 | 1.26 to 2.42 |

S1 is the only secondary below 5% after Holm and the only one with positive development stress.
It is a narrower candidate for a new replication. Seven distinct rules were tested. The two
priced benchmarks add to nine candidates and 12 candidate-window records in the trial log. The
daily deflated Sharpe probabilities for H1 are 0.790 in development and 0.768 in validation using
the seven registered rules, or 0.784 and 0.763 using all nine logged candidates. Both calculations
use the cross-candidate dispersion of development daily Sharpes for the adjustment and each
window's own daily returns for inference.

## Comparison with the equity result

Boyarchenko, Larsen and Whelan (2023) document positive U.S. equity-index futures returns around
the European open and a stronger reversal after U.S. selloffs than after rallies. The cited
equity result is about 1.48 bp of equity return per day during that hour, about 3.7% annualized.
The larger ZN gains after sell imbalances line up with the asymmetry. In ZN, the registered
02:00-only rule was weak after costs and most full-path gross accrued before 02:00. Tick-rule
volume and the price-fade comparison leave the dealer-inventory explanation unconfirmed.
[New York Fed Staff Report 917](https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr917.pdf)

## Implementation, exceptions and verification

- **Signal and timing.** Every observed contract in ZT, ZF, ZN, ZB and UB contributes to the
  DV01-weighted buy-minus-sell numerator and classified buy-plus-sell denominator. The extract
  contains the front and, when available, the second contract. Unsigned volume is outside the
  denominator. The RSV is divided by its sample standard deviation over
  earlier usable observations, with a 250-observation minimum and no centering. The first
  scored H1 date is in June 2011. The frozen roll file's previous-session volume convention
  sets the execution session's front before the open. Both legs use that same contract. The
  entry window permits bar starts through 18:45 and the exit window permits starts back to
  02:44, inclusive. Entry is at the open and exit is at the close. UTC timestamps are converted
  to New York with DST. There were 84 Friday-to-Sunday fills in development and 32 in validation.
  Six and five trades respectively used the next session's newly selected front.
- **Units and C1.** The fixed ZN duration of 6.3, consistent with OFI-1 and CARRY-1, converts
  the same-contract fractional price change to signed yield bp. A long earns the negative of
  the yield change. Price-fade takes the opposite side of the **price** move, so a positive
  yield z-score calls for a long. Its endpoints are the exact 13:00 open and 15:59 close because
  the registration gives no fallback for the price feature. The C1 15:00 mark is a coverage
  diagnostic here. Two validation sessions with a missing mark remained scored. Tick stress
  uses the instrument ID, symbol and execution session date to select the tick and converts
  the tick plus USD 2.50 per contract at entry-price DV01. Each overnight position begins and
  ends flat. The desk-cost observations used for the fit came from U.S. hours. [Registration](../README.md)
- **Session accounting.** Development reconciles as 2,204 source rows = 1,892 scored + 250 burn-in
  + 60 observed pre-16:00 endings + one no-flow date (2010-06-07) + one Sunday artefact (2018-08-05
  at 17:59). Validation reconciles as 1,034 = 1,000 scored + 33 observed pre-16:00 endings + the
  final signal date (2022-12-30) whose next session is outside the extract. Early endings are
  inferred from ZN coverage and include the 2020-06-30 data cutoff at 10:10. Every usable strip
  RSV contains classified flow from all five roots. The 2018-12-31 signal was assigned to
  development by signal date even though its target session was in 2019.
- **Missing execution endpoints.** One triggered H1 on 2012-12-31 and one on 2020-02-27 could not
  use either endpoint of the next session and each scored zero. Among filled H1 trades, entry
  used a fallback 120 times in development and 27 in validation. Exit used a fallback 15 and
  four times. The price benchmark was missing an exact input endpoint on 14 development dates
  and two validation dates. The date lists and benchmark-specific reconciliations are in the
  JSON. The tick rule signs 1-second bar volume from changes in bar closes. The earlier OFI-1
  calibration reports correlations with actual aggressor imbalance of 0.45–0.58 across the
  roots used here. [OFI-1 registration](../../OFI-1/README.md)
- **Causality and replication.** An all-price perturbation changed every ZN OHLC row and left
  flow signals and booked positions unchanged. A separate check verified the price benchmark
  at its 16:00 availability and S5 at 15:00. The flow extract contains no later minutes on its
  own signal date. For each of 3,238 cutoffs the expanding scaler used the original prefix and
  later daily aggregates recomputed from fully perturbed raw flow rows. Synthetic cases verify
  DST, the Friday mapping, inclusive fallback limits, the 03:00 exclusion, contract selection,
  threshold signs and cost arithmetic. A separate calculation using online sample variance,
  UTC wall-clock slices and statsmodels HAC agreed on both H1 trade counts, desk means and t.

These choices resolve calendar defects and specify unspecified benchmark and attribution details
for the replication. The registered H1 threshold, clocks, direction, costs and gates were applied.

## Round 2

Freeze one follow-up based on S1, retaining the current threshold and overnight path. Require
it to earn positive stress P&L and show incremental return against a control for the afternoon
price selloff, with the control and its threshold specified before testing. Review the exact
18:30-open subset and bar fallback ages in the blind replication, given the 31% entry fallback
rate in development. An overnight execution-cost estimate from executable quotes or realized
fills would help distinguish a small tradable reversal from one that disappears at the spread.

In plain language, Treasury futures tended to bounce overnight after heavy afternoon selling.
The bounce showed up in both samples, but an extra tick and fees erased the two-sided rule's
early-sample gain. In the later sample, a simpler rule based on the afternoon price move earned
more. The selloff-only result merits an independent check under overnight trading costs.

## Reproduction

```sh
uv run --locked python research/signals/ONI-1/codex/study.py
```

Use the frozen extract supplied through `USTALPHA_DATA_DIR`. `--self-check` runs the synthetic
checks alone. The study emits [results.json](results.json) and [trials.jsonl](trials.jsonl), both
keyed by the study script's SHA-256.
