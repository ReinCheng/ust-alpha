# EXEC-1 Hostile Review (Antigravity, 2026-12-07)

## Executive Summary

EXEC-1 is cleanly engineered, passes all 18 unit tests (`uv run --locked pytest -q research/signals/EXEC-1/codex/test_exec1.py`), and pairs `P0` against `P1`/`P2` without gross look-ahead in the `bbo-1s` quote lookup. However, the headline result — that imbalance-gated resting (`P2`) saves `0.0261 bp` (`t = 36.92`, estimate) and `0.0300 bp` (`t = 31.37`, confirm) at USD 3k DV01 via passive spread capture — **overstates what is realizable in live alpha trading** for two blocking and five material reasons:

1. **Over half (54–58%) of P2's saving is 30-second order-book imbalance timing alpha, not passive spread capture.** On random-direction paired orders, `P2` harvests ~`0.016–0.017 bp` purely by crossing immediately when `side * I > 0.3` and waiting 30s when `side * I < -0.3`, even with zero passive fills. Any live signal positively correlated with top-of-book imbalance `I` forfeits the larger half of the saving.
2. **63–64% of credited passive contracts come from unrestricted trade-through fills** — where any 1-contract print strictly through `limit` (including `side == 'N'` unspecified-aggressor prints) fills all 44–46 remaining contracts with zero counterfactual market-impact check, and with no cancellation-model bracketing.
3. **Reported passive adverse selection (`~0.05 bp` at `+60s`) omits `~0.12 bp` of pre-fill adverse move** because `markout_tca.py` anchors on the fill-time 1s BBO (which has already shifted ~1 tick against the order on trade-through fills), collapsing fill-time spread capture to `~0.00 bp` and making `FINAL.md`'s saving explanation arithmetically inconsistent.
4. **Zero-latency `ts_recv` alignment** admits sub-millisecond trades matched on CME *before* `decision_ns` and ignores race-condition latency at `|I| > 0.3`.
5. **`t > 30` is inflated ~1.5×–2.2×** by antithetic Buy+Sell pairing at every identical clock (which cancels `±ΔM_30s` drift variance to zero on doubly missed clocks) and by ignoring multi-day volatility autocorrelation — and measures only sampling error conditional on the simulator, not model error.
6. **Sizing at 44–46 contracts** fits inside ZN L1 depth ~99.8% of the time, masking L2+ book-walk risk on P2's deadline crosses, resting-order footprint on thin quotes, and non-ZN/larger-book scaling.
7. **`FINAL.md`'s book-level claims overreach:** keeping `desk-v1` is fair, but claiming `desk-v1` sits "close to P2's modelled cost", that 30s rest is "free" for EOM-1 (which trades at 15:00 ET outside EXEC-1's window), and adopting P2 across "every non-event order" go beyond what EXEC-1 measured.

All quantitative checks below were verified against `research/signals/EXEC-1/codex/results.json`, `research/signals/EXEC-1/confirm/results.json`, direct execution of `codex/exec1.py` functions on synthetic tapes, and the existing test suite (no market data was read).

---

## Numbered Findings

### 1. [blocker] Over half (54–58%) of P2's headline saving is 30-second imbalance timing alpha, not passive spread capture, and erodes when live signals correlate with `I`

- **Evidence:**
  - `research/signals/EXEC-1/codex/exec1.py:277-280, 540-557` (both `side = +1` and `side = -1` simulated at every clock; `P2` crosses immediately when `side * imbalance > 0.3`, else rests 30s).
  - `research/signals/EXEC-1/codex/REPORT.md:34, 36, 65, 67` and `research/signals/EXEC-1/codex/results.json` (Estimate, 5-minute grid, USD 3k DV01): `P1-30s` saves `0.0119 bp` with `19.31%` passive contract share; `P2` saves `0.0261 bp` (**+0.0141 bp**, 2.18× larger) despite a **lower** passive contract share (`17.87%`, `77.20%` posted).
  - `research/signals/EXEC-1/confirm/REPORT.md:36, 38, 67, 69, 98` and `research/signals/EXEC-1/confirm/results.json` (Confirm, 5-minute grid, USD 3k DV01): `P1-30s` saves `0.0138 bp` with `22.40%` passive contract share; `P2` saves `0.0300 bp` (**+0.0162 bp**, 2.17× larger) despite a **lower** passive contract share (`20.74%`, `76.82%` posted).
- **Analysis:**
  - Because `P2` always completes 100% of the order by `t = 30s`, its price improvement over `P0` decomposes cleanly across three mutually exclusive contract buckets:
    1. *Immediate crosses (`side * I > 0.3`, `23.18%` confirm):* identical to `P0`, saving `0.0000 bp`.
    2. *Passive fills (`20.74%` confirm):* earn a full spread vs `P0` at `decision_mid`, but suffer realized cost at `+60s` equal to `-fill_markout_60s = +0.0554 bp` (`confirm/REPORT.md:98`) versus `P0`'s `+0.1167 bp` half-spread (zero expected drift on symmetric random-direction orders). Net passive saving = `0.2074 × (0.1167 − 0.0554) = 0.0127 bp` (42% of `0.0300 bp`; in estimate, `0.1787 × (0.1115 − 0.0407) = 0.0127 bp` at `+60s` or `0.0107 bp` at `+10s`, ~41–49% of `0.0261 bp`).
    3. *Deadline crosses (`side * I <= 0.3`, `56.08%` confirm):* account for the remaining **`+0.0173 bp` (58% of P2's headline saving)**!
  - Why? At every clock where `|I| > 0.3` (~46.4% of clocks), order-book imbalance forecasts a ~`0.075 bp` 30-second mid move in the direction of `I`. Under `P1-30s`, both Buy and Sell rest, so the `+0.075 bp` adverse drift on `side * I > 0.3` and the `-0.075 bp` favorable drift on `side * I < -0.3` cancel out. Under `P2`, the side with `side * I > 0.3` crosses at `t = 0` (avoiding the adverse drift) while the mirror side with `side * I < -0.3` waits 30s (harvesting the favorable drift even when unfilled). Comparing `P2` vs `P1-30s` directly proves this: dropping the `23.18%` `side * I > 0.3` orders from resting reduces passive share by `1.66 pp` (only `7.2%` conditional passive fill rate on those orders) yet *adds* `+0.0162 bp` (54.0% of P2's total saving in confirm; `54.3%` in estimate).
  - **Live-trading impact:** On a calibrated synthetic Monte Carlo (`82` days × `82` clocks, `σ_30s = 0.13 bp`, `μ_30 = 0.075 bp` when `|I| > 0.3`), a `P2-delay-only` policy with **0% passive fills** captures ~70% (`0.0171 bp`, `t = 16.7`) of P2's saving. Worse, when a real intraday signal agrees with `sign(I)` on `|I| > 0.3` with probability `0.80` / `0.90` / `1.00` (typical for flow/momentum/crowded-close strategies), P2's immediate-cross rate rises from `23%` to `38%–47%` and its saving collapses by **38%–72%**. Any alpha model already incorporating OFI/imbalance cannot double-count this `~0.017 bp`.
- **Suggested fix / test:**
  - Add a `P2-delay-only` benchmark policy (cross now if `side * I > 0.3`, else cross at `T = 30s` with zero passive fills) to separate imbalance timing alpha from passive spread capture.
  - Replay `P0`, `P1-30s`, `P2`, and `P2-delay-only` on **actual signal-signed trade logs** (e.g., INTRA-1, OFI-1b, EOM-1 decision timestamps and directions) rather than symmetric Buy+Sell pairs.

---

### 2. [blocker] Queue model credits 63–64% of passive contracts via unrestricted trade-through fills (including 1-contract and `side == 'N'` prints) with zero impact truncation and no cancellation bounds

- **Evidence:**
  - `research/signals/EXEC-1/codex/exec1.py:222-255` (`queue_fills`: `ahead = top.bid_qty` or `top.ask_qty`; `through = np.flatnonzero(side * (points - limit) < 0)` without aggressor or size check; `Fill(..., qty=left, price_points=limit, kind="through")`).
  - `research/signals/EXEC-1/codex/test_exec1.py:107-116` (explicitly tests a 1-contract `aggressor == 0` print filling all remaining contracts via `through`).
  - `research/signals/EXEC-1/codex/results.json` (Estimate, P2, USD 3k DV01): `passive_contracts = 207,335`, `trade_through_contracts = 131,936` (**63.63%** of passive contracts); `trade_rows_unspecified_side = 130,085` (`1.25%` of `10,374,424` trades).
  - `research/signals/EXEC-1/confirm/results.json` (Confirm, P2, USD 3k DV01): `passive_contracts = 125,644`, `trade_through_contracts = 79,640` (**63.39%** of passive contracts); `trade_rows_unspecified_side = 92,523` (`1.50%` of `6,157,103` trades).
  - `.claude/skills/execution-research/SKILL.md:84-85` ("Run all three cancellation bounds (`conservative`, `proportional`, `optimistic`) to bracket fill probability; never trust an optimistic-only fill model.").
- **Audit of each queue assumption:**
  1. *Joining at back of displayed depth (`ahead = bid_qty`/`ask_qty`):* Conservative at join (barring zero latency, Finding 4).
  2. *Trade-only depletion (`exec1.py:236-240`):* **Pessimistic at `limit`** — ignores cancellations ahead of us (stricter even than `queue_sim.py:176-178`'s `conservative` clamp `min(q_ahead, new_depth)`). On ZN, cancellations frequently clear queue ahead without trades, so trade-only depletion under-credits pure queue fills at `limit`.
  3. *Unrestricted trade-through fills (`exec1.py:234, 248-254`):* **Strongly optimistic for 44–46 contract orders.** Any 1-contract print strictly through `limit` instantly fills **100% of `left`** (up to 46 contracts) at `limit`, ignoring counterfactual size impact: if our 45-contract resting order had actually been on the bid, a 5-contract aggressive sell could fill at most 5 contracts and would never trade through `limit`. This explains why P2's `All passive %` barely drops from `20.8%` (10 contracts) to `20.5%` (44–46 contracts) in `confirm/REPORT.md:63, 69` (`98.1%` of passively touched 45-contract orders fill 100%!).
  4. *Unspecified-side (`side == 'N'`, `aggressor == 0`) prints:* Properly excluded from queue depletion at `limit` (`exec1.py:237`), **but accepted as full-size trade-through triggers (`exec1.py:234`)**. On CME MDP 3.0, `side == 'N'` occurs on implied spread legs and non-aggressor matches (`1.25%–1.50%` of tape); synthetic verification confirms a single 1-contract `aggressor == 0` print at `limit - 1 tick` fills all 45 contracts even with `ahead = 500` and zero contra-side volume at `limit`.
  5. *Holding queue when touch moves away and back (`exec1.py:985-993`):* Largely **faithful / slightly conservative** to CME Globex FIFO priority when the market moves favorably away and returns (resting limit retains time priority over new entrants behind it, and cancellations during the excursion are not credited). Conversely, ignoring quote-only crosses (opposing quote drops through `limit` purely on cancels without a trade) is mildly pessimistic.
- **Estimated inflation of the 21% passive fill rate:**
  - *Strict lower bound (no trade-through fills, trade-only FIFO behind initial depth):* P2 passive contract share falls from **`20.74%` to `7.59%`** (`46,004 / 605,824`) in confirm, and from **`17.87%` to `6.50%`** (`75,399 / 1,160,468`) in estimate — a **-13.1 pp (-63.4% relative)** drop.
  - Because trade-only depletion under-counts cancellations while unconstrained trade-through over-counts small sweeps and `side == 'N'` prints, the two biases partially offset on direction — **but the net bias is unmeasured**. Capping trade-through fills at counterfactual through-print volume and excluding `side == 'N'` prints could plausibly cut the 63% trade-through block by 20–50%, reducing 45-contract P2 passive share from `~21%` to **`~14–18%`** (and cutting the pure passive saving component by ~`0.002–0.004 bp`), whereas proportional cancellations at `limit` could push it back upward. Without MBO or L1 cancellation brackets, the `21%` figure has wide unquantified model error.
- **Suggested fix / test:**
  - Run `queue_sim.py`'s `conservative`, `proportional`, and `optimistic` L1 cancellation bounds on `bbo-1s` + `trades`, and validate the FIFO queue model directly against CME `mbo` order-by-order data (available from `2026-10-29` per `research/signals/PROCESS.md:330`).
  - Add a sensitivity run that (a) excludes `aggressor == 0` from `through`, and (b) caps trade-through fill quantity at cumulative through-price volume (`min(left, through_vol)`) rather than granting an unbounded 100% fill on a 1-contract print.

---

### 3. [material] Passive markout adverse selection (`~0.05 bp`) omits `~0.12 bp` of pre-fill adverse move, breaking `FINAL.md`'s saving arithmetic and hiding the winner's curse

- **Evidence:**
  - `research/signals/EXEC-1/codex/exec1.py:590-603, 622-673` (passes only `passive_pieces` to `markout_tca.py`, anchoring `mid0` on the backward-aligned `bbo-1s` snapshot at fill time `fill.time_ns`).
  - `.claude/skills/execution-research/scripts/markout_tca.py:503-525` (`fill_markout(h) + adverse_selection(h) = spread_capture = -side * (fill_px - mid0)`).
  - `research/signals/EXEC-1/confirm/REPORT.md:94-98` and `research/signals/EXEC-1/codex/REPORT.md:92-96`.
  - `research/signals/EXEC-1/FINAL.md:19-21` ("About 21% of orders fill passively. Passive fills pay adverse selection of about 0.05 bp by +60 seconds, so the gain is much less than a full half-spread.").
- **Analysis:**
  - By `markout_tca.py`'s exact identity, `spread_capture_at_fill = fill_markout_60s + adverse_selection_60s`. Evaluating this sum on `confirm/REPORT.md:94-98` (USD 3k DV01) gives:
    - `P1-5s`: `-0.0642 + 0.1166 = +0.0524 bp` (less than half of the `+0.1167 bp` half-spread)
    - `P1-15s`: `-0.0572 + 0.0704 = +0.0132 bp`
    - `P1-30s`: `-0.0558 + 0.0533 = -0.0025 bp` (**negative!**)
    - `P1-60s`: `-0.0508 + 0.0423 = -0.0085 bp` (**negative!**)
    - `P2`: `-0.0554 + 0.0541 = -0.0013 bp` (**negative!**)
  - A passive order resting at the decision touch should have `+0.1167 bp` spread capture vs `decision_mid`. It collapses to `~0.00 bp` (even negative) because 63–67% of passive fills are trade-throughs that happen *after* the prevailing 1s BBO has already shifted ~1 tick (`~0.118 bp` in mid) against our resting limit. Synthetic verification (`exec1._day_markouts` on a trade-through fill after a 1-tick BBO shift) confirms that a 2-tick total adverse move from `decision_mid` is reported as only 1 tick of `adverse_selection_60s` (50% understated) and `-0.5` tick of `spread_capture`.
  - **Two major distortions result:**
    1. *Spurious horizon decay in `REPORT.md`:* Reported `adverse_selection_60s` appears to fall nearly 3× from `0.1166 bp` (`P1-5s`) to `0.0423 bp` (`P1-60s`), while true total adverse selection from `decision_mid` to `t_fill + 60s` is **constant at `~0.17 bp`** across all four horizons (`P1-5s: 0.168`, `P1-15s: 0.171`, `P1-30s: 0.172`, `P1-60s: 0.171 bp` in confirm).
    2. *Inconsistent arithmetic in `FINAL.md:20-21`:* Passive fills vs `P0` earn a **full spread** (`0.2335 bp`, not a half-spread) before adverse selection, and lose **`~0.172 bp`** of total adverse selection from `decision_mid` (leaving `0.0613 bp` net saving per passive contract, or `0.2074 × 0.0613 = 0.0127 bp` across all orders). `FINAL.md` cites `0.05 bp` adverse selection — which equals `-fill_markout_60s = +0.0554 bp` (the net realized cost of passive fills, not total adverse selection!) only by coincidence because `spread_capture_at_fill ≈ 0`.
  - Additionally, `exec1.py:590-603` drops all aggressive and deadline-cross fills from `_day_markouts`, violating `execution-research/SKILL.md:73, 86-88` (split passive vs aggressive markouts and measure the winner's curse `missed_decision_markout - filled_decision_markout`).
- **Suggested fix / test:**
  - Report markouts anchored on **`decision_mid`** (`side * (M_{t_dec + h} - M_{t_dec})`) separately for (a) passively filled orders, (b) deadline-crossed (missed) orders, and (c) P2 immediate-crossed orders, plus the `adverse_selection_gap = missed_dec_mo - filled_dec_mo`.
  - Add a unit test in `test_exec1.py` asserting that `pre_fill_as + post_fill_as == total_as_from_decision` for a trade-through fill after a 1-tick BBO shift.

---

### 4. [material] Zero-latency `ts_recv` join leaks sub-millisecond trades matched before `decision_ns` and ignores reaction latency on `|I| > 0.3` crosses

- **Evidence:**
  - `research/signals/EXEC-1/codex/exec1.py:91-96, 231, 431, 440, 470, 541-557` (`quotes.asof` matches `ts_recv <= entry_ns`; `queue_fills` joins at `joined_ns = entry_ns` with `0 ms` latency and reads `trades.time_ns` = `ts_recv > entry_ns`; `cross_now` executes at `entry_ns` with `0 ms` latency).
  - `.claude/skills/execution-research/SKILL.md:81-83` and `scripts/queue_sim.py:567` (require explicit order-entry latency, default `5.0 ms`).
- **Analysis:**
  - **Pairing and 1-second quote causality check:** `P0` and `P2` are properly paired on `(day, decision_ns, side, size)` (`exec1.py:550-578`), and `bbo-1s` uses interval-end `ts_recv <= entry_ns` (no future-second quote updates leak into `imbalance_cross`). Common-support filtering (`exec1.py:530`) technically conditions on future deadline quotes being valid, though `audit` shows `0` clocks dropped in both windows.
  - **Two genuine timing leaks / latency omissions remain:**
    1. *`ts_recv` vs `ts_event` causality leak:* `exec1.py:440` checks `ts_event <= ts_recv`, yet `queue_fills` filters trades on `ts_recv > entry_ns` with zero latency. Any trade matched on CME *before* `entry_ns` (`ts_event < entry_ns`) whose packet arrived at Databento microseconds after `entry_ns` (`ts_recv > entry_ns`) is credited to our queue or triggers a trade-through fill (verified on synthetic tape).
    2. *Zero execution latency (`latency_ms = 0`):* Realizing P2's `|I| > 0.3` decision requires feed ingestion, signal evaluation, and CME order transit (typically `2–50 ms`). On the 23% immediate-cross branch, race-condition slippage hits both `P0` and `P2` (largely cancelling in `P0 - P2`), but on the 77% resting branch, latency pushes our order behind newly arriving quotes and forfeits early fills (`P1-5s` median first passive fill is just `1.55s` in both windows) as well as the fastest portion of 30s imbalance alpha.
- **Suggested fix / test:**
  - Introduce explicit `--latency-ms` (sensitivity grid: `5, 25, 100, 500 ms`): evaluate `imbalance_cross` at `decision_ns`, join the queue and execute `cross_now` at `entry_ns = decision_ns + latency_ns`, and filter resting fills strictly on CME `ts_event >= entry_ns` (never `ts_recv`).
  - Add a unit test verifying that a trade with `ts_event < entry_ns < ts_recv` cannot deplete queue or trigger trade-through.

---

### 5. [material] `t > 30` is inflated ~1.5×–2.2× by antithetic Buy+Sell pairing and unmodeled cross-day volatility persistence, and reflects zero model uncertainty

- **Evidence:**
  - `research/signals/EXEC-1/codex/exec1.py:524, 540, 787-799` (submits both `side = +1` and `side = -1` at every 5-minute clock; CR1 day-clustered SE in `_mean_bp`).
  - `research/signals/EXEC-1/codex/REPORT.md:36, 153-155` (`P2` 3k saving = `0.0261 bp`, `SE = 0.0007`, `t = 36.92`; low/mid/high vol savings = `0.0179 / 0.0262 / 0.0341 bp`).
  - `research/signals/EXEC-1/confirm/REPORT.md:38, 155-157` (`P2` 3k saving = `0.0300 bp`, `SE = 0.0010`, `t = 31.37`; low/mid/high vol savings = `0.0229 / 0.0310 / 0.0360 bp`).
- **Analysis:**
  - Day-clustered CR1 SEs properly account for within-day dependence across the 5-minute grid. However, `t = 36.92` / `31.37` is not credible as a measure of live-trading certainty for three reasons:
    1. *Antithetic variance cancellation:* Submitting both Buy and Sell at every identical clock forces the 30-second mid-price noise `±ΔM_30s` (`σ ≈ 0.13 bp`) to cancel identically (`-ΔM + ΔM = 0`) on every clock where both sides rest and miss (~55% of `P1-30s` clocks and ~54% of `P2` `|I| <= 0.3` clocks). In our calibrated synthetic Monte Carlo (`82` days × `82` clocks/day), drawing **one random side per clock** (still 82 orders/day, no antithetic pairing) inflates the day-clustered SE by **`1.56×`** (`t` falls ~36%). A real intraday sleeve trading 5–10 directional orders/day (e.g., INTRA-1 top-decile trades) has ~3–4× larger SE.
    2. *Cross-day autocorrelation ignored:* CR1 treats consecutive days as independent, yet P2's saving doubles from low to high volatility (`0.018` to `0.034 bp` estimate; `0.023` to `0.036 bp` confirm), and the mean saving jumped **`+0.0039 bp` (`3.2σ`)** between estimate and confirm as volatility cutoffs rose (`0.71/0.97` to `0.86/1.16 bp`). Under persistent AR(1) daily volatility, 5-day block clustering inflates SE by another **`~1.54×`** (combined **`~2.17×`** SE inflation vs EXEC-1's CR1 SE).
    3. *Sampling error vs model error:* Even divided by `2.2×`, simulated `t` remains ~`14–17`. High `t` only proves the replay mean is non-zero *inside this simulator* on `13,536–27,064` orders; structural biases (Findings 1–3) are an order of magnitude larger than the `0.001 bp` sampling SE.
- **Suggested fix / test:**
  - Report inference for (a) one randomly signed order per clock (breaking antithetic cancellation), (b) 5-day and 20-day Newey-West / block-clustered SEs on daily means, and (c) quantiles (`p05, p25, p50, p75, p95`) of daily mean savings.

---

### 6. [material] Sizing (44–46 contracts) fits inside ZN L1 ~99.8% of the time, hiding L2+ walk risk on deadline crosses, resting-order footprint, and non-ZN scaling

- **Evidence:**
  - `research/signals/EXEC-1/codex/exec1.py:201-219` (`cross_now`: fills `min(qty, depth)` at touch and caps all overflow at `+1 tick`), `290-292` (`DURATION = 6.3` fixed proxy), `519-521` (daily sizing from 08:00 ET mid -> 42–44 contracts estimate, 44–46 confirm).
  - `research/signals/EXEC-1/codex/results.json` and `research/signals/EXEC-1/confirm/results.json` (`P0` and `P2` cost at `10 contracts` vs `USD 3k DV01`).
- **Analysis:**
  - Comparing exact `P0` means at `USD 3k DV01` vs `10 contracts` gives `+0.00024 bp` (estimate: `0.11205` vs `0.11181`) and `+0.00048 bp` (confirm: `0.11712` vs `0.11665`). Dividing by one tick (`0.2230` / `0.2335 bp`) shows only **`0.11%–0.20%` of contracts** overflow L1 depth on regular-session non-event ZN (peaking at `0.43%` in 08:00 ET confirm).
  - However, this benign ZN average hides three real sizing risks:
    1. *Extra-tick cost hits P2 harder than P0:* `P2(3k) - P2(10)` cost is `+0.0006 bp` (estimate) and `+0.0010 bp` (confirm) — **>2× larger** than `P0(3k) - P0(10)` — reducing P2's saving at 3k vs 10 contracts (`-0.0003` / `-0.0005 bp`). Crossing 45 contracts at the 30s deadline after an adverse move encounters thinner touch depth, where `cross_now`'s flat **1-extra-tick cap** understates L2/L3 walking and quote fade.
    2. *Unmodeled resting footprint:* Showing 44–46 contracts on the thin side (`side * I < -0.3`) materially alters displayed touch size and market-visible imbalance `I`, creating adverse signaling and partial-fill truncation (Finding 2) that the replay ignores.
    3. *No stress for larger risk budgets or thinner roots:* `45` contracts on ZN does not test either scaled-up books (`PROCESS.md:196`) or thinner Treasury futures (`UB`, `ZB`, `TN`) where USD 3k DV01 is a much larger share of L1 depth. Fixed `DURATION = 6.3` also omits CTD duration drift across yield regimes (~±10% contract count).
- **Suggested fix / test:**
  - Replay `cross_now` against multi-level depth (`mbp-10` / `mbo`, available from `2026-10-29`) across a size ladder (`10, 45, 100, 250` contracts) and extend the measurement to `ZT, ZF, TN, ZB, UB`.

---

### 7. [material] `FINAL.md`'s book-level claims are only partly fair: keeping `desk-v1` is right, but "close to P2", "free for EOM-1", and book-wide adoption overreach

- **Evidence:**
  - `research/signals/EXEC-1/FINAL.md:18-22, 30-38`.
  - `research/signals/INTRA-1/README.md:10` (public statement: "the desk round trip (about 0.06 yield bp on ZN at USD 3k DV01)", i.e., `~0.03 bp` per order all-in).
  - `research/signals/EXEC-1/codex/REPORT.md:123-129` and `confirm/REPORT.md:125-131` (hourly cost tables; last clock `14:55 ET`).
- **Point-by-point audit:**
  1. **"It does not lower the verdict cost" (`FINAL.md:30-33`) — Fair conclusion, flawed justification.** Keeping `desk-v1` is conservative and correct, but asserting that `desk-v1` sits *"close to P2's modelled cost"* and that *"EXEC-1 says the desk's realised cost is plausible for a patient algorithm"* is contradicted by EXEC-1's own numbers. `P2`'s modelled cost is **`0.0860–0.0871 bp` per order BEFORE exchange, clearing, and platform fees** (~`0.172–0.174 bp` round trip ex-fees, ~`0.20+ bp` all-in) — nearly **3× higher** than the public `~0.06 bp` round-trip (`~0.03 bp/order`) figure cited in `INTRA-1/README.md:10`. EXEC-1 does not validate `desk-v1`; it exposes a large unexplained gap (different benchmark mid, passive-only/no-forced-cross execution, longer patience, or hidden-queue mechanics).
  2. **"Waiting costs alpha" (`FINAL.md:34-36`) — Fair in direction, understated in magnitude.** Beyond alpha decay on the `56%` of orders crossing at `t = 30s` (where even `0.10 bp` gross alpha with a 90s half-life loses `0.56 × 0.10 × (1 − 0.5^(30/90)) = 0.0115 bp`, erasing almost all of P2's pure passive saving), `FINAL.md` omits signal–imbalance correlation (Finding 1), which directly attacks the `~0.017 bp` imbalance-alpha half of P2's saving.
  3. **"For the slow sleeves (EOM-1 and similar), the 30-second rest is free" (`FINAL.md:35-36`) — Unsupported.** Daily-mark slow sleeves execute around **15:00 ET settlement** (or overnight `18:30/03:00 ET` for `ONI-1`), outside EXEC-1's `08:00–14:55 ET` sample (`exec1.py:511`). Even inside regular hours, P2's saving is smallest in `13:00–14:00 ET` (`0.024 bp` confirm vs `0.035 bp` at `09:00–11:00 ET`) and in low vol (`0.023 bp`), and EOM-1's month-end index-rebalancing flow is heavily one-sided into the close (crowding `side * I > 0.3` and making a 30s rest risky, not free).
  4. **"Use: the book's execution layer is P2 ... for every non-event order" (`FINAL.md:37-38`) — Overreaches scope.** Only **ZN** was tested (no other Treasury root, STIR, or spread). Also minor precision slip at `FINAL.md:18`: writes `|I| > 0.3` for "about 23% of orders" — `side * I > 0.3` is ~23%, whereas `|I| > 0.3` is ~46%.
- **Suggested fix / test:**
  - Restrict `FINAL.md`'s "Use" clause to daytime (`08:00–14:55 ET`) non-event **ZN** orders whose signal is uncorrelated with top-of-book imbalance.
  - Revise `FINAL.md:30-36` to state plainly that `P2` ex-fees (`0.087 bp/order`) sits well above `desk-v1` rather than "close to" it, and benchmark `P2` explicitly on `14:55–15:00 ET` and month-end sessions before claiming a free rest for EOM-1.

---

### 8. [minor] Calendar exclusions, duplicate trade rows, and confirm-report template defects

- **Evidence:**
  - `research/signals/EXEC-1/codex/exec1.py:312-319, 333-335`, `codex/REPORT.md:14`, `confirm/REPORT.md:16`: Hard-coding `required_clock = time(13)` excludes **11 (estimate) + 3 (confirm) real 11:30 ET Treasury coupon auction closes** from event exclusions, leaving auction minutes inside the "non-event" 11:00 ET hour.
  - `research/signals/EXEC-1/codex/exec1.py:1075`, `confirm/REPORT.md:14`: The tape-based half-day rule (`trades.time_ns[-1] < 14:55 ET`) keeps SIFMA cash-Treasury holidays when CME futures stay open past 14:55 with thin liquidity (e.g., Columbus Day `2026-10-12` and Veterans Day `2026-11-11` in confirm).
  - `research/signals/EXEC-1/codex/exec1.py:451`, `codex/REPORT.md:17`, `confirm/REPORT.md:19`: Audits `1,687` (estimate) and `927` (confirm) exact-duplicate trade rows across all 10 loaded columns (`~0.016%` of tape) and keeps them; synthetic testing confirms duplicate contra-side rows double-deplete the FIFO queue.
  - `research/signals/EXEC-1/confirm_exec1.py:120-123`, `confirm/REPORT.md:10, 14, 186-189`, `confirm/results.json:6`: The confirm report still reads `"Confirmation is pending and requires t ≥ 2 in both windows."`, `"Full closures fell on ."`, points reproduction to `codex/exec1.py`, and leaves `"confirm": null` in `confirm/results.json`.
- **Suggested fix / test:**
  - Drop `required_clock = time(13)` for coupon auctions so both 11:30 and 13:00 ET closes are excluded; add an explicit SIFMA-holiday flag/sensitivity; audit whether identical `(ts_event, sequence, price, size, side)` rows are vendor duplicates vs split fills before accumulating queue volume.
  - Fix the report template strings and `"confirm"` metadata field in future confirm-runner scripts (without mutating the frozen confirm artifacts).
