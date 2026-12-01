# Research order

Agreed with the owner on 2026-11-30. The roadmap (`docs/ROADMAP.md`, step 5) fixed only the first
study; after each study the next one is chosen by the rules below, and this file records the order and
the reason for each place. Statuses live in `registry.toml`.

## How the next signal is chosen

1. **Data with a long history.** The test must run on data we hold since 2010 (1-minute bars,
   settlements, STIR futures, options), so that development, validation and a one-time holdout can be
   kept apart. Ideas that need trade-by-trade order flow or depth wait until enough months that no one
   has looked at have accumulated (the free trade window is 12 months, depth 1 month).
2. **Effect at least three times the round-trip cost.** GK-112 and AUC-1 were real intraday effects
   that one tick of cost removed.
3. **Strong public evidence** (peer-reviewed or central-bank research) and a clear mechanism.
4. **An unused holdout for that family of events.** Used: Treasury auctions (AUC-1), month ends
   (EOM-1). Still clean: 08:30 releases 2024-01..2025-07 (GK-112 never ran its holdout), FOMC
   meetings (never studied).
5. **Rotate the books**: intraday (A, B), one to ten days (C, D), weeks (E), STIR.

## Done

| # | Signal | Book | Why it came here | Status |
|---|---|---|---|---|
| 1 | [GK-112](https://reincheng.github.io/ust-alpha/signals/gk-112/) fade the first minute after 08:30 releases | A | Roadmap step 5: the only round-3 quick-test survivor testable on 1-minute bars since 2010; release times fixed in advance; hundreds of events | rejected (GK-112C, ride it: watch) |
| 2 | [AUC-1](https://reincheng.github.io/ust-alpha/signals/auc-1/) Treasury auction price pressure | A/B | Roadmap's next two (GK-115, CX-056) need order flow that exists only for the last 12 months, mostly already seen, so no clean holdout; CX-056 was below cost. Auctions: Fed research, minute-exact times, 1,000+ auctions since 2010 | watch (AUC-1b rejected on the holdout) |
| 3 | [EOM-1](https://reincheng.github.io/ust-alpha/signals/eom-1/) month-end duration bid | C | Lesson from 1-2: move to holds of days where the effect is many times the cost; shortlist #2 | watch (first positive holdout) |

## Next, in order

| # | Signal | Book | Why here |
|---|---|---|---|
| 4 | **FOMC-1**: Treasury returns around FOMC meetings, (a) the multi-day window around the meeting, (b) the statement-to-press-conference reversal (shortlist #1) | C + A | FOMC holdout untouched; moves of several bp per event against a 1.4 price bp cost; all data in hand (Treasury and STIR futures since 2010, FOMC calendar, Treasury options for a skew conditioner). Both designs share the meeting days and the holdout, so they are one study |
| 5 | **ZQ-1**: risk premium in deferred Fed funds futures | E / STIR | First STIR signal; strong evidence; tiny cost. Weak sample in the 2010-2015 zero-rate years |
| 6 | **ROLL-1**: the incoming contract cheapens during the quarterly roll | D | About 66 rolls per contract since 2010; traded as a calendar spread with a small cost |
| 7 | **GK-401**: fade the long-end overreaction to a short-rate impulse | D | All data in hand; grade-B evidence |
| 8 | **08:30 releases, second design**: ride the first minute, filtered by the size of the surprise | A | Uses the still-clean 2024-01..2025-07 holdout; needs a free source of surprises |
| 9 | Order-flow family (GK-115, CX-056, GK-113, GK-114, CX-314, GM-311) | A | Waits for months of unseen trade and depth data from the weekly top-up (about mid-2027) |
| later | Repo, cash-futures basis, cash relative value | C-E | Need cash Treasury and repo prices that the Databento Standard plan does not cover |

The order can change when a study teaches something new; every change is dated here.
