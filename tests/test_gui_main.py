import time

import numpy as np
import pytest
from audio_helpers import SR, make_stems
from PySide6.QtWidgets import QMessageBox

from mu_mix.audio.io import save_wav
from mu_mix.gui.main_window import MainWindow
from mu_mix.separation.base import STEM_NAMES, SeparationCancelled, SeparationResult


class SlowFakeSeparator:
    """進捗を出しながら 6 等分を返す。cancel に反応する。"""

    def __init__(self, steps=5, delay=0.02):
        self.steps, self.delay = steps, delay
        self.calls = 0

    def separate(self, audio, samplerate, mode, progress=None, cancel=None):
        self.calls += 1
        for i in range(self.steps):
            if cancel is not None and cancel.is_set():
                raise SeparationCancelled()
            time.sleep(self.delay)
            if progress:
                progress((i + 1) / self.steps)
        if audio.shape[0] == 1:
            audio = np.repeat(audio, 2, axis=0)
        stems = {n: (audio / 6).astype(np.float32) for n in STEM_NAMES}
        return SeparationResult(stems, samplerate, "fake")


@pytest.fixture
def song(tmp_path):
    return save_wav(tmp_path / "曲.wav", make_stems(2.0).sum(axis=0), SR)


@pytest.fixture
def make_window(qtbot, tmp_path, monkeypatch):
    errors = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: errors.append(a[2]))
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.StandardButton.Yes)

    def make(separator=None, mode_index=1):
        sep = separator or SlowFakeSeparator()
        w = MainWindow(output_root=tmp_path / "out", separator_factory=lambda **k: ("fake", sep))
        w.errors = errors
        w.sep = sep
        w.mode_combo.setCurrentIndex(
            mode_index
        )  # M3 のテストは「高速」で行う（段階は M4 のテスト）
        qtbot.addWidget(w)
        return w

    return make


def _wait_loaded(qtbot, w):
    qtbot.waitUntil(lambda: w.player is not None and not w._busy(), timeout=10000)


def test_open_separates_and_shows_mixer(qtbot, make_window, song):
    w = make_window()
    assert w.stack.currentIndex() == 0  # 案内表示
    w.open_file(song)
    assert w.title_label.text() == "曲"
    _wait_loaded(qtbot, w)
    assert w.stack.currentIndex() == 1
    assert w.sep.calls == 1
    assert "分離しました" in w.status_label.text()
    assert w.player.duration_sec == pytest.approx(2.0)
    assert (tmp := w.track.stem_set.directory).is_dir() and len(list(tmp.glob("*.wav"))) == 6


def test_reopen_reuses_stems(qtbot, make_window, song):
    w = make_window()
    w.open_file(song)
    _wait_loaded(qtbot, w)
    first = w.player
    w.open_file(song)
    qtbot.waitUntil(lambda: w.player is not first, timeout=10000)
    assert w.sep.calls == 1
    assert "保存済み" in w.status_label.text()


def test_controls_reach_player(qtbot, make_window, song):
    w = make_window()
    w.open_file(song)
    _wait_loaded(qtbot, w)
    w.strips["bass"].fader.setValue(None, emit=True)
    w.strips["drums"].mute.click()
    w.strips["guitar"].solo.click()
    w.master_strip.fader.setValue(-3.0, emit=True)
    st = w.player.state
    assert st.gains_db["bass"] is None and st.mutes["drums"] and st.solos["guitar"]
    assert st.master_db == -3.0
    w.transport.speed_slider.setValue(16)
    w.toggle_play()
    qtbot.waitUntil(lambda: w.player.speed == 0.8, timeout=3000)
    assert w.player.playing


def test_loop_and_seek(qtbot, make_window, song):
    w = make_window()
    w.open_file(song)
    _wait_loaded(qtbot, w)
    w.waveform.loopSelected.emit(0.5, 1.5)
    assert w.loop == (0.5, 1.5) and w.loop_enabled
    assert w.transport.loop_btn.isChecked()
    w.set_loop_enabled(False)
    assert not w.loop_enabled
    w.waveform.loopCleared.emit()
    assert w.loop is None
    w.seek(1.0)
    w.toggle_play()
    qtbot.waitUntil(lambda: 0.9 < w.player.position_sec < 1.6, timeout=3000)


def test_unsupported_file_shows_error(qtbot, make_window, tmp_path):
    w = make_window()
    bad = tmp_path / "memo.txt"
    bad.write_text("x")
    w.open_file(bad)
    assert w.errors and "対応していない形式" in w.errors[0]
    assert w.player is None


def test_too_long_file_shows_error(qtbot, make_window, tmp_path, monkeypatch):
    import mu_mix.gui.main_window as mw

    monkeypatch.setattr(mw, "MAX_DURATION_SEC", 1)
    w = make_window()
    w.open_file(save_wav(tmp_path / "long.wav", np.zeros((2, SR * 2), np.float32), SR))
    assert w.errors and "長すぎます" in w.errors[0]


def test_cancel_separation(qtbot, make_window, song):
    w = make_window(SlowFakeSeparator(steps=200, delay=0.02))
    w.open_file(song)
    qtbot.waitUntil(lambda: w.progress.value() > 0, timeout=5000)
    w.cancel_job()
    qtbot.waitUntil(lambda: w.status_label.text() == "キャンセルしました", timeout=5000)
    assert w.player is None


def test_failed_separation_shows_error(qtbot, make_window, song):
    class Boom:
        def separate(self, *a, **k):
            raise ValueError("こわれた")

    w = make_window(Boom())
    w.open_file(song)
    qtbot.waitUntil(lambda: bool(w.errors), timeout=5000)
    assert "こわれた" in w.errors[0]


def test_mode_switch_runs_hq(qtbot, make_window, song):
    w = make_window()
    w.open_file(song)
    _wait_loaded(qtbot, w)
    w.mode_combo.setCurrentIndex(2)  # 高品質
    qtbot.waitUntil(lambda: w.track.stem_set.mode.value == "hq", timeout=10000)
    assert w.sep.calls == 2
