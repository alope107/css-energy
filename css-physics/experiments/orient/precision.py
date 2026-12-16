"""Register round-trip error per orientation encoding: rotation error (rad) after encode -> register -> decode."""
import math, random
HS = 1_000_000
def sig6(v):
    if v == 0: return 0.0
    e = math.floor(math.log10(abs(v))) - 5
    return round(v / 10**e) * 10**e
def reg(v, lo, hi):          # timeline step (1/16 px of the scaled offset), then var()'s 6 significant digits
    k = (HS + 1) / (hi - lo); px = round((v - lo) * k * 16) / 16
    return sig6(lo + px / k)
def qmul(a, b):
    aw, ax, ay, az = a; bw, bx, by, bz = b
    return (aw*bw-ax*bx-ay*by-az*bz, aw*bx+ax*bw+ay*bz-az*by, aw*by-ax*bz+ay*bw+az*bx, aw*bz+ax*by-ay*bx+az*bw)
def norm(q):
    l = math.sqrt(sum(c*c for c in q)); q = tuple(c/l for c in q)
    return q if q[0] >= 0 else tuple(-c for c in q)
def angle(a, b):             # rotation angle between two unit quaternions
    d = abs(sum(x*y for x, y in zip(a, b))); return 2 * math.acos(min(1, d))
PI = math.pi
# ---- encodings: (name, ranges, encode q->3, decode 3->q) ----
def e_quat(q): return q[1:]
def d_quat(v): return (sig6(math.sqrt(max(0, 1 - sum(c*c for c in v)))),) + tuple(v)
def e_mrp(q): return tuple(c / (1 + q[0]) for c in q[1:])
def d_mrp(p):
    s = sum(c*c for c in p); return ((1 - s) / (1 + s),) + tuple(2 * c / (1 + s) for c in p)
def e_rv(q):
    s = math.sqrt(sum(c*c for c in q[1:])); th = 2 * math.atan2(s, q[0]); f = th / max(s, 1e-9)
    return tuple(c * f for c in q[1:])
def d_rv(r):
    th = math.hypot(*r); f = math.sin(th / 2) / max(th, 1e-9)
    return (math.cos(th / 2),) + tuple(c * f for c in r)
def e_eu(q):                 # R = Rz(c) Ry(b) Rx(a)
    w, x, y, z = q
    a = math.atan2(2*(w*x + y*z), 1 - 2*(x*x + y*y))
    sb = 2*(w*y - z*x); b = math.atan2(sb, math.sqrt(max(0, 1 - sb*sb)))
    c = math.atan2(2*(w*z + x*y), 1 - 2*(y*y + z*z))
    return a, b, c
def d_eu(e):
    a, b, c = e
    qx = (math.cos(a/2), math.sin(a/2), 0, 0); qy = (math.cos(b/2), 0, math.sin(b/2), 0); qz = (math.cos(c/2), 0, 0, math.sin(c/2))
    return qmul(qmul(qz, qy), qx)
ENC = [('quat (now)', [(-1, 1)]*3, e_quat, d_quat), ('MRP', [(-1, 1)]*3, e_mrp, d_mrp),
       ('rotvec', [(-PI, PI)]*3, e_rv, d_rv), ('euler', [(-PI, PI), (-PI/2, PI/2), (-PI, PI)], e_eu, d_eu)]
def rq(rng):
    q = [rng.gauss(0, 1) for _ in range(4)]; return norm(q)
def axis_angle(ax, th):
    l = math.sqrt(sum(c*c for c in ax)); s = math.sin(th/2)
    return norm((math.cos(th/2),) + tuple(c/l*s for c in ax))
rng = random.Random(1)
sets = {'random': [rq(rng) for _ in range(20000)],
        'near 180°': [axis_angle([rng.gauss(0,1) for _ in range(3)], PI - rng.uniform(0, 0.02)) for _ in range(5000)],
        'resting (tilt ≤ 1e-3)': [norm(qmul(axis_angle((0,1,0), rng.uniform(-PI, PI)), axis_angle((rng.gauss(0,1),0,rng.gauss(0,1)), rng.uniform(0, 1e-3)))) for _ in range(5000)],
        'gimbal (pitch ≈ ±90°)': [norm(qmul(qmul(axis_angle((0,0,1), rng.uniform(-PI,PI)), axis_angle((0,1,0), PI/2 - rng.uniform(0, 1e-3))), axis_angle((1,0,0), rng.uniform(-PI,PI)))) for _ in range(5000)]}
print(f'{"rotation error, rad":24}' + ''.join(f'{n:>22}' for n, *_ in ENC))
for sn, qs in sets.items():
    row = []
    for n, ranges, enc, dec in ENC:
        errs = []
        for q in qs:
            v = enc(q); vr = tuple(reg(c, lo, hi) for c, (lo, hi) in zip(v, ranges))
            errs.append(angle(q, norm(dec(vr))))
        errs.sort(); row.append(f'{errs[len(errs)//2]:.1e} / {errs[-1]:.1e}')
    print(f'{sn:24}' + ''.join(f'{r:>22}' for r in row))
print('(median / max)')
# drift at rest: decode, normalize, re-encode, 1000 times (a body whose step turns it by exactly 0)
print('\nrest drift: rotation after 1000 round trips with zero turn (median / max over 2000 starts)')
for n, ranges, enc, dec in ENC:
    errs = []
    for q0 in sets['random'][:1000] + sets['near 180°'][:1000]:
        v = tuple(reg(c, lo, hi) for c, (lo, hi) in zip(enc(q0), ranges)); start = norm(dec(v)); q = start
        for _ in range(1000):
            q = norm(dec(v)); v = tuple(reg(c, lo, hi) for c, (lo, hi) in zip(enc(q), ranges))
        errs.append(angle(start, norm(dec(v))))
    errs.sort(); print(f'  {n:12} {errs[len(errs)//2]:.1e} / {errs[-1]:.1e}')
