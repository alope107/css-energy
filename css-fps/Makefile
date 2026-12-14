# riftlab.css: `make page` builds out/riftlab.html (PLAIN: the tools need its BODYINFO comment); `make smoke` runs
# tools/smoke.js on it. The smoke check is the file out/smoke.<config>.log, written only when it passes
# (../shared/make/checks.mk): make re-runs it only when the page or the harness changed since its last pass, or with
# RERUN=1. It runs in real time: start it alone (../shared/README.md#parallel-runs).
include ../shared/make/checks.mk
.PHONY: help page smoke dist sound
help:
	@echo "make page    out/riftlab.html (PLAIN, with BODYINFO for the tools; ~2 s): the lab, levels/lab.json"
	@echo "make out/<level>.html   another level, levels/<level>.json (PLAIN; e.g. out/rooms.html)"
	@echo "make out/props.html   the lab with every decorative prop (PROPS=all; experiments/visuals/README.md)"
	@echo "make dist    the published page, dist/index.html (+ _headers)"
	@echo "make smoke   tools/smoke.js, pass/fail (~90 s; real time: run it alone)"
	@echo "make sound   tools/sound.js: the portal sounds over HTTP"
O    := out
PAGE := $(O)/riftlab.html
# the smoke check's harness: tools/smoke.js and what it require()s ($$(call deps,…), ../shared/make/checks.mk)
C    := $(call id,$(O)/chromium,physics,tools/smoke.js)
SMOKE := $(O)/smoke.$(C).log

page: $(PAGE)
# the CC0 textures ui.css inlines (__TEX_<name>__): listed by name, so a texture removed from css-physics stops the build
TEX  := $(patsubst %,../css-physics/textures/derived/%-color.jpg,$(shell sed -n 's/.*__TEX_\([a-z]*\)__.*/\1/p' src/ui.css | sort -u))
SOLVER := $(wildcard ../css-physics/src/solver/*.py) $(wildcard $(SHARED)/py/cssgraph/*.py)   # the solver and its graph library
DEPS := $(wildcard src/*) $(wildcard sfx/*) $(wildcard textures/*.jpg) $(TEX) $(SHARED)/py/csslabel.py ../css-physics/src/rigid3d.py ../css-physics/src/rigid3d.css $(SOLVER)
$(PAGE): $(DEPS) levels/lab.json levels/lab.baked.json
	PLAIN=1 python3 src/build.py $@
# the lab with every decorative prop (experiments/visuals/README.md; src/props.py): drawn only, no physics
$(O)/props.html: $(DEPS) $(wildcard textures/props/*) levels/lab.json levels/lab.baked.json
	PROPS=all PLAIN=1 python3 src/build.py $@
# another level: out/<name>.html from levels/<name>.json (its lightmaps cached in levels/<name>.baked.json)
$(O)/%.html: levels/%.json $(DEPS)
	LEVEL=$< PLAIN=1 python3 src/build.py $@

$(SMOKE): $(PAGE) $$(call deps,tools/smoke.js) $(RERUN_IF)
	@$(LOGGED) $@ -- node tools/smoke.js $(PAGE)
smoke: $(SMOKE)
	$(call report,$<,14)

# the portal sounds (sfx/README.md), over HTTP (~3 min; not a make-skipped check)
sound: $(PAGE)
	node tools/sound.js $(PAGE)

# the published page: no BODYINFO (and its sfx/ beside it); _headers caches sfx/ for good, its pages named by content
# (Cloudflare's static assets read it; without it every sound costs a revalidation round trip, sfx/README.md)
dist: $(wildcard src/*) $(wildcard sfx/*) levels/lab.json $(SOLVER)
	python3 src/build.py dist/index.html
	printf '/sfx/*\n  Cache-Control: public, max-age=31536000, immutable\n' > dist/_headers
