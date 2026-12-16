import re
import unittest

from cssgraph import INTEGER, Program, evaluate, stylesheet, tree
from cssgraph.css import fn_tree, tree_digits, tree_radices
from cssgraph.pyfn import function


def run(rules, call, props):
    """The value Chrome would give: the text's if()s and @function calls evaluated by hand (style() tests the digit
    properties in `props`; the first true test wins, else the else branch)."""
    bodies = {m.group(1): m.group(2) for r in rules for m in [re.fullmatch(r'@function (--[\w-]+)\(\) \{ result: (.*); \}', r)]}

    def ev(text):
        m = re.fullmatch(r'(--[\w-]+)\(\)', text)
        if m:
            return ev(bodies[m.group(1)])
        if not text.startswith('if('):
            return text
        inner, depth, arms, at = text[3:-1], 0, [], 0
        for i, c in enumerate(inner):          # split at top-level ';'
            depth += {'(': 1, ')': -1}.get(c, 0)
            if c == ';' and depth == 0:
                arms.append(inner[at:i].strip())
                at = i + 1
        arms.append(inner[at:].strip())
        for arm in arms:
            if arm.startswith('else:'):
                return ev(arm[5:].strip())
            cond = re.match(r'style\(--([\w-]+):', arm).group(1)
            branch = arm.split('): ', 1)[1]
            if props[cond] == int(cond_value(arm)):
                return ev(branch)
        raise AssertionError('no else')
    return ev(call)


def cond_value(arm):
    return re.match(r'style\(--[\w-]+: (?:calc\()?(-?\d+)', arm).group(1)


class Radices(unittest.TestCase):
    def test_radices(self):
        self.assertEqual(tree_radices(512, 3), [8, 8, 8])
        self.assertEqual(tree_radices(512, 2), [23, 23])
        self.assertEqual(tree_radices(3584, 3), [14, 16, 16])
        self.assertEqual(tree_radices(10, 1), [10])
        for n in (1, 2, 7, 100, 513, 7168):
            for levels in (1, 2, 3, 4):
                r = tree_radices(n, levels)
                prod = 1
                for x in r:
                    prod *= x
                self.assertGreaterEqual(prod, n)
                self.assertLessEqual(r[0], max(r))

    def test_digits(self):
        self.assertEqual(tree_digits('var(--k)', [4, 8, 8]),
                         ['round(down, var(--k) / 64)', 'mod(round(down, var(--k) / 8), 8)', 'mod(var(--k), 8)'])
        self.assertEqual(tree_digits('var(--k)', [9]), ['var(--k)'])


class FnTree(unittest.TestCase):
    def test_text(self):
        rules, call = fn_tree('m', [('h', 2), ('l', 3)], lambda k: None if k == 4 else f'--n{k}', '--z')
        self.assertEqual(call, 'if(style(--h: 0): --m_0(); style(--h: 1): --m_1(); else: --z)')
        self.assertEqual(rules, ['@function --m_0() { result: if(style(--l: 0): --n0; style(--l: 1): --n1; style(--l: 2): --n2; else: --z); }',
                                 '@function --m_1() { result: if(style(--l: 0): --n3; style(--l: 2): --n5; else: --z); }'])

    def test_every_index_three_levels_sparse(self):
        leaves = {k: f'--c{k}' for k in range(300) if k % 7}
        radices = tree_radices(300, 3)
        names = ['a', 'b', 'c']
        rules, call = fn_tree('t', list(zip(names, radices)), leaves.get, '--none')
        self.assertTrue(all(not r.endswith('result: ; }') for r in rules))
        for k in range(radices[0] * radices[1] * radices[2]):
            digits = dict(zip(names, (k // (radices[1] * radices[2]), k // radices[2] % radices[1], k % radices[2])))
            self.assertEqual(run(rules, call, digits), leaves.get(k, '--none'), k)

    def test_empty_subtrees_are_left_out_and_wide_digits_use_calc(self):
        rules, call = fn_tree('w', [('h', 300), ('l', 2)], lambda k: 'x' if k == 2 * 299 + 1 else None, 'd')
        self.assertEqual(call, 'if(style(--h: calc(299)): --w_299(); else: d)')
        self.assertEqual(len(rules), 1)
        self.assertEqual(fn_tree('e', [('h', 2)], lambda k: None, 'd'), ([], 'd'))


class ExprTree(unittest.TestCase):
    def test_tree_in_a_program(self):
        p = Program()
        a, b = p.input('a', kind=INTEGER), p.input('b', kind=INTEGER)
        table = {k: k * 10 + 0.5 for k in range(20) if k != 13}
        with p.stage('s', '#L0'):
            h = p.let('h', a + 0, kind=INTEGER, keep=True)
            l = p.let('l', b + 0, kind=INTEGER, keep=True)
            x = tree([(h, 3), (l, 8)], {8 * (k // 8) + k % 8: v for k, v in table.items()}, -1, name='tx')
            p.export(p.let('x', x + 1))
        sheet = p.lower()
        css = stylesheet(sheet, 'test')
        self.assertIn('/* === Functions', css)
        self.assertIn('@function --tx_0() { result: if(style(--l: 0): 0.5;', css)
        self.assertIn('--x:calc(if(style(--h: 0): --tx_0(); style(--h: 1): --tx_1(); style(--h: 2): --tx_2(); else: -1) + 1)', css)
        f = function(x, (h, l), kind='number')
        for k in range(24):
            self.assertEqual(f(k // 8, k % 8), table.get(k, -1))
        self.assertEqual(evaluate(sheet, {'a': 2, 'b': 1})['s']['x'], 171.5)
        self.assertEqual(evaluate(sheet, {'a': 1, 'b': 5})['s']['x'], 0)     # k = 13: not in the table
        with self.assertRaisesRegex(ValueError, 'by name'):
            tree([(a * 2, 2)], {0: 1})


if __name__ == '__main__':
    unittest.main()
