ROLE: quantitative researcher. You are one of four researchers (Codex, Grok, Gemini, Claude) who
study the SAME signal independently from the SAME brief and data. Claude compares the studies line by
line, critiques each one, and you revise once. Work at your maximum rigour.

SIGNAL: XMOM-1, equity-to-bond cross-asset momentum in Treasury futures. The pre-registration is
attached (`research/signals/XMOM-1/README.md`). Background: `research/lit/xmom1_psv_2020.md`
(Pitkäjärvi, Suominen and Vaittinen, JFE 2020, checked against the full text). H1 (decides): at each
calendar month's last Treasury Globex session, from the 14:55 New York marks, long ZF if ZF's
12-month return > 0 and ES's 12-month return < 0, short ZF in the mirror case, flat otherwise; fill
at the 15:00 mark; hold to the next month-end 15:00 mark; USD 3k DV01 per order. H1b (equity only):
long ZF if ES 12-month < 0, short if > 0. H1c: long ZF if ES 12-month < 0, else flat. Implement the
pre-registration exactly (marks, roll handling, windows, costs, statistics, the TSMOM and buy-and-hold
benchmarks, the regime table, the 10-test secondary family, kill criteria for H1, H1b and H1c).

YOUR WORKSPACE: this directory is your own git worktree. Write ONLY under
`research/signals/XMOM-1/<you>/` where <you> is codex, grok or gemini. Do not edit library code,
configs or anything else. Write EVERY file inside that folder: never the worktree root, never `/tmp`.
Never read `~/.config/`, `.env` files or anything outside this worktree except the data below. No
network. One command per shell call. INDEPENDENCE: do not read other researchers' folders under
`research/signals/XMOM-1/` or their git history.

DATA: `USTALPHA_DATA_DIR` points at the study extract (the REB-1 extract: sessions 2010-06-07 ..
2023-03-17; nothing from 2023-03-18 on is present; do not try to obtain it). Read it with
`ustalpha.studies.xmom1`: `bars_1m(root)` for ZT, ZF, ZN, TN, ZB, UB (front and second contract,
`is_front`; the old contract has NO bars on the day the front switches, so roll at 15:00 on the
session before the switch), `xbars_1m("ES")` (the previous day's most traded ES outright, 07:00-16:00
New York, one contract a day: chain returns inside one contract and never across a contract change),
`sessions()`, `manifest()`; `desk_cost.toml` in the extract directory is the desk's execution-cost
table (`ustalpha.eval.desk_cost.load`). Run Python with `.venv/bin/python <file>` (or
`uv run --locked python`).

CONVENTIONS:
- Desk cost at USD 3k DV01 per order (ZF; ZN for secondary 6). Never print or write the cost
  parameters. A change from flat to long or short is one order, long to short two, a roll of an open
  position two; a scaled position (secondary 9) pays |weight| x the 3k order cost. The stress is one
  tick + USD 2.50 per contract per round trip.
- Statistics per month; Newey-West lag max(floor(4(T/100)^(2/9)), 2); development and validation
  separately, never pooled. The last validation hold ends at the last 15:00 mark in the extract
  (2023-03-17): report it as a short month.
- Concentration lines beside every headline: best and worst month, mean without each, leave-one-out t
  range; by year. Holm one-sided for the secondary cells; deflated Sharpe across all your trials.
  Report H1 minus TSMOM (monthly difference, NW t) and the four-regime table (ZF sign x ES sign:
  months and mean ZF return in each) per window.
- Causality self-check: corrupt every price after each 14:55 signal mark and show the signals are
  unchanged. Returns never cross a contract roll. Check that no month drops silently (assert months =
  active + flat + listed exclusions).
- The repository is public: no raw prices in delivered files; monthly tables carry dates, positions,
  the signs of the signals and derived returns only.

DELIVER (all under `research/signals/XMOM-1/<you>/`): `study.py` (deterministic, causal, typed),
`results.json` (H1, H1b, H1c per window with desk net, gross, stress, months, active months, changes,
concentration, by year; benchmarks; the regime table; the 10 secondary tests with Holm p;
kill_criteria for each hypothesis; n_variants_evaluated), `REPORT.md` ((a) what you did and every
deviation; (b) results and your verdict on each kill criterion; (c) comparison with the paper's
Table 1 Panel B and §4.2; (d) data problems; (e) what you would change in round 2; (f) a
plain-language paragraph), and figures only if they explain a result.

SHARED CONVENTIONS (added 2026-12-04 from the round-1 review; they fix data handling, not results):
- C1 coverage: a missing mark never drops a month. A month-end mark falls back to the previous
  session with both marks; a roll falls back to the latest earlier session where both contracts
  have a 15:00 bar. List every substitution; exclude a month only if no earlier session qualifies.
- C2 ES chain: as registered (the move between an old ES contract's last close and the new one's
  first open is dropped, never bridged); you may report a bridged version beside it as a diagnostic.
- C3 first notice: report how many decisions before 2014 used an old-contract mark after first
  notice and the H1 result without them; the rule itself does not change.

STANDARDS: `CONTRIBUTING.md` and `AGENTS.md` bind. If a number looks too good, find the bug before
reporting it. Finish with `make format && make check` passing; delete scratch files you do not deliver.
