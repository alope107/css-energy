#!/usr/bin/env python3
"""src/form.css: form state as numbers. A stepper (radios behind − and + buttons) gives its quantity to itself and
to its parent as --qty, one :has() rule per position; a checked option's --option becomes a --datum for
reduce.css, so a scope's checked options add up.

  python3 gen/form.py
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'shared', 'py'))
import csslabel as L

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, '..', 'src', 'form.css')
POSITIONS = 31   # a stepper of up to 31 radios: 0..30

DOC = """/* form.css — form state as numbers, for calculators, carts and configurators without script: a quantity
   stepper (− and + buttons) whose value is a number in CSS, and checked options that carry a price into
   reduce.css's totals. HTML has <input type=number>, but CSS can't read its value; this uses radios, whose
   state CSS can read.

   Use:
     <span class="stepper" style="--stepper-step: 1">            the quantity is --qty on the stepper and its parent
       <label><input type=radio name=q1 checked>0</label> <label><input type=radio name=q1>1</label> … up to 31
     </span>
     <label style="--option: 12"><input type=checkbox> Extra</label>   checked: --datum: 12 (for reduce.css)
     --qty                 the stepper's value: --stepper-start + position × --stepper-step (defaults 0 and 1),
                           on the .stepper and on its parent element (the cart row, the line)
     --option              on a label wrapping a checkbox or radio: its value while checked, as --datum, so a
                           .reduce scope totals what is checked; use calc() with --qty for "price × seats"

   How: the stepper shows the checked label in the middle, the label before it as "−" and the one after it as
   "+" (:has(+ label > :checked), :has(> :checked) + label), so a click moves one step; arrow keys work as
   in any radio group. A :has() rule per position sets --qty: :where(:has(> .stepper > label:nth-child(5) >
   :checked)) gives the parent position 4. A checked option's label copies --option into --datum.

   Limits: :has() (Chrome 105, Firefox 121, Safari 15.4). A stepper has at most 31 positions, written out as
   labels. The radios are visually hidden but focusable; the − and + are the neighbouring radios' labels, so
   a screen reader hears the numbers, not "decrease"/"increase".

   Prior art: CSS-only steppers with radio hacks exist as one-off demos (a label per value, hand-placed); the
   quantity as a number for calc() and totals, and the options as summed values, I haven't seen. */"""


def build():
    gen = 'polyfills/gen/form.py'
    css = [L.header(gen, 'polyfills/README.md#form'), DOC, '', L.section('Stepper'),
           ':where(.stepper) {',
           '  display: inline-grid; grid-template-columns: 1.8em minmax(2.2em, auto) 1.8em; align-items: center;',
           '  border: 1px solid color-mix(in srgb, currentColor 35%, transparent); border-radius: 0.4em;',
           '  line-height: 1.8em; text-align: center; font-variant-numeric: tabular-nums; vertical-align: middle;',
           '}',
           ':where(.stepper):has(:focus-visible) { outline: 2px solid Highlight; outline-offset: 1px; }',
           L.group('The radios: hidden, still focusable'),
           ':where(.stepper) > label > input { position: absolute; opacity: 0; width: 1px; height: 1px; margin: 0; pointer-events: none; }',
           L.group('Labels: all in the middle and hidden; the checked one shows, its neighbours become − and +'),
           ':where(.stepper) > label { grid-row: 1; grid-column: 2; visibility: hidden; cursor: pointer; user-select: none; }',
           ':where(.stepper) > label:has(> :checked) { visibility: visible; }',
           ':where(.stepper) > label:has(+ label > :checked), :where(.stepper) > label:has(> :checked) + label {',
           '  visibility: visible; font-size: 0; border-radius: 0.3em;',
           '}',
           ':where(.stepper) > label:has(+ label > :checked) { grid-column: 1; }',
           ':where(.stepper) > label:has(> :checked) + label { grid-column: 3; }',
           ':where(.stepper) > label:has(+ label > :checked)::before { content: "\\2212"; font-size: var(--_sf, 1rem); }',
           ':where(.stepper) > label:has(> :checked) + label::before { content: "+"; font-size: var(--_sf, 1rem); }',
           ':where(.stepper) > label:has(+ label > :checked):hover, :where(.stepper) > label:has(> :checked) + label:hover {',
           '  background: color-mix(in srgb, currentColor 10%, transparent);',
           '}',
           ':where(.stepper) { --_sf: 1em; }',
           "@property --_sf { syntax: '<length>'; inherits: true; initial-value: 16px; }",
           L.group('At the ends: a greyed − or +'),
           ':where(.stepper)::before, :where(.stepper)::after { grid-row: 1; opacity: 0.3; pointer-events: none; }',
           ':where(.stepper:has(> label:first-child > :checked))::before { content: "\\2212"; grid-column: 1; }',
           ':where(.stepper:has(> label:last-child > :checked))::after { content: "+"; grid-column: 3; }',
           '', L.section('Stepper value: --qty on the stepper and its parent')]
    for k in range(POSITIONS):
        v = f'calc(var(--stepper-start, 0) + {k} * var(--stepper-step, 1))'
        css.append(f':where(.stepper:has(> label:nth-child({k + 1}) > :checked)), '
                   f':where(:has(> .stepper > label:nth-child({k + 1}) > :checked)) {{ --qty: {v}; }}')
    css += ['', L.section('Checked options as values'),
            ':where(label:has(> input:checked)) { --datum: var(--option); }']
    text = '\n'.join(css) + '\n'
    L.check(text, gen)
    return text


if __name__ == '__main__':
    t = build()
    open(OUT, 'w').write(t)
    print(f'wrote src/form.css ({len(t):,} bytes)')
