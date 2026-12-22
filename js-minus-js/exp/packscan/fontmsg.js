// fontmsg.js: does Chrome accept out/pack.woff2? Prints its console messages (OTS's reasons).
const { path, OUT, launch, fileUrl } = require('./common.js');
(async () => { const b = await launch(), p = await b.newPage(); p.on('console', m => console.log(m.text()));
  await p.goto(fileUrl(path.join(OUT, 'serial-pack.html'))); console.log(await p.evaluate(() => document.fonts.ready.then(() => [...document.fonts].map(f => f.status)))); await b.close(); })();
