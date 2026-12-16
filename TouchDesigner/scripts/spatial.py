"""Shared helpers for the live bird loop (module DAT 'spatial' inside /project1/SoundEngine).

Coordinates are millimetres in the ROOM frame, origin at the centre of the room box:
    x = right, y = front, z = up.
The Unreal version used cm with X front, Y right, Z up, so room (x, y, z) = UE (Y, X, Z) * 10.

Everything that more than one DAT needs lives here: reading the tables, the closed
Catmull-Rom spline and its arc-length table, the three editor views, the table edits
behind the custom-parameter pulses, and the live STATUS the audio engine publishes for
the editor view.
"""
import math
import numpy as np

SR = 48000

# live values published by the audio engine (read by the view)
STATUS = {'t': 0.0, 'bird': np.zeros(3), 'speakers': [], 'calling': 0.0, 'nextcall': 0.0}
# guards parameter callbacks while code writes the inspector parameters itself
SYNC = {'busy': False}

CORNER_NAMES = ['FL_floor', 'FR_floor', 'BR_floor', 'BL_floor',
                'FL_ceiling', 'FR_ceiling', 'BR_ceiling', 'BL_ceiling']

# the Unreal BP_BirdPath spline: its 20 points (radius 11 m, +-3.8 m, warped), in room mm
DEFAULT_PATH = [
    (0, 11000, 2726), (3894, 11985, 3761), (7572, 10423, 3360), (9394, 6825, 1676),
    (9355, 3040, -649), (9020, 0, -2726), (9355, -3040, -3761), (9394, -6825, -3360),
    (7572, -10423, -1676), (3894, -11985, 649), (0, -11000, 2726), (-2904, -8938, 3761),
    (-5359, -7376, 3360), (-8404, -6106, 1676), (-11568, -3759, -649), (-12980, 0, -2726),
    (-11568, 3759, -3761), (-8404, 6106, -3360), (-5359, 7376, -1676), (-2904, 8938, 649),
]


def B():
    return me.parent()


# ---------------------------------------------------------------- tables

def speakers():
    t = B().op('speakers')
    out = []
    if t.numRows < 2:
        return out
    head = [c.val for c in t.row(0)]
    col = {h: i for i, h in enumerate(head)}
    for r in range(1, t.numRows):
        row = [c.val for c in t.row(r)]
        try:
            pos = np.array([float(row[col['x']]), float(row[col['y']]), float(row[col['z']])])
        except Exception:
            continue
        name = row[col['name']] if 'name' in col and col['name'] < len(row) else 'S%d' % r
        kind = row[col['type']] if 'type' in col and col['type'] < len(row) else 'fullrange'
        out.append({'row': r, 'index': len(out) + 1, 'name': name, 'type': kind or 'fullrange', 'pos': pos})
    return out


def points():
    t = B().op('path_points')
    pts = []
    for r in range(1, t.numRows):
        try:
            pts.append([float(t[r, 'x'].val), float(t[r, 'y'].val), float(t[r, 'z'].val)])
        except Exception:
            pass
    return np.array(pts, dtype=np.float64).reshape(-1, 3)


def listener():
    b = B()
    return np.array([float(b.par.Listenerpos1), float(b.par.Listenerpos2), float(b.par.Listenerpos3)])


def chan_name(i, name):
    clean = ''.join(ch if ch.isalnum() else '_' for ch in name) or 'spk'
    return 'spk%02d_%s' % (i + 1, clean)


# ---------------------------------------------------------------- spline

def catmull_closed(P, per_seg=32):
    n = len(P)
    if n < 2:
        return P.copy()
    u = np.linspace(0.0, 1.0, per_seg, endpoint=False)[:, None]
    segs = []
    for i in range(n):
        p0, p1, p2, p3 = P[(i - 1) % n], P[i], P[(i + 1) % n], P[(i + 2) % n]
        a = 2 * p1
        b = p2 - p0
        c = 2 * p0 - 5 * p1 + 4 * p2 - p3
        d = -p0 + 3 * p1 - 3 * p2 + p3
        segs.append(0.5 * (a + b * u + c * u ** 2 + d * u ** 3))
    return np.concatenate(segs)


_cache = {'key': None}


def path_table(M=4096):
    """Positions over one lap, evenly spaced in time.

    Default (like Unreal's BP_BirdPath, which moves by spline input key): every segment
    between two points takes the same time, so the bird speeds up where the points are
    far apart and slows down where they are close. With Constant Speed on, the table is
    evenly spaced along the spline's length instead."""
    P = points()
    const = bool(B().par.Constantspeed)
    key = (P.tobytes(), const)
    if _cache['key'] != key:
        if len(P) == 0:
            P = np.zeros((1, 3))
        D = catmull_closed(P, 64)
        if const:
            loop = np.vstack([D, D[:1]])
            seg = np.linalg.norm(np.diff(loop, axis=0), axis=1)
            s = np.concatenate([[0.0], np.cumsum(seg)])
            L = s[-1] if s[-1] > 0 else 1.0
            su = np.linspace(0.0, L, M, endpoint=False)
            T = np.stack([np.interp(su, s, loop[:, k]) for k in range(3)], axis=1)
        else:
            T = D
        _cache.update(key=key, table=T, dense=D)
    return _cache


def bird_at(t, lap):
    """Bird position(s) at time(s) t seconds; one lap of the spline takes `lap` seconds."""
    T = path_table()['table']
    M = len(T)
    f = np.mod(np.asarray(t, dtype=np.float64) / lap, 1.0) * M
    fl = np.floor(f)
    i0 = fl.astype(np.int64) % M
    fr = (f - fl)[..., None]
    return T[i0] * (1 - fr) + T[(i0 + 1) % M] * fr


# ---------------------------------------------------------------- editor views

W, H = 1800, 1000


def views():
    b = B()
    E = max(float(b.par.Viewextent), 1000.0)
    Ez = max(float(b.par.Roomh) / 2 * 1.3, 1000.0)
    s_plan = (500 - 40) / E
    s_el = min((400 - 30) / E, (165 - 28) / Ez)
    return [
        dict(name='plan', title='PLAN  (from above: x right, y front)', rect=(0, 0, 1000, 1000),
             ax=(0, 1), s=s_plan, c=(500, 500)),
        dict(name='front', title='FRONT  (from behind the listener: x right, z up)', rect=(1000, 0, 800, 330),
             ax=(0, 2), s=s_el, c=(400, 175)),
        dict(name='side', title='SIDE  (from the right: y front, z up)', rect=(1000, 330, 800, 330),
             ax=(1, 2), s=s_el, c=(400, 175)),
    ]


def to_px(v, p):
    """World point(s) -> local pixel coords of view v (y down)."""
    p = np.asarray(p, dtype=np.float64)
    x = v['c'][0] + v['s'] * p[..., v['ax'][0]]
    y = v['c'][1] - v['s'] * p[..., v['ax'][1]]
    return x, y


def from_px(v, lx, ly):
    return (lx - v['c'][0]) / v['s'], (v['c'][1] - ly) / v['s']


def view_at(px, py):
    for v in views():
        x0, y0, w, h = v['rect']
        if x0 <= px < x0 + w and y0 <= py < y0 + h:
            return v, px - x0, py - y0
    return None, 0, 0


# ---------------------------------------------------------------- edits

def locked():
    return bool(B().par.Lockspeakers)


def _set_row(table, row, pos):
    for k, c in enumerate(('x', 'y', 'z')):
        table[row, c] = int(round(pos[k]))


def corner_positions():
    b = B()
    w, d, h = float(b.par.Roomw) / 2, float(b.par.Roomd) / 2, float(b.par.Roomh) / 2
    ins = float(b.par.Cornerinset)
    x, y, z = w - ins, d - ins, h - ins
    plan = [(-x, y), (x, y), (x, -y), (-x, -y)]
    return [(px, py, -z) for px, py in plan] + [(px, py, z) for px, py in plan]


def snap_corners():
    """Move the first 8 full-range speakers to the room corners (adding any that are missing)."""
    if locked():
        return
    t = B().op('speakers')
    full = [s for s in speakers() if s['type'] != 'subwoofer']
    for i, pos in enumerate(corner_positions()):
        if i < len(full):
            _set_row(t, full[i]['row'], pos)
        else:
            t.appendRow([CORNER_NAMES[i], 'fullrange'] + [int(round(c)) for c in pos])
    load_inspector()


def add_speaker():
    if locked():
        return
    b = B()
    t = b.op('speakers')
    kind = b.par.Addtype.eval()
    d, h = float(b.par.Roomd) / 2, float(b.par.Roomh) / 2
    n = t.numRows
    if kind == 'subwoofer':
        name, pos = 'Sub%d' % n, (0, d - 500, -h + 250)
    else:
        name, pos = 'S%d' % n, (0, d, 0)
    t.appendRow([name, kind] + [int(c) for c in pos])
    b.par.Selspeaker = t.numRows - 1
    b.par.Selpoint = 0


def remove_speaker():
    if locked():
        return
    b = B()
    i = int(b.par.Selspeaker)
    t = b.op('speakers')
    if 1 <= i < t.numRows:
        t.deleteRow(i)
        b.par.Selspeaker = 0


def reset_speakers():
    if locked():
        return
    t = B().op('speakers')
    t.clear()
    t.appendRow(['name', 'type', 'x', 'y', 'z'])
    snap_corners()


def add_point():
    b = B()
    t = b.op('path_points')
    P = points()
    n = len(P)
    i = int(b.par.Selpoint) - 1
    if n == 0:
        t.appendRow([0, 0, 0])
        return
    if not (0 <= i < n):
        i = n - 1
    mid = catmull_closed(P, 2)[2 * i + 1]   # the spline half way between point i and i+1
    t.insertRow([int(round(c)) for c in mid], i + 2)
    b.par.Selpoint = i + 2
    b.par.Selspeaker = 0


def remove_point():
    b = B()
    t = b.op('path_points')
    i = int(b.par.Selpoint)
    if 1 <= i < t.numRows and t.numRows > 4:   # keep at least 3 points
        t.deleteRow(i)
        b.par.Selpoint = 0


def reset_path():
    t = B().op('path_points')
    t.clear()
    t.appendRow(['x', 'y', 'z'])
    for p in DEFAULT_PATH:
        t.appendRow(list(p))
    B().par.Selpoint = 0


def move_item(kind, row, pos):
    b = B()
    if kind == 'spk':
        if locked():
            return
        _set_row(b.op('speakers'), row, pos)
    else:
        _set_row(b.op('path_points'), row, pos)
    load_inspector()


def load_inspector():
    """Copy the selected speaker / point into the inspector parameters."""
    b = B()
    SYNC['busy'] = True
    try:
        t = b.op('speakers')
        i = int(b.par.Selspeaker)
        if 1 <= i < t.numRows:
            b.par.Spkname = t[i, 'name'].val
            b.par.Spktype = t[i, 'type'].val or 'fullrange'
            b.par.Spkpos1 = float(t[i, 'x'].val)
            b.par.Spkpos2 = float(t[i, 'y'].val)
            b.par.Spkpos3 = float(t[i, 'z'].val)
        p = b.op('path_points')
        j = int(b.par.Selpoint)
        if 1 <= j < p.numRows:
            b.par.Ptpos1 = float(p[j, 'x'].val)
            b.par.Ptpos2 = float(p[j, 'y'].val)
            b.par.Ptpos3 = float(p[j, 'z'].val)
    finally:
        SYNC['busy'] = False


def write_speaker_from_pars():
    b = B()
    i = int(b.par.Selspeaker)
    t = b.op('speakers')
    if not (1 <= i < t.numRows):
        return
    if locked():
        load_inspector()   # put the values back
        return
    t[i, 'name'] = b.par.Spkname.eval() or t[i, 'name'].val
    t[i, 'type'] = b.par.Spktype.eval()
    _set_row(t, i, (float(b.par.Spkpos1), float(b.par.Spkpos2), float(b.par.Spkpos3)))


def write_point_from_pars():
    b = B()
    j = int(b.par.Selpoint)
    p = b.op('path_points')
    if 1 <= j < p.numRows:
        _set_row(p, j, (float(b.par.Ptpos1), float(b.par.Ptpos2), float(b.par.Ptpos3)))


LOCKABLE = ['Roomw', 'Roomd', 'Roomh', 'Cornerinset', 'Snapcorners', 'Resetspeakers',
            'Addtype', 'Addspeaker', 'Removespeaker', 'Spkname', 'Spktype', 'Spkpos']


def apply_lock():
    b = B()
    on = locked()
    for name in LOCKABLE:
        for p in b.pars(name + '*'):
            p.readOnly = on
