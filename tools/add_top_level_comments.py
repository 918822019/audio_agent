#!/usr/bin/env python3
"""在顶级 `def` / `class` 上方插入中文注释模板。

说明：
- 在没有现成注释的顶级函数/类前插入简短中文注释模板，提示补充详细说明。
- 保留装饰器位置（注释会插入在装饰器之前）。
- 跳过已经包含“函数”或“类”或“自动工具”类注释的情形以避免重复。
"""

import os
import re
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
IGNORED_PARTS = {"venv", ".venv", "env", "build", "dist", ".git", "__pycache__"}


def is_ignored(path: Path) -> bool:
    return bool(set(path.parts) & IGNORED_PARTS)


def find_python_files(root: Path):
    for dirpath, dirnames, filenames in os.walk(root):
        pdir = Path(dirpath)
        if is_ignored(pdir):
            dirnames[:] = []
            continue
        for fname in filenames:
            if not fname.endswith(".py"):
                continue
            yield pdir / fname


def collect_insertions(lines):
    insertions = []  # list of (index, comment)
    top_level_re = re.compile(r"^(async\s+def|def|class)\s+([A-Za-z0-9_]+)")
    for i, line in enumerate(lines):
        # only consider top-level (no indent)
        if line.lstrip() != line:
            continue
        m = top_level_re.match(line)
        if not m:
            continue
        kind = m.group(1)
        name = m.group(2)
        # scan backwards to include decorators
        start = i
        j = i - 1
        while j >= 0 and lines[j].lstrip().startswith("@"):
            start = j
            j -= 1
        # find previous non-blank
        prev = start - 1
        while prev >= 0 and lines[prev].strip() == "":
            prev -= 1
        skip = False
        if prev >= 0:
            prev_line = lines[prev].strip()
            if prev_line.startswith("#") and (
                "函数" in prev_line or "类" in prev_line or "自动工具" in prev_line
            ):
                skip = True
        if not skip:
            if kind.startswith("class"):
                comment = (
                    f"# 类 `{name}`：自动注释模板，需补充详细说明（Google 风格）。\n"
                )
            else:
                comment = (
                    f"# 函数 `{name}`：自动注释模板，需补充详细说明（Google 风格）。\n"
                )
            insertions.append((start, comment))
    return insertions


def apply_insertions(path: Path):
    try:
        text = path.read_text(encoding="utf-8")
    except Exception:
        return False
    lines = text.splitlines(keepends=True)
    insertions = collect_insertions(lines)
    if not insertions:
        return False
    # insert in reverse order so indices remain valid
    for idx, comment in reversed(insertions):
        lines.insert(idx, comment)
    path.write_text("".join(lines), encoding="utf-8")
    return True


def main():
    changed = 0
    skipped = 0
    for f in find_python_files(PROJECT_ROOT):
        # avoid editing this script
        if f.samefile(Path(__file__)):
            skipped += 1
            continue
        if is_ignored(f):
            skipped += 1
            continue
        ok = apply_insertions(f)
        if ok:
            changed += 1
        else:
            skipped += 1
    print(f"Top-level comment insertion: changed={changed}, skipped={skipped}")


if __name__ == "__main__":
    main()
