# INV-1 · Dealer inventory compensation the week after coupon settlement (ZN): pre-registration

Written by Claude on 2026-12-04, before this project computed any post-settlement statistic. Changes
after this point go under "Amendments" with a date and a reason; the original text stays.

Category: Supply and flows › Dealer inventory (book C/D: days). Study level **L1** (`PROCESS.md`
section 1; candidate card 23 in `QUEUE_proposal_2026-12-04.md`), on the fast track (section 2a):
Claude and Codex first, Grok and Antigravity from `research/signals/pending_studies.toml`.

```
name / family / version: INV-1 / supply.dealer_inventory_compensation / v1
lineage:        Fleming, Nguyen and Rosenberg, "How Do Treasury Dealers Manage Their Positions?",
                JFE 158, 2024 (NY Fed SR 299, revised 2024): weekly 1990-2020, issuance-driven
                dealer inventory predicts positive next-week excess returns for every security;
                the compensation has declined since the financial crisis.
                https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr299.pdf
mechanism:      Primary dealers absorb the part of new coupon supply end investors do not take at
                auction; they are paid for carrying it by price appreciation as they distribute it
                over the following days.
question:       Does long ZN for five sessions from each coupon settlement, sized by the dealer
                allotment just settled, earn money after the desk's cost after 2010, and more than
                the same hold in non-settlement weeks?
target:         H1 (decides). Net P&L per settlement cluster in yield bp per USD 3k DV01, and USD.
inputs+latency: configs/calendars/treasury_auctions_notes_bonds.csv (Treasury FiscalData; the
                allotment of an auction is public at its result, before settlement); ZN 15:00
                marks; configs/calendars/fomc_dates.csv for secondary 6.
universe/time:  settlement dates 2010-06 .. 2026-11.
landing shape:  book C/D, about 24 five-session holds a year.
kill criteria:  section 7, fixed now.
```

## 1. Definitions

1. **Marks and returns**: `PROCESS.md` section 2b (C1) and TSM-1 section 1: 14:59 bar close of the
   front contract; single-contract returns in yield bp with D = 1.9 (ZT), 4.1 (ZF), 6.3 (ZN), 13.5
   (ZB); rolls at 15:00 on the session before the front switches.
2. **Auctions used.** Fixed-coupon nominal notes and bonds: `inflation_index_security` = No and
   `floating_rate` = No (TIPS and FRNs out), new issues and reopenings.
3. **Cluster.** All such auctions with the same `issue_date` s. An auction belongs to a cluster only
   if its `auction_date` is before s.
4. **Inventory.** I_s = Σ `primary_dealer_accepted` × D_tenor / 6.3 over the cluster, in USD of
   ZN-duration equivalents, with fixed tenor durations 2y 1.9, 3y 2.8, 5y 4.6, 7y 6.3, 10y 8.5,
   20y 14.5, 30y 19.0 (by `original_security_term`).
5. **Entry.** The 15:00 mark of s, or of the last session with a mark before s if s has none.
6. **Size.** w = min(I_s / median(I over earlier clusters), 1.5) / 1.5, long ZN at w × USD 3k DV01;
   at least 24 earlier clusters (fewer → no trade, listed).
7. **Exit.** The 15:00 mark five sessions with a mark after the entry, or earlier at the 15:00 mark
   of the session before the month's third-to-last trading session (so the hold never enters
   EOM-1's window); holds shorter than two sessions are not traded (listed). A cluster whose entry
   falls inside an open INV-1 hold is skipped (listed).
8. **H1.** Long ZN from entry to exit at size w.
9. **Placebo benchmark.** The same five-session long ZN hold (size 1) entered at the 15:00 mark of
   the Wednesday (or the next session with a mark) of every calendar week that contains no coupon
   settlement date and no day of EOM-1's window; reported, not a test.
10. **Costs (decision, `desk-v1`).** The desk's all-in cost per order at USD 3k DV01 (an order of
    w × 3k pays the 3k per-order cost scaled by w), two orders per hold. **Stress (`tick-v1`):** one
    tick + USD 2.50 per contract per round trip.

## 2. Windows (`configs/holdouts.toml`, `[inv1]`; by settlement date)

| window | dates | use |
|---|---|---|
| development | 2010-06-07 .. 2018-12-31 | design (the first trade needs 24 earlier clusters, about 2011-06) |
| validation | 2019-01-01 .. 2022-12-31 | confirm |
| holdout | 2023-01-01 .. 2026-11-20 | declared; not run at L1 |

Data: the CARRY-1 extract (`data/studies/carry1`, reader `ustalpha.studies.inv1`; ZT, ZF, ZN, ZB, all
hours, with the desk cost table); every futures bar after 2022-12-31 is physically absent. The
auction calendar is public and complete to 2026-11; only clusters with s before 2023 are scored.

**Prior exposure, stated now.** AUC-1 studied intraday price pressure on auction days (2010-2024; its
holdout 2024-08..2026-11 was run) and is a different question (auction-day concession, not the week
after settlement); EOM-1's holdout read month-end 15:00 prices, which are some INV-1 entry prices. No
post-settlement statistic was ever computed.

## 3. Statistics

Per window: clusters (mid-month, month-end, other), traded holds, mean w, mean gross and net per hold
(bp per USD 3k DV01 at the held size), NW t across holds (lag max(floor(4(T/100)^(2/9)), 2)), hit rate,
annualised Sharpe of the daily series, best and worst hold and the mean without each,
leave-one-year-out t range, the stress, USD per hold and per year; by year. The placebo mean and
H1 minus placebo (Welch t).

## 4. Power, written down now

About 170 development holds. ZN's five-session yield change has a standard deviation of about 9 bp,
so t ≥ 1.5 needs a mean of about 1.0 bp a hold (annual Sharpe about 0.5). The paper's coefficient is
quoted per USD 1bn of issuance-driven inventory and its units (par or duration-weighted) are not yet
verified; no size is implied from it here. The authors report that the effect shrank after 2008: a
pass needs an effect the post-crisis literature does not promise.

## 5. Secondary family (development only; every variant counted; Holm)

1. Total accepted instead of the dealer allotment in I_s.
2. Tenor-matched futures: each auction's share of the cluster held in its own root (2-3y ZT, 5y
   ZF, 7-10y ZN, 20-30y ZB), each leg sized by its own allotment's share, the cluster at w × USD 3k
   DV01 in total, each leg's orders charged at the 3k per-order cost scaled by its size.
3. Hold of three sessions.
4. Mid-month clusters only (s from the 10th to the 20th).
5. Month-end clusters only (s on or after the 25th or on the 1st-2nd).
6. Excluding holds that contain an FOMC statement.

6 tests. Reported, not counted: the stress, by year, the placebo.

## 6. Expectations written down now

After 2010 end investors, not dealers, took most coupon supply, and the paper says the compensation
shrank. ZN rose on average in 2010-2020, so long holds earn some trend; the placebo removes it.
Month-end clusters overlap the period just after EOM-1's buying, when the month-end premium may
reverse. A flat development result is the likely outcome; a fail closes the supply family beyond
AUC-1 for now.

## 7. Kill criteria (fixed now)

1. **Development:** mean net per hold ≤ 0 or NW t < 1.5 → reject.
2. **Validation:** mean net per hold ≤ 0 → reject.
3. **L1 → L2:** if 1-2 pass, Grok and Antigravity study it blind from the same brief, then one
   holdout run by Claude (mean net ≤ 0 → reject; `validated` if NW t ≥ 1.0, else `watch`).

## 8. Process

`research/signals/PROCESS.md` (fast track, section 2a; conventions, section 2b): this file and
`[inv1]` before any study; Claude and Codex study it alone from `research/briefs/signal_inv1_study.md`;
review; FINAL, `decision.json`, trials, registry, page.

## Amendments

### Amendment 1 (2026-12-06, at close; corrections and roster, no rule change)
From the Fable review (`research/audit/fable_review_2026-12-05/INV-1.md`, PASS):
1. **Clock (review item 5).** "The week after coupon settlement" is this project's translation of
   the lineage. Fleming, Nguyen and Rosenberg date issuance by auction date and their positions
   include when-issued positions, so their "following week" starts after the auction week. The
   review tested the sessions between the last auction and settlement (its check D2): nothing was
   lost by entering at settlement.
2. **Lineage units, now read.** Table 7's +3.225 bp (s.e. 0.652) is next-week 10-year excess price
   return per USD 1bn of issuance-driven coupon inventory at market value, 1990-2020, not duration
   weighted. Table 10, panel B (per USD 1bn bought by dealers at auction): 0.461 (s.e. 1.193) in
   2010-2014 and 0.922 (s.e. 1.460) in 2015-2020, neither significant (`review_r1.md`, Literature).
3. **Roster.** The Grok and Antigravity studies owed under the fast track were cancelled; INV-1
   closes on the Claude and Codex studies and the review's independent implementation.
