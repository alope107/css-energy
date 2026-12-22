// common.js: paths and the browser for the pumpscan probes (harness only; the pages never run script).
const fs = require('fs'), path = require('path');
const JMJ = path.join(__dirname, '..', '..');
const OUT = path.join(__dirname, 'out');
const FIZZ = fs.readFileSync(path.join(JMJ, 'tests', 'suite', 'fizzbuzz.js'), 'utf8').replace(/\n$/, '').split('\n');
const { launch, fileUrl } = require(path.join(JMJ, 'tools', 'browser.js'));   // profile fontcpu; CHROME=/path overrides
const esc = s => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
const code = (row, j) => (j < row.length ? row.charCodeAt(j) - 31 : 0);     // a sentinel's width in px: code - 31, 0 past the end
module.exports = { fs, path, JMJ, OUT, FIZZ, launch, fileUrl, esc, code };
