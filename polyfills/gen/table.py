#!/usr/bin/env python3
"""src/table.css: sortable, filterable tables with live column totals. Per column k (1..COLS) the same rules with
k substituted: the cell's value, the totals' anchor chain (--_t<k>), the outputs, the sort and the filter.

  python3 gen/table.py
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'shared', 'py'))
import csslabel as L

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, '..', 'src', 'table.css')
COLS = 6
BIG = 999999999

DOC = """/* table.css — sortable, filterable data tables with live totals, without script: click a header to sort by a
   column (numerically, either way), pick a filter, and the footer's sums and averages follow. No spec has
   this; it is what DataTables, AG Grid or a few lines of sort() do in JS.

   Use (needs reduce.css and format.css):
     <table class="table-data" style="--table-columns: 3">
       <thead><tr><th>Item</th>
         <th><label><input type=radio name=sort value="2-up">Price</label> <label><input type=radio name=sort value="2-down">↓</label></th> …
       <tbody><tr style="--c2: 4.5; --c3: 120"><td>Apples</td><td></td><td>120 g</td></tr> …
       <tfoot><tr><td>Total</td><td><output class=reduce-sum><i></i></output></td><td><output class=reduce-avg><i></i></output></td></tr>
     </table>
     --table-columns    the number of columns (it becomes a grid of that many)
     --c<k>             on a row: the value in column k (k = 1..6), what it sorts and totals by. An empty cell in
                        that column shows it through format.css (--format-* options apply, per column too)
     sorting            a radio (any name) with value "<k>-up" or "<k>-down", anywhere in the table
     filtering          --filter-col: k, and --filter-min / --filter-max: rows whose column k is outside are
                        hidden and left out of the totals. Set them from :has(:checked) rules of your own:
                        .t:has(#cheap:checked) { --filter-col: 2; --filter-max: 5 }
     outputs            reduce.css's .reduce-sum / -count / -avg in a footer cell total that cell's column
                        (with --reduce-decimals on the table for values with decimals)

   How: the table becomes a grid (rows display: contents), so each cell's order can move it: a checked sort
   radio gives every row order = round(value × 100), or minus that, which its cells inherit; the header row
   sorts first and the footer last. A row's keep flag is 1 or 0 from the filter (clamp() of the value against
   the bounds); a hidden row's cells get max-height 0, no padding and no block borders, so they collapse.
   (The sort key stays an unregistered token list: a registered <integer> reaches var() as its serialization,
   which Chrome writes as 1e+06 from a million up, and order rejects that.) Totals are reduce.css's anchor chain, one per column (--_t1 … --_t6, by :nth-child), each cell
   adding value × keep in width and keep in height; a footer output in column k is sized by --_t<k>.

   Limits: as reduce.css (anchor positioning, style queries), and :has(). Six columns, one cell per column per
   row (no colspan in the body). Sorting is numeric: give a text column a numeric --c<k> (a rank) to sort it.
   display: contents on rows: screen readers in old browsers lose the table structure (fixed in Chrome 89,
   Firefox 62, Safari 17). Values × 100 must fit in 32 bits for the sort order (±21 million). The table's cells'
   ::after are taken (::before shows an empty cell's value).

   Prior art: CSS-only "sortable tables" with radio hacks reorder by fixed precomputed positions per column
   (one hand-written order per row and column), and filters with :has() hide rows by class; totals need JS
   (DataTables, AG Grid, sorttable.js). Here the order and the totals come from the values. */"""


def build():
    gen = 'polyfills/gen/table.py'
    css = [L.header(gen, 'polyfills/README.md#table'), DOC, '', L.section('The grid')]
    names = ', '.join(f'--_t{k}' for k in range(1, COLS + 1))
    css += [':where(.table-data) {',
            '  display: grid; grid-template-columns: repeat(var(--table-columns, 3), auto); position: relative;',
            f'  anchor-scope: {names}; border-collapse: collapse;',
            '}',
            ':where(.table-data) > :where(thead, tbody, tfoot), :where(.table-data) :where(tr) { display: contents; }',
            ':where(.table-data) :where(tr) { --_keep: 1; --_ord: 0; }',
            ':where(.table-data) :where(td, th) {',
            '  order: var(--_ord); max-height: calc(var(--_keep) * 100000px); padding-block: calc(var(--_keep) * 0.35em);',
            '  border-block-width: calc(var(--_keep) * 1px); overflow: hidden; opacity: var(--_keep);',
            '}',
            f':where(.table-data) :where(thead) :where(td, th) {{ order: -{BIG}; }}',
            f':where(.table-data) :where(tfoot) :where(td, th) {{ order: {BIG}; }}',
            '@property --_keep { syntax: \'<number>\'; inherits: true; initial-value: 1; }',
            '', L.section('Per column')]
    for k in range(1, COLS + 1):
        c = f'var(--c{k})'
        css += [L.group(f'Column {k}'),
                f':where(.table-data) :where(tbody tr) > :nth-child({k}) {{ --_tv: {c}; }}',
                f':where(.table-data) :where(tbody tr) > :nth-child({k}):empty {{ --format: {c}; }}',
                # the totals' chain
                f':where(.table-data) :where(tbody tr) > :nth-child({k})::after {{',
                '  content: ""; position: absolute; right: 100%; bottom: 100%; visibility: hidden; pointer-events: none;',
                f'  anchor-name: --_t{k};',
                f'  width: calc(anchor-size(--_t{k} width, 0px) + round(nearest, {c} * var(--_keep) * pow(10, var(--reduce-decimals, 0)), 1) * 1px);',
                f'  height: calc(anchor-size(--_t{k} height, 0px) + var(--_keep) * 1px);',
                '}',
                f':where(.table-data) :where(tfoot tr) > :nth-child({k}) > :where(.reduce-sum, .reduce-count, .reduce-avg) {{',
                f'  width: anchor-size(--_t{k} width, 0px); height: anchor-size(--_t{k} height, 0px);',
                '}',
                # sort
                f':where(.table-data:has(input[value="{k}-up"]:checked)) :where(tbody tr) {{ --_ord: round(nearest, {c} * 100, 1); }}',
                f':where(.table-data:has(input[value="{k}-down"]:checked)) :where(tbody tr) {{ --_ord: calc(-1 * round(nearest, {c} * 100, 1)); }}',
                # filter
                f'@container style(--filter-col: {k}) {{',
                f'  :where(.table-data) :where(tbody tr) {{ --_keep: calc(clamp(0, sign({c} - var(--filter-min, -1e9)) + 1, 1) * clamp(0, sign(var(--filter-max, 1e9) - {c}) + 1, 1)); }}',
                '}']
    text = '\n'.join(css) + '\n'
    L.check(text, gen)
    return text


if __name__ == '__main__':
    t = build()
    open(OUT, 'w').write(t)
    print(f'wrote src/table.css ({len(t):,} bytes)')
