# riftlab.css: `make page` builds out/riftlab.html (PLAIN: the tools need its BODYINFO comment); `make smoke` runs
# tools/smoke.js on it. The smoke check is the file out/smoke.<config>.log, written only when it passes
# (../shared/make/checks.mk): make re-runs it only when the page or the harness changed since its last pass, or with
# RERUN=1. It runs in real time: start it alone (../shared/README.md#parallel-runs).
include ../shared/make/checks.mk
.PHONY: help page smoke dist sound editor playtest
help:
	@echo "make page    out/riftlab.html (PLAIN, with BODYINFO for the tools; ~2 s): the lab, levels/lab.css"
	@echo "make out/<level>.html   another level, levels/<level>.css (PLAIN; e.g. out/rooms.html)"
	@echo "make dist    the published site: dist/index.html, the playtest page dist/playtest.html, the editor dist/editor.html (+ _headers)"
	@echo "make smoke   tools/smoke.js, pass/fail (~90 s; real time: run it alone)"
	@echo "make sound   tools/sound.js: the portal sounds over HTTP"
	@echo "make playtest    out/playtest.html, the playtest page: its blocks come from the level CSS box (RTB=10; levels/README.md)"
	@echo "make editor  out/editor.html, the level editor (no JavaScript; editor/README.md); test: node tools/editor.js"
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
$(PAGE): $(DEPS) levels/lab.css levels/lab.baked.css
	PLAIN=1 python3 src/build.py $@
# the playtest page: 10 block slots read from #INI (src/gen.py RTB), so the level editor's pasted Level CSS moves the
# blocks too; its start level is levels/playtest.css (the editor's), its room's lightmaps levels/playtest.baked.css
playtest: $(O)/playtest.html
$(O)/playtest.html: $(DEPS) levels/playtest.css
	LEVEL=levels/playtest.css RTB=10 PLAIN=1 python3 src/build.py $@
# another level: out/<name>.html from levels/<name>.css (its lightmaps cached in levels/<name>.baked.css)
$(O)/%.html: levels/%.css $(DEPS)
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
dist: $(wildcard src/*) $(wildcard sfx/*) $(wildcard editor/*.py) levels/lab.css levels/playtest.css $(SOLVER)
	python3 src/build.py dist/index.html
	LEVEL=levels/playtest.css RTB=10 python3 src/build.py dist/playtest.html
	python3 editor/gen.py dist/editor.html
	printf '/sfx/*\n  Cache-Control: public, max-age=31536000, immutable\n' > dist/_headers

# the level editor: a page with no JavaScript that writes levels/<name>.css (editor/README.md)
editor: $(O)/editor.html
$(O)/editor.html: editor/gen.py src/gen.py src/build.py cascade-logo/cascade-logo-transparent.svg $(SHARED)/py/cssgraph/*.py
	python3 editor/gen.py $@
