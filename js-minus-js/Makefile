# Build the page and run the test levels. `make help` lists targets. Outputs go to build/ (gitignored).
PY    ?= python3
NODE  ?= node
B     := build
CC    := compiler
SPECK ?= mtv
# browsers the browser levels (l3, fuzz-l3, the l5s) run in at once; their verdicts don't depend on it (SHARDS=1 for timing)
# at most 6, and no more than fit in the memory that is free now (a browser on the L3 page takes up to 2.3 GB; 4 GB are left
# alone): with too many the kernel kills one ("Target crashed")
SHARDS ?= $(or $(shell awk '/^MemAvailable/ { n = int(($$2 / 1e6 - 4) / 2.5); print (n < 1 ? 1 : n > 6 ? 6 : n) }' /proc/meminfo 2>/dev/null),6)
# reproducible builds: stable @property order (Python set iteration) and font timestamps (fontTools)
export PYTHONHASHSEED := 0
export SOURCE_DATE_EPOCH := 0
# A check (l2, l3, the l5s) is the file build/<name>.<config>.log, written only when it passes (../shared/make/checks.mk):
# make re-runs it only when something it depends on is newer than its last pass, or with RERUN=1. <config> is a hash
# of the Node, Python, browser and environment variables it runs with (build/<py|fontcpu|ui>.<config>.id).
include ../shared/make/checks.mk
SUITE   := tests/suite tests/suite_err tests/fizz.js $(wildcard tests/suite/*.js tests/suite/*.out tests/suite_err/*.js)
# (requirements.txt: its pins decide the readback font's bytes)
PYSRC   := $(wildcard $(CC)/*.py $(CC)/*.json machine/*.py readback/*.py $(SHARED)/py/cssgraph/*.py) net/device.py $(SHARED)/py/csslabel.py requirements.txt
NET     := net/server.js net/shim.js $(wildcard tests/net/* tests/net/*/*)   # the network gateway and its test files
# a check's harness is its script and what it require()s (tools/*.js, ../shared/js/*.js): $$(call deps,script) in its
# prerequisites (../shared/make/checks.mk), and the script in its id (runid.js follows the same require()s)
# what the checks depend on outside the repo, and the environment variables their scripts read
L2       := $(B)/l2.$(call id,$(B)/py,-,tests/cmp_dsl.py $(PYSRC)).log
FUZZ     := $(B)/fuzz.$(call id,$(B)/py,-,tests/cmp_dsl.py tests/fuzz/fuzz.py tests/fuzz/oracle.js $(PYSRC) SEED).log
FUZZQ    := $(B)/fuzz-quick.$(call id,$(B)/py,-,tests/fuzz/fuzz.py tests/fuzz/oracle.js $(PYSRC)).log
# The browser's part needs `npm install`. Goals that launch no browser skip it (CI deploys with `make dist` and no
# npm packages: ../deploy/README.md), and those checks' logs get a name no pass is ever written under.
NOBROWSER := help all lib image page ff-page dist expect l1 l2 l2-generic c1 fuzz fuzz-quick test clean
BCONF     = $(if $(filter-out $(NOBROWSER),$(MAKECMDGOALS)),$(call id,$(1),fontcpu,$(2)),no-browser)
L3       := $(B)/l3.$(call BCONF,$(B)/fontcpu,tests/suite_css.js).log
UICONF   := $(call BCONF,$(B)/ui,machine/ui_seq.js tests/editor_input.js tests/screen.js)
C2       := $(B)/c2.$(call BCONF,$(B)/fontcpu,tests/csscpu_pages.js).log
C2ALL    := $(B)/c2-all.$(call BCONF,$(B)/fontcpu,tests/csscpu_pages.js).log
CSSCPU   := machine/gen_css.py machine/csssim.py machine/cssref.py machine/alu.py

.PHONY: help all lib image page dist test test-browser test-ui test-ui-smoke test-all \
        expect l1 l2 l2-generic l3 l5 l5-smoke l5-input l5-net l5-nodecss l5-nodecss-stop nodecss net-demo c1 c2 c2-all fuzz fuzz-quick fuzz-l3 scanfont clean ff-fpu one-page

help:
	@echo "make page           build/js_in_css.xhtml (lib -> image -> page: editor, compile chain, CSS CPU) and Firefox's in build/ff/ (~30 s)"
	@echo "make test           fast levels, no browser: Node oracle, L1 reference, quick fuzz, L2 DSL, C1 CPU model, the scan font (~5 s)"
	@echo "make fuzz           differential tests against Node on thousands of programs, L1 + L2 + C1 (~30 s)"
	@echo "make test-browser   L3: the generated CSS compiler in Chrome vs the reference (~40 s)"
	@echo "make fuzz-l3        L3 on 300 generated and mutated programs (~2 min)"
	@echo "make test-ui-smoke  L5 on a few programs: the real page, typed like a user (~30 s)"
	@echo "make test-ui        L5 on every quick program (~5.5 min)"
	@echo "make c2             a CPU-only page per quick program runs to HALT (~2 min)"
	@echo "make c2-all         the same for every program, the collector tests too (~5 min)"
	@echo "make l5-net         L5 on the network programs, the page served with its gateway (net/server.js)"
	@echo "make nodecss        build/nodecss: the page and node.css, its network answered by CSS in a stock headless Chrome"
	@echo "make l5-nodecss     L5 on the network programs and net/nodecss/tests against node.css (~15 min; four need the internet)"
	@echo "make l5-nodecss-stop  opt-in, not run by any other target: a fetch stopped partway, then another (~6 min)"
	@echo "make ff-page        build/ff/js_in_css.xhtml, the page for Firefox; ff-l3, ff-c2, ff-l5-smoke, ff-l5, ff-l5-input: its checks, in Firefox"
	@echo "make one-page       the page in both browsers: each loads only its own files, and runs programs (~1 min)"
	@echo "make dist           copy the built page, its stylesheets (js_in_css/) and Firefox's (ff/) to dist/"

all: page

# ---- runtime library -> ROM (cc_ref.py compiles lib_src.js in its rom mode)
lib: $(CC)/lib.json
$(CC)/lib.json: $(CC)/lib_src.js $(CC)/cc_ref.py $(CC)/layout.json $(CC)/rtlib.py machine/uarch.py
	$(PY) $(CC)/rtlib.py $@

# ---- image (ROM = lib) -> page (editor + readback + CSS compiler + CSS CPU; machine/gen_css.py)
image: $(B)/ccimg.json
$(B)/ccimg.json: $(CC)/lib.json $(CC)/cc_ref.py $(CC)/mkimage.py tests/fizz.js
	@mkdir -p $(B)
	$(PY) $(CC)/mkimage.py tests/fizz.js $@

# the page, and the one it shows in Firefox, in ff/ beside it (machine/gen_css.py ONE)
page: $(B)/js_in_css.xhtml
	@$(if $(filter 1,$(FF)),:,$(MAKE) --no-print-directory ff-page)
# (everything gen_css.py imports, net_slot.py, cssref.py, csssim.py and net/device.py among them, and the picker's samples it
# reads: a change to one of those left the page stale while L5 passed on it)
PAGEDEPS := $(B)/ccimg.json $(PYSRC) $(wildcard samples/*.js)
$(B)/js_in_css.xhtml: $(PAGEDEPS)
	UI=1 $(PY) machine/gen_css.py $(B)/ccimg.json $@

# the page links its stylesheets in js_in_css/ beside it (machine/gen_css.py SHEETS): copy the two together
dist: page
	rm -rf dist/js_in_css && cp -r $(B)/js_in_css dist/js_in_css && cp $(B)/js_in_css.xhtml dist/js_in_css.xhtml
	mkdir -p dist/ff && cp -r $(B)/ff/js_in_css $(B)/ff/js_in_css.xhtml dist/ff/

# ---- the page for Firefox (docs/ARCHITECTURE.md#7-firefox): make ff-<target> is that target with FF=1, in Firefox (BROWSER, FIREFOX=/path:
# tools/browser.js), in build/ff. (A pass's id has Chrome's version in it, not Firefox's: RERUN=1 after a Firefox upgrade)
ff-%:
	FF=1 BROWSER=firefox $(MAKE) --no-print-directory B=build/ff $*
# the FPU's instructions one by one in Firefox's own calc(), against the reference's doubles
ff-fpu:
	BROWSER=firefox $(PY) tests/fpu32_check.py --page

# one address, two browsers: each loads its own page's files and no others, and runs the first program (tests/one_page.js); then the smoke
# programs typed into the page in Firefox, through the frame
one-page: page $(B)/ui_exp/args-400-6.txt
	$(NODE) tests/one_page.js $(B)
	BROWSER=firefox SHARDS=$(SHARDS) EXP1=$(B)/ui_exp/fizzbuzz.grid $(NODE) machine/ui_seq.js $(B)/js_in_css.xhtml $$(cat $(B)/ui_exp/args-400-6.txt)

# ---- tests (see docs/ARCHITECTURE.md#5-tests)
expect:                                   # Node is the oracle: writes tests/suite/*.out
	$(NODE) tests/suite_expect.js tests/suite
l1: lib                                   # reference compiler + 20-bit simulator vs Node
	$(PY) tests/suite_ref.py
l2: $(L2)                                 # DSL (page's specialised variants) vs reference, level by level
	$(call report,$<,3)
$(L2): tests/cmp_dsl.py tests/par.py $(PYSRC) $(SUITE) $(RERUN_IF)
	SPEC=1 SPECK=$(SPECK) $(LOGGED) $@ -t 3 -- $(PY) tests/cmp_dsl.py tests/suite/*.js tests/suite_err/*.js
l2-generic:                               # same, unspecialised parser (slower)
	@out=$$($(PY) tests/cmp_dsl.py tests/suite/*.js tests/suite_err/*.js); rc=$$?; echo "$$out" | tail -3; exit $$rc
c1: lib                                   # the CSS CPU's design (machine/csssim.py) runs every compiled image vs Node
	QUIET=1 $(PY) tests/alu_check.py        # (its arithmetic, machine/alu.py, against cc_ref's)
	$(PY) tests/csscpu_sim.py
	QUIET=1 $(PY) tests/fpu32_check.py 40     # (the Firefox page's FPU, machine/fpu32.py)
# C2: a CPU-only page per program (machine/gen_css.py) runs to HALT in Chrome; console vs Node, steps vs cc_ref
$(B)/c2/list.txt: tests/csscpu_pages.py tests/csscpu_sim.py $(CSSCPU) $(PYSRC) $(SUITE)
	$(PY) tests/csscpu_pages.py $(B)/c2
c2: $(C2)
	$(call report,$<,3)
$(C2): $(B)/c2/list.txt $$(call deps,tests/csscpu_pages.js) $(RERUN_IF)
	SHARDS=$(SHARDS) $(LOGGED) $@ -t 3 -- $(NODE) tests/csscpu_pages.js $(B)/c2
# C2 on every program: the collector tests (str_keys_gc, obj_gc, gc_rawblock, arr_gc, gc_key, gc_print) run only here, minutes each
$(B)/c2-all/list.txt: tests/csscpu_pages.py tests/csscpu_sim.py $(CSSCPU) $(PYSRC) $(SUITE)
	$(PY) tests/csscpu_pages.py $(B)/c2-all 1000000
c2-all: $(C2ALL)
	$(call report,$<,3)
$(C2ALL): $(B)/c2-all/list.txt $$(call deps,tests/csscpu_pages.js) $(RERUN_IF)
	SHARDS=$(SHARDS) MAXMS=1200000 $(LOGGED) $@ -t 3 -- $(NODE) tests/csscpu_pages.js $(B)/c2-all
# differential tests against Node without a browser (tests/fuzz/fuzz.py): the suite reformatted, generated programs,
# one-token mutations. fuzz-quick is part of `make test` (L1 only, ~8 s); fuzz is the full run (L2 and C1 too, ~30 s),
# on the same programs and more (the same seed): either skips while nothing it reads changed since its last pass
FUZZDEPS := $(CC)/lib.json tests/fuzz/fuzz.py tests/fuzz/progen.py tests/fuzz/edges.py tests/fuzz/all.sh tests/par.py $$(call deps,tests/fuzz/oracle.js) \
  $(wildcard tests/net/* tests/net/*/*) $(PYSRC) $(SUITE) $(RERUN_IF)
fuzz-quick: $(FUZZQ)
	$(call report,$<,4)
$(FUZZQ): $(FUZZDEPS)
	@$(LOGGED) $@ -- sh tests/fuzz/all.sh --quick
fuzz: $(FUZZ)
	$(call report,$<,5)
$(FUZZ): $(FUZZDEPS) tests/cmp_dsl.py
	$(LOGGED) $@ -- sh tests/fuzz/all.sh
# (PYSRC: the compiler is written on shared/py/cssgraph. Without it a change there rebuilt the expectations, not the page)
$(B)/suite_css.xhtml: $(CC)/lib.json tests/suite_css.py $(PYSRC)
	REBUILD=1 $(PY) tests/suite_css.py $@ > /dev/null
$(B)/suite_css.xhtml.exp.json: $(B)/suite_css.xhtml tests/suite_css.py $(PYSRC) $(SUITE)   # cc_ref's words for each test
	$(PY) tests/suite_css.py $(B)/suite_css.xhtml > /dev/null
# L3 on programs from the fuzzers that fit the editor (the same page; tests/fuzz/fuzz.py dump writes them)
# (N: the programs of each kind, 150; its own pass per value)
FUZZL3 := $(B)/fuzz-l3.$(call BCONF,$(B)/fontcpu,tests/suite_css.js N).log
fuzz-l3: $(FUZZL3)
	$(call report,$<,3)
$(FUZZL3): $(B)/suite_css.xhtml tests/suite_css.py $$(call deps,tests/suite_css.js) tests/fuzz/fuzz.py tests/fuzz/progen.py tests/fuzz/edges.py $(SUITE) $(PYSRC) $(RERUN_IF)     # (fuzz.py dump mutates the suite's programs)
	$(PY) tests/fuzz/fuzz.py dump -n $(or $(N),150) --dir $(B)/fuzz-l3 && ln -sf suite_css.xhtml $(B)/fuzz-l3.xhtml && \
	  $(PY) tests/suite_css.py $(B)/fuzz-l3.xhtml $(B)/fuzz-l3 > /dev/null
	SHARDS=$(SHARDS) $(LOGGED) $@ -t 3 -- $(NODE) tests/suite_css.js $(B)/fuzz-l3.xhtml
l3: $(L3)                                 # generated CSS compiler in Chrome vs reference, word for word
	$(call report,$<,25)
$(L3): $(B)/suite_css.xhtml $(B)/suite_css.xhtml.exp.json $$(call deps,tests/suite_css.js) $(RERUN_IF)
	SHARDS=$(SHARDS) $(LOGGED) $@ -t 25 -- $(NODE) tests/suite_css.js $(B)/suite_css.xhtml
# the initial program (tests/fizz.js = tests/suite/fizzbuzz.js) is checked against Node's output too (EXP1)
# suite_ui.py writes the expected consoles to build/ui_exp and prints ui_seq.js's arguments: args-<maxsteps>-<limit>.txt
$(B)/ui_exp/args-%.txt: tests/suite_ui.py $(PYSRC) $(SUITE)
	@mkdir -p $(@D); $(PY) tests/suite_ui.py $(subst -, ,$*) > $@.tmp && mv $@.tmp $@
UIPAGE := $(B)/js_in_css.xhtml $(SUITE) $(RERUN_IF)
UI     := $$(call deps,machine/ui_seq.js) $(UIPAGE)
l5: $(B)/l5.$(UICONF).log                 # the real page, typed like a user; console vs Node
	$(call report,$<,4)
$(B)/l5.$(UICONF).log: $(B)/ui_exp/args-1500-1000000.txt $(UI)
	SHARDS=$(SHARDS) EXP1=$(B)/ui_exp/fizzbuzz.grid $(LOGGED) $@ -- $(NODE) machine/ui_seq.js $(B)/js_in_css.xhtml $$(cat $<)
l5-smoke: $(B)/l5-smoke.$(UICONF).log $(B)/l5-screen.$(UICONF).log
	$(call report,$<,4)
	$(call report,$(word 2,$^),6)
$(B)/l5-smoke.$(UICONF).log: $(B)/ui_exp/args-400-6.txt $(UI)
	SHARDS=$(SHARDS) EXP1=$(B)/ui_exp/fizzbuzz.grid $(LOGGED) $@ -- $(NODE) machine/ui_seq.js $(B)/js_in_css.xhtml $$(cat $<)
# the page as screens show it, part of l5-smoke (~10 s): zoomed, in a short window, clicked by a hand
$(B)/l5-screen.$(UICONF).log: $$(call deps,tests/screen.js) $(UIPAGE)
	SHARDS=$(SHARDS) $(LOGGED) $@ -- $(NODE) tests/screen.js $(B)/js_in_css.xhtml
# the net_* programs: the page and tests/net/ served by the network gateway (ui_seq.js NETROOT), so fetch has something to GET
l5-net: $(B)/l5-net.$(UICONF).log
	$(call report,$<,7)
$(B)/ui_exp/net-args.txt: tests/suite_ui.py $(PYSRC) $(SUITE)
	@mkdir -p $(@D); NET=1 $(PY) tests/suite_ui.py > $@.tmp && mv $@.tmp $@
$(B)/l5-net.$(UICONF).log: $(B)/ui_exp/net-args.txt $(UI) $(NET)
	rm -rf $(B)/net-www && mkdir -p $(B)/net-www && cp -r tests/net/. $(B)/net-www/ && ln -s ../js_in_css.xhtml ../js_in_css $(B)/net-www/
	SHARDS=$(SHARDS) NETROOT=$(B)/net-www EXP1=$(B)/ui_exp/fizzbuzz.grid $(LOGGED) $@ -- $(NODE) machine/ui_seq.js $(B)/net-www/js_in_css.xhtml $$(cat $<)
# node.css: the network answered by CSS in an unmodified headless Chrome, no gateway (net/nodecss/README.md). `make nodecss`
# builds build/nodecss/ (run it: build/nodecss/run.sh <port>); l5-nodecss runs the net programs there, one page at a time
NODECSS := $(wildcard net/nodecss/*.py net/nodecss/*.sh net/nodecss/tests/*) $(wildcard tests/net/* tests/net/*/*)
nodecss: $(B)/nodecss/js_in_css.xhtml
$(B)/nodecss/js_in_css.xhtml: $(PAGEDEPS) $(NODECSS)
	$(PY) net/nodecss/build.py $(@D) tests/net
	UI=1 NODECSS=1 $(PY) machine/gen_css.py $(B)/ccimg.json $@ > /dev/null && ln -sf js_in_css.xhtml $(@D)/js_in_css.svg
# l5-nodecss-stop: a fetch stopped partway, then another (~6 min, the internet). Opt-in: no other target runs it, and
# nothing caches it. Run it only for a change to how the ticker keeps a word's state (build.py's slots)
l5-nodecss-stop: $(B)/nodecss/js_in_css.xhtml
	STOPTEST=1 bash net/nodecss/test.sh
l5-nodecss: $(B)/l5-nodecss.$(UICONF).log
	$(call report,$<,10)
$(B)/l5-nodecss.$(UICONF).log: $(B)/nodecss/js_in_css.xhtml $(UI) $(NODECSS)
	$(LOGGED) $@ -- bash net/nodecss/test.sh
# a demo page with the modem showing (NETSHOW=1) and net/demo.js in the editor: serve build/net-demo with net/server.js
net-demo: $(B)/net-demo/net_demo.xhtml
$(B)/net-demo/net_demo.xhtml: net/demo.js $(CC)/lib.json $(CC)/mkimage.py machine/gen_css.py machine/uipage.py $(wildcard $(CC)/*.py readback/*.py)
	@mkdir -p $(@D) && cp -r tests/net/. $(@D)/
	$(PY) $(CC)/mkimage.py net/demo.js $(B)/ccimg_demo.json
	UI=1 NETSHOW=1 $(PY) machine/gen_css.py $(B)/ccimg_demo.json $@
l5-input: $(B)/l5-input.$(UICONF).log     # the editor under user input: what the scan reads is what the editor shows
	$(call report,$<,2)
$(B)/l5-input.$(UICONF).log: $(B)/ui_exp/args-400-0.txt $$(call deps,tests/editor_input.js) $(UIPAGE)
	SHARDS=$(SHARDS) EXP=$(B)/ui_exp/fizzbuzz.grid $(LOGGED) $@ -- $(NODE) tests/editor_input.js $(B)/js_in_css.xhtml

# (expect writes what the others compare with; they don't depend on each other)
test: expect
	@$(MAKE) --no-print-directory -k -j4 -Otarget l1 fuzz-quick l2 c1 scanfont
scanfont:                                  # the editor's scan font vs HarfBuzz: every column of random rows
	@$(PY) readback/fontcheck.py
test-browser: l3
test-ui: l5
test-ui-smoke: l5-smoke
test-all: test l3 l5

clean:
	rm -rf $(B)
