// selectedcontent.js: <selectedcontent> re-clones its option on every mutation, but keys typed into an editor inside the option go to the select.
const { launch } = require('./common.js');
(async () => {
  const b = await launch();
  const p = await b.newPage();
  await p.setContent(`<style>select, ::picker(select) { appearance: base-select; }</style>
    <select><button><selectedcontent></selectedcontent></button>
      <option selected><span id="ed" contenteditable="true">abc</span></option><option>other</option></select>`);
  const sc = () => p.evaluate(() => document.querySelector('selectedcontent').innerHTML);
  console.log('initial      :', await sc());
  await p.evaluate(() => document.getElementById('ed').firstChild.data = 'abcDEF');
  await p.waitForTimeout(100); console.log('after mutate :', await sc());
  await p.click('select'); await p.waitForTimeout(200);
  const vis = await p.evaluate(() => { const r = document.getElementById('ed').getBoundingClientRect(); return [r.width, r.height]; });
  console.log('picker open, editor box:', vis);
  await p.focus('#ed'); await p.keyboard.press('End'); await p.keyboard.type('xy'); await p.waitForTimeout(200);
  console.log('after typing : ed =', await p.evaluate(() => document.getElementById('ed').textContent), '| selectedcontent =', await sc(),
              '| select open =', await p.evaluate(() => document.querySelector('select').matches(':open')));
  await b.close();
})();
