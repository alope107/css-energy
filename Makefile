# Checks shared by the projects. Each project has its own tests too (see their CLAUDE.md); `make check` runs them all.
.PHONY: help setup test-shared check check-quick engine-check engine-costs cssgraph-check
# engine-check is the file engine/build/check.<config>.log, written only when it passes (shared/make/checks.mk): make re-runs
# it only when the probes, the shared harness they load or either browser changed since its last pass, or with RERUN=1.
include shared/make/checks.mk
EB := engine/build
# The browsers' part needs the npm packages (make setup); goals that launch no browser skip it, so they work before.
NOBROWSER := help setup test-shared check-quick deploy-check
NOBROWSER += branches
NOBROWSER += lab lab-check gpu
ENGINE := $(EB)/check.$(if $(filter-out $(NOBROWSER),$(MAKECMDGOALS)),$(subst $() ,-,$(foreach p,physics fontcpu,$(call id,$(EB)/$(p),$(p),engine/check.js))),no-browser).log

help:
	@echo "make setup          the npm packages of css-physics, js-minus-js and paint (css-fps and engine/ use css-physics's), the Python ones"
	@echo "make test-shared    unit tests of shared/ (no browser, ~12 s)"
	@echo "make check          every project's checks (below): the ones without a browser at once, then the ones on issued frames at once, then the rest in turn (less when up to date)"
	@echo "make check-quick    the ones without a browser: test-shared, js-minus-js make test, css-physics statcheck and make test, css-fps's build (~15 s)"
	@echo "make engine-check   the Chrome behaviours css-physics and js-minus-js depend on, both browser profiles (~20 s)"
	@echo "make engine-costs   re-measure the style-engine cost table against the docs (~2 min; no other browser jobs)"
	@echo "make cssgraph-check cssgraph's Python backend against Chrome on random programs (~5 s)"
	@echo "make deploy-check   does a push deploy what it changed: deploy/plan.sh's cases, and each site built from its deploy/inputs alone (~1 min; part of make check)"
	@echo "make branches       every local branch against main: merged?, conflicts, worktree, its checks, memory notes (~2 s)"
	@echo "make lab            the device lab: open its URL on a phone (AT=<the Mac's name on the network>), a Mac, … then BROWSER=lab runs the tools there"
	@echo "make lab-check      the lab itself, with Chromium, Firefox and WebKit as devices (~35 s)"
	@echo "make gpu            what Chrome draws with here, and the flags that get it a real GPU (~30 s; a container with one: .devcontainer/README.md)"

# npm ci installs each project's locked packages (no browsers: the devcontainer image has them; don't `npx playwright
# install`, it deletes the image's other browsers). pip needs --break-system-packages for --user on Ubuntu (PEP 668).
setup:
	cd css-physics && npm ci --no-audit --no-fund
	cd js-minus-js && npm ci --no-audit --no-fund
	cd paint && npm ci --no-audit --no-fund
	pip install --user --break-system-packages -q -r js-minus-js/requirements.txt -r paint/requirements.txt

# What a change in shared/ (or anything the projects share) must pass. checkall.py runs the commands before a `--` at
# once and those after the last one in turn, whatever the rest did, and ends with one PASS/FAIL line each and the summary. Each check keeps its make-skip (`up to
# date`); `make check RERUN=1` runs them all (sub-makes get RERUN from MAKEFLAGS). The commands call plain `make`, not
# $(MAKE), so `make -n check` lists them without running any. (css-fps/pages: the build, first, or its checks would build the
# same page at once, and the later copy would be newer than the other's log.) Three groups: the ones without a browser; the ones whose
# pages run on frames the harness issues, or whose verdict can't depend on load (shared/README.md#parallel-runs); and the
# rest one at a time. Without the headless shell (macOS) or with PUMP=0 the second group's are in real time: they run in
# turn too, and then nothing else should run beside them.
SUB := make --no-print-directory -C
SHARED_TESTS := shared/test.js='node shared/test/test.js' shared/test_py.py='python3 shared/test/test_py.py' \
  shared/test_checks.py='python3 shared/test/test_checks.py' shared/test_servers.js='node shared/test/test_servers.js' \
  shared/test_offload.py='python3 shared/test/test_offload.py' \
  shared/cssgraph='python3 -m unittest discover -s shared/py/cssgraph/tests -t shared/py'
SHARED_TESTS += shared/test_cssdiff.py='python3 shared/test/test_cssdiff.py'
SHARED_TESTS += shared/test_lab.js='node shared/test/test_lab.js'
SHARED_TESTS += shared/test_devcontainer.py='python3 shared/test/test_devcontainer.py' shared/test_android.py='python3 shared/test/test_android.py'
QUICK := $(SHARED_TESTS) js-minus-js/test='$(SUB) js-minus-js test' css-physics/statcheck='$(SUB) css-physics -j3 statcheck N=16' \
  css-physics/test='$(SUB) css-physics test' css-fps/pages='$(SUB) css-fps -j2 page show'
ONFRAMES := css-physics/smoke='cd css-physics && bash tools/smoke.sh 16' css-physics/invariants='$(SUB) css-physics invariants' css-physics/talk='$(SUB) css-physics talk-check' \
  css-fps/smoke='$(SUB) css-fps smoke' css-fps/show='$(SUB) css-fps show-check' css-fps/touch='$(SUB) css-fps touch-check' css-fps/sim='$(SUB) css-fps sim-check' css-fps/invariants='$(SUB) css-fps invariants' \
  engine-check='make --no-print-directory engine-check' shared/test_pump.js='node shared/test/test_pump.js'
BROWSER := js-minus-js/l3='$(SUB) js-minus-js l3' js-minus-js/l5-smoke='$(SUB) js-minus-js l5-smoke' paint/test='$(SUB) paint test'
# (a `--` after the second group: it runs at once)
AND_THEN = $(shell node -e "require('./shared/js/pump.js').available() && console.log('--')")
CHECKALL := python3 shared/make/checkall.py
# what a push deploys (deploy/README.md): the plan's cases, in check-quick too; and every site built from the files deploy/inputs lists, in
# check only (it builds css-physics's and css-fps's pages)
DEPLOY := deploy/plan='python3 deploy/check.py plan' deploy/inputs='python3 deploy/check.py inputs'

test-shared:
	@$(CHECKALL) $(SHARED_TESTS) --
check-quick:
	@$(CHECKALL) $(QUICK) deploy/plan='python3 deploy/check.py plan' --
check:
	@$(CHECKALL) $(QUICK) $(DEPLOY) -- $(ONFRAMES) $(AND_THEN) $(BROWSER)
.PHONY: deploy-check
deploy-check:
	@$(CHECKALL) $(DEPLOY) --

# cssgraph's evaluator models Chrome's numbers and cascade; this compares the two on random programs. Run it after a
# Chrome upgrade, with engine-check. In a worktree without css-physics/node_modules, set NODE_PATH to the main one's.
cssgraph-check:
	python3 shared/py/cssgraph/chrome/check.py

engine-check: $(ENGINE)
	$(call report,$<,1)
$(ENGINE): $$(call deps,engine/check.js) $(RERUN_IF)
	@$(LOGGED) $@ -- node engine/check.js

engine-costs:
	node engine/costs.js

# The branch board (shared/py/branches.py): each local branch against main (merged, conflicts), its worktree and the
# checks make recorded there, origin, and what the memory notes claim; also build/branches.html (generated, ignored).
# Read-only; BRANCHES_ARGS=--fetch fetches origin first.
.PHONY: branches
branches:
	@python3 shared/py/branches.py --html build/branches.html $(BRANCHES_ARGS)

# The device lab (shared/js/labserver.js, shared/README.md#device-lab): one URL; any browser that opens it, a phone's too, is a device for
# BROWSER=lab. AT=<this computer's name on the network>: the phone's URL and its QR code; PORT, HOST, NEW=1 (a new token). lab-check: the
# lab with real browsers as devices, after changing shared/js/lab*.js (its protocol alone is in test-shared).
.PHONY: lab lab-check
lab:
	@node shared/js/labserver.js
lab-check:
	@node shared/test/lab_browsers.js
# (fails only where a device is there and Chrome can't use it)
gpu:
	@node engine/gpu.js
