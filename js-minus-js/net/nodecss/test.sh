#!/bin/bash
# test.sh — L5 against node.css: the page (gen_css.py NODECSS=1) typed like a user, each network program run with its
# fetches answered by the CSS in an unmodified headless Chrome (net/nodecss/run.sh). The programs: tests/suite/net_*
# (the gateway's, same output) and net/nodecss/tests/* (the routes the server computes, and forward.js: an https GET to
# httpbin.org, so it needs the internet). One page at a time: the log is
# one key space (README.md). Prints ui_seq.js's lines (PASS/FAIL per program); its exit status (1: one failed). Runs what `make nodecss` built (make
# l5-nodecss runs both). STOPTEST=1 (make l5-nodecss-stop, ~6 min, needs the internet) runs instead a fetch stopped
# partway, twice, each followed by another: the slot bug (README How it works) gave the second the first's answer.
set -e
cd "$(dirname "$0")/../.."
# a copy of what `make nodecss` built, rebuilt for a free port: build/nodecss itself (built for 9471) may be serving
# a hand test, whose files and log a rebuild or a truncation would change under it
B=build/nodecss-test
rm -rf $B && cp -R build/nodecss $B && rm -f $B/log.css $B/l5.out
# the expected consoles: Node's output (tests/suite) or the hand-written one (net/nodecss/tests), on the console grid
mkdir -p $B/exp
args=$(python3 - <<'EOF'
import glob, os
src = open('tests/suite_ui.py').read().split('maxsteps =')[0]            # (only its grid(): the rest lists the suite)
g = {'__file__': os.path.abspath('tests/suite_ui.py')}; exec(compile(src, 'suite_ui.py', 'exec'), g)
out = []
def exp(js):
    e = 'build/nodecss-test/exp/' + os.path.basename(js)[:-3] + '.grid'
    open(e, 'w').write(g['grid'](open(js[:-3] + '.out').read()) + '\n'); return e
if os.environ.get('STOPTEST') == '1':     # stopped partway while its GET waits, then while it reads, each time a fetch after
    t = 'net/nodecss/tests-stop/'
    for ms in (25000, 45000): out += [t + 'stopped.js', f'STOP:{ms}', t + 'after.js', exp(t + 'after.js')]
else:
    for js in sorted(glob.glob('tests/suite/net_*.js')) + sorted(glob.glob('net/nodecss/tests/*.js')): out += [js, exp(js)]
open('build/nodecss-test/exp/fizzbuzz.grid', 'w').write(g['grid'](open('tests/suite/fizzbuzz.out').read()) + '\n')
print(' '.join(out))
EOF
)
: > $B/log.css                  # (Chrome truncates it too, but only once it has started)
P=$(python3 -c 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])')
PORT=$P python3 net/nodecss/build.py $B tests/net > /dev/null      # (the reader, in other origins, writes to this port)
NOSANDBOX=${NOSANDBOX-1} setsid $B/run.sh $P > $B/chrome.out 2>&1 &
SRV=$!
trap 'kill -- -$SRV 2>/dev/null || kill $SRV 2>/dev/null || true' EXIT
for i in $(seq 50); do grep -q -- '--live:1' $B/log.css 2>/dev/null && break; sleep 0.2; done
echo "node.css on port $P: $(grep -c . $B/log.css) log lines at start"
RUNMS=${RUNMS:-900000} PAGEURL=http://127.0.0.1:$P/devtools/js_in_css.svg EXP1=$B/exp/fizzbuzz.grid node machine/ui_seq.js $B/js_in_css.xhtml $args | tee $B/l5.out
rc=${PIPESTATUS[0]}     # (ui_seq.js's exit status is the verdict, 2 if it crashed; the log's size prints either way)
echo "log: $(wc -c < $B/log.css) bytes, $(grep -c GetMimeType $B/log.css) lines written"
exit $rc
