# css-energy

Four experiments in computing inside Chrome's rendering pipeline, with no script on the page.

| Project | What it is |
|---|---|
| [css-physics/](css-physics/) | rigid3d.css: a 3D rigid-body physics engine run by the style engine (custom properties gated by `@container` queries) |
| [js-minus-js/](js-minus-js/) | JavaScript compiled by a stylesheet and executed by a GSUB "CPU" font while Chrome shapes text |
| [paint/](paint/) | Dictionary Paint: a 16-colour canvas whose pixels persist across reloads and restarts in Chrome's compression-dictionary store, written and read by CSS-initiated loads |
| [css-fps/](css-fps/) | riftlab.css: a first-person physics sandbox (tractor gun, rift gun with portals) on css-physics's solver |

[COMPARISON.md](COMPARISON.md) compares their techniques and lists what each could borrow from the others.

[shared/](shared/) holds the test and profiling harness code the projects use (browser profiles, tracing, A/B timing,
motion checks, freezing, ablation). [engine/](engine/) re-checks the Chrome behaviour css-physics and js-minus-js
depend on (`make engine-check`, `make engine-costs`). [bugs/](bugs/) holds minimal reproductions of browser bugs the
projects ran into, [deploy/](deploy/) the Cloudflare Workers deploy, and [survey/](survey/) the early survey of the
browser primitives and Chromium's source.

Setup, once per checkout: `make setup` (each project's locked npm packages and the Python ones; the devcontainer image
has the browsers). `make` alone lists a Makefile's targets, here and in each project.
