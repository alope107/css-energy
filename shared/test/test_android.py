#!/usr/bin/env python3
"""shared/android's start.sh and pause.sh, with stand-ins for adb and the emulator that write down what they're asked: which flags
and guest commands each way of starting uses. (Whether Android then boots is for a real run: README.md there.)"""
import os, subprocess, sys, tempfile, time
HERE = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'android'))
fails, n = [], 0


def case(name, ok, note=''):
    global n
    n += 1
    print(f"{'PASS' if ok else 'FAIL'} {name}{': ' + note if note else ''}")
    if not ok: fails.append(name)


T = tempfile.mkdtemp(prefix='droid-')
SDK = f'{T}/root/sdk'


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w') as f: f.write(text)
    os.chmod(path, 0o755)


# the guest: a property is what was last set; it has booted, with Chromium installed and its devtools socket open
write(f'{SDK}/platform-tools/adb', r'''#!/bin/bash
echo "adb $*" >> "$SAID"
case "$*" in
  *"getprop ro.hw_timeout_multiplier"*) if grep -q "setprop ro.hw" "$SAID" || [ -n "$TUNED" ]; then echo 20; fi;;
  *"getprop sys.boot_completed"*) echo 1;;
  *"pm path"*) echo package:/x;;
  "emu avd snapshot list") [ -n "$KEEPS" ] && echo " --     warm   4G";;
  "emu avd "*) echo OK;;
esac
exit 0
''')
write(f'{SDK}/emulator/emulator', '#!/bin/bash\necho "emulator $*" >> "$SAID"\nexec -a "$ANDROID_HOME/emulator/qemu/x" /bin/sleep 60\n')
write(f'{T}/bin/sleep', '#!/bin/bash\n')          # (the scripts' own waits)


def run(script, *args, **env):
    said = f'{T}/said'
    open(said, 'w').close()
    e = {**os.environ, 'ANDROID_ROOT': f'{T}/root', 'SAID': said, 'SERVE': '0', 'CDP_PORT': '9', 'PATH': f"{T}/bin:{os.environ['PATH']}", 'KVM': '', 'WARM': '', 'TUNED': '', 'KEEPS': '1', **env}
    r = subprocess.run(['bash', f'{HERE}/{script}', *args], env=e, capture_output=True, text=True, timeout=60)
    lines = open(said).read().split('\n')      # (the emulator starts beside the script: its line can come after adb's first)
    return r.stdout, [l for l in lines if l.startswith('adb')], next((l for l in lines if l.startswith('emulator')), '')


def pids(): return subprocess.run(['pgrep', '-f', f'^{SDK}/emulator/qemu/'], capture_output=True, text=True).stdout.split()
def stop():
    for p in pids(): subprocess.run(['kill', '-9', p])
    while pids(): time.sleep(0.02)
def state(): return open(f'/proc/{pids()[0]}/stat').read().rsplit(')', 1)[1].split()[0]
def stopped(want):       # (a signal takes effect when its process next gets the CPU)
    for _ in range(1000):
        if (state() == 'T') == want: return True
        time.sleep(0.02)
    return False


HEAD, TAIL = 'emulator -avd x64 -no-window -no-audio -no-boot-anim ', ' -qemu -accel tcg,thread=multi -append 8250.nr_uarts=1 clocksource=tsc '
try:
    out, said, emu = run('start.sh')
    tuned = [i for i, l in enumerate(said) if 'setprop ro.hw_timeout_multiplier 20' in l or l == 'adb shell stop; start' or 'long_press_timeout 2000' in l]
    case('cold', emu.startswith(HEAD + '-accel off -gpu swiftshader_indirect -feature -ModemSimulator -no-snapshot' + TAIL) and len(tuned) == 3 and 'CDP at' in out and not any('snapshot' in l for l in said),
         'software CPU, the framework restarted with longer timeouts, long presses later')
    out, _, emu = run('start.sh')
    case('one at a time', 'already running' in out and not emu)
    out, said, _ = run('pause.sh')
    was = stopped(True)
    out2, said2, _ = run('pause.sh', 'resume')
    case('pause', was and 'adb emu avd pause' in said and stopped(False) and 'adb emu avd resume' in said2, out.strip().split('\n')[-1])
    stop()
    out, _, _ = run('pause.sh')
    case('pause without one', 'no emulator is running' in out)

    out, said, emu = run('start.sh', KVM='1')
    case('kvm', emu.startswith(HEAD + '-accel on -gpu ') and '-qemu' not in emu and not any('setprop ro.hw' in l or 'stop; start' in l for l in said) and any('settings delete secure long_press_timeout' in l for l in said),
         "the hardware CPU, a phone's own timeouts and long press")
    stop()

    out, said, emu = run('start.sh', WARM='1')
    case('warm, first', '-no-snapshot-load -no-snapshot-save' + TAIL in emu and 'adb emu avd snapshot save warm' in said and 'saved for the next' in out, 'a cold boot, saved at its end')
    stop()
    out, _, _ = run('start.sh', WARM='1', KEEPS='')
    case('warm, not kept', 'NOT saved' in out, "the emulator's list of snapshots decides, not its OK")
    stop()
    os.makedirs(f'{T}/root/avd/x64.avd/snapshots/warm')
    out, said, emu = run('start.sh', WARM='1', TUNED='1')
    case('warm, then', '-snapshot warm -force-snapshot-load -no-snapshot-save' + TAIL in emu and not any('settings' in l or 'snapshot save' in l for l in said) and any('am start' in l for l in said),
         'from the saved state: no tuning, only the page')
finally:
    stop()
    subprocess.run(['rm', '-rf', T])

print(f'FAIL {len(fails)} of {n}: ' + ', '.join(fails) if fails else f'PASS {n}/{n}')
sys.exit(1 if fails else 0)
