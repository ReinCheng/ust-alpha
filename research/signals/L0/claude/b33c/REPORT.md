# L0 batch 33, cash cards: TWINAUC-1, REOPENPRE-1, OTRPRE-1 (screener C)

Screener C (Claude background agent), run id `claude-r0-20261208`, cost `desk-v1` at USD 3k DV01 per
order. Rules: `research/signals/L0/batch_2026-12-08_b33_twins.md`, `research/ideas/gap_scan_2026-12-08/CARDS_round2.md`
(Rank 2, Rank 4, Rank 5 and section 2) and the common rules of `batch_2026-12-08_b31_clocks.md`.
Code: `run_b33c.py` (sha256 in `trials.jsonl`); tests: `test_run_b33c.py`; every number:
`results.json`. Written without reading screener D's folder (`b33d`). P&L is in yield bp per unit of
the traded CUSIP's USD 3k DV01. No prices appear here, only aggregates.

**Verdict: all three cards rejected at L0; no variant is a book candidate.**

- **TWINAUC-1** (old same-maturity twin cheapens at the auction): no effect. H1 net is -0.05 /
  -0.10 / -0.13 bp per event in development / validation / recent. The twin-pair secondary S2 (long
  the twin, short the new issue after issue) loses in development and validation.
- **REOPENPRE-1** (the reopened CUSIP cheapens before its auction): no effect. H1 net is negative in
  every window (-0.23 / -0.04 / -0.08 bp, fee-charged). The sized S1 and the 20-year twin S2 are no
  better.
- **OTRPRE-1** (the current on-the-run loses its premium before the new issue): this is the one live
  effect. It is not strong enough for the gates:
  - H1 gross is +0.51 / +0.45 / +0.34 bp per event and net after the SOMA fee is +0.42 / +0.26 /
    +0.26.
  - It is positive in every year 2018-2024 and survives the 2x cost stress and the one-session
    delay.
  - Development date-clustered t is 3.37, but the floored daily t is only 1.15, under the binding
    2.0.
  - Only 74 of 165 development events were priced (the registered bracket drops many; see below),
    under the 100-trade floor.
  - The daily ledger without its five best days is about zero in every window.
  - The twin-hedged S1 (no bracket at all) is the cleanest reading: +0.50 / +0.46 / +0.39 bp net
    after the fee, with date t 2.4 / 2.7 / 2.9 but floored daily t 1.65 / 0.91 / 1.00. It fails the
    same gates.
  - The pre-auction half (S2, exit at A-1) is +0.18 in development, then zero or negative. So the
    premium is lost between the auction and the issue date, not during when-issued trading before
    the auction.

## Rulings (fixed in the script before any return was computed, except R19)

The card text was silent on these points. R1-R18 were saved to `results.json` with the event counts
before the first simulation. R19 was added after the first run and is disclosed as results-informed.

1. **Data and seal.** Each window is read separately through the `ustalpha.cashrv` readers:
   - FedInvest prices (only year partitions up to the window's end), SOFR/EFFR (the library's GC
     source, so `data/macro/sofr.csv` is not needed), SOMA lending details (window years only), and
     11:30 futures marks (used only by the library's stale-quote flag);
   - the security master for static terms;
   - the auction file up to the window end.

   Nothing dated 2025-01-01 or later is read. The script asserts this per dataset, and a test
   checks it. The last dates read were 2020-12-31, 2022-12-30 and 2024-12-31.
2. **Windows and edges.** An event belongs to the window that holds its entry session. It is traded
   only if its scheduled exit is in the same window.
3. **Session counting.** All counts use the FedInvest price calendar. "X+k" is k price dates after
   the first price date on or after X; "X-1" is the last price date before X. Entries:
   - an entry on a non-price date or an early close moves forward to the next full session, which is
     still after the event's public information;
   - an entry that is then on or after its due exit is dropped ("zero gap").

   Exits use the library rule: a spike-free exit within three sessions, otherwise forced on the
   third.
4. **Fills and the spike rule.** Every fill is at `eod_px` (15:30), and every decision is taken at
   13:00 from the 11:30 survey. At entry, every leg must pass the library spike check: a BUY quote
   released by 15:30, and EOD and BUY yields within 10 bp. Otherwise there is no trade, and the
   event is counted.
5. **Settlement and carry.** The library handles accounting:
   - T+1 settlement on the bond calendar, with coupons paid inside the hold;
   - daily mark-to-market;
   - ACT/360 financing at SOFR (EFFR before 2018-04-02): long legs pay it, short legs earn it.
6. **The GC and SOMA fee double report.** Every variant runs twice:
   - **GC:** no specials charge, which is an upper bound for shorts.
   - **Fee-charged:** every short leg (traded CUSIP or hedge) that appears in that night's New York
     Fed lending results, published by 13:00, pays its weighted-average fee above 5 bp (batch 18c).

   The fee-charged version decides whenever the traded CUSIP is short (TWINAUC-1 S1, all of
   REOPENPRE-1 and OTRPRE-1) or a new issue is the short hedge (TWINAUC-1 S2). GC decides TWINAUC-1
   H1, whose short bracket excludes on-the-runs and recent auctions.
7. **Twins.** A twin of maturity M as of date T is a nominal, non-callable note or bond that matures
   exactly on M, is not the named CUSIP, and was originally issued before T.
   - If there are several, the largest outstanding par wins: the accepted amounts of its auctions
     issued before T, with buybacks ignored.
   - Remaining ties go to CUSIP order.
8. **On-the-runs and "auctioned within 10 sessions".** The on-the-run is the latest original issue
   of each tenor (2, 3, 5, 7, 10, 20 from 2020-05, and 30) with an issue date on or before the entry
   day. Any CUSIP with an auction within 10 bond business days before or after the entry is also
   excluded, but only if that auction was announced (or held) by the entry day. This keeps the
   exclusion causal.
9. **Strict cash bracket (registered).** This is batch 21's bracket, library style
   `cash_bracket_strict`.
   - **Candidates:** the 13:00 survey universe of the entry day (nominal, non-callable, 1.5-30
     years), with stale quotes removed and the card's exclusions applied.
   - **Legs:** the nearest strictly shorter and the nearest strictly longer maturity, with ties going
     to CUSIP order. Weights match the traded CUSIP's DV01 and modified duration.
   - **No fallback:** an unbracketed duration, or a leg order outside desk-v1's fitted size range,
     means no trade.
   - **Curve end:** when no eligible issue lies on one side at all (30-year bonds have no longer
     issue), the single nearest issue on the other side is the hedge, at full DV01.
10. **TWINAUC-1.** The events are every nominal note or bond auction (new or reopened) of N whose
    maturity has a twin O as of the auction date A.
    - **H1:** long O against its bracket, which excludes N, every other CUSIP maturing on M,
      on-the-runs and recent auctions. Entry at A's EOD; exit at the EOD of I+5.
    - **S1:** short O against the bracket chosen on D, from D to A-1.
    - **S2:** long O, short N (DV01-matched single leg). Entry at the first full session on or after
      I with both legs quoted; exit 10 sessions later.
11. **REOPENPRE-1.** The events are every nominal reopening.
    - **H1:** short R against its bracket (on-the-runs and recent auctions excluded, R itself
      allowed), from D to A-1.
    - **S1:** H1 with weight w = clip(ratio / median ratio of the 12 previous reopenings, 0, 2).
      The ratio is the offering divided by R's accepted par before A. The median is pooled across
      tenors and uses reopenings auctioned before D. w scales P&L and costs linearly.
    - **S2:** the 20-year reopenings, hedged with the old 30-year twin.
    - Tenor is the rounded original term, so 2-year auctions that reopen old 7-year notes count as
      7y.
12. **OTRPRE-1.** The events are every original nominal issue N of tenor k (no reopenings, no CMBs,
    20-year from 2020-05). P is the latest earlier original issue of k; the first new 20-year has no
    P, so it has no event.
    - **H1:** short P against its bracket (P, N, on-the-runs and recent auctions excluded), from D
      to the session before I.
    - **S1:** short P, long P's twin as of D.
    - **S2:** H1 with the exit at A-1.
13. **Costs.** desk-v1 for every leg's order at its own cash bucket and size, at entry and at exit.
    The 2x stress doubles every order.
14. **Errors.** The cluster is the entry session.
    - "bp/event" is the mean over entry dates of each date's trade mean, and its t uses the sd across
      dates.
    - Also reported: the CR1 date-clustered t per trade, and the daily ledger (flat days zero) with
      its floored t (max of iid, NW10, NW21) and its NW10 t.
    - Year means the entry year.
15. **L0 gates.** These are batch 18 section 5 with batch 31 and PROCESS 1, judged on development and
    on the decision version:
    - (1) net > 0 with date t >= 2.0 and floored daily t >= 2.0;
    - (2) the power line, with the same t >= 2.45;
    - (3) net > 0 in at least 2 of 2018-2020, and no year above 60% of net;
    - (4) gross >= 3x the round trip;
    - (5) one-session delay net > 0;
    - (6) validation MDE <= the development mean;
    - (7) at least 100 development trades.
16. **Book admission and the recent check.** This is batch 16, plus the batch-31 recent rule:
    - net > 0 in development and in validation;
    - development t >= 1;
    - net without the best five days > 0 in each window;
    - year shares capped at 40% (development) and 60% (validation);
    - correlation with the EOM-1 cash proxy below 0.3;
    - recent net > 0.
17. **The EOM-1 cash proxy.** This is batch 18 C0 item 3. Each month, three sessions before the
    month's last price date, buy the eligible note nearest 5 years to maturity (on-the-run, first
    off-the-run and when-issued issues excluded). It is unhedged at USD 3k DV01 and exits at
    month-end. It earns +0.20 bp a day in development (t 3.4), so it works as a positive control.
18. **Diagnostics.** The script also reports:
    - TWINAUC-1 holds that span month-end, reported separately;
    - results by tenor;
    - the top-5 date share;
    - the pure yield-change statistic;
    - SOMA fee coverage;
    - Holm over each card's two secondaries.
19. **Amendment written after the first complete run (results-informed).** The registered maturity
    bracket left 30-60% of bracket events unpriced. The nearest shorter and longer maturities often
    do not bracket the traded issue's modified duration, because near-identical maturities carry
    different coupons. For example, OTRPRE-1 H1 priced 74 of 165 development events.
    - A second run picks the legs by 13:00 survey modified duration, with the same weights.
    - When a leg order is outside desk-v1's fitted size range, that run hedges with the leg nearer
      in duration, at full DV01 (batch 18c fallback).
    - Its ids carry `-durbracket`.
    - **The registered run is the record and decides.** The amended run is shown beside it as weaker
      evidence, because it was written after the first numbers were seen. Pair variants are run
      once.

## Events (from the master and the auction file; registered run)

| variant | development events / entry dates | validation | recent |
|---|---|---|---|
| TWINAUC-1 H1 | 103 / 96 | 80 / 74 | 77 / 72 |
| TWINAUC-1 S1 / S2 | 103 / 66, 104 / 59 | 80 / 57, 80 / 34 | 80 / 56, 80 / 32 |
| REOPENPRE-1 H1 (= S1) | 57 / 32 (24 curve-end single hedges) | 49 / 33 (16) | 48 / 32 (16) |
| REOPENPRE-1 S2 (20y twin) | 5 / 5 | 16 / 16 | 16 / 16 |
| OTRPRE-1 H1 | 165 / 74 (12 curve-end) | 116 / 55 (8) | 120 / 56 (8) |
| OTRPRE-1 S1 (twin) / S2 | 87 / 54, 161 / 72 | 62 / 40, 117 / 56 | 64 / 40, 120 / 56 |

The counts match the scout's (106, 59 and 166 in development) up to window-edge drops. The entry
date counts differ from the scout's because events announced on the same day share one cluster.
Priced trades are fewer: see the tables.

## Results, registered run (decision version; bp per event)

"net GC" and "net fee" are the two R6 versions. t (dates) and the 2x stress use the decision
version. Top-5 share is n/a when total net is not positive.

| variant | window | trades / dates | gross | net GC | net fee | t (dates) | floored daily t | NW10 t | 2x cost | delay net | top-5 share | EOM-1 r |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| TWINAUC-1/H1 | development | 57 / 55 | +0.01 | -0.05 | -0.05 | -0.37 | -0.08 | -0.15 | -0.11 | -0.01 | n/a | +0.00 |
| TWINAUC-1/H1 | validation | 35 / 34 | -0.04 | -0.10 | -0.10 | -0.52 | -0.18 | -0.39 | -0.17 | -0.34 | n/a | -0.01 |
| TWINAUC-1/H1 | recent | 11 / 11 | -0.07 | -0.13 | -0.13 | -1.07 | -0.28 | -0.63 | -0.19 | -0.16 | n/a | +0.06 |
| TWINAUC-1/S1 | development | 56 / 40 | -0.07 | -0.13 | -0.13 | -1.17 | -1.26 | -1.46 | -0.18 | +0.18 | n/a | +0.01 |
| TWINAUC-1/S1 | validation | 35 / 27 | -0.08 | -0.14 | -0.14 | -1.09 | -0.25 | -0.67 | -0.20 | -0.02 | n/a | +0.00 |
| TWINAUC-1/S1 | recent | 12 / 12 | +0.15 | +0.09 | +0.09 | +0.73 | +0.56 | +0.72 | +0.03 | +0.10 | 2.29 | -0.00 |
| TWINAUC-1/S2 | development | 104 / 59 | -0.12 | -0.18 | -0.19 | -0.99 | -0.62 | -0.88 | -0.25 | -0.28 | n/a | +0.02 |
| TWINAUC-1/S2 | validation | 77 / 34 | -0.11 | -0.18 | -0.18 | -1.19 | -0.57 | -1.39 | -0.25 | -0.26 | n/a | +0.15 |
| TWINAUC-1/S2 | recent | 80 / 32 | +0.32 | +0.25 | +0.25 | +1.66 | +0.32 | +0.82 | +0.18 | +0.16 | 0.90 | +0.01 |
| REOPENPRE-1/H1 | development | 28 / 27 | -0.16 | -0.23 | -0.23 | -1.51 | -1.54 | -1.54 | -0.30 | -0.13 | n/a | +0.01 |
| REOPENPRE-1/H1 | validation | 18 / 16 | +0.03 | -0.04 | -0.04 | -0.57 | -0.85 | -0.85 | -0.11 | -0.10 | n/a | +0.00 |
| REOPENPRE-1/H1 | recent | 20 / 16 | -0.00 | -0.07 | -0.08 | -1.55 | -0.90 | -1.39 | -0.15 | -0.02 | n/a | +0.00 |
| REOPENPRE-1/S1 | development | 28 / 27 | -0.26 | -0.33 | -0.33 | -1.45 | -1.46 | -1.46 | -0.40 | -0.16 | n/a | +0.01 |
| REOPENPRE-1/S1 | validation | 18 / 16 | +0.05 | -0.02 | -0.02 | -0.29 | -0.56 | -0.56 | -0.09 | -0.09 | n/a | +0.00 |
| REOPENPRE-1/S1 | recent | 20 / 16 | -0.04 | -0.11 | -0.11 | -1.83 | -1.33 | -1.64 | -0.19 | -0.03 | n/a | +0.00 |
| REOPENPRE-1/S2 | development | 5 / 5 | +0.05 | -0.04 | -0.04 | -0.41 | -0.34 | -0.43 | -0.14 | -0.03 | n/a | +0.00 |
| REOPENPRE-1/S2 | validation | 16 / 16 | +0.10 | +0.01 | -0.00 | -0.06 | -0.02 | -0.05 | -0.10 | -0.06 | n/a | +0.00 |
| REOPENPRE-1/S2 | recent | 15 / 15 | +0.13 | +0.04 | -0.03 | -0.38 | -0.28 | -0.38 | -0.12 | +0.02 | n/a | +0.00 |
| OTRPRE-1/H1 | development | 74 / 53 | +0.51 | +0.45 | +0.42 | +3.37 | +1.15 | +2.50 | +0.36 | +0.36 | 0.51 | -0.01 |
| OTRPRE-1/H1 | validation | 39 / 32 | +0.45 | +0.39 | +0.26 | +1.18 | +0.14 | +0.32 | +0.20 | +0.22 | 3.13 | -0.03 |
| OTRPRE-1/H1 | recent | 32 / 26 | +0.34 | +0.27 | +0.26 | +1.53 | +0.28 | +0.73 | +0.20 | +0.34 | 1.28 | -0.01 |
| OTRPRE-1/S1 | development | 87 / 54 | +0.61 | +0.55 | +0.50 | +2.38 | +1.65 | +2.41 | +0.43 | +0.45 | 0.70 | -0.03 |
| OTRPRE-1/S1 | validation | 62 / 40 | +0.63 | +0.57 | +0.46 | +2.70 | +0.91 | +1.88 | +0.39 | +0.35 | 0.77 | -0.21 |
| OTRPRE-1/S1 | recent | 62 / 39 | +0.48 | +0.41 | +0.39 | +2.91 | +1.00 | +2.41 | +0.33 | +0.47 | 0.60 | +0.07 |
| OTRPRE-1/S2 | development | 74 / 53 | +0.24 | +0.18 | +0.18 | +1.98 | +1.58 | +1.73 | +0.12 | +0.03 | 0.96 | +0.02 |
| OTRPRE-1/S2 | validation | 39 / 32 | +0.04 | -0.02 | -0.07 | -0.44 | -0.12 | -0.34 | -0.13 | +0.08 | n/a | +0.00 |
| OTRPRE-1/S2 | recent | 32 / 26 | +0.00 | -0.06 | -0.06 | -0.66 | -0.68 | -0.86 | -0.12 | +0.10 | n/a | -0.00 |

By entry year (decision net, bp per event):

| variant | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 |
|---|---|---|---|---|---|---|---|
| TWINAUC-1 H1 | +0.03 | -0.18 | -0.01 | +0.01 | -0.20 | -0.17 | +0.06 |
| REOPENPRE-1 H1 | -0.10 | -0.19 | -0.42 | -0.10 | +0.03 | -0.12 | -0.03 |
| OTRPRE-1 H1 | +0.47 | +0.52 | +0.19 | +0.12 | +0.37 | +0.39 | +0.11 |
| OTRPRE-1 S1 (twin) | +0.86 | +0.27 | +0.36 | +0.14 | +0.81 | +0.71 | +0.09 |

### Gates (registered run, decision version)

| variant | L0 gates failed | book admission checks failed |
|---|---|---|
| TWINAUC-1 H1 | all seven | all but EOM-1 correlation |
| REOPENPRE-1 H1 | all seven | all but EOM-1 correlation |
| OTRPRE-1 H1 | t >= 2 (floored daily t 1.15), power line, 100 trades (74) | net without best 5 days in validation; year share (2019 = 50% of development; 2022 = 65% of validation) |
| OTRPRE-1 S1 | t >= 2 (1.65), power line, 100 trades (87) | net without best 5 days in validation; year shares |
| OTRPRE-1 S2 | t, power line, validation MDE, 100 trades | validation and recent net, year shares, EOM-1 joint-day correlation |

OTRPRE-1 H1 passes the sign, 3x round trip, delay and MDE gates. Recent net is positive for OTRPRE-1
H1 and S1. Holm over the secondaries (development, one-sided): OTRPRE-1 S1 and S2 both 0.10; every
other card 0.93-1.00.

## Results, amended duration bracket (R19; results-informed, not the decision)

| variant | window | trades / dates | gross | net (decision) | t (dates) | floored daily t | 2x cost | delay net |
|---|---|---|---|---|---|---|---|---|
| TWINAUC-1/H1 | development | 102 / 95 | +0.13 | +0.07 | +0.78 | +0.32 | +0.02 | -0.03 |
| TWINAUC-1/H1 | validation | 79 / 73 | -0.05 | -0.12 | -1.13 | -0.33 | -0.19 | -0.16 |
| TWINAUC-1/H1 | recent | 74 / 69 | +0.02 | -0.05 | -0.35 | -0.16 | -0.12 | -0.11 |
| TWINAUC-1/S1 | development | 102 / 66 | -0.14 | -0.20 | -2.69 | -2.34 | -0.26 | +0.13 |
| REOPENPRE-1/H1 | development | 57 / 32 | -0.08 | -0.16 | -1.39 | -1.23 | -0.23 | -0.14 |
| REOPENPRE-1/H1 | validation | 49 / 33 | +0.02 | -0.06 | -1.42 | -0.80 | -0.14 | -0.03 |
| REOPENPRE-1/H1 | recent | 47 / 31 | +0.04 | -0.08 | -1.30 | -0.70 | -0.15 | -0.02 |
| OTRPRE-1/H1 | development | 165 / 74 | +0.46 | +0.37 | +3.38 | +1.89 | +0.32 | +0.28 |
| OTRPRE-1/H1 | validation | 114 / 55 | +0.46 | +0.34 | +2.97 | +0.94 | +0.28 | +0.21 |
| OTRPRE-1/H1 | recent | 112 / 55 | +0.15 | +0.08 | +0.70 | +0.63 | +0.01 | +0.15 |
| OTRPRE-1/S2 | development | 161 / 72 | +0.19 | +0.13 | +1.06 | +1.48 | +0.07 | +0.01 |

With every event priced, OTRPRE-1 H1 still fails t (floored daily t 1.89 < 2.0) and the power line.
Its recent net shrinks to +0.08 bp, about one round trip above zero (2023 is +0.01). The amended
TWINAUC-1 S1 is significantly negative in development: the twin keeps richening before the auction,
the opposite of the card's sign. Nothing here changes a verdict.

## What the numbers say

- **TWINAUC-1.** The twin does not cheapen at the auction and recover after issue. The H1 yield
  change of the twin against its bracket is about zero (+0.02 bp in development), so investors
  switching out of the twin into the new issue leave no CUSIP-level trace in daily 15:30 marks.
  - S2 (long twin, short new issue after issue) loses 0.18 bp an event in development and
    validation: the new issue keeps richening against its twin in the two weeks after issue.
  - S2 turns positive in 2023-2024 (+0.25), with a floored daily t of 0.32.
  - Holds spanning month-end are most of the sample. They are no different from the rest.
- **REOPENPRE-1.** The cash bracket shows no pre-auction concession in the reopened CUSIP in
  2018-2024. If anything, it richens (-0.23 bp in development), the opposite of AUC-2's 2010-2014
  futures finding.
  - Sizing by the reopening's relative size (S1) makes it worse.
  - The 20-year twin pair (S2) is zero.
  - The SOMA fee changes little here (GC and fee-charged nets differ by at most 0.07 bp).
- **OTRPRE-1.** The outgoing on-the-run cheapens against its neighbours between the announcement and
  the issue date. That is the Goldreich, Hanke and Nath premium decay, and it is positive in every
  year.
  - The SOMA fee takes only 0.01-0.13 bp of it (the fee was charged on 22-60% of trades).
  - It is mostly a 2-, 3- and 5-year effect. The 30-year (curve-end hedge) loses in every window.
  - The effect sits after the auction (H1 minus S2), not in the when-issued period.
  - The trade fails L0 on the binding t. The floored daily SE is set by the iid term: the daily
    marks are noisy and that noise cancels over the hold, so NW10 t (2.5) and date t (3.4) are much
    higher than the floored 1.15.
  - The daily ledger without its five best days is about zero in every window, so the edge comes in
    a few sessions.
  - The family correlation with REOPENPRE-1 is about zero (registered: -0.01 / +0.02 / +0.00).
  - Correlation with the EOM-1 cash proxy is about zero, apart from S1 in validation at -0.21.
  - The cards note that OTRPRE-1 is partly results-informed (OLDOTR-1's issue-day leg). Read with
    that caveat, it is a lead for a better-powered design, not a sleeve. A design with more breadth
    (every outgoing issue, the twin hedge where one exists) could be pre-registered as a new card,
    with the same floored daily t gate.

## Process notes

- The registered strict bracket priced only 35-60% of bracket events. The reason is mechanical (R19)
  and is reported, not hidden. The amended duration bracket confirms the verdicts.
- desk-v1 parameters are never printed. Round trips appear only as per-trade aggregates in
  `results.json`, as in earlier cash screens.
- `trials.jsonl`: 1182 rows. Every finite metric per variant and window, plus one row per gate,
  `status` "ok" and no nulls; `-durbracket` ids mark the amended run.
