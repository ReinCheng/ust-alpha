"""Point-in-time STIR settlements and structures on dated outright contracts.

Conventions:
    - Rate-bp sign: structure levels and changes are expressed in implied **rate basis points**
      (``rate_pct / 0.01 = (100 - settle_px) * 100``). A positive change means the implied rate
      rose and the IMM futures price fell; long-futures IMM price P&L has the opposite sign
      (``-change_bp``).
    - Forward positions and accruing stubs: backward-looking compounded-in-arrears contracts
      (``SR3`` once ``reference_start <= trade_date``, and front-month ``SR1`` / ``ZQ``) accrue
      realized fixings during their reference period, so their effective mark-to-market DV01 decays
      linearly from ``USD_PER_BP[root]`` toward ``USD 0/bp`` as the period elapses. The strip keeps
      ``position`` unchanged (``position = 1`` is the accruing ``SR3`` stub) for backward
      compatibility, while ``forward_position`` ranks only live quarterly contracts whose reference
      period has not started (``reference_start > trade_date``). Quarterly packs, bundles, spreads,
      flies and stitched ``GE -> SR3`` changes index by ``forward_position``, so ``SR3`` packs
      match CME listed packs (raw positions 2-5, 6-9, 10-13, 14-17) and ``GE`` position ``k``
      aligns with ``SR3`` ``forward_position = k`` at the switch.
"""

from datetime import date, datetime
from functools import cache
from pathlib import Path
from typing import Literal, cast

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
type WeightsAsOf = Literal["t", "t-1"]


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
        and open interest and cleared volume are in contracts. ``position`` ranks all live
        contracts in the family (keeping the accruing ``SR3`` front at ``position = 1``, whose
        effective DV01 decays linearly toward zero over the quarter), while ``forward_position``
        ranks only live quarterly contracts with ``reference_start > trade_date``. Missing marks
        stay missing without shifting later contracts' positions.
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
            ORDER BY trade_date, family, position NULLS LAST, contract_month, last_trade_date,
                contract_key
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
    required = ("family", "contract_key", "forward_position", "rate_pct")
    missing = [col for col in required if col not in session.columns]
    if missing:
        msg = f"missing required STIR strip columns: {', '.join(missing)}"
        raise ValueError(msg)
    rows = session.loc[
        session["family"].eq("quarterly"), ["contract_key", "forward_position", "rate_pct"]
    ]
    if (
        rows["contract_key"].duplicated().any()
        or rows["forward_position"].dropna().duplicated().any()
    ):
        msg = "duplicate key or quarterly forward_position in one session"
        raise ValueError(msg)
    return rows


def _has_marked_quarterlies(session: pd.DataFrame) -> bool:
    return bool(len(_quarterlies(session).dropna(subset=["forward_position", "rate_pct"])))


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
            Must include ``forward_position``.

    Returns:
        Implied rate bp (``(100 - settle_px) * 100``) by structure, so higher values indicate
        higher implied rates and lower IMM futures prices. Legs are indexed by
        ``forward_position`` (quarterly contracts whose reference period has not started), which
        excludes the accruing ``SR3`` stub (whose effective DV01 decays linearly toward zero over
        the quarter), matches CME listed ``SR3`` packs (raw positions 2-5, 6-9, 10-13, 14-17), and
        aligns ``GE`` position ``k`` with ``SR3`` ``forward_position = k``. Each structure with an
        absent leg is NaN. Monthly products and serials supply no quarterly legs.
    """
    _session_id(session)
    rates = (
        _quarterlies(session)
        .dropna(subset="forward_position")
        .set_index("forward_position")["rate_pct"]
    )
    return _evaluate(rates / INDEX_POINTS_PER_BP, "rate_bp")


def _validate_weights_asof(weights_asof: WeightsAsOf) -> None:
    if weights_asof not in ("t", "t-1"):
        msg = f"weights_asof must be 't' or 't-1', got {weights_asof!r}"
        raise ValueError(msg)


def _position_changes(
    previous: pd.DataFrame, current: pd.DataFrame, *, weights_asof: WeightsAsOf = "t"
) -> pd.Series:
    _validate_weights_asof(weights_asof)
    if weights_asof == "t":
        today = (
            _quarterlies(current).dropna(subset="forward_position").set_index("forward_position")
        )
        prior = _quarterlies(previous).set_index("contract_key")["rate_pct"]
        prior_rates = prior.reindex(today["contract_key"]).set_axis(today.index)
        return (today["rate_pct"] - prior_rates) / INDEX_POINTS_PER_BP
    prior_ranked = (
        _quarterlies(previous).dropna(subset="forward_position").set_index("forward_position")
    )
    today_by_key = _quarterlies(current).set_index("contract_key")["rate_pct"]
    today_rates = today_by_key.reindex(prior_ranked["contract_key"]).set_axis(prior_ranked.index)
    return (today_rates - prior_ranked["rate_pct"]) / INDEX_POINTS_PER_BP


def daily_structure_changes(
    previous: pd.DataFrame,
    current: pd.DataFrame,
    *,
    weights_asof: WeightsAsOf = "t",
) -> pd.Series:
    """Difference quarterly structures across two consecutive sessions of the same root.

    Args:
        previous: The immediately preceding marked CME session's strip, including unmarked
            contracts.
        current: The current CME session's strip, available by its snapshot cutoff.
        weights_asof: ``"t"`` (default) selects structure legs by ``current``'s
            ``forward_position``; ``"t-1"`` fixes structure legs as of ``previous``'s
            ``forward_position`` and holds those dated contracts into ``current`` (matching
            strategies that fix pack/bundle legs at the prior close across quarterly roll days).

    Returns:
        Rate bp changes (``(rate_pct_t - rate_pct_prev) / 0.01``) by structure. Positive values
        mean the implied rate rose and the IMM futures price fell; long-futures IMM price P&L is
        ``-change_bp``. Every leg is differenced strictly against its own dated ``contract_key``
        (never across contracts), using ``forward_position`` so ``SR3`` structures exclude the
        decaying-DV01 accruing stub and match CME listed packs. A leg unmarked or absent on either
        date produces NaN.
    """
    _validate_weights_asof(weights_asof)
    prev_root, prev_day = _session_id(previous)
    root, day = _session_id(current)
    if root != prev_root or day <= prev_day:
        msg = "daily changes require increasing session dates of one root"
        raise ValueError(msg)
    return _evaluate(_position_changes(previous, current, weights_asof=weights_asof), "change_bp")


def three_month_stir_changes(
    strip: pd.DataFrame,
    switch_date: DateBound,
    *,
    structure: str = "outright_1",
    weights_asof: WeightsAsOf = "t",
) -> pd.DataFrame:
    """Return one rate-bp change series with its declared GE or SR3 source per session.

    Args:
        strip: GE and SR3 strip rows, including any missing-mark sessions. Must include
            ``forward_position``. A session is a date observed in either root.
        switch_date: The last CME session assigned to GE, declared before using the series.
        structure: Name returned by ``strip_structures``.
        weights_asof: ``"t"`` (default) or ``"t-1"`` leg-weight convention passed to
            ``daily_structure_changes``.

    Returns:
        ``trade_date``, ``source``, ``change_bp`` and UTC ``available_at``. Values are in rate bp
        (positive = rate rose / IMM futures price fell; long-futures P&L = ``-change_bp``) and
        index legs by ``forward_position`` so ``GE`` position ``k`` aligns with ``SR3``
        ``forward_position = k`` at the switch (excluding the accruing ``SR3`` stub). GE supplies
        changes through ``switch_date`` and SR3 supplies them afterward. Sessions with no marked
        quarterly settlements in the selected root (e.g. unmarked US holidays or missing-root
        dates) produce NaN on that date and carry ``previous`` forward so the next marked session
        spans them within one contract (PROCESS 2b). The first marked session and the ``GE -> SR3``
        source boundary always have NaN change.
    """
    _validate_weights_asof(weights_asof)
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
    previous: pd.DataFrame | None = None
    prev_source: str | None = None
    for day in days:
        source = "GE" if day <= switch else "SR3"
        current = sessions.get((source, day))
        change_bp = float("nan")
        known_at: pd.Timestamp | None = None
        has_mark = False
        if current is not None:
            known_at = cast("pd.Timestamp", current["available_at"].max())
            has_mark = _has_marked_quarterlies(current)
            if has_mark and previous is not None and source == prev_source:
                changes = _position_changes(previous, current, weights_asof=weights_asof)
                change_bp = sum(changes.get(i, float("nan")) * w for i, w in legs)
        marks.append((day, source, change_bp, known_at))
        if has_mark:
            previous, prev_source = current, source
    result = pd.DataFrame(marks, columns=["trade_date", "source", "change_bp", "available_at"])
    return result.assign(available_at=pd.to_datetime(result["available_at"], utc=True))
