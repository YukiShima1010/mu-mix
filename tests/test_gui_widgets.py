import numpy as np
from audio_helpers import make_stems
from PySide6.QtCore import QPoint, Qt

from mu_mix.gui.channel_strip import ChannelStrip
from mu_mix.gui.transport_bar import TransportBar, format_time
from mu_mix.gui.waveform import WaveformView, compute_peaks


def test_channel_strip_signals(qtbot):
    s = ChannelStrip("bass")
    qtbot.addWidget(s)
    with qtbot.waitSignal(s.muteToggled) as sig:
        s.mute.click()
    assert sig.args == ["bass", True]
    with qtbot.waitSignal(s.soloToggled) as sig:
        s.solo.click()
    assert sig.args == ["bass", True]
    with qtbot.waitSignal(s.gainChanged) as sig:
        s.fader.setValue(-6.0, emit=True)
    assert sig.args == ["bass", -6.0]
    assert s.db_label.text() == "-6.0 dB"
    s.reset()
    assert not s.mute.isChecked() and s.fader.value() == 0.0


def test_master_strip_has_no_mute_buttons(qtbot):
    s = ChannelStrip("master")
    qtbot.addWidget(s)
    s.show()
    assert not s.mute.isVisible()


def test_compute_peaks():
    stems = make_stems(1.0)
    peaks = compute_peaks(stems, buckets=100)
    assert peaks.shape == (100, 2)
    assert np.abs(peaks).max() == 1.0
    assert (peaks[:, 0] <= peaks[:, 1]).all()
    assert compute_peaks(np.zeros((6, 2, 0), np.float32), 10).shape == (10, 2)


def _waveform(qtbot):
    w = WaveformView()
    w.resize(400, 110)
    qtbot.addWidget(w)
    w.show()
    w.set_track(np.zeros((100, 2), np.float32), duration=100.0)
    return w


def test_waveform_click_seeks(qtbot):
    w = _waveform(qtbot)
    with qtbot.waitSignal(w.seekRequested) as sig:
        qtbot.mouseClick(w, Qt.MouseButton.LeftButton, pos=QPoint(100, 50))
    assert abs(sig.args[0] - 25.0) < 0.5


def test_waveform_drag_selects_loop(qtbot):
    w = _waveform(qtbot)
    with qtbot.waitSignal(w.loopSelected) as sig:
        qtbot.mousePress(w, Qt.MouseButton.LeftButton, pos=QPoint(300, 50))
        qtbot.mouseMove(w, QPoint(200, 50))
        qtbot.mouseMove(w, QPoint(100, 50))
        qtbot.mouseRelease(w, Qt.MouseButton.LeftButton, pos=QPoint(100, 50))
    a, b = sig.args
    assert abs(a - 25) < 0.5 and abs(b - 75) < 0.5


def test_waveform_right_click_clears(qtbot):
    w = _waveform(qtbot)
    with qtbot.waitSignal(w.loopCleared):
        qtbot.mouseClick(w, Qt.MouseButton.RightButton, pos=QPoint(10, 50))


def test_transport_bar(qtbot):
    t = TransportBar()
    qtbot.addWidget(t)
    with qtbot.waitSignal(t.speedChanged) as sig:
        t.speed_slider.setValue(16)
    assert sig.args == [0.8] and t.speed_label.text() == "80%"
    t.set_loop((61.0, 75.0), True)
    assert t.loop_label.text() == "1:01 〜 1:15" and t.loop_btn.isChecked()
    t.reset()
    assert t.speed_slider.value() == 20 and not t.loop_btn.isChecked()
    assert format_time(125.9) == "2:05"


def test_transport_bar_key_and_gap(qtbot):
    t = TransportBar()
    qtbot.addWidget(t)
    with qtbot.waitSignal(t.semitonesChanged) as sig:
        t.key_up.click()
    assert sig.args == [1] and t.key_label.text() == "+1"
    for _ in range(10):
        t.key_down.click()
    assert t.semitones() == -6 and not t.key_down.isEnabled()
    t.key_label.click()
    assert t.semitones() == 0
    assert not t.count_box.isEnabled()
    with qtbot.waitSignal(t.loopGapChanged) as sig:
        t.gap_combo.setCurrentIndex(2)
    assert sig.args == [2.0, False] and t.count_box.isEnabled()
