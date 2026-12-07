# CRV-1: Fable review (2026-12-05)

RECOMMENDATION: PASS

The rejection is correct and I would close the signal for good. I re-ran the registered study on its
extract and reproduced every number (6,189 result fields, no difference); the code is causal, the
cost is applied as registered, and kill criterion 1 fires by a wide margin (development −0.071 bp
of yield a day, t −2.58, at USD 3k DV01 per leg). The idea was also tested widely enough: more than
8,000 variants across four researchers, and no fade passes its gate at the decision size. My own
checks make the case stronger than the FINAL does. The gross edge of the registered rule is weaker
than "+0.045 bp a trade in both windows" suggests: in development most of it is gone two minutes
after the signal, and in validation all of it comes from 2022. The one lead the FINAL keeps open,
executing the structure as a single spread order, does not survive a direct bound: at half the cost
no registered fade cell passes, and the rule itself is at zero. A slower version (days instead of
minutes) is a different family whose neighbours (FLY-1, HLW-1, MMOM-1) are rejected by their first
two studies, and my development-only check finds it weak. No version is worth a study.

## 1. What was tested and the result (short)

- **Rule (H1).** DV01-neutral 2s10s (long ZN, short ZT). When the 60-minute move is at least two
  trailing standard deviations, fade it for 60 minutes; decisions every minute 08:35-14:55 New
  York; entry at the next minute's open; one position at a time; each leg pays the desk cost
  (`desk-v1`) for two orders at USD 3k DV01. Windows: development 2010-06 to 2018, validation
  2019 to 2022, holdout 2023-01 to 2026-11-20 (never run).
- **Result.** About 1.5 trades a day. Gross +0.042 / +0.051 bp a trade (development / validation);
  the two legs cost about 0.09 bp. Net −0.071 bp a day (t −2.58) in development and −0.054
  (t −1.09) in validation, about −USD 213 and −USD 161 a day. The four studies are within 0.007 bp
  of each other.
  Kill 1 fires: rejected.
- **Family and round 2.** 252 registered cells (no cell passes; Holm p 1.0), Codex 4,847 exploratory
  trials, Antigravity 3,106, Grok 64, then 80 declared round-2 variants. Best at the decision
  size: an Antigravity three-structure book (V18), development t 2.15 and validation +0.0015 bp a
  day (t 0.03); Codex's 5s30s fade, development t 1.61 on 56 trades. The follow-up gate (development
  t ≥ 2.5, validation > 0) was not met; the holdout stayed unused.

## 2. Verification (errors found, with file:line; effect on verdict)

What I did: read the pre-registration, the four studies, the review, the FINAL, the V18 audit, the
page and the trial rows; re-ran `claude/study.py` on the extract (identical output); recomputed five
H1 trades by hand from the raw bars (signal, side, entry, exit, net: 5 of 5 match); re-scored all 20
of Claude's round-2 variants; ran the checks listed below. Scripts and outputs are in `CRV-1_work/`.

Causality: the signal uses closes up to the minute before entry, the scale uses earlier days only,
the contract choice is known before the session, and exits use the exit minute's open or the last
close before it. I found no look-ahead in the signal. Costs follow README section 1 item 7 and
`PROCESS.md` section 3. The verdict follows the kill rules.

Errors and gaps, none of which changes the verdict:

| # | Where | What | Effect |
|---|---|---|---|
| 1 | `claude/study.py:318` | The FOMC blackout slice ends at 14:29; the registered text ("13:59-14:30") includes 14:30. | 50 position entries differ; development −0.0711 → −0.0699 (t −2.53), validation −0.0536 → −0.0516. None. |
| 2 | `README.md:49` | The blackout does not cover the eight scheduled statements released at 12:30 in 2011-2012 (a design gap, not a coding error). | Masking 12:29-13:00 on those days: development −0.0694 (t −2.53). None. |
| 3 | `claude/study.py:163-172` | The trailing scale keeps the FOMC-window clocks and uses the population standard deviation; the literal reading drops those clocks. | Antigravity reports both: 0.003 bp a day. None. |
| 4 | `claude/study.py:233-236` | A signal whose entry minute has no print on a leg is dropped but still blocks the next hour; requiring a print in the entry minute selects trades on something not known at the decision (about 6% of signals). | Non-blocking versions give −0.072 (Codex, Antigravity). None. |
| 5 | `claude/round2.py:76-84` | The overnight exit uses the next day's traded contract without checking it is the same contract: 8 of 414, 5 of 290, 4 of 324 and 20 of 1,383 trade days span a contract switch. | With those dropped, development t moves 1.50 → 1.17, −1.40 → −0.77, 0.36 → −0.03, 0.08 → 0.04. Still far from the gate. |
| 6 | `claude/round2.py:137` | The stress uses one fixed tick value per root; ZT's tick was twice as large before 2019, so the development stress is understated. | Stress only. None. |
| 7 | `claude/round2.json` | Only 1 of 20 variants and no pick numbers are in the committed file (withheld on 2026-12-02, not restored). Claude's round 2 cannot be checked from the file. | My re-score: best development t 1.57 at USD 1k per leg, 1.26 at USD 3k; every variant with positive validation has development t below 1. Gate fails. |
| 8 | `FINAL.md:55-62` | The paragraph says "at the decision size", but the Grok row (t 1.85) is at USD 1k per leg and the Claude row has no numbers. | Presentation. None (cost per unit is higher at USD 3k). |
| 9 | `README.md:115`, `review_r1.md:48`, `FINAL.md:65`, `audit/REPORT.md:22,93` | The follow-up gate does not state a size. The review invited legs of USD 1k-3k; at its own size (USD 1k wings) V18 has development t 2.72 and validation +0.0116 bp a day (t 0.25), which meets the amendment's words. The FINAL applied USD 3k (README section 7) and the audit called the smaller size a scope violation, which contradicts the review's own task text. The conflict was settled after the result was seen. | I agree with the outcome (see section 4), but it should be recorded as a dated amendment, like results-audit items M1-M3. Does not touch H1. |
| 10 | `FINAL.md:4-5,25`; page abstract | "A small, real gross edge (about +0.045 bp a trade in both windows)" is overstated. Development gross per trade is +0.042 at the registered entry, +0.029 one minute later, +0.009 two minutes later (daily t 0.48) and +0.016 five minutes later. Validation gross is +0.25 a trade in 2022 and +0.03, −0.03, −0.02 in 2019-2021. | Makes the rejection stronger. The FINAL and the page should carry the delay and by-year lines that the Codex and Antigravity reports already show. |
| 11 | git history | The pre-registration was committed three minutes before the first results (results audit M7). | Not auditable; irrelevant to a rejection. |

## 3. Was the idea tested in its best form? (mechanism, literature, missed versions)

**The mechanism was tested fairly, and the binding problem is the size of the effect, not a
convention.** Prices revert after a large relative move, but by 0.03-0.07 bp a trade at any
frequency that trades often. That is no more than one leg's cost and a fifth of a tick or less.
Bars are built from trade prints, so part of even this is bid-ask bounce and stale prints in the
2-year leg, which no order can capture.

**Single-order or passive execution does not rescue it.** The FINAL records spread-book execution
("one cost instead of two or three") as a lead. I bounded it with the study's own data:

| Cost charged | H1 development | H1 validation | Registered fade cells (126) with development t ≥ 2 and validation > 0 |
|---|---|---|---|
| full | −0.071 (t −2.58) | −0.054 (t −1.09) | 0 |
| half (one leg set) | −0.005 (t −0.17) | +0.008 (t 0.17) | 0 (also 0 with a one-minute delay) |
| zero | +0.062 (t 2.26) | +0.070 (t 1.47) | 79 (60 with a one-minute delay) |

Across the fade cells (one-minute delay) the median gross is 0.24 of the cost; 80% earn less than
half their cost in development and 92% in validation. Even the busiest butterfly cell (14 trades a day) earns about
0.03 bp a trade before any cost. A spread order would have to cost well under half of two outright
legs, and under a quarter for the median cell. A web search returned CME's statement that the spread's minimum tick equals
the front leg's tick, which would make a taker pay roughly one leg's spread, not a fraction of it;
I could not open the CME page itself, so that sentence is unverified and the table above does not
depend on it. We hold only one-minute trade bars for those spreads (no quotes) and the desk has no
cost for them. Earning this edge passively is market making, which needs queue priority the desk
does not have. This is not a signal study.

**Slow, large fades are not cost-limited; they are too rare and unstable.** Fades of 3-sigma moves
held for hours earn 0.2-0.5 bp a trade gross, well above the cost, but trade 7-60 times a year. Among
Codex's 1,513 decision-size exploratory fades the best development t is 2.58, which is what a search
of that size produces by chance. The best candidates fail forward: V18 earned USD 103 a day in
development and USD 5 in validation at USD 3k; excluding 2020 it lost money in 2016-2022, and in 2021-2022
it lost before costs. That matches the registered mechanism: the fade works when moves are flow and
loses when the curve reprices policy.

**Literature.** What I checked, and how.
- Brandt and Kavajecz, "Price Discovery in the U.S. Treasury Market: The Impact of Orderflow and
  Liquidity on the Yield Curve" (Journal of Finance 59(6), 2004; https://www.nber.org/papers/w9529;
  abstract checked): order-flow imbalances explain up to 26% of day-to-day yield changes on days
  without major announcements, and the effect is permanent, not transitory. Flow-driven curve
  moves are therefore partly information, which limits reversion. The studies did not cite it; it
  supports the result.
- Dare, "Statistical arbitrage in the U.S. treasury futures market" (University of St. Gallen
  Economics Working Paper 2017-16; https://ideas.repec.org/p/usg/econwp/201716.html; full text
  read; not peer reviewed; the studies missed it). A cointegration portfolio of the 2-, 5-, 10- and
  30-year futures on one-minute quotes, April 2010 to December 2015: enter at a deviation of two
  standard deviations from a one-month mean, exit inside one, hold up to about three weeks, trading
  at bid and ask. It reports about 6% a year over an equal-weight futures portfolio, t about 2.2, on
  96 periods. This is a multi-day level trade, not an hourly fade; its sample is the zero-rate
  years in which our own curvature fades also worked; it has no fees and an unusual benchmark.
- Chua, Koh and Ramaswamy, "Profiting from Mean-Reverting Yield Curve Trading Strategies" (Journal
  of Fixed Income 15(4), pages 20-33; reference and summary from a web search, paper not read):
  mean-reversion trades on the level, slope and curvature of the cash curve with one-month holds.
- Duarte, Longstaff and Yu (RFS 20(3), 2007): cited from FLY-1's pre-registration, not re-checked
  here; monthly swap-curve butterflies, 1988-2004.
I found no peer-reviewed study of intraday reversion in Treasury futures curves, as the
pre-registration says.

**The one version not tested here: days instead of minutes.** CRV-1 stops at the next day's close,
and FLY-1 starts at weeks with a five-year mean. To judge whether the gap is worth a study I ran one
descriptive check on development data only (validation not read; plan fixed in the script header
before running; `CRV-1_work/checks_c_multiday_dev.py`):
- Five-day variance ratios of the seven structures on 15:00 marks are 0.91-0.95 for the front-end
  structures and 1.02-1.09 for the long-end ones; none differs from 1 (|z| ≤ 1.4).
- One fixed rule (fade a 5-day move of two trailing standard deviations, hold 5 days, desk cost once)
  trades 7-8 times a year per structure. Net per trade: 2s10s +1.30 bp (t 1.36), 2s5s +1.43
  (t 1.81), 2s5s10s +1.03 (t 1.27), 5s30s +0.64 (t 0.84), 5s10s +0.34 (t 1.03), 10s30s −0.02,
  5s10s30s −0.48. That is USD 32-116 a day for the five positive structures at USD 3k, with no t
  above 2, in the
  window most favourable to it (the front end was pinned near zero until 2015), and the three best
  structures all share the 2-year leg.
- Power on the clean window: about 27 trades per structure in 2023-2026 with a per-trade standard
  deviation of 6-7 bp gives a minimum detectable effect of 2.3-2.8 bp for the front-end structures,
  about twice the development estimate.
- Evidence against from inside the project: CRV-1's own overnight fades lose in validation (t −1.3
  to −3.0); FLY-1 (weekly curvature value), HLW-1 (20-session curve fade) and MMOM-1 (the opposite,
  monthly momentum) are each rejected by their first two studies; and the unverified
  practitioner notes in `research/lit/gemini_app/rv_2026-12-03.md` report that level and slope
  reversion failed after 2015.
So the slower version has a weak base, low power and rejected neighbours. It is not a reason to
reopen CRV-1.

**Other versions considered and set aside.** Flow-conditioned fades (true aggressor data exist only
for the last twelve months, inside the unused holdout, and OFI-1b's outright flow fade is about
0.03 bp a day); event subsets (auction, release, FOMC, month-end and volatility conditioners all
|t| ≤ 1.24 on H1; AUC-2, OPS-1 and INV-1 own the event versions); regression, PCA and cointegration
weights (tested by Antigravity and Grok: they lose or amplify bounce); regime gating (motivated by
the failed results, and the unused window is almost all an active-policy regime).

## 4. Recommendation in detail (PASS reason)

1. **The registered rule is dead at any realistic cost.** It needs a round trip below half of what
   the desk pays on two legs just to reach zero, and its gross edge is not robust to a two-minute
   delay (development) or to removing one year (validation).
2. **The search is exhausted.** More than 8,000 variants across structures, lookbacks from 15 minutes
   to the whole day, holds from 15 minutes to the next close, thresholds from 1.5 to 3.5 sigma,
   day-part and event filters, hedged weights, sizes of USD 1k-3k, and one-minute delays. Nothing
   reaches its gate at the decision size, and the deflated Sharpe of every best cell is zero.
3. **The best survivors are too small to matter even if real.** USD 30-100 a day in development at
   USD 3k per leg against a target of USD 3k a day, with validation near zero and a largest daily
   loss above USD 45k for V18. Sizing up does not change the Sharpe.
4. **Do not run the holdout on V18.** Its family was the round-1 exploratory winner whose validation
   had already been seen, so the validation veto was not independent; at the decision size it
   misses the gate; its validation profit is one year. My estimate is no better than an even chance
   of a positive holdout mean and a small chance of t ≥ 1.5, and a pass would be a sleeve of tens
   of dollars a day. One more holdout draw adds false-positive risk for no decision value. The
   `[crv1]` window (2023-01-01 to 2026-11-20) therefore stays unspent for curve statistics; the
   other curve studies that declared the same dates never ran them either.
5. **Housekeeping (not a study).** Record item 9 as a dated amendment; add the delay and by-year
   lines to the FINAL and the page (item 10); restore or regenerate `claude/round2.json` (item 7);
   reword the FINAL's execution lead to say that half the cost is not enough.
6. **What I am not recommending.** A days-horizon residual fade under a new ID. If the owner ever
   wants the curve family closed at every horizon, it is one L1 card with the power stated as weak;
   I would not spend quota on it ahead of the uncorrelated families already queued.

## 5. Confidence and what would change my mind

Confidence in the rejection of H1: very high (exact re-run, four agreeing implementations, hand
check of trades). Confidence that no intraday version is worth a study: high (about 90%).
Confidence that the slower version is not worth a study: moderate to high (about 75%); my check is
one fixed rule on development only.

What would change my mind:
- A measured desk cost for single-ticket curve trades (spread book or internal crossing) below a
  quarter of the two-leg cost, shown on fills. That would be an execution study with quote data,
  and it would need a new holdout declaration.
- Twelve or more months of quote and aggressor data showing that fades conditioned on one-tenor
  flow earn several times the unconditional 0.04 bp, measured at quotes rather than prints.
- Peer-reviewed post-2015 evidence of days-horizon curve-residual reversion in futures after costs.
- Not a reason: any further variant mined from the existing trial ledgers.
