# HLW-1: Fable review (2026-12-05)

RECOMMENDATION: PASS

The rejection is correct and I would close the signal for good, including the two replications
still owed by Grok and Antigravity. Both studies reproduce exactly (718 and 4,957 result fields, no
difference), and my own code rebuilds H1 month by month to 0.0005 bp with the same positions. The
registered test was not a fair test of the paper: its short-rate measure had the wrong sign in 41 of
97 development months, and its primary rule was chosen from a table in the paper whose two rows are
swapped (in the paper's own sample the sign rule's Sharpe at six months is 0.43, not 0.63). I
therefore tested the faithful forms myself, on windows already seen: the true 2-year yield change,
six decision days, the paper's own linear rule with the paper's own short rate. None reaches the development gate (best
t 1.27), and none adds anything to simply holding the flattener. The reason is in the paper's own
data: replicated on the Fed's zero-coupon curve, its timing effect is a 2000-2009 result (t 2.4);
in 2010-2019, still inside the paper's sample, it is t 0.6. The mechanism itself, a long end that
gives back after short rates rise, has the wrong sign after 2010. What made the slope rule pay in
2020 and 2022 was the 2-year continuing to move, which is the front-end trend question already
closed under TSM-1. A rule with a realistic Sharpe of 0.2-0.4 cannot be confirmed on the 47 clean
months that remain, and would not move the book if it could. No study is worth running.

## 1. What was tested and the result (short)

Pre-registered 2026-12-04 at level L2 from Hanson, Lucca and Wright (QJE 2021). H1: on the 10th
trading session of each month at 15:00 New York, hold a DV01-neutral ZT-ZN flattener (long ZN, short
ZT, USD 3k DV01 per leg) if the ZT-implied 2-year yield rose over the last 126 sessions, the
steepener if it fell; hold to the next decision. Cost `desk-v1` at USD 3k DV01 per order; a reversal
is two orders per leg, a roll two. Kill 1: development mean monthly net ≤ 0 or NW t < 1.5. Seven
secondaries (look-backs 21, 63, 252; ZF long leg; scaled; a 2-session impulse rule; the GSW 1-year
as the short rate). Windows: development 2010-06..2018-12, validation 2019..2022, holdout
2023-01..2026-11 declared and never run.

| | Claude | Codex |
|---|---|---|
| H1 development, net bp a month (NW t) [months] | −0.60 (−0.43) [97] | −0.33 (−0.22) [91] |
| H1 validation, net (NW t) | +0.23 (0.12) [48] | +2.44 (1.59) [47, 6 flat] |
| Static flattener, development (NW t) | +2.29 (1.73) | +2.55 (1.80) |
| H1 minus static, development (NW t) | −2.89 (−1.21) | −2.88 (−1.13) |
| Best secondary, development | impulse rule +1.39 bp a trade (t 1.08, 55 trades) | the same |

Verdict on record: rejected at kill 1 in both studies, use none, stage *in review* (Grok and
Antigravity owed under the fast track), holdout unspent.

## 2. Verification (errors found, with file:line; effect on verdict)

What I did (scripts and outputs in `HLW-1_work/`):

- **Re-runs.** `research/signals/HLW-1/claude/study.py` against the frozen extract reproduces
  `results.json` (718 fields), `months.csv` and `trials.jsonl` with no difference, including the
  causality check. A copy of `codex/study.py` reproduces its `results.json` (4,957 fields).
- **Independent recomputation** (`verify.py`, `common.py`: own marks, single-contract returns,
  10th-session decisions, 126-return sum, orders, desk cost). All 145 months have the same decision
  date and position as Claude's table; the largest difference in gross or net is 0.0005 bp (rounding
  in the csv). Development −0.547 gross, −0.598 net (t −0.43); validation +0.229 net (t 0.12);
  static flattener +2.294 (t 1.73) and +1.810 (t 1.13).
- **Signs and durations against an outside source** (`cash_vs_futures.py`). Monthly ZN returns
  against the GSW 7-year zero: correlation 0.995, slope 0.97-0.98. ZT against the 2-year zero:
  0.98-0.99, slope 0.94-1.02. So the legs are what they claim to be and "DV01-neutral" holds to
  about 5% with the fixed durations.
- **Causality.** Signals use returns up to the decision mark only; positions earn from the next
  return; GSW rows enter by `available_at`. I found no look-ahead in the signal.
- **Costs and kill rule.** Orders are |Δw| per leg, or close plus open at a roll, each at the 3k
  per-order desk cost (`claude/study.py:422-423`), as registered. Cost is 0.05 bp a month; the rule
  loses before costs. Kill 1 fires on the mean alone. No cost or convention choice decides this.

Errors and weaknesses (none changes the verdict):

1. **Claude's tick stress is wrong by a factor of about five.** `claude/study.py:146-152` looks a
   tick up by instrument id alone; the vendor reuses ids, so the stress (`:195-198`) uses another
   product's tick in 1,262 (ZT), 1,962 (ZF) and 929 (ZN) of 3,141 sessions. With the contract's own
   tick the stressed net is −0.92 bp a month in development and +0.03 in validation, not −2.52 and
   −2.80 (`claude/REPORT.md:119`, `:234-236`). The impulse rule is +0.64 bp a trade under the stress
   (t 0.49), not −4.58 (`claude/REPORT.md:178`, `:275`). So `review_r1.md:24`, "turns negative under
   the tick stress", is false; Codex's own figure was +0.88. The convention in `PROCESS.md` 2b
   fixed this for later studies, but these numbers were never corrected.
2. **Codex's tick stress is a little low in development.** `codex/study.py:418-421` uses today's ZT
   tick for every date; the ZT tick was twice as large before the 2019-01-14 trade date. Its
   development stress cost is 0.29 bp a month against 0.37.
3. **The paper's Table A.9 has its two rows swapped, and the pre-registration inherited it.** On
   the Fed's GSW curve I reproduce seven of the paper's coefficients to two decimals (section 3), so
   the data line up. On the same data the *sign* rule gives Sharpe 0.36 / 0.56 / 0.43 / 0.42 for
   look-backs of 1 / 3 / 6 / 12 months and the *linear* rule 0.43 / 0.53 / 0.63 / 0.58: each matches
   the row the paper prints under the other label, in all four columns. Affected:
   `research/lit/hlw1_hanson_lucca_wright_2021.md:54` and `:95`, `README.md:16-17` and `:94`,
   `claude/REPORT.md:196-202`, `codex/REPORT.md:125-127`. Effect: H1 is the paper's weaker rule, and
   the power note should read t ≈ 1.2 at the paper's full size (0.43 × √8.1), not 1.8. The test
   could not be expected to pass even with the effect intact; it was L1 material registered as L2.
4. **The registered signal is not the 2-year yield change** (`README.md:38-40`). Chained ZT returns
   include carry and roll-down, about 3 bp of yield a month on the steep 2011-2018 front end. The
   sign agrees with the GSW 2-year change in 56 of 97 development months. Claude's study found this
   and `review_r1.md` records it. The review's conclusion that it "does not hide a paper-sized
   effect" rested on secondary 7 alone, whose 1-year signal was pinned near zero for five of the
   eight years. My checks in section 3 support the conclusion on firmer ground.
5. **Codex's validation number is not the registered rule.** It keeps missing marks inside the
   126-session window, so H1 is flat from March to August 2020. Already recorded (results audit
   m15). The +2.44 (t 1.59) should not be quoted as a second estimate.
6. **Roll contract chosen with two hours of look-ahead**, and signal and fill share one print. Both
   are shared conventions (see the TSM-1 review); immaterial for a 126-session sum.
7. **Prior exposure, small.** `README.md` section 2(c) holds for curve statistics. One related
   number exists for 2023-2026: FOMC-1's holdout published ZN's meeting-window return by the sign of
   ZT's 20-session return (`research/signals/FOMC-1/holdout_fomc1.py:318`, `:334`).
8. **Order of registration.** The README commit precedes Claude's first results by 18 minutes and
   both intake files name it as source commit; no dispatch time was logged (audit finding M7's
   class). Irrelevant to a rejection.

## 3. Was the idea tested in its best form? (mechanism, literature, missed versions)

No. But the best forms fail too. Everything below is post hoc on development and validation, which
were already seen; each line is one more trial and none is a candidate. No holdout row was read.

**What the paper says** (NY Fed Staff Report 810, April 2021 revision, read in the tables cited).
Post-2000, at a one-month horizon, a 1-point rise in the 1-year yield over six months predicts
−0.09 (se 0.02) on the slope portfolio, +0.05 (se 0.02) on the level portfolio and +0.33 (se 0.24,
not significant) on the 10-year bond (appendix Table A.7). In yields (Table 2): slope −0.11 a month,
level +0.08. So about three quarters of the predicted flattening is the short rate continuing to
rise, and one quarter is the long end coming back. The effect on yields is flat beyond 5 years
(appendix Figure A.3), so ZN or ZF is the right long leg and no 5s10s or 10s30s trade follows. The
1-year is the paper's short rate. The paper prints no result for any sub-period after 2008. I found
no published re-test on data after 2019 (three searches, 2026-12-06).

**The paper's own data, split by period** (`l0_gsw.py`; GSW zero curve, month-end, the paper's
1s10s portfolio and 1-year signal). My replication for 2000-2019 gives +0.329 / +0.048 / −0.090 for
Table A.7 and −0.36 / −0.52 / +0.86 / −1.23 for Table 3 at six months: the paper's numbers.

| period | static flattener Sharpe | sign rule, 6 months: Sharpe (timing t) | linear rule, 6 months: Sharpe (timing t) | 10-year yield after a short-rate rise (Table 3 form, 6 months) |
|---|---|---|---|---|
| 2000-01..2009-12 | −0.30 | 0.57 (+1.5) | 0.85 (+2.4) | −0.27 (t −1.3) |
| 2010-01..2019-12 | +0.74 | 0.25 (+0.6) | 0.46 (+0.6) | +0.46 (t 0.6) |
| 2010-12..2018-12, our development | +0.76 | 0.13 (0.0) | 0.48 (−0.3) | −0.74 (t −1.6) |
| 2019-01..2022-11, our validation | +0.32 | 0.62 (+1.6) | 0.54 (+1.2) | +1.53 (t 2.1) |
| 2010-01..2022-11 | +0.63 | 0.38 (+1.3) | 0.38 (+1.1) | +1.80 (t 4.1) |

"Timing t" is the NW t of the rule's P&L minus its average position times the static flattener.
Three things follow.

- The paper's timing effect is a 2000-2009 result. By five-year block the sign rule's Sharpe is
  0.97, 0.15, 0.20, 0.22, then 1.00 in 2020-2022; the first five years carry 66% of the linear
  rule's 2000-2019 profit and 2010-2019 carries 7%.
- In our development window the paper's best rule in the paper's own instrument has Sharpe 0.48
  (t 1.50). All of it is the average flattener tilt in a decade when the static flattener had
  Sharpe 0.76. Its timing part is t −0.3.
- The mechanism, a long end that gives back, is not there after 2010. The 10-year yield's response
  has the right sign but no significance in development, and the wrong sign with t 2-4 once 2019-2022
  are in. The 10-year bond's one-month return after a short-rate rise goes from +0.33 in the paper
  to −1.36 (t −2.8) in 2010-2022.

**The futures legs with faithful signals** (`diag.py`, `linear_rule.py`; gross, the desk cost is
0.05 bp a month; the linear rule holds one unit of position per 25 bp of six-month change, so its
bp are on a different scale from the sign rules and only its t and its timing part compare).

| version | development, bp a month (NW t) | minus static, or timing part | validation |
|---|---|---|---|
| H1 as registered | −0.55 (−0.39) | −2.89 (t −1.21) | +0.28 (0.14) |
| H1 on decision day 1 / 5 / 15 / 20 / last (a 20th session exists in 82 of 97 months) | −1.33 / −0.33 / +0.14 / +0.91 / −1.92 (t −1.4 to +0.5) | | +2.9 / +0.5 / +1.4 / +3.0 / +1.1 |
| Sign of the GSW 2-year change (rows usable at the decision) | +0.20 (0.15), flattener 70% of months | −2.13 (t −1.17) | +1.96 (1.07); minus static −0.18 |
| Same, month-end, no publication lag (not tradable) | +1.88 (1.25) | static earns +2.28 | +2.40 (1.43); static +2.12 |
| Paper's linear rule, GSW 2-year | +0.91 (0.81) | timing −0.29 (t −0.23) | +7.5 (1.07) |
| Paper's linear rule, GSW 1-year (the paper's short rate) | +1.23 (1.27) | timing −0.06 (t −0.06) | +8.9 (1.13); 2022 earns +540 of a +418 total |

No version reaches t 1.5 in development and none beats holding the flattener. The decision day
does not matter: the registered 10th session sits in the middle of the range.

**Which leg paid** (GSW 2-year sign, 10th session; mean bp a month after a rise against after a
fall). Development: curve +1.80 against +3.56, ZN +2.94 against +4.45. The curve flattened more
after the 2-year had *fallen*. Validation: curve +4.81 against +0.16 (t 1.4), but ZN −10.2 against
+5.5 (t −2.1) and ZT −15.0 against +5.4 (t −3.0). In 2019-2022 the long end kept going in the same
direction; the flattener gained only because the 2-year moved further still. That is front-end
momentum in two policy episodes (the 2020 cuts and the 2022 hikes), not the paper's reversal. It is
the TSM-1 question: registered, rejected, and reviewed as one episode.

**Other versions considered.**

- *Outright ZN after a short-rate rise* (the paper's Table 4). Not significant at one month in the
  paper itself; wrong sign here in both windows.
- *A forward-rate trade (ZF-ZN, ZN-ZB).* The paper predicts no relative move beyond 5 years, and
  the 10-year forward's reversal is also gone after 2010 (+1.56, t 3.5 in 2010-2022).
- *The impulse rule with longer holds* (the original proposal). The paper tests no daily impulse.
  t 1.08 is the best of nine lines, where the expected best of nine empty lines is about 1.5. It
  had 55 trades against the 110 its card planned. PFD-1's placebo (ZN after 2-day ZT moves, 1,902
  anchors) earned +0.17 (t 0.34). Longer holds leave about 25 independent trades.
- *An FOMC-day version* (the paper says FOMC-day moves reverse most). PFD-1 already shows hikes
  followed by ZN reversal in development (8 of 9) and by continuation in validation. Choosing that
  cut now would be mining PFD-1's failed result, on nine events.
- *Conditioning on mortgage refinancing* (the paper's main channel). It needs months when short
  rates move and refinancing is in the money. 2010-2022 has almost none (the short rate was pinned
  in 2010-2015 and 2020-2021), the pre-registration itself calls the channel dormant in 2023-2026,
  and the conditioner needs paid MBS data. There is no sample to test it on.
- *The paper's 1s10s with a SOFR or Eurodollar front leg.* The cash replication above is that
  trade without costs: timing t −0.3 in development.
- *Three-month holds in tranches.* The signal reverses 22 times in 97 months; the positions would
  be nearly the same.

## 4. Recommendation in detail (PASS reason)

1. **The registered rule is rejected correctly.** It loses before costs, reproduced by two studies
   and by my own code.
2. **The faithful forms were worth checking, and they fail.** With the true yield change, any
   decision day, the paper's better rule and the paper's own short rate, the best development t is
   1.27 and the timing value over the static flattener is zero or negative every time.
3. **The source effect ended before our sample began.** In the paper's own data the timing t is
   2.4 in 2000-2009 and 0.6 in 2010-2019. The study did not kill a live effect with a narrow test.
4. **The mechanism has the wrong sign after 2010.** What remains in 2020 and 2022 is front-end
   momentum, which belongs to TSM-1 and was closed there.
5. **No version can be confirmed.** A realistic Sharpe is 0.2-0.4 (0.43 in the paper's sample,
   before costs and before decay). The clean holdout has 47 months: expected t 0.4-0.8, so a pass
   or a fail there would mean little. A forward test needs about 14 years to reach t 1.5 at a
   Sharpe of 0.4 and far longer below that. And nothing passes development, so no rule has earned
   a holdout.
6. **It would not move the book.** At USD 3k DV01 per leg the position swings about USD 38k a month
   (12.8 bp) for an expected USD 2-4k. It shares its legs and its flattener tilt with CARRY-1, POL-1
   and MMOM-1, all rejected.
7. **Data mining.** Nine lines were scored in the studies and about a dozen more here, all on the
   same 145 months. A tenth registered variant chosen now would be chosen from these results.

Housekeeping I suggest to the orchestrator (I edited nothing outside this folder):

- Close HLW-1: FINAL and registry on the existing evidence plus this review. The Grok and
  Antigravity studies cannot change a deterministic rule that two code paths agree on to 0.0005 bp;
  dropping them from `pending_studies.toml` is the owner's call, since `PROCESS.md` 2a asks for them.
- Leave the holdout unrun.
- Mark Claude's stress figures superseded (−0.92, +0.03, impulse +0.64) and strike "turns negative
  under the tick stress" from `review_r1.md`.
- Add a dated note to the literature file and a README amendment: Table A.9's rows are swapped; the
  sign rule is 0.36 / 0.56 / 0.43 / 0.42. Check the published QJE appendix when it can be read.
- Log this review's post hoc lines as diagnostics on seen windows, not candidates.

## 5. Confidence and what would change my mind

Confidence that the rejection of H1 is correct: very high (reproduced three ways). Confidence that
no untested version deserves a study: high, about 85-90%. The residual is the 2019-2022 reading. On
cash zeros with a month-end signal and no publication lag, the 2-year sign rule on 2s10s earned
+4.6 bp a month in validation (t 2.5), against +2.4 (t 1.4) for the same signal on the futures legs
and +2.0 (t 1.1) with the signal as it was available. I read that as two policy episodes and
front-end momentum, but I cannot rule out that a slope rule pays whenever policy moves fast.

What would change my mind:

- A published re-test, or the authors' own update, showing the slope coefficient near −0.09 on data
  after 2010, ideally across the paper's other countries (UK, Germany, Canada). One market with two
  policy cycles cannot show it.
- An error in my replication on the Fed curve. It matches seven published coefficients to two
  decimals, so the sub-period split uses the paper's own construction.
- Forward evidence only: if a curve position signed by the policy cycle is ever held for hedging
  reasons, its record from 2026-12 would be the first clean data. It would take many years.

Limits of this review: the paper was read in the staff-report revision of April 2021, not the
published appendix. The cash replication uses a revised curve snapshot and month-end marks. The
post hoc lines in section 3 are descriptive looks at windows already seen. No holdout data was
read, and no desk cost parameter is printed anywhere in the work folder.

Sources: Hanson, Lucca and Wright, "Rate-Amplifying Demand and the Excess Sensitivity of Long-Term
Rates", QJE 136(3), 2021 (https://doi.org/10.1093/qje/qjab011); NY Fed Staff Report 810 with the
internet appendix (https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr810.pdf:
Tables 2, 3, 4, 7, A.7, A.9, Figure A.3). Other citations are the project's own files (TSM-1, PFD-1,
CARRY-1, POL-1, MMOM-1); I did not re-read Brooks, Katz and Lustig or Hanson (2014).
