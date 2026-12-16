# polyfills

Pure-CSS polyfills: things pages usually do in script (format a number, add up a column, draw a chart, sort a
table, total a cart, score a quiz, count characters, run a clock), and CSS features that are proposed, abandoned, or
shipped in only some browsers. Each is one stylesheet: link it, then use it through custom properties (a class
where a selector can't be avoided). None of them uses JavaScript. Where a browser has the real feature, the file uses it (a `@supports` block marked
`/* native */`) and the fallback stays out of the way.

```html
<link rel="stylesheet" href="polyfills/src/corner-shape.css">
<div style="--corner-radius: 40px; --corner-shape: var(--squircle)">…</div>
```

Every file starts with a comment that says what it polyfills, how to use it, how it works, what it can't do, and
who did it before. The test suite (`make test`) runs each fallback in Chromium, Firefox and WebKit, with the native
block removed so the fallback runs even where the browser has the feature, and compares it with the native feature
or an independent reference where one exists.

Engines tested: Chromium 153, Firefox 157, WebKit 27.2 (Playwright), December 2026. Last run: 468/468 checks
with the native blocks stripped, 470/470 with them kept (13 and 11 skips, each with its reason: most are Firefox
rows past 2^24, where its 32-bit floats can't hold the number).
"Native" below means the engine has the real feature, so the file just turns it on.

## Index

### Numbers, data and forms

What a page usually does in script, in CSS. Each value is a custom property (`--datum`, `--format`, `--c2`…) that
any calc() can produce: a stepper's quantity times a price, a checked option's price, a server-written number.

| File | Does | Use | Fallback works in | Prior art |
|---|---|---|---|---|
| [format.css](src/format.css) | number formatting: grouping, decimals, padding, sign, compact (K M B T), prefix/suffix, locales en, de, fr, ch, in | `--format: 1234.5; --format-decimals: 2; --format-prefix: "$"` on any element (its ::before), `--format-after` for ::after | all; matches `Intl.NumberFormat` for every test row (Firefox: exact up to 2^24) | [Intl.NumberFormat](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Intl/NumberFormat) (JS); CSS counters print integers only |
| [reduce.css](src/reduce.css) | sum, count, average, max, min of values anywhere in a scope, as numbers | `.reduce` scope, `--datum` on each value, `<output class="reduce-sum"><i></i></output>` (`-avg`, `-count`, `-max`, `-min`), `--reduce-times` | all | `counter-increment` totals integers for display only; JS `reduce()` |
| [chart.css](src/chart.css) | column, bar, pie/donut and sparkline charts from raw values, with a 1-2-5 axis to a rounded maximum and value labels | `<ul class="chart-columns">` (`-bars`, `-pie`, `-spark`), `<li style="--datum: 1250">Jan<i></i></li>` | all | [Charts.css](https://chartscss.org/) (values pre-scaled to 0–1 by hand), [Chart.js](https://www.chartjs.org/), [d3 `scale.nice()`](https://d3js.org/d3-scale/linear#linear_nice) |
| [table.css](src/table.css) | sortable (click a header, again for descending), filterable table with formatted cells and column totals | `.table-data`, `--c2: 4.5` per row, header radios `value="2-up"`, `--filter-col/-min/-max`, `.reduce-*` in the footer | all | [DataTables](https://datatables.net/), [sorttable](https://www.kryogenix.org/code/browser/sorttable/) (JS) |
| [form.css](src/form.css) | − n + steppers from radios, and form values as numbers | `.stepper` of labelled radios → `--qty` on it and its parent (`--stepper-start`, `-step`); `--option` on a label → `--datum` while checked | all | one-off CSS radio steppers without the value |
| [quiz.css](src/quiz.css) | self-scoring quiz: score, percentage, letter grade, right/wrong feedback | `.quiz.reduce`, `class="correct"` on the right radio, `--quiz-points`, `.quiz-grade`, `--quiz-feedback: 1` | all | [counting checked boxes with counters](https://css-tricks.com/counting-with-css-counters-and-css-grid/) (the count only); [H5P](https://h5p.org/) (JS) |
| [reading-time.css](src/reading-time.css) | "N min read" and a word estimate from the article's laid-out size | `.reading` article, `.reading-time` / `.reading-words` outputs, `--reading-wpm` | all | [reading-time](https://www.npmjs.com/package/reading-time) (JS) |
| [char-count.css](src/char-count.css) | live character counter, red past the limit | `.char-count` around an input, `.char-count-n` / `.char-left`, `--char-max` | Chrome, Safari (needs `field-sizing`) | [bootstrap-maxlength](https://github.com/mimo84/bootstrap-maxlength) (JS); `maxlength` shows no count |
| [clock.css](src/clock.css) | running clock, "3 minutes ago", countdown, from a number the server writes | `.clock` + `--clock-time` (seconds since midnight), `.ago` + `--ago`, `.countdown` + `--countdown` | all | [timeago.js](https://timeago.org/), [GitHub relative-time-element](https://github.com/github/relative-time-element) (JS) |

`test/pages/cart.html` and `calculator.html` combine them: a cart with steppers, line totals, subtotal and tax; a
price configurator; a loan calculator (amortization with `exp()` and a series for ln(1+r), exact to the cent).

### Values and colour

| File | Polyfills | Use | Native | Fallback works in | Prior art |
|---|---|---|---|---|---|
| [random.css](src/random.css) | `random()`, `random-item()` (css-values-5) | `calc(-5deg + 10deg * var(--random))`, `--random-2..4`, `--random-item-2..6`; `.random-live` reseeds | Chrome (`random()`) | all with native `sibling-index()`, identical values in each | [kizu: tree counting and random](https://kizu.dev/tree-counting-and-random/) (mixes index and count only; this also mixes ancestors) |
| [functions.css](src/functions.css) | spec functions as `@function`s: `calc-mix()`, `media-progress()`, `container-progress()`, fluid type, `light-dark()` for any value, n-ary `color-mix()`, `image(color)`, `cross-fade()`, `contrast-color()`, `device-cmyk()`, OKHSL/OKHSV, Rec. 2100 PQ/linear, Jzazbz/JzCzhz | `width: --calc-mix(0.25, 100px, 300px)`, `color: --okhsl(29, 1, 0.57)` … | — | Chrome, Safari (`@function`) | none as CSS; [culori](https://culorijs.org/) and [color.js](https://colorjs.io/) in JS (used here as test references) |
| [color.css](src/color.css) | `color-contrast()` (dropped from css-color-6), `device-cmyk()`, a `color-scheme` flag | `--color-contrast-bg`, `-1..-4` → `--color-contrast`; `--device-cmyk: 0 81% 81% / 30%` → `--device-cmyk-color`; `--color-scheme-dark` | — | all | none in CSS for a candidate list; [Lea Verou's contrast-color() emulation](https://lea.verou.me/blog/2024/contrast-color/) picks black or white by a lightness threshold |

### Shape and text

| File | Polyfills | Use | Native | Fallback works in | Prior art |
|---|---|---|---|---|---|
| [corner-shape.css](src/corner-shape.css) | `corner-shape` / `superellipse()` | `--corner-radius`, `--corner-shape: var(--squircle)` (any K, keywords round, squircle, bevel, scoop, notch, square), per corner `--corner-tl-shape`… | Chrome, Safari | all; matches the analytic superellipse pixel for pixel | [Temani Afif: squircle with shape()](https://css-tip.com/squircle/) (one fixed squircle; this does any K per corner) |
| [overflow-clip-margin.css](src/overflow-clip-margin.css) | `overflow-clip-margin` (Safari lacks it) | `overflow: clip; --overflow-clip-margin: 10px` (+ `-box`, `--overflow-clip-radius`) | Chrome, Firefox | all | clip-path `inset()` with negative values |
| [initial-letter.css](src/initial-letter.css) | `initial-letter` (Firefox lacks it) | `--initial-letter: 3` on the paragraph | Chrome, Safari | all | float + font-size drop caps |

### Scroll

| File | Polyfills | Use | Native | Fallback works in | Prior art |
|---|---|---|---|---|---|
| [scroll-initial-target.css](src/scroll-initial-target.css) | `scroll-initial-target` | `--scroll-initial-target: nearest` | Chrome | all | `flex-direction: column-reverse` (end only) |
| [timeline-trigger.css](src/timeline-trigger.css) | scroll-triggered animations (`timeline-trigger`, `animation-trigger`) | `class="timeline-trigger"` → `--trigger-progress` (0→1, transitioned); or `--trigger-animation` with native | Chrome | Chrome, Safari (needs scroll-driven animations; elsewhere progress is 1) | [Robert Flack: scroll-triggered (JS)](https://flackr.github.io/web-demos/scroll-triggered/) |

## Techniques worth reusing

- **Inert universal rules**: a polyfill that sets a real property on every element (clip-path, border radius,
  scroll-snap alignment) builds the value in a helper custom property, which is guaranteed-invalid where the
  feature isn't used, and sets the property to `var(--_helper, revert-layer)` inside `@layer polyfill.<name>`. Where
  the feature is unused the rule reverts to the layers below it, so UA styles (a button's background), your own
  rules, and the other polyfills stay as they were. `test/cases/inert.js` links every file at once and checks that
  every computed property of plain elements is unchanged.
- **Alternating parity slots** (random): every element stores its value in slot A or B by depth parity, so a child
  can read its parent's slot without a cycle.
- **Colour lanes** (color-contrast): luminance comparisons and selects done with `color-mix()` and relative colour
  syntax, so the result is a colour without `if()`.
- **Transition latches** (timeline-trigger): a value that falls back after a press waits 10⁶ s, so it holds.
- **Layout as arithmetic** (reduce, chart): layout engines already add, take maxima and divide. An anchor chain
  adds: each value's ::after is an absolutely positioned box named `--_rs`, `anchor-size(--_rs width) + value` wide,
  so the last box is the sum wide and the count tall. A grid row takes the maximum of its items' min-heights and
  stretches them all to it. Flex items with `flex: <value> 1 0` divide the line by the total (pie slices).
- **Length → exact number**: a box as wide as a number has `100cqw` equal to it; `tan(atan2(100cqw, 1px))` turns
  it into a plain number. Firefox computes in 32-bit floats and `tan(atan2())` drifts at large ratios, so the
  conversion goes in three steps of at most 256 (`round(down, L, 65536px)`, then mod 65536 by 256, then mod 256).
- **Digits through counters** (format): a number becomes digit slots with `mod()` and `round()`, each slot a
  counter shown with a `fixed` counter style that maps 0–9 and "empty"; separators, sign and compact suffixes are
  more counter styles. Big values stay in unregistered custom properties: Chrome serializes a registered
  `<number>` passed through `var()` with 6 significant digits (1234567 → 1.23457e+06).
- **Value-carrying :has()** (form): `:where(:has(> .stepper > label:nth-child(k) > :checked)) { --qty: … }` turns a
  checked radio into a number on its ancestors, and `label:has(> input:checked) { --datum: var(--option) }` makes
  a checked option count in a reduce scope.

## Browser bugs found on the way

In [../bugs/](../bugs/): Chrome and WebKitGTK resolve `cap` and `ex` differently when `font-style` is declared
(`chrome-cap-ex-declared-font-style.html`, found by initial-letter.css). WebKit's matched-properties cache with
explicit `inherit` of registered properties (WebKit 321094) is worked around in initial-letter.css. Two more MREs
came from polyfills since removed (text-effects, scroll-state): `webkit-paint-order-drops-text-shadow.html` and
`chrome-scroll-state-animated-inherited-property.html`.

The number polyfills found more. New MREs: `webkit-style-query-pseudo-no-box.html` (a ::before whose content comes
only from a style query on its own element gets no box; format.css adds a WebKit-only unconditional rule),
`firefox-style-query-pseudo-not-created.html` (no ::before when the queried value arrives later by inheritance),
`firefox-anchor-size-not-updated.html` (a box sized only by anchor-size() keeps the anchor's old size; char-count's
output follows by its static position). Already reported, noted in `../bugs/README.md` and worked around: WebKit
325900 (`inherit` of a non-inherited registered property takes a cousin's value: format.css uses unregistered
inherited properties), WebKit 334736 (container units 0 in an anchor-sized container: reduce and chart query a child),
Chromium 590795368 (`100cqh` 0 when the height comes from min-height: chart queries a child), Firefox 2037742
(color-mix() percentage with atan2() of cqw dropped: char-count goes through a registered number), Chromium 40266999
(registered numbers keep 6 significant digits through var(): big values stay unregistered).

## Tests

`make setup` once, then `make test` (all cases, all engines, ~3 min) or `make test T=corner-shape` /
`ENGINES=firefox make test`. `NATIVE=1` keeps the native blocks, to check the native path. Each line is
`PASS`/`FAIL`/`SKIP engine/case/check: detail`; the last line is `PASS n/n` or `FAIL k of n: …`.
