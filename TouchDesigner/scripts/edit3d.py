"""Panel Execute callbacks on the SoundEngine container itself (3D view).

The SoundEngine container shows the view as its background (out1) and is the mouse area.
In Perform View 4-up, a click works in the pane it lands in, with that pane's camera.

(Right drag orbit and wheel zoom are in orbit3d.py, from a Mouse In CHOP.)
Left click        select a point of a sound object (a static object is its own point)
                  or a speaker (nearest on screen); on empty
                  background a left drag orbits the view, like right drag, or pans
                  it in a Top/Front/Left view or pane (right drag returns to orbiting)
Left drag         move it across the horizontal plane at its height (in a level view
                  such as Front or Left: across and up/down in the view plane)
Shift + left drag move it up or down
Speakers only move while Lock Speakers + Room is off. Moves snap to Drag Snap (mm).
"""
import numpy as np

PICK_PX = 18
ST = {'item': None, 'pan': None, 'view': None}


def _shift():
    k = parent.SoundEngine.op('keys3d')        # Keyboard In CHOP: panels don't report Shift reliably
    return k is not None and (k['klshift'] > 0 or k['krshift'] > 0)


def _px(panel):
    s3 = op('scene3d').module
    return float(panel.panel.u) * s3.W, (1.0 - float(panel.panel.v)) * s3.H


def _pick(px, py, v=None):
    s3 = op('scene3d').module
    m = op('spatial').module
    hits = []
    spk = m.speakers()
    if spk:
        x, y, z = s3.project(s3.td(np.array([s['pos'] for s in spk])), v)
        for k, s in enumerate(spk):
            d = float(np.hypot(x[k] - px, y[k] - py))
            if z[k] > 0 and d < PICK_PX:
                hits.append((d, z[k], ('spk', s['row'])))
    for o in m.objects():                      # every point of every object (a static object is one point)
        P = o['points']
        if not len(P):
            continue
        x, y, z = s3.project(s3.td(P), v)
        for k in range(len(P)):
            d = float(np.hypot(x[k] - px, y[k] - py))
            if z[k] > 0 and d < PICK_PX:
                hits.append((d, z[k], ('pt', (o['name'], k + 1))))
    if not hits:
        return None
    hits.sort(key=lambda h: (round(h[0] / 4), h[1]))   # nearest on screen, then nearest to camera
    return hits[0][2]


def onOffToOn(panelValue):
    Bp = parent.SoundEngine
    panel = panelValue.owner
    name = panelValue.name
    if name == 'lselect':
        s3 = op('scene3d').module
        px, py = _px(panel)
        v = s3.view_at(px, py)
        ST['view'] = v
        item = _pick(px, py, v)
        ST['item'] = item
        if item is None:
            # empty background: in a Top/Front/Left view or pane a left drag pans, else it orbits
            if v['name']:
                E, f, r, u, th, tv = s3.basis(v)
                ST['pan'] = (float(panel.panel.u), float(panel.panel.v),
                             np.array([float(Bp.par.Panx), float(Bp.par.Pany), float(Bp.par.Panz)]),
                             r, u, s3.m_per_px(v))
            else:
                op('orbit3d').module.start_orbit()
            return
        kind, row = item
        if kind == 'spk':
            Bp.par.Selspeaker = row
            Bp.par.Selpoint = 0
        else:
            m = op('spatial').module
            names = [c.name for c in m.object_comps()]
            Bp.par.Selspeaker = 0
            Bp.par.Selobject = names.index(row[0]) + 1
            Bp.par.Selpoint = row[1]
    return


def onOnToOff(panelValue):
    if panelValue.name == 'lselect':
        ST['item'] = None
        ST['pan'] = None
    return


def onValueChange(panelValue, prev):
    Bp = parent.SoundEngine
    panel = panelValue.owner
    name = panelValue.name
    if name not in ('u', 'v'):
        return
    if ST['pan'] is not None and panel.panel.lselect:
        s3 = op('scene3d').module
        u0, v0, p0, r, up, mpp = ST['pan']
        dx = (float(panel.panel.u) - u0) * s3.W * mpp       # metres the mouse moved on screen
        dy = (float(panel.panel.v) - v0) * s3.H * mpp
        p = p0 - r * dx - up * dy                           # the scene follows the mouse
        Bp.par.Panx, Bp.par.Pany, Bp.par.Panz = float(p[0]), float(p[1]), float(p[2])
        return
    if ST['item'] is not None and panel.panel.lselect:
        drag(panel)
    return


def drag(panel):
    Bp = parent.SoundEngine
    s3 = op('scene3d').module
    m = op('spatial').module
    kind, row = ST['item']
    if kind == 'spk' and m.locked():
        return
    if kind == 'spk':
        table, r = Bp.op('speakers'), row
    else:
        table, r = m.obj_comp(row[0]).op('points'), row[1]
    pos = np.array([float(table[r, c].val) for c in ('x', 'y', 'z')])
    q = s3.td(pos)
    px, py = _px(panel)
    v = ST['view']
    E, f, r, u, th, tv = s3.basis(v)
    snap = max(float(Bp.par.Snap), 1.0)
    side_on = abs(f[1]) < 0.3      # looking (nearly) level, e.g. the Front and Left views
    if side_on and not _shift():
        # drag in the view plane: across and up/down; the depth axis keeps its value
        hit = s3.hit_plane(px, py, q, f, v)
        if hit is None:
            return
        new = np.round(s3.room(hit) / snap) * snap
        depth = 1 if abs(f[2]) >= abs(f[0]) else 0    # room y (TD z) or room x is the depth axis
        new[depth] = pos[depth]
    elif _shift():
        n = np.array([f[0], 0.0, f[2]])
        if np.linalg.norm(n) < 1e-6:
            return
        hit = s3.hit_plane(px, py, q, n / np.linalg.norm(n), v)
        if hit is None:
            return
        new = pos.copy()
        new[2] = np.round(s3.room(hit)[2] / snap) * snap   # only height moves and snaps
    else:
        hit = s3.hit_plane(px, py, q, np.array([0.0, 1.0, 0.0]), v)
        if hit is None:
            return
        new = np.round(s3.room(hit) / snap) * snap
        new[2] = pos[2]                                    # height keeps its value
    m.move_item(kind, row, list(new))


def onWhileOn(panelValue):
    return
