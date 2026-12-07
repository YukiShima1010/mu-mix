"""実際に htdemucs_6s で分離する重いテスト。``uv run pytest -m slow`` で実行する。

初回はモデル（約 50 MB）をダウンロードする。Raspberry Pi 5 の CPU で 30 秒ほどかかる。
"""

import numpy as np
import pytest

from mu_mix.separation.base import STEM_NAMES, SeparationMode

pytestmark = pytest.mark.slow
SR = 44100


def _synth(seconds=8.0):
    """ベース（55Hz）とキック・ハイハットだけの合成音。"""
    t = np.arange(int(SR * seconds)) / SR
    bass = 0.4 * np.sin(2 * np.pi * 55 * t) * (0.5 + 0.5 * np.sign(np.sin(2 * np.pi * 2 * t)))
    drums = np.zeros_like(t)
    n = np.arange(int(0.15 * SR))
    kick = 0.8 * np.sin(2 * np.pi * (120 * np.exp(-n / 2000)) * n / SR) * np.exp(-n / 3000)
    for k in range(int(seconds * 2)):
        i = int(k * 0.5 * SR)
        drums[i : i + len(n)] += kick[: len(drums) - i]
    mix = 0.6 * (bass + drums)
    return np.stack([mix, mix]).astype(np.float32)


def test_htdemucs_6s_separates_bass_and_drums():
    from mu_mix.separation.demucs_engine import DemucsSeparator

    audio = _synth()
    progress = []
    result = DemucsSeparator(device="cpu").separate(
        audio, SR, SeparationMode.FAST, progress=progress.append
    )
    assert set(result.stems) == set(STEM_NAMES)
    assert result.samplerate == SR
    rms = {k: float(np.sqrt((v**2).mean())) for k, v in result.stems.items()}
    for v in result.stems.values():
        assert v.shape == audio.shape
        assert np.isfinite(v).all()
    # ベースとドラムに音が集まり、他のパートはほぼ無音になるはず
    assert rms["bass"] > 3 * max(rms["vocals"], rms["guitar"], rms["piano"])
    assert rms["drums"] > 2 * max(rms["vocals"], rms["guitar"], rms["piano"])
    assert progress[-1] == 1.0
    assert progress == sorted(progress)


def test_mono_input_and_resampling():
    from mu_mix.separation.demucs_engine import DemucsSeparator

    mono_48k = np.zeros((1, 48000 * 2), np.float32)
    result = DemucsSeparator(device="cpu").separate(mono_48k, 48000, SeparationMode.FAST)
    assert result.samplerate == SR
    assert result.stems["bass"].shape == (2, SR * 2)
