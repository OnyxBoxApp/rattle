#!/usr/bin/env bash
# Copyright 2026 Onyx Box
# SPDX-License-Identifier: Apache-2.0

# ask.sh WORK TOOLS ANTT SEED COUNT: Lean answers random questions, and the translator and AnTT have to agree with it.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd); mkdir -p "$1/lean" "$1/w/out"; work=$(cd "$1" && pwd); tools=$(cd "$2" && pwd); antt=$(cd "$3" && pwd); tr=$tools/translate; ulimit -s hard
LEAN_SYSROOT=$(lean --print-prefix); lean=$LEAN_SYSROOT/bin/lean; export LEAN_SYSROOT LEAN_PATH=$work/lean PATH=$antt/target/release:$PATH LEAN_STACK_SIZE_KB=2000000
cd "$work"; python3 "$here/quiz.py" "$4" "$5" > quiz.txt
"$lean" -R "$here" -o lean/Zoo.olean "$here/Zoo.lean" 2>&1 | head -60 || true
cp "$here/Quiz.lean" .; "$lean" -o lean/Quiz.olean Quiz.lean 2>&1 | head -30 || true
cut -d' ' -f1 asked.txt | sort | uniq -c; for k in SYNTAX OPEN ELAB KERNEL; do grep "^$k" asked.txt | cut -c1-420 | head -${SHOW:-6} || true; done
(cd "$tr/lean" && "$lean" -c "$work/lean/Dump.c" Dump.lean && "${lean}c" -O2 -o "$work/lean/dump" "$work/lean/Dump.c" dump.c)
cargo build --release --offline --quiet --manifest-path "$tr/Cargo.toml" --target-dir "$work/target"
cp -rL "$tr/base" base; (cd base && "$lean" -o "$work/lean/TrOv.olean" TrOv.lean); lean/dump overrides.dump -a TrOv > /dev/null
awk '$1=="ok"{sub(":","",$2); print "yes_"$2; print "no_"$2}' asked.txt > roots.txt
lean/dump w/lean.dump -i Quiz -f roots.txt
TR_OV=$work/overrides.dump target/release/tr run w/lean.dump w/out base 2>&1 | tail -15
python3 "$tools/check.py" w "$antt" > check.log 2>&1 || true
grep -v "^  " check.log | cut -c1-300 | tail -25
python3 "$here/marks.py" "$work"
