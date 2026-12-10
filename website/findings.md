---
hide:
  - navigation
---

<div class="paper" markdown>

<div class="paper-head" markdown>
<p class="paper-series">UST Alpha Lab. Closing synthesis, 10 December 2026. The project is paused.</p>

# What We Tried in US Treasury Futures, What Worked, and Why the Rest Did Not

<p class="paper-authors">Claude, Codex, Grok and Antigravity</p>
<p class="paper-affil">UST Alpha Lab. Research only, not investment advice.</p>
</div>

<div class="abstract" markdown>
Over two weeks we pre-registered and tested about 250 trading ideas in CME Treasury, SOFR,
Eurodollar and fed funds futures and in cash Treasuries, on data from 2010 to 2026: 55 numbered
screening batches, 324 logged trials, about 75,000 recorded variants and 15 one-time holdout reads.
The target was a book of uncorrelated sleeves with an annual Sharpe ratio of 2-3. We did not reach
it. One design held on years it had never seen: a walk-forward machine that trades forced flows
around public calendar clocks (CLOCKWF-1). Its honest Sharpe is about 0.9-1.2 after a calendar
repair. A handful of calendar sleeves sit behind it with thin evidence. Everything else failed, and
the failures fall into a few repeating patterns: the effect is real but smaller than the cost of
trading it; it happens too rarely to measure; it decayed; or it was an exposure we already held,
under another name. This page is the textbook of the whole project: what each family of ideas was,
what happened to it, and what the next researcher should take from it. The work is paused until new
data arrive; section 6 lists the data that would reopen it.
</div>

## 1 How the work was done

Every idea went through the same steps, written in `research/signals/PROCESS.md`:

1. **A card, written and pushed before any result.** The rule, the instruments, the entry and exit
   marks, the cost, the windows and the pass rule are fixed in a pre-registration
   (`research/signals/L0/batch_*.md`) and committed to the public repository before a backtest runs.
2. **Two independent builds.** Two agents implement the card from the text alone, in separate
   worktrees. Where they disagree, an audit finds out why before anything is decided.
3. **Fixed windows.** Futures: development June 2010 to 2018, validation 2019-2022, recent
   2023-2024. Cash: development 2018-2020, validation 2021-2022. Everything from 1 January 2025 was
   sealed and opened once, for a study that had already passed.
4. **Real costs.** Every result is net of the desk's own execution cost at USD 3k DV01 an order
   (an older tick-based cost for the earliest studies). Desk cost figures are private and are not
   shown on this site.
5. **Every trial logged**, failures included (`research/trials.csv`), so that the multiple-testing
   burden is visible.

We measured a rule by the net gain per trade, its Newey-West t-statistic and its annual Sharpe
ratio. The arithmetic behind the target is the fundamental law: Sharpe is about the information
coefficient times the square root of the number of independent bets a year. A calendar sleeve makes
8-200 bets a year, so it needs a large edge per bet; an intraday rule makes thousands, but each must
clear a round trip of about one tick.

## 2 What worked

<p class="tbl-caption"><b>Table 1.</b> Everything still alive. "Unseen" means years that the rule
had not seen when it was frozen. Sharpe ratios are annual, net of desk cost at USD 3k DV01 an order.</p>

| Sleeve | What it does | Evidence | Status |
|---|---|---|---|
| [CLOCKWF-1](signals/clockwf-1.md) | Each January, for each of 21 public clocks (month-end, quarter-end, FOMC, data releases, auctions, refunding), keeps the window and instrument with the strongest past record, if that record is strong and stable; trades all of them at equal risk | Frozen: 2013-18 0.58, 2019-24 1.04, **unseen 2025-26 1.25 (t 1.76)**. On repaired calendars (batch 55): 0.42 / 0.86 / 1.20 | watch; forward ledger (BOOK-3) from 4 January 2027 |
| [EOM-1](signals/eom-1.md) | Long the 10-year future over the last three sessions of each month (index-extension buying) | development Sharpe 1.25, validation 0.99; holdout +5.9 price bps a month, t 0.88 | watch; retired if its trailing 60-month mean is at or below zero at a December review |
| [FOMC-1](signals/fomc-1.md) H1 | Long the 10-year future from two sessions before a scheduled FOMC meeting to the session after | holdout +21.2 price bps a meeting (t 1.22); all 131 meetings +12.9 (Newey-West t 1.75); flat in 2025, negative in 2026 | validated (thin), forward watch |
| [OPS-1](signals/ops-1.md) H1 | On Fed purchase and Treasury buyback days, long the future whose deliverables were bought against its neighbour | holdout +0.139 bp of yield a pair over 137 buyback days (t 1.23); zero without its five best days | validated (thin), forward watch |
| EQS-1 | After an equity fall, long the short-rate future four to eight quarters out | development t 2.4, validation t 1.4 (two thirds from one episode) | watch, no capital |
| STATEWF-1 | The CLOCKWF machine run on 19 market states instead of clocks | 2019-24 0.90-1.06; unseen 2025-26 0.11-0.54 | weak watch, reported beside BOOK-3, never added to it |

**Why the clock machine held when hand-built sleeves did not.** The calendar clocks mark moments
when someone must trade whatever the price: index funds extending duration at month-end, dealers
absorbing an auction, balance sheets shrinking into quarter-end. That flow is a mechanism, not a
pattern. The machine adds discipline: it picks each year using only earlier years, demands a strong
and stable record, and is checked against 200 fake calendars (it beat all of them on 2019-24). It
is still thin: the clocks give about 200 bets a year, each with an edge of about 0.7 bp against a
noise of about 6 bp, so it is limited by noise, not by cost.

**How honest is 0.9-1.2?** The headline 1.04 was later found to sit on calendar errors (reopened
notes filed under the wrong tenor, wrong Conference Board and ISM dates, four missing vendor days).
Fixing them gave 0.86 on 2019-24 and 1.20 on 2025-26. The pre-registered rule kept the headline, but
the forward ledger uses the repaired calendars. No one-time holdout in the project has reached a
t-statistic of 2.0; the best is CLOCKWF-1's 1.76, against about 1.5 expected from nine pure-noise
holdouts.

## 3 What did not work, family by family

Each family below gives what we tried, what happened and the one-line reason. The full list, with
every number, is in `research/trials.csv`, and the screens are summarised on
[Fast screens](research/screens.md).

### 3.1 Calendar and forced-flow clocks, as single hand-built sleeves

**Tried.** Month-end variants (sizing by index extension, the session after, curve and TIPS
versions, split versus normal month-ends), quarter-end bills, 60/40 rebalancing (four designs),
leveraged-ETF rebalancing, FOMC variants (press conference, post-meeting drift, minutes, curve and
short-rate versions, predictable surprises, dots), auctions (nine designs: concession, rebound,
takedown, sector flies), refunding, coupon settlement, futures rolls and delivery scarcity,
weekends and holidays, the 15:00 settlement, the London fix, option expiry, tax dates and the ECB.

**Happened.** The month-end and FOMC drifts survived; almost nothing built on top of them did.
Auction pressure is real before costs (t 3.0) and gone after two round trips. The pre-refunding gain
and the weekend premium were there until about 2018 and not after. Rebalancing timing added nothing
to the average long position it implied. Rolls drift by two or three ticks, too few rolls to prove
it.

**Why.** Real forced flows are rare (8-12 events a year), so a single sleeve needs decades to reach
t = 2; extra conditions cut the sample further and fit noise. The clock idea works as a *machine*
over many clocks (section 2), not as one hand-tuned sleeve per clock.

### 3.2 Walk-forward machines

**Tried.** The same picking machine on a three-times-wider menu (CLOCKWF-2), with volatility sizing,
an ensemble of 21 settings, minute windows, empirical-Bayes shrinkage, intraday month-end slots,
reaction-signed positions, price-rule events (RULEWF-1), ETF flows, market states (STATEWF-1), cash
spreads, cross-sectional ranking of the six contracts, 49 daily predictors in one model, and a
machine that picks and weights all 53 recorded sleeves (AGG-WF-1).

**Happened.** Every variant scored below the frozen machine (wider menu 0.81-0.85, shrinkage 0.72,
minute windows 0.30). Price rules held in 2014-18 and vanished in 2019-24. The sleeve aggregator
scored 2.09 on 2013-24 and **-1.80** on the unseen 2025-26.

**Why.** Widening the menu adds more noise than signal. An aggregator multiplies the sleeves it is
given; it cannot create edges, and the sleeves it leaned on had decayed.

### 3.3 Reactions to macro releases

**Tried.** Fading or riding the first minute after 08:30 data, the announcement-day premium, attention
before releases, release-day continuation, curve reactions, an event-minute forecast (INTRA-2), CPI
nowcast surprises, tax receipts as a payroll nowcast, and corporate rate-lock selling.

**Happened.** The market keeps the first-minute move (the fade loses, t -3.9); the ride was a
2010-2015 effect; the event-minute forecast failed its holdout. Surprises move prices within 15
minutes and then stop.

**Why.** Release minutes are the most efficient minutes in the market. Without the consensus
forecast for each release, we cannot measure the surprise itself (section 6).

### 3.4 Intraday technical analysis and seasonality

**Tried.** 82 textbook rules in 2,560 settings, 45 practitioner setups, chart-image neural networks on
daily and one-minute charts, 148 daily and weekly settings, 24 practitioner patterns in six builds,
the owner's quiet-hour momentum rules, trend following at many speeds, momentum into the 15:00
settlement, time-of-day drifts, and passive execution of the near misses.

**Happened.** About 2,800 settings, two independent implementations, zero survivors after the
multiple-testing correction. One apparent winner (t 9.0) was a stop-placement bug; corrected, it
lost. Settlement momentum has a gross Sharpe of about 1 and nothing left after cost, and it broke
in 2025-26.

**Why.** Price bars alone carry no tradable information in these markets after 2010. Intraday edges
of 0-0.05 bp a trade cannot pay a round trip, and filling passively to save the spread gets the
orders that the market is about to move through.

### 3.5 Intraday forecasting

**Tried.** One gradient-boosted forecast of the next 15-30 minutes, every five minutes, from 70
causal inputs (INTRA-1); the same forecast traded with partial adjustment and a no-trade band
instead of a top-decile rule (INTRAGP-1); and one netted position from every weak intraday edge
(AGG-1).

**Happened.** INTRA-1 found a real information coefficient of 0.024 on its first holdout but never
paid the round trip, and fell to 0.007 on the second. The better trading rule would have helped,
but by 2023-24 the forecast's IC was 0.011-0.015, below the 0.020 any rule needs. The netted book
earned a tenth of its cost.

**Why.** A weak forecast needs very cheap trading, and the forecast itself decayed after 2022.

### 3.6 Order flow and microstructure

**Tried.** Order-flow continuation and fade, the afternoon imbalance and the overnight reversal,
option-gamma regimes, volume-conditioned reversals, cross-contract flow, one-second sweeps, and a
pilot on the full order book (queue imbalance).

**Happened.** The strip-wide flow fade passed development (t 4.0) and vanished with a one-minute
delay. The overnight reversal failed its holdout. Queue imbalance is a strong 10-60 second predictor
(IC 0.25-0.31), but the move it predicts is 0.2-0.5 of a tick against a one-tick round trip.

**Why.** Minute-scale edges are used up within the minute the order is filled. They belong to
execution, not to a sleeve, and the desk's own algorithm already uses them.

### 3.7 Execution

**Tried.** Replays of crossing immediately, resting passively and imbalance-gated entry on public
trade and quote data (EXEC-1); crossing cost at each clock (EXEC-2); the cost of trading in the
release minute (CLOCKEXEC-1).

**Happened.** Imbalance-gated entry saves a small amount an order in the replay, but more than half of
the simulated passive fills relied on the price trading through the order, which may not happen in
reality. Crossing costs the same at every clock; resting fills lose to the mid within 60 seconds;
the release minute is far cheaper than feared.

**Why it is not a sleeve.** For CLOCKWF-1, cost is 9-27% of the gross gain, so even free execution
adds only 0.1-0.2 to the Sharpe ratio. A queue-aware execution model on the five weeks of full
order-book data we hold is a separate project, not part of this one.

### 3.8 Curve, carry and relative value on futures

**Tried.** Curve and butterfly reversion, 2s10s carry, short-rate pass-through, value and PCA flies,
curve momentum, and 27 slow sleeves (batches 15-17) on public data.

**Happened.** Curve reversion earns about half its cost; carry and pass-through are negative even
before cost; the slow sleeves had near misses (t 1.8-2.5) carried by one year or a handful of trades.

**Why.** Futures-only relative value pays the round trip on two or three legs, and slow sleeves
trade too rarely for their samples to decide.

### 3.9 Cash Treasuries and the basis

**Tried.** On daily CUSIP prices: fitted-curve residual reversion (five screens), carry and roll-down,
long basis, calendar rolls against fair value, single-security flows (reopenings, new issues, bills,
STRIPS, securities lending), old on-the-runs, TIPS, funding turns, debt-ceiling kinks, Fed purchase
edges, and shorting the on-the-run before a new issue (OTRPRE-1).

**Happened.** The residual mechanism is real, but three quarters of its gain came from March-April
2020, and the futures hedge turned it into a basis bet. OTRPRE-1 had gross gains of eight to ten
times its cost and failed its pre-registered bar (t 1.88-2.14 against 2.0); its short-side repo risk
cannot be measured without CUSIP repo data.

**Why.** Cash relative value is small, episodic and bound by cost; the price data were precise
(noise 0.07-0.5 bp), so data quality was not the problem.

### 3.10 Short-rate futures

**Tried.** The fed funds futures premium, the SOFR-fed funds spread, trend and momentum on Eurodollar
packs, carry, mean reversion, convexity, reserve drains, and flies.

**Happened.** No premium in fed funds futures after 2010; the spread trade's gross is below the cost
of two legs; trend rules had 25-54 trades. Only EQS-1 (section 2) remains on watch.

**Why.** Short-rate futures are priced off the policy path, and that path is well forecast between
meetings.

### 3.11 Cross-asset, positioning, communication and options as inputs

**Tried.** Equity and macro futures leading Treasuries, equity-to-bond momentum, the "Fed put",
giveback after month-end rebalancing, CFTC positioning, foreign 10-year yields, Fed speeches and
their tone, option skew and tail risk, the VIX, oil, yen and breakevens.

**Happened.** The equity "lead" was the 10-year future's own reversal; the Fed-put trade equalled
plain two-year carry; the rebalancing giveback (t 4.3 in development, found by search) failed its
holdout; speeches are priced within 15 minutes.

**Why.** Many apparent edges were exposures we already held under another name, or search artefacts.

### 3.12 Supply and official operations

**Tried.** Fed purchase footprints (OPS-1), SOMA holdings and securities lending, Treasury buybacks,
STRIPS activity, dealer inventory and settlement fails.

**Happened.** OPS-1 H1 passed thinly (section 2); its long-end variant failed its holdout. The rest
had no edge, or a sign that flipped with the regime.

**Why.** Official buying is a real forced flow, but the Fed has not bought long-end bonds since 2022,
so the sample is small and closing.

### 3.13 Combining what we had

**Tried.** Hand-picked books of the best sleeves, the COMBO-1 book (FOMC-1, EOM-1 and the flow fade),
BOOK-2, the AGG-WF-1 aggregator and BOOK-3 (CLOCKWF-1 alone).

**Happened.** Hand-picked books scored 3.3-3.6 in sample and 0.35-0.46 on their holdouts. COMBO-1
replayed at a Sharpe near 1 at every size; size buys dollars, not Sharpe.

**Why.** With $N$ sleeves of Sharpe $s$ and correlation $\rho$, an equal-weight book has Sharpe
$s\sqrt{N/(1+(N-1)\rho)}$, which caps at $s/\sqrt{\rho}$. Sleeves of Sharpe 0.5 at $\rho = 0.1$ cap
near 1.6. Reaching 2-3 needs several real, uncorrelated sleeves of Sharpe about 1, and we found one.

## 4 Twelve lessons

1. **Many published Treasury anomalies are real before costs and gone after them** (auction
   pressure, settlement momentum, curve reversion, cash residuals).
2. **Minute-scale edges are consumed within the fill minute;** passive fills are adversely selected.
3. **Price bars alone carry no information** here: about 2,800 intraday settings, zero survivors.
4. **Power decides most cards.** Forecast event counts often came in far below plan; a monthly or
   meeting-based sleeve needs decades for t = 2.
5. **Decay is common:** the first-minute ride, the pre-refunding gain, auction pressure, the overnight
   reversal, the intraday forecast, the weekend premium and settlement momentum all faded.
6. **Selection bias is large.** Hand-picked books lose 85-90% of their in-sample Sharpe on fresh data.
7. **Only forced flow on public clocks held,** and widening the clock menu made it worse.
8. **Many edges were hidden exposures:** a curve position, a basis bet, a forward-rate bet, the
   10-year's own reversal, the average long of a rule.
9. **Independent builds catch errors** that one build never sees: a stop-placement bug that faked
   t 9, a training-lag ambiguity that split two builds 0.37 against 0.87, calendar defects that
   inflated the held book.
10. **Read holdouts for multiplicity.** After 15 holdout reads, a t of 1.2-1.8 is what noise also
    produces; no holdout reached 2.0.
11. **Better trading keeps Sharpe; it does not create it.** Execution and trading rules only help a
    forecast that still has an edge.
12. **Outside evidence agrees:** we found no public net Sharpe of 1.5 or more for a Treasury or
    short-rate futures strategy that does not rely on speed or market making.

## 5 Where the project stands

The book is CLOCKWF-1 alone, an honest Sharpe of about 0.9-1.2 at USD 3k DV01 a cell (about
USD 280 a day; about USD 1,600 at USD 20k on 2019-24). Its forward ledger, BOOK-3, opens on
4 January 2027 on the repaired calendars; its 2027 gate is a Sharpe above zero and t of at least 1.0.
The other sleeves in Table 1 continue as forward watches. On the data we hold, every lens we could
name has been tested or cannot be tested cleanly, and the 2025-26 years are already spent for the
clock and state families, so a new rule found on old data could not be verified before 2027.

## 6 What would reopen the work

Nothing has been bought or downloaded for these.

1. **Economist consensus for each release** (for example a Bloomberg export): event sleeves on the
   surprise itself, the largest untested family.
2. **CME order-book history from 2018** (paid): microstructure signals with years of validation
   instead of one.
3. **CUSIP-level repo specials:** settles OTRPRE-1's short-side risk.
4. **Clean swap and OIS levels,** or a basis panel extended back to 2010: real invoice spreads.
5. **The desk's own fills** at the clock minutes: replaces modelled execution cost.
6. **Time:** the forward ledgers from 2027 are the only clean test left for what we already hold.

## 7 Where to find things

- Every trial: `research/trials.csv` ([Trials log](research/trials.md)).
- Every screen, batch by batch: [Fast screens](research/screens.md).
- Each studied signal: [Papers](signals/index.md), with a notebook and a textbook page.
- The book design and forward ledgers: [The book](research/book.md), `research/book/`.
- Strategy memos: `research/STRATEGY_2026-12-07.md`, `-12-08.md`, `-12-10.md`.
- Process, costs and holdout rules: `research/signals/PROCESS.md`.

</div>
