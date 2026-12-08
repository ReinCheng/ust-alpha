"""L0 batch 22 screen (Claude): card EOMREV-1, the reversal after the month-end rebalance.

Card: ``research/signals/L0/batch_2026-12-08_b22_eomrev.md`` (binding): harness
``ustalpha.screen`` (development 2010-06-07..2018-12-31, validation 2019-2022 for book admission,
2023+ sealed), ``desk-v1`` at USD 3k DV01, L0 gates and book admission as batch 16
(``research/signals/L0/batch_2026-12-07_b16_sleeves.md``, "The sleeve track"). Run from the
worktree root::

    USTALPHA_DATA_DIR=<ust-alpha>/data uv run --locked python \
        research/signals/L0/claude/b22/screen_b22.py

Writes ``results.json``, ``trials.jsonl`` and two aggregate figures next to this file (no price
level, no trade ledger, no cost parameter). Each variant reads development and validation once
through ``run_card``; nothing dated 2023-01-01 or later is read (the harness refuses it).

Rulings (written 2026-12-08 before any return of this card was computed; the only data read
before them was the marked-session calendar, dates only, and a count of one-minute bars per hour
on the four unmarked month-ends named in R2)
------------------------------------------------------------------------------------------------
- R1 ME = the last harness-marked session of the calendar month (``marks.session_calendar`` of
  the traded root: a session with a 14:00-14:59 New York bar of the front contract). ME+k = the
  k-th marked session after ME; ME-k likewise before it. ZF and ZN have identical marked
  calendars in both windows (checked on dates only).
- R2 Month-ends whose last weekday has no 15:00 mark take the previous marked session as ME (the
  card's "last business day" read on the harness's calendar, the same calendar the EOM-1 proxy
  closes on, so EOMREV-1 never holds on an EOM-1 proxy day). Development: 2010-12-31 (federal
  holiday, early close), 2013-03-29 and 2018-03-30 (Good Friday), 2013-11-29 and 2014-11-28 (day
  after Thanksgiving, early close). Validation: 2019-11-29 (day after Thanksgiving), 2020-02-28
  and 2020-06-30 (full sessions with a vendor gap: no 14:00-14:59 bars in the panel), 2021-05-31
  (Memorial Day). In the months where the last bond-market business day exists but has no mark
  (all of these except 2010-12, 2021-05) the hold spans the true month-end, against the card's
  intent. This is kept for the verdict (harness calendar, adverse to the hypothesis if month-end
  buying is real) and a diagnostic drops them ("clean months": ME equals the last weekday of the
  month that is not a US federal holiday).
- R2a (amendment, 2026-12-08, after the first run, diagnostic only): the clean-month test first
  flagged 2021-12-31, a marked full session that the federal calendar lists as the observed New
  Year's Day 2022. A month is now flagged only when ME is EARLIER than its last federal business
  weekday (a business month-end exists and has no mark). Verdict numbers are unaffected.
- R3 Hold clock. "From the 15:00 mark of X to the 15:00 mark of Y" = the position is held after
  the marks of X .. Y-1 (it earns the returns into X+1 .. Y) and is flat after Y's mark. Date
  labels: the position held after session s's mark is the decision labelled with the previous
  marked session (known by 24:00 New York, executed at s's mark by the harness).
- R4 Variants: H1 ``EOMREV-1/H1/zf2`` -1 unit ZF held after ME and ME+1 (exit at ME+2's mark);
  S1 ``EOMREV-1/S1/zf1`` -1 unit ZF held after ME (exit at ME+1); S2 ``EOMREV-1/S2/zn2`` -1 unit
  ZN held after ME and ME+1. Front contract rolled by the harness (a roll inside the hold is one
  exit and one entry order, charged). Unit = USD 3k DV01, ``desk-v1``.
- R5 A month whose ME and exit session do not both lie in the window's marked sessions is
  dropped: December 2018 (exit in 2019, outside development) and December 2022 (exit in the
  sealed 2023). No other month is dropped.
- R6 Trades, round trips, NW t (lag 10), Sharpe (252 sessions), USD/day, L0 gates, book admission
  and the EOM-1 correlation are the harness's. H1 alone decides; S1 and S2 get Holm inside the
  card over {H1, S1, S2} (two-sided normal p of the daily net NW t, per window) and are never
  admitted on their own. Run id ``claude-r0-20261208``.
- R7 EOM-1 reference = the harness proxy (``reference.eom_last3``: +1 ZN held after the marks of
  ME-3, ME-2, ME-1, flat after ME), the series the admission check uses. "EOM-1's own move that
  month" = that proxy's gross that month = the sum of ZN's long return (yield bp per unit, GSW
  DV01) into ME-2, ME-1 and ME; the same sum for the traded root is reported beside it. Reversal
  = the gross of the EOMREV trade entered at that ME (positive = the short gained). Proportional
  reversal = positive OLS slope of reversal on move (t from heteroskedasticity-robust HC1 errors)
  and higher reversal in the top tercile of moves than in the bottom one. Descriptive only.
- R8 Quarter-end months (March, June, September, December), year-end (December) and the other
  eight months apart: per-trade gross and net, simple t of the per-trade net (sd ddof 1).
- R9 Combined book (descriptive, "sum of single sleeves" kind, PROCESS 8): the daily net of the
  EOM-1 proxy (1 unit ZN) plus the variant's daily net (1 unit), per window: mean, NW t, Sharpe;
  the daily correlation of the two in each window and pooled. The two never hold on the same
  session (R2), so joint-active correlation is undefined by construction.
- R10 Event-time path (PROCESS 2c, descriptive): mean cumulative long return of ZF and ZN from
  ME-5 to ME+5, each window, with one standard error.
"""

import json
import logging
import math
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from statistics import NormalDist
from typing import Any, Final

import numpy as np
import pandas as pd
from pandas.tseries.holiday import USFederalHolidayCalendar

from ustalpha.screen import CardResult, LegSpec, Window, dumps_rows, marks, run_card, treasury
from ustalpha.screen.reference import eom1_mtm
from ustalpha.screen.verdict import newey_west_t

LOG = logging.getLogger(__name__)
HERE: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r0-20261208"
SAMPLES: Final = ("development", "validation")
QUARTER_END_MONTHS: Final = (3, 6, 9, 12)
EOM_PROXY_DAYS: Final = 3
PATH_BEFORE: Final = 5
PATH_AFTER: Final = 5
DAYS_PER_YEAR: Final = 252
COLORS: Final = ("#257de0", "#f47230", "#00b894", "#7a7a7a", "#191919")

type SignalFn = Callable[[Window], pd.DataFrame]
type Interval = tuple[date, date]  # (entry session, exit session): held after entry..exit-1


# ------------------------------------------------------------------ calendar and clock (pure)


def month_ends(cal: Sequence[date]) -> list[date]:
    """Last session of each calendar month present in ``cal`` (ascending, R1)."""
    last: dict[tuple[int, int], date] = {}
    for d in sorted(cal):
        last[(d.year, d.month)] = d
    return sorted(last.values())


def reversal_intervals(cal: Sequence[date], hold: int) -> list[Interval]:
    """(ME, ME+hold) for every month whose exit session lies in ``cal`` (pure, R1, R3, R5).

    The last month of ``cal`` is treated as complete only if a later session exists; a month
    whose ME is the last session of ``cal`` (or within ``hold`` sessions of it) is dropped.
    """
    if hold < 1:
        msg = f"hold must be >= 1 session, got {hold}"
        raise ValueError(msg)
    days = sorted(cal)
    pos = {d: i for i, d in enumerate(days)}
    out: list[Interval] = []
    for me in month_ends(days):
        j = pos[me] + hold
        if j < len(days):
            out.append((me, days[j]))
    return out


def held_from_intervals(cal: Sequence[date], intervals: Iterable[Interval]) -> pd.Series:
    """1.0 on sessions held after their mark (entry <= s < exit for some interval), else 0.0."""
    days = sorted(cal)
    held = np.zeros(len(days), dtype=float)
    pos = {d: i for i, d in enumerate(days)}
    for entry, exit_ in intervals:
        if entry in pos and exit_ in pos and pos[exit_] > pos[entry]:
            held[pos[entry] : pos[exit_]] = 1.0
    return pd.Series(held, index=pd.Index(days))


def to_labels(held: pd.DataFrame) -> pd.DataFrame:
    """Date-labelled target: the position held after session s's mark is labelled s-1 (R3)."""
    days = list(held.index)
    labels = [days[0] - timedelta(days=1), *days[:-1]]
    return pd.DataFrame(held.to_numpy(dtype=float), index=pd.Index(labels), columns=held.columns)


def reversal_target(cal: Sequence[date], hold: int, root: str) -> pd.DataFrame:
    """Short ``root`` (-1 unit) from ME's mark to ME+hold's mark, every month (pure, R4)."""
    held = held_from_intervals(cal, reversal_intervals(cal, hold))
    return to_labels((-held).to_frame(root))


def calendar(w: Window, root: str) -> list[date]:
    """Marked sessions of ``root`` inside the window."""
    return list(marks.session_calendar(w.sample, root=root).index)


def reversal_signal(root: str, hold: int) -> SignalFn:
    """EOMREV-1 signal of one variant."""

    def signal(w: Window) -> pd.DataFrame:
        return reversal_target(calendar(w, root), hold, root)

    signal.__name__ = f"eomrev_{root.lower()}_{hold}"
    return signal


def federal_holidays(start: date, end: date) -> frozenset[date]:
    """US federal holidays (pandas ``USFederalHolidayCalendar``) between two dates."""
    days = USFederalHolidayCalendar().holidays(pd.Timestamp(start), pd.Timestamp(end))
    return frozenset(d.date() for d in days)


def last_business_weekday(year: int, month: int, holidays: frozenset[date]) -> date:
    """Last weekday of the month that is not a US federal holiday (R2 clean-month test)."""
    d = (pd.Timestamp(year=year, month=month, day=1) + pd.offsets.MonthEnd(0)).date()
    while d.weekday() >= 5 or d in holidays:
        d -= timedelta(days=1)
    return d


def unclean_months(cal: Sequence[date]) -> list[date]:
    """MEs earlier than the month's last federal business weekday (R2 diagnostic, R2a)."""
    ends = month_ends(cal)
    if not ends:
        return []
    hol = federal_holidays(date(ends[0].year, 1, 1), date(ends[-1].year, 12, 31))
    return [me for me in ends if me < last_business_weekday(me.year, me.month, hol)]


# ------------------------------------------------------------------ diagnostics


@dataclass(frozen=True, slots=True, kw_only=True)
class Variant:
    """One evaluated variant of the card."""

    role: str
    card_id: str
    root: str
    hold: int
    text: str

    @property
    def legs(self) -> dict[str, LegSpec]:
        """Harness legs."""
        return {self.root: treasury(self.root)}

    @property
    def signal(self) -> SignalFn:
        """Signal function."""
        return reversal_signal(self.root, self.hold)


def variants() -> list[Variant]:
    """H1, S1, S2 (R4)."""
    return [
        Variant(role="H1", card_id="EOMREV-1/H1/zf2", root="ZF", hold=2,
                text="-1 ZF from the ME mark to the ME+2 mark, every month"),
        Variant(role="S1", card_id="EOMREV-1/S1/zf1", root="ZF", hold=1,
                text="-1 ZF from the ME mark to the ME+1 mark, every month"),
        Variant(role="S2", card_id="EOMREV-1/S2/zn2", root="ZN", hold=2,
                text="-1 ZN from the ME mark to the ME+2 mark, every month"),
    ]  # fmt: skip


def two_sided_p(t: float) -> float:
    """Two-sided normal p of a t statistic (NaN in, NaN out)."""
    return 2 * (1 - NormalDist().cdf(abs(t))) if math.isfinite(t) else math.nan


def holm(ps: Mapping[str, float]) -> dict[str, float]:
    """Holm step-down adjusted p values (NaN p stays NaN and is not counted)."""
    finite = sorted((p, k) for k, p in ps.items() if math.isfinite(p))
    m = len(finite)
    out = dict.fromkeys(ps, math.nan)
    running = 0.0
    for i, (p, k) in enumerate(finite):
        running = max(running, min(1.0, (m - i) * p))
        out[k] = running
    return out


def trade_stats(trades: pd.DataFrame) -> dict[str, Any]:
    """Per-trade gross and net with a simple t of the net (sd ddof 1)."""
    n = len(trades)
    if n == 0:
        return {"trades": 0}
    net = trades["net_bp"].astype(float)
    sd = float(net.std(ddof=1)) if n > 1 else math.nan
    return {
        "trades": n,
        "gross_per_trade_bp": float(trades["gross_bp"].mean()),
        "net_per_trade_bp": float(net.mean()),
        "net_sum_bp": float(net.sum()),
        "t_net": float(net.mean() / (sd / math.sqrt(n))) if n > 1 and sd > 0 else math.nan,
        "hit_rate": float((net > 0).mean()),
    }


def month_split(trades: pd.DataFrame) -> dict[str, Any]:
    """R8: quarter-end, year-end and other months (by the entry session's month)."""
    month = pd.Series([d.month for d in trades["entry"]], index=trades.index)
    qe = month.isin(QUARTER_END_MONTHS)
    return {
        "quarter_end": trade_stats(trades.loc[qe]),
        "quarter_end_ex_december": trade_stats(trades.loc[qe & (month != 12)]),
        "year_end": trade_stats(trades.loc[month == 12]),
        "other_months": trade_stats(trades.loc[~qe]),
    }


def year_split(trades: pd.DataFrame) -> dict[str, Any]:
    """Per-trade statistics by the entry session's calendar year."""
    year = pd.Series([d.year for d in trades["entry"]], index=trades.index)
    return {str(y): trade_stats(trades.loc[year == y]) for y in sorted(set(year))}


def long_returns(sample: str, root: str) -> pd.Series:
    """Daily long return of ``root`` (yield bp per unit; roll gap or first row -> 0) by session."""
    m = marks.treasury_marks([root], sample=sample)
    return pd.Series(
        m["long_ret_bp"].fillna(0.0).to_numpy(dtype=float), index=pd.Index(m["session_date"])
    )


def eom_moves(ret: pd.Series, cal: Sequence[date], days: int = EOM_PROXY_DAYS) -> pd.Series:
    """R7: sum of the long return into ME-days+1 .. ME (the EOM-1 proxy's gross), by ME (pure)."""
    pos = {d: i for i, d in enumerate(ret.index)}
    vals = ret.to_numpy(dtype=float)
    out: dict[date, float] = {}
    for me in month_ends(cal):
        i = pos.get(me)
        if i is None or i - days + 1 < 1:
            continue
        out[me] = float(vals[i - days + 1 : i + 1].sum())
    return pd.Series(out, dtype=float)


def ols_hc1(y: np.ndarray, x: np.ndarray) -> dict[str, float]:
    """Slope, HC1 t and correlation of ``y`` on ``x`` with an intercept."""
    n = len(y)
    if n < 5 or float(np.var(x)) == 0:
        return {"n": n, "slope": math.nan, "t_hc1": math.nan, "corr": math.nan}
    xm = np.column_stack([np.ones(n), x])
    beta, *_ = np.linalg.lstsq(xm, y, rcond=None)
    e = y - xm @ beta
    inv = np.linalg.inv(xm.T @ xm)
    meat = xm.T @ (xm * (e**2)[:, None])
    cov = inv @ meat @ inv * n / (n - 2)
    return {
        "n": n,
        "intercept": float(beta[0]),
        "slope": float(beta[1]),
        "t_hc1": float(beta[1] / math.sqrt(cov[1, 1])),
        "corr": float(np.corrcoef(x, y)[0, 1]),
    }


def reversal_vs_move(trades: pd.DataFrame, move: pd.Series) -> dict[str, Any]:
    """R7: the trade's gross against the month's EOM move (same ME)."""
    gross = pd.Series(
        trades["gross_bp"].to_numpy(dtype=float), index=pd.Index(list(trades["entry"]))
    )
    j = pd.concat([gross.rename("rev"), move.rename("move")], axis=1, join="inner").dropna()
    out: dict[str, Any] = {"fit": ols_hc1(j["rev"].to_numpy(), j["move"].to_numpy())}
    if len(j) >= 6:
        q = pd.qcut(j["move"], 3, labels=["low", "mid", "high"])
        out["terciles"] = {
            str(k): {
                "n": len(g),
                "mean_move_bp": float(g["move"].mean()),
                "mean_reversal_gross_bp": float(g["rev"].mean()),
            }
            for k, g in j.groupby(q, observed=True)
        }
    up, down = j.loc[j["move"] > 0], j.loc[j["move"] <= 0]
    out["eom_rallied"] = {"n": len(up), "mean_reversal_gross_bp": _mean(up["rev"])}
    out["eom_sold_off"] = {"n": len(down), "mean_reversal_gross_bp": _mean(down["rev"])}
    out["mean_move_bp"] = _mean(j["move"])
    return out


def _mean(x: pd.Series) -> float:
    return float(x.mean()) if len(x) else math.nan


def combined_book(net: pd.Series, eom: pd.Series) -> dict[str, Any]:
    """R9: EOM-1 proxy + variant daily net (1 unit each), with the correlation of the two."""
    j = pd.concat([net.rename("rev"), eom.rename("eom")], axis=1, join="inner").fillna(0.0)
    both = j["rev"] + j["eom"]

    def stats(x: pd.Series) -> dict[str, float]:
        sd = float(x.std(ddof=1))
        return {
            "mean_daily_net_bp": float(x.mean()),
            "nw_t": newey_west_t(x),
            "sharpe_annual": float(x.mean()) / sd * math.sqrt(DAYS_PER_YEAR)
            if sd > 0
            else math.nan,
            "net_sum_bp": float(x.sum()),
        }

    joint = int(((j["rev"] != 0) & (j["eom"] != 0)).sum())
    return {
        "sessions": len(j),
        "corr_daily": float(j["rev"].corr(j["eom"])),
        "joint_nonzero_sessions": joint,
        "eom1_proxy": stats(j["eom"]),
        "variant": stats(j["rev"]),
        "combined": stats(both),
    }


def clean_month_sensitivity(trades: pd.DataFrame, unclean: Sequence[date]) -> dict[str, Any]:
    """R2 diagnostic: trades whose ME is the true last business weekday only."""
    keep = ~trades["entry"].isin(list(unclean))
    return {
        "dropped_mes": [d.isoformat() for d in unclean if d in set(trades["entry"])],
        "clean": trade_stats(trades.loc[keep]),
        "dropped": trade_stats(trades.loc[~keep]),
    }


def event_path(sample: str, root: str) -> dict[str, Any]:
    """R10: mean cumulative long return of ``root`` from ME-5 to ME+5 (bp per unit, +/- 1 se)."""
    from ustalpha.screen.windows import window  # noqa: PLC0415 - local to keep imports flat

    w = window(sample)
    ret = long_returns(sample, root)
    cal = [d for d in ret.index if w.contains(d)]
    pos = {d: i for i, d in enumerate(ret.index)}
    vals = ret.to_numpy(dtype=float)
    rows = []
    for me in month_ends(cal):
        i = pos[me]
        if (
            i - PATH_BEFORE < 1
            or i + PATH_AFTER >= len(vals)
            or not w.contains(ret.index[i + PATH_AFTER])
        ):
            continue
        seg = vals[i - PATH_BEFORE + 1 : i + PATH_AFTER + 1]
        rows.append(np.r_[0.0, np.cumsum(seg)])
    arr = np.array(rows)
    return {
        "offsets": list(range(-PATH_BEFORE, PATH_AFTER + 1)),
        "mean_cum_bp": arr.mean(axis=0).tolist(),
        "se_bp": (arr.std(axis=0, ddof=1) / math.sqrt(len(arr))).tolist(),
        "events": len(arr),
    }


# ------------------------------------------------------------------ the run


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


def holm_rows(
    items: Sequence[tuple[Variant, CardResult]],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Holm inside the card per window: summary and trial rows (finite values only)."""
    summary: dict[str, Any] = {}
    rows: list[dict[str, Any]] = []
    for sample in SAMPLES:
        ps = {v.card_id: two_sided_p(r.results[sample].verdict.nw_t_net) for v, r in items}
        adj = holm(ps)
        summary[sample] = {k: {"p_two_sided": ps[k], "p_holm": adj[k]} for k in ps}
        rows += [
            {
                "candidate_id": v.card_id,
                "run_id": RUN_ID,
                "sample": sample,
                "metric": "holm_p_net",
                "value": adj[v.card_id],
                "unit": "p",
                "n_obs": r.results[sample].verdict.sessions,
                "cost_id": r.results[sample].verdict.cost_id,
                "code": r.code,
                "status": "ok",
                "note": f"Holm over {len(items)} variants of EOMREV-1",
            }
            for v, r in items
            if math.isfinite(adj[v.card_id])
        ]
    return summary, rows


def diagnostics(v: Variant, r: CardResult) -> dict[str, Any]:
    """R2, R7-R9 for one variant, per window."""
    from ustalpha.screen.windows import window  # noqa: PLC0415

    out: dict[str, Any] = {}
    for s in SAMPLES:
        sim = r.results[s].simulation
        trades = sim.trades
        cal = calendar(window(s), v.root)
        zn_move = eom_moves(long_returns(s, "ZN"), cal)
        own_move = eom_moves(long_returns(s, v.root), cal)
        out[s] = {
            "trade_stats": trade_stats(trades),
            "by_year": year_split(trades),
            "months": month_split(trades),
            "reversal_vs_eom1_move": reversal_vs_move(trades, zn_move),
            "reversal_vs_own_move": reversal_vs_move(trades, own_move),
            "combined_with_eom1": combined_book(sim.daily["net_bp"], eom1_mtm(s)),
            "clean_months": clean_month_sensitivity(trades, unclean_months(cal)),
            "month_ends": len(month_ends(cal)),
        }
    pooled_net = pd.concat([r.results[s].simulation.daily["net_bp"] for s in SAMPLES])
    pooled_eom = pd.concat([eom1_mtm(s) for s in SAMPLES])
    out["pooled"] = {"combined_with_eom1": combined_book(pooled_net, pooled_eom)}
    return out


def run_all() -> dict[str, Any]:
    """Run every variant on development and validation; write results, trials and figures."""
    results: dict[str, Any] = {"variants": {}}
    rows: list[dict[str, Any]] = []
    items: list[tuple[Variant, CardResult]] = []
    for v in variants():
        LOG.info("running %s", v.card_id)
        res = run_card(v.signal, v.legs, v.card_id, run_id=RUN_ID)
        items.append((v, res))
        rows += res.trial_rows(note=f"b22 {v.role}: {v.text}")
        results["variants"][v.card_id] = {
            "role": v.role,
            "rule": v.text,
            **res.to_json(),
            "diagnostics": diagnostics(v, res),
        }
    summary, hrows = holm_rows(items)
    rows += hrows
    results["holm"] = summary
    paths = {f"{root}_{s}": event_path(s, root) for root in ("ZF", "ZN") for s in SAMPLES}
    results["event_path"] = paths
    results["_meta"] = {
        "run_id": RUN_ID,
        "batch": "research/signals/L0/batch_2026-12-08_b22_eomrev.md",
        "units": "yield bp per USD 3k DV01 unit; usd_per_day at 1 unit",
        "windows": {
            "development": "2010-06-07..2018-12-31",
            "validation": "2019-01-01..2022-12-31",
        },
        "eom1_reference": "ustalpha.screen.reference.eom_last3 (ZN, last three marked sessions)",
    }
    (HERE / "results.json").write_text(json.dumps(_clean(results), indent=1) + "\n")
    (HERE / "trials.jsonl").write_text(dumps_rows(rows))
    figures(items, paths)
    return results


def figures(items: Sequence[tuple[Variant, CardResult]], paths: Mapping[str, Any]) -> None:
    """Fig 1: cumulative daily net (variants, EOM-1 proxy, H1 + EOM-1). Fig 2: event path."""
    import matplotlib as mpl  # noqa: PLC0415 - plotting loaded only when figures are drawn

    mpl.use("Agg")
    import matplotlib.pyplot as plt  # noqa: PLC0415

    eom = pd.concat([eom1_mtm(s) for s in SAMPLES])
    fig, ax = plt.subplots(figsize=(10, 5.5))
    h1_net = None
    for k, (v, r) in enumerate(items):
        net = pd.concat([r.results[s].simulation.daily["net_bp"] for s in SAMPLES])
        if v.role == "H1":
            h1_net = net
        x = pd.to_datetime(pd.Index(net.index))
        lw = 1.6 if v.role == "H1" else 0.9
        ax.plot(x, net.cumsum().to_numpy(), lw=lw, color=COLORS[k], label=v.card_id)
    x = pd.to_datetime(pd.Index(eom.index))
    ax.plot(
        x, eom.cumsum().to_numpy(), lw=1.0, color=COLORS[3], label="EOM-1 proxy (+ZN, ME-3..ME)"
    )
    if h1_net is not None:
        comb = pd.concat([h1_net.rename("a"), eom.rename("b")], axis=1).fillna(0.0).sum(axis=1)
        xc = pd.to_datetime(pd.Index(comb.index))
        ax.plot(xc, comb.cumsum().to_numpy(), lw=1.0, ls="--", color=COLORS[4],
                label="EOM-1 proxy + H1")  # fmt: skip
    ax.axvline(date(2019, 1, 1), color="#666666", ls="--", lw=0.8)  # type: ignore[arg-type]  # dates are valid x values on a date axis
    ax.axhline(0, color="#191919", lw=0.5)
    ax.grid(alpha=0.2)
    ax.set_title("EOMREV-1: cumulative net (desk-v1), development | validation from 2019")
    ax.set_xlabel("session date")
    ax.set_ylabel("cumulative net, yield bp (USD 3k DV01 units)")
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(HERE / "fig1_cumulative_net.png", dpi=110)
    plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(11, 4.8), sharey=True)
    for ax, s in zip(axes, SAMPLES, strict=True):
        for j, root in enumerate(("ZF", "ZN")):
            p = paths[f"{root}_{s}"]
            xo = np.array(p["offsets"])
            y, se = np.array(p["mean_cum_bp"]), np.array(p["se_bp"])
            ax.plot(xo, y, color=COLORS[j], lw=1.6, label=f"{root} long ({p['events']} months)")
            ax.fill_between(xo, y - se, y + se, color=COLORS[j], alpha=0.12, lw=0)
        ax.axvspan(-EOM_PROXY_DAYS, 0, color="#00b894", alpha=0.08)
        ax.axvspan(0, 2, color="#f47230", alpha=0.08)
        ax.axhline(0, color="#191919", lw=0.5)
        ax.grid(alpha=0.2)
        ax.set_title(s)
        ax.set_xlabel("sessions relative to ME (green: EOM-1 hold; orange: H1 short)")
    axes[0].set_ylabel("mean cumulative long return, yield bp per unit (+/- 1 se)")
    axes[1].legend(fontsize=8)
    fig.suptitle("Futures around the month-end mark (gross, before cost)")
    fig.tight_layout()
    fig.savefig(HERE / "fig2_event_path.png", dpi=110)
    plt.close(fig)


def main() -> None:
    """Run the screen and log a one-line summary per variant."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    res = run_all()
    for cid, v in res["variants"].items():
        d, val = v["samples"]["development"], v["samples"]["validation"]
        LOG.info(
            "%s l0=%s book=%s dev t=%s net/tr=%s | val t=%s net/tr=%s",
            cid, v["l0_passed"], v["book_candidate"], d["nw_t_net"], d["net_per_trade_bp"],
            val["nw_t_net"], val["net_per_trade_bp"],
        )  # fmt: skip


if __name__ == "__main__":
    main()
