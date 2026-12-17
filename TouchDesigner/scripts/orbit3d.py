"""CHOP Execute callbacks on 'mouse3d' (Mouse In CHOP): orbit and zoom for the 3D view.

Container panels don't report the right button or the wheel reliably, so these come from
the Mouse In CHOP instead, and only act while the mouse is over the SoundEngine panel.
In Perform View 4-up (plan + elevations) the wheel and middle drag zoom and pan every pane.
Right drag (or left drag on empty background, started from edit3d.py) orbits round the
room centre, the wheel zooms.
Keys 1 / 2 / 3 (from the keys3d Keyboard In CHOP) snap to Top / Front / Left views,
O / P switch the camera to orthographic / perspective. Middle drag pans (moves the orbit
centre), and later orbits turn round the panned centre.
"""

# (azimuth, elevation): Front looks from behind the listener to the front wall,
# Left looks from the left wall towards the right.
VIEWS = {'k1': (0.0, 89.0), 'k2': (0.0, 0.0), 'k3': (-90.0, 0.0)}

ST = {'orbit': None, 'wheel': None, 'pan': None}


def _over():
    b = parent.SoundEngine
    return bool(b.panel.inside)


def _screen_h():
    try:
        return float(monitors.primary.height)
    except Exception:
        return 1080.0


def start_orbit():
    """Begin an orbit from the current mouse position (also called by edit3d.py)."""
    m, b = parent.SoundEngine.op('input3d'), parent.SoundEngine
    if op('scene3d').module.view_name():          # leaving a 1/2/3 view: orbit round the room centre
        b.par.Panx = b.par.Pany = b.par.Panz = 0.0
    ST['orbit'] = (float(m['tx']), float(m['ty']), float(b.par.Orbitaz), float(b.par.Orbitel))


def onOffToOn(channel, sampleIndex, val, prev):
    if channel.name in VIEWS and _over():
        b = parent.SoundEngine
        b.par.Orbitaz, b.par.Orbitel = VIEWS[channel.name]
        return
    if channel.name in ('ko', 'kp') and _over():
        parent.SoundEngine.par.Projection = 'ortho' if channel.name == 'ko' else 'perspective'
        return
    if channel.name == 'rbutton' and _over():
        start_orbit()
    if channel.name == 'mbutton' and _over():
        b = parent.SoundEngine
        s3 = op('scene3d').module
        v = s3.view_at(float(b.panel.u) * s3.W, (1.0 - float(b.panel.v)) * s3.H)   # pane under the mouse
        E, f, r, u, th, tv = s3.basis(v)
        m = channel.owner
        ST['pan'] = (float(m['tx']), float(m['ty']),
                     (float(b.par.Panx), float(b.par.Pany), float(b.par.Panz)),
                     r, u, s3.m_per_px(v))
    return


def onOnToOff(channel, sampleIndex, val, prev):
    if channel.name in ('rbutton', 'lbutton'):
        ST['orbit'] = None
    if channel.name == 'mbutton':
        ST['pan'] = None
    return


def onValueChange(channel, sampleIndex, val, prev):
    m, b = channel.owner, parent.SoundEngine
    if channel.name == 'wheel':
        last = ST['wheel']
        ST['wheel'] = val
        if last is None or not _over():
            return
        d = val - last
        if d:
            dist = float(b.par.Orbitdist) * (0.9 ** (d / 0.1))   # one notch = 10 %
            b.par.Orbitdist = min(max(dist, 3.0), 150.0)
        return
    if channel.name in ('tx', 'ty') and ST['pan'] is not None and m['mbutton'] > 0:
        s3 = op('scene3d').module
        x0, y0, p0, r, up, mpp = ST['pan']
        # the panel's u/v don't update during a middle drag, so use the Mouse In CHOP: in
        # 'aspect' units the screen is 2 units tall, so one unit is half the monitor height
        px_per_unit = _screen_h() / 2.0
        dx = (float(m['tx']) - x0) * px_per_unit * mpp    # metres the mouse moved on screen
        dy = (float(m['ty']) - y0) * px_per_unit * mpp
        b.par.Panx = p0[0] - r[0] * dx - up[0] * dy     # the scene follows the mouse
        b.par.Pany = p0[1] - r[1] * dx - up[1] * dy
        b.par.Panz = p0[2] - r[2] * dx - up[2] * dy
        return
    if channel.name in ('tx', 'ty') and ST['orbit'] is not None and (m['rbutton'] > 0 or m['lbutton'] > 0):
        x0, y0, az0, el0 = ST['orbit']
        b.par.Orbitaz = az0 - (float(m['tx']) - x0) * 150.0
        b.par.Orbitel = min(max(el0 - (float(m['ty']) - y0) * 90.0, -85.0), 89.0)
    return


def onWhileOn(channel, sampleIndex, val, prev):
    return


def onWhileOff(channel, sampleIndex, val, prev):
    return
