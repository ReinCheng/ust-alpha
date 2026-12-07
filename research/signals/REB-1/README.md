# REB-1 · Front-running 60/40 rebalancing in Treasury futures: pre-registration

Written by Claude on 2026-12-03, before any rebalancing signal or return conditioned on it was
computed by this project. Changes after this point go under "Amendments" with a date and a reason;
the original text stays.

Category: Calendar and flows › Rebalancing (book C: one day).

```
name / family / version: REB-1 / flows.balanced_rebalancing / v1
lineage:        Harvey, Mazzoleni and Melone, "The Unintended Consequences of Rebalancing", NBER
                Working Paper 33554 (March 2025, revised January 2026),
                https://doi.org/10.3386/w33554 (sections 2.2 and 5, Tables 1 and 7, Appendix A;
                read 2026-12-03); Grok's check of the paper (research/lit/gemini_app/
                verified_leads_2026-12-01.md, item 2); Gemini Deep Research #4 and #12.
mechanism:      Balanced funds, pensions and target-date funds hold roughly 60/40 stock/bond
                mixes and rebalance when weights drift past a band (Threshold) or at month end
                (Calendar). After stocks beat bonds they must sell stocks and buy bonds, and the
                trades are predictable from public returns. The paper: a one-s.d. Threshold or
                Calendar signal moves the next day's S&P 500 minus 10-year note futures return by
                about 20 bp (t about 4), 1997-09-10 to 2023-03-17; a long-short book has Sharpe
                1.08. For a Treasury desk the question is the bond leg: does ZN rise the day after
                equities have outperformed, enough to pay the cost of trading it daily?
question:       Does the rebalancing signal, built only from ES and ZN prices up to the decision,
                predict the next day's ZN return out of sample (2023-2026, after the paper's
                sample) at the desk's cost?
target:         H1 (decides the status): ZN position sign(w_t), held from 15:00 to the next
                session's 15:00. Yield bp and USD at USD 3k DV01 per order.
inputs+latency: ES and ZN 1-minute bars (front contracts); the decision uses prices through the
                14:58 bar (complete at 14:59); entry at the 15:00 price, exit at the next session's
                15:00 price.
universe/time:  CME sessions 2010-06-07 .. 2026-11-20.
landing shape:  book C, one position a day, held overnight.
kill criteria:  section 7, fixed now.
```

## 1. Definitions

All clocks New York. Data from the study extract (`ustalpha.studies.reb1`): 1-minute bars of the
front ES and ZN contracts, sessions 2010-06-07 to the end of validation (section 2).

1. **Contracts.** ES: the front quarterly contract until eight calendar days before its expiry, then
   the next. ZN: the front contract, or the second from the front's first notice day (as in EOM-1
   and SEAS-1). Returns never cross a roll: a day's return uses one contract.
2. **Daily marks.** P_t = the open of the 15:00 bar (else the last close before it), for ES and ZN on
   session t. Daily return r_t = P_t / P_{t-1} − 1 in the contract held on t.
3. **Simulated 60/40 book** (paper section 2.2), restarted on 2010-06-07 at 60/40: equity weight
   e_t drifts with (1 + r^ES_t) and (1 + r^ZN_t); excess-return convention as in the paper (futures
   returns, no cash leg).
   - **Threshold signal**: for each band δ in {0.0%, 0.1%, ..., 2.5%}, a book that rebalances to
     60/40 when |e − 0.6| > δ; its signal is e_t − 0.6 at the end of session t (before any
     rebalancing that day). Threshold_t = the average over the 26 bands (paper equation 2).
   - **Calendar signal**: a book that rebalances on the last business day of each month;
     Calendar_t = e_t − 0.6 of that book.
4. **Strategy weight** (paper section 5): w_t = ½ [ −Threshold_t / 1.5% + m_t ], where
   m_t = sign(−Calendar_t) in the last five business days of a month, m_t = sign(Calendar_{t−4}) (the
   Calendar signal four business days earlier) on the first business day of a month, else 0.
   (Positive w: stocks are cheap relative to bonds, rebalancers buy stocks and sell bonds, so ZN is
   expected to FALL; negative w: ZN expected to rise.)
5. **H1 (ZN, decides the status).** Position x_t = −sign(w_t) in ZN at USD 3k DV01 from the 15:00
   price of session t to the 15:00 price of session t+1 (flat if w_t = 0). The signal uses marks
   through the 14:58 bar of session t; the 15:00 price is the fill.
6. **Costs (decision).** The desk's all-in cost per order at USD 3k DV01 (`ustalpha.eval.desk_cost`,
   parameters private). An unchanged position pays nothing; opening or closing pays one order; a
   flip from long to short pays two orders of USD 3k (close and open; never one order of 6k); a
   contract roll on a held position pays two orders. **Stress:** one tick + USD 2.50 per contract
   per round trip.
7. **H2 (replication, not a decision).** The paper's book: (r^ES − r^ZN) · w_t, gross only, to
   compare with Table 7.

## 2. Windows (`configs/holdouts.toml`, `[reb1]`)

| window | sessions | use |
|---|---|---|
| development | 2010-06-07 .. 2018-12-31 | design, inside the paper's sample |
| validation | 2019-01-01 .. 2023-03-17 | confirm; still inside the paper's sample |
| holdout | 2023-03-20 .. 2026-11-20 | after the paper's sample; run once, by Claude |

The extract removes every bar from 2023-03-18 on. Earlier holdout runs read ZN 15:00 prices on some
days of 2023-2026 (EOM-1 month-end days, FOMC-1 windows, SEAS-1's 14:30-15:00 window); none computed
a rebalancing signal or conditioned on equity returns. ES bars of 2023-2026 were never read.

## 3. Statistics

Daily series (zeros when flat): mean net, NW t (lag floor(4(T/100)^(2/9))), Sharpe, hit rate, trades
(position changes) a year, gross, stress, USD a day at USD 3k DV01; concentration (best and worst
day, mean without each, leave-one-out t range); by year.

## 4. Power, written down now

The paper's bond leg: about +4 bp of price (about 0.6 bp of yield at ZN's duration) the day after a
one-s.d. Threshold signal. A daily sign rule earns a fraction of that on average; if it earns 0.1 bp
of yield a day gross with a daily s.d. of about 4 bp, t over 2,100 development days ≈ 1.1. The
development gate below (t ≥ 2) needs about twice that. The holdout (about 920 days) can show
t ≥ 1.5 only for an effect near the paper's full size.

## 5. Secondary family (development only; every variant counted; Holm)

Threshold-only and Calendar-only weights (2); the 08:20 entry instead of 15:00 (1); ZF, TN, ZB, UB
in place of ZN (4); |w| above its expanding median only (1); last-five-days only and
non-month-end only (2). 10 tests. Reported, not counted: H1 without the last three trading days of
each month (EOM-1's days), the correlation of H1's daily P&L with EOM-1's, the stress.

## 6. Expectations written down now

Development and validation lie inside the paper's sample, so a positive in-sample result is
expected and proves little; the paper reports the effect strongest when volatility is high (2020)
and weaker in calm years. The holdout covers 2023-2026, after publication. The month-end part of the
signal overlaps EOM-1 (long ZN in the last three days), which made money in the same years; the
non-month-end Threshold part is the new information.

## 7. Kill criteria (fixed now)

1. **Development:** mean daily net ≤ 0 or NW t < 2.0 → reject.
2. **Validation:** mean daily net ≤ 0 → reject.
3. **Stress:** development mean daily net at the stress ≤ 0 → reported; not a kill (the stress
   charges a tick on every order of a daily rule).
4. **Holdout** (run once, only if 1-2 pass): mean daily net ≤ 0 → reject; `validated` if NW t ≥ 1.5,
   else `watch`.

## 8. Process

`research/signals/PROCESS.md`: this file and `[reb1]` are committed before the extract; four
independent studies from one brief; review; one improvement round with at most ten variants declared
before scoring; one holdout run by Claude; FINAL, trials, registry, paper and page.

## Amendments

### Amendment 1 (2026-12-03, before the extract was built; no data read)
The ES contract each day is the previous New York day's most traded outright (07:00-16:00 volume),
the XA-1 extract's causal rule, instead of "eight calendar days before expiry"; the extract reuses
the XA-1 builder (`scripts/study_extract_reb1.py`), so ES bars cover 07:00-16:00 New York only,
which contains the 15:00 decision clock.

### Amendment 2 (2026-12-03, after round 1 of Claude and Codex)
Convention C1 (roll handling) and the round-2 rules in `review_r1.md`: at most ten variants per
researcher, declared before scoring, picked on development; the holdout needs development desk net >
0 with NW t >= 2.0 and validation net > 0.

### Amendment 3 (2026-12-06, at close; roster, no rule change)
The Grok and Antigravity studies owed under the fast track were cancelled after the Fable review
(`research/audit/fable_review_2026-12-05/REB-1.md`, PASS): two byte-reproduced implementations fail
kill 1 by a wide margin, and a third or fourth study could not change the verdict. REB-1 closes on
the Claude and Codex studies (rounds 1 and 2). The holdout was never run. The same dates are the
declared holdout of XMOM-1 (never run) and of EMR-1 (pre-registered 2026-12-06, a different
footprint: the session after the month-end rebalance); `configs/holdouts.toml` `[xmom1]` records
that a later REB-1 follow-up that passes development needs a forward window.
