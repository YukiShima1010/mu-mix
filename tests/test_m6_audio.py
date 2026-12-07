"""M6: キー変更・ループ前の間・左右のピーク。"""

import numpy as np
import pytest
from audio_helpers import SR, make_stems, peak_freq, sine, stereo

from mu_mix.audio.export import export_mix
from mu_mix.audio.mixer import MixerState
from mu_mix.audio.renderer import EnableLoop, Renderer, SetLoop, SetLoopGap, SetPitch, SetSpeed
from mu_mix.audio.timestretch import Resampler, clamp_semitones
from mu_mix.audio.transport import Transport


def _render(r, blocks, n=512):
    return np.concatenate([r.render(n) for _ in range(blocks)], axis=1)


def _bass_only():
    state = MixerState()
    state.set_solo("bass", True)  # 400 Hz
    return state


@pytest.mark.parametrize(("semitones", "speed"), [(6, 1.0), (-6, 1.0), (3, 0.75), (-2, 1.25)])
def test_pitch_shift_changes_frequency_only(semitones, speed):
    r = Renderer(make_stems(3.0), SR, _bass_only())
    r.post(SetSpeed(speed))
    r.post(SetPitch(semitones))
    out = _render(r, 120)[:, SR // 4 :]
    assert peak_freq(out[0]) == pytest.approx(400 * 2 ** (semitones / 12), rel=0.02)


def test_render_all_length_with_pitch():
    stems = make_stems(2.0)
    r = Renderer(stems, SR)
    r.post(SetSpeed(0.8))
    r.post(SetPitch(4))
    out = r.render_all()
    assert out.shape[1] == pytest.approx(stems.shape[2] / 0.8, abs=2)


def test_pitch_back_to_zero_returns_to_passthrough():
    stems = make_stems(2.0)
    r = Renderer(stems, SR)
    r.post(SetPitch(2))
    _render(r, 10)
    assert r.processing
    r.post(SetPitch(0))
    r.render(512)
    assert not r.processing
    assert clamp_semitones(9) == 6 and clamp_semitones(-7.4) == -6


def test_export_with_semitones(tmp_path):
    path = export_mix(tmp_path / "a.wav", make_stems(1.0), SR, _bass_only(), semitones=-6)
    import soundfile as sf

    audio, _ = sf.read(path)
    assert peak_freq(audio[SR // 4 :, 0].astype(np.float32)) == pytest.approx(282.8, rel=0.02)


def test_resampler_ratio():
    rs = Resampler(1)
    rs.ratio = 2.0
    x = np.arange(100, dtype=np.float32)[None, :]
    out = np.concatenate([rs.process(x[:, :37]), rs.process(x[:, 37:])], axis=1)
    np.testing.assert_allclose(out[0], np.arange(0, 99, 2))


def test_loop_gap_inserts_silence_and_clicks():
    n = SR * 2
    stems = np.zeros((6, 2, n), np.float32)
    stems[0] = stereo(sine(200, 2.0, amp=0.5))
    t = Transport(stems, SR)
    t.set_loop(0, SR // 2)
    t.loop_enabled = True
    t.set_loop_gap(2.0, click=False)
    out = t.read(SR * 3, np.ones(6, np.float32))
    assert np.abs(out[:, : SR // 2 - 500]).max() > 0.4
    assert np.abs(out[:, SR // 2 + 10 : SR // 2 + 2 * SR - 10]).max() == 0  # 2 秒の無音
    assert np.abs(out[:, SR // 2 + 2 * SR + 500 :]).max() > 0.4  # A に戻って再開

    t.seek(0)
    t.set_loop_gap(2.0, click=True)
    out = t.read(SR * 3, np.ones(6, np.float32))
    gap = out[0, SR // 2 + 10 : SR // 2 + 2 * SR - 10]
    assert np.abs(gap).max() > 0.1  # カウント音
    assert np.abs(out[0, SR // 2 + SR // 2]).max() == 0  # カウントの合間は無音


def test_loop_gap_via_renderer_and_stereo_peaks():
    stems = make_stems(2.0)
    stems[:, 1] = 0  # 右チャンネルは無音
    r = Renderer(stems, SR)
    r.post(SetLoop(0, SR // 2))
    r.post(EnableLoop(True))
    r.post(SetLoopGap(1.0))
    r.render(512)
    assert r.transport.loop_gap == SR
    assert r.master_peak[0] > 0 and r.master_peak[1] == 0
    assert r.transport.last_peaks[2, 0] > 0 and r.transport.last_peaks[2, 1] == 0
