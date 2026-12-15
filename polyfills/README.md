# polyfills

Pure-CSS polyfills for CSS features that are proposed, abandoned, or shipped in only some browsers. Each is one
stylesheet: link it, then use the feature through a custom property (a class where a selector can't be avoided).
None of them uses JavaScript. Where a browser has the real feature, the file uses it (a `@supports` block marked
`/* native */`) and the fallback stays out of the way.

```html
<link rel="stylesheet" href="polyfills/src/corner-shape.css">
<div style="--corner-radius: 40px; --corner-shape: var(--squircle)">…</div>
```

Every file starts with a comment that says what it polyfills, how to use it, how it works, what it can't do, and
who did it before. The test suite (`make test`) runs each fallback in Chromium, Firefox and WebKit, with the native
block removed so the fallback runs even where the browser has the feature, and compares it with the native feature
or an independent reference where one exists.

Engines tested: Chrome for Testing 158, Firefox 155, WebKit 26.6 (Playwright), December 2026. Last run: 419/419
checks with the native blocks stripped, 427/427 with them kept (13 and 8 skips, each with its reason).
"Native" below means the engine has the real feature, so the file just turns it on.

## Index

### Tree and values

| File | Polyfills | Use | Native | Fallback works in | Prior art |
|---|---|---|---|---|---|
| [sibling-index.css](src/sibling-index.css) | `sibling-index()`, `sibling-count()`, and `-of-type` versions | `var(--sibling-index)`, `--sibling-count`, `--sibling-index-of-type`, `--sibling-count-of-type` | Chrome, Firefox, Safari (not of-type) | all | [kizu: tree counting](https://kizu.dev/tree-counting-and-random/) uses ~2√N rules per value; this uses the Chinese remainder theorem (moduli 5·7·8·9: 29 rules up to 2520 siblings) |
| [child-count.css](src/child-count.css) | a child count on the parent (asked for alongside sibling-count) | `var(--child-count)` | — | all | — |
| [inherit.css](src/inherit.css) | `inherit()` (css-values-5) | `--depth: calc(var(--parent-depth, 0) + 1)`; built-in names depth, level, scale, hue; add your own from the template | Chrome behind a flag | all | [kizu: self-modifying variables](https://kizu.dev/self-modifying-variables/) (same alternating-container core) |
| [toggle.css](src/toggle.css) | `toggle()` (css-values-5, never shipped) | `--toggle: 3` on elements that cycle; `--toggle-index` 0…n−1 picks the value | — | all | — |
| [random.css](src/random.css) | `random()`, `random-item()` (css-values-5) | `calc(-5deg + 10deg * var(--random))`, `--random-2..4`, `--random-item-2..6`; `.random-live` reseeds | Chrome (`random()`) | all, identical values in each | [kizu: tree counting and random](https://kizu.dev/tree-counting-and-random/) (mixes index and count only; this also mixes ancestors) |
| [media.css](src/media.css) | media queries as values, `media-progress()`/`container-progress()` (removed from the spec in 2025), `@custom-media`-style breakpoint flags | `--media-dark`, `--media-reduced-motion`, `--media-md`… (0/1), `--viewport-width`, `--container-width` (numbers) | — | all | [Jane Ori: css-media-vars](https://github.com/propjockey/css-media-vars) (space toggles; these are numbers) |
| [functions.css](src/functions.css) | spec functions as `@function`s: `calc-mix()`, `media-progress()`, `container-progress()`, fluid type, `light-dark()` for any value, n-ary `color-mix()`, `image(color)`, `cross-fade()`, `contrast-color()`, `device-cmyk()`, OKHSL/OKHSV, Rec. 2100 PQ/linear, Jzazbz/JzCzhz | `width: --calc-mix(0.25, 100px, 300px)`, `color: --okhsl(29, 1, 0.57)` … | — | Chrome, Safari (`@function`) | none as CSS; [culori](https://culorijs.org/) and [color.js](https://colorjs.io/) in JS (used here as test references) |

### Colour

| File | Polyfills | Use | Native | Fallback works in | Prior art |
|---|---|---|---|---|---|
| [color.css](src/color.css) | `contrast-color()`, `color-contrast()` (dropped from css-color-6), `device-cmyk()`, a `color-scheme` flag | `--contrast-color-bg` → `--contrast-color`; `--color-contrast-bg`, `-1..-4` → `--color-contrast`; `--device-cmyk: 0 81% 81% / 30%` → `--device-cmyk-color`; `--color-scheme-dark` | Chrome, Firefox, Safari (`contrast-color`) | all; matches native `contrast-color` on 68/68 samples | [Lea Verou: contrast-color() today](https://lea.verou.me/blog/2024/contrast-color/) (lightness threshold; this uses WCAG luminance so it agrees with native) |

### Shape and paint

| File | Polyfills | Use | Native | Fallback works in | Prior art |
|---|---|---|---|---|---|
| [corner-shape.css](src/corner-shape.css) | `corner-shape` / `superellipse()` | `--corner-radius`, `--corner-shape: var(--squircle)` (any K, keywords round, squircle, bevel, scoop, notch, square), per corner `--corner-tl-shape`… | Chrome, Safari | all; matches the analytic superellipse pixel for pixel | [Temani Afif: squircle with shape()](https://css-tip.com/squircle/) (one fixed squircle; this does any K per corner) |
| [border-area.css](src/border-area.css) | `background-clip: border-area` | `--border-area: linear-gradient(…)`, `--border-area-fill` | Chrome, Safari | all | the padding-box/border-box double background (gradient borders) |
| [overflow-clip-margin.css](src/overflow-clip-margin.css) | `overflow-clip-margin` (Safari lacks it) | `overflow: clip; --overflow-clip-margin: 10px` (+ `-box`, `--overflow-clip-radius`) | Chrome, Firefox | all | clip-path `inset()` with negative values |
| [gap-rules.css](src/gap-rules.css) | gap decorations (`row-rule`, `rule`) | `class="gap-rules"` + `--gap`, `--rule-width`, `--rule-style`, `--rule-color` | Chrome | all (WebKit: not with container padding) | the background-through-the-gap trick |
| [text-effects.css](src/text-effects.css) | `text-shadow` spread (dropped), outside `text-stroke` / `stroke-align` | `--text-shadow-spread`, `-color`, `-blur`, `-x`, `-y`; `--text-stroke-width`, `--text-stroke-color` | — | all | many-shadow outlines (folklore); `paint-order` stroke |
| [shape-inside.css](src/shape-inside.css) | `shape-inside: ellipse()/circle()` (css-shapes-2, never shipped) | `class="shape-inside"` with one child; `--shape-inside-padding` | — | all | the two-float `shape-outside` trick |

### Layout and text

| File | Polyfills | Use | Native | Fallback works in | Prior art |
|---|---|---|---|---|---|
| [margin-trim.css](src/margin-trim.css) | `margin-trim` (Safari; Chrome in block containers only) | `--margin-trim: block` (block-start, block-end, inline…, all) | partial: the fallback stays on everywhere | all | `:first-child` / `:last-child` resets |
| [initial-letter.css](src/initial-letter.css) | `initial-letter` (Firefox lacks it) | `--initial-letter: 3` on the paragraph | Chrome, Safari | all | float + font-size drop caps |
| [line-clamp.css](src/line-clamp.css) | standard `line-clamp`, `block-ellipsis` with a custom string | `--line-clamp: 3`, `--block-ellipsis: "… more"` | `-webkit-line-clamp` everywhere; the string nowhere | all (string always shown in Firefox) | float-based "read more" ellipsis (Mobify 2012) |
| [sizing.css](src/sizing.css) | `block-step-size`/`-align`, `fit-content(<length>)` for width, `stretch` | `--block-step-size: 24px`; `--fit-content: 20em`; `class="stretch"` | `stretch`: Chrome, Safari | block-step: Chrome only (needs `calc-size()`); rest all | — |
| [masonry.css](src/masonry.css) | masonry / `display: grid-lanes` | `class="masonry"`, `--masonry-columns`, `--masonry-gap` | Safari 26 | all (column order, not row order) | [WebKit: Grid Lanes](https://webkit.org/blog/17660/introducing-css-grid-lanes/); multi-column masonry |
| [expand.css](src/expand.css) | `interpolate-size` / transitions to `height: auto` | `class="expand"` with one child; `--expanded: 1` on an ancestor | Chrome | all | [Stefan Judis: grid 0fr/1fr](https://www.stefanjudis.com/snippets/how-to-animate-height-with-css-grid/) |

### Scroll and state

| File | Polyfills | Use | Native | Fallback works in | Prior art |
|---|---|---|---|---|---|
| [scroll-state.css](src/scroll-state.css) | `@container scroll-state(scrollable: …)` (Firefox and Safari parse it but never match) | `class="scroll-state"` → `--scrollable-top/bottom/left/right/x/y` | Chrome | Chrome, Safari (needs scroll-driven animations) | [Bramus: detect if an element can scroll](https://www.bram.us/2023/09/16/solved-by-css-scroll-driven-animations-detect-if-an-element-can-scroll-or-not/) |
| [scroll-initial-target.css](src/scroll-initial-target.css) | `scroll-initial-target` | `--scroll-initial-target: nearest` | Chrome | all | `flex-direction: column-reverse` (end only) |
| [timeline-trigger.css](src/timeline-trigger.css) | scroll-triggered animations (`timeline-trigger`, `animation-trigger`) | `class="timeline-trigger"` → `--trigger-progress` (0→1, transitioned); or `--trigger-animation` with native | Chrome | Chrome, Safari (needs scroll-driven animations; elsewhere progress is 1) | [Robert Flack: scroll-triggered (JS)](https://flackr.github.io/web-demos/scroll-triggered/) |
| [toggles.css](src/toggles.css) | CSS Toggles (Atkins/Suzanne 2022, abandoned) | `.toggle-root`, `.toggle-trigger[data-toggle="1"]`, `--toggle-state`, `.toggle-when-1` | — | all (keyboard Space: not Firefox) | [OddBird css-toggles (JS, archived)](https://github.com/oddbird/css-toggles) |

## Techniques worth reusing

- **Inert universal rules**: a polyfill that sets a real property on every element (background, clip-path,
  border radius, block-size) builds the value in a helper custom property, which is guaranteed-invalid where the
  feature isn't used, and sets the property to `var(--_helper, revert-layer)` inside `@layer polyfill.<name>`. Where
  the feature is unused the rule reverts to the layers below it, so UA styles (a button's background), your own
  rules, and the other polyfills stay as they were. `test/cases/inert.js` links every file at once and checks that
  every computed property of plain elements is unchanged.
- **CRT counting** (sibling-index): an index is fixed by its remainders mod a few coprime numbers, each one
  `:nth-child(mn+r)` rule; the value is rebuilt with `mod()`.
- **Alternating parity slots** (inherit, toggle, random): every element stores its value in slot A or B by depth
  parity, so a child can read its parent's slot without a cycle.
- **f32-safe length → number** (media): `tan(atan2(x, 1024px)) * 1024` stays accurate in Firefox's 32-bit maths.
- **Colour lanes** (color-contrast): luminance comparisons and selects done with `color-mix()` and relative colour
  syntax, so the result is a colour without `if()`.
- **Transition latches** (toggles, timeline-trigger): a value that falls back after a press waits 10⁶ s, so it holds.
- **Scroll-driven detectors** (scroll-state, line-clamp): an animation on `scroll(self)` is active only when there
  is overflow.

## Browser bugs found on the way

In [../bugs/](../bugs/): WebKit drops `text-shadow` under `paint-order: stroke`
(`webkit-paint-order-drops-text-shadow.html`); Chrome's native `scroll-state()` stops updating under an animated
inherited property (`chrome-scroll-state-animated-inherited-property.html`). Others are worked around and noted in
the file that hit them: WebKit's matched-properties cache with explicit `inherit` of registered properties (WebKit
321094), WebKit keeping margins at column breaks (WebKit 104944, 242313).

## Tests

`make setup` once, then `make test` (all cases, all engines, ~3 min) or `make test T=corner-shape` /
`ENGINES=firefox make test`. `NATIVE=1` keeps the native blocks, to check the native path. Each line is
`PASS`/`FAIL`/`SKIP engine/case/check: detail`; the last line is `PASS n/n` or `FAIL k of n: …`.
