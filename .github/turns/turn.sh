#!/bin/bash
# Copyright 2026 Onyx Box
# SPDX-License-Identifier: Apache-2.0

# turn.sh: does as much of rattle/bootstrap.sh as fits in one turn on a small machine, and goes on from the last turn.
# It runs the same steps from bootstrap/steps.sh in the same order. What differs is only when they stop and how many run at once.

set -euo pipefail
turns=$(dirname "$(realpath "$0")")
cd "$turns/../../rattle"
source bootstrap/steps.sh

done_=build/turns
mkdir -p build/stage{1..5} $done_
finished() { [ -e "$done_/$1" ]; }
finish() { date -u +%FT%TZ > "$done_/$1"; echo "== finished: $1"; }
# A stage that was cut short starts again from an empty folder. Only stage 1 keeps its pieces.
fresh() { rm -rf "build/$1"; mkdir -p "build/$1"; }

export ANTT_CACHE_DIR=$PWD/build/stage1/antt-cache
export SLOTS=$PWD/build/slots RUN_UNDER=$turns/limit.sh

if ! finished stage0; then
  echo "== stage 0: antt"
  build_antt
  finish stage0
fi
# These are quick, and are made from the sources, so every turn makes them again.
generate_sources
bootstrap/mounts/generate.sh

if ! finished stage1; then
  echo "== stage 1: the first compiler, built by antt"
  # antt stops at nine tenths of the machine's memory unless it is told otherwise. One step needs 17 GB, so it may use swap.
  room=${ROOM:-24GiB} JOBS=${ANTT_JOBS:-3} compile_with_antt build/stage1/bootstrap
  finish stage1
fi

if ! finished stage2; then
  echo "== stage 2: the whole compiler, built by the first"
  fresh stage2
  compile_with_prover build/stage1/bootstrap build/stage2
  # The image is linked offline, and a new machine has none of the crates yet.
  env -C ../antt cargo fetch --locked --target $musl
  build_image
  link build/stage1/bootstrap build/stage2 rattle --image $image
  cp $image build/stage2.image
  finish stage2
fi
# A later turn has no Cargo folder, and all later stages link the one image that stage 2 made.
image=build/stage2.image

if ! finished stage3; then
  echo "== stage 3"
  fresh stage3
  optimize build/stage2/rattle build/stage3
  link build/stage2/rattle build/stage3 rattle --image $image
  finish stage3
fi

for stage in 4 5; do
  finished stage$stage && continue
  echo "== stage $stage"
  fresh stage$stage
  optimize build/stage$((stage - 1))/rattle build/stage$stage -O3 --profile compiler/cli/rattle/profile.txt
  link build/stage$((stage - 1))/rattle build/stage$stage rattle --image $image
  finish stage$stage
done

diff --recursive --brief build/stage4 build/stage5
install build/stage5/rattle build/rattle
echo "== stages 4 and 5 are equal, byte for byte"
sha256sum build/rattle
finish all
