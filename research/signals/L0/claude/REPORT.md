# L0 batch screen 1 (Claude): THR-1 and WKD-1

Run `claude-l0b1-20261206`, 2026-12-06. Cards and rules: `research/signals/L0/batch_2026-12-06.md`.
Code `screen.py` (sha256 in `results.json`), tests `test_screen.py` (known answers and causality).
Data: the frozen extract `l0b1`, development sessions 2010-06-08..2018-12-31 only. Yield bp per trade
at USD 3k DV01 per order; net = gross minus two orders at `desk-v1`. Newey-West lag 1 (= hold of one
session). Every number below and in `results.json` is also a row of `trials.jsonl` (277 rows).

Shared readings (stated, not tuned):

- Mark at H:00 = close of the bar starting (H-1):59 New York, else the last bar starting in
  (H-1):00..(H-1):59 of that session (PROCESS 2b C1); a session without it is skipped.
- A return between two sessions only when both marks are the same `instrument_id`; otherwise it is
  skipped and counted (the extract has the front only). In a cumulative chain (THR-1 drift, impulse
  paths) a skipped step counts as 0.
- "Same sign in 2 of 3 sub-periods" is judged on the sub-period mean net being positive (the
  hypothesised sign). "Validation MDE" = 2.0 x development s.d. of net / sqrt(expected validation N),
  expected N = development trades a year x 4 (2019-01..2022-12, the project's usual window; the
  five-year reading 2019-2023 is in `results.json` and changes no verdict), compared with the
  development mean net.
- Impulse-path bands are mean +- 1.96 s.e. with events treated as independent (for WKD-1 the
  10-session paths of consecutive weekends overlap, so its band is too narrow).

## THR-1 threshold rebalancing within the month (ZF)

Drift = stock weight of a 60/40 ES/ZF portfolio left alone since the previous month's last 15:00
mark (both marked), minus 0.6. Event = first session of the month, not among its last three marked
sessions, with |drift| > 2.5 pp. H1: -sign(drift) ZF, 15:00 to the next 15:00. S1: +sign(drift) ZF,
14:00 to 15:00 on the event session (a diagnostic: the breach is known only at 15:00).

| | N (N_eff) | gross | net | NW t net | hit | 2010-12 / 13-15 / 16-18 net (N) |
|---|---|---|---|---|---|---|
| H1 | 4 (4) | +3.09 | +3.05 | 1.02 | 0.75 | +15.5 (1) / -11.1 (1) / +3.9 (2) |
| S1 | 4 | -0.32 | -0.36 | -0.86 | 0.50 | +1.0 / -2.7 / +0.1 |

All four events are equity-down breaches (2011-08-08, 2015-08-24, 2016-01-19, 2018-12-21; long ZF);
no equity-up breach before the last three sessions occurred in 8.6 years. The card expected about
50 events; a 2.5 pp drift needs roughly a 10% stock-bond move inside one month. Largest single day =
127% of the net total. Impulse path: +3.1 bp at +1 session, +3.9 at +4, +5.0 at +10, bands about
+-11 to +-25 bp. Validation MDE 16.2 bp for an expected 1.9 validation trades.

Rules: net t >= 2.0 **fail** (1.02); 2 of 3 sub-periods positive pass; gross >= 3x round trip pass;
validation MDE <= development mean **fail** (16.2 vs 3.05).

**THR-1 stops at L0** (failing rules: H1 net t < 2.0; validation MDE above the development mean).

## WKD-1 closed-market premium (ZN)

Night after each 15:00-marked session s: **event** if the next session (any bar) is at least 3
calendar days later (closed two or more days); **ordinary** if the next session is the next day and
has a 15:00 mark; **other** (one-day mid-week holidays, a next session without a 15:00 mark) is
excluded and counted (26). Events: 431 (422 Fridays, 9 other days; 21 long weekends); 12 event holds
and 19 ordinary nights skipped for a contract change. H1 judged on two readings, both required:
(a) trade: long ZN over each closed-market hold, net of desk; (b) premium: event minus ordinary
nights (OLS on an event dummy, all nights in time order, NW lag 1; equal costs cancel, so gross).

| | N | gross | net | NW t | 2010-12 / 13-15 / 16-18 | val. MDE |
|---|---|---|---|---|---|---|
| (a) long over closed market | 419 | +0.591 | +0.537 | 2.54 (net) | +1.49 / +0.17 / +0.07 net | 0.631 |
| ordinary Mon-Thu nights | 1665 | +0.068 | +0.014 | 0.12 (net) | +0.05 / +0.04 / -0.05 net | |
| (b) event minus ordinary | 419 vs 1665 | +0.523 | | 2.11 | +1.44 / +0.13 / +0.12 | 0.721 |
| S1 short 12:00-15:00 on event days | 431 | +0.194 | +0.139 | 1.71 (net) | +0.08 / +0.29 / +0.04 net | 0.248 |

Hit rate (a) 0.53; largest single day 8.7% of the net total; gross 10.9x the round trip. S1 against
the same window on ordinary days: +0.215 bp, t 2.09. Impulse path: +0.57 bp at +1 session (band
+0.16..+0.99), +0.40 at +2, +1.02 at +5, +1.96 at +10; after +1 it tracks ordinary drift.

Rules, (a) and (b) alike: net t >= 2.0 pass (2.54; 2.11); 3 of 3 sub-periods positive pass; gross
>= 3x round trip pass; validation MDE <= development mean **fail** ((a) 0.631 vs 0.537; (b) 0.721 vs
0.523; five-year reading 0.564, 0.645 also fails).

**WKD-1 stops at L0** (failing rule: validation MDE above the development mean). Most of the effect
is in 2010-12; 2013-18 averages about +0.1 bp.

## Ideas for future cards (not tested here)

- A threshold-rebalancing card should set its band from the expected event count before data
  (2.5 pp gives about 0.5 events a year in 2010-18, not 6).
- WKD-1's S1 (Friday-afternoon cheapening, t 2.09 against ordinary afternoons) and the 2010-12
  concentration may deserve a regime card with its own power gate.

## Doubts

- Weekend holds are dropped for a contract change 3x as often as ordinary nights (12/431 vs
  19/1684); at 2.8% of events this cannot move the verdict.
- THR-1's ZF leg is price return only (no carry); its ES chain zeroes the ES roll step (one event).
- The WKD-1 card says "Friday (or the last pre-holiday session)" but its mechanism says "closes for
  two or more days"; I followed the mechanism, so one-day mid-week holidays are excluded.
