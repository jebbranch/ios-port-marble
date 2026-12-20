#!/usr/bin/env bash
# Build a local-only MARBLE Wi-Fi candidate. Never publishes the embedded firmware.
set -euo pipefail

die() { printf 'wifi-dxb: %s\n' "$*" >&2; exit 1; }

if [[ $# -ne 2 ]]; then
    die "usage: WIFI_CLANG=/path/to/clang [WIFI_LLVM_BIN=/path/to/bin] bash $0 /path/to/plain-kernel /path/to/new-output-dir"
fi
[[ $(uname -s) == Darwin && $(uname -m) == arm64 ]] || die "an arm64 macOS host is required"
[[ $1 = /* && -f $1 ]] || die "supply an absolute path to a plain MARBLE audit kernel"
[[ $2 = /* && ! -e $2 && ! -L $2 ]] || die "supply a new absolute output directory"
[[ ${WIFI_CLANG:-} = /* && -x ${WIFI_CLANG:-} ]] || die "set WIFI_CLANG to Clang 19 or newer"
if [[ -n ${WIFI_XNU_SOURCE:-} ]]; then
    [[ $WIFI_XNU_SOURCE = /* && -d $WIFI_XNU_SOURCE/.git ]] ||
        die "WIFI_XNU_SOURCE must be an absolute local XNU checkout"
    [[ $(git -C "$WIFI_XNU_SOURCE" rev-parse 'refs/tags/xnu-8796.141.3^{commit}') = 1b191cb58250d0705d8a51287127505aa4bc0789 ]] ||
        die "local XNU tag differs from the pinned 8796.141.3 commit"
fi
if [[ -n ${WIFI_LLVM_BIN:-} ]]; then
    [[ $WIFI_LLVM_BIN = /* && -d $WIFI_LLVM_BIN ]] || die "WIFI_LLVM_BIN must be an absolute directory"
fi
for tool in git xcrun python3 jq; do
    command -v "$tool" >/dev/null || die "missing tool: $tool"
done
xnu_jq=$(command -v jq)
[[ $xnu_jq = /* && -x $xnu_jq ]] || die "jq must resolve to an absolute executable path"
xcrun --find iig >/dev/null || die "select a compatible full Xcode"
link_sdk=$(xcrun --sdk macosx --show-sdk-version)

export KDKROOT=${KDKROOT:-/Library/Developer/KDKs/KDK_13.5_22G74.kdk}
[[ $KDKROOT = /* && -d $KDKROOT ]] || die "provide the macOS 13.5 (22G74) KDK at KDKROOT before running"
repo=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)
audit_kernel=$1
umask 077
mkdir "$2"
output=$(cd "$2" && pwd -P)
[[ ! $output =~ [[:space:]] ]] || die "the DXB output path must not contain whitespace"

has_symbol() {
    LC_ALL=C grep -Eq "[[:space:]][A-Za-z][[:space:]]$1$" "$2"
}

# Persist nm output before matching. With pipefail, nm | grep -q can
# falsely fail when grep finds the symbol and closes the pipe first.
xcrun nm -gU "$audit_kernel" > "$output/audit-symbols.txt"
has_symbol _IOSleep "$output/audit-symbols.txt" || die "audit kernel has no IOSleep symbol"
has_symbol _marble_wifi_init "$output/audit-symbols.txt" || die "audit kernel does not contain the MARBLE Wi-Fi hook"
if has_symbol _marble_wifi_runtime_start "$output/audit-symbols.txt"; then
    die "audit kernel is already Wi-Fi embedded; use a plain 8796 MARBLE build"
fi

llvm_args=()
if [[ -n ${WIFI_LLVM_BIN:-} ]]; then
    llvm_args=(--llvm-bin "$WIFI_LLVM_BIN")
fi
python3 "$repo/tools/build_wifi_kernel_archive.py" --kernel "$audit_kernel" \
    --link-sdk-version "$link_sdk" --clang "$WIFI_CLANG" \
    ${llvm_args[@]+"${llvm_args[@]}"} --out "$output/bundle"

dxb="$output/dxb"
dxb_rev=663906528d1cd5ea8fde7de6f16de73db9511549
if [[ -n ${WIFI_DXB_SOURCE:-} ]]; then
    [[ $WIFI_DXB_SOURCE = /* && -d $WIFI_DXB_SOURCE/.git ]] ||
        die "WIFI_DXB_SOURCE must be an absolute local DXB checkout"
    git clone -q --local "$WIFI_DXB_SOURCE" "$dxb"
    git -C "$dxb" checkout -q --detach "$dxb_rev"
else
    git init -q "$dxb"
    git -C "$dxb" fetch -q --depth 1 https://github.com/blacktop/darwin-xnu-build "$dxb_rev"
    git -C "$dxb" checkout -q --detach "$dxb_rev"
fi
if [[ -n ${WIFI_UNIFIED_PATCH:-} ]]; then
    # One authoritative patch replaces the numbered series. Apply it just
    # after DXB clones the pinned XNU, before DXB rewrites build files and runs
    # its own generic compatibility patches.
    [[ -f $WIFI_UNIFIED_PATCH ]] || die "WIFI_UNIFIED_PATCH not found: $WIFI_UNIFIED_PATCH"
    [[ -n ${WIFI_XNU_SOURCE:-} ]] || die "WIFI_UNIFIED_PATCH requires the pinned local WIFI_XNU_SOURCE"
    cp "$repo"/xnu/patches/*.sh "$dxb/patches/"
    # The authoritative patch already carries the staged HFS / libpthread / BearSSL
    # trees; DXB's staging scripts would create them first and make the patch look
    # "already applied" and get skipped.
    rm -f "$dxb"/patches/*-stage-*.sh
else
    cp "$repo"/xnu/patches/*.patch "$repo"/xnu/patches/*.sh "$dxb/patches/"
fi

# Keep the same arm64 libfirehose build as ordinary CI. The caller already
# supplied Xcode, jq and KDK; do not run DXB's package-install path.
# Stage after the full patch/dependency preparation and immediately before
# build_xnu(), so DXB only runs its non-idempotent staging scripts once.
dxb_script="$dxb/build.sh"
for anchor in 'ARCHS="x86_64 arm64e" VALID_ARCHS="x86_64 arm64e"' \
              '^    install_deps$' '^        build_xnu$' '^    export PATH='; do
    count=$(LC_ALL=C grep -c "$anchor" "$dxb_script" || true)
    [[ $count = 1 ]] || die "DXB adaptation expected one occurrence of: $anchor"
done
sed -i '' \
    -e 's/ARCHS="x86_64 arm64e" VALID_ARCHS="x86_64 arm64e"/ARCHS="arm64" VALID_ARCHS="arm64" OTHER_CFLAGS="-mkernel -nostdinc -Wno-packed -mcpu=cortex-a55"/' \
    -e 's/^    install_deps$/    : # Dependencies are supplied by the local caller./' \
    -e 's/ | jq / | "$WIFI_JQ" /g' \
    -e '/^        build_xnu$/i\
        python3 "$WIFI_REPO/tools/stage_wifi_kernel_bundle.py" --build "$WIFI_BUNDLE" --xnu "$WORK_DIR/xnu"
' \
    -e 's/^        build_xnu$/        MARBLE_WIFI_EMBEDDED=1 build_xnu/' \
    "$dxb_script"
if [[ -n ${WIFI_XNU_SOURCE:-} ]]; then
    # The environment gate above pins this checkout to the exact 8796.141.3
    # commit. Avoid querying DXB's release JSON for the XNU tag: that API can
    # be unavailable on the local build host even though the pinned source is
    # already present.
    python3 - "$dxb_script" <<'PY'
from pathlib import Path
import sys

path = Path(sys.argv[1])
text = path.read_text()
old_version = 'XNU_VERSION=$(curl -s $RELEASE_URL | "$WIFI_JQ" -r \'.projects[] | select(.project=="xnu") | .tag\')'
new_version = 'XNU_VERSION=xnu-8796.141.3'
if text.count(old_version) != 1:
    raise SystemExit("DXB local-XNU adaptation expected exactly one release tag query")
text = text.replace(old_version, new_version)
old = 'git clone --branch "${XNU_VERSION}" https://github.com/apple-oss-distributions/xnu.git "${WORK_DIR}/xnu"'
new = '''git clone --depth 1 --single-branch --branch "${XNU_VERSION}" "file://${WIFI_XNU_SOURCE}" "${WORK_DIR}/xnu"
        if [ -n "${WIFI_UNIFIED_PATCH:-}" ]; then
            git -C "${WORK_DIR}/xnu" apply --check "$WIFI_UNIFIED_PATCH"
            git -C "${WORK_DIR}/xnu" apply "$WIFI_UNIFIED_PATCH"
        fi'''
if text.count(old) != 1:
    raise SystemExit("DXB local-XNU adaptation expected exactly one clone command")
path.write_text(text.replace(old, new))
PY
fi
bash -n "$dxb_script"

(
    cd "$dxb"
    unset MARBLE_WIFI_EMBEDDED MAKEFLAGS MFLAGS
    export MACOS_VERSION=13.5 KERNEL_CONFIG=DEVELOPMENT ARCH_CONFIG=ARM64 MACHINE_CONFIG=MARBLE
    export MARBLE_XNU_IOS_TARGET=1
    export JSONDB=0 BUILDKC=0 BUILDLIB=0 CODEQL=0
    export WIFI_REPO="$repo" WIFI_BUNDLE="$output/bundle" WIFI_JQ="$xnu_jq"
    bash build.sh
) 2>&1 | tee "$output/build.log"

# DXB can otherwise skip a malformed patch and still produce a kernel.
bad=$(LC_ALL=C awk '/Skipping patch / {
    sub(/^.*Skipping patch /, ""); sub(/ .*$/, ""); sub(/^.*\//, "");
    if ($0 != "0172-marble-shm-plain-physical.patch") print
}' "$output/build.log")
while IFS= read -r patch; do
    if [[ -n $patch && -f "$repo/xnu/patches/$patch" ]]; then
        die "repository patch skipped: $patch"
    fi
done <<< "$bad"

kernel="$dxb/fakeroot/System/Library/Kernels/kernel.development.marble"
[[ -s $kernel ]] || die "no linked MARBLE kernel"
xcrun nm -gU "$kernel" > "$output/wifi-symbols.txt"
for symbol in _marble_wifi_runtime_start _nw_wifi_start _marble_wifi_smmu_commit; do
    has_symbol "$symbol" "$output/wifi-symbols.txt" || die "final kernel missing $symbol"
done
for marker in \
    'MARBLE MARK: wifi runtime v1 embedded=%d admitted=%d' \
    'MARBLE MARK: wifi handoff v1 readonly=1 stage=%d gdsc=%#x halted=%#x wlan=%#x perst=%#x' \
    'MARBLE MARK: wifi pcie v2 stage=%d id=%#x subsystem=%#x bar=%#x bytes=%#x soc=%#x sub=%#x' \
    'MARBLE WIFI CAPS: reject=%s offset=%#x raw=%#x errno=%d' \
    'MARBLE WIFI PCICMD: before=%#x after=%#x action=%u errno=%d' \
    'MARBLE WIFI SMMU CONFLICT: slot=%u reason=%u sid=%#x bank=%u smr=%#x s2cr=%#x' \
    'MARBLE WIFI UC0385: open type=%u client=%p' \
    'MARBLE FB DPU1: mode=%u ready=%u reason=%u pipes=%#x flush=%#x slot=%u ctx=%u' \
    'MARBLE FB DPU1: latch timeout slot=%u count=%u' \
    'MARBLE FB DPU1: flip=%u slot=%u timeout=%u' \
    'MARBLE BATT MAP1: cap=%u mv=%u raw_ma=%d ma=%d usb=%u status=%u ext=%d capable=%d charging=%d full=%d' \
    'MARBLE BATT TIME2: t_us=%llu gap_us=%llu poll_us=%llu update_us=%u usb=%u status=%u ext=%d charging=%d' \
    'smmu-banks'; do
    LC_ALL=C grep -aFq -- "$marker" "$kernel" || die "final kernel missing marker: $marker"
done
cp "$kernel" "$output/kernel.wifi"
printf 'Local raw kernel: %s/kernel.wifi (not a boot image)\n' "$output"
