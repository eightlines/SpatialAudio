"""Mouse callbacks for the 2D view, called from edit3d.py (the SoundEngine container is the panel): click to select, drag to move.

Path points can always be dragged. Speakers can be selected any time but only move while
Lock Speakers is off. In the plan view a drag changes x and y; in the front view x and z;
in the side view y and z. Positions snap to the Snap (mm) grid.
"""
import numpy as np

DRAG = {'item': None, 'view': None}
PICK_PX = 16


def _mouse(panel):
    m = op('spatial').module
    u = float(panel.panel.u)
    v = float(panel.panel.v)
    return u * m.W, (1.0 - v) * m.H


def _pick(px, py):
    m = op('spatial').module
    v, lx, ly = m.view_at(px, py)
    if v is None:
        return None, None
    hits = []
    for s in m.speakers():
        x, y = m.to_px(v, s['pos'])
        d = float(np.hypot(x - lx, y - ly))
        if d < PICK_PX:
            hits.append((d, ('spk', s['row'])))
    for i, p in enumerate(m.points()):
        x, y = m.to_px(v, p)
        d = float(np.hypot(x - lx, y - ly))
        if d < PICK_PX:
            hits.append((d, ('pt', i + 1)))
    if not hits:
        return None, v
    hits.sort(key=lambda h: h[0])
    # items stacked on the same spot (a floor and a ceiling speaker in the plan):
    # clicking again selects the next one
    close = [h[1] for h in hits if h[0] - hits[0][0] < 4]
    Bp = parent.SoundEngine
    cur = ('spk', int(Bp.par.Selspeaker)) if int(Bp.par.Selspeaker) else ('pt', int(Bp.par.Selpoint))
    if cur in close:
        return close[(close.index(cur) + 1) % len(close)], v
    return close[0], v


def onOffToOn(panelValue):
    if panelValue.name != 'lselect':
        return
    Bp = parent.SoundEngine
    px, py = _mouse(panelValue.owner)
    item, v = _pick(px, py)
    DRAG['item'], DRAG['view'] = item, v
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
    if panelValue.name == 'lselect':
        DRAG['item'] = None
    return


def onWhileOn(panelValue):
    return


def onValueChange(panelValue, prev):
    if panelValue.name not in ('u', 'v') or DRAG['item'] is None:
        return
    panel = panelValue.owner
    if not panel.panel.lselect:
        return
    m = op('spatial').module
    Bp = parent.SoundEngine
    kind, row = DRAG['item']
    if kind == 'spk' and m.locked():
        return
    v = DRAG['view']
    px, py = _mouse(panel)
    x0, y0, w, h = v['rect']
    a, b = m.from_px(v, px - x0, py - y0)
    snap = max(float(Bp.par.Snap), 1.0)
    a, b = round(a / snap) * snap, round(b / snap) * snap
    table = parent.SoundEngine.op('speakers' if kind == 'spk' else 'path_points')
    pos = [float(table[row, c].val) for c in ('x', 'y', 'z')]
    pos[v['ax'][0]] = a
    pos[v['ax'][1]] = b
    m.move_item(kind, row, pos)
    return
