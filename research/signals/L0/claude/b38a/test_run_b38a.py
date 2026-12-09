"""Known-answer tests of the L0 batch-38 screen A (``run_b38a.py``).

Run: ``uv run --locked pytest research/signals/L0/claude/b38a -q``. Synthetic data, except the seal
check of ``results.json``. The tests fix the seal (no DTS row on or after 2025-01-01), the
statement clock (S at P uses DTS dates up to P-3 only), the tercile rule, the bar clock (px(T) uses
bars starting before T, within 300 s) and the information-test sign.
"""

import importlib.util
import json
import math
import sys
from datetime import date, timedelta
from pathlib import Path
from types import ModuleType

import numpy as np
import pandas as pd
import pytest


def _load() -> ModuleType:
    path = Path(__file__).resolve().parent / "run_b38a.py"
    spec = importlib.util.spec_from_file_location("l0b38a_claude_run", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


R = _load()


def _weekdays(a: date, b: date) -> list[date]:
    out, d = [], a
    while d <= b:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def _frames(days: list[date], vals: list[float]) -> tuple[pd.DataFrame, pd.DataFrame]:
    t4 = pd.DataFrame(
        {
            "record_date": [d.isoformat() for d in days],
            "tax_deposit_type": "Withheld Income and Employment Taxes",
            "tax_deposit_today_amt": vals,
        }
    )
    t2 = pd.DataFrame(
        {
            "record_date": [d.isoformat() for d in days],
            "transaction_type": "Deposits",
            "transaction_catg": "Taxes - Withheld Individual/FICA",
            "transaction_today_amt": vals,
        }
    )
    return t4, t2


# ---- seal and splice ----------------------------------------------------------------------------


def test_withheld_drops_sealed_rows_and_splices() -> None:
    """Rows dated 2025-01-01 or later never enter W; table IV before the splice, II from it."""
    days = [
        date(2023, 2, 10),
        date(2023, 2, 13),
        date(2023, 2, 14),
        date(2024, 12, 31),
        date(2025, 1, 2),
    ]
    t4, t2 = _frames(days, [1.0, 2.0, 3.0, 4.0, 5.0])
    t2 = t2.assign(transaction_today_amt=[10.0, 20.0, 30.0, 40.0, 50.0])
    w = R.withheld_from_frames(t4, t2)
    assert max(w.index) < R.SEAL
    assert list(w.index) == days[:4]
    assert w.tolist() == [1.0, 2.0, 30.0, 40.0]


def test_withheld_rejects_duplicates() -> None:
    """A duplicate DTS date fails loudly."""
    d = [date(2015, 1, 5), date(2015, 1, 5)]
    t4, t2 = _frames(d, [1.0, 2.0])
    with pytest.raises(ValueError, match="duplicate"):
        R.withheld_from_frames(t4, t2.iloc[:0])


def test_results_json_respects_seal() -> None:
    """The stored run used nothing dated 2025-01-01 or later."""
    p = Path(__file__).resolve().parent / "results.json"
    if not p.is_file():
        pytest.skip("results.json not yet written")
    res = json.loads(p.read_text())
    assert date.fromisoformat(res["max_date_used"]) < date(2025, 1, 1)


# ---- statement clock --------------------------------------------------------------------------


def test_signal_uses_dts_up_to_p_minus_3_only() -> None:
    """Changing W on P-2 or later leaves G unchanged; changing P-3 moves it."""
    days = _weekdays(date(2010, 1, 1), date(2012, 12, 31))
    base = pd.Series(np.linspace(100, 200, len(days)), index=days)
    p = date(2012, 6, 1)
    t0 = R.signal_table(base, [p])
    i = days.index(p)
    assert t0["p1"].iloc[0] == days[i - 1]
    assert t0["p3"].iloc[0] == days[i - 3]
    later = base.copy()
    later.loc[days[i - 2]] = 1e6
    later.loc[days[i]] = 1e6
    assert R.signal_table(later, [p])["g"].iloc[0] == pytest.approx(t0["g"].iloc[0])
    moved = base.copy()
    moved.loc[days[i - 3]] = 1e6
    assert R.signal_table(moved, [p])["g"].iloc[0] > t0["g"].iloc[0]


def test_growth_known_answer() -> None:
    """Constant W doubling after one year gives G = 1."""
    days = _weekdays(date(2010, 1, 1), date(2012, 12, 31))
    w = pd.Series([1.0 if d < date(2011, 6, 1) else 2.0 for d in days], index=days)
    t = R.signal_table(w, [date(2012, 6, 1)])
    assert t["g"].iloc[0] == pytest.approx(1.0)
    assert not bool(t["straddle"].iloc[0])


def test_s_needs_12_previous_and_h1_36_previous() -> None:
    """S starts at the 13th release, the H1 side at the 49th."""
    days = _weekdays(date(2005, 1, 3), date(2012, 12, 31))
    rng = np.random.default_rng(3)
    w = pd.Series(100 + rng.normal(0, 5, len(days)), index=days)
    rel = [date(2007 + k // 12, k % 12 + 1, 10) for k in range(60)]
    t = R.signal_table(w, rel)
    assert t["s"].iloc[:12].isna().all()
    assert t["s"].iloc[12:].notna().all()
    assert t["side_h1"].iloc[:48].isna().all()
    assert t["side_h1"].iloc[48:].notna().all()
    assert (t["side_s3"].dropna() == -np.sign(t["s"].dropna())).all()


def test_splice_straddle_flag() -> None:
    """A release whose N and Y windows sit on both sides of 2023-02-14 is flagged."""
    days = _weekdays(date(2021, 1, 1), date(2024, 12, 31))
    w = pd.Series(1.0, index=days)
    t = R.signal_table(w, [date(2023, 1, 6), date(2023, 6, 2), date(2024, 6, 7)])
    assert t["straddle"].tolist() == [False, True, False]


def test_tercile_side() -> None:
    """Top tercile shorts, bottom longs, middle flat; short history gives NaN."""
    hist = np.arange(36, dtype=float)
    assert R.tercile_side(30.0, hist) == -1.0  # 31 below
    assert R.tercile_side(23.5, hist) == -1.0  # 24 below
    assert R.tercile_side(22.5, hist) == 0.0  # 23 below, 13 above
    assert R.tercile_side(11.5, hist) == 1.0  # 24 above
    assert R.tercile_side(12.5, hist) == 0.0
    assert math.isnan(R.tercile_side(1.0, hist[:35]))


# ---- bars ----------------------------------------------------------------------------------


def _tape(d: date, bars: dict[str, float], iid: int = 7) -> object:
    df = pd.DataFrame(
        {
            "ts": [R.ny_ns(d, k) for k in bars],
            "sess": [d] * len(bars),
            "iid": [iid] * len(bars),
            "close": list(bars.values()),
        }
    )
    return R.tape_from_frame(df)


def test_px_at_uses_bars_starting_before_t() -> None:
    """px(08:29:59) excludes the 08:29:59 bar; px(08:35) uses the 08:34:59 bar."""
    d = date(2015, 7, 2)
    tape = _tape(d, {"08:29:58": 100.0, "08:29:59": 101.0, "08:30:00": 102.0, "08:34:59": 103.0})
    assert R.px_at(tape, d, 7, R.ny_ns(d, "08:29:59")) == 100.0
    assert R.px_at(tape, d, 7, R.ny_ns(d, "08:35:00")) == 103.0
    assert math.isnan(R.px_at(tape, d, 8, R.ny_ns(d, "08:35:00")))


def test_px_at_stale_after_300s() -> None:
    """A last trade more than 300 s before the clock is no price."""
    d = date(2015, 1, 6)
    tape = _tape(d, {"14:54:59": 100.0})
    assert math.isnan(R.px_at(tape, d, 7, R.ny_ns(d, "15:00:00")))
    tape = _tape(d, {"14:55:00": 100.0})
    assert R.px_at(tape, d, 7, R.ny_ns(d, "15:00:00")) == 100.0


def test_ny_clock_daylight_saving() -> None:
    """15:00 New York is 20:00 UTC in winter and 19:00 UTC in summer."""
    w = pd.Timestamp(R.ny_ns(date(2015, 1, 6), "15:00:00"), unit="ns", tz="UTC")
    s = pd.Timestamp(R.ny_ns(date(2015, 7, 7), "15:00:00"), unit="ns", tz="UTC")
    assert (w.hour, s.hour) == (20, 19)


def test_event_prices_drop_roll() -> None:
    """A front change between P-1 and P drops the trade but keeps the information-test prices."""
    p1, p = date(2015, 3, 5), date(2015, 3, 6)
    df = pd.DataFrame(
        {
            "ts": [R.ny_ns(p1, "14:59:00"), R.ny_ns(p, "08:29:00"), R.ny_ns(p, "08:34:00")],
            "sess": [p1, p, p],
            "iid": [1, 2, 2],
            "close": [100.0, 100.0, 101.0],
        }
    )
    sig = pd.DataFrame({"release": [p], "p1": [p1]})
    px = R.event_prices(sig, R.tape_from_frame(df), {p1: 1, p: 2}, frozenset())
    assert px["why"].iloc[0] == "roll"
    assert math.isnan(px["entry"].iloc[0])
    assert px["post"].iloc[0] == 101.0


# ---- P&L and statistics ------------------------------------------------------------------------


def test_short_gains_when_price_falls() -> None:
    """Short side earns side x 1e4 x return / D in yield bp."""
    p1, p = date(2015, 3, 5), date(2015, 3, 6)
    sig = pd.DataFrame({"release": [p], "p1": [p1], "side_h1": [-1.0]})
    px = pd.DataFrame(
        {"release": [p], "entry": [100.0], "x0835": [99.0], "x1500": [99.0], "why": [None]}
    )
    tr, drops = R.arm_trades(sig, px, "ZN", side_col="side_h1", exit_col="x0835", rt=0.1)
    assert drops == {}
    assert tr["gross"].iloc[0] == pytest.approx(1e4 * 0.01 / 6.3)
    assert tr["window"].iloc[0] == "development"


def test_info_test_positive_when_yields_rise_with_s() -> None:
    """Dy rising with S gives a positive correlation and HC t."""
    rng = np.random.default_rng(1)
    s = rng.normal(size=200)
    dy = 2.0 * s + rng.normal(size=200)
    it = R.info_test(s, dy)
    assert it["corr"] > 0.8
    assert it["t_hc1"] > 10
    assert it["t_hc3"] > 10


def test_floored_t_not_above_iid() -> None:
    """The floored t is never larger than the iid t in absolute value."""
    rng = np.random.default_rng(2)
    x = rng.normal(0.1, 1.0, 500)
    assert abs(R.floored_t(x)) <= abs(R.iid_t(x)) + 1e-12


def test_pass_rule_items() -> None:
    """All three items needed; a negative recent correlation fails item 1."""
    info = {
        "development": {"corr": 0.3, "t_hc1": 2.5},
        "validation": {"corr": 0.1, "t_hc1": 0.5},
        "recent": {"corr": -0.1, "t_hc1": -0.2},
    }
    h1 = {w: {"net": 0.5, "gross_over_rt": 5.0} for w in R.WINDOWS}
    v = R.pass_rule(info, h1)
    assert v["items"] == {"item1": False, "item2": True, "item3": True}
    assert v["verdict"] == "reject"
    info["recent"]["corr"] = 0.05
    assert R.pass_rule(info, h1)["to_l1"]
