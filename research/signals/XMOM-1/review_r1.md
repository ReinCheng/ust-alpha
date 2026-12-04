# XMOM-1 · Review of round 1 (Claude, 2026-12-04)

Two of four studies are in (Codex, finished 2026-12-03 22:09; Claude, 2026-12-04). Grok and
Antigravity run round 1 from the same brief when their quotas return (`runs/xmom1_r1.sh` waits for
their CARRY-1 runs). Both studies were taken in with the staged intake (`intake_codex.json`,
`intake_claude.json`). Structured records: `trials.jsonl` (`PROCESS.md` section 5).

## Agreement

Desk net, yield bp per month at USD 3k DV01 (NW t); months measured in brackets.

| | Codex development | Claude development | Codex validation | Claude validation | verdict (both) |
|---|---|---|---|---|---|
| H1 (paper rule) | +0.930 (0.53) [47] | +0.769 (0.68) [91] | −0.669 (−1.06) [14] | +3.470 (1.25) [50] | rejected, kill 1 |
| H1b (equity only) | −1.251 (−0.65) [82] | −0.525 (−0.27) [91] | +0.271 (0.05) [39] | −0.842 (−0.18) [50] | rejected, kill 1 |
| H1c (long only) | +0.280 (1.22) [82] | +0.789 (1.32) [91] | −1.302 (−0.42) [39] | −1.321 (−0.54) [50] | rejected, kill 1 |
| H1 minus TSMOM | −2.309 (−1.20) | −1.280 (−0.89) | −6.664 (−1.15) | −4.293 (−1.24) | the equity filter hurts |

Both studies reject all three hypotheses in development, both find H1 behind the bond's own trend
(TSMOM) in both windows, the reverse of the paper's headline, and both find all ten secondary tests
near zero (Holm p = 1.0). Both pass the causality check (prices after each 14:55 mark scrambled;
signals unchanged).

## Differences

1. **Coverage (decisive for validation).** Codex excludes any hold missing a required mark: H1
   keeps 47 of 91 development and 14 of 50 validation months, mostly because seven ZF and six ZN
   rolls lack a 15:00 mark on the session before the switch. Claude substitutes the previous
   complete session (8 month-ends) and the latest earlier common 15:00 bar for a roll (7 of 51)
   and measures every month. Codex's validation H1 is therefore 14 months, 13 flat: not evidence.
   Claude's +3.470 rests on three short months in early 2022 (without the best month +2.010).
2. **ES chain.** Both drop the weekend move at each of the 52 ES contract changes, as registered.
   Claude's bridged diagnostic (crosses contracts, not a decision) flips 7 ES signs and moves H1c
   development to +1.086 (t 1.61), past the gate; H1c validation fails either way (−1.188).
3. **Front flag before 2014** switches after first notice: month-end marks in the old contract come
   from thin trading (Claude, data problem 4). Neither study changes the rule for it.

## Conventions for round 2 (fixed now)

- **C1 (coverage):** a missing mark never drops a month. A month-end mark falls back to the
  previous session with both marks; a roll falls back to the latest earlier session where both
  contracts have a 15:00 bar. Every substitution is listed. Exclusions are allowed only where no
  earlier session in the month qualifies.
- **C2 (ES chain):** the registered rule decides (weekend move dropped, never bridged); the bridged
  version is reported beside it as a diagnostic, with its sign flips.
- **C3 (first notice):** report how many decisions before 2014 used an old-contract mark after first
  notice and the H1 result without them; no change to the rule.

## Round 2 and the verdict

The verdict is **rejected** on two studies; it is not changed by C1-C3 (H1 development t is 0.5-0.7
under both coverage rules, and H1 trails TSMOM). Round 2 is therefore small: Codex reruns H1, H1b,
H1c under C1 so the two studies measure the same months; no new variants (all ten secondaries are
near zero and the power note says the test is weak). Grok and Antigravity round 1 under C1-C3.
After they report, Claude writes `FINAL.md` and `decision.json`; the holdout (REB-1's unused window)
stays unspent and remains available to a future equity-to-bond question with a new registration.

Reading in the light of power (`QUEUE.md` card 18): the test could detect an annual Sharpe of about
0.55 against the paper's pooled 0.29. A rejection says the US effect after 2010 is not much larger
than the paper's average; it does not say the paper is wrong.
