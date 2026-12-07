# Catalogue screen, 2026-12-05: what is left to study

Claude, 2026-12-05. Inputs: `research/ideas/catalog.csv` (931 rows), `final/final_list.csv`, the
registry, `in_study.toml`, `pending_studies.toml`, `QUEUE.md`, the four `QUEUE_proposal_2026-12-0*.md`
files (cards 15-34 and their reserve tables), every study's lineage line, `configs/holdouts.toml` and
the data folder names. Row-level output: `screened.csv`. Citation problems: `reverify_findings.md`.
No data were read and nothing was backtested. Every score is a judgement.

## 1. Method

**Status.** Each row gets one status. The first rule that applies wins:

1. `studied`: a study's lineage names the row, or a round-3 quick test ran it.
2. `proposed`: the row is a queue card that has not started. These are EVP-1, OPX-1 and GAM-1.
3. `covered`: same mechanism as a studied or in-study signal. The row names that signal and its result.
4. `spent`: a different mechanism, but it needs a window that a holdout has already read. This covers
   FOMC days 2023-2026 and the 15:00 settlement window.
5. `not_testable`: the row needs paid or post-2019 data, trades a market we neither trade nor hold, or
   is not a trading rule (a tool, a fund profile, or a do-not-trade rule).
6. `open`: none of the above.

The catalogue `cluster` column is nearly unique (922 clusters for 931 rows), so it collapses almost
nothing. I grouped open rows into 24 mechanism families (`family` column) and kept at most three rows
per family in the top 25.

Some rows sit next to a rejected family but bring a new mechanism: CX-207, CX-208, CX-210, CX-044,
CX-051 and GM-264. These are scored as `open`, with a low independence score.

**Scores** (0-5 each, total out of 30):

| criterion | 5 | 3 | 1 |
|---|---|---|---|
| evidence | peer-reviewed or central-bank paper, effect in Treasuries | working paper, central-bank note or transfer from another market | practitioner post or social media |
| data | held | free download, or a build such as text scoring | paid, or short history |
| independence | no rejected family nearby | next to a rejected family, new mechanism | same as a rejected family |
| edge vs cost | several bp a trade, or clearly more than 3x the 0.1 bp round trip | 1-3x the cost | below the cost or unknown |
| power (2010-2022) | more than 500 events | 80-200 | fewer than 30 |
| fit | new days, hours or instruments relative to FOMC-1, EOM-1, OFI-1b, AUC-1 and ONI-1 | partial overlap | same days |

## 2. Counts

| status | rows | note |
|---|---|---|
| studied | 32 | 26 named in lineages, 6 round-3 quick tests |
| proposed | 19 | EVP-1 7, OPX-1 5, GAM-1 7 |
| covered | 245 | 51 by passing or watch signals (OFI-1 22, AUC-1 16, ONI-1 5, GK-112C 5, EOM-1 3); 20 by in-study OPS-1, PRE-1, COMBO-1; 174 by rejected signals (STIR-1 alone 81) |
| spent | 9 | 8 need FOMC days (FOMC-1 holdout); 1 needs the 15:00 settlement (SEAS-1 holdout) |
| not_testable | 577 | 307 paid data (cash, repo, CTD, swaps, Bloomberg); 67 non-US markets; 52 tools; 48 fund profiles; 17 data that start after 2019; 86 rules or descriptive facts with no testable return claim |
| open | 49 | 24 mechanism families |

Note 2026-12-06: since this screen, AUC-1 (2026-12-05), GK-112C (Fable review), ONI-1 (holdout) were
rejected and OFI-1b's use set to none, so the 51 rows "covered by passing or watch signals" are now
covered by rejected or closed ones, except EOM-1's 3.

By book (open in brackets):

| book | rows | studied | proposed | covered | spent | not_testable | open |
|---|---|---|---|---|---|---|---|
| A intraday 5-60m | 294 | 19 | 15 | 105 | 5 | 131 | 19 |
| B intraday hours | 25 | 3 | 2 | 9 | 1 | 8 | 2 |
| C overnight 1-2d | 100 | 2 | 0 | 33 | 1 | 58 | 6 |
| D multiday 3-10d | 163 | 2 | 0 | 31 | 1 | 126 | 3 |
| E weeks+ | 77 | 2 | 0 | 16 | 0 | 53 | 6 |
| F conditioner | 217 | 4 | 2 | 47 | 1 | 150 | 13 |
| G method/tool | 55 | 0 | 0 | 4 | 0 | 51 | 0 |

**What this says.** The catalogue is close to exhausted for testable outright-futures ideas:

- About two thirds of the rows need data we cannot get free. The basis, cash relative-value and
  swap-spread books are 270 rows on their own.
- Most of the testable remainder is already covered by the 30 studies.
- The 49 open rows are mostly weak evidence, low power, or both.

One family is the exception: **Fed communication outside FOMC meetings** (speeches, minutes). It has
peer-reviewed evidence and new event days, and no study has touched it.

## 3. Ranked top 25 (open rows)

**How to read the sketch columns.**

- `n dev` is the number of events in development, 2010-06..2018-12.
- `MDE` = 1.5 x sd / sqrt(n), in bp of yield. The sd values are rough priors: ZN about 6 bp a day,
  1.5 bp an hour and 13 bp a week. They are not measured.
- `lit` is the effect the source implies for our trade. "None" means the source gives no return
  figure.

Citation checks were run on 2026-12-05 with live fetches (details in `screened.csv`, column
`citation_check`).

| # | id | idea | E D I C P F | total | citation |
|---|---|---|---|---|---|
| 1 | CX-207 | Policy-rate expectation errors are predictable after equity stress (Schmeling, Schrimpf, Steffensen) | 5 5 3 4 2 5 | 24 | corrected (JFE 2022, not only BIS WP) |
| 2 | CX-053 | Fed Chair speeches move rates more than FOMC statements (Swanson 2023) | 5 4 4 2 3 5 | 23 | verified |
| 3 | GM-123 | Inter-meeting speeches move long yields as much as meetings (ECB evidence, Istrefi et al.) | 4 3 4 2 5 5 | 23 | verified |
| 4 | GK-309 | Chair speeches double the policy-announcement set (Bauer and Swanson 2022) | 4 4 4 2 3 5 | 22 | verified |
| 5 | CX-012 | Dealer balance-sheet utilisation as a liquidity-stress state (Duffie et al., SR 1070) | 4 4 4 2 4 3 | 21 | verified |
| 6 | CX-035 | FOMC minutes more hawkish than the statement raise 5-year yields (FRBSF 2016) | 4 3 4 3 2 5 | 21 | verified |
| 7 | CX-208 | Market path anchored to stale SEP dots (Engstrom, FEDS 2026-026) | 4 4 3 3 2 4 | 20 | verified |
| 8 | GK-572 | After a fire sale, wait two down-yield days before buying the long end (BIS WP 1233) | 4 5 3 3 1 4 | 20 | verified |
| 9 | GK-171 | Asset-manager longs minus leveraged-fund shorts (CFTC TFF) as hedge demand | 3 4 4 2 3 4 | 20 | verified |
| 10 | GM-121 | Fade flight-to-quality rallies (official accounts supply safe assets) | 3 5 3 3 2 4 | 20 | unverified (URL moved; claim not in abstract) |
| 11 | GK-071 | Leveraged-fund front-end shorts fall, so buy the front against the belly | 2 4 4 2 4 4 | 20 | verified (second-hand source) |
| 12 | GK-291 | 30-minute momentum in calendar spreads during the roll (China evidence) | 2 4 4 1 4 5 | 20 | verified in part |
| 13 | GK-578 | Follow an 8 bp rally day for one more session (convexity buying) | 2 5 3 3 3 4 | 20 | verified via mirror |
| 14 | GK-314 | Dealer balance sheet per Treasury dollar as a slow capacity state (Duffie, JEP 2025) | 4 4 4 2 2 3 | 19 | verified |
| 15 | GM-408 | Margin-spiral trigger: daily move over 1.5x initial margin with falling OI | 4 4 4 2 1 4 | 19 | verified |
| 16 | CX-043 | Unexpected GDPNow revision predicts the next yield move | 3 3 3 2 4 4 | 19 | verified |
| 17 | CX-210 | Split the 08:30 ZT reaction into the next-meeting step and the 2-year beta | 3 5 2 2 4 3 | 19 | verified |
| 18 | GK-002 | Flight-to-quality rally, then multi-day give-back (Perli 2025) | 3 5 3 3 1 4 | 19 | verified |
| 19 | GM-316 | Foreign official custody holdings against coupon supply | 3 4 3 2 3 4 | 19 | verified |
| 20 | GM-416 | Convexity-event selloff amplifier: short after a breach of the 20-day yield high | 3 3 3 3 3 4 | 19 | corrected (authors; 2013 not a convexity event) |
| 21 | CX-128 | Signed roll flow per remaining open interest | 2 3 4 2 3 5 | 19 | verified (search) |
| 22 | CX-250 | Japanese weekly foreign-bond flows (MOF) | 1 4 4 2 4 4 | 19 | verified (data page only) |
| 23 | CL-017 | CME margin changes and roll weeks as basis-unwind triggers | 3 3 4 2 2 4 | 18 | corrected (sole author Monin) |
| 24 | CL-123 | Calendar-spread response to CME margin hikes | 3 3 4 2 2 4 | 18 | verified |
| 25 | CX-049 | Foreign Treasury purchases (CSLT) against scheduled supply | 3 4 3 2 2 4 | 18 | verified |

Just below the line: CL-113, GK-103, GK-109, GK-286 and GM-264 (18 each), then GK-084, CX-045,
GK-057, GK-130, CX-051 and CX-044.

### Test sketches

**1. CX-207: stress-conditioned STIR expectation errors.**
- Target: ZQ 3-6 months out; GE (Eurodollar) for the same horizon before SR3 lists.
- H1: at each month end, if ES's trailing one-month return is in its bottom quintile (expanding
  window), go long the 4-month ZQ for one month.
- n dev: about 20 entries. sd: 6 bp of rate a month (ZLB-damped). MDE: 2.0 bp.
- Lit: falling stock returns predict positive excess returns on money-market instruments, US and
  international. The size was not read here; read the JFE tables before pre-registering.
- Data: ZQ, GE and ES, all held.
- Closest study: ZQ-1 (unconditional premium, rejected). Power is weak because 2010-2015 is pinned at
  zero. Validation 2019-2022 holds the 2019-2020 easing.

**2. CX-053: Chair speeches, curve response.**
- Target: ZF; GE/SR3 front year.
- H1: on a scheduled Chair speech (time known the day before), follow the sign of the first 15-minute
  ZF move from minute 15 to minute 120.
- n dev: about 95 (Swanson: 362 events 1988-2019, about 11 a year). sd: 2 bp. MDE: 0.31 bp.
- Lit: none; the paper measures the impact, not continuation.
- Data: speech calendar (Fed site, Swanson's list) and ZF bars, held.
- Closest study: FOMC-1 H2 (statement vs press conference, rejected).

**3. GM-123: all FOMC-participant speeches.**
- Target: ZN.
- H1: on every scheduled speech by an FOMC participant outside the blackout, follow ZN's 0-30 minute
  move for the next 60 minutes.
- n dev: about 2,000 (speech count to be built). sd: 1.5 bp. MDE: 0.05 bp, against the 0.1 bp round
  trip.
- Lit: none for the US; the ECB paper reports impact effects comparable to meetings at long maturities.
- Data: free speech calendars (Board and twelve Reserve Banks) need a timestamped build; bars held.
- Closest study: GK-112C (continuation after news, watch).

**4. GK-309: pre-speech drift.**
- Target: ZN.
- H1: long ZN from the 15:00 mark before a scheduled Chair speech to 30 minutes after it starts. This
  is FOMC-1's drift logic applied to the second announcement set.
- n dev: about 95. sd: 6 bp. MDE: 0.92 bp.
- Lit: FOMC-1 earned about +10 price bp a meeting. Nothing is published for speeches.
- Data: as for #2.
- Closest study: FOMC-1 (validated). Speech days differ from meeting days.

**5. CX-012: dealer-capacity gate.**
- Target: ONI-1 and OFI-1b trades.
- H1: ONI-1's net bp a trade is higher when primary-dealer Treasury positions, scaled by coupons
  outstanding and lagged to the Thursday 16:15 release, are in their top tercile.
- n dev: 387 ONI-1 trades (129 vs 258). sd: 1.5 bp a trade. MDE: 0.24 bp on the difference, against
  ONI-1's 0.16 bp mean.
- Lit: liquidity "much worse than predicted by yield volatility alone" at high utilisation; no return
  figure.
- Data: free NY Fed primary-dealer statistics.
- Closest study: ONI-1 (in study, passing). It strengthens a survivor rather than adding a sleeve.

**6. CX-035: minutes vs statement tone.**
- Target: ZF.
- H1: at the 14:00 minutes release, score minutes tone minus statement tone with a frozen word list
  (fixed before any data are read). Short ZF from 14:05 to the next day's 15:00 mark if the gap is in
  the hawkish tercile, long if dovish.
- n dev: about 45 traded of 68. sd: 5 bp. MDE: 1.1 bp.
- Lit: "sizable" daily 5-year rises in the most hawkish bin; the size was not read.
- Data: minutes and statement texts are free; bars held.
- Closest study: FOMC-1 (meeting windows only; minutes days are three weeks later and unspent).

**7. CX-208: SEP anchoring.**
- Target: GE/SR3, 4-6 quarters ahead.
- H1: monthly, trade in the direction of the gap between the market's 1-year-ahead rate and the last
  SEP median. Anchoring means the market updates too slowly.
- n dev: about 28 independent quarters (dots start 2012). sd: 10 bp. MDE: 2.8 bp.
- Lit: SEP-related correction of "several tens of basis points" in some episodes, weaker in market
  forecasts than in surveys.
- Data: SEP medians free; GE and SR3 held.
- Closest study: ZQ-1 (rejected).

**8. GK-572: wait for two down-yield days after a fire sale.**
- Target: UB/ZB.
- H1: after a two-day long-end yield rise above 25 bp, buy UB after two consecutive lower-yield
  sessions with a narrowing range; hold 5 sessions.
- n dev: under 10. sd: 15 bp. MDE: 7 bp.
- Lit: about 10% gilt discounts in 2022; no US figure.
- Data: held.
- Closest study: TSM-1 (rejected). Under-powered: forward-test only.

**9. GK-171: CFTC hedge-demand gap.**
- Target: ZN calendar spread at the roll. A futures-only proxy; the stated basis trade needs cash
  prices.
- H1: when the asset-manager long minus leveraged-fund short gap (ZT+ZF+ZN, DV01) is in its 52-week
  top quintile entering the roll, the back month richens over the roll window.
- n dev: 34 rolls. sd: 0.5 bp equivalent. MDE: 0.13 bp.
- Lit: descriptive only (gap fell from USD 338bn to 34bn, 2022-2023).
- Data: CFTC TFF, free (legacy COT already held).
- Closest study: none. Data still to be built.

**10. GM-121: fade flight-to-quality rallies.**
- Target: ZN.
- H1: after a day with ES down more than 1.5% and ZN up more than 1.5 ATR, short ZN from the next
  07:00 to 15:00.
- n dev: about 50. sd: 5 bp. MDE: 1.1 bp.
- Lit: none for the US (Bund supply evidence; citation unverified).
- Data: held.
- Closest study: XA-1 (rejected; it worked at minutes, not days).

**11. GK-071: front-end short covering.**
- Target: DV01-neutral ZT vs ZF.
- H1: after a TFF release in which leveraged-fund net shorts in ZT or ZF fall by more than one weekly
  sd while ZN, ZB and UB shorts do not, long ZT vs ZF for the next 03:00-15:00 session.
- n dev: about 65. sd: 1.5 bp. MDE: 0.28 bp, against about 0.2 bp for two legs.
- Lit: none.
- Data: TFF free; bars held.
- Closest study: CRV-1 (curve legs, rejected on cost).

**12. GK-291: roll calendar momentum.**
- Target: ZN front-back calendar during the 10 days before first notice.
- H1: if the last two 30-minute spread returns share a sign and volume is above the session median,
  hold that sign for 30 minutes.
- n dev: about 1,100. sd: 0.1 bp. MDE: 0.005 bp, against about 0.05-0.1 bp to cross a spread.
- Lit: China in-sample Sharpe above 1.2.
- Data: check whether the held 1-minute bars include the spread instruments; if not, two-leg
  synthetic at two legs' cost.
- Closest study: none (ROLL-1 dropped 2026-12-03 on Deep Research #8, unverified).

**13. GK-578: rally-day continuation.**
- Target: ZN.
- H1: after a 15:00-to-15:00 session where the ZN yield fell more than 8 bp and the prior 20-day
  change is also negative, long ZN for the next session.
- n dev: about 50. sd: 6 bp. MDE: 1.3 bp.
- Lit: none quantified; Goldman estimates active MBS hedgers at about 6% of holders.
- Data: held.
- Closest study: TSM-1 (rejected, 21-day lookback).

**14. GK-314: dealer balance sheet per Treasury dollar.**
- A slower version of #5: weekly primary-dealer assets over Treasuries outstanding as the gate.
- n dev: few regime changes (the 4x shrink is a trend). MDE: not meaningful.
- Fold into the #5 study as a secondary.

**15. GM-408: margin-spiral trigger.**
- Target: ZN/ZB.
- H1: when the one-day price move exceeds 1.5x initial margin and open interest falls more than 3%,
  fade the next day.
- n dev: under 5. Not testable for power; keep as a risk flag.
- Data: needs a CME margin history (to build).

**16. CX-043: GDPNow revisions.**
- Target: ZF.
- H1: on GDPNow update days, regress the next-day ZF yield change on the part of the revision not
  explained by same-day release surprises.
- n dev: about 540 updates (2011-07 onward; back-filled before 2014). sd: 4 bp. MDE: 0.26 bp.
- Lit: none for returns; nowcast accuracy only.
- Data: GDPNow vintages free.
- Closest study: ATT-1 (rejected).

**17. CX-210: next-meeting step vs 2-year beta.**
- Target: ZT, hedged with ZQ.
- H1: after CPI and NFP, if the first 2-minute ZT yield change minus the trailing beta times the
  next-meeting ZQ step is beyond 1 sd, follow it from 08:32 to 09:00, ZQ-hedged.
- n dev: about 65 of 204. sd: 1 bp. MDE: 0.19 bp.
- Lit: none for returns; the note finds the 2-year reacts more than the next-meeting rate.
- Data: held.
- Closest study: GK-112C (watch).
- It would use the unspent 08:30 holdout (2024-01..2025-07).

**18. GK-002: rally give-back.**
- Same family as #10 (headline rallies of 10 bp within two hours).
- n dev: under 20. MDE: about 3 bp.
- Merge with #10.

**19. GM-316: foreign official custody.**
- Target: ZN.
- H1: when the 4-week change in Fed custody holdings for foreign official accounts (H.4.1, Thursday),
  divided by scheduled 4-week coupon DV01 longer than 7 years, is in its bottom quintile, short ZN for
  a week.
- n dev: about 88. sd: 13 bp. MDE: 2.1 bp.
- Lit: none for returns.
- Data: H.4.1 free.
- Closest study: SUP-1 (rejected).

**20. GM-416: convexity selloff amplifier.**
- Target: ZN.
- H1: when the ZN yield breaks its 20-day high by more than 8 bp intraday and the 30-year mortgage
  rate (FRED) is within 50 bp of the average outstanding coupon, short ZN to the next 15:00 mark.
- n dev: about 40. sd: 6 bp. MDE: 1.4 bp.
- Lit: 1994 and 2003 episodes; muted in 2013.
- Data: held plus FRED.
- Closest study: TSM-1.

**21. CX-128: signed roll flow.**
- Target: ZN/ZF calendars.
- H1: extreme signed calendar volume per remaining open interest continues while remaining open
  interest is high.
- n dev: 34 rolls x 4 contracts. MDE: about 0.1 bp.
- Signed spread trades exist only for the last 12 months, so 2010-2018 needs a tick-rule proxy on
  spread bars. Merge with #12.

**22. CX-250: MOF weekly flows.**
- Target: ZN.
- H1: Japanese net purchases of foreign long-term debt in the top or bottom decile mean long or short
  ZN the next week.
- n dev: about 88. MDE: 2.1 bp.
- Lit: none. The sign convention flips in 2014-01.
- Closest study: INTL-1 (rejected).

**23-24. CL-017 / CL-123: CME margin changes.**
- Target: ZN front calendar.
- H1: on a Treasury-futures initial-margin increase, the front calendar cheapens over the next 5
  sessions.
- n dev: about 30 advisories (count to be built). sd: 0.3 bp. MDE: 0.08 bp.
- Lit: none.
- Data: the CME clearing-advisory archive must be built.
- Closest study: none.

**25. CX-049: CSLT foreign purchases.**
- Target: ZN.
- H1: when the three-month net foreign purchases, scaled by coupons outstanding, are low before heavy
  scheduled supply, short ZN for a month.
- n dev: about 20. sd: 25 bp. MDE: 8 bp.
- Lit: none.
- Closest study: SUP-1.

## 4. Recommended next five

1. **SPK-1, Fed speeches outside meetings (CX-053, GK-309, GM-123 as H1, H2, secondary).** This is the
   only open family with peer-reviewed evidence on Treasury-relevant rates, hundreds of new event
   days, held bars, and no overlap with any survivor or spent holdout. It needs one speech-calendar
   build.
2. **CX-207, stress-conditioned STIR expectation errors.** A JFE 2022 mechanism that ZQ-1 never
   tested (state-dependent, not unconditional). All data are held. It is the STIR book's best open
   lead, though development power is weak.
3. **CX-012, a dealer-capacity gate for ONI-1 and OFI-1b.** A cheap secondary on the two order-flow
   survivors, using free weekly data. It is the most direct way to lift a passing signal's Sharpe.
4. **CX-035, FOMC minutes tone.** Eight new event days a year, three weeks from the FOMC-1 window,
   with central-bank evidence of multi-bp 5-year moves. It needs a frozen word list written before
   any data are read.
5. **CX-208, SEP-dot anchoring.** A verified 2026 Fed paper with a stated size (tens of bp). Monthly
   STIR holds on held GE/SR3 data. If it and CX-207 both pass, they share a sleeve: measure their
   correlation first.

Deliberately not in the five:

- The CFTC, roll-spread and margin families have weak evidence and need builds; they are cheap
  follow-ups.
- Large-move and flight-to-quality rules have too few events for 2010-2018 and suit forward tests.
- CX-210 would spend the last clean 08:30 holdout on a family that has failed three times.
