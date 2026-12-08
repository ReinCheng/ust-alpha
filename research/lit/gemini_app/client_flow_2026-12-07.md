# Gemini Deep Research #42: does a dealer's own client flow predict Treasury moves? (2026-12-07)

Submitted 2026-12-07 about 17:18 (Neon High). The question used public literature only and named no
desk, no desk data and no cost. Plan read and confirmed before start (seven steps: literature catalogue
with pre/post-2018 flags, client-type horizons, aggregate dealer inventory and basis, RFQ-level
signals, regulation and leakage, magnitudes, five ranked signals). Report titled "Dealer Client Flow
as a Short-Horizon Trading Signal in U.S. Treasury Cash and Futures Markets Post-2018", finished by
about 18:10. Claude read it on screen. The numbers below are as the report states them; none has been
source-checked yet, and several 2025-2026 working papers and the regulatory items need a check
before they are relied on.

## What the report says

1. **Client flow is informative, but most direct evidence is pre-2018 or from other markets.** There is
   no public paper on US Treasury dealer-to-client RFQ logs. Client-level toxicity evidence comes from
   UK gilts (ZEN, 2011-2017), Bunds (MiFID II, to 2025) and corporate credit. FINRA Treasury TRACE
   hides buy-side identities.
   - Brandt and Kavajecz (2004, JF; GovPX 1992-1999): interdealer order flow explains up to 26% of
     daily yield changes on non-announcement days. A 1 SD buying imbalance lowers yields by more than
     2.5 bp and does not reverse.
   - Menkveld, Sarkar and van der Wel (working paper; CBOT 30-year futures audit trail, pre-2018): in
     the 15 minutes after 08:30, customer flow explains about 24% of rate variance (R² about 36%).
     Intermediaries who saw customer identities profited by trading with informed customers.
2. **Who is informed, and over what horizon.**
   - Czech, Huang, Lou and Wang (2021, JFE; gilts 2011-2017): hedge funds predict 1-5 day returns
     (about 1.3 bp at one day, 2.9 bp at five days, up to 3.5 bp on inflation and labour release days),
     fully reversing within one to two months.
   - Real-money funds: no next-day alpha, but persistent 1-12 month moves.
   - Insurers, pensions and non-dealer banks: uninformed.
   - Kondor and Pintér (2022, JF): clients who trade with more dealers on a day are more informed.
   - Pintér, Wang and Zou (2024, RFS; adds a MiFID II 2018-2020 sample): within one client, larger
     trades pay more (about 0.33 bp for sophisticated clients versus 0.21 bp for others, doubling in
     March 2020).
   - Kerssenfischer, Lucke and Scherrieble (2026 working paper; Bunds 2008-2025): hedge funds and
     official accounts carry the highest permanent impact.
   - A JPMorgan Chase Institute study (2022) of one dealer's TIPS client book finds aggressive-buyer
     flow predicts breakevens out of sample only in high volatility (2020-2021).
3. **Aggregate dealer inventory (public FR 2004).** Fleming, Nguyen and Rosenberg (2024, NY Fed SR 299;
   1990-2020):
   - Issuance-driven inventory changes predict next-week returns (+0.54, +2.57 and +4.85 bp per USD 1
     billion in 2y, 5y and 10y).
   - The non-issuance part ("other factors") has no predictive power (t 0.48-0.65).
   - Fleming, Liu and Nguyen (2026, NY Fed SR 1188): the intraday auction-cycle concession averaged
     0.68-1.19 bp and fell by about 0.75 bp (more than half) from 2007-14 to 2015-24.
4. **Basis and balance-sheet constraints.**
   - Hazelkorn, Moskowitz and Vasudevan (2023, JF; equity index futures): the basis carries liquidity
     demand and predicts returns.
   - Duffie et al. (2023, NY Fed SR 1070): illiquidity rises non-linearly when dealer balance-sheet
     use goes from 40% to 80%.
   - CFTC TFF positioning arrives with a three-day lag and is dominated by the basis trade (leveraged
     shorts about USD 0.9-1.0 trillion in 2023-24). Read alone it is a poor directional signal.
5. **RFQ-level signals** (corporate credit, FX and CDS evidence only):
   - Querying more dealers raises the winner's curse.
   - A "covered/traded-away" one-way RFQ tells the losing dealer that the winner will hedge in futures
     within seconds to minutes.
   - A "passed/did not trade" RFQ is ambiguous unless same-side passes cluster across accounts.
   - Skewing quotes on inventory leaks the dealer's position to "skew sniffers".
6. **Regulation (the report's reading; not legal advice and not checked).**
   - Under the Volcker Rule, cash Treasuries are exempt from the proprietary-trading ban but Treasury
     futures are not. A bank's futures trading must sit inside the market-making exemption (RENTD
     limits) or the risk-mitigating hedging exemption.
   - FINRA 5270/5320, SEC information-barrier duties, CME Rule 526 and the 2025 TMPG and FMSB
     pre-hedging codes bar trading ahead of client orders.
   - Lawful uses are aggregated and anonymised flow for internalisation, quote skewing, axes, market
     colour and disclosed risk-mitigating pre-hedging.
7. **Five ranked signals.**
   1. Month-end and 60/40 threshold rebalancing pacing. Uses Harvey, Mazzoleni and Melone (2025:
      next-day 10y futures +2 to +4 bp per 1 SD signal, |t| about 2.8-3.1, daily R² 0.7-1.2%) and
      Hartley and Schwarz (2019: last five days of the month +15/+22/+33 bp in FV/TY/US, Sharpe about
      1.0). Adds the desk's aggregated real-money completion ratio.
   2. Client-segmented adverse-selection score and hit-ratio surprise. An execution and hedge-ratio
      tool, aiming at 0.3-0.7 bp of avoided adverse selection in normal markets.
   3. A basis, repo and dealer-capacity stress composite. Uses the desk's daily client cash-plus-futures
      package flow, CTD specialness, VaR use, FR 2004 and CFTC TFF.
   4. Post-08:30 and 14:00 completed-client-flow OFI combined with public CME/BrokerTec OFI and
      book-depth conditioning.
   5. Auction flow conditioned on the public primary-dealer takedown surprise and FR 2004 capacity.

## What Claude takes from it

- **The public-data versions are already tested and dead here.** Month-end is EOM-1 (our one admitted
  sleeve). The 60/40 rebalancing rule is REB-1, THR-1 and THR-2, all rejected (REB-1 H1 dev t 0.63).
  Auctions are AUC-1 (rejected; the report's own source says the concession halved after 2014).
  Post-08:30 order flow imbalance is OFI-1b (closed). Raw FR 2004 inventory has no next-week power
  outside the issuance part. The report therefore adds no new public-data lead; it confirms our
  results.
- **What is new needs the desk's own data.** Signals 2-4 depend on the desk's completed client fills,
  hit ratios and package flow. The literature says hedge-fund and official flow is the informed part
  (1-5 day horizon, about 1-3 bp), and real-money flow predicts slowly. A desk-flow study would be a
  conditioning and execution tool (when to internalise, when to hedge, how to skew) more than a
  standalone directional sleeve. This bears on the owner's open question about desk data. Any such
  study would stay in a local private folder, use only completed and aggregated trades, and publish
  nothing but method and aggregate results.
- **Compliance point to raise with the owner (not legal advice).** The report says a bank's Treasury
  futures trading must fit the Volcker market-making or hedging exemption, and that client-flow
  signals must not use pending client orders. If the desk is part of a banking entity, this frames
  what the book is allowed to be. The owner's compliance function, not this project, decides it.
- **Source check needed** (Grok): Harvey-Mazzoleni-Melone 2025, Hartley-Schwarz 2019, Fleming-Liu-
  Nguyen 2026 (SR 1188), Fleming-Nguyen-Rosenberg 2024 (SR 299), the JPMorgan Chase Institute TIPS
  study, Kerssenfischer et al. 2026, arXiv 2506.18147, 2508.20225, 2604.20406 and 2608.02002, and the
  Volcker statement that Treasury futures fall outside the government-obligations exemption.

## Source check (Grok, 2026-12-07)

Grok 4.7 (xhigh) opened the ten items; full notes in `grok_check/dr42_check.md` and URLs in
`grok_check/dr42_sources.md`. Every paper exists; none was invented. Nine items are PARTLY right, one
(JPMorgan Chase Institute TIPS study) and the four arXiv IDs are VERIFIED. Corrections that matter:

- Harvey, Mazzoleni and Melone (NBER w33554): +2 bp (calendar) and +4 bp (threshold) next-day 10-year
  futures per 1 SD are right, but the regression is equity minus bond; the "|t| 2.8-3.1" quoted for
  bonds is not in the paper. Front-running book Sharpe above 1 over 1997-2023, gross.
- Hartley and Schwarz (2019): +15/+22/+33 bp a month in 5-, 10- and 30-year futures over the last
  five days are right (Table 8), but not stated net of costs; "Sharpe about 1" is the cash strategy
  (10-year five-day Sharpe 0.84). This also checks the DR#43 end-of-month numbers.
- Fleming, Nguyen and Rosenberg (SR 299, rev. 2024): next-week issuance-driven inventory coefficient is
  3.23 bp per USD 1 billion on the 10-year (not 4.853); non-issuance flow is predictive the same week,
  not the next.
- Fleming, Liu and Nguyen (SR 1188): six-hour auction pressure about 0.7-1.2 bp, less than half after
  2014 (the quoted 0.68/1.19 and "0.75 bp drop" are not in the text).
- Czech et al. (2021): hedge-fund 1.28 bp (one day) and 2.88 bp (five days) right; mutual-fund horizon
  is one to two months (not 1-12), with no reversal over the next year.
- Menkveld, Sarkar and van der Wel: 24% is the share of explained variance after 08:30 announcements
  (1994-1997), not of total variance.
- Volcker: the government-obligations exemption does not cover Treasury futures; market making and
  hedging are the routes the agencies name, but underwriting and other permissions remain.

None of these corrections changes Claude's conclusion above: every public-data version is already
tested here, and new value would need the desk's own flow, which is not available.
