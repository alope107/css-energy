# riftlab level editor

An isometric, drag-and-drop level editor for riftlab, after Portal 2's Perpetual Testing Initiative editor. Like
the game, it is a page with **no JavaScript**. It shows the level live in two forms: as JSON in the format of
[`levels/README.md`](../levels/README.md), for the build, and as **Game CSS**, the start state a built game takes
without a rebuild:

1. `make editor`, then open `out/editor.html` in Chrome (straight from the file is fine).
2. Build the level by dragging. Then click the **Level JSON** panel (one click selects all of it) and copy it.
3. Paste it into `css-fps/levels/<name>.json` and run `make out/<name>.html`. The first build bakes
   `levels/<name>.baked.json`, and past 8 blocks also `levels/<name>.cull.json`. Commit those with the level.
4. Then, to try other starts without rebuilding, move the bodies, the portals or the facing in the editor and copy
   the **Game CSS** tab. In the game, open **level CSS** (top left), paste it there and press **reset**.

The Game CSS is an `#INI{…}` rule: the engine's start state (`src/gen.py`, "Scene start state"), which reset returns
to. The game's level CSS box is a `<style contenteditable="plaintext-only">` after the engine's styles, so the page
applies whatever is pasted there and a pasted `#INI` wins. It carries the bodies' positions, the portals and the
facing, with the asleep counters and the shade values the build would compute, so it matches the `#INI` the build
writes for the same JSON. It can't carry blocks: they're constants inside the engine, so blocks need a rebuild.
For the same reason the editor's bodies are a fixed set (the player, 4 cubes, 3 balls, always in the room), so a
body's index in the engine is the same in every level it builds.

The page keeps no state across a reload, so the JSON is the save file. It can't open a level either: there's no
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
- **Portals:** drag A (blue) and B (orange) across the floor and the visible walls.
- **Portal sides:** the inspector's button sets `"portal": true` on the selected block. Faces that take portals are
  drawn as light panels and the rest as dark steel, as in the game. A top takes portals at 100 (x) × 160 (z) or
  more, and a side with portal sides on at 100 wide × 160 tall.
- **Facing:** select the player and pick one of the eight directions. 0 looks along −z, away from the start view.
- **Remove a block:** drag its ✥ knob onto the bin at the bottom of the palette, or use the inspector's Remove button.
- **View:** ⟲ ⟳ turn the room by 90°. The walls nearest you are cut away, as in PTI.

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
- **JSON and Game CSS panels:** real text. Every digit is ten spans and `if(style())` shows one, so the copy is plain
  text.

`node tools/editor.js` checks it with real mouse drags, pass/fail (~2 min). It also checks the Game CSS against the
`#INI` that `src/gen.py` writes for the same JSON.
