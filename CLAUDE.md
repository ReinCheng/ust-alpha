@AGENTS.md

Claude is the orchestrator for this project: plan, write briefs, dispatch workers with the ai-fleet skill, verify their output, run backtests, and make final calls.

## Git sync (user requirement)
Remote: `origin` = github.com/ReinCheng/ust-alpha (public; owner decided 2026-12-03 to keep it public). Keep it up to date:
- After every completed step (new skill/script, merged worker output, signal result, trials.csv update), commit and push: `git add -A && git commit -m "<what changed>" && git push`.
- End each work session with a clean `git status` and nothing unpushed (`git log origin/main..main` empty).
- Never commit `data/`, `runs/`, `.env`, or anything with keys/tokens. `git add -A` is safe only because `.gitignore` excludes vendor data and key files and the `scan-secrets` pre-commit hook blocks API keys: never bypass hooks (`--no-verify`), and read `git status` before each commit.
- Secrets live outside the repo (`~/.config/ust-alpha/secrets.env` or the environment), because AI workers can read the whole repo.
- If a hook rewrites files, re-add and commit again with the SAME message.

## Website (user requirement)
Every finished signal study gets a notebook AND a textbook-style page on the website
(`website/signals/<id>.md`, listed in `research/signals/registry.toml`): idea, data in, every
processing step, the decision rule, costs, results, robustness, kill criteria, how we got here,
reproduce. The repo is public and the site is public (GitHub Pages, `.github/workflows/pages.yml`):
never commit or publish vendor data, keys or local paths; only methods, aggregate statistics and
charts. `make site` must pass (strict) before pushing.

## How a signal is studied
`research/signals/PROCESS.md` is the single source for process, cost IDs, holdout identity, the
three status fields (stage, verdict, use), intake, publication and combination rules; do not restate
them here. Claude's own duties: write pre-registrations and briefs, run intake and reviews, run every
holdout once, write `FINAL.md` and `decision.json`, and keep the queue cards in `QUEUE.md` current.

## Python and style
Python 3.15 with uv; dependencies at current releases (floors in `pyproject.toml`, upgraded
2026-12-02 with `uv lock --upgrade`). Every agent writes modern code per `CONTRIBUTING.md` 2a;
skills live in `.claude/skills/` (`.agents/skills` is a symlink to it).

## Fleet roles
Claude orchestrates and keeps every AI busy in its lane: Codex codes and manages data; Grok searches
the web and X for ideas and runs studies; Gemini (Antigravity CLI) reviews and verifies with long
context; the Gemini desktop app runs Deep Research (always confirm its research plan before it
starts). Model floors and flags: `.claude/skills/ai-fleet/SKILL.md`.

## Current state (keep updated; context is finite)
- **PAUSED 2026-12-10 (owner).** Read `research/SUMMARY_2026-12-10.md` first: every family tested, what
  is alive, lessons, and the data that would reopen work. The website's Findings page is the textbook
  version (EN + zh). The book is CLOCKWF-1 alone (honest Sharpe about 0.9-1.2 on repaired calendars);
  BOOK-3 forward ledger from 2027-01-04 (Codex runner brief `research/briefs/forward_ledgers_codex.md`,
  not built yet). No auto-research rounds; a queue-aware execution algo on MBO data was judged a separate
  project. Old study worktrees were removed; their changed files are archived outside the repo
  (`~/Desktop/ust-alpha-archive/`). The notes below are history up to the pause.
- Research order and why: `research/signals/QUEUE.md`. Status of every signal: `research/signals/registry.toml`.
- The owner's target: an annual Sharpe of 2-3 earning about USD 3k a day. Since 2026-12-04 research
  may use more than USD 3k DV01 of risk (verdicts still judged at 3k per order; PROCESS.md section 3).
- Where things stand (2026-12-06, after the Fable reviews): synthesis `research/CONCLUSIONS.md` and
  the website Findings page; peer review `research/peer_review/` (PLAN, STATUS, referee reports,
  responses). Alive: FOMC-1 H1 validated (thin); EOM-1, EQS-1 (forward ledger) and OPS-1 (round 2
  and buyback holdout pending) watch. EMR-1 pre-registered 2026-12-06. OFI-1b closed (verdict watch,
  use none); GK-112C rejected 2026-12-06; ONI-1 rejected by its holdout 2026-12-06; everything else
  (AUC-1, GK-112, ZQ-1, SEAS-1, CRV-1, REF-1, XA-1, SEAS-2, fast-track studies) rejected or closed.
  Working papers 1-11, each refereed and revised (WP10-11 referees still to assign). Baskets are
  judged with every leg at USD 3k DV01 per order. The old "sum of sleeves" (about USD 550-600 a day
  at Sharpe about 1.0-1.1) is withdrawn; on full samples FOMC-1 gives about USD 170-195 a day at
  Sharpe 0.4-0.5. COMBO-1 not re-run: decide OFI-1b before its forward test starts 2027-01-04
  (`research/signals/COMBO-1/FORWARD.md` section 6). Breadth is the route.
- 2026-12-03: VOL-1 (option skew) H1 rejected by three studies (Grok and Antigravity queued);
  CARRY-1 (2s10s carry) pre-registered, first study rejects, Codex study running; COMBO-1 panel
  part 1 done (survivors uncorrelated), part 2 adds OFI-1b; Gemini DR#16 on combining weak signals
  (`research/lit/gemini_app/combining_2026-12-03.md`): equal risk on shrunk correlations, breadth
  over weighting. Candidate queue: `research/signals/QUEUE_proposal_2026-12-03.md`.
- 2026-12-05: results audit (`research/audit/results_audit_2026-12-05/`) applied in a19b68e: AUC-1
  now rejected (kill 2), SEAS-1b original holdout run is the record, SEAS-2c exploratory (holdout
  spent), ANN-1 passes round 1 on the literal pre-registration (L2, Grok and Antigravity pending).
  Rule M7: push each pre-registration before dispatch and log dispatch times in `runs/<key>_r1.log`.
  Every signal page carries a one-figure causal chain (`research/signals/<ID>/causal_map.toml`,
  `scripts/build_causal_maps.py`). Idea screen of the 931-row catalogue:
  `research/ideas/screen_2026-12-05/`. In study: OPS-1 (Claude passes L1), AUC-2, ONI-1 (L2),
  ANN-1 (L2), TAIL-1 and PRE-1 (Claude rejects, Codex pending).
- 2026-12-06: Fable 5.2 reviews of every studied signal (`research/audit/fable_review_2026-12-05/`,
  README index) applied: EOM-1 retirement rule (trailing 60-month mean net <= 0 at a December
  review) and EOM-2 dropped; GK-112C rejected; ZQ-1 half-tick cost (0.005) and no holdout was ever
  run; REF-1 reason is kill 2 (gain gone after 2018), figure uses 34 events; XA-1 gross edge is ZN's
  own reversal; FOMC calendar fixed (2020-03-15 emergency meeting, 2019-10-11 statement;
  `scripts/fetch_calendars.py` still mis-parses notation-vote blocks).
- 2026-12-07: all 14 L0 cards and TA-SCAN wave 1 (2,560 technical settings, Claude + Codex) dead;
  TA wave 2 (45 practitioner setups, `research/signals/L0/batch_2026-12-07_ta2.md`) running. Owner
  asked for a lead's plan: `research/STRATEGY_2026-12-07.md` (website Research > Where we go next):
  INTRA-1/2 walk-forward forecast is the main bet, then event sleeves, GAMMA-1/flow, RV with one
  cost, EXEC-1, sizing of survivors. OPS-1 round 2 chose R1 (Claude = Codex); EMR-1 red team weakens it.
- 2026-12-07 (owner): target is now a BOOK of many sleeves combined by an optimizer, Sharpe 2-3, about
  USD 5k a day (risk level analysed later). Design `research/BOOK_2026-12-07.md` (website Research >
  The book): sleeve admission on dev+val at a lower bar (t >= 1.0, mechanism, not concentrated,
  r < 0.3), the hard test moves to the pre-registered book's holdout and forward ledger; v1 optimizer
  equal risk + shrunk correlation + netting. Sleeve ledger being built (`src/ustalpha/book/`,
  `research/book/ledger.md`). INTRA-1 pre-registered (`research/signals/INTRA-1/README.md`).
- 2026-12-07 later: INTRA-2 (event-minute forecast) rejected by holdout A (IC 0.024, t 0.55 at 30m);
  FPUT-1 rejected at the development gate; GAM-1 dead at L0; EMR-1 rejected by holdout; OPS-1 H1
  validated thin (book: EOM-1 ZF + OPS-1 H1). INTRA-1 money about 0 (IC ~0.02): holdout A next,
  plus EXEC-1 execution measurement (`research/signals/EXEC-1/README.md`). RV parked (spread data).
- 2026-12-07 end of day: INTRA-1 closed (holdout A IC pass without money, holdout B not confirmed)
  and INTRA-2 rejected: no forecast layer. Ledger v1.1 (two Antigravity reviews,
  `research/book/review_agy/`) admits EOM-1 only (dev Sharpe 1.25, val 0.99). BOOK-1 forward protocol
  (`research/book/FORWARD_BOOK-1.md`, revised after agy review): one sleeve = monitoring via COMBO-1;
  ledger starts when two sleeves meet the frozen joining rule. Outside evidence (DR#33 + Grok check) says Sharpe 2-3 needs breadth
  beyond US calendar events. Owner, 2026-12-07 evening: no G10 (US Treasuries, SOFR and ZQ only); desk
  client flow data is not available; the desk cost table is the only execution-cost data; yes to a
  passive-execution retest of the TA near misses (batch 14, `research/signals/L0/batch_2026-12-07_b14_passive.md`).
  Batch 13 (STIR trend and momentum on Eurodollar packs) rejected; STIR strip rebuilt (842b1bd).
  Batch 14 (passive-execution retest of the TA near misses) rejected: passive fills are adversely
  selected, so the TA lane is closed for standalone sleeves. DR#43 (calendar spreads, implied repo):
  the rules need cash CTD and repo data we do not hold; the futures-only roll residue is ROLL-2/RREV-1
  (rejected). Notebooks 13-36 added for 24 finished studies. Next: an untested-idea gap scan
  (`research/ideas/gap_scan_2026-12-07/`) and DR#44 (slow curve and fly sleeves) feed L0 batch 15.
- 2026-12-07 night: shared sleeve harness `src/ustalpha/screen/` (932e884; EOM proxy is its positive
  control). Batches 15-17 (slow sleeves on futures and public data): 17 cards screened, none passes L0
  or book admission; 15 still running. Direction memo `research/STRATEGY_2026-12-08.md`: stop new
  futures-only public-information cards; main bet is cash Treasury RV on the owner's daily CUSIP closes
  (Muse), then cash-futures basis, consensus-surprise data, and forced flows on new clocks.
  Cash data = FedInvest daily CUSIP prices 2019-2026 (`data/raw/fedinvest/manual_inbox/`); desk-v1 is the
  cost benchmark for cash and futures (orders up to about 10k DV01). Overnight 12-07: Grok out of
  balance (its web jobs moved to agy), Codex b15/b16 rerun after its quota reset; DR#46 (basis) started.
- 2026-12-08: FedInvest cash prices 2018-01..2026-12 ingested (0b98969). Cash lane opened: batch 18
  (`research/signals/L0/batch_2026-12-08_b18_cash.md`; cash windows dev 2018-20, val 2021-22, 2023+
  sealed) with engine `src/ustalpha/cashrv/`. CRES-1 (fitted-curve residual reversion) rejected at
  L0 (t 1.36 Codex, 1.45 Antigravity) but the mechanism is real; the futures hedge makes it a basis
  bet. Repaired 18b (after Antigravity's red-team review) and results-informed 18c (cash hedge) in study.
- 2026-12-08 (owner): 2023-2024 opened for research as the `recent` sample (futures and cash lanes);
  the shared seal is now 2025-01-01 (PROCESS section 4, `configs/holdouts.toml [shared_seal]`). OPS-1's
  unrun buyback holdout (from 2024-05-01) stays protected on its own footprint. Batches 18-23 (about 30
  cards on cash, basis, single-security flows, TIPS, bills, month-end variants, FOMC minutes): no new
  sleeve; EOM-1 unchanged (sizing by index extension and post-month-end reversal both rejected).
- Studies between pre-registration and FINAL are listed in `research/signals/in_study.toml` (shown
  on Home and Papers as "Studies in progress", with Chinese fields); move a study to
  `registry.toml` when its FINAL and page are written. Home page is styled as a paper's first page
  (owner, 2026-12-03: minimal, academic); keep it that way. Every English page has a Chinese
  counterpart in `website_zh/` (`make site` reports stale ones: update them in the same commit).
- Skill evaluations: `research/skills_eval/` (run with `scripts/skill_eval.py`; always run its
  `contamination` check before grading).
- Claude keeps a fuller checkpoint (running jobs, schedules, pending questions) in its own memory and
  updates both at every milestone.
