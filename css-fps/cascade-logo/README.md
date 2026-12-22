# { Cascade } logo

The braces are the game's two portals, pink `{` and blue `}`, in the rim colours from `css-fps/src/build.py`.
The word is Unbounded ExtraBold, outlined to paths, so no font is needed to show it.

| File | What |
| --- | --- |
| `cascade-logo.svg` | Animated, on a dark panel (1000×340) |
| `cascade-logo-transparent.svg` | Animated, dark word, no background |
| `cascade-logo.png`, `@2x` | Still, the resting pose, dark panel |
| `cascade-logo-transparent.png`, `@2x` | Still, the resting pose, transparent |
| `favicon.svg` | The tab icon: the two portals alone, at rest (64×64, no background), inlined by `src/build.py` and `editor/gen.py` |
| `src/story.py` | Writes all three SVGs |
| `font/` | The font it outlines, and its licence (SIL OFL 1.1) |

## The animation

A 9 s loop of CSS keyframes, no JavaScript:

1. 0 s: the blue portal opens. A dot appears at its point and the arms draw out to their ends.
2. 0.4 s: the word bursts out of it, brakes, overshoots and sways to rest.
3. 2 s: the pink portal opens.
4. 3 s: the word winds up and goes round once: into the pink portal, out of the blue one a moment later, back to rest.
5. 5.3 s: the blue portal closes back into its point.
6. 6.35 s: the word winds up and leaves through the pink portal.
7. 7.55 s: the pink portal closes. Then about 1.5 s of nothing.

The letters lean back as they set off and pitch forward as they stop. The back of the word lags behind as it sets off
and runs into the front as it stops. Faint pink-to-teal trails follow each letter. Each portal flares as it opens and
while letters pass through it.

Where animations don't run (most image converters, and viewers with *reduce motion* on), both SVGs show the resting
pose: both portals open, with the word between them. That's what the PNGs are.

## Rebuilding

```sh
pip install fonttools
python3 src/story.py          # writes ../cascade-logo.svg, ../cascade-logo-transparent.svg and ../favicon.svg
rsvg-convert -w 1000 cascade-logo.svg -o cascade-logo.png   # stills, if wanted
```

The settings are at the top of `src/story.py`:

- `KEYS`: the word's moves. Each entry is time, offset, lean, stretch, the letters' lag, and the easing to the next key.
  `settle()` and `go_round()` build the stop-and-sway and the trip round.
- `OPEN`: when each portal starts opening and starts closing. `SHUT` is how long either takes.
- `TUNNEL`: how far the word travels out of sight between the two portals, which sets the delay between going into
  one and coming out of the other.
- `STAGGER`: how far each letter runs behind the one in front.
- `SIZE`, `GAP`, `BH`, `BW`: the word's size, its space to the braces, the braces' half height and the reach of their
  points.
- `FK`, `FX`, `FLAYERS`: the favicon's scale, its braces' distance from the middle, and its strokes (thicker than the
  logo's for its size: a tab shows it at 16 px) and glow.

### How the trip works

The word is drawn twice, the second copy `L` to the right, where `L` is the portals' distance apart plus `TUNNEL`.
Both copies are clipped to the space between the portals. The word moves left by `L` per trip, so what goes into the
pink portal is the copy that comes out of the blue one, and the end of the trip looks like its start.

The braces open by revealing their outline along each arm. The dash pattern exists only inside the keyframes, so a
renderer that doesn't animate draws the whole brace instead of a cut-off one.

## Licence

The font is Unbounded (© 2022 The Unbounded Project Authors), under the SIL Open Font License 1.1: see
`font/OFL.txt`. The OFL covers the font file itself. Logos made from its outlines aren't restricted by it.
