"""Script CHOP callbacks inside AudioEngine.tox: publishes the engine's live state.

One sample per channel, sent back to the main project through the Engine COMP so the
editor can draw the bird and the speaker meters:
    t, lap, since_call, nextcall, play, bird_x, bird_y, bird_z,
    then for speaker N (1-based): dist_N, gain_N, level_N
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
    vals = [('block', S.get('n', 0)), ('t', S.get('t', 0.0)), ('lap', S.get('lap', 24.0)), ('since_call', S.get('since_call', 9.0)),
            ('nextcall', S.get('nextcall', 0.0)), ('play', 1.0 if S.get('play') else 0.0)]
    b = S.get('bird')
    if b is not None:
        vals += [('bird_x', b[0]), ('bird_y', b[1]), ('bird_z', b[2])]
    for i, s in enumerate(S.get('speakers', [])):
        vals += [('dist_%d' % (i + 1), s.get('dist', 0.0)), ('gain_%d' % (i + 1), s.get('gain_db', -60.0)),
                 ('level_%d' % (i + 1), s.get('level_db', -100.0))]
    for name, v in vals:
        scriptOp.appendChan(name)[0] = float(v)
    return
