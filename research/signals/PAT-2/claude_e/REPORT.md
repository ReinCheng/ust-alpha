# PAT-2 part L, screener E (Claude, run `claude-r0-20261208`)

(Saved verbatim by Claude, the orchestrator: the screener's tool could not write `.md` files and it
returned this text.)

Price levels in Treasury futures tested as Osler tested them in FX (L1 bounce, L2 crossing speed),
and the two level trading rules CP21 (key-level breakout) and CP22 (failed breakout), each as H1
(the catalogue trade) and H2 (the opposite trade). Code `run_e.py` (sha256 `6ebcbeb6...`, full hash
in `results.json` and every `trials.jsonl` row), tests `test_run_e.py` (22 known-answer tests),
numbers `results.json`, trials `trials.jsonl` (4,034 rows). All figures are aggregates.

## Verdict

- **L1 (bounce): no level effect on ZN.** In the quiet sample (no release, auction or FOMC
  window within 30 minutes), price stops at round numbers and at prior-session, prior-week and
  overnight highs and lows about as often as at arbitrary prices from the same session and band.
  Development excesses lie between -2.3 and +4.4 percentage points; only the prior-week high is
  significant in development (+4.4 pp, monthly t 3.6, Holm-adjusted p 0.001) and it fails in
  validation (-0.1 pp) and in recent (-4.8 pp). ZF and ZB show the same null.
- **L2 (speed after a crossing): no effect in the quiet sample** (excess moves within about
  +/-0.1 bp of yield, no type significant after Holm in development). In the "all" sample (release
  minutes included) breaks of prior-session lows on ZN continue a little more than breaks of
  arbitrary prices in all three windows (see "A descriptive lead"); this is not a registered rule.
- **L3: nothing passes.** All 32 ZN settings lose money in development at desk-v1, most of them
  before costs too; Romano-Wolf rejects none (all adjusted p = 1.00), BH rejects none, Hansen SPA
  p = 1.00. The five best by development t went to stage 2 and fail every gate in 2019-2024. No
  setting is positive at desk-v2 either.

## Data, windows, rulings

- ZN decides; ZF and ZB replicate. 1-minute bars of the front contract (actual prices, no
  back-adjustment), year partitions 2010-2024 only, rows dated 2025 or later dropped on read and
  asserted. Front contract from `rolls_volume.parquet`; calendars from `configs/calendars`.
- Windows: development 2010-06-07..2018-12-31, validation 2019-2022, recent 2023-2024. L1 and L2
  are not trading rules, so all three are reported. For L3, stage 1 used development only; stage
  2 read 2019-2024 once, only for the five stage-2 settings.
- Regular sessions: ZN 2,142 / 1,001 / 499 (development / validation / recent).
- The 22 numbered rulings (R1-R22) are in `run_e.py` (`RULINGS`) and in `results.json`; in short:
  levels known before the session (prior RTH, prior Globex-day, prior ISO-week high/low, overnight
  high/low used from 08:20, round numbers on the contract grid: ZN half points, ZF quarter points,
  ZB full points; no level across a roll); L1 touch within one tick after 30 minutes without
  contact, bounce = close 15 (30) minutes later not beyond the level; L2 crossing = a minute close
  one tick beyond with no crossing in the previous 30 minutes, move at 15, 30, 60, 120 minutes;
  control = Osler's random levels in the session band, 1,000 random sets per session, p = share of
  sets at or above the real rate; inference by monthly Newey-West t, random-set p,
  time-of-day-matched control, Holm across level types; L3 on 5, 15, 30-minute RTH bars and
  60-minute all-hours bars with the catalogue's CP21/CP22 rules, H2 mirrored, decision at the bar
  close, fill at the next minute's close, stops at the worse of stop and open plus a tick, targets
  on a trade-through, flat 14:55, quiet variant, no entries around rolls; desk-v1 decides, desk-v2
  reported. Multi-session bars were not run for CP21/CP22.

## Process notes

1. While debugging, before the counts file was first written, a smoke test printed L1/L2
   outcomes and four CP21 settings on ZN 2015-2016 (development). No ruling or parameter changed.
2. Amendment A1 (after the first full run, before any L3 result was read): the control rate now
   uses the random-set expectation instead of pooling every control level (which over-weighted
   wide-band sessions). Counts and random-set p-values did not change; same conclusion.
3. The first full run stopped in stage 2 on a bookkeeping error before anything of stage 2 was
   written or read; the corrected run is deterministic and picked the same five settings.

## Counts before any return (ZN, development)

2,122 sessions with a band; control 33 levels a session; 26,099 quiet touches, 26,666 quiet
crossings. Per type (touches quiet / crossings quiet): round 1,366 / 1,356; prior RTH high 664 /
721; prior RTH low 622 / 663; prior Globex high 616 / 643; prior Globex low 544 / 557; prior week
high 319 / 324; prior week low 224 / 217; overnight high 912 / 944; overnight low 825 / 813. CP21
confirmed (5/15/30/60 min): 4,512 / 4,015 / 3,627 / 3,144; CP22 confirmed: 5,000 / 3,315 / 2,914 /
2,376. Geometry samples in `geometry_cp21_zn_5m.png` and `geometry_cp22_zn_5m.png` (ticks from the
level, no prices).

## L1: bounce rates (ZN, quiet, excess over control at 15 minutes, pp, monthly t)

Development / validation / recent: round -0.7 (-1.1) / +1.7 (+1.5) / +1.2 (+0.1); prior RTH high
-0.2 / +3.6 (+2.8) / +0.2; prior RTH low +0.6 / -1.6 / -2.3; prior Globex high +0.1 / -0.8 / -2.5;
prior Globex low -2.2 / -3.7 / -0.9; prior week high +4.4 (+3.6) / -0.1 / -4.8; prior week low -1.2
/ +1.2 / -1.5; overnight high -0.7 / -0.0 / +1.1; overnight low +0.2 / -2.7 / -0.7. Control rate
78-80%. Holm (development, 15 min): only the prior-week high rejected; it fails later and on ZF and
ZB. Across ZN, ZF, ZB (162 quiet cells): 8 with t >= 2 and 2 with t <= -2, close to chance. Osler's
FX effect was about +4 to +6 pp; nothing of that size and persistence appears here.

## L2: moves after a crossing (ZN, quiet)

No type significant after Holm in development on any contract; round numbers: 2-hour excess
-0.004 bp (t 0.1). Across ZN, ZF, ZB (324 quiet cells): 10 with t >= 2, 2 with t <= -2.

### A descriptive lead (not a registered rule, no decision weight)

With release minutes included, crossings of the prior RTH low and prior Globex low on ZN continue
more than crossings of arbitrary prices in every window (prior RTH low +0.05 bp at 15 minutes, t
2.2, development; +0.17 bp at 120 minutes, t 3.0, validation; +0.17 bp, t 2.5, recent; prior Globex
low +0.21 to +0.27 bp in recent, t up to 3.9). Lows only, no latency, no cost, picked from 324
cells after the fact; ZB shows it for prior Globex lows, ZF does not. It fits Osler's stop-loss
cascade. A separate pre-registration (fresh break of a prior-session low just after a release,
follow 15-60 minutes, one-minute latency, desk-v1) is the only follow-up this screen suggests.

## L3 stage 1 (ZN, development, desk-v1)

All 32 settings have negative net (daily t from -2.06 to -13.65); gross is negative for both H1 and
H2 because price does not move after a confirmation (mean move within +/-0.03 bp at 5-120 minutes),
so the fill rules cost about half a tick a trade. Romano-Wolf rejects 0 of 32, BH 0, Hansen SPA p
1.00. Full table in `results.json` (`l3_stage1`).

## L3 stage 2 (five best by development t; 2019-2024 read once)

CP21-H2 30m quiet, CP21-H1 30m all, CP21-H2 60m quiet, CP21-H1 60m all, CP21-H2 60m all: pooled
floored t -2.27, -1.50, -1.69, -1.89, -2.80; negative in both windows; gross below zero; Holm p
1.00; desk-v2 negative too (pooled t -0.91 to -2.42). Pass list: empty.

## Limits

1-minute bars (intra-minute order unknown; stop first when stop and target meet); fixed durations
(ZN 6.3, ZF 4.4, ZB 15); multi-session bars not run for CP21/CP22.

## Reproduce

    USTALPHA_DATA_DIR=<data tree> PAT2_DESK_V2_ORDER_BP=<owner's desk-v2 figure> \
      uv run --locked python research/signals/PAT-2/claude_e/run_e.py
    uv run --locked pytest -q research/signals/PAT-2/claude_e
