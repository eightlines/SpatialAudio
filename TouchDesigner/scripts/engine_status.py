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
    scriptOp.clear()
    scriptOp.numSamples = 1
    sp, pt = op('speakers'), op('path_points')
    vals = [('in_speakers_rows', sp.numRows), ('in_points_rows', pt.numRows),
            ('dbg_block', S.get('n', 0)), ('dbg_osc', op('osc_clock').numSamples),
            ('dbg_osc_ts', 1 if op('osc_clock').isTimeSlice else 0), ('dbg_rate', op('engine').rate), ('dbg_frame', absTime.frame), ('dbg_seconds', absTime.seconds),
            ('t', S.get('t', 0.0)), ('lap', S.get('lap', 24.0)), ('since_call', S.get('since_call', 9.0)),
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
