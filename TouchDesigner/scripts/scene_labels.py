"""Script DAT callbacks: Text POP specification tables for the 3D labels.

Each table drives one Text POP (Specification DAT mode), so each kind of label has its
own font, size and colour on its Text POP:

    labels_speakers -> text_speakers   speaker number and name
    labels_levels   -> text_levels     distance to the bird (m) and level (dB)
    labels_points   -> text_points     path point numbers (P1, P2 ...)

Every row is one text block placed in the room next to its object and turned to face the
orbit camera (rx/ry from the View page), so the labels read from any angle. Sizes are in
metres and are multiplied by the label scale parameters on the View page.
"""
import numpy as np

COLS = ['text', 'tx', 'ty', 'tz', 'rx', 'ry', 'fontsize',
        'fontcolorr', 'fontcolorg', 'fontcolorb', 'alignx', 'aligny']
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
    E, f, r, u, th, tv = s3.basis()
    rx, ry = -float(Bp.par.Orbitel), float(Bp.par.Orbitaz)
    # labels keep a steady size on screen-ish: scale with camera distance
    k = float(Bp.par.Orbitdist) / 38.0

    def row(text, q, dx, dy, size, col, ax='left', ay='center'):
        p = q + r * dx * k + u * dy * k
        scriptOp.appendRow([text, p[0], p[1], p[2], rx, ry, size * k,
                            col[0], col[1], col[2], ax, ay])

    scriptOp.clear()
    scriptOp.appendRow(COLS)
    name = scriptOp.name
    if name in ('labels_speakers', 'labels_levels'):
        sel = int(Bp.par.Selspeaker)
        size = float(Bp.par.Labelsize) * (1.0 if name == 'labels_speakers' else 0.8)
        for i, s in enumerate(m.speakers()):
            q = s3.td(s['pos'])
            if name == 'labels_speakers':
                col = SEL if (i + 1) == sel else ((0.73, 0.43, 1.0) if s['type'] == 'subwoofer'
                                                  else (1.0, 0.67, 0.35))
                row('%d %s' % (i + 1, s['name']), q, 0.45, 0.22, size, col)
            else:
                row('%.1f m  %.0f dB' % (g('dist_%d' % (i + 1)) / 1000.0, g('gain_%d' % (i + 1), -60)),
                    q, 0.45, -0.25, size, (0.6, 0.63, 0.68))
    else:
        sel = int(Bp.par.Selpoint)
        size = float(Bp.par.Labelsize) * 0.75
        for i, p in enumerate(m.points()):
            col = SEL if (i + 1) == sel else (0.6, 0.8, 0.88)
            row('P%d' % (i + 1), s3.td(p), 0.22, 0.2, size, col)
    return
