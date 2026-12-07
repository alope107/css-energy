#!/usr/bin/env node
// The static faces' looks as one repeating tile each (textures/<name>.jpg, in git; ui.css __TILE_<name>__, build.py
// inlines them). Each tile is the face's old background stack (a CC0 texture from ../css-physics/textures/derived/,
// tinted by a blend mode over a colour, with gradient seams and light strips) drawn once here in Chromium, at TS
// times the CSS size, over one period of every layer (the tile's size is a common multiple of them all).
//
// Why: a face whose background mixed a texture image with gradient layers was re-rastered on every frame of a walk
// (its on-screen scale changes as the eye moves): ~2.4 s of raster per second of walking in the rooms level, 2 in the
// lab (experiments/rastercost.js). A face with one image layer (and the lightmap, and inset box-shadow bands) costs
// ~10 ms. The parts that don't repeat (a wall's skirting, a side's lip and foot) are box-shadow bands in ui.css; a
// wall's top-to-bottom shading and the floor's light pool went into the lightmaps (src/bake.py STYLE).
//
//   node textures/tiles.js        (from css-fps/; after changing a recipe below or a texture)
const fs = require('fs');
const path = require('path');
const { profile } = require('../../shared/js/browser.js');

const HERE = __dirname;
const TEXD = path.join(HERE, '..', '..', 'css-physics', 'textures', 'derived');
const TS = 2;           // device pixels per CSS px: crisp up close (faces are magnified near the eye)
const Q = 0.84;         // JPEG quality
const tex = n => `url(data:image/jpeg;base64,${fs.readFileSync(path.join(TEXD, `${n}-color.jpg`)).toString('base64')})`;
const seams = (a, w, sx, sy) => `linear-gradient(rgb(0 0 0/${a}) ${w}px,transparent ${w}px) 0 0/${sx}px ${sy}px,linear-gradient(90deg,rgb(0 0 0/${a}) ${w}px,transparent ${w}px) 0 0/${sx}px ${sy}px`;
// [name, tile w, h (CSS px), background layers (top first), blend modes, colour]
const WALL = c => [seams(.32, 2, 120, 90), `${tex('concrete')} 0 0/360px 360px`];
const TILES = [
  // the floor: diamond tread plate (luminosity over the floor's colour) under 160-px tile seams
  ['floor', 160, 160, [seams(.6, 3, 160, 160), `${tex('plate')} 0 0/80px 80px`], 'normal,normal,luminosity', '#56606c'],
  // the ceiling: a light strip down the middle of every 160-px column, seams every 160 px across, concrete
  ['ceiling', 320, 320, [`linear-gradient(90deg,transparent 46%,rgb(235 245 255/.75) 47%,rgb(235 245 255/.75) 53%,transparent 54%) 0 0/160px 320px`,
                         `linear-gradient(rgb(0 0 0/.4) 2px,transparent 2px) 0 0/160px 160px`, `${tex('concrete')} 0 0/320px 320px`],
   'normal,normal,multiply', '#2a2e35'],
  // the room's walls: concrete panels 120 x 90, each wall its own tint (.k3-.k6)
  ['wall3', 360, 360, WALL(), 'normal,normal,multiply', '#8a929c'],
  ['wall4', 360, 360, WALL(), 'normal,normal,multiply', '#7c8590'],
  ['wall5', 360, 360, WALL(), 'normal,normal,multiply', '#949ca6'],
  ['wall6', 360, 360, WALL(), 'normal,normal,multiply', '#707883'],
  // block faces that take portals: the walls' light concrete; a top's panels 80 px
  ['poside', 360, 360, WALL(), 'normal,normal,multiply', '#a7afb9'],
  ['potop', 320, 320, [seams(.28, 2, 80, 80), `${tex('concrete')} 0 0/320px 320px`], 'normal,normal,multiply', '#c2c8cf'],
  // block faces that don't: dark steel (tread plate, luminosity over a dark colour); a top's seams 40 px
  ['steelside', 60, 60, [`${tex('plate')} 0 0/60px 60px`], 'luminosity', '#2f343c'],
  ['steeltop', 120, 120, [seams(.45, 2, 40, 40), `${tex('plate')} 0 0/60px 60px`], 'normal,normal,luminosity', '#363c45'],
];

(async () => {
  const b = await profile('physics').launch();
  const page = await b.newPage({ deviceScaleFactor: TS, viewport: { width: 800, height: 800 } });
  const md = ['# Face tiles', '', 'Made by `tiles.js` (its header says why and how) from the CC0 textures in',
    '`../../css-physics/textures/derived/` (sources and credits: `../../css-physics/textures/SOURCES.md`).', '',
    '| File | Tile (CSS px) | Pixels | Bytes |', '|---|---|---|---|'];
  for (const [name, w, h, layers, blend, col] of TILES) {
    await page.setContent(`<!doctype html><body style="margin:0"><div id="t" style="width:${w}px;height:${h}px;background:${layers.join(',')};` +
      `background-blend-mode:${blend};background-color:${col}"></div>`);
    await page.evaluate(() => Promise.all([...document.images].map(i => i.decode())));
    await page.waitForTimeout(100);
    const buf = await page.locator('#t').screenshot({ type: 'jpeg', quality: Math.round(Q * 100) });
    fs.writeFileSync(path.join(HERE, `${name}.jpg`), buf);
    md.push(`| ${name}.jpg | ${w} × ${h} | ${w * TS} × ${h * TS} | ${buf.length} |`);
    console.log(`${name.padEnd(10)} ${w}x${h}  ${(buf.length / 1024).toFixed(1)} KiB`);
  }
  fs.writeFileSync(path.join(HERE, 'README.md'), md.join('\n') + '\n');
  await b.close();
})();
