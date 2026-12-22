"""The presentation page (SHOW=1, `make out/show.html`): css-physics's demo turning into the game.

It opens as css-physics's page looks: its tray (gen.py SHOW_ROOM: css-physics's size) seen from its camera
(SHOW_CAM), a low rim where the walls will be and the outline of the box the bodies can't leave, no textures, and the
bodies can be clicked and dragged (gen.py --iv). A button (#go, a hidden checkbox before #app, its label inside #app
like the quality picker's) starts the transition, all of it CSS animations from that one change:

  GROW     the tray grows into the level's room (--rx on .eng: the engine's walls and ceiling follow it) while the
           camera pulls back and turns to the overview (timeline.json overview) and its perspective widens to the game's
  CAM      the camera swoops in: an S-shaped orbit while it comes down and closes in, ending at the player's eye
  WALLS    the rim rises into the room's walls, one after another; the outline fades; the ceiling comes down last
  PLATS    the platforms rise out of the floor one after another (--pgo<k> starts each; the engine moves it, in its
           registers PD<k>, a step at a time, and the page draws it from them: what rests on one rides up, what
           straddles an edge is shoved off, every body awake meanwhile)
  WIPE     the textures come in behind a sheet of light that sweeps the room from the back wall to the front:
           each static face's untextured look is an overlay (::after) clipped away where the sheet has passed, with a
           glowing edge; a body takes its textures as the sheet passes its centre
  END      the { Cascade } logo (timeline.json logo.file, inline: its animations start with the card), then the HUD and the gun come in and the controls unlock (--lk)
  SONG     the music (timeline.json song) starts with the click: an <object> on the audio file, display: none until the
           button is checked. An object that isn't rendered doesn't load (HTML: "not being rendered" -> fallback), so
           the click loads it, and Chrome draws an audio file in a frame as a media document, which autoplays (the
           click's user activation counts: the frame is same-origin). The URL's media fragment (#t=lead_in) skips the
           ~0.1 s the browser takes to start it, so the song keeps time with the animations. The times can be the
           song's cues (song.cues: "sax+6"), measured by experiments/song/cues.py (music/README.md)

Everything is timed from the click; the times, the cameras, the sizes and the places are ../timeline.json's
(src/timeline.py reads it; gen.py takes the tray, the start camera and the platforms' rise from it too). The engine sees only --iv (the button), --rx, --lk and --pgo<k>,
on .eng; the camera and the looks are .look's (inherited: during the transition they restyle the scene every frame,
and before and after it they don't change).
"""
import hashlib, html, os, re
import timeline

f = lambda v: f'{v:.6g}'
# the rings on the plain balls, before the wipe: their width in world units, as the borders of two of a box's faces
# (ui.css .f: 2 each) where they meet
BALL_RING = 4


def times(tl):
    """the timeline's times as build() uses them, shifted by start_at (a preview: negative delays start an
    animation partway; what counts from the click, the platforms' starts and the unlock, is cut short, never below 1 ms)"""
    t, sk = tl['times'], tl['start_at']
    sh = lambda span: (span[0] - sk, span[1] - sk)
    return dict(ui=sh(t['button_fade']), grow=sh(t['grow']), cam=sh(t['swoop']), walls=sh(t['walls']), wfo=sh(t['outline_fade']),
                ceil=sh(t['ceiling']), plats=(t['platforms'][0] - sk, t['platforms'][1]), wipe=sh(t['wipe']), card=sh(t['logo']),
                hud=sh(t['hud']), unlock=t['unlock'] - sk)


def logo(path, scope, start, repeat='infinite'):
    """the logo (the SVG at path) for the card, inline, and its CSS: ids, classes and keyframes prefixed (lg…) so nothing clashes
    with the page's, and every animation applied only under `scope` (the card after the click), delayed by `start` s:
    the story starts with the card, and plays `repeat` times (then holds its last frame). The SVG's per-letter inline styles (animation-name, animation-delay) become custom
    properties the scoped rule reads. Before that the SVG draws its resting pose, as where animations don't run."""
    svg = open(path).read()
    st = re.search(r'<style>(.*?)</style>', svg, re.S)
    css, svg = st.group(1).strip(), svg[:st.start()] + svg[st.end():]
    svg = re.sub(r'<\?xml[^>]*>\s*', '', svg)
    svg = re.sub(r'<title>.*?</title>', '', svg, flags=re.S)
    svg = re.sub(r'\s(width|height)="\d+"', '', svg, count=2)     # (sized by the card)
    svg = svg.replace('<svg ', '<svg role="img" aria-label="{ Cascade }" ', 1)
    svg = re.sub(r'\bid="([\w-]+)"', r'id="lg\1"', svg)
    svg = re.sub(r'url\(#([\w-]+)\)', r'url(#lg\1)', svg)
    svg = re.sub(r'class="([\w-]+)"', r'class="lg\1"', svg)
    svg = re.sub(r'style="animation-name:([\w-]+);animation-delay:([\d.]+s)"', r'style="--lgn:lg\1;--lgd:\2"', svg)
    assert 'animation' not in svg, f'{path}: an inline animation the card can\'t scope'
    svg = re.sub(r'>\s+<', '><', svg).strip()
    # its rules: keyframes renamed; each rule's selector scoped to the card (animated) or left as the resting pose
    kfs = re.findall(r'@keyframes [\w-]+\{(?:[^{}]*\{[^}]*\})*[^{}]*\}', css)
    rest = re.sub(r'@keyframes [\w-]+\{(?:[^{}]*\{[^}]*\})*[^{}]*\}', '', css)
    rest = re.sub(r'@media \(prefers-reduced-motion:reduce\)\{.*\}\s*$', '', rest.strip(), flags=re.S).strip()
    out = [re.sub(r'@keyframes ([\w-]+)', r'@keyframes lg\1', k) for k in kfs]
    sh = lambda t: f'calc({f(start)}s + {t})'
    for sel, body in re.findall(r'([^{}]+)\{([^{}]*)\}', rest):
        sel = ' '.join(re.sub(r'^\.([\w-]+)', r'.lg\1', w) for w in sel.strip().split())
        anim = re.search(r'animation:([\w-]+) ([\d.]+s)( [\w-]+)? infinite', body)
        if anim:        # (.pb path{animation:pb 9.0s infinite}: shorthand -> the scoped rule; the rest stays)
            body = body.replace(anim.group(0), '').strip(';')
            out.append(f'{scope} {sel}{{animation:lg{anim.group(1)} {anim.group(2)}{anim.group(3) or ""} {f(start)}s {repeat} both}}')
            if body:
                out.append(f'.card {sel}{{{body}}}')
        elif sel == '.lgl':     # (the letters: their names and delays from the inline custom properties)
            out.append(f'.card .lgl{{{body}}}')
            out.append(f'{scope} .lgl{{animation-name:var(--lgn);animation-delay:{sh("var(--lgd)")};'
                       f'animation-iteration-count:{repeat};animation-fill-mode:both}}')
        else:
            out.append(f'.card {sel}{{{body}}}')
    out.append('@media (prefers-reduced-motion:reduce){.card .lgl,.card .lgpb path,.card .lgpp path,.card .lgflpb,.card .lgflpp{animation:none}'
               '.card .lgl{transform:none}}')
    return ''.join(out), svg


def build(C, plats, drawn, WX, WZ, CEIL, gr, gw):
    """the show's CSS and its markup: dict(css, goset, cam, checkbox, head, files)"""
    tl = timeline.load()
    T = times(tl)
    cam, room, over = C['SHOW_CAM'], C['SHOW_ROOM'], tl['overview']      # (the engine's copy of the start camera and the tray)
    PERSP, EYE = float(C['PERSP']), float(C['EYE'])
    PA, YA, DA, FA = cam['pitch'], cam['yaw'], cam['d'], cam['f']     # (before the button: timeline.json start_camera)
    P0, Y0, D0 = over['pitch'], over['yaw'], over['d']               # (the overview the swoop starts from)
    ax, ay, az = over['at']
    WX0, WZ0, CL0 = room['wx'], room['wz'], room['ceil']
    WALL0 = tl['tray']['rim'] / CEIL        # (the walls' height before they rise, of the room's)
    SWEEP_OVER = tl['wipe_over']
    ease_io = tl['grow_ease']
    # (the part of the growth still to come, and a value that grows with the room from its tray value to v)
    UG = '(1 - var(--rx))'
    grow = lambda v0, v: f'({f(v)} - {f(v - v0)} * {UG})' if v != v0 else f(v)
    RWX, RWZ, RCL = grow(WX0, WX), grow(WZ0, WZ), grow(CL0, CEIL)    # the room's half width, half depth, height now
    total = T['card'][1]
    css = []
    a = css.append

    # ---- properties --------------------------------------------------------------------------------------------
    for n, ini in (('cD', D0), ('cdy', Y0), ('cpk', 0), ('cek', 0), ('sclg', 0), ('wfo', 1), ('sw', -WZ - SWEEP_OVER),
                   ('wh3', WALL0), ('wh4', WALL0), ('wh5', WALL0), ('wh6', WALL0), ('uio', 1)):
        a(f"@property --{n}{{syntax:'<number>';inherits:true;initial-value:{f(ini)}}}")
    for n in ('swa', 'swd'):
        a(f"@property --{n}{{syntax:'<integer>';inherits:true;initial-value:0}}")
    a("@property --tx{syntax:'<integer>';inherits:false;initial-value:0}")
    for n in ('mx', 'my', 'mz', 'myw', 'mpt'):
        a(f"@property --{n}{{syntax:'<number>';inherits:false;initial-value:0}}")

    # ---- the engine's inputs (.eng: gen.py SHOW) -------------------------------------------------------------------
    a('/* --- the engine\'s inputs: the button (--iv), the lock (--lk), each platform\'s start (--pgo<k>) --- */')
    rd0 = dict(enumerate(C['PD0']))     # (each platform's start drop: the engine's registers PD<k> rise from it)
    a('.eng{--iv:1;--lk:1;--rx:0;' + ''.join(f'--pgo{k}:0;' for k in rd0) + '}')
    ps, stag = T['plats']
    g0, g1 = T['grow']
    # (--sdone: 1 once it's all over, from the unlock on: the show's camera and room rules are gated on 0, so the page
    # then runs on gen.py's and ui.css's own, as the game does. --rx: the room grows, the first thing after the click)
    a("@property --sdone{syntax:'<integer>';inherits:true;initial-value:0}")
    n_ = len(rd0)
    pos = lambda v: f(max(0.001, v))       # (a duration counted from the click: start_at may cut it short)
    a(f'#go:checked~#app .eng{{--iv:0;animation-name:{",".join(f"spgo{k}" for k in rd0)},slk,ssdone,sgrow;'
      f'animation-duration:{",".join(f"{pos(ps + k * stag)}s" for k in rd0)},{pos(T["unlock"])}s,{pos(T["unlock"])}s,{f(g1 - g0)}s;'
      f'animation-delay:{"0s," * (n_ + 2)}{f(g0)}s;'
      f'animation-timing-function:{"step-end," * (n_ + 2)}{ease_io};animation-fill-mode:' + 'forwards,' * n_ + 'both,forwards,both}')
    a('@keyframes sgrow{from{--rx:0}to{--rx:1}}')
    a('@keyframes ssdone{0%{--sdone:0}100%{--sdone:1}}')
    for k in rd0:
        a(f'@keyframes spgo{k}{{0%{{--pgo{k}:0}}100%{{--pgo{k}:1}}}}')
    a('@keyframes slk{0%{--lk:1}100%{--lk:0}}')

    # ---- the camera ------------------------------------------------------------------------------------------------
    # .look and .cam as gen.py draws them, with the overview mixed in: the pitch from P0 to the player's (--cpk), the
    # yaw offset from the player's (--cdy), the point looked at from (ax, ay, az) to the eye (--cek), and the camera
    # backed off from it by D (translateZ(F - D) on .look, F the view's perspective). The camera stands at
    # m + D (-cos p sin y, sin p, cos p cos y): the spheres' discs turn to it (--vex…). Before the overview, while the
    # room grows (UG: what's left of it), each of those comes from css-physics's camera's (PA, YA, DA, the point
    # SHOW_CAM['at'], the perspective FA): the same mix, so that at --rx 0 it's that camera exactly
    a('/* --- the camera: css-physics\'s, then the overview, mixed into the first-person camera (--rx, --cD, --cdy, --cpk, --cek) --- */')
    pb = f'({f(P0)} + {f(PA - P0)} * {UG})'
    pm = f'calc({pb} + (var(--cpt) - {pb}) * var(--cpk))'
    dd = f'(var(--cD) + {f(DA - D0)} * {UG})'
    foc = f'({f(PERSP)} + {f(FA - PERSP)} * {UG})'
    mb = [f'({f(v)} + {f(v0 - v)} * {UG})' for v, v0 in zip((ax, ay, az), cam['at'])]
    a('@container style(--sdone: 0){')
    a(f'.view{{perspective:calc({foc} * 1px)}}')
    a(f'.look{{--cD:{f(D0)};--cdy:{f(Y0)};--cpk:0;--cek:0;--mpt:{pm};'
      f'transform:translateZ(calc(({foc} - {dd}) * 1px)) rotateZ(calc(var(--crr) * var(--cpk) * 1rad)) '
      f'rotateX(calc(var(--mpt) * 1rad)) translateZ({f(-PERSP)}px)}}')
    a(f'.cam{{--mx:calc({mb[0]} + (var(--ex) - {mb[0]}) * var(--cek));--my:calc({mb[1]} + (var(--ey) - {mb[1]}) * var(--cek));'
      f'--mz:calc({mb[2]} + (var(--ez) - {mb[2]}) * var(--cek));--myw:calc(var(--vyt) + var(--cdy) + {f(YA - Y0)} * {UG});--mpt:{pm};'
      f'--vex:calc(var(--mx) - {dd} * cos(calc(var(--mpt) * 1rad)) * sin(calc(var(--myw) * 1rad)));'
      f'--vey:calc(var(--my) + {dd} * sin(calc(var(--mpt) * 1rad)));'
      f'--vez:calc(var(--mz) + {dd} * cos(calc(var(--mpt) * 1rad)) * cos(calc(var(--myw) * 1rad)));'
      f'transform:translateZ({f(PERSP)}px) rotateY(calc(var(--myw) * 1rad)) '
      'translate3d(calc(var(--mx) * -1px),calc(var(--my) * -1px),calc(var(--mz) * -1px))}')
    a('}')
    # the swoop: (time fraction, D, yaw offset, pitch mix, eye mix, easing to the next stop)
    c0, c1 = T['cam']
    SW = ([(0.00, D0, Y0, 0.00, 0.00, tl['swoop']['start_ease'])]
          + [(s_['at'], s_['d'], s_['yaw'], s_['pk'], s_['ek'], s_['ease']) for s_ in tl['swoop']['stops']]
          + [(1.00, 0, 0, 1, 1, None)])
    kf = ''.join(f'{f(t * 100)}%{{--cD:{f(d)};--cdy:{f(y)};--cpk:{f(pk)};--cek:{f(ek)}'
                 + (f';animation-timing-function:{e}' if e else '') + '}' for t, d, y, pk, ek, e in SW)
    a(f'@keyframes scam{{{kf}}}')

    # ---- the walls, the ceiling, the outline -------------------------------------------------------------------
    # A wall is lowered by (1 - h) of its height and clipped where it went under the floor: it rises out of it. Before
    # the button it's a tray rim; a lip marks its top. While the room grows (--rx) each wall stands where the engine's
    # is (RWX, RWZ) and is clipped to the room's length now, and so is the floor.
    a('/* --- the room grows (--rx), the walls rise out of the floor (--wh<k>), the ceiling comes down (--sclg), the outline fades (--wfo) --- */')
    px = lambda e: f'calc({e} * 1px)'
    wt = {3: f'translate3d(calc({RWX} * -1px),{f(-CEIL / 2)}px,0) rotateY(90deg)', 4: f'translate3d({px(RWX)},{f(-CEIL / 2)}px,0) rotateY(-90deg)',
          5: f'translate3d(0,{f(-CEIL / 2)}px,calc({RWZ} * -1px))', 6: f'translate3d(0,{f(-CEIL / 2)}px,{px(RWZ)}) rotateY(180deg)'}
    cut = {'x': px(f'{f(WX - WX0)} * {UG}'), 'z': px(f'{f(WZ - WZ0)} * {UG}')}     # (what's not there yet, at each end)
    a('@container style(--sdone: 0){')
    a(f'.cam>.room>.k1{{clip-path:inset({cut["z"]} {cut["x"]})}}')
    for k, tr in wt.items():
        side = cut['z' if k in (3, 4) else 'x']
        a(f'.cam>.room>.k{k}{{transform:translateY(calc((1 - var(--wh{k})) * {f(CEIL)}px)) {tr};'
          f'clip-path:inset(0 {side} calc((1 - var(--wh{k})) * {f(CEIL)}px) {side})}}')
    a(f'.cam>.room>.k2{{opacity:var(--sclg);transform:translateY(calc({f(-CEIL)}px - (1 - var(--sclg)) * {f(tl["ceiling_drop"])}px)) rotateX(-90deg)}}')
    a('}@container style(--sdone: 1){.wf,.scan{display:none}}')
    # the outline of the box the bodies can't leave (css-physics's): the walls' and the ceiling's edges, as big as the
    # room is now. It fades face by face: opacity on .wf, a preserve-3d group, would flatten it (CSS Transforms 2:
    # opacity is a grouping property), and the four faces would stand in the middle of the room while it fades.
    a('.wf{position:absolute;left:0;top:0;transform-style:preserve-3d;pointer-events:none}'
      '.wf>i{position:absolute;left:0;top:0;display:block;box-sizing:border-box;border:1.5px solid rgb(205 220 235/.2);opacity:var(--wfo)}')
    for k in wt:
        hw = RWZ if k in (3, 4) else RWX
        tr = {3: f'translate3d(calc({RWX} * -1px),calc({RCL} * -0.5px),0) rotateY(90deg)',
              4: f'translate3d({px(RWX)},calc({RCL} * -0.5px),0) rotateY(-90deg)',
              5: f'translate3d(0,calc({RCL} * -0.5px),calc({RWZ} * -1px))',
              6: f'translate3d(0,calc({RCL} * -0.5px),{px(RWZ)}) rotateY(180deg)'}[k]
        a(f'.wf>.f{k}{{width:calc({hw} * 2px);height:{px(RCL)};margin:calc({RCL} * -0.5px) 0 0 calc({hw} * -1px);transform:{tr}}}')
    ws, we = T['walls']
    wdur = (we - ws) * tl['walls']['each']
    wanims = [f'swh{k} {f(wdur)}s {tl["walls"]["ease"]} {f(ws + j * (we - ws - wdur) / 3)}s both' for j, k in enumerate(tl['walls']['order'])]
    for k in tl['walls']['order']:
        a(f'@keyframes swh{k}{{from{{--wh{k}:{f(WALL0)}}}to{{--wh{k}:1}}}}')
    a('@keyframes swfo{from{--wfo:1}to{--wfo:0}}')
    a('@keyframes scl{from{--sclg:0}to{--sclg:1}}')

    # ---- the wipe -------------------------------------------------------------------------------------------------
    # The sheet of light is at z = --sw (world, +z toward the player's start), from behind the back wall to past the
    # front one. --swa: it's moving (bodies read their z only then), --swd: it's done (the overlays and the bodies'
    # untextured rule are gone: nothing of the show is left on the page but the platforms' registers and the camera's mix, at rest).
    s0, s1 = -WZ - SWEEP_OVER, WZ + SWEEP_OVER
    a('/* --- the wipe: a sheet of light sweeps the room (--sw, z), the textures behind it --- */')
    a(f'@keyframes ssw{{from{{--sw:{f(s0)}}}to{{--sw:{f(s1)}}}}}')
    a('@keyframes sswa{0%{--swa:1}100%{--swa:0}}@keyframes sswd{0%{--swd:0}100%{--swd:1}}')
    # each static face: its untextured look as an overlay, clipped away where the sheet has passed (an inset from the
    # side the sheet comes from, in the face's own box), with a glowing edge there
    faces = []      # (selector, look, side, z0, z1, length): the sheet passes z0 -> z1 while the overlay goes 0 -> length

    def win(zc, half=45):       # (a face across the sheet's path, at z zc: wiped top to bottom while the sheet is near)
        return zc - half, zc + half
    looks = dict(
        floor='linear-gradient(rgb(160 175 190/.13) 1.5px,transparent 1.5px) 0 0/80px 80px,linear-gradient(90deg,rgb(160 175 190/.13) 1.5px,transparent 1.5px) 0 0/80px 80px,#161a20',
        ceil='#14171c',
        wall='linear-gradient(rgb(215 228 240/.3) 0 3px,rgb(255 255 255/.06) 3px 5px,transparent 5px),linear-gradient(rgb(0 0 0/.18) 1.5px,transparent 1.5px) 0 0/120px 60px,#23282f',
        top='linear-gradient(rgb(0 0 0/.25) 1.5px,transparent 1.5px) 0 0/40px 40px,linear-gradient(90deg,rgb(0 0 0/.25) 1.5px,transparent 1.5px) 0 0/40px 40px,#3a414b',
        side='linear-gradient(rgb(255 255 255/.12) 0 2px,transparent 2px),#2b3139',
        bot='#1d2127')
    faces.append(('.k1', 'floor', 'top', -WZ, WZ, 2 * WZ))
    faces.append(('.k2', 'ceil', 'bottom', -WZ, WZ, 2 * WZ))
    faces.append(('.k3', 'wall', 'right', -WZ, WZ, 2 * WZ))
    faces.append(('.k4', 'wall', 'left', -WZ, WZ, 2 * WZ))
    faces.append(('.k5', 'wall', 'top', s0, -WZ, CEIL))
    faces.append(('.k6', 'wall', 'top', WZ, s1, CEIL))
    for k, fc in drawn:
        pt = plats[k]
        z0, z1, hh = pt['z'] - pt['hz'], pt['z'] + pt['hz'], pt['top'] - pt['bot']
        sel = f'.pq{k}{fc}'
        if fc == 't':
            faces.append((sel, 'top', 'top', z0, z1, 2 * pt['hz']))
        elif fc == 'u':
            faces.append((sel, 'bot', 'bottom', z0, z1, 2 * pt['hz']))
        elif fc == 'l':
            faces.append((sel, 'side', 'left', z0, z1, 2 * pt['hz']))
        elif fc == 'r':
            faces.append((sel, 'side', 'right', z0, z1, 2 * pt['hz']))
        else:       # b, f: across the sheet's path
            faces.append((sel, 'side', 'top', *win(z0 if fc == 'b' else z1), hh))
    INS = dict(top='{u} 0 0 0', bottom='0 0 {u} 0', left='0 0 0 {u}', right='0 {u} 0 0')
    GLOW = dict(top=('180deg', '0 {u}', '100% 60px'), bottom=('0deg', '0 calc(100% - {u})', '100% 60px'),
                left=('90deg', '{u} 0', '60px 100%'), right=('270deg', 'calc(100% - {u}) 0', '60px 100%'))
    base, lit = [], []
    for sel, look, side, z0, z1, ln in faces:
        u = f'clamp(0px, (var(--sw) - {f(z0)}) * {f(ln / (z1 - z0))}px, {f(ln)}px)'
        ang, pos, size = GLOW[side]
        glow = (f'linear-gradient({ang},rgb(150 255 245/.95),rgb(25 211 197/.55) 4px,rgb(25 211 197/.12) 22px,transparent) '
                f'{pos.format(u=u)}/{size} no-repeat')
        base.append(f'.cam>.room>{sel}::after{{content:"";position:absolute;inset:0;pointer-events:none;'
                    f'background:{looks[look]};clip-path:inset({INS[side].format(u="var(--wu)")});--wu:{u}}}')
        lit.append(f'.cam>.room>{sel}::after{{background:{glow},{looks[look]}}}')
    a('@container style(--swd: 0){' + ''.join(base) + '}')
    a('@container style(--swa: 1){' + ''.join(lit) + '}')
    # the bodies: untextured until the sheet passes the centre (--tx on .bd, from its z while the sheet moves)
    a('@container style(--swa: 1){.cam>.bodies>.bw>.bd{--Rz:inherit;--tx:calc(sign(max(0, var(--sw) - var(--Rz))))}}')
    a('@container style(--swd: 0) and style(--tx: 0){.cam>.bodies .bx .f{background-image:none}}')
    # the balls likewise, --tx on the disc: until then the plain shaded disc and two rings around it, so its turning
    # shows. The rings are drawn on the disc by two of its cube's three (otherwise hidden) faces: the great circle across
    # the body's axis j is, seen from the eye, an ellipse whose short axis lies along the axis's direction on the disc
    # (--mx<j>, --my<j>: gen.py's matrix) and is |--mz<j>| of the long one; of it the half towards the eye (clip-path). A
    # border keeps its width at any angle (a flat ring in 3D, ui.css .eq, thins to a hairline seen edge-on)
    a('@container style(--swa: 1){.cam>.discs>.dw>.disc.tx{--tx:calc(sign(max(0, var(--sw) - var(--Rz))))}}')
    dss = float(os.environ.get('DSS', '3'))     # (the disc's layout scale: build.py DSS)
    rw = BALL_RING * dss
    ball = '.cam>.discs>.dw>.tx'
    # (half: half its height, which can't go under its border. far: seen nearly edge-on, what that adds, clipped off;
    # and how far the band reaches past the middle, so the other side is clipped only beyond that)
    half = lambda j: f'max({f(rw)}px, var(--r) * {f(dss)}px * abs(var(--mz{j})) + {f(rw / 2)}px)'
    far = lambda j: f'max(0px, {f(rw / 2)}px - var(--r) * {f(dss)}px * abs(var(--mz{j})))'
    cut = lambda j, side: f'max({far(j)}, (50% - {far(j)}) * {side} * sign(var(--mz{j})))'
    rings = ''.join(
        f'{ball}>.q{j}{{height:calc(2 * {half(j)});margin-top:calc(-1 * {half(j)});border-color:{col};'
        f'transform:rotate(atan2(calc(-1 * var(--mx{j})), var(--my{j})));clip-path:inset({cut(j, -1)} 0 {cut(j, 1)} 0)}}'
        for j, col in ((1, 'rgb(0 0 0/.3)'), (2, 'color-mix(in oklab,rgb(255 255 255/.5),var(--tg) calc(var(--sel) * 100%))')))
    a(f'@container style(--swd: 0) and style(--tx: 0){{{ball}>.q0,{ball}.disc::after{{display:none}}'
      f'{ball}>.q{{--sel:inherit;background:none;will-change:auto;box-sizing:border-box;border:{f(rw)}px solid;border-radius:50%;'
      f'width:calc(var(--r) * {f(2 * dss)}px + {f(rw)}px);margin-left:calc(var(--r) * {f(-dss)}px - {f(rw / 2)}px)}}{rings}}}')
    # the platforms: hidden while wholly under the floor (lowered by at least their top's height: the tray's floor
    # doesn't cover them, and the sort isn't free). A range, not the start value: a register reads back a hair off
    for k in rd0:
        a(f'@container style(--cpd{k} > {f(plats[k]["top"] - 0.5)}){{.room>.pq{k}t,.room>.pq{k}u,' + ','.join(f'.room>.pq{k}{s}' for s in 'lrbf') + '{visibility:hidden}}')
    # the sheet: a plane across the room at z = --sw (a compositor animation of its own, on the same timing), fading
    # out as it reaches the player (it passes through the eye)
    a(f'.scan{{position:absolute;left:0;top:0;width:{f(2 * WX)}px;height:{f(CEIL)}px;margin:{f(-CEIL / 2)}px 0 0 {f(-WX)}px;'
      'pointer-events:none;visibility:hidden;backface-visibility:visible;'
      'background:linear-gradient(90deg,rgb(25 211 197/.0),rgb(25 211 197/.10) 20%,rgb(120 245 235/.16) 50%,rgb(25 211 197/.10) 80%,rgb(25 211 197/.0)),'
      'linear-gradient(rgb(150 255 245/.55),transparent 3px,transparent calc(100% - 3px),rgb(150 255 245/.55));'
      f'transform:translate3d(0,{f(-CEIL / 2)}px,{f(s0)}px)}}')
    fade_at = (300 - s0) / (s1 - s0) * 100     # (gone before the eye: z 380 - EYE's reach)
    a(f'@keyframes sscan{{0%{{visibility:visible;opacity:0;transform:translate3d(0,{f(-CEIL / 2)}px,{f(s0)}px)}}'
      f'4%{{opacity:1}}{f(fade_at - 12)}%{{opacity:1}}{f(fade_at)}%{{opacity:0}}'
      f'100%{{visibility:hidden;opacity:0;transform:translate3d(0,{f(-CEIL / 2)}px,{f(s1)}px)}}}}')

    # ---- what plays on the click -------------------------------------------------------------------------------
    w0, w1 = T['wipe']
    cl0, cl1 = T['ceil']
    look_anims = [f'scam {f(c1 - c0)}s linear {f(c0)}s both'] + wanims + [
        f'swfo {f(T["wfo"][1] - T["wfo"][0])}s ease {f(T["wfo"][0])}s both', f'scl {f(cl1 - cl0)}s cubic-bezier(.3,0,.2,1) {f(cl0)}s both',
        f'ssw {f(w1 - w0)}s linear {f(w0)}s both', f'sswa {f(w1 - w0)}s step-end {f(w0)}s forwards', f'sswd {f(w1 - w0)}s step-end {f(w0)}s both']
    a(f'#go:checked~#app .look{{animation:{",".join(look_anims)}}}')
    a(f'#go:checked~#app .scan{{animation:sscan {f(w1 - w0)}s linear {f(w0)}s forwards}}')

    # ---- the portals: none until one is shot; a window only once both are placed ------------------------------
    a('@container style(--sA: 0){.pA{display:none}}@container style(--sB: 0){.pB{display:none}}'
      '@container style(--pp: 0){.pt>.win{display:none}.pt>.fill{display:block}}')

    # ---- the page around it: the title, the button, the HUD, the cursor ---------------------------------------
    h0, h1 = T['hud']
    k0, k1 = T['card']
    u0, u1 = T['ui']
    a('/* --- the page: the button before, the logo card and the HUD after --- */')
    a('.bid{display:none}')
    a(f'.gw>.goset{{position:sticky;top:0;height:0;z-index:3}}'
      f'#app:has({gw}>.goset:active){{--att:0;--kbw:0;--mp:1;--kbh:0;--mph:1;transition:none}}')
    lg, bt = tl['logo'], tl['button']
    a('.goset>*{position:absolute;margin:0;pointer-events:none}'
      f'.gob{{right:calc({f(bt["right"])} * var(--u));top:calc({f(bt["top"])} * var(--u));'
      'pointer-events:auto;cursor:pointer;display:flex;align-items:center;gap:.6em;'
      'padding:calc(11 * var(--u)) calc(20 * var(--u));border-radius:calc(8 * var(--u));font-size:calc(15 * var(--u));'
      'background:linear-gradient(rgb(40 34 12/.85),rgb(24 20 8/.85));border:1px solid var(--tg);color:#fff;'
      'box-shadow:0 0 calc(24 * var(--u)) rgb(255 209 102/.25);transition:box-shadow .3s,transform .3s}'
      '.gob:hover{box-shadow:0 0 calc(36 * var(--u)) rgb(255 209 102/.5);transform:translateY(-1px)}'
      '.gob>b{color:var(--tg);font-weight:normal}'
      f'.card{{left:calc({f(lg["center"][0] - lg["width"] / 2)} * var(--u));top:calc({f(lg["center"][1] - lg["width"] * 0.17)} * var(--u));'
      f'width:calc({f(lg["width"])} * var(--u));opacity:0;visibility:hidden}}'
      f'.card>svg{{display:block;width:100%;height:auto;filter:{lg["filter"]}}}')
    a(f'#go:checked~#app .gob{{pointer-events:none;animation:sout {f(u1 - u0)}s ease {f(u0)}s both}}'
      '@keyframes sout{to{opacity:0;visibility:hidden;translate:0 calc(-10 * var(--u))}}')
    # the card holds the logo until logo.fade_at (by default the story's end: in, round once, out), then fades
    kin, kout = lg['fade_in'] / (k1 - k0) * 100, min(lg['fade_at'], k1 - k0) / (k1 - k0) * 100
    a(f'#go:checked~#app .card{{animation:scard {f(k1 - k0)}s ease {f(k0)}s both}}'
      f'@keyframes scard{{0%{{opacity:0;visibility:visible;scale:1.04}}{f(kin)}%{{opacity:1;scale:1}}{f(kout)}%{{opacity:1}}'
      '100%{opacity:0;visibility:hidden;scale:.98}}')
    logo_css, logo_svg = logo(lg['file'], f'#go:checked~#app .card', k0, lg['repeat'])
    a(logo_css)
    # the HUD, the quality picker and the beam: hidden
    # before, faded in at the end; the gun comes up into view
    a('.hud{opacity:0}#go:checked~#app .hud{animation:sin ' + f'{f(h1 - h0)}s ease {f(h0)}s both}}'
      '.qset{opacity:0;visibility:hidden}#go:checked~#app .qset{animation:sin ' + f'{f(h1 - h0)}s ease {f(h0)}s both}}'
      '@keyframes sin{from{opacity:0;visibility:visible}to{opacity:1;visibility:visible}}'
      f'#app .gun{{top:calc({C["VH"] / 2 + 196 - 66 + 240}px)}}'
      f'#go:checked~#app .gun{{top:{f(C["VH"] / 2 + 196 - 66)}px;transition:translate .3s cubic-bezier(.2,.7,.3,1),rotate .3s cubic-bezier(.2,.7,.3,1),'
      f'top 1.3s cubic-bezier(.2,.8,.3,1) {f(h0 + 0.3)}s}}'
      '#go:not(:checked)~#app .beam{display:none}')
    # After the button the pointer is wherever the button was, in a turning zone: the view would spin as soon as the
    # controls unlock. So a cover over the game takes the pointer from the click on (no cell hovered, no turn), and at
    # the end a target in the middle (the dead zone) lets it go: hovering it runs a paused 10 ms animation on .goset
    # that leaves --gone at 1 (forwards), a latch, and the cover and the target are gone for good
    vw, vh = C['VW'], C['VH']
    a("@property --gone{syntax:'<integer>';inherits:true;initial-value:0}"
      '.goset>.cover{left:0;top:0;width:calc(' + f'{vw}' + ' * var(--u));height:calc(' + f'{vh}' + ' * var(--u));visibility:hidden;pointer-events:auto;cursor:default}'
      '.goset>.tgt{left:calc(' + f'{vw / 2 - 66}' + ' * var(--u));top:calc(' + f'{vh / 2 - 40}' + ' * var(--u));width:calc(132 * var(--u));height:calc(80 * var(--u));'
      'visibility:hidden;pointer-events:auto;cursor:crosshair;display:grid;place-items:center}'
      '.tgt>i{width:calc(46 * var(--u));height:calc(46 * var(--u));border-radius:50%;border:2px solid var(--tg);box-sizing:border-box;'
      'box-shadow:0 0 calc(18 * var(--u)) rgb(255 209 102/.45),inset 0 0 calc(10 * var(--u)) rgb(255 209 102/.3);animation:spulse 1.4s ease-in-out infinite}'
      '.tgt>span{position:absolute;top:calc(84 * var(--u));white-space:nowrap;font-size:calc(13 * var(--u));color:#e8e6e1;text-shadow:0 0 6px #000}'
      '@keyframes spulse{50%{scale:1.18;opacity:.75}}'
      '#go:checked~#app .goset>.cover{visibility:visible}'
      f'#go:checked~#app .goset>.tgt{{animation:sin .7s ease {f(T["unlock"])}s both}}'
      '#go:checked~#app .goset{animation:sgone 10ms step-end forwards paused}'
      f'#go:checked~#app:has({gw}>.goset>.tgt:hover) .goset{{animation-play-state:running}}'
      '@keyframes sgone{0%{--gone:0}100%{--gone:1}}'
      '@container style(--gone: 1){.goset>.cover,.goset>.tgt{display:none}}')
    # before the button only the mouse matters (a drag, the button, whose press focuses the game): no "click to play"
    a('#go:not(:checked)~#app .fz{visibility:hidden}')
    # before the button: a press anywhere is a drag (the reset tile isn't there yet), the cursor a hand
    a(f'#go:not(:checked)~#app:has({gr}>b>.q:active){{--att:1;--rst:0;--kbw:0;--mp:1}}'
      f'#go:not(:checked)~#app .gr,#go:not(:checked)~#app .gr *{{cursor:grab}}'
      f'#go:not(:checked)~#app:has({gr}:active) .gr *{{cursor:grabbing}}')
    # ---- the song: an <object> on the audio file, rendered (so loaded, so playing) from the click on ---------------
    sg = tl['song']
    data = open(sg['file'], 'rb').read()
    stem, ext = os.path.splitext(os.path.basename(sg['file']))
    song = f'music/{stem}.{hashlib.sha256(data).hexdigest()[:10]}{ext}'     # (named by its content: cached for good, dist/_headers)
    a('/* --- the song: loads and plays once the button is checked; its credit --- */')
    a('.song{position:fixed;left:0;top:0;width:1px;height:1px;border:0;opacity:0;pointer-events:none}#go:not(:checked)~.song{display:none}'
      '.goset>.credit{left:calc(14 * var(--u));top:calc(518 * var(--u));font-size:calc(10.5 * var(--u));color:rgb(232 230 225/.55);'
      'white-space:nowrap;text-shadow:0 0 4px #000}'
      f'#go:checked~#app .goset>.credit{{animation:sout {f(h1 - h0)}s ease {f(h0)}s both}}')
    tstart = sg['lead_in'] + max(0.0, tl['start_at'])
    obj = (f'<object class="song" data="{song}#t={f(tstart)}" type="audio/{"ogg" if ext == ".opus" else ext[1:]}" '
           'tabindex="-1" aria-hidden="true"></object>')
    goset = ('<div class="goset">'
             f'<label class="gob" for="go">{html.escape(bt["text"])} <b>{html.escape(bt["accent"])}</b></label>'
             f'<div class="card">{logo_svg}</div>'
             f'<div class="cover"></div><div class="tgt"><i></i><span>{html.escape(tl["target"]["text"])}</span></div>'
             f'<p class="credit">{html.escape(sg["credit"])}</p></div>')
    wf = '<div class="wf">' + ''.join(f'<i class="f{k}"></i>' for k in wt) + '</div><i class="scan"></i>'
    # (files: what goes beside the page, by its path there; head: the song fetched ahead, so the click finds it cached)
    return dict(css='\n'.join(css), goset=goset, cam=wf, checkbox='<input type="checkbox" id="go" hidden>' + obj, total=total,
                files={song: sg['file']}, head=f'<link rel="prefetch" href="{song}">')
