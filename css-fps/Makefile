# riftlab.css: `make page` builds out/riftlab.html (PLAIN: the tools need its BODYINFO comment); `make smoke` runs
# tools/smoke.js on it. The smoke check is the file out/smoke.<config>.log, written only when it passes
# (../shared/make/checks.mk): make re-runs it only when the page or the harness changed since its last pass, or with
# RERUN=1. It runs in real time: start it alone (../shared/README.md#parallel-runs).
include ../shared/make/checks.mk
.PHONY: help page smoke dist sound show show-watch show-check
help:
	@echo "make page    out/riftlab.html (PLAIN, with BODYINFO for the tools; ~2 s): the lab, levels/lab.json"
	@echo "make out/<level>.html   another level, levels/<level>.json (PLAIN; e.g. out/rooms.html)"
	@echo "make show    out/show.html: the presentation page, css-physics's demo turning into the game (timeline.json, src/show.py)"
	@echo "make show-watch   rebuild out/show.html on every save of timeline.json, levels/show.json or the generator (Ctrl-C stops)"
	@echo "make show-check   tools/show.js on out/show.html, pass/fail (~60 s; real time: run it alone)"
	@echo "make dist    the published page, dist/index.html (+ _headers)"
	@echo "make smoke   tools/smoke.js, pass/fail (~90 s; real time: run it alone)"
	@echo "make sound   tools/sound.js: the portal sounds over HTTP"
O    := out
PAGE := $(O)/riftlab.html
# the smoke check's harness: tools/smoke.js and what it require()s ($$(call deps,…), ../shared/make/checks.mk)
C    := $(call id,$(O)/chromium,physics,tools/smoke.js)
SMOKE := $(O)/smoke.$(C).log
# the presentation page's check (tools/show.js): from the start page to the controls, pass/fail
SHOWCHK := $(O)/show.$(call id,$(O)/chromium,physics,tools/show.js).log

page: $(PAGE)
# the CC0 textures ui.css inlines (__TEX_<name>__): listed by name, so a texture removed from css-physics stops the build
TEX  := $(patsubst %,../css-physics/textures/derived/%-color.jpg,$(shell sed -n 's/.*__TEX_\([a-z]*\)__.*/\1/p' src/ui.css | sort -u))
SOLVER := $(wildcard ../css-physics/src/solver/*.py) $(wildcard $(SHARED)/py/cssgraph/*.py)   # the solver and its graph library
DEPS := $(wildcard src/*) $(wildcard sfx/*) $(wildcard textures/*.jpg) $(TEX) $(SHARED)/py/csslabel.py ../css-physics/src/rigid3d.py ../css-physics/src/rigid3d.css $(SOLVER)
$(PAGE): $(DEPS) levels/lab.json levels/lab.baked.json
	PLAIN=1 python3 src/build.py $@
# the presentation page (src/show.py): levels/show.json with SHOW=1, its timing and layout timeline.json
show: $(O)/show.html
$(O)/show.html: levels/show.json timeline.json $(wildcard cascade-logo/*.svg) $(DEPS)
	SHOW=1 LEVEL=$< PLAIN=1 python3 src/build.py $@
# rebuild on every save: make rebuilds only what changed; a failed build keeps the last page and the loop goes on
show-watch:
	@echo "watching timeline.json, levels/show.json and the generator: out/show.html rebuilds on save; reload the page (Ctrl-C stops)"
	@while true; do $(MAKE) -s -q $(O)/show.html || { $(MAKE) -s --no-print-directory $(O)/show.html && echo "rebuilt $(O)/show.html at `date +%T`"; }; sleep 1; done
# another level: out/<name>.html from levels/<name>.json (its lightmaps cached in levels/<name>.baked.json)
$(O)/%.html: levels/%.json $(DEPS)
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

# the portal sounds (sfx/README.md), over HTTP (~3 min; not a make-skipped check)
sound: $(PAGE)
	node tools/sound.js $(PAGE)

# the published page: no BODYINFO (and its sfx/ beside it); _headers caches sfx/ for good, its pages named by content
# (Cloudflare's static assets read it; without it every sound costs a revalidation round trip, sfx/README.md)
dist: $(wildcard src/*) $(wildcard sfx/*) levels/lab.json $(SOLVER)
	python3 src/build.py dist/index.html
	printf '/sfx/*\n  Cache-Control: public, max-age=31536000, immutable\n' > dist/_headers
