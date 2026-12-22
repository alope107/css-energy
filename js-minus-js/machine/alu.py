"""alu.py — the CSS CPU's arithmetic, written once as cssgraph expressions (../../shared/py/cssgraph): gen_css.py prints
them into the page, csssim.py runs them (cssgraph.pyfn), so the page and its model compute from one definition.

Leaves are the properties an instruction's class reads on the page (`var(--B)`): its fields A B C, the words its reads
x and y fetched (vx, vy), fp, and the decoded operands (kB, xB, …), which the page declares once and later expressions
read by name. So far: operand decoding, the ALU's results, the value predicates, and the dynamic operators' and the
jumps' fast paths and conditions (the rest of gen_css.py's arithmetic is still text). tests/alu_check.py compares them
with cc_ref's (make c1).
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'shared', 'py'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'compiler'))
from cssgraph.css import number as _number, to_css, value as _value
from cssgraph.expr import INTEGER, mod, pow_, rem, round_, select, substitute
from cssgraph.ints import eq, fdiv, ge, gt, inrange, le, lt, mn, ne, or_
from cssgraph.program import Prop
from cssgraph.pyfn import function as _function
import cc_ref as R
import ffox
from uarch import ARRTAG, HEAP0, HEAP_HI, OBJTAG, STR_LO, STRP_HI, STRTAG

_PROPS = {}
def reg(name):
    """the property --name, as a value (each name one Prop: hash-consing then makes equal expressions one node)"""
    if name not in _PROPS: _PROPS[name] = Prop(name, INTEGER)
    return _PROPS[name].leaf

def css(e):
    """e as a registered <integer>'s value: one term (calc(…) around a sum or product)"""
    return _value(e, '<integer>')

def text(e):
    """e as text where the page's hand-written CSS had it: a property read as var(--name), a constant as its number,
    anything else as css(e)"""
    if e.op == 'prop': return f'var(--{e.value.name})'
    if e.op == 'num': return _number(e.value)
    return css(e)

def s20(e):
    """e wrapped to a signed 20-bit word (cc_ref.s20)"""
    return mod(e + (1 << 19), 1 << 20) - (1 << 19)

# ---- operands: A is a destination cell; B and C a constant (o >= 768: o - 896, and from 1016 the specials, cc_ref.kval)
# or a cell (global o < 256 at data_base + o, else fp + o - 256), whose word read x / y fetched as vx / vy
DB = R.LAYOUT['data_base']
SPK = R.SPV0 - (1016 - 896)
fp = reg('fp')

def oaddr(o):
    """operand o's cell"""
    g = lt(o, 256)
    return g * (DB + o) + (1 - g) * mod(fp + o - 256, 32768)

def kconst(o):
    """operand o's constant (where it is one)"""
    return o - 896 + SPK * ge(o, 1016)

def opval(field, word):
    """operand field's value: its constant, or the word `word` read (--k<field> says which)"""
    k = reg('k' + field)
    return k * kconst(reg(field)) + (1 - k) * reg(word)

def operand(field, word):
    """(is a constant, its cell, its value): the declarations --k<field>, --a<field> and the value"""
    o = reg(field)
    return ge(o, 768), oaddr(o), opval(field, word)

kB, aB, xB_ = operand('B', 'vx')
kC, aC, yC_ = operand('C', 'vy')
OPND = [('kB', kB), ('kC', kC), ('aB', aB), ('aC', aC), ('xB', xB_), ('yC', yC_)]     # the order gen_css declares them
OPNDA = [('kA', ge(reg('A'), 768)), ('aA', oaddr(reg('A')))]

# ---- the ALU (DADD … on integers too): x op y, as the instruction's written word
xB, yC = reg('xB'), reg('yC')
_z = eq(yC, 0)                                                   # (DIV and MOD by 0 give 0)
_q = round_(xB / (yC + _z), mode='to-zero')
def mul20(x, y):
    """x * y wrapped to a word. FF=1: from 10-bit halves, since Firefox's calc() is exact to 2^24 only (32-bit floats)"""
    if not ffox.ON: return s20(x * y)
    hi = lambda v: fdiv(v, 1024)
    lo = lambda v: mod(v, 1024)
    return s20(lo(x) * lo(y) + 1024 * mod(hi(x) * lo(y) + lo(x) * hi(y), 1024))
BINE = {'ADD': s20(xB + yC), 'SUB': s20(xB - yC), 'MUL': mul20(xB, yC),
        'DIV': (1 - _z) * _q, 'MOD': (1 - _z) * (xB - yC * _q),
        'LT': lt(xB, yC), 'GT': gt(xB, yC), 'LE': le(xB, yC), 'GE': ge(xB, yC), 'EQ': eq(xB, yC), 'NE': ne(xB, yC)}

def alu_fns():
    """{op: f(x, y)}: the ALU in Python, from BINE (csssim)"""
    return {op: _function(e, (xB, yC)) for op, e in BINE.items()}


def by_op(cases, default):
    """the instruction's case: {op name: expression}, default for the class's other ops (if() on --op, in this order)"""
    return select(reg('op'), {R.OP[o]: e for o, e in cases.items()}, default)

# ---- what a word holds (cc_ref.isstr …): 1 or 0
def isstr(x): return inrange(x, STR_LO - STRTAG, STRP_HI - STRTAG - 1)
def isarr(x): return inrange(x, ARRTAG + HEAP0, ARRTAG + HEAP_HI - 1)
def isobj(x): return inrange(x, HEAP0 - OBJTAG, HEAP_HI - OBJTAG - 1)
def isdbl(x): return inrange(x, -R.DBLTAG, 32767 - R.DBLTAG)
def isfun(x): return inrange(x, -R.FUNTAG, 32767 - R.FUNTAG)
def isref(x): return isstr(x) + isarr(x) + isobj(x) + isdbl(x) + isfun(x)
def own(x): return inrange(x, R.STRP0 - STRTAG, R.SEND - STRTAG - 1)       # (a string: the program's own)
def special(x): return ge(x, R.SPV0)
def smi(x): return inrange(x, R.SMI_LO, R.SMI_HI)
def neg(x): return lt(x, 0)
def nz(x): return x * (1 - eq(x, R.MZERO))                                    # -0 as 0
def nul(x): return eq(x, R.NULL) + eq(x, R.UNDEF)
def norm(x): return x - (x - 1) * eq(x, R.TRUE) - x * (eq(x, R.FALSE) + eq(x, R.MZERO))     # booleans as 1 / 0
def catv(x):
    """cc_ref.catv: a special as its name (a built-in string; -0 as "0"), anything else as it is"""
    return x + special(x) * (R.BSTRV(0) + 12 * (x - R.SPV0 + eq(x, R.MZERO)) - x)

# ---- the comparisons user code makes (D... and J...), by the operator's suffix: fast (the machine decides) and the
# condition; fast reads --dix / --diy (integers), --cbs (two strings), --cdb (a double), --cqs (a string on either side),
# --cao (an array or object on one side only), which CMP_PRE declares
CMP_SUFFIX = ['LT', 'GT', 'LE', 'GE', 'EQ', 'NE', 'LEQ', 'LNE']
CMP_PRE = [('dix', smi(xB)), ('diy', smi(yC)), ('cbs', isstr(xB) * isstr(yC)), ('cdb', or_(isdbl(xB), isdbl(yC))),
           ('cqs', or_(isstr(xB), isstr(yC))), ('cao', ne(isarr(xB) + isobj(xB), isarr(yC) + isobj(yC)))]
dix, diy, cbs, cdb, cqs, cao = (reg(n) for n, _ in CMP_PRE)
_ceq = (1 - eq(xB, R.NAN)) * eq(nz(xB), nz(yC))
_anynul = mn(1, nul(xB) + nul(yC))
_cleq = _anynul * nul(xB) * nul(yC) + (1 - _anynul) * (1 - eq(xB, R.NAN)) * eq(norm(xB), norm(yC))
CMP_FAST = {**{o: dix * diy for o in ('LT', 'GT', 'LE', 'GE')}, **{o: (1 - cbs) * (1 - cdb) for o in ('EQ', 'NE')},
            **{o: (1 - cqs) * (1 - cao) * (1 - cdb) for o in ('LEQ', 'LNE')}}
CMP_COND = {**{o: BINE[o] for o in ('LT', 'GT', 'LE', 'GE')}, 'EQ': _ceq, 'NE': 1 - _ceq, 'LEQ': _cleq, 'LNE': 1 - _cleq}
# the jumps: J<suffix>, and JN<relation>, the relation's negation (NaN: false either way)
JFAST = {**{'J' + o: CMP_FAST[o] for o in CMP_SUFFIX}, **{'JN' + o: CMP_FAST[o] for o in ('LT', 'GT', 'LE', 'GE')}}
JCOND = {**{'J' + o: CMP_COND[o] for o in CMP_SUFFIX}, **{'JN' + o: 1 - CMP_COND[o] for o in ('LT', 'GT', 'LE', 'GE')}}

# ---- the dynamic operators (cc_ref.dyn_fast): --dr the result of two integers, --dok whether the machine has it (else
# the library's trap or the cat class), --dval the word written. DBIT's operator k is A's 1024s
_zy = eq(yC, 0)
_dk = fdiv(reg('A'), 1024)
def _bit(x, i): return mod(fdiv(x, 2 ** i), 2)
_dand = sum(2 ** i * _bit(xB, i) * _bit(yC, i) for i in range(18)) - 2 ** 18 * _bit(xB, 18) * _bit(yC, 18)
_dsh = pow_(2, mod(yC, 32))
_dbit = (lt(_dk, 3) * (_dand * (1 - 2 * mn(1, _dk) - eq(_dk, 2)) + (xB + yC) * mn(1, _dk))     # & | ^ (x + y - 2 (x & y): ^)
         + eq(_dk, 3) * xB * _dsh + eq(_dk, 4) * round_(xB / _dsh, mode='down')
         + eq(_dk, 5) * (round_(xB / _dsh, mode='down') + pow_(2, 32 - mod(yC, 32)) * neg(xB) if ffox.ON     # (xB + 2^32 isn't exact in 32-bit floats)
                         else round_((xB + 4294967296 * neg(xB)) / _dsh, mode='down')))
DR = {'DADD': xB + yC, 'DSUB': xB - yC, 'DMUL': xB * yC, 'DDIV': xB / (yC + _zy), 'DMOD': rem(xB, yC + _zy),
      'DBIT': _dbit, 'DNEG': -xB}
dr = reg('dr')
_dsb = dix * diy
DOK = {'DADD': _dsb * smi(dr), 'DSUB': _dsb * smi(dr),
       'DMUL': _dsb * smi(dr) * (1 - eq(dr, 0) * mn(1, neg(xB) + neg(yC))),
       'DDIV': _dsb * (1 - _zy) * eq(rem(xB, yC + _zy), 0) * (1 - eq(xB, 0) * neg(yC)) * smi(dr),     # (x / -1: out of range)
       'DMOD': _dsb * (1 - _zy) * (1 - eq(dr, 0) * neg(xB)),
       'DNEG': dix * (1 - eq(xB, 0)) * smi(dr), 'DBIT': _dsb * smi(dr) * lt(_dk, 6),
       **{'D' + o: CMP_FAST[o] for o in CMP_SUFFIX}}
DVAL = {**{o: dr for o in DR}, **{'D' + o: R.FALSE - CMP_COND[o] for o in CMP_SUFFIX}}
# NUMLIT A, word1: A read as x (vx), word1 (vg); defined, it stays; undefined, or word1 >= 16 (a function's value), the trap
DOK['NUMLIT'] = (1 - eq(reg('vx'), R.UNDEF)) * lt(reg('vg'), 16); DVAL['NUMLIT'] = reg('vx')

def closed(e, defs=dict(CMP_PRE)):
    """e with the properties defs declares replaced by their definitions (until none is left): a function of the
    instruction's fields and reads"""
    m = {reg(n): d for n, d in defs.items()}
    while True:
        e2 = substitute(e, m)
        if e2 is e: return e
        e = e2

def dyn_fns():
    """{op: (ok(x, y, A), value(x, y, A))}: the dynamic operators in Python, from DOK and DVAL (csssim)"""
    A = reg('A'); out = {}
    for op in R.DYNOPS:
        defs = {**dict(CMP_PRE), 'dr': DR[op]} if op in DR else dict(CMP_PRE)
        out[op] = tuple(_function(closed(e, defs), (xB, yC, A)) for e in (DOK[op], DVAL[op]))
    return out

def jump_fns():
    """{op: (fast(x, y), cond(x, y))}: user code's jumps in Python, from JFAST and JCOND (csssim)"""
    return {op: (_function(closed(JFAST[op]), (xB, yC)), _function(closed(JCOND[op]), (xB, yC))) for op in JFAST}
