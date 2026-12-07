# L0 batch screen 5: LETF-1 and PIN-1 (Claude)

Run `claude-r0-20261206`, 2026-12-06. Cards: `research/signals/L0/batch_2026-12-06e.md` with
**Amendment 1** (fixed before results: FOMC days from `configs/calendars/fomc_dates.csv`; PIN-1 news
shock = one-minute |move| > max(4 x median, 4 ticks)). Extract `l0b4`, development sessions
2010-06-08..2018-12-31 only (filtered on load). Code `screen_b5.py` (sha256 d12e4d3e9b93...; `nw_t`
and `yield_bp` from `screen.py`, hash in `results_b5.json`), tests `test_screen_b5.py` (16,
synthetic), numbers `results_b5.json`, one trials row per arm in `trials_b5.jsonl`. Yield bp per
trade at USD 3k DV01 per order; net = gross minus two desk-v1 orders; Newey-West lag 5 on the event
series. (Report text written by the screening agent; filed by Claude at intake.)

**Verdict: LETF-1 stops at L0. PIN-1 stops at L0.** No arm passes more than two of the four rules.
Both H1 net means are within ±0.1 bp of zero, well under their MDE.

## Settled details (fixed before results were read)

- **Clock**: UTC bar starts converted to America/New_York (`zoneinfo`). "The HH:MM close" = close of
  the bar starting HH:MM NY. Fills one minute after the trigger (LETF 15:29 -> 15:30; PIN 14:29 ->
  14:30).
- **Missing bar**: last bar at or before HH:MM within HH:MM-4..HH:MM in the same session; otherwise
  the event is dropped and counted (0 fill drops; 5 UB / 1 ZN sessions lacked a 15:29 close, 44
  lacked the previous 15:59 close, mostly after an early close).
- **Early close** (no calendar file): a session whose last ZN or UB bar starts before 15:00 NY (60
  sessions: CME holidays and half days, Good Friday 2012/2015, Sandy 2012-10-29).
- **Roll day**: `rolled` in `rolls.parquet`. Returns never cross a contract.
- **Month-end** (LETF): last three sessions of each month.
- **FOMC**: LETF excludes statement days (statement and unscheduled rows). PIN "release days with a
  14:00-15:00 event" = any FOMC row (statements or minutes); removes 0 Fridays, 10 Tue/Thu sessions.
- **LETF z**: (15:29 close / previous session's 15:59 close - 1) / sd of 15:59-to-15:59 returns over
  sessions t-60..t-1 (at least 40 valid; the 40 is the agent's choice, the card gives none). Side =
  sign of the day's move at 15:29; zero moves dropped (32 calm days).
- **PIN**: ZN tick 1/64 point; trigger 1..4 ticks from the nearest strike at the 14:29 close (on the
  strike excluded). Range gate: 08:20-14:29 high-low <= median of the previous 20 sessions' ranges.
  Shock per Amendment 1 over 14:00-14:29. Without the 4-tick floor the shock filter would have
  removed 37 of 142 range-quiet Fridays instead of 1.
- **Events per year and MDE** use the span from the first eligible session (LETF 8.41 years after
  the warm-up; PIN 6.99 years from 2012-01-06). MDE = 2 x sd(net) / sqrt(4 x events per year).

## LETF-1 (UB close window 15:30-15:59 on shock days)

| arm | events | /yr | gross | net | hit | NW t net | 2010-12 / 2013-15 / 2016-18 net (N) | best-5 removed net (t) | MDE | rules passed |
|---|---|---|---|---|---|---|---|---|---|---|
| H1 UB \|z\|>=2 | 71 | 8.4 | +0.040 | -0.007 | 0.42 | -0.07 | +0.008 (20) / +0.172 (27) / -0.221 (24) | -0.123 (-1.49) | 0.253 | sign only |
| S1 ZN \|z\|>=2 | 74 | 8.8 | +0.178 | +0.124 | 0.47 | 1.16 | +0.024 (16) / +0.297 (33) / -0.041 (25) | -0.031 (-0.34) | 0.300 | sign, gross 3.3x |
| S2 UB \|z\|<0.5 | 622 | 74.0 | +0.017 | -0.030 | 0.51 | -1.37 | +0.005 (178) / -0.051 (225) / -0.038 (219) | -0.050 (-2.51) | 0.067 | none |

- H1: t >= 2 fails (-0.07); 2 of 3 sub-periods pass; gross 0.85x the round trip (fail); MDE 0.25
  vs mean -0.01 (fail). sd net 0.73 bp (the card guessed 1-1.5).
- 71 events, below the card's 100-200; |z| >= 2 on 4.2% of eligible sessions. 30 long, 41 short.
- S1 (ZN) has the only positive tilt (t 1.16), from 2013-15; removing the five best events turns it
  negative. UB H1 2016-18 is -0.22 bp (t -3.8): the rule lost recently.

## PIN-1 (ZN Friday expiry pin, 14:30-14:59)

| arm | events | /yr | gross | net | hit | NW t net | 2012 / 2013-15 / 2016-18 net (N) | best-5 removed net (t) | MDE | rules passed |
|---|---|---|---|---|---|---|---|---|---|---|
| H1 Fri, half-point | 39 | 5.6 | -0.044 | -0.098 | 0.38 | -0.83 | -0.207 (6) / -0.140 (21) / +0.031 (12) | -0.247 (-2.17) | 0.269 | none |
| S1 Fri, quarter-point | 74 | 10.6 | +0.069 | +0.015 | 0.47 | 0.22 | +0.028 (12) / +0.000 (35) / +0.029 (27) | -0.078 (-1.33) | 0.192 | sign only |
| S2 Tue/Thu, half-point | 98 | 14.0 | -0.013 | -0.067 | 0.41 | -1.04 | -0.241 (15) / -0.217 (37) / +0.110 (46) | -0.133 (-2.05) | 0.164 | none |

- H1 fails all four rules. Funnel: 357 Fridays from 2012-01-06 -> 11 early close, 4 roll days ->
  342 eligible -> 200 fail the range gate, 1 news shock -> 141 quiet -> 5 on a strike, 39 within
  1-4 ticks (the card expected 50-100).
- The no-expiry control (S2) is no worse than H1: no sign of an expiry-specific pin.

## Deviations and doubts

- Beige Book and Treasury monthly statement days (14:00) are not in the repo's calendars, so PIN
  does not exclude them.
- The weekly Treasury option launch date (taken as before 2012-01-06) is unchecked.
- Duration proxies fixed (ZN 6.3, UB 22); price return only. No variant searched.
