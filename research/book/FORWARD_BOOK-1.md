# BOOK-1 · Forward paper ledger, pre-registered (Claude, 2026-12-07)

This freezes the first version of the book (`research/BOOK_2026-12-07.md` section 3) before any
forward data exist. It is a **paper ledger**: simulated orders on market data, nothing is sent to a
broker; live trading is the owner's decision and action. A change to a rule, size, cost, mark or
calendar after today is an amendment with a date and a reason, and starts a new segment (section 5).

## 1. Why this exists and what it can show

Ledger v1.1 (`research/book/ledger.md`, rebuilt after the second Antigravity review,
`research/book/review_agy/RESPONSE.md`) admits one sleeve: **EOM-1 H1** (long ZN from the 15:00
mark three CME sessions before the month's last session to the 15:00 mark of the last session).
Development Sharpe 1.25 (NW t 3.79), validation 0.99 (t 1.90), about +0.12-0.14 bp a session per
USD 3k DV01 unit. Its historical holdout is already spent (2022-07..2026-10: +0.053 bp a session,
t 1.03, negative without its five best months, 53% of net in 2025), so **the book has no unspent
historical holdout; this ledger is its only test.**

Power, stated now: one sleeve trading once a month. If the validation mean and sd hold, a year
gives t ≈ 0.99 × √1 ≈ 1.0 and five years t ≈ 2.2. The ledger can confirm the sign within a year or
two and the Sharpe only over several years. A book that earns USD 5k a day needs more sleeves;
this document fixes how they join (section 5) so that each addition is judged out of sample too.

## 2. What is frozen

| Item | Frozen value |
|---|---|
| Sleeves | EOM-1 H1 exactly as `research/signals/EOM-1/README.md` section 1 (ZN; entry clock on E−3, exit clock on E; front contract of the entry session by the previous session's volume leader, switched to the second contract when its first notice day is on or before the exit; never switched inside a hold) |
| Calendar | CME holiday and early-close calendar in force at each decision; E = the month's last CME session with a regular close; never a calendar built from bar counts (EOM-1 `FINAL.md` item 4). On an early close the mark is the last trade of the session |
| Marks | 15:00 New York: the close of the 14:59 1-minute bar of the held contract (as COMBO-1 `FORWARD.md`); a missing mark is carried and flagged, never filled from another source without an amendment |
| Unit | USD 3,000 DV01 per order, DV01 from the CTD as in the EOM-1 studies |
| Cost | `desk-v1` at USD 3k per order (primary) and `tick-v1` (reported); gross shown beside both |
| Book A (decides) | Constant size: one unit per EOM-1 trade |
| Book B (reported, never deciding) | Volatility-scaled size, per the DR#33 evidence (`research/lit/gemini_app/book_construction_2026-12-07.md`): units = clip(s* / ŝ, 0.5, 2.0), where ŝ is the sd of ZN 15:00-to-15:00 yield-equivalent changes over the 60 sessions ending at the entry mark and s* is the median of ŝ over 2010-06-07..2018-12-31 (development only, computed once before the first entry and written into the ledger); the active-day gross DV01 cap is USD 6,000 |
| Book C (reported, never deciding) | Book A at 13 units (USD 39k DV01 per order, the USD 5k-a-day size of the ledger), costed with `desk-v1` and flagged outside the fitted size range |
| Retirement | EOM-1's own rule: at each December review, retire if the trailing 60-month mean net (ZN, `tick-v1`) is at or below zero (history before the ledger counts) |
| Book stop | A drawdown of 3 × the book's validation daily sd (in bp per unit) halves Book A and B size until a new high (BOOK section 3 item 5) |

Nothing else enters: no forecast layer (INTRA-1 and INTRA-2 are rejected), no netting (one
sleeve), no 16:00 exit (reported in EOM-1's monthly tracking, never deciding).

## 3. Window, records and evaluation

- **Start:** the December 2026 month end (entry mark on E−3 = 2026-12-28, exit on E = 2026-12-31,
  both regular CME sessions on the calendar as published today; the calendar in force on the day
  decides). No end date.
- **Records:** local per-trade rows (entry and exit sessions, contract, marks' existence flags,
  units, gross and net bp per unit, USD) in `$USTALPHA_DATA_DIR/book/forward/`; committed: a
  quarterly summary only (trades, mean net bp, sd, NW t, hit rate, worst trade, per book), as
  `research/book/forward_summary.md`. No daily or per-trade P&L series and no price level is
  committed or published.
- **Reads:** a summary after each quarter; the first decision read on 2027-12-31 (13 trades).
- **Gate (frozen):** Book A mean net > 0 at the decision read → the book stays `forward watch`;
  ≤ 0 → it stays in the ledger but is marked `forward fail`, and the owner is told before any size
  is discussed. Retirement acts only through the retirement rule. Book B and Book C are reported
  beside Book A for the owner's sizing decision; they never pass or fail anything.

## 4. Stops (operational, never on P&L)

Skip a new paper entry when the calendar or the contract choice cannot be confirmed, a mark is
missing at entry, or the code does not reproduce the development stream (section 6). Carry and
flag an open position whose exit mark is missing. Resume only after Claude reconciles. Never
revise a score, a size or a sample in response to P&L.

## 5. How a sleeve joins (segments)

A sleeve joins only after it is admitted by the ledger under the rules in force at the time
(pre-registered rule, development and validation checks, correlation < 0.3) **and** its own
historical holdout has been run once and passed, or it was pre-registered before any of its
forward data existed. It joins at the first calendar quarter start after its admission, by a
dated amendment here that names the sleeve, its implementation commit and the new weights (equal
risk on development sd, Schäfer-Strimmer correlation on development, 20% risk cap once five or more
sleeves are in). Each amendment opens segment k+1; segments are scored separately and pooled,
and a sleeve's own forward trades before it joined are reported, never counted.

## 6. Implementation before the first entry

The paper ledger code does not exist yet. Before 2026-12-28 it is written (Codex), reviewed and
committed, and must (a) reproduce EOM-1's development and validation per-trade net from the
committed study within 1e-6 bp, (b) refuse to read any session before 2026-12-08, and (c) write
only the local records and the quarterly summary. **Data:** the current Databento extract ends on
2026-11-20, so forward marks need a ZN 1-minute update for the entry and exit sessions of each
month; that update is a data purchase for the owner to approve (a few sessions of one contract a
month). Until approved, the ledger records the entries as `pending data` and fills them when the
data arrive; the rule does not change.
