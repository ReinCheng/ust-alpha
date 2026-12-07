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

import hashlib
import html
import re
import shutil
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
    data = path.read_bytes()
    return hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()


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
    # generated snippets with a Chinese twin (_gen/<name>.zh.md, e.g. the causal maps) replace the English
    for twin in sorted((OUT / "_gen").glob("*.zh.md")) if (OUT / "_gen").is_dir() else []:
        twin.replace(twin.with_name(twin.name[: -len(".zh.md")] + ".md"))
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


GEN_LABELS = {
    "<span>working papers</span>": "<span>篇工作论文</span>",
    "<span>validated</span>": "<span>已验证</span>",
    "<span>on watch</span>": "<span>观察中</span>",
    "<span>rejected, kept on record</span>": "<span>否决（保留记录）</span>",
    "<span>in study now</span>": "<span>项研究进行中</span>",
    'class="badge researching">in study<': 'class="badge researching">研究中<',
    'class="badge rejected">closed (rejected)<': 'class="badge rejected">已结题（否决）<',
    'class="badge watch">in study (watch)<': 'class="badge watch">研究中（观察）<',
    'class="badge researching">frozen (forward 2027)<': 'class="badge researching">已冻结（2027 前向）<',
    "<span>trials logged, failures included</span>": "<span>次试验已记录（含失败）</span>",
    "<span>sourced ideas in the library</span>": "<span>个有出处的想法</span>",
    'class="badge validated">validated<': 'class="badge validated">已验证<',
    'class="badge watch">watch<': 'class="badge watch">观察<',
    'class="badge rejected">rejected<': 'class="badge rejected">否决<',
    "A (intraday 10 min)": "A（日内 10 分钟）",
    "A (intraday 15-30 min)": "A（日内 15-30 分钟）",
    "A (intraday 5-30 min)": "A（日内 5-30 分钟）",
    "A (intraday 5-60 min)": "A（日内 5-60 分钟）",
    "A/B (intraday, 30 minutes)": "A/B（日内，30 分钟）",
    "A/B (minutes to hours)": "A/B（几分钟到几小时）",
    "B (intraday hours)": "B（日内数小时）",
    "B (overnight)": "B（隔夜）",
    "B/C (hours, overnight)": "B/C（数小时，隔夜）",
    "C (one day)": "C（一天）",
    "C (one session)": "C（一个交易日）",
    "C (overnight to days)": "C（隔夜到数天）",
    "C (overnight)": "C（隔夜）",
    "C/D (days)": "C/D（数天）",
    "C/D (eight sessions)": "C/D（八个交易日）",
    "C/D (five days)": "C/D（五天）",
    "D (one to five days)": "D（一到五天）",
    "D (one week)": "D（一周）",
    "D/E (weeks)": "D/E（数周）",
    "E (60 sessions)": "E（60 个交易日）",
    "E (a week to a month), STIR": "E（一周到一个月），短端利率",
    "E (one month)": "E（一个月）",
    "E (weeks to months), STIR": "E（数周到数月），短端利率",
    "A (intraday)": "A（日内）",
    "Execution (0-60 s)": "交易执行（0-60 秒）",
    "(leaders ES, NQ, CL, GC, 6E, 6J)": "（领先品种 ES、NQ、CL、GC、6E、6J）",
    ">Read</a>": ">阅读</a>",
    ">Notebook</a>": ">笔记本</a>",
    "Follow-up: ": "后续研究：",
    ". Book ": "。策略簿 ",
    "| Signal | Book | Status | Net per event | t | Events | Holdout | Updated |": "| 信号 | 策略簿 | 判定 | 每次净收益 | t | 次数 | 留出样本 | 更新 |",
    "*Site built ": "*网站构建于 ",
}


def registry_text() -> dict[str, tuple[str, str]]:
    """id -> (English title, English summary) from the registry (regex: runs on python 3.9)."""
    out: dict[str, tuple[str, str]] = {}
    text = (REPO / "research" / "signals" / "registry.toml").read_text()
    for block in text.split("[[signal]]")[1:]:
        f = dict(re.findall(r'^(\w+) = "(.*)"$', block, re.MULTILINE))
        if "id" in f:
            out[f["id"]] = (f.get("title", ""), f.get("summary", "").replace('\\"', '"'))
    return out


def in_study_text() -> list[tuple[str, str]]:
    """(English, Chinese) pairs for title, area and note of each open study (in_study.toml)."""
    path = REPO / "research" / "signals" / "in_study.toml"
    pairs: list[tuple[str, str]] = []
    if not path.is_file():
        return pairs
    for block in path.read_text().split("[[study]]")[1:]:
        f = dict(re.findall(r'^(\w+) = "(.*)"$', block, re.MULTILINE))
        pairs += [(f[k], f[k + "_zh"]) for k in ("title", "area", "note") if k + "_zh" in f]
    return pairs


def localise_generated() -> None:
    """Chinese titles, summaries and labels in the generated snippets."""
    zh = {}
    tsv = ZH / "signals_zh.tsv"
    if tsv.is_file():
        for line in tsv.read_text().splitlines():
            parts = line.split("\t")
            if len(parts) == 3 and not line.startswith("#"):
                zh[parts[0]] = (parts[1], parts[2])
    reg = registry_text()
    labels = {**dict(nav_labels().items()), **GEN_LABELS}
    for gen in (OUT / "_gen").glob("*.md"):
        text = gen.read_text()
        for sid, (title_en, summary_en) in reg.items():
            if sid in zh:
                title_zh, summary_zh = zh[sid]
                text = text.replace(f">{html.escape(title_en)}<", f">{html.escape(title_zh)}<")
                text = text.replace(f"[{title_en}]", f"[{title_zh}]")
                text = text.replace(html.escape(summary_en), html.escape(summary_zh))
                text = text.replace(summary_en, summary_zh)
        for en, cn in in_study_text():
            text = text.replace(f">{html.escape(en)}<", f">{html.escape(cn)}<")
        for en, cn in sorted(labels.items(), key=lambda kv: -len(kv[0])):
            text = text.replace(en, cn)
        gen.write_text(text)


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
        # snippets (_gen/*.md) must come from the Chinese tree, where they are localised
        r"^      base_path: \[website\]$": f"      base_path: [{OUT}]",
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
            # quoted labels may contain a colon ("... 15:00 ..."); unquoted ones may not
            m = re.match(r"""^(\s*- )(?:"([^"]+)"|'([^']+)'|([^"':]+?)):(.*)$""", line)
            label = m and (m.group(2) or m.group(3) or m.group(4) or "").strip()
            if m and label in labels:
                out_lines.append(f'{m.group(1)}"{labels[label]}":{m.group(5)}')
                continue
        out_lines.append(line)
    CFG.parent.mkdir(parents=True, exist_ok=True)
    CFG.write_text("\n".join(out_lines) + "\n")


def main() -> int:
    """Assemble, write the config and report."""
    done, stale, todo = assemble()
    localise_generated()
    write_config()
    print(f"zh: {len(done)} translated ({len(stale)} stale), {len(todo)} English fallback")
    for s in stale:
        print(f"  stale: {s}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
