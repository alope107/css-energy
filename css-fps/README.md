# riftlab.css

A first-person physics sandbox in a static page with no JavaScript. Walk and jump around a room with platforms at
several heights, pick up its boxes and balls with a tractor gun and launch them, and open two portals with a rift gun:
boxes, balls and you pass through them, and each portal shows the room as seen from the other.

- **mouse** look (the pointer's offset from the centre; toward the left or right edge to keep turning), **click** fire
  at the crosshair
- **↑** walk, **↓** back, **← →** strafe; **Enter** jump. The arrow keys scroll the page and the page reads its own
  scroll; Enter clicks the page's button, which toggles a popover CSS can see
- **Space** or the **wheel**: next gun (the wheel up: the previous one); or click one in the bar
- **touch screens**: two pads at once, the left walks and strafes, the right turns and looks up and down while pushed;
  jump, fire and swap-gun buttons; tap the bar at the top to pick a gun, tap anywhere else to fire there. Each pad is
  a range input swung between two poses every frame, so one finger gives x and y; Chrome merges every other kind of
  touch into one gesture
- **tractor**: click a body to hold it, click again to launch it
- **rift**: click a wall, floor or ceiling to open that portal (guns 2 and 3 are the two portals; a platform in the way
  stops the shot)

The physics is [css-physics](../css-physics/)'s rigid-body engine running in Chrome's style engine, with the player
as one of its bodies; the portals are holes in its contacts and a teleport on one extra solver level, and each
portal's view is the room drawn again with an off-axis perspective. How it works: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

Build: `make page` (in this directory), then open `out/riftlab.html` in Chrome. Test: `make smoke`.
