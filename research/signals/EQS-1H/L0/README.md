# EQS-1H · EQS-1's frozen rule on 1990-2008 (GSW curve): L0 pre-registration

Written by Claude on 2026-12-06, before any S&P 500 price, curve value, EFFR or CPI level of
1989-2009 was read for this question. What was looked at before writing: the header and coverage
notes of `data/curves/feds200628.csv` (`research/data_reports/gsw_curve.md`; no value), the first
dates of `data/macro/effr.csv` (starts 2000-07-03) and `data/macro/core_cpi.csv` (starts 1957-01),
the FOMC calendars in `configs/calendars/` (they start in 2010), the Federal Reserve's tables of
target changes (dates and sizes only: they are the inputs of gate G2, and they are public history the
author knows anyway) and the layout of its historical FOMC pages (meeting names and document links).
Changes after this point go under "Amendments" with a date and a reason; the original text stays.

Asked for by the Fable review (`research/audit/fable_review_2026-12-05/EQS-1.md`, section 4, "The
study worth adding") and by EQS-1's Amendment 2, item 4.

Level **L0** (`PROCESS.md` section 1): literature and public data only, no futures data, no window of
EQS-1's futures sample. It ends in this folder's `REPORT.md` and a recommendation to the EQS-1
record; it does not change EQS-1's verdict by itself.

```
name / family:  EQS-1H / stir.equity_conditioned_easing_error (EQS-1's family)
rule:           EQS-1 H1 as frozen (research/signals/EQS-1/README.md, definitions 1-13, Amendments 1-2),
                with the STIR contract replaced by a futures-like forward rate on the GSW curve
question:       on 1990-2008, did the months after an equity fall earn more on a long position in the
                forward rate about a year out than the same exposure placed on the other months?
primary:        the timing contrast of EQS-1 Amendment 2 (H1 ledger minus matched exposure on
                non-trigger months), plus the H1 ledger itself
decisions:      month ends 1990-01 .. 2008-12 (228); book months 1990-02 .. 2009-03
```

**What this is and is not.** Schmeling, Schrimpf and Steffensen (JFE 2022; EQS-1 README,
"Literature") found the effect on fed funds futures from 1990:11 and OIS from 2001:12. This sample
is inside theirs. A positive result is a **replication of the published effect on our exact rule and
instrument proxy**, not a discovery; a null or negative result is informative, because the
literature says it should be there. What it adds that EQS-1's futures sample cannot: about eight
times as many decisions with the policy rate above 1% and a normal curve (the regime the rule would
trade in), and the first test of gate G2 on months its author did not use to write it.

**Sign, stated once.** Prices are futures-like: P = 100 − F with F the forward rate in percent. A long
gains when F falls. All P&L in **bp of rate × units**; 1 unit = USD 3k DV01; USD = 3,000 × bp.

## 1. Definitions (EQS-1's numbering in brackets)

1. **Equity sessions and marks** [1]. G = the sessions with a daily close of the S&P 500 price index
   (Yahoo Finance `^GSPC`, field `Close`, via the held `yfinance` package; `data_note.md` gives the
   URL, download time and file hash). The mark is the 16:00 New York close. ES is replaced by the
   index: no futures, no rolls.
2. **Daily return** [2]. ret_j = C_j / C_{j−1} − 1 for consecutive G sessions.
3. **Decision session** [3]. d_m = the last G session of calendar month m. Decisions m = 1990-01 ..
   2008-12; marks are needed from d_{1989-12} to d_{2009-03}.
4. **Signal** [4]. r_m = Π (1 + ret_j) − 1 over G sessions d_{m−1} < j ≤ d_m, **excluding** the
   returns of two sessions per FOMC event: T* = the first G session on or after the event day, and
   the G session before T*. FOMC events (EQS-1 uses statements; there were none before February
   1994, so this list replaces `fomc_events.csv`), from the Federal Reserve's historical pages
   (`https://www.federalreserve.gov/monetarypolicy/fomchistorical<YYYY>.htm`, 1989-2009) and its
   target-change tables (`https://www.federalreserve.gov/monetarypolicy/openmarket.htm` and
   `.../openmarket_archive.htm`):
   - **from the meeting of 3-4 February 1994 on:** the last day of every scheduled meeting (headings
     "... Meeting - YYYY"); the date of every statement released after an unscheduled conference
     call (the date in the statement's link on the historical page); every target change in the
     Fed's table not dated on a scheduled meeting's last day.
   - **before it:** the market learned a decision from the Desk's operations, usually the next
     morning. The event day of a scheduled meeting is the first G session **after** its last day;
     each target change in the Fed's table that is not on a scheduled meeting's last day is an
     event on its own date. (This is the convention reported for Pan and Peng's pre-FOMC drift
     paper in `research/lit/next_leads_papers_2026-12-01.md`, footnote 12 there, which points to
     Kuttner (2001) for unscheduled moves; both are unverified by hand here.)
   - The event list is written to `results.json` so it can be checked.
5. **Gates at d_m** [5], unchanged.
   - **G1 (routing).** e_m = the last daily effective federal funds rate dated strictly before d_m.
     Source: FRED `DFF` (daily, seven days a week; `effr.csv` starts only in 2000-07). On 2000-07 ..
     2008-12 the script checks DFF against `data/macro/effr.csv` on common business days and
     reports the largest gap. e_m ≥ 1.00: four quarters out; e_m < 1.00: eight quarters out.
   - **G2 (off when fighting inflation).** π_k = 100 × (I_k / I_{k−12} − 1) of core CPI
     (`data/macro/core_cpi.csv`, FRED CPILFESL, latest vintage), k = the latest reference month on
     or before m − 2 with a value. G2 is off when π_k > 3.0 and (π_k > π_{k−6} or a target increase
     with an effective date in [d_m − 183 days, d_m]). Increases come from FRED `DFEDTAR` (the
     target, 1982-09 .. 2008-12-15; a day on which it rises is an increase), which covers 1989; on
     1990 .. 2008 the script asserts that its increase dates equal the Fed table's.
6. **Tranche** [6]. If G2 is on and r_m < 0: weight q_m = min(−r_m / 0.10, 1) / 3 units; otherwise
   zero.
7. **Instrument proxy** [7, 8] (replaces the GE/SR3 contract and its marks). For decision m the
   "contract" is the IMM month N of EQS-1's map: the one March, June, September or December month in
   {m+9, m+10, m+11} (e_m ≥ 1.00) or {m+21, m+22, m+23} (e_m < 1.00). Its reference period runs from
   S = the third Wednesday of N to E = the third Wednesday of N + 3. On a curve dated t:
   F(t) = [y(E − t) · (E − t) − y(S − t) · (S − t)] / (E − S), with y(u) the GSW Svensson zero yield
   (continuously compounded percent, `ustalpha.data.gsw.zero_yield`) and times in years (days /
   365.25). F is the continuously compounded forward rate for that fixed calendar quarter. S and E
   do not move during the hold, so the position ages like a futures contract and earns roll-down,
   as GE did. No futures convexity, no LIBOR-OIS basis, no credit: it is a Treasury forward.
   - **Curve mark** at a session s: the GSW row with the latest date ≤ s that has all six
     parameters (BETA0-BETA3, TAU1, TAU2); a row dated before s is listed. GSW is fitted to
     end-of-day Treasury prices (about 15:00-15:30 in the cash market), so the S&P 16:00 close ends
     after the curve mark: diagnostic 8 removes that hour.
   - The curve is read only for dates ≤ 2009-03-31 (the last exit); the script stops parsing at
     the first later row.
8. **P&L** [9]. Tranche gross g = q × 100 × (F(d_m) − F(d_{m+3})) bp × units; exit three months later.
9. **Cost** [10]. EQS-1's figure of record (Amendment 2, item 2): one deferred-Eurodollar tick
   (0.005) plus USD 2.50 per contract a round trip, c = 0.5 + 0.1 = **0.6 bp per unit of weight**,
   booked in the tranche's first book month. Stress: 1.5 ticks, 0.85 bp. Neither depends on the
   proxy; they price the trade as if it were done in GE.
10. **Book** [11, 12]. For calendar month k the open tranches are those entered at d_m with
    m < k ≤ m + 3; B_k = Σ_open q_m × 100 × (F_m(d_{k−1}) − F_m(d_k)) − costs booked in k. A window's
    book uses only its own decisions and runs from its first decision month + 1 to its last + 3,
    zeros included. Exposure x_k = Σ_open q_m; per unit-month = Σ net / Σ x.

## 2. Windows (by decision month)

| window | decisions | book months | role |
|---|---|---|---|
| **full** 1990-01 .. 2008-12 | 228 | 231 (1990-02 .. 2009-03) | **decides** |
| first half 1990-01 .. 1999-12 | 120 | 123 | reported |
| second half 2000-01 .. 2008-12 | 108 | 111 | reported |

The halves' books overlap in 2000-01 .. 2000-03 (exits of 1999 decisions, entries of 2000 ones); each
is built only from its own decisions.

**Prior exposure, stated in full.** No study in this repository has read S&P 500 prices before 2010
or conditioned any rate on them. SEAS-3's L0 read the same GSW file for 1972-2009 (a 10-year zero,
calendar months; not this question or footprint). EQS-1's studies and the Fable review read the
futures sample 2010-07 .. 2022-09 in detail; the Fable review's section 3 findings (first-month
effect, no dose-response, roll-down share) were seen before this registration and enter only as
reported lines below, never as rules. The author knows the public policy history of 1990-2008 (the
1990-92 easing, the 1994 hikes, the 1998 cuts, the 2001 and 2007-08 easing cycles), as did the
literature. This study's windows are not in `configs/holdouts.toml`: it is L0 on data outside every
declared window of the family.

## 3. Primary statistic and pass rule (fixed now)

**Timing contrast** (EQS-1 Amendment 2, item 1). Within a window, split the G2-on decisions into two
cells by routing (e_m ≥ 1.00, e_m < 1.00). In cell c let W_c = Σ q_m over H1's tranches and N_c the
number of G2-on decisions with no tranche (r_m ≥ 0). The **matched benchmark** places a tranche of
weight W_c / N_c at each of those N_c decisions: same contract map, three-month hold, same cost per
unit of weight. The contrast book is C_k = B_k(H1) − B_k(benchmark), month by month over the
window's book months. Both legs hold the same total weight in each cell, so the contrast measures
timing only. (The benchmark uses the window's total weight, so it is a yardstick, not a tradable
rule.)

Reported for it: mean per book month (bp, USD), sd, **NW t** with lag max(floor(4 (T/100)^(2/9)), 2)
(EQS-1's rule), plain t, and a permutation p: H1's weights (zeros included) are re-assigned at random
among the G2-on decisions of their own cell 20,000 times (seed 20261206); p = (1 + #{draws whose H1
book mean net ≥ the observed}) / 20,001. The permutation p is reported, not a gate.

**Pass rule, full window, `tick-v1` figure of record (0.6 bp a unit of weight):**

- **PASS (supports EQS-1):** timing contrast mean > 0 **and** its NW t ≥ 1.5 **and** H1 book mean
  net > 0.
- **FAIL, against:** timing contrast mean ≤ 0. Recommendation to the EQS-1 record: close the
  family at the three-month horizon (the Fable review's condition to move to PASS-the-idea).
- **FAIL, unsupported:** any other case (contrast > 0 with NW t < 1.5, or H1 ≤ 0). EQS-1 stays at
  `watch`, nothing is promoted on this evidence.

The halves are reported beside, not gated. A pass with one half ≤ 0 is reported as a pass resting
on one half.

## 4. Reported beside it (not gates; each on the full window and both halves where it applies)

1. **H1 book**: decisions by outcome (tranche, zero because r ≥ 0, zero because G2 off), tranches by
   routing, mean q; mean gross, cost, net per book month (bp and USD), sd, NW t, plain t, annual
   Sharpe, hit rate of non-zero months, worst month, maximum drawdown; per unit-month; best tranche
   and the mean without it; leave-one-year-out range of the contrast NW t (by decision year); the
   `tick-1.5` stress.
2. **Cells**: the contrast and H1 for e ≥ 1.00 (the use regime) and e < 1.00 separately.
3. **Benchmark (b)**, unconditional long: q = 1/3 at every G2-on decision, same contracts, hold and
   cost; per book month and per unit-month beside H1's (EQS-1 kill 2, here reported only).
4. **S3, one-month hold** (EQS-1 secondary 3, the single secondary here): weight
   min(−r_m / 0.10, 1), exit at d_{m+1}; its own timing contrast built the same way (one-month hold
   for both legs) with NW t and permutation p.
5. **G2 audit** (first test of G2 on data unseen by its author): H1 without G2. For down months with
   G2 off: number of tranches and mean three-month gross per unit of weight, beside the G2-on down
   months; and the contrast of the no-G2 rule (cells by G2 state and routing).
6. **Hold profile**: gross per unit of weight in months 1, 2 and 3 of the hold, H1 tranches against
   the matched benchmark's tranches.
7. **Dose**: H1 tranches split into thirds of r_m; mean full-unit three-month change
   100 × (F(d_m) − F(d_{m+3})) per third.
8. **Latency**: r_m ending at the G session before d_m (the S&P close is an hour after the curve's
   mark); entry and exit unchanged. H1 and contrast.
9. **The paper's signal** (EQS-1 secondary 6): r_m the full calendar-month return, no FOMC exclusion.
   H1 and contrast.
10. **Constant-maturity proxy**: the change in the 1.25-year zero yield (2.25-year when routed) read
    at the same maturity at entry and exit: no ageing, no roll-down, no sub-one-year fitted points.
    H1 and contrast.
11. **Roll-down**: per tranche, q × 100 × (F_{S,E}(d_m) − F_{S−3m,E−3m}(d_m)), the gain if the curve
    did not move; H1 net minus roll-down per book month.
12. **Data checks**: Svensson yields against published SVENY01 and SVENY02 at the marks; marks taken
    from an earlier curve date (listed); DFF against `effr.csv`; DFEDTAR against the Fed table;
    months with 0 ≤ r_m < 0.30% (an index-versus-futures carry of about 0.1-0.3% a month could flip
    their sign; count only).

## 5. Power, written down now (own rough figures)

- About 37% of months fall and G2 is off in perhaps 15-25 months (1990-91, when core CPI was near 5%
  and rising; possibly early 1995), so about 75-80 tranches, nearly all at e ≥ 1.00 (routing applies
  only when EFFR is below 1.00%: some of 2003-07 .. 2004-06 and 2008-12).
- The one-year forward moved about 25-30 bp a month in 1990-2008 (memory, not the file). With EQS-1's
  exposure formula (book sd ≈ 0.17 × monthly noise), the H1 book sd is about 4.5-5 bp and the contrast
  about the same. With T = 231 and NW inflation 1.15, the contrast needed for NW t 1.5 is about
  1.5 × 1.15 × 5 / √231 ≈ **0.55 bp a book month** (USD 1.7k).
- EQS-1's development slope (2.6-3.1 bp per 1% fall within three months) gives a timing contrast of
  roughly 0.5-0.7 bp a month here, so power is about one half; more if the effect scales with rate
  volatility, as expectation errors should. A contrast ≤ 0 has about a 5-10% chance if the
  development effect is real at that size and about 50% if there is none.
- SSS's own sample makes a positive sign likely if their result holds for a three-month
  mark-to-market revision of the forward a year out. Their 12-month OIS slope is 3.45 bp per 1% fall
  held to maturity; this rule needs a large part of it inside three months.

## 6. Doubts written down now

- **Proxy.** A Treasury forward from a fitted off-the-run curve, not a traded STIR contract: no
  convexity, no LIBOR-OIS or bill-OIS basis, no flight-to-quality bid in bills (excluded from the
  fit). At exit the reference period starts 6-9 months out, below the shortest published GSW
  maturity (one year): that end of the curve is pinned by short coupon securities. Diagnostic 10
  avoids it.
- **Equity index versus futures.** The S&P 500 price index ignores dividends and financing; ES's
  return differs by about (rate − dividend yield)/12, 0.1-0.3% a month here. Diagnostic 12 counts
  the months where that could flip the sign.
- **Pre-1994 FOMC dating** is a convention (definition 4).
- **Latest-vintage CPI** for G2, as in EQS-1.
- **Not blind.** Section 2: the literature covers this period, and the author knows its history.

## 7. Files

- `eqs1h_l0.py`: `fetch` downloads the public inputs into `data/eqs1h/` of the main checkout
  (local, never committed) with a manifest of URLs, UTC times and SHA-256; `run` computes
  everything above from those files and the GSW curve and writes `results.json` here.
- `data_note.md`: the sources, series, download time and hashes (description only).
- `REPORT.md`: the results read against section 3, written after the run.

Run: `uv run --locked python research/signals/EQS-1H/L0/eqs1h_l0.py fetch` then `... run`
(`--data-root` defaults to the configured `DATA_DIR`).

## Amendments

### Amendment 1 (2026-12-06, at the first run, before any statistic was printed or read)

The first run stopped with an error inside the leave-one-year-out line (section 4, item 1): with one
decision year removed, a routing cell (EFFR < 1.00%, a few months in 2003-2004 and 2008) had H1
tranches but no non-trigger month, so section 3's matched benchmark W_c / N_c was undefined (N_c = 0).
Section 3 did not say what to do then. Rule added: **a cell with H1 weight and no non-trigger month
has no benchmark; its tranches are left out of the contrast (both legs), and their number is
reported.** The H1 book is unchanged. The rule applies wherever the case arises; the script reports
the count per line. Nothing else changes.

### Amendment 2 (2026-12-06, after the run; a count corrected, no rule change)

Section 2's book-month counts were mis-added: decisions 1990-01 .. 2008-12 give book months
1990-02 .. 2009-03, which is **230** months, not 231; the halves have **122** (1990-02 .. 2000-03) and
**110** (2000-02 .. 2009-03), not 123 and 111. The dates in the table were right and the script
uses the dates. The power arithmetic in section 5 is unaffected at the precision given.
