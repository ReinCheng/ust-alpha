# REF-1 study: Claude

## Round 1

Script `study.py` (reads only the SEAS-2 all-hours extract and the public TRA calendar), results
`results.json` (every event listed).

## (a) What I did

The pre-registration as written: TRA = the Monday borrowing-estimates release
(`configs/calendars/treasury_refunding.csv`); D = the last full trading session before it; H1 long ZB
from the 15:00 price of the session before D to the 15:00 price of D, in the same contract (an event
whose contract changes between the two sessions is dropped); desk cost for two orders of USD 3k DV01.
29 of 34 development and 16 of 16 validation events are scored (5 development events lack a full
session on D or the TRA Monday, or a common contract).

## (b) Results (yield bp per event, ZB, desk cost)

| | events | gross | net (t) | hit | USD an event at USD 3k DV01 |
|---|---|---|---|---|---|
| development 2010-06..2018 | 29 | +2.30 | **+2.27 (2.49)** | 79% | +6,803 |
| validation 2019..2022 | 16 | −0.38 | **−0.41 (−0.56)** | 50% | −1,233 |

Kill criterion 1 passes (t 2.49 ≥ 1.5); **kill criterion 2 fires** (validation mean ≤ 0): **H1 is
rejected.** The holdout is not run.

## (c) Versus Wang and Zhao

The development mean (+2.3 bp of yield in ZB, about +31 bp of price) is close to the paper's 30-year
cash figure (+24 bp of price). But **24 of the 29 development events fall in the last three trading
days of the month** (the TRA Monday is usually the last or first business day of January, April, July
or October): the five that do not lose (−1.75 bp, n 5). In validation the month-end events earn
+0.01 bp and the others −1.67. In this sample the "pre-refunding gain" in futures is the month-end
duration bid that EOM-1 already measures, and it was absent in 2019-2022; the paper's own
end-of-month control also weakened the effect (30-year t 1.9).

## (d) Family, placebo

- **Placebo** (the session before every other Monday of the TRA months): −0.52 bp (t −1.03,
  development), −1.25 (t −1.84, validation): the event days do differ from ordinary Mondays in
  development.
- **30-cell family** (ZN, TN, ZB, UB, equal-DV01 basket × settle-to-settle, 07:30-15:00 on D, through
  to the TRA at 15:00 Monday × month-end kept or excluded): every "kept" cell is positive in
  development (t 1.1-3.6; best ZN 07:30-15:00 t 3.61, Holm p 0.018; basket 07:30-15:00 Holm p 0.039)
  and none keeps its sign in validation by more than noise (best +0.48, t 0.56). Every "month-end
  excluded" cell is negative in validation.

## (e) Data problems

Five development events dropped (above). TN exists from 2016 only.

## (f) How far it can be pushed

Not as a separate signal: what works in 2010-2018 is the month-end effect, and it failed in
2019-2022 on these days. If anything, it is a calendar refinement of EOM-1 (month-end days that are
also pre-refunding days), to be tested there.

## (g) Plain-language explanation

A recent paper finds that long-term Treasuries rise on the day before the Treasury announces its
quarterly borrowing plans. In futures this looked true in 2010-2018 (about USD 6,800 an event at USD
3k DV01), but almost all those days were also the last days of a month, when index funds buy
long bonds anyway; the few that were not lost money, and in 2019-2022 the trade made nothing.
