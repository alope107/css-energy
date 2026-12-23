"""Bodies as the ported stages see them: what is known at build time (shape) and this step's values (cssgraph)."""
from __future__ import annotations

from dataclasses import dataclass

from cssgraph import Expr, Vec3, abs_, dot, sum_
from cssgraph.expr import lift

from .bridge import Bridge


@dataclass(frozen=True)
class Body:
    index: int
    half: tuple[float, float, float] | None   # a box's half extents
    radius: float | None                      # a sphere's radius
    bound: float                              # bounding radius
    inv_mass: float
    inv_inertia: tuple[float, float, float]   # about the body's own axes
    p: Vec3                                   # predicted position
    v: Vec3                                   # predicted velocity
    w: Vec3                                   # predicted angular velocity
    axes: tuple[Vec3, Vec3, Vec3] | None      # a box's predicted axes, in world space
    awake: Expr                               # --aw<i>: not asleep (a sleeping body is immovable this pass)
    simulated: Expr                           # --ac<i>: awake, and this pass advances time (a gate)
    dozing: Expr                              # --as<i>: asleep, and this pass advances time (a gate)
    ready: Expr                               # --rd<i>: simulated and still for SLEEP_K passes (a gate)
    moving: Expr                              # --mf<i>: its stillness count was just reset
    fast: Expr                                # --fa<i>: moving fast while something sleeps (a gate)
    restless: Expr                            # --nr<i>: not yet still for SLEEP_K passes

    @property
    def is_box(self) -> bool:
        return self.half is not None

    def reach(self, n: Vec3) -> Expr:
        """How far the body extends from its centre along the unit vector n."""
        if not self.is_box:
            return lift(self.radius)
        return sum_(h * abs_(dot(n, axis)) for h, axis in zip(self.half, self.axes))


def bodies(M) -> list[Body]:
    """The model's bodies, with this step's values read from the unported stages (predicted position and axes)."""
    br = Bridge.of(M)
    out = []
    for i, b in enumerate(M.BODIES):
        box = b['k'] == 'box'
        out.append(Body(
            index=i,
            half=tuple(b['h']) if box else None,
            radius=None if box else b['r'],
            bound=b['R'],
            inv_mass=b['im'],
            inv_inertia=tuple(b['ii']),
            p=br.read3(M.B[i]['p']),
            v=br.read3(M.B[i]['v']),
            w=br.read3(M.B[i]['o']),
            axes=tuple(br.read3(axis) for axis in M.B[i]['col']) if box else None,
            awake=br.prop(f'aw{i}'),
            simulated=br.prop(f'ac{i}'),
            dozing=br.prop(f'as{i}'),
            ready=br.prop(f'rd{i}'),
            moving=br.prop(f'mf{i}'),
            fast=br.prop(f'fa{i}'),
            restless=br.prop(f'nr{i}'),
        ))
    return out
