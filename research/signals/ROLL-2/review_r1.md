# ROLL-2 (H1) and RREV-1 (H2) · Review of round 1 (Claude, 2026-12-06)

Two studies on the fast track (`PROCESS.md` section 2a): Claude (`claude/`) and Codex (`codex/`), each
blind to the other, from `research/briefs/signal_roll2_study.md` and the frozen extract
`data/studies/roll2` (rolls with FND before 2023; the 2023-2026 holdout is not in it). Study level
**L1**. H1 (ROLL-2: short the listed front-minus-next spread of ZN, ZB and UB from the 15:00 mark of
FND−10 to that of FND−2) and H2 (RREV-1: fade the settlement spread's move SS(FND−11) − SS(FND−16)
over the same hold) are judged separately (pre-registration section 7). Units: bp of yield of the
front leg per contract-roll, one unit = USD 3k DV01 of the front leg; decision cost `spread-v1`,
stress `tick-v1` on both outright legs, desk view `desk-v1` (four orders at USD 3k DV01).

## The two studies agree roll by roll

Matching the two ledgers (`claude/rolls.csv`, `codex/rolls.csv`) on FND and root: the same 150
primary contract-rolls, the same entry and exit sessions, the same mark levels, the same H2 position
on every roll, and gross, cost and net within 0.00005 bp (Claude's CSV rounds to four decimals). The
scripts share no code. Every headline difference below is a choice of how to average H2's untraded
rolls, not a difference in the rolls.

| | Codex | Claude |
|---|---|---|
| FND schedule: `rolls()` vs `roll_schedule` / `add_business_days` (CBOT rule) | reconciled, every root | matched row by row, all six roots |
| Roll dates, development / validation | 34 / 16 | 34 / 16 |
| Contract-rolls (ZN, ZB, UB), development / validation; H1 traded | 102 / 48; all | 102 / 48; all |
| H2 traded (s = 0 listed), development / validation | 69 (33) / 35 (13) | 69 (33) / 35 (13) |
| Entries or exits moved by definition 7 | none | none |
| Thanksgiving exits 2010-11-26, 2021-11-26 | settlement spread (level b) | settlement spread (level b) |
| Entry marks: listed C1 / settlement, dev; val | 90 / 12; 42 / 6 | 90 / 12 (ZN 94%, ZB 100%, UB 71% listed) |
| Exit marks: listed C1 / settlement, dev; val | 99 / 3; 45 / 3 | the same |
| Spread price convention (definition 3), median listed C1 − SS | 0 outright ticks, all six roots (ZN/ZB/UB 491/413/229 sessions); negated: −87.5/−84.8/−61.8 | 0.0, all six roots (463/384/210 sessions; 99.1-100% within one tick); opposite convention 69-120 ticks |
| Marks negated | none | none |
| **H1 development**: gross / cost / **net** per contract-roll | +0.189 / 0.090 / **+0.099** | +0.189 / 0.090 / **+0.099** |
| H1 development roll-date NW t (lag 3); sd; annual Sharpe | **1.39**; 0.447; 0.44 | **1.39**; 0.447; 0.44 |
| H1 development, mean gross in spread ticks | 2.71 | 2.7 (ZN 4.7, ZB −0.8, UB 4.2) |
| H1 development by root, net: ZN / ZB / UB | +0.318 / −0.089 / +0.067 | +0.318 / −0.089 / +0.067 |
| H1 development halves 2010-2014 / 2015-2018 | +0.176 / +0.012 | +0.176 (t 1.52) / +0.012 (t 0.14) |
| H1 development best date 2011-02-28 (+1.65) / without it; worst 2015-02-27 (−1.45) / without it | +0.052; +0.146 | +0.052; +0.146 |
| H1 development leave-one-year-out t | +0.85 to +1.99 | 0.85 (2011 dropped) to 1.99 |
| **H1 validation**: gross / **net** (NW t, lag 2); sd | +0.159 / **+0.074 (0.84)**; 0.290 | +0.159 / **+0.074 (0.84)**; 0.290 |
| H1 legged `tick-v1` stress, dev / val | −0.157 / −0.164 | −0.157 (t −2.28) / −0.164 |
| H1 desk view, dev / val | +0.102 / +0.072 | +0.102 (t 1.41) / +0.072 |
| **H2 development** net: per traded roll; per eligible roll (s = 0 as zero) | −0.097; **−0.065 (t −0.75)** | **−0.097**; roll-date mean of traded roots −0.068 (**t −0.48**) |
| **H2 validation** net: per traded roll; roll-date | −0.257; **−0.187 (t −4.13)** | **−0.257**; −0.212 (**t −3.15**) |
| H2 2015-2018 | −0.108 (zero-filled) | −0.157 (per trade) |
| Benchmark (b): H1-settle − mean of two non-roll controls, dev / val | **+0.510 (t 2.24)** / +0.211 (1.53), gross | **+0.511 (t 2.24)** / +0.211 (1.54), net of each leg's cost |
| Benchmark (d): H2-settle − controls, dev / val | **+0.271 (t 2.26)** / −0.057, gross, zero-filled | **+0.395 (t 1.88)** / −0.029, net, traded only |
| Benchmark (e): drift-neutral H2, dev / val | **−0.065 gross (t −0.90)** / −0.088 | **−0.189 net (t −1.71)**, −0.098 gross / −0.198 net |
| ZT / ZF H1 net, dev (control c) | −0.072 / +0.199 | −0.072 / +0.199 (t 1.46) |
| TN H1 net, dev (S3) | −0.070 | −0.070 |
| Deflated Sharpe, H1 / H2 | 0.00014 / 0.148 | 0.00 / 0.21 |
| Kill criteria, H1 / H2 | reject / reject | reject / reject |

Where they differ (none touches a gate):

- **H2's untraded rolls.** The pre-registration says s = 0 means "no trade (listed)" but does not say
  whether a listed roll enters the per-roll mean as zero. Codex scores it as zero (mean per eligible
  roll, every date has three roots); Claude averages only traded rolls and the roots traded on each
  date (so a date with one traded root carries that root alone, which is why Claude's H2 roll-date sd
  is 0.777 against Codex's 0.455). Both report the per-trade means (−0.097 dev, −0.257 val). Every H2
  kill criterion gives the same outcome under both conventions.
- **Benchmarks (b), (d), (e): gross or net.** Codex reads "H1-settle minus the mean of its two
  controls" and g2_dn on gross bp (as written in section 3); Claude nets each leg's own `spread-v1`
  cost, which nearly cancels in (b) and (d). Claude's strict version (controls at no cost) gives (b)
  +0.420 (t 1.85). The signs agree everywhere.
- **Secondaries S2, S4, R1.** Codex scores warm-up or untraded rolls as zero over all eligible dates;
  Claude scores traded dates only. S4 per trade is −0.105 in both; S2 −0.020 (26 dates) vs −0.045
  (22 dates); R1 −0.159 vs −0.238. None is near a pass.

## Measured noise against the 0.29 bp prior (pre-registration section 4)

The prior was a roll-date sd of 0.29 bp (per-root sd 0.4 ZN, 0.3 ZB and UB; cross-root correlation
0.5), giving a development MDE of 0.075 bp net at NW t 1.5. Measured:

- H1 roll-date sd **0.447 in development (1.54 × the prior)**, 0.290 in validation (as the prior).
- Per-root sd of the eight-session move ZN 0.93, ZB 0.73, UB 0.27 bp (prior 0.4 / 0.3 / 0.3);
  cross-root correlations ZN-ZB 0.10, ZN-UB 0.07, ZB-UB 0.45 (prior 0.5). The development tails are
  two single-roll moves (ZN 2011-02, −44 spread ticks; ZB 2015-02, +96 ticks), on which listed marks
  and settlements agree, so they are real moves (probably cheapest-to-deliver events; not verified).
- So the realised development MDE at t 1.5 is **0.115 bp** (Codex: 0.115 for H1, 0.117 for H2), not
  0.075. H1's +0.099 lies between the two. The development standard error is about 0.077 bp; the
  95% interval for H1's net runs from about −0.05 to +0.25 bp. A true net of 0.07-0.10 bp is
  consistent with both windows and is not detectable with 34 roll dates. H1 is not shown absent; it
  is too small to detect at this sample size, and too small to survive legging.

## Critique

Both studies implement definitions 1-12 as written: business days and FND by the CBOT rule from the
module's calendar (never inferred from volume), roll pairs and listed spreads matched by symbol,
class, expiry and listing on FND−10, the C1 mark with the settlement-spread fallback, P_f(e) from the
front's C1 mark, the fixed durations, `spread-v1` by instrument id, symbol and date (1/128 for every
ZN, ZB and UB roll 2010-2022), the stress and the desk view. Both corrupt every bar, settlement and
open-interest value after the exit (and, for H2 and S2, every settlement dated FND−10 or later and
every OI value published at or after entry) and see no change in any roll, mark, signal, position or
P&L. Codex also checked that every H2 signal settlement was published before the entry (minimum lead
1,040 minutes) and found one non-roll control (UB, March 2020) whose L−11 settlement arrived after the
control's entry; it used the previous day. No look-ahead.

1. **Kill 1 is a near miss, and the miss is robust.** NW t 1.39 at lags 1-4 is 1.36-1.42; the iid t
   is 1.29. The development mean rests on 2010-2014 (+0.176) and on one date: without 2011-02-28 it
   is +0.052, and the registered gate period 2015-2018 earns +0.012 (t 0.14). Kill 2 passes only in
   its literal form (> 0).
2. **Gate (b) passes because the controls lose, not because the roll earns.** In non-roll months the
   spread rises over L−10 → L−2 (short-spread controls −0.414 net, t −1.83, in development), the
   delivery-option and carry drift the pre-registration expected against H1. Codex shows the drift
   sits in the first control month (−0.684 gross; second +0.038), where the front is a month further
   from delivery: the controls are matched on business-day offsets and month-end, not on time to
   delivery or carry. So (b) partly measures how the spread's drift changes with time to delivery.
   It is a pass as registered, but it is not evidence that the roll flow earns money.
3. **Kill 4 passes on a pooled ZB+UB that hides ZB.** ZN gross +0.478, ZB+UB pooled +0.045 (same
   sign), but ZB alone is −0.023 gross (−0.089 net) in development and −0.023 net in validation.
   Barth and Kahn (2021) find futures richness "much smaller for bond futures"; ZB, the purest bond
   root, shows no H1 effect in either window.
4. **The legged stress would cap H1 at watch** even if kills 1-5 passed: −0.157 bp in development.
   The edge, if any, needs the listed spread book at one tick. The extract shows only that the
   listed spread trades (14:00-14:59 median 19 / 10 / 6 bars in ZN / ZB / UB in development, 3.7-9.3 ×
   the next outright's volume, on the full 1/128 grid); executable depth and the bid-ask at the marks
   are not observed. One tick is a registered assumption.
5. **H2's signal is coarse.** Settlements of ZB and UB lie on the 1/32 grid (four spread ticks), so
   s = 0 on 15 of 34 ZB and 18 of 34 UB development rolls. That is a design weakness, not an error;
   it does not explain H2's sign, which is wrong wherever H2 trades.
6. **H1 carries a small level bet.** H1 gross regressed on the ZN front's yield change over the
   window: −0.016 bp per bp (NW t −2.3), R² 0.14 in development; −0.011 (t −3.8), R² 0.24 in
   validation (both studies). Equal contract counts leave the next leg's residual DV01 (RDV-1's
   question). Diagnostic only.
7. **Literature still unread.** The CME descriptive study (Gholizadeh and Narayanan, 2018) and the
   Quantitative Brokers white paper (2024-02) were to be downloaded by hand before results were read;
   they were not. Nothing here relies on them. The search summary's claim that the spread falls over a
   ten-day roll period agrees in sign with H1's gross.
8. **Minor.** Claude's literature section is from the README (no network in its run); Codex cites
   the same three sources with URLs. Claude's trials log has three records per variant-window (net,
   gross, t), Codex one; the deflated Sharpe counts five rules for ROLL-2 and three for RREV-1 in both.
   In the combined `trials.jsonl` (not in `claude/trials.jsonl`, which stays as taken) Claude's six
   2015-2018 records were relabelled from sample `development_2015-2018` to `development` with the
   sub-sample in the note (AUC-2 precedent), and their two null gross values were filled from
   `claude/rolls.csv` (H1 +0.10057 on 48 rolls, H2 −0.05162 on 33 traded rolls).

## What the study learned (findings, not passes)

- **The spread does fall while open interest leaves the front.** Development roll-date mean of the
  long-spread move by step (both studies): FND−6→5 **−0.080 (t −4.5)**, FND−5→4 **−0.102 (t −2.8)**,
  FND−4→3 −0.059 (t −1.9); the other steps are noise and FND−9→8 is +0.070. Over the same sessions
  the front's open-interest share (front / (front + next)) falls from about 0.94 at FND−7 to 0.52 at
  FND−3 and 0.27 at FND−2 (ZN; Codex pooled 97.5% at FND−10, 49.8% at FND−3, 26.4% at FND−2). In
  validation the roll came earlier (front share 0.27-0.29 at FND−3, 0.11 at FND−2) and the fall moved
  with it (FND−7→6 −0.087, t −4.0). This matches Berg and Stemp's timing and sign. It is about two to
  three spread ticks, below one tick net in ZB and UB, and far smaller than the spread's own
  quarter-to-quarter swings. The window FND−6 → FND−3 was chosen after seeing these steps: it is not
  a pass, and a rule on it would need its own registration.
- **The spread drifts up outside the roll.** Short-spread controls lose in non-roll months (−0.414
  dev, −0.149 val), mostly when the front is furthest from delivery. H1 earns about zero plus its cost
  because the roll flow offsets a drift, not because it adds a tradable one.
- **The pre-roll move continues; it does not reverse.** H2 loses in both windows (validation −0.257 per
  trade, roll-date t −3.15 Claude / −4.13 Codex, negative in every validation year), and the reversal
  rule also loses in non-roll months (−0.486 dev, t −3.83). So the spread has five-day momentum in roll
  and non-roll months alike. Bessembinder et al.'s resiliency channel is not supported on this clock.
  A continuation rule was found after looking at validation and would need its own registration.
- **The index-roll minute is empty.** S4 (14:54 → 15:04 on FND−3) has gross −0.002 bp: the spread does
  not move in the minutes Gemini DR#8 named.

## Secondary family (development only; Holm one-sided within each hypothesis; none passes)

| test | Codex net (NW t; Holm p) | Claude net (NW t; Holm p) |
|---|---|---|
| S1 peak FND−5 → FND−2 (34 dates) | +0.060 (1.06; 0.59) | +0.060 (1.06; 0.59) |
| S2 late roll, OI share above expanding median | −0.020, 26 dates (−0.47; 1.00) | −0.045, 22 dates (−0.29; 1.00) |
| S3 TN (12 rolls) | −0.070 (−0.34; 1.00) | −0.070 (−0.34; 1.00) |
| S4 index-roll minute | −0.065 over 34 dates, −0.105 per trade (−7.17; 1.00) | −0.105, 29 dates (−12.3; 1.00) |
| R1 sized | −0.159 (−1.47; 1.00) | −0.238 (−1.15; 1.00) |
| R2 signal FND−21 → FND−11 | −0.091 (−1.08; 1.00) | −0.115 (−1.25; 1.00) |

## Kill criteria (both studies, `spread-v1`, USD 3k DV01 per leg)

**H1 (ROLL-2)**

| criterion | value | outcome |
|---|---|---|
| 1. development mean net > 0 and NW t ≥ 1.5 | +0.099, t 1.39 | **fails** |
| 2. 2015-2018 mean net > 0 | +0.012 (t 0.14) | passes (barely) |
| 3. benchmark (b): H1-settle − non-roll controls > 0 | +0.510 / +0.511 (t 2.24) | passes (controls lose; critique 2) |
| 4. ZN gross and ZB+UB gross same sign | +0.478 and +0.045 (ZB alone −0.023) | passes |
| 5. validation mean net > 0 | +0.074 (t 0.84) | passes |
| 6. legged `tick-v1` stress > 0 | −0.157 | would cap at watch |
| power | realised MDE 0.115 bp (prior 0.075) | |
| **verdict** | | **reject** |

**H2 (RREV-1)**

| criterion | value | outcome |
|---|---|---|
| 1. development mean net > 0 and NW t ≥ 1.5 | −0.097 per trade; −0.065 (t −0.75) Codex, −0.068 (t −0.48) Claude | **fails** |
| 2. 2015-2018 mean net > 0 | −0.108 / −0.157 | **fails** |
| 3. drift-neutral (e) > 0 | −0.065 gross (t −0.90) / −0.189 net (−0.098 gross) | **fails** |
| 4. benchmark (d): H2-settle − non-roll controls > 0 | +0.271 (t 2.26) / +0.395 (t 1.88) | passes (controls lose more) |
| 5. validation mean net > 0 | −0.257 per trade; −0.187 (t −4.13) / −0.212 (t −3.15) | **fails** |
| 6. legged `tick-v1` stress > 0 | −0.245 / −0.363 | would cap |
| **verdict** | | **reject** |

## Privacy at intake

Both folders were taken with `scripts/intake_worker.py` (dry run first; staging, secret and
local-path scan, all five files each passed). No leftover tool folders were in either agent folder.
Checked by hand and **nothing removed** (`redactions` empty in both `intake_<agent>.json`):

- `rolls.csv` (both): no spread level, outright price, settlement or open-interest value; no per-row
  stress or desk column. Kept: dates, symbols, mark levels, the H2 signal's sign and position, per-row
  gross, `spread-v1` cost and net in bp.
- `results.json` (both): aggregates only (means, sds, t, counts, shares, ticks of change); the only
  arrays are roll-date P&L series in bp, the step means and the OI-share path (shares, not
  contract counts); legged-stress and desk-view results appear only as aggregates; the desk table's
  parameters and the per-order desk cost are not written (only the order size, USD 3k).
- `REPORT.md` and `study.py` (both): no price level, no desk parameter, no local path.

One point for the owner: the per-row `spread-v1` cost (and gross minus net) is 10^4 (tick + 5/mult)
/ (P_f(e) D) with a public tick and a fixed D, so it gives the front's 15:00 entry mark per roll
(exactly in Codex's full-precision CSV, to about 0.1% in Claude's four-decimal one). The same holds
for the per-row decision cost kept in AUC-1 (`tick-v1` on outrights). By that precedent it is kept;
removing it would mean removing per-row gross or net as well.

## Decision

H1 (ROLL-2) and H2 (RREV-1) **rejected** (H1: kill 1, t 1.39 < 1.5, with the 2015-2018 half at
+0.012 and the legged stress negative; H2: kills 1, 2, 3 and 5, the pre-roll move continues rather
than reverses), use none, both studies identical roll by roll. No round 2 (fast track: both reject in
development). Grok and Antigravity are **not dispatched**: `pending_studies.toml` is emptied, as for
the studies closed on a Fable PASS (ANN-1, STIR-1, HLW-1), to save their quota for studies where an
L2 read can change a verdict; a Fable review that asks for them reopens the entry. Stage stays
*in review* until that review; FINAL, registry and page follow. The holdout (2023-2026, never read
for a calendar spread) and the forward window stay unspent. A migration-window rule (FND−6 → FND−3)
or a carry- and time-to-delivery-matched spread would be a new registration; a continuation rule for
the pre-roll move likewise.
