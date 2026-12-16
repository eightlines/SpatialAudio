"""Script CHOP callbacks: the live spatial renderer (scriptCHOP 'audio_engine').

A live port of Tools/spatial_audio/render_mics.py. Every cook renders one time slice
(the number of samples of the silent 48 kHz oscillator wired into the input), so the
output stays locked to TouchDesigner's audio clock.

For every speaker, per output sample t:
  * the emission time te solves t - te = d(te)/c (propagation delay, so Doppler falls out);
  * the source is the bird call repeating every Call Interval, read at te;
  * gain is min(1, ref / d), the inverse-distance law of the Unreal attenuation asset;
  * air absorption is a one-pole low-pass, 20 kHz at 2 m to 5 kHz at 20 m.
Subwoofers get a low-passed sum of the full-range feeds (non-directional).
The headphone pair is the centre binaural render: two ear points 87.5 mm either side of
the listener, plus a Brown-Duda head-shadow shelf per ear (head faces +y, the front).

Output channels: one per speaker (table order: speaker N = channel N), then phones_l, phones_r.
"""
import os
import wave
import numpy as np

SR = 48000
HEAD_R = 87.5      # mm
S = {'T': 0, 'call': None, 'callfile': None, 'filt': {}, 'alpha': {}, 'lvl': {}}


def sp():
    return op('spatial').module


def load_call(path):
    if not os.path.isabs(path):
        path = os.path.normpath(os.path.join(project.folder, path))
    with wave.open(path, 'rb') as w:
        sr, ch, sw = w.getframerate(), w.getnchannels(), w.getsampwidth()
        raw = w.readframes(w.getnframes())
    if sw != 2:
        raise ValueError('expected a 16-bit wav')
    a = np.frombuffer(raw, dtype='<i2').astype(np.float64) / 32768.0
    if ch > 1:
        a = a.reshape(-1, ch).mean(axis=1)
    if sr != SR:
        tt = np.arange(int(len(a) * SR / sr)) / SR
        a = np.interp(tt, np.arange(len(a)) / sr, a)
    return np.concatenate([a, [0.0, 0.0]])


def onepole(x, a, y0):
    """y[n] = y[n-1] + a (x[n] - y[n-1]), vectorised in chunks.

    Closed form per chunk: y[k] = r^(k+1) y0 + a r^k cumsum(x[j] r^-j); the chunk is kept
    short enough that r^-k stays inside float64 range."""
    r = 1.0 - a
    if r < 1e-6:
        return x.copy(), float(x[-1]) if len(x) else y0
    if y0 == 0.0 and not x.any():
        return x.copy(), 0.0
    chunk = max(16, int(500.0 / -np.log(r)))
    out = np.empty_like(x)
    i, n = 0, len(x)
    while i < n:
        m = min(chunk, n - i)
        k = np.arange(m)
        rk = r ** k
        s = np.cumsum(x[i:i + m] / rk)
        y = r ** (k + 1) * y0 + a * rk * s
        out[i:i + m] = y
        y0 = float(y[-1])
        i += m
    if abs(y0) < 1e-12:
        y0 = 0.0
    return out, y0


def render_point(key, pos, t, ctx):
    bird = ctx['bird']
    c = ctx['c']
    te = t.copy()
    for _ in range(3):
        d = np.linalg.norm(bird(te) - pos, axis=1)
        te = t - d / c
    b = bird(te)
    d = np.maximum(np.linalg.norm(b - pos, axis=1), 1.0)
    call = S['call']
    L = len(call)
    ph = np.mod(te, ctx['interval']) * SR
    i0 = np.floor(ph).astype(np.int64)
    fr = ph - i0
    ok = i0 < L - 1
    i0 = np.minimum(i0, L - 2)
    x = np.where(ok, call[i0] * (1 - fr) + call[i0 + 1] * fr, 0.0)
    g = np.minimum(1.0, ctx['ref'] / d)
    x = x * g
    if ctx['air']:
        dm = float(d.mean())
        aa = min(max((dm - 2000.0) / 18000.0, 0.0), 1.0)
        fc = 20000.0 + (5000.0 - 20000.0) * aa
        a = 1.0 - np.exp(-2 * np.pi * fc / SR)
        x, S['filt'][key] = onepole(x, a, S['filt'].get(key, 0.0))
    return x, d, g, b


def binaural(t, ctx, n):
    L0 = ctx['listener']
    fc = ctx['c'] / (np.pi * HEAD_R)                  # ~1.25 kHz shelf corner
    a_head = 1.0 - np.exp(-2 * np.pi * fc / SR)
    out = []
    for side, nm in ((-1.0, 'L'), (1.0, 'R')):
        ed = np.array([side, 0.0, 0.0])               # ears along x, head faces +y
        x, d, g, b = render_point('ear' + nm, L0 + ed * HEAD_R, t, ctx)
        v = b.mean(axis=0) - L0
        v = v / max(np.linalg.norm(v), 1e-6)
        theta = np.degrees(np.arccos(np.clip(v @ ed, -1, 1)))
        alpha = 1.05 + 0.95 * np.cos(np.radians(theta / 150.0 * 180.0))
        prev = S['alpha'].get(nm, alpha)
        S['alpha'][nm] = alpha
        ramp = np.linspace(prev, alpha, n)
        lp, S['filt']['hs' + nm] = onepole(x, a_head, S['filt'].get('hs' + nm, 0.0))
        out.append(lp + ramp * (x - lp))
    return out


def onSetupParameters(scriptOp):
    return


def onPulse(par):
    return


def onGetCookLevel(scriptOp):
    return CookLevel.ALWAYS


def onCook(scriptOp):
    Bp = parent.SoundEngine
    m = sp()
    # time-slice output, as long as the input's slice (the silent 48 kHz oscillator).
    # Order matters: rate, then numSamples, then isTimeSlice (numSamples is locked once
    # time slice is on, and inside TouchEngine its own value is 1 sample).
    inp = scriptOp.inputs[0] if scriptOp.inputs else None
    n = max(int(inp.numSamples) if inp is not None else int(SR / 60), 1)
    scriptOp.clear()
    scriptOp.isTimeSlice = False
    scriptOp.rate = SR
    scriptOp.numSamples = n
    scriptOp.isTimeSlice = True

    callfile = Bp.par.Callfile.eval()
    if S['call'] is None or S['callfile'] != callfile:
        S['call'] = load_call(callfile)
        S['callfile'] = callfile

    spk = m.speakers()
    play = bool(Bp.par.Play)
    lap = max(float(Bp.par.Lapseconds), 0.1)
    interval = max(float(Bp.par.Callinterval), 0.05)
    T = S['T']
    t = (T + np.arange(n)) / SR
    if play:
        S['T'] = T + n

    ctx = dict(bird=lambda tt: m.bird_at(tt, lap), c=max(float(Bp.par.Speedofsound), 1.0) * 1000.0,
               ref=max(float(Bp.par.Refdistance), 1.0), interval=interval,
               air=bool(Bp.par.Airabsorption), listener=m.listener())
    gain = 10 ** (float(Bp.par.Outputgain) / 20.0)
    zeros = np.zeros(n)

    chans, status, full = [], [], []
    bird_now = m.bird_at(t[0], lap)
    for i, s in enumerate(spk):
        d_now = float(np.linalg.norm(bird_now - s['pos']))
        if s['type'] == 'subwoofer':
            chans.append(None)
        elif play:
            x, d, g, b = render_point(('spk', i, s['name']), s['pos'], t, ctx)
            chans.append(x * gain)
            full.append(chans[-1])
        else:
            chans.append(zeros)
        status.append({'name': s['name'], 'type': s['type'], 'dist': d_now,
                       'gain_db': 20 * np.log10(max(min(1.0, ctx['ref'] / max(d_now, 1.0)), 1e-6))})

    # subwoofers: low-passed (2 x one-pole) mean of the full-range feeds
    if any(c is None for c in chans):
        mix = np.mean(full, axis=0) if full else zeros
        fc = max(float(Bp.par.Subcrossover), 20.0)
        a = 1.0 - np.exp(-2 * np.pi * fc / SR)
        y, S['filt']['sub1'] = onepole(mix, a, S['filt'].get('sub1', 0.0))
        y, S['filt']['sub2'] = onepole(y, a, S['filt'].get('sub2', 0.0))
        chans = [y if c is None else c for c in chans]

    # headphones
    mon = Bp.par.Monitor.eval()
    pg = gain * 10 ** (float(Bp.par.Phonesgain) / 20.0)
    if not play or mon == 'off':
        ph = [zeros, zeros]
    elif mon == 'solo':
        k = int(Bp.par.Solo) - 1
        src = chans[k] / gain if 0 <= k < len(chans) else zeros
        ph = [src * pg, src * pg]
    else:
        ph = [c * pg for c in binaural(t, ctx, n)]

    # Mute silences every output but keeps the bird, the clock and the meters running
    mute = bool(getattr(Bp.par, 'Mute', False))
    if mute:
        ph = [zeros, zeros]
    for i, s in enumerate(spk):
        y = np.clip(chans[i], -1.0, 1.0)
        scriptOp.appendChan(m.chan_name(i, s['name'])).vals = (zeros if mute else y).astype(np.float32)
        rms = float(np.sqrt(np.mean(y * y))) if play else 0.0
        lv = 20 * np.log10(max(rms, 1e-5))
        S['lvl'][i] = max(lv, S['lvl'].get(i, -100.0) - 1.0)     # fast attack, slow release meter
        status[i]['level_db'] = S['lvl'][i]
    scriptOp.appendChan('phones_l').vals = np.clip(ph[0], -1, 1).astype(np.float32)
    scriptOp.appendChan('phones_r').vals = np.clip(ph[1], -1, 1).astype(np.float32)

    tnow = T / SR
    since = np.mod(tnow, interval)
    m.STATUS.update(n=n, t=tnow, lap=lap, bird=bird_now, speakers=status, play=play,
                    since_call=since, nextcall=interval - since, interval=interval)
    return


def restart():
    S['T'] = 0
    S['filt'].clear()
    S['alpha'].clear()
