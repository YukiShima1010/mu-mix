import numpy as np
import pytest
import soundfile as sf
from audio_helpers import SR, make_stems
from PySide6.QtWidgets import QMessageBox
from test_gui_main import SlowFakeSeparator

from mu_mix.audio.io import save_wav
from mu_mix.gui.export_dialog import ExportDialog, ExportOptions
from mu_mix.gui.main_window import STAGED, MainWindow
from mu_mix.project import load_project
from mu_mix.separation.base import SeparationMode


class RecordingFactory:
    def __init__(self, sep):
        self.sep = sep
        self.backgrounds = []

    def __call__(self, background=False):
        self.backgrounds.append(background)
        return "fake", self.sep


@pytest.fixture
def song(tmp_path):
    return save_wav(tmp_path / "song.wav", make_stems(2.0).sum(axis=0), SR)


@pytest.fixture
def window(qtbot, tmp_path, monkeypatch):
    errors = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: errors.append(a[2]))
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.StandardButton.Yes)
    windows = []

    def make(sep=None):
        factory = RecordingFactory(sep or SlowFakeSeparator())
        w = MainWindow(output_root=tmp_path / "out", separator_factory=factory)
        w.factory, w.errors = factory, errors
        qtbot.addWidget(w)
        windows.append(w)
        return w

    yield make
    for w in windows:
        w.close()


def _idle(w):
    return (w.worker is None or not w.worker.is_running()) and (
        w.bg_worker is None or not w.bg_worker.is_running()
    )


def test_default_mode_is_staged(window):
    assert window().current_choice() == STAGED


def test_staged_starts_fast_then_swaps_to_hq(qtbot, window, song):
    w = window(SlowFakeSeparator(steps=10, delay=0.05))
    w.open_file(song)
    qtbot.waitUntil(lambda: w.player is not None, timeout=10000)
    player = w.player
    assert w.track.stem_set.mode == SeparationMode.FAST
    # 高速版で操作できる状態のまま、裏で高品質版を作っている
    w.strips["bass"].fader.setValue(None, emit=True)
    w.set_loop((0.5, 1.5), enable=True)
    qtbot.waitUntil(lambda: w.track.stem_set.mode == SeparationMode.HQ, timeout=10000)
    assert w.player is player  # Player は作り直さない
    assert w.player.state.gains_db["bass"] is None
    assert w.loop == (0.5, 1.5) and w.loop_enabled
    assert "高品質版に切り替えました" in w.bg_row.label.text()
    assert w.factory.backgrounds == [False, True]  # 裏の処理は CPU 控えめ


def test_staged_uses_saved_hq_directly(qtbot, window, song):
    w = window()
    w.open_file(song)
    qtbot.waitUntil(
        lambda: w.track is not None and w.track.stem_set.mode.value == "hq", timeout=10000
    )
    qtbot.waitUntil(lambda: _idle(w), timeout=5000)
    calls = w.factory.sep.calls
    w2 = window(w.factory.sep)
    w2.open_file(song)
    qtbot.waitUntil(lambda: w2.player is not None, timeout=10000)
    assert w2.track.stem_set.mode == SeparationMode.HQ
    assert w2.factory.sep.calls == calls  # 分離していない
    assert w2.bg_worker is None


def test_cancel_background_keeps_fast(qtbot, window, song):
    w = window(SlowFakeSeparator(steps=300, delay=0.02))
    # 高速版は早く終わるよう、最初の分離だけ短くする
    sep = w.factory.sep
    orig = sep.separate

    def separate(audio, sr, mode, progress=None, cancel=None):
        sep.steps = 2 if mode == SeparationMode.FAST else 300
        return orig(audio, sr, mode, progress, cancel)

    sep.separate = separate
    w.open_file(song)
    qtbot.waitUntil(lambda: w.bg_worker is not None and w.bg_worker.is_running(), timeout=10000)
    w.cancel_background()
    qtbot.waitUntil(lambda: "中止" in w.bg_row.label.text(), timeout=10000)
    assert w.track.stem_set.mode == SeparationMode.FAST


def test_settings_are_saved_and_restored(qtbot, window, song, tmp_path):
    w = window()
    w.mode_combo.setCurrentIndex(1)  # 高速
    w.open_file(song)
    qtbot.waitUntil(lambda: w.player is not None, timeout=10000)
    w.strips["drums"].fader.setValue(4.0, emit=True)
    w.strips["vocals"].mute.click()
    w.transport.speed_slider.setValue(16)
    w.set_loop((0.2, 1.2), enable=True)
    qtbot.waitUntil(lambda: load_project(tmp_path / "out", song) is not None, timeout=3000)
    w.close()

    w2 = window()
    w2.mode_combo.setCurrentIndex(1)
    w2.open_file(song)
    qtbot.waitUntil(lambda: w2.player is not None, timeout=10000)
    st = w2.player.state
    assert st.gains_db["drums"] == 4.0
    assert st.mutes["vocals"]
    assert w2.strips["drums"].fader.value() == 4.0 and w2.strips["vocals"].mute.isChecked()
    assert w2.transport.speed_slider.value() == 16
    assert w2.loop == (0.2, 1.2) and w2.loop_enabled
    assert "前回の設定を復元しました" in w2.status_label.text()

    w2.reset_settings()
    assert w2.player.state.gains_db["drums"] == 0.0 and not w2.player.state.mutes["vocals"]
    assert w2.loop is None and w2.transport.speed_slider.value() == 20


@pytest.mark.parametrize("ext", ["wav", "mp3"])
def test_export(qtbot, window, song, tmp_path, ext):
    w = window()
    w.mode_combo.setCurrentIndex(1)
    w.open_file(song)
    qtbot.waitUntil(lambda: w.player is not None, timeout=10000)
    qtbot.waitUntil(lambda: _idle(w), timeout=5000)
    w.transport.speed_slider.setValue(10)  # 50%
    w.set_loop((0.5, 1.5), enable=True)
    out = tmp_path / f"mix.{ext}"
    w.ask_export_options = lambda: ExportOptions(apply_speed=True, region_only=True)
    w.ask_export_path = lambda: out
    w.export()
    qtbot.waitUntil(lambda: "書き出しました" in w.status_label.text(), timeout=10000)
    assert out.exists()
    info = sf.info(str(out))
    assert abs(info.duration - 2.0) < 0.1  # 1 秒の区間を 50% で
    assert "書き出しました" in w.status_label.text()


def test_export_dialog_defaults(qtbot):
    from PySide6.QtWidgets import QWidget

    parent = QWidget()
    qtbot.addWidget(parent)
    d = ExportDialog(1.0, None, False, parent)
    assert not d.speed_box.isEnabled() and not d.region_box.isEnabled()
    d = ExportDialog(0.8, (1.0, 2.0), True, parent)
    assert d.options() == ExportOptions(True, True)


def test_opening_other_song_stops_background(qtbot, window, song, tmp_path):
    w = window(SlowFakeSeparator(steps=200, delay=0.02))
    sep = w.factory.sep
    orig = sep.separate

    def separate(audio, sr, mode, progress=None, cancel=None):
        sep.steps = 2 if mode == SeparationMode.FAST else 200
        return orig(audio, sr, mode, progress, cancel)

    sep.separate = separate
    w.open_file(song)
    qtbot.waitUntil(lambda: w.bg_worker is not None and w.bg_worker.is_running(), timeout=10000)
    first_bg = w.bg_worker
    other = save_wav(tmp_path / "other.wav", np.zeros((2, SR), np.float32), SR)
    w.open_file(other)
    # 止まるのは待たないが、中止はされる
    qtbot.waitUntil(lambda: not first_bg.is_running(), timeout=10000)
    qtbot.waitUntil(lambda: w.track.source == other, timeout=10000)
