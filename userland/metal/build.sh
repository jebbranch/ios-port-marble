#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)
if [[ -n "${BRIDGE_LIB:-}${BRIDGE_VULKAN:-}" ]]; then
    echo 'NativeMetal does not accept BRIDGE_LIB or BRIDGE_VULKAN. Unset both.' >&2
    exit 1
fi
exec python3 -I "$here/native/build.py" "$@"
