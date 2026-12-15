"""Writes the generated blocks of src/toggles.css: one pressed rule and one shown-in-state rule per state.

Usage (in polyfills/): python3 gen/toggles.py [N]   (N states, default 16)
"""
import os, re, sys

CSS = os.path.join(os.path.dirname(__file__), '..', 'src', 'toggles.css')
N = int(sys.argv[1]) if len(sys.argv) > 1 else 16


def pressed():
    return '\n'.join(
        f':where(.toggle-root:has(.toggle-trigger[data-toggle="{k}"]:active):not(:has(.toggle-root .toggle-trigger:active))) '
        f'{{ --_ts: {k}; transition: --_ts 0s 0s; }}' for k in range(N))


def shown():
    sel = ', '.join(f'.toggle-when-{k}' for k in range(N))
    return '\n'.join([f':where({sel}) {{ display: none; }}'] + [
        f'@container style(--toggle-state: {k}) {{ :where(.toggle-when-{k}) {{ display: revert-layer; }} }}' for k in range(N)])


def splice(text, name, body):
    block = f'/* @generated {name}: python3 gen/toggles.py */\n{body}\n/* @end */'
    new, n = re.subn(r'/\* @generated ' + name + r'[^*]*\*/.*?/\* @end \*/', lambda m: block, text, flags=re.S)
    assert n == 1, f'marker {name} not found'
    return new


if __name__ == '__main__':
    text = splice(splice(open(CSS).read(), 'pressed', pressed()), 'shown', shown())
    open(CSS, 'w').write(text)
    print(f'rewrote the generated blocks of src/toggles.css ({N} states)')
