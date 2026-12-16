# riftlab level editor

An isometric, drag-and-drop level editor for riftlab (shown under the game's **{ Cascade }** logo), after Portal 2's
Perpetual Testing Initiative editor. Like the game, it is a page with **no JavaScript**. It shows the level live as
**Level CSS**: the level file, in the format of [`levels/README.md`](../levels/README.md), followed by an `#INI{…}`
rule, the start state the playtest page takes without a rebuild, blocks included.

1. Open it at https://css-fps.auberon.workers.dev/editor, or `make editor` and open `out/editor.html` in Chrome
   (straight from the file is fine).
2. Build the level by dragging. Then click the **Level CSS** panel (one click selects all of it) and copy it.
3. Try it: open the **playtest page** (the panel's link; https://css-fps.auberon.workers.dev/playtest, or `make playtest` and
   `out/playtest.html`). It opens on a start screen: paste it into the box and press **play** (the level shows behind
   the screen as soon as it's pasted). The blocks, the bodies, the portals and the facing all take the pasted values.
   Change the level in the editor, copy, then **◂ level** (top left) brings the start screen back: paste again, play.
4. To keep it as a level of its own, save it as `css-fps/levels/<name>.css` and run `make out/<name>.html`. The
   first build bakes `levels/<name>.baked.css`, and past 8 blocks also `levels/<name>.cull.txt`. Commit those with
   the level. That build has the fixed geometry's speed and lighting (the playtest page: ~1.1x the style cost, no
   baked block shadows). The lab (the published game) has no level CSS box.

The build reads the `lv-*` rules and skips `#INI`; the playtest page's level CSS box is the other way round. `#INI`
is the engine's start state (`src/gen.py`, "Scene start state"), which reset returns to; the start screen holds reset
until **play**, so the game starts from the paste. The level CSS box is a
`<style contenteditable="plaintext-only">` after the engine's styles, so the page applies whatever is pasted there:
the pasted `#INI` wins, and the `lv-*` rules match nothing. It carries the bodies' positions, the portals and the
facing, with the asleep counters and the shade values the build would compute, so it matches the `#INI` the build
writes for the same level, and every block slot (`--iB<k>on`, its corners, `--iB<k>p`): the playtest page
(`src/gen.py` with `RTB=10`, `docs/ARCHITECTURE.md` §3 "Runtime blocks") reads its 10 blocks from those, while a
built level's blocks are constants inside its engine. The editor's bodies are a fixed set (the player, 4 cubes, 3 balls, always in the room), so a body's
index in the engine is the same in every level it builds.

The page keeps no state across a reload, so the Level CSS is the save file. It can't open a level either: there's no
way to read a file without script.

## Using it

- **Add blocks:** drag a block (block, step, platform, wall) from the palette into the room. It lands on the floor at
  its type's size. A platform floats 120 up, and a wall is full height with portal sides.
- **Bodies:** the player (drawn as the game's rover, turned to its facing), up to 4 cubes and 3 balls. Drag them where
  they start: on the floor or on a block's top. A body's **Remove** button in the inspector, or dragging it onto the
  palette, takes it out (not the player); the palette's **Cube** and **Ball** tiles add one back where it's dropped
  (dimmed while all are in). A removed body leaves its `lv-body` out of the Level CSS, so the level built from it has
  one body fewer. Its `#INI` line takes it out of the playtest page too (`--iO<k>on: 0`: that page's engine has all
  eight bodies and parks, freezes and hides that one).
- **Select:** click a block, body or portal. The inspector (right) shows what it is, and a selected block shows its
  knobs:
  - **✥ move**: drag across the floor.
  - **▲ height**: drag up and down.
  - **◢ footprint**: drag the far corner.
  - **⇕ lift**: raises the bottom. That's how you make a platform float or stack a block on another.
- **Portals:** drag A (teal) and B (pink), the game's colours, across the floor and the visible walls.
- **Portal sides:** the inspector's button sets `--portal: 1` on the selected block. Faces that take portals are
  drawn as light panels and the rest as dark steel, as in the game. A top takes portals at 100 (x) × 160 (z) or
  more, and a side with portal sides on at 100 wide × 160 tall.
- **Facing:** select the player and pick one of the eight directions. 0 looks along −z, away from the start view.
- **Remove a block:** drag its ✥ knob onto **Remove** at the bottom of the palette, or use the inspector's Remove button.
- **Position and sizes:** the inspector's − and + set a selected block's X and Z (its min corner on the floor, in
  game units, 40 a step), width, depth, height and bottom a step at a time (what the ✥ and the knobs do by dragging).
- **View:** ⟲ ⟳ turn the room by 90°, always the shorter way round. The walls nearest you are cut away, as in PTI.

## On a phone or tablet

A finger can't drag here (a moving finger gives CSS no `:active` or `:hover`), so on a touch screen
(`@media (pointer: coarse)`) the editor is tap, then tap:

- **Pick** a piece: tap it in the room, or tap its name in the inspector's **Pick** row (balls and cubes are small
  under a finger): 1-10 the blocks, P the player, the cubes and balls by colour, A and B the portals.
- **Put** it: tap where it goes. A block centres on the tapped floor cell, a body lands on the floor or the block top
  tapped, a portal goes on the floor or wall tapped. It stays selected, so the next tap moves it again; **Done**
  deselects it (a tap on the floor doesn't, as a click does with a mouse).
- **Add a block or a body:** tap a palette tile: it lands in the middle of the room, selected. **Position and sizes:** the steppers (the
  knobs are hidden), or tap the block, then the floor. **Remove** (a block or a body): the inspector's button.
- **Level CSS:** the **Level CSS** button (top right) opens it; long-press the text to select all of it, then copy.

The room scales to fit its pane on any screen (never above full size). Upright on a phone the palette is a row under
the room and the inspector under that; sideways, the palette, room and inspector side by side; on both the Level CSS
is a drawer behind its button. Pinch to zoom in for finer taps.

## Limits

The editor has fixed limits, on purpose:

- **Room:** the lab's room, 1120 × 1120 × 440.
- **Grid:** blocks snap to 40 across and 20 up, with footprints up to 560 × 560.
- **Piece counts:** at most 10 blocks; always 4 cubes and 3 balls (50-unit cubes, 22-radius balls). Ten blocks fit
  the build's 8-slot limit unless they're packed tightly.
- **Snapping:** wall portals snap to 80 across and 40 up, and bodies dropped on a block top snap to 80.
- **The playtest page:** each body has 3 block slots, so a body within reach of more than 3 blocks at once (a tight
  stair of thin steps) passes through the extra ones; a level file's own build counts them and has no such limit.
  Nothing behind a portal on a block is hidden in the portal's window, and the blocks cast no baked shadows there.

## How it works

`gen.py`'s docstring has the details. In short:

- **Drag:** `:active` on the grabbed piece plus `:hover` on the grid cell under the pointer, read by `:has()` rules
  that set a few integer inputs (what's pressed, what's under the pointer, its cell).
- **Computation:** everything from those inputs is a [cssgraph](../../shared/py/cssgraph) program, like the game's.
- **Memory:** every stored value is a registered custom property held by a `999999s` transition delay.
- **Level CSS panel:** real text. Every digit is ten spans and `if(style())` shows one, so the copy is plain text.

`node tools/editor.js` checks it with real mouse drags, pass/fail (~2 min), and the view's turns. It also builds the
copied Level CSS as a level and checks its `#INI` against the one `src/gen.py` writes (built as the playtest page,
so the blocks' values too). `node tools/editor-touch.js` checks it on a phone, upright and sideways, with real taps
(~40 s). `node tools/playtest.js` (~1 min) pastes an edited level into the playtest page: a new block is drawn and a
cube rests on it, a moved block moves, and with its slot off the cube falls.
