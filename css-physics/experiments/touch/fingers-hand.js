// node experiments/touch/fingers-hand.js [drag,two,still]: dragging bodies with someone's own fingers, on every phone that has the device lab's page
// open (`make lab` at the repo root; ../../../shared/README.md#device-lab): the phone says what to do, and the page's pointers must be on, and
// where, their own fingers are, in every frame (../../../shared/js/labhand.js). PAGE=out/fingers.html: the input alone (fingers-page.py).
const middle = `(()=>{const e=document.querySelector('.arena'),r=e.getBoundingClientRect(),u=r.width/900;return [r.x+e.clientLeft+450*u,r.y+e.clientTop+280*u]})()`;     // (as fingers-android.js)
require('../../../shared/js/labhand.js')({
  page: process.env.PAGE || 'out/p16.html', pointers: [0, 1].map(k => ({is: id => id === 'fg' + k, at: middle})),
  read: () => { const g = getComputedStyle(document.querySelector('.ptr')), a = document.querySelector('.arena');
    return () => { const u = a.getBoundingClientRect().width / 900; return ['', '_1'].map(s => +g.getPropertyValue('--att' + s) > .5 ? ['--sx', '--sy'].map(n => g.getPropertyValue(n + s) * u) : null); }; },
  asks: {
    drag: ['One finger: drag a body around. Let go and take another, a few times', 7],
    two: ['Two fingers: drag two bodies at once, or turn one', 8, 2],
    still: ['One finger: hold a body still until this line goes away', 5],
  }});
