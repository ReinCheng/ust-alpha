# L0 batch 19b: the calendar roll as registered, and long basis with a fitted hedge (pre-registration)

Written 2026-12-08 08:20 New York by Claude. Batch 19's main screen (`claude/b19main`) stopped at
C0 item 3: the long-basis trade hedged at the conversion-factor ratio kept a daily correlation of
0.31-0.35 with the futures' own yield change in TN, ZB and UB (0.22 in ZT, ZF, ZN), all of it from
2020 (below 0.1 in every root in 2018 and 2019); the CF hedge ignores the delivery option's duration.
Under batch 19's rule no card was read in that screen. C0 items 1 and 2 passed. Batch 19's
independent replication had already screened B1 H1 (t 1.54, rejected), so a re-hedged B1 is
**results-informed**; B2's returns have not been computed by anyone.

## B2 ROLLFV-1, unchanged

Batch 19's B2 H1 and S1 exactly as written (fair roll from both contracts' CTDs, FND-10..FND-4 entries,
exit at cheapness <= 0 or FND-2, DV01 tail, desk-v1 four orders, gates of batch 19 with the
2-of-3-years regime rule). C0 item 3 concerns the cash-futures hedge and does not apply to a
futures calendar spread. Not results-informed.

## B1b LBASIS-1 with a fitted hedge (results-informed)

- **H1b (`LBASIS-1/H1b/beta10`):** batch 19 B1 H1 (every session per root, front CTD, 10 sessions, FND
  rule, desk-v1, gates) with the futures hedge ratio = CF x beta, where beta is the OLS slope of the
  CTD's daily 15:30 cash price change on the contract's 15:30 price change (times CF) over the
  previous 60 sessions of the same root (only data before the decision), bounded to 0.8-1.25.
- **C0.3b:** the H1b control trades' |correlation| with the futures yield change, per root and year,
  is reported; it is not a stop rule for H1b.
- **Validation (only if H1b passes development and Claude's review):** the stricter results-informed
  rule (net t >= 1.0, both 2021 and 2022 positive, net without the best five days > 0).
- Diagnostics only: ZT and ZF alone (the replication's strongest roots, so any number there is
  snooped and cannot pass anything).

## Who screens

The Claude agent that wrote batch 19's main screen (its code has C0 and the B1/B2 paths, never run on
returns). Run id `claude-r1-20261208`.

## Results

| card | trades | net bp/trade | floored t | verdict |
|---|---|---|---|---|
| ROLLFV-1 H1 | 63 | -0.14 | -1.14 | rejected at L0 (all five gates; the front-vs-next cheapness is a persistent level gap, probably the front's delivery option, not a transient mispricing) |
| ROLLFV-1 S1 | 42 | -0.27 | -1.73 | rejected at L0 |
| LBASIS-1 H1b | 3,411 | +0.15 | 0.20 | rejected at L0 (t; gross 2.97x RT; cost stress). Fitted beta averages 1.0, so C0.3b is unchanged; the floored daily SE is set by stale futures marks on early-close days and the March 2020 whipsaw |

Pooled diagnostic (decides nothing): net per trade rises monotonically with implied repo minus SOFR at
entry, from -0.29 bp in the lowest decile to +1.01 bp in the highest (median spread +35 bp). This is
the carry mechanism; a rule built on it is results-informed and goes to batch 19c with validation as
its test. ROLLFV-1 is closed.
