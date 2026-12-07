# FOMC-1 · Final aggregation (Claude, 2026-11-30)

**Decision: H1 `validated`; H2 `rejected`.** Owning the 10-year Treasury future from 15:00 two
trading days before each scheduled FOMC statement to 15:00 the day after earned about +10 price bps
a meeting after costs in 2010-2018 (t 1.03) and 2019-2022 (+11.1, t 1.00), the size of the drift
Hillenbrand (2025) found in cash yields. On the one-time holdout (31 meetings, 2023-01 to 2026-10)
it earned +21.2 price bps a meeting (+3.4 bp of yield), NW t 1.22, above the pre-registered bar of
1.0. The evidence is thin and concentrated: one meeting (2023-12-13, the Fed's turn towards cuts)
is worth +197 bps; without it the holdout mean is +15.3 (t 0.98); 2025 was flat and 2026 negative.

Note 2026-12-05 (results audit, finding m13): `validated` here is the pre-registered gate t ≥ 1.0,
which the power note set low because the effect is small. It is one of six holdout runs made in
this project so far (AUC-1b, EOM-1, FOMC-1, SEAS-1b, OFI-1b, SEAS-2c), and with that many one-time
tests a t of 1.22 is the kind of result one of them could reach by chance; read it as thin evidence
for a drift, not as a tested trading edge.

## How we got here

1. Evidence: Hillenbrand, "The Fed and the Secular Decline in Interest Rates", RFS 2025 (almost
   all of the post-1989 decline in long yields sits in the three days around FOMC announcements);
   Hofmann, Li and Wu, BIS WP 1252 (about 97% of the US 10-year decline, 1989-2023); FRBSF WP
   2025-30 (statement and press-conference surprises; their correlation turned negative after the
   2022 liftoff). Event times from the San Francisco Fed's USMPD (times only).
2. Pre-registration (`README.md`, cfd2dbf) before any FOMC-day return was computed; holdout
   2023-01..2026-10 removed from the extract; power written down (the published effect gives t
   about 1.3 on 69 meetings, so the development bar was t ≥ 1.0).
3. Round 1: Codex (`max`), Grok (`xhigh`) and Claude; Gemini's quota was exhausted (on the owner's
   instruction it will run and check the study later). All three agree to the last digit.
4. Review (`review_r1.md`): conventions C1-C6 (placebo anchor, trend definition, H2 reporting,
   one-sided Holm, concentration lines, month-end overlap on earned days); amendments 1-4.
5. Round 2: Codex, Grok and Claude; refinements proposed; merged refinement fixed in `HOLDOUT.md`.
6. Holdout plan and script committed (e8c8517) before the run; the script first reproduced the
   development numbers from the main data store; result committed as produced (9eb5efd).

## H1 results (ZN, long 15:00 T-2 to 15:00 T+1)

| window | meetings | gross pbps (t) | cost | net pbps (t) | net yield bp | median | hit |
|---|---|---|---|---|---|---|---|
| development 2010-06..2018-12 | 69 | +11.33 (1.18) | 1.44 | **+9.89 (1.03)** | +1.57 | +10.18 | 61% |
| validation 2019..2022 | 31 | +12.54 (1.13) | 1.42 | +11.12 (1.00) | +1.77 | +16.53 | 52% |
| **holdout 2023-01..2026-10** | 31 | +22.83 (1.31) | 1.64 | **+21.20 (1.22)** | +3.36 | +5.50 | 58% |

- Concentration: development without 2011-08-09 (entered hours before the S&P downgrade, +237)
  +6.55 (t 0.80); holdout without 2023-12-13 (+197) +15.35 (t 0.98); leave-one-out t 0.80-1.37
  (development) and 0.95-1.53 (holdout). The 5% winsorised means (+10.2, +12.6, +20.3) say the
  typical meeting earns the drift; the t says one meeting can still decide the label.
- By year (holdout): 2023 +60.8 (8 meetings), 2024 +34.5 (8), 2025 +0.1 (8), 2026 -15.2 (7).
  The drift paid when the Fed turned and cut (late 2023, 2024) and not after.
- Placebo (same 3-day hold away from any FOMC statement, gross): development +1.7 (t 0.9),
  validation -3.5, holdout -2.9 (t -0.8). It is not the term premium.
- Month end (EOM-1 overlap): development non-overlapping +17.1 vs overlapping -2.8; validation
  +0.5 vs +28.0; holdout +17.7 (t 0.89, 18) vs +26.0 (13). Neither side explains it.
- Where the drift sits (development): the day before the meeting (+6.8, t 1.7) and the hours after
  the statement (+5.4); the day after adds little.
- Costs: 1.5 ticks +20.5 (t 1.18) on the holdout; a replay of the 8 meetings since December 2025
  against the displayed bid and offer at 15:00 gives the same P&L as the trade prices (-11.4 a
  meeting) with a 1.0-tick spread: the cost model is accurate.
- Multiple testing: 39 tests in the H1 family, none passes Holm (best TN T..T+1, Holm p 0.46,
  deflated Sharpe 0.77).

## Merged refinement (reported, never deciding)

Claude proposed the equal-DV01 basket when the 2-year rallied into the meeting, Codex ZN with the
same filter, Grok ZN skipping meetings with payrolls or CPI in the hold. Merged: **ZN, same window,
only when the sum of the 20 one-day ZT returns ending at entry is positive.** Development +24.4
pbps per trade (t 1.37, 35 of 69 meetings), validation +16.9 (t 1.20, 10); holdout +34.4 per trade
(t 1.13, 13 of 31; per scheduled meeting +14.4, t 1.29); meetings without the filter +11.6. It
improves the mean per trade, not the confidence.

## H2 (rejected)

Following or fading the statement move at the press conference by the sign of the trailing
8-meeting correlation earned +4.43 per trade in development (t 1.16, 26 trades) and lost 2.42 in
validation: the rule kept following into the 2022 regime in which press conferences reversed
statements (ZN correlation +0.49 in development, -0.62 after the March 2022 liftoff, as FRBSF
WP 2025-30 found for policy surprises).

## Desk view (PROCESS.md step 6)

Re-priced at the desk's realized execution cost (parameters private). Results by order size and the P&L-maximising size were kept private until 2026-12-03, when the owner allowed them in public files; they are in `desk_view_fomc1.json` and in Table 2b of the web page. Eight meetings a year make cost a small share of the edge: the primary rule's development Sharpe is 0.46 at USD 1k and 0.44 at 20.5k DV01 per order. The P&L-maximising size is again the largest fitted size (ZN 20.5k), worth about USD 276k a year on development and USD 575k on the holdout, with a standard deviation of roughly USD 220-270k per meeting: the edge is real money per trade but one bad meeting can erase a year.

## What we learned

- The FOMC-window drift exists in futures, after costs, largely after the papers' samples (BIS WP 1252
  runs to August 2023 and the 2026 Pan-Peng draft to December 2025; reworded 2026-12-06), and not on
  other days; it is the Fed's easing turns that pay, which a long-only rule cannot know in advance.
- `validated` here means: it passed the pre-registered bar on data nobody had seen, by a small
  margin. It is a candidate for a small paper-trading position and a natural conditioner (be long
  duration into scheduled meetings when the front end is already rallying), not a stand-alone book.

## Researchers

- **Codex**: HAC intervals, synthetic boundary tests and 4.5 million bar perturbations; the
  liftoff split for H2; found the wrong counts in `holdouts.toml`; the merged refinement.
- **Grok**: the concentration finding (2011-08-09 decides the development t), the validation
  month-end split, the MDP2 split, the payroll/CPI filter.
- **Claude**: pre-registration, extract, event-time calendar, the H-F3 momentum placebo, review,
  holdout.
- **Gemini (Antigravity)**: ran after the holdout (`gemini/`); reproduces both primaries.

Correction 2026-12-05 (results audit, finding M8): the commit hashes above were replaced with
the matching commits (same message and time) in the current history, after the 2026-12 history
rewrite: a9bc22d → cfd2dbf, 89eade9 → e8c8517, c8f6143 → 9eb5efd.

## Fable review (2026-12-05): KEEP H1 as a small premium sleeve; PASS on H2

`research/audit/fable_review_2026-12-05/FOMC-1.md` reproduced H1 three ways (byte-identical re-run,
an independent re-computation, the holdout arithmetic) and confirms both verdicts. What it changes
(applied 2026-12-06):

- **Planning numbers use the pooled estimate, not the holdout.** Over all 131 meetings 2010-06..2026-10
  H1 earned +12.86 price bps a meeting after costs (plain t 2.10, Newey-West t 1.75): about USD 170-195
  a day at seven or eight meetings a year on USD 3k DV01 and an annual Sharpe of 0.4-0.5, not the
  holdout's USD 320 and 0.73. From 2012 on the mean is +5.74 (t 0.95): the evidence is thinner than
  `validated` reads. `validated` keeps its frozen meaning (the gate was passed).
- **Forward data cannot decide it**: seven meetings a year give a standard error of about 26.5 price
  bps against an expected +12.9; about 120 meetings are needed for t = 2. The 2027 result should move
  the status neither up nor down. Keep the sleeve exactly as frozen in COMBO-1, at a small risk weight.
- **Shadow lines** (reported, never deciding), to be declared before the December 2026 meeting: exit
  at 15:00 on T; the merged ZT-trend refinement; meetings under the new communication format (from
  June 2026).
- H2 is closed for good.

## Calendar correction (2026-12-06)

Two rows of the public FOMC calendars were wrong against the Federal Reserve's own pages and press
releases, and are corrected: `configs/calendars/fomc_dates.csv` dated the statement of the
2020-03-15 (Sunday) emergency meeting 2020-03-23 (the date of the separate 2020-03-23 notation-vote
statement; the parser read the next block's release date), and now carries both 2020-03-15 and
2020-03-23; `configs/calendars/fomc_events.csv` dated the statement of the October 2019 unscheduled
action (conference call of 2019-10-04, statement released 2019-10-11 at 11:00) on 2019-10-04, now
2019-10-11. Both are unscheduled statements, so no H1, H2, holdout or desk-view number changes
(H1 trades scheduled meetings only). The one figure that can move is the validation placebo
(other-days three-day holds, 711 windows, −3.46 gross), whose blackout uses every statement in
`fomc_events.csv`; it decides nothing (kill 3 is judged on development). Not recomputed.
