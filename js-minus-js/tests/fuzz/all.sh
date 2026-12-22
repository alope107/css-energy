#!/bin/sh
# all.sh [--quick] [seed] — the differential runs without a browser (make fuzz; --quick: make fuzz-quick, part of make
# test): each part is a fuzz.py run (its own PASS/FAIL lines and summary), then one line per part and the summary
# (`PASS 6/6`; exit 1 if a part failed). The full run is every level on many programs; --quick is L1 alone on the first
# of them (the same seed), so a pass of the full run covers it. Another seed (SEED=2 make fuzz RERUN=1) explores other
# programs; the default is reproducible. --quick ignores SEED.
q=; [ "$1" = --quick ] && { q=1; shift; }
s=${1:-${SEED:-1}}; cd "$(dirname "$0")/../.." || exit 2
n=0; k=0; bad=; res=
part() {
  name=$1; shift; n=$((n + 1))
  python3 tests/fuzz/fuzz.py "$@"; rc=$?
  if [ $rc = 0 ]; then res="$res
PASS $name"; else k=$((k + 1)); bad="$bad${bad:+, }$name"; res="$res
FAIL $name: exit $rc"; fi
}
if [ -n "$q" ]; then
  part fmt fmt                                  # the suite in every layout, L1 + the page text
  part gen gen -n 500                           # generated programs, L1 (+ the page text when they fit)
  part edge edge -n 350                         # odd arguments, changing types, calls with side effects, timers
  part mut mut -n 1000                          # one-token edits: rejects agree with Node
else
  part fmt fmt --l2                             # the suite in every layout, L1 + the page text + L2
  part gen gen -n 3000 -s "$s"                  # generated programs, L1 (+ the page text when they fit)
  part gen-l2-c1 gen -n 400 -s "$((s + 1000))" --l2 --c1     # fewer, through the DSL and the CSS CPU's model too
  part edge edge -n 2100 -s "$s" --gc             # edges.py's, also with a collection at every allocation
  part edge-l2-c1 edge -n 350 -s "$((s + 1000))" --l2 --c1
  part mut mut -n 3000 -s "$s" --l2             # one-token edits: rejects agree with Node, and the DSL with cc_ref
fi
printf '%s\n' "$res" | sed 1d
[ $k = 0 ] && echo "PASS $n/$n" || { echo "FAIL $k of $n: $bad"; exit 1; }
