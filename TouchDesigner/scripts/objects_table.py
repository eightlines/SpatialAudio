"""Script DAT callbacks: gather the sound objects into two tables.

objects     one row per object COMP in sound_objects (creation order): name, label, kind,
            the audio file of its Audio CHOP, gain, mode, the Trigger / Stop counters,
            auto repeat, lap, constant speed, colour and sphere toggle
obj_points  obj, x, y, z for every point of every object

Both go into the TouchEngine (audio_te inputs), and spatial.objects() reads them on both
sides. The Audio parameter takes an Audio File In CHOP: the engine plays its file itself,
sample-accurately, so a Trigger pulse starts the sound at an exact time.
"""
import os


def onSetupParameters(scriptOp):
    return


def onPulse(par):
    return


def _file(c):
    ch = c.par.Audio.eval()
    if ch is None or not hasattr(ch.par, 'file'):
        return ''
    f = ch.par.file.eval()
    if f and not os.path.isabs(f):
        f = os.path.normpath(os.path.join(project.folder, f))
    return f.replace('\\', '/')


def onCook(scriptOp):
    m = op('spatial').module
    scriptOp.clear()
    cs = m.object_comps()
    if scriptOp.name == 'objects':
        scriptOp.appendRow(m.OBJ_COLS)
        for c in cs:
            p = c.par
            scriptOp.appendRow([c.name, p.Label.eval() or c.name, p.Kind.eval(), _file(c),
                                float(p.Gain), p.Mode.eval(), int(p.Trigcount), int(p.Stopcount),
                                float(p.Repeat), float(p.Lapseconds), int(bool(p.Constantspeed)),
                                round(float(p.Colorr), 3), round(float(p.Colorg), 3),
                                round(float(p.Colorb), 3), int(bool(p.Sphere)),
                                float(p.Phase) if hasattr(p, 'Phase') else 0.0,
                                float(p.Spherelevel) if hasattr(p, 'Spherelevel') else -20.0])
    else:
        scriptOp.appendRow(['obj', 'x', 'y', 'z'])
        for c in cs:
            t = c.op('points')
            if t is None:
                continue
            for r in range(1, t.numRows):
                scriptOp.appendRow([c.name, t[r, 'x'].val, t[r, 'y'].val, t[r, 'z'].val])
    return
