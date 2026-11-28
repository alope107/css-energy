const B = require('../../../../../shared/js/browser.js').profile('physics');
(async () => { const b = await B.launch(); const p = await B.open(b, 'ifself.html');
 console.log(await p.evaluate(() => [getComputedStyle(a).getPropertyValue('--s'), getComputedStyle(a).getPropertyValue('--n'), getComputedStyle(document.querySelector('#b>i')).getPropertyValue('--n')]));
 await b.close(); })();
