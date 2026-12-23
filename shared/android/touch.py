#!/usr/bin/env python3
"""Kernel-level touch gestures for the emulator's virtio multitouch screen.

Writes struct input_event records straight into /dev/input/eventN (the virtio_input_multi_touch_1 device), so
the events take the same path as a real finger: evdev -> EventHub -> InputReader -> InputDispatcher -> app.
(`adb shell input swipe` instead injects MotionEvents at the InputDispatcher, and under TCG it manages only a
few samples per gesture because `input` is a Java process.)

A mksh script is generated on the host, pushed, and run in one guest shell: `print -n -u3` writes the binary
records (no process spawn per event) and `read -t` on a FIFO paces the frames.

usage (screen pixels, 720x1280 AVD):
  touch.py swipe X1 Y1 X2 Y2 DURATION_MS [--hold-ms N] [--frame-ms 16] [--release-hold-ms N]
  touch.py tap X Y [--hold-ms 50]
  touch.py press X Y HOLD_MS          (finger down, wait, up — for :active)
  touch.py rest X1 Y1 X2 Y2 PUSH_MS HOLD_MS [--jitter-px J] [--second X1 Y1 X2 Y2]
                                      (down, push to X2 Y2 over PUSH_MS, rest there HOLD_MS, a move each frame
                                       wobbling +-J screen px (0: no moves while resting); --second: a second
                                       finger, slot 1, doing the same at the same time)
  touch.py play 'MS EVENT; MS EVENT; …'
                                      (each finger on its own: EVENT is `down K X Y`, `move K X Y` or `up K`, K the
                                       finger, 0-9; MS from the start; events at one time go in one report. The guest's
                                       clock paces it: late events follow at once, in order)
--hold-ms: stay still after touching down before moving; --release-hold-ms: stay still at the end before lifting
(0 => lift while moving, i.e. a fling).
"""
import argparse, os, struct, subprocess, sys, tempfile, time

ADB = os.environ.get('ADB', os.path.join(os.environ.get('ANDROID_ROOT', os.path.expanduser('~/android')), 'sdk/platform-tools/adb'))
W, H = int(os.environ.get('SCREEN_W', 720)), int(os.environ.get('SCREEN_H', 1280))
EV_SYN, EV_ABS = 0, 3
ABS_MT_SLOT, ABS_MT_TOUCH_MAJOR, ABS_MT_POSITION_X, ABS_MT_POSITION_Y = 0x2f, 0x30, 0x35, 0x36
ABS_MT_TOOL_TYPE, ABS_MT_TRACKING_ID, ABS_MT_PRESSURE = 0x37, 0x39, 0x3a


def ev(t, c, v):
    return struct.pack('<qqHHi', 0, 0, t, c, v)  # timeval is ignored on write; kernel stamps it


def esc(b):
    return ''.join('\\0%03o' % x for x in b)


def sx(x): return round(x * 32767 / (W - 1))
def sy(y): return round(y * 32767 / (H - 1))


def frames_swipe(x1, y1, x2, y2, dur, frame, hold, rhold):
    f = []  # list of (bytes, delay_ms_after)
    down = (ev(EV_ABS, ABS_MT_SLOT, 0) + ev(EV_ABS, ABS_MT_TRACKING_ID, 1) + ev(EV_ABS, ABS_MT_TOOL_TYPE, 0)
            + ev(EV_ABS, ABS_MT_TOUCH_MAJOR, 5) + ev(EV_ABS, ABS_MT_PRESSURE, 512)
            + ev(EV_ABS, ABS_MT_POSITION_X, sx(x1)) + ev(EV_ABS, ABS_MT_POSITION_Y, sy(y1)) + ev(EV_SYN, 0, 0))
    f.append((down, hold if hold else frame))
    n = max(1, round(dur / frame)) if dur else 0
    for i in range(1, n + 1):
        x, y = x1 + (x2 - x1) * i / n, y1 + (y2 - y1) * i / n
        f.append((ev(EV_ABS, ABS_MT_POSITION_X, sx(x)) + ev(EV_ABS, ABS_MT_POSITION_Y, sy(y)) + ev(EV_SYN, 0, 0),
                  frame if i < n else rhold))
    f.append((ev(EV_ABS, ABS_MT_TRACKING_ID, -1) + ev(EV_SYN, 0, 0), 0))
    return f


def frames_rest(fingers, push, hold, frame, jitter):
    """fingers: [(x1, y1, x2, y2)], one per slot: down together, pushed together, rest together, lifted together"""
    def pos(k, x, y):
        return ev(EV_ABS, ABS_MT_SLOT, k) + ev(EV_ABS, ABS_MT_POSITION_X, sx(x)) + ev(EV_ABS, ABS_MT_POSITION_Y, sy(y))
    down = b''.join(ev(EV_ABS, ABS_MT_SLOT, k) + ev(EV_ABS, ABS_MT_TRACKING_ID, k + 1) + ev(EV_ABS, ABS_MT_TOOL_TYPE, 0)
                    + ev(EV_ABS, ABS_MT_TOUCH_MAJOR, 5) + ev(EV_ABS, ABS_MT_PRESSURE, 512)
                    + ev(EV_ABS, ABS_MT_POSITION_X, sx(x1)) + ev(EV_ABS, ABS_MT_POSITION_Y, sy(y1))
                    for k, (x1, y1, x2, y2) in enumerate(fingers)) + ev(EV_SYN, 0, 0)
    f = [(down, frame)]
    n = max(1, round(push / frame))
    for i in range(1, n + 1):
        f.append((b''.join(pos(k, x1 + (x2 - x1) * i / n, y1 + (y2 - y1) * i / n) for k, (x1, y1, x2, y2) in enumerate(fingers))
                  + ev(EV_SYN, 0, 0), frame))
    m = round(hold / frame)
    for i in range(m):
        if jitter:
            w = jitter * (1 if i % 2 else -1)
            f.append((b''.join(pos(k, x2 + w, y2 - w) for k, (x1, y1, x2, y2) in enumerate(fingers)) + ev(EV_SYN, 0, 0), frame))
        else:
            f.append((b'', frame))
    up = b''.join(ev(EV_ABS, ABS_MT_SLOT, k) + ev(EV_ABS, ABS_MT_TRACKING_ID, -1) for k in range(len(fingers))) + ev(EV_SYN, 0, 0)
    f.append((up, 0))
    return f


def frames_play(text):
    """'MS down K X Y; MS move K X Y; MS up K; …' -> [(records, ms from the start)], one report per time"""
    # (a contact's id is its finger's own, 6000 to each: a finger held from one call to the next must not share its id with
    # another one landing now. Android then takes the two for one pointer, and cancels it)
    at, n = {}, int(time.time() * 10) % 5000
    for part in filter(str.strip, text.split(';')):
        t, what, k, *xy = part.split()
        k, b = int(k), at.setdefault(float(t), [])
        b.append(ev(EV_ABS, ABS_MT_SLOT, k))
        if what == 'up':
            b.append(ev(EV_ABS, ABS_MT_TRACKING_ID, -1)); continue
        if what == 'down':
            n += 1
            b.append(ev(EV_ABS, ABS_MT_TRACKING_ID, 1 + 6000 * k + n % 6000) + ev(EV_ABS, ABS_MT_TOOL_TYPE, 0) + ev(EV_ABS, ABS_MT_TOUCH_MAJOR, 5) + ev(EV_ABS, ABS_MT_PRESSURE, 512))
        b.append(ev(EV_ABS, ABS_MT_POSITION_X, sx(float(xy[0]))) + ev(EV_ABS, ABS_MT_POSITION_Y, sy(float(xy[1]))))
    return [(b''.join(at[t]) + ev(EV_SYN, 0, 0), t) for t in sorted(at)]


def script_at(frames):
    """play: each report at its time from the start, by the guest's clock (EPOCHREALTIME: no process per event)"""
    lines = ['dev=$(getevent -pl 2>/dev/null | grep -B1 \'"virtio_input_multi_touch_1"\' | head -1 | sed "s/.*: //")',
             'f=/data/local/tmp/touch_tick; [ -p $f ] || mkfifo $f; exec 4<>$f; exec 3>$dev',
             'now() { typeset s=${EPOCHREALTIME%.*} u=${EPOCHREALTIME#*.}; N=$(( (s % 100000) * 1000 + 1$u / 1000 - 1000 )); }',
             'now; T0=$N',
             'at() { now; typeset d=$(( T0 + $1 - N )); if (( d > 1 )); then typeset ms=00$(( d % 1000 )); read -t $(( d / 1000 )).${ms: -3} -u4 _; fi; }']
    for data, t in frames:
        lines.append('at %d; print -n -u3 "%s"' % (round(t), esc(data)))
    lines.append('now; echo "played in $((N - T0)) ms"; exec 3>&-')
    return '\n'.join(lines) + '\n'


def script(frames, overhead_ms):
    lines = ['dev=$(getevent -pl 2>/dev/null | grep -B1 \'"virtio_input_multi_touch_1"\' | head -1 | sed "s/.*: //")',
             'f=/data/local/tmp/touch_tick; [ -p $f ] || mkfifo $f; exec 4<>$f; exec 3>$dev']
    for data, delay in frames:
        if data:
            lines.append('print -n -u3 "%s"' % esc(data))
        d = max(0, delay - overhead_ms)
        if d:
            lines.append('read -t %.3f -u4 _' % (d / 1000))
    lines.append('exec 3>&-')
    return '\n'.join(lines) + '\n'


def main():
    p = argparse.ArgumentParser()
    p.add_argument('cmd', choices=['swipe', 'tap', 'press', 'rest', 'play'])
    p.add_argument('nums', nargs='+')
    p.add_argument('--hold-ms', type=float, default=0)
    p.add_argument('--release-hold-ms', type=float, default=0)
    p.add_argument('--frame-ms', type=float, default=16)
    p.add_argument('--overhead-ms', type=float, default=float(os.environ.get('TOUCH_OVERHEAD_MS', 6)))
    p.add_argument('--print', action='store_true', help='print the guest script instead of running it')
    p.add_argument('--jitter-px', type=float, default=0)
    p.add_argument('--second', type=float, nargs=4)
    a = p.parse_args()
    if a.cmd == 'play':
        return run(script_at(frames_play(' '.join(a.nums))), a.print)
    a.nums = [float(v) for v in a.nums]
    if a.cmd == 'swipe':
        x1, y1, x2, y2, dur = a.nums
        fr = frames_swipe(x1, y1, x2, y2, dur, a.frame_ms, a.hold_ms, a.release_hold_ms)
    elif a.cmd == 'tap':
        x, y = a.nums[:2]
        fr = frames_swipe(x, y, x, y, 0, a.frame_ms, a.hold_ms or 50, 0)
    elif a.cmd == 'rest':
        x1, y1, x2, y2, push, hold = a.nums
        fr = frames_rest([(x1, y1, x2, y2)] + ([tuple(a.second)] if a.second else []), push, hold, a.frame_ms, a.jitter_px)
    else:
        x, y, hold = a.nums
        fr = frames_swipe(x, y, x, y, 0, a.frame_ms, hold, 0)
    run(script(fr, a.overhead_ms), a.print)


def run(s, show):
    if show:
        sys.stdout.write(s); return
    with tempfile.NamedTemporaryFile('w', suffix='.sh', delete=False) as t:
        t.write(s)
    try:
        subprocess.run([ADB, 'push', '-q', t.name, '/data/local/tmp/touch.sh'], check=True)
        subprocess.run([ADB, 'shell', 'sh /data/local/tmp/touch.sh'], check=True)
    finally:
        os.unlink(t.name)


if __name__ == '__main__':
    main()
