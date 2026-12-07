// deps.js file... — print the files given and every repo file they load, transitively: what a check's harness is,
// for shared/make/checks.mk (`$(call deps,…)`: its prerequisites, and the scripts runid.js reads variable names from).
// It follows a .js file's require()s that resolve statically: a relative path ('./lib.js', '../../shared/js/x'), or
// path.join / path.resolve of __dirname and string literals; .json files are listed, not read. It also lists
// readFileSync(path.join(__dirname, '…')) (a file a harness reads beside itself). Packages and built-ins are skipped.
// Not followed: paths computed at run time (a require of a variable, a spawned `node <path>`): list those by hand.
// Other files (.py, .sh) are printed as given. Paths print relative to the current directory, sorted, one line.
const fs = require('fs'), path = require('path');
const STR = `'([^'\\n]*)'|"([^"\\n]*)"`;
const JOIN = `(?:require\\(\\s*'path'\\s*\\)\\.|path\\.)(?:join|resolve)\\(\\s*__dirname((?:\\s*,\\s*(?:${STR}))*)\\s*\\)`;
const LOADS = new RegExp(`\\brequire\\(\\s*(?:${STR}|${JOIN})\\s*\\)|\\breadFileSync\\(\\s*${JOIN}`, 'g');
const strings = s => [...s.matchAll(new RegExp(STR, 'g'))].map(m => m[1] ?? m[2]);
// Node's resolution for a relative path: as given, + .js, + .json, /index.js
const resolve = p => [p, p + '.js', p + '.json', path.join(p, 'index.js')].find(f => fs.existsSync(f) && fs.statSync(f).isFile());

function closure(files) {
  const seen = new Set(), todo = files.map(f => path.resolve(f));
  while (todo.length) {
    const f = todo.pop();
    if (seen.has(f)) continue;
    seen.add(f);
    if (!f.endsWith('.js') || !fs.existsSync(f)) continue;
    // whole-line and block comments out (usage examples name require()s relative to somewhere else)
    const src = fs.readFileSync(f, 'utf8').replace(/\/\*[\s\S]*?\*\//g, '').replace(/^\s*\/\/.*$/gm, '');
    for (const m of src.matchAll(LOADS)) {
      const rel = m[1] ?? m[2], dir = path.dirname(f);
      let p;
      if (rel !== undefined) { if (!/^\.\.?(\/|$)/.test(rel)) continue; p = path.join(dir, rel); }      // a package
      else p = path.join(dir, ...strings(m[3] ?? m[6] ?? ''));
      const r = m[0].startsWith('readFileSync') ? (fs.existsSync(p) ? p : null) : resolve(p);
      if (r) todo.push(r);
      else console.error(`deps.js: ${path.relative(process.cwd(), f)}: ${m[0]} names no file`);
    }
  }
  return [...seen];
}

module.exports = { closure };
if (require.main === module)
  console.log(closure(process.argv.slice(2)).map(f => path.relative(process.cwd(), f)).sort().join(' '));
