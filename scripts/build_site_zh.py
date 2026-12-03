#!/usr/bin/env python3
"""Assemble the Chinese edition of the website (served at ``/ust-alpha/zh/``).

Usage: python3 scripts/build_site_zh.py   (run after ``scripts/build_site.py``; ``make site`` runs both)

The English site is the source of truth (``website/``). Translations live in ``website_zh/`` at the
same relative paths (``website_zh/signals/eom-1.md`` translates ``website/signals/eom-1.md``) and
start with front matter carrying ``source_sha``: the git blob hash of the English file they were
translated from. This script:

1. copies ``website/`` to ``build/website_zh/`` (assets, figures, PDFs and notebooks are shared);
2. replaces each page that has a translation with it; an untranslated page keeps the English text
   under a notice; a translation whose English source has changed since gets a notice too;
3. writes ``build/mkdocs.zh.yml`` from ``mkdocs.yml`` (Chinese UI language, Chinese nav labels from
   ``website_zh/nav.tsv``, output ``site/zh``);
4. prints a staleness report (exit code 0 either way; translations catch up separately).
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
EN = REPO / "website"
ZH = REPO / "website_zh"
OUT = REPO / "build" / "website_zh"
CFG = REPO / "build" / "mkdocs.zh.yml"

UNTRANSLATED = (
    '!!! note "本页尚未翻译"\n    以下为英文原文。中文版正在逐页翻译与审校，'
    "术语以[术语表](https://github.com/ReinCheng/ust-alpha/blob/main/research/i18n/glossary.md)为准。\n\n"
)
STALE = '!!! warning "英文原文已更新"\n    本页译文基于较早的英文版本，最新内容请以英文版为准。\n\n'
FRONT = re.compile(r"\A---\n.*?\n---\n", re.DOTALL)


def blob_sha(path: Path) -> str:
    """The git blob hash of a file (what ``source_sha`` records)."""
    return subprocess.run(["git", "hash-object", str(path)], capture_output=True, text=True,
                          check=True).stdout.strip()  # fmt: skip


def split_front(text: str) -> tuple[str, str]:
    """(front matter including its fences, body)."""
    m = FRONT.match(text)
    return (m.group(0), text[m.end() :]) if m else ("", text)


def with_notice(text: str, notice: str) -> str:
    """Insert a notice after the front matter (and after an opening paper div, if any)."""
    front, body = split_front(text)
    return front + "\n" + notice + body


def assemble() -> tuple[list[str], list[str], list[str]]:
    """Build the Chinese docs tree; return (translated, stale, untranslated) page paths."""
    if OUT.exists():
        shutil.rmtree(OUT)
    shutil.copytree(EN, OUT)
    done, stale, todo = [], [], []
    for page in sorted(EN.rglob("*.md")):
        rel = page.relative_to(EN)
        if rel.parts[0] == "_gen":
            continue
        zh = ZH / rel
        if zh.is_file():
            text = zh.read_text()
            front, _ = split_front(text)
            m = re.search(r"^source_sha:\s*(\S+)", front, re.MULTILINE)
            if m and m.group(1) != blob_sha(page):
                stale.append(str(rel))
                text = with_notice(text, STALE)
            done.append(str(rel))
            text = re.sub(r"^source_sha:.*\n", "", text, count=1, flags=re.MULTILINE)
            (OUT / rel).write_text(text)
        else:
            todo.append(str(rel))
            (OUT / rel).write_text(with_notice(page.read_text(), UNTRANSLATED))
    for gen in (ZH / "_gen").glob("*.md") if (ZH / "_gen").is_dir() else []:
        shutil.copy2(gen, OUT / "_gen" / gen.name)
    return done, stale, todo


def nav_labels() -> dict[str, str]:
    """English nav label -> Chinese label, from website_zh/nav.tsv."""
    tsv = ZH / "nav.tsv"
    out = {}
    if tsv.is_file():
        for line in tsv.read_text().splitlines():
            if "\t" in line and not line.startswith("#"):
                en, zh = line.split("\t", 1)
                out[en.strip()] = zh.strip()
    return out


def write_config() -> None:
    """mkdocs.zh.yml: same site, Chinese UI, translated nav labels, output site/zh."""
    text = (REPO / "mkdocs.yml").read_text()
    subs = {
        r"^site_name: .*$": "site_name: UST Alpha Lab 中文版",
        r"^site_url: (.*)$": r"site_url: \1zh/",
        r"^docs_dir: .*$": f"docs_dir: {OUT}",
        r"^site_dir: .*$": f"site_dir: {REPO / 'site' / 'zh'}",
        r"^  language: en$": "  language: zh",
        r"^edit_uri: .*$": "edit_uri: edit/main/website_zh/",
    }
    for pat, rep in subs.items():
        text = re.sub(pat, rep, text, count=1, flags=re.MULTILINE)
    text = re.sub(r"^copyright: .*$", "copyright: 仅供研究，不构成投资建议。本网站不公开任何供应商市场数据。",
                  text, count=1, flags=re.MULTILINE)  # fmt: skip
    labels = nav_labels()
    out_lines = []
    in_nav = False
    for line in text.splitlines():
        if line.startswith("nav:"):
            in_nav = True
        elif in_nav and line and not line.startswith(" "):
            in_nav = False
        if in_nav:
            m = re.match(r'^(\s*- )("?)([^":]+?)("?):(.*)$', line)
            if m and m.group(3).strip() in labels:
                out_lines.append(f'{m.group(1)}"{labels[m.group(3).strip()]}":{m.group(5)}')
                continue
        out_lines.append(line)
    CFG.parent.mkdir(parents=True, exist_ok=True)
    CFG.write_text("\n".join(out_lines) + "\n")


def main() -> int:
    """Assemble, write the config and report."""
    done, stale, todo = assemble()
    write_config()
    print(f"zh: {len(done)} translated ({len(stale)} stale), {len(todo)} English fallback")
    for s in stale:
        print(f"  stale: {s}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
