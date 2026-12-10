# ECBCLK-1 · build C (Claude, claude-r0-20261210)

Rule: batch_2026-12-10_b54_etfecb.md (ECBCLK-1) + round52 SCOUT_FOREIGN.md section 2. The build agent could not
write .md files; Claude wrote this summary from its final message. Rulings 1-10 and all numbers in
`results.json`.

**Verdict: no change.** No ECB cell was eligible in any test year 2013-2024 (best training t each year
1.46-2.18, below 2.5), so the 22-clock book equals CLOCKWF-1 (0.5792 / 1.0405, NW t 1.59 / 2.75, reproduced
exactly) and the ECB sub-book is zero.

- ECB clock: 134 scheduled events to 2024 (2013-07-04 dropped, no 15:00 mark); release minutes in New York
  07:45 x110, 08:15 x19, 08:45 x4, 09:15 x1 (DST-gap weeks handled); 85 of 134 share a day with a CLOCKWF-1 event.
- Descriptive only: W3/ZN gross per event -0.56 bp (2013-18, t -1.2) and -0.97 bp (2019-24, t -1.0).
- Placebos (ECB sub-book net 2019-24): frozen fake calendars 57.75th percentile (78.5% of runs hold nothing);
  shifted Thursdays +7 days 0.0, +14 days -8.24 bp.
- Gates: book Sharpe >= 1.0405 true (identical book); sub-book net > 0 false; above frozen p90 false.

Seal: latest input 2024-12-31; no 2025-2026 read (clock family).
