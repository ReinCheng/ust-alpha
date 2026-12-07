# L0 batch 12 (2026-12-07): intraday trades on clocks where the move is large

Owner, 2026-12-07: "intraday charts, a few minutes; brainstorm properly; we must find something; then
aggregate many good ones." Written before any conditional statistic of these cards is computed.

## Why these cards (what batch 11 taught)

Batch 11 closed every minute-scale price edge we could build: each real gross edge is about a tenth of
an order's cost per trade and is used up within about a minute, and netting many of them does not help
(AGG-1: components nearly uncorrelated, net t -9.7). The way out is not a better forecaster of ordinary
minutes but **fewer trades held over a window where the expected move per trade is large**: at least
3x the round trip, about 0.2 bp for one leg and 0.4 bp for a two-leg curve trade at desk-v1. That
means clocks where the market is thin or forced (reopening after a closure, the day before one), a
supply event whose price concession is documented (coupon auctions, traded relative to a neighbour so
the market's own move is hedged out), and the minutes after a data release, when the curve moves most
and the known curve-reversion edge (CRV-1, gross about half the two-leg cost on ordinary minutes) may
be large enough to pay. Every clock here was checked against the registry: auction pressure was tested
outright (AUC-1, AUC-2), release continuation outright (GK-112C), curve reversion unconditionally
(CRV-1), the overnight order-imbalance reversal (ONI-1); none of the four cards below was.

## Rules for every screen (fixed now)

- Data: the existing extract `data/studies/l0b11/` (development sessions 2010-06-07..2018-12-31; built
  for batch 11 with `scripts/l0_extract.py`; 1-minute front-contract bars for ZT ZF ZN TN ZB UB,
  `rolls.parquet`, `desk_cost.toml`, `calendars/coupon_auctions_to_2018.csv`,
  `calendars/us_bls_0830.csv`). TN rows before 2016-01-11 are dropped. No new data.
- New York time; a bar is known at its close; entries at the close of the bar named in the card (always
  at least one minute after the deciding bar); P&L in yield bp per USD 3k DV01 with the duration proxies
  of `src/ustalpha/ta/engine.py` plus ZT 1.9 (the engine has no ZT; fixed here before dispatch); a curve trade sizes each leg at USD 3k DV01. A session with a missing
  entry or exit bar is skipped and counted.
- Costs: `desk-v1` per order at USD 3k DV01 (two orders per leg per trade). Stress: one tick of each
  traded leg plus USD 2.50 per contract per round trip.
- **Pass to L1** (PROCESS section 1): H1 net NW t >= 2.0 (5 lags, one observation per trade), the sign
  in at least 2 of 3 sub-periods (2010-12, 2013-15, 2016-18) and positive in 2016-18, mean gross >= 3x
  the desk round trip of what is traded, validation MDE at most the development mean. Gross beside net,
  per year and per sub-period, PROCESS 2c concentration (top 5 trades' share of net, without the best
  year), and the impulse path of the mean in 15-minute steps from entry to exit.
- Every evaluated variant goes to the screener's `trials.jsonl` (ids `CARD/H1/zn` style, three
  segments, no dashes in the hypothesis part; sample `development`; cost_id `desk-v1`; run
  `decisions.check_all()` before handing over). H1 decides; secondaries carry Holm inside the card.

## Card J1: GAP-1, the reopening gap after a market closure fades in New York hours

- **Mechanism.** After a weekend or a holiday, the first hours trade in Asia and Europe with fewer US
  balance sheets present; a move made then by a few participants may be partly undone when the New York
  cash market opens. Prior on sign: fade, held weakly (the overnight move also carries news).
- **Event.** A session s whose previous weekday had no ZN bars between 08:20 and 15:00 (Mondays and the
  first session after a holiday). Gap g(s) = ZN yield change from the close of the previous session's
  15:00 bar (its last bar if earlier) to the close of s's 08:20 bar.
- **H1.** On ZN, when |g(s)| is at least the median |g| of the 250 previous sessions of every kind
  (strictly before s), hold -sign(g) (fade) from the close of the 08:21 bar to the close of the 11:00
  bar.
- **Secondaries (Holm, 5).** (a) The same rule on every other session (the ordinary overnight move,
  control: is a closure special?); (b) ZF, (c) ZB, (d) exit at 15:00, (e) no size filter.
- **Power.** About 470 closure sessions in development, about 235 after the filter; a ZN 08:21-11:00
  standard deviation near 3 bp gives an MDE near 0.55 bp (80 percent, two-sided 5 percent).

## Card J2: HOL-1, the session before a closure

- **Mechanism.** Pre-holiday premium (equities: Ariel 1990) and dealers unwilling to carry shorts over a
  closure; on a shortened session the close comes early and flows bunch.
- **Event.** A session s whose next weekday has no ZN bars between 08:20 and 15:00 (a full closure), or
  whose last ZN bar is before 15:00 (an early close; the list is derived from the bars and printed).
- **H1.** Long ZN from the close of the 08:21 bar to the close of the session's last bar at or before
  15:00.
- **Secondaries (Holm, 3).** (a) Early-close sessions only, (b) full-closure eves only, (c) ZB.
- **Power.** About 85 events; with a standard deviation near 4 bp the MDE is near 1.2 bp. Only a large
  effect can pass; it is a cheap check, reported either way.

## Card J3: AUCRV-1, the auctioned tenor against its neighbour after the 13:00 result

- **Mechanism.** Dealers buy the new supply at a concession and resell it over the next hours (Lou, Yan
  and Zhang 2013, RFS: cheapening before, recovery after). AUC-1 tested the outright price, which is
  mostly the whole market's move; against a neighbour the market's move is hedged out, so the
  concession is a larger share of what is left.
- **Event.** Coupon auctions in `coupon_auctions_to_2018.csv` with security_term 2-Year, 5-Year,
  10-Year or 30-Year, not TIPS, not FRN, closing at 01:00 PM (reopenings included). Auctioned future A
  and hedge H: 2y ZT against ZF; 5y ZF against ZN; 10y ZN against ZF; 30y ZB against ZN.
- **H1.** Long A, short H (each leg USD 3k DV01) from the close of the 13:01 bar to the close of the
  15:00 bar.
- **Secondaries (Holm, 4).** (a) Short A, long H from the close of the 10:00 bar to the close of the
  12:59 bar (the concession going in); (b) H1 held to 10:00 next session; (c) 10y and 30y only; (d) TN
  as A for the 10y after 2016-01-11.
- **Power.** About 400 auctions; a relative standard deviation near 1 bp over two hours gives an MDE
  near 0.14 bp. The pass bar is the two-leg cost (gross at least 3x the two-leg round trip).

## Card J4: EVCRV-1, fading the curve's first five minutes after an 08:30 release

- **Mechanism.** On a data surprise the front end reprices first; long yields follow with a delay
  (Brooks, Katz and Lustig 2018, NBER w25127, for FOMC surprises). So the 2s10s move of the first
  minutes over-states the final curve move and partly reverses. CRV-1 found curve reversion on ordinary
  minutes worth about half the two-leg cost; after a release the curve moves several times more, so the
  same reversion may pay.
- **Event.** Every release date in `us_bls_0830.csv` (one event per date). Curve change
  c5 = (ZN yield change) - (ZT yield change) from the close of the 08:29 bar to the close of the 08:35
  bar.
- **H1.** When |c5| is at least the median |c5| of the 40 previous events (strictly before), hold the
  curve trade that profits if c5 reverses (flattener if c5 > 0: long ZN, short ZT, each USD 3k DV01)
  from the close of the 08:36 bar to the close of the 10:00 bar.
- **Secondaries (Holm, 4).** (a) Exit at 11:30; (b) ZF against ZB (5s30s); (c) no size filter;
  (d) NFP and CPI only.
- **Power.** About 470 release dates, about 235 after the filter; a curve standard deviation near
  1.5 bp over the window gives an MDE near 0.28 bp, under the 0.4 bp pass bar.

## Who screens what

| cards | screener | output |
|---|---|---|
| J1 GAP-1, J2 HOL-1 | Claude agent | `L0/claude/b12/` |
| J3 AUCRV-1, J4 EVCRV-1 | Codex | `L0/codex/b12/` |

A card that passes gets an independent second screen from this text alone before its L1
pre-registration. A card that fails is closed at L0 and reported with its gross, as batch 11 was.

## Results

### J1 GAP-1 and J2 HOL-1 (Claude agent, 2026-12-07): both stop at L0

`claude/b12/REPORT.md`. GAP-1 H1 (ZN, 204 trades): gross +0.065 bp (1.2x the round trip), net +0.010,
net t 0.07; the gap's size and sign predict nothing (slope t -0.16) and ordinary sessions do no worse
(control net t -0.80). HOL-1 H1 (86 trades): gross +0.101 (1.9x), net t 0.13; the early-close subset's
+0.62 bp comes from four sessions (two Good Friday payroll mornings, the Sandy close, Memorial Day
2018), and full-closure eves lose (-0.73). No secondary survives Holm. Exploratory only, found by
looking: ZN rallies on closure-session mornings whatever the gap (-0.44 bp in yield, t -3.65), decaying
to -0.13 (t -0.8) in 2016-18; not a card.

### J3 AUCRV-1 and J4 EVCRV-1 (Codex, 2026-12-07): both stop at L0 as screened

`codex/b12/REPORT.md`. **AUCRV-1** H1 (263 auctions): gross +0.068 bp (0.80x the two-leg round
trip), net -0.018, net t -0.40; positive in one sub-period of three. Dead: the post-auction rebound
against a neighbour is smaller than the two-leg cost. The exact `security_term` filter kept 11
reopenings and dropped 136 reopenings labelled by remaining term (the card meant to include them);
with gross at 0.8x the cost this does not change the verdict, and no round 2 is earned. The 5-year
slice (+0.24 gross, t 2.14) is a post-hoc slice, not a card.

**EVCRV-1** H1 (2s10s): 45 trades, gross +0.392 bp (4.3x), net +0.302, net t 1.61, positive in all
three sub-periods; fails on t and validation MDE (0.80). The trade count is the problem, not the
sign: Codex read "the median |c5| of the 40 previous events" as needing 40 complete events, so each of
26 missing ZT 08:35 bars voided the next 40 thresholds (281 events lost). Without the size filter (Sc,
382 trades) gross is +0.183 (gross t 2.74), net +0.092 (t 1.39): the reversal is there before costs;
the filter exists to keep the larger moves where it pays.

## Amendment 1 (2026-12-07, after the J4 result above, before any amended run)

J4's threshold is read as **the median |c5| of the 40 previous release dates that have a defined,
non-zero c5** (strictly before the event), the same reading the Claude screen used for J1's
250-session median. Nothing else changes (event set, clocks, legs, costs, pass rule, secondaries).
Because this reading is fixed after seeing the strict-reading result, the strict result stays on
record, and the amended H1 counts toward L1 only if (1) it passes the batch rule on development and
(2) an independent second screen from this text (Antigravity) reproduces it within rounding. The
amended run is logged as `EVCRV-1/H1a/2s10s` and its secondaries as `EVCRV-1/Sxa/...`.

### J4 EVCRV-1 under Amendment 1 (Claude agent in Codex's code; Codex out of quota): stops at L0

`codex/b12/REPORT.md`, section "Amendment 1 run". Admitting the events the strict reading lost (45 to
172 trades) halves the gross: +0.209 bp (2.3x the two-leg round trip, gross t 2.28), net +0.119
(t 1.30); 2016-18 net -0.083. Every gate fails (t, 2016-18 sign, 3x gross, MDE 0.36). The strict
4.3x came from the years in which ZT's 08:35 bar happened to be complete. NFP and CPI only: gross
+0.376 (4.2x), net t 1.75, Holm p 0.16, stress net -0.29. The first-five-minute curve move after a
release does partly reverse before costs, but on our development data it does not pay two legs at desk
cost, and it faded by 2016-18. Batch 12 ends with no card passing; the Antigravity second screen of
J4 is reported when it finishes, as a reproduction check.

### J4 EVCRV-1 second screen (Antigravity, independent code from this text): reproduces

`agy/evcrv1/REPORT.md`. Amended H1: 172 trades, gross +0.2095 bp (2.32x), net +0.1193, net t 1.30,
2016-18 net -0.083: identical to the Claude-agent run on Codex's code to four decimals. The fail is
confirmed by two implementations. Rows recorded with run_id `gemini-r0-20261207`.
