# Gemini Deep Research #18: options on CME Treasury futures and the underlying (2026-12-05)

Asked in the Gemini app (Deep Research, Neon High) on 2026-12-05 00:40; plan read and confirmed by
Claude; report "Options on CME U.S. Treasury Futures (2010-2026): Pinning, Dealer Gamma, Expiry
Dynamics, and Testable Futures Rules" (about 700 web sources). Read in full by Claude the same day.
Everything below is Gemini's claim unless marked as checked; numbers are its quotes.

## Main findings
1. **No Treasury evidence of pinning or dealer-gamma effects.** No peer-reviewed, Fed, BIS or CME
   study estimates strike pinning or strike-level dealer-gamma effects for CME Treasury futures
   options (2010-2026). All such evidence is equity: Ni, Pearson and Poteshman (JFE 2005; closes
   within USD 0.125 of a strike 11.0-11.5% on expiry Fridays vs 9.5-10.0% otherwise; clustering when
   market makers are net long options), Golez and Jackwerth (JFE 2012; S&P 500 futures pulled to
   ATM on serial expiries), Ni, Pearson, Poteshman and White (RFS 2021), Barbon and Buraschi (2021),
   Amaya et al. (2025-2026, SPX 0DTE), Adams et al. (2026). Vendor "max pain" levels for ZN/ZB are
   not evidence.
2. **Why it should be weaker in Treasuries:** listed Treasury option OI (about USD 744 billion face
   in ZT, ZF, ZN, ZB on 2026-12-03) is about 1/71 of global OTC rate options; dealers cross-hedge
   listed options against swaptions, MBS and cash, so public OI is an unsigned slice of true dealer
   gamma; options settle physically into the future (no cash-settlement unwind); futures are very
   deep (USD 774 billion a day in 2024); macro releases move ZN 8-15 bp, jumping across 0.25-point
   strikes (about 3.8 bp); much OI sits in multi-strike structures (flies, verticals) whose gammas
   offset. Gemini's own Black-76 calibration: an extreme 100k-contract long-gamma strike would give
   counter-cyclical hedging of about 10.7k-49.9k contracts in the final 2-6 hours before the 14:00 CT
   settlement (0.5-2.2% of ADV).
3. **Sign is unknown.** Kambhu (FRBNY EPR 1998): OTC rate-option dealers had sold about 50% more
   options than they bought (net short gamma), hedging in Treasury futures; Kambhu and Mosser (2001)
   positive feedback in weekly yield changes. The equity "+calls / −puts" GEX convention fails for
   Treasuries: yield skew flips sign across policy regimes (Bauer and Chernov, JF 2024), and
   event-straddle buying leaves dealers short on both sides.
4. **What IS documented in Treasury options** (none is an expiry-day drift): event-day implied
   variance before FOMC and payrolls and its effect on the 15-minute payroll response (Wright, NBER
   WP 28306, 2020); negative Treasury variance risk premia (Choi, Mueller and Vedolin, Rev. Fin.
   2017; short variance Sharpe about 2); option-implied yield skewness predicts multi-week bond
   returns (Bauer and Chernov, JF 2024); end-of-day momentum with a 3-day reversal in 16 government
   bond futures (Baltussen, Da, Lammers and Martens, JFE 2021).
5. **Confounders for any expiry test:** quarterly and serial options expire on the last Friday at
   least two business days before the last business day of the prior month, so expiry days and the
   days after sit next to or inside the month-end window (Hartley and Schwarz 2019; our EOM-1);
   monthly 2-, 5-, 7-year auctions; FOMC on Wednesday weeklies' expiry days; quarterly futures rolls.
6. **Mechanics worth keeping (CBOT Chapter 19A, CME guides; not checked by Claude):** quarterly,
   serial and Friday weeklies take their in/out-of-the-money status from the 14:00 CT (15:00 ET)
   futures settlement and allow contrary instructions until 17:30 CT (since 2020-02-10, earlier
   19:00 CT); Monday-Thursday weeklies stop trading at 14:00 CT, auto-exercise exact-ATM calls and
   abandon exact-ATM puts, with no contrary instructions (a natural control group). Quarterly
   options expire in the month before delivery; serial and post-quarterly weeklies exercise into
   the next quarterly future. Early exercise of deep-ITM options was routine in 2022-2026 (positive
   rates), draining deep-ITM OI before expiry. Product dates: Friday weeklies 2011-01-24, Wednesday
   2017-06-05, ZT tick halved 2019-01-14, Monday 2023-10-30, Tuesday/Thursday 2025-06-16, ZN
   deliverable cap 10 → 8 years from the 2023-09 contract.
7. **Costs:** one futures tick is 0.18-0.25 yield bp in 2025-26 (ZN about 0.24); crossing the spread
   on entry and exit costs about 2-2.6 times our 0.1 bp benchmark, so intraday rules need passive
   execution; power: a monthly-expiry rule (192 events) with 3 bp trade sd needs more than 0.5 bp
   gross to reach t 1.96 net.

## Its five ranked rules (Gemini's ranking) and what we take
1. Option-implied yield skewness regime, 1-3 months: **our VOL-1 (option skew) was rejected by three
   studies**; Bauer-Chernov's skewness measure differs from VOL-1's 25-delta skew (a possible
   VOL-2, low priority).
2. Hedging-stress-conditioned end-of-day momentum and 3-day reversal: **SEAS-1 family** (close
   momentum, rejected); the 3-day reversal leg is untested here (note for the catalogue).
3. Expiry-release volatility breakout (direction-neutral): unverified, gross 0.10-0.30 bp.
4. **Quiet-session expiry-day pin fade toward the dominant OI strike (ZN, ZF, TN)**: this is our
   OPX-1 card; Gemini adds filters (no macro event, one dominant strike with OI ≥ 50k in ZN and
   ≥ 2.5x the median of the ±4 neighbouring strikes, quiet morning) and expects 0.25-0.50 bp gross
   on 15-30 sessions a year, unverified, low power.
5. Friday contrary-instruction pin-risk breakout and Monday unwind: 5-15 events a year, thin books,
   likely negative net.

## Consequences for the queue
- OPX-1 stays an L1 test with a low prior: cheap (panel built, `research/data_reports/zn_option_oi.md`),
  and a documented null is a textbook entry. Its pre-registration must (a) report expiry days inside
  the EOM-1 window separately, (b) split Friday/serial/quarterly from Monday-Thursday weeklies (the
  natural control: no contrary instructions), (c) keep benchmark (b) (small-OI strikes) as the
  identifying test, (d) state that the sign may be negative (dealers short gamma).
- GAM-1 drops in priority: no Treasury evidence and an unknowable dealer sign from public OI; keep
  its top-minus-bottom difference design if run at all.
