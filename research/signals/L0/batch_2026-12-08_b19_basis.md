# L0 batch 19: the cash-futures basis (pre-registration)

Written 2026-12-08 08:20 New York by Claude, before any basis return was computed. Data: the daily
basis table `data/derived/basis/v1` (`ustalpha.data.basis`, report `research/data_reports/basis.md`,
commit de053ec), FedInvest cash prices, the 15:30 futures marks and the cash engine
`src/ustalpha/cashrv/` (accounting, financing, marks, desk-v1 costs). Windows: the cash lane's
(`configs/holdouts.toml [cashlane]`): development 2018-01-02..2020-12-31, validation 2021-2022
(read once after Claude reviews a development pass), holdout 2023+ sealed.

Why now: in batch 18 a randomly chosen cash bond hedged with futures earned +0.30 bp gross per ten
sessions in both independent screens, mostly in the ZT bucket; DR#45 calls 1-20 day basis carry
unviable but assumes a 0.71 bp round trip, ten times desk-v1; the basis literature (OFR, FEDS, BIS)
reports positive net basis in 2018-early 2020 and after late 2022, a blowout in March 2020 and
near-zero spreads in between. Mechanism: asset managers hold duration in futures and pay a premium
over cash plus financing; leveraged funds earn it by warehousing cash (balance-sheet rental), and
lose when funding or margins force them out.

## Shared rules (fixed now)

- **Clocks:** signals from the 11:30 survey basis rows (`snapshot = survey`), usable from their
  `available_at`; decision at 13:00 New York; execution at the same day's 15:30 snapshot (cash
  `eod_px`, futures 15:30 mark), as in batch 18b. Signals never use a row whose `available_at` is
  after the decision.
- **Contract:** the volume front of each root ZT, ZF, ZN, TN, ZB, UB (Z3N only from its 2020-07
  relaunch: diagnostic). No position is held on or after first notice day minus 2 sessions; an entry
  is allowed only if the scheduled exit is at least 2 sessions before the front's first notice day.
- **Long-basis trade unit:** long USD 3k DV01 of the CTD (the CTD of the decision row), short the
  futures at the conversion-factor ratio (cash face x CF / contract face), which is the CTD-DV01
  hedge. Cash leg: dirty-price change, coupons, SOFR financing (BGCR as a diagnostic; SOFR + 10 bp as
  the funding stress) with the batch 18b settlement and spike rules. Futures leg: price change at
  15:30 marks. P&L in yield bp per unit of CTD DV01; daily mark-to-market.
- **Costs:** desk-v1, the cash order at the CTD's cash bucket and the futures order at its root,
  each at its size (USD 3k DV01); four orders per trade. Round trips stated before returns.
- **Gates (development, H1 decides):** batch 18b items 1-3 and 5 (floored t >= 2.0; regime: 2018-19
  positive, 2020 positive, ex March-April 2020 positive; gross >= 3x round trip; cost stress, here
  desk-v1 doubled everywhere plus SOFR + 10 bp funding); item 4 as the delay check only (shifted
  one session keeps positive gross).
- **C0 checks (before any card is read):** (1) on the last delivery day the computed implied repo
  of the CTD equals the realized carry within 2 bp for 90% of contract expiries in development;
  (2) the long-basis P&L of a trade held from entry to the last pre-FND exit equals, within 0.02
  price points, the change in the CTD's net basis over the hold (accounting identity); (3) the
  CTD-DV01 hedge leaves a daily correlation of at most 0.3 between the hedged trade's P&L and the
  futures' own yield change (residual duration check).

## B1 LBASIS-1: long-basis carry

- **H1 (`LBASIS-1/H1/uncond10`):** every session, in each of the six roots, open a long-basis
  trade on the front's CTD and hold 10 sessions (overlapping daily tranches; one new trade per root
  per day), subject to the FND rule.
- **S1 (`LBASIS-1/S1/irr10`):** H1 only when the decision row's implied repo minus SOFR is at least
  its own trailing 60-session median (the carry is above normal).
- **S2 (`LBASIS-1/S2/uncond20`):** H1 with a 20-session hold.
- Diagnostics: by root and year; IRR - SOFR at entry deciles; P&L split into carry (IRR - repo
  accrual) and net-basis change; Z3N; March-April 2020 alone; correlation with CRES-1 H1b and with
  EOM-1.

## B2 ROLLFV-1: calendar roll against CTD fair value

- **Fair roll:** for front and next contracts, the fair futures price from each contract's CTD:
  (CTD dirty price financed at SOFR to last delivery day, less coupons carried, less accrued at
  delivery) / CF; fair roll = fair front - fair next; market roll = front mark - next mark (both
  15:30). Cheapness = fair roll - market roll, in 32nds.
- **H1 (`ROLLFV-1/H1/fnd`):** on each session from FND-10 to FND-4 of each quarterly roll, if no
  calendar position is open in the root and cheapness >= 0.75/32 (ZT, ZF, ZN, TN) or >= 1.5/32 (ZB,
  UB), buy the front and sell the next with the DV01 tail (next contracts = front contracts x front
  futures DV01 / next futures DV01, both from their CTDs); exit when cheapness <= 0 or at FND-2,
  whichever is first. Mirror: sell the calendar when cheapness <= -0.75/32 (-1.5/32 long end).
- Uses only the 11:30 survey rows for the signal when both contracts have a survey mark; otherwise
  the previous session's 15:30 rows (available 13:00) are used, flagged.
- Costs: desk-v1 for each futures order at its size (four orders per round trip; the calendar's own
  single-tick spread is cheaper, so this is conservative).
- Gates as the shared rules, but with at most 72 trades in development the regime item is replaced
  by: positive in at least 2 of 2018, 2019, 2020.
- Diagnostics: long and short sides apart; by root; with CFTC TFF asset-manager net long above its
  2-year median (DR#45's condition) as a secondary filter (`ROLLFV-1/S1/am`).

## Who screens what

| work | who | output |
|---|---|---|
| C0, B1, B2 on development (library code in `src/ustalpha/cashrv/` or `src/ustalpha/basisrv/`) | Codex | `research/signals/L0/codex/b19/` |
| independent B1 H1 and C0 item 2 from its own code (blind to Codex) | Claude background agent | `research/signals/L0/claude/b19/` |

Antigravity is out of quota until about 2026-12-13 (Gemini) and 19:00 (Claude models). Run ids
`codex-r0-20261208`, `claude-r0-20261208`.

## Results

(filled as screens come in)
