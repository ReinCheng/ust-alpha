"""Known-answer tests of the CHART-2 screen's pure parts (``uv run --locked pytest <file>``)."""

import importlib.util
import sys
from datetime import date
from pathlib import Path
from types import ModuleType

import numpy as np
import pandas as pd


def _load() -> ModuleType:
    path = Path(__file__).with_name("chart2.py")
    spec = importlib.util.spec_from_file_location("chart2_screen", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


C2 = _load()


def _bars(
    o: list[float], h: list[float], lo: list[float], c: list[float], v: list[float]
) -> np.ndarray:
    return np.stack([np.asarray(x, dtype=float) for x in (o, h, lo, c, v)], axis=-1)


def test_pixel_rows_scale_and_volume() -> None:
    """Top row is the window high, bottom price row the window low; volume scales to the max."""
    n = C2.LOOKBACK
    h = [101.0] + [100.5] * (n - 1)
    lo = [100.0] * (n - 1) + [99.0]
    o = [100.2] * n
    c = [100.4] * n
    v = [10.0] * (n - 1) + [20.0]
    r = C2.pixel_rows(_bars(o, h, lo, c, v))
    assert r.shape == (n, 5)
    assert r[0, 1] == 0  # high of bar 0 is the window high
    assert r[-1, 2] == C2.PRICE_ROWS - 1  # low of the last bar is the window low
    assert r[-1, 4] == C2.VOL_ROWS
    assert r[0, 4] == np.ceil(C2.VOL_ROWS / 2)
    assert (r[:, 1] <= r[:, 3]).all()
    assert (r[:, 3] <= r[:, 2]).all()


def test_pixel_rows_flat_window_and_zero_volume() -> None:
    """A flat window sits on the middle row; no volume gives no volume bar."""
    n = C2.LOOKBACK
    r = C2.pixel_rows(_bars([5.0] * n, [5.0] * n, [5.0] * n, [5.0] * n, [0.0] * n))
    assert (r[:, :4] == (C2.PRICE_ROWS - 1) // 2).all()
    assert (r[:, 4] == 0).all()


def test_render_levels() -> None:
    """Span 1/3, open 2/3, close 1, volume 1 at the bottom rows."""
    rows = np.zeros((1, 1, C2.LOOKBACK, 5), dtype=np.uint8)
    rows[0, 0, 0] = [3, 1, 6, 5, 2]
    img = C2.render(rows)
    col = img[0, 0, :, 0]
    assert col[0] == 0.0
    assert np.isclose(col[1], 1 / 3)
    assert np.isclose(col[3], 2 / 3)
    assert col[5] == 1.0
    assert np.isclose(col[6], 1 / 3)
    assert col[7] == 0.0
    assert (col[C2.H_IMG - 2 :] == 1.0).all()
    assert col[C2.H_IMG - 3] == 0.0


def test_relvol_uses_prior_sessions_only() -> None:
    """Changing session s's own volume does not change its median, only its ratio."""
    rng = np.random.default_rng(0)
    v = rng.uniform(1, 2, size=(40, 3))
    base = C2.relvol(v)
    v2 = v.copy()
    v2[30:] *= 100.0
    after = C2.relvol(v2)
    assert np.allclose(base[:30], after[:30], equal_nan=True)
    assert np.isnan(base[: C2.RELVOL_MIN]).all()
    med = np.median(v[10:30, 1])
    assert np.isclose(base[30, 1], np.log(v[30, 1] / med))


def test_split_fold_never_trains_on_predicted_year() -> None:
    """Training and early-stopping sessions precede the predicted year; the split is by date."""
    days = pd.bdate_range("2010-06-07", "2018-12-31")
    ords = np.repeat([d.date().toordinal() for d in days], 3)
    for y in C2.TEST_YEARS:
        tr, va, te = C2.split_fold(ords, y)
        assert ords[tr].max() < ords[va].min()
        assert date.fromordinal(int(ords[va].max())).year < y
        assert {date.fromordinal(int(o)).year for o in ords[te]} == {y}
        assert abs(len(va) / (len(tr) + len(va)) - C2.VAL_FRAC) < 0.01


def test_eurodollar_decade_decoding() -> None:
    """GEM0 that stopped trading in June 2010 is 2010; one alive at the end of 2018 is 2020."""
    df = pd.DataFrame(
        {
            "instrument_id": [1, 1, 2, 2],
            "symbol": ["GEM0", "GEM0", "GEM0", "GEM0"],
            "session_date": [
                date(2010, 6, 7),
                date(2010, 6, 14),
                date(2010, 6, 15),
                date(2018, 12, 31),
            ],
        }
    )
    con = C2.eurodollar_contracts(df).set_index("instrument_id")
    assert con.loc[1, "ltd"] == date(2010, 6, 14)
    assert con.loc[2, "ltd"] == date(2020, 6, 15)


def test_nw_t_iid_matches_simple_t() -> None:
    """With lag 0 the Newey-West t is the plain t (population variance)."""
    x = np.array([1.0, -0.5, 2.0, 0.3, 0.1])
    t = x.mean() / (x.std() / np.sqrt(len(x)))
    assert np.isclose(C2.nw_t(x, 0), t)
