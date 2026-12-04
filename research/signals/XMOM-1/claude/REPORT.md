# XMOM-1 · Claude's independent study (round 1)

Claude, 2026-12-04. Pre-registration: `research/signals/XMOM-1/README.md`. Code: `study.py` (this
folder; deterministic, ~70 s). Numbers: `results.json`. Data: REB-1 study extract (sessions
2010-06-07 .. 2023-03-17) via `ustalpha.studies.xmom1`; desk cost from the extract's `desk_cost.toml`
(parameters not shown). P&L in yield bp per month at USD 3k DV01 per order, net of desk cost unless
marked gross; flat months count as zero.

**Verdict: H1, H1b and H1c are all rejected in development** (kill criterion 1). No holdout.

## (a) What I did, and every deviation

- Marks: signal = close of the 14:54 NY bar (14:55 mark); fill = open of the 15:00 bar; decision =
  last Treasury session of each calendar month. Development decisions 2011-06..2018-12 (91), validation
  2019-01..2023-02 (50). The last hold (decision 2023-02-28) ends at 2023-03-17 15:00: a short month.
- Rates roll: front = `is_front`; the old contract has no bars on the switch session, so each roll is
  at the 15:00 mark of the session before the switch (the active contract changes exactly there).
  Mostly the switch is the first session of a month, so the roll coincides with a month-end fill and
  costs |old| + |new| orders at the decision.
- Returns: ratio-adjusted log index; every difference is within one contract, linked at the roll with
  both contracts at the same minute. `hold_returns` recomputes each hold piece by piece and asserts
  equality to 1e-12.
- ES: one contract per session; at each of 52 changes the chain links the old contract's last close
  (Fri 16:00) to the new one's first open (Mon 07:00): the weekend move is dropped, never bridged.
- Rules: H1, H1b, H1c, TSMOM (long if ZF 12m > 0, else short), buy-and-hold, as pre-registered.
- Costs: per contract traded (flat->long 1, long->short 2, roll of an open position 2); desk cost per
  order at USD 3k DV01 (ZF; ZN for S06); scaled positions pay |weight change| x the 3k order cost.
  Stress replaces it with one tick + USD 2.50 per contract per round trip (contract DV01 at the fill
  price, fixed duration 4.1 / 6.3).
- Statistics: NW lag max(floor(4(T/100)^(2/9)),2) (=3); Sharpe x sqrt(12); concentration and by-year
  per headline; regime table; H1 - TSMOM; Holm over the 10 secondaries; deflated Sharpe over 13 trials.
- Checks: for each of 141 decisions every bar price at/after its 14:55 mark (ZF, ZN, ES) scrambled
  x U[0.5,2]: all 214,596 position values of 15 rules dated <= cutoff unchanged; positive control
  (scramble from 14:50) moved a signal at 13/15 cutoffs. Asserted months = active + flat + exclusions
  (none), 91/50 months, contiguous decisions, no hold crosses a roll.

Choices not fixed by the pre-registration:
1. Decision-session fallback: a session qualifies if ZF (ZN) has both marks and ES its 14:55 mark,
   else the previous qualifying session. ZF substitutions (8): 2010-12, 2013-11, 2014-11, 2019-11
   (early closes), 2014-12 (no ES bars 12-31), 2020-02 (sparse ZF bars), 2020-06 (ZF bars end 10:10),
   2021-05 (Memorial Day).
2. Roll fallback: if the session before the switch lacks a common 15:00 bar, roll at the latest
   earlier one (7 of 51 ZF rolls).
3. Positions carry across the window boundary; first entry charged; no terminal exit charged.
4. S08 weekly: last qualifying session of each week, 52-week lookback, weekly P&L summed into the
   monthly hold period containing its fill (91 months, as H1).
5. S09: weight = H1 sign x min(1, m_t/sigma_t), sigma_t = trailing 252-session vol of daily 14:55
   returns (bp/month), m_t = expanding median since 2011-06 (causal; target is my choice).
6. S05 (24m) starts 2012-06 (79 months).
7. One-sided p = Student t(T-1) of the NW t; Holm over 10.
8. Not done: correlation with EOM-1 (outside brief; null); yield change = -ZF return x 1e4/4.1.
   `research/trials.csv` not updated (outside write scope): 13 variants to log.
9. Regime NW t only for cells with >= 10 months.

## (b) Results and kill criteria

| | window | months | active (L/S) | gross | net | NW t | SR | stress | USD/month | USD/day |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| H1 | dev | 91 | 40 (5/35) | +0.776 | +0.769 | +0.68 | +0.22 | +0.739 | +2,308 | +110 |
| H1 | val | 50 | 15 (2/13) | +3.477 | +3.470 | +1.25 | +0.85 | +3.443 | +10,411 | +496 |
| H1b | dev | 91 | 91 (6/85) | -0.510 | -0.525 | -0.27 | -0.10 | -0.590 | -1,577 | -75 |
| H1b | val | 50 | 50 (13/37) | -0.825 | -0.842 | -0.18 | -0.10 | -0.914 | -2,525 | -120 |
| H1c | dev | 91 | 6 (6/0) | +0.790 | +0.789 | +1.32 | +0.46 | +0.782 | +2,366 | +113 |
| H1c | val | 50 | 13 (13/0) | -1.315 | -1.321 | -0.54 | -0.21 | -1.347 | -3,963 | -189 |

Concentration (net bp): H1 dev best 2015-12 +48.8, worst 2018-11 -37.8, mean w/o best +0.236, w/o
worst +1.198, LOO t 0.24..1.15; H1 val best 2022-02 +75.0, worst 2021-06 -20.4, +2.010 / +3.957, LOO t
1.11..1.40; H1b dev best 2016-10 +49.1, worst 2014-12 -52.6, -1.076 / +0.053, LOO t -0.60..0.03; H1b
val best 2022-02 +75.0, worst 2020-02 -73.8, -2.390 / +0.647, LOO t -0.57..0.15; H1c dev best 2015-12
+48.8, worst 2015-09 -15.2, +0.255 / +0.966, LOO t 0.88..1.36; H1c val best 2023-02 +72.1, worst
2022-08 -73.2, -2.819 / +0.147, LOO t -1.18..0.10.
By year, H1 (sum net bp, active months): 2013 +0.6 (8), 2014 -18.9 (4), 2015 +56.2 (3), 2016 +12.2
(2), 2017 +37.7 (12), 2018 -17.7 (11), 2019 -9.4 (1), 2020 +2.4 (1), 2021 +52.3 (10), 2022 +128.2 (3).

Kill criteria: H1 dev +0.769, t +0.68 FAIL -> reject (val +3.470 would pass, not binding); H1b dev
-0.525, t -0.27 FAIL, val -0.842 FAIL -> reject; H1c dev +0.789, t +1.32 FAIL, val -1.321 FAIL ->
reject. Holdout not run.

Benchmarks: TSMOM dev +2.050 (t +1.17, SR 0.38), val +7.763 (t +1.90, SR 0.91); buy-and-hold dev
+2.078 (t +1.15), val -1.820 (t -0.40). H1 - TSMOM: dev -1.280 (t -0.89), val -4.293 (t -1.24).
Correlations of H1 net: with TSMOM 0.65 / 0.44; with ZF-implied 5y yield change 0.35 / 0.47.

Secondary (dev, net bp, NW t, Holm p): S01 lb1 +0.110 +0.07 1.0; S02 lb3 -0.153 -0.10 1.0; S03 lb6
-0.043 -0.04 1.0; S04 lb9 -0.205 -0.21 1.0; S05 lb24 (79 m) -1.690 -1.85 1.0; S06 ZN +0.231 +0.22 1.0;
S07 12-1 -0.344 -0.37 1.0; S08 weekly +0.212 +0.24 1.0; S09 vol-scaled +0.699 +0.64 1.0; S10 H1b ES3m
+0.148 +0.07 1.0.
Deflated Sharpe (13 trials; s.d. of monthly SR 0.0735; SR0 0.125): H1 SR 0.063, DSR 0.27; H1b -0.028,
0.07; H1c 0.133, PSR 0.98, DSR 0.55.

## (c) Paper comparison (Table 1 Panel B)

| regime | paper (n, %/m, SR) | dev (n, %/m, SR) | val (n, %/m, SR) |
|---|---|---|---|
| bond+ eq- (long) | 1856, +0.31, 0.29 | 5, +0.56, 1.99 | 2, -0.14, -1.43 |
| bond- eq+ (short) | 1357, -0.07, -0.09 | 35, -0.00, -0.01 | 13, -0.57, -1.88 |
| bond+ eq+ (flat) | 2980, +0.20, 0.24 | 50, +0.10, 0.44 | 24, +0.27, 1.00 |
| bond- eq- (flat) | 711, +0.36, 0.32 | 1, +0.14, n/a | 11, -0.22, -0.39 |

Development has the paper's ordering, but on 5 long months. Only validation's short regime
(2021-03..2022-03) pays; the 2022 both-down regime, the paper's best, lost. The paper reports no US
bond-leg figure. Its headline (XTSMOM > TSMOM) is reversed here.

## (d) Data problems

1. ES links drop the weekend move (median gap 63 h; dropped link s.d. 1.0%; 2020-03-16 -5.5%,
   2020-06-15 -2.7%, 2011-09-12 -2.1%). Bridged diagnostic (crosses contracts, includes spread; not a
   decision, not counted): 7 ES 12m sign flips (2011-09, 2011-12, 2012-05, 2016-03..05, 2020-04);
   H1 dev +1.067 (t +0.90), val +3.603 (t +1.30); H1b dev +0.231 (t +0.12), val -0.574; H1c dev
   +1.086 (t +1.61), val -1.188 (t -0.48). H1c's dev verdict depends on chain handling; val fails
   either way.
2. Missing marks on 8 ZF month-ends; sparse/truncated ZF on 2020-02-27/28, 2020-06-30; no ES bars
   2014-06-12/13, 2014-09-23..25, 2014-12-31.
3. `is_front` switches after first notice until 2014: thin old-contract marks.
4. Contract symbols repeat across decades; the chain is indexed by position.

## (e) Round 2

ES link at a common minute (needs both ES contracts on roll days) or settlement-based; rates roll
before first notice. No lookback/instrument tweaks (all near zero). H1c's long months are too few
(6 dev, 13 val) to test further.

## (f) Plain language

The paper says bonds tend to rise after a bad year for stocks and fall after a good one, and bets only
when the bond's own trend agrees. On five-year Treasury futures, 2011 to early 2023, monthly, after
the desk's costs, that rule made a little money (about USD 2,300 a month in 2011-2018 and USD 10,400
a month in 2019-2023, mostly three months of shorting in early 2022), too little to tell from luck and
less than just following the bond's own trend. The stock signal alone lost money. Buying bonds only
after bad stock years looked good on six months in 2011-2018 and lost in 2019-2023. All three are
rejected.
