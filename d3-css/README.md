# d3.css

Data-driven charts in pure CSS. The data sits in HTML attributes and one stylesheet does what d3's modules do:
it finds extents, rounds domains to nice numbers, scales, prints ticks, draws axes, lines, areas and arcs, and lays out
partitions and trees. No script runs. `index.html` is the gallery; `build.py` writes both `d3.css` and the gallery.

```html
<link rel="stylesheet" href="d3.css">
<figure class="d3 bar">
  <div class="axis y"></div>          <!-- optional: a nice domain and ticks; must come before the data -->
  <ol>
    <li data-v="12" data-label="Mon"></li>
    <li data-v="19" data-label="Tue"></li>
  </ol>
</figure>
```

Chrome/Chromium 138+ only (typed `attr()`, anchor positioning, `if()`, `sibling-index()`, `clip-path: shape()`).

## Charts

| Class | d3 analogue | Markup |
|---|---|---|
| `bar` | `scaleBand`, `scaleLinear().nice()`, `axisLeft` | `ol > li[data-v][data-label]` |
| `line`, `area` (+ `dots`) | `d3.line`, `d3.area` | one `ol` per series; `li[data-v]`, optional `data-x` (default: the index) |
| `scatter` | two linear scales | `li[data-x][data-v]`, `.axis.x` and `.axis.y` |
| `pie`, `pie donut` | `d3.pie`, `d3.arc` | `li[data-v][data-label] > i` (the `i` is needed: see below) |
| `icicle` | `d3.partition` | nested `ol > li`; leaves carry `data-v`, parents only `data-label` (sums are computed) |
| `tree` | `d3.tree`, `d3.linkVertical` | nested `ul > li > span` |
| `calendar` | `scaleSequential` | 365 `li[data-v]`, `--start` = weekday of the first day (0 = Sunday) |

Knobs (custom properties on the figure): `--height`, `--ticks` (5), margins `--mt --mr --mb --ml`, `--unit` (below),
colours `--c1`…`--c8` and `--surface`, `--ink`, `--grid`. Transitions: a checked `input.d3-v2` (or `d3-v3`) before the
figure swaps every `data-v` for `data-v2`; `input.d3-sort` sorts a bar chart.

## How it works

Every technique turns layout into numbers, because layout is the only part of CSS that aggregates across elements.

- **Extent (`d3.max`).** The data list is laid out, invisible, as a ruler: every `li` is `--v × --unit` tall (and
  `--x × --unit` wide), all stacked in one grid cell. The figure's `::before` stretches over that cell, so its size is the
  max, and every mark reads it with `anchor-size(--d3-ext height)`. A length divided by `--unit` is a number again
  (typed arithmetic in `calc()`).
- **Nice domain and ticks (`scale.nice()`, `ticks()`).** `.axis.y` is absolutely positioned with
  `height: round(up, max, step) × --unit`, where step is d3's `tickIncrement` written with `log()`, `pow()` and
  `sign()`. Marks read that height as their domain. The axis is also a size container, so its pseudo-elements read the
  domain with `100cqh` into registered properties and print the labels with counters. The labels are a column of lines
  whose `line-height` is the tick spacing, with k/M/B suffixes and up to 2 decimals picked by `if()`.
- **Bars (`scaleBand`).** The `ol` is a flex row as wide as the plot, so each `li` is a band. `::before` is the bar,
  placed on its band with `anchor()` and `ph × v / domain` tall. `order` sorts it.
- **Lines.** Each `li::after` is a hover band centred on its point. The next point's `::before` finds it as the last
  absolutely positioned `--d3-pt` before it in tree order, and its box spans from the previous point minus the plot
  height to this point plus the plot height. In that box the two points sit at `(0, ph)` and `(100%, 100% − ph)`
  whatever the scale, symmetric about the centre. So a background tile centred in the box and scaled ×1000 about it has
  the segment as its diagonal, and a magic-corner gradient (`to top right` falling, `to bottom right` rising; the wrong
  one has a negative size and disappears) draws it with an even width.
- **Areas.** The same box, with a `clip-path` polygon down to its bottom and the list clipped at the plot's baseline.
- **Pie.** The `ol` is a flex row of `li` as wide as their values: the row is the total, each `li` starts at the
  running sum. The `<i>` is a size container stretched from the row's start to its `li`'s start (`anchor()`) and as tall
  as the row (`anchor-size()`), so `100cqw / 100cqh` is the slice's start angle. Its `::before` is the arc
  (`clip-path: shape()` with two `arc` commands per edge); its `::after` is the label, with the percentage in a counter.
  The extra element is needed because a container can't be a pseudo-element, and nothing else measures where an element
  starts.
- **Partition.** A leaf is `v × --unit` wide and a parent is as wide as its row of children (max-content = the sum).
  Every row overflows the figure, and flex-shrink is proportional to the flex basis, so all widths scale by one
  factor and stay proportional to subtree sums. `--unit` must be large enough that the sum overflows (default 1000px).
- **Tree.** Flex centres each parent over its children. A link is the child's `li::before`, from its parent's link box
  (the last `--d3-l<depth−1>` before it) to its own node. Its box puts the parent at `(K, 0)` and the child at
  `(100% − K, 100%)`, and a `shape()` cubic is the `linkVertical` curve.
- **Colour scale.** A day square is a 20000px-long ramp gradient whose box width is `G × (1 − v/domain)`, so the part
  that shows through the clipped first 11px is the ramp at `v/domain`.

## Limits

- Domains start at 0; no negative values.
- `--unit` scales the ruler: keep max × unit within about 1–100000px (layout has 1/64px precision and a ~33M px cap).
- An axis must come before the data in the markup (an absolutely positioned anchor is only visible to boxes after it).
- At most 16 tick labels; dense `--ticks` on a short chart overlap.
- A segment's tooltip is the last series' on top; the hover band's tooltip flips left for the last 3 points only.

## Files

`build.py` generates `d3.css` and `index.html` (labelled CSS: `python3 ../shared/py/csslabel.py d3.css`).
`tools/check.js` compares the gallery's geometry with what d3 computes (nice domains, tick counters, bar heights,
segment chaining, scatter positions, pie angles, partition widths, tree links, calendar colours, the `data-v2`
transition, sorting, a 480px page): `make check`.
