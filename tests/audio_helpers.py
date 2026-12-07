import numpy as np

SR = 44100


def sine(freq, seconds, sr=SR, amp=0.5):
    t = np.arange(int(sr * seconds)) / sr
    return (amp * np.sin(2 * np.pi * freq * t)).astype(np.float32)


def stereo(x):
    return np.stack([x, x])


def peak_freq(x, sr=SR):
    seg = x[: 1 << int(np.log2(len(x)))]
    spec = np.abs(np.fft.rfft(seg * np.hanning(len(seg))))
    return np.fft.rfftfreq(len(seg), 1 / sr)[int(np.argmax(spec))]


def make_stems(seconds=2.0, sr=SR):
    """パートごとに周波数の違う正弦波（vocals=200Hz, drums=300Hz, ...）。"""
    freqs = [200, 300, 400, 500, 600, 700]
    return np.stack([stereo(sine(f, seconds, sr, amp=0.1)) for f in freqs])
