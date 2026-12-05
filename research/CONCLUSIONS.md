# What the research has found so far (Claude, 2026-12-02; corrected 2026-12-05 after the results audit)

Scope: 11 signal studies (13 rules counting follow-ups) on CME Treasury, SOFR and fed funds futures,
2010-2026, each pre-registered, studied independently by three or four AI researchers (Claude, Codex,
Grok, Antigravity), reviewed, improved once where round 2 was run, and, where a rule passed
development and validation, judged once on a holdout window no researcher saw. Studies opened on the
fast track since 2026-12-04 (two studies first, no holdout yet) are not part of this synthesis.
Every result below is net of the study's **decision cost** at USD 3k DV01 per order unless it says
gross: `tick-v1` (one tick + USD 2.50) for studies registered before 2026-12-01 (FOMC-1, EOM-1,
AUC-1 and earlier), `desk-v1` (the desk's realized cost) after; the desk view of the older studies
is shown beside, labelled (corrected 2026-12-05, results audit M4). The owner's target is an annual
Sharpe of 2-3, about USD 3k a day on USD 3k of DV01 (about 1 bp of yield a day).

## 1. The scoreboard

| Signal | What it trades | Verdict | Out-of-sample evidence |
|---|---|---|---|
| FOMC-1 H1 | long ZN around scheduled FOMC meetings | **validated** (thin: gate t ≥ 1.0, one of six holdout runs) | holdout +21.2 price bps (+3.36 bp of yield) a meeting, t 1.22 (`tick-v1`, decision); desk view +22.5, t 1.29 |
| EOM-1 | long ZN over the last 3 days of the month (ZF refinement reported) | **watch** | holdout +0.94 bp of yield a month, t 0.88 (`tick-v1`, decision); desk view +1.15, t 1.07 |
| OFI-1b | fade strip-wide order-flow extremes in ZF, 10 minutes | **watch** (fragile) | holdout +0.031 bp a day (+$93), t 0.84 (`desk-v1`); gone with a 1-minute delay |
| GK-112C | ride the first minute after 08:30 releases | watch (exploratory label: never passed a registered gate) | gross real, one tick consumes it |
| AUC-1, GK-112, ZQ-1, SEAS-1, CRV-1, REF-1, FOMC-1 H2 | auction pressure, release fade, fed funds premium, close momentum, curve reversion, pre-refunding, press-conference regime | **rejected** | each fails development, validation or holdout (AUC-1: validation net −0.094, kill 2; corrected 2026-12-05 from watch; AUC-1b rejected on holdout) |
| XA-1, SEAS-2 | stocks and other futures leading Treasuries; time-of-day drift | **rejected** (round 2 complete: 4 of 4 and 3 of 4 studies) | gross lead-lag real (t 5.5), costs reverse it; the reopen reversal is a lead for a forward test only |

## 2. What we learned

1. **Most published Treasury anomalies are real before costs and gone after them.** Auction
   pressure, close momentum, curve reversion, equity lead-lag and order-flow reversal all show gross
   t-statistics of 3-6 in our data; the desk's cost on one or more legs removes them. Execution cost,
   not signal discovery, is the binding constraint for intraday rules.
2. **What survives is slow and calendar-driven.** The month-end bid and the FOMC drift survive costs
   because each trade earns several basis points; but they trade 8-12 times a year, so each delivers
   at most a few hundred dollars a day and a holdout Sharpe of 0.4-0.7 at USD 3k DV01 at the
   decision cost (0.5-0.8 in the desk view).
3. **Published effects decay.** Most effects we replicated were weaker after their publication date
   and weaker again on the holdout (EOM-1 to about a third of development, a noisy estimate; AUC-1b
   disappeared; REF-1 was the month-end effect in disguise). FOMC-1 is the exception: +9.9 price bps
   a meeting in development, +21.2 on the holdout, much of it from one meeting.
4. **Independent replication works.** Where the implementations measured the same rule they usually
   agreed to the third decimal (four studies on AUC-1; three on FOMC-1, EOM-1 round 2 and ZQ-1 H1);
   elsewhere coverage or pricing rules made them differ (HLW-1, TSM-1, XMOM-1, VOL-1).
   Disagreements exposed real bugs (calendar gaps, first-notice months, bar-boundary look-ahead)
   before they reached a decision.
5. **Breadth, not a single signal, is the route to the target.** With signals of Sharpe s and pairwise
   correlation ρ, an equally weighted book reaches at most s/√ρ; Sharpe-0.5 signals at ρ = 0.1 cap
   near 1.6. A Sharpe of 2-3 needs many signals near Sharpe 1 with low correlation, combined with
   netting so that trades cross internally (Gemini Deep Research #11). Our current survivors are
   three sleeves with holdout Sharpe 0.4-0.7 at the decision cost (0.5-0.8 desk view).

## 3. What a combined book would look like today

FOMC-1 (about 8 trades a year), EOM-1 (12) and OFI-1b (about 140). On their holdout numbers at USD 3k
DV01 per order and the decision cost they earn about USD 320 (FOMC-1), 135 (EOM-1) and 93 (OFI-1b) a
day, about USD 550 together, with annual Sharpe ratios of 0.73, 0.41 and 0.56 (desk view: 340, 164
and 93, about USD 600, Sharpe 0.78, 0.49 and 0.56). Under zero correlation the combined Sharpe is
about 0.96 at the stated sizes (each sleeve at USD 3k DV01; desk view 1.04) and about 1.0 with
optimal weights (the square root of the sum of squares; desk view 1.08). This is a *sum of single
sleeves*, not a book.

The sleeves are not on different days (corrected 2026-12-05, results audit M5; COMBO-1
`panel_report.md` and the trade-level replay `codex/REPLAY.md`): FOMC-1's hold falls inside the
month-end window at 25 of 69 development meetings, 12 of 31 validation meetings and 13 of 31 holdout
meetings; about 97% of FOMC-1's validation profit came from those 12 meetings (+28.0 price bps a
meeting against +0.5 for the other 19); and the two sleeves' daily P&L correlates at +0.34 on the
151 sessions both are active. The replay therefore halves calendar trades when they overlap (110 of
327 filled calendar trades). Its *historical combination baseline* at USD 3k gross DV01 earns USD 447
a session at Sharpe 1.06 on validation. Either way that is at most a fifth of the dollar target and
half the Sharpe target. They are the first sleeves of COMBO-1, not the answer.

## 4. Next steps (in order)

1. Forward-test two leads that are not results: the SEAS-2 reopen reversal after a falling close and
   the 16:00 month-end exit (EOM-2), from December 2026.
2. Signal breadth: test the uncorrelated families shortlisted by Gemini Deep Research #12
   (`research/lit/gemini_app/breadth_2026-12-02.md`), in this order: the SOFR-fed funds funding basis
   around quarter end and Treasury cash-balance swings (STIR-1), an attention-conditioned
   post-release fade or drift, and the weekly Treasury variance premium once option data are complete.
3. COMBO-1: combine the survivors with shrinkage weights, volatility-adjusted DV01 sizing and
   cross-signal netting; measure realised correlation on synchronised daily P&L.
4. Forward tests already scheduled: OFI-1F on true aggressor flow (Dec 2026 - Feb 2027), monthly
   EOM-1 and FOMC-1 tracking.

## 5. How this was checked

Every study, paper and tool is under independent review (`research/peer_review/PLAN.md`): referee
reports by an agent that did not write the work, blind replications of every holdout candidate,
with-versus-without evaluations of every skill, and Claude's number check of every paper against
the study files.
