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

(filled after the screens)
