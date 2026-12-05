"""SPK-1 round 1 (claude): Fed Chair speeches outside the FOMC blackout and Treasury futures.

Implements ``research/signals/SPK-1/README.md`` (the pre-registration) from the brief
``research/briefs/signal_spk1_study.md``:

- H1: after each Chair speech or testimony outside the blackout with 08:00 <= S <= 14:45 New York
  (S = the release time on the text's cover), follow the sign of ZF's move from P(S) to P(S + 15)
  with one unit (USD 3k DV01), entry at P(S + 16), exit at P(S + 120).
- H2: long one unit of ZN from the 15:00 mark of the session before to P(S + 30), same events.
- Benchmark (b) on matched non-speech days, diagnostics (i)-(v), the six-test secondary family with
  Holm, the kill criteria, a deflated Sharpe over every strategy variant, causality self-checks.

Clock rule: P(t) is the close of the last 1-minute bar starting strictly before t, in the event's
contract (the front of the session of S), searching back at most 5 minutes in the same session.
Bars are stamped at their start (UTC). An order at a clock in (S, S + 30] pays four times the desk
cost per order (the pre-registration's event-time interval [S, S + 30]; P(S) itself is the close
of the bar before S, so the pre-registration prices an order at S at 1x, see secondary 6).

Run from the repository root::

    USTALPHA_DATA_DIR=<extract> .venv/bin/python research/signals/SPK-1/claude/study.py

Writes ``results.json``, ``trials.jsonl``, ``events.csv`` and ``exclusions.csv`` next to this
file. No raw price, volume or cost parameter is written.
"""

import hashlib
import json
import math
import re
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Self, cast
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd
from scipy import stats as sps

from ustalpha.eval import desk_cost
from ustalpha.studies import spk1

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
NY = ZoneInfo("America/New_York")
CUT = date(2023, 1, 1)  # first holdout date; nothing on or after it is read or used
RUN_ID = "claude-r1-20261205"
COST_ID = "desk-v1"
WINDOWS: dict[str, tuple[date, date]] = {
    "development": (date(2010, 6, 7), date(2018, 12, 31)),
    "validation": (date(2019, 1, 1), date(2022, 12, 31)),
}
DURATION = {"ZT": 1.9, "ZF": 4.1, "ZN": 6.3, "ZB": 13.5}  # CRV-1 fixed durations
UNIT_K = desk_cost.DECISION_K  # USD k DV01 per order (3k): the only size reported
EVENT_MULT = 4.0  # desk cost multiplier for an order inside the event window
EVENT_SPAN_MIN = 30
FEE_USD = 2.50  # stress: per contract per round trip
SEARCH_MIN = 5
MIN_NS = 60_000_000_000
EPOCH = date(1970, 1, 1)
CHAIR_END = (("Bernanke", date(2014, 1, 31)), ("Yellen", date(2018, 2, 3)))
TITLE_RE = re.compile(
    r"outlook|monetary policy|econom|inflation|labor market|employment|interest rate"
    r"|balance sheet|normali[sz]ation|recovery",
    re.IGNORECASE,
)
OTHER_ROLES = ("Vice Chair", "Vice Chair for Supervision", "Governor")
S_DEPENDENT = (
    "outside_0800_1445",
    "release_in_signal_window",
    "same_day_within_120",
    "near_chair_item",
)
PRICE_REASONS = ("missing_price", "no_front", "m_zero")
WATCH_P = 0.067  # Holm-adjusted one-sided p equal to t = 1.5
PAPER = {
    "source": "Swanson and Jayawickrema (2023, v1.0), Tables 1-2, as quoted in the pre-registration"
    " (README section 0)",
    "table1_sd_bp": {"10y_chair": 3.8, "10y_fomc": 3.7, "2y_chair": 4.7, "2y_fomc": 5.2},
    "table2_mean_abs_bp": {
        "5y_chair": 3.34,
        "5y_fomc": 2.98,
        "10y_chair": 2.71,
        "10y_fomc": 2.28,
        "10y_vice_chair": 1.14,
    },
}

type Key = tuple[str, int, str]  # root, instrument id, symbol
type Json = dict[str, Any]


# ----------------------------------------------------------------------------- time helpers


def eday(d: date) -> int:
    """Days since 1970-01-01 (the session id used throughout)."""
    return (d - EPOCH).days


def from_eday(n: int) -> date:
    """Inverse of ``eday``."""
    return EPOCH + timedelta(days=int(n))


def ny_ns(d: date, hh: int, mm: int) -> int:
    """UTC nanoseconds of New York wall clock ``hh:mm`` on ``d`` (daylight saving applied)."""
    return pd.Timestamp(datetime.combine(d, time(hh, mm), tzinfo=NY)).as_unit("ns").value


def clock_of(ns: int) -> str:
    """New York ``HH:MM`` of a UTC nanosecond instant."""
    return pd.Timestamp(ns, tz="UTC").tz_convert(NY).strftime("%H:%M")


def minutes_of(clock: str) -> int:
    """Minutes after midnight of ``HH:MM``."""
    hh, mm = clock.split(":")
    return int(hh) * 60 + int(mm)


def chair_of(d: date) -> str:
    """The Chair in office on ``d`` (Bernanke to 2014-01-31, Yellen to 2018-02-03, Powell)."""
    for name, end in CHAIR_END:
        if d <= end:
            return name
    return "Powell"


def window_of(d: date) -> str:
    """``development``, ``validation`` or ``''`` (outside both) for a speech date."""
    for name, (a, b) in WINDOWS.items():
        if a <= d <= b:
            return name
    return ""


def event_mult(offset_min: int) -> float:
    """Desk-cost multiplier of an order ``offset_min`` minutes after S (4x inside (S, S + 30])."""
    return EVENT_MULT if 0 < offset_min <= EVENT_SPAN_MIN else 1.0


def records_of(frame: pd.DataFrame) -> list[Any]:
    """Rows of a frame as attribute namespaces (typed ``Any``; replaces ``itertuples``)."""
    return [
        SimpleNamespace(**{str(k): v for k, v in rec.items()})
        for rec in frame.to_dict(orient="records")
    ]


# ----------------------------------------------------------------------------- prices


@dataclass(frozen=True, slots=True, kw_only=True)
class Bars:
    """One contract's 1-minute bars: start (UTC ns), close (points), CME session (epoch day)."""

    ts: npt.NDArray[np.int64]
    close: npt.NDArray[np.float64]
    sess: npt.NDArray[np.int64]


@dataclass(frozen=True, slots=True, kw_only=True)
class Px:
    """A price at a clock: the bar's close and the bar's start (UTC ns)."""

    close: float
    bar_ns: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Book:
    """Every contract's bars and the front contract of each (root, session)."""

    series: dict[Key, Bars]
    front: dict[tuple[str, int], Key]

    def corrupt(self, root: str, cutoff_ns: int, seed: int) -> Self:
        """A copy with every ``root`` close of a bar starting at or after the cutoff scrambled."""
        rng = np.random.default_rng(seed)
        out = dict(self.series)
        for key, bars in self.series.items():
            if key[0] != root:
                continue
            bad = bars.ts >= cutoff_ns
            close = bars.close.copy()
            close[bad] = close[bad] * rng.uniform(0.9, 1.1, int(bad.sum()))
            out[key] = replace(bars, close=close)
        return replace(self, series=out)


def price_at(bars: Bars, t_ns: int, sess: int) -> Px | None:
    """P(t): close of the last bar starting strictly before t, <= 5 minutes back, same session."""
    i = int(np.searchsorted(bars.ts, t_ns, side="left")) - 1
    if i < 0 or bars.ts[i] < t_ns - SEARCH_MIN * MIN_NS or bars.sess[i] != sess:
        return None
    return Px(close=float(bars.close[i]), bar_ns=int(bars.ts[i]))


def mark_1500(bars: Bars, sess: int) -> Px | None:
    """C1 mark: close of the 14:59 bar, fallback the last bar 14:00-14:59 (same session)."""
    d = from_eday(sess)
    t15 = ny_ns(d, 15, 0)
    i = int(np.searchsorted(bars.ts, t15, side="left")) - 1
    if i < 0 or bars.ts[i] < ny_ns(d, 14, 0) or bars.sess[i] != sess:
        return None
    return Px(close=float(bars.close[i]), bar_ns=int(bars.ts[i]))


def prev_mark(bars: Bars, sessions: npt.NDArray[np.int64], sess: int) -> tuple[int, Px] | None:
    """The 15:00 mark of the last earlier session with a mark in this contract (C1), <= 10 back."""
    idx = int(np.searchsorted(sessions, sess, side="left"))
    for j in range(idx - 1, max(idx - 11, -1), -1):
        px = mark_1500(bars, int(sessions[j]))
        if px is not None:
            return int(sessions[j]), px
    return None


def load_book(roots: Sequence[str]) -> tuple[Book, Json]:
    """Bars of ``roots`` keyed by (root, id, symbol) and the front map; returns a roll check too."""
    series: dict[Key, Bars] = {}
    front: dict[tuple[str, int], Key] = {}
    check: Json = {}
    rolls = spk1.rolls()
    for root in roots:
        raw = spk1.bars_1m(root)
        sess = pd.to_datetime(raw["session_date"]).to_numpy().astype("datetime64[D]")
        frame = pd.DataFrame(
            {
                "ts": raw["ts"]
                .dt.tz_convert("UTC")
                .dt.tz_localize(None)
                .to_numpy("datetime64[ns]"),
                "close": raw["close"].to_numpy(float),
                "sess": sess.astype(np.int64),
                "iid": raw["instrument_id"].to_numpy(np.int64),
                "sym": raw["symbol"].astype(str),
                "front": raw["is_front"].to_numpy(bool),
            }
        )
        if frame["sess"].max() >= eday(CUT):
            msg = f"{root}: a bar dated in the holdout is present"
            raise RuntimeError(msg)
        frame["ts_ns"] = frame["ts"].to_numpy().astype(np.int64)
        for (_, sym), grp in frame.groupby(["iid", "sym"], sort=False):
            g = grp.sort_values("ts_ns")
            ts = g["ts_ns"].to_numpy(np.int64)
            if np.any(np.diff(ts) <= 0):
                msg = f"{root} {sym}: duplicate bar starts"
                raise RuntimeError(msg)
            series[root, int(g["iid"].iloc[0]), str(sym)] = Bars(
                ts=ts, close=g["close"].to_numpy(np.float64), sess=g["sess"].to_numpy(np.int64)
            )
        fr = frame.loc[frame["front"], ["sess", "iid", "sym"]].drop_duplicates()
        if fr["sess"].duplicated().any():
            msg = f"{root}: two front contracts in one session"
            raise RuntimeError(msg)
        for s, i, y in zip(fr["sess"], fr["iid"], fr["sym"], strict=True):
            front[root, int(s)] = (root, int(i), str(y))
        rr = rolls.loc[rolls["root"] == root]
        rr_days = rr["session_date"].to_numpy().astype("datetime64[D]").astype(np.int64)
        mism = sum(
            1
            for s, i, y in zip(rr_days, rr["front_id"], rr["front_symbol"], strict=True)
            if (root, int(s)) in front and front[root, int(s)][1:] != (int(i), str(y))
        )
        check[root] = {"sessions_with_front": len(fr), "front_vs_rolls_mismatch": int(mism)}
    return Book(series=series, front=front), check


# ----------------------------------------------------------------------------- calendars


def read_pre_cut(path: Path, date_col: str) -> pd.DataFrame:
    """A repo calendar CSV restricted at once to rows dated before the holdout (strings)."""
    raw = pd.read_csv(path, dtype=str, keep_default_na=False)
    return raw.loc[raw[date_col] < CUT.isoformat()].reset_index(drop=True)


@dataclass(frozen=True, slots=True, kw_only=True)
class Releases:
    """Scheduled release instants (UTC ns, sorted) with labels."""

    ns: npt.NDArray[np.int64]
    label: tuple[str, ...]

    @classmethod
    def build(cls, items: Iterable[tuple[int, str]]) -> Self:
        """Sort (ns, label) pairs."""
        pairs = sorted(items)
        return cls(
            ns=np.array([p[0] for p in pairs], dtype=np.int64), label=tuple(p[1] for p in pairs)
        )

    def between(self, lo_ns: int, hi_ns: int) -> list[str]:
        """Labels of releases with lo <= t <= hi."""
        i = int(np.searchsorted(self.ns, lo_ns, side="left"))
        j = int(np.searchsorted(self.ns, hi_ns, side="right"))
        return list(self.label[i:j])

    def inside(self, lo_ns: int, hi_ns: int) -> list[str]:
        """Labels of releases with lo < t < hi (an open holding window)."""
        i = int(np.searchsorted(self.ns, lo_ns, side="right"))
        j = int(np.searchsorted(self.ns, hi_ns, side="left"))
        return list(self.label[i:j])


def parse_hhmm_ampm(text: str) -> tuple[int, int]:
    """``01:00 PM`` -> (13, 0)."""
    t = datetime.strptime(text.strip(), "%I:%M %p")
    return t.hour, t.minute


@dataclass(frozen=True, slots=True, kw_only=True)
class Calendar:
    """Releases, FOMC days, the blackout rule and CME sessions, all before the holdout."""

    releases: Releases  # definition 2a: the exclusion set
    auctions_other: Releases  # note/bond auction closes not at 13:00 (reported only)
    bls_days: frozenset[date]
    statement_days: frozenset[date]
    minutes_days: frozenset[date]
    meetings: tuple[tuple[date, date], ...]  # (first day, last day) of scheduled meetings
    sessions: npt.NDArray[np.int64]
    session_set: frozenset[int]

    def blackout(self, d: date) -> bool:
        """Whether ``d`` lies in a blackout under the Board rule.

        From the second Saturday before a scheduled meeting's first day (meetings before
        2017-01-31: the Tuesday of the week before the meeting week) to the end of the day after
        its last day.
        """
        for first, last in self.meetings:
            if first < date(2017, 1, 31):
                start = first - timedelta(days=first.weekday()) - timedelta(days=6)
            else:
                back = (first.weekday() - 5) % 7 or 7
                start = first - timedelta(days=back + 7)
            if start <= d <= last + timedelta(days=1):
                return True
        return False

    def is_session(self, d: date) -> bool:
        """``d`` is a CME session in the extract."""
        return eday(d) in self.session_set


def meeting_days(statement: str, name: str) -> tuple[date, date]:
    """(first, last) day of a scheduled meeting from its statement date and its name."""
    last = date.fromisoformat(statement)
    label = name.split(" Meeting", maxsplit=1)[0]
    two_day = "-" in label
    return (last - timedelta(days=1) if two_day else last), last


def load_calendar() -> Calendar:
    """Read the repo calendars (rows before 2023 only) and the extract's sessions."""
    bls = read_pre_cut(REPO / "configs/events/us_bls_0830_2009_2026.csv", "date")
    ten = read_pre_cut(REPO / "configs/events/us_1000_rule_releases.csv", "date")
    auc = read_pre_cut(REPO / "configs/calendars/treasury_auctions_notes_bonds.csv", "auction_date")
    fd = read_pre_cut(REPO / "configs/calendars/fomc_dates.csv", "date")
    fe = read_pre_cut(REPO / "configs/calendars/fomc_events.csv", "date")
    rel: list[tuple[int, str]] = []
    for d, t, ev in zip(bls["date"], bls["time_et"], bls["event"], strict=True):
        hh, mm = (int(x) for x in t.split(":"))
        rel.append((ny_ns(date.fromisoformat(d), hh, mm), f"bls0830_{ev}"))
    for d, t, ev in zip(ten["date"], ten["time_et"], ten["event"], strict=True):
        hh, mm = (int(x) for x in t.split(":"))
        rel.append((ny_ns(date.fromisoformat(d), hh, mm), f"r1000_{ev}"))
    minutes = fd.loc[fd["kind"] == "minutes", "date"]
    rel.extend((ny_ns(date.fromisoformat(d), 14, 0), "fomc_minutes") for d in minutes)
    other: list[tuple[int, str]] = []
    for d, t, term in zip(
        auc["auction_date"], auc["closing_time_comp"], auc["security_term"], strict=True
    ):
        hh, mm = parse_hhmm_ampm(t)
        item = (ny_ns(date.fromisoformat(d), hh, mm), f"auction_{term.replace(' ', '')}")
        (rel if (hh, mm) == (13, 0) else other).append(item)
    stmt = fd.loc[fd["kind"] == "statement"]
    meetings = tuple(meeting_days(d, n) for d, n in zip(stmt["date"], stmt["meeting"], strict=True))
    statement_days = set(
        fd.loc[fd["kind"].isin(["statement", "unscheduled_statement"]), "date"]
    ) | set(fe["date"])
    ses = spk1.sessions()
    days = np.sort(
        pd.to_datetime(ses["session_date"]).to_numpy().astype("datetime64[D]").astype(np.int64)
    )
    if days.max() >= eday(CUT):
        msg = "a holdout session is present"
        raise RuntimeError(msg)
    return Calendar(
        releases=Releases.build(rel),
        auctions_other=Releases.build(other),
        bls_days=frozenset(date.fromisoformat(d) for d in bls["date"]),
        statement_days=frozenset(date.fromisoformat(d) for d in statement_days),
        minutes_days=frozenset(date.fromisoformat(d) for d in minutes),
        meetings=meetings,
        sessions=days,
        session_set=frozenset(int(x) for x in days),
    )


# ----------------------------------------------------------------------------- items


def load_items() -> pd.DataFrame:
    """Every speech-table row with a stable id, date, clock, UTC instant (ns) and flags."""
    sp = spk1.speeches()
    if (sp["date"] >= CUT.isoformat()).any():
        msg = "a holdout speech row is present"
        raise RuntimeError(msg)
    item = sp["kind"] + ":" + sp["url"].str.rsplit("/", n=1).str[-1].str.removesuffix(".htm")
    if item.duplicated().any():
        msg = "speech ids are not unique"
        raise RuntimeError(msg)
    has_time = sp["time_et"] != ""
    s_ns = np.full(len(sp), -1, dtype=np.int64)
    for k, (d, t) in enumerate(zip(sp["date"], sp["time_et"], strict=True)):
        if t:
            hh, mm = (int(x) for x in t.split(":"))
            s_ns[k] = ny_ns(date.fromisoformat(d), hh, mm)
    ts_check = sp.loc[has_time, "ts_utc"].dt.as_unit("ns").astype("int64").to_numpy()
    if not np.array_equal(ts_check, s_ns[has_time.to_numpy()]):
        msg = "ts_utc disagrees with date + time_et in New York"
        raise RuntimeError(msg)
    days = [date.fromisoformat(d) for d in sp["date"]]
    return pd.DataFrame(
        {
            "item": item.to_numpy(),
            "day": days,
            "clock": sp["time_et"].to_numpy(),
            "s_ns": s_ns,
            "role": sp["role"].to_numpy(),
            "kind": sp["kind"].to_numpy(),
            "title": sp["title"].to_numpy(),
            "time_source": sp["time_source"].to_numpy(),
            "time_flag": sp["time_flag"].to_numpy(),
            "prerecorded": sp["prerecorded"].to_numpy(bool),
            "in_blackout": sp["in_blackout"].to_numpy(bool),
            "statement_day": sp["fomc_statement_day"].to_numpy(bool),
            "minutes_day": sp["fomc_minutes_day"].to_numpy(bool),
            "chair": [chair_of(d) for d in days],
            "window": [window_of(d) for d in days],
        }
    )


def screen(
    items: pd.DataFrame,
    cal: Calendar,
    refs: pd.DataFrame,
    chair_refs: pd.DataFrame | None,
    shift_min: int = 0,
) -> pd.DataFrame:
    """Definition 2 filters in a fixed order; returns ``items`` with ``reason`` and ``detail``.

    ``refs`` are the items of the same role group used by the same-day rule (2b) and
    ``chair_refs`` the Chair items a secondary-4 item must keep 120 minutes away from. Both carry
    ``day``, ``s_ns`` and ``item``. Every clock is shifted by ``shift_min`` (the self-check).
    """
    shift = shift_min * MIN_NS
    ref_by_day = cast(
        dict[date, pd.DataFrame], dict(list(refs.loc[refs["s_ns"] >= 0].groupby("day")))
    )
    chair_by_day: dict[date, pd.DataFrame] = (
        dict(list(chair_refs.loc[chair_refs["s_ns"] >= 0].groupby("day")))  # type: ignore[arg-type]
        if chair_refs is not None
        else {}
    )
    order = {k: n for n, k in enumerate(refs["item"])}
    reasons: list[str] = []
    details: list[str] = []
    for r in records_of(items):
        s = int(r.s_ns) + shift if r.s_ns >= 0 else -1
        reason, detail = "", ""
        if r.time_source != "pdf":
            reason = "time_not_on_cover"
        elif r.prerecorded:
            reason = "prerecorded"
        elif r.in_blackout:
            reason, detail = "in_blackout", ""
        elif not cal.is_session(r.day):
            reason = "not_cme_session"
        elif (
            not (480 <= minutes_of(clock_of(s)) <= 885)
            or pd.Timestamp(s, tz="UTC").tz_convert(NY).date() != r.day
        ):
            reason, detail = "outside_0800_1445", clock_of(s)
        elif hits := cal.releases.between(s - 5 * MIN_NS, s + 16 * MIN_NS):
            reason, detail = "release_in_signal_window", ";".join(hits)
        else:
            reason, detail = same_day(
                r, s, shift, ref_by_day, order=order, chair_by_day=chair_by_day
            )
        reasons.append(reason)
        details.append(detail)
    return items.assign(reason=reasons, detail=details, s_eff=items["s_ns"] + shift)


def same_day(
    r: Any,
    s: int,
    shift: int,
    ref_by_day: dict[date, pd.DataFrame],
    *,
    order: dict[str, int],
    chair_by_day: dict[date, pd.DataFrame],
) -> tuple[str, str]:
    """Rule 2b (an earlier item of the group within 120 minutes) and the secondary-4 Chair guard."""
    grp = ref_by_day.get(r.day)
    if grp is not None:
        for other, s_o in zip(grp["item"], grp["s_ns"] + shift, strict=True):
            if other == r.item:
                continue
            earlier = s_o < s or (s_o == s and order.get(other, 1 << 30) < order.get(r.item, 0))
            if earlier and s - s_o <= 120 * MIN_NS:
                return "same_day_within_120", f"after {other} at {clock_of(int(s_o))}"
    cgrp = chair_by_day.get(r.day)
    if cgrp is not None:
        for other, s_o in zip(cgrp["item"], cgrp["s_ns"] + shift, strict=True):
            if abs(s - s_o) <= 120 * MIN_NS:
                return "near_chair_item", f"{other} at {clock_of(int(s_o))}"
    return "", ""


# ----------------------------------------------------------------------------- costs


@dataclass(frozen=True, slots=True, kw_only=True)
class Costs:
    """Desk cost per order at USD 3k DV01 (private; never written) and the tick stress."""

    per_order_bp: dict[str, float]
    ticks: dict[tuple[int, str], list[tuple[date, date, float, float]]]

    def desk(self, root: str, offsets: Sequence[int], w: float) -> float:
        """Desk cost of the orders at ``offsets`` (minutes after S; None-like = 1x), bp, x |w|."""
        return abs(w) * self.per_order_bp[root] * sum(event_mult(o) for o in offsets)

    def stress(self, key: Key, day: date, price: float, offsets: Sequence[int], w: float) -> float:
        """One tick + USD 2.50 per contract per round trip, + one tick per event-time order, bp."""
        root, iid, sym = key
        tick, face = self.tick(iid, sym, day)
        tick_usd = tick * face / 100.0
        dv01_usd = price * face / 100.0 * DURATION[root] * 1e-4
        n_evt = sum(1 for o in offsets if event_mult(o) > 1.0)
        return abs(w) * (tick_usd * (1 + n_evt) + FEE_USD) / dv01_usd

    def tick(self, iid: int, sym: str, day: date) -> tuple[float, float]:
        """Tick (points) and face (USD) by instrument id, symbol and date together (2b)."""
        hits = {(t, f) for a, b, t, f in self.ticks.get((iid, sym), []) if a <= day <= b}
        if len(hits) != 1:
            msg = f"tick lookup for {iid} {sym} on {day}: {hits}"
            raise KeyError(msg)
        return hits.pop()


def load_costs() -> Costs:
    """Desk cost at 3k per order for ZF and ZN (from the extract) and the tick table."""
    table = desk_cost.load(spk1.study_dir() / "desk_cost.toml")
    per_order = {r: table[r].order_cost_bp(UNIT_K) for r in ("ZF", "ZN")}
    ins = spk1.instruments()
    fut = ins.loc[ins["root"].isin(["ZF", "ZN"]) & (ins["instrument_class"] == "F")]
    ticks: dict[tuple[int, str], list[tuple[date, date, float, float]]] = {}
    for iid, sym, first, last, exp, tick, face in zip(
        fut["instrument_id"],
        fut["raw_symbol"],
        fut["first_seen"],
        fut["last_seen"],
        fut["expiration"],
        fut["min_price_increment"],
        fut["unit_of_measure_qty"],
        strict=True,
    ):
        end = max(pd.Timestamp(last).date(), pd.Timestamp(exp).date())
        ticks.setdefault((int(iid), str(sym)), []).append(
            (pd.Timestamp(first).date(), end, float(tick), float(face))
        )
    return Costs(per_order_bp=per_order, ticks=ticks)


# ----------------------------------------------------------------------------- rules


@dataclass(frozen=True, slots=True, kw_only=True)
class Follow:
    """Follow the sign of root's move P(S) -> P(S + sig); enter P(S + entry); exit P(S + exit)."""

    root: str
    sig: int
    entry: int
    exit: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Drift:
    """Long root from the 15:00 mark of the session before to P(S + exit)."""

    root: str
    exit: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Trade:
    """One event under one rule; returns in price bp (pbps) or yield bp per unit (bp)."""

    status: str  # trade | m_zero | missing_price:<clocks> | no_front
    contract: str = ""
    m_pbps: float = math.nan
    pos: float = 0.0
    hold_pbps: float = math.nan
    gross_bp: float = math.nan
    net_bp: float = math.nan
    stress_net_bp: float = math.nan
    bar_offsets: tuple[int, ...] = ()  # minutes from S of each used bar's start
    entry_px: float = math.nan  # in memory only (causality checks); never written
    part_pbps: float = math.nan  # H2: mark -> close of the 08:59 bar


H1 = Follow(root="ZF", sig=15, entry=16, exit=120)
H2 = Drift(root="ZN", exit=30)


def run_follow(
    book: Book, costs: Costs, rule: Follow, day: date, s_ns: int, *, weight: float | None = None
) -> Trade:
    """Apply a follow rule at S = ``s_ns`` on session ``day`` (the front of that session)."""
    sess = eday(day)
    key = book.front.get((rule.root, sess))
    if key is None:
        return Trade(status="no_front")
    bars = book.series[key]
    offs = (0, rule.sig, rule.entry, rule.exit)
    pxs = [price_at(bars, s_ns + o * MIN_NS, sess) for o in offs]
    missing = [f"S+{o}" for o, p in zip(offs, pxs, strict=True) if p is None]
    p0, ps, pi, po = pxs
    if p0 is None or ps is None or pi is None or po is None:
        return Trade(status="missing_price:" + ",".join(missing), contract=key[2])
    m = 1e4 * (ps.close - p0.close) / p0.close
    bar_offsets = tuple((p.bar_ns - s_ns) // MIN_NS for p in (p0, ps, pi, po))
    if m == 0.0:
        return Trade(status="m_zero", contract=key[2], m_pbps=0.0, bar_offsets=bar_offsets)
    pos = float(np.sign(m)) if weight is None else weight
    hold = 1e4 * (po.close - pi.close) / pi.close
    gross = pos * hold / DURATION[rule.root]
    orders = (rule.entry, rule.exit)
    cost = costs.desk(rule.root, orders, pos)
    stress = costs.stress(key, day, pi.close, orders, pos)
    return Trade(
        status="trade",
        contract=key[2],
        m_pbps=m,
        pos=pos,
        hold_pbps=hold,
        gross_bp=gross,
        net_bp=gross - cost,
        stress_net_bp=gross - stress,
        bar_offsets=bar_offsets,
        entry_px=pi.close,
    )


def run_drift(
    book: Book, cal: Calendar, rule: Drift, day: date, s_ns: int, *, costs: Costs
) -> Trade:
    """Long from the 15:00 mark of the session before (in the front of the session of S)."""
    sess = eday(day)
    key = book.front.get((rule.root, sess))
    if key is None:
        return Trade(status="no_front")
    bars = book.series[key]
    pm = prev_mark(bars, cal.sessions, sess)
    po = price_at(bars, s_ns + rule.exit * MIN_NS, sess)
    if pm is None or po is None:
        miss = [n for n, p in (("mark", pm), (f"S+{rule.exit}", po)) if p is None]
        return Trade(status="missing_price:" + ",".join(miss), contract=key[2])
    _, mk = pm
    p0900 = price_at(bars, ny_ns(day, 9, 0), sess)
    hold = 1e4 * (po.close - mk.close) / mk.close
    gross = hold / DURATION[rule.root]
    orders = (-10_000, rule.exit)  # the mark is far outside the event window: 1x
    cost = costs.desk(rule.root, orders, 1.0)
    stress = costs.stress(key, day, mk.close, orders, 1.0)
    part = math.nan if p0900 is None else 1e4 * (p0900.close - mk.close) / mk.close
    return Trade(
        status="trade",
        contract=key[2],
        pos=1.0,
        hold_pbps=hold,
        gross_bp=gross,
        net_bp=gross - cost,
        stress_net_bp=gross - stress,
        bar_offsets=((mk.bar_ns - s_ns) // MIN_NS, (po.bar_ns - s_ns) // MIN_NS),
        entry_px=mk.close,
        part_pbps=part,
    )


# ----------------------------------------------------------------------------- statistics


def nw_lag(n: int) -> int:
    """max(floor(4 (T/100)^(2/9)), 2)."""
    return int(max(math.floor(4 * (n / 100) ** (2 / 9)), 2))


def nw_t(x: npt.ArrayLike) -> float:
    """Newey-West (Bartlett) t of the mean of an event series, lag ``nw_lag``; NaN under 5 obs."""
    v = np.asarray(x, dtype=float)
    v = v[np.isfinite(v)]
    n = len(v)
    if n < 5:
        return math.nan
    lag = min(nw_lag(n), n - 1)
    e = v - v.mean()
    s = float(e @ e) / n
    for k in range(1, lag + 1):
        s += 2 * (1 - k / (lag + 1)) * float(e[k:] @ e[:-k]) / n
    return float(v.mean() / math.sqrt(s / n)) if s > 0 else math.nan


def p_one(t: float) -> float:
    """One-sided p of a t statistic (normal), mean > 0."""
    return float(sps.norm.sf(t)) if math.isfinite(t) else math.nan


def holm(p: Sequence[float]) -> list[float]:
    """Holm step-down adjusted p-values (NaN kept as NaN)."""
    arr = np.asarray(p, dtype=float)
    out = np.full(len(arr), math.nan)
    idx = [i for i in np.argsort(arr) if math.isfinite(arr[i])]
    m = len(idx)
    run = 0.0
    for rank, i in enumerate(idx):
        run = max(run, min(1.0, (m - rank) * arr[i]))
        out[i] = run
    return [float(v) for v in out]


def describe(
    x: npt.ArrayLike, years: float, labels: Sequence[str] = (), year_of: Sequence[int] = ()
) -> Json:
    """Mean, NW t, Sharpe, hit rate, concentration and leave-one-year-out t of an event series."""
    v = np.asarray(x, dtype=float)
    n = len(v)
    if n == 0:
        return {"n": 0}
    sd = float(v.std(ddof=1)) if n > 1 else math.nan
    sr = float(v.mean()) / sd if sd > 0 else math.nan
    t = nw_t(v)
    out: Json = {
        "n": n,
        "mean": float(v.mean()),
        "sd": sd,
        "nw_t": t,
        "nw_lag": nw_lag(n),
        "p_one_sided": p_one(t),
        "hit_rate": float((v > 0).mean()),
        "sharpe_event": sr,
        "events_per_year": n / years,
        "sharpe_annual": sr * math.sqrt(n / years),
        "usd_per_event": float(v.mean()) * 1000 * UNIT_K,
    }
    if n > 1:
        b, w = int(np.argmax(v)), int(np.argmin(v))
        out |= {
            "best": float(v[b]),
            "worst": float(v[w]),
            "mean_ex_best": float(np.delete(v, b).mean()),
            "mean_ex_worst": float(np.delete(v, w).mean()),
        }
        if labels:
            out |= {"best_event": labels[b], "worst_event": labels[w]}
    if len(year_of) == n and len(set(year_of)) > 1:
        yrs = np.asarray(year_of)
        ts = {int(y): nw_t(v[yrs != y]) for y in sorted(set(year_of))}
        out |= {
            "loyo_t_min": min(ts.values()),
            "loyo_t_max": max(ts.values()),
            "loyo_t_min_year_dropped": min(ts, key=lambda y: ts[y]),
        }
    return out


def window_years(name: str) -> float:
    """Length of a window in years."""
    a, b = WINDOWS[name]
    return ((b - a).days + 1) / 365.25


def by_group(tab: pd.DataFrame, col: str, value: str) -> Json:
    """n, mean, NW t, hit of ``value`` per group of ``col``."""
    out: Json = {}
    for key, g in tab.groupby(col, sort=True):
        v = g[value].to_numpy(float)
        out[str(key)] = {
            "n": len(v),
            "mean": float(v.mean()),
            "nw_t": nw_t(v),
            "hit_rate": float((v > 0).mean()),
        }
    return out


def dsr(v: npt.ArrayLike, n_trials: int, sr_std: float) -> Json:
    """Deflated Sharpe (Bailey and Lopez de Prado 2014) of a per-event series."""
    a = np.asarray(v, dtype=float)
    n = len(a)
    sr = float(a.mean() / a.std(ddof=1))
    skew = float(sps.skew(a))
    kurt = float(sps.kurtosis(a, fisher=False))
    g = 0.5772156649015329
    sr0 = sr_std * (
        (1 - g) * sps.norm.ppf(1 - 1 / n_trials) + g * sps.norm.ppf(1 - 1 / (n_trials * math.e))
    )
    den = 1 - skew * sr + (kurt - 1) / 4 * sr**2
    psr = float(sps.norm.cdf((sr - sr0) * math.sqrt(n - 1) / math.sqrt(den))) if den > 0 else 0.0
    return {"n": n, "sr_event": sr, "sr0": float(sr0), "n_trials": n_trials, "dsr": psr}


# ----------------------------------------------------------------------------- study pieces


@dataclass(frozen=True, slots=True, kw_only=True)
class Ctx:
    """Everything the study reads."""

    cal: Calendar
    book: Book
    costs: Costs
    items: pd.DataFrame


def h1_screen(ctx: Ctx, win: str, shift_min: int = 0) -> pd.DataFrame:
    """Chair items of window ``win`` with their definition-2 reason ('' = event)."""
    chair = ctx.items.loc[ctx.items["role"] == "Chair"]
    return screen(chair.loc[chair["window"] == win], ctx.cal, chair, None, shift_min)


def trades_table(events: pd.DataFrame, fn: Callable[[date, int], Trade]) -> pd.DataFrame:
    """Apply a rule to each event (``day``, ``s_eff``); one row per event with the Trade fields."""
    rows = []
    for r in records_of(events):
        tr = fn(r.day, int(r.s_eff))
        rows.append(
            {
                "item": r.item,
                "day": r.day,
                "clock": clock_of(int(r.s_eff)),
                "s_ns": int(r.s_eff),
                "role": r.role,
                "kind": r.kind,
                "title": r.title,
                "chair": r.chair,
                "time_source": r.time_source,
                "time_flag": r.time_flag,
                "window": r.window,
                "year": r.day.year,
                "status": tr.status,
                "contract": tr.contract,
                "m_pbps": tr.m_pbps,
                "pos": tr.pos,
                "hold_pbps": tr.hold_pbps,
                "gross_bp": tr.gross_bp,
                "net_bp": tr.net_bp,
                "stress_net_bp": tr.stress_net_bp,
                "bar_offsets": tr.bar_offsets,
                "entry_px": tr.entry_px,
                "part_pbps": tr.part_pbps,
            }
        )
    return pd.DataFrame(rows)


def headline(tab: pd.DataFrame, win: str) -> Json:
    """Desk net, gross and stress statistics of the traded rows of one window, with breakdowns."""
    t = tab.loc[tab["status"] == "trade"].sort_values("s_ns")
    yrs = window_years(win)
    labels = [f"{d} {c}" for d, c in zip(t["day"], t["clock"], strict=True)]
    years = [int(y) for y in t["year"]]
    return {
        "trades": len(t),
        "net": describe(t["net_bp"], yrs, labels, years),
        "gross": describe(t["gross_bp"], yrs, labels, years),
        "stress": describe(t["stress_net_bp"], yrs, labels, years),
        "by_year": by_group(t, "year", "net_bp"),
        "by_chair": by_group(t, "chair", "net_bp"),
        "by_kind": by_group(t, "kind", "net_bp"),
        "by_time_source": by_group(t, "time_source", "net_bp"),
        "by_time_flag": by_group(t, "time_flag", "net_bp"),
        "long_short": by_group(
            t.assign(side=np.where(t["pos"] > 0, "long", "short")), "side", "net_bp"
        ),
    }


def exclusion_counts(scr: pd.DataFrame, tab: pd.DataFrame) -> Json:
    """Items, events, trades and exclusions by reason; asserts nothing drops silently."""
    reasons = scr.loc[scr["reason"] != "", "reason"].value_counts().to_dict()
    price = (
        tab.loc[tab["status"] != "trade", "status"].str.split(":").str[0].value_counts().to_dict()
    )
    n_items, n_events = len(scr), int((scr["reason"] == "").sum())
    n_trades = int((tab["status"] == "trade").sum()) if len(tab) else 0
    if n_items != n_trades + sum(reasons.values()) + sum(price.values()):
        msg = "items != trades + listed exclusions"
        raise RuntimeError(msg)
    return {
        "items": n_items,
        "events": n_events,
        "trades": n_trades,
        "excluded_by_filter": {str(k): int(v) for k, v in reasons.items()},
        "listed_after_prices": {str(k): int(v) for k, v in price.items()},
    }


def flag_counts(scr: pd.DataFrame, cal: Calendar) -> Json:
    """How many items fail each filter on its own (not first-reason), for the power check."""
    s = scr
    window = [(480 <= minutes_of(c) <= 885) if c else False for c in s["clock"]]
    rel = [
        bool(cal.releases.between(x - 5 * MIN_NS, x + 16 * MIN_NS)) if x >= 0 else False
        for x in s["s_ns"]
    ]
    return {
        "time_not_on_cover": int((s["time_source"] != "pdf").sum()),
        "prerecorded": int(s["prerecorded"].sum()),
        "in_blackout": int(s["in_blackout"].sum()),
        "not_cme_session": int(sum(not cal.is_session(d) for d in s["day"])),
        "outside_0800_1445": int(sum(not w for w in window)),
        "release_in_signal_window": int(sum(rel)),
    }


def matched_days(cal: Calendar, board_days: frozenset[date], day: date, clock: str) -> list[date]:
    """Benchmark (b) dates: d -14, -7, +7, +14 that are clean CME sessions at the same clock."""
    hh, mm = (int(x) for x in clock.split(":"))
    out = []
    for k in (-14, -7, 7, 14):
        d = day + timedelta(days=k)
        if d >= CUT or not cal.is_session(d) or d in board_days or cal.blackout(d):
            continue
        if d in cal.statement_days or d in cal.minutes_days:
            continue
        s = ny_ns(d, hh, mm)
        if cal.releases.between(s - 5 * MIN_NS, s + 16 * MIN_NS):
            continue
        out.append(d)
    return out


def benchmark(
    ctx: Ctx, tab: pd.DataFrame, win: str, fn: Callable[[date, int], Trade]
) -> tuple[Json, pd.DataFrame]:
    """Benchmark (b): the same rule at the same clock on matched days; rule minus (b) per event."""
    board_days = frozenset(ctx.items["day"])
    t = tab.loc[tab["status"] == "trade"].sort_values("s_ns")
    rows = []
    for r in records_of(t):
        vals, gross = [], []
        hh, mm = (int(x) for x in r.clock.split(":"))
        for d in matched_days(ctx.cal, board_days, r.day, r.clock):
            tr = fn(d, ny_ns(d, hh, mm))
            if tr.status == "trade":
                vals.append(tr.net_bp)
                gross.append(tr.gross_bp)
            elif tr.status == "m_zero":
                vals.append(0.0)
                gross.append(0.0)
        rows.append(
            {
                "item": r.item,
                "year": r.year,
                "n_days": len(vals),
                "b_net": float(np.mean(vals)) if vals else math.nan,
                "b_gross": float(np.mean(gross)) if gross else math.nan,
                "net": r.net_bp,
            }
        )
    b = pd.DataFrame(rows)
    ok = b.loc[b["n_days"] > 0]
    yrs = window_years(win)
    diff = (ok["net"] - ok["b_net"]).to_numpy(float)
    return {
        "events": len(b),
        "events_with_matched_days": len(ok),
        "matched_days_total": int(b["n_days"].sum()),
        "benchmark_net": describe(ok["b_net"], yrs),
        "benchmark_gross": describe(ok["b_gross"], yrs),
        "rule_net_same_events": describe(ok["net"], yrs),
        "rule_minus_benchmark": describe(diff, yrs, (), [int(y) for y in ok["year"]]),
    }, b


def yield_change(ctx: Ctx, root: str, day: date, s_ns: int, end_min: int) -> float:
    """Yield change (bp) of root's front over [S - 15, S + end_min]; NaN if a price is missing."""
    sess = eday(day)
    key = ctx.book.front.get((root, sess))
    if key is None:
        return math.nan
    bars = ctx.book.series[key]
    a = price_at(bars, s_ns - 15 * MIN_NS, sess)
    b = price_at(bars, s_ns + end_min * MIN_NS, sess)
    if a is None or b is None:
        return math.nan
    return -(1e4 * (b.close - a.close) / a.close) / DURATION[root]


def impact_stats(v: Sequence[float]) -> Json:
    """n, missing, sd, mean, mean |x| of yield changes."""
    a = np.asarray(v, dtype=float)
    ok = a[np.isfinite(a)]
    if len(ok) < 2:
        return {"n": len(ok)}
    return {
        "n": len(ok),
        "missing": int(len(a) - len(ok)),
        "sd_bp": float(ok.std(ddof=1)),
        "mean_bp": float(ok.mean()),
        "mean_abs_bp": float(np.abs(ok).mean()),
    }


def diag_impact(ctx: Ctx, events: pd.DataFrame) -> Json:
    """Diagnostic (i): Swanson's window, speech and testimony; also on matched non-speech days."""
    board_days = frozenset(ctx.items["day"])
    out: Json = {}
    for root in ("ZF", "ZN"):
        res: dict[str, list[float]] = {"all": [], "speech": [], "testimony": [], "matched": []}
        for r in records_of(events):
            end = 195 if r.kind == "testimony" else 105
            dy = yield_change(ctx, root, r.day, int(r.s_eff), end)
            res["all"].append(dy)
            res[r.kind].append(dy)
            hh, mm = (int(x) for x in clock_of(int(r.s_eff)).split(":"))
            for d in matched_days(ctx.cal, board_days, r.day, clock_of(int(r.s_eff))):
                res["matched"].append(yield_change(ctx, root, d, ny_ns(d, hh, mm), end))
        out[root] = {k: impact_stats(v) for k, v in res.items()}
    return out


def parse_cal_time(text: str) -> str | None:
    """``8:45 a.m.`` -> ``08:45``; None when unreadable."""
    m = re.match(r"\s*(\d{1,2}):(\d{2})\s*([ap])\.?\s*m\.?", text, re.IGNORECASE)
    if not m:
        return None
    hh = int(m.group(1)) % 12 + (12 if m.group(3).lower() == "p" else 0)
    return f"{hh:02d}:{m.group(2)}"


def diag_calendar(events: pd.DataFrame) -> Json:
    """Diagnostic (iii): share of events on the Board calendar on the same date and clock."""
    cal = spk1.board_calendar()
    cal = cal.loc[cal["date"] < CUT.isoformat()]
    chair = cal.loc[cal["title"].str.contains(r"(?<!Vice )Chair", regex=True)]
    by_day: dict[str, set[str | None]] = {}
    for d, t in zip(chair["date"], chair["time"], strict=True):
        by_day.setdefault(d, set()).add(parse_cal_time(t))
    out: Json = {"calendar_first_date": str(cal["date"].min())}
    for label, (a, b) in {
        "2017-2018 (development)": (date(2017, 1, 1), date(2018, 12, 31)),
        "2019-2022 (validation)": (date(2019, 1, 1), date(2022, 12, 31)),
    }.items():
        e = events.loc[[a <= d <= b for d in events["day"]]]
        same_date = [d.isoformat() in by_day for d in e["day"]]
        same_clock = [
            clock_of(int(s)) in by_day.get(d.isoformat(), set())
            for d, s in zip(e["day"], e["s_eff"], strict=True)
        ]
        after_start = [d >= date(2017, 3, 23) for d in e["day"]]
        out[label] = {
            "events": len(e),
            "events_after_calendar_start": int(sum(after_start)),
            "same_date": int(sum(same_date)),
            "same_clock": int(sum(same_clock)),
        }
    return out


def diag_holding_releases(ctx: Ctx, tab: pd.DataFrame, win: str) -> Json:
    """Diagnostic (iv) and the overlap report: releases in the holding window, release days."""
    t = tab.loc[tab["status"] == "trade"]
    rel = ctx.cal.releases
    hold = [
        ";".join(
            rel.inside(s + 16 * MIN_NS, s + 120 * MIN_NS)
            + ctx.cal.auctions_other.inside(s + 16 * MIN_NS, s + 120 * MIN_NS)
        )
        for s in t["s_ns"]
    ]
    t = t.assign(
        hold_release=[h != "" for h in hold],
        bls_day=[d in ctx.cal.bls_days for d in t["day"]],
        minutes_day=[d in ctx.cal.minutes_days for d in t["day"]],
        statement_day=[d in ctx.cal.statement_days for d in t["day"]],
        other_auction_signal=[
            bool(ctx.cal.auctions_other.between(s - 5 * MIN_NS, s + 16 * MIN_NS)) for s in t["s_ns"]
        ],
    )
    yrs = window_years(win)
    out: Json = {
        "release_in_holding_window": {
            "with": describe(t.loc[t["hold_release"], "net_bp"], yrs),
            "without": describe(t.loc[~t["hold_release"], "net_bp"], yrs),
            "labels": sorted({x for h in hold for x in h.split(";") if x}),
        },
        "on_bls_0830_day": {
            "with": describe(t.loc[t["bls_day"], "net_bp"], yrs),
            "without": describe(t.loc[~t["bls_day"], "net_bp"], yrs),
        },
        "on_fomc_minutes_day": describe(t.loc[t["minutes_day"], "net_bp"], yrs),
        "on_fomc_statement_day": int(t["statement_day"].sum()),
        "non_1300_auction_close_in_signal_window": int(t["other_auction_signal"].sum()),
    }
    return out


def clock_audit(tab: pd.DataFrame, expected: Sequence[int]) -> Json:
    """Counts of prices taken from a fallback bar, and of entries at or before the signal bar."""
    t = tab.loc[tab["status"] == "trade"]
    exp = [o - 1 for o in expected]
    off = [list(x) for x in t["bar_offsets"]]
    fallback = [sum(1 for a, b in zip(o, exp, strict=True) if a != b) for o in off]
    out: Json = {
        "trades": len(t),
        "trades_with_any_fallback_bar": int(sum(1 for f in fallback if f)),
        "expected_bar_starts_min_after_S": exp,
    }
    if len(expected) == 4:
        out["entry_bar_not_after_signal_bar"] = int(sum(1 for o in off if o[2] <= o[1]))
    return out


# ----------------------------------------------------------------------------- causality checks


def check_causality(ctx: Ctx, h1: pd.DataFrame, h2: pd.DataFrame) -> Json:
    """Corrupt prices after each exit (and after P(S + 15) for H1) and compare decisions."""
    fails: list[str] = []
    n1 = n2 = n3 = 0
    for k, r in enumerate(records_of(h1.loc[h1["status"] == "trade"])):
        base = run_follow(ctx.book, ctx.costs, H1, r.day, int(r.s_ns))
        after_exit = ctx.book.corrupt("ZF", int(r.s_ns) + H1.exit * MIN_NS, 1000 + k)
        a = run_follow(after_exit, ctx.costs, H1, r.day, int(r.s_ns))
        if (a.m_pbps, a.pos, a.entry_px, a.gross_bp) != (
            base.m_pbps,
            base.pos,
            base.entry_px,
            base.gross_bp,
        ):
            fails.append(f"H1 exit {r.item}")
        after_sig = ctx.book.corrupt("ZF", int(r.s_ns) + H1.sig * MIN_NS, 2000 + k)
        b = run_follow(after_sig, ctx.costs, H1, r.day, int(r.s_ns))
        if (b.m_pbps, b.pos) != (base.m_pbps, base.pos):
            fails.append(f"H1 signal {r.item}")
        n1 += 1
        n2 += 1
    for k, r in enumerate(records_of(h2.loc[h2["status"] == "trade"])):
        base = run_drift(ctx.book, ctx.cal, H2, r.day, int(r.s_ns), costs=ctx.costs)
        bad = ctx.book.corrupt("ZN", int(r.s_ns) + H2.exit * MIN_NS, 3000 + k)
        c = run_drift(bad, ctx.cal, H2, r.day, int(r.s_ns), costs=ctx.costs)
        if (c.pos, c.entry_px, c.gross_bp) != (base.pos, base.entry_px, base.gross_bp):
            fails.append(f"H2 exit {r.item}")
        n3 += 1
    if fails:
        msg = f"causality check failed: {fails[:5]}"
        raise RuntimeError(msg)
    return {
        "h1_corrupt_after_exit_events": n1,
        "h1_corrupt_after_signal_events": n2,
        "h2_corrupt_after_exit_events": n3,
        "result": "signals, positions, entries (and H1/H2 gross, whose exit bar ends at the exit "
        "clock) unchanged on every event",
    }


def check_shift(ctx: Ctx, fn: Callable[[date, int], Trade]) -> Json:
    """Shift every speech time by +60 minutes; the event set may change only via S rules."""
    out: Json = {}
    for win in WINDOWS:
        base = h1_screen(ctx, win)
        shifted = h1_screen(ctx, win, shift_min=60)
        status: dict[str, dict[str, str]] = {}
        for name, scr in (("base", base), ("shifted", shifted)):
            ev = scr.loc[scr["reason"] == ""]
            tab = trades_table(ev, fn)
            st = dict(zip(scr["item"], scr["reason"], strict=True))
            for it, s in zip(tab["item"], tab["status"], strict=True):
                st[it] = "" if s == "trade" else s.split(":")[0]
            status[name] = st
        allowed = set(S_DEPENDENT) | set(PRICE_REASONS) | {""}
        moved: dict[str, int] = {}
        for it, a in status["base"].items():
            b = status["shifted"][it]
            if a == b:
                continue
            if a not in allowed or b not in allowed:
                msg = f"shift changed {it} through a time-independent filter ({a} -> {b})"
                raise RuntimeError(msg)
            key = f"{a or 'event'} -> {b or 'event'}"
            moved[key] = moved.get(key, 0) + 1
        out[win] = {
            "events_base": sum(1 for v in status["base"].values() if v == ""),
            "events_shifted": sum(1 for v in status["shifted"].values() if v == ""),
            "transitions": moved,
        }
    out["result"] = "every change runs through the clock window, releases, same-day or prices"
    return out


# ----------------------------------------------------------------------------- secondaries


def secondaries(
    ctx: Ctx, dev_scr: pd.DataFrame, h1dev: pd.DataFrame
) -> tuple[Json, dict[str, pd.DataFrame]]:
    """The six development-only secondary tests (Holm one-sided)."""
    yrs = window_years("development")
    ev = dev_scr.loc[dev_scr["reason"] == ""]
    tabs: dict[str, pd.DataFrame] = {}
    zn = Follow(root="ZN", sig=15, entry=16, exit=120)
    tabs["S1/zn"] = trades_table(ev, lambda d, s: run_follow(ctx.book, ctx.costs, zn, d, s))
    pol = set(dev_scr.loc[dev_scr["title"].str.contains(TITLE_RE), "item"])
    tabs["S2/policy-titles"] = h1dev.loc[h1dev["item"].isin(pol)]
    s3 = Follow(root="ZF", sig=15, entry=16, exit=210)
    ev3 = ev.loc[(ev["kind"] == "testimony") & (ev["clock"].map(minutes_of) <= 13 * 60 + 15)]
    tabs["S3/testimony-210"] = trades_table(
        ev3, lambda d, s: run_follow(ctx.book, ctx.costs, s3, d, s)
    )
    others = ctx.items.loc[ctx.items["role"].isin(OTHER_ROLES)]
    chairs = ctx.items.loc[ctx.items["role"] == "Chair"]
    scr4 = screen(others.loc[others["window"] == "development"], ctx.cal, others, chairs)
    s4 = Follow(root="ZN", sig=30, entry=31, exit=90)
    tabs["S4/board-members"] = trades_table(
        scr4.loc[scr4["reason"] == ""], lambda d, s: run_follow(ctx.book, ctx.costs, s4, d, s)
    )
    tabs["S5/scaled"] = scaled(ctx, h1dev)
    s6 = Drift(root="ZN", exit=0)
    tabs["S6/pre-drift"] = trades_table(
        ev, lambda d, s: run_drift(ctx.book, ctx.cal, s6, d, s, costs=ctx.costs)
    )
    res: Json = {}
    for name, tab in tabs.items():
        res[name] = headline(tab, "development")
    pv = [res[k]["net"].get("p_one_sided", math.nan) for k in tabs]
    for k, p in zip(tabs, holm(pv), strict=True):
        res[k]["holm_p_one_sided"] = p
    s5 = tabs["S5/scaled"]
    same = h1dev.loc[h1dev["item"].isin(s5.loc[s5["status"] == "trade", "item"])]
    res["S5/scaled"]["h1_same_events_net"] = describe(same["net_bp"], yrs)
    res["S4/board-members"]["screen"] = exclusion_counts(scr4, tabs["S4/board-members"])
    res["S4/board-members"]["release_in_(S+16,S+31]"] = int(
        sum(
            bool(ctx.cal.releases.inside(s + 16 * MIN_NS, s + 31 * MIN_NS))
            for s in tabs["S4/board-members"]["s_ns"]
        )
    )
    res["S3/testimony-210"]["events"] = len(ev3)
    return res, tabs


def scaled(ctx: Ctx, h1dev: pd.DataFrame) -> pd.DataFrame:
    """Secondary 5: w = clip(m / median |m| of the previous 24 H1 events, -2, 2) / 2."""
    h = h1dev.loc[h1dev["status"].isin(["trade", "m_zero"])].sort_values("s_ns")
    rows = []
    ms = h["m_pbps"].to_numpy(float)
    for i, r in enumerate(records_of(h)):
        if i < 24:
            continue
        sig = float(np.median(np.abs(ms[i - 24 : i])))
        w = float(np.clip(ms[i] / sig, -2, 2) / 2) if sig > 0 else 0.0
        if w == 0.0:
            continue
        tr = run_follow(ctx.book, ctx.costs, H1, r.day, int(r.s_ns), weight=w)
        row = vars(r) | {
            "status": tr.status,
            "pos": tr.pos,
            "gross_bp": tr.gross_bp,
            "net_bp": tr.net_bp,
            "stress_net_bp": tr.stress_net_bp,
        }
        rows.append(row)
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------------- main


def sha256(path: Path) -> str:
    """Hex sha256 of a file."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def clean(o: Any) -> Any:
    """JSON-safe: NaN/inf -> None, numpy scalars -> Python."""
    if isinstance(o, dict):
        return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (float, np.floating)):
        f = float(o)
        return f if math.isfinite(f) else None
    if isinstance(o, date):
        return o.isoformat()
    return o


def kill(res: Json, h: str) -> Json:
    """Kill criteria 1-5 of one hypothesis and its round-1 label."""
    dev = res[h]["development"]["net"]
    val = res[h]["validation"]["net"]
    bm = res[h]["development"]["benchmark"]["rule_minus_benchmark"]
    k1 = dev["mean"] > 0 and dev["nw_t"] >= 1.5
    k1_holm = res["holm_h1_h2"][h] <= WATCH_P
    k2 = val["mean"] > 0
    k3 = bm.get("mean", math.nan) > 0
    k4 = dev.get("mean_ex_best", math.nan) > 0
    if not (k1 and k2):
        label = "reject"
    elif not (k1_holm and k3 and k4):
        label = "watch"
    else:
        label = "pass to L2 (blind Grok and Antigravity studies, then one holdout run)"
    return {
        "k1_development_mean_gt0_and_t_ge_1.5": k1,
        "k1_holm_adjusted_p_le_0.067": k1_holm,
        "k2_validation_mean_gt0": k2,
        "k3_exceeds_benchmark_b_in_development": k3,
        "k4_mean_without_best_gt0": k4,
        "k5_l1_to_l2": "eligible" if (k1 and k2) else "not reached",
        "label": label,
    }


def window_diags(h1: pd.DataFrame, h2: pd.DataFrame, win: str) -> tuple[Json, Json]:
    """Diagnostic (ii), corr of m with the H1 holding return, and (v), H2 overnight vs the rest."""
    h1t = h1.loc[h1["status"] == "trade"]
    corr = {
        "n": len(h1t),
        "pearson": float(np.corrcoef(h1t["m_pbps"], h1t["hold_pbps"])[0, 1]),
        "spearman": float(sps.spearmanr(h1t["m_pbps"], h1t["hold_pbps"]).statistic),
        "pearson_p_two_sided": float(sps.pearsonr(h1t["m_pbps"], h1t["hold_pbps"]).pvalue),
    }
    h2t = h2.loc[h2["status"] == "trade"]
    ok = h2t.loc[np.isfinite(h2t["part_pbps"])]
    split = {
        "n": len(ok),
        "overnight_bp": describe(ok["part_pbps"] / DURATION["ZN"], window_years(win)),
        "rest_bp": describe(
            (ok["hold_pbps"] - ok["part_pbps"]) / DURATION["ZN"], window_years(win)
        ),
        "events_with_exit_before_0900": int(sum(minutes_of(c) + 30 <= 9 * 60 for c in ok["clock"])),
        "note": "overnight = 15:00 mark to the close of the 08:59 bar; rest = to P(S + 30); gross",
    }
    return corr, split


def main() -> None:
    """Run the study and write the deliverables."""
    cal = load_calendar()
    items = load_items()
    book, roll_check = load_book(("ZF", "ZN"))
    costs = load_costs()
    ctx = Ctx(cal=cal, book=book, costs=costs, items=items)
    flags_ok = {
        "blackout_rule_vs_table_mismatch": int(
            sum(
                cal.blackout(d) != b
                for d, b in zip(items["day"], items["in_blackout"], strict=True)
            )
        ),
        "minutes_calendar_vs_table_mismatch": int(
            sum(
                (d in cal.minutes_days) != b
                for d, b in zip(items["day"], items["minutes_day"], strict=True)
            )
        ),
        "roll_check": roll_check,
    }
    f1 = lambda d, s: run_follow(book, costs, H1, d, s)  # noqa: E731
    f2 = lambda d, s: run_drift(book, cal, H2, d, s, costs=costs)  # noqa: E731
    res: Json = {"H1": {}, "H2": {}}
    tabs: dict[str, dict[str, pd.DataFrame]] = {"H1": {}, "H2": {}}
    screens: dict[str, pd.DataFrame] = {}
    for win in WINDOWS:
        scr = h1_screen(ctx, win)
        screens[win] = scr
        ev = scr.loc[scr["reason"] == ""]
        for h, fn in (("H1", f1), ("H2", f2)):
            tab = trades_table(ev, fn)
            tabs[h][win] = tab
            out = headline(tab, win)
            out["screen"] = exclusion_counts(scr, tab)
            out["benchmark"], _ = benchmark(ctx, tab, win, fn)
            out["holding_window_releases"] = diag_holding_releases(ctx, tab, win)
            res[h][win] = out
        res["H1"][win]["filter_flags"] = flag_counts(scr, cal)
        res["H1"][win]["clock_audit"] = clock_audit(tabs["H1"][win], (0, 15, 16, 120))
        res["H1"][win]["diag_ii_corr_m_vs_hold"], res["H2"][win]["diag_v_split"] = window_diags(
            tabs["H1"][win], tabs["H2"][win], win
        )
    p = [res[h]["development"]["net"]["p_one_sided"] for h in ("H1", "H2")]
    res["holm_h1_h2"] = dict(zip(("H1", "H2"), holm(p), strict=True))
    dev_scr = screens["development"]
    sec, sec_tabs = secondaries(ctx, dev_scr, tabs["H1"]["development"])
    res["secondary"] = sec
    all_events = pd.concat([s.loc[s["reason"] == ""] for s in screens.values()])
    res["diagnostics"] = {
        "i_impact": {win: diag_impact(ctx, s.loc[s["reason"] == ""]) for win, s in screens.items()},
        "i_paper": PAPER,
        "iii_calendar": diag_calendar(all_events),
    }
    # deflated Sharpe over every strategy variant (development)
    dev_series = {"H1/base": tabs["H1"]["development"], "H2/base": tabs["H2"]["development"]}
    dev_series |= sec_tabs
    srs = {}
    for k, t in dev_series.items():
        v = t.loc[t["status"] == "trade", "net_bp"].to_numpy(float)
        srs[k] = float(v.mean() / v.std(ddof=1))
    sr_std = float(np.std(list(srs.values()), ddof=1))
    res["deflated_sharpe"] = {
        "variants": srs,
        "sr_std_across_variants": sr_std,
        "H1": dsr(dev_series["H1/base"].query("status == 'trade'")["net_bp"], len(srs), sr_std),
        "H2": dsr(dev_series["H2/base"].query("status == 'trade'")["net_bp"], len(srs), sr_std),
    }
    res["n_variants_evaluated"] = len(srs) + 2
    res["causality"] = check_causality(ctx, tabs["H1"]["development"], tabs["H2"]["development"])
    res["causality_validation"] = check_causality(
        ctx, tabs["H1"]["validation"], tabs["H2"]["validation"]
    )
    res["shift_check"] = check_shift(ctx, f1)
    res["data_checks"] = flags_ok
    res["kill_criteria"] = {h: kill(res, h) for h in ("H1", "H2")}
    res["meta"] = {
        "run_id": RUN_ID,
        "cost_id": COST_ID,
        "stress_id": "tick-v1",
        "unit": "yield bp per unit of USD 3k DV01; USD per event = bp x 3000",
        "code_sha256": sha256(Path(__file__)),
        "windows": {k: [a.isoformat(), b.isoformat()] for k, (a, b) in WINDOWS.items()},
        "event_time_rule": "orders at clocks in (S, S+30] pay 4x the desk cost per order",
        "nw_lag": "max(floor(4 (T/100)^(2/9)), 2)",
    }
    write_outputs(res, tabs, screens, sec_tabs)


def write_outputs(
    res: Json,
    tabs: dict[str, dict[str, pd.DataFrame]],
    screens: dict[str, pd.DataFrame],
    sec_tabs: dict[str, pd.DataFrame],
) -> None:
    """results.json, trials.jsonl, events.csv, exclusions.csv (no prices, no cost parameters)."""
    cols = [
        "window", "item", "day", "clock", "role", "chair", "kind", "time_flag", "contract",
        "status", "m_pbps", "pos", "hold_pbps", "gross_bp", "net_bp", "stress_net_bp",
    ]  # fmt: skip
    parts = [
        tab[[c for c in cols if c in tab]].assign(rule=f"SPK-1/{h}/base")
        for h, by_win in tabs.items()
        for tab in by_win.values()
    ]
    ev = pd.concat(parts, ignore_index=True)
    ev.round(4).to_csv(HERE / "events.csv", index=False)
    exc = pd.concat(
        [
            s.loc[
                s["reason"] != "",
                ["window", "item", "day", "clock", "role", "kind", "reason", "detail"],
            ]
            for s in screens.values()
        ],
        ignore_index=True,
    )
    price = ev.loc[(ev["status"] != "trade") & (ev["rule"] == "SPK-1/H1/base")]
    price = price.assign(reason=price["status"], detail="")[
        ["window", "item", "day", "clock", "role", "kind", "reason", "detail"]
    ]
    exc_all = pd.concat([exc, price], ignore_index=True)
    exc_all.to_csv(HERE / "exclusions.csv", index=False)
    res["exclusion_table_h1"] = clean(exc_all.astype(str).to_dict(orient="records"))
    (HERE / "results.json").write_text(json.dumps(clean(res), indent=1) + "\n")
    code = res["meta"]["code_sha256"]
    rows: list[Json] = []

    def add(cid: str, sample: str, stats: Json, note: str) -> None:
        for metric, key, unit in (
            ("net_bp_per_event", "mean", "bp"),
            ("nw_t", "nw_t", "t"),
        ):
            rows.append(
                {
                    "candidate_id": cid,
                    "run_id": RUN_ID,
                    "sample": sample,
                    "metric": metric,
                    "value": stats.get(key),
                    "unit": unit,
                    "n_obs": stats.get("n", 0),
                    "cost_id": COST_ID,
                    "code": code,
                    "status": "ok" if stats.get("n", 0) > 1 else "failed",
                    "note": note,
                }
            )

    for h in ("H1", "H2"):
        for win in WINDOWS:
            add(f"SPK-1/{h}/base", win, res[h][win]["net"], "desk net at USD 3k DV01")
            bm = res[h][win]["benchmark"]
            d = bm["rule_minus_benchmark"]
            add(
                f"SPK-1/B/matched-days-{h.lower()}",
                win,
                bm["benchmark_net"],
                f"benchmark (b) desk net; rule minus (b) mean {d.get('mean', math.nan):.4f} bp, "
                f"t {d.get('nw_t', math.nan):.2f}",
            )
    for k in sec_tabs:
        add(
            f"SPK-1/{k}",
            "development",
            res["secondary"][k]["net"],
            f"Holm one-sided p {res['secondary'][k]['holm_p_one_sided']:.4f}",
        )
    with (HERE / "trials.jsonl").open("w") as fh:
        for r in rows:
            fh.write(json.dumps(clean(r)) + "\n")


if __name__ == "__main__":
    main()
