"""CHOP Execute callbacks on 'mouse3d' (Mouse In CHOP): orbit and zoom for the 3D view.

Container panels don't report the right button or the wheel reliably, so these come from
the Mouse In CHOP instead, and only act while the mouse is over the SoundEngine panel in 3D view.
Right drag orbits round the room centre, the wheel zooms.
"""

ST = {'orbit': None, 'wheel': None}


def _over():
    b = parent.SoundEngine
    return b.par.Editorview.eval() == '3d' and bool(b.panel.inside)


def onOffToOn(channel, sampleIndex, val, prev):
    if channel.name == 'rbutton' and _over():
        m, b = channel.owner, parent.SoundEngine
        ST['orbit'] = (float(m['tx']), float(m['ty']), float(b.par.Orbitaz), float(b.par.Orbitel))
    return


def onOnToOff(channel, sampleIndex, val, prev):
    if channel.name == 'rbutton':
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
    if channel.name in ('tx', 'ty') and ST['orbit'] is not None and m['rbutton'] > 0:
        x0, y0, az0, el0 = ST['orbit']
        b.par.Orbitaz = az0 - (float(m['tx']) - x0) * 150.0
        b.par.Orbitel = min(max(el0 - (float(m['ty']) - y0) * 90.0, -85.0), 89.0)
    return


def onWhileOn(channel, sampleIndex, val, prev):
    return


def onWhileOff(channel, sampleIndex, val, prev):
    return
