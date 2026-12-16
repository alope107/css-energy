# d3.css

Data-driven charts in pure CSS (d3's scales, axes, shapes and layouts). `build.py` generates `d3.css` and the gallery
`index.html`; `README.md` explains every technique and its limits. Read it before changing the generator.

## Rules
- The pages contain **no JavaScript**. JS is fine in `tools/`.
- Chrome/Chromium only (typed `attr()`, anchor positioning, `if()`, `sibling-index()`, `clip-path: shape()`).
- Edit `build.py`, never `d3.css` or `index.html`: `make page` regenerates both, and both are committed (the library is
  the product).
- After a change: `make page`, then `make check` (pass/fail, ~5 s). In a worktree without node_modules:
  `NODE_PATH=/workspaces/css-energy/css-physics/node_modules make check`.
- Anchors that are absolutely positioned are only visible to boxes after them in tree order: axis elements come before
  the data, segments read the previous point's `::after`. A missing anchor falls back silently (to the raw extent),
  so check numbers with `tools/check.js`, not only by eye.
