# riftlab.css

A first-person physics sandbox in a static page with no JavaScript. Walk and jump around a room with platforms at
several heights, pick up its boxes and balls with a tractor gun and launch them, and open two portals with a rift gun:
boxes, balls and you pass through them, and each portal shows the room as seen from the other.

- **mouse**: the cursor aims, **click** fires where it points; the view turns toward the cursor whenever it is off
  the middle (a small dead zone there), faster toward the edges: left and right turn, up and down tilt
- **↑** walk, **↓** back, **← →** strafe; **Space** jump. The arrow keys scroll the page and the page reads its own
  scroll (only the last arrow pressed repeats, so no diagonals); Space holds the page's button `:active`
- **Enter** or the **wheel**: next gun (the wheel up: the previous one). Enter clicks the page's button, which toggles a
  popover CSS can see
- **touch screens**: two pads at once, the left walks and strafes, the right turns and looks up and down while pushed;
  jump, fire and swap-gun buttons; tap the bar at the top to pick a gun, tap anywhere else to fire there. Each pad is
  a range input swung between two poses every frame, so one finger gives x and y; Chrome merges every other kind of
  touch into one gesture
- **tractor**: click a body to hold it, click again to launch it
- **rift**: click a wall, floor or ceiling, or a platform's top, to open that portal (guns 2 and 3 are the two portals;
  a platform's side, or the narrow ledge, stops the shot). A portal never hangs off its surface: it slides to fit,
  clear of the platforms and of the other portal, or the shot fails

The physics is [css-physics](../css-physics/)'s rigid-body engine running in Chrome's style engine, with the player
as one of its bodies; the portals are holes in its contacts and a teleport on one extra solver level, and each
portal's view is the room drawn again with an off-axis perspective. How it works: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

Build: `make page` (in this directory), then open `out/riftlab.html` in Chrome. Test: `make smoke`.

Levels: the level editor is deployed beside the game at `/editor`; `make editor` builds it, `out/editor.html` (no JavaScript
either; [editor/README.md](editor/README.md)).
Its Level CSS goes in `levels/<name>.css`, or in the **level CSS** box (top left) of the playtest page, deployed at
`/playtest` (`make playtest`, `out/playtest.html`): a stylesheet the page applies as it's pasted, which sets the
blocks, and where the bodies, the portals and the facing start once you press reset. The lab has no such box.
