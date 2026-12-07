#!/usr/bin/env bash
# Compatibility wrapper for existing Waypaper hooks and scripts.
# New installations call scripts/theme-reload.sh directly.
set -euo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
exec bash "$SCRIPT_DIR/theme-reload.sh" "$@"
