from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
ROOT_EXTENSIONS = ROOT / "extensions"
PKG_EXTENSIONS = ROOT / "audio_agent" / "extensions"
PKG_REQUEST = ROOT / "audio_agent" / "request"
PKG_MCP = ROOT / "audio_agent" / "mcp"
PKG_API = ROOT / "audio_agent" / "api"

REQUIRED_ASSET_DIRS = [
    PKG_EXTENSIONS / "assets" / "llm_models",
    PKG_EXTENSIONS / "assets" / "request_tools",
]

LEGACY_API_SHIMS: tuple[tuple[Path, str], ...] = (
    (
        PKG_API / "audio_tune.py",
        "audio_agent.api.routes.audio_tune",
    ),
    (
        PKG_API / "audio_tune_handlers.py",
        "audio_agent.api.routes.audio_tune_handlers",
    ),
)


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


def validate_legacy_api_shims() -> list[Violation]:
    violations: list[Violation] = []
    for path, expected_target in LEGACY_API_SHIMS:
        if not path.exists():
            violations.append(
                Violation(
                    rule="legacy_api_shim_exists",
                    path=path,
                    detail="缺少约定的旧 API 兼容 shim 文件",
                )
            )
            continue

        content = path.read_text(encoding="utf-8")
        if expected_target not in content:
            violations.append(
                Violation(
                    rule="legacy_api_shim_only",
                    path=path,
                    detail="旧 API shim 必须仅转发到 audio_agent.api.routes.*",
                )
            )
    return violations


def find_non_shim_python_files_in_package(
    *,
    base: Path,
    expected_targets: tuple[str, ...],
    rule: str,
    detail: str,
) -> list[Violation]:
    violations: list[Violation] = []
    if not base.exists():
        return violations

    for path in base.rglob("*.py"):
        if is_ignored(path) or path.name == "__init__.py":
            continue
        content = path.read_text(encoding="utf-8")
        if not any(target in content for target in expected_targets):
            violations.append(
                Violation(
                    rule=rule,
                    path=path,
                    detail=detail,
                )
            )
    return violations


def run() -> int:
    violations = [
        *find_non_python_files(ROOT_EXTENSIONS),
        *find_non_shim_python_files(ROOT_EXTENSIONS),
        *find_non_shim_python_files_in_package(
            base=PKG_REQUEST,
            expected_targets=("audio_agent.extensions.request_tools",),
            rule="request_shim_only",
            detail="audio_agent/request 仅允许转发到 audio_agent.extensions.request_tools.*",
        ),
        *find_non_shim_python_files_in_package(
            base=PKG_MCP,
            expected_targets=("audio_agent.hardware",),
            rule="mcp_shim_only",
            detail="audio_agent/mcp 仅允许转发到业务域实现（audio_agent.hardware.*）",
        ),
        *validate_legacy_api_shims(),
        *validate_required_asset_dirs(),
    ]

    if not violations:
        print("✅ Structure validation passed")
        print("- root extensions: Python shim only")
        print("- package request/mcp: shim-only verified")
        print("- legacy api shims: route-forwarding verified")
        print("- package assets: required directories exist")
        return 0

    print("❌ Structure validation failed")
    for item in violations:
        rel = item.path.relative_to(ROOT) if item.path.exists() else item.path
        print(f"- [{item.rule}] {rel}: {item.detail}")
    return 1


if __name__ == "__main__":
    sys.exit(run())
