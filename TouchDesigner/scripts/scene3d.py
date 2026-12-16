"""3D view helpers (module DAT 'scene3d' in /project1/SoundEngine).

Room coordinates are mm with x right, y front, z up (see spatial.py). TouchDesigner's 3D
space is metres with Y up, so a room point (x, y, z) is drawn at (x, z, -y) / 1000:
front is -Z, away from a camera that starts behind the listener.

The orbit camera looks at the centre of the room. Its azimuth, elevation and distance
are the View page parameters on SoundEngine; right mouse drag and the wheel change them
(edit3d.py). Picking and dragging use the same camera model as the render, so they line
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


# ---------------------------------------------------------------- camera

def target():
    """Orbit centre in TD metres: the room centre at Orbit Target Height, plus the pan offset
    (Pan, set by a left drag on empty background in a 1/2/3 view)."""
    b = B()
    return np.array([float(b.par.Panx), float(b.par.Orbittarget) + float(b.par.Pany), float(b.par.Panz)])


ORTHO_EYE = 300.0   # m: in ortho the camera sits far back so nothing is behind it


def ortho():
    return B().par.Projection.eval() == 'ortho'


def ortho_width():
    """Ortho view width (m) that frames the target like the perspective view at Orbit Distance."""
    return 2.0 * float(B().par.Orbitdist) * math.tan(math.radians(float(B().op('cam3d').par.fov)) / 2)


def eye():
    b = B()
    az = math.radians(float(b.par.Orbitaz))
    el = math.radians(float(b.par.Orbitel))
    d = ORTHO_EYE if ortho() else float(b.par.Orbitdist)
    # az 0 = behind the listener (on +Z) looking to the front (-Z); positive az turns right
    return target() + d * np.array([math.cos(el) * math.sin(az), math.sin(el), math.cos(el) * math.cos(az)])


def basis():
    E = eye()
    f = target() - E
    f /= max(np.linalg.norm(f), 1e-9)
    r = np.cross(f, [0.0, 1.0, 0.0])
    if np.linalg.norm(r) < 1e-6:
        r = np.array([1.0, 0.0, 0.0])
    r /= np.linalg.norm(r)
    u = np.cross(r, f)
    tan_h = math.tan(math.radians(float(B().op('cam3d').par.fov)) / 2)   # horizontal FOV
    return E, f, r, u, tan_h, tan_h * H / W


def project(pts):
    """TD-space points (N, 3) -> pixel x, pixel y from the top, depth."""
    E, f, r, u, th, tv = basis()
    d = np.asarray(pts, dtype=np.float64).reshape(-1, 3) - E
    z = d @ f
    if ortho():
        hw = ortho_width() / 2
        nx = (d @ r) / hw
        ny = (d @ u) / (hw * H / W)
        return (nx + 1) / 2 * W, (1 - ny) / 2 * H, z
    zs = np.where(np.abs(z) < 1e-6, 1e-6, z)
    nx = (d @ r) / (zs * th)
    ny = (d @ u) / (zs * tv)
    return (nx + 1) / 2 * W, (1 - ny) / 2 * H, z


def ray(px, py):
    E, f, r, u, th, tv = basis()
    nx = px / W * 2 - 1
    ny = 1 - py / H * 2
    if ortho():
        hw = ortho_width() / 2
        return E + nx * hw * r + ny * hw * H / W * u, f
    d = f + nx * th * r + ny * tv * u
    return E, d / np.linalg.norm(d)


def hit_plane(px, py, point, normal):
    E, d = ray(px, py)
    den = float(d @ normal)
    if abs(den) < 1e-6:
        return None
    t = float((np.asarray(point) - E) @ normal) / den
    if t <= 0:
        return None
    return E + t * d


# ---------------------------------------------------------------- HUD

def hud():
    b = B()
    c = b.op('null_status')
    g = (lambda n, d=0.0: float(c[n][0]) if c is not None and c.chan(n) is not None else d)
    lap = float(b.par.Lapseconds)
    state = 'PLAYING' if b.par.Play else 'PAUSED'
    if b.par.Mute:
        state += '  (MUTED)'
    lines = ['Lap %5.1f / %.0f s    next call %.1f s    %s    %s' % (
        math.fmod(g('t'), lap), lap, g('nextcall'), state,
        'SPEAKERS LOCKED' if b.par.Lockspeakers else 'speakers editable')]
    m = sp()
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
        P = m.points()
        if j <= len(P):
            p = P[j - 1]
            lines.append('Path point P%d: x %d  y %d  z %d mm' % (j, p[0], p[1], p[2]))
    lines.append('Left drag: move point/speaker on its floor plane  |  Shift + left drag: move up/down  |  '
                 'Right drag: orbit  |  Wheel: zoom  |  1/2/3: Top/Front/Left  |  O/P: ortho/perspective')
    return '\n'.join(lines)


VIEW_NAMES = {(0.0, 89.0): 'TOP', (0.0, 0.0): 'FRONT', (-90.0, 0.0): 'LEFT'}


def view_name():
    """'TOP', 'FRONT' or 'LEFT' while the camera sits on a snapped view (keys 1/2/3), else ''."""
    b = B()
    az = (float(b.par.Orbitaz) + 180.0) % 360.0 - 180.0
    el = float(b.par.Orbitel)
    for (a, e), n in VIEW_NAMES.items():
        if abs(az - a) < 0.01 and abs(el - e) < 0.01:
            return n
    return ''
