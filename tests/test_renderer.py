import numpy as np
import pytest
from audio_helpers import SR, make_stems, peak_freq

from mu_mix.audio.mixer import MixerState
from mu_mix.audio.renderer import EnableLoop, Renderer, Seek, SetLoop, SetSpeed


def _render(r, blocks, n=512):
    return np.concatenate([r.render(n) for _ in range(blocks)], axis=1)


def test_unity_render_equals_mix():
    stems = make_stems(1.0)
    r = Renderer(stems, SR)
    out = _render(r, 20)
    expected = stems.sum(axis=0)[:, : out.shape[1]]
    np.testing.assert_allclose(out, expected, atol=1e-5)


def test_solo_bass_gives_bass_frequency():
    stems = make_stems(1.0)
    state = MixerState()
    state.set_solo("bass", True)  # 400 Hz
    out = _render(Renderer(stems, SR, state), 40)
    assert peak_freq(out[0]) == pytest.approx(400, abs=5)


def test_seek_fades_in():
    stems = make_stems(2.0)
    r = Renderer(stems, SR)
    r.render(512)
    r.post(Seek(SR))
    out = r.render(512)
    assert abs(out[0, 0]) < 0.01
    assert r.transport.pos == SR + 512


def test_speed_switch_has_no_click():
    stems = make_stems(4.0)
    r = Renderer(stems, SR)
    chunks = [r.render(512) for _ in range(20)]
    r.post(SetSpeed(0.8))
    chunks += [r.render(512) for _ in range(60)]
    r.post(SetSpeed(1.0))
    chunks += [r.render(512) for _ in range(40)]
    y = np.concatenate(chunks, axis=1)[0]
    # 6 本の正弦波（最大 700 Hz・振幅 0.1）の和の最大傾き
    max_slope = sum(2 * np.pi * f / SR * 0.1 for f in [200, 300, 400, 500, 600, 700])
    assert np.abs(np.diff(y)).max() < max_slope * 1.5
    assert r.speed == 1.0


def test_switch_back_to_unity_does_not_skip_audio():
    stems = make_stems(4.0)
    r = Renderer(stems, SR)
    r.post(SetSpeed(0.5))
    _render(r, 40)
    pos_before = r.transport.pos
    lag = r.latency_samples()
    r.post(SetSpeed(1.0))
    r.render(512)
    # WSOLA が先読みしていた分だけ戻ってから素通しで再開している
    assert r.transport.pos <= pos_before - lag + 512 + r._fade


def test_loop_via_commands():
    stems = make_stems(3.0)
    r = Renderer(stems, SR)
    r.post(SetLoop(SR // 2, SR))
    r.post(EnableLoop(True))
    for _ in range(200):
        r.render(512)
        assert SR // 2 <= r.transport.pos <= SR
    r.post(SetLoop(None))
    r.render(512)
    assert r.transport.loop is None


def test_render_all_length_and_speed():
    stems = make_stems(1.0)
    r = Renderer(stems, SR)
    r.post(SetSpeed(0.5))
    out = r.render_all()
    assert out.shape[1] == 2 * SR
    # 6 本の周波数（200〜700 Hz）がそのまま残っている（音程が変わっていない）
    spec = np.abs(np.fft.rfft(out[0, SR // 2 : SR // 2 + 32768]))
    freqs = np.fft.rfftfreq(32768, 1 / SR)
    top = sorted(freqs[np.argsort(spec)[-60:]])
    for f in [200, 300, 400, 500, 600, 700]:
        assert min(abs(t - f) for t in top) < 5


def test_master_and_limiter():
    stems = make_stems(1.0) * 10  # 大きすぎる音
    state = MixerState()
    r = Renderer(stems, SR, state)
    out = _render(r, 20)
    assert np.abs(out).max() <= 1.0
    state.set_master_db(None)
    out = _render(r, 4)
    assert np.abs(out[:, 512:]).max() == 0.0
