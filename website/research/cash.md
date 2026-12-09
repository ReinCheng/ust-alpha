# Cash Treasuries and the basis

From 8 December 2026 the project studies cash Treasuries, not only futures. The direction memo of
that day (`research/STRATEGY_2026-12-08.md`) explains why: after more than a hundred signals and about
15,600 tested settings, the rules that survive are forced flows (month-end extension, FOMC days,
option expiry), and forecasting futures from public information has failed again and again. A
Treasury desk's natural edge is relative value across the roughly 400 securities it can trade and the
cash-futures basis, so that is where the research now goes.

## The data

- **Cash prices.** TreasuryDirect FedInvest prices for every marketable Treasury (bills, notes,
  bonds, TIPS, FRNs), 2 January 2018 to 4 December 2026, about 960,000 security-days. Each day
  has a mid and a bid from the New York Fed's dealer survey (about 11:30 New York, usable from
  13:00) and an end-of-day value. Fitting each price clock against futures shows the end-of-day
  value tracks the market at about 15:30 New York in every maturity bucket and year (30 of 32
  checks; the two exceptions are in 2020). The manual CSV files and the earlier web download agree
  on all 117,214 overlapping rows. Audit: `research/data_reports/fedinvest.md`.
- **The basis.** For every Treasury futures contract and session: the deliverable basket under CME
  rules, conversion factors (21 published values matched), gross and net basis, implied repo against
  SOFR, the cheapest-to-deliver issue, and futures DV01 from that issue. With the actual CTD, the
  two-year contract's DV01 is about 11% higher than the synthetic par-bond proxy used before.
  Report: `research/data_reports/basis.md`.
- **Costs.** The desk's own execution cost (`desk-v1`), which covers cash buckets of 2, 3, 5, 7, 10,
  20 and 30 years as well as futures, at USD 3k DV01 per order. A hedged cash trade (cash in and
  out, futures in and out) costs about 0.07 bp of yield.

## The windows

The cash lane has its own split, fixed before any return was computed: development 2018-2020 and
validation 2021-2022 (read once, only for a rule that passes development). On 8 December the owner
opened 2023-2024 for research (the `recent` window, in both the cash and futures lanes), so the
regime of high rates and the large basis trade can be studied; everything from 2025 stays sealed as
the holdout. The one study whose own holdout falls in those years and has not been run yet (Treasury
buybacks, from May 2024) keeps it.

## First study: fitted-curve residual reversion (CRES-1)

The idea is the classic one. Fit a smooth curve to the off-the-run notes and bonds each day. When
one issue suddenly turns cheap against the curve and its own recent history, buy it, hedge the
duration, and wait for it to come back.

| Batch | Version | Screens | Net per trade (bp) | Daily t | Outcome |
|---|---|---|---|---|---|
| 18 | futures hedge, as first written | Codex; Antigravity (own code) | +0.78; +0.75 | 1.36; 1.45 | rejected |
| 18b | the same after a red-team review (causal universe, first off-the-run excluded, stale-quote filter, bracketing futures hedge, stricter statistics) | Codex; Antigravity | +0.40; +0.36 | 0.22; 1.06 | rejected |
| 18c | hedged with two fairly priced cash bonds instead of futures | Codex; Antigravity | +0.24; +0.22 | 0.50; 1.62 | rejected |

What the five screens agree on:

- **The mispricing is real.** The bought issues are about 0.9 bp cheap on entry, 0.5 bp a day
  later and 0.2 bp after ten sessions.
- **A futures hedge turns it into a basis trade.** Long cash against short futures is long the
  cash-futures basis. In the calm year 2019 that basis paid well; in March 2020 it blew out, and the
  five best days of the whole sample fall in that fortnight.
- **What is left after a cash hedge is small and episodic.** Hedging with cash cuts daily volatility
  to a third and doubles the Sharpe ratio, but 2019 then earns almost nothing and March-April 2020
  carries three quarters of the profit.
- **Off-the-run spreads are the binding cost.** FedInvest's survey half-spread for older issues is
  0.75-1.5 bp a side, far above the desk average; charged at that level, every version loses.

CRES-1 is closed at the fast screen. Its most useful by-product: a randomly chosen cash bond hedged
with futures earned about +0.3 bp per ten sessions in 2018-2020, which is the carry of the basis trade.

## In screening now

- **Batch 19, the basis** (`research/signals/L0/batch_2026-12-08_b19_basis.md`): long-basis carry
  (long the cheapest-to-deliver issue, short futures at its conversion factor) and the futures
  calendar roll against a fair value built from both contracts' deliverable issues.
- **Batch 20, forced flows at the level of single securities**
  (`research/signals/L0/batch_2026-12-08_b20_flows.md`): new issues bought into the month-end index
  rebalance; notes that leave the index at one year to maturity; reopenings after settlement; a new
  issue's first weeks; bills against SOFR futures after supply shocks; cash-management bills at
  issue; rising Federal Reserve securities-lending demand; the 20-year sector against its wings;
  coupon and principal reinvestment in mid-month; and pooled curve momentum in futures.
- The thirty ideas behind them are in `research/ideas/brainstorm_2026-12-08_cash.md`.

## Results so far (8 December)

| Card | Idea | Development result (2018-2020) | Status |
|---|---|---|---|
| IDXOUT-1 | buy notes the index sells when they fall below one year to maturity | +4.0 bp a trade, t 2.37 with a ZT hedge, replicated in independent code (t 2.36) | closed: against a bill of the same maturity, or against notes that stay in the index, the edge is zero. The profit was a one-year-against-two-year curve position that paid in the 2019-2020 cuts |
| LBASIS-1 | long-basis carry on every contract, every day | +0.14 bp a trade, t 1.54; mostly the two-year contract | rejected; a fitted hedge changes nothing |
| LBASIS-2 | long basis only when implied repo is at least 20 bp above SOFR | net per trade rose steadily with that spread in 2018-2020 (-0.3 to +1.0 bp); chosen after seeing it, so 2021-2022 was the test | closed: no trade in 2021 (the spread never reached 20 bp); in 2022 the carry was earned but the net basis moved against it by more, -0.33 bp a trade |
| ROLLFV-1 | futures calendar roll against a fair value from both contracts' deliverables | loses in 2018 and 2019 | closed |
| BILLSR3-1 | bills against SOFR futures after supply shocks | +4.3 bp a trade but only 17 trades, half the profit on one day | rejected |
| CMB-1, IDXIN-1, NEWISS-1, REOPEN-1, SECLEND-1, HUMP20-1 | cash-management bills; new issues into the index; new issues' first weeks; reopenings; Federal Reserve lending demand; the 20-year sector | t between -0.11 and 0.73 | rejected |
| TIPSAUC-1, TIPSSEAS-1 | TIPS around auctions; TIPS seasonal inflation carry | t 0.32 and -0.54 | rejected |
| COUPON15-1, SLOPEPOOL-1 | mid-month coupon reinvestment; pooled curve momentum (futures, 2010-2018) | t -0.50 and 0.43 | rejected |
| EOMREV-1 | short the 5-year future for two days after month-end (does the month-end bid reverse?) | +0.72 bp a trade, t 1.16 (2010-2018); -1.23 in 2019-2022 | rejected: there is no payback, which supports EOM-1 being lasting price pressure |
| IDXDUR-1 | size EOM-1 by the index's projected month-end extension, measured from auction records | Sharpe falls from 1.10 to 1.01 (2010-2018) and 1.14 to 1.00 (2019-2022); smaller-extension months earned more | not adopted: EOM-1 keeps its fixed size |
| MINUTES-1 | hold the 10-year future into the FOMC minutes release | loses before costs in 2010-2018 and 2019-2022 | rejected |
| LBASIS-2 on 2023-2024 | the same frozen rule on the newly opened years | the filter fired five times; all lost | closed |
| LBASIS-1 on 2023-2024 | long basis every day, frozen rule | +0.18 bp a trade, positive in both years and 11 of 12 contract-years; fails only the daily statistics, which a few March 2023 bank-stress days dominate | closed: on 2021-2022, measured per trade (weekly cohorts, so the daily noise is gone), it lost in both years and every contract (t -2.41); the trade is regime-bound, earning only in 2019-2020 and 2023-2024 |
| BILLSR3-1 on 2023-2024 | frozen bill rule | 16 trades, +1.9 bp each, but the five best days are all of the profit | closed |
| DAILYML-1 | 49 public daily predictors combined in a walk-forward ridge and tree model (futures, 2013-2024 out of sample) | out-of-sample IC near zero and changing sign by year; t -0.06 to 0.39 in 2013-2018 | rejected: combining public predictors does not create a daily forecast |
| FLYCASH-1 | butterflies from the fitted cash curve, traded in futures | t 0.36 (42 trades): the cash fly reverts, the futures fly barely follows | rejected |
| VMDUR-1 | volatility-managed duration, timing part only (futures) | t -2.02 in 2013-2018 | rejected |
| WKD-2 | duration over weekends and holidays, tested on 2019-2024 | t -2.28: the 2010-2018 weekend premium reversed | rejected |
| SBREG-1, EVRP-1 | stock-bond correlation regime; equity variance premium into the long bond (futures) | t 0.74 and -1.38 in 2010-2018 | rejected |
| CTDRICH-1 | buy the cheapest-to-deliver bond ten sessions before first notice, hedged with cash neighbours or its own future | 22 and 69 trades, t 0.06 and 0.04 | rejected: in 21 of 22 baskets the runner-up was more than 5 bp of implied repo away, so the delivery option was rarely live |
| OLDOTR-1 | buy the old on-the-run note when a new one is issued, hold ten sessions, futures hedge | t 0.07 (156 trades); from the issue day itself +0.34 bp a trade, survives double costs, but t 0.47 and one tenor (3-year) carries it | rejected |
| BILLTAX-1 | bills maturing just before corporate tax dates, against bills maturing just after | the pre-tax bill does get richer (about 16 bp in yield, against 5 bp on other mid-month dates), but the trade loses 3.5 bp an event (t -3.49) on tax and placebo dates alike | rejected: matching DV01 on very short bills means owning far more bills than are shorted, and bills yielded below the SOFR funding rate |
| FRNDM-1 | buy floating-rate notes when their discount margin is unusually wide | 10 trades, +1.8 bp each, t 1.11; nearly all of it from March-April 2020 | rejected: one episode, and the margin also moves with expected bill-rate cuts |
| TURN-1 | sell the quarter-end funding spike priced into one-month SOFR futures (a three-month fly) | futures price about 1.7 bp more spike than arrives (2018-2022, 17 quarter-ends), t 1.14; ordinary month-ends are priced fairly | rejected: the fly costs about as much in ticks as the premium |
| DEBTCEIL-1 | bills maturing just after a debt-limit X-date (event study, 2019, 2021, 2023) | only 2023 had a large kink: about 129 bp over the bill curve, halved the session after the deal was announced; 2021 had 5-8 bp; 2019 none | information only: a narrow rule for the next episode, which cannot be tested before it runs |
| NOISE-1 | how much of the cash mispricing signal is noise in the daily survey prices (diagnostic) | survey noise is small (about 0.07-0.5 bp a price); about a third of the apparent reversion was noise from the curve fit itself; the real mispricing is 0.30-0.43 bp per trade | the official daily prices are good enough; the limits are the hedge, how many bonds qualify each day, and the cost of seasoned issues. Next: CRES-2 (batch 29), a stable curve fit with a cash hedge, tested on 2021-2024 |
| CRES-2 | CRES-1 again on a stable curve fit (one fixed shape for all days) with a cash hedge; tested on 2021-2022 and 2023-2024, never read before | two independent builds agree on 2018-2020 (+0.03 bp a trade net, t 0.06-0.08); 2021-2022 +0.06 (t 0.17, 2022 negative); 2023-2024 -0.03 (t -0.06) | rejected: once the fit noise is removed, about 0.1 bp a trade is left before costs and it does not persist; the cash residual line is closed |
| CTACRD-1 | fade trend-and-positioning exhaustion (futures) | run on the CFTC legacy positions downloaded on 8 December: 13 trades in 2010-2018 (+2.7 bp each, t 0.70, nearly all 2016); 3 trades in 2019-2022, all losing | rejected |
| NOWCPI-0 | does CPI minus the Cleveland Fed inflation nowcast (a free stand-in for the consensus forecast) explain the first 15 minutes of the 10-year future's move? (diagnostic) | yes in 2013-2018: the core surprise explains about a third of the move (R² 0.36, t 2.4); weaker after 2019, when the headline carries it | a usable surprise series; an input, not a trade |
| NOWCPI-1 | after the CPI release, trade the 10-year future in the direction of the nowcast surprise from 08:44 to 15:00 | wrong way in 2013-2018 (-1.1 bp a trade, t -2.0, 26 trades); positive in 2019-2024 only through its five best trades | rejected: the market prices the surprise in the first minutes; there is no drift after |
| NOWCPI-2, NOWCPI-3 | fade the first reaction when the model disagrees with it; before the release, bet that a nowcast far above the recent trend means a hot print | 5 qualifying days in 2013-2018; the nowcast-minus-trend gap does not predict the surprise (correlation -0.11) | rejected |
| SETREV-1, CLOSE16-1, LDNFIX-1 | fade a sharp push into a benchmark time (the 15:00 futures settlement, the 16:00 cash close, the London 16:00 fix), two independent builds | no fade works in 2010-2018; after 15:00 the push continues instead (fading it loses in 2019-2022, t -1.8 to -2.9) | rejected; the continuation after 15:00 is a lead for a later card |
| SWEEP-1 | fade one-second sweeps of two ticks or more away from news (order flow) | reverted in 2010-2014, then stopped; gross barely covers costs; lost in 2019-2022 (t -2.4 to -3.1) | rejected |
| MMF397-1 | notes richen as they cross 397 days to maturity and money funds may buy them (cash, two independent builds) | no richening in any window (2018-2020 -0.4 to -0.5 bp an event) | rejected |
| EXLIQ-1, MARGIN-1 | trade against futures from exercised options after Treasury option expiry; fade a big day on which open interest fell (margin-call selling) | expiry: the 10-year future barely moves afterwards (gross a twentieth of the cost); margin: few events, a handful of days, -2 bp an event in 2023-2024 | rejected |
| BILLREOP-1 | the reopened 13-week bill against the bill a week longer, auction to settlement (cash, two independent builds) | about zero in 2018-2020; large gains only in 2022 and 2023 | rejected: the pair is a bet on the forward rate one week out rising, which rate hikes and the debt limit paid, not a reopening discount |
| SQZ-1, FOMCSTIR-1 | scarce deliverable supply decides the futures roll spread; the FOMC-day window on SOFR futures (two independent builds) | roll: loses in every window and contract (-0.5 bp a roll, t -3.4); SOFR: the same bet as FOMC-1 (correlation 0.8-0.98), nothing left over | rejected |
| TWINAUC-1, REOPENPRE-1 | the old same-maturity twin around a new auction; short a reopened issue before its auction (cash) | twin: about zero before costs; reopening: too few priceable events | rejected |
| OTRPRE-1 | short the current on-the-run note from the new issue's announcement to its issue, hedged (cash, two independent builds) | positive in every year 2018-2024, +0.4 to +0.5 bp an event, gross 8-10x the cost, with a twin hedge positive in all three windows | rejected at the screen (46-74 events, daily t 1.2-1.8, one year carries half), but the cash lane's best lead; its open risk is the repo cost of shorting the on-the-run, which needs bond-level repo data we do not hold |
| SETMOM-1 | follow the push into the 15:00 settlement until 16:00 (an idea taken from batch 31's results, so judged only on 2019-2024) | about zero in the 10-year (2019-2022 -0.01 to -0.07 bp, 2023-2024 -0.09); the continuation was a 2011-2015 feature | rejected |
| DEMIN-1, DLVSTAT-1 | notes crossing the tax de minimis price; notes entering a futures delivery basket (cash) | gross below twice the cost; 8-12 basket dates a window, no effect | rejected |
| QEEDGE-1, QEPOST-1, STRIPNET-1 | on the new Fed and Treasury files by bond: the bond just inside a Fed purchase range against the one just outside; bonds the Fed bought most against those it rejected; bonds being stripped against those being reconstituted | no effect at the range edge; after an operation the bonds the Fed bought most get cheaper, not richer (t about -5 after a curve control); stripping does not persist from month to month | rejected |
| OTRPRE-1 on 2011-2017 | the one-time test of the frozen OTRPRE-1 code on FedInvest prices the owner added for 2011-2017, never read before | +0.50 bp an event (date-clustered t 4.07), positive every year 2013-2017, +0.44 at double cost; the replication build agrees (+0.36) | closed: the registered rule needed a floored daily t of 2.0 and the deciding build gave 1.96. The effect replicated in size and is positive in every year 2013-2024, but by the rule set beforehand it stops here; at the owner's request it is kept as a paper record from 9 December 2026 (watch only, no orders, no book) |

What the day taught: on daily prices, the only consistent profit in cash Treasuries in 2018-2020 is
in the front end against futures, and every time it turned out to be either the basis (cash richening
against futures) or the slope between one and two years. The single-security flows we can see in
public data (index entry and exit, reopenings, new issues, lending demand) show no edge once the
curve is hedged properly. The basis carry was the one mechanism left standing; it failed its 2021-2022
test, so the long-basis line waits for the sealed years. Batch 21 closed the last cash cards of the
day: sizing EOM-1 by the index extension, cheapest-to-deliver richening and the old on-the-run note
all failed.

Every card follows the same path as the futures cards: written down before any return is computed,
screened on development only, a second independent screen for anything that passes, and the
validation and holdout windows read once.
