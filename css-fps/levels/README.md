# { Cascade } levels

A level is one CSS file here: the room, its blocks, the bodies and where everything starts, as rules with custom
properties. `src/level.py` reads it; `gen.py` builds the engine from it and `bake.py` bakes its lighting. The level
editor (`make editor`, then open `out/editor.html`; [editor/README.md](../editor/README.md)) shows a level as this CSS,
ready to copy into a file here or into the box on the playtest page's start screen (`make playtest`, `out/playtest.html`,
`/playtest`: blocks and bodies apply on play, no rebuild).

- `lab.css`: the published level (`make page`, `make dist`).
- `playtest.css`: the playtest page's start level (`make playtest`; `src/gen.py` `RTB=10`): the level editor's, with its fixed
  bodies. Its blocks are read from `#INI` at run time (10 slots), so a pasted Level CSS replaces them; only the room is
  baked (`playtest.baked.css`).
- `rooms.css`: a test level: six rooms joined by doorways and a window, with floating platforms. Build it with
  `make out/rooms.html`. It shows what a bigger level costs (`docs/ARCHITECTURE.md` §5, "Levels").
- `<name>.baked.css`: the level's baked lightmaps (the rules the build adds to the page), written by the build when the
  level or `bake.py` changes. Commit it with the level: a build then needn't bake again (the lab takes ~2 s to bake,
  rooms ~20 s).
- `<name>.cull.txt`: which block faces each floor cell can see (`src/cull.py`; levels with more than 8 blocks), written
  the same way (~30 s for rooms). Commit it too.

Build any level with `make out/<name>.html`, or `LEVEL=levels/<name>.css PLAIN=1 python3 src/build.py out/x.html`.

## Format

Units are the game's (the player is a sphere 44 across, walks at 380 per second and doesn't jump: it reaches a
platform's top only through the portals). Positions
are `x y z` with **y up**: y is the height above the floor. The room is centred on the origin, floor at y = 0. The
player starts looking along −z, with +x to the right.

```css
lv-room { --name: "The lab"; --width: 1120; --depth: 1120; --height: 440; --yaw: 0; }

lv-block { --name: "step"; --min: -410 0 -230; --max: -250 60 -70; }
lv-block { --name: "wall"; --min: -415 0 -550; --max: -385 440 250; --portal: 1; }

lv-body { --name: "player"; --kind: sphere; --radius: 22; --color: #c9d1d9; --density: 4; --at: 0 22 380; }
lv-body { --name: "box"; --kind: box; --size: 50 50 50; --color: #f2b134; --at: -60 75 -120; --rotate: 0 0.3 0; }
```

One rule per thing, read in order; the selector says what it is (`lv-room`, `lv-block`, `lv-body`, `lv-portal`, with
any classes or id after it, for people). Numbers are plain (no units), several separated by spaces. Any other rule is
skipped, such as the `#INI{…}` the editor puts at the end for the level CSS box: the build works that out
itself. An unknown property or a malformed value fails the build.

- `lv-room` (one): `--width` runs along x (walls at x = ±width/2), `--depth` along z, and `--height` is the ceiling's
  height. `--yaw` is the player's start facing, in degrees (0 looks along −z). `--name` is for people.
- `lv-block`: solid, axis-aligned boxes, given by their `--min` and `--max` corners. A block may stand on the floor
  (min y 0), float, or reach the ceiling. Walls between rooms are blocks: a wall with a doorway is three blocks, the
  two sides and the lintel over the opening (a window adds a sill). The order doesn't matter. `--name` is for people
  and editors; the engine ignores it. Faces that can't be seen aren't drawn: a face against a room surface or
  covered whole by a single neighbouring block. Portals go on a block's top if it's at least 100 × 160. With
  `--portal: 1` they also go on its sides that are at least 100 wide and 160 tall, as on the room's walls; without
  it a shot at a side is blocked. A portal on a block only lets bodies through from the front: one behind a thin wall
  stays in its room. Faces that take portals are drawn as light concrete panels (like the room's walls, floor and
  ceiling, which always do); faces that don't are dark steel.
- `lv-body`: the movable bodies, the player first (a sphere) and at least one more. `--kind` is `sphere` (with `--radius`) or `box` (with
  `--size`, `x y z`, the full extents). `--color` is any CSS colour. `--density` is relative (default 1; the player's
  4 makes it hard to push). `--at` is the centre at the start. `--rotate` (optional) is `x y z` angles in radians,
  applied x first, then y, then z, in the engine's frame (y down). A body that starts resting on the floor starts
  asleep. `--material` (optional, a sphere's, not the player's) is the ball's look: `leather`, `felt`, `marble`, `oak`
  (CC0 textures that roll with it, as css-physics's materials style draws its balls) or `none` (a plain shaded
  disc); without it the balls take leather, felt, marble, oak in turn.
- `lv-portal` (optional; the levels have none: no portals until the first shot): two rules, A then B, that place the portals at the start. `--surface` is `none` (not placed), `floor`, `ceiling`, `wall-x`, `wall+x`, `wall-z` or `wall+z` (the
  room walls at x = −width/2, x = +width/2, z = −depth/2, z = +depth/2). `--at` is the portal's centre on that
  surface. A portal is an ellipse 100 wide and 160 high, so on a wall its centre needs to be at least 80 up.

## What makes a level expensive

The style engine runs the physics, so each block costs something on every physics pass. `docs/ARCHITECTURE.md` §5,
"Levels", has the measurements. In short:

- **Each body gets a few platform slots**: the most blocks it can be near at once. The build prints this per body
  (`41 platforms in 3/4/4/… slots`). A doorway is three blocks, so it needs three. Anything else within about two
  body-widths of a doorway (a stair, another block) adds one. A slot costs about as much as a body touching a plane,
  on every pass the body is awake. The build fails above 8.
- **Every block** adds a small test per awake body per pass ("is it near?"), and a rule per slot per body.
- **With a rift gun selected**, each block costs the shot's ray test, and each block standing on the floor costs the
  portal fit's footprint test. Each block a portal can go on (a top big enough, or `--portal: 1`) adds a term to
  the shot's landing and bounds.
- **A floating block** (one not on the floor) shades the bodies under it: a term per moving body.
- **Drawing**: each visible face is an element in each copy of the room (the eye's view and the portals' windows). It's
  static, so it costs nothing in style, but the compositor draws every face in view on every frame, even faces behind
  walls.
