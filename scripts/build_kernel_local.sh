#!/usr/bin/env bash
# Rebuild the MARBLE kernel in the persistent dxb tree. The tree keeps its objects, so this is
# incremental; it removes the "already built" marker first, which dxb otherwise trusts.
set -euo pipefail

dxb=/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/dxb-build-10/dxb
kdk=/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/kdk-13.5/KDK_13.5_22G74.kdk
[[ -d $kdk ]] || { echo "build_kernel_local: KDK missing at $kdk" >&2; exit 1; }

rm -f "$dxb/build/xnu.obj/kernel.development.marble"
cd "$dxb"
export MACOS_VERSION=13.5 KERNEL_CONFIG=DEVELOPMENT ARCH_CONFIG=ARM64 MACHINE_CONFIG=MARBLE
export JSONDB=0 BUILDKC=0 BUILDLIB=0 CODEQL=0 KDKROOT="$kdk"
bash build.sh
