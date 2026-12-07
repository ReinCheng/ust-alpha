# REF-1: Fable review (2026-12-05)

RECOMMENDATION: PASS

The rejection is correct and I reproduced it exactly from the bars: long ZB over the day before the
refunding borrowing estimates earned +2.18 bp of yield an event in 2010-2018 (34 events, t 2.65) and
−0.42 bp in 2019-2022 (16 events, t −0.58), so kill criterion 2 fires. The idea was tested in the
form the paper describes (right day, right clock, right instruments, cost irrelevant), and no
untested version is both better founded and testable: the event happens four times a year, every
conditioner the paper offers leaves a handful of events, and 38 of the 50 events already sit inside
the EOM-1 window. Even if the 2010-2018 size came back it would add about USD 100 a trading day at
USD 3k DV01 (USD 65 at the pooled size), 2-3% of the desk's target, and it could not be confirmed
in less than about twenty years of new events. One thing in the record is wrong and should be
corrected without changing the verdict: the published reason, "it is the month-end effect in
disguise", is not what the data show. In 2010-2018 the pre-refunding day earned about 2.8 bp more
than other month-end days of the same position in the month (t 3.2); in 2019-2022 that excess was
gone (−0.85 bp, t −1.0). The honest summary is "an effect that was there until 2018 and not after",
not "an effect that was never there".

## 1. What was tested and the result (short)

- Source: Wang and Zhao, "Pre-Refunding Announcement Gains in U.S. Treasurys" (draft of 16 July
  2025, working paper, revise-and-resubmit at the Review of Financial Studies per the author's
  page): CRSP 10- and 30-year returns average +12.6 and +24.3 price bp on the trading day before the
  Monday release of the Treasury's quarterly borrowing estimates (129 events, 1991Q4-2023).
- Registered rule (H1): long ZB from the 15:00 New York mark on D−1 to the 15:00 mark on D, where D
  is the last trading day before the estimates date; desk cost, two orders of USD 3k DV01.
  Development 2010-06..2018-12, validation 2019..2022, holdout 2023-01..2026-11 (declared, removed
  from the extract, never run). Kill rules: development mean ≤ 0 or t < 1.5; validation mean ≤ 0.
- Result (Codex, Grok and Antigravity agree to the third decimal; Claude's study differs slightly,
  see section 2):

| window | events | net bp an event | t | USD an event at 3k |
|---|---:|---:|---:|---:|
| development | 34 | +2.18 | 2.65 | +6,542 |
| validation | 16 | −0.42 | −0.58 | −1,253 |

- Family of 30 registered cells (ZN, TN, ZB, UB, basket × three clocks × month-end kept or
  excluded): one to three survive Holm in development, depending on the study; none is positive
  beyond noise in validation.
  Exploratory searches (204, 373 and 536 variants in the Grok, Codex and Antigravity studies) found
  nothing that holds in validation. No round 2, no holdout run. Verdict: rejected.

## 2. Verification (errors found, with file:line; effect on verdict)

What I did: read the pre-registration, the four studies, the audit, the review, FINAL, the web page
and the paper; opened the 74-page draft of the source paper and checked the event definition, the
headline numbers and the event dates; re-ran Claude's study (a copy, in `REF-1_work/claude_rerun/`:
844 result fields, zero differences from the committed `results.json`); and wrote an independent
computation from the bars (`REF-1_work/check.py`, `intraday.py`).

Confirmed:

- **The rule matches the paper.** The paper defines the announcement date as the Monday "Primary
  Release" of the borrowing estimates, not the Wednesday statement, and the pre-announcement day as
  the trading day before it. All 50 event dates of 2010-06..2022 in
  `configs/calendars/treasury_refunding.csv` equal the paper's Table 1 (and all 60 of 2009-2023).
  The literature note `research/lit/ref1_wang_zhao_2025.md` quotes the paper accurately.
- **Numbers.** My recomputation gives ZB development 34 events, +2.181 bp, t 2.65; validation 16
  events, −0.418 bp, t −0.58, every one of the 100 marks from the 14:59 bar. ZN: +2.947 (t 3.20)
  and −0.648 (t −0.72). UB: +2.008 (t 2.46) and −0.168 (t −0.24).
- **Causality.** The calendar is published in advance, the contract is fixed at entry, the marks are
  the last trade before 15:00, and no event is near a first notice day. No look-ahead in H1.
- **Costs.** The desk round trip at 3k is about 0.03 bp against a per-event standard deviation of
  4.8 bp; the tick stress moves the mean by 0.14 bp. Cost decides nothing here, and the 15:00 marks
  are not event-time fills.
- **Verdict.** Kill 1 passes, kill 2 fires. `rejected` follows the frozen rules.

Errors and weaknesses:

1. `research/signals/REF-1/claude/study.py:54-58` counts a session as a trading day only if ZN has
   at least 1,200 one-minute bars. Ordinary quiet sessions fail (2011-04-29 has 1,082 bars,
   2012-04-30 1,191, 2013-07-29 1,183, 2013-11-04 1,193, 2014-04-28 1,199). Two consequences:
   the 2011-05-02 event is traded on Thursday 2011-04-28 instead of Friday 2011-04-29, and line 66
   (`t not in days`) drops five development events because the release Monday fails the filter
   (those four Mondays and the shortened 2012-10-29 session), although H1 never trades on the
   Monday. `claude/REPORT.md:14-15` describes these as events that
   "lack a full session", which is not the cause. Result 29 events, +2.27 (t 2.49) instead of 34,
   +2.18 (t 2.65). The audit (`audit_gemini/AUDIT.md`, finding 4) found this. **No change in verdict.**
2. `claude/study.py:100-103` (through `research/signals/SEAS-2/claude/study.py:137-142`) marks at
   the open of the 15:00 bar; `README.md:40` registers the close of the last bar before 15:00.
   Effect 0.03 bp. **No change.**
3. **The stated reason is wrong.** `FINAL.md:3-4` ("the development gain is the month-end effect"),
   `review_r1.md:18-20`, `website/signals/ref-1.md:31-32, 49, 109-110`, `papers/ref-1/paper.tex:16,
   54-55`, `research/CONCLUSIONS.md:37` ("the month-end effect in disguise") and
   `research/signals/registry.toml:200`. ZB, development, net bp a day:

   | position in the month | pre-refunding days | all other days | other Fridays |
   |---|---:|---:|---:|
   | last trading day | +4.03 (n 13) | +0.05 (n 90) | −0.36 (n 25) |
   | second to last | +3.47 (n 6) | +0.59 (n 97) | −1.34 (n 10) |
   | third to last | +1.27 (n 7) | +0.68 (n 96) | −1.20 (n 7) |

   The other month-end days of the same four months (January, April, July, October) earned −0.08
   (n 76). Each pre-refunding month-end day minus the mean of other days of the same position:
   +2.81 bp (t 3.22, n 26) in development, −0.85 (t −0.97, n 12) in validation, +1.70 (t 2.46,
   n 38) pooled. So the development gain was specific to the pre-refunding day; an ordinary
   month-end day earned about a seventh of it (+0.45 against +3.16). The dependence runs the other way: in ZN the 26
   pre-refunding days are 8% of the development month-end days and 37% of their gross P&L (102 of
   274 bp); without them a ZN month-end day earned 0.61 bp (t 2.19) in development and 1.17
   (t 2.51) in 2019-2022. Antigravity's own report had this (`gemini/REPORT.md:196-208`, "an
   apparent super-additive surge"); the review and FINAL dropped it. `review_r1.md:19-20` also says
   D "was the last trading day of the previous month"; that is true of 13 of the 34 events.
   **No change in verdict** (kill 2 fires either way), but the lesson recorded is different and it
   touches EOM-1 and the EOM-2 plan (section 4).
4. `README.md:87-88`: the attribution rule ("if the whole effect sits in month-end days, the result
   is reported as EOM-1") tests only where the events fall, not whether they earn more than other
   month-end days. With 76% of events at month end by the calendar it would fire whatever the
   truth. A design flaw of the pre-registration. **No change.**
5. `FINAL.md:7-8` says that without month-end days "no cell is positive in development". Several
   are (the 15 cells range from −2.15 to +0.73 bp, t at most 0.15, 2 to 8 events). Wording.
   **No change.**
6. `grok/results.json` still has empty `family`, `top_by_development_t` and `variants` lists,
   although `grok/REPORT.md:146` says each cell's Holm p-value is there (audit finding 1, still
   open). **No change.**
7. `research/trials.csv:51` holds one row for REF-1; the 30 registered cells and the exploratory
   variants are only in the workers' folders (Codex kept `codex/trials.csv`). Hard rule 3 of
   `AGENTS.md` asks for every trial. Bookkeeping. **No change.**

## 3. Was the idea tested in its best form? (mechanism, literature, missed versions)

**Timing, instrument, cost: yes.** The day and the clock are the paper's; ZB and UB are the right
contracts for a 30-year cash result; the studies also ran 07:30-15:00, 08:20-16:00, through the
Monday release, the 15:00 open fill, ZN, TN, ZF, ZT, baskets and a long ZB short ZN curve trade.
The paper's own yield numbers (10-year −1.54 bp, 30-year −1.71 bp) describe a level move, not a
curve move, and the futures agree (ZN +2.95, ZB +2.18, UB +2.01 bp of yield), so there is no curve
version to look for.

**What the test could not do: power.** The pre-registration said so (`README.md`, section 5). The
per-event standard deviation is 4.4 bp over the 50 events. Against the paper's size (about 1.5 bp)
the validation mean is 1.7 standard errors low with that deviation and 2.7 with validation's own
(2.9 bp): a real shortfall, not a coin toss, and the excess over other month-end days breaks
between the windows at about t 3. Under today's rules this would have been an L1 study.

**What the data say about the idea itself** (my computation, ZB net bp an event):

- Pooled 2010-2022: +1.35 (t 2.16, n 50). Development minus validation: +2.60 (Welch t 2.37).
- The development result leans on its first six events: 2010-2011 +6.92 (t 4.2); 2012-2018 +1.17
  (n 28, t 1.41); 2012-2022 +0.59 (n 44, t 0.99). By year: +7.5, +6.6, 0.0, −0.1, +1.2, +0.3, +2.8,
  +2.4, +1.6, then −1.0, +0.1, +0.2, −0.9.
- A third of the development gain arrives in the 35 minutes around 08:30 on the day itself
  (gross): 15:00 to 08:25 +0.32 (t 0.66), 08:25 to 09:00 +0.75 (t 2.62), 09:00 to 15:00 +1.14
  (t 2.08). In
  validation the three pieces are −0.67, −0.31 (positive on 4 of 16 days) and +0.59. The Friday at
  the turn of these months carries first-tier 08:30 data. The two largest development gains,
  2010-07-30 (+10.6) and 2011-07-29 (+12.3), are the days of two weak advance GDP reports (I
  checked both dates against the BEA releases; I did not check a release calendar for every event).
  Without those two days development is +1.60 (t 2.10) and the pooled mean +0.93 (t 1.62). A premium
  for fiscal uncertainty should not need the sign of a data surprise; a small sample of data days
  easily produces this.
- Away from month end the trade lost in both windows: −0.99 (n 8) and −1.81 (n 4, t −2.19),
  −1.27 pooled (n 12, t −1.07).

**Literature.** I opened the draft itself. It reports no split after 2002 other than "post-2002",
no futures test and nothing after 2023, and it calls the gain "intensifying"; the futures of
2019-2022, inside its own sample, show nothing, which the paper's tables cannot reveal. Its
month-end control (a fixed effect for the last five days) cuts the 30-year coefficient from 22.3 to
14.8 price bp (t 1.88). The same regression on ZB daily returns with position-in-month and weekday
dummies gives +1.64 bp (t 1.89) in development, −0.77 (t −0.91) in validation, +0.91 (t 1.36)
pooled: the paper's attenuated estimate, and no more. I found no other study of this effect and no
published out-of-sample confirmation.

**Versions not run as registered tests, and why none is worth one:**

| version | motivation | why not |
|---|---|---|
| Only when the debt limit binds | paper: 59.9 against 22.1 price bp | 16 such events in 32 years; the paper's "limit changes within 30 days after" is not known in advance; Codex's causal proxy leaves 9 development events, Grok's 7 in development and 3 in validation |
| Only when an FOMC statement came in the previous five days | paper: 34.6 against 5.5-8.9 price bp | already looked at: development +1.57 against +1.45 (no difference), validation +0.77 (n 8, t 0.86); about two events a year; 7 of the 16 holdout events |
| Zero lower bound, deficit years, upward curve | paper, Table 6 | regime labels, not signals; they describe 2010-2015, which is where the futures gain is |
| The Wednesday 08:30 statement (coupon sizes) | the release markets have watched since 2023 | the paper finds nothing on the Monday or the Tuesday (the day before the statement); no literature shows a drift into it; it often shares its day with an FOMC statement (FOMC-1); still four a year |
| Trade the reaction to the release | 2023-2024 episodes | a different signal, eight prints a year, usable history only inside the holdout window |
| Month-end trade conditioned on the refunding day (EOM-2 plan) | `review_r1.md:27-28` | this is the one version the results speak to: the flag multiplies the month-end day by seven in development and turns negative in validation |

None of these comes with a larger sample, and that is the binding limit, not the specification.

## 4. Recommendation in detail (PASS reason)

Close REF-1 for good. No study is worth running, for four reasons that do not depend on each other:

1. **The only clean data cannot decide it.** The holdout has 16 events (10 at month end, 6 not; by
   calendar only, no price read). With a 4.4 bp deviation its standard error is 1.1 bp: the expected
   t is 1.2-1.4 if the paper's size is true and 0.5 at the 2012-2022 estimate. A two-sided 5% test
   with 80% power needs 68-84 events at the paper's size: 17 to 21 years.
2. **The answer would not change what the desk does.** Four trades a year at +1.35 to +2.18 bp is
   USD 16-26k a year at USD 3k DV01, USD 65-105 a trading day, against a target of USD 3,000; the
   annual Sharpe ratio is 0.6-0.9 at the in-sample sizes. Sizing up does not change the ratio.
3. **It is not a new exposure.** 38 of the 50 events lie inside EOM-1's three-day window and most of
   the rest sit next to an FOMC meeting (81 of the paper's 129 events are within a week of one).
   A book that holds EOM-1 and FOMC-1 already carries these days.
4. **The most recent in-sample evidence is against it**, on four contracts and three clocks, and
   every remaining version starts from results already seen.

The `[ref1]` holdout should stay unrun: kill 2 forbids it, the same dates are the declared holdout
of other studies, and a look "for information" would decide nothing (reasons 1 and 2).

Three follow-ups that are corrections, not studies:

- **Correct the published reason** (FINAL, review, page, paper, CONCLUSIONS item 3, registry
  summary): the pre-refunding day earned far more than other month-end days until 2018 and nothing
  extra after; it is rejected because the gain did not persist, not because it was the month-end
  effect. The public title "The Pre-Refunding Gain in the Long Bond Is the Month-End Effect" states
  something the data contradict.
- **Tell EOM-1 and EOM-2.** 37% of ZN's development month-end gross P&L came from 26
  pre-refunding days; without them the month-end day earned 0.61 bp in development and 1.17 in
  2019-2022, so the month-end effect proper did not weaken between those windows. Part of what
  looks like EOM-1's decay from development is this second, vanished effect. EOM-2 should not use
  a refunding-day flag as a conditioner: it flipped sign in validation.
- **Fix or annotate** the Claude calendar filter (item 1) and Grok's empty result lists (item 6) if
  the folder is ever reused; neither affects a decision.

## 5. Confidence and what would change my mind

- Verification: high. Three studies agree exactly, my independent computation matches them to the
  third decimal, and the one divergent study is explained line by line.
- That no version is worth a study: high. It rests on arithmetic (four events a year, 4.4 bp of
  noise, USD 100 a day at best), not on a reading of the mechanism.
- Whether the 2010-2018 gain was a real premium or luck: open, and I do not think it can be
  settled. The pooled excess over other month-end days is +1.70 bp (t 2.46) and the paper has t 3.3
  over 32 years; against that, the gain needs 2010-2011 and two weak GDP reports, fails away from
  month end, and stops in 2019.
- I would reconsider if (a) the paper's revision or another study showed the effect after 2023
  with a state variable known in advance that is not a regime label, or (b) the same mechanism were
  shown on a class of fiscal announcements with dozens of events a year, which would be a new
  signal with its own registration, or (c) the desk decided that sleeves worth USD 100 a day are
  worth carrying, in which case the cheapest evidence is forward tracking of four days a year, not
  a study.
