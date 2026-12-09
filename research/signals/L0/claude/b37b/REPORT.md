# L0 batch 37, screen B (Claude, second implementation): six daily cards from public sources

Run `claude-r1-20261208`. Script `run_b37b.py` (sha256 `fc7562e346fc...`, in `results.json` and every trials row). Tests `test_run_b37b.py`: 15 known-answer tests on synthetic data, all pass; `make format && make check` pass. Outputs: `results.json` (every aggregate) and `trials.jsonl` (682 rows, cost id `desk-v1`, no nulls).

Rules: the batch-37 pre-registration (its frozen specifics win), the source sections it names (Chinese sources A2-A5, TradingView scripts section 5, forums and newsletters M3) and the common rules of batches 36 and 31.

**Independence.** I did not read screen A's folder (`b37a`). Earlier screens were read only for conventions: the batch-19 LBASIS-1 build (net-basis arithmetic, SOFR/EFFR financing), batch 33-35 screen B scripts (cost loading, seal guard, admission checks) and the ROLL-2 calendar helpers in `ustalpha.studies.roll2`.

**Seal.** Nothing dated 2025-01-01 or later was used. The latest date loaded per input is in `results.json` (`loaded_through`): settlements, 1-minute bars, FedInvest and funding all end 2024-12-31; GSW 2024-12-30. Partitioned tables were filtered by year before loading. Three small reference files have no partitions and were filtered right after reading: the GSW curve CSV, the instrument definitions and the security master/auction table. Only definitions and terms were used from the last two. The 2025 rule calendar is used only to locate first notice days.

**desk-v2** was not reported: `UST_DESK_V2_BP` was not set for this run.

## Verdict (screen B)

**None of the six cards passes L0, and none is a book candidate.** In every card, H1 fails at least one L0 gate on development. Every H1 also fails book admission, and four of the six lose money in recent 2023-2024.

| card | H1 development net bp / event (floored daily t) | L0 | book | recent net > 0 | why |
|---|---|---|---|---|---|
| NBTIME-1 | +0.92 (1.91) | fail (t < 2.0; 3 of 4 gates met) | no | no | Closest miss. The edge is gone in validation (-0.20) and recent (-0.09). Part of it comes from the 15:00 vs 15:30 clock gap inside the net basis (see diagnostics). |
| ROLLPRES-1 | -2.78 (-0.68) | fail, underpowered (38 events) | no | yes (+7.12) | The development sign is the opposite of validation and recent; about 100 events in all. |
| OISHOCK-1 | -3.39 (-0.71) | fail, underpowered (1 event) | no | no events | Almost every big 08:20-08:50 volume shock falls on a release, FOMC or auction day. |
| OIACC-1 | +0.36 (0.23) | fail, underpowered (22 events) | no | no (-23.8, 2 events) | The full acceleration condition almost never fires. The simple OI rule (S1) has no edge. |
| XRUN8-1 | +0.93 (0.78) | fail (t; MDE) | no | no (-1.20) | Positive in development and validation but driven by single years (2011 holds 71% of development net, 2021 61% of validation). Negative in recent. |
| TDM10-1 | +1.02 (1.20) | fail (t; MDE) | no | no (-3.22) | Development is positive (2011 and 2013-15). Validation (-1.68) and recent (-3.22) are negative. |

## Results

### Main table (net per event and floored daily t at desk-v1, USD 3k DV01)

Each cell: events; gross / net bp per event; event t / floored daily t.

| arm | development | validation | recent |
|---|---|---|---|
| `NBTIME-1/H1/zn-short` | 1406; +0.97 / +0.92; +3.25 / +1.91 | 778; -0.14 / -0.20; -0.43 / -0.24 | 316; -0.04 / -0.09; -0.09 / -0.05 |
| `NBTIME-1/S1/zn-long` | 1406; -0.97 / -1.03; -3.63 / -2.13 | 778; +0.14 / +0.09; +0.19 / +0.11 | 316; +0.04 / -0.02; -0.02 / -0.01 |
| `NBTIME-1/S2/strip` | 5900; +0.30 / +0.26; +2.17 / +0.88 | 3183; +0.09 / +0.05; +0.23 / +0.08 | 1412; +0.52 / +0.48; +1.03 / +0.38 |
| `ROLLPRES-1/H1/pool-short` | 38; -2.74 / -2.78; -1.58 / -0.68 | 41; +4.17 / +4.13; +1.42 / +0.87 | 21; +7.16 / +7.12; +1.64 / +0.99 |
| `ROLLPRES-1/S1/pool-long` | 38; +2.74 / +2.69; +1.53 / +0.66 | 41; -4.17 / -4.21; -1.45 / -0.89 | 21; -7.16 / -7.20; -1.66 / -1.00 |
| `OISHOCK-1/H1/zn-3d` | 1; -3.33 / -3.39; n/a / -0.71 | 1; -1.27 / -1.32; n/a / -0.28 | 0; n/a / n/a; n/a / n/a |
| `OISHOCK-1/S1/zn-1d` | 1; +0.89 / +0.83; n/a / +0.97 | 1; -3.17 / -3.22; n/a / -1.01 | 0; n/a / n/a; n/a / n/a |
| `OISHOCK-1/S2/zn-5d` | 1; -3.78 / -3.83; n/a / -0.80 | 1; -4.44 / -4.49; n/a / -0.59 | 0; n/a / n/a; n/a / n/a |
| `OISHOCK-1/S3/pool` | 2; -3.63 / -3.68; -12.78 / -0.82 | 4; -0.36 / -0.41; -0.46 / -0.11 | 0; n/a / n/a; n/a / n/a |
| `OIACC-1/H1/zn-3d` | 22; +0.41 / +0.36; +0.27 / +0.23 | 8; -1.64 / -1.69; -0.35 / -0.37 | 2; -23.72 / -23.78; -11.80 / -1.50 |
| `OIACC-1/S1/zn-simple` | 633; +0.14 / +0.08; +0.47 / +0.43 | 291; -0.38 / -0.43; -1.31 / -1.22 | 150; -0.80 / -0.86; -1.47 / -1.41 |
| `OIACC-1/S2/pool` | 98; -0.05 / -0.10; -0.13 / -0.10 | 45; -2.41 / -2.45; -1.67 / -1.47 | 19; -5.31 / -5.35; -1.55 / -1.20 |
| `XRUN8-1/H1/pool-trend` | 352; +0.97 / +0.93; +1.53 / +0.78 | 123; +2.13 / +2.09; +1.29 / +0.67 | 89; -1.16 / -1.20; -0.38 / -0.23 |
| `XRUN8-1/S1/pool-fade` | 352; -0.97 / -1.01; -1.67 / -0.85 | 123; -2.13 / -2.18; -1.34 / -0.70 | 89; +1.16 / +1.11; +0.35 / +0.21 |
| `XRUN8-1/S2/zn-trend` | 73; +0.44 / +0.38; +0.25 / +0.23 | 21; +0.61 / +0.55; +0.11 / +0.10 | 21; -6.05 / -6.11; -1.06 / -0.92 |
| `TDM10-1/H1/zn` | 103; +1.07 / +1.02; +1.25 / +1.20 | 48; -1.63 / -1.68; -1.33 / -1.20 | 24; -3.16 / -3.22; -1.38 / -1.16 |
| `TDM10-1/S1/zb` | 103; +1.24 / +1.21; +1.64 / +1.50 | 48; -1.35 / -1.38; -1.11 / -1.06 | 24; -1.91 / -1.94; -0.87 / -0.77 |
| `TDM10-1/S2/zn-nonrefund` | 69; +1.60 / +1.54; +1.53 / +1.48 | 32; -3.09 / -3.14; -2.05 / -1.72 | 16; -4.21 / -4.27; -1.64 / -1.25 |

### Development checks per arm

| arm | gross / round trip | one-tick stress net | top-5 days share | top-5 events share | Holm p (dev) | L0 gates met | underpowered | L0 pass | corr EOM-1 dev / val / rec |
|---|---|---|---|---|---|---|---|---|---|
| `NBTIME-1/H1/zn-short` | +17.9 | +0.54 | +0.31 | +0.16 | 0.11 | 3/4 (subperiods_2_of_3, gross_ge_3x_rt, mde_le_mean) | no | no | +0.00 / -0.14 / -0.01 |
| `NBTIME-1/S1/zn-long` | -17.9 | -1.40 | n/a | n/a | 0.10 | 0/4 (none) | no | no | -0.00 / +0.14 / +0.01 |
| `NBTIME-1/S2/strip` | +7.7 | -0.20 | +0.65 | +0.14 | 0.38 | 2/4 (subperiods_2_of_3, gross_ge_3x_rt) | no | no | -0.09 / -0.14 / -0.07 |
| `ROLLPRES-1/H1/pool-short` | -65.3 | -3.19 | n/a | n/a | 0.99 | 0/4 (none) | yes | no | -0.06 / +0.08 / +0.02 |
| `ROLLPRES-1/S1/pool-long` | +65.3 | +2.28 | +1.97 | +0.95 | 0.99 | 2/4 (subperiods_2_of_3, gross_ge_3x_rt) | yes | no | +0.06 / -0.08 / -0.02 |
| `OISHOCK-1/H1/zn-3d` | -61.4 | -3.81 | n/a | n/a | 1.00 | 0/4 (none) | yes | no | +0.00 / +0.06 / n/a |
| `OISHOCK-1/S1/zn-1d` | +16.4 | +0.41 | +1.03 | +1.00 | 1.00 | 1/4 (gross_ge_3x_rt) | yes | no | -0.00 / +0.05 / n/a |
| `OISHOCK-1/S2/zn-5d` | -69.5 | -4.26 | n/a | n/a | 1.00 | 0/4 (none) | yes | no | +0.00 / +0.04 / n/a |
| `OISHOCK-1/S3/pool` | -77.2 | -4.08 | n/a | n/a | 1.00 | 0/4 (none) | yes | no | +0.00 / +0.04 / n/a |
| `OIACC-1/H1/zn-3d` | +7.6 | -0.02 | +4.88 | +5.31 | 1.00 | 2/4 (subperiods_2_of_3, gross_ge_3x_rt) | yes | no | +0.00 / +0.02 / +0.00 |
| `OIACC-1/S1/zn-simple` | +2.6 | -0.30 | +1.24 | +1.24 | 1.00 | 0/4 (none) | no | no | +0.03 / -0.13 / -0.08 |
| `OIACC-1/S2/pool` | -1.3 | -0.47 | n/a | n/a | 1.00 | 0/4 (none) | yes | no | +0.01 / +0.05 / -0.00 |
| `XRUN8-1/H1/pool-trend` | +23.5 | +0.51 | +0.90 | +0.48 | 1.00 | 2/4 (subperiods_2_of_3, gross_ge_3x_rt) | no | no | -0.06 / -0.15 / -0.05 |
| `XRUN8-1/S1/pool-fade` | -23.5 | -1.43 | n/a | n/a | 1.00 | 0/4 (none) | no | no | +0.06 / +0.15 / +0.05 |
| `XRUN8-1/S2/zn-trend` | +8.0 | -0.00 | +2.97 | +4.91 | 1.00 | 1/4 (gross_ge_3x_rt) | yes | no | -0.03 / -0.13 / -0.04 |
| `TDM10-1/H1/zn` | +19.8 | +0.64 | +0.69 | +0.81 | 0.40 | 2/4 (subperiods_2_of_3, gross_ge_3x_rt) | no | no | -0.00 / +0.00 / +0.00 |
| `TDM10-1/S1/zb` | +42.1 | +0.87 | +0.48 | +0.56 | 0.40 | 2/4 (subperiods_2_of_3, gross_ge_3x_rt) | no | no | -0.00 / +0.00 / +0.00 |
| `TDM10-1/S2/zn-nonrefund` | +29.4 | +1.16 | +0.68 | +0.79 | 0.40 | 2/4 (subperiods_2_of_3, gross_ge_3x_rt) | yes | no | -0.00 / +0.00 / +0.00 |

### Stress in validation and recent (one tick per side, net bp per event)

| arm | validation | recent |
|---|---|---|
| `NBTIME-1/H1/zn-short` | -0.57 | -0.57 |
| `NBTIME-1/S1/zn-long` | -0.28 | -0.50 |
| `NBTIME-1/S2/strip` | -0.31 | +0.02 |
| `ROLLPRES-1/H1/pool-short` | +3.81 | +6.70 |
| `ROLLPRES-1/S1/pool-long` | -4.53 | -7.62 |
| `OISHOCK-1/H1/zn-3d` | -1.72 | n/a |
| `OISHOCK-1/S1/zn-1d` | -3.63 | n/a |
| `OISHOCK-1/S2/zn-5d` | -4.89 | n/a |
| `OISHOCK-1/S3/pool` | -0.69 | n/a |
| `OIACC-1/H1/zn-3d` | -2.06 | -24.25 |
| `OIACC-1/S1/zn-simple` | -0.81 | -1.34 |
| `OIACC-1/S2/pool` | -2.78 | -5.76 |
| `XRUN8-1/H1/pool-trend` | +1.76 | -1.63 |
| `XRUN8-1/S1/pool-fade` | -2.51 | +0.68 |
| `XRUN8-1/S2/zn-trend` | +0.17 | -6.59 |
| `TDM10-1/H1/zn` | -2.05 | -3.70 |
| `TDM10-1/S1/zb` | -1.67 | -2.39 |
| `TDM10-1/S2/zn-nonrefund` | -3.51 | -4.74 |

### Book admission (H1 only)

| H1 | dev mean > 0 | val mean > 0 | dev t >= 1 | ex-best-5 dev / val > 0 | year share dev <= 40% / val <= 60% | EOM-1 corr < 0.3 (pooled) | recent net > 0 | book candidate |
|---|---|---|---|---|---|---|---|---|
| `NBTIME-1/H1/zn-short` | yes | no | yes | yes / no | yes / no (+0.24 / n/a) | yes (-0.06) | no | no |
| `ROLLPRES-1/H1/pool-short` | no | yes | no | no / no | no / no (n/a / +0.75) | yes (+0.01) | yes | no |
| `OISHOCK-1/H1/zn-3d` | no | no | no | no / no | no / no (n/a / n/a) | yes (+0.03) | no | no |
| `OIACC-1/H1/zn-3d` | yes | no | no | no / no | no / no (+2.79 / n/a) | yes (+0.01) | no | no |
| `XRUN8-1/H1/pool-trend` | yes | yes | no | yes / no | no / no (+0.71 / +0.61) | yes (-0.10) | no | no |
| `TDM10-1/H1/zn` | yes | no | yes | yes / no | no / no (+0.90 / n/a) | yes (-0.00) | no | no |

### H1 by year (entry year: events, net bp per event)

- `NBTIME-1/H1/zn-short`: 2011 105, +2.40; 2012 209, +0.95; 2013 185, +1.26; 2014 185, -0.02; 2015 163, +1.10; 2016 187, -0.32; 2017 207, +1.21; 2018 165, +1.45; 2019 171, +0.31; 2020 205, -1.46; 2021 209, +0.44; 2022 193, -0.00; 2023 179, +2.62; 2024 137, -3.63.
- `ROLLPRES-1/H1/pool-short`: 2013 2, +6.45; 2014 5, -0.18; 2015 13, -2.86; 2016 10, -8.91; 2017 4, +9.51; 2018 4, -7.36; 2019 15, +4.08; 2020 9, -3.02; 2021 5, +1.62; 2022 12, +10.60; 2023 10, +9.32; 2024 11, +5.11.
- `OISHOCK-1/H1/zn-3d`: 2018 1, -3.39; 2019 1, -1.32.
- `OIACC-1/H1/zn-3d`: 2010 1, -2.55; 2012 2, +3.96; 2013 4, -2.31; 2014 2, -3.05; 2015 2, -7.48; 2016 5, +1.89; 2017 2, +0.69; 2018 4, +5.49; 2019 2, +0.45; 2020 2, +4.95; 2021 3, +2.34; 2022 1, -31.35; 2023 1, -25.79; 2024 1, -21.76.
- `XRUN8-1/H1/pool-trend`: 2010 25, +1.73; 2011 41, +5.50; 2012 42, -1.79; 2013 42, +2.94; 2014 36, -2.80; 2015 31, +3.45; 2016 44, -2.23; 2017 49, +1.46; 2018 42, +0.75; 2019 34, -0.22; 2020 28, +3.09; 2021 21, +7.51; 2022 40, +0.52; 2023 47, -0.95; 2024 42, -1.47.
- `TDM10-1/H1/zn`: 2010 7, -4.08; 2011 12, +7.88; 2012 12, -3.51; 2013 12, +5.53; 2014 12, +2.27; 2015 12, +1.25; 2016 12, -1.90; 2017 12, +0.86; 2018 12, -1.25; 2019 12, +2.24; 2020 12, -1.61; 2021 12, -1.10; 2022 12, -6.26; 2023 12, -2.89; 2024 12, -3.55.

### H1 sub-periods, long/short and one-session delay (development unless stated)

| H1 | 2010-12 | 2013-15 | 2016-18 | val MDE | long n, net | short n, net | delayed entry dev / val / rec |
|---|---|---|---|---|---|---|---|
| `NBTIME-1/H1/zn-short` | +1.43 | +0.77 | +0.77 | +0.77 | 672, +1.68 | 734, +0.22 | +1.02 / -0.20 / -0.48 |
| `ROLLPRES-1/H1/pool-short` | n/a | -1.26 | -4.47 | +5.15 | 19, -7.00 | 19, +1.44 | -0.79 / +1.47 / +8.17 |
| `OISHOCK-1/H1/zn-3d` | n/a | n/a | -3.39 | n/a | 0, n/a | 1, -3.39 | -4.31 / -3.63 / n/a |
| `OIACC-1/H1/zn-3d` | +1.79 | -3.79 | +2.98 | +3.86 | 10, +1.59 | 12, -0.67 | -0.26 / -1.34 / -18.78 |
| `XRUN8-1/H1/pool-trend` | +1.79 | +1.19 | +0.04 | +1.78 | 192, +2.41 | 160, -0.85 | +1.19 / +2.43 / -1.14 |
| `TDM10-1/H1/zn` | +0.77 | +3.02 | -0.77 | +2.38 | 103, +1.02 | 0, n/a | +0.04 / -1.30 / -3.99 |

## Diagnostics (report only)

- **NBTIME-1 net-basis build.**
  - The CTD (largest implied repo) agrees with the library basis table (`data/derived/basis/v1`, 2018-04 onward) on 99.8-100% of front-contract days for ZN, ZB and ZT. The median net-basis difference is 0.00/32.
  - Daily net-basis changes correlate only 0.60 (ZN), 0.27 (ZB) and 0.87 (ZT) with the table's. The table prices the futures near 15:30, with the cash. The card prices them at the 15:00 settlement (frozen specific).
  - So the card's net basis contains the futures move from 15:00 to 15:30 of the day before.
  - Median CTD net basis near FND-10 is -0.1 to -0.3/32. It is slightly negative against SOFR/EFFR, as in the library table. The level does not enter the MA5-MA20 signal.
- **NBTIME-1 on an aligned clock** (added after the first run; post hoc; report only). This uses the same rule with the futures priced at the last close before 15:30, the FedInvest clock.
  - Signal agreement with the card's version: ZT 92%, ZF 80%, ZN 72%, ZB 70%.
  - H1: development 1366 events, +0.69 bp (floored t +1.22); validation -0.58 (-0.66); recent +0.49 (+0.26).
  - S2 strip: development -0.03, validation +0.18, recent +1.40 (t +1.01).
  - About a quarter of the development edge depends on the clock gap. Neither version holds in validation.
- **NBTIME-1 by side (development).** Longs (net basis falling) +1.68 bp; shorts +0.22. The entry is robust to a one-session delay (+1.02 development), but not in recent (-0.48).
- **ROLLPRES-1 OI pace.** H1 net per event by window, split into rolls with the deferred contract's OI share ahead of / behind its 12-roll median:
  - development: ahead -1.99 (20 events), behind -3.66 (18);
  - validation: ahead +2.72 (24), behind +6.12 (17);
  - recent: ahead +6.31 (13), behind +8.43 (8).
  - The 'aggressive rolling' conditioner does not help in any window. Development has 38 events, validation 41 and recent 21: about 100 in all, as the card expected.
- **OISHOCK-1 triggers.** Raw triggers (volume and z conditions met) were ZN 104, ZF 103 and UB 59 over 2010-2024. Of these, 102, 99 and 58 fell on excluded days (release, FOMC, coupon auction or no 15:00 close). One more ZF trigger failed the 50% confirmation.
  - That leaves 2 ZN events (one flagged by the 08:30-spike proxy), 3 ZF and 1 UB.
  - The source's asymmetric hold (longs 5, shorts 1) on ZN: development +0.83 (1 event), validation -4.49 (1 event).
  - The card cannot be tested on US data with this definition.
- **OIACC-1.** H1 fired 23-40 times per root in 15 years, and 1,612 sessions were excluded by the FND and FOMC-week windows. Aggregate OI was unknown at the decision on about 19 sessions per root (late records).
- **XRUN8-1 settlement trigger** (the literal reading, which uses the settlement it trades at): development 348 events, +0.80 bp (t +0.68); validation +2.35; recent -0.81. It is close to the 15:00-mark version.
- **TDM10-1.** It is long-only by construction, so its sign is a duration bet. Development years: 2011 +7.9 and 2013 +5.5 carry it, and 2022 (-6.3), 2023 (-2.9) and 2024 (-3.6) lose. Excluding refunding months (S2) makes validation worse (-3.14).

## Process notes and limits

- **Session calendar.** The data has sessions on some Good Fridays and on 2010-12-24 and 2015-07-03 (early closes), which the CBOT rule calendar omits. ZN settlements are missing on 2020-02-27 and 2020-06-30. Those days are not sessions; the next settlement change spans them inside one contract.
- **Release calendar.** It holds BLS 08:30 releases, weekly jobless claims (by rule) and three 10:00 releases. Retail sales, GDP, durable goods, housing, Michigan sentiment and other releases are not held (ruling 14). OISHOCK-1 is not affected in practice: only two ZN events survive, and one carries the 08:30 spike flag.
- **Top-5 share above 1.** A top-5 share above 1 means the five best days earned more than the window's total (the other days lost). 'n/a' means the window's total net was not positive.
- **Event t and overlap.** NBTIME-1 tranches overlap (5-session holds opened daily), so the event t (3.25) overstates the evidence. The floored daily t (1.91) is the registered statistic.
- **Pooled arms.** The daily ledger is the sum over roots (ruling 8), so up to 4-9 units are open at once in XRUN8-1 H1 and the NBTIME-1 strip.
- **Recent window and ROLL-2.** ROLLPRES-1 reads front-minus-next spreads in 2023-2024, which is ROLL-2's declared but unrun holdout footprint. ROLL-2 was rejected and closed on 2026-12-06, so under PROCESS section 4 it has nothing left to protect. This is recorded as prior exposure.

## Rulings (written before any return was computed; unchanged)

1. Seal: every read filters year partitions and dates to < 2025-01-01 before loading (settlements, 1-minute bars, FedInvest, funding rates, GSW, auctions, security master); a guard raises on any later row and records the latest date per input.
2. Windows: development 2010-06-07..2018-12-31 (NBTIME-1 from 2011-07-01), validation 2019-2022, recent 2023-2024, all in one run and reported apart. An event belongs to the window of its entry session; its daily P&L is booked on the sessions it spans (a hold may run past the window end). An event whose exit would fall on or after 2025-01-01 is dropped and counted. Inputs may look back before a window.
3. Sessions: CBOT Treasury sessions = trade dates with a ZN outright settlement in the data (checked against the CBOT rule calendar of ustalpha.studies.roll2). 'FND-k', 'TDk', 'hold n sessions' count these sessions. The rule calendar extends the list past 2024 only to locate the first notice days of 2025 contracts (no data).
4. Contracts: quarterly outrights keyed by root and delivery month (symbol decoded against the trade date; ids are reused). FND = last business day before the delivery month (roll2.first_notice_day). The held contract for an entry at session d is the nearest contract with d before its FND-3; every hold exits at the earlier of its scheduled exit and FND-3 of the held contract (rolls never crossed). ROLLPRES-1 holds the deferred contract it names.
5. Prices and P&L: entries, exits and daily marks are CME settlements of the held contract (the 15:00 New York settlement, executable as trade at settlement). P&L in bp of yield per USD 3k DV01 = settlement change in points x 100 / dv01_bp, dv01_bp from ustalpha.risk.dv01.futures_dv01_bp_series (GSW strictly before the entry session, RISK-1), fixed at entry for the life of the event. A missing interior settlement carries the last one.
6. Decision prices: a rule that reads day d's own price and trades at d's settlement uses the 15:00 mark instead (close of the contract's last 1-minute bar starting 14:00-14:59 New York on d, PROCESS 2b C1); no mark, no signal. A settlement of d-1 read at d's 15:00 decision must be known by then (final received by 15:00, or a preliminary received by 15:00 with the same value); otherwise the rule skips d (counted). Open interest for d is used only from its open_interest_at.
7. Costs: desk-v1 per order at USD 3k DV01 (ustalpha.eval.desk_cost; the l0b30 extract, cross-checked against the private table, which supplies UB); entry cost on the entry session and exit cost on the exit session of the daily ledger. A fractional tranche pays the 3k per-order bp rate times its weight. Stress: one tick per side (the contract's min_price_increment) plus USD 1.25 per contract per side, in place of desk-v1. desk-v2 only if UST_DESK_V2_BP is set (its value is never written); it was not set for this run.
8. Events: per-event figures are bp per USD 3k DV01 of the event's own position (an NBTIME-1 tranche of 1/5 unit is scaled to a full unit). Events stack: overlapping events of one arm and root are separate positions summed in the daily ledger. Pooled arms: each root's event is a full unit and the daily ledger is the sum over roots.
9. Statistics: event t = iid t of per-event net; floored daily t = mean / max(iid, NW10, NW21) SE of the daily net ledger including flat sessions (ustalpha.cashrv.cards.se_floor); by year (entry year); top-5 share = summed net of the five best ledger days over the window's summed net (and the same for the five best events); gross / round trip = mean gross per event over the mean desk-v1 round trip per event.
10. L0 (development): floored daily t >= 2.0; net per event > 0 in at least 2 of the sub-periods 2010-12 (NBTIME-1 2011-07..2012), 2013-15, 2016-18; gross >= 3x round trip; validation MDE = 2 x sd(development net per event) / sqrt(N_val), N_val = development events per year x 4, <= development mean net. Fewer than 100 development events = underpowered (cannot pass L0); the four-gate result is still reported.
11. Book admission (batch 16 + batch 31), H1 only: daily mean net > 0 in development and validation; development floored daily t >= 1.0; daily mean without the five best days > 0 in each of the two; largest calendar-year share of summed daily net <= 40% development, <= 60% validation; correlation with the EOM-1 proxy < 0.3 (each window and development plus validation pooled, at least 250 common sessions); recent net per event > 0.
12. EOM-1 proxy: ustalpha.screen.reference.eom1_mtm(sample) daily net (long ZN over the last three marked sessions of each month); correlated with each arm's daily net ledger on common sessions.
13. Holm: two-sided normal p of each arm's development floored daily t, Holm-adjusted over the card's arms (H1 and its secondaries). H1 alone decides; secondaries are never admitted.
14. Event calendars: FOMC statements from configs/calendars/fomc_events.csv (scheduled and unscheduled; 'FOMC weeks' use scheduled statements, ISO week Monday-Sunday). 08:30 releases: the BLS file (employment, CPI, PPI, ECI, import prices) plus weekly jobless claims by rule (every Thursday, the Wednesday before when Thursday is New Year, Independence Day, Thanksgiving or Christmas). 10:00 releases: ISM manufacturing, ISM services and Conference Board confidence (configs/events/us_1000_rule_releases.csv). Other 08:30 or 10:00 releases (retail sales, GDP, durable goods, housing, Michigan sentiment, ...) are not held: a stated gap; OISHOCK-1 reports a release-spike diagnostic. Coupon auctions: every note and bond auction (TIPS included, FRN excluded) in configs/calendars/treasury_auctions_notes_bonds.csv.
15. NBTIME-1 net basis: for contract C and day t, every deliverable (ustalpha.data.basis.deliverable_basket, eligible on t) with a FedInvest END OF DAY price on t (the 15:30 snapshot), C's settlement on t, cash settlement t+1 Fedwire day, regular semiannual coupons (odd first coupons not modelled, as batch 19), income and financed exposure to C's last delivery day, act/360 at the overnight fixing dated on or before t (SOFR from 2018-04-02, EFFR before, as batch 19 ruling 7). CTD = largest implied repo; NB = (gross basis - carry) x 32, in 32nds.
16. NBTIME-1 timing: NB(t) is usable at d only if t < d, the END OF DAY price of t was released (eod_available_at) and t's settlement was known by d's 15:00. At d the 20 latest usable NB of the held contract C are taken; the latest must be d-1 or d-2 and the 20 must lie within the last 25 sessions; s = sign(MA5 - MA20); s = 0 no trade. CTD-switch day: the CTD of the latest NB differs from the CTD of the one before. FND-10 onwards: no entry from FND-10 through FND of the expiring contract.
17. NBTIME-1 tranches: each eligible session opens 1/5 unit, held 5 sessions (to the settlement of d+5), capped at FND-3; H1 direction -s, S1 +s; S2 = H1 summed over ZT, ZF, ZN, ZB.
18. ROLLPRES-1: for each root and roll (expiring C, deferred C'), SS = P_C - P_C'; dSS = SS(FND-5) - SS(FND-15), both from the 15:00 marks of both contracts (FND-15: the settlement spread when a mark is missing; FND-5: no mark, no event). Top quintile: dSS above the 80th percentile (numpy linear) of the root's previous 12 defined dSS; bottom: below the 20th. H1: top -> short C', bottom -> long C', at the FND-5 settlement, held 10 sessions; S1 the opposite; pooled ZT ZF ZN ZB UB. OI pace (report only): C' share of C + C' open interest for trade date FND-6 (known by FND-5 15:00) against the median of the previous 12 rolls.
19. OISHOCK-1: front-panel (rates_1m v2) bars of session d; window = bars starting 08:20-08:49 New York; V = window volume; r = close of the last window bar minus the last trade before 08:20 (close of the last bar starting before 08:20 in the session; else the 08:20 open), in points; trigger V >= 3 x median V of the previous 20 sessions and |r| >= 2 x sd(r) of the previous 60 sessions (ddof 1; all previous sessions, excluded days included). Excluded days: 08:30 or 10:00 release, FOMC statement, coupon auction, no 15:00 close. Confirmation: (P15 - P0) / (P1 - P0) >= 0.5 with P15 the 15:00 mark. Enter sign(r) at d's settlement of the held contract; H1 3 sessions, S1 1, S2 5; S3 = H1 on ZF, ZN, UB summed.
20. OIACC-1: aggregate OI(t) = sum of open interest of the root's outright contracts for trade date t received by the decision (t+1 15:00), valid only if those records cover at least 99% of all records for t. H(t), L(t) = high and low of the held contract's 1-minute bars starting 08:20-14:59 on t (contract held from d+1). Signal at d: dH(d), dH(d-1), dL(d), dL(d-1) > 0, d2H(d) = dH(d) - dH(d-1) > 0, d2L(d) > 0, dOI(d), dOI(d-1) > 0, d2OI(d) > 0 -> long; price mirror with the same OI conditions -> short. Entry at d+1's settlement, hold 3 sessions. S1: sign(settle(d) - settle(d-1)) of the held contract when dOI(d) > 0, 1 session, entry d+1. Exclusions for every arm: entry session within FND-15..FND+2 of any contract, or in an ISO week with a scheduled FOMC statement. S2 = H1 summed over ZT ZF ZN ZB UB.
21. XRUN8-1: held contract's own settlements (no splicing); P(t) = settlement for t < d and the 15:00 mark for d (ruling 6); SMA5(t) = mean P(t-4..t). Long trigger at d: P(t) > SMA5(t) for each of t = d-8..d-1 and P(d) < SMA5(d); short mirror (8 below, first above). Enter at d's settlement, hold 10 sessions, cap FND-3. S1 the opposite sign; S2 H1 on ZN alone. Diagnostic (report only): the same rule with d's settlement as the trigger price.
22. TDM10-1: trading day k = k-th session of the calendar month (ruling 3). Long the held contract from TD9's settlement to TD12's (3 sessions). H1 ZN; S1 ZB; S2 ZN without February, May, August and November.
23. Report-only diagnostics (never a verdict): long and short apart; entry one session later (H1); the one-tick stress; OISHOCK-1 days whose 08:30 bar volume is at least 5x the median of the 08:20-08:29 bars (an unheld release is likely) and the source's asymmetric hold (longs 5, shorts 1); ROLLPRES-1 OI pace; XRUN8-1 settlement trigger; NBTIME-1 net basis level checks.
