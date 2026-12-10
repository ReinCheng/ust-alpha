# L0 batch 49: four candidates from the AI advisers (pre-registration)

Written 2026-12-10 by Claude (push time in git), before any return of these cards was computed. The
owner asked to start testing the round 49 candidates (`research/ideas/round49_2026-12-10/FROM_ADVISERS.md`,
from Gemini Deep Research, `research/lit/gemini_app/impasse_ideas_2026-12-10.md`). The top four are
screened here, two independent builds each.

## Cards

### CLOCKEB-1: the clock book with empirical-Bayes shrinkage instead of one argmax cell per clock

Same clocks, windows (W1-W4), instruments, calendars, costs, netting and walk-forward as the frozen
CLOCKWF-1 machine (`research/signals/L0/claude/b42_recon/clockwf1_frozen.py`, sha256 `8a0b623d...`).
Only the selection changes. Each January, for each clock c, over its K cells with at least 30
training events: training mean net per event m_k and its Newey-West standard error s_k (automatic
lag), t_k = m_k / s_k. Positive-part James-Stein factor for the clock: B_c = max(0, 1 - (K - 2) /
sum_k t_k^2). Shrunk mean m~_k = B_c m_k; a cell keeps a weight only if its mean has the same sign in
both halves of training. Within the clock, weights proportional to m~_k / s_k^2 (sign included),
scaled so the clock's book has one unit of training risk (the frozen machine's per-clock budget);
clocks with B_c = 0 hold nothing. Equal risk across clocks, one scale a year, as frozen.

**Pass (it changes a book already judged):** Sharpe at least CLOCKWF-1 + 0.10 on 2013-2018 (0.58) and
at least CLOCKWF-1 + 0.15 on 2019-2024 (1.04), NW t >= 2.5 on 2019-2024, both builds agree. The
clock family's 2025-2026 is spent: a pass becomes a reported variant of BOOK-3's forward ledger.

### CASHPANEL-GP: the cash ranking traded with Garleanu-Pedersen partial adjustment

The signal is CASHPANEL-WF-1's own (batch 43, rejected only on cost: net Sharpe 0.37-0.48, ranking above
every placebo). Each build extends its batch 43 code unchanged except the trading rule: with w*_t
the day's target long-short bucket portfolio (per USD 3k DV01 per leg, as before), aim_t = the
exponentially weighted average of w*_t with a 10-session half-life (known at t), and the held
portfolio moves x_t = x_{t-1} + 0.10 (aim_t - x_{t-1}) each session; costs at the traded size per
CUSIP leg (desk-v1 cash buckets), financing and SOMA fee as before. Both constants are fixed now, not
tuned. Walk-forward test years 2014-2024, decision 2019-2024.

**Pass:** 2019-2024 net Sharpe >= 0.7, NW t >= 2.0, at least 4 of 6 years positive, above the 95th
percentile of 100 placebo runs (as batch 43), positive at 2x cost, both builds agree. **If it passes:**
one read of the sealed cash window 2025-01-01..2026-11-30 by Claude (no cash study has read it).

### REBALTH-1: threshold rebalancing of a 60/40 portfolio

At each 15:00 New York mark, a simulated 60/40 equity/bond weight w_t = w_{t-1}(1 + R_ES) / (w_{t-1}(1 +
R_ES) + (1 - w_{t-1})(1 + R_ZN)) from ES and ZN 15:00-to-15:00 price returns (ES as an input only),
w* = 0.60, reset to w* on the last session of each month and after each trigger. On sessions that are
not among the last three of the month, a trigger fires when |w_t - w*| > delta; the book averages
three sub-books, delta in {1.5%, 2.0%, 2.5%}. Trade: long ZN (w_t > w*, equities outperformed, so
rebalancers buy bonds) or short ZN (w_t < w*) from the 15:00 mark of the trigger session to the 15:00
mark of the next session (USD 3k DV01 per sub-book order). Secondaries (Holm): S1 hold 3 sessions;
S2 ZB instead of ZN. Mechanism and evidence: Harvey, Mazzoleni and Melone (2025, NBER; to be checked).
Differs from REB-1 (calendar rebalancing, rejected) by the threshold trigger.

### FOMCSIGN-1: sign the shock after FOMC statements and Chair speeches

Events: scheduled FOMC statements and every Chair speech or testimony in
`data/speeches/fed_board_speeches.csv` with `role == Chair`, a usable time (`time_usable`), outside
blackout, not prerecorded, during 08:00-15:00 New York, and no 08:30/10:00/13:00/14:00 release within
[t0-10m, t0+25m] (FOMC statements themselves excepted). At t0+20m: dR = the change in the front-year
SR3 pack rate (Eurodollar pack before SR3 trades) from t0-10m to t0+20m; dE = the ES return over the
same minutes. **Pure monetary shock:** sign(dR) = -sign(dE) (rates up, equities down = hawkish; rates
down, equities up = dovish). Information shocks (same sign) are not traded. Size filter: |dR| at least
the median |dR| of the previous 20 events of the same kind (strictly earlier). Trade at t0+21m: dovish
→ long ZF; hawkish → DV01-neutral 2s10s flattener (short ZT, long ZN); exit at the 15:00 mark five
sessions later. Secondaries (Holm): S1 exit after ten sessions; S2 FOMC statements only; S3 Chair
speeches only.

## Common rules for REBALTH-1 and FOMCSIGN-1

Batch 31 rules: development 2010-06-07..2018-12-31, validation 2019-2022, recent 2023-2024, seal at
2025-01-01; development floored daily t >= 2, gross >= 3x the round trip, batch 16 book admission on
development and validation, recent net > 0; Holm within card; daily correlation with CLOCKWF-1's
2019-2024 book reported (a pass needs below 0.3); both builds agree. desk-v1 via `ustalpha.eval.desk_cost`
(never printed), one-tick stress. **If a card passes:** one read of 2025-01-01..2026-11-30 by Claude
with the frozen code (new families; FOMC days of 2023-2026 were read by FOMC-1's spent holdout for a
different rule, which is allowed and recorded).

## Who screens what

- CLOCKEB-1: A (`claude/b49a/`, `claude-r0-20261210`) and B (`claude/b49b/`, `claude-r1-20261210`).
- CASHPANEL-GP: C (`claude/b49c/`, from `claude/b43e/`) and D (`claude/b49d/`, from `claude/b43f/`).
- REBALTH-1 and FOMCSIGN-1: E (`claude/b49e/`, `claude-r0-20261210`) and F (`claude/b49f/`, `claude-r1-20261210`).

Trial ids `<ID>/<arm>/<variant>` (one hyphen in the ID; CASHPANEL-GP logs as `CASHPANELGP-1`).

## Results

| card | screen | development | validation / decision | verdict |
|---|---|---|---|---|
| CLOCKEB-1 | A / B | 2013-2018 Sharpe 0.45 / 0.45 (CLOCKWF-1 0.58) | 2019-2024 0.72 / 0.72, t 1.88 (CLOCKWF-1 1.04) | rejected |
| CASHPANEL-GP | C / D | 2014-2018 net Sharpe 0.09 / -0.23 | 2019-2024 0.33 (t 1.21) / 0.44 (t 1.14); placebo pct 100; 2x cost 0.30 / 0.40 | rejected |
| REBALTH-1 H1 | E / F | +1.14 bp (t 0.98, 60 trades) / +1.57 (t 1.25, 53) | val +4.76 / +2.17; recent +3.20 / +3.10 | rejected (power, admission) |
| FOMCSIGN-1 H1 | E / F | +1.57 bp (t 1.06, 39) / +2.67 (t 1.67, 24) | val +2.23 / +2.12; recent -2.26 / -1.28 | rejected |

**Decision (Claude, 2026-12-10): all four rejected; both builds agree on each; no 2025-2026 read.**
CLOCKEB-1: the James-Stein factor rescales a whole clock, so it acts as an on/off switch and leaves
about 20 overlapping cells per active clock; diluted risk loses to the argmax in both periods.
CASHPANEL-GP: turnover falls 5-10x and the 2x-cost Sharpe improves, but the slow aim cuts gross
Sharpe (0.58 to 0.40 in C, 0.78 to 0.48 in D): the ranking signal, not cost, is the limit.
REBALTH-1: consistent sign across all windows and builds but about 7 trades a year; the
results-informed continuous version (REBALDR-1, batch 49b) is also rejected. FOMCSIGN-1: dovish leg
carries it, hawkish flattener loses, recent negative in both builds. All four have |r| <= 0.10 with
CLOCKWF-1.
