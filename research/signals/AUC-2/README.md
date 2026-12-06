# AUC-2 · Multi-day long-end auction concession (UB or ZB against ZN, DV01-neutral): pre-registration

Written by Claude on 2026-12-05, before any return conditioned on an auction was computed for this
study. What was looked at: the auction calendar (`configs/calendars/treasury_auctions_notes_bonds.csv`:
dates, terms, reopening flags, offering amounts, closing times), the FOMC calendar, `configs/data_quality.csv`,
the session dates and front-contract switch dates of ZN, ZB and UB in `data/ref/v1/rolls_volume.parquet`
(a volume-based reference table, no price), and row counts (UB 1-minute rows 2010-06-07..2026-11-30:
5,170,592; the CARRY-1 and OPS-1 extract manifests). No price, yield or return was read. Changes after
this point go under "Amendments" with a date and a reason; the original text stays.

Category: Macro events › Treasury supply (multi-day auction cycle) (book C/D: days). Study level
**L2** (`PROCESS.md` section 1; candidate card 35 in `QUEUE_proposal_2026-12-05b.md`), on the fast
track (section 2a): Claude and Codex first, Grok and Antigravity from
`research/signals/pending_studies.toml`; the holdout runs only after all four studies.

```
name / family / version: AUC-2 / supply.long_end_auction_concession / v1
                (alias neighbour of AUC-1's event_supply.auction_pressure: same mechanism, a different
                footprint; card 35 named it event_supply.auction_cycle_multiday)
lineage:        Lou, Yan and Zhang, "Anticipated and Repeated Shocks in Liquid Markets", RFS 26(8),
                2013: on-the-run 2-, 5- and 10-year note yields rise over the 5 days before an auction
                and fall over the 5 days after (1980-2008; no 30-year bond). Fleming, Liu and Nguyen,
                NY Fed Staff Report 1188 (2026), Online Appendix Table A2: on-the-run 30-year, 10-day
                window 1991-06..2024-07, pre-auction rise 2.73 bp (1% level), total 3.80 bp; by
                sub-period 5.64 (1991-2006), 6.31 (2007-2014), 1.61 (2015-2024, not significant);
                Table A3 (first off-the-run) pre-auction 2.76 bp. 30-year auctions press mainly on the
                30-year sector; 5- to 10-year auctions spill across the curve.
mechanism:      A large, fully anticipated supply of long duration. Dealers and investors with limited
                risk capacity make room for it in the days before the auction, so the long end
                cheapens against the rest of the curve into the auction and recovers after.
question:       Does a DV01-neutral short of the long-end future (UB for 30-year auctions, ZB for
                20-year auctions) against ZN, held from the 15:00 mark five sessions before the
                auction to the 15:00 mark of auction day, earn money after the desk's cost, outside
                month-end and FOMC windows, after 2010, and more than the same spread in matched
                non-auction weeks?
target:         H1 (decides). P&L per event in yield bp per unit (USD 3k DV01 per leg), and USD.
inputs+latency: the auction calendar (dates known weeks ahead: the quarterly refunding and the
                tentative auction schedule); FOMC statement dates (known a year ahead); ZF, ZN, ZB, UB
                1-minute bars (15:00 New York marks).
universe/time:  30-year auctions from 2010-06-07, 20-year auctions from 2020-05 (issuance resumed),
                to 2026-11-20; forward from 2026-12-01.
landing shape:  book C/D, about 12 events a year before 2020 and 24 a year from 2020-05, five
                sessions each.
kill criteria:  section 7, fixed now.
```

## 1. Definitions

All times America/New_York. Data from the study extract (`ustalpha.studies.auc2`).

1. **Auctions in scope.** Rows of `configs/calendars/treasury_auctions_notes_bonds.csv` (the extract's
   copy: `auc2.auctions()`) with `inflation_index_security` = "No", `floating_rate` = "No",
   `original_security_term` = "30-Year" and `auction_date` ≥ 2010-06-07, or `original_security_term`
   = "20-Year" and `auction_date` ≥ 2020-05-01. New issues and reopenings both count (`reopening`
   is reported, not used). The tenor is the original term.
2. **Session grid G.** The CME sessions (`session_date`) on which the ZN contract that is front on
   that session (`is_front`) has a C1 mark. **C1 mark** of contract c on session s (`PROCESS.md`
   section 2b): the close of c's 1-minute bar starting 14:59 New York on s; fallback, the close of c's
   last bar starting 14:00-14:58 on s; otherwise no mark. G[i−k] is the k-th grid session before
   G[i]. Sessions without a ZN mark (holiday half-days, early closes, vendor gaps) are not in G and
   are spanned by the next return. "A month's last three sessions" are the last three G sessions of
   that calendar month.
3. **Auction session.** T = G[i] with session date = `auction_date`. An auction whose date is not
   in G is excluded (reason "no ZN mark on auction day").
4. **Exclusions** (applied in this order; every in-scope auction ends either traded or listed with
   its first reason):
   1. `offering_amt` < USD 1,000,000,000 (the USD 25 million 20-year test of 2021-12-02);
   2. `closing_time_comp` not "01:00 PM" (2012-09-13 closed at 11:30, an FOMC day);
   3. auction date not in G (definition 3);
   4. **FOMC**: a row of `configs/calendars/fomc_dates.csv` with `kind` "statement" or
      "unscheduled_statement" dated after the date of G[i−5] and on or before the date of T;
   5. **Month-end**: any of G[i−4], ..., G[i] is one of its month's last three sessions;
   6. **Quality**: a `configs/data_quality.csv` row with `action` "exclude", `root` "*" or a leg's
      root, and `schema` "*" or "ohlcv-1m", whose dates cover any of G[i−5], ..., G[i];
   7. **No mark**: a leg's contract (definition 6) has no C1 mark at the entry or exit session.
5. **Legs.** Long-end leg L: UB for a 30-year auction, ZB for a 20-year auction (the new 30-year
   bond lies in UB's deliverable range, the new 20-year in ZB's 15-25-year range). Hedge leg: ZN.
6. **Contract per window.** For any holding window (entry session a, exit session b), each leg uses
   the contract that is front (`is_front`) on session b, and both its marks (at a and at b) are that
   contract's C1 marks. A return never spans two contracts and no window is rolled inside. (In the
   roll table no front switch of UB, ZB or ZN falls inside any H1 window 2010-2026; if one did, the
   rule above still decides.)
7. **H1 position.** At the C1 mark of G[i−5]: short USD 3k DV01 of L and long USD 3k DV01 of ZN.
   Close both at the C1 mark of T = G[i] (about two hours after the 13:00 results).
8. **Returns.** For a leg with entry mark P_a and exit mark P_b: yield change
   Δy = −10^4 (P_b − P_a) / P_a / D (bp), with fixed durations D = ZT 1.9, ZF 4.1, ZN 6.3, TN 8.4,
   ZB 13.5, UB 18.5 (CRV-1, AUC-1). **H1 gross P&L g = Δy_L − Δy_ZN** in yield bp per unit: positive
   when the long end cheapens against ZN. USD per event = 3,000 × g.
9. **Costs (decision, `desk-v1`).** Four orders an event (in and out on each leg), each of USD 3k
   DV01, at the desk's cost per order of that leg's root: cost = 2 c_L + 2 c_ZN (bp). Net n = g −
   cost. **Stress (`tick-v1`):** per leg, one tick of that contract on the trade date
   (`instruments`, matched on id, symbol and date) plus USD 2.50 per contract per round trip, in
   price bps at the entry mark (10^4 × tick / P_a + 10^4 × 2.50 / (1,000 × P_a)), divided by D; both
   legs.
10. **Windows** are assigned by `auction_date` (section 2).

## 2. Windows (`configs/holdouts.toml`, `[auc2]`; by auction date)

| window | dates | use |
|---|---|---|
| development | 2010-06-07 .. 2018-12-31 | design; 30-year auctions only; gate on 2015-01..2018-12 |
| validation | 2019-01-01 .. 2022-12-31 | confirm (30- and 20-year) |
| holdout | 2023-01-01 .. 2026-11-20 | one run by Claude after four studies (pass needs H1 **and** secondary 6) |
| forward | 2026-12-01 .. 2027-11-30 (first year) | new auctions only, about 24 a year: the one fully clean confirmation |

**Event counts from the calendar** (this note's only data step; G approximated by the ZN session
dates of the roll table, so the studies' exact counts may differ by one or two):

| window | 30-year | 20-year | FOMC | month-end | other | kept (H1) | kept (S1, T..T+5) |
|---|---|---|---|---|---|---|---|
| development | 103 | 0 | 6 | 0 | 0 | **97** | 76 |
| validation | 48 | 33 | 4 | 0 | 1 (USD 25m test) | **76** (46 + 30) | 47 |
| holdout | 47 | 47 | 4 | 1 | 0 | **89** (43 + 46) | 47 |

Development splits 49 events in 2010-2014 and 48 in 2015-2018. The 2012-09-13 reopening (11:30
close) is also an FOMC day and is counted under FOMC.

Data: `data/studies/auc2` (reader `ustalpha.studies.auc2`, built by `scripts/study_extract_auc2.py`):
the CARRY-1 extract (ZT, ZF, ZN, ZB 1-minute bars, all hours, sessions before 2023) plus UB bars on
the same construction, rolls for the five roots, the auction and FOMC calendar rows dated before
2023-01-01, and the desk's cost per order at USD 3k DV01 for each root (not the table).

**Prior exposure, stated in full.**

- **AUC-1** (development and validation 2010-06..2024-07) read ZF, ZN, ZB and UB 09:45-16:30 on
  every 5- to 30-year auction day and computed outright auction-day legs; 30-year→ZB and 20-year→ZB
  were in its secondary family. So session T of H1 was read through 2024-07, for an outright,
  intraday question (development and validation of this study lie inside that span).
- **AUC-1b's one holdout run** chose a rule on the same mechanism (auction supply pressure) and read
  **UB 10:00-13:55 on every 5-, 10-, 20- and 30-year auction day 2024-08..2026-11**, outright. It found
  the auction-day pattern gone (pre-leg +0.06 bp, t 0.28; net −0.28 bp). So **the auction-day
  session of the 25 kept 30-year holdout events of 2024-08..2026-11 is mechanism-exposed** for UB
  (18 kept 30-year holdout events of 2023-01..2024-07 and all 46 kept 20-year holdout events on ZB
  are not; the ZN hedge was not read on any of them).
- **Sessions T−5..T−1 were never read conditioned on an auction.** EOM-1's holdout read month-end
  15:00 marks (excluded here); FOMC-1's holdout read meeting windows (excluded); SEAS-1, SEAS-2c and
  COMBO-1 holdout runs read some UB and ZN 15:00 and evening prices of 2023-2026 unconditionally, for
  other questions. REF-1 read ZB on the day before the quarterly refunding estimates (2010-2022),
  about 7-8 sessions before the February, May, August and November 30-year auctions, just outside
  T−5.
- **Consequence.** The holdout is partly exposed, so a holdout pass needs both H1 net > 0 on all
  holdout events and secondary 6 (T−5 to T−1, never read) net > 0 (section 7). The forward window
  is the only fully clean confirmation, and the verdict says so.

## 3. Statistics

Per window (development and validation separately, never pooled; the holdout once): events by tenor,
new issues and reopenings, mean gross, mean cost and mean net per event (bp and USD at USD 3k DV01),
median, standard deviation, hit rate, NW t of the event series ordered by auction date (lag
max(floor(4(T/100)^(2/9)), 2)), annualised Sharpe (events per year in the window), best and worst
event and the mean without each, leave-one-year-out t range, by year, by tenor, the `tick-v1` stress;
development also 2010-2014 and 2015-2018 separately.

**Benchmarks (b is a test; a, c and d are reported).**

- (a) **Zero.**
- (b) **Matched non-auction weeks.** For each event, the same legs (by its tenor) and the same rule
  over the windows shifted ten grid sessions each way, (G[i−15], G[i−10]] and (G[i+5], G[i+10]]
  (entry at the first, exit at the second session). A control window is valid if none of its five
  return sessions lies in any in-scope auction's (G[k−4], ..., G[k]) span (kept or not), it passes
  exclusions 4-7 of definition 4 on its own sessions, and it lies in the same sample window as the
  event and before 2023 (holdout: before 2026-11-21). Control return = the mean of the valid
  controls; events with none are listed and left out of the comparison. Report the control mean and
  **H1 − (b)** per matched event with its NW t.
- (c) **Static long-end vs ZN carry.** The same spread (same legs, contract rule, exclusions 4-7)
  over every five-session window (G[j−5], G[j]] in the sample window, auction windows included: the
  unconditional drift (carry and roll-down) of being short the long end against ZN. Report its mean
  per five sessions and H1 minus it.
- (d) **No long-end leg (diagnostic).** ZF against ZN (D 4.1) over the H1 windows: no concession
  is expected there.

**Diagnostics (reported, not tests):** the mean spread return of each step G[i−4], ..., G[i] (where
inside the window the move happens; the step into T is the AUC-1-exposed part); 20-year events with
and without a 30-year auction inside (G[i−5], G[i]) (42 of 76 validation and holdout 20-year windows
contain one); a level control, the event P&L regressed on Δy_ZN over the window (the spread must not
be a level bet in disguise); the share of events with a 10-year auction inside the window (about
all 30-year events: 185 of 186 kept).

## 4. Power, written down now

A DV01-neutral UB-ZN spread moves about 3 bp a day (own estimate: 30-year and 7-year-CTD yields with
daily sd near 5.5 bp and correlation near 0.85), about 6.5 bp over five sessions. With 97
development events the standard error is about 0.66 bp: NW t ≥ 1.5 needs a mean of about **1.0 bp
an event** (minimum detectable mean = 1.5 × 6.5 / √97). The literature size is 1-2.7 bp before the
hedge (SR 1188's full-sample pre-auction 2.73 bp; 1-2 bp expected for the futures spread in
development after some loss to the ZN leg): a true 2 bp gives an expected t near 3.0, a true 1 bp
about 1.5 (a coin flip). The 2015-2018 gate has 48 events (standard error about 0.94 bp; a true 1 bp
is positive with probability about 0.86). Validation (76 events) has a standard error near 0.75 bp;
the holdout (89 events) near 0.69 bp for H1 and near 0.62 bp for secondary 6 (four sessions, sd near
5.8 bp). Desk cost is about 0.2 bp an event (four orders at about 0.05 bp, the rounded public figure),
so a gross of 1 bp leaves an edge five times the cost.

## 5. Secondary family (development only; every variant counted; Holm, one-sided)

1. **Post-auction rebound.** Long L, short ZN (the reverse spread) from the C1 mark of T to the C1
   mark of G[i+5]; exclusions 4-7 applied to the sessions G[i+1..i+5] (FOMC dated after T and on or
   before G[i+5]); P&L = −(Δy_L − Δy_ZN). SR 1188's 30-year post leg is −1.07 bp, not significant.
2. **Full inverted V.** H1 + secondary 1 on events kept by both; cost eight orders (each half pays
   its own four).
3. **ZF hedge.** H1 with ZF (D 4.1) in place of ZN: keeps the 10-year auction, which falls inside
   nearly every 30-year window, out of the hedge.
4. **Swapped mapping.** 30-year auctions on ZB, 20-year auctions on UB, against ZN (development: 30-
   year on ZB only).
5. **Outright.** Short L only, no hedge: P&L = Δy_L, two orders.
6. **Days before auction day only.** H1's legs from the C1 mark of G[i−5] to the C1 mark of G[i−1];
   H1's event set and exclusions. This is the part of the window no earlier study read conditioned
   on auctions; **it is reported in every window, holdout included, and is a holdout gate.**

6 tests. Reported, not counted: the stress, by year, by tenor, the benchmarks, the diagnostics.

## 6. Expectations written down now

The pre-auction concession is the best-documented auction effect, but SR 1188 finds it weaker after
2015 (1.6 bp in total, not significant) as investment funds took about 70% of awards, and AUC-1b
found the auction-day part gone after July 2024. The ZN hedge is not clean: the 10-year auction falls
inside the window of 185 of 186 kept 30-year events (usually T−1) and spills across the curve, so H1
measures the 30-year concession net of the 10-year one; secondary 3 shows the difference. For
20-year events the window often contains the 30-year auction day, which presses on ZB's deliverables
too. My prior: development gross near 1 bp (2010-2014 stronger), net positive but with t near the 1.5
gate, and the 2015-2018 half close to zero. A pass would be the first supply signal in the library; a
fail closes the auction family in futures (intraday by AUC-1, multi-day here).

## 7. Kill criteria (fixed now)

1. **Development:** mean net per event ≤ 0, or NW t of the event series < 1.5 → reject.
2. **Development, later half:** mean net over the 2015-01-01..2018-12-31 events ≤ 0 → reject (the
   decay SR 1188 reports).
3. **Development benchmark:** H1 − (b) mean ≤ 0 → reject (a drift of the spread, not the auction
   cycle).
4. **Validation:** mean net per event ≤ 0 → reject.
5. **Stress:** if 1-4 pass but the development mean net under `tick-v1` ≤ 0, the verdict is at most
   `watch`.
6. **Holdout** (Claude, once, after Claude, Codex, Grok and Antigravity have reported and round 2 is
   closed): H1 mean net ≤ 0 → reject; secondary 6 mean net ≤ 0 → reject; otherwise `validated` if H1
   NW t ≥ 1.0, else `watch`. Reported beside it, not gates: the holdout split into 30-year events
   before 2024-08 (18), 30-year events from 2024-08 (25, auction day exposed) and 20-year events (46),
   and H1 − (b).

## 8. Process

`research/signals/PROCESS.md` (fast track, section 2a; conventions, section 2b): this file, `[auc2]`
and a `pending_studies.toml` entry before any study; the extract built once by
`scripts/study_extract_auc2.py`; Claude and Codex study it alone from
`research/briefs/signal_auc2_study.md`; Grok and Antigravity from the same brief when their quota is
free; review; round 2 (at most ten variants each, chosen on development only); holdout plan and
script committed before the one run; FINAL, `decision.json`, trials, registry, page.

## Amendments

### Amendment 1 (2026-12-05, after both round-1 studies, before the L2 studies; readings fixed, no rule change)

From the round-1 review (`review_r1.md`), so that the Grok and Antigravity studies read the text the
same way:

1. **Vendor gaps inside a window.** Exclusion 6 tests the grid sessions G[i−5..i]. A day with no
   bars at all (such as 2014-10-03) is not a grid session, so it cannot trigger exclusion 6; a window
   that spans it is kept and its return is taken from the C1 marks of its own entry and exit
   sessions inside one contract (definition 6). Report the number of kept windows that span a CME
   session missing from the grid, and H1 without them, as diagnostics.
2. **Deflated Sharpe trial set.** Seven rules: H1 and secondaries S1-S6. The benchmarks are
   reported beside, not counted as trials.

### Amendment 2 (2026-12-06, after the Fable review, before any holdout read): holdout stopped for futility

The Fable review (`research/audit/fable_review_2026-12-05/AUC-2.md`) found the round-1 pass rests on
15 auctions in 2010-2011 (+4.1 bp each, 62% of development profit); 2012-2022 earned +0.25 bp net
(t 0.6). The registered holdout gate is close to a coin flip with no auction effect (it passes 42% of
the time), so its result could not settle the question, and the prize is about USD 36-140 a day at
USD 3k DV01. The L2 studies and the holdout are therefore not run; the 2023-2026 window stays unspent.
The signal is closed: no live use. Three best-form variants checked by the reviewer (12:59 exit,
level-neutral hedge, UB against ZB) did not clear a bar declared beforehand.
