# The builds and checks of tools/smoke.sh, which runs `make -k smoke N=<count>` (its header lists the checks).
# A check is the file out/smoke_<N>.<gen>_…<check>.<browser>.<config>.log, written only when it passes
# (../shared/make/checks.mk): make re-runs it only when its page or its harness changed since its last pass, or with
# RERUN=1. <gen> and <config> are hashes of the Python, browser and environment variables the generator and the
# checks run with (out/gen.<gen>.id, out/<browser>.<config>.id), so each configuration has its own pages and passes.
# BROWSER=firefox|webkit: that browser (Playwright's), and xcheck.js against Chromium; BROWSER=safari: the real
# Safari on the Mac host (../shared/js/safari.js). BROWSER=lab: every device of the device lab (../shared/js/lab.js, `make lab` at the
# repo root), the checks that need no mouse: the scenes, grabtest, hitcheck, xcheck. NOIF=1: the checks run on copies of the pages with if( renamed
# iff(, as a browser without if() sees them (Firefox; Safari before 27.x).
include ../shared/make/checks.mk
.PHONY: help pages smoke statcheck test invariants invariants-quick talk talk-check
help:
	@echo "python3 src/build3d.py out/<name>.html   build the page (16 bodies; links <name>-N.html for 8-32)"
	@echo "bash tools/smoke.sh 16                   the smoke checks (= make -k -j4 smoke N=16; on issued frames, so beside anything)"
	@echo "make statcheck N=16                      the static checks of the smoke pages (always run by smoke)"
	@echo "make test                                the solver's stages ported to cssgraph, in Python (no browser)"
	@echo "bash tools/same-output.sh DIR            both 3D generators' output over 16 configurations, to compare"
	@echo "make invariants [SEEDS=1-8] [FAMILIES=…] physical invariants on seeded random scenes, step by step (report out/inv/report.html)"
	@echo "make invariants-quick                    the same on seeds 1-2"
	@echo "make talk                                out/talk.html: the talk's page: a 2D triangle drops in, turns out to be 3D, fills out to a pyramid and is knocked over (src/talk.py, talk.css)"
	@echo "make talk-check                          tools/talkcheck.js on it, pass/fail (on issued frames)"
.SECONDARY:
N  ?= 16
MS ?= 12000
O  := out
BR := $(or $(filter firefox webkit safari lab,$(BROWSER)),chromium)
V  := $(if $(NOIF),.noif)
SCENES  := tower rain stack
# a check's harness: its tool and what that require()s, tools/lib/ and ../shared/js/ ($$(call deps,…), checks.mk)
# what the pages and checks depend on outside the repo, and the environment variables their scripts read
# the solver's ported stages and the library they're written in (src/* doesn't reach into subdirectories), and how the touch
# input reads a finger (src/touch3d.py)
SOLVER := $(wildcard src/solver/*.py) $(wildcard $(SHARED)/py/cssgraph/*.py) $(SHARED)/py/fingers.py
P  := $(O)/smoke_$(N).$(call id,$(O)/gen,-,$(wildcard src/*.py) $(SOLVER))
C  := $(BR).$(call id,$(O)/$(BR),$(if $(filter chromium,$(BR)),physics,$(BR)),tools/smoke.js tools/floatcheck.js tools/overlaycheck.js tools/hintcheck.js tools/grabtest.js tools/hitcheck.js tools/touchcheck.js tools/xcheck.js tools/simcheck.js)
HARNESS := $(RERUN_IF)

$(P)_%.html: $(wildcard src/*) $(SOLVER) $(SHARED)/py/csslabel.py
	SCENE=$* COUNTS=$(N) PLAIN=1 python3 src/build3d.py $@ 2>/dev/null
# (a spread-out field with no gravity, shaken awake: other bodies drift freely, so a leaked grab force shows)
$(P)_field.html: $(wildcard src/*) $(SOLVER) $(SHARED)/py/csslabel.py
	SCENE=field FIELD_GAP=30 COUNTS=$(N) PLAIN=1 python3 src/build3d.py $@ 2>/dev/null

# (NOIF=1: the page as a browser without if() reads it; xcheck.js checks the fallback that takes over)
$(P)_%.noif.html: $(P)_%.html
	sed 's/if(/iff(/g' $< > $@

# (MS: physics time; the run stops once every body has slept for 1 s. The rain scene's bodies tumble as they land:
# there it also checks that what's drawn follows each body's pose, posecheck.js's test)
$(P)_%$(V).smoke-$(MS).$(C).log: $(P)_%$(V).html $$(call deps,tools/smoke.js) $(HARNESS)
	@$(LOGGED) $@ -- node tools/smoke.js $< $(MS) $(if $(filter rain,$*),--pose)
$(P)$(V).float.$(C).log: $(P)_tower$(V).html $(P)_rain$(V).html $$(call deps,tools/floatcheck.js) $(HARNESS)
	@$(LOGGED) $@ -- node tools/floatcheck.js $(P)_tower$(V).html $(P)_rain$(V).html
$(P)$(V).overlay.$(C).log: $(P)_tower$(V).html $$(call deps,tools/overlaycheck.js) $(HARNESS)
	@$(LOGGED) $@ -- node tools/overlaycheck.js $<
$(P)$(V).hint.$(C).log: $(P)_tower$(V).html $$(call deps,tools/hintcheck.js) $(HARNESS)
	@$(LOGGED) $@ -- node tools/hintcheck.js $<
# (frozen states, so not real time: every held/other body pair, each in one step)
$(P)$(V).grab.$(C).log: $(P)_field$(V).html $$(call deps,tools/grabtest.js) $(HARNESS)
	@$(LOGGED) $@ -- node tools/grabtest.js $<
# (set states, one step at a time: not real time either)
$(P)$(V).hit.$(C).log: $(P)_tower$(V).html $$(call deps,tools/hitcheck.js) $(HARNESS)
	@$(LOGGED) $@ -- node tools/hitcheck.js $<
# (touch gestures go through Chromium's gesture recognizer over CDP: Chromium only)
$(P).touch.$(C).log: $(P)_tower.html $$(call deps,tools/touchcheck.js) $(HARNESS)
	@$(LOGGED) $@ -- node tools/touchcheck.js $<
# (other browsers: every value on every level against Chromium's, on a state this browser reached, with and without
# if(); static, so not real time. Its registers read back a hair off, unlike Chromium's: the sleep tests' margins)
$(P).xcheck.$(C).log: $(P)_tower.html $$(call deps,tools/xcheck.js) $(HARNESS)
	@$(LOGGED) $@ -- env XFROM=$(BR) node tools/xcheck.js $< 3000 $(BR) $(BR):noif
# (tools/lib/sim.js, the page's CSS in JavaScript, against Chrome's next states: for tools/invariants.js --sim)
$(P).sim.$(C).log: $(P)_tower.html $$(call deps,tools/simcheck.js) $(HARNESS)
	@$(LOGGED) $@ -- node tools/simcheck.js $< 200
# the solver stages ported to cssgraph (src/solver/), run in Python: no browser, a second
test:
	python3 -m unittest discover -s src/solver/tests -t src

# How many checks smoke.sh runs at once: in Chromium their pages run on frames the harness issues (../shared/js/pump.js), so
# load changes nothing; in the other browsers, and with PUMP=0, they run in real time, one at a time
.PHONY: jobs
jobs:
	@node -e "console.log('$(BR)' === 'chromium' && require('$(SHARED)/js/pump.js').available() ? 4 : 1)"
# (every page the smoke checks open: smoke.sh builds them before the checks)
pages: $(SCENES:%=$(P)_%$(V).html) $(P)_field$(V).html
statcheck: $(SCENES:%=$(P)_%.html)                # static and quick: always runs
	@python3 tools/statcheck.py $^

# (these take a mouse: not on a device of the lab)
MOUSE  := $(if $(filter lab,$(BR)),,$(P)$(V).float.$(C).log $(P)$(V).overlay.$(C).log $(P)$(V).hint.$(C).log)
CHECKS := $(SCENES:%=$(P)_%$(V).smoke-$(MS).$(C).log) $(MOUSE) $(P)$(V).grab.$(C).log $(P)$(V).hit.$(C).log \
          $(if $(filter chromium,$(BR)),$(if $(V),,$(P).touch.$(C).log $(P).sim.$(C).log),$(P).xcheck.$(C).log)
smoke: $(CHECKS) statcheck
	$(call report,$(CHECKS),20)

# the talk's page (src/talk.py: 2D, then 3D; its look and its timing: src/talk.css) and its check (BROWSER= as above)
TALKCHK := $(O)/talk.$(BR).$(call id,$(O)/$(BR),$(if $(filter chromium,$(BR)),physics,$(BR)),tools/talkcheck.js).log
talk: $(O)/talk.html
$(O)/talk.html: $(wildcard src/*) $(SOLVER) $(SHARED)/py/csslabel.py
	TALK=1 PLAIN=1 python3 src/build3d.py $@
$(TALKCHK): $(O)/talk.html $$(call deps,tools/talkcheck.js) $(HARNESS)
	@$(LOGGED) $@ -- node tools/talkcheck.js $<
talk-check: $(TALKCHK)
	$(call report,$<,9)

# the physical invariants on seeded random scenes (tools/invariants.js; its header lists the families and checks):
# each seed's page is built from src/ into out/inv/, then stepped one step at a time (synchronously: load stretches
# it and changes nothing, so it may run beside other jobs). SEEDS (1-8), FAMILIES (tumble,drop,rest,corner);
# invariants-quick: seeds 1-2. In the root's `make check` (known failures past seed 8: tools/invariants.js).
SEEDS    ?= 1-8
FAMILIES ?= tumble,drop,rest,corner
COMMA    := ,
INV := $(O)/invariants_$(SEEDS)_$(subst $(COMMA),+,$(FAMILIES)).$(call id,$(O)/chromium,physics,tools/invariants.js).log
$(INV): $(wildcard src/*) $(SOLVER) $(SHARED)/py/csslabel.py $$(call deps,tools/invariants.js) $(RERUN_IF)
	@$(LOGGED) $@ -- node tools/invariants.js --seeds $(SEEDS) --families $(FAMILIES)
invariants: $(INV)
	$(call report,$<,40)
invariants-quick:
	@$(MAKE) --no-print-directory invariants SEEDS=1-2
