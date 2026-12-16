// table.css: rows sort by a column when its radio is clicked (by the cells' drawn positions), a filter hides rows
// (zero height) and the footer totals follow (the outputs' sizes are the totals × 100 and the counts).
const ROWS = { r1: [4.5, 120], r2: [2.25, 300], r3: [12, 80], r4: [0.99, 200] };
module.exports = {
  page: 'pages/table.html',
  async check(t) {
    const state = () => t.eval(() => ({
      order: [...document.querySelectorAll('#t tbody tr')].map(tr => [tr.id, tr.cells[0].getBoundingClientRect().top, tr.cells[0].getBoundingClientRect().height])
        .filter(r => r[2] > 0.5).sort((a, b) => a[1] - b[1]).map(r => r[0]),
      sum: document.getElementById('sum').getBoundingClientRect().width,
      avg: document.getElementById('avg').getBoundingClientRect(),
      foot: document.querySelector('#t tfoot td').getBoundingClientRect().top,
      last: Math.max(...[...document.querySelectorAll('#t tbody td')].map(td => td.getBoundingClientRect().bottom)),
    }));
    const expect = (keep, by, dir) => {
      let ids = Object.keys(ROWS).filter(id => keep(ROWS[id]));
      if (by != null) ids = ids.map((id, i) => [id, i]).sort((a, b) => dir * (ROWS[a[0]][by] - ROWS[b[0]][by]) || a[1] - b[1]).map(x => x[0]);
      const sum = ids.reduce((s, id) => s + ROWS[id][0], 0), wsum = ids.reduce((s, id) => s + ROWS[id][1], 0);
      return { order: ids, sum: Math.round(sum * 100), avgW: Math.round(wsum * 100), avgH: ids.length };
    };
    const steps = [
      ['unsorted', null, () => true, null, 1],
      ['price up', '#pu', () => true, 0, 1],
      ['price down', '#pd', () => true, 0, -1],
      ['weight up', '#wu', () => true, 1, 1],
      ['weight up, cheap', '#cheap', r => r[0] <= 3, 1, 1],
      ['weight down, cheap', '#wd', r => r[0] <= 3, 1, -1],
      ['weight down, heavy', '#heavy', r => r[1] >= 150, 1, -1],
      ['price up, heavy', '#pu', r => r[1] >= 150, 0, 1],
      ['price up, all', '#all', () => true, 0, 1],
    ];
    for (const [name, click, keep, by, dir] of steps) {
      if (click) await t.page.click(click);
      const s = await state(), e = expect(keep, by, dir);
      t.ok(`${name}: rows`, s.order.join() === e.order.join(), `${s.order.join(' ')} (want ${e.order.join(' ')})`);
      t.ok(`${name}: totals`, Math.round(s.sum) === e.sum && Math.round(s.avg.width) === e.avgW && Math.round(s.avg.height) === e.avgH,
        `sum ${s.sum} want ${e.sum}; avg box ${s.avg.width}x${s.avg.height} want ${e.avgW}x${e.avgH}`);
      t.ok(`${name}: footer after the rows`, s.foot >= s.last - 0.5, `${s.foot} vs ${s.last}`);
    }
  },
};
