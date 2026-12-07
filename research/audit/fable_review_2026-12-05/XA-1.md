# XA-1: Fable review (2026-12-05)

RECOMMENDATION: PASS

The rejection is correct and I would close the signal for good. I re-ran the registered study and its
round 2 on the extract and reproduced every number (7,943 and 582 result fields, no difference), the
code is causal, the cost is applied as registered, and kill criteria 1 and 2 fire by a wide margin
(−0.218 bp of yield a day, t −5.87, in development; −0.373, t −5.63, in validation, at USD 3k DV01
per order). My own checks make the case stronger than the FINAL does, because they show that the
cross-asset part of the rule has no edge even before costs. A rule that trades only on the equity
move earns −0.001 bp a trade gross in development (t −0.2) and −0.014 in validation (t −2.4); the
"+0.026 bp a trade, t 5.5" that the records call a real lead-lag is the 10-year future's own reversal,
more than half of it earned in the first minute after the signal and part of it produced by which
side of the market the first print falls on. The search around the rule was exhaustive (about 16,300
development trials by four researchers: six leaders, nine targets and structures, horizons from one
minute to the whole session, both signs, every conditioner), the literature says the lead lasts
milliseconds, and the only versions left untested need either sub-second execution or data we do not
hold, with no published effect to aim at. No version is worth a study.

## 1. What was tested and the result (short)

- **Rule (H1).** At every minute end 08:35-14:55 New York, compare ZN's last 5-minute move with the
  move implied by ES over the same 5 minutes (slope from the previous 20 sessions). When the gap is
  at least 2 trailing standard deviations, take ZN in the direction of the gap at the next minute's
  open and hold 5 minutes; one position at a time; 13:59-14:30 skipped on FOMC days. Cost: the desk
  cost (`desk-v1`) for two orders at USD 3k DV01. Windows: development 2010-06 to 2018 (2,142
  sessions), validation 2019-2022 (1,001), holdout 2023-01 to 2026-11-20 (never run).
- **Result.** About 8 trades a day. Gross +0.026 bp a trade in development (daily t 5.5) and +0.011
  in validation (t 1.4); net −0.218 bp a day (t −5.87) and −0.373 (t −5.63), about −USD 650 and
  −USD 1,120 a day (Claude). Grok and Antigravity, reading the FOMC rule literally, get −0.238 and
  −0.380; Codex −USD 687 and −USD 977. Kill 1 and kill 2 fire: rejected.
- **Family and exploration.** None of the 324 registered cells is positive at the desk cost in both
  windows. Codex, Grok and Antigravity added 3,816, 596 and 1,584 scripted exploratory rules (and
  Antigravity 8,940 unlogged probes): no rule holds in validation.
- **Round 2 (Amendment 1).** 78 declared variants. All four researchers picked gold or the yen
  "leading" ZF over 15 minutes with a gap of 3-4 standard deviations: development t 2.10-2.53,
  validation −0.018 to −0.051 bp a day. The gate (development t ≥ 2.5 and validation > 0) was not
  met; the holdout stayed unused.

## 2. Verification (errors found, with file:line; effect on verdict)

What I did (scripts and outputs in `XA-1_work/`, checks written down in `DECLARED.md` before running):

- Re-ran `claude/study.py` and `claude/round2.py` unchanged on the extract: 7,943 fields and 582
  fields, no difference from the committed files except the date written.
- Look-ahead: corrupted every ES and ZN price from three (day, minute) points onward; positions
  decided up to that clock did not change (`causal_check.py`). Read the return, slope, scale, fill and
  inventory functions line by line: signals use closes through minute k−1, the slope and the scale use
  the previous 20 sessions only, entry is the open of minute k.
- Recomputed five H1 trades drawn at random from the raw bars without the engine's functions (signal,
  side, entry, exit, gross): 5 of 5 match (`hand_check.py`).
- Costs: two desk orders at USD 3k DV01 on the traded future, the leader not traded, as registered
  (`claude/study.py:226`, `:297`).
- Kill rules: applied to the numbers above, both fire; the FINAL's tables match the four studies'
  results files.

The verdict follows from the rules and none of the points below changes it.

| # | Where | What | Effect on the verdict |
|---|---|---|---|
| 1 | `FINAL.md:4`, `:43-44`; `review_r1.md:20`; `research/CONCLUSIONS.md:23`, `:27-28` | The gross edge is described as an equity or cross-asset lead-lag that is "real before costs" (t 5.5). It is not a lead-lag. The same rule with the slope set to zero (ZN's own reversal, no ES) earns +0.023 of the +0.026 bp a trade; the paired difference is not significant (Antigravity t 0.6, Grok t 0.6). A rule that uses only the ES-implied move earns −0.001 bp a trade gross in development (21,630 trades, daily t −0.2) and −0.014 in validation (t −2.4) (`checks.json`, A; Antigravity reports the same, `gemini/REPORT.md:144-147`). The website page was corrected after the Codex referee report; these four files were not. | None. It changes the lesson: "equity lead-lag" does not belong in the list of effects that are real before costs. |
| 2 | `FINAL.md:38-40` | "The lead from gold and the yen into ZF is real in 2010-2018 (Claude t 3.65)". The t 3.65 is the gap rule; its ZF-only twin has gross t 3.41, and the paired desk-net difference is +0.007 bp a day (t 0.52). Gold alone at Claude's threshold: gross t 1.06 in development, −0.91 in validation (at 4 standard deviations 1.95 and 0.21 gross, 0.55 and −0.61 at the desk cost); the yen alone is negative in both (`checks.json`, C). | None. The round-2 picks were the target's own 15-minute reversal. |
| 3 | `claude/study.py:135-142` (shared by all four studies) | The fill is the first trade print of the entry minute, with the desk cost added. For a rule that fades the last move, that print sits on the favourable side more often than not: in entry bars one tick wide the open is at the favourable end in 54.9% of development trades and 55.9% of validation trades (7 and 6 standard errors above one half), worth about 0.010 bp a trade in those bars. 55% of the development gross and all of the validation gross is earned in the first minute; entering one minute later leaves +0.0095 bp a trade in development (t 2.0) and −0.0015 in validation (`checks.json`, A and B). The desk round trip at USD 3k is a little over a quarter of a tick, less than the half tick paid by crossing the spread once, so "first print plus desk cost" is generous for a rule that must trade at once; at one tick the rule loses 1.6 bp a day. | Strengthens the rejection: the gross t 5.5 is not reachable by the desk. |
| 4 | `claude/study.py:145-168`, `:293` | The 20-day slope and scale include the 13:59-14:30 FOMC clocks that Definition 5 removes, and the blackout ends at 14:29. Under the literal reading H1 is −0.238 bp a day (t −6.43) in development, not −0.218 (t −5.87) (found by the round-1 audit). | None. |
| 5 | `claude/study.py` (no stress row), `:322-331`, `:263-264` | Claude's H1 omits the registered one-tick stress; Holm covers 324 cells without the conditioners (330 registered); the "leader volatility" conditioner compares one day's volatility with its 20-day median rather than the trailing 20-day volatility with its median. | None (the other three studies report the stress: about −1.6 bp a day). |
| 6 | `claude/study.py:73` | Sessions are kept if their last bar is at or after 14:59, which is known only at the end of the day (it drops one unscheduled short session, 2020-06-30). | None. |
| 7 | `FINAL.md:38` | "Entering one minute later cuts the development t to 1.8-2.0": the four studies give 1.25 to 2.01 (1.25 and 1.40 with the original exit). Corrected on the page, not in the FINAL. | None. |
| 8 | `claude/REPORT.md:67` | "About a quarter of a tick, while the round trip costs half a tick": one ZN tick was 0.195 bp of yield on this sample, so the gross edge is about one eighth of a tick and the round trip implied by the published gross and net is a little over a quarter of a tick. | None. |
| 9 | `FINAL.md:48-49` | Lesson 3, "cross-asset moves belong in the book as conditioners", is not a result of any test here. The registered conditioners (slope sign, release days, FOMC days, time of day, leader volatility) found nothing, and the slope-sign split changes sign between the windows. | None. It should be marked as a conjecture or removed. |
| 10 | `README.md` Amendment 1; `claude/round2.py:125-132` | Round 2 was designed after round 1 had scored the whole family in validation, and Claude's script scores validation for all 20 variants before the pick. The "validation > 0" leg of the round-2 gate was therefore not a blind veto. | None: every pick failed it anyway. |
| 11 | Git history; `claude/REPORT.md:15` | The pre-registration commit and the first results commit are 7 minutes apart, and the extract was rebuilt between them after a first run found two years of leader bars missing. Whether a run preceded the registration cannot be audited (results audit M7). | None: the registered rule was rejected. |
| 12 | `research/trials.csv:53-54` | Two rows stand for about 16,300 development trials, of which about 10,500 have no recoverable score (`research/peer_review/recompute/REPORT.md:106-112`). | None for the verdict. Development and validation of this footprint can no longer support any selection. |

## 3. Was the idea tested in its best form? (mechanism, literature, missed versions)

**The mechanism is absent at every horizon the desk can trade.** The registered gap mixes two things:
the leader's move and the target's own move with the opposite sign. Because ZN's 5-minute move is
about 2.5 times as volatile as the ES-implied move, the gap is almost a pure fade of ZN (Grok: 98.7%
of trades). Taken apart on development data (`checks.json`, A and E):

- The leader alone: −0.001 bp a trade gross at 5 minutes (95% upper bound about +0.007), against a
  round trip of about 0.054 bp. Power is not the problem (21,630 trades); the effect is not there.
- A regression of ZN's next move on the ES-implied move, controlling for ZN's own move: at one minute
  ZN makes up 3.6% of the implied move (t 5.7), which is +0.002 bp after a 2-standard-deviation
  equity move; at 5 minutes the slope is 0.011 (t 1.2); at 15 minutes it is −0.045 (t −2.8). The lead
  that exists is over within the minute and is about one twenty-fifth of the round trip.
- So the cost did not kill a real cross-asset edge. At zero cost the cross-asset rule earns nothing.

**The literature agrees, and the study did not miss a paper.** Dobrev and Schaumburg (Liberty Street
Economics, 19 August 2015; checked:
https://libertystreeteconomics.newyorkfed.org/2015/08/high-frequency-cross-market-trading-in-us-treasury-markets/)
find cross-market activity between cash Treasuries and Treasury
futures at offsets of ±5 milliseconds, and that the E-mini leads cash Treasuries at +5 milliseconds;
that is the transmission time between Chicago and New Jersey, and ES and ZN are both matched on CME
Globex, without even that distance (market structure, not a result of that post). Andersen, Bollerslev, Diebold and Vega (*Journal of
International Economics* 73(2), 2007, 251-277; working-paper text checked:
https://www.federalreserve.gov/pubs/ifdp/2006/871/ifdp871.htm) find on five-minute futures returns that stock, bond and currency futures jump together on news, with any
systematic effect restricted to the five minutes after a release. The repository's own evidence map
(`research/lit/academic_evidence_map.md`, section 6) found no published 5-30 minute predictive
regression of Treasury futures on lagged equity, currency, oil or SOFR futures and called this lead
"the least plausible"; my search found none either. Hu, Jin and Pan sort days on the same day's
5-minute stock-bond correlation, which is not known in advance
(`research/lit/gemini_app/verified_leads_2026-12-01.md`). The pre-registration itself expected the
lead to be gone at one minute. XA-1 was a cheap check of a weak prior, and the prior was right.

**Versions I looked for, and where each stands.**

| Version | Status |
|---|---|
| Leader only (no fade of the target) | Tested: Grok (96 cells, all lose in development), Codex (leader-only scores in a 2,448-rule grid), Antigravity (follow and fade), my check. No gross edge. |
| Longer holds: 15, 30, 60 minutes, entry to the 15:00 close | Tested: Codex to 60 minutes; Antigravity 756 session rules at four entry clocks. The best (fade the yen's morning move in ZF) lost in every validation year. |
| Other targets: ZT, TN, ZB, UB, baskets, 2s10s, 5s30s, a fly | Tested by Codex, Grok and Antigravity. Nothing holds in validation. |
| Larger gaps (3-4 standard deviations), other leaders | Round 2, four studies. The picks are the target's own reversal (table above, point 2) and all lose in validation. |
| Several leaders together | Tested: Antigravity's six-leader fit explains 42-48% of ZN's move in the same 15-60 minutes and predicts nothing in the next. |
| Conditioning: release days, FOMC, slope sign, high correlation, leader volatility, time of day | Tested (registered and exploratory). Nothing; the slope-sign split flips between windows. |
| Passive execution of ZN's own reversal (`claude/REPORT.md`, (f)) | Not cross-asset, and not available: the reversal is over within a minute, and a resting order against a sharp move is filled when the move continues. From the second minute the gross is +0.0095 bp in development and zero in validation. The order-flow version of this family is OFI-1b. |
| Sub-minute lead | Cannot be tested on one-minute bars, and it is not this desk's trade: it needs co-located execution and a cost near zero, against firms that work at milliseconds. |
| Overnight hours (18:00-07:00) | Not tested (the extract covers 07:00-16:00). No paper reports it, the same firms arbitrage these contracts round the clock, and the pass-through would have to be about 25 times what New York hours show. Choosing new hours after a failure is a salvage, not a hypothesis. |
| Bund or Gilt leading in London hours | The evidence map calls it the least implausible lead, but cites no measured effect; we hold no Eurex or ICE data; the slow version (INTL-1, weekly) failed development. Not worth buying data for. |
| Slow cross-asset predictors (weeks to months) | Different families with their own studies: XMOM-1, REB-1, VVR-1, TAIL-1, COI-1, INTL-1, each rejected by its first two studies. |
| Foreign central-bank decisions, SOFR futures leading the 2-year | Already dropped at the literature stage (no drift after the announcement; no evidence of a SOFR lead): `QUEUE_proposal_2026-12-05.md:654`, `QUEUE.md:118`. |

Nothing in this list is both untested and better founded than what was run.

## 4. Recommendation in detail (PASS)

No version is worth a study, for four reasons.

1. **There is no gross effect to recover.** The cross-asset component is zero or negative before
   costs at 5 and 15 minutes and 0.002 bp at one minute, with tight error bars. A follow-up would need
   it to be at least 0.05-0.1 bp a trade.
2. **The search is exhausted.** About 16,300 development trials over every reasonable leader, target,
   horizon, sign and condition; Holm p 1.0 and a deflated Sharpe of zero for the best of them. Any new
   rule on these windows would be chosen with full knowledge of what failed.
3. **What is left is out of reach or unfounded.** Sub-second trading is another business; the Bund
   lead needs data we do not hold and has no published size; overnight hours have no stated mechanism
   beyond hope.
4. **The one thing that looked alive was not cross-asset.** All four round-2 picks are the 5-year
   future's own 15-minute reversal with a leader's name on it (paired difference t 0.0 to 0.5), and all
   four lose in 2019-2022.

What the owner should do with the records (I changed nothing):

- Close XA-1 for good and keep its holdout unspent. The 2023-2026 cross-asset minute data were never
  read for this family; nothing here justifies reading them.
- Correct the wording in `FINAL.md:4`, `:38-40`, `:43-44`, `review_r1.md:20` and
  `research/CONCLUSIONS.md:23`, `:27-28`: the gross edge is ZN's own first-minute reversal on trade
  prints; the leaders add nothing before costs. Remove or label as conjecture `FINAL.md:48-49`. Fix
  the two small numbers (`FINAL.md:38`, `claude/REPORT.md:67`).
- Take one general lesson for other intraday studies: a fade rule filled at the first print after
  the signal earns part of its gross from the side of the spread that print is on. Reports should
  show the gross with entry one minute later next to the headline.

## 5. Confidence and what would change my mind

Confidence in PASS: about 95%. The negative result is high-powered, reproduced by four
implementations and by my own decomposition, and it matches the literature.

What would change my mind:

- A published and replicated estimate, on data after 2015, of a cross-asset lead into Treasury futures
  of at least 0.1 bp a trade at one minute or longer. I found none.
- Evidence from Eurex data (if the desk obtains it for another reason) that Bund futures lead ZN by
  minutes in London hours, measured leader-only and before any rule is chosen. That would be a new
  family with its own registration, not a reopening of XA-1.
- The desk acquiring sub-second execution at a cost near zero. That changes the business, not this
  verdict.

Limits of my own checks: the fill-side test covers only the entry bars one tick wide (34% of H1
trades); for wider bars I cannot tell the side from one-minute bars. The lead-lag regression is
development only and descriptive. Neither is needed for the verdict.
