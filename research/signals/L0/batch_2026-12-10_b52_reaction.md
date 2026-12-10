# L0 batch 52: reaction-signed clocks, month-end intraday slots, quiet-minute execution (pre-registration)

Written 2026-12-10 by Claude (push time in git), before any return of these cards was computed.
Auto research round 52 (owner's standing order of 2026-12-10). Scouts:
`research/ideas/round52_2026-12-10/SCOUT_REACTION.md`, `SCOUT_INTRADAY.md`, `SCOUT_EXECUTION.md`,
`SCOUT_FOREIGN.md`. The exact rules below are the scouts' cards, which are binding as written there
except where this file says otherwise. Two independent builds per card.

Not carded this round: ECBCLK-1 (`SCOUT_FOREIGN.md`; needs a download of ECB decision dates, which
needs the owner's approval; prior about 4%) and MEOVL-1 (`SCOUT_INTRADAY.md` card B; stops at the
power gate). The foreign-clock lens found no other card that can be built from data on disk.

## Cards

### RXWF-1: the clock machine with reaction-signed positions (new family `event.reaction_conditional`)

Binding rule: `SCOUT_REACTION.md`, section 2, card 1. 18 timed CLOCKWF-1 clocks; s5 = sign of the
ZN front-contract move from P_pre (last close of bars starting T-60..T-2) to the close of the bar
starting T+4; windows R3 (close of bar starting T+5 to the D 15:00 mark) and R4 (mark D to mark D+2);
CLOCKWF-1's 12 instruments; 432 cells; follow/fade d = sign of training mean of s5 x gross; CLOCKWF-1
eligibility (n >= 30, auto-lag NW t >= 2.5, both halves > 0) plus the added rule that the conditional
training t must exceed the same cell's unconditional training t; one held cell per clock; equal risk,
one scale a year, netting, OPS-1 footprint rule; training from 2010-06; test years 2013-2024;
decision 2019-2024. Primary placebo: 200 permutations of s5 within clock-year.

**Pass (all):** 2019-2024 Sharpe >= 0.7; daily NW t (lag 10) >= 2.0; >= 4 of 6 years positive; above
the sign-permutation 95th percentile; daily correlation with CLOCKWF-1's 2019-2024 book < 0.3;
equal-risk sum with CLOCKWF-1 above CLOCKWF-1 alone on 2019-2024; mean gross per held event >= 3x the
desk-v1 round trip; both builds agree (same verdict; Sharpe within 0.15).

**Arm JSRX-1** (same builds; `SCOUT_REACTION.md` card 2): 7 data clocks, class c = s5 x e5 (ES front
sign over the same span), cells by class, extra rule beats both the unconditional and the unclassed
s5 cell; class permutation placebo; card 1's gates plus correlation with RXWF-1 < 0.5. Decided on its
own gates. Secondaries S1, S2 of card 1 are reported and never decide.

**Family ruling (Claude, now).** RXWF-1 and JSRX-1 are a new family: the position sign comes from a
T+5 price reaction that no earlier family used, so the conditional P&L in 2025-2026 has never been
computed. Disclosed overlap: R4's target window equals CLOCKWF-1's W4 on the same dates, whose
unconditional returns were read in CLOCKWF-1's post-pass. **If a card passes:** one read of
2025-01-01..2026-11-30 by Claude with the frozen code, logged in the holdout ledger; if both pass,
one read for both, declared before either is read. Read pass rule: Sharpe > 0 and the sign of the
2019-2024 result holds.

### SLOTWF-1: intraday slots of the month-end and quarter-end days (clock family; no 2025-26 read)

Binding rule: `SCOUT_INTRADAY.md`, card A. Frozen `clockwf1_frozen.py` with five slots S1-S5 added to
the window menu of `month_end` and `quarter_end` only (S1 mark D-1 to 08:20; S2 08:20 to London 16:00
minus one minute; S3 London 16:00 plus one minute to 14:29; S4 14:30 to mark D; S5 mark D to 16:15;
red pack not used in S1; 118 added cells, 1,090 in all); everything else unchanged.

**Pass (all; decision 2019-2024):** book Sharpe >= 1.14 on 2019-2024 and >= 0.58 on 2013-2018; NW t
>= 2.5 on 2019-2024; slot cells held in >= 4 of the 12 test years; slot-held sub-book net > 0 on
2019-2024 and above the 90th percentile of both the frozen fake-calendar placebo and the
five-sessions-earlier shift placebo; both builds agree. If no slot cell is ever eligible: "no change".
A pass means a forward-only shadow variant beside BOOK-3 (no 2025-2026 read).

### CLOCKEXEC-1: release legs filled at a quiet minute (execution only; no 2025-26 read)

Binding rule: `SCOUT_EXECUTION.md`, section 2. Selection, signs and weights identical to the frozen
machine (asserted); timed W2 exits at the price at T-5 and W3 entries at the price at T+5 (k = 5
fixed; k = 2 and 10 reported). Step 0 measures quoted half-spread and depth at T-1, T+1, T-5, T+5
versus ordinary minutes on the tbbo/mbo tape (spreads only; no returns); if too thin, the fixed
stress (half a tick at T±1, a quarter tick at T±5) applies.

**Pass (all; 2013-2018 and 2019-2024):** at frozen desk-v1 net Sharpe falls by no more than 0.05 in
each period; under the release stress net Sharpe is at least the frozen book's stressed Sharpe +0.10
in both periods; selection identical; both builds agree to 0.01 of Sharpe. A pass is a shadow
execution variant beside BOOK-3 from 2027-01-04, not an amendment.

## Common rules

Windows: development 2010-06-07..2018-12-31, validation 2019-2022, recent 2023-2024, seal 2025-01-01
(only Claude may read past it, and only as pre-registered above). Costs: desk-v1 via
`ustalpha.eval.desk_cost` (never printed or written), tick-v1 for STIR. Desk-v2 not used. Builds
never write a cost level, a local path or vendor data into any committed file.

## Who screens what

- RXWF-1 (+ JSRX-1 arm): U (`claude/b52u/`, `claude-r0-20261210`) and V (`claude/b52v/`, `claude-r1-20261210`).
- SLOTWF-1: W (`claude/b52w/`, r0) and X (`claude/b52x/`, r1).
- CLOCKEXEC-1: Y (`claude/b52y/`, r0) and Z (`claude/b52z/`, r1).

Trial ids `<ID>/<arm>/<build>` (one hyphen in the ID, alphanumeric arm).

## Results

Filled 2026-12-10 by Claude after intake of all six builds (`claude/b52u` .. `claude/b52z`). The build
agents could not write .md files; each REPORT.md was written by Claude from the agent's final message, and
every number is in that build's `results.json`. **All three cards are rejected; both builds agree on each.
No 2025-2026 read is triggered. CLOCKWF-1 remains the only held book.**

| card | build | 2013-18 Sharpe | 2019-24 Sharpe | 2019-24 NW t | key gate | verdict |
|---|---|---|---|---|---|---|
| RXWF-1 | U / V | 0.38 / 0.38 | 0.05 / 0.05 | 0.13 / 0.13 | placebo pct 66 / 63.5 (needs > 95); sum with CLOCKWF-1 0.78 < 1.04 | rejected |
| JSRX-1 (arm) | U / V | -0.22 / -0.22 | -0.42 / -0.42 | -1.07 / -1.07 | 0 of 6 years positive | rejected |
| SLOTWF-1 | W / X | 0.5792 / 0.5792 | 1.0405 / 1.0405 | 2.75 / 2.75 | no slot cell ever held (needs >= 4 years; 1.14 Sharpe) | rejected |
| CLOCKEXEC-1 | Y / Z | 0.543 / 0.543 (k=5) | 1.048 / 1.048 (k=5) | 2.81 (Z) | stressed gain -0.030/+0.013 (Y), -0.028/+0.012 (Z); needs +0.10 | rejected |

Notes:
- RXWF-1: both builds give identical book numbers (they share the frozen machine code; only the placebo
  seeds differ). RXWF-1 made money in 2013-2019 and lost 2020-2022 on fades kept from training (net -9.8 bp in
  2022), the same regime break FOMC-1 H2 and ATT-1 found. Its correlation with CLOCKWF-1 is about 0, but
  it adds noise. Secondary S2 (large reactions only) 0.44, report only.
- SLOTWF-1: slot cells were eligible every year (training gross 3-16x the round trip) but the daily cells
  always had a higher training t, so the book equals CLOCKWF-1 bit for bit. The month-end gross sits mostly
  in W1 (D-3 to D-1): 0.72 of held month-end gross in 2013-18 and 0.53-0.55 in 2019-24. Build X notes the
  literal 2013-18 gate ">= 0.58" fails unrounded for the frozen book itself; build W reads it as "not below
  frozen"; the verdict does not depend on it.
- CLOCKEXEC-1: step 0 on the 2025-12..2026-11 quote tape (quotes only) shows the spread stays one tick one
  minute either side of a release; only top-of-book depth thins (to about a quarter at T+1). The measured
  extra cost is about a tenth of the red team's fixed half tick, so the frozen book's measured-stress Sharpe
  is 0.57 / 1.03, close to its desk-v1 0.58 / 1.04. The red team's M4 stress (0.38 / 0.92) was too
  pessimistic. Lesson for BOOK-3: log T±1 fills separately; no shadow variant is needed.
- Not carded: ECBCLK-1 (needs an ECB-dates download; owner approval).
