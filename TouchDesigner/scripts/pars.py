"""Parameter Execute callbacks for the custom parameters on /project1/SoundEngine."""


def _m():
    return op('spatial').module


def onPulse(par):
    m = _m()
    n = par.name
    if n == 'Snapcorners':
        m.snap_corners()
    elif n == 'Addspeaker':
        m.add_speaker()
    elif n == 'Removespeaker':
        m.remove_speaker()
    elif n in ('Addspline', 'Addline', 'Addstatic'):
        m.add_object({'Addspline': 'spline', 'Addline': 'line', 'Addstatic': 'static'}[n])
    elif n in ('Triggerobject', 'Stopobject'):
        m.trigger_selected(stop=(n == 'Stopobject'))
    elif n == 'Editobject':
        c = m.selected_comp()
        if c is not None:
            c.openParameters()
    elif n == 'Removeobject':
        m.remove_object()
    elif n == 'Undoremove':
        m.restore_object()
    elif n == 'Addpoint':
        m.add_point()
    elif n == 'Removepoint':
        m.remove_point()
    elif n == 'Resetview':
        b = parent.SoundEngine
        for k in ('Orbitaz', 'Orbitel', 'Orbitdist', 'Orbittarget', 'Panx', 'Pany', 'Panz'):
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
    if n in ('Selspeaker', 'Selpoint', 'Selobject'):
        m.load_inspector()
    elif n == 'Lockspeakers':
        m.apply_lock()
    elif n in ('Spkname', 'Spktype') or n.startswith('Spkpos'):
        m.write_speaker_from_pars()
    elif n.startswith('Ptpos'):
        m.write_point_from_pars()
    elif n == 'Editorview':
        p = op('/perform')
        if p is not None and p.par.winop.eval() != parent.SoundEngine:
            p.par.winop = parent.SoundEngine   # switch_render picks the single or 4-up render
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
