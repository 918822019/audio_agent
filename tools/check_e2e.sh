#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

HOST="127.0.0.1"
PORT="9000"
SKIP_RUNTIME="${SKIP_RUNTIME:-0}"
STARTUP_WAIT_SECONDS="${STARTUP_WAIT_SECONDS:-15}"
CHECK_E2E_SERVER_PID=""

log() {
  printf "\n[check_e2e] %s\n" "$1"
}

run_step() {
  local title="$1"
  shift
  log "$title"
  "$@"
}

wait_for_url() {
  local url="$1"
  local timeout_seconds="$2"
  local elapsed=0
  while [[ "$elapsed" -lt "$timeout_seconds" ]]; do
    if curl -sS -f "$url" >/dev/null 2>&1; then
      return 0
    fi
    sleep 1
    elapsed=$((elapsed + 1))
  done
  return 1
}

smoke_runtime() {
  log "启动后端进行运行时冒烟"
  python examples/run_backend.py >/tmp/audio_agent_check_e2e_server.log 2>&1 &
  CHECK_E2E_SERVER_PID="$!"

  cleanup() {
    if [[ -n "$CHECK_E2E_SERVER_PID" ]] && kill -0 "$CHECK_E2E_SERVER_PID" >/dev/null 2>&1; then
      kill "$CHECK_E2E_SERVER_PID" >/dev/null 2>&1 || true
      wait "$CHECK_E2E_SERVER_PID" 2>/dev/null || true
    fi
  }
  trap cleanup EXIT

  local base_url="http://${HOST}:${PORT}"
  if ! wait_for_url "${base_url}/openapi.json" "$STARTUP_WAIT_SECONDS"; then
    printf "[check_e2e] 后端在 %ss 内未就绪，日志如下：\n" "$STARTUP_WAIT_SECONDS"
    cat /tmp/audio_agent_check_e2e_server.log
    return 1
  fi

  run_step "HTTP 冒烟: /" curl -sS -f "${base_url}/" -o /tmp/audio_agent_home_check_e2e.html
  run_step "HTTP 冒烟: /static/developer.html" curl -sS -f "${base_url}/static/developer.html" -o /tmp/audio_agent_dev_check_e2e.html
  run_step "HTTP 冒烟: /static/user.html" curl -sS -f "${base_url}/static/user.html" -o /tmp/audio_agent_user_check_e2e.html
  run_step "HTTP 冒烟: /openapi.json" curl -sS -f "${base_url}/openapi.json" -o /tmp/audio_agent_openapi_check_e2e.json

  log "运行时冒烟通过"
}

run_step "结构校验" python tools/validate_structure.py
run_step "单元测试" pytest -q -m unit
run_step "集成测试" pytest -q -m integration
run_step "契约测试" pytest -q -m contract
run_step "全量测试" pytest -q

if [[ "$SKIP_RUNTIME" == "1" ]]; then
  log "跳过运行时冒烟（SKIP_RUNTIME=1）"
else
  smoke_runtime
fi

log "✅ 一键链路检查全部通过"