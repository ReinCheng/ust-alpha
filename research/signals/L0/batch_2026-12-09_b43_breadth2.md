# L0 batch 43: five breadth designs from idea round 42 (pre-registration)

Written 2026-12-09 by Claude (push time in git), before any return of these cards was computed.
Source: `research/ideas/round42_2026-12-09/SCOUT_BREADTH.md` cards 2, 4, 5, 6 and 7 (no returns were
computed there). Each card's "Exact rule" section is binding; this file wins where they differ.
TIPSRES-1 (card 3) waits: it needs a TIPS cash cost the desk table does not give.

| card | scout section | lane | windows |
|---|---|---|---|
| **XFLOW-1** fade a root's own order-flow shock against its neighbouring roots | 2 | futures, 1-minute / tick-rule flow | development 2010-06-07..2018, validation 2019-2022, recent 2023-2024 |
| **AUCSECT-1** the auction concession as a DV01-neutral fly around the auctioned tenor, all coupon tenors pooled | 4 | futures | same |
| **EVBETA-1** after a release, each tenor converges to its own end-of-day beta against ZF, pooled over about 90 release days a year | 5 | futures | same |
| **CASHPANEL-WF-1** one walk-forward model over the card's 15 cash characteristics, long-short inside each maturity bucket | 6 | cash (FedInvest 2011-07 on) | walk-forward test years 2014-2024; decision 2019-2024 |
| **XSROOT-WF-1** walk-forward cross-sectional ranking of the six futures roots | 7 | futures, daily | walk-forward test years 2013-2024; decision 2019-2024 |

## Pass rules

- XFLOW-1, AUCSECT-1, EVBETA-1: batch 31 rules (development floored daily t >= 2, gross >= 3x the
  round trip, the batch 16 book admission on development and validation, net > 0 in recent), Holm
  within each card's secondaries.
- CASHPANEL-WF-1 and XSROOT-WF-1 (walk-forward): 2019-2024 Sharpe >= 0.7, NW t >= 2, at least 4 of 6
  years positive, and above the 95th percentile of a 100-run placebo that shuffles the feature-to-asset
  mapping inside each date; the 2013-2018 test years reported for information.
- **Two independent builds must agree** on pass or fail for any card to pass (lesson of batch 42:
  CLOCKWF-1's builds gave 0.37 and 0.87).

## Common rules

Seal at 2025-01-01 (a test asserts the latest date loaded); desk-v1 at USD 3k DV01 via
`ustalpha.eval.desk_cost` and the `ustalpha.cashrv` buckets, never printed; tick-v1 for STIR; front
contract by `data/ref/v1/rolls_volume.parquet`; OPS-1 buyback days from 2024-05-01 excluded; every
data ruling written in the report before results; candidate ids exactly `<ID>/<arm>/<build>`.

## Who screens what

- XFLOW-1 and EVBETA-1: A (`claude/b43a/`, `claude-r0-20261209`) and B (`claude/b43b/`, `claude-r1-20261209`).
- AUCSECT-1 and XSROOT-WF-1: C (`claude/b43c/`, `claude-r0-20261209`) and D (`claude/b43d/`, `claude-r1-20261209`).
- CASHPANEL-WF-1: E (`claude/b43e/`, `claude-r0-20261209`) and F (`claude/b43f/`, `claude-r1-20261209`).

## Results

| card | screen | development | validation (2019-2022) / decision (2019-2024) | recent 2023-2024 |
|---|---|---|---|---|
| XFLOW-1 H1 | A | 2186, -0.058 bp, t -7.8 | 887, -0.071, t -7.8 | 336, -0.079, t -4.3 |
| XFLOW-1 H1 | B | 3103, -0.076, t -11.8 | 1269, -0.090, t -11.9 | 535, -0.110, t -6.8 |
| EVBETA-1 H1 | A | 2592, -0.054, t -1.1 | 1362, -0.026, t -0.3 | 660, +0.079, t +0.5 |
| EVBETA-1 H1 | B | 2602, -0.054, t -1.10 | 1362, -0.026, t -0.31 | 660, +0.078, t +0.54 |
| AUCSECT-1 H1 | C | 381, -0.008, t -0.09 | 214, +0.306, t 1.68 | 94, +0.135, t 0.80 |
| AUCSECT-1 H1 | D | 350, +0.030, t 0.34 | 205, +0.245, t 1.28 | 83, +0.221, t 1.26 |
| XSROOT-WF-1 | C | 2013-2018 Sharpe -0.24 | 2019-2024 Sharpe 0.15, t 0.32, 3/6 years | |
| XSROOT-WF-1 | D | 2013-2018 Sharpe -0.15 | 2019-2024 Sharpe -0.35, t -0.86, 2/6 years | |
| CASHPANEL-WF-1 | E | 2014-2018 Sharpe 0.18, t 0.54 | 2019-2024 net Sharpe 0.37, t 1.57, 5/6 years, placebo 100th pct | |
| CASHPANEL-WF-1 | F | 2014-2018 Sharpe -0.14, t -0.33 | 2019-2024 net Sharpe 0.48, t 1.32, 3/6 years, placebo 100th pct | |

**Decision (Claude, 2026-12-09): all five cards rejected; both builds agree on every card.**
- XFLOW-1: the cross-root fade is real before costs (gross t 3.3-4.7) but worth 0.02-0.03 bp, a
  quarter to a half of the round trip, and gone by 2023-2024.
- EVBETA-1: development gross about zero.
- AUCSECT-1: development net about zero (gross 0.9-1.4x the fly's round trip); positive in
  2019-2024 in both builds, which is after-the-fact and does not rescue development; the 2-year fly
  is the only tenor positive in all three windows (a results-informed lead, not a card).
- XSROOT-WF-1: no information (IC about zero; the book drifts into a static ZN-ZT curve position).
- CASHPANEL-WF-1: the model ranks cash CUSIPs better than chance (above every placebo; rank IC
  0.04-0.08; gross 0.18-0.23 bp a pair in 2019-2024), but net of desk cash costs the Sharpe is
  0.37-0.48 and it fails at 2x cost. A real but cost-bound cross-sectional signal: a candidate input
  for a combined cash book, not a sleeve.

Record note (2026-12-09): trial ids follow `<ID>/<arm>/<variant>` with an ID of one hyphen, so
XSROOT-WF-1 and CASHPANEL-WF-1 are logged as `XSROOTWF-1` and `CASHPANELWF-1`; arm suffixes such as
`S1-5y` were moved into the variant; rows whose statistic was undefined (empty sample) are logged as
`failed` with the reason in the note.
