# OPX-1 round 1 · ZN option-expiry pinning

**Verdict — reject at L1.** H1 earned **−0.0167 yield bp per eligible expiry** in development and
**−0.0179 bp** in validation at USD 3k DV01. That is **−0.042 bp per trade** in development
(77 trades, Newey–West t **−0.14**) and **−0.045 bp** in validation (79 trades, t **−0.13**).
Development H1 trailed the small-OI strike by **0.049 bp per eligible expiry**. All three
decision gates failed. The 2023–2026 holdout is unspent.

Put simply, buying when ZN was below the busiest option strike and selling when it was above
earned a few hundredths of a yield basis point before costs. Trading costs turned that small gain
into a loss in both samples. The price also finished closer to the busy strike on fewer than half
of the trades. These results give the desk little reason to trade this rule, and the sample leaves
wide uncertainty about smaller effects.

## Registered replay

- Development is 2011–2018 and validation is 2019–2022, assigned by expiry date. H1 uses all
  registered ZN families. Before 2023 the Monday–Thursday group consists of Wednesday weeklies.
  I apply the BLS, FOMC statement, definition-based early close, and no-session exclusions. The
  exclusion table also accounts for missing inputs and eligible flats. [Registration](../README.md)
- At 10:00 New York, I sum the known call and put OI from the latest prior session with
  `futures_session` true, including the registered 2020-06-30 exception. The first receipt must be
  at or before the cutoff. An absent strike-side contributes no observation. I resolve multiple
  underlyings by timely row count with the volume front as the tie-breaker. The price lookup uses
  the series' dated future, keyed by instrument ID and symbol together.
- The 09:59 bar supplies the decision close. The registered ±1-point and ±1.5-point bands around
  that close and the prior settlement define the candidate set. H1 ranks by OI, distance, then
  lower strike. B includes ties at the `ceil(n/3)`-th smallest candidate OI and excludes the H1
  strike. It ranks the remainder by distance, lower OI, then lower strike. An observed zero can
  qualify for B under this interpretation. The extract produced zero such B selections.
- Both rules use the inclusive 1/32–3/8 point trading band, the 10:00 open and the 14:59 close,
  with the registered same-contract fallbacks. A day enters the daily comparison once both rules
  can be evaluated. A flat then earns zero. Gross P&L is signed price change divided by the entry
  price and the registered duration, in yield bp. I charge the fixed desk order cost at entry
  and twice at exit. The stress uses two ticks and USD 2.50 per contract, converted using entry
  DV01. Tick sizes match ID, symbol and trading date. [Shared conventions](../../PROCESS.md)
- C uses the first two calendar-qualified non-expiry sessions within 16 days. It keeps the source
  strike and contract and recomputes the side and band at the control day's 10:00 decision. For
  non-expiry sessions I infer early closes from the session summary, with the documented June 2020
  outage treated as a regular session. C keeps flats in its mean over usable matches and clusters
  Newey–West scores by actual control date because more than one expiry can reuse a date.
- Newey–West uses Bartlett weights and the registered lag floor of two. Confidence intervals and
  the one-sided tests of positive mean for S1–S6 use the asymptotic normal reference. Annual Sharpe
  scales the per-trade net Sharpe by the square root of the trades per calendar year. The month-end
  diagnostic uses the last four CME sessions of the month and reproduces the registered calendar
  counts of 52 and 41. The EOM-1 position correlation separately uses that sleeve's regular-session
  convention and available same-contract marks.
- S1 moves the price decision and entry to noon and preserves the 10:00 OI cutoff. S2 uses all-hours
  front volume and a median of at least 20 strictly earlier eligible `OI / V20` observations with
  2010 burn-in. Its P&L is normalized to the fixed USD 3k DV01 reference. S3 restores BLS and FOMC
  statement days. S4 keeps the standard series. S5 applies the rule to ZF. S6 measures positive OI
  changes five futures sessions before `p`, counting full trading sessions that have no OI rows.

The frozen rule, cost, clocks and decision gates were used as registered. The extract reconciliations
and the limits of two diagnostics are documented below. [Study code](study.py)

## Primary results and gates

All returns are yield bp. Dollar P&L refers to USD 3k DV01 per order. Desk-net and stress means in
the first table are per executed trade. The final column counts flat eligible expiries as zero.

| Window | Calendar-eligible | Priced eligible | Trades | Long | Gross/trade | Desk net/trade | Stress net/trade | Net/eligible day |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Development | 202 | 195 | 77 | 44.2% | +0.0393 | −0.0422 | −0.3902 | −0.0167 |
| Validation | 207 | 201 | 79 | 49.4% | +0.0361 | −0.0454 | −0.3772 | −0.0179 |

| Window | Desk-net NW t | NW 95% interval (bp/trade) | Annual Sharpe | Net hit rate | USD/trade | USD/year |
|---|---:|---|---:|---:|---:|---:|
| Development | −0.14 | [−0.629, +0.545] | −0.049 | 51.9% | −127 | −1,218 |
| Validation | −0.13 | [−0.721, +0.630] | −0.060 | 44.3% | −136 | −2,691 |

The registered power calculation expected roughly 121 development trades. Only 39.5% of priced
eligible days traded, giving 77 observations. At the observed development HAC standard error, a
net mean of about +0.45 bp per trade would reach t = 1.5. The interval remains wide relative to
the pre-registered gross effect range. [Power calculation](../README.md#4-power-written-down-now)

| Test | Development | Validation |
|---|---|---|
| B, desk net per trade | +0.052 bp, 122 trades, t +0.23 | −0.113 bp, 132 trades, t −0.40 |
| B, desk net per eligible day | +0.032 bp | −0.074 bp |
| H1 − B, per eligible day | −0.049 bp, t −0.23, CI [−0.472, +0.374] | +0.056 bp, t +0.23, CI [−0.428, +0.541] |
| H1 and B on days both trade | 40 days, H1 +0.135 and B −0.393 bp | 42 days, H1 +0.207 and B −0.189 bp |
| C, desk net per usable matched session | −0.031 bp, 154 matches on 151 dates, t −0.19 | +0.006 bp, 158 matches on 146 dates, t +0.06 |
| C, desk net per executed trade | −0.053 bp, 90 trades, t −0.20 | +0.012 bp, 75 trades, t +0.05 |

C priced both requested controls for every H1 trade in each window. The co-trade H1 − B means were
+0.528 and +0.396 bp with t values of +0.76 and +0.48. In development the comparison changes sign
when the registered daily series also includes days on which only one rule trades. Excluding the
best validation spread day, 2022-09-28, takes the validation daily spread to −0.088 bp.

| Window and series | Best date and bp | Worst date and bp | Mean ex best | Mean ex worst | Leave-one-year-out t range |
|---|---|---|---:|---:|---|
| Dev H1 trade | 2016-08-26, +9.302 | 2012-06-08, −5.636 | −0.165 | +0.031 | [−0.64, +0.37] |
| Val H1 trade | 2022-09-28, +14.336 | 2022-06-01, −10.261 | −0.230 | +0.086 | [−0.21, −0.01] |
| Dev B trade | 2015-02-20, +9.207 | 2018-10-03, −7.188 | −0.024 | +0.112 | [−0.47, +0.66] |
| Val B trade | 2022-07-06, +10.266 | 2022-09-28, −14.499 | −0.192 | −0.003 | [−0.41, −0.31] |
| Dev C trade | 2013-02-25, +9.143 | 2018-05-29, −11.827 | −0.157 | +0.079 | [−0.52, +0.46] |
| Val C trade | 2021-03-04, +8.305 | 2020-05-07, −6.338 | −0.100 | +0.098 | [−0.48, +0.83] |
| Dev H1 − B daily | 2018-10-03, +14.213 | 2016-12-09, −10.763 | −0.123 | +0.006 | [−0.57, +0.21] |
| Val H1 − B daily | 2022-09-28, +28.836 | 2022-03-02, −16.284 | −0.088 | +0.138 | [+0.11, +0.31] |

| H1 year | Trades | Desk net/trade (bp) | H1 year | Trades | Desk net/trade (bp) |
|---|---:|---:|---|---:|---:|
| 2011 | 9 | +0.377 | 2017 | 18 | −0.061 |
| 2012 | 4 | −2.753 | 2018 | 22 | −0.118 |
| 2013 | 6 | −0.066 | 2019 | 21 | −0.014 |
| 2014 | 8 | +0.014 | 2020 | 23 | +0.085 |
| 2015 | 5 | −0.196 | 2021 | 20 | −0.089 |
| 2016 | 5 | +1.866 | 2022 | 15 | −0.231 |

| Registered gate | Result |
|---|---|
| 1 · Development positive mean and t ≥ 1.5 | **Fail.** −0.0422 bp per trade, t −0.14. |
| 2 · Positive development H1 − B per eligible expiry | **Fail.** −0.0490 bp per eligible expiry. |
| 3 · Positive validation mean | **Fail.** −0.0454 bp per trade. |
| 4 · Outside-month-end and both directions | **Not applicable.** Gates 1–3 failed. Development means were −0.124 bp outside E−3 through E, −0.524 bp long and +0.338 bp short. |
| 5 · L1 promotion and holdout | **Not reached.** The holdout remains unspent. |

## Diagnostics and secondary tests

| Series group | Dev H1 trades / net bp | Dev B trades / net bp | Val H1 trades / net bp | Val B trades / net bp |
|---|---:|---:|---:|---:|
| Standard | 28 / +0.172 | 64 / +0.434 | 14 / −1.504 | 39 / −0.948 |
| Friday | 24 / −0.757 | 30 / −0.030 | 10 / −0.129 | 21 / +0.289 |
| Monday–Thursday | 25 / +0.404 | 28 / −0.734 | 55 / +0.341 | 72 / +0.222 |

The Wednesday group had positive H1 means in both windows. The combined standard and Friday group
had negative H1 means, which provides little support for stronger pinning in the groups identified
as allowing contrary instructions. The grouping follows the registration's reading of the exchange
rules. [Gemini Deep Research #18 summary](../../../lit/gemini_app/options_flows_2026-12-05.md)

| Month-end split | Priced eligible | H1 all · long · short (bp/trade) | B all · long · short (bp/trade) |
|---|---:|---|---|
| Dev inside | 48 | +0.268 · −0.360 · +0.757 | −0.353 · −0.260 · −0.507 |
| Dev outside | 147 | −0.124 · −0.566 · +0.228 | +0.178 · −0.226 · +0.669 |
| Val inside | 37 | +0.830 · +1.569 · −0.016 | −0.396 · +0.053 · −1.551 |
| Val outside | 164 | −0.251 · −0.847 · +0.309 | −0.047 · +0.056 · −0.178 |

Across all priced expiries H1 longs averaged −0.524 and −0.351 bp (34 and 39 trades), and shorts
averaged +0.338 and +0.253 bp (43 and 40 trades). The positive validation result inside the window
was concentrated on longs. The development month-end contribution came from shorts.

- **Sign test.** H1 finished strictly closer to its strike on 34/77 development trades (44.2%)
  and 26/79 validation trades (32.9%). B finished closer on 47/122 (38.5%) and 48/132 (36.4%).
  H1's mean absolute distance increased by 0.0485 and 0.0690 points, against increases of 0.0447
  and 0.0586 for B. Against a strict-closer probability of one half, the exact two-sided p values
  were 0.362 and 0.003 for H1, and 0.014 and 0.002 for B. The paired two-sided exact p values on
  co-trade discordances were 0.362 and 0.383. H1's development t of −0.14 misses the registered
  anti-pinning threshold of −1.5. Starting close to either strike can produce wider closing
  distances under ordinary intraday volatility.
- **Scheduled events and roll week.** On FOMC minutes days, H1 averaged +1.451 bp on five
  development trades and +1.698 bp on ten validation trades. On 13:00 coupon-auction days it
  averaged −0.388 bp on nine and +0.934 bp on 29. There were zero eligible standard expiries in
  the calendar weeks of the volume-front rolls. These are descriptive splits.
- **OI revisions and extract truncation.** Timely revised OI changed the chosen strike once per
  window, on 2017-08-25 and 2020-10-09. The truncation flag applied to 13 and 22 eligible days, with
  three and nine H1 trades. Their H1 means were −2.188 and +0.320 bp. The other days yielded +0.045
  and −0.092 bp. A different OI ranking near a truncated boundary remains possible with full chains.
- **Dominance and earlier-share terciles.** The Gemini dominance screen qualified four development
  days and nine validation days, with three and six H1 trades averaging +3.311 and −1.177 bp net.
  I required four observed neighbors on each side. The share denominator is the sum of observed
  OI in the extract band. The low, middle and high share terciles averaged −0.106, +0.515 and
  −0.475 bp in development and −0.729, +1.348 and −0.823 in validation. Earlier-share thresholds
  used strictly past observations. The ordering gives little support for a larger pin at higher
  observed OI concentration.
- **Portfolio fit.** H1 and reconstructed intraday EOM-1 positions had daily correlations of
  −0.054 and +0.002 on expiry dates, with 12 and 10 jointly active days. The EOM-1 long applies
  from the session after its E−3 close entry through its month-end exit. Available front/second
  bars supplied both marks for 142 of 151 candidate months in the extract. OFI-1b correlation is
  unavailable because this extract omits tick-rule signed flow and UB. [EOM-1 rule](../../EOM-1/FINAL.md)
  [OFI-1b rule](../../OFI-1/FINAL.md)

| Development secondary | Trades | Gross bp/trade | Net bp/trade | Stress bp/trade | NW t | One-sided p | Holm p |
|---|---:|---:|---:|---:|---:|---:|---:|
| S1 · Noon | 80 | −0.220 | −0.302 | −0.649 | −1.88 | 0.970 | 1.000 |
| S2 · OI-weighted | 72 | +0.195 | +0.119 | −0.203 | +0.32 | 0.376 | 1.000 |
| S3 · Include event days | 137 | +0.242 | +0.160 | −0.188 | +0.80 | 0.211 | 1.000 |
| S4 · Standard only | 28 | +0.254 | +0.172 | −0.168 | +0.45 | 0.326 | 1.000 |
| S5 · ZF | 88 | +0.120 | +0.061 | −0.256 | +0.31 | 0.379 | 1.000 |
| S6 · Five-session OI increase | 68 | −0.255 | −0.337 | −0.685 | −1.12 | 0.868 | 1.000 |

The family has six Holm tests. There are seven evaluated rule variants including H1, plus two
benchmarks, in twelve candidate-window records. S2 excluded 15 development dates during warm-up.
The detailed year, group, side, concentration, and exclusion tables are in the results file.
[Results](results.json) · [Trial records](trials.jsonl)

## Extract issues and verification

- The extract has 386 distinct development expiry dates, including 384 dates in the CME session
  table against 383 sessions in the registration. The counted calendar-eligible totals still
  reconcile to 202 and 207. On 2011-03-25 the extract lists OZNJ1 and ZN4H1 on the same underlying.
  Only the standard series had timely prior OI, so the listed overlap counts as one standard day.
  The two June/August 2017 ZN dates with dual underlying definitions had a single active underlying
  in the prior rows. The June date was excluded from H1 by the event calendar.
- Seven development dates and four validation dates passed the definition-based calendar screen
  and had only early session closes. They had no permissible exit mark. Validation also lost
  2020-02-28 to missing decision and fill bars and 2020-07-01 to the missing June 30 settlement.
  All 396 priced eligible dates used the primary decision, entry and exit bars. One priced
  validation date had no candidate and was flat.
- The flagged OI reference precedes the previous regular bar session for 2014-09-26 and 2020-02-28.
  I retained the registered flag-based lookup and logged both gaps. ZN had no late first receipts
  among the checked rows. ZF lost 15 calendar-eligible development dates entirely to late receipts
  and one to missing prior OI. The ZF calendar-eligible development rows included 116 late first
  receipts. [Open-interest panel report](../../../data_reports/zn_option_oi.md)
- The underlying and front/second panels matched all 1,203,520 overlapping ZN and 1,185,828 ZF
  OHLCV records. Both panels are from the same vendor. The 14:59 close is a last-trade proxy for
  the exit, with actual fills and the exchange settlement print outside the extract's evidence.
- The causal replay corrupted 262,948 price bars starting at or after 10:00 on expiry days. K*, the
  band decision and the side stayed identical. It also corrupted 98,949 OI rows older than the
  designated prior session and injected two timely-looking rows dated on or after expiry. H1 was
  unchanged. The synthetic fixture verified acceptance at exactly 10:00 and exclusion one
  nanosecond later, so the empty real ZN late-row case still has a boundary test. A separate
  vectorized reconstruction matched both rules on 396 priced dates and reproduced the two HAC
  spread statistics. Both registered windows passed the extract cutoff checks.

## Relation to the evidence and round 2

Ni, Pearson and Poteshman (2005) found strike clustering in U.S. equity closes on option expiry
dates. Golez and Jackwerth (2012) studied S&P 500 futures and found attraction toward at-the-money
strikes on serial option expiry days, with delta hedge rebalancing and early exercise as mechanisms.
OPX-1 asks whether lagged, unsigned listed Treasury OI identifies a directional intraday trade and
beats a contemporaneous small-OI strike. The two near-zero gross means and the negative development
spread give weak support for transferring those results to this rule. [Ni, Pearson and Poteshman](https://ideas.repec.org/a/eee/jfinec/v78y2005i1p49-87.html)
[Golez and Jackwerth](https://ideas.repec.org/a/eee/jfinec/v106y2012i3p566-585.html)

Gemini Deep Research #18 reported finding no Treasury-specific pinning estimate and emphasized
uncertainty about dealer gamma. Its dominant-strike calibration suggested 0.25–0.50 bp gross on a
small subset. In the registered dominance split, the development gross mean was +3.393 bp across
three trades and the validation gross mean was −1.096 bp across six. These counts give a weak
basis for a general claim about dominance. Listed OI gives the magnitude of open positions but
leaves dealer net exposure and intraday changes unobserved. [Gemini Deep Research #18 summary](../../../lit/gemini_app/options_flows_2026-12-05.md)

The registered gates leave OPX-1 at rejection. If the owner commissions another round, I would
first reconcile the ambiguous calendar and definition dates and verify coverage on full option
chains. A new registration could pre-match high- and low-OI strikes on opening distance, side and
strike spacing, define a closing-distance estimand alongside tradable P&L, and identify signed
positioning where the data permit. The replication should preserve the unused holdout for the
registered decision process and use a fresh window for a newly selected rule. The Wednesday
subgroup and the reversed side remain descriptive findings in this run.

## Reproduce

With `USTALPHA_DATA_DIR` pointing to the frozen OPX-1 extract, run the study from the worktree root.
`--self-test` runs the synthetic checks alone. The study writes its JSON and JSONL beside the script.

```sh
uv run --locked python research/signals/OPX-1/codex/study.py
```
