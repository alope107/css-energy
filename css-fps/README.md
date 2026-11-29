# riftlab.css

A first-person physics sandbox in a static page with no JavaScript. Walk and jump around a room with platforms at
several heights, pick up its boxes and balls with a tractor gun and launch them, and open two portals with a rift gun:
boxes, balls and you pass through them, and each portal shows the room as seen from the other.

- **mouse** look (the pointer's offset from the centre; toward the left or right edge to keep turning), **click** fire
  at the crosshair
- **Space** or **↑** walk, **↓** back, **← →** strafe (Space, then an arrow, for a diagonal); **Space twice** jump (keep
  holding the second press to run on). The arrow keys scroll the page and the page reads its own scroll; Space holds
  the page's button `:active`, the one key hold CSS can see
- **wheel** or **Enter**: next gun (the wheel up: the previous one); or click one in the bar
- **tractor**: click a body to hold it, click again to launch it
- **rift**: click a wall, floor or ceiling to open that portal (guns 2 and 3 are the two portals; a platform in the way
  stops the shot)

The physics is [css-physics](../css-physics/)'s rigid-body engine running in Chrome's style engine, with the player
as one of its bodies; the portals are holes in its contacts and a teleport on one extra solver level, and each
portal's view is the room drawn again with an off-axis perspective. How it works: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

Build: `make page` (in this directory), then open `out/riftlab.html` in Chrome. Test: `make smoke`.
