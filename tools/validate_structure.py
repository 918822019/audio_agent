from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
ROOT_EXTENSIONS = ROOT / "extensions"
PKG_EXTENSIONS = ROOT / "audio_agent" / "extensions"

REQUIRED_ASSET_DIRS = [
    PKG_EXTENSIONS / "assets" / "llm_models",
    PKG_EXTENSIONS / "assets" / "request_tools",
]


@dataclass
class Violation:
    rule: str
    path: Path
    detail: str


def is_ignored(path: Path) -> bool:
    return "__pycache__" in path.parts or path.suffix == ".pyc"


def find_non_python_files(base: Path) -> list[Violation]:
    violations: list[Violation] = []
    if not base.exists():
        violations.append(
            Violation(
                rule="root_extensions_exists",
                path=base,
                detail="缺少根目录 extensions 兼容层目录",
            )
        )
        return violations

    for path in base.rglob("*"):
        if path.is_dir() or is_ignored(path):
            continue
        if path.suffix != ".py":
            violations.append(
                Violation(
                    rule="root_extensions_python_only",
                    path=path,
                    detail="根目录 extensions 仅允许 Python 兼容层文件",
                )
            )
    return violations


def find_non_shim_python_files(base: Path) -> list[Violation]:
    violations: list[Violation] = []
    if not base.exists():
        return violations

    for path in base.rglob("*.py"):
        if is_ignored(path):
            continue
        if path.name == "__init__.py":
            continue
        content = path.read_text(encoding="utf-8")
        if "audio_agent.extensions" not in content:
            violations.append(
                Violation(
                    rule="root_extensions_shim_only",
                    path=path,
                    detail="兼容层文件应转发到 audio_agent.extensions.*",
                )
            )
    return violations


def validate_required_asset_dirs() -> list[Violation]:
    violations: list[Violation] = []
    for path in REQUIRED_ASSET_DIRS:
        if not path.exists() or not path.is_dir():
            violations.append(
                Violation(
                    rule="assets_dirs_required",
                    path=path,
                    detail="缺少约定的非 Python 资产归档目录",
                )
            )
    return violations


def run() -> int:
    violations = [
        *find_non_python_files(ROOT_EXTENSIONS),
        *find_non_shim_python_files(ROOT_EXTENSIONS),
        *validate_required_asset_dirs(),
    ]

    if not violations:
        print("✅ Structure validation passed")
        print("- root extensions: Python shim only")
        print("- package assets: required directories exist")
        return 0

    print("❌ Structure validation failed")
    for item in violations:
        rel = item.path.relative_to(ROOT) if item.path.exists() else item.path
        print(f"- [{item.rule}] {rel}: {item.detail}")
    return 1


if __name__ == "__main__":
    sys.exit(run())
