#!/usr/bin/env bash
set -eu
case_dir="$(cd -- "$(dirname -- "$0")" && pwd)"
if [ ! -f "$case_dir/files/bars.csv" ] || [ ! -f "$case_dir/files/decisions.csv" ]; then
    uv run --locked --project "$case_dir" python "$case_dir/../make_files.py" --case "$(basename "$case_dir")"
fi
cp -R "$case_dir/files/." .
