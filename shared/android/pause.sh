#!/bin/bash
# Pause the emulator between uses, instead of stopping it and paying for another boot (9 min without KVM):
#   pause.sh            the guest stands still, then its process too: no CPU, its 3-4 GB of memory stay taken
#   pause.sh resume     both go on
# The guest first (the emulator console's `avd pause`, its clock stops with it): stopping only the process makes the guest's
# clock jump when it goes on, and Android's watchdogs see every thread as hung for that long.
. "$(dirname "${BASH_SOURCE[0]}")/env.sh"
pid=$(pgrep -o -f "$QEMU_PAT") || { echo "no emulator is running (start.sh)"; exit 1; }
say() { local out; out=$(timeout 60 "$ADB" emu avd "$1" 2>&1 | tr -d '\r'); case $out in *OK*) ;; *) echo "the emulator didn't $1: $out"; return 1;; esac; }
if [ "${1:-}" = resume ]; then kill -CONT "$pid" && say resume && echo "running again (pid $pid)"
else say pause && kill -STOP "$pid" && echo "paused (pid $pid): pause.sh resume"; fi
