# Gap scan 2026-12-08, round 2: delivery mechanics, STIR clocks, cash auction-cycle mechanics

Scout: Claude agent (round 2), 2026-12-08. Idea selection only. No return, P&L, IC or backtest was
computed. Data were opened only for coverage: dates, columns, row counts, and event counts built from
the security master, the auction file, the FOMC calendar, the roll table and the CME basket rules.
No price was used to count an event.

Inputs read: `AGENTS.md`, `research/book/AGGREGATOR_2026-12-08.md`, `research/STRATEGY_2026-12-08.md`,
`research/ideas/gap_scan_2026-12-08/CARDS.md` (round 1: its eight cards and its dropped list are
excluded here), `research/trials.csv` (every signal), the card headings and results of every
`research/signals/L0/batch_*.md` (including batches 31-32, which screened and rejected round 1),
`registry.toml`, `in_study.toml`, `research/ideas/screen_2026-12-05/`, `research/ideas/gap_scan_2026-12-07/`,
`research/signals/ROLL-2/FINAL.md`, `research/signals/FOMC-1/README.md`, the related rows of
`research/ideas/catalog.csv`, and `configs/holdouts.toml` (the ROLL-2 and cash-lane entries).

Citations: this scout ran without network. Papers named without a URL are ones I am sure exist, but
AGENTS.md rule 5 needs a URL: add and check each one (journal, year, pages) before pre-registration.
Two sources carry URLs copied from `catalog.csv` rows that the 2026-12-05 screen marked `verified`.

## 0. What guided the choice

- The aggregator memo says only sleeves that hold out of sample help. The families that held are
  forced flows on fixed clocks, in the traded instrument itself (EOM-1, FOMC-1, SEAS-1c), and order
  flow (OFI-1b). Every card below is a forced or institutional flow on a public clock.
- Round 1's five screened cards (SETREV-1, CLOSE16-1, LDNFIX-1, SWEEP-1, MMF397-1) all failed at L0.
  Every futures arm lost under the one-tick stress. So the futures intraday clocks are close to
  exhausted, and this round goes to three places:
  (a) **delivery mechanics**: how scarce the deliverable bonds are, and how the basket changes at the roll;
  (b) **cash auction-cycle mechanics, using a new hedge: the same-maturity twin.** Many 2-, 3-, 5-, 10-
  and 20-year issues have an older note or bond that matures on exactly the same day. Hedging with
  the twin removes curve risk and fit noise. Curve exposure is what IDXOUT-1 and MMF397-1 really
  measured; fit noise is what ate CRES-1;
  (c) one STIR card where the expected move can clear the tick.
- STIR date mechanics (averaging months, IMM dates, month-end and quarter-end SOFR prints, GSE cash,
  settlement days, tax dates) are all below the tick once averaged. The arithmetic is in section 3,
  so only one STIR card is proposed.
- Cross-asset clocks (focus 4) have either too few events or no channel into a Treasury trade
  (section 3). No card is proposed there.

## 1. Ranked list (prior of holding out of sample)

| rank | card | clock / instrument | lane | why this rank (one sentence) |
|---:|---|---|---|---|
| 1 | SQZ-1 | quarterly roll, front-minus-next calendar spread (ZT ZF ZN TN ZB UB) | futures | ROLL-2's roll pressure was positive in both development and validation but too small; scarcity of deliverable bonds is a public, structural input that should decide which rolls carry it, and the spread costs one tick. |
| 2 | TWINAUC-1 | coupon auctions, the old same-maturity twin of the auctioned issue | cash | It is a new object (the twin, not the auctioned CUSIP) with a curve-free hedge, about 100 event dates in every window, and investors switching out of the twin into the cheap new issue is a plausible forced flow. |
| 3 | FOMCSTIR-1 | FOMC T-2 to T+1, GE/SR3 red pack | STIR | It is the one family whose holdout held (FOMC-1), moved to a new instrument, but the tick bar of about 1.8 bp per meeting is close to the plausible effect and the sleeve will correlate with FOMC-1. |
| 4 | REOPENPRE-1 | reopening announcement to the auction, reopened CUSIP vs bracket | cash | AUC-2 found the long-end pre-auction concession in futures (passed development and validation, faded after 2014); this card isolates the reopened CUSIP, but the effect may be gone in 2018-2024. |
| 5 | OTRPRE-1 | announcement of the new issue to its issue date, current on-the-run vs bracket | cash | The premium decay over the auction cycle is published (Goldreich, Hanke and Nath), but special repo on the short leg may pay for all of it. |
| 6 | CTDROLL-1 | roll window, the next contract's CTD vs non-deliverable bracket | cash | The basis-trade roll is a real forced swap of CUSIPs, but CTDRICH-1 found the CTD trades like any other bond, and there are only 12 roll dates in development. |
| 7 | DLVSTAT-1 | roll window, notes entering or leaving all baskets | cash | Clean entry and exit clocks from the CME rules, but the value of being deliverable is probably near zero for bonds that are not the CTD. |
| 8 | DEMIN-1 | crossing the tax de minimis price threshold | cash | The mechanism is real tax law and new here, but few Treasury holders are taxable at the margin, so the prior is the lowest. |

Family notes: OTRPRE-1 and REOPENPRE-1 are both short the current on-the-run before an auction of its
tenor (different events, different mechanisms). Treat them as one family until their correlation is
measured. CTDROLL-1 and DLVSTAT-1 share the roll window and the basket rules; DLVSTAT-1 excludes CTDs
so the two do not overlap. TWINAUC-1 and OTRPRE-1 use the same auctions but different CUSIPs.

## 2. Common rules

**Futures lane (SQZ-1, FOMCSTIR-1).** Windows: development 2010-06-07..2018-12-31, validation
2019-2022, recent 2023-2024 (owner, 2026-12-08); nothing on or after 2025-01-01. Treasury legs use
`desk-v1` at USD 3k DV01 per order. Listed calendar spreads use `spread-v1` (ROLL-2's cost: one spread
tick plus fees), with legged `tick-v1` as stress. STIR legs use `tick-v1`. Never trade across a roll
(`data/ref/v1/rolls_volume.parquet`). Scheduled FOMC days are excluded except in FOMCSTIR-1.
Data-quality exclusions come from `configs/data_quality.csv`.

**Cash lane (all other cards).** Windows from `configs/holdouts.toml` (cash lane): development
2018-01-02..2020-12-31, validation 2021-2022, recent 2023-2024, holdout 2025-01-01..2026-12-04 sealed.
Prices and timing follow batch 18 section 2:
- the signal reads `buy_px` (the 11:30 survey, usable from 13:00);
- execution is at `eod_px` (about 15:30) of the same session;
- settlement is T+1, and long legs are financed at SOFR.
Short legs earn general collateral. When a short leg is the current on-the-run, a CTD or a reopened
CUSIP, the result is shown twice: at GC (an upper bound) and charged its SOMA lending fee
(`nyfed_seclending/details.wavg_fee_bp`) above the 5 bp floor where listed, as in batch 18c. A
"bracket" is batch 21's strict cash bracket: the nearest shorter and longer nominal coupon issues,
matched to the traded CUSIP's DV01 and duration, with exclusions stated per card. Costs are
`desk-v1` cash buckets at USD 3k DV01 on the traded CUSIP, with the hedge legs summing to USD 3k
DV01. Gates are batch 18 section 5 (NW t >= 2.0 on daily net, the power line, the year spread,
gross >= 3x the mean round trip, the one-session delay check). Each card must also be positive in the
recent window before any book proposal (aggregator item 3).

The sd figures in the power lines are rough priors, not measured. NOISE-1 put FedInvest survey noise
at about 0.5 bp a price for 2-year notes and 0.07 bp for long bonds. MDE = 2 x sd / sqrt(N_eff),
where N_eff is the number of independent event dates. Cross-sectional cards cluster their errors by
date.

---

## 3. Cards

### Rank 1. SQZ-1: scarce deliverable supply decides the roll's calendar spread

**Mechanism.** At each quarterly roll, longs who cannot take delivery sell the front and buy the next
contract. That pushes the front-minus-next spread down. ROLL-2 measured this: +0.099 bp per
contract-roll net in development (t 1.39) and +0.074 in validation, real but too small. The opposing
force is delivery scarcity. When open interest in the front is large against the supply of the CTD
that can actually be delivered, shorts pay up to cover or to borrow the bond, and the front richens
(the squeeze). Under QE the Fed held large shares of some CTDs, so the float, not the issue size, is
what binds. Evidence:
- Baltzer, Schlepper and Speck (2025): a lower float of Bunds is associated with more persistent
  specialness (catalogue row CX-119, verified;
  https://link.springer.com/article/10.1007/s11573-025-01243-w);
- Barth and Kahn (2025, Journal of Monetary Economics), on the size of the hedge-fund basis trade
  (catalogue row GM-313, verified;
  https://econpapers.repec.org/RePEc:eee:moneco:v:155:y:2025:i:c:s0304393225000947).

The 2026-12-05 screen marked CX-119 and GM-313 `not_testable` because no paid cash or repo data
exist. This card uses only held public data. No published result exists for this rule in US futures.

**H1 rule.**
- Signal at 15:00 ET on FND-11 of each root's front contract (ZT, ZF, ZN, TN from 2016, ZB, UB):
  R = log(front open interest x face per contract / outstanding par of the front CTD proxy).
  - Front open interest is the last value published before the signal (`open_interest_at`, usually
    09:00-10:00 ET).
  - Face per contract is USD 200k for ZT and USD 100k for the other roots.
  - The CTD proxy is the shortest-maturity issue eligible under the CME basket rules from the security
    master. From 2018, use the `basis/v1` survey CTD of the front contract.
  - Outstanding par is the sum of `total_accepted_usd` over the CUSIP's auctions.
- z = (R minus the mean of the same root's previous 12 rolls) / their sd, with at least 6 earlier rolls.
- Position: if z >= +0.5, long one unit of the listed front-minus-next calendar spread (the front is
  scarce). If z <= -0.5, short one unit (ROLL-2's direction). Otherwise flat. One unit is USD 3k DV01
  of the front leg, the same contracts in the next.
- Entry at the 15:00 mark of FND-10, exit at the 15:00 mark of FND-2 (ROLL-2's clock and marks, with
  the settlement-spread fallback). Cost `spread-v1`, stress legged `tick-v1`.

**Secondaries.**
- S1: the float version. Subtract SOMA holdings of the CTD from outstanding par. With held data this
  is the `soma_holdings_usd` of the last SOMA lending-operation row within 14 days. Coverage is
  partial (see Data), so S1 is run on covered root-rolls only. It is run in full if the owner approves
  the weekly SOMA holdings file (section 5).
- S2: replace R with the CTD's SOMA lending fee (`wavg_fee_bp`, its 5-session mean before FND-11),
  using the same z and sign rule. This measures specialness directly; root-rolls where the CTD is not
  listed are flat.

**Data.** `data/ref/v1/daily_stats/root=ZT|ZF|ZN|TN|ZB|UB/` (open interest by contract with
publication time, settlements); the listed calendar spread bars and marks used by
`ustalpha.studies.roll2`; `data/ref/v1/rolls_volume.parquet`; `data/cash/securities/securities.parquet` and
`auctions.parquet` (eligibility, outstanding); `data/funding/nyfed_seclending/details/` (SOMA holdings and
fees, 1999+); `data/derived/basis/v1/` (true CTD, 2018+).

**Events (from the roll table and the master).**

| window | roll dates | root-rolls | rolls after the 6-roll warm-up | trades if about 60% pass the z filter |
|---|---:|---:|---:|---:|
| development | 34 | 182 (TN from 2016) | about 150 | about 90 |
| validation | 16 | 96 | | about 58 |
| recent | 8 | 48 | | about 29 |

Coverage of the CTD proxy in SOMA lending rows (for S1 and S2) is 98 of 182 development root-rolls:

| root | covered root-rolls |
|---|---|
| ZB | 32 / 34 |
| UB | 20 / 34 |
| ZF | 19 / 34 |
| ZN | 14 / 34 |
| TN | 11 / 12 |
| ZT | 2 / 34 |

When a CUSIP is missing, it is often because SOMA held none of it, for example short notes during
Operation Twist. A missing row is not treated as zero.

**Power.** ROLL-2 measured a roll-date sd of 0.447 bp in development. With about 28 independent roll
dates after the warm-up, MDE is about 2 x 0.447 / sqrt(28) = 0.17 bp. Gemini's roll report puts one
spread tick near 0.04-0.06 bp of yield. A plausible conditional effect is 0.2-0.4 bp a roll (squeezes
move the spread several ticks). That is above the MDE and above 3x one tick.

**Closest prior tests.**
- ROLL-2: short the spread unconditionally; rejected on t, positive in both windows.
- RREV-1: fade the pre-roll spread move; the move continued.
- CSR-1: residual of the spread on the outright.
- ROLLFV-1: the roll against CTD fair value, in cash.

None conditions on open interest against deliverable supply or on CTD specialness. ROLL-2 was
rejected, so its 2023-2026 holdout was never run, and holdouts.toml opens 2023-2024 as recent.
Re-check the footprint before reading recent.

**Fit.** Four times a year per root, sign varies, near zero duration. It overlaps EOM-1 only where
FND-2 falls on E-2.

---

### Rank 2. TWINAUC-1: the old same-maturity twin cheapens at the auction and recovers after issue

**Mechanism.** When a new 2-, 3-, 5-, 10- or 20-year issue is auctioned, an older note or bond often
matures on exactly the same day. Examples:
- the 2-year matches an old 5-year or 7-year;
- the 3-year matches an old 10-year;
- the 10-year (2018-2021) and the 20-year (from 2020-05) match old 30-year bonds.

The twin is the natural short hedge for when-issued positions, and the natural thing to sell in a
switch into the cheaper, more liquid new issue at the auction. Both flows hit the twin's own CUSIP
around the auction and are unwound once the new issue settles and is placed. The curve is the same
for both bonds, so the twin's move against the curve is CUSIP-specific pressure.

Musto, Nini and Schwarz, "Notes on Bonds: Illiquidity Feedback During the Financial Crisis" (Review
of Financial Studies, 2018), use exactly these note-bond pairs and show their spread moves with
liquidity demand. No published result for the auction clock.

**H1 rule.**
- Event: every nominal coupon auction (new or reopening) at date A of security N with maturity M,
  where a twin exists: an outstanding nominal note or bond O with maturity M, O different from N,
  issued before A (from the master). If several twins exist, use the largest outstanding.
- Position: long O, short its bracket. Bracket exclusions: N, any other CUSIP maturing on M, current
  on-the-runs, and CUSIPs auctioned within 10 sessions. USD 3k DV01 on O.
- Entry: `eod_px` of A (after the 13:00 result; decision at 13:00 needs no auction data). Exit:
  `eod_px` of the fifth session after N's issue date I.
- Statistic: change in the yield of O minus the bracket, in bp per event, clustered by date.
- Report apart: events whose hold spans a month-end E-3..E (the 2-, 5- and 7-year cycle), and the
  correlation with EOM-1.

**Secondaries.**
- S1 (pre-auction): short O, long bracket, from the `eod_px` of the announcement day to the `eod_px`
  of A-1. Shown at GC and with O's SOMA fee charged.
- S2 (the cleanest pair, after issue): long O, short N, from I's first FedInvest session to I+10. This
  is a same-maturity pair with no curve and no fit. N's special repo is charged at its SOMA fee where
  listed; otherwise flagged as an upper bound.

**Data.** `data/cash/securities/securities.parquet`, `auctions.parquet` (`announcement_date`,
`issue_date`, `reopening`), `data/cash/fedinvest/year=2018..2024/`, `data/funding/nyfed_seclending/details/`,
`data/macro/sofr.csv`.

**Events (from the master and the auction file).** Every twin had a FedInvest price on its auction day
(106 of 106 checked in development).

| window | auctions with a twin | dates | by tenor |
|---|---:|---:|---|
| development 2018-2020 | 106 | 99 | 2y 34, 5y 34, 10y 17, 3y 11, 20y 8, 7y 2 |
| validation 2021-2022 | 83 | 77 | 2y 24, 20y 25, 5y 23, 3y 8, 10y 3 |
| recent 2023-2024 | 80 | 75 | 2y 24, 5y 24, 20y 24, 3y 8 |

No 10-year twins exist after 2021, because no 30-year bonds were issued in 2002-2005.

**Power.** sd of the twin-vs-bracket change over about 10 sessions is about 0.8 bp for 2-5-year twins
(survey noise) and 0.3 bp for long twins; pooled about 0.7 bp. MDE is about 2 x 0.7 / sqrt(99) = 0.14 bp.
The plausible effect is 0.2-0.6 bp. The L0 bar (six cash orders, hedge legs at half size) is about
0.4 bp, to be fixed from `desk-v1` before any return is read.

**Closest prior tests.**
- NEWISS-1: long the new issue after issue, bracket; +0.25 bp, t 0.15.
- REOPEN-1: long the reopened CUSIP after settlement; rejected.
- OLDOTR-1: long the old on-the-run after issue; S1 was the best cash result, +0.34, t 0.47.
- AUC-1, AUC-2, AUCRV-1, AUCMID-1: the futures, market-wide.
- CRES-1: fitted residuals.

None trades the auctioned issue's same-maturity twin, and none uses a twin as the hedge.

**Fit.** About 3-4 events a month, duration- and curve-neutral; low EOM-1 correlation expected
(measure it).

---

### Rank 3. FOMCSTIR-1: the FOMC-window drift in the STIR strip

**Mechanism.** FOMC-1 owns ZN from 15:00 on T-2 to 15:00 on T+1, and its one-time holdout held.
Hillenbrand ("The Fed and the Secular Decline in Interest Rates", Review of Financial Studies, 2025;
FOMC-1's source) attributes the fall in yields in FOMC windows to revisions of the expected path of
short rates. If so, the same window should show up in the instruments that price that path directly:
Eurodollar and SOFR futures one to two years ahead. Lucca and Moench, "The Pre-FOMC Announcement
Drift" (Journal of Finance, 2015), is the equity counterpart. FOMC-1's family covered ZT to UB and a
DV01 basket; no STIR contract was tested.

**H1 rule.**
- Every scheduled FOMC meeting (`configs/calendars/fomc_events.csv`, scheduled == true); T = the
  statement day.
- Instrument: the red pack, quarterly contracts in positions 5-8 by expiry at entry, equal DV01,
  USD 3k DV01 in total. Use GE in development (2010-06..2018-12) and SR3 in validation and recent
  (2019+). Each window uses one instrument, so no LIBOR-SOFR splice falls inside a window.
- Long from the 15:00 mark of T-2 to the 15:00 mark of T+1 (FOMC-1's clock, from 1-minute bars with a
  settlement fallback). Legs are fixed at entry. Cost `tick-v1`.
- Report apart: meetings within E-3..E of a month-end, and the correlation with FOMC-1 H1 per meeting.
  Decision note: a pass adds a book member only if its P&L is not explained by FOMC-1's (regression of
  per-meeting P&L on FOMC-1's, slope and residual t reported).

**Secondaries.**
- S1: the ZQ contract of the first full calendar month after the meeting (this meeting's premium
  alone), same clock, USD 3k DV01 (about 72 contracts).
- S2: H1 only when the 20 one-day ZT returns ending at entry sum to more than 0. This is FOMC-1's merged
  refinement, so it is results-informed and labelled that way.

**Data.** `data/norm/v1/ohlcv-1m/root=GE/` (to 2023-08-29), `root=SR3/` (2018-05+), `root=ZQ/`;
`data/ref/v1/daily_stats/root=GE|SR3|ZQ/` (settlement fallback); `configs/calendars/fomc_events.csv`;
`data/macro/effr.csv`.

**Events.** Scheduled meetings: 69 in development, 31 in validation, 16 in recent (counted from the
calendar).

**Power and the tick.** `tick-v1` for a red-pack contract is half of (0.5 bp + USD 2.50 / USD 25 =
0.1 bp) per side. That gives a round trip of about 0.6 bp and an L0 bar of about 1.8 bp per meeting.
The sd of a 3-session red-pack change is about 4 bp in development (damped by the zero lower bound)
and 6 bp later. MDE is about 2 x 4 / sqrt(69) = 1.0 bp. The plausible effect is 1-2.5 bp (FOMC-1's ZN
development mean was about 1.6 bp of yield per meeting). The cost bar binds before the MDE does. For
S1, the ZQ round trip is about 0.56 bp (as in ZQ-1).

**Closest prior tests.**
- FOMC-1: ZT-UB, the same clock; validated, holdout held.
- PFD-1, FOMCCRV-1: after the statement.
- SEP-1: STIR after SEP releases.
- EQS-1: STIR after equity sell-offs.
- ZQ-1: the unconditional ZQ premium.
- MINUTES-1: ZN before the minutes.

No STIR contract was traded in the FOMC window.

**Fit.** About 8 a year, long only. It is likely correlated with FOMC-1 (BOOK-2 member), so its book
value depends on the residual.

---

### Rank 4. REOPENPRE-1: the reopened CUSIP cheapens between the announcement and the auction

**Mechanism.** About six days before each 10-, 20- and 30-year reopening, Treasury announces which
CUSIP gets more supply and how much. Dealers and investors make room for it by shorting or selling
that CUSIP (and its when-issued) until the auction. Lou, Yan and Zhang, "Anticipated and Repeated
Shocks in Liquid Markets" (Review of Financial Studies, 2013), document pre-auction cheapening and
post-auction recovery. AUC-2 found the long-end version in futures (short UB/ZB against ZN, T-5 to T:
passed development and validation, then stopped for futility because it lived in 2010-2014). A
futures contract cannot isolate the reopened CUSIP; the cash bracket can.

**H1 rule.**
- Event: every nominal reopening auction (A) of CUSIP R, announced on D (`auctions.parquet`:
  reopening = true, `announcement_date`).
- Position: short R, long its bracket (excluding current on-the-runs other than R and CUSIPs auctioned
  within 10 sessions), USD 3k DV01.
- Entry: `eod_px` of D. Exit: `eod_px` of A-1 (no auction result inside the window).
- R is usually the current on-the-run, so the GC and SOMA-fee versions are both reported, and H1 is
  decided on the SOMA-fee version.

**Secondaries.**
- S1: size by the reopening's offering amount over R's outstanding par before it (both public at D),
  w = clip(ratio / median of the previous 12 reopenings, 0, 2).
- S2: the 20-year subset hedged with its same-maturity old 30-year twin (instead of the bracket).
  Underpowered in development; read for sign.

**Data.** `auctions.parquet` (`offering_amt_usd`, `total_accepted_usd`), `securities.parquet`,
FedInvest, `nyfed_seclending/details`, `sofr.csv`.

**Events (from the auction file).**

| window | reopenings | by tenor | with a twin |
|---|---:|---|---:|
| development | 59 | 10y 26, 30y 24, 20y 5, 7y 4 | 19 |
| validation | 50 | | 19 |
| recent | 48 | | 16 |

The announcement-to-auction gap has a median of 6 calendar days (range 0-8). Zero-gap cases are
dropped.

**Power.** sd of the long-end pair change over about 4 sessions is about 0.4 bp. MDE is about
2 x 0.4 / sqrt(59) = 0.10 bp. The plausible CUSIP-specific concession is 0.2-0.5 bp; the bar is about
0.4 bp.

**Closest prior tests.**
- REOPEN-1: long R after settlement, and S1 auction day +5 sessions; rejected.
- AUC-2: long end in futures, T-5..T.
- AUCMID-1: short ZT/ZF/ZN T-5..T; rejected.
- TIPSAUC-1: TIPS.

The pre-auction window in the reopened CUSIP, hedged in cash, was never run.

**Fit.** About 2 a month, duration-neutral. Family with OTRPRE-1.

---

### Rank 5. OTRPRE-1: the current on-the-run loses its premium before the new issue

**Mechanism.** An on-the-run issue carries a liquidity premium that lasts only until the next new
issue of its tenor replaces it. Goldreich, Hanke and Nath, "The Price of Future Liquidity:
Time-Varying Liquidity in the U.S. Treasury Market" (Review of Finance, 2005), show the premium falls
predictably over the auction cycle. When-issued trading after the announcement moves liquidity and
hedging to the new issue. The counterweight is special repo on the on-the-run (Duffie, "Special Repo
Rates", Journal of Finance, 1996): holders are paid for the premium through cheap financing. That is
why the short leg is charged the SOMA fee.

**H1 rule.**
- Event: every nominal new-issue auction (not a reopening) of tenor k (2, 3, 5, 7, 10, 20, 30 years) at
  A, announced on D, issued on I. P = the current on-the-run of tenor k: the CUSIP most recently
  auctioned in tenor k before A.
- Position: short P, long its bracket (excluding P, N, other on-the-runs and CUSIPs auctioned within 10
  sessions), USD 3k DV01.
- Entry: `eod_px` of D. Exit: `eod_px` of the session before I (P is still on-the-run).
- Both GC and SOMA-fee versions are reported; H1 is decided on the SOMA-fee version.

**Secondaries.**
- S1: the twin-hedged subset. P has an older same-maturity twin, which hedges P instead of the
  bracket (no curve, no fit).
- S2: exit at A-1 instead (before the auction only), which separates when-issued hedging from the
  loss of status at issue.

**Data.** As for TWINAUC-1.

**Events (from the auction file).**

| window | new issues | dates | by tenor | P with a twin (S1) |
|---|---:|---:|---|---:|
| development | 166 | 159 | 7y 36, 3y 35, 2y 34, 5y 34, 10y 12, 30y 12, 20y 3 | 87 |
| validation | 119 | 113 | | 64 |
| recent | 120 | 115 | | 64 |

Median gaps: D to A 6 days, A to I 6 days.

**Power.** sd of about 0.7 bp gives an MDE of about 2 x 0.7 / sqrt(159) = 0.11 bp. The plausible
gross is 0.2-0.6 bp. Special repo for a 2-year on-the-run at 25 bp a year over about 9 sessions costs
about 0.3 bp of yield (far less for long tenors), so the 2-year net may be zero.

**Closest prior tests.**
- NEWISS-1: the new issue, long, after issue.
- OLDOTR-1: the old on-the-run, long, after issue. Its positive issue-day secondary is consistent
  with this card's direction, so treat this card as partly results-informed.
- REOPENPRE-1: the reopening events.

The window before issue in the outgoing on-the-run was never run.

**Fit.** Weekly to monthly, duration-neutral. Family with REOPENPRE-1.

---

### Rank 6. CTDROLL-1: the next contract's CTD is bought during the roll

**Mechanism.** Basis traders (long cash CTD, short futures; Barth and Kahn 2025, above) who roll
into the next contract must also swap cash bonds when the next contract's CTD differs from the front's.
They sell the old CTD and buy the new one inside the roll window. The new CTD should richen against
non-deliverable neighbours over the window. CTDRICH-1 tested the old side (the front CTD from FND-10
to FND-1 against a non-deliverable bracket: +0.05 bp, no effect). The buying side was never run.

**H1 rule.**
- Event: each quarterly roll of ZT, ZF, ZN, TN, ZB and UB where the next contract's CTD differs from
  the front's. Both are read from the `basis/v1` survey snapshot of FND-12, available at 13:00; the
  `next` rows hold the next contract's CTD.
- Position: long the next CTD C, short its bracket of issues not deliverable into the next contract
  (batch 21's strict bracket), USD 3k DV01.
- Entry: `eod_px` of FND-12 of the front. Exit: `eod_px` of FND-1.

**Secondaries.**
- S1: hedge C with the next contract at its CF ratio instead (long basis in the next contract), same
  window.
- S2: only rolls where the old CTD is not deliverable into the next contract (the swap is forced, not
  optional).

**Data.** `data/derived/basis/v1/` (2018-2026; front and next rows; `ctd_cusip`, CF, DV01),
FedInvest, the master, `rolls_volume.parquet`, `daily_stats` (front open interest, for a size
diagnostic).

**Events (master proxy: shortest eligible issue as CTD).**

| window | root-rolls with a new CTD | roll dates |
|---|---:|---:|
| development | 61 | 12 |
| validation | 43 | 8 |
| recent | 46 | 8 |

ZT, ZF, ZN, TN and UB change CTD at every roll; ZB rarely. The basis file's own CTD is used at L0.

**Power.** sd about 0.6 bp. N_eff is between 12 (dates) and 61, so MDE is 0.15-0.35 bp. The plausible
effect is 0.1-0.4 bp. Twelve development dates are below the 40 that STRATEGY section 4 asks for;
the card stands only because each date holds five or six largely separate sectors. Stop at the power
line if the measured cross-root correlation is high.

**Closest prior tests.** CTDRICH-1 (front CTD into delivery; S1 against its own future), LBASIS-1/-2
(long basis carry), ROLLFV-1 (roll against CTD fair value), ROLL-2 (futures spread). Round 1 dropped
the ex-CTD after delivery.

**Fit.** Quarterly, duration-neutral, one cluster of trades per roll.

---

### Rank 7. DLVSTAT-1: notes entering a futures basket for the first time

**Mechanism.** The CME rules make each note deliverable over known windows. For example:
- a 3-year or 5-year note enters the ZT basket when 2 years remain;
- it leaves at 1 year 9 months, so every note is deliverable into exactly one ZT contract;
- 5-year notes leave ZF at 4 years 2 months;
- notes leave ZN at 6 years 6 months.

Being deliverable adds a possible buyer (the short who needs a bond to deliver) and a possible
collateral use. On entry a note may richen against notes that are never deliverable, and on exit it
may cheapen. The same-maturity twin is often non-deliverable: 7-year notes are never deliverable into
ZT or ZF, and old 30-year bonds never into ZN or TN. That gives a curve-free test. No published result.

**H1 rule.**
- Event: at each quarterly roll, the entrants. These are nominal notes deliverable into some root's
  next contract but into no root's front contract, under the CME rules applied to the master, with CTDs
  of any contract excluded.
- Position: long each entrant, short its bracket of never-deliverable issues, USD 3k DV01 per
  entrant.
- Entry: `eod_px` of FND-12. Exit: `eod_px` of FND-1. One event per date for inference.

**Secondaries.**
- S1: entrants that have a non-deliverable same-maturity twin, hedged with the twin.
- S2: the leavers. These are deliverable into some front contract and into no next contract. They are
  shorted against a never-deliverable bracket (GC, upper bound).

**Data.** The master (`original_security_term`, maturity, `issue_date`), FedInvest, `rolls_volume.parquet`,
`basis/v1` (to exclude true CTDs).

**Events (master and CME rules).**

| window | entrants | entrants with a twin | leavers | leavers with a twin | roll dates |
|---|---:|---:|---:|---:|---:|
| development | 69 | 45 | 173 | 108 | 12 |
| validation | 46 | 30 | 119 | 73 | 8 |
| recent | 47 | 31 | 126 | 74 | 8 |

**Power.** As for CTDROLL-1 (12 development dates). MDE is 0.15-0.4 bp. The plausible effect is 0-0.3
bp, because CTDRICH-1 found the delivery option rarely live, so the value of being deliverable for
bonds that are not the CTD is probably small. The lowest-cost check of the deliverability idea.

**Closest prior tests.** CTDRICH-1 (the CTD), IDXOUT-1 and MMF397-1 (other eligibility lines: the index
at one year, money funds at 397 days; both turned out to be curve bets, which the twin hedge here
removes), CTDROLL-1 (CTDs only).

**Fit.** Quarterly, duration-neutral.

---

### Rank 8. DEMIN-1: notes that cross the market-discount de minimis price

**Mechanism.** A taxable buyer of a Treasury note bought below par pays ordinary income tax on the
accrued market discount. The exception is a discount below the de minimis amount of 0.25 points per
full year to maturity, which is treated as a capital gain. The threshold price is therefore 100 -
0.25 x full years left. A note whose price falls through it becomes less attractive to taxable
buyers, and one that rises back above it becomes more attractive. For municipal bonds, Ang, Bhansali
and Xing, "Taxes on Tax-Exempt Bonds" (Journal of Finance, 2010), show this threshold is priced. For
Treasuries the taxable marginal buyer is a minority, so the prior is low. No published result for
Treasuries.

**H1 rule.**
- Threshold T(c, t) = 100 - 0.25 x floor(years to maturity) for nominal notes and bonds with at least
  2 full years left. Exclude issues whose auction price (from `high_yield_pct` and the coupon) was
  below par by more than the de minimis original-issue discount; their threshold uses the revised
  issue price and is left out of H1.
- Event: the first session where the 11:30 `buy_px` crosses T after at least 10 sessions on the other
  side. A down-crossing is short c; an up-crossing is long c.
- Hedge: a bracket of issues at least 0.5 points from their own thresholds on the side opposite to c's
  new side. USD 3k DV01. Entry `eod_px` of the same session, exit `eod_px` 10 sessions later.

**Secondaries.**
- S1: up-crossings only (long side, no specials issue).
- S2: twin pairs that straddle the threshold, one below and one above, at the first session they do.
  Long the below-threshold twin, short the other, for 20 sessions. This is a static test of whether
  the tax wedge is priced, with no curve.

**Data.** FedInvest (`buy_px`, `eod_px`), the master and auction file (coupon, high yield,
maturity).

**Events.** The trigger is a price level, so the count is left to L0 (counting it here would read
prices). The universe from the master is 423 nominal coupons outstanding with more than 1 year left
in development, 378 in validation and 396 in recent. Rates rose in 2018 (down-crossings), fell in
2019-2020 (up-crossings) and rose in 2022 (down-crossings), so both sides should be present.

**Power.** If L0 finds about 100 event dates, sd 0.7 bp gives an MDE of about 0.14 bp. The plausible
effect is 0-0.3 bp.

**Closest prior tests.** None on tax or price-level clocks. CRES-1 and CRES-2 (residual reversion)
would see this effect only as noise.

**Fit.** Event-driven and rate-regime dependent, duration-neutral.

---

## 4. Considered and dropped (with the reason)

| idea | why dropped |
|---|---|
| SR1/ZQ averaging-month, month-end and quarter-end SOFR/EFFR prints, GSE cash (18th-25th), Treasury settlement days, tax dates | Averaging kills them. `tick-v1` round trip: front SR1/ZQ about 0.31 bp (bar about 0.93), other months about 0.56. A fixing anomaly of k bp lasting d days moves a one-month contract by k x d / 30 bp, so clearing the front bar needs k x d of at least 28 bp-days. A GSE-cash repo dip (prior: 1-3 bp for about 5 days) gives 5-15 bp-days, under the bar even if wholly mispriced. A settlement-day spike (a few bp for 1 day) gives less. Quarter-end and year-end can reach 30-90 bp-days but come 4 times a year, and TURN-1 traded them. |
| SR3 IMM-date mechanics, quarter-end and year-end turn in SR3 | A one-day spike is divided by about 91 days; well below the 1.8 bp bar. |
| ZQ meeting placement within the month | No forced trade; it only changes which contract carries the meeting (kept as S1 of FOMCSTIR-1). |
| ZT against a SOFR strip around 2-year auctions | Round trip about 0.66 bp (ZT plus a strip at about 0.6 bp), bar about 2 bp; a CUSIP-free 2-year concession of that size is implausible, and the AUC family is tested in futures. |
| TN-ZN on 10-year auctions | AUCRV-1 secondary (d) used TN as the 10-year future after 2016. |
| UB-ZB on 20-year auctions | AUC-2 (ZB on 20-year auctions against ZN). |
| CUSIP-level Fed QE purchases (D'Amico and King, JFE 2013), Treasury buybacks by CUSIP | Held operation files are summaries (range and totals), not per-CUSIP; buybacks restart only in 2024 (no development window). See section 5. |
| SOMA redemptions under QT on mid-month and month-end settlement | Round 1 dropped (few events); in the cash lane only QT1 2018-2019 falls in development. |
| TIPS index month-end extension | Overlaps TIPSAUC-1 almost fully (TIPS auctions settle near month-end; TIPSAUC-1 held A..A+5); about 36 development months. |
| Twin-spread mean reversion (Musto, Nini and Schwarz) | A residual-reversion rule; the CRES family. The twin is used here as a hedge, not as a signal. |
| Reopening "tail" from the 11:30 FedInvest price (a when-issued proxy we hold) | A conditioned REOPEN-1 S1; about 25-30 development events after a tail filter. |
| Pre-FOMC blackout window (T-10..T-2) in ZN | Information absence, no forced flow; MDE about 2.9 bp on 69 meetings. |
| Eurex Bund settlement (17:15 CET = 11:15 ET) push into ZN | Same clock family and window as LDNFIX-1 (rejected), same daylight-saving weeks. |
| Settlement push continuing after 15:00 | A results-informed lead from the round-1 SETREV-1 screens, kept for Claude, not this scout. |
| SOMA "last slice" (available-to-borrow exhausted) | The SECLEND-1 family (lending demand). |
| Equity monthly option expiry (about 103 development months), VIX settlement Wednesdays (about 103), GSCI/BCOM roll days 5-9 (about 103 months) | Enough events, but no channel ends in a Treasury trade. Dealers hedge equity gamma in ES; VIX settlement goes through SPX options; commodity rolls swap one futures month for another, with T-bill collateral unchanged. |
| Quarterly index rebalances and quad witching (34), Japanese fiscal half-year and year-end (17), pension and insurer quarter-end (34; REB-1, EMR-1, THR-1/2 tested) | Below 60 development events or already tested. |

## 5. Data we do not hold that would open high-value cards

| data | where published | cost | card it opens or fixes |
|---|---|---|---|
| SOMA holdings by CUSIP, weekly, full history | New York Fed, System Open Market Account holdings (Markets data API / CSV) | free | SQZ-1 S1 in full; the float for every cash card. QT-era float effects. Fixes the partial coverage of lending rows (98 of 182 root-rolls). |
| Fed Treasury purchase and sale results by CUSIP (2010-2014, 2019-2022) | New York Fed Markets API, Treasury operation results details | free | A CUSIP-level QE flow and stock card (D'Amico and King 2013); a cash version of OPS-1 with breadth of hundreds of operations. |
| Treasury buyback results by CUSIP (2024+) | Treasury Fiscal Data / TreasuryDirect buyback results | free | Buyback CUSIP card; recent window only, so for the forward ledger. |
| CUSIP-level repo / specials rates | DTCC GCF is aggregate only; BrokerTec repo (CME DataMine) or a dealer's own marks | paid, or the desk's own | Correct short-leg cost for OTRPRE-1, REOPENPRE-1 and TWINAUC-1 S2 (today: GC upper bound and the SOMA fee proxy); a true squeeze measure for SQZ-1. |
| When-issued yields at 13:00 (auction tails for new issues) | Bloomberg or a dealer feed; not published by Treasury | paid | Auction-surprise cards for new issues (today only reopenings have a FedInvest pre-auction price). |
| STRIPS outstanding and reconstitution by CUSIP, monthly | Monthly Statement of the Public Debt, Table V (Fiscal Data) | free | The STRIPS and reconstitution card in focus 3 (stripping demand for old bonds vs their twins). |
| Daily Treasury Statement (TGA balance, daily cash flows) | Treasury Fiscal Data | free | TGA and reserve-drain cards in the front end (bills, ZT); conditioning for TURN-type STIR rules. |
| Investment-grade corporate issuance by day | Bloomberg or Informa IGM (paid); SIFMA monthly (free, too coarse) | paid | Rate-lock hedging flow (ISS-1 in the strategy file): futures sold before pricing, bought back after. Many events a year. |
| CME performance-bond (margin) change history | CME Clearing advisories (PDF archive) | free | GM-408 and CL-017 (margin spirals, basis unwinds), MARGIN-1 with real margins. |
| Agency MBS monthly factors and paydowns | Fannie Mae and Freddie Mac disclosure files (free); eMBS (paid) | free or paid | MBS paydown reinvestment and convexity-hedging cards (focus 4 with a real Treasury channel). |
| Consensus macro forecasts | Bloomberg ECO or another vendor | paid | Already owner question C (STRATEGY section 6). |

## 6. Coverage checks done (no prices or returns read)

- Twins: 106 of 106 development auction-day twins have a FedInvest price. FedInvest 2018-2020 holds
  750 dates.
- `basis/v1`: 2018-01-02..2026-11-30, `front` and `next` rows for ZT, ZF, ZN, TN, ZB, UB and Z3N,
  `eod` and `survey` snapshots, `ctd_cusip`, CF, DV01, implied repo.
- SOMA lending details: SOMA holdings and fees on 98% or more of rows, 65-128 CUSIPs a day (2010-2018).
  Only CUSIPs in that day's operation are listed.
- Rolls (`rolls_volume.parquet`): development 34 per root (TN 19 rows from its listing, 12 rolls from
  2016), validation 16, recent 8.
- Calendars and bars: FOMC scheduled meetings 69 / 31 / 16. GE 1-minute bars run to 2023-08-29; SR3
  from 2018-05; ZQ 2010-2026.
- None of the eight IDs appears anywhere in `research/` or `configs/`.
- Basket rules used for the counts follow the CME contract terms:

  | root | eligible issues |
  |---|---|
  | ZT | original term 5y3m or less; 1y9m-2y left |
  | ZF | original term 5y3m or less; at least 4y2m left |
  | ZN | notes with 6y6m-10y left |
  | TN | original 10-year notes with 9y5m-10y left |
  | ZB | bonds with 15y to under 25y left |
  | UB | bonds with 25y or more left |

  Remaining term is measured from the first day of the delivery month. Check the rules against the CME
  rulebook before pre-registration.
