#!/bin/bash
# 前端静态资源合并脚本
# 用途：把 frontend 子目录中的文件复制到根目录，使得 /static 路由可以直接访问

set -e

FRONTEND_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$FRONTEND_DIR"

echo "[INFO] Copying frontend static assets..."

# 复制 JavaScript 文件
echo "[DEBUG] Copying JS files from controls/ and services/ to root..."
cp -v controls/control_core.js . || true
cp -v controls/control_radar.js . || true
cp -v controls/live_control.js . || true
cp -v services/api_client.js . || true
cp -v services/fragment_include.js . || true

# 复制 CSS 文件
echo "[DEBUG] Copying CSS files from styles/ to root..."
cp -v styles/styles.css . || true
cp -v styles/control.css . || true

echo "[INFO] Frontend static assets copied successfully."
echo "[INFO] Run this script after any changes to files in controls/, services/, or styles/ directories."
