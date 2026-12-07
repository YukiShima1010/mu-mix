"""v1.0.0 リリース前レビューで見つけた不具合の再発防止（docs/review/2026-12-08/）。"""

import shutil
import threading
import time

import numpy as np
import pytest
from audio_helpers import SR, make_stems
from PySide6.QtWidgets import QMessageBox
from test_gui_main import SlowFakeSeparator

from mu_mix.audio.io import save_wav
from mu_mix.audio.mixer import MixerState
from mu_mix.audio.player import Player, PlayerError
from mu_mix.gui.log_dialog import LogDialog
from mu_mix.gui.main_window import MainWindow
from mu_mix.gui.workers import load_worker
from mu_mix.pipeline import separate_file
from mu_mix.project import ProjectSettings, load_project, project_path, save_project
from mu_mix.separation.base import STEM_NAMES, SeparationMode, SeparationResult
from mu_mix.stems import MANIFEST_NAME, find_existing, song_dir, write_stems

FAST = SeparationMode.FAST
HQ = SeparationMode.HQ


def _wav(path, seconds=1.0):
    path.parent.mkdir(parents=True, exist_ok=True)
    return save_wav(path, make_stems(seconds).sum(axis=0), SR)


def _result(seconds=0.2):
    x = np.zeros((2, int(SR * seconds)), np.float32)
    return SeparationResult({n: x for n in STEM_NAMES}, SR, "fake")


# ---- 保存先（stems.py） ----
def test_same_name_songs_get_separate_folders(tmp_path, fake_separator):
    out = tmp_path / "out"
    a = _wav(tmp_path / "a" / "曲.wav", 1.0)
    b = _wav(tmp_path / "b" / "曲.wav", 1.5)
    separate_file(a, FAST, out, fake_separator, "fake")
    save_project(out, a, ProjectSettings(speed=0.8))
    set_b, reused = separate_file(b, FAST, out, fake_separator, "fake")
    assert not reused and set_b.directory.parent.name == "曲 (2)"
    assert find_existing(out, a, FAST) is not None
    assert load_project(out, b) is None  # a の設定を引き継がない
    assert project_path(out, a).parent.name == "曲"
    # a の保存データを消しても、b は同じフォルダのまま
    shutil.rmtree(out / "曲")
    assert find_existing(out, b, FAST).directory == set_b.directory


def test_moved_song_keeps_its_folder_and_settings(tmp_path, fake_separator):
    out = tmp_path / "out"
    old = _wav(tmp_path / "a" / "曲.wav")
    separate_file(old, FAST, out, fake_separator, "fake")
    save_project(out, old, ProjectSettings(speed=0.8))
    new = tmp_path / "b" / "曲.wav"
    new.parent.mkdir()
    old.rename(new)
    assert song_dir(out, new).name == "曲"
    assert load_project(out, new).speed == 0.8


def test_failed_rewrite_is_not_reused(tmp_path, monkeypatch):
    out = tmp_path / "out"
    source = _wav(tmp_path / "song.wav")
    write_stems(out, source, FAST, _result(), "fake")
    assert find_existing(out, source, FAST) is not None

    def boom(*args):
        raise OSError("disk full")

    monkeypatch.setattr("mu_mix.stems.save_wav", boom)
    with pytest.raises(OSError):
        write_stems(out, source, FAST, _result(), "fake")
    assert find_existing(out, source, FAST) is None


def test_missing_source_or_broken_files_do_not_crash(tmp_path):
    out = tmp_path / "out"
    source = _wav(tmp_path / "song.wav")
    stem_set = write_stems(out, source, FAST, _result(), "fake")
    (stem_set.directory / MANIFEST_NAME).write_text("[1, 2]", encoding="utf-8")
    assert find_existing(out, source, FAST) is None
    project_path(out, source).write_bytes(b"\xff\xfe broken")
    assert load_project(out, source) is None
    write_stems(out, source, FAST, _result(), "fake")
    source.unlink()
    assert find_existing(out, source, FAST) is None


# ---- 再生（player.py） ----
class _BrokenStream:
    closed = False

    def start(self):
        raise RuntimeError("no device")

    def stop(self):
        pass

    def close(self):
        _BrokenStream.closed = True


def test_commands_apply_before_first_play():
    player = Player(make_stems(2.0), SR, stream_factory=lambda *a: _BrokenStream())
    player.seek(1.0)
    assert player.position_sec == pytest.approx(1.0)
    player.set_speed(0.8)
    player.set_loop(0.5, 1.5)
    assert player.speed == 0.8
    assert player.position_sec == pytest.approx(1.0)
    assert player.renderer.transport.loop == (SR // 2, SR * 3 // 2)


def test_stream_start_failure_is_a_player_error():
    player = Player(make_stems(1.0), SR, stream_factory=lambda *a: _BrokenStream())
    with pytest.raises(PlayerError):
        player.play()
    assert _BrokenStream.closed and not player.playing
    player.seek(0.5)  # 失敗したあとも操作できる
    assert player.position_sec == pytest.approx(0.5)


# ---- ワーカー ----
def test_cancelled_load_does_not_load(qtbot, tmp_path):
    source = _wav(tmp_path / "song.wav")
    stem_set = write_stems(tmp_path / "out", source, FAST, _result(), "fake")
    worker = load_worker(source, stem_set)
    results = []
    worker.events.finished.connect(lambda r: results.append("finished"))
    worker.events.cancelled.connect(lambda: results.append("cancelled"))
    worker.cancel()
    worker.start()
    qtbot.waitUntil(lambda: bool(results), timeout=5000)
    assert results == ["cancelled"]
    assert not worker.is_running()  # 結果を受け取った時点で止まっている


# ---- 画面 ----
@pytest.fixture
def songs(tmp_path):
    return [_wav(tmp_path / f"曲{i}.wav", 2.0) for i in range(3)]


@pytest.fixture
def window(qtbot, tmp_path, monkeypatch):
    errors = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: errors.append(a[2]))
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.StandardButton.Yes)
    sep = SlowFakeSeparator(steps=3, delay=0.01)
    w = MainWindow(output_root=tmp_path / "out", separator_factory=lambda **k: ("fake", sep))
    w.mode_combo.setCurrentIndex(1)  # 高速
    w.sep, w.errors = sep, errors
    qtbot.addWidget(w)
    yield w
    w.close()


def _loaded(qtbot, w, path):
    qtbot.waitUntil(
        lambda: w.track is not None and w.track.source == path and not w._busy(), timeout=10000
    )


def _open(qtbot, w, path):
    w.open_file(path)
    _loaded(qtbot, w, path)


class _StuckSeparator(SlowFakeSeparator):
    """中止の合図を無視して、解放されるまで戻らない（モデルのダウンロード中を想定）。"""

    def __init__(self):
        super().__init__(steps=1, delay=0)
        self.release = threading.Event()

    def separate(self, audio, sr, mode, progress=None, cancel=None):
        self.release.wait(30)
        return super().separate(audio, sr, mode, progress, cancel)


def test_opening_while_uncancellable_job_does_not_block(qtbot, window, songs):
    stuck = _StuckSeparator()
    window.separator_factory = lambda **k: ("fake", stuck)
    window.open_file(songs[0])
    first = window.worker
    window.separator_factory = lambda **k: ("fake", window.sep)
    started = time.monotonic()
    window.open_file(songs[1])
    assert time.monotonic() - started < 3  # 待たずに次の曲へ
    _loaded(qtbot, window, songs[1])
    assert first.is_running() and first in window._retired
    stuck.release.set()
    qtbot.waitUntil(lambda: not first.is_running(), timeout=10000)
    assert window.track.source == songs[1]  # 古い処理の結果は使わない


def test_finished_song_reopens_from_start(qtbot, window, songs):
    _open(qtbot, window, songs[0])
    duration = window.player.duration_sec
    save_project(
        window.output_root,
        songs[0],
        ProjectSettings(mixer=MixerState(), position_sec=duration - 0.001, speed=0.8),
    )
    assert window.restore_settings()
    assert window.player.position_sec == 0


def test_loop_point_works_before_first_play(qtbot, window, songs):
    _open(qtbot, window, songs[0])
    window.seek(1.0)
    window._set_loop_point(0)
    assert window.loop[0] == pytest.approx(1.0)


def test_track_end_does_not_advance_while_dialog_open(qtbot, window, songs, monkeypatch):
    window.playlist.add_paths(songs[:2])
    _open(qtbot, window, songs[0])
    window.set_loop((0.5, 1.5), enable=False)

    def name_while_song_ends(default):
        window.on_track_end()
        return "サビ"

    monkeypatch.setattr(window, "ask_region_name", name_while_song_ends)
    window.save_region()
    assert window.track.source == songs[0] and not window._busy()
    assert [r.name for r in window.regions] == ["サビ"]


def test_track_end_during_export_does_not_ask(qtbot, window, songs, monkeypatch):
    window.playlist.add_paths(songs[:2])
    _open(qtbot, window, songs[0])
    asked = []
    monkeypatch.setattr(QMessageBox, "question", lambda *a: asked.append(a))
    monkeypatch.setattr(window, "_busy", lambda: True)
    window.on_track_end()
    assert not asked and window.track.source == songs[0]


def test_repeat_one_end_while_loading_another_song_does_not_ask(qtbot, window, songs, monkeypatch):
    window.playlist.add_paths(songs[:2])
    window.playlist.set_repeat("one")
    _open(qtbot, window, songs[0])
    window.separator_factory = lambda **k: ("fake", SlowFakeSeparator(steps=20, delay=0.02))
    window.open_file(songs[1])
    asked = []
    monkeypatch.setattr(QMessageBox, "question", lambda *a: asked.append(a))
    window.on_track_end()
    assert not asked
    _loaded(qtbot, window, songs[1])


def test_changes_during_loading_are_saved(qtbot, window, songs):
    _open(qtbot, window, songs[0])
    window.open_file(songs[1])
    # 読み込みが終わる直前に、前の曲を操作する
    window.strips["bass"].fader.setValue(-9.0, emit=True)
    _loaded(qtbot, window, songs[1])
    assert load_project(window.output_root, songs[0]).mixer.gains_db["bass"] == -9.0


def test_failed_open_does_not_leave_autoplay(qtbot, window, tmp_path, songs):
    bad = tmp_path / "bad.wav"
    bad.write_bytes(b"not audio")
    window.play_path(bad, autoplay=True)
    _open(qtbot, window, songs[0])
    assert not window.player.playing


def test_header_restored_after_cancel(qtbot, window, songs):
    _open(qtbot, window, songs[0])
    window.separator_factory = lambda **k: ("fake", SlowFakeSeparator(steps=200, delay=0.02))
    window.open_file(songs[1])
    assert window.title_label.text() == "曲1"
    window.cancel_job()
    qtbot.waitUntil(lambda: not window._busy() and window._opening is None, timeout=10000)
    assert window.title_label.text() == "曲0"


def test_invalid_file_does_not_cancel_running_job(qtbot, window, tmp_path, songs):
    window.separator_factory = lambda **k: ("fake", SlowFakeSeparator(steps=20, delay=0.02))
    window.open_file(songs[0])
    window.open_file(tmp_path / "nothing.wav")
    assert window.errors
    _loaded(qtbot, window, songs[0])


def test_reopening_song_being_opened_keeps_job(qtbot, window, songs):
    window.separator_factory = lambda **k: ("fake", SlowFakeSeparator(steps=20, delay=0.02))
    window.open_file(songs[0])
    job = window.worker
    window.play_path(songs[0], autoplay=True)
    assert window.worker is job
    _loaded(qtbot, window, songs[0])
    assert window.player.playing


def test_choosing_hq_while_background_runs_keeps_it(qtbot, window, songs):
    def factory(background=False):
        return "fake", SlowFakeSeparator(steps=100 if background else 2, delay=0.02)

    window.separator_factory = factory
    window.mode_combo.setCurrentIndex(0)  # 段階
    _open(qtbot, window, songs[0])
    job = window.bg_worker
    window.mode_combo.setCurrentIndex(2)  # 高品質
    assert window.bg_worker is job and not job.job.cancel_event.is_set()
    window.mode_combo.setCurrentIndex(1)  # 高速 → 裏の処理はやめる
    assert window.bg_worker is None and job.job.cancel_event.is_set()
    qtbot.waitUntil(lambda: not job.is_running(), timeout=10000)
    assert window.track.stem_set.mode == FAST


def test_mode_change_after_source_removed(qtbot, window, songs):
    _open(qtbot, window, songs[0])
    songs[0].unlink()
    window.mode_combo.blockSignals(True)
    window.mode_combo.setCurrentIndex(2)
    window.mode_combo.blockSignals(False)
    window._on_mode_changed()  # 直接呼び、例外が出ればテストが落ちるようにする
    qtbot.waitUntil(lambda: not window._busy(), timeout=10000)
    assert window.track.stem_set.mode == FAST
    assert window.errors  # 「ファイルが見つかりません」を表示する


def test_removed_song_leaves_batch_queue(window, songs):
    window.playlist.add_paths(songs)
    window.batch_queue = list(songs)
    window.playlist.set_batch_running(True)
    window.playlist.list.selectAll()
    window.playlist.remove_selected()
    assert window.batch_queue == []
    assert window.playlist.batch_btn.text() != "中止"


def test_relative_path_is_stored_absolute(qtbot, window, songs, monkeypatch):
    monkeypatch.chdir(songs[0].parent)
    window.open_file(songs[0].name)
    _loaded(qtbot, window, songs[0])
    assert window.playlist.paths() == [songs[0]]


@pytest.mark.parametrize(
    ("typed", "selected", "expected"),
    [
        ("mix", "MP3 (*.mp3)", "mix.mp3"),
        ("mix.wav", "FLAC（可逆圧縮）(*.flac)", "mix.flac"),
        ("mix.mp3", "WAV（高音質）(*.wav)", "mix.mp3"),
    ],
)
def test_export_path_follows_chosen_format(
    window, tmp_path, monkeypatch, typed, selected, expected
):
    from PySide6.QtWidgets import QFileDialog

    window.track = type("T", (), {"source": tmp_path / "song.wav"})()
    monkeypatch.setattr(
        QFileDialog, "getSaveFileName", lambda *a: (str(tmp_path / typed), selected)
    )
    assert window.ask_export_path() == tmp_path / expected
    # 名前を変えた先がすでにあれば、上書きを確認する
    (tmp_path / expected).write_bytes(b"x")
    monkeypatch.setattr(window, "confirm_overwrite", lambda p: False)
    assert window.ask_export_path() == (tmp_path / expected if typed == expected else None)
    window.track = None


def test_closed_log_dialog_stops_refreshing(qtbot):
    dialog = LogDialog()
    qtbot.addWidget(dialog)
    assert dialog.timer.isActive()
    dialog.reject()
    assert not dialog.timer.isActive()


def test_fifteen_minute_margin_for_stems(tmp_path, monkeypatch):
    from mu_mix.audio import mixer

    seen = []

    def fake_load(path, max_duration_sec):
        seen.append(max_duration_sec)
        return np.zeros((2, 10), np.float32), SR

    monkeypatch.setattr(mixer, "load_audio", fake_load)
    mixer.load_stems({n: tmp_path / n for n in STEM_NAMES})
    assert min(seen) > 15 * 60
