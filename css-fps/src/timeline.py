"""The presentation page's settings (SHOW=1): ../timeline.json, read by gen.py (the tray, the camera before the button,
the platforms' rise: what the engine needs) and show.py (everything else).

The file is for editing by hand: seconds after the click (or a song cue: song.cues's names, "sax+6"), world units with y up as in levels/*.json, angles in
degrees, the page's places in view px (the view is 960 x 540). Keys starting with "_" are notes and are ignored.
load() checks it and returns it converted to what the generators use (y down, radians); a missing or misspelled key
fails the build with its name. SHOW_TIMELINE=path reads another file.
"""
import json, math, os, re

PATH = os.environ.get('SHOW_TIMELINE') or os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'timeline.json')
WALLS = {'left': 3, 'right': 4, 'back': 5, 'front': 6}     # (the room's walls: gen.py's .k3 at x = -WX, .k4 +WX, .k5 z = -WZ, .k6 +WZ)


class TimelineError(Exception):
    pass


def _strip(v):
    if isinstance(v, dict):
        return {k: _strip(x) for k, x in v.items() if not k.startswith('_')}
    if isinstance(v, list):
        return [_strip(x) for x in v]
    return v


def _get(d, path):
    for k in path.split('.'):
        if not isinstance(d, dict) or k not in d:
            raise TimelineError(f'{PATH}: missing "{path}"')
        d = d[k]
    return d


def _num(d, path):
    v = _get(d, path)
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise TimelineError(f'{PATH}: "{path}" should be a number, not {json.dumps(v)}')
    return float(v)


CUE = re.compile(r'^\s*([A-Za-z_]\w*)\s*(?:([+-])\s*(\d+(?:\.\d*)?|\.\d+))?\s*$')


def _at(d, path, v=None):
    """a time: seconds, or a song cue's name plus or minus seconds ("sax", "sax+6", "brass-0.2")"""
    v = _get(d, path) if v is None else v
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return float(v)
    m = CUE.match(v) if isinstance(v, str) else None
    cues = _get(d, 'song.cues')
    if m and m.group(1) in cues:
        return float(cues[m.group(1)]) + (float(m.group(3)) * (1 if m.group(2) == '+' else -1) if m.group(2) else 0)
    raise TimelineError(f'{PATH}: "{path}" should be seconds or a song cue ({", ".join(cues)}, plus or minus seconds: "sax+6"), '
                        f'not {json.dumps(v)}')


def _span(d, path):
    v = _get(d, path)
    t = [_at(d, path, x) for x in v] if isinstance(v, list) and len(v) == 2 else None
    if not t or t[1] < t[0]:
        raise TimelineError(f'{PATH}: "{path}" should be [start, end] in seconds (or song cues), end after start, not {json.dumps(v)}')
    return t[0], t[1]


def _point(d, path):
    v = _get(d, path)
    if not (isinstance(v, list) and len(v) == 3 and all(isinstance(x, (int, float)) for x in v)):
        raise TimelineError(f'{PATH}: "{path}" should be [x, y, z] (y up), not {json.dumps(v)}')
    return (float(v[0]), -float(v[1]), float(v[2]))     # (y down, as the engine's)


def _repeat(d, path):
    v = _get(d, path)
    if v == 'infinite' or (isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0):
        return str(v)
    raise TimelineError(f'{PATH}: "{path}" should be a number above 0 or "infinite", not {json.dumps(v)}')


def _camera(d, path):
    return dict(at=_point(d, path + '.look_at'), d=_num(d, path + '.distance'),
                pitch=math.radians(_num(d, path + '.pitch')), yaw=math.radians(_num(d, path + '.yaw')))


def load(path=None):
    global PATH
    PATH = path or PATH
    try:
        raw = json.load(open(PATH))
    except json.JSONDecodeError as e:
        raise TimelineError(f'{PATH}: not valid JSON: {e}') from None
    d = _strip(raw)
    t = {k: _span(d, f'times.{k}') for k in ('button_fade', 'grow', 'swoop', 'walls', 'outline_fade', 'ceiling', 'wipe', 'logo', 'hud')}
    for k, c in _get(d, 'song.cues').items():
        if isinstance(c, bool) or not isinstance(c, (int, float)):
            raise TimelineError(f'{PATH}: "song.cues.{k}" should be seconds into the song, not {json.dumps(c)}')
    t['platforms'] = (_at(d, 'times.platforms.first'), _num(d, 'times.platforms.stagger'))
    t['unlock'] = _at(d, 'times.unlock')
    stops = []
    for j, s in enumerate(_get(d, 'swoop.stops')):
        sd = {'swoop': {'stops': {str(j): s}}}      # (so an error names the stop: swoop.stops.1.distance)
        g = lambda k: _num(sd, f'swoop.stops.{j}.{k}')
        stops.append(dict(at=g('at'), d=g('distance'), yaw=math.radians(g('yaw')), pk=g('pitch_mix'), ek=g('eye_mix'),
                          ease=str(_get(sd, f'swoop.stops.{j}.ease'))))
    if any(not 0 < s['at'] < 1 for s in stops) or [s['at'] for s in stops] != sorted(s['at'] for s in stops):
        raise TimelineError(f'{PATH}: "swoop.stops" need "at" between 0 and 1 (a fraction of times.swoop), in order')
    order = _get(d, 'walls.order')
    if sorted(order) != sorted(WALLS):
        raise TimelineError(f'{PATH}: "walls.order" should list {", ".join(WALLS)} once each, not {json.dumps(order)}')
    cam = _camera(d, 'start_camera')
    cam['f'] = _num(d, 'start_camera.focal')
    lg = _get(d, 'logo')
    return dict(
        start_at=_num(d, 'start_at'), times=t,
        song=dict(file=os.path.join(os.path.dirname(os.path.abspath(PATH)), str(_get(d, 'song.file'))), credit=str(_get(d, 'song.credit')),
                  lead_in=_num(d, 'song.lead_in'), cues={k: float(v) for k, v in _get(d, 'song.cues').items()}),
        tray=dict(wx=_num(d, 'tray.width') / 2, wz=_num(d, 'tray.depth') / 2, ceil=_num(d, 'tray.height'), rim=_num(d, 'tray.rim')),
        start_camera=cam, overview=_camera(d, 'overview'), grow_ease=str(_get(d, 'grow_ease')),
        swoop=dict(start_ease=str(_get(d, 'swoop.start_ease')), stops=stops),
        walls=dict(order=[WALLS[w] for w in order], each=_num(d, 'walls.each_rise'), ease=str(_get(d, 'walls.ease'))),
        ceiling_drop=_num(d, 'ceiling.drop_from'),
        platforms=dict(drop=_num(d, 'platforms.start_below_floor'), dur=_num(d, 'platforms.rise_seconds'), vmax=_num(d, 'platforms.max_speed')),
        wipe_over=_num(d, 'wipe.overshoot'),
        logo=dict(file=os.path.join(os.path.dirname(os.path.abspath(PATH)), str(_get(lg, 'file'))), width=_num(lg, 'width'),
                  center=(_num(lg, 'center_x'), _num(lg, 'center_y')), fade_at=_num(d, 'logo.fade_at'), fade_in=_num(lg, 'fade_in'),
                  repeat=_repeat(d, 'logo.repeat'),
                  filter=str(_get(lg, 'filter'))),
        button=dict(text=str(_get(d, 'button.text')), accent=str(_get(d, 'button.accent')), right=_num(d, 'button.right'),
                    top=_num(d, 'button.top')),
        target=dict(text=str(_get(d, 'target.text'))))
