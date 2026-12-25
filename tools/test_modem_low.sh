#!/usr/bin/env bash
# Synthetic only. No private inputs or target device.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
stage=$(mktemp -d "${TMPDIR:-/tmp}/marble-low.XXXXXXXX")
trap 'rm -f "$stage/modem_low_test_layout.h" "$stage/test"; rmdir "$stage" 2>/dev/null || true' EXIT
sed -n '/^#define BOOT_LINE_LENGTH/,/^#include "modem_low.h"/{ /^#include "modem_low.h"/!p; }' \
    "$root/shim/loader.c" > "$stage/modem_low_test_layout.h"
# Use the real FB range even with a standalone loader overlay.
printf '%s\n' '#define FB_BASE 0xb8000000UL' >> "$stage/modem_low_test_layout.h"
"${HOST_CC:-/usr/bin/clang}" -std=c11 -Wall -Wextra -Wformat=2 -Werror \
    -fsanitize=address,undefined -fno-sanitize-recover=all \
    -I"$stage" -I"$root/shim" "$root/tools/tests/marble_modem_low_host.c" -o "$stage/test"
"$stage/test"
