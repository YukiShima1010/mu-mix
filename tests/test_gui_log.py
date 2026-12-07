from PySide6.QtWidgets import QApplication

from mu_mix.gui.log_dialog import LogDialog
from mu_mix.gui.main_window import MainWindow


def test_log_dialog_shows_new_lines_and_copies(qtbot, tmp_path, monkeypatch):
    path = tmp_path / "mu-mix.log"
    monkeypatch.setenv("MU_MIX_LOG", str(path))
    dialog = LogDialog()
    qtbot.addWidget(dialog)
    assert dialog.view.toPlainText() == ""
    assert not dialog.copy_btn.isEnabled()

    path.write_text("1 行目\n2 行目\n", encoding="utf-8")
    dialog.reload()
    assert "2 行目" in dialog.view.toPlainText()
    dialog.copy_btn.click()
    assert QApplication.clipboard().text() == "1 行目\n2 行目\n"


def test_log_button_is_right_of_cache_button(qtbot, tmp_path):
    window = MainWindow(output_root=tmp_path)
    qtbot.addWidget(window)
    window.show()
    assert window.log_btn.isEnabled()
    assert window.log_btn.x() > window.cache_btn.x()
