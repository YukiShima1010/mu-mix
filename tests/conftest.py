import threading

import numpy as np
import pytest

from mu_mix.separation.base import STEM_NAMES, SeparationResult


class FakeSeparator:
    """テスト用: 入力をそのまま 6 等分した値をステムとして返す。"""

    samplerate = 44100

    def __init__(self) -> None:
        self.calls = 0

    def separate(self, audio, samplerate, mode, progress=None, cancel=None):
        self.calls += 1
        if progress:
            progress(0.5)
            progress(1.0)
        if audio.shape[0] == 1:
            audio = np.repeat(audio, 2, axis=0)
        stems = {name: (audio / len(STEM_NAMES)).astype(np.float32) for name in STEM_NAMES}
        return SeparationResult(stems=stems, samplerate=samplerate, device="fake")


@pytest.fixture
def fake_separator():
    return FakeSeparator()


@pytest.fixture
def cancel_event():
    return threading.Event()


@pytest.fixture(autouse=True)
def _isolated_prefs(tmp_path, monkeypatch):
    """実際の設定ファイルを読み書きしない。"""
    monkeypatch.setenv("MU_MIX_PREFS", str(tmp_path / "settings.json"))


@pytest.fixture(autouse=True, scope="session")
def _qt_offscreen():
    """GUI テストは画面なしで動かす。"""
    import os

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ.setdefault("MU_MIX_AUDIO", "null")
