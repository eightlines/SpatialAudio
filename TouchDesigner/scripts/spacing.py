"""Script DAT callbacks: the speaker measurement table (scriptDAT 'spacing_mm').

One row per speaker with its position measured from the walls and floor (what you need
with a tape measure), its distance to the listener, then its distance to every other speaker.
All values in millimetres. Input 0 is the speakers table, so it updates on every edit.
"""
import numpy as np


def onSetupParameters(scriptOp):
    return


def onPulse(par):
    return


def onCook(scriptOp):
    m = op('spatial').module
    Bp = parent.SoundEngine
    rw, rd, rh = float(Bp.par.Roomw), float(Bp.par.Roomd), float(Bp.par.Roomh)
    L = m.listener()
    spk = m.speakers()
    scriptOp.clear()
    scriptOp.appendRow(['#', 'name', 'type', 'from_left_wall', 'from_back_wall', 'above_floor',
                        'to_listener'] + ['to_%d' % (i + 1) for i in range(len(spk))])
    for i, s in enumerate(spk):
        p = s['pos']
        row = [i + 1, s['name'], s['type'], round(p[0] + rw / 2), round(p[1] + rd / 2), round(p[2] + rh / 2),
               round(float(np.linalg.norm(p - L)))]
        row += ['-' if i == j else round(float(np.linalg.norm(p - o['pos']))) for j, o in enumerate(spk)]
        scriptOp.appendRow(row)
    return
