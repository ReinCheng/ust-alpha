# BOOK-1 · Forward protocol (Claude, 2026-12-07; revised the same day before any forward data)

This fixes how the book (`research/BOOK_2026-12-07.md` section 3) is tested forward. It is a
**paper ledger** protocol: simulated orders on market data, nothing is sent to a broker; live
trading is the owner's decision and action.

**Revision note.** The first draft of this file (commit 5cc5e54) started a separate EOM-1 paper
ledger on 2026-12-28 with a volatility-scaled and a USD 5k-a-day book beside it. Antigravity's
hostile review (`research/book/review_agy/FORWARD_REVIEW.md`, 16 findings) showed that it:
- double-counted every 2027 EOM-1 trade with the frozen COMBO-1 forward window;
- overstated what one monthly sleeve can show;
- contradicted EOM-1's own frozen rule on calendar, marks and DV01;
- had a drawdown stop that changed the size of the book meant to be constant;
- left the rule for new sleeves open to weak entries and forking paths.

The draft was withdrawn before any forward session existed. This version replaces it. Nothing
in it was chosen with forward data.

## 1. While the book has one sleeve: no separate ledger

Ledger v1.1 (`research/book/ledger.md`) admits one sleeve, EOM-1 H1 (ZN, E−3 to E, 15:00).
Its forward record is the **EOM-1 sleeve of COMBO-1's frozen forward window**:
- the window runs 2027-01-04 .. 2027-12-31 and was frozen 2026-12-04 (`research/signals/COMBO-1/FORWARD.md`);
- EOM-1's monthly tracking (`research/signals/EOM-1/FINAL.md`) also records it.

BOOK-1 reads that record and never books the same trades again. It never counts them as a
second forward confirmation. The calendar, marks, contract choice, DV01 and cost are those
frozen in EOM-1's README, its amendments and COMBO-1's FORWARD.md. EOM-1 keeps its own
retirement rule.

**What one sleeve can show (stated now).**
- Validation Sharpe (0.99) is selection-optimistic. The spent holdout realised 0.49 (`desk-v1`, daily) and 0.41 (`tick-v1`, monthly).
- At those Sharpes, twelve months give an expected t of about 0.4-1.0, as EOM-1's FINAL says.
- A "mean > 0" read passes a dead sleeve half the time.
- 80% power for a one-sided 5% test of the sign takes about 6 years at Sharpe 0.99 and about 26 at 0.49 (Antigravity's appendix A).

The one-sleeve record is monitoring, not a test. The book becomes testable only with more
uncorrelated sleeves.

## 2. Activation

The BOOK-1 forward ledger starts at the first calendar quarter start at which **at least two
sleeves** meet the joining rule (section 3). EOM-1 is the founding sleeve: it entered by ledger
admission, and its historical holdout was spent before this rule existed (watch, desk-v1 t 1.03,
tick-v1 t 0.88). This is disclosed, not hidden.

Activation is an amendment here, written and pushed before the quarter's first session. It must:
- register `[book1]` in `configs/holdouts.toml` (window, footprint, overlap with COMBO-1 and any other forward window);
- pin the code commit;
- name each sleeve with its frozen rule and implementation commit;
- give the weights (section 4) and the data the ledger reads.

## 3. Joining rule (frozen now)

A sleeve joins automatically at the next calendar quarter start. There is no discretion to
delay or withhold an eligible sleeve. It joins only if all of these hold:

1. **Ledger checks.** It passes every standalone check of ledger v1.1, as implemented at commit
   80d7084. A later ledger version may tighten a check. Loosening one closes BOOK-1; a new ID
   (BOOK-2) starts.
2. **Correlation with every sleeve already in.** Each must hold:
   - below 0.30 on all shared sessions;
   - below 0.40 on sessions where both are active (when there are at least 20);
   - below 0.40 on the top 5% of volatility sessions (PROCESS.md section 9).
3. **Out-of-sample evidence**, one of:
   - (a) its own historical holdout was run once and reached `validated` under its frozen
     pre-registered gate (holdout NW t ≥ 2.0 for studies registered from 2026-12-07);
   - (b) it has no runnable historical holdout, this was declared in `configs/holdouts.toml`
     before its data, and its own pre-registered forward window has reached its frozen minimum
     sample with mean net > 0 before the joining quarter.

A sleeve's forward trades before it joins are reported, never counted.

## 4. Scoring once active (frozen now)

- **Stream.** The deciding stream is the pooled daily session net of Book A since activation, in
  bp per unit of book allocation. Segments that open when sleeves join are reported, never deciding.
- **Weights.** Equal risk from each sleeve's development-plus-validation daily sd, with
  Schäfer-Strimmer correlation on shared development-plus-validation sessions (the forward
  weights of `ledger.md`). The 20% risk cap applies once five or more sleeves are in. Weights are
  re-set only when a sleeve joins or leaves.
- **Orders.** Each sleeve's active-day DV01 in Book A is capped at USD 3,000 per order.
  Same-contract orders at the same minute are netted before cost (BOOK section 3 item 4).
  `desk-v1` is charged at each order's actual DV01, with `tick-v1` and gross reported beside it.
- **Gate.** Read at each December review that has at least 250 sessions since activation:
  - pooled mean > 0 and NW t ≥ 1.0: the book stays `forward watch`;
  - NW t ≥ 2.0 on at least 500 sessions: `book validated`;
  - mean ≤ 0 on at least 500 sessions: the book stops, and the owner is told.

  Each sleeve keeps its own kill rule. No size, weight or sample is revised in response to P&L.
- **Sizing.** Volatility scaling and larger sizes are not pre-registered here. The owner analyses
  the risk level later. Any sizing variant is defined in an amendment before its first session
  and is reported only, never deciding.

## 5. Records and publication

- Local per-trade and per-session records sit under `$USTALPHA_DATA_DIR/book/forward/`.
- Committed: a quarterly summary of aggregates only (sessions, trades, mean, sd, NW t, worst day).
  A summary is published only once it covers at least 20 trades.
- No daily or per-trade series and no price level is committed or published.
