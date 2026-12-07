# OPS-1 · Final aggregation (Claude, 2026-12-07)

**Decision: H1 `validated` (thin); R1 `rejected`.** On the one-time buyback holdout (137 Treasury
buybacks of nominal coupons, 2024-05 to 2026-11), the registered rule H1 — long the future whose
sector the Treasury buys, short its nearest unpurchased neighbour at equal DV01, from 15:00 the day
before to the operation's close — earned +0.139 bp of yield a pair net of the desk cost (127 pairs,
USD 418 a pair at USD 3k DV01 a leg), NW t 1.23 on all 137 days, above the pre-registered bar of
1.0. The round-2 choice R1 (only pairs whose purchased future is the ultra bond) lost −0.058 bp a
pair (30 pairs, t −0.48) and is rejected: the long-end effect found on Fed purchase days did not
appear on Treasury buybacks. Result produced by `holdout_ops1.py` at commit 445a2fd, run once,
reported as produced (`holdout/REPORT.md`, `holdout/results.json`).

**Read H1 as thin.** Without its five best days the holdout mean is −0.003 bp (t −0.03); one day
(2024-12-19, the session after the December 2024 FOMC) is worth +5.5 bp. By year: 2024 +0.65 (t
2.06), 2025 −0.22 (t −1.10), 2026 +0.23 (t 1.99); dropping 2024 leaves t 0.17. At one tick of cost
(tick-v1) it loses −0.23 a pair. This is the eighth one-time holdout run in the project; a t of
1.23 is within what the best of eight noise holdouts would show (PROCESS section 4), so the use is
**forward watch**, as for FOMC-1 H1.

## How we got here

1. Evidence: D'Amico and King (JFE 2013) on flow effects of Fed purchases by sector; NY Fed Staff
   Report 1183 (2026) on operation-day pricing. Pre-registration `README.md` (2026-12-05):
   development 2010-2014, validation 2019-2022, holdout the Treasury's buyback programme from 2024.
2. Round 1 (Claude, Codex) and L2 (Grok, Antigravity): the same 984 pairs, every decision line
   equal; development +0.185 bp a pair (t 3.6), validation +0.115 (t 1.7); thin (tick-v1 negative,
   validation leaning on 2021) — watch.
3. Round 2 (Amendment 4; Claude and Codex): R1, the long end, chosen on development (+0.254, t 6.4;
   validation +0.271, t 3.0). Antigravity replicated H1 and R1 blind (identical numbers). Grok's red
   team noted the effect peaks at the operation close and is given back by the next afternoon.
4. Holdout plan `HOLDOUT.md` (af2cf8d) and the code with a pre-run note (445a2fd) committed before
   the run; the pre-run note recorded from counts alone that R1 could have at most 30 days (expected
   t about 0.7) and that 137 days, not 139, pass the filter.

## Holdout results (desk-v1, USD 3k DV01 per order, four orders a pair)

| rule | pairs | gross bp/pair | net bp/pair | tick-v1 net | NW t (137 days) | hit | USD/pair net | verdict |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| H1 | 127 | +0.218 | **+0.139** | −0.225 | **1.23** | 53% | +418 | validated (thin) |
| R1 | 30 | +0.019 | −0.058 | −0.355 | −0.48 | 43% | −173 | rejected |

Beside the decision (never deciding), H1:

| split | pairs | net bp/pair |
|---|---:|---:|
| ZT bought (1 month-2 years) | 38 | +0.361 |
| ZB bought (10-20 years) | 29 | +0.286 |
| UB bought (20-30 years) = R1 | 30 | −0.058 |
| ZF, ZN, TN bought (3-10 years) | 30 | −0.012 to −0.159 |
| Liquidity Support / Cash Management | 100 / 27 | +0.159 / +0.067 |
| on a coupon auction day / not | 54 / 73 | −0.072 / +0.296 |

- Overnight (15:00 to 08:59) +0.061 and intraday (08:59 to the close) +0.157 bp a pair gross.
- Benchmark (b), the same pairs on matched sessions ±7 and ±14 days without a buyback: those
  sessions lost −0.186 bp a pair (t −2.58); buyback days beat them by +0.433 (t 3.70). The pair
  structure drifted against the purchased leg in 2024-2026, and buyback days reversed that drift.
  This is the strongest evidence for the mechanism in the holdout, but the benchmark was not the
  decision, and it was computed on the same 120 days.
- Holding on from the close to 15:00: +0.016 bp (no give-back on buybacks, unlike Fed days).

## What it means

- The Fed-purchase effect is not a long-end effect on buybacks: the ultra bond pairs that carried
  development lost money. R1 leaves the book; under Amendment 3 it stays a forward watch for the
  next Fed purchase programme that covers 20-30 years.
- H1 passes its gate with a positive mean, but the evidence rests on a handful of days in 2024 and
  2026. At about 55 buybacks a year and USD 390 an eligible day, one unit earns about USD 21k a year
  at Sharpe about 0.8 on the holdout window: small, and thin.
- The BOOK ledger (`research/book/ledger.md`) now excludes R1 (failed holdout) and admits H1 in its
  place on development and validation: EOM-1 ZF and OPS-1 H1, development Sharpe 1.77, validation
  1.30 (both selection-optimistic).

## Next

- Forward ledger: every buyback from 2026-12-08, H1 at desk-v1; read after 55 buybacks (about a
  year). The use stays forward watch until then.
- Not tested and worth a pre-registration only with a new holdout: the front-end (ZT) and 10-20
  year (ZB) pairs, and excluding coupon auction days; both were chosen by reading this holdout.
