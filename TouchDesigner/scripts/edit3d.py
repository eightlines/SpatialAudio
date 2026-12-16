"""Panel Execute callbacks on the SoundEngine container itself (3D view).

The SoundEngine container shows the view as its background (out1) and is the mouse area.
With Perform View set to 2D these callbacks pass the events on to edit_panel.py.

(Right drag orbit and wheel zoom are in orbit3d.py, from a Mouse In CHOP.)
Left click        select a path point or speaker (nearest on screen)
Left drag         move it across the horizontal plane at its height
Shift + left drag move it up or down
Speakers only move while Lock Speakers + Room is off. Moves snap to Drag Snap (mm).
"""
import numpy as np

PICK_PX = 18
ST = {'item': None}


def _shift():
    k = parent.SoundEngine.op('keys3d')        # Keyboard In CHOP: panels don't report Shift reliably
    return k is not None and (k['klshift'] > 0 or k['krshift'] > 0)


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


def _2d():
    return parent.SoundEngine.par.Editorview.eval() == '2d'


def onOffToOn(panelValue):
    if _2d():
        return op('edit_panel').module.onOffToOn(panelValue)
    Bp = parent.SoundEngine
    panel = panelValue.owner
    name = panelValue.name
    if name == 'lselect':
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
    if _2d():
        return op('edit_panel').module.onOnToOff(panelValue)
    if panelValue.name == 'lselect':
        ST['item'] = None
    return


def onValueChange(panelValue, prev):
    if _2d():
        return op('edit_panel').module.onValueChange(panelValue, prev)
    Bp = parent.SoundEngine
    panel = panelValue.owner
    name = panelValue.name
    if name not in ('u', 'v'):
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
    table = Bp.op('speakers' if kind == 'spk' else 'path_points')
    pos = np.array([float(table[row, c].val) for c in ('x', 'y', 'z')])
    q = s3.td(pos)
    px, py = _px(panel)
    if _shift():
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
    if _shift():                   # only the dragged axes snap; the others keep their value
        new[:2] = pos[:2]
    else:
        new[2] = pos[2]
    m.move_item(kind, row, list(new))


def onWhileOn(panelValue):
    return
