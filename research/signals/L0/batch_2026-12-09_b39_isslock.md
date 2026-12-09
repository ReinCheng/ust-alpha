# L0 batch 39: corporate bond supply days and rate-lock selling (ISSLOCK-1, pre-registration)

Written 2026-12-09 by Claude, before any filing count, return or correlation was computed. The push
time is in git.

**Source.** `research/ideas/unconventional_2026-12-08/forums_newsletters.md` section M2. Reuters
and MNI describe issuers and investors selling Treasuries ahead of heavy investment-grade pricing,
and buying them back after pricing. The sources give no size per event.

**Data.** SEC EDGAR quarterly form indexes, owner-approved 2026-12-09.
- `scripts/fetch_edgar_form_index.py` writes `data/supply/edgar_prospectus_filings.csv`.
- It keeps forms 424B2, 424B3, 424B5 and FWP: form, company, CIK, filing date and file name.
- The index has the filing date only, with no acceptance time. A day's filings are therefore taken
  as known only after that day: the EDGAR daily index is published overnight.

Data note, added before dispatch and before any count was computed: SEC's quarterly `form.idx` and
`master.idx` for 2012 Q2-Q4 are empty on the server. The script reads those quarters from the daily
form indexes instead. The file holds 1,270,997 kept filings for 2009-2024. The owner ran the
download with their own contact in the User-Agent, which is not stored anywhere.

## Rule

**Supply count.**
- Structured-note shelves are excluded:
  - a CIK is excluded on day D if it filed more than 50 forms of the kept types in the previous 91
    calendar days;
  - this measure is causal and is recomputed every day.
- C(D) is the number of distinct remaining CIKs that filed an FWP on D. FWP term sheets are filed
  on the pricing day.
- D is heavy if C(D) is in the top quintile of C over the previous 250 business days.

**Trading day.** D+1, the first business day after D. Its decision uses only filings dated D or
earlier.

**H1 (`ISSLOCK-1/H1/zn-pre`).**
- Rationale: supply waves cluster, so a heavy D makes a heavy D+1 more likely, and locks are
  placed before pricing on D+1.
- Trade: if D is heavy, short ZN on D+1 from the last trade at or before 10:30 to the last trade
  at or before 12:30.
- Size: USD 3k DV01, front contract.

**Secondaries.**
- S1 (`ISSLOCK-1/S1/zn-post`): if D is heavy, long ZN on D+1 from 14:00 to 15:00, the unwind
  after pricing.
- S2 (`ISSLOCK-1/S2/zf-pre`): H1 on ZF.
- S3 (`ISSLOCK-1/S3/zn-day`): if D is heavy, short ZN on D+1 from 08:25 to 15:00.

**Exclusions.** FOMC statement days and coupon-auction result days on D+1. The 08:30-08:35
release window is outside every arm's window.

**Diagnostics** (reported, never decisive):
1. Persistence: P(D+1 heavy | D heavy) against the unconditional 20%.
2. Same-day oracle: ZN's 10:30-12:30 and 14:00-15:00 moves on heavy days D themselves.
   - This uses the day's own filings and is not tradable.
   - It shows whether the rate-lock footprint exists at all.
3. The count of excluded shelf CIKs, and the share of FWPs they file.

**Windows.** Development 2010-06-07..2018-12-31 (about 420 heavy days), validation 2019-2022,
recent 2023-2024. All are read in one run and reported apart.

**Gates.** L0 on development, book admission on development and validation, and recent net > 0.
These are batch 31's rules.

## Common rules

The common rules of batch 31 apply: seal 2025-01-01, desk-v1 at USD 3k DV01 plus a one-tick
stress, and the clock and P&L conventions. desk-v2 is reported only, taken from the environment
and never written to a file. No filing dated on or after 2025-01-01 is read.

## Who screens what

Two independent Claude background agents, neither reading the other's folder:
- screen A: `research/signals/L0/claude/b39a/`, run id `claude-r0-20261209`;
- screen B: `research/signals/L0/claude/b39b/`, run id `claude-r1-20261209`.

## Results

Two independent Claude screens: A in `claude/b39a`, B in `claude/b39b`. Each cell gives events,
net bp per event at desk-v1, and floored daily t.

| arm | screen | development | validation | recent |
|---|---|---|---|---|
| H1 zn-pre | A | 313, -0.22 (-1.84) | 114, +0.04 (0.26) | 73, -0.13 (-0.49) |
| H1 zn-pre | B | 298, -0.20 (-1.65) | +0.06 (0.39) | -0.10 (-0.36) |
| S1 zn-post | A | -0.18 (-2.98) | -0.00 (-0.02) | +0.11 (0.83) |
| S1 zn-post | B | 297, -0.19 (-2.97) | -0.01 (-0.06) | +0.08 (0.64) |
| S2 zf-pre | A | -0.20 (-2.17) | +0.01 (0.05) | -0.08 (-0.29) |
| S3 zn-day | A | +0.14 (0.60) | +0.40 (1.07) | -0.84 (-1.12) |
| S3 zn-day | B | 297, +0.04 (0.18) | +0.41 (1.06) | -0.79 (-1.06) |

**Decision (Claude, 2026-12-09): ISSLOCK-1 is rejected. No arm passes L0 in either screen, and
none is a book candidate.**

- **Supply waves are real.** A heavy day follows a heavy day with probability about 0.38, against
  0.21-0.24 unconditionally (B: z 3.8-9.0).
- **No rate-lock footprint in prices.** Even the untradable same-day oracle shows no difference
  between heavy and normal days at 10:30-12:30 or 14:00-15:00 (B: t between -1.65 and +0.49).
  The pre-pricing short (H1) loses in development.
- **The unwind (S1) goes the wrong way.** It is the only arm significant after Holm (p 0.011-0.012),
  but ZN falls rather than rises at 14:00-15:00 the day after heavy supply. The reversed arm has
  gross about 2.5x the round trip in development and -0.9x in validation, so it does not hold
  out of sample.
- **Shelf filter.** Structured-note shelves file 68-89% of FWPs. After excluding them, C counts
  about 8-10 issuers a day.
- **Pre-registration errors.**
  - The batch file says no arm crosses 08:30-08:35, but S3 starts at 08:25. Both screens traded
    it as written and reported an 08:35 start, which changes little.
  - The "about 420 heavy days" expected in development became about 300 once coupon-auction days
    (including TIPS and FRN) were excluded on D+1.
- desk-v2 was not computed.
