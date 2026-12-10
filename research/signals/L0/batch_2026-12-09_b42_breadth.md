# L0 batch 42: a walk-forward clock book and two month-end cash cards (pre-registration)

Written 2026-12-09 by Claude (push time in git), before any return of these cards was computed.
Source: idea round 42 (`research/ideas/round42_2026-12-09/SCOUT_BREADTH.md`, card 1;
`SCOUT_FLOWS.md`, cards 1-2; no returns computed there). Why: AGG-WF-1 showed the book's ceiling on
unseen data is about Sharpe 0.3 with today's sleeves, and that month-end index extension is the one
family that holds; this batch tries (a) breadth by machine rather than by hand, and (b) the month-end
buyers in instruments not yet tested.

## Cards (binding text: the card's section in the scout file; this file wins where they differ)

| card | source | lane | windows |
|---|---|---|---|
| **CLOCKWF-1**: 20 public clocks x 4 windows x 12 instruments = 960 cells; each year a cell is held only if its training NW t >= 2.5 and its sign agrees in both halves of training; at most one cell per clock; equal risk | SCOUT_BREADTH card 1, "Exact rule" | futures (and the SR3/ED red pack at tick-v1) | walk-forward test years 2013-2024; decision on 2019-2024 |
| **TIPSEOM-1**: buy the 10-year on-the-run TIPS at `eod_px` on E-3, sell beta-sized ZN at the 15:30 bar, exit on E (month-end) | SCOUT_FLOWS card 1, H1 and S1-S6 | cash TIPS + futures | development 2011-07..2020-12 (pre-sample 2011-2017 plus cash development 2018-2020; this footprint was never read), validation 2021-2022, recent 2023-2024 |
| **EOMSEAS-1**: long a basket of seasoned off-the-runs against the bucket's on-the-run over E-3..E, four maturity buckets | SCOUT_FLOWS card 2, H1 and its secondaries | cash cross-section | as TIPSEOM-1 |

## Pass rules

- **CLOCKWF-1 (H1).** As the card: 2019-2024 Sharpe >= 0.7, NW t >= 2, at least 4 of 6 years
  positive, and above the 95th percentile of its 200-calendar placebo; the book **without** the
  month-end cells is reported beside it and must itself be positive in 2019-2024 for the card to
  count as new breadth. If it passes, its frozen machine is read once on 2025-01..2026-11 (the spent
  holdout years of the futures sleeves; this card never read them) and becomes a forward proposal.
- **TIPSEOM-1 and EOMSEAS-1 (H1).** Batch 31 rules: development floored daily t >= 2, gross >= 3x
  the round trip, net > 0 in validation and in recent, net > 0 at 3x cost (TIPS bid-ask is wider than
  the desk-v1 mapping), daily correlation with the EOM-1 proxy reported (TIPSEOM-1 must stay below
  0.3 to count as a new sleeve).

## Common rules

Seal at 2025-01-01 (a test asserts the latest date loaded) except CLOCKWF-1's single post-pass
read; desk-v1 at USD 3k DV01 via `ustalpha.eval.desk_cost` and the cash buckets in
`ustalpha.cashrv` (TIPS in the bucket of their real duration), never printed; tick-v1 for STIR;
front contract by `data/ref/v1/rolls_volume.parquet`; unrun holdout footprints excluded (OPS-1
buyback days from 2024-05-01). Every citation the scouts marked "confirm" is checked or removed
before the report.

## Who screens what

Four Claude agents, two independent builds per card family:
- CLOCKWF-1: A (`claude/b42a/`, `claude-r0-20261209`) and B (`claude/b42b/`, `claude-r1-20261209`).
- TIPSEOM-1 and EOMSEAS-1: C (`claude/b42c/`, `claude-r0-20261209`) and D (`claude/b42d/`, `claude-r1-20261209`).

## Results

### TIPSEOM-1 and EOMSEAS-1 (screens C `claude/b42c`, D `claude/b42d`): both rejected

| card | screen | development (2011-07..2020) | validation 2021-2022 | recent 2023-2024 | EOM-1 corr |
|---|---|---|---|---|---|
| TIPSEOM-1 H1 | C | 101, +1.06 bp, t 2.70 | 23, +0.08, t 0.04 | 24, +0.10, t 0.13 | 0.05 |
| TIPSEOM-1 H1 | D | 114, +0.93, t 2.28 | 24, +0.54, t 0.31 | 17, -0.51, t -0.55 | 0.02-0.23 |
| EOMSEAS-1 H1 | C | 110, +0.22, t 3.68 | 23, -0.05, t -0.27 | 24, +0.13, t 0.95 | 0.39-0.66 |
| EOMSEAS-1 H1 | D | 114, +0.22, t 4.00 | 24, +0.06, t 0.31 | 18, +0.17, t 1.06 | 0.35-0.62 |

- **TIPSEOM-1: rejected.** Screen D fails on recent; screen C passes the letter of the gates, but its
  validation and recent net are smaller than the TIPS index-ratio accrual earned over the hold
  (0.89 and 0.42 bp an event), so without the accrual the month-end part is negative. The development
  edge sits in 2011-2017. Hedge betas agree (median 0.67-0.69; residual nominal beta about zero).
- **EOMSEAS-1: rejected.** Screen C fails validation; screen D passes the letter, but almost all of
  it is the 2-year bucket, whose basket is half a year longer than the on-the-run, and a regression on
  the ZN return leaves a validation intercept of +0.01 bp (t 0.03). Correlation with EOM-1 0.35-0.66:
  not a new sleeve. Gross 0.29 bp per pair, below the card's own target.
- Citations: Bloomberg's month-end rule confirmed; ICE's general rule confirmed; "passive holders own
  more of the TIPS float" could not be confirmed and is dropped.

### CLOCKWF-1 (screens A `claude/b42a`, B `claude/b42b`, reconciliation `claude/b42_recon`)

As built: A 2019-2024 Sharpe 0.37 (t 0.93, fail); B 0.87 (t 2.37, pass as written). Both beat the
fake-calendar placebo (95.5th and 100th percentile). An audit of both builds against the card
(`claude/b42_recon/RECON.md`) found identical inputs (clock dates, window returns, pairs, red pack,
costs) and three different rulings:
1. **Training Newey-West lag** (main cause): A fixed 10, B automatic (3-4). The card says only
   "training NW t". Swapping only the lag moves A to 0.99 and B to 0.41.
2. **Sizing**: A follows the card (equal risk, one scale a year); B capped 13 of 141 cell-years.
3. **End of W2**: B follows the card (price one minute before the event); A ended one minute later,
   inside some NFP release minutes.

Corrected to card-faithful rulings with the automatic lag, both builds give **2019-2024 Sharpe
1.03-1.04, NW t 2.75, 6 of 6 years positive, placebo 100th percentile** (daily nets correlate 0.996).
With lag 10 instead: 0.46 (t 1.25). Over training lags 0-6 the book is 0.70-1.19; over 8-12 it is
0.37-0.64.

**Amendment 1 (2026-12-09, after both results; a disclosed fork).** The card did not fix the lag.
The ruling "automatic lag" is the reconciliation's card-faithful reading (events do not overlap, and
a lag of 10 spans a third of a 30-event sample), but it was made after seeing both builds' results,
so 2013-2024 cannot decide it. **Decision:** CLOCKWF-1 is frozen as `claude/b42_recon/clockwf1_frozen.py` (sha256 `173e9015db42a3adb65595d1cbacb7e1c46c7e6351190dca96f46ef2554693fa`; its 2013-2024 run reproduces 1.04 and lag-10 0.46)
(automatic lag, A's sizing, B's W2 end) and gets the one post-pass read the batch rule allowed, on
2025-01..2026-11, run once by Claude. The automatic-lag book decides; the lag-10 book is reported
beside it. Gate for that read: Sharpe > 0 over 2025-2026 with the 2025 and 2026 signs reported, and
positive without the month-end cells. A pass makes CLOCKWF-1 a forward-ledger candidate (BOOK-3);
a fail closes it.

**Amendment 2 (2026-12-09, before any 2025-2026 return was computed).** The first launch of the
post-pass read stopped while loading calendars: `configs/calendars/fomc_dates.csv` lists 2025-08-22
as a "statement" (the FOMC's revised longer-run framework statement, released with the Jackson Hole
speech; no policy meeting) and `fomc_events.csv` has no statement time for it. Ruling: the clock is
policy-meeting statements; a statement with no meeting time is excluded and recorded (no such row
exists before 2025, so the 2013-2024 result is unchanged). Re-frozen script sha256
`8a0b623dc09b970c8c26b78103193b6f2f2326a32d040218463a75be0257fa19`.

### CLOCKWF-1 post-pass read, 2025-01..2026-11 (run once by Claude, 2026-12-09; frozen script sha256 `8a0b623d...`)

| book | 2025-2026 Sharpe | NW t | 2025 | 2026 |
|---|---|---|---|---|
| **primary (automatic training lag)** | **1.25** | **1.76** | 1.59 | 0.79 |
| without the month-end cells | 1.20 | 1.70 | 1.53 | 0.76 |
| without month-end and quarter-end cells | 1.10 | 1.54 | 1.46 | 0.49 |
| variant: training lag 10 (reported) | 1.30 | 2.09 | 1.41 | 1.36 |

475 sessions; 12-13 cells held a year (most often month-end W1 ZF, quarter-end W1 ZF, FOMC
statement W2 TN, plus auction and release cells); latest data loaded 2026-11-27. Placebo not run on
this read (the gate does not use it).

**Decision (Claude, 2026-12-09): CLOCKWF-1 passes Amendment 1's gate** (2025-2026 Sharpe > 0, both
years positive, positive without the month-end cells), under both training lags. It is the first
book in this project positive on data no part of it had seen, in the two years in which the
hand-built sleeves broke (AGG-WF-1: -1.8). Weight of evidence: 2019-2024 Sharpe 1.04 (walk-forward,
cells not designed, but the lag ruling was made after seeing results) and 2025-2026 1.25 (clean); the
2025-2026 t is 1.76 on two years, so this is strong-looking but short. **Use:** forward-ledger
candidate (BOOK-3, its own pre-registration before 2027-01-04); its 2025-2026 window is now spent
for the CLOCKWF family. It does not yet reach the owner's Sharpe 2-3: breadth (more clocks,
instruments, windows) is the next lever, to be designed and judged forward.
