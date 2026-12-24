#!/bin/bash
# tools/smoke.sh [count] : build a PLAIN page per scene into out/ and run the regression checks; exit 1 if any fails.
# Run from css-physics/. MS = ms of physics time per scene (default 12000). In Chromium the checks run on frames the harness
# issues (../shared/js/pump.js): four at once, whatever else the machine does, the same registers every time. PUMP=0 runs
# them in real time, one at a time (~1.5-2 min at 16 bodies; nothing beside it), as in Firefox or WebKit (~2-2.5 min: their
# one step per frame makes physics time slower than wall time).
#   smoke.js       physics sanity per scene (penetration, overlap, speed, and that the solver runs: something moves), no
#                  body asleep in mid-air as loaded, and on the rain scene what's drawn follows each body's pose
#                  (rotation, shadow, face colours: posecheck.js's test); stops once every body has slept for 1 s
#   statcheck.py   static: every scene declares every body's start state; boolean gates only on 0/1 flags
#   floatcheck.js  no body starts (or stays) asleep in mid-air after switching to each scene
#   grabtest.js    holding one body doesn't move any other (frozen states: every held/other pair, independent of load)
#   hitcheck.js    a sleeping body takes a hit as an awake one does (set states, one step at a time)
#   overlaycheck.js the grab overlay (ring, pin, tether) follows the drag
#   hintcheck.js   the drag hint: shows 3 s after the load, goes for good once a body is dragged
#   touchcheck.js  touch dragging on a phone-sized touch screen: grab, follow, drop on release (Chromium only)
#   simcheck.js    the simulation of the page without a browser (invariants.js --sim) steps as Chrome does (Chromium only)
#   xcheck.js      BROWSER=firefox|webkit|safari: every value on every level against Chromium's, on a state that
#                  browser reached
# BROWSER=firefox|webkit|safari runs them in that browser (safari: the Mac host's, ../shared/js/safari.js); NOIF=1 on
# copies with if( renamed iff( (a browser without if(): Firefox, Safari before 27.x). BROWSER=lab: on every device of the device lab
# (../shared/js/lab.js), without the checks that need a mouse (float, overlay, hint, touch).
# The builds and checks are make targets (Makefile): a check runs only when its page, its harness or the browser
# changed since it last passed here, and says "up to date" otherwise. RERUN=1 runs them all.
make -k -s -j4 pages N=${1:-16}
exec make -k -s -O -j"$(make -s jobs)" smoke N=${1:-16}
