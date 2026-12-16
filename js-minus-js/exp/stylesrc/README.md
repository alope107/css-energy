# The program's text straight into CSS (2026-12-16, branch `jmj-stylesrc`)

The question: can the program's text reach the CSS without the editor scan, by typing it into a contenteditable
`<style>` where a custom property holds it as a string? And can the CSS around it be hidden, so the user sees only JS?

Short answer: yes, and the gain is speed. A custom property can be **copied**: DOM text can't be, without script. With
each line in `--l`, CSS can draw the line 64 times, each copy in the readback font with its own `SCAN` column, and read
every column of every line **in one layout**, as the user types. The scan on the page reads one column per frame:
FizzBuzz's took ~1.5 s of a ~2.0 s Run → compiled (BENCHMARKS §21; `jmj-pump` makes it ~0.77×).
The cost is the editor: the hidden CSS can be reached with the keyboard, and JS's `'` and `\` collide with CSS strings.

## The demo

`python3 exp/stylesrc/build.py [prog.js] [out.xhtml]` writes `build/stylesrc.xhtml`. It has no script, and it isn't
wired to the compiler. `node exp/stylesrc/check.js` types into it like a user (9 checks).

- **The editor**: 24 lines, `<div class="ln"><style data-r="07">#r07{--l:'CODE</style></div>`, in one contenteditable `<div>`.
  - A sheet that ends inside a string has a whole string token, so a line needs only a start (`#r07{--l:'`), no end.
  - The start is pushed off the left edge: `text-indent: -10ch; overflow: clip`. A click at a line's start puts the
    caret after it (offset 10).
  - The `<style>`s are `display: inline` inside block `<div>`s. As blocks they hang Chrome when a Backspace joins them
    (see "Chrome bugs" below).
- **The readback**: row `k` has 64 slots.
  - Each slot draws `--l` with `SCAN` = column + 1, plus a sentinel `::after` whose advance is the column's code − 31 px.
  - An anchored box (`anchor-scope` per slot) takes the sentinel's width.
  - 95 `@container` width rules print the character.
  - `if(style())` on a registered `<string>` copy of `--l` flags a row whose `--l` isn't a string ("unread").
- **Measured** (`check.js`, forced style + layout in the page, Chromium 153):
  - all 24 lines decoded right (24/24);
  - one line edited: 10–13 ms;
  - all 24 lines at once: 80–118 ms.
- **The bare copies without the decoders** (`scope_probe.py` / `.js`, 10,000 unrelated elements in the page): all
  1,536 columns read right.
  - One line edited: 8.1 ms when its sheet sets `--l` on its own row (`#r07{…}`), 25.9 ms when every sheet sets
    `--l<k>` on `:root` (the whole page restyles).
  - All lines at once: 66 ms.

`check.js` output (2026-12-16):
```
PASS initial: 24/24 rows decoded = their text
PASS type at a line end / click at a line start, type / Home, type (the known trap) / Backspace mends it
PASS Backspace in the first column (the trap), Ctrl+Z / Home, Backspace: lines joined (marked)
PASS joined: row 4 unread, Ctrl+Z restores / Enter makes an unread line (marked)
cost: one line edited 10.0 ms (median of 40), every line at once 80.8 ms (style + layout, forced)
PASS 9/9
```

## What breaks, and what the page shows

| Action | What happens | Shown |
|---|---|---|
| `'` in the code | ends the line's string; the rest becomes tokens, so `--l` isn't a string | the row reads "unread" |
| `\n`, `\"` in a JS string | CSS takes the backslash (`\n` reads as `n`); the user would type `\\n` | the decoded row shows it |
| Enter | Chrome clones the line's `<style>`, attributes and all; the new line's sheet has no start | red (a second line with the same `data-r`, 24 `:has()` rules) |
| Backspace in the first column | deletes the hidden `'`; Ctrl+Z restores it | "unread" |
| Home (it goes before the start), then typing | breaks the start | "unread" |
| Home, then Backspace | joins the lines; Chrome turns the second `<style>` into spans and the start shows mid-line | orange, the row "unread"; Ctrl+Z restores |
| Select all, delete; pasting several lines | not tested; select-all surely removes every start | — |

**Only 24 rows**: lines are made in the HTML, not by typing. A 25th line can't be read.

## Integrating it (not done)

The compile chain reads `--ch<k>_<j>` (view-timeline registers fed by the scan's latch cells). Each register could take
its slot's sentinel width directly (`anchor-size()` into the register's box), with no latches and no sweep. Then:
- Run → compiled would lose the scan.
- The chain could even compile while the user types, with Run only starting the CPU.

Unmeasured so far: the register boxes (1,536 anchors; `jmj-console` found ~2 ms a pass for 1,280 anchor names), and
whether a restyle per keystroke disturbs the page's other parts. Live compiling would also cost a chain pass per edit.

## Angles that didn't work

- **One `<style>` for the whole program**: a newline inside a string makes a bad string, so the declaration is dropped.
  `\` before each newline continues the string, but the user would have to type it, and the value loses the line
  break.
- **The start on a hidden first line** (`#r07{--l:'\` + newline, `::first-line { font-size: 0 }`): the line still
  takes its height (two rows per line), and the caret lands in it. ArrowDown and End land there, and Enter there split
  the start off.
- **SVG `<use>` copies of editable SVG `<text>`** (DOM text, so no escaping): the copies do read with the font (SCAN 3
  read `i` of `print`). But Chrome doesn't edit SVG `<text>`, and an SVG element can't be an anchor, so CSS can't
  measure the copy.
- **CSS's tokenizer as the lexer**: `--src: { JS }` keeps the program as tokens (strings with `;` intact).
  - Nothing takes tokens apart: commas inside `var()` don't split a custom function's arguments
    (`--second(var(--a))` is invalid).
  - `style()` only tests equality.
  - The list properties that split values (`counter-reset`, `container-name`, …) take idents only.
- **`calc(var(--e))`** evaluates arithmetic with precedence, but numbers only.
- **`image-set(var(--src))`** sends the text as a URL. That's a server reading it, not CSS.

## Chrome bugs found (MREs in `../../../bugs/`)

- `chrome-var-unclosed-string.html`: Chrome substitutes `var()` of a value that ends in an unclosed string as text, so
  the string swallows what follows in the declaration (Chrome 153, 158, 161; Firefox and WebKit close it).
  - Here it meant the sentinel must be its own `::after`, not `content: var(--l) "\2058"`.
- `chrome-contenteditable-style-merge-hang.html`: Backspace joining block `<style>`s in a contenteditable hangs the
  renderer (153, 158, 161).
  - With a `<div>` after them, the lines join and the div is deleted (Chrome and WebKit).
