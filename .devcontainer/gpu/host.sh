#!/bin/bash
# host.sh: on the machine docker runs on, before the GPU container is built and at each of its starts (devcontainer.json's
# initializeCommand). Docker refuses to start a container whose device is missing, with an error that names neither the
# cause nor the way out: this stops first and says both. Then it writes the groups that own the devices to devices/gids,
# for devices/install.sh: a device keeps its group's number in the container, and the numbers differ from host to host.
cd "$(dirname "$0")" || exit 1
shopt -s nullglob
DEV=${DEV:-/dev}                                   # (../../shared/test/test_devcontainer.py's own folder)
nodes=("$DEV"/dri/*)
no=0
[ ${#nodes[@]} -gt 0 ] || { no=1; echo "gpu/host.sh: no $DEV/dri on $(hostname): no GPU driver there (Docker Desktop on a Mac or Windows has none)"; }
[ -e "$DEV/kvm" ] || { no=1; echo "gpu/host.sh: no $DEV/kvm on $(hostname): turn virtualization on in its firmware (Intel VT-x, AMD-V), then: sudo modprobe kvm_intel (or kvm_amd)"; }
[ $no = 0 ] || { echo "gpu/host.sh: delete that --device line from .devcontainer/gpu/devcontainer.json to go without it, or open the default container"; exit 1; }
for f in "${nodes[@]}" "$DEV/kvm"; do [ -d "$f" ] || stat -L -c '%g %G' "$f"; done | sort -un > devices/gids
echo "gpu/host.sh: the devices' groups: $(tr '\n' ' ' < devices/gids)"
