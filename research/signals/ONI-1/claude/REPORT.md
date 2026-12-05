# ONI-1 · Round 1 study (Claude, run `claude-r1-20261204`)

**Result.** H1 passes kill criteria 1 and 2. Development: +0.164 bp net per trade, 387 trades, NW t 2.18
on the daily series. Validation: +0.209 bp, 173 trades, t 1.78. It fails the `tick-v1` stress in
development (−0.009 bp a trade), so criterion 3 caps the verdict at **watch**. Under criterion 4 the
rule goes to Grok and Antigravity blind. The holdout stays unrun. The flow adds little beyond the
afternoon price move: in validation, fading the price move alone did better.

Files: `study.py` (reproduces everything; ~16 s), `results.json`, `trials.jsonl` (36 records,
9 candidates). Every desk-cost figure is `desk-v1` at USD 3k DV01 per order.

## (a) What I did, and every deviation

Implemented `README.md` sections 1-7 as written, reading only `ustalpha.studies.oni1`.

- **Signal.** RSV_t = Σ D_r(buy − sell) / Σ D_r(buy + sell) over the minutes 13:00-15:59 New York of
  session t. It sums every contract of ZT, ZF, ZN, ZB and UB, with D = 40, 48, 70, 150, 230.
  z_t = RSV_t / sd(RSV over all earlier sessions with a value). The sd is a plain expanding standard
  deviation (ddof 1) that needs at least 250 values. It is not demeaned and not restarted at
  validation. The first z is on 2011-06-07.
- **No signal.** A session gets no signal if it closes before 16:00, meaning its last ZN bar on its
  own date starts before 15:59 (52 sessions in development, 33 in validation, all listed in
  `results.json`). It also gets none if it has no flow. I read "no flow in any root" as no flow in
  all five roots; in practice no signal session missed any root.
- **Trade.** When |z_t| ≥ 1.28, take −sign(z_t) units in the `is_front` ZN contract of session t+1.
  Entry is the open of the first bar starting 18:30-18:45 on the calendar day before session t+1's
  date, which is the evening that begins t+1 (Sunday after a Friday, also around holidays). Exit is
  the close of the last bar starting 02:44-02:59 on the session date. Entry and exit are always in
  the same contract (asserted), and no return spans 17:00-18:00 or a roll. The return in yield bp
  is 1e4·ΔP / (P_entry·6.3).
- **Costs.** `desk-v1` is the round trip at USD 3k DV01 per order. The stress `tick-v1` is one tick
  plus USD 2.50 per contract per round trip, at the entry price. The tick is looked up by instrument
  id + symbol + date in the definitions table (1/64 throughout). S6 pays |w| orders on entry and on
  exit.
- **Daily series.** Indexed by the signal session t. It covers every session in the window after
  the burn-in and is zero when there is no trade. The NW lag is max(floor(4(T/100)^(2/9)), 2): 7 in
  development, 6 in validation. Accounting is asserted. Development: 2,204 sessions = 1,944 scored
  + 259 burn-in + 1 weekend artefact. Validation: 1,034 = 1,033 scored + 1 whose next session is in
  the holdout (2022-12-30).
- **Secondary family.** S1-S6 on development only, with Holm one-sided p-values from the
  daily-series NW t. The deflated Sharpe covers the 9 candidates (H1, S1-S6, two benchmarks), with
  the cross-trial Sharpe dispersion taken from their development daily series.
- **Causality self-check.** 12 seeded decisions. Flow rows after 16:00 of t were shuffled or
  scaled, and ZN prices were scaled after 15:00 of t. z and every H1/S position up to t were
  unchanged. For benchmark (b), prices were corrupted after 16:00 instead, because it reads the
  13:00-16:00 move by design; its positions were unchanged too. Later z values did change, so the
  corruption took effect. An independent loop-based re-implementation (scratch, deleted)
  reproduced the 387 development trades and the gross mean exactly.

Deviations and choices beyond the text:

1. I dropped a weekend-dated "session" (2018-08-05: one ZN bar at 17:59 on a Sunday, no flow) from
   the session calendar and listed it. Kept, it would have become the "next session" of Friday
   2018-08-03 and put the entry on a Saturday. That Friday had no signal, so no number changes.
2. Benchmark (b): z is computed on the ZN 13:00-16:00 move in long-P&L units (prices up = positive),
   and the position is −sign(z). That fades the afternoon price move, as the README intends. Its
   open is the first bar 13:00-13:15 and its close the last bar 15:44-15:59, in the same contract.
3. "Sessions" in the statistics means scored sessions after the burn-in. For S6, "trades" means
   sessions with w ≠ 0.
4. OFI-1b correlation: the OFI-1 README does not define OFI-1b. I rebuilt it approximately from
   `OFI-1/HOLDOUT.md` on this extract. Differences: front contract from `rolls.parquet` instead of
   the first-notice switch, no FOMC-day block (the extract has no calendar), and every session with
   ZF bars. The rebuild earns +0.036 bp a day with t 2.49 in development, against +0.056 and t 4.01
   published. Treat the correlation as indicative.

## (b) Results and verdict

H1 (desk-v1, USD 3k DV01 per order; per trade unless stated):

| | Development 2011-06..2018 | Validation 2019-2022 |
|---|---:|---:|
| scored sessions / trades | 1,944 / 387 | 1,033 / 173 |
| long / short share | 47% / 53% | 44% / 56% |
| gross per trade | +0.219 bp | +0.264 bp |
| **net per trade** | **+0.164 bp** | **+0.209 bp** |
| net per session (NW t) | +0.0327 bp (**2.18**) | +0.0350 bp (**1.78**) |
| annual Sharpe (daily) | 0.78 | 0.84 |
| hit rate | 56.6% | 52.6% |
| USD per trade / per session | +493 / +98 | +628 / +105 |
| **stress tick-v1** per trade (t daily) | **−0.009 bp** (−0.12) | +0.043 bp (0.37) |
| best trade, mean without it | +4.13 (2018-11-01), +0.154 | +6.24 (2021-01-05), +0.174 |
| worst trade, mean without it | −6.95 (2014-08-07), +0.183 | −5.61 (2020-04-06), +0.243 |
| leave-one-year-out t range | 1.34 .. 2.61 | 0.91 .. 2.55 |
| long trades: net (t per trade) | +0.276 (2.65), n 181 | +0.309 (1.65), n 76 |
| short trades: net (t per trade) | +0.066 (0.62), n 206 | +0.131 (0.68), n 97 |

Net per trade by year: 2011 −0.24, 2012 +0.18, 2013 −0.09, 2014 +0.03, 2015 +0.25, 2016 +0.37,
2017 +0.14, 2018 +0.40; 2019 +0.16, 2020 −0.13, 2021 +0.32, 2022 +0.98 (20 trades). The result rests
on many modest years, not on one trade: dropping the best trade leaves +0.154. But the
leave-one-year-out t goes down to 1.34 without 2018.

Benchmarks:

| | Dev net/trade (t daily) | Val net/trade (t daily) | Dev stress |
|---|---:|---:|---:|
| (a) zero | (H1 t above) | | |
| (b) price fade, same rule on the ZN 13:00-16:00 move | +0.116 (0.62), 145 trades | **+0.765 (2.43)**, 113 trades | −0.056 |
| H1 minus (b), common sessions, per session | +0.025 bp (t 1.35) | **−0.050 bp (t −1.33)** | |
| (c) always long 18:30-03:00 | +0.049 (1.31) | −0.013 (−0.21) | −0.123 |

Diagnostics:

- RSV correlates 0.54 (development) and 0.49 (validation) with the same afternoon's ZN move. Only
  12-13% of H1 trades take the same side as the price-fade rule.
- 30% (development) and 28% (validation) of H1's gross is earned 02:00-03:00, the last hour of an
  8.5-hour hold. Most of the gain comes before the European open.
- The overnight long return averages +0.10 bp on all development sessions, +0.33 after a sell
  imbalance and −0.12 after a buy imbalance (validation: +0.04, +0.36, −0.19). **Measured from the
  unconditional overnight drift, the reversal is symmetric.** The long/short gap in H1 is the drift,
  not a stronger reversal of selloffs.
- The daily P&L correlation with the OFI-1b rebuild is −0.01 / 0.00 when matched on the session
  where H1's P&L is booked (t+1), and −0.03 / −0.01 when matched on the signal session. It is
  uncorrelated.
- Deflated Sharpe (9 trials): H1 DSR 0.79 (PSR against zero 0.98). The best trial, S1, has DSR 0.94.

Secondary family (development only, Holm one-sided over 6):

| test | trades | net/trade | t daily | p | Holm p | stress/trade |
|---|---:|---:|---:|---:|---:|---:|
| S1 long only (z ≤ −1.28) | 181 | +0.276 | 2.87 | 0.0021 | **0.012** | +0.103 |
| S2 02:00-03:00 only | 387 | +0.012 | 0.29 | 0.39 | 0.77 | −0.161 |
| S3 exit 08:00 | 387 | +0.029 | 0.27 | 0.39 | 0.77 | −0.144 |
| S4 ZN-only imbalance | 425 | +0.113 | 1.62 | 0.052 | 0.21 | −0.060 |
| S5 imbalance 14:00-14:59 | 400 | +0.092 | 1.26 | 0.10 | 0.31 | −0.081 |
| S6 continuous clip(−z/2) | 1,885 | +0.037 | 2.10 | 0.018 | 0.090 | −0.031 |

S1 is the only survivor of Holm. Given the diagnostic above, it is "H1 plus the overnight drift",
and the drift was negative in validation (benchmark c).

**Kill criteria** (desk-v1, USD 3k DV01 per order):

1. Development: mean net +0.164 > 0 and NW t 2.18 ≥ 1.5. **Pass.**
2. Validation: mean net +0.209 > 0. **Pass.**
3. Stress: development `tick-v1` mean net −0.009 ≤ 0. **Binding: the verdict is at most `watch`.**
   Validation under the stress is +0.043, but criterion 3 reads development.
4. L1 → L2: criteria 1-2 pass, so the README sends ONI-1 to Grok and Antigravity blind, then one
   holdout run by Claude.

**My verdict: `watch`.** The reversal looks real at the desk's cost, but it has three weaknesses. It
does not survive a one-tick spread. It is thin (t 1.8-2.2, DSR 0.79). And in validation it does not
beat the simpler rule on the afternoon price move.

## (c) Comparison with Boyarchenko, Larsen and Whelan (2023)

BLW (The Overnight Drift, *Review of Financial Studies* 36(9), 2023; NY Fed Staff Report 917; cited
from the pre-registration, not re-read here: no network) find that US equity index futures earn
their overnight return around the European open, 02:00-03:00 ET. They tie it to the previous US
close's order imbalance, and selloffs reverse much more than rallies.

The ZN transfer partly holds:

- **The direction transfers.** An extreme afternoon imbalance is followed by an overnight move the
  other way: gross +0.22 bp a trade in development and +0.26 in validation.
- **The timing does not.** Only about 30% of the gain falls in 02:00-03:00. Trading only that hour
  (S2) earns nothing after costs.
- **The equity asymmetry is mostly the drift.** Measured from the unconditional overnight return,
  sell and buy imbalances reverse by about the same amount (+0.23 and −0.22 bp in development).
- **The reversal is temporary.** Holding to 08:00 (S3) gives most of it back. That fits a price
  concession repaid when liquidity returns (Grossman and Miller 1988) more than a lasting drift.
- **Flow beyond price is weak.** RSV is half the afternoon price move (correlation about 0.5), and
  the price-move rule alone did as well or better in validation. Part of the "imbalance" effect is
  plain afternoon-to-overnight price reversal.
- **The decline is not clear.** The README cites a NY Fed blog saying the equity drift vanished in
  2021-2025. ZN shows no such fade through 2022: 2021 and 2022 were good years, 2020 was negative.

## (d) Data problems

- **Weekend artefact.** 2018-08-05 is a weekend-dated session with one bar. Dropped and listed.
- **Missing first evening.** Two signals have no tradable evening, so no trade (listed):
  2012-12-31, whose next session 2013-01-02 has no bars before 06:00, and 2020-02-27, whose next
  session's front ZNM0 starts at 03:00.
- **Sparse evening bars.** One-minute bars exist only for minutes with trades, and the 18:30 bar is
  missing on about 20-30% of 2012-2019 evenings. The README's 15-minute fallback was used for 120
  development and 27 validation entries, almost all within 1-2 minutes. Exit fallbacks: 15 and 4.
- **Vendor gap read as early close.** 2020-06-30's last bar is at 10:10, so it is classed as
  closing before 16:00 (no signal).
- **Unsigned volume.** `unsigned_volume` in `tickflow_1m` is zero in every row; RSV uses buy + sell.
- **Proxy flow.** Tick-rule flow is only a proxy. OFI-1 measured a 0.45-0.58 one-minute correlation
  with true aggressor flow.
- **Large but real moves.** The two |return| > 15 bp nights are real events: 2016-06-23 (Brexit) and
  2020-03-09.

## (e) What I would change in round 2 (development only; ≤ 10 declared variants)

1. Residual flow: regress RSV on the afternoon move (expanding, causal) and trade the residual.
   This tests whether the flow adds anything beyond price.
2. Exit earlier, around 01:00-02:00, since 70% of the gain comes before 02:00. Or enter at the
   17:00-18:00 reopen as soon as the signal is known at 16:00.
3. Demean RSV with an expanding mean, so the sign split does not drift with the tick-rule bias.
4. Execution: the edge is about one tick wide, so look at passive entry (a resting order at the
   evening open) and at the desk's real overnight cost. The desk table is fitted on US hours.
5. A volatility or event filter, for example skipping FOMC and payroll afternoons, where afternoon
   flow is information, not inventory.

## (f) In plain words

When Treasury futures see unusually one-sided selling (or buying) in the US afternoon, ZN tends to
move back the other way overnight, between 18:30 and 03:00. The move is small, about a fifth of a
basis point of yield a trade, about USD 500-600 on USD 3k DV01. It is enough to beat the desk's
real trading cost in both test periods, but not a one-tick spread. Most of the move happens before
Europe opens and is gone by 08:00. A simpler rule that fades the afternoon price move did just as
well in the later period. So this is a modest, fragile effect: worth a blind check by the other two
researchers and a holdout test, not a strategy yet.
