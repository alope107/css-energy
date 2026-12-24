# { Cascade }: `make page` builds out/cascade.html (PLAIN: the tools need its BODYINFO comment); `make smoke` runs
# tools/smoke.js on it. The smoke check is the file out/smoke.<config>.log, written only when it passes
# (../shared/make/checks.mk): make re-runs it only when the page or the harness changed since its last pass, or with
# RERUN=1. It runs on frames it issues itself, beside anything (../shared/README.md#checks-on-issued-frames).
include ../shared/make/checks.mk
.PHONY: help page smoke dist editor playtest show show-watch show-check touch-check sim-check rec invariants invariants-quick
help:
	@echo "make page    out/cascade.html (PLAIN, with BODYINFO for the tools; ~2 s): the lab, levels/lab.css"
	@echo "make out/<level>.html   another level, levels/<level>.css (PLAIN; e.g. out/rooms.html)"
	@echo "make dist    the published site: dist/index.html, the playtest page dist/playtest.html, the editor dist/editor.html, the show dist/show.html (+ its song in dist/music/, _headers)"
	@echo "make show    out/show.html: the presentation page, css-physics's demo turning into the game (timeline.json, src/show.py)"
	@echo "make show-watch   rebuild out/show.html on every save of timeline.json, levels/show.css or the generator (Ctrl-C stops)"
	@echo "make show-check   tools/show.js on out/show.html, pass/fail (on issued frames, so beside anything)"
	@echo "make touch-check  tools/touch.js, the touch controls on a phone's screen, pass/fail (on issued frames)"
	@echo "make smoke   tools/smoke.js, pass/fail (on issued frames, so beside anything)"
	@echo "make sim-check    does the simulation without a browser (tools/invariants.js --sim) step this page as Chrome does"
	@echo "make invariants [SEEDS=1-8] [FAMILIES=…]   physical invariants on seeded random scenes in the lab, step by step (report out/inv/report.html)"
	@echo "make invariants-quick   the same on seeds 1-2"
	@echo "make playtest    out/playtest.html, the playtest page: its blocks come from the level CSS box (RTB=10; levels/README.md)"
	@echo "make editor  out/editor.html, the level editor (no JavaScript; editor/README.md); test: node tools/editor.js"
	@echo "make rec     the frame recorder on http://localhost:8767/ (tools/rec/): play, S saves the last seconds as frames + state in captures/"
O    := out
PAGE := $(O)/cascade.html
# the smoke check's harness: tools/smoke.js and what it require()s ($$(call deps,…), ../shared/make/checks.mk)
C    := $(call id,$(O)/chromium,physics,tools/smoke.js)
SMOKE := $(O)/smoke.$(C).log
# the presentation page's check (tools/show.js): from the start page to the controls, pass/fail
SHOWCHK := $(O)/show.$(call id,$(O)/chromium,physics,tools/show.js).log
# the touch controls' (tools/touch.js)
TOUCHCHK := $(O)/touch.$(call id,$(O)/chromium,physics,tools/touch.js).log
# css-physics's simulation of a page without a browser, on this one (../css-physics/tools/simcheck.js)
SIMCHK := $(O)/sim.$(call id,$(O)/chromium,physics,../css-physics/tools/simcheck.js).log

page: $(PAGE)
# the CC0 textures ui.css inlines (__TEX_<name>__): listed by name, so a texture removed from css-physics stops the build
TEX  := $(patsubst %,../css-physics/textures/derived/%-color.jpg,$(shell sed -n 's/.*__TEX_\([a-z]*\)__.*/\1/p' src/ui.css | sort -u))
SOLVER := $(wildcard ../css-physics/src/solver/*.py) $(wildcard $(SHARED)/py/cssgraph/*.py)   # the solver and its graph library
DEPS := $(wildcard src/*) cascade-logo/favicon.svg $(wildcard textures/*.jpg) $(TEX) $(SHARED)/py/csslabel.py $(SHARED)/py/fingers.py ../css-physics/src/rigid3d.py ../css-physics/src/rigid3d.css $(SOLVER)
$(PAGE): $(DEPS) levels/lab.css levels/lab.baked.css
	PLAIN=1 python3 src/build.py $@
# the playtest page: 10 block slots read from #INI (src/gen.py RTB), so the level editor's pasted Level CSS moves the
# blocks too; its start level is levels/playtest.css (the editor's), its room's lightmaps levels/playtest.baked.css
playtest: $(O)/playtest.html
$(O)/playtest.html: $(DEPS) levels/playtest.css
	LEVEL=levels/playtest.css RTB=10 PLAIN=1 python3 src/build.py $@
# the presentation page (src/show.py): levels/show.css with SHOW=1, its timing and layout timeline.json
show: $(O)/show.html
$(O)/show.html: levels/show.css timeline.json $(wildcard music/*.opus) $(wildcard cascade-logo/*.svg) $(DEPS)
	SHOW=1 LEVEL=$< PLAIN=1 python3 src/build.py $@
# rebuild on every save: make rebuilds only what changed; a failed build keeps the last page and the loop goes on
show-watch:
	@echo "watching timeline.json, levels/show.css and the generator: out/show.html rebuilds on save; reload the page (Ctrl-C stops)"
	@while true; do $(MAKE) -s -q $(O)/show.html || { $(MAKE) -s --no-print-directory $(O)/show.html && echo "rebuilt $(O)/show.html at `date +%T`"; }; sleep 1; done
# another level: out/<name>.html from levels/<name>.css (its lightmaps cached in levels/<name>.baked.css)
$(O)/%.html: levels/%.css $(DEPS)
	LEVEL=$< PLAIN=1 python3 src/build.py $@

$(SMOKE): $(PAGE) $$(call deps,tools/smoke.js) $(RERUN_IF)
	@$(LOGGED) $@ -- node tools/smoke.js $(PAGE)
smoke: $(SMOKE)
	$(call report,$<,14)
# (timeline.json: the check reads its times)
$(SHOWCHK): $(O)/show.html timeline.json $$(call deps,tools/show.js) $(RERUN_IF)
	@$(LOGGED) $@ -- node tools/show.js $(O)/show.html
show-check: $(SHOWCHK)
	$(call report,$<,15)
$(TOUCHCHK): $(PAGE) $$(call deps,tools/touch.js) $(RERUN_IF)
	@$(LOGGED) $@ -- node tools/touch.js $(PAGE)
touch-check: $(TOUCHCHK)
	$(call report,$<,39)
$(SIMCHK): $(PAGE) $$(call deps,../css-physics/tools/simcheck.js) $(RERUN_IF)
	@$(LOGGED) $@ -- node ../css-physics/tools/simcheck.js $(PAGE) 200
sim-check: $(SIMCHK)
	$(call report,$<,3)

# the published page: no BODYINFO; the show's song beside it (music/, named by its content: _headers caches it for good,
# or Cloudflare revalidates it on the click, a round trip before the music starts)
dist: $(wildcard src/*) $(wildcard cascade-logo/*.svg) $(wildcard editor/*.py) $(wildcard music/*.opus) levels/lab.css levels/playtest.css levels/show.css timeline.json $(SOLVER)
	python3 src/build.py dist/index.html
	LEVEL=levels/playtest.css RTB=10 python3 src/build.py dist/playtest.html
	python3 editor/gen.py dist/editor.html
	SHOW=1 LEVEL=levels/show.css python3 src/build.py dist/show.html
	printf '/music/*\n  Cache-Control: public, max-age=31536000, immutable\n' > dist/_headers

# the level editor: a page with no JavaScript that writes levels/<name>.css (editor/README.md)
editor: $(O)/editor.html
$(O)/editor.html: editor/gen.py src/gen.py src/build.py cascade-logo/cascade-logo-transparent.svg cascade-logo/favicon.svg $(SOLVER)
	python3 editor/gen.py $@

# the frame recorder (tools/rec/server.js): play a built page in it, S saves the last seconds to captures/<time>/
rec:
	node tools/rec/server.js $(or $(PORT),8767)

# the physical invariants on seeded random scenes in the room (tools/invariants.js, css-physics's checker on this page):
# stepped one step at a time (synchronously: load stretches it and changes nothing, so it may run beside other jobs).
# SEEDS (1-8), FAMILIES (tumble,drop,rest,corner); invariants-quick: seeds 1-2; report out/inv/report.html. In the root's
# `make check`.
SEEDS    ?= 1-8
FAMILIES ?= tumble,drop,rest,corner
COMMA    := ,
INV := $(O)/invariants_$(SEEDS)_$(subst $(COMMA),+,$(FAMILIES)).$(call id,$(O)/chromium,physics,tools/invariants.js).log
$(INV): $(PAGE) levels/lab.css $(SOLVER) $$(call deps,tools/invariants.js) $(RERUN_IF)
	@$(LOGGED) $@ -- node tools/invariants.js $(PAGE) --seeds $(SEEDS) --families $(FAMILIES)
invariants: $(INV)
	$(call report,$<,40)
invariants-quick:
	@$(MAKE) --no-print-directory invariants SEEDS=1-2
