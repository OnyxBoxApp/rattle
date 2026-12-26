#!/bin/bash
# Copyright 2026 Onyx Box
# SPDX-License-Identifier: Apache-2.0

# limit.sh COMMAND...: runs it once one of $COMPILERS slots is free. The lock goes when the command ends.

mkdir -p "$SLOTS"
while :; do
  for ((slot = 1; slot <= ${COMPILERS:-3}; slot++)); do
    exec 9> "$SLOTS/$slot"
    if flock --nonblock 9; then exec "$@"; fi
  done
  sleep 0.2
done
