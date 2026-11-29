#!/usr/bin/env node
// The textures the art styles embed, derived from textures/files/ (fetch.py's downloads, not in git): each one
// downscaled in Chromium's canvas (high-quality smoothing) and saved as a JPEG in textures/derived/, which is in git.
// art3d.py inlines these as data: URIs; SOURCES.md says where each original came from.
//
//   node textures/derive.js        (from css-physics/; needs textures/files/: python3 textures/fetch.py)
const fs = require('fs');
const path = require('path');
const { profile } = require('../../shared/js/browser.js');

const HERE = __dirname;
// [source dir in files/, map, size px, JPEG quality, derived name]
const DERIVED = [
  ['polyhaven-oak_veneer_01', 'color', 256, .86, 'oak-color'],
  ['polyhaven-oak_veneer_01', 'normal_dx', 256, .9, 'oak-normal'],
  ['ambientcg-PaintedMetal004', 'color', 256, .86, 'paint-color'],
  ['ambientcg-PaintedMetal004', 'normal_dx', 256, .9, 'paint-normal'],
  ['ambientcg-Leather037', 'color', 256, .86, 'leather-color'],
  ['ambientcg-Leather037', 'normal_dx', 256, .9, 'leather-normal'],
  ['ambientcg-Cardboard004', 'color', 256, .86, 'cardboard-color'],
  ['ambientcg-Cardboard004', 'normal_dx', 256, .9, 'cardboard-normal'],
  ['polyhaven-metal_plate', 'color', 256, .86, 'plate-color'],
  ['polyhaven-metal_plate', 'normal_dx', 256, .9, 'plate-normal'],
  ['ambientcg-Plastic006', 'normal_dx', 256, .9, 'plastic-normal'],
  ['ambientcg-Concrete034', 'color', 512, .82, 'concrete-color'],
  ['ambientcg-Planks037A', 'color', 256, .84, 'planks-color'],
  ['ambientcg-WoodFloor051', 'color', 512, .82, 'parquet-color'],
];

(async () => {
  const out = path.join(HERE, 'derived');
  fs.mkdirSync(out, { recursive: true });
  const P = profile('physics');
  const browser = await P.launch();
  const page = await browser.newPage();
  const sources = JSON.parse(fs.readFileSync(path.join(HERE, 'sources.json'), 'utf8'));
  const md = ['# Derived textures', '', 'Downscaled by `textures/derive.js` from the CC0 originals that `textures/fetch.py` downloads; ' +
    'where each original came from, its authors and its credit line: `../SOURCES.md`. These are the files the art styles inline.', '',
    '| File | From | Map | Size | Bytes |', '|---|---|---|---|---|'];
  for (const [dir, map, size, q, name] of DERIVED) {
    const src = path.join(HERE, 'files', dir, `${map}.jpg`);
    const uri = 'data:image/jpeg;base64,' + fs.readFileSync(src).toString('base64');
    const jpg = await page.evaluate(async ([uri, size, q]) => {
      const img = new Image();
      img.src = uri;
      await img.decode();
      const c = document.createElement('canvas');
      c.width = c.height = size;
      const g = c.getContext('2d');
      g.imageSmoothingQuality = 'high';
      g.drawImage(img, 0, 0, size, size);
      return c.toDataURL('image/jpeg', q).split(',')[1];
    }, [uri, size, q]);
    const buf = Buffer.from(jpg, 'base64');
    fs.writeFileSync(path.join(out, `${name}.jpg`), buf);
    const rec = sources.find(r => `${r.library}-${r.id}` === dir);
    md.push(`| ${name}.jpg | [${rec.title}](${rec.page}) (${rec.library === 'ambientcg' ? 'ambientCG' : 'Poly Haven'}, CC0) | ${map} | ${size} px, JPEG q${q} | ${buf.length} |`);
    console.log(`${name.padEnd(18)} ${size} px  ${(buf.length / 1024).toFixed(1)} KiB  (${dir}/${map}.jpg)`);
  }
  fs.writeFileSync(path.join(out, 'README.md'), md.join('\n') + '\n');
  await browser.close();
})();
