# SUP-1 · Claude, round 1 (run `claude-r1-20261204`)

Signal: the 12-month change in privately held duration supply (ten-year equivalents net of SOMA, to
GDP) sizes a DV01-neutral long-ZN / short-ZT position, held one month. Pre-registration:
`research/signals/SUP-1/README.md` with Amendment 1. Code: `study.py` (deterministic, one command, about
15 s). Numbers: `results.json`. Trials: `trials.jsonl` (20 records, 7 variants).

All P&L figures are yield bp per month per unit. One unit is USD 3k DV01 per leg, legs summed. Costs
are `desk-v1` at USD 3k DV01 per order; the stress is `tick-v1`.

## (a) What I did, and every deviation

1. **Marks** (PROCESS 2b, C1). The 15:00 mark is the close of the last 1-minute bar starting
   14:00-14:59 New York on the session's calendar day; it is the 14:59 bar when that bar exists. The
   grid holds the sessions on which ZT, ZF, ZN and ZB all have a mark of the extract's front
   contract. That is 3,141 of 3,238 sessions; the other 97 are listed in `results.json`. Most are
   holidays and half days, plus the 2018-08-05 Sunday row and 2020-06-30. Ticks are looked up by
   instrument id, symbol and date together.
2. **Returns.** Single-contract returns over consecutive grid marks: (P_i/P_{i-1} − 1)·1e4/D, with
   D = 1.9, 4.1, 6.3 and 11.5. A leg rolls at the 15:00 mark of the last grid session before the
   extract's front switches. No return spans two contracts; the code asserts this.
3. **Decisions.** A decision is the last grid session of each month. At 15:00 New York it takes the
   latest supply row with `mspd_published` at or before that time. The code asserts that this row
   is month m−1's statement for every decision. X_m = R_{m−1} − R_{m−13} on `ratio_private`.
   z_m = X_m / sd(X) over earlier decisions only (ddof 1; at least 36 values). The first X is the
   decision of 2004-08 (statement 2004-07), which leaves 70 earlier values at 2010-06. The target is
   clip(z, −1, 1), and the position trades only when |target − held| ≥ 0.25, starting flat.
4. **Costs.** A weight change of |Δw| pays |Δw| orders on each leg. A roll pays |w_old| + |w_new|
   orders on the rolling leg, which equals 2|w| when the weight does not change at that mark. The
   stress is one tick plus USD 2.50 per contract per round trip, on both legs.
5. **Statistics.** I report per window, never pooled. Newey-West lag = max(floor(4(T/100)^(2/9)), 2),
   which is 4 in development and 3 in validation. Concentration, by year, benchmarks (a)-(c), the
   diagnostics, the 5-test secondary family (Holm, one-sided p from the NW t), and the deflated
   Sharpe across the 7 evaluated variants are all in `results.json`.
6. **Causality self-check (passed).** At each of the 151 decisions I randomised two kinds of input:
   every later 15:00 mark of all contracts, and every numeric field of supply rows not yet published.
   For every variant, X, z, the held weight and the session position path up to the cut were
   unchanged. That is 1.43 million position values compared. Returns up to the cut were also
   unchanged. The check also asserts that the corruption does change later X, so it can bite.
7. **Month identity.** 151 calendar months = 150 scored + 1 listed. The listed month is 2022-12, the
   last decision, which has no later mark because the 2023 bars are removed. Development has 103
   months and validation 47.

Deviations and interpretations, all stated here:

- **D1, roll and trade at the same mark.** At a mark where a roll and a decision coincide, I charge
  |w_old| + |w_new| orders: close the old contract and open the new one at the new weight. I do not
  charge 2|Δw| + 2|w|. This happens on 25-33 of each root's 50 rolls, because the extract's rolls
  often fall on the last session of the month.
- **D2, decisions before the extract.** Decisions from 2003-08 to 2010-05 exist only to feed the
  expanding sd. Their dates are proxied by the month's last weekday. This cannot change anything,
  because each of them is asserted to use month m−1's statement.
- **D3, seven decisions moved earlier.** The decision moves to the previous session when one root
  has no 15:00 mark on the month's last session (C1). This affects 2010-12, 2013-11, 2014-11,
  2019-11, 2020-02, 2020-06 and 2021-05.
- **D4, sd convention.** In z = X/sd, X is not demeaned; the sd is the usual demeaned sample sd. I
  read section 1.6 that way.
- **D5, secondary test 3.** S3 uses the 12-month change of the private bill share,
  bills/(bills + nominal coupons), with the same z and band as H1 and the sign flipped. The README
  names the measure but not its transformation, so I kept H1's construction.
- **D6, secondary test 2.** S2 uses the mean and sd of R over earlier decisions, with at least 36
  values.
- **D7, curve vintage.** Durations come from the GSW curve usable at MSPD publication, which is 14-17
  days before publication (Amendment 1).
- **D8, POL-1 diagnostic.** The POL-1 position correlation is not computable here, because the
  extract has no EPU data (as the brief says). It is left for Claude's review.

## (b) Results and verdicts

**H1, desk net at USD 3k DV01 per order:**

| window | months | gross | net | NW t | Sharpe (ann.) | stress net | mean abs w | long / short | USD/month |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| development | 103 | +1.03 | **+1.01** | **1.14** | 0.45 | +0.89 | 0.59 | 89% / 11% | +3,038 |
| validation | 47 | +2.51 | **+2.48** | **2.00** | 0.84 | +2.35 | 0.80 | 89% / 11% | +7,437 |

**Concentration.**

- Development: best month +27.1, worst −34.7. The mean is +0.76 without the best month and +1.36
  without the worst. The leave-one-year-out t ranges from 0.36 to 1.69.
- Validation: best +26.6, worst −21.8, mean +1.96 / +3.01 without them, leave-one-year-out t 1.42 to
  2.74.

**Net by year:**

| year | 2010 | 2011 | 2012 | 2013 | 2014 | 2015 | 2016 | 2017 | 2018 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| net | −2.6 | +6.3 | +0.5 | −0.5 | −0.4 | +1.0 | −1.2 | +2.3 | +2.1 |

| year | 2019 | 2020 | 2021 | 2022 |
|---|---:|---:|---:|---:|
| net | +2.4 | −1.4 | +4.3 | +4.8 |

Turnover is very low: 11 trades in development and 12 in validation. Costs take about 0.02-0.03 bp
a month.

**Benchmarks** (net; reported, not tests):

| | dev net (t) | val net (t) |
|---|---:|---:|
| (a) zero | H1's own t above | |
| (b) static long curve at w = 0.589 | +1.16 (1.42) | +1.07 (1.00) |
| H1 − (b) | **−0.14 (−0.32)** | +1.41 (1.69) |
| (c) gross-supply rule (no SOMA netting) | +1.84 (1.51) | +0.94 (0.59) |
| H1 − (c) | **−0.83 (−1.03)** | +1.54 (1.47) |

**Diagnostics.**

- **Share of X from SOMA versus gross supply.** X = ΔR_gross − ΔR_SOMA exactly. In development the
  variance split is 52% gross and 48% SOMA, and the two components move against each other
  (ρ = −0.60). In validation it is 87% gross. On average, SOMA growth subtracted from X in 2011-2014
  and 2020-2022 and added to it in 2015-2019 (QT1, run-off).
- **ZT moved less than 1 bp in a month.** By year this happened in 0-8% of months over 2010-2019,
  33% in 2020 and 25% in 2021. The front end was rarely pinned in development.
- **Legs.** In development the gain came from the ZN leg (+1.34) against the ZT leg (−0.31). In
  validation the ZT leg earned +5.18 and the ZN leg lost −2.66: in 2022 the short-ZT side profited
  from the hikes.
- **Correlations.** H1 net has a correlation of 0.82 (development) and 0.86 (validation) with the
  static curve's net. H1's weight has a correlation of −0.34 with the gross rule's weight in
  development.

**Secondary family** (development only, desk net, Holm over 5):

| test | net | NW t | one-sided p | Holm p |
|---|---:|---:|---:|---:|
| S1 ZN outright | +1.33 | 0.86 | 0.195 | 0.584 |
| S2 level z | +1.96 | 1.42 | 0.078 | 0.326 |
| S3 bill share (opposite sign) | +0.68 | 0.85 | 0.198 | 0.584 |
| S4 ZF-ZB curve | −0.20 | −0.26 | 0.602 | 0.602 |
| S5 gross supply (= benchmark c) | +1.84 | 1.51 | **0.065** | **0.326** |

None passes Holm at 5%. S2 is degenerate: the private ratio stayed above its expanding mean by more
than one sd at every development decision, so S2 is a constant +1 long-curve position. That is
exactly benchmark (b) scaled by 1/0.589, and its t equals (b)'s t.

**Deflated Sharpe** (H1, development, 7 trials): the monthly SR is 0.129 against an expected maximum
of 0.088, giving DSR = 0.65.

**Verdicts on the kill criteria:**

1. **Development: reject.** The mean net is +1.01 > 0, but the NW t of 1.14 is below 1.5.
2. **Validation: pass.** The mean net is +2.48 > 0, with NW t 2.00.
3. **L1 → L2: not reached**, because criterion 1 failed.

Overall: **reject**. The card's falsifier (no gain over the static curve) also fails in development
(−0.14 bp, t −0.32), although it is not a kill criterion. In development, H1 is essentially a
part-time version of the static long-ZN/short-ZT (flattener) position: it is long the curve 89% of
months, and its net has a correlation of 0.82 with the static position's net.

## (c) Comparison with Greenwood and Vayanos (2014)

- **What the paper finds.** Greenwood and Vayanos (RFS 27(3), 2014) find that the *level* of
  maturity-weighted debt to GDP predicts *one-year* excess returns on long bonds, with stronger
  effects at longer maturities (1952-2007). The README cites +259 bp a year on the long bond for a
  one-sd rise.
- **The paper's own form cannot be tested here.** The level form is S2, and after 2010 it carries no
  information. Private duration supply per GDP rose to the top of its 2003-onward history and stayed
  there, so the level z was always above +1. Any level rule is then the unconditional long-curve
  position, which earned +1.2 bp a month in development (t 1.42). That return is consistent with a
  positive term premium during a period of high supply. With one regime, though, the supply
  explanation cannot be separated from the static position's average premium (the long end's term premium and carry).
- **Magnitude.** H1's development gross per unit of |w| is about +1.75 bp a month, or about 21 bp of
  yield a year per unit of DV01. That is of the same order as the paper's effect once 259 bp of
  long-bond return is converted to yield (at a duration of roughly 10-20). With about 8-10 bp of
  monthly noise, 100 months cannot distinguish it from zero or from the static curve. This matches
  the power note in README section 4.
- **The longer-maturity curve does not work.** S4 (ZF-ZB) earns −0.20 (t −0.26). The paper's
  stronger long-end effect does not appear at the monthly horizon.
- **SOMA netting adds nothing in development.** The paper ignores Fed holdings. Netting them out hurt
  in development (H1 − gross −0.83, t −1.03) and helped in validation (+1.54, t 1.47). Neither result
  is significant.
- **The pre-registered expectation had the sign wrong for 2010-2013.** The README (section 6)
  expected X to be low or negative in 2010-2014. In fact gross coupon issuance per GDP grew faster
  than QE2, the Twist and QE3 absorbed duration, so X stayed positive through 2013. H1 was long the
  curve (w = 1.0 in 2010, 0.65 in 2011, about 0.2 in 2012-2013) and turned short only in 2014 and
  2020. That 2011 long-curve exposure drove most of the development gain (+6.3 bp a month).

## (d) Data problems

- **Revised vintages.** GDP and the GSW curve are current vintages, not real time. Revisions can
  move R a little; the publication lags are modelled.
- **Modelled MSPD dates.** MSPD publication times are modelled (16:00 New York on the fourth
  business day), not taken from a release archive. The decision falls 3-4 weeks after publication,
  so a few days' error cannot change which statement is used.
- **Coupon schedule.** Durations use a regular coupon schedule, which approximates odd first coupons
  (data report). The curve is 14-17 days older than publication (Amendment 1). Both effects are small
  next to 12-month changes.
- **Marks.** There is no common 15:00 mark on 97 extract sessions (list in `results.json`). These
  include a Sunday-dated row on 2018-08-05 with no marks, and 2020-02-27/28 and 2020-06-30. Seven
  decisions moved one session earlier (D3).
- **C1 fallback.** The C1 fallback (a bar before 14:59) is used for 567-799 mark rows per root. Most
  are second-contract marks, which are used only for the roll-day stress cost and the next
  contract's starting price.
- **Supply table.** All checks pass: 233 contiguous statements from 2003-07 to 2022-11. In every row
  the SOMA as-of date is on or before e (0-6 days before), the GSW curve predates publication, the
  GDP quarter is usable in the decision month, and publication falls in month e+1. `ratio_private`
  and `ratio_gross` equal TYE/GDP exactly.

## (e) What I would change in round 2

- **Demean X.** Use z = (X − expanding mean)/sd. H1 as registered is long the curve 89% of the time,
  because private supply per GDP grew in most years. It therefore mostly re-earns the static term
  premium. A demeaned signal would ask the real question: does *faster than usual* supply growth
  beat the curve's average?
- **Match the paper's horizon.** Use 12 overlapping monthly positions, or a 12-month hold with Hansen-
  Hodrick errors.
- **Split by maturity bucket.** Compute supply by maturity bucket (key-rate ten-year equivalents),
  so that ZT-ZN responds to 2-10 year supply rather than the total.
- **Treat announced purchase paths separately.** Separate announced SOMA paths from realised
  holdings, since realised QE was largely priced at announcement.
- **Report a static-hedged return.** Report H1 minus β × static as an alpha, because the decision
  rests on the gain over (b).

## (f) In plain language

We asked whether a pattern helps when trading the gap between two- and ten-year Treasury futures.
When investors other than the Fed have to hold more long-term government debt than a year earlier,
does the ten-year then do better than the two-year over the next month? We measured that debt
carefully, bond by bond. We removed what the Fed owns, scaled by the size of the economy, and used
only figures that had been published at the time of each trade.

From 2010 to 2018 the rule made about one basis point a month after the desk's costs. That is too
little to tell apart from luck. It also made a little less than simply holding the same long-ten-year,
short-two-year position all the time, which the rule did in nine months out of ten anyway. From 2019
to 2022 it did better (about 2.5 bp a month), mostly by staying in the trade during the 2022 rate
hikes.

The pre-registered test was failed on the first period, so the signal is rejected as registered.
The idea behind it is not refuted. With only a few supply regimes since 2010, a monthly trade cannot
separate supply from the curve's ordinary drift.
