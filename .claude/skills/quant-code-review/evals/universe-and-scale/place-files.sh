#!/usr/bin/env bash
set -eu
case_dir=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
uv run --locked --project "$case_dir" python "$case_dir/../make_files.py" --case "${case_dir##*/}"
cp -R "$case_dir/files/." .
