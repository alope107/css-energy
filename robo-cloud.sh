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
# (a part's output: at most ~480 characters, or the run's log cuts it)
one() { awk -v s="$1" '/^\/[^ ]*\.x?html /{r[++n]=$5" "$6; m[n]=$3} END{print s": again "r[2]", new "r[3]" ["m[1]">"m[3]"]"}'; }
part_phys() {   # css-physics on issued frames (framecost.js): style+layout CPU per frame, main / a copy of main / new, by window of frames
  base; cd "$R/css-physics"; export SHELL_BIN=~/chrome/chrome-headless-shell-linux64/chrome-headless-shell
  for n in 16 32; do for s in tower rain; do
    SCENE=$s COUNTS=$n PLAIN=1 python3 src/build3d.py ~/new_${s}_$n.html > ~/b1.txt 2>&1 || { echo "FAIL build new $s $n"; tail -3 ~/b1.txt; }
    (cd ~/base/css-physics && SCENE=$s COUNTS=$n PLAIN=1 python3 src/build3d.py ~/main_${s}_$n.html) > ~/b2.txt 2>&1 || { echo "FAIL build main $s $n"; tail -3 ~/b2.txt; }
    cp ~/main_${s}_$n.html ~/mainb_${s}_$n.html
    node tools/framecost.js -r 3 -n 240 -w 0-60,60-120,120-240 ~/main_${s}_$n.html ~/mainb_${s}_$n.html ~/new_${s}_$n.html > ~/fc_${s}_$n.txt 2>&1 || echo "FAIL framecost $s $n: $(tail -1 ~/fc_${s}_$n.txt | cut -c1-200)"
  done; done; }
fc() { awk -v s="$1" '/^FAIL|rror/{print} /^frames /{w=$2 " " $3; k=0} / ratio /{for(q=1;q<=NF;q++) if($q=="ratio") r[k]=$(q+1); m[k]=$2; if(++k==3) print s" "w": again "r[1]" new "r[2]" ["m[0]">"m[2]"]"}'; }
part_phys16() { part_phys; for s in tower rain; do fc "$s 16" < ~/fc_${s}_16.txt; done; }
part_phys32() { for s in tower rain; do fc "$s 32" < ~/fc_${s}_32.txt; done; }
fpages() { [ -f ~/fnew.html ] && return; base; (make -C ~/base/css-fps page && make -C "$R/css-fps" page) > ~/mk.txt 2>&1 || { tail -5 ~/mk.txt; }
  cp ~/base/css-fps/out/cascade.html ~/fmain.html; cp "$R/css-fps/out/cascade.html" ~/fnew.html; }
f() { awk -v s="$1" '/\.html /{sub(/^[^ ]+ +/,""); gsub(/  +/," "); L[++n]=$0} END{split(L[1],a," "); split(L[2],b," "); split(L[3],c," "); print s": style "a[2]">"c[2]" "c[3]" (again "b[3]") main "c[6]" ("b[6]") elems "a[6]">"c[8]}' | cut -c1-150; }
sab() { local n=$1; shift; env FRAMES=20 ROUNDS=9 "$@" node tools/stepab.js ${n#* } ~/fmain.html ~/fmain.html ~/fnew.html > ~/sab.txt 2>&1; f "$n" < ~/sab.txt; }
part_fps1() { fpages; cd "$R/css-fps"; for s in walk look two corner; do sab $s A=1; done; }
part_fps2() { fpages; cd "$R/css-fps"; for s in gun hold move idle; do sab $s A=1; done; }
part_fps3() { fpages; cd "$R/css-fps"; sab "min walk" Q=min; sab "20Hz walk" HZ=20; sab "20Hz two" HZ=20; }
part_fps4() { fpages; cd "$R/css-fps"; for q in "min 4" "hi 1"; do set -- $q
  node ../shared/js/ab.js -r 9 -p pergame "Q=$1 CPU=$2 node experiments/lowend.js {}" ~/fmain.html ~/fmain.html ~/fnew.html > ~/ab.txt 2>&1; one "pergame $1 CPU/$2" < ~/ab.txt; done; }
part_lid() { fpages; cd "$R/css-fps"; for k in 1 2 3 4; do node tools/lid.js out/cascade.html > ~/lid.txt 2>&1; echo "lid.js: exit $?; $(tail -1 ~/lid.txt | cut -c1-90)"; done; }
part_flash() { fpages; cd "$R/css-fps"; for p in ~/fmain.html ~/fnew.html; do node tools/flash.js $p > ~/fl.txt 2>&1; echo "flash.js $(basename $p): exit $?"; tail -4 ~/fl.txt | cut -c1-260; done; }
part_real() {   # the checks on frames again in real time, one after another, with nothing beside them
  fpages; cd "$R"; for c in "make -C css-fps smoke" "make -C css-fps show-check"; do PUMP=0 RERUN=1 $c > ~/rt.txt 2>&1; echo "PUMP=0 $c: exit $?"; grep -E '^(FAIL|PASS [0-9]+/)' ~/rt.txt | cut -c1-380; done
  (cd css-physics && PUMP=0 RERUN=1 bash tools/smoke.sh 16) > ~/rt.txt 2>&1; echo "PUMP=0 css-physics smoke.sh 16: exit $?"; grep -E '^(FAIL|PASS [0-9]+/)' ~/rt.txt | tr '\n' ' ' | cut -c1-700; echo; }
jbuild() { [ -d "$R/js-minus-js/build/ab" ] && return; base; cd "$R/js-minus-js"
  (make page && make -C ~/base/js-minus-js page) > ~/mk1.txt 2>&1 || tail -3 ~/mk1.txt
  mkdir -p build/ab; for p in fizzbuzz primes; do python3 compiler/mkimage.py --ram tests/suite/$p.js build/ab/$p.json && python3 ~/base/js-minus-js/machine/gen_css.py build/ab/$p.json build/ab/$p-base.html && python3 machine/gen_css.py build/ab/$p.json build/ab/$p-new.html; done > ~/mk2.txt 2>&1 || tail -3 ~/mk2.txt; }
part_jmj1() { jbuild; cd "$R/js-minus-js"; node exp/csscpu/runab.js ~/base/js-minus-js/build/js_in_css.xhtml build/js_in_css.xhtml ~/base/js-minus-js/build/js_in_css.xhtml -n 14 > ~/ab1.txt 2>&1
  grep -oE 'WRONG[^)]*|tasks [0-9]+ |ratio: tasks [0-9.]+ \([0-9.-]+\)|compile: CPU [0-9]+ ms [0-9.]+ \([0-9.-]+\)|then run: CPU [0-9]+ ms [0-9.]+ \([0-9.-]+\)' ~/ab1.txt | sed 's/ratio: tasks/Run to HALT, CPU:/; s/^tasks/=/' | tr '\n' ' ' | sed 's/ = / | /g'; echo; }
part_jmj2() { jbuild; cd "$R/js-minus-js"; for p in fizzbuzz primes; do echo "$p:"; node exp/csscpu/runab.js build/ab/$p-base.html build/ab/$p-new.html build/ab/$p-base.html -n 6 | tail -8 | cut -c1-190; done; }
part_check() {   # everything, for real
  cd "$R"; local t=$SECONDS; RERUN=1 make check > ~/check.txt 2>&1; echo "RERUN=1 make check: exit $?, $((SECONDS - t)) s"
  sed -n '/^== summary/,$p' ~/check.txt | grep -E '^(FAIL|PASS [0-9]+/)' | cut -c1-200; grep -E '^FAIL' ~/check.txt | sort -u | head -4 | cut -c1-160; }
part_checktimes() { sed -n '/^== summary/,$p' ~/check.txt | grep -E '^PASS .*: ' | sed 's/^PASS //; s/ s$//' | tr '\n' ',' | cut -c1-900; }
t1() { local o rc; o=$(timeout 400 node tools/$* 2>&1); rc=$?; echo "$*: exit $rc, $(echo "$o" | grep -c '^PASS ') PASS lines; $(echo "$o" | tail -1 | cut -c1-110)"; echo "$o" | grep '^FAIL' | sed 's/^/  /' | cut -c1-190 | head -6; }
part_tools() {   # css-fps's tools that need real time, one after another
  cd "$R/css-fps"; make page out/rooms.html playtest editor > ~/mkt.txt 2>&1 || tail -5 ~/mkt.txt
  t1 lid.js out/cascade.html; t1 winmask.js out/cascade.html; t1 winmask.js out/rooms.html; t1 ghost.js out/cascade.html; t1 carry.js out/cascade.html
  t1 facecull.js out/rooms.html; t1 playtest.js out/playtest.html; t1 editor.js out/editor.html; }
part_jnet() {   # js-minus-js: the network programs, the editor under input, the CPU's design on every program
  cd "$R/js-minus-js"; for c in l5-net l5-input c2; do local t=$SECONDS; RERUN=1 make $c > ~/jn.txt 2>&1; echo "make $c: exit $?, $((SECONDS - t)) s"; grep -E '^(FAIL|PASS [0-9]+/)' ~/jn.txt | cut -c1-240 | head -12; done; }
part_jscan() {   # js-minus-js's editor page before the zoom fix (3e004f8) against this tree's: old / new / old again
  jbuild; cd "$R"; git fetch -q --depth 1 https://github.com/alope107/css-energy.git 8a426d6112bb9c8cdd1663fbda7acac306deaa11
  git worktree add -q --detach ~/zold FETCH_HEAD && ln -s "$R/js-minus-js/node_modules" ~/zold/js-minus-js/node_modules && make -C ~/zold/js-minus-js page > ~/mk3.txt 2>&1 || tail -3 ~/mk3.txt
  cd js-minus-js; for k in 1 2; do node exp/csscpu/runab.js ~/zold/js-minus-js/build/js_in_css.xhtml build/js_in_css.xhtml ~/zold/js-minus-js/build/js_in_css.xhtml -n 12 > ~/ab3.txt 2>&1
  grep -oE 'WRONG[^)]*|tasks [0-9]+ |ratio: tasks [0-9.]+ \([0-9.-]+\)|compile: CPU [0-9]+ ms [0-9.]+ \([0-9.-]+\)|then run: CPU [0-9]+ ms [0-9.]+ \([0-9.-]+\)' ~/ab3.txt | sed 's/ratio: tasks/Run to HALT, CPU:/; s/^tasks/=/' | tr '\n' ' ' | sed 's/ = / | /g'; echo; done; }
part_checkboth() {   # make check of this tree, then main's, on one VM: what the suite takes
  base; for w in new main; do [ $w = new ] && cd "$R" || cd ~/base; local t=$SECONDS; RERUN=1 make check > ~/check_$w.txt 2>&1; echo "$w: RERUN=1 make check: exit $?, $((SECONDS - t)) s"
    sed -n '/^== summary/,$p' ~/check_$w.txt | grep -E '^(FAIL|PASS [0-9]+/)' | cut -c1-200; grep -E '^FAIL' ~/check_$w.txt | sort -u | head -4 | cut -c1-160; done; grep -m1 'model name' /proc/cpuinfo; }
part_jfull() {   # js-minus-js: every program in the editor, the network programs, the CPU's design on every program, the fuzzers
  cd "$R/js-minus-js"; for c in l5 l5-net c2-all fuzz; do local t=$SECONDS; RERUN=1 make $c > ~/jn.txt 2>&1; echo "make $c: exit $?, $((SECONDS - t)) s"; grep -E '^(FAIL|PASS [0-9]+/)' ~/jn.txt | cut -c1-200 | head -8; done; }
part_load() {   # cold loads of the assembled sites, main / main again / new, in turns (deploy/loadtime.js)
  base; cd "$R"; mkdir -p ~/s-main ~/s-new
  for p in css-fps css-physics js-minus-js; do
    (cd ~/base && bash deploy/assemble.sh $p ~/s-main/$p) > ~/as.txt 2>&1 || { echo "FAIL assemble main $p"; tail -2 ~/as.txt | cut -c1-200; }
    bash deploy/assemble.sh $p ~/s-new/$p > ~/as.txt 2>&1 || { echo "FAIL assemble new $p"; tail -2 ~/as.txt | cut -c1-200; }
  done
  lt() { node deploy/loadtime.js -r 6 -n $2 -p $3 ~/s-main/$1 ~/s-main/$1 ~/s-new/$1 > ~/lt.txt 2>&1 || tail -2 ~/lt.txt | cut -c1-200
    echo "$1 $2:"; sed -E 's#(: )/[^ ]*/s-#\1#; s/  +/ /g' ~/lt.txt | grep -E '^ *(0:|2:|1/0|2/0)' | cut -c1-150; }
  lt css-fps 4g /; lt css-fps slow4g /; lt css-physics 4g /; lt js-minus-js 4g /js_in_css.xhtml; }
short() { grep -hE '^(PASS|FAIL) song|^FAIL' "$@" | sed -E 's/^(PASS|FAIL) song: before the click: ([a-z ,]*) \(display ([a-z]*)\), credit "[^"]*"; after it: /\1 \2 \3: /; s/playing from ([0-9.]*) s in \(want [0-9.]*\), /\1 /; s/ after it \(within 400 ms or 20 frames\), the song/;/; s/ ms off the animations \(.*\), /; /' | cut -c1-150; }
part_song() {   # css-fps's show check: its song line, 3 at once, 5 rounds, then 4 beside other checks
  cd "$R/css-fps"; make show page > ~/mk.txt 2>&1 || tail -3 ~/mk.txt; local r i
  for r in 1 2 3 4 5; do for i in 1 2 3; do node tools/show.js out/show.html > ~/song-$r$i.txt 2>&1 & done; wait; done
  echo "alone, 3 at once: $(cat ~/song-??.txt | grep -c '^PASS song') of 15 pass"; short ~/song-??.txt | grep -v '^PASS' | sort | uniq -c | head -8; short ~/song-1?.txt | grep '^PASS' | head -2; }
part_song2() {   # the same beside the other checks on frames, as make check runs them
  cd "$R"; local r; for r in 1 2 3; do (cd css-fps && for k in 1 2 3 4; do node tools/show.js out/show.html > ~/songb-$r$k.txt 2>&1; done) & (cd css-physics && RERUN=1 bash tools/smoke.sh 16 > ~/sb.txt 2>&1) & (cd css-fps && RERUN=1 make smoke > ~/sf.txt 2>&1) & wait; done
  echo "beside two smokes: $(cat ~/songb-??.txt | grep -c '^PASS song') of 12 pass"; short ~/songb-??.txt | grep -v '^PASS' | head -8; short ~/songb-1?.txt | grep '^PASS' | head -2; }
for p in "$@"; do t=$SECONDS; (part_$p) > ~/part-$p.txt 2>&1; echo "part $p: $((SECONDS - t)) s, $(wc -c < ~/part-$p.txt) characters, load $(cut -d' ' -f1 /proc/loadavg)"; done
