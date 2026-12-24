# shared/android/

A real Chromium for Android in the devcontainer, for checking touch behaviour on Android's own input path. The
container has no `/dev/kvm`, so the emulator runs under software emulation (TCG): it boots in about 5 minutes, pages
render slowly, and only touch *semantics* are worth reading from it, not timing or feel.

```bash
bash shared/android/setup.sh             # once: about 3.7 GB of official downloads, 12 GB unpacked, in ~/android
(cd css-fps && python3 experiments/touch/sticks-page.py)     # the page: css-fps's touch controls without the game
SERVE_DIR=$PWD bash shared/android/start.sh http://127.0.0.1:8790/css-fps/out/sticks.html
node css-fps/experiments/touch/sticks-android.js             # touches and readings, below (page.js)
bash shared/android/pause.sh             # between uses: no CPU, its 3-4 GB of memory stay taken; `pause.sh resume`
bash shared/android/stop.sh              # stops the emulator, the page server and adb
```

`start.sh` takes about 9 minutes from a cold boot: the device appears after about 70 s, `boot_completed` comes after 5
minutes, and Chromium's devtools socket a few minutes after that. The first start of a new AVD takes 30 minutes (18 to
`boot_completed`, then installing Chromium), and the guest stays busy for a few minutes more: wait before testing
gestures. After a later start too, a minute or two: a page has stalled for 35 s there and then got every touch at
once. It serves `SERVE_DIR` on 127.0.0.1:8790 (`adb reverse`), opens the URL and forwards CDP to localhost:9222.

## Faster starts

**None of these has run yet** (2026-12-23: another session's emulator was up all evening). `shared/test/test_android.py` checks
the flags and guest commands with stand-ins for adb and the emulator, and the emulator's own help has every flag.

- **KVM.** In the GPU container (`.devcontainer/README.md`) `start.sh` sees `/dev/kvm` and uses the hardware CPU, the real
  GPU if `/dev/dri` opens, and a phone's own timeouts. Expect a boot in about a minute, and frame rates worth reading. `KVM=`
  forces software. The image's own Chrome may work then: `CHROME_PKG=com.android.chrome`.
- **A paused emulator.** `pause.sh` stops the guest (the emulator's `avd pause`), then its process. Better than stopping for
  anyone who comes back to it, or another session. Stopping the process alone (`kill -STOP`) makes the guest's clock jump.
- **A saved state.** `WARM=1 start.sh` boots cold once and saves its end state; the next `WARM=1` start loads that
  instead of booting. If it works under software emulation it replaces the 9 minutes by reading 4 GB. In October a load failed with
  "Device 'cache' does not have the requested snapshot". That names only the first drive QEMU asks, and none of the drives holds a
  snapshot today: it was probably never saved. So this asks the emulator for its list after saving. Loading resets the
  guest's data to the saved moment. If it fails: `rm -r ~/android/avd/x64.avd/snapshots`.
- **Not written:** `ro.hw_timeout_multiplier=20` in the guest's `/data/local.prop` (this image's init reads it) would spare a cold
  boot the framework's restart, some 30 s of the 9 minutes. An Automated Test Device image (`aosp_atd`) starts fewer services.

## What runs

- The SDK emulator 37.3.4 with the x86_64 Android 17 (API 37.0) Google APIs image: 8 vCPUs, 4 GB, 720×1280 at
  320 dpi, so a 360-wide CSS viewport at DPR 2.
- Chromium 158.0.8111.0, the official `AndroidDesktop_x64` snapshot r1721456 (`org.chromium.chrome`). It's the
  only x86_64 Android build among the snapshots. It's the "desktop Android" flavour, with the toolbar at the bottom,
  but its UA says Mobile and `(pointer: coarse)` matches. The image's own Chrome 145 crashes its renderers under TCG.

## What it took (`start.sh` does all of it)

- `ANDROID_I_WANT_MY_TCG=yes` lets the emulator run with `-accel off`. `-qemu -accel tcg,thread=multi` gives each
  vCPU its own host thread.
- `ro.hw_timeout_multiplier=20`, set as root before restarting the framework. Without it, system_server's watchdog
  kills it every 60 s.
- `-feature -ModemSimulator`, and the radio and bluetooth HALs stopped (they spin). GMS and the other heavy Google
  apps are disabled (`debloat.sh`; this persists in userdata).
- Kernel `clocksource=tsc`. The default HPET put 100–250 ms of latency on every input event.
- `long_press_timeout` is set to 2000 ms, so that slow input delivery doesn't turn drags into long presses.

## Touch

`touch.py` writes kernel input events to the virtio touchscreen at about 60 Hz, so a gesture takes the real path:
evdev → InputReader → InputDispatcher → Chrome's gesture detector. Use it, not `adb shell input swipe`, which manages
only 3–12 moves per gesture here. Screen pixels are 720×1280; the drivers calibrate them to the page with a tap (from
y = 1120 down it's Chrome's toolbar).

What it is good for, and what synthetic CDP touch on desktop (`css-physics/tools/touchcheck.js`) can't show:

- **Show-press:** `:active` and `:hover` appear on a finger held still, and `:active` clears when the finger starts
  to scroll.
- **Android's gesture timings and Chrome's Android input path,** which is a different port from the desktop's.

What it isn't good for:

- **Distances:** input is delivered late and sometimes in batches, so drags come out shorter than the finger moved.
- **Some drags never start:** when the browser is busy, the first move can arrive hundreds of ms late, and Chrome
  never starts a scroll. Short horizontal drags (120 screen px in 500 ms) missed 2 times in 5 on a plain scroller
  page and 5 in 8 on the handles page; a 1 s vertical drag after a 300 ms rest never missed on the plain page (6 of
  6). More main-thread work seems to mean more misses, so a miss here doesn't say a phone would miss.
- **Event order on fast flicks:** a fast flick can come out as `pointerup` instead of `pointercancel`.
- **Frame rate:** the full css-physics engine renders at about 1 frame per second. Test the mechanism on a small
  page such as the ones `css-fps/experiments/touch/sticks-page.py` and css-physics's `fingers-page.py` make (10–50 fps once the guest is calm).

`cdp.js` is a small CDP client: `list`, `eval '<expr>' [url substring]`, `navigate <url>`.
