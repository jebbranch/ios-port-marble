#!/usr/bin/env bash
# Apply the numbered 0408–0416 modem series to a clean source archive.
set -euo pipefail
cd "$(dirname "$0")/../.."
src=${1:-/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/modem-0407-local/dxb/xnu}
out=$(mktemp -d ../modem-0416-replay-XXXXXX)
git -C "$src" archive 65be9da -- bsd/conf/files.arm64 bsd/dev/QcomGlink.c bsd/dev/QcomGlink.h bsd/dev/QcomQrtr.c bsd/dev/QcomQrtr.h bsd/dev/marble_adsp.c | tar -xf - -C "$out"
for patch in xnu/patches/040[89]-* xnu/patches/041?-*; do
  git -C "$out" apply --check -p1 "$PWD/$patch"
  git -C "$out" apply -p1 "$PWD/$patch"
  printf 'PASS %s\n' "$patch"
done
for path in "$out"/bsd/conf/files.arm64 "$out"/bsd/dev/*; do
  rel=${path#"$out"/}
  if [[ -f "$src/$rel" ]]; then
    cmp "$path" "$src/$rel"
    printf '%s %s\n' "$(git hash-object "$path")" "$rel"
  fi
done
printf '%s\n' "PASS clean 0408–0416 series replay"
