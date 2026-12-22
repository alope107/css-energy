# css-energy

Four experiments in computing inside Chrome's rendering pipeline, with no script on the page.

| Project | What it is |
|---|---|
| [css-physics/](css-physics/) | rigid3d.css: a 3D rigid-body physics engine run by the style engine (custom properties gated by `@container` queries) |
| [js-minus-js/](js-minus-js/) | JavaScript compiled by a stylesheet and run by a register machine made of style rules, a chain of instructions per layout pass |
| [paint/](paint/) | Dictionary Paint: a 16-colour canvas whose pixels persist across reloads and restarts in Chrome's compression-dictionary store, written and read by CSS-initiated loads |
| [css-fps/](css-fps/) | { Cascade }: a first-person physics sandbox (tractor gun, rift gun with portals) on css-physics's solver |

[COMPARISON.md](COMPARISON.md) compares their techniques and lists what each could borrow from the others.
[BROWSERS.md](BROWSERS.md) lists the browser-specific fallbacks, workarounds and optimizations.
[PRIOR_ART.md](PRIOR_ART.md) lists earlier published work on the shared register trick (state in layout, read back by
view timelines): closest Jane Ori's 2025 automatic CPU Hack; Shubham Patil's GPT-2 in CSS as parallel work.

[shared/](shared/) holds the test and profiling harness code the projects use (browser profiles, tracing, A/B timing,
motion checks, freezing, ablation, checks as make targets) and `cssgraph`, the Python library the generators write CSS
with. [engine/](engine/) re-checks the Chrome behaviour css-physics and js-minus-js
depend on (`make engine-check`, `make engine-costs`). [bugs/](bugs/) holds minimal reproductions of browser bugs the
projects ran into, [deploy/](deploy/) the Cloudflare Workers deploy, and [survey/](survey/) the October 2026 survey of
the browser primitives and Chromium's source (Chrome 153).

Setup, once per checkout: `make setup` (each project's locked npm packages and the Python ones; the devcontainer image
has the browsers). `make` alone lists a Makefile's targets, here and in each project.
