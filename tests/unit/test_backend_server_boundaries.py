# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：tests/unit/test_backend_server_boundaries.py
import importlib


# 函数 `test_api_server_reexports_backend_server_app_and_main`：自动注释模板，需补充详细说明（Google 风格）。
def test_api_server_reexports_backend_server_app_and_main():
    compat_module = importlib.import_module("audio_agent.api.server")
    canonical_module = importlib.import_module("audio_agent.backend.server")

    assert compat_module.app is canonical_module.app
    assert compat_module.main is canonical_module.main
    assert compat_module.audio_tune is canonical_module.audio_tune


# 函数 `test_backend_routes_exposes_canonical_registry_functions`：自动注释模板，需补充详细说明（Google 风格）。
def test_backend_routes_exposes_canonical_registry_functions():
    backend_routes = importlib.import_module("audio_agent.backend.routes")
    registry = importlib.import_module("audio_agent.backend.routes.registry")

    assert backend_routes.include_all_routers is registry.include_all_routers
    assert backend_routes.include_frontend_router is registry.include_frontend_router
