"""L0 batch screen 9 (Claude): AUC-3 and REL-1 event sleeves on the extract ``l0b9``.

Cards and fixed rules: ``research/signals/L0/batch_2026-12-07_evt.md``. Development sessions only
(2010-06-07..2018-12-31, filtered on load); ZT, ZF, ZN, ZB, UB front contracts (``is_front``).

Run from the repo root: ``USTALPHA_DATA_DIR=$PWD/data/studies/l0b9 uv run --locked python
research/signals/L0/claude/evt/screen_evt.py``. Writes ``results_evt.json`` and
``trials_evt.jsonl`` next to this file: aggregates only, no price levels, no cost parameters, no
event ledger on disk.

Clock. Bars are stamped at their UTC start and converted to America/New_York (``zoneinfo``). "The
HH:MM close" is the close of the bar starting at HH:MM New York, known at HH:MM+1. When that bar is
missing the close is the last bar of the same session in a short window that never reaches back
before the information it follows (``Close`` windows below); with none there the event is dropped
and counted. Entry and exit must be the same contract.

Exclusions (both cards). Early close: ``sessions.parquet`` ``last_bar_ny`` before 15:00 New York.
Roll day: ``rolled`` in ``rolls.parquet`` for any root the event reads (AUC-3: the traded root;
REL-1: ZT, ZF, ZN and ZB). FOMC statement days: ``fomc_dates.csv`` kinds ``statement`` and
``unscheduled_statement`` (no unscheduled row falls in development).

AUC-3. Rows of ``treasury_auctions_notes_bonds.csv``: not TIPS, not FRN, ``closing_time_comp``
01:00 PM. Contract by ``original_security_term``: 2-Year ZT; 3- and 5-Year ZF; 7- and 10-Year ZN;
30-Year UB (20-Year: none). D = primary dealer accepted / (total accepted - SOMA accepted); S = D
minus the mean D of the previous six rows of the same original term (all rows of the file before
the auction, development or not, traded or not; fewer than six: skipped). H1: short if S > 0, long
if S < 0, entry at the 13:05 close, exit at the 14:55 close. S1: side = sign of the 12:59-to-13:02
close-to-close return (continuation). S2: H1 where |S| is above the median |S| of the previous 24
eligible auctions (eligible: in development, passing the exclusions, S defined and nonzero; strictly
earlier dates; fewer than 24: skipped).

REL-1. Unique dates of ``us_bls_0830.csv`` in development. Reaction: 08:29-to-08:34 close-to-close
return of ZT, ZF, ZN and ZB (all four must exist). Agreement: all four nonzero and one sign. H1:
agreement days, ZN in the direction of ZN's reaction, entry at the 08:35 close, exit at the 09:55
close. S1: disagreement days (ZN nonzero and at least one other reaction of the opposite sign),
fading ZN's reaction. S2: H1 days traded in ZF (side from ZN's reaction, equal to ZF's on those
days).

Units. Yield bp = side x 10^4 x (exit / entry - 1) / duration (ZT 1.9, ZF 4.5, ZN 6.3, ZB 15,
UB 22). Net = gross minus two desk-v1 orders at USD 3k DV01 (``desk_cost.toml``; never written).
Statistics on the per-event net series in time order; Newey-West t lag 5; MDE = (z_0.975 + z_0.80)
x sd / sqrt(n) (80% power, two-sided 5%), at the development n and at four years of the
development event rate.
"""

import hashlib
import importlib.util
import json
import math
import sys
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from statistics import NormalDist
from types import ModuleType
from typing import Any, Final
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from ustalpha.config import DATA_DIR
from ustalpha.eval import desk_cost


def _load_b1() -> ModuleType:
    path = Path(__file__).resolve().parent.parent / "screen.py"
    spec = importlib.util.spec_from_file_location("l0b1_claude_screen", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


B1: Final = _load_b1()
nw_t = B1.nw_t
yield_bp = B1.yield_bp

NY: Final = ZoneInfo("America/New_York")
OUT: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r0-20261207"
COST_ID: Final = "desk-v1"
SAMPLE: Final = "development"
EXTRACT: Final = "l0b9"
DEV_START: Final = date(2010, 6, 7)
DEV_END: Final = date(2018, 12, 31)
SUBPERIODS: Final[dict[str, tuple[int, int]]] = {
    "2010-12": (2010, 2012),
    "2013-15": (2013, 2015),
    "2016-18": (2016, 2018),
}
DECISION_K: Final = 3.0  # USD k DV01 per order
DURATION: Final[dict[str, float]] = {"ZT": 1.9, "ZF": 4.5, "ZN": 6.3, "ZB": 15.0, "UB": 22.0}
NW_LAG: Final = 5
T_GATE: Final = 2.0
GROSS_MULTIPLE: Final = 3.0
VALIDATION_YEARS: Final = 4.0
BEST_REMOVED: Final = 5
MDE_Z: Final = NormalDist().inv_cdf(0.975) + NormalDist().inv_cdf(0.80)
EARLY_CLOSE_BEFORE: Final = 15 * 60
BAR_COLS: Final = ("ts", "session_date", "instrument_id", "close", "is_front")
ROOTS: Final = ("ZT", "ZF", "ZN", "ZB", "UB")


def hm(text: str) -> int:
    """Minutes after New York midnight of ``"HH:MM"``."""
    h, m = text.split(":")
    return int(h) * 60 + int(m)


@dataclass(frozen=True, slots=True, kw_only=True)
class Close:
    """A close read: the bar starting at ``minute``, else the last bar from ``earliest`` on."""

    minute: int
    earliest: int


# AUC-3 clock
AUC_REACT_FROM: Final = Close(minute=hm("12:59"), earliest=hm("12:55"))
AUC_REACT_TO: Final = Close(minute=hm("13:02"), earliest=hm("13:00"))
AUC_ENTRY: Final = Close(minute=hm("13:05"), earliest=hm("13:03"))
AUC_EXIT: Final = Close(minute=hm("14:55"), earliest=hm("14:51"))
TERM_ROOT: Final[dict[str, str | None]] = {
    "2-Year": "ZT",
    "3-Year": "ZF",
    "5-Year": "ZF",
    "7-Year": "ZN",
    "10-Year": "ZN",
    "20-Year": None,
    "30-Year": "UB",
}
D_HISTORY: Final = 6
S2_HISTORY: Final = 24
AUC_CLOSE_TIME: Final = "01:00 PM"

# REL-1 clock
REL_REACT_FROM: Final = Close(minute=hm("08:29"), earliest=hm("08:25"))
REL_REACT_TO: Final = Close(minute=hm("08:34"), earliest=hm("08:30"))
REL_ENTRY: Final = Close(minute=hm("08:35"), earliest=hm("08:35"))
REL_EXIT: Final = Close(minute=hm("09:55"), earliest=hm("09:51"))
REL_ROOTS: Final = ("ZT", "ZF", "ZN", "ZB")


# ---------------------------------------------------------------------------------------------
# Bars, closes and calendars
# ---------------------------------------------------------------------------------------------


def prepare(bars: pd.DataFrame) -> pd.DataFrame:
    """Front-contract bars sorted by time with ``minute`` (New York minutes after midnight).

    Args:
        bars: 1-minute bars with ``ts`` (tz-aware UTC bar start), ``session_date`` (date),
            ``instrument_id``, ``close`` and ``is_front``.

    Returns:
        The ``is_front`` rows, sorted, with ``minute`` added.
    """
    missing = [c for c in BAR_COLS if c not in bars.columns]
    if missing:
        msg = f"bars: missing columns {missing}"
        raise KeyError(msg)
    if getattr(bars["ts"].dt, "tz", None) is None:
        msg = "bars: ts must be tz-aware UTC"
        raise ValueError(msg)
    out = bars.loc[bars["is_front"].astype(bool)].sort_values("ts", kind="stable")
    out = out.reset_index(drop=True)
    ny = out["ts"].dt.tz_convert(NY)
    return out.assign(minute=(ny.dt.hour * 60 + ny.dt.minute).to_numpy())


def close_at(bars: pd.DataFrame, c: Close) -> pd.DataFrame:
    """The close of each session per ``c``; reads bars starting in ``c.earliest..c.minute`` only.

    Returns:
        Indexed by ``session_date`` (sessions with a close only): ``instrument_id``, ``price``.
    """
    sel = bars.loc[(bars["minute"] <= c.minute) & (bars["minute"] >= c.earliest)]
    last = sel.groupby("session_date", sort=True).tail(1)
    return pd.DataFrame(
        {
            "instrument_id": last["instrument_id"].to_numpy(),
            "price": last["close"].to_numpy(dtype=float),
        },
        index=pd.Index(last["session_date"].to_numpy(), name="session_date"),
    ).sort_index()


def leg_return(bars: pd.DataFrame, start: Close, end: Close, days: Collection[date]) -> pd.Series:
    """Simple return from the ``start`` close to the ``end`` close on each of ``days``.

    NaN when either close is missing or the two closes are different contracts. Reads no bar
    starting after ``end.minute``.
    """
    idx = pd.Index(sorted(set(days)), name="session_date")
    a = close_at(bars, start).reindex(idx)
    b = close_at(bars, end).reindex(idx)
    same = a["instrument_id"].eq(b["instrument_id"]).to_numpy()
    ret = np.where(same, (b["price"] / a["price"] - 1.0).to_numpy(dtype=float), np.nan)
    return pd.Series(ret, index=idx, dtype=float)


def early_close_sessions(sessions: pd.DataFrame) -> set[date]:
    """Sessions whose last bar starts before 15:00 New York (``sessions.parquet``)."""
    last = pd.to_datetime(sessions["last_bar_ny"])
    mins = (last.dt.hour * 60 + last.dt.minute).to_numpy()
    sd = pd.to_datetime(sessions["session_date"]).dt.date.to_numpy()
    return set(sd[mins < EARLY_CLOSE_BEFORE])


def roll_days(rolls: pd.DataFrame, roots: Collection[str]) -> set[date]:
    """Sessions flagged ``rolled`` for any of ``roots``."""
    r = rolls.loc[rolls["root"].isin(list(roots)) & rolls["rolled"]]
    return set(pd.to_datetime(r["session_date"]).dt.date)


def fomc_statement_days(fomc: pd.DataFrame) -> set[date]:
    """FOMC statement days (scheduled and unscheduled statements)."""
    kinds = ["statement", "unscheduled_statement"]
    return set(pd.to_datetime(fomc.loc[fomc["kind"].isin(kinds), "date"]).dt.date)


def in_dev(d: date) -> bool:
    """True for a development session date."""
    return DEV_START <= d <= DEV_END


# ---------------------------------------------------------------------------------------------
# AUC-3
# ---------------------------------------------------------------------------------------------


def auction_table(cal: pd.DataFrame) -> pd.DataFrame:
    """Nominal 1 PM coupon auctions with the dealer share D and its surprise S.

    Args:
        cal: ``treasury_auctions_notes_bonds.csv`` rows.

    Returns:
        One row per qualifying auction in date order: ``auction_date`` (date), ``term``, ``root``
        (None for 20-Year), ``d_share``, ``d_prev6`` (mean D of the previous six rows of the term,
        NaN with fewer than six), ``surprise``. Row i uses rows of the same term dated before it.
    """
    keep = (
        cal["inflation_index_security"].eq("No")
        & cal["floating_rate"].eq("No")
        & cal["closing_time_comp"].eq(AUC_CLOSE_TIME)
    )
    a = cal.loc[keep].copy()
    a = a.assign(auction_date=pd.to_datetime(a["auction_date"]).dt.date)
    a = a.sort_values(["auction_date", "original_security_term"], kind="stable")
    if a.duplicated(["auction_date", "original_security_term"]).any():
        msg = "two 1 PM auctions of one term on one date"
        raise ValueError(msg)
    denom = a["total_accepted"].astype(float) - a["soma_accepted"].astype(float)
    d = a["primary_dealer_accepted"].astype(float) / denom
    a = a.assign(d_share=d.where(denom > 0))
    prev = a.groupby("original_security_term", sort=False)["d_share"].transform(
        lambda s: s.shift(1).rolling(D_HISTORY, min_periods=D_HISTORY).mean()
    )
    return pd.DataFrame(
        {
            "auction_date": a["auction_date"].to_numpy(),
            "term": a["original_security_term"].to_numpy(),
            "root": [TERM_ROOT.get(t) for t in a["original_security_term"]],
            "d_share": a["d_share"].to_numpy(dtype=float),
            "d_prev6": prev.to_numpy(dtype=float),
            "surprise": (a["d_share"] - prev).to_numpy(dtype=float),
        }
    ).reset_index(drop=True)


def auction_eligible(
    tab: pd.DataFrame,
    exclusions: Mapping[str, Collection[date]],
    rolls_by_root: Mapping[str, set[date]],
) -> tuple[pd.DataFrame, dict[str, int]]:
    """Development auctions with a contract, passing the exclusions, S defined and nonzero.

    Args:
        tab: output of ``auction_table``.
        exclusions: named date sets applied to every auction (first match counted).
        rolls_by_root: roll days of each traded root.

    Returns:
        (eligible rows in date order, counts). Uses calendar fields only, no prices.
    """
    dev = tab.loc[[in_dev(d) for d in tab["auction_date"]]]
    counts: dict[str, int] = {"auctions_in_development": len(dev)}
    counts["skipped_no_contract"] = int(dev["root"].isna().sum())
    dev = dev.loc[dev["root"].notna()]
    keep = np.ones(len(dev), dtype=bool)
    ad = dev["auction_date"].to_numpy()
    for name, excl in exclusions.items():
        hit = keep & np.array([x in excl for x in ad], dtype=bool)
        counts[f"excluded_{name}"] = int(hit.sum())
        keep &= ~hit
    rolled = np.array([x in rolls_by_root[r] for x, r in zip(ad, dev["root"], strict=True)])
    counts["excluded_roll_day"] = int((keep & rolled).sum())
    keep &= ~rolled
    s = dev["surprise"].to_numpy(dtype=float)
    counts["skipped_short_history"] = int((keep & ~np.isfinite(s)).sum())
    keep &= np.isfinite(s)
    counts["skipped_zero_surprise"] = int((keep & (s == 0)).sum())
    keep &= s != 0
    out = dev.loc[keep].reset_index(drop=True)
    counts["eligible"] = len(out)
    return out, counts


def s2_gate(elig: pd.DataFrame) -> np.ndarray:
    """|S| above the median |S| of the previous 24 eligible auctions (strictly earlier dates).

    Returns:
        Boolean per row of ``elig``; False when fewer than 24 earlier eligible auctions exist.
    """
    dates = elig["auction_date"].to_numpy()
    abs_s = np.abs(elig["surprise"].to_numpy(dtype=float))
    out = np.zeros(len(elig), dtype=bool)
    for i in range(len(elig)):
        prior = abs_s[dates < dates[i]]
        if len(prior) >= S2_HISTORY:
            out[i] = abs_s[i] > float(np.median(prior[-S2_HISTORY:]))
    return out


def s2_has_history(elig: pd.DataFrame) -> np.ndarray:
    """True where at least 24 earlier-dated eligible auctions exist."""
    dates = elig["auction_date"].to_numpy()
    return np.array([(dates < d).sum() >= S2_HISTORY for d in dates], dtype=bool)


def auction_trades(elig: pd.DataFrame, bars_by_root: Mapping[str, pd.DataFrame]) -> pd.DataFrame:
    """Per eligible auction: the 13:05-to-14:55 return and the 12:59-to-13:02 reaction.

    Returns:
        ``elig`` with ``trade_ret`` and ``react_ret`` (NaN when a close is missing or the
        contract changes). Reads no bar starting after 14:55.
    """
    trade = np.full(len(elig), np.nan)
    react = np.full(len(elig), np.nan)
    for root, idx in elig.groupby("root", sort=True).groups.items():
        pos = elig.index.get_indexer(idx)
        days = elig.loc[idx, "auction_date"].to_numpy()
        bars = bars_by_root[str(root)]
        tr = leg_return(bars, AUC_ENTRY, AUC_EXIT, days)
        rr = leg_return(bars, AUC_REACT_FROM, AUC_REACT_TO, days)
        trade[pos] = tr.reindex(days).to_numpy()
        react[pos] = rr.reindex(days).to_numpy()
    return elig.assign(trade_ret=trade, react_ret=react)


def auction_arm(trades: pd.DataFrame, arm: str) -> tuple[pd.DataFrame, dict[str, int]]:
    """Events of one AUC-3 arm with ``session_date``, ``root``, ``side``, ``gross_bp``."""
    counts: dict[str, int] = {}
    t = trades
    if arm == "S2":
        hist = s2_has_history(t)
        counts["skipped_s2_short_history"] = int((~hist).sum())
        gate = s2_gate(t)
        counts["s2_not_above_median"] = int((hist & ~gate).sum())
        t = t.loc[gate]
    if arm == "S1":
        side = np.sign(t["react_ret"].to_numpy(dtype=float))
        counts["dropped_missing_reaction"] = int(np.isnan(side).sum())
        counts["dropped_zero_reaction"] = int((side == 0).sum())
    else:
        side = -np.sign(t["surprise"].to_numpy(dtype=float))
    dur = t["root"].map(DURATION).to_numpy(dtype=float)
    gross = side * t["trade_ret"].to_numpy(dtype=float) * 1e4 / dur
    ok = np.isfinite(side) & (side != 0)
    counts["dropped_missing_fill_close"] = int((ok & ~np.isfinite(gross)).sum())
    ok &= np.isfinite(gross)
    ev = pd.DataFrame(
        {
            "session_date": t["auction_date"].to_numpy()[ok],
            "root": t["root"].to_numpy()[ok],
            "side": side[ok],
            "gross_bp": gross[ok],
        }
    )
    counts |= {"events": len(ev), "events_short": int((ev["side"] < 0).sum())}
    return ev, counts


# ---------------------------------------------------------------------------------------------
# REL-1
# ---------------------------------------------------------------------------------------------


def release_days(bls: pd.DataFrame) -> list[date]:
    """Unique 08:30 release dates in development."""
    d = pd.to_datetime(bls.loc[bls["time_et"].eq("08:30"), "date"]).dt.date
    return sorted({x for x in d if in_dev(x)})


def classify(reactions: pd.DataFrame) -> pd.Series:
    """Agreement rule per row of the four reactions (columns ZT, ZF, ZN, ZB).

    Returns:
        ``agree`` (all four nonzero, one sign), ``disagree`` (ZN nonzero and at least one other
        reaction of the opposite sign), ``missing`` (any reaction NaN) or ``neither``.
    """
    r = reactions[list(REL_ROOTS)].to_numpy(dtype=float)
    sg = np.sign(r)
    zn = sg[:, REL_ROOTS.index("ZN")]
    missing = np.isnan(r).any(axis=1)
    agree = (sg != 0).all(axis=1) & (sg == sg[:, :1]).all(axis=1)
    disagree = (zn != 0) & (sg == -zn[:, None]).any(axis=1)
    lab = np.select([missing, agree, disagree], ["missing", "agree", "disagree"], "neither")
    return pd.Series(lab, index=reactions.index)


def release_table(days: Collection[date], bars_by_root: Mapping[str, pd.DataFrame]) -> pd.DataFrame:
    """Per release day: the four reactions, the class and the ZN and ZF 08:35-to-09:55 returns."""
    idx = pd.Index(sorted(set(days)), name="session_date")
    react = pd.DataFrame(
        {r: leg_return(bars_by_root[r], REL_REACT_FROM, REL_REACT_TO, idx) for r in REL_ROOTS},
        index=idx,
    )
    out = react.assign(cls=classify(react))
    for r in ("ZN", "ZF"):
        out[f"trade_{r}"] = leg_return(bars_by_root[r], REL_ENTRY, REL_EXIT, idx)
    return out


def release_arm(tab: pd.DataFrame, arm: str) -> tuple[pd.DataFrame, dict[str, int]]:
    """Events of one REL-1 arm (H1 agree ZN, S1 disagree ZN faded, S2 agree ZF)."""
    cls, root, sign = {"H1": ("agree", "ZN", 1.0), "S1": ("disagree", "ZN", -1.0),
                       "S2": ("agree", "ZF", 1.0)}[arm]  # fmt: skip
    t = tab.loc[tab["cls"] == cls]
    side = sign * np.sign(t["ZN"].to_numpy(dtype=float))
    gross = side * yield_bp(t[f"trade_{root}"].to_numpy(dtype=float), DURATION[root])
    ok = np.isfinite(gross)
    ev = pd.DataFrame(
        {
            "session_date": t.index.to_numpy()[ok],
            "root": root,
            "side": side[ok],
            "gross_bp": gross[ok],
        }
    )
    counts = {
        "class_days": len(t),
        "dropped_missing_fill_close": int((~ok).sum()),
        "events": len(ev),
        "events_long": int((ev["side"] > 0).sum()),
    }
    return ev, counts


# ---------------------------------------------------------------------------------------------
# Statistics and rules
# ---------------------------------------------------------------------------------------------


def _mean(v: np.ndarray) -> float:
    return float(v.mean()) if len(v) else math.nan


def arm_stats(ev: pd.DataFrame, rt: np.ndarray, span_years: float) -> dict[str, Any]:
    """Per-event statistics of one arm in yield bp; ``rt`` is each event's round trip.

    Returns:
        Events, events a year, mean gross and net, hit rate, Newey-West t (lag 5), sub-periods,
        largest single-event share (of the net total; NaN when the total is not positive, so the
        share of the largest |net| in the sum of |net| is also given), the five best removed, MDE
        at n and at four years, and the gross-over-round-trip rule (boolean only).
    """
    order = np.argsort(ev["session_date"].to_numpy(), kind="stable")
    g = ev["gross_bp"].to_numpy(dtype=float)[order]
    rt = np.asarray(rt, dtype=float)[order]
    net = g - rt
    dates = ev["session_date"].to_numpy()[order]
    n = len(g)
    sd = float(net.std(ddof=1)) if n > 1 else math.nan
    per_year = n / span_years
    years = np.array([d.year for d in dates], dtype=int)
    sub = {}
    for name, (y0, y1) in SUBPERIODS.items():
        s = (years >= y0) & (years <= y1)
        sub[name] = {"n": int(s.sum()), "mean_gross_bp": _mean(g[s]), "mean_net_bp": _mean(net[s]),
                     "nw_t_net": nw_t(net[s], NW_LAG)}  # fmt: skip
    keep = np.ones(n, dtype=bool)
    keep[np.argsort(-net, kind="stable")[:BEST_REMOVED]] = False
    total = float(net.sum())
    n4 = per_year * VALIDATION_YEARS
    return {
        "events": n,
        "span_years": span_years,
        "events_per_year": per_year,
        "mean_gross_bp": _mean(g),
        "mean_net_bp": _mean(net),
        "sd_net_bp": sd,
        "hit_rate_net": float((net > 0).mean()) if n else math.nan,
        "nw_lag": NW_LAG,
        "nw_t_gross": nw_t(g, NW_LAG),
        "nw_t_net": nw_t(net, NW_LAG),
        "usd_per_trade_net": _mean(net) * 1000.0 * DECISION_K,
        "largest_event_share_net": float(net.max() / total) if total > 0 else math.nan,
        "largest_abs_event_share_net": float(np.abs(net).max() / np.abs(net).sum())
        if n
        else math.nan,
        "best5_removed_mean_net_bp": _mean(net[keep]),
        "best5_removed_nw_t_net": nw_t(net[keep], NW_LAG),
        "subperiods": sub,
        "mde_dev_bp": MDE_Z * sd / math.sqrt(n) if n > 1 else math.nan,
        "expected_n_4y": n4,
        "mde_4y_bp": MDE_Z * sd / math.sqrt(n4) if n4 > 0 and n > 1 else math.nan,
        "gross_ge_3x_round_trip": bool(n and _mean(g) >= GROSS_MULTIPLE * _mean(rt)),
    }


RULE_KEYS: Final = ("net_t_ge_2", "same_sign_2_of_3", "gross_ge_3x_round_trip",
                    "mde_4y_le_dev_mean_net")  # fmt: skip


def rules(st: Mapping[str, Any]) -> dict[str, Any]:
    """The four pass rules of the card file (sub-period sign: mean net above zero)."""
    pos = sum(1 for v in st["subperiods"].values() if v["n"] and v["mean_net_bp"] > 0)
    mde = st["mde_4y_bp"]
    t = st["nw_t_net"]
    out: dict[str, Any] = {
        "net_t_ge_2": bool(math.isfinite(t) and t >= T_GATE),
        "same_sign_2_of_3": bool(pos >= 2),
        "subperiods_positive": pos,
        "gross_ge_3x_round_trip": bool(st["gross_ge_3x_round_trip"]),
        "mde_4y_le_dev_mean_net": bool(math.isfinite(mde) and mde <= st["mean_net_bp"]),
    }
    out["all_pass"] = all(out[k] for k in RULE_KEYS)
    return out


# ---------------------------------------------------------------------------------------------
# Logging, output and the run
# ---------------------------------------------------------------------------------------------


def trial_row(cand: str, st: Mapping[str, Any], rl: Mapping[str, Any], code: str) -> dict[str, Any]:
    """One trials row per arm (row format of ``research/signals/L0/trials.jsonl``)."""
    t = float(st["nw_t_net"])
    ok = math.isfinite(t)
    failed = [k for k in RULE_KEYS if not rl[k]]
    note = (
        f"event net NW t (lag {NW_LAG}); mean gross {st['mean_gross_bp']:.3f} bp "
        f"(gross t {st['nw_t_gross']:.2f}), net {st['mean_net_bp']:.3f} bp, "
        f"{st['events_per_year']:.1f} events/yr, MDE 4y {st['mde_4y_bp']:.3f} bp; "
        f"rules failed: {', '.join(failed) or 'none'}; "
        + ("passes to L1" if rl["all_pass"] else "stops at L0")
    )
    return {"candidate_id": cand, "run_id": RUN_ID, "sample": SAMPLE, "metric": "nw_t",
            "value": round(t, 6) if ok else None, "unit": "t", "n_obs": int(st["events"]),
            "cost_id": COST_ID, "code": code, "status": "ok" if ok else "failed",
            "note": note}  # fmt: skip


def _clean(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {str(k): _clean(v) for k, v in obj.items()}
    if isinstance(obj, list | tuple):
        return [_clean(v) for v in obj]
    if isinstance(obj, bool | np.bool_):
        return bool(obj)
    if isinstance(obj, float | np.floating):
        return None if not math.isfinite(float(obj)) else round(float(obj), 4)
    if isinstance(obj, np.integer):
        return int(obj)
    return obj


def read_bars(root: str) -> pd.DataFrame:
    """Development front-contract rows of one root (sessions after 2018 are never loaded)."""
    path = DATA_DIR / "bars_1m" / f"root={root}" / "part.parquet"
    filt = [("session_date", ">=", DEV_START), ("session_date", "<=", DEV_END)]
    bars = pd.read_parquet(path, columns=list(BAR_COLS), filters=filt)
    return prepare(bars.assign(session_date=pd.to_datetime(bars["session_date"]).dt.date))


def _span_years(first: date) -> float:
    return ((DEV_END - first).days + 1) / 365.25


def _result(
    cand: str,
    ev: pd.DataFrame,
    counts: dict[str, int],
    *,
    rt: Mapping[str, float],
    first: date,
    code: str,
    log: list[dict[str, Any]],
) -> dict[str, Any]:
    rts = ev["root"].map(rt).to_numpy(dtype=float)
    st = arm_stats(ev, rts, _span_years(first))
    rl = rules(st)
    log.append(trial_row(cand, st, rl, code))
    return {"stats": st, "rules": rl, "counts": counts}


def main() -> int:
    """Read the extract, screen AUC-3 and REL-1, write results_evt.json and trials_evt.jsonl."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    cost = desk_cost.parse((DATA_DIR / "desk_cost.toml").read_text())
    rt = {r: cost[r].round_trip_bp(DECISION_K) for r in ROOTS}
    bars = {r: read_bars(r) for r in ROOTS}
    rolls = pd.read_parquet(DATA_DIR / "rolls.parquet")
    sessions = pd.read_parquet(DATA_DIR / "sessions.parquet")
    cal_dir = DATA_DIR / "calendars"
    fomc = pd.read_csv(cal_dir / "fomc_dates.csv")
    early = early_close_sessions(sessions)
    statements = fomc_statement_days(fomc)
    excl = {"early_close": early, "fomc_statement": statements}
    log: list[dict[str, Any]] = []

    # AUC-3
    atab = auction_table(pd.read_csv(cal_dir / "treasury_auctions_notes_bonds.csv"))
    rolls_by_root = {r: roll_days(rolls, (r,)) for r in ROOTS}
    elig, acounts = auction_eligible(atab, excl, rolls_by_root)
    trades = auction_trades(elig, bars)
    auc: dict[str, Any] = {
        "eligibility": acounts,
        "eligible_by_root": elig["root"].value_counts().sort_index().to_dict(),
        "eligible_positive_surprise": int((elig["surprise"] > 0).sum()),
    }
    for arm in ("H1", "S1", "S2"):
        ev, counts = auction_arm(trades, arm)
        first = DEV_START
        if arm == "S2":
            hist = s2_has_history(trades)
            first = min(trades["auction_date"].to_numpy()[hist])
        auc[arm] = _result(
            f"AUC-3/{arm}/{EXTRACT}", ev, counts, rt=rt, first=first, code=code, log=log
        )
        auc[arm]["events_by_root"] = ev["root"].value_counts().sort_index().to_dict()

    # REL-1
    bls = pd.read_csv(cal_dir / "us_bls_0830.csv")
    days = release_days(bls)
    rel_rolls = roll_days(rolls, REL_ROOTS)
    rcounts: dict[str, int] = {"release_days_in_development": len(days)}
    keep = list(days)
    for name, dset in (*excl.items(), ("roll_day", rel_rolls)):
        rcounts[f"excluded_{name}"] = sum(d in dset for d in keep)
        keep = [d for d in keep if d not in dset]
    rcounts["eligible"] = len(keep)
    rtab = release_table(keep, bars)
    rcounts |= {f"class_{k}": int(v) for k, v in rtab["cls"].value_counts().items()}
    rel: dict[str, Any] = {"eligibility": rcounts}
    for arm in ("H1", "S1", "S2"):
        ev, counts = release_arm(rtab, arm)
        rel[arm] = _result(
            f"REL-1/{arm}/{EXTRACT}", ev, counts, rt=rt, first=DEV_START, code=code, log=log
        )

    for card in (auc, rel):
        card["verdict"] = "passes to L1" if card["H1"]["rules"]["all_pass"] else "stops at L0"
    results = {
        "run_id": RUN_ID,
        "sample": SAMPLE,
        "extract": EXTRACT,
        "window": [DEV_START.isoformat(), DEV_END.isoformat()],
        "cost_id": COST_ID,
        "order_size_usd_k_dv01": DECISION_K,
        "code_sha256": code,
        "units": "yield bp per trade at USD 3k DV01 per order (ZT 1.9, ZF 4.5, ZN 6.3, ZB 15, "
        "UB 22); net = gross minus two desk-v1 orders",
        "mde": "(z_0.975 + z_0.80) x sd_net / sqrt(n); 4y n = events_per_year x 4",
        "calendar": {
            "sessions": len(sessions),
            "early_close_sessions": len(early),
            "fomc_statement_days_in_window": sum(in_dev(d) for d in statements),
        },
        "AUC-3": auc,
        "REL-1": rel,
    }
    (OUT / "results_evt.json").write_text(json.dumps(_clean(results), indent=1) + "\n")
    with (OUT / "trials_evt.jsonl").open("w") as f:
        f.writelines(json.dumps(row) + "\n" for row in log)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
