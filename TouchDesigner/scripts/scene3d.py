"""3D view helpers (module DAT 'scene3d' in /project1/SoundEngine).

Room coordinates are mm with x right, y front, z up (see spatial.py). TouchDesigner's 3D
space is metres with Y up, so a room point (x, y, z) is drawn at (x, z, -y) / 1000:
front is -Z, away from a camera that starts behind the listener.

The orbit camera looks at the centre of the room. Its azimuth, elevation and distance
are the View page parameters on SoundEngine; right mouse drag and the wheel change them
(orbit3d.py). Perform View '4-up' adds fixed Top / Front / Left ortho panes (views()). Picking and dragging use the same camera model as the render, so they line
up with what is on screen.
"""
import math
import numpy as np

W, H = 1800, 1000


def B():
    return me.parent()


def sp():
    return B().op('spatial').module


def td(p):
    """Room mm -> TouchDesigner metres (works on (3,) or (N, 3))."""
    p = np.asarray(p, dtype=np.float64)
    return np.stack([p[..., 0], p[..., 2], -p[..., 1]], axis=-1) / 1000.0


def room(q):
    """TouchDesigner metres -> room mm."""
    q = np.asarray(q, dtype=np.float64)
    return np.stack([q[..., 0], -q[..., 2], q[..., 1]], axis=-1) * 1000.0


# ---------------------------------------------------------------- views and cameras
#
# A view is a dict: name, az, el (degrees), ortho (bool) and rect (x0, y0, w, h in pixels
# of the 1800 x 1000 output, from the top left). Perform View 'single' has one view, the
# orbit camera, over the whole output. '4up' (plan + elevations) has three orthographic
# panes that share the target (room centre + Pan) and the scale (Orbit Distance):
#     TOP (straight down) | FRONT
#                         | LEFT
# project() and ray() work in output pixels, so labels and picking line up in every pane.

FIXED = {'TOP': (0.0, 90.0), 'FRONT': (0.0, 0.0), 'LEFT': (-90.0, 0.0)}   # the panes
SNAPS = {'TOP': (0.0, 89.0), 'FRONT': (0.0, 0.0), 'LEFT': (-90.0, 0.0)}   # keys 1/2/3 (orbit camera)
ORTHO_EYE = 300.0   # m: in ortho the camera sits far back so nothing is behind it


def quad():
    return B().par.Editorview.eval() == '4up'


def target():
    """Look-at point in TD metres: the room centre at Orbit Target Height, plus Pan."""
    b = B()
    return np.array([float(b.par.Panx), float(b.par.Orbittarget) + float(b.par.Pany), float(b.par.Panz)])


def ortho():
    """The orbit camera's projection (keys O/P)."""
    return B().par.Projection.eval() == 'ortho'


def ortho_width():
    """Ortho view width (m) that frames the target like the perspective view at Orbit Distance."""
    return 2.0 * float(B().par.Orbitdist) * math.tan(math.radians(float(B().op('cam3d').par.fov)) / 2)


def orbit_view(rect=None):
    b = B()
    v = dict(name='', az=float(b.par.Orbitaz), el=float(b.par.Orbitel), ortho=ortho(),
             rect=rect or (0, 0, W, H))
    v['name'] = view_name()
    return v


def views():
    if not quad():
        return [orbit_view()]
    w, h = W // 2, H // 2
    fixed = lambda n, r: dict(name=n, az=FIXED[n][0], el=FIXED[n][1], ortho=True, rect=r)
    return [fixed('TOP', (0, 0, w, H)), fixed('FRONT', (w, 0, w, h)), fixed('LEFT', (w, h, w, h))]


def view(name):
    """'orbit' for the orbit camera, or a fixed pane: 'TOP', 'FRONT', 'LEFT'."""
    if name == 'orbit':
        return orbit_view()
    for v in views():
        if v['name'] == name and v['az'] == FIXED[name][0] and v['el'] == FIXED[name][1]:
            return v
    return dict(name=name, az=FIXED[name][0], el=FIXED[name][1], ortho=True, rect=(0, 0, W, H))


def view_at(px, py):
    """The pane under output pixel (px, py)."""
    for v in views():
        x0, y0, w, h = v['rect']
        if x0 <= px < x0 + w and y0 <= py < y0 + h:
            return v
    return views()[0]


def eye(v=None):
    v = v or orbit_view()
    az, el = math.radians(v['az']), math.radians(v['el'])
    d = ORTHO_EYE if v['ortho'] else float(B().par.Orbitdist)
    # az 0 = behind the listener (on +Z) looking to the front (-Z); positive az turns right
    return target() + d * np.array([math.cos(el) * math.sin(az), math.sin(el), math.cos(el) * math.cos(az)])


def basis(v=None):
    v = v or orbit_view()
    E = eye(v)
    f = target() - E
    f /= max(np.linalg.norm(f), 1e-9)
    r = np.cross(f, [0.0, 1.0, 0.0])
    if np.linalg.norm(r) < 1e-6:
        r = np.array([1.0, 0.0, 0.0])
    r /= np.linalg.norm(r)
    u = np.cross(r, f)
    w, h = v['rect'][2], v['rect'][3]
    tan_h = math.tan(math.radians(float(B().op('cam3d').par.fov)) / 2)   # horizontal FOV
    return E, f, r, u, tan_h, tan_h * h / w


def m_per_px(v=None):
    """Metres per output pixel at the target, for panning."""
    v = v or orbit_view()
    return ortho_width() / v['rect'][2]


def project(pts, v=None):
    """TD-space points (N, 3) -> output pixel x, pixel y from the top, depth."""
    v = v or orbit_view()
    x0, y0, w, h = v['rect']
    E, f, r, u, th, tv = basis(v)
    d = np.asarray(pts, dtype=np.float64).reshape(-1, 3) - E
    z = d @ f
    if v['ortho']:
        hw = ortho_width() / 2
        nx = (d @ r) / hw
        ny = (d @ u) / (hw * h / w)
    else:
        zs = np.where(np.abs(z) < 1e-6, 1e-6, z)
        nx = (d @ r) / (zs * th)
        ny = (d @ u) / (zs * tv)
    return x0 + (nx + 1) / 2 * w, y0 + (1 - ny) / 2 * h, z


def inside(px, py, v):
    x0, y0, w, h = v['rect']
    return (px >= x0) & (px < x0 + w) & (py >= y0) & (py < y0 + h)


def ray(px, py, v=None):
    v = v or orbit_view()
    x0, y0, w, h = v['rect']
    E, f, r, u, th, tv = basis(v)
    nx = (px - x0) / w * 2 - 1
    ny = 1 - (py - y0) / h * 2
    if v['ortho']:
        hw = ortho_width() / 2
        return E + nx * hw * r + ny * hw * h / w * u, f
    d = f + nx * th * r + ny * tv * u
    return E, d / np.linalg.norm(d)


def hit_plane(px, py, point, normal, v=None):
    E, d = ray(px, py, v)
    den = float(d @ normal)
    if abs(den) < 1e-6:
        return None
    t = float((np.asarray(point) - E) @ normal) / den
    if t <= 0:
        return None
    return E + t * d


def cam_eye(name, i):
    """Camera COMP translate expressions: cam3d uses 'orbit', the 4-up cameras their pane."""
    return float(eye(view(name))[i])


# ---------------------------------------------------------------- HUD

def hud():
    b = B()
    c = b.op('null_status')
    g = (lambda n, d=0.0: float(c[n][0]) if c is not None and c.chan(n) is not None else d)
    state = 'PLAYING' if b.par.Play else 'PAUSED'
    if b.par.Mute:
        state += '  (MUTED)'
    m = sp()
    objs = m.objects()
    sounding = [o['label'] for o in objs if g('obj_active_%d' % o['index']) > 0.5]
    lines = ['t %6.1f s    %s    %d objects, sounding: %s    %s' % (
        g('t'), state, len(objs), ', '.join(sounding) or '-',
        'SPEAKERS LOCKED' if b.par.Lockspeakers else 'speakers editable')]
    spk = m.speakers()
    rw, rd, rh = float(b.par.Roomw), float(b.par.Roomd), float(b.par.Roomh)
    i = int(b.par.Selspeaker)
    j = int(b.par.Selpoint)
    if 1 <= i <= len(spk):
        s = spk[i - 1]
        p = s['pos']
        lines.append('Speaker %d %s (%s): %d mm from left wall, %d from back wall, %d above floor   %.1f dB' % (
            i, s['name'], s['type'], p[0] + rw / 2, p[1] + rd / 2, p[2] + rh / 2, g('level_%d' % i, -100)))
    elif j >= 1:
        c = m.selected_comp()
        o = m.find_object(c.name) if c is not None else None
        if o is not None and j <= len(o['points']):
            p = o['points'][j - 1]
            lines.append('%s (%s) point P%d: x %d  y %d  z %d mm' % (o['label'], o['kind'], j, p[0], p[1], p[2]))
    lines.append('Left drag: move point/object/speaker on its floor plane  |  Shift + left drag: move up/down  |  '
                 'Right drag: orbit  |  Middle drag: pan  |  Wheel: zoom  |  1/2/3: Top/Front/Left  |  O/P: ortho/perspective')
    return '\n'.join(lines)


def view_name():
    """'TOP', 'FRONT' or 'LEFT' while the camera sits on a snapped view (keys 1/2/3), else ''."""
    b = B()
    az = (float(b.par.Orbitaz) + 180.0) % 360.0 - 180.0
    el = float(b.par.Orbitel)
    for n, (a, e) in SNAPS.items():
        if abs(az - a) < 0.01 and abs(el - e) < 0.01:
            return n
    return ''


def pane_names():
    """Spec rows for text_viewname: each pane's name in its bottom-left corner."""
    out = []
    for v in views():
        n = v['name'] or ('' if not quad() else ('PERSPECTIVE' if not v['ortho'] else 'ORTHO'))
        if n:
            x0, y0, w, h = v['rect']
            out.append((n, x0 + 20, H - (y0 + h) + 20))
    return out
