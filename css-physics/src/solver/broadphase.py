"""The broadphase (level 0): which bodies might touch a plane or each other this step, and the neighbourhood digests.

Each contact group, a body against a plane or a pair of bodies, gets a flag that gates its narrowphase and solve. A
plane's flag is the exact touch test (a box's reach along a normal is cheap), so a plane has no narrowphase. A pair's
flag compares the distance between centres with the bounding radii (plus MARGIN), except for two spheres, where
that is exact again.

The digests let sleeping bodies notice awake ones without a test per possible partner. Each simulated body j adds
its near flags into decimal words: body i is digit i % 6 of word i // 6 (a registered number keeps 6 significant
digits through var(), engine/README.md). Summed over all bodies (an asleep body declares no words, so adds nothing),
one digit per body tells it whether an awake body is near, whether a moving one is, and whether one that isn't ready
to sleep is.

They wake a sleeper for the next step, and it must be awake before it is hit: asleep it is immovable, so a ball thrown
at it bounced off as if off a wall, and it woke with no speed. So while anything sleeps, a fast body's words count what
it will be near LOOK steps from now, too (its flags don't: on every pair of every step that cost 10%).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from cssgraph import FLAG, NUMBER, Expr, Vec3, abs_, dot, max_, mod, norm, round_, sign, sum_

from .bodies import Body, bodies
from .bridge import Bridge
from .settings import LOOK

DIGITS = 6  # bodies per digest word
EPS = 0.000001


@dataclass(frozen=True)
class Group:
    """A body against a plane (b is None) or a pair of bodies (a < b)."""
    a: int
    b: int | None
    plane: str | None
    exact: bool  # the flag is the touch test itself: no separate narrowphase test

    @property
    def id(self) -> str:
        return f'w{self.a}{self.plane}' if self.plane else f'p{self.a}_{self.b}'

    @property
    def flag(self) -> str:
        return f'n{self.id}'

    def legacy(self) -> dict:
        """The dict rigid3d.py's unported stages take."""
        return dict(id=self.id, a=self.a, b=self.b, plane=self.plane, l0touch=self.exact, flag=self.flag)


@dataclass(frozen=True)
class Room:
    planes: dict[str, tuple[tuple[float, float, float], tuple[float, float, float]]]  # name: (normal, a point)
    walls: dict[str, int]          # a pair of opposite walls: name -> axis (the group faces away from the nearer one)
    half_width: dict[str, float]   # a wall pair's distance from the centre
    dynamic: dict[str, Callable]   # name -> (body index -> (normal, depth) or None): a plane chosen per body and step (css-fps)
    custom: dict[str, tuple[Callable, Callable]]  # name -> (flag(i), contacts(i, level, gate)): no plane (css-fps: a
                                                  # portal's rim); flag(i) is None where body i has no such group


def broadphase(M, plane_mask=None, planes=('F', 'C', 'X', 'Z')) -> list[Group]:
    br = Bridge.of(M)
    room = Room(M.PLANES, M.WALLS, {'X': M.WX, 'Z': M.WZ}, getattr(M, 'DYN', None) or {},
                getattr(M, 'CUSTOM', None) or {})
    bs = bodies(M)

    def mask(i, pl):
        m = plane_mask(i, pl) if plane_mask else None
        return None if m is None else br.read(m)

    # (no group where a custom group's flag or a dynamic plane is None: css-fps's rims, a platform slot body i doesn't have)
    groups = [Group(i, None, pl, True) for i in range(len(bs)) for pl in planes
              if not (pl in room.custom and room.custom[pl][0](i) is None)
              and not (pl in room.dynamic and room.dynamic[pl](i) is None)]
    groups += [Group(x, y, None, not bs[x].is_box and not bs[y].is_box)
               for x in range(len(bs)) for y in range(x + 1, len(bs))]
    flags = {}
    with br.level(0):
        for gr in groups:
            a = bs[gr.a]
            if gr.plane:
                near = plane_touch(a, gr.plane, room, br)
                m = mask(gr.a, gr.plane)
                if m is not None:
                    near = near * (1 - m)
                flags[gr] = declare_flag(br, gr, near, (a,))
            else:
                flags[gr] = declare_flag(br, gr, pair_near(a, bs[gr.b], M.MARGIN), (a, bs[gr.b]))
        digests(br, bs, M.MARGIN, LOOK * M.STEP, {(gr.a, gr.b): f for gr, f in flags.items() if not gr.plane})
    return groups


def declare_flag(br: Bridge, gr: Group, near: Expr, owners: tuple[Body, ...]) -> Expr:
    """The group's flag, computed while any of its bodies is simulated."""
    for body in owners:
        with br.program.when(body.simulated):
            flag = br.program.let(gr.flag, near, kind=FLAG)
    return flag


def plane_touch(a: Body, plane: str, room: Room, br: Bridge) -> Expr:
    """1 if body a reaches past the plane (a custom group: its own flag is on)."""
    if plane in room.custom:
        return br.read(room.custom[plane][0](a.index)) > 0
    if plane in room.dynamic:
        normal, depth, *_ = room.dynamic[plane](a.index)
        n = br.read3(normal)
        d0 = br.read(depth)
    elif plane in room.walls:
        axis = room.walls[plane]
        n = Vec3(*(1 if k == axis else 0 for k in range(3)))  # the reach is the same toward either wall
        d0 = abs_(a.p[axis]) - room.half_width[plane]
    else:
        normal, point = room.planes[plane]
        n = Vec3(*normal)
        d0 = dot(n, Vec3(*point) - a.p)
    return d0 + a.reach(n) > 0


def pair_reach(a: Body, b: Body, margin: float) -> float:
    """How far apart the centres are when the bodies are near: their bounding spheres (two spheres: the spheres
    themselves) within margin of touching."""
    return a.radius + b.radius if not (a.is_box or b.is_box) else a.bound + b.bound + margin


def pair_near(a: Body, b: Body, margin: float) -> Expr:
    return pair_reach(a, b, margin) - norm(a.p - b.p) > 0


def soon_near(a: Body, b: Body, margin: float, ahead: float) -> Expr:
    """1 if b is near a, or will be within `ahead` seconds at the speed it comes closer."""
    apart = a.p - b.p
    distance = max_(norm(apart), EPS)
    return pair_reach(a, b, margin) + round(ahead, 9) * max_(0, dot(apart, b.v)) / distance - distance > 0


def digests(br: Bridge, bs: list[Body], margin: float, ahead: float, pair_flag: dict[tuple[int, int], Expr]) -> None:
    p = br.program
    words = (len(bs) + DIGITS - 1) // DIGITS
    near = lambda i, j: pair_flag[(min(i, j), max(i, j))]
    declared: dict[int, list[tuple[Body, Expr]]] = {m: [] for m in range(words)}
    for b in bs:
        for m in range(words):
            others = [i for i in range(DIGITS * m, min(len(bs), DIGITS * (m + 1))) if i != b.index]
            if others:
                word = sum_(near(i, b.index) * 10 ** (i % DIGITS) for i in others)
                soon = sum_(soon_near(bs[i], b, margin, ahead) * 10 ** (i % DIGITS) for i in others)
                with p.when(b.simulated):  # (kind: a word of one flag alone would register an <integer>)
                    w = p.let(f'nm{b.index}_{m}', word, kind=NUMBER)
                with p.when(b.fast, overrides=True):
                    p.let(f'nm{b.index}_{m}', soon, kind=NUMBER)
                declared[m].append((b, w))
    sums = {}
    for m in range(words):
        with p.when(br.prop('mix')):  # something awake and something asleep
            sums['SN', m] = p.let(f'SN{m}', sum_(w for _, w in declared[m]), kind=NUMBER)
            sums['SP', m] = p.let(f'SP{m}', sum_(w * b.moving for b, w in declared[m]), kind=NUMBER)
        with p.when(br.prop('anyrd')):  # some body is ready to sleep
            sums['SB', m] = p.let(f'SB{m}', sum_(w * b.restless for b, w in declared[m]), kind=NUMBER)

    def digit(word: str, i: int) -> Expr:
        return sign(mod(round_(sums[word, i // DIGITS] / 10 ** (i % DIGITS), 1, 'down'), 10))

    for b in bs:
        i = b.index
        with p.when(b.dozing):
            p.let(f'pk{i}', digit('SP', i), kind=FLAG)   # asleep, near a body that is moving
        with p.when(b.ready):
            p.let(f'bk{i}', digit('SB', i), kind=FLAG)   # ready to sleep, touching one that isn't
        with p.when(b.dozing):
            p.let(f'nb{i}', digit('SN', i), kind=FLAG, keep=True)   # asleep, near an awake body (rigid3d.container_names reads it)
