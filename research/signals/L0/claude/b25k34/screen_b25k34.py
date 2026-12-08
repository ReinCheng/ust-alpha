"""L0 batch 25 screen (Claude): K3 VMDUR-1 (volatility-managed duration timing) and K4 WKD-2.

Cards: ``research/signals/L0/batch_2026-12-08_b25_new.md`` (binding), sleeve gates and book
admission from ``research/signals/L0/batch_2026-12-07_b16_sleeves.md``. Harness
``ustalpha.screen``: development 2010-06-07..2018-12-31, validation 2019-2022, recent 2023-2024,
2025+ sealed; ``desk-v1`` at USD 3k DV01 per unit. Run from the worktree root::

    USTALPHA_DATA_DIR=<ust-alpha>/data uv run --locked python \
        research/signals/L0/claude/b25k34/screen_b25k34.py

Writes ``results.json``, ``trials.jsonl`` and two aggregate figures next to this file (no price
level, no trade ledger, no cost parameter).

Rulings (written 2026-12-08 before any return of K3 or K4 was computed; the only data read before
them were the ZN and ZF marked-session calendars 2010-06-07..2024-12-31, dates only)
------------------------------------------------------------------------------------------------
General
- R1 Everything runs through the harness: 15:00 New York marks, execution at the first mark
  strictly after a decision is known, rolls at 15:00 the session before the switch (a roll is one
  exit and one entry order), ``desk-v1`` per order at USD 3k DV01 per unit, Newey-West lag 10 on
  daily net (flat sessions count as zero), Sharpe on 252 sessions, USD/day at one unit. Each window
  is simulated flat to flat. Run id ``claude-r0-20261208``. Nothing dated 2025-01-01 or later is
  read (the harness refuses it).
- R2 Each window is read once: one ``run_card`` call per variant on (development, validation,
  recent); every diagnostic and figure reuses those simulations or the same-run leg simulations of
  R7. No rule is changed after a return is seen.

K3 VMDUR-1
- R3 dy = the harness ``dy_bp`` of the traded root (yield change from the previous 15:00 mark,
  bp, GSW CTD DV01, inside one contract; NaN on a roll gap). RV_t = mean of dy^2 over the last 20
  marked sessions up to and including t, with at least 15 finite values (else undefined). Not
  demeaned; the scale is absorbed by c.
- R4 "Rebalanced weekly": the decision is taken on the FIRST marked session of each ISO week
  (Monday-Sunday), from RV known at that session's 15:00 mark, and is labelled with that date, so
  the harness trades it at the next marked session's mark (normally Tuesday). The first marked
  session of a week is known when it happens (no calendar foresight). The position is held until
  the next weekly decision trades.
- R5 c_t = 1 / mean(1/RV) over the 156 weekly decisions ending at t (t included, about three
  years). Managed leg M_t = c_t / RV_t. The constant long = the trailing average of c_t / RV over
  those same 156 decisions, which is exactly 1 unit by construction; H1 position = M_t - 1 (net
  units, one order per change). Only RV of decisions dated <= t enters c_t. Strict window: no
  decision before 156 defined RVs exist; data start 2010-01, so the first decision is about
  2013-02. Development therefore trades 2013-2018 only, and the 2010-12 sub-period is flat (mean 0:
  not positive under the harness gate). No expanding-window fallback (it would be another variant).
  A week whose RV is undefined keeps the previous position (no decision row).
- R6 No cap on position or order size (the card has none). Reported: the largest |net units| held,
  the largest weekly order, and the share of weekly orders above 3.33 units (USD 10k DV01, the
  fitted range of the cost table, PROCESS section 3).
- R7 Legs apart: the managed leg (+M_t alone) and the constant leg (+1 unit from the first H1
  decision) are simulated alone through the harness on the same windows; gross, cost and net by
  year. H1 gross = managed gross - constant gross exactly (linear); H1 pays cost only on the net.
- R8 Verdicts. L0: the harness development gates. Book admission: harness ``sleeve_admission``
  (development + validation, batch 16) AND, on recent, mean daily net > 0, mean without the five
  best days > 0 and largest calendar-year share <= 60% (the validation thresholds) AND daily
  correlation with the EOM-1 H1 proxy on pooled development + validation + recent < 0.3 (the
  larger of the booked and MTM correlations where defined). H1 (ZN) decides; S1 (ZF) is reported
  with Holm over {H1, S1} per window (two-sided normal p of the daily NW t) and is never admitted
  alone.

K4 WKD-2
- R9 Calendar = the ZN marked sessions of the harness. Market-holiday weekdays = US federal
  holidays (pandas ``USFederalHolidayCalendar``) plus Good Friday plus the one-off closures
  2012-10-29 and 2012-10-30 (Hurricane Sandy) and 2018-12-05 (national day of mourning). A weekday
  with a ZN mark is an open session whatever its holiday status (Columbus Day, Veterans Day,
  2021-06-18 and 2021-12-31 are marked: not closures).
- R10 For each marked session s with next marked session s': the night is an EVENT when the
  calendar days strictly between s and s' include a Saturday, a Sunday or a market-holiday weekday
  ("the last session before a weekend or market holiday", read on the marked calendar as PROCESS 2b
  C1 says). Unmarked weekdays that are not holidays (early closes, vendor gaps) are spanned inside
  a hold but never make an event alone (in 2010-2024 only 2020-06-30). CONTROL ("ordinary night,
  Tuesday to Wednesday"): s is a Tuesday and s' is the next calendar day. Any other night is
  neither.
- R11 Hold: +1 unit ZN after the mark of each event session s, flat after the mark of s'.
  Consecutive events (a pre-holiday night followed by a weekend) are held continuously: one harness
  trade, one round trip. Events whose s' lies outside the window are dropped (the last session of
  2018 and of 2022, and 2024-12-31, whose night ends in the sealed 2025).
- R12 Test (the card's, read once): pooled 2019-2024 = the validation and recent daily net series
  concatenated (each simulated flat to flat). Pass iff (a) pooled mean daily net > 0 and its NW t
  (lag 10) >= 1.0; (b) mean daily net > 0 in validation and in recent; (c) pooled mean daily net
  without the five best days > 0; (d) pooled mean gross per trade >= 3 x pooled mean round trip
  per trade. Development 2010-2018 is reported only (seen by WKD-1): its harness L0 gates are
  information, not a verdict.
- R13 Control: the same harness run with +1 unit on control nights (``WKD-2/C1/tuewed``),
  reported, never admitted. Event minus control: per-night gross (the daily gross of s'), Welch t,
  per window and pooled 2019-2024. Gross is compared because both pay one round trip per night
  (merged events pay less; net is reported apart).
- R14 Book admission of K4 (reported beside R12): R12 passes AND the batch-16 data checks with
  development (seen) as development and the pooled test as validation (mean > 0, NW t >= 1.0 on
  development, without-best-5 > 0 in each, year share <= 40% / 60%) AND the EOM-1 correlation on
  pooled development + validation + recent < 0.3. The harness's own development + validation
  admission row is not used for K4 (its validation is not the card's test).
"""

import itertools
import json
import logging
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from statistics import NormalDist
from typing import Any, Final, Literal

import numpy as np
import pandas as pd
from pandas.tseries.holiday import GoodFriday, USFederalHolidayCalendar

from ustalpha.book import ledger
from ustalpha.screen import CardResult, Window, dumps_rows, marks, run_card, treasury
from ustalpha.screen.engine import Simulation, simulate
from ustalpha.screen.reference import eom1_mtm
from ustalpha.screen.verdict import eom1_booked, newey_west_t, trial_rows
from ustalpha.screen.windows import window

LOG = logging.getLogger(__name__)
HERE: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r0-20261208"
SAMPLES: Final = ("development", "validation", "recent")
TEST_SAMPLES: Final = ("validation", "recent")
RV_SESSIONS: Final = 20
RV_MIN_OBS: Final = 15
TRAIL_WEEKS: Final = 156
ORDER_RANGE_UNITS: Final = 10.0 / 3.0  # USD 10k DV01 in USD 3k units (PROCESS section 3)
DAYS_PER_YEAR: Final = 252
USD_PER_BP_UNIT: Final = 3000.0
CORR_MAX: Final = 0.30
VAL_YEAR_SHARE: Final = 0.60
DEV_YEAR_SHARE: Final = 0.40
EXTRA_CLOSURES: Final = frozenset({date(2012, 10, 29), date(2012, 10, 30), date(2018, 12, 5)})  # R9
COLORS: Final = ("#257de0", "#f47230", "#00b894", "#7a7a7a", "#191919")

type SignalFn = Callable[[Window], pd.DataFrame]
type Part = Literal["net", "managed", "constant"]
type NightKind = Literal["event", "control", "other"]


# ------------------------------------------------------------------ K3: weights (pure)


def realised_variance(dy: pd.Series, n: int = RV_SESSIONS, min_obs: int = RV_MIN_OBS) -> pd.Series:
    """R3: mean of dy^2 over the last ``n`` rows up to and including each row (bp^2).

    Value at row t uses rows <= t only; undefined (NaN) with fewer than ``min_obs`` finite dy.
    """
    sq = dy.astype(float) ** 2
    return sq.rolling(n, min_periods=min_obs).mean()


def weekly_decision_days(days: Sequence[date]) -> list[date]:
    """R4: the first marked session of each ISO week (ascending); known when it happens."""
    seen: set[tuple[int, int]] = set()
    out: list[date] = []
    for d in sorted(days):
        iso = d.isocalendar()
        key = (iso.year, iso.week)
        if key not in seen:
            seen.add(key)
            out.append(d)
    return out


def managed_weights(rv: pd.Series, trail: int = TRAIL_WEEKS) -> pd.DataFrame:
    """R5: scaling constant, managed leg and net position at each weekly decision (pure).

    Args:
        rv: RV at the weekly decisions (index ascending decision dates, bp^2; NaN = undefined).
        trail: trailing decisions that set c (156 = about three years), t included.

    Returns:
        ``inv_rv``, ``c`` (= 1 / trailing mean of 1/RV, NaN until ``trail`` finite values),
        ``managed`` (= c / RV, units), ``constant`` (1.0 where ``managed`` is defined) and ``net``
        (= managed - 1). Row t uses rows <= t only; the trailing mean of c_t / RV over the window
        ending at t is exactly 1 (beta-neutral over the trailing window).
    """
    inv = 1.0 / rv.astype(float).where(rv > 0)
    c = 1.0 / inv.rolling(trail, min_periods=trail).mean()
    managed = c * inv
    constant = pd.Series(np.where(managed.notna(), 1.0, np.nan), index=rv.index)
    return pd.DataFrame(
        {"inv_rv": inv, "c": c, "managed": managed, "constant": constant, "net": managed - 1.0}
    )


def vmdur_target(dy: pd.Series, part: Part, root: str) -> pd.DataFrame:
    """Date-labelled weekly target of one part (R3-R5, R7); rows with an undefined value dropped.

    Args:
        dy: yield change per marked session (index session dates ascending, bp).
        part: ``net`` (H1/S1), ``managed`` or ``constant`` (the legs of R7).
        root: the leg (column) name.
    """
    rv = realised_variance(dy)
    days = weekly_decision_days(list(dy.index))
    w = managed_weights(rv.loc[pd.Index(days)])
    values = w[part].dropna()
    return values.to_frame(root)


def vmdur_signal(root: str, part: Part) -> SignalFn:
    """VMDUR-1 signal (one part) reading the harness marks up to the window's end."""

    def signal(w: Window) -> pd.DataFrame:
        m = marks.treasury_marks([root], sample=w.sample)
        dy = pd.Series(m["dy_bp"].to_numpy(dtype=float), index=pd.Index(m["session_date"]))
        return vmdur_target(dy, part, root)

    signal.__name__ = f"vmdur_{root.lower()}_{part}"
    return signal


# ------------------------------------------------------------------ K4: calendar (pure)


def market_holidays(start: date, end: date) -> frozenset[date]:
    """R9: US federal holidays, Good Fridays and the named one-off closures in ``start..end``."""
    fed = {
        d.date()
        for d in USFederalHolidayCalendar().holidays(pd.Timestamp(start), pd.Timestamp(end))
    }
    good_friday = {d.date() for d in GoodFriday.dates(pd.Timestamp(start), pd.Timestamp(end))}
    extra = {d for d in EXTRA_CLOSURES if start <= d <= end}
    return frozenset(d for d in fed | good_friday | extra if start <= d <= end)


def classify_nights(cal: Sequence[date], holidays: frozenset[date]) -> pd.DataFrame:
    """R10: classify the night after each marked session (all but the last) (pure).

    Returns:
        Index ``session`` (s); ``next_session`` (s'), ``gap_days``, ``weekend`` (a Saturday or
        Sunday lies strictly between), ``holiday`` (a market-holiday weekday lies between),
        ``unmarked_other`` (weekdays between that are not holidays: early closes, vendor gaps),
        ``kind`` (``event``, ``control`` or ``other``).
    """
    days = sorted(cal)
    rows: list[dict[str, Any]] = []
    for s, nxt in itertools.pairwise(days):
        between = [s + timedelta(days=k) for k in range(1, (nxt - s).days)]
        weekend = any(d.weekday() >= 5 for d in between)
        holiday = any(d.weekday() < 5 and d in holidays for d in between)
        other = sum(1 for d in between if d.weekday() < 5 and d not in holidays)
        kind: NightKind
        if weekend or holiday:
            kind = "event"
        elif s.weekday() == 1 and (nxt - s).days == 1:
            kind = "control"
        else:
            kind = "other"
        rows.append(
            {
                "session": s,
                "next_session": nxt,
                "gap_days": (nxt - s).days,
                "weekend": weekend,
                "holiday": holiday,
                "unmarked_other": other,
                "kind": kind,
            }
        )
    return pd.DataFrame(rows).set_index("session")


def to_labels(held: pd.Series) -> pd.Series:
    """Date labels: the position held after session s's mark is labelled with the session before.

    A date label d is known by 24:00 New York of d and trades at the next marked session's mark
    (harness), so the label of s's position is the previous marked session (the first session of
    the calendar is labelled the day before it).
    """
    days = list(held.index)
    labels = [days[0] - timedelta(days=1), *days[:-1]]
    return pd.Series(held.to_numpy(dtype=float), index=pd.Index(labels))


def hold_target(cal: Sequence[date], kind: NightKind, holidays: frozenset[date]) -> pd.Series:
    """+1 after the mark of each night of ``kind``, else 0, date-labelled (R11, R13; pure)."""
    days = sorted(cal)
    nights = classify_nights(days, holidays)
    chosen = set(nights.index[nights["kind"] == kind])
    held = pd.Series([1.0 if d in chosen else 0.0 for d in days], index=pd.Index(days))
    return to_labels(held)


def wkd_signal(kind: NightKind, root: str = "ZN") -> SignalFn:
    """WKD-2 (``event``) or its control (``control``) on the window's marked calendar."""

    def signal(w: Window) -> pd.DataFrame:
        cal = list(marks.session_calendar(w.sample, root=root).index)
        hol = market_holidays(cal[0] - timedelta(days=10), cal[-1] + timedelta(days=10))
        return hold_target(cal, kind, hol).to_frame(root)

    signal.__name__ = f"wkd2_{kind}"
    return signal


# ------------------------------------------------------------------ statistics


def two_sided_p(t: float) -> float:
    """Two-sided normal p of a t statistic (NaN in, NaN out)."""
    return 2 * (1 - NormalDist().cdf(abs(t))) if math.isfinite(t) else math.nan


def holm(ps: Mapping[str, float]) -> dict[str, float]:
    """Holm step-down adjusted p values (NaN stays NaN and is not counted)."""
    finite = sorted((p, k) for k, p in ps.items() if math.isfinite(p))
    m = len(finite)
    out = dict.fromkeys(ps, math.nan)
    running = 0.0
    for i, (p, k) in enumerate(finite):
        running = max(running, min(1.0, (m - i) * p))
        out[k] = running
    return out


def welch(a: np.ndarray, b: np.ndarray) -> dict[str, float]:
    """Difference of means a - b with Welch's t (sd ddof 1)."""
    a, b = a[np.isfinite(a)], b[np.isfinite(b)]
    if len(a) < 2 or len(b) < 2:
        return {"n_a": len(a), "n_b": len(b), "diff": math.nan, "t": math.nan}
    va, vb = a.var(ddof=1) / len(a), b.var(ddof=1) / len(b)
    diff = float(a.mean() - b.mean())
    return {
        "n_a": len(a),
        "n_b": len(b),
        "mean_a": float(a.mean()),
        "mean_b": float(b.mean()),
        "diff": diff,
        "t": diff / math.sqrt(va + vb) if va + vb > 0 else math.nan,
    }


def ex_best5(net: pd.Series) -> float:
    """Mean daily net without the five best days."""
    v = np.sort(net.dropna().to_numpy(dtype=float))[:-5]
    return float(v.mean()) if len(v) else math.nan


def corr(a: pd.Series, b: pd.Series, min_obs: int = 250) -> float:
    """Daily correlation on shared sessions (NaN under ``min_obs`` or a constant series)."""
    j = pd.concat([a.rename("a"), b.rename("b")], axis=1, join="inner").dropna()
    if len(j) < min_obs or j["a"].std() == 0 or j["b"].std() == 0:
        return math.nan
    return float(j["a"].corr(j["b"]))


def daily_stats(daily: pd.DataFrame, trades: pd.DataFrame) -> dict[str, Any]:
    """Pooled statistics of concatenated harness frames (yield bp per USD 3k DV01 unit)."""
    net = daily["net_bp"].astype(float)
    gross = daily["gross_bp"].astype(float)
    sd = float(net.std(ddof=1))
    n_tr = len(trades)
    g_tr = float(trades["gross_bp"].mean()) if n_tr else math.nan
    rt = float(trades["rt_bp"].mean()) if n_tr else math.nan
    share, year = ledger.year_share(net)
    return {
        "sessions": len(net),
        "trades": n_tr,
        "gross_per_trade_bp": g_tr,
        "net_per_trade_bp": float(trades["net_bp"].mean()) if n_tr else math.nan,
        "round_trip_bp": rt,
        "gross_over_round_trip": g_tr / rt if n_tr and rt > 0 else math.nan,
        "mean_daily_gross_bp": float(gross.mean()),
        "mean_daily_net_bp": float(net.mean()),
        "nw_t_net": newey_west_t(net),
        "sharpe_annual": float(net.mean()) / sd * math.sqrt(DAYS_PER_YEAR) if sd > 0 else math.nan,
        "usd_per_day": float(net.mean()) * USD_PER_BP_UNIT,
        "mean_ex_best5_bp": ex_best5(net),
        "year_share": share,
        "year_share_year": year,
        "net_sum_bp": float(net.sum()),
    }


def by_year(daily: pd.DataFrame) -> dict[str, dict[str, float]]:
    """Gross, cost and net sums (bp) and mean daily net per calendar year."""
    years = pd.Series([d.year for d in daily.index], index=daily.index)
    out: dict[str, dict[str, float]] = {}
    for y, g in daily.groupby(years):
        out[str(y)] = {
            "gross_bp": float(g["gross_bp"].sum()),
            "cost_bp": float(g["cost_bp"].sum()),
            "net_bp": float(g["net_bp"].sum()),
            "mean_daily_net_bp": float(g["net_bp"].mean()),
            "sessions": len(g),
        }
    return out


def eom1_corr(net: pd.Series, samples: Sequence[str], trades: pd.DataFrame) -> dict[str, float]:
    """Correlation with the EOM-1 H1 proxy (MTM) and the booked EOM-1 stream on ``samples``."""
    mtm = pd.concat([eom1_mtm(s) for s in samples])
    book = pd.concat([eom1_booked(s) for s in samples])
    cal = pd.Index(net.index)
    if len(trades):
        booked = trades.groupby("exit")["net_bp"].sum().reindex(cal, fill_value=0.0)
    else:
        booked = pd.Series(0.0, index=cal)
    c_mtm = corr(net, mtm)
    c_book = corr(booked, book) if len(book) else math.nan
    finite = [c for c in (c_mtm, c_book) if math.isfinite(c)]
    return {"mtm": c_mtm, "booked": c_book, "max": max(finite) if finite else math.nan}


def _concat(sims: Sequence[Simulation]) -> tuple[pd.DataFrame, pd.DataFrame]:
    daily = pd.concat([s.daily for s in sims])
    trades = pd.concat([s.trades for s in sims if len(s.trades)], ignore_index=True)
    return daily, trades


# ------------------------------------------------------------------ trial rows


type RowSpec = tuple[str, float | bool, str, int]  # metric, value, unit, n_obs


def row(candidate: str, sample: str, spec: RowSpec, code: str, note: str) -> dict[str, Any] | None:
    """One ``trials.jsonl`` row; None when the value is not finite (the ledger has no nulls)."""
    metric, value, unit, n_obs = spec
    x = float(value)
    if not math.isfinite(x):
        return None
    return {
        "candidate_id": candidate,
        "run_id": RUN_ID,
        "sample": sample,
        "metric": metric,
        "value": x,
        "unit": unit,
        "n_obs": int(n_obs),
        "cost_id": "desk-v1",
        "code": code,
        "status": "ok",
        "note": note,
    }


def keep(rows: Sequence[dict[str, Any] | None]) -> list[dict[str, Any]]:
    """Drop undefined rows."""
    return [r for r in rows if r is not None]


def sample_rows(res: CardResult, note: str) -> list[dict[str, Any]]:
    """Harness rows of each sample's verdict (no harness admission rows)."""
    return [
        r
        for s in res.results.values()
        for r in trial_rows(s.verdict, run_id=RUN_ID, code=res.code, note=note)
    ]


# ------------------------------------------------------------------ K3 run


@dataclass(frozen=True, slots=True, kw_only=True)
class Variant:
    """One VMDUR-1 variant."""

    role: str
    card_id: str
    root: str


K3_VARIANTS: Final = (
    Variant(role="H1", card_id="VMDUR-1/H1/zn", root="ZN"),
    Variant(role="S1", card_id="VMDUR-1/S1/zf", root="ZF"),
)


def position_diag(sim: Simulation, root: str) -> dict[str, float]:
    """R6: size of positions and weekly orders (units of USD 3k DV01)."""
    units = sim.daily[f"units_{root}"].astype(float)
    orders = sim.daily["turnover_units"].astype(float)
    orders = orders.loc[orders > 0]
    return {
        "mean_abs_units": float(units.abs().mean()),
        "mean_units": float(units.mean()),
        "max_abs_units": float(units.abs().max()),
        "share_long": float((units > 0).mean()),
        "orders": len(orders),
        "max_order_units": float(orders.max()) if len(orders) else math.nan,
        "share_orders_above_10k_dv01": (
            float((orders > ORDER_RANGE_UNITS).mean()) if len(orders) else math.nan
        ),
        "share_sessions_above_10k_dv01": float((units.abs() > ORDER_RANGE_UNITS).mean()),
    }


def run_k3() -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, pd.Series]]:
    """K3 on all three windows: verdicts, legs by year, admission with recent, Holm."""
    out: dict[str, Any] = {"variants": {}}
    rows: list[dict[str, Any]] = []
    curves: dict[str, pd.Series] = {}
    results: dict[str, CardResult] = {}
    for v in K3_VARIANTS:
        LOG.info("running %s", v.card_id)
        legs = {v.root: treasury(v.root)}
        res = run_card(vmdur_signal(v.root, "net"), legs, v.card_id, samples=SAMPLES, run_id=RUN_ID)
        results[v.card_id] = res
        note = f"b25 K3 {v.role}: c/RV20 weekly minus the trailing-average constant long, {v.root}"
        rows += res.trial_rows(note=note)
        legsims = {
            part: {
                s: simulate(vmdur_signal(v.root, part)(window(s)), legs, sample=s) for s in SAMPLES
            }
            for part in ("managed", "constant")
        }
        sims = [res.results[s].simulation for s in SAMPLES]
        daily_all, trades_all = _concat(sims)
        curves[v.card_id] = daily_all["net_bp"]
        for part, ps in legsims.items():
            curves[f"{v.card_id}:{part}"] = pd.concat([ps[s].daily["gross_bp"] for s in SAMPLES])
        # recent admission checks (R8)
        rec = res.results["recent"].simulation
        rec_net = rec.daily["net_bp"].astype(float)
        rec_share, _ = ledger.year_share(rec_net)
        eom = eom1_corr(daily_all["net_bp"], SAMPLES, trades_all)
        adm = res.admission
        rec_checks = {
            "rec_mean_net_gt_0": (float(rec_net.mean()), float(rec_net.mean()) > 0),
            "rec_mean_ex_best5_gt_0": (ex_best5(rec_net), ex_best5(rec_net) > 0),
            "rec_year_share_le_60pct": (rec_share, rec_share <= VAL_YEAR_SHARE),
            "corr_eom1_all_lt_0.3": (eom["max"], eom["max"] < CORR_MAX),
        }
        dev_val = bool(adm.book_candidate) if adm is not None else False
        book = dev_val and all(ok for _, ok in rec_checks.values())
        n_rec, n_all = len(rec_net), len(daily_all)
        rows += keep(
            [
                row(v.card_id, "recent",
                    (f"adm_{k}", val,
                     "corr" if k.startswith("corr") else "share" if "share" in k else "bp",
                     n_all if k.startswith("corr") else n_rec), res.code,
                    "R8: batch-16 validation checks applied to recent; corr on dev+val+recent")
                for k, (val, _) in rec_checks.items()
            ]
            + [
                row(v.card_id, "recent", (f"adm_{k}_pass", ok, "pass", n_rec), res.code, "R8")
                for k, (_, ok) in rec_checks.items()
            ]
            + [
                row(v.card_id, "recent", ("book_candidate_dev_val_recent", book, "pass", n_all),
                    res.code, "R8: harness dev+val admission AND recent checks")
            ]
        )  # fmt: skip
        legs_by_year = {
            part: {s: by_year(ps[s].daily) for s in SAMPLES} for part, ps in legsims.items()
        }
        leg_summary = {
            part: {
                s: {
                    "gross_sum_bp": float(ps[s].daily["gross_bp"].sum()),
                    "cost_sum_bp": float(ps[s].daily["cost_bp"].sum()),
                    "mean_daily_gross_bp": float(ps[s].daily["gross_bp"].mean()),
                    "nw_t_gross": newey_west_t(ps[s].daily["gross_bp"]),
                    "sharpe_gross": _sharpe(ps[s].daily["gross_bp"]),
                }
                for s in SAMPLES
            }
            for part, ps in legsims.items()
        }
        out["variants"][v.card_id] = {
            "role": v.role,
            **res.to_json(),
            "by_year_net": {s: by_year(res.results[s].simulation.daily) for s in SAMPLES},
            "legs_by_year": legs_by_year,
            "legs_summary": leg_summary,
            "positions": {s: position_diag(res.results[s].simulation, v.root) for s in SAMPLES},
            "first_trade_session": str(
                min(res.dev.simulation.daily.index[res.dev.simulation.daily["active"]])
            ),
            "recent_admission": {
                k: {"value": val, "passed": ok} for k, (val, ok) in rec_checks.items()
            },
            "eom1_corr_all_windows": eom,
            "book_candidate_dev_val": dev_val,
            "book_candidate_dev_val_recent": book,
        }
    summary: dict[str, Any] = {}
    for s in SAMPLES:
        pvals = {k: two_sided_p(r.results[s].verdict.nw_t_net) for k, r in results.items()}
        adj = holm(pvals)
        summary[s] = {k: {"p_two_sided": pvals[k], "p_holm": adj[k]} for k in pvals}
        rows += keep(
            [
                row(k, s, ("holm_p_net", adj[k], "p", r.results[s].verdict.sessions), r.code,
                    "Holm over VMDUR-1 H1 and S1")
                for k, r in results.items()
            ]
        )  # fmt: skip
    out["holm"] = summary
    return out, rows, curves


def _sharpe(x: pd.Series) -> float:
    sd = float(x.std(ddof=1))
    return float(x.mean()) / sd * math.sqrt(DAYS_PER_YEAR) if sd > 0 else math.nan


# ------------------------------------------------------------------ K4 run


def night_returns(sim: Simulation, nights: pd.DataFrame, kind: NightKind) -> pd.Series:
    """Per-night gross (daily gross of s') of the nights of ``kind`` held in ``sim`` (R13)."""
    exits = nights.loc[nights["kind"] == kind, "next_session"]
    gross = sim.daily["gross_bp"]
    held = [d for d in exits if d in gross.index]
    return pd.Series(gross.loc[held].to_numpy(dtype=float), index=pd.Index(held))


def k4_rows(
    *,
    test: Mapping[str, Any],
    gates: Mapping[str, bool],
    passed: bool,
    adm: Mapping[str, bool],
    eom: Mapping[str, float],
    book: bool,
    diff: Mapping[str, Mapping[str, float]],
    n_all: int,
    code: str,
) -> list[dict[str, Any]]:
    """Trial rows of the K4 test (R12), admission (R14) and the control difference (R13)."""
    nt_n = int(test["sessions"])
    note = "R12 card test: pooled validation + recent (2019-2024), read once"
    cid = "WKD-2/H1/zn"
    test_units = (
        ("trades", "count"), ("gross_per_trade_bp", "bp"), ("net_per_trade_bp", "bp"),
        ("gross_over_round_trip", "ratio"), ("mean_daily_net_bp", "bp"), ("nw_t_net", "t"),
        ("sharpe_annual", "ratio"), ("usd_per_day", "USD"), ("mean_ex_best5_bp", "bp"),
        ("year_share", "share"),
    )  # fmt: skip
    specs: list[tuple[str, RowSpec, str]] = [
        ("recent", (f"test_{k}", float(test[k]), u, nt_n), note) for k, u in test_units
    ]
    specs += [("recent", (f"rule_test_{k}", ok, "pass", nt_n), note) for k, ok in gates.items()]
    specs.append(("recent", ("rule_test_all_pass", passed, "pass", nt_n), note))
    specs += [("recent", (f"adm_{k}", ok, "pass", n_all), "R14") for k, ok in adm.items()]
    specs.append(
        ("recent", ("adm_corr_eom1_all", eom["max"], "corr", n_all),
         "R14: max of MTM and booked, dev+val+recent")
    )  # fmt: skip
    specs.append(
        ("recent", ("book_candidate", book, "pass", n_all),
         "R14: card test AND batch-16 data checks (dev seen, pooled test as validation)")
    )  # fmt: skip
    for s, d in diff.items():
        sample, pre = ("recent", "test_") if s == "test_2019_2024" else (s, "")
        n_d = int(d["n_a"]) + int(d["n_b"])
        specs.append((sample, (f"{pre}event_minus_control_gross_bp", d["diff"], "bp", n_d), s))
        specs.append((sample, (f"{pre}event_minus_control_welch_t", d["t"], "t", n_d), s))
    return keep([row(cid, sample, spec, code, nt) for sample, spec, nt in specs])


def run_k4() -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, pd.Series]]:
    """K4 on all three windows: the card's test on 2019-2024, the control and the difference."""
    legs = {"ZN": treasury("ZN")}
    LOG.info("running WKD-2")
    ev = run_card(wkd_signal("event"), legs, "WKD-2/H1/zn", samples=SAMPLES, run_id=RUN_ID)
    ct = run_card(wkd_signal("control"), legs, "WKD-2/C1/tuewed", samples=SAMPLES, run_id=RUN_ID)
    rows = sample_rows(
        ev, "b25 K4 H1: long ZN over weekends and market holidays; dev reported only"
    )
    rows += sample_rows(ct, "b25 K4 control: long ZN Tuesday to Wednesday nights, reported only")
    nights: dict[str, pd.DataFrame] = {}
    per_night: dict[str, dict[str, pd.Series]] = {}
    counts: dict[str, Any] = {}
    for s in SAMPLES:
        cal = list(marks.session_calendar(s, root="ZN").index)
        hol = market_holidays(cal[0] - timedelta(days=10), cal[-1] + timedelta(days=10))
        nt = classify_nights(cal, hol)
        nights[s] = nt
        e = nt.loc[nt["kind"] == "event"]
        counts[s] = {
            "events": len(e),
            "pre_weekend": int(e["weekend"].sum()),
            "midweek_holiday_only": int((~e["weekend"]).sum()),
            "long_closure_gap_ge_4_days": int((e["gap_days"] >= 4).sum()),
            "events_spanning_unmarked_non_holiday": int((e["unmarked_other"] > 0).sum()),
            "control_nights": int((nt["kind"] == "control").sum()),
            "other_nights": int((nt["kind"] == "other").sum()),
            "other_examples": [str(d) for d in nt.index[nt["kind"] == "other"][:5]]
            if s == "validation"
            else [],
        }
        per_night[s] = {
            "event": night_returns(ev.results[s].simulation, nt, "event"),
            "control": night_returns(ct.results[s].simulation, nt, "control"),
        }
    # the card's test (R12)
    tdaily, ttrades = _concat([ev.results[s].simulation for s in TEST_SAMPLES])
    test = daily_stats(tdaily, ttrades)
    val_mean = float(ev.results["validation"].simulation.daily["net_bp"].mean())
    rec_mean = float(ev.results["recent"].simulation.daily["net_bp"].mean())
    gates = {
        "a_pooled_net_gt_0_and_nw_t_ge_1": bool(
            test["mean_daily_net_bp"] > 0 and test["nw_t_net"] >= 1.0
        ),
        "b_validation_net_gt_0": val_mean > 0,
        "b_recent_net_gt_0": rec_mean > 0,
        "c_pooled_ex_best5_gt_0": bool(test["mean_ex_best5_bp"] > 0),
        "d_gross_ge_3x_round_trip": bool(test["gross_over_round_trip"] >= 3.0),
    }
    passed = all(gates.values())
    # admission (R14)
    ddaily = ev.dev.simulation.daily
    dev = daily_stats(ddaily, ev.dev.simulation.trades)
    adaily, atrades = _concat([ev.results[s].simulation for s in SAMPLES])
    eom = eom1_corr(adaily["net_bp"], SAMPLES, atrades)
    adm = {
        "card_test_pass": passed,
        "dev_mean_net_gt_0": dev["mean_daily_net_bp"] > 0,
        "dev_nw_t_ge_1": bool(ledger.nw_t(ddaily["net_bp"].to_numpy(dtype=float)) >= 1.0),
        "dev_ex_best5_gt_0": bool(dev["mean_ex_best5_bp"] > 0),
        "dev_year_share_le_40pct": bool(dev["year_share"] <= DEV_YEAR_SHARE),
        "test_year_share_le_60pct": bool(test["year_share"] <= VAL_YEAR_SHARE),
        "corr_eom1_all_lt_0.3": bool(eom["max"] < CORR_MAX),
    }
    book = all(adm.values())
    # control and difference (R13)
    diff: dict[str, Any] = {}
    for s in SAMPLES:
        diff[s] = welch(
            per_night[s]["event"].to_numpy(dtype=float),
            per_night[s]["control"].to_numpy(dtype=float),
        )
    pe = pd.concat([per_night[s]["event"] for s in TEST_SAMPLES])
    pc = pd.concat([per_night[s]["control"] for s in TEST_SAMPLES])
    diff["test_2019_2024"] = welch(pe.to_numpy(dtype=float), pc.to_numpy(dtype=float))
    cdaily, ctrades = _concat([ct.results[s].simulation for s in TEST_SAMPLES])
    ctest = daily_stats(cdaily, ctrades)
    night_years: dict[str, dict[str, float]] = {}
    for kind in ("event", "control"):
        allv = pd.concat([per_night[s][kind] for s in SAMPLES])
        yrs = pd.Series([d.year for d in allv.index], index=allv.index)
        for y, g in allv.groupby(yrs):
            night_years.setdefault(str(y), {})[f"{kind}_n"] = len(g)
            night_years[str(y)][f"{kind}_mean_gross_bp"] = float(g.mean())
    rows += k4_rows(
        test=test, gates=gates, passed=passed, adm=adm, eom=eom, book=book, diff=diff,
        n_all=len(adaily), code=ev.code,
    )  # fmt: skip
    out = {
        "WKD-2/H1/zn": {**ev.to_json(), "admission": None, "book_candidate": None},
        "WKD-2/C1/tuewed": {**ct.to_json(), "admission": None, "book_candidate": None},
        "night_counts": counts,
        "test_2019_2024": {"stats": test, "gates": gates, "passed": passed},
        "control_test_2019_2024": ctest,
        "development_reported_only": dev,
        "admission_r14": {"checks": adm, "eom1_corr": eom, "book_candidate": book},
        "event_minus_control": diff,
        "nights_by_year": night_years,
        "by_year_net": {s: by_year(ev.results[s].simulation.daily) for s in SAMPLES},
    }
    curves = {
        "event": pd.concat([per_night[s]["event"] for s in SAMPLES]),
        "control": pd.concat([per_night[s]["control"] for s in SAMPLES]),
        "event_net": pd.concat([ev.results[s].simulation.daily["net_bp"] for s in SAMPLES]),
    }
    return out, rows, curves


# ------------------------------------------------------------------ output


def _clean(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {str(k): _clean(v) for k, v in obj.items()}
    if isinstance(obj, list | tuple):
        return [_clean(v) for v in obj]
    if isinstance(obj, float) and not math.isfinite(obj):
        return None
    if isinstance(obj, np.floating | np.integer | np.bool_):
        return _clean(obj.item())
    if isinstance(obj, date):
        return obj.isoformat()
    return obj


def figures(k3: Mapping[str, pd.Series], k4: Mapping[str, pd.Series]) -> None:
    """Fig 1: K3 cumulative net and legs. Fig 2: K4 cumulative per-night gross vs control."""
    import matplotlib as mpl  # noqa: PLC0415 - plotting loaded only when figures are drawn

    mpl.use("Agg")
    import matplotlib.pyplot as plt  # noqa: PLC0415

    def dividers(ax: Any) -> None:
        for d in ("2019-01-01", "2023-01-01"):
            ax.axvline(pd.Timestamp(d), color="#666666", ls="--", lw=0.8)
        ax.axhline(0, color="#191919", lw=0.5)
        ax.grid(alpha=0.2)

    fig, axes = plt.subplots(1, 2, figsize=(12, 5), sharex=True)
    for ax, (cid, root) in zip(
        axes, (("VMDUR-1/H1/zn", "ZN"), ("VMDUR-1/S1/zf", "ZF")), strict=True
    ):
        series = [
            (k3[cid], f"{cid} net (managed - constant)", COLORS[0], 1.6),
            (k3[f"{cid}:managed"], f"managed leg +c/RV {root}, gross", COLORS[1], 1.0),
            (k3[f"{cid}:constant"], f"constant leg +1 {root}, gross", COLORS[3], 1.0),
        ]
        for s, label, color, lw in series:
            x = pd.to_datetime(pd.Index(s.index))
            ax.plot(x, s.cumsum().to_numpy(), color=color, lw=lw, label=label)
        dividers(ax)
        ax.set_title(cid)
        ax.set_xlabel("session date (dashes: validation 2019, recent 2023)")
        ax.legend(fontsize=8)
    axes[0].set_ylabel("cumulative, yield bp (USD 3k DV01 units)")
    fig.suptitle("VMDUR-1: volatility-managed duration timing (net at desk-v1) and its legs")
    fig.tight_layout()
    fig.savefig(HERE / "fig1_vmdur_cumulative.png", dpi=110)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(10, 5))
    for kind, color, label in (
        ("event", COLORS[0], "weekend / holiday nights (WKD-2), gross"),
        ("control", COLORS[1], "Tuesday-Wednesday nights (control), gross"),
    ):
        s = k4[kind]
        ax.plot(pd.to_datetime(pd.Index(s.index)), s.cumsum().to_numpy(), color=color, lw=1.3,
                label=f"{label}, {len(s)} nights")  # fmt: skip
    s = k4["event_net"]
    ax.plot(pd.to_datetime(pd.Index(s.index)), s.cumsum().to_numpy(), color=COLORS[2], lw=1.0,
            ls="--", label="WKD-2 net (desk-v1)")  # fmt: skip
    dividers(ax)
    ax.set_title("WKD-2: long ZN over closed-market nights vs ordinary nights (test = 2019-2024)")
    ax.set_xlabel("session date (dashes: validation 2019, recent 2023)")
    ax.set_ylabel("cumulative, yield bp per USD 3k DV01 unit")
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(HERE / "fig2_wkd2_nights.png", dpi=110)
    plt.close(fig)


def run_all() -> dict[str, Any]:
    """Run K3 and K4; write results, trials and figures."""
    k3, rows3, c3 = run_k3()
    k4, rows4, c4 = run_k4()
    results = {
        "K3_VMDUR-1": k3,
        "K4_WKD-2": k4,
        "_meta": {
            "run_id": RUN_ID,
            "batch": "research/signals/L0/batch_2026-12-08_b25_new.md",
            "units": "yield bp per USD 3k DV01 unit; usd_per_day at 1 unit; desk-v1",
            "windows": {
                "development": "2010-06-07..2018-12-31",
                "validation": "2019-01-01..2022-12-31",
                "recent": "2023-01-01..2024-12-31",
            },
            "eom1_reference": "ustalpha.screen.reference.eom_last3 and the book's EOM-1 stream",
        },
    }
    (HERE / "results.json").write_text(json.dumps(_clean(results), indent=1) + "\n")
    (HERE / "trials.jsonl").write_text(dumps_rows(rows3 + rows4))
    figures(c3, c4)
    return results


def main() -> None:
    """Run the screen and log a one-line summary per card."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    res = run_all()
    for cid, v in res["K3_VMDUR-1"]["variants"].items():
        line = " | ".join(
            f"{s} t={v['samples'][s]['nw_t_net']:.2f} "
            f"net/day={v['samples'][s]['net_per_day_bp']:.3f}"
            for s in SAMPLES
        )
        LOG.info(
            "%s l0=%s book=%s %s", cid, v["l0_passed"], v["book_candidate_dev_val_recent"], line
        )
    t = res["K4_WKD-2"]["test_2019_2024"]
    LOG.info("WKD-2 test pass=%s %s", t["passed"], t["stats"])


if __name__ == "__main__":
    main()
