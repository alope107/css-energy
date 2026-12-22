.PHONY: help serve build build-16 selftest-site test test-selftest test-e2e test-touch test-drops test-goaway
# A test is the file build/<name>.<config>.log, written only when it passes (../shared/make/checks.mk): make re-runs it only
# when the site it serves, the tools, the browser or a variable they read changed since its last pass, or with RERUN=1.
include ../shared/make/checks.mk
B  := build
# a test's harness is its tool, what that require()s (tools/lib.js, ../shared/js/browser.js, verdict.js: $$(call deps,…),
# ../shared/make/checks.mk) and serve.js, which lib.js starts as a process
# what the tests depend on outside the repo, and the environment variables their scripts read (build/physics.<config>.id)
C  := $(call id,$(B)/physics,physics,tools/selftest.js tools/e2e.js tools/touch.js tools/drops.js tools/goaway.js serve.js)
# hosts the self-test checks at once, each with its own server, profile and browser (tools/selftest.js)
SHARDS ?= 4

help:
	@echo "make serve          the site on http://localhost:8080/ (node serve.js site)"
	@echo "make build          rebuild site/ (python3 build.py; keeps site/d/*.png)"
	@echo "make build-16       a 16x16 canvas that fills the window -> build/site-16/ (node serve.js build/site-16)"
	@echo "make selftest-site  rebuild selftest/site/"
	@echo "make test           test-selftest, test-e2e, test-touch, then test-drops (~3 min; -j4: side by side)"
	@echo "make test-selftest  the self-test page against simulated host faults, four hosts at once (~10 s)"
	@echo "make test-e2e       the canvas end to end with real clicks and drags (~1.5 min)"
	@echo "make test-touch     finger strokes on a phone-sized touch screen (~40 s)"
	@echo "make test-drops     writes whose requests are lost are asked for again and saved (~40 s)"
	@echo "make test-goaway   reads over HTTP/2 that ends connections like Cloudflare; the retry recovers (~2 min)"

serve:
	node serve.js site

build:
	python3 build.py

build-16:
	python3 build.py 16 16 --fill --out build/site-16

selftest-site:
	python3 selftest/build.py

test: test-selftest test-e2e test-touch test-drops

test-selftest: $(B)/selftest.$(C).log
	$(call report,$<,5)
$(B)/selftest.$(C).log: $$(call deps,tools/selftest.js serve.js) $(shell find selftest/site) $(RERUN_IF)
	@SHARDS=$(SHARDS) $(LOGGED) $@ -- node tools/selftest.js

test-e2e: $(B)/e2e.$(C).log
	$(call report,$<,13)
$(B)/e2e.$(C).log: $$(call deps,tools/e2e.js serve.js) $(shell find site) $(RERUN_IF)
	@$(LOGGED) $@ -- node tools/e2e.js

test-touch: $(B)/touch.$(C).log
	$(call report,$<,8)
$(B)/touch.$(C).log: $$(call deps,tools/touch.js serve.js) $(shell find site) $(RERUN_IF)
	@$(LOGGED) $@ -- node tools/touch.js

test-drops: $(B)/drops.$(C).log
	$(call report,$<,8)
$(B)/drops.$(C).log: $$(call deps,tools/drops.js serve.js) $(shell find site) $(RERUN_IF)
	@$(LOGGED) $@ -- node tools/drops.js

test-goaway: $(B)/goaway.$(C).log
	$(call report,$<,8)
$(B)/goaway.$(C).log: $$(call deps,tools/goaway.js serve.js) $(shell find site) $(RERUN_IF)
	@$(LOGGED) $@ -- node tools/goaway.js
