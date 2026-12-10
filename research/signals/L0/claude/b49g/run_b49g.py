"""L0 batch 49b screen G: REBALDR-1, the continuous 60/40 rebalancing position in ZN.

Binding text: ``research/signals/L0/batch_2026-12-10_b49b_rebaldr.md`` (card REBALDR-1) and the
common rules of ``batch_2026-12-08_b31_clocks.md``. The weight tracker, the 15:00 marks, the DV01s,
the statistics helpers and the CLOCKWF-1 book come from screen E (``../b49e/run_b49e.py``),
imported unchanged and pinned by sha256. Where the text is silent the numbered ``RULINGS`` decide
(written into ``REPORT.md`` before results). Run from the repo root::

    uv run --locked python research/signals/L0/claude/b49g/run_b49g.py

Default: every input is cut at 2024-12-31 (development 2010-06-07..2018-12-31, validation
2019-2022, recent 2023-2024). ``--post-pass-read`` is the card's single later read (Claude only,
after a pass): it loads through 2026-11-30 and reports 2025-01-01..2026-11-30 only. Outputs are
aggregates (no price level, no position ledger, no cost parameter).
"""

import argparse
import hashlib
import importlib.util
import json
import math
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from types import ModuleType
from typing import Any, Final

import numpy as np
import numpy.typing as npt
import pandas as pd

from ustalpha.eval import desk_cost

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]

HERE: Final = Path(__file__).resolve().parent
BASE_PATH: Final = HERE.parent / "b49e" / "run_b49e.py"
BASE_SHA: Final = "21f6e41bc4a51c4cf7f39ddb3946eca532898e30a22b949e38dedb58a297cbf5"


def _load_base() -> ModuleType:
    """Screen E's module, unchanged (sha256 checked before it is executed)."""
    if hashlib.sha256(BASE_PATH.read_bytes()).hexdigest() != BASE_SHA:
        msg = "screen E's code changed; REBALDR-1 build G reuses it by hash"
        raise RuntimeError(msg)
    spec = importlib.util.spec_from_file_location("run_b49e_for_b49g", BASE_PATH)
    if spec is None or spec.loader is None:
        msg = f"cannot load {BASE_PATH.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


B: Final = _load_base()

RUN_ID: Final = "claude-r0-20261210"
VARIANT: Final = "b49g"
CARD: Final = "REBALDR-1"
COST_ID: Final = "desk-v1"
OUT_DEFAULT: Final = "results.json"
OUT_POSTPASS: Final = "results_postpass.json"
TRIALS: Final = "trials.jsonl"

SEAL_END: Final = date(2024, 12, 31)
POSTPASS_END: Final = date(2026, 11, 30)
WINDOWS: Final[dict[str, tuple[date, date]]] = {
    "development": (date(2010, 6, 7), date(2018, 12, 31)),
    "validation": (date(2019, 1, 1), date(2022, 12, 31)),
    "recent": (date(2023, 1, 1), date(2024, 12, 31)),
}
POSTPASS_WINDOWS: Final[dict[str, tuple[date, date]]] = {
    "postpass": (date(2025, 1, 1), POSTPASS_END),
    "postpass_2025": (date(2025, 1, 1), date(2025, 12, 31)),
    "postpass_2026": (date(2026, 1, 1), POSTPASS_END),
}
SUBPERIODS: Final[dict[str, tuple[date, date]]] = {
    "2010-12": (date(2010, 6, 7), date(2012, 12, 31)),
    "2013-15": (date(2013, 1, 1), date(2015, 12, 31)),
    "2016-18": (date(2016, 1, 1), date(2018, 12, 31)),
}

W_STAR: Final = 0.60
SCALE: Final = 0.02
FLAT_LAST: Final = 3  # flat on the last three sessions of each month (ranks 0, 1, 2)
ARMS: Final[dict[str, tuple[str, bool]]] = {
    "H1": ("ZN", True),
    "S1": ("ZB", True),
    "S2": ("ZN", False),
}
K_DV01: Final = desk_cost.DECISION_K  # USD 3k DV01 per order

# Gates (PROCESS section 1; batch 16 admission; batch 31 recent rule)
T_GATE: Final = 2.0
GROSS_MULTIPLE: Final = 3.0
MIN_ACTIVE_DAYS: Final = 100
ADMIT_T: Final = 1.0
ADMIT_DEV_SHARE: Final = 0.40
ADMIT_VAL_SHARE: Final = 0.60
ADMIT_CORR: Final = 0.30
BEST_N: Final = 5
DAYS_PER_YEAR: Final = 252.0

RULINGS: Final = (
    "D1 base: screen E's code is reused as is (sha256 pinned): master calendar = ZN 15:00 marks "
    "(E R1), ES and ZN 15:00-to-15:00 held-contract returns with a missing ES mark counting 0 "
    "(E R2), harness RISK-1 DV01 from the GSW curve cut at the data end (E R6, R19), stress ticks "
    "(E R7), floored t (E R9), Holm, the EOM-1 proxy (E R17) and the CLOCKWF-1 2019-2024 frozen "
    "book (E R18).",
    "D2 tracker: w = 0.60 on the first session (2010-06-08); at each master session w_t = "
    "w_{t-1}(1 + R_ES) / (w_{t-1}(1 + R_ES) + (1 - w_{t-1})(1 + R_ZN)); the position uses the "
    "drifted w_t at that mark; after the mark of the last session of each month w resets to 0.60; "
    "there is no other reset (screen E's tracker with an infinite threshold).",
    "D3 position: x_t = clip((w_t - 0.60) / 0.02, -1, +1) units on sessions ranked fourth-last of "
    "the month or earlier; x_t = 0 on the last three sessions of each month and on the last loaded "
    "session (no next mark: seal). S1: the same x_t (ES and ZN weights) traded in ZB. S2: no clip.",
    "D4 P&L: x_t is held from the 15:00 mark of session t to the next 15:00 mark of the traded "
    "root; gross = x_t x (next mark - entry price) x 100 / DV01 of session t (price bp per yield "
    "bp), yield bp per unit. Entry price = the session's mark, or on a roll session the next "
    "contract's mark at that 15:00 (harness roll rule), so no holding spans two contracts. The "
    "holding is re-set to x_t units of USD 3k DV01 at each mark; the contract-count drift from "
    "DV01 changes is not charged.",
    "D5 costs: a change of position of u units at a mark costs u orders of USD 3k DV01 at desk-v1 "
    "(one order = half the desk-v1 round trip at 3k), never printed. On a roll session the old "
    "contract is closed (|x_old| orders) and the new one opened (|x_t| orders). Stress: one tick "
    "plus USD 1.25 per contract per side per unit of change, converted with that session's DV01. "
    "Turnover = the sum of order units.",
    "D6 gaps: if the traded root has no mark on a master session the position is carried (no "
    "trade) and its P&L runs to the root's next mark; a span that would join two contracts "
    "without a roll mark is booked 0 and counted.",
    "D7 daily series: the gross is booked on the session where it is realized, the cost on the "
    "decision session; a window's series covers its master sessions (flat days count 0). Every "
    "window ends on a month end, so the position is flat at each window boundary (asserted).",
    "D8 per-window statistics: active days (decision sessions with x != 0), mean |x| over all "
    "sessions, turnover (units; per year), position changes, gross and net bp per day (mean over "
    "all sessions), gross and net bp per unit of turnover (sum over sum), gross per round trip = "
    "2 x gross per unit of turnover, gross / cost = sum gross over sum desk-v1 cost (= gross per "
    "round trip over the round trip), floored daily t of net (also gross and stress), annualised "
    "Sharpe, mean without the five best days, calendar-year shares of net, long and short days "
    "apart.",
    "D9 L0 gates (development): floored t >= 2; net per day > 0 in at least 2 of 2010-12, "
    "2013-15, 2016-18; gross >= 3x the round trip per unit of turnover (gross / cost >= 3); "
    "validation MDE = 2.0 x development daily sd of net / sqrt(4 x development sessions per year) "
    "<= development net per day; at least 100 active development days (the batch 31 100-trade "
    "floor read for a daily position).",
    "D10 admission (batch 16) on the daily series: development and validation net per day > 0, "
    "development floored t >= 1, mean without the five best days > 0 in both, no calendar year "
    "above 40% of development net or 60% of validation net, daily correlation with the EOM-1 "
    "proxy < 0.3 on development + validation pooled; plus recent net > 0 (batch 31).",
    "D11 card pass = H1 passes L0, admission, recent net > 0 and daily correlation with "
    "CLOCKWF-1's 2019-2024 full book (frozen machine, test years 2019-2024) < 0.3. Holm within "
    "the card across H1, S1, S2 per window (two-sided normal p of the floored t); a secondary "
    "never passes the card on its own. 'Both builds agree' is judged at intake, not here.",
    "D12 seal: every reader is cut at 2024-12-31 and the latest date loaded is recorded and "
    "checked. --post-pass-read (off by default) loads to 2026-11-30 and reports "
    "2025-01-01..2026-11-30 pooled and 2025 and 2026 apart (gate: pooled net > 0).",
)


def make_config(*, post_pass: bool = False) -> Any:
    """Screen E's config type: the sealed run, or the post-pass read (explicit flag only)."""
    if post_pass:
        return B.Config(
            end=POSTPASS_END, windows=dict(POSTPASS_WINDOWS), post_pass=True, out_name=OUT_POSTPASS
        )
    return B.Config(end=SEAL_END, windows=dict(WINDOWS), post_pass=False, out_name=OUT_DEFAULT)


# ------------------------------------------------------------------ signal


def drift_weight(r_es: FloatArray, r_bond: FloatArray, month_rank: IntArray) -> FloatArray:
    """Equity weight at each 15:00 mark, reset to 0.60 only after month-end marks (ruling D2).

    Screen E's tracker with an infinite threshold: no trigger ever resets the weight. ``w[t]``
    uses the returns into sessions ``<= t`` only.
    """
    w, sign = B.rebal_triggers(r_es, r_bond, month_rank, math.inf, W_STAR)
    if np.any(sign):
        msg = "an infinite threshold fired"
        raise AssertionError(msg)
    return np.asarray(w, dtype=float)


def positions(w: FloatArray, month_rank: IntArray, *, clip: bool) -> FloatArray:
    """Target position in units of USD 3k DV01 per session (ruling D3; long when w > 0.60)."""
    x = (np.asarray(w, dtype=float) - W_STAR) / SCALE
    if clip:
        x = np.clip(x, -1.0, 1.0)
    x = np.where(np.asarray(month_rank) >= FLAT_LAST, x, 0.0)
    x[-1] = 0.0  # no next mark for the last loaded session
    return x


# ------------------------------------------------------------------ book


@dataclass(frozen=True, slots=True, kw_only=True)
class Book:
    """Per-session arrays of one arm on the master calendar (yield bp per unit)."""

    x: FloatArray  # position held from this session's mark (carried where the root has no mark)
    gross: FloatArray  # realized at this session's mark
    turnover: FloatArray  # order units traded at this session's mark
    roll_turnover: FloatArray  # of which: closing the old contract on a roll
    cost: FloatArray  # desk-v1, decision session
    stress: FloatArray  # one tick + fees, decision session
    gaps: int  # spans joining two contracts without a roll mark (booked 0)
    carried: int  # sessions without a mark of the traded root (position carried)

    @property
    def net(self) -> FloatArray:
        """Gross less desk-v1."""
        return self.gross - self.cost

    @property
    def net_stress(self) -> FloatArray:
        """Gross less the one-tick stress."""
        return self.gross - self.stress


def run_book(rm: Any, target: FloatArray, *, one_way: float, days: Sequence[date]) -> Book:
    """Daily mark-to-market of a re-set position (rulings D4-D6).

    ``target[t]`` is set at the 15:00 mark of session ``t`` from data up to that mark; the gross
    of a holding is realized at the traded root's next mark. ``one_way`` is the desk-v1 cost of
    one order of USD 3k DV01 in yield bp.
    """
    n = len(target)
    x = np.zeros(n)
    gross = np.zeros(n)
    turn = np.zeros(n)
    roll_turn = np.zeros(n)
    stress = np.zeros(n)
    held, inst, px, dv = 0.0, -1, math.nan, math.nan
    gaps = carried = 0
    for j in range(n):
        if not rm.has[j]:
            carried += 1
            x[j] = held
            continue
        if held != 0.0:
            if int(rm.inst[j]) == inst:
                gross[j] = held * (float(rm.mark[j]) - px) * 100.0 / dv
            else:
                gaps += 1
        tgt = float(target[j])
        dv_j = float(rm.dv01[j])
        if tgt != 0.0 and not (math.isfinite(dv_j) and dv_j > 0):
            msg = f"{rm.root}: no DV01 on {days[j]} for a non-zero position"
            raise ValueError(msg)
        if rm.roll_out[j]:
            nxt_px = float(rm.next_px[j])
            if tgt != 0.0 and not math.isfinite(nxt_px):
                msg = f"{rm.root}: roll on {days[j]} without a next-contract mark"
                raise ValueError(msg)
            roll_turn[j] = abs(held)
            turn[j] = abs(held) + abs(tgt)
            new_inst, new_px = int(rm.next_inst[j]), nxt_px
        else:
            turn[j] = abs(tgt - held)
            new_inst, new_px = int(rm.inst[j]), float(rm.mark[j])
        if turn[j] > 0:
            stress[j] = turn[j] * B.stress_rt(rm.root, days[j], dv_j) / 2.0
        held, inst, px, dv = tgt, new_inst, new_px, dv_j
        x[j] = held
    return Book(
        x=x,
        gross=gross,
        turnover=turn,
        roll_turnover=roll_turn,
        cost=turn * one_way,
        stress=stress,
        gaps=gaps,
        carried=carried,
    )


# ------------------------------------------------------------------ statistics


def window_mask(days: Sequence[date], lo: date, hi: date) -> npt.NDArray[np.bool_]:
    """Sessions of a window."""
    return np.array([lo <= d <= hi for d in days], dtype=bool)


def _f(x: float) -> float:
    return B.r4(float(x))


def window_stats(bk: Book, days: Sequence[date], lo: date, hi: date) -> dict[str, Any]:
    """Every per-window statistic of one arm (aggregates only; ruling D8)."""
    m = window_mask(days, lo, hi)
    idx = np.flatnonzero(m)
    out: dict[str, Any] = {"sessions": int(m.sum())}
    if len(idx) < 3:
        return out | {"net_day": math.nan, "t_floored": math.nan}
    if bk.x[idx[-1]] != 0.0 or (idx[0] > 0 and bk.x[idx[0] - 1] != 0.0):
        msg = f"position not flat at a window boundary {lo}..{hi} (ruling D7)"
        raise AssertionError(msg)
    g, c, s, x, tv = bk.gross[m], bk.cost[m], bk.stress[m], bk.x[m], bk.turnover[m]
    net = g - c
    years_n = ((hi - lo).days + 1) / 365.25  # calendar years of the window
    tot_turn = float(tv.sum())
    yrs = np.array([days[i].year for i in idx])
    total = float(net.sum())
    by_year = {
        str(y): {
            "net_day": _f(net[yrs == y].mean()),
            "share": _f(net[yrs == y].sum() / total) if total > 0 else math.nan,
        }
        for y in sorted(set(yrs.tolist()))
    }
    shares = [float(net[yrs == y].sum()) / total for y in set(yrs.tolist())] if total > 0 else []
    srt = np.sort(net)
    ex5 = srt[: len(srt) - BEST_N]
    # long / short: gross realized from holdings set on the previous session
    prev_x = np.r_[0.0, bk.x[:-1]][m]
    sd = float(net.std(ddof=1))
    return out | {
        "active_days": int((x != 0).sum()),
        "mean_abs_position": _f(np.abs(x).mean()),
        "max_abs_position": _f(np.abs(x).max()),
        "position_changes": int((tv > 0).sum()),
        "turnover_units": _f(tot_turn),
        "turnover_per_year": _f(tot_turn / years_n),
        "roll_turnover_share": _f(bk.roll_turnover[m].sum() / tot_turn) if tot_turn else math.nan,
        "gross_day": _f(g.mean()),
        "net_day": _f(net.mean()),
        "net_stress_day": _f((g - s).mean()),
        "gross_per_turnover": _f(g.sum() / tot_turn) if tot_turn else math.nan,
        "net_per_turnover": _f(net.sum() / tot_turn) if tot_turn else math.nan,
        "net_stress_per_turnover": _f((g - s).sum() / tot_turn) if tot_turn else math.nan,
        "gross_per_round_trip": _f(2.0 * g.sum() / tot_turn) if tot_turn else math.nan,
        "gross_over_cost": _f(g.sum() / c.sum()) if c.sum() > 0 else math.nan,
        "gross_over_stress": _f(g.sum() / s.sum()) if s.sum() > 0 else math.nan,
        "t_floored": _f(B.floored_t(net)),
        "t_floored_gross": _f(B.floored_t(g)),
        "t_floored_stress": _f(B.floored_t(g - s)),
        "sd_net_day": _f(sd),
        "sharpe_annual": _f(net.mean() / sd * math.sqrt(DAYS_PER_YEAR)) if sd > 0 else math.nan,
        "hit_rate_active": _f((net[prev_x != 0] > 0).mean()) if (prev_x != 0).any() else math.nan,
        "daily_mean_ex_best5": _f(ex5.mean()) if len(ex5) else math.nan,
        "max_year_share": _f(max(shares)) if shares else math.nan,
        "sessions_per_year": _f(len(idx) / years_n),
        "long_days": int((prev_x > 0).sum()),
        "long_gross_day": _f(g[prev_x > 0].mean()) if (prev_x > 0).any() else math.nan,
        "short_days": int((prev_x < 0).sum()),
        "short_gross_day": _f(g[prev_x < 0].mean()) if (prev_x < 0).any() else math.nan,
        "by_year": by_year,
    }


def subperiods(bk: Book, days: Sequence[date]) -> dict[str, float]:
    """Development net per day by sub-period."""
    out: dict[str, float] = {}
    for k, (a, b) in SUBPERIODS.items():
        m = window_mask(days, a, b)
        out[k] = _f(bk.net[m].mean()) if m.any() else math.nan
    return out


def l0_gates(dev: Mapping[str, Any], sub: Mapping[str, float]) -> dict[str, Any]:
    """PROCESS section 1 gates on development, daily form (ruling D9)."""
    pos = sum(1 for v in sub.values() if math.isfinite(v) and v > 0)
    sd = float(dev["sd_net_day"])
    mde = 2.0 * sd / math.sqrt(4.0 * float(dev["sessions_per_year"]))
    g = {
        "t_ge_2": bool(dev["t_floored"] >= T_GATE),
        "subperiods_2_of_3": pos >= 2,
        "gross_ge_3x_rt": bool(dev["gross_over_cost"] >= GROSS_MULTIPLE),
        "val_mde_le_dev_mean": bool(math.isfinite(mde) and mde <= dev["net_day"]),
        "active_days_ge_100": dev["active_days"] >= MIN_ACTIVE_DAYS,
    }
    ok = all(g.values())
    return {"gates": g, "val_mde_day": _f(mde), "pass": ok, "verdict": "pass" if ok else "fail"}


def admission(st: Mapping[str, Mapping[str, Any]], eom_corr: float) -> dict[str, Any]:
    """Batch 16 admission plus the batch 31 recent check (ruling D10)."""
    dev, val, rec = st["development"], st["validation"], st["recent"]

    def pos(v: Any) -> bool:
        return bool(isinstance(v, float | int) and math.isfinite(v) and v > 0)

    def le(v: Any, cap: float) -> bool:
        return bool(isinstance(v, float | int) and math.isfinite(v) and v <= cap)

    c = {
        "dev_net_gt_0": pos(dev.get("net_day")),
        "val_net_gt_0": pos(val.get("net_day")),
        "dev_t_ge_1": bool(dev.get("t_floored", math.nan) >= ADMIT_T),
        "dev_ex_best5_gt_0": pos(dev.get("daily_mean_ex_best5")),
        "val_ex_best5_gt_0": pos(val.get("daily_mean_ex_best5")),
        "dev_year_share_le_40": le(dev.get("max_year_share"), ADMIT_DEV_SHARE),
        "val_year_share_le_60": le(val.get("max_year_share"), ADMIT_VAL_SHARE),
        "eom_corr_lt_0p3": bool(math.isfinite(eom_corr) and eom_corr < ADMIT_CORR),
    }
    return {
        "checks": c,
        "batch16_admitted": all(c.values()),
        "recent_net_gt_0": pos(rec.get("net_day")),
        "eom_corr_devval": _f(eom_corr),
    }


# ------------------------------------------------------------------ run


def build(cfg: Any) -> tuple[Any, dict[str, Book], dict[str, Any], Any]:
    """Load the marks (screen E readers) and book every arm."""
    raw = B.load_treasury(cfg)
    cal = B.make_calendar(sorted(set(raw["ZN"]["session_date"])))
    tm = {r: B.root_marks(raw[r], cal, r) for r in ("ZN", "ZB")}
    es_rows, _ = B.load_es(cfg)
    es = B.root_marks(es_rows.assign(dv01_bp=np.nan), cal, "ES")
    w = drift_weight(B.returns_on_calendar(es), B.returns_on_calendar(tm["ZN"]), cal.month_rank)
    desk = desk_cost.load()
    books: dict[str, Book] = {}
    info: dict[str, Any] = {
        "sessions": cal.n,
        "es_sessions_with_mark": int(es.has.sum()),
        "weight_dev_abs_mean": {},
    }
    for arm, (root, clip) in ARMS.items():
        one_way = float(desk[root].order_cost_bp(K_DV01))
        target = positions(w, cal.month_rank, clip=clip)
        bk = run_book(tm[root], target, one_way=one_way, days=cal.days)
        books[arm] = bk
        info[f"{arm}_gaps"] = bk.gaps
        info[f"{arm}_carried_sessions"] = bk.carried
    for name, (lo, hi) in cfg.windows.items():
        m = window_mask(cal.days, lo, hi)
        info["weight_dev_abs_mean"][name] = _f(np.abs(w[m] - W_STAR).mean())
    return cal, books, info, tm["ZN"]


def run(cfg: Any) -> dict[str, Any]:
    """The screen (sealed run, or the post-pass read)."""
    cal, books, info, zn = build(cfg)
    days = list(cal.days)
    cw = None if cfg.post_pass else B.clockwf1_book()
    eom = B.eom_proxy(cal, zn)
    results: dict[str, Any] = {
        "run_id": RUN_ID,
        "code_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "base_code_sha256": BASE_SHA,
        "cost_id": COST_ID,
        "unit": "yield bp per unit of position (1 unit = USD 3k DV01); per day = per session",
        "post_pass_read": cfg.post_pass,
        "rulings": list(RULINGS),
        "data": info,
        "arms": {},
    }
    arms: dict[str, Any] = {}
    for arm, bk in books.items():
        st = {w: window_stats(bk, days, lo, hi) for w, (lo, hi) in cfg.windows.items()}
        a: dict[str, Any] = {"windows": st}
        if not cfg.post_pass:
            sub = subperiods(bk, days)
            a["subperiods_dev"] = sub
            a["l0"] = l0_gates(st["development"], sub)
            dv = window_mask(days, WINDOWS["development"][0], WINDOWS["validation"][1])
            a["admission"] = admission(st, B.corr(bk.net[dv], eom[dv]))
            assert cw is not None
            mine = pd.Series(bk.net, index=days).reindex(cw.index).fillna(0.0)
            c = B.corr(mine.to_numpy(), cw.to_numpy(dtype=float))
            a["clockwf1_corr_2019_2024"] = _f(c)
            a["all_gates_pass"] = bool(
                a["l0"]["pass"]
                and a["admission"]["batch16_admitted"]
                and a["admission"]["recent_net_gt_0"]
                and math.isfinite(c)
                and c < ADMIT_CORR
            )
        else:
            a["postpass_net_gt_0"] = bool(st["postpass"].get("net_day", math.nan) > 0)
        arms[arm] = a
    for w in cfg.windows:
        ps = {arm: B.p_two(arms[arm]["windows"][w].get("t_floored", math.nan)) for arm in arms}
        adj = B.holm(ps)
        for arm in arms:
            arms[arm]["windows"][w]["holm_p"] = adj.get(arm, math.nan)
    results["arms"] = arms
    if not cfg.post_pass:
        results["card_pass"] = bool(arms["H1"]["all_gates_pass"])  # H1 alone decides (D11)
    else:
        results["postpass_pass"] = bool(arms["H1"]["postpass_net_gt_0"])
    results["loaded_max_date"] = max(B.LOADED.values())
    results["loaded"] = dict(sorted(B.LOADED.items()))
    if not cfg.post_pass and results["loaded_max_date"] >= "2025-01-01":
        msg = "seal breached"
        raise B.SealError(msg)
    return results


TRIAL_METRICS: Final = (
    ("active_days", "count", "sessions with a non-zero position"),
    ("mean_abs_position", "units", "mean |position|, units of USD 3k DV01"),
    ("turnover_per_year", "units", "order units per year"),
    ("gross_day", "bp", "mean gross bp/day"),
    ("net_day", "bp", "mean net bp/day desk-v1 3k"),
    ("gross_per_turnover", "bp", "gross bp per unit of turnover"),
    ("net_per_turnover", "bp", "net bp per unit of turnover desk-v1 3k"),
    ("gross_over_cost", "ratio", "gross / desk-v1 cost (= gross per round trip / round trip)"),
    ("t_floored", "t", "net daily t, SE max(iid, NW10, NW21)"),
    ("net_stress_day", "bp", "mean net bp/day, one tick + USD 1.25 per side stress"),
    ("sharpe_annual", "ratio", "annualised Sharpe of the daily net"),
)


def trial_rows(results: Mapping[str, Any], code: str) -> list[dict[str, Any]]:
    """trials.jsonl rows (finite values only, status ok)."""
    rows: list[dict[str, Any]] = []
    for arm, a in results["arms"].items():
        for w, st in a["windows"].items():
            for metric, unit, note in TRIAL_METRICS:
                v = st.get(metric)
                if v is None or not math.isfinite(float(v)):
                    continue
                rows.append(
                    {
                        "candidate_id": f"{CARD}/{arm}/{VARIANT}",
                        "run_id": RUN_ID,
                        "sample": w,
                        "metric": metric,
                        "value": float(v),
                        "unit": unit,
                        "n_obs": int(st["sessions"]),
                        "cost_id": COST_ID,
                        "code": code,
                        "status": "ok",
                        "note": f"L0 batch 49b screen G: {note}",
                    }
                )
    return rows


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Command line: ``--post-pass-read`` (default off)."""
    p = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    p.add_argument(
        "--post-pass-read",
        action="store_true",
        help="the card's single later read (2025-01-01..2026-11-30); Claude only, after a pass",
    )
    return p.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Run the sealed screen, or the post-pass read when its flag is given."""
    args = parse_args(argv)
    cfg = make_config(post_pass=args.post_pass_read)
    results = B._clean(run(cfg))
    (HERE / cfg.out_name).write_text(json.dumps(results, indent=1) + "\n")
    if not cfg.post_pass:
        rows = trial_rows(results, results["code_sha256"])
        (HERE / TRIALS).write_text("".join(json.dumps(r) + "\n" for r in rows))
    print(f"wrote {cfg.out_name}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
