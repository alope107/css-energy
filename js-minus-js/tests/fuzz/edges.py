"""edges.py — random programs at the edges of the language, for differential testing against Node (fuzz.py edge).

progen.py's programs are typed: their methods get arguments they can't fail on, a variable keeps its type and nothing depends
on what a call changes while an expression waits. These are the opposite: short, untyped, one group of features each.
  args     string and array methods, the global functions and Math's with any value as argument (undefined, NaN, -0, "3", [1] ...);
  ops      every operator, conversion and condition on any two values, the integers' limits among them;
  vars     variables that change type, var again, x++ of a string, typeof before a declaration, shadowing;
  calls    closures and methods that change what the expression around their call has read, named function expressions,
           methods named like the built-in ones, this, prototypes, bound functions;
  flow     switch fall-through, labels, loops whose counters change in their bodies;
  timers   setTimeout / setInterval / clear* set from each other, with any delay;
  heap     strings, arrays, objects, closures and wrappers made and dropped (with --gc, a collection at every allocation).
What README's Limits rule out is not generated."""
import random

ANY = ['undefined', 'null', 'NaN', 'Infinity', '-Infinity', '1.5', '-1.5', '2.9', '-0', 'true', 'false', '"1"', '"x"', '""', '-1', '-99',
       '99', '3', '0', '2', '300000', '-300000', '[1]', '[]', '{}', '0.5', '" 2 "']
NUMS = ['0', '-0', '1', '-1', '7', '-3', '262143', '262144', '-229376', '-229377', '2147483647', '2147483648', '-2147483648', '4294967295',
        '1.5', '-0.5', '1e21', '9007199254740993', '0.49999999999999994']
OPS = ['+', '-', '*', '/', '%', '&', '|', '^', '<<', '>>', '>>>', '<', '>', '<=', '>=', '==', '!=', '===', '!==', '&&', '||']
STRM = {'slice': 2, 'substring': 2, 'charAt': 1, 'charCodeAt': 1, 'indexOf': 1, 'lastIndexOf': 1, 'includes': 1, 'startsWith': 1,
        'endsWith': 1, 'split': 1, 'repeat': 1, 'concat': 1}
ARRM = {'slice': 2, 'indexOf': 1, 'lastIndexOf': 1, 'includes': 1, 'join': 1, 'concat': 1, 'fill': 1, 'push': 1, 'unshift': 1, 'splice': 3}
FUNS = ['Number', 'String', 'parseInt', 'parseFloat', 'Math.floor', 'Math.round', 'Math.abs', 'Math.sign', 'Math.trunc', 'Math.ceil', '!', '-', '~',
        'typeof ', '1 + ', '"" + ', '2 * ']

def args(r):
    L = []
    for _ in range(r.randint(3, 6)):
        k = r.random(); v = lambda: r.choice(ANY)
        if k < .4:
            m, n = r.choice(list(STRM.items())); s = r.choice(['"hello1x"', '"a,b,1"', '"nullx"'])
            a = v() if m != 'repeat' else r.choice(['undefined', 'null', 'NaN', '1.5', '2.9', '-0', 'true', '"2"', '3', '0'])
            L.append(f'console.log({s}.{m}({", ".join([a] + [v()] * (n == 2 and r.random() < .6))}));')
        elif k < .75:
            m, n = r.choice(list(ARRM.items())); c = r.randint(1, n)
            L.append(f'a = [4, "5", 6, {v()}, 1.5]; console.log(a.{m}({", ".join(v() for _ in range(c))})); console.log(a.length, a[0], a[4]);')
        else: L.append(f'console.log({r.choice(FUNS)}({r.choice(ANY + NUMS)}));')
    return ['var a;'] + L

def ops(r):
    L = [f'var a = {r.choice(NUMS + ANY)}, b = {r.choice(NUMS + ANY)};']
    for _ in range(r.randint(4, 8)):
        L.append(r.choice([
            lambda: f'console.log(a {r.choice(OPS)} b);', lambda: f'console.log(b {r.choice(OPS)} {r.choice(NUMS + ANY)});',
            lambda: 'console.log(-a, !a, ~a, typeof a);', lambda: 'if (a) console.log("t"); else console.log("f");',
            lambda: 'console.log(a ? 1 : 2, a && 1, a || 2);', lambda: f'a {r.choice(["++", "--"])}; console.log(a);'.replace(' ++', '++').replace(' --', '--'),
            lambda: f'b {r.choice(["+", "-", "*", "/", "%", "&", "|", "^", "<<", ">>", ">>>"])}= a; console.log(b);', lambda: f'console.log({r.choice(["a++", "++a", "b--", "--b"])} + 1, a);',
            lambda: 'console.log([a, b], "" + a, [b] + "");', lambda: 'if (!(a < b)) console.log("ge");', lambda: f'a = {r.choice(NUMS + ANY)};'])())
    return L

def varz(r):
    v = lambda: r.choice(['5', '"s"', '"7"', '1.5', 'true', 'null', 'undefined', '-1', '[2]'])
    L = [f'var x = {v()}, y = {v()}, n = {r.randint(0, 9)};', f'const c = {r.choice(["5", chr(34) + "k" + chr(34), "true"])};',
         f'function f(a) {{ if (a {r.choice("<>")} {r.randint(0, 5)}) return {v()}; return {v()}; }}',
         f'function g(a, b) {{ var a = {r.choice(["a", "b", "a || 4", "a && b"])}; var b; {r.choice(["", "var t = a; var t;", "for (var i = 0; i < 2; i++) { var b = i; }"])} return a + ":" + b; }}',
         'function h() { return typeof late; }']
    for _ in range(r.randint(4, 8)):
        L.append(r.choice([
            lambda: f'if (n > {r.randint(0, 9)}) x = {v()};', lambda: 'console.log(x + 1 + 2, 1 + x + 2);', lambda: 'console.log(x + y + c + 1);',
            lambda: f'console.log(f({r.randint(0, 6)}) + 1 + 2);', lambda: f'console.log(g({v()}, {v()}));', lambda: 'console.log(x++ + 1, x);',
            lambda: 'console.log(--y, y);', lambda: 'console.log(h());', lambda: f'x += {v()}; console.log(x);', lambda: 'var y = x; var y; console.log(y);',
            lambda: f'for (var i = 0; i < 2; i++) {{ console.log(x + 1 + i); x = {v()}; }}', lambda: '{ let x = n; x++; console.log(x + c); }'])())
    return L + ['var late = 1; console.log(h());']

def calls(r):
    q = lambda: r.choice(['x', 'a[0]', 'o.k', 'x + 1', 'a.length', '1'])
    call = lambda: r.choice(['s()', 't()', 'o.m()', 'o.push(1)', 'x', '2'])
    body = [f'  console.log({q()} {r.choice("+-*")} {call()} {r.choice("+-*")} {q()});', f'  x += {call()}; console.log(x);', f'  a[{call()}] = {q()}; console.log(a);',
            f'  console.log([{q()}, {call()}, {q()}]);', f'  o.k {r.choice(["", "+", "*"])}= {call()}; console.log(o.k);', f'  x = {q()} + {call()}; console.log(x, o.k);',
            f'  console.log({call()} < 3 ? {q()} : {call()}, {q()} && {call()});']
    L = ['function F(k) { this.k = k; }', f'F.prototype.{r.choice(["m", "pop", "join"])} = function () {{ this.k++; return this.k; }};',
         'function top() {', '  var x = 1, a = [1, 2, 3], o;', f'  function s() {{ x = {r.randint(2, 9)}; return {r.randint(0, 2)}; }}',
         f'  var t = () => {{ a = [{r.randint(4, 9)}, 0, 7]; x++; return 1; }};',
         '  o = {k: 3, m: function () { o.k = 8; return 2; }, push: function (v) { this.k += v; x = 5; return v; }};'] + r.sample(body, r.randint(2, 4)) + ['  return x;', '}', 'console.log(top());']
    L += r.sample(['var p = new F(4); console.log([1, 2].join("-"), [3].pop(), p.k);', 'var e = function u(n) { return n < 2 ? 1 : n * u(n - 1); }; console.log(e(4), typeof u);',
                   '(function w(n) { if (n) { console.log(n); w(n - 1); } })(2);', 'var b = top.bind(null); console.log(b());',
                   'function mk(z) { return function rec(n) { return n ? rec(n - 1) + z : z; }; }\nconsole.log(mk(2)(3), mk("q")(2));',
                   'function ctr() { var n = "1"; return {i: () => n++, g: () => n}; }\nvar c1 = ctr(), c2 = ctr(); c1.i(); console.log(c1.i(), c1.g(), c2.g());'], r.randint(1, 2))
    return L

def flow(r):
    k = lambda: r.choice(['1', '2', '"1"', '3', 'null', '1.5'])
    cases = [f'    {r.choice([f"case {k()}:", f"case i + {r.randint(0, 2)}:"])} console.log("c{i}"); {r.choice(["break;", "", "continue out;", "", "n += i;"])}' for i in range(r.randint(1, 4))]
    if r.random() < .7: cases.insert(r.randint(0, len(cases)), f'    default: console.log("d"); {r.choice(["break;", ""])}')
    return [f'var n = 0, v = {k()};', f'out: for (var i = 0; i < {r.randint(2, 4)}; i++) {{', f'  switch ({r.choice(["i", "v", "n + 1"])}) {{', *cases, '  }',
            f'  for (var j = 0; j < 3; j++) {{ if (j == {r.randint(0, 3)}) {r.choice(["continue", "break", "continue out", "break out"])}; n += j; }}',
            f'  do {{ n++; if (n % 2) continue; {r.choice(["", "break;", "i++;"])} }} while (n < {r.randint(2, 9)})', '  console.log(i, n);', '}', 'console.log(i, n);']

def timers(r):
    ms = lambda: r.choice(['0', '1', '1', '5', '10', '10', '20', '2.7', '-5', 'NaN', '"3"', 'undefined', '300000', 'null'])
    L = ['var n = 0, ids = [];', 'function say(x) { return function () { n++; console.log(x, n); }; }']
    for i in range(r.randint(3, 7)):
        L.append(r.choice([
            lambda: f'ids.push(setTimeout(say("{i}"), {ms()}));', lambda: f'setTimeout(() => {{ console.log("{i}"); clearTimeout(ids[{r.randint(0, 2)}]); }}, {ms()});',
            lambda: f'var v{i} = setInterval(() => {{ n++; console.log("i{i}"); if (n > {r.randint(1, 6)}) clearInterval(v{i}); }}, {r.choice([1, 4, 5, 10])});',
            lambda: f'setTimeout(() => {{ ids.push(setTimeout(say("n{i}"), {ms()})); console.log("s{i}"); }}, {ms()});'])())
    return L + ['console.log("end");']

def heap(r):
    L = ['function mk(n) { var c = n, s = "s" + n; return {inc: function () { c += 1.5; s += c; return s; }, get: () => [c, s]}; }',
         'function P(n) { this.n = n + 0.5; this["k" + n] = [n]; }', 'P.prototype.sum = function (a, b) { return this.n + a + b; };',
         'var o = {}, a = [], p = new P(1), m = mk(3), f = p.sum.bind(p, 0.25), t = [];']
    for _ in range(r.randint(4, 9)):
        i = r.randint(0, 9)
        L.append(r.choice([
            f'for (var i = 0; i < {r.randint(1, 9)}; i++) o["k" + i * {i}] = "v" + i;', 'console.log(m.inc(), m.get());', f'console.log(f({i}), p.sum(1, "z" + {i}));',
            'for (var k in o) t.push(k + typeof o[k]); console.log(t.join("|")); t = [];', f'for (var i = 0; i < {i}; i++) a.push("x" + i);',
            f'console.log(a.splice({r.randint(0, 3)}, {r.randint(0, 2)}, "n" + {i}, {i} / 4, [{i}]), a.length);', f'a = a.concat(["q" + {i}, {i} * 1.1]); console.log(a.join(" "));',
            f'console.log(("a,b" + {i} + ",c").split(","), ("Ab" + {i}).toUpperCase().repeat(2).slice(1));', f'p = new P({i}); console.log(p["k" + {i}], p.n);',
            f'console.log([1.5 * {i}, "s" + {i}, {{a: 0.5 + {i}, b: "x" + {i}}}], "" + [0.5, "z" + {i}]);', f'setTimeout(function () {{ console.log("t" + {i}, a.length, m.inc()); }}, {i});',
            f'a.unshift("u" + {i}); a.reverse(); console.log(a.indexOf("u" + {i}), a.shift(), a.pop());', f'o["k" + {i}] = mk({i}).get; console.log(o["k" + {i}]());',
            f'o = Object.create(o); o["z" + {i}] = {i} + 0.1; console.log(o["z" + {i}], o["k" + {i}] == undefined);', f'console.log(new String("w" + {i}) + "!", new Number({i} + 0.5) + 1);']))
    return L

KINDS = [args, ops, varz, calls, flow, timers, heap]
def generate(seed):
    """-> (the group's name, the program)"""
    r = random.Random(seed); g = KINDS[seed % len(KINDS)]
    return g.__name__, '\n'.join(g(r)) + '\n'
