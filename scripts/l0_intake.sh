#!/bin/zsh
# usage: scripts/l0_intake.sh <worktree-name> <rel under research/signals/L0>
cd $HOME/Desktop/ust-alpha
src=$HOME/Desktop/ust-alpha-studies/$1/research/signals/L0/$2
dst=research/signals/L0/$2
mkdir -p $(dirname $dst); rm -rf $dst; cp -R $src $dst
find $dst -name __pycache__ -o -name .pytest_cache | xargs rm -rf
grep -rln "/Users/" $dst && echo "LOCAL PATHS FOUND"
~/.local/bin/uv run --locked python - "$dst" <<'PY'
import json, sys
from pathlib import Path
from ustalpha.decisions import validate_trial
dst = Path(sys.argv[1]); out = Path('research/signals/L0/trials.jsonl')
have = set(out.read_text().splitlines()); add = []
for l in (dst / 'trials.jsonl').read_text().splitlines():
    if not l.strip(): continue
    validate_trial(json.loads(l))
    if l not in have: add.append(l)
with out.open('a') as f: f.write(''.join(x + '\n' for x in add))
print(dst, 'appended', len(add))
PY
