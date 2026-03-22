#!/usr/bin/env bash
# Compatibility shim for examples/integration/run_macos_integration.sh
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
bash "$SCRIPT_DIR/integration/run_macos_integration.sh" "$@"
