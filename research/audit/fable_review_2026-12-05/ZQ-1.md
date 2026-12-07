# ZQ-1: Fable review (2026-12-05)

RECOMMENDATION: PASS

The rejection is correct and nothing I found changes it. Buying the Fed funds future six months
ahead and holding it to settlement earned nothing before costs in 2010-2018 (gross −0.19 bp of rate
a trade) and the published forecast rule lost in validation; four implementations and my own
recomputation agree. The one error that touches the numbers (the cost was charged at a quarter
tick where the contract trades in half ticks) makes every result 0.25 bp worse. The idea was tested
in the form the paper states, on the right instrument, and the later literature explains the
result: these "excess returns" are forecast errors about Fed easing, not a premium, and since 2000
the premium itself is about one basis point a month with an uncertain sign. A premium that small
cannot be detected or harvested. The only pattern with any support in our data, signing the trade
by the direction of policy, rests on five policy episodes, belongs to the front-end trend family
already rejected in TSM-1, and cannot be tested blind on 2023-2026 because everyone knows how
those years went. No study on data we hold would change what the desk does. Close ZQ-1.

## 1. What was tested and the result (short)

- **H1 (decides).** At each month end buy the ZQ contract six months ahead; hold to final
  settlement. P&L = futures rate at entry minus the realized monthly average EFFR, in bp of rate;
  cost one tick plus USD 2.50, once. Kill rules: development mean ≤ 0 or t < 1; validation mean ≤ 0;
  2016-2018 mean ≤ 0.
- **H2.** Same contract, long or short by the sign of an expanding regression on the futures rate
  and payroll growth (Piazzesi and Swanson's predictor).
- **Result** (as published, cost 0.31 bp): H1 development −0.50 (t −0.25, 97 trades), validation
  +1.54 (t 0.09, 48 trades; negative without June 2020), 2016-2018 −7.14 (t −1.90). Kills 1 and 3
  fire. H2 development +1.79 (t 0.57), validation −15.29 (t −1.11). Kill 2 fires. Horizons 1-12
  months: every development t between −0.9 and +0.2. The holdout (contract months
  2023-01..2026-10) was not run.

## 2. Verification (errors found, with file:line; effect on verdict)

What I checked:

- Re-ran `research/signals/ZQ-1/claude/study.py` against the extract from a scratch copy:
  `results.json` and `trades_h1.csv` reproduce with zero differences.
- Recomputed H1 with my own code (`ZQ-1_work/check1.py`): development gross −0.1895, net −0.4995;
  validation net +1.5351; 2016-2018 −7.1438. Identical.
- The four studies' result files carry the same H1 values; both readings of H2 (training on months
  strictly before t, or up to t) are each reproduced by two studies and both reject.
- Causality. H1 has no fitted parameter and enters at a settlement known on the entry day; the
  label is the later EFFR average. H2 trains only on contracts already settled
  (`claude/study.py:228`). I found no look-ahead other than the payroll vintage, which the README
  amendment already states.
- The verdict follows the registered kill rules.

Errors, in order of weight:

1. **Cost under-charged by 0.25 bp a trade.** The README defines the cost as "one tick of that
   contract on the entry date (0.0025 or 0.005)" (`research/signals/ZQ-1/README.md:52`). The
   extract's `tick` column is the contract's lifetime minimum increment
   (`scripts/study_extract_zq1.py:74`), which is 0.0025 on every row, and all four studies charge
   it (`claude/study.py:142`; `codex/study.py:411,418`; `grok/study.py:202,322`;
   `gemini/study.py:524-529`). CME's contract specification gives a quarter-bp tick only to the
   nearest expiring month and a half-bp tick to every other month, and in the extract every
   settlement of the contracts two to twelve months ahead lies on the half-bp grid
   (`ZQ-1_work/check1.out.txt`). The right cost at entry is 0.56 bp, not 0.31. Antigravity's study
   found this and reported it as a robustness line; FINAL, the page and `trials.csv` still show
   0.31. Corrected: H1 development −0.75, validation +1.29, 2016-2018 −7.39; H2 +1.54 / −15.54.
   **Verdict unchanged (worse).** The SR3 secondary has the same issue for deferred contracts.
2. **Five documents say a ZQ-1 holdout was run. It was not.** `configs/holdouts.toml:107` ("The
   ZQ-1 holdout read outright ZQ settlements of 2023-2026"), `research/signals/STIR-1/README.md:101`,
   `research/signals/PFD-1/README.md:209` ("ZQ-1 (holdout run)"),
   `research/lit/gemini_app/stir_2026-12-02.md:98` ("rejected on its holdout") and
   `research/peer_review/PLAN.md:14`. FINAL, the registry, QUEUE and the page say it was never run;
   there is no HOLDOUT.md, no holdout script, no commit and no run log for one, and the extract
   stops on 2022-12-30. The five statements are wrong and overstate the prior exposure of the
   STIR-1 and PFD-1 holdouts. No effect on the ZQ-1 verdict; the holdout records need correcting
   (`PROCESS.md` section 4), and the orchestrator should confirm that no unrecorded run exists.
3. **Standard errors are optimistic outside the headline.** Monthly six-month returns have
   autocorrelation 0.82 at lag 1 and still 0.2-0.3 at lags 9-12, so the registered lag of 5
   understates the variance. The headline t moves from −0.25 to −0.19 at lag 17 (no effect). The
   slices quoted as findings ("zero lower bound +3.25, t 3.06", "2016-2018 −7.14, t −1.90", the
   by-year t-values on 12 overlapping trades) are each one policy episode; their t-values should
   not be read as evidence of a repeatable effect. Kill 3 is a sign test, so it is not affected.
4. **Stale or inconsistent statements** (no effect on the verdict):
   - `research/signals/ZQ-1/FINAL.md:7` "agree to the last digit" holds for H1 only (Grok's primary
     H2 used the literal reading); `FINAL.md:19,58` still say Gemini is pending, while
     `gemini/REPORT.md` was filed on 2026-12-02.
   - `website/signals/zq-1.md:70,220` say Antigravity did not take part; `:152` says its fourth
     study reproduces H1.
   - `research/trials.csv:40` keeps "ZLB entries +3.4 (t 2.9)", the 2010-2015 calendar slice
     corrected elsewhere to 66 trades, +3.25, t 3.06; `claude/REPORT.md:50-51,80` keep it too.
   - `research/trials.csv:42` says "no cell passes Holm"; two conditioner contrasts do (payroll
     weakness with the wrong sign, and the zero-lower-bound split, Holm p 0.046).
   - `claude/study.py:36` starts development at 2010-06 for horizons 1-5 (README: 2010-12);
     `claude/study.py:473` counts 22 variants and omits the robustness cells.
   - There is no `review_r1.md` (`PROCESS.md` step 5); FINAL carries a short researcher note
     instead.
   - Data: the extract has no ZQ settlement rows on 2020-02-27 and 2020-06-30, both normal trading
     days, so the June 2020 entry was made on 06-29 (one trade, −5.5 bp; immaterial).
5. **`FINAL.md:49` overstates what the unread holdout is worth.** The 2023-2026 prices were never
   read, but the window is not blind for any rule that conditions on the policy cycle (section 4).

## 3. Was the idea tested in its best form? (mechanism, literature, missed versions)

**The test was faithful and fair.** I read Piazzesi and Swanson (JME 2008) in the published text:
Table 1 gives 2.9 to 30.7 bp unannualized for horizons 1-6 (35.0-61.4 a year, t 3.7-2.7,
1988:10-2005:12) and 24.9-42.9 bp a year after 1994. The pre-registration quotes them correctly.
ZQ held to settlement is the paper's own trade; the horizon family covered 1-12 months; the
predictor was given its best chance (latest-vintage payrolls) and still failed. The result is not
a cost result (gross is zero), not a timing result (mid-month entry gives the same), and not an
instrument result (SR3 in validation agrees).

**Power.** In development the test could see anything that matters: the one-sided 95% upper bound
of the mean is about +3.9 bp a trade even with a long lag, which is under 8 bp a year, about USD 90
a day on USD 3k DV01. But two thirds of development sat at the zero lower bound. Outside it the
sample is 31 development and 24 validation trades in three episodes, and cannot exclude a premium
of 20 bp a trade. What closes that gap is the literature, not our sample.

**What the literature says, and what the study missed.**

- Diercks and Carl (FEDS Notes, 2019-01-08; read): the average premium turned to about minus one
  basis point a month from 2000, and Piazzesi-Swanson adjusted forecasts have a larger
  out-of-sample error than raw futures at 3, 6 and 9 months. Cited by the pre-registration.
- Cieslak (RFS 31(9), 2018; abstract checked): the errors are largest in downturns and Fed easings.
  Cited.
- **Not cited: Schmeling, Schrimpf and Steffensen, "Monetary policy expectation errors", JFE
  146(3), 2022, 841-858 (abstract checked).** It splits exactly these Fed funds futures and OIS
  excess returns into forecast errors and term premia over 1990-2021: forecast errors drive most
  of the returns, term premia are small, and the errors come from under-estimating how far the Fed
  eases after large negative shocks. This is the paper that would have predicted ZQ-1's result:
  no steady premium, gains only where an easing surprises (2019-2020), losses where hikes do.
- Piazzesi and Swanson themselves say unadjusted futures "adapt too slowly to changes in the
  direction of monetary policy" and note only about 34 independent six-month windows in 17 years.
  Their largest returns sit in four periods when the Fed was cutting (1991-92, early 1995, autumn
  1998, 2001-02).
- Bauer, Pflueger and Sunderam (QJE 139(4), 2024; abstract checked): easings are perceived as fast
  and surprising, tightenings as gradual; the perceived rule helps explain funds-rate forecast
  errors. Consistent with the above.

So the economic object is a forecast error whose sign depends on the cycle, not a risk premium. In
theory a long position that pays in crises should carry a small or negative premium, which is what
Diercks and Carl measure. At about 12 bp a year against a yearly standard deviation of 20-85 bp
outside the zero lower bound, the Sharpe ratio is 0.15-0.6 and a test would need a decade at best,
several decades more likely.

Sources checked on 2026-12-05: Piazzesi and Swanson, published text
(https://web.stanford.edu/~piazzesi/fff.pdf); Diercks and Carl
(https://www.federalreserve.gov/econres/notes/feds-notes/simple-macro-finance-measure-of-risk-premia-in-fed-funds-futures-20190108.htm);
Schmeling, Schrimpf and Steffensen (https://econpapers.repec.org/RePEc:eee:jfinec:v:146:y:2022:i:3:p:841-858);
Cieslak (https://ideas.repec.org/a/oup/rfinst/v31y2018i9p3265-3306..html); Bauer, Pflueger and
Sunderam (https://www.nber.org/papers/w30480); Bauer and Swanson (https://www.nber.org/papers/w29939);
CME 30-day Fed funds contract specification and tick notice
(https://www.cmegroup.com/markets/interest-rates/stirs/30-day-federal-fund.contractSpecs.html,
https://www.cmegroup.com/tools-information/lookups/advisories/ser/SER-7594.html). Piazzesi and
Swanson's sections 1-3 and Table 1 were read in the published text and the Diercks and Carl note
through a page fetch; the others at the level of abstract, listing and search summary.

**Versions not tested, and why none earns a study under this ID.**

1. *Signed by the direction of policy* (the pre-registered contrast H-Z4, "easing: the front rate
   is below its level six month-ends earlier"; Antigravity's exploratory E1 is its long/short
   form). It is the only conditioner whose sign held in both windows (contrast t 1.91 in
   development, Holm p 0.85; t 1.92 in validation). I looked at it once more, as a diagnostic and
   not as a candidate (`ZQ-1_work/check2.py`, `check4.py`; cost 0.56): development +2.42 bp a
   trade (t 1.24; 1.06 at lag 11), validation +19.46 (t 1.47). What is inside:
   - at the zero lower bound it earns nothing (−0.27 and +0.41); 27 of 91 development entries have
     a signal smaller than 2 bp, so the sign there is noise;
   - all development profit is the 2017-2018 contracts (+293 of +220 in total; the rest averages
     −1.09); it lost in 2015 and 2016 (false starts, −7.0 and −5.6);
   - validation is three things: a loss at the 2019 turn (−13.0), the March 2020 shock arriving
     while the rule happened to be long (+56.8; five trades carry 73% of the validation total),
     and the 2022 hikes (+35.4).
   That is five episodes, three won and two lost, one of the wins an exogenous shock. A t of 1.2-1.5
   on overlapping trades overstates this. Its mechanism (the Fed moves gradually and the market
   under-forecasts the cycle) is word for word TSM-1's, which lost before costs in development
   (t −1.6 and −1.3). The published support is for the easing side only (the authors' conference
   slides of the 2022 paper say forecasts are accurate for hikes and biased for cuts; I could not
   read that in the published text), while our gains are mostly on the short side in two hiking
   cycles.
2. *Long after equity drops* (the 2022 paper's own conditioner). Better founded than anything in
   ZQ-1, a different conditioning state, and not motivated by our failed results. It already has a
   card under its own ID and family (EQS-1, card 39 in `QUEUE_proposal_2026-12-05b.md`, L1, with
   the correct half-tick cost). It does not need ZQ-1 reopened.
3. *Survey-gap premium* (futures against the dealer survey's modal path). This sells the tail:
   small steady gains, large losses when the tail arrives. The data are not held in real time
   and Diercks and Carl put the size at about 1 bp a month. Not worth a study.
4. *Meeting-by-meeting surprise prediction* (Bauer and Swanson, NBER Macroeconomics Annual 2022).
   An FOMC-window question with an edge of about 1 bp a meeting against 0.6 bp of cost; it belongs
   to the FOMC family, not here, and I do not recommend it.
5. *Other horizons, SR3, one-month holding periods.* Same episodes, same mean; only the overlap
   changes.

## 4. Recommendation in detail (PASS reason)

1. **The registered claim is dead on our data and in the literature.** Gross return zero, three
   kill rules fired, the corrected cost makes it worse, and the one paper that decomposes these
   returns finds no premium to harvest.
2. **What the sample could not exclude is too small or too slow to matter.** At the zero lower
   bound the bound is under USD 100 a day. Outside it the plausible premium is about 12 bp a year
   with a sign that depends on the regime; it cannot reach t 1.5 in the life of this project.
3. **The holdout cannot help.** H1 and H2 are not eligible (kills fired). For a new conditional
   rule, 46 overlapping trades are about eight independent half-years in three policy phases; I
   would expect a standard error near 10 bp a trade, so the smallest detectable mean at t 1.5 is
   about 15 bp, above the pooled size of the best exploratory variant. More important, the window
   is unread but not blind: whether following the Fed's direction beat the futures strip in
   2023-2025 is public knowledge to every rates trader and to every model that would write the
   rule, and the choices that decide the outcome (what to do when the front rate is flat, the
   lookback, a dead band) cannot be made without that knowledge. STIR-1's pre-registration already
   says this about its own window. I therefore do not recommend spending the ZQ holdout on a
   policy-direction rule, and I do not offer a pre-registration sketch for one.
4. **Even the best case does not fit the target.** Piazzesi and Swanson's full-sample premium is a
   Sharpe of about 0.65 (t 2.7 over 17 years) from one position a month; the exploratory
   policy-direction variant is at most a Sharpe of 0.5-0.75 from five episodes in twelve years,
   with one or two effective bets per cycle. The desk needs many independent small bets; this is
   one slow macro bet correlated with every front-end trend position.

Housekeeping I recommend, none of it a study:

- Correct the cost to 0.56 bp in FINAL, the page, `trials.csv` and the causal map numbers (or add
  a dated note), and fix the extract's `tick` meaning for any later STIR study (EQS-1, STIR-1).
- Correct the five "ZQ-1 holdout was run" statements and the stale lines in section 2.
- Reword `FINAL.md:49`: the 2023-2026 ZQ prices are unread; for rules conditioned on the policy
  cycle only months after the rule is frozen count as evidence.
- If the owner wants the policy-direction idea watched, record it as a forward-only line under a
  new family (not ZQ-1), frozen as H-Z4 was registered, from 2027-01 contract entries, with no
  verdict expected for several years. I do not think it is worth a slot.

## 5. Confidence and what would change my mind

- **That ZQ-1 as registered (H1, H2) is correctly rejected: about 95%.** Reproduced three ways; the
  errors found all leave the verdict where it is or make it worse.
- **That no version under this ID is worth a study on held data: about 80%.** The residual is the
  policy-direction pattern being real. I believe it probably is real in a weak sense (it is how
  trend followers have earned in short rates for decades), but it is small, lumpy, and not
  testable here.

What would change my mind:

- A month-end Fed funds futures history for 1988-2009 added to the data, so that the
  policy-direction rule, frozen exactly as H-Z4 was registered, could be scored on six or seven
  more cycles. If both legs were positive in most cycles and the pooled t above 2.5 with a lag
  covering a full year, a forward sleeve would be worth registering as its own L1.
- Evidence in the published text (not slides) that hikes as well as cuts are under-priced after
  2015, with an out-of-sample test.
- A change in what the desk wants: a slow macro sleeve with a Sharpe of 0.3-0.5 and positive skew
  is a defensible thing to hold, but it is not what the Sharpe 2-3 target asks for.

Work files (derived values only): `ZQ-1_work/check1.py` to `check4.py` with their outputs, and
`ZQ-1_work/claude_rerun/` (the re-run of Claude's study).
