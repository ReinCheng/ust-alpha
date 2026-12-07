#!/usr/bin/env python3
"""Build the BOOK sleeve ledger and the version-1 book (research/BOOK_2026-12-07.md, step 1).

Run with USTALPHA_DATA_DIR set to the local data tree (study extracts, the COMBO-1 panel and the
private desk table):
    USTALPHA_DATA_DIR=~/Desktop/ust-alpha/data uv run --locked python scripts/build_book_ledger.py

For every signal in research/signals/registry.toml and in_study.toml, and each frozen rule variant a
FINAL or round-2 report names, this writes a daily net P&L stream (yield bp per USD 3k DV01 unit,
decision cost at USD 3k DV01 per order, booked on the exit session) on the development and
validation windows of configs/holdouts.toml, computes the BOOK section 2 statistics and admission,
and builds the section 3 version-1 book on the admitted sleeves.

Version 1.1 (section 7b, after research/book/review_agy/REVIEW.md; RESPONSE.md there): admission
statistics keep each trade in its study's window, the family rule covers sub-sleeves, only
pre-registered primary/H1/H2 rules can enter, per-window year shares, coverage from the window start,
Schafer-Strimmer correlation, validation scored with development-sd weights, DV01 per order.

Local outputs (never committed): $USTALPHA_DATA_DIR/book/v1/{daily_streams,admission_streams,
correlation,book_daily}.
Committed outputs (aggregates only): research/book/ledger.json and research/book/ledger.md.
Pass --mtm-report to compare exit booking with daily marks from the frozen study extracts. The
comparison writes only research/book/mtm/REPORT.md. The desk cost per order is never published.
"""

import argparse
import json
import logging
import math
import os
import re
import runpy
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Final

import numpy as np
import pandas as pd

from ustalpha.book.build import (
    Book,
    build_book,
    calendar_windows,
    leave_one_out,
    shared_contract_sessions,
)
from ustalpha.book.ledger import (
    ADMISSION_WINDOWS,
    DEVELOPMENT,
    FAMILY_CHECK,
    HOLDOUT_CHECK,
    HOLDOUT_SPENT,
    RUN_HOLDOUTS,
    VALIDATION,
    Admission,
    Candidate,
    HoldoutEvidence,
    SleeveStats,
    WindowSet,
    admit,
    correlations,
    covered_sessions,
    nw_t,
    open_trades,
    sleeve_daily,
    sleeve_stats,
    study_window_daily,
    window_set,
    year_share,
)
from ustalpha.book.mtm import MarkUnavailableError
from ustalpha.book.mtm_replay import Marking, replay_sleeve
from ustalpha.book.mtm_sources import DURATION
from ustalpha.combo.panel import align_trades, cme_sessions
from ustalpha.config import CONFIG_DIR, DATA_DIR, REPO_ROOT
from ustalpha.data.gsw import load_gsw_curve
from ustalpha.eval import desk_cost
from ustalpha.studies import eom1, fomc1

LOG = logging.getLogger("book_ledger")
SIGNALS = REPO_ROOT / "research" / "signals"
OUT_PUBLIC = REPO_ROOT / "research" / "book"
OUT_LOCAL = DATA_DIR / "book" / "v1"
PANEL = DATA_DIR / "combo1" / "daily_pnl.parquet"
K = desk_cost.DECISION_K
SESSIONS = cme_sessions()
BOOK_SPLIT = date(2019, 1, 1)
BOOK_FIRST = date(2010, 6, 7)
BOOK_LAST = date(2022, 12, 31)
# OPS-1 README section 6: in March 2020 the Desk announced schedules day by day (ledger v1.1, F2).
OPS1_DAILY_SCHEDULE: Final = (date(2020, 3, 12), date(2020, 4, 30))


# ---------------------------------------------------------------- sleeve records


@dataclass(slots=True, kw_only=True)
class Sleeve:
    """One sleeve: its rule identity, windows, decision cost and trades (or a daily frame)."""

    name: str
    signal: str
    variant: str
    window_key: str
    roots: tuple[str, ...]
    cost_id: str
    preregistered: bool
    selection: str
    source: str
    trades: pd.DataFrame | None = None
    daily: pd.DataFrame | None = None
    start: date | None = None
    published: dict[str, tuple[float, int]] = field(default_factory=dict)
    reconciled: dict[str, Any] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    legs: int | None = None  # orders' legs per trade (DV01 accounting); None: one per root
    contains: tuple[str, ...] = ()  # sleeves whose every trade is a trade of this one
    replay_trades: pd.DataFrame | None = None  # trades to reconcile, when exclusions apply

    def legs_per_trade(self) -> int:
        """Legs a trade of this sleeve holds at the same time (each at the unit DV01)."""
        return self.legs if self.legs is not None else len(self.roots)


@dataclass(frozen=True, slots=True, kw_only=True)
class Skip:
    """A rule variant left out of the ledger, and why."""

    name: str
    signal: str
    variant: str
    reason: str
    published: str


def _d(values: Any) -> pd.Series:
    return pd.to_datetime(pd.Series(values).astype(str), format="ISO8601").dt.date


def _snap(days: pd.Series, *, forward: bool) -> pd.Series:
    """Map dates onto the session calendar: next session (forward) or previous session."""
    ordinals = np.array([d.toordinal() for d in SESSIONS])
    x = np.array([d.toordinal() for d in days])
    if forward:
        ix = np.searchsorted(ordinals, x, side="left")
    else:
        ix = np.searchsorted(ordinals, x, side="right") - 1
    if (ix < 0).any() or (ix >= len(SESSIONS)).any():
        msg = "a date falls outside the session calendar"
        raise ValueError(msg)
    return pd.Series(SESSIONS.take(ix), index=days.index)


def _next_session(days: pd.Series) -> pd.Series:
    """The session after each date (overnight trades decided on ``day`` belong to the next one)."""
    ordinals = np.array([d.toordinal() for d in SESSIONS])
    ix = np.searchsorted(ordinals, [d.toordinal() for d in days], side="right")
    return pd.Series(SESSIONS.take(ix), index=days.index)


def _arr(values: Any, n: int) -> np.ndarray:
    a = values.to_numpy() if isinstance(values, (pd.Series, pd.Index)) else np.asarray(values)
    return np.full(n, a.item(), dtype=object) if a.ndim == 0 else a


def trades_frame(
    entry: Any, exit_day: Any, gross: Any, net: Any, window: Any, *, snap: bool = True,
    source: pd.DataFrame | None = None,
) -> pd.DataFrame:  # fmt: skip
    """Normalise a study's trades: session dates, yield bp per USD 3k DV01 unit, study window."""
    n = len(_arr(entry, 0))
    frame = pd.DataFrame(
        {
            "entry_day": _d(_arr(entry, n)).to_numpy(),
            "exit_day": _d(_arr(exit_day, n)).to_numpy(),
            "gross_bp": pd.to_numeric(pd.Series(_arr(gross, n)), errors="coerce").to_numpy(),
            "net_bp": pd.to_numeric(pd.Series(_arr(net, n)), errors="coerce").to_numpy(),
            "study_window": pd.Series(_arr(window, n)).astype(str).to_numpy(),
        }
    )
    if snap:
        moved = ~frame["entry_day"].isin(SESSIONS) | ~frame["exit_day"].isin(SESSIONS)
        frame["entry_day"] = _snap(frame["entry_day"], forward=True)
        frame["exit_day"] = _snap(frame["exit_day"], forward=False)
        frame["exit_day"] = frame[["entry_day", "exit_day"]].max(axis=1)
        frame.attrs["snapped"] = int(moved.sum())
    if source is None:
        return frame
    details = source.drop(columns="window", errors="ignore").reset_index(drop=True)
    joined = frame.join(details.add_prefix("study_"))
    joined.attrs.update(frame.attrs)
    return joined


def keep_windows(trades: pd.DataFrame, *, holdout: bool = False) -> pd.DataFrame:
    """Rows the study labels development or validation (and its spent holdout when asked)."""
    keep = {DEVELOPMENT, VALIDATION} | ({"holdout"} if holdout else set())
    out = trades.loc[trades["study_window"].isin(keep)].copy()
    return out.assign(
        study_window=out["study_window"].replace({"holdout": HOLDOUT_SPENT}),
    )


def order_bp(costs: Mapping[str, desk_cost.DeskCost], root: str) -> float:
    """Desk cost of one order of USD 3k DV01 on ``root``, yield bp (never printed)."""
    return costs[root].order_cost_bp(K)


def published(
    signal: str, metric_re: str, study: str | None = None
) -> dict[str, tuple[float, int]]:
    """Development and validation value of a decision.json metric matching ``metric_re``.

    With ``study`` the row of that study wins; otherwise (or if it has none) the first row.
    """
    path = SIGNALS / signal / "decision.json"
    if not path.exists():
        return {}
    out: dict[str, tuple[float, int]] = {}
    own: dict[str, tuple[float, int]] = {}
    for m in json.loads(path.read_text()).get("metrics", []):
        if m.get("sample") in ADMISSION_WINDOWS and re.fullmatch(metric_re, m.get("metric", "")):
            value = (float(m["value"]), int(m.get("n_obs") or 0))
            out.setdefault(m["sample"], value)
            if study is not None and m.get("study") == study:
                own.setdefault(m["sample"], value)
    return out | own


def sig_json(path: str) -> Any:
    """Read a committed JSON file under research/signals."""
    return json.loads((SIGNALS / path).read_text())


def sig_csv(path: str) -> pd.DataFrame:
    """Read a committed CSV file under research/signals."""
    return pd.read_csv(SIGNALS / path)


# ---------------------------------------------------------------- sources: COMBO-1 panel


PANEL_RULES = {
    # panel rule: (signal, variant, window key, roots, preregistered, selection). Ledger v1.1 (F3):
    # preregistered only for a study's pre-registered primary/H1/H2 rule; round-2 picks and
    # post-hoc variants are False (kept for information, never admitted).
    "FOMC-1 H1": ("FOMC-1", "FOMC-1/H1/base", "fomc1", ("ZN",), True, "registered H1"),
    "EOM-1": ("EOM-1", "EOM-1/H1/base (ZN)", "eom1", ("ZN",), True, "registered H1"),
    "OFI-1b": (
        "OFI-1",
        "OFI-1/OFI1b/v01",
        "ofi1",
        ("ZF",),
        False,
        "round-2 pick chosen on development (validation veto); holdout run 2026-12-02",
    ),
    "AUC-1": ("AUC-1", "AUC-1/H1/base", "auc1", ("ZF", "ZN", "ZB", "UB"), True, "registered H1"),
    "GK-112C": (
        "GK-112C",
        "GK-112/C/gemini-basket",
        "gk112",
        ("ZF", "ZN", "ZB", "UB"),
        False,
        "exploratory follow-up chosen with validation results available (COMBO-1 panel report)",
    ),
    "SEAS-1b": (
        "SEAS-1",
        "SEAS-1/b/UB-zsize",
        "seas1",
        ("UB",),
        False,
        "round-2 pick chosen on development (validation veto); holdout run 2026-12-01",
    ),
    "SEAS-2c": (
        "SEAS-2",
        "SEAS-2/c/UB-1800-0000",
        "seas2",
        ("UB",),
        False,
        "exploratory, mined from the trial ledger after validation was seen",
    ),
}


# One auction is traded in one root at a time (v1.1 re-review N2); other panel rules hold every root.
PANEL_LEGS = {"AUC-1": 1}


def panel_sleeves(windows: Mapping[str, WindowSet]) -> list[Sleeve]:
    """The seven COMBO-1 rules, read from the reconciled panel (desk-v1, USD 3k DV01 per order)."""
    panel = pd.read_parquet(PANEL)
    out = []
    for rule, (signal, variant, key, roots, prereg, selection) in PANEL_RULES.items():
        ws = windows[key]
        rows = panel.loc[panel["rule"].eq(rule) & panel["desk_net_bp"].notna()].copy()
        rows["session_date"] = _d(rows["session_date"]).to_numpy()
        rows = rows.set_index("session_date").sort_index()
        include_spent = ws.spent_holdout is not None and rows["window"].eq("holdout").any()
        labels = covered_sessions(SESSIONS, ws, include_spent=include_spent)
        rows = rows.loc[rows.index.isin(labels.index)]
        expected = labels.loc[rows.index].replace({HOLDOUT_SPENT: "holdout"})
        if not rows["window"].eq(expected).all():
            msg = f"{rule}: panel window labels differ from configs/holdouts.toml"
            raise ValueError(msg)
        daily = pd.DataFrame(
            {
                "window": labels.loc[rows.index],
                "gross_bp": rows["gross_bp"].astype(float),
                "net_bp": rows["desk_net_bp"].astype(float),
                "n_trades": rows["n_trades"].astype("Int64").fillna(0).astype(np.int64),
                "active": rows["active"].astype("boolean").fillna(False).astype(bool),
            }
        )
        daily.index.name = "session_date"
        out.append(
            Sleeve(
                name=rule,
                signal=signal,
                variant=variant,
                window_key=key,
                roots=roots,
                cost_id="desk-v1",
                preregistered=prereg,
                selection=selection,
                source="data/combo1/daily_pnl.parquet (scripts/build_combo1_panel.py)",
                daily=daily,
                legs=PANEL_LEGS.get(rule),
            )
        )
    return out


# ---------------------------------------------------------------- sources: committed outputs


def _events(
    rows: pd.DataFrame,
    entry: str,
    exit_col: str,
    net: str,
    gross: str | None,
    *,
    window: str = "window",
) -> pd.DataFrame:
    return trades_frame(
        rows[entry],
        rows[exit_col],
        rows[gross] if gross else np.nan,
        rows[net],
        rows[window],
        source=rows,
    )


def _next_decision(rows: pd.DataFrame, col: str, cap: date) -> pd.Series:
    """Exit = the next row's decision date.

    The last row has no successor: it exits one median gap later, capped at ``cap`` (the end of
    the study extract, which holds no later price, so the study's P&L for that hold cannot use
    one either).
    """
    d = _d(rows[col].to_numpy())
    gap = pd.Series(pd.to_datetime(d)).diff().median()
    nxt = d.shift(-1)
    nxt.iloc[-1] = min((pd.Timestamp(d.iloc[-1]) + gap).date(), cap)
    return nxt.set_axis(rows.index)


def committed_sleeves(  # noqa: PLR0915
    costs: Mapping[str, desk_cost.DeskCost], windows: Mapping[str, WindowSet]
) -> list[Sleeve]:
    """Sleeves rebuilt from committed per-trade outputs of each study."""
    zn = order_bp(costs, "ZN")
    out: list[Sleeve] = []

    def add(**kw: Any) -> None:
        out.append(Sleeve(**kw))

    # ANN-1 H1 (desk-v1): long ZN 15:00 before a release to 15:00 on the release day.
    x = sig_csv("ANN-1/claude/events.csv")
    x = x.loc[x["h1_status"].eq("traded")]
    add(name="ANN-1 H1", signal="ANN-1", variant="ANN-1/H1/base", window_key="ann1",
        roots=("ZN",), cost_id="desk-v1", preregistered=True, selection="registered H1",
        source="ANN-1/claude/events.csv",
        trades=_events(x, "entry_session", "release_date", "h1_net_bp", "h1_gross_bp"),
        published=published("ANN-1", "net_bp_per_event", "claude"),
        notes=["decision.json gives validation only for Grok's study (162 events); this replay is "
               "Claude's (163 events), so the validation comparison is across studies"])  # fmt: skip

    # ATT-1 H1 and H2 (desk-v1, both registered).
    x = sig_csv("ATT-1/claude/trades.csv")
    for hyp in ("H1", "H2"):
        y = x.loc[x["hyp"].eq(hyp)]
        add(name=f"ATT-1 {hyp}", signal="ATT-1", variant=f"ATT-1/{hyp}/base", window_key="att1",
            roots=("ZN",), cost_id="desk-v1", preregistered=True, selection=f"registered {hyp}",
            source="ATT-1/claude/trades.csv", trades=_events(y, "entry", "exit", "net_bp", "gross_bp"),
            published=published("ATT-1", "net_bp_per_trade", "claude") if hyp == "H1" else {})  # fmt: skip

    # AUC-2 H1 (desk-v1): short UB/ZB against ZN from T-5 to the auction.
    x = sig_csv("AUC-2/claude/events.csv")
    x = x.loc[x["reason"].eq("kept")]
    add(name="AUC-2 H1", signal="AUC-2", variant="AUC-2/H1/base", window_key="auc2",
        roots=("UB", "ZB", "ZN"), cost_id="desk-v1", preregistered=True, legs=2, selection="registered H1",
        source="AUC-2/claude/events.csv",
        trades=_events(x, "entry_session", "exit_session", "net_bp", "gross_bp"),
        published=published("AUC-2", "net_bp_per_event"))  # fmt: skip

    # Weekly and monthly curve and duration sleeves with a decision-date grid.
    weekly = {
        "CARRY-1": ("CARRY-1/claude/weeks.csv", "carry1", ("ZT", "ZN"), "net_bp_per_week"),
        "TSM-1": ("TSM-1/claude/weeks.csv", "tsm1", ("ZT",), "net_bp_per_week"),
        "FLY-1": ("FLY-1/claude/weeks.csv", "fly1", ("ZT", "ZF", "ZN"), "net_bp_per_week"),
        "INTL-1": ("INTL-1/claude/weeks.csv", "intl1", ("ZN",), "net_bp_per_week"),
        "HLW-1": ("HLW-1/claude/months.csv", "hlw1", ("ZT", "ZN"), "net_bp_per_month"),
    }
    for sig, (path, key, roots, metric) in weekly.items():
        x = sig_csv(path)
        exit_col = (
            x["next_decision_date"]
            if "next_decision_date" in x
            else _next_decision(x, "decision_date", windows[key].validation[1])
        )
        tr = trades_frame(
            x["decision_date"], exit_col, x["h1_gross_bp"], x["h1_net_bp"], x["window"], source=x
        )
        add(name=f"{sig} H1", signal=sig, variant=f"{sig}/H1/base", window_key=key, roots=roots,
            cost_id="desk-v1", preregistered=True, selection="registered H1", source=path,
            trades=tr, published=published(sig, metric))  # fmt: skip

    # EMR-1 H1 (desk-v1): ZF from the month's last session E to E+1, against the ES month.
    x = sig_csv("EMR-1/claude/trades.csv")
    x = x.loc[x["net_bp"].notna()]
    add(name="EMR-1 H1", signal="EMR-1", variant="EMR-1/H1/base", window_key="emr1",
        roots=("ZF",), cost_id="desk-v1", preregistered=False,
        selection="found after the fact: development and validation were seen (README section 2)",
        source="EMR-1/claude/trades.csv", trades=_events(x, "e", "e1", "net_bp", "gross_bp"))  # fmt: skip

    # EQS-1 H1 (tick-v1, STIR GE/SR3): monthly book of three-month tranches, booked at month end.
    x = sig_csv("EQS-1/claude/book.csv")
    month_end = pd.PeriodIndex(x["month"], freq="M").to_timestamp(how="end").date
    prev_end = (pd.PeriodIndex(x["month"], freq="M") - 1).to_timestamp(how="end").date
    tr = trades_frame(prev_end, month_end, x["gross"], x["net"], x["window"])
    add(name="EQS-1 H1", signal="EQS-1", variant="EQS-1/H1/base", window_key="eqs1",
        roots=("GE", "SR3"), cost_id="tick-v1 (STIR; desk-v1 does not cover GE/SR3)",
        preregistered=True, legs=1, selection="registered H1", source="EQS-1/claude/book.csv",
        trades=tr, published=published("EQS-1", "net_bp_per_book_month"),
        notes=["a book-month's P&L is booked at month end; months without exposure are flat"])  # fmt: skip

    # INV-1 H1 (desk-v1): long ZN for five sessions after coupon settlement.
    x = sig_csv("INV-1/claude/holds.csv")
    x = x.loc[x["net_bp"].notna()]
    add(name="INV-1 H1", signal="INV-1", variant="INV-1/H1/base", window_key="inv1",
        roots=("ZN",), cost_id="desk-v1", preregistered=True, selection="registered H1",
        source="INV-1/claude/holds.csv", trades=_events(x, "entry", "exit", "net_bp", "gross_bp"),
        published=published("INV-1", "net_bp_per_hold"))  # fmt: skip

    # MMOM-1 H1 (desk-v1): cross-sectional maturity momentum basket, monthly.
    x = sig_csv("MMOM-1/claude/months.csv")
    x = x.loc[x["net_bp"].notna()]
    add(name="MMOM-1 H1", signal="MMOM-1", variant="MMOM-1/H1/base", window_key="mmom1",
        roots=("ZT", "ZF", "ZN", "ZB", "UB"), cost_id="desk-v1", preregistered=True,
        selection="registered H1", source="MMOM-1/claude/months.csv",
        trades=_events(x, "decision", "exit", "net_bp", "gross_bp"),
        published=published("MMOM-1", "net_bp_per_month"))  # fmt: skip

    # OPX-1 H1 (desk-v1): ZN on option expiry afternoons.
    x = sig_csv("OPX-1/claude/days.csv")
    x = x.loc[x["h1_status"].eq("traded")]
    add(name="OPX-1 H1", signal="OPX-1", variant="OPX-1/H1/base", window_key="opx1",
        roots=("ZN",), cost_id="desk-v1", preregistered=True, selection="registered H1",
        source="OPX-1/claude/days.csv", trades=_events(x, "date", "date", "h1_net_bp", "h1_gross_bp"),
        published=published("OPX-1", "net_bp_per_trade"))  # fmt: skip

    # PFD-1 H1 (desk-v1): ZN from T+1 for 20 sessions after FOMC.
    x = sig_csv("PFD-1/claude/events.csv")
    x = x.loc[x["net_bp"].notna()]
    add(name="PFD-1 H1", signal="PFD-1", variant="PFD-1/H1/base", window_key="pfd1",
        roots=("ZN",), cost_id="desk-v1", preregistered=True, selection="registered H1",
        source="PFD-1/claude/events.csv",
        trades=_events(x, "session_e", "session_x", "net_bp", "gross_bp"),
        published=published("PFD-1", "net_bp_per_meeting"))  # fmt: skip

    # ROLL-2 H1 and RREV-1 H2 (spread-v1): listed calendar spreads FND-10..FND-2.
    x = sig_csv("ROLL-2/claude/rolls.csv")
    x = x.loc[x["role"].eq("primary")]
    add(name="ROLL-2 H1", signal="ROLL-2", variant="ROLL-2/H1/base", window_key="roll2",
        roots=("ZN-spread", "ZB-spread", "UB-spread"), cost_id="spread-v1 (listed calendar spread)",
        preregistered=True, legs=1, selection="registered H1", source="ROLL-2/claude/rolls.csv",
        trades=_events(x, "entry_session", "exit_session", "h1_net_bp", "h1_gross_bp"),
        published=published("ROLL-2", "h1_net_bp_per_contract_roll"))  # fmt: skip
    y = x.loc[x["h2_status"].eq("traded")]
    add(name="RREV-1 H2", signal="RREV-1", variant="RREV-1/H2/base", window_key="roll2",
        roots=("ZN-spread", "ZB-spread", "UB-spread"), cost_id="spread-v1 (listed calendar spread)",
        preregistered=True, legs=1, selection="registered H2 of the ROLL-2 registration",
        source="ROLL-2/claude/rolls.csv",
        trades=_events(y, "entry_session", "exit_session", "h2_net_bp", "h2_gross_bp"),
        published=published("RREV-1", "h2_net_bp_per_traded_roll"))  # fmt: skip

    # SEAS-3 H1 (desk-v1): ZN long Sep-Nov, short Mar-May.
    x = sig_csv("SEAS-3/claude/holds.csv")
    add(name="SEAS-3 H1", signal="SEAS-3", variant="SEAS-3/H1/base", window_key="seas3",
        roots=("ZN",), cost_id="desk-v1", preregistered=True, selection="registered H1",
        source="SEAS-3/claude/holds.csv",
        trades=_events(x, "entry_session", "exit_session", "net_bp", "gross_bp"),
        published=published("SEAS-3", "net_bp_per_active_month"))  # fmt: skip

    # SEP-1 H1 (tick-v1, STIR GE/SR3).
    x = sig_csv("SEP-1/claude/events.csv")
    x = x.loc[x["h1_outcome"].eq("traded") & x["exit_used"].notna()]
    add(name="SEP-1 H1", signal="SEP-1", variant="SEP-1/H1/base", window_key="sep1",
        roots=("GE", "SR3"), cost_id="tick-v1 (STIR; desk-v1 does not cover GE/SR3)",
        preregistered=True, legs=1, selection="registered H1", source="SEP-1/claude/events.csv",
        trades=_events(x, "entry", "exit_used", "h1_net_bp", "h1_gross_bp"),
        published=published("SEP-1", "h1_net_bp_per_event"))  # fmt: skip

    # SPK-1 H1 and H2 (desk-v1): ZF from the previous 15:00 mark to 210 minutes after the speech.
    x = sig_csv("SPK-1/claude/events.csv")
    x = x.loc[x["status"].eq("trade")]
    for hyp in ("H1", "H2"):
        y = x.loc[x["rule"].eq(f"SPK-1/{hyp}/base")]
        entry = _snap(_d(y["day"].to_numpy()), forward=True)
        prev = SESSIONS.take(SESSIONS.get_indexer(pd.Index(entry)) - 1)
        add(name=f"SPK-1 {hyp}", signal="SPK-1", variant=f"SPK-1/{hyp}/base", window_key="spk1",
            roots=("ZF",) if hyp == "H1" else ("ZN",), cost_id="desk-v1", preregistered=True,
            selection=f"registered {hyp}",
            source="SPK-1/claude/events.csv",
            trades=trades_frame(prev, y["day"], y["gross_bp"], y["net_bp"], y["window"], source=y),
            published=published("SPK-1", f"{hyp.lower()}_net_bp_per_event", "claude"))  # fmt: skip

    # STIR-1 H1, H2, H3 (tick-v1, SR1-ZQ spread).
    x = sig_csv("STIR-1/claude/trades.csv")
    for hyp, tag in (("H1", "H1_n1"), ("H2", "H2_k1"), ("H3", "H3_x1")):
        y = x.loc[x["hyp"].eq(tag)]
        add(name=f"STIR-1 {hyp}", signal="STIR-1", variant=f"STIR-1/{hyp}/base",
            window_key="stir1", roots=("SR1", "ZQ"),
            cost_id="tick-v1 (STIR; desk-v1 does not cover SR1/ZQ)", preregistered=True,
            selection=f"registered {hyp}", source="STIR-1/claude/trades.csv",
            trades=_events(y, "entry_date", "exit_date", "net_bp", "gross_bp"),
            published=published("STIR-1", "net_bp_per_trade") if hyp == "H1" else {})  # fmt: skip

    # VOL-1 H1 (desk-v1): ZN for a month after option-implied yield skew extremes.
    x = sig_csv("VOL-1/claude/trades.csv")
    x = x.loc[x["pos"].ne(0)]
    add(name="VOL-1 H1", signal="VOL-1", variant="VOL-1/H1/base", window_key="vol1",
        roots=("ZN",), cost_id="desk-v1", preregistered=True, selection="registered H1",
        source="VOL-1/claude/trades.csv", trades=_events(x, "month_end", "exit", "net", "gross"),
        published=published("VOL-1", "net_bp_per_trade"))  # fmt: skip

    # ZQ-1 H1 (tick-v1 at the corrected half tick, 0.56 bp of rate; ZQ is outside desk-v1).
    x = sig_csv("ZQ-1/claude/trades_h1.csv")
    entry = pd.PeriodIndex(x["entry_month"], freq="M").to_timestamp(how="end").date
    exit_ = pd.PeriodIndex(x["contract_month"], freq="M").to_timestamp(how="end").date
    tr = trades_frame(entry, exit_, x["gross_bp"], x["gross_bp"] - 0.56, x["window"])
    add(name="ZQ-1 H1", signal="ZQ-1", variant="ZQ-1/H1/base", window_key="zq1", roots=("ZQ",),
        cost_id="tick-v1 at half tick (0.56 bp of rate; STIR, outside desk-v1)",
        preregistered=True, selection="registered H1", source="ZQ-1/claude/trades_h1.csv",
        trades=tr, published={"development": (-0.75, 97), "validation": (1.29, 48)},
        notes=["entry at the entry month's last session, exit at the contract month's last session"])  # fmt: skip

    # ONI-1 H1 (desk-v1): ZN 18:30-03:00 after the signal date: booked on the next session.
    x = sig_csv("ONI-1/grok/daily.csv")
    x = x.loc[x["rule"].eq("ONI-1/H1/base") & x["status"].eq("trade")]
    day = _next_session(_d(x["signal_date"]))
    add(name="ONI-1 H1", signal="ONI-1", variant="ONI-1/H1/base", window_key="oni1",
        roots=("ZN",), cost_id="desk-v1", preregistered=True, selection="registered H1",
        source="ONI-1/grok/daily.csv",
        trades=trades_frame(day, day, x["gross_bp"], x["net_bp"], x["window"]),
        published=published("ONI-1", "net_bp_per_trade"),
        notes=["holdout run 2026-12-06 (rejected); its trades are not committed per day, so no holdout_spent column"])  # fmt: skip

    # LIQ-1 H1 (desk-v1): ONI-1's trades sized by the VIX state; booked like ONI-1.
    x = pd.DataFrame(sig_json("LIQ-1/claude/results.json")["trade_table_H1"])
    day = _next_session(_d(x["session"]))
    add(name="LIQ-1 H1", signal="LIQ-1", variant="LIQ-1/H1/vix-ratio", window_key="liq1",
        roots=("ZN",), cost_id="desk-v1", preregistered=True,
        selection="registered H1 (a sizing conditioner on ONI-1)",
        source="LIQ-1/claude/results.json (trade_table_H1)",
        trades=trades_frame(day, day, np.nan, x["w"] * x["unit_net_bp"], x["window"]),
        notes=["net = VIX-state weight x ONI-1 unit net; its decision metric is the change against ONI-1"])  # fmt: skip

    # Monthly duration sleeves stored in results.json.
    monthly = {
        "COI-1": ("COI-1/claude/results.json", "months", "coi1", ("ZN",), "decision", "h1_gross_bp", "h1_net_bp"),
        "CYCLE-1": ("CYCLE-1/claude/results.json", "months", "cycle1", ("ZF",), "decision", "h1_gross_bp", "h1_net_bp"),
        "POL-1": ("POL-1/claude/results.json", "h1_months", "pol1", ("ZT", "ZN"), "decision", "gross_bp", "net_bp"),
        "SUP-1": ("SUP-1/claude/results.json", "h1_months", "sup1", ("ZT", "ZN"), "decision", "gross_bp", "net_bp"),
        "XMOM-1": ("XMOM-1/claude/results.json", "monthly", "xmom1", ("ZF",), "session_date", None, "H1_net_bp"),
    }  # fmt: skip
    for sig, (path, field_, key, roots, dcol, gcol, ncol) in monthly.items():
        x = pd.DataFrame(sig_json(path)[field_])
        if sig == "COI-1":
            x = x.assign(exit_fill=x["zn_fill"].shift(-1))
        x = x.loc[x[ncol].notna()]
        exit_col = (
            x["next_decision"]
            if "next_decision" in x
            else _next_decision(x, dcol, windows[key].validation[1])
        )
        tr = trades_frame(
            x[dcol], exit_col, x[gcol] if gcol else np.nan, x[ncol], x["window"], source=x
        )
        add(name=f"{sig} H1", signal=sig, variant=f"{sig}/H1/base", window_key=key, roots=roots,
            cost_id="desk-v1", preregistered=True, selection="registered H1",
            source=f"{path} ({field_})", trades=tr,
            published=published(sig, "net_bp_per_month"))  # fmt: skip

    # VVR-1 H1 (desk-v1): monthly book of tranches; month m booked from E(m-1) to E(m).
    x = pd.DataFrame(sig_json("VVR-1/claude/results.json")["h1_monthly"])
    month_end = pd.PeriodIndex(x["month"], freq="M").to_timestamp(how="end").date
    tr = trades_frame(x["opened_at"], month_end, x["gross_bp"], x["net_bp"], x["window"], source=x)
    add(name="VVR-1 H1", signal="VVR-1", variant="VVR-1/H1/base", window_key="vvr1",
        roots=("ZF",), cost_id="desk-v1", preregistered=True, selection="registered H1",
        source="VVR-1/claude/results.json (h1_monthly)", trades=tr,
        published=published("VVR-1", "net_bp_per_month"))  # fmt: skip

    # TAIL-1 H1 (desk-v1): ZN a month, sized by the ES left tail; net = gross - two orders x |w|.
    x = pd.DataFrame(sig_json("TAIL-1/claude/results.json")["months"])
    x = x.loc[x["h1_gross_bp"].notna() & x["window"].isin(ADMISSION_WINDOWS)]
    net = x["h1_gross_bp"] - 2 * zn * x["w"].abs()
    add(name="TAIL-1 H1", signal="TAIL-1", variant="TAIL-1/H1/base", window_key="tail1",
        roots=("ZN",), cost_id="desk-v1", preregistered=True, selection="registered H1",
        source="TAIL-1/claude/results.json (months)",
        trades=trades_frame(x["decision"], x["next_decision"], x["h1_gross_bp"], net, x["window"], source=x),
        published=published("TAIL-1", "net_bp_per_month"),
        notes=["committed months carry gross only; net charges a full round trip each month (upper bound on cost)"])  # fmt: skip

    # REF-1 H1 (desk view of a tick-v1 study): long ZB 15:00 the session before to the pre-TRA 15:00.
    ref = sig_json("REF-1/codex/results.json")["H1"]
    rows = [
        {**e, "window": w}
        for w in ADMISSION_WINDOWS
        for e in ref[w]["events"]
        if e.get("status") == "traded"
    ]
    x = pd.DataFrame(rows)
    add(name="REF-1 H1", signal="REF-1", variant="REF-1/H1/base", window_key="ref1",
        roots=("ZB",), cost_id="desk-v1 (desk view of a tick-v1 study)", preregistered=True,
        selection="registered H1", source="REF-1/codex/results.json (H1 events, net_desk_bp)",
        trades=_events(x, "entry_session", "exit_session", "net_desk_bp", "gross_bp"))  # fmt: skip

    # OPS-1 H1, R1 and H1 ex-R1 (desk-v1): sector future against a hedge future around Fed
    # operations. Ledger v1.1: pairs whose operation date is in 2020-03-12..2020-04-30 are left
    # out (F2: the Desk announced schedules day by day, so the 15:00 entry of the session before
    # could precede the schedule; README section 6). R1 (UB pairs) failed its holdout, so H1, which
    # holds every R1 trade, may enter only as its complement H1 ex-R1 (F1).
    x = pd.DataFrame(sig_json("OPS-1/claude/results.json")["pairs_table"])
    x = x.loc[x["gross_bp"].notna()]
    # Unit size: ``size_w`` belongs to the round-1 vol-sizing secondary, not to H1 or R1 (round 2
    # reports mean_w = 1.0 for both). Four orders per pair at USD 3k DV01 (two per leg).
    cost = 2 * (x["f"].map(lambda r: order_bp(costs, r)) + x["g"].map(lambda r: order_bp(costs, r)))
    x = x.assign(net_bp=x["gross_bp"] - cost, gross_w=x["gross_bp"])
    op_day = _d(x["date"].to_numpy()).set_axis(x.index)
    march_2020 = op_day.between(OPS1_DAILY_SCHEDULE[0], OPS1_DAILY_SCHEDULE[1])
    r2 = sig_json("OPS-1/claude_r2/results.json")["variants"]
    for name, sub, sel, prereg, contains in (
        ("OPS-1 H1", x, "registered H1", True, ("OPS-1 R1",)),
        (
            "OPS-1 R1",
            x.loc[x["f"].eq("UB")],
            "round-2 pick (Claude = Codex) chosen on development; validation veto",
            False,
            (),
        ),
        (
            "OPS-1 H1 ex-R1",
            x.loc[x["f"].ne("UB")],
            "registered H1 without the UB pairs of R1, whose holdout failed (family rule, BOOK "
            "7b); the exclusion is fixed by the rule, not chosen on data",
            True,
            (),
        ),
    ):
        tag = name.split()[1]
        pub = (
            {
                wn: (float(r2[tag][wn]["net_bp_per_pair_desk"]), int(r2[tag][wn]["pairs"]))
                for wn in ADMISSION_WINDOWS
            }
            if name != "OPS-1 H1 ex-R1"
            else {}
        )
        dropped = int(march_2020.loc[sub.index].sum())
        kept = sub.loc[~march_2020.loc[sub.index]]
        add(name=name, signal="OPS-1", variant=f"OPS-1/{name.split(maxsplit=1)[1].replace(' ', '-')}/base",
            window_key="ops1", roots=tuple(sorted(set(sub["f"]) | set(sub["g"]))), cost_id="desk-v1",
            preregistered=prereg, selection=sel, source="OPS-1/claude/results.json (pairs_table)",
            trades=_events(kept, "entry_session", "date", "net_bp", "gross_w"), published=pub,
            replay_trades=_events(sub, "entry_session", "date", "net_bp", "gross_w"),
            legs=2, contains=contains,
            notes=[f"{dropped} pair(s) with operation date in {OPS1_DAILY_SCHEDULE[0]}..{OPS1_DAILY_SCHEDULE[1]} "
                   "left out (schedules announced day by day; README section 6); the published "
                   "comparison is on every pair"])  # fmt: skip

    # FOMC-1 H2 (desk view of a tick-v1 study): follow or fade the statement move at the press
    # conference, same session.
    x = sig_csv("FOMC-1/claude/events_h2.csv")
    x = x.loc[x["position"].ne(0)]
    gross = x["gross_pbps"] / DURATION["ZN"]
    net = gross - 2 * zn * x["position"].abs()
    add(name="FOMC-1 H2", signal="FOMC-1 H2", variant="FOMC-1/H2/base", window_key="fomc1",
        roots=("ZN",), cost_id="desk-v1 (desk view of a tick-v1 study)", preregistered=True,
        selection="registered H2", source="FOMC-1/claude/events_h2.csv",
        trades=trades_frame(x["date"], x["date"], gross, net, x["window"]))  # fmt: skip

    # FOMC-1 merged ZT-trend refinement (desk view): H1 only when the 20-day ZT sum is positive.
    rows = []
    for w in ADMISSION_WINDOWS:
        for e in sig_json("FOMC-1/codex/results.json")["round2_refinement"]["events"][w]:
            if e["side"]:
                rows.append({**e, "window": w})
    x = pd.DataFrame(rows)
    gross = (x["net_pbps"] + x["cost_pbps"]) / DURATION["ZN"]
    h = sig_csv("FOMC-1/holdout_fomc1_events.csv")
    h = h.loc[h["zt_trend_up"].astype(bool)]
    hgross = h["gross_pbps"] / DURATION["ZN"]
    tr = pd.concat(
        [
            trades_frame(
                x["entry_date"], x["exit_date"], gross, gross - 2 * zn, x["window"], source=x
            ),
            trades_frame(
                h["entry_day"], h["exit_day"], hgross, hgross - 2 * zn, "holdout", source=h
            ),
        ],
        ignore_index=True,
    )
    add(name="FOMC-1 H1-ZT", signal="FOMC-1", variant="FOMC-1/H1/zt-trend-merged",
        window_key="fomc1", roots=("ZN",), cost_id="desk-v1 (desk view of a tick-v1 study)",
        preregistered=False,
        selection="merged round-2 refinement fixed in HOLDOUT.md before the holdout (reported, never deciding)",
        source="FOMC-1/codex/results.json (round2_refinement); FOMC-1/holdout_fomc1_events.csv",
        trades=tr)  # fmt: skip

    # SEAS-1 H1 (ZN) and SEAS-1c (TN): daily desk net written by SEAS-1/figures_seas1.py.
    x = sig_csv("SEAS-1/seas1_days.csv")
    for col, name, roots, prereg, sel in (
        ("H1_ZN_sign", "SEAS-1 H1", ("ZN",), True, "registered H1"),
        ("SEAS-1c_TN_1455", "SEAS-1c", ("TN",), False,
         "exploratory, chosen from 8,598 rules after the SEAS-1 holdout run (HOLDOUTS.md 4a)"),
    ):  # fmt: skip
        y = x.loc[x[col].notna() & x[col].ne(0)]
        add(name=name, signal="SEAS-1", variant=f"SEAS-1/{col}", window_key="seas1", roots=roots,
            cost_id="desk-v1", preregistered=prereg, selection=sel,
            source="SEAS-1/seas1_days.csv (daily desk net per rule)",
            trades=trades_frame(y["date"], y["date"], np.nan, y[col], y["window"]),
            start=date(2010, 6, 9))  # fmt: skip

    # FPUT-1 H1 (desk-v1): long ZT for 60 sessions after an ES 20-day drawdown (z < -1.5).
    x = sig_csv("FPUT-1/claude/trades.csv")
    x = x.loc[x["rule"].eq("H1_ZT")]
    gross = x["fomc_part_gross_bp"] + x["outside_part_gross_bp"]
    add(name="FPUT-1 H1", signal="FPUT-1", variant="FPUT-1/H1/base", window_key="fput1",
        roots=("ZT",), cost_id="desk-v1", preregistered=True, selection="registered H1",
        source="FPUT-1/claude/trades.csv",
        trades=trades_frame(x["entry_session"], x["exit_session"], gross, x["net_bp"], x["window"], source=x),
        published=published("FPUT-1", "net_bp_per_trade"),
        notes=["rejected at its development gate (FINAL); gross = FOMC part + outside part"])  # fmt: skip
    return out


# ---------------------------------------------------------------- sources: re-run study code


def eom1_zf_sleeve(costs: Mapping[str, desk_cost.DeskCost]) -> Sleeve:
    """EOM-1 merged refinement (ZF, last three sessions), re-run on the EOM-1 extract."""
    study = runpy.run_path(str(SIGNALS / "EOM-1/claude/study.py"))
    days = study["trading_days"]()
    months = study["month_table"](days)
    px = study["Prices"]("ZF")
    rows = study["month_rows"](days, months, px, study["tick_table"](), 3, "15:00")
    rows = rows.loc[rows["gross_pbps"].notna()]
    entry = [days[days.index(e) - 3] for e in rows["month_end"]]
    gross = rows["gross_pbps"] / DURATION["ZF"]
    zf = order_bp(costs, "ZF")
    h = sig_csv("EOM-1/holdout_eom1_months_ZF.csv")
    h = h.loc[h["gross_pbps"].notna()]
    hgross = h["gross_pbps"] / DURATION["ZF"]
    tr = pd.concat(
        [
            trades_frame(
                entry, rows["month_end"], gross, gross - 2 * zf, rows["window"], source=rows
            ),
            trades_frame(
                h["entry_day"], h["month_end"], hgross, hgross - 2 * zf, "holdout", source=h
            ),
        ],
        ignore_index=True,
    )
    ref = sig_json("EOM-1/grok/results.json")["round2_refinement"]  # Grok proposed ZF 3d
    tick_pub = {
        w: (float(ref[w]["mean_net_bp"]), int(ref[w]["n_months"])) for w in ADMISSION_WINDOWS
    }
    tick_net = rows["net_pbps"] / DURATION["ZF"]
    seen = {
        w: (float(tick_net[rows["window"].eq(w)].mean()), int(rows["window"].eq(w).sum()))
        for w in ADMISSION_WINDOWS
    }
    return Sleeve(
        name="EOM-1 ZF", signal="EOM-1", variant="EOM-1/merged/ZF-3d", window_key="eom1",
        roots=("ZF",), cost_id="desk-v1 (desk view of a tick-v1 study)", preregistered=False,
        selection="merged round-2 refinement (reported, never deciding); merged with validation results on the table",
        source="re-run EOM-1/claude/study.py month_rows on the eom1 extract; EOM-1/holdout_eom1_months_ZF.csv",
        trades=tr, reconciled={"tick-v1 replay vs grok round2_refinement (ZF 3d)": {"replay": seen, "published": tick_pub}},
    )  # fmt: skip


def auc1b_sleeve(costs: Mapping[str, desk_cost.DeskCost]) -> Sleeve:
    """AUC-1b (UB, 5/10/20/30-year auctions) re-run on the AUC-1 extract (to 2024-07-31)."""
    from ustalpha.studies import auc1  # noqa: PLC0415  (needs USTALPHA_DATA_DIR)

    spec = runpy.run_path(str(SIGNALS / "AUC-1/holdout_auc1b.py"))
    a = auc1.auctions()
    a["auction_date"] = _d(a["auction_date"]).to_numpy()
    fomc = auc1.fomc()
    stmt = set(_d(fomc.loc[fomc["kind"].isin(["statement", "unscheduled_statement"]), "date"]))
    mins = set(_d(fomc.loc[fomc["kind"].eq("minutes"), "date"]))
    cond = pd.read_parquet(auc1.study_dir() / "dataset_condition.parquet")
    degraded = set(_d(cond.loc[cond["condition"].ne("available"), "date"]))
    q = pd.read_csv(auc1.study_dir() / "quality.csv")
    qual: set[date] = set()
    for r in q.itertuples(index=False):
        if r.action == "exclude" and r.root in ("*", "UB"):
            qual |= set(pd.date_range(r.date_from, r.date_to).date)
    ev = a.loc[
        a["kind"].eq("nominal")
        & a["tenor_years"].isin([5, 10, 20, 30])
        & a["close_et"].eq("13:00")
        & a["auction_date"].between(date(2010, 6, 7), date(2024, 7, 31))
        & (pd.to_numeric(a["offering_amt"], errors="coerce") >= 1e9)
        & ~a["auction_date"].isin(stmt | degraded | qual)
    ].drop_duplicates("auction_date")
    ticks = pd.read_parquet(auc1.study_dir() / "instruments.parquet")
    ticks = ticks.loc[
        ticks["root"].eq("UB"),
        ["instrument_id", "raw_symbol", "min_price_increment", "first_seen", "last_seen"],
    ]
    ticks = ticks.assign(
        first_seen=_d(ticks["first_seen"]).to_numpy(), last_seen=_d(ticks["last_seen"]).to_numpy()
    )
    win = pd.DataFrame({"key": range(len(ev))})
    close = pd.to_datetime(ev["close_utc"].to_numpy(), utc=True)
    win["start"] = close - pd.Timedelta(minutes=185)
    win["end"] = close + pd.Timedelta(minutes=61)
    bars = auc1.bars_1s_windows("UB", win)
    bars["ts"] = pd.to_datetime(bars["ts"], utc=True)
    bars["session_date"] = _d(bars["session_date"]).to_numpy()
    bars_1m = auc1.bars_1m("ZN")
    last_hm = (
        pd.to_datetime(bars_1m["ts"], utc=True).dt.tz_convert("America/New_York").dt.strftime("%H:%M")
        .groupby(_d(bars_1m["session_date"]).to_numpy()).max()
    )  # fmt: skip
    rows = []
    for d in ev["auction_date"]:
        if d not in last_hm.index or last_hm.loc[d] < "14:00":
            continue
        b = bars.loc[bars["session_date"].eq(d)].sort_values("ts")
        p = spec["day_pnl"](b, d, ticks)
        if p is not None:
            rows.append({"auction_date": d, "minutes_day": d in mins, **p})
    x = pd.DataFrame(rows)
    x["window"] = np.where(x["auction_date"] <= date(2018, 12, 31), DEVELOPMENT, VALIDATION)
    ub = order_bp(costs, "UB")
    net = x["gross_bp"] - 4 * ub
    tick_net = x["gross_bp"] - x["cost_bp"]
    seen = {
        w: (float(tick_net[x["window"].eq(w)].mean()), int(x["window"].eq(w).sum()))
        for w in ADMISSION_WINDOWS
    }
    h = sig_csv("AUC-1/holdout_auc1b_events.csv")
    tr = pd.concat(
        [
            trades_frame(x["auction_date"], x["auction_date"], x["gross_bp"], net, x["window"]),
            trades_frame(
                h["auction_date"],
                h["auction_date"],
                h["gross_bp"],
                h["gross_bp"] - 4 * ub,
                "holdout",
            ),
        ],
        ignore_index=True,
    )
    return Sleeve(
        name="AUC-1b", signal="AUC-1b", variant="AUC-1/b/gemini-UB", window_key="auc1",
        roots=("UB",), cost_id="desk-v1 (desk view of a tick-v1 study)", preregistered=False,
        selection="round-2 pick chosen on development (validation veto); holdout run 2026-11-30, rejected",
        source="re-run of AUC-1/holdout_auc1b.py day_pnl on the auc1 extract (dev/val); AUC-1/holdout_auc1b_events.csv",
        trades=tr,
        reconciled={"tick-v1 replay vs Gemini round 2 (AUC-1b.md)": {"replay": seen, "published": {"development": (0.382, 290), "validation": (0.347, None)}}},
        notes=["AUC-1b.md: Claude's independent replay gave dev +0.346 / val +0.369 (5-year term convention differs)"],
    )  # fmt: skip


# ---------------------------------------------------------------- skipped variants


# Decision holdouts already run (research/signals/HOLDOUTS.md, each FINAL.md and decision.json,
# read 2026-12-07). ``failed``: the rule's holdout, or the holdout of a rule on the same trades or
# events, was run and its gate failed (net <= 0, verdict rejected): the sleeve is excluded.
# ``passed``/``watch``/``read`` are reported only and never used in admission. ``watch`` (net > 0,
# t below the validation gate) is not a failure of the reject gate.
HOLDOUT_EVIDENCE: Final[Mapping[str, HoldoutEvidence]] = {
    "AUC-1b": HoldoutEvidence(
        status="failed", nw_t=-1.25, verdict="rejected", source="HOLDOUTS.md #1; AUC-1/FINAL.md",
        note="net -0.281 bp per auction, 109 auctions, 2024-08..2026-11"),
    "AUC-1": HoldoutEvidence(
        status="failed", nw_t=-1.25, verdict="rejected (family holdout)",
        source="HOLDOUTS.md #1; AUC-1/decision.json; COMBO-1/panel_report.md ('AUC-1b owns the released holdout')",
        note="the [auc1] holdout was released to AUC-1b, AUC-1's round-2 design on the same auctions "
             "(daily correlation 0.65 here), and failed; AUC-1's own H1 was never run on it. Judgement: "
             "treated as spent and failed (sensitivity reported)"),
    "SEAS-1b": HoldoutEvidence(
        status="failed", nw_t=-1.76, verdict="rejected", source="HOLDOUTS.md #4; SEAS-1/FINAL.md"),
    "SEAS-1 H1": HoldoutEvidence(
        status="failed", nw_t=-1.76, verdict="rejected (family holdout)", source="HOLDOUTS.md #4; SEAS-1/FINAL.md",
        note="the [seas1] holdout was used by SEAS-1b, SEAS-1's follow-up design, and failed; H1 was "
             "rejected before the holdout and never run on it"),
    "SEAS-1c": HoldoutEvidence(
        status="read", nw_t=1.38, verdict="not a candidate", source="HOLDOUTS.md #4a",
        note="exploratory re-read of the SEAS-1 holdout window, not an independent holdout"),
    "SEAS-2c": HoldoutEvidence(
        status="failed", nw_t=-1.08, verdict="rejected", source="HOLDOUTS.md #6; SEAS-2/FINAL.md"),
    "ONI-1 H1": HoldoutEvidence(
        status="failed", nw_t=-0.22, verdict="rejected", source="HOLDOUTS.md #7; ONI-1/HOLDOUT.md",
        note="net -0.033 bp per trade, 172 trades, 2023-01..2026-11"),
    "LIQ-1 H1": HoldoutEvidence(
        status="failed", nw_t=-0.22, verdict="rejected (same trades as ONI-1)",
        source="HOLDOUTS.md #7; LIQ-1/decision.json",
        note="LIQ-1 H1 trades ONI-1's overnight trades filtered by the VIX ratio (daily correlation "
             "0.95 here); ONI-1's holdout run, which contains them, failed"),
    "OFI-1b": HoldoutEvidence(
        status="watch", nw_t=0.84, verdict="watch", source="HOLDOUTS.md #5; OFI-1/FINAL.md",
        note="net +0.031 bp a day; gate: net > 0 with t < 1.5 gives watch"),
    "EOM-1": HoldoutEvidence(
        status="watch", nw_t=0.88, verdict="watch", source="HOLDOUTS.md #2; EOM-1/FINAL.md",
        note="net +0.94 bp of yield per month; gate: validated at t >= 1.0"),
    "EOM-1 ZF": HoldoutEvidence(
        status="read", nw_t=1.22, verdict="refinement, reported never deciding", source="EOM-1/FINAL.md",
        note="+1.41 bp of yield per month on the EOM-1 holdout; would pass EOM-1's gate t >= 1.0"),
    "EMR-1 H1": HoldoutEvidence(
        status="failed", nw_t=-0.69, verdict="rejected", source="HOLDOUTS.md #9; EMR-1/FINAL.md",
        note="44 month ends 2023-03..2026-10: net -0.597 bp a trade; long trades -1.350"),
    "OPS-1 R1": HoldoutEvidence(
        status="failed", nw_t=-0.48, verdict="rejected", source="OPS-1/holdout/REPORT.md; OPS-1/HOLDOUT.md",
        note="buyback holdout 2024-05..2026-11: net -0.058 bp per pair, 30 UB pairs"),
    "OPS-1 H1": HoldoutEvidence(
        status="passed", nw_t=1.23, verdict="validated (thin; gate t >= 1.0; ex-best-5 about 0)",
        source="OPS-1/holdout/REPORT.md; OPS-1/HOLDOUT.md",
        note="buyback holdout: net +0.139 bp per pair, 127 pairs on 137 days; without the five best "
             "days -0.003; 2025 negative"),
    "FOMC-1 H1": HoldoutEvidence(
        status="passed", nw_t=1.22, verdict="validated (thin; gate t >= 1.0)",
        source="HOLDOUTS.md #3; FOMC-1/FINAL.md", note="31 meetings 2023-01..2026-10"),
    "FOMC-1 H1-ZT": HoldoutEvidence(
        status="read", nw_t=1.13, verdict="refinement, reported never deciding", source="FOMC-1/FINAL.md",
        note="13 of 31 meetings traded; per scheduled meeting t 1.29"),
}  # fmt: skip

# Cost IDs that are the desk's own cost (the desk-only book keeps these).
DESK_COST_PREFIX: Final = "desk-v1"

SKIPPED = (
    Skip(name="GK-112 H1", signal="GK-112", variant="GK-112/H1/base",
         reason="no committed per-trade H1 net at the desk cost; re-run not done",
         published="development -5.43 net per trade (t -3.86): cannot pass 'dev mean > 0'"),
    Skip(name="OFI-1 H1", signal="OFI-1", variant="OFI-1/H1/base",
         reason="no committed per-day H1 output; re-run not done",
         published="H1 continuation rejected by all four studies (FINAL): development net < 0"),
    Skip(name="CRV-1 H1", signal="CRV-1", variant="CRV-1/H1/base",
         reason="only aggregate family cells committed; re-run of the intraday family not done",
         published="daily net -0.071 dev (t -2.58) / -0.054 val: fails 'dev mean > 0'"),
    Skip(name="XA-1 H1", signal="XA-1", variant="XA-1/H1/base",
         reason="only aggregate family cells committed; re-run not done",
         published="daily net -0.218 dev (t -5.87): fails 'dev mean > 0'"),
    Skip(name="SEAS-2 H1", signal="SEAS-2", variant="SEAS-2/H1/hour-book",
         reason="only hour-bucket aggregates committed; re-run not done",
         published="daily net -0.012 dev (t -0.23): fails 'dev mean > 0'"),
    Skip(name="REB-1 H1", signal="REB-1", variant="REB-1/H1/base",
         reason="positions committed without the ZN 15:00 returns; re-run not done",
         published="+0.067 dev (t 0.63) / -0.055 val per day: fails 'dev NW t >= 1' and 'val mean > 0'"),
    Skip(name="PRE-1 H1", signal="PRE-1", variant="PRE-1/H1/base",
         reason="no committed per-event output; re-run not done",
         published="+0.0237 dev / -0.0175 val per event: fails 'val mean > 0'"),
    Skip(name="AUC-1 round-2 picks (Codex, Claude, Grok)", signal="AUC-1", variant="AUC-1/R2/*",
         reason="not chosen: AUC-1b (Gemini's design) was the one frozen pick (AUC-1b.md)",
         published="see AUC-1b.md table"),
    Skip(name="ATT-1 round-2 picks", signal="ATT-1", variant="ATT-1/R2/*",
         reason="both picks fail validation (registry); round2.json holds aggregates only",
         published="registry: both round-2 picks fail validation"),
    Skip(name="REB-1 round-2 picks", signal="REB-1", variant="REB-1/R2/*",
         reason="both picks fail (registry); aggregates only",
         published="registry: both round-2 picks fail"),
    Skip(name="XA-1 round-2 picks", signal="XA-1", variant="XA-1/R2/*",
         reason="all four lose in validation (registry); aggregates only",
         published="registry: all four round-2 picks lose in validation"),
    Skip(name="SEAS-2 ZN 18:00-19:00 lead", signal="SEAS-2", variant="SEAS-2/R2/zn-1800",
         reason="a lead for a forward test only; chosen after validation t 3.8 was seen (registry)",
         published="development t 1.4-1.5"),
    Skip(name="EOM-1 single-proposal refinements (ZF 5d, ZB 3d)", signal="EOM-1", variant="EOM-1/R2/*",
         reason="superseded by the merged ZF 3-day refinement (FINAL), which is in the ledger",
         published="FINAL: ZF 5d +3.77 t 5.0; ZB 3d +2.24 t 4.0 (price bps, development)"),
    Skip(name="INTRA-1", signal="INTRA-1", variant="INTRA-1/forecast",
         reason="a walk-forward forecast, not a trade rule: no committed development/validation "
                "net stream; holdout A passed its IC gates without money, holdout B (2023-2026) did not "
                "confirm: closed, rejected (INTRA-1/FINAL.md)", published="money about 0 (IC about 0.02) in tuning"),
    Skip(name="INTRA-2", signal="INTRA-2", variant="INTRA-2/forecast",
         reason="a forecast (IC gate), not a trade rule; rejected by holdout A (INTRA-2/FINAL.md)",
         published="holdout A IC 0.024, t 0.55 at 30 minutes"),
    Skip(name="COMBO-1", signal="COMBO-1", variant="COMBO-1/*",
         reason="a combination of other sleeves, not a sleeve", published="panel_report.md"),
)  # fmt: skip


# ---------------------------------------------------------------- mechanisms


MECHANISM_OVERRIDES = {
    "ONI-1": "Dealers absorb end-of-day imbalance and unload it when liquidity returns at the reopen.",
    "EMR-1": (
        "Balanced funds rebalance against the month's equity move at month end and the bond leg "
        "reverts the next session (Harvey, Mazzoleni and Melone)."
    ),
    "GK-112C": "At 08:30 releases the first-minute move is information that the market keeps and extends.",
    "FPUT-1": (
        "Money markets learn the Fed's reaction function slowly, so the front end keeps rallying "
        "after an equity drawdown (FPUT-1/FINAL.md)."
    ),
}


def mechanism_line(signal: str) -> str | None:
    """First sentence of the README's ``mechanism:`` field, or an override; None when absent."""
    base = signal.split(maxsplit=1)[0]
    if signal in MECHANISM_OVERRIDES or base in MECHANISM_OVERRIDES:
        return MECHANISM_OVERRIDES.get(signal, MECHANISM_OVERRIDES.get(base))
    folder = {"GK-112C": "GK-112", "AUC-1b": "AUC-1", "RREV-1": "ROLL-2", "FOMC-1 H2": "FOMC-1"}
    path = SIGNALS / folder.get(signal, base) / "README.md"
    if not path.exists():
        return None
    lines = path.read_text().splitlines()
    for i, line in enumerate(lines):
        if line.startswith("mechanism:"):
            text = [line.removeprefix("mechanism:").strip()]
            for nxt in lines[i + 1 :]:
                if not nxt.startswith(" " * 6) or not nxt.strip():
                    break
                text.append(nxt.strip())
            joined = " ".join(text)
            joined = re.sub(r"^H1:\s*", "", joined)
            first = re.split(r"(?<=[.;])\s", joined, maxsplit=1)[0]
            return first.rstrip(";") + ("" if first.endswith(".") else ".")
    return None


# ---------------------------------------------------------------- assembly


@dataclass(frozen=True, slots=True, kw_only=True)
class Streams:
    """The two daily views of a sleeve and the trades behind them (None for panel sleeves).

    ``book``: P&L on the exit session, labelled by the calendar window of that session (the
    book's stream and the correlation input). ``admission``: each trade kept in its study's window
    (ledger v1.1, F7); the admission statistics use it. ``open``: trades open per session.
    """

    book: pd.DataFrame
    admission: pd.DataFrame
    open: pd.Series


def build_daily(sleeve: Sleeve, ws: WindowSet) -> Streams:
    """Daily views of a sleeve: from its panel rows or from its trades (guarded)."""
    if sleeve.daily is not None:
        # The COMBO-1 panel is daily and its labels equal the calendar windows; the two views
        # coincide.
        d = sleeve.daily
        live = d["window"].isin(ADMISSION_WINDOWS)
        return Streams(book=d, admission=d, open=(d["active"] & live).astype(np.int64))
    if sleeve.trades is None:
        msg = f"{sleeve.name} has neither trades nor a daily frame"
        raise ValueError(msg)
    spent = sleeve.trades["study_window"].eq("holdout").any()
    if spent and ws.spent_holdout is None:
        msg = f"{sleeve.name}: holdout trades given but [{ws.key}] holdout has not been run"
        raise ValueError(msg)
    trades = keep_windows(sleeve.trades, holdout=bool(spent))
    # Flat rows (no position) carry no trade: keep them out of activity.
    trades = trades.loc[~(trades["net_bp"].eq(0) & trades["gross_bp"].fillna(0).eq(0))]
    sleeve.notes.extend(
        [f"{sleeve.trades.attrs.get('snapped', 0)} trade dates moved onto the CME session calendar"]
        if sleeve.trades.attrs.get("snapped")
        else []
    )
    # Studies window by decision or event date; a validation hold may exit after the window's
    # last day (inside the study extract, before any holdout). Extend validation to that exit;
    # the forbidden-window guard in sleeve_daily still applies to every session.
    val_exit = trades.loc[trades["study_window"].eq(VALIDATION), "exit_day"].max()
    if isinstance(val_exit, date) and val_exit > ws.validation[1]:
        ws = replace(ws, validation=(ws.validation[0], val_exit))
        sleeve.notes.append(f"validation coverage extended to the last validation exit {val_exit}")
    # Ledger v1.1 (F10): coverage starts at the window start, not at the first trade; an explicit
    # ``start`` is a data-availability start.
    start = max(sleeve.start or ws.development[0], ws.development[0])
    moved = trades["study_window"].ne(
        pd.Series(
            [ws.label(d) for d in trades["exit_day"]], index=trades.index, dtype="str"
        ).fillna("")
    )
    if moved.any():
        sleeve.notes.append(
            f"{int(moved.sum())} trade(s) exit outside their study window's calendar span: the "
            "admission statistics keep them in the study window (F7); the book books them on the exit session"
        )
    kw = {"start": start, "include_spent": bool(spent)}
    return Streams(
        book=sleeve_daily(trades, SESSIONS, ws, **kw),
        admission=study_window_daily(trades, SESSIONS, ws, **kw),
        # Sizing counts open trades of the admission windows only (v1.1 re-review N1).
        open=open_trades(trades.loc[trades["study_window"].isin(ADMISSION_WINDOWS)], SESSIONS),
    )


def panel_trade_rows(sleeve: Sleeve, costs: Mapping[str, desk_cost.DeskCost]) -> pd.DataFrame:
    """Recover EOM-1 and FOMC-1 H1's original fills behind the COMBO-1 daily panel."""
    if sleeve.name == "EOM-1":
        rows, anchor, calendar = sig_csv("EOM-1/claude/events_zn.csv"), "month_end", eom1.sessions()
        entry_offset, exit_offset = -3, 0
        h = sig_csv("EOM-1/holdout_eom1_months_ZN.csv").rename(columns={"month_end": "exit_day"})
    else:
        rows, anchor, calendar = sig_csv("FOMC-1/claude/events_h1.csv"), "date", fomc1.sessions()
        entry_offset, exit_offset = -2, 1
        h = sig_csv("FOMC-1/holdout_fomc1_events.csv")
    rows = rows.loc[rows["gross_pbps"].notna()]
    good = calendar["regular"] & calendar["last_hm_own_date"].ge("13:00")
    days = pd.Index(sorted(_d(calendar.loc[good, "session_date"])))
    i = days.get_indexer(pd.Index(_d(rows[anchor])))
    if (i < 0).any() or (i + entry_offset < 0).any() or (i + exit_offset >= len(days)).any():
        msg = "a panel trade has no complete holding interval on its study calendar"
        raise MarkUnavailableError(msg)
    rows = rows.assign(entry_day=days.take(i + entry_offset), exit_day=days.take(i + exit_offset))
    rows = pd.concat(
        [rows, h.loc[h["gross_pbps"].notna()].assign(window="holdout")], ignore_index=True
    )
    gross = rows["gross_pbps"] / DURATION["ZN"]
    trades = trades_frame(rows["entry_day"], rows["exit_day"], gross,
                          gross - 2 * order_bp(costs, "ZN"), rows["window"], snap=False, source=rows)  # fmt: skip
    assert sleeve.daily is not None
    base = sleeve.daily
    check = align_trades(SESSIONS, trades.rename(columns={"net_bp": "desk_net_bp"}), base.index)
    if not (
        np.allclose(check.loc[base.index, ["gross_bp", "desk_net_bp"]], base[["gross_bp", "net_bp"]],
                    rtol=0.0, atol=1e-9)
        and check.loc[base.index, "active"].eq(base["active"]).all()
        and check.loc[base.index, "n_trades"].eq(base["n_trades"]).all()
    ):  # fmt: skip
        msg = "the recovered study fills do not reproduce the COMBO-1 exit panel"
        raise MarkUnavailableError(msg)
    return trades


def reconcile(sleeve: Sleeve) -> None:
    """Per-trade mean net by study window against the published decision metric."""
    if sleeve.trades is None:
        return
    t = sleeve.replay_trades if sleeve.replay_trades is not None else sleeve.trades
    seen = {}
    for w in ADMISSION_WINDOWS:
        v = t.loc[t["study_window"].eq(w), "net_bp"]
        seen[w] = (float(v.mean()) if len(v) else math.nan, len(v))
    entry: dict[str, Any] = {"replay_per_trade": seen}
    if sleeve.published:
        entry["published"] = sleeve.published
        entry["max_abs_diff"] = max(
            abs(seen[w][0] - sleeve.published[w][0]) for w in sleeve.published if w in seen
        )
    sleeve.reconciled["per-trade net vs decision.json"] = entry


def stats_dict(s: SleeveStats) -> dict[str, Any]:
    """JSON-safe statistics, rounded."""
    out: dict[str, Any] = {}
    for key in SleeveStats.__slots__:
        value = getattr(s, key)
        out[key] = (
            round(value, 6)
            if isinstance(value, float) and math.isfinite(value)
            else (None if isinstance(value, float) else value)
        )
    return out


def _round(x: Any, nd: int = 4) -> Any:
    if isinstance(x, float):
        return round(x, nd) if math.isfinite(x) else None
    if isinstance(x, dict):
        return {str(k): _round(v, nd) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_round(v, nd) for v in x]
    return x


def book_dict(book: Book) -> dict[str, Any]:
    """Aggregates of a book (no daily series)."""
    return {
        "sleeves": list(book.sleeves),
        "weights": _round(book.weights.weights.to_dict(), 4),
        "risk_share": _round(book.weights.risk_share.to_dict(), 4),
        "cap_feasible": book.weights.cap_feasible,
        "cap_binding": book.weights.cap_binding,
        "correlation_shrinkage": _round(book.shrinkage, 4),
        "sessions_shared_by_all_sleeves": book.shared_sessions,
        "stats": {w: _round(stats_dict_book(s), 4) for w, s in book.stats.items()},
        "stats_all_covered": {
            w: _round(stats_dict_book(s), 4) for w, s in book.stats_all_covered.items()
        },
    }


USD_PER_BP_PER_UNIT: Final = 3000.0  # USD 3k DV01: one yield bp on one unit is USD 3,000


@dataclass(frozen=True, slots=True, kw_only=True)
class SizeInputs:
    """What the size table needs about each admitted sleeve (no cost value is kept)."""

    legs: Mapping[str, int]
    open_trades: pd.DataFrame  # sessions x sleeves, trades open on the session
    desk_ranges: Mapping[
        str, tuple[tuple[float, float], ...] | None
    ]  # USD k per root; None: not desk-v1
    covered: Mapping[str, pd.Index]  # "union" / "all_covered": sessions the book stats use (N1)


def _range_flag(order_k: float, ranges: tuple[tuple[float, float], ...] | None) -> str:
    if ranges is None:
        return "n/a (not a desk-v1 cost)"
    inside = all(lo <= order_k <= hi for lo, hi in ranges)
    return "inside" if inside else "outside"


def usd_target(
    book: Book, usd_per_day: float, size: SizeInputs, windows: Mapping[str, tuple[date, date]]
) -> dict[str, Any]:
    """Arithmetic only: units of USD 3k DV01 whose mean daily P&L equals ``usd_per_day``.

    Beside the allocation DV01 (units x USD 3k) it reports each sleeve's DV01 per order
    (weight x allocation DV01) with a flag for whether that order size lies inside the fitted size
    range of the desk cost table for every root the sleeve trades (the range and the cost are
    never written), and the peak daily gross DV01: the largest sum over sleeves of weight x
    allocation DV01 x legs per trade x trades open that session.
    """
    out: dict[str, dict[str, Any]] = {}
    for label, stats in (("union", book.stats), ("all_covered", book.stats_all_covered)):
        for window, st in stats.items():
            per_unit = st.mean_bp * USD_PER_BP_PER_UNIT
            units = usd_per_day / per_unit if per_unit > 0 else math.nan
            alloc = units * USD_PER_BP_PER_UNIT
            a, b = windows[window]
            days = size.open_trades.index
            inside = (days >= a) & (days <= b) & days.isin(size.covered[label])
            legs_open = size.open_trades.loc[inside, list(book.sleeves)].fillna(0)
            weight = book.weights.weights
            gross = (legs_open * pd.Series(size.legs) * weight).sum(axis=1) * alloc
            sleeves = {
                n: {
                    "per_order_dv01_usd": float(weight[n] * alloc),
                    "legs_per_trade": size.legs[n],
                    "max_trades_open": int(legs_open[n].max()) if len(legs_open) else 0,
                    "fitted_cost_range": _range_flag(
                        float(weight[n] * alloc) / 1000.0, size.desk_ranges[n]
                    ),
                }
                for n in book.sleeves
            }
            out[f"{label}:{window}"] = _round(
                {
                    "coverage": label,
                    "window": window,
                    "mean_bp_per_session_per_unit": st.mean_bp,
                    "usd_per_session_per_unit": per_unit,
                    "units": units,
                    "allocation_dv01_usd": alloc,
                    "daily_sd_usd_at_that_size": st.sd_bp * alloc,
                    "peak_daily_gross_dv01_usd": float(gross.max()) if len(gross) else math.nan,
                    "sleeves": sleeves,
                },
                4,
            )
    return out


def _holdout_dict(h: HoldoutEvidence | None) -> dict[str, Any] | None:
    if h is None:
        return None
    return {
        "status": h.status,
        "nw_t": h.nw_t,
        "verdict": h.verdict,
        "source": h.source,
        "note": h.note,
    }


def stats_dict_book(s: Any) -> dict[str, Any]:
    """Fields of a BookStats."""
    return {k: getattr(s, k) for k in s.__slots__}


def ops1_ex_r1_holdout(costs: Mapping[str, desk_cost.DeskCost]) -> HoldoutEvidence:
    """OPS-1 H1 without its UB pairs, re-read on the buyback holdout already run (report only)."""
    x = pd.DataFrame(sig_json("OPS-1/holdout/results.json")["pairs_table"])
    x = x.loc[x["gross_bp"].notna() & x["f"].ne("UB")]
    cost = 2 * (x["f"].map(lambda r: order_bp(costs, r)) + x["g"].map(lambda r: order_bp(costs, r)))
    net = x["gross_bp"] - cost
    per_day = net.groupby(x["date"]).sum()
    return HoldoutEvidence(
        status="read",
        nw_t=round(nw_t(per_day.to_numpy()), 2),
        verdict="re-read of the spent OPS-1 holdout (not a decision)",
        source="OPS-1/holdout/results.json (pairs_table); desk-v1",
        note=f"{len(x)} pairs without UB: net {net.mean():+.3f} bp per pair; NW t on the "
        f"{len(per_day)} days with a pair (H1's own t uses all eligible days)",
    )


def gsw_yield_move() -> pd.Series:
    """Absolute daily change in the Fed staff's 10-year par yield, indexed by session."""
    curve = load_gsw_curve()
    return curve["SVENPY10"].diff().abs().set_axis(pd.Index(curve["date"].dt.date))


def vol_day_correlation(
    net: pd.DataFrame, a: str, b: str, *, move: pd.Series | None = None
) -> tuple[float, int]:
    """Correlation of two sleeves on the top 5% of volatility days (PROCESS section 9).

    A volatility day is ranked by the absolute daily change of the Federal Reserve staff 10-year
    par yield (``SVENPY10``) among the sessions both sleeves cover. Descriptive, not a decision
    input.
    """
    if move is None:
        move = gsw_yield_move()
    shared = net[[a, b]].dropna()
    moves = move.reindex(shared.index).dropna()
    if len(moves) < 100:
        return math.nan, 0
    top = moves.index[moves >= moves.quantile(0.95)]
    pair = shared.loc[top]
    return float(pair.corr().iloc[0, 1]), len(pair)


@dataclass(frozen=True, slots=True, kw_only=True)
class Assessment:
    """Aggregates and working matrices for one run of the existing admission checks."""

    net: pd.DataFrame
    active: pd.DataFrame
    corr: pd.DataFrame
    stats: dict[str, dict[str, SleeveStats]]
    worst: dict[str, dict[str, float]]
    candidates: list[Candidate]
    admissions: list[Admission]

    @property
    def admitted(self) -> list[str]:
        """Sleeves passing every admission check, in evaluation order."""
        return [a.name for a in self.admissions if a.admitted]


def assess_sleeves(
    sleeves: list[Sleeve], streams: Mapping[str, Streams | Marking],
    evidence: Mapping[str, HoldoutEvidence],
) -> Assessment:  # fmt: skip
    """Evaluate the same gates on either booking convention."""
    net = pd.DataFrame({name: st.book["net_bp"].where(st.book["window"].isin(ADMISSION_WINDOWS))
                        for name, st in streams.items()}).sort_index().sort_index(axis=1).dropna(how="all")  # fmt: skip
    active = pd.DataFrame({name: st.book["active"] & st.book["window"].isin(ADMISSION_WINDOWS)
                           for name, st in streams.items()}).reindex(net.index)  # fmt: skip
    corr = correlations(net, min_obs=250)
    stats: dict[str, dict[str, SleeveStats]] = {}
    worst: dict[str, dict[str, float]] = {}
    candidates = []
    for s in sleeves:
        d = streams[s.name].admission
        stats[s.name] = {
            w: sleeve_stats(d.loc[d["window"].eq(w)])
            for w in (DEVELOPMENT, VALIDATION, HOLDOUT_SPENT)
            if d["window"].eq(w).any()
        }
        worst[s.name] = {w: float(d.loc[d["window"].eq(w), "net_bp"].min()) for w in stats[s.name]}
        pooled = d.loc[d["window"].isin(ADMISSION_WINDOWS), "net_bp"]
        mech = mechanism_line(s.signal if s.name != "GK-112C" else "GK-112C")
        candidates.append(
            Candidate(
                name=s.name,
                development=stats[s.name][DEVELOPMENT],
                validation=stats[s.name][VALIDATION],
                pooled_year_share=year_share(pooled)[0],
                mechanism=mech is not None,
                preregistered=s.preregistered,
                holdout=evidence.get(s.name),
                contains=s.contains,
            )
        )
        s.reconciled["mechanism"] = mech
    unknown = set(evidence) - {s.name for s in sleeves}
    if unknown:
        msg = f"holdout evidence for sleeves not built: {sorted(unknown)}"
        raise ValueError(msg)
    return Assessment(net=net, active=active, corr=corr, stats=stats, worst=worst, candidates=candidates,
                      admissions=admit(candidates, corr))  # fmt: skip


def _change(before: Any, after: Any) -> str:
    """A compact before/after cell for aggregate statistics."""
    return f"{_f(before, nd=4)} → {_f(after, nd=4)}"


def _admission_changes(before: Assessment, after: Assessment) -> list[str]:
    b = {c.name: c for c in before.candidates}
    a = {c.name: c for c in after.candidates}
    verdict = {v.name: v for v in before.admissions}, {v.name: v for v in after.admissions}
    check_ids = {HOLDOUT_CHECK: "H", FAMILY_CHECK: "F", "mechanism": "M",
                 "pre-registered rule": "P", "dev mean > 0": "D", "val mean > 0": "V",
                 "dev NW t >= 1": "T", "dev mean ex best 5 > 0": "D5",
                 "val mean ex best 5 > 0": "V5", "no year > 40% of net": "Y",
                 "no year > 40% of dev net": "YD", "no year > 60% of val net": "YV",
                 "corr with admitted < 0.3": "R"}  # fmt: skip
    lines = [
        "## Admission checks",
        "",
        "Failed checks are listed for every sleeve. A dash means no failed checks. "
        "The correlation check uses the highest pooled correlation with sleeves already admitted "
        "at that step. The order uses each view's development Newey-West t.",
        "",
        "H = spent holdout failed, F = contains a failed-holdout sleeve, M = mechanism, "
        "P = preregistration, D/V = positive development/validation mean, T = development t ≥ 1, "
        "D5/V5 = positive mean excluding five best sessions, Y/YD/YV = year share ≤ 40%/40%/60% "
        "in pooled/development/validation P&L, R = correlation with admitted sleeves < 0.30.",
        "",
        "| Sleeve | Rank | Failed checks | Admitted | Highest r at admission |",
        "|---|---:|---|---|---|",
    ]
    for name in sorted(b):
        v0, v1 = (verdict[i][name] for i in range(2))
        f0, f1 = (", ".join(check_ids[k] for k in v.failed) or "—" for v in (v0, v1))
        r0, r1 = (f"{_f(v.max_corr_with_admitted, nd=4)} ({v.corr_partner})"
                  if v.corr_partner else "—" for v in (v0, v1))  # fmt: skip
        lines.append(f"| {name} | {v0.order} → {v1.order} | {f0} → {f1} | "
                     f"{'yes' if v0.admitted else 'no'} → {'yes' if v1.admitted else 'no'} | {r0} → {r1} |")  # fmt: skip
    lines.extend([
        "", "### Values used by the checks", "",
        "| Sleeve | Dev mean | Val mean | Dev NW t | Dev ex best 5 | Val ex best 5 | Pooled year share | Dev year share | Val year share |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ])  # fmt: skip
    for name in sorted(b):
        c0, c1 = b[name], a[name]
        dev0, dev1, val0, val1 = c0.development, c1.development, c0.validation, c1.validation
        fields = [(dev0.mean_bp, dev1.mean_bp), (val0.mean_bp, val1.mean_bp), (dev0.nw_t, dev1.nw_t),
                  (dev0.mean_ex_best5_bp, dev1.mean_ex_best5_bp), (val0.mean_ex_best5_bp, val1.mean_ex_best5_bp),
                  (c0.pooled_year_share, c1.pooled_year_share), (dev0.year_share, dev1.year_share),
                  (val0.year_share, val1.year_share)]  # fmt: skip
        lines.append(f"| {name} | " + " | ".join(_change(*f) for f in fields) + " |")
    return lines


def _pair_correlations(
    view: Assessment, name: str, move: pd.Series
) -> tuple[tuple[float, int], ...]:
    eom = "EOM-1"
    net = view.net[[eom, name]].dropna()
    active = view.active.loc[net.index, [eom, name]].eq(True).all(axis=1)
    joint = net.loc[active]
    both = float(joint.corr().iloc[0, 1]) if len(joint) >= 30 else math.nan
    return (
        (float(view.corr.loc[eom, name]), len(net)),
        (both, len(joint)),
        vol_day_correlation(view.net, eom, name, move=move),
    )


def _eom_correlations(before: Assessment, after: Assessment, move: pd.Series) -> list[str]:
    lines = [
        "## Correlation with EOM-1",
        "",
        "Pearson r and session count in parentheses. Dates are pooled development and validation "
        "on the overlap of each pair's coverage. All shared requires 250 sessions and both active "
        "requires 30. Activity means each sleeve held a position at some point that session, "
        "including its fill days. Volatile dates are at or above the 95th percentile of the absolute daily "
        "change in the Fed staff 10-year par yield among shared dates with that series available "
        "(100 observations minimum). A dash means r is undefined.",
        "",
        "| Sleeve | All shared | Both active | Top 5% volatility |",
        "|---|---:|---:|---:|",
    ]
    for name in before.net.columns.drop("EOM-1"):
        p0, p1 = _pair_correlations(before, name, move), _pair_correlations(after, name, move)
        cells = [f"{_f(r0, nd=4)} ({n0}) → {_f(r1, nd=4)} ({n1})"
                 for (r0, n0), (r1, n1) in zip(p0, p1, strict=True)]  # fmt: skip
        lines.append(f"| {name} | " + " | ".join(cells) + " |")
    return lines


def _book_changes(before: Assessment, after: Assessment) -> list[str]:
    spans = calendar_windows(BOOK_FIRST, BOOK_SPLIT, BOOK_LAST)
    lines = [
        "## Book risk and weights",
        "",
        "The scoring fit uses development sd and shrunk correlation to 2018-12-31. "
        "The pooled fit uses development and validation. Both fits use the existing equal-risk "
        "rule and risk cap. The fixed pair illustrates sensitivity to EOM-1/AUC-1 overlap.",
        "",
        "| Book and fit | Weights before → after | Window | Daily sd | Worst session | Annual Sharpe | NW t |",
        "|---|---|---|---:|---:|---:|---:|",
    ]
    for label, fit_names in (
        ("Admitted", (before.admitted, after.admitted)),
        ("EOM-1 + AUC-1 (diagnostic)", (["EOM-1", "AUC-1"],) * 2),
    ):
        for fit, span in (("development", spans[DEVELOPMENT]), ("pooled", None)):
            books = []
            for view, names in zip((before, after), fit_names, strict=True):
                if not names:
                    break
                wide = view.net.loc[:, names]
                sample = wide if span is None else wide.loc[span[0] : span[1]]
                books.append(build_book(wide, sample.std(ddof=1), spans, corr_span=span))
            if len(books) != 2:
                continue
            b0, b1 = books
            weights = " → ".join(
                ", ".join(f"{n} {w:.3f}" for n, w in b.weights.weights.items()) for b in books
            )
            for window in ADMISSION_WINDOWS:
                s0, s1 = b0.stats[window], b1.stats[window]
                cells = [_change(getattr(s0, field_), getattr(s1, field_))
                         for field_ in ("sd_bp", "worst_day_bp", "sharpe", "nw_t")]  # fmt: skip
                lines.append(
                    f"| {label}, {fit} | {weights} | {window} | " + " | ".join(cells) + " |"
                )
    lines.extend(["", "### Sleeve daily risk in its study windows", "",
                  "| Sleeve | Dev sd | Val sd | Dev worst session | Val worst session |",
                  "|---|---:|---:|---:|---:|"])  # fmt: skip
    for name in sorted(before.stats):
        cells = [
            _change(before.stats[name][w].sd_bp, after.stats[name][w].sd_bp)
            for w in ADMISSION_WINDOWS
        ]
        cells.extend(
            _change(before.worst[name][w], after.worst[name][w]) for w in ADMISSION_WINDOWS
        )
        lines.append(f"| {name} | " + " | ".join(cells) + " |")
    return lines


def write_mtm_comparison(
    sleeves: list[Sleeve], streams: Mapping[str, Streams], before: Assessment,
    evidence: Mapping[str, HoldoutEvidence], costs: Mapping[str, desk_cost.DeskCost],
) -> None:  # fmt: skip
    """Replay MTM and write an aggregate-only comparison of both ledger builds."""
    marked = {}
    for sleeve in sleeves:
        name = sleeve.name
        st = streams[name]
        legacy = Marking(book=st.book, admission=st.admission, open=st.open)
        try:
            trades = (panel_trade_rows(sleeve, costs) if name in {"EOM-1", "FOMC-1 H1"}
                      else sleeve.trades)  # fmt: skip
            if trades is not None:
                trades = trades.loc[~(trades["net_bp"].eq(0) & trades["gross_bp"].fillna(0).eq(0))]
            marked[name] = replay_sleeve(name, sleeve.window_key, trades, data=DATA_DIR,
                                         calendar=SESSIONS, legacy=legacy)  # fmt: skip
        except MarkUnavailableError as exc:
            marked[name] = replace(legacy, failures=(str(exc),))
        replay = marked[name]
        LOG.info("MTM %-16s %d/%d rows, max raw error %.3g bp: %s", name, replay.marked, replay.holds,
                 replay.max_error_bp, "; ".join(replay.failures) or "reconciled")  # fmt: skip
    after = assess_sleeves(sleeves, marked, evidence)
    move = gsw_yield_move()
    auc_exit, auc_mark = (_pair_correlations(view, "AUC-1", move) for view in (before, after))
    auc_both_before = _f(auc_exit[1][0], nd=4) if math.isfinite(auc_exit[1][0]) else "undefined"
    replays = [r for name, r in marked.items() if r.marked and name != "SPK-1 H1"]
    fallback = sum(bool(r.failures) for r in marked.values())
    lines = [
        "# Daily mark-to-market ledger comparison",
        "",
        f"Exit-day ledger admitted **{', '.join(before.admitted) or 'none'}**. "
        f"The MTM ledger admits **{', '.join(after.admitted) or 'none'}**. "
        f"{'No admission decision changed.' if set(before.admitted) == set(after.admitted) else 'Admission decisions changed.'}",
        "",
        f"EOM-1 and AUC-1 share {auc_mark[1][1]} active sessions. The correlation on those sessions "
        f"went from {auc_both_before} to {_f(auc_mark[1][0], nd=4)}. On the top 5% of volatility "
        f"days it moved from {_f(auc_exit[2][0], nd=4)} to {_f(auc_mark[2][0], nd=4)}. "
        "AUC-1 still fails the spent-holdout check.",
        "",
        f"The build re-marks {sum(r.marked for r in replays):,} multi-day ledger rows across "
        f"{len(replays)} sleeves in development and validation. {fallback} multi-day sleeves retain "
        "exit-day booking. Variant and parent rows can represent the same underlying trade.",
        "",
        "Each cell reads exit booking → MTM. P&L statistics are yield bp per USD 3k DV01 unit. "
        "The comparison uses the existing development and validation windows, cost basis and gates. "
        "A trade's daily P&L stays in its study window for admission. Calendar-dated book P&L "
        "feeds the correlations, book standard deviations and weights. AUC-1 and AUC-1b are "
        "same-session trades and retain their original booking. SPK-1 H1 also opens and closes on "
        "the same session. Recovered fill dates remove its previous-day exposure from the old ledger. "
        "[Book design](../../BOOK_2026-12-07.md) [R1 re-review](../review_agy/REVIEW_v1_1.md)",
        "",
        "## Valuation and reconciliation",
        "",
        "The 15:00 New York mark uses a completed one-minute bar. The close stamped 14:59 "
        "can be used at 15:00. Entries and exits use each study's fill convention. A missing "
        "intermediate mark carries the last value until a new same-contract mark or fill. "
        "Rolling sleeves follow their study's marked-session grid and contract changes. "
        "FPUT-1 uses its original close of the 15:00-start bar for its fills and the completed "
        "14:59 bar for interim 15:00 valuations. ROLL-2 and RREV-1 use their original settlement "
        "fallback for fills without a listed spread bar. "
        "Each ledger row's existing round-trip or aggregate cost is split between its outer "
        "entry and exit sessions, including any turnover and roll fees already in its net. "
        "The original cost models apply to STIR and listed spreads. "
        "[Study mark and cost conventions](../../signals/PROCESS.md)",
        "",
        "Each replayed row reconciles independently in gross and net to 1e-9 bp. "
        "The largest raw difference shows the error before the reconciliation adjustment. The "
        "adjustment is allowed within half the last published gross digit plus any weight "
        "rounding bound, computed from the independent unit return. FOMC-1 H1 rounds gross in "
        "price bp. FPUT-1 reports two rounded gross components. Each verified rounding residual "
        "is assigned to the exit fill session. Any discrepancy beyond source precision or "
        "unavailable fill preserves the sleeve's exit booking for development and validation. "
        "The extracts end before the four affected spent-holdout streams, which retain exit booking.",
        "",
        "| Sleeve | Marked / candidate rows | Spent rows at exit | Interim marks missing | Fill dates recovered | Rounded rows | Largest raw difference (bp) | Exit-booking reason |",
        "|---|---:|---:|---:|---:|---:|---:|---|",
    ]
    for name, replay in sorted(marked.items()):
        if replay.holds or replay.spent or replay.failures:
            error = f"{replay.max_error_bp:.3g}" if replay.marked or replay.max_error_bp else "—"
            lines.append(f"| {name} | {replay.marked} / {replay.holds} | {replay.spent} | "
                         f"{replay.missing_marks} | {replay.changed_dates} | {replay.rounded} | "
                         f"{error} | {' / '.join(replay.failures) or '—'} |")  # fmt: skip
    lines.extend(["", *_admission_changes(before, after), "", *_eom_correlations(before, after, move),
                  "", *_book_changes(before, after), ""])  # fmt: skip
    out = OUT_PUBLIC / "mtm" / "REPORT.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as directory:
        staged = Path(directory) / out.name
        staged.write_text("\n".join(lines))
        staged.replace(out)
    LOG.info("wrote %s", out.relative_to(REPO_ROOT))


def main() -> None:  # noqa: PLR0912, PLR0915  (one build script; steps follow the docstring)
    """Build sleeves, statistics, admission and the version-1 book; write outputs."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--mtm-report", action="store_true", help="compare daily marks with exit booking"
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    if not os.environ.get("USTALPHA_DATA_DIR"):
        msg = "set USTALPHA_DATA_DIR to the local data tree"
        raise SystemExit(msg)
    costs = desk_cost.load()
    config = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())
    keys = {
        "fomc1", "eom1", "ofi1", "auc1", "gk112", "seas1", "seas2", "ann1", "att1", "auc2",
        "carry1", "tsm1", "fly1", "intl1", "hlw1", "emr1", "eqs1", "inv1", "mmom1", "opx1", "pfd1",
        "roll2", "seas3", "sep1", "spk1", "stir1", "vol1", "zq1", "oni1", "liq1", "coi1", "cycle1",
        "pol1", "sup1", "xmom1", "vvr1", "tail1", "ref1", "ops1", "fput1",
    }  # fmt: skip
    windows = {k: window_set(k, config[k], holdout_run=k in RUN_HOLDOUTS) for k in keys}

    sleeves = panel_sleeves(windows) + committed_sleeves(costs, windows)
    for builder in (eom1_zf_sleeve, auc1b_sleeve):
        sleeves.append(builder(costs))
    evidence = dict(HOLDOUT_EVIDENCE) | {"OPS-1 H1 ex-R1": ops1_ex_r1_holdout(costs)}

    streams: dict[str, Streams] = {}
    for s in sleeves:
        reconcile(s)
        streams[s.name] = build_daily(s, windows[s.window_key])
        LOG.info("%-16s %5d sessions", s.name, len(streams[s.name].book))
    base = assess_sleeves(sleeves, streams, evidence)
    if args.mtm_report:
        write_mtm_comparison(sleeves, streams, base, evidence, costs)
        return

    net, active, corr = base.net, base.active, base.corr
    stats, candidates, admissions, admitted = (
        base.stats,
        base.candidates,
        base.admissions,
        base.admitted,
    )
    long = pd.concat(
        [st.book.reset_index().assign(sleeve=name) for name, st in streams.items()],
        ignore_index=True,
    )
    admission_long = pd.concat(
        [st.admission.reset_index().assign(sleeve=name) for name, st in streams.items()],
        ignore_index=True,
    )
    both_active = {}
    for a in net.columns:
        for b in net.columns:
            if a < b:
                m = active[a].fillna(False).astype(bool) & active[b].fillna(False).astype(bool)
                if m.sum() >= 30:
                    both_active[a, b] = (float(net.loc[m, [a, b]].corr().iloc[0, 1]), int(m.sum()))
    LOG.info("admitted: %s", admitted)
    # Sensitivity: the first ledger (no holdout check) and AUC-1 treated as unspent.
    no_holdout = [
        a.name for a in admit([replace(c, holdout=None) for c in candidates], corr) if a.admitted
    ]
    auc1_open = [
        a.name
        for a in admit(
            [replace(c, holdout=None) if c.name == "AUC-1" else c for c in candidates], corr
        )
        if a.admitted
    ]
    cost_of = {s.name: s.cost_id for s in sleeves}
    desk_only = [n for n in admitted if cost_of[n].startswith(DESK_COST_PREFIX)]

    # Version-1.1 book on the admitted sleeves. Scoring weights: sd and correlation from the
    # development window only (F8); forward weights: development plus validation (reported).
    book_windows = calendar_windows(BOOK_FIRST, BOOK_SPLIT, BOOK_LAST)
    dev_span = book_windows[DEVELOPMENT]
    # The development sd uses the book's development span, the same cutoff as the correlation
    # (v1.1 re-review N3: a sleeve's own development window may run past BOOK_SPLIT).
    in_dev = (net.index >= dev_span[0]) & (net.index <= dev_span[1])
    sd_dev = pd.Series({n: float(net.loc[in_dev, n].dropna().std(ddof=1)) for n in admitted})
    sd_pooled = pd.Series({n: float(net[n].dropna().std(ddof=1)) for n in admitted})
    by_sleeve = {s.name: s for s in sleeves}
    book_out: dict[str, Any] = {"admitted": admitted}
    if admitted:
        wide = net.loc[:, admitted]
        book = build_book(wide, sd_dev, book_windows, corr_span=dev_span)
        forward = build_book(wide, sd_pooled, book_windows)
        loo = (
            leave_one_out(wide, sd_dev, book_windows, corr_span=dev_span)
            if len(admitted) > 1
            else {}
        )
        roots = {s.name: s.roots for s in sleeves}
        overlap = shared_contract_sessions(active.loc[:, admitted], roots)
        size = SizeInputs(
            legs={n: by_sleeve[n].legs_per_trade() for n in admitted},
            open_trades=pd.DataFrame({n: streams[n].open for n in admitted}),
            desk_ranges={
                n: (
                    tuple((costs[r].dv01_min_k, costs[r].dv01_max_k) for r in roots[n])
                    if cost_of[n].startswith(DESK_COST_PREFIX)
                    else None
                )
                for n in admitted
            },
            covered={"union": book.pnl.index, "all_covered": wide.dropna(how="any").index},
        )
        pairs: dict[str, Any] = {}
        pair_sleeves = admitted + [n for n in auc1_open if n not in admitted]
        for i, a in enumerate(pair_sleeves):
            for b in pair_sleeves[i + 1 :]:
                x, y = sorted((a, b))
                ba = both_active.get((x, y))
                vc, vn = vol_day_correlation(net, a, b)
                pairs[f"{a} vs {b}"] = {
                    "all_shared": _round(float(corr.loc[a, b]), 4),
                    "both_active": _round(ba[0], 4) if ba else None,
                    "both_active_sessions": ba[1] if ba else 0,
                    "top5pct_vol_days": _round(vc, 4),
                    "top5pct_vol_sessions": vn,
                }
        book_out |= {
            "windows": {k: [str(a), str(b)] for k, (a, b) in book_windows.items()},
            "weights_note": "book: weights from development-only sd and correlation (the validation row scores weights fitted without validation); forward: weights from development+validation sd and correlation (the weights a forward book would start with)",
            "book": book_dict(book),
            "forward_weights_book": book_dict(forward),
            "leave_one_out": {k: book_dict(v) for k, v in loo.items()},
            "netting": {
                "method": "daily level only: minute positions are not in the committed outputs, so no netting is applied and each sleeve pays its own cost (conservative where sleeves overlap)",
                "same_root_jointly_active_sessions": {f"{a} | {b}": n for (a, b), n in overlap.items()},
            },
            "admitted_pair_correlations": pairs,
        }  # fmt: skip
        book_out["cost_id_per_sleeve"] = {n: cost_of[n] for n in admitted}
        book_out["usd_5k_per_day"] = usd_target(book, 5000.0, size, book_windows)
        if desk_only and desk_only != admitted:
            desk_book = build_book(
                net.loc[:, desk_only], sd_dev.loc[desk_only], book_windows, corr_span=dev_span
            )
            book_out["desk_v1_only"] = book_dict(desk_book) | {
                "excluded": [n for n in admitted if n not in desk_only],
            }
        elif desk_only:
            book_out["desk_v1_only"] = {"same_as_book": True}
        pd.DataFrame({"book_net_bp": book.pnl}).to_parquet(
            _staged(OUT_LOCAL / "book_daily.parquet")
        )
    book_out["admission_sensitivity"] = {
        "without_holdout_check": no_holdout,
        "auc1_treated_as_unspent": auc1_open,
    }
    if auc1_open != admitted and len(auc1_open) > 1:
        sd_open = pd.Series({n: float(net.loc[in_dev, n].dropna().std(ddof=1)) for n in auc1_open})
        open_book = build_book(net.loc[:, auc1_open], sd_open, book_windows, corr_span=dev_span)
        book_out["admission_sensitivity"]["auc1_treated_as_unspent_book"] = {
            w: _round(stats_dict_book(st), 4) for w, st in open_book.stats.items()
        }

    # Local outputs.
    OUT_LOCAL.mkdir(parents=True, exist_ok=True)
    _write_parquet(long, OUT_LOCAL / "daily_streams.parquet")
    _write_parquet(admission_long, OUT_LOCAL / "admission_streams.parquet")
    _write_parquet(corr.reset_index(), OUT_LOCAL / "correlation.parquet")

    # Public aggregates.
    rows = []
    by_name = {a.name: a for a in admissions}
    for s in sleeves:
        a = by_name[s.name]
        adm = streams[s.name].admission
        rows.append(
            {
                "sleeve": s.name,
                "signal": s.signal,
                "variant": s.variant,
                "window_key": s.window_key,
                "roots": list(s.roots),
                "cost_id": s.cost_id,
                "preregistered": s.preregistered,
                "selection": s.selection,
                "source": s.source,
                "mechanism": s.reconciled.get("mechanism"),
                "contains": list(s.contains),
                "stats": {w: stats_dict(v) for w, v in stats[s.name].items()},
                "pooled_year_share": _round(year_share(adm.loc[adm["window"].isin(ADMISSION_WINDOWS), "net_bp"])[0], 4),
                "admission": {
                    "order": a.order,
                    "admitted": a.admitted,
                    "failed": list(a.failed),
                    "max_corr_with_admitted": _round(a.max_corr_with_admitted, 4),
                    "corr_partner": a.corr_partner,
                    "notes": list(a.notes),
                },
                "holdout_run": _holdout_dict(evidence.get(s.name)),
                "max_abs_corr_any_sleeve": _round(float(corr.loc[s.name].drop(s.name).abs().max()), 4),
                "reconciliation": _round({k: v for k, v in s.reconciled.items() if k != "mechanism"}, 4),
                "notes": s.notes,
            }
        )  # fmt: skip
    result = {
        "built": str(date.today()),
        "version": "1.1 (after the Antigravity audit, research/book/review_agy/RESPONSE.md)",
        "design": "research/BOOK_2026-12-07.md sections 2-3 and 7b",
        "units": "yield bp per session per USD 3k DV01 unit (baskets: USD 3k DV01 per leg), net of the decision cost at USD 3k DV01 per order; booked on the exit session; flat sessions count",
        "windows_used": "development and validation of configs/holdouts.toml; admission statistics keep each trade in its study's window (decision date), the book books it on the exit session; coverage starts at the window start; holdout_spent only for holdouts already run, never in admission",
        "admission_rule": "not excluded by a decision holdout already run and failed (its own, or one on the same trades or events; HOLDOUTS.md); not holding the trades of a sleeve whose holdout failed (such a sleeve enters only as its complement, judged on its own); mechanism; pre-registered primary/H1/H2 rule (round-2 picks and post-hoc variants are information only); net mean > 0 in development AND validation; development NW t >= 1.0; mean without the 5 best days > 0 in both; no calendar year > 40% of the pooled development+validation net, > 40% of the development net or > 60% of the validation net; correlation (all shared sessions, >= 250) with every admitted sleeve < 0.3; evaluated in order of development NW t",
        "counts": {"built": len(sleeves), "skipped": len(SKIPPED), "admitted": len(admitted)},
        "sleeves": rows,
        "skipped": [{"name": k.name, "signal": k.signal, "variant": k.variant, "reason": k.reason, "published": k.published} for k in SKIPPED],
        "correlation_all_shared": _round(corr.to_dict(), 3),
        "book_v1": book_out,
    }  # fmt: skip
    OUT_PUBLIC.mkdir(parents=True, exist_ok=True)
    (OUT_PUBLIC / "ledger.json").write_text(json.dumps(result, indent=1, allow_nan=False) + "\n")
    (OUT_PUBLIC / "ledger.md").write_text(render_markdown(result))
    LOG.info("wrote %s and %s", OUT_PUBLIC / "ledger.json", OUT_LOCAL)


def _staged(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _write_parquet(frame: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as directory:
        staged = Path(directory) / path.name
        frame.to_parquet(staged, index=False)
        staged.replace(path)


# ---------------------------------------------------------------- markdown


def _f(x: Any, nd: int = 3, sign: bool = True) -> str:
    if x is None or (isinstance(x, float) and not math.isfinite(x)):
        return "—"
    if isinstance(x, float):
        return f"{x:+.{nd}f}" if sign else f"{x:.{nd}f}"
    return str(x)


def _hold_cell(h: Mapping[str, Any] | None) -> str:
    return f"{h['status']} {_f(h['nw_t'], 2)}" if h else "—"


def _merge_same(rows: list[tuple[str, Any]]) -> list[tuple[str, Any]]:
    """Rows with identical values merged into one, their labels joined with ' = '."""
    merged: list[tuple[list[str], Any]] = []
    for label, value in rows:
        for labels, seen in merged:
            if seen == value:
                labels.append(label)
                break
        else:
            merged.append(([label], value))
    return [(" = ".join(labels), value) for labels, value in merged]


def _stats_table(w: Any, rows: list[tuple[str, Mapping[str, Any]]]) -> None:
    w("| book | window | sessions | mean bp/session/unit | sd | Sharpe | NW t | worst day bp |")
    w("|---|---|---:|---:|---:|---:|---:|---:|")
    for label, stats in _merge_same(rows):
        for name, s in stats.items():
            w(f"| {label} | {name} | {s['sessions']} | {_f(s['mean_bp'], 4)} | "
              f"{_f(s['sd_bp'], 3, False)} | {_f(s['sharpe'], 2)} | {_f(s['nw_t'], 2)} | "
              f"{_f(s['worst_day_bp'], 2)} |")  # fmt: skip
    w("")


def _render_desk_only(w: Any, book: Mapping[str, Any]) -> None:
    """The book of admitted desk-v1 sleeves only (information)."""
    d = book.get("desk_v1_only")
    if not d:
        return
    w("### Desk-v1 sleeves only (information)")
    w("")
    if d.get("same_as_book"):
        w("Every admitted sleeve is costed at desk-v1; the desk-only book is the book above.")
        w("")
        return
    w(f"Leaves out {', '.join(d['excluded'])} (cost not desk-v1). Same construction.")
    w("")
    _stats_table(w, [("desk-v1 only", d["stats"])])
    w("Weights: " + ", ".join(f"{n} {_f(v, 3, False)}" for n, v in d["weights"].items()) + ".")
    w("")


def _without(d: Mapping[str, Any], key: str) -> dict[str, Any]:
    return {k: v for k, v in d.items() if k != key}


def _render_usd_target(w: Any, book: Mapping[str, Any]) -> None:
    """Arithmetic: units of USD 3k DV01 for a mean of USD 5k a day, and the DV01 it implies."""
    w("## What it takes to reach USD 5k a day")
    w("")
    w("Arithmetic only, from the book's mean net bp per session per unit: one unit is USD 3k DV01 "
      "of total allocation (weights sum to one; a basket sleeve's share carries USD 3k DV01 on each "
      "of its legs), so one bp on one unit is USD 3,000. Units = 5,000 / (mean bp x 3,000); "
      "allocation DV01 = units x USD 3,000. A sleeve's DV01 per order is its weight x the allocation "
      "DV01; the peak daily gross DV01 adds, on each session, weight x allocation DV01 x legs per "
      "trade x trades open, and takes the largest session. `fitted range` says whether the order "
      "size lies inside the size range the desk cost table was fitted on, for every root the sleeve "
      "trades (the range and the cost are private). No claim is made about capacity, market impact "
      "or cost at that size: every cost here is the decision cost at USD 3k DV01 per order, and "
      "these are the windows the sleeves were chosen on.")  # fmt: skip
    w("")
    w(
        "| coverage | window | mean bp/session/unit | USD/session/unit | units for USD 5k | allocation DV01 (USD) | daily sd at that size (USD) | peak daily gross DV01 (USD) |"
    )
    w("|---|---|---:|---:|---:|---:|---:|---:|")
    target = book.get("usd_5k_per_day", {})
    for key, t in target.items():
        twin = target.get(key.replace("all_covered:", "union:"))
        if (
            t["coverage"] == "all_covered"
            and twin
            and _without(t, "coverage") == _without(twin, "coverage")
        ):
            continue  # identical to the union row (one sleeve, or equal coverage)
        w(f"| {t['coverage'].replace('_', ' ')} | {t['window']} | {_f(t['mean_bp_per_session_per_unit'], 4)} | "
          f"{t['usd_per_session_per_unit']:,.0f} | {t['units']:,.1f} | {t['allocation_dv01_usd']:,.0f} | "
          f"{t['daily_sd_usd_at_that_size']:,.0f} | {t['peak_daily_gross_dv01_usd']:,.0f} |")  # fmt: skip
    w("")
    w("Per sleeve (union coverage):")
    w("")
    w(
        "| coverage | window | sleeve | DV01 per order (USD) | legs per trade | most trades open | fitted range |"
    )
    w("|---|---|---|---:|---:|---:|---|")
    for t in target.values():
        if t["coverage"] != "union":
            continue
        for n, v in t["sleeves"].items():
            w(f"| {t['coverage'].replace('_', ' ')} | {t['window']} | {n} | {v['per_order_dv01_usd']:,.0f} | "
              f"{v['legs_per_trade']} | {v['max_trades_open']} | {v['fitted_cost_range']} |")  # fmt: skip
    w("")


def render_markdown(r: Mapping[str, Any]) -> str:  # noqa: PLR0912, PLR0915
    """The committed ledger table and the book summary (aggregates only)."""
    out: list[str] = []
    w = out.append
    book = r["book_v1"]
    w("# BOOK sleeve ledger, version 1.1")
    w("")
    w(f"Built {r['built']} by `scripts/build_book_ledger.py` from the design in `{r['design']}`; "
      f"version {r['version']}. Every number is an aggregate of daily net P&L in yield bp per "
      "session per USD 3k DV01 unit (baskets: USD 3k DV01 on every leg), net of the sleeve's "
      "decision cost at USD 3k DV01 per order, booked on the exit session; flat sessions count. Only "
      "the development and validation windows of `configs/holdouts.toml` are used; admission "
      "statistics keep each trade in the window its study assigned (decision date); a holdout "
      "already run appears as `holdout_spent` and its stream never enters admission; only the "
      "published verdict of a decision holdout already run counts, and only to exclude (a failed "
      "holdout, its own or one on the same trades). No daily series is committed.")  # fmt: skip
    w("")
    w("**These windows were used to choose and judge every sleeve, so the book's Sharpe on them is "
      "optimistic.** Every admitted sleeve's historical holdout is already spent, so the book has "
      "no unspent historical holdout: it is judged on its forward ledger only (BOOK section 7b).")  # fmt: skip
    w("")
    c = r["counts"]
    w(f"Sleeves built: {c['built']}. Variants skipped: {c['skipped']} (listed at the end). "
      f"Admitted: {c['admitted']}.")  # fmt: skip
    w("")
    w("## Admission rule")
    w("")
    w(r["admission_rule"] + ".")
    w("")
    w("## Version-1.1 book")
    w("")
    if book.get("book"):
        b = book["book"]
        fw = book["forward_weights_book"]
        win = book["windows"]
        w(f"Sleeves: {', '.join(b['sleeves'])}. Book windows by calendar: development "
          f"{win['development'][0]}..{win['development'][1]}, validation {win['validation'][0]}.."
          f"{win['validation'][1]}; a sleeve outside its own development/validation coverage is "
          "flat in the book (`union`); `all covered` keeps only sessions every sleeve covers. "
          f"Weights: {book['weights_note']}.")  # fmt: skip
        w("")
        _stats_table(
            w,
            [
                ("dev-sd weights, union", b["stats"]),
                ("dev-sd weights, all covered", b["stats_all_covered"]),
                ("dev+val-sd weights, union", fw["stats"]),
                ("dev+val-sd weights, all covered", fw["stats_all_covered"]),
            ],
        )
        w(
            "| sleeve | weight (dev sd) | weight (dev+val sd) | risk share | cost ID | holdout already run (reported only) |"
        )
        w("|---|---:|---:|---:|---|---|")
        for n in b["sleeves"]:
            h = next(x["holdout_run"] for x in r["sleeves"] if x["sleeve"] == n)
            hold = f"{h['status']}, t {_f(h['nw_t'], 2)} ({h['verdict']})" if h else "not run"
            sp = next(x for x in r["sleeves"] if x["sleeve"] == n)["stats"].get(HOLDOUT_SPENT)
            if h and sp:  # v1.1 re-review R3: the spent holdout's own stream, beside the verdict
                hold += (
                    f"; its stream: mean {_f(sp['mean_bp'], 4)}, ex-best-5 "
                    f"{_f(sp['mean_ex_best5_bp'], 4)}, top year {sp['top_year']} "
                    f"{sp['year_share']:.0%}"
                )
            w(f"| {n} | {_f(b['weights'][n], 3, False)} | {_f(fw['weights'][n], 3, False)} | "
              f"{_f(b['risk_share'][n], 3, False)} | {book['cost_id_per_sleeve'][n]} | {hold} |")  # fmt: skip
        w("")
        cap = "binding" if b["cap_binding"] else ("not binding" if b["cap_feasible"] else
              f"infeasible with {len(b['sleeves'])} sleeve(s) (needs at least 5); equal risk kept")  # fmt: skip
        shrink = (
            f"Schafer-Strimmer correlation shrinkage {_f(b['correlation_shrinkage'], 3, False)} on "
            f"{b['sessions_shared_by_all_sleeves']} development sessions covered by every sleeve; "
            if len(b["sleeves"]) > 1
            else "One sleeve: no correlation to estimate; "
        )
        w(f"{shrink}20% risk cap {cap}. Weights sum to one (P&L per USD 3k DV01 unit of total "
          "allocation); scaling to a target daily sd leaves Sharpe unchanged.")  # fmt: skip
        w("")
        w("Netting: " + book["netting"]["method"] + ". Sessions on which two admitted sleeves "
          "trading a common root are both active: "
          + (", ".join(f"{k} {v}" for k, v in book["netting"]["same_root_jointly_active_sessions"].items()) or "none")
          + ".")  # fmt: skip
        w("")
        if book["leave_one_out"]:
            w("Leave one out (dev-sd weights):")
            w("")
            w("| left out | dev Sharpe | dev mean | val Sharpe | val mean | val worst day |")
            w("|---|---:|---:|---:|---:|---:|")
            for n, lb in book["leave_one_out"].items():
                d, v = lb["stats"]["development"], lb["stats"]["validation"]
                w(f"| {n} | {_f(d['sharpe'], 2)} | {_f(d['mean_bp'], 4)} | {_f(v['sharpe'], 2)} | "
                  f"{_f(v['mean_bp'], 4)} | {_f(v['worst_day_bp'], 2)} |")  # fmt: skip
            w("")
        pairs = book["admitted_pair_correlations"]
        if pairs:
            w("Correlation of admitted sleeves, and of the AUC-1 sensitivity book's sleeves (PROCESS "
              "section 9: all shared sessions, sessions both are active, and the top 5% of volatility "
              "days, ranked by the absolute daily change of the Fed staff 10-year par yield among "
              "shared sessions; a dash: one sleeve books no P&L on those sessions, or too few):")  # fmt: skip
            w("")
            w("| pair | all shared | both active (sessions) | top 5% vol days (sessions) |")
            w("|---|---:|---:|---:|")
            for k, v in pairs.items():
                w(f"| {k} | {_f(v['all_shared'], 3)} | {_f(v['both_active'], 3)} ({v['both_active_sessions']}) | "
                  f"{_f(v['top5pct_vol_days'], 3)} ({v['top5pct_vol_sessions']}) |")  # fmt: skip
            w("")
        _render_desk_only(w, book)
        _render_usd_target(w, book)
    else:
        w("No sleeve passed admission; no book was built.")
        w("")
    sens = book.get("admission_sensitivity", {})
    if sens:
        w("## Admission sensitivity (information only)")
        w("")
        w(
            f"- Without the holdout and family checks (as in the first ledger): {', '.join(sens['without_holdout_check']) or 'none'}."
        )
        w(f"- With AUC-1 treated as unspent (its own H1 was never run on its holdout; AUC-1b, its "
          f"round-2 design on the same auctions, was, and failed): "
          f"{', '.join(sens['auc1_treated_as_unspent']) or 'none'}.")  # fmt: skip
        ob = sens.get("auc1_treated_as_unspent_book")
        if ob:
            w("  That book: " + "; ".join(
                f"{k} Sharpe {_f(v['sharpe'], 2)}, mean {_f(v['mean_bp'], 4)} bp, worst day {_f(v['worst_day_bp'], 2)}"
                for k, v in ob.items()) + ".")  # fmt: skip
        w("")
    w("## Every sleeve")
    w("")
    w("Dev and val (admission view: each trade in its study's window): sessions / active "
      "sessions, mean net bp per session, sqrt(252) Sharpe, NW t, mean without the 5 best days. "
      "`year` is the largest share of net from one calendar year: pooled dev+val / dev / val. "
      "`prereg` marks a pre-registered primary/H1/H2 rule. "
      "`corr` is the largest correlation with a sleeve admitted before it. `holdout` "
      "is a decision holdout already run: `failed` excludes the sleeve (check "
      f"'{HOLDOUT_CHECK}'); `passed`, `watch` and `read` are reported only. Rows are in admission "
      "order (development NW t, highest first).")  # fmt: skip
    w("")
    w(
        "| # | sleeve | variant | cost | prereg | dev sess/act | dev mean | dev SR | dev t | dev ex5 | val sess/act | val mean | val SR | val t | val ex5 | year pooled/dev/val | corr | holdout | result | failing checks |"
    )
    w(
        "|---:|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---|---|---|"
    )
    for s in sorted(r["sleeves"], key=lambda x: x["admission"]["order"]):
        d, v, a = s["stats"]["development"], s["stats"]["validation"], s["admission"]
        cost = s["cost_id"].split(" ")[0]
        yrs = "/".join(
            _f(x, 2, False) for x in (s["pooled_year_share"], d["year_share"], v["year_share"])
        )
        w(f"| {a['order']} | {s['sleeve']} | `{s['variant']}` | {cost} | {'yes' if s['preregistered'] else 'no'} | {d['sessions']}/{d['active']} | "
          f"{_f(d['mean_bp'], 4)} | {_f(d['sharpe'], 2)} | {_f(d['nw_t'], 2)} | {_f(d['mean_ex_best5_bp'], 4)} | "
          f"{v['sessions']}/{v['active']} | {_f(v['mean_bp'], 4)} | {_f(v['sharpe'], 2)} | {_f(v['nw_t'], 2)} | "
          f"{_f(v['mean_ex_best5_bp'], 4)} | {yrs} | "
          f"{_f(a['max_corr_with_admitted'], 2)} | {_hold_cell(s['holdout_run'])} | "
          f"{'**admitted**' if a['admitted'] else 'not admitted'} | "
          f"{'; '.join(a['failed']) or '—'} |")  # fmt: skip
    w("")
    w("## Mechanism, selection and source of each sleeve")
    w("")
    w("| sleeve | mechanism (first sentence of the README or FINAL) | selection | source |")
    w("|---|---|---|---|")
    for s in sorted(r["sleeves"], key=lambda x: x["admission"]["order"]):
        mech = s["mechanism"] or "**no written mechanism**"
        w(f"| {s['sleeve']} | {mech} | {s['selection']} | `{s['source']}` |")
    w("")
    spent = [s for s in r["sleeves"] if "holdout_spent" in s["stats"]]
    if spent:
        w("## Spent holdouts (reported, never used in admission)")
        w("")
        w("| sleeve | sessions/active | mean | Sharpe | NW t |")
        w("|---|---:|---:|---:|---:|")
        for s in spent:
            h = s["stats"]["holdout_spent"]
            w(f"| {s['sleeve']} | {h['sessions']}/{h['active']} | {_f(h['mean_bp'], 4)} | "
              f"{_f(h['sharpe'], 2)} | {_f(h['nw_t'], 2)} |")  # fmt: skip
        w("")
    held = [s for s in r["sleeves"] if s["holdout_run"]]
    if held:
        w(
            "## Decision holdouts already run (published results; `failed` excludes, the rest reported only)"
        )
        w("")
        w("| sleeve | status | NW t (net) | verdict | source | note |")
        w("|---|---|---:|---|---|---|")
        for s in held:
            h = s["holdout_run"]
            w(
                f"| {s['sleeve']} | {h['status']} | {_f(h['nw_t'], 2)} | {h['verdict']} | {h['source']} | {h['note']} |"
            )
        w("")
    w("## Reconciliation and notes")
    w("")
    for s in r["sleeves"]:
        rec = s["reconciliation"]
        bits = []
        for label, val in rec.items():
            bits.append(f"{label}: {json.dumps(val)}")
        bits += s["notes"]
        if bits:
            w(f"- **{s['sleeve']}**: " + "; ".join(bits))
    w("")
    w("## Skipped variants")
    w("")
    w("| variant | signal | reason | published result |")
    w("|---|---|---|---|")
    for k in r["skipped"]:
        w(f"| {k['name']} (`{k['variant']}`) | {k['signal']} | {k['reason']} | {k['published']} |")
    w("")
    return "\n".join(out)


if __name__ == "__main__":
    main()
