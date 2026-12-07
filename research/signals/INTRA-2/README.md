# INTRA-2 · Event-local walk-forward forecast for ZN after 08:30 releases, 13:00 auctions and FOMC statements: pre-registration

Declared 2026-12-07 by Claude, from the project-lead plan (`research/STRATEGY_2026-12-07.md`, WS1)
and the event-sleeve cards (`research/lit/event_sleeves/grok/cards.md`, INTRA-2 ranked first).
Pushed before any worker is dispatched (PROCESS.md, rule M7). Windows in `configs/holdouts.toml`
`[intra2]`. Sister test: INTRA-1 (`../INTRA-1/README.md`), whose pipeline conventions apply
unless this file says otherwise.

## 0. Why this test, in one paragraph

INTRA-1 asks whether all inputs combined forecast ZN on an ordinary 5-minute grid; its round-1
information coefficient (about 0.02) is real but below break-even (about 0.035). Around scheduled
events the next 30 minutes move 1.3-3.7 yield bp (sd, training window) instead of about 1.0, so
the same coefficient is worth more and the cost is a smaller share. Every single-feature rule on
those minutes failed here (GK-112 fade, GK-112C ride, AUC-1 post leg, FOMC-1 H2), and the
literature says the jump itself is finished within the first minute (Balduzzi, Elton and Green
2001; Fleming and Remolona 1999). INTRA-2 asks one question: does one shrunk forecast, built only
from what is known two minutes after the event, predict the following 15 or 30 minutes well enough
that the trades it takes earn more than the cost? One model, one tuning choice, one holdout. A
"no" says those minutes are efficient with respect to everything the desk holds.

## 1. Definitions

**Events (fixed now).** Event minute e, New York time:
- 08:30 BLS releases in `us_bls_0830` (Employment Situation, CPI, PPI, Import/Export Prices, ECI;
  about 52 a year; no BEA, Census or Labor Department calendar is held, so GDP, retail sales, PCE,
  durable goods and jobless claims are not events and are not excluded days either);
- 13:00 nominal coupon auctions (security type Note or Bond, not TIPS, not FRN, competitive close
  01:00 PM; new issues and reopenings; about 68-84 a year);
- scheduled FOMC statements at the `statement_et` time of `fomc_events` (14:00, 14:15 in 2010-2012,
  12:30 on 2011-2012 SEP days; about 8 a year). Unscheduled meetings are not events.

**Clock.** The reaction window runs from the close of the bar that starts at e-1 to the close of the
bar that starts at e+1 (two minutes, so an auction result released at 13:01-13:02 is inside it).
The decision is at the close of the bar starting at e+1; the fill is at the close of the bar
starting at e+2 (one-minute fill delay, as INTRA-1); the target is the ZN yield change from the
fill to the close of the bar starting at e+2+h, h in {15, 30}. An event whose exit would be after
14:59 is dropped. If two events' holding windows overlap, the later event is skipped (count
reported). Sessions with a ZN roll on the day or a half day are dropped. ZN is the front contract by
volume; yield bp = price return x 1e4 / 6.3 (ZT 1.9, ZF 4.1, ZB 13.5 for features).

**Inputs (fixed now; every value uses bars closed at or before the decision).**
- A. Reaction: ZN, ZT, ZF and ZB yield change over the reaction window; |ZN reaction|; a flag
  that ZT, ZF and ZN moved the same way (all non-zero, same sign) (REL-1's curve agreement); the
  twist ZT minus ZB reaction; ZN volume in the reaction window divided by the median of the same
  measure over the previous 20 events of the same type.
- B. Cross-asset reaction: ES, NQ, CL, GC, 6E and 6J returns over the reaction window, in bp.
- C. Pre-event: ZN yield change from e-30 to e-1 (bar closes) and from the previous 15:00 mark
  (close of the 14:59 bar of the previous session) to e-1; ES return from e-30 to e-1.
- D. State: ZN realised volatility over the 60 minutes before e divided by its median at the same
  time of day over the trailing 20 sessions; the overnight range (18:00 to 08:20) in yield bp.
- E. Event description: type dummies (BLS, auction, FOMC); BLS kind dummies (NFP, CPI, other);
  auction tenor in years (0 if not an auction) and a reopening flag; FOMC SEP and
  press-conference flags; number of earlier events that session; the ZN reaction multiplied by
  each type dummy (three interaction terms).

No input is added, dropped or transformed after this file is pushed, except through a dated
amendment written before the tuning-window result is read.

**Standardisation.** Each input is winsorised at its 1st and 99th percentile and z-scored with the
training window of each fit. The target is divided by its event-type sd in the training window
for fitting (FOMC windows are about three times as volatile as auction windows); the forecast in
yield bp is the scaled forecast times that sd.

**Model.** One ridge regression (sklearn `Ridge`, intercept on) with penalty alpha = c x n_train,
c in {0.001, 0.01, 0.1, 1, 10}; one model per horizon. No tree model: the training window has about
720 events, too few for one. **Baseline M0** (reported, and in gate 5): the same pipeline with the
ZN reaction as the only input (the GK-112C ride, refitted).

**Walk-forward.** Annual, expanding: the forecast for calendar year Y uses a model fitted on all
events from 2010-06-07 to 31 December of Y-1, with c fixed by section 2. First predicted year 2016.

**Trade rule (primary).** At each event, trade sign(forecast) in ZN at USD 3k DV01 for h minutes if
|forecast| is at or above the median of |in-sample fitted forecast| of the model that made it (about
half the events). Cost desk-v1 (two orders at USD 3k DV01; workers receive only the 3k cost).
Secondary rule (reported): trade when |forecast| >= 3 x round trip. Stress (reported): cost x 2,
because spreads are wider in the minutes after an event than the table's average.

## 2. Windows (`[intra2]`)

| Window | Dates | Use |
|---|---|---|
| Training only | 2010-06-07..2015-12-31 | first fit (about 720 events) |
| Tuning | 2016-01-01..2018-12-31 | walk-forward predictions (about 385 events); choose c per horizon by the out-of-sample IC; no gate |
| Holdout A | 2019-01-01..2022-12-31 | one run by Claude: the decision (about 540 events) |
| Holdout B | 2023-01-01..2026-11-20 | one run by Claude, same code, after A: confirms or not |
| Forward | 2026-12-08 onwards | read once after 130 events (about a year) |

Workers receive development data only: the INTRA-1 extract (`data/studies/intra1/`, to
2018-12-31, with the BLS, auction and FOMC calendars) is sufficient and is reused.

### 2a. Prior exposure, stated in full

No forecast that combines these inputs was ever computed. But the event minutes of 2019-2026 were
read by single-rule studies: GK-112 and GK-112C (08:30 first-minute fade and ride; validation
2020-2023, holdout 2024-01..2025-07), AUC-1 (13:00 post leg; validation 2019-01..2024-07) and its
holdout AUC-1b (to 2026-11), FOMC-1 (statement window; validation 2019-2022, holdout 2023-2026-10),
ANN-1 (release days, validation 2019-2023). All of them failed or are thin, and their failures are
known to Claude. None chose an input, the model or c here: the input list is the one named in the
strategy and the Grok card before anything was fitted, and gate 5 below stops the test from passing
on the first-minute ride alone (GK-112C again). Holdout A is fresh for this family, not for these
minutes; the forward window is the only untouched data.

## 3. Statistics

**Primary statistic (per horizon).** Out-of-sample IC: Spearman correlation of forecast and realised
target over all eligible events of the window; standard error by a block bootstrap over calendar
weeks (2000 draws). **Money statistic.** Net P&L per event-day of the primary rule (days with an
eligible event and no trade count as zero), mean and Newey-West t (5 lags).

Also reported (never decide): IC and net by event type and by year; IC of M0 and the difference;
realised mean by forecast quintile; gross and net per trade; trades a year; hit rate; best and
worst day and the mean without the five best days; the stress cost; the secondary rule; the
coefficients of each annual fit; the same frozen pipeline on ZF and ZB (replication); correlation
of event-day P&L with FOMC-1, AUC-1 and OPS-1 days.

## 4. Power, written down now (training window 2010-06..2015 only)

The ZN 30-minute target after the fill has sd 1.73 yield bp over 722 training events (auctions
1.32, BLS 1.74, FOMC 3.68); at 15 minutes 1.35. Holdout A has about 540 events: IC standard error
about 0.043, so the minimum detectable IC (one-sided 5%, 80% power) is about 0.11. Trading the top
half, expected gross per trade is about IC x sd x 1.27, so break-even needs IC about 0.027 and
3 x the round trip about 0.08. About 270 trades with sd about 1.8 bp give a net-per-trade standard
error of about 0.11 bp: the money gate (NW t >= 1.65) needs a net of about 0.18 bp a trade, i.e. an
IC near 0.1. **The test can only see a strong effect: three to five times INTRA-1's coefficient.**
Expected outcome stated now: a reject or an IC that is positive but under t 2 is the most likely
result; holdout B then adds about 520 events for the pooled reading the verdict reports.

## 5. Gates (fixed now, holdout A, primary horizon 30 minutes)

Pass (stage L2, verdict watch) only if all hold:
1. IC > 0 with bootstrap t >= 2.0;
2. mean net per event-day > 0 with NW t >= 1.65;
3. net per trade >= 0.5 x round trip;
4. IC > 0 in at least 3 of the 4 years 2019-2022;
5. the full model's IC exceeds M0's IC on the same events (the edge is not the first-minute ride).
The 15-minute horizon is judged by the same gates with Holm adjustment over the two horizons. Holdout
B is then run once with the same code: it confirms (all five gates, 2023-2026) or the verdict stays
watch with the reason. `validated` needs A, B and 130 forward events with net t >= 2.0 on all three
joined. Reject if gate 1 fails on both horizons; the result then goes to the website as the
efficiency finding for event minutes. If gates 1-4 pass and gate 5 fails, the verdict is reject with
the reason "first-minute ride", and GK-112C's record is updated, not reopened.

## 6. Process

1. Round 1, development only: a Claude agent and Codex build the pipeline independently from this
   file; each reports the tuning-window IC per c, the choice, the M0 comparison and the
   tuning-window money statistics (seen, not evidence). They must agree on the event list (count
   and dates per year) and the input matrix (hash after standardisation, per year).
2. Antigravity reviews both codes for look-ahead, including a corruption test: overwrite every bar
   after the decision with noise and confirm no input changes.
3. Claude writes `HOLDOUT.md` (code commit, c per horizon, data paths), commits it, runs holdout A
   once, writes the result, then holdout B.
4. If INTRA-2 passes, it enters the book as one sleeve; its correlation with FOMC-1 and OPS-1 is
   checked before admission (`research/BOOK_2026-12-07.md` section 2).

## 7. What this test cannot show

The fill at e+3 minutes assumes a normal spread; the stress cost is the only guard against the
wider post-event book. A pass is evidence of a forecast on these events, not on events the desk
does not calendar (GDP, retail sales, claims); adding those needs a new calendar and an amendment
before the tuning result is read.

## Amendments

(none)
