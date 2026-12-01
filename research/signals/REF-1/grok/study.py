# ruff: noqa: E501, PLR0912, PLR0915, PLR0917
"""REF-1 study (Grok): pre-refunding gains in Treasury futures.

Recomputes the pre-registered H1 trade, the placebo, the month-end split and the 30-cell family
from the SEAS-2 extract, then an exploratory search on development only. Desk-cost parameters are
read and applied; they are not written out.

Usage: .venv/bin/python research/signals/REF-1/grok/study.py
"""

from __future__ import annotations

import datetime as dt
import json
import math
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from scipy import stats

from ustalpha.config import CONFIG_DIR
from ustalpha.eval import desk_cost
from ustalpha.studies import ref1

HERE = Path(__file__).resolve().parent
NY = ZoneInfo("America/New_York")
ROOTS = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
DURATION = {"ZT": 1.9, "ZF": 4.1, "ZN": 6.3, "TN": 8.4, "ZB": 13.5, "UB": 18.5}
FACE = {
    "ZT": 200_000.0,
    "ZF": 100_000.0,
    "ZN": 100_000.0,
    "TN": 100_000.0,
    "ZB": 100_000.0,
    "UB": 100_000.0,
}
TICK_FALLBACK = {
    "ZT": 1 / 128,
    "ZF": 1 / 128,
    "ZN": 1 / 64,
    "TN": 1 / 64,
    "ZB": 1 / 32,
    "UB": 1 / 32,
}
MONTH_CODE = {"H": 3, "M": 6, "U": 9, "Z": 12}
TN_FROM = dt.date(2016, 1, 12)
SIZE_K = 3.0
DEV_START, DEV_END = dt.date(2010, 6, 7), dt.date(2018, 12, 31)
VAL_END = dt.date(2022, 12, 31)
PER_YEAR = 4.0  # four refundings a year
MIN_N_SELECT = 12  # development events required before a variant can be chosen
BOOT_N = 10_000
BOOT_SEED = 20261201
MOD = {
    "c0730": 7 * 60 + 29,
    "o0730": 7 * 60 + 30,
    "c1200": 11 * 60 + 59,
    "o1200": 12 * 60,
    "c1500": 14 * 60 + 59,
    "o1500": 15 * 60,
}
# Statutory debt-limit episodes (reinstatement through the public resolution date). A proxy for
# Wang and Zhao's "close to the ceiling" flag: this extract has no debt-stock series.
DEBT: tuple[tuple[dt.date, dt.date], ...] = (
    (dt.date(2011, 5, 16), dt.date(2011, 8, 2)),
    (dt.date(2013, 5, 19), dt.date(2013, 10, 17)),
    (dt.date(2015, 3, 16), dt.date(2015, 11, 2)),
    (dt.date(2017, 3, 16), dt.date(2017, 9, 8)),
    (dt.date(2019, 3, 2), dt.date(2019, 8, 2)),
    (dt.date(2021, 8, 1), dt.date(2021, 12, 16)),
)
FAMILY_ROOTS = ("ZN", "TN", "ZB", "UB", "BASKET")
FAMILY_CLOCKS = ("settle", "ny", "through")
EXPL_CLOCKS = ("settle", "ny", "through", "overnight_mon", "ny_through", "morning")
EXPL_ROOTS = ("ZT", "ZF", "ZN", "TN", "ZB", "UB", "LONG", "BASKET")
BASKETS = {"LONG": ("ZB", "UB"), "BASKET": ("ZN", "TN", "ZB", "UB")}
CLOCK_MARK = {
    "settle": ("c1500", "c1500"),
    "ny": ("c0730", "c1500"),
    "through": ("c1500", "c1500"),
    "overnight_mon": ("c1500", "c1500"),
    "ny_through": ("c0730", "c1500"),
    "morning": ("c0730", "c1200"),
}


def plain_t(x: np.ndarray) -> float:
    """Plain t of the mean (events are months apart). NaN under 2 observations."""
    v = np.asarray(x, dtype=float)
    v = v[np.isfinite(v)]
    n = len(v)
    if n < 2:
        return math.nan
    sd = float(v.std(ddof=1))
    return float(v.mean() / (sd / math.sqrt(n))) if sd > 0 else math.nan


def one_sided_p(t: float, n: int) -> float:
    """Upper-tail Student p for H0 mean <= 0. Missing samples return 1."""
    if n < 2 or not math.isfinite(t):
        return 1.0
    return float(1.0 - stats.t.cdf(t, n - 1))


def two_sided_p(t: float, dof: float) -> float:
    """Two-sided Student p. Missing samples return 1."""
    if dof < 1 or not math.isfinite(t):
        return 1.0
    return float(2.0 * (1.0 - stats.t.cdf(abs(t), dof)))


def holm(pvals: list[float]) -> list[float]:
    """Holm step-down adjusted p-values, in the input order."""
    m = len(pvals)
    order = np.argsort(np.asarray(pvals, dtype=float))
    adj = np.empty(m)
    run = 0.0
    for rank, i in enumerate(order):
        run = max(run, min(1.0, (m - rank) * float(pvals[int(i)])))
        adj[int(i)] = run
    return [float(x) for x in adj]


def deflated_sharpe(sr: float, n: int, trials: int, skew: float, kurt: float, var: float) -> float:
    """Bailey and Lopez de Prado (2014) deflated Sharpe, per-observation Sharpe."""
    if trials < 2 or n < 2 or not math.isfinite(sr) or not math.isfinite(var) or var < 0:
        return math.nan
    emc = 0.5772156649
    sr0 = math.sqrt(var) * (
        (1 - emc) * stats.norm.ppf(1 - 1 / trials) + emc * stats.norm.ppf(1 - 1 / (trials * math.e))
    )
    den = math.sqrt(max(1 - skew * sr + (kurt - 1) / 4 * sr**2, 1e-12))
    return float(stats.norm.cdf((sr - sr0) * math.sqrt(n - 1) / den))


def window_of(estimates: dt.date) -> str | None:
    """Development or validation by the TRA date. Holdout and pre-sample are None."""
    if DEV_START <= estimates <= DEV_END:
        return "development"
    if DEV_END < estimates <= VAL_END:
        return "validation"
    return None


def prev_trading(days: list[dt.date], day: dt.date) -> dt.date | None:
    """Last regular trading day strictly before ``day`` (``day`` need not be a session)."""
    i = int(np.searchsorted(np.array(days, dtype="datetime64[D]"), np.datetime64(day), side="left"))
    return days[i - 1] if i > 0 else None


def in_debt(day: dt.date) -> bool:
    """True when ``day`` falls in a declared statutory debt-limit episode."""
    return any(a <= day <= b for a, b in DEBT)


def first_notice(sym: str, root: str, ref: dt.date) -> dt.date:
    """Last weekday of the month before the contract month (SEAS-1 rule)."""
    code = MONTH_CODE[sym[len(root)]]
    year = ref.year + ((int(sym[len(root) + 1 :][-1]) - ref.year % 10) % 10)
    month = code - 1
    return (pd.Timestamp(year=year, month=month, day=1) + pd.offsets.BMonthEnd(0)).date()


def json_ready(obj: object) -> object:
    """Replace dates and non-finite floats so ``results.json`` is strict JSON."""
    if isinstance(obj, dict):
        return {str(k): json_ready(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [json_ready(v) for v in obj]
    out: object = obj
    if isinstance(obj, dt.datetime):
        out = obj.date().isoformat()
    elif isinstance(obj, dt.date):
        out = obj.isoformat()
    elif isinstance(obj, np.integer):
        out = int(obj)
    elif isinstance(obj, (np.floating, float)):
        x = float(obj)
        out = x if math.isfinite(x) else None
    elif isinstance(obj, np.bool_):
        out = bool(obj)
    return out


def trading_days() -> list[dt.date]:
    """Weekdays whose ZN front contract has a bar starting at 14:59 New York.

    The extract's session file has no regular-day flag. A 14:59 bar is the pre-registered
    15:00 mark (close of the last minute that starts before 15:00) and matches SEAS-1's rule.
    """
    bars = pd.read_parquet(
        ref1.study_dir() / "bars_1m" / "root=ZN" / "part.parquet",
        columns=["ts", "session_date", "instrument_id", "is_front"],
    )
    bars = bars[bars["is_front"]]
    ny = pd.to_datetime(bars["ts"], utc=True).dt.tz_convert(NY)
    own = ny.dt.date == pd.to_datetime(bars["session_date"]).dt.date
    mod = ny.dt.hour * 60 + ny.dt.minute
    hit = bars.loc[own & (mod == MOD["c1500"]), "session_date"]
    days = sorted({d for d in pd.to_datetime(hit).dt.date if d.weekday() < 5})
    return days


def month_ends(days: list[dt.date], n_last: int) -> set[dt.date]:
    """The last ``n_last`` regular trading days of each calendar month."""
    buckets: dict[tuple[int, int], list[dt.date]] = {}
    for day in days:
        buckets.setdefault((day.year, day.month), []).append(day)
    out: set[dt.date] = set()
    for group in buckets.values():
        out.update(group[-n_last:])
    return out


def fomc_statements() -> set[dt.date]:
    """Scheduled FOMC statement dates (minutes are not a statement)."""
    raw = pd.read_csv(CONFIG_DIR / "calendars" / "fomc_dates.csv")
    raw = raw[raw["kind"] == "statement"]
    return set(pd.to_datetime(raw["date"]).dt.date)


def _coupon_sign(calendar: pd.DataFrame) -> dict[dt.date, int]:
    """Sign of the change in nominal coupon issuance between the two prior refunding quarters.

    Amounts are the offering sizes of nominal notes and bonds auctioned after the previous
    statement and before this TRA. Both windows are public before the pre-TRA day.
    """
    auctions = pd.read_csv(
        CONFIG_DIR / "calendars" / "treasury_auctions_notes_bonds.csv",
        usecols=[
            "auction_date",
            "security_type",
            "inflation_index_security",
            "floating_rate",
            "offering_amt",
        ],
    )
    keep = auctions["security_type"].isin(["Note", "Bond"])
    keep &= auctions["inflation_index_security"].eq("No") & auctions["floating_rate"].eq("No")
    auctions = auctions.loc[keep].copy()
    auctions["auction_date"] = pd.to_datetime(auctions["auction_date"]).dt.date
    auctions["amt"] = pd.to_numeric(auctions["offering_amt"], errors="coerce")
    dates = list(zip(calendar["estimates"], calendar["statement"], strict=True))
    sizes: list[float] = []
    for i in range(len(dates)):
        if i == 0:
            sizes.append(math.nan)
            continue
        start, end = dates[i - 1][1], dates[i][0]
        m = (auctions["auction_date"] > start) & (auctions["auction_date"] < end)
        sizes.append(float(auctions.loc[m, "amt"].sum()))
    sign: dict[dt.date, int] = {}
    for i, (est, _stmt) in enumerate(dates):
        if i < 2 or not math.isfinite(sizes[i]) or not math.isfinite(sizes[i - 1]):
            continue
        if sizes[i] > sizes[i - 1]:
            sign[est] = 1
        elif sizes[i] < sizes[i - 1]:
            sign[est] = -1
        else:
            sign[est] = 0
    return sign


def load_rolls() -> dict[str, pd.DataFrame]:
    """Front and second contract by session, one row per root and day."""
    rolls = pd.read_parquet(ref1.study_dir() / "rolls.parquet")
    rolls["session_date"] = pd.to_datetime(rolls["session_date"]).dt.date
    out: dict[str, pd.DataFrame] = {}
    for root, group in rolls.groupby("root"):
        out[str(root)] = group.drop_duplicates("session_date").set_index("session_date")
    return out


def load_ticks() -> dict[int, list[tuple[dt.date, dt.date, float]]]:
    """Dated minimum price increments keyed by instrument id."""
    inst = pd.read_parquet(
        ref1.study_dir() / "instruments.parquet",
        columns=["instrument_id", "first_seen", "last_seen", "min_price_increment"],
    )
    inst["first_seen"] = pd.to_datetime(inst["first_seen"]).dt.date
    inst["last_seen"] = pd.to_datetime(inst["last_seen"]).dt.date
    out: dict[int, list[tuple[dt.date, dt.date, float]]] = {}
    for iid, group in inst.groupby("instrument_id"):
        rows = [
            (a, b, float(tk))
            for a, b, tk in zip(
                group["first_seen"], group["last_seen"], group["min_price_increment"], strict=True
            )
        ]
        out[int(iid)] = sorted(rows, key=lambda x: x[0])
    return out


def tick_on(
    ticks: dict[int, list[tuple[dt.date, dt.date, float]]], iid: int, day: dt.date
) -> float:
    """Tick valid on ``day`` for this instrument. NaN when the table has no covering row."""
    for start, end, tick in reversed(ticks.get(iid, [])):
        if start <= day <= end and tick > 0:
            return tick
    return math.nan


def load_marks(root: str) -> dict[tuple[dt.date, int, str], tuple[float, float]]:
    """Open and close of the six clock minutes, keyed by session, instrument and clock name.

    Only own-date bars (New York calendar date equals the CME session date) enter the map.
    A 15:00 decision therefore sees the 14:59 close and not the 15:00 bar.
    """
    bars = pd.read_parquet(
        ref1.study_dir() / "bars_1m" / f"root={root}" / "part.parquet",
        columns=["ts", "session_date", "instrument_id", "open", "close"],
    )
    ny = pd.to_datetime(bars["ts"], utc=True).dt.tz_convert(NY)
    mod = ny.dt.hour * 60 + ny.dt.minute
    own = ny.dt.date.to_numpy() == pd.to_datetime(bars["session_date"]).dt.date.to_numpy()
    wanted = set(MOD.values())
    keep = own & mod.isin(wanted).to_numpy()
    sub = bars.loc[keep, ["session_date", "instrument_id", "open", "close"]].copy()
    sub["mod"] = mod.loc[keep].to_numpy()
    sub["session_date"] = pd.to_datetime(sub["session_date"]).dt.date
    sub = sub.drop_duplicates(["session_date", "instrument_id", "mod"], keep="last")
    name = {minute: label for label, minute in MOD.items()}
    out: dict[tuple[dt.date, int, str], tuple[float, float]] = {}
    for day, iid, opn, cls, minute in zip(
        sub["session_date"],
        sub["instrument_id"],
        sub["open"],
        sub["close"],
        sub["mod"],
        strict=True,
    ):
        out[(day, int(iid), name[int(minute)])] = (float(opn), float(cls))
    return out


def pick_contract(
    root: str, day: dt.date, rolls: dict[str, pd.DataFrame]
) -> tuple[int, str] | None:
    """Front contract, or the second once the front's first-notice day has arrived (SEAS-1)."""
    table = rolls.get(root)
    if table is None or day not in table.index:
        return None
    rec = table.loc[day]
    symbol = str(rec["front_symbol"])
    iid = rec["front_id"]
    month = symbol[len(root)] if len(symbol) > len(root) else ""
    if month in MONTH_CODE and first_notice(symbol, root, day) <= day:
        iid = rec["second_id"]
        symbol = str(rec["second_symbol"])
    if pd.isna(iid):
        return None
    return int(iid), symbol


def _mark(
    marks: dict[tuple[dt.date, int, str], tuple[float, float]], day: dt.date, iid: int, kind: str
) -> float:
    """Close of a 'c' clock minute, or open of an 'o' clock minute."""
    pair = marks.get((day, iid, kind))
    if pair is None:
        return math.nan
    return pair[1] if kind.startswith("c") else pair[0]


def clock_span(row: pd.Series, clock: str) -> tuple[dt.date, dt.date] | None:
    """Entry and exit sessions for one clock. Intraday clocks stay on D."""
    entry = row["entry_settle"] if clock in ("settle", "through") else row["d_date"]
    exit_ = row["d_date"] if clock in ("settle", "ny", "morning") else row["tra_exit"]
    if entry is None or exit_ is None or pd.isna(entry) or pd.isna(exit_):
        return None
    entry_d, exit_d = entry, exit_
    if clock in ("ny", "morning"):
        return (entry_d, exit_d) if entry_d == exit_d else None
    return (entry_d, exit_d) if entry_d < exit_d else None


def leg_return(
    root: str,
    entry: dt.date,
    exit_: dt.date,
    entry_kind: str,
    exit_kind: str,
    rolls: dict[str, pd.DataFrame],
    marks: dict[str, dict[tuple[dt.date, int, str], tuple[float, float]]],
    ticks: dict[int, list[tuple[dt.date, dt.date, float]]],
) -> tuple[float, float, int]:
    """Gross yield bp of a long, and the one-tick-plus-USD-2.50 stress in yield bp.

    The third value is 1 when the tick fell back to the root default. Prices are not returned.
    """
    if root == "TN" and (entry < TN_FROM or exit_ < TN_FROM):
        return math.nan, math.nan, 0
    picked = pick_contract(root, exit_, rolls)
    if picked is None:
        return math.nan, math.nan, 0
    iid, _symbol = picked
    p_entry = _mark(marks[root], entry, iid, entry_kind)
    p_exit = _mark(marks[root], exit_, iid, exit_kind)
    if not (p_entry > 0 and p_exit > 0):
        return math.nan, math.nan, 0
    gross = 1e4 * (p_exit / p_entry - 1.0) / DURATION[root]
    tick = tick_on(ticks, iid, entry)
    fallback = 0
    if not tick > 0:
        tick = TICK_FALLBACK[root]
        fallback = 1
    fee = 1e4 * 2.5 / (p_entry / 100.0 * FACE[root])
    stress = (1e4 * tick / p_entry + fee) / DURATION[root]
    return float(gross), float(stress), fallback


def build_events(days: list[dt.date]) -> pd.DataFrame:
    """One row per TRA in development or validation, with the clocks the study needs.

    D is the last regular trading day before ``estimates_date``. The settlement entry is the
    last regular trading day before D. ``tra_exit`` is the TRA date when that Monday is itself
    a regular trading day, else missing (no 15:00 mark).
    """
    calendar = pd.read_csv(CONFIG_DIR / "calendars" / "treasury_refunding.csv")
    calendar["estimates"] = pd.to_datetime(calendar["estimates_date"]).dt.date
    calendar["statement"] = pd.to_datetime(calendar["statement_date"]).dt.date
    calendar = calendar.sort_values("estimates")
    signs = _coupon_sign(calendar)
    statements = fomc_statements()
    last3, last5 = month_ends(days, 3), month_ends(days, 5)
    index = {day: i for i, day in enumerate(days)}
    rows: list[dict[str, object]] = []
    for est, year, quarter in zip(
        calendar["estimates"], calendar["year"], calendar["quarter"], strict=True
    ):
        window = window_of(est)
        if window is None:
            continue
        pre = prev_trading(days, est)
        if pre is None:
            continue
        entry = prev_trading(days, pre)
        if entry is None:
            continue
        i = index[pre]
        prior = days[max(0, i - 5) : i]
        rows.append(
            {
                "estimates": est,
                "year": int(year),
                "quarter": int(quarter),
                "window": window,
                "d_date": pre,
                "entry_settle": entry,
                "tra_exit": est if est in index else None,
                "month_end": pre in last3,
                "month_end5": pre in last5,
                "coupon_sign": signs.get(est, 0),
                "debt": in_debt(pre),
                "fomc_prior5": any(day in statements for day in prior),
            }
        )
    return pd.DataFrame(rows)


def attach_returns(
    events: pd.DataFrame,
    rolls: dict[str, pd.DataFrame],
    marks: dict[str, dict[tuple[dt.date, int, str], tuple[float, float]]],
    ticks: dict[int, list[tuple[dt.date, dt.date, float]]],
) -> tuple[pd.DataFrame, int]:
    """Gross yield bp and stress cost bp for every root and clock. No prices kept."""
    frame = events.copy()
    fallbacks = 0
    clocks = (*EXPL_CLOCKS, "settle_open")
    for root in ROOTS:
        for clock in clocks:
            base = "settle" if clock == "settle_open" else clock
            kinds = ("o1500", "o1500") if clock == "settle_open" else CLOCK_MARK[clock]
            gross_l: list[float] = []
            stress_l: list[float] = []
            for _, row in frame.iterrows():
                span = clock_span(row, base)
                if span is None:
                    gross_l.append(math.nan)
                    stress_l.append(math.nan)
                    continue
                gross, stress, flag = leg_return(
                    root, span[0], span[1], kinds[0], kinds[1], rolls, marks, ticks
                )
                gross_l.append(gross)
                stress_l.append(stress)
                fallbacks += flag
            frame[f"g_{root}_{clock}"] = gross_l
            frame[f"s_{root}_{clock}"] = stress_l
    return frame, fallbacks


def round_trip_bp(models: dict[str, desk_cost.DeskCost], name: str, k: float) -> float:
    """Desk round trip in yield bp at total DV01 ``k`` (basket: equal split). Not for output."""
    if name in BASKETS:
        legs = BASKETS[name]
        each = k / len(legs)
        return float(np.mean([models[leg].round_trip_bp(each) for leg in legs]))
    return float(models[name].round_trip_bp(k))


def leg_arrays(frame: pd.DataFrame, name: str, clock: str) -> tuple[np.ndarray, np.ndarray]:
    """Gross yield bp and stress cost bp, aligned to ``frame``. Baskets average finite legs only when all exist."""
    if name in BASKETS:
        legs = BASKETS[name]
        gross = np.vstack([frame[f"g_{leg}_{clock}"].to_numpy(dtype=float) for leg in legs])
        stress = np.vstack([frame[f"s_{leg}_{clock}"].to_numpy(dtype=float) for leg in legs])
        return gross.mean(axis=0), stress.mean(axis=0)
    return (
        frame[f"g_{name}_{clock}"].to_numpy(dtype=float),
        frame[f"s_{name}_{clock}"].to_numpy(dtype=float),
    )


def core_stats(net: np.ndarray, k: float) -> dict[str, object]:
    """Headline statistics of one net yield-bp sample. ``k`` is total DV01 in USD thousands."""
    v = np.asarray(net, dtype=float)
    v = v[np.isfinite(v)]
    n = int(v.size)
    if n == 0:
        return {
            "n": 0,
            "mean_net_bp": math.nan,
            "t": math.nan,
            "mean_net_usd": math.nan,
            "p_one_sided": 1.0,
            "sharpe_per_event": math.nan,
            "sharpe_annual": math.nan,
        }
    mean = float(v.mean())
    sd = float(v.std(ddof=1)) if n > 1 else math.nan
    t = plain_t(v)
    imax = int(np.argmax(v))
    without = np.delete(v, imax)
    per = (mean / sd) if sd > 0 else math.nan
    return {
        "n": n,
        "mean_net_bp": mean,
        "mean_net_usd": mean * 1000.0 * k,
        "t": t,
        "p_one_sided": one_sided_p(t, n),
        "hit_rate": float(np.mean(v > 0)),
        "median_bp": float(np.median(v)),
        "largest_bp": float(v[imax]),
        "mean_without_largest_bp": float(without.mean()) if n > 1 else math.nan,
        "t_without_largest": plain_t(without),
        "smallest_bp": float(np.min(v)),
        "sharpe_per_event": per,
        "sharpe_annual": per * math.sqrt(PER_YEAR) if math.isfinite(per) else math.nan,
    }


def window_stats(
    frame: pd.DataFrame,
    name: str,
    clock: str,
    models: dict[str, desk_cost.DeskCost],
    k: float,
    mask: np.ndarray,
) -> dict[str, object]:
    """Desk-cost and stress statistics on one mask (one window, one filter)."""
    g, s = leg_arrays(frame, name, clock)
    net = g - round_trip_bp(models, name, k)
    use = mask & np.isfinite(net) & np.isfinite(s)
    out = core_stats(net[use], k)
    if int(use.sum()) > 0:
        stress_net = (g - s)[use]
        out["mean_gross_bp"] = float(np.mean(g[use]))
        out["mean_stress_net_bp"] = float(np.mean(stress_net))
        out["t_stress"] = plain_t(stress_net)
        out["mean_stress_net_usd"] = float(np.mean(stress_net)) * 1000.0 * k
        out["hit_rate_stress"] = float(np.mean(stress_net > 0))
    return out


def filter_mask(frame: pd.DataFrame, name: str) -> np.ndarray:
    """Boolean mask for a pre-declared conditioner. Cuts use only columns known before the trade."""
    n = len(frame)
    me = frame["month_end"].to_numpy(dtype=bool)
    sign = frame["coupon_sign"].to_numpy(dtype=int)
    debt = frame["debt"].to_numpy(dtype=bool)
    fomc = frame["fomc_prior5"].to_numpy(dtype=bool)
    masks = {
        "all": np.ones(n, dtype=bool),
        "ex_me": ~me,
        "only_me": me,
        "coupon_up": sign == 1,
        "coupon_down": sign == -1,
        "debt": debt,
        "no_debt": ~debt,
        "fomc": fomc,
        "no_fomc": ~fomc,
    }
    if name not in masks:
        msg = f"unknown filter {name}"
        raise KeyError(msg)
    return masks[name]


def variant_specs() -> list[dict[str, object]]:
    """Every strategy cell, family first. Duplicate names are removed by the caller."""
    specs: list[dict[str, object]] = []

    def add(root: str, clock: str, filt: str, k: float, family: bool) -> None:
        specs.append(
            {
                "name": f"{root}|{clock}|{filt}|k{k:g}",
                "root": root,
                "clock": clock,
                "filter": filt,
                "size_k": k,
                "family": family,
            }
        )

    for root in FAMILY_ROOTS:
        for clock in FAMILY_CLOCKS:
            for filt, family_filt in (("all", "kept"), ("ex_me", "excluded")):
                specs.append(
                    {
                        "name": f"{root}|{clock}|{filt}|k{SIZE_K:g}",
                        "family_name": f"{root}|{clock}|{family_filt}",
                        "root": root,
                        "clock": clock,
                        "filter": filt,
                        "size_k": SIZE_K,
                        "family": True,
                    }
                )
    for root in EXPL_ROOTS:
        for clock in EXPL_CLOCKS:
            for filt in ("all", "ex_me"):
                add(root, clock, filt, SIZE_K, False)
    for root in ("ZB", "UB", "LONG"):
        for clock in ("settle", "ny", "through", "overnight_mon", "ny_through"):
            for filt in (
                "only_me",
                "coupon_up",
                "coupon_down",
                "debt",
                "no_debt",
                "fomc",
                "no_fomc",
            ):
                add(root, clock, filt, SIZE_K, False)
    for k in (1.0, 1.5, 6.0):
        add("ZB", "settle", "all", k, False)
    return specs


def deduped_specs() -> list[dict[str, object]]:
    """Family cells win when an exploratory spec repeats the same name."""
    seen: dict[str, dict[str, object]] = {}
    for spec in variant_specs():
        seen.setdefault(str(spec["name"]), spec)
    return list(seen.values())


def evaluate(frame: pd.DataFrame, models: dict[str, desk_cost.DeskCost]) -> list[dict[str, object]]:
    """Development and validation statistics for every spec. Selection does not read validation."""
    out: list[dict[str, object]] = []
    for spec in deduped_specs():
        root, clock, filt = str(spec["root"]), str(spec["clock"]), str(spec["filter"])
        k = float(spec["size_k"])
        base = filter_mask(frame, filt)
        windows: dict[str, object] = {}
        for window in ("development", "validation"):
            mask = base & frame["window"].eq(window).to_numpy()
            windows[window] = window_stats(frame, root, clock, models, k, mask)
        out.append(
            {**spec, "development": windows["development"], "validation": windows["validation"]}
        )
    return out


def net_vector(
    frame: pd.DataFrame,
    name: str,
    clock: str,
    models: dict[str, desk_cost.DeskCost],
    k: float,
    mask: np.ndarray,
) -> tuple[pd.DataFrame, np.ndarray]:
    """Rows passing ``mask`` with a finite desk-cost net, and that net."""
    g, stress = leg_arrays(frame, name, clock)
    net = g - round_trip_bp(models, name, k)
    use = mask & np.isfinite(net) & np.isfinite(stress)
    sub = frame.iloc[np.flatnonzero(use)].copy()
    return sub, net[use], (g - stress)[use]


def event_table(
    sub: pd.DataFrame, net: np.ndarray, stress_net: np.ndarray, k: float
) -> list[dict[str, object]]:
    """One row per event: dates, desk-cost net and stress net. No prices."""
    rows: list[dict[str, object]] = []
    for rec, value, stress_value in zip(sub.itertuples(index=False), net, stress_net, strict=True):
        rows.append(
            {
                "estimates_date": rec.estimates,
                "d_date": rec.d_date,
                "year": int(rec.year),
                "month_end": bool(rec.month_end),
                "month_end5": bool(rec.month_end5),
                "net_bp": float(value),
                "net_usd": float(value) * 1000.0 * k,
                "stress_net_bp": float(stress_value),
            }
        )
    return rows


def by_year(sub: pd.DataFrame, net: np.ndarray, k: float) -> list[dict[str, object]]:
    """Mean desk-cost net by calendar year of the TRA."""
    rows: list[dict[str, object]] = []
    years = sub["year"].to_numpy(dtype=int)
    for year in sorted(set(years.tolist())):
        part = net[years == year]
        rows.append(
            {
                "year": int(year),
                "n": int(part.size),
                "mean_net_bp": float(np.mean(part)),
                "mean_net_usd": float(np.mean(part)) * 1000.0 * k,
                "t": plain_t(part),
            }
        )
    return rows


def build_placebo(days: list[dt.date], events: pd.DataFrame) -> pd.DataFrame:
    """H1-shaped trades on the trading day before every other Monday in each TRA's month."""
    dayset = set(days)
    real = set(events["d_date"].tolist())
    last3, last5 = month_ends(days, 3), month_ends(days, 5)
    rows: list[dict[str, object]] = []
    seen: set[tuple[str, dt.date]] = set()
    for rec in events.itertuples(index=False):
        cursor = dt.date(rec.estimates.year, rec.estimates.month, 1)
        while cursor.month == rec.estimates.month:
            if cursor.weekday() == 0 and cursor != rec.estimates:
                pre = prev_trading(days, cursor)
                entry = prev_trading(days, pre) if pre is not None else None
                key = (str(rec.window), pre) if pre is not None else None
                if pre is not None and entry is not None and pre not in real and key not in seen:
                    seen.add(key)
                    rows.append(
                        {
                            "estimates": cursor,
                            "year": cursor.year,
                            "quarter": int(rec.quarter),
                            "window": rec.window,
                            "d_date": pre,
                            "entry_settle": entry,
                            "tra_exit": cursor if cursor in dayset else None,
                            "month_end": pre in last3,
                            "month_end5": pre in last5,
                            "coupon_sign": 0,
                            "debt": in_debt(pre),
                            "fomc_prior5": False,
                        }
                    )
            cursor += dt.timedelta(days=1)
    return pd.DataFrame(rows)


def welch(a: np.ndarray, b: np.ndarray) -> tuple[float, float, float]:
    """Welch t, degrees of freedom and two-sided p for the difference of means (a minus b)."""
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    a, b = a[np.isfinite(a)], b[np.isfinite(b)]
    na, nb = int(a.size), int(b.size)
    if na < 2 or nb < 2:
        return math.nan, math.nan, 1.0
    va, vb = float(a.var(ddof=1)), float(b.var(ddof=1))
    se2 = va / na + vb / nb
    if se2 <= 0:
        return math.nan, math.nan, 1.0
    tstat = (float(a.mean()) - float(b.mean())) / math.sqrt(se2)
    dof = se2**2 / ((va / na) ** 2 / (na - 1) + (vb / nb) ** 2 / (nb - 1))
    return float(tstat), float(dof), two_sided_p(tstat, dof)


def paired_t(a: np.ndarray, b: np.ndarray) -> tuple[float, float, int]:
    """Paired t of a minus b on rows where both are finite."""
    use = np.isfinite(a) & np.isfinite(b)
    diff = a[use] - b[use]
    tstat = plain_t(diff)
    return tstat, two_sided_p(tstat, int(diff.size) - 1), int(diff.size)


def bootstrap_ci(net: np.ndarray, rng: np.random.Generator) -> dict[str, float]:
    """Percentile interval of the mean, 10,000 resamples, fixed generator."""
    v = np.asarray(net, dtype=float)
    v = v[np.isfinite(v)]
    if v.size < 2:
        return {"boot_lo_bp": math.nan, "boot_hi_bp": math.nan}
    draws = rng.choice(v, size=(BOOT_N, int(v.size)), replace=True)
    lo, hi = np.quantile(draws.mean(axis=1), [0.025, 0.975])
    return {"boot_lo_bp": float(lo), "boot_hi_bp": float(hi)}


def headline(
    frame: pd.DataFrame,
    name: str,
    clock: str,
    models: dict[str, desk_cost.DeskCost],
    k: float,
    filt: str,
    rng: np.random.Generator,
) -> dict[str, object]:
    """Full per-window record: stats, bootstrap, by year, every event."""
    base = filter_mask(frame, filt)
    out: dict[str, object] = {}
    for window in ("development", "validation"):
        mask = base & frame["window"].eq(window).to_numpy()
        block = window_stats(frame, name, clock, models, k, mask)
        sub, net, stress_net = net_vector(frame, name, clock, models, k, mask)
        block["events"] = event_table(sub, net, stress_net, k)
        block["by_year"] = by_year(sub, net, k)
        block.update(bootstrap_ci(net, rng))
        if name in DURATION and int(block["n"]) > 0:
            g, _s = leg_arrays(frame, name, clock)
            use = mask & np.isfinite(g)
            block["mean_gross_price_pbps"] = float(np.mean(g[use]) * DURATION[name])
        out[window] = block
    return out


def from_events(
    events: list[dict[str, object]], k: float, key: str | None = None, flag: bool | None = None
) -> dict[str, object]:
    """Statistics of an event list, optionally restricted to one boolean flag."""
    chosen = events if key is None else [e for e in events if bool(e[key]) is flag]
    nets = np.array([float(e["net_bp"]) for e in chosen], dtype=float)
    block = core_stats(nets, k)
    if chosen:
        stress = np.array([float(e["stress_net_bp"]) for e in chosen], dtype=float)
        block["mean_stress_net_bp"] = float(np.mean(stress))
        block["t_stress"] = plain_t(stress)
        block["mean_stress_net_usd"] = float(np.mean(stress)) * 1000.0 * k
    return block


KEEP_KEYS = (
    "n",
    "mean_net_bp",
    "mean_net_usd",
    "t",
    "p_one_sided",
    "hit_rate",
    "median_bp",
    "largest_bp",
    "mean_without_largest_bp",
    "t_without_largest",
    "smallest_bp",
    "sharpe_per_event",
    "sharpe_annual",
    "mean_gross_bp",
    "mean_stress_net_bp",
    "t_stress",
    "mean_stress_net_usd",
    "hit_rate_stress",
)


def slim_variant(spec: dict[str, object], holm_p: float | None) -> dict[str, object]:
    """Drop nothing statistical, but keep the variant record compact."""

    def side(block: object) -> dict[str, object]:
        data = block if isinstance(block, dict) else {}
        return {key: data.get(key) for key in KEEP_KEYS}

    return {
        "name": spec["name"],
        "family": spec["family"],
        "family_name": spec.get("family_name"),
        "root": spec["root"],
        "clock": spec["clock"],
        "filter": spec["filter"],
        "size_k": spec["size_k"],
        "holm_p": holm_p,
        "development": side(spec["development"]),
        "validation": side(spec["validation"]),
    }


def _nets(frame: pd.DataFrame, clock: str, models: dict[str, desk_cost.DeskCost]) -> np.ndarray:
    gross, _stress = leg_arrays(frame, "ZB", clock)
    return gross - round_trip_bp(models, "ZB", SIZE_K)


def _as_events(block: object) -> list[dict[str, object]]:
    """The event list stored on a headline window."""
    if not isinstance(block, dict):
        msg = "headline window is not a dict"
        raise TypeError(msg)
    events = block["events"]
    if not isinstance(events, list):
        msg = "events is not a list"
        raise TypeError(msg)
    return events


def _flag_nets(events: list[dict[str, object]], key: str, flag: bool) -> np.ndarray:
    """Desk-cost nets of events whose boolean ``key`` equals ``flag``."""
    return np.array([float(e["net_bp"]) for e in events if bool(e[key]) is flag], dtype=float)


def contrast_rows(
    frame: pd.DataFrame,
    models: dict[str, desk_cost.DeskCost],
    h1: dict[str, object],
    placebo_h: dict[str, object],
) -> list[dict[str, object]]:
    """Two-sided contrasts on development. Holm is applied by the caller."""
    dev = frame["window"].eq("development").to_numpy()
    settle, ny = _nets(frame, "settle", models), _nets(frame, "ny", models)
    through, opened = _nets(frame, "through", models), _nets(frame, "settle_open", models)
    ev = _as_events(h1["development"])
    pev = _as_events(placebo_h["development"])
    h1_dev = np.array([float(e["net_bp"]) for e in ev], dtype=float)
    p_dev = np.array([float(e["net_bp"]) for e in pev], dtype=float)
    rows: list[dict[str, object]] = []
    specs = [
        ("h1_minus_placebo", *welch(h1_dev, p_dev)),
        (
            "month_end_minus_rest",
            *welch(_flag_nets(ev, "month_end", True), _flag_nets(ev, "month_end", False)),
        ),
        (
            "last5_minus_rest",
            *welch(_flag_nets(ev, "month_end5", True), _flag_nets(ev, "month_end5", False)),
        ),
    ]
    for name, tstat, dof, pval in specs:
        rows.append({"name": name, "t": tstat, "dof": dof, "p_two_sided": pval, "n": None})
    paired = (
        ("settle_minus_ny", settle, ny),
        ("through_minus_settle", through, settle),
        ("mark_minus_open", settle, opened),
    )
    for name, left, right in paired:
        tstat, pval, n = paired_t(left[dev], right[dev])
        rows.append({"name": name, "t": tstat, "dof": n - 1, "p_two_sided": pval, "n": n})
    return rows


def _dev(spec: dict[str, object]) -> dict[str, object]:
    """The development block of a variant."""
    dev = spec["development"]
    if not isinstance(dev, dict):
        msg = "development block missing"
        raise TypeError(msg)
    return dev


def _choose(variants: list[dict[str, object]]) -> dict[str, object]:
    """Max development t, then mean, then name. Validation is not an input."""
    pool: list[dict[str, object]] = []
    for spec in variants:
        dev = _dev(spec)
        tstat, n = float(dev["t"]), int(dev["n"])
        if float(spec["size_k"]) == SIZE_K and n >= MIN_N_SELECT and math.isfinite(tstat):
            pool.append(spec)
    if not pool:
        msg = "no eligible exploratory variant"
        raise RuntimeError(msg)
    return max(
        pool,
        key=lambda spec: (
            float(_dev(spec)["t"]),
            float(_dev(spec)["mean_net_bp"]),
            str(spec["name"]),
        ),
    )


def _split(events: list[dict[str, object]]) -> dict[str, object]:
    """Month-end (last three sessions) and the paper's last-five split of one event list."""
    return {
        "month_end": from_events(events, SIZE_K, "month_end", True),
        "rest": from_events(events, SIZE_K, "month_end", False),
        "last5": from_events(events, SIZE_K, "month_end5", True),
        "not_last5": from_events(events, SIZE_K, "month_end5", False),
    }


def _kill(h1: dict[str, object]) -> dict[str, object]:
    """Pre-registered kill rules at the desk cost, plus the month-end absorption test."""
    dev = _as_events(h1["development"])
    dev_block, val_block = h1["development"], h1["validation"]
    if not isinstance(dev_block, dict) or not isinstance(val_block, dict):
        msg = "H1 headline missing"
        raise TypeError(msg)
    rest_mean = float(from_events(dev, SIZE_K, "month_end", False)["mean_net_bp"])
    me_mean = float(from_events(dev, SIZE_K, "month_end", True)["mean_net_bp"])
    dev_ok = float(dev_block["mean_net_bp"]) > 0 and float(dev_block["t"]) >= 1.5
    val_ok = float(val_block["mean_net_bp"]) > 0
    absorbed = rest_mean <= 0 < me_mean
    if not dev_ok:
        decision, why = "reject", "Development mean is non-positive or t is below 1.5."
    elif not val_ok:
        decision, why = "reject", "Validation mean is non-positive."
    else:
        decision, why = "eligible_for_holdout", "Development and validation means are positive."
    if absorbed:
        why = why + " On development the positive mean sits in the month-end days."
    return {
        "decision": decision,
        "reason": why,
        "development_passes": dev_ok,
        "validation_passes": val_ok,
        "month_end_absorbs_development": absorbed,
        "reported_as": "EOM-1" if absorbed else "REF-1",
    }


def _win(block: dict[str, object], window: str) -> dict[str, object]:
    """One window of a headline."""
    found = block[window]
    if not isinstance(found, dict):
        msg = f"{window} block missing"
        raise TypeError(msg)
    return found


def _finite_sharpes(variants: list[dict[str, object]]) -> np.ndarray:
    """Development per-event Sharpes that exist. The trial count is still len(variants)."""
    out: list[float] = []
    for spec in variants:
        value = _dev(spec).get("sharpe_per_event", math.nan)
        if isinstance(value, (int, float)) and math.isfinite(float(value)):
            out.append(float(value))
    return np.array(out, dtype=float)


def build_payload(
    frame: pd.DataFrame,
    placebo: pd.DataFrame,
    models: dict[str, desk_cost.DeskCost],
    days: list[dt.date],
    fallbacks: int,
) -> dict[str, object]:
    """Assemble the delivered results. The best cell is chosen on development t only."""
    variants = evaluate(frame, models)
    family = [spec for spec in variants if spec["family"]]
    if len(family) != 30:
        msg = f"expected 30 family cells, found {len(family)}"
        raise RuntimeError(msg)
    for spec, p_value in zip(
        family, holm([float(_dev(s)["p_one_sided"]) for s in family]), strict=True
    ):
        spec["holm_p"] = p_value
    rng = np.random.default_rng(BOOT_SEED)
    h1 = headline(frame, "ZB", "settle", models, SIZE_K, "all", rng)
    opened = headline(frame, "ZB", "settle_open", models, SIZE_K, "all", rng)
    placebo_h = headline(placebo, "ZB", "settle", models, SIZE_K, "all", rng)
    best = _choose(variants)
    best_h = headline(
        frame, str(best["root"]), str(best["clock"]), models, SIZE_K, str(best["filter"]), rng
    )
    nets = np.array([float(e["net_bp"]) for e in _as_events(best_h["development"])], dtype=float)
    sharpes = _finite_sharpes(variants)
    dsr = deflated_sharpe(
        float(_dev(best)["sharpe_per_event"]),
        int(nets.size),
        len(variants),
        float(stats.skew(nets)),
        float(stats.kurtosis(nets, fisher=False)),
        float(np.var(sharpes, ddof=1)),
    )
    contrasts = contrast_rows(frame, models, h1, placebo_h)
    for row, p_value in zip(
        contrasts, holm([float(c["p_two_sided"]) for c in contrasts]), strict=True
    ):
        row["holm_p"] = p_value
    gross, _stress = leg_arrays(frame, "ZB", "settle")
    i0 = int(np.flatnonzero(np.isfinite(gross))[0])
    usd = models["ZB"].trade_pnl_usd(float(gross[i0]), SIZE_K)
    if abs(usd - (float(gross[i0]) - round_trip_bp(models, "ZB", SIZE_K)) * 1000.0 * SIZE_K) > 1e-4:
        msg = "desk usd identity failed"
        raise RuntimeError(msg)
    if int(_win(h1, "development")["n"]) != 34 or int(_win(h1, "validation")["n"]) != 16:
        msg = "H1 event count does not match the pre-registered windows"
        raise RuntimeError(msg)
    ranked = sorted(
        variants,
        key=lambda spec: float(_dev(spec)["t"]) if math.isfinite(float(_dev(spec)["t"])) else -1e9,
        reverse=True,
    )
    quality = pd.read_csv(ref1.study_dir() / "quality.csv")
    closed = [str(d) for d in frame.loc[frame["tra_exit"].isna(), "estimates"]]
    return {
        "study": "REF-1",
        "researcher": "grok",
        "size_k_dv01": SIZE_K,
        "n_trading_days": len(days),
        "n_variants_evaluated": len(variants),
        "selection_rule": "max development plain t among size 3k variants with n>=12; validation unused",
        "min_n_select": MIN_N_SELECT,
        "kill": _kill(h1),
        "h1": h1,
        "h1_executable_open": opened,
        "month_end_split": {
            "development": _split(_as_events(h1["development"])),
            "validation": _split(_as_events(h1["validation"])),
        },
        "placebo": placebo_h,
        "contrasts": contrasts,
        "family": [slim_variant(spec, float(spec["holm_p"])) for spec in family],
        "exploratory_best": {
            "spec": slim_variant(best, None),
            "detail": best_h,
            "deflated_sharpe": dsr,
        },
        "top_by_development_t": [slim_variant(spec, spec.get("holm_p")) for spec in ranked[:12]],
        "variants": [
            slim_variant(spec, spec.get("holm_p") if spec["family"] else None) for spec in variants
        ],
        "data_problems": {
            "tick_fallbacks": fallbacks,
            "sessions_in_file": len(ref1.sessions()),
            "tra_dates_without_a_1500_session": closed,
            "quality": quality[["date_from", "date_to", "root", "action", "reason"]].to_dict(
                "records"
            ),
            "tn_from": TN_FROM.isoformat(),
            "placebo_n": {
                "development": int(_win(placebo_h, "development")["n"]),
                "validation": int(_win(placebo_h, "validation")["n"]),
            },
        },
    }


def _fmt(value: object, nd: int = 2) -> str:
    """Fixed-point text, or n/a when the value is missing."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return "n/a"
    if not math.isfinite(float(value)):
        return "n/a"
    return f"{float(value):.{nd}f}"


def _headline_line(label: str, block: dict[str, object]) -> str:
    """One window of a headline, in yield bp and USD at USD 3k DV01."""
    usd_year = (
        float(block["mean_net_usd"]) * PER_YEAR
        if isinstance(block["mean_net_usd"], float)
        else math.nan
    )
    return (
        f"- {label}: n={block['n']}, mean net {_fmt(block['mean_net_bp'], 3)} yield bp "
        f"(USD {_fmt(block['mean_net_usd'], 0)} per event; at four events a year, "
        f"USD {_fmt(usd_year, 0)} a year and USD {_fmt(usd_year / 252.0, 0)} per business day), "
        f"t={_fmt(block['t'], 2)}, "
        f"hit rate {_fmt(block.get('hit_rate'), 2)}, median {_fmt(block.get('median_bp'), 3)}, "
        f"largest {_fmt(block.get('largest_bp'), 2)} "
        f"(mean without it {_fmt(block.get('mean_without_largest_bp'), 3)}, "
        f"t {_fmt(block.get('t_without_largest'), 2)}), "
        f"smallest {_fmt(block.get('smallest_bp'), 2)}, "
        f"annual Sharpe {_fmt(block.get('sharpe_annual'), 2)}. "
        f"Bootstrap 95% for the mean [{_fmt(block.get('boot_lo_bp'), 2)}, {_fmt(block.get('boot_hi_bp'), 2)}]. "
        f"Gross mean {_fmt(block.get('mean_gross_bp'), 3)} yield bp "
        f"({_fmt(block.get('mean_gross_price_pbps'), 1)} price bp). "
        f"Stress mean {_fmt(block.get('mean_stress_net_bp'), 3)} yield bp "
        f"(t {_fmt(block.get('t_stress'), 2)}, USD {_fmt(block.get('mean_stress_net_usd'), 0)} per event)."
    )


def _event_md(events: list[dict[str, object]]) -> str:
    """Markdown table of one window's events."""
    lines = [
        "| TRA | pre-TRA day D | net yield bp | net USD | month-end |",
        "|---|---|---:|---:|---|",
    ]
    for event in events:
        flag = "yes" if event["month_end"] else "no"
        lines.append(
            f"| {event['estimates_date']} | {event['d_date']} | {_fmt(event['net_bp'], 2)} | "
            f"{_fmt(event['net_usd'], 0)} | {flag} |"
        )
    return "\n".join(lines)


def _split_line(label: str, block: dict[str, object]) -> str:
    """One side of the month-end split."""
    return (
        f"- {label}: n={block.get('n')}, mean {_fmt(block.get('mean_net_bp'), 3)} yield bp, "
        f"t={_fmt(block.get('t'), 2)}, stress mean {_fmt(block.get('mean_stress_net_bp'), 3)} "
        f"(t {_fmt(block.get('t_stress'), 2)})"
    )


def _push_and_close(
    payload: dict[str, object],
    spec: dict[str, object],
    bdev: dict[str, object],
    bval: dict[str, object],
) -> list[str]:
    """Sections (e), (f) and (g), plus the top of the development ranking."""
    problems = payload["data_problems"]
    top = payload["top_by_development_t"]
    best = payload["exploratory_best"]
    lines = [
        "## (e) Data problems",
        "",
        f"Trading days with a 14:59 ZN bar: {payload['n_trading_days']}. "
        f"Session rows in the extract: {problems['sessions_in_file'] if isinstance(problems, dict) else 'n/a'}. "
        "Weekends and sessions without a 14:59 bar (early closes, holidays, the thin Sunday row) are not",
        "regular days. H1 has a finite ZB mark on all 34 development and 16 validation events.",
        "Tick fallbacks: "
        f"{problems['tick_fallbacks'] if isinstance(problems, dict) else 'n/a'}. "
        "TN before 2016-01-12 is excluded (the old TN code is a different contract). "
        "TRA Mondays with no 15:00 session, so the through-release exit is missing: "
        f"{problems['tra_dates_without_a_1500_session'] if isinstance(problems, dict) else []}. "
        "The 2012-10-29 miss is the Sandy closure. `instruments.contract_multiplier` is an int32",
        "sentinel, so the stress fee uses the SEAS-1 face amounts. First notice is the last weekday",
        "of the month before delivery, which ignores exchange holidays.",
        "",
        "## (f) How far the signal can be pushed",
        "",
        f"The search evaluated {payload['n_variants_evaluated']} variants. "
        f"Rule: {payload['selection_rule']}. "
        f"The selected cell is `{spec['name']}` "
        f"(root {spec['root']}, clock {spec['clock']}, filter {spec['filter']}, "
        f"USD {spec['size_k']}k DV01). Deflated Sharpe of that cell, using the cross-sectional",
        f"variance of the trial Sharpes and the full trial count, is "
        f"{_fmt(best['deflated_sharpe'], 3) if isinstance(best, dict) else 'n/a'}.",
        "",
        _headline_line("Selected cell, development", bdev),
        _headline_line("Selected cell, validation", bval),
        "",
        "Validation of the selected cell was not used to choose it. Cells with fewer than 12",
        "development events stay in the ranking and in the deflated-Sharpe count, and the rule",
        "bars them from selection, which is why a four-event coupon-up cell can lead the t table.",
        "Sizing variants (USD 1k, 1.5k and 6k on H1) are inside the count. A larger order changes",
        "the desk net in yield bp. Annual Sharpe still scales with the square root of four events",
        "a year. USD 3k a day on USD 3k of DV01 would require a much larger edge per event than",
        "this quarterly trade has shown.",
        "",
        "Top cells by development t (validation shown only as a report):",
        "",
        "| cell | dev n | dev mean bp | dev t | val n | val mean bp | val t |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    if isinstance(top, list):
        for row in top:
            if not isinstance(row, dict):
                continue
            dside, vside = row["development"], row["validation"]
            if isinstance(dside, dict) and isinstance(vside, dict):
                lines.append(
                    f"| `{row['name']}` | {dside['n']} | {_fmt(dside['mean_net_bp'], 3)} | "
                    f"{_fmt(dside['t'], 2)} | {vside['n']} | {_fmt(vside['mean_net_bp'], 3)} | "
                    f"{_fmt(vside['t'], 2)} |"
                )
    lines.extend(
        [
            "",
            "### Selected-cell development events",
            "",
            _event_md(_as_events(bdev)),
            "",
            "### Selected-cell validation events",
            "",
            _event_md(_as_events(bval)),
            "",
            "## (g) Plain language",
            "",
            _plain(payload),
            "",
        ]
    )
    return lines


def _plain(payload: dict[str, object]) -> str:
    """One paragraph for a reader who will not look at the tables."""
    kill = payload["kill"]
    h1 = payload["h1"]
    if not isinstance(kill, dict) or not isinstance(h1, dict):
        return "The result record is incomplete."
    dev, val = _win(h1, "development"), _win(h1, "validation")
    dev_usd = float(dev["mean_net_usd"]) * PER_YEAR / 252.0
    val_usd = float(val["mean_net_usd"]) * PER_YEAR / 252.0
    return (
        f"Being long the 30-year Treasury future from the afternoon before the pre-refunding day "
        f"until the afternoon of that day made about {_fmt(dev['mean_net_bp'], 2)} yield bp per event "
        f"in 2010-2018 after the desk's cost (t {_fmt(dev['t'], 2)}, about USD {_fmt(dev_usd, 0)} "
        f"a business day on USD 3k of DV01). In 2019-2022 the same trade averaged "
        f"{_fmt(val['mean_net_bp'], 2)} yield bp (t {_fmt(val['t'], 2)}, about USD {_fmt(val_usd, 0)} "
        f"a business day). Most of those days are also month-end days, which is the EOM-1 window. "
        f"Four trades a year cannot produce a Sharpe of 2-3 or USD 3k a day at this DV01. "
        f"The pre-registered decision is {kill['decision']}. {kill['reason']}"
    )


def render_report(payload: dict[str, object]) -> str:
    """Textbook-style report. Numbers come only from ``payload``."""
    h1 = payload["h1"]
    opened = payload["h1_executable_open"]
    placebo = payload["placebo"]
    kill = payload["kill"]
    best = payload["exploratory_best"]
    if not all(isinstance(x, dict) for x in (h1, opened, placebo, kill, best)):
        msg = "payload blocks are not dicts"
        raise TypeError(msg)
    dev, val = _win(h1, "development"), _win(h1, "validation")
    odev, oval = _win(opened, "development"), _win(opened, "validation")
    pdev, pval = _win(placebo, "development"), _win(placebo, "validation")
    detail = best["detail"]
    spec = best["spec"]
    if not isinstance(detail, dict) or not isinstance(spec, dict):
        msg = "exploratory best is incomplete"
        raise TypeError(msg)
    bdev, bval = _win(detail, "development"), _win(detail, "validation")
    split = payload["month_end_split"]
    if not isinstance(split, dict):
        msg = "split missing"
        raise TypeError(msg)
    lines = [
        "# REF-1 · Pre-refunding gains in Treasury futures (Grok)",
        "",
        f"Decision: **{kill['decision']}**. {kill['reason']} Reported as **{kill['reported_as']}**.",
        "",
        "## (a) What was done",
        "",
        "H1 is long the ZB contract from the 15:00 mark on the trading day before D to the 15:00 mark",
        "on D. D is the last regular trading day before `estimates_date` in",
        "`configs/calendars/treasury_refunding.csv`. The 15:00 mark is the close of the 1-minute bar",
        "that starts at 14:59 New York. The contract is the front, or the second from the front's",
        "first-notice day, chosen on the exit session and held for the whole trade (SEAS-1). Return",
        "is price bps divided by duration 13.5. The desk round trip is two orders of USD 3k DV01.",
        "The stress is one tick plus USD 2.50 per contract for the round trip, converted at that",
        "event's entry price and the tick valid on the entry date. Development is TRA dates",
        "2010-06-07 through 2018-12-31 (34 events). Validation is 2019-01-01 through 2022-12-31",
        "(16 events). The holdout is not in the extract and was not run.",
        "",
        "Deviations, all labelled. The session file has no regular-day flag, so a regular day is a",
        "weekday with a ZN front bar at 14:59. The executable fill (open of the 15:00 bar) is a",
        "sensitivity beside H1. Basket cells put USD 3k DV01 in total, split equally across the legs.",
        "The coupon-size sign is the change in nominal note and bond offering amounts between the",
        "two previous refunding quarters in `treasury_auctions_notes_bonds.csv`, which is public",
        "before D. It is an example of issuance news known before D, not the TBAC recommendation.",
        "The debt-ceiling flag is a fixed list of statutory episodes, a proxy for the paper's",
        "within-1-percent definition, which needs a debt-stock series this extract does not have.",
        "An FOMC-in-the-prior-five-sessions flag is included because Table 11 of the paper puts the",
        "cash effect there. The morning clock (07:30-12:00 on D) is included because the paper's",
        "intraday path rises mainly in the morning. Thresholds were not fit on returns. t is the",
        "plain t. Family Holm uses development one-sided p-values. Contrasts use two-sided p-values.",
        "",
        "## (b) Results and kill verdicts",
        "",
        _headline_line("Development, desk cost", dev),
        _headline_line("Validation, desk cost", val),
        _headline_line("Development, 15:00 open fill", odev),
        _headline_line("Validation, 15:00 open fill", oval),
        "",
        f"Kill 1 (development mean > 0 and t >= 1.5): {'pass' if kill['development_passes'] else 'fail'}.",
        f"Kill 2 (validation mean > 0): {'pass' if kill['validation_passes'] else 'fail'}.",
        "Kill 3 is the holdout and was not run. Annual Sharpe uses four events a year.",
        "The desk's target is an annual Sharpe of 2-3 and about USD 3k a day on USD 3k of DV01.",
        "",
        "### Development events",
        "",
        _event_md(_as_events(dev)),
        "",
        "### Validation events",
        "",
        _event_md(_as_events(val)),
        "",
        "## (c) Comparison with Wang and Zhao",
        "",
        "Figures below are from the 16 July 2025 draft (https://chenwang.one/files/pretra.pdf,",
        "SSRN 4764295), as extracted in `research/lit/ref1_wang_zhao_2025.md`. This run did not",
        "re-open the PDF. Table 2: 30-year pre-TRA mean +24.33 price bp (t 3.27, N=129, 1991Q4-2023).",
        "Table 2 Panel B: 30-year yield change -1.71 bp. Table 3: pre-TRA coefficient +22.25 price bp",
        "(implied t 2.99). With day-of-week and end-of-month controls (last five trading days) the",
        "30-year coefficient is +14.78 (implied t 1.88). The 2002-2023 mean is +27.55 price bp (t 2.85).",
        "The paper has no Treasury futures backtest. Its intraday path, on Tradeweb mids, rises from",
        "the New York open on the pre-TRA day and does not reverse at the Monday 15:00 release.",
        "",
        f"This study's development gross is {_fmt(dev.get('mean_gross_price_pbps'), 1)} price bp "
        f"({_fmt(dev.get('mean_gross_bp'), 2)} yield bp). That is the same sign as +24.3 price bp and",
        f"the same order as the 2002-2023 cash mean of +27.6. Validation gross is "
        f"{_fmt(val.get('mean_gross_price_pbps'), 1)} price bp. The futures sample is 2010-2022 only,",
        "so validation still sits inside the paper's cash sample. The futures mean over 2019-2022",
        "is negative. That window is a later slice of the paper's sample. The post-paper test is the holdout.",
        "The holdout, which is partly after the paper, was not run.",
        "",
        "## (d) Family, placebo, and the month-end overlap with EOM-1",
        "",
        "The placebo is the same ZB settlement trade on the trading day before every other Monday",
        "in each TRA's month. Placebo days that land on a real pre-TRA day are dropped.",
        "",
        _headline_line("Placebo, development", pdev),
        _headline_line("Placebo, validation", pval),
        "",
        "Month-end means D is one of the last three regular trading days of its month, the EOM-1",
        "window (enter at the prior close, exit on the last session, three sessions of P&L).",
        "The paper's control is the last five trading days, reported beside it.",
        "",
    ]
    for window in ("development", "validation"):
        block = split[window]
        if not isinstance(block, dict):
            continue
        lines.append(f"### {window}")
        lines.append("")
        for key, label in (
            ("month_end", "Last three sessions"),
            ("rest", "Earlier in the month"),
            ("last5", "Last five sessions"),
            ("not_last5", "Outside the last five"),
        ):
            side = block[key]
            if isinstance(side, dict):
                lines.append(_split_line(label, side))
        lines.append("")
    family = payload["family"]
    contrasts = payload["contrasts"]
    if isinstance(family, list):
        positive = [
            row
            for row in family
            if isinstance(row, dict) and float(row["development"]["mean_net_bp"]) > 0
        ]
        survivors = [row for row in family if isinstance(row, dict) and float(row["holm_p"]) < 0.05]
        lines.append(
            f"The pre-registered family has {len(family)} cells "
            f"(ZN, TN, ZB, UB, equal-DV01 basket of those four; settlement-to-settlement, "
            f"07:30-15:00 on D, and through the Monday 15:00 release; month-end days kept or excluded). "
            f"{len(positive)} have a positive development mean. {len(survivors)} survive Holm at 5% "
            "(one-sided p, development): "
            + ", ".join(f"`{row['family_name']}`" for row in survivors if isinstance(row, dict))
            + ". Each cell's Holm p-value is in `results.json`."
        )
        lines.append("")
        for row in survivors:
            if not isinstance(row, dict):
                continue
            dside, vside = row["development"], row["validation"]
            if isinstance(dside, dict) and isinstance(vside, dict):
                lines.append(
                    f"- `{row['family_name']}`: development mean {_fmt(dside['mean_net_bp'], 3)} "
                    f"(t {_fmt(dside['t'], 2)}, n={dside['n']}), validation mean "
                    f"{_fmt(vside['mean_net_bp'], 3)} (t {_fmt(vside['t'], 2)}, n={vside['n']}), "
                    f"Holm p {_fmt(row['holm_p'], 3)}."
                )
        lines.append("")
    if isinstance(contrasts, list):
        lines.append("Contrasts are two-sided, then Holm-adjusted across this list.")
        lines.append("")
        for row in contrasts:
            if isinstance(row, dict):
                lines.append(
                    f"- {row['name']}: t={_fmt(row['t'], 2)}, p={_fmt(row['p_two_sided'], 3)}, "
                    f"Holm p={_fmt(row['holm_p'], 3)}"
                )
        lines.append("")
    lines.extend(_push_and_close(payload, spec, bdev, bval))
    return "\n".join(lines)


def main() -> None:
    """Load the extract once and write ``results.json`` and ``REPORT.md``."""
    days = trading_days()
    events = build_events(days)
    rolls = load_rolls()
    ticks = load_ticks()
    marks = {root: load_marks(root) for root in ROOTS}
    frame, event_fallbacks = attach_returns(events, rolls, marks, ticks)
    placebo_rows = build_placebo(days, events)
    placebo, placebo_fallbacks = attach_returns(placebo_rows, rolls, marks, ticks)
    models = desk_cost.load(ref1.study_dir() / "desk_cost.toml")
    payload = build_payload(frame, placebo, models, days, event_fallbacks + placebo_fallbacks)
    (HERE / "results.json").write_text(json.dumps(json_ready(payload), indent=2) + "\n")
    (HERE / "REPORT.md").write_text(render_report(payload))
    kill = payload["kill"]
    h1 = payload["h1"]
    best = payload["exploratory_best"]
    if isinstance(kill, dict) and isinstance(h1, dict) and isinstance(best, dict):
        dev, val = _win(h1, "development"), _win(h1, "validation")
        chosen = best["spec"]
        name = chosen["name"] if isinstance(chosen, dict) else ""
        print("decision", kill["decision"], "as", kill["reported_as"])
        print(
            "variants",
            payload["n_variants_evaluated"],
            "best",
            name,
            "dsr",
            best["deflated_sharpe"],
        )
        print("h1_dev_bp", round(float(dev["mean_net_bp"]), 4), "t", round(float(dev["t"]), 3))
        print("h1_val_bp", round(float(val["mean_net_bp"]), 4), "t", round(float(val["t"]), 3))


if __name__ == "__main__":
    main()
