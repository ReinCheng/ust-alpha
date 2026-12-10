# Gemini app Deep Research (unverified)

Names: "Gemini" here is the Gemini desktop app (Deep Research). The Antigravity CLI (studies and
audits, also on a Gemini model) is a different tool with its own quota and is never meant here.

Reports written by Gemini Deep Research (Gemini desktop app, Neon High) at Claude's request. The full
reports stay in the Gemini app; only headlines are noted here. **Every claim is unverified** until a
study or a citation check confirms it; Gemini has invented citations before (`research/ideas`).

## 2026-12-01 · "Intraday Return Predictability in CME U.S. Treasury Futures" (report #1)

Headlines (as read from the report's summary):
- A net Sharpe of 2-3 at a very low execution cost is plausible only as a multi-sleeve intraday book
  built on high-breadth microstructure signals (5-15 minute holds), plus scheduled-flow sleeves; no
  single calendar anomaly documented after 2010 delivers it alone. Classic multi-day anomalies (the
  auction cycle, unconditional close momentum) shrank by more than half after 2010.
- Crossing a half-spread in an outright Treasury future costs about 0.09-0.13 bp of yield in the
  late-2026 rate environment, so a very low realized cost requires mostly passive fills.
- Strongest leads: (1) multi-level order-flow imbalance and cross-tenor book signals at 5-15 minutes;
  (2) the "dual close": the 14:59:30-15:00:00 futures settlement window versus the 16:00 cash index
  close (Bloomberg moved its index strikes to 16:00 on 2021-01-14), conditioned on the day's
  direction and options-dealer gamma; (3) scheduled flows: the auction cycle, month-end index
  extensions with 60/40 rebalancing, quarterly refunding announcements; (4) cross-asset: overnight
  Bund/Gilt spillovers, ECB information shocks, the stock-bond correlation regime.
- Reported dead ends after 2010: naive intraday curve and butterfly mean reversion, London-fix drift,
  minute-level crude-oil lead-lag.
- Papers named (to check): Hu, Jin and Pan (2025) stock-bond correlation regimes; Kurov, Sancetta,
  Strasser and Wolfe (2016/2019) pre-release drift; Jiao and Tse (2018); Harvey, Mazzoleni and Melone
  (2025) 60/40 rebalancing flows; Kim and Ochoa (2021) foreign yield spillovers; Dobrev and
  Schaumburg (2015, 2026) cross-market latency.

Our own results so far agree on the first point: once-a-day or once-a-month calendar trades
(EOM-1, FOMC-1, SEAS-1) are too slow for the target, and SEAS-1 found the close effect concentrated
in the settlement minutes.

## 2026-12-01 · "US Treasury Futures Data Stack" (report #2)

A ranked table of free and paid sources (Databento CME futures and options since 2010-06; ALFRED
first-release macro vintages; economic-calendar APIs with consensus; Treasury FiscalData auctions;
CME volatility indexes; and more). Nothing in it changes our data plan; the consensus-forecast source
matters for a later surprise-based 08:30 design.

## All Deep Research runs (status 2026-12-02, morning)

| # | Gemini chat / report | Status | Where it is recorded |
|---|---|---|---|
| 1 | "Intraday Return Predictability in CME U.S. Treasury Futures" | done | this README (headlines); `alpha_ideas_2026-12-01.md` (ranked rules, some items only partly legible); Grok's check `verified_leads_2026-12-01.md` |
| 2 | "US Treasury Futures Data Stack" | done | this README (headline) |
| 3 | "Treasury Futures Order-Flow Research" (OFI-1 literature) | done | `orderflow_rules_2026-12-01.md` (20 rules + Claude's reading) |
| 4 | "Quantitative US Treasury Futures Strategies" (large per-trade edges: post-release drift, auctions, FOMC/refunding, month-end, weekly, passive execution) | done 12:52 | `rules_ranked_2026-12-01.md` (25 ranked rules + Claude's reading) |
| 5 | "CME Treasury Futures Passive Execution" (queue position, fill probability, adverse selection) | done 18:09 | `passive_execution_2026-12-01.md` (34 findings, 5 desk rules + Claude's reading) |
| 6 | "US Treasury Return Predictability Catalogue" (successes and failures, for the textbook) | done 18:22 | `catalogue_2026-12-01.md` (60 effects, 19 survive after 2015 + Claude's reading) |
| 7 | "Treasury Futures Month-End Strategies" (EOM-2 design; restarted 2026-12-02 with a narrower plan) | plan read and started 2026-12-02 10:48; report done 12:11 | `month_end_2026-12-02.md` (21 findings, 5 rules + Claude's reading: index snap moved to 16:00, T-2 lockout) |
| 8 | "CME Treasury Futures Calendar Roll" (quarterly roll: mechanics, price effects, spread fair value, 10 testable rules) | plan read and started 2026-12-02 00:21; report done 00:27 | `roll_2026-12-02.md` (15 facts and effects, 10 rules + Claude's reading) |
| 9 | "FOMC Intraday Treasury Futures Dynamics" (statement, press conference, minutes, SEP, speeches; restarted 2026-12-02) | plan read and started 2026-12-02 10:48; report done 12:12 | `fomc_2026-12-02.md` (19 findings, 5 rules + Claude's reading: agrees with FOMC-1; May 2026 format change) |
| 10 | "US STIR Futures" (SOFR and fed funds futures around data releases, lead over ZT; 10 rules) | done 2026-12-02 01:16; plan started before Claude reviewed it | `stir_2026-12-02.md` (18 facts, 10 rules + Claude's reading) |
| 11 | "Systematic Rates Signal Combination" (turning many small signals into one book: combination methods, positions with costs, combined Sharpe, decay and retirement, practitioner lessons, a recipe for a fixed DV01 budget) | plan read and started 2026-12-02 05:40; report done 06:16 | `combination_2026-12-02.md` (35 findings incl. an 8-step recipe + Claude's reading) |
| 12 | "Rates Futures Intraday Signal Breadth" (30+ weakly correlated signal families for Treasury and STIR futures, ranked) | plan read and started 2026-12-02 10:04; report done 10:40; compact list 12:11 | `breadth_2026-12-02.md` (48 findings, ranked top 10 + Claude's reading: next STIR-1 funding basis, attention conditioner, options) |
| 13 | "SOFR-EFFR Basis Trading Research" (SOFR versus fed funds basis: drivers, post-2022 evidence, SR1/SR3-ZQ spread construction, data, failures, 10 ranked rules; for STIR-1) | sent 2026-12-02 15:13; plan read and started 17:35; report read 2026-12-03 | `stir_basis_2026-12-02.md` (29 findings, 10 ranked rules + Claude's reading: no published SR1-ZQ backtest; STIR-1 becomes the SR1-ZQ funding basis) |
| 14 | "Treasury Futures Macro Attention Effects" (pre-release attention and the reaction to 08:30 releases: Kroner FEDS 2025-022, real-time attention proxies since 2010, post-2015/2022 evidence in futures, failures, 10 rules; for ATT-1) | sent 2026-12-03 07:05; plan read and started 07:12; report read 08:50 | `attention_2026-12-03.md` (13 findings, 10 rules + Claude's reading: intraday amplification robust, multi-day reversal contested; ATT-1 around rules 7-8 with volume and option-vol attention, BLS releases only) |
| 15 | "Treasury options information for futures" (option-implied skew, risk reversals, variance risk premium, event variance and IV regimes as predictors of Treasury futures; for VOL-1) | sent 2026-12-03 13:45; plan read and started 13:52; report read 14:40 | `options_2026-12-03.md` (8 findings, 10 rules + Claude's reading: monthly option-implied yield skewness (Bauer-Chernov JF 2024) is the best futures candidate; variance premium useless at one month) |
| 16 | "Combining US Treasury Futures Signals" (combining weak signals on mismatched calendars: 1/N, equal risk, shrinkage, MVO; sparse-event covariance; realistic Sharpe gain; netting; deflated Sharpe/PBO; fundamental law and breadth for Sharpe 2-3; worked recipe; for COMBO-1) | sent 2026-12-03 15:05; plan amended (breadth, worked recipe, numbered list) and started 15:12; report read 2026-12-03 | `combining_2026-12-03.md` (ERC on shrunk correlations, 10-step procedure, breadth limits + Claude's reading for COMBO-1) |
| 17 | "CME Treasury Futures Relative Value" (multi-day DV01- or PCA-neutral curve and butterfly trades held 1-20 days: PCA residuals, fly z-scores vs the GSW curve, carry-adjusted flies, regime conditioning, auction-cycle and futures-specific effects; post-2015/2022 evidence; overlap with duration, month-end and FOMC; futures construction; plan amended: prefer at least 20 trades a year, pairwise correlations, running them as one book) | sent 2026-12-03 21:30; plan amended and started 21:50 | pending |

Only headlines and ranked lists are recorded: the report text is not machine-readable from the app, so
Claude asks for a numbered list in each chat and transcribes it.

## 2026-12-03 · "Multi-Day Relative Value in CME U.S. Treasury Futures" (report #17)

Summary in `rv_2026-12-03.md` (read 2026-12-05). Classic multi-day curve, fly and auction rules
decayed after 2015 in futures (practitioner replications; no peer-reviewed futures backtest); costs
of 0.4-0.5 bp per round trip on 2-3 leg structures need 1.5-3 bp dislocations. One lead: the 20-year
auction concession in ZB against ZN after 2020 (+17.7 bp, t 2.6, practitioner blog, unverified).

### 2026-12-05 · Deep Research #18: options on Treasury futures (pinning, dealer gamma, expiry)

Summary in `options_flows_2026-12-05.md` (read 2026-12-05). No Treasury study documents strike
pinning or dealer-gamma effects (all equity); listed OI is a small, unsigned slice of rate convexity
and settles physically; Monday-Thursday weeklies (no contrary instructions) are a natural control;
expiry days sit next to month end. OPX-1 kept as a low-prior L1 test; GAM-1 deprioritised.

Summary in `stir_2026-12-05.md` (read 2026-12-05). DR#19 on SOFR, SR3 and ZQ predictability 2018-2026:
no post-2022 SR3-only evidence; the long-STIR premium fails in inflation regimes; equity-drawdown
("Fed put") and post-FOMC drift results support EQS-1, CX-207 and PFD-1 with regime splits;
speech-tone result supports SPK-1; funding-calendar SR1/ZQ trades re-checked by scout round 4.

Summary in `fed_put_2026-12-05.md` (read 2026-12-05). DR#20 on the Fed put:
stock sell-offs predict unpriced cuts (Schmeling et al. JFE 2022) but only outside the ZLB and in
low-inflation regimes; inverted in 2022-2023. Top rule: ZLB- and inflation-gated drawdown long in
SR3 (EQS-1 design); pitfalls: ED-SR3 splice shift, overlapping-return over-rejection.

Summary in `fomc_minutes_sep_2026-12-05.md` (read 2026-12-05). DR#21 on FOMC minutes and SEP dots:
minutes carry little tradable information (CX-035 dropped); markets converge slowly toward fresh
dots (half-life ~2.8 quarters, R² 0.02) - CX-208 possible as an L1 with a survey-free surprise.

Summary in `orderflow_2026-12-05.md` (read 2026-12-05). DR#22 on order flow and liquidity provision:
no unconditional short-horizon flow edge after a tick (confirms OFI-1 PASS); edge is conditional on
dealer constraints (LIQ-1) and late-day hedging momentum (Baltussen et al. 2021, a candidate).

Summary in `fomc_surprise_ecb_2026-12-05.md` (read 2026-12-06). DR#23: FOMC-surprise predictability is not
tradable in real time (MPS-1 dropped); ECB information-shock spillovers to US yields are real but
fragile and faded after 2021 (ECB-1 low priority; EA-MPD is free).

Summary in `liquidity_flows_2026-12-06.md` (read 2026-12-06). DR#25 on liquidity and funding flows:
cash-plumbing effects (TGA, quarter-end, GSE float) show in repo rates, not in futures directions;
what survives in futures after 2019 is month-end and threshold rebalancing (Harvey, Mazzoleni and
Melone 2025: +4.1 bp next-day ZN per sd of portfolio drift), pre-refunding drift and refunding
duration surprises. Lead: a continuous threshold-rebalancing card for L0 batch 3.

Summary in `forced_flows_2026-12-06.md` (read 2026-12-06). DR#26 on forced, rule-driven flows on
known clocks: ten clock rules ranked; most are already tested here (EOM-1, THR-2, AUC, PRE-1,
ROLL-2, OPS-1). New high-N leads: leveraged long-bond ETF close on shock days (3:30-4:00 pm, UB/ZB)
and the weekly option expiry pin (2:30-3:00 pm, ZN). Numbers unverified.

Summary in `calendar_spreads_2026-12-06.md` (read 2026-12-06). DR#27 on CME Treasury calendar
spreads (owner's request): the spread is forward repo plus CTD tail plus delivery options plus the
price of absorbing asset managers' roll. ROLL-2/RREV-1 already covered the pre-FND roll rules.
Testable with held bars: all-quarter residual mean reversion, post-release spread fade, roll-day
execution window. Numbers unverified.

Summary in `orderflow_2026-12-07.md` (read 2026-12-07). DR#28 on order-book and order-flow signals
at 1-30 minutes: price-only one-minute rules have no edge (impact is permanent), sub-second signals
belong to HFT; candidates at 5-30 minutes need signed trades and depth (Databento `trades`/`mbp-10`,
history to 2019+), which we do not hold. Gross sizes are the report's estimates.

Summary in `daily_weekly_2026-12-07.md` (read 2026-12-07). DR#29 on daily-to-weekly predictors from
free data: our rejections match the post-2015 literature; ten ranked rules (pre-refunding day drift,
US-foreign 10-year spread reversion, front-end "Fed put", SOFR turn, conditional post-FOMC drift,
20-year auction curve, economic trend, swap-spread reversion, fund-outflow reversal, TIPS auction),
three upgrades of our survivors; the report's own Sharpe estimate for all of them is about 1.
- [ta_rates_2026-12-07.md](ta_rates_2026-12-07.md) — DR#30: technical analysis in Treasury futures (null confirmed; tick wall; mechanism-driven intraday rules ranked; desks use TA for risk, not signals)
- [gamma_2026-12-07.md](gamma_2026-12-07.md) — DR#32: option dealer gamma and intraday Treasury futures (no direct evidence; no public data signs dealer gamma; repeats DR#18's finding; nothing registered). DR#31 (book capacity) stalled at 'creating visuals' for over 3 hours; not saved.
- [book_construction_2026-12-07.md](book_construction_2026-12-07.md) — DR#33: can thin US-rates sleeves reach Sharpe 2-3 (no: about 1.4-1.8 at best without going beyond US calendar events; live decay to 0.2-0.45; correlation ceiling; capacity not binding at USD 5k/day; size by conditional instrument vol with active-day DV01 caps; netting is the main execution lever)
- [g10_2026-12-07.md](g10_2026-12-07.md) — DR#34: G10 government bond futures as breadth (duration-neutral cross-country carry and non-US trend are the best post-2010 net evidence, about 0.3-0.5 Sharpe each, near-zero correlation with US calendar sleeves; five such sleeves add only 0.1-0.2 to the book; foreign month-end and central-bank days duplicate US risk; Databento Eurex history starts 2025, Tick Data sells long histories; sleeves 1-3 need daily data only)
- [rates_strategies_2026-12-07.md](rates_strategies_2026-12-07.md) — DR#35: post-2010 US rates families with net Sharpe >= 1.5 (only HFT market making, Treasury options volatility risk premium, and balance-sheet RV; for an exchange-only desk the report ranks Treasury options VRP first at an estimated 1.5-2.0 net, then STIR options/funding RV, ICS flies and rolls, Eris swap spreads, pre-refunding; its 2.0-2.4 book figure assumes existing sleeves at 1.20; Claude: options VRP is the one new family)
- [option_vrp_2026-12-07.md](option_vrp_2026-12-07.md) — DR#36: Treasury option volatility selling (payoff dominates: delta-hedged variance 2.97 gross vs ATM straddle +0.29 on 10-year, 2006-2020; jump premium about twice as large in OTM strangles; one-month tenor, daily hedge near 14:00 CT, 5-delta wings over stops; no net post-2020 evidence; Claude: VRP-1 H1 becomes a hedged 20-delta strangle, ATM straddle and condor secondaries; Grok check grok_dr36/: claims partly supported, Heston-Todorov straddle hedging unstated, Choi et al. hedged ATM straddle Sharpe about 1.05 to 2012)
- [option_implied_futures_2026-12-07.md](option_implied_futures_2026-12-07.md) — DR#38: option-implied information for futures-only trading (implied vol is for sizing, not direction; rates VRP stays inside options; skew weak after 2010; five constructions, two overlap rejected VOL-1/TAIL-1; MPU as an FOMC-1 conditioner is the usable idea)
- [sofr_vrp_2026-12-07.md](sofr_vrp_2026-12-07.md) — DR#37: SOFR and Eurodollar option VRP (no net post-2010 evidence; only direct trade evidence is Bauer-Lakdawala-Mueller's one-day FOMC Eurodollar straddle, gross Sharpe 1.6-2.1, about 0.9 net on quarter-tick contracts by Gemini's arithmetic; break-even 6-12 normal vol bp for monthly hedged straddles, nothing at the ZLB; most volume on the floor (58-65%); splice rules; three proposed rules; Claude: VRP-2 starts with the FOMC one-day straddle after the STIR chain and SOFR spread measurement)
- [intraday_edges_2026-12-07.md](intraday_edges_2026-12-07.md) — DR#39: post-2020 intraday edges (index close moved to 16:00 in 2021 lifts month-end close flow; Mon-Thu weekly options stop at 15:00; listed ICS implied-in matching; SOFR repo stress; no credible STIR-to-belly lead beyond one minute; no net-of-cost intraday CNN evidence; correlation ceiling and netting for weak signals; 8 rules; Claude: agrees with batch 11 results, disagrees on ICS cost against desk legging, rule 7 SR1-ZQ month-end is the new lead after the STIR strip, several 2026 citations need a source check)
- [stir_rules_2026-12-07.md](stir_rules_2026-12-07.md) — DR#41: one-day to one-month rules on SR3/SR1/ZQ (no post-2018 net Sharpe anywhere; trend survives on large-tick futures, Kurth et al. 2026; Sihvonen asymmetric one-month momentum strongest at 1-2 years; Bauer-Swanson too small per meeting; post-FOMC hike drift reversed after GFC; equity-drawdown premium failed 2022-23 without a gate; SR3 one-tick round trip 0.37-0.62 bp, pro-rata matching; Claude: test ungated two-sided trend and Sihvonen asymmetry on Eurodollar packs 2010-2018)
- [client_flow_2026-12-07.md](client_flow_2026-12-07.md) — DR#42: dealer client flow as a Treasury signal (informed flow is hedge funds and official accounts, 1-5 day horizon, about 1-3 bp, evidence mostly gilts/Bunds/pre-2018; no public paper on UST RFQ logs; issuance-driven FR 2004 inventory predicts next week, the rest does not; auction concession halved after 2014; Volcker: bank Treasury futures trading must fit market-making or hedging exemptions (report's reading); Claude: every public-data version already tested here (EOM-1, REB-1/THR, AUC-1, OFI-1b), new value needs the desk's own completed flow, mainly for execution and conditioning; source check pending)
- [calendar_roll_2026-12-07.md](calendar_roll_2026-12-07.md) — DR#43: Treasury futures calendar spreads and implied repo after 2018 (no unconditional roll drift post-2018; IRR-SOFR OIS 0-15 bp and not predictive; non-member one-tick spread round trip 3.8-8.1 bp of IRR, so only 10-15 bp dislocations pay; CTD-switch wedge, forward-IRR reversion and early-delivery rules need cash CTD/repo data we do not hold; crowding stress score too few events, kept as a book risk overlay idea; EOM futures evidence matches EOM-1; auction gains are month-end overlap; source check pending)
- [curve_sleeves_2026-12-07.md](curve_sleeves_2026-12-07.md) — DR#44: post-2018 evidence for slower curve, fly and STIR futures signals (no audited net post-2018 futures Sharpe for any; best US support: QRA supply drift, gated quarter-end repo, equity-drawdown front-end errors; decayed: auction cycle, raw TFF, CP regressions, swap Vasicek RV; five ranked rules; Claude: rules 1, 3 and 5 overlap batches 15-16, new L0 cards FLYPCA-1, EQDD-1, FOMCDRIFT-1, PRETRA-1; source check pending)
- [cash_rv_2026-12-07.md](cash_rv_2026-12-07.md) — DR#45: cash RV from one daily close (survives: futures-anchored trades, T-bill dislocations vs SOFR futures, long-only cheap 1st-5th off-the-run residuals with minute-aligned futures hedges, TIPS breakeven; fails: OTR vs 1st off-the-run, 1-20 day basis carry, seasoned bonds, STRIPS; traps: close-time mismatch, specials, post-2018 structure; Claude: matches batches 18-18c, CRES-1 closed; its basis-carry verdict assumes a cost ten times desk-v1, so long-basis carry is a batch 19 card; rules 1, 6, 7, 8 next; source check pending)
- [impasse_ideas_2026-12-10.md](impasse_ideas_2026-12-10.md) — impasse question (2026-12-10): diagnosis (multiple testing, autocorrelated states shrink N_eff, argmax cell selection loses to empirical-Bayes shrinkage, single-path walk-forward, cash turnover); 12 directions (basis, threshold rebalancing, roll, STIR turns/kinks, SR3 convexity, FOMC/Chair shock signs, overnight reversal, EDGAR rate-locks, buybacks, Fed-speak alignment, variance risk premium, MBS regime); ceiling 1.2-1.6 futures-only, 1.5-1.9 with basis; Claude: 5 already tested here, buybacks blocked by the OPS-1 holdout, 6 new candidates; source check pending
