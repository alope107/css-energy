"""alu.py — the CSS CPU's arithmetic, written once as cssgraph expressions (../../shared/py/cssgraph): gen_css.py prints
them into the page, csssim.py runs them (cssgraph.pyfn), so the page and its model compute from one definition.

Leaves are the properties an instruction's class reads on the page (`var(--B)`): its fields A B C, the words its reads
x and y fetched (vx, vy), fp, and the decoded operands (kB, xB, …), which the page declares once and later expressions
read by name. So far: operand decoding and the ALU's results (the rest of gen_css.py's arithmetic is still text).
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'shared', 'py'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'compiler'))
from cssgraph.css import value as _value
from cssgraph.expr import INTEGER, mod, round_
from cssgraph.ints import eq, ge, gt, le, lt, ne
from cssgraph.program import Prop
from cssgraph.pyfn import function as _function
import cc_ref as R

_PROPS = {}
def reg(name):
    """the property --name, as a value (each name one Prop: hash-consing then makes equal expressions one node)"""
    if name not in _PROPS: _PROPS[name] = Prop(name, INTEGER)
    return _PROPS[name].leaf

def css(e):
    """e as a registered <integer>'s value: one term (calc(…) around a sum or product)"""
    return _value(e, '<integer>')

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
BINE = {'ADD': s20(xB + yC), 'SUB': s20(xB - yC), 'MUL': s20(xB * yC),
        'DIV': (1 - _z) * _q, 'MOD': (1 - _z) * (xB - yC * _q),
        'LT': lt(xB, yC), 'GT': gt(xB, yC), 'LE': le(xB, yC), 'GE': ge(xB, yC), 'EQ': eq(xB, yC), 'NE': ne(xB, yC)}

def alu_fns():
    """{op: f(x, y)}: the ALU in Python, from BINE (csssim)"""
    return {op: _function(e, (xB, yC)) for op, e in BINE.items()}
