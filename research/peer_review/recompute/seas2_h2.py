"""Recompute the SEAS-2 manuscript sample, H2, and reopening fills."""

import json
import math
from collections.abc import Sequence
from datetime import date
from pathlib import Path
from runpy import run_path
from typing import Any, TypedDict
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd

from ustalpha.config import DATA_DIR, REPO_ROOT
from ustalpha.eval import desk_cost
from ustalpha.studies import seas2

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]
type Days = Sequence[date] | npt.NDArray[np.datetime64]

SIGNALS = REPO_ROOT / "research" / "signals"
NY = ZoneInfo("America/New_York")
DEVELOPMENT_START = date(2010, 6, 7)
VALIDATION_START = date(2019, 1, 1)
EXTRACT_END = date(2023, 1, 1)
VENDOR_GAP = date(2014, 10, 3)
REOPEN_1800_START = date(2011, 10, 3)
WINDOWS = ("development", "validation")
SESSION_MINUTES = 1380
MARK_1500 = 21 * 60
ENTRY_0820 = 14 * 60 + 20
EXIT_1900 = 60


class Pnl(TypedDict):
    """Daily return and HAC inference, in yield bp per unit long."""

    mean_bp_per_day: float | None
    mean_bp_per_trade: float | None
    nw_t: float | None


class Score(TypedDict):
    """Sample counts and like-for-like P&L for one window."""

    eligible_sessions: int
    scored_sessions: int
    traded_sessions: int
    trades: int
    gross: Pnl
    desk: Pnl | None
    stress: Pnl


def require_extract(path: Path, study: str) -> None:
    """Check the manifest before reading bars; accept only the development/validation extract."""
    manifest = json.loads((path / "MANIFEST.json").read_text(encoding="utf-8"))
    if manifest["study"] != study or manifest["span"] != [
        DEVELOPMENT_START.isoformat(),
        EXTRACT_END.isoformat(),
    ]:
        msg = f"Expected the development and validation extract for {study}"
        raise ValueError(msg)


def fixed_desk_bp(root: str) -> float | None:
    """Read the approved table and return only the decision-size round trip in yield bp."""
    path = DATA_DIR / "review" / "desk1" / "desk_cost.toml"
    if not path.is_file():
        return None
    try:
        return desk_cost.load(path)[root].round_trip_bp(desk_cost.DECISION_K)
    except KeyError, ValueError:
        msg = f"Desk cost unavailable at the decision size for {root}"
        raise ValueError(msg) from None


def window_masks(days: Days) -> dict[str, BoolArray]:
    """Split the extract into the registered windows and enforce its date bounds."""
    dates = np.asarray(days, dtype="datetime64[D]")
    if not len(dates) or np.any((dates < DEVELOPMENT_START) | (dates >= EXTRACT_END)):
        msg = "Unexpected trading dates in the development/validation extract"
        raise ValueError(msg)
    return dict(zip(WINDOWS, (dates < VALIDATION_START, dates >= VALIDATION_START), strict=True))


def finite(value: float) -> float | None:
    """Return a finite float or a JSON null."""
    return float(value) if math.isfinite(value) else None


def stress_bp(
    entry: FloatArray, tick: FloatArray | float, *, face_usd: float, duration: float
) -> FloatArray:
    """Convert a tick plus USD 2.50 per contract round trip to yield bp at entry."""
    return np.asarray(1e4 * (tick + 100.0 * 2.50 / face_usd) / entry / duration)


def pnl_stats(values: FloatArray, trades: int) -> Pnl:
    """Summarize scored daily yield-bp P&L, including flat sessions."""
    return {
        "mean_bp_per_day": float(values.mean()) if len(values) else None,
        "mean_bp_per_trade": float(values.sum() / trades) if trades else None,
        "nw_t": finite(desk_cost.nw_t(values)),
    }


def score_windows(
    days: Days,
    eligible: BoolArray,
    scored: BoolArray,
    trades: IntArray,
    *,
    gross_bp: FloatArray,
    desk_bp: FloatArray | None,
    stress_net_bp: FloatArray,
) -> dict[str, Score]:
    """Score identical daily samples under gross, decision desk, and stress bases."""
    results: dict[str, Score] = {}
    for window, in_window in window_masks(days).items():
        sample = eligible & scored & in_window
        count = int(trades[sample].sum())
        results[window] = {
            "eligible_sessions": int(np.sum(eligible & in_window)),
            "scored_sessions": int(sample.sum()),
            "traded_sessions": int(np.sum(sample & (trades > 0))),
            "trades": count,
            "gross": pnl_stats(gross_bp[sample], count),
            "desk": pnl_stats(desk_bp[sample], count) if desk_bp is not None else None,
            "stress": pnl_stats(stress_net_bp[sample], count),
        }
    return results


def prior_rows(days: npt.NDArray[np.datetime64], *, break_gap: bool) -> IntArray:
    """Previous eligible session, with Claude's four-day limit and the explicit outage break."""
    prev = np.arange(len(days), dtype=np.int64) - 1
    consecutive = (days[1:] - days[:-1]) <= np.timedelta64(4, "D")
    if break_gap:
        gap = np.datetime64(VENDOR_GAP)
        consecutive &= ~((days[:-1] <= gap) & (days[1:] >= gap))
    prev[1:] = np.where(consecutive, prev[1:], -1)
    return prev


def first_opens(opens: FloatArray, *, start: int, stop: int) -> tuple[FloatArray, IntArray]:
    """Return each session's first trade-bar open in [start, stop), and its minute or -1."""
    window = opens[:, start:stop]
    seen = np.isfinite(window)
    columns = np.argmax(seen, axis=1)
    found = seen.any(axis=1)
    return np.where(found, window[np.arange(len(window)), columns], np.nan), np.where(
        found, columns + start, -1
    )


def trade_one(
    days: Days,
    eligible: BoolArray,
    scored: BoolArray,
    position: FloatArray,
    *,
    entry: FloatArray,
    exit_: FloatArray,
    cost_bp: float | None,
) -> dict[str, Score]:
    """Record at most one ZN round trip a session, with zero P&L on scored flat days."""
    tradable = (position != 0) & np.isfinite(position) & np.isfinite(entry) & np.isfinite(exit_)
    gross_bp = np.where(tradable, position * 1e4 * (exit_ / entry - 1) / 6.3, 0.0)
    desk_bp = gross_bp - tradable * cost_bp if cost_bp is not None else None
    stress = stress_bp(entry, 1 / 64, face_usd=100_000, duration=6.3)
    net_stress = gross_bp - np.where(tradable, stress, 0.0)
    return score_windows(
        days,
        eligible,
        scored,
        tradable.astype(np.int64),
        gross_bp=gross_bp,
        desk_bp=desk_bp,
        stress_net_bp=net_stress,
    )


def _assert_paper(score: Score, paper: dict[str, float], *, trades_match: bool = True) -> None:
    assert score["scored_sessions"] == paper["n_days"]
    if trades_match:
        assert score["trades"] == paper["n_trades"]
    desk = score["desk"]
    if desk is not None:
        mean, t = desk["mean_bp_per_day"], desk["nw_t"]
        assert mean is not None
        assert t is not None
        assert math.isclose(mean, paper["daily_net_bp"], abs_tol=1e-11)
        assert math.isclose(t, paper["nw_t"], abs_tol=1e-11)


def _self_check() -> None:
    days = np.array(["2014-10-02", "2014-10-06", "2014-10-07"], dtype="datetime64[D]")
    np.testing.assert_array_equal(prior_rows(days, break_gap=False), [-1, 0, 1])
    np.testing.assert_array_equal(prior_rows(days, break_gap=True), [-1, -1, 1])
    opens = np.array([[np.nan, 101, 102, 103], [np.nan, np.nan, 99, 98]])
    prices, minutes = first_opens(opens, start=0, stop=2)
    np.testing.assert_allclose(prices, [101, np.nan])
    np.testing.assert_array_equal(minutes, [1, -1])
    prices, minutes = first_opens(opens, start=2, stop=4)
    np.testing.assert_allclose(prices, [102, 99])
    np.testing.assert_array_equal(minutes, [2, 2])


def _contract_ids(days: list[date]) -> IntArray:
    legacy = run_path(str(SIGNALS / "SEAS-2" / "claude" / "study.py"))
    rolls = pd.read_parquet(seas2.study_dir() / "rolls.parquet")
    zn = rolls.loc[rolls["root"].eq("ZN")].set_index("session_date")
    if not zn.index.is_unique:
        msg = "Multiple roll records for one ZN session"
        raise ValueError(msg)
    selected = zn.loc[pd.Index(days, dtype=object)]
    return np.array(
        [
            row.second_id
            if legacy["first_notice"](row.front_symbol, "ZN", day) <= day
            else row.front_id
            for day, row in zip(days, selected.itertuples(), strict=True)
        ],
        dtype=np.int64,
    )


def _minute_arrays(dates: list[date], contract_ids: IntArray) -> tuple[FloatArray, FloatArray]:
    raw = seas2.bars_1m("ZN")
    rows = raw["session_date"].map(dict(zip(dates, range(len(dates)), strict=True)))
    ids_by_date = pd.Series(contract_ids, index=dates)
    keep = raw["session_date"].map(ids_by_date).eq(raw["instrument_id"])
    bars = raw.loc[keep, ["ts", "open", "close"]]
    local = pd.to_datetime(bars["ts"], utc=True).dt.tz_convert(NY)
    minutes = ((local.dt.hour * 60 + local.dt.minute - 18 * 60) % 1440).to_numpy()
    in_session = minutes < SESSION_MINUTES
    minute = minutes[in_session]
    row = rows.loc[keep].to_numpy()[in_session].astype(np.int64)
    if len(np.unique(row * SESSION_MINUTES + minute)) != len(row):
        msg = "Duplicate minute for a held ZN contract"
        raise ValueError(msg)
    opens = np.full((len(dates), SESSION_MINUTES), np.nan)
    closes = np.full_like(opens, np.nan)
    opens[row, minute] = bars["open"].to_numpy()[in_session]
    closes[row, minute] = bars["close"].to_numpy()[in_session]
    return opens, pd.DataFrame(closes).ffill(axis=1).to_numpy()


def _published_pnl(row: dict[str, Any], mean_key: str, t_key: str) -> Pnl:
    mean = row[mean_key]
    return {
        "mean_bp_per_day": mean,
        "mean_bp_per_trade": mean * row["n_days"] / row["n_trades"],
        "nw_t": row.get(t_key),
    }


def _paper_round2_row(worker: str) -> dict[str, Score]:
    with (SIGNALS / "SEAS-2" / worker / "results.json").open(encoding="utf-8") as handle:
        result = json.load(handle)
    rows: dict[str, Score] = {}
    for window in WINDOWS:
        spec = result["round2_followup"][window]
        n, trades = spec["n_days"], spec["n_trades"]
        rows[window] = {
            "eligible_sessions": (
                result["data_audit"][window]["registered_full_sessions"] if worker == "codex" else n
            ),
            "scored_sessions": n,
            "traded_sessions": trades,
            "trades": trades,
            "gross": _published_pnl(spec, "gross_daily_bp", "gross_nw_t"),
            "desk": _published_pnl(spec, "daily_net_bp", "nw_t"),
            "stress": _published_pnl(spec, "stress_daily_net_bp", "stress_nw_t"),
        }
    return rows


def _hour_book(
    days: Days, marks: FloatArray, h1: dict[str, Any], cost_bp: float | None
) -> dict[str, Score]:
    # Keep the published H1 signs and complete-book denominator.
    buckets = [b for b in h1["buckets"] if b["start"] in h1["selected"]]
    starts = np.array([b["bucket"] * 60 for b in buckets])
    sides = np.sign([b["dev_mean_bp"] for b in buckets])
    entry = marks[:, starts]
    by_hour = sides * 1e4 * (marks[:, starts + 60] / entry - 1) / 6.3
    gross = by_hour.sum(axis=1)
    stress = stress_bp(entry, 1 / 64, face_usd=100_000, duration=6.3).sum(axis=1)
    return score_windows(
        days,
        np.ones(len(marks), dtype=bool),
        np.isfinite(by_hour).all(axis=1),
        np.full(len(marks), len(starts), dtype=np.int64),
        gross_bp=gross,
        desk_bp=gross - len(starts) * cost_bp if cost_bp is not None else None,
        stress_net_bp=gross - stress,
    )


def compute() -> dict[str, object]:
    """Compute corrected H2, original table counts, and reopen first-trade sensitivities."""
    _self_check()
    require_extract(seas2.study_dir(), "SEAS-2")
    sessions = seas2.sessions().sort_values("session_date")
    legacy_ok = sessions["n_bars"].ge(1200) & sessions["has_first_hour"] & sessions["has_last_hour"]
    full = sessions.loc[legacy_ok]
    dates = full["session_date"].tolist()
    days = np.asarray(dates, dtype="datetime64[D]")
    windows = window_masks(days)
    eligible = np.ones(len(days), dtype=bool)
    ids = _contract_ids(dates)
    opens, last_close = _minute_arrays(dates, ids)
    marks = np.concatenate(
        (
            opens[:, :1],
            np.where(np.isfinite(opens[:, 1:]), opens[:, 1:], last_close[:, :-1]),
            last_close[:, -1:],
        ),
        axis=1,
    )
    cost_bp = fixed_desk_bp("ZN")

    prev = prior_rows(days, break_gap=False)
    safe_prev = prior_rows(days, break_gap=True)
    had_prev = prev >= 0
    price_1500 = marks[:, MARK_1500]
    price_0819 = last_close[:, ENTRY_0820 - 1]
    prior_1500 = price_1500[prev]
    h2_side = np.where(had_prev, -np.sign(price_0819 - prior_1500), np.nan)
    h2_entry = marks[:, ENTRY_0820]
    original_ok = np.isfinite(h2_side) & np.isfinite(h2_entry) & np.isfinite(price_1500)
    same = ids[prev] == ids
    clean = original_ok & same & (safe_prev >= 0)
    roll = original_ok & ~same
    original = trade_one(
        days, eligible, original_ok, h2_side, entry=h2_entry, exit_=price_1500, cost_bp=cost_bp
    )
    corrected = trade_one(
        days, eligible, clean, h2_side, entry=h2_entry, exit_=price_1500, cost_bp=cost_bp
    )

    root = SIGNALS / "SEAS-2" / "claude"
    saved = json.loads((root / "results.json").read_text(encoding="utf-8"))
    saved_r2 = json.loads((root / "round2.json").read_text(encoding="utf-8"))
    h1 = _hour_book(days, marks, saved["h1"], cost_bp)
    reopen_ok = np.isfinite(marks[:, 0]) & np.isfinite(marks[:, EXIT_1900])
    unconditional = trade_one(
        days,
        eligible,
        reopen_ok,
        np.ones(len(days)),
        entry=marks[:, 0],
        exit_=marks[:, EXIT_1900],
        cost_bp=cost_bp,
    )
    last_move = marks[prev, -1] - prior_1500
    pick = (had_prev & (last_move < 0)).astype(float)
    pick_paper = trade_one(
        days,
        eligible,
        reopen_ok | (pick == 0),
        pick,
        entry=marks[:, 0],
        exit_=marks[:, EXIT_1900],
        cost_bp=cost_bp,
    )
    for window in WINDOWS:
        _assert_paper(h1[window], saved["h1"]["stats"]["desk"][window])
        # The original H2 counted every scored session as a trade, including zero signals.
        _assert_paper(original[window], saved["h2"]["stats"]["desk"][window], trades_match=False)
        _assert_paper(unconditional[window], saved_r2["variants"]["V01"][window])
        _assert_paper(pick_paper[window], saved_r2["pick"]["desk"][window])

    exact_entry, first_entry = first_opens(opens, start=0, stop=EXIT_1900)
    exact_exit, first_exit = first_opens(opens, start=EXIT_1900, stop=SESSION_MINUTES)
    both = (first_entry >= 0) & (first_exit >= 0)
    exact_scored = both | (pick == 0)
    regular_reopen = days >= REOPEN_1800_START
    # The observed 16:50 coverage screen is the published audit's proxy for early closes.
    late_close = pd.to_datetime(full["last_bar_ny"]).dt.strftime("%H:%M").ge("16:50").to_numpy()
    exact = trade_one(
        days, eligible, exact_scored, pick, entry=exact_entry, exit_=exact_exit, cost_bp=cost_bp
    )
    regular = trade_one(
        days,
        regular_reopen & late_close,
        exact_scored,
        pick,
        entry=exact_entry,
        exit_=exact_exit,
        cost_bp=cost_bp,
    )
    audit = {
        window: {
            "original_cross_roll_scored_sessions": int(np.sum(in_window & roll)),
            "original_cross_roll_traded_sessions": int(np.sum(in_window & roll & (h2_side != 0))),
            "original_cross_gap_scored_sessions": int(
                np.sum(in_window & original_ok & (safe_prev < 0))
            ),
            "original_reported_h2_trades": saved["h2"]["stats"]["desk"][window]["n_trades"],
            "first_print_trades_entering_after_1800": int(
                np.sum(in_window & both & (pick != 0) & (first_entry > 0))
            ),
            "first_print_trades_exiting_after_1900": int(
                np.sum(in_window & both & (pick != 0) & (first_exit > EXIT_1900))
            ),
        }
        for window, in_window in windows.items()
    }
    return {
        "table_1": {
            "h1": h1,
            "h2_published_sample": original,
            "reopen_gross_and_desk": unconditional,
        },
        "h2_corrected": corrected,
        "table_2": {
            "claude": pick_paper,
            "antigravity": _paper_round2_row("gemini"),
            "codex": _paper_round2_row("codex"),
        },
        "round_2_first_print": exact,
        "round_2_first_print_full_schedule_proxy": regular,
        "audit": audit,
    }


if __name__ == "__main__":
    print(json.dumps(compute(), indent=2, allow_nan=False))
