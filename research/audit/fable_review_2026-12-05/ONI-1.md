# ONI-1: Fable review (2026-12-05)

RECOMMENDATION: KEEP

The result is correct and the rule is alive: three independent implementations (Claude, Codex, Grok)
reproduce to the last digit, the code is causal, and the `watch` cap follows the registered kill
rules. The gross effect looks real and is not a first-print artefact: it survives entering up to an
hour later, exiting half an hour either side, and it rises steadily with the size of the imbalance.
But the plan is aimed at the wrong uncertainty. The gross edge (0.22-0.26 bp a trade) is one ZN tick
wide; the decision cost (`desk-v1`, 0.054 bp a round trip) is fitted on US hours and cannot hold at
18:30 New York, where the USD 3k order is about as large as the whole median minute's volume; at a
crossed spread (`tick-v1`) the edge is -0.009 bp in development and +0.043 in validation. A fourth
replication of a deterministic rule will not change any of this, and the holdout as planned can only
return `reject` or `watch`, with a pass probability of about 50% even if the true net edge is zero.
Keep the signal, run the one holdout as registered, but first (a) write the holdout plan so that
the single run reports gross, crossed-spread and slope statistics and counts the signals before any
price is read, (b) measure the overnight execution cost from the quotes we hold, and (c) fix in
advance that a `watch` at the desk cost alone is not a dollar sleeve. No round 2 on signal variants.

All numbers are bp of yield at USD 3k DV01 per order, net of `desk-v1`, unless they say gross.

## 1. What was tested and the result (short)

- **Rule (H1, pre-registered 2026-12-04, level L1 raised to L2).** DV01-weighted tick-rule imbalance
  of the five-root futures strip over 13:00-15:59 New York, divided by its expanding standard
  deviation (at least 250 sessions). If |z| >= 1.28, take the other side in ZN from the first bar at
  or after 18:30 to the 02:59 bar close of the next session. Decision cost `desk-v1`; stress
  `tick-v1` (one tick plus USD 2.50).
- **Result.**

  | | development 2011-06..2018 | validation 2019-2022 |
  |---|---:|---:|
  | trades | 387 | 173 |
  | gross per trade (daily NW t) | +0.219 (2.89) | +0.264 (2.23) |
  | net per trade, `desk-v1` (daily NW t) | +0.164 (2.18) | +0.209 (1.78) |
  | net per trade, `tick-v1` | -0.009 | +0.043 |
  | annual Sharpe, daily net | 0.78 | 0.84 |
  | USD per session at the desk cost | 98 | 105 |

- **Verdict so far.** Kill 1 and 2 pass, kill 3 (development stress <= 0) caps the verdict at `watch`.
  Grok's L2 study (finished, not yet taken in) gives the same numbers; Antigravity's is pending; the
  holdout 2023-01-01..2026-11-20 is unrun. Amendment 1 (2026-12-05) lets LIQ-1 (VIX-scaled sizes)
  read its holdout statistics inside the same single run.

## 2. Verification (errors found, with file:line; effect on verdict)

Re-runs against the study extract, scripts copied to `ONI-1_work/` (no holdout row exists in the
extract; none was sought):

| Study | Result fields compared | Differences |
|---|---:|---:|
| Claude `claude/study.py` | 1,345 | 0 |
| Codex `codex/study.py` | 11,755 | 0 |
| Grok `grok/study.py` (from its worktree) | 1,679 | 0 |

- **Implements the pre-registration.** Signal window, weights, expanding scale, threshold, the
  Friday-to-Sunday entry, the 15-minute bar fallbacks, same-contract trades, windows, the secondary
  family and the kill rules all match `README.md` sections 1-7.
- **Causal.** The scale uses earlier sessions only (`claude/study.py:179-183`, expanding standard
  deviation shifted by one); the flow table ends at 15:59; the front contract comes from the
  previous session's volume; entry is the open of a bar starting at or after 18:30 of the next
  session (`:63`, `:191-196`). The studies' own perturbation tests pass and I found nothing they
  missed.
- **Costs as PROCESS section 3 says.** `desk-v1` for two orders of USD 3k (`claude/study.py:862`);
  the stress is one tick plus USD 2.50 at the entry price (`:272-274`), 0.227 bp a round trip.
- **Kill rules followed.** `watch` cap from kill 3 (`README.md:115`); nothing was promoted.

Errors and weaknesses. None changes the registered verdict; three of them change what it is worth.

1. **The decision cost is the wrong cost for this trade (`README.md:48-50`).** ZN's minimum spread
   is one tick, so a marketable round trip pays exactly `tick-v1`; `desk-v1` (0.054 bp, about a
   quarter of a tick) assumes mostly passive fills. My measurement on the extract
   (`ONI-1_work/a4_liquidity.py`): the 18:30 minute trades a median of about 30-110 ZN contracts
   and prints no trade at all on 14-30% of evenings (2011-2022), against an order of about 40
   contracts; the first 15 minutes trade about 900-1,800 contracts, 20-40 times less than a US
   mid-morning quarter-hour. The exit is easier (02:45-02:59: about 3,500-7,000 contracts). The
   gross edge breaks even at 4.0 times the desk round trip in development and 4.9 times in
   validation. Effect: the `watch` cap is right, and the published "about USD 100 a session"
   (`review_r1.md:19`, with its caveat) is an upper bound whose lower bound is zero.
2. **Prior exposure is understated (`README.md:64-68`).** Two days before registration, SEAS-2
   round 2 had scored a price-conditioned overnight reversal in ZN on the same development and
   validation windows (long 18:00-19:00 after a falling 15:00-17:00 close: development t 1.4-1.5,
   validation t 3.8; `SEAS-2/FINAL.md:23-35`). The README lists only "unconditional overnight ZN
   returns". The clocks overlap by half an hour only, so the ONI-1 numbers are not a re-read, but
   the direction of H1 was not chosen blind to these windows, and the tick-rule imbalance correlates
   0.54 / 0.49 with the afternoon price move. Effect: none on the gates; validation should be read
   as weak confirmation, and the holdout as the first fully independent test.
3. **"The long side carries it, as Boyarchenko, Larsen and Whelan find" is misleading
   (`review_r1.md:21`; `codex/REPORT.md:128`).** Measured from the unconditional overnight return of
   the same window, the reversal is symmetric: +0.23 after selling and -0.22 after buying in
   development, +0.32 and -0.23 in validation (Claude's own diagnostic, `claude/REPORT.md:109`). S1
   (long only, the one Holm survivor) is H1's long half plus the overnight drift. That drift is
   already known to be gone in 2023-2026 from the SEAS-2c holdout (UB and ZB evening returns), so S1
   can no longer be judged cleanly on this holdout. Effect: Codex's round-2 proposal to freeze a
   follow-up on S1 (`codex/REPORT.md:184`) should be declined.
4. **Grok's study was not blind by construction.** Its second and third dispatches (00:53 and
   04:36 on 2026-12-05) ran in a worktree that already held `claude/`, `codex/`, `review_r1.md` and
   `decision.json` (the worktree was advanced past the round-1 review to pick up a test fix). The run
   log shows no read of those folders and the code differs in its session accounting, so I take the
   replication as genuine; but blindness rested on the brief's instruction, not on the workspace.
   Effect: none (Claude and Codex, truly parallel, already agreed to the digit). Fix for Antigravity:
   a worktree whose `ONI-1/` folder holds the README only.
5. **Trade frequency is drifting down.** The threshold is in units of an expanding (all-history)
   standard deviation. The yearly standard deviation of the imbalance was 0.069-0.103 in 2011-2021
   and 0.060 in 2022, when only 7.8% of sessions traded (20 trades) against 12-27% before
   (`ONI-1_work/a5_misc.py`). LIQ-1's power note assumes about 200 holdout trades
   (`LIQ-1/README.md:234`); 80-150 is as likely. Effect: lower holdout power than either README states.
6. Minor. Development leans on month-end days: signals in the last three sessions of a month (51
   trades, 78% of them short, because month-end afternoons are buy-imbalanced, mean z +0.30) earn
   +0.53 gross; without them development is +0.17 gross (t 2.1) and validation +0.33 (t 2.6). On
   those nights H1 is short ZN while EOM-1 is long: a netting question for COMBO-1, not an error.
   Before 2015-11-19 (old exchange feed) spread-leg prints can enter the one-second closes that sign
   the flow; the effect is weakest in 2011-2014 (slope t -1.3) and may be noisier there for that
   reason.

## 3. Was the idea tested in its best form? (mechanism, literature, missed versions)

**What the data say beyond the registered tables** (diagnostics on development and validation only;
`ONI-1_work/a1`-`a7`; none of these selects a rule):

- **The gross effect is broad, not fragile.** Overnight ZN return on z over all scored sessions:
  slope -0.114 bp per unit (White t -3.4, 1,885 sessions) in development and -0.169 (t -2.6, 999)
  in validation; by sub-period -0.07, -0.15, -0.10, -0.25 (2011-14, 2015-18, 2019-20, 2021-22).
  Entering 5, 30 or 60 minutes after 18:30 leaves gross at 0.21, 0.18, 0.19 in development and
  0.27, 0.27, 0.28 in validation (0.22 and 0.26 as registered); exits from 02:29 to 03:14 give
  0.20-0.23 and 0.21-0.31; paying the worst price of the entry bar leaves 0.16 and 0.19. Trades
  that used the entry fallback are not better than exact 18:30 fills in any consistent way. This is
  the opposite of the SEAS-2 reopen rule, which lost half its gain to a one-minute delay, and it
  means the entry can be worked patiently.
- **Flow against price is undecided.** In a joint regression the flow carries the effect in
  development (flow t -2.3, price t -0.5) and the afternoon price move carries it in validation
  (flow t -0.2, price t -2.1). Both are noisy measures of one thing: one-sided pressure in the US
  afternoon. The registered question "does flow beat price" has no answer in this sample.
- **The reversal is temporary, and the next US session undoes it** (exploratory; 17 clock segments
  were scanned). The imbalance continues from 16:00 to 17:00 (fade -0.10, t -2.9, in development;
  -0.07 in validation), so 18:30 is not too late; the fade then earns its 0.22-0.26 by 03:00 and
  gives back -0.30 (t -1.4) and -0.24 (t -0.8) between 03:00 and the next 16:00, most of it in
  10:00-13:00 (-0.20, t -2.0; -0.34, t -2.3). From 18:30 to the next US close the fade earns -0.09
  and +0.04: nothing. So this is not a concession that restores a fair price; it is a night session
  leaning against a US session whose pressure resumes the next day.

**Literature (each checked today against the publisher's record, abstract or the post itself).**

- Boyarchenko, Larsen and Whelan, "The Overnight Drift", *RFS* 36(9), 2023, 3502-3547
  (https://econpapers.repec.org/RePEc:oup:rfinst:v:36:y:2023:i:9:p:3502-3547.): the source, equity
  index futures only, as the README says.
- The same authors, "The Disappearing Overnight Drift", Liberty Street Economics, 1 July 2026
  (https://libertystreeteconomics.newyorkfed.org/2026/07/the-disappearing-overnight-drift/), marked
  unverified in the README: it exists and says the 02:00-03:00 equity drift averaged about zero in
  2021-2025, mainly because the dispersion of end-of-day signed volume fell by more than half (6.5%
  to 2.9%), with volatility and overnight volume share little changed. It says nothing about
  Treasuries and does not test the per-unit response. What the studies missed: this is a statement
  about the *input* of H1. Our own imbalance narrowed in 2022 (finding 5), so the holdout may hold
  few signals; that can and should be counted before any price is read.
- Adrian, Capponi, Fleming, Vogt and Zhang, "Intraday Market Making with Overnight Inventory Costs",
  NY Fed Staff Report 799 (2016, revised 2020; journal version 2020; abstract read:
  https://econpapers.repec.org/RePEc:fip:fednsr:799): principal trading firms in Treasuries end the
  day nearly flat, and Treasury trading costs rise as the close approaches. This is a
  Treasury-specific basis for the mechanism, which the README doubted (`README.md:104-106`) and no
  study cited. It also says the relevant "end of day" is the last hour before the close; our flow
  table stops at 16:00 and the imbalance still continues to 17:00.
- Brandt and Kavajecz, *JF* 59(6), 2004, 2623-2654 (NBER WP 9529,
  https://www.nber.org/papers/w9529): the effect of order flow on Treasury yields is permanent (over
  at least two weeks) on non-announcement days. This fits what we see: by the next US close nothing
  of the fade is left.
- Lou, Polk and Skouras, "A tug of war", *JFE* 134(1), 2019, 192-213
  (https://econpapers.repec.org/RePEc:eee:jfinec:v:134:y:2019:i:1:p:192-213): persistent overnight
  and intraday return components of opposite sign, tied to different clienteles (equities). It
  describes the pattern above better than a one-off inventory concession does.
- Baltussen, Da, Lammers and Martens, *JFE* 142(1), 2021, 377-403
  (https://econpapers.repec.org/RePEc:eee:jfinec:v:142:y:2021:i:1:p:377-403): late-day
  hedging-driven momentum in futures, bonds included, that reverts over the next days: the same
  family seen from the other side (SEAS-1 traded the momentum and was rejected).

**Missed versions, and why none is a new study now.**

- *Execution.* The idea's best form is the one a liquidity provider would trade: rest an order and
  be paid the spread, not cross it. The registered test charges either a US-hours average or a full
  crossed tick; neither is a measurement. This is the gap that matters, and it is an execution
  study, not a new signal (section 4).
- *Imbalance to the true close (16:00-17:00 flow), true aggressor flow, a combined flow-and-price
  score.* Each is plausible, but each is either motivated by results already seen (the 16:00-17:00
  continuation, the validation price result) or cannot be built on history (true aggressor flow
  exists only from 2025-12). None raises the gross edge to where a crossed tick is affordable on
  the evidence we have. They belong in a forward design, after the holdout.
- *Long only (S1), residual flow, earlier exit* (the workers' round-2 ideas): S1 is the drift
  (finding 3); the other two come from the validation tables and do not touch the cost.
- *Next-morning continuation of the afternoon flow (10:00-13:00).* Seen in both windows, in US
  hours where the desk cost applies, but found by scanning segments after the fact. At most a
  candidate card with its own registration; I do not recommend it on this evidence.

## 4. Recommendation in detail (KEEP: next step, and what is wrong with the current plan)

**What is wrong with the current plan** (Antigravity's study, then the holdout, with LIQ-1 riding):

1. It waits for a fourth copy of a number that three implementations already agree on, and leaves
   the two real unknowns (does the gross effect persist after 2022; what does the trade cost at
   night) to a holdout line that cannot answer the second.
2. The holdout decision line is weak. With 100-190 trades and a per-trade standard deviation of
   1.6-2.0 bp, P(mean net > 0 at `desk-v1`) is 0.80-0.92 if the development gross persists, 0.50
   if the true gross only equals the desk cost, and 0.32-0.39 if there is no effect at all. The
   crossed-spread line is a coin flip even if the development effect is fully real. A `watch`
   will therefore say little, and it must not be booked as USD 100 a session (the OFI-1b mistake).
3. `HOLDOUT.md` does not exist yet, and LIQ-1's lines must be in it before the run.
4. LIQ-1 trades up to USD 6k per order at 18:30 in exactly the high-volatility states where the
   evening book is thinnest, and charges it as two 3k orders; its Delta inherits finding 1 in a
   stronger form. Its holdout lines should carry the crossed-spread version beside the desk one.

**Next steps, in order.**

1. **Take in Grok's study** (it reproduces H1 exactly) and note finding 4 in the review. **Dispatch
   Antigravity from a clean worktree.** This is the registered kill-4 path; do not add studies.
2. **No round 2 on signal variants.** H1 stays the decision rule. Add a dated amendment that (i)
   completes the prior-exposure paragraph with the SEAS-2 round-2 read, (ii) declares ONI-1, its
   price-fade benchmark and the SEAS-2 reopen-reversal lead one family for all later work: after
   this run the 2023-2026 conditional overnight ZN footprint is spent for all three, and the
   forward test of the SEAS-2 lead planned in `CONCLUSIONS.md` section 4 is registered together
   with ONI-1's forward watch, not separately.
3. **Overnight cost note, before the holdout, unconditional on the signal.** From the one-second
   top-of-book data held for 2025-08..2026-11: ZN quoted spread and size at 18:30-19:30 and
   02:30-03:15 on every session, the cost of a marketable 40-contract order, and for a resting
   order at the touch (both sides, every session) the time to fill, the share unfilled after 5, 15,
   30 and 60 minutes, and the mark-out to 03:00. No return is conditioned on flow, so the holdout
   is not read; record it in `configs/holdouts.toml` as prior exposure (prices in the footprint read
   for cost). Ask the owner whether the desk has realised fills at these hours; a handful would be
   worth more than any model. The output is one number, the realistic overnight round trip, fixed
   before the holdout run.
4. **Write and commit `HOLDOUT.md` and the script, then run once.** Decision lines unchanged (mean
   net <= 0 at `desk-v1` rejects; otherwise `watch` by the kill-3 cap). Declared before the run and
   reported beside them:
   - stage 1, flow only, no price joined: the number of signals and the yearly standard deviation
     of the imbalance, and the power they imply, written into the file before stage 2;
   - gross and its NW t; net at `tick-v1`; net at the cost from step 3; one side crossed;
   - the slope of the overnight return on z over all scored sessions (the most powerful single
     statistic: t -3.4 and -2.6 so far);
   - each side measured against the window's own unconditional overnight return;
   - the price-fade benchmark and the joint flow-and-price regression, labelled as a reused read
     for the SEAS-2 lead;
   - entry 30 and 60 minutes later; by year;
   - for 2025-08 onward, the same trades filled from real quotes (marketable, and the resting
     protocol of step 3);
   - the LIQ-1 lines, desk and crossed-spread.
5. **Fix the use rule before the run.** `use` stays `none`, and no dollar figure enters
   `CONCLUSIONS.md` or COMBO-1, unless the holdout gross exceeds the step-3 cost. If the holdout is
   positive only at the desk cost: verdict `watch`, use `forward watch`, shadow-traded from December
   2026 with real quotes and, from then on, true aggressor flow. If the holdout gross is at or
   below the desk cost, or stage 1 finds fewer than about 60 signals, close it.

**What it can be worth.** At the desk cost about USD 100 a session at USD 3k (Sharpe 0.8); at a
0.1 bp round trip about USD 70-85; with one side crossed about USD 45-65; fully crossed zero. Its
value is as an overnight, sign-changing sleeve that is uncorrelated with OFI-1b (-0.03 to 0.00) and
partly offsets EOM-1's month-end nights, and as a timing tilt for trades the book makes anyway, where
the 0.2 bp is earned without a round trip of its own. It will not move the USD 3k-a-day target alone.

## 5. Confidence and what would change my mind

- **Verification: high.** Three bit-identical re-runs; no look-ahead; kill rules applied as written.
- **That the gross effect is real in 2011-2022: fairly high** (pre-registered direction, gross t
  2.9 and 2.2, monotone in z, robust to the entry and exit minute, a Treasury-specific mechanism in
  the literature). **That it persists in 2023-2026: about even.** The equity original vanished in
  2021-2025 through a narrowing of imbalances that our 2022 data also show, and the evening drift
  beside it is gone.
- **That it becomes a usable sleeve: low, roughly one in four.** It needs both persistence and a
  night-time cost well under a tick.
- **I would move to PASS** if the holdout mean net is <= 0 (the registered reject), if the cost note
  shows patient resting orders at 18:30 cost about as much as crossing (then even a positive holdout
  has no use), or if stage 1 shows the signal has almost stopped firing.
- **I would raise it to a combination candidate** if the holdout gross is 0.2 bp or more with a
  slope t beyond -2 and the cost note supports a round trip near 0.1 bp; size would then be set by
  evening depth, not by the US-hours cost table.
- **Limits of this review.** The liquidity figures come from one-minute trade bars, not quotes; the
  post-exit path and the month-end split are exploratory; I did not review LIQ-1 beyond the points
  where it touches this holdout.
