"""Script DAT callbacks: specification tables for the label Text TOPs over the 3D view.

Each table drives one Text TOP (Specification DAT), so each kind of label has its own
font, size and colour on its Text TOP:

    labels_speakers -> text_speakers   speaker number and name
    labels_levels   -> text_levels     the speaker's output level (dB)
    labels_points   -> text_points     the selected object's point numbers (P1, P2 ...)
    labels_objects  -> text_objects    each sound object's Label, beside it
    labels_views    -> text_viewname   TOP / FRONT / LEFT / PERSPECTIVE in each pane's corner

Every row is one text block: x, y in pixels from the bottom left of the 1800 x 1000 view
(in 4-up every pane gets its own rows, dropped where they fall outside the pane),
placed beside its object with the same camera maths as the render (scene3d.project).
The Text TOPs draw on the GPU and are composited over the render. (Text POPs and Geo Text
COMPs were tried: the POPs cost ~15-20 ms each per change, and Geo Text COMP turns every
block round the COMP origin when facing the camera.)
"""
import numpy as np

COLS = ['text', 'x', 'y']
OVERLAP_PX = 10   # labels of objects closer than this on screen: only the nearest is shown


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

    vs = s3.views()
    if name == 'labels_views':                          # pane names, bottom left of each pane
        for t, x, y in s3.pane_names():
            scriptOp.appendRow([t, x, y])
        return

    def rows(P, texts, dx, dy):
        if not len(P):
            return
        Q = s3.td(np.asarray(P))
        for v in vs:                                    # one set of labels per pane (4-up)
            x, y, z = s3.project(Q, v)
            ok = s3.inside(x, y, v)
            kept = []
            for k in np.argsort(z):                     # nearest to the camera first
                if not (z[k] > 0 and ok[k]):
                    continue
                # an object hidden right behind a labelled one (a floor speaker under a ceiling
                # speaker in Top, a back speaker behind a front one in Front) gets no label
                if any(abs(x[k] - a) < OVERLAP_PX and abs(y[k] - b) < OVERLAP_PX for a, b in kept):
                    continue
                kept.append((x[k], y[k]))
                scriptOp.appendRow([texts[k], round(float(x[k]) + dx, 1), round(H - float(y[k]) + dy, 1)])

    if name in ('labels_speakers', 'labels_levels'):
        spk = m.speakers()
        P = [s['pos'] for s in spk]
        if name == 'labels_speakers':
            rows(P, ['%d %s' % (i + 1, s['name']) for i, s in enumerate(spk)], 14, 9)
        else:
            c = Bp.op('null_status')
            g = (lambda n, d=0.0: float(c[n][0]) if c is not None and c.chan(n) is not None else d)
            rows(P, ['%.0f dB' % g('level_%d' % (i + 1), -100) for i in range(len(spk))], 14, -9)
    elif name == 'labels_objects':
        t = Bp.op('null_status')
        tt = float(t['t'][0]) if t is not None and t.chan('t') is not None else 0.0
        objs = m.objects()
        rows([m.obj_pos(o, tt) for o in objs], [o['label'] for o in objs], 12, 10)
    else:
        c = m.selected_comp()
        o = m.find_object(c.name) if c is not None else None
        if o is not None and o['kind'] != 'static':
            P = o['points']
            rows(P, ['P%d' % (i + 1) for i in range(len(P))], 9, 8)
    return
