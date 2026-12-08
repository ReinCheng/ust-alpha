# Gemini Deep Research #43: tradable patterns in Treasury futures calendar spreads and implied repo after 2018 (2026-12-07)

Submitted 2026-12-07 (Neon High) after DR#42 finished. The question used public literature only and
named no desk, no desk data and no cost. Plan read and confirmed before start. Report titled
"Tradable Patterns in U.S. Treasury Futures Calendar Spreads and Implied Repo After 2018". Claude
read it on screen. The numbers below are as the report states them; none has been source-checked
yet. The ranked list rendered from rule 2; the first rule did not display on screen (the earlier
sections make clear it is the end-of-month duration rule, summarised under item 6 below).

## What the report says

1. **Headline verdict.** No unconditional "Goldman roll" drift in Treasury futures calendar spreads has
   post-2018 support. Naive cash-and-carry arbitrage is closed to non-members. Implied repo (IRR) minus
   SOFR OIS was about 0-15 bp annualised from late 2024 to 2026 (Morgan Stanley figures via TBAC).
   IRR minus SOFR does not predict outright returns.
2. **Costs decide the question.**
   - CME halved calendar-spread ticks to 1/8 of 1/32 on ZF (2026-04-27) and ZN (2026-11-02).
   - A non-member crossing a one-tick calendar spread at entry and exit pays about USD 12-20 per spread,
     3.8-8.1 bp of annualised IRR on a 91-day roll (ZT/Z3N about 3.8 bp, ZF 4.5 bp, ZN 4.8 bp, TN/ZB/UB
     about 7.9-8.1 bp). Exchange fees alone are 0.67-0.82 ticks for non-members, against
     0.07-0.14 ticks for equity members.
   - A one-tick round trip is realistic only for exchange members trading passively in the peak roll
     window; non-members should budget 2.0-3.1 ticks on ZF/ZN and only trade multi-tick dislocations
     (CTD-switch wedges, forward-IRR deviations above 10-15 bp).
   - DV01 tails of a 1:1 spread: TU 12.6-14.6%, FV 5.0-5.3%, UB about 3.0%, so the spread must be
     tail-hedged.
3. **The roll window.** Nine exchange days ending on the first business day of the delivery month.
   Median open interest left at first position day fell from about 65% to about 11%; depth peaks two to
   four days before first position day. Asset managers sell the spread before first position day;
   basis funds are price-elastic liquidity providers.
4. **Five mechanisms named.** (i) month-end duration rebalancing; (ii) the CTD-switch option wedge on
   ZB/UB near the 6% conversion-factor crossover (4-10/32nds); (iii) peak-roll forward-IRR deviations
   above 10-15 bp that revert; (iv) negative-carry early-delivery incentives in curve inversions;
   (v) basis-crowding stress regimes.
5. **Literature gaps.** Irwin, Sanders and Yan: commodity-index roll impacts disappeared after 2012. No
   published post-2018 half-life exists for calendar-spread deviations. A forward-IRR deviation of
   5-15 bp annualised is about 0.3-0.9 bp of yield on ZF over a quarter. Two reversion clocks: roll-window
   flow (about two weeks) and balance-sheet regimes (months). No peer-reviewed paper or audited
   practitioner backtest reports gross and net Sharpe for a pure CME Treasury calendar-spread rule after
   2018.
6. **Short-horizon outright rules.**
   - End of month: Hartley and Schwarz (working paper, 1990-2018) report cash Sharpe 0.85-1.11 over the
     last 1-5 trading days (about 1.0 net); on futures, long the last five days earned +0.15%/month (FV,
     t 7.5), +0.22% (TY, t 7.3) and +0.33% (US, t 8.25). A practitioner backtest (ohlcv.io, June
     2010-September 2026) reports last-three-day gains of +1.2 bp/day on ZT, +3.8 on ZF, +5.2 on ZN and
     +11.3 on UB, and net Sharpe 0.86 (ZT) and 1.13 (ZF) after a one-tick round trip. The window was
     chosen in sample.
   - Auction cycle: Lou, Yan and Zhang (2013, RFS, 1980-2008) net Sharpe 0.84; Fleming, Liu and Nguyen
     (2026, NY Fed SR 1188) find the price pressure has shrunk to under half since 2015; the same
     practitioner backtest finds unhedged auction gains on ZT/ZF come almost entirely from month-end
     overlap (alpha after EOM: +1.2 bp, t 0.9 on ZT; -2.2 bp on ZF).
   - Basis: Siriwardane, Sunderam and Wallen (2025, JF) average spot-futures spread about 15 bp; Dallas Fed
     (2026) puts a skilled long-basis trader at about 2 ticks a quarter in US; simulated OU Sharpe
     figures (1.9-3.9) are parametric, not historical.
7. **Ranked rules (2-5 as displayed).**
   - Rule 2, CTD-switch wedge: ZB1-ZB2 (and UB1-UB2), DV01-tail-hedged, long the spread before the
     crossover when the modelled one-month vs four-month switch-option wedge exceeds the market by at
     least 2/32nds and 30-year CVOL is rising; short after the crossover; exit at 0.5/32nds, a 4/32nds
     stop, or first position day minus one. Needs cash deliverable-basket prices, coupons, conversion
     factors and CVOL. Episodic (active only when 30-year yields are near 5.25-6.5%).
   - Rule 3, peak-roll forward-IRR reversion: ZT/ZF/ZN/TN calendar spreads in FPD-7 to FPD-2, at 10:00 and
     13:45 CT; buy the tail-hedged spread when forward IRR minus matched SOFR OIS is at least +12 bp
     (3.5 ticks on ZF/ZN for non-members), sell when at most -12 bp; passive limit orders; kill switch on
     volatility and SOFR-EFFR jumps; hold one to six days. Needs CTD cash prices and repo rates.
   - Rule 4, negative-carry early delivery (inverted curve): sell the tail-hedged calendar spread at
     FPD-5 when the CTD's annualised carry is at most -50 bp and the spread has not converged by at least
     2 ticks; cover at FPD-1. Regime-dependent (2022-2024 inversion); needs CTD carry.
   - Rule 5, crowding stress score: four flags (CFTC TFF leveraged-fund net short above its 3-year 85th
     percentile with asset managers long; IRR minus SOFR OIS widens 15 bp in five days; SOFR minus EFFR
     or GCF minus tri-party spikes 15 bp, or SRF usage; three-day ZN realised vol above 2.5x its 60-day
     average or CME margin increase). At 3 of 4: halt rule 3, and hold a DV01-weighted ZT long / UB short
     steepener or long ZN1-ZN2 for 2-10 days.

## What Claude takes from it

- **End of month is confirmation, not news.** The futures numbers match EOM-1 (ZF development Sharpe
  1.25, validation 0.99), which already studied ZT, ZF, ZN, TN, ZB, UB and a DV01 basket. The
  practitioner window was picked in sample; our pre-registered three-day rule is the stricter test.
  The auction finding (gains are month-end overlap) agrees with AUC-1's rejection.
- **Calendar-spread and IRR rules are out of reach with local data.** Rules 2-4 need cash CTD prices,
  repo and conversion-factor histories that we do not hold (RV is parked for the same reason). Even with
  data, a non-member pays 3.8-8.1 bp of annualised IRR per round trip, so only dislocations of
  10-15 bp or more are worth trading, a few times a year.
- **Rule 5 has too few events.** The stress score fires in a handful of episodes (March 2020, April
  2025); it cannot be tested on 2010-2018 development data with any power. Keep it as a risk overlay
  idea for the book (halt or cut risk in stress), not a sleeve.
- **The futures-only residue is already tested.** A roll-window rule on futures prices alone (the
  calendar spread drifting during the roll as asset managers sell it) is ROLL-2 (calendar-spread
  pressure in the quarterly roll, H1 development +0.099 bp, t 1.39, rejected) and RREV-1 (fading the
  pre-roll move, rejected). This report's finding that the unconditional drift has no post-2018
  support agrees.

## Source check needed

- ohlcv.io practitioner EOM and auction backtests (window chosen in sample; the post is real and
  are the numbers as stated).
- Hartley and Schwarz (2019) futures table (Table 8 numbers).
- Fleming, Liu and Nguyen (2026, NY Fed SR 1188) and McCormick, Ramaswamy and De Vere (Dallas Fed, 2026).
- CME SER-9725 and SER-9834 (calendar-spread tick halvings and dates).
- TBAC Q4 2026 charge (Morgan Stanley IRR minus SOFR OIS figures).
- Siriwardane, Sunderam and Wallen (2025, JF) basis spread.

## Source check (Grok, 2026-12-07)

Grok 4.7 (xhigh) opened the ten items; notes in `grok_check/dr43_check.md`, URLs in
`grok_check/dr43_sources.md`. Hartley and Schwarz and Fleming-Liu-Nguyen were checked with DR#42.
Six items VERIFIED, four PARTLY; nothing invented. What matters:

- **ohlcv.io (VERIFIED, but weaker than the report says).** Units are price basis points, not yield.
  The authors say the three-day window was picked after seeing the chart; with the last two days
  instead, ZT keeps +2.4 (t 1.7) and ZF +2.8 (t 0.7). Cost is half a tick a side, nothing else. So
  it is an in-sample practitioner note, not independent support for EOM-1.
- **Open Family Office (VERIFIED as pages, not as evidence).** Both rules are rejected by the site's
  own deflated-Sharpe gate (curve-carry ETF rule Sharpe +0.24 after its v6 fix; ZB steep-curve rule
  Sharpe -0.06 net).
- **CME SER-9725 / SER-9834 (VERIFIED).** Calendar-spread tick cut to 1/8 of 1/32 for the 5-year
  (trade date 2026-04-27) and the 10-year (2026-11-02).
- **TBAC Q4 2026 (PARTLY).** Implied repo 0-15 bp above matched SOFR OIS "over the last two years"
  (Morgan Stanley, September 2026); asset-manager net long about USD 1.15 trillion, peak 1.4 trillion
  in February 2026 (CFTC TFF, not Morgan Stanley).
- **Dallas Fed (PARTLY).** "Two ticks a quarter" is the authors' assumption for a carry-to-risk proxy,
  not a measured profit.
- **Siriwardane-Sunderam-Wallen (PARTLY).** 15 bp is an average absolute spread from a broken
  working-paper sentence; hedge funds are on the profitable side 60% of days (58% in the later
  draft), which is not the same as earning 15 bp.
- **Barth-Kahn (PARTLY):** peak USD 400-500 billion (2021 paper); "surpassed USD 1 trillion" gross
  (2025 abstract); no leverage multiple found. **Fleckenstein-Longstaff (VERIFIED):** +58.70 bp mean
  five-year funding basis, 1991-2018. **Irwin-Sanders-Yan (VERIFIED):** index-roll spread impact
  gone in 2012-2019 (commodities). **Fees (VERIFIED):** non-member Treasury futures exchange fees
  USD 0.65-0.95 per contract, equity-member 0.13-0.14.

Conclusion unchanged: nothing here opens a testable futures-only sleeve.
