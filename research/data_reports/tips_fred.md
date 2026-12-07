# TIPS real yields and breakevens from FRED

Built 2026-12-06 by `scripts/fetch_fred_tips.py`. Read it with
`ustalpha.data.funding.tips_breakevens()`.

## Source

The series come from FRED's public CSV endpoint `https://fred.stlouisfed.org/graph/fredgraph.csv?id=<ID>`
(no key), one request per series, full history, latest vintage:

| FRED id | what | source per FRED | first | last | values |
|---|---|---|---|---|---:|
| DFII5 | 5-year TIPS constant-maturity yield | Board of Governors, H.15 (TIPS yields from the US Treasury) | 2003-01-02 | 2026-12-03 | 5,984 |
| DFII7 | 7-year | H.15 | 2003-01-02 | 2026-12-03 | 5,984 |
| DFII10 | 10-year | H.15 | 2003-01-02 | 2026-12-03 | 5,984 |
| DFII20 | 20-year | H.15 | 2004-07-27 | 2026-12-03 | 5,593 |
| DFII30 | 30-year | H.15 | 2010-02-22 | 2026-12-03 | 4,199 |
| T5YIE | 5-year breakeven | St. Louis Fed, from H.15 nominal and TIPS CMT | 2003-01-02 | 2026-12-04 | 5,985 |
| T10YIE | 10-year breakeven | St. Louis Fed, "derived from" DGS10 and DFII10 | 2003-01-02 | 2026-12-04 | 5,985 |
| T5YIFR | 5-year, 5-year forward breakeven | St. Louis Fed, from the 5- and 10-year breakevens | 2003-01-02 | 2026-12-04 | 5,985 |

All values are percent per year.
[DFII10](https://fred.stlouisfed.org/series/DFII10) ·
[T10YIE](https://fred.stlouisfed.org/series/T10YIE) ·
[T5YIFR](https://fred.stlouisfed.org/series/T5YIFR). The 30-year TIPS was not issued from 2001
to 2010, so DFII30 starts 2010-02-22. FRED's terms for these series were not checked. The H.15
inputs are Federal Reserve and Treasury publications.

## Files

Raw files are `data/raw/fred/<ID>.csv` (as delivered) with `manifest.jsonl`. The clean table is
`data/macro/tips_fred/year=YYYY/`. It is new, beside the existing `data/macro/*.csv`, which are
untouched. It has one row per date (5,985 rows, 2003-01-02 to 2026-12-04) with the columns
`dfii5_pct`, `dfii7_pct`, `dfii10_pct`, `dfii20_pct`, `dfii30_pct`, `t5yie_pct`, `t10yie_pct`,
`t5yifr_pct` and `available_at`. FRED's "." (no value) is dropped, so a column is NaN on dates
when only other series have values.

## Release timing

The H.15 "is posted daily Monday through Friday at 4:15pm" with the previous business day's
values: the release of 2026-12-04 shows columns through 2026-12-03
([H.15](https://www.federalreserve.gov/releases/h15/), checked 2026-12-06). `available_at` is the
**next federal business day at 16:15 New York**, for all eight series. This is conservative for
the breakevens. On Sunday 2026-12-06, FRED already had T5YIE, T10YIE and T5YIFR for 2026-12-04,
while the H.15 TIPS yields stopped at 2026-12-03. So the St. Louis Fed computes breakevens from
Treasury's same-day yield curves before the H.15 posts, and they are usually public on the
evening of the date itself. The exact posting time was not measured, so the H.15 rule is kept.
Values are the latest vintage; H.15 TIPS yields are rarely revised, but ALFRED vintages were not
checked.

## Checks run (2026-12-06)

| check | result |
|---|---|
| duplicate dates | 0 |
| gaps longer than 4 calendar days | none |
| T5YIFR against FRED's formula from T5YIE and T10YIE, `((1+b10)^10/(1+b5)^5)^(1/5) − 1` | median difference 0.03 bp, 99th percentile 0.36 bp, maximum 0.49 bp (rounding of the published breakevens) |
| ranges | DFII10 −1.19% to 3.15%; T5YIE −2.24% (2008-11) to 3.59%; T10YIE 0.04% to 3.02% |
