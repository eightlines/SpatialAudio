"""Script TOP callbacks: transparent overlay for the 3D view (status lines at the top).

Composited over the render. The speaker, level and point labels are Text POPs in the
scene (scene_labels.py), so their fonts are set on text_speakers, text_levels, text_points.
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

    for i, line in enumerate(s3.hud().split('\n')):
        _text(img, line, 16, 28 + 22 * i, (220, 224, 230), 0.5 if i < 2 else 0.42)
    scriptOp.copyNumpyArray(np.ascontiguousarray(img[::-1]))
    return
