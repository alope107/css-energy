# The dev containers

| | Config | Adds |
|---|---|---|
| **css-energy** | `devcontainer.json`, `Dockerfile` | the default: no GPU, no KVM (Chrome draws with SwiftShader, the Android emulator interprets) |
| **css-energy GPU+KVM** | `gpu/devcontainer.json` | the host's `/dev/dri` and `/dev/kvm`, Mesa's Vulkan drivers, volumes for the big downloads, port 8771 for phones (`make lab`) |

The second one isn't the default because docker refuses to start a container when a device is missing (a Mac, a VM). It
builds the default's `Dockerfile` and adds a local Feature (`gpu/devices/`), so an upgrade of the image is one edit.

## Opening the GPU one

1. In VS Code: **Dev Containers: Reopen in Container** (from a container: **Switch Container**), then *css-energy GPU+KVM*.
   It is a second container: the default one is stopped, not deleted, and keeps its files. Going back is the same command.
   `gpu/host.sh` runs first, on the host, and says what's missing if a device is.
2. On the host, in the repo's folder: `bash .devcontainer/gpu/copy-home.sh`. It copies `~/src`, `~/android`,
   `~/chrome-for-testing`, `~/pw166` and `~/webkits` (71 GB on 2026-12-23) from the default container into the volumes.
   Without it they start empty.
3. In the container: `make gpu` (`engine/gpu.js`): which renderer Chrome gets, by which flags, and whether KVM opens.

Claude's login, memory and history are shared: the GPU container mounts the default one's volume by its name. The name is
a hash of the repo's path on the mini PC; on another machine it is a new, empty volume.

**Not tested on hardware** (2026-12-23: written in the default container, which has neither docker nor the devices).
Tested: what the devcontainer CLI 0.93 makes of the config, against a stand-in for docker (the build, the groups' file, the
`docker run` line), `shared/test/test_devcontainer.py`, and `engine/gpu.js` with software drivers.

## What a rebuild deletes

**Rebuild Container** on the default one deletes everything outside `/workspaces` and `~/.claude`:

| Lost | Getting it back |
|---|---|
| `~/src` (55 GB: Chromium and other sources, builds) | hours; `copy-home.sh` before the rebuild keeps it |
| `~/android` (11 GB: SDK, emulator, the tuned device) | `shared/android/install.sh`, about an hour with the first boots |
| `~/chrome-for-testing`, `~/pw166`, `~/webkits` (5 GB: other Chrome, Firefox and WebKit builds) | downloads |
| `/ms-playwright/{firefox-1555,webkit-2370,ffmpeg-1013}`, `~/.local` (Python packages), `~/.cache`, `~/.npm` | downloads, on demand |
| `/tmp`: every session's scratchpad | gone |

To keep the first three rows across rebuilds of the default container too: `copy-home.sh`, then add the GPU config's
`css-energy-…` mounts to the default `devcontainer.json`.
