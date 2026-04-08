# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：tests/unit/test_route_boundary_shims.py
import importlib

import pytest


# 函数 `test_api_routes_package_reexports_backend_registry_and_audio_tune`：自动注释模板，需补充详细说明（Google 风格）。
def test_api_routes_package_reexports_backend_registry_and_audio_tune():
    compat_routes = importlib.import_module("audio_agent.api.routes")
    backend_registry = importlib.import_module("audio_agent.backend.routes.registry")
    backend_audio_tune = importlib.import_module(
        "audio_agent.backend.routes.audio_tune"
    )

    assert compat_routes.include_all_routers is backend_registry.include_all_routers
    assert (
        compat_routes.include_frontend_router
        is backend_registry.include_frontend_router
    )
    assert compat_routes.audio_tune is backend_audio_tune
    assert compat_routes.audio_tune_handlers is backend_audio_tune


@pytest.mark.parametrize(
    ("compat_module_name", "canonical_module_name", "export_names"),
    [
        (
            "audio_agent.api.routes.audio_tune",
            "audio_agent.backend.routes.audio_tune",
            (
                "router",
                "handle_audio_tune_endpoint",
                "handle_audio_ab_judge_endpoint",
            ),
        ),
        (
            "audio_agent.api.routes.lifecycle",
            "audio_agent.backend.routes.lifecycle",
            ("router",),
        ),
        (
            "audio_agent.api.routes.frontend",
            "audio_agent.backend.routes.frontend",
            ("build_frontend_router",),
        ),
        (
            "audio_agent.api.routes.compat",
            "audio_agent.backend.legacy.routes.compat",
            ("router",),
        ),
    ],
)
# 函数 `test_api_route_modules_reexport_backend_route_symbols`：自动注释模板，需补充详细说明（Google 风格）。
def test_api_route_modules_reexport_backend_route_symbols(
    compat_module_name: str,
    canonical_module_name: str,
    export_names: tuple[str, ...],
):
    compat_module = importlib.import_module(compat_module_name)
    canonical_module = importlib.import_module(canonical_module_name)

    for export_name in export_names:
        assert getattr(compat_module, export_name) is getattr(
            canonical_module, export_name
        )


# 函数 `test_backend_compat_route_is_shim_to_legacy_boundary`：自动注释模板，需补充详细说明（Google 风格）。
def test_backend_compat_route_is_shim_to_legacy_boundary():
    compat_module = importlib.import_module("audio_agent.backend.routes.compat")
    legacy_module = importlib.import_module("audio_agent.backend.legacy.routes.compat")

    assert compat_module.router is legacy_module.router


# 函数 `test_backend_audio_tune_route_uses_agent_tuning_service`：自动注释模板，需补充详细说明（Google 风格）。
def test_backend_audio_tune_route_uses_agent_tuning_service():
    backend_audio_tune = importlib.import_module(
        "audio_agent.backend.routes.audio_tune"
    )
    canonical_service = importlib.import_module("audio_agent.agent.tuning.service")

    assert backend_audio_tune.tune_service is canonical_service
