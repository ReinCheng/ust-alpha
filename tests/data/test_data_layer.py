"""Data layer on a synthetic tree: sessions, normalisation, reference tables, flow, panel, store."""

import datetime as dt
from pathlib import Path

import pandas as pd
import pytest

from ustalpha.data import features, panels, reference, store
from ustalpha.data.normalize import QTY_NULL, UNKNOWN, tidy
from ustalpha.data.sessions import in_halt, session_date

D = dt.date
UTC = "UTC"


def ct(s: str) -> pd.Timestamp:
    return pd.Timestamp(s, tz="America/Chicago").tz_convert(UTC)


def test_session_date_rolls_at_17_ct() -> None:
    ts = pd.Series(
        [
            ct("2026-11-22 17:30"),  # Sunday evening -> Monday
            ct("2026-11-23 15:59"),  # Monday afternoon -> Monday
            ct("2026-11-23 17:00"),  # Monday 17:00 -> Tuesday
            ct("2026-11-27 17:30"),  # Friday evening (no trading) -> never Saturday
        ]
    )
    assert list(session_date(ts)) == [
        D(2026, 11, 23),
        D(2026, 11, 23),
        D(2026, 11, 24),
        D(2026, 11, 30),
    ]
    assert list(in_halt(pd.Series([ct("2026-11-23 16:30"), ct("2026-11-23 17:00")]))) == [
        True,
        False,
    ]
    with pytest.raises(ValueError, match="tz-aware"):
        session_date(pd.Series(pd.to_datetime(["2026-11-23 12:00"])))


def test_choose_fronts_follows_previous_volume_and_never_rolls_back() -> None:
    seen = pd.Timestamp("2026-01-01", tz=UTC), pd.Timestamp("2026-12-31", tz=UTC)
    defs = pd.DataFrame(
        {
            "instrument_id": [1, 2, 1],  # id 1 reused years later by another contract
            "raw_symbol": ["ZNZ6", "ZNH7", "ZNM9"],
            "expiration": pd.to_datetime(["2026-12-19", "2027-03-20", "2029-06-20"], utc=True),
            "first_seen": [seen[0], seen[0], pd.Timestamp("2029-01-01", tz=UTC)],
            "last_seen": [seen[1], seen[1], pd.Timestamp("2029-06-20", tz=UTC)],
        }
    )
    vol = pd.DataFrame(
        {
            "session_date": [D(2026, 11, 2)] * 2
            + [D(2026, 11, 3)] * 2
            + [D(2026, 11, 4)] * 2
            + [D(2026, 11, 5)] * 2,
            "instrument_id": [1, 2] * 4,
            "symbol": ["ZNZ6", "ZNH7"] * 4,
            "volume": [900, 10, 400, 600, 900, 50, 900, 50],  # flips on 11-03, back up on 11-04
        }
    )
    f = reference.choose_fronts(vol, defs)
    assert list(f["front_symbol"]) == ["ZNZ6", "ZNH7", "ZNH7"]  # sessions 11-03, 11-04, 11-05
    assert list(f["rolled"]) == [False, True, False]
    assert f.iloc[0]["second_symbol"] == "ZNH7"


def test_tidy_roots_sentinels_and_partitions() -> None:
    t = pd.to_datetime(["2026-11-23 15:00", "2026-11-24 15:00"], utc=True)
    defs = pd.DataFrame(
        {"ts_recv": t, "asset": ["ZN", ""], "rtype": 19, "publisher_id": 1, "symbol": ["ZNZ6", "X"]}
    )
    out = tidy(defs, "definition", {})
    assert list(out["root"]) == ["ZN", UNKNOWN]
    assert "rtype" not in out.columns
    assert list(out["_part"]) == ["year=2026", "year=2026"]
    st = pd.DataFrame({"ts_recv": t, "symbol": ["ZNZ6", "??"], "quantity": [QTY_NULL, 5]})
    out = tidy(st, "statistics", {"ZNZ6": "ZN"})
    assert list(out["root"]) == ["ZN", UNKNOWN]
    assert out["quantity"].isna().tolist() == [True, False]
    tb = pd.DataFrame({"ts_recv": t, "symbol": ["ZNZ6", "ZNZ6"]})
    assert list(tidy(tb, "tbbo", {"ZNZ6": "ZN"})["_part"]) == ["date=2026-11-23", "date=2026-11-24"]


def _write(df: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(path, index=False)


@pytest.fixture
def tree(tmp_path: Path) -> Path:
    """A tiny norm/v1 tree: ZN Dec/Mar outrights, two sessions, MDP2-style and MDP3 statistics."""
    norm = tmp_path / "norm" / "v1"
    defs = pd.DataFrame(
        {
            "ts_recv": pd.to_datetime(["2026-11-22 00:00"] * 2, utc=True),
            "instrument_id": [1, 2],
            "raw_symbol": ["ZNZ6", "ZNH7"],
            "instrument_class": ["F", "F"],
            "security_type": "FUT",
            "cfi": "",
            "expiration": pd.to_datetime(["2026-12-19", "2027-03-20"], utc=True),
            "activation": pd.to_datetime(["2026-03-20"] * 2, utc=True),
            "strike_price": float("nan"),
            "underlying": "",
            "underlying_id": 0,
            "min_price_increment": 1 / 64,
            "display_factor": 1.0,
            "contract_multiplier": 1,
            "unit_of_measure_qty": 1000.0,
            "currency": "USD",
            "group": "ZN",
            "exchange": "XCBT",
            "user_defined_instrument": "N",
            "leg_count": 0,
            "leg_index": 0,
            "asset": "ZN",
        }
    )
    _write(defs, norm / "definition" / "root=ZN" / "year=2026" / "a.parquet")
    minutes = [
        ct("2026-11-22 18:00"),
        ct("2026-11-22 18:01"),
        ct("2026-11-23 18:00"),
        ct("2026-11-23 18:01"),
    ]
    rows = []
    for m in minutes:
        for iid, sym, base in ((1, "ZNZ6", 100), (2, "ZNH7", 5)):
            second = m.date() == ct("2026-11-23 18:00").date()
            v = 1 if (second and iid == 1) else base  # volume moves to March in session 2
            rows.append(
                {
                    "ts_event": m,
                    "instrument_id": iid,
                    "symbol": sym,
                    "open": 110.0,
                    "high": 110.1,
                    "low": 109.9,
                    "close": 110.05,
                    "volume": v,
                }
            )
    bars = pd.DataFrame(rows)
    bars["session_date"] = session_date(bars["ts_event"]).to_numpy()
    _write(bars, norm / "ohlcv-1m" / "root=ZN" / "year=2026" / "a.parquet")
    st = pd.DataFrame(
        {
            "ts_recv": pd.to_datetime(
                ["2026-11-23 21:00", "2026-11-23 21:30", "2026-11-24 12:00"], utc=True
            ),
            "instrument_id": [1, 1, 1],
            "symbol": "ZNZ6",
            "ts_ref": pd.to_datetime(["2026-11-23", "2026-11-23", None]),
            "price": [110.0, 110.03125, float("nan")],
            "quantity": pd.array([pd.NA, pd.NA, 2_000_000], dtype="Int64"),
            "stat_type": [3, 3, 9],
            "stat_flags": [0, 1, 0],
            "update_action": 1,
        }
    )
    _write(st, norm / "statistics" / "root=ZN" / "year=2026" / "a.parquet")
    tb = pd.DataFrame(
        {
            "ts_recv": [ct("2026-11-22 18:00") + pd.Timedelta(seconds=s) for s in (5, 10, 20)],
            "instrument_id": [1, 1, 1],
            "symbol": "ZNZ6",
            "action": "T",
            "side": ["B", "A", "N"],
            "price": [110.0, 110.015625, 110.0],
            "size": [3, 2, 1],
            "bid_px_00": [109.984375] * 3,
            "ask_px_00": [110.0] * 3,
        }
    )
    _write(tb, norm / "tbbo" / "root=ZN" / "date=2026-11-23" / "a.parquet")
    return tmp_path


def test_reference_flow_panel_and_store_end_to_end(tree: Path) -> None:
    norm, ref = tree / "norm" / "v1", tree / "ref" / "v1"
    inst = reference.build_instruments(norm, ref)
    assert set(inst["raw_symbol"]) == {"ZNZ6", "ZNH7"}
    assert reference.build_daily_stats(norm, ref) == 1
    ds = pd.read_parquet(ref / "daily_stats")
    row = ds.iloc[0]
    assert row["settle_px"] == pytest.approx(110.03125)  # the final-flagged value wins
    assert bool(row["settle_final"])
    assert row["open_interest"] == 2_000_000  # no ts_ref: inferred trade date 2026-11-23
    assert bool(row["oi_date_inferred"])
    assert reference.build_session_volume(norm, ref) == 4
    rolls = reference.build_rolls(["ZN"], ref)
    assert list(rolls["front_symbol"]) == [
        "ZNZ6"
    ]  # session 11-24 follows 11-23's volume, not its own
    assert bool(rolls.iloc[0]["rolled"]) is False

    feats = tree / "features" / "v1"
    assert features.build_flow_1m("ZN", norm, feats) == 1
    flow = pd.read_parquet(feats / "flow_1m")
    assert (
        flow["buy_volume"].iloc[0],
        flow["sell_volume"].iloc[0],
        flow["unsigned_volume"].iloc[0],
    ) == (3, 2, 1)

    pan = tree / "panels"
    kw = {"norm": norm, "ref": ref, "features": feats, "panels": pan}
    n = panels.build_rates_1m("ZN", "v1", **kw, condition=tree / "none.parquet")
    assert n == 2  # session 11-24 only (11-23 has no previous session to choose a front from)
    with pytest.raises(FileExistsError):
        panels.build_rates_1m("ZN", "v1", **kw)

    con = store.connect(data=tree)
    b = store.bars("ZN", "2026-11-23T00:00Z", "2026-11-25T00:00Z", con)
    assert set(b["symbol"]) == {"ZNZ6"}
    assert str(b["ts"].dt.tz) == "UTC"
    assert isinstance(b["session_date"].iloc[0], dt.date)
    assert (b["available_at"] - b["ts"]).eq(pd.Timedelta(minutes=1)).all()
    before = store.stats_asof("ZN", "2026-11-23T21:15Z", con)
    after = store.stats_asof("ZN", "2026-11-24T13:00Z", con)
    assert before["settle_px"].isna().all()  # final settle printed at 21:30
    assert before["open_interest"].isna().all()
    assert after["settle_px"].iloc[0] == pytest.approx(110.03125)
    assert after["open_interest"].iloc[0] == 2_000_000
    with pytest.raises(ValueError, match="tz-aware"):
        store.bars("ZN", "2026-11-23", "2026-11-25", con)


def test_store_opens_quoted_parquet_path_in_utc(tmp_path: Path) -> None:
    data = tmp_path / "data's root"
    path = data / "ref" / "v1" / "instruments.parquet"
    _write(pd.DataFrame({"raw_symbol": ["ZNZ6"]}), path)

    with store.connect(data=data) as con:
        assert con.execute("SELECT current_setting('TimeZone')").fetchone() == ("UTC",)
        assert con.execute("SELECT raw_symbol FROM instruments").fetchall() == [("ZNZ6",)]
