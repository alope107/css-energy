#!/usr/bin/env python3
"""The generated parts of src/color.css: color-contrast() as colour-lane arithmetic.

CSS cannot turn a colour channel into a <number>, but colours can carry numbers and do arithmetic:
  lane(c, k)       a relative colour putting c's WCAG luminance in channel k (0, 1, 2) of srgb-linear, zeros elsewhere
  pack3(x, y, z)   color-mix() of three one-lane colours: channel k holds lane k's value / 3
  rel(c, a, b, g)  color(from c srgb-linear a b g): arithmetic on one colour's channels (r, g, b, alpha)
  select(A, B, S)  S holds s in {0, 1} in its red channel. A with alpha s, B with alpha 1 - s, mixed 50/50 with
                   premultiplied alpha, is s*A + (1 - s)*B. (A colour with alpha s is made by mixing A with
                   transparent-with-alpha-s and undoing the unpremultiply: rgb * 2a, alpha 2a - 1.)
Each round keeps the better of two candidates; S and the winners are registered <color>s, so every round's text
refers to the last by name and nothing is duplicated.

  python3 gen/color.py    rewrites the block between `/* @generated color-contrast */` and `/* @end */`
"""
import os, re

HERE = os.path.dirname(os.path.abspath(__file__))
CSS = os.path.join(HERE, '..', 'src', 'color.css')
Y = 'calc(0.2126 * r + 0.7152 * g + 0.0722 * b)'


def rel(c, a, b, g, alpha=None):
    return f'color(from {c} srgb-linear {a} {b} {g}' + (f' / {alpha})' if alpha is not None else ')')


def lane(c, k):
    v = ['0', '0', '0']; v[k] = Y
    return rel(c, *v)


def pack3(x, y, z):
    return f'color-mix(in srgb-linear, color-mix(in srgb-linear, {x} 50%, {y}) 66.66666667%, {z})'


def contrast(a, b):
    return f'(max({a}, {b}) + 0.05) / (min({a}, {b}) + 0.05)'


def s_color(bg, a, b):
    """s = 1 where contrast(bg, a) >= contrast(bg, b), in every channel."""
    p = pack3(lane(bg, 0), lane(a, 1), lane(b, 2))
    s = f'clamp(0, ({contrast("3 * r", "3 * g")} - {contrast("3 * r", "3 * b")}) * 1e6 + 1, 1)'
    return rel(p, s, s, s)


def with_alpha(c, alpha_color):
    m = f'color-mix(in srgb-linear, {c}, {alpha_color})'
    return rel(m, 'calc(r * 2 * alpha)', 'calc(g * 2 * alpha)', 'calc(b * 2 * alpha)', 'calc(2 * alpha - 1)')


def select(a, b, s):
    sa = rel(s, 0, 0, 0, 'r')
    sb = rel(s, 0, 0, 0, 'calc(1 - r)')
    return rel(f'color-mix(in srgb-linear, {with_alpha(a, sa)}, {with_alpha(b, sb)})', 'r', 'g', 'b', '1')


def color_contrast():
    bg = 'var(--color-contrast-bg)'
    c = ['var(--color-contrast-1)', 'var(--color-contrast-2)',
         'var(--color-contrast-3, var(--color-contrast-2))', 'var(--color-contrast-4, var(--color-contrast-3, var(--color-contrast-2)))']
    lines = [':where(*) {']
    prev = c[0]
    for k in range(1, 4):
        lines.append(f'  --_cc-s{k}: {s_color(bg, prev, c[k])};')
        out = f'--_cc-w{k}' if k < 3 else '--color-contrast'
        val = select(prev, c[k], f'var(--_cc-s{k})')
        if k == 3:
            val = f'rgb(from {val} r g b)'
        lines.append(f'  {out}: {val};')
        prev = f'var(--_cc-w{k})'
    lines.append('}')
    return '\n'.join(lines)


if __name__ == '__main__':
    text = open(CSS).read()
    block = '/* @generated color-contrast: python3 gen/color.py */\n' + color_contrast() + '\n/* @end */'
    new, n = re.subn(r'/\* @generated color-contrast[^*]*\*/.*?/\* @end \*/', lambda m: block, text, flags=re.S)
    assert n == 1, 'marker not found'
    open(CSS, 'w').write(new)
    print(f'rewrote the color-contrast block of src/color.css ({len(block):,} bytes)')
