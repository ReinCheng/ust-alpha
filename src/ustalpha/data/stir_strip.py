"""Point-in-time STIR settlements and structures on dated outright contracts."""

from datetime import date, datetime
from functools import cache
from pathlib import Path
from typing import cast

import pandas as pd

from ustalpha.config import DATA_DIR
from ustalpha.data._duckdb import connect_utc
from ustalpha.data.frames import utc_frame
from ustalpha.data.store import _utc

ROOTS = ("GE", "SR3", "SR1", "ZQ")
THREE_MONTH_ROOTS = ("GE", "SR3")
STRIP_PATH = DATA_DIR / "features" / "v1" / "stir_strip"
MONTH_CODES = "FGHJKMNQUVXZ"
INDEX_POINTS_PER_BP = 0.01
USD_PER_BP = {"GE": 25.0, "SR3": 25.0, "SR1": 41.67, "ZQ": 41.67}

type DateBound = date | str | pd.Timestamp
type Weights = tuple[tuple[int, float], ...]


def read_stir_strip(
    root: str,
    start: DateBound | None = None,
    end: DateBound | None = None,
    *,
    asof: str | datetime | pd.Timestamp | None = None,
    path: Path = STRIP_PATH,
) -> pd.DataFrame:
    """Read one Globex root's outright strip with an optional publication cutoff.

    Args:
        root: GE, SR3, SR1 or ZQ.
        start: First CME trade date, inclusive.
        end: Last CME trade date, exclusive.
        asof: Tz-aware decision instant. Only rows available by that instant are returned.
        path: Versioned STIR strip directory.

    Returns:
        One row per live contract and trade date. Date columns are calendar dates, receipt and
        availability timestamps are UTC, prices and ticks are in index points, rates are percent,
        and open interest and cleared volume are in contracts. Missing marks stay missing.
    """
    if root not in ROOTS:
        msg = f"unknown STIR root {root!r}"
        raise ValueError(msg)
    parts = path / f"root={root}"
    if not any(parts.glob("year=*/part.parquet")):
        msg = f"no STIR strip for {root} under {path}"
        raise FileNotFoundError(msg)
    with connect_utc() as con:
        out = con.execute(
            """
            SELECT * EXCLUDE (root, year), root
            FROM read_parquet($parts, hive_partitioning = true)
            WHERE ($start::DATE IS NULL OR trade_date >= $start::DATE)
                AND ($end::DATE IS NULL OR trade_date < $end::DATE)
                AND ($asof::TIMESTAMPTZ_NS IS NULL OR available_at <= $asof::TIMESTAMPTZ_NS)
            ORDER BY trade_date, family, position NULLS LAST, last_trade_date, contract_key
            """,
            {
                "parts": str(parts / "year=*" / "part.parquet"),
                "start": None if start is None else pd.Timestamp(start).date(),
                "end": None if end is None else pd.Timestamp(end).date(),
                "asof": None if asof is None else _utc(asof),
            },
        ).df()
    date_columns = ("contract_month", "reference_start", "reference_end", "last_trade_date")
    return utc_frame(out.assign(**{col: out[col].dt.date for col in date_columns}))


@cache
def _weights() -> tuple[tuple[str, Weights], ...]:
    packs = {"whites": 1, "reds": 5, "greens": 9, "blues": 13}
    return (
        *((f"outright_{i}", ((i, 1.0),)) for i in range(1, 17)),
        *(
            (f"calendar_{i}_{i + lag}", ((i, 1.0), (i + lag, -1.0)))
            for lag in (1, 4)
            for i in range(1, 17 - lag)
        ),
        *((f"pack_{name}", tuple((i, 0.25) for i in range(p, p + 4))) for name, p in packs.items()),
        *((f"bundle_{n}", tuple((i, 1 / n) for i in range(1, n + 1))) for n in (4, 8, 12)),
        *(
            (f"fly_{i}_{i + 1}_{i + 2}", ((i, 1.0), (i + 1, -2.0), (i + 2, 1.0)))
            for i in range(1, 15)
        ),
        (
            "pack_fly_whites_reds_greens",
            tuple((i, w) for p, w in ((1, 0.25), (5, -0.5), (9, 0.25)) for i in range(p, p + 4)),
        ),
    )


def _session_id(session: pd.DataFrame) -> tuple[str, date]:
    identities = session[["root", "trade_date"]].drop_duplicates()
    if len(identities) != 1:
        msg = "expected exactly one root and trade date"
        raise ValueError(msg)
    return str(identities.iloc[0]["root"]), pd.Timestamp(identities.iloc[0]["trade_date"]).date()


def _quarterlies(session: pd.DataFrame) -> pd.DataFrame:
    rows = session.loc[session["family"].eq("quarterly"), ["contract_key", "position", "rate_pct"]]
    if rows["contract_key"].duplicated().any() or rows["position"].dropna().duplicated().any():
        msg = "duplicate key or quarterly position in one session"
        raise ValueError(msg)
    return rows


def _evaluate(rates: pd.Series, name: str) -> pd.Series:
    rates = rates.astype(float)
    return pd.Series(
        {
            key: sum(rates.get(i, float("nan")) * weight for i, weight in legs)
            for key, legs in _weights()
        },
        name=name,
    )


def strip_structures(session: pd.DataFrame) -> pd.Series:
    """Value outright, calendar, pack, bundle and fly structures in rate bp.

    Args:
        session: One root and CME trade date's strip rows, available after their snapshot cutoff.

    Returns:
        Rate bp by structure. Positions use the session's ranked quarterly settlements. Each
        structure with an absent leg is NaN. Monthly products and serials supply no quarterly legs.
    """
    _session_id(session)
    rates = _quarterlies(session).dropna(subset="position").set_index("position")["rate_pct"]
    return _evaluate(rates / INDEX_POINTS_PER_BP, "rate_bp")


def _position_changes(previous: pd.DataFrame, current: pd.DataFrame) -> pd.Series:
    today = _quarterlies(current).dropna(subset="position").set_index("position")
    prior = _quarterlies(previous).set_index("contract_key")["rate_pct"]
    prior_rates = prior.reindex(today["contract_key"]).set_axis(today.index)
    return (today["rate_pct"] - prior_rates) / INDEX_POINTS_PER_BP


def daily_structure_changes(previous: pd.DataFrame, current: pd.DataFrame) -> pd.Series:
    """Difference quarterly structures across two consecutive sessions of the same root.

    Args:
        previous: The immediately preceding CME session's strip, including unmarked contracts.
        current: The current CME session's strip, available by its snapshot cutoff.

    Returns:
        Rate bp changes by structure. Weights use current positions, with each leg differenced
        against its own dated key in ``previous``. A leg unmarked on either date produces NaN.
    """
    prev_root, prev_day = _session_id(previous)
    root, day = _session_id(current)
    if root != prev_root or day <= prev_day:
        msg = "daily changes require increasing session dates of one root"
        raise ValueError(msg)
    return _evaluate(_position_changes(previous, current), "change_bp")


def three_month_stir_changes(
    strip: pd.DataFrame, switch_date: DateBound, *, structure: str = "outright_1"
) -> pd.DataFrame:
    """Return one rate-bp change series with its declared GE or SR3 source per session.

    Args:
        strip: GE and SR3 strip rows, including missing-mark sessions. A session is a date
            observed in either root.
        switch_date: The last CME session assigned to GE, declared before using the series.
        structure: Name returned by ``strip_structures``.

    Returns:
        ``trade_date``, ``source``, ``change_bp`` and UTC ``available_at``. GE supplies changes
        through the switch date and SR3 supplies them afterward. The first session, the source
        boundary and a missing session in the selected root have no change.
    """
    try:
        legs = dict(_weights())[structure]
    except KeyError as exc:
        msg = f"unknown STIR structure {structure!r}"
        raise ValueError(msg) from exc
    switch = pd.Timestamp(switch_date).date()
    three_month = strip.loc[strip["root"].isin(THREE_MONTH_ROOTS)]
    if three_month.empty:
        msg = "expected GE or SR3 strip rows"
        raise ValueError(msg)
    sessions = {
        (str(root), pd.Timestamp(cast("DateBound", day)).date()): frame
        for (root, day), frame in three_month.groupby(["root", "trade_date"])
    }
    days = sorted({day for _, day in sessions})
    marks: list[tuple[date, str, float, pd.Timestamp | None]] = []
    previous = None
    prev_source = None
    for day in days:
        source = "GE" if day <= switch else "SR3"
        current = sessions.get((source, day))
        change_bp = float("nan")
        known_at = None
        if current is not None:
            known_at = cast("pd.Timestamp", current["available_at"].max())
            if previous is not None and source == prev_source:
                changes = _position_changes(previous, current)
                change_bp = sum(changes.get(i, float("nan")) * w for i, w in legs)
        marks.append((day, source, change_bp, known_at))
        previous, prev_source = current, source
    result = pd.DataFrame(marks, columns=["trade_date", "source", "change_bp", "available_at"])
    return result.assign(available_at=pd.to_datetime(result["available_at"], utc=True))
