# riftlab level editor

An isometric, drag-and-drop level editor for riftlab, after Portal 2's Perpetual Testing Initiative editor. Like
the game, it is a page with **no JavaScript**. It shows the level as live JSON in the format of
[`levels/README.md`](../levels/README.md), which you copy into the build:

1. `make editor`, then open `out/editor.html` in Chrome (straight from the file is fine).
2. Build the level by dragging. Then click the **Level JSON** panel (one click selects all of it) and copy it.
3. Paste it into `css-fps/levels/<name>.json` and run `make out/<name>.html`. The first build bakes
   `levels/<name>.baked.json`, and past 8 blocks also `levels/<name>.cull.json`. Commit those with the level.

The page keeps no state across a reload, so the JSON is the save file. It can't open a level either: there's no
way to read a file without script.

## Using it

- **Add pieces:** drag a block (block, step, platform, wall) or a body (cube, ball) from the palette into the room.
  Blocks land on the floor at their type's size. A platform floats 120 up, and a wall is full height with portal
  sides. Bodies land on the floor or on a block's top.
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
- **Remove:** drag a piece onto the bin at the bottom of the palette, or use the inspector's Remove button.
- **View:** ⟲ ⟳ turn the room by 90°. The walls nearest you are cut away, as in PTI.

## Limits

The editor has fixed limits, on purpose:

- **Room:** the lab's room, 1120 × 1120 × 440.
- **Grid:** blocks snap to 40 across and 20 up, with footprints up to 560 × 560.
- **Piece counts:** at most 10 blocks, 4 cubes and 3 balls (all 50-unit cubes and 22-radius balls). Ten blocks fit
  the build's 8-slot limit unless they're packed tightly.
- **Snapping:** wall portals snap to 80 across and 40 up, and bodies dropped on a block top snap to 80.

## How it works

`gen.py`'s docstring has the details. In short:

- **Drag:** `:active` on the grabbed piece plus `:hover` on the grid cell under the pointer, read by `:has()` rules.
- **Memory:** every stored value is a registered custom property held by a `999999s` transition delay.
- **JSON panel:** real text. Every digit is ten spans and `if(style())` shows one, so the copy is plain JSON.

`node tools/editor.js` checks it with real mouse drags, pass/fail (~2 min).
