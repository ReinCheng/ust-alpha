# OFI-1 · Review of round 1 (Claude, 2026-12-01)

Four independent studies: Claude, Codex (`max`), Gemini (Antigravity, Neon XHigh), Grok (`xhigh`).

## 1. Agreement

| H1 (ZN, L 5, h 5, \|I_5\| ≥ q80, continuation; desk cost, USD 3k DV01) | Claude | Codex | Gemini | Grok |
|---|---|---|---|---|
| development daily net, NW t | −1.89, −40.8 | −1.888, −40.87 | −1.897, −41.31 | about −1.89, about −41 |
| validation daily net, NW t | about −1.80 | −1.798, −25.88 | −1.798, −25.88 | about −1.80 |
| gross per trade, development | −0.012 | −0.012 | −0.012 | negative |
| calibration year, true flow | loses | −$5,279/day | −$5,500/day | −$5,198/day |
| registered family (336 cells) positive in both windows | 0 | 0 | 0 | 0 |
| verdict | reject | reject | reject | reject |

H1 is rejected by all four (kills 1 and 2); the OFI-1L holdout (2023-01..2025-07) is untouched. Five-
minute flow does not continue: it **reverts** before costs in every calendar year 2010-2026, under
the tick rule and under true aggressor flow. About half the 5-minute reversion sits in the first
minute (bounce and fast liquidity reversion); the other half survives a one-minute delay (Gemini:
1→5 m −0.006 bp a trade, t −4.8). True flow does not repair continuation (true minus tick, same
days: Grok −0.060 bp a day, t −0.43; Codex −$464 a day, t −1.16).

## 2. What each study found (the leads for round 2)

- **Gemini**: fading extreme **strip-wide** flow is the one rule that is positive in all three
  windows. Signal `csvz5` = equal-weighted mean over ZT, ZF, ZN, ZB, UB of 10-minute signed volume
  divided by its trailing 20-day same-minute RMS; when |csvz5| ≥ 3, fade in ZF, hold 10 minutes, skip
  scheduled FOMC statement days and 14:31-14:55. Development +$184/day (t 4.62, Sharpe 1.59, 0.62
  trades a day), validation +$33/day (t 0.49, Sharpe 0.24), calibration on true flow +$52/day
  (t 0.36); one minute later: development t 3.20, validation +0.025 bp a day; stress negative in every
  window. Chosen from about 1,500 script variants (deflated Sharpe 0.63 inside that strip; 0.00 over
  all trials). On tick-rule flow the calibration year loses (−$319/day): the rule needs true flow.
- **Codex**: 5,316 exploratory rules; best TN fade of a 15-minute trailing-volume-scaled imbalance
  after a large 5-minute move, h 30: development +$110/day (t 0.97), validation −$97/day; one day
  (2016-11-09) is 41% of development P&L. On true flow in the calibration year +$189/day (t 1.00).
- **Grok**: 430 exploratory rules; the best is still a loss (UB disagreement filter, −$11/day). A
  filter that fits a property of the tick rule fails on true flow (calibration t −9). Recommends no
  OFI-1F candidate from a search on this calibration year.
- **Claude**: no cell positive in both windows; best development t 0.28. Order flow is better used to
  time passive entries (what the desk's algo does) or to condition slower signals.

Common reading: the only edge is **liquidity-provision reversion after extreme, broad flow**
(several contracts at once, |z| ≥ 3), a few hundredths of a bp a trade gross, about the size of one
desk round trip. It cannot carry a book of many trades a day.

## 3. Conventions (binding for round 2)

- **C1** Scheduled FOMC statement days: no new entries 13:59-14:55; 14:31-14:55 pre-settlement
  decisions may be skipped on every day, but say so.
- **C2** Entry at the open of the minute after the decision; report a one-minute-later entry beside
  every headline (the bounce check) and the 0→1 m versus 1→h split of the gross.
- **C3** Every headline at the desk cost (decision) and at one tick + USD 2.50 (stress).
- **C4** Holm (one-sided for strategy cells, two-sided for contrasts); deflated Sharpe with the
  cross-sectional variance of trial Sharpes and the full count of variants searched, round 1
  included.
- **C5** Desk view by order size (USD a day and Sharpe at several sizes, the max-P&L size): it
  reveals the private cost curve when published next to the gross, so write it ONLY to
  `desk_view_private.json` in your folder (kept out of the public repo by Claude), never into
  results.json or REPORT.md; the public files report the decision size (USD 3k DV01) only.

## 4. Round-2 task

Part A: apply C1-C5 to H1. Part B: **one follow-up design (OFI-1b, tick-rule flow, historical
windows)** chosen on development only from at most 20 variants declared before running them (list
every one), at the desk cost: aim at what round 1 says could pay: fades of extreme broad flow
(strip or basket aggregates, |z| ≥ 2.5-4, normalised by trailing same-minute volume), few trades,
holds of 10-30 minutes, the contract (or DV01-weighted basket) that the cost model makes cheapest
per unit of edge, entry one minute later. Report development and validation (validation is seen)
with concentration lines, the stress, trades a day, USD a day, and whether it passes the gate of
README Amendment 1. Part C: **one OFI-1F rule on true flow**, fixed from the calibration year
2025-12..2026-11 (at most 20 declared variants, may be the OFI-1b rule unchanged), for the single
forward test on 2026-12-01..2027-02-26 once that data has been recorded.
