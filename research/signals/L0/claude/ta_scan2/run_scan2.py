"""L0 batch 8 (TA-SCAN wave 2): the 45 practitioner setups W01-W45 x {all, quiet} x 5 contracts.

Pre-registration: ``research/signals/L0/batch_2026-12-07_ta2.md``; rules
``research/lit/technical_analysis/grok/wave2.md``; order engine ``ustalpha.ta.orders`` on the
batch-7 ``engine.Market``; rules ``ustalpha.ta.families_c``. Development sessions only
(2010-06-07..2018-12-31), TN from 2016-01-11. The readings this run depends on are fixed in
``READINGS`` below; they were written before any return was computed and are copied verbatim
into the report.

Run (from the worktree):
``USTALPHA_DATA_DIR=<extract l0b7> uv run --locked python
research/signals/L0/claude/ta_scan2/run_scan2.py``.

Writes next to this file (aggregates only, no price levels, no cost parameters):
``results_b8.json``, ``trials_b8_<contract>.jsonl`` (candidate ``TA2/<rule>/<variant>/<contract>/
l0b7``; metrics as batch 7) and ``REPORT_b8.md``.

Multiple testing and decision: as batch 7 (``ta_scan/run_scan.py``) on a family of 45 rules x 2
variants = 90 settings per contract; the combined count with wave 1 (2,560 + 90 = 2,650) is
reported next to every result.
"""

import argparse
import hashlib
import json
import math
import sys
from collections.abc import Mapping
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from pathlib import Path
from typing import Any, Final

import numpy as np
import pandas as pd

from ustalpha.config import DATA_DIR
from ustalpha.eval import desk_cost
from ustalpha.ta import bars as tabars
from ustalpha.ta import engine as eng
from ustalpha.ta import orders
from ustalpha.ta import stats as tst
from ustalpha.ta.families_b._core import tick_size
from ustalpha.ta.families_c import ADAPTED, GROUPS, RULES

OUT: Final = Path(__file__).resolve().parent
REPO: Final = OUT.parents[4]
RUN_ID: Final = "claude-r0-20261207"
COST_ID: Final = "desk-v1"
SAMPLE: Final = "development"
DECISION_K: Final = 3.0
ROOTS: Final = ("ZF", "ZN", "TN", "ZB", "UB")
DECISION_ROOT: Final = "ZN"
START: Final[dict[str, date]] = {"TN": date(2016, 1, 11)}
DEV_START: Final = date(2010, 6, 7)
DEV_END: Final = date(2018, 12, 31)
SEED: Final = 20261207
DRAWS: Final = 2000
MEAN_BLOCK: Final = 5.0
ALPHA: Final = 0.05
FDR: Final = 0.10
GROSS_MULTIPLE: Final = 3.0
WAVE1_SETTINGS: Final = 2560
SIZES: Final = (5, 30)

READINGS: Final = """\
## Readings fixed before any return was computed

Written on 2026-12-07 after the rules and their tests were finished and before this runner
computed any gross or net figure (only trade counts were looked at, to check that each rule
fires). They are a constant in `run_scan2.py` and are copied here unchanged.

### Engine (all rules)

1. **Clock.** Every rule decides on five-minute bars of its contract (W24 also on 30-minute bars)
   built from one-minute bars, all hours, front contract per session, never across a roll. A
   market order decided at the close of minute tau fills at the close of the minute starting at
   tau (batch 7). A stop order fills inside the first minute whose range reaches its level, at
   the **worse of the level and that minute's open**, plus one tick against the position (the
   pre-registration says "the stop price plus one tick"; a minute that opens through the level
   cannot fill at the level, so the open is used then). A stop is live from the minute after the
   one in which its level became known.
2. **Window.** An entry is taken only if it is decided on the session's own date between 08:20
   and 14:30 New York (for a stop: the start of its fill minute). W45 decides at 14:40 by its own
   clock and is exempt from the 14:30 cutoff (it cannot be tested otherwise). Everything is flat
   at 14:55 (as batch 7).
3. **Quiet variant = batch 7's engine.** Blocked windows [08:00, 09:00) and [09:30, 10:30) every
   day, [12:30, 13:30) on coupon-auction days, and from min(13:30, statement - 30 min) on FOMC
   days; an open position is closed at the start of each window. The batch-8 text says
   "09:55-10:05" but also "variants as wave 1", and wave 1 ran 09:30-10:30; the wave-1 engine is
   used unchanged (open doubt).
4. **Entries are events.** An entry outside the window or in a blocked window is dropped, not
   deferred; no trade is re-entered after a forced exit.
5. **Exits.** Protective stops and targets are checked on minutes starting at or after the entry
   fill; close-based exits on five-minute bars closing after the fill. A target is a one-minute
   touch of its level, exited by a market order (close of the next minute), so a stop touched in
   the same minute as the target is taken first. A market exit wins a tie with a stop that fills
   at the same time. "Stop at X" means a stop at the level; "beyond / above / below X" means one
   tick past it.
6. **Two-sided entries** (Stretch, W19, W17): the first stop to fill is the trade and, where the
   rule says so, the other becomes its protective stop; both reached in the same minute means no
   trade (the order inside the minute is unknown).
7. **Daily bars.** RTH bars 08:20-15:00 New York from one-minute bars, known after 15:00. Range-only
   statistics (NR4, NR7, Stretch, ten-day average range, IB width averages, 2BNR) use the root's
   front series across rolls; any comparison of price levels across sessions (inside day, hooks,
   80-20, Turtle Soup, Oops, smash day, Taylor, Camarilla, balance boxes, POCs, daily ADX/RSI)
   requires every session involved to be the same contract, else no trade.
8. **One trade per session per rule** unless the rule says otherwise. Re-entries: W14 (one, at the
   entry stop after a stop-out), W15 (one), W11 (at most two entries), W16, W34 and W37 (after
   each exit).
9. **Indicators.** W14 (ADX(14), EMA(20)) and W16 (stochastic 7/4/10) on all-hours five-minute bars
   of the contract segment, with a setup's cross, touch and fill in the same session. W44's daily
   ADX(12) / DI(28) and W15's daily RSI use only the contract's own RTH daily rows.

### Rule readings

- **Adapted (intraday form, flat 14:55):** W02 (next open in the source), W12 (trailing stop),
  W21, W22, W25 (judged at the next open).
- **W01-W09.** Stretch = ten-session mean of min(high - open, open - low) of prior RTH bars;
  stops at the 08:20-08:25 bar's range +/- Stretch from 08:25. W02 uses the RTH open +/- 0.80 x
  the ten-session mean range, no stop.
- **W10.** The 08:20-08:25 bar opens within one tick of one extreme and its range >= Stretch; buy at
  its close if it opened at the low (sell at the high); exit three hours after the fill, at the
  opposite Stretch stop, or 14:55.
- **W11.** Retracement of the range since the W01 breakout; decided at a five-minute close whose
  bar reached 3/8 but not 5/8; stop one tick beyond 5/8; at most two entries, the second only
  after a new extreme.
- **W13 80-20, literal.** Setup fractions exactly as `wave2.md` writes them (bullish setup: open in
  the bottom 20% and close in the top 20% of the range; the next session trades below the setup
  low, then a buy stop at that low). This may reverse the book's labelling (open doubt); it is
  not changed.
- **W14 Holy Grail.** Target = highest high from the cross bar to the bar before the first EMA
  touch; protective stop = pullback low up to the fill; the entry stop rolls while consecutive
  bars keep touching the EMA and is cancelled at the first bar that does not.
- **W15.** LBR/RSI = Wilder RSI(3) of the one-day RTH close change, previous session; the
  08:20-09:20 hour sets the stops; one re-entry.
- **W17.** The three-session overlap midpoint is a protective stop only if it lies on the losing
  side of the entry level.
- **W21** needs a run of one to three down RTH sessions (close strictly below open; a run of four
  or more does not qualify) just before the buy day; **W22** trades on the second session after
  the buy day.
- **W23** probe stop one tick beyond the probe extreme; **W24** stop on a five-minute close back
  inside; **W25** acts on the first five-minute bar only; **W26** stop at the failed extreme (no
  tick); **W27** POC / midpoint target as written.
- **W25 bar proxy** (the 14:30-15:00 bar's range does not overlap the 14:00-14:30 bar) is coded
  literally. On contiguous one-minute data adjacent half-hour bars almost always overlap, so the
  setup may never fire; it is then reported as a zero-trade setting, not repaired.
- **W31 naked POC.** `wave2.md`'s claim says the close back on the approach side is the reaction;
  its parenthetical says "short if the approach was from above". The claim is followed: approach
  from above and a close back above = long, from below = short (open doubt). The POC is naked if
  no minute printed it after yesterday's last RTH minute and before today's 08:20.
- **W32** anchors at the 08:30 bar on BLS 08:30 days (the extract's only 08:30 calendar) and at the
  14:00 bar on FOMC statement days (the literal 14:00, also before 2013 when some statements were
  at 12:30).
- **W33** two anchors (overnight high and low); the first signal of the session wins.
- **W34-W37** session VWAP and volume-weighted SD bands from 08:20; W35 targets are the literal
  asymmetric forms (long +1 sd, short -1 sd).
- **W38** London range = minutes from 08:00 London to 08:20 New York on the session date; exit
  11:30.
- **W42/W43** Camarilla from the previous RTH bar of the same contract (H3 = C + 1.1 x range / 4,
  H4 = C + 1.1 x range / 2, mirror; H5 = (H / L) x C, L5 = C - (H5 - C)).
- **W44** fades the gap back into the DI trend (the counted direction in `wave2.md`).
- **W45** sign of the 08:20-08:35 return (08:20 open to the close of the 08:34 minute), market
  order decided at the 14:40 close, flat 14:55; no filters.
"""


# ---------------------------------------------------------------------------------------------
# Data (as batch 7)
# ---------------------------------------------------------------------------------------------


def load_raw(root: str) -> pd.DataFrame:
    """One root's one-minute bars from the extract, sessions inside development only."""
    raw = pd.read_parquet(DATA_DIR / "bars_1m" / f"root={root}" / "part.parquet",
                          columns=list(tabars.RAW_COLS))  # fmt: skip
    sd = pd.to_datetime(raw["session_date"]).dt.date
    if sd.min() < DEV_START or sd.max() > DEV_END:
        msg = f"{root}: sessions outside development in the extract"
        raise ValueError(msg)
    return raw.assign(session_date=sd)


def load_front(root: str) -> dict[date, int]:
    """Session -> front instrument_id from ``rolls.parquet``."""
    r = pd.read_parquet(DATA_DIR / "rolls.parquet")
    rr = r.loc[(r["root"] == root) & r["front_id"].notna()]
    return dict(zip(pd.to_datetime(rr["session_date"]).dt.date,
                    rr["front_id"].astype(np.int64), strict=True))  # fmt: skip


def load_calendars() -> eng.Calendars:
    """FOMC, coupon auction and BLS calendars of the extract."""
    cal = DATA_DIR / "calendars"
    return eng.calendars_from_frames(
        pd.read_csv(cal / "fomc_events.csv", dtype=str),
        pd.read_csv(cal / "coupon_auctions_to_2018.csv", dtype=str),
        pd.read_csv(cal / "us_bls_0830.csv", dtype=str),
    )


# ---------------------------------------------------------------------------------------------
# One root
# ---------------------------------------------------------------------------------------------


def setting_stats(res: eng.SettingResult, rt: float) -> dict[str, Any]:
    """Per-setting aggregates (yield bp at USD 3k DV01 per order), as batch 7."""
    tr = res.trades
    g = tr["gross_bp"].to_numpy(dtype=float)
    net = tr["net_bp"].to_numpy(dtype=float)
    days = list(res.daily_net_bp.index)
    dn = res.daily_net_bp.to_numpy(dtype=float)
    dg = res.daily_gross_bp.to_numpy(dtype=float)
    nt = len(g)
    mean_g = float(g.mean()) if nt else math.nan
    sub = tst.subperiods(days, dn)
    return {
        "trades": nt,
        "trades_per_day": nt / len(days),
        "gross_per_trade_bp": mean_g,
        "net_per_trade_bp": float(net.mean()) if nt else math.nan,
        "gross_trade_t": tst.nw_t(g) if nt > 2 else math.nan,
        "hit_rate_net": float((net > 0).mean()) if nt else math.nan,
        "hold_median_min": float(np.median(tr["hold_min"])) if nt else math.nan,
        "long_share": float((tr["side"] > 0).mean()) if nt else math.nan,
        "daily_net_mean_bp": float(dn.mean()),
        "daily_net_t": tst.nw_t(dn),
        "daily_gross_mean_bp": float(dg.mean()),
        "daily_gross_t": tst.nw_t(dg),
        "usd_per_day": float(dn.mean()) * 1000.0 * DECISION_K,
        "gross_over_round_trip": mean_g / rt if nt else math.nan,
        "val_mde_daily_bp": tst.validation_mde(days, dn),
        "sub": {k: {"mean_bp": v["mean_bp"], "t": v["t"]} for k, v in sub.items()},
        "subperiods_positive": sum(1 for v in sub.values() if v["mean_bp"] > 0),
    }


def run_root(root: str) -> dict[str, Any]:
    """Every setting on one root: aggregates and family tests."""
    cost = desk_cost.parse((DATA_DIR / "desk_cost.toml").read_text())
    rt = cost[root].round_trip_bp(DECISION_K)
    market = eng.build_market(root, load_raw(root), load_front(root), load_calendars(), rt,
                              start=START.get(root), sizes=SIZES)  # fmt: skip
    om = orders.build_order_market(market, tick_size(root))
    keys: list[str] = []
    out_stats: dict[str, dict[str, Any]] = {}
    cols: list[np.ndarray] = []
    days: list[date] = []
    for rid, spec in RULES.items():
        for v, res in orders.run_order_rule(spec, om).items():
            key = f"{rid}/{v.value}"
            keys.append(key)
            out_stats[key] = setting_stats(res, rt)
            cols.append(res.daily_net_bp.to_numpy(dtype=float))
            days = list(res.daily_net_bp.index)
    x = np.column_stack(cols)
    ft = tst.family_test(x, draws=DRAWS, mean_block=MEAN_BLOCK, seed=SEED, alpha=ALPHA)
    for j, k in enumerate(keys):
        st = out_stats[k]
        st["rw_p"] = float(ft.rw_p[j])
        st["rw_reject"] = bool(ft.rw_reject[j])
        st["q_bh"] = float(ft.q_bh[j])
        st["gross_ge_3x"] = bool(st["gross_over_round_trip"] >= GROSS_MULTIPLE)
        st["mde_ok"] = bool(st["val_mde_daily_bp"] <= st["daily_net_mean_bp"])
        st["passes"] = bool(st["rw_reject"] and st["subperiods_positive"] >= 2
                            and st["gross_ge_3x"] and st["mde_ok"])  # fmt: skip
    return {
        "root": root,
        "sessions": len(market.sessions),
        "eligible_sessions": len(days),
        "first_session": days[0].isoformat(),
        "last_session": days[-1].isoformat(),
        "settings": out_stats,
        "family": {
            "n_settings": len(keys),
            "n_tested": ft.n_tested,
            "rw_rejections": int(ft.rw_reject.sum()),
            "bh_q_le_010": int(np.nansum(ft.q_bh <= FDR)),
            "spa_p_best": ft.spa_p,
            "spa_best_setting": keys[ft.spa_best] if ft.spa_best >= 0 else None,
        },
    }


# ---------------------------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------------------------


def _clean(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {str(k): _clean(v) for k, v in obj.items()}
    if isinstance(obj, list | tuple):
        return [_clean(v) for v in obj]
    if isinstance(obj, float | np.floating):
        f = float(obj)
        return None if not math.isfinite(f) else round(f, 4)
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.bool_):
        return bool(obj)
    return obj


def _fmt(v: Any, nd: int = 3, *, signed: bool = True) -> str:
    if v is None or (isinstance(v, float) and not math.isfinite(v)):
        return "n/a"
    if isinstance(v, bool):
        return "yes" if v else "no"
    if isinstance(v, float):
        return f"{v:+.{nd}f}" if signed else f"{v:.{nd}f}"
    return str(v)


def _row(cells: list[Any]) -> str:
    return "| " + " | ".join(str(c) for c in cells) + " |"


def _t_key(kv: tuple[str, Mapping[str, Any]]) -> float:
    t = kv[1]["daily_net_t"]
    return -t if t is not None and math.isfinite(t) else math.inf


def _label(key: str) -> str:
    rid = key.split("/", maxsplit=1)[0]
    return f"{key} (adapted)" if rid in ADAPTED else key


def group_gross(by_root: Mapping[str, Mapping[str, Any]], variant: str) -> pd.DataFrame:
    """Trade-weighted mean gross per trade (bp) by rule group (rows) x contract."""
    rows = []
    for root, rr in by_root.items():
        for key, st in rr["settings"].items():
            rid, var = key.split("/")
            if var != variant or not st["trades"]:
                continue
            g = st["gross_per_trade_bp"] * st["trades"]
            rows.append({"group": GROUPS[rid], "root": root, "g": g, "n": st["trades"]})
    df = pd.DataFrame(rows)
    agg = df.groupby(["group", "root"], sort=False)[["g", "n"]].sum()
    ratio = (agg["g"] / agg["n"]).rename("gross").reset_index()
    tab = ratio.pivot_table(index="group", columns="root", values="gross", sort=False)
    order = list(dict.fromkeys(GROUPS[r] for r in RULES))
    return tab.reindex(index=[g for g in order if g in tab.index],
                       columns=[r for r in ROOTS if r in tab.columns])  # fmt: skip


FAM_HEAD: Final = ["contract", "settings", "RW rejections (5%)", "BH q <= 0.10", "SPA p (best)",
                   "best setting by daily net t", "passes all rules"]  # fmt: skip
ZN_HEAD: Final = ["setting", "trades", "trades/day", "gross/trade", "net/trade", "daily net t",
                  "sub-periods +", "RW p", "q", "gross >= 3x RT", "MDE <= mean"]  # fmt: skip


def write_report(res: Mapping[str, Any], path: Path) -> None:
    """Markdown report: header, readings (verbatim), decision, tables."""
    by_root = res["by_root"]
    zn = by_root[DECISION_ROOT]["settings"]
    n_all = WAVE1_SETTINGS + len(zn)
    lines = [
        "# L0 batch 8: TA-SCAN wave 2, practitioner setups W01-W45 (Claude, agent C)",
        "",
        f"Run `{RUN_ID}`, 2026-12-07. Pre-registration "
        "`research/signals/L0/batch_2026-12-07_ta2.md`; rules "
        "`research/lit/technical_analysis/grok/wave2.md`; code `src/ustalpha/ta/orders.py`, "
        "`src/ustalpha/ta/families_c/` and `run_scan2.py` (hash in `results_b8.json`). Extract "
        f"`l0b7`, development sessions only ({DEV_START}..{DEV_END}; TN from 2016-01-11). Units: "
        f"yield bp per trade or per day at USD 3k DV01 per order (`{COST_ID}`, two orders a "
        f"trade). Family per contract: 45 rules x 2 variants = 90 settings; combined count with "
        f"wave 1: {n_all:,} settings per contract.",
        "",
        READINGS.rstrip(),
        "",
        "## Results",
        "",
        f"**Decision: {res['decision']['text']}**",
        "",
        f"### Family tests per contract (90 settings each; combined count with wave 1: {n_all:,})",
        "",
        _row(FAM_HEAD),
        _row(["---"] * len(FAM_HEAD)),
    ]
    for root, rr in by_root.items():
        f = rr["family"]
        best = min(rr["settings"].items(), key=_t_key)[0]
        npass = sum(1 for s in rr["settings"].values() if s["passes"])
        lines.append(_row([root, f["n_settings"], f["rw_rejections"], f["bh_q_le_010"],
                           _fmt(f["spa_p_best"], signed=False), best, npass]))  # fmt: skip
    zero = {r: sorted(k for k, s in rr["settings"].items() if not s["trades"])
            for r, rr in by_root.items()}  # fmt: skip
    if any(zero.values()):
        txt = "; ".join(f"{r} {len(v)} ({', '.join(v)})" for r, v in zero.items() if v)
        lines += ["", "Zero-trade settings (kept in the family, untestable: no variance): " + txt]
    leads = res["decision"]["leads"]
    lines += ["", "Leads (not rejected on ZN, RW-rejected on at least two other contracts): "
              + (", ".join(leads) if leads else "none") + "."]  # fmt: skip
    lines += [
        "",
        "### All 90 ZN settings by daily net t",
        "",
        "Per-trade figures in bp; t = Newey-West (lag 5) t of the daily net series; sub-periods "
        "2010-12, 2013-15, 2016-18.",
        "",
        _row(ZN_HEAD),
        _row(["---"] * len(ZN_HEAD)),
    ]
    for k, s in sorted(zn.items(), key=_t_key):
        lines.append(
            _row(
                [
                    _label(k),
                    s["trades"],
                    f"{s['trades_per_day']:.3f}",
                    _fmt(s["gross_per_trade_bp"]),
                    _fmt(s["net_per_trade_bp"]),
                    _fmt(s["daily_net_t"], 2),
                    f"{s['subperiods_positive']}/3",
                    _fmt(s["rw_p"], 3, signed=False),
                    _fmt(s["q_bh"], 3, signed=False),
                    _fmt(s["gross_ge_3x"]),
                    _fmt(s["mde_ok"]),
                ]
            )
        )
    for variant in ("all", "quiet"):
        gm = group_gross(by_root, variant)
        head = ["rule group", *gm.columns]
        lines += [
            "",
            f"### Gross by rule group, {variant}: trade-weighted mean gross per trade (bp)",
            "",
            _row(head),
            _row(["---"] * len(head)),
        ]
        for grp, row in gm.iterrows():
            lines.append(_row([grp, *(_fmt(float(v)) for v in row)]))
    gx = res["gross_summary"]
    ge3 = ", ".join(f"{r} {gx[r]['ge_3x']}/{gx[r]['n']}" for r in gx)
    pos = ", ".join(f"{r} {gx[r]['positive']}/{gx[r]['n']}" for r in gx)
    gt2 = ", ".join(f"{r} {gx[r]['gross_t_ge_2']} ({gx[r]['gross_t_le_m2']})" for r in gx)
    lines += [
        "",
        "### Gross edge, all settings",
        "",
        f"Settings with mean gross per trade >= 3x the round trip: {ge3}. Settings with positive "
        f"mean gross: {pos}. Settings with daily gross NW t >= 2 (<= -2): {gt2}.",
    ]
    path.write_text("\n".join(lines) + "\n")


def trials_rows(root: str, rr: Mapping[str, Any], code: str) -> list[dict[str, Any]]:
    """One row per metric per setting of one contract (metrics as batch 7)."""
    rows = []
    units = {"trades": "count", "gross_bp": "bp", "net_bp": "bp", "daily_net_t": "t",
             "rw_reject": "pass", "q_bh": "q"}  # fmt: skip
    n_days = rr["eligible_sessions"]
    for key, st in rr["settings"].items():
        rid, var = key.split("/")
        cand = f"TA2/{rid}/{var}/{root}/l0b7"
        vals = {"trades": st["trades"], "gross_bp": st["gross_per_trade_bp"],
                "net_bp": st["net_per_trade_bp"], "daily_net_t": st["daily_net_t"],
                "rw_reject": float(st["rw_reject"]), "q_bh": st["q_bh"]}  # fmt: skip
        for metric, v in vals.items():
            f = float(v) if v is not None else math.nan
            ok = math.isfinite(f)
            n = n_days if metric in {"daily_net_t", "rw_reject", "q_bh"} else st["trades"]
            note = "" if ok else "not computable (no trades or no variance)"
            rows.append({"candidate_id": cand, "run_id": RUN_ID, "sample": SAMPLE,
                         "metric": metric, "value": round(f, 6) if ok else None,
                         "unit": units[metric], "n_obs": int(n), "cost_id": COST_ID,
                         "code": code, "status": "ok" if ok else "failed",
                         "note": note})  # fmt: skip
    return rows


def code_hash() -> str:
    """sha256 over this script and the ta package sources (sorted paths)."""
    h = hashlib.sha256()
    files = [Path(__file__), *sorted((REPO / "src" / "ustalpha" / "ta").rglob("*.py"))]
    for f in files:
        h.update(f.read_bytes())
    return h.hexdigest()


def main() -> int:
    """Run the scan and write the outputs."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=5)
    args = ap.parse_args()
    with ProcessPoolExecutor(max_workers=args.workers) as ex:
        futs = {r: ex.submit(run_root, r) for r in ROOTS}
        by_root = {r: f.result() for r, f in futs.items()}
    zn = by_root[DECISION_ROOT]["settings"]
    passed = sorted(k for k, s in zn.items() if s["passes"])
    leads = []
    for k, s in zn.items():
        if s["rw_reject"]:
            continue
        others = sum(1 for r in ROOTS
                     if r != DECISION_ROOT and by_root[r]["settings"][k]["rw_reject"])  # fmt: skip
        if others >= 2:
            leads.append(k)
    rw = by_root[DECISION_ROOT]["family"]["rw_rejections"]
    if passed:
        text = f"{len(passed)} ZN setting(s) pass to L1: {', '.join(passed)}."
    else:
        text = (f"no ZN setting passes; TA-SCAN wave 2 stops at L0 ({rw} of 90 ZN settings "
                "rejected by Romano-Wolf at 5%).")  # fmt: skip
    gross_summary = {}
    for r, rr in by_root.items():
        st = rr["settings"].values()
        gross_summary[r] = {
            "n": len(rr["settings"]),
            "ge_3x": sum(1 for s in st if s["gross_ge_3x"]),
            "positive": sum(1 for s in st if s["trades"] and s["gross_per_trade_bp"] > 0),
            "gross_t_ge_2": sum(1 for s in st if s["daily_gross_t"] >= 2.0),
            "gross_t_le_m2": sum(1 for s in st if s["daily_gross_t"] <= -2.0),
        }
    res = {
        "run_id": RUN_ID,
        "sample": SAMPLE,
        "window": [DEV_START.isoformat(), DEV_END.isoformat()],
        "cost_id": COST_ID,
        "order_size_usd_k_dv01": DECISION_K,
        "code_sha256": code_hash(),
        "family": "45 rules x 2 variants = 90 settings per contract",
        "combined_settings_with_wave1": WAVE1_SETTINGS + len(zn),
        "adapted": sorted(ADAPTED),
        "rule_groups": GROUPS,
        "multiple_testing": {"draws": DRAWS, "mean_block_sessions": MEAN_BLOCK, "seed": SEED,
                             "alpha": ALPHA, "fdr": FDR, "nw_lag": tst.NW_LAG,
                             "studentised": "NW se of each setting, original sample"},
        "units": "yield bp per trade or per day at USD 3k DV01 per order; USD = 3,000 x bp",
        "decision": {"text": text, "passed": passed, "leads": sorted(leads)},
        "gross_summary": gross_summary,
        "by_root": by_root,
    }  # fmt: skip
    res = _clean(res)
    (OUT / "results_b8.json").write_text(json.dumps(res, separators=(",", ":")) + "\n")
    for root, rr in res["by_root"].items():
        rows = trials_rows(root, rr, res["code_sha256"][:16])
        with (OUT / f"trials_b8_{root}.jsonl").open("w") as f:
            f.writelines(json.dumps(row) + "\n" for row in rows)
    write_report(res, OUT / "REPORT_b8.md")
    sys.stdout.write(text + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
