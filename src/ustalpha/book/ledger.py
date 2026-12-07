"""Sleeve ledger: daily net P&L per sleeve, its statistics, and the BOOK admission rule.

Units: every P&L is yield bp per USD 3k DV01 unit (a basket counts USD 3k DV01 on every leg),
net of the decision cost of the sleeve's study. A trade is booked on its exit session and is active
on every session from entry through exit (the COMBO-1 convention, ``ustalpha.combo.panel``).

Two views of each sleeve. The book view (``sleeve_daily``) books every trade on its exit session
and labels the session by the calendar window it falls in. The admission view
(``study_window_daily``, ledger v1.1, F7 of ``research/book/review_agy/REVIEW.md``) keeps each
trade in the window its study assigned (decision-date windows), so a development hold that exits
after the development end stays development; admission statistics use this view.

Windows come from ``configs/holdouts.toml``. Only the development and validation windows feed the
ledger. A holdout that has already been run may be carried as a separate ``holdout_spent`` window
that never enters admission; every other declared window (unrun holdouts, forward windows,
calibration and ``seen`` spans) is forbidden, and a trade that touches one raises
``HoldoutLeakError`` (research/BOOK_2026-12-07.md, section 2).
"""

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date

import numpy as np
import pandas as pd

DEVELOPMENT = "development"
VALIDATION = "validation"
HOLDOUT_SPENT = "holdout_spent"
ADMISSION_WINDOWS = (DEVELOPMENT, VALIDATION)

# Keys of configs/holdouts.toml whose decision holdout has been run once, from the holdout ledger
# research/signals/HOLDOUTS.md (rows 1-11, read 2026-12-07 after the Antigravity re-audit): AUC-1b
# (auc1), EOM-1, FOMC-1, SEAS-1b (seas1), OFI-1b (ofi1), SEAS-2c (seas2), ONI-1, OPS-1 H1 and R1
# (ops1), EMR-1, INTRA-2 (its holdout A) and INTRA-1 (holdout A). Only the key's ``holdout`` span
# counts as spent; its other spans (holdout_b, forward, calibration) stay forbidden.
RUN_HOLDOUTS = frozenset(
    {"auc1", "eom1", "fomc1", "seas1", "ofi1", "seas2", "oni1", "ops1", "emr1", "intra2", "intra1"}
)

TRADE_COLUMNS = ("entry_day", "exit_day", "gross_bp", "net_bp")

type Span = tuple[date, date]


class HoldoutLeakError(ValueError):
    """A trade touches a holdout or forward window that has not been run."""


@dataclass(frozen=True, slots=True, kw_only=True)
class WindowSet:
    """The windows of one ``configs/holdouts.toml`` section as the ledger may use them."""

    key: str
    development: Span
    validation: Span
    forbidden: tuple[Span, ...]
    spent_holdout: Span | None = None

    def label(self, day: date) -> str | None:
        """Ledger window of a session date, or ``None`` outside every usable window."""
        if any(a <= day <= b for a, b in self.forbidden):
            return None
        for name, (a, b) in self.usable().items():
            if a <= day <= b:
                return name
        return None

    def usable(self) -> dict[str, Span]:
        """Usable windows by ledger name; the spent holdout only when one exists."""
        spans = {DEVELOPMENT: self.development, VALIDATION: self.validation}
        if self.spent_holdout is not None:
            spans[HOLDOUT_SPENT] = self.spent_holdout
        return spans


def _span(value: object, label: str) -> Span:
    if not (isinstance(value, list) and len(value) == 2 and all(isinstance(v, str) for v in value)):
        msg = f"{label} must be a list of two ISO dates"
        raise ValueError(msg)
    start, end = date.fromisoformat(value[0]), date.fromisoformat(value[1])
    if start > end:
        msg = f"{label} starts after it ends"
        raise ValueError(msg)
    return start, end


def window_set(key: str, section: Mapping[str, object], *, holdout_run: bool) -> WindowSet:
    """Parse one holdouts.toml section.

    Development and validation are required. With ``holdout_run`` the ``holdout`` span becomes the
    spent holdout; every other date span (and ``holdout`` itself when it has not been run) is
    forbidden. Development and validation must not overlap a forbidden span.
    """
    if DEVELOPMENT not in section or VALIDATION not in section:
        msg = f"[{key}] needs development and validation windows"
        raise ValueError(msg)
    development = _span(section[DEVELOPMENT], f"[{key}].development")
    validation = _span(section[VALIDATION], f"[{key}].validation")
    forbidden: list[Span] = []
    spent: Span | None = None
    for name, value in section.items():
        if name in ADMISSION_WINDOWS or not isinstance(value, list):
            continue
        span = _span(value, f"[{key}].{name}")
        if name == "holdout" and holdout_run:
            spent = span
        else:
            forbidden.append(span)
    if holdout_run and spent is None:
        msg = f"[{key}] is marked as run but declares no holdout"
        raise ValueError(msg)
    for a, b in forbidden:
        for name, (c, d) in ((DEVELOPMENT, development), (VALIDATION, validation)):
            if a <= d and c <= b:
                msg = f"[{key}].{name} overlaps a forbidden window {a}..{b}"
                raise ValueError(msg)
    return WindowSet(
        key=key,
        development=development,
        validation=validation,
        forbidden=tuple(forbidden),
        spent_holdout=spent,
    )


def check_no_forbidden(trades: pd.DataFrame, windows: WindowSet) -> None:
    """Raise ``HoldoutLeakError`` if any trade's entry-to-exit interval touches a forbidden span."""
    entry, exit_day = trades["entry_day"], trades["exit_day"]
    for a, b in windows.forbidden:
        touched = entry.le(b) & exit_day.ge(a)
        if touched.any():
            first = trades.loc[touched, ["entry_day", "exit_day"]].iloc[0].to_list()
            msg = (
                f"[{windows.key}] {int(touched.sum())} trade(s) touch the unrun window "
                f"{a}..{b}, first {first}"
            )
            raise HoldoutLeakError(msg)


def covered_sessions(
    sessions: pd.Index[date],
    windows: WindowSet,
    *,
    start: date | None = None,
    include_spent: bool = False,
) -> pd.Series[str]:
    """Window label of every covered session: inside a usable window and on or after ``start``."""
    names = [DEVELOPMENT, VALIDATION] + ([HOLDOUT_SPENT] if include_spent else [])
    labels = pd.Series(pd.NA, index=sessions, dtype="str")
    for name in names:
        span = windows.usable().get(name)
        if span is None:
            continue
        inside = (sessions >= span[0]) & (sessions <= span[1])
        if start is not None:
            inside &= sessions >= start
        labels[inside] = name
    for a, b in windows.forbidden:
        if labels[(sessions >= a) & (sessions <= b)].notna().any():
            msg = f"[{windows.key}] a covered session lies in the forbidden window {a}..{b}"
            raise HoldoutLeakError(msg)
    return labels.dropna()


def sleeve_daily(
    trades: pd.DataFrame,
    sessions: pd.Index[date],
    windows: WindowSet,
    *,
    start: date | None = None,
    include_spent: bool = False,
) -> pd.DataFrame:
    """Daily gross and net yield bp per USD 3k DV01 unit on the sleeve's covered sessions.

    ``trades`` has ``entry_day``, ``exit_day`` (session dates), ``gross_bp`` (may be missing) and
    ``net_bp``. P&L is booked on the exit session; a covered session without an exit is a flat
    zero. Columns: ``window``, ``gross_bp``, ``net_bp``, ``n_trades``, ``active``. The index holds
    only covered sessions; no value is produced on a forbidden date.
    """
    _validate(trades, sessions, windows)
    labels = covered_sessions(sessions, windows, start=start, include_spent=include_spent)
    exit_day = trades["exit_day"]
    if not exit_day.isin(labels.index).all():
        bad_exit = exit_day[~exit_day.isin(labels.index)].iloc[0]
        msg = f"[{windows.key}] a trade exits outside the covered windows on {bad_exit}"
        raise ValueError(msg)

    return _booked(trades, sessions, labels)


def _validate(trades: pd.DataFrame, sessions: pd.Index[date], windows: WindowSet) -> None:
    """Shared input checks of ``sleeve_daily`` and ``study_window_daily``."""
    missing = set(TRADE_COLUMNS) - set(trades.columns)
    if missing:
        msg = f"trades are missing columns {sorted(missing)}"
        raise ValueError(msg)
    if sessions.empty or not sessions.is_unique or not sessions.is_monotonic_increasing:
        msg = "the session calendar must be nonempty, unique and ascending"
        raise ValueError(msg)
    check_no_forbidden(trades, windows)
    if not np.isfinite(trades["net_bp"].to_numpy(dtype=float)).all():
        msg = "trade net P&L must be finite"
        raise ValueError(msg)
    entry, exit_day = trades["entry_day"], trades["exit_day"]
    if not (entry.isin(sessions) & exit_day.isin(sessions)).all():
        bad = trades.loc[~(entry.isin(sessions) & exit_day.isin(sessions)), TRADE_COLUMNS[:2]]
        msg = f"trade dates must be sessions of the calendar, first {bad.iloc[0].to_list()}"
        raise ValueError(msg)
    if not entry.le(exit_day).all():
        msg = "every trade must exit on or after its entry"
        raise ValueError(msg)


def open_trades(trades: pd.DataFrame, sessions: pd.Index[date]) -> pd.Series[int]:
    """Number of trades open on each session (entry through exit, both included)."""
    changes = np.zeros(len(sessions) + 1, dtype=np.int64)
    np.add.at(changes, sessions.get_indexer(pd.Index(trades["entry_day"])), 1)
    np.add.at(changes, sessions.get_indexer(pd.Index(trades["exit_day"])) + 1, -1)
    return pd.Series(changes.cumsum()[:-1], index=sessions, name="open_trades")


def _booked(trades: pd.DataFrame, sessions: pd.Index[date], labels: pd.Series[str]) -> pd.DataFrame:
    """P&L of ``trades`` booked on exit sessions, on the sessions of ``labels`` (index)."""
    grouped = trades.groupby("exit_day")
    daily = pd.DataFrame(
        {
            "gross_bp": grouped["gross_bp"].sum(min_count=1),
            "net_bp": grouped["net_bp"].sum(),
            "n_trades": grouped["net_bp"].size(),
        }
    )
    active = open_trades(trades, sessions).gt(0)
    out = daily.reindex(labels.index)
    has_exit = out["n_trades"].notna()
    out = out.assign(
        net_bp=out["net_bp"].fillna(0.0),
        gross_bp=out["gross_bp"].where(has_exit | out["gross_bp"].notna(), 0.0),
        n_trades=out["n_trades"].fillna(0).astype(np.int64),
        active=active.reindex(labels.index).astype(bool),
        window=labels,
    )
    out.index.name = "session_date"
    return out.loc[:, ["window", "gross_bp", "net_bp", "n_trades", "active"]]


def study_window_daily(
    trades: pd.DataFrame,
    sessions: pd.Index[date],
    windows: WindowSet,
    *,
    start: date | None = None,
    include_spent: bool = False,
) -> pd.DataFrame:
    """Admission view: each trade stays in its study's window (``study_window``), booked on exit.

    For each usable window w the rows are w's covered calendar sessions plus the exit sessions of
    w's trades that fall after (or before) them: a development hold decided in December that exits
    in January adds that January session to development. Such a session then appears once per
    window (the index is not unique), and each row carries only the P&L and activity of its own
    window's trades. Same columns as ``sleeve_daily``.
    """
    if "study_window" not in trades.columns:
        msg = "trades need a study_window column for the admission view"
        raise ValueError(msg)
    _validate(trades, sessions, windows)
    names = [DEVELOPMENT, VALIDATION] + ([HOLDOUT_SPENT] if include_spent else [])
    unknown = set(trades["study_window"]) - set(names)
    if unknown:
        msg = f"[{windows.key}] trades carry study windows {sorted(unknown)} outside {names}"
        raise ValueError(msg)
    labels = covered_sessions(sessions, windows, start=start, include_spent=include_spent)
    parts = []
    for name in names:
        own = trades.loc[trades["study_window"].eq(name)]
        days = set(labels.index[labels.eq(name)]) | set(own["exit_day"])
        if not days:
            continue
        index = pd.Index(sorted(days), name="session_date")
        parts.append(_booked(own, sessions, pd.Series(name, index=index, dtype="str")))
    return pd.concat(parts)


def nw_lag(n: int) -> int:
    """Bartlett lag floor(4 (T/100)^(2/9)), at least 2."""
    lag: int = math.floor(4 * (n / 100) ** (2 / 9))
    return max(2, lag)


def nw_t(values: Sequence[float] | pd.Series[float] | np.ndarray) -> float:
    """Newey-West t of the mean with Bartlett weights and ``nw_lag``; NaN under 10 observations."""
    v = np.asarray(values, dtype=float)
    v = v[np.isfinite(v)]
    n = len(v)
    if n < 10:
        return math.nan
    lag = nw_lag(n)
    e = v - v.mean()
    s = float(e @ e) / n
    for k in range(1, min(lag, n - 1) + 1):
        s += 2 * (1 - k / (lag + 1)) * float(e[k:] @ e[:-k]) / n
    return float(v.mean() / math.sqrt(s / n)) if s > 0 else math.nan


def year_share(net: pd.Series[float]) -> tuple[float, int | None]:
    """Largest share of the total net from one calendar year, and that year.

    The share is the year's summed net divided by the total summed net; it is NaN when the total
    is not positive (no positive net to share out). It can exceed 1 when other years lose.
    """
    v = net.dropna()
    if v.empty:
        return math.nan, None
    by_year = v.groupby([day.year for day in v.index]).sum()
    total = float(by_year.sum())
    if total <= 0:
        return math.nan, None
    years = [int(str(year)) for year in by_year.index]
    position = int(np.argmax(by_year.to_numpy(dtype=float)))
    return float(by_year.iloc[position]) / total, years[position]


@dataclass(frozen=True, slots=True, kw_only=True)
class SleeveStats:
    """Daily statistics of one sleeve in one window (yield bp per USD 3k DV01 unit)."""

    sessions: int
    active: int
    trades: int
    mean_bp: float
    sd_bp: float
    sharpe: float
    nw_t: float
    mean_ex_best5_bp: float
    year_share: float
    top_year: int | None


def sleeve_stats(daily: pd.DataFrame) -> SleeveStats:
    """Statistics of a ``sleeve_daily`` frame (or a slice of it): annualised Sharpe uses sqrt(252).

    ``mean_ex_best5_bp`` drops the five largest daily nets and averages the remaining sessions.
    """
    net = daily["net_bp"].astype(float)
    n = int(net.notna().sum())
    if n == 0:
        return SleeveStats(
            sessions=0,
            active=0,
            trades=0,
            mean_bp=math.nan,
            sd_bp=math.nan,
            sharpe=math.nan,
            nw_t=math.nan,
            mean_ex_best5_bp=math.nan,
            year_share=math.nan,
            top_year=None,
        )
    values = net.dropna().to_numpy()
    mean = float(values.mean())
    sd = float(values.std(ddof=1)) if n > 1 else math.nan
    ex_best = np.sort(values)[:-5]
    share, top = year_share(net)
    return SleeveStats(
        sessions=n,
        active=int(daily["active"].astype(bool).sum()),
        trades=int(daily["n_trades"].sum()),
        mean_bp=mean,
        sd_bp=sd,
        sharpe=mean / sd * math.sqrt(252) if sd > 0 else math.nan,
        nw_t=nw_t(values),
        mean_ex_best5_bp=float(ex_best.mean()) if len(ex_best) else math.nan,
        year_share=share,
        top_year=top,
    )


def correlations(wide: pd.DataFrame, *, min_obs: int = 250) -> pd.DataFrame:
    """Pairwise Pearson correlation of daily net on shared dates (both sleeves covered).

    Flat zeros count as observations. Pairs with fewer than ``min_obs`` shared sessions are NaN.
    """
    return wide.astype(float).corr(min_periods=min_obs)


@dataclass(frozen=True, slots=True, kw_only=True)
class Thresholds:
    """Admission thresholds of BOOK section 2."""

    min_dev_t: float = 1.0
    max_year_share: float = 0.40  # pooled development + validation
    max_dev_year_share: float = 0.40  # development alone (ledger v1.1, F9)
    max_val_year_share: float = 0.60  # validation alone: four years, so 25% is a uniform year
    max_corr: float = 0.30


HOLDOUT_FAILED = "failed"
HOLDOUT_STATUSES = frozenset({HOLDOUT_FAILED, "passed", "watch", "read"})
HOLDOUT_CHECK = "holdout spent and failed"
FAMILY_CHECK = "holds the trades of a failed-holdout sleeve (only its complement may enter)"


@dataclass(frozen=True, slots=True, kw_only=True)
class HoldoutEvidence:
    """The result of a decision holdout already run on a sleeve (``research/signals/HOLDOUTS.md``).

    ``status``: ``failed`` (the rule's holdout, or the holdout of a rule trading the same trades,
    was run and failed its gate: the sleeve is excluded), ``passed`` (gate passed), ``watch``
    (positive but below the validation gate) or ``read`` (an exploratory re-read, not a decision).
    Only ``failed`` affects admission; every other status is reported and never used.
    """

    status: str
    nw_t: float | None
    verdict: str
    source: str
    note: str = ""

    def __post_init__(self) -> None:
        if self.status not in HOLDOUT_STATUSES:
            msg = f"unknown holdout status {self.status!r}"
            raise ValueError(msg)


@dataclass(frozen=True, slots=True, kw_only=True)
class Candidate:
    """One sleeve's inputs to the admission rule."""

    name: str
    development: SleeveStats
    validation: SleeveStats
    pooled_year_share: float
    mechanism: bool
    preregistered: bool
    holdout: HoldoutEvidence | None = None
    contains: tuple[str, ...] = ()  # sleeves whose every trade is also a trade of this sleeve


@dataclass(frozen=True, slots=True, kw_only=True)
class Admission:
    """Outcome of the admission rule for one sleeve."""

    name: str
    order: int
    admitted: bool
    failed: tuple[str, ...]
    max_corr_with_admitted: float | None = None
    corr_partner: str | None = None
    notes: tuple[str, ...] = field(default_factory=tuple)


def standalone_failures(
    candidate: Candidate, thresholds: Thresholds, failed_holdouts: frozenset[str] = frozenset()
) -> list[str]:
    """Names of the BOOK section 2 checks a sleeve fails on its own (before correlation).

    ``failed_holdouts`` names the sleeves whose decision holdout failed; a sleeve that contains
    the trades of one of them fails the family check (ledger v1.1, F1): such a sleeve may enter
    only as its complement, built and judged as a sleeve of its own.
    """
    dev, val = candidate.development, candidate.validation
    failed_holdout = candidate.holdout is not None and candidate.holdout.status == HOLDOUT_FAILED
    checks = {
        HOLDOUT_CHECK: not failed_holdout,
        FAMILY_CHECK: not set(candidate.contains) & failed_holdouts,
        "mechanism": candidate.mechanism,
        "pre-registered rule": candidate.preregistered,
        "dev mean > 0": dev.mean_bp > 0,
        "val mean > 0": val.mean_bp > 0,
        f"dev NW t >= {thresholds.min_dev_t:g}": dev.nw_t >= thresholds.min_dev_t,
        "dev mean ex best 5 > 0": dev.mean_ex_best5_bp > 0,
        "val mean ex best 5 > 0": val.mean_ex_best5_bp > 0,
        f"no year > {thresholds.max_year_share:.0%} of net": (
            candidate.pooled_year_share <= thresholds.max_year_share
        ),
        f"no year > {thresholds.max_dev_year_share:.0%} of dev net": (
            dev.year_share <= thresholds.max_dev_year_share
        ),
        f"no year > {thresholds.max_val_year_share:.0%} of val net": (
            val.year_share <= thresholds.max_val_year_share
        ),
    }
    return [name for name, ok in checks.items() if not ok]


def admit(
    candidates: Sequence[Candidate], corr: pd.DataFrame, thresholds: Thresholds | None = None
) -> list[Admission]:
    """Apply the admission rule in order of development NW t, highest first.

    A sleeve is admitted when it passes every standalone check and its correlation with each
    sleeve already admitted is below ``max_corr`` (a pair without enough shared sessions has a NaN
    correlation, does not block, and is noted). The correlation failure is recorded whether or not
    a standalone check also failed. Returns one ``Admission`` per candidate in evaluation order.
    """
    limits = thresholds or Thresholds()
    names = [c.name for c in candidates]
    if len(set(names)) != len(names):
        msg = "candidate names must be unique"
        raise ValueError(msg)
    unknown = {n for c in candidates for n in c.contains} - set(names)
    if unknown:
        msg = f"contained sleeves are not candidates: {sorted(unknown)}"
        raise ValueError(msg)
    failed_holdouts = frozenset(
        c.name for c in candidates if c.holdout is not None and c.holdout.status == HOLDOUT_FAILED
    )
    ranked = sorted(
        candidates,
        key=lambda c: -c.development.nw_t if math.isfinite(c.development.nw_t) else math.inf,
    )
    admitted: list[str] = []
    results: list[Admission] = []
    for order, candidate in enumerate(ranked, start=1):
        failed = standalone_failures(candidate, limits, failed_holdouts)
        notes: list[str] = []
        partner: str | None = None
        worst: float | None = None
        for other in admitted:
            matrix = corr.to_numpy(dtype=np.float64)
            value = (
                float(matrix[corr.index.get_loc(candidate.name), corr.columns.get_loc(other)])
                if candidate.name in corr.index and other in corr.columns
                else math.nan
            )
            if not math.isfinite(value):
                notes.append(f"no correlation with {other} (too few shared sessions)")
                continue
            if worst is None or value > worst:
                worst, partner = value, other
        if worst is not None and worst >= limits.max_corr:
            failed.append(f"corr with admitted < {limits.max_corr:g}")
        ok = not failed
        if ok:
            admitted.append(candidate.name)
        results.append(
            Admission(
                name=candidate.name,
                order=order,
                admitted=ok,
                failed=tuple(failed),
                max_corr_with_admitted=worst,
                corr_partner=partner,
                notes=tuple(notes),
            )
        )
    return results
