# ZQ-1 · Final aggregation (Claude, 2026-12-01)

**Decision: H1 `rejected`, H2 `rejected`; the holdout (contract months 2023-01..2026-10) was not
run and stays clean.** Buying the 30-day Fed funds future six months ahead at each month end and
holding it to settlement earned nothing in 2010-2018 (−0.50 bp of rate per trade, t −0.25) and lost
in 2016-2018 (−7.1 bp, t −1.9); the real-time Piazzesi-Swanson forecast earned +1.8 bp in
development and lost 15.3 bp in validation. Codex, Grok and Claude agree to the last digit on H1
(Grok's primary H2 used the literal reading of the training rule; both readings reject).

## How we got here

1. Evidence: Piazzesi and Swanson (JME 2008): 1988-2005 excess returns of +2.9 to +30.7 bp per
   trade for horizons 1-6 months (t 2.7-3.7), countercyclical, predicted by payroll growth and the
   futures rate; Diercks and Carl (FEDS Notes 2019): premium about −1 bp a month since 2000; Cieslak
   (RFS 2018): forecast errors largest in easings.
2. Pre-registration (`README.md`, c9a2802) before any excess return was computed; windows by
   contract month; the realized rate (calendar-day EFFR average) checked against the 68 exchange
   final settlements in the data (largest difference 0.05 bp).
3. Round 1: Codex (`max`), Grok (`xhigh`, second launch after a 300-second step timeout), Claude;
   Antigravity (Gemini) filed its study on 2026-12-02 (`gemini/REPORT.md`) and reproduces H1.
4. No round 2: all three studies fail the pre-holdout gates identically, and no refinement could be
   confirmed without spending the clean holdout.

## Results (bp of rate per trade, ZQ six months ahead, held to settlement)

| | trades | gross | net (t) | median | hit |
|---|---|---|---|---|---|
| H1 development (contract months 2010-12..2018-12) | 97 | −0.19 | **−0.50 (−0.25)** | +1.36 | 60% |
| H1 validation (2019..2022) | 48 | +1.85 | +1.54 (0.09) | −0.57 | 44% |
| H2 development | 55 | +2.10 | +1.79 (0.57) | +1.87 | 65% |
| H2 validation | 48 | −14.98 | **−15.29 (−1.11)** | −4.43 | 27% |

- By regime: entered at the zero lower bound (66 development trades) +3.25 bp (t 3.06); otherwise
  (31) −8.49 (t −2.23); in validation the split reversed (−17.75 versus +20.82). (Corrected
  2026-12-02 after peer review: the earlier "61 trades, +3.4, t 2.9" was the 2010-2015 calendar
  slice.) By contract year: 2011-2016 small gains, 2017 −13.8 and 2018 −12.3 (hikes priced
  late), 2019 +14.7 and 2020 +57.1 (cuts), 2022 −64.7 (hikes).
- Horizons 1-12 months: every development t between −0.9 and +0.2. SR3 (3-month SOFR) in
  validation: +2 to +5 bp per trade, t at most 0.5.
- H2 went short all twelve 2019 contracts (the long rule earned +14.7) and long all twelve 2022
  contracts (the long rule lost 64.7): the fitted slope on the futures rate turned negative at the
  zero lower bound.

## What we learned

In 2010-2022 Fed funds futures were close to unbiased forecasts: the steady premium of 1988-2005
(a period of falling rates) did not exist; what remained were the policy surprises themselves,
large and one-sided by cycle. The only steady pattern, small gains at the zero lower bound while
markets priced the first hike too early, is a liftoff-timing bet in a regime that may not recur.
The ZQ futures data are now loaded and checked. The 2023-2026 ZQ prices were never read, but the
window is unread, not blind: the policy path of those years is public knowledge, so for any rule
conditioned on the policy cycle only months after the rule is frozen count as evidence (reworded
2026-12-06 after the Fable review).

## Researchers

- **Codex**: label-availability timing for H2 (the forecast may use only settled contracts),
  intervals, coefficient snapshots; identical numbers.
- **Grok**: SR3 settlement identity checked to 0.005 bp, concentration lines; identical numbers.
- **Claude**: pre-registration, extract, EFFR settlement check, study.
- **Gemini (Antigravity)**: filed 2026-12-02; reproduces H1 and found the half-tick cost (below).

Correction 2026-12-05 (results audit, finding M8): the commit hashes above were replaced with
the matching commits (same message and time) in the current history, after the 2026-12 history
rewrite: 8949d25 → c9a2802.

## Corrections after the Fable review (2026-12-06)

The Fable 5.2 review (`research/audit/fable_review_2026-12-05/ZQ-1.md`, PASS) reproduced H1 three
ways and confirms the rejection. It found:

1. **Cost was under-charged by 0.25 bp a trade.** The README defines the cost as one tick of the
   contract on the entry date (0.0025 or 0.005). The extract's `tick` column is the contract's
   lifetime minimum increment (0.0025 on every row), but CME gives the quarter-bp tick only to the
   nearest expiring month; the six-month contract trades in half ticks, **0.005 = 0.5 bp**, and every
   settlement two to twelve months ahead lies on that grid (`gemini/REPORT.md`, data note 2). The
   right cost is 0.5 + 0.06 = **0.56 bp**, not 0.31. Corrected (`gemini/REPORT.md`, cost stress):
   H1 development **−0.75 (t −0.37)**, validation **+1.29 (t 0.07)**; 2016-2018 −7.39; H2 +1.54 and
   −15.54 (Fable review). Every number in the tables above is 0.25 bp too high; the verdict is
   unchanged (worse). The SR3 secondary has the same issue for deferred contracts. Any later STIR
   study (EQS-1, STIR-1) must take the tick from CME's maturity schedule, not the extract's column.
2. **No ZQ-1 holdout was ever run.** Five documents said one was; they are corrected (2026-12-06):
   `configs/holdouts.toml` ([stir1] comment), `research/signals/STIR-1/README.md`,
   `research/signals/PFD-1/README.md`, `research/lit/gemini_app/stir_2026-12-02.md` (Claude's note)
   and `research/peer_review/PLAN.md`. There is no HOLDOUT.md, script, commit or run log, and the
   extract stops on 2022-12-30.
3. **Standard errors outside the headline are optimistic.** Six-month returns overlap
   (autocorrelation 0.82 at lag 1, 0.2-0.3 at lags 9-12); the headline t moves from −0.25 to −0.19 at
   lag 17. The regime slices (zero lower bound +3.25, t 3.06; 2016-2018 −7.14, t −1.90) are each one
   policy episode, not evidence of a repeatable effect. Kill 3 is a sign test and is unaffected.
4. The literature the study missed (Schmeling, Schrimpf and Steffensen, JFE 2022) decomposes these
   returns into forecast errors and a small term premium: no steady premium to harvest. The
   policy-direction variant (H-Z4) rests on five episodes and shares TSM-1's mechanism; it is not
   worth a study, and the holdout should not be spent on it.
