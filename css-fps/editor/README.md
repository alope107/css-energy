# riftlab level editor

An isometric, drag-and-drop level editor for riftlab (shown under the game's **{ Cascade }** logo), after Portal 2's
Perpetual Testing Initiative editor. Like the game, it is a page with **no JavaScript**. It shows the level live as
**Level CSS**: the level file, in the format of [`levels/README.md`](../levels/README.md), followed by an `#INI{…}`
rule, the start state a built game takes without a rebuild.

1. `make editor`, then open `out/editor.html` in Chrome (straight from the file is fine).
2. Build the level by dragging. Then click the **Level CSS** panel (one click selects all of it) and copy it.
3. Save it as `css-fps/levels/<name>.css` and run `make out/<name>.html`. The first build bakes
   `levels/<name>.baked.css`, and past 8 blocks also `levels/<name>.cull.txt`. Commit those with the level.
4. Then, to try other starts without rebuilding, move the bodies, the portals or the facing in the editor and copy the
   panel again. In the game, open **level CSS** (top left), paste it there and press **reset**.

The build reads the `lv-*` rules and skips `#INI`; the game's level CSS box is the other way round. `#INI` is the
engine's start state (`src/gen.py`, "Scene start state"), which reset returns to. The game's level CSS box is a
`<style contenteditable="plaintext-only">` after the engine's styles, so the page applies whatever is pasted there:
the pasted `#INI` wins, and the `lv-*` rules match nothing. It carries the bodies' positions, the portals and the
facing, with the asleep counters and the shade values the build would compute, so it matches the `#INI` the build
writes for the same level. It can't carry blocks: they're constants inside the engine, so blocks need a rebuild. For
the same reason the editor's bodies are a fixed set (the player, 4 cubes, 3 balls, always in the room), so a body's
index in the engine is the same in every level it builds.

The page keeps no state across a reload, so the Level CSS is the save file. It can't open a level either: there's no
way to read a file without script.

## Using it

- **Add blocks:** drag a block (block, step, platform, wall) from the palette into the room. It lands on the floor at
  its type's size. A platform floats 120 up, and a wall is full height with portal sides.
- **Bodies:** the player, 4 cubes and 3 balls are always in the room. Drag them where they start: on the floor or on
  a block's top.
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
- **Sizes:** the inspector's − and + set a selected block's width, depth, height and bottom a step at a time (what
  the knobs do by dragging).
- **View:** ⟲ ⟳ turn the room by 90°, always the shorter way round. The walls nearest you are cut away, as in PTI.

## On a phone or tablet

A finger can't drag here (a moving finger gives CSS no `:active` or `:hover`), so on a touch screen
(`@media (pointer: coarse)`) the editor is tap, then tap:

- **Pick** a piece: tap it in the room, or tap its name in the inspector's **Pick** row (balls and cubes are small
  under a finger): 1-10 the blocks, P the player, the cubes and balls by colour, A and B the portals.
- **Put** it: tap where it goes. A block centres on the tapped floor cell, a body lands on the floor or the block top
  tapped, a portal goes on the floor or wall tapped. It stays selected, so the next tap moves it again; **Done**
  deselects it (a tap on the floor doesn't, as a click does with a mouse).
- **Add a block:** tap a palette tile: it lands in the middle of the room, selected. **Sizes:** the steppers (the knobs
  are hidden). **Remove:** the inspector's button.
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

## How it works

`gen.py`'s docstring has the details. In short:

- **Drag:** `:active` on the grabbed piece plus `:hover` on the grid cell under the pointer, read by `:has()` rules
  that set a few integer inputs (what's pressed, what's under the pointer, its cell).
- **Computation:** everything from those inputs is a [cssgraph](../../shared/py/cssgraph) program, like the game's.
- **Memory:** every stored value is a registered custom property held by a `999999s` transition delay.
- **Level CSS panel:** real text. Every digit is ten spans and `if(style())` shows one, so the copy is plain text.

`node tools/editor.js` checks it with real mouse drags, pass/fail (~2 min), and the view's turns.
`node tools/editor-touch.js` checks it on a phone, upright and sideways, with real taps (~40 s). It also builds the
copied Level CSS as a level and checks its `#INI` against the one `src/gen.py` writes.
