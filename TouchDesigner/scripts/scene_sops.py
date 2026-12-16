"""Script SOP callbacks for the 3D view: line geometry with a Cd colour per point.

sop_static  - floor grid, room box, every object's spline or line (with its shadow on the
              floor), listener cross (cooks when the room, objects or speakers change)
sop_dynamic - lines from every sounding object to every speaker, brighter for louder, and
              each object's influence sphere (three circles at the distance where its
              level falls to Sphere Edge Level); cooks every frame through its Tick parameter
Open polygons render as lines; the constant MAT multiplies by Cd.
"""
import numpy as np


def _line(scriptOp, pts, rgba):
    poly = scriptOp.appendPoly(len(pts), closed=False, addPoints=True)
    for k, p in enumerate(pts):
        pt = poly[k].point
        pt.P = (float(p[0]), float(p[1]), float(p[2]))
        pt.Cd = rgba


def _loop(scriptOp, pts, rgba):
    pts = list(pts) + [pts[0]]
    _line(scriptOp, pts, rgba)


def onSetupParameters(scriptOp):
    return


def onPulse(par):
    return


def onCook(scriptOp):
    s3 = op('scene3d').module
    m = op('spatial').module
    Bp = parent.SoundEngine
    scriptOp.clear()
    scriptOp.pointAttribs.create('Cd')
    if scriptOp.name == 'sop_static':
        static(scriptOp, s3, m, Bp)
    else:
        dynamic(scriptOp, s3, m, Bp)
    return


def static(scriptOp, s3, m, Bp):
    rw, rd, rh = float(Bp.par.Roomw), float(Bp.par.Roomd), float(Bp.par.Roomh)
    # floor grid, 1 m, a little bigger than the room and the path
    objs = m.objects()
    P = np.vstack([o['points'] for o in objs] + [np.zeros((1, 3))])
    reach = float(np.abs(P[:, :2]).max())
    E = max(rw, rd, 2 * reach + 2000) / 2
    n = int(E // 1000) + 1
    zf = -rh / 2
    for k in range(-n, n + 1):
        c = (0.22, 0.24, 0.28, 1.0) if k else (0.32, 0.35, 0.42, 1.0)
        _line(scriptOp, s3.td([[k * 1000, -n * 1000, zf], [k * 1000, n * 1000, zf]]), c)
        _line(scriptOp, s3.td([[-n * 1000, k * 1000, zf], [n * 1000, k * 1000, zf]]), c)
    # room box
    x, y, z = rw / 2, rd / 2, rh / 2
    room_c = (0.62, 0.66, 0.75, 1.0)
    for zz in (-z, z):
        _loop(scriptOp, s3.td([[-x, -y, zz], [x, -y, zz], [x, y, zz], [-x, y, zz]]), room_c)
    for xx, yy in ((-x, -y), (x, -y), (x, y), (-x, y)):
        _line(scriptOp, s3.td([[xx, yy, -z], [xx, yy, z]]), room_c)
    # each object's spline or line (and its shadow on the floor, to read the height)
    for o in objs:
        D = m.path_table(o)['dense']
        if len(D) < 2:
            continue
        r, g, b = o['color']
        _line(scriptOp, s3.td(D), (r, g, b, 1.0))
        F = D.copy()
        F[:, 2] = zf
        _line(scriptOp, s3.td(F), (r * 0.4, g * 0.4, b * 0.4, 1.0))
    # listener: a cross on the floor plane at its height
    L = m.listener()
    a = 400
    w = (1, 1, 1, 1)
    _line(scriptOp, s3.td([L - [a, 0, 0], L + [a, 0, 0]]), w)
    _line(scriptOp, s3.td([L - [0, 0, a], L + [0, 0, a]]), w)
    # the arrow to the front is 3D geometry: arrow_shaft/arrow_head SOPs -> geo_listener


def dynamic(scriptOp, s3, m, Bp):
    c = Bp.op('null_status')
    g = (lambda n, d=0.0: float(c[n][0]) if c is not None and c.chan(n) is not None else d)
    t = g('t')
    ref = max(float(Bp.par.Refdistance), 1.0)
    spk = m.speakers()
    for o in m.objects():
        pos = m.obj_pos(o, t)
        if g('obj_active_%d' % o['index']) > 0.5:
            for s in spk:
                d = max(float(np.linalg.norm(pos - s['pos'])), 1.0)
                db = o['gain_db'] + 20 * np.log10(min(1.0, ref / d))
                k = min(max((db + 36) / 24.0, 0.15), 1.0)   # -36 dB dim .. -12 dB full
                col = (0.75, 0.43, 1.0) if s['type'] == 'subwoofer' else (1.0, 0.59, 0.24)
                _line(scriptOp, s3.td([pos, s['pos']]), (col[0] * k, col[1] * k, col[2] * k, 1.0))
        if o['sphere']:
            R = m.sphere_radius(o)
            a = np.linspace(0, 2 * np.pi, 65)
            ca, sa, z0 = np.cos(a) * R, np.sin(a) * R, np.zeros_like(a)
            r, gg, b = o['color']
            col = (r * 0.55, gg * 0.55, b * 0.55, 1.0)
            for ring in (np.stack([ca, sa, z0], 1), np.stack([ca, z0, sa], 1), np.stack([z0, ca, sa], 1)):
                _line(scriptOp, s3.td(pos + ring), col)
