#!/usr/bin/env python3
"""Write the eval input files. Generated inputs are not committed."""

from __future__ import annotations

from pathlib import Path

HERE = Path(__file__).resolve().parent


def _write(case: str, name: str, text: str) -> None:
    folder = HERE / case / "files"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text(text, encoding="utf-8")


def main() -> int:
    """Write one text file of known inputs for each of the three cases."""
    _write(
        "tick-and-dv01",
        "task.txt",
        "\n".join(
            [
                "root: ZN (Bloomberg TY)",
                "quote: 110-165",
                "also report contract dollars and the dollar value of two outright ticks",
                "bill discount decimal: 0.07610",
                "bill days: 90",
                "CTD dollar DV01: 78.125",
                "conversion factor: 0.8000",
                "report futures DV01 in dollars for one contract",
                "",
            ]
        ),
    )
    _write(
        "roll-calendar",
        "task.txt",
        "\n".join(
            [
                "contract: ZN June 2022",
                "need: first intention, first notice, first delivery, last trade",
                "do not describe the 10-year last trade as the last business day of June",
                "holiday context: Memorial Day Monday 2022-05-30; "
                "Juneteenth observed Monday 2022-06-20",
                "",
            ]
        ),
    )
    _write(
        "event-clock",
        "timestamps.txt",
        "\n".join(
            [
                "2024-06-12T08:28:00-04:00",
                "2024-11-07T19:59:40+00:00",
                "2024-11-08T22:30:00+00:00",
                "",
            ]
        ),
    )
    print("eval files written")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
