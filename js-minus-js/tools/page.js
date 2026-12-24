// page.js — what the harnesses read from and type into a js-minus-js page (harness only).

// The console's character codes, cell by cell, as it shows them: where the strip of characters after a cell's leaf (.oc .cell, named .c<its word>)
// was laid out, 240 px a code (gen_css.py's Console: character 32 at 0), or in the Firefox page the width of each `.oc > b`'s parent, 1048576 px plus the code.
// Firefox: two frames after the call. A word its CPU exports in a frame's second pass, HALT's too, is laid out in the next frame, so what is
// printed in the pass that halts isn't there yet when --halt is (always one frame, 24 runs of print_unknown).
const consoleCodes = p => p.evaluate(async () => { if (/Firefox/.test(navigator.userAgent)) for (let i = 0; i < 2; i++) await new Promise(requestAnimationFrame);
  const leaf = [...document.querySelectorAll('.oc .cell')], at = e => +/ c(\d+)/.exec(e.className)[1];
  if (leaf.length) return leaf.sort((a, b) => at(a) - at(b)).map(e => 32 - Math.round(parseFloat(getComputedStyle(e.parentElement, '::after').marginTop) / 240));
  return [...document.querySelectorAll('.oc > b')].map(e => Math.round(e.parentElement.getBoundingClientRect().width) - 1048576); });

// codes -> `rows` lines of `cols` characters (printable ASCII; anything else shows as a space), each right-trimmed;
// the console's size from the memory map
const { FF } = require(require('path').join(__dirname, 'browser.js'));
const LA = require(require('path').join(__dirname, '..', 'compiler', 'layout.json'));
const gridRows = (codes, rows = LA.rows, cols = LA.cols) => { const r = []; for (let i = 0; i < rows; i++) r.push(codes.slice(i * cols, (i + 1) * cols).map(c => c === 127 ? '□' : c >= 32 && c < 127 ? String.fromCharCode(c) : ' ').join('').replace(/\s+$/, '')); return r; };
// … joined, with trailing blank lines trimmed: the form expected outputs are compared in
const gridText = (codes, rows, cols) => gridRows(codes, rows, cols).join('\n').replace(/\s+$/, '');

// Replace the editor's text with `lines`, typed like a user: select all, delete, then each line (Enter between).
// Typing (or pasting) a run of spaces into the editor (white-space: nowrap) makes Chrome write U+00A0 for all of it at
// either end of a line and for all but its last space inside, so none collapses (readback/ui_rb.py nbsp). insertText
// inserts plain spaces instead, which collapse: "a b  c" read back as "a b c", and indentation was lost.
const nbsp = s => s.replace(/ +/g, (m, i) => i === 0 || i + m.length === s.length ? '\u00a0'.repeat(m.length) : '\u00a0'.repeat(m.length - 1) + ' ');
async function typeLines(p, lines) {
  const ff = p.context().browser().browserType().name() === 'firefox';     // (its editor keeps plain spaces: ui_rb.py)
  await p.click('#ed'); await p.keyboard.press('Control+A'); await p.keyboard.press('Delete');
  for (let i = 0; i < lines.length; i++) { if (i) await p.keyboard.press('Enter'); if (lines[i]) await p.keyboard.insertText(ff ? lines[i] : nbsp(lines[i])); }
}

// The editor scan's latch cells (compiler/ccpage5.py cell_css): three characters each, PK = 3 in base PB = 97 (96 in Firefox's page), a unit PU = 720/2048 px (1/4),
// 1px at least; a row's cells hold columns 0-2, 3-5, … What they latched, a string per editor row, right-trimmed; a cell that
// isn't there (no such row) or a character past its row's end reads as a space.
const PK = 3, PB = FF ? 96 : 97, PU = FF ? 0.25 : 720 / 2048;
const latchRows = p => p.evaluate(([PK, PB, PU]) => { const cols = [...document.querySelectorAll('.rows .rbcl')];
  return cols.length ? [...cols[0].children].map((_, k) => cols.map(col => {
    const v = Math.max(0, Math.round((col.children[k].querySelector('.c').getBoundingClientRect().width - 1) / PU));
    return Array.from({ length: PK }, (_, i) => String.fromCharCode(Math.max(32, 31 + Math.floor(v / PB ** i) % PB))).join('');
  }).join('').replace(/\s+$/, '')) : []; }, [PK, PB, PU]);
// a line's character codes -> its cells' values (the L3 page, tests/suite_css.js)
const packCells = codes => { const r = []; for (let j = 0; j < codes.length; j += PK) r.push(codes.slice(j, j + PK).reduce((a, c, i) => a + (c > 31 && c < 128 ? c - 31 : 0) * PB ** i, 0)); return r; };

// The page as it stands is laid out and drawn: its fonts are in, and two frames have begun since. What a harness waits for after a load or an edit: a time is
// too long on a quiet machine and can be too short on a busy one. (Firefox, whose editor is read in frames: ms, as before.)
const settled = (p, ms) => FF ? p.waitForTimeout(ms) : p.evaluate(async () => { await document.fonts.ready; for (let i = 0; i < 2; i++) await new Promise(requestAnimationFrame); });

module.exports = { consoleCodes, gridRows, gridText, typeLines, latchRows, packCells, settled };
