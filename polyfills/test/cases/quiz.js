// quiz.css: picking answers moves the score (the sum output's width), the question count, and the grade letter
// (its counter value: 0 F … 4 A), and colours the right and wrong picks.
module.exports = {
  page: 'pages/quiz.html',
  async check(t) {
    const read = () => t.eval(() => ({
      score: Math.round(document.getElementById('score').getBoundingClientRect().width),
      count: Math.round(document.getElementById('count').getBoundingClientRect().height),
      grade: getComputedStyle(document.querySelector('#grade > i'), '::before').counterReset,
      right: getComputedStyle(document.querySelector('#q1b').parentElement).color,
      wrong: getComputedStyle(document.querySelector('#q1a').parentElement).color,
    }));
    const steps = [[null, 0, 'F'], ['#q1a', 0, 'F'], ['#q1b', 1, 'F'], ['#q2a', 2, 'F'], ['#q3b', 4, 'D'], ['#q4a', 5, 'B'], ['#q5a', 6, 'A'], ['#q2b', 5, 'B']];
    const letters = 'FDCBA';
    for (const [click, score, letter] of steps) {
      if (click) await t.page.click(click);
      const r = await read(), band = +(/pf-qg (\d)/.exec(r.grade) || [0, -1])[1];
      t.ok(`${click || 'start'}: score ${score} of 6, grade ${letter}`, r.score === score && r.count === 6 && letters[band] === letter, `score ${r.score}, ${r.count} points, band ${band}`);
    }
    await t.page.click('#q1a');
    const r = await read();
    t.ok('feedback: wrong pick red, right answer green', r.wrong === 'rgb(207, 34, 46)' && r.right === 'rgb(26, 127, 55)', `${r.wrong} / ${r.right}`);
  },
};
