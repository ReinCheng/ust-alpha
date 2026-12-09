# L0 batch 37 screen A (Claude): NBTIME-1, ROLLPRES-1, OISHOCK-1, OIACC-1, XRUN8-1, TDM10-1

Binding: `research/signals/L0/batch_2026-12-08_b37_unconv_daily.md` (its frozen specifics win), the
source sections it names in `research/ideas/unconventional_2026-12-08/` (`chinese_sources.md` A2-A5,
`tradingview_scripts.md` section 5, `forums_newsletters.md` M3), and the common rules of batches 36
and 31. Run id `claude-r0-20261208`, cost `desk-v1` at USD 3k DV01 per order. Code `run_b37a.py`
(sha256 in `trials.jsonl`), tests `test_run_b37a.py`, every number in `results.json`. Nothing dated
2025-01-01 or later is read. Written without reading screen B's folder.

## Rulings (written before any return was computed)

Before writing these I read the batch files, the source sections, PROCESS, batch 16, the FedInvest
data report, the library code (`ustalpha.screen`, `ustalpha.data.basis`, `ustalpha.cashrv`) and the
code and rulings of earlier screens (batch 19 main, 24b, 34a, 35a) for conventions only. Data checks
done before the rulings looked at coverage and timing only (row counts, OI publication lags, tick
sizes, roll-table dates), never at a price change.

### Common

1. **Windows.** Development 2010-06-07..2018-12-31 (NBTIME-1: 2011-07-01..2018-12-31), validation
   2019-01-01..2022-12-31, recent 2023-01-01..2024-12-31, all computed in one run and reported apart.
   Each window is simulated from flat to flat: entries are sessions inside the window, inputs may
   come from before it (lookback), and any open position is closed at the settlement of the window's
   last session (exit order charged). Every reader filters on its date column before 2025-01-01
   (partition year and row date), and a test asserts the latest date loaded is before 2025-01-01.
2. **Sessions.** A session is a weekday CME trade date on which the ZN contracts carry a settlement in
   `ref/v1/daily_stats` (2010-06-07..2024-12-31). "FND-k" is the k-th session before the first
   notice day (`ustalpha.studies.roll2.first_notice_day`); if FND is not a session, it is the first
   session after it and FND-k counts back from there.
3. **Traded contract.** On session t the traded contract C(t) of a root is the nearest quarterly
   contract whose FND-3 session is after t (so from FND-3 onward the next contract is traded). The
   `rolls_volume` front is not used: it switches on or after FND, later than the FND-3 exit rule.
   A position stays in the contract it was opened in; it is closed at the earlier of its scheduled
   exit and that contract's FND-3 settlement ("exit at FND-3 if the hold would cross"); the rest of
   the hold is not re-entered in the next contract. Every signal input that is a price path of one
   contract (net basis, settlements, high/low) is read on the traded contract's own history, so no
   input series splices two contracts.
4. **P&L.** Mark to settlement (`settle_px` of `daily_stats`) each session. The P&L of +1 unit (USD
   3k DV01) held from t-1 to t in contract c is (S_c(t) - S_c(t-1)) x 100 / dv01_bp(t-1), with
   dv01_bp the root's RISK-1 conversion (`ustalpha.risk.dv01.futures_dv01_bp_series`, GSW curve
   dated before the session; the harness's default), in yield bp per USD 3k DV01. Missing
   settlement on a held day: the return is carried into the next session with a settlement.
5. **Costs.** desk-v1 per order through `ustalpha.eval.desk_cost` at USD 3k DV01
   (`order_cost_bp(DECISION_K)`), proportional to units traded; never printed or written. Stress:
   desk-v1 plus one tick per order side (tick from `instruments.parquet` by symbol and date,
   converted with the same dv01). desk-v2: reported only if `UST_DESK_V2_BP` is set; it is not set
   in this run, so no desk-v2 figure exists.
6. **Holds and re-triggers (all cards except NBTIME-1).** A trigger opens one unit for N sessions.
   A trigger in the same direction while a position is open in the same contract extends the exit to
   N sessions after the newer trigger (no new orders); a trigger in the other direction closes and
   reverses (batch 16 harness convention: the target is set for N sessions). An event is a trade:
   the maximal run of a same-sign position in one root and contract. Triggers are counted too.
7. **Statistics.** Events are assigned to the window of their entry. Per event: gross, net (net =
   gross - own entry and exit orders), event t = mean / (sd / sqrt(n)). Daily ledger: the sum over
   the arm's roots of each session's net, zero on flat sessions, over every session of the window;
   floored daily t = mean / max(iid SE, NW10 SE, NW21 SE) (Bartlett). By year: events, net per
   event and the year's share of the window's net. Top-5 share: the sum of the five best events'
   net over the window's total net. Gross/round-trip: mean gross per event over the mean round trip
   per event at desk-v1.
8. **Gates.** L0 (PROCESS 1, development only): H1 floored daily t >= 2.0; daily-net sign positive in
   at least 2 of the 3 sub-periods 2010-06..2012, 2013-15, 2016-18 (NBTIME-1: 2011-07..2012); gross
   >= 3x the round trip; validation MDE = 2.0 x sd(event net, development) / sqrt(expected validation
   events, scaled by window length) <= development mean net per event. Under 100 development events
   is underpowered: such a card cannot pass L0 and is marked so. Holm: two-sided normal p of each
   arm's development floored daily t, adjusted over the card's arms. Book admission (batch 16) on
   development and validation: net > 0 in both; development floored t >= 1.0; mean daily net
   without the five best days > 0 in each; no calendar year above 40% of development net or 60% of
   validation net; |daily correlation with the EOM-1 proxy| < 0.3; plus recent net > 0 (batch 31).
   H1 alone decides a card; secondaries are reported.
9. **EOM-1 proxy.** Long ZN C(t) from the settlement of E-3 to the settlement of E (E = last session
   of the month) on this ledger, desk-v1; correlation with the arm's daily net over the window.
10. **Timing diagnostic.** Where a card trades at the same settlement its signal reads (ROLLPRES-1,
   XRUN8-1), a one-session-delay variant (entry at the next settlement, same exit date rule) is
   reported, never decisive.

### NBTIME-1

11. **Net basis.** For each of ZT, ZF, ZN and ZB and for both the front and the next contract, the
   CTD net basis is built with `ustalpha.data.basis.build_panel` (the LBASIS-1 library: deliverable
   basket from the security master with `eligible_from`, CME conversion factors, cash settlement T+1
   on the Fedwire calendar, coupon income and ACT/360 financing to the last delivery day; CTD = the
   highest implied repo; net basis = gross basis - carry) from FedInvest END OF DAY clean prices of
   day x and the contract's settlement of day x. Financing is SOFR from 2018-04-02 and EFFR before
   (batch 19 main ruling 7), as of its publication. NB is in 32nds (points x 32).
12. **Timing.** NB(x) is usable at the 15:00 decision of session d only if its `available_at` (the
   later of the FedInvest EOD release, 13:00 New York on the next FedInvest date, and the stored
   settlement's receipt time) is at or before 15:00 New York on d. On d, the 20 latest usable NB(x)
   with x < d of contract C(d) give MA5 and MA20; s = sign(MA5 - MA20) (0 means no tranche).
13. **Exclusions.** No tranche on sessions from FND-10 of C(d) onward (until C switches), on
   CTD-switch days (the CTD of the latest usable NB differs from the CTD of the one before it), or
   when fewer than 20 usable NB exist.
14. **Tranches.** Each eligible session opens a tranche of 0.2 units (H1 direction -s, S1 +s), in
   C(d), entered at d's settlement and closed at the settlement 5 sessions later (or FND-3). The
   decision ledger nets the tranches: orders are charged on the change of the summed position in
   each contract at each settlement (the harness convention). Events are tranches, normalised to one
   unit (USD 3k DV01); per-event net charges a tranche its own two orders (conservative); the netted
   book's cost per event is also reported. Event t and the MDE use n / 5 effective events (five
   overlapping tranches).
15. **S2 strip.** H1 run on ZT, ZF, ZN and ZB with each root's own NB and signal, pooled in one
   ledger (each tranche 0.2 units of its root).

### ROLLPRES-1

16. **Signal.** For each root (ZT, ZF, ZN, ZB, UB) and expiring contract X, SS = settle(X) -
   settle(X+1 quarter) in points; dSS = SS(FND-5) - SS(FND-15) of X. Top quintile: dSS above the
   80th percentile (linear interpolation) of that root's previous 12 rolls' dSS; bottom: below the
   20th percentile. Fewer than 12 previous rolls in the data: no signal (first signals in 2013).
17. **Trade.** H1: top -> short X+1, bottom -> long X+1, one unit at the FND-5 settlement, held 10
   sessions (exit at the FND+5 settlement). S1: the opposite sign. Pooled ledger over the five roots.
18. **OI pace (reported conditioner only).** share = OI(X+1) / (OI(X) + OI(X+1)) for the latest trade
   date whose OI was published by 15:00 New York on FND-5; "ahead" = above the median of the same
   share in the previous 12 rolls. Events are split by it in the report.

### OISHOCK-1

19. **Bars.** One-minute bars of C(d), New York clock, `ts_event` = bar start. px(T) = the close of
   the last bar of C(d) starting before T on session d, valid only if that bar starts within 300 s of
   T. Window move m = px(08:50) - px(08:20) in yield bp (x 100 / dv01); window volume = the volume
   of every outright contract of the root in bars starting 08:20-08:49 (no calendar spreads).
20. **Trigger.** Volume >= 3 x the median of the window volume over the previous 20 sessions with a
   valid window, and |m| / sd >= 2 with sd the sample standard deviation of m over the previous 60
   sessions with a valid window (all sessions, including release days, as the card's literal
   "trailing" sessions). Both need their full lookback.
21. **Exclusions.** Session d is excluded if it has a BLS 08:30 release (`us_bls_0830_2009_2026.csv`),
   a 10:00 release in `us_1000_rule_releases.csv`, is a Thursday (weekly jobless claims at 08:30;
   no non-BLS 08:30 calendar is held), is an FOMC statement day (scheduled or not,
   `fomc_events.csv`), or is a nominal or TIPS note/bond auction day
   (`treasury_auctions_notes_bonds.csv`, FRNs left out). Other 08:30 releases (Census, BEA and so on)
   cannot be excluded with the calendars held; the report splits triggers by whether the 08:30 bar's
   volume is at least 3x the mean of the 08:20-08:29 bars (a reported proxy for an unlisted release).
22. **Confirmation and entry.** (px(15:00) - px(08:20)) / m >= 0.5, with px(15:00) the close of the
   14:59 bar; then one unit in the direction of m at d's settlement, held 1, 3 or 5 sessions (S1, H1,
   S2). Sessions without a valid 08:20, 08:50 or 15:00 price are not triggers. S3 pools ZF, ZN and UB.

### OIACC-1

23. **Inputs.** RTH high H and low L of session d = the high and low of C(e)'s one-minute bars that
   start 08:20-14:59 New York, with e the decision session after d; aggregate OI(d) = the sum of
   `open_interest` over the root's outright contracts on trade date d, defined only if C(e) has an
   OI record that day. dX(d) = X(d) - X(d-1), d2X(d) = dX(d) - dX(d-1), over the previous sessions.
24. **Timing.** The decision is at the 15:00 settlement of e = d+1 (the next session); it needs
   OI(d), OI(d-1) and OI(d-2) with every record published (`open_interest_at`, the latest receipt)
   by 15:00 New York on e; otherwise no decision that day.
25. **Rule.** Long if dH(d), dH(d-1), dL(d), dL(d-1) > 0, d2H(d) > 0, d2L(d) > 0, dOI(d), dOI(d-1) > 0
   and d2OI(d) > 0; short if the four price differences and both second differences are < 0 with the
   same OI conditions. Strict inequalities. Hold 3 sessions from e's settlement.
26. **Exclusions.** No decision on e in FND-15..FND+2 of the contract expiring around e, or in a
   Monday-Friday week holding a scheduled FOMC statement.
27. **S1.** sign(S(d) - S(d-1)) of C(e) when dOI(d) > 0, held 1 session from e's settlement, with
   H1's timing and exclusions. S2 pools H1 over ZT, ZF, ZN, ZB and UB.

### XRUN8-1

28. **Trigger.** On C(d)'s own settlements, SMA5(t) = the mean of the settlements t-4..t. Long
   trigger at d: S(d) < SMA5(d) and S > SMA5 on each of the 8 or more sessions immediately before d
   (strict; equality breaks a run and is not a trigger). Mirror for shorts. H1 (trend): long the long
   trigger at d's settlement, hold 10 sessions (FND-3 cap). S1 the opposite sign. H1 pools ZT, ZF,
   ZN, ZB, UB; S2 is ZN alone.

### TDM10-1

29. **Clock.** Trading day k of a month = the k-th session (ruling 2) of that calendar month. Long one
   unit of C at the settlement of trading day 9, exit at the settlement of trading day 12. H1 ZN,
   S1 ZB, S2 ZN without February, May, August and November.

## Verdict

**All six cards are rejected at L0. No arm is a book candidate.**

| card (H1) | L0 | why | book admission |
|---|---|---|---|
| NBTIME-1 (short ZN on rising net basis) | fail | development floored t 2.04, 3 of 3 sub-periods positive and gross 18x the round trip, but the validation MDE (1.65 bp) exceeds the development mean (0.92 bp); validation and recent are negative | fail (validation and recent net < 0) |
| ROLLPRES-1 (roll pressure, short the deferred) | fail, underpowered (40 events) | development net -3.3 bp per event, every sub-period negative | fail |
| OISHOCK-1 (non-news opening volume shock, 3 days) | fail, underpowered (1 event) | the trigger almost never fires on a day without a listed release | fail |
| OIACC-1 (price and OI accelerating, 3 days) | fail, underpowered (22 events) | development t 0.21; validation and recent negative | fail |
| XRUN8-1 (8-day run, first close back through SMA5, trend) | fail | development t 0.80 (event t 1.54); positive in all three windows but small and concentrated (2011 is 66% of development net; 2023 and 2024 offset) | fail (development t < 1, year shares, recent ex-best-5) |
| TDM10-1 (long ZN trading days 9 to 12) | fail | development t 1.20; validation and recent negative | fail (2011 is 90% of development net; validation and recent < 0) |

Holm-adjusted p over each card's arms on development (from the floored daily t): NBTIME-1 H1 0.09,
S1 0.09, S2 0.22; ROLLPRES-1 H1 and S1 0.21; TDM10-1 all 0.39; OISHOCK-1, OIACC-1 and XRUN8-1 all
1.00. No arm survives Holm at 5%.

## Summary table

Net per event at desk-v1, bp of yield per USD 3k DV01. "Event t" is the iid t of event nets
(NBTIME-1: n / 5 effective events). "Floored daily t" is the daily-ledger mean over the largest of
the iid, NW10 and NW21 standard errors. "Stress net" adds one tick per order side. "dev", "val" and
"rec" are development (NBTIME-1 from 2011-07-01), validation 2019-2022 and recent 2023-2024.
Gross/RT is gross per event over the desk-v1 round trip per event. Blank: undefined (no event, or
total net not positive for the top-5 share).

| arm | window | events | gross | net | event t | floored daily t | gross/RT | stress net | top-5 share | corr EOM-1 |
|---|---|---|---|---|---|---|---|---|---|---|
| NBTIME-1/H1/zn-short | dev | 1520 | +0.97 | +0.92 | +1.52 | +2.04 | 17.92 | +0.52 | 0.15 | +0.01 |
| NBTIME-1/H1/zn-short | val | 836 | -0.27 | -0.33 | -0.33 | -0.37 | -5.02 | -0.72 |  | -0.17 |
| NBTIME-1/H1/zn-short | rec | 350 | -0.05 | -0.11 | -0.05 | -0.05 | -0.96 | -0.60 |  | +0.01 |
| NBTIME-1/S1/zn-long | dev | 1520 | -0.97 | -1.03 | -1.70 | -2.16 | -17.92 | -1.43 |  | -0.01 |
| NBTIME-1/S1/zn-long | val | 836 | +0.27 | +0.22 | +0.22 | +0.30 | 5.02 | -0.17 | 1.34 | +0.17 |
| NBTIME-1/S1/zn-long | rec | 350 | +0.05 | -0.00 | -0.00 | +0.01 | 0.96 | -0.50 |  | -0.01 |
| NBTIME-1/S2/strip | dev | 6360 | +0.37 | +0.33 | +1.27 | +1.21 | 9.40 | -0.13 | 0.10 | -0.07 |
| NBTIME-1/S2/strip | val | 3425 | +0.01 | -0.03 | -0.07 | -0.02 | 0.14 | -0.39 |  | -0.15 |
| NBTIME-1/S2/strip | rec | 1542 | +0.41 | +0.37 | +0.38 | +0.33 | 10.39 | -0.08 | 0.70 | -0.07 |
| OIACC-1/H1/zn-3d | dev | 22 | +0.39 | +0.34 | +0.26 | +0.21 | 7.23 | -0.06 | 5.60 | +0.00 |
| OIACC-1/H1/zn-3d | val | 8 | -1.64 | -1.70 | -0.35 | -0.37 | -30.26 | -2.09 |  | +0.02 |
| OIACC-1/H1/zn-3d | rec | 2 | -23.65 | -23.71 | -12.42 | -1.50 | -435.26 | -24.20 |  | +0.00 |
| OIACC-1/S1/zn-simple | dev | 483 | +0.21 | +0.15 | +0.64 | +0.58 | 3.79 | -0.25 | 1.13 | +0.06 |
| OIACC-1/S1/zn-simple | val | 218 | -0.53 | -0.58 | -1.47 | -1.24 | -9.73 | -0.98 |  | -0.12 |
| OIACC-1/S1/zn-simple | rec | 110 | -1.09 | -1.15 | -1.41 | -1.39 | -20.11 | -1.64 |  | -0.08 |
| OIACC-1/S2/pool | dev | 98 | -0.04 | -0.08 | -0.11 | -0.08 | -0.86 | -0.46 |  | +0.01 |
| OIACC-1/S2/pool | val | 44 | -2.44 | -2.48 | -1.64 | -1.45 | -59.80 | -2.82 |  | +0.05 |
| OIACC-1/S2/pool | rec | 19 | -5.34 | -5.38 | -1.57 | -1.21 | -130.73 | -5.80 |  | -0.00 |
| OISHOCK-1/H1/zn-3d | dev | 1 | -3.37 | -3.43 |  | -0.71 | -62.06 | -3.87 |  | +0.00 |
| OISHOCK-1/H1/zn-3d | val | 1 | -1.28 | -1.33 |  | -0.29 | -23.51 | -1.75 |  | +0.06 |
| OISHOCK-1/H1/zn-3d | rec | 0 |  |  |  |  |  |  |  |  |
| OISHOCK-1/S1/zn-1d | dev | 1 | +0.89 | +0.83 |  | +0.97 | 16.36 | +0.39 | 1.00 | -0.00 |
| OISHOCK-1/S1/zn-1d | val | 1 | -3.17 | -3.22 |  | -1.01 | -58.32 | -3.65 |  | +0.05 |
| OISHOCK-1/S1/zn-1d | rec | 0 |  |  |  |  |  |  |  |  |
| OISHOCK-1/S2/zn-5d | dev | 1 | -3.82 | -3.87 |  | -0.80 | -70.29 | -4.32 |  | +0.00 |
| OISHOCK-1/S2/zn-5d | val | 1 | -4.43 | -4.48 |  | -0.59 | -81.51 | -4.91 |  | +0.04 |
| OISHOCK-1/S2/zn-5d | rec | 0 |  |  |  |  |  |  |  |  |
| OISHOCK-1/S3/pool | dev | 2 | -3.66 | -3.71 | -13.19 | -0.82 | -77.89 | -4.11 |  | +0.00 |
| OISHOCK-1/S3/pool | val | 3 | -0.07 | -0.12 | -0.09 | -0.03 | -1.49 | -0.41 |  | +0.04 |
| OISHOCK-1/S3/pool | rec | 0 |  |  |  |  |  |  |  |  |
| ROLLPRES-1/H1/pool-short | dev | 40 | -3.24 | -3.28 | -3.16 | -1.62 | -78.41 | -3.73 |  | +0.00 |
| ROLLPRES-1/H1/pool-short | val | 39 | +1.82 | +1.78 | +2.12 | +1.22 | 42.87 | +1.45 | 0.85 | -0.00 |
| ROLLPRES-1/H1/pool-short | rec | 21 | -3.72 | -3.77 | -3.39 | -1.60 | -89.56 | -4.21 |  | +0.00 |
| ROLLPRES-1/S1/pool-long | dev | 40 | +3.24 | +3.20 | +3.08 | +1.59 | 78.41 | +2.75 | 0.56 | -0.00 |
| ROLLPRES-1/S1/pool-long | val | 39 | -1.82 | -1.87 | -2.22 | -1.27 | -42.87 | -2.20 |  | +0.00 |
| ROLLPRES-1/S1/pool-long | rec | 21 | +3.72 | +3.68 | +3.32 | +1.56 | 89.56 | +3.24 | 0.66 | -0.00 |
| TDM10-1/H1/zn | dev | 103 | +1.08 | +1.02 | +1.26 | +1.20 | 19.81 | +0.62 | 0.80 | -0.00 |
| TDM10-1/H1/zn | val | 48 | -1.62 | -1.68 | -1.32 | -1.20 | -29.90 | -2.07 |  | +0.00 |
| TDM10-1/H1/zn | rec | 24 | -3.19 | -3.24 | -1.39 | -1.17 | -58.71 | -3.74 |  | +0.00 |
| TDM10-1/S1/zb | dev | 103 | +1.25 | +1.22 | +1.66 | +1.51 | 42.47 | +0.87 | 0.55 | -0.00 |
| TDM10-1/S1/zb | val | 48 | -1.35 | -1.38 | -1.11 | -1.04 | -45.87 | -1.69 |  | +0.00 |
| TDM10-1/S1/zb | rec | 24 | -1.93 | -1.96 | -0.88 | -0.78 | -65.55 | -2.43 |  | +0.00 |
| TDM10-1/S2/zn-nonrefund | dev | 69 | +1.60 | +1.55 | +1.54 | +1.49 | 29.51 | +1.15 | 0.79 | -0.00 |
| TDM10-1/S2/zn-nonrefund | val | 32 | -3.08 | -3.14 | -2.04 | -1.71 | -56.74 | -3.53 |  | +0.00 |
| TDM10-1/S2/zn-nonrefund | rec | 16 | -4.23 | -4.29 | -1.64 | -1.26 | -77.86 | -4.78 |  | +0.00 |
| XRUN8-1/H1/pool-trend | dev | 345 | +0.98 | +0.94 | +1.54 | +0.80 | 23.65 | +0.51 | 0.48 | -0.03 |
| XRUN8-1/H1/pool-trend | val | 125 | +2.45 | +2.41 | +1.50 | +0.78 | 60.05 | +2.08 | 0.68 | -0.15 |
| XRUN8-1/H1/pool-trend | rec | 92 | +0.15 | +0.10 | +0.04 | +0.02 | 3.49 | -0.33 | 23.62 | -0.05 |
| XRUN8-1/S1/pool-fade | dev | 345 | -0.98 | -1.02 | -1.68 | -0.87 | -23.65 | -1.45 |  | +0.03 |
| XRUN8-1/S1/pool-fade | val | 125 | -2.45 | -2.49 | -1.55 | -0.81 | -60.05 | -2.82 |  | +0.15 |
| XRUN8-1/S1/pool-fade | rec | 92 | -0.15 | -0.19 | -0.07 | -0.04 | -3.49 | -0.62 |  | +0.05 |
| XRUN8-1/S2/zn-trend | dev | 72 | +0.59 | +0.53 | +0.35 | +0.33 | 10.77 | +0.13 | 3.58 | +0.01 |
| XRUN8-1/S2/zn-trend | val | 21 | +0.57 | +0.52 | +0.10 | +0.09 | 10.48 | +0.11 | 9.55 | -0.13 |
| XRUN8-1/S2/zn-trend | rec | 20 | -3.80 | -3.86 | -0.66 | -0.66 | -69.95 | -4.35 |  | -0.07 |

## Cards

### NBTIME-1 (net basis as timing for the outright)

- The net-basis build reproduces the LBASIS-1 library table: on the 2018-2020 days both cover, the
  CTD is the same on every day and the median NB difference is 0.0/32 (the table marks futures at
  15:00-15:29, this screen at the settlement).
- H1 development (2011-07..2018): 1,520 tranches, +0.97 bp gross and +0.92 net per unit tranche, gross
  18x the round trip, floored daily t 2.04 (the netted book; the per-tranche event t on n / 5 is 1.52).
  Positive in 6 of 8 years (2014 and 2016 negative), no year above 22% of net. Long tranches
  (falling net basis) earned more than shorts (+1.36 against +0.50).
- It fails L0 on the validation MDE: with five-session overlap the expected validation sample is
  about 170 effective events, and the MDE (1.65 bp) is above the development mean.
- Out of sample it does not hold: validation -0.33 bp per tranche (2020 -1.85, 2022 -0.55), recent
  -0.11 (2023 +2.91, 2024 -3.81). S1 (contrarian) mirrors it. S2 (strip, ZT/ZF/ZN/ZB) is +0.33 in
  development (t 1.21), -0.03 in validation, +0.37 in recent.
- Netting the five tranches cuts the book's cost to about half of the per-tranche round trip per
  unit-tranche; costs are not what decides this card.
- Exclusions: 210 development sessions fall in FND-10..FND-4 and 165 are ZN CTD-switch days (ZT 192,
  ZF 11, ZB 9).

### ROLLPRES-1 (roll pressure predicts the outright)

- 110 development rolls have 12 earlier rolls; 40 are in a tail (18 top, 22 bottom): underpowered
  as the batch file says.
- H1 loses in development (-3.28 bp per event, t -1.62) and recent (-3.77), and wins in validation
  (+1.78). The sign flips by window; S1 is the mirror. The one-session-delay diagnostic gives -1.11,
  +1.62 and -1.56.
- OI pace (reported only): in development the 20 "ahead" events lost -1.09 and the 20 "behind"
  events -5.47; in validation +2.44 and +1.16; in recent -1.70 and -7.13.

### OISHOCK-1 (non-news opening volume shock, held for days)

- The trigger is nearly empty. On ZN development, 1,254 eligible sessions had a valid window; 10 had
  window volume of 3x the 20-session median, 19 had |z| >= 2, and 2 had both (1 confirmed and traded).
  Validation has 1, recent none. Pooled over ZF, ZN and UB: 2, 3 and 0.
- The development event is on a session with an 08:30 volume spike (an unlisted 08:30 release is
  likely): the non-spike split is empty. No inference is possible.

### OIACC-1 (price and open interest accelerating together)

- H1 (ZN): 22 development events (+0.34 bp, t 0.21), 8 in validation (-1.70), 2 in recent (both
  large losses). Exclusions remove about 44% of sessions (FND-15..FND+2 and FOMC weeks); OI arrived
  after the 15:00 decision on about 20 sessions per root.
- S1 (sign of the price change on rising OI, 1 day): 483 events, +0.15 in development (t 0.58), -0.58
  in validation and -1.15 in recent. S2 (pooled H1): 98 events, -0.08, then -2.48 and -5.38.

### XRUN8-1 (8-day extended run, then the first close back through SMA5)

- H1 (trend, pooled): 345 development events (about 8 a year per root, as the source says), +0.94
  bp per event, event t 1.54, floored daily t 0.80 (the five roots trigger together, so the daily
  ledger is far noisier than the event count suggests). Validation +2.41 (t 0.78), recent +0.10.
- Development years alternate in sign (2011 +4.9, 2012 -1.5, 2013 +3.1, 2014 -2.7, 2015 +3.4,
  2016 -1.9); 2011 is 66% of development net. Longs carried it (+2.42) and shorts lost (-0.84).
- S1 (fade) mirrors it; S2 (ZN alone, 72 events) +0.53, +0.52, -3.86. The one-session delay keeps
  development at +0.83 and validation at +2.99.

### TDM10-1 (trading days 10-12 of the month)

- H1: 103 development months, +1.02 bp per event (t 1.26, floored daily t 1.20), but 2011 alone is
  90% of development net, and 2016-18 is negative. Validation -1.68 (2022 -6.22), recent -3.24.
- S1 (ZB) and S2 (ZN without refunding months) follow H1: positive in development (+1.22 and +1.55),
  negative in validation and recent.

## Cost, desk-v2 and the EOM-1 proxy

- Every arm that loses at desk-v1 loses more under the one-tick-per-side stress; NBTIME-1 H1 keeps
  +0.52 in development under stress and none of the out-of-sample windows is positive.
- desk-v2 was not set in the environment for this run, so no desk-v2 figure exists.
- The EOM-1 proxy on this ledger earns +3.1 bp per month-end in development (t 3.8), the positive
  control. Its daily correlation with every arm is within 0.17 in absolute value.

## Process notes

- Seal: every reader filters on date before 2025-01-01 and the latest date loaded is 2024-12-31
  (tested).
- The roll table's volume front switches on or after FND, later than FND-3, so the traded contract
  follows the FND calendar instead (ruling 3).
- No non-BLS 08:30 calendar is held: OISHOCK-1 excludes Thursdays and splits triggers by an 08:30
  volume spike (ruling 21). This does not change the verdict: the trigger is nearly empty either way.
- Before 2015-11-20 the OI trade date is inferred by the reference build; the publication-time check
  (ruling 24) still applies.
