import numpy as np

from mu_mix.audio.transport import Transport

SR = 44100
ONES = np.ones(6, np.float32)


def _ramp_stems(n=SR * 2):
    """位置がそのまま値になるステム（1 本目だけ）。読み出し位置の検証用。"""
    stems = np.zeros((6, 2, n), np.float32)
    stems[0] = np.arange(n, dtype=np.float32)[None, :]
    return stems


def test_read_advances_and_finishes():
    t = Transport(_ramp_stems(1000), SR)
    out = t.read(600, ONES)
    assert out[0, 599] == 599
    out = t.read(600, ONES)
    assert t.finished
    assert out[0, 399] == 999
    assert np.all(out[:, 400:] == 0)


def test_seek_clamps():
    t = Transport(_ramp_stems(1000), SR)
    t.seek(-5)
    assert t.pos == 0
    t.seek(5000)
    assert t.pos == 1000 and t.finished
    t.seek(10)
    assert not t.finished
    assert t.read(1, ONES)[0, 0] == 10


def test_loop_wraps_to_a():
    t = Transport(_ramp_stems(), SR)
    a, b = 10000, 20000
    assert t.set_loop(a, b)
    t.loop_enabled = True
    t.seek(19000)
    out = t.read(3000, ONES)[0]
    # 1000 サンプル後に A に戻り、続きは A+0, A+1, ...
    assert out[1000] == a
    assert out[2999] == a + 1999
    # クロスフェードの終わりは A の直前の値（A-1）
    assert out[999] == a - 1
    assert not t.finished


def test_loop_crossfade_is_smooth():
    sr = SR
    x = np.sin(2 * np.pi * 220 * np.arange(sr * 3) / sr).astype(np.float32)
    stems = np.zeros((6, 2, len(x)), np.float32)
    stems[0] = x
    t = Transport(stems, sr)
    t.set_loop(int(0.5 * sr), int(1.2345 * sr))  # 位相がずれる区間
    t.loop_enabled = True
    out = np.concatenate([t.read(512, ONES)[0] for _ in range(200)])
    step_limit = 2 * np.pi * 220 / sr * 1.5  # 正弦波 1 サンプルの最大変化の 1.5 倍
    assert np.abs(np.diff(out)).max() < step_limit


def test_loop_outside_position_jumps_to_a():
    t = Transport(_ramp_stems(), SR)
    assert t.set_loop(5000, 15000)
    t.loop_enabled = True
    assert t.read(1, ONES)[0, 0] == 5000


def test_too_short_loop_is_rejected():
    t = Transport(_ramp_stems(), SR)
    assert not t.set_loop(100, 200)
    assert t.loop is None


def test_peaks_follow_gain():
    t = Transport(_ramp_stems(1000), SR)
    gains = np.zeros(6, np.float32)
    gains[0] = 0.5
    t.read(10, gains)
    t.read(10, gains)
    assert t.last_peaks[0, 0] == 0.5 * 19
    assert t.last_peaks.shape == (6, 2)
