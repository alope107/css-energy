"""The presentation page (SHOW=1, `make out/show.html`): css-physics's demo turning into the game.

It opens as css-physics's page looks: a camera high above the room, a low tray rim where the walls will be and the
outline of the box the bodies can't leave, no textures, and the bodies can be clicked and dragged (gen.py --iv). A
button (#go, a hidden checkbox before #app, its label inside #app like the quality picker's) starts the transition,
all of it CSS animations from that one change:

  CAM      the camera swoops in: an S-shaped orbit while it comes down and closes in, ending at the player's eye
  WALLS    the rim rises into the room's walls, one after another; the outline fades; the ceiling comes down last
  PLATS    the platforms rise out of the floor one after another (--pgo<k> starts each; the engine moves it, in its
           registers PD<k>, a step at a time, and the page draws it from them: what rests on one rides up, what
           straddles an edge is shoved off, every body awake meanwhile)
  WIPE     the textures come in behind a sheet of light that sweeps the room from the back wall to the front:
           each static face's untextured look is an overlay (::after) clipped away where the sheet has passed, with a
           glowing edge; a body takes its textures as the sheet passes its centre
  END      a title card, then the HUD and the gun come in and the controls unlock (--lk)

Everything is timed from the click (seconds below). The engine sees only --iv (the button), --lk and --pgo<k>,
on .eng; the camera and the looks are .look's (inherited: during the transition they restyle the scene every frame,
and before and after it they don't change).
"""
import math

# the timeline, seconds after the click: (start, end)
T = dict(ui=(0.0, 1.4), cam=(0.8, 11.8), walls=(2.4, 8.4), ceil=(9.0, 12.2), plats=(11.6, 1.5),   # plats: the first's start, the stagger
         wipe=(21.4, 28.0), card=(27.2, 30.6), hud=(30.0, 31.4), unlock=30.8)
WALL0 = 0.075               # the walls' height before the button: a tray rim (of the room's height)
WALL_ORDER = (5, 3, 4, 6)   # the back wall first (the camera's first view of it), the front one last
SWEEP_OVER = 120            # the sheet starts this far behind the back wall and ends this far past the front one

f = lambda v: f'{v:.6g}'
ease_io = 'cubic-bezier(.45,0,.25,1)'


def build(C, plats, drawn, WX, WZ, CEIL, gr, gw):
    """the show's CSS and its markup: dict(css, goset, cam, checkbox)"""
    cam = C['SHOW_CAM']
    PERSP, EYE = float(C['PERSP']), float(C['EYE'])
    P0, Y0, D0 = cam['pitch'], cam['yaw'], cam['d']
    ax, ay, az = cam['at']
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
    a('.eng{--iv:1;--lk:1;' + ''.join(f'--pgo{k}:0;' for k in rd0) + '}')
    ps, stag = T['plats']
    # (--sdone: 1 once it's all over, from the unlock on: the show's camera and room rules are gated on 0, so the page
    # then runs on gen.py's and ui.css's own, as riftlab does)
    a("@property --sdone{syntax:'<integer>';inherits:true;initial-value:0}")
    a(f'#go:checked~#app .eng{{--iv:0;animation-name:{",".join(f"spgo{k}" for k in rd0)},slk,ssdone;'
      f'animation-duration:{",".join(f"{f(ps + k * stag)}s" for k in rd0)},{f(T["unlock"])}s,{f(T["unlock"])}s;'
      'animation-timing-function:step-end;animation-fill-mode:' + 'forwards,' * len(rd0) + 'both,forwards}')
    a('@keyframes ssdone{0%{--sdone:0}100%{--sdone:1}}')
    for k in rd0:
        a(f'@keyframes spgo{k}{{0%{{--pgo{k}:0}}100%{{--pgo{k}:1}}}}')
    a('@keyframes slk{0%{--lk:1}100%{--lk:0}}')

    # ---- the camera ------------------------------------------------------------------------------------------------
    # .look and .cam as gen.py draws them, with the overview mixed in: the pitch from P0 to the player's (--cpk), the
    # yaw offset from the player's (--cdy), the point looked at from (ax, ay, az) to the eye (--cek), and the camera
    # backed off from it by --cD (translateZ(PERSP - D) on .look). The camera stands at m + D (-cos p sin y, sin p,
    # cos p cos y): the spheres' discs turn to it (--vex…)
    a('/* --- the camera: the overview mixed into the first-person camera (--cD, --cdy, --cpk, --cek) --- */')
    pm = f'calc({f(P0)} + (var(--cpt) - {f(P0)}) * var(--cpk))'
    a('@container style(--sdone: 0){')
    a(f'.look{{--cD:{f(D0)};--cdy:{f(Y0)};--cpk:0;--cek:0;--mpt:{pm};'
      f'transform:translateZ(calc({f(PERSP)}px - var(--cD) * 1px)) rotateZ(calc(var(--crr) * var(--cpk) * 1rad)) '
      f'rotateX(calc(var(--mpt) * 1rad)) translateZ({f(-PERSP)}px)}}')
    a(f'.cam{{--mx:calc({f(ax)} + (var(--ex) - {f(ax)}) * var(--cek));--my:calc({f(ay)} + (var(--ey) - {f(ay)}) * var(--cek));'
      f'--mz:calc({f(az)} + (var(--ez) - {f(az)}) * var(--cek));--myw:calc(var(--vyt) + var(--cdy));--mpt:{pm};'
      '--vex:calc(var(--mx) - var(--cD) * cos(calc(var(--mpt) * 1rad)) * sin(calc(var(--myw) * 1rad)));'
      '--vey:calc(var(--my) + var(--cD) * sin(calc(var(--mpt) * 1rad)));'
      '--vez:calc(var(--mz) + var(--cD) * cos(calc(var(--mpt) * 1rad)) * cos(calc(var(--myw) * 1rad)));'
      f'transform:translateZ({f(PERSP)}px) rotateY(calc(var(--myw) * 1rad)) '
      'translate3d(calc(var(--mx) * -1px),calc(var(--my) * -1px),calc(var(--mz) * -1px))}')
    a('}')
    # the swoop: (time fraction, D, yaw offset, pitch mix, eye mix, easing to the next stop)
    c0, c1 = T['cam']
    SW = [(0.00, D0, Y0, 0.00, 0.00, 'cubic-bezier(.55,0,.6,1)'),
          (0.34, 1050, -0.55, 0.10, 0.18, 'cubic-bezier(.3,0,.6,1)'),
          (0.64, 520, -1.05, 0.42, 0.55, 'cubic-bezier(.35,0,.5,1)'),
          (0.86, 150, -0.30, 0.86, 0.90, 'cubic-bezier(.3,0,.3,1)'),
          (1.00, 0, 0, 1, 1, None)]
    kf = ''.join(f'{f(t * 100)}%{{--cD:{f(d)};--cdy:{f(y)};--cpk:{f(pk)};--cek:{f(ek)}'
                 + (f';animation-timing-function:{e}' if e else '') + '}' for t, d, y, pk, ek, e in SW)
    a(f'@keyframes scam{{{kf}}}')

    # ---- the walls, the ceiling, the outline -------------------------------------------------------------------
    # A wall is lowered by (1 - h) of its height and clipped where it went under the floor: it rises out of it. Before
    # the button it's a tray rim; a lip marks its top.
    a('/* --- the walls rise out of the floor (--wh<k>), the ceiling comes down (--sclg), the outline fades (--wfo) --- */')
    wt = {3: f'translate3d({f(-WX)}px,{f(-CEIL / 2)}px,0) rotateY(90deg)', 4: f'translate3d({f(WX)}px,{f(-CEIL / 2)}px,0) rotateY(-90deg)',
          5: f'translate3d(0,{f(-CEIL / 2)}px,{f(-WZ)}px)', 6: f'translate3d(0,{f(-CEIL / 2)}px,{f(WZ)}px) rotateY(180deg)'}
    a('@container style(--sdone: 0){')
    for k, tr in wt.items():
        a(f'.cam>.room>.k{k}{{transform:translateY(calc((1 - var(--wh{k})) * {f(CEIL)}px)) {tr};'
          f'clip-path:inset(0 0 calc((1 - var(--wh{k})) * {f(CEIL)}px) 0)}}')
    a(f'.cam>.room>.k2{{opacity:var(--sclg);transform:translateY(calc({f(-CEIL)}px - (1 - var(--sclg)) * 360px)) rotateX(-90deg)}}')
    a('}@container style(--sdone: 1){.wf,.scan{display:none}}')
    # the outline of the box the bodies can't leave (css-physics's): the walls' and the ceiling's edges
    a('.wf{position:absolute;left:0;top:0;transform-style:preserve-3d;opacity:var(--wfo);pointer-events:none}'
      '.wf>i{position:absolute;left:0;top:0;display:block;box-sizing:border-box;border:1.5px solid rgb(205 220 235/.2)}')
    for k, tr in wt.items():
        w = 2 * (WZ if k in (3, 4) else WX)
        a(f'.wf>.f{k}{{width:{f(w)}px;height:{f(CEIL)}px;margin:{f(-CEIL / 2)}px 0 0 {f(-w / 2)}px;transform:{tr}}}')
    ws, we = T['walls']
    wdur = (we - ws) * 0.55
    wanims = [f'swh{k} {f(wdur)}s {ease_io} {f(ws + j * (we - ws - wdur) / 3)}s both' for j, k in enumerate(WALL_ORDER)]
    for k in WALL_ORDER:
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
    # the platforms: hidden while under the floor (the floor would cover them, but the sort isn't free)
    for k, v in rd0.items():
        a(f'@container style(--cpd{k}: {f(v)}){{.room>.pq{k}t,.room>.pq{k}u,' + ','.join(f'.room>.pq{k}{s}' for s in 'lrbf') + '{visibility:hidden}}')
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
        f'swfo {f((we - ws) * 0.8)}s ease {f(ws)}s both', f'scl {f(cl1 - cl0)}s cubic-bezier(.3,0,.2,1) {f(cl0)}s both',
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
    a('/* --- the page: title and button before, the title card and the HUD after --- */')
    a('.bid{display:none}')
    a(f'.gw>.goset{{position:sticky;top:0;height:0;z-index:3}}'
      f'#app:has({gw}>.goset:active){{--att:0;--kbw:0;--mp:1;--kbh:0;--mph:1;transition:none}}')
    a('.goset>*{position:absolute;margin:0;pointer-events:none}'
      '.ttl{left:calc(30 * var(--u));top:calc(22 * var(--u));display:grid;gap:calc(4 * var(--u))}'
      '.ttl>b{font-size:calc(30 * var(--u));letter-spacing:.01em;color:#f0eee9}.ttl>b>i{font-style:normal;color:var(--tg)}'
      '.ttl>span{font-size:calc(12.5 * var(--u));color:var(--dim)}'
      '.hint{left:calc(30 * var(--u));top:calc(476 * var(--u));font-size:calc(13 * var(--u));color:var(--dim)}'
      '.hint>b{color:var(--ink);font-weight:normal;border:1px solid rgb(255 255 255/.18);border-radius:4px;padding:0 .4em}'
      '.gob{right:calc(30 * var(--u));top:calc(462 * var(--u));pointer-events:auto;cursor:pointer;display:flex;align-items:center;gap:.6em;'
      'padding:calc(11 * var(--u)) calc(20 * var(--u));border-radius:calc(8 * var(--u));font-size:calc(15 * var(--u));'
      'background:linear-gradient(rgb(40 34 12/.85),rgb(24 20 8/.85));border:1px solid var(--tg);color:#fff;'
      'box-shadow:0 0 calc(24 * var(--u)) rgb(255 209 102/.25);transition:box-shadow .3s,transform .3s}'
      '.gob:hover{box-shadow:0 0 calc(36 * var(--u)) rgb(255 209 102/.5);transform:translateY(-1px)}'
      '.gob>b{color:var(--tg);font-weight:normal}'
      '.card{left:0;right:0;top:calc(205 * var(--u));text-align:center;display:grid;gap:calc(8 * var(--u));opacity:0;visibility:hidden}'
      '.card>b{font-size:calc(64 * var(--u));font-weight:normal;letter-spacing:.04em;color:#fff;text-shadow:0 0 calc(30 * var(--u)) rgb(25 211 197/.6)}'
      '.card>b>i{font-style:normal;color:var(--ta)}'
      '.card>span{font-size:calc(14 * var(--u));color:#c9ccd2;text-shadow:0 0 6px #000}')
    a(f'#go:checked~#app :is(.ttl,.hint,.gob){{pointer-events:none;animation:sout {f(u1 - u0)}s ease {f(u0)}s both}}'
      '@keyframes sout{to{opacity:0;visibility:hidden;translate:0 calc(-10 * var(--u))}}')
    a(f'#go:checked~#app .card{{animation:scard {f(k1 - k0)}s ease {f(k0)}s both}}'
      '@keyframes scard{0%{opacity:0;visibility:visible;scale:1.06}18%{opacity:1;scale:1}75%{opacity:1}100%{opacity:0;visibility:hidden;scale:.98}}')
    # the HUD, the quality picker and the beam: hidden before, faded in at the end; the gun comes up into view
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
    goset = ('<div class="goset"><div class="ttl"><b>rigid3d<i>.css</i></b>'
             '<span>rigid-body physics in Chrome\'s style engine: no JavaScript on the page</span></div>'
             '<p class="hint"><b>drag</b> the bodies</p>'
             '<label class="gob" for="go">enter <b>{ Cascade }</b> &#9656;</label>'
             '<div class="card"><b><i>{</i> Cascade <i>}</i></b><span>a first-person physics sandbox, still no JavaScript</span></div>'
             '<div class="cover"></div><div class="tgt"><i></i><span>point here to take control</span></div></div>')
    wf = '<div class="wf">' + ''.join(f'<i class="f{k}"></i>' for k in wt) + '</div><i class="scan"></i>'
    return dict(css='\n'.join(css), goset=goset, cam=wf, checkbox='<input type="checkbox" id="go" hidden>', total=total)
