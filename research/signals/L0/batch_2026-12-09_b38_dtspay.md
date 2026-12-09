# L0 batch 38: withheld-tax deposits as a payroll nowcast (DTSPAY-1, pre-registration)

Written 2026-12-09 by Claude, before any return or correlation of this signal was computed. The push
time is in git.

The idea comes from the forums and newsletters scout,
`research/ideas/unconventional_2026-12-08/forums_newsletters.md` section M1. That note says
withheld-tax deposits in the Daily Treasury Statement track payroll growth. The rule below is
ours; the source gives none.

The owner approved the data download on 2026-12-09:
- `data/macro/dts_federal_tax_deposits.csv`, DTS table IV, 2005-10-03..2023-02-13, line
  "Withheld Income and Employment Taxes";
- `data/macro/dts_deposits_withdrawals.csv`, DTS table II, line "Taxes - Withheld Individual/FICA",
  from 2023-02-14.

`scripts/fetch_fed_treasury_free.py taxdep` fetches the table IV file.

## Rule

**Series.**
- W(d) is the daily withheld deposit in USD millions.
  - Table IV gives it up to 2023-02-13 and table II from 2023-02-14.
  - The two are treated as one series. A level check before registration found monthly totals of
    the same order on both sides of the splice; no correlation or return was computed.
- Publication: the statement for day d appears at about 16:00 New York on business day d+1.
- At 15:00 on business day P-1 (P is the payroll release day), the latest statement in hand is
  for business day P-3.

**Signal.**
- N is the sum of W over the 20 business days ending P-3.
- Y is the matching sum over the 20 business days ending on the last business day on or before
  (P-3 minus 364 calendar days).
- G = N / Y - 1 is the year-over-year growth of withheld deposits.
- S = G minus the mean of G over the previous 12 payroll releases. A rising S means withholding
  is growing faster than its recent trend, which reads as a stronger labour market.

**Payroll releases.** `configs/events/us_bls_0830_2009_2026.csv`, event `empsit`.

**Information test (diagnostic and part of the pass rule).**
- Correlate S with ZN's move from the last trade at or before 08:29:59 to the last trade at or
  before 08:35:00 on day P, in bp of yield.
- The expected sign is positive in yield, meaning strong withholding goes with a weaker ZN price.
- Report the correlation, a t with an HC standard error, and the same for ZF.

**H1 (`DTSPAY-1/H1/zn-0835`).**
- Rank S against the previous 36 releases.
- In the top tercile, short ZN; in the bottom tercile, go long; in the middle, stay flat.
- Enter at the last trade at or before 15:00 on P-1. Exit at the last trade at or before 08:35
  on P.
- Size is USD 3k DV01, front contract, never across a roll.

**Secondaries.**
- S1 (`DTSPAY-1/S1/zn-1500`): exit at 15:00 on P.
- S2 (`DTSPAY-1/S2/zf-0835`): H1 on ZF.
- S3 (`DTSPAY-1/S3/zn-sign`): trade sign(S) at every release, with no tercile filter.

**Windows.**
- Development is releases 2010-06-07..2018-12-31, about 102 releases. The first 36 months are
  needed to rank S, so H1 trades from 2011, about 65 trades.
- Validation is 2019-2022 and recent is 2023-2024.
- Everything is read in one run and reported apart.

**Reported cuts, which do not change the decision:**
- 2020-03..2021-12, covering the pandemic and the payroll-tax deferral;
- 2018, the year the withholding tables changed;
- the recent window without releases whose 364-day comparison straddles the 2023-02-14 splice.

**Pass rule.** H1 is underpowered by construction (fewer than 100 trades), so it is decided as
follows. DTSPAY-1 moves to an L1 study only if all of these hold:
1. The information-test correlation has the expected sign with HC t >= 2.0 in development, and the
   same sign in validation and in recent.
2. H1 net > 0 at desk-v1 in development, validation and recent.
3. H1 gross is at least 3x the round trip in development.

Otherwise it is rejected. It is a book candidate only through an L1 study.

## Common rules

The common rules of batch 31 apply: seal 2025-01-01, desk-v1 at USD 3k DV01 plus a one-tick
stress, clock and P&L conventions, and no reads on or after 2025-01-01. desk-v2 is reported only,
taken from the environment and never written to a file.

## Who screens what

Two independent Claude background agents, neither reading the other's folder:
- screen A: `research/signals/L0/claude/b38a/`, run id `claude-r0-20261209`;
- screen B: `research/signals/L0/claude/b38b/`, run id `claude-r1-20261209`.

## Results

Two independent Claude screens: A in `claude/b38a`, B in `claude/b38b`. Each cell gives events,
net bp per event at desk-v1, and floored daily t.

| arm | screen | development | validation | recent |
|---|---|---|---|---|
| H1 zn-0835 | A | 42, -0.01 (-0.02) | 38, -0.99 (-1.15) | 14, +1.42 (0.55) |
| H1 zn-0835 | B | 40, +0.02 (0.03) | 33, -1.51 (-1.57) | 14, +1.42 (0.55) |
| S1 zn-1500 | A | 41, +0.99 (1.18) | 37, -0.66 (-0.62) | 14, +3.46 (1.11) |
| S3 zn-sign | A | 94, -0.11 (-0.18) | 48, -0.87 (-1.11) | 24, +0.46 (0.23) |

Information test: the correlation of S with the ZN yield move from 08:29:59 to 08:35, identical
in both screens.

| window | correlation | t |
|---|---|---|
| development | -0.04 to -0.05 | -0.50 |
| validation | -0.43 | -3.41 |
| recent | +0.07 | 0.37 |

ZF gives the same picture.

**Decision (Claude, 2026-12-09): DTSPAY-1 is rejected. All three items of the pass rule fail in
both screens.**

- Withholding growth does not anticipate the payroll reaction in development.
- In validation it points the wrong way, significantly. The pandemic months carry most of that
  (2020-03..2021-12 correlation -0.60).
- H1 gross is 0.8-1.4x the round trip.
- **Pre-registration error.** The payroll calendar starts on 2009-12-04, so the 36-release rank
  first exists on 2013-12-06. H1 therefore has about 40 development trades, not the "about 65
  from 2011" the batch file stated. Both screens followed the rule text. B ranked on the history
  available (12-36 releases) as a labelled diagnostic: 56 trades, +0.08 bp. The verdict does not
  change.
- **Seal note (screen A).** While inspecting the file format, screen A printed one descriptive
  statistic of the table II withheld column over rows that included 2025-2026 deposit levels. It
  computed no return or correlation on them. This is disclosed in A's REPORT ruling 0. B filtered
  the rows before loading.
