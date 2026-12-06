#!/bin/bash
# android.sh (harness only): twin.html / grip.html on the Android emulator (shared/android), real kernel touches.
# usage: bash android.sh [twin|grip]   (the emulator up, CDP on :9222, the worktree served on :8790)
set -e
H=$(cd "$(dirname "$0")" && pwd); CDP="node /workspaces/css-energy/shared/android/cdp.js"; F="python3 $H/fingers.py"
PAGE=${1:-twin}
rm -f ${TMPDIR:-/tmp}/fingers-state.json
$CDP navigate "http://127.0.0.1:8790/css-fps/experiments/resize-look/$PAGE.html" >/dev/null
sleep 8
INST='(() => { window.L = []; window.t0 = performance.now(); window.fr = 0; (function f() { fr++; requestAnimationFrame(f); })();
  new MutationObserver(rs => { for (const r of rs) L.push(["W", Math.round(performance.now() - t0), r.target.getAttribute("style")]); }).observe(document.getElementById("g"), {attributes: true, attributeFilter: ["style"]});
  for (const t of ["pointerdown", "pointerup", "pointercancel"]) document.addEventListener(t, e => L.push([t, Math.round(performance.now() - t0), e.pointerId, e.target.id || e.target.nodeName, Math.round(e.clientX), Math.round(e.clientY)]), {passive: true});
  return innerWidth + "x" + innerHeight + " dpr " + devicePixelRatio; })()'
echo "page: $($CDP eval "$INST" $PAGE)"
READ='(() => { const s = getComputedStyle(document.getElementById("v")), r = n => Math.round(parseFloat(s.getPropertyValue("--" + n))), p = document.getElementById("pad");
  const w = L.filter(x => x[0] === "W"), o = L.filter(x => x[0] !== "W").map(x => x.join(" "));
  const out = `L ${r("Lx")},${r("Ly")}  R ${r("Rx")},${r("Ry")}  writes ${w.length} frames ${fr}` + (p ? `  pad ${p.value}` : "") + (o.length ? "  | " + o.join(" ; ") : "");
  L.length = 0; fr = 0; return out; })()'
step() { echo "== $1"; $F "$2"; sleep 3; echo "   $($CDP eval "$READ" $PAGE)"; }
if [ "$PAGE" = twin ]; then
  step "calibrate: tap the range at screen 120,700" "d 1 120 700; w 120; u 1"
fi
step "R lands at 540,500, moves +4,0 per frame for 20 frames (40 css px right)" "d 0 540 500; m 0 4 0 20"
step "R moves 0,+4 for 20 frames (40 css px down)" "m 0 0 4 20"
if [ "$PAGE" = twin ]; then
  step "L lands on the range at 110,900, moves 0,-6 for 15 frames" "d 1 110 900; m 1 0 -6 15"
  step "both move 15 frames: R -4,0  L +6,0" "m 0 -4 0 15 m 1 6 0 15"
  step "R lifts; L moves 0,-6 for 15 frames (the range again?)" "u 0; w 100; m 1 0 -6 15"
  step "R lands again at 600,300; moves 0,-4 for 10 frames; L moves +6,0 for 10" "d 0 600 300; m 0 0 -4 10; m 1 6 0 10"
  step "L lifts; R moves -4,0 for 10 frames (session over: R still read?)" "u 1; w 100; m 0 -4 0 10"
  step "R lifts" "u 0"
else
  step "R lifts" "u 0"
fi
