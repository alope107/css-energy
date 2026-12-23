// node experiments/touch/sticks-hand.js [walk,both,still]: the game's sticks under someone's own thumbs, on every phone that has the device
// lab's page open (`make lab` at the repo root; ../../../shared/README.md#device-lab): the phone says what to do, and each stick must be on, and
// where, its own thumb is, in every frame (../../../shared/js/labhand.js). PAGE=out/sticks.html: the controls alone (sticks-page.py).
const middle = q => `(q=>{const r=document.querySelector(q).getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]})(${JSON.stringify(q)})`;
const stick = P => ({is: id => id === 'p' + P || id === 'q' + P, at: middle(`.sk${P} .skb`)});
require('../../../shared/js/labhand.js')({
  page: process.env.PAGE || 'out/cascade.html', pointers: [stick('A'), stick('B')],
  read: () => { const g = ['A', 'B'].map(P => [getComputedStyle(document.querySelector('.sk' + P)), '--th' + P]);
    return () => g.map(([s, t]) => Math.abs(+s.getPropertyValue(t)) > .1 ? [+s.getPropertyValue('--skp'), +s.getPropertyValue('--skq')] : null); },
  asks: {
    walk: ['Left thumb: push the left stick around. Lift it and land it again, a few times', 7],
    both: ['Both thumbs: walk with the left while you look around with the right', 8, 2],
    still: ['Left thumb: push the stick up and hold it still until this line goes away', 5],
  }});
