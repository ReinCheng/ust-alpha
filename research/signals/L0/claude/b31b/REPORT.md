# L0 batch 31, screener B (Claude, run `claude-r1-20261208`): SETREV-1, CLOSE16-1, LDNFIX-1, SWEEP-1

Second independent implementation, written from `batch_2026-12-08_b31_clocks.md` and CARDS.md
ranks 1, 2, 4 and 6 only (screener A's folder was not read). Script `run_b31b.py`, tests
`test_run_b31b.py`, aggregates in `results.json`, trial rows in `trials.jsonl`. Aggregates only: no
price level, no trade ledger, no cost parameter.

## Rulings (written 2026-12-08 before any return was computed)

1. **Price at T.** P(T) is the close of the last 1-second bar with volume of the session's front
   contract whose start is strictly before T, in the same session (the batch's common clock rule,
   applied literally to every named time). So "the last trade at or before 14:59:59" uses bars
   starting up to 14:59:58 (same for 15:59:59), and "the last trade of the bar ending 15:00:30" is
   P(15:00:30). A session with no such bar for a needed time is skipped for that arm.
2. **Contract.** The front contract is `front_id` of `rolls_volume.parquet` for the session (set
   from the prior session's volume, so causal). Every price of a trade comes from one session and
   one contract, so no trade crosses a roll; roll-switch sessions are kept. Sessions without a roll
   row (2010-06-07) are skipped.
3. **Units.** P&L in bp of yield per USD 3k DV01 = position x (P_exit / P_entry - 1) x 1e4 / D with
   the REL-1 duration proxies ZN 6.3, ZF 4.5, ZB 15, UB 22, and TN 8.0 (TN is not in REL-1;
   ruling). The signal s is the same bp transform of the signal window, so z is unit-free.
4. **z-score.** sd = sample standard deviation (ddof 1) of s over the previous 60 eligible sessions
   of the same root where s is defined, today excluded; exactly 60 are required, so the first 60
   eligible sessions of each root give no signal. Eligible = passes the arm's H1 exclusions.
   Information arms on excluded days (month-end alone) use the H1 history.
5. **Common exclusions** (every card): (a) scheduled FOMC days (`fomc_events.csv`, scheduled = 1);
   (b) early closes: the SIFMA rule list (Thursday before Good Friday, Friday before Memorial Day,
   the last weekday before 4 July that is not a holiday, the Friday after Thanksgiving, the last
   business day before 25 December, 31 December or the last weekday before it), which reproduces
   the 2018-2024 list in `ustalpha.cashrv.windows` exactly, united with sessions whose last ZN front
   bar starts before 16:30 New York; (c) full-closure eves: a session whose next weekday is a US
   federal holiday (pandas `USFederalHolidayCalendar`, which includes Columbus and Veterans Day),
   Good Friday, or a weekday without a ZN session (no front bar 08:20-15:00); (d) sessions that fall
   on those bond-market closures while CME traded (no cash benchmark that day; ruling); (e) the
   data-quality days of `configs/data_quality.csv` for all roots: 2014-10-03 (exclude) and the
   vendor-gap flags 2020-02-27, 2020-02-28, 2020-06-30.
6. **Month-end.** SETREV-1 H1 excludes E-3..E (the last four sessions of each month on the ZN
   session calendar), following CARDS section 0 ("excluded from H1 and reported apart") and the
   card's report item "month-end days (E-3..E) alone", which is reported as an information arm.
   CLOSE16-1 and LDNFIX-1 exclude the last two sessions of each month and the first session of the
   next, as written; CLOSE16-1's month-end arm is those days alone.
7. **Operations.** A Fed Treasury operation is any row of `fed_tsy_ops.csv` except agency debt.
   CLOSE16-1 excludes days with a Fed Treasury operation or a Treasury buyback (`tsy_buybacks.csv`)
   closing after 15:30 New York. LDNFIX-1 excludes days with a Fed Treasury operation closing within
   10 minutes of L (|close - L| <= 10 min), coupon auction announcement days (`announcement_date` of
   every non-bill row of `auctions.parquet`: notes, bonds, TIPS, FRNs), and every buyback operation
   date on or after 2024-05-01.
8. **London clock.** L = 16:00 Europe/London on the session date, in New York time (11:00, or 12:00
   in the mismatch weeks). "z on the same clock" = the previous 60 eligible sessions' s, each at its
   own London clock. S2 (falsification) on mismatch sessions only: H1 at the true clock (12:00)
   against the same rule at 11:00 New York, whose z uses the previous 60 eligible sessions' s at
   11:00 New York.
9. **SETREV-1 S2.** m = bp change from the previous session's P(15:00:00) of today's front contract
   (the 15:00 last trade as the settlement proxy) to today's P(14:55:00). OLS s = a + b m over the
   previous 250 eligible sessions where both are defined (exactly 250 required); e = today's
   residual under that fit; z = e / sd of the previous 60 eligible sessions' residuals under the same
   fit; position -sign(e). No m (contract not traded before 15:00 the previous session): skipped.
10. **Spread report arms** (SETREV-1 UB-ZB and TN-ZN): s = s_UB - s_ZB (s_TN - s_ZN) in bp, z over
    the previous 60 eligible sessions where both legs are defined, position -sign(s) on long UB /
    short ZB (long TN / short ZN), each leg USD 3k DV01, P&L = r_long - r_short in bp, four orders.
    TN only from 2016-01-12 (`data_quality.csv`: the older TN code is another contract).
11. **Option-expiry Fridays.** Per month, the last Friday (a ZN session) that is at least two ZN
    sessions before the month's last session (the CME rule for monthly Treasury options). Report
    arm = H1 trades on those days.
12. **CLOSE16-1 S1.** ES front contract (`rolls_volume`), 1-minute bars: s_ES = change from P(15:50)
    to P(16:00) (close of the last 1-minute bar with volume starting before T, so the 15:59 bar is
    used), z over the previous 60 CLOSE16-eligible sessions with s_ES defined; H1's trade is taken
    only when |z_ES| >= 2, either sign.
13. **SWEEP-1.** Price change of second t = close of bar t minus the close of the previous traded
    bar of the same session and contract; event if |change| >= 2 ticks (ZN 1/64, ZF 1/128) and
    volume >= the 99.9th percentile (numpy linear) of the volumes of all traded bars of the front
    contract in the same New York clock hour over the previous 20 sessions in the tape (any session;
    20 sessions and at least 1,000 pooled bars required). Excluded event times (t = bar start,
    |t - clock| <= 5 min): 08:30 and 10:00 on every session (blanket: claims, retail sales, ISM,
    sentiment and other 08:30 and 10:00 releases are not all in `us_bls_0830.csv`); the comp close
    time on each auction day of `treasury_auctions_notes_bonds.csv`; unscheduled FOMC statements at
    their time (scheduled FOMC days are out whole); every operation close in `data/ops/`
    (`fed_tsy_ops`, `fed_ambs_ops`, `tsy_buybacks`); also t in [14:55, 15:05] and t in [18:00,
    18:05]. Then "first event per 30 minutes": an event is kept only if no kept event of the same
    root started in the previous 1,800 s (excluded events do not block). Entry P(t + 6 s) = the
    last trade at or before the end of second t + 5; S2 entry P(t + 61 s); exit P(t + 600 s), same
    session. The common session exclusions apply.
14. **Costs.** `desk-v1` order cost at USD 3k DV01 of the traded root through
    `ustalpha.eval.desk_cost`: two orders per outright trade, four per spread. Stress (replaces
    desk-v1): per order one tick of the contract in yield bp at the entry price plus USD 1.25 per
    contract (contract DV01 = price x 1,000 x D x 1e-4), i.e. one tick per side.
15. **Statistics.** Daily series = net P&L summed per session over every ZN session of the window
    (zero on no-trade days); SE = max(iid, Newey-West Bartlett lag 10, lag 21); t = mean / SE.
    Per-trade iid t beside it. Sub-periods 2010-12, 2013-15, 2016-18. Validation MDE = 2.0 x the
    development per-trade net sd / sqrt(development trades x 4 / 8.57 development years). Top-5
    share = the five best trades' share of the window's net sum.
16. **L0 gate** (development, H1): at least 100 trades (batch rule), NW t >= 2.0, net > 0 in at
    least 2 of 3 sub-periods, gross >= 3x the round trip, validation MDE <= development net mean.
17. **Book admission** (batch 16 plus batch 31), H1: net > 0 in development and validation;
    development NW t >= 1.0; net without the five best sessions > 0 in each window; no calendar
    year above 40% (development) or 60% (validation) of the window's net (fails when net <= 0);
    |daily correlation with the EOM-1 proxy| < 0.3 on development and validation together; and
    recent net > 0. The three clock cards are one family: at most one may enter a book.
18. **EOM-1 proxy.** Long ZN one unit from P(15:00) of E-3 to P(15:00) of E, booked daily (the
    returns of E-2, E-1 and E, each on that day's front contract against the same contract's
    previous-session 15:00 price; missing price = zero that day), gross. Correlations are between
    daily net series of the cards and this gross proxy over all ZN sessions of the window.
19. **Seal.** Only partitions `year <= 2024` are opened, rows are filtered to session_date <=
    2024-12-31 before conversion, calendars are cut at 2024-12-31, and the run asserts that the
    latest session loaded is before 2025-01-01.

20. **Added before any return, after the first run attempts stopped on errors:** (a) the l0b30
    copy of the desk table has no UB or TN row, so UB and TN costs come from the private desk-v1
    table through `desk_cost.load()`; the script checks that both copies agree on the roots they
    share; (b) the TN partitions 2013-2015 do not exist, so TN is read from 2016 only (ruling 10
    already starts TN on 2016-01-12); (c) 71 rows of `fed_ambs_ops.csv` have no close time and
    cannot define a SWEEP-1 news window; they are skipped.

## Results

Run on 3,753 ZN sessions 2010-06-08..2024-12-31 (latest session loaded 2024-12-31; seal held).
Common exclusions remove 420 sessions (116 FOMC, 194 early closes, 167 closure eves, 118 on
bond-market closures, 3 data-quality; overlapping). Net is at desk-v1, USD 3k DV01 per order; t is
the daily NW t with the floored SE; "iid t" is per trade.

### H1 per window

| card | window | trades | gross bp | net bp | NW t | iid t | 1-tick stress net bp |
|---|---|---:|---:|---:|---:|---:|---:|
| SETREV-1 | development | 76 | +0.036 | -0.018 | -0.28 | -0.27 | -0.39 |
| SETREV-1 | validation | 49 | -0.161 | -0.215 | -1.84 | -1.88 | -0.58 |
| SETREV-1 | recent | 23 | +0.245 | +0.191 | 1.13 | 1.38 | -0.24 |
| CLOSE16-1 | development | 88 | -0.055 | -0.109 | -1.24 | -1.26 | -0.48 |
| CLOSE16-1 | validation | 52 | -0.028 | -0.083 | -0.54 | -0.54 | -0.44 |
| CLOSE16-1 | recent | 18 | -0.258 | -0.312 | -1.91 | -2.07 | -0.74 |
| LDNFIX-1 | development | 51 | +0.067 | +0.012 | 0.08 | 0.09 | -0.36 |
| LDNFIX-1 | validation | 42 | +0.187 | +0.132 | 0.60 | 0.65 | -0.23 |
| LDNFIX-1 | recent | 13 | -0.091 | -0.145 | -0.32 | -0.35 | -0.57 |
| SWEEP-1 | development | 3,341 | +0.062 | +0.007 | 0.62 | 0.62 | -0.36 |
| SWEEP-1 | validation | 1,852 | +0.008 | -0.046 | -2.39 | -2.39 | -0.42 |
| SWEEP-1 | recent | 890 | +0.037 | -0.017 | -0.53 | -0.55 | -0.44 |

Under the one-tick-per-side stress every H1 loses in every window.

### L0 gate (development) and book admission

| card | dev trades >= 100 | NW t >= 2 | 2 of 3 sub-periods | gross >= 3x RT | val MDE <= dev net | L0 | book candidate |
|---|---|---|---|---|---|---|---|
| SETREV-1 | no (76) | no | no (1 of 3) | no (0.7x) | no (MDE 0.19 bp) | fail | no |
| CLOSE16-1 | no (88) | no | no (1 of 3) | no (< 0) | no (MDE 0.25 bp) | fail | no |
| LDNFIX-1 | no (51) | no | yes (2 of 3) | no (1.2x) | no (MDE 0.41 bp) | fail | no |
| SWEEP-1 | yes | no | no (1 of 3) | no (1.1x) | no (MDE 0.035 bp) | fail | no |

Book admission: SETREV-1 fails on development and validation net (only its recent net is positive,
+0.19 bp on 23 trades, 94% of it from 2023); CLOSE16-1 fails every return check; LDNFIX-1 has
positive development and validation net but development t 0.08, net without the five best sessions
negative in both windows and a negative recent window; SWEEP-1 is negative in validation (t -2.39)
and recent. Every |correlation| with the EOM-1 proxy is below 0.07, so the correlation check is
never what fails. No card is a book candidate; the family rule is moot.

### Secondaries and report arms (development net bp, NW t; validation; recent)

- SETREV-1 S1 UB: -0.085 (t -1.40); -0.177 (-1.93); -0.219 (-2.13). S2 residual on the day's move:
  -0.067 (-1.12); -0.207 (-2.12); +0.276 (0.92). Holm (dev) p 0.33 for both.
- SETREV-1 exits: 15:05 +0.017 (0.33) dev but -0.172 (-1.99) val; 15:30 -0.248 (-2.31) dev; 16:00
  -0.364 (-2.03) dev. After 15:15 ZN keeps moving with the 14:55-15:00 push in development (the
  continuation SEAS-1's Gemini run saw), not against it. Latency 5 s: -0.006 dev, -0.158 val;
  60 s: -0.037 dev, -0.209 val. Month-end E-3..E alone: -0.135 (37 trades), -0.320 (16), -0.277 (3).
  Option-expiry Fridays: 2 development trades only (most expiries fall inside E-3..E, which H1
  excludes). UB-ZB spread: gross +0.014, net -0.063 (t -3.03) dev, +0.156 val; TN-ZN (from 2016):
  -0.052 dev, -0.128 val.
- CLOSE16-1 S1 (ES also moved |z| >= 2): 13, 10 and 3 trades; +0.160 dev, -0.225 val. S2 UB:
  -0.000 (t -0.00) dev, +0.211 (0.83) val, +0.211 (1.11) recent. Holm p 1.0. Month-end days alone:
  -0.204 (12), -0.426 (18), -0.619 (8). Exit 16:15: -0.091 dev; exit 16:59: -0.026 dev. No Fed or
  buyback operation closed after 15:30 on any session, so that exclusion removed nothing.
- LDNFIX-1 S1 ZF: +0.269 (t 1.82, iid t 1.96, 43 trades) dev, -0.068 val, -0.335 recent; Holm p
  0.21. S2 falsification (mismatch sessions, 242 in all): the true London clock at 12:00 gives 4, 7
  and 3 trades, all with negative net; the 11:00 placebo 1 and 6 trades. Too few to read either way.
  LDNFIX-1 has no development trade in 2010, 2012 or 2013: Fed Treasury operations closing within 10
  minutes of 11:00 remove 863 sessions, most of them in 2010-2014.
- SWEEP-1: raw ZN events 10,294; 9,329 after session exclusions; 7,537 after the news windows; 6,083
  after the 30-minute rule (ZF: 10,821 / 9,822 / 8,304 / 6,516). S2 entry at t + 60 s: gross falls
  from +0.062 to +0.036 bp in development (net -0.018, t -1.64), and is negative after cost in every
  window. S1 ZF: -0.013 (t -1.05) dev, -0.038 val, -0.004 recent. Holm p 0.20 and 0.30. The
  one-second sweep is partly given back within ten minutes (gross +0.06 bp, about 1.1x the round
  trip), but not enough to pay the desk cost, and the give-back is gone after 2014.

### Long and short, concentration, years (H1, development)

- SETREV-1: long 42 trades +0.038, short 34 trades -0.087; hit rate 43%; positive in 4 of 9 years.
- CLOSE16-1: long 43 +0.004, short 45 -0.217; positive in 2011-2013 only.
- LDNFIX-1: long 20 -0.009, short 31 +0.026; the five best trades are 15x the (tiny) net sum.
- SWEEP-1: long 1,599 +0.018, short 1,742 -0.002; positive 2010-2014 and 2018, negative 2015-2017;
  the five best trades are 92% of the development net sum.

### Correlations of daily H1 net (development / validation / recent)

| pair | dev | val | recent |
|---|---:|---:|---:|
| SETREV-1 ~ CLOSE16-1 | -0.04 | +0.02 | -0.01 |
| SETREV-1 ~ LDNFIX-1 | -0.10 | +0.06 | -0.22 |
| CLOSE16-1 ~ LDNFIX-1 | +0.15 | -0.02 | -0.18 |
| SETREV-1 ~ EOM-1 proxy | +0.00 | +0.00 | -0.00 |
| CLOSE16-1 ~ EOM-1 proxy | +0.01 | +0.01 | +0.00 |
| LDNFIX-1 ~ EOM-1 proxy | +0.00 | +0.01 | -0.03 |
| SWEEP-1 ~ EOM-1 proxy | -0.05 | -0.06 | -0.05 |

The EOM-1 proxy (positive control) earns a mean of +0.13 bp a session over all development sessions
(about 0.9 bp on each booked month-end day), +0.13 in validation and +0.06 in recent.

## Verdict

All four cards stop at L0 and none is a book candidate. The 14:55-15:00, 15:55-16:00 and London
16:00 pushes are not given back after the clock at a size that pays the desk cost; after 15:00 the
push tends to continue, not revert. One-second sweeps revert by about one tick's worth on average in
2010-2014 and not after, below the desk round trip. The three clock cards are uncorrelated with each
other (|r| <= 0.22) and with EOM-1, so the family rule never binds. SETREV-1, CLOSE16-1 and
LDNFIX-1 have fewer than 100 development trades and are underpowered by the batch rule; their
validation MDE (0.19-0.41 bp) is above any development mean seen.
