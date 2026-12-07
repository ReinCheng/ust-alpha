# FOMC-1: Fable review (2026-12-05)

RECOMMENDATION: KEEP

H1 (long ZN from 15:00 two trading days before each scheduled FOMC statement to 15:00 the day
after) is computed correctly, follows its pre-registration and its kill rules, and I reproduced it
three ways. It is alive, but as a small, low-Sharpe event premium, not as the result the label
`validated` and the holdout figure suggest: over all 131 meetings 2010-06..2026-10 it earned +12.9
price bps a meeting after costs (about +2.0 bp of yield), plain t 2.10, Newey-West t 1.75, annual
Sharpe about 0.45-0.5; from 2012 on the mean is +5.7 (t 0.95). What keeps it is that three
non-overlapping samples all show the published size, the cost is a few percent of the edge, other
days earn nothing, and thirty years of independent literature point the same way. No further
historical study is worth running (every window is spent and no variant can be told apart from the
primary), and forward data cannot decide it either (about 120 meetings are needed for t = 2). The
right next step is to carry it in the frozen forward book at a small risk weight, with the pooled
estimate in place of the holdout estimate in every planning number. H2 (follow or fade the statement
move at the press conference) stays closed for good: PASS on that variant.

## 1. What was tested and the result (short)

- **H1 (decides).** Long the front ZN contract from the 15:00 New York mark on T-2 to the 15:00 mark
  on T+1, T = statement day of each scheduled meeting. Cost `tick-v1` (one tick + USD 2.50, about
  1.4-1.6 price bps, 0.25 bp of yield); stress 1.5 ticks; desk view beside. Gates: development mean
  net > 0 and NW t ≥ 1.0; validation mean net > 0; other-days placebo; non-month-end development
  meetings > 0; holdout mean net > 0, `validated` if NW t ≥ 1.0, else `watch`.

  | window | meetings | net pbps | NW t | plain t | SD |
  |---|---:|---:|---:|---:|---:|
  | development 2010-06..2018-12 | 69 | +9.89 | 1.03 | 1.20 | 68.4 |
  | validation 2019..2022 | 31 | +11.12 | 1.00 | 0.99 | 62.5 |
  | holdout 2023-01..2026-10 | 31 | +21.20 | 1.22 | 1.44 | 81.8 |
  | all three (my pooling, descriptive) | 131 | +12.86 | 1.75 | 2.10 | 70.1 |

  Verdict by rule: `validated`. Four studies (Claude, Codex, Grok; Antigravity after the holdout)
  agree to the last digit on development and validation.
- **H2 (decided separately).** At the press-conference start, take the sign of the ZN statement move
  (S-10 minutes to P) if the correlation of statement and press-conference moves over the previous 8
  press conferences is positive, the opposite sign if negative; exit at P+60. Development +4.43 pbps
  a trade (t 1.16, 26 trades); validation -2.42 (t -0.74, 31). Kill criterion 2 fires: `rejected`,
  holdout not run.

## 2. Verification (errors found, with file:line; effect on verdict)

What I ran (scripts and outputs in `FOMC-1_work/`):

1. **Re-run of the study code.** `claude/study.py` against the FOMC-1 extract reproduces
   `results.json`, `events_h1.csv` and `events_h2.csv` byte for byte.
2. **Independent re-computation of the H1 primary** (`verify_h1.py`, my own code): 100 meetings, the
   same contract at every meeting, largest difference from the committed per-event file 0.00005 pbps;
   every entry and exit mark comes from the bar that starts at 14:59. Development +9.892 (NW t
   1.031), validation +11.123 (1.004).
3. **Independent re-computation of the placebo** (`control_check.py`): development 1,603 windows,
   +1.74 gross; validation 711, -3.46: exact matches.
4. **Holdout arithmetic** from `holdout_fomc1_events.csv` (`pooled.py`): mean +21.195, NW t 1.2155,
   the by-year means and the leave-one-out lines match `holdout_fomc1.json`. I did not read or run
   any holdout data.
5. **Causality.** Entry and exit days come from a calendar published a year ahead; the mark is the
   close of a bar that ends at the clock; the front contract is chosen by the previous session's
   volume (`src/ustalpha/data/reference.py:17`); the first-notice rule is known in advance. The
   trading-day list is built from realized bars (`holdout_fomc1.py:87`; results audit m10), but no
   unscheduled closure falls inside any FOMC window. The 2025-06-18 meeting exits on 2025-06-20
   because the Juneteenth session ends before 13:00: that is the registered rule, applied as written.
6. **Costs and kill rules.** `tick-v1` decides (registered 2026-11-30), 1.5 ticks is the stress, the
   desk view is reported and decides nothing: as `PROCESS.md` section 3. All five H1 gates and both
   H2 gates are applied as written (`README.md:156-163`).
7. **Order.** Pre-registration `cfd2dbf` 22:05, round 1 `4dfa22d` 23:11, holdout plan and script
   `e8c8517` 23:36, holdout result `9eb5efd` 23:36 (all 2026-11-30).

Findings. None changes either verdict.

| # | where | finding | effect |
|---|---|---|---|
| F1 | `README.md:102`, `:156` | The development gate passes at NW t 1.031 with the registered lag (3). With lag 4 it is 0.970; plain t is 1.20; at 1.5 ticks 0.966; without 2011-08-09 0.80. | Verdict follows the rule; the margin is an accident of the lag formula. |
| F2 | pooled series | Per-meeting P&L is serially correlated (lag-1 autocorrelation +0.23 over 131 meetings): 2010-11, 2019-20 and 2023-24 average +52.9 (44 meetings), the other 87 average -7.4. Statistics that treat meetings as independent (the page's annual Sharpe, `website/signals/fomc-1.md:196`) overstate confidence by about a fifth (NW t 1.75 against plain 2.10). | Lowers the pooled t; no gate affected. |
| F3 | pooled series | The pooled result rests on 2010-2011: from 2012 on, 118 meetings, +5.74 pbps, plain t 0.95, NW t 0.86. Since 2021, 47 meetings, +9.44 (t 0.83). 2025-2026, 15 meetings, -7.03 (t -0.77). | Evidence is thinner than `validated` reads. |
| F4 | `research/CONCLUSIONS.md:53-54` | The sleeve's planning figures (USD 320 a day, Sharpe 0.73) are the holdout figures, the highest of three window estimates. The pooled estimate gives USD 194 a day at eight meetings a year (USD 170 at seven) and Sharpe 0.52 (0.49 at seven; about 0.43 after the serial-correlation adjustment). | Overstates the sleeve by about 60%. Should be corrected. |
| F5 | `FINAL.md:84` | "outside the papers' samples" is too strong: BIS WP 1252 runs to August 2023 (5 of the 31 holdout meetings), and the 2026 draft of Pan and Peng runs to December 2025. The page's conclusion already reports the 26 later meetings (+14.79, t 0.81). | Wording. |
| F6 | `website/signals/fomc-1.md:318` | The page says the FOMC-minus-control difference was not tested. I tested it (`control_check.py`, `pooled_control.py`): development +9.6 gross pbps (t 0.98), validation +16.0 (t 1.39), holdout +25.7 (t 1.44, from the published means); pooled +14.9 (t about 2.0). Against a weekday-matched control (Monday 15:00 to Thursday 15:00, the pattern of 89 of the 100 development and validation trades): +13.4 (t 1.33) and +12.0 (t 0.97). No weekday effect explains it. | Supports kill criterion 3 in a sharper form. |
| F7 | `FINAL.md:27`, `:98`; `HOLDOUT.md:6` | "Gemini: pending" is stale: the Antigravity study is in `gemini/` (run after the holdout; reproduces both primaries). | Housekeeping. |
| F8 | `e8c8517`, `9eb5efd` | Holdout plan and holdout result carry the same minute: the order is auditable, the interval is not. The deciding rule was fixed 91 minutes earlier in `cfd2dbf`, and the holdout scores exactly that rule. | None. |
| F9 | `website/signals/fomc-1.md:130` | The worked example prints two raw contract prices (`PROCESS.md` section 8 keeps raw vendor prices private). | Publication rule only. |

H2: the re-run is identical; validation gross is -1.00 pbps, so kill criterion 2 fires at any cost,
including zero.

## 3. Was the idea tested in its best form? (mechanism, literature, missed versions)

**H1 was tested in the form the literature supports, and nothing about cost, clock or instrument
killed or flattered it.** The window is the published one; the cost is under 15% of the gross edge
at `tick-v1` and under 3% in the desk view; per unit of DV01 the result is the same from ZF to UB
(+1.1 to +1.8 bp of yield in development) and absent only in ZT.

Literature I checked myself:

- Hillenbrand, "The Fed and the Secular Decline in Interest Rates", RFS 38(4), 2025, 981-1013
  (abstract read): a narrow window around Fed meetings captures the entire secular decline in
  Treasury yields; the author reads it as guidance about the long-run path of rates.
- Pan and Peng, "The Pre-FOMC Drift in Long-Term Treasury Bonds", draft of 2 June 2026 (text read):
  250 scheduled meetings, September 1994 to December 2025. The 10-year zero yield falls 0.79 bp on
  day -1 (t -2.39), 0.78 on day 0 (t -1.83) and 0.53 on day +1 (t -1.12); in 10-year futures
  the rise runs from 19:00 on day -2 to 12:00 on day -1 (+7.26 price bps, t 2.82) with a give-back
  to 17:00 (-2.05, t -1.76). They attribute it to a risk premium for policy uncertainty that is
  resolved before the announcement (the move is in the term premium, not in expected short rates).
  After March 2022 the decline moved to day 0 and the press conference.
- Not verified by me and not relied on: the numbers of BIS WP 1252 and of FRBSF WP 2025-30 Table 1
  (both papers exist), and the Gemini notes' Christensen-Rudebusch, Narain-Sangani and IMF items.

What this says about the test:

1. **Size.** The literature's three-day total is about -2.1 bp of 10-year yield a meeting; our pooled
   futures figure is +2.3 bp gross, +2.0 net. The futures result is the published effect, at the
   published size, on a sample (2010-2026) that mostly overlaps the newest papers. The independent
   part of the literature is 1994-2010.
2. **Entry.** The 15:00 entry on T-2 already holds through the overnight drift Pan and Peng find.
   Nothing was missed there (the extract covers 11:00-17:00, enough for this rule).
3. **Exit.** T+1 is the weakest leg in the literature and in our data (+0.9 and +0.5 pbps against a
   daily SD of 36-48). Exiting at 15:00 on T had t 1.38 and 1.37 against 1.03 and 1.00. But it is a
   registered secondary cell already seen on development and validation, its holdout marks lie inside
   the spent holdout, and the gain is at most Sharpe 0.5 to 0.6. It cannot be tested again and would
   change no decision.
4. **Conditioning.** The merged refinement (trade only when the 2-year rallied over the last 20
   days) earns +25.4 a meeting against +2.3 over all three windows (58 and 66 meetings, Welch t
   1.84), but that includes development, where it was chosen. Outside development it is +26.8 (23)
   against +11.6 (36), t 0.81. Not established. Pan and Peng's own conditioner (a newspaper
   attention index for unemployment) is author-shared data, not available in real time.
5. **Mechanism.** If Hillenbrand's reading is the whole story, a long-only position has no expected
   return: it just holds the direction of long-run-rate news, which was down for forty years. If
   Pan and Peng are right (and Savor and Wilson's announcement premium, the lineage of ANN-1), the
   premium should persist. Our data lean to the premium: yields rose strongly over 2021-2026, yet
   FOMC windows earned +9.4 a meeting (47 meetings), while other three-day windows lost about 3 pbps
   in both the 2019-2022 and the 2023-2026 samples. The
   sibling ANN-1 (payroll, CPI and PPI days) shows the same sign at a quarter of the size. The data
   cannot separate the two readings.
6. **Regime risk (checked on the web).** A new Chair took office in May 2026, removed forward
   guidance from the statement and shortened the press conference to about 30 minutes; the Fed's 2027
   calendar (revised 2026-11-12) has seven policy decisions, and six are expected in 2028 (the Chair's
   statement, not yet a published calendar). Guidance about the future path is the channel
   Hillenbrand names. The four holdout meetings under the new format earned -5.9, -3.1, +1.2 and
   +5.7 pbps: very small moves in both directions.

**H2 was tested in a weak form, but no stronger form is testable.** The trailing 8-meeting
correlation cannot follow a regime that changes with the Chair (it kept following through 2022).
The literature's effect is a reversal of roughly 2-6 price bps a press conference; the 60-minute SD
is 25-28, so 31 events detect about 10 pbps at t = 2. The unspent H2 window (2023-01..2026-10) holds
at most 31 events, 27 of them under the previous Chair, whose press-conference pattern is the thing
being measured; the window P to P+60 no longer matches a 30-minute press conference. Simply holding
ZN long through the press conference earned +1.9 (t 0.38) and +4.0 (t 0.81): nothing there either.

## 4. Recommendation in detail (KEEP next step; PASS for H2)

**H1: KEEP, as a small premium sleeve. No new historical study.**

1. **Windows are spent.** Read for this family: development 2010-06..2018-12, validation
   2019-01..2022-12, holdout 2023-01..2026-10 (ZN 15:00 marks on T-2 and T+1, ZT 15:00 marks before
   entry, quotes at 15:00 for the eight meetings from December 2025). Day -1 only, exit on T, the
   trend filter and other contracts are aliases of the same family and footprint (`PROCESS.md`
   section 4): they can only be followed forward. Do not open a study for any of them.
2. **Keep it in COMBO-1 exactly as frozen** (`COMBO-1/FORWARD.md`); changing the sleeve restarts the
   window. What the plan must not do is read 2027 as a test of FOMC-1: seven meetings give a standard
   error of 26.5 pbps against an expected +12.9, so a positive year has probability 69% if the effect
   is real and 50% if it is not. About 120 meetings are needed for t = 2 at the pooled mean, which is
   seventeen years at seven a year. The status should move neither up nor down on the 2027 result.
3. **Use the pooled estimate in planning** (finding F4): +12.9 pbps net a meeting, about USD 6,100 a
   meeting at USD 3k DV01, USD 170-195 a day, Sharpe 0.4-0.5. Correct `CONCLUSIONS.md:53-54`, the
   COMBO-1 expectation for this sleeve, and the wording in findings F5 and F7.
4. **Size by risk, not by the cost table.** Book B holds this sleeve at ZN 20.5k DV01, the
   "P&L-maximising" size. For a rule whose cost is negligible that criterion always returns the
   largest fitted size; it says nothing about the evidence. At 20.5k the per-meeting SD is about USD
   228k and the worst meeting in the sample (-173 pbps) would have cost about USD 560k, for an
   expected USD 290k a year at seven meetings. The Sharpe does not change with size. The sleeve's
   weight in any book should reflect Sharpe 0.4-0.5 and its +0.34 correlation with EOM-1 on shared
   sessions; the size is the owner's risk decision.
5. **Declare three shadow lines before the December 2026 meeting**, reported beside the primary and
   never deciding: exit at 15:00 on T; the merged ZT-trend refinement; and a separate line for
   meetings under the new format (from June 2026). If a stop is wanted, fix it now on those forward
   meetings (for example: drop the sleeve if the mean over the first 24 forward meetings is ≤ 0; this
   drops a real effect of the pooled size 18% of the time and a zero effect 50% of the time). No
   affordable forward rule does much better, so carrying this sleeve is an allocation to a published
   premium, decided on today's evidence.
6. **Optional, cheap, spends nothing (L0):** replicate the three-day window on public daily yields
   for the scheduled meetings of 1994-2010 (about 130 meetings outside every window this project has
   read), by day and by whether the 2-year yield fell over the previous 20 days. Expected -2 bp a
   meeting, standard error about 0.9. It tests whether the drift exists outside easing cycles and
   whether the trend filter has any history. The calendar files start in 2010, so the earlier dates
   must be added first.
7. **Label.** `validated` keeps its frozen meaning (the gate was passed). The use field should read
   combination candidate at small weight, forward watch.

**H2: PASS.** Closed for good. The registered rule failed before costs; the effect the literature
implies is a third to a half of what the remaining events can detect; the regime it tried to learn
ended with the change of Chair; and the press conference it timed no longer has the same length. No
version is worth a study.

## 5. Confidence and what would change my mind

- **That the numbers are right:** high. Byte-identical re-run, an independent re-implementation of
  the primary and of the placebo, and the holdout arithmetic all agree.
- **That H1's true mean is positive:** moderate, roughly three chances in four in my judgement, with
  a likely Sharpe of 0.3-0.5. For it: three samples with the same sign and the published size, a
  pooled FOMC-minus-control t of about 2, negligible cost, and a 30-year literature. Against it:
  the result needs 2010-2011, each gate was passed by a hair, the profit comes in easing turns, and
  the Fed changed how it communicates in 2026.
- **Towards PASS:** the 1994-2010 replication showing no drift outside easing cycles; a mean ≤ 0
  over 24 or more meetings under the new format; or a combined-book replay in which the sleeve adds
  nothing once EOM-1 is held.
- **Towards more weight:** the 1994-2010 replication confirming an unconditional drift of the
  published size, together with a positive forward record. Neither can raise the Sharpe above about
  0.5; this sleeve will never be more than a small part of the target.
- **H2:** high confidence in PASS.
