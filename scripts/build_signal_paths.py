#!/usr/bin/env python3
"""Average price path of each signal's traded contract around its clock (panel B of the explainer).

Usage:
    USTALPHA_DATA_DIR=<repo>/data uv run --locked python scripts/build_signal_paths.py [ID ...]

For each signal this reads the study extract (``data/studies/<key>/``) through
``ustalpha.studies.<key>``, keeps the events of the DEVELOPMENT window only (dates from
``configs/holdouts.toml``; extracts hold no holdout rows in the first place), builds one path per
event on a fixed grid of event time, normalises it to 0 at the reference time and writes
``research/signals/<ID>/signal_path.csv``: one row per grid point with the cross-event mean, a 95%
band (mean +/- 1.96 standard errors, events treated as independent) and the number of events. Only
these aggregates are written; no price, contract or date of any single event leaves the extract.
``scripts/build_signal_figures.py`` draws the figure from the CSV and needs no data.

Each path follows ONE contract from start to end (the contract the rule trades), so no path crosses
a roll. Event lists come from the studies' own committed event files where they exist (EOM-1,
FOMC-1, AUC-1), so the paths average exactly the events the published results average.
"""

import argparse
import datetime as dt
import importlib.util
import itertools
import math
import sys
import tomllib
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[1]
SIG = REPO / "research" / "signals"
NY = ZoneInfo("America/New_York")
DURATION = {"ZT": 1.9, "ZF": 4.1, "ZN": 6.3, "TN": 8.4, "ZB": 13.5, "UB": 18.5}
Z95 = 1.96
MIN_EVENTS = 10
COLUMNS = ("offset", "mean", "lower", "upper", "n")


def development(key: str) -> tuple[dt.date, dt.date]:
    """The development window of ``key`` in ``configs/holdouts.toml``."""
    cfg = tomllib.loads((REPO / "configs" / "holdouts.toml").read_text())
    a, b = cfg[key]["development"]
    return dt.date.fromisoformat(a), dt.date.fromisoformat(b)


def in_window(dates: pd.Series, window: tuple[dt.date, dt.date]) -> pd.Series:
    """Boolean mask of ``dates`` (anything ``pd.to_datetime`` reads) inside ``window``."""
    d = pd.to_datetime(dates).dt.date
    return (d >= window[0]) & (d <= window[1])


def aggregate(paths: pd.DataFrame) -> pd.DataFrame:
    """Mean, 95% band and count per grid point of an (event x offset) frame of path values."""
    n = paths.notna().sum()
    mean = paths.mean()
    se = paths.std(ddof=1) / np.sqrt(n)
    out = pd.DataFrame(
        {
            "offset": paths.columns,
            "mean": mean.to_numpy(),
            "lower": (mean - Z95 * se).to_numpy(),
            "upper": (mean + Z95 * se).to_numpy(),
            "n": n.to_numpy(),
        }
    )
    if (out["n"] < MIN_EVENTS).any():
        thin = out.loc[out["n"] < MIN_EVENTS, "offset"].tolist()
        raise ValueError(f"fewer than {MIN_EVENTS} events at offsets {thin}")
    return out


def write(sid: str, agg: pd.DataFrame, reference: float) -> Path:
    """Write ``signal_path.csv`` (rounded aggregates) after checking the normalisation."""
    ref = agg.loc[agg["offset"] == reference]
    if len(ref) != 1 or abs(float(ref["mean"].iloc[0])) > 1e-9:
        raise AssertionError(f"{sid}: path is not 0 at the reference offset {reference}")
    path = SIG / sid / "signal_path.csv"
    out = agg.copy()
    for c in ("mean", "lower", "upper"):
        out[c] = out[c].round(4)
    out["offset"] = out["offset"].astype(int)
    out.to_csv(path, index=False, columns=list(COLUMNS), lineterminator="\n")
    return path


def clock_utc(d: dt.date, hm: str) -> pd.Timestamp:
    """``hm`` New York on ``d`` as a UTC timestamp."""
    h, m = (int(x) for x in hm.split(":"))
    return pd.Timestamp(dt.datetime(d.year, d.month, d.day, h, m, tzinfo=NY)).tz_convert("UTC")


def load_study(sid: str) -> ModuleType:
    """Import Claude's committed study module of ``sid`` by path (it reads the extract itself)."""
    path = SIG / sid / "claude" / "study.py"
    spec = importlib.util.spec_from_file_location(f"{sid.replace('-', '').lower()}_study", path)
    if spec is None or spec.loader is None:
        raise ImportError(path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


# --------------------------------------------------------------------------- daily-mark signals


def trading_days(sessions: pd.DataFrame) -> list[dt.date]:
    """Regular CME sessions trading to at least 13:00 New York (EOM-1 amendment 1)."""
    ok = sessions["regular"] & (sessions["last_hm_own_date"] >= "13:00")
    return sorted(pd.to_datetime(sessions.loc[ok, "session_date"]).dt.date)


def daily_paths(
    bars: pd.DataFrame,
    days: list[dt.date],
    events: pd.DataFrame,
    *,
    offsets: range,
    reference: int,
    clock: str = "15:00",
) -> pd.DataFrame:
    """Price-bp path at ``clock`` on trading days ``day(event) + k`` for k in ``offsets``.

    ``events`` has ``date`` (the event day, a trading day) and ``contract`` (the symbol the rule
    held). Price on a day = close of the last bar of that contract starting before the clock on
    that session (the day's last trade on an early close). A path is 0 at ``reference``.
    """
    b = bars[["ts", "session_date", "symbol", "close"]].copy()
    b["session_date"] = pd.to_datetime(b["session_date"]).dt.date
    groups = dict(iter(b.groupby(["session_date", "symbol"], sort=False)))
    pos = {d: i for i, d in enumerate(days)}
    rows = {}
    for date, contract in zip(events["date"], events["contract"], strict=True):
        i = pos[date]
        px = {}
        for k in offsets:
            if not 0 <= i + k < len(days):
                continue
            d = days[i + k]
            g = groups.get((d, contract))
            if g is None:
                continue
            w = g.loc[g["ts"] < clock_utc(d, clock), "close"]
            if len(w):
                px[k] = float(w.iloc[-1])
        if reference not in px:
            continue
        rows[date] = {k: 1e4 * (p / px[reference] - 1) for k, p in px.items()}
    return pd.DataFrame.from_dict(rows, orient="index").reindex(columns=list(offsets))


def eom1() -> tuple[pd.DataFrame, float]:
    """EOM-1: ZN at 15:00 from E-9 to E+3 around each development month end, 0 at entry E-3."""
    from ustalpha.studies import eom1 as st  # noqa: PLC0415

    ev = pd.read_csv(SIG / "EOM-1" / "claude" / "events_zn.csv")
    ev = ev[(ev["window"] == "development") & in_window(ev["month_end"], development("eom1"))]
    events = pd.DataFrame(
        {"date": pd.to_datetime(ev["month_end"]).dt.date, "contract": ev["contract"]}
    )
    days = trading_days(st.sessions())
    paths = daily_paths(st.bars_1m("ZN"), days, events, offsets=range(-9, 4), reference=-3)
    return aggregate(paths), -3


def fomc1() -> tuple[pd.DataFrame, float]:
    """FOMC-1: ZN at 15:00 from T-5 to T+3 around each development meeting, 0 at entry T-2."""
    from ustalpha.studies import fomc1 as st  # noqa: PLC0415

    ev = pd.read_csv(SIG / "FOMC-1" / "claude" / "events_h1.csv")
    ev = ev[(ev["window"] == "development") & in_window(ev["date"], development("fomc1"))]
    events = pd.DataFrame({"date": pd.to_datetime(ev["date"]).dt.date, "contract": ev["contract"]})
    days = trading_days(st.sessions())
    paths = daily_paths(st.bars_1m("ZN"), days, events, offsets=range(-5, 4), reference=-2)
    return aggregate(paths), -2


# --------------------------------------------------------------------------- intraday signals


def minute_grid(
    bars: pd.DataFrame, origin: pd.Series, grid: np.ndarray
) -> dict[object, np.ndarray]:
    """Per event key: the last close before ``origin + x`` minutes for x in ``grid`` (NaN if none).

    ``bars`` has ``key``, ``ts`` (bar start, UTC) and ``close``; a bar starting before t has
    completed by t, so the price at t is the close of the last bar with ``ts < t``.
    """
    out = {}
    for key, g in bars.groupby("key", sort=False):
        x = ((g["ts"] - origin[key]) / pd.Timedelta(minutes=1)).to_numpy()
        close = g["close"].to_numpy()
        j = np.searchsorted(x, grid, side="left") - 1  # last bar starting strictly before x
        v = np.where(j >= 0, close[np.clip(j, 0, None)], np.nan)
        out[key] = v
    return out


def auc1() -> tuple[pd.DataFrame, float]:
    """AUC-1: the auctioned tenor's future, 10:00-16:15 on development auction days.

    Yield-equivalent bp (price bp / duration, sign flipped so up = yields up), 0 at 10:00 (the
    pre-leg entry), offsets in minutes from the 13:00 close. Front contract of the session.
    """
    from ustalpha.studies import auc1 as st  # noqa: PLC0415

    ev = pd.read_csv(SIG / "AUC-1" / "claude" / "events_p.csv")
    ev = ev[(ev["window"] == "development") & in_window(ev["auction_date"], development("auc1"))]
    grid = np.arange(-180, 196, 5)
    reference = -180
    paths = {}
    for root, e in ev.groupby("map_root"):
        b = st.bars_1m(str(root))
        b = b.loc[b["is_front"]] if "is_front" in b else b
        b = b[["ts", "session_date", "close"]].copy()
        b["key"] = pd.to_datetime(b["session_date"]).dt.date
        dates = set(pd.to_datetime(e["auction_date"]).dt.date)
        b = b.loc[b["key"].isin(dates)].sort_values("ts")
        origin = pd.Series({d: clock_utc(d, "13:00") for d in dates})
        for d, px in minute_grid(b, origin, grid).items():
            ref = px[grid == reference][0]
            if not math.isfinite(ref):
                continue
            paths[(d, root)] = -1e4 * (px / ref - 1) / DURATION[str(root)]
    frame = pd.DataFrame.from_dict(paths, orient="index", columns=grid)
    return aggregate(frame), reference


def gk112() -> tuple[pd.DataFrame, float]:
    """GK-112: ZN from 08:25 to 09:05 on development release mornings, in the fade's direction.

    The rule's position is -z1 (against the first minute, in units of the standardised move);
    each path is scaled by that position, so its mean is the rule's average P&L path. 0 at 08:31
    (the entry), offsets in minutes from 08:30. Front contract, 1-minute bars; the
    event list is the study's (``events_zn.csv``: date, release time, first-minute z).
    """
    from ustalpha.studies import gk112 as st  # noqa: PLC0415

    ev = pd.read_csv(SIG / "GK-112" / "claude" / "events_zn.csv")
    ev = ev[in_window(ev["session_date"], development("gk112")) & (ev["z1"] != 0)]
    dates = set(pd.to_datetime(ev["session_date"]).dt.date)
    b = st.bars_1m("ZN")[["ts", "session_date", "close"]].copy()
    b["key"] = pd.to_datetime(b["session_date"]).dt.date
    b = b.loc[b["key"].isin(dates)].sort_values("ts")  # development release sessions only
    origin = pd.Series(
        dict(zip(pd.to_datetime(ev["session_date"]).dt.date, pd.to_datetime(ev["t0"]), strict=True))
    )
    side = dict(zip(pd.to_datetime(ev["session_date"]).dt.date, -ev["z1"], strict=True))
    grid = np.arange(1, 36)  # from the entry: the first minute itself is the signal
    reference = 1
    paths = {}
    for d, px in minute_grid(b, origin, grid).items():
        ref = px[grid == reference][0]
        if math.isfinite(ref):
            paths[d] = side[d] * 1e4 * (px / ref - 1)
    frame = pd.DataFrame.from_dict(paths, orient="index", columns=grid)
    return aggregate(frame), reference


def seas1() -> tuple[pd.DataFrame, float]:
    """SEAS-1 (H1, ZN): 13:00-15:30 on development days, in the direction of the day so far.

    The rule takes sign(P(14:30) / P(previous day's 15:00) - 1) at 14:30 and exits at 15:00. Each
    path is the front contract of the day (the previous close in the same contract), signed by
    that position, in yield bp (price bp / 6.3), 0 at 14:30, offsets in minutes from 14:30.
    Trading days are the study's (``days_h1.csv``).
    """
    from ustalpha.studies import seas1 as st  # noqa: PLC0415

    days = pd.read_csv(SIG / "SEAS-1" / "claude" / "days_h1.csv")
    window = development("seas1")
    all_days = sorted(pd.to_datetime(days["date"]).dt.date)
    prev = {b: a for a, b in itertools.pairwise(all_days)}
    dev = [d for d in all_days if window[0] <= d <= window[1] and d in prev]
    b = st.bars_1m("ZN")[["ts", "session_date", "instrument_id", "close", "is_front"]].copy()
    b["session_date"] = pd.to_datetime(b["session_date"]).dt.date
    b = b.loc[b["session_date"].isin(set(dev) | {prev[d] for d in dev})]
    front = b.loc[b["is_front"]].groupby("session_date")["instrument_id"].first()
    grid = np.arange(-90, 61)
    reference = 0
    by = {k: g.sort_values("ts") for k, g in b.groupby(["session_date", "instrument_id"])}
    paths = {}
    for d in dev:
        if d not in front.index:
            continue
        iid = front[d]
        today, yday = by.get((d, iid)), by.get((prev[d], iid))
        if today is None or yday is None:
            continue
        close_prev = yday.loc[yday["ts"] < clock_utc(prev[d], "15:00"), "close"]
        if close_prev.empty:
            continue
        x = ((today["ts"] - clock_utc(d, "14:30")) / pd.Timedelta(minutes=1)).to_numpy()
        j = np.searchsorted(x, grid, side="left") - 1
        px = np.where(j >= 0, today["close"].to_numpy()[np.clip(j, 0, None)], np.nan)
        p1430 = px[grid == reference][0]
        if not math.isfinite(p1430):
            continue
        side = np.sign(p1430 / float(close_prev.iloc[-1]) - 1)
        if side != 0:
            paths[d] = side * 1e4 * (px / p1430 - 1) / DURATION["ZN"]
    frame = pd.DataFrame.from_dict(paths, orient="index", columns=grid)
    return aggregate(frame), reference


def oni1() -> tuple[pd.DataFrame, float]:
    """ONI-1: ZN in the trade's direction from 13:00 on signal day t to 08:00 on session t + 1.

    Events: development sessions with |z| >= 1.28 (the rule trades -sign(z)); the contract is the
    one the rule holds (front of session t + 1), followed on both sessions. Offsets are minutes of
    New York wall clock since 13:00 on t, with the overnight session placed as on a weekday (18:30
    = 330); 17:00-18:00 has no trading. Yield-equivalent bp signed by the trade, 0 at 13:00.
    """
    st = load_study("ONI-1")
    window = development("oni1")
    days, _ = st.session_dates()
    zn = st.load_bars("ZN")
    sig = st.build_signals(st.load_flows(), zn, days)
    night = st.build_night(zn, days)
    w = st.fade(sig["z_h1"])
    keep = (w != 0) & night["instrument_id_e"].notna()
    keep &= pd.Series(in_window(pd.Series(sig.index), window).to_numpy(), index=sig.index)
    events = pd.DataFrame(
        {
            "t": sig.index[keep],
            "next": night.loc[keep, "next"],
            "iid": night.loc[keep, "instrument_id_e"],
        }
    )
    events["side"] = w[keep].to_numpy()
    grid = np.arange(0, 1141, 5)  # 13:00 on t .. 08:00 on t + 1
    reference = 0
    b = zn[["session_date", "instrument_id", "off", "close"]]
    aft = b.merge(events, left_on=["session_date", "instrument_id"], right_on=["t", "iid"])
    aft = aft.loc[(aft["off"] >= 600) & (aft["off"] < 1020)].assign(x=lambda f: f["off"] - 780)
    ovn = b.merge(events, left_on=["session_date", "instrument_id"], right_on=["next", "iid"])
    ovn = ovn.loc[(ovn["off"] >= -360) & (ovn["off"] < 600)].assign(x=lambda f: f["off"] + 660)
    both = pd.concat([aft, ovn]).sort_values(["t", "x"])
    paths = {}
    side = dict(zip(events["t"], events["side"], strict=True))
    for t, g in both.groupby("t", sort=False):
        x, close = g["x"].to_numpy(), g["close"].to_numpy()
        j = np.searchsorted(x, grid, side="left") - 1
        px = np.where(j >= 0, close[np.clip(j, 0, None)], np.nan)
        if not math.isfinite(px[0]):
            continue
        paths[t] = side[t] * 1e4 * (px / px[0] - 1) / DURATION["ZN"]
    frame = pd.DataFrame.from_dict(paths, orient="index", columns=grid)
    return aggregate(frame), reference


BUILDERS: dict[str, Callable[[], tuple[pd.DataFrame, float]]] = {
    "EOM-1": eom1,
    "FOMC-1": fomc1,
    "AUC-1": auc1,
    "ONI-1": oni1,
    "GK-112": gk112,
    "SEAS-1": seas1,
}


def main() -> int:
    """Build the requested path aggregates."""
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("ids", nargs="*", default=list(BUILDERS))
    for sid in ap.parse_args().ids:
        agg, ref = BUILDERS[sid]()
        path = write(sid, agg, ref)
        print(
            f"{path.relative_to(REPO)}: {len(agg)} points, events {agg['n'].min()}-{agg['n'].max()}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
