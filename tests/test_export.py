import threading

import numpy as np
import pytest
import soundfile as sf
from audio_helpers import SR, make_stems, peak_freq

from mu_mix.audio.export import ExportError, export_mix
from mu_mix.audio.io import load_audio
from mu_mix.audio.mixer import MixerState
from mu_mix.audio.renderer import RenderCancelled


@pytest.fixture
def stems():
    return make_stems(2.0)


@pytest.mark.parametrize("ext", ["wav", "flac", "mp3"])
def test_formats(tmp_path, stems, ext):
    out = export_mix(tmp_path / f"mix.{ext}", stems, SR, MixerState())
    info = sf.info(str(out))
    assert info.samplerate == SR and info.channels == 2
    assert abs(info.duration - 2.0) < 0.1  # MP3 はエンコーダの遅延で少し伸びる


def test_unity_matches_sum(tmp_path, stems):
    out = export_mix(tmp_path / "mix.wav", stems, SR, MixerState())
    audio, _ = load_audio(out)
    np.testing.assert_allclose(audio, stems.sum(axis=0), atol=1e-4)


def test_speed_changes_length(tmp_path, stems):
    out = export_mix(tmp_path / "slow.wav", stems, SR, MixerState(), speed=0.8)
    assert sf.info(str(out)).frames == int(round(2 * SR / 0.8))


def test_region_and_solo(tmp_path, stems):
    state = MixerState()
    state.set_solo("bass", True)  # 400 Hz
    out = export_mix(tmp_path / "r.wav", stems, SR, state, region_sec=(0.5, 1.5))
    audio, _ = load_audio(out)
    assert audio.shape[1] == SR
    assert peak_freq(audio[0]) == pytest.approx(400, abs=5)


def test_state_is_copied(tmp_path, stems):
    state = MixerState()
    export_mix(tmp_path / "a.wav", stems, SR, state)
    assert state.gains_db["bass"] == 0.0


def test_progress_and_cancel(tmp_path, stems):
    values = []
    export_mix(tmp_path / "p.wav", stems, SR, MixerState(), progress=values.append)
    assert values[-1] == 1.0 and values == sorted(values)
    ev = threading.Event()
    ev.set()
    with pytest.raises(RenderCancelled):
        export_mix(tmp_path / "c.wav", stems, SR, MixerState(), cancel=ev)
    assert not (tmp_path / "c.wav").exists()


def test_bad_inputs(tmp_path, stems):
    with pytest.raises(ExportError, match="形式"):
        export_mix(tmp_path / "x.ogg", stems, SR, MixerState())
    with pytest.raises(ExportError, match="短すぎ"):
        export_mix(tmp_path / "x.wav", stems, SR, MixerState(), region_sec=(1.0, 1.01))
