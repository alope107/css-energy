# Checks shared by the projects. Each project has its own tests too: css-physics `bash tools/smoke.sh 16`,
# js-minus-js `make test`, paint `make test` (see their CLAUDE.md).
.PHONY: help setup test-shared engine-check engine-costs cssgraph-check
# engine-check is the file engine/build/check.<config>.log, written only when it passes (shared/make/checks.mk): make re-runs
# it only when the probes, the shared harness or either browser changed since its last pass, or with RERUN=1.
include shared/make/checks.mk
EB := engine/build
# The browsers' part needs the npm packages (make setup); goals that launch no browser skip it, so they work before.
NOBROWSER := help setup test-shared
ENGINE := $(EB)/check.$(if $(filter-out $(NOBROWSER),$(MAKECMDGOALS)),$(subst $() ,-,$(foreach p,physics fontcpu,$(call id,$(EB)/$(p),$(p),engine/check.js $(wildcard shared/js/*.js)))),no-browser).log

help:
	@echo "make setup          the npm packages of css-physics, js-minus-js and paint (css-fps and engine/ use css-physics's), the Python ones"
	@echo "make test-shared    unit tests of shared/ (no browser, ~2 s)"
	@echo "make engine-check   the Chrome behaviours css-physics and js-minus-js depend on, both browser profiles (~20 s)"
	@echo "make engine-costs   re-measure the style-engine cost table against the docs (~2 min; no other browser jobs)"
	@echo "make cssgraph-check cssgraph's Python backend against Chrome on random programs (~5 s)"

# npm ci installs each project's locked packages (no browsers: the devcontainer image has them; don't `npx playwright
# install`, it deletes the image's other browsers). pip needs --break-system-packages for --user on Ubuntu (PEP 668).
setup:
	cd css-physics && npm ci --no-audit --no-fund
	cd js-minus-js && npm ci --no-audit --no-fund
	cd paint && npm ci --no-audit --no-fund
	pip install --user --break-system-packages -q -r js-minus-js/requirements.txt -r paint/requirements.txt

# all four run, whatever the first does (a failure in one hid the others); fails if any failed
test-shared:
	@rc=0; for c in 'node shared/test/test.js' 'python3 shared/test/test_py.py' 'python3 shared/test/test_checks.py' \
	    'python3 -m unittest discover -s shared/py/cssgraph/tests -t shared/py'; do \
	  echo "== $$c"; $$c || { rc=1; echo "FAILED: $$c"; }; done; exit $$rc

# cssgraph's evaluator models Chrome's numbers and cascade; this compares the two on random programs. Run it after a
# Chrome upgrade, with engine-check. In a worktree without css-physics/node_modules, set NODE_PATH to the main one's.
cssgraph-check:
	python3 shared/py/cssgraph/chrome/check.py

engine-check: $(ENGINE)
	$(call report,$<,1)
$(ENGINE): engine/check.js $(wildcard shared/js/*.js) $(RERUN_IF)
	@$(LOGGED) $@ -- node engine/check.js

engine-costs:
	node engine/costs.js
