# OTRPRE-1R, build D (from b33d)

Run id `claude-r1-20261210`; trial ids `OTRPRE-1R/old/D`, `OTRPRE-1R/fixed/D`; code `run_b55d.py` (sha256 `741c7036…a64c6`) = `b33d/run_b33d.py` (`eab8f3e7…c6bfa`) plus one switch `otr = old | fixed` acting on R6 (on-the-run set for bracket exclusions) and R13 (OTRPRE-1 events and P). REPORT written by Claude from the build agent's final message.

`fixed`: a new issue of tenor k is a non-reopening nominal auction (as before) or a reopening whose `security_term` matches `^k-Year$` (k = 2, 3, 5, 7, 10), filed under k; offerings < USD 1bn are never new issues. Only OTRPRE-1 H1 (`d_to_i1`) runs; desk-v1 + SOMA fee; nothing after 2024-12-31 loaded (asserted).

## Step 0: reproduction with `old`

Exact: pre-sample 84 events, net +0.496, floored t 1.960, clustered t 4.07; 2018-20 / 2021-22 / 2023-24: 46 / 24 / 23 events, net +0.525 / +0.418 / +0.502, floored t 1.83 / 1.07 / 1.42.

## Events added by `fixed` (H1 outcome)

Pre-sample: 2013-08-28 5y dropped (bracket_duration); 2013-09-25 5y -0.45; 2015-05-26 2y dropped; 2015-08-25 2y dropped; 2015-09-22 2y dropped (no_entry_mark); 2015-11-04 2y +0.06; 2016-02-23 2y +0.12; 2017-04-25 2y -0.52; 2017-10-24 2y +0.22; 2017-11-27 5y dropped; 2017-12-27 5y -1.31. Development: 2019-03-26 2y +0.91; 2019-03-27 5y +0.83; 2019-04-23 2y dropped (early close); 2019-05-28 5y +0.48; 2019-11-05 3y +0.74. Validation: 2022-01-25 5y dropped.

P changed (old -> fixed): 2013-10-29 5y dropped -> dropped; 2015-06-23 2y dropped -> +1.96; 2015-11-23 2y dropped -> -0.73; 2016-03-28 2y -0.93 -> -0.78; 2017-05-23 2y -2.31 -> -0.31; 2017-11-27 2y +1.97 -> -0.77; 2018-01-24 5y dropped -> -0.98; 2019-05-28 2y +1.08 -> dropped; 2019-06-26 5y +0.18 -> -0.63; 2019-12-09 3y +0.56 -> +0.31; 2022-02-23 5y -0.99 -> dropped. No other event changed; 2023-24 unchanged; the USD 1bn filter changes nothing.

## Results (OTRPRE-1 H1, fee version; net bp per event)

| window | definition | events (trades) | net | floored daily t | clustered t (CR1) | years > 0 | 2x cost | delay (events) |
|---|---|---|---|---|---|---|---|---|
| pre-sample 2011-17 | old | 84 (101) | +0.496 | 1.96 | 4.07 (4.70) | 5/7 | +0.440 | +0.524 (83) |
| pre-sample 2011-17 | **fixed** | **88 (109)** | **+0.453** | **1.88** | 3.86 (4.47) | 5/7 | +0.396 | +0.533 (88) |
| 2018-20 | old | 46 (59) | +0.525 | 1.83 | 3.65 (3.49) | 3/3 | +0.469 | +0.563 (45) |
| 2018-20 | fixed | 47 (63) | +0.475 | 1.70 | 3.49 (3.52) | 3/3 | +0.419 | +0.544 (46) |
| 2021-22 | old | 24 (28) | +0.418 | 1.07 | 1.48 (0.59) | 2/2 | +0.361 | +0.310 (26) |
| 2021-22 | fixed | 24 (27) | +0.449 | 1.13 | 1.60 (0.69) | 2/2 | +0.392 | +0.350 (26) |
| 2023-24 | old = fixed | 23 (28) | +0.502 | 1.42 | 2.43 (2.18) | 2/2 | +0.444 | +0.570 (19) |

Pre-sample `fixed`: floored t at 2x cost 1.64 (old 1.74); gross 9.0x round trip (old 9.8x); largest year share 0.32; by year 2011 -0.55, 2012 -0.04, 2013 +0.79, 2014 +0.40, 2015 +0.80, 2016 +0.38, 2017 +0.56.

## Decision (build D)

**Not met**: repaired pre-sample floored daily t 1.88 < 2.0 (net, 2x cost and delay all > 0). The card needs both builds, so OTRPRE-1 stays closed and no OTRPRE-2 opens. The repair moves D down (1.96 -> 1.88): most added 2013-17 trades net about zero or below, and the corrected P on 2017-11-27 turns +1.97 into -0.77.

## Caveats

Informational only (pre-sample spent 2026-12-08). Added events cluster in 2015-17 and 2019, where P is a reopened older note (a different trade in kind). 207 bracket_duration drops on the pre-sample. Special-repo risk unmeasured (break-even special about 44 bp a year). Checks: ruff, 6 pytest tests, desk-privacy scan clean; inherited type-annotation debt from b33d.
