# L0 batch 23: the FOMC minutes clock (pre-registration)

Written 2026-12-08 08:56 New York by Claude, before any return of this card was computed. FOMC-1
(the drift around FOMC statements, validated thin) suggests investors are paid to hold duration into
scheduled policy information. The minutes are a second, smaller scheduled release on a different
day (14:00 New York, about three weeks after each meeting; 8 a year), never tested here (148 signals
in `research/trials.csv`).

Harness `ustalpha.screen`, futures lane: development 2010-06-07..2018-12-31, validation 2019-2022 for
book admission, 2023+ sealed; desk-v1 at USD 3k DV01; L0 gates and book admission as batch 16.
Calendar: minutes release days in `configs/calendars/fomc_dates.csv` (kind = minutes).

- **H1 (`MINUTES-1/H1/pre`):** long ZN from the 15:00 mark of the session before the release day to
  the 15:00 mark of the release day (the 14:00 release is inside the hold).
- **S1 (`MINUTES-1/S1/post`):** long ZN from the release day's 15:00 mark to the next session's mark
  (does the information drift continue after the release?).
- **S2 (`MINUTES-1/S2/zf`):** H1 on ZF.
- Diagnostics: release days that fall within two sessions of another scheduled event (payrolls,
  CPI, FOMC, month-end) reported apart; correlation with FOMC-1 and EOM-1; by year.
- Expected power is low (about 68 development events); a card under 100 trades is marked
  underpowered and cannot pass on t alone.

Screener: Claude background agent (`research/signals/L0/claude/b23/`), run id `claude-r0-20261208`.

## Results

| variant | dev net bp/trade (t) | val net bp/trade (t) | verdict |
|---|---|---|---|
| H1 +ZN into the release | -0.36 (-0.64) | -0.57 (-0.73) | rejected (gross negative; underpowered, 68 trades) |
| S1 +ZN after the release | +0.46 (0.74) | +0.43 (0.47) | rejected |
| S2 H1 on ZF | -0.13 (-0.24) | -0.41 (-0.49) | rejected |

No premium for holding duration into the minutes; the FOMC-1 effect does not extend to this
second, smaller release.
