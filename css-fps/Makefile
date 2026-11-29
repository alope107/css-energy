# riftlab.css: `make page` builds out/riftlab.html (PLAIN: the tools need its BODYINFO comment); `make smoke` runs
# tools/smoke.js on it. The smoke check is the file out/smoke.<config>.log, written only when it passes
# (../shared/make/checks.mk): make re-runs it only when the page or the harness changed since its last pass, or with
# RERUN=1. It runs in real time: start it alone (../shared/README.md#parallel-runs).
include ../shared/make/checks.mk
.PHONY: page smoke dist
O    := out
PAGE := $(O)/riftlab.html
JS   := tools/lib.js $(wildcard $(SHARED)/js/*.js)
C    := $(call id,$(O)/chromium,physics,tools/smoke.js $(JS))
SMOKE := $(O)/smoke.$(C).log

page: $(PAGE)
# the CC0 textures ui.css inlines (__TEX_<name>__): listed by name, so a texture removed from css-physics stops the build
TEX  := $(patsubst %,../css-physics/textures/derived/%-color.jpg,$(shell sed -n 's/.*__TEX_\([a-z]*\)__.*/\1/p' src/ui.css | sort -u))
$(PAGE): $(wildcard src/*) $(TEX) $(SHARED)/py/csslabel.py ../css-physics/src/simp.py ../css-physics/src/rigid3d.py ../css-physics/src/rigid3d.css
	PLAIN=1 python3 src/build.py $@

$(SMOKE): $(PAGE) tools/smoke.js $(JS) $(RERUN_IF)
	@$(LOGGED) $@ -p '^all passed$$' -- node tools/smoke.js $(PAGE)
smoke: $(SMOKE)
	$(call report,$<,14)

# the published page: no BODYINFO
dist: $(wildcard src/*)
	python3 src/build.py dist/index.html
