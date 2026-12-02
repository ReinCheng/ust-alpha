# Referee report: REF-1 (grok, 2026-12-02)

Read-only referee run; saved verbatim by Claude except that local file links were reduced to repository paths.

I will read the REF-1 web paper, the LaTeX source if it exists, and the study record, then check every published number against those files.

Headline P&L matches three of the four studies. I am checking the month-end audit numbers and the places where the papers disagree with the pre-registration.

## Referee report, REF-1

**Claim.** Long the 30-year future (ZB) from 15:00 ET on the session before the last trading day ahead of the Treasury borrowing-estimate release, to 15:00 ET on that day. At the desk's cost and USD 3k DV01 per order, the rule makes +2.18 bp of yield an event in 2010–2018 (34 events, t 2.65, +$6,542, annual Sharpe 0.91) and −0.42 bp in 2019–2022 (16 events, t −0.58, −$1,253, Sharpe −0.29). The authors reject it: the development gain is the month-end duration bid, and the holdout is unused.

**Verdict on the claim.** The rejection is right. The headline figures match three studies. The sentence that nothing is positive once month-end days are removed is not right, and the paper rewrites its own kill threshold.

There is no `HOLDOUT.md`. The holdout window is only in `configs/holdouts.toml` (`[ref1]`, lines 90–96), which states that no 2023–2026 pre-announcement return was computed.

### Number check

These match Codex, Grok and Gemini, rounded: development n=34, +2.1805 bp, t 2.650, +$6,541.63, Sharpe 0.909; validation n=16, −0.4178 bp, t −0.577, −$1,253.32, Sharpe −0.289. Sources: `codex/results.json:98–110` and `:2338–2348`, `grok/results.json:19–31` and `:448–461`, `gemini/results.json:286–304` and `:917–936`, and `codex/REPORT.md:13–16`.

The validation ex-month-end t-statistics match one clock only, Gemini's New York session with month-end days removed (`ZN|ny_0730_1500|ex_eom3` and the ZB and TN twins): ZN −2.677 bp, t −4.887, n=4 (`gemini/results.json:5666–5669`); ZB −2.047, t −4.406 (`:6998–7001`); TN −2.698, t −4.760 (`:6332–6335`). TN's development cell also matches: −0.446 bp, t −0.310, n=2 (`:6306–6309`). The paper prints none of these sample sizes.

Mismatches:

- Website abstract, Table 1 caption, and `paper.tex` abstract ("four independent studies give the same numbers"; +2.18, t 2.65, 34 events, +$6,542) | those figures | `claude/REPORT.md:21` and `claude/results.json:7–12` | 29 events, +2.268 bp, t 2.486, +$6,803. Claude's validation is −0.411 bp, t −0.562, −$1,233 (`results.json:17–21`), which rounds to −0.41 and −0.56, not −0.42 and −0.58. The audit explains the gap (`AUDIT.md:20–25`): a 15:00 open instead of the 14:59 close, and five dropped development sessions.
- Website §3 and `paper.tex` results, development after dropping month-end days | ZN +0.32 bp, t 0.24; ZB −0.51, t −0.51 | `gemini/results.json:5640–5643` and `:6974–6977` | same New York, month-end removed: ZN +0.017 bp, t 0.011, n=8; ZB −0.766 bp, t −0.694, n=8. Those two paper figures exist only as prose in `AUDIT.md:30` (the auditor's scheduled-month-end New York cells). `audit.py` prints them and saves no JSON, so they cannot be checked against a results file.
- Website abstract and `paper.tex` abstract | "no specification is positive" in development once month-end days are removed | `gemini/results.json:6084–6087` and `gemini/REPORT.md:161` | `TN|settle_settle|ex_eom3` is +0.729 bp (n=2, t 0.15). Across the 15 registered ex-month-end cells, development means run from −2.15 to +0.73 bp. The website then quotes ZN +0.32, which is itself positive.
- Website §2 and `paper.tex` lines 25–26 | reject if development t < 2 | `README.md:82–83` | the pre-registered bar is t < 1.5. Realized t is 2.65, so both bars pass. The binding rule is validation mean ≤ 0.

### Method

The primary trade is causal. The mark is the last minute before 15:00, the calendar is known in advance, and the audit finds no look-ahead in the primary rule. Grok's month-end flag uses realized sessions, so Hurricane Sandy (Monday 29 October 2012 closed) pulls Friday 26 October into the month-end set after the fact. The scheduled-calendar fix changes the ex-month-end development mean from −0.99 bp (n=8) to −0.17 bp (n=9). It stays negative (`AUDIT.md:12`). Contract choice that peeks at the exit date changes 0 of 50 primary events.

Development and validation were fixed before the results (`README.md`, `configs/holdouts.toml`). Both windows sit inside Wang and Zhao's sample through 2023. The holdout was not run. That discipline is clean.

The pre-registered family is 30 cells with a Holm correction. Gemini finds two development Holm survivors; neither persists in validation. Codex logged 373 variants and Grok 204, including order sizes other than USD 3k. The paper does not say so. The rejection does not depend on picking a winner. The phrase "every cell" does: the quoted triple is three New York cells, and the audit's own sentence says "every ny cell," not every cell.

Costs are the desk's all-in round trip at USD 3k DV01. The papers show only that size: no other size, no size cap. The required stress (one tick plus $2.50) is missing from both papers. In Codex it is still a rejection: development +2.036 bp, t 2.48; validation −0.549 bp, t −0.76 (`codex/REPORT.md:14–16`).

### Does the conclusion follow?

Yes on the decision. Validation mean is negative in every implementation, including Claude and the stress. The month-end account is the right one for this sample: 26 of 34 development days, and 12 of 16 validation days, fall in the last three sessions of the month (`gemini/REPORT.md:180–191`). On the primary rule the other days lose in both windows (−0.99 bp, n=8, t −0.56; −1.81 bp, n=4, t −2.19). Validation month-end days themselves earn about zero (+0.05 bp, t 0.05). That is the evidence. It does not need the New York t-statistics near −5, which are four losing days.

What is overstated or missing:

- "Four studies, the same numbers." Three match. Claude is close and rejects for the same reason.
- "No specification is positive." At least one registered ex-month-end cell is positive, with n=2 and a t near zero. "None passes the development gate" would be accurate.
- The results parenthetical is one clock, two of its development numbers are not in the study JSON, and n is omitted.
- 2019–2022 is written as if it were out of sample. It is the later part of Wang and Zhao's sample. The post-sample test is the unused holdout.
- "Released on the first business days of February, May, August and November" is too tidy. In Grok's event list, 17 of 34 development releases fall in those four months at all. The supported fact is that the entry day is usually a month-end day (26 of 34).
- Annual Sharpe is four times a year, not a daily-book Sharpe. The paper's label matches the studies. It should say that 0.91 is not close to a book that trades every day.
- Stress, the placebo, and the primary month-end split are computed and then left out. The placebo beats ordinary Mondays in development and does not in validation (`gemini/REPORT.md:169–176`).

### Recommendation: minor revision

Do not change the verdict, and do not run the holdout. Change the text:

1. Attribute +2.18 / 2.65 / $6,542 / 0.91 and −0.42 / −0.58 / −$1,253 / −0.29 to Codex, Grok and Gemini. Add Claude: 29 events, +2.27 bp, t 2.49, +$6,803; validation −0.41 bp, t −0.56, −$1,233. Same sign, same rejection.
2. Restore the pre-registered development bar, t < 1.5. Say development passes it and validation mean ≤ 0 is why REF-1 is rejected.
3. Replace the ex-month-end parenthetical with the primary split and its sample sizes: development month-end 26, +3.16 bp, t 3.68; other 8, −0.99 bp, t −0.56; validation month-end 12, +0.05 bp, t 0.05; other 4, −1.81 bp, t −2.19. State the 15-cell range (−2.15 to +0.73 bp in development, t at most 0.15; all 15 negative in validation, n=4). Delete "no specification is positive."
4. Say 2010–2022 is inside the academic sample, and that the holdout is the unused post-sample test.
5. Replace the February/May/August/November sentence with 26 of 34 development days in the last three sessions.
6. Add the stress row. If the audit's +0.32 and −0.51 stay, label them as scheduled-month-end New York cells from `AUDIT.md:30`, not as the registered family.
7. Make the same corrections in `website/signals/ref-1.md` and `papers/ref-1/paper.tex`.
