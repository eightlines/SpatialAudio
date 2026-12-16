"""Script CHOP callbacks: the live spatial renderer (scriptCHOP 'audio_engine').

A live port of Tools/spatial_audio/render_mics.py, for any number of sound objects (the
'objects' and 'obj_points' tables, see spatial.py). Every cook renders one time slice (the
number of samples of the silent 48 kHz oscillator wired into the input), so the output stays
locked to TouchDesigner's audio clock.

For every speaker, every object and every output sample t:
  * the emission time te solves t - te = d(te)/c (propagation delay, so Doppler falls out);
  * the object's sound is read at te: in Trigger mode each Trigger pulse (or Auto Repeat)
    starts a one-shot voice of its audio file, in Loop mode the file loops from the last
    Trigger (and plays from the start), Stop silences both;
  * gain is the object's Gain times min(1, ref / d), the inverse-distance law of the Unreal
    attenuation asset.
Subwoofers get a low-passed sum of the full-range feeds (non-directional).
The headphone pair is the centre binaural render: two ear points 87.5 mm either side of
the listener, plus a Brown-Duda head-shadow shelf per ear and object (head faces +y).

Output channels: one per speaker (table order: speaker N = channel N), then phones_l, phones_r.
"""
import os
import struct
import numpy as np

SPEED_OF_SOUND = 343000.0     # mm/s (343 m/s, air at about 20 C)
SR = 48000
HEAD_R = 87.5                 # mm
MAX_DELAY = 0.5               # s: a voice is kept this long after its file ends (travel time)
S = {'T': 0, 'bufs': {}, 'obj': {}, 'filt': {}, 'alpha': {}, 'lvl': {}}


def sp():
    return op('spatial').module


def load_wav(path):
    """Mono float64 at 48 kHz from a WAV: 16/24/32-bit PCM or 32/64-bit float."""
    with open(path, 'rb') as f:
        data = f.read()
    if data[:4] != b'RIFF' or data[8:12] != b'WAVE':
        raise ValueError('not a WAV file: %s' % path)
    pos, fmt, raw = 12, None, None
    while pos + 8 <= len(data):
        cid, size = data[pos:pos + 4], struct.unpack('<I', data[pos + 4:pos + 8])[0]
        body = data[pos + 8:pos + 8 + size]
        if cid == b'fmt ':
            tag, ch, sr = struct.unpack('<HHI', body[:8])
            bits = struct.unpack('<H', body[14:16])[0]
            if tag == 0xFFFE and len(body) >= 26:        # WAVE_FORMAT_EXTENSIBLE
                tag = struct.unpack('<H', body[24:26])[0]
            fmt = (tag, ch, sr, bits)
        elif cid == b'data':
            raw = body
        pos += 8 + size + (size & 1)
    if fmt is None or raw is None:
        raise ValueError('WAV without fmt/data: %s' % path)
    tag, ch, sr, bits = fmt
    if tag == 3:
        a = np.frombuffer(raw[:len(raw) // (bits // 8) * (bits // 8)], dtype='<f4' if bits == 32 else '<f8')
        a = a.astype(np.float64)
    elif bits == 16:
        a = np.frombuffer(raw[:len(raw) // 2 * 2], dtype='<i2').astype(np.float64) / 32768.0
    elif bits == 24:
        b = np.frombuffer(raw[:len(raw) // 3 * 3], dtype=np.uint8).reshape(-1, 3).astype(np.int32)
        v = b[:, 0] | (b[:, 1] << 8) | (b[:, 2] << 16)
        a = np.where(v >= 1 << 23, v - (1 << 24), v).astype(np.float64) / 8388608.0
    elif bits == 32:
        a = np.frombuffer(raw[:len(raw) // 4 * 4], dtype='<i4').astype(np.float64) / 2147483648.0
    else:
        raise ValueError('unsupported WAV: %d-bit' % bits)
    if ch > 1:
        a = a[:len(a) // ch * ch].reshape(-1, ch).mean(axis=1)
    if sr != SR:
        tt = np.arange(int(len(a) * SR / sr)) / SR
        a = np.interp(tt, np.arange(len(a)) / sr, a)
    return np.concatenate([a, [0.0, 0.0]])


def buffer(path):
    if not path:
        return None
    if path not in S['bufs']:
        try:
            S['bufs'][path] = load_wav(path)
        except Exception as e:
            debug('audio engine: cannot load %s (%s)' % (path, e))
            S['bufs'][path] = None
    return S['bufs'][path]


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


# ---------------------------------------------------------------- object voices

def update_object(o, now, n):
    """Apply Trigger / Stop / Auto Repeat / mode changes for object o at time now (s)."""
    st = S['obj'].get(o['name'])
    if st is None or st['mode'] != o['mode']:
        st = dict(mode=o['mode'], trig=o['trig'], stop=o['stop'], voices=[], auto=True,
                  loop=now if o['mode'] == 'loop' else None, next_auto=now, last=-1e9)
        S['obj'][o['name']] = st
    if o['trig'] < st['trig'] or o['stop'] < st['stop']:     # the object was re-created
        st['trig'], st['stop'] = o['trig'], o['stop']
    if o['trig'] > st['trig']:
        st['trig'] = o['trig']
        st['auto'] = True
        st['last'] = now
        if o['mode'] == 'loop':
            st['loop'] = now
        else:
            st['voices'].append(now)
            st['next_auto'] = now + o['repeat']
    if o['stop'] > st['stop']:
        st['stop'] = o['stop']
        st['voices'], st['loop'], st['auto'] = [], None, False
    if o['mode'] == 'trigger' and o['repeat'] > 0 and st['auto']:
        end = now + n / SR
        while st['next_auto'] < end:
            st['voices'].append(st['next_auto'])
            st['last'] = st['next_auto']
            st['next_auto'] += o['repeat']
    buf = buffer(o['file'])
    dur = (len(buf) / SR if buf is not None else 0.0) + MAX_DELAY
    st['voices'] = [v for v in st['voices'] if now - v < dur]
    return st


def signal(o, st, te):
    buf = buffer(o['file'])
    x = np.zeros(len(te))
    if buf is None:
        return x
    L = len(buf)
    if st['loop'] is not None:
        ph = np.mod(te - st['loop'], (L - 2) / SR) * SR
        i0 = np.floor(ph).astype(np.int64)
        fr = ph - i0
        x += np.where(te >= st['loop'], buf[i0] * (1 - fr) + buf[i0 + 1] * fr, 0.0)
    for v in st['voices']:
        idx = (te - v) * SR
        ok = (idx >= 0) & (idx < L - 1)
        if not ok.any():
            continue
        i0 = np.clip(np.floor(idx).astype(np.int64), 0, L - 2)
        fr = idx - np.floor(idx)
        x += np.where(ok, buf[i0] * (1 - fr) + buf[i0 + 1] * fr, 0.0)
    return x


def audible(o, st):
    return buffer(o['file']) is not None and (st['loop'] is not None or len(st['voices']) > 0)


def render_point(pos, t, ctx):
    """Every audible object as heard at pos: a list of (object, signal x gain, emission positions)."""
    c = ctx['c']
    out = []
    for o, st in ctx['objs']:
        if not audible(o, st):
            continue
        te = t.copy()
        for _ in range(3):
            d = np.linalg.norm(sp().obj_pos(o, te) - pos, axis=1)
            te = t - d / c
        b = sp().obj_pos(o, te)
        d = np.maximum(np.linalg.norm(b - pos, axis=1), 1.0)
        g = np.minimum(1.0, ctx['ref'] / d) * 10 ** (o['gain_db'] / 20.0)
        out.append((o, signal(o, st, te) * g, b))
    return out


def binaural(t, ctx, n):
    L0 = ctx['listener']
    fc = ctx['c'] / (np.pi * HEAD_R)                  # ~1.25 kHz shelf corner
    a_head = 1.0 - np.exp(-2 * np.pi * fc / SR)
    out = []
    for side, nm in ((-1.0, 'L'), (1.0, 'R')):
        ed = np.array([side, 0.0, 0.0])               # ears along x, head faces +y
        y = np.zeros(n)
        for o, x, b in render_point(L0 + ed * HEAD_R, t, ctx):
            key = nm + o['name']
            v = b.mean(axis=0) - L0
            v = v / max(np.linalg.norm(v), 1e-6)
            theta = np.degrees(np.arccos(np.clip(v @ ed, -1, 1)))
            alpha = 1.05 + 0.95 * np.cos(np.radians(theta / 150.0 * 180.0))
            prev = S['alpha'].get(key, alpha)
            S['alpha'][key] = alpha
            ramp = np.linspace(prev, alpha, n)
            lp, S['filt']['hs' + key] = onepole(x, a_head, S['filt'].get('hs' + key, 0.0))
            y += lp + ramp * (x - lp)
        out.append(y)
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

    spk = m.speakers()
    play = bool(Bp.par.Play)
    T = S['T']
    now = T / SR
    t = (T + np.arange(n)) / SR
    objs = m.objects()
    live = set()
    pairs = []
    for o in objs:
        live.add(o['name'])
        pairs.append((o, update_object(o, now, n if play else 0)))
    for k in [k for k in S['obj'] if k not in live]:          # removed objects
        del S['obj'][k]
    if play:
        S['T'] = T + n

    ctx = dict(objs=pairs, c=SPEED_OF_SOUND, ref=max(float(Bp.par.Refdistance), 1.0),
               listener=m.listener())
    gain = 10 ** (float(Bp.par.Outputgain) / 20.0)
    zeros = np.zeros(n)

    chans, status, full = [], [], []
    for i, s in enumerate(spk):
        if s['type'] == 'subwoofer':
            chans.append(None)
        elif play:
            x = sum((xx for _, xx, _ in render_point(s['pos'], t, ctx)), zeros.copy())
            chans.append(x * gain)
            full.append(chans[-1])
        else:
            chans.append(zeros)
        status.append({'name': s['name'], 'type': s['type']})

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

    # Mute silences every output but keeps the objects moving, the clock and the meters running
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

    ostat = [{'name': o['name'], 'active': 1.0 if audible(o, st) else 0.0,
              'since': now - st['last']} for o, st in pairs]
    m.STATUS.update(n=n, t=now, speakers=status, objects=ostat, play=play)
    return


def restart():
    S['T'] = 0
    S['obj'].clear()
    S['filt'].clear()
    S['alpha'].clear()
