"""Parameter Execute callbacks for the custom parameters on /project1/Bird."""


def _m():
    return op('spatial').module


def onPulse(par):
    m = _m()
    n = par.name
    if n == 'Snapcorners':
        m.snap_corners()
    elif n == 'Resetspeakers':
        m.reset_speakers()
    elif n == 'Addspeaker':
        m.add_speaker()
    elif n == 'Removespeaker':
        m.remove_speaker()
    elif n == 'Addpoint':
        m.add_point()
    elif n == 'Removepoint':
        m.remove_point()
    elif n == 'Resetpath':
        m.reset_path()
    elif n == 'Resetview':
        b = parent.Bird
        for k in ('Orbitaz', 'Orbitel', 'Orbitdist', 'Orbittarget'):
            getattr(b.par, k).val = getattr(b.par, k).default
    elif n == 'Restart':
        te = op('audio_te')            # main project: forward to the TouchEngine audio process
        if te is not None and hasattr(te.par, 'Restart'):
            te.par.Restart.pulse()
        else:                          # inside AudioEngine.tox
            op('audio_engine').module.restart()
    return


def onValueChange(par, prev):
    m = _m()
    if m.SYNC['busy']:
        return
    n = par.name
    if n in ('Selspeaker', 'Selpoint'):
        m.load_inspector()
    elif n == 'Lockspeakers':
        m.apply_lock()
    elif n in ('Spkname', 'Spktype') or n.startswith('Spkpos'):
        m.write_speaker_from_pars()
    elif n.startswith('Ptpos'):
        m.write_point_from_pars()
    elif n == 'Editorview':
        p = op('/perform')
        if p is not None:
            p.par.winop = parent.Bird.op('viewer3d' if par.eval() == '3d' else 'editor')
    return


def onValuesChanged(changes):
    return


def onExpressionChange(par, val, prev):
    return


def onExportChange(par, val, prev):
    return


def onEnableChange(par, val, prev):
    return


def onModeChange(par, val, prev):
    return
