"""Script DAT callbacks: specification tables for the label Text TOPs over the 3D view.

Each table drives one Text TOP (Specification DAT), so each kind of label has its own
font, size and colour on its Text TOP:

    labels_speakers -> text_speakers   speaker number and name
    labels_levels   -> text_levels     distance to the bird (m) and level (dB)
    labels_points   -> text_points     path point numbers (P1, P2 ...)

Every row is one text block: x, y in pixels from the bottom left of the 1800 x 1000 view,
placed beside its object with the same camera maths as the render (scene3d.project).
The Text TOPs draw on the GPU and are composited over the render. (Text POPs and Geo Text
COMPs were tried: the POPs cost ~15-20 ms each per change, and Geo Text COMP turns every
block round the COMP origin when facing the camera.)
"""
import numpy as np

COLS = ['text', 'x', 'y']


def onSetupParameters(scriptOp):
    return


def onPulse(par):
    return


def onCook(scriptOp):
    s3 = op('scene3d').module
    m = op('spatial').module
    Bp = parent.SoundEngine
    H = s3.H
    scriptOp.clear()
    scriptOp.appendRow(COLS)
    name = scriptOp.name

    def rows(P, texts, dx, dy):
        if not len(P):
            return
        x, y, z = s3.project(s3.td(np.asarray(P)))
        for k, t in enumerate(texts):
            if z[k] > 0:
                scriptOp.appendRow([t, round(float(x[k]) + dx, 1), round(H - float(y[k]) + dy, 1)])

    if name in ('labels_speakers', 'labels_levels'):
        spk = m.speakers()
        P = [s['pos'] for s in spk]
        if name == 'labels_speakers':
            rows(P, ['%d %s' % (i + 1, s['name']) for i, s in enumerate(spk)], 14, 9)
        else:
            c = Bp.op('null_status')
            g = (lambda n, d=0.0: float(c[n][0]) if c is not None and c.chan(n) is not None else d)
            rows(P, ['%.1f m  %.0f dB' % (g('dist_%d' % (i + 1)) / 1000.0, g('gain_%d' % (i + 1), -60))
                     for i in range(len(spk))], 14, -9)
    else:
        P = m.points()
        rows(P, ['P%d' % (i + 1) for i in range(len(P))], 9, 8)
    return
