"""Shared helpers for the live audio scene (module DAT 'spatial', in /project1/SoundEngine and in
AudioEngine.tox, which loads the same file).

Coordinates are millimetres in the ROOM frame, origin at the centre of the room box:
    x = right, y front, z = up.
The Unreal version used cm with X front, Y right, Z up, so room (x, y, z) = UE (Y, X, Z) * 10.

Sound objects: in the main project every object is a Base COMP in SoundEngine/sound_objects
with its own parameters (Label, Audio CHOP, Gain, Mode, Trigger ...) and a 'points' table.
The script DATs 'objects' (one row per object) and 'obj_points' (obj, x, y, z) gather them, and
the same two tables are passed into the TouchEngine, so this module reads them the same way
on both sides. Kinds:
    spline - closed Catmull-Rom loop through its points (starts as a 4-point circle)
    line   - straight back-and-forth movement between its points (starts with 2)
    static - one point that does not move
"""
import math
import numpy as np

SR = 48000

# live values published by the audio engine (read by engine_status.py)
STATUS = {'t': 0.0, 'speakers': [], 'objects': []}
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


OBJ_COLS = ['name', 'label', 'kind', 'file', 'gain_db', 'mode', 'trig', 'stop', 'repeat',
            'lap', 'const', 'r', 'g', 'b', 'sphere', 'phase', 'sphere_db']


def objects():
    """Every sound object as a dict (index is 1-based, in table order), with its points."""
    t = B().op('objects')
    tp = B().op('obj_points')
    pts = {}
    if tp is not None:
        for r in range(1, tp.numRows):
            try:
                pts.setdefault(tp[r, 'obj'].val, []).append(
                    [float(tp[r, 'x'].val), float(tp[r, 'y'].val), float(tp[r, 'z'].val)])
            except Exception:
                pass
    out = []
    if t is None:
        return out
    for r in range(1, t.numRows):
        g = (lambda c, d='': t[r, c].val if t[r, c] is not None else d)
        f = (lambda c, d=0.0: float(g(c)) if g(c) not in ('', None) else d)
        name = g('name')
        P = np.array(pts.get(name, []), dtype=np.float64).reshape(-1, 3)
        out.append(dict(index=len(out) + 1, name=name, label=g('label') or name, kind=g('kind') or 'static',
                        file=g('file'), gain_db=f('gain_db'), mode=g('mode') or 'trigger',
                        trig=int(f('trig')), stop=int(f('stop')), repeat=f('repeat'),
                        lap=max(f('lap', 24.0), 0.1), const=bool(int(f('const'))),
                        color=(f('r', 1.0), f('g', 1.0), f('b', 1.0)), sphere=bool(int(f('sphere'))),
                        phase=f('phase'), sphere_db=f('sphere_db', -20.0),
                        points=P))
    return out


def find_object(name):
    return next((o for o in objects() if o['name'] == name), None)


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


_cache = {}


def path_table(o, M=4096):
    """Positions over one lap of object o, evenly spaced in time, and its drawn curve.

    spline: by default (like Unreal's BP_BirdPath, which moves by spline input key) every
    segment between two points takes the same time; with Constant Speed it is evenly spaced
    along the length. line: out along the points and back, at constant speed."""
    P = o['points']
    key = (o['kind'], P.tobytes(), o['const'])
    c = _cache.get(o['name'])
    if c is None or c['key'] != key:
        if len(P) == 0:
            P = np.zeros((1, 3))
        if o['kind'] == 'spline' and len(P) >= 3:
            D = catmull_closed(P, 64)
            loop = np.vstack([D, D[:1]])
            if o['const']:
                T = _even(loop, M, endpoint=False)
            else:
                T = D
            draw = loop
        elif o['kind'] in ('spline', 'line') and len(P) >= 2:
            there = _even(P, M // 2 + 1, endpoint=True)
            T = np.vstack([there, there[-2:0:-1]])               # out and back
            draw = P.copy()
        else:
            T = P[:1].copy()
            draw = P[:1].copy()
        c = dict(key=key, table=T, dense=draw)
        _cache[o['name']] = c
    return c


def _even(curve, M, endpoint):
    """M samples evenly spaced along the polyline `curve`."""
    seg = np.linalg.norm(np.diff(curve, axis=0), axis=1)
    s = np.concatenate([[0.0], np.cumsum(seg)])
    L = s[-1] if s[-1] > 0 else 1.0
    su = np.linspace(0.0, L, M, endpoint=endpoint)
    return np.stack([np.interp(su, s, curve[:, k]) for k in range(3)], axis=1)


def obj_pos(o, t):
    """Object position(s) at time(s) t seconds (one lap takes o['lap'] seconds)."""
    T = path_table(o)['table']
    M = len(T)
    t = np.asarray(t, dtype=np.float64)
    if M == 1:
        return np.broadcast_to(T[0], t.shape + (3,)).copy()
    f = np.mod(t / o['lap'] + o.get('phase', 0.0), 1.0) * M
    fl = np.floor(f)
    i0 = fl.astype(np.int64) % M
    fr = (f - fl)[..., None]
    return T[i0] * (1 - fr) + T[(i0 + 1) % M] * fr


def sphere_radius(o):
    """Distance (mm) at which the object's level falls to its Sphere Edge Level (dB): the
    inverse-distance law, with full level inside the Full-Level Distance."""
    ref = max(float(B().par.Refdistance), 1.0)
    return ref * 10 ** ((o['gain_db'] - o.get('sphere_db', -20.0)) / 20.0)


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


# ---------------------------------------------------------------- sound objects (main project)

PALETTE = [(0.27, 0.75, 0.92), (0.55, 0.85, 0.35), (0.95, 0.45, 0.75), (0.95, 0.80, 0.30),
           (0.60, 0.55, 1.00), (0.35, 0.90, 0.75), (1.00, 0.55, 0.35)]
KIND_BASE = {'spline': 'Spline', 'line': 'Line', 'static': 'Object'}


def objects_comp():
    return B().op('sound_objects')


def obj_comp(name):
    oc = objects_comp()
    return oc.op(name) if oc is not None and name else None


def object_comps():
    """The object COMPs in creation order."""
    oc = objects_comp()
    if oc is None:
        return []
    cs = [c for c in oc.children if c.isCOMP and hasattr(c.par, 'Kind')]
    return sorted(cs, key=lambda c: (int(c.par.Order), c.name))


def selected_comp():
    cs = object_comps()
    i = int(B().par.Selobject)
    return cs[i - 1] if 1 <= i <= len(cs) else None


def _pt_table(comp):
    return comp.op('points') if comp is not None else None


def setup_object(c, kind, label, color, order):
    """Give a Base COMP the sound-object parameters and a points table."""
    pg = next((p for p in c.customPages if p.name == 'Sound Object'), None) or c.appendCustomPage('Sound Object')
    if not hasattr(c.par, 'Label'):
        pg.appendStr('Label', label='Label')
        k = pg.appendMenu('Kind', label='Kind')[0]
        k.menuNames = ['spline', 'line', 'static']
        k.menuLabels = ['Spline (loop)', 'Line (back and forth)', 'Static']
        k.readOnly = True
        pg.appendCHOP('Audio', label='Audio CHOP (Audio File In)')
        g = pg.appendFloat('Gain', label='Gain (dB)')[0]
        g.normMin, g.normMax, g.default = -40, 12, 0
        m = pg.appendMenu('Mode', label='Mode')[0]
        m.menuNames = ['trigger', 'loop']
        m.menuLabels = ['Trigger (one shot per pulse)', 'Loop (Trigger restarts, Stop stops)']
        pg.appendPulse('Trigger', label='Trigger')
        pg.appendPulse('Stop', label='Stop')
        r = pg.appendFloat('Repeat', label='Auto Repeat (s, 0 = off)')[0]
        r.normMin, r.normMax = 0, 10
        lp = pg.appendFloat('Lapseconds', label='Lap (s)')[0]
        lp.normMin, lp.normMax, lp.default = 1, 120, 24
        pg.appendToggle('Constantspeed', label='Constant Speed (spline)')
        pg.appendRGB('Color', label='Colour')
        pg.appendToggle('Sphere', label='Show Influence Sphere')
    if not hasattr(c.par, 'Phase'):
        ph = pg.appendFloat('Phase', label='Start Offset (0-1 of a lap)')[0]
        ph.normMin, ph.normMax, ph.min, ph.max, ph.clampMin, ph.clampMax = 0, 1, 0, 1, True, True
        names = ['Label', 'Kind', 'Audio', 'Gain', 'Mode', 'Trigger', 'Stop', 'Repeat', 'Lapseconds',
                 'Phase', 'Constantspeed', 'Color', 'Sphere']
        pg.sort(*[n for n in names if hasattr(c.par, n) or hasattr(c.par, n + 'r')])
    if not hasattr(c.par, 'Spherelevel'):
        sl = pg.appendFloat('Spherelevel', label='Sphere Edge Level (dB)')[0]
        sl.normMin, sl.normMax, sl.default = -60, 0, -20
        sl.val = -20
    if not hasattr(c.par, 'Trigcount'):
        ip = c.appendCustomPage('Internal')
        for n in ('Trigcount', 'Stopcount', 'Order'):
            p = ip.appendInt(n, label=n)[0]
            p.readOnly = n != 'Order'
    c.par.Label = label
    c.par.Kind = kind
    c.par.Lapseconds = 24          # new parameters start at 0 unless set
    c.par.Gain = 0
    c.par.Repeat = 0
    c.par.Phase = 0
    c.par.Colorr, c.par.Colorg, c.par.Colorb = color
    c.par.Order = order
    c.par.Sphere = True
    t = c.op('points') or c.create(tableDAT, 'points')
    t.clear()
    t.appendRow(['x', 'y', 'z'])
    return t


def add_object(kind, name=None, label=None, points=None):
    """Create a sound object; returns its COMP and selects it."""
    oc = objects_comp()
    base = KIND_BASE[kind]
    if name is None:
        n = 1
        while oc.op('%s%d' % (base, n)):
            n += 1
        name = '%s%d' % (base, n)
    cs = object_comps()
    order = (max(int(c.par.Order) for c in cs) + 1) if cs else 1
    c = oc.create(baseCOMP, name)
    c.nodeX, c.nodeY = 200 * (len(cs) % 6), -200 * (len(cs) // 6)
    t = setup_object(c, kind, label or name, PALETTE[len(cs) % len(PALETTE)], order)
    if points is None:
        R = 3000
        points = {'spline': [(R, 0, 0), (0, R, 0), (-R, 0, 0), (0, -R, 0)],   # a circle
                  'line': [(-R, 0, 0), (R, 0, 0)],
                  'static': [(0, R, 0)]}[kind]
    for p in points:
        t.appendRow([int(round(v)) for v in p])
    if kind == 'static':
        c.par.Mode = 'loop'
    b = B()
    b.par.Selobject = len(object_comps())
    b.par.Selpoint = 1
    b.par.Selspeaker = 0
    return c


def _trash_dir():
    import os
    d = os.path.join(project.folder, 'Backup', 'removed_objects')   # git-ignored
    os.makedirs(d, exist_ok=True)
    return d


def remove_object(confirm=True):
    """Remove the selected object, after a confirm box. It is saved as a .tox in
    Backup/removed_objects first, so Ctrl+Z or Undo Remove Object brings it back."""
    import os
    import time
    c = selected_comp()
    if c is None:
        return
    label = c.par.Label.eval() or c.name
    if confirm and ui.messageBox('Remove sound object',
                                 'Remove "%s"?\n\nCtrl+Z or Undo Remove Object brings it back.' % label,
                                 buttons=['Cancel', 'Remove']) != 1:
        return
    path = os.path.join(_trash_dir(), '%s_%s.tox' % (time.strftime('%Y%m%d_%H%M%S'), c.name)).replace('\\', '/')
    info = {'name': c.name, 'path': path, 'x': c.nodeX, 'y': c.nodeY}
    c.save(path)
    ui.undo.startBlock('Remove sound object %s' % label)
    ui.undo.addCallback(_undo_remove, info)
    ui.undo.endBlock()
    c.destroy()
    B().par.Selobject = 0
    B().par.Selpoint = 0


def _undo_remove(isUndo, info):
    import os
    oc = objects_comp()
    if isUndo:
        if oc.op(info['name']) is not None:          # already brought back with Undo Remove Object
            return
        path = info['path']
        if not os.path.exists(path):
            path = path[:-4] + '.restored'
        if os.path.exists(path):
            restore_object(path, info.get('x', 0), info.get('y', 0))
    elif oc.op(info['name']) is not None:            # redo: remove it again
        oc.op(info['name']).destroy()


def restore_object(path=None, x=0, y=0):
    """Load a removed object back (the latest one in Backup/removed_objects if no path)."""
    import os
    import glob
    if path is None:
        files = sorted(glob.glob(os.path.join(_trash_dir(), '*.tox')))
        if not files:
            return None
        path = files[-1]
    oc = objects_comp()
    tmp = None
    if not path.endswith('.tox'):                  # loadTox wants a .tox name
        tmp = path + '.tox'
        os.replace(path, tmp)
        path = tmp
    c = oc.loadTox(path)
    c.nodeX, c.nodeY = x, y
    names = [o.name for o in object_comps()]
    B().par.Selobject = names.index(c.name) + 1 if c.name in names else 0
    if path.endswith('.tox') and os.path.exists(path):
        os.replace(path, path[:-4] + '.restored')          # so the next undo takes the one before
    return c


def selected_label():
    """'Label (COMP name)' of the selected object, for Selected Object Name."""
    c = selected_comp()
    if c is None:
        return ''
    lab = c.par.Label.eval() or c.name
    return lab if lab == c.name else '%s  (%s)' % (lab, c.name)


def label_changed(par):
    """Rename the object COMP after its Label (a legal, unique operator name)."""
    c = par.owner
    want = tdu.legalName(par.eval() or '') or c.name
    if want == c.name:
        return
    name, n = want, 2
    while c.parent().op(name) is not None and c.parent().op(name) != c:
        name, n = '%s%d' % (want, n), n + 1
    c.name = name


def trigger_selected(stop=False):
    c = selected_comp()
    if c is not None:
        (c.par.Stop if stop else c.par.Trigger).pulse()


def count_pulse(par):
    """Parameter Execute on the object COMPs: Trigger / Stop bump a counter the engine watches."""
    c = par.owner
    if par.name == 'Trigger':
        c.par.Trigcount = int(c.par.Trigcount) + 1
    elif par.name == 'Stop':
        c.par.Stopcount = int(c.par.Stopcount) + 1


def add_point():
    b = B()
    c = selected_comp()
    t = _pt_table(c)
    if t is None or c.par.Kind.eval() == 'static':
        return
    P = np.array([[float(t[r, k].val) for k in ('x', 'y', 'z')] for r in range(1, t.numRows)]).reshape(-1, 3)
    n = len(P)
    i = int(b.par.Selpoint) - 1
    if not (0 <= i < n):
        i = n - 1
    if c.par.Kind.eval() == 'spline' and n >= 3:
        mid = catmull_closed(P, 2)[2 * i + 1]   # the spline half way between point i and i+1
    elif i + 1 < n:
        mid = (P[i] + P[i + 1]) / 2
    else:                                       # after the last point of a line: extend it
        mid = P[i] + (P[i] - P[i - 1] if n > 1 else np.array([1000.0, 0, 0]))
    t.insertRow([int(round(v)) for v in mid], i + 2)
    b.par.Selpoint = i + 2
    b.par.Selspeaker = 0


def remove_point():
    b = B()
    c = selected_comp()
    t = _pt_table(c)
    if t is None:
        return
    keep = {'spline': 3, 'line': 2, 'static': 1}[c.par.Kind.eval()]
    i = int(b.par.Selpoint)
    if 1 <= i < t.numRows and t.numRows - 1 > keep:
        t.deleteRow(i)
        b.par.Selpoint = 0


def move_item(kind, row, pos):
    b = B()
    if kind == 'spk':
        if locked():
            return
        _set_row(b.op('speakers'), row, pos)
    else:
        name, r = row
        t = _pt_table(obj_comp(name))
        if t is not None and 1 <= r < t.numRows:
            _set_row(t, r, pos)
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
        p = _pt_table(selected_comp())
        j = int(b.par.Selpoint)
        if p is not None and 1 <= j < p.numRows:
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
    p = _pt_table(selected_comp())
    if p is not None and 1 <= j < p.numRows:
        _set_row(p, j, (float(b.par.Ptpos1), float(b.par.Ptpos2), float(b.par.Ptpos3)))


LOCKABLE = ['Roomw', 'Roomd', 'Roomh', 'Cornerinset', 'Snapcorners',
            'Addtype', 'Addspeaker', 'Removespeaker', 'Spkname', 'Spktype', 'Spkpos']


def apply_lock():
    b = B()
    on = locked()
    for name in LOCKABLE:
        for p in b.pars(name + '*'):
            p.readOnly = on
