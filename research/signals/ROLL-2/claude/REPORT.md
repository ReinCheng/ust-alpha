# ROLL-2 (H1) and RREV-1 (H2), round 1: Claude

Run `claude-r1-20261206`. Code: `study.py` (sha256 in `results.json` and `trials.jsonl`). Decision cost
`spread-v1`, stress `tick-v1` on both outright legs, desk view `desk-v1` at USD 3k DV01 per order
(four orders a roll). Units: bp of yield of the front leg per unit (USD 3k DV01 per leg);
USD = 3,000 × bp. Every number below is in `results.json`.

**Verdicts (L1): H1 (ROLL-2) reject: kill 1, a near miss (NW t 1.39 against 1.5). H2 (RREV-1)
reject: kills 1, 2, 3 and 5.**

## (a) What I did, and deviations

1. **Calendar and pairs.** `rolls()` was checked row by row against `roll_schedule` (FND by the CBOT
   rule, `add_business_days`). Symbols, previous FND, FND−10 and FND−2 matched for all six roots.
   TN has 28 rolls, from 2016-02. Its 22 earlier rolls have no definitions, because the TN code was
   a different contract then. Ticks were checked by instrument id and symbol against
   `instruments()`, and each definition was live on FND−10. Every ZN, ZB and UB listed spread ticks
   1/128.
2. **Day table per roll pair.** Rows are tagged by `fnd`, so a return never mixes two pairs.
   Instrument ids are asserted per leg. Columns: C1 marks (`c1_marks`: the 14:59 bar, else the last
   bar 14:00-14:58) of the spread, front and next; the settlement spread SS = settle(front) −
   settle(next); open interest with `open_interest_at`. The mark M is level (a) listed C1, else
   level (b) SS. The quality `exclude` day 2014-10-03 gets no level-(a) mark; it touches no window.
3. **Definition 3 (price convention).** Checked before scoring (see (d)). The listed spread is
   front minus next in every root, so no marks were negated.
4. **Entry and exit.** Entry FND−10, exit FND−2, each with the latest-earlier fallback of definition
   7. No entry or exit had to move. The two day-after-Thanksgiving exits (2010-11-26 and 2021-11-26)
   had a CME settlement and used SS at level (b), as the README says. Units use P_f(e) (front C1,
   else front settlement) and the fixed durations. Costs come from `spread_v1_bp`, the stress from
   `tick_v1_legs_bp`, and the desk view is four orders from `desk_cost.toml`. That per-order value is
   never written.
5. **H2.** s = SS(FND−11) − SS(FND−16), with the latest-earlier fallback. Position −sign(s); s = 0
   means no trade, and the roll is listed with that reason. A guard moves the signal before the entry
   if the entry itself moved; it never triggered. Checked with `settle_at`: no signal settlement was
   received after the 15:00 entry.
6. **Statistics.** By root and pooled per contract-roll. The inference series is the roll date (mean
   of the roots trading on each FND), with NW lag max(floor(4(T/100)^(2/9)), 2). Development and
   validation are kept separate. Also reported: concentration, by year, the two development halves,
   benchmarks (b)-(e), diagnostics, the six secondaries with Holm, and kill criteria.
7. **Causality self-checks** (ZN, ZB, UB, all pass):
   - Every bar from 15:00 of the exit session, and every settlement and OI value after it, was
     replaced by noise. Roll set, entries, exits, levels, signals, positions and H1/H2/S1/S4 P&L were
     unchanged.
   - Every settlement dated FND−10 or later was corrupted. The H2 and R2 signals were unchanged.
   - Every OI value published at or after the entry was corrupted. S2's share was unchanged.
   - In-scope rolls equal traded plus listed, asserted by window and root. Every H1 roll traded;
     H2's listed rolls are all "s = 0".

**Deviations and interpretation choices** (none changes a decision):

- **Gates (b) and (d).** Computed as the settlement-marked rule's net minus the mean of its two
  controls' net, each control paying its own `spread-v1` cost, so the cost nearly cancels. A stricter
  version, where the controls pay no cost, is also reported (gate b 0.420 bp, t 1.85).
- **Kill 3 of H2.** Judged on g2_dn net of `spread-v1` (−0.189 bp). The literal gross statistic is
  also negative (−0.098 bp), so the verdict is the same either way.
- **Settlement-marked rules and controls.** These use the front's settlement at their own entry as
  P_f.
- **`trials.jsonl`.** One record per variant, window and metric: net, gross and NW t, i.e. three
  lines per variant-window. For the `B/non-roll` ids, "net" is the gate statistic.
- **Deflated Sharpe.** Computed on the development roll-date Sharpe ratios (five rules for ROLL-2,
  three for RREV-1). H1's value (0.00) is not informative. S4's cost is deterministic and its gross is
  about zero, so its roll-date Sharpe is about −2.2. That inflates the cross-trial variance and with
  it the expected maximum.

## (b) Results

### H1, short the spread FND−10 → FND−2 (ZN, ZB, UB)

| window | contract-rolls | gross bp | cost bp | net bp | net USD/roll | roll dates | net NW t | sd of roll-date series | annual Sharpe |
|---|---|---|---|---|---|---|---|---|---|
| development | 102 | 0.189 | 0.090 | **0.099** | 296 | 34 | **1.39** | 0.447 | 0.44 |
| validation | 48 | 0.159 | 0.086 | **0.074** | 221 | 16 | **0.84** | 0.290 | 0.51 |

- **In spread ticks** (short = fall), mean gross: development 2.7 ticks (ZN 4.7, ZB −0.8, UB 4.2);
  validation 3.5 ticks (ZN 2.4, ZB 0.6, UB 7.6).
- **By root, net bp:**
  - development: ZN 0.318, ZB −0.089, UB 0.067;
  - validation: ZN 0.085, ZB −0.023, UB 0.159.
- **Medians are small:** net 0.035 bp in both windows. Development hit rate 64%.
- **Halves (development):**
  - 2010-2014: 0.176 bp, t 1.52;
  - 2015-2018: **0.012 bp**, t 0.14.
- **Concentration (development).** The best roll date is 2011-02-28 (+1.65 bp; the ZN spread fell
  44 ticks, which is 4.6 bp of ZN yield). The mean without it is 0.052 bp. The worst is 2015-02-27
  (−1.45 bp; the ZB spread rose 96 ticks); the mean without it is 0.146. The leave-one-year-out t
  ranges from 0.85 (2011 dropped) to 1.99.
- **By year (roll-date mean bp):**
  - 2010 0.24, 2011 0.55, 2012 0.00, 2013 −0.14, 2014 0.26, 2015 −0.23, 2016 0.11, 2017 0.08,
    2018 0.09;
  - validation: 2019 0.21, 2020 −0.21, 2021 0.04, 2022 0.26.
- **February and May 2020, net bp:**
  - February: ZN +0.22, ZB −0.31, UB +0.40;
  - May: ZN −0.68, ZB −0.18, UB −0.07.
- **Stress (`tick-v1` on two legs):** development −0.157 bp (t −2.28); validation −0.164.
- **Desk view (USD 3k DV01 per order, four orders):** development net 0.102 bp (t 1.41); validation
  0.072 bp.
- **Inference sensitivity** (same series): iid t 1.29; NW t at lags 1-4: 1.36, 1.39, 1.39, 1.42.
  The kill-1 miss does not depend on the lag choice.

### H2, fade SS(FND−11) − SS(FND−16) over the same hold

| window | traded rolls | gross bp | net bp | roll dates | roll-date net bp | NW t | sd of roll-date series |
|---|---|---|---|---|---|---|---|
| development | 69 of 102 (33 s = 0) | 0.011 | **−0.097** | 34 | −0.068 | **−0.48** | 0.777 |
| validation | 35 of 48 (13 s = 0) | −0.164 | **−0.257** | 16 | −0.212 | **−3.15** | 0.311 |

- **By root, net bp:**
  - development: ZN −0.029, ZB −0.222, UB −0.091;
  - validation: ZN −0.254, ZB −0.129, UB −0.431.
- **2015-2018 net:** −0.157 bp.
- **Validation is negative in every year.**
- **The sign is wrong.** In validation the pre-window move *continues* (t −3.15). Validation is a
  veto, not a finding, so this is a post-hoc observation, not a result.

### Benchmarks

| | development | validation |
|---|---|---|
| (b) H1-settle net | 0.097 (t 1.42) | 0.062 (t 0.75) |
| (b) non-roll controls, short spread, net | −0.414 (t −1.83) | −0.149 (t −1.28) |
| **(b) gate: H1-settle − controls** | **0.511 (t 2.24)** | 0.211 (t 1.54) |
| (d) H2-settle net | −0.098 (t −0.49) | −0.231 (t −2.69) |
| (d) non-roll controls, reversal rule, net | −0.486 (t −3.83) | −0.182 (t −2.70) |
| **(d) gate: H2-settle − controls** | **0.395 (t 1.88)** | −0.029 (t −0.26) |
| **(e) drift-neutral H2, net** (gross) | **−0.189 (t −1.71)** (−0.098) | −0.198 (t −2.44) (−0.120) |
| (c) ZT H1 net / H2 net | −0.072 / −0.623 | 0.289 / −0.473 |
| (c) ZF H1 net / H2 net | 0.199 (t 1.46) / −0.500 | 0.035 / −0.600 |
| TN (reported) H1 net / H2 net | −0.070 / −0.020 | −0.031 / −0.436 |

- **Both gates pass for the wrong reason.** They pass because the non-roll controls lose, not
  because the roll rules earn. In non-roll months the spread *rises* over L−10 → L−2 (the
  delivery-option and carry drift the README expected against H1). The spread's five-day move also
  continues rather than reverses (momentum). H1 earns about the same as zero plus its cost. The
  roll window only removes a drift that the non-roll window has.

### Diagnostics

- **Per step** (development, roll-date mean of the long-spread move, bp):

  | step | long-spread move | NW t |
  |---|---|---|
  | FND−10→9 | −0.008 | |
  | FND−9→8 | +0.070 | |
  | FND−8→7 | −0.042 | −2.7 |
  | FND−7→6 | +0.020 | |
  | FND−6→5 | **−0.080** | **−4.5** |
  | FND−5→4 | **−0.102** | **−2.8** |
  | FND−4→3 | −0.059 | −1.9 |
  | FND−3→2 | +0.012 | |

  The steps sum to H1's gross. The fall sits where open interest migrates. In validation the
  pattern is weaker: FND−7→6 −0.087 (t −4.0) and FND−3→2 −0.092. Settlement-only steps agree.
- **Open-interest migration** (front share of front + next, development, ZN):

  | FND−10 | FND−7 | FND−5 | FND−4 | FND−3 | FND−2 | FND+1 |
  |---|---|---|---|---|---|---|
  | 0.968 | 0.940 | 0.859 | 0.734 | 0.524 | 0.274 | 0.060 |

  ZB and UB are similar. Validation rolls earlier: 0.29 at FND−3 and 0.11 at FND−2. The roll is
  inside H1's window, about three-quarters of it between FND−5 and FND−2.
- **Marks.** On rolls with every mark at level (a), H1 net is 0.098 bp (t 1.00, development) and
  0.056 bp (t 0.28, validation). Settlement marks only give 0.097 bp (t 1.42) and 0.062 bp. The
  listed marks and SS give the same answer.
- **Level bet.** Roll-date H1 gross regressed on the ZN front yield change over the window:
  - development: β −0.016 bp per bp (NW t −2.3), R² 0.14, intercept 0.128 bp (t 2.2);
  - validation: β −0.011 (t −3.8), R² 0.24.

  A small but significant duration exposure: when yields rise, the spread rises. Diagnostic only.

### Secondary family (development, Holm one-sided within each hypothesis)

| test | net bp | roll dates | NW t | Holm p |
|---|---|---|---|---|
| S1 peak FND−5→FND−2 | 0.060 (gross 0.150) | 34 | 1.06 | 0.59 |
| S2 late roll (OI share above expanding median) | −0.045 | 22 | −0.29 | 1.00 |
| S3 TN | −0.070 | 12 | −0.34 | 1.00 |
| S4 index minute 14:54→15:04 FND−3 | −0.105 (gross −0.002) | 29 | −12.3 | 1.00 |
| R1 sized | −0.238 | 26 | −1.15 | 1.00 |
| R2 signal FND−21→FND−11 | −0.115 | 34 | −1.25 | 1.00 |

None passes. S4's gross is zero to three decimals: the spread does not move in the index-roll
minutes.

### Kill criteria

| | H1 (ROLL-2) | H2 (RREV-1) |
|---|---|---|
| 1 development net > 0 and NW t ≥ 1.5 | 0.099 bp, **t 1.39 → reject** | −0.097 bp, t −0.48 → **reject** |
| 2 2015-2018 net > 0 | 0.012 bp → pass (t 0.14) | −0.157 → **reject** |
| 3 H1: gate (b) > 0 / H2: drift-neutral (e) > 0 | 0.511 (t 2.24) → pass | −0.189 → **reject** |
| 4 H1: ZN and ZB+UB gross same sign / H2: gate (d) > 0 | 0.478 and 0.045 → pass | 0.395 (t 1.88) → pass |
| 5 validation net > 0 | 0.074 (t 0.84) → pass | −0.257 (t −3.15) → **reject** |
| 6 stress `tick-v1` legs > 0 | −0.157 (would cap at watch) | −0.363 |
| verdict | **reject** | **reject** |

**Power.** The prior sd of the roll-date series was 0.29 bp. The measured sd for H1 is 0.447 in
development (1.54 × the prior) and 0.290 in validation. For H2 it is 0.777 in development (2.7 ×; s =
0 often leaves one root on a date) and 0.311 in validation. Per-root sds of the eight-session move
are ZN 0.93, ZB 0.73 and UB 0.27 bp, against a prior of 0.4/0.3/0.3. Cross-root correlations are
ZN-ZB 0.10, ZN-UB 0.07 and ZB-UB 0.45, against a prior of 0.5. So the development MDE at t 1.5 is
0.115 bp net, not 0.075. H1's measured 0.099 bp is near the prior's MDE but below the realised one.
A true H1 net of about 0.07-0.10 bp is consistent with both windows and is not detectable with 34
roll dates. My uncertainty: the development mean has a standard error of about 0.07 bp. The 95%
interval runs from about −0.04 to +0.24 bp net. H1's gross is about 2-4 spread ticks, close to the
README's expected 0-0.15 bp.

## (c) Comparison with the literature

I had no network access. The sources are as summarised in the README's "Literature checked"; I did
not re-read them.

- **Berg and Stemp (OFR blog, 2026-08-19).** They write that asset managers roll in the 10 trading
  days before FND and that the next contract richens as they roll. Our data agree on timing and
  direction: open interest leaves the front between FND−7 and FND−2, and the spread falls during
  FND−6 → FND−3 (t −4.5 and −2.8 on two steps). But the effect is 2-4 spread ticks gross. It is
  about one tick net in ZN and negative in ZB, and it is smaller than the spread's own noise
  (single-roll moves of 40-100 ticks, probably cheapest-to-deliver events; not verified).
- **Barth and Kahn (OFR WP 21-01).** About 2.6% of open interest goes to delivery, and futures
  richness is "much smaller for bond futures". This fits: the front's OI share at FND+1 is about 6%
  (2010-2018) and 2% (2019-2022), and ZB, the purest bond root, shows no H1 effect at all.
- **Bessembinder et al. (JFE 2016).** Predictable rolls attract liquidity. This is consistent with
  an effect that barely exceeds one spread tick and does not survive a legged execution. Their
  resiliency channel (H2) is not supported. The pre-roll move does not reverse; if anything it
  continues, in roll and non-roll months alike.
- **CME (Gholizadeh and Narayanan, 2018) and Quantitative Brokers (2024)** remain unread. The README's
  search summary ("the spread tends to fall over a ten-day roll period") agrees in sign with H1's
  gross.

## (d) Data problems

- **Price convention (definition 3): front minus next, confirmed.** Tested on development sessions
  with a 14:59 spread bar (ZN 463, ZB 384, UB 210). The median of (listed C1 − SS) is 0.0 outright
  ticks in every root, and 99.1-100% of sessions lie within one outright tick. The median of
  |listed + SS| (the opposite convention) is 69-120 outright ticks. The listed spread's own CME
  settlement equals SS (median 0) on all 2,130 comparable days per root.
- **Liquidity of the listed spread, FND−10..FND−2, 14:00-14:59:**

  | | development | validation |
  |---|---|---|
  | sessions with a 14:59 bar (ZN / ZB / UB) | 68% / 56% / 47% | 76% / 64% / 69% |
  | median bars in the hour (ZN / ZB / UB) | 19 / 10 / 6 | 46 / 16.5 / 45 |

  The spread trades 3.7×, 4.1× and 9.3× the next outright's volume in that hour (development
  median). It trades on the full 1/128 grid: about half of its prices are odd 128ths. Entry marks at
  level (a) in development: ZN 94%, ZB 100%, UB 71%. The rest are SS.
- **Settlements are on the outright grid.** ZN is on 1/64; ZB and UB are on 1/32, which is four
  spread ticks. So level-(b) marks carry up to ±2 spread ticks of rounding in ZB and UB. H2's signal
  is often exactly zero: 18 of 34 UB and 15 of 34 ZB development rolls are untraded. This is a
  design weakness of H2, not a data error.
- **Settlements before 2016 carry no final flag.** `settle_px` is then the last value received. Here
  `settle_at` is the last receipt time, often a re-broadcast one to three days later. Even by that
  conservative time, every H2 signal value was received before the 15:00 entry.
- **Other.**
  - The MDP 2 era (before 2015-11-20) may put spread-leg prints in outright bars. This affects
    only P_f and the stress, not the listed-spread marks.
  - TN does not exist before 2016.
  - Two single-roll outliers dominate the development tails: ZN 2011-02 (−44 ticks) and ZB 2015-02
    (+96 ticks). Listed marks and SS agree on both, so they are real moves, not bad prints.

## (e) What I would change in round 2 (development only, at most ten variants)

1. **H2's signal.** Use the listed spread's C1 marks, not SS, so ZB and UB are not zeroed by the
   1/32 settlement grid. Also test the *continuation* sign as a new, separately counted hypothesis.
   It would be no rescue of H2: the non-roll (d) controls already show five-day spread momentum
   (t −3.8).
2. **H1 on the migration window FND−6 → FND−3** (pre-declared from the OI curve, which is
   mechanism-driven), with the drift of benchmark (b) subtracted as a carry/option-decay term. The
   gate shows a structural upward drift of about 0.3-0.4 bp per eight sessions that H1 fights.
3. **A carry-adjusted spread** (implied repo of each leg), to remove the measured level beta and
   the drift.
4. **A robust location estimate** (Huber or a trimmed mean) beside the mean. The cheapest-to-deliver
   event rolls (ZN 2011-02, ZB 2015-02) decide the sign of whole years.
5. **ZN and UB only.** ZB has no effect in either window. This would be a stated, separately counted
   variant, because it is chosen after seeing the data.

## (f) In plain words

Big funds hold long Treasury futures and must switch from the expiring contract to the next one in
the two weeks before delivery. The idea was that this pushes the price gap between the two
contracts down, and that a desk betting on that fall could earn money. The gap does fall a little
while the funds switch: about three of its smallest price steps over eight days, worth roughly USD
300 per roll per USD 3,000 of risk after the exchange-spread cost. But the gap swings far more than
that from one quarter to the next. The gain is not statistically reliable: it comes mostly from one
quarter in 2011 and is almost zero in 2015-2018. It disappears if each leg is traded separately.
The second idea, that a move just before the switch snaps back during it, is wrong: such moves
tend to keep going. Both ideas are rejected at this stage.
