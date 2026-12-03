# The SOFR-EFFR funding basis in CME futures (Gemini Deep Research #13, unverified)

Source: Gemini Deep Research "SOFR-Fed Funds Basis Research" (Gemini app, Neon High; sent
2026-12-02 15:13, plan read and started 17:35), full report "The SOFR-Fed Funds Funding Basis:
Structural Drivers, Empirical Seasonality, and Execution Architecture", transcribed by Claude from the
report panel on 2026-12-03. **All numbers, dates and citations are Gemini's and unverified.** Many
cited works are dated 2025-2026 and could not be checked here; Gemini has invented citations before.
Notation: bp = basis point of rate; SR1 = one-month SOFR futures, SR3 = three-month SOFR, ZQ = 30-day
Fed funds, ZT = 2-year note futures; RRP = the Fed's overnight reverse repo facility; SRF = standing
repo facility; RMP = reserve management purchases; IORB = interest on reserve balances.

## Findings

### Why SOFR and EFFR differ
1. Two overnight markets in one corridor (as of 2026-12-02: target 3.75-4.00%, RRP 3.75%, IORB
   3.90%, SRF 4.00%). EFFR is about USD 80-110 billion a day of unsecured lending, mostly Federal
   Home Loan Banks lending to foreign bank branches that park the cash at IORB. SOFR is about USD
   3.0-3.3 trillion a day of tri-party, GCF and FICC DVP repo; it absorbs Treasury General Account
   (TGA) swings, tax drains, issuance and quarter-end balance-sheet compression directly.
2. EFFR is insulated from collateral supply and drifts up only when sustained repo richness pulls
   Home Loan Bank cash out of fed funds, with a lag. So short collateral and balance-sheet shocks hit
   SOFR immediately and leave EFFR almost unchanged: the basis is mostly a SOFR story.
3. Quarter-end spikes come from non-US banks that report quarter-end snapshots (US and UK banks use
   averages) and cut repo on reporting dates (Kloks, Mattille and Ranaldo 2024; Correa, Du and Liao
   2025). FICC sponsored repo clears at higher rates than tri-party, so a larger cleared share lifts
   the SOFR median ("composition effect", about 2 bp at the December 2024 quarter end; Bostrom et al.
   2025).
4. Two rule changes pull in opposite directions: the eSLR relief (final 2025-11-25, effective
   2026-04-01 with early adoption) moved dealer financing out of cleared repo and lowered SOFR in
   H1 2026; SEC mandatory clearing (cash Treasuries 2026-12-31, repo 2027-06-30) will move
   hedge-fund repo into FICC and push SOFR up relative to EFFR.
5. Fiscal calendar: quarterly tax dates (15 April, June, September, December), mid-month and
   month-end coupon settlements, and Tuesday/Thursday bill settlements drain reserves or compete for
   money-fund cash. Collisions (16 September 2019, 15 September 2025) are the worst days.
6. Quantitative tightening ended 2025-12-01; RMPs of USD 40 billion a month in bills from
   mid-December 2025, tapered to zero by mid-August 2026. RRP balances were near zero from
   September 2025, so every drain since then hits reserves. The SRF is a "soft, leaky ceiling":
   SOFR printed 10-22 bp above the SRF rate on turns because SRF use is not centrally cleared,
   is disclosed with a two-year lag, and is not open to non-bank borrowers.

### How it reaches the futures
7. SR1 and ZQ settle on the arithmetic average of the month's daily rates, so a one-day spike is
   diluted (+30 bp on one day adds about +1 bp to a 30-day month), unless it lands on a Friday or
   before a holiday: non-business days inherit the last business day's rate (CME rule 46103.A, CBOT
   22103), and when those days fall in the next month the spike is carried into the next month's
   contract. Example: Friday 31 October 2025 (+32 bp over IORB) carried 2/30 into November SR1 and
   1/31 into October; 31 December 2026 is a Thursday followed by a holiday and a weekend, so 3/31
   of its fixing goes into January 2027 SR1.
8. SR3 compounds daily over about 91 days, so SR3 sits about +1.75 to +1.99 bp above a
   simple-average ZQ strip at 3.75-4.00% rates even with SOFR = EFFR (own calibration). Ignoring
   this makes SR3 look cheap against ZQ.
9. Turn premia are often priced in advance in the deferred SR1-ZQ spreads, so futures P&L depends
   on realized minus priced, not on raw cash seasonality.
10. ZT links to overnight repo through the cash-futures basis trade (USD 0.8-1.2 trillion of hedge
    fund positions, concentrated in ZT and ZF; implied repo 0-15 bp above SOFR OIS in 2024-2026).
    Sustained SOFR above ZT implied repo turns the carry negative and pressures leveraged shorts.

### Evidence (selected rows of Gemini's table)
11. Daily SOFR minus IOER, April 2018 to September 2019: mid-month +6.2 bp (t 9.8), month end
    +15.1 bp (t 4.7), first business day -5.5 bp (t -2.4) (Anbil, Anderson and Senyuz, FEDS
    2021-028).
12. SOFR +20.25 bp at quarter ends, 2014-2019 GCF/TPR evidence (Klingler and Syrstad 2021, Journal
    of Financial Economics).
13. A USD 100 billion fall in dealer-bank opening reserves lifts the 99th-percentile SOFR-IOR by
    +7.4 bp; late Fedwire payments raise spike risk (Copeland, Duffie and Yang 2025).
14. Fed funds futures carry a countercyclical risk premium of 25-43 bp a year in outright ZQ;
    a 1:1 SR1-ZQ spread cancels it (Piazzesi and Swanson 2008; our ZQ-1 found no premium in
    2010-2026).
15. Futures-versus-OIS convexity is negligible inside one year (Skov and Skovmand 2021, Journal of
    Futures Markets).
16. USD 100 billion of coupon issuance raises TGCR minus RRP by 5-6 bp; the effect is larger when
    reserves plus RRP are low (Cordes and Infante 2025, FEDS Notes).
17. Practitioner: in September 2019 desks long September SR1-ZQ at -10 bp (target -8/-7) were run
    over as the spread went to -23 bp (R.J. O'Brien 2019). In July 2026 Citi recommended shorting
    August SR1-ZQ at -1.5 bp on bill supply and Barclays faded it; the bill supply caused little repo
    strain (market briefs, 2026).
18. **No peer-reviewed backtest of tradable SR1-ZQ or SR3-ZQ futures returns exists.** Evidence on
    the futures comes from CME documents, term-structure papers and desk commentary.

### Regimes since 2022
19. 2022 to mid-2024 (RRP above USD 2 trillion): year-end SOFR stayed below IORB; reporting-date
    pressure survived only in dealer-to-client repo (+0.92 bp at month ends, +4.20 bp at quarter
    ends; Copeland and Engbretson 2026). March 2023 quarter end: SOFR-RRP +7 bp.
20. Q3 2024 to December 2025 (late QT): quarter-end, then mid-month, then general stress returned.
    September 30, 2024 about +21 bp over the prior week; 15 September 2025 SOFR 4.51% (+18 bp over
    EFFR) then -12 bp the next day; Q4 2025 SOFR-IORB averaged +7.0 bp, 31 October 2025 +32 bp,
    31 December 2025 +22 bp with a record USD 74.6 billion SRF draw. Daily SOFR standard deviation
    rose from 1.91 bp (July 2023 to September 2024) to 5.72 bp (September-October 2025).
21. January to August 2026 (RMPs, eSLR relief): SOFR-IORB averaged -1.4 bp; all seven month-end
    fixes between -2 and +3 bp; repo fell to -15 bp under IORB in mid-May. Isolated draws on
    non-turn settlement days (2 January, 17 February).
22. September to 2 December 2026 (RMPs at zero, hikes to 3.75-4.00%): seasonality came back. SOFR
    3.90% (22 October) to 3.97% (3 November), 3.88% (9 November), 3.93% on the 16 November
    settlement, 3.98% on 27 November; SRF draws of about USD 65 billion over 27-30 November and
    about USD 99 billion over three sessions to 1 December.
23. Tail episodes: September 2019 (SOFR 5.25%, +282 bp in a day, SOFR-EFFR +295 bp; SR1-ZQ to
    -23 bp); March 2020 (SOFR-EFFR +29 bp at the zero bound; GCF-TGCR +60 bp); Q4 2025; November
    2026. Calm months pay 0.5-2.0 bp of carry; shocks move spot spreads 30-300 bp overnight.
24. Breaks that spoil pooled backtests: month-end EFFR dips of 6-10 bp ended in early 2018; issuance
    sensitivity is much larger when RRP is near zero; eSLR and mandatory clearing push composition
    in opposite directions; an operational DTCC glitch at the June 2026 month end; a public debate
    (Logan, September 2025) on replacing EFFR with a repo benchmark, which would hurt ZQ liquidity.

### Contracts and data
25. SR1 and ZQ: USD 41.67 per bp, same reference months and averaging; equal quantities of the same
    month are duration- and FOMC-neutral. CME quotes SR1-ZQ as SR1 price minus ZQ price = EFFR
    average minus SOFR average: selling it profits when SOFR rises relative to EFFR.
26. SR3 (USD 25 per bp) against ZQ needs 10 ZQ per 6 SR3 by DV01; CME's two-month 10:6 ZQ-SR3 spread
    leaves the stub weeks of the SR3 reference quarter unhedged, leaking 0.8-2.2 bp per 25 bp FOMC
    surprise. A 4-leg ZQ strip weighted by days removes it (own calibration).
27. One ZT is about USD 38.50 per bp of yield (USD 36-45 by CTD), about 1.54 SR3 strip equivalents.
28. Exchange changes (unverified): SR1-ZQ spread tick halved to 0.25 bp on 2026-06-15; SR1 and ZQ
    final settlement precision 0.01 bp from 2026-11-01.
29. Data: NY Fed Markets API (SOFR, TGCR, BGCR, EFFR with percentiles and volumes, 08:00 and 09:00
    ET, T+1); FRED (H.4.1 reserves and TGA weekly; RRP and SRF daily); Treasury FiscalData (daily
    TGA, auctions and settlements); OFR short-term funding monitor (cleared repo); DTCC GCF index;
    CFTC Commitments of Traders.

## Ranked rules (Gemini's 10; edges are Gemini's derived ex-ante estimates, not backtests)

Sign convention: SR1-ZQ = SR1 price minus ZQ price; "short SR1-ZQ" profits when SOFR rises against
EFFR.

| # | Rule | Entry | Exit | Edge (bp) | Hold |
|---|---|---|---|---|---|
| 1 | Weekend/holiday spillover: short SR1(m+1)-ZQ(m+1) 1:1 | T-5 business days before month m ends, when k = 1-3 non-business days of m+1 inherit m's last fixing; RRP < USD 50 billion; the spread prices < 50% of the expected spillover | T+2 business days into m+1 | +0.75 to +2.00 | 7 days |
| 2 | SR3 compounding wedge vs a 4-leg ZQ strip (100 SR3 vs 10:20:20:10 ZQ) | residual (ZQ strip - SR3 - wedge - expected SOFR-EFFR) beyond ±1.0 bp (z > 2) | residual ≤ 0.25 bp or T-5 before the IMM start | +0.75 to +1.50 | 5-15 days |
| 3 | Year-end turn tandem: short turn SR1-ZQ, long post-turn SR1-ZQ | first business day of November (or tandem ≤ +1.0 bp) | through the 31 December fixing; post-turn leg 5-10 days into January | +1.00 to +2.50 | 40-45 days |
| 4 | Dealer tail early warning: short spot SR1-ZQ | 08:35 ET, within 10 days of a month or quarter end, SOFR 75th percentile ≥ SRF rate (or 75th - TGCR > 8 bp and 2 s.d.) and SRF take-up > USD 5 billion | T+2 after the turn, or 75th < IORB + 3 bp | +1.00 to +3.00 | 3-10 days |
| 5 | Post-quarter-end reversion: long SR1(m+1)-ZQ(m+1) | quarter-end afternoon or T+1 after a turn spike ≥ +10 bp over IORB has made next month ≥ 2 bp cheap to its 20-day base | T+7 or back to base | +1.00 to +2.50 | 5-7 days |
| 6 | Mid-month tax and coupon squeeze: short spot SR1-ZQ | T-5 before 15 April/June/September/December when net coupon settlement > USD 40 billion, RRP < USD 100 billion, RMPs = 0 | T+1 after the 15th | +0.50 to +1.50 | 6 days |
| 7 | Refunding coupon settlement: short front SR1-ZQ | T-4 before a refunding settlement raising > USD 60 billion, RRP < USD 50 billion | T+2 | +0.50 to +1.25 | 6 days |
| 8 | Large TGA rebuild: short M+1..M+3 SR1-ZQ strip | within 3 days of a debt-limit resolution or a refunding plan of a > USD 250 billion rebuild, RRP < USD 150 billion, RMPs = 0 | TGA at target, or a QT halt or RMP restart | +3.00 to +8.00 | 30-60 days |
| 9 | RMP and leverage-relief convergence: long M+2..M+4 SR1-ZQ strip | the day after an RMP launch (≥ USD 20 billion a month) while deferred SR1-ZQ still prices SOFR > EFFR by ≥ 2 bp | spread +1 to +2 bp, or RMPs paused | +2.50 to +6.00 | 40-80 days |
| 10 | ZT basis-trade squeeze: long ZT vs short 1.54 SR3 strip | first day the 5-day average SOFR exceeds ZT implied repo, CFTC leveraged ZT shorts > 80th percentile (3 years), SRF > USD 20 billion | average SOFR 5 bp below implied repo, a Fed intervention, or 5 days before first notice | +2.00 to +6.00 (yield) | 5-15 days |

Gemini's notes: rules 1-2 are "mechanical" and ranked highest; rule 3 must use the January contract
because of the 2026 holiday calendar (short SR1F7-ZQF7 against long SR1G7-ZQG7); rules 4-5 never
fade window dressing before the date clears; rules 6-7 are off whenever RRP exceeds USD 100 billion
or RMPs run; rule 8 stops on a QT halt or RMP restart, rule 9 on RMPs paused or the June 2027
clearing deadline; rule 10 is sized smaller and exits five days before first notice. Fading funding
stress (buying SR1-ZQ before turns) is "short a discrete option" and caused the 2019 losses.

## Claude's reading

**What we can test on data we already hold.** SR1 daily settlements since 2018-04 and ZQ since 2010
(`data/ref/v1/daily_stats`), SR1, SR3 and ZQ one-minute bars and trades, ZT one-minute bars, and
daily SOFR and EFFR from FRED (`data/macro`). That covers:
- **Rule 1 (spillover)** entirely: the number of inherited days k is calendar arithmetic, and the
  final value of every SR1 and ZQ contract can be rebuilt from FRED fixings with the exchange's
  carry-forward rule and checked against the exchange's final settlements (as ZQ-1 did for ZQ).
  Events are few: 18 contract months with k ≥ 1 in 2018-05 to 2022-11, 8 in 2022-12 to 2024-11,
  11 in 2024-12 to 2026-10 (calendar count only).
- **The basis held to settlement** (the question under rules 1, 3, 5 and 6): is SR1-ZQ an unbiased
  forecast of the realized EFFR-SOFR average, or do sellers of funding insurance earn a premium with
  a 2019-style tail? About 100 monthly contracts since 2018. Gemini's item 18 says nobody has
  published this; it is the cleanest first study.
- **Rule 6 (tax dates)** unconditionally, four a year. Its conditions (coupon settlement size, RRP,
  RMPs) need public series we do not hold yet: Treasury FiscalData settlements and FRED RRPONTSYD.
- **Rule 2** needs a daily SR3 versus ZQ-strip fair value with the compounding wedge; feasible on
  settlements since 2018, but it is a model-residual trade with a free threshold; keep it for later.

**What we cannot test well.** Rules 3, 8 and 9 have a handful of events in eight years. Rule 4 needs
the SOFR percentile and SRF series (public, not held). Rule 10 needs CFTC positioning and a ZT
implied repo series. The regime gates (RRP below USD 50-100 billion) leave events only in 2018-2020
and from late 2025: development and validation would hold almost nothing.

**Cautions.**
- The edges are Gemini's arithmetic. None comes from a backtest.
- The futures price turns in advance, so the cash seasonality in items 11-13 and 20-22 is not a
  futures return. The test is always realized minus priced.
- The trade is short a discrete option in one direction (September 2019; SR1-ZQ -10 to -23 bp) and
  pays thin carry in the other; report skew and the worst month beside every mean.
- One-tick spread costs are large next to 0.5-2 bp edges; tick sizes (0.25 or 0.5 bp per leg,
  and whether CME's intercommodity spread is cheaper) must come from the exchange definitions in
  our data, not from item 28.
- This report describes the 2025-2026 funding episodes in detail; any holdout drawn from those years
  is not blind to the story, only to the futures prices.

**Next:** STIR-1 is redefined from "SOFR futures leading the 2-year" (Deep Research #10 found no
evidence for it) to the **SR1-ZQ funding basis**: pre-registration `research/signals/STIR-1/README.md`
with the basis held to settlement as the primary question and rules 1 and 6 as fixed-calendar
hypotheses. Verify items 11-13 and 16 (Anbil, Anderson and Senyuz; Klingler and Syrstad; Copeland,
Duffie and Yang; Cordes and Infante) before the paper cites them.
