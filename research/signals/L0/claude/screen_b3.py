"""L0 batch screen 3 (Claude): THR-2 on the development-only extract ``l0b1``.

Card and rules: ``research/signals/L0/batch_2026-12-06c.md`` (rules from ``batch_2026-12-06.md``).
Development sessions only (2010-06-07..2018-12-31); ES and ZN only.

Run: ``USTALPHA_DATA_DIR=<extract> .venv/bin/python research/signals/L0/claude/screen_b3.py``.
Writes ``results_b3.json`` and ``trials_b3.jsonl`` next to this file: aggregates only, no per-row
price levels, no ledger on disk.

Marks, returns, statistics, pass rules and the impulse path are those of the batch-1 screen
``screen.py`` (imported, its sha256 recorded beside this file's): the 15:00 New York mark is the
close of the 14:59 bar, else the last bar starting in 14:00..14:59 of the session; a return between
two marks is taken only within one ``instrument_id``.

Simulated portfolio (card THR-2). Sessions with both an ES and a ZN 15:00 mark, in order. At the
first one the stock weight is 0.6. At each later one both legs grow by their 15:00-to-15:00 return
since the previous such session (a contract change in a leg is a zero step, skipped and counted; a
session without both marks is not on this calendar, so the weight carries over it unchanged):
w' = w (1 + r_ES) / (w (1 + r_ES) + (1 - w)(1 + r_ZN)). A crossing is a session with
|w' - 0.6| > band; the portfolio then resets to 0.6 at that mark, otherwise w = w'. No calendar
reset. A crossing on one of the last three sessions of its calendar month (exchange calendar = every
session with any ES or ZN bar) is skipped as a trade but still resets the portfolio.

Trades. H1 (band 2 pp): at the crossing's ZN 15:00 mark, long ZN when the stock weight is above the
band (funds buy bonds), short when below; exit at the next ZN 15:00 mark, same contract only (else
skipped and counted). S1: the same rule with a 1 pp band (its own simulation and resets). S2: H1
held for three ZN-marked sessions (one contract throughout). Yield bp = side x 10^4 x return / 6.3;
net = gross minus two desk-v1 orders at USD 3k DV01 (``desk_cost.toml``; never written). Every
crossing and direction uses marks up to and including its own 15:00 mark only.
"""

import hashlib
import importlib.util
import json
import math
import sys
from collections.abc import Mapping, Sequence
from datetime import date
from pathlib import Path
from types import ModuleType
from typing import Any, Final

import numpy as np
import pandas as pd

from ustalpha.config import DATA_DIR
from ustalpha.eval import desk_cost


def _load_b1() -> ModuleType:
    path = Path(__file__).with_name("screen.py")
    spec = importlib.util.spec_from_file_location("l0b1_claude_screen", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


B1: Final = _load_b1()
marks = B1.marks
step_returns = B1.step_returns
yield_bp = B1.yield_bp
nw_t = B1.nw_t
n_eff = B1.n_eff
trade_stats = B1.trade_stats
rules = B1.rules
impulse_path = B1.impulse_path

OUT: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r0-20261206"
COST_ID: Final = "desk-v1"
SAMPLE: Final = "development"
DECISION_K: Final = 3.0  # USD k DV01 per order
DUR_ZN: Final = 6.3
STOCK_W: Final = 0.6
BAND_H1: Final = 0.02  # 2 percentage points of stock weight
BAND_S1: Final = 0.01
HOLD_S2: Final = 3  # sessions
LAST_EXCLUDED: Final = 3  # a crossing on the month's last three sessions is not traded
# Card pre-counts by band (pp -> crossings before the exclusion), for the count reconciliation.
CARD_PRECOUNTS: Final[dict[float, int]] = {2.0: 25, 1.5: 45, 1.0: 96}
CAND_H1: Final = "THR-2/H1/l0b3"
CAND_S1: Final = "THR-2/S1/l0b3"
CAND_S2: Final = "THR-2/S2/l0b3"


# ---------------------------------------------------------------------------------------------
# Signal
# ---------------------------------------------------------------------------------------------


def month_end_sessions(calendar: Sequence[date], last: int = LAST_EXCLUDED) -> set[date]:
    """The last ``last`` sessions of each calendar month of ``calendar`` (exchange calendar)."""
    cal = pd.Series(sorted(set(calendar)))
    month = cal.map(lambda d: (d.year, d.month))
    rank_from_end = cal.groupby(month).cumcount(ascending=False)
    return set(cal[rank_from_end < last])


def simulate(
    es_mk: pd.DataFrame, zn_mk: pd.DataFrame, band: float, *, chain_rolls: bool = False
) -> pd.DataFrame:
    """Drift a 60/40 ES/ZN portfolio over sessions with both 15:00 marks; flag band crossings.

    Args:
        es_mk: ``marks(es_bars, 15)``.
        zn_mk: ``marks(zn_bars, 15)``.
        band: crossing threshold on |stock weight - 0.6| (strict).
        chain_rolls: count-reconciliation diagnostic only: take the raw price change across a
            contract change instead of a zero step (the card forbids it for the signal).

    Returns:
        One row per session with both marks: ``session_date``, ``w_pre`` (stock weight at the mark
        before any reset), ``crossing``, ``side`` (+1 long ZN when ``w_pre`` is above the band, -1
        below, 0 without a crossing), ``skip_es``/``skip_zn`` (zero steps for a contract change).
        Row t uses marks up to session t only.
    """
    both = es_mk.merge(zn_mk, on="session_date", suffixes=("_es", "_zn"), how="inner")
    both = both.sort_values("session_date").reset_index(drop=True)
    growth: dict[str, np.ndarray] = {}
    skips: dict[str, np.ndarray] = {}
    for leg in ("es", "zn"):
        prev_inst = both[f"instrument_id_{leg}"].shift(1)
        same = prev_inst.eq(both[f"instrument_id_{leg}"])
        r = both[f"price_{leg}"] / both[f"price_{leg}"].shift(1) - 1.0
        r = r.fillna(0.0) if chain_rolls else r.where(same, 0.0)
        growth[leg] = (1.0 + r).to_numpy(dtype=float)
        skips[leg] = (prev_inst.notna() & ~same).to_numpy()
    n = len(both)
    w_pre = np.full(n, STOCK_W)
    side = np.zeros(n)
    w = STOCK_W
    for t in range(1, n):
        stock = w * growth["es"][t]
        w = stock / (stock + (1.0 - w) * growth["zn"][t])
        w_pre[t] = w
        if abs(w - STOCK_W) > band:
            side[t] = 1.0 if w > STOCK_W else -1.0
            w = STOCK_W
    return pd.DataFrame(
        {
            "session_date": both["session_date"].to_numpy(),
            "w_pre": w_pre,
            "crossing": side != 0.0,
            "side": side,
            "skip_es": skips["es"],
            "skip_zn": skips["zn"],
        }
    )


def ledger(
    es_mk: pd.DataFrame, zn_mk: pd.DataFrame, calendar: Sequence[date], band: float
) -> pd.DataFrame:
    """Crossings at ``band`` with the month-end flag and the 1- and 3-session ZN trades.

    Returns:
        One row per crossing: ``session_date``, ``side``, ``drift_pp``, ``month_end`` (skipped as a
        trade), ``exit1``/``gross1_bp``/``roll1`` (next ZN mark), ``exit3``/``gross3_bp``/``roll3``
        (third ZN mark later), ``legs_skipped`` (zero steps in the drift chain since the reset).
    """
    sim = simulate(es_mk, zn_mk, band)
    excluded = month_end_sessions(calendar)
    since_reset = (sim["skip_es"].astype(int) + sim["skip_zn"].astype(int)).to_numpy()
    reset_id = np.concatenate([[0], np.cumsum(sim["crossing"].to_numpy()[:-1])])
    chain_skips = pd.Series(since_reset).groupby(reset_id).cumsum().to_numpy()
    cross = sim.loc[sim["crossing"]].assign(legs_skipped=chain_skips[sim["crossing"].to_numpy()])
    zn = zn_mk.sort_values("session_date").reset_index(drop=True)
    pos_of = {d: i for i, d in enumerate(zn["session_date"])}
    inst = zn["instrument_id"].to_numpy()
    px = zn["price"].to_numpy(dtype=float)
    rows: list[dict[str, Any]] = []
    for d, s, wp, k in zip(cross["session_date"], cross["side"], cross["w_pre"],
                           cross["legs_skipped"], strict=True):  # fmt: skip
        p = pos_of[d]
        row: dict[str, Any] = {"session_date": d, "side": s, "drift_pp": 100.0 * (wp - STOCK_W),
                               "month_end": d in excluded, "legs_skipped": int(k)}  # fmt: skip
        for h in (1, HOLD_S2):
            q = p + h
            if q >= len(zn):
                row |= {f"exit{h}": None, f"gross{h}_bp": math.nan, f"roll{h}": False}
                continue
            one = bool((inst[p : q + 1] == inst[p]).all())
            ret = px[q] / px[p] - 1.0 if one else math.nan
            row |= {f"exit{h}": zn["session_date"].iloc[q],
                    f"gross{h}_bp": s * float(yield_bp(np.array([ret]), DUR_ZN)[0]),
                    f"roll{h}": not one}  # fmt: skip
        rows.append(row)
    cols = ["session_date", "side", "drift_pp", "month_end", "legs_skipped", "exit1", "gross1_bp",
            "roll1", "exit3", "gross3_bp", "roll3"]  # fmt: skip
    return pd.DataFrame(rows, columns=cols)


# ---------------------------------------------------------------------------------------------
# Logging and output
# ---------------------------------------------------------------------------------------------


class Trials:
    """One trials row per computed number; a non-finite value is ``failed`` with a note."""

    def __init__(self, code: str) -> None:
        """Start an empty log for code hash ``code``."""
        self.code = code
        self.rows: list[dict[str, Any]] = []

    def add(
        self, cand: str, metric: str, value: float, unit: str, n: int, *, note: str = ""
    ) -> None:
        """Log one number."""
        v = float(value)
        ok = math.isfinite(v)
        if not ok:
            note = (note + "; " if note else "") + "not computable (too few or no finite values)"
        self.rows.append(
            {
                "candidate_id": cand,
                "run_id": RUN_ID,
                "sample": SAMPLE,
                "metric": metric,
                "value": round(v, 6) if ok else None,
                "unit": unit,
                "n_obs": int(n),
                "cost_id": COST_ID,
                "code": self.code,
                "status": "ok" if ok else "failed",
                "note": note,
            }
        )

    def add_stats(self, cand: str, st: Mapping[str, Any], note: str = "") -> None:
        """Log every number of a ``trade_stats`` block."""
        n = int(st["n"])
        names = {"mean_gross_bp": "gross_bp_per_trade", "mean_net_bp": "net_bp_per_trade",
                 "nw_t_gross": "gross_nw_t", "nw_t_net": "nw_t"}  # fmt: skip
        for key, unit in (("n", "count"), ("n_eff", "count"), ("trades_per_year", "count"),
                          ("mean_gross_bp", "bp"), ("mean_net_bp", "bp"), ("sd_net_bp", "bp"),
                          ("nw_t_gross", "t"), ("nw_t_net", "t"), ("hit_rate_net", "share"),
                          ("gross_over_round_trip", "ratio"), ("usd_per_trade_net", "USD"),
                          ("largest_day_share_net", "share")):  # fmt: skip
            self.add(cand, names.get(key, key), st[key], unit, n, note=note)
        for name, v in st["subperiods"].items():
            for key, unit in (("n", "count"), ("mean_gross_bp", "bp"), ("mean_net_bp", "bp"),
                              ("nw_t_net", "t")):  # fmt: skip
                self.add(cand, f"sub_{name}_{key}", v[key], unit, int(v["n"]), note=note)
        for k, en in st["validation_expected_n"].items():
            self.add(cand, f"val_{k}_expected_n", en, "count", n, note=note)
            self.add(cand, f"val_{k}_mde_bp", st["validation_mde_bp"][k], "bp", n, note=note)

    def add_rules(self, cand: str, rl: Mapping[str, Any], n: int) -> None:
        """Log each pass rule as 1/0."""
        for key in ("net_t_ge_2", "same_sign_2_of_3", "gross_ge_3x_round_trip",
                    "validation_mde_le_dev_mean", "all_pass"):  # fmt: skip
            self.add(cand, f"rule_{key}", float(rl[key]), "pass", n)
        self.add(cand, "rule_subperiods_positive", float(rl["subperiods_positive"]), "count", n)

    def add_path(self, cand: str, path: Sequence[Mapping[str, float]]) -> None:
        """Log the impulse path."""
        for p in path:
            for key in ("mean_bp", "lo_bp", "hi_bp", "roll_zeros"):
                unit = "count" if key == "roll_zeros" else "bp"
                self.add(cand, f"path_s{int(p['k'])}_{key}", p[key], unit, int(p["n"]))


def counts(led: pd.DataFrame, card: int) -> dict[str, float]:
    """Crossing counts before and after the month-end exclusion and the skipped trades."""
    tr = led.loc[~led["month_end"]]
    return {
        "crossings_before_exclusion": len(led),
        "card_precount_before_exclusion": card,
        "crossings_month_end_excluded": int(led["month_end"].sum()),
        "crossings_after_exclusion": len(tr),
        "after_exclusion_stock_above": int((tr["side"] > 0).sum()),
        "after_exclusion_stock_below": int((tr["side"] < 0).sum()),
        "hold1_roll_skips": int(tr["roll1"].sum()),
        "hold1_no_exit": int(tr["exit1"].isna().sum()),
        "hold3_roll_skips": int(tr["roll3"].sum()),
        "crossings_with_leg_roll_in_chain": int((tr["legs_skipped"] > 0).sum()),
        "mean_abs_drift_pp": float(tr["drift_pp"].abs().mean()) if len(tr) else math.nan,
    }


def _trade_stats(tr: pd.DataFrame, h: int, rt: float) -> dict[str, Any]:
    ok = tr[f"gross{h}_bp"].notna()
    t = tr.loc[ok]
    return trade_stats(t[f"gross{h}_bp"].to_numpy(), list(t["session_date"]), list(t[f"exit{h}"]),
                       rt, lag=h)  # fmt: skip


def _clean(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {str(k): _clean(v) for k, v in obj.items()}
    if isinstance(obj, list | tuple):
        return [_clean(v) for v in obj]
    if isinstance(obj, float | np.floating):
        return None if not math.isfinite(float(obj)) else round(float(obj), 4)
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.bool_):
        return bool(obj)
    return obj


def _read(root: str) -> pd.DataFrame:
    path = DATA_DIR / "bars_1m" / f"root={root}" / "part.parquet"
    bars = pd.read_parquet(path, columns=list(B1.BAR_COLS))
    sd = pd.to_datetime(bars["session_date"]).dt.date
    if sd.min() < B1.DEV_START or sd.max() > B1.DEV_END:
        msg = f"{root}: sessions outside development ({B1.DEV_START}..{B1.DEV_END}) in the extract"
        raise ValueError(msg)
    return bars.assign(session_date=sd)


def screen(es: pd.DataFrame, zn: pd.DataFrame, rt: float, log: Trials) -> dict[str, Any]:
    """THR-2: H1, S1, S2, impulse path, rules, counts; logs every number."""
    es_mk, zn_mk = marks(es, 15), marks(zn, 15)
    calendar = sorted(set(es["session_date"]) | set(zn["session_date"]))
    led2 = ledger(es_mk, zn_mk, calendar, BAND_H1)
    led1 = ledger(es_mk, zn_mk, calendar, BAND_S1)
    tr2 = led2.loc[~led2["month_end"]]
    tr1 = led1.loc[~led1["month_end"]]
    h1 = _trade_stats(tr2, 1, rt)
    s1 = _trade_stats(tr1, 1, rt)
    s2 = _trade_stats(tr2, HOLD_S2, rt)
    rl = rules(h1)
    daily = step_returns(zn_mk)
    path = impulse_path(daily, list(tr2["session_date"]), list(tr2["side"]), DUR_ZN)
    c2, c1 = counts(led2, CARD_PRECOUNTS[2.0]), counts(led1, CARD_PRECOUNTS[1.0])
    # Count reconciliation with the card (signal only, no returns): crossings before the
    # exclusion at the card's three bands, zero roll steps (as the card) and raw roll steps.
    recon: dict[str, int] = {}
    for pp, card in CARD_PRECOUNTS.items():
        for chain in (False, True):
            key = f"band_{pp:g}pp_{'raw_roll_steps' if chain else 'zero_roll_steps'}"
            sim = simulate(es_mk, zn_mk, pp / 100.0, chain_rolls=chain)
            recon[key] = int(sim["crossing"].sum())
            note = f"signal-only count before the month-end exclusion; card pre-count {card}"
            log.add(CAND_H1, f"recon_crossings_{key}", recon[key], "count", len(sim), note=note)
    log.add_stats(CAND_H1, h1, "band 2 pp, ZN 15:00 to next 15:00")
    log.add_rules(CAND_H1, rl, h1["n"])
    log.add_path(CAND_H1, path)
    for k, v in c2.items():
        log.add(CAND_H1, f"count_{k}", v, "pp" if k.endswith("_pp") else "count", len(led2))
    log.add_stats(CAND_S1, s1, "secondary: band 1 pp, same hold")
    log.add_rules(CAND_S1, rules(s1), s1["n"])
    for k, v in c1.items():
        log.add(CAND_S1, f"count_{k}", v, "pp" if k.endswith("_pp") else "count", len(led1))
    log.add_stats(CAND_S2, s2, "secondary: H1 held three sessions, NW lag 3")
    log.add_rules(CAND_S2, rules(s2), s2["n"])
    return {"H1": h1, "rules_H1": rl, "impulse_path_H1": path, "counts_H1": c2,
            "S1_band_1pp": s1, "rules_S1": rules(s1), "counts_S1": c1,
            "S2_hold_3_sessions": s2, "rules_S2": rules(s2),
            "count_reconciliation": {"card_precounts": {f"{k:g}pp": v
                                                        for k, v in CARD_PRECOUNTS.items()},
                                     "screen": recon},
            "verdict": "passes to L1" if rl["all_pass"] else "stops at L0"}  # fmt: skip


def main() -> int:
    """Read the extract, screen THR-2, write results_b3.json and trials_b3.jsonl."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    code_b1 = hashlib.sha256(Path(__file__).with_name("screen.py").read_bytes()).hexdigest()
    cost = desk_cost.parse((DATA_DIR / "desk_cost.toml").read_text())
    rt = cost["ZN"].round_trip_bp(DECISION_K)
    log = Trials(code)
    thr2 = screen(_read("ES"), _read("ZN"), rt, log)
    results = {
        "run_id": RUN_ID,
        "sample": SAMPLE,
        "window": [B1.DEV_START.isoformat(), B1.DEV_END.isoformat()],
        "cost_id": COST_ID,
        "order_size_usd_k_dv01": DECISION_K,
        "code_sha256": code,
        "helpers_screen_py_sha256": code_b1,
        "decision_validation_window": B1.DECISION_VALIDATION,
        "units": "ZN yield bp per trade at USD 3k DV01 per order; USD = 3,000 x bp",
        "THR-2": thr2,
    }
    (OUT / "results_b3.json").write_text(json.dumps(_clean(results), indent=1) + "\n")
    with (OUT / "trials_b3.jsonl").open("w") as f:
        f.writelines(json.dumps(row) + "\n" for row in log.rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
