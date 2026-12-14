#!/usr/bin/env bash
# Both public entry points build the same signed iOS 16 NativeMetal payload.
set -euo pipefail
repo=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)
exec bash "$repo/userland/metal/build.sh" "$@"
