import numpy as np
import pytest
from audio_helpers import SR, peak_freq, sine, stereo

from mu_mix.audio.timestretch import Wsola, clamp_speed


def _run(x, speed, out_len=None):
    ts = Wsola(channels=x.shape[0])
    ts.speed = speed
    pos, chunks = 0, []
    total_out = out_len or int(x.shape[1] / speed) - ts.latency * 2
    got = 0
    while got < total_out:
        need = ts.input_needed()
        if need:
            seg = x[:, pos : pos + need]
            if seg.shape[1] < need:
                seg = np.pad(seg, ((0, 0), (0, need - seg.shape[1])))
            ts.push(seg)
            pos += need
        y = ts.step()
        chunks.append(y)
        got += y.shape[1]
    return np.concatenate(chunks, axis=1), pos


def test_clamp_speed():
    assert clamp_speed(0.1) == 0.5
    assert clamp_speed(2.0) == 1.5
    assert clamp_speed(0.83) == 0.85
    assert clamp_speed(0.77) == 0.75


@pytest.mark.parametrize("speed", [0.5, 0.75, 1.25, 1.5])
def test_length_scales_with_speed(speed):
    x = stereo(sine(440, 4.0))
    y, consumed = _run(x, speed, out_len=SR * 2)
    # 出力 2 秒ぶんで消費した入力 ≒ 2 秒 × 速度（先読み分の誤差を許す）
    ts = Wsola()
    assert abs(consumed - SR * 2 * speed) < ts.latency + ts.hop


@pytest.mark.parametrize("speed", [0.5, 0.8, 1.3])
def test_pitch_is_preserved(speed):
    x = stereo(sine(440, 4.0))
    y, _ = _run(x, speed, out_len=SR * 2)
    f = peak_freq(y[0, SR // 2 :])
    assert f == pytest.approx(440, abs=6)


def test_unity_speed_reconstructs_input():
    rng = np.random.default_rng(0)
    x = rng.standard_normal((2, SR)).astype(np.float32) * 0.1
    y, _ = _run(x, 1.0, out_len=SR // 2)
    # 先頭（窓の立ち上がり 1 ホップ）を除けば入力と一致
    hop = Wsola().hop
    np.testing.assert_allclose(y[:, hop : SR // 2], x[:, hop : SR // 2], atol=1e-5)


def test_no_large_jumps_when_slowed():
    x = stereo(sine(220, 3.0))
    y, _ = _run(x, 0.7, out_len=SR * 3)
    d = np.abs(np.diff(y[0, 4096:]))
    assert d.max() < 2 * np.pi * 220 / SR * 0.5 * 2.0  # 振幅 0.5 の正弦波の最大傾きの 2 倍


def test_speed_change_mid_stream():
    x = stereo(sine(330, 4.0))
    ts = Wsola()
    pos, chunks = 0, []
    for k in range(120):
        ts.speed = 1.0 if k < 40 else (0.6 if k < 80 else 1.4)
        need = ts.input_needed()
        if need:
            ts.push(x[:, pos : pos + need])
            pos += need
        chunks.append(ts.step())
    y = np.concatenate(chunks, axis=1)[0, 4096:]
    assert np.abs(np.diff(y)).max() < 2 * np.pi * 330 / SR * 0.5 * 2.0


def test_step_without_input_raises():
    with pytest.raises(RuntimeError):
        Wsola().step()


def test_buffer_does_not_grow():
    x = stereo(sine(440, 10.0))
    ts = Wsola()
    ts.speed = 0.5
    pos = 0
    for _ in range(300):
        need = ts.input_needed()
        if need:
            ts.push(x[:, pos : pos + need])
            pos += need
        ts.step()
    assert ts._buf.shape[1] < ts.frame * 3
