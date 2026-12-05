# SPK-1 · Review of round 1 (Claude, 2026-12-05)

Two studies on the fast track (`PROCESS.md` section 2a): Claude (`claude/`) and Codex (`codex/`), each
blind to the other, from `research/briefs/signal_spk1_study.md`. Study level **L1**; Grok and
Antigravity are listed in `research/signals/pending_studies.toml`. H1 and H2 are judged separately
(pre-registration section 7).

## The two studies agree event by event

| | Codex | Claude |
|---|---|---|
| Chair items / H1 events / trades (m = 0 flat), development | 157 / 82 / 78 (4) | 157 / 82 / 78 (4) |
| Same, validation | 56 / 30 / 28 (2) | 56 / 30 / 28 (2) |
| H1 development: gross / **net** per eligible event (NW t) | +0.237 / **+0.143 (0.83)** | per trade +0.249 / **+0.150 (0.83)**; per event +0.143 (from `events.csv`) |
| H1 development 95% interval (net, per event) | [−0.195, +0.481] | (not reported) |
| H1 development without the best event (2010-08-27) | +0.066 | +0.069 (per trade) |
| H1 validation: **net** per event / per trade (NW t) | **+0.196** / +0.210 (0.45) | +0.210 per trade (0.45) |
| H1 − matched non-speech days (b), development (t) | **−0.021 (−0.09)** | **−0.029 (−0.12)** |
| H1 benchmark (b) net, development | +0.193 (143 replays, 138 dates) | +0.202 (147 days; gross +0.286, t 1.65) |
| H2 development: gross / **net** (NW t) | −0.083 / **−0.219 (−0.52)** | −0.083 / **−0.219 (−0.52)** |
| H2 validation net (NW t) | **−0.035 (−0.05)** | **−0.035 (−0.05)** |
| H2 − (b), development / validation | −0.383 / −0.570 | −0.383 / −0.57 |
| Stress `tick-v1`: H1 dev / val; H2 dev / val (per event) | −0.113 / −0.053; −0.507 / −0.309 | −0.119 / −0.057 (per trade); −0.507 / −0.309 |
| Holm one-sided p over {H1, H2}, development | 0.407 / 0.698 | 0.41 / 0.70 |
| Deflated Sharpe, 8 rules: H1 / H2 | 0.217 / 0.026 | 0.21 / 0.02 |
| Annual Sharpe, H1 dev / H2 dev | +0.23 / −0.17 | +0.23 / −0.18 |
| Impact (i), dev mean \|Δy\|, ZF / ZN (paper Chair: 5y 3.34, 10y 2.71) | 2.12 / 2.28 | 2.12 / 2.28 |
| Calendar (iii), 2017-2018: on calendar same date / same clock | 13 / 11 of 16 | 13 / 11 of 16 |
| S2 monetary-policy titles, development net (t; Holm p) | +0.541 per event, 47 / 44 (1.91; 0.169) | +0.578 per trade, 44 (1.94; 0.157) |
| Kill criteria, H1 / H2 | reject / reject | reject / reject |

Matching the two event tables on date, clock and kind: the same 82 + 30 H1 events and 82 + 30 H2
events, the same position at every event, and net per event equal to 5×10⁻⁵ bp (the rounding of
Claude's CSV). The scripts share no code.

Where they differ (none touches a gate):

- **Per event or per trade.** Claude reports H1 means over the 78 (28) trades; Codex over the 82
  (30) eligible events with the four (two) m = 0 flats scored zero. The pre-registration says "mean
  net per event" and counts 82 events; Codex's reading is the literal one, and `decision.json` uses
  it. The t statistics agree (0.83, 0.45).
- **Benchmark (b).** Codex keeps control dates inside the speech's own window and requires the
  latency bar to exist (seven development control attempts dropped); Claude does neither. 143 vs 147
  replays; gap −0.021 vs −0.029.
- **Secondaries.** The same convention difference (per event vs per trade) explains S2-S5: S2
  +0.541 × 47 = +0.578 × 44; S4 −0.113 × 173 = −0.124 × 157.
- **H2 split (v).** Claude splits every hold at 08:59 (nine end before 09:00); Codex reports the 78
  holds that span 09:00 and the four 08:30 exits (−2.26 bp gross) apart. The same reading: no
  pre-speech drift in either part.

## Critique

Both studies implement definitions 1-8 as written: cover-time items only, the blackout flag, the
[S − 5, S + 16] release window, the front contract of the session of S, P(t) strictly before t with
a five-minute look-back, entry one bar after the signal, 4× desk cost on orders in (S, S + 30], C1
marks for H2. Both corrupt every price after the exit (and after S + 15 for the signal) and see no
change in signal, position or P&L; both shift every speech time by +60 minutes and reconcile the
changed event set to the clock and release filters. No look-ahead.

1. **H1 is generic intraday continuation, not a speech effect.** The same rule at the same clock on
   matched non-speech days earns +0.20 bp net (gross +0.29, t 1.65); speech days earn +0.14 to
   +0.15. corr(m, the hold return) is +0.14 (dev) and +0.27 (val), not significant, and gross is
   flat across |m| terciles (+0.18, +0.31, +0.25). Speeches move prices (about 1.6 times matched
   days, testimony more than speeches, as in Swanson and Jayawickrema), but the direction after 15
   minutes says nothing extra about the next 104.
2. **Power was stated correctly.** The development sd is 1.95 bp an event (assumed about 2), so
   t 1.5 needed +0.32 bp (registered 0.33). The 95% interval [−0.20, +0.48] does not rule out an
   effect of that size; it rules out anything near the paper's impact. For H2 the sd is 3.9 bp
   (assumed 5): t 1.5 needed +0.64 bp; development is −0.22.
3. **H2: no pre-speech drift.** Development −0.22, validation −0.04, both below matched days; the
   overnight leg is negative and the morning leg small. Codex's release strata show that H2's
   positive cases are days with an 08:30 release or auction inside the hold (development +0.18 with,
   −0.40 without; validation +1.61 with, −0.86 without): what little H2 earns is data-day news, not
   speech anticipation.
4. **Concentration.** H1 development depends on Jackson Hole 2010-08-27 (+6.38; without it +0.07)
   and loses most on the 2013-05-22 taper testimony (−7.01). Validation +0.20 is one event
   (2022-06-17, +8.34; without it −0.09). Bernanke's 40 trades carry the development mean (+0.41,
   t 1.53); Yellen −0.19.
5. **Unscheduled FOMC statement days (both studies flag them; the registration does not exclude
   them).** Two validation events:
   - **2020-08-27, 09:10, Jackson Hole.** `fomc_events.csv` times the unscheduled statement (the
     revised framework) at 09:10, the speech's own clock. Had unscheduled statements been in
     definition 2a's list, the [S − 5, S + 16] window would have excluded it: the 15-minute signal
     measures the statement's reception, not the speech's. H1 lost −3.28 net there; without it H1
     validation is +0.34 per trade (+0.35 without both days). H2 +0.40.
   - **2019-10-04, 14:00.** `fomc_events.csv` times the statement at 11:00 (FRBSF database), outside
     H1's signal window but inside H2's hold (from 15:00 the session before to 14:30);
     `fomc_dates.csv` dates the same action 2019-10-11 ("October 4 (unscheduled)"). If nothing was
     public on 2019-10-04, the row's date is wrong; the calendar is left for the orchestrator to
     check (as the MMOM-1 review did for 2020-03-15/23). H1 +0.06, H2 +1.18.

   Neither day changes a verdict (development fails for both hypotheses), and validation can only
   veto. Any follow-up should add unscheduled statements (and every Board release at a clock) to the
   signal-window exclusion, as Claude proposes.
6. **Data notes.** Only cover times are traded; on 7 development trades the feed clock disagrees
   with the cover (−0.56 bp, noise at n 7). The cover time is an embargo time and testimony Q&A
   runs for hours after S. Pre-announcement of the clock (H2's assumption) can be checked only from
   2017-03 (about 80-85% at the same clock). Remarks without a prepared text and Reserve Bank
   presidents are absent. Codex notes that two benchmark-(b) candidate dates fall before the
   extract opens.
7. **Descriptive splits not to be chased.** Claude's long / short split (short trades +0.77, t 2.9;
   long −0.30) has no registered side hypothesis and lines up with the upward drift of development
   yields. Not a lead.

## Secondary family (development only; neither study counts any as a pass)

| test | Codex net (t; Holm p) | Claude net (t; Holm p) |
|---|---|---|
| S1 ZN in place of ZF | −0.044 (−0.21; 1.00) | −0.047 (−0.21; 1.00) |
| S2 monetary-policy titles | **+0.541 (1.91; 0.169)** | **+0.578 (1.94; 0.157)** |
| S3 testimony to S + 210 | −0.030 (−0.06; 1.00) | −0.032 (−0.06; 1.00) |
| S4 other Board members | −0.113 (−1.30; 1.00) | −0.124 (−1.24; 1.00) |
| S5 scaled by m / σ̃ | −0.023 (−0.18; 1.00) | −0.024 (−0.18; 1.00) |
| S6 pre-speech drift to P(S) | −0.117 (−0.31; 1.00) | −0.117 (−0.31; 1.00) |

**S2 is worth a separate pre-registration, not a pass.** Its title pattern was frozen before any
price was read, the gain is spread over all three Chairs (Bernanke +1.00, Yellen +0.28, Powell
+0.13), it survives dropping the best event (+0.41 to +0.44) and its leave-one-year-out t runs
1.32-2.87; it is positive at `tick-v1` too (+0.29). It does not survive Holm (0.16-0.17) and was
never compared with benchmark (b), which alone earns about +0.20 bp at those clocks, so the
speech-specific part may be +0.3 to +0.4 bp at most. Two conditions for any follow-up: (i) judge it
against matched non-speech days, not zero (Claude's round-2 point 3); (ii) its 2019-2022 validation
is **not blind**: both studies publish per-event H1 validation P&L and the titles are public, so
S2's validation number can be computed from these files. Its clean evidence would be the unread
2023-2026 window (declared for SPK-1, not run) and forward speeches. Expect about 20 events in
validation and about 15 in 2023-2026: low power.

## Kill criteria (both studies, `desk-v1`, USD 3k DV01 per order)

| | H1 | H2 |
|---|---|---|
| 1 development: mean net > 0 and NW t ≥ 1.5 | **fails**: +0.143 per event (+0.150 per trade), t 0.83 | **fails**: −0.219, t −0.52 |
| 1 Holm-adjusted p ≤ 0.067 | fails (0.41) | fails (0.70) |
| 2 validation mean net > 0 | passes (+0.196 per event; +0.34 without 2020-08-27) | **fails**: −0.035 |
| 3 exceeds benchmark (b) in development | would cap at watch: −0.021 / −0.029 | −0.383 |
| 4 development mean without the best > 0 | passes (+0.066 / +0.069) | fails (−0.352) |
| 5 L1 → L2 | not reached | not reached |
| **verdict** | **reject** | **reject** |

## What it teaches

- Chair speeches and testimony move Treasury futures about 1.6 times as much as the same clock on
  ordinary days, and testimony more than speeches: Swanson and Jayawickrema's impact result carries
  to futures in 2010-2022, at about two-thirds of their (ex-post selected) size.
- The move is priced within 15 minutes. Following it earns what following any 15-minute move earns
  at that clock; nothing is specific to the speech.
- Bonds do not drift up into Chair speeches the way they do into FOMC meetings (FOMC-1): the
  pre-speech window loses after cost and trails matched days.
- Other Board members (S4) add nothing: −0.11 bp an event over 157 trades.

## Privacy at intake

Removed (recorded in `intake_<agent>.json` under `redactions`, with the SHA-256 of the cleaned
files):

- `claude/events.csv`: column `stress_net_bp` (per-event `tick-v1` net; with the gross it gives the
  per-event tick cost, from which the entry price can be backed out). Per-event gross and desk net
  at USD 3k stay.
- `codex/results.json`: key `stress_bp` in all 693 per-event rows of the H1, H2 and secondary event
  tables (`intake_worker.py --strip-key '^stress_bp$'`; the file is re-serialised). Every aggregate
  stress statistic stays.

No desk-cost table parameter appears: both studies write per-event cost at USD 3k only (the owner's
rule of 2026-12-03). No price is in any file; the signal and hold columns are returns in price bps.
Both `study.py` files still write the removed fields when re-run. No tool caches were in either
folder.

## Decision

H1 and H2 **rejected** (H1: kill criterion 1, below benchmark (b); H2: kill criteria 1, 2 and 4; both
studies), use none. No round 2 (fast track: both reject in development). Stage stays *in review*
until Grok and Antigravity report; a pass in either reopens it. The holdout (2023-2026) stays
unspent. S2 (monetary-policy titles) is recorded as a candidate for its own pre-registration under
the two conditions above; it is not a pass. FINAL, registry and page follow after the Grok and
Antigravity studies.
