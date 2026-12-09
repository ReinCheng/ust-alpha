# L0 batch 37: daily methods from public practitioner sources (pre-registration)

Written 2026-12-08 (pushed 23:17 New York, be2e02a) by Claude, before any return of these rules was computed.
The push time is in git.

Sources and caveats are as in batch 36 (`batch_2026-12-08_b36_unconv_intraday.md`): the scouts
computed no returns, and their sources are unverified context.

## Binding rules

Each card's rule is the section named below, frozen by the specifics written here, which win where
the two differ. Rulings that neither covers are numbered in REPORT.md before any return.

| card | source section | data |
|---|---|---|
| NBTIME-1 | `chinese_sources.md` A2 | FedInvest cash prices, settlements, CTD tools (the LBASIS-1 build in batch 19/24b screens) |
| ROLLPRES-1 | `chinese_sources.md` A3 | settlements, open interest, FND calendar |
| OISHOCK-1 | `chinese_sources.md` A4 | 1-minute bars, release and auction calendars |
| OIACC-1 | `chinese_sources.md` A5 | daily RTH high/low, settlements, open interest |
| XRUN8-1 | `tradingview_scripts.md` section 5 | settlements |
| TDM10-1 | `forums_newsletters.md` M3 | settlements, trading calendar |

### Frozen specifics

**NBTIME-1 (net basis as timing for the outright).**
- Basis:
  - NB is the front-contract CTD net basis in 32nds, as LBASIS-1 builds it.
  - It is computed from day d-1 FedInvest prices and the d-1 settlement, so it is known before
    15:00 of day d.
  - FedInvest coverage starts 2011-07. The development window for this card is therefore
    2011-07-01..2018-12-31.
- H1 (`NBTIME-1/H1/zn-short`):
  - s = sign(MA5(NB) - MA20(NB)).
  - Hold -s (rising net basis means hedgers are selling futures: be short ZN), entered at day d's
    15:00 settlement.
  - Hold 5 sessions in overlapping tranches; each tranche is 1/5 of USD 3k DV01.
  - Exclude FND-10 onwards and CTD-switch days.
- S1 (`NBTIME-1/S1/zn-long`): +s, the contrarian reading.
- S2 (`NBTIME-1/S2/strip`): H1 pooled over ZT, ZF, ZN and ZB.

**ROLLPRES-1 (roll pressure predicts the outright).**
- Spread: SS = front minus next settlement spread.
- Signal: the change in SS from FND-15 to FND-5 is in the top (bottom) quintile of that root's
  trailing 12 rolls.
- H1 (`ROLLPRES-1/H1/pool-short`): on top-quintile rolls, short the deferred contract at the FND-5
  settlement and hold 10 sessions. On bottom-quintile rolls, go long.
  - Pool ZT, ZF, ZN, ZB and UB.
  - Fewer than 100 events is expected, so the card is underpowered by construction.
- S1 (`ROLLPRES-1/S1/pool-long`): the opposite sign.
- The OI-pace filter in A3 is a reported conditioner only.

**OISHOCK-1 (non-news opening volume shock, held for days).**
- H1 (`OISHOCK-1/H1/zn-3d`):
  - Window: 08:20-08:50 ZN.
  - Trigger: window volume is at least 3x the median of the same window over the prior 20
    sessions, and the window's return has |z| >= 2 against its trailing 60-session sd.
  - Exclude days with an 08:30 or 10:00 release, FOMC or a coupon auction.
  - Confirmation: the move from 08:50 to the 15:00 close keeps at least 50% of the 08:20-08:50
    move.
  - Enter at 15:00 in the move's direction. Hold 3 sessions, to the 15:00 settlement.
- S1 (`OISHOCK-1/S1/zn-1d`): 1-session hold.
- S2 (`OISHOCK-1/S2/zn-5d`): 5-session hold.
- S3 (`OISHOCK-1/S3/pool`): H1 pooled over ZF, ZN and UB.

**OIACC-1 (price and open interest accelerating together).**
- Inputs:
  - Aggregate OI across all listed contracts of the root.
  - Day d's OI is known only on d+1, so the decision is made at the 15:00 mark of d+1.
- H1 (`OIACC-1/H1/zn-3d`):
  - Long if ΔH > 0 and ΔL > 0 on each of the last 2 sessions, Δ²H > 0, Δ²L > 0, ΔOI > 0 on each
    of the last 2 sessions, and Δ²OI > 0.
  - Short in the mirror case for price, still with OI rising.
  - Hold 3 sessions.
  - Exclude FND-15..FND+2 and FOMC weeks.
- S1 (`OIACC-1/S1/zn-simple`): hold sign(ΔP) for 1 session when ΔOI > 0, otherwise flat.
- S2 (`OIACC-1/S2/pool`): H1 pooled over ZT, ZF, ZN, ZB and UB.

**XRUN8-1 (8-day extended run, then the first close back through SMA5).**
- Front-contract settlements, with no roll inside the hold.
- H1 (`XRUN8-1/H1/pool-trend`):
  - Trigger: 8 or more consecutive settlements above SMA5, then the first settlement below it.
  - Go long at that settlement and hold 10 sessions. Mirror for shorts.
  - Pool ZT, ZF, ZN, ZB and UB.
- S1 (`XRUN8-1/S1/pool-fade`): the opposite sign.
- S2 (`XRUN8-1/S2/zn-trend`): H1 on ZN alone.

**TDM10-1 (trading days 10-12 of the month).**
- H1 (`TDM10-1/H1/zn`): long ZN from the 15:00 settlement of trading day 9 to the settlement of
  trading day 12, every month.
- S1 (`TDM10-1/S1/zb`): the same on ZB.
- S2 (`TDM10-1/S2/zn-nonrefund`): H1 excluding February, May, August and November. COUPON15-1
  already covered those months.

## Common rules

As batch 36. Holds are multi-day here, so:
- P&L is in bp of yield per USD 3k DV01, mark to settlement each day;
- daily t uses the daily P&L series with NW21;
- rolls are never crossed (exit at FND-3 if the hold would cross).

## Who screens what

Two independent Claude background agents, each screening all six cards:
- screen A: `research/signals/L0/claude/b37a/`, run id `claude-r0-20261208`;
- screen B: `research/signals/L0/claude/b37b/`, run id `claude-r1-20261208`.

Neither may read the other's folder.

## Results

Two independent Claude screens: A in `claude/b37a`, B in `claude/b37b`. Each cell gives events,
net bp per event at desk-v1, and floored daily t.

| card (H1) | screen | development | validation | recent |
|---|---|---|---|---|
| NBTIME-1 | A | 1520, +0.92 (2.04) | 836, -0.33 (-0.37) | 350, -0.11 (-0.05) |
| NBTIME-1 | B | 1406, +0.92 (1.91) | -0.20 (-0.24) | -0.09 |
| ROLLPRES-1 | A | 40, -3.28 (-1.62) | 39, +1.78 (1.22) | 21, -3.77 (-1.60) |
| ROLLPRES-1 | B | 38, -2.78 (-0.68) | +4.13 (0.87) | +7.12 |
| OISHOCK-1 | A | 1, -3.43 | 1, -1.33 | 0 |
| OISHOCK-1 | B | 1, -3.39 | 1, -1.32 | 0 |
| OIACC-1 | A | 22, +0.34 (0.21) | 8, -1.70 | 2, -23.7 |
| OIACC-1 | B | 22, +0.36 (0.23) | -1.69 | 2, -23.8 |
| XRUN8-1 | A | 345, +0.94 (0.80) | 125, +2.41 (0.78) | 92, +0.10 (0.02) |
| XRUN8-1 | B | 352, +0.93 (0.78) | +2.09 (0.67) | -1.20 |
| TDM10-1 | A | 103, +1.02 (1.20) | 48, -1.68 (-1.20) | 24, -3.24 (-1.17) |
| TDM10-1 | B | 103, +1.02 (1.20) | -1.68 (-1.20) | -3.22 |

**Decision (Claude, 2026-12-08): all six cards are rejected, and none is a book candidate.**

- **NBTIME-1 is the closest miss, and it fails.**
  - Development is +0.92 bp and positive in each sub-period; A's floored t is 2.04, B's 1.91.
  - Validation and recent are negative in both screens. A also fails the validation MDE.
  - B found that about a quarter of the development edge comes from a clock gap: futures are
    taken at the 15:00 settlement while FedInvest cash prices are struck at about 15:30. With
    futures at 15:30, development falls to +0.69 bp (t 1.22). That check is post hoc and
    reported only.
  - The net-basis build matches the library's CTD table on 99.8-100% of days.
- **OISHOCK-1 is untestable as defined.** Almost every opening volume shock in the US falls on a
  release, FOMC or auction day, which leaves 1-3 events per root. The Chinese "non-news quant
  shock" has no US counterpart at this threshold.
- **XRUN8-1** rests on single years: 2011 holds 66-71% of development net, and 2021 holds 61% of
  validation net.
- **TDM10-1** is a long-duration bet. It lost in 2022-2024, and 2011 holds 90% of development
  net.
- **ROLLPRES-1** has about 100 events in all and flips sign between windows. **OIACC-1** has
  22 development events.
- Holm-adjusted development p for H1 is at least 0.09 everywhere. Correlation with the EOM-1
  proxy is below 0.3 everywhere.
- **Pre-registration error (ROLL-2 holdout).** This batch did not exclude ROLL-2's protected
  holdout footprint, so ROLLPRES-1 read the 2023-2024 front-minus-next spreads. The exposure is
  recorded in `configs/holdouts.toml [roll2]`:
  - 2023-2024 is now exposed for spread-change rules;
  - 2025-2026 stays sealed;
  - the forward window from February 2027 remains the clean test.
- desk-v2 was not computed.
