# FOMC-1 · Treasury returns around FOMC meetings: pre-registration

Written by Claude on 2026-11-30, before any return on an FOMC day in the data below was computed
(only counts of meetings were looked at). Changes after this point go under "Amendments" with a date
and a reason; the original text stays.

```
name / family / version: FOMC-1 / policy_events.fomc / v1
lineage:        H1: Hillenbrand, "The Fed and the Secular Decline in Interest Rates", Review of
                Financial Studies 38(4), 2025, 981-1013 (SSRN 3550593); Hofmann, Li and Wu,
                "Monetary policy and the secular decline in long-term interest rates: a global
                perspective", BIS Working Paper 1252 (2025, revised 2026).
                H2: idea CX-030 (statement-to-press-conference policy-path reversal, shortlist #1)
                with GM-254 and CX-200; evidence: Acosta, Ajello, Bauer, Loria and
                Miranda-Agrippino, "Financial Market Effects of FOMC Communication: Evidence from a
                New Event-Study Database", FRBSF Working Paper 2025-30 (USMPD).
mechanism:      H1: almost all of the decline in long Treasury yields since 1989 happened in the
                three trading days around FOMC announcements {T-1, T, T+1}; yield changes outside
                those windows were temporary (BIS 1252: about 97% of the US 10-year decline,
                about -5 percentage points, June 1989-Aug 2023). A long position held over the
                window collects that drift.
                H2: the Chair's press conference carries policy news largely independent of the
                statement; the correlation between statement and press-conference surprises was
                +0.23 from Apr 2011 to Jan 2022 (+0.44 in 2015-2019) and -0.27 after the March
                2022 liftoff (FRBSF 2025-30, Table 1). A rule that learns the current sign from
                recent meetings could follow or fade the statement move during the press
                conference.
question:       H1: is there a long-duration drift over FOMC windows in Treasury futures since 2010,
                net of costs, beyond the month-end bid (EOM-1) and the term premium? H2: does a
                causal regime rule on the statement move predict the press-conference move?
target:         H1: ZN front contract, long from 15:00 on T-2 to 15:00 on T+1 (primary); other
                contracts and windows secondary. H2: ZN, from the press-conference start for 60
                minutes. P&L in price bps and yield-equivalent bp (price bps / duration).
inputs+latency: Scheduled FOMC dates and release times (public in advance; configs/calendars/
                fomc_events.csv); 1-minute trade bars; for H2 the ZN move from 10 minutes before
                the statement to the press-conference start, known at entry.
universe/time:  scheduled FOMC meetings 2010-06 .. 2026-10 (unscheduled actions cannot be known
                in advance and are excluded from every trade; they are listed).
landing shape:  H1 book C (3 trading days); H2 book A (60 minutes).
kill criteria:  section 7, fixed now.
```

## 1. Definitions

All times America/New_York. Data from the study extract (`ustalpha.studies.fomc1`); event times
from `configs/calendars/fomc_events.csv` (San Francisco Fed USMPD: statement release time and the
start of the press conference; checked against the Federal Reserve's calendar pages in
`fomc_dates.csv`).

1. **Trading days** (EOM-1 amendment 1): CME sessions that trade to at least 13:00 New York on
   their own date. T = the statement day of a scheduled meeting; T-k and T+k are trading days.
2. **Contract** (EOM-1 amendment 2): the front contract of the entry session, unless its first
   notice day (last business day of the month before its expiry month) is on or before the exit
   day; then the entry session's second contract. Never switched inside a trade.
3. **Price at a clock** = close of the last 1-minute bar starting strictly before the clock; on an
   early-close day, the day's last trade. A trade without an entry or exit price in its contract is
   excluded and listed.
4. **Return** \(r = 10^4 (P_{exit} - P_{entry}) / P_{entry}\) price bps; yield-equivalent bp
   = \(r / D\) with D: ZT 1.9, ZF 4.1, ZN 6.3, TN 8.4, ZB 13.5, UB 18.5.
5. **Costs**: one tick of that contract on that date (`instruments`, matched on id, symbol and
   date) + USD 2.50 per round trip, at the entry price. Stress: 1.5 ticks (the tick term only).

### H1 · the FOMC window

- **Primary trade:** long ZN at 15:00 on T-2, sell at 15:00 on T+1. The position earns the
  close-to-close changes of T-1, T and T+1 (the papers' window; 15:00 is the Treasury futures
  settlement time). Statements at 12:30, 14:00 or 14:15 all fall inside the window.
- **Month-end overlap**: a meeting whose holding period shares a day with the EOM-1 window
  (15:00 on E-3 to 15:00 on E of any month) is flagged. 25 of the 69 development meetings
  overlap; the month-end bid alone earned +17 price bps a month in development, so this is the
  main confound and has its own kill criterion.

### H2 · statement versus press conference

- **Events:** scheduled meetings with a press conference (2011-04 onward). S = statement time,
  P = press-conference start (2011-2012: S 12:30, P 14:15; 2013 onward: S 14:00, P 14:30).
- **Statement move** \(m_S\) = ZN return from the price at S-10 minutes to the price at P.
- **Press-conference return** \(r_P\) = ZN return from the price at P to the price at P+60
  minutes (the USMPD window ends at P+60).
- **Regime** = sign of the Pearson correlation of \((m_S, r_P)\) over the previous 8 press
  conferences (at least 6 needed, else no trade; earlier windows may be used, the holdout never).
- **Primary trade:** at P, position = sign(\(m_S\)) if the regime is positive (follow), -sign(\(m_S\))
  if negative (fade); flat if \(m_S = 0\). Exit at P+60. Contract and costs as above.

## 2. Windows (declared in `configs/holdouts.toml`, section `[fomc1]`)

| window | meetings (H1) | press conferences (H2) | dates | use |
|---|---|---|---|---|
| development | 69 | 32 (26 after the warm-up) | 2010-06 to 2018-12 | all design work |
| validation | 31 | 31 | 2019-01 to 2022-12 | confirm, no re-tuning |
| holdout | 31 | 31 | 2023-01 to 2026-10 | run once, by Claude, at the end |

The study extract physically removes every row from 2023-01-01 on. Earlier work touched some of
these days only incidentally (declared in `configs/holdouts.toml`); no statistic on FOMC days was
ever computed. **Published facts already known about the validation and holdout years:** the BIS
paper's cumulative FOMC-window yield change runs to August 2023; the FRBSF paper's Table 1 shows the
negative statement/press-conference correlation after March 2022 (sample to 2024). H2's rule can
learn that sign from 2022 validation meetings, so a holdout pass for H2 counts less than one for H1.

## 3. Statistics

- Per event: mean net (price bps and yield bp), Newey-West t (lag floor(4(T/100)^(2/9)) over the
  event sequence), median, hit rate, mean gross, gross t, mean cost. Development and validation
  separately, never pooled.
- **H1 placebo** (is it FOMC or just long duration?): the same 3-day long hold (15:00 to 15:00)
  starting on every trading day whose window has no day within two trading days of any FOMC
  statement (scheduled or unscheduled); mean per day, NW t over days; also excluding month-end
  windows. Gross versus gross.
- **H1 decomposition**: mean close-to-close return of T-2, T-1, T, T+1, T+2 separately, and on T
  the split pre-statement (15:00 on T-1 to S-10), statement to 15:00 (S-10 to 15:00), so we know
  where the drift sits.
- **H2 diagnostics**: correlation of \(m_S\) and \(r_P\) by year; unconditional follow and fade.

## 4. Power, written down now

H1: the published average is about -1.8 bp of 10-year yield per window (about -5 percentage points
over about 280 windows in 1989-2023), about +11 price bps on ZN before costs (cost about 1.4). A
3-day ZN return has a standard deviation of roughly 60-75 price bps, so even the full published
effect gives NW t of about 1.3 on 69 development meetings and about 0.8 on 31 holdout meetings. A
t ≥ 2 bar in development would reject a real effect most of the time; the gates in section 7 are
set for this power and their combined false-positive rate under no effect is written there.

H2: about 26 development trades; press-conference ZN moves of roughly 15-40 price bps against a
1.4 cost. Only a large, stable effect can show up; the honest prior is that it will not.

## 5. Secondary family (development only; every variant counted; Holm within each family)

H1 family: contract (ZT, ZF, ZN, TN from 2016-01-12, ZB, UB, DV01 basket of ZF ZN ZB UB: 7) ×
window (T only; T-1..T; T..T+1; T-1..T+1; T-2..T+2: 5) at 15:00 = 35 cells, plus the conditioners:
- **H-F1 SEP**: meetings with a Summary of Economic Projections versus without.
- **H-F2 press conference**: 2011-2018 meetings with a press conference versus without.
- **H-F3 rates falling into the meeting**: trailing 20-trading-day ZT return before entry > 0.
- **H-F4 month-end overlap**: overlapping versus non-overlapping meetings.
39 tests. Deflated Sharpe of the best cell with the cross-sectional variance of the cells'
Sharpes.

H2 family: contract (ZT, ZF, ZN, ZB, UB) × rule (regime, always follow, always fade) × exit (P+30,
P+60, P+90) = 45 cells, plus ZN P+60 regime with a 4- and 12-meeting lookback = 47 tests.

Robustness (reported, not in the families): by year; 2010-2015 (zero lower bound) versus
2016-2018; 1.5-tick costs; meetings with a payroll or CPI release inside the window dropped; 16:00
clock.

## 6. Expectations written down now

H1: development (2010-2018, inside the papers' samples) should show a positive mean of the order of
+10 price bps with a weak t; part of it may be the month-end bid. Validation (2019-2022) contains
the 2020 cuts (large gains) and the 2022 hikes (large losses). The holdout (2023-2026) contains the
end of the hiking cycle and the 2024-2025 cuts.
H2: the regime rule will mostly follow in development (positive correlation), switch to fading in
2022; development mean near zero.

## 7. Kill criteria (fixed now)

H1 (decides the status of FOMC-1):
1. **Development:** mean net ≤ 0, or NW t < 1.0 → reject.
2. **Validation:** mean net ≤ 0 → reject.
3. **Placebo:** the other-days 3-day hold earns at least half the FOMC-window gross mean with
   t ≥ 2 → reject (term premium, not FOMC).
4. **Month-end:** the non-overlapping development meetings have mean net ≤ 0 → reject (it is the
   EOM-1 bid).
5. **Holdout** (run once by Claude, only if 1-4 pass): mean net ≤ 0 → reject; otherwise
   `validated` if the holdout NW t ≥ 1.0, else `watch`.

Under no effect the chance of passing 1 and 2 is about 0.16 × 0.5 = 8%, of then reaching `watch`
about 4% and `validated` about 1.3%.

H2 (decided separately, reported as FOMC-1 H2):
1. **Development:** mean net ≤ 0 → reject.
2. **Validation:** mean net ≤ 0 → reject.
3. **Holdout** (only if 1-2 pass): mean net ≤ 0 → reject; `validated` if NW t ≥ 1.0, else
   `watch`.

## Amendments

**2026-11-30, after round 1 (`review_r1.md`).** Codex, Grok and Claude agree on every primary
number (H1 development +9.89 pbps, t 1.031; validation +11.12; H2 validation -2.42). None of the
changes below moves a primary number.

1. Counts: validation has 31 scheduled meetings and 31 press conferences (the comment in
   `configs/holdouts.toml` said 32 and 33; corrected). The March 2020 scheduled meeting was replaced
   by unscheduled actions.
2. The shared conventions C1-C6 of `review_r1.md` apply to every study: placebo blackout anchored to
   the next trading day for a statement on a non-trading day; H-F3 trend as the sum of 20 one-day ZT
   returns ending at the entry clock; H2 headline per traded press conference with the P+60 regime
   for every exit; Holm with one-sided p for strategy cells and two-sided for contrasts, deflated
   Sharpe with 39 trials; concentration lines (median, winsorised mean, largest event, leave-one-out)
   beside every H1 headline; month-end overlap on earned days.
3. H2 is rejected (kill criterion 2 fires in all three studies); its holdout is not run.
4. The holdout decides on the pre-registered H1 primary. Reported beside it, never deciding: the
   non-overlapping meetings, the C5 concentration lines and a single merged round-2 refinement.
