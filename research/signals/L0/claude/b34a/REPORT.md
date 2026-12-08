# L0 batch 34 screen A (Claude): SETMOM-1, DEMIN-1, DLVSTAT-1

Binding: `research/signals/L0/batch_2026-12-08_b34_setmom.md`; SETREV-1's signal in
`research/ideas/gap_scan_2026-12-08/CARDS.md` (Rank 1); DEMIN-1 (Rank 8), DLVSTAT-1 (Rank 7) and
section 2 of `CARDS_round2.md`; the common rules of `batch_2026-12-08_b31_clocks.md` (batch 31 wins,
then section 2, then the card). Run id `claude-r0-20261208`, cost `desk-v1` at USD 3k DV01 per
order. Code `run_b34a.py`, tests `test_run_b34a.py`. Nothing dated 2025-01-01 or later is read.

## Rulings (written before any return was computed)

The files are silent on the points below. Each ruling was fixed before the first run. Before
writing them I read only the code of earlier screens (batch 31 screens A and B for the clock
conventions, batch 33 screen C for the cash engine calls) and the column names of the data; no
price change of any card in this batch was computed.

### Futures lane: SETMOM-1

F1. **Clock, bars, fills.** Batch 31 screen A's rulings 1-7 unchanged: `ts_event` is the bar start
    (UTC, converted with `zoneinfo`); px(T) = close of the last front bar that starts before T
    ("the last trade at or before 14:59:59" = bars starting before 14:59:59; "the last trade of the
    bar ending 15:00:30" = px(15:00:30); "the last trade at or before 16:00:00" = px(16:00:00)); a
    clock price is valid only if its bar starts within 300 s of the clock; the entry fill is px(E)
    if a trade printed between the 15:00:00 decision and E, else the first trade within 60 s after
    E, else no trade; the exit is px(X), and gross is zero if no trade follows the entry bar. The
    front is `front_id` of `rolls_volume.parquet`; every price of a trade is from one contract in
    one session (no trade crosses a roll). Sessions: ZN sessions with a front bar between 08:20 and
    15:00 New York and a last bar starting at or after 15:00.
F2. **Exclusions.** Batch 31 screen A ruling 8: FOMC days (scheduled and unscheduled), SIFMA early
    closes, CME early closes, full-closure eves, `data_quality.csv` dates. Month-end: E = the last
    session of each calendar month in the session list; E-3..E (four sessions) are excluded from H1,
    S1 and S2 (the batch file: screen B's reading).
F3. **z.** s in yield bp (price return x 10^4 / D, sign of the price move). z = s / sample sd of s
    on the previous 60 eligible sessions, where eligible = a session that passes F2 (month-end
    excluded) and has a valid s; the history may cross window edges (it is all in the past). Trade
    if |z| >= 2 (inclusive); s = 0 never trades. Side = +sign(s) (follow the push). UB (S2) uses its
    own s, z and history.
F4. **Units and costs.** Gross bp = side x 10^4 x (exit / entry - 1) / D, D = ZN 6.3, UB 22 (REL-1).
    Net = gross - the desk-v1 round trip at USD 3k DV01 (`ustalpha.eval.desk_cost`; ZN from
    `data/studies/l0b30/desk_cost.toml`, UB from `data/studies/l0b11/desk_cost.toml`, the same
    table, checked identical on the shared roots; parameters never written). Stress: one tick per
    side plus USD 1.25 per contract per side (ZN 1/64, UB 1/32), at the entry price.
F5. **Statistics.** Per trade: mean gross and net, iid t (the "event t"). Daily: net summed per
    session, zero on the other sessions of the window; floored t = mean / max(iid, NW10, NW21 SE).
    Top-5 share = the five best days' net / the window's total net. By year: trades and net per
    trade.
F6. **Pass rule (the batch file, replaces L0's development gates).** On H1, S1 and S2 separately:
    validation net > 0 with floored daily t >= 2.0; recent net > 0; validation gross >= 3x the round
    trip. Development (2010-06-07..2018-12-31) is contaminated (the rule was chosen after batch 31
    saw it) and is reported only. The one-tick stress is reported, not a gate.
F7. **Book admission (batch 31 with validation standing in for development, and recent standing in
    for validation).** Validation: net > 0, floored t >= 1.0, daily mean without the five best days
    > 0, no year above 40% of the window's net. Recent: net > 0, daily mean without the five best
    days > 0, no year above 60% of the window's net. Daily correlation with the EOM-1 proxy < 0.3 on
    pooled validation and recent sessions. Only H1 can be admitted (S1 and S2 are secondaries,
    Holm over H1, S1, S2 per window, for information). The literal batch-31 admission (development
    and validation) is reported beside it for information.
F8. **EOM-1 proxy.** Batch 31 screen A ruling 23: long ZN 15:00 to 15:00 on E-2, E-1, E (same
    contract), zero elsewhere, no cost.
F9. **Reported, not decided.** H1 with the exit at 15:15 (the mirror of SETREV-1's H1); entry
    latency 5 s (px(15:00:05)) and 60 s (px(15:01:00)); the rule on E-3..E alone (month-end
    sessions only, z against the H1 history); long and short trades apart.

### Cash lane: DEMIN-1 and DLVSTAT-1 (common)

C1. **Data and seal.** Per window, through the `ustalpha.cashrv` readers: FedInvest prices,
    SOFR/EFFR (`financing.read_rates`, the library's GC source; `data/macro/sofr.csv` is not needed),
    SOMA lending details (`financing.read_seclending`), the 11:30 futures marks used only by the
    library's stale-quote flag, the security master, the auction file (auction date <= window end)
    and, for DLVSTAT-1, the 11:30 basis survey (`cashrv.dated.read_survey_basis`). The script
    asserts and records the latest date read per dataset.
C2. **Windows and edges.** Development 2018-01-02..2020-12-31, validation 2021-2022, recent
    2023-2024. An event belongs to the window that holds its entry session and is traded only if
    its scheduled exit lies in the same window (else dropped and counted). DEMIN-1's crossing test
    needs the ten price dates before the event: in validation and recent it may read the previous
    window's 13:00 survey prices for that history only (all earlier dates, so causal); development
    starts with the FedInvest history (2018-01-02) and cannot fire in its first ten sessions.
C3. **Sessions.** Session counting on FedInvest price dates. An entry date that is an early close
    (SIFMA 14:00, `cashrv.windows.EARLY_CLOSES`) moves to the next full session; if that reaches the
    due exit, the event is dropped. Exits follow the library rule (first full session with EOD marks
    on every leg; a spike-free one within three sessions, else the third, forced).
C4. **Fills, carry, units.** Library `ustalpha.cashrv.pnl`: decision at 13:00 on the 11:30 survey
    (`buy_px`), fills at `eod_px` (about 15:30) of the entry and exit sessions, the spike rule at
    entry, T+1 settlement, coupons, daily EOD marks, ACT/360 SOFR financing (EFFR before
    2018-04-02); long legs pay it, short legs earn it (GC). P&L in yield bp per USD 3k DV01 of the
    traded CUSIP; hedge legs sum to that DV01.
C5. **GC and SOMA fee.** Every variant is simulated twice: GC and fee-charged (a short leg that
    appears in that night's SOMA lending results published by 13:00 pays its weighted fee above
    5 bp; `financing.soma_charges`, batch 18c). The decision version is fee-charged for every
    variant (it equals GC when no short leg is lent by SOMA); GC is reported beside it as the upper
    bound.
C6. **Bracket (batch 21's strict cash bracket).** Candidates: the entry day's 13:00 survey universe
    (`curve.survey_universe` without its on-the-run exclusion; stale-flagged rows out; nominal,
    non-callable, 1.5-30 years), then the card's pool rule, minus the traded CUSIP and minus the
    current on-the-run, first off-the-run and when-issued issues (`curve.excluded_issues`).
    Batch 21 requires legs that match the traded CUSIP's DV01 and duration, so the two legs are the
    nearest strictly lower and the nearest strictly higher 13:00 modified duration (ties by CUSIP),
    weighted by the library to match DV01 and duration at the entry EOD (`cash_bracket_strict`): no
    fallback, so an event whose EOD durations no longer bracket, or whose leg order is outside
    desk-v1's fitted size range, is not traded (counted). Curve end (no eligible issue on one side):
    the single nearest issue on the other side at full DV01, counted. Sensitivity (H1 only,
    reported, not decided): legs chosen by nearest shorter and longer remaining maturity instead
    (`-matbracket`).
C7. **Costs.** desk-v1 through the library: each leg at its own cash bucket and size, entry and
    exit. Stress: every order cost doubled.
C8. **Statistics.** A trade is one traded CUSIP (with its hedge); its cluster is its entry session.
    Net per event = the mean over entry dates of the equal-weighted mean of that date's trades
    (DLVSTAT-1: one event per roll date, as the card says); event t = mean / (sd across dates /
    sqrt(dates)). Also: per-trade mean with a CR1 date-clustered t; the daily ledger (sum of open
    trades, flat days zero) with the floored t (max of iid, NW10, NW21 SE). Year = entry year.
    Top-5 share = the five best entry dates' net / total net.
C9. **L0 gates (development, decision version; batch 18 section 5, PROCESS 1, batch 31).**
    (1) net per event > 0 with event t >= 2.0 and floored daily t >= 2.0; (2) power: the smaller t
    >= 2.45; (3) net per event > 0 in two of 2018, 2019, 2020 and no year above 60% of the
    development ledger net; (4) gross per trade >= 3x the mean round trip; (5) the one-session delay
    (library delayed plan) keeps a positive mean net; (6) validation MDE = 2 x development sd across
    dates / sqrt(validation dates) <= development net per event; (7) at least 100 development
    trades (fewer: underpowered, cannot pass on t).
C10. **Book admission (batch 16 and batch 31).** Net per event > 0 in development and validation;
    development t >= 1.0 (the smaller of the two t's); ledger mean without the five best days > 0 in
    both; no year above 40% (development) or 60% (validation) of the ledger net; daily correlation
    with the EOM-1 cash proxy < 0.3 in development and validation (full sample, and on joint active
    days when there are >= 20); net per event > 0 in recent.
C11. **EOM-1 cash proxy.** Batch 33 screen C ruling R17: each month, at the session three before
    the month's last price date, buy the eligible nominal note nearest 5.0 years to maturity
    (on-the-run, first off-the-run and when-issued out, stale out), unhedged, USD 3k DV01, exit at
    the month's last price date, desk-v1 costs; its daily net ledger is the reference series.

### DEMIN-1

D1. **Full years and threshold.** k = complete years from the settlement date (T+1 of the session)
    to maturity: the largest k with settlement + k years <= maturity (calendar years,
    `dateutil.relativedelta`). T = 100 - 0.25 k. H1 universe: nominal non-callable notes and bonds
    with k >= 2 in the 13:00 survey universe (C6 base, stale out on the event day), not excluded by
    D2. Above = buy_px > T (the discount is less than the de minimis amount); below = buy_px <= T.
D2. **Original-issue-discount exclusion.** For every auction of a CUSIP (original and reopenings)
    with a high yield: issue price = the clean price at `high_yield_pct` and the coupon, settled on
    the issue date (`cash.price_from_yield`); k0 = complete years from the issue date to maturity.
    If the issue price < 100 - 0.25 k0, the CUSIP is excluded from DEMIN-1 (traded and hedge legs)
    from that auction's date on (its result is public that day). Auctions without a high yield
    never exclude.
D3. **Event.** Session t is an event for CUSIP c if c is in the H1 universe on t, c's side on t
    (with T of t) differs from its side on each of the ten previous FedInvest price dates (each with
    that date's T and a 13:00 survey `buy_px`, stale or not), and c was quoted on all ten.
    Down-crossing (now below): short c. Up-crossing (now above): long c. A crossing caused only by
    T stepping up when a full year rolls off (c would not have crossed at the previous date's T) is
    an event too (the card's T is a function of t); these are labelled and reported apart.
D4. **Hedge.** C6 bracket from the pool of issues with k >= 1 (T defined), not excluded by D2, at
    least 0.5 points from their own threshold on the side opposite to c's new side: for a
    down-crossing, buy_px >= T_leg + 0.5; for an up-crossing, buy_px <= T_leg - 0.5. Entry at
    `eod_px` of t (C3), exit `eod_px` ten price dates later. USD 3k DV01 per event.
D5. **S1.** H1's up-crossings only.
D6. **S2.** Twin groups: two or more CUSIPs of the H1 universe (D1, D2) with the same maturity on
    the session (same k, so the same T). A group straddles when at least one member is below and one
    above. Event: the first session of a straddle spell (the group straddled on t and did not on the
    previous price date, when the group had at least two quoted members on both dates). Pair: the
    below member with the highest buy_px and the above member with the lowest. Long the below
    twin, short the above twin at equal DV01 (single-leg hedge), entry `eod_px` of t, exit 20 price
    dates later.
D7. **Diagnostics.** By side; threshold-step crossings apart; by year; by remaining-maturity bucket
    (2-5, 5-10, 10+ years); the yield-change form of the P&L (batch 33 screen C, R18).

### DLVSTAT-1

L1. **Contracts and roots.** Quarterly delivery months (March, June, September, December). Roots
    ZT, ZF, ZN, TN, ZB, UB (the card's basket table; the 3-year contract is not in the card and is
    left out). Front = the contract whose first notice day (FND, `ustalpha.studies.roll2`) is the
    event's; next = the following quarterly contract. Baskets: `ustalpha.data.basis.deliverable_basket`
    (CME grades, conversion factors), with the master restricted to issues issued on or before the
    entry day and auctions announced before it (as `cashrv.events.ctd_entries`); an issue is
    deliverable into a contract if it is in that basket with `eligible_from` on or before the
    contract's last delivery day.
L2. **Entrants (H1).** Issued nominal coupon notes and bonds (non-callable) deliverable into some
    root's next contract and into no root's front contract, minus CTDs (L3). Long each entrant,
    short its C6 bracket from the never-deliverable pool (L4); USD 3k DV01 per entrant. Entry
    `eod_px` of FND-12 (twelve FedInvest price dates before FND; C3), exit `eod_px` of FND-1.
    Inference by roll date (C8).
L3. **CTD exclusion.** The `ctd_cusip` of every root's front and next contract in the 11:30 basis
    survey of the entry day (rows public by 13:00). Applied to entrants, leavers and hedge pools.
L4. **Never-deliverable pool.** Survey issues (C6 base) deliverable into no root's front or next
    contract and that can never be deliverable again: for every root whose original-term and type
    rule admits the issue, its maturity is earlier than the next contract's month plus that root's
    minimum term. In practice: 7- and 10-year notes after they leave ZN, and 20- and 30-year bonds
    with less than 15 years left.
L5. **S1.** Entrants with a same-maturity twin in the never-deliverable pool (largest outstanding
    accepted par as of the entry day, ties by CUSIP), hedged with the twin alone at equal DV01.
L6. **S2.** Leavers: issued nominal issues deliverable into some root's front contract and into no
    root's next contract, minus CTDs. Short each leaver, long its C6 bracket from the
    never-deliverable pool; same dates. GC and fee-charged both reported (C5).
L7. **Power.** About 12 development roll dates: underpowered by construction (the batch file); C9
    gate 7 fails on count unless entrants exceed 100.

## Data checks

- Seal: the latest futures session loaded is 2024-12-31; every cash dataset's latest date read is in
  its window (development to 2020-12-31, validation to 2022-12-30, recent to 2024-12-31). Tests
  check both (`test_results_sealed`).
- Futures sessions 2010-06-07..2024-12-31: 3,642; 198 excluded by the common rules; 700 month-end
  sessions (E-3..E) are out of SETMOM-1.
- DEMIN-1 crossings before filters: 448 / 466 / 511 (development / validation / recent); after the
  universe, OID (26 / 29 / 40 dropped) and hedge rules 317 / 349 / 376 H1 events were scheduled.
  Only one crossing in each window came from the threshold stepping up. Many bracket legs are tiny
  slices of DV01 and fall outside desk-v1's fitted size range, so 90 / 123 / 142 H1 events were not
  priced (C6, no fallback). Twin straddle starts: 259 / 263 / 246.
- DLVSTAT-1: 12 / 8 / 8 roll dates. Each development roll has 6 entrants (all 3- and 5-year notes
  entering ZT; 72 in all, the card counted 69) and 12 leavers (ZT, ZF, ZN), after excluding 6-8 CTDs.
  46 / 30 / 31 entrants have a never-deliverable twin (the card counted 45 / 30 / 31). In recent,
  10-year notes entering ZN under the 8-year limit (from September 2023) add 6 ZN entrants.
- Cash code hash in `results.json` = sha256 of `run_b34a.py` as run.

## Results

Cells: events (cash: trades, entry dates), net bp per event, event t, floored daily t. Desk-v1 at
USD 3k DV01; cash net is the SOMA-fee-charged version (within 0.01 bp of GC except DEMIN-1 S2 and DLVSTAT-1 S2, where the fee costs up to 0.03 bp).

### SETMOM-1 (follow the 14:55-15:00 push, 15:00:30 to 16:00)

| arm | development (contaminated) | validation | recent |
|---|---|---|---|
| H1 ZN to 16:00 | 78, +0.30 (2.27 / 1.71) | 48, -0.07 (-0.22 / -0.22) | 24, -0.09 (-0.48 / -0.48) |
| S1 ZN to 15:30 | 78, +0.13 (1.43 / 1.28) | 48, -0.13 (-0.79 / -0.59) | 24, -0.28 (-2.58 / -2.08) |
| S2 UB to 16:00 | 95, +0.32 (2.86 / 2.55) | 52, +0.67 (2.18 / 1.24) | 22, +0.08 (0.44 / 0.42) |
| report: ZN exit 15:15 | 78, -0.09 | 48, +0.06 | 24, -0.30 |
| report: ZN latency 5 s / 60 s | +0.27 / +0.31 | -0.11 / -0.07 | -0.14 / +0.02 |
| report: E-3..E only | 41, +0.13 | 15, -0.41 | 3, -0.64 |

- Pass rule (F6): **no arm passes.** H1 and S1 lose in validation and recent; their validation gross
  is about zero (ZN H1 gross -0.01 bp, under 3x the round trip). S2 (UB) has validation net
  +0.67 bp and gross well over 3x the round trip, but its floored daily t is 1.24 (event t 2.18),
  and 2020 alone (15 trades, +2.14 bp each) carries the validation result; recent is +0.08 (t 0.42).
- The development continuation is real in the sense of batch 31 (H1 +0.30, event t 2.27, but
  2011-2015 carry it; 2016-2018 are flat or negative) and it does not persist after 2018 in ZN.
- One-tick stress: every ZN arm is negative in every window; UB S2 stays positive in development
  (+0.17) and validation (+0.56) and turns negative in recent (-0.10).
- Top-5 share (best five days / window net): H1 development 0.69; S2 development 0.61, validation
  0.90, recent 3.2 (the recent net is from a few days).
- Book admission (F7, validation for development, recent for validation): H1 and S1 fail almost
  every check. S2 fails the year cap (2020 > 40% of validation net) and the recent ex-best-5 check;
  it passes net > 0 in both windows, validation t >= 1.0 and the EOM-1 check. Literal batch-31
  admission (development and validation): S2 fails only the year-share caps; not a candidate.
- EOM-1 proxy correlation (daily): -0.004 to +0.004 for every arm and window.
- Holm (two-sided, H1/S1/S2): validation p 1.0 / 1.0 / 0.65; recent 1.0 / 0.11 / 1.0.

### DEMIN-1 (notes crossing the de minimis price)

| arm | development | validation | recent |
|---|---|---|---|
| H1 cross, 10 sessions | 222 / 96 dates, +0.05 (0.36 / 0.24) | 208 / 90, +0.04 (0.37 / 0.04) | 209 / 91, +0.02 (0.15 / 0.04) |
| S1 up-crossings | 130 / 46, +0.06 (0.25 / 0.47) | 49 / 22, -0.12 (-0.45 / -0.35) | 101 / 44, +0.04 (0.30 / 0.06) |
| S2 twin straddle, 20 sessions | 251 / 139, -0.12 (-1.60 / -0.48) | 258 / 149, -0.09 (-0.97 / -0.07) | 215 / 112, -0.62 (-1.74 / -0.18) |
| H1, maturity-chosen legs (sensitivity) | 163 / 67, +0.10 (0.53 / 0.67) | 87 / 52, -0.09 (-0.64 / -0.07) | 102 / 57, -0.10 (-0.86 / -0.09) |

- H1 fails L0 on every gate except the trade count: gross is about 1.8x the round trip, the 2x cost
  stress is negative (-0.01 / -0.02 / -0.04), the one-session delay is negative in development
  (-0.09), 2018 is negative and 2020 (7 dates) dominates, and the top five dates are 3.2x the
  development net. By side: development long (up-crossings) +0.06, short +0.03; validation short
  +0.09, long -0.12. No pattern by maturity bucket survives across windows.
- S2 (the static tax-wedge test) loses in every window: the twin below the threshold (lower coupon)
  does not cheapen-then-recover against its higher-coupon twin; recent -0.62 bp (2024 -1.20) is a
  coupon/convexity move (yield-change form -0.72 bp), not a tax effect.
- Book admission: not a candidate (H1 fails development t >= 1, ex-best-5 in both windows and the
  year caps). EOM-1 cash proxy correlation: 0.03 / 0.07 / 0.00.

### DLVSTAT-1 (notes entering a futures basket; underpowered by construction)

| arm | development (12 rolls) | validation (8) | recent (8) |
|---|---|---|---|
| H1 entrants vs never-deliverable bracket | 60, +0.11 (0.65 / 0.16) | 38, -0.04 (-0.19 / 0.03) | 43, -0.40 (-1.51 / -0.18) |
| S1 entrants vs twin | 46, -0.04 (-0.18 / 0.01) | 30, -0.16 (-0.60 / -0.14) | 31, -0.34 (-1.25 / -0.19) |
| S2 leavers, short (fee-charged) | 108, +0.11 (0.90 / 0.25) | 76, +0.27 (1.36 / 0.36) | 68, +0.11 (0.73 / 0.32) |
| H1, maturity-chosen legs (sensitivity) | 63, -0.12 (-0.78 / -0.24) | 35, +0.01 (0.07 / 0.03) | 32, +0.04 (0.26 / -0.07) |

- H1 fails every L0 gate: 60 trades (under 100), gross under 3x the round trip, 2020 negative, and
  the sign flips with the leg choice. S1, the curve-free twin test, is negative in every window: no
  richening on basket entry. EOM-1 cash proxy correlation -0.02 / 0.00 / -0.04.
- S2 (leavers cheapen) is the only arm positive in all three windows (GC +0.13 / +0.30 / +0.11), but
  with 12 / 8 / 8 roll dates its floored daily t is 0.25-0.36, the delay check is negative in
  development (-0.04), and 2018 is negative. It is a note for the forward ledger at most, not a
  sleeve.

## Verdicts

Numbered rulings first (above), then:

1. **SETMOM-1: rejected.** The batch-34 pass rule fails for H1, S1 and S2: H1 (ZN) is negative in
   validation (-0.07 bp, t -0.22) and recent (-0.09 bp). The post-settlement continuation seen in
   development is a 2011-2015 feature in ZN. The UB secondary is the closest arm (validation +0.67 bp,
   event t 2.18, floored t 1.24; recent +0.08) but misses t >= 2.0, leans on 2020, and as a
   secondary cannot be admitted on its own.
2. **DEMIN-1: rejected at L0.** No tax-threshold effect is visible: H1 is about +0.02-0.05 bp a
   crossing with t near zero in every window and below the cost stress; the twin test is negative.
3. **DLVSTAT-1: rejected at L0 (underpowered).** Entrants do not richen (H1 and the curve-free S1
   are zero or negative); leavers cheapen slightly in all three windows (S2 +0.11 to +0.27 bp) but on
   8-12 roll dates with floored t below 0.4.
4. No book candidate from this batch. Every arm's daily correlation with its EOM-1 proxy is below
   0.11 in absolute value.

Process notes: desk-v1 costs came from the batch-30 and batch-11 extracts (futures) and the private
table loader through `ustalpha.cashrv` (cash); no cost parameter is printed. Rulings C6 (duration-
chosen legs) and the strict no-fallback rule leave many DEMIN-1 events unpriced because the legs fall
below desk-v1's fitted size range; the maturity-chosen sensitivity loses more events to unbracketed
durations instead. Neither choice changes a verdict.
