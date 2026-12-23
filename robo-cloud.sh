#!/bin/bash
# robo-cloud.sh PART…: the integrated runs of robo-review on Claude Code Cloud (throwaway: only on ci/robo-review-runs, never merged).
# Each part writes ~/part-<name>.txt (under 1900 characters); the end is the line PARTS DONE in ~/report.txt.
exec > ~/report.txt 2>&1
trap 'echo "PARTS DONE"' EXIT
MAIN=3a44827ed7799ca10d295a13dcf71d32682e2918
V=153.0.8010.12
R=$(cd "$(dirname "$0")" && pwd); cd "$R" || exit 1
echo "vm: $(nproc) CPUs; $(git log -1 --format=%s | cut -c1-90)"
for p in css-physics js-minus-js paint; do
  (cd $p && PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1 npm ci --no-audit --no-fund) > ~/npm.txt 2>&1 || { echo "FAIL npm ci $p"; tail -5 ~/npm.txt; exit 1; }
  [ ! -f $p/requirements.txt ] || pip install --user --break-system-packages -q -r $p/requirements.txt > ~/pip.txt 2>&1 || { echo "FAIL pip $p"; tail -5 ~/pip.txt; exit 1; }
done
get() { curl -sfo ~/$1.zip https://storage.googleapis.com/chrome-for-testing-public/$V/linux64/$1-linux64.zip &&
  python3 -m zipfile -e ~/$1.zip ~/chrome && chmod -R +x ~/chrome/$1-linux64; }
get chrome-headless-shell || echo "no headless shell"
get chrome && export CHROME=~/chrome/chrome-linux64/chrome || { echo "FAIL chrome"; exit 1; }
echo "browser: $("$CHROME" --version); setup $SECONDS s"

base() {   # main in ~/base, with this tree's node_modules
  [ -d ~/base ] && return
  git fetch -q --depth 1 https://github.com/alope107/css-energy.git $MAIN && git worktree add -q --detach ~/base FETCH_HEAD || { echo "FAIL base"; exit 1; }
  for p in css-physics js-minus-js paint; do ln -s "$R/$p/node_modules" ~/base/$p/node_modules; done
}
row() { awk -v s="$1" '/\.x?html/{r[++n]=$5" "$6; m[n]=$3} END{print s": again "r[2]", new "r[3]" ["m[1]" -> "m[3]" ms]"}'; }

part_phys() {   # css-physics: style+layout ms per frame, main / main again / new
  base; cd "$R/css-physics"
  for n in 16 32; do for s in tower rain; do
    SCENE=$s COUNTS=$n PLAIN=1 python3 src/build3d.py ~/new_${s}_$n.html > ~/b1.txt 2>&1 || { echo "FAIL build new $s $n"; tail -3 ~/b1.txt; }
    (cd ~/base/css-physics && SCENE=$s COUNTS=$n PLAIN=1 python3 src/build3d.py ~/main_${s}_$n.html) > ~/b2.txt 2>&1 || { echo "FAIL build main $s $n"; tail -3 ~/b2.txt; }
  done; done
  ls -d ~/main_* ~/new_* | tr '\n' ' ' | cut -c1-300; echo
  for c in "tower_16 1300 1500" "tower_16 3200 2000" "rain_16 1300 1500" "tower_32 3500 1500" "rain_32 1300 1500"; do set -- $c
    node ../shared/js/ab.js -r 6 -p all "node tools/tr.js {} $2 $3" ~/main_$1.html ~/main_$1.html ~/new_$1.html > ~/ab.txt 2>&1
    row "$1 at $2" < ~/ab.txt; done
}
fpages() { [ -f ~/fnew.html ] && return; base; (make -C ~/base/css-fps page && make -C "$R/css-fps" page) > ~/mk.txt 2>&1 || { tail -5 ~/mk.txt; }
  cp ~/base/css-fps/out/cascade.html ~/fmain.html; cp "$R/css-fps/out/cascade.html" ~/fnew.html; }
f() { awk -v s="$1" '/\.html /{sub(/^[^ ]+ +/,""); gsub(/  +/," "); L[++n]=$0} END{print s " main: " L[1]; print s " again: " L[2]; print s " new: " L[3]}' | cut -c1-150; }
part_fps1() { fpages; cd "$R/css-fps"; for s in walk look two corner; do FRAMES=20 ROUNDS=9 node tools/stepab.js $s ~/fmain.html ~/fmain.html ~/fnew.html | f $s; done; }
part_fps2() { fpages; cd "$R/css-fps"; for s in gun hold move idle; do FRAMES=20 ROUNDS=9 node tools/stepab.js $s ~/fmain.html ~/fmain.html ~/fnew.html | f $s; done; }
part_fps3() { fpages; cd "$R/css-fps"; Q=min FRAMES=20 ROUNDS=9 node tools/stepab.js walk ~/fmain.html ~/fmain.html ~/fnew.html | f "min walk"
  Q=min CPU=4 ROUNDS=5 node experiments/lowend.js ~/fmain.html ~/fmain.html ~/fnew.html | cut -c1-190
  Q=hi CPU=1 ROUNDS=5 node experiments/lowend.js ~/fmain.html ~/fmain.html ~/fnew.html | cut -c1-190; }
part_flash() { fpages; cd "$R/css-fps"; for p in ~/fmain.html ~/fnew.html; do node tools/flash.js $p > ~/fl.txt 2>&1; echo "flash.js $(basename $p): exit $?"; tail -4 ~/fl.txt | cut -c1-260; done; }
part_real() {   # the checks on frames again in real time, one after another, with nothing beside them
  fpages; cd "$R"; for c in "make -C css-fps smoke" "make -C css-fps show-check"; do PUMP=0 RERUN=1 $c > ~/rt.txt 2>&1; echo "PUMP=0 $c: exit $?"; grep -E '^(FAIL|PASS [0-9]+/)' ~/rt.txt | cut -c1-380; done
  (cd css-physics && PUMP=0 RERUN=1 bash tools/smoke.sh 16) > ~/rt.txt 2>&1; echo "PUMP=0 css-physics smoke.sh 16: exit $?"; grep -E '^(FAIL|PASS [0-9]+/)' ~/rt.txt | tr '\n' ' ' | cut -c1-700; echo; }
jbuild() { [ -d "$R/js-minus-js/build/ab" ] && return; base; cd "$R/js-minus-js"
  (make page && make -C ~/base/js-minus-js page) > ~/mk1.txt 2>&1 || tail -3 ~/mk1.txt
  mkdir -p build/ab; for p in fizzbuzz primes; do python3 compiler/mkimage.py --ram tests/suite/$p.js build/ab/$p.json && python3 ~/base/js-minus-js/machine/gen_css.py build/ab/$p.json build/ab/$p-base.html && python3 machine/gen_css.py build/ab/$p.json build/ab/$p-new.html; done > ~/mk2.txt 2>&1 || tail -3 ~/mk2.txt; }
part_jmj1() { jbuild; cd "$R/js-minus-js"; node exp/csscpu/runab.js ~/base/js-minus-js/build/js_in_css.xhtml build/js_in_css.xhtml ~/base/js-minus-js/build/js_in_css.xhtml -n 10 | tail -14 | cut -c1-200; }
part_jmj2() { jbuild; cd "$R/js-minus-js"; for p in fizzbuzz primes; do echo "$p:"; node exp/csscpu/runab.js build/ab/$p-base.html build/ab/$p-new.html build/ab/$p-base.html -n 6 | tail -8 | cut -c1-190; done; }
part_check() {   # everything, for real
  cd "$R"; local t=$SECONDS; RERUN=1 make check > ~/check.txt 2>&1; echo "RERUN=1 make check: exit $?, $((SECONDS - t)) s"
  awk '/^(PASS|FAIL) [0-9a-zA-Z_.-]+\/|^(PASS|FAIL) (engine-check|[0-9])|^FAIL/' ~/check.txt | tail -45 | cut -c1-110; }
t1() { local o rc; o=$(timeout 400 node tools/$* 2>&1); rc=$?; echo "$*: exit $rc, $(echo "$o" | grep -c '^PASS ') PASS lines; $(echo "$o" | tail -1 | cut -c1-110)"; echo "$o" | grep '^FAIL' | sed 's/^/  /' | cut -c1-190 | head -6; }
part_tools() {   # css-fps's tools that need real time, one after another
  cd "$R/css-fps"; make page out/rooms.html playtest editor > ~/mkt.txt 2>&1 || tail -5 ~/mkt.txt
  t1 lid.js out/cascade.html; t1 winmask.js out/cascade.html; t1 winmask.js out/rooms.html; t1 ghost.js out/cascade.html; t1 carry.js out/cascade.html
  t1 facecull.js out/rooms.html; t1 playtest.js out/playtest.html; t1 editor.js out/editor.html; }
part_jnet() {   # js-minus-js: the network programs, the editor under input, the CPU's design on every program
  cd "$R/js-minus-js"; for c in l5-net l5-input c2; do local t=$SECONDS; RERUN=1 make $c > ~/jn.txt 2>&1; echo "make $c: exit $?, $((SECONDS - t)) s"; grep -E '^(FAIL|PASS [0-9]+/)' ~/jn.txt | cut -c1-240 | head -12; done; }
for p in "$@"; do t=$SECONDS; (part_$p) > ~/part-$p.txt 2>&1; echo "part $p: $((SECONDS - t)) s, $(wc -c < ~/part-$p.txt) characters, load $(cut -d' ' -f1 /proc/loadavg)"; done
