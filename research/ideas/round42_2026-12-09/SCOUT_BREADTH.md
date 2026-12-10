# Round 42 scout: BREADTH (2026-12-09)

Claude agent (idea scout), 2026-12-09. Read only; no return, P&L, IC or backtest was computed for this
note. The only numbers computed here are **counts** (events, CUSIPs, contracts, sessions) and two
data-format checks on FedInvest (price decimals, buy-sell gap), all on data before 2025-01-01.

## 0. Why breadth, and what it cannot fix

Fundamental law (Grinold 1989, "The Fundamental Law of Active Management", *Journal of Portfolio
Management* 15(3)): annual Sharpe is about s x sqrt(N), where s is the net Sharpe of one bet and N is
the number of independent bets a year.

| per-bet net Sharpe s | N for book Sharpe 1.0 | N for 2.0 |
|---:|---:|---:|
| 0.05 | 400 | 1,600 |
| 0.10 | 100 | 400 |
| 0.20 | 25 | 100 |

The record says where this breaks: breadth multiplies a per-bet edge that is **net** positive and
**independent**. Three facts from the repo set the bar for every card below.

1. **Per-bet gross is the binding limit, not cost.** Of 2,860 screened rules only 23 have development
   gross >= 0.5 bp a trade and positive validation (`research/ideas/bigger_edge_2026-12-09.md` §1).
   Futures round trip at USD 3k DV01 is about 0.054 bp in ZN (`research/STRATEGY_2026-12-08.md` §1);
   a cash trade with its hedge is about 0.07 bp (CRES-2 gross +0.096 = 1.44x round trip,
   `research/signals/L0/batch_2026-12-08_b29_cres2.md`); STIR legs cost far more (two-leg 0.62 bp,
   STIR-1; a 2-sigma single-contract fly is about one tick-v1 round trip, batch 13 feasibility note).
2. **Many bets that share one factor are one bet.** CRES-1 had ~1,000 trades, but its futures hedges
   share the basis factor (pair correlation 0.42, Sharpe capped near 1; NOISE-1, batch 28), and only
   about 13 bonds a day pass s >= 2.
3. **Selection on the same years inflates any combiner.** Hand-picked and walk-forward books score
   Sharpe 2-3.6 on 2010-2022 and 0.3-0.46 on data no rule had seen (`research/book/AGG-WF-1.md`,
   `research/book/AGGREGATOR_2026-12-08.md`), because the sleeve *rules* were designed on those years.
   A breadth design therefore earns trust only if the cells it chooses from are fixed mechanically,
   before any return, and every selection is walk-forward.

So the cards favour (a) the one family with out-of-sample hits (forced flow on a public clock) made
broad and selected walk-forward, (b) the one intraday family with a positive holdout (flow fades,
OFI-1b) turned into many relative bets, and (c) new cross-sections the cash lane never screened
(TIPS). Cards that only re-pool families with ~0 gross are ranked last or dropped.

Prior below = my probability that H1 is net positive with NW t >= 2 on the 2019-2024 test years (read
year by year) **and** stays positive in the sealed 2025-2026 read after freezing.

---

## Ranked cards

### 1. CLOCKWF-1: a walk-forward clock book over every public clock, root and curve pair

**Mechanism.** Every hit in this repo is price-insensitive flow on a public date: month-end index
extension (EOM-1, best on unseen 2023-2026 data), the FOMC window, buybacks, the auction cycle.
Institutional liquidity needs on calendar dates move prices in other markets too (Etula, Rinne,
Suominen and Vaittinen 2020, "Dash for Cash", *Review of Financial Studies* 33(1)). We have tested
these clocks one card at a time, each with 8-80 events a year, so each fails on power, and the ones
that passed were picked by people who had seen 2010-2022. This card enumerates **all** clocks we
hold calendars for, crosses them with **all** instruments and windows, and lets a mechanical
walk-forward rule pick cells using only earlier years. Breadth comes from about 170 clock dates a year
spread over 12 instruments; selection bias inside each rule is removed because no cell is designed.

**Exact rule (fixed before any return).**
- Clocks (20), from files on disk only: month-end last session; quarter-end last session (separate
  clock); mid-month coupon date (15th, next business day); FOMC statement; FOMC minutes; NFP; CPI;
  PPI; ECI and import prices (one clock); ISM manufacturing; ISM services; Conference Board
  confidence; nominal auctions by tenor (2, 3, 5, 7, 10, 20, 30 years: 7 clocks); TIPS auctions;
  quarterly refunding statement. Failed and passed clocks are both in; none may be added after a
  result.
- Windows (4 per clock, 15:00 CT-settlement marks as in the screen harness, release minute for
  timed events): W1 mark D-3 to mark D-1; W2 mark D-1 to the minute before the event time (to mark D
  for untimed clocks); W3 event minute + 1 to mark D; W4 mark D to mark D+2.
- Instruments (12): ZT, ZF, ZN, TN (from 2016-01), ZB, UB outrights; DV01-neutral ZT/ZF, ZF/ZN,
  ZN/ZB, ZB/UB, ZT/ZN; the SR3/Eurodollar red pack (positions 5-8, `ed_conversion_seam` handled) at
  tick-v1. Z3N and TWE are left out (Z3N only from 2020-05, TWE 2022-2023 only).
- Cells: 20 x 4 x 12 = 960. Net per event at desk-v1 (tick-v1 for the pack), USD 3k DV01.
- Walk-forward: for each test year Y = 2013 ... 2024, training = all events before 1 January Y,
  at least 30 events. A cell is eligible if its training NW t of net per event is >= 2.5 **and** its
  mean has the same sign in each half of the training events. Per clock keep at most one cell (highest
  training t), so the book holds at most 20 cells. Trade sign = sign of the training mean. Size:
  equal risk, 1 / training sd per event, scaled so the summed absolute DV01 on any session is at most
  one 3k unit per clock; positions in the same instrument at the same minute net before cost.
- Placebo (the decision's null): 200 fake calendars that keep each clock's count per year and
  weekday mix but draw dates at random from non-clock sessions, run through the same machine.
- Holdouts: any footprint still unrun in `configs/holdouts.toml` at Day 0 is excluded (PROCESS
  §"2023-2024 opened" names OPS-1 buyback days from 2024-05-01).
- Report by year 2019-2024 (decision) and 2013-2018 (information); the cells held each year; the book
  **with and without** the EOM-1 cell (ZN or ZF, W1/W2 of month-end), because the value of this card
  is only what it finds beyond EOM-1.
- Pass (H1): 2019-2024 Sharpe >= 0.7, NW t >= 2, at least 4 of 6 years positive, above the placebo's
  95th percentile; the ex-EOM-1 book reported beside it. Frozen, then one read of 2025-01..2026-11.

**Data.** `configs/calendars/{fomc_dates,treasury_auctions_notes_bonds,treasury_refunding}.csv`,
`configs/events/us_bls_0830_2009_2026.csv`, `configs/events/us_1000_rule_releases.csv`; futures marks
and minute bars `data/panels/rates_1m/v2` (ZT, ZF, ZN, ZB, UB 2010-2024 complete; TN complete from
2016); `data/features/v1/stir_strip` (GE 2010-2023-06, SR3 2018-05 on); harness
`src/ustalpha/screen/`.

**Bets a year (counted).** Clock dates 2019-2024: BLS 08:30 52, 10:00 releases 36, FOMC 7-8,
minutes 8, nominal auctions 70-81 days, TIPS 12-13, month-end 12, 15th 12; **union 166-176 distinct
dates a year**. A held cell trades 4-80 events a year; with 5-15 cells held, about 100-250 position
days a year, of which clocks on different dates are close to independent.

**Closest tested.** AGG-WF-1 (walk-forward weights over 53 *designed* sleeves) and SEAS-2 (an hour
book chosen on development, failed). Difference: the cells here are defined by a calendar list, not
by a researcher after results, the selection is redone each year from the past only, and a
fake-calendar placebo gives the null for the whole machine. Each clock was screened alone before
(EOM-1, FOMC-1, MINUTES-1, PREMAC-1, ANN-1, AUCMID-1, AUC-2, COUPON15-1, QTRBILL-1, ...); none was
crossed with all instruments and windows under one walk-forward rule.

**Gross vs cost.** Multi-session windows have event sd of 3-8 bp; a futures round trip is about
0.05 bp, so cost is not the issue; noise is. EOM-1's +2-3 bp an event is the scale a selected cell
needs. Curve pairs cost two legs (about 0.1 bp); the red pack about 1 bp a round trip, so pack cells
need several bp to be selected, which the rule enforces through net t.

**Honest prior: 0.15** for the full book; **0.08** that the ex-EOM-1 book alone clears the bar.
Why not higher: the clock list itself is chosen with the knowledge that clocks matter; FOMC-1 and the
settlement family decayed in 2025-2026 (AGG-WF-1), so walk-forward selection may keep chasing
yesterday's clock. Why it ranks first: it is the only design here whose cells have a hit family
behind them and whose test years are genuinely out of sample for the selection.

---

### 2. XFLOW-1: fade root-specific order-flow shocks against the neighbouring roots (intraday)

**Mechanism.** A large one-contract order (a hedger rolling or a fund rebalancing in one tenor)
pushes that contract away from the curve; liquidity providers who hold the inventory lean against it
and arbitrageurs close the curve gap within minutes. Order flow in Treasuries carries both informed
and uninformed components (Pasquariello and Vega 2007, "Informed and Strategic Order Flow in the Bond
Markets", *Review of Financial Studies* 20(6)). The informed part is mostly common to the whole strip
(macro news), the uninformed part is more likely root-specific. OFI-1b, which fades **strip-wide**
flow in ZF, is the one intraday family whose holdout was positive (Sharpe 0.56, holdout t 0.84,
`research/trials.csv`); this card instead removes the strip-wide part and trades what is left as a
curve bet, which gives up to six nearly separate bets per clock tick instead of one.

**Exact rule.**
- Roots ZT, ZF, ZN, TN (2016+), ZB, UB, front contract; roll sessions excluded.
- Grid: every 10 minutes 08:40-14:40 New York. Excluded: [release - 5 min, release + 20 min] for BLS
  08:30 and 10:00 releases; 12:55-13:20 on coupon-auction days; FOMC days after 13:55; 14:45-15:05
  (settlement); the last session of the month after 14:30.
- F_r = DV01-weighted tick-rule signed volume of root r over the last 10 minutes (the OFI-1L
  construction in `src/ustalpha/studies/ofi1.py`); S = sum over roots. I_r = F_r - beta_r x S, beta_r
  by OLS on the previous 20 sessions' 10-minute bars (strictly earlier); z_r = I_r / sd of I_r over the
  same 20 sessions and time block.
- Price displacement e_r = 10-minute yield change of r minus its fitted value from the other roots'
  10-minute yield changes (OLS, previous 20 sessions).
- Trigger: |z_r| >= 3, sign(e_r) is the sign the flow would push (buy flow, yield down), and
  |e_r| >= 1 sd of its 20-session residual.
- Trade, one minute after the trigger bar: DV01-neutral, root r against the DV01-weighted average of
  its neighbours (ZT against ZF only, UB against ZB only), direction to close e_r; 3k DV01 per side;
  hold 10 minutes (H1); S1 30 minutes; S2 ZN-only trigger. No second position in the same root while
  one is open.
- Cost desk-v1 on every leg; EXEC-2 clock factors as information.

**Data.** `data/databento/A/ust/ohlcv-1s/` (yearly files 2010-2026; read to 2024-12-31 only) for
tick-rule flow; `data/panels/rates_1m/v2` for minute closes (its `buy_volume` column is empty, so flow
must come from the 1-second bars); `configs/events/` and `configs/calendars/` for exclusions.

**Bets a year (arithmetic, not counted).** 252 sessions x 37 grid points x 6 roots is about 56,000
root-bars a year; a |z| >= 3 trigger on fat-tailed flow fires on roughly 0.5-1% of them, about 280-560
triggers, most on different days and roots, so roughly 200-400 independent bets a year. The exact
count needs the tick-rule extract (Day-0 item; flow is a feature, not a return).

**Closest tested.** OFI-1b (strip-wide flow fade, outright ZF); CRV-1 and ICS-1 (unconditional curve
fades: gross +0.045 bp a trade, far below two legs); cx103_curve_flow_divergence quick test (ZT vs ZN
5-min OFI both > p80 with opposite signs: +0.15 pbps, t 1.09, 51 days); VOLREV-1 (volume, not flow).
Difference: conditions on flow **net of the strip** in every root, and trades the curve leg rather
than the outright.

**Gross vs cost.** Two to three legs cost about 0.10-0.15 bp a round trip. The unconditional
curve fade earns 0.045 bp, so the flow condition must lift the per-bet gross 3-7 times, to 0.3 bp or
more, to pass the 3x rule. That is the whole question, and the card can be stopped early on gross.

**Honest prior: 0.08.** The tick-rule flow from 1-second bars is a noisy signer; 30 years of curve
fades say the per-bet gross is tiny; OFI-1b's own validation was weak (t 0.54).

---

### 3. TIPSRES-1: transitory residuals inside the TIPS cross-section, TIPS-hedged

**Mechanism.** The cash lane screened residual reversion only on nominal notes and bonds (batch 18
excluded bills, TIPS and FRNs). TIPS are a separate, thinner market: dealers carry less inventory,
and TIPS trade persistently cheap to nominals (Fleckenstein, Longstaff and Lustig 2014, "The
TIPS-Treasury Bond Puzzle", *Journal of Finance* 69(5)). The persistent part is not a trade; the
transitory part, inside the TIPS curve and hedged with other TIPS (so no breakeven or nominal-basis
factor), may be larger than on nominals relative to cost. Hedging TIPS with TIPS also avoids the
shared futures-basis factor that capped CRES (NOISE-1).

**Exact rule.**
- Universe: every TIPS with 1.5-30 years to maturity and buy and eod prices on the entry and exit
  days; the current on-the-run TIPS of each tenor and any TIPS within five sessions of its own
  auction excluded (TIPSAUC-1 territory).
- Real yield from the FedInvest real clean price; carry adjusted for the inflation accrual already
  fixed by published CPI-U NSA (index ratio, `data/macro/cpiaucns.csv`), so the known seasonal accrual
  does not show up as a residual.
- Curve: Nelson-Siegel-Svensson on real yields with **frozen** decay parameters chosen once on
  2012-2014 (the CRES-2 lesson: switching taus made a third of CRES-1's "reversion"); residual r in bp;
  s = (r - 60-day mean) / 60-day sd, at least 40 days.
- Entry when s >= 2 (cheap): long the TIPS at 15:30, short a DV01-matched pair of the nearest shorter
  and longer TIPS (bracket); hold 10 sessions; S1 symmetric (also short rich, s <= -2, at GC minus the
  SOMA fee).
- Windows: 2012-2017 development (FedInvest starts 2011-07), 2018-2020 validation, 2021-2024 test,
  read once each; 2025+ sealed.

**Data.** `data/cash/fedinvest` (security_type `tips`), `data/cash/securities/{securities,auctions}.parquet`,
`data/macro/cpiaucns.csv`, `data/macro/tips_fred` (cross-check), `src/ustalpha/cashrv/` (curve, marks,
financing).

**Bets a year (counted universe; trigger rate assumed).** 35 TIPS a day in 2012, 43 in 2019, 49 in
2022, 53 in 2024. At CRES-1's rate (about 13 of 300 nominals a day, about 4%) that is about two
triggers a day; with a 10-session hold, about 50-100 entries a year, perhaps 40-80 independent once
sector clustering is allowed for.

**Format checks (done for this note).** FedInvest TIPS prices are on a 1/64 grid (e.g. 127.53125,
132.890625 on 2019-06-14), about +/-0.08 bp of real yield for a 10-year and +/-0.3 bp for a 2-year:
the noise budget must include it. The FedInvest buy-sell gap in 2019 has median 1.5/32 for TIPS
against 0.5/32 for notes (mean 1.81/32 vs 0.47/32).

**Closest tested.** CRES-1/CRES-2 (nominal residuals, gross 0.10 bp on a stable curve); TIPSAUC-1,
TIPSSEAS-1 (TIPS on auction and seasonal clocks, hedged with futures). Difference: a new
cross-section, real curve, TIPS-only hedge.

**Gross vs cost.** desk-v1 maps TIPS to the nominal bucket (a ruling flagged in batch 18); the
buy-sell gap above says TIPS cost is likely 2-3 times nominal in yield. With three legs, a round trip
near 0.2-0.3 bp is plausible, so residual reversion must be about 1 bp to clear 3x. The card needs a
desk TIPS cost before any result is read.

**Honest prior: 0.06.** The mechanism is real but the residual-reversion family has failed on
nominals, survey marks are coarser here, and cost is unknown.

---

### 4. AUCSECT-1: the auction concession as a curve fly, all coupon tenors pooled

**Mechanism.** Yields rise before Treasury auctions and fall after, because dealers must absorb
anticipated supply with limited risk capacity (Lou, Yan and Zhang 2013, "Anticipated and Repeated
Shocks in Liquid Markets", *Review of Financial Studies* 26(8)). The pressure sits in the auctioned
sector, so it should show as that tenor cheapening against its neighbours, not as an outright move
(AUCMID-1, outright, failed). AUC-2 found it for 20- and 30-year only (passed round 1, but validation
+0.006); this card pools every tenor into one rule so the effect is judged on 70-81 events a year
instead of 24.

**Exact rule.** For every nominal coupon auction (new issues and reopenings): tenor to centre root
2y ZT, 3y none (skip), 5y ZF, 7y ZN, 10y TN (ZN before 2016), 20y ZB, 30y UB. H1 (pre): short the
centre, long the DV01-weighted average of its listed neighbours (ZT and UB against one neighbour
only), DV01-neutral, from the 15:00 mark of T-3 to 12:55 on T. H2 (post, separate): the reverse from
13:05 on T to the 15:00 mark of T+2. Overlapping auctions in one week net before cost. Month-end
(last two sessions) and FOMC (T-2..T+1) windows excluded so the bet does not ride EOM-1 or FOMC-1.

**Data.** `configs/calendars/treasury_auctions_notes_bonds.csv` (results with closing times),
`data/panels/rates_1m/v2`, `data/cash/securities/auctions.parquet`.

**Bets a year (counted).** Nominal coupon auctions 72 a year 2010-2018, 73-84 in 2019-2024, on 67-81
distinct days in 24 (2010-2019) to 36 (2021-2024) distinct weeks. Auctions in one week sit in
different sectors (2/5/7 or 3/10/30), so roughly 40-60 independent bets a year.

**Closest tested.** AUC-2 (UB or ZB against ZN, T-5..T), AUCMID-1 (outright, T-5..T, failed),
AUC-1/AUC-1b (auction-day intraday), AUCRV-1 (13:02-15:01 tenor vs one neighbour, gross 0.068 bp),
REOPENPRE-1 and TWINAUC-1 (cash, flat). Difference: every tenor, fly against both neighbours, both
sides of the auction, one pooled rule.

**Gross vs cost.** A three-leg fly costs about 0.15 bp. AUC-2 earned +1.04 bp an event in development
but only in 2010-2014 (+1.86), then about zero; a post-2018 effect of 0.2-0.4 bp would be 1.5-3x
cost. This is breadth applied to a decaying edge.

**Honest prior: 0.07.**

---

### 5. EVBETA-1: the curve converges to its own end-of-day release beta, pooled over 90 release days

**Mechanism.** On news the most liquid point moves first; other tenors catch up over the session
(Brooks, Katz and Lustig 2018, "Post-FOMC Announcement Drift in U.S. Bond Markets", NBER w25127,
https://www.nber.org/papers/w25127, for FOMC surprises). EVCRV-1 faded 2s10s after BLS releases and
nearly passed on gross (+0.21 bp, 2.3x the round trip, 172 trades) but failed on 2016-2018. Instead
of fading one pair after a size filter, this card learns, from past events only, how each tenor's
**end-of-day** move relates to ZF's **first-five-minute** move, and trades every tenor's gap to that
beta, on every release day we hold.

**Exact rule.** Events: BLS 08:30 days and 10:00 releases (ISM manufacturing, ISM services,
Conference Board), one event per release time. m = ZF yield change from the bar before the release to
release + 5 min. For each k in {ZT, ZN, ZB, UB}: u_k = (k's yield change over the same 5 min) -
b_k x m, with b_k the OLS slope of k's release-to-15:00 move on m over the previous 40 events of the
same release time (strictly earlier). Trade at release + 6 min: DV01-neutral k against ZF in the
direction that closes u_k, sized by clip(|u_k| / sd(u_k), 0, 2) x 3k DV01, exit at the 15:00 mark.
S1 exit at release + 90 min.

**Data.** `configs/events/us_bls_0830_2009_2026.csv`, `configs/events/us_1000_rule_releases.csv`,
`data/panels/rates_1m/v2`.

**Bets a year (counted).** 83-87 distinct release days a year in 2019-2024 (52 BLS 08:30 days, 36
10:00 days); four pairs per event share the ZF leg and the news, so about 85-170 effective bets.

**Closest tested.** EVCRV-1 (BLS only, 2s10s, fixed fade), REL-1, GK-112, ZQZT-1, INTRA-2 (event-local
ridge on BLS, auctions and FOMC: holdout IC 0.018). Difference: a target defined by each tenor's own
end-of-day beta, all tenors against ZF, 10:00 releases added.

**Gross vs cost.** Two legs about 0.10 bp; EVCRV-1's gross was 0.21 bp on the larger BLS moves, and
10:00 releases move less, so the pooled per-bet gross likely falls; needs about 0.3 bp.

**Honest prior: 0.06.**

---

### 6. CASHPANEL-WF-1: one walk-forward model over the cash characteristics, hedged inside each bucket

**Mechanism.** The cash cross-section has several small, documented price effects: ageing after the
on-the-run (liquidity premium), the auction cycle, index entry and exit, SOMA scarcity, stripping
demand, de minimis, coupon. Each failed alone at about zero gross. A model trained only on the past
can weigh them jointly and trade a **cash-only**, DV01-neutral long-short inside each maturity bucket,
which removes the futures-basis factor that tied CRES-1's 1,000 trades into a few bets (NOISE-1).
Machine-learning panels add value in cross-sections where many weak characteristics interact (Gu,
Kelly and Xiu 2020, "Empirical Asset Pricing via Machine Learning", *Review of Financial Studies*
33(5)); whether that holds for Treasuries at a 10-session horizon is the question.

**Exact rule and out-of-sample protocol.**
- Universe: nominal notes and bonds, 1.5-30 years, current on-the-run of each tenor excluded; six
  buckets (2-3, 3-5, 5-7, 7-10, 10-20, 20-30 years).
- Features (15, fixed now, all causal at 15:30): residual z at 5, 20, 60 days on a frozen-tau curve;
  age since first issue; sessions to the next auction of the same tenor; off-the-run rank; reopening
  flag; index entry and exit flags; coupon minus par yield; distance to de minimis; SOMA share
  (`data/supply/soma_tsy_weekly.csv`); SOMA lending par (`data/funding/nyfed_seclending`); stripped share
  (`data/supply/mspd_strips.csv`); futures-basket and CTD flag (`data/derived/basis/v1`); carry plus
  roll-down. Each feature is ranked to [-1, 1] within bucket and date.
- Target: the bond's 10-session return minus the DV01-matched return of its bucket's equal-DV01
  basket, bp of yield.
- Models: ridge (penalty) and a histogram gradient-boosted tree (depth 3, 200 iterations, learning
  rate 0.05), forecasts averaged. Hyperparameters chosen **once**: train 2012-01..2016-12, inner
  validation 2017-2018; then frozen.
- Walk-forward: for each test year Y = 2019 ... 2024, train on 2012-01-01 to the last session of Y-1
  minus a 10-session embargo (purge as in López de Prado 2018, *Advances in Financial Machine
  Learning*, Wiley), refit once in January, forecast every Friday of Y. Each year reported alone;
  nothing is refit inside a test year; no feature, model or parameter is changed after the first test
  year is read. 2025+ sealed for one final read.
- Trade: each Friday, in each bucket, long the top 3 and short the bottom 3 by forecast, DV01-neutral,
  two overlapping 10-session tranches; desk-v1 per leg; shorts at GC minus the SOMA fee.
- Control: the same machine on a shuffled target (dates kept, CUSIPs permuted) must earn about zero.

**Data.** `data/cash/fedinvest`, `data/cash/securities/*.parquet`, the files named above,
`src/ustalpha/cashrv/` (curve, events, financing, marks).

**Bets a year (counted universe).** 238-242 notes and 74-99 bonds a day in 2019-2024 (200 notes and
57 bonds in 2012). Six buckets x 26 non-overlapping 10-session periods = 156 bucket-periods a year,
each 3 + 3 bonds; correlation across buckets leaves perhaps 80-150 effective bets.

**Closest tested.** CRES-1/CRES-2 (one feature), CCARRY-1, every single-CUSIP clock card (IDXIN,
IDXOUT, REOPEN, NEWISS, DEMIN, DLVSTAT, SECLEND, STRIPNET, MMF397), DAILYML-1 (walk-forward but a
ZN time series). Difference: joint model, self-hedged inside the bucket, strict yearly walk-forward.

**Gross vs cost.** Each pair is two cash legs, about 0.07-0.1 bp a round trip; CRES-2's best single
feature grossed 0.10 bp. The model must reach 0.3 bp a pair, three times the best single feature.

**Honest prior: 0.05.** The features were chosen by people who have seen 2018-2024 cash results (the
walk-forward protects only against fitting the weights); combining near-zero effects usually gives
near zero (DAILYML-1, AGG-1).

---

### 7. XSROOT-WF-1: a walk-forward cross-sectional ranking of the six futures roots

**Mechanism.** Curve-shape bets across roots have simple, separately weak predictors (carry and
roll-down, value against a slow mean, momentum at three horizons, auction-cycle position, CTD
switches, open-interest change, TFF positioning by root, implied repo minus SOFR, option IV by root).
Ranking roots against each other removes the level factor that makes ZN timing hopeless (DAILYML-1:
OOS IC about zero) and turns each week into several curve bets. Machine-learned bond-premium
forecasts beat linear ones in the long-horizon literature (Bianchi, Büchner and Tamoni 2021, "Bond
Risk Premiums with Machine Learning", *Review of Financial Studies* 34(2)); at a one-week horizon and
net of cost that is unproven.

**Exact rule and out-of-sample protocol.** Roots ZT, ZF, ZN, TN (from 2016), ZB, UB. Target: each
root's next-week DV01-normalised yield change minus the cross-root average (curve shape only).
Features as listed, ranked across roots each Friday. Ridge plus a shallow tree, hyperparameters fixed
on 2010-06..2014 with 2015-2016 inner validation; walk-forward refit each January on all earlier
weeks (5-week embargo); test 2019 ... 2024 year by year. Trade: long the two highest, short the two
lowest forecasts, DV01-neutral, Friday 15:00 mark to next Friday; desk-v1 per leg. Control:
permuted-root target.

**Data.** `data/panels/rates_1m/v2`, `data/derived/basis/v1`, `data/cftc/`, `data/features/v1/option_chain`,
`configs/calendars/treasury_auctions_notes_bonds.csv`.

**Bets a year (counted roots).** 52 rebalances x 4 legs; the curve has about two to three
independent factors besides level, so roughly 100-150 effective bets a year.

**Closest tested.** CARRY-1, FLY-1, MMOM-1 (cross-sectional momentum on five roots), SLOPEPOOL-1,
XMOM-1, TSM-1, TFF-1, DAILYML-1, AGG-1. Difference: one model across roots, walk-forward, but its
inputs are those same failed predictors.

**Gross vs cost.** Four legs about 0.2 bp a week against a weekly curve-spread sd of several bp;
cost is not binding, signal is.

**Honest prior: 0.04.** Each input failed alone, DR#44 found no public net-of-cost futures curve/fly
Sharpe after 2018, and the combination is a known way to fit noise. Kept because the brief asked for
a meta design, and because a clean negative here closes the lane.

---

## Dropped (one line each)

- **SR3/Eurodollar single-contract and pack flies (a "CRES for STIR").** A 2-sigma single-contract fly
  is about one tick-v1 round trip and the pack fly only 3.4x (batch 13 feasibility note); no
  listed-fly cost model exists.
- **ZQ meeting-by-meeting path kinks.** STIR spreads cost about 0.62 bp for two legs against 0.26-0.42
  bp gross (STIR-1); per-meeting kinks are smaller than that.
- **Portfolio-netted CRES (all-bucket cash long-short of fitted residuals).** Netting removes the basis
  factor but not the problem: on a stable curve gross is 0.10 bp a trade, 1.4x the round trip (CRES-2).
- **OTRPRE-1 over all tenors with a futures bracket.** Closed by rule on the pre-sample; blocked on
  CUSIP repo data; OTRFLOAT-1 is already in round 3.
- **Treasury buyback CUSIP cross-section.** Only 2024-05..2024-12 lies before the seal, and the
  footprint overlaps OPS-1.
- **Bill cross-section against the SOFR path.** Five bill cards (BILLSR3-1, CMB-1, BILLREOP-1,
  BILLTAX-1, QTRBILL-1) found effects below funding drag or cost; desk-v1's bill-to-2-year cost
  mapping is an unverified ruling.
- **FRN discount-margin cross-section.** Eight FRNs a day; FRNDM-1 covered it.
- **EOM-1 on all seven roots.** The same 12 dates a year make it one bet; IDXDUR-1 (sizing) was not
  adopted.
- **The settlement-window rule on every root.** The SEAS family broke in 2025-2026 (AGG-WF-1).
- **Pooled intraday TA or chart models across roots.** TA-SCAN, TAD-1, CHART-1/2 and PAT-2 found no gross.
- **Surprise-based pooling across releases.** Needs consensus forecasts (bigger_edge §3); the
  realised-move proxies are done (GK-112, REL-1, ZQZT-1, NOWCPI-1).
- **Invoice or swap-spread cross-section across roots.** SWSP-1 failed; it is curve value under
  another name (DR#44), and the swap leg trades only through tick-v1 SR3 strips.
- **Netting many weak intraday edges into one position.** AGG-1 grossed 0.12x cost.
- **Positioning panels across roots (TFF, COT).** TFF-1, TFFAM-1, TFFSTIR-1 and CTACRD-1 found nothing;
  these inputs appear only inside XSROOT-WF-1.

## Sources

Repo: `research/STRATEGY_2026-12-08.md`, `research/book/AGG-WF-1.md`,
`research/book/AGGREGATOR_2026-12-08.md`, `research/ideas/bigger_edge_2026-12-09.md`,
`research/trials.csv`, `research/signals/L0/batch_2026-12-07_b12_clocks.md` (EVCRV-1),
`batch_2026-12-07_b13_stir.md` (fly feasibility), `batch_2026-12-08_b18_cash.md`,
`batch_2026-12-08_b28_noise.md` (NOISE-1), `batch_2026-12-08_b29_cres2.md`,
`batch_2026-12-08_b33_twins.md` (OTRPRE-1), `research/signals/PROCESS.md`, `research/signals/HOLDOUTS.md`.

Literature (titles and journals as published; URLs not re-checked except NBER):
Grinold (1989) *JPM* 15(3); Etula, Rinne, Suominen and Vaittinen (2020) *RFS* 33(1); Pasquariello and
Vega (2007) *RFS* 20(6); Fleckenstein, Longstaff and Lustig (2014) *JF* 69(5); Lou, Yan and Zhang
(2013) *RFS* 26(8); Brooks, Katz and Lustig (2018) NBER w25127, https://www.nber.org/papers/w25127;
Gu, Kelly and Xiu (2020) *RFS* 33(5); Bianchi, Büchner and Tamoni (2021) *RFS* 34(2); López de Prado
(2018) *Advances in Financial Machine Learning*, Wiley.
