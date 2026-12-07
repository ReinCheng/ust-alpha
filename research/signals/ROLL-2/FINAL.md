# ROLL-2 (H1) and RREV-1 (H2) · Final (Claude, 2026-12-06)

**Decision: both `rejected`, stage closed, use none.** **ROLL-2** (short the listed
front-minus-next calendar spread of ZN, ZB and UB through the quarterly roll) fails kill criterion
1: +0.099 bp of front-leg yield a contract-roll after one spread tick and fees in development, NW t
1.39 on the 34 roll dates against the 1.5 gate, +0.012 in 2015-2018 and +0.074 in validation (t
0.84). **RREV-1** (fade the spread's move over the five sessions before the roll) fails kills 1, 2,
3 and 5: the pre-roll move continues instead of reversing (validation −0.257 bp a traded roll,
roll-date t −3.15). The two blind studies (Claude, Codex) agree roll by roll. The spread does fall
by two to three of its ticks while open interest leaves the expiring contract, but that is too small
to detect in 34 rolls and too small to pay for trading the two legs separately. The 2023-2026
holdout, never read for a calendar spread, stays unspent.

## What was tested

Pre-registration `README.md` (2026-12-06, level L1 on the fast track; no amendments), from the OFR
and Federal Reserve Board work on asset managers' long Treasury futures (Barth and Kahn 2021; Barth,
Kahn, Monin and Sokolinskiy 2024; Berg and Stemp, OFR blog 2026): long holders avoid delivery and
roll in the ten trading days before first notice (FND), so the expiring-minus-next spread should
cheapen over that window.

- **H1 (ROLL-2).** Short one unit (USD 3k DV01 of the front leg, the same contracts in the next
  leg) of the listed spread from the 15:00 mark of FND−10 to the 15:00 mark of FND−2 (the listed
  spread's C1 mark, else CME's settlement spread).
- **H2 (RREV-1).** Same rolls and hold; position −sign of the settlement spread's change from
  FND−16 to FND−11; no trade when it is zero.

Decision cost `spread-v1` (one listed-spread tick plus USD 2.50 per contract per leg, added to
`PROCESS.md` section 3 for this study); stress `tick-v1` on both outright legs (as if legged); desk
view `desk-v1` (four orders, reported only). Development: FND 2010-06-07..2018-12-31 (34 roll dates,
102 contract-rolls); validation 2019..2022 (16 dates, 48 contract-rolls); holdout 2023..2026-11-30
(declared, removed from the extract, not run at L1). Inference on the roll-date series (three roots
averaged per FND).

Kill criteria, H1: (1) development mean net ≤ 0 or NW t < 1.5; (2) 2015-2018 mean net ≤ 0; (3)
H1-settle minus the same window in the two non-roll months before (benchmark b) ≤ 0; (4) ZN and
ZB+UB gross of opposite signs; (5) validation mean net ≤ 0; (6) legged stress ≤ 0 caps at watch.
H2: (1), (2) and (5) as H1; (3) drift-neutral H2 (benchmark e) ≤ 0; (4) H2-settle minus non-roll
controls (benchmark d) ≤ 0.

## Studies

Claude and Codex, round 1 (2026-12-06), blind to each other, share no code and match on all 150
primary contract-rolls: the same entry and exit sessions and mark levels, the same H2 position on
every roll, gross, cost and net within 0.00005 bp (`review_r1.md`). Grok and Antigravity were not
dispatched (`pending_studies.toml` emptied, as for studies closed after a Fable review); no Fable
review of ROLL-2 was run. No round 2 (fast track: both studies reject in development).

## Key numbers (`review_r1.md`; `claude/REPORT.md`)

**H1 (ROLL-2), per contract-roll, bp of front-leg yield at `spread-v1`:**

| | development | validation |
|---|---|---|
| contract-rolls / roll dates | 102 / 34 | 48 / 16 |
| gross / cost / net | +0.189 / 0.090 / **+0.099** | +0.159 / 0.086 / **+0.074** |
| roll-date NW t; sd | **1.39**; 0.447 | **0.84**; 0.290 |
| net USD per contract-roll at 3k | 296 | 221 |
| annual Sharpe (roll-date series) | 0.44 | 0.51 |
| by root, net: ZN / ZB / UB | +0.318 / −0.089 / +0.067 | +0.085 / −0.023 / +0.159 |
| legged `tick-v1` stress | −0.157 (t −2.28) | −0.164 |
| desk view (`desk-v1`) | +0.102 (t 1.41) | +0.072 |

- Halves of development: 2010-2014 +0.176 (t 1.52), 2015-2018 +0.012 (t 0.14).
- Concentration: the best roll date, 2011-02-28 (+1.65), carries it; without it the mean is
  +0.052. Without the worst, 2015-02-27 (−1.45), +0.146. Leave-one-year-out t 0.85..1.99.
- Mean gross in spread ticks: 2.7 (ZN 4.7, ZB −0.8, UB 4.2).
- NW t at lags 1-4 is 1.36-1.42; the miss does not depend on the lag.

| H1 kill criterion | value | outcome |
|---|---|---|
| 1. development net > 0 and NW t ≥ 1.5 | +0.099, t 1.39 | **fails** |
| 2. 2015-2018 net > 0 | +0.012 | passes, barely |
| 3. benchmark (b) > 0 | +0.511 (t 2.24) | passes, because the controls lose |
| 4. ZN and ZB+UB gross same sign | +0.478 and +0.045 (ZB alone −0.023) | passes |
| 5. validation net > 0 | +0.074 | passes |
| 6. legged stress > 0 | −0.157 | would cap at watch |

**H2 (RREV-1):**

| | development | validation |
|---|---|---|
| traded rolls (s = 0 listed) | 69 of 102 (33) | 35 of 48 (13) |
| net per traded roll | −0.097 | **−0.257** |
| roll-date net (NW t): Claude, traded roots / Codex, untraded as zero | −0.068 (−0.48) / −0.065 (−0.75) | −0.212 (−3.15) / −0.187 (−4.13) |
| 2015-2018 | −0.157 / −0.108 | |
| drift-neutral (e) | −0.189 net (t −1.71), gross −0.098 / −0.065 gross (t −0.90) | |
| benchmark (d) | +0.395 (t 1.88) / +0.271 (t 2.26) | |

H2 fails kills 1, 2, 3 and 5 under both studies' conventions; validation is negative in every year.
The two studies differ only in how H2's untraded rolls enter the mean and whether the benchmark
legs are gross or net; no gate moves.

Secondaries (development, Holm within each hypothesis; none passes): S1 peak days FND−5 to FND−2
+0.060 (t 1.06); S2 late roll −0.020 / −0.045; S3 TN −0.070; S4 the index-roll minute at FND−3
−0.105 per trade (gross −0.002); R1 sized −0.159 / −0.238; R2 longer signal −0.091 / −0.115.

## What the study learned (findings, not passes)

1. **The spread does fall while open interest leaves the front.** Development roll-date steps:
   FND−6→5 −0.080 (t −4.5), FND−5→4 −0.102 (t −2.8), FND−4→3 −0.059 (t −1.9), while the front's
   open-interest share in ZN falls from about 0.94 at FND−7 to 0.52 at FND−3 and 0.27 at FND−2. In
   validation the roll came earlier and the fall moved with it (FND−7→6 −0.087, t −4.0). This
   matches the timing and sign of Berg and Stemp. The window FND−6 → FND−3 was found after seeing
   the steps: any rule on it needs its own registration.
2. **The spread drifts up outside the roll.** Short-spread controls in non-roll months lose
   (−0.414, t −1.83 in development), mostly when the front is furthest from delivery. Benchmark (b)
   passes because the controls lose, not because the roll earns: the controls match business-day
   offsets and month-end, not time to delivery or carry.
3. **The pre-roll move continues.** The reversal rule loses in roll months and in non-roll months
   alike (−0.486, t −3.83 in development): the spread has five-day momentum. The resiliency channel
   of Bessembinder et al. (JFE 2016) is not supported on this clock. A continuation rule was seen in
   validation and would be a new registration.
4. **ZB shows nothing.** Barth and Kahn (2021) find futures richness much smaller for bond futures;
   ZB, the purest bond root, has no H1 effect in either window.

## Power

The registered prior was a roll-date sd of 0.29 bp (development MDE 0.075 bp net at t 1.5). Measured:
0.447 in development (1.54 times the prior; two single-roll tails, ZN 2011-02 and ZB 2015-02) and
0.290 in validation. The realised development MDE is 0.115 bp; H1's +0.099 lies between the two. A
true net of 0.07-0.10 bp is consistent with both windows and is not detectable in 34 roll dates; it
is also too small to survive legging (`review_r1.md`, "Measured noise").

## Robustness and what was not reviewed

No Fable review was run for ROLL-2; the closure follows the round-1 review alone. Checks the review
made: both studies corrupt every price, settlement and open-interest value after the exit (and the
signal inputs after entry) and see no change; every H2 signal settlement was published before the
entry (minimum lead 1,040 minutes, Codex); H1 carries a small level bet (−0.016 bp per bp of the ZN
yield change, NW t −2.3). The CME descriptive study (Gholizadeh and Narayanan 2018) and the
Quantitative Brokers note (2024) named in the README were not read; nothing relies on them.

Privacy note from the review: the per-roll `spread-v1` cost in `rolls.csv` (gross minus net) is a
public tick divided by the front's entry price and a fixed duration, so it implies the front's 15:00
entry mark per roll; it was kept by the AUC-1 precedent. The public page reports aggregates only.

## What stays unspent

The 2023-2026 holdout (16 roll dates, 48 contract-rolls) and the forward window from the February
2027 roll. A migration-window rule (FND−6 → FND−3), a carry- and time-to-delivery-matched benchmark,
or a continuation rule would each be a new registration; the basis book (cash, repo, CTD) is where
the roll mechanism would be traded properly.

## Lessons for the textbook

1. A real, well-timed flow effect can still be untradable: two to three spread ticks on average
   against quarter-to-quarter swings 1.5 times larger than assumed.
2. A benchmark matched on the calendar but not on time to delivery can pass for the wrong reason;
   check which leg of a difference moves.
3. Report the realised noise beside the registered power: the MDE moved from 0.075 to 0.115 bp.
4. Say in advance how an untraded event enters the mean; here it changed the t but not the verdict.

## Reproduce

```bash
uv run --locked python research/signals/ROLL-2/claude/study.py
uv run --locked python research/signals/ROLL-2/codex/study.py
```

Both read `data/studies/roll2` (built by `scripts/study_extract_roll2.py`, reader
`ustalpha.studies.roll2`; rolls with FND before 2023 only).
