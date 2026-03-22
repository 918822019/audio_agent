#!/usr/bin/env bash
# start.sh — 项目统一启动入口
# 用法：bash start.sh [--port PORT] [--host HOST]
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

PORT="${PORT:-9000}"
HOST="${HOST:-127.0.0.1}"

# 解析命令行参数
while [[ $# -gt 0 ]]; do
  case "$1" in
    --port)  PORT="$2";  shift 2 ;;
    --host)  HOST="$2";  shift 2 ;;
    *) echo "未知参数: $1"; exit 1 ;;
  esac
done

# 加载 .env（如果存在）
if [[ -f "$SCRIPT_DIR/.env" ]]; then
  set -o allexport
  # shellcheck disable=SC1091
  source "$SCRIPT_DIR/.env"
  set +o allexport
fi

# 激活虚拟环境（如果存在）
if [[ -f "$SCRIPT_DIR/.venv/bin/activate" ]]; then
  # shellcheck disable=SC1091
  source "$SCRIPT_DIR/.venv/bin/activate"
elif [[ -f "$SCRIPT_DIR/venv/bin/activate" ]]; then
  # shellcheck disable=SC1091
  source "$SCRIPT_DIR/venv/bin/activate"
fi

echo "启动 Audio Agent 后端..."
echo "  Host : $HOST"
echo "  Port : $PORT"
echo "  URL  : http://$HOST:$PORT/"
echo ""

exec python examples/run_backend.py
