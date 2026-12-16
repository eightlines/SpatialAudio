"""Script SOP callbacks for the 3D view: line geometry with a Cd colour per point.

sop_static  - floor grid, room box, the spline, listener cross (cooks when the room,
              path or speakers change)
sop_dynamic - lines from the bird to every speaker, brighter for louder (cooks every
              frame through its Tick parameter)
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
    P = m.points()
    reach = float(np.abs(P[:, :2]).max()) if len(P) else 0.0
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
    # spline (and its shadow on the floor, to read the height)
    D = m.path_table()['dense']
    if len(D) > 1:
        _loop(scriptOp, s3.td(D), (0.27, 0.75, 0.92, 1.0))
        F = D.copy()
        F[:, 2] = zf
        _loop(scriptOp, s3.td(F), (0.12, 0.30, 0.38, 1.0))
    # listener: a cross on the floor plane at its height
    L = m.listener()
    a = 400
    w = (1, 1, 1, 1)
    _line(scriptOp, s3.td([L - [a, 0, 0], L + [a, 0, 0]]), w)
    _line(scriptOp, s3.td([L - [0, 0, a], L + [0, 0, a]]), w)
    # the arrow to the front is 3D geometry: arrow_shaft/arrow_head SOPs -> geo_listener


def dynamic(scriptOp, s3, m, Bp):
    c = Bp.op('null_status')
    if c is None or c.chan('bird_x') is None:
        return
    bird = np.array([c['bird_x'][0], c['bird_y'][0], c['bird_z'][0]])
    for i, s in enumerate(m.speakers()):
        gch = c.chan('gain_%d' % (i + 1))
        g = float(gch[0]) if gch is not None else -40.0
        k = min(max((g + 36) / 24.0, 0.15), 1.0)   # -36 dB dim .. -12 dB full
        col = (0.75, 0.43, 1.0) if s['type'] == 'subwoofer' else (1.0, 0.59, 0.24)
        _line(scriptOp, s3.td([bird, s['pos']]), (col[0] * k, col[1] * k, col[2] * k, 1.0))
