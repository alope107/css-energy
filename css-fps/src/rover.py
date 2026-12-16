"""rover.py: the player drawn as a little rover (body 0, seen through the portals and in its ghosts).

Model space: CSS px, y down, the origin at the player sphere's centre (the floor 22 below, at y +22), the rover's front
towards -z (the view's forward at yaw 0). Every part is a flat face (a box's sides, a disc, a cutout): no meshes.

    .rov   the rover: animates the view's yaw (YT + YP), pitch (PT) and the player's velocity (VX0, VZ0) from the
           registers' timelines itself (no inherit chain from .view, which would restyle the scene copies)
    .rch   the chassis: its heading eases after the view's yaw (a transition of its cos and sin: a transition of the
           angle would spin the long way round at the wrap). From the velocity in its own frame and how far it still
           has to turn it sets each wheel's spin (--rw0..5: -1, 0, 1)
      .rw<k> > .rws   a wheel and its spinner (a compositor rotateX, paused at 0, reversed at -1). The four corners
           are mecanum wheels (rollers at 45 degrees: forward + strafe), the middle two omni wheels (rollers across the
           rim: they slide sideways). Strafing right spins FL and RR forward and FR and RL back, as a real mecanum
           drive does; a turn spins one side against the other.
      .rtu   the turret on the deck: turns to the view's yaw (so it swivels on the chassis while the chassis catches up)
        .rhd the head and the portal gun on its right: pitched with the view; the gun's muzzle in the gun's colour
           (--gc from --wpr, as the HUD gun's)

What it costs per frame: walking straight, only the body wrapper moves (as the disc did, minus the disc's own restyle
towards the eye); turning, .rov, .rch, .rtu and .rhd restyle in the copies that show it. The wheels' flags are
inherited integers that change only when a wheel starts, stops or reverses. The lighter copies (.lo) drop the treads,
the eyes and the RTG.
"""
import math
from urllib.parse import quote

RS = 2              # faces laid out RS times their size and scaled back (sharper raster up close through a portal)
WR, WW = 9.0, 6.0   # wheel radius (to the tread's flats), width
AXY = 22 - WR - 0.5 # the axles' height (y): the tread's flats just clear of the floor (a hexagon's corners reach it)
WX = 18.5           # the wheels' centres, x
WZ = (-15.0, 0.0, 15.0)
TREAD = 6           # the tread's flats
SPIN = 0.32         # s per turn of a wheel: walking (380/s) would be 0.15 s, which aliases at 60 Hz with 5 spokes
VTH = 40            # rim speed (units/s) under which a wheel stands still
TURNK = 420         # rim speed per unit of sin(yaw left to turn): how hard the chassis's catch-up turn spins the wheels
EASE = 0.45         # s, the chassis's heading easing after the view's yaw
HY = 45.0           # the head's centre above the body's (the eye, gen.py's EYE, is 50 above: in its forehead)

WHITE, PANEL, DARK, GOLD, GUN = (226, 230, 235), (190, 197, 206), (52, 57, 64), (214, 168, 64), (52, 58, 66)
SHADE = {'u': 1.0, 'd': 0.45, 'f': 0.86, 'b': 0.8, 'l': 0.7, 'r': 0.74}


def f(v):
    s = f'{v:.3f}'.rstrip('0').rstrip('.')
    return '0' if s in ('-0', '') else s


def rgb(c, k=1.0):
    return f'rgb({round(c[0] * k)} {round(c[1] * k)} {round(c[2] * k)})'


def svg(body, w, h, vb=None):
    vb = vb or f'0 0 {f(w)} {f(h)}'
    s = f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='{vb}' width='{f(w)}' height='{f(h)}'>{body}</svg>"
    return 'url("data:image/svg+xml,' + quote(s, safe=" '=:/(),;-.") + '")'


class Faces:
    """faces as <i class="rf rv<n>"> with a rule each (size, place, look): the markup is repeated in every scene copy,
    the rules are written once"""
    def __init__(self):
        self.n, self.css = 0, []

    def face(self, w, h, tf, look, cls=''):
        n = self.n
        self.n += 1
        self.css.append(f'.rv{n}{{width:{f(w * RS)}px;height:{f(h * RS)}px;margin:{f(-h * RS / 2)}px 0 0 {f(-w * RS / 2)}px;'
                        f'transform:{tf} scale({f(1 / RS)});{look}}}')
        return f'<i class="rf rv{n}{" " + cls if cls else ""}"></i>'

    def box(self, x0, y0, z0, x1, y1, z1, col, looks=None, skip='', cls=''):
        """a box's faces: f (front, -z), b (+z), l (-x), r (+x), u (up, -y), d (down); looks[side] overrides the
        background; skip: sides not drawn"""
        cx, cy, cz = (x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2
        dx, dy, dz = x1 - x0, y1 - y0, z1 - z0
        T = lambda x, y, z, r: f'translate3d({f(x)}px,{f(y)}px,{f(z)}px){r}'
        sides = {'f': (dx, dy, T(cx, cy, z0, ' rotateY(180deg)')), 'b': (dx, dy, T(cx, cy, z1, '')),
                 'l': (dz, dy, T(x0, cy, cz, ' rotateY(-90deg)')), 'r': (dz, dy, T(x1, cy, cz, ' rotateY(90deg)')),
                 'u': (dx, dz, T(cx, y0, cz, ' rotateX(90deg)')), 'd': (dx, dz, T(cx, y1, cz, ' rotateX(-90deg)'))}
        looks = looks or {}
        return ''.join(self.face(w, h, tf, looks.get(s, f'background:{rgb(col, SHADE[s])}'), cls)
                       for s, (w, h, tf) in sides.items() if s not in skip)


# --- images (inline SVG: in rules without var(), so a restyle never repaints them) ------------------------------
def wheel_side(mecanum):
    """a wheel seen from outside: the tyre of rollers, the hub plate with five holes (the spin is visible), a gold cap"""
    rollers = []
    for k in range(8 if mecanum else 10):
        a = k * (45 if mecanum else 36)
        if mecanum:     # slanted rollers, their ends showing past the rim
            rollers.append(f"<rect x='-9' y='-44.5' width='18' height='10' rx='5' fill='#565d66' stroke='#181b1f' stroke-width='1.6' "
                           f"transform='rotate({a}) rotate(45 0 -39.5)'/>")
        else:           # two staggered rows of rollers along the rim
            r = 42 if k % 2 else 36
            rollers.append(f"<rect x='-7' y='{-r - 4}' width='14' height='8' rx='4' fill='#565d66' stroke='#181b1f' stroke-width='1.4' "
                           f"transform='rotate({a})'/>")
    holes = ''.join(f"<circle cx='0' cy='-16' r='5.5' fill='#262a30' transform='rotate({k * 72})'/>" for k in range(5))
    body = (f"<circle r='49' fill='#202328'/>{''.join(rollers)}"
            f"<circle r='29' fill='#9aa3ae' stroke='#596169' stroke-width='3'/>{holes}"
            f"<circle r='8' fill='#d6a840' stroke='#705418' stroke-width='2'/>")
    return svg(body, 100, 100, '-50 -50 100 100')


def wheel_in():
    """a wheel seen from the chassis's side: the tyre and a plain hub"""
    return svg("<circle r='49' fill='#202328'/><circle r='40' fill='#2c3036'/><circle r='22' fill='#596169'/><circle r='7' fill='#2c3036'/>",
               100, 100, '-50 -50 100 100')


def tread(mecanum):
    if mecanum:     # rollers at 45 degrees across the tread
        return 'background:repeating-linear-gradient(45deg,#2a2e34 0 3px,#596069 3px 6px,#3a3f46 6px 8px)'
    return 'background:repeating-linear-gradient(90deg,#2a2e34 0 2px,#596069 2px 5px,#3a3f46 5px 7px)'


def rocker():
    """the rocker-bogie (seen from the side, z across, y down): the rocker from the front wheel to the body's pivot and
    on to the bogie's pivot, the bogie between the middle and rear wheels; the image spans z -26..26, y -6..18"""
    S = 4       # image units per world unit
    P = lambda z, y: f'{f((z + 26) * S)},{f((y + 6) * S)}'
    hub = lambda z: (z, AXY)
    piv, bog = (-3.0, -4.0), (8.5, 5.0)
    arm = lambda pts, w, col: (f"<polyline points='{' '.join(P(*p) for p in pts)}' fill='none' stroke='{col}' stroke-width='{w * S}' "
                               "stroke-linecap='round' stroke-linejoin='round'/>")
    body = (arm([hub(WZ[0]), piv, bog], 3.4, '#596169') + arm([hub(WZ[1]), bog, hub(WZ[2])], 3.0, '#596169') +
            arm([hub(WZ[0]), piv, bog], 1.8, '#aeb6c0') + arm([hub(WZ[1]), bog, hub(WZ[2])], 1.5, '#aeb6c0') +
            ''.join(f"<circle cx='{P(*p).split(',')[0]}' cy='{P(*p).split(',')[1]}' r='{2.4 * S}' fill='#d6a840' stroke='#705418' stroke-width='3'/>"
                    for p in (piv, bog)))
    return svg(body, 52 * S, 24 * S)


def deck():
    """the deck: panel lines, a gold-foil plate and two vents"""
    body = ("<rect width='96' height='128' fill='#e2e6eb'/>"
            "<rect x='6' y='6' width='84' height='116' rx='4' fill='none' stroke='#a9b1bb' stroke-width='2'/>"
            "<rect x='20' y='74' width='56' height='40' rx='3' fill='#c99b3a'/>"
            "<path d='M20 84h56M20 94h56M20 104h56' stroke='#e8c26a' stroke-width='2'/>"
            "<rect x='14' y='14' width='22' height='8' rx='4' fill='#3a3f46'/><rect x='60' y='14' width='22' height='8' rx='4' fill='#3a3f46'/>")
    return svg(body, 96, 128)


def nose():
    """the chassis's front: two headlights either side of a dark grille"""
    body = ("<rect width='104' height='64' fill='#c2c9d1'/><rect y='0' width='104' height='6' fill='#e2e6eb'/>"
            "<rect x='32' y='22' width='40' height='22' rx='4' fill='#353a41'/>"
            "<path d='M38 27v12M45 27v12M52 27v12M59 27v12M66 27v12' stroke='#596169' stroke-width='2.5'/>"
            "<circle cx='16' cy='30' r='10' fill='#fff7d6' stroke='#565d66' stroke-width='4'/>"
            "<circle cx='88' cy='30' r='10' fill='#fff7d6' stroke='#565d66' stroke-width='4'/>"
            "<rect x='8' y='52' width='88' height='4' rx='2' fill='#d6a840'/>")
    return svg(body, 104, 64)


def face_img():
    """the head's front: a dark visor (the eyes are elements of their own, so they can blink)"""
    body = ("<rect width='64' height='64' rx='10' fill='#e2e6eb'/>"
            "<rect x='4' y='10' width='56' height='38' rx='12' fill='#15191e' stroke='#596169' stroke-width='2'/>"
            "<rect x='22' y='54' width='20' height='4' rx='2' fill='#a9b1bb'/>")
    return svg(body, 64, 64)


def eye_img():
    body = ("<circle cx='50' cy='50' r='46' fill='#062a2a' stroke='#33f5e2' stroke-width='6'/>"
            "<circle cx='50' cy='50' r='30' fill='#33f5e2'/><circle cx='50' cy='50' r='14' fill='#d8fffb'/>"
            "<circle cx='36' cy='34' r='9' fill='white' fill-opacity='.85'/>")
    return svg(body, 100, 100)


def ring_img():
    body = ("<circle cx='50' cy='50' r='48' fill='#7d8792' stroke='#45505a' stroke-width='4'/>"
            "<circle cx='50' cy='50' r='34' fill='#aeb6c0'/>"
            "<path d='M50 4v16' stroke='#d6a840' stroke-width='6'/>")
    return svg(body, 100, 100)


# --- the model ---------------------------------------------------------------------------------------------
def build():
    """(html, css) of the rover"""
    F = Faces()
    css = []
    CT = -13.0      # the deck's height (y)
    chassis = F.box(-13, CT, -17, 13, 3, 17, WHITE,
                    looks={'u': f'background:{deck()} center/100% 100%',
                           'f': f'background:{nose()} center/100% 100%'})
    # the RTG at the back (Curiosity's power source): a dark finned box, tilted up
    rtg = (f'<div class="rg rtg">' + F.box(-6, -4, -4, 6, 4, 4, DARK, skip='f',
           looks={s: f'background:repeating-linear-gradient(90deg,{rgb(DARK, SHADE[s])} 0 3px,{rgb(DARK, SHADE[s] * 0.6)} 3px 5px)'
                  for s in 'lrb'}) + '</div>')
    css.append(f'.rtg{{transform:translate3d(0,{f(CT + 2)}px,20px) rotateX(-25deg)}}')
    rockers = ''.join(F.face(52, 24, f'translate3d({f(s * 14.3)}px,6px,0) rotateY(-90deg)', f'background:{rocker()} center/100% 100%', 'rk')
                      for s in (-1, 1))
    wheels = []
    apo = WR
    side = 2 * apo * math.tan(math.pi / TREAD)
    dia = 2 * apo / math.cos(math.pi / TREAD)
    for k, (s, z) in enumerate((s, z) for z in WZ for s in (-1, 1)):
        mec = z != 0
        parts = [F.face(dia, dia, f'translate3d({f(s * WW / 2)}px,0,0) rotateY({90 * s}deg)', f'background:{wheel_side(mec)} center/100% 100%;border-radius:50%'),
                 F.face(dia, dia, f'translate3d({f(-s * WW / 2)}px,0,0) rotateY({-90 * s}deg)', f'background:{wheel_in()} center/100% 100%;border-radius:50%', 'rtr')]
        # the tread: TREAD flats around the axle (mecanum corners: rollers one way on FL/RR, the other on FR/RL)
        tl = tread(mec)
        if mec and (s < 0) != (z < 0):
            tl = tl.replace('45deg', '-45deg')
        for t in range(TREAD):
            parts.append(F.face(WW, side, f'rotateX({f(360 * t / TREAD)}deg) translateZ({f(apo)}px)', tl, 'rtr'))
        wheels.append(f'<div class="rg rw rw{k}"><div class="rg rws">{"".join(parts)}</div></div>')
        css.append(f'.rw{k}{{transform:translate3d({f(s * WX)}px,{f(AXY)}px,{f(z)}px)}}')
    # the turret: a ring on the deck, the mast, the head (pitched about its centre, HY above the body's) with its eyes
    # and the gun on its right
    ring = F.face(17, 17, f'translate3d(0,{f(CT - 0.2)}px,0) rotateX(90deg)', f'background:{ring_img()} center/100% 100%;border-radius:50%')
    HX, HH, HD = 10, 8.5, 7.5       # the head's half width, height, depth
    mast = F.box(-2.8, -HY + HH, -2.8, 2.8, CT - 0.2, 2.8, PANEL, skip='ud',
                 looks={s: f'background:linear-gradient(180deg,{rgb(PANEL, SHADE[s])} 0 70%,{rgb(GOLD, SHADE[s])} 70% 78%,{rgb(PANEL, SHADE[s] * 0.9)} 78%)' for s in 'fblr'})
    head = F.box(-HX, -HH, -HD, HX, HH, HD, WHITE, looks={'f': f'background:{face_img()} center/100% 100%'})
    eyes = ''.join(F.face(7.2, 7.2, f'translate3d({f(s * 4.6)}px,-1.8px,{f(-HD - 0.2)}px) rotateY(180deg)', f'background:{eye_img()} center/100% 100%;border-radius:50%', 'rey')
                   for s in (-1, 1))
    antenna = F.box(-0.5, -HH - 8, -0.5, 0.5, -HH, 0.5, DARK, skip='ud') + F.face(2.8, 2.8, f'translate3d(0,{f(-HH - 8.6)}px,0) rotateY(180deg)',
                                                                              'background:radial-gradient(closest-side,#fff,var(--gc) 60%,transparent);border-radius:50%', 'rant')
    gx0, gx1, gy0, gy1, gz0, gz1 = HX, HX + 5, -1, 5, -18, 3
    gun = F.box(gx0, gy0, gz0, gx1, gy1, gz1, GUN,
                looks={'r': f'background:linear-gradient(180deg,transparent 30%,var(--gc) 30% 46%,transparent 46%),{rgb(GUN, SHADE["r"])}',
                       'u': f'background:linear-gradient(90deg,{rgb(GUN, 1.25)},{rgb(GUN, 0.9)})'})
    muzzle = F.face(5.4, 5.4, f'translate3d({f((gx0 + gx1) / 2)}px,{f((gy0 + gy1) / 2)}px,{f(gz0 - 0.1)}px) rotateY(180deg)',
                    'background:radial-gradient(closest-side,#fff,var(--gc) 45%,color-mix(in oklab,var(--gc),#000 60%) 80%,#111);border-radius:50%')
    # (the static faces sit in a group of their own beside the child that inherits explicitly: Blink recalculates all
    # of an element's children when its values change if any one of them inherits explicitly)
    html = ('<div class="rg rov"><div class="rg rch"><div class="rg">' + chassis + rtg + rockers + ''.join(wheels) + ring + '</div>'
            '<div class="rg rtu"><div class="rg">' + mast + f'</div><div class="rg rhd">{head}{eyes}{antenna}{gun}{muzzle}</div></div></div></div>')
    css.append(f'.rhd{{transform:translate3d(0,{f(-HY)}px,0) rotateX(calc(var(--cpt) * -1rad))}}')
    return html, ''.join(F.css) + ''.join(css)


def render_css(RIDX, REGS, fmt):
    """the rules that place and drive the rover; RIDX/REGS: the engine's registers (the rover animates its own from their
    timelines)"""
    ri = {n: RIDX[n] for n in ('YT', 'YP', 'PT', 'VX0', 'VZ0')}
    css = []
    for n, p in (('VX0', 'rvx'), ('VZ0', 'rvz')):
        css.append(f"@property --{p}{{syntax:'<number>';inherits:false;initial-value:0}}")
        css.append(f'@keyframes rv{ri[n]}{{from{{--{p}:{fmt(REGS[ri[n]][2])}}}to{{--{p}:{fmt(REGS[ri[n]][3])}}}}}')
    for p in ('rhc', 'rhs'):
        css.append(f"@property --{p}{{syntax:'<number>';inherits:false;initial-value:0}}")
    for k in range(6):
        css.append(f"@property --rw{k}{{syntax:'<integer>';inherits:true;initial-value:0}}")
    anims = [f'c{ri["YT"]}', f'c{ri["YP"]}', f'c{ri["PT"]}', f'rv{ri["VX0"]}', f'rv{ri["VZ0"]}']
    tls = [f'--t{ri[n]}' for n in ('YT', 'YP', 'PT', 'VX0', 'VZ0')]
    n = len(anims)
    css.append('.rg,.rf{position:absolute;left:0;top:0;display:block}.rg{transform-style:preserve-3d}.rf{backface-visibility:hidden}'
               '.rk{backface-visibility:visible}')
    css.append(f'.rov{{animation-name:{",".join(anims)};animation-timeline:{",".join(tls)};'
               f'animation-duration:{",".join(["auto"] * n)};animation-timing-function:{",".join(["linear"] * n)};animation-fill-mode:{",".join(["both"] * n)};'
               '--gc:var(--tg)}')
    css.append('@container style(--wpr: 1){.rov{--gc:var(--ta)}}@container style(--wpr: 2){.rov{--gc:var(--tb)}}')
    # the chassis: heading h = YP + the player's own turn YT eased (the transition of its cos and sin): a portal's
    # turn (YP, set at the crossing) turns the chassis at once with the view, or it would spin round after each
    # crossing. The camera's rotateY(t) looks along (sin t, -cos t), so the chassis's frame is forward (sin h, -cos h),
    # right (cos h, sin h). The wheels' rim speeds: the velocity along forward (vf) and right (vs), and the turn still to
    # make (om, + to the right: the left wheels forward)
    for p_ in ('rhh', 'rvf', 'rvs', 'rom'):
        css.append(f"@property --{p_}{{syntax:'<number>';inherits:false;initial-value:0}}")
    sh, ch = 'sin(calc(var(--rhh) * 1rad))', 'cos(calc(var(--rhh) * 1rad))'
    vf = f'(var(--rvx) * {sh} - var(--rvz) * {ch})'
    vs = f'(var(--rvx) * {ch} + var(--rvz) * {sh})'
    ln = 'max(0.001, hypot(var(--rhc), var(--rhs)))'
    om = f'({TURNK} * (sin(calc(var(--yo) * 1rad)) * var(--rhc) - cos(calc(var(--yo) * 1rad)) * var(--rhs)) / {ln})'
    # wheel k: (side s, z): FL FR ML MR RL RR; mecanum corners take the strafe (FL, RR +; FR, RL -), all the turn
    spd = []
    for k, (s, z) in enumerate((s, z) for z in WZ for s in (-1, 1)):
        st = 0 if z == 0 else (1 if (s < 0) == (z < 0) else -1)
        spd.append(f'var(--rvf){" + var(--rvs)" if st > 0 else " - var(--rvs)" if st < 0 else ""} {"+" if s < 0 else "-"} var(--rom)')
    css.append(f'.rch{{--yo:inherit;--yp:inherit;--cpt:inherit;--rvx:inherit;--rvz:inherit;'
               f'--rhc:cos(calc(var(--yo) * 1rad));--rhs:sin(calc(var(--yo) * 1rad));transition:--rhc {EASE}s ease-out,--rhs {EASE}s ease-out;'
               '--rhh:calc(atan2(var(--rhs), var(--rhc)) / 1rad + var(--yp));'
               f'--rvf:calc({vf});--rvs:calc({vs});--rom:calc({om});'
               + ''.join(f'--rw{k}:calc(round(sign({e}) * sign(max(0, abs({e}) - {VTH}))));' for k, e in enumerate(spd)) +
               'transform:rotateY(calc(var(--rhh) * -1rad))}')
    # the turret turns to the view's yaw on the chassis: t - h (YP cancels)
    css.append('.rtu{--yo:inherit;--cpt:inherit;--rhc:inherit;--rhs:inherit;'
               'transform:rotateY(calc(atan2(var(--rhs), var(--rhc)) - var(--yo) * 1rad))}'
               '.rhd{--cpt:inherit}')
    # the wheels spin on the compositor: a turn per SPIN, paused when still, reversed when rolling back
    css.append(f'@keyframes rspin{{from{{transform:rotateX(0deg)}}to{{transform:rotateX(360deg)}}}}'
               f'.rws{{will-change:transform;animation:rspin {SPIN}s linear infinite}}')
    css.append(''.join(f'.rw{k}>.rws{{animation-play-state:if(style(--rw{k}: 0): paused; else: running);'
                       f'animation-direction:if(style(--rw{k}: -1): reverse; else: normal)}}' for k in range(6)))
    # the eyes blink now and then (scaleY on the compositor), the antenna's light pulses
    css.append('@keyframes rblink{0%,94%,100%{scale:1 1}97%{scale:1 .1}}.rey{animation:rblink 4.3s infinite}'
               '@keyframes rpulse{from{opacity:.35}to{opacity:1}}.rant{animation:rpulse .9s ease-in-out infinite alternate}')
    # the lighter copies (a window within a window): no treads, eyes, antenna light or RTG, wheels still
    # and only the yaw animated: no velocity (still wheels), no pitch, the chassis turned with the view (no easing), so
    # that they restyle only while the view turns
    css.append('.lo .rtr,.lo .rey,.lo .rant,.lo .rtg{display:none}.lo .rws{animation:none}'
               f'.lo .rov{{animation-name:{anims[0]},{anims[1]};animation-timeline:{tls[0]},{tls[1]};animation-duration:auto,auto;'
               'animation-timing-function:linear,linear;animation-fill-mode:both,both}'
               '.lo .rch{transition:none}')
    return ''.join(css)
