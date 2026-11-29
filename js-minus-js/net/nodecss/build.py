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
  server, slot s = the word's seq:  un rt bph bpl blh bll cn fg  + s: URL length, route, body position and length (1024 h + l),
                                    counter, fetch generation
  server, URL bytes:  u<i>h, u<i>l (byte i of the URL: 16 h + l)
  server, answers:  st (status + 1 of the last GET), ab<k> (READ byte k + 1; 0 = none)
  server, forwarding:  fl (the URL's length for the fetch chain), hdone (2: the answer didn't load), rw (cleared to 0 at a
                       fetch's start); the reader: rc<j>, rw (a window of the answer, below)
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

Forwarding (README.md "Forwarding"): the ticker signals the host (host0.html, the tab, by a fragment scroll of its slot)
to show a fresh fetch object; the fetch chain is one document, x.html, nested a frame per URL byte: each instance reads
its depth from its viewport's width, shows the object for that byte of the URL (`data="#.<byte>"`), and the extension's
rule moves the fragment's byte into the query, so the frame at depth d is x.html?u=<the URL's first d bytes>; at the end
a rule redirects to the URL. The extension (ext/: declarativeNetRequest rules, a content-script stylesheet and two
fonts, no script) makes the answer windows-1252 text/plain and framable, and reads it into the log as line heights,
a window of W characters at a time: the window the server wants travels down the chain as the frames' height.
PORT= the port to build for (the reader writes to it from the answer's origin); UMAX= the longest URL it keeps.
"""
import os, sys, stat, json
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'machine'))
sys.path.insert(0, os.path.join(HERE, '..', '..', '..', 'shared', 'py'))
import csslabel as L
from net_slot import SLOT, NW

GEN = 'js-minus-js/net/nodecss/build.py'
DOC = 'js-minus-js/net/nodecss/README.md'
# The fetch chain is a frame per URL byte, and Chrome allows 1,000 frames in a page (Page::kMaxNumberOfFrames), so a URL
# is at most ~990 bytes there; the server keeps UMAX of them (a longer URL stops growing: it matches no route, 404)
UMAX = int(os.environ.get('UMAX', '960'))
UPRE = 64                  # the URL bytes the routes look at (a static route's name is at most this long)
NAB = 8                    # bytes a READ brings (layout.json net_parts = 4 parts of 2)
KD = 4                     # base-32 digits of a slot's K (K = 1024 H + L < 2^20)
CMAX = 1000                # the counter wraps here
# A document computes style once before its linked sheets load (and requests the images that style picks), so the log comes
# in through an @import at the top of the document's one sheet: no rule applies until the log has loaded.
IMPORT = '@import url(log.css);'
BMAX = 4096                # a static body's bytes (its bytes are a table in the server's CSS)
PORT = int(os.environ.get('PORT', '9471'))   # the server's port: the reader, injected into other origins, writes to it
WIN = 32                   # the reader's window: characters of the answer per read (a multiple of NAB)
WMAX = 4096                # windows the host can signal: an answer is read up to WIN * WMAX = 128 KiB
STEP = int(os.environ.get('STEP', '80'))    # ms per reader step (a line of the answer; at 40 a loaded machine skips steps)
DSTEP = 0.75               # + ms per frame of the chain above the answer: each frame there makes every frame ~0.36 ms dearer
HM = 258                   # line heights are read mod HM: 0 (no line: the end), 1 (an empty line: "\n"), byte + 2
# The window signal R = 4 window + 2 retry + (fetch generation mod 2); the reader tags each value it writes with
# 1 + (window mod 2) + 2 (generation mod 2), so a value an earlier window or fetch left (or none: 0) never passes
TAGS = 4
G = 64                     # fetch objects in the host (a fresh one per forwarded GET)
BASEW = 100                # the chain's frames are BASEW + depth px wide and BASEH + window px tall
BASEH = 100


def eq(a, b): return f"(1 - min(1, max(({a}) - ({b}), ({b}) - ({a}))))"       # 1 iff a == b (integers)
def ne(a, b): return f"min(1, max(({a}) - ({b}), ({b}) - ({a})))"
def lt(a, b): return f"min(1, max(0, ({b}) - ({a})))"                           # 1 iff a < b
def v(n): return f"var(--{n})"
def prop(n, inherits=True):
    return f'@property --{n} {{ syntax: "<integer>"; inherits: {"true" if inherits else "false"}; initial-value: 0; }}'


def line(field, val):
    """the URL whose request logs `--field: val;` (relative: the page's directory is <www>, served at /devtools/)."""
    return f"url(\"./')];--{field}:{val};.q\")"


def ndig(n):
    """hex digits that index 0 … n - 1"""
    nd = 1
    while 16 ** nd < n: nd += 1
    return nd


def digit_decls(x, n):
    """the hex digits of the integer property x, as properties x_0 (low) … (style() only matches small integers: ENGINE_NOTES,
    a calc()-computed integer >= 256 never matches)"""
    return " ".join(f"--{x}_{d}: mod(round(down, var(--{x}) / {16 ** d}), 16);" for d in range(ndig(n)))


def digit_props(x, n, inherits=True): return [prop(f"{x}_{d}", inherits) for d in range(ndig(n))]


def table(x, n, leaf, other='0', lo=0):
    """if() on x's hex digits (digit_decls): leaf(i) when x = i, for i in lo … n - 1; other elsewhere"""
    def rec(d, pre):
        if d < 0: return leaf(pre)
        opts = [g for g in range(16) if (pre * 16 + g) * 16 ** d < n and (pre * 16 + g + 1) * 16 ** d > lo]
        return "if(" + "; ".join(f"style(--{x}_{d}: {g}): {rec(d - 1, pre * 16 + g)}" for g in opts) + f"; else: {other})"
    return rec(ndig(n) - 1, 0)


def pick(x, vals, out, base=16):
    """if() on the integer property x: vals[k] -> out(vals[k]) when x = vals[k] + 1, none at 0, split into base-16 digits."""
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
    """elements that each request one line while their need (a :root property --n-<name>) is 1: `--field: val` (add), or
    `--field(i): val` for an index i and a value below nv (indexed: an element per block of BLK indices, inside a box
    shown only while i is in its block: Chrome computes no style inside a display: none box, so a load evaluates one
    block's if(), not all of them)."""
    BLK = 32
    def __init__(self): self.needs, self.rules, self.props, self.ids, self.blocks = [], [], set(), [], {}
    def _el(self, name, need, x, vals, out, block=None):
        digits, img, ps = pick('x', vals, out)
        self.props.update(ps)
        if block is None: self.needs.append((name, need)); self.ids.append(name)
        self.rules.append(f"#e-{name} {{ --x: calc(var(--n-{need[0] if block is not None else name}) * (({x}) + 1)); {digits} background-image: {img}; }}")
    def add(self, name, field, need, val, vals):
        self._el(name, need, val, vals, lambda k: line(field, k))
    def indexed(self, name, field, need, idx, nidx, val, nv):
        self.needs.append((name, need))
        for b0 in range(0, nidx, self.BLK):
            blk = b0 // self.BLK; n = min(self.BLK, nidx - b0)
            self._el(f"{name}-{blk}", (name,), f"mod({idx}, {self.BLK}) * {nv} + ({val})", range(n * nv),
                     lambda k, b0=b0: line(field(b0 + k // nv), k % nv), blk)
            self.blocks.setdefault(blk, []).append(f"{name}-{blk}")
        self.bidx = idx
    def css(self):
        blk = ([prop('wblk'), f":root {{ --wblk: round(down, {self.bidx} / {self.BLK}); }}"]
               + [f"#wb{b} {{ display: if(style(--wblk: {b}): block; else: none); }}" for b in self.blocks] if self.blocks else [])
        return ([prop(f"n-{n}") for n, _ in self.needs] + [prop('x', False)] + [prop(p, False) for p in sorted(self.props)]
                + [":root { " + " ".join(f"--n-{n}: calc({e});" for n, e in self.needs) + " }"] + blk + self.rules
                + ["i { position: absolute; left: 0; top: 0; width: 1px; height: 1px; }"])
    def html(self): return ''.join(f'<i id="e-{n}"></i>' for n in self.ids) + ''.join(
        f'<b id="wb{b}">' + ''.join(f'<i id="e-{n}"></i>' for n in ns) + '</b>' for b, ns in self.blocks.items())


def digits(x): return f"calc(1 + min(1, max(0, {x} - 9)) + min(1, max(0, {x} - 99)))"


# ---------------- the routes
def routes(files):
    """[(names, body bytes)] of the static routes: a file answers to its path, with or without a leading /."""
    out = [(['', '/', 'index.txt', '/index.txt'], b'node.css: this answer was computed by CSS in a headless Chrome.\n')]
    for path, rel in files:
        data = open(path, 'rb').read()
        if len(data) > BMAX: sys.exit(f'{path}: {len(data)} bytes, more than {BMAX}')
        if len(rel.encode('latin1')) + 1 > UPRE: sys.exit(f'{rel}: a name longer than {UPRE - 1} bytes')
        out.append(([rel, '/' + rel], data))
    return out


def server_css(static):
    nst = len(static)
    R_E6, R_E5, R_COUNT = nst + 1, nst + 2, nst + 3            # route ids: 0 = none (404 or failed), 1.. the static ones
    css = [L.header(GEN, DOC),
           L.section('The log fields', "what log.css declares on html: the request, the server's state slots, URL bytes, answers, the reader's window, commit (build.py)"),
           IMPORT]
    R_FWD = nr = R_COUNT + 1                                   # an http(s) URL: forwarded
    # a slot field is digits (<name><slot>d<i>, base b): a word mostly changes the low one, and a writer's if() has b leaves
    SLOTF = (('un', 32, 2), ('rt', nr + 1, 1), ('bp', 128, 3), ('bl', 128, 3), ('cn', 32, 2), ('fg', G, 1))   # (bp, bl < 2^21)
    sd = lambda f, s, i: f"{f}{s}d{i}"
    fields = ['qh', 'ql', 'kh', 'kl', 'st', 'live', 'hdone', 'fl0', 'fl1', 'rw', 'rr'] \
        + [sd(f, s, i) for f, _, n in SLOTF for s in (0, 1) for i in range(n)] + [f"ab{k}" for k in range(NAB)] + [f"rc{j}" for j in range(WIN + 1)] \
        + [f"k{s}d{i}" for s in (0, 1) for i in range(KD)] + ['n0', 'n1']
    # (the URL bytes u<i>h, u<i>l stay unregistered: tokens, read as var(--u<i>h, 0): a nibble a fresh log never got is 0,
    # and the writers write only what differs, so it never gets one)
    css += [prop(f) for f in fields]
    derived, dprops = [], []        # (name, expression) on :root, inherited by the writers; digit properties
    def d(n, e): derived.append((n, e))
    def dd(n, e, size):             # a derived value and its hex digits (for table())
        d(n, e); derived.append((None, digit_decls(n, size))); dprops.extend(digit_props(n, size))
    # the request, and whether it is new (not the word the server last committed)
    d('s', "calc(1 - mod(var(--ql), 2))")                      # the word's seq bit (K = 1 + word: L's bit 0 is its opposite)
    d('H', "round(down, var(--qh) / 2)")
    d('K', "calc(var(--H) * 1024 + var(--ql))")
    d('ok', f"calc(min(1, var(--K)) * {eq('mod(var(--qh), 2)', v('s'))})")          # both halves are of one word
    d('new', f"calc(var(--ok) * (1 - {eq(v('H'), v('kh'))} * {eq(v('ql'), v('kl'))}))")
    d('w', "calc(var(--K) - 1)"); d('op', "mod(round(down, var(--w) / 2), 4)"); d('arg', "round(down, var(--w) / 8)")
    for o in range(4): d(f'o{o}', f"calc({eq(v('op'), o)})")
    # which slot is this word's (t): not the seq bit, which a program that was stopped leaves out of step with the next
    # one's (its first word can have the seq of the word the stopped one left unfinished, and the state two words back is
    # then the other slot's: the URL so far, an old fetch generation). Each slot keeps the K it was written for (base-32
    # digits) and a counter mod 3, written once the K is all there: the newer slot's counter is the other's + 1. A new
    # word takes the older slot, unless the newer one already has its K
    for t in (0, 1): d(f'kv{t}', "calc(" + " + ".join(f"var(--k{t}d{i}) * {32 ** i}" for i in range(KD)) + ")")
    d('nm', f"calc({eq(v('n1'), 'mod(var(--n0) + 1, 3)')})")                                 # the newer slot
    d('kin', f"calc({eq('var(--nm) * var(--kv1) + (1 - var(--nm)) * var(--kv0)', v('K'))})")  # it is this word's
    d('t', "calc(var(--kin) * var(--nm) + (1 - var(--kin)) * (1 - var(--nm)))")
    # the state the last word left (slot 1 - t), and this word's slot as the log has it (c)
    val = lambda f, b, n, s: " + ".join(f"var(--{sd(f, s, i)}) * {b ** i}" for i in range(n))
    for f, b, n in SLOTF:
        d(f + 'p', f"calc(var(--t) * ({val(f, b, n, 0)}) + (1 - var(--t)) * ({val(f, b, n, 1)}))")
    d('fgc', "calc(var(--t) * var(--fg1d0) + (1 - var(--t)) * var(--fg0d0))")
    d('fl', "calc(var(--fl0) + 32 * var(--fl1))")
    # op 0: two URL bytes (b1 only if not 0, as net/server.js), at unp (b0) and unp + 1 (b1); every word but a URL's last
    # brings two, so b0 lands at an even position and b1 at an odd one
    d('b0', "mod(var(--arg), 256)"); d('b1', "round(down, var(--arg) / 256)")
    d('c0', "min(1, var(--b0))"); d('c1', "min(1, var(--b1))")
    dd('uq', "round(down, var(--unp) / 2)", UMAX // 2)
    for b, off in (('b0', 0), ('b1', 1)):       # the log's nibbles at the byte's position (whether it is there yet)
        for n in 'hl':
            d(f'g{b}{n}', table('uq', UMAX // 2, lambda q, n=n: f"var(--u{2 * q + off}{n}, 0)"))
    # op 1: GET, the route of the URL u0 … u<un - 1>
    for i in range(UPRE): d(f'uv{i}', f"calc(var(--u{i}h, 0) * 16 + var(--u{i}l, 0))")
    def lit(i, c): return eq(v(f'uv{i}'), c)
    def whole(name):
        b = name.encode('latin1')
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
    # a forwarded GET (F): clear hdone and rw, then (once the log shows them clear) start: the generation fg and the URL's
    # length fl; the host shows the generation's chain, whose answer the reader reads, window 0 first (rw: 1); a load that
    # fails writes hdone: 2
    d('F', f"calc(var(--new) * var(--o1) * var(--m{R_FWD}))")
    d('fgn', f"calc(var(--F) * mod(var(--fgp) + 1, {G}) + (1 - var(--F)) * var(--fgp))")
    d('fclr', "calc(" + " * ".join(eq(v(n), 0) for n in ['hdone', 'rw'] + [f'rc{j}' for j in range(WIN + 1)]) + ")")
    d('fst', f"calc({eq(v('fgc'), v('fgn'))} * {eq(v('fl'), v('unp'))})")                  # started
    d('fr', f"calc(var(--o2) * {eq(v('rtp'), R_FWD)} * min(1, var(--st)))")     # (a READ after a GET that failed: no bytes, at once)
    d('fon', f"calc(var(--F) * var(--fst) + (1 - var(--new)) * var(--o1) * var(--m{R_FWD}) + var(--fr))")     # the chain shows
    d('wq', f"calc(var(--fr) * round(down, var(--bpp) / {WIN}))")
    d('gp', "mod(var(--o1) * var(--fgc) + var(--o2) * var(--fgp), 2)")
    d('R', "calc(4 * var(--wq) + 2 * var(--rr) + var(--gp))")
    d('tag', "calc(1 + mod(var(--wq), 2) + 2 * var(--gp))")
    for j in range(WIN + 1): d(f'cv{j}', f"mod(var(--rc{j}), {HM})")
    d('rwok', f"calc({eq(v('rw'), '1 + mod(var(--R), 128)')})")
    d('tagok', "calc(" + " * ".join(eq(f"round(down, var(--rc{j}) / {HM})", v('tag')) for j in range(WIN + 1)) + ")")
    d('wok', "calc(var(--rwok) * var(--tagok))")
    d('fdone', f"calc(var(--fst) * min(1, var(--wok) + {eq(v('hdone'), 2)}))")
    d('fgate', "calc(1 - var(--F) + var(--F) * var(--fdone))")                            # (1 except while forwarding)
    d('gst', f"calc((1 - var(--m{R_FWD})) * (var(--hit) * 201 + (1 - var(--hit)) * 405) + var(--m{R_FWD}) * var(--wok) * 201)")  # status + 1: 200, 404; 0 = failed
    d('rgate', "calc(1 - var(--fr) + var(--fr) * var(--wok))")                            # (1 except while a window is read)
    d('wo', f"mod(var(--bpp), {WIN})")                                                     # (a multiple of NAB)
    for k in range(NAB):
        at = lambda j0: "if(" + "; ".join(f"style(--wo: {o}): var(--cv{o + j0})" for o in range(0, WIN, NAB)) + "; else: 0)"
        d(f'fd{k}', f"mod({at(k + 1)} - {at(k)} + {HM}, {HM})")
        d(f'fv{k}', f"calc(min(1, var(--fd{k})) * (1 + {eq(v(f'fd{k}'), 1)} * 10 + (1 - {eq(v(f'fd{k}'), 1)}) * (var(--fd{k}) - 2)))")
    # the signals: the host shows generation sig - 1 while its GET runs, once it's answered, and through the READs of its body;
    # the chain's height carries R
    d('sig', f"calc(var(--F) * var(--fst) * (var(--fgn) + 1) + (1 - var(--new)) * var(--o1) * var(--m{R_FWD}) * (var(--fgc) + 1) + var(--fr) * (var(--fgp) + 1))")
    d('sigy', "calc(var(--fon) * var(--R))")
    d('cng', f"calc(mod(var(--cnp) + var(--m{R_COUNT}), {CMAX}))")          # the counter after this GET
    lens = ' + '.join(f"var(--m{r}) * {len(b)}" for r, (_, b) in enumerate(static, 1))
    d('gbl', f"calc({lens} + var(--m{R_E6}) * max(0, var(--unp) - 6) + var(--m{R_E5}) * max(0, var(--unp) - 5)"
             f" + var(--m{R_COUNT}) * {digits(v('cng'))})")
    # the new slot values (a URL past UMAX bytes stops growing: the bytes past it are dropped, so it matches no route: 404)
    d('unn', f"min({UMAX}, calc(var(--unp) + var(--o0) * (var(--c0) + var(--c1)) - var(--o1) * var(--unp)))")
    d('rtn', "calc(var(--o1) * var(--r) + (1 - var(--o1)) * var(--rtp))")
    d('bln', "calc(var(--o1) * var(--gbl) + (1 - var(--o1)) * var(--blp))")
    d('bpn', f"calc((1 - var(--o1)) * var(--bpp) + var(--o2) * (var(--fr) * {NAB} + (1 - var(--fr)) * (min(var(--blp), var(--bpp) + {NAB}) - var(--bpp))))")
    d('cnn', "calc(var(--o1) * var(--cng) + (1 - var(--o1)) * var(--cnp))")
    # op 2: READ, bytes bp … bp + 7 of the route rt (the URL bytes stay in the log after the GET: /echo/ reads them)
    d('cnd', digits(v('cnp')))
    smax = max([len(b) for _, b in static] + [1])
    dd('bm', f"round(down, var(--bpp) / {NAB})", (max(smax, UMAX) + NAB - 1) // NAB)      # the READ's word of the body
    for k in range(NAB): d(f'i{k}', f"calc(var(--bpp) + {k})")
    def body_table(k):
        at = lambda b, i: str(b[i]) if i < len(b) else '0'
        br = [f"style(--rtp: {r}): " + table('bm', (len(b) + NAB - 1) // NAB, lambda m, b=b: at(b, NAB * m + k)) for r, (_, b) in enumerate(static, 1)]
        echo = lambda eo: table('bm', (UMAX - eo + NAB - 1) // NAB, lambda m: f"calc(var(--u{eo + NAB * m + k}h, 0) * 16 + var(--u{eo + NAB * m + k}l, 0))"
                                if eo + NAB * m + k < UMAX else '0')
        br += [f"style(--rtp: {R_E6}): {echo(6)}", f"style(--rtp: {R_E5}): {echo(5)}",
               f"style(--rtp: {R_COUNT}): calc(48 + mod(round(down, var(--cnp) / pow(10, max(0, var(--cnd) - 1 - var(--i{k})))), 10))"]
        return "if(" + "; ".join(br) + "; else: 0)"
    for k in range(NAB): d(f'by{k}', body_table(k))
    css += [prop(n) for n, _ in derived if n] + dprops
    css += [L.section('The server', "one load: read the log, compute the word's answer and state, write what the log lacks"),
            L.group('Derived values', "the request, the last word's state (slot 1 - seq), the route, the new state, the body's bytes"),
            ":root { " + " ".join(f"--{n}: {e};" if n else e for n, e in derived) + " }"]
    # the writers: phase 1 (the new slot, the URL bytes, the answers), then the commit once all of phase 1 is in the log
    W = Writers()
    for s in (0, 1):
        on = f"var(--new) * {eq(v('t'), s)}"
        for i in range(KD):                     # the slot's K, then (once it is all in the log) its counter
            dig = f"mod(round(down, var(--K) / {32 ** i}), 32)"
            W.add(f"k{s}d{i}", f"k{s}d{i}", f"{on} * {ne(v(f'k{s}d{i}'), dig)}", dig, range(32))
        kall = " * ".join(eq(v(f'k{s}d{i}'), f"mod(round(down, var(--K) / {32 ** i}), 32)") for i in range(KD))
        nv = f"mod(var(--n{1 - s}) + 1, 3)"
        W.add(f"n{s}", f"n{s}", f"{on} * {kall} * {ne(v(f'n{s}'), nv)}", nv, range(3))
        for f, b, n in SLOTF:
            gate = {'fg': " * (1 - var(--F) + var(--F) * var(--fclr))", 'bl': " * var(--fgate)"}.get(f, '')
            for i in range(n):
                dig = f"mod(round(down, var(--{f}n) / {b ** i}), {b})"
                W.add(sd(f, s, i), sd(f, s, i), f"{on} * {ne(v(sd(f, s, i)), dig)}{gate}", dig, range(b))
    W.add('hdone', 'hdone', f"var(--F) * (1 - var(--fst)) * {ne(v('hdone'), 0)}", '0', [0])
    W.add('rw', 'rw', f"var(--F) * (1 - var(--fst)) * {ne(v('rw'), 0)}", '0', [0])
    # (and the reader's cells: a failed fetch reads none, so the last read one's could carry this fetch's tags)
    for j in range(WIN + 1): W.add(f'rc{j}', f'rc{j}', f"var(--F) * (1 - var(--fst)) * {ne(v(f'rc{j}'), 0)}", '0', [0])
    for i in range(2):
        dig = f"mod(round(down, var(--unp) / {32 ** i}), 32)"
        W.add(f'fl{i}', f'fl{i}', f"var(--F) * var(--fclr) * {ne(v(f'fl{i}'), dig)}", dig, range(32))
    W.add('rr', 'rr', f"var(--new) * (var(--F) * var(--fst) + var(--fr)) * var(--rwok) * (1 - var(--tagok))", "1 - var(--rr)", [0, 1])
    for b, off, cb in (('b0', 0, 'c0'), ('b1', 1, 'c1')):
        at = f"var(--unp) + {off}"
        for n, val in (('h', f"round(down, var(--{b}) / 16)"), ('l', f"mod(var(--{b}), 16)")):
            need = f"var(--new) * var(--o0) * var(--{cb}) * {lt(at, UMAX)} * {ne(v(f'g{b}{n}'), val)}"
            W.indexed(f"u{b}{n}", lambda q, off=off, n=n: f"u{2 * q + off}{n}", need, v('uq'), UMAX // 2, val, 16)
    W.add('st', 'st', f"var(--new) * var(--o1) * {ne(v('st'), v('gst'))} * var(--fgate)", v('gst'), [0, 201, 405])
    for k in range(NAB):
        val = f"var(--fr) * var(--fv{k}) + (1 - var(--fr)) * {lt(v(f'i{k}'), v('blp'))} * (var(--by{k}) + 1)"
        W.add(f"ab{k}", f"ab{k}", f"var(--new) * var(--o2) * var(--rgate) * {ne(v(f'ab{k}'), val)}", val, range(257))
    phase1 = [n for n, _ in W.needs]
    css += [prop('done1'), ":root { --done1: calc(var(--new) * var(--fgate) * var(--rgate) * (1 - min(1, " + " + ".join(f"var(--n-{n})" for n in phase1) + "))); }"]
    W.add('kh', 'kh', f"var(--done1) * {ne(v('kh'), v('H'))}", v('H'), range(513))
    W.add('kl', 'kl', f"var(--done1) * {ne(v('kl'), v('ql'))}", v('ql'), range(1024))
    W.add('live', 'live', "1 - var(--live)", "1", [1])
    # the seed: while the log shows no open block, an image CSP blocks; its console message's source is the document's URL
    css += [L.group('The seed', "a CSP violation while live isn't 1: Chrome logs the document's URL, whose query opens the block"),
            "#seed { position: absolute; width: 1px; height: 1px; background-image: if(style(--live: 1): none; else: url(data:,)); }",
            L.group('The signal', "the host's slot scrolls to #t: 100 px per (fetch generation + 1) across, 100 px per window down"),
            f"html, body {{ margin: 0; overflow: hidden; }} #t {{ position: absolute; left: calc(var(--sig) * {SLOT}px); top: calc(var(--sigy) * {SLOT}px); width: {SLOT}px; height: {SLOT}px; }}"]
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


# ---------------- forwarding: the host, the fetch chain that spells the URL into a query, the extension that reads the answer
def frag(c):
    """URL byte c as the fragment of the chain's object: raw where Chrome keeps it raw in a fragment and in a query,
    else its percent escape (as Chrome would send it; ' alone comes out as %27, which a query needs)"""
    return chr(c) if 33 <= c < 127 and chr(c) not in '"<>`\'' else f'%{c:02X}'


def write_fetcher(www):
    """x.html, the fetch chain: an instance at depth d (its viewport is BASEW + d px wide, its object 1 px wider) shows the
    object for URL byte d, `#.<byte>`, which the extension's rule turns into x.html?u=<bytes 0 … d>; past the URL's length
    (or at a #) the object `#end`, which the rule redirects to the URL. Every object is as tall as the frame (BASEH + the
    window the server wants), so that travels down to the answer. The host shows a fresh chain per forwarded GET, when its
    ticker (the server) signals one."""
    css = [L.header(GEN, DOC), L.section('The fetch chain', "show the object of the URL byte at this frame's depth, or the end (build.py write_fetcher)"),
           '@import url(/devtools/log.css);'] + [prop(n, False) for n in ('fl0', 'fl1', 'fl', 'cd', 'cb')] + [prop('sel')] + digit_props('cd', UMAX, False)
    css += [L.group('The byte', 'cd = the depth (the viewport is BASEW + cd px wide); sel = the byte, 0 at the end'),
            f":root {{ --fl: calc(var(--fl0) + 32 * var(--fl1)); --cd: calc(100vw / 1px - {BASEW}); {digit_decls('cd', UMAX)}"
            f" --cb: {table('cd', UMAX, lambda i: f'calc(var(--u{i}h, 0) * 16 + var(--u{i}l, 0))')};"
            f" --sel: calc({lt(v('cd'), v('fl'))} * {ne(v('cb'), 35)} * var(--cb)); }}",
            L.group('The objects', "only the selected one shows: a display: none object never loads (ENGINE_NOTES 98)"),
            ".end { display: if(style(--sel: 0): block; else: none); }",
            # an object whose load fails (no such host, too many redirects) shows its children: the failure, hdone 2
            ".fail { display: block; width: 1px; height: 1px; background-image: url(\"/devtools/')];--hdone:2;.q\"); }"]
    css += [f".c{c} {{ display: if(style(--sel: {c}): block; else: none); }}" for c in range(1, 256) if c != 35]
    text = "\n".join(css) + "\n"; L.check(text, 'x.css'); open(os.path.join(www, 'x.css'), 'w').write(text)
    att = lambda u: u.replace('&', '&amp;').replace('"', '&quot;')
    base = "html, body { margin: 0; overflow: hidden; } object { display: none; position: absolute; left: 0; top: 0; width: calc(100vw + 1px); height: 100vh; border: 0; }"
    open(os.path.join(www, 'x.html'), 'w').write(
        f'<!DOCTYPE html>\n<html><head><meta charset="utf-8"><style>{base}</style><link rel="stylesheet" href="/devtools/x.css"></head><body>'
        + ''.join(f'<object class="c{c}" data="#.{att(frag(c))}"></object>' for c in range(1, 256) if c != 35)
        + '<object class="end" data="#end"><i class="fail"></i></object></body></html>\n')
    for a, b in (('host0', 'host1'), ('host1', 'host0')):
        # the ticker's #t scrolls the slot .ts to (100 px x the signal, 100 px x the window); its scroll timelines give --sig,
        # which shows object sig - 1, and --win, the chain's height. Every forwarded GET's chain stays in this document's
        # frame tree, so it reloads every 10 minutes (a fetch running then starts again: the ticker still signals it)
        open(os.path.join(www, a + '.html'), 'w').write(f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>node.css</title>
<meta http-equiv="refresh" content="600; url={b}.html">
<style>
@property --sig {{ syntax: "<integer>"; inherits: true; initial-value: 0; }}
@property --win {{ syntax: "<integer>"; inherits: true; initial-value: 0; }}
@keyframes sig {{ from {{ --sig: 0; }} to {{ --sig: {G + 1}; }} }}
@keyframes win {{ from {{ --win: 0; }} to {{ --win: {4 * WMAX + 1}; }} }}
html, body {{ margin: 0; }}
body {{ timeline-scope: --tx, --ty; animation: sig linear both, win linear both; animation-timeline: --tx, --ty; }}
.ts {{ position: absolute; left: 0; top: 0; width: {SLOT}px; height: {SLOT}px; overflow: hidden; scroll-timeline: --tx x, --ty y; }}
.ts iframe {{ display: block; border: 0; width: {(G + 2) * SLOT}px; height: {(4 * WMAX + 2) * SLOT}px; }}
object {{ display: none; position: absolute; left: 0; top: 0; width: {BASEW}px; height: calc({BASEH}px + var(--win) * 1px); border: 0; }}
{chr(10).join(f'.f{j} {{ display: if(style(--sig: {j + 1}): block; else: none); }}' for j in range(G))}
</style></head><body><div class="ts"><iframe src="s0.html?}}{{}}html{{#t"></iframe></div>{''.join(f'<object class="f{j}" data="http://127.0.0.1:{PORT}/devtools/x.html?u="></object>' for j in range(G))}</body></html>
""")


def cp1252(b):
    """the character Chrome decodes byte b to as windows-1252 (its five holes are C1 controls)"""
    return b if b in (0x81, 0x8D, 0x8F, 0x90, 0x9D) else ord(bytes([b]).decode('cp1252'))


def write_fonts(ext):
    """g.ttf: one blank glyph for every character a windows-1252 answer has (so no character falls back to another font);
    e.ttf: no glyphs (the strut's face: U+0020's first face, whose missing space glyph falls through to g.ttf's)"""
    from fontTools.fontBuilder import FontBuilder
    from fontTools.pens.ttGlyphPen import TTGlyphPen
    for name, cps in (('g.ttf', sorted({cp1252(b) for b in range(256)} | {0xFFFD})), ('e.ttf', [])):
        fb = FontBuilder(1000, isTTF=True)
        fb.setupGlyphOrder(['.notdef', 'g'])
        fb.setupCharacterMap({cp: 'g' for cp in cps} or {0xE000: 'g'})
        blank = TTGlyphPen(None).glyph()
        fb.setupGlyf({'.notdef': blank, 'g': blank}); fb.setupHorizontalMetrics({'.notdef': (600, 0), 'g': (600, 0)})
        fb.setupHorizontalHeader(ascent=800, descent=-200); fb.setupNameTable({'familyName': 'nodecss', 'styleName': 'Regular'})
        fb.setupOS2(sTypoAscender=800, sTypoDescender=-200, usWinAscent=800, usWinDescent=200); fb.setupPost()
        fb.save(os.path.join(ext, name))


def reader_css():
    """the injected reader: the answer's text one character a line (break-all, 1 px wide), each line byte + 2 px tall (a
    face per character with that ascent; an empty line is the strut's 1 px), clamped to the first k lines while k counts
    through the window the frame's height asks for (R, see TAGS); <head>, sized by the anchors of <pre>'s height and width,
    is the container whose ::before and ::after read it (100cqi) and write it to the server's log, mod HM, tagged.
    One animation (--rs) drives a step's line (rj = rs / 2) and its write half (rt = rs mod 2), so they never drift apart;
    <pre>'s width carries k mod 16 in 1/64 px, which the container's height hands back (100cqb), and a value is written only
    when it matches k: a style pass that runs before the layout of its step (whose 100cqi is the last step's) writes nothing."""
    def url(f, val): return f"url(\"http://127.0.0.1:{PORT}/devtools/')];--{f}:{val};.q\")"
    F = "chrome-extension://__MSG_@@extension_id__/"
    face = lambda fam, f, rng, asc: (f'@font-face {{ font-family: {fam}; src: url({F}{f}); unicode-range: {rng}; ascent-override: {asc}%;'
                                     f' descent-override: 0%; line-gap-override: 0%; }}')
    out = [L.header(GEN, DOC), L.section('The reader', "injected into every forwarded answer: its text's line heights into the server's log (build.py)"),
           L.group('Faces', "the strut (1 px) and a face per byte, byte + 2 px tall; U+FFFD is the parser's NUL"),
           face('nst', 'e.ttf', 'U+0020', 1)]
    out += [face('nrd', 'g.ttf', f'U+{cp1252(b):04X}', b + 2) for b in range(256)] + [face('nrd', 'g.ttf', 'U+FFFD', 2)]
    p = lambda n: prop(n, False)        # (non-inherited: a step restyles only the elements that read it)
    NS = 2 * (WIN + 1)
    out += [L.group('Steps', "R = the frame's height - BASEH; window rq = R / 4; line k = WIN rq + rj; each reading element runs its own copy"),
            p('rR'), p('rq'), p('rg'), p('rm'), p('rs'), p('rj'), p('rt'), p('rk'), p('rd')]
    out += [f"@keyframes nr{m} {{ from {{ --rs: 0; }} to {{ --rs: {NS}; }} }}" for m in range(4)]   # (a new R restarts: rm = R / 2 mod 4)
    st = (f"--rR: max(0, round(100vh / 1px - {BASEH})); --rq: round(down, var(--rR) / 4); --rg: mod(var(--rR), 2); --rm: mod(round(down, var(--rR) / 2), 4);"
          f" --rj: round(down, var(--rs) / 2); --rt: mod(var(--rs), 2); --rk: calc(var(--rq) * {WIN} + var(--rj));"
          f" --rd: max(0, round(100vw / 1px - {BASEW + 1}));"     # (the frame's depth: a frame costs ~0.36 ms per frame above it, ENGINE_NOTES 108)
          f" animation: if(style(--rm: 0): nr0; style(--rm: 1): nr1; style(--rm: 2): nr2; else: nr3) calc({NS // 2} * ({STEP}ms + var(--rd) * {DSTEP}ms)) steps({NS}) 600ms both;")
    out += ["body { margin: 0 !important; }",
            f"pre {{ {st.replace('both;', 'both !important;')} anchor-name: --nrp; font: 100px/normal nst, nrd !important;"
            " white-space: break-spaces !important; word-break: break-all !important; line-break: anywhere !important; overflow-wrap: normal !important;"
            " tab-size: 1 !important; width: calc(1px + mod(var(--rk), 16) * 1px / 64) !important; margin: 0 !important; padding: 0 !important;"
            " display: -webkit-box !important; -webkit-box-orient: vertical !important; -webkit-line-clamp: max(1, var(--rk)) !important; overflow: hidden !important; }",
            "head { display: block !important; position: absolute !important; left: 0; top: 0; width: anchor-size(--nrp height); height: anchor-size(--nrp width); container-type: size; }",
            "head > * { display: none !important; }",
            # every face loads before the first step: a character laid out with a face still loading has the fallback's height
            "body::before { content: '" + ''.join(f'\\{c:X} ' for c in [cp1252(b) for b in range(32, 256)] + [0xFFFD]) + "'; display: block; position: absolute; left: -9999px;"
            " white-space: pre; font: 10px nst, nrd; }"]
    # the write: rc<j> = height mod HM + HM tag (line 0: height 0), then rw = 1 + R mod 128. Half the steps each on ::before and
    # ::after: Blink drops a value past 2 MB at substitution, and one if() over every step's table would be past it
    leaf = lambda j: (lambda val: url(f'rc{j}', val))
    jt = lambda js: "if(" + "; ".join(f"style(--rj: {j}): {table('rh', (TAGS + 1) * HM, leaf(j), 'none', HM)}" for j in js) + "; else: none)"
    done = "if(" + "; ".join(f"style(--rRm: {m}): {url('rw', m + 1)}" for m in range(128)) + "; else: none)"
    half = (WIN + 2) // 2
    rd = (f"content: ''; display: block; height: 1px; {st} --rRm: mod(var(--rR), 128);"
          " --rkk: round(calc((100cqb - 1px) * 64 / 1px)); --rf: calc(" + eq(v('rkk'), 'mod(var(--rk), 16)') + ");"
          f" --rh: calc(min(1, var(--rk)) * mod(round(100cqi / 1px), {HM}) + {HM} * (1 + mod(var(--rq), 2) + 2 * var(--rg))); {digit_decls('rh', (TAGS + 1) * HM)}")
    out += [L.group('The write', "rc(j) in the step's write half once its layout is in, the first half of the steps on ::before; rw once the steps are over"),
            p('rRm'), p('rkk'), p('rf'), p('rh')] + digit_props('rh', (TAGS + 1) * HM, False)
    out += [f"head::before {{ {rd} background-image: if(style(--rt: 1) and style(--rf: 1): {jt(range(half))}; else: none); }}",
            f"head::after {{ {rd} background-image: if(style(--rt: 1) and style(--rf: 1): {jt(range(half, WIN + 1))}; else: none),"
            f" if(style(--rj: {WIN + 1}): {done}; else: none); }}"]
    text = "\n".join(out) + "\n"; L.check(text, 'reader.css')
    return text


def write_extension(www):
    """ext/: no script: the reader (content_scripts css) and its fonts, and declarativeNetRequest rules that move the
    chain's fragments into the query, redirect its end to the URL, and make the answer readable: windows-1252 text/plain,
    framable, no CSP, no download."""
    ext = os.path.join(www, 'ext'); os.makedirs(ext, exist_ok=True)
    X = r"^(http://127\.0\.0\.1:\d+/devtools/x\.html\?u=[^#]*)"
    rules = [{"id": 1, "priority": 2, "condition": {"regexFilter": X + r"#\.(.*)$", "resourceTypes": ["sub_frame", "object"]},
              "action": {"type": "redirect", "redirect": {"regexSubstitution": r"\1\2"}}},
             {"id": 2, "priority": 3, "condition": {"regexFilter": r"^http://127\.0\.0\.1:\d+/devtools/x\.html\?u=([^#]*)#end$", "resourceTypes": ["sub_frame", "object"]},
              "action": {"type": "redirect", "redirect": {"regexSubstitution": r"\1"}}},
             {"id": 3, "priority": 1, "condition": {"resourceTypes": ["sub_frame", "object"], "excludedRequestDomains": ["127.0.0.1", "localhost"]},
              "action": {"type": "modifyHeaders", "responseHeaders": [
                  {"header": "content-type", "operation": "set", "value": "text/plain; charset=windows-1252"}] + [
                  {"header": h, "operation": "remove"} for h in ("x-frame-options", "content-security-policy", "content-disposition",
                                                                 "x-content-type-options", "cross-origin-embedder-policy", "cross-origin-resource-policy")]}}]
    json.dump(rules, open(os.path.join(ext, 'rules.json'), 'w'), indent=1)
    json.dump({"manifest_version": 3, "name": "node.css", "version": "2", "description": "node.css's forwarding: rules, CSS and fonts, no script",
               "permissions": ["declarativeNetRequest"], "host_permissions": ["<all_urls>"],
               "declarative_net_request": {"rule_resources": [{"id": "fwd", "enabled": True, "path": "rules.json"}]},
               "web_accessible_resources": [{"resources": ["*.ttf"], "matches": ["<all_urls>"]}],
               "content_scripts": [{"matches": ["<all_urls>"], "exclude_matches": ["http://127.0.0.1/*", "http://localhost/*"],
                                    "css": ["reader.css"], "all_frames": True}]},
              open(os.path.join(ext, 'manifest.json'), 'w'), indent=1)
    open(os.path.join(ext, 'reader.css'), 'w').write(reader_css())
    write_fonts(ext)


RUN = """#!/bin/sh
# run.sh [port] — node.css: this directory served by an unmodified headless Chrome, whose CSS answers the page's fetches.
# Open http://127.0.0.1:<port>/devtools/js_in_css.svg (the page, as an XML type: DevTools serves .svg, not .xhtml).
# Every flag is stock Chrome; the only process is the browser. CHROME=/path picks the binary; NOSANDBOX=1 adds
# --no-sandbox (containers without user namespaces). Chrome truncates the log at start; the server's first load opens it.
# The extension (ext/: rules, CSS and fonts, no script) does the forwarding; its reader writes to the port the build was for.
# --disable-site-isolation-trials keeps the answer in the chain's process: as an out-of-process frame past ~200 deep
# (a long URL) Chrome can't describe its ancestors to it (mojo's recursion limit), and it never loads. The host and the
# ticker are at localhost, an origin --isolate-origins gives a process of its own: the ticker's loads don't hold up the
# reader, in the chain's process (127.0.0.1).
cd "$(dirname "$0")" && D=$(pwd) && P=${1:-@PORT@}
[ "$P" = @PORT@ ] || echo "run.sh: built for port @PORT@ (PORT=$P python3 build.py ... to forward on $P)" >&2
# a browser already on the port keeps answering with its own flags and extension (it reads this directory's files
# afresh, so it looks current) while the new one exits: refuse
if command -v curl > /dev/null && curl -s -o /dev/null -m 2 "http://127.0.0.1:$P/json/version"; then
  echo "run.sh: something already answers on port $P (an older node.css?): stop it first" >&2; exit 1; fi
U=$(mktemp -d)                  # remote debugging needs a non-default profile
exec ${CHROME:-chromium} --headless=new ${NOSANDBOX:+--no-sandbox} --user-data-dir="$U" \\
  --remote-debugging-port="$P" --custom-devtools-frontend="file://$D/" \\
  --enable-logging --log-file="$D/log.css" --log-level=0 \\
  --load-extension="$D/ext" --disable-extensions-except="$D/ext" \\
  --disable-site-isolation-trials --isolate-origins="http://localhost:$P" \\
  --disable-features=LocalNetworkAccessChecks,PrivateNetworkAccessSendPreflights,BlockInsecurePrivateNetworkRequests \\
  --disable-background-networking --disable-component-update --no-first-run \\
  "http://localhost:$P/devtools/host0.html"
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
    print(www, 'routes:', ', '.join(n[0] or '""' for n, _ in static), f'/echo/<text> /count, http(s)://… forwarded (URLs up to {UMAX} bytes); port', PORT)


if __name__ == '__main__':
    main()
