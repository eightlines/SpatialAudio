"""Panel Execute callbacks on the 'viewer3d' container.

Right mouse drag  orbit the camera round the centre of the room
Wheel             zoom (camera distance)
Left click        select a path point or speaker (nearest on screen)
Left drag         move it across the horizontal plane at its height
Shift + left drag move it up or down
Speakers only move while Lock Speakers + Room is off. Moves snap to Drag Snap (mm).
"""
import numpy as np

PICK_PX = 18
ST = {'orbit': None, 'item': None}


def _px(panel):
    s3 = op('scene3d').module
    return float(panel.panel.u) * s3.W, (1.0 - float(panel.panel.v)) * s3.H


def _pick(px, py):
    s3 = op('scene3d').module
    m = op('spatial').module
    hits = []
    spk = m.speakers()
    if spk:
        x, y, z = s3.project(s3.td(np.array([s['pos'] for s in spk])))
        for k, s in enumerate(spk):
            d = float(np.hypot(x[k] - px, y[k] - py))
            if z[k] > 0 and d < PICK_PX:
                hits.append((d, z[k], ('spk', s['row'])))
    P = m.points()
    if len(P):
        x, y, z = s3.project(s3.td(P))
        for k in range(len(P)):
            d = float(np.hypot(x[k] - px, y[k] - py))
            if z[k] > 0 and d < PICK_PX:
                hits.append((d, z[k], ('pt', k + 1)))
    if not hits:
        return None
    hits.sort(key=lambda h: (round(h[0] / 4), h[1]))   # nearest on screen, then nearest to camera
    return hits[0][2]


def onOffToOn(panelValue):
    Bp = parent.Bird
    panel = panelValue.owner
    name = panelValue.name
    if name == 'rselect':
        ST['orbit'] = (float(panel.panel.u), float(panel.panel.v), float(Bp.par.Orbitaz), float(Bp.par.Orbitel))
    elif name == 'lselect':
        px, py = _px(panel)
        item = _pick(px, py)
        ST['item'] = item
        if item is None:
            return
        kind, row = item
        if kind == 'spk':
            Bp.par.Selspeaker = row
            Bp.par.Selpoint = 0
        else:
            Bp.par.Selpoint = row
            Bp.par.Selspeaker = 0
    return


def onOnToOff(panelValue):
    if panelValue.name == 'rselect':
        ST['orbit'] = None
    elif panelValue.name == 'lselect':
        ST['item'] = None
    return


def onValueChange(panelValue, prev):
    Bp = parent.Bird
    panel = panelValue.owner
    name = panelValue.name
    if name == 'wheel':
        v = float(panelValue.val)
        if v:
            d = float(Bp.par.Orbitdist) * (0.9 if v > 0 else 1.1)
            Bp.par.Orbitdist = min(max(d, 3.0), 150.0)
        return
    if name not in ('u', 'v'):
        return
    if ST['orbit'] is not None and panel.panel.rselect:
        u0, v0, az0, el0 = ST['orbit']
        Bp.par.Orbitaz = az0 - (float(panel.panel.u) - u0) * 270.0
        Bp.par.Orbitel = min(max(el0 - (float(panel.panel.v) - v0) * 150.0, -85.0), 89.0)
        return
    if ST['item'] is not None and panel.panel.lselect:
        drag(panel)
    return


def drag(panel):
    Bp = parent.Bird
    s3 = op('scene3d').module
    m = op('spatial').module
    kind, row = ST['item']
    if kind == 'spk' and m.locked():
        return
    table = Bp.op('speakers' if kind == 'spk' else 'path_points')
    pos = np.array([float(table[row, c].val) for c in ('x', 'y', 'z')])
    q = s3.td(pos)
    px, py = _px(panel)
    if panel.panel.shift:
        E, f, r, u, th, tv = s3.basis()
        n = np.array([f[0], 0.0, f[2]])
        if np.linalg.norm(n) < 1e-6:
            return
        hit = s3.hit_plane(px, py, q, n / np.linalg.norm(n))
        if hit is None:
            return
        new = pos.copy()
        new[2] = s3.room(hit)[2]
    else:
        hit = s3.hit_plane(px, py, q, np.array([0.0, 1.0, 0.0]))
        if hit is None:
            return
        new = s3.room(hit)
        new[2] = pos[2]
    snap = max(float(Bp.par.Snap), 1.0)
    new = np.round(new / snap) * snap
    if panel.panel.shift:          # only the dragged axes snap; the others keep their value
        new[:2] = pos[:2]
    else:
        new[2] = pos[2]
    m.move_item(kind, row, list(new))


def onWhileOn(panelValue):
    return
