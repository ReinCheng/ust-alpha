# ZQ-1 · Final aggregation (Claude, 2026-12-01)

**Decision: H1 `rejected`, H2 `rejected`; the holdout (contract months 2023-01..2026-10) was not
run and stays clean.** Buying the 30-day Fed funds future six months ahead at each month end and
holding it to settlement earned nothing in 2010-2018 (−0.50 bp of rate per trade, t −0.25) and lost
in 2016-2018 (−7.1 bp, t −1.9); the real-time Piazzesi-Swanson forecast earned +1.8 bp in
development and lost 15.3 bp in validation. Codex, Grok and Claude agree to the last digit.

## How we got here

1. Evidence: Piazzesi and Swanson (JME 2008): 1988-2005 excess returns of +2.9 to +30.7 bp per
   trade for horizons 1-6 months (t 2.7-3.7), countercyclical, predicted by payroll growth and the
   futures rate; Diercks and Carl (FEDS Notes 2019): premium about −1 bp a month since 2000; Cieslak
   (RFS 2018): forecast errors largest in easings.
2. Pre-registration (`README.md`, c9a2802) before any excess return was computed; windows by
   contract month; the realized rate (calendar-day EFFR average) checked against the 68 exchange
   final settlements in the data (largest difference 0.05 bp).
3. Round 1: Codex (`max`), Grok (`xhigh`, second launch after a 300-second step timeout), Claude.
   Gemini's quota was exhausted; it will run its study in its catch-up pass.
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
The ZQ futures data are now loaded and checked; the clean 2023-2026 holdout remains available for a
better-founded STIR design.

## Researchers

- **Codex**: label-availability timing for H2 (the forecast may use only settled contracts),
  intervals, coefficient snapshots; identical numbers.
- **Grok**: SR3 settlement identity checked to 0.005 bp, concentration lines; identical numbers.
- **Claude**: pre-registration, extract, EFFR settlement check, study.
- **Gemini**: pending (quota).

Correction 2026-12-05 (results audit, finding M8): the commit hashes above were replaced with
the matching commits (same message and time) in the current history, after the 2026-12 history
rewrite: 8949d25 → c9a2802.
