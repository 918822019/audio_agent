#!/usr/bin/env python3
"""批量在 Python 文件顶部插入中文行内注释的工具脚本。

行为：
- 保留 shebang（如果存在）和编码声明（前两行），在其后插入一行注释。
- 跳过已包含标记字符串的文件以避免重复插入。
- 跳过虚拟环境、.git 目录和 __pycache__。

使用：
    python tools/add_chinese_inline_comments.py
"""

import os
import re
from pathlib import Path


MARKER = "已由自动工具添加中文行内注释（遵循 Google 风格）"
PROJECT_ROOT = Path(__file__).resolve().parents[1]


# 函数 `is_venv_or_ignored`：自动注释模板，需补充详细说明（Google 风格）。
def is_venv_or_ignored(path: Path) -> bool:
    parts = set(path.parts)
    ignore = {"venv", ".venv", "env", "build", "dist", ".git", "__pycache__"}
    return bool(parts & ignore)


# 函数 `has_marker`：自动注释模板，需补充详细说明（Google 风格）。
def has_marker(text: str) -> bool:
    return MARKER in text


# 函数 `find_python_files`：自动注释模板，需补充详细说明（Google 风格）。
def find_python_files(root: Path):
    for dirpath, dirnames, filenames in os.walk(root):
        pdir = Path(dirpath)
        # skip ignored dirs early
        if is_venv_or_ignored(pdir):
            dirnames[:] = []
            continue
        for fname in filenames:
            if not fname.endswith(".py"):
                continue
            fpath = pdir / fname
            yield fpath


# 函数 `detect_insertion_index`：自动注释模板，需补充详细说明（Google 风格）。
def detect_insertion_index(lines):
    # preserve shebang and encoding cookie in first two lines
    pos = 0
    if len(lines) >= 1 and lines[0].startswith("#!"):
        pos = 1
    # check encoding in line 1 or 2 (0-based)
    enc_re = re.compile(r"coding[:=]")
    if len(lines) > pos and enc_re.search(lines[pos]):
        pos += 1
    return pos


# 函数 `process_file`：自动注释模板，需补充详细说明（Google 风格）。
def process_file(path: Path, root: Path) -> bool:
    try:
        text = path.read_text(encoding="utf-8")
    except Exception:
        return False
    if has_marker(text):
        return False
    lines = text.splitlines(keepends=True)
    insert_at = detect_insertion_index(lines)
    rel = path.relative_to(root)
    comment = f"# 注：{MARKER}。文件：{rel}\n"
    lines.insert(insert_at, comment)
    new_text = "".join(lines)
    path.write_text(new_text, encoding="utf-8")
    return True


# 函数 `main`：自动注释模板，需补充详细说明（Google 风格）。
def main():
    changed = 0
    skipped = 0
    files = list(find_python_files(PROJECT_ROOT))
    for f in files:
        # avoid editing this script while running
        if f.samefile(Path(__file__)):
            skipped += 1
            continue
        if is_venv_or_ignored(f):
            skipped += 1
            continue
        ok = process_file(f, PROJECT_ROOT)
        if ok:
            changed += 1
        else:
            skipped += 1
    print(f"Processed {len(files)} files: changed={changed}, skipped={skipped}")


if __name__ == "__main__":
    main()
