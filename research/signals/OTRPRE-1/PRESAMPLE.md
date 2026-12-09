# OTRPRE-1: one-time test on the pre-2018 cash history (pre-registration)

Written 2026-12-08 by Claude (push time in git), before the pre-2018 FedInvest prices were built into
the cash table or read by any study.

## Why

OTRPRE-1 (short the current on-the-run note from the new issue's announcement to its issue, hedged;
`research/signals/L0/batch_2026-12-08_b33_twins.md`, scout card `CARDS_round2.md` Rank 5) was the
cash lane's best lead: positive in every year 2018-2024 in two independent builds, gross 8-10x the
round trip, but rejected at L0 for power (46-74 development events), a floored daily t of 1.15-1.83
and year concentration. On 2026-12-08 the owner added FedInvest daily prices from 2011-07-01 to
2017-12-29 by hand (`data/raw/fedinvest/manual_inbox/`; audit: about 1,750 dates, 300-390 CUSIPs a
day, no duplicate keys). No study has read those years, so they are an untouched sample for the rule
as it was frozen on 2026-12-08.

## Rule (frozen)

- Code: screen D's `research/signals/L0/claude/b33d/run_b33d.py` (the stricter build; its OTRPRE-1
  H1 and S1 exactly as committed in 3946fdb) and, as a replication, screen C's
  `research/signals/L0/claude/b33c/run_b33c.py`. The only change allowed is a new sample name
  `presample` = 2011-07-01..2017-12-29 (or the first FedInvest date on disk at the run, if the owner
  adds earlier years before it; the run records the span), with the same calendar, bracket, spike,
  financing (EFFR before SOFR exists, as the engine already does), SOMA-fee and cost rules.
- Decision variant: H1 with the SOMA fee charged (`OTRPRE-1/H1`), as in batch 33. S1 (twin hedge) is
  reported beside it and decides nothing.

## Pass rule (one run, no retries)

H1 passes the pre-sample if, in screen D's build: net > 0, floored daily t >= 2.0, net > 0 in at
least five of the seven calendar years 2011-2017 (2011 is half a year), and net > 0 at 2x cost.
Screen C's build must agree in sign. A pass makes OTRPRE-1 a book candidate subject to (a) the
repo-special question (no CUSIP repo data is held; the break-even special in batch 33 was about
35-45 bp a year) and (b) a forward ledger from 2027-01. A fail closes OTRPRE-1.

## After the run

The pre-2018 years then join the cash lane as an earlier sample for later cards (a `presample`
window in `configs/holdouts.toml`), but only after this one-time read.

## Result (run once, 2026-12-08)

Both frozen builds ran once on 1,626 sessions (2011-07-01..2017-12-29), through the wrappers
`presample/run_presample_d.py` and `presample/run_presample_c.py` (outputs `results_d.json`,
`results_c.json`). The wrappers import the batch-33 scripts unchanged (sha256 recorded); the only
deviation: screen C's EOM-1 cash-proxy diagnostic raised on this window (a proxy trade without
funding or DV01), so it was replaced by a zero series and that correlation is not reported; it
decides nothing.

| build | events (dates) | net bp/event | date-clustered t | floored daily t | years > 0 | net at 2x cost | gross / round trip |
|---|---|---|---|---|---|---|---|
| D (decides) | 84 | +0.50 | 4.07 | **1.96** | 5 of 7 (2013-2017; 2011 -0.55, 2012 -0.04) | +0.44 | 9.8x |
| C (replication) | 126 trades (100 dates) | +0.36 | 3.50 | 2.15 | 5 of 7 (2013-2017; 2011 -0.48, 2012 -0.06) | +0.30 | 9.4x |

S1 (twin hedge, D): +0.30 bp, floored t 1.81. S2 (exit the day before the auction, D): +0.08,
floored t 0.65 (the premium is again lost after the auction). D's break-even repo special: about 44
bp a year.

**Verdict (Claude, by the rule above): fail. OTRPRE-1 is closed.** D's build meets three of the four
conditions (net > 0, five of seven years, positive at 2x cost) and misses the fourth, floored daily t
>= 2.0, at 1.96. C agrees in sign (and its floored t is 2.15), but the rule decides on D. The effect
itself replicated in size: +0.50 bp an event in 2011-2017 against +0.53 in 2018-2020, positive in
every year 2013-2024 in both builds. It is closed under the pre-registered rule; any further use
(for example a paper forward ledger from 2027) would be a new, explicitly exploratory decision by the
owner, not an admission.
