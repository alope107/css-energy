"""cssgraph: write CSS computations as Python over symbolic values; lower them to registered custom properties and
gated rules, or evaluate them in Python the way Chrome would. Design: DESIGN.md. Put shared/py on sys.path."""
from .css import style_query, stylesheet, to_css
from .evaluate import EvaluationError, evaluate
from .expr import (ANY, FLAG, INTEGER, NUMBER, Expr, Fn, abs_, atan2, clamp, cos, equal, flag, hypot, max_, min_, mod,
                   lookup, select, tree, cond, style, Query, unequal, positive, pow_, relu, rem, round_, sign, sin, sqrt, sum_, var_or, where)
from .lower import Sheet, lower
from .program import Gate, Program, ProgramError, Prop, Stage
from .seq import Seq
from .vec import ZERO3, Vec3, cross, dot, norm

__all__ = [
    'ANY', 'FLAG', 'INTEGER', 'NUMBER', 'Expr', 'Fn', 'abs_', 'atan2', 'clamp', 'cos', 'equal', 'unequal', 'flag', 'hypot', 'max_', 'min_',
    'mod', 'lookup', 'select', 'tree', 'cond', 'style', 'Query', 'positive', 'pow_', 'relu', 'rem', 'round_', 'sign', 'sin', 'sqrt', 'sum_', 'var_or', 'where',
    'style_query', 'stylesheet', 'to_css', 'EvaluationError', 'evaluate', 'Sheet', 'lower',
    'Gate', 'Program', 'ProgramError', 'Prop', 'Seq', 'Stage', 'ZERO3', 'Vec3', 'cross', 'dot', 'norm',
]
