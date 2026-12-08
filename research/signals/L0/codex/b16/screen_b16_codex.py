"""Screen the four positioning and dealer cards in L0 batch 16, through 2022-12-31.

Rulings fixed before scoring:

* M6 and M7 use CFTC futures-only reports. Keep the documented ordinary Friday release clock.
  Drop shutdown estimates and inferred holiday delays without a confirmed actual release date.
* M6 requires all six named roots. Convert each report's long-minus-short contracts to USD DV01
  using the RISK-1 proxy, contract face value, and GSW curves public by that report's as-of day
  (the curve loader's ten-weekday lag). Take the change of that weighted sum from four calendar
  weeks earlier. Use 156 usable changes, including the current one. No fill for a missing root
  or four-week comparison. The leveraged-fund rule reverses the sign.
* M7 uses GE through the strip switch date and SR3 after it, keyed by report as-of date. Each
  root uses its own 156 public reports, including the current report and any pre-switch SR3
  history. Decile cutoffs use linear interpolation. A tie at both cutoffs is flat.
* M8 follows the explicit trade sign in the card: a high skew is long ZB and short ZF. Use the
  later availability of the required net coupon buckets for the week. Use matching legacy keys
  before April 2013 and add the two over-11-year bins after the January 2022 reporting break.
  Restart the 52-week normalizer at every break. Thursday holidays follow the table's clock.
* M9 uses the absolute level change in USD millions over four calendar weeks. Nonpositive levels
  are missing. Wednesday observations use Thursday 16:30 New York. When Thursday is a federal
  holiday, use 16:30 on the next federal business day because actual holiday release times are
  unavailable. Use a full 156 weeks including the current change. M6, M8 and M9 use sample SD.
* A trigger sets one unit per named leg through N marked sessions of exposure. Neutral releases
  leave the hold in force. A newer trigger replaces it and restarts the clock. The latest trigger
  wins if several share a mark. For a pair the hold clock counts each union session once, and the
  harness executes each leg at its own mark. The harness starts and ends each sample flat.
* Use the harness verdicts as specified. Bound the auxiliary GSW read and the booked EOM-1 read
  within each sample, preserving the engine's prior-curve-date P&L convention. Secondary p-values
  are one-sided normal tails of the daily net NW t, Holm-adjusted by card and sample.
"""

import io
import json
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, time, timedelta
from functools import cache
from pathlib import Path
from statistics import NormalDist
from typing import Any, Final, TextIO
from unittest.mock import patch

import numpy as np
import pandas as pd
from statsmodels.stats.multitest import multipletests

from ustalpha.config import DATA_DIR
from ustalpha.data.funding import business_days_after, ny_to_utc
from ustalpha.data.gsw import GSW_PATH, PUBLICATION_LAG_WEEKDAYS
from ustalpha.data.positioning import TFF_DIR
from ustalpha.risk.dv01 import futures_dv01_bp_series
from ustalpha.screen import (
    CardResult,
    LegSpec,
    Window,
    dumps_rows,
    marks,
    run_card,
    stir_pack,
    treasury,
    verdict,
    window,
)
from ustalpha.screen.engine import execution_index
from ustalpha.screen.windows import check_day
from ustalpha.units import spec

RUN_ID: Final = "codex-b16-20261207"
TFF_ROOTS: Final = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
STIR_ROOTS: Final = ("GE", "SR3")
POSITIONS: Final = ("asset_mgr", "lev_money")
# Non-TIPS net coupon buckets, as specified by the batch and the FR 2004 series breaks.
DEALER_KEYS: Final = {
    "SBP2013": ("PDPUSGCS36NOP", "PDPUSGCSM11NOP"),
    "SBN2013": ("PDPOSGSC-G3L6", "PDPOSGSC-G11"),
    "SBN2015": ("PDPOSGSC-G3L6", "PDPOSGSC-G11"),
    "SBN2022": ("PDPOSGSC-G3L6", "PDPOSGSC-G11L21", "PDPOSGSC-G21"),
}
CUSTODY_PATH: Final = DATA_DIR / "macro" / "custody_foreign_official_wmtsecl1.csv"
DEALER_PATH: Final = DATA_DIR / "funding" / "nyfed_primary_dealer.parquet"


@dataclass(frozen=True, slots=True, kw_only=True)
class Releases:
    """Weekly sides at their UTC publication times and aggregate input coverage."""

    sides: pd.DataFrame
    coverage: Mapping[str, Any]


@dataclass(frozen=True, slots=True, kw_only=True)
class Expression:
    """Variant name and signed unit per leg when the release's side is positive."""

    name: str
    legs: Mapping[str, LegSpec]
    weights: tuple[int, ...] = (1,)


@dataclass(frozen=True, slots=True, kw_only=True)
class Card:
    """The primary and secondary expressions of a frozen card."""

    number: str
    name: str
    holding_sessions: int
    releases: Callable[[Window], Releases]
    primary: Expression
    secondary: Expression


def bounded_csv(source: TextIO, end: date, date_header: str) -> pd.DataFrame:
    """Parse an ascending ISO-date CSV through end, stopping before the next row's values."""
    check_day(end, "CSV bound")
    header = next(
        (line for line in source if line.partition(",")[0].strip().casefold() == date_header), None
    )
    if header is None:
        msg = f"CSV is missing the {date_header} date header"
        raise ValueError(msg)
    previous = date.min
    with io.StringIO() as selected:
        selected.write(header)
        while label := source.read(10):
            day = date.fromisoformat(label)
            if day > end:
                break
            if day <= previous:
                msg = f"CSV dates are not strictly increasing at {day}"
                raise ValueError(msg)
            selected.write(label + source.readline())
            previous = day
        selected.seek(0)
        frame = pd.read_csv(selected)
    if frame.empty:
        msg = f"CSV has no observations through {end}"
        raise ValueError(msg)
    frame.columns = frame.columns.str.strip()
    return frame


@cache
def read_curve(end: date) -> pd.DataFrame:
    """Bound the GSW snapshot by observation date and add the documented UTC release lag."""
    with GSW_PATH.open(encoding="utf-8-sig", newline="") as source:
        frame = bounded_csv(source, end, "date")
    frame.columns = frame.columns.str.upper()
    par = frame.loc[:, frame.columns.str.startswith("SVENPY")]
    dates = pd.to_datetime(frame["DATE"], format="%Y-%m-%d", utc=True)
    return par.assign(date=dates, available_at=dates + pd.offsets.BDay(PUBLICATION_LAG_WEEKDAYS))


@cache
def bounded_booked_eom1(sample: str) -> pd.Series:
    """Read exactly the harness's EOM-1 exit-booked stream within the requested sample."""
    w = window(sample)
    if not verdict.BOOK_STREAMS.is_file():
        return pd.Series(dtype=float)
    frame = pd.read_parquet(
        verdict.BOOK_STREAMS,
        columns=["session_date", "net_bp"],
        filters=[
            ("sleeve", "=", verdict.EOM1_SLEEVE),
            ("session_date", ">=", w.start),
            ("session_date", "<=", w.end),
        ],
    )
    return frame.set_index("session_date")["net_bp"].sort_index()


def cutoff(w: Window) -> pd.Timestamp:
    """Exclusive upper bound for dated inputs and UTC publication times."""
    check_day(w.end, "input bound")
    return pd.Timestamp(w.end + timedelta(days=1), tz="UTC")


@cache
def read_tff(w: Window) -> pd.DataFrame:
    """Read only futures-only CFTC rows dated and published inside the upper bound."""
    columns = [
        "report_date",
        "contract",
        "available_at",
        "release_estimated",
        "open_interest_contracts",
        *(f"{trader}_{side}_contracts" for trader in POSITIONS for side in ("long", "short")),
    ]
    end = cutoff(w)
    return pd.read_parquet(
        TFF_DIR,
        columns=columns,
        filters=[
            ("year", "<=", w.end.year),
            ("report_type", "=", "futures_only"),
            ("contract", "in", [*TFF_ROOTS, *STIR_ROOTS]),
            ("report_date", "<", end),
            ("available_at", "<", end),
        ],
    )


def ordinary_cot(rows: pd.DataFrame) -> pd.DataFrame:
    """Keep only non-estimated same-week Friday releases at 15:30 New York."""
    local = rows["available_at"].dt.tz_convert(marks.NY)
    release_days = local.dt.tz_localize(None)
    report_days = rows["report_date"].dt.tz_localize(None)
    same_week = release_days.dt.to_period("W-SUN").eq(report_days.dt.to_period("W-SUN"))
    ordinary: pd.DataFrame = rows.loc[
        same_week
        & local.dt.day_of_week.eq(4)
        & local.dt.time.eq(time(15, 30))
        & ~rows["release_estimated"]
    ]
    return ordinary


def four_week_change(level: pd.Series) -> pd.Series:
    """Subtract the observation exactly four calendar weeks earlier, in the input's units."""
    weeks = pd.DatetimeIndex(level.index).tz_localize(None).to_period("W-SUN")
    earlier = level.set_axis(weeks).reindex(weeks - 4).to_numpy(dtype=float)
    change: pd.Series = level - earlier
    return change


def rolling_z(value: pd.Series, length: int) -> pd.Series:
    """Inclusive full-window sample z-score, dimensionless and causal."""
    trailing = value.rolling(length, min_periods=length)
    sd = trailing.std(ddof=1)
    return (value - trailing.mean()) / sd.where(sd.gt(0))


def z_side(z: pd.Series, threshold: float) -> pd.Series:
    """Return +1 at or above threshold, -1 at or below its negative, NaN through warm-up."""
    side = z.ge(threshold).astype(float) - z.le(-threshold).astype(float)
    return side.where(z.notna())


def at_release(sides: pd.DataFrame, available_at: pd.Series) -> pd.DataFrame:
    """Index weekly sides by the UTC release, ensuring the observation order is public order."""
    public = pd.DatetimeIndex(available_at.reindex(sides.index), name="available_at")
    if (
        public.tz is None
        or public.hasnans
        or not public.is_monotonic_increasing
        or not public.is_unique
    ):
        msg = "weekly observations need unique, ordered, tz-aware release times"
        raise ValueError(msg)
    return sides.set_axis(public.tz_convert("UTC"))


def contract_dv01_usd(report_dates: pd.DatetimeIndex, curve: pd.DataFrame) -> pd.DataFrame:
    """M6 USD DV01 per contract, using the curve public by each report's as-of close."""
    public = curve.assign(date=curve["available_at"])
    # The risk helper queries dates strictly before its label, so a curve public at UTC
    # midnight of the report day is included by using the following day's UTC label.
    labels = report_dates + pd.Timedelta(days=1)
    weights = {
        root: futures_dv01_bp_series(root, labels, curve=public).to_numpy(dtype=float)
        * (spec(root).face_usd / 1e4)
        for root in TFF_ROOTS
    }
    return pd.DataFrame(weights, index=report_dates)


def tffam_sides(tff: pd.DataFrame, curve: pd.DataFrame) -> pd.DataFrame:
    """M6 signed ZN targets, by the latest CFTC publication of the required basket."""
    fields = [f"{trader}_{side}_contracts" for trader in POSITIONS for side in ("long", "short")]
    if tff.duplicated(["report_date", "contract"]).any():
        msg = "CFTC rows repeat a report date and root"
        raise ValueError(msg)
    counts = tff.pivot_table(
        index="report_date", columns="contract", values=fields, aggfunc="first", dropna=False
    )
    weights = contract_dv01_usd(pd.DatetimeIndex(counts.index), curve)
    signals = {}
    for trader, hypothesis, direction in (("asset_mgr", "H1", 1), ("lev_money", "H2", -1)):
        longs = counts.loc[:, pd.IndexSlice[f"{trader}_long_contracts", :]].droplevel(0, axis=1)
        shorts = counts.loc[:, pd.IndexSlice[f"{trader}_short_contracts", :]].droplevel(0, axis=1)
        longs = longs.reindex(columns=TFF_ROOTS)
        shorts = shorts.reindex(columns=TFF_ROOTS)
        dv01_usd = ((longs - shorts) * weights).sum(axis=1, min_count=len(TFF_ROOTS))
        changes_usd_dv01 = four_week_change(dv01_usd).dropna()
        z = rolling_z(changes_usd_dv01, 156).reindex(counts.index)
        signals[hypothesis] = direction * z_side(z, 1.0)
    return at_release(pd.DataFrame(signals), tff.groupby("report_date")["available_at"].max())


def stir_side(net_share: pd.Series, length: int = 156) -> pd.Series:
    """Long at the bottom decile and short at the top decile of past and current shares."""
    trailing = net_share.rolling(length, min_periods=length)
    low = trailing.quantile(0.1)
    high = trailing.quantile(0.9)
    side = net_share.le(low).astype(float) - net_share.ge(high).astype(float)
    return side.where(low.notna() & high.notna())


def tffstir_sides(tff: pd.DataFrame) -> pd.DataFrame:
    """M7 signed pack targets using separate GE and SR3 report distributions."""
    rows = tff.sort_values(["contract", "report_date"])
    oi_contracts = rows["open_interest_contracts"]
    net_contracts = rows["lev_money_long_contracts"] - rows["lev_money_short_contracts"]
    net_share = net_contracts / oi_contracts.where(oi_contracts.gt(0))
    side = net_share.groupby(rows["contract"], sort=False).transform(stir_side)
    ge_selected = rows["report_date"].dt.date.le(marks.STIR_SWITCH)
    selected = rows.loc[rows["contract"].eq("GE").eq(ge_selected)].assign(side=side)
    by_report = selected.set_index("report_date").sort_index()
    return at_release(
        by_report["side"].to_frame("H1").assign(H2=by_report["side"]), by_report["available_at"]
    )


@cache
def load_tffam(w: Window) -> Releases:
    """Read M6 inputs before the sample bound, with pre-sample history for calibration."""
    rows = read_tff(w)
    source = rows.loc[rows["contract"].isin(TFF_ROOTS)]
    tff = ordinary_cot(source)
    return Releases(
        sides=tffam_sides(tff, read_curve(w.end)),
        coverage={
            "unconfirmed_report_dates_dropped": int(
                source["report_date"].nunique() - tff["report_date"].nunique()
            ),
            "complete_six_root_reports": int(
                tff.groupby("report_date")["contract"].nunique().eq(len(TFF_ROOTS)).sum()
            ),
        },
    )


@cache
def load_tffstir(w: Window) -> Releases:
    """Read M7 inputs at their ordinary release times, including pre-switch SR3 history."""
    rows = read_tff(w)
    source = rows.loc[rows["contract"].isin(STIR_ROOTS)]
    tff = ordinary_cot(source)
    return Releases(
        sides=tffstir_sides(tff),
        coverage={
            "unconfirmed_report_dates_dropped": int(
                source["report_date"].nunique() - tff["report_date"].nunique()
            ),
            "public_reports_by_root": tff["contract"].value_counts().to_dict(),
        },
    )


def frinv_sides(rows: pd.DataFrame) -> Releases:
    """M8 signed ZB targets and break coverage from observed nominal coupon positions."""
    sides: list[pd.DataFrame] = []
    coverage: dict[str, Any] = {}
    for era, series in rows.groupby("series_break", sort=False):
        belly, *long_end = DEALER_KEYS[str(era)]
        needed = [belly, *long_end]
        part = series.loc[series["keyid"].isin(needed)]
        if part.duplicated(["asof_date", "keyid"]).any():
            msg = f"dealer rows repeat an observation and bucket in {era}"
            raise ValueError(msg)
        buckets = part.pivot_table(
            index="asof_date", columns="keyid", values="value_usd_mn", aggfunc="first", dropna=False
        )
        buckets = buckets.reindex(columns=needed).sort_index()
        skew_usd_mn = buckets[long_end].sum(axis=1, min_count=len(long_end)) - buckets[belly]
        z = rolling_z(skew_usd_mn.asfreq("W-WED"), 52).reindex(skew_usd_mn.index)
        sides.append(
            at_release(
                pd.DataFrame({"H1": z_side(z, 1.5), "H2": z_side(z, 1.0)}),
                part.groupby("asof_date")["available_at"].max(),
            )
        )
        coverage[str(era)] = {
            "complete_weeks": int(skew_usd_mn.notna().sum()),
            "weeks_with_z_score": int(z.notna().sum()),
        }
    return Releases(sides=pd.concat(sides).sort_index(), coverage={"by_series_break": coverage})


@cache
def load_frinv(w: Window) -> Releases:
    """Read M8 Net USD millions and publication stamps through the sample's end."""
    end = cutoff(w)
    rows = pd.read_parquet(
        DEALER_PATH,
        columns=["asof_date", "available_at", "series_break", "keyid", "value_usd_mn"],
        filters=[
            ("asof_date", ">=", pd.Timestamp("2008-01-01", tz="UTC")),
            ("asof_date", "<", end),
            ("available_at", "<", end),
            ("series_break", "in", list(DEALER_KEYS)),
            ("keyid", "in", sorted({key for keys in DEALER_KEYS.values() for key in keys})),
        ],
    )
    return frinv_sides(rows)


def custody_levels(rows: pd.DataFrame) -> pd.DataFrame:
    """Timestamp custody observations in USD millions at their documented New York release."""
    days = pd.to_datetime(rows["observation_date"], format="%Y-%m-%d", utc=True)
    if not days.dt.day_of_week.eq(2).all() or days.duplicated().any():
        msg = "custody observations must have unique Wednesday labels"
        raise ValueError(msg)
    levels = pd.to_numeric(rows["WMTSECL1"].replace(".", np.nan)).astype(float)
    return (
        pd.DataFrame(
            {
                "level_usd_mn": levels.where(levels.gt(0)),
                "available_at": ny_to_utc(business_days_after(days, 1), time(16, 30)),
            },
            index=rows.index,
        )
        .set_axis(pd.DatetimeIndex(days))
        .sort_index()
    )


def custody_sides(levels: pd.DataFrame) -> pd.DataFrame:
    """M9 signed futures targets from the absolute four-week custody change."""
    change_usd_mn = four_week_change(levels["level_usd_mn"].asfreq("W-WED"))
    side = z_side(rolling_z(change_usd_mn, 156), 1.0).reindex(levels.index)
    return at_release(pd.DataFrame({"H1": side, "H2": side}), levels["available_at"])


@cache
def load_cust(w: Window) -> Releases:
    """Read M9 WMTSECL1 levels with enough pre-sample weeks to warm up."""
    with CUSTODY_PATH.open(encoding="utf-8-sig", newline="") as source:
        levels = custody_levels(bounded_csv(source, w.end, "observation_date"))
    public = levels.loc[levels["available_at"].lt(cutoff(w))]
    return Releases(
        sides=custody_sides(public),
        coverage={"missing_or_nonpositive_levels": int(public["level_usd_mn"].isna().sum())},
    )


def hold_targets(
    sides: pd.Series, clock: pd.DatetimeIndex, sessions: int, weights: Mapping[str, int]
) -> pd.DataFrame:
    """Map UTC release signals to fixed-length unit targets on marked sessions."""
    events = sides.loc[sides.isin((-1.0, 1.0))].sort_index()
    known = pd.DatetimeIndex(events.index).as_unit("ns")
    clock = clock.as_unit("ns")
    if (
        known.tz is None
        or clock.tz is None
        or not clock.is_unique
        or not clock.is_monotonic_increasing
    ):
        msg = "the release and unique ascending execution clocks must be tz-aware"
        raise ValueError(msg)
    entry = execution_index(clock.asi8, known.asi8)
    starts = pd.DataFrame({"side": events.to_numpy(dtype=float), "public": known}, index=entry)
    schedule = starts.groupby(level=0).last().reindex(pd.RangeIndex(len(clock)))
    side = schedule["side"].ffill(limit=sessions - 1).fillna(0.0)
    scheduled = pd.Series(clock - pd.Timedelta(nanoseconds=1), index=schedule.index)
    decisions = pd.DatetimeIndex(schedule["public"].fillna(scheduled), name="decision_at")
    return pd.DataFrame(
        {leg: side.to_numpy(dtype=float) * weight for leg, weight in weights.items()},
        index=decisions,
    )


def mark_clock(legs: Mapping[str, LegSpec], w: Window) -> tuple[pd.DatetimeIndex, int]:
    """Read the harness's marked calendar, with pre-sample sessions to age open holds."""
    clocks = []
    for leg in legs.values():
        if leg.pack is not None:
            pack = marks.stir_pack_marks(leg.pack, sample=w.sample)
            clocks.append(pack.set_index("trade_date")["mark_at"])
        elif leg.root is not None:
            outright = marks.treasury_marks([leg.root], sample=w.sample)
            clocks.append(outright.set_index("session_date")["available_at"])
    all_marks = pd.concat(clocks, axis=1).sort_index()
    in_window = all_marks.loc[w.start : w.end]
    missing = int(in_window.isna().any(axis=1).sum())
    return pd.DatetimeIndex(all_marks.min(axis=1)), missing


ZN: Final = {"ZN": treasury("ZN")}
ZF: Final = {"ZF": treasury("ZF")}
FLATTENER: Final = {"ZB": treasury("ZB"), "ZF": treasury("ZF")}
CARDS: Final = (
    Card(
        number="M6",
        name="TFFAM-1",
        holding_sessions=5,
        releases=load_tffam,
        primary=Expression(name="asset-manager", legs=ZN),
        secondary=Expression(name="leveraged-reversed", legs=ZN),
    ),
    Card(
        number="M7",
        name="TFFSTIR-1",
        holding_sessions=10,
        releases=load_tffstir,
        primary=Expression(name="reds", legs={"reds": stir_pack(5, 8)}),
        secondary=Expression(name="whites", legs={"whites": stir_pack(1, 4)}),
    ),
    Card(
        number="M8",
        name="FRINV-1",
        holding_sessions=5,
        releases=load_frinv,
        primary=Expression(name="z1.5", legs=FLATTENER, weights=(1, -1)),
        secondary=Expression(name="z1.0", legs=FLATTENER, weights=(1, -1)),
    ),
    Card(
        number="M9",
        name="CUST-1",
        holding_sessions=5,
        releases=load_cust,
        primary=Expression(name="zn", legs=ZN),
        secondary=Expression(name="zf", legs=ZF),
    ),
)


def run_variant(
    card: Card, hypothesis: str, variant: Expression
) -> tuple[CardResult, dict[str, Any]]:
    """Run one variant once per sample using the shared screen."""
    active = window("development")
    coverage: dict[str, Any] = {}
    weights = dict(zip(variant.legs, variant.weights, strict=True))

    def signal(w: Window) -> pd.DataFrame:
        nonlocal active
        active = w
        source = card.releases(w)
        sides = source.sides[hypothesis]
        in_window = w.clip(sides).dropna()
        clock, missing = mark_clock(variant.legs, w)
        coverage[w.sample] = {
            **source.coverage,
            "scored_releases": len(in_window),
            "first_scored_release": None if in_window.empty else in_window.index[0].isoformat(),
            "last_scored_release": None if in_window.empty else in_window.index[-1].isoformat(),
            "positive_triggers": int(in_window.eq(1).sum()),
            "negative_triggers": int(in_window.eq(-1).sum()),
            "sessions_with_a_missing_leg": missing,
        }
        return hold_targets(sides, clock, card.holding_sessions, weights)

    # The regular GSW loader and the booked reference materialize their whole snapshots.
    # Supply the same source rows, bounded at read time, for this run only.
    with (
        patch.object(marks, "_gsw", lambda: read_curve(active.end)),
        patch.object(verdict, "eom1_booked", bounded_booked_eom1),
    ):
        result = run_card(
            signal, variant.legs, f"{card.name}/{hypothesis}/{variant.name}", run_id=RUN_ID
        )
    return result, coverage


def result_json(result: CardResult, coverage: Mapping[str, Any]) -> dict[str, Any]:
    """Export harness diagnostics and best-five-day share in each sample at decision size."""
    out = result.to_json()
    for name, record in out["samples"].items():
        record.pop("round_trip_bp")
        record.pop("cost_per_trade_bp")
        net_bp = result.results[name].simulation.daily["net_bp"]
        total_net_bp = float(net_bp.sum())
        record["top5_day_share"] = (
            float(net_bp.nlargest(5).sum()) / total_net_bp if total_net_bp > 0 else None
        )
    out["input_coverage"] = coverage
    return out


def holm_secondaries(results: Sequence[CardResult]) -> dict[str, Any]:
    """Holm one-sided daily net p-values independently for each sample and secondary family."""
    out: dict[str, Any] = {}
    for sample in ("development", "validation"):
        t_values = [r.results[sample].verdict.nw_t_net for r in results]
        raw = [NormalDist().cdf(-t) if math.isfinite(t) else None for t in t_values]
        _, adjusted, _, _ = multipletests([1.0 if p is None else p for p in raw], method="holm")
        out[sample] = {
            r.card_id: {"p_one_sided": p, "p_holm": None if p is None else float(adj)}
            for r, p, adj in zip(results, raw, adjusted, strict=True)
        }
    return out


def main() -> None:
    """Run the four frozen cards and write the aggregate JSON and harness trial rows."""
    out: dict[str, Any] = {}
    trials = []
    for card in CARDS:
        h1, primary_coverage = run_variant(card, "H1", card.primary)
        h2, secondary_coverage = run_variant(card, "H2", card.secondary)
        out[card.name] = {
            "card": card.number,
            "H1": result_json(h1, primary_coverage),
            "secondaries": [result_json(h2, secondary_coverage)],
            "holm_secondaries": holm_secondaries([h2]),
        }
        trials.extend(h1.trial_rows(note="Registered primary, batch 16 sleeve track."))
        trials.extend(h2.trial_rows(note="Registered secondary. Only H1 decides admission."))
    folder = Path(__file__).resolve().parent
    (folder / "results.json").write_text(json.dumps(out, indent=2, allow_nan=False) + "\n")
    (folder / "trials.jsonl").write_text(dumps_rows(trials))


if __name__ == "__main__":
    main()
