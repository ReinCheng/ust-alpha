# What hedge-fund pods trade in US rates (round 6 synthesis)

Written by Claude from round 6 of the idea hunt (2026-11-29). Codex, Grok, Gemini and Claude received
the same brief word for word (`research/briefs/idea_hunt_r6_pods.md`; Grok ran it in two halves
because of its 300-second headless deadline). Every object below cites a public source whose quote
Claude checked. The objects are in `research/ideas/raw/*_r6.jsonl`, the checks in
`research/ideas/verification/`, and the table view is `notebooks/04_pod_strategies.ipynb`. Ids in
brackets point to those objects.

Round 6 in numbers: 207 objects submitted, **177 verified** (Claude 25/25, Codex 62/62, Grok 54/55
with one robot-blocked page left unverifiable, Gemini 36/65 after retracting 28 links that did not
exist). Right first time: Claude 1.000, Codex 0.984, Grok 0.982, Gemini 0.508. By attribution: about
46% inferred from aggregate data, 33% documented (firm, regulator or filing), 15% named-firm press,
6% hearsay.

## 1. Bottom line
1. **Pods trade mostly relative value, not direction.** Fed Form PF work splits hedge funds' $2.4tn of
   long Treasury exposure (Sep 2025) into basis $830bn, maturity-matched RV (on/off-the-run, TIPS)
   $395bn, steepener-like $375bn, swap-spread arbitrage $305bn, unencumbered cash $245bn,
   flattener-like $175bn and long-only uses $70bn [CL-102, CL-106, GM-401, GK-519]. The 50 largest
   funds hold about 90%, and the top 10 hold 61% of hedge funds' sovereign exposure [GK-563].
2. **The basis is the core book**, run at scale by named teams at Citadel, Millennium and
   ExodusPoint, with Capula, Symmetry, Balyasny, Kedalion and Tudor also named. Leverage is often
   reported as about 50x, financed by zero-haircut repo that banks give mainly to the biggest
   platforms [CX-401, CX-402, GK-511, CL-111, CL-114]. Size estimates differ widely: $350bn-$1.5tn
   by method. Fed Sep 2025 $830bn, BIS Q2 2025 $1.06tn of matched shorts, Morgan Stanley about $1tn
   in mid-2026 after a fall of more than $200bn [GK-507, GK-512, CX-452].
3. **The 2024-26 growth trade was swap spreads.** Hedge funds held cash Treasuries and paid fixed
   on swaps, betting that eSLR relief would let banks absorb Treasuries. The book rose from $281bn
   to a $631bn upper bound (BIS) or $305bn (Fed). In April 2025 about $60bn was unwound and a further
   $40bn in May, adding about 30bp to long yields, and the book was rebuilt within months
   [CL-103, CL-104, GK-514, GK-515, CX-422].
4. **How the book is run matters as much as the trade.** Millennium is reported to halve a team's
   risk at about a 5% drawdown and close it at about 7.5%. Citadel and Balyasny are reported to be
   less mechanical. Gross leverage is about 5.7x at Citadel and 6.7x at Millennium. Risk is set
   centrally and aggregated across teams [CL-108, GK-581, GK-582, CX-444]. Regulators (BoE) say this
   makes pods cut the same trades at the same time [CL-110, GM-411].
5. **For us the alpha is mostly in the footprints**: when the crowd is forced to buy or sell, and
   whether that flow is visible in data we have or will buy (section 4).

## 2. Who does what (public evidence only)
| firm | what the sources tie to it | strength | ids |
|---|---|---|---|
| Citadel (incl. Global Fixed Income) | basis team (named); swaps, sovereign bonds, inflation, macro RV (own site); 5.7x gross; Griffin: left the "storage" (carry) business after 2008 | reported / documented | CX-401, CX-405, GK-582, GK-583 |
| Millennium | basis team (named), ~$1.5bn team P&L in 2020; FI pods across rates, macro, mortgages; 5% / 7.5% drawdown rule; 6.7x gross | reported | CX-401, CX-403, GK-581, GM-432 |
| ExodusPoint | basis team (named), pivoted to fixed income | reported | CX-401, GK-511, GK-512, CL-120 |
| Capula | basis (named); fixed-income RV with crisis-alpha sleeve; pension report: government bonds, swaps, bond futures | reported / documented | CX-402, GM-427, GK-512 |
| Symmetry, Kedalion, Tudor, Balyasny, LMR | named as large basis participants (2023 Bloomberg); LMR: G10 government bond, MBS and muni RV; Balyasny: central-bank policy specialists, firm-level risk aggregation | reported / documented | CX-402, CX-403, CX-410, CX-444, CL-120 |
| Brevan Howard | US curve and inflation sleeves, rates vol and swap-spread gains offsetting directional losses (shareholder reports); CMS curve-cap fund; shut a $379m long-vol fund | documented | CX-413, CX-414, GM-444, GK-577 |
| Verition | three-person pod: US swaps and Treasury curves, cross-currency basis, US STIR | documented (profile) | CX-412, CX-456 |
| Garda, Bracebridge, Ardea | developed-market sovereign RV, cash vs futures vs swaps | documented | CX-404, CX-461, GM-426, GM-459 |
| Walleye | rates market making and vol trading | documented | CX-408, GM-428 |
| Marshall Wace (UCITS) | semi-annual report snapshot (31 Mar 2026): 988 short 5y and 241 short 10y Treasury futures, some SR3 | documented | CX-449 |
| Rokos, Alphadyne, Element, Haidar, Caxton | directional macro episodes: Rokos -15.3% in March 2023 (front-end squeeze); Alphadyne ~$1.5bn loss on higher-rate bets in 2021; Element -7% in the Feb 2021 steepening; Haidar's short-bond reversal; Caxton steepener gains in Oct 2023 | reported | CX-415..CX-418, CX-416, CX-441 |
| Point72, Jain Global, Schonfeld, Squarepoint, Eisler | mandates only (global macro, rates and macro, systematic macro); Eisler April 2025 stop-out | documented / reported | CX-406, CX-409, CX-411, CX-443, CX-458, GM-433, GM-434 |
| LTCM (history) | old-vs-new long bond, $16m per bp of swap spread; 1998: on-the-runs richened, swap spreads widened, haircuts rose | documented | CX-419, CX-420, CL-121 |

No public source gives a named firm's DV01, Sharpe or holding period by trade. For curve, fly, STIR
and vol books the firm names come from mandates and dated loss reports, not position data (Gaps
sections of all four answers).

## 3. Dated episodes (the playbook)
| when | what happened | ids |
|---|---|---|
| Aug-Sep 1998 | LTCM: flight to on-the-runs, swap spreads wider, haircuts up; every RV leg lost together | CX-419, CL-121 |
| Mar 2020 | basis unwind: ~$173bn of hedge-fund cash sales, basis jumped ~100bp, margin spiral; Fed purchases ended it; basis teams recovered within the month | GK-503, GK-513, GM-406, GM-410, CX-403 |
| Feb 2021 | bond selloff and steepening; Element -7%, Alphadyne higher-rate bets later lost ~$1.5bn | CX-417, CX-418 |
| Sep 2022 | UK LDI: forced gilt sales at ~10% discount, gilt-futures depth took until Feb 2023 to heal | GK-571..GK-574, CX-432 |
| Mar 2023 | SVB: front-end short squeeze; Rokos -15.3% in 17 days, cut risk | CX-415 |
| Apr 2025 | tariffs: swap-spread unwind ($60bn, then $40bn), long yields +30bp; basis did NOT unwind because repo held (NY Fed); Eisler and Tudor stop-outs | CL-103, GK-513, GK-515, CX-443, CX-451 |
| Mar 2026 | Iran war, $120 oil: hedge funds stopped out of steepeners, swap spreads and short vol at once | CL-107 |
| 2026 | basis shrinks >$200bn to ~$1tn as banks take the other side; clearing mandate (cash Dec 2026, repo Jun 2027) and CME-FICC cross-margining | GK-512, CX-429, CL-114, CL-115, GM-422 |

## 4. Footprints we can observe
| pod book | public footprint | when it is available |
|---|---|---|
| basis | CFTC TFF leveraged shorts (overstate the basis) and legacy-COT top-8 concentration; CME OI migration in the 10 days before first notice; implied repo minus SOFR; CME margin advisories; OFR cleared-repo and Form PF aggregates | weekly (Fri 15:30 ET); daily; quarterly with 6-9 month lag |
| swap spreads | 10y and 30y SOFR swap spread (the BIS size estimate moves with it); invoice spreads; eSLR releases | daily; event times |
| on/off-the-run, TIPS | on/off and TIPS-nominal spreads; off-the-run and TIPS bid-ask in stress | daily (needs cash data) |
| curve books | curve shocks with MOVE spikes; CFTC tenor mix | daily, weekly |
| STIR | SR3 positioning (record leveraged short, June 2026), meeting-date ZQ OI, SOFR option skew; quarter-end SOFR vs SRF rate | weekly, daily |
| funding | overnight-repo share, year-end de-grossing (19 of the top 20 repo borrowers cut in Q4 2024), SOFR above the SRF rate | quarterly, daily |
| auctions | Treasury investor-class allotments (investment funds ~50% of coupons by 2025) | monthly, after the auction |
| data hygiene | TIC misses ~$1.4tn of Cayman basis holdings: TIC "foreign" flows include pods | monthly |

Two traps every researcher flagged: (a) net CFTC shorts are not a bearish view (most are basis);
(b) repo haircuts stayed stable even in stress, so futures margin and overnight repo rates, not
haircuts, are the stress gauges [CL-118, GK-506, CX-427, CX-428].

## 5. What to test, and when
Testable now on our CME 1-second futures (2025-08..2026-11) plus free data. All are exploratory:
the sample is short and we have already studied it.
1. CME margin increases as a basis kill switch: calendar spread and outright move 1-5 days after
   each advisory [CL-123].
2. Roll-window basis stress: 10 sessions before first notice, gated by a rich SOFR fix [GK-509, CL-101].
3. Crowded-trade stop cascade: 2s10s flattening shock + MOVE jump + CFTC curve positioning, with
   continuation over 1-3 sessions [CL-107, CL-108, CX-409, GM-411].
4. Liquidation signature: a continuous futures tape with collapsing depth, then a next-session fade
   [GK-573, CL-110, GM-410].
5. Quarter-end SOFR spike fade, and SRF full-allotment (11 Dec 2025) as a regime break [GK-551, GK-556].
6. CFTC top-8 concentration as a crowding gauge for the roll [CL-113, GK-511].
7. Event-day option flow (CPI, FOMC, NFP) and futures variance [GK-567].
8. Investment-fund auction allotments after publication [CL-112, CX-440].

After the Databento purchase (SR1/SR3/ZQ, longer futures history), STIR positioning extremes
[CL-119, GK-580], meeting-date jumps [GM-457], and the 2020 and 2023 replays [GK-503, CX-415] also
become testable. Cash-bond, repo and swap data (not in the Databento plan) are needed for the basis
itself, swap spreads, on/off-the-run and TIPS RV [CL-101, CL-103, CL-106, CL-124]. We will not get
those cheaply, so the futures-only footprints come first.

## 6. Caveats
- Attribution is mostly second-hand. Of the verified objects, about half are inferred from
  aggregate data or documented by regulators without naming a firm; named-firm claims are press
  reports or hearsay.
- One-off episodes dominate (2020, 2025). Treat these as event playbooks and risk overlays unless a
  test with many events supports them.
- Size estimates disagree by method and date; quote the source and date, never a single number.
