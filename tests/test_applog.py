import logging
import sys
from pathlib import Path

import pytest

from mu_mix import applog


@pytest.fixture
def log_file(tmp_path, monkeypatch):
    path = tmp_path / "logs" / "mu-mix.log"
    monkeypatch.setenv("MU_MIX_LOG", str(path))
    monkeypatch.setattr(sys, "excepthook", sys.excepthook)
    monkeypatch.setattr("threading.excepthook", __import__("threading").excepthook)
    level = logging.getLogger("mu_mix").level
    yield path
    for handler in applog._handlers:
        logging.getLogger().removeHandler(handler)
        handler.close()
    applog._handlers.clear()
    logging.getLogger("mu_mix").setLevel(level)


def test_setup_records_messages_without_home_path(log_file):
    applog.setup()
    applog.setup()  # 2 回呼んでも二重に記録しない
    logging.getLogger("mu_mix.test").info("保存先: %s", Path.home() / "Music" / "曲")
    text = applog.read_log()
    assert text.count("起動: mu-mix") == 1
    assert text.count("保存先: ~") == 1
    assert str(Path.home()) not in text


def test_redirect_output_keeps_final_progress_line_only(log_file, monkeypatch):
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)
    applog.redirect_output()
    sys.stderr.write("10%\r50%\r")
    sys.stderr.write("100%\n")
    print("こんにちは")
    text = applog.read_log()
    assert "100%" in text and "50%" not in text
    assert "こんにちは" in text


def test_uncaught_error_is_logged(log_file, monkeypatch):
    monkeypatch.setattr(sys, "excepthook", sys.__excepthook__)
    applog.setup()
    try:
        raise RuntimeError("想定外")
    except RuntimeError:
        sys.excepthook(*sys.exc_info())
    assert "RuntimeError: 想定外" in applog.read_log()
