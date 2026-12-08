# L0 batch 34, screener B (Claude, run `claude-r1-20261208`): SETMOM-1, DEMIN-1, DLVSTAT-1

Second independent implementation, written from `batch_2026-12-08_b34_setmom.md`, CARDS.md Rank 1
(the SETREV-1 signal), CARDS_round2.md Ranks 7 and 8 and its section 2, and batch 31's common
rules. Screener A's folder (`claude/b34a/`) was not read. Batch 31's screen B was read for its clock
conventions only. Script `run_b34b.py`, tests `test_run_b34b.py`, aggregates in `results.json`,
trial rows in `trials.jsonl`. Aggregates only: no price level, no trade ledger, no cost parameter.

## Rulings (written 2026-12-08 before any return was computed)

Counts of events built from the master and the CME basket rules (no price) were looked at before
these rulings were fixed (ruling 21); no return, P&L or price change was computed.

### Shared

1. **Seal.** The 1-second futures readers open partitions `year <= 2024` only and filter rows to
   sessions on or before 2024-12-31 before conversion. Cash, funding, SOMA lending and 11:30 futures
   marks are read only through `ustalpha.cashrv` readers, which refuse dates outside the named
   window and every date from 2025-01-01. Calendars are cut at 2024-12-31. The run records the
   latest date of every source and fails if any is on or after 2025-01-01.
2. **Windows.** SETMOM-1: development 2010-06-07..2018-12-31 (contaminated, reported only),
   validation 2019-2022, recent 2023-2024. DEMIN-1 and DLVSTAT-1: development 2018-01-02..2020-12-31,
   validation 2021-2022, recent 2023-2024. Each cash window is its own market: a trade must enter
   and exit inside its window (a trade whose exit would fall after the window end is dropped and
   counted), and look-backs read only that window's sessions.
3. **Costs.** `desk-v1` at USD 3k DV01 per order. Futures: ZN from the batch-30 extract
   (`data/studies/l0b30/desk_cost.toml`), checked equal to the private table; UB (absent from the
   extract) from the private table through `desk_cost.load()`. Cash: `ustalpha.cashrv.pnl.OrderCosts`
   on the private table (each leg at its share of 3k in its own bucket). No parameter is printed or
   written. Stresses: futures, one tick of the contract per side plus USD 1.25 per contract per side
   (replaces desk-v1), and 2x desk-v1; cash, 2x desk-v1 (net = gross - 2 x cost), and beside it the
   engine's stressed cost (spring-2020 doubling, survey half spread).

### SETMOM-1

4. **Price at T.** P(T) = close of the last 1-second bar with volume of the session's front contract
   whose start is strictly before T, in the same session (batch 31 clock rule; "the last trade at or
   before 14:59:59" uses bars starting up to 14:59:58; "the last trade of the bar ending 15:00:30"
   is P(15:00:30)). A session missing a needed price is skipped for that arm.
5. **Contract.** Front = `front_id` of `rolls_volume.parquet` for the session (set from earlier
   volume, so causal); every price of a trade comes from one session and one contract, so no trade
   crosses a roll.
6. **Units.** P&L in bp of yield per USD 3k DV01 = position x (P_exit / P_entry - 1) x 1e4 / D, with
   D = 6.3 (ZN) and 22 (UB) (REL-1 proxies). The signal s = the same transform of P(14:55:00) to
   P(14:59:59).
7. **Eligible sessions.** Batch 31 screen B's common list: scheduled FOMC days; SIFMA early closes
   (rule list) and sessions whose last ZN front bar starts before 16:30; full-closure eves (next
   weekday a federal holiday, Good Friday, or a weekday without a ZN session); sessions on
   bond-market closures; the data-quality days 2014-10-03, 2020-02-27, 2020-02-28, 2020-06-30. Plus
   month-end E-3..E (the last four ZN sessions of each month), as screen B read the SETREV-1 card.
8. **z-score.** sd (ddof 1) of s over the previous 60 eligible sessions of the same root where s is
   defined, today excluded, exactly 60 required. UB (S2) uses UB's own s and history on the same
   eligible set.
9. **Trade.** Trade if |z| >= 2; position +sign(s) (follow the push). Entry P(15:00:30). Exit
   P(16:00:00) for H1 and S2, P(15:30:00) for S1. Diagnostics, not decisions: entry 60 s late
   (P(15:01:00)) on H1; H1 with exit P(15:15:00) (the mirror of SETREV-1 H1).
10. **Statistics.** Daily series = net summed per ZN session over every ZN session of the window
    (zero when no trade); floored t = mean / max(iid SE, Newey-West Bartlett lag 10, lag 21). Event
    t = per-trade iid t (one trade per session). Top-5 share = the five best trades' share of the
    window's net sum. By year, long and short apart.
11. **Pass rule (batch 34, replaces the L0 development gates):** validation net > 0 with floored daily
    t >= 2.0; validation gross >= 3x the desk round trip; recent net > 0. The one-tick stress is
    reported. The development L0 gates (PROCESS section 1) are computed and reported only.
12. **Book admission** (batch 31 with validation standing in for development): validation net > 0,
    validation floored t >= 1.0, validation net without its five best sessions > 0, no calendar year
    above 40% of validation net; recent (in validation's place) net > 0, net without its five best
    sessions > 0, no year above 60% of recent net; |daily correlation with the EOM-1 proxy| < 0.3 on
    validation and recent together; recent net > 0.
13. **EOM-1 proxy.** Long ZN one unit from P(15:00) of E-3 to P(15:00) of E, booked daily (returns of
    E-2, E-1 and E on that day's front contract against the same contract's previous-session
    P(15:00); missing = zero), gross, on the ZN session calendar (batch 31 screen B ruling 18). For
    the cash cards it is read on the FedInvest dates (a date without a ZN session = zero).

### DEMIN-1

14. **Universe.** The 13:00 survey rows of `curve.survey_universe` (MARKET BASED NOTE or BOND, not
    callable, 1.5-30 years left, `buy_px` public by 13:00), without stale rows (the library flag: the
    same `buy_px` as the previous survey while the bucket future moved at least 2 bp by 11:30),
    without the current, first off-the-run and when-issued issues of each tenor
    (`curve.excluded_issues`; specials), and with at least two full years left.
15. **Full years and threshold.** n = number of whole years from the T+1 settlement date to maturity
    (anniversary count). T = 100 - 0.25 n. Side: above when `buy_px` > T (the discount is de minimis),
    below when `buy_px` <= T (the discount is taxable market discount).
16. **OID exclusion.** For every auction of the CUSIP dated on or before the session (original and
    reopenings) the auction price is computed from `high_yield_pct` and the coupon at its issue date
    (`cash.price_from_yield`). If any is below 100 - 0.25 x whole years from that issue date to
    maturity, the CUSIP is left out of H1, S1, S2 and the hedge pools. Auctions without a high
    yield are not grounds for exclusion (counted).
17. **Event.** Session t is an event for CUSIP c when c has an eligible row at t and on each of the
    10 previous FedInvest sessions, its side at t differs from its side on all 10 of them. A step in n
    at a maturity anniversary can make an event; such events are kept and counted apart.
18. **Trade.** Down-crossing: short c; up-crossing: long c; USD 3k DV01. Entry `eod_px` of the event
    session (a full session; an early close is skipped), due 10 FedInvest sessions later (the
    engine exits at the first full session on or after the due date with clean marks).
19. **Hedge.** Batch 21's strict cash bracket: pool = the same day's eligible rows (ruling 14, OID
    issues removed, c removed) at least 0.5 points from their own threshold on the side opposite to
    c's new side (down-crossing: `buy_px` >= T + 0.5, held long; up-crossing: `buy_px` <= T - 0.5,
    held short); the nearest shorter and the nearest longer remaining maturity; DV01 shares that
    match c's DV01 and modified duration (`pnl.bracket_weights`). No bracket, or c's duration
    outside it: skipped (counted).
20. **Secondaries.** S1 = H1's up-crossing events only. S2: two eligible issues (rulings 14 and 16)
    with the same maturity date straddle when one is below T and the other above. Event = the first
    session of a straddle when both are eligible on that session and on each of the 10 previous
    sessions, none of which straddled. Long the below twin, short the above twin, DV01-neutral
    (one leg each at 3k), held 20 sessions.

### DLVSTAT-1

21. **Roots.** The six desk roots ZT, ZF, ZN, TN, ZB, UB. Z3N (three-year note futures) is not in
    `desk-v1`, not in the basis panel, and not among the card's examples. Check against the card's
    event table (master and CME rules, no price, no CTD exclusion): six roots give 72 / 48 / 54
    entrants (card: 69 / 46 / 47, after CTD exclusion), seven roots 117 / 95 / 101.
22. **Dates.** Every quarterly contract month M whose first notice day (`roll2.first_notice_day`)
    falls in the window. Entry = the 12th FedInvest session before FND (FND-12), due = the session
    before FND (FND-1); both in the window; an early-close entry is skipped.
23. **Baskets.** `basis.deliverable_basket` on the master restricted to issues dated on or before the
    entry session (auctions announced before it), for M (front) and M+3 (next); front membership also
    needs `eligible_from` on or before M's last delivery date. Entrant = a note in some root's next
    basket and no root's front basket. Leaver = a note in some front basket and no next basket.
    CTDs excluded: every `ctd_cusip` of the 11:30 survey basis rows (front and next, every root)
    public by 13:00 on the entry session. A traded note needs an eligible row (ruling 14 without the
    two-full-year rule).
24. **Never-deliverable.** A nominal note or bond is never-deliverable when, for every root whose
    type and original-term rule admits it (ZT, ZF: notes of original term <= 5y3m; ZN, TN: notes of
    original term <= 10y; ZB, UB: bonds), it matures before the next contract month plus that root's
    minimum term. It is then in no front or next basket and cannot enter a later one. Hedge pool =
    the day's eligible rows (ruling 14 without the two-year rule) that are never-deliverable, minus
    CTDs, the day's entrants and leavers and the traded note. Bracket as ruling 19.
25. **Secondaries.** S1: entrants with a never-deliverable eligible issue of the same maturity date
    (a twin; if several, the nearest in modified duration, then CUSIP), hedged one for one in DV01
    with the twin. S2: leavers, short, against a long never-deliverable bracket.
26. **Carry.** Long legs financed at SOFR (EFFR before SOFR's first publication, library rule);
    short legs earn general collateral (upper bound). Beside it, every short leg is also charged its
    SOMA lending fee above the 5 bp floor (`financing.soma_charges`, 13:00 cutoff). The GC result is
    the headline, as the card states.

### Cash statistics and gates

27. **Statistics.** Daily net = the sum of the open trades' daily P&L over every FedInvest session of
    the window (zero when flat); floored t as ruling 10 (`cards.se_floor`). Event t = iid t of the
    per-date mean net per trade across event dates (errors clustered by date). Net per event = mean
    per trade. Top-5 share as ruling 10. By year of entry.
28. **L0 gates** (batch 18 section 5, development): floored t >= 2.0; power t >= 2.45; net > 0 in at
    least two of 2018, 2019, 2020 and no year above 60% of development net; gross per trade >= 3x the
    mean round trip; one-session delay (entry and exit one session later, same hedge) keeps net > 0.
    DLVSTAT-1 has 12 development dates and is underpowered by construction.
29. **Book admission** (batch 31): development and validation net > 0; development floored t >= 1.0;
    net without the five best sessions > 0 in each; no year above 40% (development) or 60%
    (validation) of the window's net; |daily correlation with the EOM-1 proxy| < 0.3 on development
    and validation together; recent net > 0.
30. **Multiple testing.** Holm over each card's two secondaries on the two-sided p of the decision
    window's floored t (validation for SETMOM-1, development for the cash cards); H1 alone decides.

## Results

Run 2026-12-08 (code sha256 `6004b796...`, in `results.json`). Latest date read: 2024-12-31 for the
1-second bars and each cash source; the seal held. Net is at `desk-v1`, USD 3k DV01 per order.
"Event t" is per trade (SETMOM-1) or per event date (cash cards); "daily t" is the floored daily
t (ruling 10). Long legs SOFR, short legs GC (the SOMA-fee version moves no cash figure by more
than 0.002 bp).

### SETMOM-1 (decision on validation and recent; development contaminated)

SETMOM-1 calendar: 3,753 ZN sessions; 420 removed by the common list, 598 more by month-end; 2,735
eligible.

| arm | window | trades | gross bp | net bp | event t | daily t | 1-tick net bp | 2x cost net bp | top-5 share |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| H1 ZN to 16:00 | development | 76 | +0.31 | +0.26 | 1.90 | 1.47 | -0.12 | +0.20 | 0.82 |
| H1 | validation | 49 | +0.04 | -0.01 | -0.04 | -0.04 | -0.38 | -0.07 | n/a (net < 0) |
| H1 | recent | 23 | -0.03 | -0.08 | -0.42 | -0.42 | -0.51 | -0.14 | n/a |
| S1 ZN to 15:30 | development | 76 | +0.19 | +0.14 | 1.52 | 1.36 | -0.23 | +0.09 | 1.02 |
| S1 | validation | 49 | -0.04 | -0.10 | -0.58 | -0.47 | -0.46 | -0.15 | n/a |
| S1 | recent | 23 | -0.20 | -0.26 | -2.33 | -1.88 | -0.68 | -0.31 | n/a |
| S2 UB to 16:00 | development | 91 | +0.32 | +0.27 | 2.39 | 2.10 | +0.13 | +0.23 | 0.74 |
| S2 | validation | 53 | +0.67 | +0.62 | 2.08 | 1.21 | +0.51 | +0.57 | 0.95 |
| S2 | recent | 21 | +0.10 | +0.05 | 0.25 | 0.24 | -0.13 | +0.00 | 5.4 |

By year (net bp per trade). H1 validation: 2019 +0.32, 2020 -0.09, 2021 -0.46, 2022 +0.22; recent
2023 +0.11, 2024 -0.19. S2 validation: 2019 +0.04, 2020 +2.03, 2021 -0.44, 2022 +0.51 (2020 is 93%
of the window's net); recent 2023 +0.41, 2024 -0.18. In development the push continued mostly in
2010-2015 (H1 2016-2018 all negative).

Diagnostics: H1 with a 60-second later entry: validation -0.02, recent +0.03. H1 with exit 15:15 is
the exact mirror of batch 31 screen B's SETREV-1 H1 gross in every window (development -0.036,
validation +0.161, recent -0.245 bp), a cross-check of the two implementations.

| arm | pass rule (val net > 0, val daily t >= 2, val gross >= 3x RT, recent net > 0) | book admission | recent net > 0 | EOM-1 r (val+recent) |
|---|---|---|---|---|
| H1 | fails all four | no | no | +0.00 |
| S1 | fails all four | no | no | +0.00 |
| S2 | fails on daily t (1.21) only | no (2020 is 93% of validation; recent without its best 5 sessions < 0; year shares) | yes (+0.05) | -0.00 |

Holm over S1 and S2 (validation daily t): adjusted p 0.64 and 0.45.

### DEMIN-1 and DLVSTAT-1 (cash windows)

| arm | window | trades | dates | gross bp | net bp | event t | daily t | 2x cost net | delay net | top-5 share |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| DEMIN H1 crossings | development | 111 | 44 | +0.19 | +0.13 | 1.29 | 0.67 | +0.08 | +0.02 | 0.46 |
| DEMIN H1 | validation | 37 | 26 | +0.19 | +0.13 | 0.90 | 0.11 | +0.08 | +0.13 | 1.57 |
| DEMIN H1 | recent | 60 | 39 | -0.06 | -0.11 | -0.81 | -0.08 | -0.17 | +0.06 | n/a |
| DEMIN S1 up only | development | 87 | 29 | +0.26 | +0.20 | 1.80 | 0.89 | +0.15 | +0.03 | 0.39 |
| DEMIN S1 | validation | 15 | 11 | +0.06 | +0.01 | 0.09 | 0.01 | -0.05 | -0.02 | 41 |
| DEMIN S1 | recent | 11 | 11 | +0.00 | -0.06 | -0.26 | -0.06 | -0.13 | +0.04 | n/a |
| DEMIN S2 twins | development | 58 | 34 | +0.05 | -0.01 | 0.07 | -0.03 | -0.07 | -0.13 | n/a |
| DEMIN S2 | validation | 57 | 35 | +0.13 | +0.07 | -0.19 | 0.06 | +0.01 | -0.36 | 3.3 |
| DEMIN S2 | recent | 52 | 29 | -0.09 | -0.16 | -0.49 | -0.14 | -0.23 | +0.08 | n/a |
| DLVSTAT H1 entrants | development | 63 | 12 | -0.04 | -0.09 | -0.74 | -0.23 | -0.15 | -0.13 | n/a |
| DLVSTAT H1 | validation | 35 | 8 | +0.07 | +0.01 | -0.02 | 0.02 | -0.05 | -0.18 | 16 |
| DLVSTAT H1 | recent | 32 | 8 | -0.01 | -0.07 | 0.27 | -0.07 | -0.13 | +0.08 | n/a |
| DLVSTAT S1 twin | development | 46 | 12 | +0.08 | +0.01 | -0.18 | 0.02 | -0.06 | -0.19 | 28 |
| DLVSTAT S1 | validation | 30 | 8 | -0.11 | -0.18 | -0.60 | -0.14 | -0.25 | -0.03 | n/a |
| DLVSTAT S1 | recent | 28 | 8 | -0.29 | -0.36 | -0.97 | -0.19 | -0.42 | -0.39 | n/a |
| DLVSTAT S2 leavers | development | 63 | 12 | +0.03 | -0.03 | -0.08 | -0.05 | -0.09 | -0.05 | n/a |
| DLVSTAT S2 | validation | 37 | 8 | +0.58 | +0.52 | 2.01 | 0.79 | +0.46 | +0.63 | 0.65 |
| DLVSTAT S2 | recent | 42 | 8 | +0.17 | +0.11 | 0.12 | 0.16 | +0.05 | +0.38 | 2.4 |

By year (net bp per trade). DEMIN H1: 2018 -0.05 (16 trades), 2019 +0.16 (95), 2020 no event
priced (prices far above every threshold); 2021 +0.07 (3), 2022 +0.14 (34); 2023 -0.09, 2024 -0.12.
The short side (down-crossings, the tax mechanism's sell) lost in development (-0.12 bp, 24 trades)
and recent (-0.12, 49); the long side carried development. DLVSTAT H1: 2018 +0.08, 2019 -0.09, 2020
-0.28; 2021 +0.28, 2022 -0.31; 2023 -0.10, 2024 -0.03.

Gates. No cash arm passes L0 (batch 18 section 5): DEMIN H1 fails t (0.67), power and the year
rule (only 2019 positive; 2019 is 105% of net) and passes gross (3.4x) and delay; DLVSTAT H1 fails
every gate (net negative; 12 development dates, underpowered as registered). Book
admission: none (DEMIN H1 fails development t, both ex-best-5 checks, year shares and recent net;
DLVSTAT S2's validation +0.52 sits on 8 dates with a negative development and ex-best-5 sum, EOM-1
r -0.17). EOM-1 proxy correlations: every |r| <= 0.08 except DLVSTAT S2 (-0.25 development, -0.17
pooled). Holm (development daily t): DEMIN S1 0.75, S2 0.98; DLVSTAT S1 and S2 1.00.

Event construction (counts). DEMIN-1 events (crossings after 10 sessions on the other side):
262 / 272 / 316 (up 161 / 76 / 149); 1-2 per window at an anniversary step; 23-43 CUSIPs out for OID.
The strict bracket (nearest maturity each side, then a duration match) prices fewer than half:
the engine refused 73 / 127 / 149 with c's duration outside the bracket and 40 / 49 / 58 with a
hedge leg below the desk table's fitted size. DLVSTAT-1: 6 entrants and about 10-12 quoted leavers
per contract month; no entrant or leaver was a CTD; 72 / 48 / 54 entrants, 63 / 35 / 32 priced; a
never-deliverable twin exists for 46 / 30 / 31 of them.

### Decision (screen B)

All three cards fail. SETMOM-1: the continuation seen in development (where it was found) does not
hold for ZN in validation (net -0.01 bp, t -0.04) or recent (-0.08); the UB secondary is positive
in both (validation +0.62 bp, recent +0.05) but its validation daily t is 1.21, one year (2020) is
93% of it, and it is a secondary. DEMIN-1: a small positive net in development and validation from
long up-crossings (t 0.67 and 0.11), negative in recent; no gate passes. DLVSTAT-1: no deliverability
premium on entry (development net -0.09 bp); the leavers' validation result (+0.52 bp, 8 dates) is
not supported by development. No book candidate.
