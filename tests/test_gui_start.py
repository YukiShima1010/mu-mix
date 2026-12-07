from PySide6.QtCore import Qt

from mu_mix import __version__
from mu_mix.gui.main_window import MainWindow
from mu_mix.gui.start_overlay import HELP_URL, SLIDES


def _window(qtbot, tmp_path):
    w = MainWindow(output_root=tmp_path)
    qtbot.addWidget(w)
    w.resize(1100, 700)
    w.show()
    return w


def test_start_screen_shows_and_blurs(qtbot, tmp_path):
    w = _window(qtbot, tmp_path)
    s = w.start_screen
    assert not s.isVisible()
    w.show_start()
    assert s.isVisible()
    assert s.geometry() == w.rect()
    assert w.centralWidget().graphicsEffect() is not None  # 背景をぼかしている
    assert __version__ in s.version_label.text()
    s.dismiss()
    assert not s.isVisible()
    assert w.centralWidget().graphicsEffect() is None


def test_slides_navigation(qtbot, tmp_path):
    w = _window(qtbot, tmp_path)
    s = w.start_screen
    w.show_start()
    assert s.slides.currentIndex() == 0 and not s.prev_btn.isEnabled()
    s.next_btn.click()
    assert s.slides.currentIndex() == 1
    qtbot.keyClick(s, Qt.Key.Key_Right)  # 再生用のショートカットに取られない
    assert s.slides.currentIndex() == 2
    for _ in range(10):
        s.next_btn.click()
    assert s.slides.currentIndex() == len(SLIDES) - 1 and not s.next_btn.isEnabled()
    qtbot.keyClick(s, Qt.Key.Key_Escape)
    assert not s.isVisible()
    assert all(sc.isEnabled() for sc in w.shortcuts)


def test_open_button_starts_file_dialog(qtbot, tmp_path, monkeypatch):
    w = _window(qtbot, tmp_path)
    calls = []
    monkeypatch.setattr(w, "choose_file", lambda: calls.append(1))
    w.start_screen.openRequested.disconnect()
    w.start_screen.openRequested.connect(w.choose_file)
    w.show_start()
    w.start_screen.open_btn.click()
    assert calls == [1]
    assert not w.start_screen.isVisible()


def test_help_opens_github(qtbot, tmp_path, monkeypatch):
    import mu_mix.gui.start_overlay as so

    opened = []
    monkeypatch.setattr(so.QDesktopServices, "openUrl", lambda url: opened.append(url.toString()))
    w = _window(qtbot, tmp_path)
    w.show_start()
    w.start_screen.help_btn.click()
    assert opened and opened[0].startswith("https://github.com/YukiShima1010/mu-mix")
    assert HELP_URL.startswith("https://github.com/")


def test_resize_follows_window(qtbot, tmp_path):
    w = _window(qtbot, tmp_path)
    w.show_start()
    w.resize(1300, 800)
    qtbot.waitUntil(lambda: w.start_screen.geometry() == w.rect(), timeout=2000)


def test_reset_button_is_in_transport_bar(qtbot, tmp_path):
    w = _window(qtbot, tmp_path)
    assert w.reset_btn.parent() is w.transport
    assert "…" not in w.export_btn.text() + w.open_btn.text() + w.cache_btn.text()


def test_transport_bar_fits_minimum_width(qtbot, tmp_path):
    from mu_mix.gui import theme

    w = MainWindow(output_root=tmp_path)
    qtbot.addWidget(w)
    w.setStyleSheet(theme.STYLESHEET)
    w.transport.set_loop((61.0, 75.0), True)
    # 余白 16 px × 2 とプレイリスト（220 px）を引いた幅に、再生バーが収まる
    assert w.transport.minimumSizeHint().width() <= 1000 - 32 - 220 - 10
