ROLE: quantitative researcher. You are one of up to four researchers (Codex, Claude, later Grok and
Gemini) who study the SAME signal independently from the SAME brief and data. Claude compares the
studies line by line, critiques each one, and you may revise once. Work at your maximum rigour.

SIGNAL: PFD-1, post-FOMC drift in ZN, signed by the meeting's 2-year move. The pre-registration is
attached (`research/signals/PFD-1/README.md`); read `research/signals/PROCESS.md` too (sections 2b
and 3 bind). Background: `research/signals/QUEUE_proposal_2026-12-05b.md` card 37, Brooks, Katz and
Lustig (NBER WP 25127, https://www.nber.org/papers/w25127), `research/signals/FOMC-1/README.md` (the
meeting window this study starts after) and `research/signals/TSM-1/README.md` (the rejected 1-month
ZT trend).

H1: for each scheduled FOMC statement (from 2010-06-23), the signal s is the ZT yield move from the
15:00 C1 mark of the last ZN grid session before the statement to the 15:00 C1 mark of the session
after it (positive = hawkish). Size w = clip(s / σ̃, −1, 1), where σ̃ is the median |s| of the 16 most
recent earlier scheduled meetings (at least 8). Hold −w × USD 3k DV01 of ZN from that 15:00 mark for
20 ZN grid sessions. Gross P&L is w × ZN's yield change over the hold, in yield bp with fixed
durations. A hawkish meeting means short ZN, and the trade gains if yields keep rising.

Implement the pre-registration exactly:
- scheduled meetings only, from `fomc_events()`;
- the per-root C1 grids and fallbacks, the single-contract daily returns and the roll at 15:00 on
  the session before a front switch (definitions 2-4);
- the meeting clock a, T*, e, x (definition 5);
- the rolling scale and the 8-meeting burn-in;
- the exclusions in their order, with a reason per meeting;
- the pro-rata desk cost and the `tick-v1` stress;
- windows by statement date;
- statistics on the per-meeting series, benchmarks (a)-(e), the diagnostics, the 6-test secondary
  family (the target-change list is fixed in definition 13), and kill criteria 1-5.

YOUR WORKSPACE: this directory is your own git worktree.
- Write ONLY under `research/signals/PFD-1/<you>/`, where <you> is codex, claude, grok or gemini.
- Do not edit library code, configs or anything else.
- Write EVERY file inside that folder: never the worktree root, never `/tmp`.
- Never read `~/.config/`, `.env` files or anything outside this worktree except the data below.
- No network. One command per shell call.
- INDEPENDENCE: do not read other researchers' folders under `research/signals/PFD-1/` or their git
  history.

DATA: `USTALPHA_DATA_DIR` points at the study extract. Every bar, roll and calendar row dated
2023-01-01 or later is physically absent. Do not try to obtain them, and do not read holdout-dated
rows of the calendars under `configs/`. Read the extract with `ustalpha.studies.pfd1`:
- `bars_1m(root)` for ZT, ZF, ZN, ZB: front and second contract, ALL hours, `is_front`. `ts` is the
  bar start in UTC; convert to New York time with DST;
- `rolls()`, `instruments()` (ticks, expirations), `sessions()`, `manifest()`;
- `fomc_events()`: statement dates before 2023 with `statement_et`, `scheduled`, `sep`,
  `press_conference_et`, as published, strings;
- `fomc_dates()`.

The extract's `quality.csv` lists vendor gaps. `desk_cost.toml` in the extract directory holds the
desk's cost per order at USD 3k DV01 for each root only:
`ustalpha.eval.desk_cost.load(...)[root].order_cost_bp(3.0)`. It refuses any other size; scale it
by |w| as definition 10 says. Run Python with `.venv/bin/python <file>` (or
`uv run --locked python`).

SHARED CONVENTIONS: `research/signals/PROCESS.md` section 2b binds (C1 coverage, ticks by id +
symbol + date, rolls). A missing mark is spanned by the next return and never drops a meeting by
itself.

CONVENTIONS:
- Desk cost: report desk-cost results ONLY at USD 3k DV01 per unit. Never print or write the cost
  value per order, results at any other order size, a by-size view, a size cap or a max-P&L size.
  Orders per meeting: entry and exit, plus two per roll, each |w| units. The stress is one tick +
  USD 2.50 per contract per round trip; a roll is one more round trip.
- Statistics on the per-meeting series ordered by statement date; Newey-West lag
  max(floor(4(T/100)^(2/9)), 2). Development and validation separately, never pooled.
- The post-liftoff development trades (2015-12-16..2018-12-19) are a gate (kill 2). The non-FOMC
  placebo (benchmark e) is a gate (kill 3). Neither is a robustness check.
- Concentration beside every headline: best and worst meeting, the mean without each, the
  leave-one-year-out t range; by year; hawkish and dovish meetings; the zero-lower-bound split.
- Holm one-sided for the secondary family; deflated Sharpe across all your trials.
- Causality self-check:
  - corrupt every price after each meeting's entry mark and show that s, σ̃, w and the meeting set
    are unchanged;
  - corrupt every price after each exit and show that the P&L is unchanged;
  - show that σ̃ never uses the current or a later meeting.

  Returns never cross a contract roll. No meeting drops silently: assert in-scope meetings = traded
  + flat + listed exclusions, and print the table by window and reason.
- The repository is public: no raw prices or volumes in delivered files. Event tables carry dates,
  sessions, contracts, s, σ̃, w, roll counts and derived yield changes and P&L only.
- Records: also write `research/signals/PFD-1/<you>/trials.jsonl`, one JSON object per evaluated
  variant and window:
  - `candidate_id`: `PFD-1/H1/base`, `PFD-1/S1/hawkish`, `PFD-1/S2/target-change`,
    `PFD-1/S3/long-hold`, `PFD-1/S4/zf`, `PFD-1/S5/zt`, `PFD-1/S6/statement-window`,
    `PFD-1/B/long-zn`, `PFD-1/B/zn-own-move`, `PFD-1/B/zt-trend21`, `PFD-1/B/placebo`,
    `PFD-1/D/sign-only`, `PFD-1/D/latency30`;
  - `run_id` (`<you>-r1-<yyyymmdd>`), `sample`;
  - `metric` (`net_bp_per_meeting`, `gross_bp_per_meeting`, `nw_t`), `value`, `unit`, `n_obs`;
  - `cost_id` (`desk-v1`), `code` (sha256 of your study.py), `status` (`ok` or `failed`), `note`.

DELIVER (all under `research/signals/PFD-1/<you>/`):
- `study.py`: deterministic, causal, typed;
- `results.json`:
  - H1 per window: desk net, gross, cost, stress, hawkish and dovish, concentration, by year, the
    zero-lower-bound and post-liftoff split;
  - benchmarks (b)-(e), with H1 − (c), H1 − (d) and H1 − (e) and their t;
  - the diagnostics, including the BKL-style slopes at 5, 10, 20 and 40 sessions and the
    hold-week decomposition;
  - the 6 secondary tests with Holm p;
  - `kill_criteria` with each verdict, `n_variants_evaluated`, the exclusion table;
- `events.csv`: one row per in-scope meeting: date, window, outcome or reason, sessions a/e/x,
  contracts, s, σ̃, w, roll count, ZN yield change, gross, cost, net;
- `trials.jsonl`;
- `REPORT.md`:
  - (a) what you did and every deviation;
  - (b) results and your verdict on each kill criterion;
  - (c) comparison with Brooks, Katz and Lustig Tables 2-4 (bp of drift per bp of surprise; the
    target-change and positive-surprise splits);
  - (d) data problems;
  - (e) what you would change in round 2;
  - (f) a plain-language paragraph;
- figures only if they explain a result.

STANDARDS: `CONTRIBUTING.md` and `AGENTS.md` bind. If a number looks too good, find the bug before
reporting it. Finish with `make format && make check` passing; delete scratch files you do not
deliver.
