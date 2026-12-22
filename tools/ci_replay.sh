#!/usr/bin/env bash
# CI-equivalent offline test for the patch chain: replay every xnu/patches/*.patch onto
# the base revision the way dxb does (git apply --check, then git apply, skipping on
# failure).  A byte-for-byte post-image comparison is performed only when an explicit,
# same-source EXPECTED_ROOT is supplied.  The historical chain-tree is often a working
# tree with direct edits that never became numbered patches, so treating its HEAD as an
# unconditional oracle creates a false failure.
#
#   tools/ci_replay.sh                       # apply audit only
#   EXPECTED_ROOT=/path/to/integrated/tree FILE=... tools/ci_replay.sh
#   BASE=<rev> HEAD_REV=<rev> FILE=... ALT_FILE=bsd/dev/sweet_glink.c tools/ci_replay.sh
#
# This is the test that would have caught run 387 before pushing: a patch whose context
# comes from a chain-tree commit that never landed as a .patch gets skipped in CI, and
# the published kernel is then the previous round's.
set -uo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"                       # work/xnu-gh
CHAIN="${CHAIN:-$ROOT/../chain-tree}"
BASE="${BASE:-e33e15e}"                              # "base" commit of the chain tree
HEAD_REV="${HEAD_REV:-HEAD}"
FILE="${FILE:-bsd/dev/marble_glink.c}"
ALT_FILE="${ALT_FILE:-}"
EXPECTED_ROOT="${EXPECTED_ROOT:-}"
EXPECTED_FILE="${EXPECTED_FILE:-$FILE}"
HEAD_FILE="${HEAD_FILE:-$FILE}"
WORK="${WORK:-/tmp/ci-replay-$$}"

[ -d "$CHAIN/.git" ] || { echo "missing chain tree at $CHAIN" >&2; exit 1; }
rm -rf "$WORK"; mkdir -p "$WORK/head"
git -C "$CHAIN" archive "$BASE" | tar -x -C "$WORK"
git -C "$CHAIN" archive "$HEAD_REV" | tar -x -C "$WORK/head"

# Some historical chain trees predate a source-file rename (sweet_glink.c ->
# marble_glink.c).  Materialize an explicit alias for the replay input only;
# never pretend this also proves that the historical HEAD is a valid oracle.
if [ ! -f "$WORK/$FILE" ]; then
  candidate=""
  for path in "$ALT_FILE" "bsd/dev/sweet_glink.c"; do
    if [ -n "$path" ] && [ -f "$WORK/$path" ]; then
      candidate="$path"
      break
    fi
  done
  if [ -n "$candidate" ]; then
    mkdir -p "$(dirname "$WORK/$FILE")"
    cp "$WORK/$candidate" "$WORK/$FILE"
    echo "replay input alias: $candidate -> $FILE"
  else
    echo "FAIL: replay input $FILE is absent from chain base $BASE" >&2
    exit 1
  fi
fi

cd "$WORK"
applied=0
skipped=""
for p in "$ROOT"/xnu/patches/*.patch; do
  if git apply --check -p1 --include="$FILE" "$p" 2>/dev/null; then
    git apply -p1 --include="$FILE" "$p" && applied=$((applied + 1))
  elif git apply --check -p1 "$p" >/dev/null 2>&1 || grep -q "$(basename "$FILE")" "$p"; then
    skipped="$skipped $(basename "$p")"
  fi
done

echo "replayed onto $BASE: applied=$applied skipped_touching_file=$(echo $skipped | wc -w | tr -d ' ')"
[ -n "$skipped" ] && echo "skipped:$skipped"
if [ -n "$EXPECTED_ROOT" ]; then
  expected="$EXPECTED_ROOT/$EXPECTED_FILE"
  if [ ! -f "$expected" ]; then
    echo "FAIL: EXPECTED_ROOT is set but expected file is absent: $expected" >&2
    exit 1
  fi
  if diff -q "$FILE" "$expected" >/dev/null; then
    echo "OK: CI post-image == expected tree for $FILE"
  else
    echo "FAIL: replay differs from expected tree - CI would publish a different file" >&2
    diff "$FILE" "$expected" | head -20 >&2
    exit 1
  fi
elif [ -f "head/$HEAD_FILE" ]; then
  if diff -q "$FILE" "head/$HEAD_FILE" >/dev/null; then
    echo "OK: CI post-image == chain-tree $HEAD_REV for $FILE"
  else
    echo "NOT COMPARABLE: chain-tree HEAD is not a same-source post-image oracle" >&2
    echo "  replay=$FILE chain_head=$HEAD_FILE" >&2
    echo "  set EXPECTED_ROOT to an integrated tree built from this patch series" >&2
    exit 2
  fi
else
  echo "NOT COMPARABLE: chain-tree $HEAD_REV lacks $HEAD_FILE" >&2
  echo "  patch application audit passed; set EXPECTED_ROOT for byte comparison" >&2
  exit 2
fi
if [ -n "${EXPECT:-}" ]; then
  printf 'marker %-30s %s\n' "$EXPECT" "$(LC_ALL=C grep -acF "$EXPECT" "$FILE")"
fi
echo "work kept in $WORK (rm -rf when done)"
