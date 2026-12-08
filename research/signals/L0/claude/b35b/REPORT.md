# L0 batch 35, screen B (Claude, run claude-r1-20261208): QEEDGE-1, QEPOST-1, STRIPNET-1

## Rulings (written before any return was computed)

R1 Data and seal. FedInvest prices per window through windows.read_cash_prices (year partitions and dates filtered before loading); SOFR (EFFR before 2018-04-02) through financing.read_rates, which carries the same SOFR as data/macro/sofr.csv with release times; SOMA lending details through financing.read_seclending; front and next CTDs through cashrv.dated.read_survey_basis (basis/v1, per window). auctions.parquet is filtered to auction_date < 2025-01-01 and the master to first_auction_date < 2025-01-01. The operation files (fed_tsy_ops.csv for date, range, close and size; fed_tsy_ops_details.csv for CUSIP results) are filtered to operationDate < 2025-01-01 right after reading. mspd_strips.csv is filtered to record months <= 2024-11 (the 2024-12 statement is published in 2025-01). soma_tsy_weekly.csv and mspd_market.csv are not needed by these three rules and are not read. The run asserts that the latest price, rate, lending, basis, operation and MSPD date used is before 2025-01-01.

R2 Universe and marks. Nominal fixed-coupon non-callable notes and bonds (FedInvest MARKET BASED NOTE/BOND). Execution at eod_px of the session. A mark is usable when eod_px gives a finite dirty price, DV01 and modified duration (street yield, T+1 settlement on the bond calendar), buy_px was released by 13:00 New York that day, and |eod yield - buy yield| <= 10 bp (batch 18b spike rule). Every leg needs a usable mark on its entry session; a CUSIP without one is not a candidate that day.

R3 Sessions and windows. Offsets count FedInvest survey sessions of the window ('d-1' = the session before d, 'd+k' = k sessions after d). A trade belongs to the window of its entry session and must exit inside it ('edge' drop otherwise); an entry on a SIFMA early close is dropped. Operation day d must be a FedInvest session. Clusters: the operation date d (QEEDGE-1, QEPOST-1) and the MSPD month m (STRIPNET-1).

R4 Exit. The due session or the next three that are not early closes on which every leg has a usable mark; else the first of them on which every leg has an eod price (forced, counted); else dropped ('no_exit'). Daily marking: the trade is marked only on sessions on which every leg has a usable mark (its final session with an eod price), otherwise it carries its previous mark.

R5 Operations. A 'Fed coupon operation' is an Outright Coupon Purchase in fed_tsy_ops.csv with totalParAmtAccepted >= USD 100 million (the file carries no small-value label; OPS-1's rule). Range = [maturityRangeStart, maturityRangeEnd], inclusive, on maturity dates. For the outside-set rule of QEEDGE-1, 'any Fed coupon operation' is every Outright Coupon Purchase of any size. Assumptions applied as written (batch 35): the date and range are known by the eod of d-1 (2020-03-12..2020-04-30, when schedules were set day by day, is reported apart); CUSIP results are public at closeTime + 15 minutes. The file gives no announcement time, so neither assumption can be checked here; nothing found contradicts them (every coupon operation in 2019-2022 closes by 15:05).

R6 On-the-runs (batch 33 D's rule). New issue = nominal auction, not a reopening, round(term_years) in {2,3,5,7,10,20,30} (20 from 2020-05-01). Current on-the-runs on day t: per tenor the latest new issue auctioned on or before t, plus the previous one while the latest is not yet issued. 'Auctioned within 10 sessions' (both QE cards, and every bracket): any nominal auction (new or reopening) dated from the 10th session before the entry session to the entry session, or announced by the entry session and dated up to the scheduled exit.

R7 CTDs. Front or next CTD on entry session t = any ctd_cusip of the basis/v1 survey snapshot (all roots, contract_position front and next) on t or the four sessions before t (covers days with no basis row; conservative at CTD switches).

R8 QEEDGE-1 H1. Each Fed coupon operation on d and each edge e in {lo, hi} with (e - d) >= 1.1 x 365.25 days. Inside: lo <= maturity <= lo + 183 days (lower edge) or hi - 183 days <= maturity <= hi (upper edge). Outside: lo - 183 days <= maturity < lo, or hi < maturity <= hi + 183 days, and maturity not in the range of any coupon purchase operation dated on the sessions d-1, d or d+1. Both sets drop current on-the-runs, CUSIPs auctioned within 10 sessions, front or next CTDs, and CUSIPs whose latest listing in an operation dated before d was 'E'. Long the inside CUSIP nearest e (|maturity - e|, ties CUSIP order) with a usable entry mark, short the outside CUSIP nearest e, both at USD 3k DV01. Entry eod of d-1, exit eod of d. Event = edge (an identical pair on the same d from a second operation is counted once); daily net = sum of the day's edges (card); cluster = d.

R9 QEEDGE-1 secondaries and reports. S1: exit eod of d+3. S2: the two nearest inside CUSIPs long at 0.5 unit DV01 each against the two nearest outside short at 0.5 each (fewer than two on either side: dropped). 'Duration-matched' is read as equal DV01 per side, because both outside bonds lie on one side of both inside bonds and a four-bond duration match is not defined; the DV01-weighted duration gap is reported. Reports: path of H1 (entry d-1) to d, d+1, d+3, d+5 (gross); H1 without 2020-03-12..04-30; 20-year edges (15-25 years after d) and the rest; lower and upper edges; ex post, the share of inside legs bought on d and of outside legs listed on d. Placebo P (diagnostic): H1's rule on coupon purchases under USD 100 million (the 2022-2024 small-value operations).

R10 QEPOST-1 H1. Each Fed coupon operation on d; entry eod of d if closeTime <= 14:30, else eod of d+1; exit eod of d+5. Share = parAmountAccepted / outstanding, outstanding = sum of total_accepted_usd of the CUSIP's nominal auctions dated before d (includes SOMA add-ons). H = included ('I') CUSIPs with share >= 0.5% whose rank by share among the operation's included CUSIPs (descending, ties CUSIP order) is within the top ceil(n_included / 3). Z = included CUSIPs with par accepted 0. On the entry session both drop on-the-runs, CUSIPs auctioned within 10 sessions and front or next CTDs. Each h with a usable entry mark is paired with the z of nearest maturity (|gap| <= 365 days, ties CUSIP order) that has a usable entry mark, else h is dropped; a z may serve several h. Long h, short z, one unit of USD 3k DV01 each. Event = operation, its P&L the equal mean over its pairs; daily weight 1 / pairs of the operation; cluster = d.

R11 QEPOST-1 secondaries and reports. S1: only pairs whose z matures on h's maturity date. S2: exit eod of d+20. Reports: CRES control (R12); cumulative gross path from entry to d+1..d+20 (from S2's trades); H1 without 2020-03-12..04-30; heavy CUSIPs and pairs per operation.

R12 CRES control (QEPOST-1 H1). On each entry session, a dirty-price NSS fit (cashrv.curve.fit_nss, standard tau grid, equal hedge-bucket weights) to that session's survey (buy_px released by 13:00) of nominal non-callable notes and bonds 1.5-30 years, current on-the-runs excluded; residual positive = cheap. Pair spread = r_h - r_z. OLS of pair net on the spread (pairs pooled), slope and intercept with t clustered by d. The 11:30 survey may precede the close on entries at d: a diagnostic, not a rule.

R13 STRIPNET-1 H1. MSPD table V rows with security_class1_desc Treasury Notes or Treasury Bonds (TIPS rows dropped); the underlying CUSIP is security_class2_desc; month m = record_date. NS_m = (portion_stripped_m - portion_stripped_(m-1)) / outstanding_m, undefined when outstanding_m differs from outstanding_(m-1) or m-1 is missing (reopened or new in m). Assumed usable from the 6th FedInvest session of m+1 (unverified; no release calendar is held): entry eod of that session, exit eod of the 6th session of m+2. Universe on the entry session: a usable mark, maturity >= 5 x 365.25 days after entry, not a current on-the-run, not a front or next CTD. Long NS >= +0.5%, short NS <= -0.5%, each against its strict cash bracket (R16) with the opposite sign; one unit on the traded CUSIP. Event = position (CUSIP-month); cluster = month m; daily weight 1 / positions of the month (so a month's daily sum is the month's mean position P&L). t on monthly means and CR1 by month.

R14 STRIPNET-1 secondaries. S1 (twins): per maturity date with at least two universe CUSIPs with NS defined, long the highest NS and short the lowest (one unit each) when the gap is >= 0.5 pp (ties CUSIP order). S2: signal NS3 = NS_m + NS_(m-1) + NS_(m-2), all three defined, same thresholds and bracket as H1. Sensitivity H1dur (declared now, before any return, because batch 33 found the maturity bracket often fails to bracket duration): H1 with the duration-chosen bracket of batch 33 D's A2 (largest duration below, smallest above, excluding CUSIPs maturing on the traded CUSIP's date); never decides. Diagnostics: the NS month-to-month cross-sectional correlation and persistence of signal CUSIPs (flow only); long and short positions apart.

R15 P&L. Each leg sized at entry in DV01 (one-bp bump of the entry eod yield, fixed for the trade). Leg return per unit DV01 = (dirty price change + coupons with entry settle < coupon date <= mark settle - entry dirty price x ACT/360 SOFR over the nights between the T+1 settlement dates) / entry DV01; a short leg earns that financing (GC). Results are bp of yield per unit DV01 of the traded or long CUSIP (USD = bp x 3,000).

R16 Strict cash bracket (batch 21, as batch 33 D's R5). On the entry session, among usable nominal notes and bonds with >= 1 year to maturity not excluded: the latest maturity strictly before the traded CUSIP's and the earliest strictly after (ties CUSIP order); DV01 shares summing to 1 that match the traded CUSIP's modified duration (pnl.bracket_weights). Duration not bracketed: dropped ('bracket_duration'); a hedge order outside the desk-v1 fitted size range: dropped ('size'); no single-bond fallback. Bracket exclusions: the traded CUSIP, current on-the-runs, CUSIPs auctioned within 10 sessions, front or next CTDs.

R17 SOMA fee (batch 18c). Every short cash leg is charged its SOMA lending weighted-average fee above 5 bp a year (ACT/360 on its entry dirty price) for every financed night whose effective operation date (latest on or before the night, at most 3 calendar days earlier, published by the end of its own New York day) lists the CUSIP. Decisions use this 'fee' version; the GC version (no charge) is the upper bound.

R18 Costs. desk-v1 at USD 3k DV01 per order through pnl.OrderCosts: each leg one order at entry and one at exit at its own share of USD 3k DV01 and its own cash bucket (curve.cash_bucket of remaining maturity on the order date). Stress: all costs doubled. Only the ratio gross / round trip is reported; no cost parameter is printed.

R19 Statistics. Event P&L = mean over the event's trades. Reported per window: events, trades, dates (clusters), gross and net per event (fee and GC), t clustered by date (CR1 over events) and t over cluster means, the daily series (every window session, zero when flat) with batch 18b's floored t (SE = max of iid, NW10, NW21), by entry year, top-5 share (best five event nets / total), 2x-cost stress, the one-session delay check, and the daily correlation with a cash EOM-1 proxy (long the usable note nearest 5 years to maturity from the eod three sessions before a month's last session to that session's eod, unhedged).

R20 Delay check. Entry and exit one session later; the event-defining sets (operation ranges, earlier 'E' flags, H and Z membership, NS signals) are unchanged; the legs are re-selected on the delayed entry session by the same rule (marks, on-the-runs, recent auctions, CTDs).

R21 L0 gates (batch 18 section 5, development, fee version, H1 decides): (1) floored daily t >= 2.0; (2) power t x sqrt(2/3) >= 2.0; (3) net positive in at least two of 2018-2020 (daily series by calendar year) and no year above 60% of development net; (4) gross per event >= 3 x mean round trip; (5) delayed net per event > 0. Under 100 development events (edges, operations, CUSIP-months) cannot pass on t alone. Holm over H1, S1, S2 per card on one-sided floored-t p-values, reported only.

R22 Book admission (batch 16): net > 0 in development and validation; development floored t >= 1.0; daily mean without the five best days > 0 in both; no year above 40% of development or 60% of validation net; |EOM-1 proxy correlation| < 0.3 in development. STRIPNET-1 also needs recent net > 0 (batch 31). QEEDGE-1 and QEPOST-1 have no recent events of size and are judged on development and validation (batch 35): passing makes them only a conditional-sleeve candidate for an L1 study on Treasury buybacks.

## Run

`USTALPHA_DATA_DIR=<ust-alpha>/data uv run --locked python research/signals/L0/claude/b35b/run_b35b.py`
(run id `claude-r1-20261208`, cost `desk-v1`, code sha256 `1a0e8a02...a1ef`, the same hash as in
`trials.jsonl`). The rulings above were written to this file and to `results.json` before any
trade was simulated. A first full pass stopped in a diagnostic (the CRES control) after the trade
statistics had been computed; the fix touched only that function, and the second pass (after
`ruff format`, the run of record) reproduced every printed number. Seal: the latest price, rate,
lending and basis dates loaded are 2020-12-31, 2022-12-30 and 2024-12-31 (rates one session
earlier); operation rows and MSPD months are filtered before use (tested). `make check` passes.

Public-time assumptions (batch 35): no evidence was found against any of them, and none could be
checked. The operation file has no announcement time, so "the range is known at the eod of d-1" is
applied as written, with 2020-03-12..04-30 reported apart. Every 2019-2022 coupon purchase closes
by 15:05. No MSPD release calendar is held, so the "6th session of m+1" date is also an assumption.

## Results

Each cell gives events (dates or months), gross and net bp per event, t clustered by date (CR1)
and the floored daily t. This is the decision version: the SOMA fee is charged, at desk-v1 and
USD 3k DV01. The SOMA fee came to under 0.0001 bp an event in every arm, because the shorted
CUSIPs were almost never lent above the 5 bp floor. The GC version therefore equals the fee
version to three decimals.

| card / arm | development 2018-2020 | validation 2021-2022 | recent 2023-2024 |
|---|---|---|---|
| QEEDGE-1 H1 (d-1 to d) | 131 (98), -0.03 / -0.10, t -1.06 / -1.00 | 195 (156), -0.04 / -0.11, t -2.64 / -2.07 | no events |
| QEEDGE-1 S1 (to d+3) | 131 (98), -0.02 / -0.08, t -0.80 / -0.51 | 195 (156), -0.04 / -0.11, t -2.56 / -1.42 | no events |
| QEEDGE-1 S2 (two-sided) | 127 (97), -0.07 / -0.12, t -2.17 / -1.96 | 171 (136), -0.03 / -0.09, t -2.20 / -1.78 | no events |
| QEEDGE-1 P (small-value placebo) | 0 | 4 (3), +0.29 / +0.22 | 19 (14), -0.01 / -0.08, t -0.63 / -0.63 |
| QEPOST-1 H1 (d to d+5) | 290 ops (198), -0.11 / -0.17, t -3.41 / -1.24 | 196 (191), -0.02 / -0.10, t -3.09 / -1.99 | no events |
| QEPOST-1 S1 (twins) | 170 (128), -0.07 / -0.13, t -1.48 / -0.79 | 95 (95), -0.01 / -0.08, t -1.48 / -0.64 | no events |
| QEPOST-1 S2 (to d+20) | 280 (188), -0.27 / -0.34, t -3.09 / -1.26 | 196 (191), +0.04 / -0.03, t -0.54 / -0.29 | no events |
| STRIPNET-1 H1 | 98 positions (30 months), +0.02 / -0.05, t -1.08 / -0.69 | 45 (18), +0.01 / -0.07, t -1.83 / -0.66 | 43 (13), -0.04 / -0.11, t -2.52 / -0.47 |
| STRIPNET-1 S1 (twins) | 58 (26), +0.11 / +0.05, t +0.42 / +0.20 | 29 (18), +0.20 / +0.12, t +0.28 / +0.31 | 53 (22), +0.23 / +0.14, t +0.69 / +0.98 |
| STRIPNET-1 S2 (3-month NS) | 199 (35), -0.01 / -0.08, t -2.62 / -1.10 | 80 (22), +0.02 / -0.06, t -1.88 / -0.29 | 71 (14), -0.06 / -0.14, t -3.14 / -0.94 |
| STRIPNET-1 H1dur (sensitivity) | 160 (33), +0.06 / -0.01, t -0.13 / +0.37 | 81 (23), +0.22 / +0.14, t +0.88 / +0.18 | 125 (22), +0.15 / +0.08, t +0.73 / +0.66 |

Net per event by entry year (H1):
- QEEDGE-1: 2019 -0.38, 2020 -0.02; 2021 -0.11, 2022 -0.13.
- QEPOST-1: 2019 -0.03, 2020 -0.19; 2021 -0.10, 2022 -0.03.
- STRIPNET-1: 2018 -0.14, 2019 -0.09, 2020 +0.20; 2021 -0.04, 2022 -0.10; 2023 -0.08, 2024 -0.15.

Top-5 share is undefined for every H1 because the total net is not positive. The H1 2x-cost nets
are -0.16, -0.24 and -0.12 bp in development, and the one-session delayed nets are -0.10, -0.18 and
-0.06 bp. Gross divided by the round trip is negative for QEEDGE-1 and QEPOST-1 and 0.21 for
STRIPNET-1. Daily correlations with the cash EOM-1 proxy all lie between -0.06 and +0.13.
Correlations between the three H1 daily series lie between -0.02 and +0.07. Holm (reported only):
every adjusted p-value is 1.0.

### Gates

- **L0 (development, H1).** All three cards fail all five gates: floored t, power, year signs,
  gross >= 3x the round trip, and delay. STRIPNET-1 H1 has 98 development positions, so it is also
  underpowered (fewer than 100 events).
- **Book admission.** QEEDGE-1 and QEPOST-1 fail as conditional sleeves (net < 0 in both windows).
  STRIPNET-1 fails as a book candidate, and its recent net is negative. The only arms with net > 0
  in all three windows are STRIPNET-1 S1 (twins) and the H1dur sensitivity. Neither may decide.
  Both are also weak:
  - S1 has floored t 0.20-0.98, is underpowered (58 development events), loses in 2019 and 2020,
    and fails the ex-best-five-days and year-share checks.
  - H1dur has development net -0.01, and its delay check is negative in development and recent.

### What the screen found (diagnostics, no decisions)

- **QEEDGE-1.**
  - The rule's exclusions remove most edges. Of about 570 development edge intents, 131 are
    priced. The "outside not covered by an operation on d-1..d+1" rule alone kills about 260,
    because the 2020 programme bought adjacent buckets on consecutive days. The earlier-'E' rule
    kills most 20-year edges: only 1 priced in development, against 64 in validation.
  - The inside CUSIP nearest the edge was actually bought on d in only 28-31% of edges.
  - There is no flow effect at the edge. The path from d-1 is flat to d+5 in development (-0.02 to
    -0.07 bp) and negative in validation (-0.12 bp at d+5, t -2.6).
  - Upper edges lose: net -0.24 bp (t -2.1) in development and -0.17 bp (t -2.8) in validation.
    Lower edges are about zero.
  - March-April 2020 has only 6 events. Without them, development net is -0.09 bp.
- **QEPOST-1.**
  - Development is dominated by March-April 2020: 120 of 290 operations, net -0.41 bp, t -4.9.
    Without that period, development net is -0.004 bp and validation is still -0.10 bp (t -3.1).
  - Of the 523 heavy CUSIPs without a usable entry mark in development, 443 date from spring
    2020. All of them had an eod price and a released survey; they failed the 10 bp eod-survey
    spike rule.
  - The CRES control reverses the card's sign. The fitted-residual spread at entry predicts the
    pair (slope +0.28 per bp, t 4.4 in development; +0.05, t 1.5 in validation). The part it does
    not explain is negative: intercept -0.30 bp (t -5.0) and -0.11 bp (t -3.1). Bought CUSIPs
    cheapen against rejected ones after the operation, apart from residual reversion.
  - In development the gross path rises to +0.05 bp at d+2, then falls to -0.29 bp at d+20.
  - The median operation has 17 (development) and 9 (validation) heavy CUSIPs and yields 4 and 3
    priced pairs.
- **STRIPNET-1.**
  - Net stripping is only weakly persistent. The month-to-month cross-sectional correlation of NS
    is 0.13-0.19, and 28-35% of signal CUSIPs repeat with the same sign.
  - The registered maturity bracket prices only about 1 in 8 signal positions. Long-end hedge legs
    under half the DV01 fall outside the desk-v1 fitted size range (186 dropped in development), and
    many brackets do not bracket duration (412). The duration bracket prices more positions (160),
    but development is still flat.
  - Shorts (reconstituted CUSIPs) lose in recent: -0.18 bp, t -2.8.

## Verdict (screen B)

Rejected at L0. No arm is a book or conditional-sleeve candidate.

- **QEEDGE-1:** no edge effect, negative in both windows.
- **QEPOST-1:** the opposite sign once March 2020 and residual reversion are accounted for.
- **STRIPNET-1:** flat to negative in every window. The positive twin and duration-bracket arms are
  underpowered, concentrated and cannot decide.

Nothing here supports the buyback L1 route for the QE cards.
