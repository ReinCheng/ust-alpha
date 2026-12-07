# FPUT-1 · The front end after an equity drawdown ("Fed put"): pre-registration

Declared 2026-12-07 by Claude from the slow-sleeve cards (`research/lit/slow_sleeves/grok/cards.md`,
rule 3, ranked first) after Gemini Deep Research #29. Pushed before any worker is dispatched (rule
M7). Windows in `configs/holdouts.toml` `[fput1]`. No ZT return conditioned on equity drawdowns has
been computed by this project; only the trigger count and the unconditional 60-session ZT sd
(section 4) were read before this file.

## 0. Idea

After a large equity fall the Fed has eased by more than money markets priced: front-end futures
earn an excess return that is an expectation error, not a term premium, and the link is one-sided
(Schmeling, Schrimpf and Steffensen, JFE 146(3) 2022; Cieslak, RFS 2018; Cieslak and
Vissing-Jorgensen, RFS 2021). Investors learn the reaction function slowly because large easings
are rare. The published horizon is months; Gemini's two-week SR3 strip with a breakeven filter and
a half-retracement exit is not in those papers and is not tested here (its headline +24 bp could
not be confirmed). The trade is a slow sleeve for the book: few trades, long holds, a clock
(equity drawdowns) unlike the desk's other sleeves.

## 1. Rule (H1)

- **Trigger.** ES front contract, daily mark = close of the bar starting 14:59 New York. Daily log
  return, with the return across an ES roll dropped. r20(d) = sum of the last 20 daily returns
  ending at d (at least 18 present). z(d) = (r20(d) − mean) / sd, mean and sd of r20 over the 252
  sessions ending at d−1 (at least 200). Trigger on session d when z(d) < −1.5 and no position is
  open.
- **Trade.** Long the ZT front contract (by volume) at USD 3k DV01, filled at the close of the bar
  starting 15:00 on d (one-minute delay after the trigger mark); exit at the same clock on the 60th
  Treasury session after d. One position at a time: a trigger while a position is open does nothing.
  If ZT's front changes during the hold, roll at that session's exit clock (two extra orders).
  No FOMC exit, no breakeven filter, no early exit.
- **P&L** in yield bp: −(ZT yield change), yield change = price return × 1e4 / 1.9 per contract
  segment; cost desk-v1, two orders per round trip plus two per roll, at USD 3k DV01.

## 2. Windows (`[fput1]`)

| Window | Dates (trigger session) | Use |
|---|---|---|
| Development | 2010-06-07..2017-12-31 (first trigger possible about 2011-06, after 252 sessions) | gate |
| Validation | 2018-01-01..2021-12-31 | gate |
| Holdout | 2022-01-01..2026-08-20 (exit by 2026-11-20) | one run by Claude |

A trade belongs to the window of its trigger; a development trade may exit in validation. A
validation trigger whose exit would fall after 2021-12-31 is dropped (counted), so no bar after
2021-12-31 is read before the holdout.

## 3. Statistics

Primary: mean net per trade (yield bp) with a simple t (trades do not overlap), and the NW t of the
daily marked P&L (flat days zero, lag 20). Reported (never deciding): every trade (trigger date,
exit date, gross, net) by window; hit rate; mean without the best trade; the part of each trade
inside FOMC-1's window (15:00 T−2 to 15:00 T+1) and outside it; benchmark (b) long ZT for 60
sessions from every session (overlapping, mean only); the same rule with ZF (secondary) and, from
2018-06, with the SR3 strip 3rd-6th contracts equal DV01 (secondary); trades in 2022-2023 apart
inside the holdout.

## 4. Power, written now

Trigger count on development data (counts only): 14 non-overlapping triggers 2011-2018 (2011 3,
2012 2, 2013 1, 2014 2, 2015 2, 2016 1, 2017 1, 2018 2): about 12 in development, about 5 in
validation, about 8-10 in the holdout. ZT daily yield sd about 2.6 bp, so a 60-session hold has sd
about 20 bp; with 12 trades the minimum detectable mean (one-sided 5%, 80% power) is about 14 bp.
**The test can only see a large effect, and 2011-2015 sat at the zero lower bound, where a two-year
yield had little room to fall: development is a weak test of the mechanism.** The cost (well under
0.2 bp a trade) does not matter; the noise does. Expected outcome stated now: development and
validation positive but under t 2 is the most likely result, and the holdout contains 2022, the
drawdown in which the Fed tightened, which the rule is expected to lose.

## 5. Gates

- Development: mean net > 0 and t >= 1.0 (the book's admission bar); else reject.
- Validation: mean net > 0; else reject.
- Holdout (one run): mean net <= 0 → reject; NW t >= 2.0 → validated (the project rule for
  registrations from 2026-12-07); otherwise watch. The 2022-2023 trades are not removed.

## 6. Process

Round 1 (development and validation; the extract `data/studies/fput1/` ends 2021-12-31): Codex and a Claude agent, independently; every trade must match. Then
Claude writes `HOLDOUT.md` and runs the holdout once. If it passes development and validation it
enters the BOOK ledger as a slow sleeve.

## Amendments

(none)
