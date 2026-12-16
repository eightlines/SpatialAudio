"""CHOP Execute callbacks on 'mouse3d' (Mouse In CHOP): orbit and zoom for the 3D view.

Container panels don't report the right button or the wheel reliably, so these come from
the Mouse In CHOP instead, and only act while the mouse is over the SoundEngine panel in 3D view.
Right drag (or left drag on empty background, started from edit3d.py) orbits round the
room centre, the wheel zooms.
Keys 1 / 2 / 3 (from the keys3d Keyboard In CHOP) snap to Top / Front / Left views,
O / P switch the camera to orthographic / perspective.
"""

# (azimuth, elevation): Front looks from behind the listener to the front wall,
# Left looks from the left wall towards the right, like the 2D editor's views.
VIEWS = {'k1': (0.0, 89.0), 'k2': (0.0, 0.0), 'k3': (-90.0, 0.0)}

ST = {'orbit': None, 'wheel': None}


def _over():
    b = parent.SoundEngine
    return b.par.Editorview.eval() == '3d' and bool(b.panel.inside)


def start_orbit():
    """Begin an orbit from the current mouse position (also called by edit3d.py)."""
    m, b = parent.SoundEngine.op('input3d'), parent.SoundEngine
    b.par.Panx = b.par.Pany = b.par.Panz = 0.0     # orbiting is always round the room centre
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
    return


def onOnToOff(channel, sampleIndex, val, prev):
    if channel.name in ('rbutton', 'lbutton'):
        ST['orbit'] = None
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
    if channel.name in ('tx', 'ty') and ST['orbit'] is not None and (m['rbutton'] > 0 or m['lbutton'] > 0):
        x0, y0, az0, el0 = ST['orbit']
        b.par.Orbitaz = az0 - (float(m['tx']) - x0) * 150.0
        b.par.Orbitel = min(max(el0 - (float(m['ty']) - y0) * 90.0, -85.0), 89.0)
    return


def onWhileOn(channel, sampleIndex, val, prev):
    return


def onWhileOff(channel, sampleIndex, val, prev):
    return
