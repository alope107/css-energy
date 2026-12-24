#!/bin/bash
# install.sh: what the GPU container has on top of the default one's Dockerfile, as a local dev container Feature
# (../devcontainer.json names this folder), so that the Dockerfile stays one file. Runs as root while the image is built.
set -e
cd "$(dirname "$0")"
# Mesa's Vulkan drivers (the image has its GL and EGL ones only); vulkaninfo and eglinfo say what the drivers find
apt-get update
apt-get install -y --no-install-recommends mesa-vulkan-drivers vulkan-tools mesa-utils
rm -rf /var/lib/apt/lists/*
# the groups that own the devices on the host (../host.sh), under the same numbers here, and the user in them; not root's
while read -r gid name; do
  [ "$gid" != 0 ] || continue
  getent group "$gid" > /dev/null || groupadd -g "$gid" "$name" || groupadd -g "$gid" "host-$name"
  usermod -aG "$(getent group "$gid" | cut -d: -f1)" "$_REMOTE_USER"
done < gids
# a new volume takes the owner of the folder it is mounted over: without one it would be root's
for d in src android chrome-for-testing pw166 webkits; do install -d -o "$_REMOTE_USER" -g "$_REMOTE_USER" "$_REMOTE_USER_HOME/$d"; done
