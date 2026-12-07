# OFI-1: Fable review (2026-12-05)

RECOMMENDATION: PASS

H1 (go with five-minute order flow) is dead on evidence and on theory. OFI-1b (fade strip-wide flow
extremes in ZF) should be closed too: after its development window the frozen rule has earned
+0.006 bp of yield a day (USD 17 at USD 3k DV01, t 0.3) over 1,892 sessions, and it lost in the most
recent year (-0.088 bp a day, t -1.9), a result that FINAL and the website page leave out. The rule
is the best of more than 40,000 searched variants, its gross edge (0.06-0.12 bp a trade) is smaller
than one ZF tick, it exists only if the desk's average execution cost holds in the exact minutes
when all five contracts are being swept, and a one-minute delay removes it on the holdout. No clean
historical window is left, and a forward test would need about 16 years to detect an effect of the
holdout's size. There is no untested, better-founded version that the data we hold can decide. The
frozen OFI-1F forward run cannot change this and should not be treated as a next step.

All numbers are bp of yield, net of `desk-v1` at USD 3k DV01 per order, unless they say gross.

## 1. What was tested and the result (short)

- **H1 (pre-registered).** ZN, five-minute tick-rule imbalance at or above its causal 80th
  percentile, trade with it for five minutes. Development -1.88 bp a day (t -40.8), validation -1.80
  (t -25.9), gross negative in every year, 0 of 336 family cells positive in both windows, the same
  on true aggressor flow in 2025-12..2026-11. Rejected by all four studies (kills 1 and 2).
- **OFI-1b (Amendment after round 1).** For each of ZT, ZF, ZN, ZB, UB: ten-minute tick-rule signed
  volume divided by its trailing 20-day same-clock RMS; the score is their mean; when |score| >= 3,
  take the other side in ZF at the next minute's open for ten minutes. Development +0.056 (t 4.01),
  validation +0.013 (t 0.54), one-time holdout 2023-01..2025-07 +0.031 (t 0.84): `watch` by its
  frozen rule. One minute later: +0.029, +0.021, -0.003. One tick plus USD 2.50: negative in every
  window.
- **OFI-1F.** The same rule on true aggressor flow: calibration year +0.006 (t 0.12); a forward
  window 2026-12-01..2027-02-26 is running.
- **Use today.** OFI-1b is counted as a survivor in `research/CONCLUSIONS.md` (USD 93 a day) and is
  a sleeve in both frozen COMBO-1 forward books.

## 2. Verification (errors found, with file:line; effect on verdict)

Re-runs against the study extract (scripts and outputs in `OFI-1_work/`; no holdout row was read,
holdout figures come from `holdout_ofi1.json`):

| Check | Published | Re-run |
|---|---|---|
| H1 development / validation | -1.88 (t -40.8) / -1.80 (t -25.9) | -1.883 (t -40.8) / -1.797 (t -25.9) |
| OFI-1b development | +0.056, t 4.01, 1,438 trades | +0.0556, t 4.01, 1,438 trades |
| OFI-1b validation | +0.013, t 0.54, 588 trades | +0.0128, t 0.54, 588 trades |
| OFI-1b one minute later, dev / val | +0.029 / +0.021 | +0.0294 / +0.0210 |
| Frozen rule, calibration year, tick-rule flow | -USD 264 a day (worker report only) | -0.0879, t -1.89, 169 trades, gross -0.089 a trade |
| Frozen rule, calibration year, true flow | +0.006, t 0.12 | +0.0057, t 0.12, 137 trades |

- **Causality: no look-ahead found.** The score at clock k uses flow of minutes k-10..k-1
  (`claude/round2.py:86-93`) and the RMS of the previous 20 panel days only (`:95-108`); entry is the
  open of minute k (`claude/study.py:167-175`); the front contract comes from the previous session's
  volume. A perturbation test (corrupt all flow from minute k on and on every later day) leaves every
  earlier score unchanged (`OFI-1_work/diag2.py`).
- **Costs as PROCESS section 3 says.** `desk-v1`, two orders of USD 3k DV01, constant per round trip
  (`claude/round2.py:140-144`); stress one tick plus USD 2.50.
- **Kill rules followed.** H1: kills 1 and 2. OFI-1b: gate passed, holdout net > 0 with t < 1.5 gives
  `watch`. The plan and script were committed before the run (bd74a94, 2d7813a, then b7bdc74).

Errors and weaknesses. None changes the registered verdict; together they change what it is worth.

1. **The frozen rule's latest-year loss is missing from the decision documents.** The FINAL table
   (`FINAL.md:17-21`), its worth paragraph (`FINAL.md:39-42`) and the page
   (`website/signals/ofi-1.md:131-132`) show only the true-flow figure for 2025-12..2026-11 (+0.006).
   The rule as frozen for the holdout and for COMBO-1 (`COMBO-1/FORWARD.md:13`, tick-rule `v01`) lost
   -0.088 bp a day (t -1.89), with negative gross, in that year (`claude/REPORT.md:37`; Antigravity's
   variant -USD 289 a day, t -2.04, `gemini/REPORT.md:88`). Pooled after development (validation +
   holdout + calibration year, 1,892 sessions): **+0.006 bp a day, USD 17, t 0.31, Sharpe 0.11**.
2. **"Three of four studies found this rule independently" is wrong** (`FINAL.md:12-13`,
   `website/signals/ofi-1.md:27`). `review_r1.md:25-32` gave every worker Antigravity's round-1 rule
   (signal, |z| >= 3, ZF, ten minutes) and `review_r1.md:63-68` told them to aim at it. Round 2 is
   three replications of one rule that one researcher found in a development search of about 35,000
   variants (`gemini/REPORT.md`, section f); Codex searched 5,316 more and Grok several hundred. The
   deflated Sharpe over all trials is 0.00 (`review_r1.md:31-32`). Development t 4.0 is a selected
   maximum, not evidence.
3. **The Amendment gate was known to pass when it was written.** `README.md:142-146` (development
   t >= 2.5 and validation > 0) was written after `review_r1.md:25-30` reported this rule at
   development t 4.62 and validation +USD 33 a day. Validation was not a veto (`review_r1.md:68`
   says it was seen). This is the same weakness as audit finding M2, less serious because the holdout
   itself was unseen. The holdout is the only clean test, and it reads t 0.84.
4. **The gain in both later windows is one release day each, mislabelled in one case.** The largest
   holdout day, 2024-08-02 (42% of the holdout total), is called "the yen carry unwind"
   (`FINAL.md:23-24`, `website/signals/ofi-1.md:128-129`); it is the payrolls release day
   (`configs/events/us_bls_0830_2009_2026.csv:178`). The largest validation day, 2022-07-13, is a CPI
   day (same file, `:356`) and is 86% of the validation total (mean without it +0.002). Release days
   are where PROCESS section 3 calls `desk-v1` a floor.
5. **Event-time share, quantified (audit finding m9, `FINAL.md:35-37`).** Triggers whose ten-minute
   flow window contains the 08:30, 10:00 or 13:01 minute are 10.8% of development trades and 28% of
   development net; 12.1% of validation trades and 58% of validation net. Without them validation is
   +0.005 bp a day. `README.md:52` says the 08:30 minute is excluded, but decisions at 08:35-08:40
   use windows that contain it (`claude/study.py:41`, `claude/round2.py:86-93`): 55 development
   trades, 11% of development net.
6. **The stated worth is overstated.** `FINAL.md:39` ("USD 40-170 a day, Sharpe 0.3-1.4") takes its
   upper end from the selected development window; `research/CONCLUSIONS.md:52-53` books USD 93 a day
   (a point estimate with t 0.84) as the sleeve's earnings.
7. **OFI-1F is not specified as a test.** The merge is one sentence (`FINAL.md:44`). `README.md:147-148`
   asked for one rule per researcher merged by Claude; the four picks differ in instrument and signal,
   and Grok's selector returned continuation, not a fade. There is no plan file, script, warm-up rule
   or power statement.
8. **Minor.** `README.md:16` cites Pasquariello and Vega as JFE 2007; it is Review of Financial
   Studies 20(6), 2007. "Strip-wide" is loose: with no clipping, one contract can fire the rule (a
   third of development triggers fail "four of five agree and clipped mean >= 3"; they earn 0.022 a
   trade against 0.113 for the broad ones).

## 3. Was the idea tested in its best form? (mechanism, literature, missed versions)

**H1: yes.** Six contracts, L 1-15, h 1-30, two thresholds, both flow measures. The cited papers
show contemporaneous impact, not prediction (Brandt and Kavajecz 2004; Cont, Kukanov and Stoikov
2014; Pasquariello and Vega 2007, daily and permanent). Chordia, Roll and Subrahmanyam (JFE 2005)
found that imbalance predicted NYSE returns for up to 30 minutes in 1996 and about 5 by the early
2000s; Cont, Cucuringu and Zhang (Quantitative Finance 2023) find lagged flow helps only at very
short horizons and decays fast. Nothing predicts continuation at minutes in ZN after 2010.

**OFI-1b: the mechanism is real, and the test could not show that the desk can earn it.**

- The mechanism is pay for providing liquidity (Nagel, RFS 2012; Hendershott and Menkveld, JFE 2014,
  who find price pressure about the size of the effective spread). What the data show fits: a gross
  reversal of 0.12 (development), 0.06 (validation) and 0.10 bp a trade (holdout), a third to two
  thirds of one ZF tick (about 0.16-0.17 bp). A taker cannot harvest a premium smaller than the
  spread. The positive net comes only from `desk-v1`, about a quarter of a tick per round trip at
  USD 3k, which is the desk's average over ordinary orders.
- The triggers are not ordinary minutes: they are the minutes when all five contracts are swept
  together. The one Treasury source on this (Dobrev, Liu, Kim and Rodriguez, FEDS Note, 3 Nov 2025)
  describes two episodes in which imbalance moved prices because depth was very low; it reports no
  reversal statistic and no test. The project's passive-execution note (unverified) puts adverse
  selection on naive passive ZN fills at about 0.4 tick, worse in stress.
- Sensitivity to the fill (my re-runs): filled at the entry minute's typical price, development
  +0.046 and validation +0.019; at that minute's close +0.037 and +0.022; one minute later +0.029,
  +0.021, holdout -0.003, latest year -0.026. At the brief's benchmark cost of 0.1 bp a round trip
  the net per trade is +0.022 (development), -0.039 (validation), -0.003 (holdout), -0.19 (latest
  year).
- It is mostly a price fade: 93% (development) and 99% (validation) of trades go against ZF's own
  last ten-minute move; the flow score and a price-move score built the same way correlate 0.75. The
  pure price twin earns less (development t 1.9, validation zero), so volume adds some selectivity.
- It decays. Development by period: 2010-2011 +0.159 a day (t 3.4; 53% of development net from 18%
  of its days), 2012-2018 +0.032 (t 2.5). Then +0.013, +0.031, -0.088.

**Versions not tested, and why none is worth a study.**

| Version | Status |
|---|---|
| Other contract, look-back, hold, threshold, breadth, price gate, true flow | All tried in round 2 (80 declared variants). Across Claude's 17 public variants the mean validation net is +0.004 bp a day; ZB and ZN fades fail validation; true flow does not help. |
| Fade only in stress (Nagel: the premium rises with volatility) | Fewer events, the cost model is weakest there, and the holdout's best day is already known, so it cannot be registered without peeking. No clean window. |
| Passive entry, or a depth condition | Needs order-book depth and queue simulation over years. We hold top of book per second for 2025-08..2026-11 only (seen) and no depth. It is execution work for the desk's algorithm, not a signal this library can confirm. |
| Slower inventory reversal (overnight) | Already registered separately as ONI-1. |
| Daily flow predicting the next day | The verified literature finds permanent daily impact from anonymous flow, not predictability. |

## 4. Recommendation in detail (PASS reason)

1. **No edge after development.** 1,892 sessions (2019-2022, 2023-01..2025-07, 2025-12..2026-11):
   +0.006 bp a day, t 0.3. The holdout alone is t 0.84, and t about 0.5 without one payrolls day.
2. **Selected and decaying.** Best of more than 40,000 variants; half of development is 2010-2011.
3. **Decided by an execution assumption.** Gross edge below one tick; negative under one tick of
   cost in every window; gone with a one-minute delay on the holdout; 28% of development net and 58%
   of validation net come from release and auction minutes, where `desk-v1` is a floor.
4. **Too small to matter even at face value.** USD 17-93 a day at USD 3k DV01 against a target of
   about USD 3,000 a day, with a daily standard deviation of about USD 2,400.
5. **Cannot be resolved.** Windows already read for this family and footprint: development
   2010-06..2018, validation 2019-2022, holdout 2023-01..2025-07 (spent), buffer 2025-08..2025-11 and
   calibration 2025-12..2026-11 (seen). No earlier history exists. Forward, at 0.55 trades a day and
   a daily standard deviation of 0.79 bp: 80% power needs about 4,070 sessions (16 years) for the
   holdout-size effect and 1,260 (5 years) for the development-size effect.
6. **OFI-1F cannot inform.** About 60 sessions and 30 trades: the smallest detectable effect is
   0.255 bp a day, eight times the holdout's. P(net > 0) is 0.50 under no effect and 0.62 under the
   holdout-size effect; P(t >= 1.5) is 0.07 against 0.12.

What follows from PASS:

- OFI-1: stage closed; no round 3, no OFI-1c. H1 `rejected`. OFI-1b keeps `watch` as the recorded
  outcome of its frozen rule, with use `none` and the pooled post-development figure stated beside
  it.
- OFI-1F: score it once as registered, because it was promised and costs nothing, and publish it
  with the power line above. Whatever its sign, it opens no follow-up.
- COMBO-1 (for its own review to decide): the forward window opens 2027-01-04, so OFI-1b can still
  be removed, or both books reported with and without it, without restarting anything. Book B sizes
  it at 10.7k DV01 from the selected development gross; at that size the per-order cost is higher
  and the same gross leaves less.
- Correct `FINAL.md`, the page (both languages) and `CONCLUSIONS.md` for items 1, 2, 4 and 6 above.
- Keep the lesson for the textbook: flow is in the price within the minute; the reversal after broad
  extremes was real before costs in 2010-2022 and is a liquidity-provision premium below one tick. A
  desk can use it only to time its own passive orders.

## 5. Confidence and what would change my mind

- H1 stays rejected: above 99%.
- No version of OFI-1b that takes liquidity on minute data is worth USD 100 a day at USD 3k DV01:
  about 85-90%. That a gross reversal still exists in stress episodes: likely, and not tradable from
  here.
- I would change my mind on (a) the desk's own transaction-cost records, conditional on orders
  started within seconds of such triggers (not the average), showing cost at or below the modelled
  figure, together with (b) several years of forward record; or several years of order-book data
  showing that passive fills in these minutes are not adversely selected. An OFI-1F result alone
  would not change it.
- Limits of this review: I did not read holdout rows or re-run the Codex, Grok and Antigravity code
  (their reports agree with Claude's numbers, which I reproduced); desk cost parameters were used
  through the cost function and are not written here. Citations checked online: Pasquariello and
  Vega 2007, Nagel 2012, Hendershott and Menkveld 2014, Chordia, Roll and Subrahmanyam 2005, Cont,
  Cucuringu and Zhang 2023, Adrian et al. (Journal of Financial Markets), and the FEDS Note of
  3 November 2025. Not checked: the papers quoted only in the project's unverified Gemini notes.
