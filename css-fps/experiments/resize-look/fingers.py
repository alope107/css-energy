#!/usr/bin/env python3
"""fingers.py (harness only): scripted multi-finger touches on the Android emulator's virtio touchscreen, through
shared/android/touch.py's kernel-event writer, so they take Android's real input path.

usage: fingers.py 'STEP; STEP; ...'   (screen px, 720x1280; one frame = 16 ms)
  d K X Y       finger K (slot 0-9) down at X,Y
  m K DX DY N   finger K moves by DX,DY per frame for N frames (moves of several fingers in one step: 'm 0 5 0 10 m 1 0 -5 10'
                moves them in the same frames)
  u K           finger K up
  w MS          wait (no events)
Finger positions persist between runs in /tmp/.../fingers.json, so a scenario can be split into chunks with readings
in between (the kernel device keeps its slots).
"""
import json, os, subprocess, sys, tempfile
sys.path.insert(0, '/workspaces/css-energy/shared/android')
import touch as T  # ev, sx, sy, script, ADB

STATE = os.path.join(os.environ.get('TMPDIR', '/tmp'), 'fingers-state.json')
EV_ABS, EV_SYN = T.EV_ABS, T.EV_SYN
FRAME = 16


def run(spec):
    pos = json.load(open(STATE)) if os.path.exists(STATE) else {}
    frames = []
    for step in [s.split() for s in spec.split(';') if s.strip()]:
        op = step[0]
        if op == 'd':
            k, x, y = int(step[1]), float(step[2]), float(step[3]); pos[str(k)] = [x, y]
            frames.append((T.ev(EV_ABS, T.ABS_MT_SLOT, k) + T.ev(EV_ABS, T.ABS_MT_TRACKING_ID, 100 + k) + T.ev(EV_ABS, T.ABS_MT_TOOL_TYPE, 0)
                           + T.ev(EV_ABS, T.ABS_MT_TOUCH_MAJOR, 5) + T.ev(EV_ABS, T.ABS_MT_PRESSURE, 512)
                           + T.ev(EV_ABS, T.ABS_MT_POSITION_X, T.sx(x)) + T.ev(EV_ABS, T.ABS_MT_POSITION_Y, T.sy(y)) + T.ev(EV_SYN, 0, 0), FRAME))
        elif op == 'u':
            k = int(step[1]); pos.pop(str(k), None)
            frames.append((T.ev(EV_ABS, T.ABS_MT_SLOT, k) + T.ev(EV_ABS, T.ABS_MT_TRACKING_ID, -1) + T.ev(EV_SYN, 0, 0), FRAME))
        elif op == 'm':
            ms = [step[i:i + 5] for i in range(0, len(step), 5)]
            n = int(ms[0][4])
            for _ in range(n):
                b = b''
                for m in ms:
                    k, dx, dy = int(m[1]), float(m[2]), float(m[3])
                    pos[str(k)][0] += dx; pos[str(k)][1] += dy
                    b += T.ev(EV_ABS, T.ABS_MT_SLOT, k) + T.ev(EV_ABS, T.ABS_MT_POSITION_X, T.sx(pos[str(k)][0])) + T.ev(EV_ABS, T.ABS_MT_POSITION_Y, T.sy(pos[str(k)][1]))
                frames.append((b + T.ev(EV_SYN, 0, 0), FRAME))
        elif op == 'w':
            frames.append((b'', float(step[1])))
    json.dump(pos, open(STATE, 'w'))
    s = T.script(frames, 6)
    with tempfile.NamedTemporaryFile('w', suffix='.sh', delete=False) as t:
        t.write(s)
    try:
        subprocess.run([T.ADB, 'push', '-q', t.name, '/data/local/tmp/fingers.sh'], check=True)
        subprocess.run([T.ADB, 'shell', 'sh /data/local/tmp/fingers.sh'], check=True)
    finally:
        os.unlink(t.name)


if __name__ == '__main__':
    run(sys.argv[1])
