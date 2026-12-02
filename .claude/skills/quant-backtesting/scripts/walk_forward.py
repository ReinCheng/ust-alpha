#!/usr/bin/env python3
"""Refit a strategy model on chronological rows with observable labels and score out of sample."""

from __future__ import annotations

import argparse
from collections.abc import Callable, Sequence
from math import isfinite
from pathlib import Path

import pandas as pd
from inputs import numbers, optional_utc, require_columns, utc

TIMESTAMPS = ("decision_ts", "available_at", "label_ready_at")


def _prepare(rows: pd.DataFrame, features: Sequence[str], label: str) -> pd.DataFrame:
    require_columns(rows, [*TIMESTAMPS, *features, label])
    if len(set(features)) != len(features) or set(features).intersection([*TIMESTAMPS, label]):
        raise ValueError("features must be unique and exclude timing metadata and the label")
    if label in TIMESTAMPS:
        raise ValueError("label must be separate from timing metadata")
    rows = rows.reset_index(drop=True)
    for name in ("decision_ts", "available_at"):
        rows[name] = utc(rows[name], name)
    rows["label_ready_at"] = optional_utc(rows["label_ready_at"], "label_ready_at")
    if not rows["decision_ts"].is_monotonic_increasing or not rows["decision_ts"].is_unique:
        raise ValueError("decision_ts must be chronological and unique")
    if (rows["available_at"] > rows["decision_ts"]).any():
        raise ValueError("available_at later than decision_ts is look-ahead")
    if (rows["label_ready_at"] < rows["decision_ts"]).any():
        raise ValueError("label_ready_at cannot precede decision_ts")
    return rows.set_index("decision_ts")


def walk_forward(
    rows: pd.DataFrame,
    features: Sequence[str],
    label: str,
    fit: Callable[[pd.DataFrame, pd.Series], Callable[[pd.DataFrame], float]],
    *,
    train_size: int,
    test_size: int,
    gap: int = 0,
    expanding: bool = True,
) -> pd.DataFrame:
    """Fit on available labels before each test block and score one feature row at a time.

    Args:
        rows: One row per UTC decision, with feature availability and label finalization times.
        features: Exact point-in-time columns given to both fit and predict.
        label: Column containing the numeric training target in model units.
        fit: Create a new predictor from train-only features and observable training labels.
        train_size: Initial training row count before the gap and label purge.
        test_size: Rows to predict per fit, with a possible shorter final block.
        gap: Exclude this many rows immediately before the start of each test block.
        expanding: Keep the full eligible history, otherwise use the last train_size candidates.

    Returns:
        One row per scored decision, with prediction, fold, fit cutoff, and fit row counts.
    """
    if train_size < 1 or test_size < 1 or gap < 0:
        raise ValueError("train_size and test_size must be positive and gap nonnegative")
    frame = _prepare(rows, features, label)
    if train_size + gap >= len(frame):
        raise ValueError("the history has no out-of-sample rows given train_size and gap")
    columns = list(features)
    results = []
    for fold, start in enumerate(range(train_size + gap, len(frame), test_size)):
        cutoff = frame.index[start]
        stop_train = start - gap
        begin_train = 0 if expanding else stop_train - train_size
        candidates = frame.iloc[begin_train:stop_train]
        train = candidates.loc[candidates["label_ready_at"] < cutoff]
        if train.empty:
            raise ValueError(f"fold {fold} has no labels ready before its first test decision")
        y = pd.Series(numbers(train, label), index=train.index, name=label)
        predictor = fit(train[columns].copy(), y)
        test = frame.iloc[start : start + test_size][columns]
        predictions = [float(predictor(test.iloc[i : i + 1].copy())) for i in range(len(test))]
        if not all(isfinite(value) for value in predictions):
            raise ValueError(f"fold {fold} contains a non-finite prediction")
        results.append(
            pd.DataFrame(
                {
                    "decision_ts": test.index,
                    "fold": fold,
                    "fit_cutoff_ts": cutoff,
                    "train_rows": len(train),
                    "purged_rows": len(candidates) - len(train),
                    "last_label_ready_at": train["label_ready_at"].max(),
                    "prediction": predictions,
                }
            )
        )
    return pd.concat(results, ignore_index=True)


def _fit_mean(_features: pd.DataFrame, labels: pd.Series) -> Callable[[pd.DataFrame], float]:
    mean = float(labels.mean())
    return lambda _row: mean


def main(argv: Sequence[str] | None = None) -> int:
    """Generate strictly forward historical-mean forecasts from a CSV training table."""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("rows", type=Path)
    parser.add_argument("--label", required=True, help="numerical target column")
    parser.add_argument("--train-size", type=int, required=True)
    parser.add_argument("--test-size", type=int, required=True)
    parser.add_argument("--gap", type=int, default=0)
    parser.add_argument("--rolling", action="store_true", help="use a fixed-length train window")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        result = walk_forward(
            pd.read_csv(args.rows),
            [],
            args.label,
            _fit_mean,
            train_size=args.train_size,
            test_size=args.test_size,
            gap=args.gap,
            expanding=not args.rolling,
        )
        result.to_csv(args.out, index=False)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
