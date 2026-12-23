# { Cascade }

A first-person physics sandbox in a static page with no JavaScript. Walk around a room with platforms at
several heights (their tops are reached through the portals), pick up its boxes and balls with a tractor gun and launch them, and open two portals with a rift gun:
boxes, balls and you pass through them, and each portal shows the room as seen from the other.

- **mouse**: the cursor aims, **click** fires where it points; the view turns toward the cursor whenever it is off
  the middle (a small dead zone there), faster toward the edges: left and right turn, up and down tilt
- **↑** walk, **↓** back, **← →** strafe. The arrow keys scroll the page and the page reads its own scroll (only the
  last arrow pressed repeats, so no diagonals). There is no jump: to get onto a platform, drop onto
  it from a ceiling portal above it
- **Enter** or the **wheel**: next gun (the wheel up: the previous one). Enter clicks the page's button, which toggles a
  popover CSS can see
- **touch screens**: two sticks at once, the left walks and strafes, the right turns and looks up and down. A stick's
  disc follows your thumb and springs back when you let go. Fire and swap-gun buttons; tap the bar at the top to pick
  a gun, tap anywhere else to fire there: all of it with both thumbs down too (not the quality picker). Each stick is
  a range input whose one number holds x and y, and an SVG animation that begins and ends with the finger; Chrome
  merges every other kind of touch into one gesture
- **tractor**: click a body to hold it, click again to launch it
- **rift**: click a wall, floor or ceiling, or a platform's top, to open that portal (the two rift tiles, teal and pink,
  are the two portals; the game starts with none open; a platform's side, or the narrow ledge, stops the shot). A portal never hangs off its surface: it slides to fit,
  clear of the platforms and of the other portal, or the shot fails. One on a wall a little above the floor (or above
  a platform against the wall) snaps down onto it, so there's no lip to get stuck on

The physics is [css-physics](../css-physics/)'s rigid-body engine running in Chrome's style engine, with the player
as one of its bodies; the portals are holes in its contacts and a teleport on one extra solver level, and each
portal's view is the room drawn again with an off-axis perspective. How it works: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

Build: `make page` (in this directory), then open `out/cascade.html` in Chrome. Test: `make smoke`.

Levels: the level editor is deployed beside the game at `/editor`; `make editor` builds it, `out/editor.html` (no JavaScript
either; [editor/README.md](editor/README.md)).
Its Level CSS goes in `levels/<name>.css`, or in the box on the playtest page's start screen, deployed at
`/playtest` (`make playtest`, `out/playtest.html`): a stylesheet the page applies as it's pasted, which sets the
blocks and where the bodies and the facing start; **play** starts the game from it, **◂ level** (top left)
brings the screen back. The lab has no such box.

**The presentation page**: `make show` builds `out/show.html` (`levels/show.css`, `SHOW=1`, `src/show.py`). It opens
as [css-physics](../css-physics/)'s demo (its tray, its size, seen from its camera; drag the bodies; no textures), and
its button plays a ~39 s transition into the game: the tray grows into the room (its walls in the physics too) while
the camera pulls back, then the camera swoops down to the player's eye, the walls rise, the platforms rise out of the
floor (in physics time, pushing what rests on them), the textures sweep in and the
[{ Cascade } logo](cascade-logo/) plays. Pointing at the target in the middle then hands over the controls.

Its timing, cameras, sizes and places are in [timeline.json](timeline.json) (the bodies and blocks in
`levels/show.css`): edit it and run `make show`, or leave `make show-watch` running, which rebuilds the page (~3 s)
on every save, and reload. `start_at` previews from that many seconds into the transition. Without `SHOW=1` the generator's output is unchanged.
