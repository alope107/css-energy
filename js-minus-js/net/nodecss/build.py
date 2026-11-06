#!/usr/bin/env python3
"""build.py — node.css: js-minus-js's network served by an unmodified headless Chrome running CSS, no gateway.

  PORT=9471 python3 net/nodecss/build.py <www> [files...]   # writes the server, the modems, the fetch chain, ext/ into <www>

The server is Chrome's own DevTools HTTP server (`--remote-debugging-port`) with `--custom-devtools-frontend=file://<www>/`,
which serves every file under <www> at /devtools/<path>, read from disk at each request, and logs (LOG(ERROR)) the name of
every file whose extension it has no MIME type for. `--log-file=<www>/log.css` puts Chrome's log among those files, so
the log is a stylesheet that anyone can append a line to by requesting a URL and read back by loading it:

  [pid:tid:time:ERROR:content/browser/devtools/devtools_http_handler.cc:455] GetMimeType doesn't know mime type for: ')];--qh:37;.q text/plain will be returned

The apostrophe of "doesn't" opens a CSS string that the request's own `'` closes; `)]` close a bracket a stray log line
might have left open, and `;--qh:37;` is a declaration. The block it is in is opened by the server's documents: their URL
ends in `?}{}html{` and a CSP violation logs a console message whose `source:` is that URL, raw. So the log is one rule,
`html { …junk…; --qh: 37; …; --kl: 12; … }`, and the cascade keeps each field's last value: the log is a key-value
store with last-write-wins. Fields (registered <integer>s, none of them ever above 2^20):

  client (modem 0's documents):  qh = 2 H + seq, ql = L      the request K = 1024 H + L (1 + the NET word; seq its bit 0)
  server, slot s = the word's seq:  un<s> rt<s> bp<s> bl<s> cn<s>   URL length, route, body position, body length, counter
  server, answers:  u<i> (URL byte i), st (status + 1 of the last GET), ab<k> (READ byte k + 1; 0 = none)
  server, commit:   kh, kl = the K it has answered; live = 1 once the block is open

The server is a document that reloads itself (meta refresh, s0.html <-> s1.html): each load reads the log, computes in
CSS, and writes by requesting URLs that `background-image: if()` picks, only for fields whose value in the log differs.
A word is two-phase: first the answer and the new state (slot seq, which leaves the last word's slot alone, so redoing it
gives the same lines), then, on a later load that finds all of them in the log, the commit kh, kl. A modem trusts the
answers only when kh, kl equal its own request, so it never reads half a word, and the request's two lines carry seq
both, so the server never acts on half of one.

The modems (nm<i>a.html <-> nm<i>b.html beside the page, gen_css.py NODECSS=1) are static: they reload every second,
read their height (the request, as the gateway's modems do), send it (modem 0, when the log doesn't have it yet), and put
#t at the answers, which the fragment scroll hands the page (ARCHITECTURE §3.8). Routes: http(s) URLs are forwarded
(below), the files given (compiled into the server's CSS: CSS can't read a file's bytes), /echo/<text>, /count (a
counter that every GET of it increments), anything else is 404.

Forwarding (README.md "Forwarding"): the ticker signals the host (host0.html, the tab, by a fragment scroll of its
slot) to show a fresh fetch object; the fetch chain (acc/) spells the URL as a path, two bytes a level, through
symlinks to .; the extension (ext/: declarativeNetRequest rules and a content-script stylesheet, no script) merges
and decodes the path into the URL, makes the answer text/plain and framable, and reads its text into the log as line
heights (reader_css). PORT= the port to build for (the reader writes to it from the answer's origin).
"""
import os, sys, stat, json
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'machine'))
sys.path.insert(0, os.path.join(HERE, '..', '..', '..', 'shared', 'py'))
import csslabel as L
from net_slot import SLOT, NW

GEN = 'js-minus-js/net/nodecss/build.py'
DOC = 'js-minus-js/net/nodecss/README.md'
UMAX = 48                  # URL bytes the server keeps (a longer URL is cut: 404)
NAB = 8                    # bytes a READ brings (layout.json net_parts = 4 parts of 2)
CMAX = 1000                # the counter wraps here
# A document computes style once before its linked sheets load (and requests the images that style picks), so the log comes
# in through an @import at the top of the document's one sheet: no rule applies until the log has loaded.
IMPORT = '@import url(log.css);'
BMAX = 240                 # a body's bytes (an index in style() must stay below 256)
PORT = int(os.environ.get('PORT', '9471'))   # the server's port: the reader, injected into other origins, writes to it
KMAX = 200                 # a forwarded body's characters (the reader's steps)
STEP = 50                  # ms per reader step
G = 16                     # fetch objects in the host (a fresh one per forwarded GET)


def eq(a, b): return f"(1 - min(1, max(({a}) - ({b}), ({b}) - ({a}))))"       # 1 iff a == b (integers)
def ne(a, b): return f"min(1, max(({a}) - ({b}), ({b}) - ({a})))"
def lt(a, b): return f"min(1, max(0, ({b}) - ({a})))"                           # 1 iff a < b
def v(n): return f"var(--{n})"
def prop(n, inherits=True):
    return f'@property --{n} {{ syntax: "<integer>"; inherits: {"true" if inherits else "false"}; initial-value: 0; }}'


def line(field, val):
    """the URL whose request logs `--field: val;` (relative: the page's directory is <www>, served at /devtools/)."""
    return f"url(\"./')];--{field}:{val};.q\")"


def pick(x, vals, out, base=16):
    """if() on the integer property x: vals[k] -> out(vals[k]) when x = vals[k] + 1, none at 0. style() only matches
    small integers (ENGINE_NOTES: a calc()-computed integer >= 256 never matches), so x is split into base-16 digits,
    nested ifs, the low digit innermost."""
    vals = sorted(vals)
    hi = max(vals) + 1
    nd = 1
    while base ** nd <= hi: nd += 1
    def rec(d, prefix, cands):
        if d < 0:
            return out(cands[0] - 1)
        groups = {}
        for c in cands: groups.setdefault((c // base ** d) % base, []).append(c)
        return "if(" + "; ".join(f"style(--{x}{d}: {g}): {rec(d - 1, prefix, cs)}" for g, cs in sorted(groups.items())) + "; else: none)"
    digits = " ".join(f"--{x}{d}: mod(round(down, var(--{x}) / {base ** d}), {base});" for d in range(nd))
    return digits, rec(nd - 1, '', [c + 1 for c in vals]), [f"{x}{d}" for d in range(nd)]


class Writers:
    """elements that each request one line, `--field: val`, while their need (a :root property --n-<name>) is 1."""
    def __init__(self): self.needs, self.rules, self.props, self.ids = [], [], set(), []
    def add(self, name, field, need, val, vals):
        digits, img, ps = pick('x', vals, lambda k: line(field, k))
        self.needs.append((name, need)); self.props.update(ps); self.ids.append(name)
        self.rules.append(f"#e-{name} {{ --x: calc(var(--n-{name}) * (({val}) + 1)); {digits} background-image: {img}; }}")
    def css(self):
        return ([prop(f"n-{n}") for n, _ in self.needs] + [prop('x', False)] + [prop(p, False) for p in sorted(self.props)]
                + [":root { " + " ".join(f"--n-{n}: calc({e});" for n, e in self.needs) + " }"] + self.rules
                + ["i { position: absolute; left: 0; top: 0; width: 1px; height: 1px; }"])
    def html(self): return ''.join(f'<i id="e-{n}"></i>' for n in self.ids)


def digits(x): return f"calc(1 + min(1, max(0, {x} - 9)) + min(1, max(0, {x} - 99)))"


# ---------------- the routes
def routes(files):
    """[(names, body bytes)] of the static routes: a file answers to its path, with or without a leading /."""
    out = [(['', '/', 'index.txt', '/index.txt'], b'node.css: this answer was computed by CSS in a headless Chrome.\n')]
    for path, rel in files:
        data = open(path, 'rb').read()
        if len(data) > BMAX: sys.exit(f'{path}: {len(data)} bytes, more than {BMAX}')
        out.append(([rel, '/' + rel], data))
    return out


def server_css(static):
    nst = len(static)
    R_E6, R_E5, R_COUNT = nst + 1, nst + 2, nst + 3            # route ids: 0 = none (404 or failed), 1.. the static ones
    css = [L.header(GEN, DOC),
           L.section('The log fields', "what log.css declares on html: the request, the server's state slots, answers, commit (build.py)"),
           IMPORT]
    R_FWD = nr = R_COUNT + 1                                   # an http(s) URL: forwarded
    SLOTF = (('un', UMAX), ('rt', nr), ('bp', BMAX), ('bl', BMAX), ('cn', CMAX - 1), ('fg', G - 1))
    fields = ['qh', 'ql', 'kh', 'kl', 'st', 'live', 'hdone', 'fl'] + [f"{f}{s}" for f, _ in SLOTF for s in (0, 1)] \
        + [f"u{i}" for i in range(UMAX)] + [f"ab{k}" for k in range(NAB)] + [f"h{k}{c}" for k in range(1, KMAX + 1) for c in 'abc']
    css += [prop(f) for f in fields]
    derived = []          # (name, expression) on :root, inherited by the writers
    def d(n, e): derived.append((n, e))
    # the request, and whether it is new (not the word the server last committed)
    d('s', "calc(1 - mod(var(--ql), 2))")                      # the word's seq bit (K = 1 + word: L's bit 0 is its opposite)
    d('H', "round(down, var(--qh) / 2)")
    d('K', "calc(var(--H) * 1024 + var(--ql))")
    d('ok', f"calc(min(1, var(--K)) * {eq('mod(var(--qh), 2)', v('s'))})")          # both halves are of one word
    d('new', f"calc(var(--ok) * (1 - {eq(v('H'), v('kh'))} * {eq(v('ql'), v('kl'))}))")
    d('w', "calc(var(--K) - 1)"); d('op', "mod(round(down, var(--w) / 2), 4)"); d('arg', "round(down, var(--w) / 8)")
    for o in range(4): d(f'o{o}', f"calc({eq(v('op'), o)})")
    # the state the last word left: slot 1 - s
    for f, _ in SLOTF:
        d(f + 'p', f"calc(var(--s) * var(--{f}0) + (1 - var(--s)) * var(--{f}1))")
    # op 0: two URL bytes (b1 only if not 0, as net/server.js)
    d('b0', "mod(var(--arg), 256)"); d('b1', "round(down, var(--arg) / 256)")
    d('c0', "min(1, var(--b0))"); d('c1', "min(1, var(--b1))")
    # op 1: GET, the route of the URL u0 … u<un - 1>
    def lit(i, c): return eq(v(f'u{i}'), c)
    def whole(name):
        b = name.encode('latin1')
        if len(b) > UMAX: return '0'
        return ' * '.join([eq(v('unp'), len(b))] + [lit(i, c) for i, c in enumerate(b)])
    def prefix(name):
        b = name.encode('latin1')
        return ' * '.join([f"min(1, max(0, var(--unp) - {len(b) - 1}))"] + [lit(i, c) for i, c in enumerate(b)])
    for r, (names, _) in enumerate(static, 1):
        d(f'm{r}', "calc(min(1, " + ' + '.join(whole(n) for n in names) + "))")
    d(f'm{R_E6}', f"calc({prefix('/echo/')})"); d(f'm{R_E5}', f"calc({prefix('echo/')})")
    d(f'm{R_COUNT}', f"calc(min(1, {whole('/count')} + {whole('count')}))")
    d(f'm{R_FWD}', f"calc(min(1, {prefix('http:')} + {prefix('https:')}))")      # forwarded (the fetch chain and the reader)
    d('r', "calc(" + ' + '.join(f"{r} * var(--m{r})" for r in range(1, nr + 1)) + ")")
    d('hit', "min(1, var(--r))")
    d('gst', f"calc((1 - var(--m{R_FWD})) * (var(--hit) * 201 + (1 - var(--hit)) * 405) + var(--m{R_FWD}) * {eq(v('hdone'), 1)} * 201)")  # status + 1: 200, 404; 0 = failed
    # a forwarded body, from the reader's lines: h<k> = the height of its first k lines, a character a line, each (code - 30) px
    for k in range(1, KMAX + 1):
        d(f'H{k}', f"calc(var(--h{k}a) * 1024 + var(--h{k}b) * 32 + var(--h{k}c))")
    hk = lambda k: v(f'H{k}') if k else '0'
    d('fn', "calc(" + " + ".join(f"min(1, max(0, {hk(k)} - {hk(k - 1)}))" for k in range(1, KMAX + 1)) + ")")   # its length
    for i in range(KMAX):
        dd = f"({hk(i + 1)} - {hk(i)})"
        d(f'fb{i}', f"calc(({dd} + 30) * min(1, max(0, {dd} - 1)) * min(1, max(0, 97 - {dd})) + 63 * (1 - min(1, max(0, {dd} - 1)) * min(1, max(0, 97 - {dd}))))")
    d('cng', f"calc(mod(var(--cnp) + var(--m{R_COUNT}), {CMAX}))")          # the counter after this GET
    lens = ' + '.join(f"var(--m{r}) * {len(b)}" for r, (_, b) in enumerate(static, 1))
    d('gbl', f"calc({lens} + var(--m{R_E6}) * max(0, var(--unp) - 6) + var(--m{R_E5}) * max(0, var(--unp) - 5)"
             f" + var(--m{R_COUNT}) * {digits(v('cng'))} + var(--m{R_FWD}) * var(--fn) * {eq(v('hdone'), 1)})")
    # a forwarded GET (F): clear hdone, then (once the log shows it clear) start: the generation fg and the URL's length fl;
    # the ticker signals the host while it runs, the reader sets hdone when it has read the body; then the answer, the commit
    d('F', f"calc(var(--new) * var(--o1) * var(--m{R_FWD}))")
    d('fgc', "calc(var(--s) * var(--fg1) + (1 - var(--s)) * var(--fg0))")                # the generation in this word's slot
    d('fgn', f"calc(var(--F) * mod(var(--fgp) + 1, {G}) + (1 - var(--F)) * var(--fgp))")
    d('fst', f"calc({eq(v('fgc'), v('fgn'))} * {eq(v('fl'), v('unp'))})")                  # started
    d('fdone', f"calc(var(--fst) * min(1, var(--hdone)))")          # hdone 1: read, 2: the load failed
    d('fgate', "calc(1 - var(--F) + var(--F) * var(--fdone))")                            # (1 except while forwarding)
    d('sig', f"calc(var(--F) * var(--fst) * {eq(v('hdone'), 0)} * (var(--fgn) + 1))")
    # the new slot values
    # (a URL past UMAX bytes stops growing: the bytes past it are dropped, so it matches no route and answers 404)
    d('unn', f"min({UMAX}, calc(var(--unp) + var(--o0) * (var(--c0) + var(--c1)) - var(--o1) * var(--unp)))")
    d('rtn', "calc(var(--o1) * var(--r) + (1 - var(--o1)) * var(--rtp))")
    d('bln', "calc(var(--o1) * var(--gbl) + (1 - var(--o1)) * var(--blp))")
    d('bpn', f"calc((1 - var(--o1)) * var(--bpp) + var(--o2) * (min(var(--blp), var(--bpp) + {NAB}) - var(--bpp)))")
    d('cnn', "calc(var(--o1) * var(--cng) + (1 - var(--o1)) * var(--cnp))")
    # op 2: READ, bytes bp … bp + 7 of the route rt (the URL bytes stay in the log after the GET: /echo/ reads them)
    d('cnd', digits(v('cnp')))
    d('eo', f"calc(6 * {eq(v('rtp'), R_E6)} + 5 * {eq(v('rtp'), R_E5)})")
    for k in range(NAB):
        d(f'i{k}', f"calc(var(--bpp) + {k})")
        d(f'j{k}', f"calc(var(--eo) + var(--i{k}))")
    def table(k):
        br = [f"style(--rtp: {r}): if(" + "; ".join(f"style(--i{k}: {i}): {c}" for i, c in enumerate(b)) + "; else: 0)"
              for r, (_, b) in enumerate(static, 1)]
        echo = "if(" + "; ".join(f"style(--j{k}: {i}): var(--u{i})" for i in range(UMAX)) + "; else: 0)"
        br += [f"style(--rtp: {R_E6}): {echo}", f"style(--rtp: {R_E5}): {echo}",
               f"style(--rtp: {R_COUNT}): calc(48 + mod(round(down, var(--cnp) / pow(10, max(0, var(--cnd) - 1 - var(--i{k})))), 10))",
               f"style(--rtp: {R_FWD}): if(" + "; ".join(f"style(--i{k}: {i}): var(--fb{i})" for i in range(KMAX)) + "; else: 0)"]
        return "if(" + "; ".join(br) + "; else: 0)"
    for k in range(NAB): d(f'by{k}', table(k))
    css += [prop(n) for n, _ in derived]
    css += [L.section('The server', "one load: read the log, compute the word's answer and state, write what the log lacks"),
            L.group('Derived values', "the request, the last word's state (slot 1 - seq), the route, the new state, the body's bytes"),
            ":root { " + " ".join(f"--{n}: {e};" for n, e in derived) + " }"]
    # the writers: phase 1 (the new slot, the URL bytes, the answers), then the commit once all of phase 1 is in the log
    W = Writers()
    for s in (0, 1):
        on = f"var(--new) * {eq(v('s'), s)}"
        for f, vmax in SLOTF:
            gate = {'fg': f" * (1 - var(--F) + var(--F) * {eq(v('hdone'), 0)})", 'bl': " * var(--fgate)"}.get(f, '')
            W.add(f"{f}{s}", f"{f}{s}", f"{on} * {ne(v(f + str(s)), v(f + 'n'))}{gate}", v(f + 'n'), range(vmax + 1))
    W.add('hdone', 'hdone', f"var(--F) * (1 - var(--fst)) * {ne(v('hdone'), 0)}", '0', [0])
    W.add('fl', 'fl', f"var(--F) * {eq(v('hdone'), 0)} * {ne(v('fl'), v('unp'))}", v('unp'), range(UMAX + 1))
    for i in range(UMAX):
        w0, w1 = f"var(--c0) * {eq(v('unp'), i)}", f"var(--c1) * {eq('var(--unp) + var(--c0)', i)}"
        val = f"{w0} * var(--b0) + {w1} * var(--b1)"
        W.add(f"u{i}", f"u{i}", f"var(--new) * var(--o0) * ({w0} + {w1}) * {ne(v(f'u{i}'), val)}", val, range(1, 256))
    W.add('st', 'st', f"var(--new) * var(--o1) * {ne(v('st'), v('gst'))} * var(--fgate)", v('gst'), [0, 201, 405])
    for k in range(NAB):
        val = f"{lt(v(f'i{k}'), v('blp'))} * (var(--by{k}) + 1)"
        W.add(f"ab{k}", f"ab{k}", f"var(--new) * var(--o2) * {ne(v(f'ab{k}'), val)}", val, range(257))
    phase1 = [n for n, _ in W.needs]
    css += [prop('done1'), ":root { --done1: calc(var(--new) * var(--fgate) * (1 - min(1, " + " + ".join(f"var(--n-{n})" for n in phase1) + "))); }"]
    W.add('kh', 'kh', f"var(--done1) * {ne(v('kh'), v('H'))}", v('H'), range(513))
    W.add('kl', 'kl', f"var(--done1) * {ne(v('kl'), v('ql'))}", v('ql'), range(1024))
    W.add('live', 'live', "1 - var(--live)", "1", [1])
    # the seed: while the log shows no open block, an image CSP blocks; its console message's source is the document's URL
    css += [L.group('The seed', "a CSP violation while live isn't 1: Chrome logs the document's URL, whose query opens the block"),
            "#seed { position: absolute; width: 1px; height: 1px; background-image: if(style(--live: 1): none; else: url(data:,)); }",
            L.group('The signal', "the host's slot scrolls to #t: 100 px per (fetch generation + 1) while a forwarded GET runs"),
            f"html, body {{ margin: 0; overflow: hidden; }} #t {{ position: absolute; top: 0; left: calc(var(--sig) * {SLOT}px); width: {SLOT}px; height: {SLOT}px; }}"]
    css += [L.group('Writers', "phase 1: the new slot, URL bytes, answers; then kh, kl (the commit); live once the block is open")]
    css += W.css()
    return css, W


def write_server(www, static):
    css, W = server_css(static)
    text = "\n".join(css) + "\n"
    L.check(text, 'nodecss/build.py server.css')
    open(os.path.join(www, 'server.css'), 'w').write(text)
    for a, b in (('s0', 's1'), ('s1', 's0')):
        open(os.path.join(www, a + '.html'), 'w').write(f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>node.css server</title>
<meta http-equiv="Content-Security-Policy" content="img-src 'self'">
<meta http-equiv="refresh" content="0; url={b}.html?}}{{}}html{{#t">
<link rel="stylesheet" href="server.css">
</head><body><i id="seed"></i>{W.html()}<div id="t"></div></body></html>
""")


def write_modems(www, nparts=4):
    css = [L.header(GEN, DOC), L.section('A modem', 'its height is the request; #t stands at the answers of its two parts (build.py)'), IMPORT]
    fields = ['qh', 'ql', 'kh', 'kl', 'st'] + [f"ab{k}" for k in range(NAB)]
    der = ['k', 'H', 'L', 's', 'op', 'valid', 'wqh'] + [f"R{j}" for j in range(nparts)] + [f"a{j}" for j in range(nparts)]
    css += [prop(f) for f in fields + der]
    css += [L.group('The request and the answers', 'K = 100vh - NW; the answers count once the server committed K')]
    rt = [f"--k: max(0, calc(100vh / 1px - {NW}));", "--H: round(down, var(--k) / 1024);", "--L: mod(var(--k), 1024);",
          "--s: calc(min(1, var(--k)) * (1 - mod(var(--L), 2)));", "--op: mod(round(down, (var(--k) - 1) / 2), 4);",
          f"--valid: calc(min(1, var(--k)) * {eq(v('kh'), v('H'))} * {eq(v('kl'), v('L'))});",
          "--wqh: calc(2 * var(--H) + var(--s));"]
    for j in range(nparts):
        a, b = f"var(--ab{2 * j})", f"var(--ab{2 * j + 1})"
        rd = f"max(0, {a} - 1) + 256 * max(0, {b} - 1) + 65536 * (min(1, {a}) + min(1, {b}))"
        rt.append(f"--a{j}: calc({eq(v('op'), 1)} * {'var(--st)' if j == 0 else '0'} + {eq(v('op'), 2)} * ({rd}));")
        rt.append(f"--R{j}: calc(var(--valid) * (1 + 2 * var(--s) + 4 * var(--a{j})));")
    css += [":root { " + " ".join(rt) + " }",
            "html, body { margin: 0; overflow: hidden; }", f"#t {{ position: absolute; width: {SLOT}px; height: {SLOT}px; }}"]
    css += [f".m{i} #t {{ left: calc(var(--R{2 * i}) * 1px); top: calc(var(--R{2 * i + 1}) * 1px); }}" for i in range(nparts // 2)]
    css += [L.group('The sender (modem 0)', 'qh and ql, while the log has another request')]
    W = Writers()
    W.add('qh', 'qh', f"min(1, var(--k)) * {ne(v('qh'), v('wqh'))}", v('wqh'), range(1026))
    W.add('ql', 'ql', f"min(1, var(--k)) * {ne(v('ql'), v('L'))}", v('L'), range(1024))
    css += W.css()
    text = "\n".join(css) + "\n"
    L.check(text, 'nodecss/build.py modem.css')
    open(os.path.join(www, 'modem.css'), 'w').write(text)
    for i in range(nparts // 2):
        for a, b in (('a', 'b'), ('b', 'a')):
            open(os.path.join(www, f"nm{i}{a}.html"), 'w').write(f"""<!DOCTYPE html>
<html class="m{i}"><head><meta charset="utf-8"><title>node.css modem {i}</title>
<meta http-equiv="refresh" content="1; url=nm{i}{b}.html#t">
<link rel="stylesheet" href="modem.css">
</head><body>{W.html() if i == 0 else ''}<div id="t"></div></body></html>
""")


# ---------------- forwarding: the host, the fetch chain that spells the URL as a path, the extension that reads the answer
SAFE = set(b'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._!$&\'()*+,;=:@%')
def enc(c):
    """a URL byte as it goes into a path component: / ? ~ become escapes the extension's rules decode, others the
    percent escape Chrome would send anyway (so the symlink's name is what the DevTools server sees)."""
    return {47: '~s', 63: '~q', 126: '%7E'}.get(c) or (chr(c) if c in SAFE else f'%{c:02X}')
def comp(*cs):
    n = ''.join(enc(c) for c in cs)
    return n.replace('.', '~d') if n in ('.', '..') else n      # (a dot segment would be dropped from the URL)
CODES = range(32, 127)


def write_fetcher(www):
    """acc/: a symlink to . for every component (one or two URL bytes), so a path of them is served from acc/; the chain's
    documents A<k> (byte 2k) and B<k>_<c> (byte 2k + 1, after c), each one <object> per next byte, CSS showing the one the
    log's URL has; at the URL's end go.html, which the extension's rules turn into the URL. The host shows a fresh fetch
    object per forwarded GET, when its ticker (the server) signals one."""
    acc = os.path.join(www, 'acc'); os.makedirs(acc, exist_ok=True)
    names = {comp(a) for a in CODES} | {comp(a, b) for a in CODES for b in CODES}
    have = set(os.listdir(acc))
    for n in names - have: os.symlink('.', os.path.join(acc, n))
    att = lambda u: u.replace('&', '&amp;').replace('"', '&quot;')       # (and data="./…": a component like s: is no scheme)
    base = "html, body { margin: 0; overflow: hidden; } object { display: none; position: absolute; left: 0; top: 0; width: 100px; height: 100px; border: 0; }"
    for k in range(UMAX // 2 + 1):
        for half in 'AB':
            i = 2 * k + (half == 'B')
            css = [L.header(GEN, DOC), L.section(f'Fetch chain: URL byte {i}', 'show the object of the byte the log has, or the end (build.py write_fetcher)'),
                   '@import url(/devtools/log.css);', prop(f'u{i}'), prop('fl'), prop('sel'),
                   f":root {{ --sel: calc({lt(i, v('fl'))} * var(--u{i}) + {eq(i, v('fl'))}); }}",
                   ".end { display: if(style(--sel: 1): block; else: none); }",
                   # an object whose load fails (no such host, too many redirects) shows its children: the failure, hdone 2
                   ".fail { display: block; width: 1px; height: 1px; background-image: url(\"/devtools/')];--hdone:2;.q\"); }"]
            css += [f".c{c} {{ display: if(style(--sel: {c}): block; else: none); }}" for c in CODES]
            text = "\n".join(css) + "\n"; L.check(text, f'{half}{k}.css'); open(os.path.join(acc, f'{half}{k}.css'), 'w').write(text)
        head = lambda half: f'<!DOCTYPE html>\n<html><head><meta charset="utf-8"><style>{base}</style><link rel="stylesheet" href="/devtools/acc/{half}{k}.css"></head><body>'
        if k < UMAX // 2:
            open(os.path.join(acc, f'A{k}.html'), 'w').write(head('A') + ''.join(f'<object class="c{c}" data="B{k}_{c}.html"></object>' for c in CODES)
                                                          + '<object class="end" data="go.html"><i class="fail"></i></object></body></html>\n')
            for a in CODES:
                open(os.path.join(acc, f'B{k}_{a}.html'), 'w').write(head('B') + ''.join(f'<object class="c{c}" data="./{att(comp(a, c))}/A{k + 1}.html"></object>' for c in CODES)
                                                                  + f'<object class="end" data="./{att(comp(a))}/go.html"><i class="fail"></i></object></body></html>\n')
        else:
            open(os.path.join(acc, f'A{k}.html'), 'w').write(head('A') + '<object class="end" data="go.html"><i class="fail"></i></object></body></html>\n')
    for a, b in (('host0', 'host1'), ('host1', 'host0')):
        # the ticker's #t scrolls the slot .ts to 100 px x the signal; its scroll timeline gives --sig, which shows object sig - 1.
        # Every forwarded GET's chain stays in this document's frame tree, so it reloads every 10 minutes (a fetch running then
        # starts again: the ticker still signals it)
        open(os.path.join(www, a + '.html'), 'w').write(f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>node.css</title>
<meta http-equiv="refresh" content="600; url={b}.html">
<style>
@property --sig {{ syntax: "<integer>"; inherits: true; initial-value: 0; }}
@keyframes sig {{ from {{ --sig: 0; }} to {{ --sig: {G + 1}; }} }}
html, body {{ margin: 0; }}
body {{ timeline-scope: --ts; animation: sig linear both; animation-timeline: --ts; }}
.ts {{ position: absolute; left: 0; top: 0; width: {SLOT}px; height: {SLOT}px; overflow: hidden; scroll-timeline: --ts x; }}
.ts iframe {{ display: block; border: 0; width: {(G + 2) * SLOT}px; height: {SLOT}px; }}
object {{ display: none; position: absolute; left: 0; top: 0; width: 100px; height: 100px; border: 0; }}
{chr(10).join(f'.f{j} {{ display: if(style(--sig: {j + 1}): block; else: none); }}' for j in range(G))}
</style></head><body><div class="ts"><iframe src="s0.html?}}{{}}html{{#t"></iframe></div>{''.join(f'<object class="f{j}" data="acc/A0.html"></object>' for j in range(G))}</body></html>
""")


def reader_css():
    """the injected reader: the answer's text one character a line (break-all, 1 px wide), each line (code - 30) px tall
    (a face per character with that ascent), clamped to k lines while k counts up; <head>, sized by the anchor of <pre>'s
    height, is the container whose ::before reads it (100cqi) and writes it to the server's log, three base-32 digits."""
    def url(f, val): return f"url(\"http://127.0.0.1:{PORT}/devtools/')];--{f}:{val};.q\")"
    out = [L.header(GEN, DOC), L.section('The reader', "injected into every forwarded answer: its text's line heights into the server's log (build.py)")]
    out += [f'@font-face {{ font-family: nrd; src: local("DejaVu Sans Mono"), local("Liberation Mono"); unicode-range: U+{c:04X}; ascent-override: {c - 30}%; descent-override: 0%; line-gap-override: 0%; }}' for c in CODES]
    p = lambda n, inh=True: prop(n, inh)
    out += [p('nrk'), p('nrw'), p('nrH', False), p('nrkh'), p('nrkl')] + [p(f'nrd{j}', False) for j in range(3)]
    out += [f"@keyframes nrk {{ from {{ --nrk: 1; }} to {{ --nrk: {KMAX + 1}; }} }}",
            "@keyframes nrw { 0% { --nrw: 0; animation-timing-function: step-end; } 50% { --nrw: 1; animation-timing-function: step-end; } 100% { --nrw: 1; } }",
            f"html {{ animation: nrk {KMAX * STEP}ms steps({KMAX}) 500ms both, nrw {STEP}ms linear 500ms {KMAX}; --nrkh: round(down, var(--nrk) / 16); --nrkl: mod(var(--nrk), 16); }}",
            "body { margin: 0 !important; }",
            "pre { anchor-name: --nrp; font: 100px/normal nrd !important; white-space: break-spaces !important; word-break: break-all !important;"
            " line-break: anywhere !important; overflow-wrap: normal !important; width: 1px !important; margin: 0 !important; display: -webkit-box !important;"
            " -webkit-box-orient: vertical !important; -webkit-line-clamp: var(--nrk) !important; overflow: hidden !important; }",
            "head { display: block !important; position: absolute !important; left: 0; top: 0; height: 1px; width: anchor-size(--nrp height); container-type: inline-size; }",
            "head > * { display: none !important; }"]
    def layer(j):
        ks = []
        for kh in range(KMAX // 16 + 1):
            inner = [f"style(--nrkl: {kl}): if(" + "; ".join(f"style(--nrd{j}: {dg}): {url(f'h{kh * 16 + kl}{chr(97 + j)}', dg)}" for dg in range(32)) + "; else: none)"
                     for kl in range(16) if 1 <= kh * 16 + kl <= KMAX]
            if inner: ks.append(f"style(--nrkh: {kh}): if(" + "; ".join(inner) + "; else: none)")
        return "if(style(--nrw: 1): if(" + "; ".join(ks) + "; else: none); else: none)"
    out.append("head::before { content: ''; display: block; height: 1px; --nrH: round(calc(100cqi / 1px));"
               " --nrd0: round(down, var(--nrH) / 1024); --nrd1: mod(round(down, var(--nrH) / 32), 32); --nrd2: mod(var(--nrH), 32);"
               f" background-image: {layer(0)}, {layer(1)}, {layer(2)}, if(style(--nrk: {KMAX + 1}): {url('hdone', 1)}; else: none); }}")
    text = "\n".join(out) + "\n"; L.check(text, 'reader.css')
    return text


def write_extension(www):
    """ext/: no script: the reader (content_scripts css), and declarativeNetRequest rules that merge go.html's path into
    the URL (one hop merges up to 8 components), decode the escapes and redirect there, and make the answer readable:
    text/plain, framable, no CSP, no download."""
    ext = os.path.join(www, 'ext'); os.makedirs(ext, exist_ok=True)
    H = r"^http://127\.0\.0\.1:(\d+)/devtools/"
    rules = []
    def red(prio, rx, sub): rules.append({"id": len(rules) + 1, "priority": prio, "condition": {"regexFilter": rx, "resourceTypes": ["sub_frame", "object"]},
                                          "action": {"type": "redirect", "redirect": {"regexSubstitution": sub}}})
    C = "([^/]+)"
    for n in range(2, 9):         # exactly n components: merge them all
        red(10, H + "acc/" + "/".join([C] * n) + r"/go\.html$", r"http://127.0.0.1:\1/devtools/acc/" + "".join(f"\\{g}" for g in range(2, n + 2)) + "/go.html")
    red(9, H + "acc/" + "/".join([C] * 7) + r"/(.+/go\.html)$", r"http://127.0.0.1:\1/devtools/acc/\2\3\4\5\6\7\8/\9")
    red(10, H + r"acc/([^/]+)/go\.html$", r"http://127.0.0.1:\1/devtools/fwd?u=\2")
    for e, ch in (('s', '/'), ('q', '?'), ('d', '.')):
        for m in (4, 3, 2, 1):
            red(4 + m, r"^(http://127\.0\.0\.1:\d+/devtools/fwd\?u=.*?)" + "(.*?)".join([f"~{e}"] * m) + "(.*)$",
                ch.join(f"\\{g}" for g in range(1, m + 2)))
    red(1, r"^http://127\.0\.0\.1:\d+/devtools/fwd\?u=([^~]+)$", r"\1")
    rules.append({"id": len(rules) + 1, "priority": 1, "condition": {"resourceTypes": ["sub_frame", "object"], "excludedRequestDomains": ["127.0.0.1", "localhost"]},
                  "action": {"type": "modifyHeaders", "responseHeaders": [
                      {"header": "content-type", "operation": "set", "value": "text/plain; charset=utf-8"}] + [
                      {"header": h, "operation": "remove"} for h in ("x-frame-options", "content-security-policy", "content-disposition",
                                                                     "x-content-type-options", "cross-origin-embedder-policy", "cross-origin-resource-policy")]}})
    json.dump(rules, open(os.path.join(ext, 'rules.json'), 'w'), indent=1)
    json.dump({"manifest_version": 3, "name": "node.css", "version": "1", "description": "node.css's forwarding: rules and CSS, no script",
               "permissions": ["declarativeNetRequest"], "host_permissions": ["<all_urls>"],
               "declarative_net_request": {"rule_resources": [{"id": "fwd", "enabled": True, "path": "rules.json"}]},
               "content_scripts": [{"matches": ["<all_urls>"], "exclude_matches": ["http://127.0.0.1/*", "http://localhost/*"],
                                    "css": ["reader.css"], "all_frames": True}]},
              open(os.path.join(ext, 'manifest.json'), 'w'), indent=1)
    open(os.path.join(ext, 'reader.css'), 'w').write(reader_css())


RUN = """#!/bin/sh
# run.sh [port] — node.css: this directory served by an unmodified headless Chrome, whose CSS answers the page's fetches.
# Open http://127.0.0.1:<port>/devtools/js_in_css.svg (the page, as an XML type: DevTools serves .svg, not .xhtml).
# Every flag is stock Chrome; the only process is the browser. CHROME=/path picks the binary; NOSANDBOX=1 adds
# --no-sandbox (containers without user namespaces). Chrome truncates the log at start; the server's first load opens it.
# The extension (ext/: rules and CSS, no script) does the forwarding; its reader writes to the port the build was for.
cd "$(dirname "$0")" && D=$(pwd) && P=${1:-@PORT@}
[ "$P" = @PORT@ ] || echo "run.sh: built for port @PORT@ (PORT=$P python3 build.py ... to forward on $P)" >&2
U=$(mktemp -d)                  # remote debugging needs a non-default profile
exec ${CHROME:-chromium} --headless=new ${NOSANDBOX:+--no-sandbox} --user-data-dir="$U" \\
  --remote-debugging-port="$P" --custom-devtools-frontend="file://$D/" \\
  --enable-logging --log-file="$D/log.css" --log-level=0 \\
  --load-extension="$D/ext" --disable-extensions-except="$D/ext" \\
  --disable-features=LocalNetworkAccessChecks,PrivateNetworkAccessSendPreflights,BlockInsecurePrivateNetworkRequests \\
  --disable-background-networking --disable-component-update --no-first-run \\
  "http://127.0.0.1:$P/devtools/host0.html"
"""


def main():
    www = sys.argv[1]
    os.makedirs(www, exist_ok=True)
    files = []
    for f in sys.argv[2:]:
        if os.path.isdir(f):
            for dp, _, fs in os.walk(f):
                for n in sorted(fs): files.append((os.path.join(dp, n), os.path.relpath(os.path.join(dp, n), f)))
        else: files.append((f, os.path.basename(f)))
    static = routes(sorted(files, key=lambda x: x[1]))
    write_server(www, static)
    write_modems(www)
    write_fetcher(www)
    write_extension(www)
    p = os.path.join(www, 'run.sh'); open(p, 'w').write(RUN.replace('@PORT@', str(PORT))); os.chmod(p, os.stat(p).st_mode | stat.S_IXUSR)
    open(os.path.join(www, 'log.css'), 'a').close()
    print(www, 'routes:', ', '.join(n[0] or '""' for n, _ in static), '/echo/<text> /count, http(s)://… forwarded; port', PORT)


if __name__ == '__main__':
    main()
