#!/bin/sh
# Copyright Idempotent Ltd, licensed under the Mozilla Public License Version 2.0.
# SPDX-License-Identifier: MPL-2.0

# Gives dioread_lock to each ext4 filesystem the node mounts, the volumes of its pods among them, which their CSI driver
# mounts with ext4's defaults. The filesystem stays mounted and its files open.
set -eu
# Whether an ext4 mount at $1 can be written to without the option, which the kernel lists as nodioread_nolock. A pod's
# bind mounts show what their volume was just given.
exposed() {
  findmnt -rnt ext4 -O rw -o TARGET,OPTIONS | awk -v at="$1" '$1 == at { last = $2 } END { exit last == "" || last ~ /nodioread_nolock/ }'
}
lock() {
  findmnt -rnt ext4 -O rw -o TARGET | while read -r target; do
    tries=0
    while exposed "$target"; do
      if mount -o remount,dioread_lock "$target"; then
        echo "ext4-volumes: $target has dioread_lock"
      else
        # unmounted meanwhile, unless it is refused each time
        tries=$((tries + 1))
        [ $tries -lt 5 ] || exit 1
        sleep 1
      fi
    done
  done
}
# findmnt says each mount as the kernel makes it; the first line is for those already there
{ echo; exec findmnt -rnt ext4 --poll=mount -o TARGET; } | while read -r _; do lock; done
# findmnt ends only by failing
exit 1
