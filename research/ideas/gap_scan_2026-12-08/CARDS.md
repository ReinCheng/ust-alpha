# Gap scan 2026-12-08: new forced-flow and benchmark-clock cards

Scout: Claude agent, 2026-12-08. Idea selection only. No return, P&L, IC or backtest was computed.
Data files were opened only to check coverage, column names and row counts.

Inputs read: `AGENTS.md`, `research/signals/PROCESS.md` (sections 1, 3, 4), `research/book/AGGREGATOR_2026-12-08.md`,
`research/STRATEGY_2026-12-08.md`, `research/book/ledger.md`, `research/trials.csv` (every signal and params),
every `research/signals/L0/batch_*.md` and the candidate list of `research/signals/L0/trials.jsonl`,
`research/signals/registry.toml`, `research/signals/in_study.toml`, `research/ideas/screen_2026-12-05/SHORTLIST.md`,
`research/ideas/gap_scan_2026-12-07/`, `research/ideas/brainstorm_2026-12-08_cash.md`, the scout files of 2026-12-07,
`research/signals/SEAS-1/FINAL.md`, `research/signals/OPS-1/README.md` and `review_l2.md` (to check overlap).

Citations: this scout ran without network, so no source URL was fetched. Every paper named below is
one I am confident exists, but AGENTS.md rule 5 needs a URL: add and check each URL (and journal,
year, pages) before any card is pre-registered. The two Liberty Street Economics items come from
catalogue rows the 2026-12-05 screen marked as verified, with URLs in `research/ideas/catalog.csv`.

## 0. What guided the choice

- The aggregator memo says only sleeves that hold out of sample help. The families that held are forced
  flows on fixed clocks (EOM-1, FOMC-1, SEAS-1c at the 15:00 settlement) and order flow (OFI-1b).
- So most cards below are "push and release" trades on a **benchmark clock**: someone must trade at a
  known time, the price is pushed, and the push is given back when the clock has passed. SEAS-1c
  showed the push into 15:00 exists. Nobody here has tested the **release after** a benchmark clock.
- Every card avoids month-end duration (EOM-1). Where a card's clock can fall on month-end days, those
  days are excluded from H1 and reported apart.
- Two ideas I first wanted turned out to be tested already as OPS-1 secondaries (the give-back after a
  Fed operation, and agency MBS operations). They are in section 3, not in the cards.

## 1. Ranked list (prior of holding out of sample)

| rank | card | clock / instrument | why this rank (one sentence) |
|---:|---|---|---|
| 1 | SETREV-1 | 15:00 CME settlement, ZN (UB) | Same clock as SEAS-1c, the one settlement result that held, but the untouched window after it, with a mechanical cause (a 30-second VWAP benchmark). |
| 2 | CLOSE16-1 | 16:00 cash close / fund NAV time, ZN | Second benchmark clock with the same push-and-release logic and a large daily user base (bond funds strike NAV at 16:00); month-end days excluded. |
| 3 | MMF397-1 | 397-day money-fund eligibility, cash notes | A hard legal threshold on exact public dates for each CUSIP; risk is that the effect is curve shape or survey noise (the IDXOUT-1 lesson). |
| 4 | LDNFIX-1 | London 16:00 (WM/R fix, European NAV), ZN | Real benchmark clock with a built-in falsification test (US/UK daylight-saving mismatch weeks), but its link to Treasury flow is indirect. |
| 5 | EXLIQ-1 | Treasury option expiry, ZN | Exercise creates futures positions that some holders must close; the sign depends on who holds the options, which we do not observe. |
| 6 | SWEEP-1 | one-second liquidity sweeps, ZN | Order flow is a family that held (OFI-1b), but latency killed OFI-1b and similar fades failed (REV5PAS-1, VOLREV-1). |
| 7 | BILLREOP-1 | weekly 13-week bill reopening, cash bills | A real weekly supply clock, but bill cards so far died on small effects and funding (CMB-1, BILLSR3-1, TURN-1). |
| 8 | MARGIN-1 | daily variation-margin cycle, ZN with open interest | Forced selling is real only in stress, events are few, and the power is weak. |

Family note: SETREV-1, CLOSE16-1 and LDNFIX-1 share one mechanism. Screen them on one extract and treat
them as one family in any book until their correlation is measured.

Common rules for every futures card (unless stated): size USD 3k DV01 per order (every leg); cost
`desk-v1`, stress `tick-v1`; front contract by `data/ref/v1/rolls_volume.parquet`, never across a
roll; windows development 2010-06-07..2018-12-31, validation 2019-2022, recent 2023-2024; nothing on or
after 2025-01-01. Cash cards: cash-lane windows (development 2018-2020, validation 2021-2022, recent
2023-2024), FedInvest price conventions as frozen in batch 18 section 2, `desk-v1` cash buckets
(bills and short coupons to the 2-year bucket, as ruled in batch 18). Excluded sessions for intraday
cards: scheduled FOMC days, SIFMA early closes and full-closure eves, and data-quality exclusions in
`configs/data_quality.csv`. The z-scores use the previous 60 eligible sessions only.

The sd values in the power lines are rough priors (ZN about 1.5 bp an hour, quieter after 15:00), not
measured. MDE = 2.0 x sd / sqrt(N_eff) (PROCESS section 1). The L0 pass bar is gross >= 3x the round trip
(about 0.16 bp for one ZN leg, about 0.33 bp for a two-leg pair).

---

## 2. Cards

### Rank 1. SETREV-1: the settlement push is given back after 15:00

**Mechanism.** CME Treasury futures settle on the volume-weighted price of a 30-second window ending at
15:00 ET. Funds that mark or rebalance at the settlement price, and brokers working "at settlement"
orders for them, must trade in that window regardless of price. Liquidity providers take the other
side and unwind once the window closes. SEAS-1 found that most of its into-the-close money sat in the
last five minutes before 15:00 (SEAS-1c, TN 14:55-15:00). If that move is benchmark pressure, part of
it should come back in the minutes after 15:00. If it is information, nothing comes back. Evidence:
Baltussen, Da, Lammers and Martens (JFE 2021) show the end-of-day push in futures (already the SEAS-1
source). For equity closing auctions, Bogousslavsky and Muravyev, "Who Trades at the Close?
Implications for Price Discovery and Liquidity" (Journal of Financial Markets, 2023; confirm volume
and pages before pre-registration) report close-price pressure that reverses. No published result for
Treasury futures after the settlement.

**H1 rule.**
- Signal at 15:00:00 ET: s = ZN front-contract price change from the last trade at or before
  14:55:00 to the last trade at or before 14:59:59, from 1-second bars (public at bar end). z = s / sd
  of the same window over the previous 60 eligible sessions.
- Trade if |z| >= 2. Position = -sign(s) (fade the push) in ZN, USD 3k DV01.
- Entry: last trade of the 1-second bar ending 15:00:30 (30 seconds of latency). Exit: last trade at or
  before 15:15:00.
- Report (not decide): exits at 15:05, 15:30 and 16:00; latency 5 s and 60 s; month-end days (E-3..E)
  alone; option-expiry Fridays alone; the UB-ZB and TN-ZN DV01-neutral spread versions.

**Secondaries.**
- S1: the same rule on UB (where SEAS-1's settlement money sat).
- S2: s replaced by its residual on the day's move (previous 15:00 settlement to 14:55), fitted on
  the previous 250 sessions only. SEAS-1's Gemini run found the day's direction tends to continue after
  15:00; S2 separates the settlement push from that momentum.

**Data.** `data/norm/v1/ohlcv-1s/root=ZN|UB/` (2010-06-06..2026-11-29; ZN about 57.7 million rows),
`data/ref/v1/rolls_volume.parquet`, `configs/calendars/fomc_events.csv`, closure list as in HOL-1,
`data/ref/v1/daily_stats/root=ZN` (settlement time check).

**Events.** About 2,050 eligible development sessions; |z| >= 2 gives about 100-120 trades (5-6% with
fat tails). Validation about 50; recent about 25.

**Power.** sd of ZN 15:00:30-15:15 about 0.5 bp (prior). MDE about 2 x 0.5 / sqrt(110) = 0.10 bp.
Plausible effect: a 2-sd five-minute push of about 0.7 bp with 25-40% given back is 0.18-0.28 bp. Above
the MDE and near the 0.16 bp L0 bar.

**Closest prior tests.** SEAS-1 / SEAS-1b / SEAS-1c (momentum from the day's move held into 15:00;
none trades after 15:00 and none conditions on the settlement-window move). SEAS-2 (unconditional
hour-of-day drift; the 15:00-16:00 hour was read without this signal). Gemini's SEAS-1 windows
15:00-15:30 (day-sign momentum, not a fade). LETF-1 (UB 15:30-15:59 on shock days). ONI-1 (overnight
fade of the 13:00-16:00 imbalance). Prior exposure: SEAS-1's holdout read 14:30-15:00 in 2023-2026,
not this window.

**Fit.** Daily, sign varies, about 15 minutes per trade: low correlation with EOM-1 by construction.

---

### Rank 2. CLOSE16-1: the 16:00 close push is given back before the 17:00 halt

**Mechanism.** The cash Treasury market's benchmark time is 16:00 ET. Mutual funds and many bond
funds strike their NAV at 16:00, and index and ETF flows are executed toward it. Futures keep trading
until 17:00, so close-time hedges land in ZN between 15:55 and 16:00 and liquidity providers unwind
afterwards. Fleming and co-authors, "Treasury Trading at the Close" (Liberty Street Economics,
2026-09; catalogue row CL-003, marked verified by the 2026-12-05 screen) show heavy trading at the
16:00 close on month-ends; this card uses the other days. For equities, Boyarchenko, Larsen and Whelan,
"The Overnight Drift" (Review of Financial Studies, 2023), tie returns after the close to closing order
imbalances. No published result for the Treasury 16:00 release on ordinary days.

**H1 rule.**
- Signal at 16:00:00 ET: s = ZN price change 15:55:00 to 15:59:59 (1-second bars), z against the
  previous 60 eligible sessions.
- Trade if |z| >= 2. Position = -sign(s) in ZN, USD 3k DV01.
- Entry: last trade of the bar ending 16:00:30. Exit: last trade at or before 16:45:00.
- Excluded in addition to the common list: the last two sessions of each month and the first session
  of the next (EOM-1 and EOMREV-1 days), and days with a Treasury operation or buyback closing after
  15:30.
- Report: month-end days alone (information only), exit 16:15 and 16:59.

**Secondaries.**
- S1: trade only on days when ES also moved |z| >= 2 from 15:50 to 16:00 (equity closing flows as the
  trigger; ES 1-minute bars).
- S2: the same rule on UB.

**Data.** `data/norm/v1/ohlcv-1s/root=ZN|UB/`, `data/norm/v1/ohlcv-1m/root=ES/` (2010-2026),
`data/ops/fed_tsy_ops.csv`, `data/ops/tsy_buybacks.csv`, calendars as above.

**Events.** About 1,850 eligible development sessions; about 95-110 trades. Validation about 45.

**Power.** sd of ZN 16:00:30-16:45 about 0.45 bp (prior). MDE about 0.09 bp. Plausible effect 0.1-0.2 bp.

**Closest prior tests.** ONI-1 (fade of the 13:00-16:00 strip imbalance from 18:30 to 03:00; rejected
on holdout): different signal (last five minutes only) and window (before the halt). LETF-1 (15:30-15:59,
into the close, not after). CL-003, CX-460, GK-056 (month-end 16:00 ideas; never run here; this card
excludes month-end). SEAS-2 (unconditional 16:00-17:00 drift).

**Fit.** Daily, sign varies, month-end excluded: low EOM-1 correlation. Likely positively correlated with
SETREV-1 (same family).

---

### Rank 3. MMF397-1: notes richen as they become money-fund eligible

**Mechanism.** SEC Rule 2a-7 lets money market funds buy only securities with 397 days or less to
maturity. Each fixed-rate note crosses that line on a date known since its auction (maturity minus 397
days). Government money funds are a very large, price-insensitive buyer base for short Treasuries;
once a note becomes eligible, they can buy it, and before that they cannot. The note should richen
against a neighbour that is already eligible. No published result I know of.

**H1 rule.**
- Event: every nominal fixed-rate note or bond c with crossing date X = maturity - 397 days (from the
  security master, known years ahead).
- Pair: long c, short n, where n is the nominal note with the next earlier maturity at least 25 days
  before c's (already eligible), DV01-matched, USD 3k DV01 each leg. Short leg financed at general
  collateral (SOFR), no specials charged (report a 10 bp specials stress).
- Entry: FedInvest mark of session X-10. Exit: FedInvest mark of session X+5. Cost `desk-v1`, 2-year
  bucket, four orders.
- Statistic: pair yield change (c minus n) in bp per event; dates with several crossings are one
  event (clustered errors by date).

**Secondaries.**
- S1: hedge with the bill maturing nearest to c's crossing-date-plus-one-year (always eligible), not
  with a note. IDXOUT-1 died when a matched-bill hedge was added, so this is the check that the effect
  is eligibility, not the 1y-2y curve.
- S2: window X-10 to X only (anticipation) versus the H1 window.

**Data.** `data/cash/securities/securities.parquet` (maturity, type), `data/cash/fedinvest/year=*/part.parquet`
(buy_px, sell_px, eod_px, available_at), `data/macro/sofr.csv`, `data/funding/nyfed_rates`.

**Events (counted from the master, no prices read).** Development 2018-2020: 161 crossings on 72
distinct dates. Validation 2021-2022: 105 on 48 dates. Recent 2023-2024: 105 on 48 dates.

**Power.** sd of the 15-session pair change about 0.8 bp (prior; FedInvest survey noise included).
MDE about 2 x 0.8 / sqrt(72) = 0.19 bp. Plausible effect 0.5-1.5 bp. L0 bar for four cash orders about
0.33 bp.

**Closest prior tests.** IDXOUT-1 (notes crossing one year leave the index at month-end; closed as a
1y-vs-2y curve effect). IDXIN-1, NEWISS-1, OLDOTR-1 (other single-CUSIP flows). The 397-day clock is a
different threshold, a different buyer, and falls on each CUSIP's own date, not on month-end.

**Fit.** Relative value inside the 1-year sector, duration-neutral: low EOM-1 correlation even when X
falls near month-end (report those events apart).

---

### Rank 4. LDNFIX-1: the London 16:00 push is given back

**Mechanism.** London 16:00 is the WM/Reuters FX fix and the valuation point of many European funds.
Foreign holders of Treasuries rebalance FX hedges and fund flows into it, and European real money
trades US duration before its own valuation point. The push in ZN into London 16:00 should come back
after it. Melvin and Prins, "Equity hedging and exchange rates at the London 4 p.m. fix" (Journal of
Financial Markets, 2015) document hedging flow at the fix (in FX, at month-end). No published result
for Treasuries on ordinary days. A built-in test: London 16:00 is 11:00 ET most of the year but 12:00 ET
in the weeks when US and UK daylight-saving dates differ. If the effect is real, it moves with London.

**H1 rule.**
- Clock L = London 16:00 in ET (11:00, or 12:00 in mismatch weeks).
- Signal at L: s = ZN price change from L-5 min to L (1-second bars), z against the previous 60 eligible
  sessions on the same clock.
- Trade if |z| >= 2. Position = -sign(s), ZN, USD 3k DV01. Entry L + 30 s; exit L + 30 min.
- Excluded in addition: last two sessions and first session of each month (month-end fix), Fed Treasury
  operation days with a close within 10 minutes of L (most 2010-2014 operations closed at 11:00),
  coupon auction announcement days (11:00 ET), 2024 buyback days from 2024-05-01 (OPS-1 holdout
  footprint).

**Secondaries.**
- S1: the same rule on ZF.
- S2: the falsification test: in mismatch weeks only, H1 at the true London clock (12:00 ET) against
  the same rule at 11:00 ET. Low power (about 150 development sessions); report the sign.

**Data.** `data/norm/v1/ohlcv-1s/root=ZN|ZF/`, `data/ops/fed_tsy_ops.csv` (close times),
`data/cash/securities/auctions.parquet` (announcement_date), calendars.

**Events.** About 1,700 eligible development sessions; about 90-100 trades.

**Power.** sd of ZN L+30 s to L+30 min about 0.7 bp (prior). MDE about 0.14 bp. Plausible effect
0.1-0.2 bp: below the MDE at the low end.

**Closest prior tests.** SEAS-1's placebo (UB, sign of the day's move, 11:00-11:30): a momentum rule
in a fixed ET window, not a fade of the pre-fix move. SEAS-2 (unconditional 11:00-12:00 drift). No
card used the London clock or the mismatch weeks.

**Fit.** Daily, month-end excluded: low EOM-1 correlation.

---

### Rank 5. EXLIQ-1: futures from option exercise are sold after expiry

**Mechanism.** At each monthly Treasury option expiry (Friday, trading ends with the 15:00 futures
settlement), in-the-money options become futures positions automatically. Holders who wanted options,
not futures, must close those positions in the next hours. Dealers who sold the options were already
delta-hedged, so their assignment mostly offsets their hedge. If end users are net long options, the
flow after expiry is the sale of exercised call deltas and the purchase of exercised put deltas. No
published result.

**H1 rule.**
- Input: D = OI of ZN calls in the money minus OI of ZN puts in the money, for the expiring monthly
  series. OI is the last value published before expiry (Thursday's OI, published Friday 09:00-10:00
  ET; `open_interest_at`). In-the-money is judged at a settlement proxy: the volume-weighted price of
  14:59:30-15:00:00 from 1-second bars. Strikes within one tick of the proxy are dropped.
- Position: -sign(D) in the underlying ZN contract, USD 3k DV01, only if |D| >= the median |D| of the
  previous 12 expiries.
- Entry: last trade at or before 15:01:00 on expiry Friday. Exit: last trade at or before 16:55:00.

**Secondaries.**
- S1: same position from Monday 07:00 to 10:00 ET (liquidation after the weekend).
- S2: all expiries, size w = clip(|D| / median, 0, 2).

**Data.** `data/norm/v1/statistics/root=OZN/` (OI by instrument, 2010+), `data/norm/v1/definition/root=OZN/`
(strike, call/put, expiry, underlying), `data/norm/v1/ohlcv-1s/root=ZN/`.

**Events.** About 102 monthly expiries in development; about 50 pass the |D| filter (H1), all 102 in
S2. Weekly expiries are reported only.

**Power.** sd of ZN 15:01-16:55 on Fridays about 0.8 bp (prior). MDE about 2 x 0.8 / sqrt(50) = 0.23 bp
for H1, 0.16 bp for S2. Plausible effect 0.1-0.4 bp. Weak; the card should stop at the power gate if the
measured sd is higher than the prior.

**Closest prior tests.** OPX-1 (pinning toward the largest-OI strike on expiry day), PIN-1 (14:30-14:59
toward the strike), GAM-1 and GAMMA-2 (dealer gamma). All trade before expiry or on gamma; none trades the
exercised positions after expiry. Overlaps SETREV-1 on expiry Fridays in clock only (report the
correlation).

**Fit.** Monthly, on a Friday a week or more before month-end; sign varies.

---

### Rank 6. SWEEP-1: one-second sweeps outside news are given back

**Mechanism.** Stop-loss orders and forced liquidations arrive as one large aggressive order that
sweeps several price levels in a second. The order is price-insensitive; the book refills and part of
the move comes back. This is the liquidity-provision side of OFI-1b, at one-second resolution, away
from scheduled news. Christensen, Oomen and Renò, "The Drift Burst Hypothesis" (Journal of Econometrics,
2022) document short bursts that revert. No published result for this rule in Treasury futures.

**H1 rule.**
- Event at second t (public at t + 1 s): ZN 1-second bar with volume >= the 99.9th percentile of
  1-second volume in the same ET hour over the previous 20 sessions, and |price change in that
  second| >= 2 ticks (2/64).
- Excluded: within 5 minutes of 08:30 and 10:00 releases, 13:00 auction results, 14:00 FOMC, the
  14:55-15:05 settlement window, Fed operation closes, the 18:00 reopen; only the first event per 30
  minutes.
- Position = -sign(price change), ZN, USD 3k DV01. Entry: last trade of second t + 5. Exit: last trade
  at or before t + 10 min.

**Secondaries.**
- S1: the same rule on ZF.
- S2: entry at t + 60 s (OFI-1b's failure mode: does the edge survive a minute of delay?).

**Data.** `data/norm/v1/ohlcv-1s/root=ZN|ZF/`, `data/studies/*/calendars/us_bls_0830.csv`,
`configs/calendars/fomc_events.csv`, `configs/calendars/treasury_auctions_notes_bonds.csv`, `data/ops/`.

**Events.** Several hundred to a few thousand in development (to be counted at L0); N_eff after the
30-minute rule likely above 1,000.

**Power.** sd of ZN 10-minute returns about 0.45 bp (prior). MDE about 0.03 bp at N = 1,000. The bar is
cost, not power: a 2-tick sweep is about 0.45 bp, so 35-40% must come back to clear 0.16 bp.

**Closest prior tests.** OFI-1b (fade extreme strip-wide 5-minute tick-rule flow; held on holdout,
killed by one-minute delay), REV5PAS-1 and R05PAS-1 (5-minute |z| >= 2 fades; failed), VOLREV-1
(15-minute volume-conditioned), gk115 (OFI after big 5-minute moves), SEMI-1 (proposed in the 12-07 gap
scan, never run). New here: one-second trigger, news windows removed, five-second latency.

**Fit.** Intraday, many small trades, sign varies: no EOM-1 link.

---

### Rank 7. BILLREOP-1: reopened 13-week bills recover after settlement

**Mechanism.** Each Monday's 13-week bill reopens the 26-week bill issued 13 weeks earlier. Dealers
take down the new supply at the 11:30 auction and distribute it to money funds over the days to
Thursday settlement. The reopened CUSIP should be cheap at the auction and recover against its
neighbours after settlement. Lou, Yan and Zhang, "Anticipated and Repeated Shocks in Liquid Markets"
(Review of Financial Studies, 2013) document price pressure around Treasury auctions; whether their
sample covers bills was not checked.

**H1 rule.**
- Event: each regular 13-week bill auction (reopening flag from the auction file; sizes announced the
  Thursday before at 11:00 ET).
- Pair: long the reopened CUSIP, short the regular bill maturing one week later, DV01-matched, USD 3k
  DV01 each leg, short financed at general collateral.
- Entry: FedInvest mark on auction day. Exit: FedInvest mark on the session after settlement. Cost
  `desk-v1`, 2-year bucket.

**Secondaries.**
- S1: entry at the FedInvest mark of the session before the auction (includes the pre-auction
  concession; tests the timing of the FedInvest mark against the 11:30 auction).
- S2: H1 sized by the change in offering amount against the previous week (public at announcement),
  w = clip(change / median absolute change, -2, 2), long only when w > 0.

**Data.** `data/cash/securities/auctions.parquet` (bills: announcement_date, reopening, close_time_et,
issue_date, offering_amt_usd; 813 bill auctions in 2018-2020, 522 of them reopenings),
`data/cash/fedinvest/year=*/part.parquet`, `data/macro/sofr.csv`.

**Events.** About 157 13-week auctions in development (2018-2020); validation about 104.

**Power.** sd of the four-session pair change about 0.6 bp (prior). MDE about 0.10 bp. Plausible
effect 0.3-1 bp; L0 bar about 0.33 bp.

**Closest prior tests.** CMB-1 (cash-management bills at issue against regular bills; rejected),
REOPEN-1 (reopened 10/20/30-year coupons; rejected), BILLSR3-1 (bills against SOFR futures after supply
shocks; rejected), AUC-1, AUC-2, AUCMID-1 (coupon auctions in futures). No card used the weekly bill
reopening cycle.

**Fit.** Weekly, front-end relative value, duration-neutral: no EOM-1 link.

---

### Rank 8. MARGIN-1: margin-call selling after a big day, then the release

**Mechanism.** After a large settlement-to-settlement move, losing accounts receive variation-margin
calls payable the next morning. Some must cut positions. When open interest falls on the big day, the
move came from position closing (forced), not from new positions (information). The forced part should
reverse once the margin cycle has cleared. The 2026-12-05 shortlist row GM-408 proposed a margin-spiral
trigger but needed a CME margin archive we do not hold; this card uses open interest instead. No
published result for Treasury futures.

**H1 rule.**
- Day d inputs: ZN front-contract settlement change (yield bp), z against the previous 60 sessions;
  aggregate ZN open interest across all contract months, change on d. OI for d is public next morning
  (`open_interest_at`, mostly 09:00-10:00 ET).
- Trade if |z| >= 1.5 and the aggregate OI change on d is negative.
- Position = -sign(d's price move), ZN, USD 3k DV01. Entry: first minute at or after
  max(open_interest_at, 10:00 ET) on d+1. Exit: the 15:00 mark of d+1.
- Excluded: roll windows (FND-10 to last trading day), FOMC days, d with a BLS 08:30 release.

**Secondaries.**
- S1: same days with OI rising: follow d's move (new positions carry information).
- S2: ZT, ZF, ZN, ZB, UB each on its own OI, pooled (one event per date).

**Data.** `data/ref/v1/daily_stats/root=ZN/data_0.parquet` (settle_px, open_interest, open_interest_at;
52,256 rows including spreads), the same for other roots, `data/norm/v1/ohlcv-1m/root=ZN/`,
`data/ref/v1/rolls_volume.parquet`.

**Events.** About 280 development days with |z| >= 1.5; about half with falling OI, so about 140.

**Power.** sd of ZN 10:00-15:00 about 2.5 bp (prior). MDE about 0.42 bp. Plausible effect 0.3-0.8 bp.
Borderline at the power gate.

**Closest prior tests.** NFPREV-1 (fade 2-sd moves on employment days), CVX-1, FTQ-1, TAD-1 reversal
rules (price only), COI-1 (commodity OI growth, monthly), ONI-1. None conditions on who traded (OI).

**Fit.** Event-driven, sign varies; stress-concentrated (expect 2020 March in validation).

---

## 3. Considered and dropped (with the reason)

| idea | why dropped |
|---|---|
| Give-back after a Fed Treasury purchase closes | Already OPS-1 secondary 3 and round-2 variant R3 (path around the close reported in `OPS-1/review_l2.md`). |
| Agency MBS (TBA) purchase operations, hedge unwind into ZF | MBS operations are OPS-1 secondary 5 (same events, `fed_ambs_ops.csv`); about 1,016 development dates, but average size USD 0.6-1.4 bn makes a 0.16 bp gross edge implausible. |
| DV01 top-up after the quarterly roll (next contract has a shorter CTD) | About 34 development rolls; below 60 events. Close to ROLL-2, RREV-1, CX-128. |
| Delivery month: last trading day, wild-card window, ex-CTD after delivery | Quarterly (about 34 events) and tiny open interest; CTDRICH-1 covers the CTD side. |
| Z3N and TWE cards (auctions, month-end, settlement) | Z3N bars start 2020-07 (a few 2010 rows only); TWE has about 8,400 one-minute rows in 2022-2023 only. No development events. |
| SOFR futures (SR1, SR3) around dates | Bars start 2018-05, so no futures-lane development window; intraday STIR trades fail on `tick-v1` (STIR flies failed L0 batch 13 on cost); multi-day STIR clocks are tested (STIR-1, TURN-1, BILLSR3-1, QTRBILL-1, ZQ-1). GE (Eurodollar) covers development but references LIBOR, so a GE-to-SR3 splice changes the mechanism. |
| Settlement in STIR futures (ZQ, GE, SR3) | A five-minute STIR move is far below one tick. |
| Settlement curve dislocation (UB-ZB, TN-ZN) as its own card | Two legs need about 0.33 bp gross; spread pushes in 30 seconds look smaller. Kept as a report line in SETREV-1. TN starts 2016. |
| G-SIB quarter-end and year-end, Japanese fiscal year, quad witching, CDX roll | Below 60 development events. |
| SOMA runoff on settlement dates (QT) | About 30 development events (QT1 only). |
| Fed reserve-management bill purchases (2019-2020) | All development events in nine months; none in validation or recent. |
| Sub-index bucket boundaries (1, 3, 5, 7, 10, 20 years) at month-end | Month-end clock (EOM-linked), 36 cash development month-ends, close to IDXIN-1 and IDXOUT-1. |
| Tokyo 09:55 JST fix | Flow is in FX, not Treasuries; SEAS-2c (UB overnight) failed its holdout. |
| TAS-based signals (GK-121, GK-122) | Treasury TAS bars (ZNS, ZTT, ...) start 2021: no development window. |
| ICS listed-spread order flow | `ics-v1` round trip about 0.21 bp and only one-minute bars for the spreads. |
| Jobless claims, Beige Book, ECB/BoJ days | Information clocks with no forced counterparty. |

## 4. Coverage checks done (no prices or returns read)

- One-second bars: ZN 2010-06-06..2026-11-29 (about 57.7 million rows), UB 2010-06-06..2026-11-29
  (about 31.3 million); also ZT, ZF, TN, ZB, Z3N, TWE roots exist.
- One-minute bars: SR3 and SR1 from 2018-05-06; GE 2010-06-06..2023-08-29; ZQ 2010-2026; Z3N mostly
  2020+; TWE 2022-03..2023-11 (8,385 rows).
- Daily statistics (`data/ref/v1/daily_stats/`): settlement, open interest with publication time
  (mostly 09:00-10:00 ET the next day), cleared volume.
- Fed operations: Treasury operations 2010-2014 mostly 10:15-11:00 ET; agency MBS operations from
  2013-12 (about 1,016 development dates, 2014-2018).
- Cash: FedInvest daily files 2018-2022 (about 250 dates a year, about 100,000 rows a year; 2015 and
  2010 hold one date each); security master and auction file include 8,400 bill auctions (813 in
  2018-2020, 522 reopenings).
- 397-day crossings (from the master): 161 on 72 dates (2018-2020), 105 on 48 (2021-2022), 105 on 48
  (2023-2024).
- None of the eight IDs appears anywhere in `research/` or `configs/`.
