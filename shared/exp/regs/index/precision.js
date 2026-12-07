// precision.js — what a grid-row read returns for fractional and large register values (static page, one read each),
// and whether the sum of the tracks above the reader matters (LayoutUnit saturates near 2^25 px).
//   NODE_PATH=/workspaces/css-energy/css-physics/node_modules taskset -c 6,7 node precision.js
const B = require('/workspaces/css-energy/shared/js/browser.js').profile('physics');
(async () => { const b = await B.launch(); const p = await b.newPage();
  const cases = [[[3.3, 1234.567, 0.015625, 7], 1], [[1, 1, 123456.789, 2], 2], [[1e6, 2e6, 4e6, 8e6], 3], [Array(40).fill(1e6).concat([777.25]), 40],
    [[33554431, 5], 1], [[16777216, 16777216, 5.5], 2]];
  for (const [vals, k] of cases) {
    await p.setContent(`<style>@property --out { syntax: "<number>"; inherits: false; initial-value: -1; }
      #g { display: grid; grid-template-columns: 1px; grid-template-rows: ${vals.map(v => v + 'px').join(' ')}; }
      #r { grid-row: ${k + 1}; grid-column: 1; container-type: size; } #o { --out: calc(100cqh / 1px); }</style>
      <div style="height: 10px; overflow: hidden"><div id=g><div id=r><i id=o></i></div></div></div>`);
    const out = await p.evaluate(() => getComputedStyle(o).getPropertyValue('--out'));
    console.log(JSON.stringify({ want: vals[k], got: +out, sumAbove: vals.slice(0, k).reduce((a, c) => a + c, 0) }));
  }
  await b.close(); })();
