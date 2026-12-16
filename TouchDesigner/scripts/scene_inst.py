"""Script DAT callbacks: instance tables for the 3D view (TD metres, colour per instance).

inst_points   - one sphere per path point (white, selected yellow)
inst_speakers - one box per speaker (orange full range, purple sub, brighter when louder,
                selected yellow)
inst_bird     - the bird (red), swelling for a moment when it calls
"""
import numpy as np

SEL = (1.0, 0.8, 0.24)


def onSetupParameters(scriptOp):
    return


def onPulse(par):
    return


def onCook(scriptOp):
    s3 = op('scene3d').module
    m = op('spatial').module
    Bp = parent.SoundEngine
    c = Bp.op('null_status')
    g = (lambda n, d=0.0: float(c[n][0]) if c is not None and c.chan(n) is not None else d)
    scriptOp.clear()
    scriptOp.appendRow(['tx', 'ty', 'tz', 's', 'r', 'g', 'b'])
    if scriptOp.name == 'inst_points':
        sel = int(Bp.par.Selpoint)
        for i, p in enumerate(m.points()):
            q = s3.td(p)
            col = SEL if (i + 1) == sel else (0.92, 0.92, 0.92)
            scriptOp.appendRow([q[0], q[1], q[2], 1.4 if (i + 1) == sel else 1.0] + list(col))
    elif scriptOp.name == 'inst_speakers':
        sel = int(Bp.par.Selspeaker)
        for i, s in enumerate(m.speakers()):
            q = s3.td(s['pos'])
            lv = g('level_%d' % (i + 1), -100.0)
            k = 0.35 + 0.65 * min(max((lv + 50) / 45.0, 0), 1)
            if (i + 1) == sel:
                col = SEL
            elif s['type'] == 'subwoofer':
                col = (0.73 * k, 0.43 * k, 1.0 * k)
            else:
                col = (1.0 * k, 0.59 * k, 0.24 * k)
            scriptOp.appendRow([q[0], q[1], q[2], 1.6 if s['type'] == 'subwoofer' else 1.0] + list(col))
    else:
        bird = np.array([g('bird_x'), g('bird_y'), g('bird_z')])
        q = s3.td(bird)
        pulse = max(0.0, 1.0 - g('since_call', 9.0) / 0.6)
        scriptOp.appendRow([q[0], q[1], q[2], 1.0 + 0.8 * pulse, 1.0, 0.27, 0.27])
    return
