"""M-16: モードプリセットの画面。"""

import pytest
from audio_helpers import SR, make_stems

from mu_mix.audio.io import save_wav
from mu_mix.gui import theme
from mu_mix.gui.main_window import MainWindow
from mu_mix.gui.preset_combo import CUSTOM_TEXT, PresetCombo
from mu_mix.presets import PRESETS
from mu_mix.project import load_project


@pytest.fixture
def window(qtbot, tmp_path, fake_separator):
    w = MainWindow(
        output_root=tmp_path / "out", separator_factory=lambda **k: ("fake", fake_separator)
    )
    w.mode_combo.setCurrentIndex(1)  # 高速
    qtbot.addWidget(w)
    return w


@pytest.fixture
def loaded(qtbot, window, tmp_path):
    song = save_wav(tmp_path / "曲.wav", make_stems(1.0).sum(axis=0), SR)
    window.open_file(song)
    qtbot.waitUntil(lambda: window.track is not None and not window._busy(), timeout=10000)
    return window


def choose(combo, key):
    """利用者がプルダウンから選んだのと同じシグナルを出す。"""
    index = combo.findData(key)
    combo.setCurrentIndex(index)
    combo.activated.emit(index)


def test_combo_is_left_of_mode_and_disabled_without_song(qtbot, window):
    assert window.preset_combo.isEnabled() is False
    window.resize(1000, 600)
    window.show()
    qtbot.waitExposed(window)

    def x(widget):
        return widget.mapTo(window, widget.rect().topLeft()).x()

    combo = window.preset_combo
    assert x(combo) + combo.width() <= x(window.mode_combo)
    assert x(window.title_label) < x(combo)
    assert combo.width() >= combo.minimumSizeHint().width()


def test_normal_selected_after_open(loaded):
    combo = loaded.preset_combo
    assert combo.isEnabled()
    assert combo.current.key == "normal"
    assert combo.currentText() == "通常"
    assert combo.border_color() == theme.ACCENT


def test_karaoke_applied_to_faders_and_clears_mute(loaded):
    combo = loaded.preset_combo
    loaded.strips["vocals"].mute.setChecked(True)
    choose(combo, "karaoke")
    assert loaded.player.state.gains_db["vocals"] == -6.0
    assert loaded.strips["vocals"].fader.value() == -6.0
    assert loaded.strips["drums"].fader.value() == 6.0
    assert not loaded.strips["vocals"].mute.isChecked()
    assert not loaded.quick_mutes["vocals"].isChecked()
    assert combo.currentText() == "カラオケ"
    assert combo.border_color() == theme.STEM_COLORS["vocals"]
    assert theme.STEM_COLORS["vocals"] in combo.styleSheet()


def test_switching_preset_replaces_previous(loaded):
    choose(loaded.preset_combo, "karaoke")
    choose(loaded.preset_combo, "bass")
    s = loaded.player.state
    assert s.gains_db["bass"] == 6.0 and s.gains_db["drums"] == -6.0
    assert loaded.strips["bass"].fader.value() == 6.0
    assert loaded.preset_combo.border_color() == theme.STEM_COLORS["bass"]


def test_master_kept(loaded):
    loaded.master_strip.fader.setValue(-6.0, emit=True)
    loaded.apply_preset("guitar")
    assert loaded.player.state.master_db == -6.0
    assert loaded.preset_combo.current.key == "guitar"


def test_moving_fader_becomes_custom(loaded):
    combo = loaded.preset_combo
    choose(combo, "piano")
    loaded.strips["bass"].fader.setValue(-3.0, emit=True)
    assert combo.current is None
    assert combo.currentIndex() == -1
    assert combo.placeholderText() == CUSTOM_TEXT
    assert combo.border_color() == theme.BORDER
    # 選び直すとまたプリセットになる
    choose(combo, "piano")
    assert combo.current.key == "piano"


def test_preset_saved_and_restored(loaded):
    loaded.apply_preset("drums")
    loaded.save_settings()
    s = load_project(loaded.output_root, loaded.track.source)
    assert s.mixer.gains_db["drums"] == 6.0 and s.mixer.gains_db["bass"] == -6.0
    loaded.reset_settings()
    assert loaded.preset_combo.current.key == "normal"
    loaded.apply_settings(s)
    assert loaded.preset_combo.current.key == "drums"
    assert loaded.strips["drums"].fader.value() == 6.0


def test_combo_alone(qtbot):
    combo = PresetCombo()
    qtbot.addWidget(combo)
    assert [combo.itemText(i) for i in range(combo.count())] == [p.label for p in PRESETS]
    got = []
    combo.presetChosen.connect(got.append)
    combo.set_current(PRESETS[1])  # 表示の更新ではシグナルを出さない
    assert got == []
    choose(combo, "drums")
    assert got == ["drums"]


def test_wheel_does_not_change_preset(qtbot, loaded):
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtGui import QWheelEvent
    from PySide6.QtWidgets import QApplication

    combo = loaded.preset_combo
    event = QWheelEvent(
        QPointF(5, 5),
        QPointF(5, 5),
        QPoint(),
        QPoint(0, -120),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )
    QApplication.sendEvent(combo, event)
    assert combo.current.key == "normal"
    assert set(loaded.player.state.gains_db.values()) == {0.0}
