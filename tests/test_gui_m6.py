"""M6: プレイリスト・リピート・まとめて分離・区間の保存・最近の曲・ミックスの開閉。"""

import pytest
from audio_helpers import SR, make_stems
from test_gui_main import SlowFakeSeparator

from mu_mix import prefs
from mu_mix.audio.io import save_wav
from mu_mix.gui.main_window import MainWindow
from mu_mix.separation.base import SeparationMode
from mu_mix.stems import find_existing


@pytest.fixture
def songs(tmp_path):
    return [save_wav(tmp_path / f"曲{i}.wav", make_stems(1.0).sum(axis=0), SR) for i in range(3)]


@pytest.fixture
def window(qtbot, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QMessageBox

    monkeypatch.setattr(QMessageBox, "warning", lambda *a: None)
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.StandardButton.Yes)
    sep = SlowFakeSeparator(steps=3, delay=0.01)
    w = MainWindow(output_root=tmp_path / "out", separator_factory=lambda **k: ("fake", sep))
    w.mode_combo.setCurrentIndex(1)  # 高速
    w.sep = sep
    qtbot.addWidget(w)
    return w


def _loaded(qtbot, w, path):
    qtbot.waitUntil(
        lambda: w.track is not None and w.track.source == path and not w._busy(), timeout=10000
    )


def test_opened_song_is_added_and_saved(qtbot, window, songs):
    window.open_file(songs[0])
    _loaded(qtbot, window, songs[0])
    assert window.playlist.paths() == [songs[0]]
    assert prefs.playlist() == [songs[0]]
    assert prefs.recent()[0] == songs[0]
    assert window.playlist.status(songs[0]) == "高速"
    window.recent_menu.aboutToShow.emit()
    assert [a.text() for a in window.recent_menu.actions()] == ["曲0"]


def test_playlist_restored_on_next_start(qtbot, tmp_path, songs):
    prefs.set_playlist(songs[:2])
    prefs.set_value("repeat", "all")
    w = MainWindow(output_root=tmp_path / "out")
    qtbot.addWidget(w)
    assert w.playlist.paths() == songs[:2]
    assert w.playlist.repeat() == "all"
    assert w.playlist.status(songs[0]) == "未分離"


def test_track_end_moves_to_next_and_plays(qtbot, window, songs):
    window.playlist.add_paths(songs)
    window.open_file(songs[0])
    _loaded(qtbot, window, songs[0])
    window.on_track_end()  # リピートなし → 次の曲
    _loaded(qtbot, window, songs[1])
    assert window.player.playing
    window.playlist.set_repeat("one")
    window.on_track_end()
    assert window.track.source == songs[1] and window.player.playing


def test_last_song_stops_without_repeat_and_wraps_with_repeat_all(qtbot, window, songs):
    window.playlist.add_paths(songs[:2])
    window.open_file(songs[1])
    _loaded(qtbot, window, songs[1])
    window.on_track_end()
    assert window.track.source == songs[1]
    window.playlist.set_repeat("all")
    window.on_track_end()
    _loaded(qtbot, window, songs[0])


def test_real_playback_reaching_end_triggers_next(qtbot, window, songs):
    window.playlist.add_paths(songs[:2])
    window.open_file(songs[0])
    _loaded(qtbot, window, songs[0])
    window.seek(0.9)
    window.toggle_play()
    _loaded(qtbot, window, songs[1])


def test_skip_buttons(qtbot, window, songs):
    window.playlist.add_paths(songs)
    window.open_file(songs[1])
    _loaded(qtbot, window, songs[1])
    window.playlist.prev_btn.click()
    _loaded(qtbot, window, songs[0])
    window.playlist.prev_btn.click()  # 先頭からは最後へ
    _loaded(qtbot, window, songs[2])


def test_batch_separates_remaining_songs(qtbot, window, songs):
    window.playlist.add_paths(songs)
    window.playlist.batch_btn.click()
    assert window.playlist.batch_btn.text() == "中止"
    qtbot.waitUntil(lambda: not window.batch_running(), timeout=15000)
    assert all(find_existing(window.output_root, p, SeparationMode.FAST) for p in songs)
    assert window.playlist.batch_btn.text() == "まとめて分離"
    assert [window.playlist.status(p) for p in songs] == ["高速"] * 3


def test_batch_waits_for_foreground_and_can_stop(qtbot, window, songs):
    window.sep.delay = 0.05
    window.playlist.add_paths(songs)
    window.playlist.batch_btn.click()
    qtbot.waitUntil(lambda: window.batch_current is not None, timeout=5000)
    first = window.batch_current
    other = next(p for p in songs if p != first)
    window.open_file(other)  # 前面の分離が始まるので、まとめて分離は待つ
    assert window.batch_queue[0] == first
    qtbot.waitUntil(lambda: window.batch_worker is None, timeout=5000)
    assert window.batch_queue[0] == first  # 前面の処理が終わるまで再開しない
    _loaded(qtbot, window, other)
    qtbot.waitUntil(lambda: window.batch_current is not None, timeout=5000)
    window.playlist.batch_btn.click()  # 中止
    qtbot.waitUntil(lambda: not window.batch_running(), timeout=5000)
    assert window.playlist.batch_btn.text() == "まとめて分離"


def test_regions_saved_per_song(qtbot, window, songs, monkeypatch):
    window.open_file(songs[0])
    _loaded(qtbot, window, songs[0])
    window.set_loop((0.2, 0.6), enable=True)
    monkeypatch.setattr(window, "ask_region_name", lambda default: "サビ")
    window.save_region()
    window.set_loop(None)
    window.region_menu.aboutToShow.emit()
    action = next(a for a in window.region_menu.actions() if a.text().startswith("サビ"))
    action.trigger()
    assert window.loop == (0.2, 0.6) and window.loop_enabled
    window.reset_settings()
    assert [r.name for r in window.regions] == ["サビ"]  # リセットしても区間は残る
    window.save_settings()

    window.open_file(songs[1])
    _loaded(qtbot, window, songs[1])
    assert window.regions == []
    window.open_file(songs[0])
    _loaded(qtbot, window, songs[0])
    assert [r.name for r in window.regions] == ["サビ"]


def test_key_is_saved_and_applied(qtbot, window, songs):
    window.open_file(songs[0])
    _loaded(qtbot, window, songs[0])
    window.transport.key_up.click()
    window.transport.key_up.click()
    window.save_settings()
    window.open_file(songs[1])
    _loaded(qtbot, window, songs[1])
    assert window.transport.semitones() == 0
    window.open_file(songs[0])
    _loaded(qtbot, window, songs[0])
    assert window.transport.semitones() == 2


def test_mix_toggle_and_quick_mutes(qtbot, window, songs):
    window.open_file(songs[0])
    _loaded(qtbot, window, songs[0])
    window.transport.mix_btn.click()  # 既定は開いている → 閉じる
    assert window.mix_stack.currentIndex() == 0
    assert prefs.get("mixer_open") is False
    window.quick_mutes["bass"].click()
    assert window.strips["bass"].mute.isChecked() and window.player.state.mutes["bass"]
    window.strips["bass"].mute.click()
    assert not window.quick_mutes["bass"].isChecked()


def test_loop_gap_setting_is_remembered(qtbot, window, songs, tmp_path):
    window.transport.gap_combo.setCurrentIndex(2)
    window.transport.count_box.setChecked(True)
    assert prefs.get("loop_gap") == [2.0, True]
    w2 = MainWindow(output_root=tmp_path / "out")
    qtbot.addWidget(w2)
    assert w2.transport.loop_gap() == (2.0, True)
