"""Render what each virtual microphone "hears" of the looping bird.

Pure numpy, so it runs inside the Unreal editor's Python or a normal Python 3.

Input is a scene JSON (written by ue_render_mics.py from the level):

    {
      "sample_rate": 48000,
      "lap_seconds": 24.0,            # one trip round the spline
      "call_interval": 3.0,           # a call starts every N seconds (lap must be a multiple)
      "speed_of_sound": 34300.0,      # cm/s
      "ref_distance": 100.0,          # cm, gain 1.0 at or inside this distance (UE Inverse model)
      "lpf": {"radius_min": 200, "radius_max": 2000, "freq_min": 20000, "freq_max": 5000},
      "call_wav": "SourceAudio/BirdCall.wav",
      "path": [[t, x, y, z], ...],    # bird position over one lap, cm, uniform in t
      "mics": [{"index": 1, "name": "Floor Front Left", "pos": [x, y, z]}, ...],
      "listener": [0, 0, 0]
    }

For every microphone the renderer models, per output sample:
  * propagation delay d/c (solved for the emission time, so Doppler falls out),
  * inverse-distance gain min(1, ref/d), the same law as the UE attenuation asset,
  * air absorption as a one-pole low-pass whose cutoff maps linearly from
    freq_min at radius_min to freq_max at radius_max (UE "Linear" absorption).

The signal is periodic over one lap, so every file loops seamlessly.
All channels share one normalisation factor, so their relative levels are real.
"""
import json
import os
import sys
import wave

import numpy as np


def read_wav_mono(path):
    with wave.open(path, "rb") as w:
        sr = w.getframerate(); ch = w.getnchannels(); sw = w.getsampwidth()
        raw = w.readframes(w.getnframes())
    if sw != 2:
        raise ValueError("expected 16-bit wav")
    a = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    if ch > 1:
        a = a.reshape(-1, ch).mean(axis=1)
    return a, sr


def write_wav(path, data, sr):
    data = np.asarray(data, dtype=np.float32)
    ch = 1 if data.ndim == 1 else data.shape[1]
    pcm = (np.clip(data, -1, 1) * 32767).astype("<i2")
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with wave.open(path, "wb") as w:
        w.setnchannels(ch); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes(pcm.tobytes())


def periodic_source(call, sr, interval):
    """One call period: the call followed by silence."""
    n = int(round(interval * sr))
    buf = np.zeros(n, dtype=np.float32)
    m = min(len(call), n)
    buf[:m] = call[:m]
    return buf


def render_point(pos, path_t, path_xyz, src_period, sr, lap, c, ref, lpf):
    n = int(round(lap * sr))
    t = np.arange(n) / sr
    P = len(src_period)

    def bird_at(te):
        tt = np.mod(te, lap)
        return np.stack([np.interp(tt, path_t, path_xyz[:, k], period=lap) for k in range(3)], axis=1)

    pos = np.asarray(pos, dtype=np.float64)
    # solve t - te = d(te)/c by fixed-point iteration (converges fast: v << c)
    te = t.copy()
    for _ in range(4):
        d = np.linalg.norm(bird_at(te) - pos, axis=1)
        te = t - d / c
    d = np.maximum(np.linalg.norm(bird_at(te) - pos, axis=1), 1.0)

    # fractional read of the periodic source at the emission time
    idx = np.mod(te * sr, P)
    i0 = np.floor(idx).astype(np.int64); fr = idx - i0
    x = src_period[i0 % P] * (1 - fr) + src_period[(i0 + 1) % P] * fr

    gain = np.minimum(1.0, ref / d)
    x = x * gain

    # air absorption: time-varying one-pole low-pass, run twice for a seamless loop
    rmin, rmax = lpf["radius_min"], lpf["radius_max"]
    fmin, fmax = lpf["freq_min"], lpf["freq_max"]
    a = np.clip((d - rmin) / max(rmax - rmin, 1e-6), 0, 1)
    fc = fmin + (fmax - fmin) * a
    alpha = 1.0 - np.exp(-2 * np.pi * fc / sr)
    # numpy has no IIR with varying coefficients, so loop over plain floats (a few seconds).
    # Pre-roll the end of the lap first so the filter state wraps round seamlessly.
    xs = x.tolist(); al = alpha.tolist(); y = [0.0] * n; state = 0.0
    for k in range(max(0, n - 4096), n):
        state += al[k] * (xs[k] - state)
    for k in range(n):
        state += al[k] * (xs[k] - state)
        y[k] = state
    return np.asarray(y, dtype=np.float32), d, gain


HEAD_RADIUS = 8.75  # cm


def render_binaural(center, path_t, path_xyz, src_period, sr, lap, c, ref, lpf):
    """Stereo headphone render at the centre, head facing +X (front), +Y is the right ear.

    Each ear is rendered as its own point 8.75 cm either side of the centre, which gives the
    interaural time difference. On top, a Brown-Duda spherical head-shadow filter per ear
    (one pole, one zero, steered by the angle between the ear axis and the bird) gives the
    level and tone difference between the ears. No pinna model, so elevation and
    front/back cues are weak.
    """
    center = np.asarray(center, dtype=np.float64)
    out = []
    w0 = (c / 100.0) / (HEAD_RADIUS / 100.0)      # rad/s, c in m/s over radius in m
    K = 2.0 * sr
    lap_n = int(round(lap * sr))
    t = np.arange(lap_n) / sr
    for side in (-1.0, 1.0):                      # left ear (-Y), right ear (+Y)
        ear_dir = np.array([0.0, side, 0.0])
        ear = center + ear_dir * HEAD_RADIUS
        y, d, g = render_point(ear, path_t, path_xyz, src_period, sr, lap, c, ref, lpf)
        # angle between the ear axis and the direction to the bird (at arrival time, close enough)
        tt = np.mod(t - d / c, lap)
        bird = np.stack([np.interp(tt, path_t, path_xyz[:, k], period=lap) for k in range(3)], axis=1)
        v = bird - center
        v /= np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-6)
        theta = np.degrees(np.arccos(np.clip(v @ ear_dir, -1, 1)))  # 0 = straight at this ear
        alpha = (1 + 0.1 / 2) + (1 - 0.1 / 2) * np.cos(np.radians(theta / 150.0 * 180.0))
        # bilinear transform of H(s) = (1 + alpha s / 2w0) / (1 + s / 2w0)
        b0 = (2 * w0 + alpha * K); b1 = (2 * w0 - alpha * K)
        a0 = (2 * w0 + K); a1 = (2 * w0 - K)
        B0 = (b0 / a0).tolist(); B1 = (b1 / a0).tolist(); A1 = a1 / a0
        xs = y.tolist(); o = [0.0] * lap_n; xp = 0.0; yp = 0.0
        for k in range(max(0, lap_n - 4096), lap_n):
            yp = B0[k] * xs[k] + B1[k] * xp - A1 * yp; xp = xs[k]
        for k in range(lap_n):
            yp = B0[k] * xs[k] + B1[k] * xp - A1 * yp; xp = xs[k]; o[k] = yp
        out.append(np.asarray(o, dtype=np.float32))
    return np.stack(out, axis=1)


def render(scene, project_dir, out_dir):
    sr = int(scene.get("sample_rate", 48000))
    lap = float(scene["lap_seconds"]); interval = float(scene["call_interval"])
    c = float(scene.get("speed_of_sound", 34300.0)); ref = float(scene.get("ref_distance", 100.0))
    lpf = scene["lpf"]
    call, csr = read_wav_mono(os.path.join(project_dir, scene["call_wav"]))
    if csr != sr:
        # simple linear resample
        tt = np.arange(int(len(call) * sr / csr)) / sr
        call = np.interp(tt, np.arange(len(call)) / csr, call).astype(np.float32)
    src = periodic_source(call, sr, interval)
    path = np.asarray(scene["path"], dtype=np.float64)
    path_t, path_xyz = path[:, 0], path[:, 1:4]

    outs, report = [], []
    points = [(m["index"], m["name"], m["pos"]) for m in scene["mics"]]
    points.append((0, "Listener Center", scene.get("listener", [0, 0, 0])))
    for index, name, pos in points:
        y, d, g = render_point(pos, path_t, path_xyz, src, sr, lap, c, ref, lpf)
        outs.append(y)
        report.append({"index": index, "name": name, "pos": pos,
                       "distance_cm": [float(d.min()), float(d.max())],
                       "gain_db": [float(20 * np.log10(g.min())), float(20 * np.log10(g.max()))]})

    binaural = render_binaural(scene.get("listener", [0, 0, 0]), path_t, path_xyz, src, sr, lap, c, ref, lpf)

    peak = max(float(np.abs(o).max()) for o in outs)
    norm = (10 ** (-1 / 20)) / peak if peak > 0 else 1.0   # -1 dBFS for the loudest channel
    files = []
    for (index, name, _), y, r in zip(points, outs, report):
        fn = ("Mic_%d_%s.wav" % (index, name.replace(" ", ""))) if index else "Listener_Center.wav"
        write_wav(os.path.join(out_dir, fn), y * norm, sr)
        r["file"] = fn; files.append(fn)
    eight = np.stack([o * norm for o in outs[:8]], axis=1)
    write_wav(os.path.join(out_dir, "Mics_8ch.wav"), eight, sr)
    # headphones: normalised on its own (it is listened to alone, not against the corners)
    bpeak = float(np.abs(binaural).max())
    write_wav(os.path.join(out_dir, "Center_Binaural.wav"), binaural * ((10 ** (-1 / 20)) / bpeak if bpeak > 0 else 1.0), sr)
    files.append("Center_Binaural.wav")
    info = {"sample_rate": sr, "lap_seconds": lap, "call_interval": interval,
            "normalisation_db": float(20 * np.log10(norm)), "channels": report,
            "eight_channel_file": "Mics_8ch.wav (channel N = Mic N)",
            "headphones_file": "Center_Binaural.wav (stereo, head at the centre facing +X)"}
    with open(os.path.join(out_dir, "recordings.json"), "w") as f:
        json.dump(info, f, indent=2)
    return info


if __name__ == "__main__":
    scene_path = sys.argv[1]
    project = sys.argv[2] if len(sys.argv) > 2 else os.getcwd()
    out = sys.argv[3] if len(sys.argv) > 3 else os.path.join(project, "Recordings")
    info = render(json.load(open(scene_path)), project, out)
    print(json.dumps(info, indent=2))
