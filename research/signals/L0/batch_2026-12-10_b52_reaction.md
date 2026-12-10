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

(to be filled after intake)
