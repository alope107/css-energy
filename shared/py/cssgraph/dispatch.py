"""Dispatch: specialised straight-line programs, each chosen by a container query.

A step that runs on many elements (a chain's levels) and branches on a few small integers its parent holds (a mode, a
token code) can be specialised: one straight-line program (a `Seq`) per value of those keys, each in a rule gated on
them, so each element evaluates only its own variant's code (js-minus-js's parser: ~1,600 variants of one step, 465 of
them used). Specialising folds whole branches away (and `Seq` skips building them), so variants are small; many print
identically, and those share one rule whose condition lists every key they serve (each rule costs time on every element
whether it applies or not). The variants are mutually exclusive, so their temps can share names: the page registers as
many as the largest variant needs, not one per temp.

    rules = Rules(('vh', 'tcq'))
    for key, seq in variants:                                     # key: (mode, token code)
        names = pool(seq.temps, outputs)                         # outputs keep their names, temps get t0, t1 …
        rules.add([key], ' '.join(declarations(seq.temps, ref, names)))
    for group, text in rules.css('.step'): …                      # '@container (style(--vh: 2) and …) { .step { … } }'

Keys must be small integers (`style()` never matches a computed <integer> of 256 or more in Chrome). Rules come out in
the order their bodies were first added; that is safe because no two match one element (`add` refuses a key twice).
"""
from __future__ import annotations

from typing import Callable, Iterable

from .seq import css as _css


def pool(temps, outputs=(), out: str = '{}', temp: str = 't{}', count_outputs: bool = False) -> dict:
    """{temp name: property name}: an output keeps its name (out.format(name)); every other temp takes the next pooled
    name (temp.format(i)), i counting the temps before it (and the outputs too, with count_outputs), so the variants of
    one dispatch reuse the same few names."""
    outputs = set(outputs); names = {}; i = 0
    for n, _ in temps:
        if n in outputs: names[n] = out.format(n)
        else: names[n] = temp.format(i)
        if count_outputs or n not in outputs: i += 1
    return names


def declarations(temps, ref: Callable[[str, str], str], names: dict) -> list[str]:
    """'--name: value;' for each temp: ref(role, name) reads a state variable ('S') or an input ('I'), names[] a temp"""
    r = lambda role, n: f'var(--{names[n]})' if role == 'T' else ref(role, n)
    return [f'--{names[n]}: {_css(x, r)};' for n, x in temps]


def style_any(name: str, values) -> str:
    """style(--name: v), or an or-list of them in parentheses"""
    values = list(values)
    if len(values) == 1: return f'style(--{name}: {values[0]})'
    return '(' + ' or '.join(f'style(--{name}: {v})' for v in values) + ')'


class Rules:
    """Rule bodies by the keys they serve: identical bodies merge."""

    def __init__(self, keys: tuple[str, ...]):
        self.keys = tuple(keys)
        self._by_body: dict[str, list[tuple]] = {}      # body -> its keys, in the order added
        self._seen: set[tuple] = set()

    def add(self, keys: Iterable[tuple], body: str) -> None:
        """body applies where the parent's key properties hold one of keys (tuples, one value per key property)"""
        ks = self._by_body.setdefault(body, [])
        for k in keys:
            k = tuple(k)
            assert len(k) == len(self.keys), (k, self.keys)
            if k in self._seen:
                raise ValueError(f'two bodies for {dict(zip(self.keys, k))}: their order would matter')
            self._seen.add(k); ks.append(k)

    def __len__(self):
        return len(self._by_body)

    def condition(self, keys: list[tuple]) -> str:
        """a container query condition matching exactly keys: grouped by the first key property's value, values whose
        other keys are alike sharing a term (style(--a: 1) or style(--a: 2)) and (style(--b: 7))"""
        return _condition(self.keys, keys)

    def css(self, selector: str, group: Callable[[list[tuple]], str] | None = None) -> list[tuple]:
        """[(group, '@container … { selector { body } }')] in the order the bodies were first added; group(keys) labels
        each rule (a section of the caller's), None without"""
        return [(group(ks) if group else None, f'@container {self.condition(ks)} {{ {selector} {{ {body} }} }}')
                for body, ks in self._by_body.items()]


def _condition(names, keys) -> str:
    terms = _terms(names, keys)
    return terms[0] if len(terms) == 1 else ' or '.join(f'({c})' for c in terms)


def _terms(names, keys) -> list[str]:
    """the condition as terms to or together, each an and of style queries"""
    if len(names) == 1:
        return [style_any(names[0], [k[0] for k in keys])]
    rest: dict = {}                                   # first value -> the rest of its keys, in order
    for k in keys: rest.setdefault(k[0], []).append(k[1:])
    by_rest: dict = {}                                # the rest -> the first values with exactly that rest
    for v, r in rest.items(): by_rest.setdefault(tuple(r), []).append(v)
    out = []
    for r, vs in by_rest.items():
        sub = _terms(names[1:], list(r))
        out.append(f'{style_any(names[0], vs)} and ' + (sub[0] if len(sub) == 1 else '(' + ' or '.join(f'({c})' for c in sub) + ')'))
    return out
