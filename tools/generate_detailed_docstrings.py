#!/usr/bin/env python3
"""自动为指定目录下的 Python 文件生成详细 docstring（Google 风格、中文）的脚本。

用法:
    python tools/generate_detailed_docstrings.py [target_dir]

说明:
- 默认 target_dir 为仓库根下的 `audio_agent`。
- 仅在函数/类不存在 docstring 时插入；若上方存在我们先前的占位注释（包含“自动注释模板”），会尝试移除它。
- Docstring 内容为自动生成模板，包含简短描述 + `Args` + `Returns`，参数类型默认为 `Any`。
"""

import ast
import os
import re
import sys
from pathlib import Path
from typing import List, Tuple


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_TARGET = ROOT / "audio_agent"
PLACEHOLDER_MARKER = "自动注释模板"


VERB_MAP = {
    "load": "加载",
    "save": "保存",
    "get": "获取",
    "set": "设置",
    "process": "处理",
    "compute": "计算",
    "run": "运行",
    "init": "初始化",
    "start": "启动",
    "stop": "停止",
    "create": "创建",
    "build": "构建",
    "parse": "解析",
    "extract": "提取",
    "encode": "编码",
    "decode": "解码",
    "handle": "处理",
    "send": "发送",
    "receive": "接收",
    "test": "测试",
    "apply": "应用",
}


def is_ignored(path: Path) -> bool:
    ignore = {"venv", ".venv", "env", "build", "dist", ".git", "__pycache__"}
    return bool(set(path.parts) & ignore)


def find_py_files(root: Path):
    for dirpath, dirnames, filenames in os.walk(root):
        pdir = Path(dirpath)
        if is_ignored(pdir):
            dirnames[:] = []
            continue
        for fn in filenames:
            if fn.endswith(".py"):
                yield pdir / fn


def summary_from_name(name: str) -> str:
    parts = re.split(r"[_\-]+", name)
    if not parts:
        return "自动生成：执行功能。"
    first = parts[0].lower()
    verb = VERB_MAP.get(first)
    rest = " ".join(parts[1:])
    if verb:
        if rest:
            return f"{verb}{rest}。自动生成注释，请校验并补充。"
        return f"{verb}。自动生成注释，请校验并补充。"
    # fallback
    return f"执行 `{name}` 相关逻辑。自动生成注释，请校验并补充。"


def has_docstring(node: ast.AST) -> bool:
    return bool(ast.get_docstring(node, clean=False))


def collect_nodes(tree: ast.AST) -> List[ast.AST]:
    nodes = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            nodes.append(node)
    return nodes


def make_docstring(node: ast.AST) -> str:
    name = getattr(node, "name", "<anon>")
    summary = summary_from_name(name)
    lines = []
    lines.append(summary)
    # Args
    args = []
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        for a in node.args.args:
            aname = a.arg
            if aname in ("self", "cls"):
                continue
            args.append(aname)
        if node.args.vararg:
            args.append("*" + node.args.vararg.arg)
        if node.args.kwarg:
            args.append("**" + node.args.kwarg.arg)
    if args:
        lines.append("")
        lines.append("Args:")
        for a in args:
            lines.append(f"    {a} (Any): 参数说明。")
    # Returns
    returns_any = False
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        for n in ast.walk(node):
            if isinstance(n, ast.Return) and n.value is not None:
                returns_any = True
                break
            if isinstance(n, ast.Yield):
                returns_any = True
                break
    if isinstance(node, ast.ClassDef):
        # class docstring: no returns section
        pass
    else:
        lines.append("")
        if returns_any:
            lines.append("Returns:")
            lines.append("    Any: 返回值说明。")
        else:
            lines.append("Returns:")
            lines.append("    None: 无返回值。")

    # build triple-quoted block
    doc = '"""' + "\n".join(lines) + '\n"""'
    return doc


def generate_for_file(path: Path) -> Tuple[bool, int]:
    """返回 (changed, modifications_count)"""
    try:
        text = path.read_text(encoding="utf-8")
    except Exception:
        return False, 0
    try:
        tree = ast.parse(text)
    except Exception:
        return False, 0

    nodes = collect_nodes(tree)
    if not nodes:
        return False, 0

    lines = text.splitlines(keepends=True)
    ops = []  # list of (insert_index, doc_lines, remove_indices)

    for node in nodes:
        if has_docstring(node):
            continue
        # determine insertion line: place before first statement in node.body
        if not node.body:
            continue
        first_stmt = node.body[0]
        insert_at = first_stmt.lineno - 1  # 0-based

        # detect docstring indentation based on first statement
        indent_match = re.match(r"^(\s*)", lines[insert_at])
        doc_indent = indent_match.group(1) if indent_match else "    "

        doc = make_docstring(node)
        # build doc lines with indentation
        doc_lines = [
            doc_indent + l + ("\n" if not l.endswith("\n") else "")
            for l in doc.split("\n")
        ]

        # find placeholder comments up to 6 lines above def line
        def_line_idx = node.lineno - 1
        remove_indices = []
        for prev in range(max(0, def_line_idx - 6), def_line_idx):
            if (
                lines[prev].lstrip().startswith("#")
                and PLACEHOLDER_MARKER in lines[prev]
            ):
                remove_indices.append(prev)

        ops.append((insert_at, doc_lines, remove_indices, def_line_idx))

    if not ops:
        return False, 0

    # apply operations in descending order of index
    ops_sorted = sorted(
        ops, key=lambda x: max(x[0], max(x[2]) if x[2] else x[0]), reverse=True
    )
    total_mods = 0
    for insert_at, doc_lines, remove_indices, def_line_idx in ops_sorted:
        # remove indices in descending order
        for idx in sorted(remove_indices, reverse=True):
            if 0 <= idx < len(lines):
                del lines[idx]
                total_mods += 1
                # if removed line is before insert_at, shift insert_at
                if idx < insert_at:
                    insert_at -= 1
        # insert doc_lines
        for l in reversed(doc_lines):
            lines.insert(insert_at, l)
        total_mods += 1

    new_text = "".join(lines)
    if new_text != text:
        path.write_text(new_text, encoding="utf-8")
        return True, total_mods
    return False, 0


def main():
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_TARGET
    if not target.exists():
        print(f"目标目录不存在: {target}")
        return
    changed = 0
    mods = 0
    files = list(find_py_files(target))
    for f in files:
        # avoid editing tool itself
        if f.samefile(Path(__file__)):
            continue
        ok, m = generate_for_file(f)
        if ok:
            changed += 1
            mods += m
    print(
        f"Processed {len(files)} files under {target}: changed_files={changed}, total_mods={mods}"
    )


if __name__ == "__main__":
    main()
