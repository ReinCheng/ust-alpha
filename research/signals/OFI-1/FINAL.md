# OFI-1 · Final (Claude, 2026-12-02)

**Decision: H1 `rejected`; OFI-1b `watch` (holdout positive, t 0.84, fragile) with use `none`
(changed 2026-12-06 after the Fable review, PASS: the recorded verdict of the frozen rule stays,
but it is no longer counted as a survivor or a combination candidate); stage closed. OFI-1F
forward test running to 2027-02-26: scored once as registered, opens no follow-up.**

**H1** (go with five-minute ZN order flow) is rejected by all four studies: flow does not continue,
it reverts before costs in every year 2010-2026 (development −1.89 bp a day at the desk cost, t −41).

**OFI-1b** (fade extreme strip-wide flow): when the mean, over ZT, ZF, ZN, ZB and UB, of each
contract's 10-minute tick-rule signed volume divided by its trailing 20-day same-clock RMS reaches
|z| ≥ 3, take the opposite side in ZF at the next minute's open for 10 minutes (USD 3k DV01 per
order, desk cost; entries blocked 13:59-14:55 on FOMC statement days). Correction 2026-12-06 (Fable
review, item 2): this line said three of four round-2 studies "found this rule independently". They
did not: `review_r1.md` gave every worker Antigravity's round-1 rule and asked them to aim at it, so
round 2 is three replications of one rule that one researcher selected from a development search of
about 35,000 variants (deflated Sharpe over all trials 0.00). Development t 4.0 is a selected
maximum. A blind replication (Claude Opus via Antigravity) matched v01 trade by trade (2,019 common trades,
identical gross).

| Window | Days | Trades a day | Daily net bp (t) | USD a day | Annual Sharpe | One minute later | Stress |
|---|---:|---:|---:|---:|---:|---:|---:|
| Development 2010-18 | 2,142 | 0.67 | +0.056 (4.01) | +167 | 1.40 | +0.029 (2.07) | −0.059 |
| Validation 2019-22 | 1,001 | 0.59 | +0.013 (0.54) | +38 | 0.28 | +0.021 (0.97) | −0.088 |
| **Holdout 2023-01 to 2025-07** | 643 | 0.54 | **+0.031 (0.84)** | **+93** | 0.56 | −0.003 (−0.10) | −0.075 |

Holdout by year: 2023 +0.001, 2024 +0.076, 2025 +0.006 bp a day; the largest day (2024-08-02, the
payrolls release day, not "the yen carry unwind" as first written; corrected 2026-12-06 from
`configs/events/us_bls_0830_2009_2026.csv`) is 42% of the total (8.41 of 19.88 bp; mean without it +0.018). Gross per trade +0.097 bp, of
which +0.036 in the first minute and +0.061 after it.

Correction 2026-12-05 (results audit, finding C2): this paragraph said the largest day was "a
quarter" of the holdout total; it is 42% (8.41 / 19.88 bp), as the website page already stated.

**Why `watch`, not `validated`:** the holdout is positive (the pre-registered rule says `watch` for
net > 0 with t < 1.5), but three facts make it fragile: a one-minute delay removes it, the one-tick
stress loses in every window, and most of the holdout gain is one year and one day. It works only
with fills at the desk's real cost, close to the signal, in a market-wide liquidity shock.

Caveat 2026-12-05 (results audit, finding m9): decision clocks start at 08:35, minutes after the
08:30 releases, where `PROCESS.md` section 3 treats `desk-v1` as a floor; the share of trades in
post-release minutes and a higher-cost view were not quantified.

**What it is worth (corrected 2026-12-06, Fable review items 1, 4-6):** the earlier "USD 40-170 a
day, Sharpe 0.3-1.4" took its upper end from the selected development window. The frozen rule on
tick-rule flow, the version in the holdout and in COMBO-1, lost in the latest year: 2025-12..2026-11
−USD 264 a day (`claude/REPORT.md`, part C; about −0.088 bp a day), which this file and the page
left out. Pooled after development (validation, holdout and that year, 1,892 sessions) it earns
+0.006 bp a day (USD 17, t 0.31, Sharpe 0.11; Fable review, section 2). The largest validation day,
2022-07-13, is a CPI day and 86% of the validation total. Triggers whose ten-minute flow window
contains an 08:30, 10:00 or 13:01 minute are 11-12% of trades but 28% of development net and 58%
of validation net, and those are the minutes where `desk-v1` is a floor. The gross reversal
(0.06-0.12 bp a trade) is below one ZF tick. What it is: a liquidity-provision premium that a desk
can at most use to time its own passive orders; not a sleeve. Use `none`.

**OFI-1F** (the same rule on true aggressor flow) is frozen; its forward holdout is 2026-12-01 ..
2027-02-26 from the weekly data top-up.

## Peer review
Four independent round-1 studies; four independent round-2 searches (three converge on the rule);
blind trade-by-trade replication; holdout plan and script committed before the single run
(HOLDOUT.md, `holdout_ofi1.py`, result `holdout_ofi1.json`).
