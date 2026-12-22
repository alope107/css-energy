# Prior art: state kept in layout, read back by view timelines

The register trick css-physics and js-minus-js share (COMPARISON.md, first row): a computed value sets a subject's
`top`/`left` in a large scroller, its `view-timeline` progress drives `@keyframes` that set a registered property,
and that property is the next state. The loop goes through layout, so no `var()` cycle; Chrome re-runs style and
layout when timelines are stale, so two steps per frame, self-clocked. Survey of 2026-12-21 (web search; Jane Ori's
entry checked against her CodePen's CSS).

## Closest: the loop itself

- **Jane Ori, "100% CSS: Fetch and Exfiltrate 512 bits of Server-Generated Data Embedded in an Animated SVG"**
  (dev.to, 2025-01-17,
  <https://dev.to/janeori/100-css-fetch-and-exfiltrate-512-bits-of-server-generated-data-embedded-in-an-animated-svg-5aad>).
  An "automatic CPU Hack" with no hover. In the pen's CSS:
  - **The phase register is the loop.** `.cpu-phase-cycle-request0r::before` has `width: calc(25px *
    var(--cpu-next-phase))` in a 100px `overflow: hidden` box and `view-timeline: --xfl-cpu-phase inline`; the
    container hoists it with `timeline-scope` and animates `@keyframes --xfl-cpu-phase { 0% {4} 100% {0} }` into an
    `<integer>` `@property`; `@container style(--xfl-cpu-phase: n)` rules compute the next phase (0 → 1 → 2 → 3 → 4
    → 0).
  - **Two registers on one subject.** A 1px `::after` in a 100,000 px scroller: `left` = next data type, `top` = next
    data value (held or replaced depending on the phase), read back by `view-timeline: --xfl-data-type inline,
    --xfl-data-value block`, both `<integer>`s. This is css-physics's `top`/`left` pair.
  - **Differences.** The 32 data words, length and checksum are CPU Hack capture/hoist animations gated by
    `animation-play-state` per phase, not layout registers; layout holds 3 values (phase, type, value) plus a
    measured input (the SVG's height). One CPU frame is 4–5 render frames (article). Its comment notes a 22-bit sum
    "lost accuracy", split in halves of ≤ 11 bits.

  **Credit her for the self-advancing view-timeline loop and for two registers per subject.**
- Her earlier **"Getting your IP address with CSS…"** (2025-01-06) measures an image once with view timelines; state
  between steps is the CPU Hack. **"Expert CSS: The CPU Hack"** (2023) is the paused-animation latch it builds on.

## Parallel work: Shubham Patil, GPT-2 in CSS

<https://shubhampatil.dev/blog/gpt2-css> (published 2026-11-06), source <https://github.com/ShubhamPatilsd/gpt2-in-css>
(first commit 2026-08-24; dates below from its commits and its `audit/2026-10-02/` files). Independent, and earlier
than this repo (2026-10-12; the projects' chat work before that isn't dated here). Shares several primitives:

- **View-timeline readback** (from 2026-08-29): a glyph at a 100 px scroller's edge, `width = 100/progress − 100`,
  `timeline-scope` gathering thousands of readbacks onto one element.
- **A self-clocked pass counter**: the last stage's width also encodes "pass P", read back, and the controller sets
  `--pass` to P + 1: the layout → timeline → next value loop.
- **Long-delay transition latches** (24 h) holding the KV cache, as the 1,000,000 s latch cells here.
- **Glyph advance = the value**, read with `anchor-size()` into a size container and `100cqi` (2026-08-25).
- **Typed input with no script**: a `<style contenteditable="plaintext-only">` makes the prompt a `<string>`
  property; a GSUB BPE tokenizer font with one feature per position (`p000`–`p003`) keeps one token, whose advance
  is its id. Up to 4 tokens of printable ASCII.

Differences:

| | gpt2-in-css | css-energy |
|---|---|---|
| What runs | one compiled model (weights as HVAR deltas: the shaper does the matmuls), 12 layers a token | programmable machines: a CPU with an ISA, a compiler in CSS, RAM, cache, GC, REPL (js-minus-js); an open-ended solver (css-physics) |
| Loops | finite: token slots declared in advance (its audit: "generation is finite") | unbounded |
| Sequencing | SVG SMIL latches (`animationend` → `<set>` a class, seen by `:has(.done)`), `content-visibility` gates; 85 frames a token (2026-09-18 demo) | pure CSS: the register loop is the clock, 2 steps a frame (stale-timeline re-run) |
| Timelines | transport between stages; its own analysis recommends container-unit or `1ch` readbacks instead | the persistent register file, rewritten every pass; costed per register (`shared/exp/regs/`) |
| Text input | one string property, 4 BPE tokens, position by font feature | DOM text of a multi-line editor (24 × 64), column by a variable axis through GSUB `FeatureVariations`, GPOS-cancelled sentinel, a column a frame |
| Compute | in the font shaper | `calc()` (the GSUB CPU was removed 2026-10-19) |
| Not present there | | persistence across reloads (paint), network from CSS (modems, node.css), text read through line heights |

**Credit it as parallel work for the readback, the pass loop, the latches and glyph-width readback.**

## Halves of the loop, no feedback

- **Johannes Odland, "Scroll-persisted State"** (2023-06-18,
  <https://johannesodland.github.io/2023/06/18/scroll-persisted-state.html>): a scroll position holds state, written
  by scroll-snap, read by a view timeline into a custom property. No read value drives a later write; no computation.
- **Temani Afif, "How to Get the Width/Height of Any Element in Only CSS"** (Frontend Masters, 2024-07-25): layout →
  number through a view timeline. Read only.
- **Roman Komarov (kizu.dev), "Position-Driven Styles", "Scroll-Driven State Transfer"** (2023): layout and
  element state into custom properties through scroll-driven animations. Read only.

## The browser behaviour, documented but not used to compute

- **csswg-drafts #8694** (Robert Flack, 2023-04): a ViewTimeline subject that moves or resizes needs an extra
  style/layout pass in the same frame. This is where the second step per frame comes from.
- **csswg-drafts #13543** (Mozilla, 2026-02): keyframes that change their own view progress can oscillate in all
  three engines; treated as a glitch (Bramus: expected, like a size change on hover).
- **csswg-drafts #12120** (2025-04): when stale timelines update is unclear in the spec; Firefox's implementation is
  Bugzilla 2006258.

## Not prior art for this trick

- **Lyra Rebane, x86CSS** (2026-02, <https://lyra.horse/x86css/>): clock from an animation plus style container
  queries, on the CPU Hack. No write-up on lyra.horse/blog as of the survey date.

## What none of these do (as far as the survey found)

Layout + view timelines as the whole register file and the clock (no CPU Hack latches, no SMIL) of a general-purpose
machine that loops without bound: hundreds of registers, two
steps per frame from the stale-timeline re-run, unclamped offsets with `fill-mode: both`, and the precision limits
measured (`var()`'s 6 significant digits, animated `<integer>`s crossing exactly, 29 bits per timeline;
`shared/exp/regs/pack/REPORT.md`).
