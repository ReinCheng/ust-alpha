# L0 batch 35: QEEDGE-1, QEPOST-1, STRIPNET-1 (screener A)

Screener A (Claude background agent), run id `claude-r0-20261208`, cost `desk-v1` at USD 3k DV01 per
order. Rules: `research/signals/L0/batch_2026-12-08_b35_qe.md`,
`research/ideas/gap_scan_2026-12-08/CARDS_round3.md` (Rank 1, Rank 2, Rank 3 and section 2) and the
common rules of `batch_2026-12-08_b31_clocks.md`. Code: `run_b35a.py` (its sha256 is in
`trials.jsonl`). Tests: `test_run_b35a.py` (seal, timing, direction). Every number is in
`results.json`. Written without reading screener B's folder (`b35b`). P&L is in yield bp per unit of
the traded CUSIP's USD 3k DV01. Only aggregates appear here, no prices.

**Verdict: all three cards are rejected at L0. No variant is a book candidate.**

- **QEEDGE-1** (the CUSIP just inside a Fed purchase range against the one just outside, d-1 to d):
  no flow effect at the edge. Gross is +0.00 bp per edge in development and -0.03 in validation.
  Net is -0.06 and -0.11. The validation loss is significant (cluster t -2.57, floored daily t
  -2.03). The inside leg was bought by the Fed on only 27-32% of edges.
- **QEPOST-1** (after the results, heavily bought CUSIPs against included CUSIPs the Fed did not buy,
  d to d+5): no effect. Gross is -0.04 and -0.00. Net is -0.11 and -0.08 (cluster t -2.41 and
  -2.25; floored daily t -0.44 and -1.18). The CRES-1 control shows that pair P&L rises with the
  bought CUSIP's cheapness at entry (residual reversion). With that held constant, the "bought"
  label itself loses (intercept -0.29 bp, t -5.0 in development).
- **STRIPNET-1** (long CUSIPs being stripped and short CUSIPs being reconstituted, monthly, against
  a strict cash bracket): net is negative in all three windows (-0.15 / -0.12 / -0.10 bp per
  position). It fails batch 31's "recent net > 0". The duration-bracket sensitivity prices every
  signal and gives the same answer (-0.09 / +0.00 / -0.07).
- QE cards in 2023-2024: there are no events. The file holds 15 coupon purchases in 2023-2024, all
  small-value (the largest is USD 75 million). Batch 35 exempts these cards from the recent check;
  they fail on development and validation anyway.

## Summary table (decision version: SOMA fee charged; bp per event)

"Events" are edges (QEEDGE-1), operations (QEPOST-1) or months (STRIPNET-1). "Trades" are priced
pairs or positions. "t (cl)" is cluster-robust by date (by month for STRIPNET-1). "Floored t" is the
daily-ledger mean divided by the largest of the iid, NW10 and NW21 standard errors.

| card / variant | window | trades / events / dates | gross | net GC | net fee | t (cl) | floored t | 2x cost | delay net |
|---|---|---|---|---|---|---|---|---|---|
| QEEDGE-1 H1 | development | 123 / 123 / 92 | +0.00 | -0.06 | -0.06 | -0.67 | -0.63 | -0.12 | -0.08 |
| QEEDGE-1 H1 | validation | 195 / 195 / 156 | -0.03 | -0.11 | -0.11 | -2.57 | -2.03 | -0.18 | -0.07 |
| QEEDGE-1 H1 | recent | 0 | | | | | | | |
| QEEDGE-1 S1 (exit d+3) | development | 123 / 123 / 92 | -0.01 | -0.07 | -0.07 | -0.65 | -0.42 | -0.13 | -0.11 |
| QEEDGE-1 S1 | validation | 195 / 195 / 156 | -0.04 | -0.11 | -0.11 | -2.52 | -1.01 | -0.18 | -0.09 |
| QEEDGE-1 S2 (two pairs) | development | 238 / 119 / 91 | -0.04 | -0.10 | -0.10 | -1.92 | -1.75 | -0.17 | -0.05 |
| QEEDGE-1 S2 | validation | 344 / 172 / 136 | -0.02 | -0.09 | -0.09 | -2.31 | -1.91 | -0.16 | -0.08 |
| QEEDGE-1 P0 placebo (small-value) | validation | 4 / 4 / 3 | +0.29 | +0.22 | +0.22 | +0.51 | +0.61 | +0.15 | -0.98 |
| QEEDGE-1 P0 placebo | recent | 19 / 19 / 14 | -0.01 | -0.08 | -0.08 | -0.63 | -0.63 | -0.15 | +0.25 |
| QEPOST-1 H1 | development | 1597 / 280 / 187 | -0.04 | -0.11 | -0.11 | -2.41 | -0.44 | -0.18 | -0.15 |
| QEPOST-1 H1 | validation | 810 / 198 / 193 | -0.00 | -0.08 | -0.08 | -2.25 | -1.18 | -0.15 | -0.06 |
| QEPOST-1 H1 | recent | 0 | | | | | | | |
| QEPOST-1 S1 (same-maturity twins) | development | 684 / 171 / 123 | -0.03 | -0.09 | -0.09 | -0.91 | -0.26 | -0.15 | -0.09 |
| QEPOST-1 S1 | validation | 358 / 101 / 101 | -0.01 | -0.07 | -0.07 | -1.53 | -0.69 | -0.14 | +0.00 |
| QEPOST-1 S2 (exit d+20) | development | 1558 / 270 / 177 | -0.19 | -0.26 | -0.26 | -2.58 | -0.50 | -0.33 | -0.27 |
| QEPOST-1 S2 | validation | 810 / 198 / 193 | +0.07 | -0.01 | -0.01 | -0.09 | -0.02 | -0.08 | -0.04 |
| STRIPNET-1 H1 | development | 223 / 35 / 35 | -0.08 | -0.15 | -0.15 | -2.69 | -0.34 | -0.22 | -0.09 |
| STRIPNET-1 H1 | validation | 81 / 22 / 22 | -0.04 | -0.11 | -0.12 | -1.89 | -1.31 | -0.19 | -0.09 |
| STRIPNET-1 H1 | recent | 119 / 22 / 22 | -0.02 | -0.10 | -0.10 | -1.28 | -0.81 | -0.17 | -0.05 |
| STRIPNET-1 S1 (twins) | development | 58 / 26 / 26 | +0.12 | +0.06 | +0.06 | +0.54 | +0.20 | +0.00 | +0.04 |
| STRIPNET-1 S1 | validation | 29 / 18 / 18 | +0.22 | +0.15 | +0.15 | +0.27 | +0.05 | +0.07 | +0.14 |
| STRIPNET-1 S1 | recent | 53 / 22 / 22 | +0.54 | +0.46 | +0.46 | +1.38 | +0.87 | +0.38 | +0.17 |
| STRIPNET-1 S2 (3-month NS) | development | 262 / 34 / 34 | +0.08 | +0.01 | +0.01 | +0.06 | +0.02 | -0.07 | -0.07 |
| STRIPNET-1 S2 | validation | 132 / 23 / 23 | +0.00 | -0.07 | -0.07 | -1.02 | -0.75 | -0.15 | -0.05 |
| STRIPNET-1 S2 | recent | 132 / 23 / 23 | +0.00 | -0.07 | -0.07 | -1.37 | -0.63 | -0.15 | -0.11 |
| STRIPNET-1 H1 duration bracket (sensitivity) | development | 730 / 35 / 35 | -0.01 | -0.09 | -0.09 | -2.70 | -1.04 | -0.16 | -0.06 |
| same | validation | 420 / 23 / 23 | +0.08 | +0.00 | +0.00 | +0.01 | +0.00 | -0.08 | +0.03 |
| same | recent | 484 / 23 / 23 | +0.01 | -0.07 | -0.07 | -1.14 | -0.62 | -0.15 | -0.08 |

Dates: QE development events run 2019-08-20 to 2020-12-23. QE validation events run 2021-01-04 to
2022-03-09. STRIPNET-1 entries run monthly from 2018-01-09 to 2024-11-08.

The mean round trip is 0.06-0.08 bp per trade. Gross divided by the round trip is at most 0.03 for
every QE H1 and negative for STRIPNET-1 H1. Top-5 date share is not defined where total net is
negative; that covers every H1.

The SOMA fee is charged on 0-6% of trades and changes no mean by more than 0.01 bp. GC and
fee-charged results are therefore almost identical.

The EOM-1 cash proxy (positive control) earns +0.20 bp a day in development (floored t 3.38). Every
card's daily correlation with it lies between -0.10 and +0.06.

### By year (decision net, bp per event; events in brackets)

| variant | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 |
|---|---|---|---|---|---|---|---|
| QEEDGE-1 H1 | - | -0.19 (21) | -0.03 (102) | -0.10 (171) | -0.13 (24) | - | - |
| QEPOST-1 H1 | - | -0.08 (27) | -0.11 (253) | -0.07 (175) | -0.14 (23) | - | - |
| STRIPNET-1 H1 | -0.18 (12) | -0.07 (12) | -0.22 (11) | +0.00 (12) | -0.26 (10) | -0.10 (12) | -0.10 (10) |
| STRIPNET-1 S1 | +0.45 (10) | -0.20 (11) | -0.14 (5) | +0.20 (8) | +0.10 (10) | +0.68 (11) | +0.23 (11) |

### Gates

| variant | L0 gates failed (batch 18 section 5 + batch 31) | book admission |
|---|---|---|
| QEEDGE-1 H1, S1, S2 | t, power line, sign/year share, 3x round trip, delay, validation MDE (passes only 100 trades) | fails every check except the EOM-1 correlation |
| QEPOST-1 H1, S1, S2 | the same six | the same |
| STRIPNET-1 H1 | the same six | fails all but the EOM-1 correlation, including recent net > 0 |
| STRIPNET-1 S1 | t, power line, sign/year share (2019 and 2020 negative), 3x round trip (1.8x), MDE, 100 trades (58); passes delay | fails development t >= 1, ex-best-5 days in both windows, year shares; passes net > 0 in all three windows and the EOM-1 correlation |
| STRIPNET-1 S2 | the same six as H1 | fails validation net, t, ex-best-5 days, year shares, recent net |

Holm over the secondaries (development, one-sided): QEEDGE-1 and QEPOST-1 are 1.00. STRIPNET-1 S1
and S2 are 0.84.

The QEEDGE-1 and QEPOST-1 H1 daily ledgers have correlation +0.00 (development) and +0.02
(validation).

## Rulings (fixed in the script before any return was computed)

The full text is `results.json["rulings"]`. The script wrote the rulings and the event counts to
`results.json` before the first simulation.

Two later code changes are disclosed:

- After the first complete run, the drop reasons of QEEDGE-1 edges were split into three categories
  for reporting. No number changed.
- A calendar bug was fixed: the first January of each window was skipped for STRIPNET-1, because
  the windows begin on 2 to 4 January. This added one month per window. The rule did not change.

1. **Data and seal.** Every input is filtered on its own date column right after it is read.
   - Fed operations are cut at the window end plus 10 days, never after 2024-12-31. The extra days
     supply only the schedule of the operation after a window's last session, for the d+1 rule.
   - Results and MSPD are cut at the window end.
   - FedInvest, SOFR, SOMA lending, the basis survey and auctions go through the windowed readers.
   - The latest dates read are 2020-12-31 / 2022-12-31 / 2024-12-31 (operations: 2021-01-08 for
     development).
   - A test checks the readers on synthetic files that contain 2025 rows, and on the real files.
2. **Windows and sessions.** An event belongs to the window of its entry and is traded only if its
   exit falls in the same window.
   - Session arithmetic uses the FedInvest price calendar.
   - QEEDGE-1 needs d-1 itself to be a full session. Moving the entry to d would enter after the
     operation, so an early-close d-1 means no trade (8 and 4 events).
   - QEPOST-1 and STRIPNET-1 entries that fall on an early close move to the next full session.
3. **Fills, carry and costs** follow the cashrv library.
   - Decisions are taken at 13:00 from the 11:30 survey. Fills are at eod_px (about 15:30).
   - Settlement is T+1. Financing is at SOFR.
   - desk-v1 is charged per order at each leg's bucket and size. The 2x stress doubles every order.
4. **Which operations count.** Events are "Outright Coupon Purchase" operations with par accepted
   of at least USD 100 million. The file has no small-value label, so this cutoff is the proxy, as
   in OPS-1.
   - The schedule labelled small-value operations in advance (OPS-1 Amendment 1), so the filter is
     known before d.
   - Small operations of any size still count for the outside-set rule and for the
     previous-operation E rule.
   - Several operations on one day are separate events.
   - TIPS, bill and FRN operations, and sales, are not coupon purchases.
5. **Public times.** These assumptions are applied as written by the batch:
   - the schedule is known at 13:00 on d-1;
   - the inclusion lists are public at releaseTime;
   - accepted par is public at closeTime + 15 minutes, so QEPOST-1 enters at d only if closeTime is
     14:30 or earlier, otherwise at d+1;
   - MSPD is usable from the 6th price date of m+1.

   One check was possible without prices: the results of every event operation (320 and 203) list
   100% of the master's outstanding nominal CUSIPs maturing inside the range, as I or E. That is
   consistent with the I/E list being a full eligibility list. No evidence against any assumption
   was found. The publication times themselves could not be verified offline. They matter most in
   2020-03-12..2020-04-30, which is reported apart.
6. **QEEDGE-1 sets ("inside/outside" when ranges overlap).**
   - The range is inclusive. An edge must lie at least 1.1 x 365.25 days after d.
   - Inside set: within 183 days inside the edge and inside [lo, hi].
   - Outside set: within 183 days outside the edge, and not inside the range of any coupon
     operation (any size) on d-1, d or the next session. Overlapping or adjacent same-week ranges
     therefore remove the outside leg, and the edge is dropped.
   - Candidates come from the 13:00 survey universe of d-1 (1.5-30 years, stale quotes out), so
     legs under 1.5 years are not tradable. Removed: current on-the-runs, CUSIPs auctioned within
     10 sessions (announced by then), front or next CTDs, and previous-operation E CUSIPs (R7).
   - Nearest means the smallest |maturity - edge| in days. Ties go to CUSIP order.
   - S2 uses two DV01-matched pairs at weight 1/2 each, and needs two CUSIPs on each side.
   - Development drop counts: 230 edges lost their outside leg to the neighbour rule, 138 had no
     outside candidate, and 69 had no inside candidate. Most 2020 20-year edges are among them,
     because the 7-20 and 20-30 year ranges were bought on adjacent days. Development therefore
     holds 1 edge of the 20-year class against 64 in validation.
7. **Previous-operation E.** For each CUSIP, take its latest listing in any coupon-purchase result
   public by 13:00 on the entry day. If that listing is E, the CUSIP is excluded. A CUSIP that was
   never listed is not excluded.
8. **Exclusions common to all cards.**
   - On-the-runs: the latest original issue of each tenor issued by the entry day.
   - Auctions within 10 sessions: the auction must be known by the entry day. STRIPNET-1 does not
     apply this rule, because its card lists only on-the-runs and CTDs.
   - CTDs: the front or next CTD of any root, from the 11:30 basis survey published by 13:00.
9. **QEPOST-1 sets.**
   - Outstanding is the sum of accepted auction par issued by d. It matches MSPD outstanding with a
     median ratio of 1.000.
   - H: included CUSIPs with par accepted > 0, share of at least 0.5%, and a share at or above the
     ceil(n/3)-th largest share among the n included CUSIPs. Ties at the line are in.
   - Z: included CUSIPs with zero accepted.
   - Each h is paired with the nearest-maturity z within 365 days (ties to CUSIP). A z may serve
     several h. An h without a z is dropped (164 in development, 18 in validation).
   - S1: within one operation and one maturity date, long the highest share and short the lowest,
     if the gap is at least 0.5 pp. S1 has no H/Z condition.
   - The operation is the unit. Its P&L is the mean of its pairs.
   - Development entries in March 2020 often fail the library spike check (252 pairs).
10. **STRIPNET-1 signal.**
    - NS = change in portion stripped / outstanding of month m. Both months must be present.
    - A change in outstanding means a reopening, and the CUSIP-month is dropped.
    - The CUSIP needs at least 5 years to maturity at entry and a 13:00 survey quote.
    - Entry is the 6th price date of m+1. Exit is the 6th price date of m+2.
    - S1 (twins): same maturity, long the highest NS, short the lowest, gap of at least 0.5 pp.
    - S2: the three monthly NS values summed; each month must be valid.
11. **Strict bracket (registered) and the declared sensitivity.**
    - Registered bracket legs: the nearest strictly shorter and strictly longer maturities. On-the-
      runs, CTDs and that month's other signal CUSIPs are excluded. Weights match DV01 and duration.
    - There is no fallback. At the curve end, the single nearest issue on the other side is the
      hedge.
    - The strict bracket priced only 31% (development), 19% (validation) and 25% (recent) of H1
      signals. The rest fail because the durations do not bracket, or a leg falls outside the
      desk-v1 size range.
    - The duration-chosen bracket was declared in the script before any return as a sensitivity
      (it never decides). It prices every signal.
12. **Units and t.**
    - QEEDGE-1: the unit is the edge, clustered by d.
    - QEPOST-1: the unit is the operation, clustered by d.
    - STRIPNET-1: the unit is the month.
    - The binding t is the smaller of the CR1 cluster t and the floored daily t. The daily ledger
      weights each trade 1/n within its unit.
13. **SOMA fee.** Every variant is run at GC and with the SOMA fee charged. The fee-charged version
    decides all three cards.
14. **L0 gates** (batch 18 section 5, batch 31, PROCESS 1), on development and the decision version.
    The sign gate needs two positive years among 2018-2020. A year without events does not count.
    The QE cards have no 2018 events (purchases start 2019-08), so they would need both 2019 and
    2020 positive.
15. **Book admission** follows batch 16. STRIPNET-1 must also have recent net > 0. QEEDGE-1 and
    QEPOST-1 are exempt from the recent check by batch 35. They form one family.
16. **The EOM-1 cash proxy** is batch 18 C0 item 3, as in batch 33.
17. **Diagnostics** carry no gate.

## What the numbers say

### QEEDGE-1

- There is no edge effect on operation day. The pure yield-spread change of the pair (inside minus
  outside) is about zero at every step in development: +0.02 bp at d, -0.01 at d+1, -0.02 at d+3,
  +0.04 at d+5. All |t| are below 0.5.
- In validation the spread drifts the wrong way, to -0.12 bp by d+5 (t -2.5).
- 2020-03-12..04-30 holds only 6 edges (-0.17). Without them, development is -0.05 (t -0.58).
- By edge class, nothing is positive in both windows. The 6-15y class is +0.03 in development and
  -0.04 in validation.
- The inside leg is always on the Fed's inclusion list (100%), but it was bought on only 32%
  (development) and 27% (validation) of edges. The Desk buys the CUSIPs cheapest to its curve, not
  the ones nearest the boundary. That probably explains why a boundary pair carries no flow
  premium.
- The small-value placebo is flat (+0.22 bp on 4 edges in 2022; -0.08 on 19 edges in 2023-2024).

### QEPOST-1

- Bought CUSIPs do not beat rejected ones over the next five sessions.
- The path from entry is about zero through d+5. It falls to -0.20 bp by d+20 in development
  (t -2.1) and is +0.10 in validation.
- The CRES-1 control explains the small part that moves. Pair P&L rises with the bought CUSIP's
  cheapness against the fitted curve at entry: slope +0.28 bp per bp, t 3.8 (development); +0.05,
  t 1.4 (validation).
- The intercept, which is the effect of the Fed-bought label at zero residual spread, is negative:
  -0.29 bp (t -5.0) and -0.10 bp (t -2.7). The Fed buys cheap issues, those keep reverting a
  little, and the label adds nothing.
- 121 of 280 development operations fall in 2020-03-12..04-30. They lose -0.23 bp; the rest is
  -0.02 (t -0.45).
- The d+20 secondary is driven by spring 2020: -0.74 there and +0.13 (t 1.1) outside it. It is flat
  in validation.

### STRIPNET-1

- Net stripping does not predict next-month relative value. H1 is negative in every year 2018-2024
  except 2021 (0.00). Both sides fail: development long -0.13 bp, short -0.03 bp.
- NS is only weakly persistent, which is the first diagnostic the card asked for. Its monthly
  autocorrelation is 0.14-0.16 in every window.
- After a CUSIP-month at or above the 0.5% line, the next month has the same sign 57-60% of the
  time. It is a same-sign signal again only 29-34% of the time.
- The same-maturity twin secondary (S1) is the only arm with positive net in all three windows
  (+0.06 / +0.15 / +0.46 bp), but it is not significant:
  - only 58 / 29 / 53 trades;
  - floored t 0.20 / 0.05 / 0.87;
  - 2019 and 2020 negative, and 2018 is 268% of development net;
  - gross 1.8x the round trip in development.

  It is not a lead under the batch-31 rules. If anything is followed up, it is a monitored note at
  most.

## Process notes

- Seal: no table read in any window has a date on or after 2025-01-01 (`results.json["last_date_read"]`).
- `trials.jsonl` has 657 rows: every finite metric per variant and window, plus one row per gate.
  `status` is "ok", there are no nulls, every candidate id has three parts, and `code` is the sha256
  of `run_b35a.py`.
- No desk-v1 parameter is printed or written; only mean round trips per trade appear.
- `make format && make check` pass. The screen's own tests pass:
  `uv run --locked pytest -q research/signals/L0/claude/b35a`, 14 tests, with the `localdata` reader
  test run against the real files.
