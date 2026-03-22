#!/usr/bin/env bash
# 运行 macOS 集成测试并收集 /tmp/coreaudio_tap.log
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
echo "Running macOS integration test..."
python "$SCRIPT_DIR/macos_integration_test.py" || true
if [ -f /tmp/coreaudio_tap.log ]; then
  echo "Found /tmp/coreaudio_tap.log — copying to ./artifacts/coreaudio_tap.log"
  mkdir -p artifacts
  cp /tmp/coreaudio_tap.log artifacts/coreaudio_tap.log
  echo "Log copied to artifacts/coreaudio_tap.log"
else
  echo "/tmp/coreaudio_tap.log not found — run test on macOS with pyobjc installed and microphone permission granted."
fi
