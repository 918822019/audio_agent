#!/bin/zsh

# 常用命令:
#   ./configure_claude_proxy.sh \
#     --base-url http://127.0.0.1:8181 \
#     --auth-token sk-fake-token \
#     --model "GPT 5.3-codex" \
#     --insecure-tls 1
#   source ~/.zshrc

set -euo pipefail

usage() {
    cat <<'EOF'
用法:
  ./configure_claude_proxy.sh [选项]

选项:
  --base-url URL          Claude 代理地址，默认 http://127.0.0.1:8181
  --auth-token TOKEN      Claude 鉴权 token，默认 sk-fake-token
  --model MODEL           Claude 默认模型，默认 GPT 5.3-codex
  --binary-path PATH      Claude 可执行文件路径，默认自动探测
  --config-file PATH      settings.json 输出路径
  --shell-file PATH       shell 环境脚本输出路径
  --zshrc-file PATH       zshrc 文件路径
  --disable-betas 0|1     是否关闭实验 betas，默认 1
  --insecure-tls 0|1      是否写入 NODE_TLS_REJECT_UNAUTHORIZED=0，默认 0
  --no-shell-file         不生成 shell 环境脚本
  --no-zshrc             不修改 zshrc
  --dry-run               只打印结果，不落盘
  --help                  显示帮助

示例:
  ./configure_claude_proxy.sh
  ./configure_claude_proxy.sh --base-url http://127.0.0.1:8181 \
            --auth-token sk-fake-token --model GPT\ 5.3-codex \
            --insecure-tls 1
    source ~/.zshrc
EOF
}

log() {
    printf '%s\n' "$*"
}

fail() {
    printf '错误: %s\n' "$*" >&2
    exit 1
}

detect_claude_binary() {
    local detected
    detected="$(command -v claude 2>/dev/null || true)"
    if [[ -n "$detected" ]]; then
        printf '%s\n' "$detected"
        return
    fi
    printf '/opt/homebrew/bin/claude\n'
}

BASE_URL="${CLAUDE_PROXY_BASE_URL:-http://127.0.0.1:8181}"
AUTH_TOKEN="${CLAUDE_PROXY_AUTH_TOKEN:-sk-fake-token}"
MODEL="${CLAUDE_PROXY_MODEL:-GPT 5.3-codex}"
BINARY_PATH="${CLAUDE_BINARY_PATH:-$(detect_claude_binary)}"
HOME_DIR="${CLAUDE_HOME_DIR:-$HOME}"
CONFIG_FILE="$HOME_DIR/.claude/settings.json"
SHELL_FILE="$HOME_DIR/.claude/claude-proxy-env.zsh"
ZSHRC_FILE="$HOME_DIR/.zshrc"
DISABLE_BETAS="${CLAUDE_DISABLE_BETAS:-1}"
INSECURE_TLS="${CLAUDE_INSECURE_TLS:-0}"
WRITE_SHELL_FILE=1
UPDATE_ZSHRC=1
DRY_RUN=0

while [[ $# -gt 0 ]]; do
    case "$1" in
        --base-url)
            [[ $# -ge 2 ]] || fail "--base-url 缺少参数"
            BASE_URL="$2"
            shift 2
            ;;
        --auth-token)
            [[ $# -ge 2 ]] || fail "--auth-token 缺少参数"
            AUTH_TOKEN="$2"
            shift 2
            ;;
        --model)
            [[ $# -ge 2 ]] || fail "--model 缺少参数"
            MODEL="$2"
            shift 2
            ;;
        --binary-path)
            [[ $# -ge 2 ]] || fail "--binary-path 缺少参数"
            BINARY_PATH="$2"
            shift 2
            ;;
        --config-file)
            [[ $# -ge 2 ]] || fail "--config-file 缺少参数"
            CONFIG_FILE="$2"
            shift 2
            ;;
        --shell-file)
            [[ $# -ge 2 ]] || fail "--shell-file 缺少参数"
            SHELL_FILE="$2"
            shift 2
            ;;
        --zshrc-file)
            [[ $# -ge 2 ]] || fail "--zshrc-file 缺少参数"
            ZSHRC_FILE="$2"
            shift 2
            ;;
        --disable-betas)
            [[ $# -ge 2 ]] || fail "--disable-betas 缺少参数"
            DISABLE_BETAS="$2"
            shift 2
            ;;
        --insecure-tls)
            [[ $# -ge 2 ]] || fail "--insecure-tls 缺少参数"
            INSECURE_TLS="$2"
            shift 2
            ;;
        --no-shell-file)
            WRITE_SHELL_FILE=0
            shift
            ;;
        --no-zshrc)
            UPDATE_ZSHRC=0
            shift
            ;;
        --dry-run)
            DRY_RUN=1
            shift
            ;;
        --help)
            usage
            exit 0
            ;;
        *)
            fail "未知参数: $1"
            ;;
    esac
done

[[ -n "$BASE_URL" ]] || fail "代理地址不能为空"
[[ -n "$AUTH_TOKEN" ]] || fail "auth token 不能为空"
[[ -n "$MODEL" ]] || fail "模型名不能为空"
[[ "$DISABLE_BETAS" == "0" || "$DISABLE_BETAS" == "1" ]] || \
    fail "--disable-betas 仅支持 0 或 1"
[[ "$INSECURE_TLS" == "0" || "$INSECURE_TLS" == "1" ]] || \
    fail "--insecure-tls 仅支持 0 或 1"

backup_file() {
    local target
    local backup
    target="$1"
    [[ -f "$target" ]] || return 0
    backup="$target.bak.$(date +%Y%m%d%H%M%S)"
    if [[ "$DRY_RUN" == "1" ]]; then
        log "[dry-run] 备份 $target -> $backup"
    else
        cp "$target" "$backup"
    fi
}

write_settings_json() {
    local python_bin
    python_bin="$(command -v python3 2>/dev/null || true)"
    [[ -n "$python_bin" ]] || fail "未找到 python3，无法写入 JSON 配置"

    "$python_bin" - "$CONFIG_FILE" "$BASE_URL" "$AUTH_TOKEN" "$MODEL" \
        "$DISABLE_BETAS" "$INSECURE_TLS" "$DRY_RUN" <<'PY'
import json
import os
import sys

(
    path,
    base_url,
    auth_token,
    model,
    disable_betas,
    insecure_tls,
    dry_run,
) = sys.argv[1:]
data = {}
if os.path.exists(path):
    try:
        with open(path, encoding="utf-8") as handle:
            loaded = json.load(handle)
        if isinstance(loaded, dict):
            data = loaded
    except Exception:
        data = {}

env = data.get("env")
if not isinstance(env, dict):
    env = {}

env.update(
    {
        "ANTHROPIC_BASE_URL": base_url,
        "ANTHROPIC_AUTH_TOKEN": auth_token,
        "ANTHROPIC_MODEL": model,
        "CLAUDE_CODE_DISABLE_EXPERIMENTAL_BETAS": disable_betas,
    }
)
if insecure_tls == "1":
    env["NODE_TLS_REJECT_UNAUTHORIZED"] = "0"
else:
    env.pop("NODE_TLS_REJECT_UNAUTHORIZED", None)

data["env"] = env
data["model"] = model
content = json.dumps(data, ensure_ascii=False, indent=2) + "\n"

if dry_run == "1":
    print("===== settings.json =====")
    print(content, end="")
else:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(content)
PY
}

write_shell_env() {
    local shell_content
    local tls_line
    tls_line=""
    if [[ "$INSECURE_TLS" == "1" ]]; then
        tls_line='export NODE_TLS_REJECT_UNAUTHORIZED="0"'
    fi

    shell_content=$(cat <<EOF
# Auto-generated by configure_claude_proxy.sh
export ANTHROPIC_BASE_URL="$BASE_URL"
export ANTHROPIC_AUTH_TOKEN="$AUTH_TOKEN"
export ANTHROPIC_MODEL="$MODEL"
export CLAUDE_CODE_DISABLE_EXPERIMENTAL_BETAS="$DISABLE_BETAS"
$tls_line
alias claude="$BINARY_PATH"
alias kimi="$BINARY_PATH"
EOF
)

    if [[ "$DRY_RUN" == "1" ]]; then
        log "===== $(basename "$SHELL_FILE") ====="
        log "$shell_content"
        return
    fi

    mkdir -p "$(dirname "$SHELL_FILE")"
    printf '%s\n' "$shell_content" > "$SHELL_FILE"
}

update_zshrc_block() {
    local python_bin
    python_bin="$(command -v python3 2>/dev/null || true)"
    [[ -n "$python_bin" ]] || fail "未找到 python3，无法更新 zshrc"

    "$python_bin" - "$ZSHRC_FILE" "$SHELL_FILE" "$DRY_RUN" <<'PY'
import os
import sys

path, shell_file, dry_run = sys.argv[1:]
marker_start = "# >>> claude-proxy >>>"
marker_end = "# <<< claude-proxy <<<"
block = (
    f"{marker_start}\n"
    f"[ -f \"{shell_file}\" ] && source \"{shell_file}\"\n"
    f"{marker_end}\n"
)

content = ""
if os.path.exists(path):
    with open(path, encoding="utf-8") as handle:
        content = handle.read()

start = content.find(marker_start)
end = content.find(marker_end)
if start != -1 and end != -1 and end >= start:
    end += len(marker_end)
    if end < len(content) and content[end:end + 1] == "\n":
        end += 1
    updated = content[:start] + block + content[end:]
else:
    if content and not content.endswith("\n"):
        content += "\n"
    updated = content + ("\n" if content else "") + block

if dry_run == "1":
    print("===== zshrc block =====")
    print(block, end="")
else:
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(updated)
PY
}

log "写入 Claude 配置:"
log "  base_url: $BASE_URL"
log "  model: $MODEL"
log "  binary: $BINARY_PATH"
log "  insecure_tls: $INSECURE_TLS"
log "  config_file: $CONFIG_FILE"

backup_file "$CONFIG_FILE"
write_settings_json

if [[ "$WRITE_SHELL_FILE" == "1" ]]; then
    backup_file "$SHELL_FILE"
    write_shell_env
fi

if [[ "$UPDATE_ZSHRC" == "1" && "$WRITE_SHELL_FILE" == "1" ]]; then
    backup_file "$ZSHRC_FILE"
    update_zshrc_block
fi

if [[ "$DRY_RUN" == "1" ]]; then
    log "[dry-run] 未写入任何文件"
else
    log "完成。"
    log "建议执行: source $ZSHRC_FILE"
fi