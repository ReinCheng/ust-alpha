# ANN-1: Fable review (2026-12-05)

RECOMMENDATION: PASS

Close ANN-1 and do not run the two L2 studies or a holdout. The round-1 "pass" (development NW t
1.54 against a gate of 1.5) exists only because one event, the payroll of 2013-07-05 (−19.9 bp, the
largest loss in development), is dropped, and it is dropped for a reason the amendment misdescribes:
the extract has no 2013-07-04 session at all (a vendor gap), so the drop comes from a synthetic
weekday calendar asserting a session the data do not contain. With that trade, which a desk
running the rule would have held from 15:00 on July 3, the registered gate fails (t 1.30). More
important than the ruling: nothing left to run can change what we know. The effect we measure
(+0.34 to +0.40 bp net per event, pooled t 1.15 to 1.40 over 13.5 years) is the size Savor and
Wilson report and is also consistent with zero; the unspent window holds about 55 events, where a
literature-sized premium has an expected t of 0.4; and at that size the sleeve is worth about
USD 130 a day at USD 3k DV01 with a Sharpe near 0.3. No refinement I can find is both
better founded and free of what we have already seen.

## 1. What was tested and the result (short)

- **Rule (H1).** Long ZN at USD 3k DV01 from the 15:00 New York mark of the session before each
  Employment Situation, CPI or PPI release to the 15:00 mark of the release day; release days inside
  FOMC-1's hold (T−2..T+1), on any FOMC statement day, or in the last three trading sessions of a
  month are excluded. Cost `desk-v1`, two orders (about 0.05 bp of yield per event at 3k).
  Gates: development net > 0 and NW t ≥ 1.5; validation net > 0; then L1 → L2 and a holdout chosen
  later. Development 2010-06..2018-12, validation 2019..2023; the 08:30 holdout
  (2024-01..2025-07) declared, not run.
- **Result.** Claude and Codex agree on all 426 common events to 0.01 bp. They differ on two
  payrolls released on a July 5:

  | reading of "the previous session" | development: events, net bp, NW t | validation: events, net bp, NW t | kill 1 |
  |---|---|---|---|
  | A: last session with a 15:00 mark (Claude, blind; later convention C1) | 265, +0.442, 1.30 | 163, +0.160, 0.30 | reject |
  | B: previous weekday of a synthetic calendar (Codex, blind; Amendment 1) | 264, +0.519, 1.54 | 162, +0.220, 0.41 | pass by 0.04 |
  | C: previous session in the extract's own session list | 265, +0.442, 1.30 | 162, +0.220, 0.41 | reject |

  Pooled over both windows the net mean is +0.335 (t 1.15), +0.405 (t 1.40) and +0.358 (t 1.23).
  Validation is positive only through 2022-11-10 (+31.4 bp): without it −0.03 (A) or +0.03 (B).
  Under the tick stress development is +0.27 (A) or +0.35 (B), validation about zero. No secondary
  passes Holm; the pre-release form (S6) is zero. Release days beat other days by about +0.6 bp.
- **History.** Rejected on 2026-12-04 under C1; the results audit (M3) reversed it on 2026-12-05
  because C1 entered the brief after the results; README Amendment 1 adopted reading B and raised
  the study to L2 (verdict watch, Grok and Antigravity pending).

## 2. Verification (errors found, with file:line; effect on verdict)

What I ran (scripts and outputs in `ANN-1_work/`): both `study.py` files against the ATT-1 extract
(Claude: `results.json`, `events.csv`, `trials.jsonl` byte-identical; Codex: 12,915 fields
identical, only the registration hash differs because the README was amended); my own
recomputation of the 428 event returns from the 14:59 bars (largest difference 0.0005 bp against
Claude, 0.0 against Codex). The code is causal (positions come from published calendars and from
which bars exist; entry and exit are 14:59 bar closes; no return spans two contracts), costs are two
`desk-v1` orders at USD 3k DV01 as `PROCESS.md` section 3 requires, the Newey-West lag is the
registered one (4), and each study applies the kill rules to its own numbers correctly.

**E1. The premise of Amendment 1 is wrong for the one event that decides the gate (changes the
verdict).**

- `README.md:133-136`, `review_r1.md:19` and `:52-54`, and `codex/REPORT.md:155` say 2013-07-05 is
  dropped because the July 4 half-session has no 15:00 mark. The extract has **no 2013-07-04
  session**: its session list goes from 2013-07-03 to 2013-07-05, with no bar between 17:00 on
  July 3 and 18:00 on July 4 New York. Nine holiday mornings in a row are missing in the same way
  (2012-11-22, 2013-01-21, 02-18, 05-27, 07-04, 09-02, 11-28, 2014-01-20, 02-17) while every other
  holiday half-session of 2010-2023 is present (`ANN-1_work/out_a2_sessions.txt`). The vendor marks
  those days "available"; it is most likely a gap in the vendor history, not a market closure
  (see the exchange schedule below), and `configs/data_quality.csv` does not list it (only
  2014-10-03).
- Codex's own drop reason for 2013-07-05 is `entry_session_missing_from_extract`
  (`codex/results.json`, `H1.development.data_drops`), not a missing mark. Its "previous session"
  is the previous weekday of `cme_sessions()` (`codex/study.py:302-304`;
  `src/ustalpha/combo/panel.py:42-63`: every weekday minus full closures), a calendar written for
  COMBO-1 that neither the pre-registration nor the brief names. 2019-07-05 is a different case:
  the 2019-07-04 half-session is in the data and has no 15:00 mark
  (`entry_1500_mark_missing_in_exit_front`).
- Claude's study did not skip a half-session in 2013 either: `claude/events.csv` shows
  `sessions_spanned = 1` for 2013-07-05, and `claude/REPORT.md:54-55` says its convention changes
  one event, 2019-07-05. The review and the audit both treated the two events as the same case.
- Applied to the data the pre-registration names (reading C), the literal text ("entered at its
  15:00 mark of the previous session; an event without both marks in that contract is listed and
  dropped", `README.md:37-39`) trades 2013-07-05, because both marks exist, and drops only
  2019-07-05: development +0.442, t 1.30, **kill criterion 1 rejects**. To be fair to the audit:
  with complete vendor data the local-date labelling would show a half-session on 2013-07-04 and
  the literal text would drop both events (reading B). So the gate turns on how a holiday morning
  is labelled, not on anything the rule earns.
- The exchange's own definition sides with reading A. A broker's copy of CME's 2013 Independence
  Day schedule (https://www.cannontrading.com/community/newsletter/Fourth-of-July-Holiday-Schedule-2013;
  the CME notice itself not read) says Globex rate products opened at 17:00 CT on July 3 for trade
  date Friday July 5 and halted at 12:00 CT on July 4. There was no July 4 trade date; the CME
  session before July 5 was July 3. `panel.py:46-47` says the same about its own labels.
- A desk running "long from the 15:00 before a release" would have bought at 15:00 on July 3, the
  last 15:00 before the release, and lost 19.9 bp (about USD 60k at 3k DV01). That loss is the kind
  of outcome an announcement premium is supposed to pay for; removing it by a missing-data rule and
  passing by 0.04 as a result is not evidence.
- Even taken at face value the margin is not a margin: under reading B, removing any single one of
  67 of the 264 events (25%) puts t below 1.5, and one more ordinary −5 bp event gives 1.48
  (`ANN-1_work/out_a3_readings.json`).

My ruling: the audit was right that a convention written after the results (C1) cannot decide the
study, but Amendment 1 is also written after the results, picks the one reading that passes, and
rests on a wrong description of the data. Two blind implementations read an ambiguous clause
differently; the honest record is "development t 1.30 with the trade a desk would have held, 1.54
without it", and kill criterion 1 is not passed.

**Smaller findings (none changes the gate).**

- E2. `codex/study.py:302-306` builds the month-end blackout on the synthetic weekday calendar,
  Claude on EOM-1's trading days; the two sets differ on 13 days each way (Memorial Day and
  Thanksgiving weeks). No release day is among them, so H1 is unaffected, but the two benchmarks
  (1,261 against 1,218 development sessions; Codex also lists 107 pricing drops, the holiday
  half-sessions and the sessions after them) are not the same statistic: +0.63 (Welch t 1.76)
  against +0.73 (t 2.05).
- E3. Rule 3(a) as registered excludes "an FOMC statement day of any kind"; an unscheduled
  statement is not known at 15:00 the day before. Zero H1 exclusions come from it (Codex checked).
- E4. The extract's front label for a day uses the previous session's full volume, complete after
  the 15:00 entry. Two H1 events sit on switch days (2012-06-01, 2018-06-01); the new contract
  already led by 15:00 on both.
- E5. Records that repeat the Amendment-1 description ("each after the July 4 half-session",
  "previous session has no 15:00 mark") and need correcting whatever is decided: `decision.json`
  (gate text), `research/signals/in_study.toml:233`, `research/trials.csv:82`,
  `research/signals/QUEUE.md:147-149`, `research/signals/pending_studies.toml` (ANN-1 note),
  `research/briefs/signal_ann1_study.md:33-35`.
- E6. The nine missing holiday mornings affect any study that uses "the previous session" on daily
  or overnight marks; they should be a flagged row in `configs/data_quality.csv`.
- E7. Registration order is not auditable (README 07:17, first results commit 07:31; audit M7).
  Recorded, not changed.

## 3. Was the idea tested in its best form? (mechanism, literature, missed versions)

The test was the natural one, and the study was honest about its power. What the literature says,
checked at source:

- **Savor and Wilson (JFQA 2013)**, authors' 2011 draft read
  (https://faculty.wharton.upenn.edu/wp-content/uploads/2012/04/Draft20111128p_edited.pdf):
  Treasuries 1961-2009; announcement minus other-day excess return +2.6 bp (5-year, t 2.57), +3.4
  (10-year, t 2.23), +4.1 (20-year), +4.5 (30-year), −0.5 (1-year). The proposal's figures are
  right. Three points the study did not weigh: (i) it took 48 years to reach t 2.2; (ii) the
  announcement set includes FOMC days, which ANN-1 removes and which FOMC-1 already trades; (iii)
  the paper's model gives bonds a premium only "provided that inflation risk premia are positive",
  and the subsample checks in the sections I read are for stocks and bills, not bonds.
- **Faust and Wright, "Risk Premia in the 8:30 Economy" (Quarterly Journal of Finance 2018)**,
  abstract read (https://ideas.repec.org/a/wsi/qjfxxx/v08y2018i03ns2010139218500106.html): with
  intraday data, some but not all of the time-varying expected bond return accrues around
  announcements, with more six-month predictability inside announcement windows. This is about a
  conditional premium, not an unconditional mean.
- "Is There a Macro-Announcement Premium?" (Management Science, doi 10.1287/mnsc.2024.06960): seen
  only as a search abstract (the premium is estimated to be small, the average announcement return
  mostly policy surprises and small-sample luck); authors not confirmed, so I do not rely on it.
- I found no verified post-2010 Treasury estimate, as the proposal said.

What our own data add (exploratory, both windows already seen; gross bp, reading A;
`ANN-1_work/out_a4_anatomy.json`, `out_a5_benchmark.json`):

| segment of the hold | development (265) | validation (163) |
|---|---|---|
| 15:00 to 08:29, before the release | +0.07 (t 0.4) | +0.62 (t 1.8) |
| 08:29 to 08:35, the release itself | −0.01 (t −0.1) | −0.54 (t −1.9) |
| 08:35 to 15:00, after it | +0.43 (t 1.9) | +0.14 (t 0.4) |

- The release itself, where a risk-resolution premium should be paid, earns nothing or loses. The
  positive mean sits after the release in one window and the night before in the other.
- By series the ranking is the reverse of the risk resolved: payrolls (the largest jump, sd 5.2 bp)
  −0.30 pooled, CPI (3.8 bp) +0.65, PPI (1.7 bp) +0.89, and PPI's gain is earned the night before.
- Payrolls are always on a Friday, and ordinary Fridays were positive in both windows. Matched by
  weekday, release minus other days is +0.59 (t 1.5) in development, +0.22 (t 0.3) in validation,
  +0.45 (t 1.3) pooled.
- In development the long drift of ZN was earned at month-end (+1.12 bp a day, t 4.1) and in FOMC
  windows (+0.40); release days (+0.50) look like FOMC-window days, and every other day lost (−0.14).

So the premium probably exists at about the published size, and our sample cannot tell it from the
average direction of 13 years of data surprises. Versions I considered and why none is a reopen:

- **CPI and PPI only.** Positive in both windows (pooled +0.77 gross, t 2.4, 275 events). But the
  split was seen in both windows, it is the best of seven possible subsets, the mechanism does not
  fit (largest for the least important release, earned before it), and the clean window holds
  about 38 such events: expected t 0.8 even if the whole in-sample estimate were true.
- **A narrow hold through 08:30** (less noise per event): the release window's mean is ≤ 0 here,
  and event-time cost is a floor.
- **A conditional premium** (high implied volatility, or a term-premium state as in Faust and
  Wright): halves the sample and needs an effect about three times the unconditional one; no
  verified Treasury evidence; slow conditioning variables give few independent regimes in 13 years.
- **Other maturities, the pre-release drift, no exclusions**: registered as S3-S6 and tested; ZF
  and ZB give the same yield-bp mean on the same days, the pre-release mean is zero.
- **FOMC days**: the best-supported part of the premium is FOMC-1.

## 4. Recommendation in detail (PASS reason)

No version is worth a study, for three reasons that do not depend on which reading of the gate one
prefers.

1. **The remaining plan cannot inform.** The Grok and Antigravity studies would recompute a
   deterministic number already matched to 0.01 bp on 426 events; each can only return 1.30 or
   1.54 according to the same labelling choice. The unspent window has 57 release days, about 55
   after exclusions (calendar count, no prices read). With a per-event sd of 6.3 bp the standard
   error is 0.85 bp: a literature-sized premium (0.35 bp net) has expected t 0.41, the development
   estimate 0.61. A holdout mean above zero occurs 66% of the time if the premium is real and 50%
   if it is zero; t ≥ 1.0 occurs 28% against 16%. Adding 2025-08..2026-11 (about 42 more events)
   raises expected t to 0.5-0.8. A t of 2 needs 950-1,300 events at the literature size (31-42
   years) or 430-590 at the development estimate (14-19 years). Running the holdout would mostly
   decide, by coin flip, whether an unconfirmed sleeve is labelled watch.
2. **The prize is small.** At the literature size the sleeve earns about 11 bp a year, USD 32k, or
   USD 130 a trading day at USD 3k DV01, Sharpe about 0.3; at the development estimate USD 190 a
   day, Sharpe 0.5; validation shows Sharpe 0.12-0.16. It is long duration only, on 12% of days.
3. **The 08:30 window has other claimants.** ATT-1 declares the same holdout; spending its
   release-day 15:00 marks on a test with no power is a cost with no return.

What closing means in the records (for the orchestrator; I edited nothing): stage closed, verdict
rejected, use none, not raised to L2; gate note "development +0.442 bp, t 1.30 with the 2013-07-05
payroll held from the last 15:00 mark before it (the exchange's trade date and the executable
trade); +0.519, t 1.54 only when it is dropped; kill criterion 1 not passed"; remove ANN-1 from
`pending_studies.toml`; leave the 08:30 holdout unspent; keep the existence note (release days
beat other days by about +0.6 bp, +0.45 weekday-matched, the published size, not significant in
13.5 years) for the textbook page as a replication that is consistent with the literature and not
tradable on its own. A Grok worktree for ANN-1 exists; I did not read it.

## 5. Confidence and what would change my mind

- Verification: high. Both studies reproduce exactly; the absence of 2013-07-04 from the extract
  and Codex's drop reason are facts in the files. That Globex traded that morning for trade date
  July 5 rests on a secondary source; if CME was in fact closed, reading B has no basis at all, so
  the conclusion only gets stronger.
- That the gate is not passed: fairly high (about 80%). A reader who holds that the project's
  local-date labelling defines "session" can defend reading B; the recommendation does not depend
  on it.
- That no further study is worth running: high (about 90%).
- That a premium of roughly 0.4 bp exists: moderate; our estimates agree with it and cannot
  confirm it.

What would change my mind: (1) a long-sample replication (daily yields and BLS dates before 2010)
showing a premium of 1 bp or more per event in a state known before the release, which would give
an expected t near 2 on about 100 clean events; (2) consensus-forecast data that allow a
pre-registered surprise-adjusted test with half the noise; (3) a decision by the owner that
literature-backed sleeves with Sharpe near 0.3 may enter the combined book on prior alone, in
which case ANN-1 is a cheap duration tilt to be sized, not a signal to be studied further.
