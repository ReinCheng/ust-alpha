# L0 batch 37: daily methods from public practitioner sources (pre-registration)

Written 2026-12-08 at about 23:25 New York by Claude, before any return of these rules was computed.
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

(to be filled at intake)
