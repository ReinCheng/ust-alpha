# L0 batch 17 (2026-12-07): sleeve track, nine more slow ideas on futures data

Written before any return of these cards is computed. Same owner request as batch 16: many
different, weakly correlated sleeves, combined later by the book. Sources: DR#44
(`research/lit/gemini_app/curve_sleeves_2026-12-07.md`, rules 2 and 4 are new to us; rules 1, 3 and
5 are already batch 15-16 cards) and Claude's brainstorm against data we hold. Cash-CUSIP ideas
wait for the owner's daily cash closes (batch 18, with DR#45).

## Rules (fixed now)

All of batch 16's "sleeve track" section applies unchanged: development 2010-06-07..2018-12-31 and
validation 2019-01-01..2022-12-31 both read once per card, nothing from 2023 on; 15:00 New York
marks; execution at the first 15:00 mark strictly after the latest input is public; no return across
a roll; every leg USD 3k DV01 per unit; Treasury legs `desk-v1` per order, STIR legs `tick-v1`; two
verdicts per card (L0 on development; book admission on development and validation, BOOK sections 2
and 7b, correlation with EOM-1 H1 below 0.3); H1 alone decides; at most two secondaries, Holm inside
the card; every variant to `research/signals/L0/trials.jsonl`, one row per H1 to `research/trials.csv`.
A screener may use the shared harness `src/ustalpha/screen/` once it is committed, or its own code
with known-answer tests for input timing.

## Cards

**Curve shape**

- **N1 FLYPCA-1, PCA-neutral 5s10s30s butterfly reversion (DR#44 rule 2).** Daily 15:00 yield
  changes of ZF, ZN and UB (price change over DV01, changes across a roll dropped). Each session,
  a PCA on the trailing 252 sessions of the three change series; the third component's weights
  (scaled so the belly ZN leg is one unit) define a level- and slope-neutral fly. Its cumulative
  score over the trailing 126 sessions, as a z-score (score minus its 126-session mean, over its sd).
  H1: z >= +1.75 → buy the belly (long ZN, wings short by the weights); z <= -1.75 → sell the belly;
  exit at |z| <= 0.25, after 20 sessions, or at |z| >= 3.5 (stop); weights frozen at entry.
  Secondary: the same on ZT/ZF/ZN (2s5s10s; FLY-1 tested a value + carry version of that fly).
- **N2 FOMCCRV-1, post-FOMC 5s30s drift (DR#44 rule 4b).** On each scheduled FOMC statement day,
  the ZT yield change from the prior session's 15:00 mark to the statement day's 15:00 mark. H1: if
  it is >= +3 bp (hawkish), 5s30s flattener (long ZB, short ZF, DV01-neutral) from that day's 15:00
  mark for 19 sessions; if <= -3 bp (dovish), steepener. Secondary: threshold 6 bp.
- **N3 EQDD-1, equity drawdown front-end steepener (DR#44 rule 4a, ungated).** Each Friday 15:00
  (or the last session of the week), if ES's 21-session return to that mark is <= -5%: 2s10s
  steepener (long ZT, short ZN) for 20 sessions; a new signal while one is open does not stack.
  DR#44 gates on EFFR >= 1%, which leaves almost no development events; the ungated rule is H1 and
  the gate is secondary (a). Secondary (b): long the Eurodollar red pack (SR3 after the strip's
  switch) instead of the Treasury steepener.

**Funding and auctions**

- **N4 LIBOIS-1, term funding stress and flight to quality.** Spread = implied rate of the front
  Eurodollar quarterly (100 minus settlement) minus the average implied rate of the ZQ contracts for
  the three calendar months of its reference period (the screener writes the month mapping and a
  test). z over the trailing 252 sessions. H1: z >= +2 → ZN long 10 sessions. Stops at the strip's
  switch to SR3 (whatever is left of validation is read; if under two years remain, admission is
  judged on development and the card says so). Secondary: z >= +1.5.
- **N5 AUCRES-1, dealers stuck with supply.** For 2-, 5-, 10- and 30-year nominal auctions (new
  issues and reopenings, from the Fiscal Data auction file: `primary_dealer_accepted`,
  `total_accepted`, `soma_accepted`, results time from `results_at_utc` or 13:00 New York), dealer
  share = primary dealer accepted / (total accepted minus SOMA). z against the same tenor's previous
  12 auctions. H1: z >= +1 → short that tenor's future (ZT, ZF, ZN, ZB) from the auction day's 15:00
  mark (results are public at 13:00) for 5 sessions; z <= -1 → long. Secondary: 10 sessions.

**Cross-asset and macro**

- **N6 BEMOM-1, breakeven momentum.** 10-year breakeven (FRED via `tips_fred`, at its
  `available_at`), 21-session change as a z-score over 252 sessions. H1: z >= +1 → ZN short 10
  sessions; z <= -1 → long. Secondary: 5-year breakeven.
- **N7 NFPREV-1, payroll-day overreaction fades.** On each employment-report day, ZN's yield change
  from the prior 15:00 mark to the day's 15:00 mark, against the trailing 60-session sd of 15:00
  changes. H1: if |change| >= 2 sd, trade against it (yield up → ZN long) from that day's 15:00 mark
  for 5 sessions. Secondary: CPI days instead.

**Calendar**

- **N8 HOLI-1, pre-holiday duration.** H1: ZN long from the 15:00 mark two sessions before each
  full US bond-market holiday (SIFMA full closes) to the 15:00 mark of the last session before it.
  Secondary: ZB instead.
- **N9 QTRBILL-1, quarter-end front-end richening, futures version.** Quarter-end balance-sheet
  window dressing raises demand for short safe assets (Sun and Tian; DR#44 section 7). H1: long ZT
  from the 15:00 mark five sessions before the last session of March, June, September and December
  to the 15:00 mark of that last session. Secondary: long the white pack (STIR) instead.

## Who screens what

| cards | screener | output |
|---|---|---|
| N1-N5 | Claude background agent C | `L0/claude/b17a/` |
| N6-N9 | next idle screener (named in `runs/l0b17_r1.log` at dispatch) | `L0/<agent>/b17/` |

## Appendix: ideas set aside on this pass

- PRETRA-1 (one-day pre-refunding flattener): REF-1 (pre-refunding long-bond gain) failed because the
  gain is gone after 2018; the curve version adds little.
- STIRLAB-1 (payroll trend → red pack): the payroll series we hold is the revised FRED series; a
  first-release vintage is needed first.
- DLEV-1 (dealer financing growth, Adrian-Etula-Muir) and FAILS-1 (Treasury fails to deliver): the
  series are in `nyfed_primary_dealer`, but the sign is not settled in the literature for futures;
  kept for a later batch with a short literature check.
- SR1-ZQ quarter-end basis (DR#44 addendum): SR1 starts 2018-05; no development window.

## Results

| card | screener | dev net bp/trade (t) | val net bp/trade (t) | L0 | book-candidate |
|---|---|---|---|---|---|
| N1 FLYPCA-1 | Claude agent C | +0.54 (1.47) | -0.64 (-1.26) | fail (t, MDE) | no (validation loses) |
| N2 FOMCCRV-1 | Claude agent C | +0.28 (0.14) | +2.31 (0.67) | fail | no (2010 is 526% of dev net) |
| N3 EQDD-1 | Claude agent C | -1.94 (-0.53) | -9.76 (-1.51) | fail | no (level beta 0.54; 2022 -94 bp) |
| N4 LIBOIS-1 | Claude agent C | +2.99 (1.08) | -10.24 (-0.96) | fail (t, MDE) | no (validation loses; 2016 is 56% of dev) |
| N5 AUCRES-1 | Claude agent C | -0.48 (-0.58) | -1.16 (-1.18) | fail | no (shorts lose in both windows) |

| N6 BEMOM-1 | Claude agent D | +0.95 (0.61) | -0.74 (-0.26) | fail (t, MDE) | no (validation loses) |
| N7 NFPREV-1 | Claude agent D | -1.04 (-0.46) | +4.77 (0.81) | fail | no (development loses) |
| N8 HOLI-1 | Claude agent D | -0.51 (-0.94) | -0.10 (-0.11) | fail | no |
| N9 QTRBILL-1 | Claude agent D | +2.88 (2.49) | +0.07 (0.03) | fail (MDE only) | no (EOM-1 r 0.41; 2016 is 46% of dev; val ex-best-5 < 0) |

Batch 17 ends with no pass and no book candidate. QTRBILL-1 is the only near miss: its development
edge is month-end duration (r 0.41 with EOM-1) and it is flat in validation. Reports:
`L0/claude/b17a/REPORT.md`, `L0/claude/b17b/REPORT.md`.
