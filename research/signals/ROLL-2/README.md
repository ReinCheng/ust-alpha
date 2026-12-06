# ROLL-2 · Roll pressure in the Treasury calendar spread (H1), with RREV-1, the pre-roll reversal (H2): pre-registration

Written by Claude on 2026-12-06, before any calendar-spread or outright price, settlement, open
interest value or return was read for this study. What was looked at:

- contract definitions in `data/ref/v1/instruments.parquet` (symbols, instrument class, expirations,
  first and last seen, minimum price increments) of the ZT, ZF, ZN, TN, ZB and UB outrights and
  their exchange calendar spreads, to fix the roll pairs, the instrument ids and the ticks
  (definitions 2 and 10);
- the CBOT delivery rules (FND = last business day of the month before the delivery month; first
  position day = the business day before FND) and a rule-based holiday calendar (definition 1);
- **row counts only**: for every roll 2010-08..2026-11 and every session FND−15..FND, whether the
  front, the next and the listed spread have a 1-minute bar starting 14:59 or 14:00-14:59 New York,
  and how many such bars (no open, high, low, close or volume column was selected); and the number
  of non-null settlement and open-interest records of the same instruments (values not read);
- `configs/holdouts.toml`, `configs/data_quality.csv`, every extract script in `scripts/`, the
  holdout scripts under `research/signals/*/`, and the published results of neighbouring studies
  (section 2, "Prior exposure");
- the sources in "Literature checked", fetched on 2026-12-06.

Changes after this point go under "Amendments" with a date and a reason; the original text stays.

Category: Calendar and flows › Futures roll (book C/D: eight sessions). Candidate cards 50 (ROLL-2)
and 51 (RREV-1) in `research/signals/QUEUE_proposal_2026-12-06.md`. One pre-registration and one
extract; **two hypotheses judged separately** (H1 decides ROLL-2, H2 decides RREV-1; neither
rescues the other). Study level **L1** (`PROCESS.md` section 1): Claude and Codex on development and
validation; the holdout is declared and removed from the extract but not run. An L1 pass of either
hypothesis may be raised to L2 (the power for L2 is there, section 4): Grok and Antigravity then
study it blind from the same brief, and the holdout is run once afterwards.

```
name / family / version: ROLL-2 (H1) and RREV-1 (H2) / calendar.futures_roll_spread / v1
lineage:        Barth, Kahn, Monin and Sokolinskiy (Fed Board, 2024): mutual funds hold long
                Treasury futures to reach their benchmark's duration; hedge funds are short. Berg and
                Stemp (OFR blog, 2026-08-19): asset managers avoid delivery and roll their longs in the
                10 trading days before FND; the next contract richens as they roll. Barth and Kahn (OFR
                WP 21-01): about 2.6% of open interest goes to delivery; positions roll before first
                position day. Counter-evidence: Bessembinder et al. (JFE 2016), predictable rolls
                attract liquidity. Gholizadeh and Narayanan (CME/Quantitative Brokers, 2018): not
                readable here (see "Literature checked"); not relied on.
mechanism:      Long holders (asset managers) must sell the expiring contract and buy the next one
                in a known ten-session window; if the short side (basis traders, who may roll or
                deliver) does not absorb that one-sided demand in advance, the front-minus-next
                spread falls over the window (H1). Early rollers push the spread before the window and
                liquidity providers lean against that push once the bulk of the roll arrives (H2).
question:       H1: does a short position in the listed front-minus-next calendar spread of ZN, ZB
                and UB, from the 15:00 mark of FND-10 to the 15:00 mark of FND-2, earn money after
                one spread tick plus fees, more than the same spread over the same business-day
                offsets in non-roll months? H2: does fading the spread's settlement change over the
                five sessions before that window, held over the same window, earn money after the same
                cost, beyond H1's drift and beyond the same rule in non-roll months?
target:         P&L per contract-roll in bp of yield of the front leg per unit (USD 3k DV01 per leg),
                and USD; inference on the series of roll dates (three roots averaged per date).
inputs+latency: the CBOT calendar (known years ahead); 1-minute bars of the listed spread and both
                outrights (15:00 marks); CME daily settlements (known the evening of the trade date)
                and open interest (used only once published).
universe/time:  quarterly rolls with FND 2010-06-07..2026-11-30 (development and validation to 2022);
                forward from the February 2027 roll.
landing shape:  book C/D, four rolls a year, three roots, eight sessions each; no net duration.
kill criteria:  section 7, fixed now.
```

## 1. Definitions

All clocks New York. Data from the study extract (`ustalpha.studies.roll2`, built by
`scripts/study_extract_roll2.py`); the calendar helpers in that module encode definitions 1-2 and
every study must use them.

1. **Business days.** Weekdays that are not CBOT Treasury futures holidays
   (`roll2.cbot_holidays`): New Year's Day (a Sunday holiday observed Monday; a Saturday one not
   observed), Martin Luther King Jr. Day, Presidents' Day, Good Friday, Memorial Day, Juneteenth (from
   2022), Independence Day, Labor Day, Thanksgiving, Christmas (Saturday holidays observed Friday,
   Sunday holidays Monday). Columbus Day, Veterans Day and the day after Thanksgiving are business
   days. Unscheduled closures are not in the list; a business day without a mark is handled by
   definition 5. **FND** of a contract = the last business day of the month before its delivery
   month; **FPD** (first position day) = FND−1; **FND−k** = the k-th business day before FND
   (`roll2.add_business_days`). FND is never inferred from volume, open interest or bar counts.
2. **Roll pair.** For each root and each FND: the **front** is the contract delivering in the month
   after FND's month, the **next** is the following quarterly contract, the **listed spread** is the
   exchange instrument `<front>-<next>` (`roll2.roll_schedule`). Instrument ids are matched in the
   definitions by symbol, instrument class (F or S), expiration month and listing on FND−10
   (`rolls()` holds them; symbols are reused a decade apart). The pair is "front and next" from the
   session after the previous roll's FND to FND+2; the extract keeps that span.
3. **Spread price convention.** The listed spread's price is front minus next, in points. Before
   scoring, each study checks this on development sessions where the listed spread has a 14:59 bar:
   the median of (listed C1 mark − SS) must lie within one outright tick of zero, where SS is the
   settlement spread of definition 6. If the listed spread turns out to be quoted the other way, its
   marks are negated and the study says so; nothing else changes.
4. **Rolls in scope.** H1 and H2 decide on ZN, ZB and UB. Every roll with FND in the window
   (section 2). TN (first roll 2016-02-29; before 2016 the TN code was another contract,
   `configs/data_quality.csv`) is secondary S3. ZT and ZF are controls (benchmark c).
5. **Spread mark M(s) on business day s**, by level (the level used is recorded per mark):
   (a) the listed spread's **C1 mark** (`PROCESS.md` 2b, `roll2.c1_marks`): the close of its bar
   starting 14:59, else of its last bar starting 14:00-14:58 of the same session;
   (b) else the **settlement spread** SS(s) of definition 6 (CME's own 15:00 mark of the pair);
   (c) else no mark. *Departure from C1, stated:* the fallback (b) is added because the listed spread
   trades thinly at some entries (section 2, coverage table); the synthetic difference of two
   outright trade prices is not used as a mark, because each leg is quantised at the outright tick
   (two to four spread ticks) and would add noise of the size of the effect.
   A day listed in `configs/data_quality.csv` (action `exclude`, root `*` or the root, schema `*` or
   `ohlcv-1m`) has no mark at level (a).
6. **Settlement spread** SS(t) = settle_px(front, t) − settle_px(next, t) from `settlements(root)`
   (trade date t; published the evening of t). Used for marks at level (b), for H2's signal, for the
   benchmarks and for one diagnostic.
7. **Entry and exit.** Entry session e = FND−10, exit session x = FND−2 (the session before FPD). If
   M(e) has no mark, e moves to the latest earlier business day with one; if M(x) has none, x moves
   to the latest earlier business day after e with one (a position is never held into FPD). In the
   calendar 2010-2026 the exit falls on the day after Thanksgiving (early close, no 14:00-14:59 bars)
   in 2010-11-26 and 2021-11-26: those exits use SS at level (b) if CME published a settlement for
   that trade date, else move to FND−3. A roll is dropped only if no exit later than its entry has a
   mark (listed with the reason). Every in-scope roll ends traded or listed.
8. **Unit and P&L.** One unit = USD 3k DV01 of the front leg, the same number of contracts in the
   next leg (one spread per contract pair; the next leg's DV01 differs by a few percent, the
   residual duration RDV-1 will measure). A spread change ΔM (points) is worth
   **ΔM_bp = 10^4 ΔM / (P_f(e) × D)** bp per unit long, with P_f(e) the front's C1 mark at entry
   (else its settlement on e) and the fixed durations D = ZT 1.9, ZF 4.1, ZN 6.3, TN 8.4, ZB 13.5,
   UB 18.5 (`roll2.points_to_bp`; as CRV-1, AUC-1, AUC-2). USD = 3,000 × bp.
9. **H1 (ROLL-2).** Short one unit from M(e) to M(x): gross g1 = −10^4 (M(x) − M(e)) / (P_f(e) D).
10. **H2 (RREV-1).** Signal s = SS(FND−11) − SS(FND−16) (the settlement spread's change over the five
    business days ending the session before entry; known before the 15:00 entry, and never the same
    print as the entry mark, so no bid-ask bounce enters the signal). Position p = −sign(s): short
    the spread after a rise, long after a fall; s = 0 → no trade (listed). Same e, x, marks and unit:
    gross g2 = p × 10^4 (M(x) − M(e)) / (P_f(e) D). If SS is missing on FND−11 or FND−16, the
    latest earlier business day with a settlement is used.
11. **Costs.** Decision **`spread-v1`** (proposed here; PROCESS section 3 has no spread cost yet):
    one tick of the listed spread on the trade date (by instrument id, symbol and date; 1/128 point
    for every ZN, ZB and UB roll 2010-2022 in the definitions; some ZT, ZF and late-2026 ZN spreads
    list 1/256) plus USD 2.50 per contract per leg per round trip:
    c = 10^4 (tick + 5 / mult) / (P_f(e) D), mult = USD 1,000 per point (ZT 2,000)
    (`roll2.spread_v1_bp`). Net = gross − c. **Stress `tick-v1` on two outright legs** (as if the
    spread were legged): one front tick + one next tick + USD 2.50 per leg
    (`roll2.tick_v1_legs_bp`). **Desk view** (reported, never a gate): `desk-v1` four orders at
    USD 3k DV01 (two per leg), from the extract's `desk_cost.toml`. Rough sizes at 2010-2018 prices
    (own arithmetic): spread-v1 ZN 0.16, ZB 0.063, UB 0.042 bp a round trip (mean 0.088); the legged
    stress ZN 0.45, ZB 0.33, UB 0.22 bp.
12. **Windows** are assigned by FND (section 2).

## 2. Windows (`configs/holdouts.toml`, `[roll2]`; by FND)

| window | FND dates | rolls (ZN, ZB, UB each) | contract-rolls | TN | use |
|---|---|---|---|---|---|
| development | 2010-06-07 .. 2018-12-31 | 34 (2010-08-31 .. 2018-11-30) | 102 | 12 (from 2016-02) | design; gate on 2015-2018 (16 rolls) |
| validation | 2019-01-01 .. 2022-12-31 | 16 | 48 | 16 | veto only |
| holdout | 2023-01-01 .. 2026-11-30 | 16 | 48 | 16 | declared, removed from the extract, not run at L1 |
| forward | rolls from 2027-02 | 4 a year | 12 a year | 4 a year | the one fully clean confirmation |

Development splits 18 rolls in 2010-2014 and 16 in 2015-2018.

**Instrument choice: the listed spread, decided by row counts.** Share of rolls whose instrument has
a bar starting 14:00-14:59 New York on the session (development / validation):

| root | listed spread at FND−10 | next outright at FND−10 | front at FND−10 | all three at FND−2 | 14:59 bar present, FND−10..FND−2 sessions: spread / next / front | spread bars 14:00-14:59 per session, median |
|---|---|---|---|---|---|---|
| ZN | 32/34 / 15/16 | 34/34 / 16/16 | all | 33/34 / 15/16 | 68% / 88% / 98% (dev) | 20 (dev), 49 (val) |
| ZB | 34/34 / 12/16 | 34/34 / 16/16 | all | 33/34 / 15/16 | 56% / 83% / 98% | 13, 25 |
| UB | 24/34 / 15/16 | 19/34 / 13/16 | all | 33/34 / 15/16 | 47% / 61% / 98% | 8, 50 |

The listed spread has an hourly mark as often as, or more often than, the next outright (in UB
development, 24 of 34 entries against 19 of 34), it is the instrument the desk would trade, and its
tick is a quarter (ZB, UB: an eighth) of the outright tick. The synthetic difference needs both legs
and carries two outright ticks of rounding. So the decision instrument is the listed spread, with
CME's settlement spread as the stated fallback (definition 5). Every missing mark at FND−2 is a
session with no bars at all in any leg (the two early closes of definition 7). Studies report the
share of marks at each level.

**Prior exposure, stated in full.**

- **No study ever read a calendar-spread price or a front-minus-next difference.** Every study
  extract keeps outrights only: by `rolls_volume.parquet` front and second ids (built from class F
  definitions only, `ustalpha.data.reference.build_rolls`), or by outright symbol patterns
  (EQS-1, SEP-1, REB-1, XA-1, ZQ-1, STIR-1); PRE-1 drops spread ids from its 1-second table. CARRY-1's
  Claude report proposed a futures-implied carry from the front-versus-second spread for round 2;
  CARRY-1 had no round 2, so it was never computed. COI-1's spliced series is of commodities. One
  caveat: before MDP 3 (2015-11-20) the vendor's outright bars may contain prints from spread-leg
  executions (`ustalpha.data.panels`); that is an outright read, not a spread read.
- **Outright windows around FND that were read, all for other questions:**
  - **EOM-1** (Claude, Codex, Grok, Gemini; development and validation 2010-06..2022-06, ZT, ZF, ZN,
    TN, ZB, UB; holdout ZN and ZF 2022-07..2026-10): in roll months its month-end window T−3..T is
    FND−3..FND, read in the **next** contract (Amendment 2: the second contract when the front's FND
    is on or before the exit) at 15:00 and 16:00, and it reported month-end returns split by roll
    month. This is one leg of H1's spread over H1's last session (FND−3→FND−2), outright, for a
    duration question.
  - Studies using "the front, or the second from the front's FND" (SEAS-1, SEAS-2, REF-1, ATT-1, CRV-1,
    OFI-1, XA-1, REB-1, FOMC-1) read the volume front's prices in every session of every roll window
    (front until the volume switch, then the next), unconditionally. C1-convention studies (TSM-1,
    HLW-1, INV-1, CARRY-1, COI-1, ANN-1, MMOM-1, AUC-2, OPS-1 and others) rolled at the volume switch,
    which falls inside FND−10..FND−2.
  - **2023-2026 (this holdout's dates)**: the SEAS-1 holdout read ZN, UB and TN outright prices in
    every session to 2026-11-20; EOM-1's holdout the next contract FND−3..FND (ZN, ZF) in roll months
    2023-02..2026-08; SEAS-2c's UB and ZB 18:00-00:00 every session; OFI-1's five-root flow and ZF
    returns in US hours 2023-01..2025-07; AUC-1b's UB 10:00-13:55 on auction days (20- and 30-year
    auctions often fall in FND−15..FND−2); COMBO-1 replayed those trades. None differenced two
    contracts or conditioned on the roll calendar, and none read a listed spread or a settlement
    spread.
- **Consequence.** The holdout (and validation) is clean for this family and footprint. The author
  knows the general history of 2019-2026 (the March 2020 basis unwind, the 2023-2025 growth of the
  basis trade) but no roll-window spread statistic of any period.

## 3. Statistics

Per window (development and validation separately, never pooled; the holdout once if raised to L2),
for H1 and H2 separately:

- per contract-roll: mean gross, mean cost and mean net (bp and USD at USD 3k DV01 per leg), median,
  standard deviation, hit rate; by root (ZN, ZB, UB) and pooled;
- **the inference series is the roll date**: the mean net of the three roots on each FND (the three
  roots roll on the same days and are correlated). NW t of that series ordered by FND, lag
  max(floor(4(T/100)^(2/9)), 2); annualised Sharpe with four roll dates a year; best and worst roll
  date and the mean without each; leave-one-year-out t range; by year; 2010-2014 and 2015-2018;
- the share of marks at each level of definition 5, and H1 and H2 on rolls where every mark is at
  level (a);
- the `tick-v1` legged stress and the desk view (USD 3k DV01 only).

**Benchmarks.**

- (a) **Zero.**
- (b) **Same window, non-roll months (gate for H1).** For each roll and the same pair, the two
  calendar months before the roll month (December and January for a February roll, and so on): the
  short spread from SS(L−10) to SS(L−2), where L is the month's last business day and L−k counts
  business days (the same offsets as H1, so month-end timing, carry and EOM-1's month-end flow are
  matched, but no roll is due). Settlement marks only. H1 is also computed on settlement marks
  (H1-settle: SS(e) to SS(x)). The gate statistic is, per contract-roll, **H1-settle minus the mean
  of its two controls**, averaged by roll date; report its mean and NW t.
- (c) **Controls ZT and ZF**: H1 and H2 at their own `spread-v1` cost; reported, never decide. (Their
  spread tick costs about 0.3 bp or more a round trip at USD 3k DV01; the scout excluded them.)
- (d) **Reversal in non-roll months (gate for H2).** The H2 rule in the same two non-roll months:
  signal SS(L−11) − SS(L−16), hold SS(L−10) to SS(L−2), settlement marks. Gate statistic: per
  contract-roll **H2-settle minus the mean of its two controls**, averaged by roll date.
- (e) **Drift-neutral H2 (gate for H2).** g2_dn = p × (ΔM_bp,long − d̄), where ΔM_bp,long is the
  long-spread move of definition 8 over the roll's window and d̄ is the mean of ΔM_bp,long over all
  earlier rolls of the same root (expanding, from 2010-08; at least eight earlier rolls, so the first
  eight rolls of each root are not scored on this statistic). It removes the part of H2 that only
  rides H1's drift.

**Diagnostics (reported, not tests):** the mean long-spread move of each step FND−10→FND−9, …,
FND−3→FND−2 (where in the window the move happens; the last step is EOM-1's session); the front's
open-interest share OI_front / (OI_front + OI_next) by offset FND−15..FND+1 (published values only),
to show the roll's timing in our data; H1 on listed-spread marks only vs settlement marks only; the
February and May 2020 rolls beside the March 2020 basis unwind; H1 regressed on the ZN outright yield
change over the same window (the spread must not be a level bet); the price-convention check of
definition 3.

## 4. Power, written down now

Noise (own prior, not a measurement; the card's figure): the spread's change over eight sessions has
a standard deviation of about 0.4 bp of front-leg yield in ZN and 0.3 bp in ZB and UB, with
cross-root correlation about 0.5, so the roll-date mean of the three has sd ≈ **0.29 bp**.

- **Development (34 roll dates):** standard error 0.29 / √34 ≈ 0.050 bp. NW t ≥ 1.5 needs a mean
  net of about **0.075 bp a contract-roll** (the minimum detectable effect, MDE), i.e. a mean gross
  of about 0.16 bp after the mean spread-v1 cost of 0.088 bp, **about three spread ticks averaged over
  the three roots** (one tick ≈ 0.098 bp in ZN, 0.039 in ZB, 0.026 in UB at 2010-2018 prices). For
  80% power the mean net must be about 0.116 bp (gross about 0.20 bp).
- **The 2015-2018 gate (16 roll dates):** standard error 0.073 bp; a true net of 0.075 bp is positive
  with probability about 0.85.
- **Validation (16 roll dates):** standard error 0.073 bp; same.
- **Holdout (16 roll dates, at L2):** a true net of 0.075 bp clears NW t ≥ 1.0 about half the time;
  the holdout gate is weak and the forward window adds 4 roll dates a year.
- **Literature-implied size (own arithmetic in card 50, not a result):** 0.1-0.3 bp gross. The test
  detects the upper half of that range; a true gross of 0.10 bp (net about 0.01) is invisible.
- If the true noise is twice the prior, every MDE doubles; the studies report the realised sd so
  that the power can be read after the fact.
- **H2** has the same sample and noise: MDE about 0.075 bp net per contract-roll.
- **Dollars at the decision size:** a net 0.1 bp on three roots and four rolls a year is about
  USD 3,600 a year at USD 3k DV01 per leg (Sharpe on the roll-date series about 0.1 / 0.29 × 2 ≈
  0.7). The case is risk-adjusted and scalable (a calendar spread carries a small fraction of an
  outright's risk); size is a use question (PROCESS section 3, risk budget) and never enters the
  verdict.

## 5. Secondary family (development only; every variant counted; Holm, one-sided, within each hypothesis)

H1 (four tests):

1. **S1 peak days:** H1 from FND−5 to FND−2.
2. **S2 late roll (dose):** H1 only on rolls whose front open-interest share at entry
   (OI_front / (OI_front + OI_next), the last values with `open_interest_at` before the 15:00 entry)
   is above the root's expanding median over earlier rolls (at least eight earlier rolls; the first
   eight of each root are not traded under S2). The mechanism says the pressure scales with what is
   still to be rolled.
3. **S3 TN:** the H1 rule in TN at its own spread-v1 cost (12 development rolls from 2016-02).
4. **S4 index-roll minute** (Gemini DR#8 item 4, unverified: index products roll at FND−3, 15:00):
   short the listed spread from the close of its bar starting 14:54 to the close of its bar starting
   15:04 on FND−3, one spread-v1 cost; a roll without both bars is not traded under S4 (listed).

H2 (two tests):

5. **R1 sized:** position p × min(|s| / sd_8, 2), sd_8 the standard deviation of s over the root's
   previous eight rolls (the first eight rolls of each root are not traded under R1); cost scales
   with the size.
6. **R2 longer signal:** s = SS(FND−11) − SS(FND−21).

6 tests. Reported, not counted: the stress, the desk view, by year, by root, the benchmarks, the
diagnostics, ZT and ZF. The deflated Sharpe counts five rules for ROLL-2 (H1, S1-S4) and three for
RREV-1 (H2, R1, R2); the settlement-marked versions and the benchmarks are reported apart.

## 6. Expectations written down now

My prior for H1 is moderate. For it: a forced, dated, sizeable long roll (asset managers' long
futures near USD 1.7 trillion by late 2025, OFR chart), and the OFR's statement that the next contract
richens as asset managers roll. Against it: the roll is the most predictable flow in the market, the
listed spread book is deep and one tick wide, and Bessembinder et al. show that predictable rolls
attract liquidity rather than predators; the front's delivery option loses value as delivery nears,
which pushes the spread up and works against H1, and benchmark (b) only partly removes it (its
windows sit earlier in the front's life). I expect a development gross of zero to 0.15 bp, below
the MDE, and a fail on cost in ZN, where one spread tick is about 0.1 bp. H2 has no published
evidence I could read; my prior is near zero. A fail of both closes the roll family for the
calendar spread on our data; the basis book (cash, repo, CTD) is where the mechanism would be
traded properly.

## 7. Kill criteria (fixed now; judged at `spread-v1` and USD 3k DV01 per leg)

H1 (ROLL-2):

1. **Development:** mean net per contract-roll (ZN, ZB, UB pooled) ≤ 0, or NW t of the roll-date
   series < 1.5 → reject.
2. **Development, later half:** mean net over the 2015-01..2018-12 rolls ≤ 0 → reject.
3. **Development benchmark (b):** mean of H1-settle minus its non-roll controls ≤ 0 → reject (a
   drift of the spread, not the roll).
4. **Sign:** mean gross in ZN and mean gross of ZB and UB pooled of opposite signs in development →
   reject (no common mechanism).
5. **Validation:** mean net ≤ 0 → reject.
6. **Stress:** if 1-5 pass but the development mean net under the legged `tick-v1` stress is ≤ 0,
   the verdict is at most `watch` (the edge needs the spread book at one tick).
7. **Holdout** (only if raised to L2; Claude, once, after four studies and round 2): mean net ≤ 0 →
   reject; otherwise `validated` if NW t ≥ 1.0, else `watch`.

H2 (RREV-1):

1. **Development:** mean net ≤ 0 or NW t < 1.5 → reject.
2. **Development, later half:** 2015-2018 mean net ≤ 0 → reject.
3. **Drift-neutral (e):** development mean of g2_dn ≤ 0 → reject.
4. **Benchmark (d):** mean of H2-settle minus its non-roll controls ≤ 0 → reject (a reversal that
   exists without the roll).
5. **Validation:** mean net ≤ 0 → reject.
6. **Stress:** as H1 item 6.
7. **Holdout:** as H1 item 7.

An L1 verdict line states the power (section 4) beside the result.

## 8. Process

`research/signals/PROCESS.md` (fast track, section 2a; conventions, section 2b, with the departure
in definition 5 stated): this file and `[roll2]` before any study; the `spread-v1` cost ID to be
added to PROCESS section 3 before dispatch (it is proposed here, not yet in the table); a
`pending_studies.toml` entry if raised to L2; the extract built once by
`scripts/study_extract_roll2.py` (rolls with FND before 2023; it refuses to overwrite); Claude and
Codex study it alone from `research/briefs/signal_roll2_study.md`; review; round 2 (at most ten
variants each, chosen on development only); a holdout only at L2, with the plan and script committed
before the one run; FINAL, `decision.json` (one per hypothesis), trials, registry, page.

## Literature checked (2026-12-06)

- Barth, Kahn, Monin and Sokolinskiy, "Reaching for Duration and Leverage in the Treasury Market",
  Federal Reserve Board, version of 2024-05-24 (text read, abstract and introduction):
  https://www.frbsf.org/wp-content/uploads/Kahn-paper.pdf (SSRN 4816018). Mutual funds use long
  Treasury futures to match benchmark duration; they are about 53% of asset managers' long futures
  (USD 579 billion notional in June 2023) and 31% of long open interest, and 62% of the 2021-2023
  rise in long open interest; hedge funds take the short side. No roll-window or spread result.
- Barth and Kahn, "Hedge Funds and the Treasury Cash-Futures Disconnect", OFR Working Paper 21-01,
  2021-04-01 (text read):
  https://www.financialresearch.gov/working-papers/files/OFRwp-21-01-hedge-funds-and-the-treasury-cash-futures-disconnect.pdf .
  Section 2 (printed pp. 10-11): CME reports only 2.6% of open interest goes to delivery; most
  contracts are rolled before first position day. Section 4 (printed pp. 19-20): over 1992-2020
  futures were on average cheap to cash, but in the last decade overvalued, most clearly at the
  "second roll date" where basis trading concentrates; t-statistics large in 2- and 5-year futures
  and "much smaller for bond futures". So the richness the card leans on is weakest in ZB and UB,
  the two roots where the spread is cheapest to trade.
- Berg and Stemp, "Hedge Funds' Cash Treasury Holdings Reach $2 Trillion", OFR blog, 2026-08-19 (text
  read): https://www.financialresearch.gov/the-ofr-blog/2026/08/19/hedge-funds-cash-treasury-holdings/ .
  Asset managers typically avoid delivery and roll their longs in the 10 trading days before FND; as
  they roll, the next contract's option-adjusted basis net of carry typically becomes more negative;
  hedge funds' short futures USD 1.4 trillion in Q4 2025 (asset managers' longs about USD 1.7
  trillion read from the chart, not the text). No calendar-spread figure. This fixes H1's window.
- Bessembinder, Carrion, Tuttle and Venkataraman, "Liquidity, resiliency and market quality around
  predictable trades: Theory and evidence", *JFE* 121(1), 2016, 142-166 (record and abstract read):
  https://econpapers.repec.org/RePEc:eee:jfinec:v:121:y:2016:i:1:p:142-166 . Around a large ETF's
  predictable rolls, bid-ask spreads narrow, depth rises, resiliency improves; more accounts supply
  liquidity on roll dates; no evidence of systematic predatory trading. The counter-evidence for H1;
  the resiliency half is H2's mechanism.
- Gholizadeh and Narayanan, "A Descriptive Study of U.S. Treasury Futures' Calendar Spread Around the
  Roll Period", CME Group, 2018-08-20:
  https://www.cmegroup.com/market-data/files/a-descriptive-study-of-us-treasury-rolls-aug-20-2018.pdf .
  **Not read**: one fetch on 2026-12-06 timed out (CME also refused automated downloads to the scout
  the same day). A search-engine summary says it used settlement prices 1980-2018 and found the spread
  tends to fall over a ten-day roll period; that is unverified and nothing here relies on it. A
  Quantitative Brokers white paper (2024-02, "Asset Manager's Position Of 10-Year Treasury Futures And
  Calendar Spread Changes", https://quantitativebrokers.com/whitepapers/2024-02) is reported by the
  same search summary to find asset-manager positions correlated with roll-period spread changes; the
  page fetched on 2026-12-06 did not show it (client library on request): **unverified**, not relied
  on. Both should be downloaded by hand before results are read; if either gives window definitions
  that differ from definition 7, that is noted in the review, not used to change the rule.
- Gemini Deep Research #8 (`research/lit/gemini_app/roll_2026-12-02.md`, unverified): no verified roll
  drift; index products roll at FND−3 15:00 (S4).

## Amendments

(none)
