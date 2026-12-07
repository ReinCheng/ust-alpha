# EVP-1 · Selling one-day at-the-money Treasury weekly option straddles over payroll and FOMC: pre-registration

**Closed 2026-12-07 before freezing: not tradable.** The owner confirmed that the desk cannot trade
options on futures. No holdout was declared, no extract was kept, and no option P&L was computed in
any window. The text below is the draft as it stood, kept as a record of the design; if the desk's
mandate changes, it must be re-registered (dates, prior exposure and windows re-checked) before any
number is computed.

Written by Claude on 2026-12-07. The hypothesis comes from published work before any of our data was
read for it: on the night before an employment report or an FOMC statement, the implied variance of
Treasury weekly options rises, and part of that rise is a premium over the variance that follows
(Wright, "Event-day Options", NBER 28306, 2020; Journal of Time Series Analysis 2025). A seller of the
one-day at-the-money straddle collects it. What was read for this registration: the evidence cards
`research/lit/event_variance/` (Claude's reading in its README), the cost cards
`research/lit/option_costs/` and the measured widths `research/data_reports/option_spreads.md`
(standard `OZN` options only; weekly options were not in that measurement), the chain's coverage
report `research/data_reports/option_chain.md`, and a count of event days with a same-day weekly
expiry and a previous-session IV (no prices: section 2b). **No straddle P&L, option return or
realized-versus-implied comparison has been computed by anyone in this project, in any window.**

Category: Volatility and options › Event variance premium (book C: overnight to one day). Study level
**L2**. Instruments: CME weekly options on 10-year note futures (Friday weeklies `ZN1`, `ZN2`, `ZN4`;
Wednesday weeklies `WY1`-`WY4`), with 30-year (`ZB1`.., `WB1`..) and 5-year weeklies as secondaries;
hedges in the option's own underlying future.

```
name / family / version: EVP-1 / options.event_variance_premium / v1
                (neighbour of VRP-1's options.variance_risk_premium: one-month strangles, a
                different tenor and clock; overlapping events are reported in both)
lineage:        Wright (NBER 28306, Tables 2 and 5: 10-year employment premium 0.077, s.e. 0.018;
                FOMC 0.031, s.e. 0.015; 2011-2020, gross, unhedged); Bauer, Lakdawala and Mueller
                (Economic Journal 2022, Table C.3: short ATM Eurodollar straddles over FOMC, Sharpe
                1.4-2.2 gross); queue card 25 (research/signals/QUEUE_proposal_2026-12-04b.md).
mechanism:      Hedgers buy protection for a known jump date and dealers who sell it ask for
                compensation for the jump risk; the event-night implied variance therefore exceeds the
                variance that is realised on average. A straddle struck at the money and delta-hedged
                at entry earns that premium and pays the event's surprise.
question:       Does selling the one-day ATM straddle on the 10-year weekly option at the settlement
                before each payroll Friday and scheduled FOMC Wednesday, hedged at entry and held to
                expiry, earn a positive net P&L after option and futures costs at N contracts a leg?
target:         H1 (decides). Net USD per event per unit, and bp per USD 3k DV01 (USD / 3,000).
inputs+latency: Daily exchange settlements (14:00 Chicago), `features/v1/option_chain`; every value used
                at session s is published by `available_at` of s; every trade fills at a settlement of
                s or later. Event dates from `configs/events/us_bls_0830_2009_2026.csv` (empsit) and
                `configs/calendars/fomc_dates.csv` (kind statement), both published in advance.
universe/time:  Payroll Fridays from 2011-02, FOMC Wednesdays from 2017-06, to 2026-11-20.
landing shape:  book C, one straddle held one session, about 16 events a year.
kill criteria:  section 7, fixed at freezing.
```

**Candidate card (`PROCESS.md` section 1).**

| field | content |
|---|---|
| question | Does a short one-day ATM 10-year weekly straddle over payroll and FOMC earn more than its costs? Benchmark: zero, and the unhedged straddle. Falsified by a holdout mean net ≤ 0 or NW t < 1.0 (section 7). Decision it changes: whether an event-volatility sleeve, uncorrelated by construction with the directional calendar sleeves, enters the book. |
| sample | About 105 development, 72 validation and 68 holdout events (section 2). |
| portfolio fit | Short volatility for one session on known dates. Overlaps FOMC-1 (directional, FOMC days) and VRP-1 (short one-month strangle) on the same dates; the book caps the sum by vega. |
| counterparty | Buyers of event protection (asset managers, macro funds hedging a print); the trade is a risk transfer, not a forecast. |
| level | L2: round 1 by roles, red team, one holdout run by Claude, then a forward ledger. |
| owner question | Treasury futures options are not on the desk's tradable list (`AGENTS.md`). The verdict does not depend on it; the use field stays `none` until the owner confirms. |

## 1. Definitions

Prices from the settlement chain (`features/v1/option_chain`). A session is a valuation date of the
chain. Point = USD 1,000 per contract.

1. **Events.** A payroll day is an `empsit` release date; an FOMC day is a scheduled statement date
   (kind `statement`; unscheduled meetings are excluded by name: 2020-03-03 and 2020-03-15). An event
   L is kept if an `OZN`-family option (weekly or standard) on ZN expires on L: Friday weeklies or a
   standard expiry for payroll days, Wednesday weeklies for FOMC days. Events without such an expiry
   (payroll on a Thursday or after a shutdown, FOMC before the Wednesday weeklies) are skipped and
   listed.
2. **Entry session** E(L): the last chain session before L. If E has no settlement for the chosen
   strike's call or put, the event is skipped and listed (no substitute session: the premium belongs
   to the event night).
3. **Strike:** the strike of the series expiring on L nearest F_E (the settlement of its underlying
   future on E), ties to the lower strike; call and put at that strike.
4. **Size.** One unit = N contracts on each leg, N = round(3,000 / (F_E × 1,000 × 6.3 / 10,000)) as in
   VRP-1 (S3: duration 15 for ZB, S2: 4.1 for ZF).
5. **Hedge (causal, once).** At E, the hedge holds h = round(N × (Δ_call + Δ_put)) contracts of the
   underlying future (sign set so the hedge offsets the short straddle's delta), with each Δ the
   undiscounted Black-76 futures delta from that leg's IV at E − 1, F_E and the time to expiry at E. If
   a leg has no IV at E − 1, the ATM IV of the same series at E − 1 is used; if none, h = 0 (an ATM
   straddle's delta is near zero). The fill is at F_E and pays `desk-v1`. Sensitivity (reported):
   no hedge.
6. **Expiry.** On L the legs are valued at intrinsic on the futures settlement F_L (the chain column
   `intrinsic_px`; strictly in the money is exercised); the assigned future and the hedge close at
   F_L. The expiry-day option settlement is never used. Early exercise is ignored (one session).
   Wednesday weeklies allow no contrary instruction; Friday weeklies do; both are treated as
   exercised strictly in the money on F_L (a stated limitation).
7. **P&L** per unit: N × 1,000 × (call_E + put_E − intrinsic_call,L − intrinsic_put,L) + h × 1,000 ×
   (F_L − F_E) − costs.
8. **Costs (decision `opt-v1`, `PROCESS.md`):** entry crosses two ticks (1/64) of the option per
   contract on each leg plus USD 1.71 fees per contract; USD 0.55 per exercised or assigned
   contract; hedge and delivered futures pay `desk-v1` for an order of that many contracts. **Stress
   `opt-v1.5`** (three ticks). Reported beside both: **`opt-m1`** (half a tick, the width measured for
   standard `OZN` options in 2025-12..2026-11; weekly widths not measured) and the break-even ticks.
9. **Windows** by event date L (section 2). Theoretical-flag rows are used; a sensitivity drops
   events with a theoretical-flagged leg. The futures delta is undiscounted and the options are
   treated as European (Black-76, flat 3%): declared limitations.

## 2. Windows (`configs/holdouts.toml`, `[evp1]`, by event date)

| window | events (payroll + FOMC with a same-day expiry and an IV at E − 1) | status | use |
|---|---|---|---|
| development | 2011-02 .. 2018-12: about 94 + 11 | option payoff never computed | gate 1 |
| validation | 2019-01 .. 2022-12: about 48 + 24 | option payoff never computed | gate 2 |
| holdout | 2023-01 .. 2026-11-20: about 44 + 24 | weekly option data never read (2b) | decides, once |
| forward | from 2026-12 | data that do not exist yet | validated |

Counts are from a query of expiry dates and the presence of an IV, no prices (2b).

### 2b. Prior exposure, stated in full

- **Weekly option settlements 2011-2022 were read** by OPX-1 (open interest and pinning on weekly
  expiry days; development and validation), GAM-1 (L0, development only) and INTRA-1 (Block F option
  features). None computed an option P&L or realized versus implied variance.
- **Wright's published tables cover 2011-2020**, inside development and validation: the sign and size
  of the gross premium there is public and is the source of this hypothesis.
- **2023-2026 weekly option data were never read.** The spread measurement of 2026-12-07 read trades
  of the standard `OZN` and `OZF` roots only (weekly roots are separate). The event counts above used
  expiry dates and the presence of an IV, not prices.
- Unrun holdouts on the same dates that read ZN options: `[vrp1]`, `[vol1]`, `[opx1]`. FOMC-1's
  holdout (ZN futures on FOMC days) has run; ZN's realised moves on 2023-2026 FOMC days are known to
  the author in aggregate.

## 3. Statistics

Per window, never pooled, the holdout read once: events, mean premium collected, mean gross, mean
cost (option and hedge), mean net per event in USD per unit and bp per USD 3k DV01; median, s.d., hit
rate, skewness, worst and best event and the mean without each; NW t of the event series in date
order (lag max(floor(4(T/100)^(2/9)), 2)); annualised Sharpe √(events a year) × mean / s.d.; by year;
by event type (payroll, FOMC); net at one, two and three ticks and at `opt-m1`, break-even ticks;
the theoretical-flag sensitivity; the no-hedge sensitivity.

**Benchmarks (reported, never gates):** zero; the unhedged straddle; Wright's variance measure on our
data (E's ATM implied variance for the session minus the squared log change of the futures from E's
to L's settlement; a description, not a P&L).

**Stress table:** the five worst events of each window with dates and the realised futures move.

## 4. Power, written down now (published numbers; no data read)

Wright's 10-year employment night: extra implied variance 0.233 (price variance, %²) on a base
one-day variance of about 0.19 at 7% annual volatility; the premium is 0.077, about 18% of the event
night's total implied variance. The ATM straddle is then worth about 0.57 point (about 37 ticks; one
2016 quote put the pre-payroll straddle near 40) and the seller keeps, on average, about 3-4 ticks a
straddle gross. Decision cost: 4 ticks a straddle plus about 0.2 tick in fees; `opt-m1`: 1 tick.
**Prior for the net mean at `opt-v1`: about zero (−1 to +1 tick a straddle); at `opt-m1`, +2 to +3
ticks** (USD 1.3-2.0k an event per unit). A straddle's one-day payoff has an s.d. of about 25-30
ticks, so the per-event Sharpe is about 0.1 even at `opt-m1`: holdout t ≈ 0.1 × √68 ≈ 0.8. The
holdout cannot validate on this prior; a pass needs a premium well above Wright's 2011-2020 average.

## 5. Secondary family (at most three; reported in every window, never decide; Holm one-sided)

1. **S1, payroll only** (H1's Friday events).
2. **S2, FOMC only** (H1's Wednesday events).
3. **S3, 30-year weeklies** (`ZB` Friday and Wednesday families, the H1 rule; Wright's largest
   coefficients; duration 15, ZB hedge, `desk-v1` ZB).

## 6. Expectations written down now

Wright's premium is gross and the decision cost is of its size. I expect development to show a
positive gross premium and a net near zero at `opt-v1`, payroll stronger than FOMC before 2017 and
weaker after, and the holdout to fail at `opt-v1`. My prior that the holdout passes the watch gates is
about one in four; that it validates, about one in twenty. The study is worth running because it is
cheap next to VRP-1 (same chain, same code) and because a clean gross premium with the measured width
would make the desk's actual option cost the deciding fact.

## 7. Gates (fixed at freezing)

Each window at `opt-v1`, USD 3k DV01 of underlying per unit, H1 only.

1. **Development:** mean net > 0 and NW t ≥ 1.0, else **rejected**.
2. **Validation:** mean net > 0, else **rejected**.
3. **Holdout** (Claude, once): mean net ≤ 0 → **rejected**; NW t < 1.0 → **rejected**.
4. **Tail:** in every window, the worst event's loss must be recovered by the cumulative net within 24
   later events (cannot check with fewer than 24: reported); a failure → **rejected**.
5. Otherwise holdout NW t ≥ 2.0 → **validated**; else **watch**, use **forward watch** (`none` while
   the owner question is open).

**Forward** (after watch): at 32 and 48 forward events, mean net ≤ 0 → rejected; holdout-plus-forward
NW t ≥ 2.0 → validated; at 48 otherwise closed as watch.

If H1 is rejected at `opt-v1` while its gross mean is positive with t ≥ 2.0 in development and
validation and its net at `opt-m1` passes every gate, the verdict stays **rejected** and FINAL says so
in one line: the sleeve then depends on a desk quote for weekly options, which is an owner question,
not a re-test.

## 8. Process

`PROCESS.md` applies (studies by role):

- **Extract** `scripts/study_extract_evp1.py` → `data/studies/evp1/`: chain rows of the ZN, ZF and ZB
  Friday and Wednesday weekly families and of standard `OZN` expiries that fall on an event day,
  with trade and expiry dates ≤ 2022-12-31; futures settlements; sessions; the event list; the desk's
  per-order cost for ZF, ZN and ZB at USD 3k DV01.
- **Round 1:** Codex (implementation, sharing VRP-1's settlement, hedge and expiry functions) and
  Claude (mechanism: event-night implied variance against realised, by year and event type; surprise
  size against loss). Blind to each other.
- **Red team** (Antigravity or Grok); **holdout** run once by Claude with plan and script committed
  first; then FINAL, `decision.json`, trials, registry, page.

## Mechanism and sources

- `research/lit/event_variance/README.md` and `grok/cards.md`: Wright's Tables 2 and 5 (with the
  unresolved sign of his equation 4.2: the prose and the table ratios say sellers earn the premium);
  Bauer, Lakdawala and Mueller's FOMC Eurodollar straddles; Choi, Mueller and Vedolin; CME weekly
  option articles (Friday weeklies are used for payroll, Wednesday weeklies for FOMC and CPI; 2019
  Friday-weekly volume on payroll days about twice the average).
- `research/lit/option_costs/README.md` and `research/data_reports/option_spreads.md`: ticks, fees,
  and the measured width of standard `OZN` options.

## Amendments

(none)
