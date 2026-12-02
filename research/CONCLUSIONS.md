# What the research has found so far (Claude, 2026-12-02)

Scope: 11 signal studies (13 rules counting follow-ups) on CME Treasury, SOFR and fed funds futures,
2010-2026, each pre-registered, studied independently by four AI researchers (Claude, Codex, Grok,
Antigravity), reviewed, improved once, and judged on a holdout window no researcher saw. Every
result below is net of the desk's realized execution cost at the decision size of USD 3k DV01 per
order unless it says gross. The owner's target is an annual Sharpe of 2-3, about USD 3k a day on
USD 3k of DV01 (about 1 bp of yield a day).

## 1. The scoreboard

| Signal | What it trades | Verdict | Out-of-sample evidence |
|---|---|---|---|
| FOMC-1 H1 | long ZN around scheduled FOMC meetings | **validated** (thin) | holdout +21.2 price bps a meeting, t 1.22 |
| EOM-1 | long ZN/ZF over the last 3 days of the month | **watch** | holdout +1.15 bp of yield a month, t 1.07 |
| OFI-1b | fade strip-wide order-flow extremes in ZF, 10 minutes | **watch** (fragile) | holdout +0.031 bp a day (+$93), t 0.84; gone with a 1-minute delay |
| AUC-1 | auction price pressure | watch (AUC-1b rejected on holdout) | effect gone after 2024 |
| GK-112C | ride the first minute after 08:30 releases | watch | gross real, one tick consumes it |
| GK-112, ZQ-1, SEAS-1, CRV-1, REF-1, FOMC-1 H2 | release fade, fed funds premium, close momentum, curve reversion, pre-refunding, press-conference regime | **rejected** | each fails development, validation or holdout |
| XA-1, SEAS-2 | stocks and other futures leading Treasuries; time-of-day drift | **rejected** (round 2 complete: 4 of 4 and 3 of 4 studies) | gross lead-lag real (t 5.5), costs reverse it; the reopen reversal is a lead for a forward test only |

## 2. What we learned

1. **Most published Treasury anomalies are real before costs and gone after them.** Auction
   pressure, close momentum, curve reversion, equity lead-lag and order-flow reversal all show gross
   t-statistics of 3-6 in our data; the desk's cost on one or more legs removes them. Execution cost,
   not signal discovery, is the binding constraint for intraday rules.
2. **What survives is slow and calendar-driven.** The month-end bid and the FOMC drift survive costs
   because each trade earns several basis points; but they trade 8-12 times a year, so each delivers
   at most a few hundred dollars a day and a Sharpe of 0.5-0.8 at USD 3k DV01.
3. **Published effects decay.** Every effect we replicated was weaker after its publication date and
   weaker again on the holdout (EOM-1 to about a third of development, a noisy estimate; AUC-1b disappeared; REF-1 was the month-end
   effect in disguise).
4. **Independent replication works.** Four separate implementations agreed to the last digit on
   every headline number; disagreements exposed real bugs (calendar gaps, first-notice months,
   bar-boundary look-ahead) before they reached a decision.
5. **Breadth, not a single signal, is the route to the target.** With signals of Sharpe s and pairwise
   correlation ρ, an equally weighted book reaches at most s/√ρ; Sharpe-0.5 signals at ρ = 0.1 cap
   near 1.6. A Sharpe of 2-3 needs many signals near Sharpe 1 with low correlation, combined with
   netting so that trades cross internally (Gemini Deep Research #11). Our current survivors are
   three sleeves with Sharpe 0.5-1.0 out of sample.

## 3. What a combined book would look like today

FOMC-1 (about 8 trades a year), EOM-1 (12) and OFI-1b (about 140) are nearly uncorrelated by
construction: different days and different mechanisms. On their holdout numbers at USD 3k DV01
(desk cost) they earn about USD 340 (FOMC-1), 164 (EOM-1) and 93 (OFI-1b) a day, about USD 600 a day
together; with annual Sharpe ratios of 0.78, 0.49 and 0.56 and near-zero correlation the combined
Sharpe is about 1.1 (the square root of the sum of squares). That is a fifth of the dollar target and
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
