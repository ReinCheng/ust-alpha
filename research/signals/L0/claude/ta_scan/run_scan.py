"""L0 batch 7 (TA-SCAN): every catalogue rule x bar size x {all, quiet} x {ZF, ZN, TN, ZB, UB}.

Pre-registration: ``research/signals/L0/batch_2026-12-07_ta.md``; rules: ``catalogue.md``; engine
semantics: ``INTERFACE.md`` next to this file. Development sessions only (2010-06-07..2018-12-31),
TN from 2016-01-11.

Run (from the worktree):
``USTALPHA_DATA_DIR=<extract l0b7> uv run --locked python
research/signals/L0/claude/ta_scan/run_scan.py [--families a|ab]``.

Writes next to this file (aggregates only, no price levels, no cost parameters):
``results_b7.json``, ``trials_b7_<contract>.jsonl`` (one file per contract, so that no file
exceeds 2 MB; per-trade means in bp, ``code`` = first 16 hex digits of ``code_sha256``) and
``REPORT_b7.md`` for the full family (A and B); ``--families a`` writes the same with the suffix
``_a`` (an interim run on families A only).

Multiple testing (pre-registration "Decision"): per contract the family is every setting (rule x
bar size x variant). Romano-Wolf stepdown and Hansen SPA on the daily net mean (stationary
bootstrap of sessions, mean block 5, 2,000 draws, seed 20261207) and Benjamini-Hochberg q from
the one-sided normal p of the Newey-West t (lag 5). A ZN setting passes to L1 only if it is
rejected by Romano-Wolf at 5% AND has a positive daily mean in at least 2 of 3 sub-periods AND a
mean gross per trade of at least 3x the desk round trip AND a validation MDE (four years at the
development session rate) at most its development daily mean.
"""

import argparse
import hashlib
import importlib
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
from ustalpha.ta import stats as tst
from ustalpha.ta.families_a import RULES as RULES_A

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
SIZES_AUX: Final = (5, 15, 30, 60)


# ---------------------------------------------------------------------------------------------
# Data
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


def aux_bars(root: str) -> dict[int, pd.DataFrame]:
    """A feature root's bars (front contract per session) at 1, 5, 15, 30, 60 minutes."""
    mins = tabars.minute_bars(tabars.front_only(load_raw(root), load_front(root)))
    out = {1: mins}
    for b in SIZES_AUX:
        out[b] = tabars.resample(mins, b)
    return out


def load_rules(families: str) -> tuple[dict[str, eng.RuleSpec], dict[str, str], str]:
    """Rules to run, rule -> family letter group (A/B), and a note on families B."""
    rules = dict(RULES_A)
    group = dict.fromkeys(RULES_A, "A")
    note = "families A only (interim run)"
    if families == "ab":
        try:
            mod = importlib.import_module("ustalpha.ta.families_b")
        except ImportError as e:
            msg = "families B requested but ustalpha.ta.families_b is not importable"
            raise ImportError(msg) from e
        rb: Mapping[str, eng.RuleSpec] = mod.RULES
        clash = set(rb) & set(rules)
        if clash:
            msg = f"rule IDs in both families: {sorted(clash)}"
            raise ValueError(msg)
        rules |= dict(rb)
        group |= dict.fromkeys(rb, "B")
        note = f"families A ({len(RULES_A)} rules) and B ({len(rb)} rules)"
    return rules, group, note


# ---------------------------------------------------------------------------------------------
# One root
# ---------------------------------------------------------------------------------------------


def setting_stats(res: eng.SettingResult, rt: float) -> dict[str, Any]:
    """Per-setting aggregates (yield bp at USD 3k DV01 per order)."""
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


def run_root(root: str, families: str) -> dict[str, Any]:
    """Every setting on one root: aggregates and the daily net matrix (sessions x settings)."""
    rules, _, _ = load_rules(families)
    cost = desk_cost.parse((DATA_DIR / "desk_cost.toml").read_text())
    rt = cost[root].round_trip_bp(DECISION_K)
    aux = {"ES": aux_bars("ES")} if families == "ab" else {}
    market = eng.build_market(root, load_raw(root), load_front(root), load_calendars(), rt,
                              start=START.get(root), aux=aux)  # fmt: skip
    keys: list[str] = []
    out_stats: dict[str, dict[str, Any]] = {}
    cols: list[np.ndarray] = []
    days: list[date] = []
    for rid, spec in rules.items():
        for b in spec.bar_sizes:
            for v, res in eng.run_rule(spec, market, b).items():
                key = f"{rid}/{b}m/{v.value}"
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


def family_letter(rid: str) -> str:
    """Catalogue family of a rule ID (T, R, V, U, S, M, X, I, K, P)."""
    return rid[0]


def gross_map(by_root: Mapping[str, Mapping[str, Any]], variant: str) -> pd.DataFrame:
    """Trade-weighted mean gross per trade (bp) by family x bar size (rows) and contract."""
    rows = []
    for root, rr in by_root.items():
        for key, st in rr["settings"].items():
            rid, bar, var = key.split("/")
            if var != variant or not st["trades"]:
                continue
            g = st["gross_per_trade_bp"] * st["trades"]
            rows.append({"family": family_letter(rid), "bar": bar, "root": root, "g": g,
                         "n": st["trades"]})  # fmt: skip
    df = pd.DataFrame(rows)
    agg = df.groupby(["family", "bar", "root"], sort=False)[["g", "n"]].sum()
    ratio = (agg["g"] / agg["n"]).rename("gross").reset_index()
    tab = ratio.pivot_table(index=["family", "bar"], columns="root", values="gross", sort=False)
    return tab.reindex(columns=[r for r in ROOTS if r in tab.columns])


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


TOP_HEAD: Final = ["setting", "trades/day", "gross/trade", "net/trade", "hit", "daily net t",
                   "gross t (daily)", "sub-periods +", "RW p", "q", "gross >= 3x RT",
                   "MDE <= mean"]  # fmt: skip
FAM_HEAD: Final = ["contract", "settings", "RW rejections (5%)", "BH q <= 0.10", "SPA p (best)",
                   "best setting by t", "passes all rules"]  # fmt: skip


def _t_key(kv: tuple[str, Mapping[str, Any]]) -> float:
    t = kv[1]["daily_net_t"]
    return -t if t is not None and math.isfinite(t) else math.inf


def write_report(res: Mapping[str, Any], path: Path, suffix: str) -> None:
    """Short markdown report: decision, top 20 ZN settings, gross maps, family counts."""
    by_root = res["by_root"]
    zn = by_root[DECISION_ROOT]["settings"]
    title = "# L0 batch 7: TA-SCAN on bars (Claude, agent A)"
    lines = [
        title + (" - interim, families A only" if suffix else ""),
        "",
        f"Run `{RUN_ID}`, 2026-12-07. Pre-registration "
        "`research/signals/L0/batch_2026-12-07_ta.md`; rules "
        "`research/lit/technical_analysis/catalogue.md`; engine semantics `INTERFACE.md`. "
        f"Extract `l0b7`, development sessions only ({DEV_START}..{DEV_END}; TN from 2016-01-11). "
        f"{res['families_note']}. Units: yield bp per trade or per day at USD 3k DV01 per order "
        f"(`{COST_ID}`, two orders a trade). Code `run_scan.py` and `src/ustalpha/ta/` "
        "(hash in the results JSON).",
        "",
        f"**Decision: {res['decision']['text']}**",
        "",
        "## Family tests per contract",
        "",
        _row(FAM_HEAD),
        _row(["---"] * len(FAM_HEAD)),
    ]
    for root, rr in by_root.items():
        f = rr["family"]
        npass = sum(1 for s in rr["settings"].values() if s["passes"])
        lines.append(
            _row(
                [
                    root,
                    f["n_settings"],
                    f["rw_rejections"],
                    f["bh_q_le_010"],
                    _fmt(f["spa_p_best"], signed=False),
                    f["spa_best_setting"],
                    npass,
                ]
            )
        )
    zero = {r: sorted(k for k, s in rr["settings"].items() if not s["trades"])
            for r, rr in by_root.items()}  # fmt: skip
    if any(zero.values()):
        txt = "; ".join(f"{r} {len(v)} ({', '.join(v)})" for r, v in zero.items() if v)
        lines += ["", "Zero-trade settings (kept in the family, untestable: no variance): " + txt]
    if res["decision"]["leads"]:
        leads = ", ".join(res["decision"]["leads"])
        lines += ["", f"Leads (fail on ZN, RW-rejected on two other contracts): {leads}"]
    lines += [
        "",
        "## Top 20 ZN settings by daily net t",
        "",
        _row(TOP_HEAD),
        _row(["---"] * len(TOP_HEAD)),
    ]
    for k, s in sorted(zn.items(), key=_t_key)[:20]:
        lines.append(
            _row(
                [
                    k,
                    f"{s['trades_per_day']:.2f}",
                    _fmt(s["gross_per_trade_bp"]),
                    _fmt(s["net_per_trade_bp"]),
                    _fmt(s["hit_rate_net"], 2, signed=False),
                    _fmt(s["daily_net_t"], 2),
                    _fmt(s["daily_gross_t"], 2),
                    f"{s['subperiods_positive']}/3",
                    _fmt(s["rw_p"], 3, signed=False),
                    _fmt(s["q_bh"], 3, signed=False),
                    _fmt(s["gross_ge_3x"]),
                    _fmt(s["mde_ok"]),
                ]
            )
        )
    for variant in ("all", "quiet"):
        gm = gross_map(by_root, variant)
        head = ["family", "bar", *gm.columns]
        lines += [
            "",
            f"## Gross map, {variant} hours: trade-weighted mean gross per trade (bp)",
            "",
            _row(head),
            _row(["---"] * len(head)),
        ]
        for (fam, bar), row in gm.iterrows():
            lines.append(_row([fam, bar, *(_fmt(float(v)) for v in row)]))
    gx = res["gross_summary"]
    ge3 = ", ".join(f"{r} {gx[r]['ge_3x']}/{gx[r]['n']}" for r in gx)
    pos = ", ".join(f"{r} {gx[r]['positive']}/{gx[r]['n']}" for r in gx)
    gt2 = ", ".join(f"{r} {gx[r]['gross_t_ge_2']} ({gx[r]['gross_t_le_m2']})" for r in gx)
    lines += [
        "",
        "## Gross edge, all settings",
        "",
        f"Settings with mean gross per trade >= 3x the round trip: {ge3}. Settings with positive "
        f"mean gross: {pos}. Settings with daily gross NW t >= 2 (<= -2): {gt2}. Largest ZN gross "
        f"per trade among settings with at least 1,000 trades: {res['best_gross_zn']}.",
    ]
    path.write_text("\n".join(lines) + "\n")


def trials_rows(root: str, rr: Mapping[str, Any], code: str) -> list[dict[str, Any]]:
    """One row per metric per setting of one contract; ``code`` = 16 hex digits of the hash.

    Metrics: trades, gross_bp, net_bp (per-trade means), daily_net_t, rw_reject, q_bh.
    """
    rows = []
    units = {"trades": "count", "gross_bp": "bp", "net_bp": "bp", "daily_net_t": "t",
             "rw_reject": "pass", "q_bh": "q"}  # fmt: skip
    n_days = rr["eligible_sessions"]
    for key, st in rr["settings"].items():
        rid, bar, var = key.split("/")
        cand = f"TA/{rid}/{bar}/{var}/{root}/l0b7"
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
    ap.add_argument("--families", choices=("a", "ab"), default="ab")
    ap.add_argument("--workers", type=int, default=5)
    args = ap.parse_args()
    suffix = "_a" if args.families == "a" else ""
    _, group, note = load_rules(args.families)
    with ProcessPoolExecutor(max_workers=args.workers) as ex:
        futs = {r: ex.submit(run_root, r, args.families) for r in ROOTS}
        by_root = {r: f.result() for r, f in futs.items()}
    zn = by_root[DECISION_ROOT]["settings"]
    passed = sorted(k for k, s in zn.items() if s["passes"])
    leads = []
    for k, s in zn.items():
        if s["passes"]:
            continue
        others = sum(1 for r in ROOTS if r != DECISION_ROOT and k in by_root[r]["settings"]
                     and by_root[r]["settings"][k]["rw_reject"])  # fmt: skip
        if others >= 2:
            leads.append(k)
    if passed:
        text = f"{len(passed)} ZN setting(s) pass to L1: {', '.join(passed)}."
    else:
        rw = by_root[DECISION_ROOT]["family"]["rw_rejections"]
        text = (f"no ZN setting passes; TA-SCAN stops at L0 ({rw} ZN settings rejected by "
                "Romano-Wolf at 5%).")  # fmt: skip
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
    big = [(k, s) for k, s in zn.items() if s["trades"] >= 1000]
    bk, bs = max(big, key=lambda kv: kv[1]["gross_per_trade_bp"])
    best_gross = (f"{bk} at {bs['gross_per_trade_bp']:+.3f} bp ({bs['gross_over_round_trip']:.2f}x "
                  f"the round trip, {bs['trades']} trades)")  # fmt: skip
    res = {
        "run_id": RUN_ID,
        "sample": SAMPLE,
        "window": [DEV_START.isoformat(), DEV_END.isoformat()],
        "cost_id": COST_ID,
        "order_size_usd_k_dv01": DECISION_K,
        "code_sha256": code_hash(),
        "families_note": note,
        "rule_groups": group,
        "multiple_testing": {"draws": DRAWS, "mean_block_sessions": MEAN_BLOCK, "seed": SEED,
                             "alpha": ALPHA, "fdr": FDR, "nw_lag": tst.NW_LAG,
                             "studentised": "NW se of each setting, original sample"},
        "units": "yield bp per trade or per day at USD 3k DV01 per order; USD = 3,000 x bp",
        "decision": {"text": text, "passed": passed, "leads": sorted(leads)},
        "gross_summary": gross_summary,
        "best_gross_zn": best_gross,
        "by_root": by_root,
    }  # fmt: skip
    res = _clean(res)
    (OUT / f"results_b7{suffix}.json").write_text(json.dumps(res, separators=(",", ":")) + "\n")
    for root, rr in res["by_root"].items():
        rows = trials_rows(root, rr, res["code_sha256"][:16])
        with (OUT / f"trials_b7{suffix}_{root}.jsonl").open("w") as f:
            f.writelines(json.dumps(row) + "\n" for row in rows)
    write_report(res, OUT / f"REPORT_b7{suffix}.md", suffix)
    sys.stdout.write(text + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
