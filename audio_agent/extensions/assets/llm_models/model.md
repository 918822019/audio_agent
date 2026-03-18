针对 macOS 环境，如果你想在 Claude Code 中使用第三方的 Claude 模型（例如通过 OpenRouter、中转 API 或本地代理），最稳定的方式是利用 macOS 的 `zsh` 环境脚本和 `json` 配置文件。

以下是专门为 macOS 优化的 **Claude Code 第三方接入增强版文档**，包含了自动化脚本。

---

# Claude Code 第三方模型接入指南 (macOS 专版)

本指南介绍如何在 macOS 上绕过 Anthropic 官方限制，接入支持 Anthropic 协议的第三方 Claude 镜像或兼容模型。

## 1. 环境准备

确保你已经安装了 Claude Code 命令行工具：

```bash
npm install -g @anthropic-ai/claude-code

```

如果你已经在这个仓库里，优先直接用现成脚本：

```bash
./configure_claude_proxy.sh \
  --base-url http://127.0.0.1:8181 \
  --auth-token sk-fake-token \
  --model "GPT 5.3-codex" \
  --insecure-tls 1
source ~/.zshrc
```

## 2. 关键配置原理

macOS 上的 Claude Code 优先读取 `~/.claude/settings.json`。通过在该文件中注入 `env` 变量，可以强制程序走向第三方网关并跳过官方登录。

---

## 3. 自动化配置脚本 (macOS 增强版)

你可以将以下脚本保存为 `claude-config.sh`，它会自动处理 JSON 写入并设置正确的权限。

```bash
#!/bin/zsh

# --- 配置区 ---
# 常见的第三方模型名称: claude-3-5-sonnet-20241022, gpt-4o, deepseek-chat
DEFAULT_MODEL="claude-3-5-sonnet-20241022"
CONFIG_FILE="$HOME/.claude/settings.json"

echo "🍏 Claude Code macOS 第三方接入工具"
echo "------------------------------------"

# 1. 获取用户输入
read "BASE_URL?请输入第三方 API 基础地址 (例如 https://api.xxx.com/v1): "
read "API_KEY?请输入你的 API Key (sk-xxx): "
read "SELECTED_MODEL?请输入模型名称 (直接回车使用 $DEFAULT_MODEL): "
SELECTED_MODEL=${SELECTED_MODEL:-$DEFAULT_MODEL}

# 2. 创建目录
mkdir -p "$HOME/.claude"

# 3. 写入配置文件 (使用 Apple 标准的 JSON 格式)
cat <<EOF > "$CONFIG_FILE"
{
  "env": {
    "ANTHROPIC_BASE_URL": "$BASE_URL",
    "ANTHROPIC_AUTH_TOKEN": "$API_KEY",
    "ANTHROPIC_MODEL": "$SELECTED_MODEL",
    "hasCompletedOnboarding": true
  }
}
EOF

echo "\n✅ 配置文件已更新: $CONFIG_FILE"

# 4. 注入环境变量到当前 Shell (可选)
echo "💡 提示：为了确保万无一失，建议在 ~/.zshrc 中添加以下别名："
echo "alias claude='ANTHROPIC_BASE_URL=\"$BASE_URL\" ANTHROPIC_AUTH_TOKEN=\"$API_KEY\" ANTHROPIC_MODEL=\"$SELECTED_MODEL\" claude'"

echo "\n🚀 现在尝试运行: claude"

```

### 使用方法：

1. 打开终端，创建脚本：`nano claude-config.sh`
2. 粘贴上方内容，按 `Ctrl+O` 保存，`Ctrl+X` 退出。
3. 运行脚本：`chmod +x claude-config.sh && ./claude-config.sh`

---

## 4. 针对 macOS 用户的高级技巧

### 技巧 A：解决 "401 Unauthorized" 登录拦截

如果启动时依然弹出 Browser 登录界面，说明 `hasCompletedOnboarding` 没生效。请手动执行：

```bash
# 强行删除旧的认证缓存
rm -rf ~/Library/Application\ Support/claude-code/auth

```

### 技巧 B：使用 Raycast / Alfred 快速启动

如果你使用 Raycast，可以创建一个 **Script Command**，内容如下，这样你可以一键开启不同模型的编程助手：

```bash
#!/bin/bash
# @raycast.schemaVersion 1
# @raycast.title Claude Code (Third Party)
# @raycast.mode silent

export ANTHROPIC_BASE_URL="你的地址"
export ANTHROPIC_AUTH_TOKEN="你的KEY"
open -a Terminal "`which claude`"

```

### 技巧 C：处理 SSL 证书问题

macOS 对第三方 API 的安全检查较严。如果遇到证书报错，可以在启动命令前加上：

```bash
NODE_TLS_REJECT_UNAUTHORIZED=0 claude

```

_(注意：仅在受信任的内网或可靠中转环境中使用此开关)_

---

## 5. 常用第三方地址参考

| 供应商                | 建议 Base URL                  | 备注                          |
| --------------------- | ------------------------------ | ----------------------------- |
| **OpenRouter**        | `https://openrouter.ai/api/v1` | 需确保 Model 名加上厂商前缀   |
| **One API / New API** | `https://your-domain.com/v1`   | 兼容性最广的开源中转方案      |
| **Ollama (本地)**     | `http://localhost:11434/v1`    | 配合 `qwen2.5-coder` 效果极佳 |

---

**配置完成后，是否需要我帮你写一个检测当前 Claude Code 正在连接哪个后端的测试指令？**
