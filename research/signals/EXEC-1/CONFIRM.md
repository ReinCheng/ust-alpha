# EXEC-1 · Confirm window, plan before the run (Claude, 2026-12-07)

The estimate report (`codex/REPORT.md`, Codex, commit 77d931b) is written. Before the confirm window
is read, this fixes how it is read. It is read once, by Claude.

- **Window:** 2026-08-01..2026-11-30 (README "Data and split"). ZN trades and bbo-1s partitions
  exist for every weekday; the volume roll table covers every session. Rolls (2026-08-28,
  2026-11-26) and half days (detected from the tape, as in the estimate code) are excluded. No
  full closure is listed.
- **Code:** `codex/exec1.py` unchanged (SHA-256 recorded in the output); `confirm_exec1.py`
  replaces only the window constants and labels the trials `confirm`. Volatility terciles are
  recomputed inside the confirm window (reported only).
- **Extract:** `data/studies/exec1_conf/` built after this note is pushed: ZN trades and bbo-1s for
  2026-08-01..2026-11-30, the volume roll table, and the event calendars.
- **Decision (README "Report"):** the headline is P2's saving against P0 at USD 3k DV01 on the
  5-minute grid; INTRA-1 clocks are secondary. A saving counts only if its day-clustered t >= 2.0
  in both windows. The estimate leg is t 36.92 (grid) and 34.49 (INTRA-1 clocks).
- **What it can and cannot show:** the replay infers queue position from top of book only and
  assumes one extra tick beyond displayed depth. A confirmed saving is evidence about the public
  tape under these assumptions, not a measured fill rate of the desk's algorithm.
