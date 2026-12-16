#!/usr/bin/env python3
"""src/format.css: number formatting (what Intl.NumberFormat does in JS) for any number CSS can compute.

The number goes in --format on an element; its ::before shows it. Every digit is its own counter: digit k of the
rounded, scaled number N is mod(floor(N / 10^k), 10), and it is shown (10 + digit, drawn by a `fixed` counter
style whose symbols 10-19 are the digits) or hidden (0, an empty symbol). Between digit k and k-1 a second counter
draws nothing, the group separator or the decimal point, by the locale's counter style (symbols 0, 1, 2). All the
conditions are flags: clamp(0, x, 1) of integers, sign(), mod().

  python3 gen/format.py
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'shared', 'py'))
import csslabel as L

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, '..', 'src', 'format.css')
DIGITS = 15          # N < 10^15: exact in a double (Chrome, Safari); Firefox's 32-bit floats hold 7 digits
LOCALES = {          # group separator, decimal point
    'en': (',', '.'),
    'de': ('.', ','),
    'fr': ('\\202F', ','),   # narrow no-break space, as Intl's fr-FR
    'ch': ('\\2019', '.'),   # right single quote, as Intl's de-CH
    'in': (',', '.'),        # en-IN: groups of 2 above the thousands (12,34,567)
    'plain': ('', '.'),
}

DOC = """/* format.css — number formatting in CSS: thousands separators, fixed or trimmed decimals, currency and unit
   affixes, zero padding, compact notation (1.2K, 3.4M) and five locales, for any number CSS can compute: a
   literal, a calc(), a custom property set by a :checked rule, the output of reduce.css. Intl.NumberFormat
   is the JS equivalent; CSS has no number-to-text conversion other than counter(), which shows integers only.

   Use:      <span style="--format: 1234567.891; --format-decimals: 2"></span>        → 1,234,567.89
             <output style="--format: calc(var(--qty) * 4.5); --format-prefix: '$'; --format-decimals: 2">
   The element's ::before shows the number (its own content, if any, follows).
     --format             the number (any calc() that gives a number). Not inherited.
     --format-after       a second number, in the ::after (same options; set them on the ::after to differ)
     --format-decimals    fraction digits, rounded half up (default 0)
     --format-trim: 1     drop trailing fraction zeros (and the point when nothing is left)
     --format-pad         minimum integer digits, zero-padded (default 1): 7 with pad 2 is 07
     --format-group: 0    no group separators
     --format-compact: 1  K, M, B, T with one decimal under 10 (1.2K, 12K, 999K, 1M), trailing zeros dropped
     --format-prefix      a string before the digits, after the minus sign ("$", "€ ")
     --format-suffix      a string after them (" kg", "%": multiply by 100 yourself for a percentage)
     --format-locale      en (1,234.5, the default), de (1.234,5), fr (1 234,5), ch (1’234.5),
                          in (12,34,567.5: Indian grouping), plain (1234.5)
   All but --format inherit, so set them once on a container.

   How: inside @container style(--format) (true for the element that sets it; its children reset it to initial, so
   they don't match), the ::before inherits the number's tokens and computes, in registered <number> and <integer> properties: the rounded integer N = round(|x| × 10^decimals),
   each digit and whether it is shown (N ≥ 10^k, or k inside the padding / the decimals), and for each gap between
   digits a separator code. Each becomes a counter, drawn by a `fixed` counter style (pf-fdigit maps 10-19 to the
   digits and 0 to nothing; pf-fsep-<locale> maps 1 to the group separator and 2 to the point). The tokens of
   --format are evaluated in the ::before, so a value can use container units of the element (reduce.css does).

   Limits: 15 digits in Chrome and Safari; Firefox computes in 32-bit floats, so its numbers keep about 7
   significant digits (16,777,216 is exact, 123,456,789 is not). Half-up rounding of the binary value (1.005 with
   2 decimals is 1.00, as toFixed()). The ::before is taken; one number per element. Compact notation is the
   en short scale only. Negative numbers get a hyphen-minus, as Intl's en. WebKit draws no ::before on an empty
   element whose content comes only from a container query; a WebKit-only layer gives every ::before a
   revert-layer content declaration, which works around it.

   Prior art: Intl.NumberFormat / toLocaleString (JS). In CSS, counter() shows integers, and @counter-style can
   pad (pad: 3 "0") but not group or place a point, so CSS-only pages print integers, or split a decimal into
   two integer counters by hand (integer part, then a padded fraction). */"""


def flag_ge(x, t):
    """[x >= t] for integer-valued x, t."""
    return f'clamp(0, {x} - {t} + 1, 1)'


def build():
    gen = 'polyfills/gen/format.py'
    css = [L.header(gen, 'polyfills/README.md#format'), DOC, '', L.section('Registered properties')]
    # The big numbers (--_fv, --_fa, --_fs, --_fN) stay unregistered: a registered <number> reaches var() as its
    # serialization, 6 significant digits in Chrome (1234567 becomes 1.23457e+06). Small integers are exact.
    props = [('--_fe', 'integer'), ('--_fd', 'integer'), ('--_ft', 'integer'), ('--_fm', 'integer'), ('--_fsg', 'integer')]
    for k in range(DIGITS):
        props += [(f'--_fz{k}', 'integer'), (f'--_fh{k}', 'integer'), (f'--_fg{k}', 'integer'), (f'--_fp{k}', 'integer')]
    for n, t in props:
        css.append(f"@property {n} {{ syntax: '<{t}>'; inherits: false; initial-value: 0; }}")

    css += ['', L.section('Counter styles'),
            '@counter-style pf-fdigit { system: fixed 0; symbols: ' + ' '.join(['""'] * 10 + [f'"{d}"' for d in range(10)]) + '; }',
            '@counter-style pf-fsign { system: fixed 0; symbols: "" "-"; }',
            '@counter-style pf-fcompact { system: fixed 0; symbols: "" "K" "M" "B" "T"; }']
    for loc, (g, p) in LOCALES.items():
        css.append(f'@counter-style pf-fsep-{loc} {{ system: fixed 0; symbols: "" "{g}" "{p}"; }}')

    for pseudo, prop in (('before', '--format'), ('after', '--format-after')):
        N, D = 'var(--_fN)', 'var(--_fd)'
        css += ['', L.section(f'The digits: ::{pseudo} shows {prop}'), f'@container style({prop}) {{',
                '  ' + L.group(f'Children of a formatted element: {prop} stops here'),
                f'  :where(*) {{ {prop}: initial; }}',
                '  ' + L.group(f'The ::{pseudo}'),
                f'  :where(*)::{pseudo} {{',
                '    ' + L.group('The number: sign, magnitude, compact exponent, decimals, N = round(|x| × 10^decimals)'),
                f'    --_fv: var({prop});',
                '    --_fa: abs(var(--_fv));',
                '    --_fe: calc(var(--format-compact, 0) * (' + ' + '.join(
                    f'clamp(0, sign(var(--_fa) - {t}) + 1, 1)' for t in ('999.5', '999500', '999500000', '999500000000')) + '));',
                '    --_fs: calc(var(--_fa) / pow(1000, var(--_fe)));',
                '    --_fd: calc(var(--format-compact, 0) * (1 - clamp(0, sign(var(--_fs) - 10) + 1, 1))'
                ' + (1 - var(--format-compact, 0)) * var(--format-decimals, 0));',
                f'    --_fN: round(nearest, var(--_fs) * pow(10, {D}), 1);',
                '    --_ft: max(var(--format-trim, 0), var(--format-compact, 0));',
                f'    --_fm: calc({D} + max(var(--format-pad, 1), 1));',
                f'    --_fsg: calc(max(0, -1 * sign(var(--_fv))) * {flag_ge(N, 1)});',
                '    ' + L.group('Per digit k: z (digits 0..k all zero), h (shown), g (counter: 0 or 10 + digit), p (separator after it)')]
        for k in range(DIGITS):
            css.append(f'    --_fz{k}: calc(1 - clamp(0, mod({N}, 1e{k + 1}), 1));')
        for k in range(DIGITS):
            frac = f'clamp(0, {D} - {k}, 1)'   # digit k is a fraction digit
            css.append(f'    --_fh{k}: calc(max({flag_ge(N, f"1e{k}")}, clamp(0, var(--_fm) - {k}, 1))'
                       f' * (1 - var(--_ft) * var(--_fz{k}) * {frac}));')
        for k in range(DIGITS):
            css.append(f'    --_fg{k}: calc(var(--_fh{k}) * (10 + mod(round(down, {N} / 1e{k}, 1), 10)));')
        for k in range(1, DIGITS):
            point = f'(1 - min(abs({k} - {D}), 1)) * var(--_fh{k - 1})'
            group = (f'var(--format-group, 1) * clamp(0, {k} - {D}, 1) * (1 - min(mod({k} - {D} - var(--_fgo, 0), var(--_fgn, 3)), 1))'
                     f' * clamp(0, {k} - {D} - var(--_fgo, 0), 1) * var(--_fh{k})')
            css.append(f'    --_fp{k}: calc(2 * {point} + {group});')
        resets = ['pf-fsg var(--_fsg)', 'pf-fcx var(--_fe)'] + [f'pf-f{k} var(--_fg{k})' for k in range(DIGITS)] + \
                 [f'pf-fs{k} var(--_fp{k})' for k in range(1, DIGITS)]
        css.append('    counter-reset: ' + '\n      '.join(resets) + ';')
        body = []
        for k in range(DIGITS - 1, -1, -1):
            body.append(f'counter(pf-f{k}, pf-fdigit)')
            if k:
                body.append(f'counter(pf-fs{k}, var(--_fsep, pf-fsep-en))')
        css.append('    --_fc: counter(pf-fsg, pf-fsign) var(--format-prefix, "")\n      ' + '\n      '.join(
            ' '.join(body[i:i + 4]) for i in range(0, len(body), 4)) + '\n      counter(pf-fcx, pf-fcompact) var(--format-suffix, "");')
        css += ['    content: var(--_fc);', '  }', '}']
    css += ['', L.section('WebKit: generate the ::before and ::after', 'WebKit makes no ::before box when its content comes only from a style query on its own originating element (bugs/webkit-style-query-pseudo-no-box.html); any unconditional rule matching the pseudo-element fixes it. hanging-punctuation is WebKit-only. (Firefox and WebKit also create no ::before when --format first arrives later by inheritance, bugs/firefox-style-query-pseudo-not-created.html: set --format on the element from the start.)'),
            '@supports (hanging-punctuation: first) {',
            '  @layer polyfill.format { :where(*)::before, :where(*)::after { content: var(--_fc, revert-layer); } }',
            '}', '', L.section('Locales', 'Indian grouping: 3 digits, then groups of 2 (--_fgo offsets the 2-digit groups by one)')]
    for loc in LOCALES:
        if loc == 'en':
            continue
        extra = ' --_fgn: 2; --_fgo: 1;' if loc == 'in' else ''
        for pseudo, prop in (('before', '--format'), ('after', '--format-after')):
            css.append(f'@container style({prop}) and style(--format-locale: {loc}) {{ :where(*)::{pseudo} {{ --_fsep: pf-fsep-{loc};{extra} }} }}')
    text = '\n'.join(css) + '\n'
    L.check(text, gen)
    return text


if __name__ == '__main__':
    t = build()
    open(OUT, 'w').write(t)
    print(f'wrote src/format.css ({len(t):,} bytes)')
