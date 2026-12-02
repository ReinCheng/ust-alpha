#!/usr/bin/env bash
set -eu
case_dir="$(cd -- "$(dirname -- "$0")" && pwd)"
if [ ! -f "$case_dir/files/futures_bars.csv" ] || [ ! -f "$case_dir/files/futures_decisions.csv" ] ||
   [ ! -f "$case_dir/files/bond_bars.csv" ] || [ ! -f "$case_dir/files/bond_decisions.csv" ]; then
    uv run --locked --project "$case_dir" python "$case_dir/../make_files.py" --case "$(basename "$case_dir")"
fi
cp -R "$case_dir/files/." .
