# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：tools/validate_structure.py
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
PKG_APP = ROOT / "audio_agent" / "app"
PKG_BACKEND = ROOT / "audio_agent" / "backend"

REQUIRED_ASSET_DIRS = [
    PKG_EXTENSIONS / "assets" / "llm_models",
    PKG_EXTENSIONS / "assets" / "request_tools",
]

LEGACY_API_SHIMS: tuple[tuple[Path, str], ...] = (
    (
        PKG_API / "audio_tune_handlers.py",
        "audio_agent.backend.routes.audio_tune",
    ),
)

CANONICAL_SHIM_FILES: tuple[tuple[Path, tuple[str, ...], str, str], ...] = (
    (
        PKG_API / "server.py",
        (
            "audio_agent.backend.server",
            "from audio_agent.backend import server",
        ),
        "api_server_shim_only",
        "audio_agent/api/server.py 必须仅转发到 audio_agent.backend.server",
    ),
    (
        PKG_API / "events.py",
        (
            "audio_agent.observability.events",
            "from audio_agent.observability import events",
        ),
        "api_events_shim_only",
        "audio_agent/api/events.py 必须仅转发到 audio_agent.observability.events",
    ),
    (
        PKG_API / "telemetry.py",
        (
            "audio_agent.observability.telemetry",
            "from audio_agent.observability import telemetry",
        ),
        "api_telemetry_shim_only",
        (
            "audio_agent/api/telemetry.py 必须仅转发到 "
            "audio_agent.observability.telemetry"
        ),
    ),
    (
        PKG_API / "llm.py",
        (
            "audio_agent.llm",
            "from audio_agent import llm",
        ),
        "api_llm_shim_only",
        "audio_agent/api/llm.py 必须仅转发到 audio_agent.llm",
    ),
    (
        PKG_API / "services" / "tuning_llm.py",
        (
            "audio_agent.agent.tuning.service",
            "from audio_agent.agent.tuning.service import",
        ),
        "api_tuning_service_shim_only",
        (
            "audio_agent/api/services/tuning_llm.py 必须仅转发到 "
            "audio_agent.agent.tuning.service"
        ),
    ),
    (
        PKG_API / "services" / "tuning" / "llm" / "__init__.py",
        (
            "audio_agent.llm.tuning",
            "audio_agent.llm.tuning.adapter",
        ),
        "api_tuning_llm_package_shim_only",
        (
            "audio_agent/api/services/tuning/llm/__init__.py 必须仅转发到 "
            "audio_agent.llm.tuning.*"
        ),
    ),
    (
        PKG_API / "routes" / "ws.py",
        (
            "audio_agent.backend.routes.ws",
            "from audio_agent.backend.routes.ws import",
        ),
        "api_ws_shim_only",
        "audio_agent/api/routes/ws.py 必须仅转发到 audio_agent.backend.routes.ws",
    ),
    (
        PKG_API / "routes" / "audio_tune.py",
        (
            "audio_agent.backend.routes.audio_tune",
            "from audio_agent.backend.routes import audio_tune",
        ),
        "api_audio_tune_route_shim_only",
        (
            "audio_agent/api/routes/audio_tune.py 必须仅转发到 "
            "audio_agent.backend.routes.audio_tune"
        ),
    ),
    (
        PKG_API / "routes" / "lifecycle.py",
        (
            "audio_agent.backend.routes.lifecycle",
            "from audio_agent.backend.routes.lifecycle import",
        ),
        "api_lifecycle_route_shim_only",
        (
            "audio_agent/api/routes/lifecycle.py 必须仅转发到 "
            "audio_agent.backend.routes.lifecycle"
        ),
    ),
    (
        PKG_API / "routes" / "frontend.py",
        (
            "audio_agent.backend.routes.frontend",
            "from audio_agent.backend.routes.frontend import",
        ),
        "api_frontend_route_shim_only",
        (
            "audio_agent/api/routes/frontend.py 必须仅转发到 "
            "audio_agent.backend.routes.frontend"
        ),
    ),
    (
        PKG_API / "routes" / "compat.py",
        (
            "audio_agent.backend.legacy.routes.compat",
            "from audio_agent.backend.legacy.routes.compat import",
        ),
        "api_compat_route_shim_only",
        (
            "audio_agent/api/routes/compat.py 必须仅转发到 "
            "audio_agent.backend.legacy.routes.compat"
        ),
    ),
    (
        PKG_BACKEND / "routes" / "compat.py",
        (
            "audio_agent.backend.legacy.routes.compat",
            "from audio_agent.backend.legacy.routes.compat import",
        ),
        "backend_compat_route_shim_only",
        (
            "audio_agent/backend/routes/compat.py 必须仅转发到 "
            "audio_agent.backend.legacy.routes.compat"
        ),
    ),
    (
        PKG_API / "routes" / "__init__.py",
        (
            "audio_agent.backend.routes.registry",
            "audio_agent.backend.routes import audio_tune",
        ),
        "api_routes_package_shim_only",
        (
            "audio_agent/api/routes/__init__.py 必须仅转发到 "
            "audio_agent.backend.routes.*"
        ),
    ),
    (
        PKG_APP / "event_hub.py",
        (
            "audio_agent.observability.event_hub",
            "from audio_agent.observability import event_hub",
        ),
        "app_event_hub_shim_only",
        (
            "audio_agent/app/event_hub.py 必须仅转发到 "
            "audio_agent.observability.event_hub"
        ),
    ),
)


# 类 `Violation`：自动注释模板，需补充详细说明（Google 风格）。
@dataclass
class Violation:
    rule: str
    path: Path
    detail: str


# 函数 `is_ignored`：自动注释模板，需补充详细说明（Google 风格）。
def is_ignored(path: Path) -> bool:
    return "__pycache__" in path.parts or path.suffix == ".pyc"


# 函数 `find_non_python_files`：自动注释模板，需补充详细说明（Google 风格）。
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


# 函数 `find_non_shim_python_files`：自动注释模板，需补充详细说明（Google 风格）。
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


# 函数 `validate_required_asset_dirs`：自动注释模板，需补充详细说明（Google 风格）。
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


# 函数 `validate_legacy_api_shims`：自动注释模板，需补充详细说明（Google 风格）。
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
                    detail="旧 API shim 必须仅转发到 audio_agent.backend.routes.*",
                )
            )
    return violations


# 函数 `validate_canonical_shim_files`：自动注释模板，需补充详细说明（Google 风格）。
def validate_canonical_shim_files() -> list[Violation]:
    violations: list[Violation] = []
    for path, expected_targets, rule, detail in CANONICAL_SHIM_FILES:
        if not path.exists():
            violations.append(
                Violation(
                    rule=rule + "_exists",
                    path=path,
                    detail="缺少约定的 canonical shim 文件",
                )
            )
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


# 函数 `find_non_shim_python_files_in_package`：自动注释模板，需补充详细说明（Google 风格）。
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


# 函数 `run`：自动注释模板，需补充详细说明（Google 风格）。
def run() -> int:
    violations = [
        *find_non_python_files(ROOT_EXTENSIONS),
        *find_non_shim_python_files(ROOT_EXTENSIONS),
        *find_non_shim_python_files_in_package(
            base=PKG_REQUEST,
            expected_targets=("audio_agent.extensions.request_tools",),
            rule="request_shim_only",
            detail=(
                "audio_agent/request 仅允许转发到 "
                "audio_agent.extensions.request_tools.*"
            ),
        ),
        *find_non_shim_python_files_in_package(
            base=PKG_MCP,
            expected_targets=("audio_agent.hardware",),
            rule="mcp_shim_only",
            detail="audio_agent/mcp 仅允许转发到业务域实现（audio_agent.hardware.*）",
        ),
        *find_non_shim_python_files_in_package(
            base=PKG_API / "services" / "tuning" / "llm",
            expected_targets=("audio_agent.llm.tuning",),
            rule="api_tuning_llm_shim_only",
            detail=(
                "audio_agent/api/services/tuning/llm 仅允许转发到 "
                "audio_agent.llm.tuning.*"
            ),
        ),
        *find_non_shim_python_files_in_package(
            base=PKG_API / "services" / "tuning" / "workflow",
            expected_targets=("audio_agent.agent.tuning",),
            rule="api_tuning_workflow_shim_only",
            detail=(
                "audio_agent/api/services/tuning/workflow 仅允许转发到 "
                "audio_agent.agent.tuning.*"
            ),
        ),
        *validate_legacy_api_shims(),
        *validate_canonical_shim_files(),
        *validate_required_asset_dirs(),
    ]

    if not violations:
        print("✅ Structure validation passed")
        print("- root extensions: Python shim only")
        print("- package request/mcp: shim-only verified")
        print("- legacy api compatibility shims: route-forwarding verified")
        print("- canonical backend/observability shims: verified")
        print("- package assets: required directories exist")
        return 0

    print("❌ Structure validation failed")
    for item in violations:
        rel = item.path.relative_to(ROOT) if item.path.exists() else item.path
        print(f"- [{item.rule}] {rel}: {item.detail}")
    return 1


if __name__ == "__main__":
    sys.exit(run())
