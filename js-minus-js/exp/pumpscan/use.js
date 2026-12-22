// use.js: SVG <use> clones a group's SVG text but not a foreignObject (Blink disallows it in use trees): no live copy
// of an HTML editor. Writes out/use.png: the editor (typed into) once, and the two clones showing only the SVG text.
const { path, OUT, launch } = require('./common.js');
(async () => {
  const b = await launch(); const p = await b.newPage();
  await p.setContent(`<svg width="400" height="240"><g id="g"><foreignObject width="300" height="40">
    <div xmlns="http://www.w3.org/1999/xhtml" id="ed" contenteditable="true" style="font:20px monospace;background:#ffd">abc</div></foreignObject>
    <text x="0" y="60" style="font:20px monospace">svgtext</text></g><use href="#g" y="80"/><use href="#g" y="160"/></svg>`);
  await p.focus('#ed'); await p.keyboard.press('End'); await p.keyboard.type('XYZ'); await p.waitForTimeout(200);
  await p.screenshot({ path: path.join(OUT, 'use.png'), clip: { x: 0, y: 0, width: 420, height: 250 } });
  console.log('wrote', path.join(OUT, 'use.png'));
  await b.close();
})();
