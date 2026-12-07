from PySide6.QtWidgets import QMessageBox
from test_cache import _make_song

from mu_mix.gui.cache_dialog import CacheDialog
from mu_mix.gui.main_window import MainWindow


def _dialog(qtbot, root, in_use=None):
    d = CacheDialog(root, in_use)
    qtbot.addWidget(d)
    return d


def test_delete_selected_skips_song_in_use(qtbot, tmp_path, monkeypatch):
    _make_song(tmp_path, "使用中の曲")
    _make_song(tmp_path, "古い曲")
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.StandardButton.Yes)
    d = _dialog(qtbot, tmp_path, {"使用中の曲"})
    assert not d.delete_btn.isEnabled()
    d.select_all()
    assert d.selected_names() == ["古い曲"]
    d.delete_btn.click()
    assert not (tmp_path / "古い曲").exists()
    assert (tmp_path / "使用中の曲" / "fast").exists()
    assert d.tree.topLevelItemCount() == 1


def test_answering_no_keeps_files(qtbot, tmp_path, monkeypatch):
    _make_song(tmp_path, "a")
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.StandardButton.No)
    d = _dialog(qtbot, tmp_path)
    d.select_all()
    d.delete_selected()
    assert (tmp_path / "a" / "fast").exists()


def test_main_window_marks_open_song(qtbot, tmp_path):
    w = MainWindow(output_root=tmp_path)
    qtbot.addWidget(w)
    assert w.cache_btn.isEnabled()
    assert w.songs_in_use() == set()


def test_long_title_does_not_widen_window(qtbot, tmp_path):
    w = MainWindow(output_root=tmp_path)
    qtbot.addWidget(w)
    w.title_label.setText("曲")
    w.status_label.setText("a")
    before = w.minimumSizeHint().width()
    w.title_label.setText("とても長い曲名" * 30)
    w.status_label.setText("/とても長い保存先" * 30)
    # 絶対値はフォントで変わるので、長い文字で広がらないことを確かめる
    assert w.minimumSizeHint().width() <= before + 100
