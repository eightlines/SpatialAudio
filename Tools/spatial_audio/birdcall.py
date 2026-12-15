"""Synthesise a short, clean bird call (mono, 48 kHz, 16-bit WAV).

Usage: python birdcall.py [out.wav]

The call is a two-note whistle ("fee-bee") followed by a quick trill. It is
built from frequency-swept sines with a little vibrato and a weak 2nd harmonic,
so it reads as a bird and has a bright spectrum that shows distance filtering.
"""
import sys
import wave
import numpy as np

SR = 48000


def note(f0, f1, dur, vib=0.0, vib_rate=0.0, amp=1.0, attack=0.012, release=0.04, h2=0.12):
    n = int(dur * SR)
    t = np.arange(n) / SR
    # exponential sweep f0 -> f1
    f = f0 * (f1 / f0) ** (t / dur)
    if vib:
        f = f * (1 + vib * np.sin(2 * np.pi * vib_rate * t))
    ph = 2 * np.pi * np.cumsum(f) / SR
    sig = np.sin(ph) + h2 * np.sin(2 * ph)
    env = np.ones(n)
    a = int(attack * SR); r = int(release * SR)
    env[:a] = np.sin(np.linspace(0, np.pi / 2, a)) ** 2
    env[-r:] = np.cos(np.linspace(0, np.pi / 2, r)) ** 2
    return amp * sig * env


def silence(d):
    return np.zeros(int(d * SR))


def make_call():
    parts = [
        note(4300, 4150, 0.22, vib=0.006, vib_rate=28, amp=0.9),   # "fee"
        silence(0.05),
        note(3550, 3350, 0.26, vib=0.008, vib_rate=24, amp=0.8),   # "bee"
        silence(0.09),
    ]
    for i in range(6):                                            # trill
        parts.append(note(5200 - i * 120, 3600 - i * 80, 0.045, amp=0.55 - i * 0.04, attack=0.004, release=0.02, h2=0.2))
        parts.append(silence(0.025))
    sig = np.concatenate(parts)
    sig /= np.max(np.abs(sig))
    return (sig * 0.89).astype(np.float32)


def write_wav(path, data, sr=SR, channels=1):
    data = np.asarray(data, dtype=np.float32)
    pcm = (np.clip(data, -1, 1) * 32767).astype("<i2")
    with wave.open(path, "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "BirdCall.wav"
    c = make_call()
    write_wav(out, c)
    print(out, len(c) / SR, "s")
