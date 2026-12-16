"""Script TOP callbacks: transparent overlay for the 3D view (labels and status text).

Composited over the render. Speaker and point labels are placed with the same camera
maths as the render (scene3d.project), so they sit on their objects.
"""
import numpy as np
import cv2

FONT = cv2.FONT_HERSHEY_SIMPLEX
AA = cv2.LINE_AA


def _text(img, s, x, y, c=(220, 224, 230), scale=0.45, th=1):
    # dark outline first, so labels read over the lines
    cv2.putText(img, s, (int(x), int(y)), FONT, scale, (10, 12, 16, 255), th + 3, AA)
    cv2.putText(img, s, (int(x), int(y)), FONT, scale, tuple(c) + (255,), th, AA)


def onSetupParameters(scriptOp):
    return


def onPulse(par):
    return


def onCook(scriptOp):
    s3 = op('scene3d').module
    m = op('spatial').module
    Bp = parent.SoundEngine
    W, H = s3.W, s3.H
    img = np.zeros((H, W, 4), np.uint8)
    c = Bp.op('null_status')
    g = (lambda n, d=0.0: float(c[n][0]) if c is not None and c.chan(n) is not None else d)

    spk = m.speakers()
    if spk:
        x, y, z = s3.project(s3.td(np.array([s['pos'] for s in spk])))
        sel = int(Bp.par.Selspeaker)
        for k, s in enumerate(spk):
            if z[k] <= 0:
                continue
            colr = (255, 205, 60) if (k + 1) == sel else ((185, 110, 255) if s['type'] == 'subwoofer'
                                                            else (255, 170, 90))
            _text(img, '%d %s' % (k + 1, s['name']), x[k] + 14, y[k] - 8, colr)
            _text(img, '%.1f m  %.0f dB' % (g('dist_%d' % (k + 1)) / 1000.0, g('gain_%d' % (k + 1), -60)),
                  x[k] + 14, y[k] + 10, (150, 156, 170), 0.38)
    P = m.points()
    if len(P):
        x, y, z = s3.project(s3.td(P))
        sel = int(Bp.par.Selpoint)
        for k in range(len(P)):
            if z[k] > 0:
                _text(img, 'P%d' % (k + 1), x[k] + 9, y[k] - 7,
                      (255, 205, 60) if (k + 1) == sel else (150, 200, 220), 0.38)

    for i, line in enumerate(s3.hud().split('\n')):
        _text(img, line, 16, 28 + 22 * i, (220, 224, 230), 0.5 if i < 2 else 0.42)
    scriptOp.copyNumpyArray(np.ascontiguousarray(img[::-1]))
    return
