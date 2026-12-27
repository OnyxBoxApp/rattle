#!/usr/bin/env bash
# Copyright 2026 Onyx Box
# SPDX-License-Identifier: Apache-2.0
# probe.sh WORK TOOLS ANTT LABEL: which false statements pass, one name at a time
set -uo pipefail
here=$(cd "$(dirname "$0")" && pwd); mkdir -p "$1/lean"; work=$(cd "$1" && pwd); tools=$(cd "$2" && pwd); antt=$(cd "$3" && pwd); tr=$tools/translate; ulimit -s hard
LEAN_SYSROOT=$(lean --print-prefix); lean=$LEAN_SYSROOT/bin/lean; export LEAN_SYSROOT LEAN_PATH=$work/lean PATH=$antt/target/release:$PATH LEAN_STACK_SIZE_KB=2000000
(cd "$tr/lean" && "$lean" -c "$work/lean/Dump.c" Dump.lean && "${lean}c" -O2 -o "$work/lean/dump" "$work/lean/Dump.c" dump.c)
cargo build --release --offline --quiet --manifest-path "$tr/Cargo.toml" --target-dir "$work/target"
cp -rL "$tr/base" "$work/base"; (cd "$work/base" && "$lean" -o "$work/lean/TrOv.olean" TrOv.lean); "$work/lean/dump" "$work/overrides.dump" -a TrOv > /dev/null
one() {
  local file=$1 name=$2 w=$work/$1.$RANDOM; mkdir -p "$w/out"
  "$work/lean/dump" "$w/lean.dump" -i "$file" -r "$name" > "$w/log" 2>&1 && TR_OV=$work/overrides.dump "$work/target/release/tr" run "$w/lean.dump" "$w/out" "$work/base" "$name" >> "$w/log" 2>&1 && python3 "$tools/check.py" "$w" "$antt" "$name" >> "$w/log" 2>&1
  echo "@@ $4 $file $name exit $? $(grep -o "PASSED.*declarations\|not proved.*\|FAILED.*\|panicked.*" "$w/log" | head -2 | tr '\n' ' ' | cut -c1-200)"
  if grep -q "no drafts\|panicked" "$w/log"; then grep -h "" "$w"/out/fail.tsv 2>/dev/null | cut -c1-400 | head -12; grep -v "^WORK" "$w/log" | cut -c1-260 | tail -12; fi
  grep -v "eps" "$w/log" | grep -A4 "^-- " | cut -c1-300 | head -8; [ "${5:-}" ] && tail -5 "$w/log" | cut -c1-300
}
while read -r file names; do (
  (cd "$here" && "$lean" -o "$work/lean/$file.olean" "$file.lean" 2>&1 | cut -c1-300 | head -20)
  for n in $names; do one "$file" "$n" x "$4"; done ) > "$work/$file.said" 2>&1 &
done < "$here/ask.txt"
wait; cat "$work"/*.said
