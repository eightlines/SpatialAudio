"""Script CHOP callbacks inside AudioEngine.tox: publishes the engine's live state.

One sample per channel, sent back to the main project through the Engine COMP:
    block, t, play,
    obj_active_N, obj_since_N for sound object N (1-based, 'objects' table order):
        whether it is sounding, and the seconds since its last trigger,
    level_N for speaker N (output level, dB).
The main project works out object positions itself from t (spatial.obj_pos), so they match.
"""


def onSetupParameters(scriptOp):
    return


def onPulse(par):
    return


def onGetCookLevel(scriptOp):
    return CookLevel.ALWAYS


def onCook(scriptOp):
    S = op('spatial').module.STATUS
    # input 0 is the audio, wired in only so TouchEngine cooks the engine; output 1 sample
    scriptOp.clear()
    scriptOp.isTimeSlice = False
    scriptOp.numSamples = 1
    vals = [('block', S.get('n', 0)), ('t', S.get('t', 0.0)), ('play', 1.0 if S.get('play') else 0.0)]
    for i, o in enumerate(S.get('objects', [])):
        vals += [('obj_active_%d' % (i + 1), o.get('active', 0.0)),
                 ('obj_since_%d' % (i + 1), min(o.get('since', 99.0), 99.0))]
    for i, s in enumerate(S.get('speakers', [])):
        vals += [('level_%d' % (i + 1), s.get('level_db', -100.0))]
    for name, v in vals:
        scriptOp.appendChan(name)[0] = float(v)
    return
