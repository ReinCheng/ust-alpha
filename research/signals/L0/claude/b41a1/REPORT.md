# L0 batch 41 screen A1 (Claude): MBS-1 and SPK-2

Binding: `research/signals/L0/batch_2026-12-09_b41_closure.md`, the common rules of batch 31
(`batch_2026-12-08_b31_clocks.md`), and the "Exact L0 rule" of Rank 8 (MBS-1) and Rank 9 (SPK-2) in
`research/ideas/gap_scan_2026-12-07/GAP_SCAN.md`. Run id `claude-r0-20261209`, cost `desk-v1` at USD
3k DV01 per order. Code `run_b41a1.py` (sha256 in `trials.jsonl`), tests `test_run_b41a1.py`, every
number in `results.json`. Nothing dated 2025-01-01 or later is read. Written without reading any
other b41 folder.

## Rulings (written before any return was computed)

Before writing these I read the batch files, the two cards, PROCESS section 1, batch 16, the shared
harness (`ustalpha.screen`), the b37a screen and the SPK-1 study (conventions only). Data checks done
before the rulings looked at coverage and metadata only (speech roles, time sources, blackout flags,
calendar coverage, tick sizes, front-contract agreement), never at a price change.

### Common

1. **Windows.** Development 2010-06-07..2018-12-31, validation 2019-01-01..2022-12-31, recent
   2023-01-01..2024-12-31, computed in one run and reported apart. Each window is flat to flat:
   entries are sessions inside the window, inputs may come from before it (lookback), and an open
   position is closed at the window's last 15:00 mark (exit order charged).
2. **Seal.** Every market-data reader filters on its partition year (<= 2024) and its session date
   (< 2025-01-01) in the query; calendar files (speeches, releases, FOMC, auctions) are filtered on
   their date before any use. Every reader records the latest date it returned and refuses one dated
   2025-01-01 or later; a test asserts the latest date loaded. The shared harness reader
   (`ustalpha.screen.marks.treasury_marks`, sample `recent`) is itself capped at 2024-12-31; its DV01
   conversion uses only GSW curve rows dated before each session, and this script's own DV01 calls
   pass a GSW curve cut at 2024-12-31.
3. **Sessions, front, exclusions.** The session calendar is the harness's: sessions with a ZN 15:00
   mark (close of the last one-minute bar starting 14:00-14:59 New York in the `rates_1m` panel
   front). The panel front equals `ref/v1/rolls_volume.parquet` `front_id` (checked for every ZN
   development session; SPK-2 reports any event day where they differ). Sessions with an `exclude`
   row in `configs/data_quality.csv` (2014-10-03) are dropped; `flag` rows (MDP 2 era, the 2020
   vendor gaps) are kept and simply lack the missing bars.
4. **P&L.** Yield bp per USD 3k DV01: price change in points x 100 / `dv01_bp` (RISK-1, GSW curve
   dated strictly before the session; the harness's convention), the conversion taken at the start of
   each return interval. A return never spans two contracts.
5. **Costs.** desk-v1 per order through `ustalpha.eval.desk_cost` (`order_cost_bp(DECISION_K)`, ZN or
   ZF), never printed or written; a trade pays its own entry and exit orders. Stress: plus one tick
   per order side (ZN 1/64, ZF 1/128 points, constant in `instruments.parquet` 2010-2024).

### MBS-1

6. **Signal.** dy(t) = the harness's 15:00-to-15:00 ZN yield change (`dy_bp`, inside one contract;
   NaN after a roll gap, no signal that day). Y = the running sum of dy (a roll-adjusted yield
   level; a NaN counts as zero in Y). Session t fires "up" when dy(t) > 8 bp, Y(t) > max Y over the
   20 previous sessions, and the trailing 20-session change Y(t-1) - Y(t-21) > 0; "down" is the
   mirror. The trailing change ends at t-1: a change ending at t would be implied by the break
   itself, so the card's third condition would be empty. "Direction of the break": yields up ->
   short ZN, yields down -> long ZN (servicers sell duration into sell-offs).
7. **Clock.** The signal uses the 15:00 mark of t (known at 15:00). Entering at that same price is
   not possible, so the entry is P(15:01) of t: the close of the last bar starting 14:56-15:00 of
   the traded contract (`norm/v1/ohlcv-1m`), one minute of latency. The exit is the 15:00 mark of
   the exit session in that contract. Daily marks of the held contract come from the same bars (for
   the front they equal the harness marks; the share is reported).
8. **Holds, contract, overlap.** H1 holds to the 15:00 mark of the next session; S1 to the mark three
   sessions on. The traded contract is the front of session t+1; the exit is truncated at the last
   session on which that contract is still the front (never across a roll) and at the window's end.
   A same-direction trigger while open extends the exit (no orders); an opposite trigger closes at
   P(15:01) and reverses, unless the position is due to exit at that mark. No P(15:01) for the entry:
   no trade, counted.
9. **S2 (mortgage gate).** Not run: no FRED `MORTGAGE30US` series exists on disk (searched `data/`).
   A diagnostic, never decisive: H1 entered one session later (the harness's own clock, 15:00 mark of
   t+1 to t+2).

### SPK-2

10. **Items.** Rows of `data/speeches/fed_board_speeches.csv` dated before 2025-01-01 with role Vice
    Chair, Vice Chair for Supervision or Governor (Chair and Staff are outside the card); speeches
    and testimony both count. S = `ts_utc` (the cover time, checked against `time_et`). Kept when
    `time_source == "pdf"`, `in_blackout` false, 08:00 <= S <= 14:45 New York, the date is a session
    (rule 3), and no scheduled release lies in [S - 5m, S + 16m]. Pre-recorded items are kept (the
    card does not exclude them). An item starting within 120 minutes after an earlier kept item is
    dropped (one position at a time; the earlier is kept). Counts per step are reported.
11. **Scheduled releases.** 08:30: `configs/events/us_bls_0830_2009_2026.csv` (CPI, payrolls, PPI,
    import prices, ECI); 10:00: `configs/events/us_1000_rule_releases.csv` (ISM manufacturing and
    services, Conference Board); 13:00: note and bond auction closes at 01:00 PM in
    `configs/calendars/treasury_auctions_notes_bonds.csv`; 14:00: FOMC statements and minutes in
    `configs/calendars/fomc_dates.csv`. Releases outside the repo's calendars (jobless claims, Census,
    BEA) are not excluded: a stated limitation (as SPK-1).
12. **Prices and trade.** Bars: the `rates_1m` panel front of the item's session (bars labelled by
    start, UTC). P(t) = close of the last bar starting strictly before t, searching back at most 5
    minutes. m = P(S+15) - P(S); position sign(m), one unit (USD 3k DV01) of ZN (H1) or ZF (S1, its
    own move); entry P(S+16), exit P(S+120). m = 0 or a missing price: not traded, counted. The
    signal reads only bars starting before S+15; the entry is the close of the bar starting at S+15.

### Statistics and gates

13. **Trades and the daily ledger.** A trade is one position from entry to exit. Daily ledger: each
    session's gross and cost (MTM at 15:00 marks for MBS-1; the whole event on its session for
    SPK-2), zero on flat sessions, over every session of the window. Trades belong to the window of
    their entry.
14. **Floored daily t** = mean daily net / max(iid SE, NW10 SE, NW21 SE) (Bartlett). Per trade: gross,
    net, round trip, gross / round trip, one-tick stress net, hit rate, long and short apart, top-5
    share. By year: trades, net per trade, net sum.
15. **L0** (PROCESS 1, development only): floored daily t >= 2.0; daily-net mean positive in at least
    2 of 2010-06..2012, 2013-15, 2016-18; mean gross >= 3x mean round trip; validation MDE = 2.0 x
    sd(trade net, development) / sqrt(development trades x 4 / 8.57) <= the development mean net per
    trade. Under 100 development trades the arm is underpowered and cannot pass. Holm: two-sided
    normal p of each arm's development floored t, adjusted within the card (MBS-1: H1, S1; SPK-2:
    H1, S1). H1 alone decides a card.
16. **Book admission** (batch 16) on development and validation: net > 0 in both; development floored
    t >= 1.0; mean daily net without the five best days > 0 in both; no calendar year above 40% of
    development net or 60% of validation net; |daily correlation with the harness's EOM-1 H1 proxy|
    < 0.3 in both; plus recent net > 0 (batch 31).

## Data checks (no returns)

- Seal: the latest date returned by any reader is 2024-12-31 (`results.json` `sealed_max`); the seal
  test on the real readers passes.
- MBS-1: 3,640 ZN sessions with a 15:00 mark (2010-06-08..2024-12-31, 2014-10-03 excluded). The
  front marks rebuilt from `norm/v1/ohlcv-1m` equal the harness marks on 100% of sessions; no roll
  gap; P(15:01) exists for the front on every session. Moves over 8 bp: 198 (development), 147
  (validation), 142 (recent); breaks that pass both card conditions: 69 (30 up, 39 down), 55 and 46.
- SPK-2: 748 non-Chair Board items before 2025. Dropped in order: time not from the PDF cover 31,
  in blackout 34, outside 08:00-14:45 189, not a session (weekends, holidays, excluded day) 34,
  scheduled release in [S-5m, S+16m] 31, within 120 minutes of an earlier kept item 20. Eligible
  409 (development 182, validation 125, recent 102; Governor 284, Vice Chair 72, VC Supervision 53).
  Not traded because the 15-minute move was zero: 51 (ZN), 48 (ZF); no missing price. The panel
  front equals the `rolls_volume` front on every event day.
- S2 of MBS-1 (FRED `MORTGAGE30US` gate): **not run**, the series is not on disk.

## Results

Yield bp per USD 3k DV01, desk-v1. Per trade: gross, net, one-tick stress net. t = floored daily t.
G/RT = mean gross over mean round trip. Corr = daily correlation with the EOM-1 H1 proxy. Sum = net
summed over the window.

### MBS-1 (H1 decides)

| arm | window | trades | gross | net | t | G/RT | stress net | hit | corr | sum |
|---|---|---|---|---|---|---|---|---|---|---|
| H1 (1 session) | development | 65 | -1.180 | -1.234 | -1.61 | -21.7 | -1.634 | 0.37 | -0.02 | -80.2 |
| | validation | 50 | +0.324 | +0.269 | +0.23 | +6.0 | -0.152 | 0.50 | +0.02 | +13.5 |
| | recent | 42 | -1.282 | -1.336 | -1.01 | -23.6 | -1.836 | 0.48 | +0.02 | -56.1 |
| S1 (3 sessions) | development | 57 | -1.136 | -1.190 | -0.73 | -20.9 | -1.592 | 0.40 | +0.03 | -67.9 |
| | validation | 42 | -0.207 | -0.262 | -0.12 | -3.8 | -0.677 | 0.52 | -0.16 | -11.0 |
| | recent | 32 | -0.305 | -0.359 | -0.12 | -5.6 | -0.857 | 0.50 | -0.02 | -11.5 |

- Sub-periods (development daily-net sign, 2010-12 / 2013-15 / 2016-18): H1 -/-/-; S1 -/-/+.
  Validation years 2019-22: H1 -/+/-/+, S1 +/+/-/+; recent 2023-24: H1 -/-, S1 +/-.
- L0: H1 fails (t -1.61, 0 of 3 sub-periods, gross negative, MDE 2.33 bp per trade above the mean,
  65 trades: underpowered). S1 fails on every gate. Holm (H1, S1): 0.22 and 0.46.
- Book admission: both fail (development net negative; validation positive for H1 only); recent net
  negative for both.
- Diagnostic (ruling 9, not decisive): H1 entered one session later earns +0.69 bp per trade in
  development (t 0.87), -1.05 in validation and -1.87 in recent. The day after a break does not
  continue on average; with this little sample, neither sign is evidence.

### SPK-2 (H1 decides)

| arm | window | trades | gross | net | t | G/RT | stress net | hit | corr | sum |
|---|---|---|---|---|---|---|---|---|---|---|
| H1 (ZN) | development | 163 | -0.192 | -0.246 | -2.06 | -3.5 | -0.649 | 0.45 | -0.03 | -40.1 |
| | validation | 106 | -0.124 | -0.179 | -0.80 | -2.3 | -0.575 | 0.42 | +0.12 | -18.9 |
| | recent | 89 | +0.117 | +0.062 | +0.28 | +2.1 | -0.436 | 0.48 | +0.03 | +5.5 |
| S1 (ZF) | development | 163 | -0.123 | -0.163 | -1.43 | -3.1 | -0.488 | 0.47 | -0.02 | -26.5 |
| | validation | 110 | -0.061 | -0.101 | -0.44 | -1.5 | -0.431 | 0.42 | +0.11 | -11.1 |
| | recent | 88 | +0.232 | +0.192 | +0.94 | +5.9 | -0.198 | 0.53 | +0.03 | +16.9 |

- Sub-periods (development): H1 -/-/-; S1 -/-/+. Validation years 2019-22: H1 +/+/-/-, S1 -/+/-/+;
  recent 2023-24: H1 +/-, S1 +/+.
- L0: H1 fails (t -2.06, the wrong sign; 0 of 3 sub-periods; gross negative; MDE 0.34 bp per trade).
  S1 fails on every gate. Holm (H1, S1): 0.079 and 0.15. Both arms have over 100 development trades,
  so power is not the reason.
- Book admission: both fail (development and validation net negative). Recent net is positive for
  both (+0.06 and +0.19 bp per trade, t 0.28 and 0.94), which does not matter after the earlier
  windows fail.
- The development H1 is negative at t -2.06 (Holm 0.079): following the first 15 minutes lost money,
  as if the move partly reverts. That is a post-hoc reading of a failed rule. It is not a new card
  and gets no test here. Validation is negative too, and recent is positive.

## Verdict

| card | arm | L0 | book admission | recent net > 0 | Holm p |
|---|---|---|---|---|---|
| MBS-1 | H1 | fail (underpowered, wrong sign) | fail | no | 0.22 |
| MBS-1 | S1 | fail | fail | no | 0.46 |
| MBS-1 | S2 | not run (no MORTGAGE30US on disk) | - | - | - |
| SPK-2 | H1 | fail (wrong sign) | fail | yes | 0.079 |
| SPK-2 | S1 | fail | fail | yes | 0.15 |

Both cards are rejected at L0 and are not book candidates. The scout's "below bar" priors hold:
large-break continuation in ZN does not pay over one or three sessions, and non-Chair Board
speeches show no post-15-minute continuation.

## Limitations

- MBS-1 has 65 development trades: underpowered by the batch's rule, and the validation MDE (2.3 bp
  per trade) is above any plausible effect. Without the mortgage gate, the card's mechanism is
  untested in its own terms.
- SPK-2 excludes only the releases in the repo calendars (ruling 11). Jobless claims and Census and
  BEA releases at 08:30 or 10:00 can fall inside the signal window.
