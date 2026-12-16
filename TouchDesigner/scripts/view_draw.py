"""Script TOP callbacks: draws the editor (plan, front and side views, info panel) with OpenCV.

The image is the SoundEngine background in 2D Perform View (switch_view -> out1); edit_panel.py turns mouse clicks
on it back into room coordinates with the same view maths (spatial.views()).
"""
import numpy as np
import cv2

FONT = cv2.FONT_HERSHEY_SIMPLEX
AA = cv2.LINE_AA
C = dict(bg=(16, 18, 22), panel=(24, 27, 33), grid=(36, 40, 48), axis=(60, 66, 78),
         room=(120, 128, 145), path=(70, 190, 230), pt=(235, 235, 235), sel=(255, 205, 60),
         spk=(255, 150, 60), sub=(185, 110, 255), bird=(255, 70, 70), txt=(220, 224, 230),
         dim=(130, 136, 150), lst=(255, 255, 255), lock=(255, 90, 90))


def col(name, k=1.0):
    r, g, b = C[name] if isinstance(name, str) else name
    return (int(r * k), int(g * k), int(b * k), 255)


def text(img, s, x, y, c='txt', scale=0.45, th=1):
    cv2.putText(img, s, (int(x), int(y)), FONT, scale, col(c), th, AA)


def pt(v, p):
    m = op('spatial').module
    x, y = m.to_px(v, p)
    return int(round(float(x))), int(round(float(y)))


_BG = {'key': None, 'imgs': {}}


def background(v, ctx):
    """Grid, room box, frame and title: only redrawn when the room or view scale changes."""
    key = (v['name'], v['s'], tuple(ctx['room']))
    if _BG['imgs'].get(v['name'], (None,))[0] == key:
        return _BG['imgs'][v['name']][1].copy()
    m = op('spatial').module
    x0, y0, w, h = v['rect']
    img = np.zeros((h, w, 4), np.uint8)
    img[:] = col('bg')
    a0, a1 = v['ax']
    for k in range(-40, 41):                      # 1 m grid
        gx, _ = m.to_px(v, np.eye(3)[a0] * k * 1000)
        _, gy = m.to_px(v, np.eye(3)[a1] * k * 1000)
        c = col('axis') if k == 0 else col('grid')
        if 0 <= gx < w:
            cv2.line(img, (int(gx), 0), (int(gx), h), c, 1)
        if 0 <= gy < h:
            cv2.line(img, (0, int(gy)), (w, int(gy)), c, 1)
    half = ctx['room'] / 2                        # room box
    cv2.rectangle(img, pt(v, -half), pt(v, half), col('room'), 2, AA)
    cv2.rectangle(img, (0, 0), (w - 1, h - 1), col('axis'), 1)
    text(img, v['title'], 10, 22, 'txt', 0.5)
    _BG['imgs'][v['name']] = (key, img)
    return img.copy()


def draw_view(v, ctx):
    m = op('spatial').module
    img = background(v, ctx)
    # path
    D = ctx['dense']
    if len(D) > 1:
        xs, ys = m.to_px(v, D)
        poly = np.stack([xs, ys], 1).round().astype(np.int32)
        cv2.polylines(img, [poly], True, col('path'), 2, AA)
    # sound lines bird -> speakers
    bird = ctx['bird']
    bp = pt(v, bird)
    for st, sp in zip(ctx['status'], ctx['spk']):
        k = min(max((st['gain_db'] + 30) / 30.0, 0.08), 1.0)
        cv2.line(img, bp, pt(v, sp['pos']), col('spk' if sp['type'] != 'subwoofer' else 'sub', 0.25 + 0.6 * k), 1, AA)
    # listener
    lp = pt(v, ctx['listener'])
    cv2.drawMarker(img, lp, col('lst'), cv2.MARKER_CROSS, 14, 1, AA)
    if v['name'] == 'plan':
        cv2.arrowedLine(img, lp, pt(v, ctx['listener'] + np.array([0, 900, 0])), col('lst'), 1, AA, tipLength=0.3)
    # control points
    for i, p in enumerate(ctx['points']):
        q = pt(v, p)
        selected = (i + 1) == ctx['selpoint']
        cv2.circle(img, q, 8 if selected else 6, col('sel' if selected else 'pt'), -1 if selected else 2, AA)
        if v['name'] == 'plan':
            text(img, 'P%d' % (i + 1), q[0] + 9, q[1] - 7, 'dim', 0.4)
    # speakers (floor and ceiling speakers stack in the plan: shift their labels apart)
    used = []
    for i, (sp, st) in enumerate(zip(ctx['spk'], ctx['status'])):
        q = pt(v, sp['pos'])
        stack = sum(1 for u in used if abs(u[0] - q[0]) < 12 and abs(u[1] - q[1]) < 12)
        used.append(q)
        lv = st.get('level_db', -100)
        k = 0.35 + 0.65 * min(max((lv + 50) / 45.0, 0), 1)
        c = col('sub' if sp['type'] == 'subwoofer' else 'spk', k)
        if sp['type'] == 'subwoofer':
            cv2.circle(img, q, 11, c, -1, AA)
        else:
            cv2.rectangle(img, (q[0] - 8, q[1] - 8), (q[0] + 8, q[1] + 8), c, -1, AA)
        if (i + 1) == ctx['selspk']:
            cv2.rectangle(img, (q[0] - 13, q[1] - 13), (q[0] + 13, q[1] + 13), col('sel'), 2, AA)
        if v['name'] == 'plan':
            ly = q[1] + 4 + 36 * stack
            text(img, '%d %s' % (i + 1, sp['name']), q[0] + 14, ly, 'sel' if (i + 1) == ctx['selspk'] else 'txt', 0.42)
            text(img, '%5.1f dB  %4.1f m' % (lv, st['dist'] / 1000), q[0] + 14, ly + 16, 'dim', 0.38)
        else:
            text(img, str(i + 1), q[0] + 10, q[1] - 8 - 14 * stack, 'dim', 0.38)
    # bird
    pulse = max(0.0, 1.0 - ctx['since_call'] / 0.6)
    if pulse > 0:
        cv2.circle(img, bp, int(10 + 30 * (1 - pulse)), col('bird', pulse), 2, AA)
    cv2.circle(img, bp, 9, col('bird'), -1, AA)
    return img


def draw_info(img, ctx):
    x0, y0, w, h = 1000, 660, 800, 340
    img[y0:y0 + h, x0:x0 + w] = col('panel')
    S = ctx['S']
    y = y0 + 26
    lock = 'SPEAKERS LOCKED' if ctx['locked'] else 'speakers editable'
    text(img, 'Lap %5.1f / %.0f s   next call %.1f s   %s' % (
        np.mod(S.get('t', 0), S.get('lap', 24)), S.get('lap', 24), S.get('nextcall', 0),
        'PLAYING' if S.get('play') else 'PAUSED'), x0 + 12, y, 'txt', 0.5)
    text(img, lock, x0 + 560, y, 'lock' if ctx['locked'] else 'dim', 0.5)
    y += 24
    rw, rd, rh = ctx['room']
    text(img, 'Room %d x %d x %d mm (x by y by z)   listener at the centre' % (rw, rd, rh), x0 + 12, y, 'dim', 0.42)
    y += 22
    sel = ctx['selspk']
    if 1 <= sel <= len(ctx['spk']):
        s = ctx['spk'][sel - 1]
        p = s['pos']
        text(img, 'Speaker %d %s (%s): %d mm from left wall, %d from back wall, %d above floor' % (
            sel, s['name'], s['type'], p[0] + rw / 2, p[1] + rd / 2, p[2] + rh / 2), x0 + 12, y, 'sel', 0.42)
    elif 1 <= ctx['selpoint'] <= len(ctx['points']):
        p = ctx['points'][ctx['selpoint'] - 1]
        text(img, 'Path point P%d: x %d  y %d  z %d mm' % (ctx['selpoint'], p[0], p[1], p[2]), x0 + 12, y, 'sel', 0.42)
    else:
        text(img, 'Click a point or speaker to select it; drag to move.', x0 + 12, y, 'dim', 0.42)
    y += 26
    # spacing matrix
    spk = ctx['spk'][:10]
    n = len(spk)
    text(img, 'Speaker to speaker (mm)', x0 + 12, y, 'txt', 0.45)
    y += 18
    cw = min(64, (w - 150) // max(n, 1))
    for j in range(n):
        text(img, str(j + 1), x0 + 140 + j * cw, y, 'dim', 0.4)
    y += 18
    for i, a in enumerate(spk):
        text(img, '%d %s' % (i + 1, a['name'][:12]), x0 + 12, y, 'sel' if (i + 1) == sel else 'dim', 0.38)
        for j, b in enumerate(spk):
            dmm = np.linalg.norm(a['pos'] - b['pos'])
            text(img, '-' if i == j else '%d' % round(dmm), x0 + 140 + j * cw, y, 'txt', 0.36)
        y += 17
    if len(ctx['spk']) > 10:
        text(img, '(more in the spacing_mm table)', x0 + 12, y, 'dim', 0.38)


def engine_status(n):
    """Live state from the TouchEngine audio process (null_status), as a STATUS-like dict."""
    c = op('null_status')
    if c is None or c.numChans == 0 or c.chan('t') is None:
        return None
    g = lambda name, d=0.0: float(c[name][0]) if c.chan(name) is not None else d
    S = {'t': g('t'), 'lap': g('lap', 24.0), 'since_call': g('since_call', 9.0),
         'nextcall': g('nextcall'), 'play': g('play') > 0.5,
         'bird': np.array([g('bird_x'), g('bird_y'), g('bird_z')]), 'speakers': []}
    for i in range(1, n + 1):
        S['speakers'].append({'dist': g('dist_%d' % i), 'gain_db': g('gain_%d' % i, -60.0),
                              'level_db': g('level_%d' % i, -100.0)})
    return S


def onSetupParameters(scriptOp):
    return


def onPulse(par):
    return


def onCook(scriptOp):
    m = op('spatial').module
    Bp = parent.SoundEngine
    if Bp.par.Editorview.eval() != '2d':     # 3D view showing: don't spend ~15 ms drawing 2D
        return
    spk = m.speakers()
    S = engine_status(len(spk)) or m.STATUS
    status = S.get('speakers', [])
    if len(status) != len(spk):
        status = [{'name': s['name'], 'type': s['type'], 'dist': 0.0, 'gain_db': -60.0, 'level_db': -100.0} for s in spk]
    lap = max(float(Bp.par.Lapseconds), 0.1)
    ctx = dict(room=np.array([float(Bp.par.Roomw), float(Bp.par.Roomd), float(Bp.par.Roomh)]),
               dense=m.path_table()['dense'], points=m.points(), spk=spk, status=status,
               bird=S['bird'] if S.get('bird') is not None else m.bird_at(S.get('t', 0.0), lap), listener=m.listener(),
               selpoint=int(Bp.par.Selpoint), selspk=int(Bp.par.Selspeaker),
               since_call=S.get('since_call', 9.0), locked=m.locked(), S=S)
    img = np.empty((m.H, m.W, 4), np.uint8)       # the views and info panel cover it all
    for v in m.views():
        x0, y0, w, h = v['rect']
        img[y0:y0 + h, x0:x0 + w] = draw_view(v, ctx)
    draw_info(img, ctx)
    # copyNumpyArray takes row 0 as the BOTTOM row; OpenCV drew top-down, so flip.
    # (The TDMCP capture of the TOP itself shows it the other way up: check in the container.)
    scriptOp.copyNumpyArray(np.ascontiguousarray(img[::-1]))
    return
