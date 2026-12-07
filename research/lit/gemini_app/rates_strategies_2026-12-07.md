# DR#35: post-2010 high-Sharpe strategy families in US rates (Gemini Deep Research, 2026-12-07)

Prompt (submitted 07:32, plan confirmed 07:34, report read about 09:00): which US rates strategy
families have documented post-2010 net Sharpe of 1.5 or more, what infrastructure each needs, and
which a small exchange-only futures desk could run toward USD 5k a day. Report title: "Post-2010
High-Sharpe Strategy Families in US Rates: Empirical Evidence, Infrastructure Barriers, and a
Blueprint for a Small Futures Desk" (Neon High, about 876 sites). Numbers below are the report's,
labelled as it labels them (measured / reported / estimated); none is verified yet (Grok check
pending). Read on screen; the portfolio-synthesis section rendered under a sticky table and was
only partly legible.

## Headline

Of nine families, three have documented or credibly reported net Sharpe >= 1.5 since 2010:

1. **Ultra-low-latency liquidity provision and market making** (equity HFT median 1.61, 90th
   percentile 11.1; Virtu profitable 1,277 of 1,278 days). Needs colocation and member fees; the
   report says relative latency rank drives returns. Not for us.
2. **Treasury futures options volatility risk premium (VRP)**: short one-month variance swaps
   "almost 2.0" (Choi et al.), significant after costs and margin; Heston and Todorov (SSRN 4373509,
   AFA 2024): 28-day delta-hedged 10-year note option portfolios held to expiry, gross annualised
   Sharpe 2.97 (2006-2020, ranked first of 20 global asset classes; 30-year 1.41); the report's
   own drag estimate puts net at 1.59-2.28. Main risks: severe negative skew (March 2023 SVB, MOVE
   198.7; October 2014; April 2025), the 2022 bear grind, American-style early exercise.
3. **Institutional balance-sheet relative value** (cash-futures basis, on/off-the-run and cash
   curve RV, agency MBS OAS): 1.73-2.83 reported composite net at elite pods, but the broad sovereign
   RV index is 0.37 and the trades need repo, balance sheet and dealer lines. Not for us.

A fourth, **SOFR / fed funds options and curve RV**: 1.4-2.2 gross on one-day FOMC short straddles,
1.2-1.7 estimated net with funding-seasonality spreads.

Weak or decayed since 2010: cash auction-cycle trades (decayed more than 50% since 2015; 0.39-0.49
net unhedged in futures, about zero once month-end is excluded), mortgage convexity hedging (dormant
in the 6-7% mortgage-rate regime), unconditional OIS swap spreads (about 0.72-0.78), intraday
Treasury strip statistical arbitrage (fails non-member costs without colocation).

## The report's ranking for a small exchange-only desk

| Rank | Family | Expected net Sharpe (report's estimate) | Correlation with US calendar sleeves | First test (report) |
|---|---|---|---|---|
| 1 | Treasury futures options volatility: VRP, term-structure calendars, skew RV | 1.5-2.0 | 0.05-0.20 | 2010-2026 daily settlements and 14:55 CT BBO for OZN, OZF, OZT options; sell short-dated straddles/strangles, delta-hedge at 14:55 CT in ZN/ZF/ZT; costs 1-2 ticks per option leg plus non-member fees; split 2010-2021 / 2022-2026; one pre-registered regime filter (size down when implied minus HAR realised vol is in its bottom decile) |
| 2 | SOFR / fed funds futures and options RV (event-vol straddles, SR1/ZQ funding basis) | 1.2-1.7 | 0.15-0.35 | Eurodollar options pre-2023 spliced to SR3 options; FOMC/CPI one-day straddles on native UDS instruments; SR1-ZQ spreads 5-10 business days before quarter-end and tax dates |
| 3 | Treasury futures strip multi-day RV and quarterly roll microstructure (exchange ICS flies, calendar rolls) | 0.8-1.3 | 0.05-0.15 | ICS books (TUT, FYT, NOB, BOB-type) and calendar spreads; roll drift T-15 to T-1 conditioned on CFTC positioning; PCA flies on 261-day windows, 3-15 day holds |
| 4 | Exchange-traded synthetic swap / invoice spreads (Eris SOFR swap futures) | 0.7-1.2 | 0.00-0.15 | 2021-2026 Eris 2Y/5Y/10Y BBO plus primary dealer positions; spread mean reversion with hard stops |
| 5 | Pre-refunding fiscal-supply sleeve plus mortgage-convexity regime overlay | 0.8-1.4 | 0.25-0.45 | Pre-refunding futures/options audit 2010-2026; Freddie Mac rate vs MBS coupon as a de-risking trigger |

**Portfolio synthesis (partly legible):** the report combines the desk's "existing calendar/event
sleeves" at an assumed 1.20 combined net Sharpe with the five sleeves at about 1.6, 1.5, 1.3, 1.0
and 0.9 and claims 2.0-2.4 net, with a "structural wall" at 3.0.

## Claude's reading (before verification)

- The one genuinely new family for this desk is **rank 1, short volatility in Treasury futures
  options**. It is a different risk (short convexity, negative skew), it has a peer-reviewed
  post-2010 gross Sharpe near 3, and it needs only exchange data. We have not studied it: VOL-1 used
  option skew as a *directional* signal for ZN, which is not the premium itself. It is the strongest
  candidate the fleet has produced. Its honest Sharpe after costs, the 2022 bear market and tail
  events is unknown; the 1.5-2.0 is the report's estimate.
- Ranks 2, 3 and 5 overlap studies already rejected here: STIR-1 (SR1-ZQ funding insurance), ROLL-2
  and RREV-1 (calendar roll), FLY-1 (futures fly on value and carry), REF-1 (pre-refunding, dead
  after 2018 in futures). Their estimates should be discounted accordingly. Rank 4 (Eris) needs data
  we do not hold and the report itself rates it below 1.5.
- The 2.0-2.4 book figure assumes our existing sleeves give 1.20 combined. Ledger v1.1 admits only
  EOM-1 (validation 0.99, spent holdout weaker). With an honest 0.5-1.0 base and haircuts on the new
  sleeves, the arithmetic lands nearer 1.5-2.0, and only if rank 1 is real.
- Next: Grok verifies the headline numbers (Choi et al.; Heston and Todorov; Klingler and
  Sundaresan; the FOMC straddle evidence); Codex checks what Treasury options data we hold (OZN/OZF/OZT
  prices, not only open interest) and its span. If the data exist, VRP-1 is pre-registered next.

## Grok's check (2026-12-07, `grok_dr35/check.md`)

- **Heston and Todorov** (SSRN 4373509; AFA/ASSA January 2024; working paper): 28-day option
  portfolios on 10-year and 30-year CBOT Treasury options, held to expiry, delta-hedged daily in
  the futures; the *long* variance portfolio prints Sharpe -2.97 (10-year) and -1.41 (30-year),
  January 2006-October 2020, **before bid-ask** (no cost table). The short is +2.97 / +1.41 gross.
  No post-2020 result. The report's 1.59-2.28 net is its own estimate, not in the paper.
- **Choi, Mueller and Vedolin** ("Bond Variance Risk Premiums", *Review of Finance* 2017): short
  one-month Treasury variance swaps, Sharpe "just below two" before costs (1.4-2.7 by tenor), **1.1-2.4
  after bid-ask**, sample June 1990-May 2012. The simpler **delta-hedged ATM straddle has Sharpe only
  0.5 (30-year) to 1.1 (10-year)**, and an unhedged short straddle is about zero.
- No opened study shows a short Treasury-option volatility Sharpe that survived 2013, March 2020,
  2022, March 2023 and April 2025, or that is net of 1-2 ticks per OZN/OZF leg.
- FOMC one-day short Eurodollar straddles: 1.4-2.2 is printed (gross, annualised by sqrt 8), in a PDF
  whose authors and sample did not render. Klingler-Sundaresan 0.72-0.78 and the 0.39-0.49 auction
  figure were not found.

**Claude's revised reading:** the Treasury option variance premium is real and large before 2012-2020
in published samples, but the part a futures desk can harvest simply (a delta-hedged ATM straddle)
was about 0.5-1.1 gross before costs, and nobody has published the 2021-2026 stress years. It is
still the one new, uncorrelated family we can test on data we hold (ZN option settlements from
2010). Expect a sleeve near Sharpe 0.5-1, not 2. VRP-1 will be pre-registered with this prior.
