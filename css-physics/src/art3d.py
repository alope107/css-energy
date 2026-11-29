#!/usr/bin/env python3
"""Art styles: other looks for the same scene, picked at runtime with the "style" radios (no script).

build3d.py puts inputs() (the radios) first in #app, labels() in the controls row, svg() (the styles' SVG filters)
at the end of the body and css(lams) in the page's stylesheet; lams[fi] is box face fi's lighting term from gen3d.py
(a calc() of the body's rotation matrix, -1 to 1). "original" is the default and has no rules: its look is ui3d.css's
and gen3d.py's.

Cost: the original page must cost what it did without the styles (BENCHMARKS.md "Art styles"). Two rules keep it so.
- Static rules (page, arena, tray, discs, rings) are scoped to #app:has(> #a-NAME:checked): the radios are #app's
  children, and `>` keeps the :has() to them. Without it, :has() searches #app's whole subtree (the engine and 5,000
  pointer cells), once per style pass for each style, as soon as anything restyled that pass tries one of its rules:
  +13-18% per pass at 16 bodies.
- What moving bodies restyle every frame (.bx, the faces .f0-.f5, .sp, .sh, .bw) is styled inside
  @container art-NAME { ... }, a name the style's static rule puts on .cam; for the styles not picked, each such rule
  costs one failed container lookup. Each style has one rule per such element: `k` and `vars` (on .bx, per face),
  `face` (one rule per face index), `sp`, `sh` and `frame`. Their declarations use var(), so they're parsed again on
  every restyle: keep long literals (data: URIs) out of them; textures go on static elements (.arena::after
  overlays), effects in SVG filters on .view or .arena, which the compositor runs. Anything animated animates
  transform, rotate or filter, which the compositor runs without a style pass.

In `css`, a selector that starts with & is the root itself, one that starts with body is under the root, and any
other is under #app. In `k` and `vars`, {lam} is the face's lighting term and {l} = max(0, lam); `k` gives the face
colour --k<fi> (declared on .bx, inherited by the face), `vars` more per-face values (--<name><fi>, unregistered,
so faces inherit them). In `face`, {k}, {<var name>} and {fi} are the face's. `webkit`: flat rules scoped as `css`
and applied in WebKit only (for what Safari draws differently: pencil's filter).

Studio and neon use fx3d.py's SVG filters, and these keys:
- `lights`: {name: world vector}. Each light's components in the body's frame are computed once per body on .bx
  (--B<name><j>); in `k`, `vars` and `face` templates {name} is the face's lighting term for it, {name_l} that
  clamped at 0, {name_rgb} the light in the face's own frame as a colour (for fx3d.deferred).
- `half`: the light whose half vector with the camera {h_rgb} gives (registered on .cam from --yaw, as --h<style>x/y/z).
- `shadow`: fx3d.shadow_css's arguments: shows the bodies' projected shadows along that light.
- `svg` and `css` may be functions of the engine's constants (the floor's spotlight is placed in the tray's px).
"""
import os
import re
import urllib.parse

import fx3d


def step(x, e, w=40):
    """0 below e, 1 above it, a ramp 1/w wide: a hard band edge without round() (about 5 µs)."""
    return f'clamp(0, ({x} - {e}) * {w}, 1)'


def svg_uri(svg):
    return 'url("data:image/svg+xml,' + urllib.parse.quote(' '.join(svg.split()), safe="=/:;,'()") + '")'


def noise(base, matrix, size=240, kind='fractalNoise', octaves=3, seed=1):
    """A tile of SVG turbulence as a CSS image: colour matrix `matrix` (20 numbers) applied to the noise."""
    return svg_uri(f"""<svg xmlns='http://www.w3.org/2000/svg' width='{size}' height='{size}'>
      <filter id='n' x='0' y='0' width='100%' height='100%'><feTurbulence type='{kind}' baseFrequency='{base}'
      numOctaves='{octaves}' seed='{seed}' stitchTiles='stitch'/><feColorMatrix values='{matrix}'/></filter>
      <rect width='100%' height='100%' filter='url(#n)'/></svg>""")


GRAIN = noise('.9', '0 0 0 0 .16  0 0 0 0 .15  0 0 0 0 .13  -1 0 0 0 .52', octaves=3, seed=4)
FIBRE = noise('.07', '0 0 0 0 .45  0 0 0 0 .35  0 0 0 0 .22  0 0 -.45 0 .26', size=300, octaves=4, seed=11)


def overlay(img, blend, size='240px', extra=''):
    return (f'.arena{{isolation:isolate}}'
            f'.arena::after{{content:"";position:absolute;inset:0;pointer-events:none;z-index:1;'
            f'background:{img} 0 0/{size};mix-blend-mode:{blend};{extra}}}')


def ui(bg, panel, ink, dim, line, acc, on_acc, scheme, font=None):
    """The page around the arena: ui3d.css's colour variables and the font."""
    s = (f'&{{--bg:{bg};--panel:{panel};--ink:{ink};--dim:{dim};--line:{line};--acc:{acc};--on-acc:{on_acc};'
         f'color-scheme:{scheme}}}')
    return s + (f'body{{font-family:{font}}}' if font else '')


STYLES = {}


def style(name, **kw):
    STYLES[name] = kw


# ---- pencil: graphite hatching on paper, denser and crossed as a face turns from the light; wobbly lines ---------
GRAPH = 'rgb(38 38 44'
style('pencil',
      k='color-mix(in oklab,var(--cs) 20%,#f6f3ec)',
      vars=dict(a=f'clamp(0, (0.92 - {{lam}}) * 0.85, 0.8)', x=f'clamp(0, (0.3 - {{lam}}) * 1.3, 0.75)'),
      face=f'background:repeating-linear-gradient(-45deg,{GRAPH}/{{x}}) 0 .8px,transparent .8px 4.2px),'
           f'repeating-linear-gradient(45deg,{GRAPH}/{{a}}) 0 .9px,transparent .9px 3.6px),{{k}};'
           f'box-shadow:inset 0 0 0 1.4px rgb(30 30 34/.85)',
      sp='color:color-mix(in oklab,rgb(35 35 40/.6),var(--acc) calc(var(--sel) * 100%))',
      sh=f'background:repeating-linear-gradient(45deg,{GRAPH}/.6) 0 1px,transparent 1px 3.4px);'
         '-webkit-mask:radial-gradient(closest-side,#000 35%,transparent);mask:radial-gradient(closest-side,#000 35%,transparent)',
      css=ui('#f3f0e8', '#fbf9f4', '#2d2d30', '#6d6a66', '#b9b4aa', '#2d2d30', '#f3f0e8', 'light') + f"""
header h1{{font-family:'Bradley Hand','Segoe Print','Chalkboard SE','Comic Sans MS',cursive}}
.arena{{border:1.5px solid #3a3a3d;border-radius:3px;background:#f6f3ec}}
{overlay(GRAIN, 'multiply')}
.view{{filter:url(#art-pencil)}}
.floor{{background:linear-gradient({GRAPH}/.16) 1px,transparent 1px) 0 0/40px 40px,
  linear-gradient(90deg,{GRAPH}/.16) 1px,transparent 1px) 0 0/40px 40px;border:1.5px solid {GRAPH}/.8)}}
.ceil{{border:1px dashed {GRAPH}/.35)}}
.post{{background:{GRAPH}/.45)}}
.rail{{background:repeating-linear-gradient(45deg,{GRAPH}/.16) 0 .8px,transparent .8px 5px);border-top:1.5px solid {GRAPH}/.7)}}
.disc{{border:1.4px solid rgb(30 30 34/.85);
  background:radial-gradient(circle at 36% 30%,transparent 0 20%,{GRAPH}/.22) 62%,{GRAPH}/.5)),color-mix(in oklab,var(--c) 20%,#f6f3ec)}}
.disc::before,.disc::after{{content:"";position:absolute;inset:0;border-radius:50%}}
.disc::before{{background:repeating-linear-gradient(45deg,{GRAPH}/.75) 0 .9px,transparent .9px 3.6px);
  -webkit-mask:radial-gradient(circle at 34% 28%,transparent 36%,#000 82%);mask:radial-gradient(circle at 34% 28%,transparent 36%,#000 82%)}}
.disc::after{{background:repeating-linear-gradient(-45deg,{GRAPH}/.65) 0 .8px,transparent .8px 4.2px);
  -webkit-mask:radial-gradient(circle at 30% 24%,transparent 62%,#000 96%);mask:radial-gradient(circle at 30% 24%,transparent 62%,#000 96%)}}
.sp .eq{{border-width:1.2px}}""",
      # (WebKit draws the scene's planes on their own compositing layers, which a filter on .view never reaches: there
      # the scenery wobbles plane by plane. Not the bodies: a moving face repaints, and its filter with it, every frame:
      # 62 -> 30 fps at 16 bodies in Safari 26.6; the scenery is painted once, 62 fps)
      webkit=".view{filter:none}.floor,.ceil,.post,.rail{filter:url(#art-pencil)}",
      svg="""<filter id="art-pencil" x="-3%" y="-3%" width="106%" height="106%" color-interpolation-filters="sRGB">
  <feTurbulence type="fractalNoise" baseFrequency="0.04" numOctaves="2" seed="7"/>
  <feDisplacementMap in="SourceGraphic" scale="3.5" xChannelSelector="R" yChannelSelector="G"/></filter>""")

# ---- paper: a paper-cut diorama. Folded card bodies in pastel bands, layered paper-cut spheres, and scenery that
# stands in the scene, so it turns with the camera: a ground sheet and, on each side, three layers of cut-outs
# (hills, farther hills, clouds and the sun) facing the tray, culled when they face away ----------------------------
def _cut(shape, at, col, dx=.4, dy=4):
    """A cut-out shape and its hard shadow (a darker copy, a little right and down)."""
    x, y = (float(v[:-1]) for v in at.split())
    return (f'radial-gradient({shape} at {x}% {y}%,{col} 98%,transparent),'
            f'radial-gradient({shape} at {x + dx}% {y + dy}%,rgb(70 50 30/.22) 96%,transparent)')


# Distances from the tray's centre (the tray is 560 x 360) and heights put the layers' tops at about 120, 205 and 280
# units above the view's centre at the default camera (clouds lower, 220-250), which looks 28 degrees down: the sky shows above them.
D, D2, D3 = 380, 540, 760      # near hills, far hills, clouds and sun
_tree = lambda x, h: (f'radial-gradient(circle 8px at {x}% {100 - h}%,#5e9e5e 96%,transparent),'
                      f'linear-gradient(#8a6a4a 0 0) {x}% 100%/3px {h}% no-repeat')
HILLS = ','.join([_tree(x, h) for x, h in ((14, 62), (47, 70), (66, 55), (84, 66))]
                 + [_cut(f'ellipse {rx}% {ry}%', f'{x}% 100%', c, dy=6) for x, rx, ry, c in (
                     (5, 10, 70, '#7bb07a'), (22, 9, 95, '#86b884'), (38, 12, 60, '#7bb07a'), (57, 8, 85, '#86b884'),
                     (74, 11, 70, '#7bb07a'), (93, 9, 100, '#86b884'))])
FAR_HILLS = ','.join(_cut(f'ellipse {rx}% {ry}%', f'{x}% 100%', c, dy=4) for x, rx, ry, c in (
    (8, 14, 70, '#b9d6aa'), (30, 16, 100, '#c6dcb8'), (52, 12, 65, '#b9d6aa'), (72, 15, 90, '#c6dcb8'), (93, 12, 75, '#b9d6aa')))
CLOUDS = ','.join(_cut(f'ellipse {rx}% {ry}%', at, '#fffaf0', dy=8) for rx, ry, at in (
    (3.4, 30, '14% 55%'), (2.4, 24, '17% 38%'), (4, 32, '47% 45%'), (3, 28, '78% 55%'), (2, 20, '80.5% 40%')))
SUN = _cut('circle 22px', '62% 45%', '#f6c453', dy=8)
style('paper',
      k=f'color-mix(in oklab,color-mix(in oklab,var(--cs),#fff8ec 15%) calc((0.66 + 0.17 * {step("{lam}", 0)} + 0.17 * {step("{lam}", 0.55)}) * 100%),#4a3a2a)',
      face='background:linear-gradient(160deg,rgb(255 255 255/.18),transparent 45%),{k};'
           'box-shadow:inset 0 0 0 1px rgb(255 255 255/.6),inset 0 0 6px rgb(90 60 30/.12)',
      sp='color:color-mix(in oklab,rgb(255 255 255/.65),var(--acc) calc(var(--sel) * 100%))',
      sh='background:radial-gradient(closest-side,rgb(70 50 30/.45),rgb(70 50 30/0))',
      css=ui('#ece2cf', '#f8f2e6', '#3e3326', '#8a7a64', '#d3c4a8', '#e76f51', '#fff', 'light',
             "'Gill Sans','Gill Sans MT','Trebuchet MS',sans-serif") + f"""
.arena{{border:0;border-radius:3px;box-shadow:0 2px 6px rgb(60 40 20/.25);background:linear-gradient(#b5dbe8,#e6f0e6 70%)}}
{overlay(GRAIN + ',' + FIBRE, 'multiply', '240px,300px')}
.view{{filter:drop-shadow(4px 7px 5px rgb(70 50 30/.4))}}
.cam>.deco{{display:block}}
.deco>i,.deco>i::before,.deco>i::after{{backface-visibility:hidden}}
.deco>i::before,.deco>i::after{{content:"";position:absolute}}
.deco>i:first-child{{width:1200px;height:1200px;margin:-600px 0 0 -600px;border-radius:50%;transform:translateY(2px) rotateX(90deg);
  background:radial-gradient(closest-side,#dbe9b8,#c9dfa6)}}
.deco>i:not(:first-child){{width:{2 * D}px;height:50px;margin:-50px 0 0 {-D}px;transform-origin:50% 100%;background:{HILLS}}}
.deco>i:nth-child(2){{transform:translateZ({-D}px)}}
.deco>i:nth-child(3){{transform:rotateY(90deg) translateZ({-D}px)}}
.deco>i:nth-child(4){{transform:rotateY(180deg) translateZ({-D}px)}}
.deco>i:nth-child(5){{transform:rotateY(-90deg) translateZ({-D}px)}}
.deco>i:not(:first-child)::before{{left:{D - D2}px;right:{D - D2}px;top:-30px;bottom:0;transform:translateZ({D - D2}px);background:{FAR_HILLS}}}
.deco>i:not(:first-child)::after{{left:{D - D3}px;right:{D - D3}px;top:-25px;bottom:22px;transform:translateZ({D - D3}px);background:{CLOUDS}}}
.deco>i:nth-child(2)::after{{background:{SUN},{CLOUDS}}}
.floor{{border:0;background:linear-gradient(#f4ecdc 0 0) center/94% 92% no-repeat,#c9ad82}}
.ceil,.post{{display:none}}
.rail{{height:16px;margin-top:-3px;background:#e59a74;border-top:2px solid #f6c9ad}}
.disc{{background:radial-gradient(circle at 42% 40%,color-mix(in oklab,var(--c),#fff 50%) 0 26%,rgb(70 50 30/.3) 26.5% 28.5%,
  color-mix(in oklab,var(--c),#fff 28%) 29% 46%,rgb(70 50 30/.3) 46.5% 48.5%,var(--c) 49% 65%,rgb(70 50 30/.3) 65.5% 67.5%,
  color-mix(in oklab,var(--c) 78%,#5a4a3a) 68%)}}""")

# ---- studio: a product shot. Per-pixel lighting in SVG filters on every face and sphere (fx3d.deferred): a warm key
# light and a cool fill, rounded edges from a normal map, a Blinn-like highlight that moves with the camera; the
# bodies' real silhouettes as soft shadows along the key light; the floor lit per pixel by a spotlight -----------------
SKEY, SFILL = fx3d.norm((-0.6, -0.78, 0.42)), fx3d.norm((0.75, -0.25, -0.55))
SKEY_COL, SFILL_COL = (1.0, .93, .82), (.24, .31, .46)
BEVEL = fx3d.bevel_normals(5, .72)
_D, _DH = fx3d.DISC, fx3d.DISC / 2


def _disc(extra):
    """A sphere's disc at a fixed DISC px, scaled to its radius: one filter fits every sphere (filters are in px)."""
    return (f'.disc{{width:{_D}px;height:{_D}px;margin:-{_DH:g}px 0 0 -{_DH:g}px;'
            f'transform:rotateY(calc(var(--yaw) * -1rad)) rotateX({-fx3d.TILT:g}deg) translateZ(calc(var(--r) * 0.25 * 1px)) '
            f'scale(calc(var(--r) / {_DH:g}));{extra}}}')


style('studio',
      lights=dict(key=SKEY, fill=SFILL), half='key',
      k='var(--cs)',
      # (lower-case names: gen3d.py's minified engine names start with an upper-case letter)
      vars=dict(a='var(--cs)', l='{key_rgb}', f='{fill_rgb}', h='{h_rgb}'),
      face='background:' + fx3d.deferred_bg('{a}', '{l}', '{f}', '{h}', fx3d.FACE_BLOCKS) + ';filter:url(#art-studio-face);box-shadow:none',
      sp='color:color-mix(in oklab,rgb(255 255 255/.28),var(--acc) calc(var(--sel) * 100%))',
      sh='background:radial-gradient(closest-side,rgb(40 32 24/.7),rgb(40 32 24/0))',
      shadow=dict(L=SKEY, ink='rgb(46 38 30)', opacity=.62, blur=1, spread=.04),
      svg=lambda C: (fx3d.deferred('art-studio-face', BEVEL, fx3d.FACE_BLOCKS, fx3d.FACE_HALF, SKEY_COL, SFILL_COL, .1, .55, .17)
                     + fx3d.deferred('art-studio-ball', fx3d.SPHERE_NORMALS, fx3d.DISC_BLOCKS, fx3d.DISC_HALF, SKEY_COL, SFILL_COL, .1, .75, .13)
                     + fx3d.spot_floor_filter('art-studio-floor', 2 * C['WX'], 2 * C['WZ'], SKEY, dist=620, cone=62, falloff=9, amb=.42, bump=.12, gloss=.35)),
      css=ui('#ecebe8', '#f7f6f4', '#2a2723', '#77716a', '#cfcac2', '#e0603a', '#fff', 'light',
             "'Avenir Next','Helvetica Neue',Helvetica,Arial,sans-serif") + f"""
header h1{{font-weight:600;letter-spacing:-.03em}}
.arena{{border:0;border-radius:10px;box-shadow:0 1px 3px rgb(0 0 0/.15);
  background:radial-gradient(ellipse 85% 75% at 45% 28%,#fbfaf8,#dedad3 55%,#b7b0a6)}}
.floor{{border:0;background:#d9d3c9;filter:url(#art-studio-floor)}}
.ceil,.post{{display:none}}
.rail{{height:20px;margin-top:-6px;background:linear-gradient(rgb(255 255 255/.55),rgb(255 255 255/.12));border-top:1.5px solid rgb(255 255 255/.9)}}
{_disc('background:' + fx3d.deferred_bg('var(--c)', fx3d.rgb(fx3d.view_vec(SKEY)), fx3d.rgb(fx3d.view_vec(SFILL)), fx3d.rgb(fx3d.view_half(SKEY)), fx3d.DISC_BLOCKS) + ';filter:url(#art-studio-ball)')}
.sp .eq{{border-width:1.2px}}""")

# ---- neon: emissive edges and glowing orbs in the dark. One filter on .view (fx3d.neon_filter) blooms the bright
# pixels, throws their light onto the floor and the bodies around them, and smears it down as reflections on the wet
# floor: lighting that follows every body, computed from the picture -----------------------------------------------------
style('neon',
      k='color-mix(in oklab,var(--cs) calc((0.1 + 0.2 * {l}) * 100%),#07070d)',
      vars=dict(e='color-mix(in oklab,var(--cs),#fff 30%)'),
      face='background:{k};box-shadow:inset 0 0 0 2px {e},inset 0 0 9px color-mix(in oklab,{e} 55%,transparent)',
      sp='color:color-mix(in oklab,transparent,var(--acc) calc(var(--sel) * 100%))',
      sh='background:radial-gradient(closest-side,rgb(0 0 0/.55),rgb(0 0 0/0))',
      svg=fx3d.neon_filter('art-neon'),
      css=ui('#07070d', '#0f0f19', '#e9e6ff', '#8a87a8', '#262540', '#ff3df2', '#07070d', 'dark') + """
header h1{color:#fff;text-shadow:0 0 6px #ff3df2,0 0 18px #ff3df2}
header h1 span{color:#36f9ff;text-shadow:0 0 6px #36f9ff,0 0 18px #36f9ff}
.arena{border:1px solid #262540;background:radial-gradient(ellipse 90% 70% at 50% 40%,#0d0d1a,#040408)}
.view{filter:url(#art-neon)}
.floor{border:2px solid #ff3df2;
  background:linear-gradient(rgb(110 120 255/.16) 1px,transparent 1px) 0 0/40px 40px,
    linear-gradient(90deg,rgb(110 120 255/.16) 1px,transparent 1px) 0 0/40px 40px,radial-gradient(ellipse,#30323f,#1b1c25)}
.ceil{border:1px solid rgb(255 61 242/.3)}
.post{width:2px;margin-left:-1px;background:rgb(255 61 242/.45)}
.rail{background:linear-gradient(rgb(54 249 255/.1),transparent);border-top:2.5px solid #36f9ff}
.disc{background:radial-gradient(circle,color-mix(in oklab,var(--c),#fff 70%) 0 6%,color-mix(in oklab,var(--c),#fff 25%) 22%,var(--c) 48%,color-mix(in oklab,var(--c) 50%,#000) 100%)}""")


# ---- textured styles (CC0 textures: textures/SOURCES.md; the files inlined are textures/derived/, from derive.js) ----
TEX = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'textures', 'derived')
_tex_cache = {}


def tex(name):
    """A derived texture as a data: URI."""
    if name not in _tex_cache:
        _tex_cache[name] = fx3d.jpg_uri(os.path.join(TEX, f'{name}.jpg'))
    return _tex_cache[name]


# ---- materials: real materials under studio's lights, lit per face in CSS (a per-pixel filter with the textures'
# normal maps cost twice as much: BENCHMARKS.md). Each box gets one of five, by its place in the scene
# (.bw:nth-child): oak veneer, chipped red paint over steel, leather, corrugated cardboard, diamond tread plate; the
# colour map, tinted by the body's colour, times the key and fill lights' colours on that face, and a sheen as the face
# turns to the half vector. Studio's projected shadows; the parquet floor's spotlight is baked into two small images
# (fx3d.spot_floor_maps) ---------------------------------------------------------------------------------------------------
MATERIALS = [  # name, texture, tile px, tint (the body's colour), gain, sheen
    ('oak', 'oak', 120, .3, 1.05, .35),
    ('paint', 'paint', 110, .35, 1, .45),
    ('leather', 'leather', 170, .9, 1.5, .25),
    ('cardboard', 'cardboard', 120, .15, 1, .1),
    ('plate', 'plate', 90, .2, 2, .7),
]
# the balls: their surface as facets (fx3d.sphere_facets_css) with one of four textures, tinted by the body's colour
SPHERE_MATERIALS = [('leather', .45), ('felt', .6), ('marble', .2), ('oak', .3)]   # texture, tint
# their shading, over the facets: a highlight towards the key light, a darker rim
SPHERE_SHADE = ('radial-gradient(circle at 37% 31%,rgb(255 252 245/.6),rgb(255 252 245/0) 24%),'
                'radial-gradient(circle at 44% 40%,rgb(0 0 0/0) 34%,rgb(20 14 8/.5) 70%,rgb(20 14 8/.78) 100%)')
_st = STYLES['studio']
_MAMB = .14


def _mlight(c):
    """Channel c of the light on a face: ambient + the key's and the fill's colours by their terms, times --gn."""
    return f'calc(var(--gn) * ({_MAMB} + {SKEY_COL[c]} * {{key_l}} + {SFILL_COL[c]} * {{fill_l}}))'


def _materials_css(C):
    diff, spec = fx3d.spot_floor_maps(2 * C['WX'], 2 * C['WZ'], SKEY, dist=620, cone=62, falloff=9, amb=.42, gloss=.3)
    return ui('#e9e5df', '#f6f3ef', '#2a2520', '#7a7066', '#d0c7bb', '#c8553d', '#fff', 'light',
              "'Avenir Next','Helvetica Neue',Helvetica,Arial,sans-serif") + f"""
header h1{{font-weight:600;letter-spacing:-.03em}}
.arena{{border:0;border-radius:10px;box-shadow:0 1px 3px rgb(0 0 0/.15);
  background:radial-gradient(ellipse 85% 75% at 45% 28%,#f8f4ee,#d8cfc2 55%,#a99a86)}}
.floor{{border:0;background:url({spec}) 0 0/100% 100%,url({diff}) 0 0/100% 100%,url({tex('parquet-color')}) 0 0/220px 220px,#8a6a4a;
  background-blend-mode:screen,hard-light,normal}}
.ceil,.post{{display:none}}
.rail{{height:20px;margin-top:-6px;background:linear-gradient(rgb(255 255 255/.5),rgb(255 255 255/.1));border-top:1.5px solid rgb(255 255 255/.85)}}
.disc{{display:none}}
.sp .eq{{border-width:1.2px}}"""


style('materials',
      lights=_st['lights'], half='key',
      # (relative colour: the tinted albedo's channels times the light's; --tn, --gn, --sp come with the material)
      k=('rgb(from color-mix(in srgb,var(--cs) calc(var(--tn) * 100%),#fff) '
         f'calc(r * {_mlight(0)}) calc(g * {_mlight(1)}) calc(b * {_mlight(2)}))'),
      vars=dict(s='calc(var(--sp) * clamp(0, ({h} - 0.94) * 16, 1))'),
      face='background-color:{k};box-shadow:inset 0 0 0 999px rgb(255 248 236/{s}),inset 0 0 5px rgb(30 20 10/.45)',
      # (the textures without var(): parsed once, not on every restyle)
      frame='.bw>.sxw{display:block}.sp .eq{opacity:var(--sel)}'
            '.sx>b{background-color:color-mix(in srgb,var(--c) calc(var(--stn) * 100%),#fff);background-blend-mode:multiply}'
            + ''.join(f'.bw:nth-child({len(SPHERE_MATERIALS)}n+{j}){{--stn:{tint}}}'
                      f'.bw:nth-child({len(SPHERE_MATERIALS)}n+{j}) .sx>b{{background-image:url({tex(t + "-color")})}}'
                      for j, (t, tint) in enumerate(SPHERE_MATERIALS))
            + ''.join(f'.bw:nth-child({len(MATERIALS)}n+{j}){{--tn:{tint};--gn:{gain};--sp:{sheen}}}'
                    f'.bw:nth-child({len(MATERIALS)}n+{j}) .f{{background-image:url({tex(t + "-color")});'
                    f'background-size:{tile}px {tile}px;background-blend-mode:multiply}}'
                    for j, (m, t, tile, tint, gain, sheen) in enumerate(MATERIALS)),
      sp=_st['sp'], sh=_st['sh'], shadow=_st['shadow'], css=_materials_css)

# ---- widgets: real HTML controls on the faces of the first four boxes and two balls (no script), some wired to the
# engine through the inputs its own controls use (--kick, --rst, --gy). widgets_html() puts them into the page, hidden
# (ui3d.css) unless this style is picked. Toggles that act on the whole page are checkboxes among #app's children
# (WIDGET_INPUTS, labelled on the faces), so every :has() of them is anchored; the ones that act on one body are
# tested within its .bw. Faces (FACES in rigid3d.py): 0 front, 1 back, 2 right, 3 left, 4 top, 5 bottom; bodies 0-3
# are 50 x 50 x 50, 50 x 50 x 50, 72 x 36 x 36 and 124 x 18 x 64 at every count -----------------------------------------
WIDGET_INPUTS = ('wg-zg', 'wg-up', 'wg-disco')
_TG = lambda for_, text: f'<label class="wg tg" for="{for_}">{text}</label>'
_CHK = lambda id_, text, checked='': f'<label class="wg tg"><input type="checkbox" id="{id_}"{checked}><span>{text}</span></label>'
WIDGET_FACES = {
    0: [  # the control cube
        '<button type="button" class="wg big" id="wg-shake">SHAKE</button>',
        '<button type="button" class="wg rst" id="wg-reset">reset<br>all</button>',
        _TG('wg-zg', 'zero g'),
        _TG('wg-up', 'gravity &uarr;'),
        _TG('wg-disco', 'disco'),
        '<small>you found the bottom</small>',
    ],
    1: [  # the TV
        '<span class="dvd"><i><b>DVD</b></i></span>',
        '<marquee class="wg" scrollamount="2">BREAKING: box discovers gravity &middot; spheres refuse to comment &middot; </marquee>',
        _CHK('wg-pw', '&#x23FB;', ' checked'),
        '<label class="wg vol"><small>VOL</small><input type="range" value="70" title="volume (does nothing)"></label>',
        '<small>MADE IN CSS &middot; NO USER-SERVICEABLE JS INSIDE</small>',
        '<small>warranty void if dropped</small>',
    ],
    2: [  # the form brick
        '<input class="wg word" id="wg-word" required pattern="[Ff][Ll][Oo][Aa][Tt]" placeholder="magic word" autocomplete="off" '
        'spellcheck="false"><small>(it&rsquo;s &ldquo;float&rdquo;)</small>',
        '<span class="mood">' + ''.join(f'<label class="wg"><input type="radio" name="wg-mood" id="wg-m{k}"{" checked" if k == 1 else ""}>{m}</label>'
                                        for k, m in enumerate(['calm', 'spicy', 'void'], 1)) + '</span>',
        '<progress></progress>',
        '<meter value="0.7"></meter><small>fuel</small>',
        _CHK('wg-bot', 'I&rsquo;m not a robot') + '<small class="ok">&check; verified: you are a box</small>',
        '<details class="wg"><summary>secret</summary>the cube is lying about its bottom</details>',
    ],
    3: [  # the book
        '<b>PHYSICS FOR BOXES</b>',
        '<input class="wg mark" placeholder="bookmark" spellcheck="false">',
        '<small>vol. II &middot; 2nd ed.</small>',
        '<small>ISBN 0-000-CSS</small>',
        '<span class="wg terms" contenteditable="true" spellcheck="false"><b>Terms of Gravity</b> 1. Every body shall fall. '
        '2. Bodies at rest shall sleep, and shall not be woken except by a neighbour, a shake, or a mouse. 3. No body shall '
        'pass through another body, or the floor, or the walls; the ceiling is a suggestion. 4. Spheres roll. Boxes tumble. '
        'This book is a box. 5. These terms are editable. Edits do not change physics.</span>',
        '<textarea class="wg" placeholder="leave a note under the book"></textarea>',
    ],
}
WIDGET_SPHERES = ['<button type="button" class="wg boop">boop</button>', '<input type="checkbox" class="wg" id="wg-8" title="8-ball">']


def widgets_html(html):
    """The widgets, into the engine's HTML: inside each face of bodies 0-3 and the discs of the first two balls."""
    def faces(m):
        fs = WIDGET_FACES.get(int(m.group(2)))
        return m.group(0) if fs is None else m.group(1) + ''.join(f'<i class="f f{k}"><span class="wf">{c}</span></i>' for k, c in enumerate(fs)) + '</div>'
    html, n = re.subn(r'(<div class="bd bx" id="\w*?b(\d+)">)(?:<i class="f f\d"></i>){6}</div>', faces, html)
    assert n >= len(WIDGET_FACES), n
    # (the first balls on the page, whatever their numbers: the extra boxes of bigger counts come before the balls)
    discs = iter(WIDGET_SPHERES)
    html = re.sub(r'<i class="disc"></i>', lambda m: (f'<i class="disc"><span class="wd">{c}</span></i>' if (c := next(discs, None))
                                                      else m.group(0)), html)
    return html


_W = '#app:has(> #a-widgets:checked)'
style('widgets',
      k='color-mix(in oklab,var(--cs) calc((0.42 + 0.58 * {l}) * 100%),#07080a)',   # (the original's lighting, gen3d.py)
      face='background:{k}',
      sp='color:color-mix(in oklab,rgb(255 255 255/.55),var(--acc) calc(var(--sel) * 100%))',
      sh='background:radial-gradient(closest-side,rgb(0 0 0/.75),rgb(0 0 0/0))',
      # (on the moving faces: inside the style's container query, like every per-frame rule)
      frame=r"""
.f>.wf{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:2px;width:100%;height:100%;box-sizing:border-box;
  padding:3px;overflow:hidden;font:7px/1.15 ui-monospace,Menlo,Consolas,monospace;color:#14161a;text-align:center}
.disc>.wd{display:grid;place-items:center;width:100%;height:100%}
.wg{pointer-events:auto}
.arena:has(> .gr:active) .wg{pointer-events:none}
.wf small{font-size:5.5px;opacity:.8}
.wf input,.wf button,.wf textarea{font:inherit;margin:0}
.wf .tg{display:flex;align-items:center;gap:2px;cursor:pointer;background:rgb(255 255 255/.5);border-radius:3px;padding:3px 4px}
.wf .tg input{width:8px;height:8px;margin:0}
.wf .big{width:38px;height:38px;border-radius:50%;border:2px solid #6b0f0f;background:radial-gradient(circle at 40% 35%,#ff6b5b,#c0141c);
  color:#fff;font-weight:700;font-size:7px;cursor:pointer;box-shadow:0 3px 0 #6b0f0f;padding:0}
.wf .big:active{translate:0 2px;box-shadow:0 1px 0 #6b0f0f}
.wf .rst{padding:3px 5px;border-radius:3px;border:1px solid #14161a;background:#fff8;cursor:pointer}
.wf .dvd{display:block;width:44px;height:44px;background:#000;border-radius:3px;overflow:hidden}
.wf .dvd i{display:block;animation:wg-dy 1.7s linear infinite alternate}
.wf .dvd b{display:block;width:18px;font:italic 900 7px/10px sans-serif;text-align:center;animation:wg-dx 2.3s linear infinite alternate,wg-dc 9.2s steps(1) infinite}
.bw:has(#wg-pw:not(:checked)) .dvd>i{visibility:hidden}
.wf marquee{width:100%;color:#f2b134;background:#000;line-height:12px;border-radius:2px}
.wf .vol{display:flex;flex-direction:column;align-items:center;gap:2px}.wf .vol input{width:40px;height:10px;accent-color:#14161a}
.wf .word{width:62px;padding:1px 3px;border:1px solid #14161a;border-radius:2px}
.wf .word:valid{background:#b4ff3c}
.wf .mood{display:flex;gap:3px}
.wf .mood label{display:flex;flex-direction:column;align-items:center;cursor:pointer}
.wf .mood input{width:8px;height:8px;margin:0}
.bw:has(#wg-m2:checked){--c:#ff5a3c}
.bw:has(#wg-m3:checked){--c:#26232e}
.bw:has(#wg-m3:checked) .wf{color:#e8e6e1}
.wf progress{width:30px}
.wf meter{width:30px}
.wf .ok{display:none;opacity:1;color:#0a5d2a}
.wf:has(#wg-bot:checked) .ok{display:block}
.wf details{background:rgb(255 255 255/.5);border-radius:3px;padding:2px 4px;cursor:pointer}
.wf b{font-size:8px}
.wf .mark{width:90px;font-size:6px;padding:0 3px;border:0;border-radius:2px}
.wf .terms{display:block;width:100%;height:100%;overflow:auto;text-align:left;background:#fffaf0;border-radius:2px;padding:3px 4px;
  box-sizing:border-box;font-size:6px;outline:none;scrollbar-width:none}
.wf .terms b{display:block;font-size:7px}
.wf textarea{width:100%;height:100%;resize:none;border:0;border-radius:2px;background:#fffd;padding:3px;box-sizing:border-box}
.wd .boop{font:700 7px ui-monospace,monospace;border:0;background:transparent;color:#fff;cursor:pointer;padding:3px}
.wd .boop::after{content:' \2022\1D17\2022'}
.wd .boop:active::after{content:' >_<'}
.wd input{width:12px;height:12px;margin:0;cursor:pointer}
.bw:has(#wg-8:checked) .disc{background:radial-gradient(circle at 36% 30%,rgb(255 255 255/.5),rgb(255 255 255/0) 30%),
  radial-gradient(circle,#fff 0 6px,transparent 6.5px),#111}
#app:has(> #wg-disco:checked) .bx{animation:wg-disco .48s steps(1) infinite}
#app:has(> #wg-zg:checked) .tg[for=wg-zg],#app:has(> #wg-up:checked) .tg[for=wg-up],#app:has(> #wg-disco:checked) .tg[for=wg-disco]{
  background:#14161a;color:#fff}""",
      # (focusing a control would scroll an overflow:hidden arena to show it)
      css='.arena{overflow:clip}',
      # (on #app, above the style's container: what the widgets set for the engine, only while the style is picked)
      raw=f"""{_W}:has(#wg-shake:active){{--kick:1}}
{_W}:has(#wg-reset:active){{--rst:1}}
{_W}:has(> #wg-zg:checked),{_W}:has(#wg-word:valid){{--gy:0}}
{_W}:has(> #wg-up:checked){{--gy:-1600}}
@keyframes wg-disco{{0%{{--c:#ff3c7d}}25%{{--c:#3cf0ff}}50%{{--c:#b4ff3c}}75%{{--c:#a23cff}}}}
@keyframes wg-dx{{from{{translate:0 0}}to{{translate:26px 0}}}}
@keyframes wg-dy{{from{{translate:0 0}}to{{translate:0 34px}}}}
@keyframes wg-dc{{0%{{color:#ff3c7d}}25%{{color:#3cf0ff}}50%{{color:#b4ff3c}}75%{{color:#f2b134}}}}""")

NAMES = ['original'] + list(STYLES)


def inputs(default='original'):
    """The radios, as #app's first children: every rule tests them with :has(> …), which looks at #app's children only
    (a :has() without the > searches #app's whole subtree, the engine and 5,000 pointer cells, once per style pass)."""
    assert default in NAMES, f'ART={default}: not one of {", ".join(NAMES)}'
    return (''.join(f'<input type="radio" class="art-in" name="a" id="a-{n}"{" checked" if n == default else ""}>' for n in NAMES)
            + ''.join(f'<input type="checkbox" class="art-in" id="{n}">' for n in WIDGET_INPUTS))


def labels():
    return ''.join(f'<label for="a-{n}">{n}</label>' for n in NAMES)


def svg(consts):
    """The styles' SVG filters; consts: the engine's (gen3d.py), for filters drawn in the tray's own units."""
    return ('<svg class="artfx" aria-hidden="true" width="0" height="0">' +
            ''.join(s['svg'](consts) if callable(s['svg']) else s['svg'] for s in STYLES.values() if s.get('svg')) + '</svg>')


def _pre(name):
    return f'#app:has(> #a-{name}:checked)'


def _fx_pre(name, sel):
    """Firefox's copy of a per-frame selector: under the style's :has(), merged into the selector's own #app if it starts
    with one (`#app … #app` would never match)."""
    return _pre(name) + sel[4:] if sel.startswith('#app:') else f'{_pre(name)} {sel}'


def _root(name):
    return f':root:has(> body > #app > #a-{name}:checked)'


def _scope(name, css):
    """Scope flat rules (no nested blocks) to style `name`: `&x` is the root (+ x), `body…` is under the root, anything
    else is under #app."""
    def one(s):
        if s.startswith('&'):
            return _root(name) + s[1:]
        return f'{_root(name)} {s}' if s.split()[0] == 'body' else f'{_pre(name)} {s}'
    out = []
    for m in re.finditer(r'([^{}]+)\{([^{}]*)\}', css):
        sels = ','.join(one(x.strip()) for x in m.group(1).split(','))
        out.append(f'{sels}{{{" ".join(m.group(2).split())}}}')
    return '\n'.join(out)


def css(lams, lbl, faces, consts):
    """The styles' CSS for box faces lit by `lams` (gen3d.py's lighting terms), placed by `faces` (gen3d.py's FACES:
    axis, sign, transform); lbl is csslabel, consts the engine's (for a style whose `css` is a function of them)."""
    axes = [fx3d.face_axes(tf) for k, sg, tf in faces]
    assert all(ax[2][k] == sg for ax, (k, sg, tf) in zip(axes, faces)), "a face's transform doesn't face its normal"
    out = [lbl.section('Art styles', 'other looks, picked with the style radios (#app\'s first children): each rule is '
                                     'scoped to #app:has(> #a-NAME:checked); src/art3d.py'),
           lbl.group('The radios and their labels'),
           '.art-in{position:absolute;opacity:0;pointer-events:none}' +
           ''.join(f'{_pre(n)} label[for=a-{n}]{{background:var(--acc);color:var(--on-acc);border-color:var(--acc)}}'
                   f'#app:has(> #a-{n}:focus-visible) label[for=a-{n}]{{outline:2px solid var(--acc);outline-offset:2px}}'
                   for n in NAMES)]
    out.append(lbl.group('Textured spheres: the sprite, the rotation and the facets (hidden unless a style shows .sxw; fx3d.py)'))
    sx_css, sx_wk = fx3d.sphere_facets_css(SPHERE_SHADE)
    out.append(sx_css + '@supports (-webkit-backdrop-filter: none) and (not (width: inherit(--x))){' + sx_wk + '}')
    out.append(lbl.group('Light vectors in a body\'s frame (on .bx, for the styles\' faces)'))
    out.append(''.join(f"@property --B{ln}{j}{{syntax:'<number>';inherits:false;initial-value:0}}"
                       for ln in sorted({ln for s in STYLES.values() for ln in s.get('lights', {})} | {'h'}) for j in range(3)))
    for name, s in STYLES.items():
        out.append(lbl.group(f'Style: {name}'))
        st = s['css'](consts) if callable(s['css']) else s['css']
        frame_x = ''
        if s.get('shadow'):
            sh_st, frame_x, sh_wk = fx3d.shadow_css(**s['shadow'])
            st += sh_st
        if s.get('half'):
            hv = fx3d.world_half(s['lights'][s['half']])
            out.append(''.join(f"@property --h{name}{c}{{syntax:'<number>';inherits:true;initial-value:0}}" for c in 'xyz'))
            st += '\n.cam{' + ';'.join(f'--h{name}{c}:calc({e})' for c, e in zip('xyz', hv)) + '}'
        out.append(_scope(name, st))
        if s.get('shadow'):
            out.append('@supports (-webkit-backdrop-filter: none) and (not (width: inherit(--x))){' + _scope(name, sh_wk) + '}')
        if s.get('webkit'):
            # (WebKit only: a reference filter there skips composited descendants, and every body and scenery plane is
            # one; ../../bugs/webkit-reference-filter-composited.html)
            out.append('@supports (-webkit-backdrop-filter: none){' + _scope(name, s['webkit']) + '}')
        if s.get('raw'):
            out.append(s['raw'])
        # every frame: one rule on .bx (the faces' colours), one per face, .sp, .sh and `frame`, behind .cam's name
        frame = []
        bvec = dict(s.get('lights', {}))
        if s.get('half'):
            bvec['h'] = tuple(f'var(--h{name}{c})' for c in 'xyz')
        dec = [f'--B{ln}{j}:calc({e})' for ln, v in bvec.items() for j, e in enumerate(fx3d.body_vec(v))]
        for fi, lam in enumerate(lams):
            sub = dict(lam=f'({lam})', l=f'max(0, {lam})')
            # each of the style's lights: {n} its lighting term, {n_l} that clamped, {n_rgb} the light in the face's own
            # frame as a colour (fx3d.rgb), {h_rgb} the half vector of the `half` light and the camera; from the lights
            # in the body's frame, --B<n><j> on .bx (below)
            for ln in bvec:
                names = [f'B{ln}{j}' for j in range(3)]
                t = fx3d.face_vec(axes[fi][2], names)
                sub.update({ln: f'({t})', f'{ln}_l': f'max(0, {t})', f'{ln}_rgb': fx3d.rgb([fx3d.face_vec(a, names) for a in axes[fi]])})
            dec.append(f'--k{fi}:' + s['k'].format(**sub))
            dec += [f'--{v}{fi}:' + t.format(**sub) for v, t in s.get('vars', {}).items()]
        frame.append(f'.bx{{{";".join(dec)}}}')
        for fi in range(len(lams)):
            face = s['face'](fi) if callable(s['face']) else s['face']
            frame.append(f'.bx .f{fi}{{' + face.format(k=f'var(--k{fi})', fi=fi, **{v: f'var(--{v}{fi})' for v in s.get('vars', {})}) + '}')
        frame.append(f'.sp{{{s["sp"]}}}')
        frame.append(f'.sh{{{s["sh"]}}}')
        frame.append(' '.join(s.get('frame', '').split()) + frame_x)
        out.append(f'{_pre(name)} .cam{{container-name:art-{name}}}')
        # (Firefox doesn't match a @container rule again when the container's name changes, so a style picked after
        # load never reached the moving bodies there, and one picked at build time stayed: there the rules' selectors
        # also depend on the radio, which Firefox does re-match. Chrome and WebKit keep the plain rules)
        out.append('@supports not (-moz-appearance: none){' + f'@container art-{name}{{' + ''.join(frame) + '}}')
        out.append('@supports (-moz-appearance: none){' + f'@container art-{name}{{' + re.sub(
            r'(^|\})([^{}@]+)\{', lambda m: m.group(1) + ','.join(_fx_pre(name, x.strip()) for x in m.group(2).split(',')) + '{',
            ''.join(frame)) + '}}')
    return '\n'.join(out)
